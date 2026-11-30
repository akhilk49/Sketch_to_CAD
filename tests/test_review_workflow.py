import json
from pathlib import Path
import sqlite3

import pytest
from pydantic import ValidationError

from sketch_to_cad.interpretation import Interpretation, MockProvider, read_drawing
from sketch_to_cad.review_workflow import (confirm_session, create_session, generate_session,
                                          main, reject_session, render_review, review_session,
                                          revise_session)


@pytest.fixture
def drawing(tmp_path):
    # Opaque PNG signature fixture: the mock never decodes or interprets pixels.
    path = tmp_path / "drawing.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\nmock source identity fixture")
    return path


@pytest.fixture
def session(tmp_path, drawing):
    path = tmp_path / "review.sqlite"
    create_session(path, drawing, MockProvider())
    return path


def approve(path):
    review = review_session(path)
    return confirm_session(path, review["revision"], review["digest"],
                           [a["item_id"] for a in review["interpretation"]["assumptions"]])


def fail_if_engine_called(*args, **kwargs):
    pytest.fail("CAD engine was called before valid explicit confirmation")


def test_mock_produces_review_without_calling_cad(session, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.engine.export_bundle", fail_if_engine_called)
    review = review_session(session)
    assert review["status"] == "needs_review"
    assert review["ready_for_confirmation"]
    assert not review["generation_allowed"]
    assert len(review["ordered_features"]) == 5
    rendered = render_review(review)
    assert "NO PIXEL ANALYSIS" in rendered
    assert "Assumptions requiring acceptance" in rendered
    assert "mock_fixture" in rendered
    assert "depth_mm" in rendered


@pytest.mark.parametrize("state", ["unconfirmed", "rejected", "changed", "invalid"])
def test_generation_blocked_without_current_valid_consent(session, tmp_path, monkeypatch, state):
    if state == "rejected":
        approve(session)
        reject_session(session)
    elif state in {"changed", "invalid"}:
        approve(session)
        ir = review_session(session)["interpretation"]["geometry_ir"]
        ir["depth_mm"] = 20 if state == "changed" else -1
        revise_session(session, ir)
    monkeypatch.setattr("sketch_to_cad.engine.export_bundle", fail_if_engine_called)
    output = tmp_path / "not_generated"
    with pytest.raises(ValueError, match="Generation blocked"):
        generate_session(session, output)
    assert not output.exists()


def test_confirmation_is_separate_from_generation(session, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.engine.export_bundle", fail_if_engine_called)
    assert approve(session)["generation_allowed"]


def test_confirm_requires_assumption_acceptance_and_exact_revision(session):
    review = review_session(session)
    with pytest.raises(ValueError, match="assumption"):
        confirm_session(session, 1, review["digest"], [])
    with pytest.raises(ValueError, match="changed"):
        confirm_session(session, 1, "stale", ["axes", "recess_corners"])
    ir = review["interpretation"]["geometry_ir"]
    ir["depth_mm"] = 20
    revised = revise_session(session, ir)
    with pytest.raises(ValueError, match="changed"):
        confirm_session(session, review["revision"], review["digest"], ["axes", "recess_corners"])
    assert revised["revision"] == 2 and not revised["generation_allowed"]
    with sqlite3.connect(session) as connection:
        assert connection.execute("SELECT COUNT(*) FROM revisions").fetchone()[0] == 2


def test_missing_information_needs_both_answer_and_valid_ir(tmp_path, drawing):
    path = tmp_path / "incomplete.sqlite"
    review = create_session(path, drawing, MockProvider("missing_depth"))
    assert any("base_depth" in b for b in review["blockers"])
    with pytest.raises(ValueError, match="Confirmation blocked"):
        approve(path)
    ir = review["interpretation"]["geometry_ir"]
    ir["depth_mm"] = 25
    assert not revise_session(path, ir)["ready_for_confirmation"]  # unanswered ambiguity
    assert revise_session(path, ir, {"base_depth": "User specifies 25 mm"})["ready_for_confirmation"]
    assert approve(path)["generation_allowed"]
    ir["depth_mm"] = 20
    changed = revise_session(path, ir)
    assert "base_depth" not in changed["answers"]  # changed answer field needs resolution again
    assert not changed["generation_allowed"]


def test_answer_does_not_fix_invalid_geometry(tmp_path, drawing):
    path = tmp_path / "incomplete.sqlite"
    review = create_session(path, drawing, MockProvider("missing_depth"))
    review = revise_session(path, review["interpretation"]["geometry_ir"], {"base_depth": "25 mm"})
    assert not review["ready_for_confirmation"]
    with pytest.raises(ValueError, match="Confirmation blocked"):
        approve(path)


@pytest.mark.parametrize("answers", [{"unknown": "25"}, {"base_depth": ""}, {"base_depth": 25}, []])
def test_invalid_answers_rejected(session, answers):
    with pytest.raises(ValueError):
        revise_session(session, review_session(session)["interpretation"]["geometry_ir"], answers)
    assert review_session(session)["revision"] == 1


@pytest.mark.parametrize("field,value", [("depth_mm", 0), ("units", "inch"), ("schema_version", "unknown"), ("python", "print('untrusted')")])
def test_unsupported_or_invalid_corrections_never_confirmed(session, field, value):
    ir = review_session(session)["interpretation"]["geometry_ir"]
    ir[field] = value
    review = revise_session(session, ir)
    assert review["blockers"]
    with pytest.raises(ValueError, match="Confirmation blocked"):
        approve(session)


def test_corrections_revalidated_for_collisions(session):
    ir = review_session(session)["interpretation"]["geometry_ir"]
    ir["features"][0].update(x_mm=0, y_mm=0)
    assert not revise_session(session, ir)["ready_for_confirmation"]


@pytest.mark.parametrize("change", ["modified", "missing"])
def test_source_change_invalidates_generation(session, drawing, tmp_path, monkeypatch, change):
    approve(session)
    if change == "missing":
        drawing.unlink()
    else:
        drawing.write_bytes(drawing.read_bytes() + b"edited")
    monkeypatch.setattr("sketch_to_cad.engine.export_bundle", fail_if_engine_called)
    assert not review_session(session)["generation_allowed"]
    with pytest.raises(ValueError, match="Generation blocked"):
        generate_session(session, tmp_path / "blocked")


def test_confirmed_end_to_end_export_and_receipt(session, tmp_path):
    ir = review_session(session)["interpretation"]["geometry_ir"]
    ir["depth_mm"] = 20
    revise_session(session, ir)
    review = approve(session)
    output = tmp_path / "confirmed_model"
    result = generate_session(session, output)
    assert result["status"] == "passed"
    assert result["cad"]["dimensions_mm"] == pytest.approx([100, 60, 20], abs=1e-6)
    receipt = json.loads((output / "review_receipt.json").read_text())
    assert receipt["revision"] == 2
    assert receipt["proposal_digest"] == review["digest"]
    assert receipt["decision"]["status"] == "confirmed"
    assert receipt["source_drawing"] == review["source_drawing"]
    assert json.loads((output / "input.json").read_text()) == ir
    before = (output / "blank.step").read_bytes()
    with pytest.raises(FileExistsError):
        generate_session(session, output)
    assert (output / "blank.step").read_bytes() == before


def test_failed_cad_export_does_not_publish_bundle(session, tmp_path, monkeypatch):
    approve(session)
    def fail(*args):
        raise ValueError("simulated geometry failure")
    monkeypatch.setattr("sketch_to_cad.engine.export_bundle", fail)
    with pytest.raises(ValueError, match="simulated"):
        generate_session(session, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()
    assert not list(tmp_path.glob(".review-*"))


def test_invalid_source_and_missing_session(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="signature"):
        read_drawing(bad)
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"data")
    with pytest.raises(ValueError, match="PNG/JPG"):
        read_drawing(bad)
    with pytest.raises(ValueError, match="does not exist"):
        review_session(tmp_path / "nonexistent.sqlite")


def test_session_is_preserved_and_provider_cannot_include_approval(session, drawing):
    before = session.read_bytes()
    with pytest.raises(FileExistsError):
        create_session(session, drawing, MockProvider())
    assert session.read_bytes() == before
    data = MockProvider().interpret(read_drawing(drawing)).model_dump()
    data["approved"] = True
    with pytest.raises(ValidationError, match="extra_forbidden"):
        Interpretation.model_validate(data)


def test_tampered_revision_detected(session):
    with sqlite3.connect(session) as connection:
        connection.execute("UPDATE revisions SET payload='{}'")
    with pytest.raises(ValueError, match="integrity"):
        review_session(session)


@pytest.mark.parametrize("entered", ["yes", "", "CONFIRM 999 wrong"])
def test_cli_requires_exact_confirmation(session, monkeypatch, capsys, entered):
    monkeypatch.setattr("sys.argv", ["review_workflow", "confirm", "--session", str(session)])
    monkeypatch.setattr("builtins.input", lambda _: entered)
    assert main() == 1
    assert "Not confirmed" in capsys.readouterr().out
    assert not review_session(session)["generation_allowed"]


def test_cli_confirmation_and_review_save(session, tmp_path, monkeypatch, capsys):
    review = review_session(session)
    monkeypatch.setattr("sys.argv", ["review_workflow", "confirm", "--session", str(session)])
    monkeypatch.setattr("builtins.input", lambda _: f"CONFIRM 1 {review['digest'][:12]}")
    assert main() == 0
    assert "has not been generated" in capsys.readouterr().out
    assert review_session(session)["generation_allowed"]
    path = tmp_path / "editable_ir.json"
    monkeypatch.setattr("sys.argv", ["review_workflow", "review", "--session", str(session), "--save-ir", str(path)])
    assert main() == 0
    assert json.loads(path.read_text()) == review["interpretation"]["geometry_ir"]
    assert main() == 1  # never overwrite an editable copy


def test_edit_during_confirmation_prompt_requires_new_review(session, monkeypatch, capsys):
    review = review_session(session)
    def edit_before_answer(_):
        ir = review["interpretation"]["geometry_ir"]
        ir["depth_mm"] = 20
        revise_session(session, ir)
        return f"CONFIRM 1 {review['digest'][:12]}"
    monkeypatch.setattr("sys.argv", ["review_workflow", "confirm", "--session", str(session)])
    monkeypatch.setattr("builtins.input", edit_before_answer)
    assert main() == 1
    assert "changed since review" in capsys.readouterr().out
    assert not review_session(session)["generation_allowed"]


def test_identical_revision_still_needs_fresh_confirmation(session):
    approve(session)
    ir = review_session(session)["interpretation"]["geometry_ir"]
    revised = revise_session(session, ir)
    assert revised["revision"] == 2
    assert not revised["generation_allowed"]


def test_drawing_and_correction_file_resource_limits(tmp_path, session):
    from sketch_to_cad.review_workflow import read_json
    image = tmp_path / "large.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x"*(10*1024*1024))
    with pytest.raises(ValueError, match="10 MiB"):
        read_drawing(image)
    correction = tmp_path / "large.json"
    correction.write_bytes(b"x"*1_000_001)
    with pytest.raises(ValueError, match="1 MB"):
        read_json(correction)
