# Sketch-to-CAD

A local prototype for turning drawings into editable, validated CAD while keeping the designer in control. See PROJECT_CONTEXT.md for the full vision and AGENTS.md for persistent development instructions.

The local Python geometry engine supports rounded blanks, individually positioned through-holes, flat-bottom blind circular holes and rectangular recesses, and ordered feature sequences. A browser showcase sends a drawing to Claude (Anthropic) for a modelling plan and restricted CAD script, then review, corrections, explicit confirmation, validated CAD, an actual mesh preview and STEP/STL exports. Mock browser/terminal modes remain available without a key. Each Analyze action requires explicit billed-request consent; drawing fidelity requires human review. Gemini was removed from the prototype on 7 December 2026.

## Launch the browser showcase

Follow [SHOWCASE.md](SHOWCASE.md) to store a Claude key, start the local app and rehearse the demonstration. Key setup uses a hidden prompt:

```powershell
.\.venv\Scripts\python.exe scripts/configure_claude.py
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Open `http://127.0.0.1:8765` in your browser. Starting the app makes no AI request. Use Claude for real interpretation or the explicitly labeled mock modes for offline rehearsal. Existing CLI models/commands remain supported.

## Build CAD in a Claude chat

[MCP_SERVER.md](MCP_SERVER.md) connects Claude Desktop or Claude Code to the local CAD tools: Claude builds drafts in the restricted worker, looks at them and compares them with your sketch, and you correct it in plain words. No API key and no paid request; only drafts you accept in the web app count as results.

## Open the project

In VS Code choose **File → Open Folder**, select this folder, then **Terminal → New Terminal**. Use PowerShell. Commands below run from this project folder.

## Install the isolated environment

Git and uv must be installed. Python 3.12 is selected for the geometry dependencies. uv can download it if missing; this needs internet access. Dependencies stay in `.venv` and do not replace your existing Python installation.

```powershell
uv sync
```

`uv.lock` records the resolved dependency versions. After the initial setup, reproduce them with:

```powershell
uv sync --locked
```

## Check the installation

No terminal activation is required:

```powershell
.\.venv\Scripts\python.exe -c "import sys, cadquery, pydantic, pytest; print(sys.version); print('CadQuery', cadquery.__version__); print('Pydantic', pydantic.__version__); print('pytest', pytest.__version__)"
```

Expected: Python 3.12 and the three package versions, with no traceback. If an import fails, run `uv sync --locked` again and preserve the error for diagnosis. If downloading fails, check internet access and any Codex permission request.

## Generate the first solid

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blank_100x60x25.json --output outputs/blank_100x60x25
```

Expected: `PASS: one valid solid, STEP round-trip and STL mesh checks.` The output folder contains `blank.step`, `blank.stl`, `input.json` and `validation.json`. This command has already been run successfully in this workspace.

Existing folders are preserved: rerunning into the same folder returns an error. Choose a new output name such as `outputs/blank_revision_2` to regenerate. Edit a copy of the example JSON to change parameters. Version 1 supports the optional centered recess and four-corner hole pattern; version 2 supports individually positioned ordered features. Both require the documented operations, millimetres, numeric dimensions and coordinate convention; unsupported fields and instructions are rejected.

The blank is solid, with X width 100 mm, Y height 60 mm, Z depth 25 mm and 5 mm rounded XY-profile corners. It is centered at X=0, Y=0, and extends from Z=0 to Z=25 mm. It has flat ends and sharp front/back rims. The analytic volume is `(width × height − (4 − pi) × radius²) × depth` = **149,463.495408 mm³**.

The engine checks one valid solid, bounding position/dimensions and analytic volume. It re-imports STEP and repeats the checks. The binary STL is independently read and checked for bounds, nondegenerate triangles, closed consistently oriented edges and volume within 0.1% of the analytic solid. STL is an approximation of curved geometry, with absolute linear deflection 0.01 mm and angular deflection 0.1 rad. Files become available in the requested directory only after all checks pass.

## Regenerate at 20 mm depth

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blank_100x60x20.json --output outputs/blank_100x60x20
```

This has also been run successfully; expected dimensions are 100 × 60 × 20 mm and volume is 119,570.796327 mm³.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Current result: **220 passed**. Coverage includes invalid/missing/unsupported IR fields, non-finite values, profile radius constraints, both depths, profile-only rounding, B-rep dimensions/volume, STEP round-trip, STL topology/volume, corrupted STL detection, preserving existing output, and withholding failed bundles. Feature tests cover positioned holes/recesses, order/history, fixed coordinates, collisions/clearance, IDs/resource limits, immutable inputs, CLI behavior and version 1/version 2 occupied-geometry equivalence. Blind-hole tests verify retained floor geometry/material and reject misplaced, bottom-side, incorrect-depth or through cuts. Interpretation tests enforce review/confirmation, assumption acceptance, questions, source/revision identity, rejection and correction history. Showcase tests cover Google request/schema construction, preserved local limits, credential-safe actionable errors, corrupt images, no fallback, key secrecy, request tokens, HTTP confirmation gates, exports and actual mesh responses. Tests mock inference; the separately authorized live sample verification is recorded in PROGRESS.md.

## Model with a display recess

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blank_with_display_recess.json --output outputs/blank_with_display_recess
```

This command has run successfully. Files are `blank.step`, `blank.stl`, `input.json` and `validation.json` in the new folder. The original blank exports are preserved. Choose a new output folder if rerunning.

The optional `display_recess` field is the legacy version 1 format. It specifies the feature ID `display_recess`, operation `rectangular_recess`, placement `centered_top_z`, and its width, height and depth. Version 1 supports one centered recess; version 2 supports multiple individually positioned recesses. The validator requires at least 0.1 mm remaining floor and wall clearance, including the rounded outer corners. These are geometric limits for the prototype, not manufacturing recommendations.

This model has a **60 × 30 mm opening, cut 3 mm downward from Z=25 mm**, centered at X=0, Y=0, with square internal corners. It spans X=-30 to +30, Y=-15 to +15 and Z=22 to 25 mm. Outer dimensions stay 100 × 60 × 25 mm and the outer profile radius stays 5 mm. Border widths along the axes are 20 mm in X and 15 mm in Y. Material below the recess floor is 22 mm thick.

Removed volume is 5,400 mm³; remaining CAD volume is **144,063.495408 mm³**. In addition to the standard checks, validation verifies the actual planar floor and four walls against their requested bounds and areas, before export and after STEP re-import. STL checks passed with 540 triangles and mesh volume 144,062.707036 mm³. The founder checked the updated model and confirmed the recess is as specified; detailed per-application results were not supplied.

## Add four mounting holes while keeping the recess

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blank_with_recess_and_holes.json --output outputs/blank_with_recess_and_holes
```

This command has run successfully. The folder contains `blank.step`, `blank.stl`, `input.json` and `validation.json`. Earlier exports are preserved; choose a new folder for a repeat run.

The four through-holes are **4 mm diameter**, with centers **10 mm from each adjacent outer X/Y edge**: (-40,-20), (40,-20), (-40,20), (40,20) mm. They run along Z through the full 25 mm thickness. Center spacing is 80 mm in X and 40 mm in Y. Distance from the bore rim to each adjacent straight outer edge is 8 mm. The centered 60 × 30 × 3 mm display recess and outer 100 × 60 × 25 mm dimensions/R5 profile remain unchanged.

An optional `corner_holes` field specifies stable ID `mounting_holes`, operation `four_corner_through_holes`, placement `top_z_edge_offset_to_centers`, diameter and edge offset. It adds a symmetric pattern of exactly four through-holes after the optional recess. It does not support arbitrary individual positions, blind holes, or intersecting features. Validation requires at least 0.1 mm clearance between bores, from the rounded outer boundary, and from the recess; these are prototype geometric limits, not manufacturing recommendations.

The hole bores remove an additional `4 × pi × 2² × 25 = 1,256.637061 mm³`. Final CAD volume is **142,806.858347 mm³**. Before export and after STEP re-import, validation checks each cylindrical wall's bounds/area and both full circular openings, including their radius and center. Recess validation still passes. STL checks passed with 2,572 triangles and volume 142,806.590656 mm³. The founder checked this revision and confirmed the four through-holes are as specified; detailed per-application results were not supplied.

## Individually positioned features and sequences

Use version 2 for an ordered array of holes/recesses with unique IDs and explicit X/Y center positions. All cuts reference the fixed original top plane. Up to 32 separate features are supported; intersecting cuts and unsupported operations/faces are rejected. Version 1 inputs remain supported. See [GEOMETRY_IR.md](GEOMETRY_IR.md) for the format, limits and exact commands.

- `examples/current_model_v2.json` reproduces the accepted recess/four-hole model using individual operations.
- `examples/positioned_features_v2.json` demonstrates two off-center recesses and two positioned holes. This is an engineering demo, not a modification to the accepted design.
- Verified exports are in `outputs/current_model_v2` and `outputs/positioned_features_v2`. Each report includes per-operation history and geometry checks. Existing exports are preserved; use new folder names to regenerate.

## Blind circular holes

Version 2 also accepts `operation: "blind_hole"` with required `diameter_mm`, `depth_mm`, `x_mm`, `y_mm`, `face: "top_z"` and a unique `feature_id`. Depth is measured down from the original top face; the bottom is flat. Minimum depth and remaining material below the floor are both 0.1 mm. Existing through-hole operations and all prior inputs remain supported.

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/blind_holes_v2.json --output outputs/blind_holes_v2
```

This engineering demo mixes two blind holes with two through-holes and two recesses; it does not change the accepted product model. Its exports passed validation and are already in the output folder (choose a new folder to rerun). See [GEOMETRY_IR.md](GEOMETRY_IR.md) for the full example and limits. The founder checked the demo and confirmed its hole diameters, depths and flat bottoms are as specified; detailed per-application results were not supplied.

## Sketched profiles: brackets, plates, shafts and knobs (version 5)

Version 5 builds the base body from a drawn 2D outline of lines and arcs, either extruded (plates, brackets) or revolved around the Z axis (shafts, knobs). Build one of the examples:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples\profiles\l_bracket_v5.json --output outputs\my_bracket
```

Expected output starts with `PASS: one valid solid, STEP round-trip and STL mesh checks.` and reports 60 × 40 × 6 mm. Pick a new output folder each time; existing folders are never overwritten. The other examples are `motor_mount_plate_v5.json`, `stepped_shaft_v5.json` and `domed_knob_v5.json`. See GEOMETRY_IR.md for the format and limits.

## Mock drawing interpretation with review

See [MOCK_WORKFLOW.md](MOCK_WORKFLOW.md) for the full beginner walkthrough. This uses predetermined mock geometry, not pixel analysis or an AI call. On 27 November 2026 the founder confirmed the enclosure session, generated its exports in `outputs/mock_review/confirmed_enclosure` and verified that the model matches the reviewed interpretation. The founder also reported completing the missing-depth scenario; its local correction is valid at revision 3, but confirmation/export records are absent. See PROGRESS.md for that discrepancy.

To review the prepared enclosure session:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow review --session outputs/mock_review/enclosure.sqlite
```

When satisfied, run `confirm` for that session and type the exact revision-specific phrase shown by the prompt. Only then can `generate` call the existing CAD engine. Revisions invalidate earlier confirmation; unanswered questions, invalid geometry and missing/changed drawings block generation. A confirmed export includes a review receipt linking the exact proposal and drawing hash to its approval. Existing direct Geometry IR generation commands remain available for engineering work.

## Desktop checks

Follow [CHECKING_MODELS.md](CHECKING_MODELS.md). The automated CAD and export checks passed, and the founder subsequently confirmed the first 100 × 60 × 25 mm model meets specification. Detailed per-application measurements were not recorded. STEP contains actual solid geometry; native SolidWorks sketches/features are not preserved as a feature history. Blender receives a triangulated mesh through STL, with explicit unit/scale handling.

## References

- [CadQuery installation](https://cadquery.readthedocs.io/en/stable/installation.html)
- [uv Python management](https://docs.astral.sh/uv/guides/install-python/)
# Mouse loft prototype

**AI repair loop:** see [AI_REPAIR_LOOP.md](AI_REPAIR_LOOP.md). Claude can receive its saved CAD errors and actual model views and propose a fresh script revision. Start a new drawing-only session to test autonomous generation; the hand-corrected mouse is not that test. Each repair requires API consent and fresh geometry confirmation.

**Experimental AI CAD scripting:** see [AI_CAD_SCRIPTING.md](AI_CAD_SCRIPTING.md). The showcase can send a drawing to Claude for a custom modelling plan and restricted CAD script, with explicit review/confirmation, separate process execution, geometry validation and STEP/STL exports. It is now the only AI mode; see ROUGH_SKETCHES.md and PROGRESS.md for measured Claude runs.

Explicit curved solid bodies are now supported through Geometry IR v3. See [LOFTED_BODY.md](LOFTED_BODY.md) for the proposed eight mouse sections, validation limits and desktop checks. Restart the showcase and click **Review mouse loft proposal** to review, confirm and generate without an API call. This is a solid design proposal.

