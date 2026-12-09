"""Challenge 11: in-ear earbud built from the manufacturer's dimensional drawing (REV B).

REV B (7 Dec 2026): the founder rejected REV A (traced from a stretched marketing illustration) and
supplied the manufacturer's accessory dimensional drawing (third-angle projection, PDF). Its views
share one scale, verified by two printed dimensions: 28.2 mm = 853.5 px and 17.6 mm = 531 px at
400 dpi (30.22 px/mm). The outer-face view (width X) and the side profile (depth Y) were read row
by row from the rendered PDF; each horizontal section is the ellipse spanning both views'
extents. Two lofts keep the curve under the head: HEAD (back edge, rising underside, front with the
nozzle removed) and STEM (straight 6.45 x 7.0 section, flaring into the head). The nozzle is a
cylinder whose end, diameter and position come from the side and ear-side views; its tilt (20 deg
toward +X, 7 deg down) is estimated. That drawing omits the silicone ear tip, so the overall
size here (about 17.7 x 24.1 x 31) is smaller than the official 19.2 x 27.0 x 30.9 with the tip.
Numbers below are measured from that drawing; the drawing itself is not reproduced here. Generic part
name, our own sheet, no logo. Shape reference for testing this prototype only.

Checks: one valid solid, no self-intersection, STEP round trip within 1e-6, feature probes.
Volume CAD-derived (smooth lofts). REV A is in Git history only.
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

# (Z, centre X, half-width a in X, centre Y, half-depth b in Y), mm. Datum: stem axis X0 Y0, Z0 at the stem tip.
HEAD = [(30.94, -1.6, 1.6, 10.1, 1.6), (30.51, -1.557, 3.162, 10.225, 3.259), (30.079, -1.406, 4.062, 9.911, 4.161),
        (29.649, -1.287, 4.81, 9.604, 4.947), (29.219, -1.193, 5.412, 9.319, 5.604), (28.789, -1.105, 5.923, 9.062, 6.167),
        (28.359, -1.018, 6.368, 8.839, 6.647), (27.929, -0.932, 6.76, 8.637, 7.057), (27.498, -0.848, 7.104, 8.447, 7.421),
        (27.068, -0.767, 7.407, 8.277, 7.747), (26.638, -0.688, 7.674, 8.124, 8.041), (26.208, -0.611, 7.906, 7.979, 8.31),
        (25.778, -0.535, 8.107, 7.846, 8.55), (25.347, -0.461, 8.275, 7.731, 8.765), (24.917, -0.388, 8.415, 7.623, 8.964),
        (24.487, -0.315, 8.526, 7.52, 9.142), (24.057, -0.242, 8.609, 7.427, 9.296), (23.627, -0.176, 8.668, 7.344, 9.429),
        (23.197, -0.113, 8.701, 7.266, 9.541), (22.766, -0.049, 8.707, 7.191, 9.64), (22.336, 0.015, 8.685, 7.127, 9.724),
        (21.906, 0.079, 8.637, 7.067, 9.797), (21.476, 0.147, 8.562, 7.007, 9.861), (21.046, 0.217, 8.456, 6.95, 9.912),
        (20.615, 0.286, 8.327, 6.897, 9.949), (20.185, 0.352, 8.177, 6.846, 9.973), (19.755, 0.419, 7.994, 6.814, 9.966),
        (19.325, 0.49, 7.774, 6.902, 9.828), (18.895, 0.563, 7.521, 7.261, 9.409), (18.465, 0.638, 7.235, 7.961, 8.64),
        (18.034, 0.719, 6.895, 9.064, 7.456), (17.538, 0.795, 6.536, 10.403, 6.035), (17.273, 0.853, 6.231, 11.389, 4.983),
        (17.009, 0.917, 5.872, 11.84, 4.453), (16.479, 1.01, 5.304, 12.117, 4.002), (15.95, 1.01, 4.641, 12.359, 3.425),
        (15.42, 0.726, 4.03, 12.525, 2.672), (14.891, 0.197, 3.423, 12.641, 1.704), (14.593, 0.099, 3.326, 12.475, 0.546)]
STEM = [(21.906, 0.0, 3.226, 1.167, 3.647), (20.251, 0.0, 3.226, 0.969, 3.846), (18.597, 0.0, 3.226, 0.745, 4.07),
        (17.273, 0.0, 3.226, 0.563, 3.987), (16.479, 0.0, 3.226, 0.215, 3.673), (15.685, 0.0, 3.226, 0.083, 3.574),
        (14.891, 0.0, 3.226, 0.033, 3.524), (13.964, 0.0, 3.226, 0.017, 3.508), (12.442, 0.0, 3.226, 0.0, 3.491),
        (10.92, 0.0, 3.226, -0.017, 3.508), (9.398, 0.0, 3.226, -0.017, 3.508), (7.876, 0.0, 3.226, 0.0, 3.491),
        (6.353, 0.0, 3.226, -0.017, 3.508), (4.831, 0.0, 3.226, -0.017, 3.508), (3.309, 0.0, 3.226, 0.0, 3.491),
        (1.555, 0.083, 3.21, 0.066, 3.293), (1.059, 0.099, 2.995, 0.033, 3.127), (0.662, 0.099, 2.664, -0.017, 2.846),
        (0.331, 0.099, 2.201, -0.017, 2.383), (0.099, 0.099, 1.506, -0.017, 1.621), (0.033, 0.099, 1.009, -0.017, 1.092)]
NOZZLE = {"r": 3.2, "end": (5.1, 18.85, 20.2), "length": 6.0, "toward_x_deg": 20.0, "down_deg": 7.0,
          "mesh_r": 2.4, "mesh_depth": 0.3}
SENSOR = {"z0": 5.5, "z1": 14.1, "w": 2.8, "depth": 0.45}          # stadium recess on the stem's +X side
PORT = {"l": 2.3, "w": 0.7, "depth": 0.6}                          # slot in the stem tip

AX = cq.Vector(math.sin(math.radians(NOZZLE["toward_x_deg"])) * math.cos(math.radians(NOZZLE["down_deg"])),
               math.cos(math.radians(NOZZLE["toward_x_deg"])) * math.cos(math.radians(NOZZLE["down_deg"])),
               -math.sin(math.radians(NOZZLE["down_deg"])))
END = cq.Vector(*NOZZLE["end"])
STEM_HALF_X = STEM[8][2]
# The two top STEM sections are inset 0.25 mm at the back (inside the head): there the traced back edge
# is shared with HEAD, and coincident surfaces made the fuse invalid.


def ell(z, cx, a, cy, b):
    return cq.Wire.assembleEdges([cq.Edge.makeEllipse(a, b, pnt=cq.Vector(cx, cy, z), dir=cq.Vector(0, 0, 1),
                                                      xdir=cq.Vector(1, 0, 0))])


def build():
    # Section order top-down: the bottom-up order gave an inside-out head loft (negative volume).
    head = cq.Solid.makeLoft([ell(*s) for s in HEAD], False)
    stem = cq.Solid.makeLoft([ell(*s) for s in STEM], False)
    assert head.Volume() > 0 and stem.Volume() > 0
    nozzle = cq.Solid.makeCylinder(NOZZLE["r"], NOZZLE["length"], pnt=END - AX * NOZZLE["length"], dir=AX)
    bud = head.fuse(stem).fuse(nozzle)          # no clean(): it changed the volume by 6e-5 on STEP write
    # pockets: every cutter starts outside the surface it cuts
    bud = bud.cut(cq.Solid.makeCylinder(NOZZLE["mesh_r"], 0.6 + NOZZLE["mesh_depth"],
                                        pnt=END + AX * 0.6, dir=AX * -1))
    zc = (SENSOR["z0"] + SENSOR["z1"]) / 2
    bud = bud.cut(cq.Workplane("YZ", origin=(STEM_HALF_X + 0.6, 0, zc))
                  .slot2D(SENSOR["z1"] - SENSOR["z0"], SENSOR["w"], 90).extrude(-(0.6 + SENSOR["depth"])).val())
    bud = bud.cut(cq.Workplane("XY", origin=(0, 0, -1.0)).slot2D(PORT["l"], PORT["w"]).extrude(1.0 + PORT["depth"]).val())
    return bud


ref = build()
assert ref.isValid() and len(ref.Solids()) == 1
assert BRepAlgoAPI_Check(ref.wrapped, True, False).IsValid(), "self-intersection"
bb = ref.BoundingBox()


def state(p):
    k = BRepClass3d_SolidClassifier(ref.wrapped, gp_Pnt(p.x, p.y, p.z), 1e-7)
    return {TopAbs_IN: "in", TopAbs_OUT: "out"}.get(k.State(), "on")


probes = {
    "head centre (X 0, Y 7, Z 23)": (cq.Vector(0, 7, 23), "in"),
    "stem centre (Z 8)": (cq.Vector(0, 0, 8), "in"),
    "curve under the head is open (Y 7.2, Z 15.5)": (cq.Vector(0, 7.2, 15.5), "out"),
    "nozzle body (1.5 back from its end)": (END - AX * 1.5 + cq.Vector(0, 0, 2.8), "in"),
    "nozzle mesh recess open (0.15 deep)": (END - AX * 0.15, "out"),
    "below the mesh recess (0.6 deep)": (END - AX * 0.6, "in"),
    "sensor recess open (X 3.0, Z 9.8)": (cq.Vector(STEM_HALF_X - 0.2, 0, 9.8), "out"),
    "stem under the sensor (X 2.6)": (cq.Vector(STEM_HALF_X - 0.65, 0, 9.8), "in"),
    "tip port open (Z 0.3)": (cq.Vector(0, 0, 0.3), "out"),
}
results = {n: state(p) for n, (p, _) in probes.items()}
assert all(results[n] == w for n, (_, w) in probes.items()), results

volume = ref.Volume(tol=1e-10)
out = ROOT / "outputs/reference/challenge_11"
out.mkdir(parents=True, exist_ok=True)
cq.exporters.export(ref, str(out / "blank.step"), exportType="STEP", unit="MM")
tol = min(0.01, max(0.001, 1e-4 * bb.DiagonalLength))
ref.exportStl(str(out / "blank.stl"), tolerance=tol, angularTolerance=0.1, relative=False)
remove_collapsed_triangles(out / "blank.stl")
back = cq.importers.importStep(str(out / "blank.step")).val()
assert back.isValid() and abs(back.Volume(tol=1e-10) - volume) < 1e-6 * volume
B = (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)
r2 = lambda v: round(v, 2)
key = {"part": "In-ear earbud from the manufacturer's dimensional drawing (Challenge 11 REV B)", "units": "mm", "level": "full",
       "source": "outer-face and side views of the manufacturer's accessory dimensional drawing (third-angle), scale "
                 "30.22 px/mm at 400 dpi from its 28.2 and 17.6 mm dimensions; ear tip not in that drawing",
       "datum": "X0 Y0 on the stem axis, Z0 at the stem tip; +Y toward the ear (nozzle), X across the outer face",
       "head_sections_z_cx_a_cy_b": HEAD, "stem_sections_z_cx_a_cy_b": STEM, "nozzle": NOZZLE,
       "stem_sensor_recess": SENSOR, "tip_port": PORT,
       "reference": {"bounds_mm": [[r2(B[0]), r2(B[1])], [r2(B[2]), r2(B[3])], [r2(B[4]), r2(B[5])]],
                     "center_x_mm": r2((B[0] + B[1]) / 2), "center_y_mm": r2((B[2] + B[3]) / 2), "volume_mm3": volume,
                     "volume_note": "CAD-derived (smooth lofts)", "feature_probes": results}}
(ROOT / "examples/benchmarks/challenge_11_expected.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
print(f"reference OK: {r2(bb.xlen)} x {r2(bb.ylen)} x {r2(bb.zlen)} mm, volume {volume:.2f} mm3")

# ---------------------------------------------------------------- drawing
VIEWS = {"front": project(ref, (0, -1, 0), (1, 0, 0)),     # outer face (from -Y)
         "side": project(ref, (1, 0, 0), (0, 1, 0)),       # from +X: +Y (nozzle) right
         "rear": project(ref, (0, 1, 0), (-1, 0, 0))}      # ear side (from +Y): nozzle toward you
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


def leader(a, b, label, size=17, anchor="lm"):
    line([a, b], width=2)
    head(a, math.atan2(a[1] - b[1], a[0] - b[0]))
    text(b[0] + (6 if anchor == "lm" else -6), b[1], label, size, anchor=anchor)


def hdim(x1, x2, y, label, ext=None):
    if ext is not None:
        for x in (x1, x2):
            line([(x, ext), (x, y + (9 if y > ext else -9))], GRAY, 1)
    arrow((x1, y), (x2, y))
    text((x1 + x2) / 2, y - 5, label, 19, anchor="mb")


def vdim(y1, y2, x, label, ext=None, side="r"):
    if ext is not None:
        for y in (y1, y2):
            line([(ext, y), (x + (9 if x > ext else -9), y)], GRAY, 1)
    arrow((x, y1), (x, y2))
    text(x + (8 if side == "r" else -8), (y1 + y2) / 2, label, 19, anchor="lm" if side == "r" else "rm")


def draw_view(lines, to_px):
    for smooth, pl in lines:
        line([to_px(*p) for p in pl], LIGHT if smooth else INK, 1 if smooth else 3)


def table(x, y, title, rows, size=12, rh=17):
    widths = [64, 74, 64, 74, 64]
    text(x, y, title, 15, True)
    y += 20
    for i, h_ in enumerate(["Z", "cX", "a", "cY", "b"]):
        text(x + sum(widths[:i]) + 5, y + 3, h_, size, True)
    for r, row in enumerate(rows):
        yy = y + (r + 1) * rh
        if r % 2 == 0:
            dr.rectangle((x, yy, x + sum(widths), yy + rh), fill="#f2f5f8")
        for i, v in enumerate(row):
            text(x + sum(widths[:i]) + 5, yy + 3, fmt(round(v, 2)), size)
    line([(x, y), (x + sum(widths), y)], GRAY, 1)
    line([(x, y + (len(rows) + 1) * rh), (x + sum(widths), y + (len(rows) + 1) * rh)], GRAY, 1)
    return y + (len(rows) + 1) * rh


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 11  (REV B)", 40, True)
text(90, 96, "In-ear earbud, one smooth solid — sections measured from the manufacturer's dimensional drawing (outer-face and side views)",
     24, color=GRAY)
line([(80, 145), (2320, 145)], width=2)
S = 26.0
Z0 = 1180
zp = lambda z: Z0 - z * S
FX, SX, RX = 400, 1050, 1640
F = lambda x, z: (FX + x * S, zp(z))
V = lambda y, z: (SX + y * S, zp(z))
for x0, title in ((140, "OUTER FACE  (from -Y)"), (820, "RIGHT SIDE  (from +X)"), (1430, "EAR SIDE  (from +Y)")):
    text(x0, 190, title, 22, True)
draw_view(VIEWS["front"], F)
draw_view(VIEWS["side"], V)
draw_view(VIEWS["rear"], lambda u, v: (RX + u * S, zp(v)))
hdim(F(B[0], 0)[0], F(B[1], 0)[0], zp(B[5]) - 50, f"{bb.xlen:.2f}", ext=zp(23))
hdim(F(-STEM_HALF_X, 0)[0], F(STEM_HALF_X, 0)[0], zp(0) + 55, f"{2 * STEM_HALF_X:.2f}", ext=zp(0) + 10)
vdim(zp(B[5]), zp(0), F(B[0], 0)[0] - 50, f"{bb.zlen:.2f}", ext=F(B[0] + 4, 0)[0], side="l")
hdim(V(B[2], 0)[0], V(B[3], 0)[0], zp(B[5]) - 50, f"{bb.ylen:.2f}", ext=zp(21))
hdim(V(-3.5, 0)[0], V(3.5, 0)[0], zp(0) + 55, "7", ext=zp(0) + 10)
vdim(zp(END.z), zp(0), V(B[3], 0)[0] + 50, fmt(END.z), ext=V(END.y - 0.5, 0)[0])
leader(V(END.y, END.z + 3.3), (V(B[3] + 1, 29)[0], zp(29)), f"NOZZLE Ø{fmt(2 * NOZZLE['r'])}", anchor="lm")
text(V(B[3] + 1, 29)[0] + 6, zp(29) + 21, f"mesh Ø{fmt(2 * NOZZLE['mesh_r'])}, {fmt(NOZZLE['mesh_depth'])} deep", 16)
leader(V(0, 12), (V(-9, 12)[0], zp(12)), "SENSOR RECESS", anchor="rm")
text(V(-9, 12)[0] - 6, zp(12) + 21, f"{fmt(SENSOR['w'])} × {fmt(SENSOR['z1'] - SENSOR['z0'])}, {fmt(SENSOR['depth'])} deep", 16, anchor="rm")
leader(V(0, 0.3), (V(-9, -1.2)[0], zp(-1.2)), f"TIP PORT {fmt(PORT['l'])} × {fmt(PORT['w'])}", anchor="rm")
leader(V(7.2, 15.2), (V(9, 9)[0], zp(9)), "curve under the head", anchor="lm")
y = table(1990, 175, "HEAD sections (mm)", HEAD)
y = table(1990, y + 14, "STEM sections (mm)", STEM)
notes = ["Ellipse per section: centre (cX, cY) at height Z,", "half-width a in X, half-depth b in Y.",
         "HEAD and STEM: smooth lofts, top-down; fused.", f"NOZZLE: Ø{fmt(2 * NOZZLE['r'])}, end centre {NOZZLE['end']},",
         f"axis +Y turned {fmt(NOZZLE['toward_x_deg'])}° to +X, {fmt(NOZZLE['down_deg'])}° down.", "Ear tip not included."]
for i, n in enumerate(notes):
    text(1990, y + 12 + i * 20, n, 14)
line([(80, 1690), (2320, 1690)], width=2)
text(90, 1712, "PART: In-ear earbud (generic name; sections measured from the manufacturer's dimensional drawing)", 24, True)
text(90, 1752, "DRAWING: STC-CH11   |   REV B   |   7 DEC 2026   |   ALL DIMENSIONS IN MM   |   datum: stem axis, Z0 at the stem tip", 22, color=GRAY)
im.save(ROOT / "examples/drawings/challenge_11.png")
print("drawing saved")
