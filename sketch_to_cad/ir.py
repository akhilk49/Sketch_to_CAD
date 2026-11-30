"""Versioned Geometry IR with strict legacy inputs and ordered positioned features."""

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator


class DisplayRecess(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    feature_id: Literal["display_recess"]
    operation: Literal["rectangular_recess"]
    placement: Literal["centered_top_z"]
    width_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


class CornerHoles(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    feature_id: Literal["mounting_holes"]
    operation: Literal["four_corner_through_holes"]
    placement: Literal["top_z_edge_offset_to_centers"]
    diameter_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    edge_offset_mm: float = Field(ge=0.1, le=500, allow_inf_nan=False)


class BlankDimensions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    operation: Literal["rounded_rectangle_extrusion"]
    units: Literal["mm"]
    # XY is centered on the origin; extrusion runs from Z=0 to Z=depth_mm.
    coordinate_system: Literal["xy_centered_z_positive"]
    width_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    corner_radius_mm: float = Field(ge=0.1, le=499, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_base(self):
        if 2 * self.corner_radius_mm >= min(self.width_mm, self.height_mm):
            raise ValueError("Corner radius must be less than half the smaller profile dimension.")
        return self

    @property
    def blank_volume_mm3(self) -> float:
        return (self.width_mm*self.height_mm - (4-math.pi)*self.corner_radius_mm**2)*self.depth_mm


class RoundedBlank(BlankDimensions):
    """Legacy version 1 input, retained for existing project files."""

    schema_version: Literal["1"]
    display_recess: DisplayRecess | None = None
    corner_holes: CornerHoles | None = None

    @model_validator(mode="after")
    def validate_profile(self):
        if 2 * self.corner_radius_mm >= min(self.width_mm, self.height_mm):
            raise ValueError("Corner radius must be less than half the smaller profile dimension.")
        if recess := self.display_recess:
            if recess.depth_mm > self.depth_mm - 0.1:
                raise ValueError("Recess must leave at least 0.1 mm of material below its floor.")
            # All four rectangular corners must stay inside the rounded profile,
            # with at least 0.1 mm clearance, including near the curved walls.
            x, y, r = recess.width_mm / 2, recess.height_mm / 2, self.corner_radius_mm
            dx = max(x - (self.width_mm / 2 - r), 0)
            dy = max(y - (self.height_mm / 2 - r), 0)
            if (x > self.width_mm / 2 - 0.1 or y > self.height_mm / 2 - 0.1
                    or math.hypot(dx, dy) > r - 0.1):
                raise ValueError("Recess must fit within the rounded profile with at least 0.1 mm wall clearance.")
        if holes := self.corner_holes:
            x = self.width_mm / 2 - holes.edge_offset_mm
            y = self.height_mm / 2 - holes.edge_offset_mm
            hole_radius = holes.diameter_mm / 2
            if min(2*x, 2*y) < holes.diameter_mm + 0.1:
                raise ValueError("Four distinct holes must leave at least 0.1 mm clearance between bores.")
            # Exact signed distance from a hole center to the rounded profile.
            qx = x - (self.width_mm / 2 - self.corner_radius_mm)
            qy = y - (self.height_mm / 2 - self.corner_radius_mm)
            distance = (math.hypot(max(qx, 0), max(qy, 0))
                        + min(max(qx, qy), 0) - self.corner_radius_mm)
            if distance + hole_radius > -0.1:
                raise ValueError("Holes must leave at least 0.1 mm clearance from the rounded outer wall.")
            if recess := self.display_recess:
                separation = math.hypot(max(x - recess.width_mm/2, 0), max(y - recess.height_mm/2, 0))
                if separation < hole_radius + 0.1:
                    raise ValueError("Holes must leave at least 0.1 mm clearance from the display recess.")
        return self

    @property
    def hole_centers_mm(self) -> list[tuple[float, float]]:
        if self.corner_holes is None:
            return []
        x = self.width_mm / 2 - self.corner_holes.edge_offset_mm
        y = self.height_mm / 2 - self.corner_holes.edge_offset_mm
        return [(-x, -y), (x, -y), (-x, y), (x, y)]

    @property
    def expected_volume_mm3(self) -> float:
        blank_volume = (
            self.width_mm * self.height_mm
            - (4 - math.pi) * self.corner_radius_mm**2
        ) * self.depth_mm
        recess = self.display_recess
        recess_volume = recess.width_mm * recess.height_mm * recess.depth_mm if recess else 0
        holes = self.corner_holes
        hole_volume = 4 * math.pi * (holes.diameter_mm / 2)**2 * self.depth_mm if holes else 0
        return blank_volume - recess_volume - hole_volume


class PositionedFeature(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    feature_id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
    face: Literal["top_z"]
    x_mm: float = Field(ge=-500, le=500, allow_inf_nan=False)
    y_mm: float = Field(ge=-500, le=500, allow_inf_nan=False)


class ThroughHole(PositionedFeature):
    operation: Literal["through_hole"]
    diameter_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


class BlindHole(PositionedFeature):
    operation: Literal["blind_hole"]
    diameter_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


class RectangularRecess(PositionedFeature):
    operation: Literal["rectangular_recess"]
    width_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


Feature = Annotated[ThroughHole | BlindHole | RectangularRecess, Field(discriminator="operation")]


def removed_volume(feature: Feature, depth_mm: float) -> float:
    if isinstance(feature, ThroughHole):
        return math.pi*(feature.diameter_mm/2)**2*depth_mm
    if isinstance(feature, BlindHole):
        return math.pi*(feature.diameter_mm/2)**2*feature.depth_mm
    return feature.width_mm*feature.height_mm*feature.depth_mm


def profile_distance(spec: BlankDimensions, x: float, y: float) -> float:
    """Signed distance to the rounded XY profile; negative is inside."""
    qx = abs(x) - (spec.width_mm/2 - spec.corner_radius_mm)
    qy = abs(y) - (spec.height_mm/2 - spec.corner_radius_mm)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - spec.corner_radius_mm


def feature_gap(a: Feature, b: Feature) -> float:
    """XY footprint separation; negative/zero means overlap/touching."""
    dx, dy = abs(a.x_mm-b.x_mm), abs(a.y_mm-b.y_mm)
    if isinstance(a, (ThroughHole, BlindHole)) and isinstance(b, (ThroughHole, BlindHole)):
        return math.hypot(dx, dy) - (a.diameter_mm+b.diameter_mm)/2
    if isinstance(a, RectangularRecess) and isinstance(b, RectangularRecess):
        return math.hypot(max(dx-(a.width_mm+b.width_mm)/2, 0),
                          max(dy-(a.height_mm+b.height_mm)/2, 0))
    hole, recess = (a, b) if isinstance(a, (ThroughHole, BlindHole)) else (b, a)
    return math.hypot(max(dx-recess.width_mm/2, 0), max(dy-recess.height_mm/2, 0)) - hole.diameter_mm/2


class FeatureModel(BlankDimensions):
    """Version 2: immutable ordered features in absolute base coordinates."""

    schema_version: Literal["2"]
    features: tuple[Feature, ...] = Field(max_length=32)

    @field_validator("features", mode="before")
    @classmethod
    def freeze_feature_sequence(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def validate_features(self):
        seen = set()
        for index, feature in enumerate(self.features):
            label = f"Feature {index+1} ({feature.feature_id})"
            if feature.feature_id in seen:
                raise ValueError(f"{label}: feature IDs must be unique.")
            seen.add(feature.feature_id)
            if isinstance(feature, (BlindHole, RectangularRecess)) and feature.depth_mm > self.depth_mm-0.1:
                raise ValueError(f"{label}: blind cut must leave at least 0.1 mm below its floor.")
            if isinstance(feature, (ThroughHole, BlindHole)):
                clearance = -profile_distance(self, feature.x_mm, feature.y_mm) - feature.diameter_mm/2
            else:
                clearance = min(-profile_distance(self, feature.x_mm+sx*feature.width_mm/2,
                                                   feature.y_mm+sy*feature.height_mm/2)
                                for sx in (-1, 1) for sy in (-1, 1))
            if clearance < 0.1 - 1e-9:
                raise ValueError(f"{label}: must leave at least 0.1 mm clearance from the rounded outer wall.")
            for prior in self.features[:index]:
                if feature_gap(feature, prior) < 0.1 - 1e-9:
                    raise ValueError(f"{label}: overlaps/touches or is too close to feature {prior.feature_id}; require 0.1 mm clearance.")
        return self

    @property
    def expected_volume_mm3(self) -> float:
        return self.blank_volume_mm3 - sum(removed_volume(f, self.depth_mm) for f in self.features)


from .loft_ir import LoftedBody
from .script_ir import ScriptModel
from .profile_ir import ProfileModel

ModelSpec = RoundedBlank | FeatureModel | LoftedBody | ScriptModel | ProfileModel
SPEC_ADAPTER = TypeAdapter(Annotated[ModelSpec, Field(discriminator="schema_version")])


def parse_spec(data: str) -> ModelSpec:
    return SPEC_ADAPTER.validate_json(data)


def ordered_features(spec: ModelSpec) -> tuple[Feature, ...]:
    """Normalize old inputs to the same ordered operations as version 2."""
    if isinstance(spec, (LoftedBody, ScriptModel)):
        return ()
    if isinstance(spec, (FeatureModel, ProfileModel)):
        return spec.features
    features = []
    if recess := spec.display_recess:
        features.append(RectangularRecess(feature_id=recess.feature_id, operation="rectangular_recess",
                                         face="top_z", x_mm=0, y_mm=0, width_mm=recess.width_mm,
                                         height_mm=recess.height_mm, depth_mm=recess.depth_mm))
    if holes := spec.corner_holes:
        for index, (x, y) in enumerate(spec.hole_centers_mm, 1):
            features.append(ThroughHole(feature_id=f"mounting_hole_{index}", operation="through_hole",
                                        face="top_z", x_mm=x, y_mm=y, diameter_mm=holes.diameter_mm))
    return tuple(features)
