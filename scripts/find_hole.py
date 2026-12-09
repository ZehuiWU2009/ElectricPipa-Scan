#!/usr/bin/env python3
"""定位背板缺口：原始模型 / 连通域 / clean 三者的琴背表面对比。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter

OUT = os.path.join(ROOT, "3dgs-work", "/crop_preview")
PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")

# 原始全量
with open(PLY, "rb") as f:
    h = []
    while True:
        l = f.readline(); h.append(l)
        if l.strip() == b"end_header": break
    off = f.tell()
props, n = [], 0
for l in h:
    s = l.decode().strip()
    if s.startswith("element vertex"): n = int(s.split()[-1])
    elif s.startswith("property float"): props.append(s.split()[-1])
i = {k: j for j, k in enumerate(props)}
mm = np.memmap(PLY, np.float32, "r", off, shape=(n, len(props)))
R = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)

Xcc = np.load("/tmp/cc_xyz.npy")

with open("pipa_clean_v1.ply", "rb") as f:
    h2 = []
    while True:
        l = f.readline(); h2.append(l)
        if l.strip() == b"end_header": break
    off2 = f.tell()
props2, n2 = [], 0
for l in h2:
    s = l.decode().strip()
    if s.startswith("element vertex"): n2 = int(s.split()[-1])
    elif s.startswith("property float"): props2.append(s.split()[-1])
i2 = {k: j for j, k in enumerate(props2)}
mm2 = np.memmap("pipa_clean_v1.ply", np.float32, "r", off2, shape=(n2, len(props2)))
Xcl = np.asarray(mm2[:, [i2["x"], i2["y"], i2["z"]]]).astype(np.float32)

# 琴身范围（背板 z 在 -0.75..0.05）
bx = (R[:, 0] > -0.95) & (R[:, 0] < 0.92) & (R[:, 1] > 0.2) & (R[:, 1] < 1.95) & (R[:, 2] > -0.8) & (R[:, 2] < 0.06)
Xraw = R[bx]
print("原始琴身范围点数", len(Xraw), " cc", len(Xcc[(Xcc[:,1]>0.2)&(Xcc[:,1]<1.95)]), " clean", len(Xcl[(Xcl[:,1]>0.2)&(Xcl[:,1]<1.95)]))

x0, x1, y0, y1 = -0.9, 0.9, 0.2, 1.95
W, H = 120, 120

def surface(X):
    g = np.full((H, W), np.nan, np.float32)
    s = X[(X[:,0]>=x0)&(X[:,0]<x1)&(X[:,1]>=y0)&(X[:,1]<y1)]
    ux = ((s[:,0]-x0)/(x1-x0)*W).astype(int)
    uy = ((s[:,1]-y0)/(y1-y0)*H).astype(int)
    ok = (ux>=0)&(ux<W)&(uy>=0)&(uy<H)
    ux, uy, zz = ux[ok], uy[ok], s[ok,2]
    for k in np.argsort(zz):
        if np.isnan(g[uy[k],ux[k]]): g[uy[k],ux[k]] = zz[k]
    return g

gRaw, gCc, gCl = surface(Xraw), surface(Xcc), surface(Xcl)

def smooth(g):
    w = np.isfinite(g).astype(float); v = np.where(np.isnan(g),0,g)
    a = uniform_filter(v,3); b = uniform_filter(w,3)
    out = a/np.maximum(b,1e-6); out[b<0.15]=np.nan
    return out

sR, sC, sL = smooth(gRaw), smooth(gCc), smooth(gCl)
for nm, s in (("原始",sR),("连通域",sC),("clean",sL)):
    print(f"[{nm}] 覆盖 {np.isfinite(s).sum()}, z中位 {np.nanmedian(s):.3f}, z最小 {np.nanmin(s):.3f}")

# 原始比 clean 更凸（z 更负）超过阈值的格子
d = sL - sR
print("\n原始比 clean 更凸的格点数:", int((d>0.03).sum()), " 其中>0.1:", int((d>0.1).sum()), " 最大差", np.nanmax(d))
ys, xs = np.where(d>0.1)
if len(xs):
    print("差异区域 x", round(x0+xs.min()/W*(x1-x0),2), round(x0+xs.max()/W*(x1-x0),2),
          " y", round(y0+ys.min()/H*(y1-y0),2), round(y0+ys.max()/H*(y1-y0),2))

# 画三图 + 差异
def colorize(s, vmin=-0.45, vmax=-0.02):
    norm = np.clip((s-vmin)/(vmax-vmin),0,1)
    img = np.zeros((H,W,3),np.float32)
    img[...,0]=norm; img[...,2]=1-norm
    img[np.isnan(s)]=1
    return Image.fromarray((np.repeat(np.repeat(img,6,0),6,1)*255).astype(np.uint8))

colorize(sR).save(f"{OUT}/surf_raw.png")
colorize(sC).save(f"{OUT}/surf_cc.png")
colorize(sL).save(f"{OUT}/surf_clean.png")
dn = np.clip(d/0.3,0,1)
img = np.zeros((H,W,3),np.float32); img[...,0]=dn; img[np.isnan(d)]=1
Image.fromarray((np.repeat(np.repeat(img,6,0),6,1)*255).astype(np.uint8)).save(f"{OUT}/surf_diff.png")

# 侧视：每个 y 取最凸 z，画曲线数值
print("\n--- 各高度最凸 z：原始 / clean ---")
for yy in np.arange(0.3,1.91,0.15):
    r = sR[int((yy-y0)/(y1-y0)*H)]; c = sL[int((yy-y0)/(y1-y0)*H)]
    print(f" y={yy:4.2f}  原始 {np.nanmin(r):6.3f} (中心{np.nanmedian(r[np.isfinite(r)]):6.3f})  clean {np.nanmin(c):6.3f} (中心{np.nanmedian(c[np.isfinite(c)]):6.3f})")
