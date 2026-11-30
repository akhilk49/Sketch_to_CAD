from copy import deepcopy
import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import (apply_feature, build_blank, build_with_history,
                                 export_bundle, validate_shape)
from sketch_to_cad.ir import (FeatureModel, RoundedBlank, parse_spec,
                             removed_volume)

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def data():
    return json.loads((EXAMPLES / "positioned_features_v2.json").read_text())


@pytest.mark.parametrize("filename", [p.name for p in EXAMPLES.glob("*.json")])
def test_version_dispatch_and_json_round_trip(filename):
    spec = parse_spec((EXAMPLES / filename).read_text())
    assert isinstance(spec, FeatureModel if filename.endswith("v2.json") else RoundedBlank)
    assert parse_spec(spec.model_dump_json()).model_dump() == spec.model_dump()


@pytest.mark.parametrize("index,field,value", [
    (0, "x_mm", float("nan")), (0, "y_mm", float("inf")),
    (0, "x_mm", "10"), (0, "x_mm", True), (0, "x_mm", 501),
    (0, "diameter_mm", 0), (0, "depth_mm", 5),
    (0, "operation", "execute_python"), (0, "face", "bottom_z"),
    (0, "feature_id", ""), (0, "feature_id", "a"*65),
    (0, "feature_id", "two words"), (0, "feature_id", "../bad"),
    (1, "depth_mm", 25), (1, "depth_mm", 26),
    (1, "depth_mm", float("nan")), (1, "width_mm", 0),
    (1, "height_mm", -2), (1, "rotation_degrees", 45),
    (1, "x_mm", 45), (0, "x_mm", -49),
])
def test_invalid_feature_rejected(data, index, field, value):
    data["features"][index][field] = value
    with pytest.raises(ValidationError):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("field", ["features", "schema_version", "units"])
def test_missing_model_field(data, field):
    del data[field]
    with pytest.raises(ValidationError):
        parse_spec(json.dumps(data))


@pytest.mark.parametrize("field", ["feature_id", "x_mm", "y_mm", "face", "diameter_mm"])
def test_missing_hole_field(data, field):
    del data["features"][0][field]
    with pytest.raises(ValidationError):
        FeatureModel.model_validate(data)


def test_no_ambiguous_legacy_and_v2_mixing(data):
    data["display_recess"] = None
    with pytest.raises(ValidationError, match="extra_forbidden"):
        FeatureModel.model_validate(data)


def test_unique_ids_and_resource_limit(data):
    data["features"][1]["feature_id"] = data["features"][0]["feature_id"]
    with pytest.raises(ValidationError, match="unique"):
        FeatureModel.model_validate(data)
    data["features"] = [data["features"][0]] * 33
    with pytest.raises(ValidationError, match="32"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("pair", [(0, 0), (1, 1), (0, 1), (1, 0)])
def test_all_pair_types_reject_collisions_in_either_order(data, pair):
    a, b = (deepcopy(data["features"][i]) for i in pair)
    a.update(feature_id="first", x_mm=0, y_mm=0)
    b.update(feature_id="second", x_mm=0, y_mm=0)
    data["features"] = [a, b]
    with pytest.raises(ValidationError, match="second.*first"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("gap,allowed", [(0, False), (0.05, False), (0.1, True), (0.2, True)])
def test_hole_clearance_boundary(data, gap, allowed):
    a = deepcopy(data["features"][0])
    a.update(feature_id="a", x_mm=0, y_mm=0)
    b = dict(a, feature_id="b", x_mm=4+gap)
    data["features"] = [a, b]
    if allowed:
        FeatureModel.model_validate(data)
    else:
        with pytest.raises(ValidationError, match="clearance"):
            FeatureModel.model_validate(data)


def test_rounded_profile_breakout(data):
    data["features"] = [dict(data["features"][0], x_mm=47.5, y_mm=27.5)]
    with pytest.raises(ValidationError, match="rounded outer wall"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("kind,gap,allowed", [
    ("rect_rect", 0, False), ("rect_rect", 0.05, False), ("rect_rect", 0.1, True),
    ("hole_rect", 0, False), ("hole_rect", 0.05, False), ("hole_rect", 0.1, True),
])
def test_mixed_shape_clearance_boundaries(data, kind, gap, allowed):
    rect = dict(data["features"][1], feature_id="rect", x_mm=0, y_mm=0, width_mm=2, height_mm=2)
    other = (dict(rect, feature_id="other", x_mm=2+gap) if kind == "rect_rect"
             else dict(data["features"][0], feature_id="hole", x_mm=3+gap, y_mm=0))
    data["features"] = [rect, other]
    if allowed:
        FeatureModel.model_validate(data)
    else:
        with pytest.raises(ValidationError, match="clearance"):
            FeatureModel.model_validate(data)


def test_nearby_diagonal_holes_need_not_have_disjoint_bounding_boxes(data):
    a = dict(data["features"][0], feature_id="a", x_mm=0, y_mm=0)
    b = dict(a, feature_id="b", x_mm=3, y_mm=3)
    data["features"] = [a, b]
    shape = build_blank(FeatureModel.model_validate(data))
    assert shape.isValid()


def test_offcenter_recess_cannot_break_out_of_curved_corner(data):
    data["features"] = [dict(data["features"][1], x_mm=39.5, y_mm=23)]
    with pytest.raises(ValidationError, match="rounded outer wall"):
        FeatureModel.model_validate(data)


@pytest.mark.parametrize("reverse", [False, True])
def test_absolute_positions_operation_order_history_and_exports(data, tmp_path, monkeypatch, reverse):
    if reverse:
        data["features"].reverse()
    spec = FeatureModel.model_validate(data)
    observed = []

    def track(shape, model_spec, feature):
        observed.append(feature.feature_id)
        return apply_feature(shape, model_spec, feature)

    monkeypatch.setattr("sketch_to_cad.engine.apply_feature", track)
    report = export_bundle(spec, tmp_path / "features")
    ids = [f.feature_id for f in spec.features]
    assert observed == ids
    assert [entry["feature_id"] for entry in report["operation_history"]] == ids
    running_volume = spec.blank_volume_mm3
    for index, (feature, entry) in enumerate(zip(spec.features, report["operation_history"]), 1):
        running_volume -= removed_volume(feature, spec.depth_mm)
        assert entry["sequence"] == index
        assert entry["volume_mm3"] == pytest.approx(running_volume, abs=1e-6)
    expected = (6000-(4-math.pi)*25)*25 - math.pi*(2**2+3**2)*25 - 20*12*3 - 14*10*2
    for result in (report["cad"], report["step_round_trip"]):
        assert result["volume_mm3"] == pytest.approx(expected, abs=1e-6)
        assert [f["feature_id"] for f in result["features"]] == ids
        for feature, validation in zip(spec.features, result["features"]):
            if feature.operation == "rectangular_recess":
                assert validation["center_xy_mm"] == [feature.x_mm, feature.y_mm]
                assert validation["floor_z_mm"] == pytest.approx(25-feature.depth_mm)
            else:
                assert validation["holes"][0]["center_xy_mm"] == [feature.x_mm, feature.y_mm]
    assert report["stl"]["closed_consistently_oriented"]
    assert parse_spec((tmp_path / "features/input.json").read_text()) == spec


def test_current_model_v1_v2_geometry_equivalence():
    old = parse_spec((EXAMPLES / "blank_with_recess_and_holes.json").read_text())
    new = parse_spec((EXAMPLES / "current_model_v2.json").read_text())
    a, b = build_blank(old), build_blank(new)
    assert a.Volume() == pytest.approx(b.Volume(), abs=1e-6)
    # Compare actual occupied geometry, not just equal volumes/bounding boxes.
    assert a.cut(b).Volume() == pytest.approx(0, abs=1e-6)
    assert b.cut(a).Volume() == pytest.approx(0, abs=1e-6)
    validate_shape(b, new)


def test_empty_sequence_is_valid_blank(data):
    data["features"] = []
    spec = FeatureModel.model_validate(data)
    shape, history = build_with_history(spec)
    assert history == []
    assert shape.Volume() == pytest.approx(spec.blank_volume_mm3, abs=1e-6)


def test_sequence_and_features_are_immutable(data):
    spec = FeatureModel.model_validate(data)
    data["features"].clear()
    assert len(spec.features) == 4
    assert isinstance(spec.features, tuple)
    with pytest.raises(ValidationError, match="frozen"):
        spec.features[0].x_mm = 1


def test_same_volume_misplaced_feature_rejected(data):
    spec = FeatureModel.model_validate(data)
    wrong = deepcopy(data)
    wrong["features"][1]["x_mm"] += 1
    wrong_shape = build_blank(FeatureModel.model_validate(wrong))
    assert wrong_shape.Volume() == pytest.approx(spec.expected_volume_mm3, abs=1e-6)
    with pytest.raises(ValueError, match="Recess floor/walls"):
        validate_shape(wrong_shape, spec)


def test_failed_step_names_feature_and_publishes_nothing(data, tmp_path, monkeypatch):
    spec = FeatureModel.model_validate(data)

    def fail_second(shape, model_spec, feature):
        if feature.feature_id == "upper_pocket":
            raise RuntimeError("simulated CAD failure")
        return apply_feature(shape, model_spec, feature)

    monkeypatch.setattr("sketch_to_cad.engine.apply_feature", fail_second)
    with pytest.raises(ValueError, match="Feature 2.*upper_pocket.*simulated CAD failure"):
        export_bundle(spec, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()


def test_cli_accepts_v2_and_rejects_invalid_input(data, tmp_path, monkeypatch, capsys):
    from sketch_to_cad.__main__ import main

    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(data))
    output = tmp_path / "cli"
    monkeypatch.setattr("sys.argv", ["sketch_to_cad", "--input", str(input_path), "--output", str(output)])
    assert main() == 0
    assert "PASS:" in capsys.readouterr().out
    invalid_output = tmp_path / "invalid"
    data["features"][0]["operation"] = "execute_python"
    input_path.write_text(json.dumps(data))
    monkeypatch.setattr("sys.argv", ["sketch_to_cad", "--input", str(input_path), "--output", str(invalid_output)])
    assert main() == 1
    assert "Model generation failed" in capsys.readouterr().err
    assert not invalid_output.exists()
