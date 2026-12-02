"""Challenge 06: a flanged pump housing — revolved stepped body, stepped internal bores,
counterbored flange, top bolt circle, and a side port boss that breaks into the bore.

Builds the exact reference with CadQuery, checks it against an independent analytic
volume (Pappus rings + Gauss-Legendre integrals for the cylinder-cylinder boss/port),
exports it, writes the answer key and renders the drawing. The section view is sliced
from the reference solid itself so the hatched profile cannot disagree with the CAD.
"""
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- parameters (mm)
FL = {"size": 120.0, "t": 12.0, "corner_r": 15.0}
FH = {"pitch": 90.0, "d": 11.0, "cbore_d": 18.0, "cbore_depth": 4.0}          # 4X at (±45, ±45)
BODY = {"d": 80.0, "top_z": 70.0, "base_fillet_r": 4.0}
NECK = {"d": 60.0, "top_z": 85.0, "chamfer": 2.0}
BORES = {"recess_d": 64.0, "recess_depth": 3.0, "main_d": 50.0, "main_top_z": 75.0, "top_d": 36.0}
TOP_HOLES = {"count": 6, "d": 4.2, "depth": 8.0, "pcd": 48.0, "start_deg": 0.0}
BOSS = {"d": 30.0, "axis_z": 45.0, "face_x": 56.0}
PORT = {"d": 14.0}
T = FL["t"]


def top_hole_points():
    r = TOP_HOLES["pcd"] / 2
    return [(r * math.cos(math.radians(TOP_HOLES["start_deg"] + 360 / TOP_HOLES["count"] * k)),
             r * math.sin(math.radians(TOP_HOLES["start_deg"] + 360 / TOP_HOLES["count"] * k))) for k in range(TOP_HOLES["count"])]


def cyl_z(r, z0, z1, x=0.0, y=0.0):
    return cq.Workplane("XY", origin=(x, y, z0)).circle(r).extrude(z1 - z0)


def build():
    s = FL["size"]
    body = cq.Workplane("XY").box(s, s, T, centered=(True, True, False)).edges("|Z").fillet(FL["corner_r"])
    h = FH["pitch"] / 2
    for x in (-h, h):
        for y in (-h, h):
            body = body.cut(cyl_z(FH["d"] / 2, -1, T + 1, x, y)).cut(cyl_z(FH["cbore_d"] / 2, T - FH["cbore_depth"], T + 1, x, y))
    R, f = BODY["d"] / 2, BODY["base_fillet_r"]
    rn, c = NECK["d"] / 2, NECK["chamfer"]
    mid = (R + f - f * math.cos(math.radians(45)), T + f - f * math.sin(math.radians(45)))
    rev = (cq.Workplane("XZ").moveTo(0, 0).lineTo(R + f, 0).lineTo(R + f, T).threePointArc(mid, (R, T + f))
           .lineTo(R, BODY["top_z"]).lineTo(rn, BODY["top_z"]).lineTo(rn, NECK["top_z"] - c)
           .lineTo(rn - c, NECK["top_z"]).lineTo(0, NECK["top_z"]).close().revolve(360, (0, 0, 0), (0, 1, 0)))
    body = body.union(rev)
    boss = cq.Workplane("YZ", origin=(0, 0, BOSS["axis_z"])).circle(BOSS["d"] / 2).extrude(BOSS["face_x"])
    body = body.union(boss)
    body = (body.cut(cyl_z(BORES["recess_d"] / 2, -1, BORES["recess_depth"]))
                .cut(cyl_z(BORES["main_d"] / 2, -1, BORES["main_top_z"]))
                .cut(cyl_z(BORES["top_d"] / 2, -1, NECK["top_z"] + 1)))
    port = cq.Workplane("YZ", origin=(BORES["main_d"] / 2 - 5, 0, BOSS["axis_z"])).circle(PORT["d"] / 2).extrude(BOSS["face_x"] + 5)
    body = body.cut(port)
    for x, y in top_hole_points():
        body = body.cut(cyl_z(TOP_HOLES["d"] / 2, NECK["top_z"] - TOP_HOLES["depth"], NECK["top_z"] + 1, x, y))
    return body.val()


def gl_disc_minus_cyl(a, R, x_face, n=200):
    """Volume of { (x,y,z): y²+z² <= a², sqrt(R²-y²) <= x <= x_face } by Gauss-Legendre in t (y = a sin t)."""
    t, w = np.polynomial.legendre.leggauss(n)
    t = t * math.pi / 2
    w = w * math.pi / 2
    y = a * np.sin(t)
    return float(np.sum(w * 2 * a * a * np.cos(t) ** 2 * (x_face - np.sqrt(R * R - y * y))))


def analytic_volume():
    s, rc = FL["size"], FL["corner_r"]
    v = (s * s - 4 * (1 - math.pi / 4) * rc * rc) * T
    v -= 4 * math.pi * (FH["d"] / 2) ** 2 * T
    v -= 4 * math.pi * ((FH["cbore_d"] / 2) ** 2 - (FH["d"] / 2) ** 2) * FH["cbore_depth"]
    R, f = BODY["d"] / 2, BODY["base_fillet_r"]
    v += math.pi * R * R * (BODY["top_z"] - T)
    sq_a, sq_r = f * f, R + f / 2                       # fillet ring = square [R,R+f]x[T,T+f] minus quarter disc at (R+f, T+f)
    qd_a, qd_r = math.pi * f * f / 4, R + f - 4 * f / (3 * math.pi)
    v += 2 * math.pi * (sq_a * sq_r - qd_a * qd_r)
    rn, c = NECK["d"] / 2, NECK["chamfer"]
    v += math.pi * rn * rn * (NECK["top_z"] - BODY["top_z"]) - 2 * math.pi * (rn - c / 3) * (c * c / 2)
    v -= math.pi * (BORES["recess_d"] / 2) ** 2 * BORES["recess_depth"]
    v -= math.pi * (BORES["main_d"] / 2) ** 2 * (BORES["main_top_z"] - BORES["recess_depth"])
    v -= math.pi * (BORES["top_d"] / 2) ** 2 * (NECK["top_z"] - BORES["main_top_z"])
    v -= TOP_HOLES["count"] * math.pi * (TOP_HOLES["d"] / 2) ** 2 * TOP_HOLES["depth"]
    v += gl_disc_minus_cyl(BOSS["d"] / 2, R, BOSS["face_x"])
    v -= gl_disc_minus_cyl(PORT["d"] / 2, BORES["main_d"] / 2, BOSS["face_x"])
    return v


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
bb = ref.BoundingBox()
assert all(abs(a - b) < 1e-6 for a, b in zip((bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax), (-60, 60, -60, 60, 0, 85))), bb.__dict__
volume, analytic = ref.Volume(tol=1e-10), analytic_volume()
assert abs(volume - analytic) < 1e-6 * analytic, (volume, analytic)
out = ROOT / "outputs/reference/challenge_06"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
ref.exportStl(str(out / "blank.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
key = {"part": "Flanged pump housing (Challenge 06)", "units": "mm",
       "datum": "origin on the main axis at the flange underside; Z up along the axis; boss on +X",
       "flange": FL, "flange_holes": FH, "body": BODY, "neck": NECK, "bores": BORES, "top_holes": TOP_HOLES,
       "boss": BOSS, "port": PORT,
       "reference": {"bounds_mm": [[-60, 60], [-60, 60], [0, 85]], "volume_mm3": volume, "analytic_volume_mm3": analytic}}
(ROOT / "examples/benchmarks/challenge_06_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.6f} mm3 (analytic {analytic:.6f})")

# ---------------------------------------------------------------- drawing
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE, HATCH = "#172231", "#647184", "#2e5480", "#9aa6b6"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=22, bold=False, color=INK, anchor=None):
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
    d.polygon([tip, (tip[0] - 12 * math.cos(direction - .32), tip[1] - 12 * math.sin(direction - .32)),
               (tip[0] - 12 * math.cos(direction + .32), tip[1] - 12 * math.sin(direction + .32))], fill=INK)


def arrow(a, b):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    head(a, ang + math.pi)


def leader(a, b, label, size=21, anchor="lm"):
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
    text((x1 + x2) / 2, y - 5, label, 22, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (10 if x > ext else -10), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (8 if side == "r" else -8), (y1 + y2) / 2, label, 22, anchor="lm" if side == "r" else "rm")


def arc_poly(cx, cy, r, a0, a1, n=16):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def centre_mark(cx, cy, r):
    line([(cx - r, cy), (cx + r, cy)], BLUE, 1)
    line([(cx, cy - r), (cx, cy + r)], BLUE, 1)


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 06", 40, True)
text(90, 96, "Flanged pump housing — fully dimensioned: top view, section A-A, side view", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)

# ===== TOP VIEW (looking down -Z): X right, Y up
ST = 3.0
TX, TY = 420, 520
P = lambda x, y: (TX + x * ST, TY - y * ST)
text(110, 175, "TOP VIEW", 26, True)
s2, rc = FL["size"] / 2, FL["corner_r"]
outline = (arc_poly(s2 - rc, s2 - rc, rc, 0, 90) + arc_poly(-s2 + rc, s2 - rc, rc, 90, 180)
           + arc_poly(-s2 + rc, -s2 + rc, rc, 180, 270) + arc_poly(s2 - rc, -s2 + rc, rc, 270, 360))
line([P(x, y) for x, y in outline + outline[:1]], width=4)
h = FH["pitch"] / 2
for x in (-h, h):
    for y in (-h, h):
        cx, cy = P(x, y)
        circle(cx, cy, FH["d"] / 2 * ST, 3)
        circle(cx, cy, FH["cbore_d"] / 2 * ST, 2)
        centre_mark(cx, cy, 40)
ox, oy = P(0, 0)
R, f = BODY["d"] / 2, BODY["base_fillet_r"]
circle(ox, oy, (R + f) * ST, 1, GRAY)                         # fillet tangent edge on the flange
circle(ox, oy, R * ST, 3)
circle(ox, oy, NECK["d"] / 2 * ST, 3)
circle(ox, oy, (NECK["d"] / 2 - NECK["chamfer"]) * ST, 2)
circle(ox, oy, BORES["top_d"] / 2 * ST, 3)
circle(ox, oy, TOP_HOLES["pcd"] / 2 * ST, 1, BLUE)
for x, y in top_hole_points():
    circle(*P(x, y), TOP_HOLES["d"] / 2 * ST, 2)
# boss seen from above (in front of the Ø80 wall below the neck shoulder)
bx0 = math.sqrt(R * R - (BOSS["d"] / 2) ** 2)
line([P(bx0, BOSS["d"] / 2), P(BOSS["face_x"], BOSS["d"] / 2), P(BOSS["face_x"], -BOSS["d"] / 2), P(bx0, -BOSS["d"] / 2)], width=3)
for yy in (PORT["d"] / 2, -PORT["d"] / 2):
    dashed(P(BORES["main_d"] / 2, yy), P(BOSS["face_x"], yy), GRAY, 2)
# section line A-A along Y = 0, viewing toward +Y
line([P(-s2 - 12, 0), P(-s2 - 2, 0)], BLUE, 4)
line([P(s2 + 2, 0), P(s2 + 12, 0)], BLUE, 4)
dashed(P(-s2 - 2, 0), P(s2 + 2, 0), BLUE, 1, 24, 8)
for xx in (-s2 - 12, s2 + 12):
    a = P(xx, 0)
    line([a, (a[0], a[1] - 34)], BLUE, 3)
    head((a[0], a[1] - 40), -math.pi / 2)
    text(a[0], a[1] - 48, "A", 26, True, BLUE, "mb")
hdim(P(-s2, 0)[0], P(s2, 0)[0], P(0, -s2)[1] + 62, "120", ext=P(0, -s2)[1] + 4)
vdim(P(0, s2)[1], P(0, -s2)[1], P(-s2, 0)[0] - 95, "120", ext=P(-s2, 0)[0] - 4, side="l")
hdim(P(-h, 0)[0], P(h, 0)[0], P(0, -s2)[1] + 28, "90", ext=P(0, -h)[1] + 30)
vdim(P(0, h)[1], P(0, -h)[1], P(-s2, 0)[0] - 40, "90", ext=P(-h, 0)[0] - 30, side="l")
c = P(-h, h)
leader((c[0] - FH["cbore_d"] / 2 * ST * .71, c[1] - FH["cbore_d"] / 2 * ST * .71), (P(-62, 80)[0], P(0, 80)[1]),
       "4X Ø11 THRU, C'BORE Ø18 ↓4")
k = P(s2 - rc * .29, s2 - rc * .29)
leader(k, (P(54, 76)[0], P(0, 76)[1]), "4X R15")
hp = P(*top_hole_points()[4])
leader((hp[0] - 3, hp[1] + 4), (P(-62, -96)[0], P(0, -96)[1]), "6X Ø4.2 ↓8 (flat bottom), EQ SP ON PCD 48,")
text(P(-62, -96)[0] + 6, P(0, -96)[1] + 28, "START 0° AT +X (see note 2)", 21, anchor="lm")

# ===== SECTION A-A (cut at Y = 0, seen from -Y): X right, Z up — sliced from the reference solid
SS = 3.3
AX, AZ = 1070, 600
Q = lambda x, z: (AX + x * SS, AZ - z * SS)
text(780, 175, "SECTION A-A", 26, True)
cut = ref.intersect(cq.Face.makePlane(400, 400, basePnt=(0, 0, 0), dir=(0, 1, 0)))
mask = Image.new("L", im.size, 0)
md = ImageDraw.Draw(mask)
wires = []
for face in cut.Faces():
    outer = face.outerWire()
    pts = [Q(p.x, p.z) for p in (outer.positionAt(t) for t in np.linspace(0, 1, 600))]
    md.polygon(pts, fill=255)
    wires.append(pts)
    for inner in face.innerWires():
        ip = [Q(p.x, p.z) for p in (inner.positionAt(t) for t in np.linspace(0, 1, 300))]
        md.polygon(ip, fill=0)
        wires.append(ip)
hatch = Image.new("RGB", im.size, "white")
hd = ImageDraw.Draw(hatch)
for k0 in range(-2000, 3000, 16):
    hd.line([(k0, 1650), (k0 + 1650, 0)], fill=HATCH, width=2)
im.paste(hatch, (0, 0), mask)
d = ImageDraw.Draw(im)
for pts in wires:
    line(pts + pts[:1], width=4)
# edges seen beyond the cut inside the bore (diameter steps) and the bore far wall
for z, r in ((BORES["recess_depth"], BORES["recess_d"] / 2), (BORES["main_top_z"], BORES["main_d"] / 2)):
    line([Q(-r, z), Q(r, z)], INK, 2)
line([Q(0, -6), Q(0, NECK["top_z"] + 8)], BLUE, 1)
line([Q(BORES["main_d"] / 2 - 4, BOSS["axis_z"]), Q(BOSS["face_x"] + 8, BOSS["axis_z"])], BLUE, 1)
# dimensions
L = Q(-FL["size"] / 2, 0)[0]
vdim(Q(0, T)[1], Q(0, 0)[1], L - 25, "12", ext=L - 4, side="l")
vdim(Q(0, BODY["top_z"])[1], Q(0, 0)[1], L - 75, "70", ext=Q(-R, 0)[0] - 4, side="l")
vdim(Q(0, NECK["top_z"])[1], Q(0, 0)[1], L - 125, "85", ext=Q(-NECK["d"] / 2, 0)[0] - 4, side="l")
hdim(Q(-NECK["d"] / 2, 0)[0], Q(NECK["d"] / 2, 0)[0], Q(0, NECK["top_z"])[1] - 30, "Ø60", ext=Q(0, NECK["top_z"])[1] - 4)
hdim(Q(-BORES["top_d"] / 2, 0)[0], Q(BORES["top_d"] / 2, 0)[0], Q(0, 80)[1], "Ø36 THRU")
hdim(Q(-BORES["main_d"] / 2, 0)[0], Q(BORES["main_d"] / 2, 0)[0], Q(0, 24)[1], "Ø50")
vdim(Q(0, BORES["main_top_z"])[1], Q(0, 0)[1], Q(-12, 0)[0], "75", side="r")
leader(Q(-BORES["recess_d"] / 2 + 1, 1.5), (Q(-46, -12)[0], Q(0, -12)[1]), "Ø64 ↓3", anchor="rm")
leader(Q(-R - f + f * .29, T + f * .29), (Q(-60, 26)[0], Q(0, 26)[1]), "R4", anchor="rm")
leader(Q(-NECK["d"] / 2 + 1, NECK["top_z"] - 1), (Q(-48, 92)[0], Q(0, 92)[1]), "2 × 45°", anchor="rm")
leader(Q(-R, 58), (Q(-58, 58)[0], Q(0, 58)[1]), "Ø80", anchor="rm")
xr = Q(FL["size"] / 2, 0)[0]
vdim(Q(0, BOSS["axis_z"])[1], Q(0, 0)[1], xr + 30, "45", ext=Q(BOSS["face_x"], 0)[0] + 4)
vdim(Q(0, BOSS["axis_z"] + BOSS["d"] / 2)[1], Q(0, BOSS["axis_z"] - BOSS["d"] / 2)[1], xr + 80, "Ø30", ext=Q(BOSS["face_x"], 0)[0] + 4)
hdim(Q(0, 0)[0], Q(BOSS["face_x"], 0)[0], Q(0, 0)[1] + 50, "56", ext=Q(0, 0)[1] + 20)
leader(Q(44, BOSS["axis_z"] + PORT["d"] / 2), (Q(30, 100)[0], Q(0, 100)[1]), "Ø14 PORT INTO BORE")
text(780, 780, "Section cut on the main axis (Y = 0). Hatched = cut material.", 20, color=BLUE)

# ===== SIDE VIEW (from +X): Y right, Z up
SV = 3.2
VX, VZ = 420, 1380
V = lambda y, z: (VX + y * SV, VZ - z * SV)
text(110, 940, "SIDE VIEW  (from +X, boss face)", 26, True)
rn, ch = NECK["d"] / 2, NECK["chamfer"]
fil_r = arc_poly(R + f, T + f, f, 180, 270)            # right-hand fillet, (y, z) with z measured up
prof = ([(-s2, 0), (s2, 0), (s2, T), (R + f, T)] + [(R + f - f * math.cos(math.radians(a)), T + f - f * math.sin(math.radians(a))) for a in range(90, -1, -10)]
        + [(R, BODY["top_z"]), (rn, BODY["top_z"]), (rn, NECK["top_z"] - ch), (rn - ch, NECK["top_z"]),
           (-rn + ch, NECK["top_z"]), (-rn, NECK["top_z"] - ch), (-rn, BODY["top_z"]), (-R, BODY["top_z"])]
        + [(-(R + f - f * math.cos(math.radians(a))), T + f - f * math.sin(math.radians(a))) for a in range(0, 91, 10)]
        + [(-s2, T), (-s2, 0)])
line([V(y, z) for y, z in prof], width=4)
line([V(-rn + ch, NECK["top_z"] - ch), V(rn - ch, NECK["top_z"] - ch)], GRAY, 1)
cx, cz = V(0, BOSS["axis_z"])
circle(cx, cz, BOSS["d"] / 2 * SV, 4)
circle(cx, cz, PORT["d"] / 2 * SV, 3)
centre_mark(cx, cz, 70)
for yy in (-h, h):                                  # flange holes hidden behind the flange edge
    for e in (-FH["d"] / 2, FH["d"] / 2):
        dashed(V(yy + e, 0), V(yy + e, T), GRAY, 1, 6, 5)
hdim(V(-s2, 0)[0], V(s2, 0)[0], V(0, 0)[1] + 55, "120", ext=V(0, 0)[1] + 4)
vdim(V(0, BOSS["axis_z"])[1], V(0, 0)[1], V(-s2, 0)[0] - 40, "45", ext=cx - 60, side="l")
leader((cx + BOSS["d"] / 2 * SV * .71, cz - BOSS["d"] / 2 * SV * .71), (V(40, 66)[0] + 40, V(0, 66)[1] - 30), "BOSS Ø30, FACE AT X = 56")
leader((cx + PORT["d"] / 2 * SV * .71, cz + PORT["d"] / 2 * SV * .71), (V(40, 30)[0] + 40, V(0, 30)[1]), "Ø14 THRU INTO BORE")

# ===== feature schedule
tx, tw = 1440, 880
text(tx, 175, "FEATURE SCHEDULE — ALL DIMENSIONS IN mm", 28, True)
rows = [["Flange", "120 × 120 × 12, 4X R15 corners", "Z 0..12"],
        ["Flange holes", "4X Ø11 THRU, C'BORE Ø18 ↓4", "(±45, ±45)"],
        ["Body", "Ø80, Z 12..70, R4 fillet to flange", "on axis"],
        ["Neck", "Ø60, Z 70..85, 2 × 45° top chamfer", "on axis"],
        ["Recess", "Ø64 ↓3 from underside", "on axis"],
        ["Main bore", "Ø50 from underside to Z 75 (flat)", "on axis"],
        ["Top bore", "Ø36 from Z 75 THRU top", "on axis"],
        ["Top holes", "6X Ø4.2 ↓8 flat, PCD 48", "0°, 60° … 300°"],
        ["Side boss", "Ø30 along +X, flat face X = 56", "Y 0, Z 45"],
        ["Port", "Ø14 from boss face into Ø50 bore", "Y 0, Z 45"]]
cols = [tx, tx + 170, tx + 640, tx + tw]
rt, rh = 220, 50
for i, h_ in enumerate(["ID", "Feature / size", "Location"]):
    text(cols[i] + 10, rt + 14, h_, 22, True)
for i, row in enumerate(rows, 1):
    y = rt + i * rh
    if i % 2:
        d.rectangle((tx, y, tx + tw, y + rh), fill="#f2f5f8")
    for ci, v in enumerate(row):
        text(cols[ci] + 10, y + 14, v, 21)
for i in range(len(rows) + 2):
    line([(tx, rt + i * rh), (tx + tw, rt + i * rh)], GRAY, 1)
for x in cols:
    line([(x, rt), (x, rt + (len(rows) + 1) * rh)], GRAY, 1)
notes = ["1. Origin: on the main axis at the flange underside; Z up the axis.",
         "   The side boss points along +X.",
         "2. Top-hole angles are measured about the axis from +X toward +Y",
         "   (top view). Hole bottoms are flat (no drill point).",
         "3. ↓ = depth: counterbores from the flange top face (Z 12),",
         "   top holes from the neck top face (Z 85), recess from Z 0.",
         "4. The port runs on the boss axis and opens into the Ø50 bore.",
         "5. Edges are sharp unless a radius or chamfer is shown.",
         "6. Dimensions govern; do not scale the image."]
for i, note in enumerate(notes):
    text(tx, rt + (len(rows) + 1) * rh + 36 + i * 34, note, 21)

line([(80, 1520), (2320, 1520)], width=2)
text(90, 1545, "PART: Flanged pump housing", 27, True)
text(90, 1590, "DRAWING: STC-CH06   |   REV A   |   1 DEC 2026", 24, color=GRAY)
text(1450, 1545, "Units: mm   |   Reference image: not to physical print scale", 24)
text(1450, 1590, "Benchmark • revolve, stepped bores, c'bores, bolt circle, cross port", 24, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_06.png")
print("drawing saved")
