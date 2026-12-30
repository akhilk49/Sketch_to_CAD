"""Draw the model's visible edges (red) directly on each sheet view, at the sheet's scale and the
best-fit position, so interior lines (parting lines, vents, bands) can be compared one-to-one.
Usage: python edge_overlay.py views.json model.step model.stl out.png"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import signal
import cadquery as cq
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from sketch_to_cad.mesh import read_triangles
from fidelity import drawn_silhouette

DIRS = {"A": ((1, 0, 0), (0, 0, 1)), "B": ((0, 1, 0), (0, 0, 1)), "C": ((-1, 0, 0), (0, 0, 1)), "D": ((0, -1, 0), (0, 0, 1))}


def project(P, r, u, s):
    return P @ np.array(r, float) * s, -(P @ np.array(u, float)) * s, P @ np.cross(r, u)


def main(views_path, step, stl, out):
    cfg = json.loads(Path(views_path).read_text()); s = cfg["px_per_mm"]
    sheet = Image.open(cfg["sheet"]).convert("RGB")
    tris = np.array(read_triangles(Path(stl)), float)
    shape = cq.importers.importStep(str(step)).val()
    from drafting_edges import drafting_polylines
    lines = drafting_polylines(shape)
    tiles = []
    for view in cfg["views"]:
        r, u = DIRS[view["name"][0]]
        x0, y0, x1, y1 = view["box"]
        drawn = drawn_silhouette(sheet, view["box"])
        X, Y, Z = project(tris.reshape(-1, 3), r, u, s)
        X, Y, Z = X.reshape(-1, 3), Y.reshape(-1, 3), Z.reshape(-1, 3)
        ox, oy = X.min(), Y.min()
        w, h = int(X.max() - ox) + 2, int(Y.max() - oy) + 2
        sil = Image.new("1", (w, h), 0); depth = Image.new("F", (w, h), -1e9)
        ds, dd = ImageDraw.Draw(sil), ImageDraw.Draw(depth)
        for i in np.argsort(Z.mean(1)):
            pts = list(zip(X[i] - ox, Y[i] - oy)); ds.polygon(pts, fill=1); dd.polygon(pts, fill=float(Z[i].max()))
        m = np.array(sil, bool); D = np.array(depth)
        corr = signal.fftconvolve(drawn.astype(float), m[::-1, ::-1].astype(float), mode="full")
        dy, dx = np.unravel_index(np.argmax(corr), corr.shape); dy -= m.shape[0] - 1; dx -= m.shape[1] - 1
        tile = sheet.crop(view["box"]).convert("L").convert("RGB")
        tile = Image.blend(tile, Image.new("RGB", tile.size, "white"), 0.35)
        g = ImageDraw.Draw(tile)
        for q in lines:
            qx, qy, qz = project(q, r, u, s); qx -= ox; qy -= oy
            for k in range(len(q) - 1):
                cx, cy = int((qx[k] + qx[k + 1]) / 2), int((qy[k] + qy[k + 1]) / 2)
                if 0 <= cx < w and 0 <= cy < h and (qz[k] + qz[k + 1]) / 2 >= D[cy, cx] - 0.15:
                    g.line([(qx[k] + dx, qy[k] + dy), (qx[k + 1] + dx, qy[k + 1] + dy)], fill=(220, 0, 0), width=1)
        tile = tile.resize((tile.width * 2, tile.height * 2), Image.LANCZOS)
        tiles.append((view["name"], tile))
    W = sum(t.width for _, t in tiles) + 10 * (len(tiles) + 1); H = max(t.height for _, t in tiles) + 30
    img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img); x = 10
    for name, t in tiles:
        img.paste(t, (x, 25)); d.text((x, 6), name + "  (grey = sheet, red = model edges)", fill="black"); x += t.width + 10
    img.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:5])
