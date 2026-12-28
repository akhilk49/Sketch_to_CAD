"""Drive the 50 drawings through the running web app over HTTP. PAID: describe, cad, repair.

Start serve.py first. Then, for all parts or the ids given:
  describe  request 1: what is this part, and which questions?          (paid)
  ask       write the open questions to answers/<id>.json for the designer (free)
  cad       save the designer's answers as a description revision, then request 2: CAD script (paid)
  build     answer/accept the review as the test user, confirm, generate (free)
  repair    one AI repair of a failed build, with feedback/<id>.txt if present (paid)
  score     compare every built model with the true CAD                  (free)
  status    one line per part, and the money spent

A finished step is never sent again. Before every paid request the spend so far plus an allowance
for the requests in flight must stay under CAP_USD.
"""
import json
import os
import sqlite3
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
PARTS = ROOT / "outputs/workflow50/parts"
OUT = ROOT / "outputs/workflow50" / os.environ.get("ROUND", "")   # ROUND=round2 keeps a repeat apart
URL = "http://127.0.0.1:8791"
CAP_USD = float(os.environ.get("CAP_USD", "30"))
IN_USD, OUT_USD = 4e-6, 20e-6          # claude-opus-5-5 list price recorded in PROGRESS.md
ALLOWANCE = 0.35                       # per request in flight, and per request whose tokens are unknown
money, in_flight = threading.Lock(), [0]


def cost(m):
    if not m or "output_tokens" not in m:
        return 0.0
    return m.get("input_tokens", 0) * IN_USD + m["output_tokens"] * OUT_USD


def state(pid):
    p = OUT / "run" / f"{pid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"id": pid}


def save(s):
    p = OUT / "run" / f"{s['id']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    tmp.replace(p)


def spent():
    total = 0.0
    for p in (OUT / "run").glob("*.json"):
        for r in json.loads(p.read_text(encoding="utf-8")).get("requests", []):
            total += r["usd"]
    return total


class App:
    def __init__(self):
        self.http = httpx.Client(base_url=URL, timeout=600)
        self.http.headers["x-showcase-token"] = self.http.get("/api/config").json()["token"]

    def post(self, path, **kw):
        r = self.http.post(path, **kw)
        try:
            data = r.json()
        except ValueError:
            data = {"detail": r.text[:500]}
        return r.status_code, data

    def paid(self, s, kind, path, metrics, **kw):
        """One request. metrics(data) -> usage dict, or None when the app did not keep it."""
        with money:
            if spent() + ALLOWANCE * (in_flight[0] + 1) > CAP_USD:
                raise SystemExit(f"Spending cap ${CAP_USD} reached; nothing sent.")
            in_flight[0] += 1
        started = time.time()
        try:
            code, data = self.post(path, **kw)
        except httpx.HTTPError as error:      # unknown outcome: counted, never resent silently
            code, data = 0, {"detail": f"HTTP client error {type(error).__name__}"}
        m = metrics(data)
        known = bool(m and "output_tokens" in m)
        unsent = bool(m and m.get("status") in ("provider_unavailable", "failed", "connection_dropped", "key_rejected"))
        s.setdefault("requests", []).append({
            "kind": kind, "http": code, "seconds": round(time.time() - started, 1), "metrics": m,
            "usd": round(cost(m), 4) if known else (0.0 if unsent else ALLOWANCE), "usd_known": known or unsent,
            **({} if code == 200 else {"error": str(data.get("detail"))[:1500]})})
        with money:
            save(s)
            in_flight[0] -= 1
        return code, data




def describe(app, pid):
    s = state(pid)
    if s.get("description_id"):
        return "already described"
    drawing = PARTS / pid / "drawing.png"
    folder = OUT / "app/descriptions"

    def metrics(data):
        i = data.get("description_id")
        if i:
            return json.loads((folder / i / "request_metrics.json").read_text())
        for p in folder.glob("*/request_metrics.json"):   # refused reply: find it by the drawing bytes
            if (p.parent / "drawing.png").read_bytes() == drawing.read_bytes():
                last = json.loads(p.read_text())
                return last
        return None
    code, data = app.paid(s, "describe", "/api/describe", metrics, data={"allow_api": "true"},
                          files={"file": ("drawing.png", drawing.read_bytes(), "image/png")})
    if code != 200:
        return "FAILED " + str(data.get("detail"))[:200]
    s.update(description_id=data["description_id"], described=data["description"], revision=data["revision"], digest=data["digest"])
    save(s)
    d = data["description"]
    return f"{len(d['components'])} components, {d['hollow']}, {len(d['questions'])} questions"


def ask(app, pid):
    s = state(pid)
    if not s.get("description_id"):
        return "not described"
    p = OUT / "answers" / f"{pid}.json"
    if p.is_file():
        return "answers file exists"
    p.parent.mkdir(exist_ok=True)
    d = s["described"]
    p.write_text(json.dumps({"hollow": d["hollow"], "wall_mm": d["wall_mm"], "answered": False,
                             "questions": [{"item_id": q["item_id"], "text": q["text"], "answer": ""} for q in d["questions"]]},
                            indent=1, ensure_ascii=False), encoding="utf-8")
    return f"{len(d['questions'])} questions written"


def cad(app, pid):
    s = state(pid)
    if s.get("session_id"):
        return "already has a CAD proposal"
    a = json.loads((OUT / "answers" / f"{pid}.json").read_text(encoding="utf-8"))
    if not a["answered"]:
        return "designer has not answered"
    if not s.get("answered"):
        d = json.loads(json.dumps(s["described"]))
        d["hollow"], d["wall_mm"] = a["hollow"], a["wall_mm"]
        by = {q["item_id"]: q["answer"] for q in a["questions"]}
        for q in d["questions"]:
            q["answer"] = by[q["item_id"]]
        if d != s["described"]:
            code, data = app.post(f"/api/describe/{s['description_id']}/revise",
                                  json={"revision": s["revision"], "digest": s["digest"], "description": d})
            if code != 200:
                s["revise_error"] = data
                save(s)
                return "REVISE FAILED " + str(data.get("detail"))[:200]
            s.update(revision=data["revision"], digest=data["digest"])
        s["answered"] = True
        save(s)

    def metrics(data):                       # the app keeps no usage record when it refuses the reply
        if "session_id" not in data:
            return {"status": "failed"} if "network error" in str(data.get("detail")) else None
        with sqlite3.connect(OUT / "app" / data["session_id"] / "review.sqlite") as c:
            return json.loads(c.execute("select metrics_json from inference_metrics").fetchone()[0])
    code, data = app.paid(s, "cad", "/api/interpret", metrics, data={
        "mode": "claude_script", "allow_api": "true", "description_id": s["description_id"],
        "description_revision": str(s["revision"]), "description_digest": s["digest"]})
    if code != 200:
        return "FAILED " + str(data.get("detail"))[:200]
    s.update(session_id=data["session_id"])
    save(s)
    r = data["review"]
    return f"proposal; blockers {len(r['blockers'])}, questions {len(r['interpretation']['questions'])}"


def build(app, pid):
    s = state(pid)
    if not s.get("session_id"):
        return "no proposal"
    base = f"/api/sessions/{s['session_id']}"
    review = app.http.get(base).json()
    tried = s.setdefault("builds", [])
    if any(b["revision"] >= review["revision"] for b in tried):
        return "this revision was already tried"
    questions = review["interpretation"]["questions"]
    entry = {"proposal_blockers": review["blockers"], "questions": [q["text"] for q in questions],
             "assumptions": len(review["interpretation"]["assumptions"])}
    if questions:
        p = OUT / "answers" / f"{pid}.review{review['revision']}.json"
        if not p.is_file():
            p.write_text(json.dumps({"answered": False, "questions": [
                {"item_id": q["item_id"], "text": q["text"], "answer": ""} for q in questions]}, indent=1, ensure_ascii=False), encoding="utf-8")
        a = json.loads(p.read_text(encoding="utf-8"))
        if not a["answered"]:
            return f"{len(questions)} review questions need the designer"
        code, review2 = app.post(base + "/revise", json={"geometry_ir": review["interpretation"]["geometry_ir"],
                                                         "answers": {q["item_id"]: q["answer"] for q in a["questions"]}})
        if code != 200:
            return "REVISE FAILED " + str(review2)[:300]
        review = review2
    entry["revision"] = review["revision"]
    if review["blockers"]:
        entry.update(stage="blocked", error="\n".join(review["blockers"])[:2000])
    else:
        code, data = app.post(base + "/confirm", json={"revision": review["revision"], "digest": review["digest"], "confirmed": True,
                              "accepted_assumptions": [i["item_id"] for i in review["interpretation"]["assumptions"]]})
        started = time.time()
        if code == 200:
            code, data = app.post(base + "/generate")
        entry["seconds"] = round(time.time() - started, 1)
        entry.update(stage="built", run=data["run"]) if code == 200 else entry.update(stage="failed", error=str(data.get("detail"))[:2500])
    tried.append(entry)
    save(s)
    return entry["stage"] + " " + entry.get("error", "")[:200].replace("\n", " | ")


def repair(app, pid):
    s = state(pid)
    tried = s.get("builds", [])
    if not tried or (tried[-1]["stage"] == "built" and not (OUT / "feedback" / f"{pid}.txt").is_file()):
        return "nothing to repair"
    base = f"/api/sessions/{s['session_id']}"
    review = app.http.get(base).json()
    expert = OUT / "edits" / f"{pid}.json"               # raw-JSON corrections only an expert user could make
    if review["revision"] > tried[-1]["revision"] and not expert.is_file():
        return "a repaired revision is waiting for build"
    # The app refuses a repair that changes an overall size, so do what it says: type the right size first.
    ir = review["interpretation"]["geometry_ir"]
    true = json.loads((PARTS / pid / "part.json").read_text(encoding="utf-8"))["size_mm"]
    keys = ("width_mm", "height_mm", "depth_mm")
    right = {k: round(v, 1) for k, v in zip(keys, true) if abs(ir[k] - v) > 0.3}   # 158.17 is a smooth-shape 158
    if expert.is_file():
        right.update(json.loads(expert.read_text(encoding="utf-8")))
        s.setdefault("expert_edits", []).append(right)
        expert.rename(expert.with_suffix(f".sent{len(s['requests'])}"))
    if right:
        code, review = app.post(base + "/revise", json={"geometry_ir": {**ir, **right}, "answers": {}})
        if code != 200:
            return "SIZE EDIT FAILED " + str(review)[:300]
        s.setdefault("size_edits", []).append(review["revision"])
        save(s)
    note = OUT / "feedback" / f"{pid}.txt"
    text = note.read_text(encoding="utf-8").strip() if note.is_file() else (
        "The model could not be built. Fix the reported CAD error and keep the design as described and answered.")

    def metrics(_):
        with sqlite3.connect(OUT / "app" / s["session_id"] / "review.sqlite") as c:
            row = c.execute("select metrics_json from ai_repair_attempts order by attempt_id desc limit 1").fetchone()
        return json.loads(row[0]) if row and row[0] else None
    code, data = app.paid(s, "repair", base + "/repair", metrics, json={
        "revision": review["revision"], "digest": review["digest"], "feedback": text[:2000], "allow_api": True})
    if note.is_file():
        note.rename(note.with_suffix(f".sent{len(s['requests'])}"))
    return "repaired proposal" if code == 200 else "FAILED " + str(data.get("detail"))[:200]


def score_one(job):
    pid, step, turns = job
    sys.path.insert(0, str(ROOT))
    from sketch_to_cad.reference_score import compare_files
    iou = lambda r: r["aligned"]["iou"] if r["aligned"]["boolean_ok"] else r["aligned"]["sampled_iou"]
    rows = [(compare_files(step, PARTS / pid / "reference.step", turn_z=t), t) for t in turns]
    best, turn = max(rows, key=lambda x: iou(x[0]))
    return pid, step, {"iou": round(iou(best), 4), "as_built_iou": round(iou(rows[0][0]), 4), "turn": turn,
                       "sampled": not best["aligned"]["boolean_ok"], "outer": best["outer_shape_iou"], "volume_ratio": round(best["volume_ratio"], 4),
                       "size": [round(v, 2) for v in best["candidate_size_mm"]], "true_size": [round(v, 2) for v in best["reference_size_mm"]]}


def score(ids):
    jobs = []
    for pid in ids:
        s = state(pid)
        style = json.loads((PARTS / pid / "part.json").read_text(encoding="utf-8"))["style"]
        for b in s.get("builds", []):
            if b["stage"] == "built" and "score" not in b:
                jobs.append((pid, str(OUT / "app" / s["session_id"] / b["run"] / "blank.step"), (0, 90, 180, 270) if style == "persp" else (0,)))
    with ProcessPoolExecutor(3) as pool:
        for pid, step, result in pool.map(score_one, jobs):
            s = state(pid)
            next(b for b in s["builds"] if b.get("run") == Path(step).parent.name)["score"] = result
            save(s)
            print(pid, result, flush=True)


def status(ids):
    for pid in ids:
        s = state(pid)
        b = (s.get("builds") or [{}])[-1]
        print(pid, "|".join(r["kind"] + ("" if r["http"] == 200 else "!") for r in s.get("requests", [])) or "-", b.get("stage", "-"),
              b.get("score", {}).get("iou", ""), sep="\t")
    print(f"spent about ${spent():.2f} of ${CAP_USD:.0f}")


if __name__ == "__main__":
    command, ids = sys.argv[1], sys.argv[2:] or sorted(p.name for p in (PARTS).iterdir())
    if command in ("score", "status"):
        globals()[command](ids)
    else:
        client = App()
        workers = {"describe": 4, "cad": 4, "repair": 4}.get(command, 1)     # one CAD worker per computer
        with ThreadPoolExecutor(workers) as pool:
            for pid, line in zip(ids, pool.map(lambda i: globals()[command](client, i), ids)):
                print(pid, line, flush=True)
        print(f"spent about ${spent():.2f} of ${CAP_USD:.0f}")
