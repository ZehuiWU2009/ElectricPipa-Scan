#!/bin/bash
# Pipa 3DGS 重建 v2：4554_raw.MP4 抽的 115 帧 1080x1920（天台拍摄）
# 照片在仓库的 dataset/hd/，先传到容器上的 /root/autodl-tmp/pipa_hd_dataset/
# 关键改进：单相机内参 + 顺序匹配（视频连续序列，比 exhaustive 快一个量级）
set -uo pipefail

LOG=/root/autodl-tmp/hd_recon.log
STATUS=/root/autodl-tmp/hd_status.code
LOCK=/root/autodl-tmp/.hd.lock

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "另一个实例正在运行，退出" >&2
  exit 1
fi

: > "$LOG"
echo "running" > "$STATUS"
log() { echo "[hd $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || { echo "conda 激活失败" >&2; finish 2; }
export QT_QPA_PLATFORM=offscreen
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY

GS=/root/autodl-tmp/gaussian-splatting
DATA=$GS/data/pipa_hd
OUT=$GS/output/pipa_hd

log "=== 1/6 装入数据集 ==="
# 照片目录从仓库的 dataset/hd/ 传到容器上的 /root/autodl-tmp/pipa_hd_dataset/
rm -rf "$DATA"
mkdir -p "$DATA/input"
cp -f /root/autodl-tmp/pipa_hd_dataset/*.jpg "$DATA/input/"
N=$(ls "$DATA/input" | wc -l)
log "解压 $N 帧"
[ "$N" -lt 80 ] && finish 3

log "=== 2/6 特征提取（CPU，单相机内参）==="
colmap feature_extractor \
  --database_path "$DATA/database.db" \
  --image_path "$DATA/input" \
  --ImageReader.single_camera 1 \
  --ImageReader.camera_model OPENCV \
  --SiftExtraction.use_gpu 0 \
  --SiftExtraction.max_image_size 1600 \
  --SiftExtraction.max_num_features 4096 >> "$LOG" 2>&1
log "特征提取 rc=$?"

log "=== 3/6 顺序匹配 ==="
colmap sequential_matcher \
  --database_path "$DATA/database.db" \
  --SiftMatching.use_gpu 0 \
  --SiftMatching.max_num_matches 8192 \
  --SequentialMatching.overlap 25 \
  --SequentialMatching.loop_detection 0 >> "$LOG" 2>&1
log "顺序匹配 rc=$?"

log "=== 4/6 mapper 三角化 ==="
mkdir -p "$DATA/distorted/sparse"
colmap mapper \
  --database_path "$DATA/database.db" \
  --image_path "$DATA/input" \
  --output_path "$DATA/distorted/sparse" \
  --Mapper.multiple_models 0 \
  --Mapper.ba_global_function_tolerance 0.000001 >> "$LOG" 2>&1
log "mapper rc=$?"

log "=== 5/6 注册率检查 ==="
BEST=0
for m in "$DATA"/distorted/sparse/*/; do
  [ -d "$m" ] || continue
  ANALOG=$(colmap model_analyzer --path "$m" 2>&1 | grep -i "Registered images" | head -1)
  echo "[model] $m $ANALOG" >> "$LOG"
  R=$(echo "$ANALOG" | grep -oE '[0-9]+$' | head -1)
  [ -n "${R:-}" ] && [ "$R" -gt "$BEST" ] && BEST=$R
done
log "最大模型注册图片数: $BEST / $N"
PCT=$(( BEST * 100 / N ))
log "注册率: ${PCT}%"

if [ "$BEST" -lt 1 ]; then
  log "STOP：没有任何模型生成"
  finish 10
fi
if [ "$PCT" -lt 80 ]; then
  log "STOP_LOW_REG：注册率 ${PCT}% 低于 80%，先不训练，避免白烧 GPU"
  finish 11
fi

log "=== 6/6 去畸变 + 训练 ==="
cd "$GS"
python convert.py --skip_matching -s "$DATA" >> "$LOG" 2>&1
log "convert rc=$?"

rm -rf "$OUT"
python train.py -s "$DATA" -m "$OUT" --iterations 30000 >> "$LOG" 2>&1
log "train rc=$?"

PLY=$(ls -lh "$OUT"/point_cloud/iteration_30000/point_cloud.ply 2>/dev/null)
log "产物: $PLY"
finish 0
