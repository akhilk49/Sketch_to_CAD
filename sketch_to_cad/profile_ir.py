"""Geometry IR version 5: a sketched 2D profile, extruded or revolved.

The profile is a closed outer loop (plus optional inner cut-out loops for
extrusions) made of straight lines and circular arcs. Extruded bodies may then
receive the existing ordered top-face cuts (through/blind holes, rectangular
recesses). Everything is explicit data; nothing is inferred or executed.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from . import profile_geometry as pg
from .ir import BlindHole, Feature, RectangularRecess, ThroughHole, feature_gap, removed_volume


def _tuple(value):
    return tuple(value) if isinstance(value, list) else value


Coord = Annotated[float, Field(ge=-500, le=500, allow_inf_nan=False)]
Point = Annotated[tuple[Coord, Coord], BeforeValidator(_tuple)]
_STRICT = ConfigDict(extra="forbid", strict=True, frozen=True)


class LineSegment(BaseModel):
    model_config = _STRICT
    type: Literal["line"]
    to: Point


class ArcSegment(BaseModel):
    """Circular arc from the current point to `to` (SVG-style; centre is derived)."""
    model_config = _STRICT
    type: Literal["arc"]
    to: Point
    radius_mm: float = Field(ge=0.05, le=5000, allow_inf_nan=False)
    direction: Literal["ccw", "cw"]
    large_arc: bool


Segment = Annotated[LineSegment | ArcSegment, Field(discriminator="type")]


class PathLoop(BaseModel):
    model_config = _STRICT
    kind: Literal["path"]
    start: Point
    segments: Annotated[tuple[Segment, ...], BeforeValidator(_tuple), Field(min_length=2, max_length=256)]


class CircleLoop(BaseModel):
    model_config = _STRICT
    kind: Literal["circle"]
    center: Point
    diameter_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)


class RectangleLoop(BaseModel):
    model_config = _STRICT
    kind: Literal["rectangle"]
    center: Point
    width_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    height_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    corner_radius_mm: float = Field(ge=0, le=500, allow_inf_nan=False)


Loop = Annotated[PathLoop | CircleLoop | RectangleLoop, Field(discriminator="kind")]


class Profile(BaseModel):
    model_config = _STRICT
    outer: Loop
    inner: Annotated[tuple[Loop, ...], BeforeValidator(_tuple), Field(max_length=64)]


class ExtrudeBody(BaseModel):
    """Profile drawn in the XY plane at Z=0 and extruded straight up to Z=depth_mm."""
    model_config = _STRICT
    operation: Literal["extrude"]
    plane: Literal["XY"]
    depth_mm: float = Field(ge=0.1, le=1000, allow_inf_nan=False)
    profile: Profile


class RevolveBody(BaseModel):
    """Profile points are (radius X >= 0, Z), revolved a full turn about the Z axis."""
    model_config = _STRICT
    operation: Literal["revolve"]
    axis: Literal["Z"]
    angle_deg: Literal[360]
    profile: Profile


Body = Annotated[ExtrudeBody | RevolveBody, Field(discriminator="operation")]


@dataclass(frozen=True)
class ResolvedLoop:
    label: str
    segments: tuple
    signed_area: float


@dataclass(frozen=True)
class ResolvedProfile:
    outer: ResolvedLoop
    inner: tuple[ResolvedLoop, ...]
    area: float          # net area, outer minus inner loops
    moment_x: float      # integral of x dA over the net region
    bounds: tuple[float, float, float, float]

    @property
    def loops(self):
        return (self.outer, *self.inner)


def _resolve_loop(loop, label) -> ResolvedLoop:
    try:
        if isinstance(loop, CircleLoop):
            segments = pg.circle_arcs(loop.center, loop.diameter_mm / 2)
        elif isinstance(loop, RectangleLoop):
            segments = _rectangle(loop)
        else:
            segments, current = [], loop.start
            for index, s in enumerate(loop.segments, 1):
                try:
                    if s.type == "line":
                        segments.append(pg.Line(current, s.to))
                    else:
                        segments.append(pg.make_arc(current, s.to, s.radius_mm, s.direction == "ccw", s.large_arc))
                except ValueError as error:
                    raise ValueError(f"segment {index}: {error}") from None
                current = s.to
    except ValueError as error:
        raise ValueError(f"{label}: {error}") from None
    area = pg.check_loop(segments, label)
    return ResolvedLoop(label, tuple(segments), area)


def _rectangle(loop: RectangleLoop):
    cx, cy = loop.center
    w, h, r = loop.width_mm / 2, loop.height_mm / 2, loop.corner_radius_mm
    if r > min(w, h) + 1e-12:
        raise ValueError("corner radius must not exceed half the smaller rectangle side")
    if r == 0:
        corners = [(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h)]
        return [pg.Line(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
    if r < 0.05:
        raise ValueError("corner radius must be 0 (sharp) or at least 0.05 mm")
    pts = [((cx - w + r, cy - h), (cx + w - r, cy - h)), ((cx + w, cy - h + r), (cx + w, cy + h - r)),
           ((cx + w - r, cy + h), (cx - w + r, cy + h)), ((cx - w, cy + h - r), (cx - w, cy - h + r))]
    segments = []
    for i, (a, b) in enumerate(pts):
        if math.dist(a, b) > 1e-9:  # stadium/slot shapes have no straight side here
            segments.append(pg.Line(a, b))
        segments.append(pg.make_arc(b, pts[(i + 1) % 4][0], r, True, False))
    return segments


@lru_cache(maxsize=128)
def resolve_profile(body) -> ResolvedProfile:
    profile = body.profile
    outer = _resolve_loop(profile.outer, "Outer profile loop")
    inner = tuple(_resolve_loop(loop, f"Inner loop {i}") for i, loop in enumerate(profile.inner, 1))
    for loop in inner:
        if pg.loops_distance(loop.segments, outer.segments) < pg.MIN_CLEARANCE_MM - 1e-9:
            raise ValueError(f"{loop.label}: must stay at least 0.1 mm inside the outer loop.")
        if not pg.point_in_loop(loop.segments[0].start, outer.segments):
            raise ValueError(f"{loop.label}: lies outside the outer loop.")
    for i, a in enumerate(inner):
        for b in inner[i + 1:]:
            if pg.loops_distance(a.segments, b.segments) < pg.MIN_CLEARANCE_MM - 1e-9:
                raise ValueError(f"{a.label} and {b.label}: cross, touch or are closer than 0.1 mm.")
            if (pg.point_in_loop(a.segments[0].start, b.segments)
                    or pg.point_in_loop(b.segments[0].start, a.segments)):
                raise ValueError(f"{a.label} and {b.label}: nested inner loops are not supported.")
    area = abs(outer.signed_area) - sum(abs(loop.signed_area) for loop in inner)
    moment = 0.0
    for loop, sign in [(outer, 1)] + [(loop, -1) for loop in inner]:
        a, mx, _ = pg.loop_integrals(loop.segments)
        moment += sign * math.copysign(1, a) * mx
    return ResolvedProfile(outer, inner, area, moment, pg.bounds(outer.segments))


def _check_revolve_profile(resolved: ResolvedProfile):
    if resolved.inner:
        raise ValueError("Revolved profiles cannot have inner loops; start the outline at the bore radius instead.")
    xmin = resolved.bounds[0]
    if xmin < -1e-9:
        raise ValueError("Revolved profile must stay on the X >= 0 side of the Z axis (X is the radius).")
    segments = resolved.outer.segments
    on_axis = [s for s in segments if isinstance(s, pg.Line) and abs(s.start[0]) < 1e-9 and abs(s.end[0]) < 1e-9]
    axis_points = [p for s in on_axis for p in (s.start, s.end)]
    for index, s in enumerate(segments, 1):
        if s in on_axis:
            continue
        for p in s.extremes():
            if abs(p[0]) < 1e-7:
                endpoint = math.dist(p, s.start) < 1e-9 or math.dist(p, s.end) < 1e-9
                if not endpoint or not any(math.dist(p, q) < 1e-9 for q in axis_points):
                    raise ValueError(f"Revolved profile segment {index} touches the Z axis at a single point; "
                                     "the profile may meet the axis only along a straight segment at X=0.")


class ProfileModel(BaseModel):
    """Version 5: sketched profile body plus optional ordered top-face cuts."""
    model_config = _STRICT

    schema_version: Literal["5"]
    units: Literal["mm"]
    # Absolute model coordinates: extrusion profiles use X/Y at Z=0; revolve
    # profiles use (X radius, Z) in the XZ half-plane, revolved about Z.
    coordinate_system: Literal["absolute_xyz"]
    body: Body
    features: Annotated[tuple[Feature, ...], BeforeValidator(_tuple), Field(max_length=32)]

    @model_validator(mode="after")
    def validate_model(self):
        resolved = resolve_profile(self.body)
        if self.body.operation == "revolve":
            _check_revolve_profile(resolved)
            if self.features:
                raise ValueError("Top-face cuts are only supported on extruded profiles in version 5.")
        seen = set()
        for index, feature in enumerate(self.features):
            label = f"Feature {index+1} ({feature.feature_id})"
            if feature.feature_id in seen:
                raise ValueError(f"{label}: feature IDs must be unique.")
            seen.add(feature.feature_id)
            if isinstance(feature, (BlindHole, RectangularRecess)) and feature.depth_mm > self.depth_mm - 0.1:
                raise ValueError(f"{label}: blind cut must leave at least 0.1 mm below its floor.")
            _check_feature_clearance(feature, resolved, label)
            for prior in self.features[:index]:
                if feature_gap(feature, prior) < pg.MIN_CLEARANCE_MM - 1e-9:
                    raise ValueError(f"{label}: overlaps/touches or is too close to feature {prior.feature_id}; "
                                     "require 0.1 mm clearance.")
        return self

    @property
    def resolved(self) -> ResolvedProfile:
        return resolve_profile(self.body)

    @property
    def depth_mm(self) -> float:
        """Top-face Z for extrusions (features are cut down from here)."""
        if self.body.operation == "extrude":
            return self.body.depth_mm
        return self.expected_bounds_mm[2][1]

    @property
    def expected_bounds_mm(self):
        xmin, xmax, ymin, ymax = self.resolved.bounds
        if self.body.operation == "extrude":
            return [(xmin, xmax), (ymin, ymax), (0.0, self.body.depth_mm)]
        return [(-xmax, xmax), (-xmax, xmax), (ymin, ymax)]

    @property
    def base_volume_mm3(self) -> float:
        if self.body.operation == "extrude":
            return self.resolved.area * self.body.depth_mm
        return 2 * math.pi * self.resolved.moment_x  # Pappus, full revolution

    @property
    def expected_volume_mm3(self) -> float:
        return self.base_volume_mm3 - sum(removed_volume(f, self.depth_mm) for f in self.features)


def _check_feature_clearance(feature, resolved: ResolvedProfile, label):
    loops = [loop.segments for loop in resolved.loops]

    def in_material(p):
        return pg.point_in_loop(p, loops[0]) and not any(pg.point_in_loop(p, l) for l in loops[1:])

    if isinstance(feature, (ThroughHole, BlindHole)):
        center = (feature.x_mm, feature.y_mm)
        clearance = min(pg.loop_distance(center, l) for l in loops) - feature.diameter_mm / 2
        if clearance < pg.MIN_CLEARANCE_MM - 1e-9 or not in_material(center):
            raise ValueError(f"{label}: must lie inside the profile with at least 0.1 mm clearance "
                             "from every profile edge and cut-out.")
        return
    w, h = feature.width_mm / 2, feature.height_mm / 2
    corners = [(feature.x_mm - w, feature.y_mm - h), (feature.x_mm + w, feature.y_mm - h),
               (feature.x_mm + w, feature.y_mm + h), (feature.x_mm - w, feature.y_mm + h)]
    rect = [pg.Line(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
    clearance = min(pg.loops_distance(rect, l) for l in loops)
    inner_inside = any(abs(l[0].start[0] - feature.x_mm) < w and abs(l[0].start[1] - feature.y_mm) < h
                       for l in loops[1:])
    if clearance < pg.MIN_CLEARANCE_MM - 1e-9 or not in_material(corners[0]) or inner_inside:
        raise ValueError(f"{label}: recess must lie inside the profile with at least 0.1 mm clearance "
                         "from every profile edge and cut-out.")
