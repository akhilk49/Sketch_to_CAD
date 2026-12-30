"""Provider-independent drawing interpretation contracts and a deterministic mock."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ir import parse_spec


class ReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    item_id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
    text: str = Field(min_length=1, max_length=2000)
    field_pointer: str = Field(min_length=1, max_length=200)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    field_pointer: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    source: Literal["mock_fixture", "user_correction", "gemini_vision", "claude_vision", "design_proposal", "cad_validation", "sketch_measurement", "part_description"]


class Interpretation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=2000)
    geometry_ir: dict[str, Any]
    evidence: list[Evidence] = Field(max_length=100)
    assumptions: list[ReviewItem] = Field(max_length=40)  # Claude's own, plus the notes the app adds
    questions: list[ReviewItem] = Field(max_length=32)

    @model_validator(mode="after")
    def unique_review_ids(self):
        ids = [item.item_id for item in self.assumptions + self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("Review item IDs must be unique.")
        return self


@dataclass(frozen=True)
class DrawingSource:
    path: Path
    sha256: str


def read_drawing(path: Path) -> DrawingSource:
    path = path.resolve()
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValueError("Drawing workflow accepts local PNG/JPG drawings only.")
    if not 0 < path.stat().st_size <= 10*1024*1024:
        raise ValueError("Drawing must be nonempty and at most 10 MiB.")
    content = path.read_bytes()
    if not (content.startswith(b"\x89PNG\r\n\x1a\n") or content.startswith(b"\xff\xd8\xff")):
        raise ValueError("Drawing bytes do not have a PNG/JPEG signature.")
    # This stage checks type signature/size and identity, not full image decoding.
    return DrawingSource(path, hashlib.sha256(content).hexdigest())


class InterpretationProvider(Protocol):
    def interpret(self, drawing: DrawingSource) -> Interpretation: ...


class MockProvider:
    """Returns a selected preset, independent of pixels. No network or AI calls."""

    def __init__(self, preset: Literal["enclosure", "missing_depth"] = "enclosure"):
        if preset not in {"enclosure", "missing_depth"}:
            raise ValueError("Unknown mock preset.")
        self.preset = preset

    def interpret(self, drawing: DrawingSource) -> Interpretation:
        fixture = Path(__file__).resolve().parents[1] / "examples/current_model_v2.json"
        geometry = parse_spec(fixture.read_text(encoding="utf-8")).model_dump(mode="json")
        questions = []
        if self.preset == "missing_depth":
            geometry["depth_mm"] = None
            questions.append(ReviewItem(item_id="base_depth", text="What is the overall extrusion depth in mm?",
                                        field_pointer="/depth_mm"))
        return Interpretation(
            provider=f"mock:{self.preset}",
            summary="MOCK PRESET: rounded 100 x 60 mm blank, R5 profile, centered display recess and four mounting holes. No pixels were interpreted.",
            geometry_ir=geometry,
            evidence=[Evidence(field_pointer="/", source="mock_fixture",
                               description="Predetermined example dimensions from current_model_v2.json; not detected or measured from the supplied drawing.")],
            assumptions=[ReviewItem(item_id="axes", text="Use mm; X=width, Y=height, Z=depth; profile centered on XY origin.", field_pointer="/coordinate_system"),
                         ReviewItem(item_id="recess_corners", text="Display recess has square corners and starts on the original top Z face.", field_pointer="/features/1")],
            questions=questions,
        )
