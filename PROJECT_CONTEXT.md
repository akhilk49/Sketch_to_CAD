# Sketch-to-CAD — project context and conversation handover

## Where the build stands — 28 December 2026 (paused)

**Paused by the founder on 28 December 2026** to work on something else. Nothing is half-finished: all work is committed on the local branch `rough-sketch-fidelity` (`eec7a8f` plus this document), 514 of 514 tests pass, and nothing has been pushed online. This section is the current truth. Everything below it is the original vision and older history; where they disagree, this section and AGENTS.md win.

**Update, 30 December 2026:** the app got a new project-based interface and its prototype features were removed (SHOWCASE.md, AGENTS.md). That work and **Build in SolidWorks** are committed together on the local branch `rough-sketch-fidelity`; nothing is pushed.

### What works today
- **Local web app** (`python -m sketch_to_cad.showcase`, `http://127.0.0.1:8765`): upload a drawing, Claude describes the part and asks questions, the user answers, Claude writes a CAD script, the user reviews and confirms, the app builds real CAD, shows the actual model and exports STEP/STL. Claude (`claude-opus-5-5`) is the only AI provider; Gemini was removed on 7 December 2026.
- **Repairs**, at most three per session: Claude sees the drawing, its script, the error and the built model. It may change values it proposed itself, and the user accepts each change. Sizes from the drawing or typed by the user stay locked.
- **"Send answers to Claude"**: review answers go back to Claude as one paid repair. Saving an answer alone does not change the model.
- **Safety**: AI scripts run only in the restricted interpreter and a resource-limited worker, after confirmation of the exact revision.
- **CAD in a Claude chat** (local MCP server, MCP_SERVER.md): builds drafts without the API; only drafts accepted in the web app count as results. Tool building on this is paused.
- **Build in SolidWorks** (28 December 2026, SOLIDWORKS_BUILD.md): with the API key, Claude rebuilds a generated model in the open SolidWorks as an editable part; the app measures it against the confirmed model. First paid build (28 December 2026, bracket): matched, $0.33, 94 seconds. One build only; smooth shapes untested.
- **Also available**: sizes scaled from a sketch, outline score against the drawing, section views, camera fitting for perspective sketches.

### How good it is
Overlap with the true part, where 1.000 is identical. Drawings were made by AI agents and run once each, so treat these as indications.

| Test | Result |
|---|---|
| 50 drawings, first build (24 December) | 38 built, 17 exact. Of those built, clean drawings averaged 0.991, hand sketches 0.883, 3D sketches 0.715 |
| Same 50 after repairs | 40 built, 26 exact. A best case: the feedback was written knowing the true part |
| 10 weak drawings after the fixes, first build | 10 built, average 0.972 (before: 8 built, 0.657) |
| Real repairs under the new rule (28 December) | c09 and c10 both exact |
| Reference library in chats (20 chats) | No improvement: 0.621 with it, 0.716 without. Stays off; do not grow it |

Details: `experiments/workflow50/REPORT.md`.

### Open problems
1. **Smooth shapes** (handles, grips, earbuds) are the weakest type and the main goal. Some are refused for being hundredths of a millimetre too big or by the STEP save check. Changing those limits needs a founder decision.
2. **c06 junction box**: the repaired model is refused because its mesh is not closed, probably because the screw posts only just touch the wall.
3. **"Send answers to Claude"** has been tried only with a simulated reply.
4. **Not measured**: whether drawings that were already good stay good with the new prompts, run-to-run variation, real designer sketches with the new prompts, and SolidWorks/Blender inspection of recent exports.

### Next steps when work resumes
1. Decide the size limit for smooth shapes, then work on smooth shapes.
2. Fix the open-mesh case (c06).
3. Rerun all 50 drawings for a full before/after comparison, about $20 to $25 (ask first).
4. Test with real designer sketches and real users.

### Practical facts for resuming
- Read AGENTS.md (rules and decisions), then the last sections of PROGRESS.md (detailed log).
- The Claude key is in the ignored `.env` file and worked on 28 December 2026. Replace it with `scripts/configure_claude.py`. The app checks it for free before each repair.
- Every web-app Claude request is billed, about $0.14 to $0.20 each. Ask before any paid run.
- One CAD worker per computer: run CAD tests one after another. Use `pytest tests`; the full suite takes about 6 minutes.
- Test sessions belong in `outputs/workflow50`, never in `outputs/showcase`, which holds the founder's own sessions.

---

# Original handover and older history

Status: 26 November 2026. This is a consolidated handover, not a verbatim transcript. Treat proposed decisions as revisable, and distinguish actual implementation from aspirations.

Implementation update, 27 November 2026: Codex has since built the local CAD engine, versioned Geometry IR/features, review/confirmation workflow and a local browser showcase with a Google AI Studio/Gemini adapter requested by the founder. See PROGRESS.md, AGENTS.md and SHOWCASE.md for current verified state and limits. The handover's initial checkpoint below is historical. After key setup and explicit diagnostic authorization, a real Gemini sample request returned a structured interpretation following a response-schema complexity fix; this does not prove general drawing accuracy or CAD fidelity without review.

Further update, 27 November 2026: explicit lofted solid bodies are implemented as Geometry IR v3. Founder selected a solid mouse outer-body prototype. Eight proposed half-ellipse sections define a 65 × 120 × 40 mm body; this is engineering authoring, not an inferred unique mouse surface. Reference STEP/STL exports and 242 passing tests are recorded in PROGRESS.md; desktop acceptance remains pending. The showcase offers a separately labeled, confirmation-gated mouse loft proposal without AI calls. See LOFTED_BODY.md. Hollowing, wheel/button geometry and v3 feature cuts are future work.

Experimental scripting update, 27 November 2026: founder authorized Gemini-generated CAD scripts to broaden the modelling scope. A separate v4 `cad_script` mode now proposes plan/source/dimensions/assumptions for explicit review. A restricted AST interpreter in a separate worker with resource limits executes confirmed scripts; arbitrary Python is never exec'd, and this is not an OS security sandbox. See AI_CAD_SCRIPTING.md. All 291 tests pass; real reference-script STEP/STL and simulated browser QA passed. No live Gemini scripting request or founder acceptance of its output has yet occurred. The original structured workflow remains the default.

Scripting follow-up, 27 November 2026: founder tested the mouse with Gemini; a saved live response reached the CAD worker but was correctly rejected for swapped Y/Z fields and spline envelope errors. Diagnosed offline with no further API request. Improved errors/prompt, added saved-review restoration and regression tests (303 passed). A proposed corrected smooth mouse, including disclosed crown/shoulder section changes, passed engineering-reference STEP/STL checks. Founder session revision 2 remains unconfirmed and awaits review/confirmation before workflow generation. See the saved-session link and exact state in PROGRESS.md/AI_CAD_SCRIPTING.md. No successful founder-accepted AI mouse reconstruction is claimed.

Latest scripting repair: the subsequent repeated ±35.4154 mm X error was in another Gemini session, adc12f99e86b481e872fd16fe739771a. That session's unchanged saves did not repair it. Its own smooth mouse-with-wheel now has a tested proposed revision 3, still unconfirmed, with explicit profile changes. Tighter numerical volume integration resolved unstable STEP volume measurements without relaxing comparisons. Actual reference STEP/STL passed; full suite 306 passed. See the latest PROGRESS.md entry and AI_CAD_SCRIPTING.md for the correct session link; do not keep directing the founder to the earlier session. No extra Gemini call or founder desktop acceptance is claimed.

Visual checkpoint supersedes that repair: founder generated revision 3 but rejected its resemblance. Revision 4 is now a manually authored silhouette-guided approximation with symmetric paired-ellipse profiles, a lower front/rear dome, cosmetic button seams and proposed 8×22 embedded wheel. Actual mesh view sheet and checked reference STEP/STL exist; optional reviewed symmetry/section checks catch defects generic dimensions missed. All 316 tests pass, but user visual acceptance remains pending and no autonomous Gemini reconstruction success is claimed. Fresh local showcase runs on port 8768 for revision 4 review; see PROGRESS.md. No extra Gemini request was made.

Objective at the end of November 2026: founder considers the manual rebuild closer but wants Gemini-owned generation and repair, without manual CAD/profile rebuilding. The general feedback loop is now implemented: source drawing + previous script + confirmed CAD errors/actual model views → Gemini repair proposal → fresh user review/confirmation → isolated CAD. It has an explicit three-repair request cap, audit/metrics, immutable requirements, stale-state guards and human-history provenance. See AI_REPAIR_LOOP.md and the source-only evaluation protocol. Offline regression/browser tests pass; live Gemini output quality and repeatability are still unproven. No new paid requests have been made or approved for this loop at implementation. Preserve the manual revision 4 as an engineering reference, not an autonomous success.

## Founder and working relationship
The user is developing an AI product design and CAD platform. They use Windows, have 16 GB RAM, access to Blender and SolidWorks, no coding experience, and can dedicate 20+ hours per week. They have already tested LLM-based drawing interpretation/CAD generation and explicitly want to move on to prototyping in a new Codex project. Their test inputs, outputs and measured accuracy have not been supplied. Do not restart the theoretical feasibility exercise or require them to learn programming before building. Act as a technical partner and patient programming mentor. Implement and test directly where permissions permit; explain manual actions with exact clicks, copyable commands, expected outputs, and troubleshooting. Founder controls product and design decisions. Ask before paid API usage, publishing, deployment, or consequential changes. Do not claim work has run unless verified.

## Product vision and philosophy
Working name: Sketch-to-CAD (final branding undecided). Mission: “From imagination to geometry. From drawing to design.” Bridge visual ideation and usable, editable 3D geometry. Not merely an image-to-3D generator: an intelligent, collaborative design and engineering platform that removes repetitive modelling barriers while preserving designer control. Support both technical and conceptual inputs, both precision CAD and creative mesh outputs, and eventually a broad audience. Initial audience: product/industrial designers and engineering students; later mechanical engineers, makers, design studios, educators, architects where appropriate, and enterprises.

Problems: translating sketches into CAD requires time and skills; technical drawings can be tedious to reconstruct; conceptual sketches often lack dimensions; visually plausible AI meshes may be unsuitable for engineering; existing CAD workflows remain valuable and should be complemented, not displaced.

## End-to-end product workflow
Upload JPG/PNG/WEBP/PDF and multiple views (initially JPG/PNG). Identify views, projection convention, scale, dimensions, profiles, circles/arcs, symmetry, features, components, and inconsistencies. Present an editable interpretation with evidence, missing information and assumptions; ask focused questions instead of silently inventing geometry. Convert confirmed interpretation into structured geometry operations, build actual CAD, validate solids and dimensions, show an interactive preview, support conversational modifications with user approval, preserve revisions, and export. Later compare projected front/top/side views to input. Example instructions: increase width to 100 mm, add 3 mm fillet, make symmetric, create a recessed display, generate softer-corner variant. Material/appearance changes are distinct from geometry.

Two pathways: (1) precision CAD using parametric operations and mathematical boundary representation (B-rep), (2) conceptual modelling using silhouette/proportion interpretation, mesh/surface reconstruction and Blender. Freehand sketches are ambiguous; there may be no unique 3D solution. Advanced organic surfaces, assemblies, native integrations and manufacturing checks are future work, not existing capabilities.

## Prototype scope
Version 0.1 target: local web app, one or multiple clear dimensioned orthographic drawings, AI interpretation and user corrections, valid single-part CAD generation, interactive 3D preview of actual generated model, simple natural-language dimensional editing, STEP/STL exports. Start with rectangular blocks, rounded rectangular profiles, cylinders, basic extrusions, circular through/blind holes, recesses, basic fillets/chamfers. Add revolves and other operations incrementally. Defer complex organic geometry, arbitrary multi-view reconstruction, assemblies, native SolidWorks feature trees and general mesh generation. Keep long-term scope intact but avoid expanding MVP until validated.

## Proposed architecture
- Frontend: Next.js, React, TypeScript, Three.js or React Three Fiber. Browser displays tessellated CAD geometry, not a fabricated preview.
- Backend: Python, FastAPI, Pydantic, pytest; verify compatible versions from current official docs. Windows-friendly isolated environment and Git.
- Precision geometry: CadQuery + OpenCascade. STEP and STL initially; later IGES, OBJ, GLB/glTF and Blender workflows. STEP transfers B-rep geometry but does not automatically preserve native SolidWorks feature history. Internal parameter editing is not the same as native feature-tree export. Blender uses mesh formats or a suitable conversion/add-on.
- AI (historical; Claude is now the only provider, see the top section): for the November showcase, the founder requested Google AI Studio/Gemini on 27 November 2026. The local adapter uses a provider-independent interface and configurable model IDs, preserving mock tests. Earlier OpenAI/Anthropic provider plans remain future options. No model training initially. Do not rely on previously mentioned model names; verify current API model availability when integrating. General-purpose vision APIs help interpret drawings and formulate structured operations, with spatial/OCR errors possible; they do not directly reconstruct arbitrary accurate CAD. A second model may flag disagreements but agreement is not proof of accuracy.
- Optional OpenCV, OCR, line/contour detection, view alignment as evidence and validation require. Use deterministic checks where possible.
- Local file storage and optional SQLite first; PostgreSQL, object storage and isolated processing workers later when justified. No Docker/cloud infrastructure unless necessary. External API can handle vision inference without local dedicated AI GPU.

Pipeline: upload → preprocessing → AI interpretation → Geometry IR → schema validation and user confirmation → CAD engine → geometry validation → preview → approved refinement → export. Future loop: project generated model into source views, align scales/coordinates, compare outlines and features, retry within limits or request clarification.

## Core architectural decision: Geometry IR
AI outputs structured, validated data rather than arbitrary executable Python. Define units, coordinate conventions, base geometry, dimensions, profiles, operations, feature locations/dimensions/relationships, assumptions and missing fields. Keep IR independent of AI and frontend. Restrict operations to an explicit allowlist; validate types, dimensions, operation ordering, geometry constraints, supported features, and resource limits. Use stable feature identifiers where feasible; preserve approved versions. Reject unsupported or invalid instructions rather than silently producing a different model. The engine constructs actual mathematical geometry. Avoid executing arbitrary AI-generated code automatically. User-uploaded images and embedded text are untrusted input. Backend-only secrets, environment variables, example config, gitignore, upload restrictions, confidential drawings, and no external sharing without permission.

## First engineering milestone (no AI key or UI required)
Create a rounded rectangular solid representing an electronics enclosure blank: width 100 mm, height 60 mm, depth 25 mm, front-profile corner radius 5 mm. For clarity define X as width, Y as height, Z as extrusion depth, and document axes. This is solid, not hollow; corner radius refers to the rounded front profile, not an all-edge fillet. Build from validated structured input, generate actual solid, check one valid solid and bounding dimensions, export STEP/STL, re-import STEP and validate, allow input changes and regenerate. Add deterministic tests including invalid inputs, volume as appropriate, dimensions, and export. Save outputs in an organized directory. Guide founder to open STEP in SolidWorks and STL in Blender, verify units/scale (STL is unitless). Do not assume either desktop application has been tested until actually verified. Follow-on demonstration: change depth to 20 mm; add a display recess or circular hole after specifying its dimensions, placement and depth. Missing feature dimensions require confirmation.

## Development plan
0. Inspect actual folder, OS, installed tools, Python/CadQuery compatibility and Git status. Establish environment, minimal documentation, and reproducible commands. VS Code installation was previously suggested, but completion not confirmed. Do not require API credentials now.
1. Local geometry engine: IR, validation, first solid, STEP/STL, tests and verified outputs.
2. Feature system: primitives, holes/recesses, fillets/chamfers, sequential operations, meaningful errors.
3. AI interpretation: provider interface, mock provider, vision API with structured outputs, uncertainty and missing-info fields. Verify current documentation and costs; use environment variables for secrets.
4. End-to-end drawing-to-CAD: connect interpretation, user confirmation, engine and downloadable files; handle errors.
5. Local web application: upload, review/correct dimensions, real interactive viewport, exports.
6. Collaborative editing: structured natural-language changes, approval, undo and revision history, preserve last valid model.
7. Benchmark and validation: representative drawings with ground-truth CAD, dimensions, feature accuracy, successful reconstruction/export, amount of human correction, latency/cost, projection comparison, failure cases. No fabricated benchmarks.
8. Expand: conceptual sketch pipeline, organic meshes and surfaces, Blender integrations, broader features, assemblies and native CAD integrations. Later private beta, security review, hosting, accounts, billing, launch.

Earlier indicative estimates: first local CAD model 1–3 days, first AI reconstruction 2–4 weeks, local website 2–3 months, collaborative MVP 3–6 months, narrow commercial product 6–12 months, broad platform 1–3+ years or a team. These are unvalidated planning estimates, not promises. An earlier 8-week plan was an optimistic outline. Prioritize measured milestone results rather than dates. Free/open-source tools are preferred, subject to license terms; API calls and eventual hosting incur variable costs. No paid infrastructure needed for first milestone.

## Interface and visual direction
Professional industrial design/engineering workspace, not a generic chatbot. Graphite #17191E, charcoal #242832, slate #697386, violet #8668F5, ice white #E9ECF4. Left: source drawings, components, feature tree. Center: actual 3D viewport with orbit/pan/zoom, orthographic/perspective and solid/wireframe as supported. Right: AI assistant, properties, assumptions, corrections, approve/reject. Bottom: revision history. Dashboard: projects and upload; drawing analysis: detected views/dimensions and uncertainty; export center: formats and units; project history and comparisons. Prioritize working geometry before polish. Label conceptual mockups and distinguish them from implemented software.

## Reliability and commercial direction
Hardest problem is arbitrary reconstruction, especially hidden features, missing dimensions, conflicting views, projection conventions, distorted scans, organic curvature and assemblies. Human confirmation, dimension validation, schema constraints, solid topology checks, STEP round-trip, projection comparisons and test fixtures are central. Geometry valid does not imply faithful or manufacturing-ready. Do not claim universal accuracy. Competitive differentiation is a unified technical/conceptual workflow, dimension-controlled editable geometry, human-controlled conversation, validation and interoperability; do not claim uniqueness without research. Existing CAD and AI tools are complementary or competitors. Earlier presentation plan was 25–30 slides covering vision/problem/solution, capabilities, users, two pathways, architecture, UI, differentiation, MVP/demo, validation, business model and long-term vision. Closing theme: every great product begins as an idea; AI should give designers freedom to create.

Potential SaaS pricing hypotheses (not validated): Free, Creator $15/month, Professional $35/month, Studio $79/month, Enterprise custom. Potential education licensing, studio plans, API access and CAD integrations. Acquisition through design schools, CAD communities and studios. No real customers, partnerships, market-size figures or proven results supplied. Initial budget local-first, API usage measured once integrated; no reliable per-generation cost established.

## Project continuity and engineering practice
Create and maintain AGENTS.md (persistent instructions for coding agents), README.md (beginner setup), PRODUCT_SPEC.md, ARCHITECTURE.md, ROADMAP.md, PROGRESS.md, TESTING.md, CHANGELOG.md as useful. Avoid documentation bureaucracy; keep them accurate and concise. Use Git and small changes, run tests, record decisions, disclose blockers and remaining limitations, distinguish local execution from assumptions. After each milestone summarize what was built, tests and results, files, manual validation steps, next milestone. Respect local permissions. Never expose API keys, push public repositories or deploy without approval.

## Checkpoint of 26 November 2026 (historical)
No project files, working CAD engine, verified installations or deployment were created in the preceding ChatGPT discussion. The founder has already experimented with LLMs independently and wants to continue in Codex, not repeat those experiments. Start by reading this context and inspecting the selected local folder. Begin milestone 0, verify actual environment and dependency compatibility, set up the minimum necessary foundation, and present a concise checkpoint before building the first solid. Carry this context forward; do not make the founder repeat known information. If the user chooses a different implementation approach, update the context and document the reason.
