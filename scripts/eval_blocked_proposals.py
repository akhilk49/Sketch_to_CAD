"""Evaluation only (free, no AI request): what would the blocked proposals of a baseline run have built?

A proposal is blocked when the AI leaves an overall size empty and asks for it. Its script still
contains estimated sizes. For each blocked drawing in outputs/<run>/results.json this:
  1. runs the saved script in the normal resource-limited worker with placeholder sizes, only to
     read the size the script really builds from the worker's bounds message;
  2. runs it again through the full export path with that size as the declared envelope
     (shape checks dropped: they may reference the missing sizes), then scores it.
Nothing here is a reviewed or confirmed model; sizes are the AI's own unconfirmed estimates.
Writes outputs/<run>/estimated_eval.json.   Usage: eval_blocked_proposals.py hand_baseline [--hand]
"""
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.argv = [sys.argv[0], "--list"] + [a for a in sys.argv[1:] if a.startswith("--")] + ["--run=" + sys.argv[1]]
sys.path.insert(0, str(ROOT / "scripts"))
import run_rough_baseline as base  # noqa: E402  (reuses its manifest and click handling)
from sketch_to_cad.reference_score import compare_files  # noqa: E402
from sketch_to_cad.script_ir import ScriptModel  # noqa: E402
from sketch_to_cad.script_runner import export_script_bundle, run_worker  # noqa: E402

RUN = ROOT / "outputs" / sys.argv[-1].removeprefix("--run=")
ACTUAL = re.compile(r"([XYZ]) actual \[(-?[\d.]+), (-?[\d.]+)\]")


def evaluate(key):
    ir = json.loads((RUN / key / "proposal.json").read_text(encoding="utf-8"))["geometry_ir"]
    record = {"ai_declared_mm": [ir.get(n) for n in ("width_mm", "height_mm", "depth_mm")]}
    ir.update(shape_checks=None, center_x_mm=ir.get("center_x_mm") or 0.0, center_y_mm=ir.get("center_y_mm") or 0.0)
    probe = ScriptModel.model_validate({**ir, "width_mm": 1.0, "height_mm": 1.0, "depth_mm": 0.1})
    with tempfile.TemporaryDirectory(prefix=".probe-", dir=RUN) as folder:
        try:
            run_worker(probe, Path(folder))
            return {**record, "stage": "cad", "error": "placeholder size unexpectedly matched"}
        except ValueError as error:
            bounds = {axis: (float(a), float(b)) for axis, a, b in ACTUAL.findall(str(error))}
            if len(bounds) != 3:
                return {**record, "stage": "cad", "error": str(error)[:500]}
    (x0, x1), (y0, y1), (z0, z1) = bounds["X"], bounds["Y"], bounds["Z"]
    record["built_bounds_mm"] = bounds
    if abs(z0) > 0.05:
        return {**record, "stage": "cad", "error": f"underside is at Z={z0:g}, not 0"}
    spec = ScriptModel.model_validate({**ir, "width_mm": x1 - x0, "height_mm": y1 - y0, "depth_mm": z1,
                                       "center_x_mm": (x0 + x1) / 2, "center_y_mm": (y0 + y1) / 2})
    export = RUN / key / "export_estimated"
    if not export.exists():
        try:
            export_script_bundle(spec, export)
        except Exception as error:
            return {**record, "stage": "cad", "error": str(error)[:500]}
    entry, step = base.ENTRIES[key], export / "blank.step"
    record["stage"] = "built"
    request = base.clicks(entry)
    if request is not None:
        from PIL import Image
        from sketch_to_cad.fidelity import score_views
        with Image.open(ROOT / entry["file"]) as image:
            record["drawing_fidelity"], png = score_views(image.convert("L"), request, export / "blank.stl")
        if png:
            (RUN / key / "drawing_fidelity_estimated.png").write_bytes(png)
    if entry.get("reference_step"):
        record.update(stage="scored", score=compare_files(step, ROOT / entry["reference_step"]))
    return record


if __name__ == "__main__":
    results = json.loads((RUN / "results.json").read_text(encoding="utf-8"))
    out = {}
    for key, result in results.items():
        if result["stage"] != "proposal_blocked":
            continue
        try:
            out[key] = evaluate(key)
        except Exception as error:
            out[key] = {"stage": "eval_error", "error": str(error)[:500]}
        (RUN / "estimated_eval.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        r = out[key]
        print(key, r["stage"], r.get("error", "")[:200] or (f"IoU {r['score']['aligned']['iou']:.3f} size err {[round(v, 1) for v in r['score']['size_error_mm']]}" if "score" in r else ""), flush=True)
