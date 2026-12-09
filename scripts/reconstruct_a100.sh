#!/usr/bin/env bash
# A100 上重建 Pipa 3DGS：解压数据 → COLMAP 位姿 → 注册率检查 → 训练
set -uo pipefail
LOG=/root/autodl-tmp/reconstruct.log
log() { echo "[recon] $*"; }

exec 9>/root/autodl-tmp/.recon.lock
if ! flock -n 9 2>/dev/null; then
  log "另一个重建实例已在运行，退出"
  exit 0
fi

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs
unset http_proxy && unset https_proxy
# apt 版 COLMAP 带 Qt，无头服务器必须 offscreen，否则 QGuiApplication 崩
export QT_QPA_PLATFORM=offscreen
GS=/root/autodl-tmp/gaussian-splatting
DATA=$GS/data/pipa

log "1/3 解压数据集"
mkdir -p "$DATA"
# 照片目录从仓库的 dataset/video/ 传到容器上的 /root/autodl-tmp/pipa_video_3dgs/
mkdir -p "$DATA/input"
cp -f /root/autodl-tmp/pipa_video_3dgs/*.jpg "$DATA/input/"
log "图片数: $(ls "$DATA/input"/*.jpg 2>/dev/null | wc -l)"

log "2/3 COLMAP 位姿解算"
cd "$GS"
python convert.py -s "$DATA" --no_gpu >> "$LOG" 2>&1
CONV_RC=$?
log "convert.py 退出码: $CONV_RC"

log "3/3 注册率检查"
REG=$(colmap model_analyzer --path "$DATA/sparse/0" 2>/dev/null | grep -io "Registered images: [0-9]*" | grep -o "[0-9]*" | head -1)
if [ -z "$REG" ]; then
  REG=$(python - "$DATA/sparse/0" <<'PY' 2>/dev/null
import sys
try:
    from colmap_utils import read_images_binary
    print(len(read_images_binary(sys.argv[1]+'/images.bin')))
except Exception:
    print("0")
PY
)
fi
log "注册图片数: ${REG:-未知} / 100"

if [ -n "$REG" ] && [ "$REG" -lt 80 ] 2>/dev/null; then
  log "注册率低于 80%，停止训练，先看 convert.py 输出排查"
  echo "STOP_LOW_REG" > /root/autodl-tmp/recon_status.code
  exit 0
fi

log "注册率达标或无法自动判定，开始训练 3 万步"
python train.py -s "$DATA" -m "$DATA/output" >> "$LOG" 2>&1
TRAIN_RC=$?
log "train.py 退出码: $TRAIN_RC"
if [ "$TRAIN_RC" -eq 0 ]; then
  echo "SUCCESS" > /root/autodl-tmp/recon_status.code
  log "产出: $DATA/output/point_cloud/iteration_30000/point_cloud.ply"
else
  echo "TRAIN_FAIL" > /root/autodl-tmp/recon_status.code
fi
