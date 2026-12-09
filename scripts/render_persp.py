#!/usr/bin/env python3
"""透视点云渲染：绕目标环绕若干角度出图，用来肉眼确认场景内容。"""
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
OUT = os.path.join(ROOT, "3dgs-work", "/persp")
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
keep = (1 / (1 + np.exp(-op)) > 0.15) & (sc < 0.25)
P, C, S = xyz[keep], rgb[keep], sc[keep]
print("points", P.shape)


def render(target, radius, height, theta_deg, name, W=800, H=800, fov=55.0):
    th = np.radians(theta_deg)
    eye = target + np.array([radius * np.cos(th), height, radius * np.sin(th)])
    fwd = target - eye; fwd /= np.linalg.norm(fwd)
    up0 = np.array([0, -1, 0], np.float32)          # y 向下为正，取 -y 为世界上方
    right = np.cross(fwd, up0); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = P - eye
    xc = rel @ right; yc = rel @ up; zc = rel @ fwd
    f = (H / 2) / np.tan(np.radians(fov) / 2)
    m = zc > 0.05
    sx = W / 2 + f * xc[m] / zc[m]
    sy = H / 2 - f * yc[m] / zc[m]
    z = zc[m]; c = C[m]; sm = S[m]
    rpx = np.clip(np.rint(sm * f / z).astype(np.int32), 0, 12)
    ui, vi = np.rint(sx).astype(np.int32), np.rint(sy).astype(np.int32)
    ok = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
    ui, vi, z, c, rpx = ui[ok], vi[ok], z[ok], c[ok], rpx[ok]
    img = np.ones((H, W, 3), np.float32) * 0.95
    o = np.argsort(-z)                                # 远先画
    ui, vi, c, rpx = ui[o], vi[o], c[o], rpx[o]
    for r in range(13):
        sel = rpx == r
        if not sel.any(): continue
        if r == 0:
            img[vi[sel], ui[sel]] = c[sel]; continue
        yy, xx = np.mgrid[-r:r+1, -r:r+1]
        k = (xx**2 + yy**2) <= r*r
        for dx, dy in zip(xx[k], yy[k]):
            img[np.clip(vi[sel]+dy, 0, H-1), np.clip(ui[sel]+dx, 0, W-1)] = c[sel]
    Image.fromarray((img*255).astype(np.uint8)).save(f"{OUT}/{name}.png")
    print("wrote", name, "eye", np.round(eye, 2))


if __name__ == "__main__":
    tx, ty, tz = 0.3, 1.0, -0.4
    rad = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    tag = sys.argv[2] if len(sys.argv) > 2 else "r3"
    for k, ang in enumerate((0, 45, 90, 135, 180, 225, 270, 315)):
        render(np.array([tx, ty, tz]), rad, 0.6, ang, f"{tag}_a{ang:03d}")
