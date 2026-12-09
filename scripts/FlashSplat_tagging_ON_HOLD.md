# FlashSplat 打标配置清单

> **状态（2026-11-16）：暂不需要，搁置。**
> 观琴页的点击交互已由 `PipaPartAnnotations.swift` 的解析锚点 + `Pipa3DBrowseView.swift`
> 的红点覆盖层完整实现，不读取任何高斯标签。本清单和下面的
> `AutoDL_A100_runbook.md`、`export_labels.py` **只在一种情况下才需要启用**：
> 决定给 splat 做「高斯级精确高亮」，即点中部位后把恰好属于该部位的高斯染色。
> 仅把 splat 当作视觉外壳、交互仍走红点时，整套打标流程可跳过，A100 也不用开。

用途：给 Pipa 的 3DGS splat 打上部位语义 ID，供 `PipaPartAnnotations.swift` 的点击交互读取。
只给大块部位打标，细部交给解析代理，理由见文末「打标范围」。

本清单基于 FlashSplat 官方仓库 `florinshen/FlashSplat`（ECCV 2024，GitHub 270 star）。
仓库 README 的 Installation 一节是空的，详细教程仍列在 TODO 里，所以下面把
**仓库确认存在的文件/脚本**和**需要根据现场输出核对的推断步骤**分开标记。
标 `[确认]` 的是我在仓库文件树里核实过的，标 `[核对]` 的是按脚本命名推的流程。

> **2026-11-16 更新：实际跑在 AutoDL 佛山区 A100 40GB 上。**
> 完整可执行命令见 `AutoDL_A100_runbook.md`，标签导出用 `export_labels.py`。
> 下面第 1、2、3 节的参数已在源码层面逐条核实，早期按脚本名推断的写法有错，
> 已就地修正。三处关键更正：`objremoval.py` 没有 `--mask_path`，mask 目录走
> `--object_path`；mask 必须是单通道灰度 ID 图，不是彩色图；脚本不产出带标签
> PLY，标签在 `all_counts` 张量里要靠 `export_labels.py` 导出。

---

## 0. 环境前提

- 有 CUDA 显卡的机器。本机 Mac 跑不了，用 AutoDL 佛山区 A100 40GB，配置见 runbook。
- Python 3.8、PyTorch 2.0.1 配 CUDA 11.8；A100 架构代号 8.0，编译扩展要指定。
- 先有一份训练好的原始 3DGS 场景，也就是 `train.py` 产出的 PLY 加 `cameras.json`。
  没有这一步就不要进入打标，FlashSplat 不负责重建。

## 1. 安装

仓库自带两个 submodule，必须递归拉取，否则渲染器缺失：

```bash
git clone --recursive https://github.com/florinshen/FlashSplat.git
cd FlashSplat
pip install -r requirements.txt     # [核对] 仓库根目录未见 requirements.txt，先 ls 确认实际依赖文件
pip install pytorch-lightning
```

`[确认]` 仓库根目录有 `submodules/`、`.gitmodules`、`gaussian_renderer/`、`scene/`、
`arguments/`、`utils/`、`lpipsPyTorch/`。如果 `git clone` 忘了 `--recursive`，补：

```bash
git submodule update --init --recursive
```

如果根目录确实没有 requirements.txt，就按 3DGS 原仓库的常规依赖装：
`torch torchvision numpy Pillow scipy tqdm opencv-python plyfile`.

## 2. 准备 2D mask [核对]

FlashSplat 的输入是「若干视角的 2D 分割掩码」。仓库里 `generate_mask.py` 和
`colormask.py` 是这一步的入口，但 README 没有给参数表。执行前先读这两个文件的
argparse 定义，以实际参数为准：

```bash
python generate_mask.py --help
python colormask.py --help
```

**mask 必须是单通道灰度 ID 图，不是彩色图。** 源码里 `obj_num > 1` 时直接把像素值
当对象 ID，并断言最大像素值小于 `obj_num`。若画成彩色图，红色像素 255 会当场断言失败。

mask 目录约定：`<source_path>/object_mask/<图片名>.png`，文件名与 `input/` 里的
训练图同名、只换扩展名，每张图一张。灰度 ID 映射如下：

| 部位 | PipaPart rawValue | 像素 ID |
|---|---|---|
| 背景 | 无 | 0 |
| 面板 | `soundboard` | 1 |
| 背板 | `back` | 2 |
| 琴头 | `head` | 3 |
| 琴颈 | `neck` | 4 |
| 琴腹侧板 | `body` | 5 |

五个部位分次用 SAM 点出二值 mask，再按 2→5→4→3→1 的优先级贴进一张全零图合成
ID 图。官方 `generate_mask.py` 写死了作者的 SAM 权重路径、mask 输出目录和一组羊角
场景的提示点，不能直接用，详见 runbook 第 3 节。Pipa 的漆面反光和四根细弦容易被
SAM 误分，必须由人确认后再进下一步。

## 3. 打标 [确认，源码逐条核对]

仓库根目录有 `objremoval.py`、`full_eval.py`、`full360_render.py`、`convert.py`、
`find_points.ipynb`。**`objremoval.py` 没有 `--mask_path` 这个参数**，mask 目录
通过 `--object_path` 指定，默认名 `object_mask`，挂在 `--source_path` 下。
实际命令见 runbook，形式为：

```bash
python objremoval.py -s <数据根目录> -m <训练输出目录> \
  --object_path object_mask --obj_num 6 --slackness 0.4 --view_num 120 --skip_test
```

从源码确认的其他参数：`--iteration` 默认 -1、`--skip_train`、`--skip_test`、
`--quiet`、`--slackness` 默认 0.0、`--view_num` 默认 10、`--obj_num` 默认 1、
`--obj_id`（要移除的对象 id 列表）。`slackness` 就是论文里的背景偏置 gamma，
设 0.4 能把 mIoU 从 92.3% 提到 94.2%。

**别用 `colormask.py`**：它的 `multi_instance_opt` 写成
`enumerate(all_contrib, desc="multi-view optimize")`，`enumerate` 不接受 `desc`
关键字，一跑就 TypeError。`objremoval.py` 里同名函数是正确的 `enumerate(tqdm(...))`。

**产出不是带标签的 PLY。** 得到的是 `used_count/view_num_XXX_objnum_XXX.pth`，
里面是 `all_counts` 张量，形状 `[obj_num, 高斯数]`；视觉化结果在 `renders/` 和
`removal_XXX/`。要拿到带语义 ID 的 PLY，跑 `export_labels.py` 把标签写进新的
`semantic_id` 属性。官方论文报告累积这一步约 26 秒、标签分配 0.4 毫秒，
比迭代法快约 50 倍，峰值显存仅 8GB。

## 4. 验收

1. 用 `python render.py` 渲染上色后的场景，逐视角看标签边界是否贴住部位。
2. 重点检查琴头与琴颈交界、面板与琴腹侧缘交界，这两处最容易串色。
3. 标签串到背景的高斯要清掉，否则点击空白处会误报部位。
4. 验收通过后导出 SPZ 或 SOGS 供 iOS 端加载。原始 PLY 留在 `Scanning/` 下不进 App 包。

## 5. 打标范围：为什么细部不交给 FlashSplat

| 部位类别 | 处理方式 | 原因 |
|---|---|---|
| 面板、背板、琴头、琴颈、琴腹侧缘 | FlashSplat 打标 | 面积大，2D mask 可靠，串色好检查 |
| 相 6 个、品 24 个、四根弦、山口、覆手、弦轴、弦槽 | `PipaPartAnnotations.swift` 解析代理 | 尺寸在毫米级，SAM 分不出来，3DGS 标签必然糊；解析几何命中稳定且能精确到你按的是第几品 |

这是混合方案：语义层里大块走高斯标签，细部走几何代理，两边共用
`PipaPart` 的 rawValue 作为唯一 ID，点击时先查几何代理，未命中再查高斯标签。

## 6. 已知坑

- `stopRows` 的 index 0 是山口，1 至 6 是六个相，7 至 30 是二十四个品，31 是琴腹末端延伸位。
  给部位编号时不要从 0 数成 25 个品。
- 四根弦在 `PipaTuning` 里 index 0 是缠弦、3 是子弦，和结构图从左到右的子、中、老、缠相反。
  `PipaPartAnnotations.stringPart(_:)` 已经做了这层翻转，别在别处再翻一次。
- FlashSplat 依赖原始 3DGS 的相机参数。如果重建时改过坐标系或缩放，打标和代理层会错位，
  这时以代理层为准，重新导出一次带标签的 PLY。
