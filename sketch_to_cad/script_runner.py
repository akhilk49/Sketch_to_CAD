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
BUSY = "Another CAD script is running; try again after it finishes."
TIMEOUT_SECONDS = 90


def _lock_file():
    return Path(__file__).resolve().parents[1] / "outputs" / ".cad_worker.lock"


def _acquire_machine_slot(wait_seconds=0.0):
    """One CAD worker per computer: the web app and the MCP server are separate processes, so the
    thread lock alone would let both start a worker. The OS frees the lock if a process dies.
    wait_seconds > 0 queues (polling) instead of refusing at once."""
    import time
    path = _lock_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait_seconds
    while True:
        handle = open(path, "a+b")
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            handle.close()
            if time.monotonic() >= deadline:
                raise ValueError(BUSY) from None
            time.sleep(0.5)


def _release_machine_slot(handle):
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        handle.close()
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


STEP_READBACK = ("The model built as one valid solid ({built:.3f} mm3) in the CAD worker, but the saved STEP file "
                 "reads back as {count} solid(s) ({volumes} mm3), so it cannot be exported. The STEP format loses a "
                 "face boundary here; the geometry itself is not the problem. Known cause: a cut or opening in a "
                 "revolved surface whose curve touches the revolve axis (pole points), e.g. a revolved half-ellipse "
                 "or spline head with a flat face cut. Fix: stop the revolved curve just short of the axis (for "
                 "cq.Edge.makeEllipse use angle1=0.5, angle2=179.5) and close the profile with short straight lines "
                 "from the curve ends (a*cos(0.5 deg), b*sin(0.5 deg) for semi-axes a, b; compute with math.cos and "
                 "math.radians) down to the axis and along it; the tiny end discs change sizes by well under 0.01 mm. "
                 "sphere()/makeSphere are not affected.")


def _check_step_readback(shape, built_volume):
    """Name a STEP export that reads back as different geometry, instead of a misleading solid-count or
    bounds error further on. Diagnosis only: a gross difference (over 0.1 %) is reported here; the strict
    volume, bounds and round-trip checks that follow are unchanged."""
    solids = shape.Solids()
    volumes = [s.Volume() for s in solids]
    if len(solids) != 1 or not math.isclose(sum(volumes), built_volume, rel_tol=1e-3):
        raise ValueError(STEP_READBACK.format(built=built_volume, count=len(solids),
                                              volumes=", ".join(f"{v:.3f}" for v in volumes) or "none"))


def export_script_bundle(spec, output, wait_seconds=0.0):
    import cadquery as cq
    from .mesh import validate_stl
    from .script_validation import validate_script_shape
    output = output.resolve()
    if output.exists(): raise FileExistsError(f"Output already exists: {output}")
    if not (_worker_slot.acquire(timeout=wait_seconds) if wait_seconds > 0 else _worker_slot.acquire(blocking=False)):
        raise ValueError(BUSY)
    try:
        machine_slot = _acquire_machine_slot(wait_seconds)
    except ValueError:
        _worker_slot.release()
        raise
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
            _check_step_readback(shape, worker_result["cad"]["volume_mm3"])
            cad = validate_script_shape(shape, spec)
            # First save (worker's in-memory CAD -> STEP): writing fused smooth lofts to STEP shifts the
            # volume by ~1.1e-8 relative (measured on Challenge 10 REV B, also on its hand-built reference).
            # Founder approved 1e-6 (0.0001 %) for this comparison only, 7 Dec 2026; the STEP round trip
            # below and every other check keep their tolerances.
            if not math.isclose(cad["volume_mm3"], worker_result["cad"]["volume_mm3"], rel_tol=FIRST_STEP_SAVE_REL_TOL):
                raise ValueError(f"Script STEP volume differs from original worker CAD ({cad['volume_mm3']:.6f} vs "
                                 f"{worker_result['cad']['volume_mm3']:.6f} mm3). Usually a fragile boolean or fillet; simplify that joint.")
            # A second STEP export/import checks interchange stability.
            second = folder / "roundtrip.step"
            cq.exporters.export(shape, str(second), exportType="STEP", unit="MM")
            roundtrip = validate_script_shape(cq.importers.importStep(str(second)).val(), spec)
            if not math.isclose(cad["volume_mm3"], roundtrip["volume_mm3"], rel_tol=1e-8, abs_tol=1e-5):
                raise ValueError(f"Script STEP round-trip volume mismatch ({cad['volume_mm3']:.6f} vs {roundtrip['volume_mm3']:.6f} mm3). "
                                 "Usually a fragile boolean or fillet (faces that touch exactly, tiny slivers); simplify that joint.")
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
        _release_machine_slot(machine_slot)
        _worker_slot.release()
