#!/usr/bin/env bash
# 在佛山 A100 上补齐 3DGS 环境：复用 objectgs 环境（torch 2.1.2+cu118 已装）
# 只做两件事：装 COLMAP + 编译两个 CUDA 扩展
set -euo pipefail

GS=/root/autodl-tmp/gaussian-splatting
CONDA_BASE=/root/miniconda3
ENV=objectgs

log() { echo "[setup-a100] $*"; }

# 文件锁：防止被重复启动时多个 conda/pip 并发破坏环境
exec 9>/root/autodl-tmp/.setup_a100.lock
if ! flock -n 9; then
  echo "另一个 setup_a100 已在运行，本实例退出"
  exit 0
fi

source "$CONDA_BASE/etc/profile.d/conda.sh"
conda activate "$ENV"

# 国内网络：关掉代理，COLMAP 走 conda-forge
unset http_proxy && unset https_proxy

log "装 COLMAP"
if ! command -v colmap >/dev/null 2>&1; then
  conda install -c conda-forge colmap=3.8 -y
else
  log "COLMAP 已存在，跳过"
fi

log "编译CUDA扩展（A100 算力代号 8.0）"
export TORCH_CUDA_ARCH_LIST="8.0"
export DISTUTILS_USE_SDK=1
cd "$GS"

if ! python -c "import diff_gaussian_rasterization" 2>/dev/null; then
  log "编译 diff-gaussian-rasterization"
  pip install ./submodules/diff-gaussian-rasterization --no-build-isolation
else
  log "diff-gaussian-rasterization 已装"
fi

if ! python -c "import simple_knn" 2>/dev/null; then
  log "编译 simple-knn"
  pip install ./submodules/simple-knn --no-build-isolation
else
  log "simple-knn 已装"
fi

log "补 Python 依赖"
pip install plyfile tqdm opencv-python tensorboard 2>&1 | tail -5

log "验收"
python -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_capability())"
python -c "import diff_gaussian_rasterization, simple_knn, plyfile, cv2; print('ALL IMPORTS OK')"
colmap -h >/dev/null 2>&1 && log "COLMAP OK"
log "SETUP_DONE"
