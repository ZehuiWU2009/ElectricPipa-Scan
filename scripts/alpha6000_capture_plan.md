# α6000 Pipa Capture Plan

Goal: produce a set of RGB photographs with complete coverage, consistent exposure and no motion blur for 3D Gaussian Splatting. A Pipa is about a metre long, has a glossy lacquer finish, 24 frets and four thin strings, which makes it one of the harder subjects to photograph for this kind of reconstruction. Follow the steps below.

Camera specs come from Sony's official ILCE-6000 page: 24.3 MP APS-C, ISO 100–25600, electronic shutter from 1/4000 s to 30 s, burst up to 11 fps, no in-body stabilisation, and about 360 shots per NP-FW50 battery.

## 1. Camera settings

| Item | Setting | Why |
|---|---|---|
| Exposure mode | M manual | Exposure must stay identical across the set; auto exposure leaves patches in the 3DGS result |
| ISO | 100 fixed | Lowest noise; slow shutter on a tripod does not need high gain |
| Aperture | f/8 to f/11 | Keeps the whole instrument sharp; do not shoot wide open |
| Shutter | Metered, usually 1/4 to 2 s | Fine on a tripod; turn off stabilisation (the body has none) and lens OSS |
| White balance | Manual preset, locked | Auto white balance drifts colour as the camera moves around |
| Focus | MF, locked after one focus pull | Stops the focus plane jumping between frames |
| Format | RAW + JPEG fine | RAW keeps headroom; JPEG goes straight into COLMAP |
| Drive | Single shot, no burst | Every position needs a steady pause; burst only adds duplicate frames |
| Flash | Off, continuous soft light only | Flash makes brightness jump between adjacent frames |
| STEADYSHOT | Off | No in-body stabilisation on this body; turn off lens OSS too |

Lens: prefer a 35 mm equivalent prime such as the E 30 mm F3.5 Macro. Otherwise use the 16–50 mm kit lens at 35 mm or longer and never touch the zoom ring. Avoid the 16 mm end; wide angles stretch both ends of the instrument.

## 2. Physical setup

- Pipa mount: hang the Pipa vertically from a clothesline with clips; it never turns and never changes pose. Clip the head so the body hangs straight and still. The clothesline and clips are removed in the mask later, so keep them plain black or white.
- Camera motion: put the α6000 on a tripod and circle the fixed Pipa in 15° steps through a full 360°. Wait for the camera to settle at each position, and change camera height by tier A/B/C/D/E. Do not touch the zoom ring.
- Backdrop: plain green screen, pulled taut with no creases. No checks, text or clutter.
- Lighting: two softboxes fixed at 45° left and right; they do not move with the camera. Do not point bare lights at the lacquer.
- Polariser: fit a CPL and rotate it to minimum lacquer glare. This is the decisive step for a Pipa. If the glare stays, 3DGS reads it as geometry and it shows up from other angles.
- Specular highlights: the fretboard covering and four strings are metal or nylon and give small bright points. That is acceptable; there is no need to kill every highlight.

## 3. Positions and angle table

The Pipa hangs still from a clothesline while the camera circles it through 360°. Three elevations make a full orbit each, 12 groups of 24 frames, with the lights fixed throughout.

| Group | Camera elevation | Orbit step | Frames | Coverage |
|---|---|---|---|---|
| A | Level 0° | 15° | 24 | Full front view, body outline, four sides |
| B | Elevated +30° | 15° | 24 | Top, frets, fretboard covering and strings |
| C | Low −30° | 15° | 24 | Back, ribs and lower belly |
| D | Level close-up | 15° | 24 | Head, pegs, nut and upper frets |
| E | Elevated +60° | 30° | 12 | Top of the body and neck transition, fills gaps between A and B |
| F | Frontal shift | 5 lateral camera positions | 12 | Close parallax to help COLMAP solve depth |

This shoot produced 167 frames, with 157 registered by COLMAP (94%). Do not start training with fewer than 80 frames or below an 80% registration rate; a long thin subject like a Pipa needs more views than a normal still life.

Framing at each position:

- The instrument fills 70 to 80 per cent of the frame height, with margin on all sides; never crop the head.
- Groups A/B/C show the whole instrument; group D frames only the upper head.
- Wait for the camera to settle at each position before shooting.
- After each orbit, review three frames at 100% to check that the strings and frets are sharp. Retake the orbit if they are soft.

## 4. Shooting order

1. Clip the Pipa to the clothesline and check that it hangs straight and still; mount the camera, lock all settings, and take a test frame to check exposure and framing.
2. Fit the CPL, rotate it to minimum lacquer glare, lock it, then fine-tune exposure compensation.
3. Group A: one full orbit, review every six frames.
4. Group B: one full orbit, watch that the elevated angle does not let the head hide the belly.
5. Group C: one full orbit; the clothesline and clips may appear and are removed in the mask later.
6. Group D: head close-up on the tele or macro end of the 16–50 mm, still a full orbit.
7. Groups E and F as fill.
8. Shoot one plain green-screen background frame for keying.
9. Copy the card and make two backups; never rely on a single card.

## 5. Power and storage

The NP-FW50 is rated for about 360 shots, but slow shutters and playback drain it faster. Bring three batteries or a power adapter. RAW+JPEG runs about 25 to 35 MB per frame, so 167 frames take roughly 5 to 6 GB. Use an SDXC card of at least 32 GB.

The α6000 can charge over USB in camera, but charging while shooting adds heat and can slow writes, so rely on spare batteries on site.

## 6. Check on site, right away

Do not wait until you get home. Run COLMAP on a small laptop:

```bash
colmap automatic_reconstructor --workspace_path <workspace> --image_path <images> \
  --camera_model PINHOLE --quality HIGH
```

Check two numbers:

- Registered frames: of the 167 frames, expect close to 157; below 80% means too little overlap or too many blurred frames.
- Reprojection error: mean under 1 pixel; retake frames that are clearly worse.

Only start training once both pass; otherwise the whole run is rework.

## 7. After training: clean and compress in SuperSplat (Mac)

The trained PLY is a raw splat with floaters and background noise. Load it into SuperSplat at https://superspl.at on a Mac:

1. **Clean**: delete floaters outside the instrument with the box and brush tools, and crop the background. Keep the Pipa only.
2. **Align**: turn to the front and centre the Pipa. The click anchors in the viewing page are defined relative to the instrument, so the red dots line up only after it is straight.
3. **Export compressed**: export SPZ or SOG, typically under one tenth of the raw PLY. For a small object like a Pipa, stay within 1 to 2 million Gaussians for smooth mobile rendering.
4. **Keep it local**: the PLY is not uploaded unless you click Publish. Do not click it if you want the files to stay on your machine.

SuperSplat 3.0 uses WebGPU and needs Chrome, Edge or Safari 26 or later; on an older system use the v2 WebGL2 build.

> FlashSplat tagging is not needed. Tap hit testing on the viewing page uses the analytic anchors in `App/PipaPartAnnotations.swift`, not Gaussian labels; highlights are 2D dot overlays. SPZ/SOG drops custom attributes, which does not affect the purely visual shell. The tagging workflow in `FlashSplat_tagging_ON_HOLD.md` is on hold.

## 8. How it connects to the backend

Put the frames in `images/` and feed the COLMAP result straight into 3DGS training. Clean and compress the trained PLY in SuperSplat as in section 7, then export SPZ or SOG as the iOS visual asset. On iOS the Metal splat renderer loads that file, while tap hit testing still uses the analytic proxy in `App/PipaPartAnnotations.swift`, so the two are decoupled.

---

# α6000 Pipa 三维重建拍摄清单

目标：给 3DGS 重建提供一组覆盖完整、曝光一致、无运动模糊的 RGB 照片。
Pipa 长约 1 米、漆面反光、有 24 品和四根细弦，是最难拍的一类物体，按下面执行。

相机规格依据 Sony 官方 ILCE-6000 页面：24.3MP APS-C，ISO 100–25600，
电子快门 1/4000 至 30 秒，连拍最高 11fps，机身**不带防抖**，NP-FW50 约 360 张续航。


## 1. 机身设置

| 项目 | 设置 | 原因 |
|---|---|---|
| 曝光模式 | M 手动 | 全场曝光必须一致，自动曝光会让 3DGS 出斑块 |
| ISO | 100 固定 | 最低噪点，三脚架慢门不需要高感 |
| 光圈 | f/8 至 f/11 | 保证全琴前后景深，别用最大光圈 |
| 快门 | 由测光定，通常 1/4 至 2 秒 | 三脚架拍摄，慢门没问题；**必须关机身防抖**（本来也没有）和镜头 OSS |
| 白平衡 | 手动预设，全场锁死 | 自动白平衡会随视角漂移颜色 |
| 对焦 | MF 手动，一次对焦后锁住 | 防止不同张焦点前后跳 |
| 文件格式 | RAW + JPEG 细 | RAW 留后期余地，JPEG 直接进 COLMAP |
| 驱动模式 | 单张，不用连拍 | 每个机位都要停稳再拍，连拍只会产生一堆重复帧 |
| 闪光灯 | 关闭，只用常亮柔光 | 闪光会造成相邻帧亮度跳变 |
| STEADYSHOT | 关 | 官方规格不支持机身防抖，镜头 OSS 也一并关 |

镜头：优先 35mm 等效定焦，如 E 30mm F3.5 微距。没有就用套机 16–50mm，
把焦段固定在 35mm 以上，**全程不动变焦环**。避免 16mm 端，广角会让琴身两端拉伸变形。

## 2. 现场布置

- Pipa 固定：琴竖直挂在晾衣绳上，全程不转动、不换姿势。用挂夹夹住琴头，
  让琴身自然下垂保持稳定；晾衣绳与挂夹全是后期 mask 要排除的对象，颜色尽量纯黑或纯白。
- 相机运动：α6000 架上三脚架，绕着固定的 Pipa 按 15° 步进走满 360°。
  每停一个机位等手稳再拍，相机高度按 A/B/C/D/E 分档调整，全程不动变焦环。
- 背景：纯色绿幕，布面拉平不要起皱。不要有格子、文字、杂物。
- 灯光：两盏柔光箱左右各 45 度固定不动，不随相机绕转；不要用裸灯直射漆面。
- 偏振镜：CPL 装上并旋转到漆面高光最小。这是 Pipa 重建成败的关键一步，
  漆面反光不压住，3DGS 会把高光当成几何，转到别的角度就露馅。
- 反光处理：覆手和四根弦是金属或尼龙丝，会有细亮点，属于可接受的少量高光，不必全灭。

## 3. 机位与角度清单

Pipa 挂在晾衣绳上不动，相机绕琴走满 360°。三个仰角各绕一整圈，共 12 组、每组 24 张；灯具始终固定。

| 组 | 相机仰角 | 环绕步进 | 张数 | 覆盖内容 |
|---|---|---|---|---|
| A | 水平 0° | 15° | 24 | 正面全貌、琴身轮廓、四个侧面 |
| B | 俯视 +30° | 15° | 24 | 面板、品、覆手、琴弦的正面细节 |
| C | 仰视 −30° | 15° | 24 | 背板、侧板、琴腹下部 |
| D | 水平 0° 近距 | 15° | 24 | 琴头、弦轴、山口、相的放大特写 |
| E | 俯视 +60° | 30° | 12 | 琴身顶部与琴颈过渡，补 A/B 之间的空洞 |
| F | 正面平移 | 相机左右移动 5 个位置 | 12 | 近距视差，帮助 COLMAP 求解深度 |

本轮实拍 167 张，COLMAP 注册 157 张（94%）。少于 80 张或注册率低于 80% 不要开始训练，
Pipa 这种细长物体需要的视角比一般静物多。

每个机位的构图要求：

- 琴身占画面高度 70% 至 80%，四周留边，不要把琴顶到画框。
- A/B/C 三组必须拍到完整琴身，D 组只拍琴头上半段。
- 相机每停一个机位，等手稳再拍，避免抖动造成模糊。
- 每绕完一圈，回看 3 张，放大到 100% 检查弦和品是否清晰。糊了就重拍这一圈。

## 4. 拍摄顺序

1. 把 Pipa 用挂夹固定到晾衣绳上，确认竖直不晃；相机上架，固定所有设置，拍一张测试图检查曝光和构图。
2. 装 CPL，旋转到漆面高光最小，锁定后再微调曝光补偿。
3. A 组绕满一圈，每 6 张回看一次。
4. B 组绕满一圈，注意相机俯角别让琴头遮住琴腹。
5. C 组绕满一圈，晾衣绳与挂夹可能入镜，后期在 mask 里排除。
6. D 组琴头特写，换成 16–50mm 的长焦端或微距头，仍绕琴一圈。
7. E、F 补拍。
8. 拍一张纯绿幕背景图，用于后期抠绿。
9. 拷卡，双备份，不要只留一张卡。

## 5. 电源与存储

NP-FW50 官方标称约 360 张，但慢门加回放会更快耗电。带 3 块电池，或接电源适配器。
RAW+JPEG 每张约 25 至 35MB，167 张约 5 至 6GB。用 SDXC 卡，容量 32GB 起。

α6000 支持机内 USB 充电，但边拍边充会发热并可能拖慢写卡，不建议依赖它，
现场以备用电池为主。

## 6. 拍完立刻检查

不要等回家才发现问题。现场用小电脑跑一次 COLMAP：

```bash
colmap automatic_reconstructor --workspace_path <工作目录> --image_path <照片目录> \
  --camera_model PINHOLE --quality HIGH
```

看两个数字：

- 注册成功的图片数。本轮 167 张应接近 157 张，注册率低于 80% 说明重叠不够或模糊太多。
- 重投影误差。平均应低于 1 像素，明显偏高的张要挑出来重拍。

这两项通过再进入训练，否则后面全是返工。

## 7. 训练之后：SuperSplat 清理压缩（Mac 上做）

训练产出的 PLY 是原始 splat，带飘浮物和背景噪声，直接进 App 会又大又脏。
下一步在 Mac 上用 SuperSplat 处理，浏览器打开 https://superspl.at ，把 PLY 拖进去：

1. **清理**：用框选和笔刷删掉琴身以外的飘浮高斯，裁掉背景。留纯琴身。
2. **校正**：转到正面，把琴摆正、居中。点击交互的锚点是相对琴身定义的，
   摆正后红点才贴得准。
3. **压缩导出**：导出 SPZ 或 SOG，体积通常是原始 PLY 的十分之一以下。
   Pipa 这种小物体建议控制在 1–2 百万高斯以内，移动端才流畅。
4. **处理在本地完成**：PLY 不上传服务器，除非主动点 Publish。不想外传就别点。

SuperSplat 3.0 起走 WebGPU，需要 Chrome、Edge 或 Safari 26 以上；系统太旧就用
v2 分支的 WebGL2 版本。

> 不需要 FlashSplat 打标。观琴页的点击命中走 `App/PipaPartAnnotations.swift`
> 的解析锚点，不读取高斯标签；高亮是 2D 圆点覆盖层。SPZ/SOG 会丢掉自定义
> 属性，但对纯视觉外壳没有影响。打标流程见 `FlashSplat_tagging_ON_HOLD.md`，当前搁置。

## 8. 和后端的对应

照片目录按 `images/` 放，COLMAP 结果直接喂给 3DGS 训练。训练产出的 PLY 经
第 7 节 SuperSplat 清理压缩后成为 SPZ 或 SOG，作为 iOS 端的视觉资产。
最终文件在 iOS 端由 Metal splat 渲染器加载，点击命中仍走
`App/PipaPartAnnotations.swift` 的解析代理，与 splat 内容解耦。