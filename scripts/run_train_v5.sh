#!/bin/bash
# 去掉 gaussian_renderer 里传向旧版 rasterizer 的 antialiasing 参数，然后训练
set -uo pipefail

LOG=/root/autodl-tmp/v5_train.log
STATUS=/root/autodl-tmp/v5_status.code
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
GR=$GS/gaussian_renderer/__init__.py
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[v5 $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

log "=== 1/3 去掉 antialiasing 参数 ==="
[ -f "$GR.bak" ] || cp "$GR" "$GR.bak"
python - <<'PY' >> "$LOG" 2>&1
import re
p = "/root/autodl-tmp/gs_official/gaussian-splatting-main/gaussian_renderer/__init__.py"
s = open(p).read()
before = s.count("antialiasing")
s = re.sub(r",\s*\n\s*antialiasing\s*=\s*pipe\.antialiasing\s*,?", "", s)
s = re.sub(r",\s*antialiasing\s*=\s*pipe\.antialiasing", "", s)
open(p, "w").write(s)
print("REFS_BEFORE", before, "REFS_AFTER", s.count("antialiasing"))
PY
tail -2 "$LOG"

log "=== 2/3 训练 ==="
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
