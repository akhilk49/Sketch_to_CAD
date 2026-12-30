import json
import math
from pathlib import Path

import cadquery as cq
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from sketch_to_cad.ir import parse_spec, ordered_features
from sketch_to_cad.engine import build_blank, validate_shape, export_bundle
from sketch_to_cad.interpretation import Evidence, Interpretation, ReviewItem
from sketch_to_cad.showcase import create_app
from test_showcase import saved_session

ROOT = Path(__file__).resolve().parents[1]


def data():
    return json.loads((ROOT / "examples/lofts/mouse_body_v3.json").read_text())


@pytest.mark.parametrize("mutation", [
    lambda d: d.update(interpolation="arbitrary"),
    lambda d: d.update(profile="freeform"),
    lambda d: d.update(features=[{}]),
    lambda d: d.update(sections=d["sections"][:1]),
    lambda d: d.update(sections=d["sections"]*3),
    lambda d: d["sections"][0].update(width_mm=0),
    lambda d: d["sections"][0].update(height_mm=-1),
    lambda d: d["sections"][0].update(height_mm=None),
    lambda d: d["sections"][0].update(y_mm=-59),
    lambda d: d["sections"][1].update(y_mm=-60),
    lambda d: d["sections"][1].update(y_mm=-61),
    lambda d: d["sections"][1].update(section_id="rear_cap"),
    lambda d: d["sections"][1].update(width_mm=100),
    lambda d: d["sections"][1].update(height_mm=41),
    lambda d: d["sections"][1].update(height_mm="22"),
    lambda d: d["sections"][1].update(height_mm=float("inf")),
])
def test_invalid_sections(mutation):
    d = data()
    mutation(d)
    with pytest.raises(ValidationError):
        parse_spec(json.dumps(d))


@pytest.mark.parametrize("interpolation", ["smooth", "ruled"])
def test_mouse_export_and_section_checks(tmp_path, interpolation):
    d = data()
    d["interpolation"] = interpolation
    spec = parse_spec(json.dumps(d))
    assert ordered_features(spec) == ()
    report = export_bundle(spec, tmp_path / interpolation)
    assert len(report["cad"]["sections"]) == 8
    assert report["step_round_trip"]["valid"]
    assert report["stl"]["closed_consistently_oriented"]
    assert report["analytic_volume_mm3"] is None if interpolation == "smooth" else report["analytic_volume_mm3"] > 0
    with pytest.raises(FileExistsError):
        export_bundle(spec, tmp_path / interpolation)


@pytest.mark.parametrize("interpolation", ["smooth", "ruled"])
def test_constant_section_analytic_volume(interpolation):
    d = data()
    d.update(interpolation=interpolation, width_mm=20, depth_mm=10)
    d["sections"] = [dict(section_id="start", y_mm=-60, width_mm=20, height_mm=10),
                     dict(section_id="end", y_mm=60, width_mm=20, height_mm=10)]
    spec = parse_spec(json.dumps(d))
    shape = build_blank(spec)
    assert math.isclose(shape.Volume(), math.pi*10*10/2*120, rel_tol=1e-8)


def test_wrong_station_shape_is_rejected_even_with_same_envelope_and_volume():
    spec = parse_spec(json.dumps(data()))
    shape = build_blank(spec)
    reversed_shape = shape.mirror("XZ")
    assert math.isclose(shape.Volume(), reversed_shape.Volume(), rel_tol=1e-8)
    with pytest.raises(ValueError, match="Section"):
        validate_shape(reversed_shape, spec)
    with pytest.raises(ValueError):
        validate_shape(shape.translate((0, 0, 1)), spec)


class LoftProposal:
    """Saved version 3 loft sessions (made by an earlier version of the app) must still open, confirm and build."""
    def interpret(self, drawing):
        return Interpretation(provider="design:mouse_loft", summary="Solid mouse body", geometry_ir=parse_spec(json.dumps(data())).model_dump(mode="json"),
                              evidence=[Evidence(field_pointer="/sections", source="design_proposal", description="Proposed sections")],
                              assumptions=[ReviewItem(item_id="sections", field_pointer="/sections", text="Accept the proposed sections.")], questions=[])


def test_browser_loft_review_gates_and_exports(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        token = client.get("/api/config").json()["token"]
        def post(url, body=None):
            return client.post(url, json=body, headers={"X-Showcase-Token": token})
        created = saved_session(tmp_path, LoftProposal())
        review = created["review"]
        prefix = f'/api/sessions/{created["session_id"]}'
        assert review["interpretation"]["provider"] == "design:mouse_loft"
        assert not review["generation_allowed"]
        assert post(prefix+"/generate").status_code == 400
        body = dict(revision=review["revision"], digest=review["digest"], confirmed=True,
                    accepted_assumptions=[a["item_id"] for a in review["interpretation"]["assumptions"]])
        assert post(prefix+"/confirm", body).json()["generation_allowed"]
        generated = post(prefix+"/generate")
        assert generated.status_code == 200, generated.text
        run = generated.json()["run"]
        for filename in ("blank.step", "blank.stl", "mesh", "validation.json"):
            assert client.get(prefix+f"/exports/{run}/{filename}").status_code == 200
        ir = review["interpretation"]["geometry_ir"]
        ir["sections"][1]["height_mm"] = 21
        revised = post(prefix+"/revise", dict(geometry_ir=ir, answers={})).json()
        assert not revised["generation_allowed"]
        assert post(prefix+"/confirm", body).status_code == 400
        assert post(prefix+"/generate").status_code == 400
