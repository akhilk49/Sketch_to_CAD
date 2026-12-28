"""Draw the 50 workflow-test diagrams from their exact CAD. See README.md for the part format.

Styles: clean = printed three-view sheet, hidden lines, optional section; hand = freehand flat views
on a photographed page; persp = one freehand 3D sketch. Every plain-number dimension label is checked
against the CAD, so a drawing can not state a size the part does not have.

    .venv/Scripts/python experiments/workflow50/draw.py [part ids...]     (all parts when none given)
"""
import importlib
import json
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(Path(__file__).parent)]
import cadquery as cq  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from make_hand_style_sketches import (Drift, PAPER, draw_edges, hand_dimension, hand_font, pen, perspective_lines,  # noqa: E402
                                      photograph, stroke)
from make_rough_drawings import GRAY, H, INK, LIGHT, W, dimension, font, to_px  # noqa: E402
from sketch_to_cad.hlr_views import VIEWS, project, view_extents  # noqa: E402

OUT = ROOT / "outputs/workflow50/parts"
GROUPS = "abcde"
TITLES = {"front": "FRONT", "side": "RIGHT SIDE", "top": "TOP", "section": "SECTION A-A"}


def load_parts(groups=GROUPS):
    parts = []
    for g in groups:
        if (Path(__file__).parent / f"parts_{g}.py").is_file():
            parts += importlib.import_module(f"parts_{g}").PARTS
    ids = [p["id"] for p in parts]
    assert len(ids) == len(set(ids)), "duplicate part ids"
    return parts


def solid_of(part):
    shape = part["build"]()
    shape = shape.val() if isinstance(shape, cq.Workplane) else shape
    solids = shape.Solids()
    assert len(solids) == 1 and solids[0].isValid(), f"{part['id']}: needs exactly one valid solid, got {len(solids)}"
    from OCP.BRepLib import BRepLib
    BRepLib.EncodeRegularity_s(solids[0].wrapped)  # mark smooth joins, or unions draw them as false edges
    return solids[0]


def hidden_lines(shape, view):
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    toward, right = VIEWS[view]
    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*toward), gp_Dir(*right))))
    algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    out = []
    for comp in (h.HCompound(), h.OutLineHCompound()):
        if comp is not None and not comp.IsNull():
            for e in cq.Shape.cast(comp).Edges():
                n = max(2, min(80, int(e.Length() / 0.6) + 2))
                out.append([(p.x, p.y) for p in (e.positionAt(i / (n - 1)) for i in range(n))])
    return out


def cut_open(shape, y):
    """Front half removed at Y=y: the remaining solid and the cut faces."""
    b = shape.BoundingBox()
    m = b.DiagonalLength
    rest = shape.cut(cq.Solid.makeBox(3 * m, m, 3 * m, cq.Vector(b.center.x - 1.5 * m, y - m, b.center.z - 1.5 * m)))
    faces = [f for f in rest.Faces() if f.geomType() == "PLANE" and abs(f.Center().y - y) < 1e-6 and abs(f.normalAt().y) > 0.999]
    return rest, faces


def dashed(d, pts, fill, width, on=9, off=7):
    run, prev = 0.0, pts[0]
    for p in pts[1:]:
        L = math.dist(prev, p)
        t = 0.0
        while t < L:
            phase = (run + t) % (on + off)
            step = min(L - t, (on - phase) if phase < on else (on + off - phase)) or L
            step = max(step, 1e-3)
            if phase < on:
                q = [tuple(prev[i] + (p[i] - prev[i]) * k / L for i in (0, 1)) for k in (t, t + step)]
                d.line(q, fill=fill, width=width)
            t += step
        run, prev = run + L, p


def hatch(im, faces, f, ink, gap=15):
    mask = Image.new("1", im.size, 0)
    md = ImageDraw.Draw(mask)
    for face in faces:                      # tessellation handles curved outlines and holes
        verts, tris = face.tessellate(0.05)
        for t in tris:
            md.polygon([f(verts[i].x, verts[i].z) for i in t], fill=1)
    lines = Image.new("RGB", im.size, "white")
    ld = ImageDraw.Draw(lines)
    for k in range(-H, W, gap):
        ld.line([(k, H), (k + H, 0)], fill=ink, width=1)
    im.paste(Image.composite(lines, im, mask))


def layout(shape, views):
    b = shape.BoundingBox()
    X, Y, Z = b.xlen, b.ylen, b.zlen
    sec = "section" in views
    col2 = max(Y if "side" in views else 0, X if sec else 0)
    row2 = max(Y if "top" in views else 0, Z if sec else 0)
    s = min(1480 / (X + col2), (1010 if row2 else 1150) / (Z + row2))
    left, top, gx, gy = 260, 270, 260, 210
    x2, y2 = left + X * s + gx, top + Z * s + gy
    return s, {"front": {"u0": b.xmin, "v0": b.zmin, "px": left, "py": top + Z * s},
               "side": {"u0": b.ymin, "v0": b.zmin, "px": x2, "py": top + Z * s},
               "top": {"u0": b.xmin, "v0": b.ymin, "px": left, "py": y2 + Y * s},
               "section": {"u0": b.xmin, "v0": b.zmin, "px": x2, "py": y2 + Z * s}}


def check_label(part, label, length):
    m = re.fullmatch(r"\s*[ØR]?\s*(\d+(?:\.\d+)?)\s*(?:mm|tall|wide|deep|long|high)?\s*", label)
    if m:
        value = float(m.group(1)) * (1 if "R" not in label else 1)
        assert abs(value - length) < 0.051, f"{part['id']}: label {label!r} but the points are {length:.3f} mm apart"


def note_leader(d, at, to, text, hand, rng):
    if hand:
        pen(d, stroke([to, ((at[0] + to[0]) / 2, (at[1] + to[1]) / 2 + 8), at], rng, amp=1.2, end=1.5), rng, dark=100, width=2)
    else:
        d.line([at, to], fill=GRAY, width=2)
        d.ellipse([at[0] - 4, at[1] - 4, at[0] + 4, at[1] + 4], fill=INK)
    anchor = "lm" if to[0] >= at[0] else "rm"
    d.text((to[0] + (8 if anchor == "lm" else -8), to[1]), text, font=hand_font(34) if hand else font(22),
           fill=(65, 65, 65) if hand else INK, anchor=anchor)


def draw(part, shape):
    rng = random.Random("wf50-" + part["id"])
    style = part["style"]
    hand = style != "clean"
    im = Image.new("RGB", (W, H), (PAPER,) * 3 if hand else "white")
    d = ImageDraw.Draw(im)
    if style == "persp":
        lines, point = perspective_lines(shape, rng)
        us, vs = [p[0] for l in lines for p in l], [p[1] for l in lines for p in l]
        s = min(1400 / (max(us) - min(us)), 1000 / (max(vs) - min(vs)))
        place = lambda u, v: (W / 2 + (u - (min(us) + max(us)) / 2) * s, H / 2 + 20 - (v - (min(vs) + max(vs)) / 2) * s)
        drift = Drift(rng, amp=6)
        draw_edges(d, lines, place, rng, drift)
        at = lambda p: drift(*place(*point(*p)))
        for p1, p2, off, label in part["dims"]:
            check_label(part, label, math.dist(p1, p2))
            hand_dimension(d, at(p1), at(p2), off, label, rng)
        for p, (dx, dy), text in part.get("leaders", []):
            a = at(p)
            note_leader(d, a, (a[0] + dx, a[1] + dy), text, True, rng)
    else:
        views = part["views"]
        s, frames = layout(shape, views)
        place = {}
        for name in views:
            fr, sx, sy, turn = dict(frames[name]), s, s, 0.0
            if hand:
                fr["px"] += rng.uniform(-25, 25); fr["py"] += rng.uniform(-22, 22)
                sx, sy, turn = s * rng.uniform(0.965, 1.035), s * rng.uniform(0.965, 1.035), math.radians(rng.uniform(-1.2, 1.2))
            drift = Drift(rng, amp=5.5) if hand else (lambda x, y: (x, y))

            def f(u, v, fr=fr, sx=sx, sy=sy, turn=turn, drift=drift):
                x, y = (u - fr["u0"]) * sx, -(v - fr["v0"]) * sy
                return drift(fr["px"] + x * math.cos(turn) - y * math.sin(turn), fr["py"] + x * math.sin(turn) + y * math.cos(turn))
            place[name] = f
            target, faces, base = shape, [], name
            if name == "section":
                target, faces = cut_open(shape, part.get("section_y", 0.0))
                base = "front"
                hatch(im, faces, f, (150, 150, 150) if hand else GRAY)
                d = ImageDraw.Draw(im)
            edges = project(target, *VIEWS[base])
            if hand:
                draw_edges(d, [pl for smooth, pl in edges if not smooth], f, rng, lambda x, y: (x, y))
            else:
                if name != "section" and part.get("hidden", True):
                    for pl in hidden_lines(shape, name):
                        dashed(d, [f(*p) for p in pl], GRAY, 1)
                for smooth, pl in edges:
                    d.line([f(*p) for p in pl], fill=LIGHT if smooth else INK, width=1 if smooth else 3)
            x, y = f(fr["u0"], view_extents(shape, base)[3])
            label = TITLES[name] if not hand else TITLES[name].lower()
            d.text((x, y - 112), label, font=hand_font(36) if hand else font(24, True), fill=(75,) * 3 if hand else INK)
        for view, p1, p2, off, label in part["dims"]:
            horizontal = abs(p1[0] - p2[0]) >= abs(p1[1] - p2[1])
            check_label(part, label, abs(p1[0] - p2[0]) if horizontal else abs(p1[1] - p2[1]))
            a, b = place[view](*p1), place[view](*p2)
            if hand:
                hand_dimension(d, a, b, off, label, rng)
            else:
                dimension(d, a, b, off, label, horizontal)
        for view, p, (dx, dy), text in part.get("leaders", []):
            a = place[view](*p)
            note_leader(d, a, (a[0] + dx, a[1] + dy), text, hand, rng)
    title = part["title"]
    d.text((90, 40), title if hand else title.upper(), font=hand_font(46) if hand else font(36, True), fill=(70,) * 3 if hand else INK)
    for i, line in enumerate(part.get("notes", [])):
        d.text((90, 1600 - 38 * (len(part["notes"]) - 1 - i)), line, font=hand_font(32) if hand else font(22), fill=(70,) * 3 if hand else INK)
    if hand:
        im, _ = photograph(im, rng)
    return im


def run(part):
    folder = OUT / part["id"]
    folder.mkdir(parents=True, exist_ok=True)
    shape = solid_of(part)
    cq.exporters.export(cq.Workplane().newObject([shape]), str(folder / "reference.step"))
    draw(part, shape).save(folder / "drawing.png")
    b = shape.BoundingBox()
    info = {k: v for k, v in part.items() if k != "build"}
    info.update(size_mm=[round(v, 3) for v in (b.xlen, b.ylen, b.zlen)], volume_mm3=round(shape.Volume(), 1), faces=len(shape.Faces()))
    (folder / "part.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return f"{part['id']:8} {part['style']:6} size {info['size_mm']} volume {info['volume_mm3']} faces {info['faces']}"


if __name__ == "__main__":
    want = set(sys.argv[1:])
    failed = 0
    for part in load_parts():
        if not want or part["id"] in want:
            try:
                print(run(part), flush=True)
            except Exception as error:
                failed += 1
                print(part["id"], "FAILED", type(error).__name__, error, flush=True)
    sys.exit(bool(failed))
