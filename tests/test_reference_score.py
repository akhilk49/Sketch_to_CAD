import cadquery as cq
import pytest

from sketch_to_cad.reference_score import compare


def box(x, y, z, at=(0, 0, 0)):
    return cq.Workplane("XY").box(x, y, z).translate(at).val()


def test_identical_solids_score_perfectly():
    r = compare(box(20, 10, 5), box(20, 10, 5))
    assert r["aligned"]["iou"] == pytest.approx(1.0)
    assert r["raw"]["iou"] == pytest.approx(1.0)
    assert r["volume_ratio"] == pytest.approx(1.0)


def test_shifted_part_is_perfect_after_alignment_only():
    r = compare(box(20, 10, 5, at=(7, 0, 0)), box(20, 10, 5))
    assert r["raw"]["iou"] == pytest.approx(13 / 27)          # overlap 13 of union 27 along X
    assert r["aligned"]["iou"] == pytest.approx(1.0)
    assert r["alignment_shift_mm"][0] == pytest.approx(-7)


def test_missing_and_extra_volume():
    r = compare(box(18, 10, 5), box(20, 10, 5))
    assert r["size_error_mm"][0] == pytest.approx(-2)
    assert r["aligned"]["missing_mm3"] == pytest.approx(2 * 10 * 5)
    assert r["aligned"]["extra_mm3"] == pytest.approx(0, abs=1e-6)
    assert r["aligned"]["iou"] == pytest.approx(0.9)


def test_booleans_are_cross_checked_and_sampling_agrees_with_exact_iou():
    from sketch_to_cad.reference_score import _sampled_iou
    r = compare(box(18, 10, 5), box(20, 10, 5))
    assert r["aligned"]["boolean_ok"] is True and r["raw"]["boolean_ok"] is True
    assert _sampled_iou(box(18, 10, 5), box(20, 10, 5)) == pytest.approx(0.9, abs=0.03)
