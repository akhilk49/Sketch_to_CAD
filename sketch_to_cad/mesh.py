"""Independent checks on the actual binary STL bytes written by the CAD engine."""

from collections import Counter
import math
from pathlib import Path
import struct

from .ir import ModelSpec


def read_triangles(path: Path):
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError("STL header is incomplete.")
    count = struct.unpack_from("<I", data, 80)[0]
    if not 0 < count <= 1_000_000 or len(data) != 84 + count * 50:
        raise ValueError("STL triangle count or file length is invalid.")
    triangles = []
    for offset in range(84, len(data), 50):
        values = struct.unpack_from("<12fH", data, offset)
        if not all(math.isfinite(v) for v in values[:12]):
            raise ValueError("STL contains non-finite coordinates or normals.")
        triangles.append(tuple(tuple(values[i:i + 3]) for i in (3, 6, 9)))
    return triangles


def remove_collapsed_triangles(path: Path) -> int:
    """Drop triangles with two bit-identical vertices (zero-area mesher artefacts at
    revolve poles). Near-zero slivers are kept so the strict checks still see them."""
    data = path.read_bytes()
    if len(data) < 84:
        return 0
    count = struct.unpack_from("<I", data, 80)[0]
    kept = []
    for offset in range(84, min(len(data), 84 + count * 50), 50):
        record = data[offset:offset + 50]
        vertices = {record[12:24], record[24:36], record[36:48]}
        if len(vertices) == 3:
            kept.append(record)
    removed = count - len(kept)
    if removed:
        path.write_bytes(data[:80] + struct.pack("<I", len(kept)) + b"".join(kept))
    return removed


def validate_stl(path: Path, spec: ModelSpec, cad_reference: dict | None = None) -> dict:
    triangles = read_triangles(path)
    edges = Counter()
    orientation = Counter()
    signed_volume = 0.0
    for a, b, c in triangles:
        ab = tuple(b[i] - a[i] for i in range(3))
        ac = tuple(c[i] - a[i] for i in range(3))
        cross = (ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2], ab[0]*ac[1]-ab[1]*ac[0])
        if sum(x*x for x in cross) <= 1e-20:
            raise ValueError("STL contains a degenerate triangle.")
        signed_volume += sum(a[i]*cross[i] for i in range(3)) / 6
        for start, end in ((a, b), (b, c), (c, a)):
            key = tuple(sorted((start, end)))
            edges[key] += 1
            orientation[key] += 1 if start < end else -1
    if any(n != 2 for n in edges.values()) or any(orientation.values()):
        raise ValueError("STL is not a closed, consistently oriented two-manifold mesh.")
    bounds = [
        [min(p[i] for t in triangles for p in t), max(p[i] for t in triangles for p in t)]
        for i in range(3)
    ]
    if cad_reference is not None:
        expected = cad_reference["bounds_mm"]
    else:
        expected = [(-spec.width_mm/2, spec.width_mm/2), (-spec.height_mm/2, spec.height_mm/2), (0, spec.depth_mm)]
    tolerance = 0.03 if cad_reference is not None else 1e-4
    if any(not math.isclose(v, target, abs_tol=tolerance) for pair, targets in zip(bounds, expected) for v, target in zip(pair, targets)):
        raise ValueError("STL bounds do not match the requested model.")
    reference_volume = cad_reference["volume_mm3"] if cad_reference is not None else spec.expected_volume_mm3
    if reference_volume is None:
        raise ValueError("Smooth loft STL validation requires a validated CAD reference.")
    if not math.isclose(signed_volume, reference_volume, rel_tol=0.001):
        raise ValueError("STL volume differs from the reference volume by more than 0.1%.")
    return {"triangles": len(triangles), "closed_consistently_oriented": True,
            "bounds_mm": bounds, "volume_mm3": signed_volume, "volume_relative_tolerance": 0.001}
