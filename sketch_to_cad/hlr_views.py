"""Hidden-line orthographic projections of a CAD solid (visible edges only).

Each view is defined by the direction toward the viewer and the direction that points
right on paper; up on paper is toward_viewer × right. The result is a list of
(smooth, polyline) pairs in millimetres in that paper frame, where `smooth` marks
tangent (G1) edges that drawings usually show light or omit.
"""
import numpy as np

VIEWS = {
    "front": ((0, -1, 0), (1, 0, 0)),   # from -Y: X right, Z up
    "side": ((1, 0, 0), (0, 1, 0)),     # from +X: Y right, Z up
    "top": ((0, 0, 1), (1, 0, 0)),      # from +Z: X right, Y up
}


def project(shape, toward_viewer, right, step_mm=0.6, max_points=80):
    import cadquery as cq
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape

    wrapped = shape.wrapped if hasattr(shape, "wrapped") else shape
    algo = HLRBRep_Algo()
    algo.Add(wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*toward_viewer), gp_Dir(*right))))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    lines = []
    for comp, smooth in ((h.VCompound(), False), (h.OutLineVCompound(), False), (h.Rg1LineVCompound(), True)):
        if comp is None or comp.IsNull():
            continue
        for edge in cq.Shape.cast(comp).Edges():
            n = max(2, min(max_points, int(edge.Length() / step_mm) + 2))
            lines.append((smooth, [(p.x, p.y) for p in (edge.positionAt(t) for t in np.linspace(0, 1, n))]))
    return lines


def view_extents(shape, name):
    """Paper-frame (u_min, u_max, v_min, v_max) of a named view from the solid's bounding box."""
    b = shape.BoundingBox()
    return {"front": (b.xmin, b.xmax, b.zmin, b.zmax),
            "side": (b.ymin, b.ymax, b.zmin, b.zmax),
            "top": (b.xmin, b.xmax, b.ymin, b.ymax)}[name]
