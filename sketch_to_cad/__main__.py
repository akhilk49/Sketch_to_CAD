import argparse
from pathlib import Path
import sys

from pydantic import ValidationError

from .engine import export_bundle
from .ir import parse_spec


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and validate a rounded solid blank from Geometry IR JSON.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New output directory; existing folders are preserved.")
    args = parser.parse_args()
    try:
        spec = parse_spec(args.input.read_text(encoding="utf-8"))
        report = export_bundle(spec, args.output)
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        print(f"Model generation failed: {error}", file=sys.stderr)
        return 1
    print(f"PASS: one valid solid, STEP round-trip and STL mesh checks.\nFiles: {args.output.resolve()}")
    print(f"Dimensions (mm): {report['cad']['dimensions_mm']}")
    print(f"Volume (mm^3): {report['cad']['volume_mm3']:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
