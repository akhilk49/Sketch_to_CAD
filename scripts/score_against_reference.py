"""Compare an exported STEP with a challenge reference.

Usage:
  .venv\\Scripts\\python.exe scripts/score_against_reference.py <candidate.step> <challenge id, e.g. 05>
  .venv\\Scripts\\python.exe scripts/score_against_reference.py <candidate.step> <reference.step>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sketch_to_cad.reference_score import compare_files  # noqa: E402


def main(candidate, ref):
    reference = Path(ref) if ref.lower().endswith((".step", ".stp")) else ROOT / f"outputs/reference/challenge_{ref}/blank.step"
    if not reference.is_file():
        raise SystemExit(f"Reference not found: {reference}")
    r = compare_files(candidate, reference)
    print(json.dumps(r, indent=2))
    a = r["aligned"]
    print(f"\nSize error (mm) X {r['size_error_mm'][0]:+.2f}  Y {r['size_error_mm'][1]:+.2f}  Z {r['size_error_mm'][2]:+.2f}")
    if not a["boolean_ok"]:
        print(f"Volume ratio {r['volume_ratio']:.4f}   CAD booleans failed on this pair; "
              f"point-sampled aligned IoU about {a['sampled_iou']:.3f} (±0.01, {a['sampled_points']} points)")
        return
    raw = r["raw"]["iou"]
    raw_text = f"raw IoU {raw:.4f}" if raw is not None else "raw booleans failed"
    print(f"Volume ratio {r['volume_ratio']:.4f}   aligned IoU {a['iou']:.4f}   "
          f"extra {a['extra_mm3']:.1f} mm3   missing {a['missing_mm3']:.1f} mm3   ({raw_text})")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
