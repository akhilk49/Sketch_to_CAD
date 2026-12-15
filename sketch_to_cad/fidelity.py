"""Drawing-fidelity score: how well the built model's outline matches each drawn view.

For every view the user boxed in the measuring step: fill the drawn outline, render the STL's
straight-on silhouette from the same direction at the drawing's scale, slide it to the best
overlap and report IoU, boundary deviation in mm and drawn-vs-model overall size. Deterministic,
local, no AI. Limits: OUTER OUTLINE ONLY (holes, bores and inner lines are not compared); the
best-fit slide hides a pure position offset; values are as good as the sketch and the user's clicks.
A high score is not proof of a correct part.
"""
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, signal

from .mesh import read_triangles
from .sketch_measure import VIEW_AXES, VIEW_LABELS, MeasureRequest, ink_mask, mm_per_px, part_mask

AXES = {"+X": (0, 1), "-X": (0, -1), "+Y": (1, 1), "-Y": (1, -1), "+Z": (2, 1), "-Z": (2, -1)}
MAX_RASTER_PX = 25_000_000
FILES = ("drawing_fidelity.json", "drawing_fidelity.png")
NOTE = ("Outer outline of each boxed view only, model slid to its best-fit position. Holes, bores and "
        "inner lines are not compared. Not proof of a correct part.")


def drawn_silhouette(image, box, threshold=170, strip_crossing=False):
    """Filled outline of the view inside box. strip_crossing=True first drops ink that crosses the
    box edge (dimension/extension lines), as the measuring step does; otherwise thin lines are
    removed by a 7 px opening (which also removes parts thinner than 7 px)."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    ink = ink_mask(image.crop((x0, y0, x1, y1)), threshold)
    if strip_crossing:
        part = part_mask(ink)
        # A box drawn tight enough to touch the outline makes the outline itself "cross the edge"; stripping
        # would then throw the view away (measured: 886 of 11,337 ink px left). Keep the ink in that case.
        ink = part if part.sum() >= 0.3 * ink.sum() else ink
    # Bridge small gaps in the linework, call everything reachable from the box edge
    # background, then shrink back by the same amount. Keep the largest body only.
    r = 3
    square = np.ones((2 * r + 1, 2 * r + 1))
    grown = ndimage.binary_dilation(np.pad(ink, r + 1), square)   # padded: ink at the box edge still has an outside
    labels, _ = ndimage.label(~grown)
    solid = ndimage.binary_erosion(labels != labels[0, 0], square)[r + 1:-r - 1, r + 1:-r - 1]
    if not strip_crossing:
        solid = ndimage.binary_opening(solid, np.ones((7, 7)))
    labels, n = ndimage.label(solid)
    span = _span_fill(ink)
    if n == 0:
        if span.sum() < 400:
            raise ValueError("No closed outline found in view box.")
        return span
    sizes = ndimage.sum(solid, labels, range(1, n + 1))
    filled = labels == (int(np.argmax(sizes)) + 1)
    # A gap in a hand-drawn outline wider than the bridge lets the background fill leak inside, leaving
    # a sliver (measured: 0.2-0.5 % of the view on two hand sketches). Then use the span fill instead.
    return span if filled.sum() < 0.5 * span.sum() else filled


def _span_fill(ink):
    """Gap-tolerant fill: inside = between the outermost ink in its row AND in its column. Exact for
    shapes whose every row and column crosses the outline once (L, T, U, plates, bosses); it closes
    open corners but also fills pockets that are closed on both axes, so it is only a fallback."""
    rows = np.zeros_like(ink)
    cols = np.zeros_like(ink)
    for r in np.flatnonzero(ink.any(axis=1)):
        xs = np.flatnonzero(ink[r])
        rows[r, xs[0]:xs[-1] + 1] = True
    for c in np.flatnonzero(ink.any(axis=0)):
        ys = np.flatnonzero(ink[:, c])
        cols[ys[0]:ys[-1] + 1, c] = True
    fill = ndimage.binary_opening(rows & cols, np.ones((3, 3)))   # drop 1-2 px stroke-only spans
    labels, n = ndimage.label(fill)
    if n == 0:
        return fill
    return labels == (int(np.argmax(ndimage.sum(fill, labels, range(1, n + 1)))) + 1)


def model_silhouette(triangles, right, up, px_per_mm, pad=40):
    (ri, rs), (ui, us) = AXES[right], AXES[up]
    pts = np.array(triangles, dtype=float)                    # (n, 3, 3)
    u = pts[:, :, ri] * rs * px_per_mm
    v = -pts[:, :, ui] * us * px_per_mm                       # image rows grow downward
    u -= u.min() - pad; v -= v.min() - pad
    size = (int(u.max()) + pad, int(v.max()) + pad)
    if size[0] * size[1] > MAX_RASTER_PX:
        raise ValueError("Model is far larger than the drawn view at the drawing's scale.")
    img = Image.new("1", size, 0)
    d = ImageDraw.Draw(img)
    for a, b in zip(u, v):
        d.polygon(list(zip(a, b)), fill=1)
    return np.array(img, dtype=bool)


def align(drawn, model):
    """Translate model onto drawn canvas at the offset that maximises overlap (FFT correlation)."""
    corr = signal.fftconvolve(drawn.astype(float), model[::-1, ::-1].astype(float), mode="full")
    dy, dx = np.unravel_index(np.argmax(corr), corr.shape)
    dy -= model.shape[0] - 1; dx -= model.shape[1] - 1
    out = np.zeros_like(drawn)
    ys, xs = np.nonzero(model)
    ys, xs = ys + dy, xs + dx
    keep = (ys >= 0) & (ys < out.shape[0]) & (xs >= 0) & (xs < out.shape[1])
    out[ys[keep], xs[keep]] = True
    return out, int(keep.size - keep.sum())


def boundary(mask):
    return mask & ~ndimage.binary_erosion(mask)


def compare(drawn, model, px_per_mm):
    iou = (drawn & model).sum() / max((drawn | model).sum(), 1)
    bd, bm = boundary(drawn), boundary(model)
    to_model = ndimage.distance_transform_edt(~bm)[bd] / px_per_mm
    to_drawn = ndimage.distance_transform_edt(~bd)[bm] / px_per_mm
    both = np.concatenate([to_model, to_drawn])
    return {"iou": round(float(iou), 4), "max_dev_mm": round(float(both.max()), 2),
            "p95_dev_mm": round(float(np.percentile(both, 95)), 2),
            "mean_dev_mm": round(float(both.mean()), 2)}


def overlay(drawn, model):
    rgb = np.full(drawn.shape + (3,), 255, np.uint8)
    rgb[drawn & model] = (200, 200, 200)
    rgb[drawn & ~model] = (230, 60, 60)
    rgb[model & ~drawn] = (60, 90, 230)
    rgb[boundary(drawn)] = (0, 0, 0)
    return Image.fromarray(rgb)


def overlay_sheet(tiles, results):
    """One image: an overlay tile per view with its scores. tiles = [(name, PIL image)]."""
    w = sum(max(t.width, 230) for _, t in tiles) + 20 * (len(tiles) + 1); h = max(t.height for _, t in tiles) + 70
    sheet = Image.new("RGB", (max(w, 520), h), "white"); d = ImageDraw.Draw(sheet); x = 20
    for name, t in tiles:
        r = results[name]
        sheet.paste(t, (x, 50))
        d.text((x, 8), f"{name}: IoU {r['iou']:.3f}", fill="black")
        d.text((x, 24), f"max {r['max_dev_mm']} / p95 {r['p95_dev_mm']} mm", fill="black")
        x += max(t.width, 230) + 20
    d.text((20, h - 16), "red = drawn only, blue = model only, grey = both, black = drawn outline", fill="black")
    return sheet


def _size_mm(mask, px_per_mm):
    ys, xs = np.nonzero(mask)
    return [round(float(np.ptp(xs) + 1) / px_per_mm, 1), round(float(np.ptp(ys) + 1) / px_per_mm, 1)]


def score_views(image, request: MeasureRequest, stl_path):
    """Score an STL against every boxed view. Returns (scores, overlay PNG bytes or None)."""
    px_per_mm = 1 / mm_per_px(request.known_p1, request.known_p2, request.known_mm)
    triangles = read_triangles(Path(stl_path))
    views, tiles = {}, []
    for item in request.views:
        name = VIEW_LABELS[item.view]
        right, up = ("+" + a if a[0] not in "+-" else a for a in VIEW_AXES[item.view])
        try:
            drawn = drawn_silhouette(image, item.box, strip_crossing=True)
            # Outer outline only: the drawn fill closes through-holes, so close them in the model too.
            model = ndimage.binary_fill_holes(model_silhouette(triangles, right, up, px_per_mm))
        except ValueError as error:
            views[name] = {"error": str(error)}
            continue
        # Room around the drawn view so a model larger than the box is compared whole, not clipped.
        grow = [max(m - d, 0) // 2 + 20 for m, d in zip(model.shape, drawn.shape)]
        drawn = np.pad(drawn, ((grow[0],) * 2, (grow[1],) * 2))
        placed, clipped = align(drawn, model)
        area = max(int(drawn.sum()), 1)
        views[name] = {**compare(drawn, placed, px_per_mm),
                       "drawn_size_mm": _size_mm(drawn, px_per_mm), "model_size_mm": _size_mm(model, px_per_mm),
                       "size_axes": [right, up],
                       "drawn_only_percent": round(100 * int((drawn & ~placed).sum()) / area, 1),
                       "model_only_percent": round(100 * int((placed & ~drawn).sum()) / area, 1),
                       "model_px_outside_canvas": clipped}
        tiles.append((name, overlay(drawn, placed)))
    scores = {"px_per_mm": round(px_per_mm, 4), "note": NOTE, "views": views}
    if not tiles:
        return scores, None
    buffer = io.BytesIO()
    overlay_sheet(tiles, views).save(buffer, format="PNG")
    return scores, buffer.getvalue()


def score_session(session_folder, drawing_path, stl_path):
    """Score using the view boxes saved by the measuring step. (None, None) when the session has
    none; scoring problems are reported in the result, never raised (it must not block CAD export)."""
    saved = Path(session_folder) / "sketch_measurement.json"
    if not saved.is_file() or saved.stat().st_size > 1_000_000:
        return None, None
    try:
        request = MeasureRequest.model_validate_json(json.dumps(json.loads(saved.read_text(encoding="utf-8"))["request"]))
        with Image.open(drawing_path) as image:
            if image.width * image.height > MAX_RASTER_PX:
                raise ValueError("Drawing too large to score.")
            return score_views(image.convert("L"), request, stl_path)
    except (ValueError, KeyError, OSError) as error:
        return {"note": NOTE, "views": {}, "error": str(error)[:300]}, None


def write_session_score(session_folder, drawing_path, export_folder):
    """Save the score and overlay next to a finished export. Returns the scores or None."""
    scores, png = score_session(session_folder, drawing_path, Path(export_folder) / "blank.stl")
    if scores is None:
        return None
    (Path(export_folder) / FILES[0]).write_text(json.dumps(scores, indent=2), encoding="utf-8")
    if png:
        (Path(export_folder) / FILES[1]).write_bytes(png)
    return scores
