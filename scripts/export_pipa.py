#!/usr/bin/env python3
"""导出分离后的 Pipa PLY，并渲染 4 个视角做验证。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from PIL import Image
import os

PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUT = os.path.join(ROOT, "3dgs-work", "/pipa_only_v1.ply")
IMGDIR = os.path.join(ROOT, "3dgs-work", "/crop_preview")
os.makedirs(IMGDIR, exist_ok=True)

with open(PLY, "rb") as f:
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
mm = np.memmap(PLY, np.float32, "r", off, shape=(n, len(props)))
xyz = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)

# ---- 连通域 ----
BMIN = np.array([-1.5, -3.0, -1.5], np.float32)
BMAX = np.array([2.0, 3.0, 1.0], np.float32)
VOX = 0.02
inb = np.all((xyz > BMIN) & (xyz < BMAX), axis=1)
idx = np.flatnonzero(inb)
P = xyz[idx]
g = ((P - BMIN) / VOX).astype(np.int32)
occ = np.zeros(g.max(0) + 2, bool)
occ[g[:, 0], g[:, 1], g[:, 2]] = True
lab, _ = ndimage.label(occ, structure=np.ones((3, 3, 3), bool))
seed = np.array([0.25, 0.60, -0.25], np.float32)
k = np.argmin(np.linalg.norm(P - seed, axis=1))
sl = lab[g[k, 0], g[k, 1], g[k, 2]]
keep = lab[g[:, 0], g[:, 1], g[:, 2]] == sl
sel = idx[keep]
X = xyz[sel]
print("连通域高斯", len(sel))

# ---- 统计离群点剔除（去掉连在琴上的细丝/远端碎屑）----
tree = cKDTree(X)
d, _ = tree.query(X, k=9)
mean_d = d[:, 1:].mean(1)
thr = np.percentile(mean_d, 99.0) * 1.2
solid = mean_d <= thr
print(f"离群剔除：{int((~solid).sum())} 点，阈值 {thr:.4f}")

# 只保留主体包围盒内的（去掉沿细丝延伸的少数点）
sel, X = sel[solid], X[solid]
lo = np.percentile(X, 1, axis=0); hi = np.percentile(X, 99, axis=0)
inside = np.all((X > lo - 0.05) & (X < hi + 0.05), axis=1)
sel, X = sel[inside], X[inside]
print("最终高斯", len(sel), "包围盒", np.round(X.min(0), 3), np.round(X.max(0), 3),
      "尺寸", np.round(X.max(0) - X.min(0), 3))

# ---- 写 PLY ----
hdr = b"".join(header).replace(f"element vertex {n}".encode(), f"element vertex {len(sel)}".encode())
body = np.asarray(mm[sel]).astype(np.float32)
with open(OUT, "wb") as f:
    f.write(hdr)
    f.write(body.tobytes())
print("写出", OUT, os.path.getsize(OUT) / 1e6, "MB")

# ---- 渲染验证 ----
SH_C0 = 0.28209479177387814
rgb = np.clip(0.5 + SH_C0 * body[:, [i["f_dc_0"], i["f_dc_1"], i["f_dc_2"]]], 0, 1)
sc = np.exp(body[:, [i["scale_0"], i["scale_1"], i["scale_2"]]].max(1))
op = 1 / (1 + np.exp(-body[:, i["opacity"]]))
vis = op > 0.05
Pv, Cv, Sv = X[vis], rgb[vis], sc[vis]
ctr = (X.min(0) + X.max(0)) / 2
rad = float(np.linalg.norm(X.max(0) - X.min(0))) / 2


def snap(eye_dir, name, W=700, H=900, fov=45.0, dist=None):
    dist = dist or rad * 2.6
    eye = ctr + np.array(eye_dir, np.float32) * dist
    fwd = ctr - eye; fwd /= np.linalg.norm(fwd)
    up0 = np.array([0, -1, 0], np.float32)
    right = np.cross(fwd, up0); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = Pv - eye
    xc, yc, zc = rel @ right, rel @ up, rel @ fwd
    f = (H / 2) / np.tan(np.radians(fov) / 2)
    m = zc > 0.02
    sx = W / 2 + f * xc[m] / zc[m]
    sy = H / 2 - f * yc[m] / zc[m]
    z = zc[m]; c = Cv[m]
    rpx = np.clip(np.rint(Sv[m] * f / z).astype(np.int32), 0, 14)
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
    Image.fromarray((img*255).astype(np.uint8)).save(f"{IMGDIR}/{name}.png")
    print("渲染", name, "eye", np.round(eye, 2))


snap((0, 0, 1), "front")
snap((0, 0, -1), "back")
snap((1, 0, 0), "side")
snap((0.7, -0.35, 0.7), "three_quarter")
