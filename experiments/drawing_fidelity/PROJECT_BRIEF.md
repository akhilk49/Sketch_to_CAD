# Project brief: drawing-faithful CAD experiment (handover)

Date: 9 December 2026. Project folder: `C:\Users\akhil\Documents\Codex\Sketch-to-CAD`.
Read `AGENTS.md`, `PROJECT_CONTEXT.md` and the end of `PROGRESS.md` first. This brief summarises the
experiment in `experiments/drawing_fidelity/` and what to do next.

## 1. Objective (founder decision, 8 Dec 2026)

Build CAD models that match a drawing **exactly, the way a skilled human CAD designer would model it**,
including free-form/organic parts. Simple dimensioned mechanical parts are not the differentiator;
"similar-looking blobs" count as failures. Fidelity must be **measured against every drawn view**, not
judged by bounding-box or validity checks. The next goal: much more complex models.

## 2. Ground rules

- **Do not change the app** (`sketch_to_cad/`, `showcase-ui/`, `tests/`). All work stays in
  `experiments/drawing_fidelity/`; it only *reads* app helpers. Merge into the app only after the founder
  is satisfied.
- The founder has no programming background. Explain in plain words, show pictures, ask before any
  paid Claude API request (every request is billed; one request per approval; no hidden retries).
- Never invent dimensions. A dimension printed on the sheet beats a measured one. Anything not on the
  sheet (depths, fillet radii, hidden shape) is an **assumption** and must be stated as such.
- Founder preferences learned in this work: drawn lines without obvious geometry become **shallow
  grooves** (0.3 wide × 0.15 deep); surfaces must be visibly smooth; the stem must flow into the head
  as one continuous piece; the founder may override the drawing (e.g. "there is no bump there").

## 3. Benchmark part

Earbud sheet: `outputs/showcase/3d5e16e80be84ad7823225197a0bd54a/drawing.png` (2200 × 1700 px).
- Scale 9.78 px/mm, from the sheet's own 28.2 (276 px) and 17.6 (172 px) dimensions.
- Views (third-angle, orthographic): A front from -Y (nozzle side), B side from +X, C rear from +Y,
  D side from -X; plus an iso view and an underside view (not used for scoring).
- B and mirrored D agree to p95 0.2 mm, so the side views are trustworthy. View A's outline is
  polluted by dimension leaders and is not scored; view C supplies X widths.
- Datum: Z = 0 at stem bottom; Y = 0 midway between head front face and stem back (+Y toward stem);
  X = 0 on the stem centre line. Height 30.9 mm (the sheet's 28.2 runs only to the rear shoulder).

## 4. What exists (all in `experiments/drawing_fidelity/`)

| File | Purpose |
|---|---|
| `earbud_views.json` | Registers the sheet: path, scale, view boxes and directions |
| `fidelity.py` | Scores a model STL against each view: filled outline, best-fit alignment, IoU, boundary deviation (max/p95/mean mm), red/blue overlay |
| `silhouette_build.py` | v1 outline-driven builder: reads views B and C every 0.5 mm, one ellipse per height touching all four extents, separate head/stem/nozzle lofts |
| `silhouette_build2.py` | Bulb + back-ridge experiment and `fair()` (smoothing-spline fairing); the ridge body was abandoned (valleys), `fair()` is still used |
| `silhouette_build_faired.py` | **Current builder** (v14 → v22): v1 construction + fairing + underside dome + tiny tip ring |
| `surface_features.py` | Recesses (vents, ovals, slots), grooves (stem bands, parting line, hatched-ridge line, nozzle rings), nozzle Ø6.0 with base round, bulb-bottom round, joint-edge finder |
| `run_model.py` | Runs a script through the app's restricted interpreter, applies experiment-only finishing steps (flags below), self-intersection check, STEP/STL export, renders, scores |
| `vtk_render.py` | CAD-viewer-style smooth-shaded renders (VTK 9.6.2) next to the sheet views |
| `edge_overlay.py` + `drafting_edges.py` | Model edges (seams/tangent joins hidden) drawn in red on the sheet views |
| `waviness.py` | Measures true surface ripple on the B-rep (µm) with ray casts; separates real waves from render artefacts |
| `diag.py` | Finds which loft section window folds |
| `test_fidelity.py` | Self-test of the scorer |

Current best model: **`outputs/fidelity/v22/`** (`model.step`, `model.stl`, renders, `scores.json`).

Rebuild v22 (from `experiments/drawing_fidelity`, ~10 min):

    ..\..\.venv\Scripts\python silhouette_build_faired.py earbud_views.json ..\..\outputs\fidelity\v22.cadscript
    set FILLET_MODE=joint
    ..\..\.venv\Scripts\python run_model.py earbud_views.json ..\..\outputs\fidelity\v22.cadscript ..\..\outputs\fidelity\v22 3.0 features grooves ridgeline nozzlebase
    ..\..\.venv\Scripts\python vtk_render.py ..\..\outputs\fidelity\v22\model.stl <sheet.png> ..\..\outputs\fidelity\v22\vtk_sheet_vs_model.png

`run_model.py` args: views, script, out dir, fillet radius, then flags `features`, `grooves`,
`ridgeline`, `nozzlebase`, `bottomround`, `pointbottom`; env `FILLET_MODE=joint|crease`.

## 5. v22 status

- One valid solid, STEP re-imports valid, 3,321 mm³, all 12+ detail cuts succeed.
- Outline fidelity (95% of outline within): rear C 0.20 mm; sides B 0.65, D 0.69 mm (the side-view
  gap is the drawn underside dip the founder asked to remove).
- Surface ripple 0.6–2.6 µm head, ~0 stem (measured on the CAD surface).
- Features: nozzle Ø6.0 (rounded base) + Ø4.2 mesh recess; nozzle ring grooves Ø7.8/Ø9.3; front vent,
  side vent (shortened to Z 16.8–21.65), rear oval, stem sensor oval, top slot, two nozzle slots,
  stem-bottom slot; grooves: stem bands Z 3.07/7.06, head parting line (plane fit), hatched-ridge line;
  3 mm stem/head blend; underside dome closing to a ~0.5 × 0.9 mm tip.
- Assumed (not on the sheet): all recess/groove depths and widths, fillet radii, ear-tip seal ring
  (note 2) not modelled, internal geometry.

## 6. Lessons learned (important for complex models)

1. **Outlines are not shape.** Matching two silhouettes allows many 3D forms; interior drawn lines
   (hatch boundaries, parting lines) carry the real form information and must be read too.
2. **Never loft through raw pixel measurements.** 1 px ≈ 0.1 mm jitter becomes visible ripples. Fit
   smooth curves first (`fair()`, PCHIP for traced points), then build.
3. **Render properly before judging.** Flat-shaded triangle renders showed fake waves; use
   `vtk_render.py` and `waviness.py`.
4. **OCC loft pitfalls:** long smooth lofts through many near-equal sections oscillate/fold (use ~1 mm
   spacing where shape is slow, 0.5 mm where fast); tiny end caps next to large sections fold; a
   true single-point loft end breaks later booleans; fusing two separate bodies leaves valleys
   (blend them, or build one body).
5. **Boolean pitfalls:** coincident prism walls make cuts silently return near-empty results (clip with
   a slightly larger prism); always verify each cut removed material and the result is one valid solid;
   recesses whose outline hangs off a surface edge fold.
6. **Operation order matters:** a fillet can consume edges another step needs (bottom round before
   joint blend; grooves before recesses).
7. The app's restricted script language lacks: edge selection by region, vertex-ended lofts, the
   recess/groove construction. These are experiment-only finishing steps today.

## 7. Next steps toward much more complex models

1. **Generalise view registration**: detect views, directions and scale automatically (or with AI
   proposals confirmed by the user) instead of hand-written `earbud_views.json`.
2. **Read interior lines**, not just outlines: trace every drawn curve per view, classify (silhouette,
   tangent edge, parting line, feature outline, hidden, dimension/annotation) and match model edges to
   them; extend `edge_overlay.py` into a scored metric (edge deviation in mm).
3. **Better surface construction**: curve-network / boundary surfaces (guide curves from multiple views),
   sweeps along spines, true fillets/blends; consider `OCP` GeomFill/BRepFill or NURBS fitting to
   points from several views, instead of one-ellipse-per-height lofts.
4. **Feature recognition**: detect vents, slots, holes, grooves, bosses from each view automatically and
   place them with confirmed dimensions; keep the "dimension beats measurement" rule.
5. **Fidelity-driven loop with Claude** (paid, needs founder approval and a request budget): give the
   model the overlays and per-view deviations each iteration; stop at ±tolerance on every view.
6. **More benchmarks**: harder sheets (multiple bodies, assemblies-in-one-part, freeform plus prismatic
   features); define pass criteria per view (e.g. p95 ≤ sheet tolerance, all drawn edges matched).
7. **Bring into the app** only after founder sign-off: add region edge selectors, recess/groove
   operations and the fidelity check to the restricted language and review workflow, with tests.

## 8. Facts not to lose

- Gemini was removed; Claude (`claude-opus-5-5`, key in ignored `.env`) is the only AI provider.
- Network drops have happened mid-request; billing for dropped requests is unknown.
- Founder session `74bb258b…` has used all 3 repairs; `3d5e16e8…` also used 3.
- Builds take ~10 minutes each because of the many booleans; run them in the background.
