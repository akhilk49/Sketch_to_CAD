"""Generic geometry checks for reviewed scripts; no drawing-fidelity claim."""
import math


def validate_script_shape(shape, spec):
    if not shape.isValid() or len(shape.Solids()) != 1:
        raise ValueError("Script must produce exactly one valid solid.")
    box = shape.BoundingBox()
    bounds = [(box.xmin, box.xmax), (box.ymin, box.ymax), (box.zmin, box.zmax)]
    expected = [(-spec.width_mm/2, spec.width_mm/2), (-spec.height_mm/2, spec.height_mm/2), (0, spec.depth_mm)]
    if any(abs(value-target) > 0.05 for pair, targets in zip(bounds, expected) for value, target in zip(pair, targets)):
        axes = "; ".join(f"{axis} actual [{actual[0]:.4f}, {actual[1]:.4f}], expected [{target[0]:.4f}, {target[1]:.4f}]"
                         for axis, actual, target in zip("XYZ", bounds, expected))
        raise ValueError("Script CAD bounds differ from the reviewed dimensions/origin (0.05 mm tolerance). "
                         + axes + ". Check axis mapping, station positions, spline extrema and origin; geometry was not resized.")
    # Curved B-spline faces need tighter numerical integration than the kernel's
    # default when comparing successive STEP representations at 1e-8 relative.
    # This improves measurement accuracy; it does not relax export tolerances.
    volume = shape.Volume(tol=1e-10)
    if not math.isfinite(volume) or not 0 < volume <= (spec.width_mm+.1)*(spec.height_mm+.1)*(spec.depth_mm+.1):
        raise ValueError("Script solid has invalid volume.")
    if len(shape.Faces()) > 5000:
        raise ValueError("Script solid exceeds 5000 faces.")
    report = {"valid": True, "solid_count": 1, "bounds_mm": bounds,
            "dimensions_mm": [box.xlen, box.ylen, box.zlen], "volume_mm3": volume,
            "bounds_tolerance_mm": 0.05, "drawing_fidelity": "requires human inspection",
            "volume_integration_tolerance": 1e-10,
            "feature_dimensions": "not independently verified by generic script validation"}
    if spec.shape_checks is not None:
        import cadquery as cq
        checks = spec.shape_checks
        if checks.symmetry_x:
            difference = shape.cut(shape.mirror("YZ")).Volume(tol=1e-10)
            if not math.isfinite(difference) or abs(difference)/volume > 1e-5:
                raise ValueError("Reviewed X symmetry check failed: the body has an asymmetric shape despite matching overall bounds.")
            report["symmetry_x"] = {"verified": True, "one_sided_difference_mm3": difference,
                                    "max_relative_difference": 1e-5}
        results = []
        for section in checks.sections:
            cut = shape.intersect(cq.Face.makePlane(3000,3000,basePnt=(0,section.y_mm,0),dir=(0,1,0)))
            if len(cut.Faces()) != 1:
                raise ValueError(f"Reviewed section at Y={section.y_mm} must have one filled face.")
            box = cut.BoundingBox()
            actual = [box.xmin,box.xmax,box.zmin,box.zmax]
            target = [-section.width_mm/2,section.width_mm/2,0,section.height_mm]
            if any(abs(a-b)>.1 for a,b in zip(actual,target)):
                raise ValueError(f"Reviewed section dimensions at Y={section.y_mm} do not match (0.1 mm tolerance).")
            results.append({"y_mm":section.y_mm,"width_mm":box.xlen,"height_mm":box.zlen,"verified":True})
        report["reviewed_sections"] = results
    return report
