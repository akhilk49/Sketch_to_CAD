"""Camera fit for perspective sketches (no view boxes): find the viewing angle at which the model's
outline lies closest to the sketch's strokes, inside a box around the drawn object.

Score = mean distance from the model's outline to the nearest stroke, in % of the box diagonal
(0 = every outline point lies on a stroke). One-sided: construction lines and shading only add ink,
so they cannot make the score worse, but they can make a wrong shape look acceptable. Orthographic
projection, model fitted to the box; the sketch's own perspective is ignored.
Measured on 8 OpenSketch student sketches with known cameras (MCP_SERVER.md, PROGRESS.md 14 Dec
2026): the fitted angle is often NOT the true camera angle, and the true shape beat a box or
ellipsoid of the same size on 6 of 8 sketches (box-like bottles did not separate). A rough signal for
comparing revisions of one part against one sketch, never proof of a correct part.
"""
import io
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .model_views import view_axes

NOTE = ("Stroke distance at the best-fitting viewing angle (outline only, one-sided, orthographic). "
        "Lower is closer. A rough signal for comparing revisions against the same sketch; the fitted "
        "angle may not be the sketch's real angle, and a wrong shape can score well. Not proof.")


def sample_surface(triangles, n=40000, seed=0):
    """Area-weighted points on the mesh surface (deterministic)."""
    tri = np.asarray(triangles, dtype=float)
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tri), n, p=area / area.sum())
    uv = rng.random((n, 2))
    flip = uv.sum(axis=1) > 1
    uv[flip] = 1 - uv[flip]
    t = tri[pick]
    return t[:, 0] + uv[:, :1] * (t[:, 1] - t[:, 0]) + uv[:, 1:] * (t[:, 2] - t[:, 0])


def outline(points, azimuth, elevation, res=160):
    """Outline pixels (rows, cols) of the model silhouette seen from (azimuth, elevation)."""
    right, up, _ = view_axes(azimuth, elevation)
    x, y = points @ right, -(points @ up)
    span = max(np.ptp(x), np.ptp(y), 1e-9)
    s = (res - 8) / span
    mask = np.zeros((res, res), bool)
    mask[((y - y.min()) * s + 4).astype(int), ((x - x.min()) * s + 4).astype(int)] = True
    mask = ndimage.binary_fill_holes(ndimage.binary_closing(ndimage.binary_dilation(mask), np.ones((3, 3)), iterations=2))
    return np.nonzero(mask & ~ndimage.binary_erosion(mask))


def _place(rows, cols, box):
    """Scale (one factor) and move the outline so its bounding box fills the object box."""
    x0, y0, x1, y1 = box
    sx = (x1 - x0) / max(np.ptp(cols), 1)
    sy = (y1 - y0) / max(np.ptp(rows), 1)
    s = math.sqrt(sx * sy)
    px = (cols - (cols.min() + cols.max()) / 2) * s + (x0 + x1) / 2
    py = (rows - (rows.min() + rows.max()) / 2) * s + (y0 + y1) / 2
    return px, py


def _distance(points, azimuth, elevation, dist, box):
    rows, cols = outline(points, azimuth, elevation)
    px, py = _place(rows, cols, box)
    h, w = dist.shape
    return float(dist[np.clip(py.astype(int), 0, h - 1), np.clip(px.astype(int), 0, w - 1)].mean())


def stroke_distance_map(gray: np.ndarray) -> np.ndarray:
    # Threshold halfway between paper and the darkest strokes, so faint pencil sketches keep their lines.
    threshold = (255 + np.percentile(gray, 0.5)) / 2
    return ndimage.distance_transform_edt(~(gray < threshold))


def fit_view(image: Image.Image, object_box, triangles, elevations=range(-10, 80, 10)):
    """Best (azimuth, elevation) and its stroke distance; overlay PNG of the model outline on the sketch."""
    x0, y0, x1, y1 = (float(v) for v in object_box)
    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height and x1 - x0 >= 20 and y1 - y0 >= 20):
        raise ValueError("object_box must be x0, y0, x1, y1 inside the sketch, at least 20 px each way.")
    box = (x0, y0, x1, y1)
    gray = np.asarray(image.convert("L"), dtype=float)
    dist = stroke_distance_map(gray)
    points = sample_surface(triangles)
    coarse = sorted((_distance(points, az, el, dist, box), az, el) for az in range(0, 360, 10) for el in elevations)
    best = min((_distance(points, az + da, el + de, dist, box), (az + da) % 360, el + de)
               for _, az, el in coarse[:3] for da in (-5, -2.5, 0, 2.5, 5) for de in (-5, -2.5, 0, 2.5, 5)
               if -90 <= el + de <= 90)
    diag = math.hypot(x1 - x0, y1 - y0)
    rows, cols = outline(points, best[1], best[2], res=400)
    px, py = _place(rows, cols, box)
    sheet = image.convert("RGB")
    sheet = Image.blend(sheet, Image.new("RGB", sheet.size, "white"), 0.45)
    draw = ImageDraw.Draw(sheet)
    draw.rectangle(box, outline="#9aa3b5")
    for x, y in zip(px, py):
        draw.ellipse((x - 1, y - 1, x + 1, y + 1), fill="#1f5fd0")
    draw.text((8, 8), f"Model outline (blue) at azimuth {best[1]:g}, elevation {best[2]:g}: "
                      f"stroke distance {100 * best[0] / diag:.1f}% of box diagonal", fill="#1f2a44")
    buffer = io.BytesIO()
    sheet.save(buffer, format="PNG")
    return {"azimuth_deg": best[1], "elevation_deg": best[2],
            "stroke_distance_pct": round(100 * best[0] / diag, 2), "object_box": list(box),
            "runner_up_angles": [[a, e] for _, a, e in coarse[1:4]], "note": NOTE}, buffer.getvalue()
