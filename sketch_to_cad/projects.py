"""Projects shown in the web app: a name and an archive flag for each saved review or part description.

A project is a saved review session, or a part description that no session was built from yet.
Nothing is deleted here: archiving only hides a project from the list.
"""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

INFO = "project.json"
OWN_PROVIDERS = ("claude-script:", "claude-script-repair:")  # removed providers and old demos stay on disk, unlisted


def read_info(folder: Path) -> dict:
    try:
        return json.loads((folder / INFO).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def write_info(folder: Path, **changes) -> dict:
    info = {**read_info(folder), **{key: value for key, value in changes.items() if value is not None}}
    temporary = folder / (INFO + ".tmp")
    temporary.write_text(json.dumps(info), encoding="utf-8")
    temporary.replace(folder / INFO)
    return info


def clean_name(name: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]|\s+", " ", name).strip()[:80]


def fallback_name(summary: str) -> str:
    """A readable name for projects saved before they had one, taken from Claude's summary."""
    text = re.sub(r"^(AI REPAIR PROPOSAL|CORRECTED PROPOSAL): *", "", summary).strip()
    text = re.sub(r"^[^.:]{0,60}?\b(?:model|concept|part) (?:of|for) (?:an?|the) ", "", text)
    text = re.sub(r"^(?:(?:proposed|experimental|single|single-solid|solid) )+", "", text, flags=re.I)
    text = re.split(r"[:.;,(]| (?:with|from|that|which|measuring) ", text, maxsplit=1)[0].strip()
    return (text[:1].upper() + text[1:])[:80] or "Untitled project"


def session_project(folder: Path) -> dict:
    with closing(sqlite3.connect(f"{(folder / 'review.sqlite').resolve().as_uri()}?mode=ro", uri=True)) as db:
        first = json.loads(db.execute("SELECT payload FROM revisions ORDER BY revision LIMIT 1").fetchone()[0])["interpretation"]
        revision, digest, payload = db.execute("SELECT revision, digest, payload FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        built = [row[0] for row in db.execute("SELECT revision FROM generations")]
        confirmed = db.execute("SELECT 1 FROM decisions WHERE revision=? AND digest=? AND status='confirmed'", (revision, digest)).fetchone()
        failure = None
        if revision not in built and db.execute("SELECT 1 FROM sqlite_master WHERE name='cad_failures'").fetchone():
            failure = db.execute("SELECT error FROM cad_failures WHERE revision=? AND digest=? ORDER BY rowid DESC LIMIT 1", (revision, digest)).fetchone()
    info = read_info(folder)
    try:
        description_id = json.loads((folder / "part_description.json").read_text(encoding="utf-8"))["description_id"]
    except FileNotFoundError:
        description_id = None
    stage = ("model" if revision in built else "failed" if failure else "confirmed" if confirmed else "review")
    return {"kind": "session", "id": folder.name, "name": info.get("name") or fallback_name(first["summary"]),
            "archived": bool(info.get("archived")), "stage": stage, "revision": revision, "description_id": description_id,
            "build_error": failure[0] if failure else None, "updated": (folder / "review.sqlite").stat().st_mtime,
            "listed": json.loads(payload)["interpretation"]["provider"].startswith(OWN_PROVIDERS)}


def description_project(folder: Path) -> dict:
    file, info = folder / "description.json", read_info(folder)
    latest = json.loads(file.read_text(encoding="utf-8"))["revisions"][-1]
    return {"kind": "description", "id": folder.name, "name": info.get("name") or fallback_name(latest["description"]["summary"]),
            "archived": bool(info.get("archived")), "stage": "part", "revision": latest["revision"], "description_id": folder.name,
            "build_error": None, "updated": file.stat().st_mtime, "listed": True}


def list_projects(storage: Path) -> list[dict]:
    """Newest first. A damaged project is reported by its folder instead of breaking the whole list."""
    found, used = [], set()
    for pattern, read in (("*/review.sqlite", session_project), ("descriptions/*/description.json", description_project)):
        for file in storage.glob(pattern):
            if file.parent.name in used:
                continue
            try:
                project = read(file.parent)
            except (OSError, ValueError, KeyError, IndexError, TypeError, sqlite3.Error):
                project = {"kind": "damaged", "id": file.parent.name, "name": f"Unreadable project {file.parent.name[:8]}", "archived": False,
                           "stage": "damaged", "updated": 0, "listed": True}
            if project["kind"] == "session" and project["description_id"]:
                used.add(project["description_id"])
            found.append(project)
    return sorted((p for p in found if p["listed"]), key=lambda p: p["updated"], reverse=True)
