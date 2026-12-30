# Mock drawing interpretation, review and confirmation

This is a terminal tool for engineering tests. The app itself has had no mock modes since 30 December 2026.

This local terminal prototype connects a mock interpretation provider to the existing Geometry IR and CAD engine. It makes no AI/API calls and does not analyze drawing pixels. A selected preset supplies example geometry; an attached drawing is recorded by its absolute path and SHA-256 hash for review traceability. Trying another drawing does not make this mock interpret it.

The synthetic drawing is `examples/drawings/mock_enclosure.png`. The complete preset describes the previously accepted 100 × 60 × 25 mm R5 blank with its centered 60 × 30 × 3 mm recess and four Ø4 through-holes. The second preset deliberately omits overall depth to exercise questions and blocked generation, even though the supplied fixture image states the depth.

## Try the prepared review session

In VS Code open the project folder, choose **Terminal → New Terminal** and use PowerShell. The sample session is `outputs/mock_review/enclosure.sqlite`, revision 1. On 27 November 2026 the founder successfully confirmed it, generated STEP/STL in `outputs/mock_review/confirmed_enclosure`, and verified that the model matches the reviewed interpretation. The steps below remain available for reference or a fresh session; use new output names to preserve existing exports.

1. Display the source image using your usual image viewer, then display the proposal:

   ```powershell
   .\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow review --session outputs/mock_review/enclosure.sqlite
   ```

   Review the drawing path, all dimensions, feature centers and operation order in the proposed JSON. Review the evidence (explicitly labeled mock), assumptions, questions and blockers. `Generation allowed: False` is expected before confirmation.

2. Confirm only if you agree with the entire proposal and every listed assumption:

   ```powershell
   .\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow confirm --session outputs/mock_review/enclosure.sqlite
   ```

   The command displays the full current proposal again. At the prompt, type the exact `CONFIRM <revision> <digest-prefix>` phrase it shows. Ordinary `yes`, a blank answer or a different phrase does not confirm. There is no automatic approval flag. Confirmation records consent for that exact revision and its assumptions; it still does not build geometry.

3. Generate the confirmed model:

   ```powershell
   .\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow generate --session outputs/mock_review/enclosure.sqlite --output outputs/mock_review/confirmed_enclosure
   ```

   Expected: `PASS: confirmed revision generated and STEP/STL validated.` If it says generation is blocked, return to review and address the blockers or confirm the latest revision. Do not edit the SQLite file to bypass review. Existing output directories are preserved; select a new output name for repeat runs.

The bundle contains `blank.step`, `blank.stl`, `input.json`, `validation.json` and `review_receipt.json`. The receipt includes the exact reviewed proposal, source drawing hash, revision/digest, answers and confirmation record. The ordinary CAD/STEP/STL checks are unchanged.

## Create a fresh interpretation session

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow interpret --drawing examples/drawings/mock_enclosure.png --preset enclosure --session outputs/mock_review/new_enclosure.sqlite
```

This only creates a proposal for review. Select a fresh session filename if one already exists. Local source inputs are limited to PNG/JPG files up to 10 MiB; this increment checks their type signatures and content hash, not full image decoding. Keep the source file in place and unchanged. A missing or changed source blocks confirmation/generation and requires a fresh interpretation session for the new drawing.

## Correct a proposal before generating

Save an editable copy of the Geometry IR:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow review --session outputs/mock_review/enclosure.sqlite --save-ir outputs/mock_review/corrected_ir.json
```

Open `corrected_ir.json` in VS Code. Change the intended numeric fields, preserving the JSON structure and the supported operations in GEOMETRY_IR.md. Save it, then submit it as a new revision:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow revise --session outputs/mock_review/enclosure.sqlite --ir outputs/mock_review/corrected_ir.json
```

The prior revision remains recorded. Every revision, including an identical resubmission, requires fresh confirmation. Invalid or incomplete corrections are saved for review with blockers and cannot be confirmed/generated. Corrections are labeled as user input, not mock evidence. Edit copies are never overwritten by `--save-ir`; choose a new filename for another copy.

## Missing-information example

A separate session is at `outputs/mock_review/missing_depth.sqlite`. It initially omitted depth. The founder has since supplied 25 mm and reported completion/model acceptance; local inspection finds a valid corrected revision 3 but no recorded confirmation/generation and no expected corrected-depth export folder. The commands below remain a walkthrough of the original scenario; review current state before submitting another correction:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow review --session outputs/mock_review/missing_depth.sqlite
```

It shows `depth_mm: null` and question `base_depth`. Both the IR validation error and unresolved question block confirmation. To resolve it using the fixture's stated 25 mm depth:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow revise --session outputs/mock_review/missing_depth.sqlite --ir examples/current_model_v2.json --answers examples/review/depth_answer.json
```

The answers file maps `base_depth` to a human-readable resolution note. It does not replace the numeric IR: both a valid corrected IR and a nonempty answer to the question are required. Changing that question's corresponding field again clears the prior answer unless a new resolution is supplied. Unknown answer IDs are rejected. After correction, review and explicitly confirm the latest revision as above. The local missing-depth session currently has no confirmation record despite reported completion; the separate enclosure session has been confirmed and accepted. PROGRESS.md records the distinction.

## Reject or revise instead of approving

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.review_workflow reject --session outputs/mock_review/enclosure.sqlite
```

Rejection revokes the current revision's permission to generate. You may submit a correction or review and explicitly confirm it later if you change your decision.

## Validation, persistence and limits

- Provider-independent `InterpretationProvider` protocol and an interpretation envelope with candidate Geometry IR, evidence, assumptions and questions. The deterministic mock is the only provider implemented.
- Uses existing version 1/version 2 IR validation, including dimensions, allowed operations, feature placement/order, IDs, floor/wall constraints and collisions. An untrusted provider cannot supply an approval field to this contract.
- SQLite records source identity, immutable revision snapshots, per-revision decisions and generation paths. A proposal digest binds confirmation to the exact reviewed contents. A database write lock prevents concurrent revisions during confirmation/export. This local prototype is not an authenticated multi-user service.
- Missing information, unresolved questions, invalid IR, changed/missing drawing, rejection, absent confirmation and stale revision/digest prevent CAD engine invocation. Revisions made during the confirmation prompt are detected and require a new review.
- CAD generation happens only inside the guarded workflow generate action. The existing direct `sketch_to_cad --input ...` engineering CLI remains available for explicit structured geometry work; it is not a drawing-interpretation approval endpoint.
- All completed exports pass the existing CAD checks, feature checks, STEP round-trip and independent STL validation before final publication. A failed build publishes no output folder, and existing exports remain untouched.
- No real OCR/vision, web upload/review UI, visual uncertainty overlays or natural-language correction parser yet. Review and correction use terminal output and Geometry IR JSON. No dependencies, credentials or paid services were added.

Run `.\.venv\Scripts\python.exe -m pytest -q` from the project directory for the full suite. Automated tests exercise confirmed export in temporary sessions using simulated reviewer actions; they do not approve the founder's prepared sessions.
