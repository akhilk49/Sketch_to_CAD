"""Trusted isolated-process entry point. The input script is interpreted, never exec'd."""
import json
from pathlib import Path
import sys

# -I excludes the working directory. Add only the trusted installed source root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    output = Path(sys.argv[2]).resolve()
    try:
        from sketch_to_cad.script_limits import apply_limits
        apply_limits()  # Establish limits before importing the native CAD stack.
        import cadquery as cq
        from sketch_to_cad.script_ir import ScriptModel
        from sketch_to_cad.script_language import Interpreter
        from sketch_to_cad.script_validation import validate_script_shape
        spec = ScriptModel.model_validate_json(Path(sys.argv[1]).read_text(encoding="utf-8"))
        shape = Interpreter().run(spec.code)
        original = validate_script_shape(shape, spec)
        cq.exporters.export(shape, str(output / "blank.step"), exportType="STEP", unit="MM")
        # 0.01 mm chordal tolerance, finer for small parts: on a ~43 mm earbud 0.01 mm lost 0.13 %
        # of the volume (the STL check allows 0.1 %). Never coarser than 0.01 mm.
        mesh_tolerance = min(0.01, max(0.001, 1e-4 * shape.BoundingBox().DiagonalLength))
        if not shape.exportStl(str(output / "blank.stl"), tolerance=mesh_tolerance, angularTolerance=.1, relative=False):
            raise ValueError("STL export failed.")
        # Same approved rule as the profile engine: drop only triangles with two bit-identical
        # vertices (zero-area artefacts at sphere/revolve poles). All STL checks still apply.
        from sketch_to_cad.mesh import remove_collapsed_triangles
        collapsed = remove_collapsed_triangles(output / "blank.stl")
        (output / "worker.json").write_text(json.dumps({"status": "passed", "resource_limits": True, "cad": original,
                                                        "collapsed_triangles_removed": collapsed,
                                                        "mesh_tolerance_mm": mesh_tolerance}), encoding="utf-8")
        return 0
    except Exception as error:
        # No traceback, environment, credentials, or SDK responses in worker logs.
        (output / "worker.json").write_text(json.dumps({"status": "failed", "error": str(error)[:700]}), encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
