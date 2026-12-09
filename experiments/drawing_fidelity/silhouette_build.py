"""Build an earbud CAD script directly from the drawing's measured outlines (experiment, no AI).

Side view B gives each height's Y extents; rear view C gives each height's X extents.
Every height becomes an ellipse that touches all four extents, so the model's outline in
those views follows the drawing row by row. Head, stem and nozzle are separate smooth
bodies fused together (the side view splits into head and stem below the arch).
The script uses only operations the app's restricted CAD interpreter allows.
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fidelity import drawn_silhouette

DZ = 0.5


def runs(row, s):
    xs = np.flatnonzero(row)
    if not xs.size:
        return []
    br = np.flatnonzero(np.diff(xs) > 1)
    return [(a / s, b / s) for a, b in zip(np.r_[xs[0], xs[br + 1]], np.r_[xs[br], xs[-1]])]


def measure(cfg):
    sheet = Image.open(cfg["sheet"]); s = cfg["px_per_mm"]
    views = {v["name"][0]: v for v in cfg["views"]}
    B = drawn_silhouette(sheet, views["B"]["box"]); C = drawn_silhouette(sheet, views["C"]["box"])
    rows = {}
    for M, key in ((B, "B"), (C, "C")):
        bottom = np.nonzero(M.any(1))[0].max()
        top_z = (bottom - np.nonzero(M.any(1))[0].min()) / s
        rows[key] = {"top": top_z, "at": lambda z, M=M, bottom=bottom: runs(M[int(round(bottom - z * s))], s)}
    return rows


def ellipse_row(z, y0, y1, x0, x1):
    return [round(z, 3), round(y0, 3), round(y1, 3), round(x0, 3), round(x1, 3)]


def build_rows(rows, p):
    B, C = rows["B"]["at"], rows["C"]["at"]
    zs = np.round(np.arange(0.0, 31.0 + 1e-9, DZ), 3)
    stem_b = B(5.0)[0]; stem_c = C(5.0)[0]
    y_mid = (p["head_front_local"] + stem_b[1]) / 2          # datum: Y=0 midway head front / stem back
    x_mid = (stem_c[0] + stem_c[1]) / 2                       # datum: X=0 on the stem centre line
    Y = lambda v: v - y_mid
    X = lambda v: -(v - x_mid)                                # rear view: paper right is -X
    stem, head = [], []
    head_rear_prev = None
    for z in zs:
        zz = max(z, 0.08)
        b, c = B(zz), C(zz)
        b = [r for r in b if r[1] > p["nozzle_front_limit"]] or b   # drop nozzle-only slivers
        if not b or not c:
            continue
        cx = sorted((X(c[0][0]), X(c[-1][1])))
        if len(b) == 1 and z < p["z_split"]:                 # stem only
            stem.append(ellipse_row(z, Y(b[0][0]), Y(b[0][1]), *cx))
            continue
        if len(b) >= 2 and z < p["z_merge"]:                 # head bulb + stem, separate
            hb, sb = b[0], b[-1]
            front = Y(hb[0]) if hb[0] > p["nozzle_front_limit"] else None
            front = front if front is not None else np.interp(z, p["front_z"], p["front_y"])
            head.append(ellipse_row(z, front, Y(hb[1]), *cx))
            sx = stem[-1][3:5]
            stem.append(ellipse_row(z, Y(sb[0]), Y(sb[1]), *sx))
            head_rear_prev = Y(hb[1]); continue
        # merged: one outline; head front without the nozzle, head rear grows gradually
        full_front = Y(b[0][0]) if b[0][0] > p["nozzle_front_limit"] else np.interp(z, p["front_z"], p["front_y"])
        full_rear = Y(b[-1][1])
        rear = full_rear if head_rear_prev is None else min(full_rear, head_rear_prev + p["rear_growth"] * DZ)
        head_rear_prev = rear
        head.append(ellipse_row(z, full_front, rear, *cx))
        if rear < full_rear - 1e-6 or z <= p["z_merge"] + 1.0:
            sx = stem[-1][3:5]
            front_s = min(stem[-1][1], rear - 0.6)
            stem.append(ellipse_row(z, front_s, full_rear, *sx))
    f = head[0]; cy, cx, hy, hx = (f[1] + f[2]) / 2, (f[3] + f[4]) / 2, (f[2] - f[1]) / 2, (f[4] - f[3]) / 2
    k = p["bottom_cap_scale"]
    head.insert(0, ellipse_row(p["z_bottom"], cy - hy * k, cy + hy * k, cx - hx * k, cx + hx * k))
    if p.get("round_bottom"):     # second, smaller ring under the first (off: it broke the parting-line boolean)
        k2 = p["round_caps"]; head.insert(0, ellipse_row(p["z_bottom"] - 0.12, cy - hy * k2, cy + hy * k2, cx - hx * k2, cx + hx * k2))
    # top cap: a gently shrunk copy of the last full row (the 31.0 row is a sliver that folds the loft)
    head = [r for r in head if r[0] <= p["z_top_full"]]
    l = head[-1]; cy, cx, hy, hx = (l[1] + l[2]) / 2, (l[3] + l[4]) / 2, (l[2] - l[1]) / 2, (l[4] - l[3]) / 2
    k = p["top_cap_scale"]
    if p.get("round_caps"):
        k1 = p["top_mid_scale"]; head.append(ellipse_row((p["z_top_full"] + p["z_top"]) / 2 + 0.05, cy - hy * k1, cy + hy * k1, cx - hx * k1, cx + hx * k1))
    head.append(ellipse_row(p["z_top"], cy - hy * k, cy + hy * k, cx - hx * k, cx + hx * k))
    # stem bottom: the z=0 row is a sliver that makes the loft dip below Z=0; start with a
    # slightly shrunk copy of the 0.5 mm row and trim anything below Z=0 (the drawn bottom is flat)
    s1 = stem[1]; cy, cx, hy, hx = (s1[1] + s1[2]) / 2, (s1[3] + s1[4]) / 2, (s1[2] - s1[1]) / 2, (s1[4] - s1[3]) / 2
    k = p["stem_bottom_scale"]
    stem[0] = ellipse_row(0.0, cy - hy * k, cy + hy * k, cx - hx * k, cx + hx * k)
    # stem must end inside the head: shrink its last section a little
    last = stem[-1]; stem[-1] = [last[0], last[1] + 0.4, last[2] - 0.5, last[3] + 0.4, last[4] - 0.4]
    return stem, head, {"y_mid": y_mid, "x_mid": x_mid}


def median5(rows, keep_ends=2):
    a = np.array(rows, float); out = a.copy()
    for i in range(keep_ends, len(a) - keep_ends):
        out[i, 1:] = np.median(a[i - 2:i + 3, 1:], axis=0)
    return out.tolist()


def smooth(rows, keep_ends=2):
    a = np.array(rows, float); out = a.copy()
    for i in range(keep_ends, len(a) - keep_ends):
        out[i, 1:] = (a[i - 1, 1:] + 2 * a[i, 1:] + a[i + 1, 1:]) / 4
    return [[round(v, 3) for v in r] for r in out]


LOFT = '''{name}_wires = []
for r in {name}_rows:
    e = cq.Edge.makeEllipse((r[2] - r[1]) / 2, (r[4] - r[3]) / 2, pnt=cq.Vector((r[3] + r[4]) / 2, (r[1] + r[2]) / 2, r[0]), dir=cq.Vector(0, 0, 1), xdir=cq.Vector(0, 1, 0))
    {name}_wires.append(cq.Wire.assembleEdges([e]))
{name} = cq.Solid.makeLoft({name}_wires, False)
'''


def script(stem, head, p):
    n = p["nozzle"]
    return (f"stem_rows = {json.dumps(stem)}\nhead_rows = {json.dumps(head)}\n" + LOFT.format(name="stem") + LOFT.format(name="head")
            + f"nozzle = cq.Solid.makeCylinder({n['r']}, {n['length']}, pnt=cq.Vector({n['x']}, {n['y_tip']}, {n['z']}), dir=cq.Vector(0, 1, 0))\n"
            + 'nozzle = cq.Workplane("XY").newObject([nozzle]).edges("<Y").fillet(' + str(n['tip_round']) + ').val()\n'
            + "body = head.fuse(stem).fuse(nozzle)\nbody = body.cut(cq.Solid.makeBox(40, 40, 5, pnt=cq.Vector(-20, -20, -5)))\nresult = cq.Workplane(\"XY\").newObject([body])\n")


PARAMS = {
    "head_front_local": 3.99, "z_split": 14.9, "z_merge": 17.9, "nozzle_front_limit": 3.9,
    "front_z": [16.5, 17.0, 23.5, 24.0], "front_y": [-9.41, -9.61, -10.12, -10.02],
    "rear_growth": 3.0, "z_top_full": 30.5, "z_top": 30.92, "top_cap_scale": 0.45, "z_dense_until": 17.5, "z_bottom": 14.6, "bottom_cap_scale": 0.8, "stem_bottom_scale": 0.8, "stem_sparse": [2.0, 14.0],
    "nozzle": {"r": 2.85, "length": 6.0, "x": -4.45, "y_tip": -12.47, "z": 20.2, "tip_round": 0.6},
}

if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text())
    stem, head, datum = build_rows(measure(cfg), PARAMS)
    head = smooth(head)
    # long smooth lofts through many near-equal sections oscillate and fold (found by bisection):
    # keep 0.5 mm rows where the shape changes fast, 1 mm rows above the arch
    upper = [r for r in head[:-1] if r[0] > PARAMS["z_dense_until"]]
    head = [r for r in head if r[0] <= PARAMS["z_dense_until"]] + [r for r in upper if abs(r[0] - round(r[0])) < 1e-6 or r[0] == PARAMS["z_top_full"]] + head[-1:]
    stem = smooth(median5(stem))
    # straight part of the stem: many near-identical sections make the loft ripple; keep every 2 mm
    lo, hi = PARAMS["stem_sparse"]
    stem = [r for r in stem if not (lo < r[0] < hi) or abs(r[0] / 2 - round(r[0] / 2)) < 1e-6]
    code = script(stem, head, PARAMS)
    Path(sys.argv[2]).write_text(code)
    print(datum, len(stem), "stem rows", len(head), "head rows")
