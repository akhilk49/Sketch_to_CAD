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
from .ai_common import ProposalRejected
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
        geometry_changed = proposal.geometry_ir != geometry_ir
        proposal.assumptions = [a for a in proposal.assumptions if not a.item_id.startswith(CHANGE_PREFIX)
                                or pointer_value(proposal.geometry_ir, a.field_pointer) == pointer_value(geometry_ir, a.field_pointer)]
        proposal.geometry_ir = geometry_ir
        if replacement_assumptions is not None:
            proposal.assumptions = list(replacement_assumptions)
        if geometry_changed:  # saving answers alone is not a geometry correction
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


OVERALL = {"width_mm": "overall X width", "height_mm": "overall Y length", "depth_mm": "overall Z height"}
CENTRE = {"center_x_mm": "bounding-box centre X", "center_y_mm": "bounding-box centre Y"}
CHANGE_PREFIX = "repair_change_"  # review items the app adds for every value a repair changed


def _described_sizes(folder: Path) -> dict[str, str]:
    """Overall sizes the part description fixes: written on the drawing, measured on it, or typed by the user."""
    try:
        saved = json.loads((folder / "part_description.json").read_text(encoding="utf-8"))
        overall = saved["description"]["overall"]
        first = json.loads((folder.parent / "descriptions" / saved["description_id"] / "description.json")
                           .read_text(encoding="utf-8"))["revisions"][0]["description"]["overall"]
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {name: "its origin could not be read from the part description" for name in OVERALL}  # fail closed
    locked = {}
    for name in OVERALL:
        size = overall[name]
        if size["source"] == "dimensioned":
            locked[name] = "written on the drawing"
        elif size["source"] == "scaled":
            locked[name] = "measured on the drawing"
        elif size["value_mm"] != first[name]["value_mm"]:
            locked[name] = "typed by you in the part description"
    return locked


def locked_fields(connection, folder: Path) -> dict[str, str]:
    """What a repair must not change, with the reason (founder decision, 24 Dec 2026).

    Open to a repair: overall sizes Claude marked ESTIMATE, its bounding-box centre and its own shape checks.
    Locked: sizes from the drawing, and anything the user typed in any earlier revision."""
    interpretations = [json.loads(r[0])["interpretation"] for r in connection.execute("SELECT payload FROM revisions ORDER BY revision")]
    now = interpretations[-1]
    estimated = {a["field_pointer"].lstrip("/") for a in now["assumptions"] if a["text"].strip().upper().startswith("ESTIMATE")}
    locked = {name: "not marked as an estimate" for name in OVERALL if name not in estimated}
    locked.update(_described_sizes(folder))
    for before, after in zip(interpretations, interpretations[1:]):
        if not any(e["source"] == "user_correction" for e in after["evidence"]):
            continue  # only the user's own edits; a repair never adds this evidence
        for name in (*OVERALL, *CENTRE, "shape_checks"):
            if before["geometry_ir"].get(name) != after["geometry_ir"].get(name):
                locked[name] = "typed by you"
    return {name: why for name, why in locked.items() if now["geometry_ir"].get(name) is not None or name in CENTRE}


def shape_check_difference(old, new):
    """Describe a shape-check change using only numbers and our own field names."""
    if not isinstance(new, dict):
        return "the checks were replaced with an invalid value"
    notes = []
    if new.get("symmetry_x") != old.get("symmetry_x"):
        notes.append("X-symmetry requirement " + ("added" if new.get("symmetry_x") else "removed"))
    old_sections, new_sections = old.get("sections") or [], new.get("sections")
    if not isinstance(new_sections, list):
        notes.append("section list missing")
    elif len(new_sections) != len(old_sections):
        notes.append(f"{len(old_sections)} required sections became {len(new_sections)}")
    else:
        changed = [s.get("y_mm") for s, t in zip(old_sections, new_sections) if s != t]
        if changed:
            stations = ", ".join(f"Y={y:g}" if isinstance(y, (int, float)) else "?" for y in changed[:8])
            notes.append(f"{len(changed)} section size(s) changed at {stations}")
    return "; ".join(notes) or "check values changed"


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_repair(old: dict, new: dict, locked: dict[str, str]) -> None:
    """Refuse a repair that changes a locked value or removes a known size. Omitted checks keep the old ones."""
    for name, label in OVERALL.items():
        value = new.get(name)
        if old.get(name) is None or value == old[name]:
            continue
        shown = f"{value:g} mm" if _number(value) else "a missing/non-numeric value"
        if name in locked or not _number(value):
            raise ProposalRejected(f"the repair changed the confirmed {label} from {old[name]:g} mm to {shown}. "
                                   f"This size is locked ({locked.get(name, 'a known size cannot be removed')}). "
                                   "If it is wrong, type the right value yourself, save, then ask again.")
    for name, label in CENTRE.items():
        before, after = old.get(name) or 0, new.get(name) or 0
        if before != after and name in locked:
            raise ProposalRejected(f"the repair moved the confirmed {label} from {before:g} mm to {after:g} mm. "
                                   f"It is locked ({locked[name]}). Correct it yourself first if it is wrong.")
    if old.get("shape_checks") is not None:
        if new.get("shape_checks") is None:
            new["shape_checks"] = old["shape_checks"]
        elif new["shape_checks"] != old["shape_checks"] and "shape_checks" in locked:
            raise ProposalRejected("the repair changed the confirmed shape checks ("
                                   + shape_check_difference(old["shape_checks"], new["shape_checks"]) + "). "
                                   f"They are locked ({locked['shape_checks']}).")


def _checks_text(checks):
    parts = ["symmetric about X=0"] if checks.get("symmetry_x") else []
    for s in checks.get("sections") or []:
        parts.append(f"Y={s.get('y_mm')}: {s.get('width_mm')} wide x {s.get('height_mm')} high")
    return "; ".join(parts) or "none"


def repair_changes(old: dict, new: dict) -> list[ReviewItem]:
    """One review item per value the repair changed. Confirming needs every item accepted, so none passes unseen."""
    items = []
    for name, label in {**OVERALL, **CENTRE}.items():
        before, after = old.get(name), new.get(name)
        if name in CENTRE:
            before, after = before or 0, after or 0
        if before is not None and before != after:
            shown = f"{after:g} mm" if _number(after) else "no value"
            items.append(ReviewItem(item_id=CHANGE_PREFIX + name, field_pointer="/" + name,
                                    text=f"CHANGED BY THE REPAIR: {label} from {before:g} mm to {shown}."))
    a, b = old.get("shape_checks"), new.get("shape_checks")
    if a is not None and a != b:
        items.append(ReviewItem(item_id=CHANGE_PREFIX + "shape_checks", field_pointer="/shape_checks", text=(
            f"CHANGED BY THE REPAIR: shape checks ({shape_check_difference(a, b)}). "
            f"Before: {_checks_text(a)}. Now: {_checks_text(b if isinstance(b, dict) else {})}.")[:2000]))
    return items


def append_provider_revision(path: Path, expected_revision: int, expected_digest: str,
                            proposal: Interpretation) -> dict:
    """Append a complete AI repair, never reuse consent or overwrite history."""
    proposal = Interpretation.model_validate(proposal.model_dump())
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = _review(connection)
        if current["revision"] != expected_revision or current["digest"] != expected_digest:
            raise ValueError("Review changed during the AI request; repair was not applied. Review the latest version.")
        old_ir, new_ir = current["interpretation"]["geometry_ir"], proposal.geometry_ir
        if new_ir.get("schema_version") != "4":
            raise ValueError("AI repair must remain an experimental CAD script proposal.")
        check_repair(old_ir, new_ir, locked_fields(connection, path.resolve().parent))
        # Compare with what the user last confirmed (or first saw), so that a change in an unconfirmed
        # repair is still shown after the next one. The reply's own copies of these items are dropped.
        seen = connection.execute("SELECT max(revision) FROM decisions WHERE status='confirmed'").fetchone()[0] or 1
        baseline = json.loads(connection.execute("SELECT payload FROM revisions WHERE revision=?", (seen,)).fetchone()[0])
        proposal.assumptions = [a for a in proposal.assumptions if not a.item_id.startswith(CHANGE_PREFIX)]
        proposal.assumptions += repair_changes(baseline["interpretation"]["geometry_ir"], new_ir)
        proposal = Interpretation.model_validate(proposal.model_dump())
        source = read_drawing(Path(current["source_drawing"]["path"]))
        if source.sha256 != current["source_drawing"]["sha256"]:
            raise ValueError("Source drawing changed; repair was not applied.")
        # Right code with only a wrong check or estimate is a real repair: the value change is shown for acceptance.
        if (new_ir.get("code") == old_ir.get("code") and not repair_changes(old_ir, new_ir)
                and not proposal.questions):
            raise ValueError("The AI returned unchanged CAD code; no repair revision was created.")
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
