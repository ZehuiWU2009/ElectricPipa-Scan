#!/usr/bin/env python3
"""清理吊绳等细长连带结构，重新导出 Pipa-only PLY。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np, os
from PIL import Image

SRC = os.path.join(ROOT, "3dgs-work", "/pipa_only_v1.ply")
DST = os.path.join(ROOT, "3dgs-work", "/pipa_clean_v1.ply")
IMGDIR = os.path.join(ROOT, "3dgs-work", "/crop_preview")
os.makedirs(IMGDIR, exist_ok=True)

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
XYZ = np.asarray(mm[:, [i["x"], i["y"], i["z"]]])

keep = np.ones(n, bool)
# 吊绳：y < -1.36 且偏离琴头中线较远
rope = (XYZ[:, 1] < -1.36) & (np.abs(XYZ[:, 0] - 0.15) > 0.30)
keep &= ~rope
# 琴体两侧更远的零星碎屑
keep &= np.abs(XYZ[:, 0] - 0.15) < 1.10
print(f"去掉 {int((~keep).sum())} 点，保留 {int(keep.sum())}")

sel = np.flatnonzero(keep)
hdr = b"".join(header).replace(f"element vertex {n}".encode(), f"element vertex {len(sel)}".encode())
body = np.asarray(mm[sel]).astype(np.float32)
with open(DST, "wb") as f:
    f.write(hdr); f.write(body.tobytes())
print("写出", DST, round(os.path.getsize(DST)/1e6, 1), "MB")

X = body[:, [i["x"], i["y"], i["z"]]]
print("包围盒", np.round(X.min(0), 3), np.round(X.max(0), 3), "尺寸", np.round(X.max(0)-X.min(0), 3))

SH_C0 = 0.28209479177387814
rgb = np.clip(0.5 + SH_C0 * body[:, [i["f_dc_0"], i["f_dc_1"], i["f_dc_2"]]], 0, 1)
sc = np.exp(body[:, [i["scale_0"], i["scale_1"], i["scale_2"]]].max(1))
op = 1 / (1 + np.exp(-body[:, i["opacity"]]))
vis = op > 0.05
Pv, Cv, Sv = X[vis], rgb[vis], sc[vis]
ctr = (X.min(0) + X.max(0)) / 2
rad = float(np.linalg.norm(X.max(0) - X.min(0))) / 2


def snap(d, name, W=700, H=900, fov=45.0):
    eye = ctr + np.array(d, np.float32) * rad * 2.6
    fwd = ctr - eye; fwd /= np.linalg.norm(fwd)
    up0 = np.array([0, -1, 0], np.float32)
    right = np.cross(fwd, up0); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = Pv - eye
    xc, yc, zc = rel @ right, rel @ up, rel @ fwd
    f = (H/2) / np.tan(np.radians(fov)/2)
    m = zc > 0.02
    sx = W/2 + f * xc[m]/zc[m]; sy = H/2 - f * yc[m]/zc[m]
    z = zc[m]; c = Cv[m]
    rpx = np.clip(np.rint(Sv[m]*f/z).astype(np.int32), 0, 14)
    ui, vi = np.rint(sx).astype(np.int32), np.rint(sy).astype(np.int32)
    ok = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
    ui, vi, z, c, rpx = ui[ok], vi[ok], z[ok], c[ok], rpx[ok]
    img = np.ones((H, W, 3), np.float32) * 0.94
    o = np.argsort(-z)
    ui, vi, c, rpx = ui[o], vi[o], c[o], rpx[o]
    for r in range(15):
        sm = rpx == r
        if not sm.any(): continue
        if r == 0:
            img[vi[sm], ui[sm]] = c[sm]; continue
        yy, xx = np.mgrid[-r:r+1, -r:r+1]
        kk = (xx**2 + yy**2) <= r*r
        for dx, dy in zip(xx[kk], yy[kk]):
            img[np.clip(vi[sm]+dy, 0, H-1), np.clip(ui[sm]+dx, 0, W-1)] = c[sm]
    Image.fromarray((img*255).astype(np.uint8)).save(f"{IMGDIR}/clean_{name}.png")
    print("渲染", name)


snap((0, 0, 1), "front")
snap((0, 0, -1), "back")
snap((1, 0, 0), "side")
snap((0.55, -0.35, 0.75), "three_quarter")
