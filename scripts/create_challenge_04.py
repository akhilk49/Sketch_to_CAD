"""Challenge 04: a fully dimensioned flanged bearing block that needs three views.

Builds the exact reference solid with CadQuery, checks it against independent
analytic volumes, exports it, writes the answer key and renders the drawing from
the same parameters, so drawing, key and reference cannot disagree.
"""
import json
import math
from pathlib import Path
import sys

import cadquery as cq
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------- parameters (mm)
K = {"base": {"x": 120.0, "y": 70.0, "z": 12.0, "corner_r": 10.0},
     "cbore_holes": {"positions": [[-45.0, -22.5], [45.0, -22.5], [-45.0, 22.5], [45.0, 22.5]],
                     "hole_d": 9.0, "cbore_d": 15.0, "cbore_depth": 6.0},
     "boss": {"d": 50.0, "top_z": 45.0, "base_fillet_r": 3.0, "top_chamfer": 1.0},
     "bore": {"d": 30.0, "seat_d": 40.0, "seat_depth": 8.0},
     "lube_hole": {"d": 6.0, "x": 0.0, "z": 30.0, "direction": "+Y wall into bore"}}
B, H, S, BO, L = K["base"], K["cbore_holes"], K["boss"], K["bore"], K["lube_hole"]
R_BOSS = S["d"] / 2


def build(with_lube=True, with_fillet=True, with_chamfer=True):
    body = cq.Workplane("XY").box(B["x"], B["y"], B["z"], centered=(True, True, False)).edges("|Z").fillet(B["corner_r"])
    body = body.union(cq.Workplane("XY").workplane(offset=B["z"]).circle(R_BOSS).extrude(S["top_z"] - B["z"]))
    if with_fillet:
        body = body.edges(cq.selectors.BoxSelector((-R_BOSS - 1, -R_BOSS - 1, B["z"] - .1), (R_BOSS + 1, R_BOSS + 1, B["z"] + .1))).fillet(S["base_fillet_r"])
    if with_chamfer:
        body = body.edges(cq.selectors.BoxSelector((-R_BOSS - 1, -R_BOSS - 1, S["top_z"] - .1), (R_BOSS + 1, R_BOSS + 1, S["top_z"] + .1))).chamfer(S["top_chamfer"])
    cut = cq.Workplane("XY").circle(BO["d"] / 2).extrude(S["top_z"])
    cut = cut.union(cq.Workplane("XY").workplane(offset=S["top_z"] - BO["seat_depth"]).circle(BO["seat_d"] / 2).extrude(BO["seat_depth"]))
    for x, y in H["positions"]:
        cut = cut.union(cq.Workplane("XY").center(x, y).circle(H["hole_d"] / 2).extrude(B["z"]))
        cut = cut.union(cq.Workplane("XY").workplane(offset=B["z"] - H["cbore_depth"]).center(x, y)
                        .circle(H["cbore_d"] / 2).extrude(H["cbore_depth"]))
    if with_lube:
        cut = cut.union(cq.Workplane("XZ", origin=(L["x"], 0, L["z"])).circle(L["d"] / 2).extrude(-(R_BOSS + 5)))
    return body.cut(cut).val()


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
bb = ref.BoundingBox()
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax),
                                              (-60, 60, -35, 35, 0, 45)))
# Independent analytic volume of everything except the lube hole (Pappus for the fillet and chamfer rings).
plate = (B["x"] * B["y"] - (4 - math.pi) * B["corner_r"] ** 2) * B["z"]
holes = 4 * math.pi * ((H["hole_d"] / 2) ** 2 * B["z"] + ((H["cbore_d"] / 2) ** 2 - (H["hole_d"] / 2) ** 2) * H["cbore_depth"])
boss = math.pi * R_BOSS ** 2 * (S["top_z"] - B["z"])
r = S["base_fillet_r"]
fillet = 2 * math.pi * (R_BOSS + r * (10 - 3 * math.pi) / (3 * (4 - math.pi))) * (1 - math.pi / 4) * r * r
c = S["top_chamfer"]
chamfer = 2 * math.pi * (R_BOSS - c / 3) * c * c / 2
bore = math.pi * (BO["d"] / 2) ** 2 * S["top_z"] + math.pi * ((BO["seat_d"] / 2) ** 2 - (BO["d"] / 2) ** 2) * BO["seat_depth"]
analytic_without_lube = plate - holes + boss + fillet - chamfer - bore
no_lube = build(with_lube=False).Volume(tol=1e-10)
assert abs(no_lube - analytic_without_lube) < 1e-6 * analytic_without_lube, (no_lube, analytic_without_lube)
lube_removed = no_lube - ref.Volume(tol=1e-10)
assert 0 < lube_removed < math.pi * (L["d"] / 2) ** 2 * (R_BOSS - BO["d"] / 2 + 1)

out = ROOT / "outputs/reference/challenge_04"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
reimported = cq.importers.importStep(str(out / "blank.step")).val()
assert reimported.isValid() and abs(reimported.Volume(tol=1e-10) - ref.Volume(tol=1e-10)) < 1e-6 * ref.Volume(tol=1e-10)
key = {"part": "Flanged bearing block (Challenge 04)", "units": "mm",
       "datum": "origin at the centre of the base underside; Z up", **K,
       "reference": {"bounds_mm": [[-60, 60], [-35, 35], [0, 45]], "volume_mm3": ref.Volume(tol=1e-10),
                     "analytic_volume_without_lube_hole_mm3": analytic_without_lube,
                     "lube_hole_volume_mm3": lube_removed}}
(ROOT / "examples/benchmarks/challenge_04_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {ref.Volume(tol=1e-10):.6f} mm3 (analytic w/o lube {analytic_without_lube:.6f}, lube {lube_removed:.4f})")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE, HATCH = "#172231", "#647184", "#2e5480", "#c7ced7"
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


def circle(cx, cy, r, width=3, fill=INK, dashed=False):
    if not dashed:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill, width=width)
        return
    for k in range(0, 360, 16):
        d.arc((cx - r, cy - r, cx + r, cy + r), k, k + 9, fill=fill, width=width)


def hline_dim(x1, x2, y, label, ext_from=None):
    if ext_from is not None:
        for x in (x1, x2):
            line([(x, ext_from), (x, y + (10 if y > ext_from else -10))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 6, label, 24, anchor="mb")


def vline_dim(y1, y2, x, label, ext_from=None, side="r"):
    if ext_from is not None:
        for y in (y1, y2):
            line([(ext_from, y), (x + (10 if x > ext_from else -10), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (10 if side == "r" else -10), (y1 + y2) / 2, label, 24, anchor="lm" if side == "r" else "rm")


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 04", 40, True)
text(90, 96, "Flanged bearing block — fully dimensioned, three views (top, section A-A, view B)", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)

# --- TOP VIEW
SC = 4.6
TX, TY = 430, 450
T = lambda x, y: (TX + x * SC, TY - y * SC)
text(110, 175, "TOP VIEW", 26, True)
x0, y0 = T(-60, 35)
x1, y1 = T(60, -35)
d.rounded_rectangle((x0, y0, x1, y1), radius=B["corner_r"] * SC, outline=INK, width=4)
cx, cy = T(0, 0)
circle(cx, cy, R_BOSS * SC, 4)
circle(cx, cy, (R_BOSS - c) * SC, 2)
circle(cx, cy, BO["seat_d"] / 2 * SC, 3)
circle(cx, cy, BO["d"] / 2 * SC, 3)
for x, y in H["positions"]:
    px, py = T(x, y)
    circle(px, py, H["cbore_d"] / 2 * SC, 3)
    circle(px, py, H["hole_d"] / 2 * SC, 3)
    line([(px - 46, py), (px + 46, py)], BLUE, 1)
    line([(px, py - 46), (px, py + 46)], BLUE, 1)
line([(cx - 150, cy), (cx + 150, cy)], BLUE, 1)
line([(cx, cy - 150), (cx, cy + 150)], BLUE, 1)
# lube hole, hidden in the top view
for yy in (L["d"] / 2, -L["d"] / 2):
    for k in range(0, 10):
        a, b = T(yy, BO["d"] / 2 + k * 1.1), T(yy, BO["d"] / 2 + k * 1.1 + 0.6)
        line([(T(L["x"] + yy, 0)[0], a[1]), (T(L["x"] + yy, 0)[0], b[1])], GRAY, 2)
# section line A-A along Y = 0
line([(x0 - 40, cy), (x0 - 10, cy)], BLUE, 4)
line([(x1 + 10, cy), (x1 + 40, cy)], BLUE, 4)
text(x0 - 42, cy - 30, "A", 26, True, BLUE)
text(x1 + 26, cy - 30, "A", 26, True, BLUE)
# view B arrow (looking from +Y)
head((cx, y0 - 14), math.pi / 2)
line([(cx, y0 - 60), (cx, y0 - 14)], BLUE, 3)
text(cx + 14, y0 - 50, "B", 26, True, BLUE)
hline_dim(x0, x1, y1 + 90, "120", ext_from=y1 + 4)
vline_dim(y0, y1, x1 + 150, "70", ext_from=x1 + 4)
hline_dim(T(-45, 0)[0], T(45, 0)[0], y1 + 45, "90", ext_from=T(0, -22.5)[1] + 10)
vline_dim(T(0, 22.5)[1], T(0, -22.5)[1], x1 + 85, "45", ext_from=T(45, 0)[0] + 10)
leader((x0 + 4, y0 + 10), (x0 - 20, y0 - 45), "4X R10", anchor="rm")
leader(T(-45 - 5.3, 22.5 + 5.3), (x0 + 120, y0 - 70), "4X Ø9 THRU, C'BORE Ø15 ↓6")
leader(T(-R_BOSS * .71, -R_BOSS * .71), (x0 + 40, y1 + 140), "Ø50 BOSS", anchor="rm")
text(110, 900, "Origin (0,0,0): centre of the base underside. +X right, +Y up (top view), +Z up.", 22, color=BLUE)

# --- SECTION A-A (Y = 0, looking toward +Y)
SX, SZ0 = 430, 1300
E = lambda x, z: (SX + x * SC, SZ0 - z * SC)
text(110, 960, "SECTION A-A  (Y = 0)", 26, True)


def section_half(sign):
    pts = [(-60, 0), (-15, 0), (-15, 37), (-20, 37), (-20, 45), (-24, 45), (-25, 44), (-25, 15)]
    for k in range(1, 12):
        a = math.radians(90 * k / 12)
        pts.append((-28 + 3 * math.cos(a), 15 - 3 * math.sin(a)))
    pts += [(-28, 12), (-60, 12)]
    return [E(sign * x, z) for x, z in pts]


mask = Image.new("L", im.size, 0)
for sign in (1, -1):
    ImageDraw.Draw(mask).polygon(section_half(sign), fill=255)
hatch = Image.new("RGB", im.size, "white")
hd = ImageDraw.Draw(hatch)
for x in range(-400, 1400, 20):
    hd.line((x, SZ0 + 60, x + 300, SZ0 - 240), fill=HATCH, width=2)
im.paste(hatch, (0, 0), mask)
d = ImageDraw.Draw(im)
for sign in (1, -1):
    pts = section_half(sign)
    line(pts + [pts[0]], width=3)
line([E(0, -2), E(0, 50)], BLUE, 1)
hline_dim(E(-60, 0)[0], E(60, 0)[0], SZ0 + 50, "120")
vline_dim(E(0, 45)[1], E(0, 0)[1], E(60, 0)[0] + 110, "45", ext_from=E(25, 0)[0] + 6)
vline_dim(E(0, 12)[1], E(0, 0)[1], E(60, 0)[0] + 40, "12", ext_from=E(60, 0)[0] + 4)
hline_dim(E(-25, 0)[0], E(25, 0)[0], E(0, 45)[1] - 90, "Ø50", ext_from=E(0, 44)[1] - 4)
hline_dim(E(-20, 0)[0], E(20, 0)[0], E(0, 45)[1] - 50, "Ø40 ↓8", ext_from=E(0, 45)[1] - 4)
hline_dim(E(-15, 0)[0], E(15, 0)[0], E(0, 20)[1], "Ø30 THRU")
leader(E(-24.5, 44.5), (E(-60, 0)[0] - 20, E(0, 52)[1]), "1 × 45°", anchor="rm")
leader(E(28 - 3 * .71, 15 - 3 * .71), (E(42, 0)[0], E(0, 26)[1]), "R3")

# --- VIEW B (from +Y, looking toward -Y): X runs right-to-left on screen
VX, VZ0 = 1110, 1300
V = lambda x, z: (VX - x * SC, VZ0 - z * SC)
text(860, 960, "VIEW B  (from +Y)", 26, True)
outline = [(-60, 0), (60, 0), (60, 12), (28, 12)]
for k in range(1, 12):
    a = math.radians(90 * k / 12)
    outline.append((28 - 3 * math.sin(a), 12 + 3 - 3 * math.cos(a)))
outline += [(25, 15), (25, 44), (24, 45), (-24, 45), (-25, 44), (-25, 15)]
for k in range(1, 12):
    a = math.radians(90 * k / 12)
    outline.append((-25 - 3 + 3 * math.cos(a), 15 - 3 * math.sin(a)))
outline += [(-28, 12), (-60, 12)]
pts = [V(x, z) for x, z in outline]
line(pts + [pts[0]], width=3)
line([V(-24, 44), V(24, 44)], INK, 2)
hx, hz = V(L["x"], L["z"])
circle(hx, hz, L["d"] / 2 * SC, 3)
line([(hx - 30, hz), (hx + 30, hz)], BLUE, 1)
line([(hx, hz - 30), (hx, hz + 30)], BLUE, 1)
vline_dim(hz, V(0, 0)[1], V(-60, 0)[0] + 50, "30", ext_from=hx + 20)
leader((hx + 10, hz - 10), (V(-40, 0)[0], V(0, 52)[1]), "Ø6 INTO BORE")

# --- feature schedule
tx, tw = 1420, 900
text(tx, 175, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 28, True)
rows = [["Base", "120 × 70 × 12, corners R10", "centred on origin"],
        ["C1–C4", "Ø9 THRU, c'bore Ø15 ↓6 (top)", "(±45, ±22.5)"],
        ["Boss", "Ø50, top at Z = 45", "on (0, 0)"],
        ["Fillet", "R3 where boss meets base", "Z = 12"],
        ["Chamfer", "1 × 45° on boss top outer edge", "Z = 45"],
        ["Bore", "Ø30 THRU (full height)", "on (0, 0)"],
        ["Seat", "Ø40 ↓8 from top, flat", "on (0, 0)"],
        ["Lube", "Ø6 from +Y face into bore", "X = 0, Z = 30"]]
cols = [tx, tx + 140, tx + 600, tx + tw]
rt, rh = 220, 58
for i, h_ in enumerate(["ID", "Feature / size", "Location"]):
    text(cols[i] + 12, rt + 17, h_, 23, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if i % 2:
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(cols[ci] + 12, y + 17, v, 22)
for i in range(len(rows) + 2):
    line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Counterbores, seat and chamfer are on the TOP side; depths go down from",
         "   the face they start on.",
         "2. The lube hole runs along Y from the boss's outer surface on the +Y side",
         "   until it breaks into the Ø30 bore (one wall only).",
         "3. Edges are sharp unless a fillet or chamfer is shown.",
         "4. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, rt + (len(rows) + 1) * rh + 40 + i * 36, note, 22)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Flanged bearing block", 27, True)
text(90, 1590, "DRAWING: STC-CH04   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
text(1450, 1590, "Benchmark • counterbores, boss, fillet, chamfer, stepped bore, cross hole", 24, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_04.png")
print("drawing saved")
