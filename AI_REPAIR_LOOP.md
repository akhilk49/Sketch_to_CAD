# AI CAD generation and repair loop

> **7 December 2026: Gemini was removed from the prototype** (founder decision). This mode now runs
> with Claude only (`claude_provider.py`); the shared prompt, schema and parser live in
> `script_prompt.py` and the repair loop in `ai_repair.py`. Gemini sessions and results described
> below are history: those sessions still open and build but cannot be AI-repaired.


The original showcase asked Gemini for one script and then checked whether it built. The new loop lets Gemini inspect the source drawing, its previous script, saved CAD failures and, when available, **views of the actual exported model**. It proposes a replacement script and plan. You review and confirm each new revision before geometry generation. No manual code or mouse template is injected by this repair service.

This is an implemented feedback mechanism, **not measured proof that Gemini reliably reconstructs arbitrary drawings**. Offline tests prove request/evidence construction and workflow safeguards; live from-scratch evaluation is still required. The manually rebuilt revision 4 remains an engineering reference, not an autonomous AI success.

> **Interface, 30 December 2026:** in the app this is now **Send changes to Claude** (Review step) and
> **Something wrong?** (Model step), see SHOWCASE.md. Button names below are from the old prototype.

## Use it from the drawing

1. Start a **fresh session** with **Use mouse drawing · AI scripting**. Do not start the evaluation by repairing the manually rebuilt mouse. Load selection itself makes no request.
2. Consent to one Google request and Analyze. Review proposed dimensions, silhouette/section plan, assumptions, questions and source code. Missing information and unsupported/unsafe syntax block generation.
3. Confirm the proposal and Generate CAD. Execution remains in the existing restricted interpreter and resource-limited worker.
4. If generation fails, describe the issue under **Ask Gemini to repair**, consent to one repair request, and click its button. The saved, revision-bound CAD error is included automatically.
5. If geometry builds but looks wrong, describe the visual mismatch instead (for example, a side ridge, wrong dome position, pointed ends or missing seams). The repair request includes the source image, current script and freshly rendered top/front/side/isometric views of the actual matching exported STL.
6. Review the new AI proposal and assumptions, confirm, then Generate again. The repair request never executes geometry or records approval. Repeat only within the request limit, or stop and ask for missing design information.

There is no automatic retry, hidden mock fallback or silent code repair. Limit: **three repair request attempts per session**, including failed/interrupted attempts, in addition to the initial interpretation. Every repair consumes separate explicit consent. A second in-flight request is blocked; a reservation older than five minutes can be marked interrupted to recover from a crashed server, while still counting toward the cap. A timeout may have reached Google; billing status is not inferred locally.

The UI shows the request count and flags sessions containing earlier human engineering edits. Repairing those sessions is supported, but is not evidence of drawing-only generation. Actual CAD view images are downloadable from new v4 exports as `model_views.png`.

## Constraints and evidence

- Founder decision, 24 December 2026: a repair may change values Claude itself proposed (overall sizes marked `ESTIMATE:`, the bounding-box centre, its own `shape_checks`). The app, not Claude, adds one review item per changed value ("CHANGED BY THE REPAIR: ... from ... to ..."), compared with the last confirmed revision (or the first one). Each must be ticked before confirming.
- Locked, and the reply is refused if changed: overall sizes written on the drawing or measured on it (per the part description), sizes not marked as an estimate, and anything the user typed (in the review or in the description). To change one, type the right value, save, then ask again. Claude is told which values are locked and why (`locked_fields`). If the part description cannot be read, all overall sizes are locked.
- **Send answers to Claude**: answers to review questions are saved, then one repair request asks Claude to apply them. It needs its own consent and uses one of the three requests. Saving answers alone never changes the script.
- Only the exact current revision's source hash, code, static blockers, confirmed CAD errors and matching export receipt are used. An older revision's model is never presented as current CAD. The STL is revalidated and rendered locally; no generated image or reference CAD replaces it.
- Source changes and concurrent user edits during a Google request prevent application of its result. Old revisions, decisions, files and successful exports remain intact. Unchanged code without a clarification question is not presented as a repair.
- Every repair stores a source-revision/digest context, feedback, evidence hashes, status and result revision in SQLite `ai_repair_attempts`. Confirmed CAD failures are recorded in `cad_failures`. Initial inference metrics are in `inference_metrics`; repair rows retain elapsed request time and SDK token counts when available. Only known numeric usage fields are recorded, never credentials, headers or full SDK responses. Monetary cost is not estimated from token counts.
- A repair may keep the code and correct only a wrong check, estimate or centre; the change is still listed for acceptance. A reply that changes nothing is refused.
- Output still needs designer inspection. Generic solid/bounds/STEP/STL checks and optional symmetry/section checks do not prove drawing fidelity. AI visual comparison is also fallible.

The image transport follows Google's [multiple-image guidance](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/image-understanding) and [official Python SDK](https://googleapis.github.io/python-genai/index.html). Source and CAD evidence are separate image parts; structured repair output uses the existing restricted scripting schema.

## Google busy refusals

If Google refuses a repair because it is overloaded (HTTP 503 "high demand") or rate-limited (HTTP 429), no reply was produced, so the attempt is recorded with status `provider_unavailable` and HTTP code, but it **does not count** toward the three-request limit. The error says so. Each retry still needs its own consent click, and busy refusals never reopen a session that has already used its three counted attempts. Timeouts, other errors and every received reply (accepted or rejected) still count.

## Dropped connections

If the internet connection drops during a repair request, no reply arrives. The attempt is recorded with status `connection_dropped` and does not use up one of the three repairs (founder decision, 28 December 2026). It may still have been billed, so a session stops after three drops. Nothing is resent automatically. Timeouts, received replies and other errors still count.

Before each repair the app makes a free call to Anthropic (it lists models, no inference). If the key is rejected or Anthropic cannot be reached, it says so and sends no repair request. A rejected key (HTTP 401, status `key_rejected`) never uses up a repair.

## When a reply is rejected

If Google replies but the proposal breaks the rules above, nothing is applied and the error now says why, for example `the repair changed the confirmed shape checks (1 section size(s) changed at Y=10)`, `the repair changed the confirmed overall X width from 65 mm to 66 mm`, `the reply was not valid JSON (it may have been cut off)`, `the reply hit the 32768-token output limit and was cut off` (Gemini's thinking tokens share the output cap) or which proposal fields were malformed. Reasons are written by our own validation code and never echo the model's text. The attempt still counts toward the three-request limit, and its reason is stored as `rejection_reason` in the attempt's `metrics_json`. If a dimension or check you confirmed is itself wrong, correct it in the review panel, save and confirm that revision, then request a repair.

## Honest reliability evaluation

See `examples/benchmarks/AI_SCRIPTING_EVALUATION.md`. A valid trial starts with only the drawing and generic modelling instructions, uses no copied engineering solution or manually selected station dimensions, and preserves all failures. It measures build/export success and designer-reviewed resemblance separately. Report the number of trials, repair requests, elapsed time, token usage and human geometry edits; never turn one attractive example into an accuracy percentage.

Implementation verification used simulated Google responses and real local CAD execution/rendering. The full regression suite passed 335 tests before the final provenance test, followed by 20 focused repair tests and 55 final provider/prompt/repair/bounds tests. Offline browser QA completed generation → actual views → new unconfirmed repair revision and enforced the three-request cap. No live request was made while implementing this loop. Live output quality and repeatability remain unverified.

## Measured mismatch (9 December 2026)

When the session has view boxes from the measuring step, the repair context also carries `generated_model.drawing_fidelity`: per boxed view, the outline overlap (IoU), edge deviation in mm, drawn vs model overall size and the drawn-only / model-only area share, computed locally by `sketch_to_cad/fidelity.py` from the exact validated mesh. The overlay (red = drawn only, blue = model only) is sent as a third image. It covers the outer outline only and never overrides confirmed dimensions or shape checks. Whether it improves repairs has not been measured with live requests.
