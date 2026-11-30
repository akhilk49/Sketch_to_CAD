# Sketch-to-CAD: handover to the next chat

Prepared 28 November 2026. This is a consolidated continuation record, not a verbatim transcript. Read this alongside `AGENTS.md`, the entire `PROJECT_CONTEXT.md`, and the latest entries in `PROGRESS.md`. Later verified records supersede historical checkpoints in those documents. Inspect actual files and saved sessions before claiming their current state.

## 1. Founder, vision and working relationship

- Project folder: `C:\Users\akhil\Documents\Codex\Sketch-to-CAD`.
- Founder has no programming experience, uses Windows PowerShell 5.1, has about 16 GB RAM, SolidWorks and Blender, and 20+ hours/week. Act as technical partner, engineer and patient mentor. Implement authorized work and give precise, beginner-friendly manual instructions.
- Product vision: turn drawings and ideas into editable, usable geometry while preserving designer control. Precision B-rep CAD comes first; conceptual mesh modelling remains a longer-term pathway.
- Continue the existing project. Do not restart feasibility discussions or ask for information already recorded.
- Ask before paid API usage, external sharing, deployment or consequential changes. Never expose credentials. Keep work local unless specifically authorized otherwise.

## 2. Most important current checkpoint

**The local CAD system and an experimental Gemini generation/repair workflow are implemented. Reliable drawing-only reconstruction by Gemini has NOT been demonstrated.**

The founder's latest substantive objective is: have Gemini generate and improve the mouse from its drawing, without Codex manually rebuilding the CAD or supplying engineered cross-section tables. A manually rebuilt mouse looked closer, but that is not an autonomous AI success.

The feedback loop has offline tests and browser QA. It still needs fresh, source-only live trials to establish output quality and repeatability. No new paid requests were made while implementing that loop. A proposed budget of up to three live requests (one initial plus up to two repairs), with test-only draft CAD execution, was discussed but **has not been approved**. This handover request does not authorize those calls or approval on the founder's behalf.

## 3. What we built, in sequence

1. Set up the local Python environment, CadQuery/OpenCascade engine, structured input validation, tests, and STEP/STL exports.
2. Built a solid blank: X width 100 mm, Y height 60 mm, Z depth 25 mm, R5 rounded XY profile corners. It is solid, not a hollow enclosure; R5 does not round all edges.
3. Added a centered 60 × 30 mm rectangular top recess, 3 mm deep.
4. Added four Ø4 mm through-holes, centers 10 mm from adjacent outer edges: X=±40, Y=±20 mm.
5. Generalized individual hole/recess placement and ordered feature operations; added flat-bottom blind holes.
6. Built a mock drawing-interpretation workflow with evidence, questions, corrections, SQLite revision history and exact-revision confirmation before CAD generation. Mock interpretation uses presets, not image analysis.
7. Added the local browser showcase and real Google AI Studio/Gemini image interpretation. Founder configured the key locally and reported a successful reviewed enclosure interpretation, export and drawing-matching model.
8. Created a more complex dimensioned challenge drawing and checked engineering-reference CAD.
9. Created a mouse concept drawing. Its organic shape exposed the limitations of the original rounded-block interpretation grammar.
10. Added explicit solid loft support and a separately labelled mouse section proposal. Founder chose a **solid outer body first**, not a hollow housing.
11. Added experimental Gemini CAD scripting using a restricted interpreted language and a separate resource-limited worker.
12. Diagnosed actual Gemini mouse failures. Manual dimensional corrections produced valid exports, but the founder rejected the resulting resemblance. A later manual silhouette-guided proposal looked closer.
13. Added the general Gemini feedback/repair loop using the drawing, previous script, saved CAD errors, actual model views and founder feedback. Live reconstruction reliability remains unverified.

Founder reported checking and accepting the original blank, recess, four-hole and blind-hole demonstrations. Founder also reported completing the missing-depth correction and generating a matching model; an earlier inspection did not find matching approval/export records in that particular saved session. Preserve that distinction between founder report and independently located evidence.

## 4. Architecture and supported geometry

Pipeline: source → interpretation → Geometry IR → validation and user review/confirmation → CAD engine → geometry validation → actual-model preview → approved revisions → STEP/STL exports.

| IR version | Implemented scope |
|---|---|
| v1 | Rounded rectangular solid; optional legacy centered display recess and four symmetric corner through-holes. |
| v2 | Ordered sequence of up to 32 individually positioned through-holes, blind holes and rectangular recesses; stable feature IDs; original top Z face. |
| v3 | Capped solid loft through 2–16 ordered half-ellipse XZ sections on a flat Z=0 underside; smooth or ruled interpolation. No v3 feature cuts or hollow housing. |
| v4 | Experimental reviewed CAD script with plan, expected dimensions and optional symmetry/section checks; restricted AST interpretation, not arbitrary Python execution. |

Common convention: millimetres, centered XY footprint, positive Z above the underside. Legacy field `height_mm` means **Y length**, while `depth_mm` means **Z height** for the mouse. Its overall dimensions are X=65, Y=120, Z=40 mm.

V2 cuts start at the original top Z plane and execute in array order. Reject overlapping/touching footprints; require at least 0.1 mm wall, floor and feature clearance. Blind holes have explicit depth and flat bottoms. Validate actual feature walls, openings and floors, including after STEP re-import.

V3 mouse sections are engineering design proposals, not measurements extracted by Gemini. The standard remote Gemini interpretation grammar remains v2; it does not automatically extract v3 loft stations.

V4 broadens the modelling operations through approved CadQuery constructs, splines, lofts, sweeps, revolves and booleans. It remains bounded by an explicit language/method allowlist. The LLM proposes instructions; CadQuery/OpenCascade still constructs and exports the mathematical geometry. A language model does not replace the CAD kernel by writing reliable STEP text directly.

## 5. Review, execution and validation safeguards

- SQLite preserves source identity, proposals, questions, assumptions, revisions, digests, decisions and output receipts. Generate rechecks the exact latest revision and source. Changes invalidate earlier consent; old revisions and exports remain preserved.
- Never confirm a founder session on their behalf. Automated tests use separate temporary/test sessions.
- Uploaded images and embedded text are untrusted input. Missing/conflicting dimensions must become reviewable questions or assumptions, not silent inventions.
- V4 uses an AST interpreter. Never `exec`, `eval` or compile AI-generated Python. No general imports, shell, files, networking, reflection or private attributes are exposed by the language.
- The separate worker strips secrets, uses a private temporary directory, bounded language resources, a 90-second wall timeout and one-worker lock. Windows Job Object limits fail closed: 2 GiB committed memory, 60 CPU seconds, one active process.
- This is restricted-language/process/resource isolation, **not an OS security sandbox** for arbitrary Python or a deployed multi-user service.
- V4 checks one valid solid, finite positive volume, face limits and reviewed bounds/origin within 0.05 mm. STEP volume comparison remains strict; independent STL checks cover topology/bounds/volume. Volume integration accuracy was tightened to `1e-10`; comparison tolerances were not loosened.
- Optional reviewed v4 shape checks include X symmetry and up to 16 Y-section width/height envelopes. They do not prove source-image correspondence.
- Preview and four-view sheets come from the actual exported STL. Never substitute generated imagery for model evidence.
- CAD validity, correct outer dimensions and successful STEP/STL export do **not** prove internal feature dimensions, drawing fidelity, ergonomic quality or manufacturing readiness.
- STEP transfers B-rep geometry, not guaranteed native SolidWorks feature history. STL is unitless; these exports use millimetre coordinates and require deliberate import scaling.

## 6. Mouse: exact session history and current proposal

Source: `examples/drawings/computer_mouse_concept.png`, an AI-generated concept with orthographic/isometric views, overall 65 × 120 × 40 mm dimensions and an 8 × 22 wheel annotation. It does not uniquely define the curved surfaces or hidden construction.

### Earlier session: f0e06a088edd4b00a73e16281f58cb67

The first saved live script swapped Y/Z interpretation, shortened endpoints, misused XZ plane offset direction, omitted the spline's initial point and overshot the intended envelope. A manual engineering correction was appended as revision 2 and checked separately. It remained unconfirmed at the last recorded inspection. This is **not** the session responsible for the later repeated ±35.4154 mm X error.

### Current mouse session: adc12f99e86b481e872fd16fe739771a

- Revisions 1/2 had identical code. Reported bounds: X ±35.4154 instead of ±32.5; Y approximately ±60; Z maximum 40.6444 instead of 40. Saving unchanged code did not fix it.
- Manual revision 3 corrected spline/loft geometry and passed bounds/export validation. The founder generated it, then explicitly rejected its resemblance. Do not present it as a successful drawing reconstruction.
- Manual revision 4 rebuilt the silhouette with twelve symmetric paired-ellipse sections, a rear dome/lower front, a 6 mm lower band, cosmetic button grooves and a proposed embedded 8 mm wide/22 mm diameter wheel at Y=28/Z=21. These details are disclosed engineering assumptions, not uniquely inferred dimensions.
- Checked revision 4 reference: dimensions 65.000877 × 120.000000 × 39.972128 mm; volume 170768.393880 mm³. CAD, STEP/STL and optional symmetry/five-section checks passed.
- Founder said this looks closer, then requested Gemini-owned generation/repair. At the last recorded inspection, **revision 4 was `needs_review`, `generation_allowed=False`, repair attempts 0/3, `human_assisted_history=True`**. No final visual acceptance or workflow confirmation of revision 4 is recorded.

Useful files:

- Saved review: `outputs/showcase/adc12f99e86b481e872fd16fe739771a/review.sqlite`.
- Manual revision 4 proposal: `examples/scripting/visual_proposals/mouse_silhouette_v4.json`.
- Checked reference: `outputs/mouse_visual_revision4_checked_reference/`.
- Actual-mesh review sheet: `outputs/mouse_shape_review/revision4_actual_views.png`.
- Rejected revision 3 generation: `outputs/showcase/adc12f99e86b481e872fd16fe739771a/be76c53be9c24e94a5ea41f99ead6095/`.

Reopen the current session without a new API call using `http://127.0.0.1:8768/?session=adc12f99e86b481e872fd16fe739771a` when an updated server is running there. Do not keep sending the founder to the earlier f0e06 session.

## 7. Implemented Gemini repair loop

See `AI_REPAIR_LOOP.md` and `examples/benchmarks/AI_SCRIPTING_EVALUATION.md`.

Each explicit repair request can send:

1. Original drawing.
2. Previous complete proposal/script and immutable reviewed dimensions/checks.
3. Static validation blockers and saved errors from actual confirmed CAD execution.
4. Matching current-revision actual STL top/front/side/isometric views, when a verified export exists.
5. Founder feedback describing the mismatch.

Gemini returns a **new unconfirmed revision**, not automatically executed geometry. Review, confirmation and generation are separate steps. No hidden retries, mock fallback, tolerance weakening or silent resizing. Known dimensions and required checks cannot be weakened. Source/concurrent revision changes block stale result application; older meshes cannot masquerade as current output.

Technical limit: one initial interpretation plus **three explicit repair attempts per session**, including failed/interrupted attempts. Each request needs separate consent; one request may be in flight. A stale reservation can be marked interrupted after three minutes but still counts. This limit is not authorization to spend that many requests.

SQLite audit tables include `ai_repair_attempts`, `cad_failures` and `inference_metrics`. Safe metadata includes timing, known token usage, hashes and status; never credentials/raw SDK headers. Billing cost is not inferred from missing account data.

The UI has **Ask Gemini to repair**, feedback, separate Google-request consent, request counts and human-assisted history labels. New v4 exports include `model_views.png`. A repair clears the preview until the new revision is confirmed/generated.

For an honest autonomous evaluation, start a **fresh drawing-only session**. Do not supply the manual revision 4 script, reference STEP/STL or cross-section table as a hidden target. Generic prompts do not inject mouse dimensions or a prebuilt mouse. Existing human-assisted sessions remain labelled accordingly.

## 8. Verification: what passed and what did not establish reliability

- Baseline before the loop: full suite 316 passed, including actual local CAD, exports and mouse shape-check regressions.
- Repair implementation: full suite **335 passed in 86.66 seconds**, before one final provenance test was added.
- After that change: targeted repair suite **20 passed in 12.78 seconds**.
- Final provider/prompt/repair/bounds checks: **55 passed in 32.48 seconds**. JavaScript syntax and whitespace checks passed.
- These runs overlap; do not add their counts or claim a later full-suite count that was not run.
- Browser QA used explicitly **simulated initial and repair providers**, with real local box CAD, model views, new unconfirmed revisions and the enforced 3/3 cap. This proves control flow, not Google schema acceptance, mouse quality or autonomous reconstruction reliability.
- Earlier live enclosure interpretation/export was reported successful by the founder. Live mouse scripting reached CAD but initially failed bounds; later valid manual correction was visually rejected. No successful fresh live drawing-only repair-loop trial is recorded.
- A non-fatal Starlette TestClient/httpx deprecation warning remains recorded.

## 9. Environment, startup and key handling

Local stack: Python 3.12 virtual environment, CadQuery/OpenCascade, Pydantic, pytest, FastAPI/Uvicorn, Google Gen AI SDK, SQLite and local Three.js assets. Reproducible dependency files: `pyproject.toml`, `uv.lock`, and `showcase-ui/package-lock.json`. Inspect installed versions rather than upgrading unnecessarily.

From the project folder in PowerShell, normal startup is:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Default address: `http://127.0.0.1:8765`. A separate Codex-owned updated instance was last used at **8768**, leaving the founder's 8765 process untouched. Process availability must be checked again; neither port is guaranteed to remain running across chats. To start the updated app on 8768 if free:

```powershell
.\.venv\Scripts\python.exe -m uvicorn sketch_to_cad.showcase:app --host 127.0.0.1 --port 8768
```

After backend changes, restart the appropriate server and refresh the browser. Do not terminate an unknown/founder-owned process automatically. Local host/request-token protections remain enabled; this is not a deployed service.

The Gemini key is already configured in ignored local `.env`. **Do not print/read its contents into chat, logs or browser code; do not ask the founder to paste the key.** Hidden-prompt setup is `scripts/configure_gemini.py` if needed. Model is configurable; recorded default was `gemini-3.6-flash`. Do not claim current account availability from offline tests.

Prior Google issues: status 400 schema complexity was fixed by removing nested remote `features.maxItems`; keep the 32-feature constraint locally. Do not reintroduce that remote bound. A later 504 was a provider deadline, not permission for hidden retries. Safe redacted API error reporting already exists.

Git: a first local commit (`a337858`, 30 November 2026) records the project; outputs/, .venv, node_modules and .env are ignored. No remote exists and nothing has been pushed or published. Preserve existing files and outputs.

## 10. Files to consult

| File or folder | Purpose |
|---|---|
| `AGENTS.md` | Persistent engineering rules, permissions and continuity. |
| `PROJECT_CONTEXT.md` | Original product vision and consolidated architectural decisions; its final original-start checkpoint is historical. |
| `PROGRESS.md` | Detailed chronological results, limitations, session corrections and test evidence. |
| `README.md`, `SHOWCASE.md`, `CHECKING_MODELS.md` | Setup, browser workflow and desktop checking instructions. |
| `GEOMETRY_IR.md`, `LOFTED_BODY.md` | Structured geometry and explicit loft rules. |
| `MOCK_WORKFLOW.md` | Preset/mock interpretation and confirmation workflow. |
| `AI_CAD_SCRIPTING.md`, `AI_REPAIR_LOOP.md` | Restricted scripting, failures and feedback-loop behaviour. |
| `examples/benchmarks/AI_SCRIPTING_EVALUATION.md` | Source-only live evaluation protocol, not benchmark results. |
| `sketch_to_cad/gemini_script_provider.py`, `gemini_repair.py` | Initial scripting and repair proposals. |
| `sketch_to_cad/review_workflow.py`, `showcase.py` | Revision/approval persistence and local browser API. |
| `sketch_to_cad/script_*.py`, `model_views.py` | Script schema/interpreter/worker/limits/validation and real mesh rendering. |
| `examples/drawings/challenge_02.png` | More complex supported plate drawing. Expected values in `examples/benchmarks/challenge_02_expected.json`; checked reference in `outputs/reference/challenge_02/`. |

## 11. Recommended continuation

1. Read the context documents and inspect current files/session state without exposing secrets. Check whether an updated local server is running.
2. Explain that implementation is available, while reconstruction quality/repeatability still needs live evidence.
3. If the founder wants to operate the showcase: fresh **Use mouse drawing · AI scripting** → consent/Analyze → review/confirm → Generate → compare actual views → describe mismatch → separately consent to repair → review/confirm the new revision → Generate again.
4. If asked to run trials for them, obtain an explicit paid-request budget and any test-only draft-execution authorization before making requests. Never treat it as acceptance of the founder's existing model.
5. Preserve each attempt, error, request count, timing, token data where available, actual views and founder resemblance assessment. Measure geometry/export success separately from drawing correspondence and manual effort. Repeat fresh starts before claiming reliability.
6. Do not answer a reconstruction-quality failure by quietly hand-authoring another mouse and presenting it as Gemini's work. Do not loosen tolerances, silently resize or inject the manual solution into evaluation input.

## Paste into the new chat

> Continue my existing Sketch-to-CAD project in C:\Users\akhil\Documents\Codex\Sketch-to-CAD. Read the entire PROJECT_CONTEXT.md, AGENTS.md, CHAT_HANDOVER.md and the latest PROGRESS.md, then inspect actual files before acting. I have no programming experience. The local CAD/review/export system and Gemini scripting/repair loop are implemented, but live drawing-only mouse reconstruction reliability remains unverified. My goal is Gemini generation and repair from drawings without manual CAD rebuilding. Preserve the existing workflow, confirmation gates and prior outputs. Do not treat the manually rebuilt mouse revision 4 as autonomous AI success or make paid API requests without my approval. Continue from the recorded checkpoint; do not restart the project.
