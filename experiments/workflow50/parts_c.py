"""Group c: hollow housings and enclosures. Format: README.md. All positions are from the body centre, underside Z=0."""
import cadquery as cq


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(d, x, y, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def cyl_x(d, x0, x1, y, z):
    return cq.Workplane("YZ").circle(d / 2).extrude(x1 - x0).translate((x0, y, z))


def cyl_y(d, x, y0, y1, z):
    return cq.Workplane("XZ").circle(d / 2).extrude(-(y1 - y0)).translate((x, y0, z))


def rbox(x, y, z0, z1, r):
    return cq.Workplane("XY").box(x, y, z1 - z0, centered=(True, True, False)).edges("|Z").fillet(r).translate((0, 0, z0))


# ---------------------------------------------------------------- c01 drawer organiser
def organiser():
    b = rbox(240, 160, 0, 50, 8).cut(rbox(234, 154, 3, 50, 5))
    b = b.union(box(-118, 118, 20, 23, 2, 40))
    b = b.union(box(-30, -27, -78, 21, 2, 40)).union(box(40, 43, 21, 78, 2, 40))
    return b.cut(box(0, 60, -81, -76.5, 35, 51))


C01 = dict(
    id="c01", title="Drawer organiser tray", level="simple", family="enclosure", style="clean", build=organiser,
    views=["front", "side", "top", "section"], section_y=-40, hidden=False,
    dims=[("front", (-120, 0), (120, 0), 60, "240"), ("front", (-120, 50), (-120, 0), -60, "50"),
          ("front", (0, 50), (60, 50), -45, "60"), ("front", (60, 50), (60, 35), 40, "15"),
          ("front", (-120, 50), (0, 50), -45, "120"),
          ("side", (-80, 0), (80, 0), 60, "160"),
          ("top", (-120, -80), (-30, -80), 50, "90"), ("top", (-120, 80), (40, 80), -50, "160"),
          ("top", (120, -80), (120, 20), 55, "100"),
          ("section", (120, 40), (120, 0), 55, "40"), ("section", (-120, 3), (-120, 0), -40, "3")],
    leaders=[("section", (-118.5, 45), (-50, -50), "WALL 3"), ("section", (-28.5, 28), (70, 25), "DIVIDER 3 THICK")],
    notes=["SECTION A-A IS 40 IN FRONT OF THE CENTRE LINE. OPEN TOP. ALL OUTER WALLS 3, FLOOR 3.",
           "3 DIVIDERS, EACH 3 THICK, TOPS 40 ABOVE THE UNDERSIDE. POSITIONS ARE TO THE LEFT / FRONT FACE OF THE DIVIDER.",
           "VERTICAL CORNERS R8 OUTSIDE, R5 INSIDE. NOTCH 60 x 15 IN THE FRONT WALL ONLY."],
    brief="Open-top drawer organiser tray, 240 (X) x 160 (Y) x 50 (Z). Hollow from above, outer walls 3 thick, floor 3 thick. "
          "Vertical outer corners R8, inner corners R5. Three dividers, all 3 thick, standing on the floor with tops at Z=40 (10 below the rim): "
          "one long divider along X from left wall to right wall, occupying Y=+20 to +23; one cross divider in the front compartment occupying "
          "X=-30 to -27, from the front wall to the long divider; one cross divider in the rear compartment occupying X=+40 to +43, from the long "
          "divider to the rear wall. So four compartments. A rectangular finger notch in the front wall only, X=0 to 60 (60 wide), 15 deep from the "
          "rim (down to Z=35), through the wall. No lid, no holes in the floor, sharp edges elsewhere.")


# ---------------------------------------------------------------- c02 battery cover
def battery_cover():
    b = rbox(90, 50, 0, 8, 6).cut(rbox(86, 46, -1, 6, 4))
    for x in (-20, 20):
        b = b.union(box(x - 1, x + 1, -24, 24, 2, 7))
    for y in (-13, 13):
        b = b.union(box(-49, -44, y - 5, y + 5, 0, 2))
    b = b.union(box(44, 47, -7, 7, 0, 3))
    for x in (24, 29, 34):
        b = b.cut(box(x - 1, x + 1, -15, 15, 7, 9))
    return b.translate((1, 0, 0))


C02 = dict(
    id="c02", title="Battery cover", level="simple", family="enclosure", style="hand", build=battery_cover,
    views=["front", "side", "top"],
    dims=[("top", (-44, -25), (46, -25), 80, "90"), ("top", (-48, 25), (-48, -25), -80, "50"),
          ("front", (-44, 8), (-44, 0), -120, "8")],
    leaders=[("top", (30, 10), (180, -230), "3 finger grooves"), ("top", (47, 0), (150, 60), "snap latch"),
             ("top", (-47, 13), (-60, -190), "2 tabs")],
    notes=["snaps into the back of a remote control"],
    brief="Thin battery compartment cover, a shallow tray turned upside down: hollow and OPEN UNDERNEATH. Cover body 90 (X) x 50 (Y) x 8 (Z), "
          "vertical corners R6 outside, R4 inside. Side walls 2 thick, top skin 2 thick, so the cavity is 86 x 46 x 6 deep from below. "
          "Two internal stiffening ribs across the full inside width (along Y), 2 thick, centred at X=-20 and X=+20 from the body centre, "
          "hanging from the top skin down to Z=2. On the left (-X) end two locating tabs, each 10 wide (Y), 2 thick (Z=0 to 2), sticking out 4 "
          "beyond the end, centred at Y=-13 and +13. On the right (+X) end one snap latch, 14 wide, centred in Y, 3 high (Z=0 to 3), sticking out 2. "
          "Overall length with tabs and latch 96. On top three finger grooves, each 2 wide (X), 30 long (Y), 1 deep, blind, centred in Y, "
          "at X=+24, +29 and +34 from the body centre. No through holes.")


# ---------------------------------------------------------------- c03 DIN-rail case
def din_case():
    b = box(-45, 45, -18, 18, 0, 45).union(box(-23, 23, -18, 18, 45, 58))
    b = b.cut(box(-43, 43, -19, 16, 10, 43)).cut(box(-21, 21, -19, 16, 42, 56))
    b = b.cut(box(-18, 18, -19, 19, -1, 7)).cut(box(-20, -17, -19, 19, 3, 7))
    for x in (-37, 37):
        b = b.union(cyl_y(6, x, -18, 17, 16)).cut(cyl_y(2.5, x, -19, -8, 16))
        for y in (-8, 8):
            b = b.cut(cyl(5, x * 30 / 37, y, 42, 46))
    return b.cut(box(-10, 10, -5, 5, 55, 59))


C03 = dict(
    id="c03", title="DIN-rail module case", level="medium", family="housing", style="clean", build=din_case,
    views=["front", "side", "top", "section"], section_y=8,
    dims=[("front", (-45, 0), (45, 0), 85, "90"), ("front", (-45, 45), (-45, 0), -60, "45"),
          ("front", (-23, 58), (23, 58), -50, "46"), ("front", (45, 10), (45, 0), 45, "10"), ("front", (45, 16), (45, 0), 95, "16"),
          ("front", (-37, 16), (37, 16), -60, "74"),
          ("front", (-18, 0), (18, 0), 40, "36"), ("section", (-20, 3), (-18, 3), 62, "2"),
          ("side", (-18, 0), (18, 0), 60, "36"), ("side", (18, 58), (18, 0), 70, "58"), ("side", (16, 58), (18, 58), -40, "2"),
          ("top", (-30, -8), (30, -8), 150, "60"), ("top", (45, 8), (45, -8), 60, "16"),
          ("top", (-10, 5), (10, 5), -130, "20"), ("top", (-45, 5), (-45, -5), -50, "10"),
          ("section", (45, 7), (45, 0), 50, "7"), ("section", (-45, 7), (-45, 3), -50, "4"),
          ("section", (-45, 3), (-45, 0), -100, "3"), ("section", (45, 45), (45, 43), 50, "2"), ("section", (23, 58), (23, 56), 50, "2")],
    leaders=[("top", (30, 8), (190, -110), "4x Ø5 THRU SHOULDER"),
             ("front", (-37, 16), (60, -170), "2x BOSS Ø6, HOLE Ø2.5 x 10 DEEP")],
    notes=["OPEN AT THE FRONT FACE. ALL WALLS 2, SOLID BASE 10 HIGH WITH RAIL SLOT 36 x 7 THROUGH THE FULL DEPTH.",
           "SLOT UNDERCUT ON THE LEFT ONLY: 2 x 4 HIGH, STARTS 3 UP. BOSSES RUN FROM THE REAR WALL TO THE FRONT FACE.",
           "TOP WINDOW 20 x 10 THRU, CENTRED. PART IS SYMMETRICAL LEFT-RIGHT EXCEPT THE UNDERCUT. SECTION IS 8 BEHIND CENTRE."],
    brief="DIN-rail electronics module case. Outside: lower block 90 (X) x 36 (Y) x 45 high, with a centred upper step 46 (X) x 36 (Y) from Z=45 to "
          "Z=58. Hollow and OPEN AT THE FRONT face (-Y). All walls 2: rear wall 2 (cavity runs from the front face to 2 short of the rear, 34 deep), "
          "side walls 2, shoulder walls 2, top wall 2. Cavity lower part X=-43..43, Z=10..43; upper part X=-21..21 up to Z=56. The base below Z=10 is "
          "solid except the rail slot: 36 wide, centred, 7 high from the underside, running through the full 36 depth in Y, with an undercut on the left "
          "side only, 2 further in X (to X=-20), from Z=3 to Z=7. Two screw bosses Ø6 along Y at X=-37 and +37, Z=16, from the rear wall to flush with the "
          "front face, each with a Ø2.5 blind hole 10 deep from the front. Four Ø5 terminal holes through the shoulder walls (into the cavity) at X=-30 and "
          "+30, Y=-8 and +8. One window 20 (X) x 10 (Y) through the top wall, centred. Sharp edges.")


# ---------------------------------------------------------------- c04 wedge sensor housing
def sensor_housing():
    def wedge(pts, x):
        return cq.Workplane("YZ").polyline(pts).close().extrude(x / 2, both=True)
    b = wedge([(-30, 0), (30, 0), (30, 60), (0, 60), (-30, 20)], 80).union(box(-62, 62, -30, 30, 0, 5))
    b = b.union(cyl_x(20, 38, 50, 8, 32))
    b = b.cut(wedge([(-27, -1), (27, -1), (27, 57), (1.5, 57), (-27, 19)], 74))
    for x in (-20, 20):
        b = b.union(box(x - 1.5, x + 1.5, 23, 28, 0, 58))
    b = b.cut(cyl_x(12, 30, 51, 8, 32))
    slope = cq.Plane(origin=(0, -15, 40), xDir=(1, 0, 0), normal=(0, -0.8, 0.6))
    b = b.cut(cq.Workplane(slope).rect(44, 24).extrude(5, both=True))
    b = b.cut(cyl(6, -25, 15, 50, 61))
    for x in (-53, 53):
        for y in (-18, 18):
            b = b.cut(cyl(6, x, y, -1, 6))
    return b


C04 = dict(
    id="c04", title="Distance sensor housing", level="medium", family="housing", style="persp", build=sensor_housing,
    dims=[((-62, -30, 0), (62, -30, 0), 90, "124"), ((62, -30, 0), (62, 30, 0), 90, "60"), ((-40, 30, 60), (40, 30, 60), -90, "80")],
    leaders=[((-15, -21, 32), (-420, -80), "window 44 x 24"), ((50, 8, 38), (230, -190), "cable entry"),
             ((-53, -18, 5), (-130, -150), "4 screw holes")],
    notes=["sensor sits inside behind the window"],
    brief="Wedge-shaped sensor housing, hollow and OPEN UNDERNEATH (it screws onto a flat plate). Body 80 (X) x 60 (Y) x 60 high. Side profile (Y,Z): "
          "vertical front from Z=0 to 20 at Y=-30, then a sloping front face from (Y=-30, Z=20) to (Y=0, Z=60), flat top from Y=0 to Y=+30, vertical "
          "back at Y=+30. All body walls 3 thick (front, slope, top, back and sides). A base flange 5 thick sticks out 22 on the left and right only: "
          "overall 124 (X) x 60 (Y) x 5; the opening under the body goes through it. Four Ø6 through holes in the flange at X=-53 and +53, Y=-18 and +18. "
          "Rectangular window 44 (X) x 24 (along the slope), centred on the sloping face, through the 3 wall, square to the slope. "
          "On the right side (+X) a round cable collar Ø20 sticking out 10 with a Ø12 hole through into the cavity, axis at Y=+8, Z=32. "
          "One Ø6 LED hole through the top at X=-25, Y=+15. Inside two vertical board rails on the back wall, 3 wide (X), 4 deep (Y), at X=-20 and +20, "
          "full height from Z=0 to the top wall. Sharp edges.")


# ---------------------------------------------------------------- c05 motor end bell
def end_bell():
    b = cyl(110, 0, 0, 0, 36)
    for a in (45, 135, 225, 315):
        ear = box(48, 62, -7, 7, 0, 8).union(cyl(14, 62, 0, 0, 8)).cut(cyl(5.5, 62, 0, -1, 9))
        b = b.union(ear.rotate((0, 0, 0), (0, 0, 1), a))
    b = b.cut(cyl(102, 0, 0, -1, 31)).union(cyl(36, 0, 0, 19, 45))
    b = b.cut(cyl(26, 0, 0, 18, 31)).cut(cyl(10, 0, 0, 18, 46))
    for a in range(0, 360, 60):
        slot = box(29, 41, -4, 4, 28, 38).union(cyl(8, 29, 0, 28, 38)).union(cyl(8, 41, 0, 28, 38))
        b = b.cut(slot.rotate((0, 0, 0), (0, 0, 1), a))
    return b.cut(box(-7, 7, -60, -45, -1, 10))


C05 = dict(
    id="c05", title="Motor end bell", level="medium", family="housing", style="clean", build=end_bell,
    views=["front", "side", "top"], hidden=False,
    dims=[("front", (-55, 0), (55, 0), 80, "Ø110"), ("front", (-55, 36), (-55, 0), -60, "36"),
          ("front", (-18, 45), (18, 45), -50, "Ø36"), ("front", (55, 8), (55, 0), 50, "8"), ("front", (-7, 0), (7, 0), 35, "14"), ("front", (7, 10), (7, 0), 40, "10"),
          ("side", (55, 45), (55, 0), 70, "45")],
    leaders=[("top", (3.5, 3.5), (430, -190), "Ø10 SHAFT HOLE"), ("top", (43.84, 43.84), (150, -70), "4x Ø5.5 ON PCD 124"),
             ("top", (41, -4), (240, 40), "6x VENT SLOT 8 x 20 OVERALL, CENTRES ON PCD 70"),
             ("top", (48.79, -38.89), (150, 40), "EARS 14 WIDE, END R7")],
    notes=["BALL BEARING 26 x 12 FITS IN THE CENTRE. MATERIAL: CAST ALUMINIUM."],
    brief="Motor end bell: a round cup, hollow and OPEN UNDERNEATH (towards the motor, Z=0), closed end on top. Outside Ø110, cup height 36. Side wall 4 "
          "thick (inside Ø102), end wall 5 thick (Z=31 to 36). Central hub Ø36 through the end wall, rising 9 above it to Z=45 and reaching down inside "
          "to Z=19. Bearing seat Ø26 x 12 deep in the hub, opened from INSIDE (Z=19 up to Z=31), then a Ø10 shaft hole through the rest to the top. "
          "Six radial vent slots through the end wall, 8 wide with round ends, 20 overall length (slot end centres at radius 29 and 41), at 0, 60, 120, "
          "180, 240, 300 degrees from +X. Four mounting ears at the open rim at 45, 135, 225, 315 degrees: 14 wide with R7 round ends, 8 thick (Z=0 to 8), "
          "hole centres on a Ø124 circle, Ø5.5 through holes. The ears do not enter the cavity. One rectangular wire notch in the rim at the front (-Y), "
          "14 wide, 10 high from Z=0, through the wall. Sharp edges.")


# ---------------------------------------------------------------- c06 junction box
def junction_box():
    b = rbox(120, 90, 0, 50, 6)
    b = b.union(box(-50, -30, -59, -40, 0, 5)).union(box(30, 50, 40, 59, 0, 5))
    for y in (-20, 20):
        b = b.union(cyl_x(22, -68, -58, y, 28))
    b = b.union(cyl_x(30, 58, 68, 10, 28))
    b = b.cut(rbox(114, 84, 4, 51, 3))
    for x in (-52, 52):
        for y in (-37, 37):
            b = b.union(cyl(10, x, y, 3, 50).intersect(rbox(118, 88, 0, 50, 5))).cut(cyl(3, x, y, 35, 51))
    for x in (-25, 5):
        b = b.union(cyl(8, x, -10, 3, 16)).cut(cyl(3, x, -10, 8, 17))
    b = b.union(box(24, 27, -43, 43, 3, 24)).cut(box(20, 30, -30, -15, 14, 25))
    for y in (-20, 20):
        b = b.cut(cyl_x(14, -69, -50, y, 28))
    b = b.cut(cyl_x(20, 50, 69, 10, 28))
    for x, y in ((-40, -52), (40, 52)):
        b = b.cut(cyl(6, x, y, -1, 6))
    return b


C06 = dict(
    id="c06", title="Cable junction box", level="complex", family="enclosure", style="hand", build=junction_box,
    views=["front", "side", "top"],
    dims=[("front", (-60, 0), (60, 0), 60, "120"), ("front", (-68, 50), (-68, 0), -80, "50"), ("top", (-60, 45), (-60, -45), -130, "90")],
    leaders=[("side", (17, 28), (240, -210), "Ø30 gland, hole 20"), ("top", (-64, -22), (10, 340), "2 glands Ø22, hole 14"),
             ("top", (40, 52), (240, -70), "2 fixing ears, hole 6"), ("top", (52, -37), (200, 130), "lid screws"),
             ("top", (25.5, 0), (430, 150), "divider with a gap")],
    notes=[],
    brief="Cable junction box, hollow and OPEN AT THE TOP (a separate flat lid screws on). Box body 120 (X) x 90 (Y) x 50 (Z), outer vertical corners R6, "
          "inner corners R3. Side walls 3, floor 4 thick. Cable glands: two on the left (-X) wall, collar Ø22 sticking out 8, Ø14 hole through into the box, at "
          "Y=-20 and Y=+20, axis Z=28; one on the right (+X) wall, collar Ø30 sticking out 8, Ø20 hole through, at Y=+10, axis Z=28. Overall X 136. Two flat "
          "fixing ears at the underside, 20 wide (X), 14 sticking out, 5 thick, with Ø6 through holes 7 from the box face: one on the front (-Y) at X=-40, "
          "one on the back (+Y) at X=+40. Overall Y 118. Inside: four lid screw posts Ø10 at X=+-52, Y=+-37 from the floor to the rim (Z=50), merging with the "
          "walls where they touch, each with a Ø3 blind hole 15 deep from the top. Two terminal-block standoffs Ø8, 12 high above the floor (top at Z=16), at "
          "X=-25 and X=+5, both Y=-10, with Ø3 blind holes 8 deep. One divider wall 3 thick across the full inside width in Y, X=24 to 27, 20 high above "
          "the floor (top at Z=24), with a wire gap Y=-30 to -15, 10 deep from its top. No holes in the floor.")


# ---------------------------------------------------------------- c07 two-chamber fluid box
def fluid_box():
    b = rbox(160, 100, 0, 70, 6).union(rbox(180, 120, 64, 70, 16))
    b = b.union(cyl_x(20, -100, -78, 20, 50)).union(cyl_x(20, 78, 100, -20, 20))
    b = b.cut(box(-75, 75, -45, 45, 6, 71))
    b = b.union(box(20, 25, -46, 46, 5, 60)).cut(box(18, 27, 5, 25, 45, 61)).cut(cyl_x(12, 18, 27, -20, 16))
    b = b.union(box(-35, -31, -10, 46, 5, 46))
    for y in (10, 30):
        b = b.union(cyl(10, 50, y, 5, 26)).cut(cyl(4, 50, y, 14, 27))
    b = b.cut(cyl_x(12, -101, -70, 20, 50)).cut(cyl_x(12, 70, 101, -20, 20)).cut(cyl(10, -55, -25, -1, 7))
    for x, y in [(x, y) for x in (-60, 0, 60) for y in (-55, 55)] + [(-85, -20), (85, 20)]:
        b = b.cut(cyl(5, x, y, 60, 71))
    return b


C07 = dict(
    id="c07", title="Two-chamber fluid box", level="complex", family="housing", style="clean", build=fluid_box,
    views=["front", "side", "top", "section"], section_y=-20, hidden=False,
    dims=[("front", (-100, 0), (100, 0), 85, "200"), ("front", (-80, 0), (80, 0), 42, "160"), ("front", (-100, 50), (-100, 0), -45, "50"),
          ("front", (-90, 70), (90, 70), -45, "180"), ("front", (90, 70), (90, 0), 110, "70"),
          ("side", (-50, 0), (50, 0), 85, "100"), ("side", (-60, 70), (60, 70), -45, "120"), ("side", (-50, 20), (-50, 0), -60, "20"),
          ("side", (60, 70), (60, 64), 45, "6"), ("side", (-20, 0), (0, 0), 42, "20"),
          ("top", (-60, 60), (0, 60), -45, "60"), ("top", (0, 60), (60, 60), -45, "60"),
          ("top", (-100, 20), (-100, 0), -45, "20"), ("top", (-100, 0), (-100, -20), -45, "20"),
          ("top", (100, 55), (100, 0), 100, "55"), ("top", (100, 20), (100, 0), 45, "20"),
          ("top", (-85, -60), (0, -60), 170, "85"), ("top", (-55, -60), (0, -60), 125, "55"),
          ("top", (0, -60), (20, -60), 50, "20"), ("top", (0, -60), (50, -60), 125, "50"), ("top", (-35, -60), (0, -60), 80, "35"),
          ("section", (25, 60), (25, 0), 25, "60"), ("section", (-75, 46), (-75, 0), 90, "46"),
          ("section", (20, 0), (25, 0), 50, "5"), ("section", (55, 26), (55, 0), 25, "26")],
    leaders=[("top", (60, 57.5), (130, -60), "8x Ø5 THRU FLANGE"), ("section", (90, 14), (60, 90), "Ø20 / Ø12 BORE")],
    notes=["OPEN TOP. OUTER WALLS 5, FLOOR 6, INSIDE CORNERS SQUARE. BODY CORNERS R6, FLANGE CORNERS R16.",
           "SECTION A-A IS 20 IN FRONT OF CENTRE. TOP VIEW POSITIONS ARE FROM THE BODY CENTRE LINES. PIPE STUBS Ø20 / Ø12. SIDE FLANGE HOLES AT 85 EACH SIDE.",
           "PARTITION 5 THICK, FULL WIDTH. WEIR SLOT IN ITS TOP EDGE: 20 WIDE x 15 DEEP, FROM 5 TO 25 BEHIND CENTRE. HOLE Ø12 THRU, AXIS 16 UP, 20 IN FRONT OF CENTRE.",
           "BAFFLE 4 THICK, FROM THE REAR WALL TO 10 IN FRONT OF CENTRE. FLOOR DRAIN Ø10 THRU, 25 IN FRONT OF CENTRE.",
           "2 POSTS Ø10, 10 AND 30 BEHIND CENTRE, EACH WITH A Ø4 HOLE 12 DEEP FROM ITS TOP."],
    brief="Two-chamber fluid box, hollow and OPEN AT THE TOP (a separate lid bolts to the flange). Body 160 (X) x 100 (Y) x 70 (Z), vertical outer corners R6, "
          "inner corners square, outer walls 5, floor 6. Flange around the rim 180 x 120 x 6 thick (Z=64 to 70, 10 outside the body), corners R16, the opening stays "
          "150 x 90. Eight Ø5 through holes in the flange at Y=+-55 with X=-60, 0, +60, plus one at (X=-85, Y=-20) and one at (X=+85, Y=+20). One full-width partition "
          "5 thick, X=20 to 25, from the floor to Z=60 (10 below the rim). In its top edge a weir slot 20 wide (Y=5 to 25), 15 deep (down to Z=45). Low in it a Ø12 "
          "transfer hole at Y=-20, Z=16. In the left chamber a baffle wall 4 thick, X=-35 to -31, joined to the rear wall and floor, from Y=+45 to its free end at Y=-10, "
          "top at Z=46. In the right chamber two posts Ø10 on the floor at X=50, Y=+10 and +30, tops at Z=26, each with a Ø4 blind hole 12 deep. "
          "Inlet pipe stub on the left wall: Ø20 outside, Ø12 bore through into the chamber, 20 sticking out from the body, at Y=+20, Z=50. Outlet stub on the right "
          "wall: same sizes, at Y=-20, Z=20. Overall X 200. Drain hole Ø10 through the floor at X=-55, Y=-25.")


# ---------------------------------------------------------------- c08 instrument case, open at the rear
def instrument_case():
    b = box(-70, 70, -50, 50, 3, 63).edges("|Y").fillet(5)
    b = b.cut(box(-67, 67, -47, 51, 6, 60).edges("|Y").fillet(2))
    for x in (-1, 1):
        for z0, z1 in ((5, 14), (52, 61)):
            b = b.union(box(min(x * 68, x * 59), max(x * 68, x * 59), 26, 46, z0, z1))
            b = b.cut(cyl_y(3, x * 63, 31, 51, (z0 + z1) / 2 + (0.5 if z0 < 30 else -0.5)))
        for y in (-35, 35):
            b = b.union(cyl(14, x * 55, y, 0, 4))
    for x in (-45, 15):
        for y in (-30, 15):
            b = b.union(cyl(7, x, y, 5, 12)).cut(cyl(2.5, x, y, 7, 13))
    b = b.union(box(32, 34, -48, 20, 5, 40))
    b = b.cut(box(-55, 5, -51, -46, 28, 53)).cut(cyl_y(10, 45, -51, -46, 42))
    for x in (-45, -25, -5):
        b = b.cut(cyl_y(7, x, -51, -46, 17))
    for i in range(7):
        b = b.cut(box(-48 + 9 * i, -45 + 9 * i, -25, 15, 59, 64))
    return b.cut(cyl_x(12, 66, 71, -15, 25)).cut(box(66, 71, 5, 20, 20, 30))


C08 = dict(
    id="c08", title="Bench instrument case", level="complex", family="enclosure", style="hand", build=instrument_case,
    views=["front", "side", "top"],
    dims=[("front", (-70, 0), (70, 0), 90, "140"), ("front", (-70, 63), (-70, 0), -90, "63"), ("side", (-50, 0), (50, 0), 90, "100"),
          ("front", (-55, 53), (5, 53), -95, "60")],
    leaders=[("front", (49, 45), (90, -150), "knob hole 10"), ("side", (-15, 31), (-60, -230), "jack hole 12"),
             ("side", (20, 27), (190, -150), "socket"), ("top", (7.5, 0), (420, -60), "7 vent slots 3 wide")],
    notes=["circuit board and screw posts inside"],
    brief="Bench instrument case, a hollow box OPEN AT THE REAR (+Y side); a separate flat rear panel screws on. Box 140 (X) x 100 (Y) x 60 high, standing on "
          "four round feet Ø14 x 3 high at X=+-55, Y=+-35, so overall height 63 (box from Z=3 to Z=63). Edges running front to back rounded R5 outside, R2 inside. "
          "All walls 3 thick: front panel, left, right, top and floor; rear fully open. Front panel openings, all through: display window 60 x 25, X=-55 to +5, "
          "Z=28 to 53; knob hole Ø10 at X=+45, Z=42; three button holes Ø7 at X=-45, -25, -5, Z=17. Top: seven vent slots through, each 3 wide (X) x 40 long "
          "(Y=-25 to +15), pitch 9, first slot X=-48 to -45, last X=+6 to +9. Right side (+X): Ø12 jack hole at Y=-15, Z=25 and rectangular socket opening "
          "15 (Y=5 to 20) x 10 (Z=20 to 30), both through. Left side plain. Inside: four rear-panel screw blocks in the corners, sticking 8 in from the side "
          "walls (to X=+-59) and 8 from the floor / top wall (to Z=14 and down to Z=52), 20 long from Y=26 to Y=46 (4 short of the rear edge), each with a Ø3 blind hole "
          "15 deep from its rear face at X=+-63, Z=10 and Z=56. Four circuit-board standoffs on the floor Ø7 x 6 high (Z=6 to 12) at X=-45 and +15, Y=-30 and +15, "
          "each with a Ø2.5 blind hole 5 deep. One inner partition 2 thick, X=32 to 34, from the front panel to Y=+20, from the floor to Z=40.")


# ---------------------------------------------------------------- c09 lantern body
def lantern():
    b = box(-60, 60, -60, 60, 0, 12).union(box(-50, 50, -50, 50, 12, 122)).union(box(-60, 60, -60, 60, 122, 130))
    b = b.union(cq.Workplane("XY", origin=(0, 0, 130)).rect(110, 110).workplane(offset=30).rect(60, 60).loft(combine=True))
    b = b.union(cyl(48, 0, 0, 160, 176))
    for s in (-1, 1):
        b = b.union(box(min(s * 49, s * 60), max(s * 49, s * 60), -8, 8, 100, 116)).cut(cyl_y(5, s * 55, -10, 10, 108))
    b = b.cut(box(-44, 44, -44, 44, 12, 122)).cut(cyl(36, 0, 0, 120, 177))
    b = b.cut(box(-28, 28, -51, -43, 24, 76)).cut(cyl_y(56, 0, -51, -43, 76))
    for s in (-1, 1):
        b = b.cut(box(min(s * 43, s * 51), max(s * 43, s * 51), -25, 25, 30, 90))
    b = b.union(cyl(50, 0, 0, 11, 24).cut(cyl(42, 0, 0, 12, 25)))
    for x in (-32, 32):
        for y in (-32, 32):
            b = b.cut(cyl(8, x, y, -1, 13))
    for a in range(4):
        b = b.cut(cyl_x(8, 15, 26, 0, 168).rotate((0, 0, 0), (0, 0, 1), 90 * a))
    return b


C09 = dict(
    id="c09", title="Garden lantern body", level="complex", family="enclosure", style="persp", build=lantern,
    dims=[((-60, -60, 0), (60, -60, 0), 90, "120"), ((60, 60, 130), (60, 60, 0), 270, "130")],
    leaders=[((0, -50, 104), (-520, -60), "arched opening"), ((60, 0, 108), (250, 60), "handle lugs"), ((0, -24, 170), (-330, -20), "chimney Ø48"),
             ((-20, -15, 18), (-520, 130), "candle ring")],
    notes=["one piece, cast"],
    brief="One-piece garden lantern body, 120 x 120 x 176 overall. Square base plate 120 x 120 x 12 (Z=0 to 12), which is also the solid floor. Square hollow "
          "tower 100 x 100 outside from Z=12 to 122, walls 6 thick (inside 88 x 88). Roof plate 120 x 120 x 8 (Z=122 to 130). On it a solid roof tapering "
          "from 110 x 110 at Z=130 to 60 x 60 at Z=160. Round chimney Ø48 from Z=160 to 176. A Ø36 vertical hole runs from the chimney top through the roof and roof "
          "plate into the tower, open at the top. Openings through the tower walls: FRONT (-Y) an arched opening 56 wide, bottom Z=24, straight sides to Z=76, "
          "then a half circle R28 up to Z=104; LEFT and RIGHT each a plain rectangular opening 50 wide (Y=-25 to 25), Z=30 to 90; the BACK (+Y) wall is CLOSED. "
          "Candle ring on the floor, centred, outside Ø50, inside Ø42, 12 high (Z=12 to 24). Four Ø8 air holes through the base plate at X=+-32, Y=+-32. "
          "Four Ø8 vent holes through the chimney wall at Z=168, facing +X, -X, +Y, -Y. Two handle lugs, one on the left and one on the right wall, 10 sticking "
          "out (to X=+-60), 16 wide (Y=-8 to 8), Z=100 to 116, each with a Ø5 hole along Y at X=+-55, Z=108.")


# ---------------------------------------------------------------- c10 router top shell
def router_shell():
    b = rbox(180, 120, 0, 34, 15).faces(">Z").edges().fillet(3)
    b = b.cut(rbox(175, 115, -1, 31.5, 12.5)).cut(rbox(177.5, 117.5, -1, 3, 13.75))
    for s in (-1, 1):
        b = b.union(cyl(18, s * 70, 40, 33, 44)).cut(cyl(10, s * 70, 40, 30, 45))
        for x, y in ((s * 50, -25), (s * 48, 40)):
            b = b.union(cyl(8, x, y, 3, 32)).cut(cyl(3, x, y, 2, 15))
    b = b.union(box(-88, 88, 31, 33, 25, 32))
    b = b.cut(cyl_y(7, -68, -61, -55, 13))
    for x in (-45, -15, 5, 25, 45):
        b = b.cut(box(x - 8, x + 8, -61, -55, 7, 20))
    b = b.cut(cyl_y(3, 66, -61, -55, 13))
    for i in range(9):
        b = b.cut(box(-23.5 + 8 * i, -20.5 + 8 * i, -25, 25, 30, 35))
    for i in range(5):
        b = b.cut(cyl(3, -40 + 10 * i, 45, 30, 35))
    for i in range(6):
        b = b.cut(box(86, 91, -21 + 8 * i, -18 + 8 * i, 10, 24))
    return b


C10 = dict(
    id="c10", title="Router shell", level="complex", family="enclosure", style="hand", build=router_shell,
    views=["front", "side", "top"],
    dims=[("top", (-90, -60), (90, -60), 90, "180"), ("top", (-90, 60), (-90, -60), -90, "120"), ("front", (-90, 34), (-90, 0), -90, "34")],
    leaders=[("front", (45, 9), (90, 150), "5 sockets 16 x 13"), ("side", (0, 12), (100, 190), "6 side vents"),
             ("top", (76, 44), (180, -30), "antenna boss Ø18, hole 10"), ("top", (43, -10), (420, 60), "9 vent slots"),
             ("top", (-20, 45), (60, -150), "5 LEDs Ø3")],
    notes=[],
    brief="Upper shell of a router, hollow and OPEN UNDERNEATH (a separate flat base closes it). Body 180 (X) x 120 (Y) x 34 (Z), vertical corners R15 outside, "
          "R12.5 inside, top outer edge rounded R3. Side walls 2.5 thick, top 2.5 thick. A step for the base plate runs round the inside of the bottom rim: 1.25 "
          "into the wall, 3 high (Z=0 to 3). Two antenna bosses on top at the rear, Ø18, rising 10 above the top (to Z=44), at X=-70 and +70, Y=+40, each with a Ø10 hole "
          "through into the shell. Front wall (-Y) openings, all through the wall: Ø7 power hole at X=-68, Z=13; five sockets each 16 wide x 13 high, Z=7 to 20, "
          "centred at X=-45, -15, 5, 25, 45; Ø3 reset hole at X=+66, Z=13. Top: nine vent slots through, 3 wide (X) x 50 long (Y=-25 to 25), pitch 8, centres X=-22 "
          "to +42; five Ø3 LED holes through at Y=+45, X=-40, -30, -20, -10, 0. Right side wall (+X): six vertical slots through, 3 wide (Y) x 14 high (Z=10 to 24), pitch 8, "
          "centres Y=-19.5 to +20.5. Left and rear walls plain. Inside: four screw posts Ø8 hanging from the top down to Z=3, at (X=-50, Y=-25), (50, -25), (-48, 40), (48, 40), "
          "each with a Ø3 blind hole 12 deep from its lower end. One stiffening rib under the top along X, 2 thick (Y=31 to 33), from left wall to right wall, "
          "6.5 high (Z=25 to 31.5).")

PARTS = [C01, C02, C03, C04, C05, C06, C07, C08, C09, C10]
