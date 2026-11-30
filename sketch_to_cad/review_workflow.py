"""Local interpretation → revision → explicit confirmation → verified CAD export."""

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile

from pydantic import ValidationError

from .interpretation import Evidence, Interpretation, InterpretationProvider, MockProvider, ReviewItem, read_drawing
from .ir import ordered_features, parse_spec

MAX_JSON_BYTES = 1_000_000


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def read_json(path: Path):
    if path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("Review/correction JSON exceeds 1 MB.")
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def connect(path: Path):
    if not path.is_file():
        raise ValueError("Session does not exist. Run interpret first.")
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def pointer_value(data, pointer):
    try:
        for token in pointer.lstrip("/").split("/"):
            token = token.replace("~1", "/").replace("~0", "~")
            data = data[int(token)] if isinstance(data, list) else data[token]
        return data
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def create_session(path: Path, drawing: Path, provider: InterpretationProvider) -> dict:
    source = read_drawing(drawing)
    proposal = provider.interpret(source)
    # Validate the provider contract, never accept provider-supplied approval.
    proposal = Interpretation.model_validate(proposal.model_dump())
    payload = {"interpretation": proposal.model_dump(mode="json"), "answers": {}}
    canonical(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.open("xb").close()  # Never replace an existing review session.
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            CREATE TABLE source (path TEXT NOT NULL, sha256 TEXT NOT NULL);
            CREATE TABLE revisions (revision INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL);
            CREATE TABLE decisions (revision INTEGER PRIMARY KEY, digest TEXT NOT NULL,
                                    status TEXT NOT NULL, recorded_at TEXT NOT NULL, assumptions TEXT NOT NULL);
            CREATE TABLE generations (revision INTEGER NOT NULL, output TEXT NOT NULL, recorded_at TEXT NOT NULL);
        """)
        connection.execute("INSERT INTO source VALUES (?, ?)", (str(source.path), source.sha256))
        connection.execute("INSERT INTO revisions VALUES (1, ?, ?)", (canonical(payload), digest(payload)))
        metrics=getattr(provider,'last_request_metrics',None)
        if metrics is not None:
            connection.execute('CREATE TABLE IF NOT EXISTS inference_metrics (revision INTEGER, metrics_json TEXT)')
            connection.execute('INSERT INTO inference_metrics VALUES (?,?)',(1,canonical(metrics)))
    return review_session(path)


def _load(connection):
    source = connection.execute("SELECT * FROM source").fetchone()
    revision = connection.execute("SELECT * FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
    payload = json.loads(revision["payload"])
    if digest(payload) != revision["digest"]:
        raise ValueError("Session revision integrity check failed.")
    proposal = Interpretation.model_validate(payload["interpretation"])
    return source, revision, payload, proposal


def _review(connection) -> dict:
    source, revision, payload, proposal = _load(connection)
    blockers = []
    try:
        if read_drawing(Path(source["path"])).sha256 != source["sha256"]:
            blockers.append("Source drawing changed; create a new interpretation session.")
    except (ValueError, OSError) as error:
        blockers.append(f"Source drawing unavailable/invalid: {error}")
    spec = None
    try:
        spec = parse_spec(canonical(proposal.geometry_ir))
    except ValidationError as error:
        for item in error.errors()[:10]:
            location = item["loc"][1:] if item["loc"] and str(item["loc"][0]) in {"1", "2", "3", "4"} else item["loc"]
            field = "/".join(str(part) for part in location) or "root"
            blockers.append(f"Geometry IR {field}: {item['msg']}")
    except ValueError as error:
        blockers.append(f"Geometry IR validation: {error}")
    for question in proposal.questions:
        if not payload["answers"].get(question.item_id) or pointer_value(proposal.geometry_ir, question.field_pointer) is None:
            blockers.append(f"Unresolved question {question.item_id}: {question.text}")
    decision = connection.execute("SELECT * FROM decisions WHERE revision=?", (revision["revision"],)).fetchone()
    expected_assumptions = [item.item_id for item in proposal.assumptions]
    confirmed = bool(decision and decision["status"] == "confirmed"
                     and decision["digest"] == revision["digest"]
                     and json.loads(decision["assumptions"]) == expected_assumptions and not blockers)
    return {"revision": revision["revision"], "digest": revision["digest"],
            "source_drawing": dict(source), "interpretation": proposal.model_dump(mode="json"),
            "answers": payload["answers"], "blockers": blockers,
            "status": "confirmed" if confirmed else (decision["status"] if decision and decision["status"] == "rejected" else "needs_review"),
            "ready_for_confirmation": not blockers, "generation_allowed": confirmed,
            "ordered_features": [f.model_dump(mode="json") for f in ordered_features(spec)] if spec else []}


def review_session(path: Path) -> dict:
    with connect(path) as connection:
        return _review(connection)


def revise_session(path: Path, geometry_ir: dict, answers: dict[str, str] | None = None,
                   *, correction_note: str | None = None,
                   replacement_assumptions: list[ReviewItem] | None = None) -> dict:
    # Corrections may still be incomplete; record them for review, never build.
    if not isinstance(geometry_ir, dict):
        raise ValueError("Corrected Geometry IR must be a JSON object.")
    answers = {} if answers is None else answers
    if not isinstance(answers, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not v.strip() or len(v) > 2000 for k, v in answers.items()):
        raise ValueError("Answers must map question IDs to nonempty text, at most 2000 characters each.")
    canonical(geometry_ir)
    if correction_note is not None and (not isinstance(correction_note, str) or not correction_note.strip() or len(correction_note) > 1800):
        raise ValueError("Correction note must be nonempty text, at most 1800 characters.")
    if replacement_assumptions is not None:
        if not isinstance(replacement_assumptions, list):
            raise ValueError("Replacement assumptions must be a list of review items.")
        replacement_assumptions = [ReviewItem.model_validate(a) for a in replacement_assumptions]
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _, revision, payload, proposal = _load(connection)
        questions = {q.item_id: q for q in proposal.questions}
        if set(answers) - set(questions):
            raise ValueError("Answers contain unknown question IDs.")
        retained_answers = {key: value for key, value in payload["answers"].items()
                            if pointer_value(proposal.geometry_ir, questions[key].field_pointer)
                            == pointer_value(geometry_ir, questions[key].field_pointer)}
        retained_answers.update(answers)
        proposal.geometry_ir = geometry_ir
        if replacement_assumptions is not None:
            proposal.assumptions = list(replacement_assumptions)
        proposal.evidence = [e for e in proposal.evidence if e.source != "user_correction"] + [
            Evidence(field_pointer="/", source="user_correction", description="User supplied corrected Geometry IR; this revision requires new review and confirmation.")]
        if correction_note is not None:
            proposal.summary = "CORRECTED PROPOSAL: " + correction_note
            proposal.assumptions.append(ReviewItem(
                item_id=f"correction_revision_{revision['revision']+1}",
                field_pointer="/plan", text=correction_note))
        proposal = Interpretation.model_validate(proposal.model_dump())
        new_payload = {"interpretation": proposal.model_dump(mode="json"), "answers": retained_answers}
        connection.execute("INSERT INTO revisions VALUES (?, ?, ?)",
                           (revision["revision"]+1, canonical(new_payload), digest(new_payload)))
    return review_session(path)


def confirm_session(path: Path, expected_revision: int, expected_digest: str, accepted_assumptions: list[str]) -> dict:
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        review = _review(connection)
        if review["revision"] != expected_revision or review["digest"] != expected_digest:
            raise ValueError("Proposal changed since review. Review the latest revision before confirming.")
        if review["blockers"]:
            raise ValueError("Confirmation blocked: " + "\n".join(review["blockers"]))
        if accepted_assumptions != [a["item_id"] for a in review["interpretation"]["assumptions"]]:
            raise ValueError("Explicit acceptance of every listed assumption is required.")
        connection.execute("INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?)",
                           (expected_revision, expected_digest, "confirmed", datetime.now(timezone.utc).isoformat(), canonical(accepted_assumptions)))
    return review_session(path)


def reject_session(path: Path) -> dict:
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        review = _review(connection)
        connection.execute("INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?)",
                           (review["revision"], review["digest"], "rejected", datetime.now(timezone.utc).isoformat(), "[]"))
    return review_session(path)


def generate_session(path: Path, output: Path) -> dict:
    attempt = {}
    try:
        return _generate_session(path, output, attempt)
    except (ValueError, RuntimeError, OSError) as error:
        if attempt:
            # Persist only errors from an actual confirmed CAD invocation, after
            # the generation transaction has rolled back and released its lock.
            with connect(path) as connection:
                connection.execute("CREATE TABLE IF NOT EXISTS cad_failures (revision INTEGER, digest TEXT, error TEXT, recorded_at TEXT)")
                connection.execute("INSERT INTO cad_failures VALUES (?,?,?,?)", (
                    attempt["revision"], attempt["digest"], str(error)[:2500], datetime.now(timezone.utc).isoformat()))
        raise


def _generate_session(path: Path, output: Path, attempt: dict) -> dict:
    output = output.resolve()
    with connect(path) as connection:
        # Lock session edits until the exact confirmed revision has been exported.
        connection.execute("BEGIN IMMEDIATE")
        review = _review(connection)
        if not review["generation_allowed"]:
            raise ValueError("Generation blocked: review, resolve blockers and explicitly confirm the latest revision first.")
        if output.exists():
            raise FileExistsError(f"Output already exists: {output}")
        spec = parse_spec(canonical(review["interpretation"]["geometry_ir"]))
        attempt.update(revision=review["revision"], digest=review["digest"])
        # Import/call geometry engine only after all confirmation checks pass.
        from .engine import export_bundle
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".review-", dir=output.parent) as temporary:
            staging = Path(temporary) / "bundle"
            report = export_bundle(spec, staging)
            receipt = {"revision": review["revision"], "proposal_digest": review["digest"],
                       "source_drawing": review["source_drawing"],
                       "interpretation": review["interpretation"], "answers": review["answers"],
                       "decision": dict(connection.execute("SELECT * FROM decisions WHERE revision=?", (review["revision"],)).fetchone())}
            (staging / "review_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            staging.rename(output)
        connection.execute("INSERT INTO generations VALUES (?, ?, ?)",
                           (review["revision"], str(output), datetime.now(timezone.utc).isoformat()))
    return report


def append_provider_revision(path: Path, expected_revision: int, expected_digest: str,
                            proposal: Interpretation) -> dict:
    """Append a complete AI repair, never reuse consent or overwrite history."""
    proposal = Interpretation.model_validate(proposal.model_dump())
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = _review(connection)
        if current["revision"] != expected_revision or current["digest"] != expected_digest:
            raise ValueError("Review changed during the Gemini request; repair was not applied. Review the latest version.")
        old_ir, new_ir = current["interpretation"]["geometry_ir"], proposal.geometry_ir
        if new_ir.get("schema_version") != "4":
            raise ValueError("AI repair must remain an experimental CAD script proposal.")
        for name in ("width_mm","height_mm","depth_mm"):
            if old_ir.get(name) is not None and new_ir.get(name)!=old_ir[name]:
                raise ValueError("AI repair changed a required overall dimension; no revision applied.")
        if old_ir.get("shape_checks") is not None:
            if new_ir.get("shape_checks") not in (None,old_ir["shape_checks"]):
                raise ValueError("AI repair changed required shape checks; no revision applied.")
            new_ir["shape_checks"]=old_ir["shape_checks"]
        source = read_drawing(Path(current["source_drawing"]["path"]))
        if source.sha256 != current["source_drawing"]["sha256"]:
            raise ValueError("Source drawing changed; repair was not applied.")
        if (proposal.geometry_ir.get("code") == current["interpretation"]["geometry_ir"].get("code")
                and not proposal.questions):
            raise ValueError("Gemini returned unchanged CAD code; no repair revision was created.")
        payload = {"interpretation":proposal.model_dump(mode="json"), "answers":{}}
        connection.execute("INSERT INTO revisions VALUES (?,?,?)", (expected_revision+1,canonical(payload),digest(payload)))
    return review_session(path)


def render_review(review: dict) -> str:
    p = review["interpretation"]
    label = "MOCK INTERPRETATION - NO PIXEL ANALYSIS OR AI CALLS" if p["provider"].startswith("mock:") else "AI DRAWING INTERPRETATION - HUMAN REVIEW REQUIRED"
    if p["provider"].startswith("design:"):
        label = "DESIGN PROPOSAL - NO PIXEL ANALYSIS OR AI CALLS"
    lines = [label, p["summary"],
             f"Drawing: {review['source_drawing']['path']}",
             f"Revision {review['revision']} | {review['status']} | digest {review['digest']}",
             "Proposed geometry (mm; X=width, Y=height, Z=depth; XY centered, Z positive):",
             json.dumps(p["geometry_ir"], indent=2), "Evidence:"]
    lines += [f"- {e['field_pointer']}: {e['description']} [{e['source']}]" for e in p["evidence"]]
    lines += ["Assumptions requiring acceptance:"] + [f"- {a['item_id']}: {a['text']}" for a in p["assumptions"]]
    lines += ["Questions:"] + [f"- {q['item_id']}: {q['text']} | answer: {review['answers'].get(q['item_id'], 'UNRESOLVED')}" for q in p["questions"]]
    lines += ["Blockers:"] + (review["blockers"] or ["None. Explicit confirmation still required before generation." if not review["generation_allowed"] else "None."])
    lines += [f"Generation allowed: {review['generation_allowed']}"]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local mock interpretation and user review workflow. No AI or pixel analysis.")
    commands = parser.add_subparsers(dest="command", required=True)
    interpret = commands.add_parser("interpret")
    interpret.add_argument("--drawing", type=Path, required=True)
    interpret.add_argument("--preset", choices=["enclosure", "missing_depth"], default="enclosure")
    for name, command in [("interpret", interpret)] + [(n, commands.add_parser(n)) for n in ("review", "revise", "confirm", "reject", "generate")]:
        command.add_argument("--session", type=Path, required=True)
        if name == "revise":
            command.add_argument("--ir", type=Path, required=True)
            command.add_argument("--answers", type=Path)
        if name == "review":
            command.add_argument("--save-ir", type=Path)
        if name == "generate":
            command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "interpret":
            review = create_session(args.session, args.drawing, MockProvider(args.preset))
        elif args.command == "revise":
            review = revise_session(args.session, read_json(args.ir), read_json(args.answers) if args.answers else {})
        elif args.command == "reject":
            review = reject_session(args.session)
        elif args.command == "generate":
            generate_session(args.session, args.output)
            print(f"PASS: confirmed revision generated and STEP/STL validated. Files: {args.output.resolve()}")
            return 0
        else:
            review = review_session(args.session)
            if args.command == "review" and args.save_ir:
                with args.save_ir.open("x", encoding="utf-8") as file:
                    json.dump(review["interpretation"]["geometry_ir"], file, indent=2)
            if args.command == "confirm":
                print(render_review(review))
                if review["blockers"]:
                    raise ValueError("Resolve the listed blockers before confirmation.")
                phrase = f"CONFIRM {review['revision']} {review['digest'][:12]}"
                entered = input(f"Accept this exact geometry and ALL listed assumptions? Type {phrase}: ")
                if entered.strip() != phrase:
                    print("Not confirmed. No geometry generated.")
                    return 1
                confirm_session(args.session, review["revision"], review["digest"],
                                [a["item_id"] for a in review["interpretation"]["assumptions"]])
                print("Confirmed. Geometry has not been generated; run generate when ready.")
                return 0
        print(render_review(review))
        return 0
    except (OSError, ValueError, sqlite3.Error, EOFError) as error:
        print(f"Workflow failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
