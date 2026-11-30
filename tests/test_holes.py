import json
import math
from pathlib import Path

import cadquery as cq
import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import build_blank, export_bundle, validate_holes, validate_shape
from sketch_to_cad.ir import RoundedBlank


@pytest.fixture
def hole_data():
    return json.loads((Path(__file__).parents[1] / "examples/blank_with_recess_and_holes.json").read_text())


@pytest.mark.parametrize("field,value", [
    ("diameter_mm", 0), ("diameter_mm", -4), ("diameter_mm", float("nan")),
    ("diameter_mm", float("inf")), ("diameter_mm", "4"), ("diameter_mm", True),
    ("diameter_mm", 20), ("edge_offset_mm", 0), ("edge_offset_mm", 2),
    ("edge_offset_mm", 30), ("edge_offset_mm", 40), ("edge_offset_mm", 22),
    ("placement", "offset_to_hole_rim"), ("operation", "blind_holes"),
    ("feature_id", "arbitrary"), ("depth_mm", 5),
])
def test_invalid_holes_rejected(hole_data, field, value):
    hole_data["corner_holes"][field] = value
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(hole_data)


def test_rounded_corner_breakout_rejected(hole_data):
    # Fits within rectangular bounds, but the actual rounded boundary intersects.
    hole_data["corner_holes"].update(edge_offset_mm=2.5)
    with pytest.raises(ValidationError, match="outer wall"):
        RoundedBlank.model_validate(hole_data)


def test_missing_hole_dimension_rejected(hole_data):
    del hole_data["corner_holes"]["diameter_mm"]
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(hole_data)


@pytest.mark.parametrize("with_recess", [True, False])
def test_four_through_holes_and_exports(hole_data, tmp_path, with_recess):
    if not with_recess:
        del hole_data["display_recess"]
    spec = RoundedBlank.model_validate(hole_data)
    assert spec.hole_centers_mm == [(-40, -20), (40, -20), (-40, 20), (40, 20)]
    before = RoundedBlank.model_validate({k: v for k, v in hole_data.items() if k != "corner_holes"})
    assert build_blank(before).Volume() - build_blank(spec).Volume() == pytest.approx(400*math.pi, abs=1e-6)
    report = export_bundle(spec, tmp_path / "with_holes")
    expected_volume = 149463.49540849362 - (5400 if with_recess else 0) - 400*math.pi
    for result in (report["cad"], report["step_round_trip"]):
        assert result["solid_count"] == 1
        assert result["dimensions_mm"] == pytest.approx([100, 60, 25], abs=1e-6)
        assert result["volume_mm3"] == pytest.approx(expected_volume, abs=1e-6)
        assert result["corner_holes"]["count"] == 4
        assert all(h["both_openings_verified"] for h in result["corner_holes"]["holes"])
        if with_recess:
            assert result["display_recess"]["floor_and_four_walls_verified"]
    assert report["stl"]["closed_consistently_oriented"]
    assert report["stl"]["volume_mm3"] == pytest.approx(expected_volume, rel=0.001)


def test_same_volume_shifted_holes_rejected(hole_data):
    spec = RoundedBlank.model_validate(hole_data)
    without = RoundedBlank.model_validate({k: v for k, v in hole_data.items() if k != "corner_holes"})
    model = cq.Workplane("XY").newObject([build_blank(without)])
    wrong = (model.faces(">Z").workplane(centerOption="CenterOfMass")
             .pushPoints([(x+1, y) for x, y in spec.hole_centers_mm]).hole(4).val())
    assert wrong.Volume() == pytest.approx(spec.expected_volume_mm3, abs=1e-6)
    with pytest.raises(ValueError, match="Through-hole bore"):
        validate_shape(wrong, spec)


def test_blind_bores_rejected(hole_data):
    spec = RoundedBlank.model_validate(hole_data)
    without = RoundedBlank.model_validate({k: v for k, v in hole_data.items() if k != "corner_holes"})
    wrong = (cq.Workplane("XY").newObject([build_blank(without)])
             .faces(">Z").workplane(centerOption="CenterOfMass")
             .pushPoints(spec.hole_centers_mm).hole(4, depth=24).val())
    with pytest.raises(ValueError, match="Through-hole bore"):
        validate_holes(wrong, spec)
