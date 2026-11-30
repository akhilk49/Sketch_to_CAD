# Mouse loft prototype

Version 3 adds a bounded solid loft to the existing engine. Versions 1 and 2 retain their rounded profiles and cuts. This first mouse is a **solid outer-body proposal**, not a hollow housing or a unique reconstruction of the concept drawing. Section dimensions below are proposed design inputs. No Gemini request was made.

## Proposed cross-sections

X is width, Y is length (front +Y), Z is height above the flat underside. Every section is symmetric about X=0 and lies in an XZ plane at its specified Y. Its upper curve is a half ellipse, with a straight bottom at Z=0. Smooth interpolation joins eight closed profiles and caps both ends.

| Section | Y position mm | Width X mm | Height Z mm |
|---|---:|---:|---:|
| Rear cap | -60 | 4 | 3 |
| Rear | -50 | 38 | 22 |
| Rear shoulder | -35 | 58 | 35 |
| Crown | -15 | 65 | 40 |
| Middle | 5 | 62 | 36 |
| Front shoulder | 25 | 58 | 27 |
| Front | 45 | 45 | 17 |
| Front cap | 60 | 8 | 6 |

The finite end sections create small flat end caps. Changing widths/heights or stations changes the proposed silhouette. Overall nominal dimensions: X=65, Y=120, Z=40 mm. The legacy IR names `width_mm`, `height_mm`, `depth_mm` still mean X/Y/Z respectively; section `height_mm` means Z height.

## Review in the showcase

1. Stop your showcase with Ctrl+C and restart: `.\.venv\Scripts\python.exe -m sketch_to_cad.showcase`. Refresh the browser.
2. Click **Review mouse loft proposal**. It creates a fresh, unconfirmed design proposal without calling Gemini. The earlier blocked Gemini mouse interpretation remains unchanged.
3. Review all eight section cards and assumptions. To change sections, expand **Advanced: edit Geometry IR**, edit `sections`, and click **Save corrections as new revision**. If you change the maximum width/height or end positions, update the corresponding overall dimensions too.
4. Tick the review checkbox, click **Confirm interpretation**, then **Generate CAD**. Inspect the actual STL preview and download STEP/STL. Changes require a fresh confirmation.

The engineering reference exports are already in `outputs/mouse_body_loft/`. Those are direct structured-IR authoring outputs, not evidence of founder approval of an interpretation session.

## Validation and limits

The strict, immutable schema requires 2–16 unique, ordered, noncollapsed sections, at least 1 mm apart, centered end positions, finite bounded dimensions and matching overall section maxima. Unknown profiles, interpolation modes and cuts are rejected. Version 3 currently supports no holes, recesses, shelling or wall thickness. Existing version 1/2 cuts continue to work.

CAD checks verify one valid solid, positive bounded volume, envelope within 0.02 mm, each station's X/Z bounds, half-ellipse area and sampled curved boundary. Smooth splines can overshoot between stations: envelope overshoot beyond tolerance is rejected; sections must then be adjusted or interpolation set to `ruled` (straight interpolation between stations, with visible joins). Geometry validity does not prove ergonomic quality or drawing fidelity.

Ruled volume is independently integrated analytically. Smooth loft volume has no simple analytic formula, so `analytic_volume_mm3` is null. STEP re-import repeats station/envelope checks and compares CAD volume. Independent STL checks verify closed consistent manifold edges, nondegenerate triangles, bounds within 0.03 mm of CAD and volume within 0.1% of CAD. Export staging publishes only after all checks pass.

To reproduce into a new folder:

```powershell
.\.venv\Scripts\python.exe -m sketch_to_cad --input examples/lofts/mouse_body_v3.json --output outputs/mouse_body_loft_02
```

## Desktop inspection

SolidWorks: open `blank.step`, use millimetres, run Import Diagnostics, check one solid body. Measure overall X/Y/Z as 65/120/40 mm (within 0.02 mm). Use Section View planes perpendicular to Y at the table's stations; verify widths/heights and the flat underside. Expect a solid interior and small flat end caps. STEP is B-rep geometry, not a native editable SolidWorks loft feature tree.

Blender: import `blank.stl` with scale 0.001 and Scene Units Metric, Unit Scale 1. The model should measure 0.065 × 0.120 × 0.040 m. If the importer already converts millimetres, do not apply the conversion twice. Inspect the domed surface, front/rear shape and underside; use wireframe to inspect the tessellation. STL carries no units. Desktop checks remain pending until you inspect them.
