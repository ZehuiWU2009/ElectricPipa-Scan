# AutoDL 佛山区 A100 重建 Pipa 3DGS 视觉资产

目标机器：佛山区 / 179机，A100-PCIE-40GB × 1，数据盘 76.3G，按量计费。
本机没有 CUDA，以下命令全部在这台云机器上执行，Mac 端只负责上传照片和下载结果。

这份 runbook 只做一件事：把照片变成一份干净的 Pipa splat 视觉资产。
观琴页的点击交互走 `App/PipaPartAnnotations.swift` 的解析锚点，不读取任何高斯标签，
所以**不需要语义打标**。如果将来决定做「高斯级精确高亮」，再启用
`FlashSplat_tagging_ON_HOLD.md` 那份搁置清单。

---

## 0. 开机前先做两件事

1. **先开机，别让实例被释放。** 控制台显示这台机器「6天19小时后释放」，顶部红字写明连续关机 15 天会释放实例且数据清空不可恢复。开机使用一次即可重置连续关机计时。要长期放着就先续费。
2. **算清成本。** 按量计费下，关机状态不收 GPU 费，只收数据盘存储费。只有 COLMAP 和训练两步需要正常开机，A100 训练 3 万步约 12 至 18 分钟，整轮 GPU 计费时间通常在 40 分钟以内。

---

## 1. 一次性装环境

镜像选 **Miniconda3 / Python 3.8(ubuntu20.04) / CUDA 11.8**。A100 是 Ampere 架构，算力代号 8.0，后面编译扩展要用到这个数。

```bash
# GitHub 加速，AutoDL 自带学术资源加速
source /etc/network_turbo
cd /root/autodl-tmp
git clone --recursive https://github.com/graphdeco-inria/gaussian-splatting.git

# 初始化 conda，执行后重开终端
conda init bash
```

重开终端后继续：

```bash
conda create -n gs python=3.8 -y
conda activate gs

# 装 torch 时必须关掉学术加速，否则 conda 报 ProxyError
unset http_proxy && unset https_proxy
conda install pytorch==2.0.1 torchvision==0.15.2 pytorch-cuda=11.8 -c pytorch -c nvidia -y

# 编译 3DGS 的两个 CUDA 扩展
export TORCH_CUDA_ARCH_LIST="8.0"
cd /root/autodl-tmp/gaussian-splatting
pip install submodules/diff-gaussian-rasterization
pip install submodules/simple-knn
pip install plyfile tqdm opencv-python tensorboard

# COLMAP，Pipa 这种 120 张图的小场景用 CPU 版足够
conda install -c conda-forge colmap=3.8 -y
```

**验收环境**，两条都要过再往下走：

```bash
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_capability())"
# 期望 True 和 (8, 0)
colmap -h          # 应有输出
```

如果编译扩展时报 `no kernel image is available for execution on the device`，就是架构号没写上，重跑那两行 `export TORCH_CUDA_ARCH_LIST="8.0"` 加 `pip install --force-reinstall --no-cache-dir`。

---

## 2. 上传照片并重建

按 `alpha6000_capture_plan.md` 拍够 120 张后，用 FileZilla 把 JPEG 传到：

```
/root/autodl-tmp/gaussian-splatting/data/pipa/input/
```

文件名保持连续编号，例如 `000.jpg` 至 `119.jpg`。RAW 不用传，COLMAP 只读 JPEG。

```bash
cd /root/autodl-tmp/gaussian-splatting
conda activate gs

# COLMAP 位姿解算，结果落在 data/pipa/sparse/0/
python convert.py -s data/pipa

# 训练
python train.py -s data/pipa -m data/pipa/output
```

**现场验收**，`convert.py` 跑完先别急着训练，看 `data/pipa/sparse/0/images.bin` 对应的注册图片数。应接近 120 张，低于 80% 就回看拍摄质量，模糊或重叠不够就补拍。这一关不过，后面全是返工。

训练产出：

```
data/pipa/output/point_cloud/iteration_30000/point_cloud.ply
data/pipa/output/cameras.json
```

下回 Mac 进入下一步。跑完立刻关机，停止 GPU 计费。

---

## 3. Mac 上用 SuperSplat 清理压缩

训练出的 PLY 是原始 splat，带飘浮物和背景噪声。浏览器打开 https://superspl.at 把 PLY 拖进去：

1. **清理**：用框选和笔刷删掉琴身以外的飘浮高斯，裁掉背景，留纯琴身。
2. **校正**：转到正面，把琴摆正、居中。点击锚点相对琴身定义，摆正后红点才贴得准。
3. **压缩导出**：导出 SPZ 或 SOG，体积通常是原始 PLY 的十分之一以下。Pipa 建议控制在 1–2 百万高斯以内，移动端才流畅。
4. **本地处理**：PLY 不上传服务器，除非主动点 Publish。

SuperSplat 3.0 起走 WebGPU，需 Chrome、Edge 或 Safari 26 以上；系统太旧用 v2 分支的 WebGL2 版本。

---

## 4. 验收与接入

1. 用 SuperSplat 或网页 viewer 打开压缩文件，逐视角看琴身是否干净、有无缺失。
2. 把 SPZ 或 SOG 放进 App 资源目录；原始 PLY 留在 `Scanning/` 下不进 App 包。
3. iOS 端由 Metal splat 渲染器加载，点击命中走 `App/PipaPartAnnotations.swift` 的解析代理，与 splat 内容解耦。渲染器接入不在本 runbook 范围内。

---

## 5. 已知坑，按踩坑概率排序

1. **conda ProxyError** — 装 torch 前必须 `unset http_proxy && unset https_proxy`，但克隆 GitHub 前要 `source /etc/network_turbo`，两个操作顺序别反。
2. **无卡模式装环境被 Killed** — 无卡模式内存偏小，`conda create` 或编译扩展时可能被系统杀掉。遇到就正常开机重试。
3. **扩展编译的架构号** — A100 是 8.0，不是 4090 的 8.9。写错会报 no kernel image。
4. **注册率不够** — COLMAP 注册图片少于 80% 就别训练，回去补拍，否则 splat 会有空洞。
