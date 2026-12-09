#!/bin/bash
# Pipa 绿幕遮罩训练一键脚本（在 AutoDL 服务器上运行）
#
# 前置：
#   1. 本机已用 key_green.py + pack_dataset.py 生成 pipa_masked_dataset.zip
#   2. 已 scp 到服务器 /root/autodl-tmp/pipa_masked_dataset.zip
#   3. 已 scp patch_train_mask.py 到服务器 gaussian-splatting 根目录
#   4. objectgs 环境、colmap、官方 3DGS 扩展都已装好
#
# 用法：bash run_masked_pipeline.sh
# 进度看日志：tail -f /root/autodl-tmp/masked_pipeline.log
# 状态看：    cat /root/autodl-tmp/masked_status.code   (running/done/错误码)

set -uo pipefail

LOG=/root/autodl-tmp/masked_pipeline.log
STATUS=/root/autodl-tmp/masked_status.code
LOCK=/root/autodl-tmp/.masked.lock

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "另一个实例正在运行，退出" >&2
  exit 1
fi

: > "$LOG"
echo "running" > "$STATUS"
log() { echo "[masked $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || { echo "conda 激活失败" >&2; finish 2; }
export QT_QPA_PLATFORM=offscreen
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
DATA=$GS/data/pipa_masked
OUT=/root/autodl-tmp/output_masked
ZIP=/root/autodl-tmp/pipa_masked_dataset.zip
MATCHER=${MATCHER:-sequential}   # sequential 或 exhaustive

log "=== 0/7 检查输入 ==="
[ -f "$ZIP" ] || { log "缺数据集 $ZIP"; finish 3; }
[ -d "$GS" ]  || { log "缺官方 3DGS 目录 $GS"; finish 4; }

log "=== 1/7 解压数据集 ==="
rm -rf "$DATA"
mkdir -p "$DATA"
unzip -q -o "$ZIP" -d "$DATA" >> "$LOG" 2>&1
N=$(ls "$DATA/input" 2>/dev/null | wc -l)
M=$(ls "$DATA/masks" 2>/dev/null | wc -l)
log "解压 $N 张图 / $M 张遮罩"
if [ "$N" -lt 24 ]; then log "图片少于 24 张，无法可靠重建"; finish 5; fi
if [ "$M" -lt "$N" ]; then log "遮罩数少于图片数"; finish 6; fi

log "=== 2/7 特征提取（CPU，单相机内参）==="
colmap feature_extractor \
  --database_path "$DATA/database.db" \
  --image_path "$DATA/input" \
  --ImageReader.single_camera 1 \
  --ImageReader.camera_model OPENCV \
  --SiftExtraction.use_gpu 0 \
  --SiftExtraction.max_image_size 2400 \
  --SiftExtraction.max_num_features 6144 >> "$LOG" 2>&1
[ $? -ne 0 ] && { log "特征提取失败"; finish 7; }

log "=== 3/7 特征匹配（$MATCHER）==="
if [ "$MATCHER" = "exhaustive" ]; then
  colmap exhaustive_matcher \
    --database_path "$DATA/database.db" \
    --SiftMatching.use_gpu 0 \
    --SiftMatching.max_num_matches 12288 >> "$LOG" 2>&1
else
  colmap sequential_matcher \
    --database_path "$DATA/database.db" \
    --SiftMatching.use_gpu 0 \
    --SiftMatching.max_num_matches 12288 \
    --SequentialMatching.overlap 20 \
    --SequentialMatching.loop_detection 1 >> "$LOG" 2>&1
fi
[ $? -ne 0 ] && { log "匹配失败"; finish 8; }

log "=== 4/7 mapper 三角化 ==="
mkdir -p "$DATA/distorted/sparse"
colmap mapper \
  --database_path "$DATA/database.db" \
  --image_path "$DATA/input" \
  --output_path "$DATA/distorted/sparse" \
  --Mapper.multiple_models 0 \
  --Mapper.ba_global_function_tolerance 0.000001 >> "$LOG" 2>&1

BEST=0; BESTDIR=""
for m in "$DATA"/distorted/sparse/*/; do
  [ -d "$m" ] || continue
  R=$(colmap model_analyzer --path "$m" 2>&1 | grep -i "Registered images" | grep -oE '[0-9]+$' | head -1)
  echo "[model] $m registered=$R" >> "$LOG"
  if [ -n "${R:-}" ] && [ "$R" -gt "$BEST" ]; then BEST=$R; BESTDIR=$m; fi
done
log "最大模型注册 $BEST / $N"
PCT=$(( BEST * 100 / N ))
if [ "$BEST" -lt 8 ]; then log "STOP：注册图片不足 8 张"; finish 10; fi
if [ "$PCT" -lt 70 ]; then
  log "注册率 ${PCT}% 偏低。可试 MATCHER=exhaustive bash $0 重跑"
  finish 11
fi

log "=== 5/7 去畸变 + 生成稀疏点云 ==="
cd "$GS"
python convert.py --skip_matching -s "$DATA" >> "$LOG" 2>&1
[ $? -ne 0 ] && { log "convert 失败"; finish 12; }

log "=== 6/7 注入遮罩训练补丁 ==="
cp patch_train_mask.py "$GS/" 2>/dev/null || true
cd "$GS"
python patch_train_mask.py >> "$LOG" 2>&1 || { log "patch 失败，看日志"; finish 13; }
tail -2 "$LOG"

# rasterizer 两返回值兼容（服务器上若已是旧版可跳过）
python - <<'PY' >> "$LOG" 2>&1
import re
p = "gaussian_renderer/__init__.py"
s = open(p).read()
pat = re.compile(r"rendered_image, radii, depth_image = rasterizer\((.*?)\n        \)", re.S)
def repl(m):
    return ("_out_r = rasterizer(" + m.group(1) + "\n        )\n"
            "        rendered_image, radii = _out_r[0], _out_r[1]")
s2, n = pat.subn(repl, s)
if n: open(p, "w").write(s2)
print("RASTER_PATCH", n)
PY

log "=== 7/7 遮罩训练 30000 步 ==="
rm -rf "$OUT"
export PIPA_MASK_DIR="$DATA/masks"
python train_masked.py -s "$DATA" -m "$OUT" --iterations 30000 >> "$LOG" 2>&1
RC=$?
log "train rc=$RC"

PLY="$OUT/point_cloud/iteration_30000/point_cloud.ply"
if [ -f "$PLY" ]; then
  log "PLY_OK $(ls -lh "$PLY" | awk '{print $5}')"
  log "回传命令：scp -P <port> root@<host>:$PLY ~/Downloads/wzh/ElectricPipa/Models/3DGS/"
  finish 0
else
  log "没有产出 PLY，看日志尾部"
  tail -40 "$LOG"
  finish 14
fi
