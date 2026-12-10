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

--hand: use the founder's real hand sketches (examples/benchmarks/hand_manifest.json, see
examples/drawings/hand/README.md) instead; results go to outputs/hand_baseline[_name]. View boxes
there are used as recorded (no padding). Entries without view boxes (perspective sketches) or
without reference_step are still run, and scored only by what they have.
--describe: the app's describe-first flow with NO human review: request 1 describes the part
(no code), its revision 1 is taken as-is (questions unanswered), request 2 writes CAD from it.
Two paid requests per drawing. Founder approved a --hand describe run on 10 Dec 2026.
--list: print the selected drawings and what each can be scored against, then stop. No request.
Every built model with recorded view boxes is also scored for outline match (free, local).
"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.claude_provider import ClaudeDescribeProvider, ClaudeScriptProvider  # noqa: E402
from sketch_to_cad.interpretation import read_drawing  # noqa: E402
from sketch_to_cad.reference_score import compare_files  # noqa: E402
from sketch_to_cad.script_ir import ScriptModel  # noqa: E402
from sketch_to_cad.script_runner import export_script_bundle  # noqa: E402
from sketch_to_cad.sketch_measure import MeasureRequest, measure_drawing  # noqa: E402

# Optional run name, e.g. "v2" writes outputs/rough_baseline_v2 (keeps earlier runs).
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
MEASURE = "--measure" in sys.argv[1:]
HAND = "--hand" in sys.argv[1:]
DESCRIBE = "--describe" in sys.argv[1:]
OUT = ROOT / (("outputs/hand_baseline" if HAND else "outputs/rough_baseline") + (f"_{ARGS[0]}" if ARGS else ""))
MANIFEST = ROOT / ("examples/benchmarks/hand_manifest.json" if HAND else "examples/benchmarks/rough_manifest.json")
ENTRIES = json.loads(MANIFEST.read_text(encoding="utf-8"))
VIEW_NAMES = {"front": "front", "side": "right_side", "top": "top"}
SELECTION = sorted(ENTRIES) if HAND else [f"{c}-{lvl}" for c in ("05", "06", "09") for lvl in ("partial", "overall", "sketch")]


def clicks(entry):
    """The known size and view boxes recorded for a drawing, as the app's measuring request; None
    when the entry has none (e.g. a perspective sketch)."""
    if not entry.get("dimensions") or not entry.get("view_boxes"):
        return None
    dim, pad = entry["dimensions"][0], 0 if HAND else 12
    return MeasureRequest.model_validate_json(json.dumps({
        "known_p1": dim["p1"], "known_p2": dim["p2"], "known_mm": dim["value_mm"], "known_label": "",
        "views": [{"view": VIEW_NAMES.get(name, name), "box": [b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad]}
                  for name, b in entry["view_boxes"].items()]}))


def simulated_measurements(entry):
    """What a careful user would mark in the app for this benchmark drawing."""
    from PIL import Image
    request = clicks(entry)
    if request is None:
        return None
    with Image.open(ROOT / entry["file"]) as image:
        return measure_drawing(image, request)


def run_one(key, results):
    entry = ENTRIES[key]
    folder = OUT / key
    folder.mkdir(parents=True, exist_ok=True)
    record = {"drawing": entry["file"]}
    measurements = simulated_measurements(entry) if MEASURE else None
    if measurements:
        (folder / "sketch_measurement.json").write_text(json.dumps(measurements, indent=2), encoding="utf-8")
    described = None
    if DESCRIBE:
        describer = ClaudeDescribeProvider(allow_api=True, measurements=measurements)
        try:
            description = describer.interpret(read_drawing(ROOT / record["drawing"]))
        except Exception as error:
            record.update(stage="describe_request", error=str(error)[:600], describe_metrics=describer.last_request_metrics)
            return record
        record["describe_metrics"] = describer.last_request_metrics
        (folder / "description.json").write_text(description.model_dump_json(indent=2), encoding="utf-8")
        record["description"] = {"components": [f"{c.role}:{c.method}:{c.name}" for c in description.components],
                                 "hollow": description.hollow, "wall_mm": description.wall_mm,
                                 "questions": [q.text for q in description.questions]}
        described = (description, 1, f"claude:{describer.model}, unreviewed benchmark")
    provider = ClaudeScriptProvider(allow_api=True, measurements=measurements, description=described)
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
    record["stage"] = "built"
    request = clicks(entry)
    if request is not None:                          # outline match per drawn view (free, local)
        from PIL import Image
        from sketch_to_cad.fidelity import score_views
        with Image.open(ROOT / entry["file"]) as image:
            record["drawing_fidelity"], png = score_views(image.convert("L"), request, step.with_suffix(".stl"))
        if png:
            (folder / "drawing_fidelity.png").write_bytes(png)
    if entry.get("reference_step"):
        record.update(stage="scored", score=compare_files(step, ROOT / entry["reference_step"]))
    return record


def list_selection():
    for key in SELECTION:
        entry = ENTRIES[key]
        notes = ["drawing " + ("found" if (ROOT / entry["file"]).is_file() else "MISSING"),
                 "views boxed: " + (", ".join(entry["view_boxes"]) if clicks(entry) else "none (no outline score)")]
        reference = entry.get("reference_step")
        notes.append("no reference CAD (no volume score)" if not reference else
                     "reference " + ("found" if (ROOT / reference).is_file() else "MISSING: run its create_challenge script"))
        print(f"{key}: {entry['file']}  |  " + "  |  ".join(notes))
    print(f"{len(SELECTION)} drawing(s). A run sends one paid Claude request for each one not already in {OUT.name}/results.json.")


def main():
    if "--list" in sys.argv[1:]:
        return list_selection()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "results.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for key in SELECTION:
        if key in results:
            print(key, "already recorded; skipped (no new request)", flush=True)
            continue
        try:
            results[key] = run_one(key, results)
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
