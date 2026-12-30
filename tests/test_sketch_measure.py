import math

import pytest
from PIL import Image, ImageDraw

from sketch_to_cad.sketch_measure import drop_hairlines, ink_mask, measure_view, mm_per_px


def drawing(wobble_touch=False):
    """A 200 × 100 px trapezoid outline (2 px pen) at 2 px/mm, with a 1 px extension line
    below its left corner running out of the box, like a dimension."""
    im = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(im)
    bottom, top = 220, 120                      # 100 px tall = 50 mm
    pts = [(100, bottom), (300, bottom), (260, top), (140, top), (100, bottom)]
    d.line(pts, fill="black", width=2)
    start = bottom + (1 if wobble_touch else 4)
    d.line([(100, start), (100, 290)], fill="#647184", width=1)       # extension line
    return im


@pytest.mark.parametrize("touch", [False, True])
def test_measures_outline_and_ignores_extension_lines(touch):
    m = measure_view(drawing(touch), (85, 105, 315, 235), scale=0.5)
    assert m["width_mm"] == pytest.approx(100, abs=1.0)
    assert m["height_mm"] == pytest.approx(50, abs=1.0)
    for st in m["stations"]:
        expected = 100 - 2 * 20 * (st["v_mm"] / 50)      # trapezoid narrows 20 mm per side over 50 mm
        assert st["width_mm"] == pytest.approx(expected, abs=1.0)


def test_scale_from_one_dimension():
    assert mm_per_px((10, 10), (210, 10), 100) == pytest.approx(0.5)
    assert mm_per_px((0, 0), (30, 40), 10) == pytest.approx(0.2)
    with pytest.raises(ValueError):
        mm_per_px((0, 0), (2, 0), 10)
    with pytest.raises(ValueError):
        mm_per_px((0, 0), (50, 0), 0)


def test_hairlines_removed_thick_strokes_kept():
    im = Image.new("RGB", (60, 60), "white")
    d = ImageDraw.Draw(im)
    d.line([(5, 10), (55, 10)], fill="black", width=1)
    d.line([(5, 40), (55, 40)], fill="black", width=3)
    kept = drop_hairlines(ink_mask(im))
    assert not kept[10].any() and kept[40].sum() >= 45


def test_empty_box_is_an_error():
    with pytest.raises(ValueError, match="No ink"):
        measure_view(Image.new("RGB", (50, 50), "white"), (0, 0, 49, 49), 1.0)
