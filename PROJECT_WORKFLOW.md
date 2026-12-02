# Sketch-to-CAD project workflow

## Purpose

Sketch-to-CAD converts a designer's drawing into a reviewable CAD proposal, then into a validated STEP/STL export. The product is designed to keep the designer in control: an AI may propose geometry, but it cannot silently decide dimensions, assumptions or final geometry.

This document is the working workflow for the local prototype. It separates what is implemented today from the planned structured-CAD expansion.

## Product promise

1. A designer supplies a dimensioned drawing or design concept.
2. The system identifies what it can support and makes missing information visible.
3. The designer reviews and corrects the proposed geometry before it is built.
4. The CAD engine creates actual solid geometry, validates it, previews the real exported mesh and produces STEP/STL files.
5. The designer checks the result visually and can request a controlled revision.

The system must never represent a valid CAD solid as proof that it accurately matches an ambiguous drawing or is ready for manufacturing.

## Designer workflow

```mermaid
flowchart LR
    A[Upload drawing] --> B[Interpret drawing]
    B --> C[Review dimensions, assumptions and questions]
    C -->|Correct or clarify| B
    C -->|Confirm exact revision| D[Build CAD]
    D --> E[Validate solid, STEP and STL]
    E --> F[Preview actual STL mesh]
    F --> G{Looks correct?}
    G -->|Yes| H[Download STEP / STL]
    G -->|No| I[Create a new reviewed revision]
    I --> C
```

### 1. Provide source material

- The designer uploads a PNG or JPG drawing, or selects a supplied example.
- A drawing should show clear orthographic views, dimensions, features and units wherever possible.
- A concept drawing can communicate silhouette and proportions, but it cannot uniquely define hidden surfaces, wall thickness or manufacturing details.

### 2. Choose an interpretation path

| Path | Best for | Current status |
|---|---|---|
| Structured CAD interpretation | Dimensioned blocks, rounded profiles, holes, recesses and other explicitly supported operations | Implemented and default |
| Structured loft proposal | A deliberately authored solid outer body described by section dimensions | Implemented for half-ellipse sections |
| Experimental AI CAD scripting | Unusual forms that need custom scripts, including mouse-like curved forms | Implemented with strict review and execution limits |
| AI repair | A reviewed script that failed validation or looks wrong | Implemented; quality/repeatability still needs fresh evaluation |

AI providers are optional. They are contacted only after the designer explicitly allows an individual request. Failed requests never silently fall back to mock data or a second provider.

### 3. Review the proposal

The review screen presents:

- Overall dimensions, units and coordinate convention.
- Proposed features, profiles or section stations.
- Evidence describing where each value came from.
- Assumptions that require explicit acceptance.
- Questions and blockers for missing or conflicting information.
- For experimental scripting, a readable modelling plan and restricted CAD source.

The designer may edit the structured proposal or answer questions. Saving any change creates a new revision and invalidates earlier confirmation.

### 4. Confirm the exact revision

Generation is available only when the latest proposal has no unresolved blockers and the designer has accepted every listed assumption. Confirmation is tied to the exact source drawing, geometry data and revision digest. Older approvals cannot be reused after a change.

### 5. Generate and validate CAD

The local engine builds the model with CadQuery/OpenCascade. It then checks:

- One valid solid body.
- Expected origin, envelope and overall dimensions.
- Supported feature geometry, such as hole walls/rims and recess floors/walls.
- Relevant section, symmetry or profile checks where they were explicitly reviewed.
- STEP export and STEP re-import.
- Closed, consistently oriented STL geometry and its dimensions/volume.

Files are staged privately and published only after all required checks pass.

### 6. Inspect the actual model

The browser preview is made from the exported STL, not a decorative mock-up. The designer should inspect it in the showcase and then, when appropriate:

- Open the STEP file in SolidWorks using millimetres, run Import Diagnostics and check the solid/body count and critical dimensions.
- Import the STL into Blender using millimetres with deliberate scale handling, then inspect the mesh and silhouette.

STEP contains B-rep geometry but does not guarantee a native SolidWorks feature tree. STL does not store unit metadata.

### 7. Revise safely

If a dimension, feature or appearance is wrong, create a new revision. For a scripted proposal, the designer can describe the mismatch and explicitly request an AI repair. A repair receives the source drawing, prior reviewed script, validation errors and, when available, four actual CAD-view images. It produces a new unconfirmed proposal; it never runs geometry or accepts itself.

The repair process is capped at three explicit attempts per session. Each attempt requires separate request consent. Existing human-edited sessions are marked as human-assisted so they are not misrepresented as drawing-only AI output.

## Engineering workflow

```mermaid
flowchart TD
    A[Source image / structured input] --> B[Provider or local proposal]
    B --> C[Geometry IR validation]
    C --> D[SQLite revision and review record]
    D --> E{Founder confirmation}
    E -->|No / changed| D
    E -->|Yes| F[CAD engine]
    F --> G[Solid and feature validation]
    G --> H[STEP export / re-import]
    H --> I[STL export / mesh validation]
    I --> J[Actual mesh preview and exports]
```

### Geometry IR rules

- Geometry IR is provider- and UI-independent structured data.
- Inputs use explicit units, axes, dimensions, stable IDs and allowlisted operations.
- Unsupported, malformed or overlapping geometry is rejected with a useful error; it is not silently changed.
- Versioned formats remain compatible with earlier accepted models.
- Source identity, revision digest, assumptions, decisions, reports and exports are retained locally in SQLite/output folders.

### Current structured capabilities

| Capability | Supported today |
|---|---|
| Solid rounded rectangle extrusion | Yes |
| Positioned through-holes | Yes |
| Positioned flat-bottom blind holes | Yes |
| Positioned rectangular recesses | Yes |
| Ordered top-face cuts with clearance checks | Yes |
| Capped smooth/ruled half-ellipse solid loft | Yes |
| Generic custom closed-profile loft | Planned |
| Shell/hollow housing | Planned |
| Feature cuts on a lofted body | Planned |
| Side/angled-face features | Planned |
| Patterned vents, ribs and bosses | Planned |
| Selected fillets/chamfers | Planned |
| Assemblies, native CAD feature trees, manufacturing certification | Not in prototype scope |

### Experimental scripting safety boundary

Experimental scripts use a restricted AST-interpreted CAD language with an allowlist of CAD operations. They are never executed as arbitrary Python. The worker removes inherited secrets and applies resource limits, but it is not an operating-system security sandbox for untrusted arbitrary code. It remains a local prototype and must not be presented as a multi-user execution service.

## Structured CAD expansion plan

The selected direction is the structured CAD path: expand deterministic, reviewable Geometry IR operations before relying on free-form AI code for ordinary product parts.

### Phase A — profile loft foundation

Goal: make more varied solid housings possible while preserving v1–v3 inputs.

1. Add a new versioned profile-loft IR, leaving the current v3 half-ellipse format unchanged.
2. Start with explicit closed profiles that can be validated reliably, such as ellipse and rounded rectangle stations.
3. Require ordered stations, matching overall envelope, bounded section count, unique IDs and explicit interpolation choice.
4. Validate every actual station after construction, then repeat checks after STEP re-import and STL export.
5. Add examples and tests before exposing the format in the browser.

Outcome: reliable solid bases for product housings, containers, grips and simple ergonomic objects.

### Phase B — housing construction

Goal: turn a validated solid outer body into a controlled enclosure.

1. Add explicit shell/wall-thickness parameters.
2. Define which face opens, minimum remaining material and permitted wall thickness range.
3. Validate wall thickness where practical, single-solid topology, openings and export round-trips.
4. Add separate top/bottom shell workflows only after the single-shell operation is stable.

Outcome: a reviewable hollow enclosure rather than an ambiguous hollowed mesh.

### Phase C — product features

Goal: add common functional details to supported structured bodies.

1. Add controlled fillet and chamfer operations with explicit edge-selection rules.
2. Add circular/rectangular cuts, bosses, vents and ribs on approved faces.
3. Add linear/circular patterns with explicit counts, pitch and clearance checks.
4. Add validation for interacting features, minimum walls/floors and feature-specific geometry.

Outcome: practical single-part consumer-product and enclosure models.

### Phase D — drawing correspondence evaluation

Goal: measure whether AI proposals actually resemble their drawings.

1. Build a small set of drawings with known reference geometry and known failure cases.
2. Record geometry/export success separately from designer-reviewed resemblance.
3. Record all revisions, API attempts, elapsed time, token usage where available and human edits.
4. Compare source views with projected model views when the geometry and drawing convention make this meaningful.
5. Report the denominator and failures; do not turn a few successful demonstrations into a reliability percentage.

## Mouse workflow under this plan

The mouse remains an appropriate stress test, not a promise that the current prototype can reconstruct organic products uniquely.

1. Use the drawing to establish only defensible overall dimensions, visible wheel/button placement and silhouette expectations.
2. Use profile-loft sections as explicit reviewed design choices for the outer solid.
3. Compare actual top/front/side/isometric mesh views against the drawing.
4. Add shelling, wheel opening and button seams only after their dimensions and construction choices are reviewed.
5. Label hand-authored section values as design assistance. Do not call them AI-detected measurements.

## Definition of done for each capability

A new structured operation is complete only when it has:

- A strict versioned Geometry IR schema and documented units/axes.
- Clear constraints, missing-information behaviour and meaningful errors.
- Actual CAD implementation without automatic geometry substitution.
- Validation of the constructed B-rep and relevant feature details.
- STEP export/re-import and STL mesh checks.
- Automated tests for valid examples, invalid inputs, boundary cases and compatibility.
- A user-facing example and clear limitations.
- A review/confirmation gate before an interpretation workflow generates geometry.

## Current project status

The local app, structured engine, export validation, mock review workflow, real Gemini showcase, experimental scripting and bounded repair loop exist. The system has successfully generated and checked several structured enclosure models. The closest Gemini-originated mouse required a small human keyword edit and still awaits visual/desktop acceptance; it is not evidence of reliable autonomous reconstruction.

No capability in this roadmap should be called complete until its implementation, automated checks and relevant user inspection are recorded in `PROGRESS.md`.

## Related documents

- `PROJECT_CONTEXT.md` — product vision and earlier decisions.
- `AGENTS.md` — persistent engineering and safety instructions.
- `PROGRESS.md` — verified work and current checkpoint.
- `GEOMETRY_IR.md` — structured v1/v2 feature specification.
- `LOFTED_BODY.md` — current v3 loft specification.
- `AI_CAD_SCRIPTING.md` — experimental restricted scripting workflow.
- `AI_REPAIR_LOOP.md` — AI repair process and limits.
- `CHECKING_MODELS.md` — SolidWorks and Blender inspection steps.
