"""Baseline: what does Claude produce from rough drawings with NO human help? (paid requests)

For each selected rough benchmark drawing: exactly one Claude CAD-scripting request (no repair,
no retry), the proposal taken as-is (questions unanswered, assumptions unreviewed), its script
run only through the normal resource-limited worker and trusted validation, and the export
scored against the reference. Test-only folders under outputs/rough_baseline/; no founder
session is created, confirmed or changed. A drawing that already has a recorded result is
skipped, so re-running never repeats a paid request.

Founder approved this run on 3 Dec 2026 (9 drawings: challenges 05, 06, 09 × 3 levels), and a
re-run "v2" the same day after the orientation-rule prompt fix.

--measure: also send the app's "scaled from sketch" measurements, simulating a careful user who
clicks the drawing's first printed dimension exactly and boxes each view 12 px outside the part
(as in scripts/eval_measurement.py). Not yet run: every run is paid and needs founder approval.
"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.claude_provider import ClaudeScriptProvider  # noqa: E402
from sketch_to_cad.interpretation import read_drawing  # noqa: E402
from sketch_to_cad.reference_score import compare_files  # noqa: E402
from sketch_to_cad.script_ir import ScriptModel  # noqa: E402
from sketch_to_cad.script_runner import export_script_bundle  # noqa: E402
from sketch_to_cad.sketch_measure import MeasureRequest, measure_drawing  # noqa: E402

# Optional run name, e.g. "v2" writes outputs/rough_baseline_v2 (keeps earlier runs).
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
MEASURE = "--measure" in sys.argv[1:]
OUT = ROOT / ("outputs/rough_baseline" + (f"_{ARGS[0]}" if ARGS else ""))
MANIFEST = ROOT / "examples/benchmarks/rough_manifest.json"
VIEW_NAMES = {"front": "front", "side": "right_side", "top": "top"}


def simulated_measurements(cid, level, pad=12):
    """What a careful user would mark in the app for this benchmark drawing."""
    from PIL import Image
    entry = json.loads(MANIFEST.read_text(encoding="utf-8"))[f"{cid}-{level}"]
    dim = entry["dimensions"][0]
    request = MeasureRequest.model_validate_json(json.dumps({
        "known_p1": dim["p1"], "known_p2": dim["p2"], "known_mm": dim["value_mm"], "known_label": "",
        "views": [{"view": VIEW_NAMES[name], "box": [b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad]}
                  for name, b in entry["view_boxes"].items()]}))
    with Image.open(ROOT / entry["file"]) as image:
        return measure_drawing(image, request)
SELECTION = [(c, lvl) for c in ("05", "06", "09") for lvl in ("partial", "overall", "sketch")]


def run_one(cid, level, results):
    key = f"{cid}-{level}"
    folder = OUT / key
    folder.mkdir(parents=True, exist_ok=True)
    record = {"drawing": f"examples/drawings/rough/challenge_{cid}_{level}.png"}
    measurements = simulated_measurements(cid, level) if MEASURE else None
    if measurements:
        (folder / "sketch_measurement.json").write_text(json.dumps(measurements, indent=2), encoding="utf-8")
    provider = ClaudeScriptProvider(allow_api=True, measurements=measurements)
    try:
        interpretation = provider.interpret(read_drawing(ROOT / record["drawing"]))
    except Exception as error:                       # provider errors are already credential-redacted
        record.update(stage="request", error=str(error)[:600], metrics=provider.last_request_metrics)
        return record
    record["metrics"] = provider.last_request_metrics
    data = interpretation.model_dump(mode="json")
    (folder / "proposal.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    record["questions"] = [q["text"] for q in data.get("questions", [])]
    record["assumption_count"] = len(data.get("assumptions", []))
    try:
        spec = ScriptModel.model_validate(data["geometry_ir"])
    except Exception as error:
        record.update(stage="proposal_blocked", error=str(error)[:600])
        return record
    record["declared_size_mm"] = [spec.width_mm, spec.height_mm, spec.depth_mm]
    try:
        export_script_bundle(spec, folder / "export")
    except Exception as error:
        record.update(stage="cad", error=str(error)[:600])
        return record
    step = next((folder / "export").rglob("blank.step"))
    score = compare_files(step, ROOT / f"outputs/reference/challenge_{cid}/blank.step")
    record.update(stage="scored", score=score)
    return record


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "results.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for cid, level in SELECTION:
        key = f"{cid}-{level}"
        if key in results:
            print(key, "already recorded; skipped (no new request)", flush=True)
            continue
        try:
            results[key] = run_one(cid, level, results)
        except Exception:
            results[key] = {"stage": "runner_error", "error": traceback.format_exc(limit=2)[-600:]}
        path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        r = results[key]
        line = f"{key}: {r['stage']}"
        if r["stage"] == "scored":
            s = r["score"]
            a = s["aligned"]
            iou = f"IoU {a['iou']:.3f}" if a["boolean_ok"] else f"IoU ~{a['sampled_iou']:.2f} (sampled; booleans failed)"
            line += f"  {iou}  size err {[round(v, 1) for v in s['size_error_mm']]}"
        elif "error" in r:
            line += "  " + r["error"][:160]
        print(line, flush=True)


if __name__ == "__main__":
    main()
