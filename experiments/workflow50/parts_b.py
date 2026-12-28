"""Group b: turned and round parts with secondary features. See README.md for the format."""
import math

import cadquery as cq


def zcyl(d, z0, z1, x=0.0, y=0.0):
    return cq.Workplane("XY", origin=(x, y, z0)).circle(d / 2).extrude(z1 - z0)


def xcyl(d, x0, x1, y=0.0, z=0.0):
    return cq.Workplane("YZ", origin=(x0, y, z)).circle(d / 2).extrude(x1 - x0)


def ycyl(d, y0, y1, x=0.0, z=0.0):
    return cq.Workplane("XZ", origin=(x, y0, z)).circle(d / 2).extrude(-(y1 - y0))


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def polar(r, deg):
    return r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg))


# ---------------------------------------------------------------- b01 flanged hub (vertical axis)
def b01():
    p = (cq.Workplane("XZ").moveTo(0, 0).lineTo(50, 0).lineTo(50, 10).lineTo(29, 10)
         .radiusArc((25, 14), 4).lineTo(25, 38).lineTo(23, 40).lineTo(0, 40).close().revolve(360, (0, 0, 0), (0, 1, 0)))
    p = p.cut(zcyl(25, -1, 41))
    for a in (45, 135, 225, 315):
        p = p.cut(zcyl(9, -1, 11, *polar(38, a)))
    return p


# ---------------------------------------------------------------- b02 wire spool (axis X)
def b02():
    p = xcyl(60, -40, -34).union(xcyl(28, -34, 35)).union(xcyl(50, 35, 40))
    p = p.cut(xcyl(10, -41, 41)).cut(xcyl(18, -41, -26)).cut(box(34, 41, -2, 2, 17, 30))
    return p.translate((0, 0, 30))


# ---------------------------------------------------------------- b03 V-belt pulley (axis X)
def b03():
    pts = [(-18, 0), (-18, 19), (-17, 20), (-10, 20), (-10, 41), (-18, 41), (-18, 60), (-13, 60), (-10, 49), (-2, 49), (1, 60),
           (6, 60), (6, 41), (-2, 41), (-2, 20), (17, 20), (18, 19), (18, 0)]
    p = cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (1, 0, 0))
    p = p.cut(xcyl(20, -19, 19)).cut(box(-19, 19, -3, 3, 0, 12.8))
    for k in range(6):
        y, z = polar(30.5, 90 + 60 * k)
        p = p.cut(xcyl(14, -12, 0, y, z))
    p = p.cut(zcyl(5, 5, 25, 12))
    return p.translate((0, 0, 60))


# ---------------------------------------------------------------- b04 stepped gearbox shaft (axis X)
def b04():
    pts = [(-100, 0), (-100, 8.5), (-98.5, 10), (-70, 10), (-70, 12.5), (-32, 12.5), (-32, 11.5), (-30, 11.5), (-30, 22),
           (-22, 22), (-22, 16), (40, 16), (40, 11.5), (42, 11.5), (42, 12.5), (70, 12.5), (70, 9), (92, 9), (92, 8),
           (94, 8), (94, 9), (98.5, 9), (100, 7.5), (100, 0)]
    p = cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (1, 0, 0))
    p = p.cut(cq.Workplane("XY", origin=(8, 0, 11)).slot2D(40, 10).extrude(10))                     # top keyway, 5 deep
    p = p.cut(cq.Workplane("XZ", origin=(-85, -6.5, 0)).slot2D(22, 6).extrude(10))                  # front keyway, 3.5 deep
    p = p.cut(zcyl(5, -20, 20, 55)).cut(xcyl(7, 80, 101)).cut(box(74, 88, -10, 10, 7, 12))
    return p.translate((0, 0, 22))


# ---------------------------------------------------------------- b05 valve body (run axis X, bonnet up)
def b05():
    z = 40
    p = xcyl(40, -60, 60, 0, z).union(xcyl(80, -70, -58, 0, z)).union(xcyl(80, 58, 70, 0, z))
    p = p.union(zcyl(60, 12, 92)).union(zcyl(84, 90, 100)).union(zcyl(20, 4, 16)).union(ycyl(22, -52, 0, 0, 68))
    p = p.cut(zcyl(44, 20, 101)).cut(zcyl(52, 96, 101)).cut(xcyl(25, -71, 71, 0, z)).cut(xcyl(32, 50, 71, 0, z))
    p = p.cut(zcyl(8, 0, 30)).cut(ycyl(10, -53, 0, 0, 68))
    for a in (45, 135, 225, 315):
        u, v = polar(31, a)
        p = p.cut(xcyl(9, -71, -57, u, z + v)).cut(xcyl(9, 57, 71, u, z + v))
        p = p.cut(zcyl(7, 89, 101, *polar(35, a)))
    return p.translate((0, 5, 0))


# ---------------------------------------------------------------- b06 offset pipe reducer (vertical)
def cone(d0, d1, z0, z1, x1):
    return cq.Workplane("XY", origin=(0, 0, z0)).circle(d0 / 2).workplane(offset=z1 - z0).center(x1, 0).circle(d1 / 2).loft(ruled=True)


def b06():
    p = zcyl(120, 0, 12).union(cone(80, 50, 12, 80, 15)).union(zcyl(80, 80, 90, 15))
    p = p.cut(zcyl(70, -1, 12)).cut(cone(70, 40, 12, 80, 15)).cut(zcyl(40, 80, 91, 15))
    for a in (45, 135, 225, 315):
        x, y = polar(50, a)
        p = p.cut(zcyl(11, -1, 13, x, y))
        x, y = polar(32, a)
        p = p.cut(zcyl(9, 79, 91, x + 15, y))
    return p


# ---------------------------------------------------------------- b07 engine piston (vertical)
def b07():
    p = zcyl(80, 0, 75).faces(">Z").chamfer(1)
    for z0, z1 in ((66, 69), (59, 62), (50, 54)):
        p = p.cut(zcyl(90, z0, z1).cut(zcyl(74, z0, z1)))
    core = zcyl(60, -1, 60)
    for s in (1, -1):                                   # pin bosses stay inside the core
        core = core.cut(ycyl(34, 12, 45, 0, 30) if s > 0 else ycyl(34, -45, -12, 0, 30))
    p = p.cut(core).cut(ycyl(20, -45, 45, 0, 30))
    p = p.cut(box(-30, 30, 34, 45, -1, 46)).cut(box(-30, 30, -45, -34, -1, 46))
    p = p.cut(box(-18, 18, -45, 45, -1, 8))
    p = p.cut(zcyl(50, 71, 76)).cut(zcyl(26, 69, 76, 14, 14))
    p = p.cut(box(-45, -25, -7, 7, 51, 53)).cut(box(25, 45, -7, 7, 51, 53))
    p = p.cut(box(-7, 7, -45, -25, 51, 53)).cut(box(-7, 7, 25, 45, 51, 53))
    return p


# ---------------------------------------------------------------- b08 lens barrel with foot (axis Y)
def b08():
    z = 48
    p = ycyl(70, -45, -25, 0, z).union(ycyl(76, -25, 0, 0, z)).union(ycyl(64, 0, 35, 0, z)).union(ycyl(56, 35, 45, 0, z))
    for k in range(24):
        g = box(36.5, 40, -26, 1, -1.5, 1.5).val().rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), 15 * k + 7.5)
        p = p.cut(cq.Workplane("XY").add(g.translate(cq.Vector(0, 0, z))))
    lug = ycyl(62, 40, 45, 0, z)
    keep = None
    for a in (90, 210, 330):
        q = [(0, 0), polar(50, a - 20), polar(50, a + 20)]
        w = cq.Workplane("XZ", origin=(0, 39, z)).polyline(q).close().extrude(-7)
        keep = w if keep is None else keep.union(w)
    p = p.union(lug.intersect(keep))
    p = p.union(box(-12, 12, 2, 32, 0, z - 25)).union(xcyl(14, 28, 44, 18, z))
    p = p.cut(ycyl(62, -46, -37, 0, z)).cut(ycyl(54, -38, 10, 0, z)).cut(ycyl(40, 9, 46, 0, z))
    p = p.cut(xcyl(5, 15, 45, 18, z)).cut(zcyl(8, -1, 12, 0, 17))
    return p.translate((-3, 0, 0))


# ---------------------------------------------------------------- b09 bayonet cap (vertical)
def b09():
    p = zcyl(64, 0, 30).faces(">Z").chamfer(2)
    p = p.cut(zcyl(56, -1, 25))
    bar = box(-25, 25, -5, 5, 29, 42).edges("|Z").fillet(4.5).faces(">Z").chamfer(1)
    p = p.union(bar).cut(zcyl(4, 20, 35, 0, -18))
    for a in (-70, 50, 170):
        entry = box(20, 40, -4, 4, -1, 16)
        sector = [(0, 0)] + [polar(45, t) for t in range(0, 31, 5)]
        leg = cq.Workplane("XY", origin=(0, 0, 8)).polyline(sector).close().extrude(8).cut(zcyl(40, 7, 17))
        cutter = entry.union(leg).val().rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), a)
        p = p.cut(cq.Workplane("XY").add(cutter))
    return p


# ---------------------------------------------------------------- b10 eccentric drive (axis Y)
def b10():
    z, hx = 45, 15
    p = ycyl(90, -3, 17, 0, z).cut(ycyl(100, 2, 12, 0, z).cut(ycyl(82, 2, 12, 0, z)))
    hub = ycyl(40, -25, 25, hx, z).faces("<Y or >Y").chamfer(1.5)
    p = p.union(hub).union(ycyl(10, -15, 0, 12, z + 32))
    p = p.cut(ycyl(22, -26, 26, hx, z)).cut(box(hx - 3, hx + 3, -26, 26, z, z + 13.8))
    p = p.cut(ycyl(20, -5, 20, -22, z)).cut(ycyl(14, -5, 20, -12, z + 24)).cut(ycyl(14, -5, 20, -12, z - 24))
    p = p.cut(ycyl(5, -5, 3, 30, z - 22)).cut(zcyl(6, z + 5, z + 25, hx, -15))
    return p


C45 = math.sqrt(0.5)
B9 = (math.cos(math.radians(42)) * 32, math.sin(math.radians(42)) * 32)

PARTS = [
    dict(id="b01", title="Flanged hub", level="simple", family="flange", style="clean", build=b01,
         views=["front", "top", "section"],
         dims=[("front", (-50, 0), (50, 0), 70, "Ø100"), ("front", (-25, 38), (25, 38), -75, "Ø50"),
               ("front", (-50, 0), (-50, 10), -60, "10"), ("front", (-50, 0), (-50, 40), -120, "40"),
               ("section", (-12.5, 0), (12.5, 0), 70, "Ø25")],
         leaders=[("top", (38 * C45 + 3, 38 * C45 + 3), (150, -110), "4 x Ø9 THRU"),
                  ("section", (26.2, 11.2), (150, -110), "FILLET R4"), ("section", (24, 39), (170, -60), "CHAMFER 2 x 45°")],
         notes=["4 HOLES EQUALLY SPACED ON Ø76 PITCH CIRCLE, AT 45° TO THE CENTRE LINES", "BORE Ø25 THROUGH.  ALL SIZES IN MM"],
         brief="Solid turned flanged hub, axis vertical (Z), everything concentric on X0 Y0. Flange: Ø100, 10 thick, Z0 to Z10. "
               "Boss: Ø50 from the flange up to Z40 (overall height 40). Concave fillet R4 where the boss meets the flange top. "
               "2 mm x 45° chamfer on the top outer edge of the boss only. Plain bore Ø25 right through, no keyway, no bore chamfers. "
               "Four Ø9 plain through-holes in the flange, equally spaced on a Ø76 pitch circle at 45, 135, 225 and 315 degrees "
               "(centres X±26.87 Y±26.87). Flange edges are sharp. Nothing else."),

    dict(id="b02", title="Wire spool", level="simple", family="spool", style="hand", build=b02,
         views=["front", "side"],
         dims=[("front", (-40, 0), (40, 0), 90, "80"), ("front", (-40, 0), (-40, 60), -80, "Ø60"),
               ("front", (0, 16), (0, 44), 50, "Ø28")],
         leaders=[("side", (3, 34), (290, -190), "bore 10"), ("side", (0, 51), (240, -140), "wire slot")],
         notes=["one flange is smaller", "bore is stepped inside - spring sits in the big flange end"],
         brief="Solid turned spool lying with its axis along X, axis at Y0 Z30, overall length 80 (X-40 to X40). Big flange on the left: Ø60, "
               "6 thick, X-40 to X-34. Core Ø28 from X-34 to X35. Small flange on the right: Ø50, 5 thick, X35 to X40. Bore Ø10 right through "
               "on the axis. Spring counterbore Ø18, 14 deep, in the left (big flange) end, flat bottom, X-40 to X-26. Wire slot in the "
               "small flange only: 4 wide (Y-2 to Y2), at 12 o'clock, cut through the 5 mm flange thickness and open at the rim, going in 8 mm from the "
               "rim to a flat floor 17 above the axis (Z47). All edges sharp, no fillets or chamfers."),

    dict(id="b03", title="V-belt pulley", level="medium", family="pulley", style="clean", build=b03,
         views=["front", "side", "section"],
         dims=[("front", (-18, 0), (18, 30), 70, "36"), ("front", (-18, 0), (-18, 120), -70, "Ø120"),
               ("front", (18, 40), (18, 80), 60, "Ø40"),
               ("side", (3, 50), (3, 72.8), 370, "22.8"),
               ("section", (-18, 0), (6, 0), 70, "24"), ("section", (-13, 120), (1, 120), -50, "14"),
               ("section", (-18, 19), (-18, 101), -60, "Ø82"),
               ("section", (-18, 50), (-18, 70), -130, "Ø20")],
         leaders=[("side", (26.4, 80), (330, -160), "6 x Ø14 THRU WEB, 60° APART ON Ø61 PCD"),
                  ("section", (-6, 109), (260, -30), "GROOVE Ø98 AT BOTTOM, 8 WIDE, 11 DEEP"), ("section", (12, 78), (200, -60), "Ø5 SET SCREW HOLE, RADIAL, INTO KEYWAY ONLY, 6 FROM HUB END"),
                  ("section", (17.5, 41), (170, 50), "CHAMFER 1 x 45°, HUB OD, BOTH ENDS")],
         notes=["HUB AND RIM FLUSH ON THE LEFT FACE", "WEB 8 THICK, CENTRED IN THE 24 RIM", "V-GROOVE CENTRED IN THE RIM",
                "KEYWAY 6 WIDE, FULL LENGTH, AT 12 O'CLOCK", "ONE WEB HOLE AT 12 O'CLOCK.  ALL SIZES IN MM"],
         brief="Turned single-groove V-belt pulley, axis along X, axis at Y0 Z60, overall 36 long (X-18 to X18), Ø120. Rim: Ø120 outside, Ø82 "
               "inside, 24 wide, X-18 to X6. V-groove centred in the rim at X-6: 14 wide at Ø120, 8 wide at the bottom, bottom at Ø98 "
               "(11 deep), straight flanks, flat bottom. Web: 8 thick, X-10 to X-2 (centred in the rim), so both sides of the web are recessed 8. "
               "Hub Ø40, X-18 to X18: flush with the rim on the left, sticks out 12 on the right; chamfer 1 x 45° on both outer hub ends. Bore Ø20 "
               "through. Keyway 6 wide at 12 o'clock over the full length, flat roof 12.8 above the axis (22.8 from the opposite bore wall). "
               "Six Ø14 through-holes in the web on a Ø61 pitch circle, 60° apart, one at 12 o'clock. One Ø5 radial set-screw hole from the top "
               "of the hub down into the keyway/bore at X12 (6 from the right end), one side only. No other fillets."),

    dict(id="b04", title="Gearbox shaft", level="complex", family="shaft", style="clean", build=b04,
         views=["front", "side", "top"],
         dims=[("front", (-100, 9.5), (-70, 9.5), 125, "30"), ("front", (-70, 9.5), (-30, 9.5), 125, "40"),
               ("front", (-30, 0), (-22, 0), 68, "8"), ("front", (-22, 9.5), (40, 9.5), 125, "62"), ("front", (-100, 12), (-100, 32), -50, "Ø20"), ("front", (-55, 9.5), (-55, 34.5), 5, "Ø25"),
               ("front", (5, 6), (5, 38), 5, "Ø32"), ("front", (59, 9.5), (59, 34.5), 5, "Ø25"), ("front", (100, 13), (100, 31), 50, "Ø18"),
               ("front", (40, 9.5), (70, 9.5), 125, "30"), ("front", (70, 9.5), (100, 9.5), 125, "30"),
               ("top", (-100, 0), (100, 0), 215, "200"), ("side", (-22, 22), (22, 22), 210, "Ø44"),
               ("top", (-12, 0), (28, 0), 160, "40"), ("top", (-22, 0), (-12, 0), 160, "10"),
               ("top", (-12, -5), (-12, 5), -15, "10"), ("top", (40, 0), (55, 0), 160, "15"),
               ("top", (70, 0), (74, 0), 110, "4"), ("top", (74, 0), (88, 0), 110, "14"),
               ("front", (-96, 22), (-74, 22), -105, "22"), ("front", (-100, 22), (-96, 22), -105, "4"),],
         leaders=[("front", (-78, 24), (5, -190), "KEYWAY B: 6 WIDE x 3.5 DEEP"), ("front", (-31, 33.5), (-50, -72), "UNDERCUT 2 x Ø23"),
                  ("front", (41, 33.5), (22, -72), "UNDERCUT 2 x Ø23"), ("front", (84, 29), (20, -145), "FLAT ON TOP, 2 DEEP"),
                  ("top", (8, 4), (60, -165), "KEYWAY A: 10 WIDE x 5 DEEP"), ("top", (56.5, 2), (50, -115), "Ø5 THRU"),
                  ("top", (100, 2), (110, -70), "Ø7 x 20 DEEP, FLAT BOTTOM, ON THE AXIS"),
                  ("top", (93, -8), (150, 40), "RING GROOVE 2 WIDE TO Ø16, 6 FROM THE END")],
         notes=["KEYWAY A ON TOP OF THE Ø32, KEYWAY B ON THE FRONT OF THE Ø20, BOTH WITH FULL-ROUND ENDS",
                "KEYWAY DEPTHS ARE MEASURED FROM THE SURFACE OF THE SHAFT", "CHAMFER 1.5 x 45° ON BOTH SHAFT ENDS",
                "ALL OTHER CORNERS SHARP.  SOLID SHAFT.  ALL SIZES IN MM"],
         brief="Solid turned gearbox shaft, axis along X, axis at Y0 Z22, 200 long (X-100 to X100). Steps from the left: Ø20 x 30 (X-100 to -70); "
               "Ø25 x 40 (X-70 to -30); collar Ø44 x 8 (X-30 to -22); Ø32 x 62 (X-22 to 40); Ø25 x 30 (X40 to 70); Ø18 x 30 (X70 to 100). "
               "Two undercuts 2 wide to Ø23: one on the left Ø25 against the collar (X-32 to -30), one on the right Ø25 against the Ø32 shoulder "
               "(X40 to 42). Retaining-ring groove 2 wide to Ø16 at X92 to 94 (6 from the right end). Chamfers 1.5 x 45° on both shaft ends. "
               "Keyway A on the Ø32, on top (+Z): 10 wide, 40 long overall, full-round ends, 5 deep from the Ø32 surface (floor 11 above the axis), "
               "X-12 to 28. Keyway B on the Ø20, facing the front (-Y): 6 wide, 22 long overall, round ends, 3.5 deep (floor 6.5 from the axis), X-96 to -74. "
               "Cross hole Ø5 vertically (Z) right through the right Ø25 at X55. Flat on top of the Ø18: 2 deep (7 above the axis), X74 to 88. "
               "Blind centre hole Ø7, 20 deep, flat bottom, on the axis in the right end. No fillets."),

    dict(id="b05", title="Valve body", level="complex", family="valve", style="clean", build=b05, hidden=False,
         views=["front", "side", "top"],
         dims=[("front", (-70, 0), (70, 0), 70, "140"), ("front", (-70, 0), (-70, 80), -70, "Ø80"),
               ("front", (-70, 80), (-58, 80), -50, "12"), ("front", (70, 0), (70, 40), 60, "40"), ("front", (70, 0), (70, 100), 120, "100"),
               ("front", (-42, 100), (42, 100), -50, "Ø84"),
               ("side", (-47, 0), (5, 0), 70, "52"), ("front", (-50, 20), (-50, 60), 5, "Ø40"),
               ("front", (-30, 84), (30, 84), 5, "Ø60"), ("front", (-10, 4), (10, 4), 45, "Ø20"), ("side", (-47, 0), (-47, 68), -60, "68"), ("side", (47, 90), (47, 100), 70, "10")],
         leaders=[("side", (27, 65), (230, -60), "4 x Ø9 THRU ON Ø62 PCD, BOTH ENDS"), ("side", (20, 45), (270, 30), "Ø32 / Ø25"),
                  ("top", (25, 33), (330, -90), "4 x Ø7 THRU FLANGE ON Ø70 PCD"), ("top", (11, -44), (300, 0), "BOSS Ø22, HOLE Ø10")],
         notes=["CAST BODY, CORED INSIDE.  ALL SIZES IN MM"],
         brief="Valve body, one solid cored inside. Run axis along X at Z40; vertical body axis at X0 Y5 (all Y positions here are from that body axis, which sits "
               "at Y5 because the side boss sticks out to the front). OUTSIDE: run pipe Ø40; two round end flanges Ø80 x 12 thick, overall 140 long (X±58 to X±70), "
               "each with four Ø9 through-holes on a Ø62 pitch circle at 45° to the centre lines. Vertical body cylinder Ø60 from Z12 up to the bonnet flange. "
               "Bonnet flange Ø84 x 10 thick, Z90 to Z100, with four Ø7 through-holes on a Ø70 pitch circle at 45°. Drain boss Ø20 under the body, "
               "bottom face at Z4 (8 below the body bottom at Z12). Tapping boss Ø22 on the front (-Y) side, axis horizontal at X0 Z68, end face 52 from the body axis. "
               "INSIDE: vertical chamber Ø44 open at the top, going down to a flat floor at Z20 (80 deep from the top face, 8 floor, 8 side wall). "
               "Gasket counterbore Ø52 x 4 deep at the top of the chamber. Run bore Ø25 at Z40 right through from the left flange face to the right one, crossing the chamber. "
               "Seat counterbore Ø32 x 20 deep in the RIGHT flange face only (X50 to X70). Drain hole Ø8 vertical through the drain boss up into the chamber. "
               "Tapping hole Ø10 through the front boss into the chamber (near wall only). All corners sharp, no threads."),

    dict(id="b06", title="Offset pipe reducer", level="medium", family="pipe fitting", style="hand", build=b06,
         views=["front", "top"],
         dims=[("front", (-60, 0), (60, 0), 80, "120"), ("front", (-60, 0), (-60, 90), -80, "90"), ("front", (-25, 90), (55, 90), -60, "80")],
         leaders=[("top", (39, 39), (230, -60), "4 holes 11"), ("top", (41, -26), (290, 60), "4 holes 9")],
         notes=["hollow pipe, same wall all the way", "top is shifted 15 to the right, flanges parallel"],
         brief="Hollow offset (eccentric) pipe reducer, vertical, flanges parallel, 90 high overall. Bottom flange Ø120 x 12 thick (Z0 to Z12) centred on X0 Y0. "
               "Top flange Ø80 x 10 thick (Z80 to Z90) centred on X15 Y0, so the top is shifted 15 to the right (+X). Between them a straight-sided slanted cone: outside Ø80 at Z12 "
               "(centre X0) to Ø50 at Z80 (centre X15). Wall 5 all the way: inside is Ø70 at Z12 to Ø40 at Z80 as a straight slanted cone with the same centres, "
               "a straight Ø70 hole through the bottom flange (centre X0) and a straight Ø40 hole through the top flange (centre X15). Open right through. "
               "Bottom flange: four Ø11 through-holes on a Ø100 pitch circle at 45°. Top flange: four Ø9 through-holes on a Ø64 pitch circle around X15, at 45°. "
               "No fillets, no gasket face."),

    dict(id="b07", title="Engine piston", level="complex", family="piston", style="hand", build=b07,
         views=["front", "side", "top"],
         dims=[("front", (-40, 0), (40, 0), 80, "Ø80"), ("front", (-40, 0), (-40, 75), -80, "75"), ("side", (34, 0), (34, 30), 110, "30")],
         leaders=[("front", (7, 37), (290, -60), "pin 20"), ("top", (23, 23), (240, -90), "valve pocket"), ("top", (17, -18), (280, 60), "dish 50")],
         notes=["hollow underneath, bosses inside for the pin", "3 ring grooves, bottom one is wider with 4 oil slots"],
         brief="Engine piston, vertical, centred on X0 Y0, Ø80 x 75 high, crown up, 1 x 45° chamfer on the crown edge. Three ring grooves all 3 deep (to Ø74): top groove 3 wide "
               "Z66 to 69, second 3 wide Z59 to 62, oil groove 4 wide Z50 to 54. Four oil slots in the oil groove, at front, back, left and right: each 14 wide x 2 high (Z51 to 53), "
               "through the wall into the hollow. HOLLOW from below: Ø60 cavity from Z0 up to a flat ceiling at Z60, so the skirt wall is 10 and the crown 15 thick before the dish. "
               "Pin bore Ø20 right through along Y (front to back) at X0 Z30. Two pin bosses Ø34 around it inside the cavity, joined to the skirt, inner faces at Y±12 (24 gap for the rod). "
               "Flat skirt recesses front and back: flat faces at Y±34, from Z0 up to Z46, full width of the chord. Skirt notch 36 wide (X±18) and 8 high from the bottom, cut front to back. "
               "Crown: round dish Ø50 x 4 deep, centred. One valve pocket Ø26 x 6 deep from the crown face, centred X14 Y14, off-centre, overlapping the dish. "
               "No other fillets; the pin is not offset."),

    dict(id="b08", title="Lens barrel with foot", level="complex", family="lens barrel", style="hand", build=b08,
         views=["front", "side", "top"],
         dims=[("side", (-45, 13), (45, 13), 160, "90"), ("front", (-41, 0), (-41, 86), -80, "86")],
         leaders=[("front", (18, 70), (180, -150), "opening 62"), ("side", (20, 48), (330, -200), "lock hole 5"), ("side", (28, 5), (260, 40), "tripod foot, screw hole underneath"), ("side", (-12, 86), (70, -90), "ring 76")],
         notes=["hollow tube - bore steps down inside", "24 grip grooves on the big ring, 3 lugs at the back"],
         brief="Hollow lens barrel, axis along Y (front is -Y) at X-3 Z48; 90 long, Y-45 to 45. OUTSIDE from the front: front ring Ø70 x 20 (Y-45 to -25); focus ring Ø76 x 25 (Y-25 to 0) "
               "with 24 straight axial grip grooves, 3 wide x 1.5 deep, every 15° (first at 7.5° from horizontal), full ring length; body Ø64 x 35 (Y0 to 35); rear mount Ø56 x 10 (Y35 to 45). "
               "Three bayonet lugs on the mount, outside Ø62, 5 thick (Y40 to 45), each 40° wide, one at 12 o'clock, the others at 4 and 8 o'clock. "
               "INSIDE, open right through: filter recess Ø62 x 8 deep from the front (Y-45 to -37); then Ø54 to Y10; then Ø40 to the rear end. "
               "Tripod foot under the body: solid block 24 wide (centred on the barrel axis), 30 long (Y2 to 32), from the barrel down to Z0 (48 below the axis). "
               "Blind hole Ø8 x 12 deep, flat bottom, up from the foot bottom at the block centre (Y17); no thread. "
               "Lock boss Ø14 on the right side (+X), axis horizontal at Y18 Z48, end face 44 from the barrel axis; Ø5 hole through it into the bore (that side only). No fillets."),

    dict(id="b09", title="Bayonet cap", level="medium", family="cap", style="persp", build=b09,
         dims=[((-B9[0], -B9[1], 0), (B9[0], B9[1], 0), 330, "Ø64"), ((B9[0], B9[1], 0), (B9[0], B9[1], 42), 110, "42")],
         leaders=[((24.5, -20.6, 14), (560, 90), "L slot, 3 round"), ((0, -18, 30), (-560, -160), "vent hole 4")],
         notes=["hollow underneath, closed top", "slots go right through the skirt"],
         brief="Round bayonet cap, vertical, centred on X0 Y0. Outside Ø64, body 30 high, plus a grip bar on top making 42 overall. Hollow from below: Ø56 cavity, 25 deep, flat ceiling, "
               "so the skirt wall is 4 and the top is 5 thick. 2 mm x 45° chamfer round the top outer edge. Grip bar on top: 50 long (X) x 10 wide (Y) x 12 high, Z30 to 42, centred, "
               "ends rounded with R4.5 vertical corners, 1 mm x 45° chamfer on its top edge, solid. Vent hole Ø4 through the top at X0 Y-18. "
               "Three L-shaped bayonet slots cut right through the skirt wall, 120° apart: entry 8 wide, open at the bottom edge, 16 high, centred at -70°, 50° and 170° (from +X, anticlockwise seen from above); "
               "at its top each turns into a horizontal leg 8 high (Z8 to 16) running anticlockwise seen from above to 30° from the entry centre line. No detent bumps."),

    dict(id="b10", title="Eccentric drive", level="complex", family="eccentric", style="persp", build=b10,
         dims=[((-45, -3, 45), (45, -3, 45), 500, "Ø90")],
         leaders=[((15, -25, 65), (-460, -160), "hub 40, 50 long"), ((12, -15, 82), (560, -260), "drive pin")],
         notes=["hub is off centre on the disc, shaft bore with keyway at the top", "3 lightening holes on the wide side, lower one is hidden behind the hub"],
         brief="Solid turned eccentric, axis along Y (front is -Y). Disc: Ø90 x 20 thick, Y-3 to 17, centre X0 Z45. Strap groove round the rim, 10 wide x 4 deep (to Ø82), centred in the disc thickness, "
               "Y2 to 12. Hub Ø40, off-centre by 15 to the right: axis X15 Z45, 50 long overall, Y-25 to 25, so it sticks out 22 at the front and 8 at the back; 1.5 x 45° chamfer on both outer ends. "
               "Bore Ø22 through on the hub axis. Keyway 6 wide at 12 o'clock, full length, roof 13.8 above the hub axis (2.8 deep). Set-screw hole Ø6 from the top of the hub down into the keyway at Y-15 (10 from the front end). "
               "Three lightening holes right through the disc: Ø20 at X-22 Z45, Ø14 at X-12 Z69, Ø14 at X-12 Z21. Drive pin Ø10, solid, on the front face of the disc at X12 Z77, sticking out 12 (to Y-15). "
               "Blind timing hole Ø5 x 6 deep in the front face of the disc at X30 Z23. No other fillets."),
]
