"""Edges a drawing would show: skip seam edges and edges between tangent (smoothly joined) faces,
as drafting does with 'tangent edges hidden'."""
import numpy as np
import cadquery as cq
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
from OCP.TopExp import TopExp
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.BRep import BRep_Tool
from OCP.TopoDS import TopoDS


def drafting_polylines(shape, tangent_deg=4.0, per_mm=6):
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    out = []
    for i in range(1, m.Extent() + 1):
        e = cq.Edge(TopoDS.Edge_s(m.FindKey(i)))
        faces = [cq.Face(TopoDS.Face_s(f)) for f in m.FindFromIndex(i)]
        if len(faces) == 2 and faces[0].wrapped.IsSame(faces[1].wrapped):
            continue                                          # seam of a closed surface
        if len(faces) == 2:
            p = e.positionAt(0.5)
            n0, n1 = faces[0].normalAt(p), faces[1].normalAt(p)
            if abs(n0.dot(n1)) > np.cos(np.radians(tangent_deg)):
                continue                                      # smooth (tangent) join
        out.append(np.array([tuple(e.positionAt(t)) for t in np.linspace(0, 1, max(8, int(e.Length() * per_mm)))]))
    return out
