import numpy as np
from fidelity import align, compare


def test_identical_and_shifted_silhouettes():
    drawn = np.zeros((120, 120), bool); drawn[30:90, 40:80] = True
    assert compare(drawn, drawn, 10.0) == {"iou": 1.0, "max_dev_mm": 0.0, "p95_dev_mm": 0.0, "mean_dev_mm": 0.0}
    model = np.zeros((70, 50), bool); model[5:65, 5:45] = True          # same shape, other canvas
    placed, clipped = align(drawn, model)
    assert clipped == 0 and compare(drawn, placed, 10.0)["iou"] == 1.0
    wider = np.zeros((70, 60), bool); wider[5:65, 5:55] = True          # 10 px = 1 mm too wide
    r = compare(drawn, align(drawn, wider)[0], 10.0)
    assert r["iou"] < 1.0 and 0.9 <= r["max_dev_mm"] <= 1.1
