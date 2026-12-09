#!/usr/bin/env python3
"""正交投影（修正深度排序）：沿 -Z 与 -X 看，画点用真实高斯半径。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np, os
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
ok = (sigm > 0.10) & (sc < 0.5)
P, C, S = xyz[ok], rgb[ok], sc[ok]
print("points", len(P), "bbox", np.round(P.min(0), 2), np.round(P.max(0), 2))


def render(au, av, ad, name, center, span, W=1000, flip_v=True, depth_axis_dir=1):
    u, v, d = P[:, au], P[:, av], P[:, ad] * depth_axis_dir
    px = (u - (center[0] - span / 2)) / span * (W - 1)
    py = (v - (center[1] - span / 2)) / span * (W - 1)
    if flip_v:
        py = (W - 1) - py
    ui, vi = np.rint(px).astype(np.int32), np.rint(py).astype(np.int32)
    m = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < W)
    ui, vi, d, c = ui[m], vi[m], d[m], C[m]
    rpx = np.clip(np.rint(S[m] / span * W).astype(np.int32), 0, 10)
    img = np.ones((W, W, 3), np.float32) * 0.96
    order = np.argsort(d)          # 远(d 小)先画 → 正确遮挡
    ui, vi, c, rpx = ui[order], vi[order], c[order], rpx[order]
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


# 场景主体范围
lo = np.percentile(P, 1, axis=0); hi = np.percentile(P, 99, axis=0)
print("p1/p99", np.round(lo, 2), np.round(hi, 2))
cx, cy, cz = (lo+hi)/2
span = float(max(hi[0]-lo[0], hi[2]-lo[2]))
render(0, 1, 2, "elevXZ_view0", (cx, cy), span)   # 沿 -Z 看
render(2, 1, 0, "elevZY_view1", (cz, cy), span)   # 沿 +X 看
render(2, 1, 0, "elevZY_view1b", (cz, cy), span, depth_axis_dir=-1)
