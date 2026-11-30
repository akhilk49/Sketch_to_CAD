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
        if not shape.exportStl(str(output / "blank.stl"), tolerance=.01, angularTolerance=.1, relative=False):
            raise ValueError("STL export failed.")
        (output / "worker.json").write_text(json.dumps({"status": "passed", "resource_limits": True, "cad": original}), encoding="utf-8")
        return 0
    except Exception as error:
        # No traceback, environment, credentials, or SDK responses in worker logs.
        (output / "worker.json").write_text(json.dumps({"status": "failed", "error": str(error)[:700]}), encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
