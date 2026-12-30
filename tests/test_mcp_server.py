"""MCP chat tools: sketch path rules, draft builds in the real limited worker, failures, build cap,
web-app-only acceptance, and the MCP protocol surface. No AI request is made."""
import json
from pathlib import Path

import anyio
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest

from sketch_to_cad import mcp_drafts, mcp_server
from sketch_to_cad.mcp_drafts import DraftStore
from sketch_to_cad.showcase import create_app
from test_part_description import DESCRIPTION

# Front view of a 40 (X) x 10 (Y) x 20 (Z) block drawn at 5 px/mm.
BOX = "result = cq.Workplane('XY').box(40, 10, 20, centered=(True, True, False))"
ENVELOPE = {"width_mm": 40.0, "height_mm": 10.0, "depth_mm": 20.0, "center_x_mm": 0.0, "center_y_mm": 0.0}
SCALE = {"known_p1": [100.0, 100.0], "known_p2": [300.0, 100.0], "known_mm": 40.0,
         "views": [{"view": "front", "box": [70.0, 70.0, 330.0, 230.0]}]}


@pytest.fixture
def project(tmp_path):
    (tmp_path / "inbox").mkdir()
    image = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(image).rectangle((100, 100, 300, 200), outline="black", width=3)
    image.save(tmp_path / "inbox/block.png")
    (tmp_path / "secret.png").write_bytes((tmp_path / "inbox/block.png").read_bytes())
    return tmp_path


@pytest.fixture
def store(project):
    return DraftStore(project / "outputs/mcp", project)


@pytest.mark.parametrize("name", ["secret.png", "../secret.png", "inbox/../secret.png", "C:/Windows/win.ini",
                                  "/etc/passwd", "inbox/missing.png", ""])
def test_sketches_only_from_allowed_folders(store, name):
    with pytest.raises(ValueError):
        store.load_sketch(name)


def test_load_scale_build_render_compare(store):
    assert store.list_inbox() == ["inbox/block.png"]
    info, preview = store.load_sketch("block.png")  # inbox shorthand
    assert info["source"] == "inbox/block.png" and preview.startswith(b"\x89PNG")
    sid = info["sketch_id"]
    result, marked = store.set_scale_and_views(sid, SCALE)
    assert result["views"]["front"]["width_mm"] == pytest.approx(40, abs=1.5) and marked.startswith(b"\x89PNG")
    record = store.build(sid, ENVELOPE, "A block.", BOX, None)
    assert record["status"] == "passed" and record["revision"] == 1
    assert record["dimensions_mm"] == pytest.approx([40, 10, 20], abs=1e-6)
    assert record["fidelity"]["FRONT (seen from -Y)"]["iou"] > 0.9
    assert store.image(sid, 1, "model_views.png").startswith(b"\x89PNG")
    assert store.render(sid, 1, 30, 25).startswith(b"\x89PNG")
    sheet, fit, overlay = store.compare(sid, 1, 0, 0)
    assert sheet.startswith(b"\x89PNG") and fit is None and overlay is None
    image, extents = store.section(sid, 1, "y", 0)
    assert image.startswith(b"\x89PNG") and extents["right_mm"] == pytest.approx([-20, 20], abs=1e-6)
    assert extents["up_mm"] == pytest.approx([0, 20], abs=1e-6)
    assert store.section(sid, 1, "z", 50)[1] is None
    assert store.revisions(sid)[0]["accepted"] is False
    assert "description" not in json.dumps(store.revisions(sid))
    saved = store.save_description(sid, DESCRIPTION)
    assert saved["description_revision"] == 1 and saved["author"] == "chat" and "revision" not in saved
    assert store.save_description(sid, DESCRIPTION)["description_revision"] == 2
    with pytest.raises(ValueError, match="Description not saved") as refused:
        store.save_description(sid, {**DESCRIPTION, "code": "x", "hollow": "maybe", "summary": 3})
    assert "3 problem(s)" in str(refused.value) and "hollow" in str(refused.value) and "code" in str(refused.value)
    assert saved["has_measurement"] is True                       # linked to the scale/boxes set above


def test_failures_are_recorded_and_never_exported(store, monkeypatch):
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    unsafe = store.build(sid, ENVELOPE, "p", "import os\nresult = os.system('calc')", None)
    assert unsafe["status"] == "failed" and unsafe["stage"] == "static"
    big = store.build(sid, ENVELOPE, "p", "a = 5000\nb = a * 4\n" + BOX, None)
    assert big["stage"] == "cad" and "Line 2: Script numeric value 20000 exceeds" in big["error"]
    wrong = store.build(sid, {**ENVELOPE, "depth_mm": 25.0}, "p", BOX, None)
    assert wrong["status"] == "failed" and wrong["stage"] == "cad" and "bounds" in wrong["error"]
    for revision in (1, 2, 3):
        assert not (store.draft_folder(sid, revision) / "export").exists()
        with pytest.raises(ValueError):
            store.render(sid, revision, 0, 0)
        with pytest.raises(ValueError, match="passed"):
            store.acceptance_link(sid, revision)
    monkeypatch.setattr(mcp_drafts, "MAX_BUILDS_PER_SKETCH", 3)
    with pytest.raises(ValueError, match="limit of 3"):
        store.build(sid, ENVELOPE, "p", BOX, None)


def test_only_the_web_app_accepts_the_exact_revision(store, project):
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    record = store.build(sid, ENVELOPE, "A block.", BOX, None)
    assert "/mcp-accept?sketch=" in store.acceptance_link(sid, 1)
    app = create_app(project / "showcase", project / "outputs/mcp")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/mcp-accept").status_code == 200
        page = client.get(f"/api/mcp/{sid}/1").json()
        assert page["script_sha256"] == record["script_sha256"] and page["accepted"] is False
        assert client.get(f"/api/mcp/{sid}/1/model_views.png").headers["content-type"] == "image/png"
        assert len(client.get(f"/api/mcp/{sid}/1/mesh").json()["positions"]) % 9 == 0
        assert client.get(f"/api/mcp/{sid}/1/blank.step").status_code == 400
        assert client.get(f"/api/mcp/{'0' * 32}/1").status_code == 400
        assert client.get("/mcp-results").status_code == 200 and "/mcp-results" in client.get("/assets/common.js").text
        listed = client.get("/api/mcp/results").json()
        assert listed[0]["sketch_id"] == sid and listed[0]["revisions"][0]["accepted"] is False
        assert client.get(f"/api/mcp/accepted/{sid}/1/blank.step").status_code == 400     # a draft is never a download
        body = {"script_sha256": record["script_sha256"], "accepted": True}
        assert client.post(f"/api/mcp/{sid}/1/accept", json=body).status_code == 403  # no page token
        token = {"X-Showcase-Token": client.get("/api/config").json()["token"]}
        stale = client.post(f"/api/mcp/{sid}/1/accept", json={**body, "script_sha256": "0" * 64}, headers=token)
        assert stale.status_code == 400 and "changed" in stale.json()["detail"]
        receipt = client.post(f"/api/mcp/{sid}/1/accept", json=body, headers=token).json()
        assert receipt["revision"] == 1 and receipt["script_sha256"] == record["script_sha256"]
        target = project / "outputs/mcp/accepted" / f"{sid}-rev-001"
        assert {"blank.step", "blank.stl", "acceptance_receipt.json", "validation.json"} <= {p.name for p in target.iterdir()}
        assert client.post(f"/api/mcp/{sid}/1/accept", json=body, headers=token).status_code == 400
        assert client.get(f"/api/mcp/{sid}/1").json()["accepted"] is True
        assert client.get("/api/mcp/results").json()[0]["revisions"][0]["accepted"] is True
        step = client.get(f"/api/mcp/accepted/{sid}/1/blank.step")
        assert step.status_code == 200 and step.content == (target / "blank.step").read_bytes()
        for bad in (f"/api/mcp/accepted/{sid}/1/..%2Fsketch.json", f"/api/mcp/accepted/{sid}/1/input.json",
                    f"/api/mcp/accepted/{'0' * 32}/1/blank.step"):
            assert client.get(bad).status_code in (400, 404), bad


def test_mcp_protocol_surface(store, monkeypatch):
    from mcp.client import Client
    monkeypatch.setattr(mcp_server, "store", store)

    async def run():
        async with Client(mcp_server.mcp) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) == {"language_reference", "list_inbox", "load_sketch", "set_scale_and_views",
                                  "save_description", "build_draft", "render_view", "compare_with_sketch",
                                  "list_revisions", "request_acceptance", "section_view", "change_parameters", "get_revision"}
            assert not any("accept" == name or name.startswith("accept") for name in tools)
            assert tools["render_view"].annotations.read_only_hint
            reference = await client.call_tool("language_reference", {})
            assert "RESTRICTED" in reference.content[0].text
            loaded = await client.call_tool("load_sketch", {"file": "inbox/block.png"})
            assert [c.type for c in loaded.content] == ["text", "image"]
            sid = loaded.content[0].text.split()[1]
            bad = await client.call_tool("load_sketch", {"file": "../secret.png"})
            assert bad.is_error
            built = await client.call_tool("build_draft", {"sketch_id": sid, "width_x_mm": 40, "length_y_mm": 10,
                                                           "height_z_mm": 20, "plan": "A block.", "code": BOX})
            assert not built.is_error and [c.type for c in built.content] == ["text", "image"]
            assert "DRAFT" in built.content[0].text
            failed = await client.call_tool("build_draft", {"sketch_id": sid, "width_x_mm": 40, "length_y_mm": 10,
                                                            "height_z_mm": 30, "plan": "A block.", "code": BOX})
            assert "FAILED at cad" in failed.content[0].text
            link = await client.call_tool("request_acceptance", {"sketch_id": sid, "revision": 1})
            assert "Only the user's click" in link.content[0].text
            view = await client.call_tool("render_view", {"sketch_id": sid, "revision": 1})
            assert view.content[0].type == "image"
    anyio.run(run)


HOLLOW = ("result = cq.Workplane('XY').box(40, 30, 20, centered=(True, True, False))"
          ".faces('>Z').workplane().rect(32, 22).cutBlind(-16)")


def test_section_shows_the_wall_of_a_hollow_part(store):
    """A cut through an open box must fill only the 4 mm walls and 4 mm floor, not the cavity."""
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    record = store.build(sid, {**ENVELOPE, "height_mm": 30.0}, "Open box.", HOLLOW, None)
    assert record["status"] == "passed"
    from sketch_to_cad.model_views import section_view
    _, extents = section_view(store.draft_folder(sid, 1) / "export/blank.stl", "y", 0)
    material_mm2 = extents["filled_px"] / extents["px_per_mm"] ** 2
    assert material_mm2 == pytest.approx(40 * 20 - 32 * 16, rel=0.03)    # 288 mm2, the full rectangle is 800


def test_camera_fit_ranks_the_drawn_shape_ahead_of_a_same_size_block(tmp_path):
    """Sketch = outline of an L-block seen from azimuth 30, elevation 25, drawn as strokes."""
    import numpy as np
    from sketch_to_cad.perspective_fit import fit_view, outline, sample_surface
    import cadquery as cq
    def triangles(shape):
        vertices, faces = shape.tessellate(0.1)
        v = np.array([[p.x, p.y, p.z] for p in vertices])
        return v[np.array(faces)]
    l_block = cq.Workplane("XY").box(40, 20, 10, centered=(True, True, False)).union(
        cq.Workplane("XY").box(10, 20, 30, centered=(True, True, False)).translate((15, 0, 0))).val()
    cube = cq.Workplane("XY").box(40, 20, 30, centered=(True, True, False)).val()
    rows, cols = outline(sample_surface(triangles(l_block)), 30, 25, res=400)
    sketch = Image.new("L", (600, 600), 255)
    draw = ImageDraw.Draw(sketch)
    for r, c in zip(rows, cols):
        draw.ellipse((c + 100 - 1, r + 100 - 1, c + 100 + 1, r + 100 + 1), fill=0)
    box = (100 + cols.min(), 100 + rows.min(), 100 + cols.max(), 100 + rows.max())
    right, overlay = fit_view(sketch, box, triangles(l_block))
    wrong, _ = fit_view(sketch, box, triangles(cube))
    assert right["stroke_distance_pct"] < 0.5 < wrong["stroke_distance_pct"]
    assert overlay.startswith(b"\x89PNG")
    with pytest.raises(ValueError, match="object_box"):
        fit_view(sketch, (0, 0, 5, 5), triangles(cube))


def test_camera_is_fitted_once_per_sketch_and_reused(store):
    """Stroke distances of different revisions compare only at the same camera and box."""
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    for _ in range(2):
        assert store.build(sid, ENVELOPE, "A block.", BOX, None)["status"] == "passed"
    box = [95.0, 95.0, 305.0, 205.0]
    image, first, overlay = store.compare(sid, 1, 0, 0, box)
    assert image.startswith(b"\x89PNG") and overlay.startswith(b"\x89PNG")
    assert first["camera"]["fitted_on_revision"] == 1 and first["camera"]["object_box"] == box
    assert 0 <= first["edge_precision"] <= 1 and 0 <= first["edge_recall"] <= 1
    _, second, _ = store.compare(sid, 2, 0, 0)                      # box remembered, camera reused
    assert second["camera"] == first["camera"] and second["stroke_distance_pct"] == first["stroke_distance_pct"]
    _, refit, _ = store.compare(sid, 2, 0, 0, refit_camera=True)
    assert refit["camera"]["fitted_on_revision"] == 2
    assert [row["perspective_camera_from_revision"] for row in store.revisions(sid)] == [1, 2]


PARAMETRIC = "result = cq.Workplane('XY').box(width, 10, height, centered=(True, True, False))"


def test_named_parameters_change_a_size_without_a_rewrite(store):
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    first = store.build(sid, ENVELOPE, "A block.", PARAMETRIC, None, {"width": 40, "height": 20})
    assert first["status"] == "passed" and first["parameters"] == {"width": 40, "height": 20}
    wider = store.change_parameters(sid, 1, {"width": 55}, {"width_mm": 55.0})
    assert wider["status"] == "passed" and wider["dimensions_mm"][0] == pytest.approx(55)
    assert wider["body_code"] == PARAMETRIC and "width 40 -> 55" in wider["plan"]
    assert wider["changed_from"] == {"revision": 1, "parameters": {"width": 55}, "script_body": "identical to revision 1"}
    source = store.revision_source(sid, 2)
    assert source["code"] == PARAMETRIC and source["parameter_line"] == "width = 55.0; height = 20.0"
    assert source["changed_from"]["revision"] == 1 and source["dimensions_mm"][0] == pytest.approx(55)
    assert source["envelope"]["width_x_mm"] == 55 and "width_mm" not in source["envelope"]
    assert "may be outdated" in wider["plan"]
    checked = store.change_parameters(sid, 1, {"width": 45}, {"width_mm": 45.0}, None,
                                      {"symmetry_x": True, "sections": [{"y_mm": 0, "width_mm": 45, "height_mm": 20}]})
    assert checked["status"] == "passed" and checked["shape_checks"]["sections"][0]["width_mm"] == 45
    assert checked["shape_checks_passed"] == "passed: X symmetry, section at Y=0"
    assert first["shape_checks_passed"] == "none given"
    rewritten = store.change_parameters(sid, 1, {"width": 50}, {"width_mm": 50.0}, "A 50 x 10 x 20 block.")
    assert rewritten["plan"].endswith("A 50 x 10 x 20 block.") and "may be outdated" not in rewritten["plan"]
    assert (store.draft_folder(sid, 2) / "model.cadscript").read_text().startswith("width = 55.0; height = 20.0\n")
    with pytest.raises(ValueError, match="Unknown parameter"):
        store.change_parameters(sid, 1, {"depth": 3}, None)
    stale = store.change_parameters(sid, 1, {"width": 60}, None)          # envelope not moved: honest bounds failure
    assert stale["status"] == "failed" and "bounds" in stale["error"]
    broken = store.build(sid, ENVELOPE, "p", "a = 5000\nb = a * 4\n" + PARAMETRIC, None, {"width": 40, "height": 20})
    assert "Line 2: Script numeric value 20000" in broken["error"]       # numbered as Claude wrote it
    for bad in ({"result": 1}, {"Width": 1}, {"w": 20000}):
        with pytest.raises(ValueError):
            store.build(sid, ENVELOPE, "p", PARAMETRIC, None, bad)


def test_visible_edges_follow_creases_and_hide_the_back():
    """A cube seen from a corner shows 9 edges (outline + 3 inner creases), never the 3 hidden ones."""
    import numpy as np
    import cadquery as cq
    from sketch_to_cad.perspective_fit import visible_edges
    vertices, faces = cq.Workplane("XY").box(10, 10, 10).val().tessellate(0.1)
    v = np.array([[p.x, p.y, p.z] for p in vertices])
    points = visible_edges(v[np.array(faces)], 45, 35.26, (100, 100, 400, 400))
    offset = points - (250, 250)                           # the near and the hidden far corner both project here
    radius = np.linalg.norm(offset, axis=1)
    angles = np.degrees(np.arctan2(offset[:, 1], offset[:, 0]))[(radius > 20) & (radius < 90)] % 360
    counts, _ = np.histogram(angles, bins=12, range=(0, 360))
    assert (counts > 10).sum() == 3                        # 3 visible creases leave the corner, not 6


def test_chat_language_reference_has_no_app_proposal_wording():
    """Every chat edit still matches the shared prompt, and no JSON-proposal wording is left."""
    from sketch_to_cad.mcp_server import chat_language_reference, language_reference
    text, smooth = chat_language_reference(), chat_language_reference(smooth_shapes=True)
    for word in ("JSON", "field_pointer", "assumption", "geometry_ir", "blocking question", "schema",
                 "blocks the proposal", "need user review", "founder", "dimensioned mouse", "for a mouse",
                 "dome position", "wheel, button", "Never put a section station"):
        assert word not in smooth
    assert "RESTRICTED CadQuery" in text and "length_y_mm" in text and "smooth_shapes=True" in text
    assert "SMOOTH PRODUCT SHAPES" not in text and "loft stations evenly" not in text
    assert "SMOOTH PRODUCT SHAPES" in smooth and "loft stations evenly" in smooth and "dimensioned curved part" in smooth
    assert len(text) < 0.8 * len(smooth)
    assert language_reference().startswith("CAD rules for this chat")


def test_description_help_example_is_valid():
    from sketch_to_cad.mcp_server import DESCRIPTION_EXAMPLE, _description_help
    from sketch_to_cad.part_description import PartDescription
    PartDescription.model_validate(DESCRIPTION_EXAMPLE)
    assert "FRACTIONS" in _description_help() and "Y LENGTH" in _description_help()


def test_score_survives_open_corners_and_a_box_touching_the_outline():
    """Hand-sketch failures from the chat tests: a corner gap wider than the 3 px bridge, and a view box
    drawn so tight that the outline touches its edge. Both used to leave a sliver (IoU 0.23 and 0.002)."""
    import numpy as np
    from sketch_to_cad.fidelity import drawn_silhouette
    image = Image.new("L", (400, 300), 255)
    draw = ImageDraw.Draw(image)
    draw.line([(100, 100), (290, 100)], fill=0, width=3)              # top edge stops 10 px short of the corner
    draw.line([(300, 110), (300, 200), (100, 200), (100, 100)], fill=0, width=3)
    gap = drawn_silhouette(image, (80, 80, 320, 220), strip_crossing=True)
    tight = drawn_silhouette(image, (99, 99, 302, 202), strip_crossing=True)
    for mask in (gap, tight):
        assert 0.9 * 200 * 100 < mask.sum() < 1.1 * 203 * 103, mask.sum()


def test_failed_symmetry_says_how_much_and_where(store):
    """A one-sided boss: the error names the mirror plane, the unmatched volume and its location."""
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    code = BOX + "\nresult = result.union(cq.Workplane('XY').box(4, 4, 4).translate((22, 0, 10)))"
    record = store.build(sid, {**ENVELOPE, "width_mm": 44.0, "center_x_mm": 2.0}, "p", code, {"symmetry_x": True, "sections": []})
    assert record["status"] == "failed"
    assert "Mirror plane X = 2" in record["error"] and "mm3" in record["error"] and "within X" in record["error"]
    from sketch_to_cad.mcp_server import ShapeChecks
    assert "X = center_x_mm" in ShapeChecks.model_json_schema()["properties"]["symmetry_x"]["description"]


def test_silent_mirror_failure_is_never_reported_as_asymmetry(monkeypatch):
    """Smooth lofts made the kernel's mirror cut return the whole body (overlap 0): the check said
    "100 % asymmetric". Simulated here on a symmetric block: it must say "could not be measured"."""
    import cadquery as cq
    from sketch_to_cad.script_ir import ScriptModel
    from sketch_to_cad.script_language import Interpreter
    from sketch_to_cad.script_validation import validate_script_shape
    shape = Interpreter().run(BOX)
    spec = ScriptModel.model_validate({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                       "coordinate_system": "xy_centered_z_positive", **ENVELOPE, "plan": "p",
                                       "code": BOX, "shape_checks": {"symmetry_x": True}})
    validate_script_shape(shape, spec)                                  # the real comparison passes
    empty = cq.Workplane("XY").box(1, 1, 1).val().cut(cq.Workplane("XY").box(2, 2, 2).val())
    monkeypatch.setattr(cq.Shape, "cut", lambda self, *others, **kw: self)
    monkeypatch.setattr(cq.Shape, "intersect", lambda self, *others, **kw: empty)
    with pytest.raises(ValueError, match="could not be measured exactly") as error:
        validate_script_shape(shape, spec)
    assert "asymmetric shape" not in str(error.value) and "found no asymmetry" in str(error.value)


def test_chat_drafts_are_scored_against_the_benchmark_reference_offline(store, project):
    """scripts/score_chat_runs.py: a draft identical to the reference scores IoU 1; non-benchmark sketches skip."""
    import importlib.util
    import shutil
    spec = importlib.util.spec_from_file_location("score_chat_runs", Path(__file__).parents[1] / "scripts/score_chat_runs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    assert store.build(sid, ENVELOPE, "A block.", BOX, None)["status"] == "passed"
    (project / "examples/benchmarks").mkdir(parents=True)
    shutil.copy(store.draft_folder(sid, 1) / "export/blank.step", project / "reference.step")
    for name in module.MANIFESTS:
        (project / name).write_text(json.dumps({"block": {"file": "inbox/block.png", "reference_step": "reference.step"}}))
    rows = module.score_runs(store, root=project)
    assert len(rows) == 1 and rows[0]["benchmark"] == "block" and rows[0]["iou_aligned"] == pytest.approx(1, abs=1e-6)
    assert (store.root / "chat_benchmark.json").is_file()
    assert rows[0]["best_turn_iou"] == pytest.approx(1, abs=1e-6) and rows[0]["reference_library"] is False
    turned = module.compare_files(project / "reference.step", project / "reference.step", turn_z=90)
    assert turned["aligned"]["iou"] < 0.9 and turned["candidate_size_mm"][:2] == pytest.approx([10, 40])


def test_chat_builds_queue_for_the_cad_worker_instead_of_failing():
    """Several chats at once share one CAD worker: a waiting build gets the slot when it is freed."""
    import threading
    import time
    from sketch_to_cad import script_runner
    held = script_runner._acquire_machine_slot()
    threading.Timer(1.0, lambda: script_runner._release_machine_slot(held)).start()
    start = time.monotonic()
    script_runner._release_machine_slot(script_runner._acquire_machine_slot(wait_seconds=10))
    assert 0.8 < time.monotonic() - start < 5
    held = script_runner._acquire_machine_slot()
    try:
        with pytest.raises(ValueError, match="Another CAD script"):
            script_runner._acquire_machine_slot()                       # the web app still refuses at once
    finally:
        script_runner._release_machine_slot(held)


def test_revision_choice_rule_is_given_with_instructions_and_revision_list(store, monkeypatch):
    from sketch_to_cad import mcp_server
    monkeypatch.setattr(mcp_server, "store", store)
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    rows = mcp_server.list_revisions(sid)
    assert rows[0] == mcp_server.CHOOSING and "written dimensions" in rows[0] and rows[1] == "No drafts yet."
    assert mcp_server.CHOOSING in mcp_server.INSTRUCTIONS


def test_outer_shape_score_ignores_hollow_versus_solid_but_not_outside_size():
    """outer_shape_iou fills cavities no main view sees into: a 2 mm open-top shell of the right outside
    scores 1.0 against the solid (its volume IoU is low), a 20 % shorter solid scores about 0.8, and a
    through-hole along Z stays visible in the top view."""
    import cadquery as cq
    from sketch_to_cad.reference_score import compare
    solid = cq.Workplane().box(60, 40, 100).val()
    shell = compare(cq.Workplane().box(60, 40, 100).faces(">Z").shell(-2).val(), solid)
    assert shell["outer_shape_iou"] > 0.99 and shell["aligned"].get("sampled_iou", shell["aligned"]["iou"]) < 0.3
    assert abs(compare(cq.Workplane().box(60, 40, 80).val(), solid)["outer_shape_iou"] - 0.8) < 0.02
    plate = cq.Workplane().box(60, 60, 20).val()
    holed = compare(cq.Workplane().box(60, 60, 20).faces(">Z").workplane().hole(30).val(), plate)
    assert abs(holed["outer_shape_iou"] - (1 - 3.14159 * 15 ** 2 / 3600)) < 0.02
