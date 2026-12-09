#!/usr/bin/env python3
"""
pack_dataset.py -- 把抠像结果打包成服务器可直接解压的数据集 zip

用法：
  python3 pack_dataset.py --data <key_green.py 的 --out 目录> --zip out.zip

zip 内部布局（与现有 convert.py / train.py 兼容）：
  input/0000.jpg ...    填纯色背景的图，COLMAP 与训练 GT
  masks/0000.png ...    遮罩，训练时排除背景
  README.txt            数据集说明
"""

import argparse
import os
import zipfile

README = """Pipa masked 3DGS dataset
========================
input/  chroma-keyed images, background filled with solid black.
        COLMAP extracts features from the Pipa only, so the background
        contributes no keypoints.
masks/  8-bit masks, 255 = Pipa, 0 = background.
        Consumed by the masked train.py patch via PIPA_MASK_DIR.

Shoot note: single moving green screen. Each frame was keyed, and any
foreground blob touching the image border (courtyard leaking in) was
removed, keeping only the Pipa enclosed by green.
"""


def main():
    ap = argparse.ArgumentParser(description="打包遮罩数据集")
    ap.add_argument("--data", required=True)
    ap.add_argument("--zip", required=True)
    args = ap.parse_args()

    src_img = os.path.join(args.data, "images")
    src_msk = os.path.join(args.data, "masks")
    imgs = sorted(f for f in os.listdir(src_img) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    msks = sorted(f for f in os.listdir(src_msk) if f.lower().endswith(".png"))
    if not imgs:
        raise SystemExit("images/ 为空")
    stems_i = {os.path.splitext(f)[0] for f in imgs}
    stems_m = {os.path.splitext(f)[0] for f in msks}
    missing = stems_i - stems_m
    if missing:
        raise SystemExit(f"这些图缺遮罩：{sorted(missing)[:10]}")

    with zipfile.ZipFile(args.zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("README.txt", README)
        for f in imgs:
            z.write(os.path.join(src_img, f), os.path.join("input", f))
        for f in msks:
            z.write(os.path.join(src_msk, f), os.path.join("masks", f))
    print(f"打包完成：{len(imgs)} 张图 + {len(msks)} 张遮罩 -> {args.zip}")
    print(f"大小：{os.path.getsize(args.zip)/1024/1024:.1f} MB")


if __name__ == "__main__":
    main()
