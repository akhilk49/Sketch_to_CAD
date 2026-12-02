"""Challenge 08: a slim phone body, fully dimensioned for CAD.

Values come from three sources and the drawing marks each one:
  sheet    - read directly from the founder's third-party reference sheet (length 156.18,
             thickness 5.64, button protrusion 0.45, flat-area start 2.58);
  derived  - computed from that sheet (width 74.71 = 69.55 active area + 2 x 2.58);
  assumed* - design assumptions where the sheet gives no value (corner radius, edge
             radii profile, button positions/sizes, camera plateau and lens).
It is NOT a manufacturer drawing and carries no brand name or logo. Glass, display,
flush camera control and internal parts are not modelled: one solid body.

Builds the exact reference with CadQuery, checks it against an independent analytic
volume (Pappus for the edge rounds), exports it, writes the answer key and renders
the drawing. The edge-profile detail is sliced from the reference solid.
"""
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- parameters (mm)
BODY = {"width": 74.71, "length": 156.18, "thickness": 5.64, "corner_r": 12.0}       # width derived; corner_r assumed
EDGE = {"front_r": 2.58, "back_r": 0.8}        # front: sheet "flat area starts 2.58 in" read as a circular round (assumed profile); back assumed
BTN = {"protrusion": 0.45, "height": 1.6}       # protrusion from the sheet; height assumed
BTN_Z = EDGE["front_r"] + (BODY["thickness"] - EDGE["front_r"] - EDGE["back_r"]) / 2      # middle of the flat side band (assumed)
BUTTONS = [  # centre measured from the TOP end; lengths assumed
    {"name": "Action", "side": -1, "from_top": 30.0, "length": 7.0},
    {"name": "Volume +", "side": -1, "from_top": 44.0, "length": 9.0},
    {"name": "Volume -", "side": -1, "from_top": 56.0, "length": 9.0},
    {"name": "Side", "side": 1, "from_top": 50.0, "length": 17.0}]
PLATEAU = {"w": 64.0, "l": 24.0, "corner_r": 8.0, "h": 2.0, "from_top": 4.0}               # on the back, centred in X (assumed)
LENS = {"d": 16.0, "h": 0.8, "x": -21.0}                                                   # on the plateau, plateau mid-height in Y (assumed)
W2, L2, T = BODY["width"] / 2, BODY["length"] / 2, BODY["thickness"]
PL_Y = L2 - PLATEAU["from_top"] - PLATEAU["l"] / 2


def button_y(b):
    return L2 - b["from_top"]


def build():
    body = (cq.Workplane("XY").box(BODY["width"], BODY["length"], T, centered=(True, True, False))
            .edges("|Z").fillet(BODY["corner_r"]))
    body = body.faces("<Z").edges().fillet(EDGE["front_r"]).faces(">Z").edges().fillet(EDGE["back_r"])
    for b in BUTTONS:
        x0 = b["side"] * W2 if b["side"] > 0 else -W2 - BTN["protrusion"]
        bump = (cq.Workplane("YZ", origin=(x0, 0, 0)).center(button_y(b), BTN_Z)
                .slot2D(b["length"], BTN["height"]).extrude(BTN["protrusion"]))
        body = body.union(bump)
    plateau = (cq.Workplane("XY").box(PLATEAU["w"], PLATEAU["l"], PLATEAU["h"], centered=(True, True, False))
               .edges("|Z").fillet(PLATEAU["corner_r"]).translate((0, PL_Y, T)))
    lens = cq.Workplane("XY", origin=(LENS["x"], PL_Y, T + PLATEAU["h"])).circle(LENS["d"] / 2).extrude(LENS["h"])
    return body.union(plateau).union(lens).val()


def rr_area(w, l, r):
    return w * l - (4 - math.pi) * r * r


def edge_round_volume(r):
    """Material removed by a constant-radius round along the whole outline (straights + 4 quarter-turns)."""
    a = (1 - math.pi / 4) * r * r
    xbar = r * (10 - 3 * math.pi) / (3 * (4 - math.pi))          # spandrel centroid, inward from the wall
    R = BODY["corner_r"]
    path = 2 * (BODY["width"] - 2 * R) + 2 * (BODY["length"] - 2 * R) + 2 * math.pi * (R - xbar)
    return a * path


def analytic_volume():
    v = rr_area(BODY["width"], BODY["length"], BODY["corner_r"]) * T
    v -= edge_round_volume(EDGE["front_r"]) + edge_round_volume(EDGE["back_r"])
    slot = lambda length: BTN["height"] * (length - BTN["height"]) + math.pi * (BTN["height"] / 2) ** 2
    v += sum(slot(b["length"]) for b in BUTTONS) * BTN["protrusion"]
    v += rr_area(PLATEAU["w"], PLATEAU["l"], PLATEAU["corner_r"]) * PLATEAU["h"]
    v += math.pi * (LENS["d"] / 2) ** 2 * LENS["h"]
    return v


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
bb = ref.BoundingBox()
ZMAX = T + PLATEAU["h"] + LENS["h"]
XB = W2 + BTN["protrusion"]
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax), (-XB, XB, -L2, L2, 0, ZMAX))), bb.__dict__
volume, analytic = ref.Volume(tol=1e-10), analytic_volume()
assert abs(volume - analytic) < 1e-6 * analytic, (volume, analytic)
out = ROOT / "outputs/reference/challenge_08"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.005, angularTolerance=0.1, relative=False)
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
key = {"part": "Slim phone body (Challenge 08)", "units": "mm",
       "datum": "origin at the centre of the display face (Z = 0); Z toward the back; +Y toward the top end",
       "sources": {"sheet": ["length 156.18", "thickness 5.64", "button protrusion 0.45", "flat area starts 2.58 in from the exterior"],
                   "derived": ["width 74.71 = 69.55 display active area + 2 x 2.58"],
                   "assumed": ["corner R12", "front round R2.58 (circular profile)", "back round R0.8", "button heights/lengths/positions",
                               "camera plateau and lens"]},
       "body": BODY, "edge_rounds": EDGE, "button_section": {**BTN, "centre_z": BTN_Z}, "buttons": BUTTONS,
       "plateau": {**PLATEAU, "centre_y": PL_Y}, "lens": {**LENS, "centre_y": PL_Y},
       "reference": {"bounds_mm": [[-XB, XB], [-L2, L2], [0, ZMAX]], "volume_mm3": volume, "analytic_volume_mm3": analytic}}
(ROOT / "examples/benchmarks/challenge_08_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.6f} mm3 (analytic {analytic:.6f}); bounds X ±{XB:.3f}, Y ±{L2:.2f}, Z 0..{ZMAX:.2f}")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE, HATCH, RED = "#172231", "#647184", "#2e5480", "#9aa6b6", "#9b2c2c"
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


def arc_poly(cx, cy, r, a0, a1, n=14):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def rrect(w, l, r, x=0.0, y=0.0):
    a, b = w / 2 - r, l / 2 - r
    pts = (arc_poly(x + a, y + b, r, 0, 90) + arc_poly(x - a, y + b, r, 90, 180)
           + arc_poly(x - a, y - b, r, 180, 270) + arc_poly(x + a, y - b, r, 270, 360))
    return pts + pts[:1]


def centre_mark(cx, cy, r):
    line([(cx - r, cy), (cx + r, cy)], BLUE, 1)
    line([(cx, cy - r), (cx, cy + r)], BLUE, 1)


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 08", 40, True)
text(90, 96, "Slim phone body — fully dimensioned single solid: back view, both side views, edge-profile section", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)
S = 6.0
TOPY = 262                                   # pixel row of the top end (Y = +L2) in all three long views
yv = lambda y: TOPY + (L2 - y) * S

# ===== BACK VIEW (from +Z, looking at the back): X to the LEFT, Y up (mirror of the display side)
BX = 380
B = lambda x, y: (BX - x * S, yv(y))
text(110, 175, "BACK VIEW  (from +Z)", 24, True)
line([B(*p) for p in rrect(BODY["width"], BODY["length"], BODY["corner_r"])], width=4)
line([B(*p) for p in rrect(BODY["width"] - 2 * EDGE["back_r"], BODY["length"] - 2 * EDGE["back_r"], BODY["corner_r"] - EDGE["back_r"])], GRAY, 1)
line([B(*p) for p in rrect(PLATEAU["w"], PLATEAU["l"], PLATEAU["corner_r"], 0, PL_Y)], width=3)
lcx, lcy = B(LENS["x"], PL_Y)
circle(lcx, lcy, LENS["d"] / 2 * S, 3)
centre_mark(lcx, lcy, LENS["d"] / 2 * S + 14)
for b in BUTTONS:
    x_out = b["side"] * (W2 + BTN["protrusion"])
    y0, y1 = button_y(b) - b["length"] / 2, button_y(b) + b["length"] / 2
    line([B(b["side"] * W2, y0), B(x_out, y0), B(x_out, y1), B(b["side"] * W2, y1)], width=2)
line([B(0, -L2 - 4), B(0, L2 + 4)], BLUE, 1)
hdim(B(W2, 0)[0], B(-W2, 0)[0], yv(-L2) + 40, "74.71†", ext=yv(-L2 + BODY["corner_r"]))
hdim(B(XB, 0)[0], B(-XB, 0)[0], yv(-L2) + 78, "75.61 over buttons", ext=yv(button_y(BUTTONS[3])))
vdim(yv(L2), yv(-L2), B(XB, 0)[0] - 40, "156.18", ext=B(W2 - BODY["corner_r"], 0)[0], side="l")
hdim(B(PLATEAU["w"] / 2, 0)[0], B(-PLATEAU["w"] / 2, 0)[0], yv(L2) - 26, "64*", ext=yv(PL_Y + PLATEAU["l"] / 2))
vdim(yv(L2), yv(L2 - PLATEAU["from_top"]), B(-XB, 0)[0] + 28, "4*", ext=B(-PLATEAU["w"] / 2 + 8, 0)[0])
vdim(yv(PL_Y + PLATEAU["l"] / 2), yv(PL_Y - PLATEAU["l"] / 2), B(-XB, 0)[0] + 28, "24*", ext=B(-PLATEAU["w"] / 2, 0)[0] + 2)
hdim(B(0, 0)[0], B(LENS["x"], 0)[0], yv(PL_Y - PLATEAU["l"] / 2) + 40, "21*", ext=yv(PL_Y))
leader((lcx - LENS["d"] / 2 * S * .71, lcy + LENS["d"] / 2 * S * .71), (B(30, 0)[0], yv(30)), "LENS RING Ø16* × 0.8* HIGH,", size=18)
text(B(30, 0)[0] + 6, yv(30) + 24, "centred on the plateau", 18, anchor="lm")
leader(B(PLATEAU["w"] / 2 - 2.3, PL_Y - PLATEAU["l"] / 2 + 2.3), (B(30, 0)[0], yv(14)), "CAMERA PLATEAU 64* × 24*,", size=18)
text(B(30, 0)[0] + 6, yv(14) + 24, "4X R8*, 2.0* HIGH", 18, anchor="lm")
leader(B(-W2 + BODY["corner_r"] * .29, -L2 + BODY["corner_r"] * .29), (B(-10, 0)[0], yv(-62)), "4X R12* (outline corners)", anchor="rm")
text(BX, yv(-24), "+X is to the LEFT", 18, color=BLUE, anchor="mm")
text(BX, yv(-30), "in this back view", 18, color=BLUE, anchor="mm")

# ===== SIDE VIEWS: Y up; Z horizontal
SVS = S


def side_view(cx, sign, title, side):
    """sign=+1: Z grows to the right (view from -X); sign=-1: Z grows to the left (view from +X)."""
    Z = lambda z: cx + sign * (z - T / 2) * SVS
    text(cx, 158, title, 21, True, anchor="mm")
    rf, rb = EDGE["front_r"], EDGE["back_r"]
    line([(Z(0), yv(L2 - rf)), (Z(0), yv(-L2 + rf))], width=4)
    line([(Z(T), yv(L2 - rb)), (Z(T), yv(-L2 + rb))], width=4)
    line([(Z(rf), yv(L2)), (Z(T - rb), yv(L2))], width=4)
    line([(Z(rf), yv(-L2)), (Z(T - rb), yv(-L2))], width=4)
    for pts in (arc_poly(rf, L2 - rf, rf, 180, 90), arc_poly(T - rb, L2 - rb, rb, 90, 0),
                arc_poly(rf, -L2 + rf, rf, 180, 270), arc_poly(T - rb, -L2 + rb, rb, 270, 360)):
        line([(Z(z), yv(y)) for z, y in pts], width=4)
    line([(Z(rf), yv(L2 - rf)), (Z(rf), yv(-L2 + rf))], GRAY, 1)            # tangent line of the front round
    zt = T + PLATEAU["h"]
    py0, py1 = PL_Y - PLATEAU["l"] / 2, PL_Y + PLATEAU["l"] / 2
    line([(Z(T), yv(py1)), (Z(zt), yv(py1)), (Z(zt), yv(py0)), (Z(T), yv(py0))], width=3)
    if side < 0:
        line([(Z(zt), yv(PL_Y + LENS["d"] / 2)), (Z(zt + LENS["h"]), yv(PL_Y + LENS["d"] / 2)),
              (Z(zt + LENS["h"]), yv(PL_Y - LENS["d"] / 2)), (Z(zt), yv(PL_Y - LENS["d"] / 2))], width=3)
    for b in BUTTONS:
        if b["side"] != side:
            continue
        yc = button_y(b)
        hb = BTN["height"] / 2
        pts = ([(BTN_Z + hb, yc + b["length"] / 2 - hb)] + [(BTN_Z + hb * math.cos(math.radians(a)), yc + b["length"] / 2 - hb + hb * math.sin(math.radians(a))) for a in range(0, 181, 15)]
               + [(BTN_Z + hb * math.cos(math.radians(a)), yc - b["length"] / 2 + hb + hb * math.sin(math.radians(a))) for a in range(180, 361, 15)])
        line([(Z(z), yv(y)) for z, y in pts + pts[:1]], width=3)
    return Z


ZL = side_view(900, 1, "LEFT SIDE (from -X)", -1)
ZR = side_view(1250, -1, "RIGHT SIDE (from +X)", 1)
# left-side button chain from the top end
xl = ZL(-1) - 30
prev = L2
for i, b in enumerate([BUTTONS[0], BUTTONS[1], BUTTONS[2]]):
    yc = button_y(b)
    vdim(yv(L2), yv(yc), xl - 45 * i, f"{b['from_top']:g}*", ext=ZL(0) - 4, side="l")
    leader((ZL(BTN_Z), yv(yc + b["length"] / 2 - 0.5)), (ZL(-1) - 150, yv(yc + b["length"] / 2 + 4)) if False else (ZL(T + 6), yv(yc + 2)),
           f"{b['name'].upper()}  {b['length']:g}* LONG")
hdim(ZL(0), ZL(T), yv(-L2) + 40, "5.64", ext=yv(-L2) + 4)
hdim(ZL(T), ZL(T + PLATEAU["h"]), yv(L2) - 28, "2.0*", ext=yv(L2 - PLATEAU["from_top"]))
hdim(ZL(T + PLATEAU["h"]), ZL(T + PLATEAU["h"] + LENS["h"]), yv(L2) - 52, "0.8*", ext=yv(PL_Y + LENS["d"] / 2))
text(ZL(0), yv(-L2) + 66, "display face", 16, color=BLUE, anchor="rm")
text(ZL(T), yv(-L2) + 88, "back face", 16, color=BLUE, anchor="lm")
sb = BUTTONS[3]
vdim(yv(L2), yv(button_y(sb)), ZR(-1) + 34, f"{sb['from_top']:g}*", ext=ZR(0) + 4)
leader((ZR(BTN_Z), yv(button_y(sb) - 3)), (ZR(-1) + 20, yv(button_y(sb) - 30)), "SIDE BUTTON")
text(ZR(-1) + 26, yv(button_y(sb) - 30) + 24, f"{sb['length']:g}* LONG", 19, anchor="lm")
hdim(ZR(T), ZR(0), yv(-L2) + 40, "5.64", ext=yv(-L2) + 4)
text(ZR(0), yv(-L2) + 66, "display face", 16, color=BLUE, anchor="lm")
text(ZR(T), yv(-L2) + 88, "back face", 16, color=BLUE, anchor="rm")
cyl = yv(button_y(BUTTONS[0]))
line([(ZL(-2), cyl), (ZL(-0.6), cyl)], RED, 3)
line([(ZL(T + 0.6), cyl), (ZL(T + 2), cyl)], RED, 3)
text(ZL(-2) - 4, cyl, "C", 22, True, RED, "rm")

# ===== SECTION C-C through the action button, scale 22:1, sliced from the reference
DS = 22.0
DX, DZ = 1640, 1400
yc = button_y(BUTTONS[0])
Dp = lambda x, z: (DX + (x + W2 + BTN["protrusion"]) * DS, DZ - z * DS)
text(1500, 1060, "SECTION C-C  (through the action button, scale 22:1)", 22, True, RED)
piece = ref.intersect(cq.Workplane("XY").box(7.5, 0.02, 12, centered=(False, True, False)).translate((-XB - 0.5, yc, -1)).val())
mask = Image.new("L", im.size, 0)
md = ImageDraw.Draw(mask)
wires = []
for face in piece.Faces():
    if abs(face.normalAt().y) < 0.99:
        continue
    pts = [Dp(p.x, p.z) for p in (face.outerWire().positionAt(t) for t in np.linspace(0, 1, 500))]
    md.polygon(pts, fill=255)
    wires.append(pts)
    break
hatch = Image.new("RGB", im.size, "white")
hd = ImageDraw.Draw(hatch)
for k0 in range(-2000, 3000, 14):
    hd.line([(k0, 1650), (k0 + 1650, 0)], fill=HATCH, width=2)
im.paste(hatch, (0, 0), mask)
d = ImageDraw.Draw(im)
for pts in wires:
    line(pts + pts[:1], width=3)
xin = -XB + 7.0
vdim(Dp(0, T)[1], Dp(0, 0)[1], Dp(xin, 0)[0] + 30, "5.64", ext=Dp(xin, 0)[0] + 2)
leader(Dp(-W2 + EDGE["front_r"] * .29, EDGE["front_r"] * .29), (Dp(-W2 - 1.5, -0.9)[0], Dp(0, -0.9)[1]), "R2.58 (flat area starts 2.58 in)", anchor="lm")
leader(Dp(-W2 + EDGE["back_r"] * .29, T - EDGE["back_r"] * .29), (Dp(-W2 + 1.6, T + 0.9)[0], Dp(0, T + 0.9)[1]), "R0.8*")
vdim(Dp(0, BTN_Z + BTN["height"] / 2)[1], Dp(0, BTN_Z - BTN["height"] / 2)[1], Dp(-XB, 0)[0] - 30, "1.6*", ext=Dp(-XB, 0)[0] - 2, side="l")
vdim(Dp(0, BTN_Z)[1], Dp(0, 0)[1], Dp(-XB, 0)[0] - 100, f"{BTN_Z:.2f}*", ext=Dp(-W2, 0)[0] - 4, side="l")
hdim(Dp(-XB, 0)[0], Dp(-W2, 0)[0], Dp(0, BTN_Z + BTN["height"] / 2)[1] - 40, "0.45", ext=Dp(0, BTN_Z + BTN["height"] / 2)[1] - 4)
text(1500, 1470, "Buttons: stadium bumps (full-round ends), centred in the flat side band.", 18, color=BLUE)

# ===== feature schedule
tx, tw = 1500, 820
text(tx, 225, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 24, True)
rows = [["Body", "74.71† × 156.18 × 5.64, 4X R12*", "centred"],
        ["Front edge", "R2.58 round all around (display side)", "Z = 0 edge"],
        ["Back edge", "R0.8* round all around", "Z = 5.64 edge"],
        ["Action", "7* × 1.6* stadium, 0.45 proud", "-X, 30* from top"],
        ["Volume +", "9* × 1.6* stadium, 0.45 proud", "-X, 44* from top"],
        ["Volume -", "9* × 1.6* stadium, 0.45 proud", "-X, 56* from top"],
        ["Side button", "17* × 1.6* stadium, 0.45 proud", "+X, 50* from top"],
        ["Plateau", "64* × 24*, 4X R8*, 2.0* high", "back, 4* from top"],
        ["Lens ring", "Ø16* × 0.8* high on plateau", "X -21*, plateau mid"]]
cols = [tx, tx + 140, tx + 560, tx + tw]
rt, rh = 255, 42
for i, h_ in enumerate(["ID", "Feature / size", "Location"]):
    text(cols[i] + 9, rt + 11, h_, 19, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if i % 2:
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(cols[ci] + 9, y + 11, v, 18)
for i in range(len(rows) + 2):
    line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Origin: centre of the display face (Z = 0); Z toward the back;",
         "   +Y toward the top end; +X to the right seen from the display.",
         "2. Button centres are measured from the top end (Y = +78.09) and",
         f"   sit at Z = {BTN_Z:.2f} (middle of the flat side band).",
         "3. Unmarked values are read from the reference sheet.",
         "   † = derived from it: 69.55 active area + 2 × 2.58.",
         "   * = design assumption: not on the sheet; replace when known.",
         "4. One solid body. Glass, display, flush camera control,",
         "   openings and markings are not modelled.",
         "5. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, rt + (len(rows) + 1) * rh + 26 + i * 29, note, 18)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Slim phone body (generic test part, not a manufacturer drawing)", 25, True)
text(90, 1590, "DRAWING: STC-CH08   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1590, "Benchmark • thin body, edge rounds, side buttons, camera plateau", 22, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
im.save(ROOT / "examples/drawings/challenge_08.png")
print("drawing saved")
