# Drawing-fidelity experiment (separate from the app)

Nothing here is used by the app, except that the scoring functions moved to `sketch_to_cad/fidelity.py` on 9 Dec 2026 (`fidelity.py` here now imports them and keeps the sheet runner). It only reads app helpers (`sketch_to_cad.mesh`, `sketch_to_cad.sketch_measure`).

`fidelity.py` compares a CAD mesh (STL) with each view drawn on a sheet:
1. Extracts the drawn outline as a filled silhouette (gaps bridged, thin dimension lines stripped).
2. Renders the mesh's straight-on silhouette from the same direction at the sheet's scale.
3. Slides the model onto the drawing where they overlap best.
4. Reports IoU and boundary deviation in mm (max, 95th percentile, mean) and writes `overlay.png`
   (red = drawn only, blue = model only, grey = both).

Run (from the project folder):

    .venv\Scripts\python experiments\drawing_fidelity\fidelity.py experiments\drawing_fidelity\earbud_views.json <model.stl> <out folder>

`earbud_views.json` registers the founder's earbud sheet: scale 9.78 px/mm (from its 28.2 and 17.6 dimensions)
and assumed view directions (A from -Y, B from +X, C from +Y, D from -X).

Limits: outlines only (inner lines such as parting lines and sensor ovals are not compared yet);
best-fit alignment hides a pure position offset; view A still includes two dimension-leader stubs.
Self-test: `cd experiments\drawing_fidelity` then `..\..\.venv\Scripts\python -m pytest -q test_fidelity.py`.

## Outline-driven model (no AI)
`silhouette_build.py earbud_views.json out.cadscript` writes a CAD script from the side (B) and rear (C)
outlines; `run_model.py earbud_views.json out.cadscript out_dir [fillet_mm]` builds, checks, exports and scores it.
Best result so far: `outputs/fidelity/silhouette_v5/` (p95 0.10–0.23 mm on views B, C, D).
