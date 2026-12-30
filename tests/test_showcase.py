"""Showcase app: local guards, mock review flow, confirmation and exports (no AI requests)."""
from copy import deepcopy
import json
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.interpretation import MockProvider
from sketch_to_cad.review_workflow import create_session
from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).parents[1]


def saved_session(storage, provider):
    """A review session saved as the app saves it, from a preset instead of a paid request."""
    folder = storage / uuid.uuid4().hex
    folder.mkdir(parents=True)
    drawing = folder / "drawing.png"
    drawing.write_bytes((ROOT / "examples/drawings/mock_enclosure.png").read_bytes())
    return {"session_id": folder.name, "review": create_session(folder / "review.sqlite", drawing, provider)}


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
    for page in ("/project", "/settings", "/mcp-results"):
        assert client.get(page).status_code == 200


def test_state_changes_require_same_origin_token_and_ai_consent(client, monkeypatch):
    drawing = {"file": ("part.png", (ROOT / "examples/drawings/mock_enclosure.png").read_bytes(), "image/png")}
    assert client.post("/api/interpret", files=drawing).status_code == 403
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {})
    for url in ("/api/interpret", "/api/describe"):
        response = post(client, url, files=drawing, data={"allow_api": "false"})
        assert response.status_code == 400 and "consent" in response.text


def test_demo_features_are_gone(client):
    for url in ("/api/sample", "/api/mouse-concept"):
        assert client.get(url).status_code == 404
    assert post(client, "/api/mouse-loft-proposal").status_code == 404
    # The old preset switch is ignored: without a drawing nothing is made.
    assert post(client, "/api/interpret", data={"mode": "mock", "use_sample": "true"}).status_code == 400
    assert client.get("/api/projects").json() == []


class PresetFromClaude(MockProvider):
    def interpret(self, drawing):
        proposal = super().interpret(drawing)
        return proposal.model_copy(update={"provider": "claude-script:test", "summary": "Proposed solid model of an enclosure blank, 100 mm wide."})


def test_projects_are_listed_renamed_and_archived_without_deleting(client, tmp_path):
    storage = tmp_path / "showcase"
    made = saved_session(storage, PresetFromClaude("enclosure"))
    saved_session(storage, MockProvider("enclosure"))                      # an old demo session: kept, not listed
    (storage / ("a" * 32)).mkdir()
    (storage / ("a" * 32) / "review.sqlite").write_bytes(b"not a database")
    listed = {p["kind"]: p for p in client.get("/api/projects").json()}
    assert len(client.get("/api/projects").json()) == 2 and listed["damaged"]["stage"] == "damaged"
    assert (listed["session"]["id"], listed["session"]["name"], listed["session"]["stage"]) == (made["session_id"], "Enclosure blank", "review")
    url = f"/api/projects/session/{made['session_id']}"
    assert client.post(url, json={"name": "x"}).status_code == 403
    assert post(client, url, json={"name": "  My \n box "}).json()["name"] == "My box"
    assert post(client, url, json={"name": " \n "}).status_code == 400
    assert post(client, url, json={"archived": True}).json()["archived"]
    again = client.get(url).json()
    assert (again["name"], again["archived"]) == ("My box", True) and (storage / made["session_id"] / "review.sqlite").is_file()
    assert client.get("/api/projects/session/../x").status_code == 404 and client.get("/api/projects/other/" + made["session_id"]).status_code == 404


def test_old_links_open_the_project_page(client):
    answer = client.get("/?session=" + "b" * 32, follow_redirects=False)
    assert answer.status_code == 307 and answer.headers["location"] == "/project?session=" + "b" * 32
    assert client.get("/?session=//evil.example", follow_redirects=False).status_code == 200


def test_connection_check_is_free_and_hides_the_key(client, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.showcase.settings", lambda: {})
    assert post(client, "/api/check-connection").status_code == 400
    monkeypatch.setattr("sketch_to_cad.showcase.settings", lambda: {"ANTHROPIC_API_KEY": "test-secret"})
    calls = []

    class Models:
        def list(self, limit):
            calls.append(limit)
            if len(calls) > 1:
                raise type("Refused", (Exception,), {"status_code": 401})("test-secret")
    monkeypatch.setattr("anthropic.Anthropic", lambda **options: type("Client", (), {"models": Models()})())
    assert post(client, "/api/check-connection").json() == {"ok": True}
    refused = post(client, "/api/check-connection")
    assert refused.status_code == 400 and "rejected" in refused.text and "test-secret" not in refused.text


def test_browser_review_confirm_generate_downloads_and_mesh(client, tmp_path):
    created = saved_session(tmp_path / "showcase", MockProvider("enclosure"))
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


def test_browser_revision_and_missing_question_gate(client, tmp_path):
    created = saved_session(tmp_path / "showcase", MockProvider("missing_depth"))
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
