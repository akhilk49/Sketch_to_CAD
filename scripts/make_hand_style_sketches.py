"""Benchmark: 10 SYNTHETIC hand-style sketches of parts that have exact reference CAD.

These are computer-generated, not drawn by a person. They imitate what makes real sketches hard,
well beyond the wobble of the "rough" set: proportions that drift across a view, views at slightly
different scales that do not line up, strokes that overshoot, miss or are drawn twice, handwriting,
one or two sizes only, construction lines / notes / a crossed-out line (style B), a single
perspective sketch (style C), and a "phone photo" finish (uneven light, paper grain, a page that
is slightly rotated and seen at an angle, JPEG).

Styles: A = quick freehand views, B = messy working page, C = one 3D sketch (no flat views).

Writes examples/drawings/hand/synthetic_XX.jpg and examples/benchmarks/hand_manifest.json (true
click positions for the written size and a box per flat view, already in photo pixels). Run the
create_challenge_XX.py scripts first for the reference STEP files in outputs/reference/.
"""
import json
import math
import random
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from make_rough_drawings import H, W, layout, to_px  # noqa: E402
from sketch_to_cad.hlr_views import VIEWS, project, view_extents  # noqa: E402

SKETCHES = [  # id, challenge, style, flat views drawn
    ("01", "05", "A", ("front", "side", "top")), ("02", "04", "A", ("front", "top")),
    ("03", "06", "A", ("front", "side", "top")), ("04", "09", "A", ("front", "side")),
    ("05", "10", "A", ("front", "side", "top")), ("06", "07", "B", ("front", "side", "top")),
    ("07", "05", "B", ("front", "side", "top")), ("08", "06", "C", ()),
    ("09", "09", "C", ()), ("10", "10", "C", ())]
NAMES = {"04": "bearing block", "05": "L bracket", "06": "pump housing", "07": "gearbox housing",
         "09": "spray bottle", "10": "earbud"}
NOTES = {"05": ["bore thru", "2 ribs"], "07": ["2 bores, thru", "flange holes x4"]}
HAND = [f for f in ("C:/Windows/Fonts/Inkfree.ttf", "C:/Windows/Fonts/segoepr.ttf", "C:/Windows/Fonts/comic.ttf") if Path(f).is_file()]
PAPER = 243


def hand_font(size):
    return ImageFont.truetype(HAND[0], size) if HAND else ImageFont.load_default(size)


class Drift:
    """Smooth displacement over the page: the way a hand gets proportions slightly wrong."""
    def __init__(self, rng, amp):
        self.waves = [(rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(250, 700), rng.uniform(0, 3.14),
                       amp * rng.uniform(0.4, 1.0)) for _ in range(3)]

    def __call__(self, x, y):
        dx = dy = 0.0
        for p1, p2, wavelength, angle, amp in self.waves:
            t = (x * math.cos(angle) + y * math.sin(angle)) / wavelength * 6.28
            dx += amp * math.sin(t + p1)
            dy += amp * math.cos(t * 0.9 + p2)
        return x + dx, y + dy


def stroke(points, rng, amp=2.0, end=3.0):
    """One pen stroke: tremor, a slight bow, endpoints that land a little off, over/undershoot."""
    n = len(points)
    if n < 2:
        return points
    length = sum(math.dist(points[i], points[i + 1]) for i in range(n - 1)) or 1
    e0, e1 = [(rng.gauss(0, end), rng.gauss(0, end)) for _ in range(2)]
    p1, p2, freq = rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0.006, 0.02)
    bow = rng.gauss(0, min(length * 0.006, 4))
    out, run = [], 0.0
    for i, p in enumerate(points):
        if i:
            run += math.dist(points[i - 1], p)
        t = run / length
        out.append((p[0] + e0[0] * (1 - t) + e1[0] * t + amp * math.sin(p1 + run * freq * 6.28) + bow * math.sin(t * 3.14),
                    p[1] + e0[1] * (1 - t) + e1[1] * t + amp * math.cos(p2 + run * freq * 5.3) + bow * math.sin(t * 3.14)))
    for at, nxt in ((0, 1), (-1, -2)):                       # overshoot (often) or stop short (sometimes)
        (x0, y0), (x1, y1) = out[at], out[nxt]
        d = math.dist(out[at], out[nxt]) or 1
        k = rng.uniform(-2.5, 11)
        tip = (x0 - (x1 - x0) / d * k, y0 - (y1 - y0) / d * k)
        out.insert(0, tip) if at == 0 else out.append(tip)
    return out


def pen(d, points, rng, dark=None, width=None):
    d.line(points, fill=(dark if dark is not None else rng.randint(45, 95),) * 3, width=width or rng.choice((2, 3, 3, 4)), joint="curve")


def draw_edges(d, polylines, place, rng, drift):
    for pl in polylines:
        pts = [drift(*place(*p)) for p in pl]
        pen(d, stroke(pts, rng), rng)
        if rng.random() < 0.3:                                # gone over twice
            pen(d, stroke(pts, rng, amp=2.6, end=4), rng, dark=rng.randint(90, 130), width=2)


def hand_dimension(d, p1, p2, offset, label, rng):
    """A casual dimension: short witness ticks, a wobbly line with small arrowheads, handwriting."""
    horizontal = abs(p1[0] - p2[0]) > abs(p1[1] - p2[1])
    a, b = ((p1[0], p1[1] + offset), (p2[0], p2[1] + offset)) if horizontal else ((p1[0] + offset, p1[1]), (p2[0] + offset, p2[1]))
    for p, q in ((p1, a), (p2, b)):
        gap = 0.25
        start = (p[0] + (q[0] - p[0]) * gap, p[1] + (q[1] - p[1]) * gap)
        over = (q[0] + (q[0] - p[0]) * 0.2, q[1] + (q[1] - p[1]) * 0.2)
        pen(d, stroke([start, over], rng, amp=0.8, end=1.5), rng, dark=110, width=2)
    pen(d, stroke([a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b], rng, amp=1.2, end=1.5), rng, dark=95, width=2)
    for tip, other in ((a, b), (b, a)):
        ang = math.atan2(other[1] - tip[1], other[0] - tip[0])
        for side in (0.45, -0.45):
            pen(d, [tip, (tip[0] + 16 * math.cos(ang + side), tip[1] + 16 * math.sin(ang + side))], rng, dark=95, width=2)
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    where = (mid[0], mid[1] + (34 if offset > 0 else -34)) if horizontal else (mid[0] + (60 if offset > 0 else -60), mid[1])
    d.text(where, label, font=hand_font(40), fill=(60, 60, 60), anchor="mm")


def messy_extras(d, rng, boxes, cid):
    """Style B: construction lines, a crossed-out wrong line, notes with arrows, some shading."""
    for x0, y0, x1, y1 in boxes.values():
        cx, cy = (x0 + x1) / 2 + rng.gauss(0, 4), (y0 + y1) / 2 + rng.gauss(0, 4)
        pen(d, stroke([(cx, y0 - 45), (cx, y1 + 45)], rng, amp=1.0), rng, dark=150, width=1)       # centre lines
        pen(d, stroke([(x0 - 45, cy), (x1 + 45, cy)], rng, amp=1.0), rng, dark=150, width=1)
        pen(d, stroke([(x0 - 30, y1 + rng.gauss(0, 3)), (x1 + 60, y1 + rng.gauss(0, 3))], rng, amp=1.0), rng, dark=160, width=1)  # ground line
    x0, y0, x1, y1 = boxes["front"]
    wrong = [(x1 + 28, y0 + 20), (x1 + 34, y1 - 30)]                                                  # a first try, crossed out
    pen(d, stroke(wrong, rng), rng, dark=80, width=3)
    for k in range(5):
        y = wrong[0][1] + (wrong[1][1] - wrong[0][1]) * (k + 0.5) / 5
        pen(d, stroke([(wrong[0][0] - 14, y - 12), (wrong[0][0] + 20, y + 12)], rng, amp=0.8), rng, dark=90, width=2)
    sx0, sy0, sx1, sy1 = boxes.get("side", boxes["front"])
    for k in range(9):                                                                                # shading strokes
        x = sx0 + (sx1 - sx0) * (0.12 + 0.05 * k)
        pen(d, stroke([(x, sy1 - 14), (x + 40, sy1 - 70)], rng, amp=0.8, end=2), rng, dark=140, width=1)
    for i, note in enumerate(NOTES.get(cid, [])):
        tx, ty = x1 + 120, y0 - 60 + i * 150
        d.text((tx, ty), note, font=hand_font(36), fill=(70, 70, 70), anchor="lm")
        target = ((x0 + x1) / 2 + rng.uniform(-40, 40), y0 + (y1 - y0) * (0.35 + 0.3 * i))
        pen(d, stroke([(tx - 8, ty + 6), ((tx + target[0]) / 2, ty + 40), target], rng, amp=1.5), rng, dark=100, width=2)


def perspective_lines(shape, rng):
    """Hidden-line view from a raised three-quarter direction with true perspective.
    Returns polylines in mm on the picture plane and a function projecting 3D points the same way."""
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    b = shape.BoundingBox()
    centre = np.array([(b.xmin + b.xmax) / 2, (b.ymin + b.ymax) / 2, (b.zmin + b.zmax) / 2])
    n = np.array([rng.uniform(0.75, 1.1), -1.0, rng.uniform(0.55, 0.8)]); n /= np.linalg.norm(n)
    right = np.cross([0, 0, 1.0], n); right /= np.linalg.norm(right)
    up = np.cross(n, right)
    focus = 3.2 * b.DiagonalLength
    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(*centre), gp_Dir(*n), gp_Dir(*right)), focus))
    algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    lines = []
    for comp in (h.VCompound(), h.OutLineVCompound()):
        if comp is None or comp.IsNull():
            continue
        for edge in cq.Shape.cast(comp).Edges():
            k = max(2, min(80, int(edge.Length() / 0.6) + 2))
            lines.append([(p.x, p.y) for p in (edge.positionAt(t) for t in np.linspace(0, 1, k))])

    def point(x, y, z):
        v = np.array([x, y, z]) - centre
        scale = focus / (focus - v @ n)
        return float(v @ right * scale), float(v @ up * scale)
    return lines, point


def photograph(image, rng):
    """Paper grain, uneven light, slight blur, then the page seen slightly rotated and at an angle.
    Returns the photo and a function mapping drawing pixels to photo pixels."""
    w, h = image.size
    arr = np.asarray(image.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32)
    npr = np.random.default_rng(rng.randint(0, 10**9))
    yy, xx = np.mgrid[0:h, 0:w]
    angle = rng.uniform(0, 6.28)
    light = 1.0 - rng.uniform(0.05, 0.11) * ((xx * math.cos(angle) + yy * math.sin(angle)) / max(w, h) + 0.5)
    grain = npr.normal(0, 2.2, (h // 2 + 1, w // 2 + 1)).repeat(2, 0).repeat(2, 1)[:h, :w]
    arr = np.clip(arr * light[..., None] + grain[..., None], 0, 255).astype(np.uint8)
    src = np.array([(0, 0), (w, 0), (w, h), (0, h)], dtype=float)
    theta = math.radians(rng.uniform(-2.2, 2.2))
    rot = np.array([[math.cos(theta), -math.sin(theta)], [math.sin(theta), math.cos(theta)]])
    dst = (src - (w / 2, h / 2)) @ rot.T * 0.955 + (w / 2, h / 2) + np.array([[rng.uniform(-22, 22), rng.uniform(-22, 22)] for _ in range(4)])

    def homography(a, b):
        rows, rhs = [], []
        for (x, y), (u, v) in zip(a, b):
            rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
            rhs += [u, v]
        return np.append(np.linalg.solve(np.array(rows), np.array(rhs)), 1).reshape(3, 3)
    forward = homography(src, dst)
    photo = Image.fromarray(arr).transform((w, h), Image.PERSPECTIVE, tuple(homography(dst, src).flatten()[:8]),
                                           Image.BICUBIC, fillcolor=(int(PAPER * 0.9),) * 3)

    def to_photo(p):
        x, y, k = forward @ (p[0], p[1], 1)
        return [round(x / k, 1), round(y / k, 1)]
    return photo, to_photo


def make(sid, cid, style, view_names, shape):
    rng = random.Random(f"hand-{sid}")
    image = Image.new("RGB", (W, H), (PAPER,) * 3)
    d = ImageDraw.Draw(image)
    drift = Drift(rng, amp=7.0)
    b = shape.BoundingBox()
    entry = {"origin": "SYNTHETIC hand-style sketch, computer-generated from the reference CAD; not drawn by a person",
             "style": style, "part": NAMES[cid], "reference_step": f"outputs/reference/challenge_{cid}/blank.step"}
    boxes, clicks = {}, []
    if style == "C":
        lines, point = perspective_lines(shape, rng)
        us, vs = [p[0] for pl in lines for p in pl], [p[1] for pl in lines for p in pl]
        s = min(1500 / (max(us) - min(us)), 1050 / (max(vs) - min(vs)))
        place = lambda u, v: (W / 2 + (u - (min(us) + max(us)) / 2) * s, H / 2 + 30 - (v - (min(vs) + max(vs)) / 2) * s)
        draw_edges(d, lines, place, rng, drift)
        # One size, written along the near bottom edge (overall X) and one upright (overall Z).
        a, e = (drift(*place(*point(x, b.ymin, b.zmin))) for x in (b.xmin, b.xmax))
        hand_dimension(d, a, e, 70, f"{b.xlen:.0f}", rng)
        clicks.append({"value_mm": round(b.xlen, 3), "axis": "X", "view": "perspective", "p1": a, "p2": e,
                       "note": "foreshortened: not a true scale"})
        d.text((a[0] - 150, min(a[1], e[1]) - (b.zlen * s) / 2), f"{b.zlen:.0f} tall", font=hand_font(40), fill=(60, 60, 60), anchor="mm")
    else:
        s, views, _ = layout(shape)
        for name in view_names:
            view = dict(views[name])
            if name == "top" and "side" not in view_names:
                pass
            view["px"] += rng.uniform(-35, 35); view["py"] += rng.uniform(-30, 30)       # views do not line up
            sx, sy = s * rng.uniform(0.95, 1.05), s * rng.uniform(0.95, 1.05)            # nor share one scale
            turn = math.radians(rng.uniform(-1.6, 1.6))
            u0, u1, v0, v1 = view_extents(shape, name)

            def place(u, v, view=view, sx=sx, sy=sy, turn=turn):
                x, y = (u - view["u0"]) * sx, -(v - view["v0"]) * sy
                return view["px"] + x * math.cos(turn) - y * math.sin(turn), view["py"] + x * math.sin(turn) + y * math.cos(turn)
            draw_edges(d, [pl for smooth, pl in project(shape, *VIEWS[name]) if not smooth], place, rng, drift)
            corners = [drift(*place(u, v)) for u in (u0, u1) for v in (v0, v1)]
            boxes[name] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
            if rng.random() < 0.7:
                d.text((boxes[name][0], boxes[name][1] - 75), {"front": "front", "side": "side", "top": "top"}[name],
                       font=hand_font(38), fill=(75, 75, 75))
            if name == "front":      # the one size the sketcher cares about: the larger front extent
                if (u1 - u0) >= (v1 - v0):
                    a, e, value, axis, off = drift(*place(u0, v0)), drift(*place(u1, v0)), u1 - u0, "X", 75
                else:
                    a, e, value, axis, off = drift(*place(u0, v1)), drift(*place(u0, v0)), v1 - v0, "Z", -85
                hand_dimension(d, a, e, off, f"{value:.0f}" + rng.choice(("", " mm")), rng)
                clicks.append({"value_mm": round(value, 3), "axis": axis, "view": "front", "p1": a, "p2": e})
        if style == "B":
            messy_extras(d, rng, boxes, cid)
        d.text((110, 70), NAMES[cid], font=hand_font(46), fill=(70, 70, 70))
    photo, to_photo = photograph(image, rng)
    out = ROOT / "examples/drawings/hand" / f"synthetic_{sid}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    photo.save(out, quality=86)
    entry["file"] = str(out.relative_to(ROOT)).replace("\\", "/")
    entry["dimensions"] = [{**c, "p1": to_photo(c["p1"]), "p2": to_photo(c["p2"])} for c in clicks]
    pad = 26       # what a user would drag: a loose box around each view, dimension lines crossing its edge
    for name, (x0, y0, x1, y1) in boxes.items():
        pts = [to_photo(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        boxes[name] = [round(max(min(p[0] for p in pts) - pad, 0)), round(max(min(p[1] for p in pts) - pad, 0)),
                       round(min(max(p[0] for p in pts) + pad, W)), round(min(max(p[1] for p in pts) + pad, H))]
    if boxes:
        entry["view_boxes"] = boxes
    return entry


def main():
    manifest_path = ROOT / "examples/benchmarks/hand_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    shapes = {}
    for sid, cid, style, view_names in SKETCHES:
        step = ROOT / f"outputs/reference/challenge_{cid}/blank.step"
        if not step.is_file():
            raise SystemExit(f"Missing {step}; run scripts/create_challenge_{cid}.py first.")
        if cid not in shapes:
            shapes[cid] = cq.importers.importStep(str(step)).val()
        manifest[f"synthetic-{sid}"] = make(sid, cid, style, view_names, shapes[cid])
        print("wrote", manifest[f"synthetic-{sid}"]["file"], style, NAMES[cid])
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
