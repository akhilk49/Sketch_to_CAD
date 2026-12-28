"""Start the Sketch-to-CAD MCP server from any working folder (Claude Desktop has no cwd setting).
Claude Desktop / Claude Code run this; see MCP_SERVER.md. Prints nothing to stdout itself."""
from pathlib import Path
import sys

sys.path[0] = str(Path(__file__).resolve().parents[1])  # project root instead of scripts/ (no name clashes)
from sketch_to_cad.mcp_server import main  # noqa: E402

main(library="--library" in sys.argv[1:])
