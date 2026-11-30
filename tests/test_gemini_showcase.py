from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from sketch_to_cad.gemini_provider import GeminiProvider, normalize_response, response_schema, safe_api_error
from sketch_to_cad.interpretation import read_drawing
from sketch_to_cad.showcase import create_app

ROOT = Path(__file__).parents[1]


@pytest.fixture
def response_data():
    ir = json.loads((ROOT / "examples/current_model_v2.json").read_text())
    for feature in ir["features"]:
        feature.pop("face")
        for key in ("diameter_mm", "width_mm", "height_mm", "depth_mm"):
            feature.setdefault(key, None)
    return {"summary": "AI observation of a dimensioned enclosure drawing.",
            "geometry_ir": {key: ir[key] for key in ("width_mm", "height_mm", "depth_mm", "corner_radius_mm", "features")},
            "evidence": [{"field_pointer": "/width_mm", "description": "Width label reads 100 mm."}],
            "assumptions": [], "questions": []}


def test_gemini_normalizes_to_existing_ir_without_preset(response_data):
    from sketch_to_cad.ir import parse_spec
    response_data["geometry_ir"]["depth_mm"] = 20
    result = normalize_response(json.dumps(response_data), "test-model")
    spec = parse_spec(json.dumps(result.geometry_ir))
    assert spec.depth_mm == 20
    assert result.provider == "gemini:test-model"
    assert result.evidence[0].source == "gemini_vision"
    assert result.assumptions[-1].item_id == "engine_coordinate_convention"
    assert response_schema()["additionalProperties"] is False


def test_missing_information_remains_null_and_blocks_review(response_data, tmp_path):
    from sketch_to_cad.review_workflow import create_session
    response_data["geometry_ir"]["depth_mm"] = None
    response_data["questions"] = [{"item_id": "depth", "text": "Specify depth", "field_pointer": "/depth_mm"}]
    class Provider:
        def interpret(self, drawing):
            return normalize_response(json.dumps(response_data), "test")
    review = create_session(tmp_path / "review.sqlite", ROOT / "examples/drawings/mock_enclosure.png", Provider())
    assert review["blockers"]
    assert not review["generation_allowed"]


@pytest.mark.parametrize("mistake", ["operation", "code", "extra_dim", "approval"])
def test_untrusted_provider_output_cannot_add_executable_or_unknown_fields(response_data, mistake):
    if mistake == "operation":
        response_data["geometry_ir"]["features"][0]["operation"] = "execute_python"
    elif mistake == "code":
        response_data["geometry_ir"]["features"][0]["code"] = "print('untrusted')"
    elif mistake == "extra_dim":
        response_data["geometry_ir"]["features"][0]["width_mm"] = 5
    else:
        response_data["approved"] = True
    with pytest.raises(ValueError):
        normalize_response(json.dumps(response_data), "test")


def test_api_requires_opt_in_and_key(monkeypatch):
    monkeypatch.setattr("sketch_to_cad.gemini_provider.settings", lambda: {})
    with pytest.raises(ValueError, match="consent"):
        GeminiProvider()
    with pytest.raises(ValueError, match="not configured"):
        GeminiProvider(allow_api=True)


def test_one_image_request_to_google_with_structured_schema(response_data, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.gemini_provider.settings", lambda: {"GEMINI_API_KEY": "test-secret"})
    calls = []
    class Client:
        def __init__(self, **kwargs):
            self.models = self
            assert kwargs["http_options"].retry_options.attempts == 1
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(text=json.dumps(response_data))
    provider = GeminiProvider(allow_api=True, model="test-model", client_factory=Client)
    result = provider.interpret(read_drawing(ROOT / "examples/drawings/mock_enclosure.png"))
    assert len(calls) == 1
    assert calls[0]["model"] == "test-model"
    assert calls[0]["contents"][0].inline_data.mime_type == "image/png"
    assert calls[0]["config"].response_mime_type == "application/json"
    assert result.geometry_ir["width_mm"] == 100


def test_api_error_is_sanitized_and_never_falls_back(monkeypatch):
    monkeypatch.setattr("sketch_to_cad.gemini_provider.settings", lambda: {"GEMINI_API_KEY": "test-secret"})
    class Client:
        def __init__(self, **kwargs): self.models=self
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def generate_content(self, **kwargs): raise RuntimeError("test-secret in provider exception")
    with pytest.raises(ValueError) as error:
        GeminiProvider(allow_api=True, client_factory=Client).interpret(read_drawing(ROOT / "examples/drawings/mock_enclosure.png"))
    assert "test-secret" not in str(error.value)
    assert "no mock fallback" in str(error.value)


def test_corrupt_image_rejected_before_google_request(monkeypatch, tmp_path):
    monkeypatch.setattr("sketch_to_cad.gemini_provider.settings", lambda: {"GEMINI_API_KEY": "test-secret"})
    drawing = tmp_path / "corrupt.png"
    drawing.write_bytes(b"\x89PNG\r\n\x1a\nnot an actual image")
    def forbidden(**kwargs):
        pytest.fail("Corrupt image must never be uploaded")
    with pytest.raises(ValueError, match="No image was uploaded"):
        GeminiProvider(allow_api=True, client_factory=forbidden).interpret(read_drawing(drawing))


def test_remote_schema_omits_state_exploding_array_bounds_but_local_limit_remains(response_data):
    from pydantic import ValidationError
    from sketch_to_cad.ir import parse_spec
    schema = response_schema()
    assert "maxItems" not in json.dumps(schema)
    template = response_data["geometry_ir"]["features"][0]
    response_data["geometry_ir"]["features"] = [dict(template, feature_id=f"hole_{i}") for i in range(33)]
    proposal = normalize_response(json.dumps(response_data), "test")
    with pytest.raises(ValidationError, match="32"):
        parse_spec(json.dumps(proposal.geometry_ir))


def test_google_schema_error_remains_actionable_without_exposing_credential():
    from google.genai.errors import ClientError
    error = ClientError(400, {"error": {"status": "INVALID_ARGUMENT", "message":
                        "The specified schema produces a constraint that has too many states for serving. key=private-test-secret"}})
    message = safe_api_error(error, "private-test-secret")
    assert "too many states" in message
    assert "private-test-secret" not in message
    assert "400" in message


@pytest.mark.parametrize("provider_message", [
    "Bad x-goog-api-key: another-secret",
    "Bad authorization=Bearer-secret",
    "Visit https://example.invalid?key=another-secret",
    "Invalid key AIzaDifferentCredential123",
])
def test_google_error_redacts_headers_urls_and_key_patterns(provider_message):
    from google.genai.errors import ClientError
    error = ClientError(400, {"error": {"message": provider_message}})
    message = safe_api_error(error, "actual-configured-key")
    for secret in ("another-secret", "Bearer-secret", "AIzaDifferentCredential123"):
        assert secret not in message


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "showcase")
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client


def post(client, url, **kwargs):
    token = client.get("/api/config").json()["token"]
    return client.post(url, headers={"X-Showcase-Token": token}, **kwargs)


def test_browser_shell_and_no_secret_disclosure(client, monkeypatch):
    monkeypatch.setattr("sketch_to_cad.showcase.settings", lambda: {"GEMINI_API_KEY": "test-secret", "GEMINI_MODEL": "test"})
    assert client.get("/").status_code == 200
    config = client.get("/api/config")
    assert config.json()["key_configured"]
    assert "test-secret" not in config.text
    assert client.get("/.env").status_code == 404
    assert client.get("/api/sample").headers["content-type"] == "image/png"


def test_state_changes_require_same_origin_token_and_gemini_consent(client, monkeypatch):
    assert client.post("/api/interpret", data={"mode": "mock", "use_sample": "true"}).status_code == 403
    monkeypatch.setattr("sketch_to_cad.gemini_provider.settings", lambda: {})
    response = post(client, "/api/interpret", data={"mode": "gemini", "use_sample": "true", "allow_api": "false"})
    assert response.status_code == 400
    assert "consent" in response.text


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
    assert client.get("/api/sessions/invalid").status_code == 404


def test_browser_revision_and_missing_question_gate(client):
    created = post(client, "/api/interpret", data={"mode": "missing_depth", "use_sample": "true"}).json()
    prefix = f"/api/sessions/{created['session_id']}"
    assert created["review"]["blockers"]
    ir = deepcopy(created["review"]["interpretation"]["geometry_ir"])
    ir["depth_mm"] = 25
    corrected = post(client, prefix+"/revise", json={"geometry_ir": ir, "answers": {"base_depth": "25 mm"}}).json()
    assert corrected["ready_for_confirmation"]
    assert not corrected["generation_allowed"]
    old = created["review"]
    assert post(client, prefix+"/confirm", json={"revision": old["revision"], "digest": old["digest"],
                                              "accepted_assumptions": [a["item_id"] for a in old["interpretation"]["assumptions"]], "confirmed": True}).status_code == 400
