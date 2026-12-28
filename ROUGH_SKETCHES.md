# Rough sketches: benchmark and measuring

Detailed, fully dimensioned drawings now give exact CAD. Rough sketches do not carry enough
information for that, so the goal for them is: correct shape and features, the sizes the user
cares about exact, everything else proportionate, labelled and editable. This page covers the
first two building blocks (3 Dec 2026). Neither makes any AI request.

## 1. Rough benchmark (`scripts/make_rough_drawings.py`)

Generated from the exact reference CAD of challenges 03–09, at three levels, all with front,
right-side and top views projected from the reference solid (`sketch_to_cad/hlr_views.py`):

| Level | What the drawing gives |
|---|---|
| `partial` | Clean views, overall size, a short note with 3–4 key dimensions |
| `overall` | Clean views, overall size only |
| `sketch` | Hand-drawn-style wobbly lines and ONE dimension only |

Output: `examples/drawings/rough/challenge_XX_<level>.png` (21 drawings) and
`examples/benchmarks/rough_manifest.json` (true scale, view boxes, pixel ends of every printed
dimension). Run the `create_challenge_XX.py` scripts first: the reference STEP files live in the
Git-ignored `outputs/reference/`.

Score any export against a reference (bounding-box-centre alignment is applied as well, because
rough drawings do not fix the origin):

```powershell
.\.venv\Scripts\python.exe scripts/score_against_reference.py path\to\blank.step 05
```

It reports size error per axis, volume ratio, extra/missing volume and IoU (common ÷ union).
Checked on the Challenge 06 AI export: IoU 1.0000, size error 0.

## 2. Measuring a sketch from one known size (`sketch_to_cad/sketch_measure.py`)

Deterministic, local, no AI. The user gives the two ends of one real dimension and its value
(sets the scale) and a box around each view. Ink crossing the box edge (extension lines,
dimension lines, nearby text) is ignored; ink wholly inside is the view, measured row by row to
the centre of each stroke and sampled at 19 heights. Values are "scaled from sketch": as good as
the drawing and the clicks, never a measured fact about the real part.

### Accuracy (`scripts/eval_measurement.py`, all 21 drawings, front and side views)

Scale from the first printed dimension, clicked exactly and again with each click 3 px outward.
Widths are compared with the reference cross-section at the same height (3 px height tolerance
at sudden steps such as a flange top).

| | Exact clicks | Clicks 3 px off |
|---|---|---|
| Overall sizes, clean levels | within ±0.4 mm | within about ±2 mm (09: up to −4 mm) |
| Overall sizes, sketch level | within ±1.1 mm | within about ±1.8 mm |
| Median width error | 0.0–0.3 mm per drawing | 0.3–1.2 mm per drawing |
| Measurements within 1 mm | 82–100 % | 34–100 % |

Main lessons: measuring itself is accurate even on wobbly hand lines; the error is dominated by
where the user clicks for the known dimension (3 px on a short dimension shifts the scale by up
to 1.75 %). The UI should ask for the longest known dimension and offer zoomed clicking. Small
parts (Challenge 08 phone, 8.4 mm thick in some views) are the hardest: one pixel is a large
fraction of the size. Full numbers: `examples/benchmarks/measurement_eval.json`.

### Limits

- Measures outer silhouettes per view, not hidden or internal features, hole positions or
  depths; those still need dimensions, AI interpretation or user answers.
- Assumes each view is a true orthographic projection at one scale. Perspective sketches,
  inconsistent scales between views and shading are not handled.
- Dimension and extension lines must cross the view box edge (normal practice) or be thinner
  than the outline.

## 3. Claude baseline on rough drawings (3 Dec 2026, founder-approved paid run)

`scripts/run_rough_baseline.py`: one Claude CAD-scripting request per drawing (no repair, no retry),
proposal taken as-is (questions unanswered), script run only in the limited worker with the normal
checks, export scored against the reference. 9 drawings, 101,700 input / 66,775 output tokens in
total. Results in `outputs/rough_baseline/` (results.json, orientation_scores.json).

"Best IoU" also tries mirroring and swapping X/Y, because the rough drawings label views FRONT /
RIGHT SIDE / TOP without fixing which end is +Y, and the prompt's mouse rule ("front at +Y")
conflicts with a FRONT view drawn from −Y.

| Drawing | Result | IoU as built | Best IoU (mirror/swap) | Notes |
|---|---|---|---|---|
| 05 partial | built | 0.351 | **0.994** | mirrored in X and Y; shape right |
| 05 overall | built | 0.994 | **0.994** | |
| 05 sketch | built | 0.352 | **0.994** | mirrored in Y; from ONE dimension |
| 06 partial | failed | – | – | its own section check at Y = −30 failed |
| 06 overall | built | 0.763 | 0.763 | solid inside: internal bores are hidden in outside views (+31 % volume) |
| 06 sketch | blocked | – | – | returned null height/depth with 5 questions instead of guessing |
| 09 partial | built | 0.876 | 0.876 | 10 % volume missing (thinner body) |
| 09 overall | failed | – | – | loft overshoot: Y ±32.59 vs declared ±32.5 (0.05 mm tolerance) |
| 09 sketch | built | 0.537 | **0.883** | X/Y swapped and mirrored; sizes within 1.4 mm once rotated |

Lessons:
- Visible outside shape is read well even from a one-dimension sketch (05 sketch: 0.994 once
  oriented). The biggest single loss is orientation: fix the convention, not the geometry.
- Hidden internal features (06 bores) cannot come from outside views: the AI fills the part solid.
  Rough drawings need a section view, a note, or a user answer for internals.
- With too little information the AI correctly asks instead of inventing (06 sketch); in the app
  the measuring step should supply those values as "scaled from sketch".
- Smooth lofts still overshoot the declared envelope slightly (09 overall).

### Re-run after the orientation fix (v2, same day, founder-approved)

Same 9 drawings, same runner (`run_rough_baseline.py v2` → `outputs/rough_baseline_v2/`),
105,345 input / 57,390 output tokens. IoU as built (after centre alignment):

| Drawing | First run | After orientation fix |
|---|---|---|
| 05 partial | 0.351 | **1.000** |
| 05 overall | 0.994 | 0.995 |
| 05 sketch (one size) | 0.352 | **0.995** |
| 06 partial | failed (own section check) | **0.959** |
| 06 overall | 0.763 | 0.711 (still solid inside, +41 % volume) |
| 06 sketch | blocked (asked 5 questions) | 0.817 (estimated 120 × 120 × 85, asked 3) |
| 09 partial | 0.876 | 0.886 |
| 09 overall | failed (0.09 mm loft overshoot) | failed (STL not a closed manifold) |
| 09 sketch | 0.537 | **0.883** |

Built 8 of 9 (was 6). As-built IoU now equals the best mirror/swap IoU for every drawing: the
orientation losses are gone. Caveats: one run per drawing, so run-to-run variation is not
measured (06 sketch building this time is a different choice by the model, not the orientation
fix); hidden internal features (06 overall) remain the main accuracy loss; 09 overall failed a
new mesh check and is not yet diagnosed (its export folder was not kept).

### With sketch measurements (same day, founder-approved)

`run_rough_baseline.py measured --measure` → `outputs/rough_baseline_measured/`: the same 9 drawings,
each request now carrying the app's "scaled from sketch" table, built from simulated careful clicks
(first printed dimension exact, view boxes 12 px outside the part). 119,682 input / 63,805 output
tokens. IoU as built (after centre alignment):

| Drawing | v2 (no measurements) | With measurements |
|---|---|---|
| 05 partial | 1.000 | 0.958 |
| 05 overall | 0.995 | 0.968 |
| 05 sketch | 0.995 | 0.953 |
| 06 partial | 0.959 | **0.979** |
| 06 overall | 0.711 (+41 % volume) | **0.801** (+24 %) |
| 06 sketch | 0.817 | 0.749 (+31 % volume) |
| 09 partial | 0.886 | failed: loft overshoot, Y ±32.70 vs ±32.5 |
| 09 overall | failed (STL not closed) | **≈0.84** (point-sampled, see below) |
| 09 sketch | 0.883 (size off 1.4 / 0.9 mm) | failed: loft overshoot, Y ±32.38 vs ±32.2 |

Built 7 of 9 (v2: 8). Every model that built had exact overall size. Not an overall improvement:
- Bracket (−3 to −4 %): the outer shape was already right. With the table, Claude labelled
  internal details "scaled from sketch" and used pixel-scaled odd values (bore at Z 43.5 instead of
  45, R9 instead of R10, slots 23 long instead of 24, shifted holes). Without it, it picked round
  design values, which match a designed part. The table does not even measure those features: the
  prompt wording ("whole or half mm is fine") nudged it off round numbers.
- Pump: better where outside shape mattered; internals are still the main loss (still too solid).
- Bottle: the table's 19 stations encouraged smooth lofts through measured widths, and two of
  them overshot the declared envelope by 0.18–0.2 mm (limit 0.05).
- One run per drawing; differences of a few percent are within likely run-to-run variation.

Scorer fix found here: for 09 overall the CAD booleans failed silently and the first score read
IoU 0.000 for a correctly sized model. `reference_score.py` now cross-checks both cuts against a
direct intersection and the bounding-box overlap; on disagreement it reports `boolean_ok: false`
and a 4000-point sampled IoU (about ±0.01) instead. All saved exports from the three runs were
re-scored: every other score is unchanged.

Prompt change made afterwards (founder approved, same day; `measurement_prompt` in
`sketch_measure.py`): the table is for outer silhouette and overall size only; snap each used value
to the nearest round design value (whole mm, multiple of 5 above about 20 mm) within the stated
error (3 px of scale, at least ±1 mm); never carry tenths into the model; holes, bores, slots,
radii and thicknesses are not measured and must not be called "scaled from sketch"; stations are
for choosing a few rounded sections built with exact arcs/lines or a ruled loft, staying inside
the declared size. Not yet re-measured: that needs another paid run.

### With measurements, reworded prompt (measured2, same day, founder-approved)

`run_rough_baseline.py measured2 --measure`, same 9 drawings and simulated clicks, prompt wording as
changed above. 123,291 input / 58,990 output tokens. Aligned IoU (failed = 0 in the mean):

| Drawing | v2 (none) | Measured, first wording | Measured, reworded |
|---|---|---|---|
| 05 partial | 1.000 | 0.958 | 0.994 |
| 05 overall | 0.995 | 0.968 | 0.994 |
| 05 sketch | 0.995 | 0.953 | 0.950 |
| 06 partial | 0.959 | 0.979 | 0.956 |
| 06 overall | 0.711 | 0.801 | **0.820** |
| 06 sketch | 0.817 | 0.749 | 0.748 |
| 09 partial | 0.886 | failed | 0.865 |
| 09 overall | failed | ≈0.84 | **0.914** |
| 09 sketch | 0.883 | failed | 0.847 |
| **Built** | 8 / 9 | 7 / 9 | **9 / 9** |
| **Mean IoU** | 0.805 | 0.694 | **0.899** |

First run where every rough drawing built, with exact overall size on 8 of 9 (09 sketch 1 mm wide).
The gain is mostly reliability: no envelope overshoots this time. Per-drawing quality is similar to
v2: within about ±0.04 except 06 overall (better) and 06 sketch (worse, in both measured runs: too
solid, +32 % volume). Internal details read from a wobbly sketch are still approximate (05 sketch:
bore Z 44 vs 45, holes Ø5.5 vs Ø6, gusset inset 3 vs 2 mm). Single runs, so differences of a few
hundredths are within likely run-to-run variation.

## Next steps (not started)

1. DONE 3 Dec 2026 (prompt only): labelled orthographic views now use drafting directions (FRONT
   from −Y, TOP from +Z, RIGHT SIDE from +X, LEFT SIDE from −X; explicit directions on the drawing
   win; never mirror, rotate or swap X/Y). The mouse rule (forward end at +Y) applies only to
   unlabelled concept images (since 24 Dec 2026: only unlabelled flat views; 3D sketches use the drafting
   frame, left visible side = FRONT). Not yet re-measured: re-running the same 9 drawings is paid and needs
   approval. The review sheet's FRONT panel still looks from +Y but is labelled with its direction.
2. DONE 3 Dec 2026 (local, no AI request made): measuring step in the browser app, see
   SHOWCASE.md "Measuring a rough sketch". The server re-measures the uploaded drawing from the
   user's clicks (`/api/measure`, `MeasureRequest` in `sketch_measure.py`) and appends the
   overall sizes and 19-height station tables per view to the Gemini/Claude scripting prompt as
   "scaled from sketch" evidence; the review lists it under Evidence. Tests:
   `tests/test_measure_app.py` (simulated Claude client). Browser check on the sample drawing:
   100 × 60 outline measured as 99.9 × 59.8 mm.
3. DONE 3 Dec 2026: compared with and without measurements (table above). Mixed result; prompt
   wording for measured values needs the change suggested above before measurements help.

## Estimated sizes (9 December 2026)

A rough sketch with one or two written sizes no longer stops at questions about the missing overall sizes. Claude estimates them as round design values and lists each as an assumption starting "ESTIMATE:"; the review shows them as AI estimates for you to accept or change before confirming. A sketch with no real size at all is still asked for one. See PROGRESS.md for the baseline that led to this.
