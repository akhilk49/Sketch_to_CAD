# Chat CAD tools (MCP server)

Version 1, 11 December 2026. This lets Claude, in a Claude Desktop chat or in Claude Code, load a sketch, build a CAD model, look at it, compare it with the sketch and fix it, while you correct it in plain words.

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
| `language_reference` | The CAD script rules. Claude reads it once per chat. |
| `list_inbox` | Lists the sketches in `inbox/`. |
| `load_sketch` | Copies a sketch into `outputs/mcp/sketches/<id>/` and shows a preview. |
| `set_scale_and_views` | For orthographic sketches: one known size and a box around each view. Turns on outline scoring and shows the boxes for checking. |
| `save_description` | Saves the agreed part description, including your corrections, as a new revision. |
| `build_draft` | Builds in the worker. Returns pass or the exact error, size, volume, four views and, when views are boxed, outline scores with an overlay. |
| `render_view` | One shaded view from any angle. Azimuth 0 is the front (seen from -Y), 90 is the right side (seen from +X); elevation 90 is the top. |
| `compare_with_sketch` | The sketch and the model side by side. For perspective sketches, this is a visual comparison only, not a score. |
| `list_revisions` | The history: status, errors, sizes, scores and which revisions are accepted. |
| `request_acceptance` | A link for you to review and accept a passed draft in the web app. |

Files:
- `outputs/mcp/sketches/<id>/drafts/rev-NNN/`: each draft's script, record and export.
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
5. When you are happy, ask for the acceptance link, open it, review it and click **Accept**.

## Limits

- Outline scores cover the outer outline of boxed views only. They are not proof of a correct part, and perspective sketches get no score (that is planned for version 2).
- A draft that passes its checks matches its own declared envelope. That says nothing about whether it matches the sketch.
- Desktop chat stops a tool call after about 180 s. The worker stops at 90 s, so heavy models may still hit the 180 s limit.
- Each image Claude looks at costs plan usage, about 1,300 tokens for a 1000 px image. Long loops in one chat grow, so start a new chat per part.
- Not done yet: section views, camera fitting for perspective sketches, a 3D viewer inside the chat, and a resize without rebuilding.
