from copy import deepcopy
import json
import math
from pathlib import Path

import cadquery as cq
import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import build_blank, export_bundle, validate_holes, validate_shape
from sketch_to_cad.ir import BlindHole, FeatureModel, parse_spec


@pytest.fixture
def data():
    return json.loads((Path(__file__).parents[1] / "examples/blind_holes_v2.json").read_text())


@pytest.mark.parametrize("field,value", [
    ("depth_mm", 0), ("depth_mm", -1), ("depth_mm", 25), ("depth_mm", 30),
    ("depth_mm", 24.95), ("depth_mm", "8"), ("depth_mm", True),
    ("depth_mm", float("nan")), ("depth_mm", float("inf")),
    ("diameter_mm", 0), ("diameter_mm", -1), ("diameter_mm", "6"),
    ("diameter_mm", float("inf")), ("diameter_mm", True),
    ("x_mm", float("nan")), ("y_mm", "14"),
    ("face", "bottom_z"), ("bottom_shape", "conical"),
])
def test_invalid_blind_hole_rejected(data, field, value):
    data["features"][4][field] = value
    with pytest.raises(ValidationError):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("field", ["depth_mm", "diameter_mm", "x_mm", "y_mm", "face"])
def test_missing_blind_hole_field_rejected(data, field):
    del data["features"][4][field]
    with pytest.raises(ValidationError):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("depth", [0.1, 8, 24.9])
def test_depth_limits_and_retained_floor_geometry(data, depth):
    data["features"] = [dict(data["features"][4], depth_mm=depth)]
    spec = FeatureModel.model_validate(data)
    solid = build_blank(spec).Solids()[0]
    x, y, floor = 8, 14, 25-depth
    assert solid.isInside((x, y, floor/2))  # material beneath the floor
    assert not solid.isInside((x, y, 25-depth/2))  # empty hole cavity
    result = validate_shape(solid, spec)["features"][0]["holes"][0]
    assert result["remaining_floor_mm"] == pytest.approx(floor)
    assert result["flat_floor_verified"]


@pytest.mark.parametrize("neighbor", [0, 1, 4])
@pytest.mark.parametrize("reverse", [False, True])
def test_blind_hole_collision_with_all_feature_types(data, neighbor, reverse):
    a = dict(data["features"][4], feature_id="blind", x_mm=0, y_mm=0)
    b = dict(data["features"][neighbor], feature_id="neighbor", x_mm=0, y_mm=0)
    data["features"] = [a, b][:: -1 if reverse else 1]
    with pytest.raises(ValidationError, match="clearance"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("x,y", [(49, 0), (47.5, 27.5), (-49, 0)])
def test_blind_hole_outer_wall_clearance(data, x, y):
    data["features"] = [dict(data["features"][4], x_mm=x, y_mm=y)]
    with pytest.raises(ValidationError, match="rounded outer wall"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("reverse", [False, True])
def test_mixed_sequence_exports_history_and_floor_round_trip(data, tmp_path, reverse):
    if reverse:
        data["features"].reverse()
    spec = FeatureModel.model_validate(data)
    assert isinstance(next(f for f in spec.features if f.feature_id == "deep_blind"), BlindHole)
    report = export_bundle(spec, tmp_path / "blind_demo")
    expected = ((6000-(4-math.pi)*25)*25 - 20*12*3 - 14*10*2
                - math.pi*(2**2+3**2)*25 - math.pi*3**2*8 - math.pi*2**2*5)
    for result in (report["cad"], report["step_round_trip"]):
        assert result["solid_count"] == 1
        assert result["volume_mm3"] == pytest.approx(expected, abs=1e-6)
        by_id = {f["feature_id"]: f for f in result["features"]}
        deep, shallow = (by_id[name]["holes"][0] for name in ("deep_blind", "shallow_blind"))
        assert deep["floor_z_mm"] == pytest.approx(17)
        assert shallow["floor_z_mm"] == pytest.approx(20)
        assert deep["flat_floor_verified"] and deep["top_opening_verified"]
        assert "both_openings_verified" not in deep
    assert [h["feature_id"] for h in report["operation_history"]] == [f.feature_id for f in spec.features]
    assert report["stl"]["closed_consistently_oriented"]
    assert parse_spec((tmp_path / "blind_demo/input.json").read_text()) == spec
    # Read back the actual STEP and check material below both blind floors.
    imported = cq.importers.importStep(str(tmp_path / "blind_demo/blank.step")).val().Solids()[0]
    assert imported.isInside((8, 14, 10))
    assert not imported.isInside((8, 14, 22))
    assert imported.isInside((-30, 12, 10))


@pytest.mark.parametrize("mistake", ["through", "bottom", "shifted", "depth"])
def test_wrong_bore_geometry_rejected(data, mistake):
    feature = dict(data["features"][4])
    data["features"] = [feature]
    spec = FeatureModel.model_validate(data)
    empty = FeatureModel.model_validate(dict(data, features=[]))
    model = cq.Workplane("XY").newObject([build_blank(empty)])
    selector = "<Z" if mistake == "bottom" else ">Z"
    model = model.faces(selector).workplane(centerOption="CenterOfMass").center(8+(1 if mistake == "shifted" else 0), 14)
    depth = None if mistake == "through" else (7 if mistake == "depth" else 8)
    wrong = model.hole(6, depth=depth).val()
    with pytest.raises(ValueError, match="Blind-hole"):
        validate_holes(wrong, spec, spec.features[0])


def test_swapped_depths_same_volume_rejected(data):
    data["features"] = [dict(data["features"][4]), dict(data["features"][5], diameter_mm=6)]
    spec = FeatureModel.model_validate(data)
    wrong_data = deepcopy(data)
    wrong_data["features"][0]["depth_mm"], wrong_data["features"][1]["depth_mm"] = 5, 8
    wrong = build_blank(FeatureModel.model_validate(wrong_data))
    assert wrong.Volume() == pytest.approx(spec.expected_volume_mm3, abs=1e-6)
    with pytest.raises(ValueError, match="Blind-hole"):
        validate_shape(wrong, spec)
