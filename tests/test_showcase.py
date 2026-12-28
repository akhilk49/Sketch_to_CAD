"""Showcase app: local guards, mock review flow, confirmation and exports (no AI requests)."""
from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).parents[1]


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "showcase")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client


def post(client, url, **kwargs):
    token = client.get("/api/config").json()["token"]
    return client.post(url, headers={"X-Showcase-Token": token}, **kwargs)


def test_browser_shell_and_no_secret_disclosure(client, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.showcase.settings", lambda: {"ANTHROPIC_API_KEY": "test-secret", "CLAUDE_MODEL": "claude-test"})
    assert client.get("/").status_code == 200
    config = client.get("/api/config")
    assert config.json()["claude_configured"] and config.json()["claude_model"] == "claude-test"
    assert "test-secret" not in config.text
    assert client.get("/.env").status_code == 404
    assert client.get("/api/sample").headers["content-type"] == "image/png"


def test_state_changes_require_same_origin_token_and_ai_consent(client, monkeypatch):
    assert client.post("/api/interpret", data={"mode": "mock", "use_sample": "true"}).status_code == 403
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {})
    response = post(client, "/api/interpret", data={"mode": "claude_script", "use_sample": "true", "allow_api": "false"})
    assert response.status_code == 400
    assert "consent" in response.text


@pytest.mark.parametrize("mode", ["gemini", "gemini_script"])
def test_removed_gemini_modes_are_refused_before_any_request(client, mode):
    response = post(client, "/api/interpret", data={"mode": mode, "use_sample": "true", "allow_api": "true"})
    assert response.status_code == 400 and "Choose Claude" in response.text
    ui = client.get("/assets/index.html").text + client.get("/assets/app.js").text
    assert 'value="gemini' not in ui and "Gemini ·" not in ui


def test_browser_review_confirm_generate_downloads_and_mesh(client):
    created = post(client, "/api/interpret", data={"mode": "mock", "use_sample": "true"}).json()
    session = created["session_id"]
    review = created["review"]
    prefix = f"/api/sessions/{session}"
    assert post(client, prefix+"/generate").status_code == 400
    body = {"revision": review["revision"], "digest": review["digest"],
            "accepted_assumptions": [a["item_id"] for a in review["interpretation"]["assumptions"]], "confirmed": True}
    assert post(client, prefix+"/confirm", json=dict(body, confirmed=False)).status_code == 422
    assert post(client, prefix+"/confirm", json=body).json()["generation_allowed"]
    generated = post(client, prefix+"/generate")
    assert generated.status_code == 200
    run = generated.json()["run"]
    exported = prefix+f"/exports/{run}"
    assert client.get(exported+"/blank.step").status_code == 200
    assert client.get(exported+"/blank.stl").status_code == 200
    assert len(client.get(exported+"/mesh").json()["positions"]) > 100
    assert client.get(exported+"/.env").status_code == 404
    latest = client.get(prefix+"/latest-model").json()                 # what a reopened review shows
    assert (latest["run"], latest["revision"]) == (run, review["revision"])
    assert latest["report"]["cad"]["volume_mm3"] == generated.json()["report"]["cad"]["volume_mm3"]
    assert client.get("/api/sessions/invalid").status_code == 404


def test_browser_revision_and_missing_question_gate(client):
    created = post(client, "/api/interpret", data={"mode": "missing_depth", "use_sample": "true"}).json()
    prefix = f"/api/sessions/{created['session_id']}"
    assert created["review"]["blockers"]
    assert client.get(prefix+"/latest-model").json() == {"run": None}
    ir = deepcopy(created["review"]["interpretation"]["geometry_ir"])
    ir["depth_mm"] = 25
    corrected = post(client, prefix+"/revise", json={"geometry_ir": ir, "answers": {"base_depth": "25 mm"}}).json()
    assert corrected["ready_for_confirmation"]
    assert not corrected["generation_allowed"]
    old = created["review"]
    assert post(client, prefix+"/confirm", json={"revision": old["revision"], "digest": old["digest"],
                                              "accepted_assumptions": [a["item_id"] for a in old["interpretation"]["assumptions"]], "confirmed": True}).status_code == 400
