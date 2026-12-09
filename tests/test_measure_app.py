"""Measuring step in the showcase app: local measuring, validation and AI-prompt evidence. No real requests."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.script_prompt import measured_prompt, script_prompt
from sketch_to_cad.showcase import create_app
from test_claude_provider import FAKE_KEY, fake_factory, message

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "examples/benchmarks/rough_manifest.json").read_text(encoding="utf-8"))
NAMES = {"front": "front", "side": "right_side", "top": "top"}


def clicks(key, pad=12):
    """What a careful user would click on a benchmark drawing: its first printed dimension, padded view boxes."""
    entry = MANIFEST[key]
    dim = entry["dimensions"][0]
    views = [{"view": NAMES[name], "box": [b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad]}
             for name, b in entry["view_boxes"].items()]
    return ROOT / entry["file"], {"known_p1": dim["p1"], "known_p2": dim["p2"], "known_mm": dim["value_mm"],
                                  "known_label": "overall width", "views": views}


@pytest.fixture
def client(tmp_path):
    app_client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1")
    app_client.headers["x-showcase-token"] = app_client.get("/api/config").json()["token"]
    return app_client


def post_measure(client, path, request):
    with path.open("rb") as f:
        return client.post("/api/measure", data={"request": json.dumps(request)},
                           files={"file": (path.name, f, "image/png")})


def test_measure_endpoint_reads_a_wobbly_sketch_from_one_known_size(client):
    path, request = clicks("05-sketch")
    response = post_measure(client, path, request)
    assert response.status_code == 200, response.text
    views = response.json()["views"]
    assert set(views) == {"front", "right_side", "top"}
    assert abs(views["front"]["width_mm"] - 100) < 1.5 and abs(views["front"]["height_mm"] - 70) < 1.5
    assert abs(views["right_side"]["width_mm"] - 80) < 1.5
    assert len(views["front"]["stations"]) == 19


@pytest.mark.parametrize("change, expected", [
    ({"known_mm": 0}, "invalid"),
    ({"views": []}, "invalid"),
    ({"views": [{"view": "front", "box": [0, 0, 100, 100]}, {"view": "front", "box": [200, 0, 300, 100]}]}, "once"),
    ({"views": [{"view": "front", "box": [0, 0, 10, 10]}]}, "20 px"),
    ({"views": [{"view": "back", "box": [0, 0, 100, 100]}]}, "invalid"),
    ({"width_mm": 99}, "invalid"),                       # numbers from the browser are never accepted
    ({"known_p2": [MANIFEST["05-sketch"]["dimensions"][0]["p1"][0] + 2, MANIFEST["05-sketch"]["dimensions"][0]["p1"][1]]},
     "5 px"),
    ({"views": [{"view": "front", "box": [5, 5, 60, 60]}]}, "No clear outline"),
    ({"views": [{"view": "front", "box": [0, 0, 99999, 99999]}]}, "invalid"),
])
def test_bad_measuring_input_is_refused_with_a_clear_reason(client, change, expected):
    path, request = clicks("05-sketch")
    response = post_measure(client, path, {**request, **change})
    assert response.status_code == 400 and expected in response.json()["detail"]


def test_measurements_are_only_for_ai_scripting_modes(client):
    path, request = clicks("05-sketch")
    with path.open("rb") as f:
        response = client.post("/api/interpret", data={"mode": "mock", "measurements": json.dumps(request)},
                               files={"file": (path.name, f, "image/png")})
    assert response.status_code == 400 and "scripting" in response.json()["detail"]


def test_prompt_is_unchanged_without_measurements():
    assert measured_prompt(None) == script_prompt()


def test_claude_receives_server_measured_evidence_and_review_records_it(client, tmp_path, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})
    calls = []
    monkeypatch.setattr("anthropic.Anthropic", fake_factory(calls, response=message()))
    path, request = clicks("05-sketch")
    with path.open("rb") as f:
        response = client.post("/api/interpret", data={"mode": "claude_script", "allow_api": "true",
                                                       "measurements": json.dumps(request)},
                               files={"file": (path.name, f, "image/png")})
    assert response.status_code == 200, response.text
    assert len(calls) == 1                                   # exactly one simulated request
    prompt = calls[0]["request"]["messages"][0]["content"][-1]["text"]
    assert prompt.startswith(script_prompt()) and "SCALED-FROM-SKETCH MEASUREMENTS" in prompt
    assert "100 mm (overall width), which is EXACT" in prompt and "FRONT (seen from -Y)" in prompt
    # Lessons from the paid comparison: round design values, inner features not "scaled", no smooth lofts
    assert "nearest round" in prompt and "NOT measured" in prompt and "RULED loft" in prompt
    assert "+/-1 mm" in prompt and "whole or half mm" not in prompt
    evidence = response.json()["review"]["interpretation"]["evidence"]
    measured = [e for e in evidence if e["source"] == "sketch_measurement"]
    assert len(measured) == 4 and "100 mm" in measured[0]["description"]
    saved = json.loads((tmp_path / response.json()["session_id"] / "sketch_measurement.json").read_text(encoding="utf-8"))
    assert saved["request"]["known_mm"] == 100 and set(saved["result"]["views"]) == {"front", "right_side", "top"}
    assert FAKE_KEY not in response.text


def test_bad_measurements_stop_before_any_ai_request(client, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})
    calls = []
    monkeypatch.setattr("anthropic.Anthropic", fake_factory(calls, response=message()))
    path, request = clicks("05-sketch")
    request["views"] = [{"view": "front", "box": [5, 5, 60, 60]}]
    with path.open("rb") as f:
        response = client.post("/api/interpret", data={"mode": "claude_script", "allow_api": "true",
                                                       "measurements": json.dumps(request)},
                               files={"file": (path.name, f, "image/png")})
    assert response.status_code == 400 and calls == []


def test_generate_scores_the_model_against_the_boxed_views(client, tmp_path, monkeypatch):
    """Free local step after Generate: outline match per boxed view, saved beside the export."""
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})
    monkeypatch.setattr("anthropic.Anthropic", fake_factory([], response=message()))
    path, request = clicks("05-sketch")
    with path.open("rb") as f:
        created = client.post("/api/interpret", data={"mode": "claude_script", "allow_api": "true",
                                                      "measurements": json.dumps(request)},
                              files={"file": (path.name, f, "image/png")}).json()
    session, review = created["session_id"], created["review"]
    confirmed = client.post(f"/api/sessions/{session}/confirm", json={
        "revision": review["revision"], "digest": review["digest"], "confirmed": True,
        "accepted_assumptions": [a["item_id"] for a in review["interpretation"]["assumptions"]]})
    assert confirmed.status_code == 200, confirmed.text
    generated = client.post(f"/api/sessions/{session}/generate")
    assert generated.status_code == 200, generated.text
    fidelity = generated.json()["drawing_fidelity"]
    assert set(fidelity["views"]) == {"FRONT (seen from -Y)", "RIGHT SIDE (seen from +X)", "TOP (seen from +Z)"}
    front = fidelity["views"]["FRONT (seen from -Y)"]
    assert 0 < front["iou"] < 0.9 and front["drawn_size_mm"][0] == pytest.approx(100, abs=2)   # simulated script is not this part
    prefix = f"/api/sessions/{session}/exports/{generated.json()['run']}"
    assert client.get(prefix + "/drawing_fidelity.png").content.startswith(b"\x89PNG")
    assert client.get(prefix + "/drawing_fidelity.json").json() == fidelity
