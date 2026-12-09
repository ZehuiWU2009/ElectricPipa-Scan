#!/usr/bin/env python3
"""把 3DGS 的 PLY 转成 .splat（SuperSplat / antimatter15 格式，每个高斯 32 字节）。

布局：position(3×f32) + scale(3×f32, 已 exp) + rgba(4×u8) + rot(4×u8)
旋转按 (q*128+128) 量化，颜色 = 0.5 + SH_C0*f_dc。
"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import sys, os
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "3dgs-work", "/pipa_clean_v1.ply")
DST = sys.argv[2] if len(sys.argv) > 2 else SRC.replace(".ply", ".splat")

with open(SRC, "rb") as f:
    header = []
    while True:
        l = f.readline(); header.append(l)
        if l.strip() == b"end_header": break
    off = f.tell()
props, n = [], 0
for l in header:
    s = l.decode().strip()
    if s.startswith("element vertex"): n = int(s.split()[-1])
    elif s.startswith("property float"): props.append(s.split()[-1])
i = {k: j for j, k in enumerate(props)}
mm = np.memmap(SRC, np.float32, "r", off, shape=(n, len(props)))

SH_C0 = 0.28209479177387814
pos = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)
scl = np.exp(np.asarray(mm[:, [i["scale_0"], i["scale_1"], i["scale_2"]]]).astype(np.float32))
op = 1 / (1 + np.exp(-np.asarray(mm[:, i["opacity"]]).astype(np.float32)))
rgb = np.clip(0.5 + SH_C0 * np.asarray(mm[:, [i["f_dc_0"], i["f_dc_1"], i["f_dc_2"]]]), 0, 1)
quat = np.asarray(mm[:, [i["rot_0"], i["rot_1"], i["rot_2"], i["rot_3"]]]).astype(np.float32)
quat /= np.maximum(np.linalg.norm(quat, axis=1, keepdims=True), 1e-8)

buf = np.zeros(n, dtype=np.dtype([
    ("pos", "<f4", 3), ("scl", "<f4", 3), ("rgba", "u1", 4), ("rot", "u1", 4)]))
buf["pos"] = pos
buf["scl"] = scl
buf["rgba"][:, :3] = np.rint(rgb * 255).astype(np.uint8)
buf["rgba"][:, 3] = np.rint(op * 255).astype(np.uint8)
buf["rot"] = np.clip(np.rint(quat * 128 + 128), 0, 255).astype(np.uint8)

with open(DST, "wb") as f:
    f.write(buf.tobytes())
print(f"写出 {DST} {os.path.getsize(DST)/1e6:.2f} MB，{n} 个高斯，{buf.dtype.itemsize} B/个")
print("pos", np.round(pos.min(0), 2), np.round(pos.max(0), 2))
print("scale exp 中位", np.round(np.median(scl), 4), "最大", np.round(scl.max(), 3))
print("alpha 中位", np.round(np.median(op), 3))
