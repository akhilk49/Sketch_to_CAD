"""Bounded, explicit cross-section loft input; no inferred organic surfaces."""
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LoftSection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    section_id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    y_mm: float = Field(ge=-500, le=500, allow_inf_nan=False)
    width_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


class LoftedBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    schema_version: Literal["3"]
    operation: Literal["lofted_body"]
    units: Literal["mm"]
    coordinate_system: Literal["xy_centered_z_positive"]
    profile: Literal["half_ellipse_flat_base"]
    interpolation: Literal["smooth", "ruled"]
    width_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    sections: tuple[LoftSection, ...] = Field(min_length=2, max_length=16)

    @field_validator("sections", mode="before")
    @classmethod
    def freeze_sections(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def check_sections(self):
        if len({s.section_id for s in self.sections}) != len(self.sections):
            raise ValueError("Section IDs must be unique.")
        if any(b.y_mm-a.y_mm < 1 for a, b in zip(self.sections, self.sections[1:])):
            raise ValueError("Sections must be ordered along Y, at least 1 mm apart.")
        values = ((self.sections[0].y_mm, -self.height_mm/2),
                  (self.sections[-1].y_mm, self.height_mm/2),
                  (max(s.width_mm for s in self.sections), self.width_mm),
                  (max(s.height_mm for s in self.sections), self.depth_mm))
        if any(not math.isclose(a, b, rel_tol=0, abs_tol=1e-8) for a, b in values):
            raise ValueError("End stations must span centered Y length; maximum section width/height must match overall X/Z dimensions.")
        return self

    @property
    def expected_volume_mm3(self) -> float | None:
        if self.interpolation == "smooth":
            return None  # Smooth B-spline interpolation has no simple analytic volume.
        return math.pi/4 * sum(
            (b.y_mm-a.y_mm) * (a.width_mm*a.height_mm
                + (a.width_mm*(b.height_mm-a.height_mm)
                   + a.height_mm*(b.width_mm-a.width_mm))/2
                + (b.width_mm-a.width_mm)*(b.height_mm-a.height_mm)/3)
            for a, b in zip(self.sections, self.sections[1:]))
