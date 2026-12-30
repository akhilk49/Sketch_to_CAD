"""Group a: brackets, plates, mounts and fixtures. Format: README.md. Axes: X right, Y back, Z up."""
import cadquery as cq
from OCP.BRepLib import BRepLib

V = cq.Vector


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(d, start, along):
    """Cylinder of diameter d from `start`, running along the vector `along`."""
    v = V(*along)
    return cq.Workplane(obj=cq.Solid.makeCylinder(d / 2, v.Length, V(*start), v.normalized()))


def prism(points, along):
    """Flat 3D polygon pushed along a vector."""
    face = cq.Face.makeFromWires(cq.Wire.makePolygon([V(*p) for p in points], close=True))
    return cq.Workplane(obj=cq.Solid.extrudeLinear(face, V(*along)))


def slot(x, y, length, width, z0, z1, angle=0):
    """Vertical round-ended slot; length is overall, angle 0 runs along X, 90 along Y."""
    return cq.Workplane("XY", origin=(x, y, z0)).slot2D(length, width, angle).extrude(z1 - z0)


def a01():
    p = box(-70, 70, -30, 30, 0, 8).edges("|Z").fillet(10)
    for y in (-15, 15):
        p = p.cut(slot(-30, y, 50, 9, 0, 8))
        p = p.cut(cyl(6.6, (45, y * 4 / 3, 0), (0, 0, 8)))
    return p.cut(cyl(20, (45, 0, 0), (0, 0, 8)))


def a02():
    p = box(-60, 60, -12.5, 12.5, 0, 45)
    p = p.cut(prism([(-6, -12.5, 0), (6, -12.5, 0), (0, -6.5, 0)], (0, 0, 45)))
    p = p.cut(prism([(-60, -12.5, 28), (-60, -12.5, 36), (-60, -8.5, 32)], (120, 0, 0)))
    for x in (-40, 40):
        p = p.cut(cyl(9, (x, -12.5, 14), (0, 25, 0))).cut(cyl(15, (x, -12.5, 14), (0, 9, 0)))
    return p


def a03():
    base = box(-40, 40, -30, 30, 0, 8).edges("|Z and <Y").fillet(12)
    up = box(-40, 40, 22, 30, 0, 70).edges("|Y and >Z").fillet(12)
    p = base.union(up).union(prism([(-4, 22, 8), (-4, -18, 8), (-4, 22, 48)], (8, 0, 0)))
    for x in (-25, 25):
        p = p.cut(cyl(9, (x, -10, 0), (0, 0, 8)))
    p = p.cut(cyl(9, (-25, 22, 48), (0, 8, 0)))
    s = box(20.5, 29.5, 22, 30, 42.5, 53.5)
    for z in (42.5, 53.5):
        s = s.union(cyl(9, (25, 22, z), (0, 8, 0)))
    return p.cut(s)


def a04():
    p = box(-45, 45, -30, 30, 0, 12).edges("|Z").fillet(8)
    for x in (-25, 11):
        p = p.union(box(x, x + 14, -18, 18, 12, 50)).union(cyl(36, (x, 0, 50), (14, 0, 0)))
    p = p.union(cyl(26, (25, 0, 50), (4, 0, 0)))
    p = p.cut(cyl(16, (-45, 0, 50), (90, 0, 0)))
    for x in (-35, 35):
        for y in (-20, 20):
            p = p.cut(cyl(8.5, (x, y, 0), (0, 0, 12)))
    return p.cut(cyl(5, (18, -18, 50), (0, 14, 0)))


def a05():
    p = box(-40, 40, -18, 18, 0, 10).union(box(-22, 22, -18, 18, 10, 56))
    p = p.cut(cyl(20, (0, -18, 30), (0, 36, 0))).cut(box(-1.5, 1.5, -18, 18, 30, 56))
    p = p.cut(cyl(6.5, (0, 0, 48), (22, 0, 0))).cut(cyl(11, (22, 0, 48), (-6, 0, 0)))
    p = p.cut(cyl(5, (0, 0, 48), (-16.5, 0, 0)))
    for x in (-31, 31):
        p = p.cut(cyl(7, (x, 0, 0), (0, 0, 10)))
    return p.cut(box(-12, 12, -18, 18, 0, 3))


def a06():
    up = box(-50, 50, 30, 40, 0, 100).edges("|Y and >Z").chamfer(8)
    p = box(-50, 50, -40, 40, 0, 10).union(up)
    for x in (-50, 42):
        p = p.union(prism([(x, 30, 10), (x, -15, 10), (x, 30, 55)], (8, 0, 0)))
    p = p.cut(cyl(40, (0, 30, 55), (0, 10, 0))).cut(cyl(50, (0, 30, 55), (0, 3, 0)))
    for x in (-24, 24):
        for z in (31, 79):
            p = p.cut(cyl(5.5, (x, 30, z), (0, 10, 0)))
    for x in (-25, 25):
        p = p.cut(slot(x, -10, 25, 9, 0, 10, 90))
    p = p.cut(cyl(20, (0, -5, 0), (0, 0, 10))).cut(cyl(6, (0, -30, 0), (0, 0, 10)))
    return p.cut(box(22, 38, 30, 40, 88, 100))


def a07():
    p = box(-75, -25, -35, 35, 0, 20).union(box(-25, 25, -35, 35, 0, 35)).union(box(25, 75, -35, 35, 0, 50))
    p = p.cut(prism([(-75, -35, 0), (-65, -35, 0), (-75, -25, 0)], (0, 0, 20)))
    p = p.cut(prism([(40, -35, 50), (60, -35, 50), (50, -35, 40)], (0, 70, 0)))
    for y in (-22, 22):
        p = p.cut(cyl(8, (-60, y, 20), (0, 0, -12)))
        for x in (-15, 15):
            p = p.cut(cyl(6.8, (x, y, 35), (0, 0, -18)))
    p = p.cut(cyl(25, (0, 0, 35), (0, 0, -15))).cut(cyl(8, (75, 0, 30), (-75, 0, 0)))
    p = p.cut(box(-75, 75, -35, -29, 6, 14)).cut(box(-75, 75, 29, 35, 6, 14))
    return p.cut(box(-40, 60, -20, 20, 0, 8).edges("|Z").fillet(5))


def a08():
    body = box(-40, 60, -40, 40, 0, 50).edges("|Y and >Z and >X").chamfer(5)
    p = body.union(box(-60, -40, -40, 40, 0, 15))
    p = p.cut(prism([(-10, -40, 0), (30, -40, 0), (37, -40, 12), (-17, -40, 12)], (0, 80, 0)))
    p = p.cut(cyl(18, (10, -40, 30), (0, 80, 0))).cut(cyl(28, (10, -40, 30), (0, 8, 0)))
    for y in (-28, 28):
        for x in (-28, 48):
            p = p.cut(cyl(5, (x, y, 50), (0, 0, -15)))
    for y in (-25, 0, 25):
        p = p.cut(cyl(5, (60, y, 6), (-28, 0, 0)))
    for y in (-25, 25):
        p = p.cut(cyl(7, (-50, y, 0), (0, 0, 15)))
    return p.cut(cyl(6, (30, 0, 50), (0, 0, -38)))


def a09():
    p = box(-50, 50, -35, 35, 0, 10).edges("|Z and <X").fillet(12)
    p = p.union(box(-35, 30, 30, 35, 10, 16))
    p = p.union(box(40, 50, -30, 30, 10, 60)).union(cyl(60, (40, 0, 60), (10, 0, 0)))
    p = p.union(prism([(40, -30, 10), (20, -30, 10), (40, -30, 30)], (0, 8, 0)))
    p = p.union(cyl(18, (37, 0, 60), (3, 0, 0))).cut(cyl(8, (37, 0, 60), (13, 0, 0)))
    arc = cq.Workplane("YZ", origin=(40, 0, 60)).moveTo(20, 0).threePointArc((0, 20), (-20, 0)).wire()
    path_slot = cyl(46, (40, 0, 60), (10, 0, 0)).cut(cyl(34, (40, 0, 60), (10, 0, 0)))
    wedge = prism([(40, 0, 60), (40, 40 * 0.8660254, 80), (40, 40, 110), (40, -40, 110), (40, -40 * 0.8660254, 80)], (10, 0, 0))
    path_slot = path_slot.intersect(wedge)
    for sign in (-1, 1):
        path_slot = path_slot.union(cyl(6, (40, sign * 20 * 0.8660254, 70), (10, 0, 0)))
    p = p.cut(path_slot)
    p = p.cut(slot(-15, 0, 40, 6.5, 0, 10)).cut(slot(-15, 0, 48, 14, 0, 5))
    for x in (-10, 5):
        p = p.cut(box(x - 2, x + 2, 13, 27, 0, 10))
    return p.cut(cyl(16, (-28, -20, 10), (0, 0, -5)))


def a10():
    p = box(-80, 80, -22.5, 22.5, 0, 14).edges("|Z").fillet(10)
    p = p.union(box(-36, 36, -22.5, 22.5, 14, 48)).union(cyl(72, (0, -22.5, 48), (0, 45, 0)))
    p = p.union(prism([(30, -5, 14), (50, -5, 14), (30, -5, 40)], (0, 10, 0)))
    p = p.union(prism([(-30, -5, 14), (-50, -5, 14), (-30, -5, 40)], (0, 10, 0)))
    p = p.union(cyl(14, (0, 0, 78), (0, 0, 12)))
    p = p.cut(cyl(30, (0, -22.5, 48), (0, 45, 0))).cut(cyl(47, (0, -22.5, 48), (0, 14, 0)))
    for x, z in ((0, 30), (25.981, -15), (-25.981, -15)):
        p = p.cut(cyl(4.2, (x, -22.5, 48 + z), (0, 12, 0)))
    p = p.cut(cyl(5, (0, 0, 48), (0, 0, 42))).cut(cyl(6, (10, 14, 48), (0, 0, 42)))
    for x in (-64, 64):
        p = p.cut(slot(x, 0, 18, 11, 0, 14))
    return p.cut(box(-45, 45, -22.5, 22.5, 0, 3))


PARTS = [
    dict(id="a01", title="Slotted adjustment plate", level="simple", family="plate", style="clean", build=a01, views=["front", "top"],
         dims=[("front", (-70, 0), (70, 0), 65, "140"), ("front", (-70, 8), (-70, 0), -70, "8"),
               ("top", (-70, -30), (70, -30), 110, "140"), ("top", (-70, 30), (-70, -30), -70, "60"),
               ("top", (-55, -15), (-5, -15), 215, "50"), ("top", (-5, 15), (-5, -15), 70, "30"),
               ("top", (70, 20), (70, -20), 80, "40"), ("top", (45, -20), (70, -20), 165, "25"),
               ("top", (-70, -15), (-55, -15), 215, "15")],
         leaders=[("top", (-5, 15), (120, -60), "2x SLOT 9 WIDE"), ("top", (52.07, 7.07), (330, -40), "Ø20 THRU"),
                  ("top", (47.3, 22.3), (375, -30), "2x Ø6.6 THRU"), ("top", (67.07, -27.07), (170, 40), "4x R10")],
         notes=["ALL HOLES AND SLOTS THRU. SLOT ENDS FULL RADIUS. HOLES AND SLOTS SYMMETRIC ABOUT THE HORIZONTAL CENTRE LINE.", "ALL DIMENSIONS IN MM"],
         brief="Flat solid steel plate 140 (X) x 60 (Y) x 8 thick, four vertical corners R10. Origin at the plate centre. Two parallel "
               "round-ended slots running along X, each 9 wide and 50 long overall, centred at X=-30 and Y=+15 / Y=-15 (slot ends at X=-55 "
               "and X=-5), all the way through. One Ø20 through hole at X=45, Y=0. Two Ø6.6 through holes at X=45, Y=+20 and Y=-20. "
               "Nothing hidden, no counterbores, no chamfers."),
    dict(id="a02", title="Vise soft jaw", level="simple", family="fixture", style="hand", build=a02, views=["front", "side", "top"],
         dims=[("front", (-60, 0), (60, 0), 75, "120"), ("front", (-60, 45), (-60, 0), -70, "45"), ("side", (-12.5, 0), (12.5, 0), 75, "25"),
               ("front", (-40, 14), (40, 14), -355, "80")],
         leaders=[("front", (43, 17), (205, -60), "2 holes 9"), ("top", (2, -9), (190, 170), "V grooves 90 deg")],
         notes=["bolt holes counterbored 15 for the screw heads", "for round stock, bolts to the vise"],
         brief="Solid jaw block 120 (X) x 25 (Y) x 45 high (Z). The gripping face is the front face (Y=-12.5). Vertical 90 degree V groove in "
               "the front face at X=0, 12 wide and 6 deep, full height. Horizontal 90 degree V groove in the front face at height Z=32, 8 wide "
               "and 4 deep, full length. Two bolt holes through the 25 thickness at X=+40 and X=-40 (80 apart), height Z=14: Ø9 through, "
               "counterbored Ø15 x 9 deep from the front face. No other features, no chamfers."),
    dict(id="a03", title="Gusseted angle bracket", level="medium", family="bracket", style="clean", build=a03, views=["front", "side", "top"],
         dims=[("front", (-40, 0), (40, 0), 85, "80"), ("front", (-40, 70), (-40, 0), -125, "70"), ("front", (-40, 48), (-40, 0), -70, "48"),
               ("front", (-25, 0), (25, 0), 40, "50"), ("front", (40, 58), (40, 38), 65, "20"),
               ("side", (-30, 0), (30, 0), 85, "60"), ("side", (22, 70), (30, 70), -45, "8"), ("side", (30, 8), (30, 0), 65, "8"),
               ("side", (-18, 8), (22, 8), 97, "40"), ("side", (-18, 48), (-18, 8), -110, "40"),
               ("top", (-40, 30), (-40, -10), -70, "40"), ("top", (-25, 30), (25, 30), -45, "50")],
         leaders=[("front", (-25, 52.5), (130, -290), "Ø9 THRU"), ("front", (29.5, 50), (120, -110), "SLOT 9 x 20"), ("front", (36.5, 66.5), (130, -90), "2x R12"),
                  ("top", (4, 0), (420, -60), "GUSSET 8 THICK, ON CENTRE LINE"), ("top", (29.5, -10), (220, 0), "2x Ø9 THRU"),
                  ("top", (36.5, -26.5), (170, 40), "2x R12")],
         notes=["SYMMETRIC HOLE POSITIONS ABOUT THE VERTICAL CENTRE LINE. HOLE AND SLOT CENTRE HEIGHT 48.", "ALL HOLES THRU. SOLID PART. NO INSIDE FILLETS. ALL DIMENSIONS IN MM."],
         brief="Solid L bracket, one piece. Base 80 (X) x 60 (Y) x 8 thick, front two vertical corners R12. Upright wall along the back edge "
               "(Y=22 to 30), 80 wide, 8 thick, 70 high measured from the underside, its two top corners R12. One triangular gusset 8 thick on the "
               "centre line (X=-4 to 4), 40 forward from the upright (to Y=-18) and 40 high above the base (to Z=48). Base: two Ø9 through "
               "holes at X=+25 and X=-25, 40 from the back face (Y=-10). Upright: Ø9 through hole at X=-25, Z=48; vertical round-ended slot 9 wide x 20 "
               "long overall at X=+25, centred at Z=48. Sharp inside corners, nothing hidden."),
    dict(id="a04", title="Clevis mount", level="medium", family="mount", style="hand", build=a04, views=["front", "side", "top"],
         dims=[("front", (-45, 0), (45, 0), 75, "90"), ("front", (-11, 68), (11, 68), -55, "22"), ("side", (30, 50), (30, 0), 80, "50"),
               ("side", (-30, 0), (30, 0), 75, "60")],
         leaders=[("side", (5.7, 55.7), (300, -170), "pin 16"), ("top", (38, 23), (260, -60), "4 holes 8.5"), ("front", (20, 50), (185, -150), "M6 set screw")],
         notes=["one ear has a boss outside"],
         brief="Solid clevis, one piece. Base plate 90 (X) x 60 (Y) x 12 thick, vertical corners R8, four Ø8.5 through holes on a 70 (X) x 40 (Y) "
               "rectangle centred on the plate. Two parallel ears stand on it, each 14 thick in X and 36 wide in Y (Y=-18 to 18), gap 22 between them "
               "(ears X=-25 to -11 and X=11 to 25). Ear tops are full R18 rounds centred on the pin axis at Z=50, so overall height is 68. Pin hole Ø16 "
               "along X through both ears at Y=0, Z=50. The right ear (+X) has a round boss Ø26 standing 4 out from its outer face (to X=29), "
               "concentric with the pin; the left ear has none. Set screw hole for M6: Ø5 tapping drill in the right ear only, from its front edge face "
               "(Y=-18) along Y at X=18, Z=50, running into the pin hole and stopping there. No fillets at the ear roots."),
    dict(id="a05", title="Shaft clamp block", level="medium", family="mount", style="persp", build=a05,
         dims=[((-40, -18, 0), (40, -18, 0), 90, "80"), ((40, -18, 0), (40, 18, 0), 80, "36")],
         leaders=[((-7.07, -18, 37.07), (-420, -200), "for 20 shaft"), ((22, 0, 51), (330, -130), "M6 clamp screw")],
         notes=["slit so the screw pinches the shaft"],
         brief="Solid clamp block. Foot flange 80 (X) x 36 (Y) x 10 thick. Central block 44 wide (X=-22 to 22), same 36 depth, top at Z=56 overall "
               "height. Shaft bore Ø20 through along Y at X=0, Z=30. A 3 wide slit (X=-1.5 to 1.5) runs up from the bore through the top, full depth in Y. "
               "Clamp screw along X at Y=0, Z=48: right half has Ø6.5 clearance hole with Ø11 x 6 deep counterbore in the right face; left half "
               "has a Ø5 tapping hole for M6, blind, 15 deep from the slit face, it does not break out on the left. Two Ø7 through holes in the foot at "
               "X=+31 and X=-31, Y=0. Underside relief channel 24 wide (X=-12 to 12) x 3 deep, full depth in Y. No fillets."),
    dict(id="a06", title="Motor mount bracket", level="complex", family="mount", style="clean", build=a06, views=["front", "side", "top"],
         dims=[("front", (-50, 0), (50, 0), 75, "100"), ("front", (-50, 100), (-50, 0), -125, "100"), ("front", (-50, 55), (-50, 0), -70, "55"),
               ("side", (-40, 0), (40, 0), 75, "80"), ("side", (30, 100), (40, 100), -45, "10"), ("side", (40, 10), (40, 0), 60, "10"),
               ("side", (-15, 10), (30, 10), 90, "45"), ("side", (-15, 55), (-15, 10), -170, "45"),
               ("top", (-50, 40), (-50, -5), -70, "45"), ("top", (-50, 40), (-50, -10), -120, "50"), ("top", (-50, 40), (-50, -30), -170, "70"),
               ("top", (-25, 40), (25, 40), -45, "50"), ("top", (42, 40), (50, 40), -45, "8")],
         leaders=[("front", (30, 88), (60, -245), "NOTCH 16 WIDE x 12 DEEP, CENTRE 30 FROM CENTRE LINE"), ("front", (46, 96), (95, -160), "2x CHAMFER 8 x 45°"),
                  ("front", (26.7, 79), (175, 0), "4x Ø5.5 *"), ("front", (24, 62), (190, 40), "Ø50 CBORE"), ("front", (18, 46.3), (225, 40), "Ø40 THRU"),
                  ("top", (29.5, -14), (230, -10), "2x SLOT 9 x 25 LONG OVERALL, THRU"), ("top", (10, -5), (330, -120), "Ø20 THRU"),
                  ("top", (3, -30), (390, 20), "Ø6 THRU"), ("top", (46, 15), (150, -90), "2x GUSSET 8 THICK, FLUSH WITH THE SIDES")],
         notes=["* 4x Ø5.5 THRU ON A 48 x 48 SQUARE CENTRED ON THE Ø40 BORE.  Ø50 COUNTERBORE IS 3 DEEP FROM THE FRONT FACE OF THE UPRIGHT.",
                "BORE, Ø20 AND Ø6 HOLES ON THE CENTRE LINE. SLOTS SYMMETRIC ABOUT IT. SOLID PART. NO INSIDE FILLETS. MM."],
         brief="Solid one-piece motor bracket. Base 100 (X) x 80 (Y) x 10 thick, square corners. Upright plate along the back (Y=30 to 40), 100 wide, 10 "
               "thick, top at Z=100, two top corners chamfered 8 x 45 degrees. Two triangular gussets 8 thick flush with the left and right sides (X=-50 "
               "to -42 and 42 to 50), 45 forward of the upright (to Y=-15) and 45 above the base (to Z=55). Upright: Ø40 through bore at X=0, Z=55, with "
               "Ø50 counterbore 3 deep from the front face; four Ø5.5 through holes on a 48 x 48 square centred on the bore; rectangular cable notch in the "
               "top edge 16 wide x 12 deep centred at X=+30. Base: two slots along Y, 9 wide x 25 long overall, at X=+25 and -25, centred at Y=-10; Ø20 "
               "through hole at X=0, Y=-5; Ø6 through hole at X=0, Y=-30. Nothing hidden."),
    dict(id="a07", title="Stepped fixture block", level="complex", family="fixture", style="clean", build=a07, views=["front", "side", "top"], hidden=False,
         dims=[("front", (-75, 0), (75, 0), 90, "150"), ("front", (-75, 0), (-25, 0), 45, "50"), ("front", (-25, 0), (25, 0), 45, "50"),
               ("front", (-75, 20), (-75, 0), -60, "20"), ("front", (25, 50), (25, 35), -70, "15"), ("front", (75, 50), (75, 0), 115, "50"),
               ("front", (75, 14), (75, 6), 60, "8"), ("front", (75, 6), (75, 0), 60, "6"), ("front", (-25, 35), (-25, 20), -70, "15"), ("front", (40, 50), (60, 50), -45, "20"),
               ("side", (-35, 0), (35, 0), 75, "70"), ("side", (35, 30), (35, 0), 70, "30"), ("side", (-35, 14), (-29, 14), -45, "6"),
               ("top", (-75, 22), (-75, -22), -70, "44"), ("top", (-75, -35), (-60, -35), 45, "15"), ("top", (-15, 35), (15, 35), -45, "30"), ("top", (-60, -35), (0, -35), 45, "60"),
               ("top", (0, -35), (50, -35), 45, "50")],
         leaders=[("side", (4, 30), (420, -90), "Ø8 AIR PORT"), ("top", (-57, 25), (15, -118), "2x Ø8 DOWEL HOLES"),
                  ("top", (18.4, 22), (560, -50), "4x M8 TAPPED"), ("top", (12.5, 0), (600, 0), "Ø25 LOCATING BORE"),
                  ("top", (-70, -30), (-60, 110), "10 x 45°"), ("top", (50, -10), (350, 60), "V GROOVE 90°, FULL LENGTH")],
         notes=["CLAMP SLOTS 8 x 6 ON BOTH LONG SIDES, FULL LENGTH.  TAPPED HOLES 44 APART LIKE THE DOWELS.", "HIDDEN EDGES AND UNDERSIDE NOT SHOWN.  MM."],
         brief="One solid block, 150 (X) x 70 (Y), with three steps each 50 long in X: left step top at Z=20 (X=-75 to -25), middle at Z=35 (X=-25 to 25), "
               "right at Z=50 (X=25 to 75). Left front vertical corner chamfered 10 x 45 degrees. Left step: two Ø8 dowel holes at X=-60, Y=+22/-22, blind "
               "12 deep, flat bottom. Middle step: four M8 tapped holes modelled as Ø6.8, blind 18 deep, at X=+15/-15, Y=+22/-22; Ø25 locating bore at "
               "X=0, Y=0, blind 15 deep (floor at Z=20). Right step: 90 degree V groove along Y at X=50, 20 wide and 10 deep, full length. Air port Ø8 "
               "from the right face at Y=0, Z=30, running along X into the Ø25 bore and stopping there (it connects to the bore). Clamp slots along "
               "both long sides (front and back), full length, 8 high (Z=6 to 14) and 6 deep. Underside has a rectangular weight pocket 100 x 40, 8 deep, "
               "corners R5, from X=-40 to 60 and Y=-20 to 20. No other cavities."),
    dict(id="a08", title="Dovetail slide carriage", level="complex", family="slide", style="hand", build=a08, views=["front", "side", "top"],
         dims=[("front", (-60, 0), (60, 0), 90, "120"), ("front", (60, 50), (60, 0), 70, "50"), ("side", (-40, 0), (40, 0), 75, "80"),
               ("front", (-10, 0), (30, 0), -38, "40"), ("front", (-60, 15), (-60, 0), -60, "15")],
         leaders=[("front", (16.4, 36.4), (50, -215), "nut bore 18, counterbored"), ("side", (25, 6), (250, -90), "3 gib screws M6"),
                  ("top", (48, 28), (260, -30), "4 x M6"), ("top", (32, 0), (400, 20), "oil hole")],
         notes=["dovetail runs right through"],
         brief="Solid carriage 120 (X) x 80 (Y) x 50 high. Main body X=-40 to 60, full 50 high; a low shelf on the left, X=-60 to -40, only 15 high. "
               "The body's top right edge has a 5 x 45 degree chamfer along Y. Female dovetail slot in the underside, along Y, right through, centred at X=10: "
               "40 wide at the bottom opening, 54 wide at the root, 12 deep (about 60 degree flanks). Screw nut bore Ø18 through along Y at X=10, Z=30, "
               "counterbored Ø28 x 8 deep from the front face only. Four M6 tapped holes in the top, modelled Ø5, blind 15 deep, at X=-28 and X=48, Y=+28/-28. "
               "Three M6 gib screw holes, modelled Ø5, from the right face along X at Z=6, Y=-25, 0, 25, going through into the dovetail flank. Shelf: two "
               "Ø7 through holes at X=-50, Y=+25/-25. Oil hole Ø6 vertical from the top at X=30, Y=0, down into the dovetail root (it breaks through)."),
    dict(id="a09", title="Tilting camera mount", level="complex", family="bracket", style="hand", build=a09, views=["front", "side", "top"],
         dims=[("front", (-50, 0), (50, 0), 75, "100"), ("front", (-50, 10), (-50, 0), -65, "10"), ("side", (-35, 0), (35, 0), 75, "70"),
               ("side", (30, 60), (30, 0), 90, "60")],
         leaders=[("side", (3, 63), (330, -190), "pivot hole"), ("side", (17, 71), (260, -40), "tilt slot"), ("top", (-36, -20), (-120, 30), "bubble level"),
                  ("top", (2, 0), (460, 20), "camera screw slot 6.5 x 40"), ("top", (7, 20), (425, -40), "2 strap slots")],
         notes=["screw head must not stick out below"],
         brief="Solid one-piece mount. Base 100 (X) x 70 (Y) x 10 thick, the two left vertical corners R12, the right ones square. Upright plate on the right, "
               "10 thick (X=40 to 50), 60 wide (Y=-30 to 30), with a full R30 round top centred at Z=60, so overall height is 90. Pivot hole Ø8 through "
               "along X at Y=0, Z=60, with a round boss Ø18 standing 3 proud on the inner (left) face. Curved tilt slot above the pivot, 6 wide, centre "
               "radius 20 about the pivot, from 30 to 150 degrees (120 degrees, slot end centres at Y=+/-17.32, Z=70), round ends, through. One "
               "triangular gusset at the front edge of the upright only: 8 thick (Y=-30 to -22), 20 x 20, on the inner side. Anti-twist lip along the back "
               "edge of the base: X=-35 to 30, 5 wide (Y=30 to 35), 6 high above the base. Camera screw slot along X, 6.5 wide x 40 long overall, "
               "centred X=-15, Y=0, through; underneath it a round-ended recess for the screw head 14 wide x 48 long, 5 deep from the underside. Two "
               "strap slots 4 (X) x 14 (Y), square ends, through, at X=-10 and X=5, centred Y=20. Bubble level pocket Ø16, blind 5 deep from the top, at X=-28, Y=-20."),
    dict(id="a10", title="Bearing pillow block", level="complex", family="mount", style="persp", build=a10,
         dims=[((-80, -22.5, 0), (80, -22.5, 0), 90, "160"), ((80, -22.5, 0), (80, 22.5, 0), 80, "45")],
         leaders=[((16.6, -22.5, 64.6), (420, -200), "bearing 47"), ((0, 0, 90), (-300, -20), "grease hole")],
         notes=["bearing pressed in from the front", "3 cover screws M5"],
         brief="Solid cast-style pillow block. Foot 160 (X) x 45 (Y) x 14 thick, vertical corners R10. Housing: round Ø72 barrel along Y, full 45 deep, "
               "axis at X=0, Z=48, joined to the foot by a 72 wide straight-sided block (X=-36 to 36) below the axis; barrel top at Z=84. Bore from the "
               "front face (Y=-22.5): bearing seat Ø47 x 14 deep, then Ø30 right through to the back, leaving a shoulder. Three M5 cover screw holes in the "
               "front face, modelled Ø4.2, blind 12 deep, on a 60 diameter circle around the bore: one straight above the axis, the others 120 degrees "
               "either side. Grease boss Ø14 on top at X=0, Y=0, its top at Z=90 (overall height 90), with a Ø5 hole straight down into the Ø30 bore. "
               "Sensor hole Ø6 vertical, from the top of the barrel at X=10, Y=14 down into the Ø30 bore. One triangular rib each side, 10 thick (Y=-5 "
               "to 5), from the housing side out to X=+/-50 at the foot and up to a sloping line ending at Z=40 at X=+/-30 (so it meets the housing "
               "side X=+/-36 at Z=32.2). Two bolt slots in the foot, through, 11 wide x 18 long overall along X, at X=+64/-64, Y=0. Underside relief "
               "channel 90 wide (X=-45 to 45) x 3 deep, full depth in Y. No other fillets."),
]


def tangent_edges_marked(build):
    """Mark smooth (tangent) edges after the booleans, so the drawings do not show them as real edges."""
    def run():
        shape = build().val()
        BRepLib.EncodeRegularity_s(shape.wrapped)
        return shape
    return run


for part in PARTS:
    part["build"] = tangent_edges_marked(part["build"])
