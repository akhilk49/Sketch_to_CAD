"""Exact 2D profile geometry for Geometry IR v5, independent of the CAD kernel.

Profiles are closed loops of straight lines and circular arcs. This module
resolves arcs, checks loops for self-intersection and clearance, and computes
area, first moments and bounds analytically. The CAD engine's actual solid is
later compared with these numbers, so they must never be derived from CAD.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

TAU = 2 * math.pi
JOINT_TOLERANCE_MM = 1e-9      # consecutive segment endpoints must coincide
MIN_SEGMENT_MM = 0.01          # shortest allowed line/arc chord
MIN_CLEARANCE_MM = 0.1         # prototype geometric wall/clearance limit
_EPS = 1e-9

# 16-point Gauss-Legendre nodes/weights on [-1, 1]; arcs are split into
# pieces of at most pi/8, giving machine-precision integrals of trig terms.
_GL = [(-0.9894009349916499, 0.0271524594117541), (-0.9445750230732326, 0.0622535239386479),
       (-0.8656312023878318, 0.0951585116824928), (-0.7554044083550030, 0.1246289712555339),
       (-0.6178762444026438, 0.1495959888165767), (-0.4580167776572274, 0.1691565193950025),
       (-0.2816035507792589, 0.1826034150449236), (-0.0950125098376374, 0.1894506104550685),
       (0.0950125098376374, 0.1894506104550685), (0.2816035507792589, 0.1826034150449236),
       (0.4580167776572274, 0.1691565193950025), (0.6178762444026438, 0.1495959888165767),
       (0.7554044083550030, 0.1246289712555339), (0.8656312023878318, 0.0951585116824928),
       (0.9445750230732326, 0.0622535239386479), (0.9894009349916499, 0.0271524594117541)]


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


@dataclass(frozen=True)
class Line:
    start: tuple[float, float]
    end: tuple[float, float]

    def point(self, t):
        return (self.start[0] + t * (self.end[0] - self.start[0]),
                self.start[1] + t * (self.end[1] - self.start[1]))

    @property
    def length(self):
        return _dist(self.start, self.end)

    def extremes(self):
        return [self.start, self.end]


@dataclass(frozen=True)
class Arc:
    start: tuple[float, float]
    end: tuple[float, float]
    center: tuple[float, float]
    radius: float
    ccw: bool
    start_angle: float
    sweep: float   # positive magnitude, radians, 0 < sweep < 2*pi

    def angle(self, t):
        return self.start_angle + (1 if self.ccw else -1) * self.sweep * t

    def point(self, t):
        a = self.angle(t)
        return (self.center[0] + self.radius * math.cos(a), self.center[1] + self.radius * math.sin(a))

    def contains_angle(self, angle, tolerance=1e-12):
        delta = ((angle - self.start_angle) * (1 if self.ccw else -1)) % TAU
        return delta <= self.sweep + tolerance or delta >= TAU - tolerance

    @property
    def length(self):
        return self.radius * self.sweep

    def extremes(self):
        points = [self.start, self.end]
        for k in range(4):
            angle = k * math.pi / 2
            if self.contains_angle(angle):
                points.append((self.center[0] + self.radius * math.cos(angle),
                               self.center[1] + self.radius * math.sin(angle)))
        return points


def make_arc(start, end, radius, ccw, large_arc):
    """Resolve an SVG-style arc: endpoints, radius, direction and large-arc flag."""
    chord = _dist(start, end)
    if chord < MIN_SEGMENT_MM:
        raise ValueError("arc endpoints must be at least 0.01 mm apart")
    if chord > 2 * radius * (1 + 1e-12):
        raise ValueError(f"arc radius {radius} mm is too small for its {chord:.6f} mm chord")
    h = math.sqrt(max(radius * radius - chord * chord / 4, 0.0))
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    nx, ny = -(end[1] - start[1]) / chord, (end[0] - start[0]) / chord  # left normal
    side = 1 if ccw != large_arc else -1
    center = (mx + side * h * nx, my + side * h * ny)
    a0 = math.atan2(start[1] - center[1], start[0] - center[0])
    a1 = math.atan2(end[1] - center[1], end[0] - center[0])
    sweep = ((a1 - a0) if ccw else (a0 - a1)) % TAU
    if sweep < 1e-12:
        sweep = TAU
    return Arc(start, end, center, radius, ccw, a0, sweep)


def circle_arcs(center, radius):
    """A full circle as two half arcs (counter-clockwise)."""
    right, left = (center[0] + radius, center[1]), (center[0] - radius, center[1])
    return [make_arc(right, left, radius, True, False), make_arc(left, right, radius, True, False)]


# ---------------------------------------------------------------- integrals

def _arc_pieces(arc):
    pieces = max(1, math.ceil(arc.sweep / (math.pi / 8)))
    for i in range(pieces):
        yield i / pieces, (i + 1) / pieces


def _arc_integral(arc, integrand):
    """Integrate integrand(x, y, dx/dt, dy/dt) over t in [0, 1] along the arc."""
    total = 0.0
    k = (1 if arc.ccw else -1) * arc.sweep
    for t0, t1 in _arc_pieces(arc):
        half = (t1 - t0) / 2
        for node, weight in _GL:
            t = t0 + half * (node + 1)
            a = arc.angle(t)
            x = arc.center[0] + arc.radius * math.cos(a)
            y = arc.center[1] + arc.radius * math.sin(a)
            dx, dy = -arc.radius * math.sin(a) * k, arc.radius * math.cos(a) * k
            total += weight * half * integrand(x, y, dx, dy)
    return total


def loop_integrals(segments):
    """Signed area, integral of x dA and integral of y dA (Green's theorem)."""
    area = mx = my = 0.0
    for s in segments:
        if isinstance(s, Line):
            (x0, y0), (x1, y1) = s.start, s.end
            area += (x0 * y1 - x1 * y0) / 2
            mx += (y1 - y0) * (x0 * x0 + x0 * x1 + x1 * x1) / 6
            my -= (x1 - x0) * (y0 * y0 + y0 * y1 + y1 * y1) / 6
        else:
            area += _arc_integral(s, lambda x, y, dx, dy: (x * dy - y * dx) / 2)
            mx += _arc_integral(s, lambda x, y, dx, dy: x * x * dy / 2)
            my -= _arc_integral(s, lambda x, y, dx, dy: y * y * dx / 2)
    return area, mx, my


def bounds(segments):
    points = [p for s in segments for p in s.extremes()]
    return (min(p[0] for p in points), max(p[0] for p in points),
            min(p[1] for p in points), max(p[1] for p in points))


# ---------------------------------------------------------------- distances

def point_segment_distance(p, s):
    if isinstance(s, Line):
        dx, dy = s.end[0] - s.start[0], s.end[1] - s.start[1]
        t = ((p[0] - s.start[0]) * dx + (p[1] - s.start[1]) * dy) / (dx * dx + dy * dy)
        return _dist(p, s.point(min(1.0, max(0.0, t))))
    vx, vy = p[0] - s.center[0], p[1] - s.center[1]
    r = math.hypot(vx, vy)
    if r < 1e-15:
        return s.radius
    if s.contains_angle(math.atan2(vy, vx)):
        return abs(r - s.radius)
    return min(_dist(p, s.start), _dist(p, s.end))


def _line_line_intersections(a, b):
    r = (a.end[0] - a.start[0], a.end[1] - a.start[1])
    q = (b.end[0] - b.start[0], b.end[1] - b.start[1])
    denom = r[0] * q[1] - r[1] * q[0]
    w = (b.start[0] - a.start[0], b.start[1] - a.start[1])
    scale = a.length * b.length
    if abs(denom) <= 1e-12 * scale:
        if abs(w[0] * r[1] - w[1] * r[0]) > 1e-9 * a.length:
            return [], False  # parallel, not collinear
        rr = r[0] * r[0] + r[1] * r[1]
        t0 = (w[0] * r[0] + w[1] * r[1]) / rr
        t1 = t0 + (q[0] * r[0] + q[1] * r[1]) / rr
        lo, hi = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
        if hi < lo - _EPS:
            return [], False
        if (hi - lo) * a.length > JOINT_TOLERANCE_MM:
            return [a.point(lo), a.point(hi)], True  # collinear overlap
        return [a.point(lo)], False
    t = (w[0] * q[1] - w[1] * q[0]) / denom
    u = (w[0] * r[1] - w[1] * r[0]) / denom
    if -_EPS <= t <= 1 + _EPS and -_EPS <= u <= 1 + _EPS:
        return [a.point(t)], False
    return [], False


def _line_arc_intersections(line, arc):
    dx, dy = line.end[0] - line.start[0], line.end[1] - line.start[1]
    fx, fy = line.start[0] - arc.center[0], line.start[1] - arc.center[1]
    a = dx * dx + dy * dy
    b = 2 * (fx * dx + fy * dy)
    c = fx * fx + fy * fy - arc.radius ** 2
    disc = b * b - 4 * a * c
    if disc < -1e-12 * max(1.0, b * b):
        return []
    root = math.sqrt(max(disc, 0.0))
    points = []
    for t in {(-b - root) / (2 * a), (-b + root) / (2 * a)}:
        if -_EPS <= t <= 1 + _EPS:
            p = line.point(t)
            if arc.contains_angle(math.atan2(p[1] - arc.center[1], p[0] - arc.center[0]), 1e-9):
                points.append(p)
    return points


def _arc_arc_intersections(a, b):
    d = _dist(a.center, b.center)
    if d < 1e-12:
        if abs(a.radius - b.radius) > 1e-9:
            return [], False
        shared = [p for p in (a.start, a.end) if b.contains_angle(math.atan2(p[1] - b.center[1], p[0] - b.center[0]), 1e-9)]
        shared += [p for p in (b.start, b.end) if a.contains_angle(math.atan2(p[1] - a.center[1], p[0] - a.center[0]), 1e-9)]
        if not shared:
            return [], False
        # Coincident circles: overlap unless the arcs only meet at endpoints.
        mid_a, mid_b = a.point(0.5), b.point(0.5)
        overlap = (b.contains_angle(math.atan2(mid_a[1] - b.center[1], mid_a[0] - b.center[0]), 1e-9)
                   or a.contains_angle(math.atan2(mid_b[1] - a.center[1], mid_b[0] - a.center[0]), 1e-9)
                   or len({(round(p[0], 9), round(p[1], 9)) for p in shared}) > 2)
        return shared, overlap
    if d > a.radius + b.radius + 1e-9 or d < abs(a.radius - b.radius) - 1e-9:
        return [], False
    x = (d * d + a.radius ** 2 - b.radius ** 2) / (2 * d)
    h = math.sqrt(max(a.radius ** 2 - x * x, 0.0))
    ux, uy = (b.center[0] - a.center[0]) / d, (b.center[1] - a.center[1]) / d
    base = (a.center[0] + x * ux, a.center[1] + x * uy)
    candidates = {(base[0] - h * uy, base[1] + h * ux), (base[0] + h * uy, base[1] - h * ux)}
    points = [p for p in candidates
              if a.contains_angle(math.atan2(p[1] - a.center[1], p[0] - a.center[0]), 1e-9)
              and b.contains_angle(math.atan2(p[1] - b.center[1], p[0] - b.center[0]), 1e-9)]
    return points, False


def intersections(a, b):
    """Intersection points of two segments and whether they overlap along a length."""
    if isinstance(a, Line) and isinstance(b, Line):
        return _line_line_intersections(a, b)
    if isinstance(a, Line):
        return _line_arc_intersections(a, b), False
    if isinstance(b, Line):
        return _line_arc_intersections(b, a), False
    return _arc_arc_intersections(a, b)


def segment_distance(a, b):
    points, _ = intersections(a, b)
    if points:
        return 0.0
    candidates = [point_segment_distance(p, b) for p in (a.start, a.end)]
    candidates += [point_segment_distance(p, a) for p in (b.start, b.end)]
    for arc, other in ((a, b), (b, a)):
        if not isinstance(arc, Arc):
            continue
        if isinstance(other, Line):
            nx, ny = -(other.end[1] - other.start[1]), other.end[0] - other.start[0]
            n = math.hypot(nx, ny)
            directions = [(nx / n, ny / n), (-nx / n, -ny / n)]
        else:
            d = _dist(arc.center, other.center)
            if d < 1e-12:
                continue
            ux, uy = (other.center[0] - arc.center[0]) / d, (other.center[1] - arc.center[1]) / d
            directions = [(ux, uy), (-ux, -uy)]
        for ux, uy in directions:
            if arc.contains_angle(math.atan2(uy, ux)):
                candidates.append(point_segment_distance(
                    (arc.center[0] + arc.radius * ux, arc.center[1] + arc.radius * uy), other))
    return min(candidates)


def loop_distance(p, segments):
    return min(point_segment_distance(p, s) for s in segments)


# ---------------------------------------------------------------- loops

def _polyline(segments, sagitta=0.005):
    points = []
    for s in segments:
        if isinstance(s, Line):
            points.append(s.start)
        else:
            ratio = max(-1.0, min(1.0, 1 - sagitta / s.radius))
            step = 2 * math.acos(ratio) if ratio < 1 else s.sweep
            count = min(4096, max(8, math.ceil(s.sweep / max(step, 1e-9))))
            points.extend(s.point(i / count) for i in range(count))
    return points


def point_in_loop(p, segments):
    """Ray-casting on a fine polyline; only use for points >= 0.1 mm from the loop."""
    inside = False
    poly = _polyline(segments)
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > p[1]) != (y1 > p[1]):
            if p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


def check_loop(segments, label):
    """Closed, non-degenerate, non-self-intersecting, with 0.1 mm internal clearance."""
    if len(segments) < 2:
        raise ValueError(f"{label}: a closed loop needs at least two segments.")
    if _dist(segments[-1].end, segments[0].start) > JOINT_TOLERANCE_MM:
        raise ValueError(f"{label}: the last segment must end exactly at the start point (loop not closed).")
    for i, s in enumerate(segments):
        if s.length < MIN_SEGMENT_MM:
            raise ValueError(f"{label}, segment {i+1}: shorter than {MIN_SEGMENT_MM} mm.")
    n = len(segments)
    for i in range(n):
        for j in range(i + 1, n):
            adjacent = j == i + 1 or (i == 0 and j == n - 1)
            if adjacent:
                joints = ([segments[i].end] if j == i + 1 else []) + ([segments[0].start] if i == 0 and j == n - 1 else [])
                points, overlap = intersections(segments[i], segments[j])
                if overlap or any(min(_dist(p, q) for q in joints) > 1e-6 for p in points):
                    raise ValueError(f"{label}: segments {i+1} and {j+1} fold back or cross each other.")
            elif segment_distance(segments[i], segments[j]) < MIN_CLEARANCE_MM - 1e-9:
                raise ValueError(f"{label}: segments {i+1} and {j+1} cross, touch or are closer than "
                                 f"{MIN_CLEARANCE_MM} mm.")
    area, _, _ = loop_integrals(segments)
    if abs(area) < 1e-6:
        raise ValueError(f"{label}: encloses no area.")
    return area


def loops_distance(a, b):
    return min(segment_distance(s, t) for s in a for t in b)
