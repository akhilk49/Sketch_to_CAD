# Build in SolidWorks (experimental)

Added 28 December 2026. After the app has generated a confirmed model, **Build in SolidWorks** lets Claude rebuild that model in your own SolidWorks as an editable `.SLDPRT` with a feature tree. It uses the app's Anthropic API key, so every build costs money.

## Use it

1. Open SolidWorks. Close any dialog box in it.
2. In the app, open a project that has a model (step 4, **Model**).
3. Under **SolidWorks part**, set a cost limit ($0.50 to $10; $3 is filled in), click **Build in SolidWorks** and confirm with **Start building**.
4. Leave SolidWorks alone until the build ends. Progress and cost are shown; **Stop build** stops after the current step.
5. Check the picture and the comparison, then accept the part. **Download SLDPRT** appears only after that.

It needs Windows, SolidWorks and `uv` on the same computer. Only one build runs at a time. Do not use the `solidworks` tools in a Claude chat during a build: both would work in the same SolidWorks.

## What it does and does not check

- The app exports the SolidWorks part and measures it against the confirmed model. "Matches" means: one solid, every outer edge within 0.01 mm, and missing plus extra material at most 0.01 % of the volume.
- It does **not** compare the part with the drawing. If the confirmed model misread the drawing, the SolidWorks part has the same mistake.
- Curved shapes can differ slightly, because SolidWorks and the app's CAD engine compute smooth surfaces differently.

## How it is limited

- **Cost:** one consent covers one build. Before each request the app works out its worst-case price and does not send it if that could pass the limit. A dropped request counts at its worst case, because it may still be billed. At most 80 requests per build. A model whose price is not listed in `PRICES` is refused; update that table when prices or models change.
- **No hidden retries:** a request refused as busy, or dropped, is repeated at most twice in a build step, and is logged and counted.
- **Free checks first:** SolidWorks, the API key and the connection are checked before the first paid request.
- **Tools:** Claude gets an explicit list of modelling and inspection tools (`ALLOWED_TOOLS`). It has no tool that takes a file path, opens or saves files, touches other documents, or runs code or macros. The app creates the part, saves it and closes it.
- **What is sent:** the confirmed geometry data and script, the pictures of the model, and the tool results. The drawing is not sent again.
- **Server:** `solidworks-mcp` 0.22.2 by hjbaard (MIT), pinned in `SERVER`, started with `uvx`. It does not receive the API key. Its developer announced on 23 December 2026 that they are stopping.

Files are in `outputs/showcase/<session>/<model>/solidworks/<build>/`: `part.SLDPRT`, `part.step`, `view.png`, `status.json`, `log.jsonl` (every request and tool call) and, once accepted, `acceptance_receipt.json`.
