"""Reviewed contract for experimental interpreted CAD scripts."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .script_language import validate_script


class ScriptSectionCheck(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    y_mm: float = Field(ge=-500, le=500, allow_inf_nan=False)
    width_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=.1, le=1000, allow_inf_nan=False)


class ScriptShapeChecks(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    symmetry_x: bool = False
    sections: tuple[ScriptSectionCheck, ...] = Field(default=(), max_length=16)

    @field_validator("sections", mode="before")
    @classmethod
    def freeze_sections(cls, value):
        return tuple(value) if isinstance(value, list) else value


class ScriptModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    schema_version: Literal["4"]
    operation: Literal["cad_script"]
    units: Literal["mm"]
    coordinate_system: Literal["xy_centered_z_positive"]
    width_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    # Centre of the overall X/Y bounding box in the drawing's own datum. 0/0 = centred
    # (the original convention); a drawing datum elsewhere is kept, e.g. X -72..62 -> -5.
    center_x_mm: float = Field(default=0.0, ge=-500, le=500, allow_inf_nan=False)
    center_y_mm: float = Field(default=0.0, ge=-500, le=500, allow_inf_nan=False)
    plan: str = Field(min_length=1, max_length=6000)
    code: str = Field(min_length=1, max_length=32000)
    shape_checks: ScriptShapeChecks | None = None

    @field_validator("code")
    @classmethod
    def check_code(cls, value):
        validate_script(value)
        return value

    @property
    def expected_volume_mm3(self):
        return None
