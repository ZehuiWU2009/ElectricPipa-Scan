#!/bin/bash
# 用官方原版 3DGS 训练（SGDC 改造版的 train.py 强依赖语义通道，跑不了标准重建）
# 复用 run_hd_recon.sh 已算好的 COLMAP 位姿：data/pipa_hd/sparse/0
set -uo pipefail

LOG=/root/autodl-tmp/official_train.log
STATUS=/root/autodl-tmp/official_status.code
DATA=/root/autodl-tmp/gaussian-splatting/data/pipa_hd
OUT=/root/autodl-tmp/output_official

log() { echo "[of $(date +%H:%M:%S)] $*" | tee -a "$LOG"; }
finish() { echo "$1" > "$STATUS"; log "结束，状态码 $1"; exit "$1"; }

: > "$LOG"
echo running > "$STATUS"

source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs || finish 2
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
export TORCH_CUDA_ARCH_LIST="8.0"
export CUDA_HOME=/usr/local/cuda

log "=== 0/5 检查已算好的位姿 ==="
ls "$DATA/images" 2>/dev/null | wc -l
ls "$DATA/sparse/0" 2>/dev/null
[ -f "$DATA/sparse/0/images.bin" ] || { log "缺 images.bin"; finish 3; }

log "=== 1/5 下载官方源码 ==="
cd /root/autodl-tmp
curl -sL --max-time 300 -o gs_official.zip https://codeload.github.com/graphdeco-inria/gaussian-splatting/zip/refs/heads/main
curl -sL --max-time 300 -o dgr.zip https://codeload.github.com/graphdeco-inria/diff-gaussian-rasterization/zip/refs/heads/main
curl -sL --max-time 300 -o sknn.zip https://codeload.github.com/camenduru/simple-knn/zip/refs/heads/main
ls -lh gs_official.zip dgr.zip sknn.zip

log "=== 2/5 解压 ==="
rm -rf gs_official
unzip -q -o gs_official.zip -d gs_official
GS=/root/autodl-tmp/gs_official/gaussian-splatting-main
[ -f "$GS/train.py" ] || { log "解压后没有 train.py"; finish 4; }
log "源码就位: $(ls "$GS" | head -6 | tr '\n' ' ')"

log "=== 3/5 装 CUDA 子模块 ==="
rm -rf "$GS/submodules/diff-gaussian-rasterization" "$GS/submodules/simple-knn"
rm -rf /tmp/dgr_x /tmp/sknn_x
unzip -q -o dgr.zip -d /tmp/dgr_x
unzip -q -o sknn.zip -d /tmp/sknn_x
mv /tmp/dgr_x/diff-gaussian-rasterization-main "$GS/submodules/diff-gaussian-rasterization"
mv /tmp/sknn_x/simple-knn-main "$GS/submodules/simple-knn"

log "=== 4/5 编译（A100, SM80）==="
pip install --no-build-isolation -q ./"$GS/submodules/diff-gaussian-rasterization" >> "$LOG" 2>&1
log "rasterizer rc=$?"
pip install --no-build-isolation -q ./"$GS/submodules/simple-knn" >> "$LOG" 2>&1
log "simple_knn rc=$?"
python -c "import diff_gaussian_rasterization, simple_knn; print('EXT_OK')" >> "$LOG" 2>&1
grep -q EXT_OK "$LOG" || { log "扩展导入失败"; finish 5; }

log "=== 5/5 训练 30000 步 ==="
rm -rf "$OUT"
python "$GS/train.py" -s "$DATA" -m "$OUT" --iterations 30000 >> "$LOG" 2>&1
RC=$?
log "train rc=$RC"

PLY="$OUT/point_cloud/iteration_30000/point_cloud.ply"
if [ -f "$PLY" ]; then
  log "产物: $(ls -lh "$PLY")"
  finish 0
else
  log "没有产出 ply"
  finish 6
fi
