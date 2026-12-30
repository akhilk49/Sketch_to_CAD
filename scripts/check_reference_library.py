"""Build technique scripts from references/techniques in the normal restricted worker (all, or those named).
Usage: .venv\\Scripts\\python.exe scripts\\check_reference_library.py [name ...] [--views folder]"""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.mcp_server import _envelope  # noqa: E402
from sketch_to_cad.reference_library import entries, envelope  # noqa: E402
from sketch_to_cad.script_ir import ScriptModel  # noqa: E402
from sketch_to_cad.script_runner import export_script_bundle  # noqa: E402


def build(path, output):
    size = {"center_x_mm": 0, "center_y_mm": 0} | envelope(path)
    spec = ScriptModel.model_validate({
        "schema_version": "4", "operation": "cad_script", "units": "mm", "coordinate_system": "xy_centered_z_positive",
        **_envelope(**size), "plan": path.stem, "code": path.read_text(encoding="utf-8")})
    return export_script_bundle(spec, output, wait_seconds=300)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--views", type=Path, help="copy each model_views.png here as <name>.png")
    args = parser.parse_args()
    failed = 0
    for name, path in entries().items():
        if path.suffix != ".cadscript" or (args.names and name not in args.names):
            continue
        with tempfile.TemporaryDirectory() as folder:
            try:
                build(path, Path(folder) / "export")
                print(f"{name}: passed")
                if args.views:
                    args.views.mkdir(parents=True, exist_ok=True)
                    shutil.copy(Path(folder) / "export/model_views.png", args.views / f"{name}.png")
            except Exception as error:
                failed += 1
                print(f"{name}: FAILED {error}")
    raise SystemExit(bool(failed))
