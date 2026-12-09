#!/bin/bash
# 补 glm 后编译官方 rasterizer，然后训练
set -uo pipefail

LOG=/root/autodl-tmp/v3_train.log
STATUS=/root/autodl-tmp/v3_status.code
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
DGR=$GS/submodules/diff-gaussian-rasterization
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[v3 $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

log "=== 1/4 补 glm 头文件 ==="
if [ ! -f "$DGR/third_party/glm/glm/glm.hpp" ]; then
  rm -rf /tmp/glm.zip /tmp/glm_x
  curl -sL --max-time 240 -o /tmp/glm.zip https://codeload.github.com/g-truc/glm/zip/refs/heads/master
  ls -lh /tmp/glm.zip
  unzip -q -o /tmp/glm.zip -d /tmp/glm_x
  rm -rf "$DGR/third_party/glm"
  mv /tmp/glm_x/glm-master "$DGR/third_party/glm"
fi
[ -f "$DGR/third_party/glm/glm/glm.hpp" ] || { log "glm 仍然缺失"; finish 3; }
log "glm 就位"

log "=== 2/4 编译 rasterizer ==="
pip install --no-build-isolation --force-reinstall --no-deps "$DGR" >> "$LOG" 2>&1
log "rasterizer rc=$?"

log "=== 3/4 校验接口 ==="
python - <<'PY' >> "$LOG" 2>&1
from dataclasses import fields
from diff_gaussian_rasterization import GaussianRasterizationSettings as G
print("HAS_AA", "antialiasing" in [f.name for f in fields(G)])
PY
grep -q "HAS_AA True" "$LOG" || { log "接口校验失败"; finish 4; }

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
