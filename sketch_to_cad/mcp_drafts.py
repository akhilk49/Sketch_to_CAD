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
WORKER_QUEUE_SECONDS = 300  # chats queue for the one CAD worker instead of failing a build as "busy"
SKETCH_FOLDERS = ("inbox", "examples/drawings", "outputs/opensketch/data")
SUFFIXES = {".png", ".jpg", ".jpeg"}
MAX_SKETCH_BYTES = 10 * 1024 * 1024
MAX_SKETCH_PX = 25_000_000
CHAT_IMAGE_PX = 800   # long edge of images returned to the chat (tokens = ceil(w/28) * ceil(h/28): 800x800 about 841)
VIEWS_CHAT_PX = 700   # the four-view sheet: 700x513 about 475 tokens (full 1500x1100 was about 2,160)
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


CHAT_ENVELOPE = {"width_mm": "width_x_mm", "height_mm": "length_y_mm", "depth_mm": "height_z_mm"}
PARAMETER_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
RESERVED_NAMES = {"cq", "math", "range", "abs", "min", "max", "result"}


def parameter_line(parameters: dict) -> str:
    """'a = 1.0; b = 2.0' plus a newline: one line, so the code's own line numbers shift by exactly one."""
    if len(parameters) > 40:
        raise ValueError("At most 40 parameters.")
    for name, value in parameters.items():
        if not PARAMETER_NAME.fullmatch(name) or name in RESERVED_NAMES:
            raise ValueError(f"Parameter name {name!r} must be lower_case letters/digits/_ and not a reserved name.")
        if type(value) not in {int, float} or not -10000 <= value <= 10000:
            raise ValueError(f"Parameter {name} must be a number within ±10000.")
    return "; ".join(f"{k} = {float(v)!r}" for k, v in parameters.items()) + "\n" if parameters else ""


def _first_error(error: ValidationError, what: str) -> str:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or what
    return f"{what} ({where}): {first['msg'].removeprefix('Value error, ')}"[:1500]


class DraftStore:
    def __init__(self, root: Path | None = None, project: Path | None = None):
        self.project = (project or ROOT).resolve()
        self.root = (root or self.project / "outputs/mcp").resolve()
        self.library = False  # the server's --library experiment; recorded per sketch for a fair comparison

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
                "sha256": _sha(content), "width_px": size[0], "height_px": size[1], "loaded_at": _now(),
                "reference_library": self.library}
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
        except ValidationError as error:  # every problem at once, so one fix round is enough
            problems = [f"{'.'.join(str(x) for x in item['loc']) or 'description'}: "
                        f"{item['msg'].removeprefix('Value error, ')}" for item in error.errors()[:12]]
            raise ValueError(f"Description not saved, {error.error_count()} problem(s): " + " | ".join(problems)) from None
        folder = self.sketch_folder(sketch_id) / "description"
        saved = self.measurement(sketch_id)
        measurement = {"request": saved["request"], "result": saved["result"]} if saved else None
        if (folder / "description.json").is_file():
            record = parts.read_record(folder)
            parts._append(record, checked, "chat")
            record["measurement"] = measurement  # the sketch's current scale and view boxes
            (folder / "description.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        else:
            folder.mkdir()
            info = self.sketch_info(sketch_id)
            record = parts.create_record(folder, info["drawing"], info["sha256"], checked, "chat", None, measurement)
        shown = parts.public(record)
        # Descriptions have their own numbering, separate from draft revisions.
        return {"description_revision": shown.pop("revision"), "description_revisions": shown.pop("revisions"), **shown}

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
                    row["perspective_edge_f1"] = fit.get("edge_f1")
                    row["perspective_camera_from_revision"] = (fit.get("camera") or {}).get("fitted_on_revision")
                rows.append(row)
        return rows

    def build(self, sketch_id: str, envelope: dict, plan: str, code: str, shape_checks: dict | None,
              parameters: dict | None = None) -> dict:
        """parameters: named main sizes. They are written as the script's first line, so a size change
        reruns the same code with new values (change_parameters) instead of a rewrite."""
        from .script_ir import ScriptModel
        from .script_runner import export_script_bundle
        header = parameter_line(parameters or {})
        self.sketch_folder(sketch_id)
        drafts = self._drafts(sketch_id)
        drafts.mkdir(exist_ok=True)
        revision = len(list(drafts.glob("rev-*"))) + 1
        if revision > MAX_BUILDS_PER_SKETCH:
            raise ValueError(f"This sketch reached the limit of {MAX_BUILDS_PER_SKETCH} draft builds. "
                             "Load the sketch again to start a new series, or ask the user.")
        folder = drafts / f"rev-{revision:03d}"
        folder.mkdir()  # fails if another build took this number: never overwrite a draft
        full = header + code
        (folder / "model.cadscript").write_text(full, encoding="utf-8")
        record = {"revision": revision, "created_at": _now(), "note": DRAFT_NOTE,
                  "script_sha256": _sha(full.encode()), "envelope": envelope, "plan": plan,
                  "parameters": parameters or {}, "body_code": code,
                  "shape_checks": shape_checks, "status": "failed", "stage": "static", "error": None}
        try:
            spec = ScriptModel.model_validate({"schema_version": "4", "operation": "cad_script", "units": "mm",
                                               "coordinate_system": "xy_centered_z_positive", **envelope,
                                               "plan": plan, "code": full, "shape_checks": shape_checks})
            record["stage"] = "cad"
            report = export_script_bundle(spec, folder / "export", wait_seconds=WORKER_QUEUE_SECONDS)
        except ValidationError as error:
            record["error"] = _first_error(error, "Script or envelope rejected before running")
        except (ValueError, OSError, RuntimeError) as error:
            record["error"] = str(error)[:3000]
        else:
            record.update(status="passed", stage="exported", dimensions_mm=report["step_round_trip"]["dimensions_mm"],
                          bounds_mm=report["step_round_trip"]["bounds_mm"],
                          volume_mm3=report["step_round_trip"]["volume_mm3"])
            record["fidelity"] = self._score(sketch_id, folder)
            cad = report["step_round_trip"]
            passed = (["X symmetry"] if "symmetry_x" in cad else []) + \
                [f"section at Y={r['y_mm']:g}" for r in cad.get("reviewed_sections", [])]
            record["shape_checks_passed"] = ("passed: " + ", ".join(passed)) if passed else "none given"
        if header and record["error"]:  # line numbers of the code Claude wrote, not of the added parameter line
            record["error"] = re.sub(r"Line (\d+):", lambda m: "Parameter line:" if m.group(1) == "1"
                                     else f"Line {int(m.group(1)) - 1}:", record["error"])
        (folder / "draft.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        return record

    def change_parameters(self, sketch_id: str, revision: int, changes: dict, envelope: dict | None,
                          plan: str | None = None, shape_checks: dict | None = None) -> dict:
        """Rebuild an earlier revision's exact code with some parameter values changed (new revision)."""
        old = self.draft(sketch_id, revision)
        if not old.get("parameters"):
            raise ValueError(f"Revision {revision} has no named parameters; use build_draft.")
        unknown = sorted(set(changes) - set(old["parameters"]))
        if unknown or not changes:
            raise ValueError("Unknown parameter(s): " + ", ".join(unknown) + ". Known: " + ", ".join(old["parameters"])
                             if unknown else "No parameter changes given.")
        values = {**old["parameters"], **changes}
        moved = "; ".join(f"{k} {old['parameters'][k]:g} -> {v:g}" for k, v in changes.items())
        plan = (f"Revision {revision} with parameters changed: {moved}.\n" + (plan or (
            f"Plan below is revision {revision}'s; sizes it states may be outdated by this change.\n{old['plan']}")))[:6000]
        record = self.build(sketch_id, {**old["envelope"], **(envelope or {})}, plan, old["body_code"],
                            old["shape_checks"] if shape_checks is None else shape_checks, values)
        # Provenance for the chat: the script body is copied unchanged, only the parameter line differs.
        record["changed_from"] = {"revision": int(revision), "parameters": changes,
                                  "script_body": f"identical to revision {int(revision)}"}
        (self.draft_folder(sketch_id, record["revision"]) / "draft.json").write_text(json.dumps(record, indent=1),
                                                                                     encoding="utf-8")
        return record

    def revision_source(self, sketch_id: str, revision: int) -> dict:
        """What ran for a revision: the parameter line, the code Claude wrote, envelope, plan, result."""
        record = self.draft(sketch_id, revision)
        full = (self.draft_folder(sketch_id, revision) / "model.cadscript").read_text(encoding="utf-8")
        keep = ("revision", "status", "stage", "error", "parameters", "envelope", "shape_checks", "plan",
                "changed_from", "dimensions_mm", "volume_mm3", "script_sha256")
        source = {k: record.get(k) for k in keep if record.get(k) is not None}
        source["envelope"] = {CHAT_ENVELOPE.get(k, k): v for k, v in record["envelope"].items()}
        return source | {
            "parameter_line": full.splitlines()[0] if record.get("parameters") else None,
            "code": record.get("body_code", full)}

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

    def image(self, sketch_id: str, revision: int, name: str, max_px: int | None = None) -> bytes | None:
        """A draft's picture; max_px shrinks it for the chat (each image costs plan usage), full size for the web app."""
        if name not in {"model_views.png", "drawing_fidelity.png"}:
            raise ValueError("Unknown image.")
        folder = self.draft_folder(sketch_id, revision)
        path = folder / ("export/" + name if name == "model_views.png" else name)
        if not path.is_file():
            return None
        if max_px is None:
            return path.read_bytes()
        with Image.open(path) as image:
            return png(image, max_px)

    def stl(self, sketch_id: str, revision: int) -> Path:
        path = self.draft_folder(sketch_id, revision) / "export/blank.stl"
        if not path.is_file():
            raise ValueError(f"Draft revision {revision} did not build, so there is no model to show.")
        return path

    def render(self, sketch_id: str, revision: int, azimuth: float, elevation: float) -> bytes:
        from .model_views import render_view
        if not (-360 <= azimuth <= 360 and -90 <= elevation <= 90):
            raise ValueError("Azimuth must be -360..360 and elevation -90..90 degrees.")
        return png(render_view(self.stl(sketch_id, revision), azimuth, elevation))

    def section(self, sketch_id: str, revision: int, axis: str, offset_mm: float) -> tuple[bytes, dict | None]:
        from .model_views import section_view
        if axis not in {"x", "y", "z"} or not -10000 <= offset_mm <= 10000:
            raise ValueError("axis must be x, y or z and offset_mm a position in mm.")
        image, extents = section_view(self.stl(sketch_id, revision), axis, offset_mm)
        return png(image), extents

    def compare(self, sketch_id: str, revision: int, azimuth: float, elevation: float,
                object_box: list[float] | None = None, refit_camera: bool = False) -> tuple[bytes, dict | None, bytes | None]:
        """Without a box: sketch and model side by side at the given angle (visual only). With an object box
        (given now, or remembered from an earlier call for this sketch): the model at the sketch's LOCKED camera
        and an outline overlay. The camera is fitted to the strokes once per sketch, again only for a new box or
        refit_camera, so every revision is scored at the same angle and stroke distances compare."""
        from .mesh import read_triangles
        from .model_views import render_view
        from .perspective_fit import NOTE, edge_match, fit_view
        if not (-360 <= azimuth <= 360 and -90 <= elevation <= 90):
            raise ValueError("Azimuth must be -360..360 and elevation -90..90 degrees.")
        stl = self.stl(sketch_id, revision)
        with Image.open(self.drawing_path(sketch_id)) as image:
            sketch = image.convert("RGB")
        camera_path = self.sketch_folder(sketch_id) / "camera.json"
        camera = json.loads(camera_path.read_text(encoding="utf-8")) if camera_path.is_file() else None
        if object_box is None and camera:
            object_box = camera["object_box"]
        if object_box is None:
            model = render_view(stl, azimuth, elevation, size=900)
            sketch.thumbnail((900, 900))
            sheet = Image.new("RGB", (1820, 960), "white")
            sheet.paste(sketch, (10 + (900 - sketch.width) // 2, 50 + (900 - sketch.height) // 2))
            sheet.paste(model, (910, 50))
            draw = ImageDraw.Draw(sheet)
            draw.text((10, 15), "SKETCH (source)", fill="#202735")
            draw.text((910, 15), f"DRAFT revision {revision} - visual comparison only, not a score", fill="#202735")
            return png(sheet, 1100), None, None
        triangles = read_triangles(stl)
        if camera is None or refit_camera or [float(v) for v in object_box] != camera["object_box"]:
            free, _ = fit_view(sketch, object_box, triangles)
            camera = {"object_box": free["object_box"], "azimuth_deg": free["azimuth_deg"],
                      "elevation_deg": free["elevation_deg"], "fitted_on_revision": int(revision), "saved_at": _now()}
            camera_path.write_text(json.dumps(camera, indent=1), encoding="utf-8")
        scored, _ = fit_view(sketch, camera["object_box"], triangles,
                                   angle=(camera["azimuth_deg"], camera["elevation_deg"]))
        edges, overlay = edge_match(sketch, camera["object_box"], triangles, camera["azimuth_deg"], camera["elevation_deg"])
        fit = {"revision": int(revision), "stroke_distance_pct": scored["stroke_distance_pct"],
               **{k: v for k, v in edges.items() if k != "note"}, "camera": camera, "note": NOTE, "edge_note": edges["note"]}
        folder = self.draft_folder(sketch_id, revision)
        (folder / "perspective_fit.json").write_text(json.dumps(fit, indent=1), encoding="utf-8")
        (folder / "perspective_fit.png").write_bytes(overlay)
        model = render_view(stl, camera["azimuth_deg"], camera["elevation_deg"], size=800)
        return png(model), fit, png(Image.open(io.BytesIO(overlay)))

    # ---- web app listing --------------------------------------------------------------------------
    ACCEPTED_FILES = ("blank.step", "blank.stl", "acceptance_receipt.json", "validation.json", "model.cadscript",
                      "model_views.png", "drawing_fidelity.png", "drawing_fidelity.json")

    def results(self) -> list[dict]:
        """Every chat sketch with its draft revisions, newest sketch first (for the web app's Chat results page)."""
        folder = self.root / "sketches"
        if not folder.is_dir():
            return []
        rows = []
        for path in folder.iterdir():
            if ID.fullmatch(path.name) and (path / "sketch.json").is_file():
                info = self.sketch_info(path.name)
                rows.append({"sketch_id": path.name, "source": info["source"], "loaded_at": info["loaded_at"],
                             "reference_library": info.get("reference_library", False),
                             "revisions": self.revisions(path.name)})
        return sorted(rows, key=lambda row: row["loaded_at"], reverse=True)

    def accepted_file(self, sketch_id: str, revision: int, name: str) -> Path:
        """A file of an ACCEPTED result only (drafts are never offered as downloads)."""
        self.sketch_folder(sketch_id)
        path = self.root / "accepted" / f"{sketch_id}-rev-{int(revision):03d}" / name
        if name not in self.ACCEPTED_FILES or not path.is_file():
            raise ValueError("No such file in an accepted result.")
        return path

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
