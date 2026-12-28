"""Regression of the founder's real failed mouse proposal, tested offline."""
import math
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
from sketch_to_cad.script_prompt import normalize_script_response, script_prompt, script_response_schema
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
    from sketch_to_cad.claude_provider import ClaudeRepairProvider
    prompt = script_prompt()
    assert "FRONT end MUST" in prompt and "be at +Y" in prompt and "scroll wheel and buttons" in prompt
    # Labelled orthographic views use drafting directions (rough-benchmark orientation losses, 3 Dec 2026).
    assert "FRONT is\nseen from -Y" in prompt and "TOP is seen\nfrom +Z" in prompt and "RIGHT SIDE is seen from\n+X" in prompt
    assert "never swap X and Y" in prompt and "Never mirror or\nrotate a view" in prompt
    assert "for y, w, h in rows" in prompt and "len() is not available" in prompt
    assert "cq.Edge.makeEllipse" in prompt and "overshoots" in prompt
    assert "measure the FINAL solid" in prompt and "outside every feature's Y extent" in prompt
    for leaked in ("65", "120", "8 x 22", "22 mm"):
        assert leaked not in prompt  # no mouse dimensions are injected
    repair = ClaudeRepairProvider.request_prompt(SimpleNamespace(context={}))
    assert "move or resize the FEATURE" in repair and "Never drop or change a check only to get past an error" in repair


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


def test_unknown_keyword_names_block_before_confirmation():
    from sketch_to_cad.script_language import validate_script
    bad = [
        ("e = cq.Edge.makeEllipse(5.0, 3.0, center=cq.Vector(0, 0, 0))\nresult = cq.Workplane('XY').box(1, 1, 1)\n",
         "makeEllipse() has no keyword argument 'center'. Valid keywords: x_radius, y_radius, pnt, dir, xdir"),
        ("result = cq.Workplane('XY').circle(11.0).extrude(8.0, centered=True)\n",
         ".extrude() has no keyword argument 'centered'"),
        ("result = cq.Solid.makeLoft([], smooth=True)\n", "makeLoft() has no keyword argument 'smooth'"),
    ]
    for source, message in bad:
        with pytest.raises(ValueError, match=message.replace("(", r"\(").replace(")", r"\)").replace(".", r"\.")):
            validate_script(source)


def test_valid_keywords_and_overloaded_calls_are_still_accepted():
    from sketch_to_cad.script_language import validate_script
    for source in [
        "result = cq.Workplane('XZ', origin=(0, 1, 0)).moveTo(0, 0).spline([(1.0, 2.0), (3.0, 0.0)], "
        "tangents=[(0.0, 1.0), (0.0, -1.0)], includeCurrent=True).close().extrude(4.0, both=True)\n",
        "e = cq.Edge.makeEllipse(5.0, 3.0, pnt=cq.Vector(0, 0, 0), dir=cq.Vector(0, -1, 0), "
        "xdir=cq.Vector(1, 0, 0), angle1=0.0, angle2=180.0)\nresult = cq.Solid.makeLoft([cq.Wire.assembleEdges([e])], ruled=True)\n",
        "result = cq.Workplane('XY').sketch().rect(4.0, 2.0, angle=0.0).finalize().extrude(1.0)\n",
        "result = cq.Workplane('XY').box(4, 4, 4).edges('|Z').fillet(radius=0.5)\n",
    ]:
        validate_script(source)


def test_saved_founder_style_script_with_guessed_names_now_shows_a_blocker(tmp_path):
    from sketch_to_cad.review_workflow import create_session, review_session
    code = ("stations = [[-10.0, 5.0, 3.0], [10.0, 5.0, 3.0]]\nwires = []\nfor i in range(2):\n    st = stations[i]\n"
            "    e1 = cq.Edge.makeEllipse(st[1], st[2], center=cq.Vector(0, st[0], 0), normal=cq.Vector(0, -1, 0), "
            "xDir=cq.Vector(1, 0, 0), angle1=0.0, angle2=180.0)\n"
            "    e2 = cq.Edge.makeLine(cq.Vector(-st[1], st[0], 0), cq.Vector(st[1], st[0], 0))\n"
            "    wires.append(cq.Wire.assembleEdges([e1, e2]))\nresult = cq.Solid.makeLoft(wires)\n")

    class Provider:
        def interpret(self, drawing):
            raw = {"summary": "SIMULATED", "geometry_ir": {"width_mm": 10, "height_mm": 20, "depth_mm": 3,
                                                          "plan": "test", "code": code},
                   "evidence": [], "assumptions": [], "questions": []}
            return normalize_script_response(json.dumps(raw), "SIMULATED")

    drawing = tmp_path / "drawing.png"
    drawing.write_bytes((Path(__file__).resolve().parents[1] / "examples/drawings/computer_mouse_concept.png").read_bytes())
    review = create_session(tmp_path / "review.sqlite", drawing, Provider())
    assert any("no keyword argument 'center'" in b for b in review["blockers"])
    assert not review["ready_for_confirmation"]


def test_prompt_lists_exact_signatures_for_every_allowed_constructor():
    from sketch_to_cad.script_language import CONSTRUCTORS
    prompt = script_prompt()
    assert "cq.Edge.makeEllipse(x_radius, y_radius, pnt, dir, xdir, angle1, angle2, sense)" in prompt
    assert ".extrude(until, combine, clean, both, taper)" in prompt
    assert "dir=cq.Vector(0, -1, 0)" in prompt
    for path in CONSTRUCTORS:
        assert path + "(" in prompt


def _symmetric_spec(code):
    return parse_spec(json.dumps({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                  "coordinate_system": "xy_centered_z_positive", "width_mm": 20, "height_mm": 30,
                                  "depth_mm": 10, "plan": "test", "code": code,
                                  "shape_checks": {"symmetry_x": True, "sections": []}}))


def test_failed_mirror_boolean_is_reported_as_unmeasurable_not_asymmetric(monkeypatch):
    from sketch_to_cad.script_validation import validate_script_shape
    shape = cq.Workplane("XY").box(20, 30, 10, centered=(True, True, False)).val()
    spec = _symmetric_spec("result=cq.Workplane('XY').box(20,30,10,centered=(True,True,False))")
    monkeypatch.setattr(type(shape), "cut", lambda self, *others, **kw: SimpleNamespace(isValid=lambda: False))
    with pytest.raises(ValueError, match="could not be measured") as error:
        validate_script_shape(shape, spec)
    assert "asymmetric shape" not in str(error.value) and "bounding box" in str(error.value)


def test_genuinely_asymmetric_body_still_fails_symmetry():
    from sketch_to_cad.script_validation import validate_script_shape
    shape = cq.Workplane("XY").box(20, 30, 10, centered=(True, True, False)).faces(">Z").workplane() \
        .center(5, 0).hole(3).val()
    spec = _symmetric_spec("result=cq.Workplane('XY').box(20,30,10,centered=(True,True,False))")
    with pytest.raises(ValueError, match="asymmetric shape"):
        validate_script_shape(shape, spec)
    symmetric = cq.Workplane("XY").box(20, 30, 10, centered=(True, True, False)).faces(">Z").workplane().hole(3).val()
    assert validate_script_shape(symmetric, spec)["symmetry_x"]["verified"]


def test_prompt_forbids_clipping_to_the_envelope():
    prompt = script_prompt()
    assert "Do not intersect or cut the body with a bounding box" in prompt and "at least 1 mm apart" in prompt


def test_prompt_requires_even_loft_station_spacing():
    prompt = script_prompt()
    assert "space ALL loft stations evenly" in prompt and "no gap larger" in prompt


def _ellipse_loft(rows):
    wires = []
    for y, hw, h in rows:
        arc = cq.Edge.makeEllipse(hw, h, pnt=cq.Vector(0, y, 0), dir=cq.Vector(0, -1, 0), xdir=cq.Vector(1, 0, 0),
                                  angle1=0, angle2=180)
        wires.append(cq.Wire.assembleEdges([arc, cq.Edge.makeLine(cq.Vector(-hw, y, 0), cq.Vector(hw, y, 0))]))
    return cq.Solid.makeLoft(wires, False)


# All stations of live Claude revision 6 (session 49130b1c): the 10 mm rear cap 5 mm from a 35 mm
# section makes the globally fitted loft fold near Y=-57 (isValid() still passes).
FOLDED_TAIL = [[-60.0, 5.0, 4.0], [-55.0, 17.5, 19.5], [-48.0, 30.0, 28.0], [-41.0, 31.4, 33.8],
               [-34.0, 32.0, 37.9], [-27.0, 32.31, 39.48], [-20.0, 32.45, 40.0], [-12.5, 32.5, 39.5],
               [-5.0, 32.45, 38.0], [3.0, 32.29, 35.8], [11.0, 32.0, 33.3], [19.0, 31.4, 30.3], [27.0, 30.6, 26.8],
               [35.0, 29.6, 23.0], [42.5, 27.8, 18.7], [50.0, 25.0, 14.0], [55.0, 20.5, 10.0], [60.0, 5.0, 3.0]]


def test_folded_loft_is_rejected_with_its_location_and_healthy_loft_passes():
    from sketch_to_cad.script_validation import check_not_self_intersecting
    folded = _ellipse_loft(FOLDED_TAIL)
    assert folded.isValid()  # the basic validity check misses it
    with pytest.raises(ValueError, match=r"folds or intersects itself near Y=-5[5-8] mm"):
        check_not_self_intersecting(folded)
    gradual = [[-60.0, 12.0, 4.0], [-56.0, 24.0, 16.0], [-48.0, 30.0, 28.0], [-35.0, 32.5, 37.0], [-20.0, 32.5, 40.0]]
    check_not_self_intersecting(_ellipse_loft(gradual))


def test_prompt_requires_gradual_section_size_changes():
    assert "Change section size GRADUALLY" in script_prompt()


def _datum_spec(code, **extra):
    data = {"schema_version": "4", "operation": "cad_script", "units": "mm", "coordinate_system": "xy_centered_z_positive",
            "width_mm": 40, "height_mm": 20, "depth_mm": 10, "plan": "datum test", "code": code}
    data.update(extra)
    return parse_spec(json.dumps(data))


# A 40 x 20 x 10 block centred at X=-5 with a through hole on its own centre line (symmetric about X=-5).
OFFSET_PART = ("result=cq.Workplane('XY').center(-5,0).box(40,20,10,centered=(True,True,False))"
               ".cut(cq.Workplane('XY').center(-5,0).circle(2).extrude(10))")


def test_drawing_datum_is_kept_when_bounding_box_centre_is_declared():
    from sketch_to_cad.script_validation import validate_script_shape
    from sketch_to_cad.script_language import Interpreter
    result = Interpreter().run(OFFSET_PART)
    shape = result.val() if hasattr(result, 'val') else result
    with pytest.raises(ValueError, match=r"X actual \[-25.0000, 15.0000\], expected \[-20.0000, 20.0000\]"):
        validate_script_shape(shape, _datum_spec(OFFSET_PART))
    report = validate_script_shape(shape, _datum_spec(OFFSET_PART, center_x_mm=-5.0, shape_checks={
        "symmetry_x": True, "sections": [{"y_mm": 0, "width_mm": 40, "height_mm": 10}]}))
    assert report["bounds_mm"][0] == pytest.approx((-25, 15)) and report["symmetry_x"]["verified"]
    assert report["reviewed_sections"][0]["verified"]  # the through hole splits this slice in two


def test_old_scripts_default_to_centred_bounds():
    assert _datum_spec("result=cq.Workplane('XY').box(40,20,10)").center_x_mm == 0.0


def test_ai_reply_may_declare_datum_and_null_means_centred():
    raw = {"summary": "s", "geometry_ir": {"width_mm": 40, "height_mm": 20, "depth_mm": 10, "center_x_mm": -5,
                                           "center_y_mm": None, "plan": "p", "code": OFFSET_PART},
           "evidence": [], "assumptions": [], "questions": []}
    geometry = normalize_script_response(json.dumps(raw), "SIMULATED").geometry_ir
    assert geometry["center_x_mm"] == -5 and "center_y_mm" not in geometry
    assert "DATUM" in script_prompt() and "center_x_mm = -5" in script_prompt()
    assert "center_x_mm" in script_response_schema()["properties"]["geometry_ir"]["properties"]


def test_repair_cannot_move_the_reviewed_datum():
    from sketch_to_cad.ai_repair import finish_repair_proposal
    old = {"previous_interpretation": {"geometry_ir": {"width_mm": 40, "height_mm": 20, "depth_mm": 10, "center_x_mm": -5}}}
    raw = {"summary": "s", "geometry_ir": {"width_mm": 40, "height_mm": 20, "depth_mm": 10, "center_x_mm": 0,
                                           "plan": "p", "code": OFFSET_PART},
           "evidence": [], "assumptions": [], "questions": []}
    with pytest.raises(ValueError, match="moved the confirmed bounding-box centre X from -5 mm to 0 mm"):
        finish_repair_proposal(normalize_script_response(json.dumps(raw), "SIMULATED"), old, "x:y")


TILTED_HEAD = """t = math.radians(25)
d = cq.Vector(-math.sin(t), 0, math.cos(t))
u = cq.Vector(math.cos(t), 0, math.sin(t))
rows = [[-7.0, 2.5, 3.0], [-5.0, 5.0, 5.6], [-2.5, 6.6, 7.2], [0.0, 7.0, 7.6], [2.5, 6.6, 7.2], [5.0, 5.0, 5.6], [7.0, 2.5, 3.0]]
wires = []
for i in range(7):
    r = rows[i]
    c = cq.Vector(-r[0] * math.sin(t), 0, 20 + r[0] * math.cos(t))
    wires.append(cq.Wire.assembleEdges([cq.Edge.makeEllipse(r[1], r[2], pnt=c, dir=d, xdir=u)]))
result = cq.Workplane("XY").newObject([cq.Solid.makeLoft(wires, False)])
"""


def test_prompt_tilted_smooth_loft_recipe_runs_and_matches_predicted_extents():
    """The smooth-shape recipe in the prompt is valid restricted code, stays smooth, and its
    per-section extent formula (centre +/- a*cos t in X, +/- a*sin t in Z) predicts the real
    bounds within the 0.05 mm tolerance (measured 0.038 mm between sections)."""
    import math
    from sketch_to_cad.script_language import Interpreter, validate_script
    prompt = script_prompt()
    assert "SMOOTH PRODUCT SHAPES" in prompt and "Never switch to a ruled loft" in prompt
    validate_script(TILTED_HEAD)
    ran = Interpreter().run(TILTED_HEAD)
    solid = ran.val() if hasattr(ran, "val") else ran
    assert solid.isValid() and len(solid.Faces()) <= 3       # one smooth side face plus two end caps
    t = math.radians(25)
    rows = [(-7.0, 2.5), (-5.0, 5.0), (-2.5, 6.6), (0.0, 7.0), (2.5, 6.6), (5.0, 5.0), (7.0, 2.5)]
    xs = [(-s * math.sin(t)) + k * a * math.cos(t) for s, a in rows for k in (-1, 1)]
    zs = [(20 + s * math.cos(t)) + k * a * math.sin(t) for s, a in rows for k in (-1, 1)]
    box = solid.BoundingBox()
    assert box.xmax == pytest.approx(max(xs), abs=0.05) and box.xmin == pytest.approx(min(xs), abs=0.05)
    assert box.zmax == pytest.approx(max(zs), abs=0.05) and box.zmin == pytest.approx(min(zs), abs=0.05)
    assert box.ymax == pytest.approx(7.6, abs=0.02)


def test_bounds_error_points_at_section_extents_before_smoothness():
    spec = SimpleNamespace(center_x_mm=0, center_y_mm=0, width_mm=13.3, height_mm=16, depth_mm=10)
    shape = cq.Workplane("XY").box(14.8, 16, 10, centered=(True, True, False)).val()
    with pytest.raises(ValueError, match="recompute each section's own extent"):
        validate_script_shape(shape, spec)


def test_section_height_is_the_slices_own_z_extent_not_measured_from_the_base():
    """Founder session 3d5e16e8: an earbud head slice at Y=0 spans Z 11..28.2 (17.2 tall). The check used
    to demand Z 0..17.2 and could never pass. Height is now the slice's own top minus bottom."""
    from sketch_to_cad.script_validation import validate_script_shape
    from sketch_to_cad.script_language import Interpreter
    code = ("result=cq.Workplane('XY').box(6,6,12,centered=(True,True,False))"
            ".union(cq.Workplane('XY').sphere(8.6).translate((0,0,19.6)))")
    result = Interpreter().run(code)
    shape = result.val() if hasattr(result, 'val') else result
    def spec(height):
        return parse_spec(json.dumps({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                      "coordinate_system": "xy_centered_z_positive", "width_mm": 17.2, "height_mm": 17.2,
                                      "depth_mm": 28.2, "plan": "raised slice", "code": code,
                                      "shape_checks": {"symmetry_x": True, "sections": [   # Y=5 misses the stem block
                                          {"y_mm": 5, "width_mm": 2 * math.sqrt(8.6**2 - 25), "height_mm": height}]}}))
    assert all(s["verified"] for s in validate_script_shape(shape, spec(2 * math.sqrt(8.6**2 - 25)))["reviewed_sections"])
    with pytest.raises(ValueError, match=r"Y=5\.0 do not match .*expected width"):
        validate_script_shape(shape, spec(10.0))
