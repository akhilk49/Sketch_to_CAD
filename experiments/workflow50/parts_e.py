"""Group e: complex and unusual parts (patterns, angles, sweeps, crossing features). See README.md."""
import math

import cadquery as cq

V = cq.Vector


def cyl(r, h, at, direction=(0, 0, 1)):
    return cq.Workplane(cq.Solid.makeCylinder(r, h, V(*at), V(*direction)))


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane(cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0)))


def polar(r, deg):
    return r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg))


def seat(w):
    """Centre the bounding box on X and Y and put the underside at Z=0."""
    b = w.val().BoundingBox()
    return w.translate((-(b.xmin + b.xmax) / 2, -(b.ymin + b.ymax) / 2, -b.zmin))


# --- e01 ratchet wheel ---------------------------------------------------------------------------
def ratchet():
    pts = []
    for k in range(12):
        pts += [polar(32, 30 * k), polar(40, 30 * k)]
    w = cq.Workplane("XY").polyline(pts).close().extrude(10)
    w = w.union(cyl(14, 18, (0, 0, 0)))
    return w.cut(cyl(8, 18, (0, 0, 0))).cut(box(-2.5, 2.5, 0, 10.3, 0, 18))


# --- e02 disc cam --------------------------------------------------------------------------------
def egg(r1, r2, d, z, h):
    """Outline of a circle r1 at the origin and r2 at (d, 0) joined by their common tangents."""
    c = (r1 - r2) / d
    s = math.sqrt(1 - c * c)
    return (cq.Workplane("XY", origin=(0, 0, z)).moveTo(r1 * c, r1 * s).threePointArc((-r1, 0), (r1 * c, -r1 * s))
            .lineTo(d + r2 * c, -r2 * s).threePointArc((d + r2, 0), (d + r2 * c, r2 * s)).close().extrude(h))


def cam():
    w = egg(30, 12, 33, 0, 12)
    w = w.cut(egg(25, 7, 33, 7, 5).cut(egg(19, 1, 33, 7, 5)))
    w = w.union(cyl(14, 24, (0, 0, 0)))
    w = w.cut(cyl(7, 24, (0, 0, 0))).cut(box(-2.5, 2.5, 0, 9.3, 0, 24))
    w = w.cut(cyl(2, 16, (0, 0, 18), (0, -1, 0)))
    return w.translate((-7.5, 0, 0))


# --- e03 angled nozzle block ---------------------------------------------------------------------
def nozzle_block():
    q = math.sqrt(0.5)
    w = cq.Workplane("XZ", origin=(0, 25, 0)).polyline([(-35, 0), (35, 0), (35, 20), (5, 50), (-35, 50)]).close().extrude(50)
    w = w.union(cyl(10, 15, (20 - 5 * q, 0, 35 - 5 * q), (q, 0, q)))
    w = w.cut(cyl(6, 40, (-35, 0, 15), (1, 0, 0))).cut(cyl(9, 10, (-35, 0, 15), (1, 0, 0)))
    w = w.cut(cyl(4, 45, (0, 0, 15), (q, 0, q)))
    for y in (-17, 17):
        w = w.cut(cyl(3.5, 50, (-10, y, 0))).cut(cyl(6, 6, (-10, y, 44)))
    return w


# --- e04 heat sink -------------------------------------------------------------------------------
def heat_sink():
    w = box(-60, 60, -40, 40, 0, 8)
    for i in range(13):
        x, top = -48 + 8 * i, 38 if i < 10 else 26
        w = w.union(box(x - 1, x + 1, -40, 10, 8, top)).union(box(x - 1, x + 1, 20, 40, 8, top))
    w = w.cut(cq.Workplane("XY").center(-16, -10).rect(30, 30).extrude(2).edges("|Z").fillet(3))
    w = w.cut(cyl(1.5, 40, (40, -40, 4), (0, 1, 0)))
    for y in (-28, 28):
        w = w.cut(cyl(2.5, 8, (-54.5, y, 0)))
        w = w.cut(cq.Workplane("XY").center(54.5, y).slot2D(10, 5, 90).extrude(8))
    return w


# --- e05 hydraulic manifold ----------------------------------------------------------------------
def manifold():
    w = box(-55, 55, -40, 40, 0, 50).faces(">Z").edges().chamfer(2)
    for r, depth, r2, d2, at, way in (
            (5, 90, 10, 14, (-55, 14, 32), (1, 0, 0)),      # P gallery
            (5, 85, 10, 14, (55, -14, 18), (-1, 0, 0)),     # T gallery
            (4, 18, 8, 12, (-25, 14, 50), (0, 0, -1)),      # A into P
            (4, 32, 8, 12, (15, -14, 50), (0, 0, -1)),      # B into T
            (3, 54, 6, 8, (32, -40, 32), (0, 1, 0)),        # G into P
            (3, 26, 6, 8, (-20, -40, 18), (0, 1, 0))):      # D into T
        w = w.cut(cyl(r, depth, at, way)).cut(cyl(r2, d2, at, way))
    for x in (-47, 47):
        for y in (-32, 32):
            w = w.cut(cyl(4.5, 50, (x, y, 0)))
    return w.cut(cyl(3, 10, (-47, 0, 0))).cut(cyl(3, 10, (47, 14, 0)))


# --- e06 impeller --------------------------------------------------------------------------------
def impeller():
    blade = (cq.Workplane("XY", origin=(0, 0, 8)).moveTo(*polar(14, 0)).threePointArc(polar(38, -20), polar(62, -60))
             .offset2D(1.5).extrude(40))
    keep = (cq.Workplane("XZ").polyline([(0, 0), (58, 0), (58, 20), (10, 20 + 48 * 14 / 41), (0, 20 + 48 * 14 / 41)]).close()
            .revolve(360, (0, 0, 0), (0, 1, 0)))
    blade = blade.intersect(keep)
    w = cyl(60, 5, (0, 0, 4)).union(cyl(20, 4, (0, 0, 0))).union(cyl(17, 40, (0, 0, 0)))
    for k in range(7):
        w = w.union(blade.rotate((0, 0, 0), (0, 0, 1), 360 / 7 * k))
    w = w.cut(cyl(6, 40, (0, 0, 0))).cut(cyl(11, 10, (0, 0, 30)))
    w = w.cut(box(-2, 2, 0, 7.8, 0, 30))
    for k in range(7):
        w = w.cut(cyl(2.5, 5, (*polar(27, 360 / 7 * k + 15), 4)))
    return w


# --- e07 three-spoke handwheel -------------------------------------------------------------------
def handwheel():
    p, q = V(15, 0, 22), V(90, 0, 40)
    third = (cq.Workplane("XZ").center(90, 40).circle(10).revolve(120, (-90, 0, 0), (-90, 1, 0)).val()
             .rotate(V(0, 0, 0), V(0, 0, 1), -60).fuse(cq.Solid.makeCylinder(7, (q - p).Length, p, q - p)))
    add = [third.rotate(V(0, 0, 0), V(0, 0, 1), a) for a in (90, 210, 330)]     # a whole torus breaks the boolean
    add += [cyl(28, 6, (0, 0, 0)).val(), cyl(12, 28, (0, -86, 28)).val()]
    w = cyl(22, 44, (0, 0, 0)).val().fuse(*add)
    return w.cut(*(c.val() for c in (cyl(9, 44, (0, 0, 0)), box(-3, 3, 0, 12, 0, 44), cyl(14, 5, (0, 0, 39)),
                                     cyl(5, 28, (0, -86, 28)), cyl(2.5, 24, (0, 0, 14), (0, -1, 0)))))


# --- e08 flanged pipe elbow ----------------------------------------------------------------------
def elbow():
    def pipe(r):
        path = cq.Workplane("XZ").moveTo(0, 0).lineTo(0, 40).threePointArc(
            (70 - 70 * math.sqrt(0.5), 40 + 70 * math.sqrt(0.5)), (70, 110)).lineTo(104, 110)
        return cq.Workplane("XY").circle(r).sweep(path)
    c = 70 - 70 * math.sqrt(0.5), 40 + 70 * math.sqrt(0.5)
    w = pipe(24).union(cyl(50, 12, (0, 0, 0))).union(box(90, 104, -45, 45, 65, 155).edges("|X").fillet(8))
    w = w.union(cyl(10, 42, (c[0], 0, c[1]), (0, -1, 0)))
    w = w.union(cq.Workplane("XZ", origin=(0, 4, 0)).polyline([(-45, 12), (0, 12), (0, 50), (-23, 50)]).close().extrude(8))
    w = w.cut(pipe(20)).cut(cyl(4, 42, (c[0], 0, c[1]), (0, -1, 0)))
    for a in (45, 135, 225, 315):
        w = w.cut(cyl(5.5, 12, (*polar(39, a), 0)))
    for y in (-33, 33):
        for z in (77, 143):
            w = w.cut(cyl(5, 14, (90, y, z), (1, 0, 0)))
    w = w.cut(cyl(30, 2.5, (101.5, 0, 110), (1, 0, 0)).cut(cyl(26, 2.5, (101.5, 0, 110), (1, 0, 0))))
    return w.translate((-27, 0, 0))


# --- e09 universal-joint yoke --------------------------------------------------------------------
def yoke():
    ear = (cq.Workplane("YZ", origin=(-32, 0, 0)).moveTo(-18, 35).lineTo(18, 35).lineTo(18, 77)
           .threePointArc((0, 95), (-18, 77)).close().extrude(64))
    w = ear.cut(box(-17, 17, -18, 18, 47, 95).edges("|Y and <Z").fillet(5))
    w = w.union(cyl(20, 35, (0, 0, 0))).union(box(-14, 14, -36, -10, 4, 28))
    w = w.cut(cyl(11, 35, (0, 0, 0))).cut(box(-3, 3, 0, 13.5, 0, 35)).cut(cyl(3, 12, (0, 0, 35)))
    w = w.cut(box(-1.5, 1.5, -36, 0, 0, 30))
    w = w.cut(cyl(4.5, 14, (0, -28, 16), (1, 0, 0))).cut(cyl(3.4, 14, (0, -28, 16), (-1, 0, 0)))
    w = w.cut(cyl(8, 64, (-32, 0, 77), (1, 0, 0)))
    for x in (-30, 28.5):
        w = w.cut(cyl(9, 1.5, (x, 0, 77), (1, 0, 0)))
    return w.translate((0, 8, 0))


# --- e10 crane hook ------------------------------------------------------------------------------
# station: (centre x, centre z, tangent x, tangent z, size across the bend, thickness in Y), bowl centre at (0, 0)
def station(theta, r, a, b):
    x, z = polar(r, theta)
    t = math.radians(theta)
    return x, z, math.sin(t), -math.cos(t), a, b


HOOK = [(0, 80, 0, -1, 30, 30), station(50, 50, 34, 30), station(0, 46, 36, 32), station(-45, 48, 40, 34),
        station(-90, 48, 40, 34), station(-135, 46, 36, 30), station(-180, 42, 28, 24), station(-205, 42, 18, 16)]


def hook():
    wires = []
    for x, z, tx, tz, a, b in HOOK:
        across = V(-tz, 0, tx)          # in the XZ plane, square to the path
        wires.append(cq.Wire.assembleEdges([cq.Edge.makeEllipse(
            max(a, b) / 2, min(a, b) / 2, V(x, 0, z), V(tx, 0, tz), across if a >= b else V(0, 1, 0))]))
    w = cq.Workplane(cq.Solid.makeLoft(wires))
    low = w.val().BoundingBox().zmin
    top = low + 210
    w = w.union(cyl(20, 10, (0, 0, 80))).union(cyl(12, top - 90, (0, 0, 90)).faces(">Z").edges().chamfer(2))
    w = w.cut(cyl(13, 5, (0, 0, 90)).cut(cyl(10, 5, (0, 0, 90))))
    lug = box(-19, 4, -4, 4, 62, 78).union(cyl(8, 8, (-19, 4, 70), (0, -1, 0))).cut(cyl(3, 8, (-19, 4, 70), (0, -1, 0)))
    w = w.union(lug)
    w = w.cut(cyl(3, 30, (0, 15, top - 16), (0, -1, 0))).cut(box(-13, 13, -2.5, 2.5, top - 6, top))
    return seat(w)


Q = math.sqrt(0.5)
HX, HZ = -3.601, 68.037         # where seat() puts the hook's bowl centre
C8 = 70 - 70 * Q - 27, 40 + 70 * Q

PARTS = [
    dict(id="e01", title="Ratchet wheel", level="simple", family="wheel", style="clean", build=ratchet, views=["front", "top"],
         dims=[("front", (-40, 0), (-40, 10), -60, "10"), ("front", (40, 0), (40, 18), 60, "18"),
               ("front", (-14, 18), (14, 18), -45, "28"),
               ("top", (-40, -40), (40, -40), 50, "80"), ("top", (-2.5, 10.3), (2.5, 10.3), -90, "5"),
               ("top", (8, -8), (8, 10.3), 100, "18.3")],
         leaders=[("top", polar(32, 30), (330, -100), "ROOT CIRCLE Ø64"), ("top", (40, 0), (190, 0), "TIP CIRCLE Ø80"),
                  ("top", polar(8, -135), (-420, 330), "Ø16 THRU"),
                  ("top", polar(36, -30), (330, 100), "12 EQUAL TEETH, 30° APART"),],
         notes=["TOOTH: RADIAL FACE FROM ROOT Ø64 TO TIP Ø80, THEN ONE STRAIGHT LINE FROM THAT TIP TO THE NEXT ROOT CORNER, 30° FURTHER ROUND.",
                "HUB Ø28 IS CONCENTRIC. KEYWAY 5 WIDE RUNS FULL HEIGHT. SOLID PART. ALL SIZES IN mm."],
         brief="Solid ratchet wheel, axis vertical. Toothed plate 10 thick from Z=0 to Z=10 with 12 equal teeth 30 degrees apart. Tip circle "
               "diameter 80, root circle diameter 64. Each tooth has a flat radial face from the root circle to the tip circle, at angles 0, 30, "
               "60... degrees measured from +X, then one straight back line from that tip to the root circle point 30 degrees further "
               "anticlockwise seen from above. Sharp corners. One concentric round hub diameter 28 on the top side only, up to Z=18 (8 above the "
               "plate); the underside is flat. Bore diameter 16 right through. One keyway 5 wide on the +Y side, right through, its flat top "
               "10.3 from the axis (18.3 from the opposite side of the bore). No fillets, no chamfers, no other holes."),
    dict(id="e02", title="Disc cam", level="medium", family="cam", style="hand", build=cam, views=["front", "top"],
         dims=[("front", (37.5, 0), (37.5, 12), 80, "12"), ("front", (-37.5, 0), (-37.5, 24), -80, "24"),
               ("top", (-37.5, -30), (37.5, -30), 50, "75")],
         leaders=[("top", (-7.5 + polar(30, 125)[0], polar(30, 125)[1]), (-90, -70), "R30"),
                  ("top", (37.5, 0), (110, 60), "nose R12"), ("top", (-7.5 + polar(7, -60)[0], polar(7, -60)[1]), (520, 330), "bore 14"),
                  ("top", (-7.5 + polar(22, 70)[0], polar(22, 70)[1]), (560, -120), "follower slot, same shape as edge"),
                  ("front", (-7.5, 18), (640, -60), "set screw hole")],
         notes=["sides are straight, tangent to both arcs"],
         brief="Solid disc cam, axis vertical. Plate 12 thick (Z=0 to 12). Outline: a base circle of radius 30 about the bore axis and a nose "
               "of radius 12 whose centre is 33 from the bore axis along +X, joined by the two straight common tangents; overall length 75, "
               "width 60. In the top face one closed follower slot 6 wide and 5 deep (blind, flat floor at Z=7) whose centre line runs "
               "parallel to the outer edge, 8 inside it: outer slot wall is the outline moved in by 5 (R25 and nose R7), inner slot wall is the "
               "outline moved in by 11 (R19 and nose R1), same two centres. Round hub diameter 28 about the bore axis on the top side only, "
               "up to Z=24. Bore diameter 14 right through. Keyway 5 wide on the +Y side, right through, flat top 9.3 from the axis. One set "
               "screw hole, plain diameter 4, radial, on the -Y side of the hub at Z=18, from the outside of the hub into the bore only "
               "(not through the far wall). Underside flat. No fillets or chamfers."),
    dict(id="e03", title="Angled nozzle block", level="medium", family="nozzle", style="clean", build=nozzle_block,
         views=["front", "side", "top", "section"],
         dims=[("front", (-35, 0), (35, 0), 45, "70"), ("front", (-35, 0), (-35, 50), -60, "50"),
               ("front", (5, 50), (35, 50), -45, "30"), ("front", (35, 0), (35, 20), 50, "20"),
               ("side", (-25, 0), (25, 0), 45, "50"),
               ("top", (-35, 25), (-10, 25), -45, "25"), ("top", (-35, -17), (-35, 17), -60, "34"),
               ("section", (-35, 0), (5, 0), 60, "40"), ("section", (-35, 50), (-25, 50), -40, "10"),
               ("section", (-35, 0), (-35, 15), -50, "15"), ("section", (35, 0), (35, 35), 60, "35")],
         leaders=[("section", (-30, 24), (-120, -60), "Ø18"), ("section", (-12, 9), (30, 190), "Ø12 FLAT END"),
                  ("section", (16 + 4 * Q, 31 - 4 * Q), (330, 60), "Ø8, 45°"),
                  ("section", (20 + 10 * Q - 10 * Q, 35 + 10 * Q + 10 * Q), (150, -45), "Ø20 x 10 LONG, SQUARE TO SLOPE"),
                  ("top", (-10, -23), (60, 72), "2x Ø7 THRU, C'BORE Ø12 x 6 DEEP")],
         notes=["SECTION A-A ON THE CENTRE PLANE (Y = 0). THE Ø8 NOZZLE BORE STARTS ON THE Ø12 INLET AXIS, 35 FROM THE LEFT FACE.",
                "THE NOZZLE STANDS ON THE MIDDLE OF THE 45° FACE (HEIGHT 35, CENTRE PLANE). NO FILLETS."],
         brief="Solid block 70 (X) x 50 (Y) x 50 high. The top right corner is cut off by a 45 degree flat: 30 along the top and 30 down the "
               "right side, over the full 50 width. From the middle of that sloped face (15 in from the right face, 35 above the base, on the "
               "centre plane) a round nozzle stands square to the slope, diameter 20, 10 long. Inlet from the left face at height 15 on the "
               "centre plane: horizontal bore diameter 12, 40 deep from the left face, blind with flat end, with a counterbore diameter 18 x "
               "10 deep. Nozzle bore diameter 8 on the nozzle axis at 45 degrees, from the nozzle tip down to the inlet bore axis (point 35 "
               "from the left face, height 15), so it opens into the inlet bore. Two vertical through holes diameter 7, 25 from the left "
               "face, 17 each side of the centre plane (34 apart), counterbored diameter 12 x 6 deep from the top. No fillets."),
    dict(id="e04", title="Finned heat sink with mounting feet", level="complex", family="heat sink", style="clean", build=heat_sink,
         views=["front", "side", "top"],
         dims=[("front", (-60, 0), (60, 0), 55, "120"), ("front", (-60, 0), (-60, 38), -110, "38"), ("front", (-60, 0), (-60, 8), -50, "8"),
               ("front", (60, 0), (60, 26), 100, "26"), ("front", (40, 0), (60, 0), 25, "20"), ("front", (60, 0), (60, 4), 45, "4"),
               ("front", (-49, 38), (49, 38), -45, "98"),
               ("side", (-40, 0), (40, 0), 55, "80"), ("side", (10, 38), (20, 38), -45, "10"), ("side", (20, 38), (40, 38), -45, "20"),
               ("top", (-60, -28), (-60, 28), -55, "56"), ("top", (-60, 40), (-54.5, 40), -25, "5.5"),
               ("top", (60, -28), (60, 28), 60, "56"), ("top", (54.5, 40), (60, 40), -25, "5.5"),
               ("top", (-31, -40), (-1, -40), 40, "30"), ("top", (-60, -40), (-31, -40), 40, "29"),
               ("top", (60, -40), (60, -25), 160, "15"), ("top", (60, -25), (60, 5), 160, "30")],
         leaders=[("top", (-54.5, -30.5), (-60, 190), "2x Ø5 THRU"), ("top", (54.5, 33), (150, -70), "2x SLOT 5 x 10 THRU"),
                  ("top", (-1, -20), (650, 215), "RECESS 30 x 30 x 2 DEEP IN UNDERSIDE, CORNERS R3"),
                  ("side", (-40, 4), (-45, 130), "Ø3 x 40 DEEP")],
         notes=["13 FINS, EACH 2 THICK, PITCH 8, FULL 80 LENGTH, STANDING ON THE 8 BASE. THE 3 RIGHT-HAND FINS ARE 26 HIGH, THE OTHER 10 ARE 38 HIGH (FROM THE UNDERSIDE).",
                "ONE CROSS CHANNEL 10 WIDE CUTS ALL FINS DOWN TO THE BASE. HOLES AND SLOTS ARE CENTRED FRONT TO BACK. SOLID, NO FILLETS ELSEWHERE."],
         brief="Solid extruded-type heat sink. Base plate 120 (X) x 80 (Y) x 8 thick. 13 straight fins along Y, each 2 thick, pitch 8, "
               "centred on the plate (outer faces 98 apart), leaving an 11 wide foot at each side. The 10 fins from the left reach 38 above "
               "the underside; the 3 right-hand fins reach only 26. A cross channel 10 wide, from 50 to 60 behind the front edge (20 in from "
               "the back edge), cuts through all fins down to the base top. Left foot: two through holes diameter 5, 5.5 from the left edge, "
               "56 apart, centred front to back. Right foot: two through slots 5 wide x 10 long overall, round ends, long side along Y, 5.5 "
               "from the right edge, 56 apart, centred. Underside: one recess 30 x 30 x 2 deep, corner radius 3, 29 from the left edge and 15 "
               "from the front edge. Front face: one blind sensor hole diameter 3 x 40 deep along Y, 20 from the right edge, 4 above the "
               "underside, flat end. No other fillets."),
    dict(id="e05", title="Hydraulic manifold", level="complex", family="manifold", style="clean", build=manifold, hidden=False,
         views=["front", "side", "top"],
         dims=[("front", (-55, 0), (55, 0), 50, "110"), ("front", (-55, 0), (-55, 50), -60, "50"), ("side", (-40, 0), (40, 0), 50, "80"),
               ("front", (-55, 50), (-20, 50), -35, "35"), ("front", (32, 50), (55, 50), -35, "23"),
               ("front", (55, 0), (55, 18), 50, "18"), ("front", (55, 0), (55, 32), 110, "32"),
               ("side", (-14, 50), (40, 50), -45, "54"), ("side", (-40, 0), (-40, 18), -50, "18"),
               ("top", (-55, 40), (-25, 40), -45, "30"), ("top", (15, 40), (55, 40), -45, "40"),
               ("top", (-47, -40), (47, -40), 50, "94"), ("top", (-55, -32), (-55, 32), -60, "64"),
               ("top", (55, -40), (55, -14), 60, "26"), ("top", (55, 14), (55, 40), 60, "26")],
         leaders=[("top", (47 + 4.5 * Q, 32 + 4.5 * Q), (190, -60), "4x Ø9 THRU"),
                  ("top", (-25 + 8 * Q, 14 - 8 * Q), (930, -75), "PORT A: Ø8, C'BORE Ø16 x 12"),
                  ("top", (15 + 8 * Q, -14 - 8 * Q), (620, 20), "PORT B: Ø8, C'BORE Ø16 x 12"),
                  ("side", (-14 + 10 * Q, 18 - 10 * Q), (400, 45), "PORT T: Ø10, C'BORE Ø20 x 14"),
                  ("front", (32 - 6 * Q, 32 + 6 * Q), (-130, -45), "G"), ("front", (-20 + 6 * Q, 18 - 6 * Q), (90, 45), "D")],
         notes=["PORT P (LEFT FACE, HEIGHT 32, 26 FROM THE BACK) IS THE SAME SIZE AS PORT T. G AND D: Ø6, C'BORE Ø12 x 8.",
                "INTERNAL PASSAGES NOT SHOWN. 2 DOWEL HOLES Ø6 IN UNDERSIDE. TOP EDGE CHAMFER 2 x 45° ALL ROUND."],
         brief="Solid block 110 (X) x 80 (Y) x 50 high with crossing drilled passages, all with flat ends. Coordinates from the block centre, "
               "heights from the underside. P gallery: from the left face at Y=+14, height 32, diameter 10, 90 deep from the left face, "
               "counterbore diameter 20 x 14 deep. T gallery: from the right face at Y=-14, height 18, diameter 10, 85 deep from the right "
               "face, counterbore 20 x 14. Port A: top face at X=-25, Y=+14, diameter 8, 18 deep from the top (to the P gallery axis), "
               "counterbore 16 x 12; A connects to P. Port B: top face at X=+15, Y=-14, diameter 8, 32 deep from the top (to the T gallery "
               "axis), counterbore 16 x 12; B connects to T. Gauge port G: front face at X=+32, height 32, diameter 6, 54 deep from the front "
               "face (to the P gallery axis), counterbore 12 x 8; G connects to P. Drain port D: front face at X=-20, height 18, diameter 6, 26 "
               "deep from the front face (to the T gallery axis), counterbore 12 x 8; D connects to T. The P group (P, A, G) and the T group "
               "(T, B, D) must not connect to each other. All depths are measured from the outside face and include the counterbore. Four "
               "vertical through holes diameter 9 at X=+-47, Y=+-32, no counterbore. Two blind dowel holes diameter 6 x 10 deep in the "
               "underside at (X=-47, Y=0) and (X=+47, Y=+14). Chamfer 2 x 45 degrees on the four outer top edges. No threads, plain holes."),
    dict(id="e06", title="Impeller, 7 curved blades", level="complex", family="impeller", style="hand", build=impeller, views=["front", "top"],
         dims=[("front", (-60, 0), (-60, 40), -90, "40"), ("front", (60, 4), (60, 9), 80, "5"),
               ("top", (-60, -60), (60, -60), 45, "120")],
         leaders=[("top", polar(17, 60), (500, -300), "hub 34"), ("top", polar(6, -40), (620, 260), "bore 12 thru"),
                  ("top", polar(55, 12), (180, -120), "7 blades, all same"),
                  ("front", (50, 20), (170, -80), "blades get lower to the rim"), ("front", (18, 2), (560, 60), "back boss")],
         notes=["blades sweep back, see top view", "7 small balance holes between the blades"],
         brief="One solid open impeller, axis vertical. Back boss diameter 40 from Z=0 to 4, flat back plate diameter 120 x 5 thick from Z=4 to "
               "9, hub diameter 34 up to Z=40 (total height 40). Seven identical blades, equally spaced, 3 thick, standing on the plate. The "
               "blade centre line seen from above is one circular arc through these points (radius, angle from the blade's start, positive "
               "anticlockwise): (14, 0 deg), (38, -20 deg), (62, -60 deg); so going outward the blades sweep clockwise seen from above. The "
               "first blade starts on the +X axis. The blades grow out of the hub and stop at radius 58, 2 inside the plate rim. Blade top edge "
               "is a straight cone: height Z=34 at the hub (radius 17) down to Z=20 at radius 58. Bore diameter 12 right through, with a nut "
               "recess diameter 22 x 10 deep in the top of the hub (Z=30 to 40). Keyway 4 wide on the +Y side from the underside up to Z=30, "
               "flat top 7.8 from the axis. Seven balance holes diameter 5 through the plate only, on radius 27, each 15 degrees "
               "anticlockwise from a blade start angle. No front shroud, no fillets."),
    dict(id="e07", title="Handwheel, 3 spokes", level="complex", family="handwheel", style="hand", build=handwheel,
         views=["front", "top", "section"], section_y=0,
         dims=[("top", (-100, -100), (100, -100), 80, "200"), ("section", (100, 0), (100, 40), 80, "40"),
               ("section", (-28, 0), (28, 0), 80, "56")],
         leaders=[("section", (-90 - 10 * Q, 40 + 10 * Q), (-30, -75), "rim round 20"), ("section", (9, 20), (330, 150), "bore 18 + keyway"),
                  ("top", (5, -86), (420, 60), "handle boss with hole"), ("front", (0, 14), (330, 70), "set screw")],
         notes=["3 round spokes, 120 deg apart, slope up from hub to rim", "section is through the middle"],
         brief="One solid handwheel, axis vertical, hub underside at Z=0. Rim: ring of round section diameter 20, outside diameter 200 (centre "
               "circle diameter 180), rim centre at height 40, so the rim is raised above the hub base. Hub diameter 44, 44 high, with a base "
               "flange diameter 56 x 6 thick at the bottom. Three round spokes diameter 14 at 90, 210 and 330 degrees (from +X, anticlockwise "
               "from above, so one points to the back), each with a straight axis from height 22 at radius 15 in the hub up to height 40 at radius "
               "90, the rim centre. Bore diameter 18 right through, keyway 6 wide on the +Y side right through with its flat 12 from the axis, "
               "round recess diameter 28 x 5 deep in the hub top. One radial set screw hole, plain diameter 5, on the -Y side at height 14, "
               "from the hub outside into the bore only. Crank handle boss: vertical cylinder diameter 24 on the rim at the front (270 "
               "degrees), axis at radius 86, from height 28 to 56, with a through hole diameter 10. Overall height 56. No fillets."),
    dict(id="e08", title="Pipe elbow with two flanges", level="complex", family="pipe fitting", style="persp", build=elbow,
         dims=[((77, 45, 0), (77, 45, 155), 130, "155")],
         leaders=[((-27 + polar(50, 215)[0], polar(50, 215)[1], 12), (-170, -130), "round flange 100"),
                  ((77, -30, 143), (20, -340), "square flange, 4 holes"),
                  ((C8[0], -42, C8[1] + 10), (-330, -230), "drain boss"), ((77, 0, 81), (110, 330), "seal groove"),
                  ((-27, -24, 24), (420, 340), "pipe 48 outside")],
         notes=["pipe makes a 90 deg bend, hollow all the way", "web under the bend on the outside, 4 holes in each flange"],
         brief="One hollow 90 degree pipe elbow with two different flanges. Positions: the vertical pipe axis is X=0, everything is symmetric about "
               "Y=0 except the drain boss. Pipe outside diameter 48, bore diameter 40 (wall 4), bore open right through both flanges. Pipe centre "
               "line: straight up from Z=0 to Z=40, 90 degree bend of centre line radius 70 toward +X, ending at X=70, Z=110, then straight "
               "to X=104. Bottom flange: round, diameter 100 x 12 thick, Z=0 to 12, 4 through holes diameter 11 on bolt circle diameter 78 at "
               "45, 135, 225, 315 degrees. End flange: square 90 x 90 x 14 thick, X=90 to 104, centred on the pipe axis at Z=110, the four outer "
               "corners rounded 8, 4 through holes diameter 10 at 33 each side of the pipe axis (66 x 66 pattern). Its outer face has a round "
               "seal groove, inside diameter 52, outside diameter 60, 2.5 deep. Drain boss: cylinder diameter 20 along -Y from the pipe centre "
               "line at the middle of the bend (45 degrees; X=20.5, Z=89.5) to 42 in front of the centre plane, with a hole diameter 8 "
               "into the pipe bore only. Web: 8 thick, centred on Y=0, on the outer (-X) side, from the bottom flange top: along the flange from "
               "X=-45 to the pipe, straight sloping edge from (X=-45, Z=12) to (X=-23, Z=50) and a short level edge at Z=50 into the pipe. Overall 154 x 100 "
               "x 155 high. No fillets apart from the flange corners."),
    dict(id="e09", title="Universal joint yoke", level="complex", family="yoke", style="hand", build=yoke, views=["front", "side", "top"],
         dims=[("front", (-32, 0), (32, 0), 75, "64"), ("front", (-32, 0), (-32, 95), -90, "95"), ("front", (-17, 95), (17, 95), -55, "34"),
               ("side", (-10, 95), (26, 95), -55, "36")],
         leaders=[("side", (8 + 8 * Q, 77 - 8 * Q), (260, 60), "pin hole 16"), ("front", (20, 33), (200, 40), "hub 40"),
                  ("side", (-20 + 4.5 * Q, 16 - 4.5 * Q), (-60, 190), "clamp screw"), ("front", (0, 14), (270, 50), "slit")],
         notes=["ear tops are full round", "shaft bore with keyway from below", "snap ring grooves inside both pin holes"],
         brief="One solid clamp-type yoke, shaft axis vertical at (0, 0). Hub: cylinder diameter 40, Z=0 to 35. Fork on top: block 64 wide (X) x 36 "
               "deep (Y), from Z=35, bridge 12 thick up to Z=47, then two ears each 15 thick with a 34 wide gap between them; inside bottom "
               "corners of the gap radius 5. Ear tops are full round radius 18 about the pin hole, overall height 95. Pin hole diameter 16 "
               "through both ears along X at Z=77. In each pin hole a snap ring groove diameter 18, 1.5 wide, starting 2 in from the ear's "
               "outer face. Shaft bore diameter 22 from below, blind, 35 deep (up to the bridge), flat end. Keyway 6 wide on the +Y side, full "
               "bore depth, flat 13.5 from the axis. Grease hole diameter 6 on the axis through the 12 bridge from the bore into the fork gap. Clamp lug on "
               "the front (-Y): block 28 wide (X), from the hub out to 36 in front of the axis, Z=4 to 28. Clamp slit 3 wide on the centre plane X=0, from "
               "the bore out through the front of hub and lug, from the underside up to Z=30. Clamp screw hole along X, 28 in front of the "
               "axis, Z=16: diameter 9 clearance in the +X half of the lug, diameter 6.8 (M8 tapping size, no thread modelled) in the -X "
               "half, both right through their half. Overall depth 56. No other fillets."),
    dict(id="e10", title="Crane hook", level="complex", family="hook", style="persp", build=hook,
         dims=[((HX, 0, 0), (HX, 0, 210), 470, "210")],
         leaders=[((HX + 12, 0, 197), (200, 60), "shank 24"), ((HX + 20, 0, HZ + 86), (230, 20), "collar"),
                  ((HX - 24, -4, HZ + 74), (-230, -90), "latch lug, small hole"),
                  ((HX - 27, 0, HZ + 5), (-420, 150), "opening 56")],
         notes=["forged, solid, fat at the bottom and thinner to the tip", "slot in shank top, pin hole below it"],
         brief="One solid forged crane hook lying in the XZ plane (Y=0 is its middle plane). Coordinates from the bowl centre, which is on the shank "
               "axis, 68.04 above the lowest point. Hook body: one smooth loft through 8 elliptic sections, each square to the bend, given as centre "
               "position, size across the bend x thickness in Y: (1) on the shank axis 80 above the bowl centre, horizontal round section 30 x 30; the "
               "others by angle from +X (anticlockwise positive, seen from the front) and centre radius: (2) 50 deg, radius 50, 34 x 30; (3) 0 deg, 46, 36 x 32; (4) "
               "-45 deg, 48, 40 x 34; (5) -90 deg, 48, 40 x 34; (6) -135 deg, 46, 36 x 30; (7) -180 deg, 42, 28 x 24; (8) -205 deg, 42, 18 x 16, "
               "flat end at the tip. So the back is on the right (+X), the tip on the left, and the bowl is about 56 wide. "
               "Collar diameter 40 x 10 thick, 80 to 90 above the bowl centre. Shank diameter 24 from the collar to the top, overall height 210 "
               "(top 142 above the bowl centre), 2 x 45 degree chamfer at the top. Thread relief groove diameter 20, 5 wide, directly above the "
               "collar. Shank shown plain, no thread. Pin hole diameter 6 through the shank along Y, 16 below the top. Slot across the shank top along X, 5 "
               "wide x 6 deep. Latch lug on the throat (-X) side: 8 thick (Y), 16 high, centred 70 above the bowl centre, "
               "end full round radius 8 about a through hole diameter 6 along Y, 19 to the left of the shank axis."),
]
