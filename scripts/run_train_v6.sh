#!/bin/bash
# 让新版 render() 兼容旧版 rasterizer 的两返回值，然后训练
set -uo pipefail

LOG=/root/autodl-tmp/v6_train.log
STATUS=/root/autodl-tmp/v6_status.code
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
GR=$GS/gaussian_renderer/__init__.py
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[v6 $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

log "=== 1/3 兼容两返回值 ==="
python - <<'PY' >> "$LOG" 2>&1
import re
p = "/root/autodl-tmp/gs_official/gaussian-splatting-main/gaussian_renderer/__init__.py"
s = open(p).read()
pat = re.compile(r"rendered_image, radii, depth_image = rasterizer\((.*?)\n        \)", re.S)
def repl(m):
    return ("_out_r = rasterizer(" + m.group(1) + "\n        )\n"
            "        rendered_image, radii = _out_r[0], _out_r[1]\n"
            "        depth_image = _out_r[2] if len(_out_r) > 2 else None")
s2, n = pat.subn(repl, s)
open(p, "w").write(s2)
print("PATCHED_BLOCKS", n)
PY
tail -1 "$LOG"

log "=== 2/3 检查 train.py 是否强依赖 depth ==="
grep -n "depth" "$GS/train.py" | head -6 >> "$LOG" 2>&1 || true

log "=== 3/3 训练 ==="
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
