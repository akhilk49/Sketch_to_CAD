"""Offline fake-provider, real worker, adversarial language and consent tests."""
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from sketch_to_cad.engine import export_bundle, build_blank
from sketch_to_cad.claude_provider import ClaudeScriptProvider
from sketch_to_cad.script_prompt import normalize_script_response, script_response_schema
from sketch_to_cad.interpretation import read_drawing
from sketch_to_cad.ir import parse_spec
from sketch_to_cad.script_language import Interpreter, validate_script
from sketch_to_cad.script_runner import worker_environment
from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).resolve().parents[1]


def reference():
    return json.loads((ROOT / "examples/scripting/mouse_reference_v4.json").read_text())


def proposal():
    spec = reference()
    return {"summary": "SIMULATED AI: proposed solid mouse body; no API call.",
            "geometry_ir": {k: spec[k] for k in ("width_mm", "height_mm", "depth_mm", "plan", "code")},
            "evidence": [{"field_pointer": "/width_mm", "description": "Fake test evidence"}],
            "assumptions": [{"item_id": "proposed_sections", "field_pointer": "/plan",
                             "text": "All section dimensions are proposed, not measured. Solid body, no wheel, split buttons or hollowing."}],
            "questions": []}


@pytest.mark.parametrize("source", [
    "import os\nresult = cq.Workplane('XY').box(1,1,1)",
    "from cadquery import Workplane\nresult=1",
    "import cadquery as os\nresult=1",
    "result = __import__('os').system('echo bad')",
    "result = open('file')",
    "result = eval('1')",
    "result = exec('1')",
    "result = cq.__dict__",
    "result = cq.Workplane.__globals__",
    "result = cq.Workplane('XY').export('file')",
    "result = cq.importers.importStep('file')",
    "result = cq.Workplane('XY').text('x',1,1,fontPath='secret')",
    "result = (1).__class__.__base__.__subclasses__()",
    "result = getattr(cq, 'exporters')",
    "result = (lambda: 1)()",
    "def helper():\n    return 1\nresult=helper()",
    "while True:\n    result=1",
    "result = [i for i in range(5)]",
    "result = cq.Workplane(*args)",
    "result = cq.Workplane(**kwargs)",
    "result = 2**100000000",
    "cq = 3\nresult=1",
    "math = 3\nresult=1",
    "x.y = 3\nresult=1",
    "for cq in range(2):\n    result=1",
    "result = cq.Workplane('XY').box(1,1,1)\nimport socket",
])
def test_reject_unsafe_language_before_execution(source):
    with pytest.raises(ValueError): validate_script(source)
    spec = reference()
    spec["code"] = source
    with pytest.raises(ValidationError): parse_spec(json.dumps(spec))


@pytest.mark.parametrize("source, message", [
    ("result='a'*100", "Arithmetic"),
    ("result=range(100000)", "numeric|collection"),
    ("result=range(1000)", "collection"),
    ("result=10000*10000", "numeric"),
    ("result='not a solid'", "CAD shape"),
    ("x=[]\nresult=x.box(1,1,1)", "object type"),
    ("f=cq.Workplane\nresult=f", "attributes are not values"),
    ("result=1\nfor i in range(256):\n    for j in range(256):\n        result=1", "budget"),
    ("result=1\nfor i in range(256):\n    result=abs(i)\nfor i in range(256):\n    result=abs(i)\nfor i in range(256):\n    result=abs(i)\nfor i in range(256):\n    result=abs(i)\nresult=abs(1)", "call budget"),
])
def test_runtime_bounds_and_type_dispatch(source, message):
    with pytest.raises(ValueError, match=message): Interpreter().run(source)


def test_budget_allows_table_driven_scripts_above_old_limits():
    # A legitimate table-driven script (Challenge 09 bottle) needed ~10800 steps and ~240
    # calls; the founder raised the caps to 50000 steps / 1024 calls on 2 Dec 2026.
    from sketch_to_cad.script_language import MAX_CALLS, MAX_STEPS
    assert (MAX_STEPS, MAX_CALLS) == (50000, 1024)
    source = ("rows = [[1, 2, 3, 4, 5, 6, 7, 8]]\nx = 0\nfor i in range(256):\n    row = rows[0]\n"
              "    x = row[0] + row[1] * row[2] - row[3] / row[4] + row[5] - row[6] + row[7] + i * 0\n"
              "for i in range(256):\n    x = abs(x)\nresult = cq.Workplane(\"XY\").box(1, 1, 1)\n")
    interpreter = Interpreter()
    assert interpreter.run(source) is not None
    assert interpreter.steps > 10000 and interpreter.calls > 256


def test_script_size_immutability_and_no_parent_execution():
    spec = parse_spec(json.dumps(reference()))
    with pytest.raises(ValidationError): spec.code = "result=1"
    with pytest.raises(ValueError, match="isolated"): build_blank(spec)
    with pytest.raises(ValueError, match="32 KB"): validate_script("#"*33000)
    with pytest.raises(ValueError, match="assign"): validate_script("x=1")


def test_worker_environment_does_not_inherit_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "never-in-child")
    monkeypatch.setenv("GEMINI_API_KEY", "never-in-child")
    monkeypatch.setenv("OPENAI_API_KEY", "never-in-child")
    monkeypatch.setenv("PYTHONPATH", "untrusted")
    monkeypatch.setenv("PRIVATE_USER_SECRET", "never-in-child")
    env = worker_environment(tmp_path)
    assert not any(k in env for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "PYTHONPATH", "PRIVATE_USER_SECRET"))
    assert "never-in-child" not in json.dumps(env)
    assert env["TEMP"] == str(tmp_path)


def test_real_isolated_mouse_worker_and_exports(tmp_path):
    spec = parse_spec(json.dumps(reference()))
    report = export_bundle(spec, tmp_path / "mouse")
    assert report["execution"]["resource_limits"]
    assert not report["execution"]["arbitrary_python"]
    assert not report["execution"]["os_security_sandbox"]
    assert report["cad"]["solid_count"] == 1
    assert report["stl"]["closed_consistently_oriented"]
    assert math.isclose(report["cad"]["volume_mm3"], 150387.811100, abs_tol=.0001)
    assert (tmp_path / "mouse/model.cadscript").read_text() == spec.code
    with pytest.raises(FileExistsError): export_bundle(spec, tmp_path / "mouse")


def test_custom_script_supports_cuts_outside_existing_ir(tmp_path):
    spec = reference()
    spec.update(width_mm=20, height_mm=20, depth_mm=10,
                code="result=cq.Workplane('XY').box(20,20,10,centered=(True,True,False)).faces('>Z').workplane().hole(4)")
    report = export_bundle(parse_spec(json.dumps(spec)), tmp_path / "custom")
    assert math.isclose(report["cad"]["volume_mm3"], 4000-math.pi*4*10, rel_tol=1e-8)


@pytest.mark.parametrize("code", [
    "result=cq.Workplane('XY').box(10,10,10,centered=(True,True,False))",  # Wrong dimensions.
    "result=cq.Workplane('XY').rect(65,120).wire()",  # No solid.
    "result=cq.Workplane('XY').box(65,120,40)",  # Wrong Z origin.
    "result=cq.Workplane('XY').box(10,10,10).add(cq.Workplane('XY').box(5,5,5).translate((30,0,0)))",
])
def test_failed_geometry_never_publishes(tmp_path, code):
    d = reference()
    d["code"] = code
    with pytest.raises(ValueError): export_bundle(parse_spec(json.dumps(d)), tmp_path / "bad")
    assert list(tmp_path.iterdir()) == []


def test_worker_timeout_and_crash_do_not_publish(tmp_path, monkeypatch):
    import sketch_to_cad.script_runner as runner
    def timeout(*args, **kwargs): raise subprocess.TimeoutExpired("worker", 90)
    monkeypatch.setattr(runner.subprocess, "run", timeout)
    with pytest.raises(ValueError, match="time limit"):
        export_bundle(parse_spec(json.dumps(reference())), tmp_path / "timeout")
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(ValueError, match="resource limits"):
        export_bundle(parse_spec(json.dumps(reference())), tmp_path / "crash")
    assert list(tmp_path.iterdir()) == []


def test_script_validation_failure_does_not_publish(tmp_path, monkeypatch):
    def fail(*args, **kwargs): raise ValueError("injected invalid mesh")
    monkeypatch.setattr("sketch_to_cad.mesh.validate_stl", fail)
    with pytest.raises(ValueError, match="injected"):
        export_bundle(parse_spec(json.dumps(reference())), tmp_path / "meshfail")
    assert list(tmp_path.iterdir()) == []


def test_script_provider_requires_consent_key_and_rejects_approval(monkeypatch):
    with pytest.raises(ValueError, match="consent"): ClaudeScriptProvider()
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {})
    with pytest.raises(ValueError, match="not configured"): ClaudeScriptProvider(allow_api=True)
    d = proposal()
    d["approved"] = True
    with pytest.raises(ValueError): normalize_script_response(json.dumps(d), "test")


def test_http_script_review_confirmation_edit_and_exports(tmp_path, monkeypatch):
    # Fake only the paid provider result. Actual language/worker/CAD/export path runs.
    def fake_interpret(self, drawing): return normalize_script_response(json.dumps(proposal()), "fake-test")
    monkeypatch.setattr(ClaudeScriptProvider, "interpret", fake_interpret)
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": "fake"})
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.get("/api/config").json()["token"]
        headers = {"X-Showcase-Token": token}
        def post(url, body=None): return client.post(url, json=body, headers=headers)
        image = ROOT / "examples/drawings/computer_mouse_concept.png"
        denied = client.post("/api/interpret", data={"mode": "claude_script", "use_sample": "true"}, headers=headers)
        assert denied.status_code == 400
        created = client.post("/api/interpret", data={"mode": "claude_script", "allow_api": "true"},
                              files={"file": (image.name, image.read_bytes(), "image/png")}, headers=headers).json()
        prefix = '/api/sessions/'+created["session_id"]
        review = created["review"]
        assert review["ready_for_confirmation"] and not review["generation_allowed"]
        assert post(prefix+"/generate").status_code == 400
        body = dict(revision=review["revision"], digest=review["digest"], confirmed=True,
                    accepted_assumptions=[a["item_id"] for a in review["interpretation"]["assumptions"]])
        assert post(prefix+"/confirm", dict(body, accepted_assumptions=[])).status_code == 400
        assert post(prefix+"/confirm", body).json()["generation_allowed"]
        generated = post(prefix+"/generate")
        assert generated.status_code == 200, generated.text
        exported = prefix+'/exports/'+generated.json()["run"]
        for name in ("blank.step", "blank.stl", "model.cadscript", "mesh", "review_receipt.json"):
            assert client.get(exported+'/'+name).status_code == 200
        ir = deepcopy(review["interpretation"]["geometry_ir"])
        ir["code"] += "\n# change invalidates consent\n"
        revised = post(prefix+"/revise", dict(geometry_ir=ir, answers={})).json()
        assert not revised["generation_allowed"]
        assert post(prefix+"/confirm", body).status_code == 400
        assert post(prefix+"/generate").status_code == 400
        ir["code"] = "result=open('bad')"
        revised = post(prefix+"/revise", dict(geometry_ir=ir, answers={})).json()
        assert revised["blockers"] and not revised["ready_for_confirmation"]


def test_missing_dimensions_and_unsafe_script_block_review(tmp_path):
    from sketch_to_cad.review_workflow import create_session
    class Provider:
        def interpret(self, drawing):
            d = proposal()
            d["geometry_ir"]["depth_mm"] = None
            d["geometry_ir"]["code"] = "result=open('bad')"
            d["questions"] = [{"item_id": "depth", "text": "Height?", "field_pointer": "/depth_mm"}]
            return normalize_script_response(json.dumps(d), "test")
    review = create_session(tmp_path / "review.sqlite", ROOT / "examples/drawings/computer_mouse_concept.png", Provider())
    assert len(review["blockers"]) >= 3
    assert not review["generation_allowed"]



EARBUD = """t = math.radians(55)
d = cq.Vector(-math.sin(t), 0, math.cos(t))
u = cq.Vector(math.cos(t), 0, math.sin(t))
rows = [[-10.5, 1.6, 1.8], [-8, 4.2, 4.8], [-5, 6.0, 6.9], [-2, 6.8, 7.8], [1, 6.8, 7.8], [4, 6.2, 7.0], [7, 5.0, 5.6], [9, 3.8, 4.2]]
wires = []
for i in range(8):
    r = rows[i]
    c = cq.Vector(-3.0 - r[0] * math.sin(t), 0, 27.0 + r[0] * math.cos(t))
    wires.append(cq.Wire.assembleEdges([cq.Edge.makeEllipse(r[1], r[2], pnt=c, dir=d, xdir=u)]))
body = cq.Solid.makeLoft(wires, False)
body = body.fuse(cq.Solid.makeCone(2.2, 2.6, 22.8, pnt=cq.Vector(3.2, 0, 2.2), dir=cq.Vector(0, 0, 1)))
body = body.fuse(cq.Solid.makeSphere(2.2, pnt=cq.Vector(3.2, 0, 2.2), angleDegrees1=-90))
face_c = cq.Vector(-3.0 - 8.0 * math.sin(t), 0, 27.0 + 8.0 * math.cos(t))
body = body.cut(cq.Solid.makeCylinder(20, 10, pnt=face_c, dir=d))
sensor_c = cq.Vector(-3.0 + 7.3 * math.cos(t), 0, 27.0 + 7.3 * math.sin(t))
body = body.cut(cq.Solid.makeCylinder(1.0, 0.8, pnt=sensor_c, dir=cq.Vector(-math.cos(t), 0, -math.sin(t))))
result = cq.Workplane("XY").newObject([body])
"""


def test_smooth_earbud_with_sphere_tip_and_pocket_exports_a_closed_mesh(tmp_path):
    """Tilted smooth head, cone stem with a full-sphere tip, planar face cut and a pocket whose
    cutter starts outside the surface (the prompt's recipe). The sphere pole leaves one
    zero-area triangle, which is removed under the approved rule; every STL check still passes."""
    from sketch_to_cad.script_ir import ScriptModel
    from sketch_to_cad.script_runner import export_script_bundle
    box = Interpreter().run(EARBUD).BoundingBox()
    spec = ScriptModel.model_validate({
        "schema_version": "4", "operation": "cad_script", "units": "mm", "coordinate_system": "xy_centered_z_positive",
        "width_mm": box.xlen, "height_mm": box.ylen, "depth_mm": box.zmax,
        "center_x_mm": (box.xmin + box.xmax) / 2, "plan": "Test earbud.", "code": EARBUD})
    report = export_script_bundle(spec, tmp_path / "earbud")
    assert report["stl"]["closed_consistently_oriented"] and report["cad"]["solid_count"] == 1
    assert report["stl"]["collapsed_triangles_removed"] >= 1
    assert report["stl"]["mesh_tolerance_mm"] < 0.01           # small part: finer mesh, same 0.1 % volume check
    assert "0.5 mm OUTSIDE the curved surface" in __import__("sketch_to_cad.script_prompt", fromlist=["x"]).script_prompt()


SWEPT_EARBUD = """sw = [[22, 9, 4, 2.5], [24.5, 3.852, 9.148, 6.695], [26.5, 3.381, 9.519, 7.542], [28.5, 2.92, 9.48, 7.923], [30.5, 2.43, 9.07, 7.923], [32.5, 1.903, 8.297, 7.552], [34.5, 1.31, 7.09, 6.759], [36.5, 0.727, 5.373, 5.386], [38, 0.336, 3.464, 3.602], [38.8, 0.244, 1.756, 1.738]]
ws = []
for i in range(10):
    r = sw[i]
    ws.append(cq.Wire.assembleEdges([cq.Edge.makeEllipse(r[2], r[3], pnt=cq.Vector(r[1], 0, r[0]), dir=cq.Vector(0, 0, 1), xdir=cq.Vector(1, 0, 0))]))
un = [[21, 0.8, 0.9], [22.5, 3.593, 4.146], [25, 5.405, 6.236], [27.5, 6.244, 7.205], [30, 6.5, 7.5], [32.5, 6.244, 7.205], [35, 5.405, 6.236], [37.5, 3.593, 4.146], [38.6, 1.916, 2.211]]
wu = []
for i in range(9):
    r = un[i]
    wu.append(cq.Wire.assembleEdges([cq.Edge.makeEllipse(r[1], r[2], pnt=cq.Vector(0, 0, r[0]), dir=cq.Vector(0, 0, 1), xdir=cq.Vector(1, 0, 0))]))
stem = cq.Workplane("XY").moveTo(7.5, -2.5).lineTo(10.5, -2.5).threePointArc((13, 0), (10.5, 2.5)).lineTo(7.5, 2.5).threePointArc((5, 0), (7.5, -2.5)).close().extrude(25).faces("<Z").edges().fillet(1.5).val()
body = cq.Solid.makeLoft(ws, False).fuse(cq.Solid.makeLoft(wu, False)).fuse(stem)
box = cq.Solid.makeBox(60, 30, 60, pnt=cq.Vector(-30, -30, -30)).rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -25)
result = cq.Workplane("XY").newObject([body.cut(box.translate(cq.Vector(0, -4.6, 30)))])
"""


def test_fused_smooth_lofts_export_with_the_first_step_save_tolerance(tmp_path):
    """Writing fused smooth lofts to STEP shifts the volume by ~1.1e-8 relative (Challenge 10 REV B),
    just over the old 1e-8 limit. Founder approved 1e-6 for that first save only (7 Dec 2026); the
    second STEP round trip keeps 1e-8 and every other check is unchanged."""
    import inspect
    from sketch_to_cad import script_runner
    from sketch_to_cad.script_ir import ScriptModel
    assert script_runner.FIRST_STEP_SAVE_REL_TOL == 1e-6
    assert 'roundtrip["volume_mm3"], rel_tol=1e-8, abs_tol=1e-5' in inspect.getsource(script_runner.export_script_bundle)
    box = Interpreter().run(SWEPT_EARBUD).BoundingBox()
    spec = ScriptModel.model_validate({
        "schema_version": "4", "operation": "cad_script", "units": "mm", "coordinate_system": "xy_centered_z_positive",
        "width_mm": box.xlen, "height_mm": box.ylen, "depth_mm": box.zmax, "center_x_mm": (box.xmin + box.xmax) / 2,
        "center_y_mm": (box.ymin + box.ymax) / 2, "plan": "Swept earbud test.", "code": SWEPT_EARBUD})
    report = script_runner.export_script_bundle(spec, tmp_path / "swept")
    assert report["stl"]["closed_consistently_oriented"] and report["cad"]["solid_count"] == 1
    assert math.isclose(report["cad"]["volume_mm3"], report["step_round_trip"]["volume_mm3"], rel_tol=1e-6)


def test_rough_sketch_sizes_are_estimated_and_labelled_not_blocked():
    """Founder decision 9 Dec 2026: missing overall sizes become labelled estimates the user confirms."""
    from sketch_to_cad.script_prompt import script_prompt
    prompt = script_prompt()
    assert "Missing overall dimensions must be null with blocking questions" not in prompt
    assert 'starts with "ESTIMATE:"' in prompt and "do NOT leave the others null" in prompt
    assert "Never call an estimate measured" in prompt
    assert "NO real size at all" in prompt and "one blocking question" in prompt     # no scale: still ask


REVOLVED_HEAD = """a0 = {a0}
e = cq.Edge.makeEllipse(10, 9, pnt=cq.Vector(0, 0, 0), dir=cq.Vector(0, 0, 1), xdir=cq.Vector(1, 0, 0), angle1=a0, angle2=180 - a0)
ex = 10 * math.cos(math.radians(a0))
ey = 9 * math.sin(math.radians(a0))
{closing}
head = cq.Workplane("XY").add(w).toPending().revolve(360, (-10, 0, 0), (10, 0, 0)).translate((0, 0, 9))
cutter = cq.Workplane("XY").box(10, 30, 30, centered=False).translate((7.5, -15, -6)).rotate((0, 0, 0), (0, 0, 1), 225)
result = head.cut(cutter)
"""
TO_AXIS = "w = cq.Wire.assembleEdges([e, cq.Edge.makeLine(cq.Vector(-10, 0, 0), cq.Vector(10, 0, 0))])"
SHORT_OF_AXIS = ("w = cq.Wire.assembleEdges([e, cq.Edge.makeLine(cq.Vector(-ex, ey, 0), cq.Vector(-ex, 0, 0)), "
                 "cq.Edge.makeLine(cq.Vector(-ex, 0, 0), cq.Vector(ex, 0, 0)), cq.Edge.makeLine(cq.Vector(ex, 0, 0), cq.Vector(ex, ey, 0))])")


def test_step_readback_loss_on_cut_revolved_pole_surface_is_named_with_the_fix(tmp_path):
    """A flat face cut into a revolved half-ellipse (curve touching the axis) is one valid solid in the
    worker, but the STEP writer stores its curved face as one pole point plus the cut loop, and it reads
    back as the small cut-off cap (earbud chat, 18 Dec 2026). The runner names that cause and the fix;
    the same head with the curve stopped 0.5 degrees short of the axis exports and passes every check."""
    from sketch_to_cad.script_ir import ScriptModel
    from sketch_to_cad.script_runner import export_script_bundle

    def spec(code):
        return ScriptModel.model_validate({
            "schema_version": "4", "operation": "cad_script", "units": "mm", "coordinate_system": "xy_centered_z_positive",
            "width_mm": 20, "height_mm": 18, "depth_mm": 18, "plan": "Test revolved head.", "code": code})

    with pytest.raises(ValueError, match="saved STEP file reads back as 1 solid") as failure:
        export_script_bundle(spec(REVOLVED_HEAD.format(a0=0, closing=TO_AXIS)), tmp_path / "poles")
    assert "angle1=0.5, angle2=179.5" in str(failure.value)
    report = export_script_bundle(spec(REVOLVED_HEAD.format(a0=0.5, closing=SHORT_OF_AXIS)), tmp_path / "no-poles")
    assert report["cad"]["solid_count"] == 1 and report["stl"]["closed_consistently_oriented"]


def test_section_check_accepts_an_off_centre_slice_but_not_a_wrong_size():
    """24 Dec 2026: a correct slice to one side of the part (b04 gearbox shaft) was refused as a wrong size."""
    from sketch_to_cad.script_validation import validate_script_shape
    code = ("result = cq.Workplane('XY').box(100, 40, 10, centered=(True, True, False))"
            ".union(cq.Workplane('XY').box(30, 20, 10, centered=(True, True, False)).translate((35, 25, 0)))")
    shape = Interpreter().run(code)
    shape = shape.val() if hasattr(shape, "val") else shape
    box = shape.BoundingBox()

    def spec(width):
        return parse_spec(json.dumps({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                      "coordinate_system": "xy_centered_z_positive", "width_mm": 100, "height_mm": box.ylen,
                                      "depth_mm": 10, "center_x_mm": 0, "center_y_mm": (box.ymin + box.ymax) / 2,
                                      "plan": "Plate with a tab on the right.", "code": code,
                                      "shape_checks": {"symmetry_x": False,
                                                       "sections": [{"y_mm": 30, "width_mm": width, "height_mm": 10}]}}))
    assert validate_script_shape(shape, spec(30))["reviewed_sections"][0]["verified"]
    with pytest.raises(ValueError, match="width 30.00.*expected width 29"):
        validate_script_shape(shape, spec(29))


def test_echoed_standard_notes_and_repeated_ids_do_not_lose_the_reply():
    raw = proposal()
    raw["assumptions"] += [{"item_id": "script_axes", "field_pointer": "/plan", "text": "echoed"},
                           {"item_id": "proposed_sections", "field_pointer": "/code", "text": "second"}]
    raw["questions"] = [{"item_id": "proposed_sections", "field_pointer": "/code", "text": "third?"}]
    result = normalize_script_response(json.dumps(raw), "SIMULATED")
    assert [a.item_id for a in result.assumptions] == ["proposed_sections", "proposed_sections_2", "script_execution_scope",
                                                       "script_validation_scope", "script_axes"]
    assert "echoed" not in [a.text for a in result.assumptions]
    assert result.questions[0].item_id == "proposed_sections_3"
