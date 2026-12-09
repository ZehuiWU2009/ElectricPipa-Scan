#!/usr/bin/env python3
"""改进版点云正交投影：按高斯真实世界尺寸画点，白底，支持指定取景框。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import sys, os
import numpy as np
from PIL import Image

PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUT = os.path.join(ROOT, "3dgs-work", "/views")
os.makedirs(OUT, exist_ok=True)

with open(PLY, "rb") as f:
    lines = []
    while True:
        l = f.readline(); lines.append(l)
        if l.strip() == b"end_header": break
    off = f.tell()
props, n = [], 0
for l in lines:
    s = l.decode().strip()
    if s.startswith("element vertex"): n = int(s.split()[-1])
    elif s.startswith("property float"): props.append(s.split()[-1])

mm = np.memmap(PLY, np.float32, "r", off, shape=(n, len(props)))
i = {k: j for j, k in enumerate(props)}
xyz = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)
op = np.asarray(mm[:, i["opacity"]])
sc = np.exp(np.asarray(mm[:, [i["scale_0"], i["scale_1"], i["scale_2"]]]).astype(np.float32).max(1))
SH_C0 = 0.28209479177387814
rgb = np.clip(0.5 + SH_C0 * np.asarray(mm[:, [i["f_dc_0"], i["f_dc_1"], i["f_dc_2"]]]), 0, 1)
sigm = 1 / (1 + np.exp(-op))

ok = sigm > 0.10
P, C, S = xyz[ok], rgb[ok], sc[ok]
print("points", len(P))

def render(P, C, S, ax_u, ax_v, ax_d, name, center=None, span=None, W=1100, depth_sign=1):
    u0, v0 = P[:, ax_u], P[:, ax_v]
    if center is None:
        center = (np.percentile(np.stack([u0, v0]), [2, 98], 1).mean(0))
    if span is None:
        span = max(np.percentile(u0, 98) - np.percentile(u0, 2),
                   np.percentile(v0, 98) - np.percentile(v0, 2))
    px = (u0 - (center[0] - span / 2)) / span * (W - 1)
    H = W
    py = (v0 - (center[1] - span / 2)) / span * (H - 1)
    ui = np.rint(px).astype(np.int32); vi = np.rint(py).astype(np.int32)
    m = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
    ui, vi = ui[m], vi[m]
    d = P[m, ax_d] * depth_sign
    c = C[m]
    rpx = np.clip(np.rint(S[m] / span * W * 0.5).astype(np.int32), 0, 12)
    img = np.ones((W, W, 3), np.float32) * 0.97
    order = np.argsort(-d)  # 远到近
    ui, vi, c, rpx = ui[order], vi[order], c[order], rpx[order]
    for r in range(13):
        sel = rpx == r
        if not sel.any(): continue
        if r == 0:
            img[vi[sel], ui[sel]] = c[sel]
            continue
        # 用圆盘点
        yy, xx = np.mgrid[-r:r+1, -r:r+1]
        disk = (xx**2 + yy**2) <= r*r
        dys, dxs = yy[disk], xx[disk]
        for dx, dy in zip(dxs, dys):
            img[np.clip(vi[sel]+dy, 0, W-1), np.clip(ui[sel]+dx, 0, W-1)] = c[sel]
    Image.fromarray((img*255).astype(np.uint8)).save(f"{OUT}/{name}.png")
    print("wrote", name, "center", np.round(center, 2), "span", round(float(span), 2))

# 全景两向
render(P, C, S, 0, 2, 1, "full_front", depth_sign=-1)
render(P, C, S, 0, 1, 2, "full_top", depth_sign=1)
render(P, C, S, 1, 2, 0, "full_side", depth_sign=1)

# 中心放大
c0 = np.median(P, 0)
print("median center", np.round(c0, 2))
for s in (12, 6):
    render(P, C, S, 0, 2, 1, f"zoom_front_s{s}", center=(c0[0], c0[2]), span=s, depth_sign=-1)
    render(P, C, S, 0, 1, 2, f"zoom_top_s{s}", center=(c0[0], c0[1]), span=s, depth_sign=1)
