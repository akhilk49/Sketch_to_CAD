"""Run a CAD script through the app's restricted interpreter, export STEP/STL, render views and score
it against the drawing. Usage: python run_model.py views.json model.cadscript out_dir [junction_fillet_mm]"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import cadquery as cq
from sketch_to_cad.script_language import Interpreter
from sketch_to_cad.script_validation import check_not_self_intersecting
from sketch_to_cad.model_views import render_stl_views
from fidelity import run

views, code_path, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
code = code_path.read_text()
fillet_r = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
if fillet_r:
    # Experiment-only finishing step: round the head/stem junction. The app's restricted script
    # language cannot select these edges yet (it would need an edge-by-region selector).
    pre = code.split("body = head.fuse")[0]
    head_shape = Interpreter().run(pre + 'result = cq.Workplane("XY").newObject([head])\n')
    stem_shape = Interpreter().run(pre + 'result = cq.Workplane("XY").newObject([stem])\n')
    if "pointbottom" in sys.argv:      # head underside closes to a point instead of a flat cap
        import re
        hrows = json.loads(re.search(r"head_rows = (.*)", code).group(1))
        b = next(r for r in hrows if abs(r[0] - 16.5) < 1e-6)               # dome base section
        cy, cx, hy, hx = (b[1] + b[2]) / 2, (b[3] + b[4]) / 2, (b[2] - b[1]) / 2, (b[4] - b[3]) / 2
        tip = [15.72, cy - hy * 0.1, cy + hy * 0.1, cx - hx * 0.1, cx + hx * 0.1]   # ~0.3 x 0.6 mm: reads as a point
        # (a true single-point loft end broke later booleans; a long loft to a tiny ring folds,
        #  so the tip is a short separate cap loft up to Z 17.5, fused to the rest of the head)
        loft = lambda rs: cq.Solid.makeLoft([cq.Wire.assembleEdges([cq.Edge.makeEllipse((r[2] - r[1]) / 2, (r[4] - r[3]) / 2,
                 pnt=cq.Vector((r[3] + r[4]) / 2, (r[1] + r[2]) / 2, r[0]), dir=cq.Vector(0, 0, 1), xdir=cq.Vector(0, 1, 0))])
                 for r in rs], False)
        cap = loft([tip] + [r for r in hrows if 15.8 < r[0] <= 17.5])
        head_shape = cap.fuse(loft([r for r in hrows if r[0] >= 17.5])).clean()
    hs = head_shape.fuse(stem_shape).clean()
    early = []
    if "bottomround" in sys.argv:      # before the junction fillet, which would otherwise take these rim edges at 0.6
        from surface_features import apply_bulb_bottom_round
        hs, early = apply_bulb_bottom_round(hs)
    import os
    if os.environ.get("FILLET_MODE") == "joint":    # blend the whole stem/head intersection loop
        from surface_features import joint_edges
        edges = joint_edges(hs, head_shape, stem_shape)
    elif os.environ.get("FILLET_MODE") == "crease":   # blend the bulb/ridge valley (crease below Z 27)
        edges = [e for e in hs.Edges() if 17 < e.Center().z < 27 and e.Center().y > 0.5]
    else:                                             # head/stem junction
        edges = [e for e in hs.Edges() if 14.3 < e.Center().z < 21.5 and e.Center().y > -9]
    nozzle = Interpreter().run(pre + 'result = cq.Workplane("XY").newObject([nozzle])\n')
    # the head/ridge crease is a drawn line and stays sharp; only round edges below Z 19.5
    filleted = None
    for pick in (edges, [e for e in edges if e.Center().z < 19.5], [e for e in edges if e.Center().z < 18.5]) if os.environ.get("FILLET_MODE") not in ("crease", "joint") else (edges,):
        try:
            candidate = hs.fillet(fillet_r, pick); check_not_self_intersecting(candidate)
            filleted = candidate; print(f"junction fillet on {len(pick)} edges"); break
        except Exception:
            continue
    if filleted is None:
        filleted = hs; print("junction fillet skipped (kernel refused)")
    shape = filleted.fuse(nozzle).cut(cq.Solid.makeBox(40, 40, 5, pnt=cq.Vector(-20, -20, -5))).clean()
else:
    shape = Interpreter().run(code)
features = list(early) if fillet_r else []
if len(sys.argv) > 5 and sys.argv[5] == "features":
    from surface_features import apply
    if "nozzlebase" in sys.argv:
        from surface_features import apply_nozzle_rings
        shape, nb = apply_nozzle_rings(shape)
    else:
        nb = []
    if len(sys.argv) > 6 and sys.argv[6] == "grooves":   # grooves first: they need the untouched surface
        import re
        from surface_features import apply_grooves
        rows = lambda name: json.loads(re.search(name + r"_rows = (.*)", code).group(1))
        shape, more_g = apply_grooves(shape, rows("stem"), rows("head")); features += more_g
    shape, more = apply(shape)
    features += nb + more
    if len(sys.argv) > 7 and sys.argv[7] == "ridgeline":
        from surface_features import apply_ridge_line
        shape, more = apply_ridge_line(shape); features += more
bb = shape.BoundingBox()
info = {"features": features, "junction_fillet_mm": fillet_r, "valid": shape.isValid(), "solids": len(shape.Solids()),
        "volume_mm3": round(shape.Volume(), 1), "size_mm": [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)]}
check_not_self_intersecting(shape); info["self_intersection"] = False
shape.exportStep(str(out / "model.step"))
shape.exportStl(str(out / "model.stl"), tolerance=0.01, angularTolerance=0.1, relative=False)
render_stl_views(out / "model.stl", out / "model_views.png", label="EXPERIMENT: outline-driven earbud (no AI)")
cfg = json.loads(Path(views).read_text()); cfg["views"] = [v for v in cfg["views"] if not v["name"].startswith("A")]
tmp = out / "views_scored.json"; tmp.write_text(json.dumps(cfg))
info["fidelity"] = run(tmp, out / "model.stl", out)
print(json.dumps(info, indent=1))
