from pathlib import Path
import sys

import anyio
import pytest

from sketch_to_cad.reference_library import USE, entries, envelope, lookup
from sketch_to_cad.script_language import validate_script

ROOT = Path(__file__).resolve().parents[1]


def test_library_entries_are_well_formed_and_names_are_never_paths():
    found = entries()
    assert "plate_with_counterbores" in found
    listing = lookup()
    for name, path in found.items():
        text = path.read_text(encoding="utf-8")
        assert text.startswith("# ") and f"- {name} (" in listing and lookup(name).startswith(USE)
        if path.suffix == ".md":
            assert "\n## Sources\n" in text and "\n## Questions to ask\n" in lookup(name) and "http" not in lookup(name)
        if path.suffix == ".cadscript":  # scripts/check_reference_library.py builds them all in the worker
            validate_script(text)
            assert {"width_x_mm", "length_y_mm", "height_z_mm"} <= set(envelope(path))
    for bad in ("../../AGENTS", "cards/earbud", str(ROOT / ".env"), ""):
        with pytest.raises(ValueError, match="No library entry"):
            lookup(bad)


@pytest.mark.parametrize("flags", [[], ["--library"]])
def test_library_tool_exists_only_when_the_server_is_started_with_it(flags):
    from mcp import StdioServerParameters
    from mcp.client import Client
    from mcp.client.stdio import stdio_client
    server = StdioServerParameters(command=sys.executable, args=[str(ROOT / "scripts/run_mcp_server.py"), *flags])

    async def run():
        async with Client(stdio_client(server)) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            rules = (await client.call_tool("language_reference", {})).content[0].text
            assert ("reference_library" in names) == ("REFERENCE LIBRARY" in rules) == bool(flags)
            if flags:
                assert "typical values" in (await client.call_tool("reference_library", {})).content[0].text.lower()
    anyio.run(run)
