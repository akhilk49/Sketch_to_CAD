"""Build a real B-rep, validate it, then publish a verified export bundle."""

import json
import math
from pathlib import Path
import tempfile

import cadquery as cq

from .ir import (BlindHole, BlankDimensions, Feature, FeatureModel, ModelSpec,
                 RectangularRecess, ThroughHole, ordered_features)
from .mesh import validate_stl
from .loft_ir import LoftedBody
from .loft import build_loft, validate_loft
from .profile_ir import ProfileModel


def apply_feature(shape: cq.Shape, spec: ModelSpec, feature: Feature) -> cq.Shape:
    # Use a fixed base coordinate frame. A prior asymmetric cut must never move
    # the origin of subsequent features to the remaining face's center of mass.
    tool = cq.Workplane("XY", origin=(feature.x_mm, feature.y_mm, spec.depth_mm))
    if isinstance(feature, (ThroughHole, BlindHole)):
        depth = spec.depth_mm if isinstance(feature, ThroughHole) else feature.depth_mm
        cutter = tool.circle(feature.diameter_mm/2).extrude(-depth)
    else:
        cutter = tool.rect(feature.width_mm, feature.height_mm).extrude(-feature.depth_mm)
    return cq.Workplane("XY").newObject([shape]).cut(cutter).val()


def build_with_history(spec: ModelSpec) -> tuple[cq.Shape, list[dict]]:
    from .script_ir import ScriptModel
    if isinstance(spec, ScriptModel):
        raise ValueError("CAD scripts must use export_bundle for isolated worker execution.")
    if isinstance(spec, ProfileModel):
        from .profile_engine import build_profile_with_history
        return build_profile_with_history(spec)
    if isinstance(spec, LoftedBody):
        shape = build_loft(spec)
        result = validate_loft(shape, spec)
        return shape, [{"sequence": 1, "operation": "lofted_body", "valid": True,
                        "volume_mm3": result["volume_mm3"]}]
    # Fillet the 2D profile before extrusion: front/back rims remain sharp.
    model = (
        cq.Workplane("XY")
        .sketch().rect(spec.width_mm, spec.height_mm)
        .vertices().fillet(spec.corner_radius_mm)
        .finalize().extrude(spec.depth_mm)
    )
    shape = model.val()
    features = ordered_features(spec)
    base = {name: getattr(spec, name) for name in BlankDimensions.model_fields}
    validate_shape(shape, FeatureModel(**base, schema_version="2", features=()))
    history = []
    for index, feature in enumerate(features, 1):
        try:
            shape = apply_feature(shape, spec, feature)
            partial = FeatureModel(**base, schema_version="2", features=features[:index])
            result = validate_shape(shape, partial)
        except (ValueError, RuntimeError) as error:
            raise ValueError(f"Feature {index} ({feature.feature_id}, {feature.operation}) failed: {error}") from error
        history.append({"sequence": index, "feature_id": feature.feature_id,
                        "operation": feature.operation, "valid": True,
                        "volume_mm3": result["volume_mm3"]})
    return shape, history


def build_blank(spec: ModelSpec) -> cq.Shape:
    return build_with_history(spec)[0]


def validate_recess(shape: cq.Shape, spec: ModelSpec, feature: RectangularRecess | None = None) -> dict:
    """Check the actual floor and four walls, including their position and size."""
    recess = feature if feature is not None else spec.display_recess
    if recess is None:
        return {}
    x, y = recess.width_mm / 2, recess.height_mm / 2
    top, floor = spec.depth_mm, spec.depth_mm - recess.depth_mm
    expected_faces = [
        ((-x, x, -y, y, floor, floor), recess.width_mm * recess.height_mm),
        ((-x, -x, -y, y, floor, top), recess.height_mm * recess.depth_mm),
        ((x, x, -y, y, floor, top), recess.height_mm * recess.depth_mm),
        ((-x, x, -y, -y, floor, top), recess.width_mm * recess.depth_mm),
        ((-x, x, y, y, floor, top), recess.width_mm * recess.depth_mm),
    ]
    cx, cy = (feature.x_mm, feature.y_mm) if feature is not None else (0, 0)
    expected_faces = [((b[0]+cx, b[1]+cx, b[2]+cy, b[3]+cy, b[4], b[5]), area)
                      for b, area in expected_faces]
    planar_faces = []
    for face in shape.Faces():
        if face.geomType() == "PLANE":
            b = face.BoundingBox()
            planar_faces.append(((b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax), face.Area()))
    for expected_bounds, expected_area in expected_faces:
        matches = [bounds for bounds, area in planar_faces
                   if all(math.isclose(a, b, rel_tol=0, abs_tol=1e-6) for a, b in zip(bounds, expected_bounds))
                   and math.isclose(area, expected_area, rel_tol=1e-9, abs_tol=1e-6)]
        if len(matches) != 1:
            raise ValueError("Recess floor/walls do not match the requested size, placement or depth.")
    return {"feature_id": recess.feature_id, "verified": True,
            "opening_dimensions_mm": [recess.width_mm, recess.height_mm],
            "center_xy_mm": [cx, cy], "top_z_mm": top, "floor_z_mm": floor,
            "depth_mm": top - floor, "floor_and_four_walls_verified": True}


def _circle_matches(edge: cq.Edge, x: float, y: float, z: float, radius: float) -> bool:
    return (edge.geomType() == "CIRCLE"
            and math.isclose(edge.radius(), radius, rel_tol=0, abs_tol=1e-6)
            and math.isclose(edge.Length(), 2*math.pi*radius, rel_tol=1e-9, abs_tol=1e-6)
            and all(math.isclose(a, target, rel_tol=0, abs_tol=1e-6)
                    for a, target in zip(edge.Center().toTuple(), (x, y, z))))


def validate_holes(shape: cq.Shape, spec: ModelSpec, feature: ThroughHole | BlindHole | None = None) -> dict:
    """Verify bore walls/rims and the circular planar floor of a blind hole."""
    holes = feature if feature is not None else spec.corner_holes
    if holes is None:
        return {}
    blind = isinstance(feature, BlindHole)
    radius = holes.diameter_mm / 2
    depth = feature.depth_mm if blind else spec.depth_mm
    floor_z = spec.depth_mm - depth
    label = "Blind-hole" if blind else "Through-hole"
    cylindrical_faces = [face for face in shape.Faces() if face.geomType() == "CYLINDER"]
    verified = []
    centers = [(feature.x_mm, feature.y_mm)] if feature is not None else spec.hole_centers_mm
    for x, y in centers:
        expected = (x-radius, x+radius, y-radius, y+radius, floor_z, spec.depth_mm)
        matches = []
        for face in cylindrical_faces:
            b = face.BoundingBox()
            bounds = (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax)
            if (all(math.isclose(a, target, rel_tol=0, abs_tol=1e-6) for a, target in zip(bounds, expected))
                    and math.isclose(face.Area(), 2*math.pi*radius*depth, rel_tol=1e-9, abs_tol=1e-6)):
                circles = [edge for edge in face.Edges() if edge.geomType() == "CIRCLE"]
                for z in (floor_z, spec.depth_mm):
                    openings = [edge for edge in circles
                                if _circle_matches(edge, x, y, z, radius)]
                    if len(openings) != 1:
                        raise ValueError(f"{label} must have full circular rims at the expected Z planes.")
                matches.append(face)
        if len(matches) != 1:
            raise ValueError(f"{label} bore does not match the requested center, diameter or depth.")
        entry = {"center_xy_mm": [x, y], "diameter_mm": 2*radius,
                 "z_range_mm": [floor_z, spec.depth_mm]}
        if blind:
            floors = []
            for face in shape.Faces():
                if face.geomType() != "PLANE":
                    continue
                b = face.BoundingBox()
                actual = (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax)
                floor_bounds = (*expected[:4], floor_z, floor_z)
                if (all(math.isclose(a, target, rel_tol=0, abs_tol=1e-6) for a, target in zip(actual, floor_bounds))
                        and math.isclose(face.Area(), math.pi*radius**2, rel_tol=1e-9, abs_tol=1e-6)
                        and len(face.Edges()) == 1
                        and _circle_matches(face.Edges()[0], x, y, floor_z, radius)):
                    floors.append(face)
            if len(floors) != 1:
                raise ValueError("Blind-hole must have one flat circular floor at the specified depth.")
            entry.update(depth_mm=depth, floor_z_mm=floor_z, remaining_floor_mm=floor_z,
                         top_opening_verified=True, flat_floor_verified=True)
        else:
            entry["both_openings_verified"] = True
        verified.append(entry)
    report = {"feature_id": holes.feature_id, "verified": True, "count": len(verified), "holes": verified}
    if feature is None:
        report["edge_offset_to_centers_mm"] = holes.edge_offset_mm
    return report


def validate_shape(shape: cq.Shape, spec: ModelSpec) -> dict:
    from .script_ir import ScriptModel
    if isinstance(spec, ScriptModel):
        from .script_validation import validate_script_shape
        return validate_script_shape(shape, spec)
    if isinstance(spec, LoftedBody):
        return validate_loft(shape, spec)
    if isinstance(spec, ProfileModel):
        from .profile_engine import validate_profile_shape
        return validate_profile_shape(shape, spec)
    if not shape.isValid() or len(shape.Solids()) != 1:
        raise ValueError("Expected exactly one valid CAD solid.")
    box = shape.BoundingBox()
    bounds = [(box.xmin, box.xmax), (box.ymin, box.ymax), (box.zmin, box.zmax)]
    expected = [(-spec.width_mm/2, spec.width_mm/2), (-spec.height_mm/2, spec.height_mm/2), (0, spec.depth_mm)]
    if any(not math.isclose(v, target, rel_tol=0, abs_tol=1e-6) for pair, targets in zip(bounds, expected) for v, target in zip(pair, targets)):
        raise ValueError("CAD bounds differ from the requested dimensions or origin.")
    volume = shape.Volume()
    if not math.isclose(volume, spec.expected_volume_mm3, rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError("CAD volume differs from the analytic rounded-profile volume.")
    report = {"valid": True, "solid_count": 1, "bounds_mm": bounds,
              "dimensions_mm": [box.xlen, box.ylen, box.zlen], "volume_mm3": volume}
    if isinstance(spec, FeatureModel):
        report["features"] = [
            {"operation": feature.operation, **(
                validate_recess(shape, spec, feature) if isinstance(feature, RectangularRecess)
                else validate_holes(shape, spec, feature))}
            for feature in spec.features
        ]
    else:
        if spec.display_recess:
            report["display_recess"] = validate_recess(shape, spec)
        if spec.corner_holes:
            report["corner_holes"] = validate_holes(shape, spec)
    return report


def export_bundle(spec: ModelSpec, output: Path) -> dict:
    from .script_ir import ScriptModel
    if isinstance(spec, ScriptModel):
        from .script_runner import export_script_bundle
        return export_script_bundle(spec, output)
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"Output already exists; choose a new folder to preserve it: {output}")
    shape, history = build_with_history(spec)
    original = validate_shape(shape, spec)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exports remain private in a temporary directory until every check passes.
    with tempfile.TemporaryDirectory(prefix=".cad-", dir=output.parent) as temporary:
        staging = Path(temporary) / "bundle"
        staging.mkdir()
        step_path, stl_path = staging / "blank.step", staging / "blank.stl"
        cq.exporters.export(shape, str(step_path), exportType="STEP", unit="MM")
        if not shape.exportStl(str(stl_path), tolerance=0.01, angularTolerance=0.1, relative=False):
            raise ValueError("CAD engine failed to export STL.")
        collapsed = 0
        if isinstance(spec, ProfileModel):
            from .mesh import remove_collapsed_triangles
            collapsed = remove_collapsed_triangles(stl_path)
        round_trip = validate_shape(cq.importers.importStep(str(step_path)).val(), spec)
        if not math.isclose(original["volume_mm3"], round_trip["volume_mm3"], rel_tol=1e-8, abs_tol=1e-5):
            raise ValueError("STEP round-trip volume differs from original CAD.")
        mesh = (validate_stl(stl_path, spec, cad_reference=original) if isinstance(spec, (LoftedBody, ProfileModel))
                else validate_stl(stl_path, spec))
        report = {
            "status": "passed", "cadquery_version": cq.__version__,
            "specification": spec.model_dump(exclude_none=True), "analytic_volume_mm3": spec.expected_volume_mm3,
            "cad": original, "step_round_trip": round_trip, "stl": mesh,
            "operation_history": history,
            **({"stl_collapsed_triangles_removed": collapsed} if isinstance(spec, ProfileModel) else {}),
            "stl_coordinate_units": "mm (STL does not store unit metadata)",
            "stl_linear_deflection_mm": 0.01, "stl_angular_deflection_radians": 0.1,
            "desktop_checks": {"solidworks": "pending", "blender": "pending"},
        }
        (staging / "input.json").write_text(spec.model_dump_json(indent=2, exclude_none=True) + "\n", encoding="utf-8")
        (staging / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        staging.rename(output)
    return report
