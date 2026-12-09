#!/usr/bin/env bash
# 用 AutoDL A800-80GB 重建 Pipa 3DGS 视觉资产
# A800 与 A100-PCIE 同为 Ampere SM80，算力代号 (8,0)：
#   TORCH_CUDA_ARCH_LIST="8.0"、PyTorch 2.0.1/cu118、CUDA 11.8 全部沿用，无需改动。
#   80GB 显存比 A100-PCIE 40GB 宽裕，3 万步训练更快、 batch 可放大。
#
# 用法（在 AutoDL 网页终端或 SSH 里执行）：
#   bash run_3dgs_a800.sh setup       # 装环境：克隆源码 + conda + 编译 CUDA 扩展 + COLMAP
#   bash run_3dgs_a800.sh preprocess  # 解压数据集 + COLMAP 位姿解算（务必先看注册率）
#   bash run_3dgs_a800.sh train       # 训练 3 万步
#   bash run_3dgs_a800.sh all         # 一条龙
#
# 上传：把仓库 dataset/video/ 里的照片放到 /root/autodl-tmp/pipa_video_3dgs/ 下再跑 preprocess。
set -euo pipefail

ROOT=/root/autodl-tmp
GS="$ROOT/gaussian-splatting"
DATA="$GS/data/pipa"
IMGDIR="$ROOT/pipa_video_3dgs"
ENV=gs

log() { echo "[3dgs] $*"; }

install_env() {
  log "关掉代理：该地区学术加速不支持，代理指向不通会拖死 conda"
  unset http_proxy && unset https_proxy

  log "克隆 3DGS 源码（直连）"
  cd "$ROOT"
  if [ ! -d "$GS/.git" ]; then
    rm -rf "$GS"
    # HTTP/2 在 AutoDL 直连 GitHub 会断流，强制 HTTP/1.1 + 浅克隆
    git -c http.version=HTTP/1.1 clone --depth 1 --recurse-submodules --shallow-submodules \
      https://github.com/graphdeco-inria/gaussian-splatting.git "$GS"
  else
    log "源码已存在且完整，跳过克隆"
  fi

  log "初始化 conda（用 source，避免重开终端）"
  CONDA_BASE="$(conda info --base)"
  source "$CONDA_BASE/etc/profile.d/conda.sh"
  if ! conda env list | grep -q "^$ENV "; then
    conda create -n "$ENV" python=3.8 -y -c conda-forge
  fi
  conda activate "$ENV"

  log "装 PyTorch"
  conda install pytorch==2.0.1 torchvision==0.15.2 pytorch-cuda=11.8 -c pytorch -c nvidia -y

  log "编译两个 CUDA 扩展（A800 架构号也是 8.0）"
  export TORCH_CUDA_ARCH_LIST="8.0"
  cd "$GS"
  pip install submodules/diff-gaussian-rasterization
  pip install submodules/simple-knn
  pip install plyfile tqdm opencv-python tensorboard

  log "装 COLMAP（100 张图用 CPU 版足够）"
  conda install -c conda-forge colmap=3.8 -y

  log "验收环境"
  python -c "import torch; print('CUDA:', torch.cuda.is_available(), 'capability:', torch.cuda.get_device_capability())"
  colmap -h >/dev/null 2>&1 && log "COLMAP OK"
  log "期望看到 CUDA: True  capability: (8, 0)"
}

preprocess() {
  log "解压数据集到 $DATA"
  CONDA_BASE="$(conda info --base)"
  source "$CONDA_BASE/etc/profile.d/conda.sh"
  conda activate "$ENV"
  [ -d "$IMGDIR" ] || { log "找不到 $IMGDIR，先把照片目录上传上去"; exit 1; }
  mkdir -p "$DATA"
  mkdir -p "$DATA/input"
  cp -f "$IMGDIR"/*.jpg "$DATA/input/"   # 照片名 video_0000.jpg ... video_0099.jpg
  log "图片数：$(ls "$DATA/input"/*.jpg | wc -l | tr -d ' ')"

  log "COLMAP 位姿解算"
  cd "$GS"
  python convert.py -s "$DATA"

  log "注册率检查 —— 这一步决定要不要继续训练"
  colmap model_analyzer --path "$DATA/sparse/0" 2>/dev/null | grep -iE "Registered images|mean track length|observations" || true
  REG=$(colmap model_analyzer --path "$DATA/sparse/0" 2>/dev/null | grep -io "Registered images: [0-9]*" | grep -o "[0-9]*" | head -1)
  if [ -n "$REG" ]; then
    log "注册图片数：$REG / 100"
    if [ "$REG" -lt 80 ]; then
      log "低于 80%，先别训练！回去补拍或调 convert.py 的 --quality，否则 splat 会有空洞"
      return 1
    fi
    log "注册率达标，可以继续 train"
  fi
}

train() {
  log "开始训练（3 万步）"
  CONDA_BASE="$(conda info --base)"
  source "$CONDA_BASE/etc/profile.d/conda.sh"
  conda activate "$ENV"
  cd "$GS"
  python train.py -s "$DATA" -m "$DATA/output"
  log "产出：$DATA/output/point_cloud/iteration_30000/point_cloud.ply"
  log "下回 Mac 用 SuperSplat 清理压缩，然后立即关机停 GPU 计费"
}

case "${1:-all}" in
  setup)      install_env ;;
  preprocess) preprocess ;;
  train)      train ;;
  all)        install_env && preprocess && train ;;
  *) echo "用法: bash $0 {setup|preprocess|train|all}"; exit 1 ;;
esac
