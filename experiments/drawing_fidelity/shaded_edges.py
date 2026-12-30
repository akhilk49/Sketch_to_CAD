"""Shaded renders with visible CAD edges drawn on top (like a CAD viewer), next to the sheet views.
Usage: python shaded_edges.py model.step model.stl sheet.png out.png"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import cadquery as cq
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sketch_to_cad.mesh import read_triangles

VIEWS = [("A from -Y", (1, 0, 0), (0, 0, 1), (365, 680, 610, 1010)),
         ("B from +X", (0, 1, 0), (0, 0, 1), (755, 680, 1010, 1010)),
         ("C from +Y", (-1, 0, 0), (0, 0, 1), (1215, 680, 1415, 1010)),
         ("D from -X", (0, -1, 0), (0, 0, 1), (1600, 680, 1860, 1010)),
         ("iso", (0.8, 0.6, 0), (-0.25, 0.33, 0.91), (980, 290, 1230, 640))]


def render(tris, polylines, right, up, size=420):
    r = np.array(right, float); r /= np.linalg.norm(r)
    u = np.array(up, float); u -= r * (u @ r); u /= np.linalg.norm(u)
    toward = np.cross(r, u)
    P = np.array(tris, float); x, y, z = P @ r, P @ u, P @ toward
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    shade = np.clip(0.35 * (n @ r) + 0.45 * (n @ u) + 0.8 * (n @ toward), 0, 1)
    s = (size - 30) / max(np.ptp(x), np.ptp(y)); ox, oy = x.min(), y.max()
    X = (x - ox) * s + 15; Y = (oy - y) * s + 15
    img = Image.new("RGB", (size, size), "white"); d = ImageDraw.Draw(img)
    depth = Image.new("F", (size, size), -1e9); dd = ImageDraw.Draw(depth)
    for i in np.argsort(z.mean(1)):
        pts = list(zip(X[i], Y[i]))
        if n[i] @ toward > 0:
            g = int(90 + 150 * shade[i]); d.polygon(pts, fill=(g, g, min(255, g + 20)))
        dd.polygon(pts, fill=float(z[i].max()))
    D = np.array(depth)
    for line in polylines:
        q = np.array(line); qx = (q @ r - ox) * s + 15; qy = (oy - q @ u) * s + 15; qz = q @ toward
        for (x0, y0, z0), (x1, y1, z1) in zip(zip(qx, qy, qz), zip(qx[1:], qy[1:], qz[1:])):
            cx, cy = int((x0 + x1) / 2), int((y0 + y1) / 2)
            if 0 <= cx < size and 0 <= cy < size and (z0 + z1) / 2 >= D[cy, cx] - 0.15:
                d.line([(x0, y0), (x1, y1)], fill=(20, 20, 30), width=1)
    return img


def edge_polylines(step):
    from drafting_edges import drafting_polylines
    return drafting_polylines(cq.importers.importStep(str(step)).val(), per_mm=4)


if __name__ == "__main__":
    step, stl, sheet, out = sys.argv[1:5]
    tris = read_triangles(Path(stl)); lines = edge_polylines(step); sheet = Image.open(sheet).convert("RGB")
    size = 420; img = Image.new("RGB", (len(VIEWS) * (size + 10), 2 * size + 40), "white"); g = ImageDraw.Draw(img)
    for k, (name, right, up, box) in enumerate(VIEWS):
        c = sheet.crop(box); c.thumbnail((size, size)); img.paste(c, (k * (size + 10), 20))
        img.paste(render(tris, lines, right, up, size), (k * (size + 10), size + 35))
        g.text((k * (size + 10) + 4, 4), "SHEET " + name, fill="black"); g.text((k * (size + 10) + 4, size + 22), "MODEL " + name, fill="black")
    img.save(out)
