#!/usr/bin/env bash
# A100 补齐 3DGS 环境 v2：apt 装 colmap + 编译 CUDA 扩展
# 复用 objectgs 环境（torch 2.1.2+cu118 已装好）
set -uo pipefail

LOG=/root/autodl-tmp/setup_v2.log
log() { echo "[v2] $*"; }

# 文件锁防重复
exec 9>/root/autodl-tmp/.setup_v2.lock
if ! flock -n 9 2>/dev/null; then
  log "另一个实例已在运行，退出"
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive

log "1/3 apt 安装 colmap"
if ! command -v colmap >/dev/null 2>&1; then
  apt-get update -qq >> "$LOG" 2>&1
  apt-get install -y -qq colmap >> "$LOG" 2>&1
fi
command -v colmap && colmap -h >/dev/null 2>&1 && log "colmap OK" || log "colmap FAILED"

log "2/3 编译 CUDA 扩展（算力 8.0）"
source /root/miniconda3/etc/profile.d/conda.sh
conda activate objectgs
export TORCH_CUDA_ARCH_LIST="8.0"
unset http_proxy && unset https_proxy
GS=/root/autodl-tmp/gaussian-splatting
cd "$GS"

python -c "import diff_gaussian_rasterization" 2>/dev/null || {
  log "编译 diff-gaussian-rasterization"
  pip install ./submodules/diff-gaussian-rasterization --no-build-isolation >> "$LOG" 2>&1
}
python -c "import simple_knn" 2>/dev/null || {
  log "编译 simple-knn"
  pip install ./submodules/simple-knn --no-build-isolation >> "$LOG" 2>&1
}

log "3/3 补 Python 依赖"
pip install plyfile tqdm opencv-python tensorboard >> "$LOG" 2>&1

log "验收"
python -c "import torch; print('torch',torch.__version__,'cuda',torch.cuda.is_available(),torch.cuda.get_device_capability())" >> "$LOG" 2>&1
python -c "import diff_gaussian_rasterization, simple_knn, plyfile, cv2; print('ALL_IMPORTS_OK')" >> "$LOG" 2>&1

log "SETUP_V2_DONE"
echo "0" > /root/autodl-tmp/setup_v2_exit.code
