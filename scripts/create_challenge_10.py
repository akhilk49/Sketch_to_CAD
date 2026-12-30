"""Challenge 10: in-ear earbud as one smooth solid, fully defined (freeform test, REV B).

REV B (7 Dec 2026): the founder rejected REV A (our own tilted-egg design) because it did not
resemble the earbud sheet they supplied. REV B takes its shape and sizes from that sheet's main
(speaker-side) view, read at about 2.5 px/mm from a 531 x 376 px image and rounded: head 13 wide
x 18 tall, stem 8 wide with its centre 9 right of the head centre, 21 from the head bottom to the
stem bottom (39 overall), straight outer stem side 25 high, R1.5 bottom corners, a swept surface
carrying the head's outer edge down into the stem, a flat speaker face tilted 65 deg with an
oval mesh and a 2 x 3.2 vent, and a side strip on the stem. Depths the sheet does not give
(head 15, stem 5) were estimated from its section and end views. These values DEFINE this part;
generic name and our own sheet layout, not a manufacturer drawing. Solid envelope: the sheet's
0.5 mm shell, mesh holes, rear slot and bottom grille are omitted.

Construction: (1) SWEEP: one smooth loft of horizontal ellipses (centre X, semi-axis a in X, b in
Y) from a stem-sized section up to the top of the head, whose left edge follows the head and whose
right edge follows the traced outer curve; (2) HEAD UNDERSIDE: a smooth loft of horizontal
ellipses following an ellipsoid 13 x 15 x 18 centred at Z 30; (3) STEM: stadium 8 (X) x 5 (Y),
Z 0..25, bottom edges R1.5; fused; then the speaker face cut, mesh and vent pockets and the stem
strip. Smooth-loft volume is not analytic: the reference volume is CAD-derived. Checks: one
valid solid, no self-intersection, STEP round trip and inside/outside probes for every feature.
REV A (tilted egg on a cone) is kept in Git history and in outputs/challenge_runs/challenge_10_v1.
"""
import json
import math
from pathlib import Path
import sys

import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Check
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_OUT
from OCP.gp import gp_Pnt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.hlr_views import project  # noqa: E402
from sketch_to_cad.mesh import remove_collapsed_triangles  # noqa: E402

# ---------------------------------------------------------------- definition (mm), traced from the founder's sheet
HEAD = {"x": 0.0, "z": 30.0, "w": 13.0, "d": 15.0, "h": 18.0}        # ellipsoid: width X, depth Y, height Z
hw = lambda z: HEAD["w"] / 2 * math.sqrt(max(0.0, 1 - ((z - HEAD["z"]) / (HEAD["h"] / 2)) ** 2))
hd = lambda z: HEAD["d"] / 2 * math.sqrt(max(0.0, 1 - ((z - HEAD["z"]) / (HEAD["h"] / 2)) ** 2))
r3 = lambda v: round(v, 3)
# outer (right) edge of the main view, traced: Z -> X
OUTER = [(24.5, 13.0), (26.5, 12.9), (28.5, 12.4), (30.5, 11.5), (32.5, 10.2), (34.5, 8.4),
         (36.5, 6.1), (38.0, 3.8), (38.8, 2.0)]
SWEEP = [(22.0, 9.0, 4.0, 2.5)]                                       # (Z, centre X, a, b): starts inside the stem
for z, xr in OUTER:
    xl = -hw(z) - 0.15                                                # just outside the head's left edge
    c, a = (xl + xr) / 2, (xr - xl) / 2
    b = hd(z) / math.sqrt(1 - (c / a) ** 2) + 0.15                    # deep enough to cover the head there
    SWEEP.append((z, r3(c), r3(a), r3(b)))
HEAD_BOTTOM = [(z, 0.0, r3(max(hw(z), 0.8)), r3(max(hd(z), 0.9))) for z in (21.0, 22.5, 25.0, 27.5, 30.0, 32.5, 35.0, 37.5, 38.6)]
STEM = {"x": 9.0, "w": 8.0, "d": 5.0, "z_top": 25.0, "r_bottom": 1.5}  # stadium: round ends at X 5 and 13
FACE = {"point": (0.0, -4.6, 30.0), "tilt_deg": 65.0}                 # flat speaker face on the -Y side
MESH = {"x": 0.0, "up": -1.6, "a": 2.0, "b": 2.7, "depth": 0.4}       # oval in the face; 'up' along the face
VENT = {"x": 0.0, "up": 3.6, "w": 2.0, "l": 3.2, "depth": 0.4}         # 2 x 3.2 slot in the face, long side up
STRIP = {"z0": 5.4, "z1": 16.4, "w": 1.2, "depth": 0.3}               # on the stem's +X end

T = math.radians(90 - FACE["tilt_deg"])                               # 25 deg from vertical
N = cq.Vector(0, -math.cos(T), math.sin(T))                           # face normal: -Y, slightly up
FP = cq.Plane(origin=cq.Vector(*FACE["point"]), xDir=cq.Vector(1, 0, 0), normal=N)
UP = cq.Vector(0, math.sin(T), math.cos(T))                           # 'up' direction within the face


def ell(c, z, a, b):
    return cq.Wire.assembleEdges([cq.Edge.makeEllipse(a, b, pnt=cq.Vector(c, 0, z), dir=cq.Vector(0, 0, 1),
                                                      xdir=cq.Vector(1, 0, 0))])


def build():
    sweep = cq.Solid.makeLoft([ell(c, z, a, b) for z, c, a, b in SWEEP], False)
    bottom = cq.Solid.makeLoft([ell(c, z, a, b) for z, c, a, b in HEAD_BOTTOM], False)
    stem = (cq.Workplane("XY").center(STEM["x"], 0).slot2D(STEM["w"], STEM["d"]).extrude(STEM["z_top"])
            .edges("<Z").fillet(STEM["r_bottom"]).val())
    body = sweep.fuse(bottom).fuse(stem).clean()
    body = body.cut(cq.Workplane(FP).rect(40, 40).extrude(12).val())
    # pockets: every cutter starts 0.6 mm outside the face it cuts
    body = body.cut(cq.Workplane(FP).center(MESH["x"], MESH["up"]).ellipse(MESH["a"], MESH["b"])
                    .extrude(0.6 + MESH["depth"]).translate(N * (-MESH["depth"])).val())
    body = body.cut(cq.Workplane(FP).center(VENT["x"], VENT["up"]).slot2D(VENT["l"], VENT["w"], 90)
                    .extrude(0.6 + VENT["depth"]).translate(N * (-VENT["depth"])).val())
    xs = STEM["x"] + STEM["w"] / 2
    body = body.cut(cq.Workplane("YZ", origin=(xs + 0.6, 0, (STRIP["z0"] + STRIP["z1"]) / 2))
                    .rect(STRIP["w"], STRIP["z1"] - STRIP["z0"]).extrude(-(0.6 + STRIP["depth"])).val())
    return body


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
assert BRepAlgoAPI_Check(ref.wrapped, True, False).IsValid(), "self-intersection"
bb = ref.BoundingBox()
assert abs(bb.zmin) < 1e-6


def state(p):
    k = BRepClass3d_SolidClassifier(ref.wrapped, gp_Pnt(p.x, p.y, p.z), 1e-7)
    return {TopAbs_IN: "in", TopAbs_OUT: "out"}.get(k.State(), "on")


on_face = lambda x, up, depth: cq.Vector(*FACE["point"]) + cq.Vector(x, 0, 0) + UP * up - N * depth
probes = {
    "speaker face cut (0.3 in front of the face)": (on_face(0, 0, -0.3), "out"),
    "head behind the face (0.6 deep)": (on_face(0, 0, 0.6), "in"),
    "mesh pocket open (0.2 deep)": (on_face(MESH["x"], MESH["up"], 0.2), "out"),
    "below the mesh pocket (0.6 deep)": (on_face(MESH["x"], MESH["up"], 0.6), "in"),
    "vent slot open (0.2 deep)": (on_face(VENT["x"], VENT["up"], 0.2), "out"),
    "below the vent (0.6 deep)": (on_face(VENT["x"], VENT["up"], 0.6), "in"),
    "stem strip open (X 12.85, Z 11)": (cq.Vector(STEM["x"] + STEM["w"] / 2 - 0.15, 0, 11), "out"),
    "stem below the strip (X 12.5, Z 11)": (cq.Vector(STEM["x"] + STEM["w"] / 2 - 0.5, 0, 11), "in"),
    "stem bottom corner rounded (X 12.9, Z 0.1)": (cq.Vector(12.9, 0, 0.1), "out"),
    "stem bottom (X 9, Z 0.1)": (cq.Vector(9, 0, 0.1), "in"),
    "rounded head underside (X -1, Z 21.5)": (cq.Vector(-1, 0, 21.5), "in"),
    "gap between head and stem (X 3, Z 20.5)": (cq.Vector(3, 0, 20.5), "out"),
}
results = {name: state(p) for name, (p, _) in probes.items()}
assert all(results[name] == want for name, (_, want) in probes.items()), results

volume = ref.Volume(tol=1e-10)
out = ROOT / "outputs/reference/challenge_10"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
tol = min(0.01, max(0.001, 1e-4 * bb.DiagonalLength))
ref.exportStl(str(out / "blank.stl"), tolerance=tol, angularTolerance=0.1, relative=False)
remove_collapsed_triangles(out / "blank.stl")
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
BOUNDS = (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)
r2 = lambda v: round(v, 2)
key = {"part": "In-ear earbud, one smooth solid (Challenge 10 REV B, shape from the founder's sheet)", "units": "mm",
       "level": "full", "datum": "X0 at the head centre line, Y0 at the head's mid-depth, Z = 0 at the stem bottom",
       "source": "main (speaker-side) view of the founder's earbud sheet, ~2.5 px/mm, rounded; depths estimated",
       "head_ellipsoid": HEAD, "sweep_sections_z_cx_a_b": SWEEP, "head_bottom_sections_z_cx_a_b": HEAD_BOTTOM,
       "stem": STEM, "speaker_face": FACE, "mesh_pocket": MESH, "vent_slot": VENT, "stem_strip": STRIP,
       "omitted": ["0.5 mm hollow shell", "mesh holes", "rear slot", "bottom grille"],
       "reference": {"bounds_mm": [[r2(BOUNDS[0]), r2(BOUNDS[1])], [r2(BOUNDS[2]), r2(BOUNDS[3])], [r2(BOUNDS[4]), r2(BOUNDS[5])]],
                     "center_x_mm": r2((BOUNDS[0] + BOUNDS[1]) / 2), "center_y_mm": r2((BOUNDS[2] + BOUNDS[3]) / 2),
                     "volume_mm3": volume, "volume_note": "CAD-derived (smooth loft volume is not analytic)",
                     "feature_probes": results}}
(ROOT / "examples/benchmarks/challenge_10_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: volume {volume:.3f} mm3, bounds {[r2(v) for v in BOUNDS]}, mesh tolerance {tol:.4f} mm")

# ---------------------------------------------------------------- drawing
VIEWS = {"front": project(ref, (0, -1, 0), (1, 0, 0)),     # from -Y: X right, Z up (speaker face toward you)
         "side": project(ref, (1, 0, 0), (0, 1, 0)),       # from +X: Y right, Z up
         "top": project(ref, (0, 0, 1), (1, 0, 0))}        # from +Z: X right, Y up

im = Image.new("RGB", (2400, 1800), "white")
dr = ImageDraw.Draw(im)
INK, GRAY, BLUE, LIGHT = "#172231", "#647184", "#2e5480", "#c3cad4"
FONT, BOLD = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"
fmt = lambda v: f"{v:g}"


def text(x, y, value, size=20, bold=False, color=INK, anchor=None):
    dr.text((x, y), value, font=ImageFont.truetype(BOLD if bold else FONT, size), fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    dr.line(points, fill=fill, width=width)


def head(tip, ang):
    dr.polygon([tip, (tip[0] - 12 * math.cos(ang - .32), tip[1] - 12 * math.sin(ang - .32)),
                (tip[0] - 12 * math.cos(ang + .32), tip[1] - 12 * math.sin(ang + .32))], fill=INK)


def arrow(a, b):
    line([a, b], width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head(b, ang)
    head(a, ang + math.pi)


def leader(a, b, label, size=18, anchor="lm"):
    line([a, b], width=2)
    head(a, math.atan2(a[1] - b[1], a[0] - b[0]))
    text(b[0] + (6 if anchor == "lm" else -6), b[1], label, size, anchor=anchor)


def left_label(a, y, label, size=18):
    w = ImageFont.truetype(FONT, size).getlength(label)
    leader(a, (100 + w + 12, y), label, size, anchor="rm")


def hdim(x1, x2, y, label, ext=None):
    if ext is not None:
        for x in (x1, x2):
            line([(x, ext), (x, y + (9 if y > ext else -9))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 5, label, 20, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (9 if x > ext else -9), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (8 if side == "r" else -8), (y1 + y2) / 2, label, 20, anchor="lm" if side == "r" else "rm")


def draw_view(lines, to_px):
    for smooth, pl in lines:
        line([to_px(*p) for p in pl], LIGHT if smooth else INK, 1 if smooth else 3)


def chain(a, b, fill=BLUE):
    n = max(1, int(math.dist(a, b) // 26))
    for k in range(n):
        p = [[a[i] + (b[i] - a[i]) * (k + f) / n for i in range(2)] for f in (0, 0.62, 0.74, 0.82)]
        line([tuple(p[0]), tuple(p[1])], fill, 1)
        line([tuple(p[2]), tuple(p[3])], fill, 1)


def table(x, y, title, head_row, rows, widths, size=15):
    text(x, y, title, 17, True)
    y += 24
    rh = 25
    for i, h_ in enumerate(head_row):
        text(x + sum(widths[:i]) + 6, y + 5, h_, size, True)
    for r, row in enumerate(rows):
        yy = y + (r + 1) * rh
        if r % 2 == 0:
            dr.rectangle((x, yy, x + sum(widths), yy + rh), fill="#f2f5f8")
        for i, v in enumerate(row):
            text(x + sum(widths[:i]) + 6, yy + 5, v, size)
    for r in range(len(rows) + 2):
        line([(x, y + r * rh), (x + sum(widths), y + r * rh)], GRAY, 1)
    for i in range(len(widths) + 1):
        line([(x + sum(widths[:i]), y), (x + sum(widths[:i]), y + (len(rows) + 1) * rh)], GRAY, 1)
    return y + (len(rows) + 1) * rh


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 10  (REV B)", 40, True)
text(90, 96, "In-ear earbud, one smooth solid — shape from the founder's sheet: front (speaker side), right side and top views, section tables",
     26, color=GRAY)
line([(80, 145), (2320, 145)], width=2)

S = 28.0
Z0 = 1440
zp = lambda z: Z0 - z * S
ZTOP = BOUNDS[5]

# ===== FRONT VIEW (from -Y): speaker face toward you
FX = 700
F = lambda x, z: (FX + x * S, zp(z))
text(110, 178, "FRONT VIEW  (from -Y, speaker face)", 24, True)
draw_view(VIEWS["front"], F)
chain(F(0, 19.5), F(0, ZTOP + 1))
chain(F(STEM["x"], -0.8), F(STEM["x"], 27))
xl, xr = F(BOUNDS[0], 0)[0], F(BOUNDS[1], 0)[0]
hdim(F(-HEAD["w"] / 2, 0)[0], F(HEAD["w"] / 2, 0)[0], zp(ZTOP) - 55, fmt(HEAD["w"]), ext=zp(HEAD["z"]) - 10)
vdim(zp(HEAD["z"] + HEAD["h"] / 2), zp(HEAD["z"] - HEAD["h"] / 2), xl - 70, fmt(HEAD["h"]),
     ext=F(BOUNDS[0] + 1.5, 0)[0], side="l")
vdim(zp(ZTOP), zp(0), xr + 150, f"{ZTOP:.2f}", ext=F(BOUNDS[1] - 6, 0)[0])
vdim(zp(STEM["z_top"]), zp(0), xr + 70, fmt(STEM["z_top"]), ext=F(STEM["x"] + STEM["w"] / 2, 0)[0] + 6)
vdim(zp(HEAD["z"] - HEAD["h"] / 2), zp(0), F(STEM["x"] - STEM["w"] / 2, 0)[0] - 60, fmt(HEAD["z"] - HEAD["h"] / 2),
     ext=F(0, 0)[0], side="l")
hdim(F(0, 0)[0], F(STEM["x"], 0)[0], zp(0) + 70, fmt(STEM["x"]), ext=zp(19))
hdim(F(STEM["x"] - STEM["w"] / 2, 0)[0], F(STEM["x"] + STEM["w"] / 2, 0)[0], zp(0) + 125, fmt(STEM["w"]), ext=zp(0) + 10)
hdim(xl, xr, zp(0) + 185, f"{BOUNDS[1] - BOUNDS[0]:.2f}", ext=zp(HEAD["z"]))
mp = on_face(MESH["x"], MESH["up"], 0)
left_label(F(mp.x - MESH["a"] + 0.4, mp.z), zp(21.3), f"MESH OVAL {fmt(2 * MESH['a'])} × {fmt(2 * MESH['b'])}, {fmt(MESH['depth'])} DP")
vp = on_face(VENT["x"], VENT["up"], 0)
left_label(F(vp.x - VENT["w"] / 2, vp.z), zp(36.6), f"VENT {fmt(VENT['w'])} × {fmt(VENT['l'])}, {fmt(VENT['depth'])} DP")
left_label(F(-HEAD["w"] / 2 + 1.2, 33), zp(38.3), f"FLAT FACE {fmt(FACE['tilt_deg'])}°")

left_label(F(STEM["x"] - STEM["w"] / 2 + 0.3, 0.2), zp(2.5), f"BOTTOM EDGES R{fmt(STEM['r_bottom'])}")

# ===== RIGHT SIDE VIEW (from +X): Y right, Z up
SX = 1450
V = lambda y, z: (SX + y * S, zp(z))
text(1250, 178, "RIGHT SIDE VIEW  (from +X)", 24, True)
draw_view(VIEWS["side"], V)
chain(V(0, -0.8), V(0, ZTOP + 1))
hdim(V(BOUNDS[2], 0)[0], V(BOUNDS[3], 0)[0], zp(ZTOP) - 55, f"{BOUNDS[3] - BOUNDS[2]:.2f}", ext=zp(30) - 10)
hdim(V(-STEM["d"] / 2, 0)[0], V(STEM["d"] / 2, 0)[0], zp(0) + 70, fmt(STEM["d"]), ext=zp(0) + 10)
fpx = V(FACE["point"][1], FACE["point"][2])
line([fpx, (fpx[0], fpx[1] - 7 * S)], BLUE, 1)
text(fpx[0] + 8, zp(37.4), f"{fmt(90 - FACE['tilt_deg'])}°", 18, True, BLUE, anchor="lm")
leader(V(FACE["point"][1] - 0.2, FACE["point"][2] - 2), (V(9.0, 19)[0], zp(19)), "FLAT FACE (-Y SIDE)", anchor="lm")
leader(V(STEM["d"] / 2 - 2.2, 11), (V(9.0, 11)[0], zp(11)), f"SIDE STRIP {fmt(STRIP['w'])} WIDE,", anchor="lm")
text(V(9.0, 11)[0] + 6, zp(11) + 22, f"{fmt(STRIP['depth'])} DEEP, Z {fmt(STRIP['z0'])}..{fmt(STRIP['z1'])}", 18)

# ===== TOP VIEW (from +Z)
TS = 22.0
TXc, TYc = 1900, 1440
Tp = lambda x, y: (TXc + x * TS, TYc - y * TS)
text(1690, 1200, "TOP VIEW  (from +Z)", 22, True)
draw_view(VIEWS["top"], Tp)

# ===== tables (right column)
tx = 1720
y = table(tx, 172, "SWEEP — smooth loft of horizontal ellipses (centre on Y 0)",
          ["Z", "centre X", "a (X)", "b (Y)"], [[fmt(z), fmt(c), fmt(a), fmt(b)] for z, c, a, b in SWEEP], [110, 140, 140, 140])
y = table(tx, y + 18, "HEAD UNDERSIDE — smooth loft, ellipsoid 13 × 15 × 18 at Z 30",
          ["Z", "centre X", "a (X)", "b (Y)"], [[fmt(z), fmt(c), fmt(a), fmt(b)] for z, c, a, b in HEAD_BOTTOM], [110, 140, 140, 140])
notes = [f"STEM: stadium {fmt(STEM['w'])} (X) × {fmt(STEM['d'])} (Y), centre X {fmt(STEM['x'])}, Z 0..{fmt(STEM['z_top'])}.",
         f"FACE: plane through (0, {fmt(FACE['point'][1])}, {fmt(FACE['point'][2])}), {fmt(FACE['tilt_deg'])}° to horizontal;",
         "material on its -Y side removed. Pockets measured into the face.",
         f"MESH centred {fmt(-MESH['up'])} below, VENT {fmt(VENT['up'])} above that point, on X 0.",
         "One solid: sweep, underside and stem fused. Not hollow."]
for i, note in enumerate(notes):
    text(tx, y + 16 + i * 24, note, 15)

line([(80, 1690), (2320, 1690)], width=2)
text(90, 1712, "PART: In-ear earbud (generic name; shape and sizes from the founder's reference sheet)", 25, True)
text(90, 1752, "DRAWING: STC-CH10   |   REV B   |   7 DEC 2026   |   ALL DIMENSIONS IN MM   |   views are hidden-line projections of the reference CAD", 22, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_10.png")
print("drawing saved")
