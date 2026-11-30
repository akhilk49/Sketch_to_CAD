"""Reproducible section schedule from the proposed IR, not image interpretation."""
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
spec = json.loads((ROOT / "examples/lofts/mouse_body_v3.json").read_text())
image = Image.new("RGB", (1500, 1000), "white")
draw = ImageDraw.Draw(image)
font_path = "C:/Windows/Fonts/arial.ttf"
title = ImageFont.truetype(font_path, 32)
font = ImageFont.truetype(font_path, 21)
small = ImageFont.truetype(font_path, 18)
draw.text((45, 25), "MOUSE OUTER BODY — PROPOSED CROSS-SECTIONS", fill="#252936", font=title)
draw.text((45, 75), "65 wide X × 120 long Y × 40 high Z mm · front +Y · solid, flat underside Z=0", fill="#252936", font=font)
draw.text((45, 110), "Engineering proposal for review. Section values are not measurements extracted from the concept image.", fill="#694bb2", font=small)
for i, s in enumerate(spec["sections"]):
    col, row = i % 4, i // 4
    cx, bottom = 190 + 370*col, 380 + 340*row
    scale = 4
    draw.line((cx-140, bottom, cx+140, bottom), fill="#888888", width=1)
    draw.line((cx, bottom+10, cx, bottom-175), fill="#bbbbbb", width=1)
    points = [(cx+scale*s["width_mm"]/2*math.cos(math.pi*j/120),
               bottom-scale*s["height_mm"]*math.sin(math.pi*j/120)) for j in range(121)]
    draw.polygon(points, fill="#e7defb")
    draw.line(points, fill="#694bb2", width=3)
    draw.line((points[0], points[-1]), fill="#694bb2", width=3)
    draw.text((cx-140, bottom+25), s["section_id"], fill="#252936", font=font)
    draw.text((cx-140, bottom+57), f'Y {s["y_mm"]:+g} mm', fill="#252936", font=font)
    draw.text((cx-140, bottom+88), f'W {s["width_mm"]:g} × H {s["height_mm"]:g} mm', fill="#252936", font=font)
draw.text((45, 900), "All sections use the same scale. Each section is a half ellipse joined by its flat base.", fill="#252936", font=font)
draw.text((45, 937), "Smooth loft between stations; small flat end caps. No hollow interior, wheel, button splits or mounting features.", fill="#252936", font=small)
image.save(ROOT / "examples/drawings/mouse_loft_sections.png")
