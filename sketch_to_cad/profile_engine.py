"""Build version 5 profile bodies and verify them against independent 2D maths."""
from __future__ import annotations

import math

import cadquery as cq

from . import profile_geometry as pg
from .ir import ThroughHole
from .profile_ir import ProfileModel

BOUNDS_TOLERANCE_MM = 1e-6
VOLUME_RELATIVE_TOLERANCE = 1e-8
EDGE_TOLERANCE_MM = 1e-6
SAMPLES = (0.0, 0.25, 0.5, 0.75)


def _point3d(spec: ProfileModel, p, z=0.0):
    # Extrusion profiles live in XY at Z=z; revolve profiles are (radius X, Z) at Y=0.
    if spec.body.operation == "extrude":
        return cq.Vector(p[0], p[1], z)
    return cq.Vector(p[0], 0.0, p[1])


def _wire(spec: ProfileModel, segments) -> cq.Wire:
    edges = []
    for s in segments:
        if isinstance(s, pg.Line):
            edges.append(cq.Edge.makeLine(_point3d(spec, s.start), _point3d(spec, s.end)))
        else:
            edges.append(cq.Edge.makeThreePointArc(_point3d(spec, s.start), _point3d(spec, s.point(0.5)),
                                                   _point3d(spec, s.end)))
    return cq.Wire.assembleEdges(edges)


def build_profile_body(spec: ProfileModel) -> cq.Shape:
    resolved = spec.resolved
    outer = _wire(spec, resolved.outer.segments)
    if spec.body.operation == "extrude":
        inner = [_wire(spec, loop.segments) for loop in resolved.inner]
        return cq.Solid.extrudeLinear(outer, inner, cq.Vector(0, 0, spec.body.depth_mm))
    return cq.Solid.revolve(outer, [], 360, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))


def _planar_faces_at(shape, z):
    faces = []
    for face in shape.Faces():
        if face.geomType() == "PLANE":
            b = face.BoundingBox()
            if abs(b.zmin - z) < 1e-7 and abs(b.zmax - z) < 1e-7:
                faces.append(face)
    return faces


def _check_on_edges(points, edges, message):
    for p in points:
        vertex = cq.Vertex.makeVertex(p.x, p.y, p.z)
        if min(vertex.distance(edge) for edge in edges) > EDGE_TOLERANCE_MM:
            raise ValueError(message)


def _profile_report(spec: ProfileModel) -> dict:
    resolved = spec.resolved
    arcs = []
    for loop in resolved.loops:
        for index, s in enumerate(loop.segments, 1):
            if isinstance(s, pg.Arc):
                arcs.append({"loop": loop.label, "segment": index, "center_mm": list(s.center),
                             "radius_mm": s.radius, "sweep_deg": math.degrees(s.sweep)})
    return {"operation": spec.body.operation, "net_profile_area_mm2": resolved.area,
            "loops": len(resolved.loops), "segments": sum(len(l.segments) for l in resolved.loops),
            "resolved_arcs": arcs}


def validate_profile_shape(shape: cq.Shape, spec: ProfileModel) -> dict:
    """One valid solid; analytic bounds/volume; profile edges present at their exact positions."""
    from .engine import validate_holes, validate_recess
    if not shape.isValid() or len(shape.Solids()) != 1:
        raise ValueError("Expected exactly one valid CAD solid.")
    box = shape.BoundingBox()
    bounds = [(box.xmin, box.xmax), (box.ymin, box.ymax), (box.zmin, box.zmax)]
    if any(abs(v - t) > BOUNDS_TOLERANCE_MM
           for pair, targets in zip(bounds, spec.expected_bounds_mm) for v, t in zip(pair, targets)):
        raise ValueError(f"CAD bounds {bounds} differ from the profile's analytic bounds {spec.expected_bounds_mm}.")
    volume = shape.Volume()
    if not math.isclose(volume, spec.expected_volume_mm3, rel_tol=VOLUME_RELATIVE_TOLERANCE, abs_tol=1e-6):
        raise ValueError(f"CAD volume {volume:.6f} mm³ differs from the analytic {spec.expected_volume_mm3:.6f} mm³.")
    resolved = spec.resolved
    profile = _profile_report(spec)
    if spec.body.operation == "extrude":
        bottoms = _planar_faces_at(shape, 0.0)
        through = sum(math.pi * (f.diameter_mm / 2) ** 2 for f in spec.features if isinstance(f, ThroughHole))
        if len(bottoms) != 1 or not math.isclose(bottoms[0].Area(), resolved.area - through, rel_tol=1e-9, abs_tol=1e-6):
            raise ValueError("Bottom face does not match the profile's net area.")
        edges = bottoms[0].Edges()
        for loop in resolved.loops:
            _check_on_edges([_point3d(spec, s.point(t)) for s in loop.segments for t in SAMPLES], edges,
                            f"{loop.label}: CAD outline differs from the specified segments.")
        openings = sum(f.width_mm * f.height_mm if hasattr(f, "width_mm") else math.pi * (f.diameter_mm / 2) ** 2
                       for f in spec.features)
        top_area = sum(face.Area() for face in _planar_faces_at(shape, spec.depth_mm))
        if not math.isclose(top_area, resolved.area - openings, rel_tol=1e-9, abs_tol=1e-6):
            raise ValueError("Top face area does not match the profile minus feature openings.")
        profile.update(bottom_face_area_mm2=bottoms[0].Area(), top_face_area_mm2=top_area,
                       outline_verified_at_z_mm=[0.0])
    else:
        (rmin, rmax), (zmin, zmax) = (0.0, bounds[0][1] + 10), (bounds[2][0] - 10, bounds[2][1] + 10)
        half_plane = cq.Face.makeFromWires(cq.Wire.makePolygon(
            [cq.Vector(rmin, 0, zmin), cq.Vector(rmax, 0, zmin), cq.Vector(rmax, 0, zmax), cq.Vector(rmin, 0, zmax)],
            close=True))
        section = shape.intersect(half_plane)
        faces = section.Faces()
        if len(faces) != 1 or not math.isclose(faces[0].Area(), resolved.area, rel_tol=1e-7, abs_tol=1e-6):
            raise ValueError("Revolved cross-section does not match the profile area.")
        _check_on_edges([_point3d(spec, s.point(t)) for s in resolved.outer.segments for t in SAMPLES],
                        faces[0].Edges(), "Revolved cross-section differs from the specified profile segments.")
        profile.update(section_area_mm2=faces[0].Area(), max_radius_mm=bounds[0][1])
    report = {"valid": True, "solid_count": 1, "bounds_mm": bounds,
              "dimensions_mm": [box.xlen, box.ylen, box.zlen], "volume_mm3": volume,
              "analytic_volume_mm3": spec.expected_volume_mm3, "profile": profile}
    if spec.features:
        report["features"] = [
            {"operation": f.operation, **(validate_recess(shape, spec, f) if f.operation == "rectangular_recess"
                                          else validate_holes(shape, spec, f))}
            for f in spec.features]
    return report


def build_profile_with_history(spec: ProfileModel):
    from .engine import apply_feature
    shape = build_profile_body(spec)
    try:
        result = validate_profile_shape(shape, spec.model_copy(update={"features": ()}))
    except (ValueError, RuntimeError) as error:
        raise ValueError(f"Base {spec.body.operation} failed: {error}") from error
    history = [{"sequence": 0, "operation": f"profile_{spec.body.operation}", "valid": True,
                "volume_mm3": result["volume_mm3"]}]
    for index, feature in enumerate(spec.features, 1):
        try:
            shape = apply_feature(shape, spec, feature)
            result = validate_profile_shape(shape, spec.model_copy(update={"features": spec.features[:index]}))
        except (ValueError, RuntimeError) as error:
            raise ValueError(f"Feature {index} ({feature.feature_id}, {feature.operation}) failed: {error}") from error
        history.append({"sequence": index, "feature_id": feature.feature_id, "operation": feature.operation,
                        "valid": True, "volume_mm3": result["volume_mm3"]})
    return shape, history
