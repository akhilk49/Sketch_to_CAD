# Prompt for creating new test drawings in another chat

Copy everything inside the box below into a new chat. Nothing in it is secret. It describes what the
tool can read, so the new drawings test it fairly. Bring each finished drawing (PNG) and its answer
key (JSON) back into this project: drawings go in `examples/drawings/`, answer keys in
`examples/benchmarks/`.

````text
I am testing a prototype called Sketch-to-CAD. You upload a 2D engineering drawing (PNG/JPG). An AI
(Claude) reads it, writes a CAD modelling plan and a restricted CadQuery script, a person reviews and
confirms it, and the app then builds ONE solid part and exports STEP and STL files. I need new test
drawings to check how well it works. Please help me create them.

HOW TO PRODUCE EACH DRAWING
- Write a Python script (Pillow or matplotlib) that draws it, so every line is placed from exact
  numbers, then run it and give me the PNG. Do not use an image-generation model: those drawings
  look plausible, but their dimensions don't match their lines, which makes them useless for testing.
- PNG, white background, black lines, about 2400 x 1800 px (at most 10 MB and 25 million pixels).
  Text at least about 18 px tall so it is readable after scaling.

DRAWING CONVENTIONS THE TOOL EXPECTS
- Units: millimetres. Write "ALL DIMENSIONS IN MM" in the title block.
- Third-angle orthographic views, each with a clear label under it, using these directions:
  FRONT = seen from -Y looking toward +Y (+X to the right, +Z up on the paper);
  TOP = seen from +Z looking down (+X to the right, +Y up on the paper);
  RIGHT SIDE = seen from +X (+Y to the right, +Z up);
  LEFT SIDE = seen from -X. Add SECTION A-A views for internal features (bores, cavities,
  counterbores); the cut line must be marked on another view.
- Z is up and the part's underside sits at Z = 0. If the part has a datum/origin, mark it
  (e.g. "DATUM: X0 Y0 at bore centre").
- Dimension lines with arrowheads and extension lines; extension lines must not touch the part
  outline (leave a small gap). Keep dimension text outside the part outline.
- Hidden edges as dashed lines, centre lines as chain (long-short) lines, hole sizes as Ø.
- Leave clear white space between views (at least 60 px), so each view can be boxed on its own.
- Title block: part name, "ALL DIMENSIONS IN MM", drawing number (e.g. CHALLENGE 10, REV A).
- Generic parts only: no brand names, logos or copies of real commercial products.

WHAT THE TOOL CAN BUILD (stay inside this)
- One solid body per drawing (no assemblies, no separate loose parts).
- Blocks, plates, rounded rectangles, cylinders, revolved profiles (turned parts), extrusions of
  sketched profiles, lofts between a few cross-sections, shells and pockets/cavities.
- Through holes, blind holes (give depth), counterbores, countersinks, slots, rectangular recesses,
  bolt patterns on a pitch-circle diameter (PCD), ribs/gussets, bosses, fillets and chamfers.
- Avoid: threads (write "M6 TAPPED" if you like, but it will be modelled as a plain hole),
  engraved or embossed text, knurling, springs, freeform organic surfaces, moving parts.
- Keep a part to roughly 40 or fewer features; very large repeated patterns (hundreds of holes)
  can exceed the tool's per-script work limits.

PLEASE CREATE A SET AT THREE DIFFICULTY LEVELS
1. Fully dimensioned (every feature dimensioned, includes a section view where needed). This tests
   accuracy: the model should come out exact.
2. Partly dimensioned (overall size plus 3-4 key dimensions in a note; other features drawn to
   scale but not dimensioned). This tests sensible estimation and whether the AI asks questions.
3. Rough sketch (hand-drawn-looking, slightly wobbly lines, ONE dimension only, ideally the
   longest one). This tests the app's sketch-measuring step, which scales everything else from
   that one dimension. Draw it to scale anyway, so the proportions are true.
Suggested parts (each different from these already tested: rounded enclosure blank, ribbed
L-bracket, flanged pump housing, hollow gearbox housing, slim phone body, trigger spray bottle):
a stepped shaft with keyway flat and chamfers; a pipe flange tee; a motor mounting plate with
slots and a central boss; a pulley/sheave (revolved, with hub and grooves); a hinge knuckle
block; a heat-sink base with fins; a valve body with crossing bores. Pick 3-5 of these or similar.

FOR EVERY DRAWING ALSO GIVE ME AN ANSWER KEY (JSON)
Something like this, with every true value, so I can check the AI's model:
{
  "part": "Pulley (Challenge 10)",
  "units": "mm",
  "level": "full | partial | sketch",
  "datum": "origin on the axis at the underside; Z up along the axis",
  "features": { ... every dimension, named clearly, e.g. "hub": {"d": 30, "length": 25} ... },
  "reference": {"bounds_mm": [[xmin, xmax], [ymin, ymax], [zmin, zmax]],
                "volume_mm3": <exact value if you can compute it analytically, else null>}
}
Compute the volume from geometry formulas (show the working) rather than guessing; say "null" if
it is not practical. For the rough sketch, also list the one printed dimension and the pixel
coordinates of its two ends.

Before drawing, show me a short table of the parts you propose with their main dimensions so I
can approve them. Then produce one drawing plus answer key at a time.
````

## After the drawings come back

- Run each in the app: **Claude · experimental CAD scripting**, consent, **Analyze drawing**, review,
  confirm, **Generate CAD**. Each Analyze is one billed Claude request.
- For a rough sketch, use **Open measuring tool** first: click the ends of the one printed dimension,
  type its value, box each view, **Measure**, **Use these measurements**.
- Ask Claude in this project to compare the exported STEP with the answer key, or build an exact
  reference model with a `scripts/create_challenge_XX.py` script and score it with
  `scripts/score_against_reference.py`.
