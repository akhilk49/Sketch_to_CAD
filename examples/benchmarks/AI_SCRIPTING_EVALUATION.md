# From-drawing scripting evaluation protocol

Purpose: test whether Gemini generates and repairs CAD from drawings without human code or profile construction. This file defines a protocol, not benchmark results. No new live trials have been run for the repair loop.

## Trial inputs

Use a new session for each trial, with only the source image and the generic script prompt. Do not pass `mouse_silhouette_v4.json`, the manually rebuilt mouse's STEP/STL or its cross-section table to the generator. Those can inform a human comparison but are not target geometry fed to Gemini. Earlier manually corrected sessions are human-assisted and must be labeled separately.

Initial inputs available locally:

| Drawing | What can be checked |
|---|---|
| mock_enclosure.png | Explicit overall dimensions, recess and four mounting holes |
| challenge_02.png | Eight specified top-face features, their placements/depths and overall dimensions |
| computer_mouse_concept.png | Overall size, three view silhouettes, dome/front/back proportions, wheel/button appearance; no unique hidden surface solution |

## Procedure

1. Record source hash, configured model, prompt/version and start time. Make one initial inference request.
2. Human reviews dimensions/assumptions without writing CAD code. Record any supplied missing information or corrections. Reject or confirm for draft generation.
3. Run isolated CAD validation/export; preserve failures and generated STEP/STL/report/view images. Inspect actual mesh views against the drawing.
4. If needed, send concise mismatch feedback, current source/script and actual model/error evidence through the repair API. Do not provide replacement code, manual station tables or a hand-built solution. Record each request, including timeouts.
5. Review/confirm each new proposal, repeat validation, and stop at the preapproved request budget (technical maximum one initial plus three repair attempts). A test-only automated reviewer requires explicit authorization for draft execution; never record it as founder acceptance of the project.
6. Repeat fresh starts before judging repeatability. Keep counts and all outcomes, including failures; vary drawings rather than only re-running a favorable example.

## Acceptance records

Keep these distinct:

- **Geometry/export:** one valid solid, reviewed bounds/origin and relevant feature/shape checks, STEP round-trip and closed STL.
- **Drawing correspondence:** designer assessment of top/front/side outlines and required visible features, including omissions and proposed hidden geometry. For the mouse, assess resemblance rather than claiming an exact surface match to an underdefined concept.
- **Human effort:** dimension corrections, clarification answers, visual feedback rounds, code edits and hand-specified profiles. Any manual CAD/profile edits disqualify a run from a zero-manual-geometry claim.
- **Resources:** initial/repair request counts, successful and failed calls, SDK token counts when available, elapsed time, model ID and request budget. Billing cost must come from actual account usage; it is not fabricated from missing data.

Possible outcomes: `passed_geometry_visual_pending`, `accepted_by_designer`, `failed_geometry`, `rejected_resemblance`, `needs_dimensions`, `api_failed`, `budget_exhausted`, `human_assisted`. An AI self-assessment is not designer acceptance.

Do not report reliability percentages without the denominator, input scope, acceptance criteria and all trial results. The existing hand-corrected mouse is not a successful drawing-only trial.
