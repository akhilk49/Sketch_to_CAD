# Sketch-to-CAD — quick start for testers (Windows)

This is a local prototype: drawings → reviewed interpretation → validated CAD → STEP/STL.
Everything runs on your own machine; the browser page is only served to 127.0.0.1.

## 1. Install (once)

1. Install **Git** and **uv** (https://docs.astral.sh/uv/getting-started/installation/).
2. Unzip this folder somewhere without special permissions, e.g. `Documents\Sketch-to-CAD`.
3. Open PowerShell in that folder and run:

```powershell
uv sync --locked
```

uv downloads Python 3.12 and the CAD libraries into `.venv` (a few hundred MB, needs internet).
Your existing Python is not changed.

## 2. Check it works (no API key needed)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: all tests pass. These use fake AI clients; no paid request is made.

## 3. Add your own API key (only for live AI interpretation)

No keys are included. Use your own; the script asks with a hidden prompt and saves it to a local `.env`
that is never shared:

```powershell
.\.venv\Scripts\python.exe scripts/configure_claude.py
```

Claude requests are billed to your Anthropic account (no free tier).

## 4. Launch the browser app

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Open http://127.0.0.1:8765. Then:

1. Click **New project** and choose a drawing from `examples\drawings\` (e.g. `challenge_05.png` … `challenge_08.png`).
2. Click **Skip the check and write CAD now** (one paid request; a dialog asks first).
3. Answer any questions **without changing dimensions**, tick the review box and click **Confirm and build**.
   Answers have to be sent to Claude first, which is one more paid request.
4. Download STEP/STL. Results are saved under `outputs\showcase\`.

Expected answers for the challenge drawings are in `examples\benchmarks\challenge_*_expected.json`.
To rebuild a reference model (STEP/STL under `outputs\reference\`), run e.g.
`.\.venv\Scripts\python.exe scripts/create_challenge_07.py`.

## Good to know

- Geometry checks prove a valid solid with the reviewed overall size; they do not prove every feature
  matches the drawing. Inspect the model.
- AI scripts run in a restricted interpreter in a separate, resource-limited process — not a full OS sandbox.
- More detail: `README.md`, `SHOWCASE.md`, `AI_CAD_SCRIPTING.md`, `PROGRESS.md`.
