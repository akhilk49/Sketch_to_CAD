import json
from pathlib import Path

import cadquery as cq
import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import build_blank, export_bundle, validate_shape
from sketch_to_cad.ir import RoundedBlank


@pytest.fixture
def recess_data():
    return json.loads((Path(__file__).parents[1] / "examples/blank_with_display_recess.json").read_text())


@pytest.mark.parametrize("field,value", [
    ("depth_mm", 0), ("depth_mm", 25), ("depth_mm", 26),
    ("depth_mm", float("nan")), ("width_mm", float("inf")),
    ("width_mm", 0), ("height_mm", -1), ("width_mm", 100),
    ("height_mm", 60), ("width_mm", "60"), ("depth_mm", True),
    ("placement", "centered_bottom_z"), ("operation", "execute_python"),
    ("feature_id", "unknown"), ("offset_x_mm", 5),
])
def test_invalid_recess_rejected(recess_data, field, value):
    recess_data["display_recess"][field] = value
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(recess_data)


def test_missing_recess_dimension_rejected(recess_data):
    del recess_data["display_recess"]["depth_mm"]
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(recess_data)


def test_recess_reaching_rounded_corner_is_rejected(recess_data):
    recess_data["display_recess"].update(width_mm=98, height_mm=58)
    with pytest.raises(ValidationError, match="wall clearance"):
        RoundedBlank.model_validate(recess_data)


def test_recess_and_round_trip(recess_data, tmp_path):
    spec = RoundedBlank.model_validate(recess_data)
    shape = build_blank(spec)
    base_spec = RoundedBlank.model_validate({k: v for k, v in recess_data.items() if k != "display_recess"})
    assert build_blank(base_spec).Volume() - shape.Volume() == pytest.approx(5400, abs=1e-6)
    report = export_bundle(spec, tmp_path / "display")
    for result in (report["cad"], report["step_round_trip"]):
        assert result["dimensions_mm"] == pytest.approx([100, 60, 25], abs=1e-6)
        assert result["volume_mm3"] == pytest.approx(144063.49540849362, abs=1e-6)
        assert result["display_recess"]["floor_z_mm"] == pytest.approx(22)
        assert result["display_recess"]["floor_and_four_walls_verified"]
    assert report["stl"]["closed_consistently_oriented"]
    assert report["stl"]["volume_mm3"] == pytest.approx(144063.49540849362, rel=0.001)


@pytest.mark.parametrize("mistake", ["offset", "bottom", "swapped_dimensions"])
def test_same_volume_wrong_recess_is_rejected(recess_data, mistake):
    spec = RoundedBlank.model_validate(recess_data)
    base_data = {k: v for k, v in recess_data.items() if k != "display_recess"}
    model = cq.Workplane("XY").newObject([build_blank(RoundedBlank.model_validate(base_data))])
    face = "<Z" if mistake == "bottom" else ">Z"
    model = model.faces(face).workplane(centerOption="CenterOfMass")
    if mistake == "offset":
        model = model.center(5, 0)
    w, h = (30, 60) if mistake == "swapped_dimensions" else (60, 30)
    wrong = model.rect(w, h).cutBlind(-3).val()
    assert wrong.Volume() == pytest.approx(spec.expected_volume_mm3, abs=1e-6)
    with pytest.raises(ValueError, match="Recess floor/walls"):
        validate_shape(wrong, spec)
