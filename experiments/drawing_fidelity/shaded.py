"""Shaded orthographic renders of an STL from the sheet's view directions, next to the sheet views."""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sketch_to_cad.mesh import read_triangles

def render(tris, right, up, size=330, light=(0.4, 0.5, 0.75)):
    r, u = np.array(right, float), np.array(up, float); toward = np.cross(r, u)   # toward the viewer
    P = np.array(tris, float)
    x, y, z = P @ r, P @ u, P @ toward
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    facing = n @ toward > 0
    L = np.array(light) / np.linalg.norm(light)
    shade = np.clip((n @ r) * L[0] + (n @ u) * L[1] + (n @ toward) * L[2], 0, 1)
    s = (size - 20) / max(np.ptp(x), np.ptp(y))
    X = (x - x.min()) * s + 10; Y = (y.max() - y) * s + 10
    img = Image.new("RGB", (size, size), "white"); d = ImageDraw.Draw(img)
    for i in np.argsort(z.mean(1)):
        if facing[i]:
            g = int(70 + 170 * shade[i]); d.polygon(list(zip(X[i], Y[i])), fill=(g, g, min(255, g + 25)))
    return img

if __name__ == "__main__":
    stl, sheet_path, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    tris = read_triangles(stl); sheet = Image.open(sheet_path).convert("RGB")
    views = [("A from -Y", (1, 0, 0), (0, 0, 1), (365, 680, 610, 1010)),
             ("B from +X", (0, 1, 0), (0, 0, 1), (755, 680, 1010, 1010)),
             ("C from +Y", (-1, 0, 0), (0, 0, 1), (1215, 680, 1415, 1010)),
             ("D from -X", (0, -1, 0), (0, 0, 1), (1600, 680, 1860, 1010)),
             ("iso", (0.8, 0.6, 0), (-0.25, 0.33, 0.91), (980, 290, 1230, 640))]
    W = 340 * len(views); img = Image.new("RGB", (W, 720), "white"); d = ImageDraw.Draw(img)
    for k, (name, right, up, box) in enumerate(views):
        c = sheet.crop(box); c.thumbnail((330, 330)); img.paste(c, (k * 340 + 5, 20))
        img.paste(render(tris, right, up), (k * 340 + 5, 380)); d.text((k * 340 + 8, 4), name, fill="black")
    d.text((8, 362), "model (shaded, same direction)", fill="black")
    img.save(out)
