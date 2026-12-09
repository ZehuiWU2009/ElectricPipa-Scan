#!/usr/bin/env python3
"""
patch_train_mask.py -- 给官方 3DGS 的 train.py 注入遮罩训练支持（在服务器上运行）

原理：背景被抠成纯色后仍有大量像素，若照常算 loss，高斯会被背景拉扯。
本补丁让 L1 只在遮罩内计算，SSIM 的背景区用渲染值自身填充，
于是背景完全不参与优化，模型只学琴。

patch 前自动备份为 train_orig.py，可随时还原。
训练时用环境变量 PIPA_MASK_DIR 指向遮罩目录才生效；不设则行为与官方一致。

用法（在服务器 gaussian-splatting 根目录）：
  python3 patch_train_mask.py            # 生成 ./train_masked.py
  python3 patch_train_mask.py --restore  # 从 train_orig.py 还原 train.py
"""

import argparse
import ast
import os
import re
import shutil

MASK_HELPER = '''import os as _mask_os
import numpy as _mask_np
from PIL import Image as _mask_Image

try:
    _MASK_RESAMPLE = _mask_Image.Resampling.BILINEAR
except AttributeError:
    _MASK_RESAMPLE = _mask_Image.BILINEAR

_MASK_DIR = _mask_os.environ.get("PIPA_MASK_DIR", "")
_mask_cache = {}
_mask_list = sorted(_mask_os.listdir(_MASK_DIR)) if _MASK_DIR and _mask_os.path.isdir(_MASK_DIR) else []
def _load_mask(image_name, h, w, uid=None):
    """Return float mask [1,h,w], 1 = Pipa foreground; None if masking off."""
    if not _MASK_DIR:
        return None
    key = (str(image_name), h, w)
    if key in _mask_cache:
        return _mask_cache[key]
    stem = _mask_os.path.splitext(_mask_os.path.basename(str(image_name)))[0]
    path = _mask_os.path.join(_MASK_DIR, stem + ".png")
    if not _mask_os.path.exists(path):
        # 兜底：按数字序号取（0000.jpg -> 0000.png）
        cand = [f for f in _mask_list if f.startswith(stem + ".")]
        if cand:
            path = _mask_os.path.join(_MASK_DIR, cand[0])
    if not _mask_os.path.exists(path):
        _mask_cache[key] = None
        return None
    arr = _mask_np.asarray(
        _mask_Image.open(path).convert("L").resize((w, h), _MASK_RESAMPLE),
        dtype=_mask_np.float32,
    ) / 255.0
    m = torch.from_numpy(arr).unsqueeze(0).cuda()
    _mask_cache[key] = m
    return m
'''

# 官方 train.py 的 loss 三行，允许空白差异
LOSS_RE = re.compile(
    r"(?P<ind>[\t ]*)gt_image\s*=\s*viewpoint_cam\.original_image\.cuda\(\)"
    r"(?P<mid>[\s\S]{0,200}?)"
    r"(?P=ind)Ll1\s*=\s*l1_loss\(image,\s*gt_image\)"
    r"[\s\S]{0,120}?"
    r"(?P=ind)loss\s*=\s*\(1\.0\s*-\s*opt\.lambda_dssim\)"
    r"[\s\S]{0,160}?ssim\(image,\s*gt_image\)\)\s*\r?\n",
)


def new_loss_block(ind):
    # ind 是训练集里 gt_image 行的缩进；L1/SSIM 都只在琴的区域生效
    t = [
        "gt_image = viewpoint_cam.original_image.cuda()",
        "_mask = _load_mask(viewpoint_cam.image_name, image.shape[1], image.shape[2])",
        "if _mask is not None:",
        "    _absdiff = (image - gt_image).abs()",
        "    Ll1 = (_absdiff * _mask).sum() / _mask.sum().clamp(min=1.0)",
        "    _gt_for_ssim = gt_image * _mask + image.detach() * (1.0 - _mask)",
        "    _ss = ssim(image, _gt_for_ssim)",
        "    loss = (1.0 - opt.lambda_dssim) * Ll1 + opt.lambda_dssim * (1.0 - _ss)",
        "else:",
        "    Ll1 = l1_loss(image, gt_image)",
        "    loss = (1.0 - opt.lambda_dssim) * Ll1 + opt.lambda_dssim * (1.0 - ssim(image, gt_image))",
    ]
    return "\n".join(ind + line for line in t) + "\n"


def patch(source, dest):
    with open(source, "r") as f:
        src = f.read()

    if "_load_mask" not in src:
        lines = src.splitlines(keepends=True)
        last_import = -1
        for i, ln in enumerate(lines):
            if re.match(r"^\s*(from|import)\s+", ln):
                last_import = i
        if last_import < 0:
            raise SystemExit("找不到 import 区，无法注入 helper")
        # 插到最后一条 import 之后
        lines.insert(last_import + 1, "\n" + MASK_HELPER + "\n")
        src = "".join(lines)

    m = LOSS_RE.search(src)
    if not m:
        # fallback：只认 gt_image 行，整段替换到 loss.backward() 之前
        gm = re.search(r"(?P<ind>[\t ]*)gt_image\s*=\s*viewpoint_cam\.original_image\.cuda\(\)", src)
        bm = re.search(r"[\t ]*loss\.backward\(\)", src[gm.end():]) if gm else None
        if gm and bm:
            start = gm.start()
            end = gm.end() + bm.end()
            src = src[:start] + new_loss_block(gm.group("ind")) + gm.group("ind") + "loss.backward()\n" + src[end:]
        else:
            # 彻底失败时，把 train.py 里的 loss 上下文打出来，便于人工适配
            lines = src.splitlines()
            hits = [i for i, l in enumerate(lines) if "gt_image" in l or "Ll1" in l or "ssim(" in l]
            context = "\n".join(f"{i+1}: {lines[i]}" for i in range(max(0, min(hits)-3), min(len(lines), max(hits)+4))) if hits else "(无)"
            raise SystemExit(
                "没匹配到官方 loss 写法。train.py 的 loss 上下文如下，请贴回来我再适配：\n" + context
            )
    else:
        src = src[: m.start()] + new_loss_block(m.group("ind")) + src[m.end() :]

    try:
        ast.parse(src)
    except SyntaxError as e:
        raise SystemExit(f"补丁后语法错误：{e}\n")
    with open(dest, "w") as f:
        f.write(src)
    print(f"已生成 {dest}（遮罩训练版），语法检查通过")


def main():
    ap = argparse.ArgumentParser(description="给 3DGS train.py 注入遮罩训练")
    ap.add_argument("--src", default="train.py")
    ap.add_argument("--dest", default="train_masked.py")
    ap.add_argument("--restore", action="store_true")
    args = ap.parse_args()

    if args.restore:
        if os.path.exists("train_orig.py"):
            shutil.copy("train_orig.py", "train.py")
            print("已从 train_orig.py 还原 train.py")
        else:
            raise SystemExit("没有 train_orig.py")
        return

    if not os.path.exists("train_orig.py"):
        shutil.copy(args.src, "train_orig.py")
        print("已备份 train.py -> train_orig.py")
    patch(args.src, args.dest)


if __name__ == "__main__":
    main()
