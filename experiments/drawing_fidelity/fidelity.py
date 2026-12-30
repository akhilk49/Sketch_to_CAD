"""Drawing-fidelity check (experiment, separate from the app).

For each registered view on a drawing sheet: extract the drawn outline (filled silhouette),
render the CAD mesh's orthographic silhouette from the same direction at the same scale,
align them by best-fit translation, and report IoU and boundary deviation in mm plus an
overlay image (red = drawn only, blue = model only, grey = both).

Usage: python experiments/drawing_fidelity/fidelity.py views.json model.stl out_dir
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
# The scoring functions moved into the app on 9 Dec 2026 (sketch_to_cad/fidelity.py); this file keeps the
# experiment's sheet-registration runner and re-exports the names the other experiment scripts import.
from sketch_to_cad.fidelity import (AXES, align, boundary, compare, drawn_silhouette, model_silhouette,
                                    overlay, overlay_sheet)
from sketch_to_cad.mesh import read_triangles


def run(views_path, stl_path, out_dir):
    cfg = json.loads(Path(views_path).read_text())
    sheet = Image.open(Path(views_path).parent / cfg["sheet"]) if not Path(cfg["sheet"]).is_absolute() else Image.open(cfg["sheet"])
    tris = read_triangles(Path(stl_path))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    results, tiles = {}, []
    for view in cfg["views"]:
        drawn = drawn_silhouette(sheet, view["box"])
        model, clipped = align(drawn, model_silhouette(tris, view["right"], view["up"], cfg["px_per_mm"]))
        results[view["name"]] = {**compare(drawn, model, cfg["px_per_mm"]), "model_px_outside_box": clipped}
        tiles.append((view["name"], overlay(drawn, model)))
    sheet_img = overlay_sheet(tiles, results)
    sheet_img.save(out / "overlay.png")
    (out / "scores.json").write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:4]), indent=2))
