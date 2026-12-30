"""Challenge 09: a trigger spray bottle as one solid, fully dimensioned for CAD (REV C, with body details).

The founder wants the SHAPE to resemble their reference sheet (dimensions may differ).
Body, trigger head, lever and nozzle outlines were traced from that image (front and side
views; about 0.89 mm per pixel, scaled by its 170.40 body height and Ø30.97 closure) and
rounded to 0.5 mm; REV C adds the body details seen there: three wavy grip grooves, a waist
ring, a wrap-around label recess, a wavy base groove, an underside push-up recess and closure
ribs. The values in the drawing DEFINE this part. Generic name, our own sheet layout; not a
manufacturer drawing. Solid envelope: not hollow; threads, dip tube and markings omitted.

Body = rounded-rectangle sections (width X, depth Y, centre X, corner R) at stated heights,
joined by straight (ruled) transitions. A wrap-around groove/recess of depth t = the stated
XZ region, extended straight through Y, minus an inner body built from the same stations
with width and depth reduced by 2t and R by t. Checks: the undetailed body has an exact
Simpson volume; push-up and rib volumes are analytic; groove/recess volumes are measured by
CAD and each feature is probed with points inside/outside the finished solid.

The drawing views are hidden-line projections of the reference solid itself.
"""
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepAlgoAPI import BRepAlgoAPI_Check
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- traced data → part definition (mm)
# (z, width X, depth Y, centre X); traced from the reference outlines, rounded to 0.5 mm
TRACED = [(0, 66.5, 50.0, -2.5), (3, 79.0, 63.0, -5.5), (8, 82.5, 65.0, -6.0), (20, 84.0, 64.0, -6.0),
          (35, 86.0, 62.0, -5.5), (50, 86.5, 59.5, -5.0), (62, 86.0, 58.0, -4.5), (72, 83.5, 56.5, -3.5),
          (82, 79.0, 55.5, -2.0), (92, 73.0, 54.0, 0.0), (102, 64.5, 53.0, 2.5), (112, 54.0, 42.0, 6.5),
          (122, 46.0, 38.5, 8.0), (132, 44.0, 38.0, 7.5), (142, 44.5, 37.0, 6.0), (150, 43.5, 36.5, 3.5),
          (158, 42.0, 35.5, 2.0), (164, 39.0, 34.5, 0.5), (170.5, 33.0, 32.0, 0.0)]
r5 = lambda v: round(v * 2) / 2
STATIONS = [(z, w, dd, cx, r5(0.38 * min(w, dd))) for z, w, dd, cx in TRACED]          # corner R = 0.38 × smaller side

KF = 170.40 / (389 - 197)                          # mm per source pixel (front view)
px = lambda x, y: (r5((x - 130.5) * KF), r5((389 - y) * KF))
CLOSURE = {"d": 31.0, "z0": 170.5, "z1": px(0, 181)[1]}
HEAD = {"thickness_y": 22.0,
        "profile_xz": [px(85, 141), px(148, 141), px(158, 149), px(166, 158), px(171, 168), px(175, 181),
                       px(112, 181), px(112, 172), px(103, 158), px(85, 158)]}
NOZZLE = {"d": 12.0, "axis_z": px(0, 150)[1], "tip_x": px(75, 0)[0], "head_x": px(85, 0)[0]}
LEVER = {"thickness_y": 9.0,
         "profile_xz": [px(90, 158), px(100, 158), px(97, 166), px(92, 176), px(88.5, 188), px(86, 199),
                        px(81, 200), px(83, 189), px(85.5, 177), px(88, 166)]}

# ---------------------------------------------------------------- body details (REV C)
# Grooves: lower edge = arc through 3 (X, Z) points; upper edge = same arc raised by `width`.
GROOVES = [{"id": "G1", "lower": [(-40, 165), (0, 158), (45, 145)], "width": 2.0, "depth": 1.2},
           {"id": "G2", "lower": [(-40, 156), (0, 149), (45, 136)], "width": 2.0, "depth": 1.2},
           {"id": "G3", "lower": [(-40, 147), (0, 140), (45, 127)], "width": 2.0, "depth": 1.2},
           {"id": "B", "lower": [(-60, 19), (0, 14), (55, 21)], "width": 2.0, "depth": 1.2}]
WAIST = {"id": "W", "z0": 117.0, "z1": 118.5, "depth": 0.8}                          # straight ring
LABEL = {"id": "L", "lower": [(-60, 34), (0, 30), (55, 36)], "upper": [(-60, 99), (0, 108), (55, 97)], "depth": 0.8}
PUSHUP = {"id": "P", "w": 44.0, "d": 32.0, "r": 10.0, "cx": -2.5, "depth": 2.5}      # underside, from Z = 0
RIBS = {"id": "R", "count": 24, "width": 1.2, "depth": 1.0, "z0": 171.5, "z1": 183.5}  # notches on the closure, first at +X


def rr_wire(w, d, r, cx, z):
    face = cq.Sketch().rect(w, d).vertices().fillet(r)._faces.Faces()[0]
    return face.outerWire().translate(cq.Vector(cx, 0, z))


def prism_xz(points, thickness):
    return cq.Workplane("XZ", origin=(0, thickness / 2, 0)).polyline(points).close().extrude(thickness)


def inner_body(t):
    return cq.Workplane("XY").newObject([cq.Solid.makeLoft(
        [rr_wire(w - 2 * t, d - 2 * t, r - t, cx, z) for z, w, d, cx, r in STATIONS], ruled=True)])


def arc_region(lower, upper, ext=80.0):
    (a0, a1, a2), (b0, b1, b2) = lower, upper
    return (cq.Workplane("XZ", origin=(0, ext / 2, 0)).moveTo(*a0).threePointArc(a1, a2)
            .lineTo(*b2).threePointArc(b1, b0).close().extrude(ext))


def raised(arc, h):
    return [(x, z + h) for x, z in arc]


def build_base():
    body = cq.Solid.makeLoft([rr_wire(w, d, r, cx, z) for z, w, d, cx, r in STATIONS], ruled=True)
    wp = cq.Workplane("XY").newObject([body])
    wp = wp.union(cq.Workplane("XY", origin=(0, 0, CLOSURE["z0"])).circle(CLOSURE["d"] / 2).extrude(CLOSURE["z1"] - CLOSURE["z0"]))
    wp = wp.union(prism_xz(HEAD["profile_xz"], HEAD["thickness_y"]))
    wp = wp.union(cq.Workplane("YZ", origin=(NOZZLE["tip_x"], 0, NOZZLE["axis_z"])).circle(NOZZLE["d"] / 2)
                  .extrude(NOZZLE["head_x"] - NOZZLE["tip_x"]))
    return wp.union(prism_xz(LEVER["profile_xz"], LEVER["thickness_y"]))


def build():
    wp = build_base()
    history = [("base", wp.val().Volume(tol=1e-10))]
    for g in GROOVES:
        wp = wp.cut(arc_region(g["lower"], raised(g["lower"], g["width"])).cut(inner_body(g["depth"])))
        history.append((g["id"], wp.val().Volume(tol=1e-10)))
    ring = cq.Workplane("XY").box(200, 200, WAIST["z1"] - WAIST["z0"], centered=(True, True, False)).translate((0, 0, WAIST["z0"]))
    wp = wp.cut(ring.cut(inner_body(WAIST["depth"])))
    history.append((WAIST["id"], wp.val().Volume(tol=1e-10)))
    wp = wp.cut(arc_region(LABEL["lower"], LABEL["upper"]).cut(inner_body(LABEL["depth"])))
    history.append((LABEL["id"], wp.val().Volume(tol=1e-10)))
    push = (cq.Workplane("XY").box(PUSHUP["w"], PUSHUP["d"], PUSHUP["depth"] + 1, centered=(True, True, False))
            .edges("|Z").fillet(PUSHUP["r"]).translate((PUSHUP["cx"], 0, -1)))
    wp = wp.cut(push)
    history.append((PUSHUP["id"], wp.val().Volume(tol=1e-10)))
    rc = CLOSURE["d"] / 2
    for k in range(RIBS["count"]):
        notch = (cq.Workplane("XY").box(RIBS["depth"] + 1, RIBS["width"], RIBS["z1"] - RIBS["z0"], centered=(False, True, False))
                 .translate((rc - RIBS["depth"], 0, RIBS["z0"])).rotate((0, 0, 0), (0, 0, 1), 360 / RIBS["count"] * k))
        wp = wp.cut(notch)
    history.append((RIBS["id"], wp.val().Volume(tol=1e-10)))
    return wp.val(), history


def rr_area(w, d, r):
    return w * d - (4 - math.pi) * r * r


def shoelace(pts):
    return abs(sum(x0 * z1 - x1 * z0 for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]))) / 2


def base_analytic_volume():
    v = 0.0
    for (z0, w0, d0, _, r0), (z1, w1, d1, _, r1) in zip(STATIONS, STATIONS[1:]):
        v += (z1 - z0) / 6 * (rr_area(w0, d0, r0) + 4 * rr_area((w0 + w1) / 2, (d0 + d1) / 2, (r0 + r1) / 2) + rr_area(w1, d1, r1))
    v += math.pi * (CLOSURE["d"] / 2) ** 2 * (CLOSURE["z1"] - CLOSURE["z0"])
    v += shoelace(HEAD["profile_xz"]) * HEAD["thickness_y"]
    v += math.pi * (NOZZLE["d"] / 2) ** 2 * (NOZZLE["head_x"] - NOZZLE["tip_x"])
    v += shoelace(LEVER["profile_xz"]) * LEVER["thickness_y"]
    return v


def rib_notch_area():
    """Area of one notch inside the closure circle: ∫ (sqrt(R² − u²) − (R − depth)) du over the notch width."""
    R, h = CLOSURE["d"] / 2, RIBS["width"] / 2
    u, w = np.polynomial.legendre.leggauss(200)
    u, w = u * h, w * h
    return float(np.sum(w * (np.sqrt(R * R - u * u) - (R - RIBS["depth"]))))


def arc_z(arc, x):
    """Z of the circle through the 3 points at abscissa x (lower branch/upper branch chosen by the middle point)."""
    (x1, y1), (x2, y2), (x3, y3) = arc
    dd = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    ux = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / dd
    uy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / dd
    r = math.hypot(x1 - ux, y1 - uy)
    s = math.sqrt(max(r * r - (x - ux) ** 2, 0))
    return uy + s if y2 > uy else uy - s


def station_at(z):
    for (z0, w0, d0, c0, r0), (z1, w1, d1, c1, r1) in zip(STATIONS, STATIONS[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            return w0 + t * (w1 - w0), d0 + t * (d1 - d0), c0 + t * (c1 - c0)
    raise ValueError(z)


ref, history = build()
assert ref.isValid() and len(ref.Solids()) == 1
assert BRepAlgoAPI_Check(ref.wrapped, True, True).IsValid(), "self-intersecting"
base_volume = history[0][1]
assert abs(base_volume - base_analytic_volume()) < 1e-6 * base_volume, (base_volume, base_analytic_volume())
removed = {name: prev - cur for (_, prev), (name, cur) in zip(history, history[1:])}
assert all(v > 0 for v in removed.values()), removed
assert abs(removed["P"] - rr_area(PUSHUP["w"], PUSHUP["d"], PUSHUP["r"]) * PUSHUP["depth"]) < 1e-6 * removed["P"]
assert abs(removed["R"] - RIBS["count"] * rib_notch_area() * (RIBS["z1"] - RIBS["z0"])) < 1e-6 * removed["R"]
# probes on the front (+Y) face, at each feature's mid-line, 0.5 mm below the original surface
inside = lambda p: ref.isInside(cq.Vector(*p), 1e-4)
probes = []
for g in GROOVES:
    zc = arc_z(g["lower"], 0.0) + g["width"] / 2
    w, d, cx = station_at(zc)
    zc = arc_z(g["lower"], cx) + g["width"] / 2
    w, d, cx = station_at(zc)
    probes.append((g["id"], not inside((cx, d / 2 - 0.5, zc)) and inside((cx, d / 2 - 0.5, zc + g["width"] / 2 + 1.0))
                   and inside((cx, d / 2 - g["depth"] - 0.3, zc))))
for name, zc, depth in ((WAIST["id"], (WAIST["z0"] + WAIST["z1"]) / 2, WAIST["depth"]),
                        (LABEL["id"], 70.0, LABEL["depth"])):
    w, d, cx = station_at(zc)
    probes.append((name, not inside((cx, d / 2 - 0.4, zc)) and inside((cx, d / 2 - depth - 0.3, zc))))
probes.append((PUSHUP["id"], not inside((PUSHUP["cx"], 0, 1.0)) and inside((PUSHUP["cx"], 0, PUSHUP["depth"] + 0.5))))
rc = CLOSURE["d"] / 2
probes.append((RIBS["id"], not inside((rc - 0.5, 0, 177)) and inside((rc - 0.5, 0, RIBS["z0"] - 0.5))
               and inside((rc - 0.5 * math.cos(math.radians(7.5)), rc * math.sin(math.radians(7.5)) * 0.9, 177))))
assert all(ok for _, ok in probes), probes

bb = ref.BoundingBox()
xs = [cx - w / 2 for _, w, _, cx, _ in STATIONS] + [NOZZLE["tip_x"]] + [p[0] for p in HEAD["profile_xz"] + LEVER["profile_xz"]]
xe = [cx + w / 2 for _, w, _, cx, _ in STATIONS] + [p[0] for p in HEAD["profile_xz"]]
BOUNDS = (min(xs), max(xe), -max(s[2] for s in STATIONS) / 2, max(s[2] for s in STATIONS) / 2, 0.0, max(p[1] for p in HEAD["profile_xz"]))
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax), BOUNDS)), (bb.__dict__, BOUNDS)
volume = ref.Volume(tol=1e-10)
out = ROOT / "outputs/reference/challenge_09"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
key = {"part": "Trigger spray bottle, solid envelope with body details (Challenge 09 REV C)", "units": "mm",
       "datum": "origin on the closure axis at the base (Z = 0); nozzle points to -X; Y = depth (sections centred on Y = 0)",
       "source": "outlines traced from the founder's reference image (~0.89 mm/px) and rounded to 0.5 mm; they define this part",
       "stations_z_w_d_cx_r": STATIONS, "closure": CLOSURE, "head": HEAD, "nozzle": NOZZLE, "lever": LEVER,
       "grooves": GROOVES, "waist_ring": WAIST, "label_recess": LABEL, "pushup": PUSHUP, "closure_ribs": RIBS,
       "groove_rule": "region between the stated arcs, extended straight through Y, minus an inner body from the same stations with width/depth reduced by 2*depth and R by depth",
       "reference": {"bounds_mm": [list(BOUNDS[0:2]), list(BOUNDS[2:4]), list(BOUNDS[4:6])],
                     "center_x_mm": (BOUNDS[0] + BOUNDS[1]) / 2, "volume_mm3": volume,
                     "undetailed_body_volume_mm3": base_volume, "removed_by_feature_mm3": removed,
                     "feature_probes": dict(probes)}}
(ROOT / "examples/benchmarks/challenge_09_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.6f} mm3; base {base_volume:.6f} (analytic match); removed "
      + ", ".join(f"{k} {v:.3f}" for k, v in removed.items()) + f"; bounds {BOUNDS}")


# ---------------------------------------------------------------- hidden-line projections of the reference
def project(shape, toward_viewer, right):
    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*toward_viewer), gp_Dir(*right))))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    lines = []
    for comp, smooth in ((h.VCompound(), False), (h.OutLineVCompound(), False), (h.Rg1LineVCompound(), True)):
        if comp is None or comp.IsNull():
            continue
        for e in cq.Shape.cast(comp).Edges():
            n = max(2, min(80, int(e.Length() / 0.6) + 2))
            lines.append((smooth, [(p.x, p.y) for p in (e.positionAt(t) for t in np.linspace(0, 1, n))]))
    return lines


VIEWS = {"front": project(ref, (0, -1, 0), (1, 0, 0)),     # from -Y: X right, Z up
         "side": project(ref, (1, 0, 0), (0, 1, 0)),       # from +X: Y right, Z up
         "top": project(ref, (0, 0, 1), (1, 0, 0))}        # from +Z: X right, Y up
STATION_Z = {s[0] for s in STATIONS[1:-1]}


def is_station_edge(pl):
    zs = [p[1] for p in pl]
    return max(zs) - min(zs) < 1e-6 and any(abs(zs[0] - z) < 1e-6 for z in STATION_Z)


# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1800), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE, LIGHT = "#172231", "#647184", "#2e5480", "#c9d0d9"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=20, bold=False, color=INK, anchor=None):
    d.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    d.line(points, fill=fill, width=width)


def head(tip, direction):
    d.polygon([tip, (tip[0] - 11 * math.cos(direction - .32), tip[1] - 11 * math.sin(direction - .32)),
               (tip[0] - 11 * math.cos(direction + .32), tip[1] - 11 * math.sin(direction + .32))], fill=INK)


def arrow(a, b):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    head(a, ang + math.pi)


def leader(a, b, label, size=18, anchor="lm"):
    line([a, b], width=2)
    head(a, math.atan2(a[1] - b[1], a[0] - b[0]))
    text(b[0] + (6 if anchor == "lm" else -6), b[1], label, size, anchor=anchor)


def hdim(x1, x2, y, label, ext=None):
    if ext is not None:
        for x in (x1, x2):
            line([(x, ext), (x, y + (9 if y > ext else -9))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 4, label, 19, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (9 if x > ext else -9), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (7 if side == "r" else -7), (y1 + y2) / 2, label, 19, anchor="lm" if side == "r" else "rm")


def draw_view(lines, to_px, station_check):
    for smooth, pl in lines:
        thin = smooth or (station_check and is_station_edge(pl))
        line([to_px(*p) for p in pl], LIGHT if thin else INK, 1 if thin else 2)


fmt = lambda v: f"{v:g}"
text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 09", 40, True)
text(90, 96, "Trigger spray bottle with body details — fully dimensioned: front, side and top views, station, profile and feature tables",
     26, color=GRAY)
line([(80, 145), (2320, 145)], width=2)
S = 4.9
Z0PX = 1420
zp = lambda z: Z0PX - z * S
ZTOP = BOUNDS[5]

# ===== FRONT VIEW (from -Y)
FX = 520
F = lambda x, z: (FX + x * S, zp(z))
text(110, 175, "FRONT VIEW  (from -Y)", 24, True)
draw_view(VIEWS["front"], F, True)
line([F(0, -6), F(0, ZTOP + 6)], BLUE, 1)
xr = F(BOUNDS[1], 0)[0]
vdim(zp(ZTOP), zp(0), xr + 70, fmt(ZTOP), ext=F(HEAD["profile_xz"][1][0], 0)[0] + 4)
vdim(zp(CLOSURE["z0"]), zp(0), xr + 125, "170.5", ext=xr + 40)
hdim(F(BOUNDS[0], 0)[0], F(BOUNDS[1], 0)[0], zp(ZTOP) - 34, f"{BOUNDS[1] - BOUNDS[0]:g}", ext=zp(NOZZLE["axis_z"]) - 40)
hdim(F(BOUNDS[0], 0)[0], F(0, 0)[0], zp(0) + 44, fmt(-BOUNDS[0]), ext=zp(NOZZLE["axis_z"]) + 30)
hdim(F(0, 0)[0], F(BOUNDS[1], 0)[0], zp(0) + 44, fmt(BOUNDS[1]), ext=zp(0) + 4)
lab = [("G1", (12, arc_z(GROOVES[0]["lower"], 12) + 1)), ("G2", (14, arc_z(GROOVES[1]["lower"], 14) + 1)),
       ("G3", (16, arc_z(GROOVES[2]["lower"], 16) + 1)), ("W", (18, 117.75)), ("L", (36, 70)), ("B", (30, arc_z(GROOVES[3]["lower"], 30) + 1))]
for i, (name, (x, z)) in enumerate(lab):
    w, dd, cx = station_at(z)
    xe = cx + w / 2 - 1.0
    tgt = (xr + 22, zp(z) + (0 if name not in ("G1",) else -8))
    leader(F(xe, z), tgt, name, 18)
leader(F(-58 + 18, 180) if False else F(-41, 176), (F(-60, 168)[0], zp(168)), f"LEVER {fmt(LEVER['thickness_y'])} THICK", anchor="rm")
leader(F(NOZZLE["tip_x"] + 2, NOZZLE["axis_z"] - NOZZLE["d"] / 2), (F(-60, 196)[0], zp(196)), f"NOZZLE Ø{fmt(NOZZLE['d'])}", anchor="rm")
text(F(-60, 0)[0] - 6, zp(196) + 23, f"axis Z {fmt(NOZZLE['axis_z'])}", 17, anchor="rm")
leader(F(-CLOSURE["d"] / 2, 178), (F(-60, 150)[0], zp(150)), f"CLOSURE Ø{fmt(CLOSURE['d'])} + RIBS R", anchor="rm")
leader(F(PUSHUP["cx"] - 12, 0), (F(-60, -6)[0], zp(-6)), "PUSH-UP P", anchor="rm")
text(F(-60, 0)[0], zp(70), "light lines = station", 16, color=BLUE, anchor="rm")
text(F(-60, 0)[0], zp(70) + 21, "edges and tangent edges", 16, color=BLUE, anchor="rm")

# ===== SIDE VIEW (from +X)
SX = 1050
V = lambda y, z: (SX + y * S, zp(z))
text(920, 175, "SIDE VIEW  (from +X)", 24, True)
draw_view(VIEWS["side"], V, True)
line([V(0, -6), V(0, ZTOP + 6)], BLUE, 1)
ymax = BOUNDS[3]
hdim(V(-ymax, 0)[0], V(ymax, 0)[0], zp(0) + 44, fmt(2 * ymax), ext=zp(8) + 4)
hw = HEAD["thickness_y"] / 2
hdim(V(-hw, 0)[0], V(hw, 0)[0], zp(ZTOP) - 30, fmt(HEAD["thickness_y"]), ext=zp(ZTOP) - 4)

# ===== TOP VIEW (from +Z): X right, Y up — bottom of the right column
TS = 2.7
TXc, TYc = 1560, 1552
T = lambda x, y: (TXc + x * TS, TYc - y * TS)
text(1300, 1418, "TOP VIEW  (from +Z)", 22, True)
draw_view(VIEWS["top"], T, False)
hdim(T(BOUNDS[0], 0)[0], T(BOUNDS[1], 0)[0], T(0, -BOUNDS[3])[1] + 34, f"{BOUNDS[1] - BOUNDS[0]:g}", ext=T(0, -BOUNDS[3])[1] + 4)
vdim(T(0, BOUNDS[3])[1], T(0, -BOUNDS[3])[1], T(BOUNDS[1], 0)[0] + 30, fmt(2 * BOUNDS[3]), ext=T(BOUNDS[1] - 8, 0)[0])
text(T(BOUNDS[1], 0)[0] + 90, TYc - 20, "Head, closure ribs and the", 16, color=BLUE)
text(T(BOUNDS[1], 0)[0] + 90, TYc + 2, "rounded body outline seen from above.", 16, color=BLUE)

# ===== tables (right column)
tx, tw = 1300, 1020
text(tx, 172, "BODY STATIONS — rounded rectangles centred on Y = 0, joined by STRAIGHT (ruled) transitions", 18, True)
cols = [tx, tx + 80, tx + 230, tx + 400, tx + 570, tx + 770, tx + tw]
rt, rh = 194, 26
for i, h_ in enumerate(["Stn", "Z", "Width X", "Depth Y", "Centre X", "Corner R"]):
    text(cols[i] + 8, rt + 5, h_, 16, True)
for i, (z, w, dd, cx, rr) in enumerate(STATIONS):
    y = rt + (i + 1) * rh
    if i % 2 == 0:
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate((f"S{i}", fmt(z), fmt(w), fmt(dd), fmt(cx), fmt(rr))):
        text(cols[ci] + 8, y + 5, v, 15)
for i in range(len(STATIONS) + 2):
    line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(STATIONS) + 1) * rh)], GRAY, 1)
y = rt + (len(STATIONS) + 1) * rh + 24
text(tx, y, "TRIGGER PROFILES — straight-sided XZ outlines, extruded symmetric about Y = 0", 18, True)


def coord_lines(label, pts, y0):
    items = [f"({fmt(x)}, {fmt(z)})" for x, z in pts]
    text(tx, y0, label, 16, True)
    for k, row in enumerate((items[:5], items[5:])):
        text(tx + 12, y0 + 23 + k * 22, "  ".join(row), 16)
    return y0 + 23 + 2 * 22 + 6


y = coord_lines(f"Head, {fmt(HEAD['thickness_y'])} thick (Y ±{fmt(HEAD['thickness_y'] / 2)}), corners (X, Z) in order:", HEAD["profile_xz"], y + 28)
y = coord_lines(f"Lever, {fmt(LEVER['thickness_y'])} thick (Y ±{fmt(LEVER['thickness_y'] / 2)}), corners (X, Z) in order:", LEVER["profile_xz"], y + 2)
text(tx, y + 2, f"Closure Ø{fmt(CLOSURE['d'])} on the axis, Z {fmt(CLOSURE['z0'])} .. {fmt(CLOSURE['z1'])}.  Nozzle Ø{fmt(NOZZLE['d'])} "
     f"along X, axis Z {fmt(NOZZLE['axis_z'])}, X {fmt(NOZZLE['tip_x'])} .. {fmt(NOZZLE['head_x'])} (head face).", 16)
y += 40
text(tx, y, "BODY DETAILS — cut into the finished body surface (see rule below)", 18, True)
fcols = [tx, tx + 60, tx + 380, tx + tw]
frows = []
for g in GROOVES[:3]:
    frows.append([g["id"], f"grip groove {fmt(g['width'])} wide × {fmt(g['depth'])} deep", "lower edge arc through " + "  ".join(f"({fmt(a)}, {fmt(b)})" for a, b in g["lower"])])
frows.append([WAIST["id"], f"waist ring, straight, {fmt(WAIST['depth'])} deep", f"between Z {fmt(WAIST['z0'])} and Z {fmt(WAIST['z1'])}"])
frows.append([LABEL["id"], f"label recess, {fmt(LABEL['depth'])} deep", "lower arc " + "  ".join(f"({fmt(a)}, {fmt(b)})" for a, b in LABEL["lower"])])
frows.append(["", "", "upper arc " + "  ".join(f"({fmt(a)}, {fmt(b)})" for a, b in LABEL["upper"])])
g = GROOVES[3]
frows.append([g["id"], f"base groove {fmt(g['width'])} wide × {fmt(g['depth'])} deep", "lower edge arc through " + "  ".join(f"({fmt(a)}, {fmt(b)})" for a, b in g["lower"])])
frows.append([PUSHUP["id"], f"push-up {fmt(PUSHUP['w'])} × {fmt(PUSHUP['d'])} R{fmt(PUSHUP['r'])}, {fmt(PUSHUP['depth'])} deep",
              f"underside, centre X {fmt(PUSHUP['cx'])}, Y 0, up from Z 0"])
frows.append([RIBS["id"], f"{RIBS['count']} closure notches {fmt(RIBS['width'])} wide × {fmt(RIBS['depth'])} deep",
              f"Z {fmt(RIBS['z0'])} .. {fmt(RIBS['z1'])}, every 15° from +X"])
ry = y + 24
for i, row in enumerate(frows):
    yy = ry + i * rh
    if i % 2 == 0:
        d.rectangle((tx, yy, tx + tw, yy + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(fcols[ci] + 8, yy + 5, v, 15)
for i in range(len(frows) + 1):
    if i != 5:
        line([(tx, ry + i * rh), (tx + tw, ry + i * rh)], GRAY, 1)
for x in fcols:
    line([(x, ry), (x, ry + len(frows) * rh)], GRAY, 1)
notes = ["Groove rule: a groove/recess of depth t removes the region between its two edges (drawn in the XZ",
         "plane, extended straight through Y, so it wraps all round) that lies OUTSIDE an inner body made from",
         "the same stations with width and depth reduced by 2t and corner R by t. Groove upper edge = lower",
         "edge raised by the width. All arcs are circular, through the 3 listed (X, Z) points.",
         "1. Origin on the closure axis at the base (Z = 0); nozzle toward -X; Y is depth.",
         "2. One SOLID body: not hollow; threads, dip tube and markings not modelled.",
         "3. Outlines traced from a reference image, rounded to 0.5 mm; these tables govern."]
ny = ry + len(frows) * rh + 20
for i, note in enumerate(notes):
    text(tx, ny + i * 25, note, 16, color=BLUE if i < 4 else INK)

line([(80, 1690), (2320, 1690)], width=2)
text(90, 1712, "PART: Trigger spray bottle (generic test part, not a manufacturer drawing)", 25, True)
text(90, 1752, "DRAWING: STC-CH09   |   REV C   |   2 DEC 2026   |   views are hidden-line projections of the reference CAD", 22, color=GRAY)
text(1450, 1712, "Units: mm   |   Reference image: not to physical print scale", 24)
im.save(ROOT / "examples/drawings/challenge_09.png")
print("drawing saved")
