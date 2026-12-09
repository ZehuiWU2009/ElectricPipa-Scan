#!/usr/bin/env python3
"""
key_green.py -- 单块移动绿幕的 Pipa 抠像与遮罩生成

读取一个目录里的原始照片，逐张做绿幕色键，输出三份数据：

  images/    背景填纯色的图，给 COLMAP 提特征、给 3DGS 训练当 GT
  masks/     0/255 灰度遮罩，给带遮罩训练排除背景
  preview/   抠像对照图，左原图右棋盘格合成，供人工抽查

核心判据：单块绿幕移动时画面边缘会露出院子，所以不能"非绿即前景"。
先用色度找出绿色背景，再把接触画面边缘的前景连通域当成露出的院子
删掉，只留下被绿色包围、不碰边缘的琴。这样绿幕不用铺满整幅画面。

用法：
  python3 key_green.py --input /path/to/photos --out /path/to/dataset
  python3 key_green.py --input ... --out ... --ref /path/to/empty_green.jpg

可选参数：
  --fill R,G,B     背景填充色，默认 0,0,0（配合 3DGS 默认黑背景）
  --min-area       前景最小面积占比，默认 0.02，低于此报警
  --max-dim        处理前最长边上限，默认 0 表示原分辨率
  --keep-edge      保留接触边缘的前景（琴贴边时才用，默认关）
  --no-preview     不生成对照图，加快速度

只依赖 numpy / scipy / Pillow，无需 OpenCV。
"""

import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageOps, ImageDraw
from scipy import ndimage

EPS = 1e-6


def otsu(values, bins=256, lo=None, hi=None):
    """一维 Otsu 阈值，返回最佳分隔值。"""
    v = np.asarray(values, dtype=np.float32)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0
    if lo is None:
        lo = float(np.percentile(v, 1))
    if hi is None:
        hi = float(np.percentile(v, 99))
    if hi <= lo:
        return (lo + hi) / 2
    hist, edges = np.histogram(v, bins=bins, range=(lo, hi))
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total == 0:
        return (lo + hi) / 2
    w = np.cumsum(hist)
    mu = np.cumsum(hist * np.arange(bins))
    mu_all = mu[-1] / total
    denom = w * (total - w)
    valid = denom > 0
    between = np.zeros(bins, dtype=np.float64)
    between[valid] = (mu_all * w[valid] - mu[valid]) ** 2 / denom[valid]
    k = int(np.argmax(between))
    return float(edges[k])


def load_rgb(path, max_dim=0):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max_dim and max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        return np.asarray(im, dtype=np.uint8)


def chroma(rgb):
    """色度：归一化后与亮度无关，绿幕阴影也能判成绿。"""
    f = rgb.astype(np.float32) + EPS
    s = f.sum(2)
    return f[:, :, 0] / s, f[:, :, 1] / s, f[:, :, 2] / s


def green_score(r, g, b):
    """越大越绿。绿幕约 0.1~0.3，木色为负。"""
    return g - 0.5 * (r + b)


def estimate_green(sample_rgbs):
    """从样本图估计绿色色度中心，返回 (r,g,b) 与评分阈值。"""
    scores = []
    for rgb in sample_rgbs:
        r, g, b = chroma(rgb[::4, ::4])
        sc = green_score(r, g, b)
        scores.append((r[sc > 0.04], g[sc > 0.04], b[sc > 0.04]))
    r = np.concatenate([s[0] for s in scores if s[0].size])
    g = np.concatenate([s[1] for s in scores if s[1].size])
    b = np.concatenate([s[2] for s in scores if s[2].size])
    if r.size == 0:
        # 兜底：标准色键绿的色度
        return np.array([0.24, 0.47, 0.29], np.float32), 0.06
    center = np.array([np.median(r), np.median(g), np.median(b)], np.float32)
    diff = np.stack([r - center[0], g - center[1], b - center[2]], 1)
    dist = np.sqrt((diff ** 2).sum(1))
    far = dist < np.percentile(dist, 80) if dist.size else dist < 0
    sc = green_score(r[far], g[far], b[far])
    thr = float(np.percentile(sc, 5)) * 0.7 if sc.size else 0.06
    return center, max(thr, 0.03)


def key_one(rgb, gcenter, gthr, keep_edge=False, min_area=0.02):
    """返回 (alpha 软遮罩 0..1, 报告字典)。alpha=1 表示前景琴。"""
    h, w = rgb.shape[:2]
    r, g, b = chroma(rgb)
    sc = green_score(r, g, b)
    # 到绿色中心的色度距离，压低绿幕褶皱造成的漏判
    diff = np.stack([r - gcenter[0], g - gcenter[1], b - gcenter[2]], 2)
    dist = np.sqrt((diff ** 2).sum(2))
    green_like = (sc > gthr) & (dist < 0.22)

    score = sc - dist * 0.25
    thr = otsu(score, bins=128)
    # 把 Otsu 结果夹在绿色样本阈值附近，避免院子把阈值拉跑
    thr = float(np.clip(thr, gthr * 0.5, max(gthr * 2.5, 0.12)))

    # score 越低越像琴，所以 alpha 随 score 下降而上升
    alpha = np.clip(((thr + 0.02) - score) / 0.04, 0, 1).astype(np.float32)
    alpha[green_like] = 0.0

    # 小尺度上做形态学和连通域，快且省内存
    step = max(1, int(round(max(h, w) / 900)))
    sh, sw = (h + step - 1) // step, (w + step - 1) // step
    small = np.asarray(
        Image.fromarray((alpha * 255).astype(np.uint8)).resize(
            (sw, sh), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0
    fg = small > 0.5
    fg = ndimage.binary_closing(fg, structure=np.ones((3, 3), bool))
    fg = ndimage.binary_opening(fg, structure=np.ones((3, 3), bool))

    edge_touched = False
    if not keep_edge:
        lab, n = ndimage.label(fg)
        if n > 1:
            border = np.unique(
                np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]])
            )
            border = border[border > 0]
            sizes = np.bincount(lab.ravel())
            for bl in border:
                # 接触边缘且面积较大 -> 当成院子删掉
                if sizes[bl] > 0.01 * lab.size:
                    edge_touched = True
                    fg[lab == bl] = False
        fg = ndimage.binary_fill_holes(fg)
        lab, n = ndimage.label(fg)
        if n > 1:
            sizes = np.bincount(lab.ravel())
            sizes[0] = 0
            fg = lab == int(np.argmax(sizes))

    # 上采样回原尺寸，用软 alpha 保留边缘过渡
    mask_full = np.asarray(
        Image.fromarray((fg * 255).astype(np.uint8)).resize(
            (w, h), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0
    alpha = alpha * mask_full
    cover = float(alpha.mean())
    return alpha, {
        "green": float(green_like.mean()),
        "cover": cover,
        "low": cover < min_area,
        "high": cover > 0.85,
        "edge": edge_touched,
    }


def composite_checker(alpha, rgb, fill):
    """琴 + 棋盘格背景，用来肉眼检查抠像边缘。先降采样省内存。"""
    h, w = rgb.shape[:2]
    scale = min(1.0, 900.0 / max(h, w))
    rw, rh = max(1, int(w * scale)), max(1, int(h * scale))
    rgb_s = np.asarray(Image.fromarray(rgb).resize((rw, rh), Image.Resampling.BILINEAR), np.float32)
    a_s = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).resize((rw, rh), Image.Resampling.BILINEAR), np.float32) / 255.0
    yy, xx = np.mgrid[0:rh, 0:rw]
    cell = max(12, rw // 60)
    ck = (((xx // cell) + (yy // cell)) % 2).astype(np.float32)
    base = np.where(ck[..., None] > 0, 235.0, 190.0)
    base = np.broadcast_to(base, (rh, rw, 3))
    out = (rgb_s * a_s[..., None] + base * (1 - a_s[..., None])).astype(np.uint8)
    return out


def main():
    ap = argparse.ArgumentParser(description="Pipa 绿幕抠像与遮罩生成")
    ap.add_argument("--input", required=True, help="原始照片目录")
    ap.add_argument("--out", required=True, help="输出数据集目录")
    ap.add_argument("--ref", default="", help="可选：只有绿幕的参考图，用于标定绿色")
    ap.add_argument("--fill", default="0,0,0", help="背景填充色 R,G,B，默认黑")
    ap.add_argument("--min-area", type=float, default=0.02, help="前景最小占比")
    ap.add_argument("--max-dim", type=int, default=0, help="处理前最长边上限，0=原图")
    ap.add_argument("--keep-edge", action="store_true", help="保留接触边缘的前景")
    ap.add_argument("--no-preview", action="store_true", help="不生成对照图")
    args = ap.parse_args()

    exts = (".jpg", ".jpeg", ".png", ".tif", ".tiff")
    files = sorted(
        os.path.join(args.input, f)
        for f in os.listdir(args.input)
        if f.lower().endswith(exts)
    )
    if not files:
        print(f"目录里没有图片：{args.input}", file=sys.stderr)
        sys.exit(2)

    fill = tuple(int(x) for x in args.fill.split(","))
    if len(fill) != 3:
        print("--fill 需写成 R,G,B", file=sys.stderr)
        sys.exit(2)

    for sub in ("images", "masks", "preview"):
        os.makedirs(os.path.join(args.out, sub), exist_ok=True)

    sample = []
    if args.ref:
        sample.append(load_rgb(args.ref, args.max_dim))
    else:
        for p in files[:: max(1, len(files) // 6)][:6]:
            sample.append(load_rgb(p, args.max_dim))
    gcenter, gthr = estimate_green(sample)
    print(f"绿色色度中心 rgb={np.round(gcenter, 3)}  阈值={gthr:.3f}")

    report = []
    for idx, path in enumerate(files):
        rgb = load_rgb(path, args.max_dim)
        alpha, info = key_one(rgb, gcenter, gthr, args.keep_edge, args.min_area)
        name = f"{idx:04d}"
        a = alpha[..., None]
        filled = (
            rgb.astype(np.float32) * a
            + np.array(fill, np.float32)[None, None, :] * (1 - a)
        ).astype(np.uint8)
        Image.fromarray(filled).save(
            os.path.join(args.out, "images", name + ".jpg"), quality=95, subsampling=0
        )
        hard = (alpha >= 0.5).astype(np.uint8) * 255
        Image.fromarray(hard).save(os.path.join(args.out, "masks", name + ".png"))

        if not args.no_preview:
            comp = composite_checker(alpha, rgb, fill)
            src = Image.fromarray(rgb)
            src.thumbnail((700, 700), Image.Resampling.LANCZOS)
            dst = Image.fromarray(comp)
            dst.thumbnail((700, 700), Image.Resampling.LANCZOS)
            sheet = Image.new("RGB", (src.width + dst.width, max(src.height, dst.height)), "white")
            sheet.paste(src, (0, 0))
            sheet.paste(dst, (src.width, 0))
            d = ImageDraw.Draw(sheet)
            d.text((8, 8), "original", fill=(255, 0, 0))
            d.text((src.width + 8, 8), "keyed", fill=(255, 0, 0))
            sheet.save(os.path.join(args.out, "preview", name + ".png"))

        warn = []
        if info["low"]:
            warn.append("前景过小")
        if info["high"]:
            warn.append("前景过大")
        if info["edge"]:
            warn.append("边缘有非绿块已删")
        report.append(f"{name}  {os.path.basename(path)}  绿{info['green']*100:5.1f}%  "
                      f"琴{info['cover']*100:5.1f}%  {'/'.join(warn) if warn else 'ok'}")
        if (idx + 1) % 10 == 0:
            print(f"  处理 {idx+1}/{len(files)}")

    with open(os.path.join(args.out, "key_report.txt"), "w") as f:
        f.write("绿色色度中心 " + str(np.round(gcenter, 3).tolist()) + f"  阈值 {gthr:.3f}\n")
        f.write("\n".join(report) + "\n")
    print("完成，共", len(files), "张。抽查 preview/ 后再打包训练。")
    for line in report:
        if not line.endswith("ok"):
            print("  警告:", line)


if __name__ == "__main__":
    main()
