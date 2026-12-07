"""Benchmark: rougher drawings of challenges 03-09, generated from their exact reference CAD.

Levels (all show front, top and right-side views projected from the reference solid):
  partial - clean views, overall dimensions and a short note with 3-4 key dimensions
  overall - clean views, overall dimensions only
  sketch  - hand-drawn-style wobbly lines, ONE dimension only (the "give one real size" case)

Writes examples/drawings/rough/challenge_XX_<level>.png and a manifest with the true
scale, view boxes and the pixel endpoints of every printed dimension, so measuring tools
can be scored against the reference. Run the create_challenge_XX.py scripts first; they
create the reference STEP files in outputs/reference/ (ignored by Git).
"""
import json
import math
import random
import sys
from pathlib import Path

import cadquery as cq
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.hlr_views import VIEWS, project, view_extents  # noqa: E402

KEY_NOTES = {
    "03": ["HOLE CENTRES 100 APART", "Ø20 AND Ø8 THRU", "10 THICK"],
    "04": ["BASE 12 THICK", "BOSS Ø50 TO HEIGHT 45", "BORE Ø30 THRU", "4X Ø9 HOLES ON 90 × 45"],
    "05": ["BASE AND UPRIGHT 10 THICK", "BORE Ø32 AT HEIGHT 45", "RIBS 8 THICK"],
    "06": ["FLANGE 12 THICK", "BODY Ø80, NECK Ø60", "BORE Ø50"],
    "07": ["WALLS 6, TOP 8", "BORES Ø35 AND Ø28 AT HEIGHT 45", "FLANGE 10 THICK"],
    "08": ["BODY THICKNESS 5.64", "EDGE ROUNDS R2.58 FRONT / R0.8 BACK", "CAMERA PLATEAU 2 HIGH"],
    "09": ["CLOSURE Ø31", "HEAD 22 THICK", "BODY HEIGHT TO CLOSURE 170.5"],
}
LEVELS = ("partial", "overall", "sketch")
W, H = 2400, 1650
INK, GRAY, LIGHT, PENCIL = "#172231", "#647184", "#c9d0d9", "#3a3f47"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def layout(shape):
    """Common scale and paper origins: FRONT top-left, RIGHT SIDE to its right, TOP below FRONT."""
    fx0, fx1, fz0, fz1 = view_extents(shape, "front")
    sy0, sy1, _, _ = view_extents(shape, "side")
    X, Y, Z = fx1 - fx0, sy1 - sy0, fz1 - fz0
    s = min(1500 / (X + Y), 1080 / (Z + Y))
    left, top, gap = 230, 260, 210
    front = {"u0": fx0, "v0": fz0, "px": left, "py": top + Z * s}           # pixel of (u0, v0) = bottom-left
    side = {"u0": sy0, "v0": fz0, "px": left + X * s + gap, "py": top + Z * s}
    topv = {"u0": fx0, "v0": sy0, "px": left, "py": top + Z * s + gap * 0.8 + Y * s}
    return s, {"front": front, "side": side, "top": topv}, (X, Y, Z)


def to_px(view, s):
    return lambda u, v: (view["px"] + (u - view["u0"]) * s, view["py"] - (v - view["v0"]) * s)


def wobble(points, rng, amp):
    """Low-frequency hand wobble plus slight overshoot at the ends."""
    if len(points) < 2:
        return points
    out = []
    phase, freq = rng.uniform(0, 6.28), rng.uniform(0.004, 0.012)
    total = 0.0
    prev = points[0]
    for p in points:
        total += math.dist(prev, p)
        prev = p
        out.append((p[0] + amp * math.sin(phase + total * freq * 6.28), p[1] + amp * math.cos(phase * 1.3 + total * freq * 5.1)))
    (x0, y0), (x1, y1) = out[0], out[1]
    d = math.dist(out[0], out[1]) or 1
    out.insert(0, (x0 - (x1 - x0) / d * rng.uniform(1, 5), y0 - (y1 - y0) / d * rng.uniform(1, 5)))
    return out


def arrow(d, a, b):
    d.line([a, b], fill=INK, width=2)
    for tip, other in ((b, a), (a, b)):
        ang = math.atan2(tip[1] - other[1], tip[0] - other[0])
        d.polygon([tip, (tip[0] - 11 * math.cos(ang - .32), tip[1] - 11 * math.sin(ang - .32)),
                   (tip[0] - 11 * math.cos(ang + .32), tip[1] - 11 * math.sin(ang + .32))], fill=INK)


def dimension(d, p1, p2, offset, label, horizontal, color=INK):
    """Extension lines from p1/p2 (pixel points on the part), dimension line `offset` px away."""
    if horizontal:
        y = p1[1] + offset
        for p in (p1, p2):
            d.line([(p[0], p[1] + (4 if offset > 0 else -4)), (p[0], y + (9 if offset > 0 else -9))], fill=GRAY, width=1)
        arrow(d, (p1[0], y), (p2[0], y))
        d.text(((p1[0] + p2[0]) / 2, y - 5), label, font=font(22), fill=color, anchor="mb")
    else:
        x = p1[0] + offset
        for p in (p1, p2):
            d.line([(p[0] + (4 if offset > 0 else -4), p[1]), (x + (9 if offset > 0 else -9), p[1])], fill=GRAY, width=1)
        arrow(d, (x, p1[1]), (x, p2[1]))
        d.text((x + (8 if offset > 0 else -8), (p1[1] + p2[1]) / 2), label, font=font(22), fill=color, anchor="lm" if offset > 0 else "rm")


def make(cid, level, shape, lines_by_view):
    s, views, (X, Y, Z) = layout(shape)
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    rng = random.Random(f"{cid}-{level}")
    sketch = level == "sketch"
    if not sketch:
        d.text((90, 40), f"SKETCH-TO-CAD  /  ROUGH BENCHMARK  {cid}-{level.upper()}", font=font(36, True), fill=INK)
        d.text((90, 92), {"partial": "Three views, overall size and a few key dimensions only. Other sizes are not given.",
                          "overall": "Three views and overall size only. No other dimensions are given."}[level],
               font=font(26), fill=GRAY)
        d.line([(80, 140), (2320, 140)], fill=INK, width=2)
    boxes = {}
    for name, view in views.items():
        f = to_px(view, s)
        u0, u1, v0, v1 = view_extents(shape, name)
        a, b = f(u0, v1), f(u1, v0)
        boxes[name] = [round(a[0]), round(a[1]), round(b[0]), round(b[1])]
        label = {"front": "FRONT", "side": "RIGHT SIDE", "top": "TOP"}[name]
        d.text((a[0], a[1] - 70), label, font=font(24, True) if not sketch else font(26), fill=INK if not sketch else PENCIL)
        for smooth, pl in lines_by_view[name]:
            pts = [f(*p) for p in pl]
            if sketch:
                if smooth:
                    continue
                d.line(wobble(pts, rng, 1.6), fill=PENCIL, width=3)
                if rng.random() < 0.35:
                    d.line(wobble(pts, rng, 2.2), fill="#8a9099", width=1)
            else:
                d.line(pts, fill=LIGHT if smooth else INK, width=1 if smooth else 2)
    dims = []
    fr, sd, tp = (to_px(views[n], s) for n in ("front", "side", "top"))
    fu0, fu1, fv0, fv1 = view_extents(shape, "front")
    su0, su1, _, _ = view_extents(shape, "side")
    if sketch:
        if X >= Z:   # one dimension: the larger extent of the front view
            p1, p2, value, horizontal, off = fr(fu0, fv0), fr(fu1, fv0), X, True, 60
        else:
            p1, p2, value, horizontal, off = fr(fu0, fv1), fr(fu0, fv0), Z, False, -70
        dimension(d, p1, p2, off, f"{value:.0f}", horizontal, PENCIL)
        dims.append({"value_mm": round(value, 3), "axis": "X" if horizontal else "Z", "view": "front", "p1": p1, "p2": p2})
        d.text((90, 1560), "rough sketch — one size given, everything else to be read from the drawing", font=font(24), fill="#8a9099")
    else:
        for p1, p2, value, horizontal, off, axis, view in (
                (fr(fu0, fv0), fr(fu1, fv0), X, True, 60, "X", "front"),
                (fr(fu0, fv1), fr(fu0, fv0), Z, False, -70, "Z", "front"),
                (sd(su0, fv0), sd(su1, fv0), Y, True, 60, "Y", "side")):
            dimension(d, p1, p2, off, f"{value:g}" if abs(value - round(value, 2)) < 1e-6 else f"{value:.2f}", horizontal)
            dims.append({"value_mm": round(value, 3), "axis": axis, "view": view, "p1": p1, "p2": p2})
        if level == "partial":
            nx, ny = 1500, H - 330      # bottom-right corner: clear of every view
            d.text((nx, ny), "KEY DIMENSIONS (mm)", font=font(24, True), fill=INK)
            for i, note in enumerate(KEY_NOTES[cid]):
                d.text((nx, ny + 44 + i * 38), "• " + note, font=font(22), fill=INK)
        d.text((90, 1580), "Units: mm. Views are orthographic. Origin and unlisted sizes are not specified.", font=font(22), fill=GRAY)
    out = ROOT / "examples/drawings/rough" / f"challenge_{cid}_{level}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return {"file": str(out.relative_to(ROOT)).replace("\\", "/"), "level": level, "px_per_mm": s, "view_boxes": boxes,
            "view_origins": {n: {k: v for k, v in views[n].items()} for n in views}, "dimensions": dims,
            "reference_step": f"outputs/reference/challenge_{cid}/blank.step",
            "key_notes": KEY_NOTES[cid] if level == "partial" else []}


def main(ids):
    manifest = {}
    for cid in ids:
        step = ROOT / f"outputs/reference/challenge_{cid}/blank.step"
        if not step.is_file():
            raise SystemExit(f"Missing {step}; run scripts/create_challenge_{cid}.py first.")
        shape = cq.importers.importStep(str(step)).val()
        lines = {name: project(shape, *VIEWS[name]) for name in VIEWS}
        for level in LEVELS:
            manifest[f"{cid}-{level}"] = make(cid, level, shape, lines)
            print("wrote", manifest[f"{cid}-{level}"]["file"])
    path = ROOT / "examples/benchmarks/rough_manifest.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    old.update(manifest)
    path.write_text(json.dumps(old, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:] or ["03", "04", "05", "06", "07", "08", "09"])
