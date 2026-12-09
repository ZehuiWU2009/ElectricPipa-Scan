#!/bin/bash
# 直接训练（rasterizer 已编译成功）
set -uo pipefail

LOG=/root/autodl-tmp/v4_train.log
STATUS=/root/autodl-tmp/v4_status.code
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[v4 $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

log "=== 接口自检 ==="
python - <<'PY' >> "$LOG" 2>&1
import inspect
from diff_gaussian_rasterization import GaussianRasterizationSettings as G
try:
    p = list(inspect.signature(G.__init__).parameters)
except Exception:
    p = list(inspect.signature(G).parameters)
print("PARAMS", p)
print("HAS_AA", "antialiasing" in p)
PY
grep -q "HAS_AA True" "$LOG" || log "注意：签名未含 antialiasing，直接试跑看是否报错"

log "=== 训练 30000 步 ==="
rm -rf "$OUT"
cd "$GS"
python train.py -s "$DATA" -m "$OUT" --iterations 30000 >> "$LOG" 2>&1
log "train rc=$?"

PLY="$OUT/point_cloud/iteration_30000/point_cloud.ply"
if [ -f "$PLY" ]; then
  log "PLY_OK $(ls -lh "$PLY")"
  finish 0
else
  log "没有产出 ply"
  finish 6
fi
