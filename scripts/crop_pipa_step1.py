#!/usr/bin/env python3
"""在 PLY 里用体素连通域把 Pipa 从院子背景中分离出来。

1. 先按 y 分层统计，确认 Pipa 的柱状范围；
2. 在限定盒内做 0.015 体素占位 + 26 邻域连通域，取包含种子的那一块；
3. 输出裁剪后的 PLY（保全部 SH 属性），并打印统计。
"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import sys, os
import numpy as np
from scipy import ndimage

PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUTDIR = os.path.join(ROOT, "3dgs-work", "")
SEED = np.array([0.3, 1.0, -0.4], np.float32)
BOX_R = np.array([1.0, 3.2, 0.9], np.float32)     # 搜索盒半径
VOX = 0.015

with open(PLY, "rb") as f:
    lines = []
    while True:
        l = f.readline(); lines.append(l)
        if l.strip() == b"end_header": break
    hdr_end = f.tell()
props, n = [], 0
for l in lines:
    s = l.decode().strip()
    if s.startswith("element vertex"): n = int(s.split()[-1])
    elif s.startswith("property float"): props.append(s.split()[-1])
mm = np.memmap(PLY, np.float32, "r", hdr_end, shape=(n, len(props)))
i = {k: j for j, k in enumerate(props)}
xyz = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)
print("total", n)

inb = np.all(np.abs(xyz - SEED) < BOX_R, axis=1)
print("in box", int(inb.sum()))
Q = xyz[inb]

# 分层统计
print("\n y-slice   count   x[1%,99%]           z[1%,99%]")
for y0 in np.arange(SEED[1] - BOX_R[1], SEED[1] + BOX_R[1], 0.2):
    s = Q[(Q[:, 1] >= y0) & (Q[:, 1] < y0 + 0.2)]
    if len(s) < 20:
        print(f"{y0:6.2f}  {len(s):6d}  -")
        continue
    xp = np.percentile(s[:, 0], [1, 99]); zp = np.percentile(s[:, 2], [1, 99])
    print(f"{y0:6.2f}  {len(s):6d}  {xp[0]:6.2f}..{xp[1]:6.2f}  {zp[0]:6.2f}..{zp[1]:6.2f}")
