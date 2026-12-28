"""Offline Claude adapter tests with a simulated Anthropic client. No real requests."""
import base64
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.claude_provider import (ClaudeRepairProvider, ClaudeScriptProvider, claude_schema,
                                           safe_claude_error)
from sketch_to_cad.ai_repair import repair_provider_for, repair_session, repair_status
from sketch_to_cad.script_prompt import normalize_script_response, script_prompt, script_response_schema
from sketch_to_cad.interpretation import read_drawing
from sketch_to_cad.review_workflow import create_session, review_session
from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/drawings/computer_mouse_concept.png"
FAKE_KEY = "sk-ant-api03-FAKEKEYFORTESTS0123456789"
BASE = "result=cq.Workplane('XY').box(20,30,10,centered=(True,True,False))"
REPAIRED = BASE + ".faces('>Z').workplane().hole(2)"


def raw(code=BASE):
    return {"summary": "SIMULATED Claude response, no real inference",
            "geometry_ir": {"width_mm": 20, "height_mm": 30, "depth_mm": 10, "plan": "Offline test.", "code": code,
                            "shape_checks": {"symmetry_x": True, "sections": []}},
            "evidence": [{"field_pointer": "/width_mm", "description": "simulated"}], "questions": [],
            "assumptions": [{"item_id": "a1", "text": "Simulated.", "field_pointer": "/plan"}]}


def message(payload=None, stop="end_turn", text=None, category=None):
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""),
                 SimpleNamespace(type="text", text=text if text is not None else json.dumps(payload or raw()))],
        stop_reason=stop, stop_details=SimpleNamespace(category=category),
        usage=SimpleNamespace(input_tokens=3100, output_tokens=2400, cache_read_input_tokens=0,
                              cache_creation_input_tokens=0))


def fake_factory(calls, response=None, error=None):
    def factory(**kwargs):
        calls.append({"client": kwargs})

        def create(**request):
            calls[-1]["request"] = request
            if error is not None:
                raise error
            return response or message()
        return SimpleNamespace(messages=SimpleNamespace(create=create), models=SimpleNamespace(list=lambda **_: []))
    return factory


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})


def test_consent_and_key_are_required(monkeypatch):
    with pytest.raises(ValueError, match="consent"):
        ClaudeScriptProvider()
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {})
    with pytest.raises(ValueError, match="configure_claude.py"):
        ClaudeScriptProvider(allow_api=True)


def test_request_sends_actual_image_prompt_and_schema_once_without_retries(key):
    calls = []
    result = ClaudeScriptProvider(allow_api=True, client_factory=fake_factory(calls)).interpret(read_drawing(SOURCE))
    assert len(calls) == 1
    assert calls[0]["client"] == {"api_key": FAKE_KEY, "timeout": 240, "max_retries": 0}
    request = calls[0]["request"]
    assert request["model"] == "claude-opus-5-5" and request["max_tokens"] == 32768
    content = request["messages"][0]["content"]
    assert base64.standard_b64decode(content[0]["source"]["data"]) == SOURCE.read_bytes()
    assert content[0]["source"]["media_type"] == "image/png" and len(content) == 2
    assert content[1]["text"] == script_prompt() and FAKE_KEY not in content[1]["text"]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["effort"] == "high"
    assert "thinking" not in request and "tool_choice" not in request
    assert result.provider == "claude-script:claude-opus-5-5"
    assert all(e.source == "claude_vision" for e in result.evidence)


def test_schema_uses_anyof_instead_of_type_lists():
    def walk(node):
        if isinstance(node, dict):
            assert not isinstance(node.get("type"), list)
            if node.get("type") == "object":
                assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    schema = claude_schema(script_response_schema())
    walk(schema)
    height = schema["properties"]["geometry_ir"]["properties"]["height_mm"]
    assert {o["type"] for o in height["anyOf"]} == {"number", "null"} and "Y length" in height["description"]


def test_older_models_do_not_receive_effort(key):
    calls = []
    ClaudeScriptProvider(allow_api=True, model="claude-haiku-4-5", client_factory=fake_factory(calls)).interpret(read_drawing(SOURCE))
    assert "effort" not in calls[0]["request"]["output_config"]


class FakeStatusError(Exception):
    def __init__(self, status_code, message):
        super().__init__("raw SDK text must never be shown " + FAKE_KEY)
        self.status_code = status_code
        self.body = {"type": "error", "error": {"type": "x", "message": message}}


@pytest.mark.parametrize("code, status", [(529, "provider_unavailable"), (429, "provider_unavailable"),
                                          (503, "provider_unavailable"), (400, "failed"), (401, "key_rejected")])
def test_api_errors_are_redacted_and_busy_codes_flagged(key, code, status):
    calls = []
    provider = ClaudeScriptProvider(allow_api=True, client_factory=fake_factory(
        calls, error=FakeStatusError(code, f"Overloaded; key {FAKE_KEY} see https://example.com/x x-api-key: abc")))
    with pytest.raises(ValueError) as error:
        provider.interpret(read_drawing(SOURCE))
    text = str(error.value)
    assert f"status {code}" in text and FAKE_KEY not in text and "raw SDK" not in text
    assert "[REDACTED]" in text and "[URL omitted]" in text and "[credential omitted]" in text
    assert provider.last_request_metrics["status"] == status and provider.last_request_metrics["http_status"] == code


def test_timeout_and_network_messages():
    import anthropic
    import httpx2
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    assert "did not answer within 240 seconds" in safe_claude_error(anthropic.APITimeoutError(request=request), FAKE_KEY)
    assert "network error" in safe_claude_error(anthropic.APIConnectionError(request=request), FAKE_KEY)


@pytest.mark.parametrize("response, expected", [
    (message(stop="refusal", text="", category="cyber"), "declined this request (category: cyber). No fallback"),
    (message(stop="max_tokens", text='{"summary": "cut'), "32768-token output limit and was cut off (2400 output"),
    (message(text="not json"), "not valid JSON"),
])
def test_unusable_replies_are_rejected_with_reasons(key, response, expected):
    provider = ClaudeScriptProvider(allow_api=True, client_factory=fake_factory([], response=response))
    with pytest.raises(ValueError, match="Claude replied, but the proposal was rejected") as error:
        provider.interpret(read_drawing(SOURCE))
    assert expected in str(error.value)
    assert provider.last_request_metrics["status"] == "rejected"


@pytest.fixture
def claude_session(tmp_path):
    folder = tmp_path / ("c" * 32)
    folder.mkdir()
    drawing = folder / "drawing.png"
    drawing.write_bytes(SOURCE.read_bytes())

    class Initial:
        def interpret(self, source):
            return normalize_script_response(json.dumps(raw()), "claude-opus-5-5", provider_prefix="claude-script",
                                             evidence_source="claude_vision")
    path = folder / "review.sqlite"
    create_session(path, drawing, Initial())
    return path


def test_claude_sessions_are_repaired_by_claude_with_the_same_contract(claude_session, key, monkeypatch):
    calls = []
    monkeypatch.setattr("anthropic.Anthropic", fake_factory(calls, response=message(raw(REPAIRED))))
    assert repair_provider_for(review_session(claude_session)) is ClaudeRepairProvider
    review = review_session(claude_session)
    result = repair_session(claude_session, review["revision"], review["digest"], "Add the hole.", allow_api=True)
    assert result["review"]["interpretation"]["provider"] == "claude-script-repair:claude-opus-5-5"
    assert result["review"]["interpretation"]["summary"].startswith("AI REPAIR PROPOSAL: ")
    assert not result["review"]["generation_allowed"] and result["repair_status"]["attempts_used"] == 1
    request = calls[-1]["request"]
    assert request["output_config"]["effort"] == "medium"
    assert "REPAIR TASK" in request["messages"][0]["content"][-1]["text"]


def test_claude_repair_cannot_change_confirmed_dimensions(claude_session, key, monkeypatch):
    changed = raw(REPAIRED)
    changed["geometry_ir"]["width_mm"] = 21
    monkeypatch.setattr("anthropic.Anthropic", fake_factory([], response=message(changed)))
    review = review_session(claude_session)
    with pytest.raises(ValueError, match="overall X width from 20 mm to 21 mm"):
        repair_session(claude_session, review["revision"], review["digest"], "Fix", allow_api=True)
    assert review_session(claude_session)["revision"] == 1


def test_overloaded_claude_repair_is_not_counted(claude_session, key, monkeypatch):
    monkeypatch.setattr("anthropic.Anthropic", fake_factory([], error=FakeStatusError(529, "Overloaded")))
    review = review_session(claude_session)
    with pytest.raises(ValueError, match="Anthropic refused the request because it was busy"):
        repair_session(claude_session, review["revision"], review["digest"], "Fix", allow_api=True)
    assert repair_status(claude_session)["attempts_used"] == 0


@pytest.mark.parametrize("provider", ["gemini-script:gemini-3.6-flash", "gemini-script-repair:x", "mock:enclosure"])
def test_sessions_not_created_by_claude_cannot_be_ai_repaired(provider):
    with pytest.raises(ValueError, match="only for sessions created by Claude"):
        repair_provider_for({"interpretation": {"provider": provider}})


def test_two_images_are_sent_when_model_views_exist(key):
    calls = []
    old = normalize_script_response(json.dumps(raw()), "claude-opus-5-5", provider_prefix="claude-script",
                                    evidence_source="claude_vision")
    context = {"previous_interpretation": old.model_dump(mode="json"), "user_feedback": "x", "cad_error": None}
    ClaudeRepairProvider(context=context, model_views=b"\x89PNGfake-views", allow_api=True,
                         client_factory=fake_factory(calls, response=message(raw(REPAIRED)))).interpret(read_drawing(SOURCE))
    content = calls[0]["request"]["messages"][0]["content"]
    assert [b["type"] for b in content] == ["image", "image", "text"]
    assert base64.standard_b64decode(content[1]["source"]["data"]) == b"\x89PNGfake-views"


def test_showcase_reports_claude_configuration_and_requires_consent(tmp_path, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.showcase.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})
    monkeypatch.setattr("sketch_to_cad.claude_provider.settings", lambda: {"ANTHROPIC_API_KEY": FAKE_KEY})
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1")
    config = client.get("/api/config").json()
    assert config["claude_configured"] is True and config["claude_model"] == "claude-opus-5-5"
    assert FAKE_KEY not in json.dumps(config)
    headers = {"x-showcase-token": config["token"]}
    with SOURCE.open("rb") as f:
        response = client.post("/api/interpret", headers=headers, data={"mode": "claude_script", "allow_api": "false"},
                               files={"file": ("mouse.png", f, "image/png")})
    assert response.status_code == 400 and "consent" in response.json()["detail"]
    assert "claude_script" in (ROOT / "showcase-ui/index.html").read_text(encoding="utf-8")


def test_ui_files_are_revalidated_so_new_modes_are_never_served_stale(tmp_path):
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1")
    for path in ("/", "/assets/app.js", "/assets/style.css"):
        assert client.get(path).headers.get("cache-control") == "no-cache"
    assert "cache-control" not in client.get("/api/config").headers
    assert "claude_script" in client.get("/assets/app.js").text
