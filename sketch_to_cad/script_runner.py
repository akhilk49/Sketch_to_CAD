"""Run reviewed scripts in a clean, bounded process and publish verified exports."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

_worker_slot = threading.Lock()
TIMEOUT_SECONDS = 90
MAX_EXPORT_BYTES = 100*1024**2


def worker_environment(folder):
    # Do not inherit keys, PYTHONPATH, user profile or other application secrets.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env.update(TEMP=str(folder), TMP=str(folder), HOME=str(folder), USERPROFILE=str(folder),
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONHASHSEED="0")
    return env


def run_worker(spec, folder):
    worker = Path(__file__).with_name("script_worker.py").resolve()
    source = folder / "worker_input.json"
    source.write_text(spec.model_dump_json(), encoding="utf-8")
    try:
        completed = subprocess.run([sys.executable, "-I", str(worker), str(source), str(folder)],
                                   cwd=folder, env=worker_environment(folder),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=TIMEOUT_SECONDS,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        raise ValueError("CAD script exceeded the 90-second worker time limit; no exports published.") from None
    result = folder / "worker.json"
    if not result.is_file() or result.stat().st_size > 32000:
        raise ValueError("CAD worker stopped or exceeded resource limits; no exports published.")
    result = json.loads(result.read_text(encoding="utf-8"))
    if completed.returncode or result.get("status") != "passed" or result.get("resource_limits") is not True:
        raise ValueError("CAD script failed: " + result.get("error", "worker resource limit"))
    return result


FIRST_STEP_SAVE_REL_TOL = 1e-6


def export_script_bundle(spec, output):
    import cadquery as cq
    from .mesh import validate_stl
    from .script_validation import validate_script_shape
    output = output.resolve()
    if output.exists(): raise FileExistsError(f"Output already exists: {output}")
    if not _worker_slot.acquire(blocking=False):
        raise ValueError("Another CAD script is running; try again after it finishes.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".script-", dir=output.parent) as temporary:
            folder = Path(temporary)
            worker_result = run_worker(spec, folder)
            for name in ("blank.step", "blank.stl"):
                path = folder / name
                if not path.is_file() or not 0 < path.stat().st_size <= MAX_EXPORT_BYTES:
                    raise ValueError("CAD worker export missing or exceeds 100 MB.")
            # Parse actual worker artifacts in trusted validation code. Never
            # trust a model-written report, or treat validity as drawing fidelity.
            shape = cq.importers.importStep(str(folder / "blank.step")).val()
            cad = validate_script_shape(shape, spec)
            # First save (worker's in-memory CAD -> STEP): writing fused smooth lofts to STEP shifts the
            # volume by ~1.1e-8 relative (measured on Challenge 10 REV B, also on its hand-built reference).
            # Founder approved 1e-6 (0.0001 %) for this comparison only, 7 Dec 2026; the STEP round trip
            # below and every other check keep their tolerances.
            if not math.isclose(cad["volume_mm3"], worker_result["cad"]["volume_mm3"], rel_tol=FIRST_STEP_SAVE_REL_TOL):
                raise ValueError("Script STEP volume differs from original worker CAD.")
            # A second STEP export/import checks interchange stability.
            second = folder / "roundtrip.step"
            cq.exporters.export(shape, str(second), exportType="STEP", unit="MM")
            roundtrip = validate_script_shape(cq.importers.importStep(str(second)).val(), spec)
            if not math.isclose(cad["volume_mm3"], roundtrip["volume_mm3"], rel_tol=1e-8, abs_tol=1e-5):
                raise ValueError("Script STEP round-trip volume mismatch.")
            mesh = validate_stl(folder / "blank.stl", spec, cad_reference=cad)
            if type(worker_result.get("collapsed_triangles_removed")) is int:
                mesh["collapsed_triangles_removed"] = worker_result["collapsed_triangles_removed"]
            if isinstance(worker_result.get("mesh_tolerance_mm"), float):
                mesh["mesh_tolerance_mm"] = worker_result["mesh_tolerance_mm"]
            report = {"status": "passed", "cadquery_version": cq.__version__,
                      "specification": spec.model_dump(mode="json"), "analytic_volume_mm3": None,
                      "cad": worker_result["cad"], "step_round_trip": cad, "stl": mesh,
                      "script_sha256": hashlib.sha256(spec.code.encode()).hexdigest(),
                      "execution": {"mode": "restricted AST interpreter in separate process",
                                    "resource_limits": True, "wall_timeout_seconds": TIMEOUT_SECONDS,
                                    "arbitrary_python": False, "os_security_sandbox": False},
                      "operation_history": [{"sequence": 1, "operation": "cad_script", "valid": True,
                                             "volume_mm3": cad["volume_mm3"]}],
                      "stl_coordinate_units": "mm (STL does not store unit metadata)",
                      "desktop_checks": {"solidworks": "pending", "blender": "pending"}}
            bundle = folder / "bundle"
            bundle.mkdir()
            for name in ("blank.step", "blank.stl"):
                (folder / name).rename(bundle / name)
            (bundle / "input.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
            (bundle / "model.cadscript").write_text(spec.code, encoding="utf-8")
            from .model_views import render_stl_views
            render_stl_views(bundle / "blank.stl", bundle / "model_views.png")
            report["model_views"] = {"filename":"model_views.png", "sha256":hashlib.sha256((bundle / "model_views.png").read_bytes()).hexdigest(),
                                     "note":"Actual STL projections, not a drawing-fidelity score."}
            (bundle / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            bundle.rename(output)
        return report
    finally:
        _worker_slot.release()
