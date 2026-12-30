# Using the Sketch-to-CAD app

The app runs on this computer in a browser tab. It turns a drawing of one part into a real CAD model, with your review before anything is built. The interface was rebuilt on 30 December 2026; the mock modes, sample drawing, mouse demos, JSON editor and CAD script editor of the prototype are gone (they remain in Git history).

## Save your Claude key (once)

Never paste the key in a chat. In PowerShell, from the project folder:

```powershell
.\.venv\Scripts\python.exe scripts\configure_claude.py
```

Paste the key when asked (it stays hidden) and press Enter. It is stored in the ignored `.env` file. **Settings → Check connection** in the app tests it for free.

## Start the app

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad.showcase
```

Open http://127.0.0.1:8765 and keep the terminal open. **Ctrl+C** stops the app. After an update or restart, reload any page that was already open.

On another computer, run `uv sync --locked` and `npm.cmd ci --prefix showcase-ui` first.

## From drawing to CAD

**Projects** lists your saved work. Click **New project**, then:

1. **Drawing.** Choose a PNG or JPG (at most 10 MB and 25 million pixels). For a rough sketch, use **Measure drawing** (below). Click **Read the drawing**.
2. **Part.** Claude says what it sees: components, sizes, where each size comes from, and questions. Point at a component to see it on the drawing. Correct anything wrong, then click **Write the CAD**.
3. **Review.** Check the sizes, assumptions and questions. A size tagged **Estimate** is Claude's guess, not something the drawing says. If you change a size, answer a question or write a note, **Send changes to Claude** makes a new version. When it is right, tick the box and click **Confirm and build**.
4. **Model.** Turn the real exported model next to your drawing, then download STEP (SolidWorks and other CAD) or STL (3D printing, Blender; millimetres). **Something wrong?** asks Claude for a new version. **Build in SolidWorks** makes an editable SolidWorks part: see [SOLIDWORKS_BUILD.md](SOLIDWORKS_BUILD.md).

For a clear drawing with every size on it, **Skip the check and write CAD now** in step 1 saves one paid request.

Click a project's name to rename it. **Archive** hides a project and deletes nothing.

## What costs money

Every paid request has its own dialog that says what is sent and what it usually costs. Nothing is sent before you click its button, and there are no automatic retries.

| Action | Requests |
|---|---|
| Read the drawing | 1 |
| Write the CAD | 1 |
| Send changes to Claude | 1, at most 3 per project |
| Build in SolidWorks | several, up to the US$ limit you set |

Logged requests cost $0.15 to $0.30 each. The Claude API has no free tier; set a spend limit in the Claude Console. Measuring, building, checking and downloading are free and run on this computer.

The default model is `claude-opus-5-5`; `CLAUDE_MODEL` in `.env` changes it.

## Measuring a rough sketch

1. Click **Measure drawing**. With **Known size** selected, click both ends of one size you know, ideally the longest, and type it. Nearly level or upright lines snap straight; hold Alt for a slanted one.
2. Choose **Front**, **Right side**, **Left side** or **Top** and drag a box around just that view. Dimension lines and text should cross the box edge rather than sit wholly inside it.
3. Click **Measure**, check the sizes, then **Use these sizes**.

The server measures the uploaded drawing itself and never trusts numbers from the browser. Only the known size is exact, printed dimensions win, and only outer outlines are measured. After a build, the Model step shows how closely the model's outer outline matches each boxed view. That is not proof of a correct part: holes and inner lines are not compared.

This tool needs a mouse; there is no keyboard way to place points.

## Older projects

Sessions made with Gemini, the mock modes or the mouse proposal are not listed, but nothing was deleted. They open by link: `http://127.0.0.1:8765/project?session=<folder name in outputs/showcase>`. They can still be reviewed, confirmed and built; Claude can only change projects it made itself.

## Limits

- One solid part per project. Passing file checks means the CAD is sound and has the reviewed overall size, not that it matches the drawing or can be manufactured.
- The app is for one person on one computer. It listens only on 127.0.0.1 and has no accounts. Do not put it on a network.
- Projects are folders in `outputs/showcase`: the drawing, the review history, and one folder per build with `input.json`, `validation.json` and `review_receipt.json`.
