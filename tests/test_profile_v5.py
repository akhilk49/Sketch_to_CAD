"""Geometry IR v5: sketched profiles, extrusions and revolves."""
import copy
import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from sketch_to_cad import profile_geometry as pg
from sketch_to_cad.engine import export_bundle, validate_shape
from sketch_to_cad.ir import parse_spec
from sketch_to_cad.profile_engine import build_profile_body

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples" / "profiles").glob("*_v5.json"))


def L(x, y):
    return {"type": "line", "to": [x, y]}


def A(x, y, r, direction, large=False):
    return {"type": "arc", "to": [x, y], "radius_mm": r, "direction": direction, "large_arc": large}


def extrude(outer, inner=(), depth=10.0, features=()):
    return {"schema_version": "5", "units": "mm", "coordinate_system": "absolute_xyz",
            "body": {"operation": "extrude", "plane": "XY", "depth_mm": depth,
                     "profile": {"outer": outer, "inner": list(inner)}},
            "features": list(features)}


def revolve(outer, inner=()):
    return {"schema_version": "5", "units": "mm", "coordinate_system": "absolute_xyz",
            "body": {"operation": "revolve", "axis": "Z", "angle_deg": 360,
                     "profile": {"outer": outer, "inner": list(inner)}},
            "features": []}


def path(start, *segments):
    return {"kind": "path", "start": list(start), "segments": list(segments)}


def rect(cx, cy, w, h, r=0.0):
    return {"kind": "rectangle", "center": [cx, cy], "width_mm": w, "height_mm": h, "corner_radius_mm": r}


def circle(cx, cy, d):
    return {"kind": "circle", "center": [cx, cy], "diameter_mm": d}


def spec(data):
    return parse_spec(json.dumps(data))


def hole(fid, x, y, d, depth=None):
    data = {"feature_id": fid, "operation": "blind_hole" if depth else "through_hole", "face": "top_z",
            "x_mm": x, "y_mm": y, "diameter_mm": d}
    if depth:
        data["depth_mm"] = depth
    return data


# ------------------------------------------------------------ 2D maths

def test_arc_resolution_derives_centre_from_direction_and_large_flag():
    arc = pg.make_arc((1, 0), (0, 1), 1, ccw=True, large_arc=False)
    assert arc.center == pytest.approx((0, 0), abs=1e-12)
    assert arc.sweep == pytest.approx(math.pi / 2)
    large = pg.make_arc((1, 0), (0, 1), 1, ccw=True, large_arc=True)
    assert large.center == pytest.approx((1, 1), abs=1e-12)
    assert large.sweep == pytest.approx(3 * math.pi / 2)
    cw = pg.make_arc((1, 0), (0, 1), 1, ccw=False, large_arc=False)
    assert cw.center == pytest.approx((1, 1), abs=1e-12)
    with pytest.raises(ValueError, match="too small"):
        pg.make_arc((0, 0), (10, 0), 4.9, True, False)


def test_loop_integrals_match_closed_forms():
    area, mx, my = pg.loop_integrals(pg.circle_arcs((3, -2), 5))
    assert area == pytest.approx(math.pi * 25, rel=1e-12)
    assert mx / area == pytest.approx(3, abs=1e-10) and my / area == pytest.approx(-2, abs=1e-10)
    rounded = spec(extrude(rect(0, 0, 100, 60, 5)))
    assert rounded.resolved.area == pytest.approx(100 * 60 - (4 - math.pi) * 25, rel=1e-12)


def test_segment_distances_are_exact():
    line = pg.Line((-10, 5), (10, 5))
    arc = pg.make_arc((3, 0), (-3, 0), 3, True, False)  # upper half circle, top at y=3
    assert pg.segment_distance(line, arc) == pytest.approx(2, abs=1e-12)
    other = pg.make_arc((10, 0), (16, 0), 3, False, False)  # centre (13, 0), endpoints nearest
    assert pg.segment_distance(arc, other) == pytest.approx(7, abs=1e-12)
    above = pg.make_arc((-3, 10), (3, 10), 3, True, False)  # lower half of circle at (0, 10)
    assert pg.segment_distance(arc, above) == pytest.approx(4, abs=1e-12)  # interior points (0,3)-(0,7)


@pytest.mark.parametrize("outer, message", [
    (path((0, 0), L(10, 0), L(10, 10), L(0, 10)), "not closed"),
    (path((0, 0), L(10, 10), L(10, 0), L(0, 10), L(0, 0)), "cross"),
    (path((0, 0), L(20, 0), L(20, 10), L(10.05, 10), L(10.05, 0.05), L(9.95, 0.05), L(9.95, 10), L(0, 10), L(0, 0)),
     "closer than 0.1"),
    (path((0, 0), L(10, 0), A(0, 0, 4.0, "ccw")), "too small"),
    (path((0, 0), L(10, 0), L(10, 0.005), L(0, 0)), "shorter than"),
    (path((0, 0), L(10, 0), L(5, 0), L(0, 0)), "fold back"),
])
def test_invalid_outlines_are_rejected(outer, message):
    with pytest.raises(ValidationError, match=message):
        spec(extrude(outer))


# ------------------------------------------------------------ schema

def test_examples_parse_and_match_hand_calculated_volumes():
    bracket = spec(json.loads((ROOT / "examples/profiles/l_bracket_v5.json").read_text()))
    fillet = 25 - math.pi * 25 / 4
    base = (600 + 300 + fillet) * 6
    assert bracket.base_volume_mm3 == pytest.approx(base, rel=1e-12)
    assert bracket.expected_volume_mm3 == pytest.approx(base - 2 * math.pi * 6.25 * 6 - math.pi * 2.25 * 3, rel=1e-12)
    plate = spec(json.loads((ROOT / "examples/profiles/motor_mount_plate_v5.json").read_text()))
    slot = 6 * 18 + math.pi * 9
    area = 120 * 80 - math.pi * 144 / 2 - math.pi * 225 - 2 * slot
    assert plate.resolved.area == pytest.approx(area, rel=1e-12)
    assert plate.expected_bounds_mm == [(-60, 60), (-40, 40), (0, 8)]


def test_revolved_volumes_follow_pappus():
    cylinder = spec(revolve(rect(5, 10, 10, 20)))
    assert cylinder.expected_volume_mm3 == pytest.approx(math.pi * 100 * 20, rel=1e-12)
    tube = spec(revolve(rect(7.5, 5, 5, 10)))
    assert tube.expected_volume_mm3 == pytest.approx(math.pi * (100 - 25) * 10, rel=1e-12)
    torus = spec(revolve(circle(20, 0, 10)))
    assert torus.expected_volume_mm3 == pytest.approx(2 * math.pi ** 2 * 20 * 25, rel=1e-12)
    assert torus.expected_bounds_mm == [(-25, 25), (-25, 25), (-5, 5)]


@pytest.mark.parametrize("data, message", [
    (revolve(rect(0, 10, 10, 20)), "X >= 0"),
    (revolve(circle(5, 0, 10)), "single point"),
    (revolve(rect(10, 0, 4, 4), [circle(10, 0, 1)]), "inner loops"),
    (revolve(path((0, 5), L(5, 0), L(10, 5), L(5, 10), L(0, 5))), "single point"),
    (extrude(rect(0, 0, 50, 50), [circle(40, 0, 10)]), "0.1 mm inside|outside"),
    (extrude(rect(0, 0, 50, 50), [circle(0, 0, 10), circle(10.05, 0, 10)]), "closer than 0.1"),
    (extrude(rect(0, 0, 50, 50), [circle(0, 0, 20), circle(0, 0, 4)]), "nested"),
    (extrude(rect(0, 0, 50, 50), [circle(100, 0, 10)]), "0.1 mm inside|outside"),
    (extrude(rect(0, 0, 50, 50), features=[hole("h", 23, 0, 4)]), "clearance"),
    (extrude(rect(0, 0, 50, 50), [circle(0, 0, 10)], features=[hole("h", 0, 0, 2)]), "clearance"),
    (extrude(rect(0, 0, 50, 50), [circle(0, 0, 4)], features=[
        {"feature_id": "r", "operation": "rectangular_recess", "face": "top_z", "x_mm": 0, "y_mm": 0,
         "width_mm": 20, "height_mm": 20, "depth_mm": 2}]), "recess"),
    (extrude(rect(0, 0, 50, 50), depth=5, features=[hole("h", 0, 0, 4, depth=4.95)]), "0.1 mm below"),
    (extrude(rect(0, 0, 50, 50), features=[hole("h", 0, 0, 4), hole("h", 10, 0, 4)]), "unique"),
    (extrude(rect(0, 0, 50, 50), features=[hole("a", 0, 0, 4), hole("b", 4.05, 0, 4)]), "too close"),
    (extrude(rect(0, 0, 50, 50, 26)), "corner radius"),
])
def test_invalid_models_are_rejected(data, message):
    with pytest.raises(ValidationError, match=message):
        spec(data)


def test_revolve_rejects_top_face_features_and_partial_angles():
    data = revolve(rect(5, 10, 10, 20))
    data["features"] = [hole("h", 0, 0, 2)]
    with pytest.raises(ValidationError, match="only supported on extruded"):
        spec(data)
    data = revolve(rect(5, 10, 10, 20))
    data["body"]["angle_deg"] = 180
    with pytest.raises(ValidationError):
        spec(data)


def test_schema_is_strict():
    base = extrude(rect(0, 0, 50, 50))
    for mutate in (lambda d: d["body"].update(depth_mm="10"),
                   lambda d: d["body"].update(taper_deg=2.0),
                   lambda d: d["body"]["profile"]["outer"].update(width_mm="50"),
                   lambda d: d.pop("features"),
                   lambda d: d["body"].update(plane="XZ")):
        data = copy.deepcopy(base)
        mutate(data)
        with pytest.raises(ValidationError):
            spec(data)
    data = extrude(path((0, 0), *[L(float(i), 0.0) for i in range(1, 300)], L(299.0, 5.0), L(0.0, 5.0), L(0.0, 0.0)))
    with pytest.raises(ValidationError):
        spec(data)


def test_stadium_rectangle_has_no_zero_length_sides():
    slot = spec(extrude(rect(0, 0, 6, 24, 3)))
    segments = slot.resolved.outer.segments
    assert len(segments) == 6 and sum(isinstance(x, pg.Line) for x in segments) == 2
    assert min(x.length for x in segments) > 1
    assert slot.resolved.area == pytest.approx(6 * 18 + math.pi * 9, rel=1e-12)


# ------------------------------------------------------------ CAD

@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.stem)
def test_examples_export_verified_bundles(example, tmp_path):
    model = spec(json.loads(example.read_text()))
    report = export_bundle(model, tmp_path / "bundle")
    assert report["status"] == "passed"
    assert report["cad"]["volume_mm3"] == pytest.approx(model.expected_volume_mm3, rel=1e-8)
    assert report["step_round_trip"]["volume_mm3"] == pytest.approx(model.expected_volume_mm3, rel=1e-8)
    assert report["stl"]["closed_consistently_oriented"] is True
    assert len(report["operation_history"]) == 1 + len(model.features)
    assert report["stl_collapsed_triangles_removed"] >= 0
    for name in ("blank.step", "blank.stl", "input.json", "validation.json"):
        assert (tmp_path / "bundle" / name).is_file()
    assert parse_spec((tmp_path / "bundle" / "input.json").read_text()) == model


def test_feature_reports_verify_bores_and_recess():
    model = spec(json.loads((ROOT / "examples/profiles/motor_mount_plate_v5.json").read_text()))
    report = validate_shape(build_profile_with_features(model), model)
    assert [f["feature_id"] for f in report["features"]] == [f.feature_id for f in model.features]
    assert all(f["verified"] for f in report["features"])


def build_profile_with_features(model):
    from sketch_to_cad.engine import build_with_history
    return build_with_history(model)[0]


def test_same_volume_wrong_outline_is_rejected():
    def notched(x):
        return extrude(path((-20, -10), L(20, -10), L(20, 10), L(x + 5, 10), A(x - 5, 10, 5, "cw"), L(-20, 10), L(-20, -10)))
    actual, claimed = spec(notched(-10)), spec(notched(10))
    assert actual.expected_volume_mm3 == pytest.approx(claimed.expected_volume_mm3)
    with pytest.raises(ValueError, match="outline differs"):
        validate_shape(build_profile_body(actual), claimed)


def test_same_volume_misplaced_groove_is_rejected():
    def shaft(z):
        return revolve(path((0, 0), L(10, 0), L(10, z - 1.5), A(10, z + 1.5, 1.5, "cw"), L(10, 30), L(0, 30), L(0, 0)))
    actual, claimed = spec(shaft(10)), spec(shaft(20))
    assert actual.expected_volume_mm3 == pytest.approx(claimed.expected_volume_mm3, rel=1e-12)
    with pytest.raises(ValueError, match="differs from the specified profile"):
        validate_shape(build_profile_body(actual), claimed)


def test_wrong_depth_or_radius_is_rejected():
    model = spec(extrude(rect(0, 0, 40, 20, 4)))
    shape = build_profile_body(model)
    with pytest.raises(ValueError, match="bounds"):
        validate_shape(shape, spec(extrude(rect(0, 0, 40, 20, 4), depth=11.0)))
    with pytest.raises(ValueError, match="volume"):
        validate_shape(shape, spec(extrude(rect(0, 0, 40, 20, 5))))


def test_failed_feature_names_sequence_and_publishes_nothing(tmp_path, monkeypatch):
    import sketch_to_cad.engine as engine
    model = spec(extrude(rect(0, 0, 50, 50), features=[hole("first", -10, 0, 4), hole("second", 10, 0, 4)]))
    original = engine.apply_feature
    monkeypatch.setattr(engine, "apply_feature",
                        lambda shape, s, f: original(shape, s, f).translate((0, 0, 0)) if f.feature_id == "first"
                        else shape)
    with pytest.raises(ValueError, match=r"Feature 2 \(second"):
        export_bundle(model, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_existing_output_is_preserved(tmp_path):
    (tmp_path / "out").mkdir()
    with pytest.raises(FileExistsError):
        export_bundle(spec(extrude(rect(0, 0, 10, 10))), tmp_path / "out")


def test_collapsed_pole_triangles_are_removed_but_slivers_are_not(tmp_path):
    import struct
    from sketch_to_cad.mesh import remove_collapsed_triangles

    def record(*vertices):
        return struct.pack("<12fH", 0, 0, 0, *[c for v in vertices for c in v], 0)
    good = record((0, 0, 0), (1, 0, 0), (0, 1, 0))
    collapsed = record((0, 0, 0), (1, 0, 0), (1, 0, 0))
    sliver = record((0, 0, 0), (1, 0, 0), (2, 1e-30, 0))
    path_ = tmp_path / "m.stl"
    path_.write_bytes(b"\0" * 80 + struct.pack("<I", 3) + good + collapsed + sliver)
    assert remove_collapsed_triangles(path_) == 1
    data = path_.read_bytes()
    assert struct.unpack_from("<I", data, 80)[0] == 2 and data[84:] == good + sliver


def test_cli_builds_profile_example(tmp_path):
    import subprocess
    import sys
    out = tmp_path / "cli"
    result = subprocess.run([sys.executable, "-m", "sketch_to_cad", "--input",
                             str(ROOT / "examples/profiles/l_bracket_v5.json"), "--output", str(out)],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert "PASS" in result.stdout and (out / "blank.step").is_file()


def test_isometric_view_uses_depth_buffer(tmp_path):
    from PIL import Image
    from sketch_to_cad.model_views import render_stl_views
    model = spec(json.loads((ROOT / "examples/profiles/l_bracket_v5.json").read_text()))
    export_bundle(model, tmp_path / "b")
    render_stl_views(tmp_path / "b" / "blank.stl", tmp_path / "views.png")
    image = Image.open(tmp_path / "views.png").convert("RGB")
    panel = image.crop((792, 650, 1478, 1043))
    colours = panel.getcolors(maxcolors=1_000_000)
    # The underside (shade clipped to 0.2, RGB sum 98) is hidden from this viewpoint;
    # the old painter's-algorithm renderer let it show through as dark slivers.
    assert colours and min(sum(c) for _, c in colours if c != (255, 255, 255)) > 100
