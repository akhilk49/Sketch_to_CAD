# Google AI Studio showcase

The local browser prototype can send a PNG/JPG drawing to Gemini for real image interpretation, present its proposed Geometry IR for human review/correction, and generate actual CAD with our local CadQuery/OpenCascade engine after confirmation. It also has explicitly labeled mock modes for offline rehearsal. API failures never silently fall back to mock geometry.

The browser shows the actual exported STL mesh with orbit/pan/zoom and wireframe controls. STEP/STL downloads and the validation report become available only after successful geometry validation, STEP re-import and STL checks. It is a local prototype; nothing is hosted or published.

## Create and save a Google key

1. Open [Google AI Studio API Keys](https://aistudio.google.com/apikey), sign in and choose **Create API key**. Use a default project if offered, or a project you own. If the account requires project setup/verification or shows a billing/quota requirement, follow the Google account flow; do not assume every model or free tier is available for your project.
2. Keep the key out of this chat, Git and browser source files. In a real PowerShell terminal opened in this project folder, run:

   ```powershell
   .\.venv\Scripts\python.exe scripts/configure_gemini.py
   ```

3. Paste the key at the **hidden terminal prompt**, then press Enter. It is saved only in the ignored local `.env` file. The command does not validate it remotely or call Google. Avoid screen-sharing the Google key page or `.env` file while presenting.

The default configured model is `gemini-3.6-flash`, checked against Google's official model documentation on 27 November 2026. Subsequent model-list diagnostics accepted the founder's saved key and listed that model; an explicitly authorized sample-image request returned a structured interpretation after the schema-complexity fix described below. To choose another supported vision/structured-output model, set `GEMINI_MODEL=<model-id>` in `.env`. There is no automatic model fallback or automatic model-selection API call. Keys are loaded only by the Python backend. Key values are never returned in API status responses or rendered in the UI.

Official references: [key setup](https://ai.google.dev/gemini-api/docs/api-key), [image understanding](https://ai.google.dev/gemini-api/docs/image-understanding), [structured outputs](https://ai.google.dev/gemini-api/docs/structured-output), [Gemini 3.6 Flash](https://aistudio.google.com/docs/models/gemini-3.6-flash), [Google Python SDK](https://googleapis.github.io/python-genai/).

## Start the showcase

The Python packages and Three.js dependency have been installed in this workspace. To reproduce setup on another machine, run `uv sync --locked` and `npm.cmd ci --prefix showcase-ui` first.

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Keep that terminal running. Open [the local showcase](http://127.0.0.1:8765) in Chrome or another WebGL-capable browser. Use **Ctrl+C** in the terminal to stop it. If the port is already in use by this app, use the existing app or stop its terminal before restarting; do not terminate unrelated processes.

## Demonstrate real interpretation

1. Choose a clean, dimensioned drawing or click **Use sample enclosure drawing**. PNG/JPG, maximum 10 MiB and 25 million pixels for the real provider. Crop excessive whitespace and make dimension labels readable.
2. Select **Gemini · real image interpretation**. The checkbox explains that this image will be sent to Google and one request may incur charges. Check it only when you intend to make that request, then click **Analyze drawing**. The request has a 90-second timeout and automatic retries are disabled. Repeated Analyze clicks are new requests; quota/cost depends on the selected model/project. Confirm account pricing/quota in Google AI Studio before a paid demonstration.
3. Review all base dimensions, individual features, evidence, assumptions and questions. The backend adds no preset dimensions to Gemini responses. Missing dimensions remain null and block geometry generation. API errors are shown explicitly.
4. Correct base dimensions directly. Use **Advanced: edit Geometry IR** for individual feature parameters/positions or order. For questions, supply a resolution note **and** correct the corresponding geometry value. Click **Save corrections as new revision**. This clears any previous confirmation.
5. Check **I reviewed this revision…** after reviewing dimensions/features and all listed assumptions, then click **Confirm interpretation**. This records confirmation for that exact revision/digest, not a future edit.
6. Click **Generate CAD**. The deterministic local CAD engine builds a solid and validates it; no additional Google request is made during generation. The 3D viewport displays the actual exported mesh. Download STEP for SolidWorks and STL for Blender. STL coordinates are mm; use the import scale guidance in CHECKING_MODELS.md.

For a compact presentation: explain the source drawing, show Gemini's interpretation, correct one dimension if appropriate, confirm, generate, orbit the actual model, and open the STEP in SolidWorks. Present this as a narrow engineering prototype with human review, not arbitrary image-to-CAD accuracy.

## Claude (Anthropic) as a second AI provider

The experimental CAD scripting mode and its repair loop can also use Anthropic's Claude. The structured "real image interpretation" mode stays Gemini-only.

**Save your key (once).** Never paste it in chat. In PowerShell, from the project folder:

```powershell
.\.venv\Scripts\python.exe scripts\configure_claude.py
```

Paste the key when asked (it stays hidden), then press Enter. It is saved as `ANTHROPIC_API_KEY` in the ignored `.env` file. Restart the showcase; the header should show `Claude · claude-opus-5-5`.

**Use it.** Pick **Claude · experimental CAD scripting** in *Interpretation provider* (or click *Use mouse drawing · AI scripting* and then switch the provider), tick the consent box, which now names Anthropic, and click *Analyze drawing*. Review, confirm and generate as usual. Sessions started with Claude are repaired by Claude (**Ask Claude to repair**), with the same three-request limit and the same locked dimensions and checks.

**What is sent and how it behaves.** The exact reviewed drawing (plus actual-model views for repairs), the same scripting prompt and JSON schema used for Gemini, and structured JSON output. Default model `claude-opus-5-5`; set `CLAUDE_MODEL` in `.env` to try another (for example `claude-sonnet-5-5`). Analysis uses effort `high`, repairs `medium`. Each click makes **exactly one** request: no automatic retries (`max_retries=0`), no fallback to another model, 240-second limit. Anthropic busy/limit refusals (HTTP 429/503/529) are recorded but not counted toward the repair limit; a refusal by the model's safety system is reported plainly.

**Cost.** The Claude API has no free tier; requests are paid from prepaid credit. As of 1 December 2026 Opus 5.5 costs $4 / $20 per million input/output tokens. Based on token counts from our Gemini runs, expect roughly $0.20–0.35 per Analyze or repair on Opus 5.5, or about half that on Sonnet 5.5. These are estimates, not measurements. Set a spend limit at platform.claude.com → Settings → Spend limits.

## Measuring a rough sketch (optional, free)

For sketches with few dimensions. Choose a drawing, pick **Gemini** or **Claude · experimental CAD scripting**, and a box *Rough sketch? Measure it first* appears. Click **Open measuring tool**:

1. **1 · Known size** is selected. Click the two ends of one size you know, ideally the longest (the ends of its dimension or extension lines). Nearly level or upright lines snap straight; hold Alt for a slanted one. Type the value in *Known size, mm* and, optionally, what it is (e.g. "overall width").
2. Click **Front**, **Right side**, **Left side** or **Top** and drag a box around just that view. Dimension lines and text should cross the box edge rather than sit wholly inside it. Box as many views as the drawing has.
3. Click **Measure**. The app measures each outline on this computer (no AI request, no cost) and shows overall sizes. Expected: within about 1 mm on a clear drawing if your clicks are on the line ends; a short known size makes every value less reliable and the panel warns about it. The magnifier on the right helps place clicks.
4. Click **Use these measurements**, then tick the consent box and **Analyze drawing** as usual.

The server re-measures from the exact uploaded drawing (it never trusts numbers sent by the browser) and adds a "scaled from sketch" table to the AI prompt: the known size is exact, everything else is approximate, printed dimensions win, and only outer outlines are measured (no holes or hidden features). The measuring step appears in the review's *Evidence* list (source `sketch_measurement`) and is saved as `sketch_measurement.json` in the session folder. Measurements belong to one drawing: choosing another drawing removes them. Mouse-only; there is no keyboard way to place points yet.

## Offline rehearsal

Choose **Mock · enclosure preset** or **Mock · missing-depth exercise**. These modes use predetermined dimensions, require no API key, make no network inference requests and are clearly labeled in the proposal. The missing-depth mode deliberately omits the overall depth even though the fixture drawing labels it. Enter 25 in Depth, provide an answer note, save, confirm and generate to rehearse corrections.

The original accepted product models are preserved. Browser showcase sessions are separate UUID folders under `outputs/showcase`, with drawing, SQLite review session and a fresh UUID export directory per generation. Each export includes input.json, validation.json and review_receipt.json. The app does not restore the current browser selection after a refresh; saved sessions/exports remain on disk. Use a new analysis session for another image.

## Validation and known limits

- Real interpretation adapter uses Google's official `google-genai` SDK, sends actual image bytes with structured JSON response configuration, and emits the existing provider-independent review contract. It returns data, never executable model-generated code. Uploaded drawing text is treated as untrusted input.
- Narrow supported CAD scope remains rounded rectangular bases with separate top-face through-holes, flat-bottom blind holes and square rectangular recesses. Arbitrary silhouettes, zero-radius rectangular bases, interacting cuts, other faces, rotated features and organic shapes are not supported. Unsupported or ambiguous features must be reviewed/resolved, not silently approximated.
- The adapter has automated tests with simulated Google responses. After initial implementation, the founder supplied a key locally and explicitly authorized two sample inference diagnostics: the first identified a schema-complexity 400, and the second returned a structured interpretation after the fix. This verifies live request/response operation, not universal drawing fidelity or a founder-approved CAD result from that AI response.
- Browser QA exercised mock analysis, review/confirmation, CAD generation, visible mesh and downloads, plus missing-depth correction to a fresh unconfirmed revision. These are simulated QA sessions, not founder approvals. Responsive layouts were checked at the normal narrow browser size and a desktop breakpoint; no browser-console errors were observed.
- The app binds only to 127.0.0.1, uses local origin/host restrictions and a page-session request token, and has no accounts or public hosting. Do not expose it on a network or deploy it as-is. Google receives a drawing only on the explicit real-provider Analyze action; it does not receive API keys through browser code, and model generation/export stays local.
- If you see missing-key errors, run the setup command. For status 401/403, check key permissions; 429 may indicate quota; unavailable models require choosing an ID your account supports. Provider exception text/credentials are not exposed. Fix or retry explicitly; no mock fallback is used.

## Fixed: schema-complexity HTTP 400

Google rejected the original response grammar with "too many states for serving." Removed the nested `features.maxItems` bound from the remote constrained-output schema. The existing 32-feature limit and all geometry constraints remain enforced locally by the Geometry IR validator; they were not relaxed. Google returned a structured sample interpretation after this change.

Errors now include Google's credential-redacted explanation instead of only a status number. Only the API error's message is considered; request headers, raw responses and generic exception dumps are not shown. Tests cover exact-key, key-pattern, URL and credential-header redaction.

After updating code, stop the running showcase with **Ctrl+C**, restart `.\.venv\Scripts\python.exe -m sketch_to_cad.showcase`, then refresh the browser so its page token matches the restarted server. No key replacement is needed for this schema issue.

For a metadata-only diagnostic: `.\.venv\Scripts\python.exe -m sketch_to_cad.gemini_check` lists model access without inference or drawing upload. `gemini_probe --sample-request` is different: it makes one potentially billable image request and requires explicit authorization before use.
# Mouse loft design proposal

**Feedback/repair:** [AI_REPAIR_LOOP.md](AI_REPAIR_LOOP.md) describes the new **Ask Gemini to repair** panel. It sends source/script/feedback and matching CAD errors/views, with one-request consent, a three-repair cap and no automatic execution. New script exports include actual-view sheets. Start fresh for a drawing-only evaluation rather than feeding back the manually rebuilt mouse.

**New experimental mode:** **Use mouse drawing · AI scripting** loads the mouse image and selects Gemini's separate script-proposal path. Review the plan, source, dimensions and assumptions before confirming and generating. API consent is required on Analyze; generation executes only the confirmed restricted script in a bounded worker. See [AI_CAD_SCRIPTING.md](AI_CAD_SCRIPTING.md) for steps, isolation boundaries and verification scope. The original Gemini interpretation mode remains the default.

Restart and refresh the showcase after updating. **Review mouse loft proposal** creates an unconfirmed v3 session using explicit engineering cross-sections; it performs no pixel analysis or Gemini call. Review section cards and assumptions, edit section values through Advanced Geometry IR if needed, save corrections, confirm and generate. See [LOFTED_BODY.md](LOFTED_BODY.md). This does not silently replace or resolve an earlier blocked organic-surface interpretation. Existing Gemini analysis retains the v2 rounded-solid/cuts scope.

