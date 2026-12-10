"""Drawing-fidelity score: synthetic drawings and simple solids. No AI requests."""
import json

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw
import pytest

from sketch_to_cad.fidelity import align, compare, score_session, write_session_score
from test_ai_repair import InitialProvider, approve, fake_factory, repair
from sketch_to_cad.review_workflow import create_session, generate_session

PX = 10  # px per mm in the synthetic drawings


def drawing(path, width_mm, height_mm):
    """A FRONT view rectangle with a dimension line below it that crosses the view box edge."""
    image = Image.new("RGB", (700, 500), "white")
    d = ImageDraw.Draw(image)
    d.rectangle([100, 100, 100 + width_mm * PX, 100 + height_mm * PX], outline="black", width=3)
    d.line([100, 100 + height_mm * PX + 60, 100 + width_mm * PX, 100 + height_mm * PX + 60], fill="black", width=1)
    d.line([100, 100 + height_mm * PX + 5, 100, 100 + height_mm * PX + 80], fill="black", width=1)
    image.save(path)
    request = {"known_p1": [100, 100], "known_p2": [100 + width_mm * PX, 100], "known_mm": width_mm,
               "views": [{"view": "front", "box": [80, 80, 120 + width_mm * PX, 130 + height_mm * PX]}]}
    (path.parent / "sketch_measurement.json").write_text(json.dumps({"request": request, "result": {}}), encoding="utf-8")
    return path


def stl(path, x, y, z, hole=0):
    body = cq.Workplane("XY").box(x, y, z, centered=(True, True, False))
    if hole:
        body = body.faces("<Y").workplane(centerOption="CenterOfBoundBox").hole(hole)          # through-hole along Y: open in the front view
    body.val().exportStl(str(path), tolerance=0.01, angularTolerance=0.1)
    return path


def test_identical_and_shifted_silhouettes():
    drawn = np.zeros((120, 120), bool); drawn[30:90, 40:80] = True
    assert compare(drawn, drawn, 10.0) == {"iou": 1.0, "max_dev_mm": 0.0, "p95_dev_mm": 0.0, "mean_dev_mm": 0.0}
    wider = np.zeros((70, 60), bool); wider[5:65, 5:55] = True          # 10 px = 1 mm too wide
    r = compare(drawn, align(drawn, wider)[0], 10.0)
    assert r["iou"] < 1.0 and 0.9 <= r["max_dev_mm"] <= 1.1


def test_matching_model_scores_high_and_wrong_model_says_where(tmp_path):
    sheet = drawing(tmp_path / "drawing.png", 40, 20)
    good, png = score_session(tmp_path, sheet, stl(tmp_path / "good.stl", 40, 30, 20, hole=8))
    view = good["views"]["FRONT (seen from -Y)"]
    assert png.startswith(b"\x89PNG") and view["iou"] > 0.97 and view["p95_dev_mm"] <= 0.3   # hole and dimension line ignored
    bad, _ = score_session(tmp_path, sheet, stl(tmp_path / "bad.stl", 30, 30, 20))
    view = bad["views"]["FRONT (seen from -Y)"]
    assert view["iou"] < 0.8 and view["model_size_mm"][0] == pytest.approx(30, abs=0.3)
    assert view["drawn_size_mm"][0] == pytest.approx(40, abs=0.5) and 20 < view["drawn_only_percent"] < 30
    assert view["size_axes"] == ["+X", "+Z"] and "not" in bad["note"].lower()


def test_scoring_never_blocks_and_is_skipped_without_view_boxes(tmp_path):
    sheet = drawing(tmp_path / "drawing.png", 40, 20)
    model = stl(tmp_path / "blank.stl", 40, 30, 20)
    (tmp_path / "sketch_measurement.json").write_text("{broken", encoding="utf-8")
    scores, png = score_session(tmp_path, sheet, model)
    assert png is None and scores["views"] == {} and scores["error"]
    (tmp_path / "sketch_measurement.json").unlink()
    assert score_session(tmp_path, sheet, model) == (None, None)
    assert write_session_score(tmp_path, sheet, tmp_path) is None and not (tmp_path / "drawing_fidelity.json").exists()


def test_repair_receives_measured_mismatch_for_the_exact_generated_mesh(tmp_path):
    folder = tmp_path / ("a" * 32); folder.mkdir()
    sheet = drawing(folder / "drawing.png", 30, 10)            # drawn 30 wide; the simulated script builds 20 x 30 x 10
    path = folder / "review.sqlite"
    create_session(path, sheet, InitialProvider())
    approve(path)
    generate_session(path, folder / ("b" * 32))
    captured = []
    result = repair(path, provider_factory=fake_factory(captured))
    model = captured[0]["context"]["generated_model"]
    view = model["drawing_fidelity"]["views"]["FRONT (seen from -Y)"]
    assert result["drawing_fidelity_included"] and captured[0]["fidelity_overlay"].startswith(b"\x89PNG")
    assert view["model_size_mm"][0] == pytest.approx(20, abs=0.3) and view["drawn_only_percent"] > 25
    assert len(model["fidelity_overlay_sha256"]) == 64


def test_hand_manifest_entries_are_usable_measuring_requests():
    """Every recorded sketch exists and its clicks/boxes are valid app measuring input inside the image."""
    from pathlib import Path
    from sketch_to_cad.sketch_measure import MeasureRequest
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "examples/benchmarks/hand_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) >= 10
    for key, entry in manifest.items():
        with Image.open(root / entry["file"]) as image:
            width, height = image.size
        assert entry["dimensions"], key
        for name, box in entry.get("view_boxes", {}).items():
            assert name in {"front", "side", "top"} and box[2] <= width and box[3] <= height, key
        if entry.get("view_boxes"):
            dim = entry["dimensions"][0]
            MeasureRequest.model_validate_json(json.dumps({
                "known_p1": dim["p1"], "known_p2": dim["p2"], "known_mm": dim["value_mm"],
                "views": [{"view": {"side": "right_side"}.get(n, n), "box": b} for n, b in entry["view_boxes"].items()]}))
