"""Engineering-only worker fixture, not a simulated live Gemini success."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
loft = json.loads((ROOT / "examples/lofts/mouse_body_v3.json").read_text())
sections = [(s["y_mm"], s["width_mm"], s["height_mm"]) for s in loft["sections"]]
code = f'''# Engineering reference, not Gemini output.
sections = {sections!r}
wires = []
for section in sections:
    y = section[0]
    w = section[1]
    h = section[2]
    arc = cq.Edge.makeEllipse(w/2, h, pnt=(0,y,0), dir=(0,-1,0), xdir=(1,0,0), angle1=0, angle2=180)
    bottom = cq.Edge.makeLine((-w/2,y,0), (w/2,y,0))
    wires.append(cq.Wire.assembleEdges([arc,bottom]))
result = cq.Solid.makeLoft(wires, ruled=False)
'''
spec = dict(schema_version="4", operation="cad_script", units="mm",
            coordinate_system="xy_centered_z_positive", width_mm=65, height_mm=120, depth_mm=40,
            plan="Engineering reference solid outer body. Eight half-ellipse XZ sections on Z=0 at (Y,width,height) mm: "
                 + repr(sections) + ". Smooth loft, front +Y, finite flat end caps; no wheel, button splits, mounting or hollowing. Dimensions are proposed, not extracted from the drawing.",
            code=code)
folder = ROOT / "examples/scripting"
folder.mkdir(exist_ok=True)
(folder / "mouse_reference_v4.json").write_text(json.dumps(spec, indent=2)+"\n", encoding="utf-8")
