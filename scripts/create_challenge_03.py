"""Challenge 03: a fully dimensioned rocker lever with tangent arcs and a curved slot.

Writes the exact answer key (Geometry IR v5) and renders the drawing FROM that key,
so the drawing and the reference CAD cannot disagree.
"""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
from sketch_to_cad.ir import parse_spec  # noqa: E402
from sketch_to_cad import profile_geometry as pg  # noqa: E402

# ---------------------------------------------------------------- the part (mm)
HUB, END = (-50.0, 0.0), (50.0, 0.0)       # datum (0,0) midway between the two centres
R_HUB, R_END, THICK = 22.0, 12.0, 10.0
SLOT_R, SLOT_W, SLOT_DEG = 50.0, 6.0, 12.0  # slot centre-line radius about HUB, width, +/- angle

s = (R_HUB - R_END) / (END[0] - HUB[0])     # sin of the external tangent's tilt
n_top = (s, math.sqrt(1 - s * s))           # unit normal of the upper tangent line


def at(centre, radius, normal):
    return (centre[0] + radius * normal[0], centre[1] + radius * normal[1])


def polar(centre, radius, degrees):
    a = math.radians(degrees)
    return (centre[0] + radius * math.cos(a), centre[1] + radius * math.sin(a))


hub_top, end_top = at(HUB, R_HUB, n_top), at(END, R_END, n_top)
hub_bot, end_bot = (hub_top[0], -hub_top[1]), (end_top[0], -end_top[1])
L = lambda p: {"type": "line", "to": [p[0], p[1]]}
A = lambda p, r, d, large=False: {"type": "arc", "to": [p[0], p[1]], "radius_mm": r, "direction": d, "large_arc": large}

outer = {"kind": "path", "start": [end_bot[0], end_bot[1]], "segments": [
    A(end_top, R_END, "ccw"), L(hub_top), A(hub_bot, R_HUB, "ccw", True), L(end_bot)]}
half = SLOT_W / 2
slot = {"kind": "path", "start": list(polar(HUB, SLOT_R + half, -SLOT_DEG)), "segments": [
    A(polar(HUB, SLOT_R + half, SLOT_DEG), SLOT_R + half, "ccw"),
    A(polar(HUB, SLOT_R - half, SLOT_DEG), half, "ccw"),
    A(polar(HUB, SLOT_R - half, -SLOT_DEG), SLOT_R - half, "cw"),
    A(polar(HUB, SLOT_R + half, -SLOT_DEG), half, "ccw")]}
key = {"schema_version": "5", "units": "mm", "coordinate_system": "absolute_xyz",
       "body": {"operation": "extrude", "plane": "XY", "depth_mm": THICK, "profile": {"outer": outer, "inner": [
           {"kind": "circle", "center": [HUB[0], HUB[1]], "diameter_mm": 20.0},
           {"kind": "circle", "center": [END[0], END[1]], "diameter_mm": 8.0},
           slot]}},
       "features": [
           {"feature_id": "D1", "operation": "blind_hole", "face": "top_z", "x_mm": -50.0, "y_mm": 16.0, "diameter_mm": 4.0, "depth_mm": 5.0},
           {"feature_id": "D2", "operation": "blind_hole", "face": "top_z", "x_mm": -50.0, "y_mm": -16.0, "diameter_mm": 4.0, "depth_mm": 5.0},
           {"feature_id": "P1", "operation": "rectangular_recess", "face": "top_z", "x_mm": -20.0, "y_mm": 0.0,
            "width_mm": 16.0, "height_mm": 8.0, "depth_mm": 2.0}]}
spec = parse_spec(json.dumps(key))  # validates closure, tangency-free crossings and clearances
(ROOT / "examples/benchmarks/challenge_03_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE = "#172231", "#647184", "#2e5480"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=26, bold=False, color=INK, anchor=None):
    d.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    d.line(points, fill=fill, width=width)


def head(tip, direction):
    d.polygon([tip, (tip[0] - 13 * math.cos(direction - .32), tip[1] - 13 * math.sin(direction - .32)),
               (tip[0] - 13 * math.cos(direction + .32), tip[1] - 13 * math.sin(direction + .32))], fill=INK)


def arrow(a, b, both=True):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    if both:
        head(a, ang + math.pi)


SC, OX, OY = 7.0, 760, 470                  # px per mm; screen position of datum (0,0)
P = lambda x, y: (OX + x * SC, OY - y * SC)


def trace(segments, width=4, fill=INK):
    for seg in segments:
        steps = 2 if isinstance(seg, pg.Line) else max(12, int(seg.length * SC / 4))
        line([P(*seg.point(i / steps)) for i in range(steps + 1)], fill, width)


def centre_mark(c, r):
    x, y = P(*c)
    line([(x - r, y), (x + r, y)], BLUE, 1)
    line([(x, y - r), (x, y + r)], BLUE, 1)


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 03", 40, True)
text(90, 96, "Rocker lever — fully dimensioned test drawing with tangent arcs and a curved slot", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)
text(110, 175, "TOP VIEW  (looking down Z)", 26, True)

for loop in spec.resolved.loops:
    trace(loop.segments)
for f in spec.features:
    x, y = P(f.x_mm, f.y_mm)
    if f.operation == "rectangular_recess":
        w, h = f.width_mm * SC / 2, f.height_mm * SC / 2
        d.rectangle((x - w, y - h, x + w, y + h), outline=INK, width=3)
    else:
        r = f.diameter_mm * SC / 2
        d.ellipse((x - r, y - r, x + r, y + r), outline=INK, width=3)
        centre_mark((f.x_mm, f.y_mm), r + 8)
centre_mark(HUB, 120)
centre_mark(END, 70)
# slot centre-line arc and its radial limits
trace([pg.make_arc(polar(HUB, SLOT_R, -SLOT_DEG - 4), polar(HUB, SLOT_R, SLOT_DEG + 4), SLOT_R, True, False)], 1, BLUE)
for deg in (-SLOT_DEG, SLOT_DEG):
    line([P(*HUB), P(*polar(HUB, SLOT_R + 16, deg))], BLUE, 1)

# datum, labelled outside the slot with a leader
x0, y0 = P(0, 0)
line([(x0 - 14, y0), (x0 + 14, y0)], BLUE, 2)
line([(x0, y0 - 14), (x0, y0 + 14)], BLUE, 2)
line([(x0, y0), P(9, -29)], BLUE, 1)
text(P(9, -29)[0] + 6, P(9, -29)[1], "(0,0) datum", 22, color=BLUE, anchor="lm")

# centre distance (above) and overall reference length (below)
yd = P(0, -38)[1]
for c in (HUB, END):
    line([(P(*c)[0], P(*c)[1] + 12), (P(*c)[0], yd + 14)], GRAY, 1)
arrow((P(*HUB)[0], yd), (P(0, 0)[0], yd))
arrow((P(0, 0)[0], yd), (P(*END)[0], yd))
line([(x0, y0 + 14), (x0, yd + 14)], GRAY, 1)
text((P(*HUB)[0] + x0) / 2, yd - 8, "50", 28, anchor="mb")
text((P(*END)[0] + x0) / 2, yd - 8, "50", 28, anchor="mb")
yo = P(0, -52)[1]
for xx in (-72.0, 62.0):
    line([(P(xx, 0)[0], P(xx, -3)[1]), (P(xx, 0)[0], yo + 14)], GRAY, 1)
arrow((P(-72, 0)[0], yo), (P(62, 0)[0], yo))
text(P(-5, 0)[0], yo + 8, "134 (REF)", 26, color=GRAY, anchor="mt")

# radii, diameters and features (leaders)
def leader(p_mm, to_px, label, size=26, anchor="lm"):
    a = P(*p_mm)
    line([a, to_px], width=2)
    head(a, math.atan2(a[1] - to_px[1], a[0] - to_px[0]))
    text(to_px[0] + (8 if anchor == "lm" else -8), to_px[1], label, size, anchor=anchor)


leader(polar(HUB, R_HUB, 135), P(-90, 28), "R22", anchor="rm")
leader(polar(END, R_END, 45), P(70, 26), "R12")
leader(polar(HUB, 10, 225), P(-86, -30), "Ø20 THRU")
leader(polar(END, 4, -60), P(66, -26), "Ø8 THRU")
leader(polar(HUB, SLOT_R + half, 9), P(14, 34), "SLOT 6 WIDE, FULL R ENDS", 22)
text(P(14, 34)[0] + 8, P(14, 34)[1] + 28, "R50 C/L, THRU", 22, anchor="lm")
leader((-50, 18), P(-38, 34), "2X Ø4 ↓5", 24)
leader((-20, -4), P(-30, -30), "16 × 8 ↓2", 24, anchor="rm")
ax, ay = P(*HUB)
rr = (SLOT_R + 14) * SC
d.arc((ax - rr, ay - rr, ax + rr, ay + rr), -SLOT_DEG, SLOT_DEG, fill=INK, width=2)
head(P(*polar(HUB, SLOT_R + 14, SLOT_DEG)), math.radians(90 + SLOT_DEG) + math.pi)
head(P(*polar(HUB, SLOT_R + 14, -SLOT_DEG)), math.radians(-90 - SLOT_DEG) + math.pi)
text(P(*polar(HUB, SLOT_R + 17, 0))[0], P(*polar(HUB, SLOT_R + 17, 0))[1], "24°", 26, anchor="lm")
text(110, 905, "Straight sides are TANGENT to R22 and R12. +X right, +Y up; all centres measured from (0,0).", 24, color=BLUE)

# side view (thickness)
text(110, 975, "SIDE VIEW", 26, True)
sx0, sy0, sh = P(-72, 0)[0], 1035, THICK * SC
d.rectangle((sx0, sy0, P(62, 0)[0], sy0 + sh), outline=INK, width=4)
for xx in (-60.0, -40.0, 46.0, 54.0):        # hidden edges of the bore and hole
    for yy in range(int(sy0), int(sy0 + sh), 14):
        line([(P(xx, 0)[0], yy), (P(xx, 0)[0], min(yy + 8, sy0 + sh))], GRAY, 2)
arrow((P(62, 0)[0] + 40, sy0), (P(62, 0)[0] + 40, sy0 + sh))
text(P(62, 0)[0] + 56, sy0 + sh / 2, "10", 28, anchor="lm")

# feature schedule
tx, tw = 1420, 900
text(tx, 175, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 28, True)
text(tx, 220, "Plate 10 thick. Outline: R22 hub at (-50,0), R12 end at (+50,0),", 24)
text(tx, 254, "straight sides tangent to both arcs.", 24)
cols = [tx, tx + 60, tx + 420, tx + 610, tx + 740, tx + tw]
rows = [["B", "Bore Ø20", "(-50, 0)", "THRU", "Open"],
        ["H", "Hole Ø8", "(+50, 0)", "THRU", "Open"],
        ["S", "Curved slot, 6 wide", "C/L R50 about", "THRU", "Full R"],
        ["", "  from -12° to +12°", "(-50, 0)", "", "ends"],
        ["D1", "Blind hole Ø4", "(-50, +16)", "5", "Flat"],
        ["D2", "Blind hole Ø4", "(-50, -16)", "5", "Flat"],
        ["P1", "Recess 16 × 8", "(-20, 0)", "2", "Flat, sq."]]
heads = ["ID", "Feature / size", "Centre (X, Y)", "Depth", "End"]
rt, rh = 300, 62
for i, h in enumerate(heads):
    text(cols[i] + 12, rt + 18, h, 23, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if row[0] in ("B", "S", "D2"):
        d.rectangle((tx, y, tx + tw, y + rh * (2 if row[0] == "S" else 1)), fill="#f2f5f8")
    for c, v in enumerate(row):
        text(cols[c] + 12, y + 18, v, 23)
for i in range(len(rows) + 2):
    if i != 4:
        line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Slot angles are measured about the hub centre (-50, 0) from +X.",
         "2. Blind holes and recess start on the TOP face (Z = 10); depths go down.",
         "3. No fillets or chamfers on edges unless shown.",
         "4. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, 840 + i * 40, note, 24)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Rocker lever", 27, True)
text(90, 1590, "DRAWING: STC-CH03   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
text(1450, 1590, "Benchmark • tangent profile, curved slot, 2 bores, 3 top-face cuts", 24, color=GRAY)
out = ROOT / "examples/drawings/challenge_03.png"
im.save(out)
print(out)
