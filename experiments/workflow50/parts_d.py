"""Group d: smooth, free-form product shapes. See README.md for the part format."""
import math

import cadquery as cq
import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepLib import BRepLib
from OCP.GeomAbs import GeomAbs_Shape
from scipy.interpolate import CubicSpline, PchipInterpolator

V = cq.Vector


# ---------- shared helpers ----------
def bow(at, slope, t0, t1):
    """One cubic Bezier piece (within 0.03 %) of an ellipse given by point and slope functions, angles in degrees."""
    t0, t1 = math.radians(t0), math.radians(t1)
    k = 4 / 3 * math.tan((t1 - t0) / 4)
    return cq.Edge.makeBezier([at(t0), at(t0) + slope(t0) * k, at(t1) - slope(t1) * k, at(t1)])


def oval(centre, across, up, a, b, join=40):
    """Ellipse, half-size a along `across` and b along `up`, any orientation. Single-span pieces that meet
    away from the extremes: the hidden-line tool loses the outline of surfaces lofted from many-knot splines."""
    at = lambda t: centre + across * (a * math.cos(t)) + up * (b * math.sin(t))
    slope = lambda t: up * (b * math.cos(t)) - across * (a * math.sin(t))
    if not join:                                        # one closed spline instead
        return cq.Wire.assembleEdges([cq.Edge.makeSpline([at(math.pi * i / 12) for i in range(24)], periodic=True)])
    return cq.Wire.assembleEdges([bow(at, slope, q, q + 90) for q in range(join, 360, 90)])


def rrect(z, w, d, r):
    """Horizontal rounded rectangle wire at height z."""
    x, y, k = w / 2, d / 2, r * (1 - math.sqrt(0.5))
    p = lambda a, b: V(a, b, z)
    L, A = cq.Edge.makeLine, cq.Edge.makeThreePointArc
    return cq.Wire.assembleEdges([
        L(p(-x + r, -y), p(x - r, -y)), A(p(x - r, -y), p(x - k, -y + k), p(x, -y + r)),
        L(p(x, -y + r), p(x, y - r)), A(p(x, y - r), p(x - k, y - k), p(x - r, y)),
        L(p(x - r, y), p(-x + r, y)), A(p(-x + r, y), p(-x + k, y - k), p(-x, y - r)),
        L(p(-x, y - r), p(-x, -y + r)), A(p(-x, -y + r), p(-x + k, -y + k), p(-x + r, -y))])


def table(stations):
    """Smooth, overshoot-free interpolation of the columns after the first one."""
    a = np.array(stations, float)
    return PchipInterpolator(a[:, 0], a[:, 1:])


def loft(wires):
    return cq.Solid.makeLoft(wires, False)


def spine_loft(points, sizes, cap0=0.0, cap1=0.0, n=16, join=40):
    """Ovals square to a smooth 3D spine. sizes: (fraction, width across, height up); caps round the ends."""
    pts = np.array(points, float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    path, size, total = CubicSpline(s, pts), table(sizes), s[-1]
    rows = [(f, 1.0) for f in np.linspace(cap0 / total, 1 - cap1 / total, n)]
    turns = [math.radians(a) for a in (25, 48, 66, 78)]
    if cap0:
        rows = [((cap0 - cap0 * math.sin(t)) / total, math.cos(t)) for t in reversed(turns)] + rows
    if cap1:
        rows += [(1 - (cap1 - cap1 * math.sin(t)) / total, math.cos(t)) for t in turns]
    wires = []
    for f, k in rows:
        c, t = V(*path(f * total)), V(*path(f * total, 1)).normalized()
        across = t.cross(V(0, 0, 1)).normalized() if abs(t.z) < 0.9 else V(0, 1, 0)
        if abs(t.z) >= 0.9:
            across = (across - t * across.dot(t)).normalized()
        up = across.cross(t)
        w, h = size(f)
        wires.append(oval(c, across, up, w / 2 * k, h / 2 * k, join))
    return loft(wires)


def rod(p, direction, r, length):
    return cq.Solid.makeCylinder(r, length, V(*p), V(*direction))


def bar(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def slot(cx, cy, length, width, z0, z1):
    return cq.Workplane("XY", origin=(cx, cy, z0)).slot2D(length, width).extrude(z1 - z0).val()


def seat(shape, mark=True):
    shape = shape.val() if isinstance(shape, cq.Workplane) else shape
    if mark:
        mark_smooth(shape)
    b = shape.BoundingBox()
    return shape.moved(cq.Location(V(-b.center.x, -b.center.y, -b.zmin)))


def mark_smooth(shape):
    BRepLib.EncodeRegularity_s(shape.wrapped, 0.05)     # mark tangent edges as smooth for the drawing
    curved = [f for f in shape.Faces() if f.geomType() == "BSPLINE"]
    for i, f in enumerate(curved):                      # it misses some seams between loft faces
        for g in curved[:i]:
            for e in f.Edges():
                if any(e.isSame(o) for o in g.Edges()):
                    m = e.positionAt(0.5)
                    if f.normalAt(m).getAngle(g.normalAt(m)) < 0.06:
                        BRep_Builder().Continuity(e.wrapped, f.wrapped, g.wrapped, GeomAbs_Shape.GeomAbs_G1)


# ---------- d01 screwdriver handle ----------
SD = [(0, 10), (6, 14.5), (20, 17), (45, 16), (75, 15), (92, 11), (104, 13), (112, 13)]


def screwdriver():
    r = PchipInterpolator(*zip(*SD))
    xs = sorted(set(np.linspace(0, 104, 27)) | {x for x, _ in SD if x <= 104})
    pts = [(x - 56, float(r(x))) for x in xs]
    body = (cq.Workplane("XZ").moveTo(-56, 0).lineTo(*pts[0]).spline(pts[1:], includeCurrent=True)
            .lineTo(56, 13).lineTo(56, 0).close().revolve(360, (0, 0, 0), (1, 0, 0)))
    for k in range(6):
        a = math.radians(60 * k)
        body = body.cut(cq.Workplane(obj=rod((-70, 18.5 * math.cos(a), 18.5 * math.sin(a)), (1, 0, 0), 5, 112)))
    body = body.cut(cq.Workplane("YZ", origin=(56 - 48, 0, 0)).polygon(6, 8 / math.cos(math.pi / 6)).extrude(60))
    body = body.cut(cq.Workplane(obj=rod((-43, -30, 0), (0, 1, 0), 3.5, 60)))
    return seat(body)


# ---------- d02 door lever ----------
def door_lever():
    rose = cq.Workplane("XZ").circle(27).extrude(10).faces("<Y").edges().fillet(2.5).val()
    neck = (cq.Workplane("XY").moveTo(0, -8).lineTo(15, -8).spline([(10.5, -20), (9.5, -34), (9.5, -50)], includeCurrent=True)
            .lineTo(0, -50).close().revolve(360, (0, 0, 0), (0, 1, 0)).val())
    lever = spine_loft([(-15, -50, 0), (10, -50, 0), (45, -50, 3), (80, -50, 0), (105, -48, -4), (121, -38, -5), (126.3, -22, -5)],
                       [(0, 18, 24), (0.25, 16, 22), (0.55, 11, 17), (0.8, 11, 23), (1, 9, 18)], 10, 4, 18, join=15)
    body = lever.fuse(neck).fuse(rose)
    body = body.cut(bar(-4, 4, -30, 1, -4, 4))
    for z in (-20, 20):
        body = body.cut(rod((0, 1, z), (0, -1, 0), 2.25, 20))
    return seat(body.clean())


# ---------- d03 perfume bottle ----------
PB = [(0, 60, 36, 8), (20, 70, 40, 12), (45, 74, 42, 14), (65, 64, 38, 14), (80, 40, 28, 12)]


def perfume():
    size = table(PB)
    out = loft([rrect(z, *map(float, size(z))) for z in (0, 6, 13, 20, 28, 36, 45, 52, 58, 65, 70, 75, 80)])
    inner = loft([rrect(z, *(float(v) - k for v, k in zip(size(z), (6, 6, 3)))) for z in (5, 13, 20, 28, 36, 45, 52, 58, 65, 70, 76)])
    out = out.intersect(bar(-50, 50, -20, 20, -1, 90))
    out = out.fuse(rod((0, 0, 79), (0, 0, 1), 9, 15)).fuse(rod((0, 0, 80), (0, 0, 1), 11, 3))
    return seat(out.cut(inner).cut(rod((0, 0, 70), (0, 0, 1), 5, 30)))


# ---------- d04 oval vase ----------
def vase():
    size = table([(0, 74, 50), (70, 116, 76), (150, 54, 36), (180, 82, 56)])
    zs = [0, 12, 25, 40, 55, 70, 85, 100, 115, 130, 142, 150, 158, 166, 173, 180]
    ring = lambda z, less=0: oval(V(0, 0, z), V(1, 0, 0), V(0, 1, 0), *((v / 2 - less) for v in size(z)))
    return seat(loft([ring(z) for z in zs]).cut(loft([ring(z, 4) for z in [7, 16] + zs[2:]])))


# ---------- d05 TV remote ----------
TR = [(-90, 46, 15), (-45, 46, 22), (10, 40, 14), (60, 46, 15), (90, 46, 12)]


def d_section(x, w, t):
    """Flat top at Z=22 with R3 top corners; the underside is a half ellipse."""
    h, r, k = w / 2, 3, 3 * (1 - math.sqrt(0.5))
    p = lambda y, z: V(x, y, z)
    at = lambda a: p(h * math.cos(a), 19 - (t - 3) * math.sin(a))
    slope = lambda a: p(-h * math.sin(a), -(t - 3) * math.cos(a)) - V(x, 0, 0)
    return cq.Wire.assembleEdges([
        cq.Edge.makeLine(p(-h + r, 22), p(h - r, 22)),
        cq.Edge.makeThreePointArc(p(h - r, 22), p(h - k, 22 - k), p(h, 19)),
        bow(at, slope, 0, 60), bow(at, slope, 60, 120), bow(at, slope, 120, 180),
        cq.Edge.makeThreePointArc(p(-h, 19), p(-h + k, 22 - k), p(-h + r, 22))])


def remote():
    size = table(TR)
    body = loft([d_section(x, *map(float, size(x))) for x in (-90, -78, -66, -55, -45, -35, -24, -12, 0, 10, 22, 35, 48, 60, 75, 90)])
    body = body.intersect(cq.Workplane("XY").box(180, 46.1, 60).edges("|Z").fillet(14).val())
    body = body.fuse(rod((36, 0, 20), (0, 0, 1), 16, 3))
    body = body.cut(cq.Workplane("XY", origin=(36, 0, 21.5)).circle(8).circle(6.5).extrude(5).val())
    for x in (6, -11, -28):
        for y in (-9, 9):
            body = body.fuse(rod((x, y, 20), (0, 0, 1), 4.5, 3.5))
    body = body.fuse(slot(70, 0, 16, 7, 20, 23.5))
    return seat(body.cut(bar(89, 95, -7, 7, 14, 19)))


# ---------- d06 joystick grip ----------
def joystick():
    size = table([(8, 0, 17, 15), (40, 2, 20, 17), (80, 6, 18, 16), (112, 11, 21, 18), (138, 15, 19, 17)])
    rows = [(z, 1.0) for z in (8, 18, 29, 40, 53, 66, 80, 91, 102, 112, 121, 130, 138)]
    rows += [(138 + 12 * math.sin(math.radians(a)), math.cos(math.radians(a))) for a in (25, 46, 62)]
    wires = []
    for z, k in rows:
        x, a, b = map(float, size(min(z, 138)))
        wires.append(oval(V(x, 0, z), V(1, 0, 0), V(0, 1, 0), a * k, b * k))
    grip = loft(wires)
    for z in (30, 49, 68, 87):                          # finger grooves, 4 deep, on the +X side
        x, a, _ = map(float, size(z))
        grip = grip.cut(rod((x + a - 4 + 11, -30, z), (0, 1, 0), 11, 60))
    base = cq.Workplane("XY").circle(36).extrude(10).faces(">Z").edges().fillet(3).val()
    body = grip.fuse(base)
    trigger = bar(24, 44, -5, 5, 100, 124).cut(rod((50, -10, 110), (0, 1, 0), 12, 20))
    body = body.fuse(trigger).fuse(rod((14, 0, 140), (0, 0, 1), 7, 13))
    body = body.fuse(rod((0, 0, 126), (-1, 0, 0.0), 5.5, 9))
    body = body.cut(rod((0, 0, -1), (0, 0, 1), 11, 41))
    for a in (45, 135, 225, 315):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        body = body.cut(rod((29 * c, 29 * s, -1), (0, 0, 1), 2.5, 20))
    return seat(body)


# ---------- d07 soap dish ----------
def soap_dish():
    X, Y = V(1, 0, 0), V(0, 1, 0)
    side = table([(0, 96, 62), (10, 112, 76), (20, 124, 86), (28, 130, 90)])
    bowl = table([(12, 72, 40), (20, 102, 66), (28, 114, 74)])
    out = loft([oval(V(0, 0, z), X, Y, *(side(z) / 2)) for z in (0, 5, 10, 15, 20, 24, 28)])
    cup = loft([oval(V(0, 0, z), X, Y, *(bowl(z) / 2)) for z in (12, 16, 20, 24, 28, 28.01)])
    out = out.cut(cup)
    for x in (-24, -12, 0, 12, 24):
        out = out.cut(cq.Workplane("XY", origin=(x, 0, -1)).transformed(rotate=(0, 0, 90)).slot2D(24, 5).extrude(20).val())
    return seat(out.cut(rod((40, 0, 32), (1, 0, 0), 11, 40)))


# ---------- d08 kettle handle ----------
def kettle_handle():
    spine = [(-62, 0, 4), (-64, 0, 30), (-50, 0, 60), (-18, 0, 76.11), (18, 0, 76.11), (50, 0, 60), (64, 0, 30), (62, 0, 4)]
    pts = np.array(spine, float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    path = CubicSpline(s, pts)
    size = table([(0, 22, 12), (0.25, 22, 14), (0.5, 32, 20), (0.75, 22, 14), (1, 22, 12)])
    wires = []
    for f in np.linspace(0, 1, 25):
        c, t = V(*path(f * s[-1])), V(*path(f * s[-1], 1)).normalized()
        w, h = size(f)
        wires.append(oval(c, V(0, 1, 0), t.cross(V(0, 1, 0)), w / 2, h / 2, join=0))
    body = loft(wires)
    for x in (-30, -10, 10, 30):                        # finger waves under the grip
        z = float(path(s[-1] / 2 + x)[2]) - 10
        body = body.cut(rod((x, -30, z - 9), (0, 1, 0), 12, 60))
    for side in (-1, 1):
        foot = cq.Workplane("XY", origin=(side * 70, 0, 0)).slot2D(50, 28).extrude(8).val()
        foot = foot.cut(rod((side * 84, 0, -1), (0, 0, 1), 3, 20)).cut(
            cq.Solid.makeCone(3, 6, 3, V(side * 84, 0, 5), V(0, 0, 1)))
        body = body.fuse(foot)
    return seat(body, mark=False)


# ---------- d09 razor handle ----------
def razor():
    path = [(0, 0, 0), (25, 0, 5), (50, 0, 7), (80, 0, 5), (105, 0, 9), (126, 0, 20.38)]
    body = spine_loft(path, [(0, 13, 9), (0.18, 16, 11), (0.42, 12, 8), (0.65, 18, 13), (0.85, 12, 8), (1, 10, 7)], 6, 0, 20)
    body = body.fuse(rod((127, -17, 21.38), (0, 1, 0), 5, 34))
    top = CubicSpline([p[0] for p in path], [p[2] for p in path])
    thick = table([(0, 9), (0.18, 11), (0.42, 8), (0.65, 13), (0.85, 8), (1, 7)])
    for x in (72, 77, 82, 87, 92):                      # cut 1 deep into the top of the thumb pad
        body = body.cut(rod((x, -20, float(top(x)) + float(thick(x / 126)[0]) / 2 + 0.5), (0, 1, 0), 1.5, 40))
    body = body.cut(rod((127, -20, 21.38), (0, 1, 0), 1.75, 40))
    return seat(body)


# ---------- d10 game controller upper shell ----------
def pad_body(less):
    """Slab with rounded ends plus two grips; every half-size is reduced by `less`."""
    mid = table([(0, 58, 40), (26, 57, 39), (52, 50, 34)])
    turns = [math.radians(a) for a in (0, 25, 47, 65, 78)]
    half = [(x, 1.0) for x in (10, 20, 30, 41)] + [(52 + (22 - less) * math.sin(a), math.cos(a)) for a in turns]
    rows = [(-x, k) for x, k in reversed(half)] + [(0, 1.0)] + half
    slab = loft([oval(V(x, 14, 0), V(0, 1, 0), V(0, 0, 1), *((mid(min(abs(x), 52)) / 2 - less) * k)) for x, k in rows])
    pts = np.array([(44, 20), (51, 0), (60, -26), (65.93, -49.75)], float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    path, size = CubicSpline(s, pts), table([(0, 32, 28), (0.35, 40, 38), (0.75, 34, 38), (1, 30, 32)])
    rows = [(f, 1.0) for f in np.linspace(0, 0.82, 9)]
    rows += [(0.82 + (0.18 - less / s[-1]) * math.sin(a), math.cos(a)) for a in map(math.radians, (25, 48, 66, 80))]
    for side in (-1, 1):
        wires = []
        for f, k in rows:
            x, y = path(f * s[-1])
            tx, ty = path(f * s[-1], 1)
            t = V(side * tx, ty, 0).normalized()
            w, h = (size(f) / 2 - less) * k
            wires.append(oval(V(side * x, y, 0), t.cross(V(0, 0, 1)), V(0, 0, 1), w, h))
        slab = slab.fuse(loft(wires))
    return slab


def controller():
    shell = pad_body(0).intersect(bar(-120, 120, -120, 120, 0, 80))
    for x in (-20, 20):
        shell = shell.fuse(rod((x, 0, 10), (0, 0, 1), 13, 13))
    shell = shell.cut(pad_body(2.5).intersect(bar(-120, 120, -120, 120, -1, 80)))
    for x in (-42, 42):
        post = rod((x, 5, 0), (0, 0, 1), 4, 30).intersect(pad_body(1.2)).cut(rod((x, 5, -1), (0, 0, 1), 1.5, 11))
        shell = shell.fuse(post)
    for x in (-20, 20):
        shell = shell.cut(rod((x, 0, 5), (0, 0, 1), 10, 40))
    for w, h in ((22, 7), (7, 22)):
        shell = shell.cut(bar(-46 - w / 2, -46 + w / 2, 24 - h / 2, 24 + h / 2, 5, 40))
    for dx, dy in ((8, 0), (-8, 0), (0, 8), (0, -8)):
        shell = shell.cut(rod((46 + dx, 24 + dy, 5), (0, 0, 1), 4, 40))
    return seat(shell.cut(slot(0, 30, 18, 6, 5, 40)))


PARTS = [
    dict(id="d01", title="Screwdriver handle", level="complex", family="organic", style="clean", build=screwdriver,
         views=["front", "side", "section"], hidden=False,
         dims=[("front", (-56, 0), (56, 0), 70, "112"), ("front", (-56, 34), (-43, 34), -45, "13"),
               ("side", (-17, 0), (17, 0), 70, "Ø34"),
               ("section", (8, 0), (56, 0), 70, "48")],
         leaders=[("front", (-43, 17), (-110, 190), "Ø7 THRU"), ("section", (56, 21), (70, -110), "HEX 8 A/F")],
         notes=["BODY = REVOLVED SMOOTH CURVE, SOLID. X FROM THE REAR (LEFT) END:",
                "X 0: Ø20    6: Ø29    20: Ø34    45: Ø32    75: Ø30    92: Ø22    104 TO 112: Ø26",
                "6 FLUTES R5, EQUALLY SPACED, CENTRES 18.5 FROM AXIS,",
                "PARALLEL TO AXIS, RUN OUT AT BOTH ENDS.  HEX HOLE 48 DEEP, BLIND"],
         brief="Solid plastic screwdriver handle lying along X, 112 long, largest diameter 34. The body is a smooth curve "
               "revolved about the long axis. Diameters measured from the rear (left, -X) end: 20 at 0 (small flat rear face), "
               "29 at 6, 34 at 20, 32 at 45, 30 at 75, 22 at 92 (waist), 26 at 104, then a plain Ø26 cylinder from 104 to 112 "
               "(front face, +X). Six straight grip flutes, equally spaced 60 degrees apart, cut by cylinders of radius 5 whose "
               "centre lines are parallel to the axis at 18.5 from it, so they are 3.5 deep at the Ø34 and fade out by themselves "
               "near the rear end and before the waist. One flute faces straight sideways (+Y), so the top and bottom are full Ø34. "
               "Blind hexagonal blade socket 8 across flats, 48 deep from the front face, on the axis, flat bottom, a hex corner "
               "pointing sideways (+Y). Ø7 hanging hole straight through sideways (along Y) on the axis, 13 from the rear end. Otherwise solid."),
    dict(id="d02", title="Door lever handle", level="complex", family="organic", style="hand", build=door_lever,
         views=["front", "top"],
         dims=[("top", (-79, -29), (79, -29), 45, "158"), ("front", (-79, 0), (-79, 54), -70, "54")],
         leaders=[("front", (-52, 47), (190, -70), "2 screw holes 4.5"), ("top", (74, 0), (-60, -170), "end turns back to the door"),
                  ("top", (-28, 24), (110, -50), "round rose, 10 thick")],
         notes=["lever is a smooth oval bar, thinner in the middle"],
         brief="Solid cast door lever. Door side is +Y (back), the user looks from -Y. Overall 158 along X, 59 out from the door (Y), "
               "54 high (Z). Round rose (wall plate) Ø54 x 10 thick with a 2.5 radius on its front edge, at the left end, back face flat on the door. "
               "Two Ø4.5 through screw holes in the rose, 20 above and 20 below its centre. A round neck stands out from the rose centre: "
               "Ø30 at the rose, curving smoothly to Ø19 about 25 out and staying Ø19 to the lever, whose centre line is 50 from the door. "
               "The lever is a solid oval (elliptical) bar with a smoothly changing section. It starts with a rounded end 15 left of the rose centre, "
               "runs right parallel to the door, rises 3 at 45 from the rose centre, is level again at 80, drops 5 by the end, and the last part curls back towards "
               "the door: centre line 48 from the door at 105, 38 at 121, and ends 22 from the door at 126. Oval sizes (thickness away from door x height): "
               "18 x 24 at the start, 16 x 22 a quarter along, 11 x 17 (thinnest) at 55 %, 11 x 23 (flat paddle) at 80 %, 9 x 18 at the tip; tip rounded over the last 4. "
               "Hidden: a blind square spindle socket 8 x 8 in the centre of the rose back face, 30 deep, sides upright and level. Not hollow otherwise."),
    dict(id="d03", title="Perfume bottle", level="medium", family="organic", style="clean", build=perfume,
         views=["front", "side", "top", "section"], hidden=False,
         dims=[("front", (-37, 0), (37, 0), 70, "74"), ("front", (-37, 0), (-37, 80), -60, "80"), ("front", (-37, 0), (-37, 94), -130, "94"),
               ("side", (-20, 0), (20, 0), 70, "40"),
               ("section", (37, 0), (37, 45), 60, "45")],
         leaders=[("front", (9, 90), (120, -50), "NECK Ø18"), ("front", (11, 81.5), (150, 10), "RING Ø22 x 3"),
                  ("section", (5, 90), (150, -40), "BORE Ø10"), ("top", (0, -20), (50, 130), "LABEL FLATS 40 APART")],
         notes=["ROUNDED-RECTANGLE SECTIONS, SMOOTH LOFT.  Z: WIDTH x DEPTH, CORNER R",
                "0: 60x36 R8    20: 70x40 R12    45: 74x42 R14    65: 64x38 R14    80: 40x28 R12",
                "HOLLOW, WALL 3, FLOOR 5, INNER ROOF AT Z 76"],
         brief="Hollow glass perfume bottle, 94 high. The body is a smooth loft through horizontal rounded rectangles centred on the axis "
               "(width X x depth Y, corner radius): 60 x 36 R8 at Z=0, 70 x 40 R12 at 20, 74 x 42 R14 at 45 (widest), 64 x 38 R14 at 65, 40 x 28 R12 at 80 "
               "(flat top of the shoulder). Front and back are then cut flat 20 from the centre, giving two label flats 40 apart around the widest zone. "
               "On the shoulder a ring Ø22 from Z=80 to 83 and a neck Ø18 up to Z=94. Hollow inside: the cavity follows the outer loft 3 inside it "
               "(each section 6 smaller in width and depth, corner radius 3 smaller), from Z=5 (floor 5 thick) to Z=76, then a plain Ø10 bore "
               "through the neck to the open top. Wall behind the label flats goes down to 2."),
    dict(id="d04", title="Vase", level="simple", family="organic", style="hand", build=vase, views=["front", "side"],
         dims=[("front", (-58, 0), (58, 0), 80, "116"), ("front", (-58, 0), (-58, 180), -80, "180"),
               ("side", (-38, 0), (38, 0), 80, "76")],
         leaders=[("front", (27, 150), (150, -10), "neck 54")],
         notes=["oval from above, smooth curve all the way up"],
         brief="Hollow ceramic vase, open at the top, 180 high. Horizontal sections are true ellipses centred on one vertical axis, joined by one smooth curve "
               "(width X x depth Y): 74 x 50 at the base Z=0, 116 x 76 at Z=70 (belly, widest), 54 x 36 at Z=150 (neck, narrowest), 82 x 56 at the rim Z=180. "
               "Hollow with a 4 wall everywhere (inside ellipse is 8 smaller each way) and a 7 thick floor; the rim is cut flat and the whole mouth is open. "
               "Flat underside, no foot ring, no holes."),
    dict(id="d05", title="TV remote, curved back", level="complex", family="organic", style="clean", build=remote,
         views=["front", "side", "top"], hidden=False,
         dims=[("front", (-90, 0), (90, 0), 55, "180"), ("front", (-90, 0), (-90, 22), -60, "22"),
               ("side", (-23, 0), (23, 0), 55, "46"),
               ("top", (-90, -23), (36, -23), 70, "126"), ("top", (-90, -23), (70, -23), 125, "160"),
               ("top", (-28, 23), (-11, 23), -60, "17"), ("top", (-11, 23), (6, 23), -60, "17"), ("top", (6, 23), (36, 23), -60, "30"),
               ("top", (-90, -9), (-90, 9), -60, "18")],
         leaders=[("top", (47.3, -11.3), (300, 130), "RING Ø32, 1 HIGH"), ("top", (75, 3.5), (130, -120), "BUTTON 16x7, 1.5 HIGH"),
                  ("top", (-28, 13.5), (-130, -110), "6x Ø9, 1.5 HIGH"),
                  ("side", (7, 16), (150, -110), "WINDOW 14x5, 1 DEEP")],
         notes=["TOP FACE FLAT, LONG TOP EDGES R3, PLAN CORNERS R14. UNDERSIDE = HALF ELLIPSE ACROSS THE WIDTH. SOLID.",
                "X FROM LEFT END: WIDTH x THICKNESS.   0: 46x15    45: 46x22    100: 40x14    150: 46x15    180: 46x12",
                "GROOVE IN RING: OUTSIDE Ø16, INSIDE Ø13, 0.5 INTO TOP FACE"],
         brief="Solid (not hollow) TV remote body lying along X, 180 long, 46 wide, main top face flat at 22 above the lowest point; buttons rise to 23.5. "
               "Every cross-section across the length has a flat top with R3 corners, and below that a half-ellipse underside as wide as the body. "
               "Width / total thickness measured from the left (-X) end: 46/15 at 0, 46/22 at 45 (belly, deepest, for the palm), 40/14 at 100 (waist), "
               "46/15 at 150, 46/12 at 180, all joined smoothly. The four corners seen from above are R14. On top: a round pad Ø32 raised 1, centred 126 from the left end, "
               "with a circular groove Ø16 outside, Ø13 inside, cut 1.5 down from the pad top (0.5 into the top face). Six round buttons Ø9 raised 1.5 "
               "in two rows 18 apart, at 62, 79 and 96 from the left end. One pill-shaped power button 16 x 7 raised 1.5 along the length, 160 from the left end. "
               "An infrared window 14 wide x 5 high, 1 deep, in the right end face, from 14 to 19 above the underside. No battery door."),
    dict(id="d06", title="Joystick grip", level="complex", family="organic", style="hand", build=joystick, views=["front", "side"],
         dims=[("front", (-40, 0), (32, 0), 90, "72 dia"), ("front", (-40, 0), (-40, 153), -100, "153")],
         leaders=[("front", (40, 118), (90, -50), "trigger"), ("front", (12, 152), (150, -30), "button 14 dia"),
                  ("front", (18, 49), (170, 0), "4 finger grooves"), ("side", (30, 9), (90, -120), "4 holes 5 dia")],
         notes=["grip leans forward, oval section"],
         brief="Solid moulded joystick grip standing on a round flange. Forward is +X. Overall 80 x 72 x 153 high. Flange Ø72 x 10 thick, top edge radius 3, "
               "four Ø5 through holes on a Ø58 circle at 45 degrees to the axes. The grip rises from the flange with horizontal elliptical sections whose centres "
               "lean forward; measured from the flange centre (Z: forward shift, length X x width Y): Z8: 0, 34 x 30; Z40: 2, 40 x 34; Z80: 6, 36 x 32; "
               "Z112: 11, 42 x 36; Z138: 15, 38 x 34, then a rounded dome to about Z=149 with a small flat. Four finger grooves on the front (+X) side, straight across in Y, radius 11, "
               "4 deep, at heights 30, 49, 68 and 87. Trigger on the front: 10 wide (Y), from Z=100 to 124, sticking out to 44 forward of the flange centre, with a concave front face of radius 12 "
               "centred at height 110. Round button Ø14 on top, 14 forward of the flange centre, its flat top at Z=153. Round thumb button Ø11 on the rear (-X) side at height 126, "
               "standing out about 2. Hidden: a blind round mounting socket Ø22, 40 deep, in the centre of the flat underside. Otherwise solid, no cable hole."),
    dict(id="d07", title="Soap dish", level="medium", family="organic", style="persp", build=soap_dish,
         dims=[((-64.15, 0, 0), (65.85, 0, 0), 250, "130"), ((-64.15, -45, 28), (-64.15, 45, 28), -90, "90")],
         leaders=[((60, 0, 22), (190, -90), "pour notch"), ((-24, -6, 12), (330, -190), "5 drain slots")],
         notes=["oval, sides lean out, dished inside"],
         brief="Oval soap dish, 130 x 90 at the rim (before the notch) and 28 high. Outside: smooth loft of ellipses (X x Y): 96 x 62 at the flat underside, 112 x 76 at Z=10, "
               "124 x 86 at Z=20, 130 x 90 at Z=28. Dished inside: an oval bowl 16 deep, 114 x 74 at the rim, 102 x 66 at Z=20, 72 x 40 at its flat floor at Z=12. "
               "So the rim is a flat band 8 wide and the material under the bowl is solid, 12 thick; the underside is flat, no feet, not hollowed. "
               "Five drain slots go straight through the floor: each 24 long (along Y) x 5 wide with round ends, 12 apart along X, centred. "
               "A round-bottomed pour notch in the rim at the right (+X) end only: radius 11, its centre 4 above the rim, so 7 deep, running outwards through the rim."),
    dict(id="d08", title="Kettle handle", level="complex", family="organic", style="persp", build=kettle_handle,
         dims=[((-95, -14, 0), (95, -14, 0), 130, "190"), ((95, 0, 0), (95, 0, 88), 110, "88")],
         leaders=[((84, 0, 8), (60, 250), "screw hole 6"), ((-10, -8, 68), (60, 330), "finger waves")],
         notes=["one smooth bent bar, fatter at the top"],
         brief="Solid arched kettle handle, 190 long (X), 88 high, symmetric left and right. One smooth bar bent in the XZ plane; its centre line passes through "
               "X/Z = -62/4, -64/30, -50/60, -18/76, 18/76, 50/60, 64/30, 62/4. The section is an ellipse square to the bar (width in Y x thickness): 22 x 12 at both feet, "
               "22 x 14 a quarter of the way, 32 x 20 at the top middle, changing smoothly. Under the top of the arch four shallow finger waves across the full width, "
               "at X = -30, -10, 10, 30, made with radius 12 cuts, about 3 deep. Two flat mounting feet, each a round-ended plate 50 x 28 x 8 thick, centred 70 left and right of the middle, "
               "with one Ø6 vertical through hole 84 from the middle, countersunk to Ø12 on top (3 deep). The bar stands near the inner end of each foot. Solid throughout, no hollow, no other holes."),
    dict(id="d09", title="Razor handle", level="medium", family="organic", style="hand", build=razor, views=["front", "top"],
         dims=[("top", (-66, -17), (66, -17), 90, "132"), ("front", (-66, 0), (-66, 30), -90, "30")],
         leaders=[("front", (61, 24.6), (90, -110), "pin hole 3.5 through bar"), ("front", (16, 15), (-60, -170), "5 thumb grooves")],
         notes=["smooth S shape, one piece"],
         brief="Solid razor handle lying along X, 132 long, 34 wide at the cross bar, 30 high. A smooth S-curved spine in the XZ plane passes through X/Z (X from the tail): "
               "0/0, 25/5, 50/7, 80/5, 105/9, 126/20.4. The section is an ellipse square to the spine (width in Y x thickness): 13 x 9 at the tail, 16 x 11 at 18 % of the length, "
               "12 x 8 at 42 % (waist), 18 x 13 at 65 % (thumb pad), 12 x 8 at 85 %, 10 x 7 at the head. The tail end is rounded over the last 6. At the head a round cross bar Ø10, 34 long, lies along Y "
               "with a Ø3.5 pin hole right through its length. Five straight grooves across the top of the thumb pad, radius 1.5, about 1 deep, 5 apart, at X = 72, 77, 82, 87, 92. Solid, no other holes."),
    dict(id="d10", title="Game controller top shell", level="complex", family="organic", style="clean", build=controller, section_y=3.5,
         views=["front", "side", "top", "section"], hidden=False,
         dims=[("side", (-46.5, 0), (46.5, 0), 60, "93"), ("side", (46.5, 0), (46.5, 23), 60, "23"),
               ("top", (-79, -46.5), (79, -46.5), 70, "158"), ("section", (-20, 23), (20, 23), -45, "40")],
         leaders=[("top", (-46, 38.5), (30, -110), "CROSS HOLE 22x22, ARMS 7"), ("top", (9, 33.5), (120, -120), "SLOT 18x6"),
                  ("top", (58, 27.5), (190, -60), "4x Ø8 ON Ø16"), ("top", (-20, -6.5), (25, 125), "2x STICK HOLE Ø20")],
         notes=["SHELL, WALL 2.5, FLAT AND OPEN UNDERNEATH. ALL CROSS-SECTIONS ARE UPPER HALVES OF ELLIPSES.",
                "BODY, FROM THE MIDDLE OUTWARDS: WIDTH (Y) x HEIGHT.   0: 58x20    26: 57x19.5    52: 50x17    THEN ROUNDED END AT 73.5",
                "GRIPS, ALONG THEIR LENGTH: WIDTH x HEIGHT.   35 %: 40x19    75 %: 34x19    THEN ROUNDED END",
                "STICK COLLARS Ø26, TOP AT 23. CROSS HOLE AND ROUND HOLES CENTRED 46 LEFT AND RIGHT OF THE MIDDLE"],
         brief="Hollow top half of a game controller housing, 158 wide (X) x 93 front to back (Y) x 23 high, mirror-symmetric left/right (except the button holes), "
               "wall 2.5, completely open underneath with a flat rim at Z=0. Y is measured from the middle of the overall depth, + is the far edge, grips point to -Y. "
               "Outside is a middle body joined to two grips with no fillet; every section is the upper half of an ellipse. Middle body: runs left-right, centre line at Y=17.5; "
               "front-to-back width x height at distance from the middle: 58 x 20 at 0, 57 x 19.5 at 26, 50 x 17 at 52, then an elliptical rounded end finishing at 73.5. "
               "Each grip: centre line through X/Y = 44/23.5, 51/3.5, 60/-22.5, 66/-46 (mirrored on the left); width across x height: 32 x 14 at its buried start, 40 x 19 at 35 % of its length, "
               "34 x 19 at 75 %, rounded end over the last 18 %. The inside follows the outside 2.5 inside it, also in the grips. "
               "On top: two stick holes Ø20 through at X = -20 and 20, Y = 3.5, each in a round collar Ø26 whose flat top is at Z=23 and which goes down to Z=10 inside. "
               "Left: plus-shaped through hole 22 x 22 with 7 wide arms, centred X=-46, Y=27.5. Right: four Ø8 through holes on a Ø16 circle (left, right, front, back) centred X=46, Y=27.5. "
               "Middle: slot 18 x 6 with round ends, through, centred X=0, Y=33.5. Inside: two screw posts Ø8 at X = -42 and 42, Y = 8.5, from the rim plane Z=0 up to the roof, "
               "each with a blind Ø3 hole 10 deep from below. No battery compartment, triggers or bottom half."),
]
