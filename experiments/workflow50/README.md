# 50-drawing test of the web app workflow

New parts (not the earlier benchmark parts), drawn from exact CAD, sent through the real local web app
with the Claude API: describe -> designer answers -> CAD proposal -> review -> generate -> repair.

`parts_a.py` ... `parts_e.py` each define `PARTS`, a list of 10 dicts:

| key | meaning |
|---|---|
| `id` | group letter + two digits, e.g. `a03` |
| `title` | short name written on the drawing |
| `level` | `simple`, `medium` or `complex` |
| `family` | e.g. bracket, housing, shaft, enclosure, organic |
| `style` | `clean`, `hand` or `persp` |
| `build` | function returning ONE solid (Workplane or Shape), mm, XY-centred, underside at Z=0 |
| `views` | clean/hand: any of `front`, `side`, `top`, `section` (`front` always) |
| `section_y` | Y of the section plane, default 0 (front half removed, seen from -Y) |
| `hidden` | clean only: draw dashed hidden lines (default True) |
| `dims` | clean/hand: `(view, (u,v), (u,v), offset_px, label)`; persp: `((x,y,z), (x,y,z), offset_px, label)` |
| `leaders` | clean/hand: `(view, (u,v), (dx_px,dy_px), text)`; persp: `((x,y,z), (dx_px,dy_px), text)` |
| `notes` | lines at the bottom-left |
| `brief` | the designer's full intent in plain words: EVERY size, hollow/solid, wall, hidden features, how it is made |

View coordinates (mm): front u=X v=Z; side (seen from +X) u=Y v=Z; top u=X v=Y; section as front.
Horizontal dimension: offset > 0 is below. Vertical: offset > 0 is to the right. Offsets are pixels
(50-120 typical; stack parallel dimensions 45 px apart). A plain-number label is checked against the CAD.

Draw: `.venv/Scripts/python experiments/workflow50/draw.py a01 a02`; output in `outputs/workflow50/parts/<id>/`
(`drawing.png`, `reference.step`, `part.json`).
