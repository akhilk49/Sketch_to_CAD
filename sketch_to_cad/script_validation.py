"""Generic geometry checks for reviewed scripts; no drawing-fidelity claim."""
import math


def _fold_location(shape, box):
    """Best-effort hint only (runs after the check has failed): the first Y where the
    cross-section vanishes, or collapses to under 20% of the slices 2 mm either side."""
    import cadquery as cq
    ys, areas, y = [], [], box.ymin + 0.25
    while y < box.ymax - 0.25:
        try:
            area = sum(face.Area() for face in shape.intersect(
                cq.Face.makePlane(3000, 3000, basePnt=(0, y, 0), dir=(0, 1, 0))).Faces())
        except Exception:
            area = 0.0
        ys.append(y)
        areas.append(area)
        y += 0.5
    for i, (y, area) in enumerate(zip(ys, areas)):
        if area <= 1e-6:
            return y
        if 4 <= i < len(areas) - 4 and area < 0.2 * min(areas[i - 4], areas[i + 4]):
            return y
    return None


def check_not_self_intersecting(shape):
    """A solid can pass isValid() yet have a surface that folds through itself; booleans,
    symmetry checks and STEP interchange then fail unpredictably. Reject it plainly."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Check
    if BRepAlgoAPI_Check(shape.wrapped, True, True).IsValid():
        return
    where = _fold_location(shape, shape.BoundingBox())
    raise ValueError("The surface folds or intersects itself" + (f" near Y={where:.0f} mm" if where is not None else "")
                     + ". This usually comes from a loft between neighbouring sections of very different size, for "
                     "example a tiny end cap right next to a large section. Make sizes change gradually between "
                     "neighbouring stations. It also happens where two bodies are joined or filleted along faces that touch exactly "
                     "(coincident or tangent surfaces): move one body slightly inside the other, or reduce the fillet.")


def _sampled_asymmetry(shape, cx, n=12):
    """Rough guide only: inside/outside on a grid symmetric about X = cx; where the two sides disagree."""
    import numpy as np
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    box = shape.BoundingBox()
    half = max(cx - box.xmin, box.xmax - cx)
    xs = cx + np.linspace(-half, half, n)                         # symmetric, so mirrored points are grid points
    ys, zs = np.linspace(box.ymin, box.ymax, n), np.linspace(box.zmin, box.zmax, n)
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    inside = np.zeros((n, n, n), bool)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            for k, z in enumerate(zs):
                classifier.Perform(gp_Pnt(float(x), float(y), float(z)), 1e-6)
                inside[i, j, k] = classifier.State() == TopAbs_IN
    unmatched = inside & ~inside[::-1]
    if not inside.any():
        return "A sampled check could not find the inside of the solid."
    if not unmatched.any():
        return f"A sampled check on a {n}x{n}x{n} grid found no asymmetry (it cannot confirm small differences)."
    i, j, k = np.nonzero(unmatched)
    return (f"A sampled check ({n}x{n}x{n} grid, rough) finds about {100 * unmatched.sum() / inside.sum():.0f} % of "
            f"the body without a mirror twin, within X {xs[i].min():.1f}..{xs[i].max():.1f}, "
            f"Y {ys[j].min():.1f}..{ys[j].max():.1f}, Z {zs[k].min():.1f}..{zs[k].max():.1f} mm.")


def validate_script_shape(shape, spec):
    if not shape.isValid() or len(shape.Solids()) != 1:
        raise ValueError("Script must produce exactly one valid solid.")
    check_not_self_intersecting(shape)
    box = shape.BoundingBox()
    bounds = [(box.xmin, box.xmax), (box.ymin, box.ymax), (box.zmin, box.zmax)]
    cx, cy = spec.center_x_mm, spec.center_y_mm
    expected = [(cx - spec.width_mm/2, cx + spec.width_mm/2), (cy - spec.height_mm/2, cy + spec.height_mm/2),
                (0, spec.depth_mm)]
    if any(abs(value-target) > 0.05 for pair, targets in zip(bounds, expected) for value, target in zip(pair, targets)):
        axes = "; ".join(f"{axis} actual [{actual[0]:.4f}, {actual[1]:.4f}], expected [{target[0]:.4f}, {target[1]:.4f}]"
                         for axis, actual, target in zip("XYZ", bounds, expected))
        raise ValueError("Script CAD bounds differ from the reviewed dimensions/origin (0.05 mm tolerance). "
                         + axes + ". Check axis mapping, station positions, spline extrema and origin; geometry was not resized. "
                         "For a loft, first recompute each section's own extent (centre +/- semi-axis): a smooth loft "
                         "through evenly spaced exact sections with one widest section exceeds them by only about "
                         "0.02-0.04 mm (measured; two equal widest neighbours bulge about 0.1 mm), so a larger error is "
                         "in the sections, cuts or other bodies, not the smoothness. Exception: when section CENTRES move "
                         "from station to station (a bending or tilting body), the loft bulges past the sections where its "
                         "centre path bends, by up to about 0.2 mm; keep centres in line near the extremes, or declare the "
                         "envelope from the built size.")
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
            remainder = shape.cut(shape.mirror("YZ", cq.Vector(cx, 0, 0)))
            if not remainder.isValid():
                # An invalid boolean result says nothing about symmetry; never report it as asymmetry.
                raise ValueError("Reviewed X symmetry could not be measured: the CAD kernel's mirror comparison failed "
                                 "on this geometry. This usually means tiny sliver faces (for example from clipping "
                                 "the body to a bounding box), which can also make the STEP file fragile. Simplify the "
                                 "construction rather than forcing the envelope.")
            difference = remainder.Volume(tol=1e-10)
            if not math.isfinite(difference):
                raise ValueError("Reviewed X symmetry could not be measured: the mirror comparison returned no volume.")
            if abs(difference) / volume > 1e-5:
                common = shape.intersect(shape.mirror("YZ", cq.Vector(cx, 0, 0))).Volume(tol=1e-10)
                # A body always overlaps its mirror about its own centre, and the two parts must add up. If not, the
                # kernel's boolean failed silently (seen on smooth lofts: "100 % unmatched", overlap 0): never report
                # that as asymmetry, and never pass it either.
                if common < 0.01 * volume or abs(volume - difference - common) > 1e-3 * volume:
                    raise ValueError("Reviewed X symmetry could not be measured exactly: the CAD kernel's mirror "
                                     f"comparison failed silently on this geometry (overlap {common:.1f} of {volume:.1f} mm3). "
                                     + _sampled_asymmetry(shape, cx) + " Drop symmetry_x, or check symmetry by eye in the "
                                     "TOP and FRONT views.")
                where = remainder.BoundingBox()  # the material that has no mirror twin: tells what to fix
                raise ValueError("Reviewed X symmetry check failed: the body has an asymmetric shape despite matching overall "
                                 f"bounds. Mirror plane X = {cx:g}; {difference:.1f} mm3 ({100 * difference / volume:.2f} % "
                                 f"of the body) has no mirror twin, within X {where.xmin:.1f}..{where.xmax:.1f}, "
                                 f"Y {where.ymin:.1f}..{where.ymax:.1f}, Z {where.zmin:.1f}..{where.zmax:.1f} mm. The plane is the "
                                 "centre of the overall X size, so a feature on one side also shifts it. Make that feature "
                                 "symmetric, or drop the symmetry check if the drawing is asymmetric there.")
            report["symmetry_x"] = {"verified": True, "one_sided_difference_mm3": difference,
                                    "max_relative_difference": 1e-5}
        results = []
        for section in checks.sections:
            cut = shape.intersect(cq.Face.makePlane(3000,3000,basePnt=(0,section.y_mm,0),dir=(0,1,0)))
            # Through-holes and slots legitimately split a slice into several faces; the check is
            # the slice's overall width/height. Folded surfaces are caught by the self-intersection check.
            if not cut.Faces():
                raise ValueError(f"Reviewed section at Y={section.y_mm} is empty: the solid does not cross that station.")
            box = cut.BoundingBox()
            # height_mm is the slice's own Z extent (top minus bottom). It used to be measured from Z=0, which
            # only fits bodies sitting on the base (the mouse); a raised slice (an earbud head) could never pass.
            # width_mm is likewise the slice's own X extent: a slice to one side of the part (a shaft's collar end,
            # a base lip) is not centred on it. symmetry_x above still pins the position of every slice.
            actual = [box.xlen,box.zlen]
            target = [section.width_mm,section.height_mm]
            if any(abs(a-b)>.1 for a,b in zip(actual,target)):
                raise ValueError(f"Reviewed section dimensions at Y={section.y_mm} do not match (0.1 mm tolerance): "
                                 f"actual X {box.xmin:.2f}..{box.xmax:.2f} (width {box.xlen:.2f}), Z {box.zmin:.2f}..{box.zmax:.2f} "
                                 f"(height {box.zlen:.2f}); expected width {section.width_mm:g}, height {section.height_mm:g}.")
            results.append({"y_mm":section.y_mm,"width_mm":box.xlen,"height_mm":box.zlen,"verified":True})
        report["reviewed_sections"] = results
    return report
