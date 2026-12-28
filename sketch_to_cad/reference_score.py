"""Score a generated solid against a reference solid (benchmarking only; no drawing-fidelity claim).

Two comparisons:
  raw     - as exported, in each model's own coordinates;
  aligned - candidate translated so its bounding-box centre matches the reference's. Rough
            drawings do not fix the origin, so a correct part may legitimately sit elsewhere.
Metrics: bounding sizes, volume ratio, extra (candidate − reference) and missing
(reference − candidate) volumes, and IoU = common / union volume.

outer_shape_iou (aligned only) compares the OUTER SHAPE as the three main views show it: each solid is
replaced by its three-view hull (the voxels inside its top, front and side silhouettes at once), so
cavities no main view can see into (a bottle's inside, blind bores) count as filled and a hollow-vs-solid
disagreement no longer hides a correct outside. Through-holes along X, Y or Z stay visible. Voxel grid of
OUTER_GRID cells on the longest side (about ±1 cell). A separate number, never a replacement for IoU.

OpenCascade booleans can fail silently between some spline-surfaced solids and return the
input unchanged (seen on a lofted bottle: IoU 0.000 for a correctly sized part). Each metric
therefore cross-checks the two cuts against a direct intersection and against the bounding-box
overlap; on disagreement it reports "boolean_ok": False, iou None and a point-sampled IoU
estimate instead of a false number.
"""
import math
import random


def _volume(shape):
    return shape.Volume(tol=1e-8) if shape.Solids() else 0.0


def compare(candidate, reference):
    import cadquery as cq
    ref_v, cand_v = _volume(reference), _volume(candidate)
    rb, cb = reference.BoundingBox(), candidate.BoundingBox()

    def metrics(c):
        extra, missing = _volume(c.cut(reference)), _volume(reference.cut(c))
        common = cand_v - extra
        union = ref_v + extra
        direct = _volume(c.intersect(reference))
        tol = 1e-3 * max(ref_v, cand_v)
        overlap = _box_overlap(c.BoundingBox(), rb)
        ok = (abs(direct - common) <= tol and abs((ref_v - missing) - common) <= tol
              and not (common <= tol and overlap > 0.5 * min(ref_v, cand_v)))
        if ok:
            return {"extra_mm3": extra, "missing_mm3": missing, "iou": common / union if union > 0 else 0.0,
                    "boolean_ok": True}
        return {"extra_mm3": None, "missing_mm3": None, "iou": None, "boolean_ok": False,
                "sampled_iou": _sampled_iou(c, reference), "sampled_points": SAMPLES}

    shift = cq.Vector(rb.center.x - cb.center.x, rb.center.y - cb.center.y, rb.center.z - cb.center.z)
    result = {
        "reference_size_mm": [rb.xlen, rb.ylen, rb.zlen],
        "candidate_size_mm": [cb.xlen, cb.ylen, cb.zlen],
        "size_error_mm": [cb.xlen - rb.xlen, cb.ylen - rb.ylen, cb.zlen - rb.zlen],
        "reference_volume_mm3": ref_v, "candidate_volume_mm3": cand_v,
        "volume_ratio": cand_v / ref_v if ref_v else math.nan,
        "raw": metrics(candidate),
        "alignment_shift_mm": [shift.x, shift.y, shift.z],
        "aligned": metrics(candidate.translate(shift)),
    }
    try:
        result["outer_shape_iou"] = outer_shape_iou(candidate.translate(shift), reference)
    except Exception as error:  # a scoring aid; never block the volume comparison
        result["outer_shape_iou"], result["outer_shape_error"] = None, str(error)
    return result


OUTER_GRID = 128


def _silhouette_masks(shape, lo, step, dims):
    """Filled top (XY), front (XZ) and side (YZ) silhouettes of a solid on the voxel grid."""
    import numpy as np
    from PIL import Image, ImageDraw
    box = shape.BoundingBox()
    verts, triangles = shape.tessellate(max(1e-3, 2e-4 * box.DiagonalLength))
    pts = np.array([[v.x, v.y, v.z] for v in verts])
    cells = (pts - lo) / step
    masks = []
    for a, b in ((0, 1), (0, 2), (1, 2)):
        image = Image.new("1", (dims[a], dims[b]), 0)
        draw = ImageDraw.Draw(image)
        for tri in triangles:
            draw.polygon([(cells[i][a] - 0.5, cells[i][b] - 0.5) for i in tri], fill=1)
        masks.append(np.array(image, dtype=bool).T)  # index [a, b]
    return masks


def _three_view_hull(shape, lo, step, dims):
    xy, xz, yz = _silhouette_masks(shape, lo, step, dims)
    return xy[:, :, None] & xz[:, None, :] & yz[None, :, :]


def outer_shape_iou(candidate, reference, grid=OUTER_GRID):
    """IoU of the two three-view hulls on one voxel grid over both solids (positions as given)."""
    import numpy as np
    a, b = candidate.BoundingBox(), reference.BoundingBox()
    lo = np.array([min(a.xmin, b.xmin), min(a.ymin, b.ymin), min(a.zmin, b.zmin)])
    hi = np.array([max(a.xmax, b.xmax), max(a.ymax, b.ymax), max(a.zmax, b.zmax)])
    step = float((hi - lo).max()) / grid
    dims = [max(1, int(np.ceil(v / step))) for v in hi - lo]
    ha, hb = _three_view_hull(candidate, lo, step, dims), _three_view_hull(reference, lo, step, dims)
    union = np.count_nonzero(ha | hb)
    return float(np.count_nonzero(ha & hb) / union) if union else 0.0


SAMPLES = 4000


def _box_overlap(a, b):
    sides = [min(a.xmax, b.xmax) - max(a.xmin, b.xmin), min(a.ymax, b.ymax) - max(a.ymin, b.ymin),
             min(a.zmax, b.zmax) - max(a.zmin, b.zmin)]
    return math.prod(sides) if all(v > 0 for v in sides) else 0.0


def _sampled_iou(candidate, reference, samples=SAMPLES, seed=1):
    """Monte Carlo IoU from point-in-solid tests over the joint bounding box (about ±0.01 at 4000)."""
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    a, b = candidate.BoundingBox(), reference.BoundingBox()
    lo = [min(a.xmin, b.xmin), min(a.ymin, b.ymin), min(a.zmin, b.zmin)]
    hi = [max(a.xmax, b.xmax), max(a.ymax, b.ymax), max(a.zmax, b.zmax)]
    cc, cr = BRepClass3d_SolidClassifier(candidate.wrapped), BRepClass3d_SolidClassifier(reference.wrapped)
    rng, either, both = random.Random(seed), 0, 0
    for _ in range(samples):
        p = gp_Pnt(*(rng.uniform(l, h) for l, h in zip(lo, hi)))
        cc.Perform(p, 1e-6)
        cr.Perform(p, 1e-6)
        i, j = cc.State() == TopAbs_IN, cr.State() == TopAbs_IN
        either += i or j
        both += i and j
    return both / either if either else 0.0


def compare_files(candidate_step, reference_step, turn_z=0):
    """turn_z: turn the candidate by this many degrees about the vertical axis first."""
    import cadquery as cq
    load = lambda p: cq.importers.importStep(str(p)).val()
    return compare(load(candidate_step).rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn_z), load(reference_step))
