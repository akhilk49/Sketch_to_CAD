"""Regression of the founder's real failed mouse proposal, tested offline."""
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import cadquery as cq
import pytest
from fastapi.testclient import TestClient

from sketch_to_cad.engine import export_bundle
from sketch_to_cad.ir import parse_spec
from sketch_to_cad.interpretation import Interpretation, ReviewItem
from sketch_to_cad.gemini_script_provider import normalize_script_response, script_prompt, script_response_schema
from sketch_to_cad.review_workflow import create_session, revise_session, confirm_session, generate_session
from sketch_to_cad.script_validation import validate_script_shape
from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / f"examples/scripting/regressions/mouse_bounds_{name}_v4.json").read_text())


class Provider:
    def interpret(self, drawing):
        return Interpretation(provider="design:bounds_regression", summary="Offline saved-script regression fixture.",
                              geometry_ir=fixture("failure"), evidence=[], questions=[],
                              assumptions=[ReviewItem(item_id="original", text="Accept original test plan", field_pointer="/plan")])


def approve(path, review):
    return confirm_session(path, review["revision"], review["digest"],
                           [a["item_id"] for a in review["interpretation"]["assumptions"]])


def test_exact_original_mouse_is_rejected_with_actual_and_expected_bounds(tmp_path):
    with pytest.raises(ValueError) as error:
        export_bundle(parse_spec(json.dumps(fixture("failure"))), tmp_path / "bad")
    message = str(error.value)
    assert "X actual [-32." in message
    assert "Y actual [-59.8000, 59.8000], expected [-20.0000, 20.0000]" in message
    assert "expected [0.0000, 120.0000]" in message
    assert "geometry was not resized" in message
    assert list(tmp_path.iterdir()) == []


def test_prepared_smooth_correction_exports_without_relaxing_tolerance(tmp_path):
    spec = parse_spec(json.dumps(fixture("corrected")))
    report = export_bundle(spec, tmp_path / "corrected")
    assert spec.width_mm == 65 and spec.height_mm == 120 and spec.depth_mm == 40
    assert report["cad"]["bounds_tolerance_mm"] == .05
    assert report["cad"]["dimensions_mm"] == pytest.approx([65, 120, 40], abs=.01)
    assert report["step_round_trip"]["valid"]
    assert report["stl"]["closed_consistently_oriented"]
    assert "ruled=True" not in spec.code
    assert "includeCurrent=True" in spec.code
    assert 'origin=(0,y,0)' in spec.code
    assert "39.8" in spec.plan and "62 mm" in spec.plan


def test_corrected_revision_preserves_original_and_requires_new_assumption_acceptance(tmp_path):
    path = tmp_path / "session.sqlite"
    original = create_session(path, ROOT / "examples/drawings/computer_mouse_concept.png", Provider())
    approve(path, original)
    corrected = revise_session(path, fixture("corrected"), correction_note="Proposed curvature changes: crown 39.8 mm, shoulder 62 mm; correct axes and end positions.")
    assert corrected["revision"] == 2
    assert not corrected["generation_allowed"]
    assert corrected["interpretation"]["summary"].startswith("CORRECTED PROPOSAL")
    assert len(corrected["interpretation"]["assumptions"]) == 2
    with pytest.raises(ValueError, match="changed"): approve(path, original)
    with pytest.raises(ValueError, match="acceptance"):
        confirm_session(path, corrected["revision"], corrected["digest"], ["original"])
    with pytest.raises(ValueError, match="blocked"): generate_session(path, tmp_path / "unapproved")
    with sqlite3.connect(path) as connection:
        payload, digest = connection.execute("SELECT payload,digest FROM revisions WHERE revision=1").fetchone()
        assert digest == original["digest"]
        assert json.loads(payload)["interpretation"]["geometry_ir"] == fixture("failure")
        assert connection.execute("SELECT status FROM decisions WHERE revision=1").fetchone()[0] == "confirmed"


@pytest.mark.parametrize("note", ["", " " , "x"*1801, 123])
def test_invalid_correction_notes_do_not_append_revision(tmp_path, note):
    path = tmp_path / "session.sqlite"
    create_session(path, ROOT / "examples/drawings/computer_mouse_concept.png", Provider())
    with pytest.raises(ValueError): revise_session(path, fixture("corrected"), correction_note=note)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM revisions").fetchone()[0] == 1


def test_regular_wrong_axis_shape_still_rejected_and_message_explains_origin():
    spec = parse_spec(json.dumps(fixture("corrected")))
    shape = cq.Workplane("XY").box(65, 120, 40).val()
    with pytest.raises(ValueError, match=r"Z actual \[-20.0000, 20.0000\], expected \[0.0000, 40.0000\]"):
        validate_script_shape(shape, spec)


def test_prompt_and_schema_make_legacy_axis_names_explicit():
    assert "height_mm=Y_length, depth_mm=Z_height" in script_prompt()
    assert "includeCurrent=True" in script_prompt()
    assert 'origin=(0,y,0)' in script_prompt()
    properties = script_response_schema()["properties"]["geometry_ir"]["properties"]
    assert "Y length" in properties["height_mm"]["description"]
    assert "Z vertical height" in properties["depth_mm"]["description"]


def test_nested_question_pointer_normalizes_to_geometry_relative():
    raw = {"summary": "Fake test", "geometry_ir": {k:v for k,v in fixture("corrected").items()
            if k in {"width_mm", "height_mm", "depth_mm", "plan", "code"}},
           "assumptions": [], "evidence": [],
           "questions": [{"item_id":"depth", "text":"Clarify", "field_pointer":"/geometry_ir/depth_mm"}]}
    result = normalize_script_response(json.dumps(raw), "fake")
    assert result.questions[0].field_pointer == "/depth_mm"


def test_saved_review_and_image_can_be_reopened_without_api_request(tmp_path):
    session = "a"*32
    folder = tmp_path / session
    folder.mkdir()
    drawing = folder / "drawing.png"
    content = (ROOT / "examples/drawings/computer_mouse_concept.png").read_bytes()
    drawing.write_bytes(content)
    created = create_session(folder / "review.sqlite", drawing, Provider())
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        response = client.get(f"/api/sessions/{session}")
        assert response.status_code == 200
        assert response.json()["digest"] == created["digest"]
        assert client.get(f"/api/sessions/{session}/drawing").content == content
        assert client.get("/api/sessions/invalid/drawing").status_code == 404


def test_session_image_cannot_read_an_external_path(tmp_path):
    session = "b"*32
    folder = tmp_path / session
    folder.mkdir()
    create_session(folder / "review.sqlite", ROOT / "examples/drawings/computer_mouse_concept.png", Provider())
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        assert client.get(f"/api/sessions/{session}/drawing").status_code == 404


def test_second_saved_mouse_with_wheel_reproduces_reported_overshoot(tmp_path):
    data = json.loads((ROOT / "examples/scripting/regressions/mouse_wheel_bounds_failure_v4.json").read_text())
    with pytest.raises(ValueError) as error:
        export_bundle(parse_spec(json.dumps(data)), tmp_path / "bad_wheel")
    assert "X actual [-35.4154, 35.4154]" in str(error.value)
    assert "40.6444" in str(error.value)
    assert not (tmp_path / "bad_wheel").exists()


def test_corrected_wheel_mouse_passes_precise_step_and_mesh_checks(tmp_path):
    data = json.loads((ROOT / "examples/scripting/regressions/mouse_wheel_bounds_corrected_v4.json").read_text())
    spec = parse_spec(json.dumps(data))
    report = export_bundle(spec, tmp_path / "corrected_wheel")
    assert report["cad"]["dimensions_mm"] == pytest.approx([65,120,40], abs=.01)
    assert report["cad"]["bounds_tolerance_mm"] == .05
    assert report["cad"]["volume_integration_tolerance"] == 1e-10
    assert report["cad"]["volume_mm3"] == pytest.approx(report["step_round_trip"]["volume_mm3"], rel=1e-8)
    assert report["stl"]["closed_consistently_oriented"]
    assert ".union(wheel)" in spec.code
    assert "39.44" in spec.plan and "14 mm" in spec.plan


def test_correction_of_identically_saved_bad_code_needs_fresh_consent(tmp_path):
    class WheelProvider:
        def interpret(self, drawing):
            value = Provider().interpret(drawing)
            value.geometry_ir = json.loads((ROOT / "examples/scripting/regressions/mouse_wheel_bounds_failure_v4.json").read_text())
            return value
    path = tmp_path / "wheel.sqlite"
    first = create_session(path, ROOT / "examples/drawings/computer_mouse_concept.png", WheelProvider())
    second = revise_session(path, first["interpretation"]["geometry_ir"])
    approve(path, second)
    data = json.loads((ROOT / "examples/scripting/regressions/mouse_wheel_bounds_corrected_v4.json").read_text())
    third = revise_session(path, data, correction_note="Proposed spline/section repair retaining wheel; review all changed geometry.")
    assert third["revision"] == 3 and not third["generation_allowed"]
    assert third["interpretation"]["geometry_ir"]["code"] != second["interpretation"]["geometry_ir"]["code"]
    with pytest.raises(ValueError, match="changed"): approve(path, second)
    with pytest.raises(ValueError, match="blocked"): generate_session(path, tmp_path / "unapproved_wheel")


def test_prompt_states_orientation_construction_and_check_placement_rules():
    from sketch_to_cad.gemini_repair import GeminiRepairProvider
    prompt = script_prompt()
    assert "front MUST be at +Y" in prompt and "scroll wheel and buttons" in prompt
    assert "for y, w, h in rows" in prompt and "len() is not available" in prompt
    assert "cq.Edge.makeEllipse" in prompt and "overshoots" in prompt
    assert "measure the FINAL solid" in prompt and "outside every feature's Y extent" in prompt
    for leaked in ("65", "120", "8 x 22", "22 mm"):
        assert leaked not in prompt  # no mouse dimensions are injected
    repair = GeminiRepairProvider.request_prompt(SimpleNamespace(context={}))
    assert "move or resize the FEATURE" in repair and "never alter the checks" in repair


def test_prompt_loop_example_is_valid_in_the_restricted_language():
    from sketch_to_cad.script_language import Interpreter, validate_script
    source = ("rows = [(1.0, 2.0), (3.0, 4.0)]\ntotal = 0.0\nfor i in range(2):\n    row = rows[i]\n"
              "    total = total + row[0]\nresult = cq.Workplane('XY').box(total, 1, 1)\n")
    validate_script(source)
    Interpreter().run(source)
    with pytest.raises(ValueError):
        validate_script(source.replace("for i in range(2):\n    row = rows[i]\n", "for a, b in rows:\n    row = (a, b)\n"))
    with pytest.raises(ValueError):
        Interpreter().run(source.replace("range(2)", "range(len(rows))"))


def test_prompt_half_ellipse_recipe_hits_exact_section_extents():
    import cadquery as cq
    from sketch_to_cad.script_language import Interpreter
    source = ("e1 = cq.Edge.makeEllipse(20.0, 15.0, cq.Vector(0.0, 5.0, 0.0), cq.Vector(0.0, -1.0, 0.0), "
              "cq.Vector(1.0, 0.0, 0.0), 0.0, 180.0)\n"
              "e2 = cq.Edge.makeLine(cq.Vector(-20.0, 5.0, 0.0), cq.Vector(20.0, 5.0, 0.0))\n"
              "result = cq.Workplane('XY').add(cq.Face.makeFromWires(cq.Wire.assembleEdges([e1, e2])))\n")
    face = Interpreter().run(source)
    box = (face.val() if hasattr(face, "val") else face).BoundingBox()
    assert (box.xmin, box.xmax, box.zmin, box.zmax) == pytest.approx((-20, 20, 0, 15), abs=1e-6)
