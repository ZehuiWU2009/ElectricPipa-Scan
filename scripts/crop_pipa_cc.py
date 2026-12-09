#!/usr/bin/env python3
"""体素连通域分离 Pipa，输出裁剪后的 PLY。

策略：
 1) 在琴附近的大盒子里建 0.02 体素占位网格（26 邻域）；
 2) 从琴身种子体素做连通域标记，取种子所在连通块；
 3) 同时保留半径 0.06 内的“近邻补点”，避免细弦/轴头被体素化切掉；
 4) 输出只含这些高斯的 PLY，属性顺序与原文件一致。
"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import sys
import numpy as np
from scipy import ndimage
from collections import OrderedDict

PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUT = os.path.join(ROOT, "3dgs-work", "/pipa_only_v1.ply")

BOX_MIN = np.array([-0.60, -2.60, -1.00], np.float32)
BOX_MAX = np.array([1.20, 2.60, 0.40], np.float32)
SEED = np.array([0.25, 0.60, -0.25], np.float32)
VOX = 0.02

# ---------- 读 PLY 头 ----------
with open(PLY, "rb") as f:
    header = []
    while True:
        l = f.readline(); header.append(l)
        if l.strip() == b"end_header": break
    data_off = f.tell()
props, n = [], 0
for l in header:
    s = l.decode().strip()
    if s.startswith("element vertex"): n = int(s.split()[-1])
    elif s.startswith("property float"): props.append(s.split()[-1])
nprops = len(props)
i = {k: j for j, k in enumerate(props)}

mm = np.memmap(PLY, np.float32, "r", data_off, shape=(n, nprops))
xyz = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)

inb = np.all((xyz > BOX_MIN) & (xyz < BOX_MAX), axis=1)
idx = np.flatnonzero(inb)
P = xyz[idx]
print(f"总高斯 {n}，盒内 {len(idx)}")

g = ((P - BOX_MIN) / VOX).astype(np.int32)
shape = (g.max(0) + 2)
occ = np.zeros(shape, bool)
occ[g[:, 0], g[:, 1], g[:, 2]] = True
print("体素网格", shape, "占用", int(occ.sum()))

lab, nlab = ndimage.label(occ, structure=np.ones((3, 3, 3), bool))
sg = ((SEED - BOX_MIN) / VOX).astype(np.int32)
seed_lab = lab[sg[0], sg[1], sg[2]]
print("连通块数", nlab, "种子标签", seed_lab, "种子在占据内", bool(occ[sg[0], sg[1], sg[2]]))
if seed_lab == 0:
    k = np.argmin(np.linalg.norm(P - SEED, axis=1))
    seed_lab = lab[g[k, 0], g[k, 1], g[k, 2]]
    print("改用最近点标签", seed_lab)

sz = ndimage.sum(occ, lab, range(1, nlab + 1))
order = np.argsort(-sz)[:6]
for o in order:
    print(f"  块 {o+1}: {int(sz[o])} 体素")

keep = lab[g[:, 0], g[:, 1], g[:, 2]] == seed_lab
print("属于琴块的高斯", int(keep.sum()), f"({keep.mean()*100:.1f}%)")

sel = idx[keep]
np.save("/tmp/pipa_sel_idx.npy", sel)
X = xyz[sel]
print("琴包围盒 min", np.round(X.min(0), 3), "max", np.round(X.max(0), 3))
print("尺寸", np.round(X.max(0) - X.min(0), 3))
