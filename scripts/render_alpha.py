#!/usr/bin/env python3
"""用逐像素 alpha 混合渲染 3DGS（接近 SuperSplat 的真实观感），从背面和侧面看。"""
import os
# Where the working files live. The raw point cloud that these scripts
# clean and render is not in the repository; point this at the directory
# that holds it.
ROOT = os.environ.get("PIPA_SCAN_DIR", os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import numpy as np, os
from PIL import Image

OUT = os.path.join(ROOT, "3dgs-work", "/crop_preview")
os.makedirs(OUT, exist_ok=True)
SH_C0 = 0.28209479177387814


def load(p):
    with open(p, "rb") as f:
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
    mm = np.memmap(p, np.float32, "r", off, shape=(n, len(props)))
    xyz = np.asarray(mm[:, [i["x"], i["y"], i["z"]]]).astype(np.float32)
    op = 1/(1+np.exp(-np.asarray(mm[:, i["opacity"]]).astype(np.float32)))
    col = np.clip(.5+SH_C0*np.asarray(mm[:, [i["f_dc_0"], i["f_dc_1"], i["f_dc_2"]]]), 0, 1)
    sc = np.exp(np.asarray(mm[:, [i["scale_0"], i["scale_1"], i["scale_2"]]]).astype(np.float32))
    return xyz, op, col, sc


def render(P, A, C, S, eye, target, name, W=760, H=900, fov=42):
    eye = np.asarray(eye, np.float32); target = np.asarray(target, np.float32)
    fwd = target-eye; fwd /= np.linalg.norm(fwd)
    up0 = np.array([0,-1,0], np.float32)
    right = np.cross(fwd, up0); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = P-eye
    xc, yc, zc = rel@right, rel@up, rel@fwd
    f = (H/2)/np.tan(np.radians(fov)/2)
    m = zc > 0.05
    sx = W/2 + f*xc[m]/zc[m]; sy = H/2 - f*yc[m]/zc[m]
    z = zc[m]; a = A[m]; c = C[m]; s = S[m].max(1)
    rad = np.clip(s*f/z, 0.5, 60)
    img = np.ones((H, W, 3), np.float32)
    o = np.argsort(-z)                       # 远到近
    sx, sy, z, a, c, rad = sx[o], sy[o], z[o], a[o], c[o], rad[o]
    for k in range(len(sx)):
        r = rad[k]
        if r < 0.6: continue
        x0, x1 = max(0, int(sx[k]-r)), min(W, int(sx[k]+r)+1)
        y0, y1 = max(0, int(sy[k]-r)), min(H, int(sy[k]+r)+1)
        if x1 <= x0 or y1 <= y0: continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d2 = ((xx-sx[k])**2+(yy-sy[k])**2)/(r*r)
        if d2.min() > 1: continue
        al = a[k]*np.exp(-0.5*d2)
        al = np.clip(al, 0, 0.98)
        sub = img[y0:y1, x0:x1]
        sub[:] = sub*(1-al[...,None]) + c[k]*al[...,None]
    Image.fromarray((np.clip(img,0,1)*255).astype(np.uint8)).save(f"{OUT}/{name}.png")
    print("wrote", name, "pts", m.sum())


if __name__ == "__main__":
    files = {
        "clean": os.path.join(ROOT, "3dgs-work", "/pipa_clean_v1.ply"),
        "raw_cc": None,
    }
    for tag, p in files.items():
        if p:
            P, A, C, S = load(p)
        else:
            X = np.load("/tmp/cc_xyz.npy")
            # 连通域版颜色从原文件取
            P0, A0, C0, S0 = load(os.path.join(ROOT, "3dgs-work", "/pipa_3dgs_v1.ply"))
            P, A, C, S = P0, A0, C0, S0
        ctr = np.array([0.0, 1.0, -0.35], np.float32)
        render(P, A, C, S, ctr+np.array([0,0,-4]), ctr, f"alpha_{tag}_back")
        render(P, A, C, S, ctr+np.array([4,0,-1.2]), ctr, f"alpha_{tag}_side")
