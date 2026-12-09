#!/usr/bin/env python3
"""给定中心与跨度，渲染两个正交立面和平面图，用于精确定位物体。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import sys
import numpy as np
from PIL import Image

PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUT = os.path.join(ROOT, "3dgs-work", "/views")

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
ok = (1 / (1 + np.exp(-op)) > 0.1) & (sc < 0.4)
P, C, S = xyz[ok], rgb[ok], sc[ok]


def render(au, av, ad, name, cu, cv, span, W=900, flip=True, dsign=1):
    u, v, d = P[:, au], P[:, av], P[:, ad] * dsign
    px = (u - (cu - span / 2)) / span * (W - 1)
    py = (v - (cv - span / 2)) / span * (W - 1)
    if flip:
        py = (W - 1) - py
    ui, vi = np.rint(px).astype(np.int32), np.rint(py).astype(np.int32)
    m = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < W)
    ui, vi, d, c = ui[m], vi[m], d[m], C[m]
    rpx = np.clip(np.rint(S[m] / span * W).astype(np.int32), 0, 10)
    img = np.ones((W, W, 3), np.float32) * 0.96
    o = np.argsort(d)
    ui, vi, c, rpx = ui[o], vi[o], c[o], rpx[o]
    for r in range(11):
        sel = rpx == r
        if not sel.any(): continue
        if r == 0:
            img[vi[sel], ui[sel]] = c[sel]; continue
        yy, xx = np.mgrid[-r:r+1, -r:r+1]
        k = (xx**2 + yy**2) <= r*r
        for dx, dy in zip(xx[k], yy[k]):
            img[np.clip(vi[sel]+dy, 0, W-1), np.clip(ui[sel]+dx, 0, W-1)] = c[sel]
    Image.fromarray((img*255).astype(np.uint8)).save(f"{OUT}/{name}.png")
    print("wrote", name)


if __name__ == "__main__":
    cx, cy, cz = 0.3, 1.2, -0.4
    sp = float(sys.argv[1]) if len(sys.argv) > 1 else 7.0
    tag = sys.argv[2] if len(sys.argv) > 2 else "z"
    render(0, 1, 2, f"{tag}_elev_z_plus", cx, cy, sp, dsign=1)
    render(0, 1, 2, f"{tag}_elev_z_minus", cx, cy, sp, dsign=-1)
    render(2, 1, 0, f"{tag}_elev_x_plus", cz, cy, sp, dsign=1)
    render(2, 1, 0, f"{tag}_elev_x_minus", cz, cy, sp, dsign=-1)
