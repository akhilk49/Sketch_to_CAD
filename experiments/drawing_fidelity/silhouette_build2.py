"""Version 2 of the outline-driven earbud: the head is a front BULB plus a narrower back RIDGE
(the stem sweeping up the back of the head, hatched on the sheet), instead of one wide oval per height.

Why: the outlines alone allow many shapes. The sheet's interior line (edge of the hatched ridge)
sits at Y ~ +2.7 in both side views, while the rear view shows the ridge only ~10 mm wide. A single
wide oval per height can't put a crease there; a bulb meeting a narrower ridge does.

Inputs per height z (mm): silhouette front F(z) and rear R(z) from side view B, bulb half-width
from rear view C, ridge edge Y_b(z) traced in side views B and D (they agree within ~0.1 mm) and
ridge half-width w(z) traced in rear view C.
"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from silhouette_build import measure, build_rows, smooth, median5, ellipse_row, LOFT, PARAMS
PARAMS = {**PARAMS, "round_caps": 0.55, "top_mid_scale": 0.8, "top_cap_scale": 0.5}

# Ridge edge in the side views (Y at height z), average of B and D traces.
RIDGE_EDGE_Z = [17.6, 18.3, 20.6, 23.0, 24.8, 26.5, 28.35]
RIDGE_EDGE_Y = [1.56, 1.75, 2.20, 2.75, 3.10, 3.39, 3.80]
# Ridge half-width in the rear view (left edge minus centre X 0.6); below 19 the stem width.
RIDGE_W_Z = [18.5, 18.9, 19.5, 20.1, 20.8, 21.4, 22.6, 23.2, 24.4, 25.05, 25.7, 26.3, 27.5, 28.1]
RIDGE_W = [2.9, 3.2, 3.95, 4.36, 4.67, 4.87, 4.97, 4.97, 4.67, 4.46, 4.15, 3.75, 2.6, 1.6]
RIDGE_X = 0.6
from scipy.interpolate import PchipInterpolator, UnivariateSpline
# smooth (C1) curves through the traced points: straight-segment interpolation put a kink, and so a
# visible bump, at every traced point
edge_y = PchipInterpolator(RIDGE_EDGE_Z, RIDGE_EDGE_Y, extrapolate=True)
ridge_w = PchipInterpolator(RIDGE_W_Z, RIDGE_W, extrapolate=True)
NOISE_MM = 0.08
CREASE_BACK = float(__import__('os').environ.get('CREASE_BACK', '0'))   # mm; >0 fills the dip beside the ridge     # pixel jitter of the measured outline (1 px = 0.10 mm)


def fair(rows, z_lo, z_hi):
    """Replace each column of the rows between z_lo and z_hi by a smoothing spline through it, the
    way a designer draws one fair curve through measured points instead of joining the raw points."""
    a = np.array(rows, float)
    sel = (a[:, 0] >= z_lo) & (a[:, 0] <= z_hi)
    if sel.sum() < 5:
        return rows
    z = a[sel, 0]
    for col in range(1, 5):
        sp = UnivariateSpline(z, a[sel, col], k=3, s=sel.sum() * NOISE_MM ** 2)
        a[sel, col] = sp(z)
    return [[round(v, 3) for v in r] for r in a]
RIDGE_Z = (18.5, 27.9)          # ridge loft from / to (its top closes into the bulb at ~28.4)


def build(cfg):
    rows = measure(cfg)
    stem, head, datum = build_rows(rows, PARAMS)      # v1 rows give F(z), R(z), X extents
    stem = smooth(median5(stem)); head = smooth(head)
    by_z = {r[0]: r for r in head}
    bulb, ridge = [], []
    for r in head:
        z, F, R, x0, x1 = r
        ax = (x1 - x0) / 2; cx = (x0 + x1) / 2
        if RIDGE_Z[0] - 0.6 <= z <= 28.4:
            yb = float(edge_y(z))
            w = max(float(ridge_w(z)), 0.3)
            k = np.sqrt(max(1 - (min(w, ax * 0.98) / ax) ** 2, 0))
            by = (yb - F) / (1 + k)                    # bulb passes through (±w, yb)
            rear = min(F + 2 * by, R)
            blend = min(max((z - 25.5) / 2.0, 0.0), 1.0)      # near the top the bulb takes the outline back over
            bulb.append(ellipse_row(z, F, rear + (R - rear) * blend, x0, x1))
        else:
            bulb.append(r)
    for z in np.round(np.arange(RIDGE_Z[0], RIDGE_Z[1] + 1e-9, 0.5), 3):
        near = min(by_z, key=lambda k: abs(k - z)); R = by_z[near][2]
        yb = float(edge_y(z))
        w = max(float(ridge_w(z)), 0.4)
        R = rows["B"]["at"](z)[-1][1] - datum["y_mid"]   # true silhouette rear (v1 head rows grow it gradually)
        if z < 19.0:
            w = min(w, 2.9)          # the ridge starts inside the stem, so no ledge shows underneath
        cx = RIDGE_X * min(max((z - 18.5) / 2.5, 0.0), 1.0)   # stem is centred on X=0
        ridge.append(ellipse_row(z, 2 * yb - R, R - (0.25 if z < 19.0 else 0), cx - w, cx + w))
    # stem and ridge as ONE loft (the stem sweeps up into the ridge, no join line): keep stem rows
    # to Z 18, then ridge rows whose front edge ramps from the stem front to the crease-centred value
    s18 = [r for r in stem if r[0] <= 18.0]
    f0 = s18[-1][1]
    tail = []
    for r in ridge:
        if r[0] <= 18.0:
            continue
        a = min(max((r[0] - 18.0) / 3.0, 0.0), 1.0)
        tail.append([r[0], round(f0 + (r[1] - f0) * a, 3), r[2], r[3], r[4]])
    ridge_raw = [list(r) for r in ridge]
    stem, ridge = s18 + tail, ridge_raw
    # fair the curves before thinning: no raw pixel jitter or formula kinks reach the loft
    bulb = fair(bulb, 15.0, 30.5)
    stem = fair(stem, 2.0, 27.5)
    # thin the long lofts (dense near-equal sections fold/ripple, see silhouette_build.py)
    bulb = [r for r in bulb if r[0] <= 17.5 or abs(r[0] - round(r[0])) < 1e-6 or r is bulb[-1] or r is bulb[-2] or r[0] == 30.5]
    lo, hi = PARAMS["stem_sparse"]
    stem = [r for r in stem if not (lo < r[0] < hi) or abs(r[0] / 2 - round(r[0] / 2)) < 1e-6]
    stem = [r for r in stem if r[0] <= 18.0 or abs(r[0] - round(r[0])) < 1e-6 or r is stem[-1]]
    return stem, bulb, ridge


def script(stem, bulb, ridge, p):
    n = p["nozzle"]
    # "stem" here is the stem and back ridge as one loft
    return (f"stem_rows = {json.dumps(stem)}\nhead_rows = {json.dumps(bulb)}\n"
            + LOFT.format(name="stem") + LOFT.format(name="head")
            + f"nozzle = cq.Solid.makeCylinder({n['r']}, {n['length']}, pnt=cq.Vector({n['x']}, {n['y_tip']}, {n['z']}), dir=cq.Vector(0, 1, 0))\n"
            + 'nozzle = cq.Workplane("XY").newObject([nozzle]).edges("<Y").fillet(' + str(n['tip_round']) + ').val()\n'
            + "body = head.fuse(stem).fuse(nozzle)\nbody = body.cut(cq.Solid.makeBox(40, 40, 5, pnt=cq.Vector(-20, -20, -5)))\n"
            + 'result = cq.Workplane("XY").newObject([body])\n')


if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text())
    stem, bulb, ridge = build(cfg)
    Path(sys.argv[2]).write_text(script(stem, bulb, ridge, PARAMS))
    print(len(stem), "stem rows", len(bulb), "bulb rows", len(ridge), "ridge rows")
