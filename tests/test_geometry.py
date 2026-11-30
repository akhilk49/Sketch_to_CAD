import json
import math
from pathlib import Path
import struct

import pytest
from pydantic import ValidationError

from sketch_to_cad.engine import build_blank, export_bundle, validate_shape
from sketch_to_cad.ir import RoundedBlank
from sketch_to_cad.mesh import validate_stl


@pytest.fixture
def input_data():
    return json.loads((Path(__file__).parents[1] / "examples/blank_100x60x25.json").read_text())


@pytest.mark.parametrize("field,value", [
    ("width_mm", 0), ("height_mm", -1), ("depth_mm", 0),
    ("corner_radius_mm", 0), ("corner_radius_mm", 30), ("corner_radius_mm", 31),
    ("width_mm", 1001), ("depth_mm", float("nan")), ("width_mm", float("inf")),
    ("width_mm", "100"), ("height_mm", True), ("units", "inch"),
    ("operation", "execute_python"), ("coordinate_system", "unknown"),
    ("schema_version", "2"), ("code", "print('untrusted')"),
])
def test_invalid_ir_is_rejected(input_data, field, value):
    input_data[field] = value
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(input_data)


def test_missing_dimension_is_rejected(input_data):
    del input_data["depth_mm"]
    with pytest.raises(ValidationError):
        RoundedBlank.model_validate(input_data)


@pytest.mark.parametrize("depth", [25, 20])
def test_model_and_exports(input_data, tmp_path, depth):
    input_data["depth_mm"] = depth
    spec = RoundedBlank.model_validate(input_data)
    shape = build_blank(spec)
    report = validate_shape(shape, spec)
    assert report["dimensions_mm"] == pytest.approx([100, 60, depth], abs=1e-6)
    assert report["volume_mm3"] == pytest.approx((6000 - (4-math.pi)*25)*depth, rel=1e-9)
    # Four cylindrical walls with radius 5; all rims remain sharp.
    curved = [face for face in shape.Faces() if face.geomType() == "CYLINDER"]
    assert len(curved) == 4
    assert sum(face.Area() for face in curved) == pytest.approx(2*math.pi*5*depth)
    assert sum(face.geomType() == "PLANE" for face in shape.Faces()) == 6
    output = tmp_path / "model"
    bundle = export_bundle(spec, output)
    assert bundle["step_round_trip"]["solid_count"] == 1
    assert bundle["stl"]["closed_consistently_oriented"] is True
    assert bundle["stl"]["volume_mm3"] == pytest.approx(report["volume_mm3"], rel=0.001)
    assert json.loads((output / "input.json").read_text()) == input_data
    assert json.loads((output / "validation.json").read_text())["status"] == "passed"
    for name in ("blank.step", "blank.stl"):
        assert (output / name).stat().st_size > 100
    before = (output / "blank.step").read_bytes()
    with pytest.raises(FileExistsError):
        export_bundle(spec, output)
    assert (output / "blank.step").read_bytes() == before
    # Corrupted topology must fail the independent exported-mesh check.
    stl = output / "blank.stl"
    data = stl.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    stl.write_bytes(data[:80] + struct.pack("<I", count-1) + data[84:-50])
    with pytest.raises(ValueError, match="closed"):
        validate_stl(stl, spec)


def test_failed_validation_publishes_no_bundle(input_data, tmp_path, monkeypatch):
    def fail(*args):
        raise ValueError("Injected failed mesh check")
    monkeypatch.setattr("sketch_to_cad.engine.validate_stl", fail)
    with pytest.raises(ValueError, match="Injected"):
        export_bundle(RoundedBlank.model_validate(input_data), tmp_path / "failed")
    assert list(tmp_path.iterdir()) == []
