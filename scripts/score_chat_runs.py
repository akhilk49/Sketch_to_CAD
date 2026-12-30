"""Benchmark scoring of chat drafts (free, local, no AI request): compare every passed draft built in a chat
from a BENCHMARK sketch with that sketch's reference CAD, the same way the one-shot baseline runs were
scored (reference_score.compare_files: volume ratio and IoU, raw and centre-aligned), plus outer_iou: the
outside shape only, with cavities no main view can see into counted as filled (hollow vs solid ignored).
best_turn_*: a perspective sketch does not say which horizontal side is X, so those parts are also scored
turned 90, 180 and 270 degrees about Z and the best is kept; the same as iou_aligned for other sketches.

Deliberately NOT an MCP tool: the chat must never see the reference, or the comparison with the one-shot
runs (which saw only the sketch) would be unfair. Benchmark sketches are those listed with a reference_step
in examples/benchmarks/hand_manifest.json or rough_manifest.json; OpenSketch sketches have no reference
CAD at a known scale and are skipped. Results are cached per revision (script digest) and written to
outputs/mcp/chat_benchmark.json.        Usage: .venv\\Scripts\\python.exe scripts\\score_chat_runs.py
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.mcp_drafts import DraftStore  # noqa: E402
from sketch_to_cad.reference_score import compare_files  # noqa: E402

MANIFESTS = ("examples/benchmarks/hand_manifest.json", "examples/benchmarks/rough_manifest.json")


def benchmark_index(root=ROOT):
    """sketch file (project-relative, posix) -> (benchmark key, reference STEP path, perspective sketch?)."""
    index = {}
    for name in MANIFESTS:
        for key, entry in json.loads((root / name).read_text(encoding="utf-8")).items():
            if entry.get("reference_step"):
                index[entry["file"]] = (key, root / entry["reference_step"], "view_boxes" not in entry)
    return index


def iou(result, side):
    metrics = result[side]
    return metrics["iou"] if metrics["boolean_ok"] else metrics.get("sampled_iou")


def score_runs(store=None, root=ROOT, out=None):
    store = store or DraftStore()
    out = out or store.root / "chat_benchmark.json"
    cache = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    index = benchmark_index(root)
    rows = []
    for sketch in store.results():
        if sketch["source"] not in index:
            continue
        key, reference, perspective = index[sketch["source"]]
        if not reference.is_file():
            print(f"{key}: reference missing ({reference}); run its create_challenge script")
            continue
        for rev in sketch["revisions"]:
            if rev["status"] != "passed":
                continue
            cache_key = f"{sketch['sketch_id']}/{rev['revision']}/{rev['script_sha256']}"
            if cache_key not in cache or "best_turn_iou" not in cache[cache_key]:
                step = store.draft_folder(sketch["sketch_id"], rev["revision"]) / "export/blank.step"
                result = compare_files(step, reference)
                turned = [(iou(result, "aligned"), result["outer_shape_iou"])]
                if perspective:
                    turned += [(iou(r, "aligned"), r["outer_shape_iou"])
                               for r in (compare_files(step, reference, turn_z=angle) for angle in (90, 180, 270))]
                best = max(turned, key=lambda pair: pair[0])
                cache[cache_key] = {"benchmark": key, "sketch_id": sketch["sketch_id"], "revision": rev["revision"],
                                    "accepted": rev["accepted"], "volume_ratio": result["volume_ratio"],
                                    "iou_raw": iou(result, "raw"), "iou_aligned": iou(result, "aligned"),
                                    "outer_iou": result["outer_shape_iou"],
                                    "best_turn_iou": best[0], "best_turn_outer_iou": best[1],
                                    "size_mm": result["candidate_size_mm"], "reference_size_mm": result["reference_size_mm"]}
            rows.append(cache[cache_key] | {"accepted": rev["accepted"],
                                              "reference_library": sketch["reference_library"]})
    out.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    return rows


def fmt(value):
    return "  n/a" if value is None else f"{value:.3f}"


if __name__ == "__main__":
    rows = score_runs()
    if not rows:
        print("No passed chat drafts from benchmark sketches yet.")
    best = {}
    for row in rows:
        print(f"{row['benchmark']:14s} rev {row['revision']:2d}  IoU aligned {row['iou_aligned']:.3f}  raw "
              f"{row['iou_raw']:.3f}  outer {fmt(row.get('outer_iou'))}  best turn {fmt(row['best_turn_iou'])}  volume x{row['volume_ratio']:.2f}" + ("  ACCEPTED" if row["accepted"] else ""))
        if row["benchmark"] not in best or row["iou_aligned"] > best[row["benchmark"]]["iou_aligned"]:
            best[row["benchmark"]] = row
    for key, row in sorted(best.items()):
        print(f"BEST {key}: rev {row['revision']}, IoU aligned {row['iou_aligned']:.3f}, outer {fmt(row.get('outer_iou'))}, volume x{row['volume_ratio']:.2f}")
