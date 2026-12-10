# Browser showcase (Claude CAD scripting)

> **7 December 2026: Gemini was removed from the prototype** (founder decision). The app now has
> one AI provider, Anthropic's Claude, for CAD scripting and AI repair, plus the labelled mock modes
> and the mouse loft proposal (no AI). The Gemini structured "real image interpretation" mode, the
> Gemini scripting mode, Gemini repair, `scripts/configure_gemini.py`, `gemini_check`,
> `gemini_probe` and the `google-genai` dependency are gone (they remain in Git history before this
> change). Saved Gemini sessions under `outputs/showcase/` still open with `?session=<id>` and can be
> reviewed, confirmed and built, but cannot be repaired by AI: analyze the drawing again with Claude.
> Older Gemini notes further down are kept as history.

The local browser prototype sends a PNG/JPG drawing to Claude, which proposes a modelling plan and a
restricted CAD script for human review and correction. After confirmation the script runs in a
resource-limited local worker and our CadQuery/OpenCascade engine validates the result. Mock modes
allow offline rehearsal. API failures never silently fall back to mock geometry.

The browser shows the actual exported STL mesh with orbit/pan/zoom and wireframe controls. STEP/STL downloads and the validation report become available only after successful geometry validation, STEP re-import and STL checks. It is a local prototype; nothing is hosted or published.

## Save your Claude key (once)

Never paste it in chat. In PowerShell, from the project folder:

```powershell
.\.venv\Scripts\python.exe scripts\configure_claude.py
```

Paste the key when asked (it stays hidden), then press Enter. It is saved as `ANTHROPIC_API_KEY` in the ignored `.env` file. If `.env` still contains a `GEMINI_API_KEY` line, it is no longer read; you may delete that line yourself in a text editor.

## Start the showcase

The Python packages and Three.js dependency have been installed in this workspace. To reproduce setup on another machine, run `uv sync --locked` and `npm.cmd ci --prefix showcase-ui` first.

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Keep that terminal running. Open [the local showcase](http://127.0.0.1:8765) in Chrome or another WebGL-capable browser. The header should show `Claude · claude-opus-5-5`. Use **Ctrl+C** in the terminal to stop it. If the port is already in use by this app, use the existing app or stop its terminal before restarting; do not terminate unrelated processes.

## Analyze a drawing with Claude

1. Choose a drawing (PNG/JPG, at most 10 MiB and 25 million pixels), or click **Use sample enclosure drawing** or **Use mouse drawing · AI scripting**.
2. *Interpretation provider* is **Claude · experimental CAD scripting**. Optional for rough sketches: measure first (next section).
3. Tick the consent box (it names Anthropic) and click **Analyze drawing**. That is **exactly one** billed request: no automatic retries (`max_retries=0`), no fallback to another model, 240-second limit.
4. Review the modelling plan, script, overall dimensions, evidence, assumptions and questions. Missing dimensions stay null and block generation. Correct values or the script if needed and click **Save corrections as new revision** (this clears any earlier confirmation).
5. Tick **I reviewed this revision…**, click **Confirm interpretation**, then **Generate CAD**. The confirmed script runs locally; no further AI request is made. Download STEP for SolidWorks and STL for Blender (mm; see CHECKING_MODELS.md).
6. If the model is wrong, describe the problem under **Ask Claude to repair**, tick its consent box and click the button: one request, up to three per session, returning a new unconfirmed revision (see AI_REPAIR_LOOP.md).

**Behaviour.** Default model `claude-opus-5-5`; set `CLAUDE_MODEL` in `.env` to try another (for example `claude-sonnet-5-5`). Analysis uses effort `high`, repairs `medium`. Anthropic busy/limit refusals (HTTP 429/503/529) are recorded but not counted toward the repair limit; a refusal by the model's safety system is reported plainly.

**Cost.** The Claude API has no free tier; requests are paid from prepaid credit. As of 7 December 2026 Opus 5.5 costs $4 / $20 per million input/output tokens. Logged runs so far averaged about $0.19 per request ($0.15–0.30 each). Set a spend limit at platform.claude.com → Settings → Spend limits.

For a compact presentation: explain the source drawing, show Claude's plan and assumptions, correct one value if appropriate, confirm, generate, orbit the actual model, and open the STEP in SolidWorks. Present this as an engineering prototype with human review, not arbitrary image-to-CAD accuracy.

## Measuring a rough sketch (optional, free)

If you boxed views here, **Generate CAD** also shows a *Match to drawing* line under the model and a **Drawing match overlay** link: for each boxed view, how closely the model's outer outline matches the drawn one (1.000 = same outline; edge distances in mm; red = drawn but missing, blue = model outside the drawing). Free, local, no AI. It checks the outer outline only, not holes, inner lines or position.

For sketches with few dimensions. Choose a drawing, keep **Claude · experimental CAD scripting** selected, and a box *Rough sketch? Measure it first* appears. Click **Open measuring tool**:

1. **1 · Known size** is selected. Click the two ends of one size you know, ideally the longest (the ends of its dimension or extension lines). Nearly level or upright lines snap straight; hold Alt for a slanted one. Type the value in *Known size, mm* and, optionally, what it is (e.g. "overall width").
2. Click **Front**, **Right side**, **Left side** or **Top** and drag a box around just that view. Dimension lines and text should cross the box edge rather than sit wholly inside it. Box as many views as the drawing has.
3. Click **Measure**. The app measures each outline on this computer (no AI request, no cost) and shows overall sizes. Expected: within about 1 mm on a clear drawing if your clicks are on the line ends; a short known size makes every value less reliable and the panel warns about it. The magnifier on the right helps place clicks.
4. Click **Use these measurements**, then tick the consent box and **Analyze drawing** as usual.

The server re-measures from the exact uploaded drawing (it never trusts numbers sent by the browser) and adds a "scaled from sketch" table to the AI prompt: the known size is exact, everything else is approximate, printed dimensions win, and only outer outlines are measured (no holes or hidden features). The measuring step appears in the review's *Evidence* list (source `sketch_measurement`) and is saved as `sketch_measurement.json` in the session folder. Measurements belong to one drawing: choosing another drawing removes them. Mouse-only; there is no keyboard way to place points yet.

## Offline rehearsal

Choose **Mock · enclosure preset** or **Mock · missing-depth exercise**. These modes use predetermined dimensions, require no API key, make no network inference requests and are clearly labeled in the proposal. The missing-depth mode deliberately omits the overall depth even though the fixture drawing labels it. Enter 25 in Depth, provide an answer note, save, confirm and generate to rehearse corrections.

The original accepted product models are preserved. Browser showcase sessions are separate UUID folders under `outputs/showcase`, with drawing, SQLite review session and a fresh UUID export directory per generation. Each export includes input.json, validation.json and review_receipt.json. The app does not restore the current browser selection after a refresh; saved sessions/exports remain on disk. Use a new analysis session for another image.

## Validation and known limits

- Narrow supported CAD scope remains rounded rectangular bases with separate top-face through-holes, flat-bottom blind holes and square rectangular recesses. Arbitrary silhouettes, zero-radius rectangular bases, interacting cuts, other faces, rotated features and organic shapes are not supported. Unsupported or ambiguous features must be reviewed/resolved, not silently approximated.
- Browser QA exercised mock analysis, review/confirmation, CAD generation, visible mesh and downloads, plus missing-depth correction to a fresh unconfirmed revision. These are simulated QA sessions, not founder approvals. Responsive layouts were checked at the normal narrow browser size and a desktop breakpoint; no browser-console errors were observed.
- The app binds only to 127.0.0.1, uses local origin/host restrictions and a page-session request token, and has no accounts or public hosting. Do not expose it on a network or deploy it as-is. Anthropic receives a drawing only on an explicit, consented Analyze or repair action; it does not receive API keys through browser code, and model generation/export stays local.
- If you see missing-key errors, run the setup command. For status 401/403, check key permissions; 429 may indicate quota; unavailable models require choosing an ID your account supports. Provider exception text/credentials are not exposed. Fix or retry explicitly; no mock fallback is used.

## History: Gemini notes (provider removed 7 Dec 2026)

### Fixed: schema-complexity HTTP 400

Google rejected the original response grammar with "too many states for serving." Removed the nested `features.maxItems` bound from the remote constrained-output schema. The existing 32-feature limit and all geometry constraints remain enforced locally by the Geometry IR validator; they were not relaxed. Google returned a structured sample interpretation after this change.

Errors now include Google's credential-redacted explanation instead of only a status number. Only the API error's message is considered; request headers, raw responses and generic exception dumps are not shown. Tests cover exact-key, key-pattern, URL and credential-header redaction.

After updating code, stop the running showcase with **Ctrl+C**, restart `.\.venv\Scripts\python.exe -m sketch_to_cad.showcase`, then refresh the browser so its page token matches the restarted server. No key replacement is needed for this schema issue.

For a metadata-only diagnostic: `.\.venv\Scripts\python.exe -m sketch_to_cad.gemini_check` lists model access without inference or drawing upload. `gemini_probe --sample-request` is different: it makes one potentially billable image request and requires explicit authorization before use.
# Mouse loft design proposal

**Feedback/repair:** [AI_REPAIR_LOOP.md](AI_REPAIR_LOOP.md) describes the new **Ask Gemini to repair** panel. It sends source/script/feedback and matching CAD errors/views, with one-request consent, a three-repair cap and no automatic execution. New script exports include actual-view sheets. Start fresh for a drawing-only evaluation rather than feeding back the manually rebuilt mouse.

**New experimental mode:** **Use mouse drawing · AI scripting** loads the mouse image and selects Gemini's separate script-proposal path. Review the plan, source, dimensions and assumptions before confirming and generating. API consent is required on Analyze; generation executes only the confirmed restricted script in a bounded worker. See [AI_CAD_SCRIPTING.md](AI_CAD_SCRIPTING.md) for steps, isolation boundaries and verification scope. The original Gemini interpretation mode remains the default.

Restart and refresh the showcase after updating. **Review mouse loft proposal** creates an unconfirmed v3 session using explicit engineering cross-sections; it performs no pixel analysis or Gemini call. Review section cards and assumptions, edit section values through Advanced Geometry IR if needed, save corrections, confirm and generate. See [LOFTED_BODY.md](LOFTED_BODY.md). This does not silently replace or resolve an earlier blocked organic-surface interpretation. Existing Gemini analysis retains the v2 rounded-solid/cuts scope.


## Describe part first (rough sketches)
1. Choose the drawing, optionally measure it, tick the request notice, click **Describe part first · then write CAD**. This is one paid Claude request; it returns no CAD.
2. Check the description drawn over your sketch: each component, how it is made, its sizes and where each number came from, solid or hollow, and the questions. Fix anything wrong, add missing parts, click **Save description changes**.
3. Tick the second request notice and click **Write CAD from this description** (second paid request). Then review, confirm and generate as usual.
A saved description reopens with `?description=<id>`.
