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
    assert store.compare(sid, 1, 0, 0).startswith(b"\x89PNG")
    assert store.revisions(sid)[0]["accepted"] is False
    assert "description" not in json.dumps(store.revisions(sid))
    saved = store.save_description(sid, DESCRIPTION)
    assert saved["revision"] == 1 and saved["author"] == "chat"
    assert store.save_description(sid, DESCRIPTION)["revision"] == 2
    with pytest.raises(ValueError, match="Description not saved"):
        store.save_description(sid, {**DESCRIPTION, "code": "x"})


def test_failures_are_recorded_and_never_exported(store, monkeypatch):
    sid = store.load_sketch("inbox/block.png")[0]["sketch_id"]
    unsafe = store.build(sid, ENVELOPE, "p", "import os\nresult = os.system('calc')", None)
    assert unsafe["status"] == "failed" and unsafe["stage"] == "static"
    wrong = store.build(sid, {**ENVELOPE, "depth_mm": 25.0}, "p", BOX, None)
    assert wrong["status"] == "failed" and wrong["stage"] == "cad" and "bounds" in wrong["error"]
    for revision in (1, 2):
        assert not (store.draft_folder(sid, revision) / "export").exists()
        with pytest.raises(ValueError):
            store.render(sid, revision, 0, 0)
        with pytest.raises(ValueError, match="passed"):
            store.acceptance_link(sid, revision)
    monkeypatch.setattr(mcp_drafts, "MAX_BUILDS_PER_SKETCH", 2)
    with pytest.raises(ValueError, match="limit of 2"):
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
        assert client.get(f"/api/mcp/{sid}/1/blank.step").status_code == 400
        assert client.get(f"/api/mcp/{'0' * 32}/1").status_code == 400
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


def test_mcp_protocol_surface(store, monkeypatch):
    from mcp.client import Client
    monkeypatch.setattr(mcp_server, "store", store)

    async def run():
        async with Client(mcp_server.mcp) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) == {"language_reference", "list_inbox", "load_sketch", "set_scale_and_views",
                                  "save_description", "build_draft", "render_view", "compare_with_sketch",
                                  "list_revisions", "request_acceptance"}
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
