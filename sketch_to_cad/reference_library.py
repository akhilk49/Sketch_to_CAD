"""Small self-written reference library for the chat tools (experiment; off unless the server is started
with --library). references/cards/<name>.md: typical size ranges with citations and questions to ask the
user about a kind of part. references/techniques/<name>.cadscript: a tested script on a GENERIC shape, whose
first line is "# <summary>" and second line "# envelope: {json}" with build_draft's envelope arguments.
Read-only; names are looked up in the folder listing, never used as paths."""
import json
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "references"
USE = ("Typical values, not this part: the sketch and the user's answers always win. Use a range only for a size the "
       "sketch does not settle, and call it an estimate. Turn 'usually inside' notes into questions to the user, "
       "never into silent choices.")


def entries(folder: Path = FOLDER) -> dict[str, Path]:
    files = [*sorted(folder.glob("cards/*.md")), *sorted(folder.glob("techniques/*.cadscript"))]
    return {path.stem: path for path in files}


def envelope(path: Path) -> dict:
    line = path.read_text(encoding="utf-8").splitlines()[1]
    return json.loads(line.removeprefix("# envelope:"))


def lookup(name: str | None = None, folder: Path = FOLDER) -> str:
    found = entries(folder)
    if name is None:
        rows = [f"- {key} ({path.parent.name}): {path.read_text(encoding='utf-8').splitlines()[0].lstrip('# ')}"
                for key, path in found.items()]
        return USE + "\n" + "\n".join(rows)
    if name not in found:
        raise ValueError(f"No library entry {name!r}. Entries: {', '.join(found)}.")
    # Source links stay in the file for people to check; a chat needs neither the tokens nor outside links.
    return USE + "\n\n" + found[name].read_text(encoding="utf-8").split("\n## Sources")[0]
