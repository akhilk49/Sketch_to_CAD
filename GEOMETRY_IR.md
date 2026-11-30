# Positioned features and operation sequences

Version 2 adds an ordered `features` array to the existing rounded blank dimensions. Version 1 JSON files and their CLI commands remain supported. The engine normalizes old features into the same operation pipeline; original inputs and exports are preserved.

## Coordinate and sequence rules

- All dimensions and coordinates are millimetres. X is width, Y is height, Z is extrusion depth. The base spans X=±width/2, Y=±height/2, Z=0 to depth.
- Every feature has an explicit center `x_mm`, `y_mm`, measured from the base's XY center. Both are required; zero must be written explicitly when intended.
- Only `face: "top_z"` is supported. Features start at the original top plane Z=base depth and cut downwards. X/Y positions always stay in the original base frame, regardless of earlier cuts.
- Array order is execution order. IDs stay attached to their features when reordering. The engine validates the base and then the solid, bounds, cumulative analytic volume and all completed features after each operation. `validation.json` records ordered `operation_history` entries with IDs and intermediate volumes.
- Supported operations are `through_hole` (circular bore through the full base thickness), `blind_hole` (circular bore with explicit depth and a flat bottom), and `rectangular_recess` (axis-aligned rectangle with square corners and a specified blind depth). Multiple instances of these types may be mixed in any order.
- Cuts must have separate XY footprints. Overlapping, nested or touching cuts, including a hole starting on a recess floor, are rejected. Rotation, side/bottom faces, conical drill tips and references to other features are not supported yet. The separate cuts supported here have the same final geometry when reordered; their execution/history order is still preserved.

## Example input

```json
{
  "schema_version": "2",
  "operation": "rounded_rectangle_extrusion",
  "units": "mm",
  "coordinate_system": "xy_centered_z_positive",
  "width_mm": 100,
  "height_mm": 60,
  "depth_mm": 25,
  "corner_radius_mm": 5,
  "features": [
    {
      "feature_id": "left_hole",
      "operation": "through_hole",
      "face": "top_z",
      "x_mm": -35,
      "y_mm": -15,
      "diameter_mm": 4
    },
    {
      "feature_id": "upper_pocket",
      "operation": "rectangular_recess",
      "face": "top_z",
      "x_mm": -12,
      "y_mm": 7,
      "width_mm": 20,
      "height_mm": 12,
      "depth_mm": 3
    }
  ]
}
```

The complete `examples/positioned_features_v2.json` engineering demo has two off-center recesses and two independently positioned holes of different diameters. These sample positions demonstrate the engine; they are not a requested change to the accepted product model.

`examples/current_model_v2.json` expresses the accepted 60 × 30 × 3 mm centered recess and four Ø4 through-holes at (±40, ±20) mm as five individual ordered operations. A regression test compares occupied B-rep geometry against version 1 using subtraction in both directions. It also checks dimensional and volume equivalence.

## Validation and limits

- Unknown schemas, operations, faces and fields are rejected. Do not mix version 1 `display_recess`/`corner_holes` keys with version 2 `features`.
- Maximum 32 features. An explicit empty array builds only the blank. Internally the sequence is an immutable tuple of immutable features.
- Unique IDs must start with an ASCII letter and contain only letters, digits, `_` or `-`, up to 64 characters. Use IDs to identify/review later edits.
- Coordinates must be finite numbers within ±500 mm; dimensions must be finite numbers within their schema ranges. Strings, booleans, NaN and infinity are rejected.
- Require at least 0.1 mm outer-wall clearance, inter-feature clearance and material below recess/blind-hole floors. Rounded outer corners are included in the containment calculation. These are prototype geometric constraints, not manufacturing guidance.
- Check actual recess floor and four wall bounds/areas, and actual bore walls and circular rims. Through-holes have openings on both outer faces. Blind holes have a top opening and a verified flat circular floor with the expected area, position and rim. Repeat final model checks after STEP re-import. Independently parse STL for bounds, nondegenerate triangles, closed consistently oriented edges and volume within 0.1%.
- Feature failures include the sequence number and ID. A failing build publishes no output bundle; existing export folders are never overwritten. Stable IDs describe operations; persistent topological face naming and native SolidWorks feature trees are not provided.

## Reproduce the examples

Run these PowerShell commands from the project folder:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/current_model_v2.json --output outputs/current_model_v2
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/positioned_features_v2.json --output outputs/positioned_features_v2
.\.venv\Scripts\python.exe -m pytest -q
```

Both export commands have already succeeded in this workspace; use a new output folder name for repeat runs. Each bundle contains `blank.step`, `blank.stl`, `input.json` and `validation.json`. The current-model version 2 volume is 142,806.858347 mm³; the positioned-feature demo volume is 147,442.477796 mm³. Desktop inspection of the newly exported bundles has not been reported; original model acceptance remains recorded in PROGRESS.md.

## Blind circular holes

Add an operation like this to the version 2 `features` array:

```json
{
  "feature_id": "deep_blind",
  "operation": "blind_hole",
  "face": "top_z",
  "x_mm": 8,
  "y_mm": 14,
  "diameter_mm": 6,
  "depth_mm": 8
}
```

`depth_mm` is required and measured downwards from the original top face. On a 25 mm base this example has an opening at Z=25 and a flat bottom at Z=17 mm, leaving 17 mm of material below it. Depth must be at least 0.1 mm and no greater than base depth minus 0.1 mm. Diameter must be at least 0.1 mm. Through-holes still use `through_hole` without `depth_mm`; the two operations are explicit and do not silently convert into one another. No drill-tip geometry is implied.

The independent volume calculation subtracts `pi × (diameter/2)² × depth`. Bore validation checks actual cylindrical bounds/area and both circular rims; floor validation additionally requires one planar disk at the requested floor Z with the expected area and a full circular edge. Tests check solid material below the floor and empty space above it, including on re-imported STEP.

`examples/blind_holes_v2.json` is a separate engineering demo combining two through-holes, two rectangular recesses and two blind holes: Ø6 × 8 mm deep at (8,14) and Ø4 × 5 mm deep at (-30,12). It does not modify the accepted product model or existing examples. Its final volume is 147,153.451272 mm³.

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blind_holes_v2.json --output outputs/blind_holes_v2
```

This export has passed CAD, STEP round-trip and STL checks. Choose a new output name for a repeat run. The founder checked the demo and confirmed its hole diameters, depths and flat bottoms are as specified; detailed per-application results were not supplied.
# Version 3: explicit lofted base

Version 4 is a separate experimental `cad_script` base with explicit `plan`, `code`, expected overall X/Y/Z dimensions, mm units and the same coordinate convention. It is dispatched to a restricted interpreter in a separate worker; no direct `build_blank` execution. See [AI_CAD_SCRIPTING.md](AI_CAD_SCRIPTING.md) and `examples/scripting/mouse_reference_v4.json`. V1–v3 remain compatible. V4 reports have no analytic volume or task-specific internal-feature verification.

See [LOFTED_BODY.md](LOFTED_BODY.md) and `examples/lofts/mouse_body_v3.json`. New discriminated operation `lofted_body` has a `half_ellipse_flat_base` profile, `smooth` or `ruled` interpolation and 2–16 uniquely identified sections (`section_id`, `y_mm`, `width_mm`, `height_mm`). Sections are X-symmetric on Z=0 and ordered along Y. Overall `width_mm`/`height_mm`/`depth_mm` mean X/Y/Z, while section `height_mm` means Z. No feature cuts or hollowing are accepted in v3. V1/v2 behavior is preserved.

# Version 5: sketched profiles, extruded or revolved

Version 5 builds the base body from a drawn 2D outline instead of a fixed rounded rectangle. This covers plates with irregular outlines, L-brackets, notches, slots and cut-outs (extrusion), and turned parts such as shafts, knobs, washers and rings (revolution). Versions 1–4 are unchanged.

## Format

```json
{
  "schema_version": "5", "units": "mm", "coordinate_system": "absolute_xyz",
  "body": {
    "operation": "extrude", "plane": "XY", "depth_mm": 6.0,
    "profile": {
      "outer": {"kind": "path", "start": [0, 0], "segments": [
        {"type": "line", "to": [60, 0]}, {"type": "line", "to": [60, 10]},
        {"type": "line", "to": [15, 10]},
        {"type": "arc", "to": [10, 15], "radius_mm": 5, "direction": "cw", "large_arc": false},
        {"type": "line", "to": [10, 40]}, {"type": "line", "to": [0, 40]}, {"type": "line", "to": [0, 0]}]},
      "inner": []
    }
  },
  "features": []
}
```

- **Loops.** `path` (a start point and up to 256 `line`/`arc` segments; the last segment must end exactly on the start point), `circle` (centre, diameter) or `rectangle` (centre, width, height, `corner_radius_mm`; 0 gives sharp corners, half the shorter side gives a slot/stadium).
- **Arcs** are written like SVG arcs: end point, radius, `direction` (`ccw`/`cw`) and `large_arc`. The centre is derived, so a radius can never disagree with its endpoints; `validation.json` lists every derived centre and sweep so it can be reviewed against the drawing.
- **Extrude.** The profile lies in XY at Z=0 and extrudes straight up to Z=`depth_mm`. Coordinates are absolute (the origin is wherever the drawing puts it). `inner` holds up to 64 cut-out loops that go right through the part. The existing `features` (through holes, flat-bottom blind holes, rectangular recesses, all from the top face Z=depth) may follow, with the same ordering, ID and history rules as version 2.
- **Revolve.** Profile points are `[radius X, Z]` in the XZ half-plane and are revolved a full 360° about the Z axis. Model a bore by starting the outline at the bore radius. The profile may lie on the axis only along a straight segment at X=0. Inner loops, partial angles and top-face features are not supported for revolves.

## Validation

Before any CAD runs, the schema checks (in plain Python, independent of the CAD kernel):

- strict fields and types, coordinates within ±500 mm, segment and loop limits;
- every loop is closed, has segments of at least 0.01 mm, and does not fold back, cross or touch itself; non-adjacent edges of a loop stay at least 0.1 mm apart (so chamfers/fillets shorter than about 0.1 mm are rejected);
- inner loops lie inside the outer loop with at least 0.1 mm clearance, are not nested and keep 0.1 mm from each other;
- features lie fully in material, at least 0.1 mm from every outline edge, cut-out and other feature; blind cuts leave at least 0.1 mm below their floor;
- revolve profiles stay at X ≥ 0 and do not touch the axis at a single point.

The expected bounds, net area, extrusion volume (area × depth) and revolution volume (Pappus: 2π × ∫x dA) are computed exactly from the lines and arcs. After building, the engine requires one valid solid whose bounds match within 1e-6 mm and whose volume matches within a relative 1e-8. It also checks the actual profile edges:

- extrusions: one bottom face with exactly the profile's net area (less through holes); sample points on every specified segment must lie on that face's edges within 1e-6 mm; the top face area must equal the profile minus feature openings; every feature is checked as in version 2;
- revolves: the solid is cut by the Y=0 half-plane; the cross-section must be one face with the profile's area, and sample points on every segment must lie on its edges.

Tests include same-volume, same-size impostors (a notch moved along an edge, a groove moved along a shaft) that these checks must reject. The STEP re-import repeats all checks. For STL, triangles with two bit-identical vertices (a known mesher artefact at a revolve pole, which has zero area) are removed and counted in `stl_collapsed_triangles_removed`; the cleaned file then has to pass the strict closed-mesh, bounds and volume checks.

## Examples and limits

`examples/profiles/` contains an L-bracket, a motor-mount plate (notch, slots, bore, holes, blind hole, recess), a grooved stepped shaft and a domed knob with a blind bore. Reference exports and view sheets are in `outputs/profile_examples/`. They are engineering references written by hand, not AI interpretations.

Not supported yet: splines, ellipses, profiles on other planes, partial revolves, edge fillets/chamfers on the 3D body, shells, bosses/added material, side-face features, patterns, counterbores/countersinks, and features on revolved parts. Gemini's interpretation grammar still produces version 2 only; teaching it version 5 is the next step, and it needs paid-request approval for live checks.
