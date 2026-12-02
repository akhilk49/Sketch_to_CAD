"""Challenge 07: a hollow gearbox housing — shelled body on a mounting flange, bearing bosses
and bores on both side walls, bolt patterns on two faces, a top inspection pad with an
opening, an oil-fill boss and a drain boss on the end wall.

Builds the exact reference with CadQuery, checks it against an independent analytic
volume, exports it, writes the answer key and renders the drawing. Section A-A is sliced
from the reference solid so the hatched profile cannot disagree with the CAD.
"""
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- parameters (mm)
FLANGE = {"x": 190.0, "y": 130.0, "t": 10.0, "corner_r": 15.0}
FHOLES = {"d": 9.0, "xs": [-80.0, 0.0, 80.0], "ys": [-55.0, 55.0]}
SHELL = {"x": 160.0, "y": 100.0, "top_z": 80.0, "corner_r": 12.0}
CAVITY = {"x": 148.0, "y": 88.0, "top_z": 72.0, "corner_r": 6.0}         # open at the bottom (Z 0)
BEARINGS = [{"x": -40.0, "boss_d": 52.0, "bore_d": 35.0}, {"x": 45.0, "boss_d": 44.0, "bore_d": 28.0}]
BEARING_Z, BOSS_H = 45.0, 8.0                                             # bosses on both ±Y walls
BHOLES = {"d": 4.2, "depth": 10.0, "pcd": 44.0, "angles_deg": [45.0, 135.0, 225.0, 315.0]}  # on the Ø52 bosses, both sides
OIL = {"x": -50.0, "y": 0.0, "boss_d": 30.0, "boss_h": 6.0, "hole_d": 16.0}
PAD = {"x": 30.0, "y": 0.0, "w": 60.0, "l": 40.0, "h": 3.0, "corner_r": 5.0}
OPENING = {"w": 36.0, "l": 20.0, "corner_r": 4.0}
PHOLES = {"d": 5.0, "depth": 8.0, "dx": 22.0, "dy": 14.0}                  # 4X at pad centre ± (22, 14)
DRAIN = {"y": 0.0, "z": 26.0, "boss_d": 24.0, "boss_h": 5.0, "hole_d": 12.0}  # on the -X end wall
SX, SY = SHELL["x"] / 2, SHELL["y"] / 2
WALL = (SHELL["x"] - CAVITY["x"]) / 2


def cyl(r, p0, p1):
    v = cq.Vector(*p1) - cq.Vector(*p0)
    return cq.Workplane("XY").newObject([cq.Solid.makeCylinder(r, v.Length, cq.Vector(*p0), v.normalized())])


def rbox(w, l, z0, z1, r, x=0.0, y=0.0):
    return cq.Workplane("XY").box(w, l, z1 - z0, centered=(True, True, False)).edges("|Z").fillet(r).translate((x, y, z0))


def bhole_points(b):
    return [(b["x"] + BHOLES["pcd"] / 2 * math.cos(math.radians(a)), BEARING_Z + BHOLES["pcd"] / 2 * math.sin(math.radians(a)))
            for a in BHOLES["angles_deg"]]


def build():
    t = FLANGE["t"]
    body = rbox(FLANGE["x"], FLANGE["y"], 0, t, FLANGE["corner_r"]).union(rbox(SHELL["x"], SHELL["y"], 0, SHELL["top_z"], SHELL["corner_r"]))
    for b in BEARINGS:
        for s in (-1, 1):
            body = body.union(cyl(b["boss_d"] / 2, (b["x"], s * SY, BEARING_Z), (b["x"], s * (SY + BOSS_H), BEARING_Z)))
    top = SHELL["top_z"]
    body = body.union(cyl(OIL["boss_d"] / 2, (OIL["x"], OIL["y"], top), (OIL["x"], OIL["y"], top + OIL["boss_h"])))
    body = body.union(rbox(PAD["w"], PAD["l"], top, top + PAD["h"], PAD["corner_r"], PAD["x"], PAD["y"]))
    body = body.union(cyl(DRAIN["boss_d"] / 2, (-SX, DRAIN["y"], DRAIN["z"]), (-SX - DRAIN["boss_h"], DRAIN["y"], DRAIN["z"])))
    body = body.cut(rbox(CAVITY["x"], CAVITY["y"], -1, CAVITY["top_z"], CAVITY["corner_r"]))
    for x in FHOLES["xs"]:
        for y in FHOLES["ys"]:
            body = body.cut(cyl(FHOLES["d"] / 2, (x, y, -1), (x, y, t + 1)))
    for b in BEARINGS:
        body = body.cut(cyl(b["bore_d"] / 2, (b["x"], -SY - BOSS_H - 1, BEARING_Z), (b["x"], SY + BOSS_H + 1, BEARING_Z)))
    big = BEARINGS[0]
    for s in (-1, 1):
        face = s * (SY + BOSS_H)
        for x, z in bhole_points(big):
            body = body.cut(cyl(BHOLES["d"] / 2, (x, face + s, z), (x, face - s * BHOLES["depth"], z)))
    body = body.cut(cyl(OIL["hole_d"] / 2, (OIL["x"], OIL["y"], CAVITY["top_z"] - 1), (OIL["x"], OIL["y"], top + OIL["boss_h"] + 1)))
    body = body.cut(rbox(OPENING["w"], OPENING["l"], CAVITY["top_z"] - 1, top + PAD["h"] + 1, OPENING["corner_r"], PAD["x"], PAD["y"]))
    ptop = top + PAD["h"]
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = PAD["x"] + sx * PHOLES["dx"], PAD["y"] + sy * PHOLES["dy"]
            body = body.cut(cyl(PHOLES["d"] / 2, (x, y, ptop + 1), (x, y, ptop - PHOLES["depth"])))
    body = body.cut(cyl(DRAIN["hole_d"] / 2, (-SX - DRAIN["boss_h"] - 1, DRAIN["y"], DRAIN["z"]), (-SX + WALL + 1, DRAIN["y"], DRAIN["z"])))
    return body.val()


def area(w, l, r):
    return w * l - (4 - math.pi) * r * r


def analytic_volume():
    disc = lambda d: math.pi * d * d / 4
    t, top = FLANGE["t"], SHELL["top_z"]
    top_wall = top - CAVITY["top_z"]
    v = area(FLANGE["x"], FLANGE["y"], FLANGE["corner_r"]) * t
    v += area(SHELL["x"], SHELL["y"], SHELL["corner_r"]) * (top - t)
    v -= area(CAVITY["x"], CAVITY["y"], CAVITY["corner_r"]) * CAVITY["top_z"]
    v -= len(FHOLES["xs"]) * len(FHOLES["ys"]) * disc(FHOLES["d"]) * t
    for b in BEARINGS:
        v += 2 * disc(b["boss_d"]) * BOSS_H - disc(b["bore_d"]) * 2 * (BOSS_H + WALL)
    v -= 2 * len(BHOLES["angles_deg"]) * disc(BHOLES["d"]) * BHOLES["depth"]
    v += disc(OIL["boss_d"]) * OIL["boss_h"] - disc(OIL["hole_d"]) * (OIL["boss_h"] + top_wall)
    v += area(PAD["w"], PAD["l"], PAD["corner_r"]) * PAD["h"] - area(OPENING["w"], OPENING["l"], OPENING["corner_r"]) * (PAD["h"] + top_wall)
    v -= 4 * disc(PHOLES["d"]) * PHOLES["depth"]
    v += disc(DRAIN["boss_d"]) * DRAIN["boss_h"] - disc(DRAIN["hole_d"]) * (DRAIN["boss_h"] + WALL)
    return v


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
bb = ref.BoundingBox()
expected_bounds = (-95, 95, -65, 65, 0, SHELL["top_z"] + OIL["boss_h"])
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax), expected_bounds)), bb.__dict__
volume, analytic = ref.Volume(tol=1e-10), analytic_volume()
assert abs(volume - analytic) < 1e-6 * analytic, (volume, analytic)
out = ROOT / "outputs/reference/challenge_07"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
key = {"part": "Gearbox housing (Challenge 07)", "units": "mm",
       "datum": "origin at the centre of the flange underside (open bottom); Z up; X along the length",
       "flange": FLANGE, "flange_holes": FHOLES, "shell": SHELL, "cavity": CAVITY, "bearings": BEARINGS,
       "bearing_axis_z": BEARING_Z, "boss_height": BOSS_H, "boss_holes_on_large_bosses": BHOLES, "oil_boss": OIL,
       "pad": PAD, "opening": OPENING, "pad_holes": PHOLES, "drain": DRAIN,
       "reference": {"bounds_mm": [[-95, 95], [-65, 65], [0, expected_bounds[5]]], "volume_mm3": volume, "analytic_volume_mm3": analytic}}
(ROOT / "examples/benchmarks/challenge_07_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.6f} mm3 (analytic {analytic:.6f})")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE, HATCH = "#172231", "#647184", "#2e5480", "#9aa6b6"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=20, bold=False, color=INK, anchor=None):
    d.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    d.line(points, fill=fill, width=width)


def dashed(a, b, fill=INK, width=2, dash=10, gap=7):
    L = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    t = 0.0
    while t < L:
        e = min(t + dash, L)
        line([(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)], fill, width)
        t = e + gap


def head(tip, direction):
    d.polygon([tip, (tip[0] - 11 * math.cos(direction - .32), tip[1] - 11 * math.sin(direction - .32)),
               (tip[0] - 11 * math.cos(direction + .32), tip[1] - 11 * math.sin(direction + .32))], fill=INK)


def arrow(a, b):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    head(a, ang + math.pi)


def leader(a, b, label, size=19, anchor="lm"):
    line([a, b], width=2)
    head(a, math.atan2(a[1] - b[1], a[0] - b[0]))
    text(b[0] + (6 if anchor == "lm" else -6), b[1], label, size, anchor=anchor)


def circle(cx, cy, r, width=3, fill=INK):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill, width=width)


def hdim(x1, x2, y, label, ext=None):
    if ext is not None:
        for x in (x1, x2):
            line([(x, ext), (x, y + (9 if y > ext else -9))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 4, label, 20, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (9 if x > ext else -9), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (7 if side == "r" else -7), (y1 + y2) / 2, label, 20, anchor="lm" if side == "r" else "rm")


def arc_poly(cx, cy, r, a0, a1, n=12):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def rrect(w, l, r, x=0.0, y=0.0):
    a, b = w / 2 - r, l / 2 - r
    pts = (arc_poly(x + a, y + b, r, 0, 90) + arc_poly(x - a, y + b, r, 90, 180)
           + arc_poly(x - a, y - b, r, 180, 270) + arc_poly(x + a, y - b, r, 270, 360))
    return pts + pts[:1]


def centre_mark(cx, cy, r):
    line([(cx - r, cy), (cx + r, cy)], BLUE, 1)
    line([(cx, cy - r), (cx, cy + r)], BLUE, 1)


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 07", 40, True)
text(90, 96, "Gearbox housing (hollow, open bottom) — fully dimensioned: front view, section A-A, top view", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)
TOP = SHELL["top_z"]
S = 2.5

# ===== FRONT VIEW (from -Y): X right, Z up
FX, FZ = 450, 520
F = lambda x, z: (FX + x * S, FZ - z * S)
text(110, 175, "FRONT VIEW  (from -Y)", 24, True)
fx2 = FLANGE["x"] / 2
line([F(-fx2, 0), F(fx2, 0), F(fx2, FLANGE["t"]), F(SX, FLANGE["t"]), F(SX, TOP), F(-SX, TOP), F(-SX, FLANGE["t"]),
      F(-fx2, FLANGE["t"]), F(-fx2, 0)], width=4)
for x in (SX - SHELL["corner_r"], -SX + SHELL["corner_r"]):
    line([F(x, FLANGE["t"]), F(x, TOP)], GRAY, 1)                           # tangent edges of the R12 corners
line([F(OIL["x"] - OIL["boss_d"] / 2, TOP), F(OIL["x"] - OIL["boss_d"] / 2, TOP + OIL["boss_h"]),
      F(OIL["x"] + OIL["boss_d"] / 2, TOP + OIL["boss_h"]), F(OIL["x"] + OIL["boss_d"] / 2, TOP)], width=3)
line([F(PAD["x"] - PAD["w"] / 2, TOP), F(PAD["x"] - PAD["w"] / 2, TOP + PAD["h"]),
      F(PAD["x"] + PAD["w"] / 2, TOP + PAD["h"]), F(PAD["x"] + PAD["w"] / 2, TOP)], width=3)
dz = DRAIN["boss_d"] / 2
line([F(-SX, DRAIN["z"] - dz), F(-SX - DRAIN["boss_h"], DRAIN["z"] - dz), F(-SX - DRAIN["boss_h"], DRAIN["z"] + dz), F(-SX, DRAIN["z"] + dz)], width=3)
for b in BEARINGS:
    cx, cz = F(b["x"], BEARING_Z)
    circle(cx, cz, b["boss_d"] / 2 * S, 3)
    circle(cx, cz, b["bore_d"] / 2 * S, 3)
    centre_mark(cx, cz, b["boss_d"] / 2 * S + 14)
big = BEARINGS[0]
circle(*F(big["x"], BEARING_Z), BHOLES["pcd"] / 2 * S, 1, BLUE)
for x, z in bhole_points(big):
    circle(*F(x, z), BHOLES["d"] / 2 * S, 2)
line([F(0, -4), F(0, TOP + 12)], BLUE, 1)
vdim(F(0, FLANGE["t"])[1], F(0, 0)[1], F(-fx2, 0)[0] - 22, "10", ext=F(-fx2, 0)[0] - 4, side="l")
vdim(F(0, BEARING_Z)[1], F(0, 0)[1], F(-fx2, 0)[0] - 62, "45", ext=F(big["x"] - 30, 0)[0], side="l")
vdim(F(0, TOP)[1], F(0, 0)[1], F(-fx2, 0)[0] - 102, "80", ext=F(-SX, 0)[0] - 4, side="l")
vdim(F(0, TOP + OIL["boss_h"])[1], F(0, 0)[1], F(-fx2, 0)[0] - 142, "86", ext=F(OIL["x"] - OIL["boss_d"] / 2, 0)[0] - 4, side="l")
hdim(F(-SX, 0)[0], F(SX, 0)[0], F(0, 0)[1] + 34, "160", ext=F(0, FLANGE["t"])[1] + 4)
hdim(F(-fx2, 0)[0], F(fx2, 0)[0], F(0, 0)[1] + 70, "190", ext=F(0, 0)[1] + 4)
hdim(F(big["x"], 0)[0], F(0, 0)[0], F(0, 0)[1] + 106, "40", ext=F(0, BEARING_Z)[1])
hdim(F(0, 0)[0], F(BEARINGS[1]["x"], 0)[0], F(0, 0)[1] + 106, "45", ext=F(0, BEARING_Z)[1])
bp = F(*bhole_points(big)[1])
leader((bp[0] - 4, bp[1] - 4), (F(-92, 112)[0], F(0, 112)[1]), "4X Ø4.2 ↓10 ON PCD 44, 45° START — Ø52 BOSSES, BOTH SIDES")
lp = F(big["x"] - 18, BEARING_Z - 18)
leader(lp, (F(-92, -66)[0], F(0, -66)[1]), "Ø52 BOSS × 8, Ø35 THRU (BOTH SIDES)")
sp = F(BEARINGS[1]["x"] + 15, BEARING_Z - 15)
leader(sp, (F(30, -54)[0], F(0, -54)[1]), "Ø44 BOSS × 8, Ø28 THRU (BOTH SIDES)")

# ===== SECTION A-A (cut at Y = 0, seen from -Y) — sliced from the reference solid
AX, AZ = 1080, 520
Q = lambda x, z: (AX + x * S, AZ - z * S)
text(820, 175, "SECTION A-A  (Y = 0)", 24, True)
cut = ref.intersect(cq.Face.makePlane(600, 600, basePnt=(0, 0, 0), dir=(0, 1, 0)))
mask = Image.new("L", im.size, 0)
md = ImageDraw.Draw(mask)
wires = []
for face in cut.Faces():
    pts = [Q(p.x, p.z) for p in (face.outerWire().positionAt(t) for t in np.linspace(0, 1, 800))]
    md.polygon(pts, fill=255)
    wires.append(pts)
    for inner in face.innerWires():
        ip = [Q(p.x, p.z) for p in (inner.positionAt(t) for t in np.linspace(0, 1, 300))]
        md.polygon(ip, fill=0)
        wires.append(ip)
hatch = Image.new("RGB", im.size, "white")
hd = ImageDraw.Draw(hatch)
for k0 in range(-2000, 3000, 14):
    hd.line([(k0, 1650), (k0 + 1650, 0)], fill=HATCH, width=2)
im.paste(hatch, (0, 0), mask)
d = ImageDraw.Draw(im)
for pts in wires:
    line(pts + pts[:1], width=3)
# far-side edges seen inside the cavity: the bearing bores in the +Y wall
for b in BEARINGS:
    circle(*Q(b["x"], BEARING_Z), b["bore_d"] / 2 * S, 2, GRAY)
    centre_mark(*Q(b["x"], BEARING_Z), b["bore_d"] / 2 * S + 6)
cxr = Q(CAVITY["x"] / 2, 0)[0]
xr = Q(fx2, 0)[0]
vdim(Q(0, TOP)[1], Q(0, CAVITY["top_z"])[1], xr + 24, "8", ext=Q(SX, 0)[0] + 3)
vdim(Q(0, CAVITY["top_z"])[1], Q(0, 0)[1], xr + 64, "72", ext=Q(SX, 0)[0] + 3)
hdim(Q(CAVITY["x"] / 2, 0)[0], Q(SX, 0)[0], Q(0, 56)[1], "6")
leader(Q(OIL["x"] + OIL["hole_d"] / 2, TOP + 3), (Q(-60, 100)[0], Q(0, 100)[1]), "Ø30 BOSS × 6, Ø16 THRU")
leader(Q(PAD["x"] + OPENING["w"] / 2, TOP + 1.5), (Q(20, 110)[0], Q(0, 110)[1]), "OPENING 36 × 20 THRU (top view)")
leader(Q(-SX - DRAIN["boss_h"], DRAIN["z"] - 3), (Q(-72, -26)[0], Q(0, -26)[1]), "DRAIN: Ø24 BOSS × 5 ON -X END, Ø12 THRU", anchor="lm")
vdim(Q(0, DRAIN["z"])[1], Q(0, 0)[1], Q(-fx2, 0)[0] - 22, "26", ext=Q(-SX - DRAIN["boss_h"], 0)[0] - 4, side="l")
text(820, 735, "Hatched = cut material. Far-side bearing bores shown thin.", 18, color=BLUE)

# ===== TOP VIEW (looking down -Z): X right, Y up
TX, TY = 450, 1080
P = lambda x, y: (TX + x * S, TY - y * S)
text(110, 860, "TOP VIEW", 24, True)
line([P(*p) for p in rrect(FLANGE["x"], FLANGE["y"], FLANGE["corner_r"])], width=4)
line([P(*p) for p in rrect(SHELL["x"], SHELL["y"], SHELL["corner_r"])], width=3)
for x in FHOLES["xs"]:
    for y in FHOLES["ys"]:
        circle(*P(x, y), FHOLES["d"] / 2 * S, 3)
        centre_mark(*P(x, y), 16)
for b in BEARINGS:
    r = b["boss_d"] / 2
    for s in (-1, 1):
        line([P(b["x"] - r, s * SY), P(b["x"] - r, s * (SY + BOSS_H)), P(b["x"] + r, s * (SY + BOSS_H)), P(b["x"] + r, s * SY)], width=3)
    for yy in (-b["bore_d"] / 2,):
        pass
    for xx in (b["x"] - b["bore_d"] / 2, b["x"] + b["bore_d"] / 2):
        dashed(P(xx, -SY - BOSS_H), P(xx, SY + BOSS_H), GRAY, 1, 8, 6)
line([P(-SX, DRAIN["boss_d"] / 2), P(-SX - DRAIN["boss_h"], DRAIN["boss_d"] / 2), P(-SX - DRAIN["boss_h"], -DRAIN["boss_d"] / 2), P(-SX, -DRAIN["boss_d"] / 2)], width=3)
ocx, ocy = P(OIL["x"], OIL["y"])
circle(ocx, ocy, OIL["boss_d"] / 2 * S, 3)
circle(ocx, ocy, OIL["hole_d"] / 2 * S, 3)
centre_mark(ocx, ocy, OIL["boss_d"] / 2 * S + 10)
line([P(*p) for p in rrect(PAD["w"], PAD["l"], PAD["corner_r"], PAD["x"], PAD["y"])], width=3)
line([P(*p) for p in rrect(OPENING["w"], OPENING["l"], OPENING["corner_r"], PAD["x"], PAD["y"])], width=3)
for sx in (-1, 1):
    for sy in (-1, 1):
        circle(*P(PAD["x"] + sx * PHOLES["dx"], PAD["y"] + sy * PHOLES["dy"]), PHOLES["d"] / 2 * S, 2)
centre_mark(*P(PAD["x"], PAD["y"]), PAD["w"] / 2 * S + 10)
fy2 = FLANGE["y"] / 2
# section line A-A on Y = 0, viewed toward +Y
dashed(P(-fx2 - 4, 0), P(fx2 + 4, 0), BLUE, 1, 24, 8)
for xx in (-fx2 - 12, fx2 + 12):
    a = P(xx, 0)
    line([(a[0] - 14 if xx < 0 else a[0] + 14, a[1]), a], BLUE, 4)
    line([a, (a[0], a[1] - 30)], BLUE, 3)
    head((a[0], a[1] - 36), -math.pi / 2)
    text(a[0], a[1] - 42, "A", 24, True, BLUE, "mb")
L = P(-fx2, 0)[0]
vdim(P(0, 55)[1], P(0, -55)[1], L - 58, "110", ext=P(-80, 0)[0] - 10, side="l")
vdim(P(0, fy2)[1], P(0, -fy2)[1], L - 108, "130", ext=L - 4, side="l")
vdim(P(0, SY)[1], P(0, -SY)[1], P(fx2, 0)[0] + 58, "100", ext=P(SX, 0)[0] + 3)
hdim(P(-80, 0)[0], P(0, 0)[0], P(0, -fy2)[1] + 32, "80", ext=P(0, -55)[1] + 10)
hdim(P(0, 0)[0], P(80, 0)[0], P(0, -fy2)[1] + 32, "80", ext=P(0, -55)[1] + 10)
hdim(P(OIL["x"], 0)[0], P(0, 0)[0], P(0, fy2)[1] - 30, "50", ext=P(0, fy2)[1] - 4)
hdim(P(0, 0)[0], P(PAD["x"], 0)[0], P(0, fy2)[1] - 30, "30", ext=P(0, fy2)[1] - 4)
RX = P(fx2, 0)[0] + 120
callouts = [(P(80 + 3.2, 55 + 3.2), "6X Ø9 THRU FLANGE"),
            (P(fx2 - FLANGE["corner_r"] * .29, fy2 - FLANGE["corner_r"] * .29), "4X R15 (flange)"),
            (P(SX - SHELL["corner_r"] * .29, SY - SHELL["corner_r"] * .29), "4X R12 (shell, vertical edges)"),
            (P(PAD["x"] + PAD["w"] / 2, PAD["y"] + 8), "PAD 60 × 40 × 3 HIGH, 4X R5"),
            (P(PAD["x"] + OPENING["w"] / 2, PAD["y"] - 4), "OPENING 36 × 20, 4X R4, THRU TO CAVITY"),
            (P(PAD["x"] + PHOLES["dx"] + 1.8, PAD["y"] - PHOLES["dy"] - 1.8), "4X Ø5 ↓8 AT ±22 × ±14 FROM PAD CENTRE"),
            (P(BEARINGS[1]["x"] + 22, -SY - 4), "BOSSES PROJECT 8 FROM BOTH ±Y WALLS")]
for i, (pt, label) in enumerate(callouts):
    leader(pt, (RX, 900 + i * 52), label)

# ===== feature schedule
tx, tw = 1500, 820
text(tx, 175, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 26, True)
rows = [["Flange", "190 × 130 × 10, 4X R15", "Z 0..10"],
        ["Flange holes", "6X Ø9 THRU", "X -80/0/80, Y ±55"],
        ["Shell", "160 × 100 outside, R12, top Z 80", "centred"],
        ["Cavity", "148 × 88, R6, open bottom, to Z 72", "walls 6, top 8"],
        ["Bearing 1", "Ø52 boss × 8 both sides, Ø35 THRU", "X -40, Z 45"],
        ["Bearing 2", "Ø44 boss × 8 both sides, Ø28 THRU", "X 45, Z 45"],
        ["Boss holes", "4X Ø4.2 ↓10, PCD 44, each Ø52 face", "45° … 315°"],
        ["Oil boss", "Ø30 × 6, Ø16 THRU to cavity", "X -50, Y 0"],
        ["Pad", "60 × 40 × 3, 4X R5", "centre X 30, Y 0"],
        ["Opening", "36 × 20, 4X R4, THRU to cavity", "centre X 30, Y 0"],
        ["Pad holes", "4X Ø5 ↓8", "(30 ± 22, ±14)"],
        ["Drain", "Ø24 boss × 5 on -X end, Ø12 THRU", "Y 0, Z 26"]]
cols = [tx, tx + 150, tx + 590, tx + tw]
rt, rh = 215, 44
for i, h_ in enumerate(["ID", "Feature / size", "Location"]):
    text(cols[i] + 9, rt + 12, h_, 20, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if i % 2:
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(cols[ci] + 9, y + 12, v, 19)
for i in range(len(rows) + 2):
    line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Origin: centre of the flange underside (the open bottom); Z up,",
         "   X along the 190 length. Hollow part: one cavity open at Z 0.",
         "2. ↓ = depth from the face the hole starts on: boss faces at",
         "   Y ±58, pad top at Z 83. Hole bottoms are flat.",
         "3. Boss-hole angles are about the bearing axis, from +X toward",
         "   +Z as seen in the front view; same pattern on both sides.",
         "4. Bearing bores pass through boss, wall, cavity, wall, boss.",
         "5. Edges are sharp unless a radius is shown.",
         "6. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, rt + (len(rows) + 1) * rh + 32 + i * 31, note, 19)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Gearbox housing", 27, True)
text(90, 1590, "DRAWING: STC-CH07   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
text(1450, 1590, "Benchmark • hollow shell, 5 faces, paired bosses + bores, bolt patterns, pad + opening", 22, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_07.png")
print("drawing saved")
