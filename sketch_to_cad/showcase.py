"""Loopback-only showcase UI, Claude CAD scripting and guarded local CAD exports."""
import io
import json
from pathlib import Path
import re
import secrets
from typing import Literal
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .ai_common import ROOT, settings
from .interpretation import MockProvider
from .loft_proposal import MouseLoftProposal
from .claude_provider import DEFAULT_CLAUDE_MODEL, ClaudeDescribeProvider, ClaudeScriptProvider
from . import part_description as parts
from .sketch_measure import MeasureRequest, measure_drawing
from .review_workflow import confirm_session, connect, create_session, generate_session, review_session, revise_session


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    geometry_ir: dict
    answers: dict[str, str] = {}


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int
    digest: str
    accepted_assumptions: list[str]
    confirmed: Literal[True]


class DescriptionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    description: dict


class DraftAcceptance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    script_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    accepted: Literal[True]


class RepairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    revision: int
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    feedback: str = Field(min_length=1,max_length=2000)
    allow_api: Literal[True]


def read_upload(file, use_sample):
    """Uploaded or sample drawing bytes and suffix, size/type checked (pixels are checked when decoded)."""
    if file is not None:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg"}:
            raise ValueError("Upload a PNG/JPG drawing.")
        content = file.file.read(10*1024*1024 + 1)
    elif use_sample:
        suffix = ".png"
        content = (ROOT / "examples/drawings/mock_enclosure.png").read_bytes()
    else:
        raise ValueError("Select a drawing or use the sample drawing first.")
    if not content or len(content) > 10*1024*1024:
        raise ValueError("Drawing must be nonempty and at most 10 MiB.")
    return content, suffix


def run_measurement(content: bytes, request_json: str):
    """Validate the user's clicks and measure the drawing locally (no AI, deterministic)."""
    from PIL import Image
    if len(request_json) > 20_000:
        raise ValueError("Measuring request too large.")
    try:
        request = MeasureRequest.model_validate_json(request_json)
    except ValidationError as error:  # field names and limits only, never drawing content
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "request"
        message = first["msg"].removeprefix("Value error, ")
        raise ValueError(f"Measuring input is incomplete or invalid ({where}): {message}"[:300]) from None
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG"} or image.width * image.height > 25_000_000:
                raise ValueError("Use a PNG/JPG image of at most 25 million pixels.")
            image.load()
            return request, measure_drawing(image, request)
    except (OSError, Image.DecompressionBombError):
        raise ValueError("Use a valid PNG/JPG image of at most 25 million pixels.") from None


def create_app(storage: Path | None = None, mcp_storage: Path | None = None) -> FastAPI:
    from .mcp_drafts import DraftStore
    app = FastAPI(title="Sketch-to-CAD showcase", docs_url=None, redoc_url=None)
    storage = (storage or ROOT / "outputs/showcase").resolve()
    drafts = DraftStore(mcp_storage)
    app.state.csrf = secrets.token_urlsafe(32)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_request_guard(request: Request, call_next):
        if request.method == "POST":
            if request.headers.get("x-showcase-token") != app.state.csrf:
                return JSONResponse({"detail": "Refresh the local showcase before making changes."}, status_code=403)
            try:
                size = int(request.headers.get("content-length", "0"))
            except ValueError:
                size = 12_000_001
            if size > 12_000_000 or size < 0:
                return JSONResponse({"detail": "Request too large."}, status_code=413)
        result = await call_next(request)
        result.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path in {"/", "/mcp-accept", "/mcp-results"} or request.url.path.startswith("/assets/"):
            # Revalidate the UI on every load so an updated app.js is never mixed with a newer page.
            result.headers["Cache-Control"] = "no-cache"
        result.headers["Referrer-Policy"] = "no-referrer"
        return result

    @app.exception_handler(ValueError)
    async def value_error(request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    def session_path(session_id: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}", session_id):
            raise HTTPException(404, "Session not found.")
        path = storage / session_id / "review.sqlite"
        if not path.is_file():
            raise HTTPException(404, "Session not found.")
        return path

    def export_path(session_id: str, run: str) -> Path:
        parent = session_path(session_id).parent
        if not re.fullmatch(r"[a-f0-9]{32}", run) or not (parent / run).is_dir():
            raise HTTPException(404, "Export not found.")
        return parent / run

    def description_folder(description_id: str) -> Path:
        folder = storage / "descriptions" / description_id
        if not re.fullmatch(r"[a-f0-9]{32}", description_id) or not (folder / "description.json").is_file():
            raise HTTPException(404, "Part description not found.")
        return folder

    def description_drawing(folder: Path) -> Path:
        record = parts.read_record(folder)
        if record["drawing"] not in {"drawing.png", "drawing.jpg", "drawing.jpeg"}:
            raise HTTPException(404, "Description drawing not found.")
        return folder / record["drawing"]

    @app.get("/")
    def index():
        return FileResponse(ROOT / "showcase-ui/index.html")

    @app.get("/api/config")
    def config():
        current = settings()
        return {"claude_configured": bool(current.get("ANTHROPIC_API_KEY")),
                "claude_model": current.get("CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL), "token": app.state.csrf}

    @app.get("/api/sample")
    def sample():
        return FileResponse(ROOT / "examples/drawings/mock_enclosure.png")

    @app.post("/api/measure")
    def measure(file: UploadFile | None = File(default=None), use_sample: bool = Form(False),
                request: str = Form(...)):
        """Local, free: scale from one known dimension and measure the boxed views. No AI request."""
        content, _ = read_upload(file, use_sample)
        return run_measurement(content, request)[1]

    @app.post("/api/describe")
    def describe(file: UploadFile | None = File(default=None), use_sample: bool = Form(False),
                 allow_api: bool = Form(False), measurements: str = Form("")):
        """Describe-first step: one Claude request that says what the part is, without CAD code."""
        import hashlib
        from .interpretation import read_drawing
        content, suffix = read_upload(file, use_sample)
        measure_request, measured = run_measurement(content, measurements) if measurements else (None, None)
        provider = ClaudeDescribeProvider(allow_api=allow_api, measurements=measured)
        description_id = uuid.uuid4().hex
        folder = storage / "descriptions" / description_id
        folder.mkdir(parents=True)
        drawing = folder / ("drawing" + suffix)
        drawing.write_bytes(content)
        try:
            description = provider.interpret(read_drawing(drawing))
        finally:  # keep the request record (tokens, status) even when the reply is refused
            (folder / "request_metrics.json").write_text(json.dumps(provider.last_request_metrics, indent=1), encoding="utf-8")
        measurement = ({"request": measure_request.model_dump(mode="json"), "result": measured} if measured else None)
        record = parts.create_record(folder, drawing.name, hashlib.sha256(content).hexdigest(), description,
                                     f"claude:{provider.model}", provider.last_request_metrics, measurement)
        return {"description_id": description_id, **parts.public(record)}

    @app.get("/api/describe/{description_id}")
    def description(description_id: str):
        return parts.public(parts.read_record(description_folder(description_id)))

    @app.get("/api/describe/{description_id}/drawing")
    def description_image(description_id: str):
        return FileResponse(description_drawing(description_folder(description_id)))

    @app.post("/api/describe/{description_id}/revise")
    def revise_description(description_id: str, body: DescriptionEdit):
        try:
            record = parts.revise_record(description_folder(description_id), body.revision, body.digest, body.description)
        except ValidationError as error:
            first = error.errors()[0]
            where = ".".join(str(part) for part in first["loc"]) or "description"
            raise ValueError(f"Description not saved ({where}): {first['msg'].removeprefix('Value error, ')}"[:300]) from None
        return parts.public(record)

    @app.post("/api/interpret")
    def interpret(file: UploadFile | None = File(default=None), mode: str = Form("claude_script"),
                  use_sample: bool = Form(False), allow_api: bool = Form(False), measurements: str = Form(""),
                  description_id: str = Form(""), description_revision: int = Form(0),
                  description_digest: str = Form("")):
        if mode not in {"claude_script", "mock", "missing_depth"}:
            raise ValueError("Choose Claude or an explicitly labeled mock mode.")
        described = None
        if description_id:
            # Second request of the describe-first flow: the stored drawing, its measurements and the
            # exact description revision the user reviewed; nothing re-sent by the browser is used.
            if mode != "claude_script" or file is not None or use_sample or measurements:
                raise ValueError("A part description is used only with Claude scripting and its own saved drawing.")
            folder = description_folder(description_id)
            record = parts.read_record(folder)
            path = description_drawing(folder)
            content, suffix = path.read_bytes(), path.suffix
            import hashlib
            if hashlib.sha256(content).hexdigest() != record["drawing_sha256"]:
                raise ValueError("The described drawing changed on disk. Describe it again.")
            described = (parts.ready_for_cad(parts.latest(record, description_revision, description_digest)), description_revision,
                         record["revisions"][-1]["author"])
            if record.get("measurement"):
                measurements = json.dumps(record["measurement"]["request"])
        else:
            content, suffix = read_upload(file, use_sample)
        measured = None
        if measurements:
            if mode != "claude_script":
                raise ValueError("Sketch measurements are used only by Claude CAD scripting.")
            # Recomputed here from the exact uploaded bytes; numbers sent by the browser are never trusted.
            measure_request, measured = run_measurement(content, measurements)
        provider = (ClaudeScriptProvider(allow_api=allow_api, measurements=measured, description=described) if mode == "claude_script" else
                    MockProvider("missing_depth" if mode == "missing_depth" else "enclosure"))
        session_id = uuid.uuid4().hex
        folder = storage / session_id
        folder.mkdir(parents=True)
        drawing = folder / ("drawing" + suffix)
        drawing.write_bytes(content)
        if measured:
            (folder / "sketch_measurement.json").write_text(json.dumps(
                {"request": measure_request.model_dump(mode="json"), "result": measured}, indent=2), encoding="utf-8")
        if described:
            (folder / "part_description.json").write_text(json.dumps(
                {"description_id": description_id, "revision": described[1], "author": described[2],
                 "description": described[0].model_dump(mode="json")}, indent=2), encoding="utf-8")
        review = create_session(folder / "review.sqlite", drawing, provider)
        return {"session_id": session_id, "review": review}

    @app.get("/api/mouse-concept")
    def mouse_concept():
        return FileResponse(ROOT / "examples/drawings/computer_mouse_concept.png")

    @app.post("/api/mouse-loft-proposal")
    def mouse_loft_proposal():
        session_id = uuid.uuid4().hex
        folder = storage / session_id
        folder.mkdir(parents=True)
        drawing = folder / "drawing.png"
        drawing.write_bytes((ROOT / "examples/drawings/computer_mouse_concept.png").read_bytes())
        review = create_session(folder / "review.sqlite", drawing, MouseLoftProposal())
        return {"session_id": session_id, "review": review}

    @app.get("/api/sessions/{session_id}")
    def review(session_id: str):
        return review_session(session_path(session_id))

    @app.get("/api/sessions/{session_id}/drawing")
    def session_drawing(session_id: str):
        session = session_path(session_id)
        source = Path(review_session(session)["source_drawing"]["path"]).resolve()
        if source.parent != session.parent or source.name not in {"drawing.png", "drawing.jpg", "drawing.jpeg"} or not source.is_file():
            raise HTTPException(404, "Session drawing not found.")
        return FileResponse(source)

    @app.post("/api/sessions/{session_id}/revise")
    def revise(session_id: str, body: Correction):
        return revise_session(session_path(session_id), body.geometry_ir, body.answers)

    @app.post("/api/sessions/{session_id}/confirm")
    def confirm(session_id: str, body: Confirmation):
        return confirm_session(session_path(session_id), body.revision, body.digest, body.accepted_assumptions)

    @app.post("/api/sessions/{session_id}/generate")
    def generate(session_id: str):
        path = session_path(session_id)
        run = uuid.uuid4().hex
        report = generate_session(path, path.parent / run)
        # Free local check against the views the user boxed when measuring; None when they did not.
        from .fidelity import write_session_score
        fidelity = write_session_score(path.parent, review_session(path)["source_drawing"]["path"], path.parent / run)
        return {"run": run, "report": report, "drawing_fidelity": fidelity}

    @app.get("/api/sessions/{session_id}/latest-model")
    def latest_model(session_id: str):
        """The newest saved model of this session (nothing is built), so that a reopened review shows it."""
        path = session_path(session_id)
        with connect(path) as connection:
            rows = connection.execute("SELECT revision, output FROM generations ORDER BY rowid DESC").fetchall()
        for revision, output in rows:
            folder = path.parent / Path(output).name
            if (folder / "blank.stl").is_file() and (folder / "validation.json").is_file():
                score = folder / "drawing_fidelity.json"
                return {"run": folder.name, "revision": revision,
                        "report": json.loads((folder / "validation.json").read_text(encoding="utf-8")),
                        "drawing_fidelity": json.loads(score.read_text(encoding="utf-8")) if score.is_file() else None}
        return {"run": None}

    @app.get("/api/sessions/{session_id}/repair-status")
    def repair_info(session_id: str):
        from .ai_repair import repair_status
        return repair_status(session_path(session_id))

    @app.post("/api/sessions/{session_id}/repair")
    def repair(session_id: str, body: RepairRequest):
        from .ai_repair import repair_session
        return repair_session(session_path(session_id),body.revision,body.digest,body.feedback,allow_api=body.allow_api)

    @app.get("/api/sessions/{session_id}/exports/{run}/mesh")
    def mesh(session_id: str, run: str):
        from .mesh import read_triangles
        triangles = read_triangles(export_path(session_id, run) / "blank.stl")
        return {"positions": [value for triangle in triangles for point in triangle for value in point]}

    @app.get("/api/sessions/{session_id}/exports/{run}/{name}")
    def download(session_id: str, run: str, name: str):
        if name not in {"blank.step", "blank.stl", "validation.json", "input.json", "review_receipt.json", "model.cadscript", "model_views.png",
                        "drawing_fidelity.json", "drawing_fidelity.png"}:
            raise HTTPException(404, "File not found.")
        path=export_path(session_id, run) / name
        if not path.is_file():raise HTTPException(404,"Export file not found.")
        if name.endswith('.png'):return FileResponse(path,media_type='image/png')
        return FileResponse(path, filename=name)

    # Chat drafts (MCP_SERVER.md): the user's acceptance happens here, never through an MCP tool.
    @app.get("/mcp-accept")
    def mcp_accept_page():
        return FileResponse(ROOT / "showcase-ui/mcp_accept.html")

    @app.get("/mcp-results")
    def mcp_results_page():
        return FileResponse(ROOT / "showcase-ui/mcp_results.html")

    @app.get("/api/mcp/results")
    def mcp_results():
        return drafts.results()

    @app.get("/api/mcp/accepted/{sketch_id}/{revision}/{name}")
    def mcp_accepted_file(sketch_id: str, revision: int, name: str):
        path = drafts.accepted_file(sketch_id, revision, name)
        if name.endswith(".png"):
            return FileResponse(path, media_type="image/png")
        return FileResponse(path, filename=f"chat-{sketch_id[:8]}-rev{revision}-{name}")

    @app.get("/api/mcp/{sketch_id}/drawing")
    def mcp_drawing(sketch_id: str):
        return FileResponse(drafts.drawing_path(sketch_id))

    @app.get("/api/mcp/{sketch_id}/{revision}")
    def mcp_draft(sketch_id: str, revision: int):
        record = drafts.draft(sketch_id, revision)
        folder = drafts.draft_folder(sketch_id, revision)
        description = drafts.sketch_folder(sketch_id) / "description/description.json"
        return {**record, "code": (folder / "model.cadscript").read_text(encoding="utf-8"),
                "sketch": drafts.sketch_info(sketch_id)["source"],
                "accepted": (folder / "accepted.json").is_file(),
                "has_overlay": (folder / "drawing_fidelity.png").is_file(),
                "description": parts.public(parts.read_record(description.parent)) if description.is_file() else None}

    @app.get("/api/mcp/{sketch_id}/{revision}/mesh")
    def mcp_mesh(sketch_id: str, revision: int):
        from .mesh import read_triangles
        triangles = read_triangles(drafts.stl(sketch_id, revision))
        return {"positions": [value for triangle in triangles for point in triangle for value in point]}

    @app.get("/api/mcp/{sketch_id}/{revision}/{name}")
    def mcp_image(sketch_id: str, revision: int, name: str):
        data = drafts.image(sketch_id, revision, name)
        if data is None:
            raise HTTPException(404, "Image not found.")
        return Response(data, media_type="image/png")

    @app.post("/api/mcp/{sketch_id}/{revision}/accept")
    def mcp_accept(sketch_id: str, revision: int, body: DraftAcceptance):
        return drafts.accept(sketch_id, revision, body.script_sha256)

    app.mount("/assets", StaticFiles(directory=ROOT / "showcase-ui"), name="assets")
    vendor = ROOT / "showcase-ui/node_modules/three"
    if vendor.is_dir():
        app.mount("/vendor", StaticFiles(directory=vendor), name="three")
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
