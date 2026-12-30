# Experimental AI CAD scripting

> **30 December 2026: the interface was rebuilt.** Use SHOWCASE.md for the current steps; button names
> below are from the old prototype, and the script can no longer be edited by hand in the app.

> **7 December 2026: Gemini was removed from the prototype** (founder decision). This mode now runs
> with Claude only (`claude_provider.py`); the shared prompt, schema and parser live in
> `script_prompt.py` and the repair loop in `ai_repair.py`. Gemini sessions and results described
> below are history: those sessions still open and build but cannot be AI-repaired.


**Visual review update:** founder generated revision 3 and rejected its resemblance to the source. Passing dimensions/STEP/STL did not establish drawing fidelity. A new **revision 4** is a manual, silhouette-guided engineering rebuild with paired elliptical sections, rounded planform, rear-biased dome, lower front, cosmetic button grooves and a proposed lower 8×22 wheel. It is not an autonomous Gemini reconstruction, exact surface match or accepted result. Actual CAD view sheet: `outputs/mouse_shape_review/revision4_actual_views.png`. Reference exports: `outputs/mouse_visual_revision4_checked_reference/`. Fresh updated showcase is running on loopback port **8768**, with [revision 4 review here](http://127.0.0.1:8768/?session=adc12f99e86b481e872fd16fe739771a). Revision 4 remains unconfirmed. The earlier revision 3 repair below is historical and was visually rejected.

Optional v4 `shape_checks` can require X symmetry and up to 16 section envelope checks. Symmetry verifies one-sided mirror-difference volume <=1e-5 relative; section bounds use 0.1 mm tolerance. They run inside the bounded worker and again on STEP re-import, and are included in the reviewed digest. This proposal passes X symmetry and five specified sections. The rejected revision 3 fails symmetry despite passing generic bounds. These checks still do not prove resemblance to an image. Default/older v4 inputs remain compatible without shape_checks. The browser now labels exports as valid geometry requiring shape review, rather than implying that generic validation establishes appearance.

Revision 4 replaces outdated wheel/profile assumptions while retaining them in history, so the user is not asked to accept conflicting old/new designs. New assumptions include all twelve proposed section values in the plan, 6 mm lower band, 0.6 mm wide/0.5 mm deep cosmetic grooves and the proposed wheel interpretation (8 mm axial width, 22 mm diameter, center Y=28/Z=21; visible length depends on embedding). Interior remains solid. Overall measured dimensions 65.000877 × 120.000000 × 39.972128 mm, volume 170768.393880 mm³. CAD/STEP/STL and all 316 tests passed; visual acceptance is pending. No new Gemini request was made.

**Latest mouse repair:** the repeated ±35.4154 mm X-bounds error belongs to session `adc12f99e86b481e872fd16fe739771a`, not the earlier session below. Its **revision 3** now contains a tested engineering correction retaining its proposed wheel. Restart the showcase, then open [this corrected review](http://127.0.0.1:8765/?session=adc12f99e86b481e872fd16fe739771a). Review the plan and new correction assumption, confirm, then Generate CAD. No new Analyze/API call is needed. It remains unconfirmed; do not approve on the founder's behalf.

Reference STEP/STL are in `outputs/mouse_wheel_script_correction_reference/`; these are direct engineering checks, not a confirmed founder export. Dimensions 65.000025 × 120.000000 × 40.005690 mm, volume 181864.913109 mm³. The repair adds vertical spline end tangents, changes Y=-10 section height 39.5→39.44, and Y=10 width 64→62 / height 39.8→38 mm. It retains the existing assumed wheel (8 mm wide, 14 mm diameter, at Y=21/Z=31); that wheel interpretation is not verified against the drawing's 8×22 annotation.

The current session's revisions 1 and 2 had identical code, so saving alone did not repair it. The UI now disables Save until edits occur, shows a reopen link with active session/revision and includes that identity in errors. Script volume calculation now requests integration accuracy 1e-10 because the kernel's default produced inconsistent volumes on successive STEP representations of this curved wheel union. The 0.05 mm envelope tolerance and 1e-8 relative STEP comparison remain unchanged. Full suite: 306 passed; no additional Gemini calls.

This is a separate mode alongside the existing structured Geometry IR workflow. Gemini receives the drawing and proposes a human-readable modelling plan, expected overall dimensions, a restricted CadQuery script, evidence, assumptions and questions. It can combine splines, lofts, sweeps, revolves, fillets, booleans and other approved CAD calls instead of choosing a predefined part template. It is still an experimental, bounded language; arbitrary Python and arbitrary accurate reconstruction are not supported.

The first target is the mouse drawing and the founder's selected **solid outer body**. Its incompletely specified curvature must appear as proposed design choices. Wheel/button/mounting details omitted or simplified must be explicitly listed for review. The model is not automatically a hollow, manufacturable mouse housing.

## Try the mouse

1. In the PowerShell window running the showcase, press **Ctrl+C**. Restart:

   ```powershell
   .\.venv\Scripts\python.exe -m sketch_to_cad.showcase
   ```

2. Refresh [the local showcase](http://127.0.0.1:8765). Click **Use mouse drawing · AI scripting**. This loads the existing mouse concept image and selects **Gemini · experimental CAD scripting**. Loading it makes no API call.
3. Tick the Google request consent box and click **Analyze drawing**. This sends the image to Google for one potentially billable request. Standard Gemini mode remains the original default. No automatic retries or hidden mock fallback occur.
4. Review the modelling plan, overall X/Y/Z dimensions, evidence, proposed curvature, assumptions and omissions. Expand **Review / edit CAD script** to inspect the exact source. You do not need to write it yourself. A script can pass syntax checks and still fail to build, or build geometry that does not match the drawing.
5. If correcting dimensions, also correct the matching numeric values in the script. Dimensions are independent validation requirements, not automatic substitutions into the script. Corrections through the script editor or Advanced Geometry IR must be saved as a new revision. Resolve all missing information and questions first.
6. Tick the review checkbox, click **Confirm interpretation**, then **Generate CAD**. No script executes during interpretation, review or confirmation. Execution starts only on Generate after the exact revision/digest, source hash and assumption acceptance are checked.
7. Inspect the actual exported STL preview and download STEP/STL/report. Geometry errors publish no export bundle. A failed script can be corrected, saved, reviewed and confirmed again. A new Analyze request makes another potentially billable request and requires explicit consent; there is no automatic LLM repair loop.

The earlier **Review mouse loft proposal** button remains an engineering proposal without an API call. It is distinct from Gemini scripting. Existing projects and exports are preserved.

## Execution boundary

Scripts are parsed into Python AST and **interpreted by trusted code, never passed to `exec`, `eval` or `compile`**. This is a restricted CAD language, not arbitrary Python with a denylist. Only exact CAD constructors and type-specific method names are callable. No general imports, file/network/shell APIs, reflection, private attributes, function/class definitions, callbacks or dynamically retrieved callables are exposed. Optional `import cadquery as cq` and `import math` are syntax markers; trusted code resolves their namespaces explicitly.

Scripts may keep a drawing's own datum: the reviewed optional `center_x_mm` / `center_y_mm` give the centre of the overall bounding box (default 0 = centred), and bounds, section and symmetry checks use it. Keyword arguments are checked against the real CadQuery signatures before review, so a guessed name such as `center=` for `makeEllipse` becomes a blocker listing the valid names instead of failing after Generate. The prompt includes the exact parameter names for every allowed call. Supported language: simple assignments, numeric arithmetic (+ − × ÷), list/tuple literals, integer indexing, bounded for loops, list append, limited math functions and approved CAD constructors/methods. The exact allowlists are in `script_language.py`. Output is one shape assigned to `result`.

Limits: 32 KB source, 4096 AST nodes, 256 items per collection, 1024 function/CAD calls, 50000 interpreter steps (raised from 256/10000 on 2 Dec 2026 by founder decision after a legitimate table-driven script needed ~10800 steps and its exact-arc version ~541 calls; the worker's Job Object time/memory limits are unchanged), finite numbers within ±10000. Reviewed overall dimensions are bounded to 1000 mm. Scripts run in a fresh process with Python isolated mode, a private temporary working directory and an environment allowlist that omits API keys and user application variables. Standard output/error are suppressed. A backend lock permits one script worker at a time.

On Windows the worker establishes a Job Object **before importing CAD or interpreting the script**, with 2 GiB committed process memory, 60 seconds process CPU time and one active process. Failure to establish limits refuses execution. The parent enforces a 90-second wall timeout and kills/waits for a timed-out worker. Unix workers use resource limits (3 GiB address space, 60 CPU seconds, 100 MiB file size); that path has not been verified on this Windows project. Exports are limited to 100 MiB per file after execution. Temporary output is cleaned up on failure. Python isolated mode and environment stripping also reduce accidental dependency on the user's shell configuration.

**This is process/resource isolation plus a restricted interpreter, not an OS filesystem/network security sandbox.** The worker runs under the user's account and trusted native CAD libraries execute with that account's privileges. The interpreter exposes no file/network functions, but native-library vulnerabilities are outside this boundary. Do not extend it to unrestricted generated Python or deploy it for untrusted multi-user execution; use a hardened OS/container/VM boundary for that scope. No Docker, system permission changes, firewall rules or third-party sandbox installs were introduced.

Windows resource-limit semantics follow Microsoft's [Job Objects documentation](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects). Gemini's structured JSON transport follows Google's [structured output guidance](https://blog.google/innovation-and-ai/technology/developers-tools/gemini-api-structured-outputs/).

## Validation and review records

Version 4 `cad_script` inputs contain `width_mm` (X), `height_mm` (Y length), `depth_mm` (Z height), `plan` and `code`, with mm units and XY-centered, positive-Z coordinates. Strict schema validation blocks missing dimensions, extra fields and unsupported syntax. The existing SQLite workflow hashes the entire interpretation, including source code, plan, assumptions and dimensions. Every saved edit invalidates consent. The browser also blocks generation for unsaved changes. A worker error never silently changes a script or approved revision.

Trusted geometry checks require one valid CAD solid, positive finite bounded volume, at most 5000 faces and actual bounds matching the reviewed dimensions/origin within 0.05 mm. The worker's original CAD is compared to STEP re-import; another STEP export/import checks stability. Independent STL checks require closed consistently oriented manifold edges, nondegenerate triangles, bounds within 0.03 mm of CAD and volume within 0.1% of CAD.

These generic checks **do not independently verify every internal feature, spline control point, plan statement, wall thickness, ergonomic property or correspondence with the drawing**. Those require designer inspection or additional task-specific checks. `analytic_volume_mm3` is null. Reports state this limitation explicitly.

Exports include `blank.step`, `blank.stl`, `input.json`, `model.cadscript`, `validation.json` and, for confirmed workflow exports, `review_receipt.json`. The receipt retains the exact reviewed code and source identity. The script file is source for our restricted interpreter, not something to execute as unrestricted Python. STEP preserves B-rep geometry, not a native SolidWorks feature tree.

## Verified checkpoint

No live Gemini request was made while implementing this mode. Fake-client tests verify image request construction, separate response schema, consent and safe errors; they do not prove Google's acceptance of this new schema or its modelling quality.

An explicitly authored engineering fixture in `examples/scripting/mouse_reference_v4.json` exercised the real worker and exported `outputs/script_mouse_reference/`. This reproduces the earlier proposed mouse shape; it is **not Gemini-generated from pixels**. Its CAD volume is 150387.811100 mm³. Simulated browser QA used separate sessions under `outputs/script_ui_qa/`, verified the actual mesh preview and fresh-consent requirement after script edits, then stopped its temporary server. The founder's server and sessions were not replaced or approved.

Regression suite: 291 passed on Windows, including 49 new scripting tests and all 242 existing tests. One existing non-fatal TestClient/httpx deprecation warning remains. Live Gemini mouse generation and founder SolidWorks/Blender acceptance remain pending.

## Follow-up: saved mouse bounds failure

The founder's first saved Gemini script response reached the worker but failed bounds validation. Its internal fields were X width 65, Y length 40 and Z height 120, while its code attempted a 120-long, 40-high body. The first/last stations at ±59.8 also shortened the body to 119.6 mm. Missing `includeCurrent=True` omitted the spline's left starting point; XZ workplane offsets run along -Y; smooth interpolation overshot the stated envelope. Measured original ranges were X [-32.7834,32.8226], Y [-59.8,59.8], Z [approximately 0,40.1652]. Validation correctly rejected it.

The scripting prompt and JSON field descriptions now explicitly map `height_mm` to Y length and `depth_mm` to Z height, explain XZ origin placement, spline inclusion and envelope overshoot. Geometry rejection messages show actual/expected X/Y/Z ranges. This does not automatically correct or resize future models, and does not guarantee an LLM will follow the instructions. The actual saved script is a regression fixture under `examples/scripting/regressions/`.

A proposed smooth engineering correction uses end stations ±60, explicit Y origins, the complete spline with vertical end tangents, a 39.8 mm crown section and a 62 mm shoulder width. Those two section changes are explicit design proposals to control overshoot, not measurements read from the image. Its reference exports in `outputs/mouse_script_correction_reference/` passed CAD/STEP/STL checks at 65.001760 × 120.000000 × 40.006967 mm; volume 158238.944565 mm³. Tolerances and isolation were preserved. These reference exports are direct engineering validation, not a confirmed founder workflow export.

The founder session `f0e06a088edd4b00a73e16281f58cb67` now has a proposed revision 2 with corrected plan/summary and an additional correction assumption. Revision 1 and its earlier confirmation remain unchanged in history. Revision 2 is **unconfirmed**, has no blockers and has not been generated through the founder workflow. After restarting the server, open:

[Review the corrected proposal](http://127.0.0.1:8765/?session=f0e06a088edd4b00a73e16281f58cb67)

Review the changed section values and plan, tick acceptance, Confirm interpretation, then Generate CAD. Do not Analyze again for this correction: no new API request is needed. Saved session links now survive browser refresh/server restart by reloading the SQLite review and drawing; no generation or API call occurs on restoration. Earlier exports are not automatically restored into the preview.

Updated regression result: **303 passed in 50.00 seconds**, plus successful offline browser session restoration/refresh with generation disabled for an unconfirmed revision. No additional Gemini request was made for this diagnosis or correction. The founder's saved response demonstrates transport/schema use but its rejected geometry is not successful drawing reconstruction or accepted CAD.

## Smooth product shapes (7 December 2026)

Founder asked to work on freeform shapes after a Claude session on an earbud tutorial sheet
(`f9fd1cc2`) produced a banded vase-on-a-stick. Diagnosis from that session: the upload was
531 × 376 px, the sheet does not define the head's 3D form (Claude asked for the head depth and
the 65° rotation and got no answers), revision 3 failed the size check because its own section
table reached X 7.4 against a 6.65 half-width (station centre 1.0 + semi-axis 6.4), and the
repair wrongly blamed smooth-loft overshoot and switched to a ruled loft, which made the bands.

Measured (local, no AI request):
- A smooth loft through 5-13 evenly spaced exact ellipses with one widest section stays within
  0.02 mm of the sections' own extents; about 0.04 mm when the sections are tilted.
- Two EQUAL neighbouring widest sections bulge about 0.1 mm beyond them (challenge 10: b 7.8 at
  two stations, real Y 7.905). A flat cut through the body sets the extreme where it cuts.
- `cq.Solid.makeSphere(r)` is only the upper hemisphere unless `angleDegrees1=-90`.
- A pocket whose cutter starts exactly on a curved surface leaves an STL that no mesh setting can
  close; a cutter starting 0.5 mm outside meshes cleanly.
- A sphere tip leaves one zero-area pole triangle; on a ~43 mm part a 0.01 mm mesh tolerance loses
  0.13 % of the volume (the STL check allows 0.1 %).

Changes:
- Prompt: new SMOOTH PRODUCT SHAPES block (smooth lofts through exact sections, never ruled just
  to pass the size check, check each section's extent first, one widest section, tilted-section
  recipe with extent formula, spheroid extents, joining a head to a stem, full-sphere tips,
  cutters start 0.5 mm outside). The size-check error now says to recompute section extents first.
- Worker: STL mesh tolerance is 0.01 mm, finer for small parts (1e-4 × bounding-box diagonal,
  min 0.001 mm; never coarser), and exactly collapsed triangles are removed under the same rule the
  profile engine already uses. All STL checks are unchanged. The report records both.
- Challenge 10 (`scripts/create_challenge_10.py`): a generic earbud, fully defined by a head
  section table along a 55° axis, stem, speaker face, mesh recess and sensor window. Reference:
  one valid solid, no self-intersection, STEP round trip, nine feature probes; volume
  2,535.012 mm³ is CAD-derived (smooth lofts have no analytic volume).
- Tests: the tilted recipe runs in the restricted language and its extent formula holds; an earbud
  with a sphere tip and pocket exports through the real worker with a closed mesh; the size-check
  message. No AI request was made; whether Claude now builds smoother shapes is not yet measured.

Live result (founder approved "Yes, run it", 7 Dec 2026): one Claude Opus 5.5 request on
challenge_10.png, no repair (12,809 input / 6,097 output tokens, 55 s). The script built first
time in the limited worker and matched the reference exactly: size error 0 on every axis, volume
ratio 1.000, IoU 1.0000. It used the new guidance: a smooth loft of tilted exact ellipses, a
full-sphere tip (angleDegrees1=-90), and cutters that start outside the surface; its plan even
predicted the 0.1 mm bulge from the two equal widest sections. One question (flat recess floor),
already answered by the drawing. Small wording slip in its plan ("datum at the stem tip"); the code
keeps the drawing's datum. This is a fully defined drawing: it shows the smooth-shape pipeline works
when the 3D form is specified, not that Claude can infer an undefined freeform shape. Output:
`outputs/challenge_runs/challenge_10_v1/`.

**Challenge 10 REV B (same day).** The founder rejected REV A as not resembling their earbud sheet:
REV A was our own tilted-egg design, not taken from the sheet. REV B traces the sheet's main
(speaker-side) view: 13 × 18 head, 8 × 5 stem centred 9 right of the head, 21 below the head,
straight outer stem side 25, a smooth swept loft from the head's outer edge into the stem, a flat
65° speaker face with an oval mesh pocket and a vent, and a stem side strip (depths estimated; shell,
mesh holes, rear slot and bottom grille omitted). The REV A live result above does not apply to
REV B, which has not yet been run with Claude.

REV B live result: after one network failure, Claude (12,809 / 15,481 tokens) rebuilt REV B faithfully.
Its export was first refused by the worker-vs-STEP volume check (1.09e-8 relative against 1e-8; the
hand-built reference shows the same 1.27e-8). Founder approved 1e-6 for that first STEP save only.
Re-exported with no new request: all checks pass; size error 0, volume ratio 1.00006, IoU 0.99994.

## Checks and prompt after the 50-drawing test (24 December 2026)

- A `shape_checks` section compares the slice's own X width and Z height (0.1 mm). It no longer requires the slice to be centred on the part; `symmetry_x` still pins the position when the part is symmetric.
- Repeated review IDs in a reply are renamed, and echoed copies of the app's three standard notes are dropped, so a paid reply is not lost for that.
- The overall size includes everything that sticks out.
- 3D sketches use the drafting frame (left visible side = front, -Y; right visible side = +X). Only unlabelled flat views with an obvious forward end put it at +Y. Mirroring is named as always wrong.
