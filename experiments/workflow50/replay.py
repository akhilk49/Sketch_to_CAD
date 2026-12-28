"""Free check: send saved, unchanged scripts through the app's real export and all its checks. Usage: replay.py b04 b10"""
import json
import sqlite3
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments/workflow50")]
from run import OUT, state  # noqa: E402
from sketch_to_cad.ir import parse_spec  # noqa: E402
from sketch_to_cad.script_runner import export_script_bundle  # noqa: E402

for pid in sys.argv[1:]:
    db = (OUT / "app" / state(pid)["session_id"] / "review.sqlite").as_posix()
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
        ir = json.loads(c.execute("select payload from revisions order by revision desc limit 1").fetchone()[0])["interpretation"]["geometry_ir"]
    try:
        report = export_script_bundle(parse_spec(json.dumps(ir)), OUT / "replay" / f"{pid}-{uuid.uuid4().hex[:6]}", wait_seconds=60)
        print(pid, "BUILT", report["cad"]["dimensions_mm"], flush=True)
    except ValueError as e:
        print(pid, "refused:", str(e)[:200], flush=True)
