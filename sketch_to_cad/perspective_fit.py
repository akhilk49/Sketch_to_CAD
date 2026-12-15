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


def fit_view(image: Image.Image, object_box, triangles, elevations=range(-10, 80, 10), angle=None):
    """Best (azimuth, elevation) and its stroke distance; overlay PNG of the model outline on the sketch.
    With angle=(azimuth, elevation) no search is made: that fixed camera is scored (comparable across revisions)."""
    x0, y0, x1, y1 = (float(v) for v in object_box)
    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height and x1 - x0 >= 20 and y1 - y0 >= 20):
        raise ValueError("object_box must be x0, y0, x1, y1 inside the sketch, at least 20 px each way.")
    box = (x0, y0, x1, y1)
    gray = np.asarray(image.convert("L"), dtype=float)
    dist = stroke_distance_map(gray)
    points = sample_surface(triangles)
    if angle is not None:
        coarse = [(_distance(points, angle[0], angle[1], dist, box), angle[0], angle[1])]
        best = coarse[0]
    else:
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


EDGE_NOTE = ("Edge match at the locked camera. Model edges: the model's visible creases and outline (blue). "
             "precision = share of them lying on a sketch stroke; recall = share of the sketch's bold strokes in "
             "the box that a model edge explains (red = bold strokes nothing explains: missing or misplaced "
             "features, or construction lines). Rough signal; measured on OpenSketch it separated the true shape "
             "from a same-size box on only some sketches. Not proof.")


def visible_edges(triangles, azimuth, elevation, box, crease_deg=30):
    """Sketch-pixel points along the mesh's visible creases (> crease_deg), outline and open boundary,
    placed in the object box the same way as the outline fit. Works for any triangle mesh (STL or OBJ)."""
    tri = np.asarray(triangles, dtype=float)
    right, up, toward = view_axes(azimuth, elevation)
    surface = sample_surface(tri, 60000)
    x, y = surface @ right, -(surface @ up)
    x0, y0, x1, y1 = box
    s = math.sqrt((x1 - x0) / max(np.ptp(x), 1e-9) * (y1 - y0) / max(np.ptp(y), 1e-9))
    mx, my = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    to_px = lambda p: np.c_[(p @ right - mx) * s + (x0 + x1) / 2, (-(p @ up) - my) * s + (y0 + y1) / 2]
    size = float(np.ptp(tri.reshape(-1, 3), axis=0).max())
    _, vid = np.unique(np.round(tri.reshape(-1, 3) / (size * 1e-6)).astype(np.int64), axis=0, return_inverse=True)
    vid = vid.reshape(-1, 3)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)
    edges = np.sort(np.concatenate([vid[:, [0, 1]], vid[:, [1, 2]], vid[:, [2, 0]]]), axis=1)
    face = np.tile(np.arange(len(tri)), 3)
    ends = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges, face, ends = edges[order], face[order], ends[order]
    first = np.r_[True, np.any(edges[1:] != edges[:-1], axis=1)]
    group = np.cumsum(first) - 1
    face_a, face_b = face[first], np.full(int(first.sum()), -1)
    face_b[group[~first]] = face[~first]
    ends = ends[first]
    facing = normal @ toward > 0
    keep = face_b < 0                                    # open boundary (unclosed meshes)
    pair = np.flatnonzero(face_b >= 0)
    a, b = face_a[pair], face_b[pair]
    crease = np.einsum("ij,ij->i", normal[a], normal[b]) < math.cos(math.radians(crease_deg))
    keep[pair] = (crease | (facing[a] != facing[b])) & (facing[a] | facing[b])
    ends = ends[keep]
    rows, cols = outline(surface, azimuth, elevation, res=400)      # the exact outline is always visible
    rim = np.c_[_place(rows, cols, box)]
    if not len(ends):
        return rim
    pa, pb = to_px(ends[:, 0]), to_px(ends[:, 1])
    da, db = ends[:, 0] @ toward, ends[:, 1] @ toward
    count = np.maximum(1, np.ceil(np.linalg.norm(pb - pa, axis=1) / 1.5)).astype(int)
    index = np.repeat(np.arange(len(pa)), count)
    t = (np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)) / np.repeat(count, count)
    points = pa[index] + (pb - pa)[index] * t[:, None]
    depth = da[index] + (db - da)[index] * t
    # Hidden creases: compare with a depth buffer splatted from dense surface samples (3 px max filter closes gaps).
    w, h = int(x1) + 40, int(y1) + 40
    splat = to_px(surface)
    zbuf = np.full((h, w), -np.inf)
    np.maximum.at(zbuf, (np.clip(splat[:, 1].astype(int), 0, h - 1), np.clip(splat[:, 0].astype(int), 0, w - 1)),
                  surface @ toward)
    zbuf = ndimage.maximum_filter(zbuf, 3)
    seen = depth >= zbuf[np.clip(points[:, 1].astype(int), 0, h - 1), np.clip(points[:, 0].astype(int), 0, w - 1)] - 0.03 * size
    return np.concatenate([rim, points[seen]])


def edge_match(image: Image.Image, object_box, triangles, azimuth, elevation, tolerance_pct=1.5):
    """Two-sided line comparison at a given camera; returns (scores, overlay PNG)."""
    box = tuple(float(v) for v in object_box)
    gray = np.asarray(image.convert("L"), dtype=float)
    h, w = gray.shape
    tol = tolerance_pct / 100 * math.hypot(box[2] - box[0], box[3] - box[1])
    points = visible_edges(triangles, azimuth, elevation, box)
    points = points[(points[:, 0] >= 0) & (points[:, 0] < w) & (points[:, 1] >= 0) & (points[:, 1] < h)].astype(int)
    darkest = np.percentile(gray, 0.5)
    bold = gray < darkest + (255 - darkest) * 0.25        # the confident, final lines
    inside = np.zeros_like(bold)
    inside[int(box[1]):int(box[3]), int(box[0]):int(box[2])] = True
    bold &= inside
    model = np.zeros((h, w), bool)
    model[points[:, 1], points[:, 0]] = True
    near_model = ndimage.distance_transform_edt(~model) <= tol
    precision = float(np.mean(stroke_distance_map(gray)[points[:, 1], points[:, 0]] <= tol)) if len(points) else 0.0
    recall = float(np.mean(near_model[bold])) if bold.any() else 0.0
    sheet = np.asarray(Image.blend(image.convert("RGB"), Image.new("RGB", image.size, "white"), 0.6)).copy()
    sheet[bold & near_model] = (120, 120, 120)
    sheet[bold & ~near_model] = (215, 40, 40)
    sheet[ndimage.binary_dilation(model)] = (31, 95, 208)
    overlay = Image.fromarray(sheet)
    ImageDraw.Draw(overlay).text((8, 8), f"Blue: model edges. Red: bold sketch lines no model edge explains. "
                                          f"Lines on strokes {100 * precision:.0f}%, bold lines explained {100 * recall:.0f}%",
                                 fill="#1f2a44")
    buffer = io.BytesIO()
    overlay.save(buffer, format="PNG")
    f1 = 2 * precision * recall / max(precision + recall, 1e-9)
    return {"edge_precision": round(precision, 3), "edge_recall": round(recall, 3), "edge_f1": round(f1, 3),
            "tolerance_px": round(tol, 1), "note": EDGE_NOTE}, buffer.getvalue()
