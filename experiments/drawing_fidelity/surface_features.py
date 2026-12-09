"""Surface details for the earbud experiment: recesses cut a fixed depth into the surface that
faces each view. Positions/sizes are measured on the sheet at 9.78 px/mm in the view where the
feature faces the viewer; 5.7 and 4.2 come from the drawing's own dimensions. Depths are NOT
given by the drawing: they are stated assumptions (ring 0.3 mm, opening 0.8 mm).

A feature = stadium (or ellipse) outline in the plane normal to `into` (the direction from the
viewer into the part), centred at `at`, with width along `u`, height along the remaining axis.
"""
import math
import cadquery as cq

V = cq.Vector

# name, into, u axis, centre (x, y, z), outer (w, h), ring width (outer->inner) or None, angle deg, kind
FEATURES = [
    # view A (from -Y): front vent, 1.0 ring per the drawing's "1.0"
    ("front vent", (0, 1, 0), (1, 0, 0), (4.45, -12.0, 26.2), (5.0, 4.6), 1.0, 35, "ellipse"),
    # view D (from -X): side vent on the head, 1.0 ring (extension lines at 1787/1797 px)
    ("side vent", (1, 0, 0), (0, 1, 0), (-12.0, -5.2, 19.225), (4.1, 4.85), 1.0, 0, "stadium"),
    # view C (from +Y): long oval on the back of the head, 1.0 ring
    ("rear oval", (0, -1, 0), (1, 0, 0), (0.0, 14.0, 24.9), (4.1, 7.6), 1.0, 0, "stadium"),
    # view D (from -X): force-sensor oval on the stem, double outline ~0.5 apart
    ("stem sensor", (1, 0, 0), (0, 1, 0), (-8.0, 6.65, 9.75), (2.9, 8.5), 0.5, 0, "stadium"),
    # views B/D/C: slot on the head top
    ("top slot", (0, 0, -1), (1, 0, 0), (1.7, -3.5, 36.0), (2.3, 4.1), None, 0, "stadium"),
    # views B and D: small slots on the nozzle sides
    ("nozzle slot +X", (-1, 0, 0), (0, 1, 0), (6.0, -10.84, 21.4), (1.1, 2.3), None, 0, "stadium"),
    ("nozzle slot -X", (1, 0, 0), (0, 1, 0), (-14.0, -9.45, 18.95), (1.0, 2.2), None, 0, "stadium"),
    # views A/C: grille slot on the stem bottom
    ("stem bottom slot", (0, 0, 1), (1, 0, 0), (0.0, 6.7, -6.0), (3.8, 1.2), None, 0, "stadium"),
]
RING_DEPTH, OPEN_DEPTH = 0.2, 0.5
SHALLOW = {"stem sensor": (0.1, 0.2), "rear oval": (0.15, 0.3)}  # flush-looking panels in the drawing
NOZZLE = {"x": -4.45, "z": 20.2, "y_tip": -12.47, "mesh_d": 4.2, "mesh_depth": 0.8}


def outline(plane, w, h, angle, kind):
    wp = cq.Workplane(plane).transformed(rotate=(0, 0, angle))
    if kind == "ellipse":
        return wp.ellipse(w / 2, h / 2)
    if w >= h:
        return wp.slot2D(w, h)
    return wp.transformed(rotate=(0, 0, 90)).slot2D(h, w)


def prism(into, u, at, w, h, angle, kind, length=40.0):
    t = V(*into).normalized()
    plane = cq.Plane(origin=V(*at), xDir=V(*u), normal=t)
    return outline(plane, w, h, angle, kind).extrude(length).val()


def recess(body, into, cutter, depth, big_cutter):
    """Material within `depth` (along `into`) of the surface that faces the viewer, inside cutter.
    The shifted copy is clipped by a slightly larger cutter so no faces coincide (OCC booleans
    silently return near-empty results when the prism walls of both operands coincide)."""
    t = V(*into).normalized() * depth
    plug = body.intersect(cutter)
    skin = plug.cut(body.moved(cq.Location(t)).intersect(big_cutter))
    return body.cut(skin)


def apply(body):
    done = []
    mesh = cq.Solid.makeCylinder(NOZZLE["mesh_d"] / 2, NOZZLE["mesh_depth"] + 1.0,
                                 pnt=V(NOZZLE["x"], NOZZLE["y_tip"] - 1.0, NOZZLE["z"]), dir=V(0, 1, 0))
    body = body.cut(mesh); done.append("nozzle mesh")
    for name, into, u, at, (w, h), ring, angle, kind in FEATURES:
        d_ring, d_open = SHALLOW.get(name, (RING_DEPTH, OPEN_DEPTH))
        try:
            new = body
            if ring:
                new = recess(new, into, prism(into, u, at, w, h, angle, kind), d_ring,
                             prism(into, u, at, w + 0.3, h + 0.3, angle, kind))
                new = recess(new, into, prism(into, u, at, w - 2 * ring, h - 2 * ring, angle, kind), d_open,
                             prism(into, u, at, w - 2 * ring + 0.3, h - 2 * ring + 0.3, angle, kind))
            else:
                new = recess(new, into, prism(into, u, at, w, h, angle, kind), d_open,
                             prism(into, u, at, w + 0.3, h + 0.3, angle, kind))
            removed = body.Volume() - new.Volume()
            if removed <= 0.01:
                raise ValueError(f"cut removed only {removed:.3f} mm3")
            if not new.isValid() or len(new.Solids()) != 1:
                raise ValueError("invalid result")
            body = new; done.append(f"{name} ({removed:.2f} mm3)")
        except Exception as error:   # report, never silently drop
            done.append(f"FAILED {name}: {str(error)[:60]}")
    return body.clean(), done


# --- Shallow grooves (founder: parting line and stem bands are grooves) ---------------------
GROOVE_W, GROOVE_D = 0.3, 0.15            # width and depth are assumptions; the drawing shows lines only
STEM_BANDS_Z = (3.07, 7.06)               # same height in all four views
# Parting line traced in views B (+X side) and D (-X side): plane Y = -4.80 + 0.115 z + 0.036 x
PARTING = {"normal": (-0.036, 1.0, -0.115), "point": (0.0, -2.33, 21.5), "z_min": 14.0}


def shrunk_loft(rows, d):
    """Loft through the same sections with semi-axes reduced by d (an inward copy of the surface).
    End caps move inward by d so no face coincides with the original."""
    wires = []
    for i, r in enumerate(rows):
        z = r[0] + (d if i == 0 else -d if i == len(rows) - 1 else 0)
        a, b = max((r[2] - r[1]) / 2 - d, 0.05), max((r[4] - r[3]) / 2 - d, 0.05)
        e = cq.Edge.makeEllipse(a, b, pnt=V((r[3] + r[4]) / 2, (r[1] + r[2]) / 2, z), dir=V(0, 0, 1), xdir=V(0, 1, 0))
        wires.append(cq.Wire.assembleEdges([e]))
    return cq.Solid.makeLoft(wires, False)


def groove(body, slab, inner, name, done):
    try:
        new = body.cut(slab.intersect(body).cut(inner))   # clip to the body first: steadier booleans
        removed = body.Volume() - new.Volume()
        if not new.isValid() or len(new.Solids()) != 1 or removed <= 0.005:
            raise ValueError(f"removed {removed:.3f} mm3, valid {new.isValid()}")
        done.append(f"{name} ({removed:.2f} mm3)"); return new
    except Exception as error:
        done.append(f"FAILED {name}: {str(error)[:60]}"); return body


def apply_grooves(body, stem_rows, head_rows):
    done = []
    inner_stem = shrunk_loft(stem_rows, GROOVE_D)
    for z in STEM_BANDS_Z:
        slab = cq.Solid.makeBox(30, 30, GROOVE_W, pnt=V(-15, -10, z - GROOVE_W / 2))
        body = groove(body, slab, inner_stem, f"stem band Z {z}", done)
    n = V(*PARTING["normal"]).normalized()
    plane = cq.Plane(origin=V(*PARTING["point"]), xDir=V(1, 0, 0).cross(n).cross(n) * -1, normal=n)
    slab = cq.Workplane(plane).rect(60, 60).extrude(GROOVE_W / 2, both=True).val()
    slab = slab.intersect(cq.Solid.makeBox(60, 60, 30, pnt=V(-30, -30, PARTING["z_min"])))
    inner = head_rows
    body = groove(body, slab, shrunk_loft(inner, GROOVE_D), "head parting line", done)
    return body.clean(), done


# --- Hatched-ridge edge as a shallow groove (traced in side views B and D; same Y on both sides) --
RIDGE_LINE_Z = [17.6, 18.3, 20.6, 23.0, 24.8, 26.5, 28.35]
RIDGE_LINE_Y = [1.56, 1.75, 2.20, 2.75, 3.10, 3.39, 3.80]


def apply_ridge_line(body):
    """Strip 0.3 wide along the traced line, cut 0.15 deep into the +X and -X faces."""
    import numpy as np
    from scipy.interpolate import PchipInterpolator
    f = PchipInterpolator(RIDGE_LINE_Z, RIDGE_LINE_Y)
    zs = np.linspace(RIDGE_LINE_Z[0], RIDGE_LINE_Z[-1], 40); ys = f(zs)
    dy = np.gradient(ys, zs); nrm = np.stack([-1 / np.hypot(1, dy), dy / np.hypot(1, dy)], 1)  # normal in (Y, Z)
    def poly(h, extend=0.0):
        zz = np.concatenate([[zs[0] - extend], zs, [zs[-1] + extend]]) if extend else zs
        yy = f(np.clip(zz, RIDGE_LINE_Z[0], RIDGE_LINE_Z[-1]))
        d = np.gradient(yy, zz); n = np.stack([-d, np.ones_like(d)], 1) / np.hypot(1, d)[:, None]   # (dY, dZ) normal... in (Y,Z)
        n = np.stack([np.ones_like(d), -d], 1) / np.hypot(1, d)[:, None]
        left = [(y + h * a, z + h * b) for y, z, (a, b) in zip(yy, zz, n)]
        right = [(y - h * a, z - h * b) for y, z, (a, b) in zip(yy, zz, n)]
        return left + right[::-1]
    done = []
    for side in (1, -1):
        into = (-side, 0, 0)
        def strip(grow):
            # plane at x = side*20 looking along -side*X; its local axes are (Y, Z) in world
            pl = cq.Plane(origin=V(side * 20.0, 0, 0), xDir=V(0, 1, 0), normal=V(*into))
            sz = pl.yDir.z      # the plane's local y may point down (-Z) depending on the side
            pts = [(y, z * sz) for y, z in poly(GROOVE_W / 2 + grow, grow)]
            return cq.Workplane(pl).polyline(pts).close().extrude(40).val()
        try:
            new = recess(body, into, strip(0), GROOVE_D, strip(0.15))
            removed = body.Volume() - new.Volume()
            if not new.isValid() or len(new.Solids()) != 1 or removed <= 0.005:
                raise ValueError(f"removed {removed:.3f}")
            body = new; done.append(f"ridge line {'+X' if side > 0 else '-X'} ({removed:.2f} mm3)")
        except Exception as error:
            done.append(f"FAILED ridge line {side}: {str(error)[:50]}")
    return body, done


# --- Nozzle base (front view A: rings ~6.0, 6.9, 7.8, 9.3 mm; side view D: flat seat at Y -8.8) ----
SEAT = {"x": -4.2, "z": 20.4, "y_face": -8.8, "d": 9.3, "edge_round": 0.45}
NOZ = {"x": -4.45, "z": 20.2, "y_tip": -12.47, "d": 6.0, "base_round": 0.45, "tip_round": 0.15}


def apply_nozzle_base(body):
    """Flat circular seat (cut the head back to Y -8.8 where it sticks out, fill where it is behind),
    then a fresh Ø6.0 nozzle from the seat to the tip. Rounded seat edge and nozzle base give the
    drawn rings. Diameters measured in view A, seat position in view D; edge radii are assumptions."""
    done = []
    r = SEAT["d"] / 2
    cut = cq.Solid.makeCylinder(r, 10, pnt=V(SEAT["x"], SEAT["y_face"], SEAT["z"]), dir=V(0, -1, 0))
    fill = cq.Solid.makeCylinder(r, 3.5, pnt=V(SEAT["x"], SEAT["y_face"] + 3.5, SEAT["z"]), dir=V(0, -1, 0))
    nozzle = cq.Solid.makeCylinder(NOZ["d"] / 2, SEAT["y_face"] - NOZ["y_tip"] + 1.0,
                                   pnt=V(NOZ["x"], NOZ["y_tip"], NOZ["z"]), dir=V(0, 1, 0))
    try:
        nozzle = cq.Workplane("XY").newObject([nozzle]).edges("<Y").fillet(NOZ["tip_round"]).val()
    except Exception:
        done.append("nozzle tip round skipped")
    # only fill where the head is within ~1.2 mm behind: the seat must not poke out of the head's sides
    fill = fill.intersect(body.moved(cq.Location(V(0, -1.2, 0))))
    new = body.cut(cut).fuse(fill).fuse(nozzle).clean()
    if not new.isValid() or len(new.Solids()) != 1:
        done.append("FAILED nozzle seat"); return body, done
    body = new; done.append("nozzle seat Ø9.3 + nozzle Ø6.0")
    # rounds: nozzle base (circle r 3.0 on the seat face) and seat rim
    def circle_edges(radius, tol=0.15):
        out = []
        for e in body.Edges():
            c = e.Center()
            if abs(c.y - SEAT["y_face"]) < 0.05 and e.geomType() == "CIRCLE" and abs(e.radius() - radius) < tol:
                out.append(e)
        return out
    for name, radius, rr in (("nozzle base round", NOZ["d"] / 2, NOZ["base_round"]), ("seat rim round", r, SEAT["edge_round"])):
        edges = circle_edges(radius)
        try:
            if not edges:
                raise ValueError("edge not found")
            cand = body.fillet(rr, edges)
            if not cand.isValid() or len(cand.Solids()) != 1:
                raise ValueError("invalid")
            body = cand; done.append(f"{name} {rr}")
        except Exception as error:
            done.append(f"skipped {name}: {str(error)[:40]}")
    return body, done


def apply_nozzle_rings(body):
    """v2 of the nozzle base: a Ø6.0 nozzle with a rounded base (the ~6.9 ring) and two shallow ring
    grooves at Ø7.8 and Ø9.3 on the curved head around it (front view A). No flat seat: the head
    surface stays smooth. Groove size 0.3 × 0.15 and the base radius are assumptions."""
    done = []
    nozzle = cq.Solid.makeCylinder(NOZ["d"] / 2, 7.0, pnt=V(NOZ["x"], NOZ["y_tip"], NOZ["z"]), dir=V(0, 1, 0))
    try:
        nozzle = cq.Workplane("XY").newObject([nozzle]).edges("<Y").fillet(NOZ["tip_round"]).val()
    except Exception:
        pass
    body = body.fuse(nozzle).clean(); done.append("nozzle Ø6.0")
    def on_nozzle_base(e):        # every point of the edge lies on the �6.0 cylinder, behind the tip
        pts = [e.positionAt(t) for t in (0.0, 0.25, 0.5, 0.75)]
        return all(abs(((p.x - NOZ["x"]) ** 2 + (p.z - NOZ["z"]) ** 2) ** 0.5 - NOZ["d"] / 2) < 0.03
                   and -11.0 < p.y < -6.0 for p in pts)
    base = [e for e in body.Edges() if on_nozzle_base(e)]
    for rr in (NOZ["base_round"], 0.3):
        try:
            cand = body.fillet(rr, base)
            if cand.isValid() and len(cand.Solids()) == 1:
                body = cand; done.append(f"nozzle base round {rr} ({len(base)} edges)"); break
        except Exception:
            continue
    else:
        done.append(f"skipped nozzle base round ({len(base)} edges)")
    plane = cq.Plane(origin=V(-3.99, -16.0, 20.35), xDir=V(1, 0, 0), normal=V(0, 1, 0))   # outer ring centre, view A
    for dia in (7.8, 9.3):
        ring = lambda grow: (cq.Workplane(plane).circle(dia / 2 + GROOVE_W / 2 + grow).circle(dia / 2 - GROOVE_W / 2 - grow)
                             .extrude(12).val())
        try:
            new = recess(body, (0, 1, 0), ring(0), GROOVE_D, ring(0.15))
            removed = body.Volume() - new.Volume()
            if not new.isValid() or len(new.Solids()) != 1 or removed <= 0.005:
                raise ValueError(f"removed {removed:.3f}")
            body = new; done.append(f"nozzle ring groove Ø{dia} ({removed:.2f} mm3)")
        except Exception as error:
            done.append(f"FAILED ring Ø{dia}: {str(error)[:40]}")
    return body, done


def apply_bulb_bottom_round(body, z_bottom=14.6):
    """Round the rim of the flat end cap under the head (it read as a knob; the sheet's side view
    shows one smooth underside curve). Largest radius the CAD kernel accepts."""
    def flat_low(e):              # an edge lying in one horizontal plane just under the head
        zs = [e.positionAt(t).z for t in (0.0, 0.3, 0.6, 0.9)]
        return max(zs) - min(zs) < 0.01 and 14.3 < zs[0] < 16.0
    rim = [e for e in body.Edges() if flat_low(e)]
    for r in (0.8, 0.6, 0.4, 0.25):
        try:
            cand = body.fillet(r, rim)
            if cand.isValid() and len(cand.Solids()) == 1:
                return cand, [f"bulb bottom round {r} ({len(rim)} edges)"]
        except Exception:
            continue
    return body, [f"skipped bulb bottom round ({len(rim)} edges)"]


def joint_edges(fused, a, b, tol=1e-3):
    """Edges of the fused body lying on both bodies a and b: their intersection loop."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    def dist(shape, p):
        v = BRepBuilderAPI_MakeVertex(gp_Pnt(p.x, p.y, p.z)).Vertex()
        d = BRepExtrema_DistShapeShape(v, shape.wrapped); d.Perform(); return d.Value()
    out = []
    for e in fused.Edges():
        pts = [e.positionAt(t) for t in (0.2, 0.5, 0.8)]
        if all(dist(a, p) < tol and dist(b, p) < tol for p in pts):
            out.append(e)
    return out


def pointed_loft(rows, apex):
    """Smooth loft through the ellipse rows that starts from a single point (apex) instead of a flat
    end cap, like the pole of a sphere. Uses OCC ThruSections with a vertex section (the app's
    restricted script language has no equivalent yet)."""
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    ts = BRepOffsetAPI_ThruSections(True, False, 1e-6)
    ts.AddVertex(BRepBuilderAPI_MakeVertex(gp_Pnt(*apex)).Vertex())
    for r in rows:
        e = cq.Edge.makeEllipse((r[2] - r[1]) / 2, (r[4] - r[3]) / 2, pnt=V((r[3] + r[4]) / 2, (r[1] + r[2]) / 2, r[0]),
                                dir=V(0, 0, 1), xdir=V(0, 1, 0))
        ts.AddWire(cq.Wire.assembleEdges([e]).wrapped)
    ts.Build()
    return cq.Shape.cast(ts.Shape())
