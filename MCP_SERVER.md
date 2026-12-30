# Chat CAD tools (MCP server)

Version 1, 11 December 2026; section views and camera fitting added 14 December 2026. This lets Claude, in a Claude Desktop chat or in Claude Code, load a sketch, build a CAD model, look at it, compare it with the sketch and fix it, while you correct it in plain words.

## How it works

- `sketch_to_cad/mcp_server.py` is a local MCP server. It talks to the Claude app over stdio and is not reachable from the network.
- **No API key, no paid request.** The server never calls Claude. The thinking happens in your own Claude chat, which counts against your Claude plan's usage limits.
  - One exception applies to Claude Code: if `ANTHROPIC_API_KEY` is set in the shell that starts it, Claude Code bills the API instead. `/status` shows which is in use.
- **Code runs only in the restricted CAD language.** Every build goes through `export_script_bundle`: the restricted interpreter in the separate, resource-limited worker, with the same export checks as the web app. Nothing uses exec, eval or arbitrary Python.
- **Drafts are not results.** Claude builds drafts freely, without you confirming each revision. This was a founder decision on 11 Dec 2026 and is recorded in AGENTS.md. A draft becomes a result only when **you** click Accept on its page in the local web app. No MCP tool can accept a draft.
- **Sketches are read only from these folders:** `inbox/`, `examples/drawings/` and `outputs/opensketch/data/`. Images pasted into the chat are not visible to the tools; put the file in `inbox/` instead. `inbox/` is ignored by Git.
- **Build limit:** each loaded sketch allows 40 draft builds, failures included. Loading the sketch again starts a new series.
- **One CAD worker at a time on this computer.** The web app and the chat tools share it. If both build at once, the second is told to wait.

## Tools

| Tool | What it does |
|---|---|
| `language_reference` | The CAD script rules, adapted for the chat: no JSON proposal; estimates and questions go to you. Claude reads it once per chat; `smooth_shapes=True` adds the loft and curved-surface rules (about 30 % more text), only needed for curved or organic parts. |
| `list_inbox` | Lists the sketches in `inbox/`. |
| `load_sketch` | Copies a sketch into `outputs/mcp/sketches/<id>/` and shows a preview. |
| `set_scale_and_views` | For orthographic sketches: one known size and a box around each view. Turns on outline scoring and shows the boxes for checking. Leave 10–20 px of paper between each box and its view. |
| `save_description` | Saves the agreed part description, including your corrections, as a new revision, linked to the sketch's scale and view boxes. Its tool description gives the exact format with a valid example (boxes there are image fractions, not pixels), and a refused save lists every problem at once. |
| `build_draft` | Builds in the worker. Claude names the main sizes as `parameters` (e.g. `body_width`), which become the script's first line. Returns pass or the exact error, size, volume, which shape checks passed, four views and, when views are boxed, outline scores with an overlay. |
| `change_parameters` | Rebuilds a revision's exact script with some named sizes changed (Claude can give an updated plan and new shape checks; otherwise the old plan is kept, marked as possibly outdated, and the old checks stay) ("make it 80 wide") as a new revision: no rewrite, so nothing else drifts, and it costs far less plan usage. |
| `render_view` | One shaded view from any angle. Azimuth 0 is the front (seen from -Y), 90 is the right side (seen from +X); elevation 90 is the top. |
| `section_view` | A cut through the model on an X, Y or Z plane. Filled area is material, so hollow walls, bores and cavities show; the section's size is given in mm. |
| `compare_with_sketch` | The sketch and the model side by side. For a perspective sketch, Claude passes `object_box` (a box around the drawn object) once. The viewing angle is then fitted to the sketch's strokes and **locked for that sketch**, and the box is remembered, so every later revision is scored at the same angle and the **stroke distances compare**. It returns the model at that angle and its outline over the sketch. `refit_camera` fits the angle again. It also matches the model's **visible edges** (outline and creases) against the sketch's lines: edge precision (model edges lying on strokes) and edge recall (bold sketch lines a model edge explains). The overlay shows model edges in blue and unexplained bold lines in red, which marks missing or misplaced features. |
| `get_revision` | Reads back exactly what a revision ran: its sizes line, the code Claude wrote, envelope, plan and result, and for a size change which revision it came from. |
| `list_revisions` | The history: status, errors, sizes, scores and which revisions are accepted. |
| `request_acceptance` | A link for you to review and accept a passed draft in the web app. |

Files:
- `outputs/mcp/sketches/<id>/drafts/rev-NNN/`: each draft's script, record and export.
- The acceptance page shows the model in a rotatable 3D view, next to the four views, the plan and the script.
- **Chat results** (link in the web app's header, `/mcp-results`): every chat sketch with its revisions, status, size and scores. Passed revisions open their acceptance page; accepted ones offer STEP, STL and receipt downloads. Drafts are never offered as downloads.
- `outputs/mcp/accepted/<id>-rev-NNN/`: accepted results (STEP, STL, validation, views, scores and `acceptance_receipt.json`).

## Set up Claude Desktop (once)

1. In Claude Desktop open **Settings → Developer → Edit Config**. It opens `claude_desktop_config.json`. Your Desktop is the Microsoft Store version, so the file is not in the usual `%APPDATA%\Claude` folder; always open it this way.
2. Paste this, keeping any servers already in the file inside `mcpServers`:

```json
{
  "mcpServers": {
    "sketch-to-cad": {
      "command": "C:\\Users\\akhil\\Documents\\Codex\\Sketch-to-CAD\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\akhil\\Documents\\Codex\\Sketch-to-CAD\\scripts\\run_mcp_server.py"]
    }
  }
}
```

3. Save the file, quit Claude Desktop completely (right-click the tray icon → Quit), then start it again.
4. In a new chat, click **+ → Connectors**. **sketch-to-cad** should be listed and switched on.
5. The first time Claude uses a tool, Desktop asks for permission. **Allow once** asks on every call; **Always allow** does not ask again. You can change this per tool under the connector's tool permissions.
6. If the server does not appear, the logs are `mcp.log` and `mcp-server-sketch-to-cad.log`. Look in the `logs` folder next to the config file. If it is not there, try `%APPDATA%\Claude\logs` and `%LOCALAPPDATA%\Claude\logs`.

## Set up Claude Code (optional)

In PowerShell in the project folder:

```powershell
claude mcp add sketch-to-cad -- C:\Users\akhil\Documents\Codex\Sketch-to-CAD\.venv\Scripts\python.exe C:\Users\akhil\Documents\Codex\Sketch-to-CAD\scripts\run_mcp_server.py
```

Then check it with `/mcp` in Claude Code. The Code tab of Claude Desktop also reads the Desktop config above.

**Note:** in Claude Code, Claude can also run shell commands, subject to Claude Code's own permission prompts. A shell can reach the web app, so there the acceptance gate depends on you not approving such commands.

## A first chat

1. Copy a sketch into `inbox/`, for example `inbox/hairdryer.png`.
2. Start the web app if you will accept a result:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

3. In a new Claude Desktop chat, say: "Use sketch-to-cad: load inbox/hairdryer.png, tell me what you think the part is, ask me what you need, then build it."
4. Correct Claude in plain words ("the handle is a thin strap, not a block"; "it is hollow, 2 mm wall"), and ask it to rebuild and compare.
5. When you are happy, ask for the acceptance link, open it, review it and click **Accept this version**. All drafts are listed under **Chat results** in the app.

## Benchmark scoring (not a chat tool)

`scripts/score_chat_runs.py` compares every passed chat draft made from a benchmark sketch (a file with a `reference_step` in `examples/benchmarks/hand_manifest.json` or `rough_manifest.json`) with its reference CAD, the same way the one-shot runs were scored (volume ratio, IoU raw and centre-aligned), plus an outer-shape IoU: each solid replaced by its three-view hull (voxels inside its top, front and side silhouettes), so cavities no main view sees into count as filled and a hollow-vs-solid difference does not hide a correct outside. Through-holes along X, Y or Z stay visible; about ±1-2 % on test shapes. A separate number, never a replacement for the volume IoU. Perspective sketches do not say which horizontal side is X, so their parts are also scored turned 90, 180 and 270 degrees about Z and the best is kept (`best_turn_iou`). Results go to `outputs/mcp/chat_benchmark.json`. It is deliberately not a chat tool, because a chat that could see the reference would make the comparison unfair. Test chats must also not open `outputs/`. OpenSketch sketches have no reference at a known scale and are skipped.

```powershell
.\.venv\Scripts\python.exe scripts\score_chat_runs.py
```

## Reference library (experiment, off by default)

`references/` holds a small self-written library: `cards/` (usual size ranges with sources and questions to ask, per kind of part) and `techniques/` (tested scripts on generic shapes). Starting the server with `scripts/run_mcp_server.py --library` adds one read-only tool, `reference_library`, and a line in `language_reference` that points to it. Each loaded sketch records whether the library was on, so benchmark chats with and without it can be compared.

Build every technique script in the normal worker:

```powershell
.\.venv\Scripts\python.exe scripts\check_reference_library.py
```

## Limits

- Outline scores cover the outer outline of boxed views only. They are not proof of a correct part.
- Known scorer limit: when a hand drawing closes part of an outline only with a dimension's extension line (which runs on past the view and is therefore discarded), that part of the view is not filled and scores too low. Example: the pump housing's base plate (`synthetic_03`, front view); the true reference model also scores only 0.757 there. Read such a view's overlay instead of its number. The scorer does handle open corners and a box touching the outline (fixed 15 Dec 2026).
- The **stroke distance** for perspective sketches is the mean distance from the model's outline to the nearest sketch stroke, as a % of the object box diagonal (lower is closer). Use it to compare revisions of one part against the same sketch and box, not as a pass mark.
  - The fitted viewing angle is often not the sketch's real angle.
  - Construction lines can make a wrong shape look acceptable.
  - It checks the outline only, so a hollow part built solid scores the same.
  - Measured on 14 Dec 2026 against OpenSketch sketches (no AI request):
    - On 8 student sketches with known cameras, the fitted angle was within 15° of the true one only once.
    - On those 8, the true shape beat a box or ellipsoid of the same size on 6. Both bottles were the exceptions.
    - On the 4 designer sketches we built earlier, the built CAD scored 0.55–0.77 % and the reference model 0.44–0.74 %. A same-size box scored 0.99–2.22 % and an ellipsoid 1.21–2.90 %.
    - The mouse revision with wrong widths scored 1.04 %, against 0.63 % for the corrected one.
- A draft that passes its checks matches its own declared envelope. That says nothing about whether it matches the sketch.
- Desktop chat stops a tool call after about 180 s. The worker stops at 90 s, so heavy models may still hit the 180 s limit.
- First test chat (hair dryer, 14 Dec 2026, Claude Code): 13 builds, 7 comparisons and 3 sections in about 1.5 hours of chatting. It made 69 model requests; context grew from 75k tokens (Claude Code's own start) to 165k, mostly from images and Claude's own scripts. Totals: about 7.7 million cached-read input tokens, 0.77 million cache-write tokens and 73k output tokens.
- Pictures sent to the chat are shrunk since 14 Dec 2026: the four-view sheet is 700 px wide (about 475 tokens instead of 2,160) and the other pictures are at most 800 px.
- Each image Claude looks at costs plan usage, about 1,300 tokens for a 1000 px image. Long loops in one chat grow, so start a new chat per part.
- Edge match (14 Dec 2026): it was measured on the same OpenSketch sketches, each scored at the camera found by the outline fit.
  - On the 8 student sketches, the true shape's edge F1 beat both a same-size box and an ellipsoid on 7 (the stroke distance managed 6). Student 1's bottle still lost to the box (0.51 vs 0.59).
  - On the 4 designer sketches, the built CAD beat both on 3. The built bottle tied the box (0.47), while the reference bottle scored 0.66.
  - The built mouse scored 0.47 against the reference's 0.65; its overlay shows the drawn creases the smooth loft lacks.
  - Construction lines in the bold strokes lower recall for every model.
- Not done yet: a 3D viewer inside the chat itself (needs Claude Desktop).
