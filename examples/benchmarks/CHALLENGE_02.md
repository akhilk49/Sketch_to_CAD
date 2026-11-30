# Drawing interpretation challenge 02

Upload `examples/drawings/challenge_02.png` with **Choose a drawing** in the showcase and select real Gemini interpretation. This is a new, synthetic dimensioned drawing, not a preset in the mock provider. The 2400 × 1650 PNG includes a top view, complete feature schedule, coordinate datum and section A-A through P1/B1.

The design stays within the existing supported scope while testing more varied sizes, absolute positions, feature counts and blind depths. Do not feed the answer JSON to Gemini; use it only to compare the reviewed result.

## Expected geometry

Base: solid 140 × 90 × 30 mm, four R8 corners in the XY profile; X=width, Y=height, Z=depth. XY is centered, Z=0 to 30 mm. All cuts start at Z=30 and run downwards.

| ID | Type/size (mm) | X center | Y center | Depth |
|---|---|---:|---:|---:|
| P1 | Rectangular recess 70 × 34 | -10 | +4 | 4 |
| P2 | Rectangular recess 24 × 12 | +30 | -27 | 3 |
| H1 | Circular hole Ø5 | -56 | -31 | Through |
| H2 | Circular hole Ø5 | +56 | -31 | Through |
| H3 | Circular hole Ø5 | -56 | +31 | Through |
| H4 | Circular hole Ø5 | +56 | +31 | Through |
| B1 | Circular hole Ø8, flat bottom | +45 | +14 | 10 |
| B2 | Circular hole Ø6, flat bottom | -20 | -29 | 7 |

Expect **eight independent cuts**, one valid solid, square recess corners and no added edge fillets. Through-hole center spacing is 112 × 62 mm. P1 floor is Z=26, P2 floor Z=27, B1 floor Z=20 and B2 floor Z=23 mm.

Reference volume: **362,911.088243 mm³**. Computed as rounded blank volume minus `70×34×4 + 24×12×3 + 4×pi×2.5²×30 + pi×4²×10 + pi×3²×7`.

## Verification already performed

- Reference input `challenge_02_expected.json` passed the existing version 2 schema, placement/clearance checks and sequential CAD generation.
- One valid solid, bounding dimensions, analytic volume, all eight actual feature geometries and STEP re-import checks passed.
- Independent exported STL mesh validation passed. Reference exports are in `outputs/reference/challenge_02`, separate from the founder's upcoming Gemini interpretation.
- Drawing visually inspected for label readability, coordinate placement and section consistency.
- Gemini has not been called on this new drawing during creation. Interpretation success/corrections/latency are not measured yet; record the founder's actual results without inventing accuracy metrics.

Regenerate the image using `.venv\Scripts\python.exe scripts/create_challenge_drawing.py`. Generate a reference bundle using the normal structured-IR CLI with `--input examples/benchmarks/challenge_02_expected.json` and a fresh output folder. These reference commands are deterministic local engineering checks, not AI interpretation or user approval of an AI proposal.
