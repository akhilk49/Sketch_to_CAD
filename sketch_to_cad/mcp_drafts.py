"""Draft store for the MCP chat tools (see MCP_SERVER.md).

Claude builds DRAFTS in the same restricted interpreter and resource-limited worker as the app
(export_script_bundle; never exec/eval). Drafts are not results: only a revision the user accepts in
the local web app (accept()) is copied to outputs/mcp/accepted/ with a receipt. Nothing here makes an
AI request. Sketches are untrusted input, read only from the allowed folders.
"""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import uuid

from PIL import Image, ImageDraw
from pydantic import ValidationError

from .ai_common import ROOT
from . import part_description as parts
from .sketch_measure import MeasureRequest, measure_drawing

# Decision 3 (founder, 11 Dec 2026 "build v1" on the proposed design): a cap so a runaway chat loop
# stops; failed builds count too. Change here if the founder sets another number.
MAX_BUILDS_PER_SKETCH = 40
SKETCH_FOLDERS = ("inbox", "examples/drawings", "outputs/opensketch/data")
SUFFIXES = {".png", ".jpg", ".jpeg"}
MAX_SKETCH_BYTES = 10 * 1024 * 1024
MAX_SKETCH_PX = 25_000_000
CHAT_IMAGE_PX = 1000  # long edge of images returned to the chat (cost: about 1,300 tokens at 1000x1000)
ID = re.compile(r"[a-f0-9]{32}")
WEB_APP = "http://127.0.0.1:8765"
DRAFT_NOTE = ("DRAFT: built by Claude in the restricted worker without per-revision human review. "
              "Not a result until the user accepts it in the local web app.")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def png(image: Image.Image, max_px: int = CHAT_IMAGE_PX) -> bytes:
    image = image.convert("RGB")
    image.thumbnail((max_px, max_px))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _first_error(error: ValidationError, what: str) -> str:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or what
    return f"{what} ({where}): {first['msg'].removeprefix('Value error, ')}"[:1500]


class DraftStore:
    def __init__(self, root: Path | None = None, project: Path | None = None):
        self.project = (project or ROOT).resolve()
        self.root = (root or self.project / "outputs/mcp").resolve()

    # ---- sketches -------------------------------------------------------------------------------
    def _allowed(self):
        return [(self.project / folder).resolve() for folder in SKETCH_FOLDERS]

    def list_inbox(self) -> list[str]:
        inbox = self.project / "inbox"
        if not inbox.is_dir():
            return []
        return sorted(p.relative_to(self.project).as_posix() for p in inbox.rglob("*")
                      if p.is_file() and p.suffix.lower() in SUFFIXES)[:200]

    def _source(self, name: str) -> Path:
        if not name or len(name) > 400 or "\x00" in name or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Give the sketch as a path relative to the project folder, e.g. inbox/mouse.png.")
        candidate = self.project / name
        if not candidate.exists() and (self.project / "inbox" / name).exists():
            candidate = self.project / "inbox" / name
        path = candidate.resolve()
        # resolve() differing from the plain path means a link/junction: refuse, it could point anywhere.
        if path != candidate.absolute() or not any(path.is_relative_to(folder) for folder in self._allowed()):
            raise ValueError("Sketches can only be read from: " + ", ".join(SKETCH_FOLDERS) + ".")
        if path.suffix.lower() not in SUFFIXES or not path.is_file():
            raise ValueError("No PNG/JPG sketch with that name. Put it in the inbox folder first.")
        return path

    def sketch_folder(self, sketch_id: str) -> Path:
        folder = self.root / "sketches" / sketch_id
        if not ID.fullmatch(sketch_id or "") or not (folder / "sketch.json").is_file():
            raise ValueError("Unknown sketch_id. Load the sketch first with load_sketch.")
        return folder

    def sketch_info(self, sketch_id: str) -> dict:
        return json.loads((self.sketch_folder(sketch_id) / "sketch.json").read_text(encoding="utf-8"))

    def drawing_path(self, sketch_id: str) -> Path:
        folder = self.sketch_folder(sketch_id)
        info = self.sketch_info(sketch_id)
        path = folder / info["drawing"]
        if _sha(path.read_bytes()) != info["sha256"]:
            raise ValueError("The stored sketch changed on disk. Load it again.")
        return path

    def load_sketch(self, name: str) -> tuple[dict, bytes]:
        source = self._source(name)
        content = source.read_bytes()
        if not content or len(content) > MAX_SKETCH_BYTES:
            raise ValueError("The sketch must be nonempty and at most 10 MiB.")
        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format not in {"PNG", "JPEG"} or image.width * image.height > MAX_SKETCH_PX:
                    raise ValueError("Use a PNG/JPG of at most 25 million pixels.")
                image.load()
                size = image.size
                preview = png(image)
        except (OSError, Image.DecompressionBombError):
            raise ValueError("Not a readable PNG/JPG image.") from None
        sketch_id = uuid.uuid4().hex
        folder = self.root / "sketches" / sketch_id
        folder.mkdir(parents=True)
        drawing = "drawing" + source.suffix.lower()
        (folder / drawing).write_bytes(content)
        info = {"sketch_id": sketch_id, "source": source.relative_to(self.project).as_posix(), "drawing": drawing,
                "sha256": _sha(content), "width_px": size[0], "height_px": size[1], "loaded_at": _now()}
        (folder / "sketch.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
        return info, preview

    # ---- scale, views, description --------------------------------------------------------------
    def set_scale_and_views(self, sketch_id: str, request: dict) -> tuple[dict, bytes]:
        try:
            measure = MeasureRequest.model_validate_json(json.dumps(request))
        except ValidationError as error:
            raise ValueError(_first_error(error, "Scale/view input invalid")) from None
        path = self.drawing_path(sketch_id)
        with Image.open(path) as image:
            image.load()
            result = measure_drawing(image, measure)
            marked = image.convert("RGB")
        draw = ImageDraw.Draw(marked)
        width = max(2, marked.width // 400)
        draw.line([tuple(measure.known_p1), tuple(measure.known_p2)], fill="#d0302f", width=width * 2)
        for item in measure.views:
            draw.rectangle(item.box, outline="#2f6fd0", width=width)
            draw.text((item.box[0] + 4, item.box[1] + 4), item.view, fill="#2f6fd0")
        (self.sketch_folder(sketch_id) / "measurement.json").write_text(json.dumps(
            {"request": measure.model_dump(mode="json"), "result": result, "saved_at": _now()}, indent=1), encoding="utf-8")
        return result, png(marked)

    def measurement(self, sketch_id: str) -> dict | None:
        path = self.sketch_folder(sketch_id) / "measurement.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def save_description(self, sketch_id: str, description: dict) -> dict:
        try:
            checked = parts.PartDescription.model_validate(description)
        except ValidationError as error:
            raise ValueError(_first_error(error, "Description not saved")) from None
        folder = self.sketch_folder(sketch_id) / "description"
        if (folder / "description.json").is_file():
            record = parts.read_record(folder)
            parts._append(record, checked, "chat")
            (folder / "description.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        else:
            folder.mkdir()
            info = self.sketch_info(sketch_id)
            record = parts.create_record(folder, info["drawing"], info["sha256"], checked, "chat", None, None)
        return parts.public(record)

    # ---- drafts ---------------------------------------------------------------------------------
    def _drafts(self, sketch_id: str) -> Path:
        return self.sketch_folder(sketch_id) / "drafts"

    def draft_folder(self, sketch_id: str, revision: int) -> Path:
        folder = self._drafts(sketch_id) / f"rev-{int(revision):03d}"
        if not (folder / "draft.json").is_file():
            raise ValueError(f"No draft revision {revision} for this sketch.")
        return folder

    def draft(self, sketch_id: str, revision: int) -> dict:
        return json.loads((self.draft_folder(sketch_id, revision) / "draft.json").read_text(encoding="utf-8"))

    def revisions(self, sketch_id: str) -> list[dict]:
        drafts = self._drafts(sketch_id)
        if not drafts.is_dir():
            return []
        keep = ("revision", "status", "stage", "error", "dimensions_mm", "volume_mm3", "fidelity", "script_sha256", "created_at")
        rows = []
        for folder in sorted(drafts.glob("rev-*")):
            if (folder / "draft.json").is_file():
                data = json.loads((folder / "draft.json").read_text(encoding="utf-8"))
                row = {k: data.get(k) for k in keep} | {"accepted": (folder / "accepted.json").is_file()}
                if (folder / "perspective_fit.json").is_file():
                    fit = json.loads((folder / "perspective_fit.json").read_text(encoding="utf-8"))
                    row["perspective_stroke_distance_pct"] = fit["stroke_distance_pct"]
                rows.append(row)
        return rows

    def build(self, sketch_id: str, envelope: dict, plan: str, code: str, shape_checks: dict | None) -> dict:
        from .script_ir import ScriptModel
        from .script_runner import export_script_bundle
        self.sketch_folder(sketch_id)
        drafts = self._drafts(sketch_id)
        drafts.mkdir(exist_ok=True)
        revision = len(list(drafts.glob("rev-*"))) + 1
        if revision > MAX_BUILDS_PER_SKETCH:
            raise ValueError(f"This sketch reached the limit of {MAX_BUILDS_PER_SKETCH} draft builds. "
                             "Load the sketch again to start a new series, or ask the user.")
        folder = drafts / f"rev-{revision:03d}"
        folder.mkdir()  # fails if another build took this number: never overwrite a draft
        (folder / "model.cadscript").write_text(code, encoding="utf-8")
        record = {"revision": revision, "created_at": _now(), "note": DRAFT_NOTE,
                  "script_sha256": _sha(code.encode()), "envelope": envelope, "plan": plan,
                  "shape_checks": shape_checks, "status": "failed", "stage": "static", "error": None}
        try:
            spec = ScriptModel.model_validate({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                               "coordinate_system": "xy_centered_z_positive", **envelope,
                                               "plan": plan, "code": code, "shape_checks": shape_checks})
            record["stage"] = "cad"
            report = export_script_bundle(spec, folder / "export")
        except ValidationError as error:
            record["error"] = _first_error(error, "Script or envelope rejected before running")
        except (ValueError, OSError, RuntimeError) as error:
            record["error"] = str(error)[:3000]
        else:
            record.update(status="passed", stage="exported", dimensions_mm=report["step_round_trip"]["dimensions_mm"],
                          bounds_mm=report["step_round_trip"]["bounds_mm"],
                          volume_mm3=report["step_round_trip"]["volume_mm3"])
            record["fidelity"] = self._score(sketch_id, folder)
        (folder / "draft.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        return record

    def _score(self, sketch_id: str, folder: Path) -> dict | None:
        """Outline score against the boxed views, when the user/Claude set them. Never blocks a build."""
        saved = self.measurement(sketch_id)
        if not saved:
            return None
        from .fidelity import score_views
        try:
            with Image.open(self.drawing_path(sketch_id)) as image:
                scores, overlay = score_views(image.convert("L"), MeasureRequest.model_validate_json(
                    json.dumps(saved["request"])), folder / "export/blank.stl")
        except (ValueError, KeyError, OSError) as error:
            return {"error": str(error)[:300]}
        (folder / "drawing_fidelity.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
        if overlay:
            (folder / "drawing_fidelity.png").write_bytes(overlay)
        return {name: ({"iou": v.get("iou"), "p95_dev_mm": v.get("p95_dev_mm"), "drawn_size_mm": v.get("drawn_size_mm"),
                        "model_size_mm": v.get("model_size_mm")} if "error" not in v else v)
                for name, v in scores["views"].items()}

    def image(self, sketch_id: str, revision: int, name: str) -> bytes | None:
        if name not in {"model_views.png", "drawing_fidelity.png"}:
            raise ValueError("Unknown image.")
        folder = self.draft_folder(sketch_id, revision)
        path = folder / ("export/" + name if name == "model_views.png" else name)
        return path.read_bytes() if path.is_file() else None

    def _stl(self, sketch_id: str, revision: int) -> Path:
        path = self.draft_folder(sketch_id, revision) / "export/blank.stl"
        if not path.is_file():
            raise ValueError(f"Draft revision {revision} did not build, so there is no model to show.")
        return path

    def render(self, sketch_id: str, revision: int, azimuth: float, elevation: float) -> bytes:
        from .model_views import render_view
        if not (-360 <= azimuth <= 360 and -90 <= elevation <= 90):
            raise ValueError("Azimuth must be -360..360 and elevation -90..90 degrees.")
        return png(render_view(self._stl(sketch_id, revision), azimuth, elevation))

    def section(self, sketch_id: str, revision: int, axis: str, offset_mm: float) -> tuple[bytes, dict | None]:
        from .model_views import section_view
        if axis not in {"x", "y", "z"} or not -10000 <= offset_mm <= 10000:
            raise ValueError("axis must be x, y or z and offset_mm a position in mm.")
        image, extents = section_view(self._stl(sketch_id, revision), axis, offset_mm)
        return png(image), extents

    def compare(self, sketch_id: str, revision: int, azimuth: float, elevation: float,
                object_box: list[float] | None = None) -> tuple[bytes, dict | None, bytes | None]:
        """Sketch and model side by side. With object_box (a box around the drawn object, original px),
        first fit the viewing angle to the sketch's strokes (perspective_fit) and show the model there."""
        from .model_views import render_view
        if not (-360 <= azimuth <= 360 and -90 <= elevation <= 90):
            raise ValueError("Azimuth must be -360..360 and elevation -90..90 degrees.")
        stl = self._stl(sketch_id, revision)
        with Image.open(self.drawing_path(sketch_id)) as image:
            sketch = image.convert("RGB")
        fit = overlay = None
        if object_box is not None:
            from .mesh import read_triangles
            from .perspective_fit import fit_view
            fit, overlay = fit_view(sketch, object_box, read_triangles(stl))
            folder = self.draft_folder(sketch_id, revision)
            (folder / "perspective_fit.json").write_text(json.dumps(fit, indent=1), encoding="utf-8")
            (folder / "perspective_fit.png").write_bytes(overlay)
            azimuth, elevation = fit["azimuth_deg"], fit["elevation_deg"]
        model = render_view(stl, azimuth, elevation, size=900)
        sketch.thumbnail((900, 900))
        sheet = Image.new("RGB", (1820, 960), "white")
        sheet.paste(sketch, (10 + (900 - sketch.width) // 2, 50 + (900 - sketch.height) // 2))
        sheet.paste(model, (910, 50))
        draw = ImageDraw.Draw(sheet)
        draw.text((10, 15), "SKETCH (source)", fill="#202735")
        draw.text((910, 15), f"DRAFT revision {revision} - visual comparison only, not a score", fill="#202735")
        return png(sheet, 1400), fit, (png(Image.open(io.BytesIO(overlay))) if overlay else None)

    # ---- acceptance (web app only) -------------------------------------------------------------
    def acceptance_link(self, sketch_id: str, revision: int) -> str:
        if self.draft(sketch_id, revision)["status"] != "passed":
            raise ValueError("Only a draft that built and passed every export check can be accepted.")
        return f"{WEB_APP}/mcp-accept?sketch={sketch_id}&revision={int(revision)}"

    def accept(self, sketch_id: str, revision: int, script_sha256: str) -> dict:
        """Called only by the local web app after the user clicks Accept. Copies the exact export."""
        folder = self.draft_folder(sketch_id, revision)
        record = self.draft(sketch_id, revision)
        code = (folder / "model.cadscript").read_bytes()
        if record["status"] != "passed":
            raise ValueError("This draft did not pass its checks and cannot be accepted.")
        if not (script_sha256 == record["script_sha256"] == _sha(code)
                == _sha((folder / "export/model.cadscript").read_bytes())):
            raise ValueError("The draft changed since this page was opened. Reload and review again.")
        target = self.root / "accepted" / f"{sketch_id}-rev-{int(revision):03d}"
        if target.exists() or (folder / "accepted.json").exists():
            raise ValueError("This draft revision was already accepted.")
        shutil.copytree(folder / "export", target)
        files = {p.name: _sha(p.read_bytes()) for p in sorted(target.iterdir()) if p.is_file()}
        for extra in ("drawing_fidelity.json", "drawing_fidelity.png"):
            if (folder / extra).is_file():
                shutil.copy2(folder / extra, target / extra)
        info = self.sketch_info(sketch_id)
        receipt = {"accepted_at": _now(), "accepted_by": "user, in the local web app", "sketch_id": sketch_id,
                   "sketch_source": info["source"], "sketch_sha256": info["sha256"], "revision": int(revision),
                   "script_sha256": record["script_sha256"], "export_files_sha256": files,
                   "note": "Accepting records the user's choice. It does not prove drawing fidelity or manufacturing readiness."}
        (target / "acceptance_receipt.json").write_text(json.dumps(receipt, indent=1), encoding="utf-8")
        (folder / "accepted.json").write_text(json.dumps(receipt, indent=1), encoding="utf-8")
        return receipt
