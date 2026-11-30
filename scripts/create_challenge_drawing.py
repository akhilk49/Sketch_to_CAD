"""Render a dimensioned test drawing from the explicit benchmark specification."""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
spec = json.loads((ROOT / "examples/benchmarks/challenge_02_expected.json").read_text())
im = Image.new("RGB", (2400, 1650), "white")
d = ImageDraw.Draw(im)
INK, GRAY, BLUE = "#172231", "#647184", "#2e5480"
font_path = "C:/Windows/Fonts/arial.ttf"
bold_path = "C:/Windows/Fonts/arialbd.ttf"


def text(x, y, value, size=28, bold=False, color=INK, anchor=None):
    font = ImageFont.truetype(bold_path if bold else font_path, size)
    d.text((x, y), value, font=font, fill=color, anchor=anchor)


def line(points, fill=INK, width=3):
    d.line(points, fill=fill, width=width)


def arrow(a, b):
    line([a, b], width=2)
    angle = math.atan2(b[1]-a[1], b[0]-a[0])
    for tip, direction in ((b, angle), (a, angle+math.pi)):
        d.polygon([tip, (tip[0]-12*math.cos(direction-.32), tip[1]-12*math.sin(direction-.32)),
                   (tip[0]-12*math.cos(direction+.32), tip[1]-12*math.sin(direction+.32))], fill=INK)


text(90, 40, "SKETCH-TO-CAD  /  INTERPRETATION CHALLENGE 02", 40, True)
text(90, 96, "Instrument mounting plate — fully dimensioned synthetic test drawing", 28, color=GRAY)
line([(80, 145), (2320, 145)], width=2)

scale, cx, cy = 7, 640, 600
def xy(x, y):
    return cx + x*scale, cy - y*scale

left, top = xy(-70, 45)
right, bottom = xy(70, -45)
d.rounded_rectangle((left, top, right, bottom), radius=spec["corner_radius_mm"]*scale, outline=INK, width=4)
text(150, 175, "TOP VIEW  (looking down Z)", 26, True)

for f in spec["features"]:
    x, y = xy(f["x_mm"], f["y_mm"])
    if f["operation"] == "rectangular_recess":
        w, h = f["width_mm"]*scale, f["height_mm"]*scale
        d.rectangle((x-w/2, y-h/2, x+w/2, y+h/2), outline=INK, width=3)
        text(x, y, f["feature_id"], 32, True, anchor="mm")
    else:
        r = f["diameter_mm"]*scale/2
        d.ellipse((x-r, y-r, x+r, y+r), outline=INK, width=3)
        line([(x-r-9,y),(x+r+9,y)], BLUE, 1)
        line([(x,y-r-9),(x,y+r+9)], BLUE, 1)
        text(x+30, y+28 if f["y_mm"] < 0 else y-34, f["feature_id"], 25, True)

# Base dimensions, radii and explicit XY datum.
for x in (left, right): line([(x, top-14), (x, 218)], GRAY, 1)
arrow((left, 230), (right, 230)); text(cx, 208, "140", 30, anchor="mb")
for y in (top,bottom): line([(90,y),(left-10,y)], GRAY, 1)
arrow((100,top),(100,bottom)); text(70,cy,"90",30,anchor="rm")
line([(left+16,top+16),(left+55,top-28),(left+160,top-28)],width=2)
text(left+165,top-44,"4X R8",26)
line([(cx-12,cy),(cx+12,cy)],BLUE,2); line([(cx,cy-12),(cx,cy+12)],BLUE,2)
text(cx+18,cy+10,"(0,0)",22,color=BLUE)

# Section line through the center of B1 and the main recess.
section_y = xy(0,14)[1]
for x in range(125,1180,32): line([(x,section_y),(x+18,section_y)],BLUE,2)
text(120,section_y-38,"A",26,True,color=BLUE); text(1170,section_y-38,"A",26,True,color=BLUE)
text(150, 965, "+X right, +Y up. All feature centers are measured from (0,0).", 25, color=BLUE)

# Feature schedule: complete centers, sizes and cut depths (all in mm).
tx, tw = 1280, 1035
text(tx,175,"FEATURE SCHEDULE — ALL DIMENSIONS IN mm",28,True)
text(tx,220,"Base: 140 (X) × 90 (Y) × 30 (Z); outer XY corners R8.",25)
columns=[tx,tx+85,tx+390,tx+550,tx+710,tx+875,tx+tw]
row_top, row_h = 280, 68
headings=["ID","Feature / size","X center","Y center","Depth","End"]
for i, heading in enumerate(headings): text(columns[i]+12,row_top+19,heading,23,True)
rows=[]
for f in spec["features"]:
    typ=f["operation"]
    size=(f"Recess {f['width_mm']} × {f['height_mm']}" if typ=="rectangular_recess" else f"Hole Ø{f['diameter_mm']}")
    rows.append([f["feature_id"],size,f"{f['x_mm']:+g}",f"{f['y_mm']:+g}",
                 "THRU" if typ=="through_hole" else str(f["depth_mm"]),
                 "Open" if typ=="through_hole" else "Flat"])
for index, row in enumerate(rows,1):
    y=row_top+index*row_h
    if index%2: d.rectangle((tx,y,tx+tw,y+row_h),fill="#f2f5f8")
    for col,value in enumerate(row): text(columns[col]+12,y+19,value,24)
for index in range(len(rows)+2): line([(tx,row_top+index*row_h),(tx+tw,row_top+index*row_h)],GRAY,1)
for x in columns: line([(x,row_top),(x,row_top+(len(rows)+1)*row_h)],GRAY,1)

notes=["1. All cuts start on the TOP face at Z = 30.",
       "2. Depths are measured DOWN from the original top face.",
       "3. Recess corners are square; blind-hole bottoms are flat.",
       "4. H1–H4 are Ø5 through the full 30 mm thickness.",
       "5. H1–H4 centers are 14 mm from adjacent outer X/Y edges.",
       "6. Solid plate; no hidden cavities, countersinks or edge fillets.",
       "7. Dimension values and coordinates govern; do not scale image."]
for i,note in enumerate(notes): text(tx,940+i*42,note,25)

# Exact section A-A at Y=+14: P1 and B1 only. Other features
# do not intersect this plane and must not be drawn as additional cuts.
text(150,1065,"SECTION A-A   |   Y = +14 mm",28,True)
z_top=1170
def xz(x,z): return cx+x*scale,z_top+(30-z)*scale
points=[xz(-70,30),xz(-45,30),xz(-45,26),xz(25,26),xz(25,30),xz(41,30),
        xz(41,20),xz(49,20),xz(49,30),xz(70,30),xz(70,0),xz(-70,0)]
mask=Image.new("L",im.size,0); ImageDraw.Draw(mask).polygon(points,fill=255)
hatch=Image.new("RGB",im.size,"white"); hd=ImageDraw.Draw(hatch)
for x in range(-200,1450,24): hd.line((x,z_top+230,x+260,z_top-30),fill="#c7ced7",width=2)
im.paste(hatch,(0,0),mask); d=ImageDraw.Draw(im)
line(points+[points[0]],width=3)
arrow((1190,z_top),(1190,z_top+210));text(1210,z_top+105,"30",28,anchor="lm")
line([(1135,z_top),(1205,z_top)],GRAY,1);line([(1135,z_top+210),(1205,z_top+210)],GRAY,1)
line([xz(-10,26),(540,1130)],width=2);text(450,1100,"P1: 4 deep",25)
line([xz(45,20),(1000,1100)],width=2);text(1000,1065,"B1: Ø8, 10 deep",25)
text(150,1430,"Section shows only features intersecting Y=+14 (P1 and B1).",24,color=GRAY)

line([(80,1520),(2320,1520)],width=2)
text(90,1545,"PART: Instrument mounting plate",27,True)
text(90,1590,"DRAWING: STC-CH02   |   REV A   |   27 NOV 2026",24,color=GRAY)
text(1450,1545,"Units: mm   |   Reference image: not to physical print scale",24)
text(1450,1590,"Synthetic benchmark • 8 independent top-face cuts",24,color=GRAY)

output = ROOT / "examples/drawings/challenge_02.png"
output.parent.mkdir(parents=True,exist_ok=True)
im.save(output)
print(output)
