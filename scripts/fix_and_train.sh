#!/bin/bash
# 强制重装官方 rasterizer/simple_knn，覆盖环境里的旧同名包，然后训练
set -uo pipefail

LOG=/root/autodl-tmp/fix_train.log
STATUS=/root/autodl-tmp/fix_status.code
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[fx $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda
export QT_QPA_PLATFORM=offscreen

log "=== 1/4 确认源码支持 antialiasing ==="
grep -c "antialiasing" "$GS/submodules/diff-gaussian-rasterization/diff_gaussian_rasterization/__init__.py" || true

log "=== 2/4 卸载旧同名包并强制重装 ==="
pip uninstall -y diff_gaussian_rasterization simple_knn >> "$LOG" 2>&1
log "uninstall rc=$?"
pip install --no-build-isolation --force-reinstall --no-deps "$GS/submodules/diff-gaussian-rasterization" >> "$LOG" 2>&1
log "rasterizer rc=$?"
pip install --no-build-isolation --force-reinstall --no-deps "$GS/submodules/simple-knn" >> "$LOG" 2>&1
log "simple_knn rc=$?"

log "=== 3/4 校验参数签名 ==="
python - <<'PY' >> "$LOG" 2>&1
from dataclasses import fields
from diff_gaussian_rasterization import GaussianRasterizationSettings as G
names = [f.name for f in fields(G)]
print("FIELDS", names)
print("HAS_AA", "antialiasing" in names)
PY
grep -q "HAS_AA True" "$LOG" || { log "rasterizer 仍不支持 antialiasing"; finish 5; }

log "=== 4/4 训练 30000 步 ==="
rm -rf "$OUT"
cd "$GS"
python train.py -s "$DATA" -m "$OUT" --iterations 30000 >> "$LOG" 2>&1
log "train rc=$?"

PLY="$OUT/point_cloud/iteration_30000/point_cloud.ply"
if [ -f "$PLY" ]; then
  log "产物: $(ls -lh "$PLY")"
  finish 0
else
  log "没有产出 ply"
  finish 6
fi
