"""v14: the v7 construction (one smooth oval per height, which gave the cleanest head) with every
measured curve faired by a smoothing spline first (removes the stem bumps v7 had). The hatched
ridge edge is NOT modelled as a separate body (that produced valleys); it becomes a shallow
groove like the other drawn lines (surface_features.RIDGE_LINE)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from silhouette_build import measure, build_rows, median5, script, PARAMS
from silhouette_build2 import fair

if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text())
    stem, head, _ = build_rows(measure(cfg), PARAMS)
    stem = fair(median5(stem), 1.0, stem[-2][0])
    head = fair(head, 15.0, 30.5)
    # Underside: founder confirmed the drawn dip to Z 14.5 is not a real bump ("there is no bump
    # there"). The bulb now ends at its Z_UNDER section with a shallow dome (DOME_H deep), giving a
    # gentle, nearly flat underside. Ring scale s at height Z_UNDER - DOME_H * sqrt(1 - s^2).
    Z_UNDER, DOME_H = 16.5, 0.8      # v21: rounder dome starting higher (v20's 16.0/0.4 left a flat patch)
    base = next(r for r in head if abs(r[0] - Z_UNDER) < 1e-6)
    cy, cx = (base[1] + base[2]) / 2, (base[3] + base[4]) / 2
    hy, hx = (base[2] - base[1]) / 2, (base[4] - base[3]) / 2
    dome = []
    for s in (0.5,0.8,):
        z = round(Z_UNDER - DOME_H * (1 - s * s) ** 0.5, 3)
        dome.append([z, round(cy - hy * s, 3), round(cy + hy * s, 3), round(cx - hx * s, 3), round(cx + hx * s, 3)])
    head = dome + [r for r in head if r[0] >= Z_UNDER]
    # v22: close the dome to (nearly) a point: a tiny tip ring plus one helper ring under the dome
    # (founder: "close it to a point instead of a flat cap"; a true single-point end broke later
    # booleans, scales 0.1 and 0.2 folded the loft; 0.15 + 0.3 is clean)
    tip = lambda z, s: [z, round(cy - hy * s, 3), round(cy + hy * s, 3), round(cx - hx * s, 3), round(cx + hx * s, 3)]
    head = [tip(15.72, 0.15), tip(15.75, 0.3)] + [r for r in head if r[0] > 15.8]
    upper = [r for r in head[:-1] if r[0] > PARAMS["z_dense_until"]]
    head = [r for r in head if r[0] <= PARAMS["z_dense_until"]] + [r for r in upper if abs(r[0] - round(r[0])) < 1e-6 or r[0] == PARAMS["z_top_full"]] + head[-1:]
    lo, hi = PARAMS["stem_sparse"]
    stem = [r for r in stem if not (lo < r[0] < hi) or abs(r[0] / 2 - round(r[0] / 2)) < 1e-6]
    Path(sys.argv[2]).write_text(script(stem, head, PARAMS))
    print(len(stem), "stem rows", len(head), "head rows")
