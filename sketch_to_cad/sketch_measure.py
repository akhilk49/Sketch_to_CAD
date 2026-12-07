"""Measure a drawn view from its ink, given one known dimension (deterministic; no AI).

The user supplies: the two pixel ends of ONE real dimension and its value in mm (sets the
scale), and a box around each view, drawn so that only the view lies wholly inside it. Ink
that crosses the box edge (extension and dimension lines, nearby text) is ignored. It reads the outer silhouette row by row to the
CENTRE of each pencil stroke, and samples it at evenly spaced heights. Results are "scaled
from sketch" values: as accurate as the drawing and the clicks, never a measured fact about
the real part.
"""
import math
from collections import deque
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator


def ink_mask(image, threshold=170):
    """True where a pixel is darker than `threshold` (0-255)."""
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    return gray < threshold


def mm_per_px(p1, p2, value_mm):
    length = math.dist(p1, p2)
    if length < 5 or value_mm <= 0:
        raise ValueError("Pick two points at least 5 px apart and a positive size.")
    return value_mm / length


def _components(mask):
    """8-connected ink groups as (pixel count, ymin, ymax, xmin, xmax, label) plus a label image."""
    labels = np.zeros(mask.shape, dtype=np.int32)
    groups, h, w = [], mask.shape[0], mask.shape[1]
    for y0, x0 in zip(*np.nonzero(mask)):
        if labels[y0, x0]:
            continue
        lab = len(groups) + 1
        labels[y0, x0] = lab
        queue, n, ys, xs = deque([(y0, x0)]), 0, [y0, y0], [x0, x0]
        while queue:
            y, x = queue.popleft()
            n += 1
            ys[0], ys[1], xs[0], xs[1] = min(ys[0], y), max(ys[1], y), min(xs[0], x), max(xs[1], x)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not labels[yy, xx]:
                        labels[yy, xx] = lab
                        queue.append((yy, xx))
        groups.append((n, ys[0], ys[1], xs[0], xs[1], lab))
    return groups, labels


def drop_hairlines(mask):
    """Morphological opening with a 2×2 square: removes 1-px-wide strokes (extension and leader
    lines are usually drawn thinner than the part outline) and keeps strokes 2 px or wider."""
    m = mask
    eroded = m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]
    out = np.zeros_like(m)
    out[:-1, :-1] |= eroded
    out[1:, :-1] |= eroded
    out[:-1, 1:] |= eroded
    out[1:, 1:] |= eroded
    return out


def part_mask(mask):
    """The part: every ink group lying wholly inside the box (outline, holes, inner edges)."""
    groups, labels = _components(mask)
    if not groups:
        raise ValueError("No ink inside the view box.")
    h, w = mask.shape
    inside = lambda g: g[1] > 0 and g[3] > 0 and g[2] < h - 1 and g[4] < w - 1
    # Ink wholly inside the box is the view, kept exactly as drawn. Ink crossing the box edge
    # (extension/dimension lines, nearby text) is not, unless a sketched outline merely touches
    # a hairline: strip 1-px strokes from such a group and keep what then lies inside the box.
    part = np.isin(labels, [g[5] for g in groups if inside(g)])
    thick = drop_hairlines(mask)
    for g in groups:
        if inside(g):
            continue
        sub_groups, sub_labels = _components((labels == g[5]) & thick)
        part |= np.isin(sub_labels, [s[5] for s in sub_groups if inside(s)])
    return part if part.any() else mask


def silhouette(mask, box):
    """Per pixel row of the part inside box (x0, y0, x1, y1): (row, left edge x, right edge x,
    left stroke width), edges at the centre of the outermost stroke on each side."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, mask.shape[1] - 1), min(y1, mask.shape[0] - 1)
    sub = part_mask(mask[y0:y1 + 1, x0:x1 + 1])
    rows = []
    for r in range(sub.shape[0]):
        xs = np.flatnonzero(sub[r])
        if not xs.size:
            continue
        a = xs[0]
        while a + 1 <= xs[-1] and sub[r, a + 1]:
            a += 1
        b = xs[-1]
        while b - 1 >= xs[0] and sub[r, b - 1]:
            b -= 1
        rows.append((y0 + r, x0 + (xs[0] + a) / 2, x0 + (xs[-1] + b) / 2, a - xs[0] + 1))
    return rows


def measure_view(image, box, scale, stations=19, threshold=170):
    """Overall size and silhouette widths of one view, in mm.

    Heights `v_mm` are measured up from the bottom edge line; `left_mm`/`right_mm` from the
    view's left edge. Stations run from 2.5% to 97.5% of the height. Top and bottom edges
    are taken at the centre of the first/last few ink rows (stroke centre).
    """
    rows = silhouette(ink_mask(image, threshold), box)
    stroke = float(np.median([r[3] for r in rows]))       # typical pencil/pen line thickness, px
    top, bottom = rows[0][0] + (stroke - 1) / 2, rows[-1][0] - (stroke - 1) / 2
    left, right = min(r[1] for r in rows), max(r[2] for r in rows)
    by_row = {y: (l, r) for y, l, r, _ in rows}
    height_px = bottom - top
    result = {"width_mm": (right - left) * scale, "height_mm": height_px * scale, "stations": []}
    for k in range(stations):
        frac = 0.025 + 0.95 * k / max(stations - 1, 1)
        y = int(round(bottom - frac * height_px))
        while y not in by_row and y < rows[-1][0]:
            y += 1
        l, r = by_row[y]
        result["stations"].append({"v_mm": (bottom - y) * scale, "left_mm": (l - left) * scale,
                                   "right_mm": (r - left) * scale, "width_mm": (r - l) * scale})
    return result



# --- Measuring request from the app: validated clicks in, "scaled from sketch" table out. ---

VIEW_AXES = {  # paper-right axis, paper-up axis, in the drafting directions the AI prompt uses
    "front": ("X", "Z"), "right_side": ("Y", "Z"), "left_side": ("-Y", "Z"), "top": ("X", "Y")}
VIEW_LABELS = {"front": "FRONT (seen from -Y)", "right_side": "RIGHT SIDE (seen from +X)",
               "left_side": "LEFT SIDE (seen from -X)", "top": "TOP (seen from +Z)"}
Point = tuple[float, float]


class ViewBox(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    view: Literal["front", "right_side", "left_side", "top"]
    box: tuple[float, float, float, float]

    @model_validator(mode="after")
    def ordered(self):
        x0, y0, x1, y1 = self.box
        if not (0 <= x0 and 0 <= y0 and x1 - x0 >= 20 and y1 - y0 >= 20 and x1 <= 20000 and y1 <= 20000):
            raise ValueError("Each view box must be at least 20 px wide and tall, inside the image.")
        return self


class MeasureRequest(BaseModel):
    """What the user clicked, in the drawing's own pixel coordinates."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    known_p1: Point
    known_p2: Point
    known_mm: float = Field(gt=0, le=10000)
    known_label: str = Field(default="", max_length=80, pattern=r"^[A-Za-z0-9 .,()/+\-×Ø°]*$")
    views: list[ViewBox] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def unique_views(self):
        if len({v.view for v in self.views}) != len(self.views):
            raise ValueError("Mark each view only once.")
        return self


def measure_drawing(image, request: MeasureRequest, stations=19):
    """Run measure_view for every boxed view; rounded to 0.1 mm. Raises ValueError for bad input."""
    if image.width * image.height > 25_000_000:
        raise ValueError("Use an image of at most 25 million pixels.")
    scale = mm_per_px(request.known_p1, request.known_p2, request.known_mm)
    views = {}
    for item in request.views:
        x0, y0, x1, y1 = item.box
        if x1 > image.width or y1 > image.height:
            raise ValueError(f"The {item.view.replace('_', ' ')} box lies outside the drawing.")
        try:
            raw = measure_view(image, item.box, scale, stations=stations)
        except (ValueError, IndexError, KeyError):
            raise ValueError(f"No clear outline found inside the {item.view.replace('_', ' ')} box. "
                             "Draw the box around just that view, with dimension lines crossing its edge.") from None
        r = lambda v: round(float(v), 1)
        views[item.view] = {"width_mm": r(raw["width_mm"]), "height_mm": r(raw["height_mm"]),
                            "stations": [{k: r(s[k]) for k in ("v_mm", "left_mm", "right_mm", "width_mm")}
                                         for s in raw["stations"]]}
    return {"mm_per_px": scale, "known_mm": request.known_mm, "known_label": request.known_label,
            "known_length_px": math.dist(request.known_p1, request.known_p2), "views": views}


def measurement_prompt(result):
    """Evidence block appended to the AI prompt. Numbers only; generated locally, never from image text."""
    known = f"{result['known_mm']:g} mm" + (f" ({result['known_label']})" if result["known_label"] else "")
    # Typical error: a few pixels of stroke and click placement (see ROUGH_SKETCHES.md accuracy table).
    error = max(1.0, round(3 * result["mm_per_px"], 1))
    lines = ["", "SCALED-FROM-SKETCH MEASUREMENTS (computed locally from the drawing's ink; not image text).",
             f"The user marked one known dimension, {known}, which is EXACT and fixes the scale "
             f"({result['mm_per_px']:.5f} mm per pixel).",
             f"The other values are scaled from the sketch, each good to about +/-{error:g} mm (more on short or",
             "wobbly lines; outlines read slightly large where strokes are thick). How to use them:",
             "1. They describe ONLY the outer silhouette and overall size of each view. Use them to fix overall",
             "   width/length/height and the outline's proportions where no printed dimension exists. A printed",
             "   dimension on the drawing always wins.",
             "2. Parts are designed with round numbers. Snap each measured value you use to the nearest round",
             f"   design value (whole mm; a multiple of 5 for sizes above about 20 mm) when that lies within",
             f"   about +/-{error:g} mm; prefer the multiple of 5 when both are within it. E.g. with +/-1 mm:",
             "   99.6 -> 100, 70.7 -> 70, 80.4 -> 80, 63.2 -> 63. Never carry tenths of a mm from this table into",
             "   the model.",
             "3. Holes, bores, slots, fillet/corner radii, thicknesses and other inner features are NOT measured",
             "   here. Size and place them as before: from printed dimensions, else proportion read from the",
             "   drawing and rounded to sensible design values. Do not call them 'scaled from sketch'.",
             "4. The stations are not points to pass a curve through. Use them to choose a few section sizes",
             "   (rounded as in 2) and build the shape with exact arcs/lines or a RULED loft; a smooth loft through",
             "   many stations overshoots. Every built extent must stay within the declared overall size (0.05 mm).",
             "List in assumptions which overall sizes came from these measurements and how they were rounded.",
             "Each view was boxed and named by the user, so this naming fixes the view directions (drafting",
             "convention above). v = height above the view's lowest outline; left/right = outline position from",
             "the view's left edge; width = right - left at that height. All mm."]
    for name, view in result["views"].items():
        right, up = VIEW_AXES[name]
        lines.append(f"{VIEW_LABELS[name]}: overall {view['width_mm']} wide (paper right = {right}) x "
                     f"{view['height_mm']} tall (paper up = {up}).")
        lines.append("  v, left, right, width: " + "; ".join(
            f"{s['v_mm']}, {s['left_mm']}, {s['right_mm']}, {s['width_mm']}" for s in view["stations"]))
    return "\n".join(lines) + "\n"


def measurement_evidence(result):
    """Short evidence lines for the review panel (source: sketch_measurement)."""
    known = f"{result['known_mm']:g} mm" + (f" ({result['known_label']})" if result["known_label"] else "")
    items = [f"Scale from one user-marked dimension: {known} = {result['known_length_px']:.0f} px."]
    for name, view in result["views"].items():
        right, up = VIEW_AXES[name]
        items.append(f"{VIEW_LABELS[name]} outline scaled from sketch: {view['width_mm']} mm along {right} × "
                     f"{view['height_mm']} mm along {up} (outer silhouette, {len(view['stations'])} heights sampled).")
    return items
