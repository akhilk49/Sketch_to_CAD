"""Build capped, solid lofts and check their actual station geometry."""
import math
import cadquery as cq
from .loft_ir import LoftedBody

ENVELOPE_TOLERANCE_MM = 0.02


def build_loft(spec: LoftedBody) -> cq.Shape:
    wires = []
    for s in spec.sections:
        arc = cq.Edge.makeEllipse(s.width_mm/2, s.height_mm, pnt=(0, s.y_mm, 0),
                                 dir=(0, -1, 0), xdir=(1, 0, 0), angle1=0, angle2=180)
        bottom = cq.Edge.makeLine((-s.width_mm/2, s.y_mm, 0), (s.width_mm/2, s.y_mm, 0))
        wires.append(cq.Wire.assembleEdges([arc, bottom]))
    return cq.Solid.makeLoft(wires, ruled=spec.interpolation == "ruled")


def validate_loft(shape: cq.Shape, spec: LoftedBody) -> dict:
    if not shape.isValid() or len(shape.Solids()) != 1:
        raise ValueError("Expected exactly one valid loft solid.")
    b = shape.BoundingBox()
    bounds = [(b.xmin, b.xmax), (b.ymin, b.ymax), (b.zmin, b.zmax)]
    expected = [(-spec.width_mm/2, spec.width_mm/2),
                (-spec.height_mm/2, spec.height_mm/2), (0, spec.depth_mm)]
    if any(abs(v-t) > ENVELOPE_TOLERANCE_MM for pair, targets in zip(bounds, expected) for v, t in zip(pair, targets)):
        raise ValueError("Loft exceeds or misses its requested envelope (0.02 mm tolerance); revise sections or use ruled interpolation.")
    volume = shape.Volume()
    if not math.isfinite(volume) or not 0 < volume <= spec.width_mm*spec.height_mm*spec.depth_mm:
        raise ValueError("Loft volume is outside its physical envelope.")
    if spec.expected_volume_mm3 is not None and not math.isclose(volume, spec.expected_volume_mm3, rel_tol=1e-7, abs_tol=1e-5):
        raise ValueError("Ruled loft volume differs from its analytic integral.")
    stations = []
    for s in spec.sections:
        plane = cq.Face.makePlane(3000, 3000, basePnt=(0, s.y_mm, 0), dir=(0, 1, 0))
        cut = shape.intersect(plane)
        if len(cut.Faces()) != 1:
            raise ValueError(f"Section {s.section_id} must have one filled cross-section.")
        actual = cut.BoundingBox()
        targets = (-s.width_mm/2, s.width_mm/2, 0, s.height_mm)
        if any(abs(v-t) > ENVELOPE_TOLERANCE_MM for v, t in zip((actual.xmin, actual.xmax, actual.zmin, actual.zmax), targets)):
            raise ValueError(f"Section {s.section_id} dimensions/position differ from input.")
        area = cut.Area()
        if not math.isclose(area, math.pi*s.width_mm*s.height_mm/4, rel_tol=1e-5, abs_tol=1e-4):
            raise ValueError(f"Section {s.section_id} area differs from the half ellipse.")
        # Sample the complete curved profile, including both sides of the crown.
        for i in range(13):
            angle = math.pi*i/12
            p = cq.Vertex.makeVertex(s.width_mm/2*math.cos(angle), s.y_mm, s.height_mm*math.sin(angle))
            if min(p.distance(edge) for edge in cut.Edges()) > ENVELOPE_TOLERANCE_MM:
                raise ValueError(f"Section {s.section_id} curved profile differs from input.")
        stations.append({"section_id": s.section_id, "y_mm": s.y_mm, "area_mm2": area,
                         "width_mm": actual.xlen, "height_mm": actual.zlen, "verified": True})
    return {"valid": True, "solid_count": 1, "bounds_mm": bounds,
            "dimensions_mm": [b.xlen, b.ylen, b.zlen], "volume_mm3": volume,
            "sections": stations, "envelope_tolerance_mm": ENVELOPE_TOLERANCE_MM,
            "construction": "solid capped half-ellipse loft; flat underside"}
