#!/usr/bin/env python3
"""从背面看琴身表面：高度场 + 侧视轮廓，对比原始连通域与裁剪版。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np
from PIL import Image

OUT = os.path.join(ROOT, "3dgs-work", "/crop_preview")
PLY = os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")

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

Xcc = np.load("/tmp/cc_xyz.npy")  # 原始连通域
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


def heightfield(X, name, W=110, H=110):
    """琴身范围 x[-0.3,0.8], y[0.2,2.0]，取每格 z 最小值(背面最外)"""
    x0, x1, y0, y1 = -0.35, 0.85, 0.2, 2.05
    s = X[(X[:, 0] >= x0) & (X[:, 0] < x1) & (X[:, 1] >= y0) & (X[:, 1] < y1)]
    grid = np.full((H, W), np.nan, np.float32)
    cnt = np.zeros((H, W), np.int32)
    ux = ((s[:, 0] - x0) / (x1 - x0) * W).astype(int)
    uy = ((s[:, 1] - y0) / (y1 - y0) * H).astype(int)
    ok = (ux >= 0) & (ux < W) & (uy >= 0) & (uy < H)
    ux, uy, zz = ux[ok], uy[ok], s[ok, 2]
    for k in np.argsort(zz):
        if np.isnan(grid[uy[k], ux[k]]):
            grid[uy[k], ux[k]] = zz[k]
        cnt[uy[k], ux[k]] += 1
    print(f"\n[{name}] 覆盖 {np.isfinite(grid).sum()}/{W*H} 格, z 范围 {np.nanmin(grid):.3f}..{np.nanmax(grid):.3f}")
    # 平滑后画伪彩图
    from scipy.ndimage import uniform_filter
    g = np.where(np.isnan(grid), 0, grid)
    w = np.isfinite(grid).astype(float)
    sm = uniform_filter(g, 5) / np.maximum(uniform_filter(w, 5), 1e-6)
    sm[uniform_filter(w, 5) < 0.2] = np.nan
    vmin, vmax = np.nanpercentile(sm, [2, 98])
    norm = np.clip((sm - vmin) / (vmax - vmin), 0, 1)
    # 深=蓝, 浅=红；负值(凸出)更蓝
    img = np.zeros((H, W, 3), np.float32)
    img[..., 0] = norm
    img[..., 2] = 1 - norm
    img[np.isnan(sm)] = 1
    Image.fromarray((np.repeat(np.repeat(img, 6, 0), 6, 1) * 255).astype(np.uint8)).save(f"{OUT}/hf_{name}.png")
    # 打印中部横向剖面
    for yy in (0.35, 0.5, 0.65):
        row = sm[int(yy * H)]
        vals = [f"{v:5.2f}" if np.isfinite(v) else "  --" for v in row[::10]]
        print(f"  y={y0+yy*(y1-y0):4.2f}: " + " ".join(vals))
    # 中部是否凹陷：中心与周边 z 对比
    cy, cx = H // 2, W // 2
    print(f"  中心 z={sm[cy,cx]:.3f} 左={sm[cy,cx-15]:.3f} 右={sm[cy,cx+15]:.3f} 上={sm[cy-15,cx]:.3f} 下={sm[cy+15,cx]:.3f}")


heightfield(Xcc, "cc")
heightfield(Xcl, "clean")


def side_profile(X, name, W=1000, H=700):
    """从 +x 看，画 (z,y)，z 负方向为背板凸出"""
    SH_C0 = 0.28209479177387814
    s = X[(X[:, 1] >= 0.1) & (X[:, 1] <= 2.1)]
    z, y = -s[:, 2], s[:, 1]  # z 取反让凸出朝右
    lo = np.array([-0.6, 0.1]); hi = np.array([0.6, 2.1])
    px = (z - lo[0]) / (hi[0] - lo[0]) * (W - 1)
    py = (y - lo[1]) / (hi[1] - lo[1]) * (H - 1)
    ui, vi = np.rint(px).astype(int), np.rint((H - 1) - py).astype(int)
    ok = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
    img = np.ones((H, W, 3), np.float32) * 0.97
    img[vi[ok], ui[ok]] = [0.15, 0.12, 0.10]
    Image.fromarray((img * 255).astype(np.uint8)).save(f"{OUT}/side_{name}.png")
    print("wrote side", name)


side_profile(Xcc, "cc")
side_profile(Xcl, "clean")
