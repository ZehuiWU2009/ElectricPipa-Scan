#!/usr/bin/env python3
"""读取 3DGS 的 PLY，做包围盒统计并渲染三向正交投影，用来定位要裁的物体。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import struct, sys, os
import numpy as np

PLY = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "3dgs-work", "/proj")

# --- 解析头 ---
with open(PLY, "rb") as f:
    header_lines = []
    while True:
        line = f.readline()
        header_lines.append(line)
        if line.strip() == b"end_header":
            break
    offset = f.tell()

props = []
n_vert = 0
for line in header_lines:
    s = line.decode("ascii", "ignore").strip()
    if s.startswith("element vertex"):
        n_vert = int(s.split()[-1])
    elif s.startswith("property float"):
        props.append(s.split()[-1])

n_props = len(props)
print(f"vertices={n_vert} props={n_props} header={offset}B file={os.path.getsize(PLY)}B")
assert os.path.getsize(PLY) == offset + n_vert * n_props * 4, "尺寸与头不符"

mm = np.memmap(PLY, dtype=np.float32, mode="r", offset=offset, shape=(n_vert, n_props))
idx = {name: i for i, name in enumerate(props)}

xyz = np.asarray(mm[:, [idx["x"], idx["y"], idx["z"]]])
op = np.asarray(mm[:, idx["opacity"]])
scale = np.asarray(mm[:, [idx["scale_0"], idx["scale_1"], idx["scale_2"]]])
smax = scale.max(axis=1)

SH_C0 = 0.28209479177387814
rgb = np.clip(0.5 + SH_C0 * np.asarray(mm[:, [idx["f_dc_0"], idx["f_dc_1"], idx["f_dc_2"]]]), 0, 1)
sigm = 1.0 / (1.0 + np.exp(-op))

print("bbox min", np.round(xyz.min(0), 3), "max", np.round(xyz.max(0), 3))
print("center", np.round(xyz.mean(0), 3), "extent", np.round(xyz.max(0) - xyz.min(0), 3))
for q in (0.01, 0.05, 0.5, 0.95, 0.99):
    print(f"  xyz q{q}", np.round(np.percentile(xyz, q * 100, axis=0), 3))
print("opacity sigmoid: q01/50/99", np.round(np.percentile(sigm, [1, 50, 99]), 3))
print("scale max: q50/99", np.round(np.percentile(smax, [50, 99]), 4))

keep = (sigm > 0.05) & (smax < np.percentile(smax, 99.9))
print("keep after opacity/scale filter:", int(keep.sum()), f"({keep.mean()*100:.1f}%)")

P = xyz[keep]
C = rgb[keep]
S = smax[keep]

# --- 三向正交投影，点大小按 scale 反映 ---
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)

def render(px, py, depth, colors, sizes, name, W=1200, H=1200):
    lo = np.percentile(np.stack([px, py], 1), 0.2, axis=0)
    hi = np.percentile(np.stack([px, py], 1), 99.8, axis=0)
    span = max(hi[0] - lo[0], hi[1] - lo[1])
    # 等比
    cx, cy = (lo + hi) / 2
    lo = np.array([cx - span / 2, cy - span / 2])
    u = (px - lo[0]) / span * (W - 1)
    v = (py - lo[1]) / span * (H - 1)
    ui = np.rint(u).astype(np.int32)
    vi = np.rint(v).astype(np.int32)
    ok = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
    ui, vi, d = ui[ok], vi[ok], depth[ok]
    cc = colors[ok]
    ss = sizes[ok]
    img = np.ones((H, W, 3), dtype=np.float32) * 0.10
    # 远到近逐点写入，近的覆盖远的
    order = np.argsort(-d)
    ui, vi, cc = ui[order], vi[order], cc[order]
    rad = np.clip((ss[order] * 900).astype(np.int32), 0, 6)
    for r in range(7):
        m = rad == r
        if not m.any():
            continue
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy > r * r:
                    continue
                xx = np.clip(ui[m] + dx, 0, W - 1)
                yy = np.clip(vi[m] + dy, 0, H - 1)
                img[yy, xx] = cc[m]
    try:
        from PIL import Image
        Image.fromarray((img * 255).astype(np.uint8)).save(f"{name}.png")
    except ImportError:
        with open(f"{name}.ppm", "wb") as f:
            f.write(b"P6\n%d %d\n255\n" % (W, H))
            f.write((img * 255).astype(np.uint8).tobytes())
    print("wrote", name, "view span", round(float(span), 3), "origin", np.round(lo, 3))
    return lo, span

# 世界坐标：x/y 水平，z 上（COLMAP 不保证，先都试）
render(P[:, 0], P[:, 1], P[:, 2], C, S, f"{OUT}_xy")   # 俯视（沿 z）
render(P[:, 0], P[:, 2], P[:, 1], C, S, f"{OUT}_xz")   # 沿 y
render(P[:, 1], P[:, 2], P[:, 0], C, S, f"{OUT}_yz")   # 沿 x
np.save(f"{OUT}_xyz.npy", P)
print("saved points cache", P.shape)
