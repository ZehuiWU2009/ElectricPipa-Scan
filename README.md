# ElectricPipa scan

The photographs and the reconstruction that came out of them, for the 3D
Gaussian Splatting model of my Pipa that the app shows on its viewing page.

The model in the app is not a mesh. It is a splat: a few hundred thousand
Gaussian blobs, each with a position, a colour and an opacity, which the
device renders from any angle and which you can turn and zoom. It was made
from photographs taken while the camera circled the hanging instrument, and this repository
holds the photographs, the pipeline that turned them into a splat, and the
result.

## What is here

| | Content | Size |
|---|---|---|
| `dataset/` | The photographs the reconstruction was made from | 80 MB |
| `scripts/` | The capture plan, the reconstruction scripts and the mask pipeline | 216 KB |
| `output/` | The reconstruction: splat files, the viewer, the part annotations | 26 MB |

## The photographs

Two sets, and the second is the one the model was made from.

| Directory | Frames | Resolution | Where it was shot |
|---|---|---|---|
| `dataset/hd/` | 115 | 1080 × 1920 | On a rooftop, taken from a video |
| `dataset/video/` | 100 | 1180 × 2740 | Indoors, against a grey backdrop |

**`dataset/hd/` is the one the reconstruction came from.** It was cut from a
video shot on the rooftop, 115 frames at 1080 × 1920, and it is what
`scripts/run_hd_recon.sh` trains on. The frames run around the instrument and
come back to where they started, so the sequence closes.

**`dataset/video/` was the earlier attempt**, photographed indoors against a
grey backdrop: 100 frames at 1180 × 2740. It is the one
`scripts/run_3dgs_a800.sh` expects. It is kept here because it is the cleaner
of the two and worth having.

The frames are numbered in the order they were taken, so `hd_0000.jpg` is the
first one and `hd_0114.jpg` the last.

Nothing is in the frames but the instrument. The rooftop set shows the
balcony it was shot on — a railing, a window, the wall of the building, other
blocks in the distance — but no person, no hand and no readable sign.

## How the reconstruction runs

The training was done on a rented GPU, not on the laptop. `scripts/` holds
the scripts that drive it:

| Script | What it does |
|---|---|
| `alpha6000_capture_plan.md` | Bilingual shooting plan: body settings, lighting, the hanging setup, the angle table |
| `pipa_capture_plan_v2.md` | The revised plan for the video set |
| `run_hd_recon.sh` | The reconstruction from the rooftop frames: COLMAP for the poses, then 30 000 steps of 3DGS |
| `run_3dgs_a800.sh` | The same for the indoor frames, on an A800 |
| `reconstruct_a100.sh` | The earlier run on an A100 |
| `mask_pipeline/` | The masking pipeline: the green key, the patch that teaches the trainer to use the mask |
| `AutoDL_A100_runbook.md` | The runbook for the rented machine |

The plan matters as much as the frames. A Pipa is about a metre long, its
finish is glossy, and it has 24 frets and four thin strings, which makes it
one of the harder things to photograph for this kind of reconstruction. The
plan says why every setting is what it is: the exposure is locked because
automatic exposure leaves patches in the result, the polariser is on because
a highlight on lacquer is read as geometry, the focus is locked once because
a focus that hunts between frames loses the matches, and the Pipa hangs still
from a clothesline while the camera circles it.

The pipeline refuses to train on a bad reconstruction. `run_hd_recon.sh`
stops if fewer than 80 per cent of the frames were registered by COLMAP,
because a training run on a model that lost most of its cameras is a lot of
GPU time spent on nothing.

## Camera setup

![Pipa 3DGS camera positions and lighting](scripts/pipa_3dgs_camera_setup.svg)

The Pipa hung still from a clothesline while the α6000 orbited it on a tripod
in 15° steps. Two softboxes stayed fixed at 45° left and right, and a CPL
filter held down the glare on the lacquer. Three elevations — level, +30° and
−30° — each made a full 360° orbit, with a +60° pass to fill gaps, a close-up
set for the head and pegs, and a short frontal shift pass for parallax. The
clothesline and clips are removed in post. The full angle table is in
`scripts/alpha6000_capture_plan.md`.

## The result

`output/` holds what came out:

| File | What it is |
|---|---|
| `pipa_splat_viewer.html` | The viewer the app uses on the viewing page: a self-contained page with the splat data embedded as base64, so it needs nothing at runtime |
| `pipa_clean_v1_colorfix.splat` | The cleaned splat, with the colours corrected |
| `pipa_clean_v2_norope.splat` | The same without the stray rope geometry |
| `pipa_clean_v1.splat` | The first cleaned version |
| `pipa_min_annotated_demo.html` | The same viewer with the part annotations in it |
| `pipa_11part_settings.json` | Where the eleven parts of the instrument are, and how the viewer should draw them |

The parts are the eleven pieces the viewing page can point at — the head, the
pegs, the neck, the frets, the strings and so on. The annotations are kept
apart from the splat on purpose: a click lands on the splat and the
annotation says what was hit, so the two can be changed independently.

## Licence

CC BY 4.0 for the photographs and the results. See `LICENSE`.

---

# ElectricPipa 扫描数据

观琴页上那个 3D 高斯泼溅（3DGS）琵琶模型的照片与重建结果。

App 里那个模型不是网格，是一片泼溅：几十万个高斯小斑点，每个带着位置、颜色和不透明度，由设备从任意角度渲染，可以转、可以缩放。它是让相机绕着挂在晾衣绳上的实琴拍一圈重建出来的，这个仓库里放的就是那些照片、把照片变成泼溅的流程，以及结果。

## 里面有什么

| | 内容 | 体积 |
|---|---|---|
| `dataset/` | 重建所用的照片 | 80 MB |
| `scripts/` | 拍摄计划、重建脚本与掩膜流程 | 216 KB |
| `output/` | 重建结果：泼溅文件、查看器、部位标注 | 26 MB |

## 照片

两套，第二套是做出来模型的那套。

| 目录 | 帧数 | 分辨率 | 拍摄地点 |
|---|---|---|---|
| `dataset/hd/` | 115 | 1080 × 1920 | 天台上，从一段视频里抽的 |
| `dataset/video/` | 100 | 1180 × 2740 | 室内，灰色幕布前 |

**`dataset/hd/` 是重建所用的那套。** 从天台上拍的一段视频里抽了 115 帧，`scripts/run_hd_recon.sh` 训练用的就是它。帧绕着琴走一圈又回到起点，序列是闭合的。

**`dataset/video/` 是早先的尝试**，室内灰色幕布前拍的，100 帧、1180 × 2740，`scripts/run_3dgs_a800.sh` 用的是它。留着是因为两套里它更干净。

帧按拍摄顺序编号，`hd_0000.jpg` 是第一张，`hd_0114.jpg` 是最后一张。

画面里除了琴什么都没有。天台那套能看到拍摄的那个阳台——栏杆、窗户、楼房的墙面、远处的其他楼——但没有人、没有手、也没有可读的文字。

## 重建怎么跑

训练是在租来的 GPU 上做的，不在笔记本上。`scripts/` 里是驱动它的脚本：

| 脚本 | 做什么 |
|---|---|
| `alpha6000_capture_plan.md` | 中英双语拍摄清单：机身设置、灯光、悬挂与环绕机位、角度表 |
| `pipa_capture_plan_v2.md` | 视频那套的修订版清单 |
| `run_hd_recon.sh` | 从天台那批帧做重建：先用 COLMAP 解位姿，再跑 3 万步 3DGS |
| `run_3dgs_a800.sh` | 室内那批的同样流程，跑在 A800 上 |
| `reconstruct_a100.sh` | 更早一次在 A100 上的运行 |
| `mask_pipeline/` | 掩膜流程：绿幕、给训练器打掩膜补丁的那一步 |
| `AutoDL_A100_runbook.md` | 租来的那台机器的操作手册 |

清单和照片一样重要。琵琶长约一米、漆面反光、有 24 品和四根细弦，是这类重建里最难拍的东西之一。清单说明了每个设置为什么是那个值：曝光要锁死，因为自动曝光会在结果上留下斑块；偏振镜要装上，因为漆面的高光会被当成几何；焦点一次锁住，因为焦点在帧之间游走会丢掉匹配；琴挂在晾衣绳上不动，相机绕琴走满一圈。

流程会拒绝在坏结果上训练。`run_hd_recon.sh` 在 COLMAP 注册率低于 80% 时会停掉，因为在一台丢掉了大半相机的模型上训练，只等于白烧 GPU。

## 相机位与灯光布置

![Pipa 3DGS 相机位与灯光布置](scripts/pipa_3dgs_camera_setup.svg)

Pipa 挂在晾衣绳上固定不动，α6000 架在三脚架上绕琴按 15° 步进环绕 360°；两盏柔光箱左右各 45° 固定，CPL 压住漆面高光。水平、俯视 +30°、仰视 −30° 三档各绕一整圈，另有 +60° 补空洞、琴头弦轴特写组，以及正面平移补视差。晾衣绳与挂夹后期排除。完整角度表见 `scripts/alpha6000_capture_plan.md`。

## 结果

`output/` 里是产出的东西：

| 文件 | 是什么 |
|---|---|
| `pipa_splat_viewer.html` | 观琴页用的查看器：一段自包含的页面，泼溅数据以 base64 内嵌其中，运行时不依赖任何东西 |
| `pipa_clean_v1_colorfix.splat` | 清理并修正过颜色的泼溅 |
| `pipa_clean_v2_norope.splat` | 同上，去掉了多余的绳状几何 |
| `pipa_clean_v1.splat` | 第一版清理结果 |
| `pipa_min_annotated_demo.html` | 同一套查看器，带上部位标注 |
| `pipa_11part_settings.json` | 琴上十一个部位的位置，以及查看器该怎么画它们 |

部位是观琴页能指出的十一个部件——琴头、弦轴、琴颈、品、琴弦等等。标注与泼溅分开存是有意的：点击落在泼溅上，由标注说明碰到的是什么，这样两者可以各自改。

## 许可

照片与结果均为 CC BY 4.0，见 `LICENSE`。
