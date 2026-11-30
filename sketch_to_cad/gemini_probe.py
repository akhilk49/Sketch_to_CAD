"""Explicit single sample-image inference diagnostic; never runs on import."""
import argparse
from .gemini_provider import GeminiProvider, ROOT
from .interpretation import read_drawing


def main() -> int:
    parser = argparse.ArgumentParser(description="One potentially billable sample-image diagnostic request.")
    parser.add_argument("--sample-request", action="store_true", required=True,
                        help="Explicitly authorize one inference request for the supplied sample drawing.")
    parser.parse_args()
    try:
        result = GeminiProvider(allow_api=True).interpret(read_drawing(ROOT / "examples/drawings/mock_enclosure.png"))
    except ValueError as error:
        print(str(error))
        return 1
    print("Structured Gemini interpretation received. No CAD or approval was generated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
