"""Analysis only: build a refused script unchanged in the restricted worker, without the app's
size/section checks, and score it. Shows whether the model or the check was wrong. Never an export."""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments/workflow50")]
from run import OUT, score_one, state  # noqa: E402
from sketch_to_cad import script_runner as sr  # noqa: E402
from sketch_to_cad.ir import parse_spec  # noqa: E402


def main(ids):
    for pid in ids:
        s = state(pid)
        with sqlite3.connect(f"file:{(OUT / 'app' / s['session_id'] / 'review.sqlite').as_posix()}?mode=ro", uri=True) as c:
            payload = json.loads(c.execute("select payload from revisions order by revision desc limit 1").fetchone()[0])
        ir = payload["interpretation"]["geometry_ir"]
        ir["shape_checks"] = None
        out = OUT / "probe" / pid
        out.mkdir(parents=True, exist_ok=True)
        slot = sr._acquire_machine_slot(180)
        try:
            try:
                sr.run_worker(parse_spec(json.dumps(ir)), out)
            except ValueError as e:                      # take the measured envelope instead of the declared one
                spans = re.findall(r"actual \[(-?[\d.]+), (-?[\d.]+)\]", str(e))
                if len(spans) != 3:
                    raise
                (x0, x1), (y0, y1), (z0, z1) = [(float(a), float(b)) for a, b in spans]
                ir.update(width_mm=x1 - x0, height_mm=y1 - y0, depth_mm=z1, center_x_mm=(x0 + x1) / 2, center_y_mm=(y0 + y1) / 2)
                sr.run_worker(parse_spec(json.dumps(ir)), out)
        except Exception as e:
            print(pid, "ERR", str(e)[:300], flush=True)
            continue
        finally:
            sr._release_machine_slot(slot)               # scoring is slow: never hold the worker for it
        style = json.loads((OUT / "parts" / pid / "part.json").read_text(encoding="utf-8"))["style"]
        print(pid, score_one((pid, str(out / "blank.step"), (0, 90, 180, 270) if style == "persp" else (0,)))[2], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
