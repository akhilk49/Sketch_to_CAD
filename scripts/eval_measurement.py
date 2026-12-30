"""How accurate is measuring a drawing from one known dimension? Scored against the reference CAD.

For every rough benchmark drawing (scripts/make_rough_drawings.py): take the scale from the
FIRST printed dimension, as a user would by clicking its two ends (exactly, and again with a
simulated 3 px click error), then measure the front and side views with sketch_measure and
compare with the reference solid: overall sizes, and silhouette widths at 19 heights versus
the X (front) / Y (side) extent of the reference cross-section at the same height.
Writes examples/benchmarks/measurement_eval.json and prints a summary table.
"""
import json
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.sketch_measure import measure_view, mm_per_px  # noqa: E402

PAD = 12  # px around the true view box: covers hand wobble and end overshoot


def section_extent(shape, z, axis):
    cut = shape.intersect(cq.Face.makePlane(4000, 4000, basePnt=(0, 0, z), dir=(0, 0, 1)))
    if not cut.Faces():
        return None
    b = cut.BoundingBox()
    return b.xlen if axis == "x" else b.ylen


def evaluate(entry, shape, click_error_px=0.0):
    dim = entry["dimensions"][0]
    p1, p2 = list(dim["p1"]), list(dim["p2"])
    if click_error_px:                       # both clicks land outward along the dimension: worst case
        horizontal = abs(p1[1] - p2[1]) < 1e-6
        k = 0 if horizontal else 1
        sign = 1 if p2[k] > p1[k] else -1
        p1[k] -= sign * click_error_px
        p2[k] += sign * click_error_px
    scale = mm_per_px(p1, p2, dim["value_mm"])
    image = Image.open(ROOT / entry["file"])
    bb = shape.BoundingBox()
    out = {"scale_error_pct": (scale * entry["px_per_mm"] - 1) * 100}
    for view, axis, true_w in (("front", "x", bb.xlen), ("side", "y", bb.ylen)):
        x0, y0, x1, y1 = entry["view_boxes"][view]
        m = measure_view(image, (x0 - PAD, y0 - PAD, x1 + PAD, y1 + PAD), scale)
        errs, tol = [], 3 / entry["px_per_mm"]      # allow a 3 px height slip at sudden steps
        for st in m["stations"]:
            trues = [t for t in (section_extent(shape, bb.zmin + st["v_mm"] + dz, axis) for dz in (-tol, 0, tol)) if t is not None]
            if trues:
                errs.append(min(abs(st["width_mm"] - t) for t in trues))
        out[view] = {"width_err_mm": m["width_mm"] - true_w, "height_err_mm": m["height_mm"] - bb.zlen,
                     "station_mean_err_mm": float(np.mean(errs)), "station_max_err_mm": float(np.max(errs)),
                     "station_median_err_mm": float(np.median(errs)), "station_errs_mm": [float(e) for e in errs],
                     "true_width_mm": true_w, "true_height_mm": bb.zlen}
    return out


def main():
    manifest = json.loads((ROOT / "examples/benchmarks/rough_manifest.json").read_text(encoding="utf-8"))
    shapes, results = {}, {}
    for key, entry in sorted(manifest.items()):
        step = ROOT / entry["reference_step"]
        shapes.setdefault(step, cq.importers.importStep(str(step)).val())
        results[key] = {"exact_clicks": evaluate(entry, shapes[step]), "clicks_3px_off": evaluate(entry, shapes[step], 3.0)}
    (ROOT / "examples/benchmarks/measurement_eval.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"{'drawing':<14}{'clicks':<9}{'scale %':>8}{'front W':>9}{'front H':>9}{'side W':>8}{'stn median':>11}{'<=1mm':>7}  (errors in mm)")
    for key, r in results.items():
        for label, m in (("exact", r["exact_clicks"]), ("3px off", r["clicks_3px_off"])):
            f, s = m["front"], m["side"]
            errs = f["station_errs_mm"] + s["station_errs_mm"]
            med, ok = float(np.median(errs)), 100 * sum(e <= 1.0 for e in errs) / len(errs)
            print(f"{key:<14}{label:<9}{m['scale_error_pct']:>8.2f}{f['width_err_mm']:>9.2f}{f['height_err_mm']:>9.2f}"
                  f"{s['width_err_mm']:>8.2f}{med:>11.2f}{ok:>6.0f}%")


if __name__ == "__main__":
    main()
