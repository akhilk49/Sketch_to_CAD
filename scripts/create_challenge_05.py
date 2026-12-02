"""Challenge 05: a ribbed L-bracket with features on several faces (three views).

Builds the exact reference with CadQuery, checks it against an independent analytic
volume, exports it, writes the answer key and renders the drawing from the same
parameters.
"""
import json
import math
from pathlib import Path

import cadquery as cq
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- parameters (mm)
W = 100.0                                   # X width
BASE = {"y0": -40.0, "y1": 40.0, "t": 10.0, "front_corner_r": 8.0}
UP = {"y0": 30.0, "y1": 40.0, "top_z": 70.0, "top_corner_r": 10.0}
BEND_R = 6.0
GUSSET = {"x_faces": [[-48.0, -40.0], [40.0, 48.0]], "y_toe": -10.0, "z_top": 50.0}  # triangle legs 40 x 40
SLOTS = {"centres": [[-20.0, -15.0], [20.0, -15.0]], "length": 24.0, "width": 10.0}   # along X, through base
BORE = {"d": 32.0, "x": 0.0, "z": 45.0}
BOLTS = {"d": 6.0, "pcd": 48.0, "angles_deg": [45.0, 135.0, 225.0, 315.0]}            # about the bore centre
T = BASE["t"]


def bolt_points():
    return [(BORE["x"] + BOLTS["pcd"] / 2 * math.cos(math.radians(a)),
             BORE["z"] + BOLTS["pcd"] / 2 * math.sin(math.radians(a))) for a in BOLTS["angles_deg"]]


def build():
    base = cq.Workplane("XY").box(W, BASE["y1"] - BASE["y0"], T, centered=(True, False, False)).translate((0, BASE["y0"], 0))
    base = base.edges(cq.selectors.BoxSelector((-W, BASE["y0"] - 1, -1), (W, BASE["y0"] + 1, T + 1))).edges("|Z").fillet(BASE["front_corner_r"])
    up = cq.Workplane("XY").box(W, UP["y1"] - UP["y0"], UP["top_z"], centered=(True, False, False)).translate((0, UP["y0"], 0))
    up = up.edges(cq.selectors.BoxSelector((-W, UP["y0"] - 1, UP["top_z"] - 1), (W, UP["y1"] + 1, UP["top_z"] + 1))).edges("|Y").fillet(UP["top_corner_r"])
    body = base.union(up)
    body = body.edges(cq.selectors.BoxSelector((-W, UP["y0"] - .1, T - .1), (W, UP["y0"] + .1, T + .1))).fillet(BEND_R)
    # The drawing gives the bend fillet only between the ribs: keep the corner sharp in the
    # strips outboard of them (|X| 48..50). That box holds only fillet material and air.
    for sx in (-1, 1):
        strip = cq.Workplane("XY").box(W / 2 - GUSSET["x_faces"][1][1], BEND_R, BEND_R, centered=False)
        body = body.cut(strip.translate((GUSSET["x_faces"][1][1] if sx > 0 else -W / 2, UP["y0"] - BEND_R, T)))
    for x0, x1 in GUSSET["x_faces"]:
        rib = cq.Workplane("YZ", origin=(x0, 0, 0)).polyline([(UP["y0"], T), (GUSSET["y_toe"], T), (UP["y0"], GUSSET["z_top"])]).close().extrude(x1 - x0)
        body = body.union(rib)
    cut = None
    for x, y in SLOTS["centres"]:
        s = cq.Workplane("XY").center(x, y).slot2D(SLOTS["length"], SLOTS["width"]).extrude(T)
        cut = s if cut is None else cut.union(s)
    holes = cq.Workplane("XZ", origin=(0, UP["y0"] - 1, 0)).center(BORE["x"], BORE["z"]).circle(BORE["d"] / 2).extrude(-(UP["y1"] - UP["y0"] + 2))
    for x, z in bolt_points():
        holes = holes.union(cq.Workplane("XZ", origin=(0, UP["y0"] - 1, 0)).center(x, z).circle(BOLTS["d"] / 2).extrude(-(UP["y1"] - UP["y0"] + 2)))
    return body.cut(cut).cut(holes).val()


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
bb = ref.BoundingBox()
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax), (-50, 50, -40, 40, 0, 70)))
corner = lambda r: (1 - math.pi / 4) * r * r
slot_area = SLOTS["width"] * (SLOTS["length"] - SLOTS["width"]) + math.pi * (SLOTS["width"] / 2) ** 2
gusset_w = sum(x1 - x0 for x0, x1 in GUSSET["x_faces"])
analytic = (W * (BASE["y1"] - BASE["y0"]) * T - 2 * corner(BASE["front_corner_r"]) * T - 2 * slot_area * T
            + W * (UP["y1"] - UP["y0"]) * (UP["top_z"] - T) - 2 * corner(UP["top_corner_r"]) * (UP["y1"] - UP["y0"])
            - (math.pi * (BORE["d"] / 2) ** 2 + 4 * math.pi * (BOLTS["d"] / 2) ** 2) * (UP["y1"] - UP["y0"])
            + corner(BEND_R) * (GUSSET["x_faces"][1][0] - GUSSET["x_faces"][0][1])   # between the ribs only
            + gusset_w * 0.5 * (UP["y0"] - GUSSET["y_toe"]) * (GUSSET["z_top"] - T))
volume = ref.Volume(tol=1e-10)
assert abs(volume - analytic) < 1e-6 * analytic, (volume, analytic)
out = ROOT / "outputs/reference/challenge_05"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
key = {"part": "Ribbed L-bracket (Challenge 05)", "units": "mm",
       "datum": "origin at the centre-line (X=0) of the base underside, Y=0 at mid-depth; Z up",
       "width_x": W, "base": BASE, "upright": UP, "bend_fillet_r": BEND_R, "gussets": GUSSET, "slots": SLOTS,
       "bore": BORE, "bolt_holes": BOLTS,
       "reference": {"bounds_mm": [[-50, 50], [-40, 40], [0, 70]], "volume_mm3": volume, "analytic_volume_mm3": analytic}}
(ROOT / "examples/benchmarks/challenge_05_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.6f} mm3 (analytic {analytic:.6f})")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE = "#172231", "#647184", "#2e5480"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=24, bold=False, color=INK, anchor=None):
    d.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    d.line(points, fill=fill, width=width)


def head(tip, direction):
    d.polygon([tip, (tip[0] - 12 * math.cos(direction - .32), tip[1] - 12 * math.sin(direction - .32)),
               (tip[0] - 12 * math.cos(direction + .32), tip[1] - 12 * math.sin(direction + .32))], fill=INK)


def arrow(a, b):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    head(a, ang + math.pi)


def leader(a, b, label, size=22, anchor="lm"):
    line([a, b], width=2)
    head(a, math.atan2(a[1] - b[1], a[0] - b[0]))
    text(b[0] + (6 if anchor == "lm" else -6), b[1], label, size, anchor=anchor)


def circle(cx, cy, r, width=3, fill=INK):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill, width=width)


def hdim(x1, x2, y, label, ext=None):
    if ext is not None:
        for x in (x1, x2):
            line([(x, ext), (x, y + (10 if y > ext else -10))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 6, label, 24, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (10 if x > ext else -10), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (10 if side == "r" else -10), (y1 + y2) / 2, label, 24, anchor="lm" if side == "r" else "rm")


def arc_poly(cx, cy, r, a0, a1, n=16):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


SC = 4.2
text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 05", 40, True)
text(90, 96, "Ribbed L-bracket — fully dimensioned, three views (front, right side, top)", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)

# --- FRONT VIEW (from -Y): X right, Z up
FX, FZ = 400, 600
F = lambda x, z: (FX + x * SC, FZ - z * SC)
text(110, 175, "FRONT VIEW  (from -Y)", 26, True)
r = UP["top_corner_r"]
outline = [(-50, 0), (50, 0), (50, UP["top_z"] - r)] + arc_poly(50 - r, UP["top_z"] - r, r, 0, 90) + \
          arc_poly(-50 + r, UP["top_z"] - r, r, 90, 180) + [(-50, 0)]
line([F(x, z) for x, z in outline], width=4)
line([F(-50, T), F(50, T)], width=2)                       # base top edge seen in front of the wall
line([F(-40, T + BEND_R), F(40, T + BEND_R)], GRAY, 1)      # bend fillet tangent edge
for x0, x1 in GUSSET["x_faces"]:
    line([F(x0, T), F(x0, GUSSET["z_top"]), F(x1, GUSSET["z_top"]), F(x1, T)], width=3)
bx, bz = F(BORE["x"], BORE["z"])
circle(bx, bz, BORE["d"] / 2 * SC, 3)
circle(bx, bz, BOLTS["pcd"] / 2 * SC, 1, BLUE)
for x, z in bolt_points():
    px, pz = F(x, z)
    circle(px, pz, BOLTS["d"] / 2 * SC, 3)
line([(bx - 130, bz), (bx + 130, bz)], BLUE, 1)
line([(bx, bz - 130), (bx, bz + 130)], BLUE, 1)
hdim(F(-50, 0)[0], F(50, 0)[0], F(0, 0)[1] + 60, "100", ext=F(0, 0)[1] + 4)
vdim(F(0, UP["top_z"])[1], F(0, 0)[1], F(-50, 0)[0] - 70, "70", ext=F(-50, 0)[0] - 4, side="l")
vdim(F(0, BORE["z"])[1], F(0, 0)[1], F(-50, 0)[0] - 25, "45", ext=bx - 40, side="l")
hdim(F(40, 0)[0], F(48, 0)[0], F(0, GUSSET["z_top"])[1] - 26, "8", ext=F(0, GUSSET["z_top"])[1] - 4)
hdim(F(-40, 0)[0], F(40, 0)[0], F(0, 18)[1], "80")
leader((bx + BORE["d"] / 2 * SC * .94, bz + BORE["d"] / 2 * SC * .34), (F(60, 30)[0], F(0, 30)[1]), "Ø32 THRU")
bp = F(*bolt_points()[1])
leader((bp[0] - 8, bp[1] - 8), (F(-40, 82)[0], F(0, 82)[1]), "4X Ø6 THRU, EQ SP ON PCD 48, START 45°")
leader(F(50 - r * (1 - .71), UP["top_z"] - r * (1 - .71)), (F(58, 66)[0], F(0, 66)[1]), "2X R10")

# --- RIGHT SIDE VIEW (from +X): Y right, Z up
SX0, SZ0 = 1080, 600
Sv = lambda y, z: (SX0 + y * SC, SZ0 - z * SC)
text(830, 175, "RIGHT SIDE VIEW  (from +X)", 26, True)
prof = [(-40, 0), (40, 0), (40, UP["top_z"]), (30, UP["top_z"]), (30, T + BEND_R)] + \
       arc_poly(30 - BEND_R, T + BEND_R, BEND_R, 0, 90)[::-1][::-1] + [(-40, T)]
# bend fillet: centre (24, 16), from (30,16) down to (24,10)
fil = [(24 + BEND_R * math.cos(math.radians(a)), 16 - BEND_R * math.sin(math.radians(a))) for a in range(0, 91, 6)]
prof = [(-40, 0), (40, 0), (40, UP["top_z"]), (30, UP["top_z"])] + fil + [(-40, T)]
line([Sv(y, z) for y, z in prof] + [Sv(-40, 0)], width=4)
line([Sv(GUSSET["y_toe"], T), Sv(UP["y0"], GUSSET["z_top"])], width=3)   # gusset hypotenuse (rib nearest the viewer)
hdim(Sv(-40, 0)[0], Sv(40, 0)[0], Sv(0, 0)[1] + 60, "80", ext=Sv(0, 0)[1] + 4)
hdim(Sv(30, 0)[0], Sv(40, 0)[0], Sv(0, UP["top_z"])[1] - 26, "10", ext=Sv(0, UP["top_z"])[1] - 4)
hdim(Sv(GUSSET["y_toe"], 0)[0], Sv(30, 0)[0], Sv(0, 0)[1] + 25, "40", ext=Sv(0, T)[1] + 4)
vdim(Sv(0, GUSSET["z_top"])[1], Sv(0, T)[1], Sv(40, 0)[0] + 40, "40", ext=Sv(30, 0)[0] + 4)
vdim(Sv(0, T)[1], Sv(0, 0)[1], Sv(-40, 0)[0] - 25, "10", ext=Sv(-40, 0)[0] - 4, side="l")
leader(Sv(24 + BEND_R * .71, 16 - BEND_R * .71), (Sv(-30, 30)[0], Sv(0, 30)[1]), "R6", anchor="rm")
text(SX0 - 170, 700, "R6 bend runs the full width between the ribs.", 22, color=BLUE)
text(SX0 - 170, 735, "Ribs: 8 thick, triangle legs 40 (Y) × 40 (Z).", 22, color=BLUE)

# --- TOP VIEW (looking down -Z): X right, Y up
TX0, TY0 = 400, 1170
Tv = lambda x, y: (TX0 + x * SC, TY0 - y * SC)
text(110, 930, "TOP VIEW", 26, True)
fr = BASE["front_corner_r"]
top = [(50, 40), (-50, 40), (-50, -40 + fr)] + arc_poly(-50 + fr, -40 + fr, fr, 180, 270) + \
      arc_poly(50 - fr, -40 + fr, fr, 270, 360) + [(50, 40)]
line([Tv(x, -y) if False else Tv(x, y) for x, y in [(p[0], p[1]) for p in top]], width=4)
line([Tv(-50, 30), Tv(50, 30)], width=3)                   # upright front face
line([Tv(-40, 24), Tv(40, 24)], GRAY, 1)                   # bend fillet tangent edge
for x0, x1 in GUSSET["x_faces"]:
    d.rectangle((Tv(x0, 30)[0], Tv(x0, 30)[1], Tv(x1, GUSSET["y_toe"])[0], Tv(x1, GUSSET["y_toe"])[1]), outline=INK, width=3)
for x, y in SLOTS["centres"]:
    half = (SLOTS["length"] - SLOTS["width"]) / 2
    rr = SLOTS["width"] / 2
    pts = [(x - half, y + rr), (x + half, y + rr)] + arc_poly(x + half, y, rr, 90, -90) + [(x - half, y - rr)] + arc_poly(x - half, y, rr, 270, 90)
    line([Tv(px, py) for px, py in pts], width=3)
    cx, cy = Tv(x, y)
    line([(cx - 70, cy), (cx + 70, cy)], BLUE, 1)
    line([(cx, cy - 30), (cx, cy + 30)], BLUE, 1)
hdim(Tv(-20, 0)[0], Tv(20, 0)[0], Tv(0, -40)[1] + 45, "40", ext=Tv(0, -15)[1] + 30)
vdim(Tv(0, -15)[1], Tv(0, -40)[1], Tv(50, 0)[0] + 40, "25", ext=Tv(26, 0)[0] + 10)
vdim(Tv(0, 40)[1], Tv(0, -40)[1], Tv(50, 0)[0] + 95, "80", ext=Tv(50, 0)[0] + 4)
leader(Tv(-20 - 7, -15 + 5), (Tv(-30, 46)[0], Tv(0, 46)[1]), "2X SLOT 10 WIDE × 24 LONG, THRU", anchor="lm")
leader(Tv(-50 + fr * .29, -40 + fr * .29), (Tv(-60, -46)[0], Tv(0, -46)[1]), "2X R8", anchor="rm")
text(110, 1440, "Origin: X = 0 on the centre-line, Y = 0 at mid-depth of the base, Z = 0 on the underside.", 22, color=BLUE)

# --- feature schedule
tx, tw = 1420, 900
text(tx, 175, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 28, True)
rows = [["Base", "100 × 80 × 10, front corners R8", "Y -40..40, Z 0..10"],
        ["Upright", "100 wide × 10 thick, top Z = 70", "Y 30..40"],
        ["", "top corners R10", ""],
        ["Bend", "R6 fillet, base top to upright front", "between ribs"],
        ["Ribs", "2X triangle 40 × 40, 8 thick", "X ±40..±48"],
        ["Slots", "2X 10 wide × 24 long, THRU base", "(±20, -15)"],
        ["Bore", "Ø32 THRU upright (along Y)", "X 0, Z 45"],
        ["Bolts", "4X Ø6 THRU upright, PCD 48", "45°,135°,225°,315°"]]
cols = [tx, tx + 125, tx + 610, tx + tw]
rt, rh = 220, 56
for i, h_ in enumerate(["ID", "Feature / size", "Location"]):
    text(cols[i] + 12, rt + 16, h_, 23, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if row[0] in ("Base", "Bend", "Slots", "Bolts"):
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(cols[ci] + 12, y + 16, v, 22)
for i in range(len(rows) + 2):
    if i != 3:
        line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Bolt-hole angles are measured about the bore centre from +X, in the",
         "   front view (X right, Z up).",
         "2. Bore and bolt holes go straight through the 10 mm upright along Y.",
         "3. Slot length is overall (end to end), slots run along X.",
         "4. Edges are sharp unless a radius is shown.",
         "5. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, rt + (len(rows) + 1) * rh + 40 + i * 36, note, 22)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Ribbed L-bracket", 27, True)
text(90, 1590, "DRAWING: STC-CH05   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
text(1450, 1590, "Benchmark • L-section, bend fillet, ribs, slots, bore + bolt circle on a vertical face", 24, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_05.png")
print("drawing saved")
