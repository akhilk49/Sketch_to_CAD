# Check the first CAD model

The automated geometry/export checks passed. The founder subsequently confirmed that the first 100 × 60 × 25 mm model is as specified; detailed per-application results were not supplied. These instructions remain available for repeat checks in your installed desktop applications; menu wording may vary by version. Do not replace the original exports while checking.

## Files

Project folder: `C:\Users\akhil\Documents\Codex\Sketch-to-CAD`

Main output: `outputs\blank_100x60x25`

- `blank.step`: exact B-rep solid with millimetre units, for SolidWorks.
- `blank.stl`: triangulated surface with coordinates expressed in millimetres; STL stores no unit metadata.
- `input.json`: the validated dimensions and coordinate convention used to build this version.
- `validation.json`: actual automated check results, including the STEP re-import.

Expected: one solid blank, 100 mm along X, 60 mm along Y, 25 mm along Z; four 5 mm rounded profile corners. No cavity, holes or rounded front/back rims. The XY profile is centered on the origin, spanning X=-50 to +50, Y=-30 to +30; Z=0 to 25.

## SolidWorks: STEP

1. Open SolidWorks. Choose **File → Open**. Set the file type to **STEP** (or All Files), navigate to the main output folder above and open `blank.step`.
2. If import options offer **Unit of Import**, use **File specified unit**. If prompted for import type, import as a solid/part. A 3D Interconnect/imported feature is normal; native sketches and extrusion history are not included.
3. Press **F** to fit the model; **Ctrl+7** normally selects isometric view. Set the bottom-right document units to **MMGS** so measurements display in millimetres.
4. Expand **Solid Bodies** in the FeatureManager tree if available. Expect **one solid body**, with no surface-only result.
5. Choose **Tools → Evaluate → Measure**. Clear the selection between checks. Select opposite flat side faces to measure **100 mm** and **60 mm**; select the two large flat end faces to measure **25 mm**. Ctrl-click to select the second face. Measure minimum/perpendicular separation rather than face-center distance.
6. Select a curved corner face or one of its quarter-circle rim edges in Measure. Expect **radius 5 mm**, or diameter 10 mm if the tool reports diameter.
7. Under **Tools → Evaluate → Mass Properties**, check volume: approximately **149,463.495408 mm³** (149.463495 cm³). Material assignment changes mass but not this geometric volume.
8. If offered, run **Import Diagnostics**. It is also available through **Tools → Evaluate → Import Diagnostics** for supported imported bodies. Expect no faulty faces or gaps. If unavailable with your import mode, record that rather than changing global import settings merely to enable it.
9. Optionally save a separate `.SLDPRT` copy in the output folder. Keep the original STEP and JSON files.

If dimensions are 25.4× or 1000× off, check the import unit choice and measurement display units. If only surfaces or graphics were imported, revisit import mode; do not accept that as the expected solid result.

Official references: [STEP import](https://help.solidworks.com/2025/english/SolidWorks/sldworks/t_reading_step_iges_acis_sw.htm), [Measure](https://help.solidworks.com/2024/English/SWConnected/swdotworks/HIDD_MEASURE.htm), [Import Diagnostics](https://help.solidworks.com/2024/english/SolidWorks/sldworks/c_Import_Diagnostics_Overview.htm).

## Blender: STL

Use a new scene or an empty scene so imported geometry is easy to identify. Preserve any unsaved existing Blender work first.

1. In the right-hand **Properties** editor open **Scene Properties → Units**. Set **Unit System = Metric**, **Unit Scale = 1.000**, **Length = Millimeters**. Keep Unit Scale at 1 for the import procedure below.
2. Choose **File → Import → STL (.stl)** and navigate to `outputs\blank_100x60x25\blank.stl`.
3. In the import options set **Scale = 0.001**. If **Scene Unit** / **Use Scene Unit** is available, turn it **off**. Set **Forward = Y** and **Up = Z** if axis controls are shown, to preserve our XYZ mapping. Then click **Import STL**. The scale converts millimetre coordinates to Blender's metre-based scene convention; merely changing the Length display does not perform that conversion.
4. Select the imported object in the Outliner. Put the pointer over the 3D viewport and press **Numpad .** to frame it, or choose **View → Frame Selected** if you have no numpad.
5. Press **N** in the viewport, open **Item → Transform**, and read **Dimensions**. Expect **X=100 mm, Y=60 mm, Z=25 mm**. Equivalently, 0.1 m × 0.06 m × 0.025 m. Check displayed dimensions rather than assuming the object Scale fields must have particular values.
6. Press **Numpad 7** (or **View → Viewpoint → Top**) to look down Z and see the 100 × 60 mm rounded profile. Blender's named Front view looks along a different axis from our drawing-profile convention; that difference is expected.
7. Orbit with the middle mouse button. Expect a solid-looking blank, four rounded vertical corners, flat end faces and sharp rim edges. Slight facets around curves are normal in STL. Object Mode → right-click → **Shade Smooth** may soften appearance but does not alter dimensions or the underlying mesh.
8. Optional mesh check: **Tab** to Edit Mode, **1** for vertex selection (top row, not numpad), **Alt+A** to deselect, then **Select → Select All by Trait → Non-Manifold**. Expect no vertices selected for this closed mesh. Return with **Tab**.

If X reads **100,000 mm**, it was imported 1000× too large. Remove only that imported object and re-import with Scale 0.001 and Scene Unit off. If X reads **0.1 mm**, it was scaled down twice; restore Unit Scale 1 and re-import once with the settings above. If Y/Z are swapped, check the import axes. Missing STL import menu: check your Blender version and whether its STL importer is enabled; do not use STEP as a substitute in Blender.

Official reference: [Blender STL import options](https://docs.blender.org/manual/en/5.1/files/import_export/stl.html).

## What to report

For future checks, record SolidWorks and Blender versions, measured dimensions, SolidWorks body count/radius/volume, and any import/diagnostic errors. The first model has been accepted by the founder; no detailed per-application log was supplied. For `outputs\blank_100x60x20`, the same procedure should show depth **20 mm** and CAD volume **119,570.796327 mm³**; manual acceptance of this separate variant has not been reported.

## Updated display recess model

Open `outputs\blank_with_display_recess\blank.step` in SolidWorks or `blank.stl` in Blender using the same unit/import settings above. The founder checked this revision and confirmed the recess is as specified; detailed per-application results were not supplied. These steps remain available for repeat checks.

- Outer dimensions remain 100 × 60 × 25 mm, with 5 mm outer profile radii.
- The top face at Z=25 mm has a square-corner rectangular recess, centered in X/Y, opening 60 × 30 mm. Its four wall faces are at X=±30 and Y=±15 mm.
- In SolidWorks Measure, select opposing internal wall faces to check 60 mm and 30 mm. Select the recess floor and the surrounding top face to check their 3 mm separation. Check border widths of 20 mm in X and 15 mm in Y if desired.
- The floor is at Z=22 mm, leaving 22 mm of material beneath it. It is a blind recess, not a through cut.
- Expect one solid body and volume 144,063.495408 mm³ in SolidWorks. In Blender, Dimensions still reads the overall 100 × 60 × 25 mm; inspect the recess separately in the viewport.
- Original accepted blank files remain in `outputs\blank_100x60x25`.

## Updated recess and four-hole model

Open `outputs\blank_with_recess_and_holes\blank.step` in SolidWorks or `blank.stl` in Blender with the same import settings above. The founder checked this revision and confirmed the four through-holes are as specified; detailed per-application results were not supplied. These instructions remain available for repeat checks.

- Expect the original 100 × 60 × 25 mm shape, R5 outer profile, centered 60 × 30 × 3 mm recess, plus four 4 mm diameter through-holes. They open on both top and bottom faces, away from the recess.
- Hole centers are X=±40 mm, Y=±20 mm: each center is 10 mm from each adjacent straight outer edge. The nearest bore rim is 8 mm from that edge. Center spacing is 80 mm horizontally and 40 mm vertically.
- In SolidWorks Measure, select a circular hole rim or cylindrical bore wall and check diameter 4 mm (radius 2 mm). For a circular rim, its center coordinates should match one of the listed positions. Use arc/circle measurement mode **Center to Center** when checking spacing between hole rims; clear selections between measurements. Selecting the rim and a straight outer edge may report an 8 mm minimum gap, which is expected for edge-to-rim measurement.
- Orbit to the underside to confirm all four openings, or use a section view. Expect one solid body, volume 142,806.858347 mm³. Confirm the recess still measures 60 × 30 mm and 3 mm deep.
- In Blender, keep import Scale 0.001, scene Metric/Unit Scale 1 and Scene Unit import option off. Overall Dimensions remains 100 × 60 × 25 mm. View from top and bottom to inspect the four open bores.

## Blind-hole engineering demo

Open `outputs\blind_holes_v2\blank.step` in SolidWorks or `blank.stl` in Blender with the same settings above. This separate mixed-feature demo does not modify the accepted design. The founder checked the demo and confirmed its hole diameters, depths and flat bottoms are as specified; detailed per-application results were not supplied. These instructions remain available for repeat checks.

- Blind hole at X=8, Y=14 mm: diameter 6 mm, depth 8 mm from Z=25, flat floor Z=17 mm.
- Blind hole at X=-30, Y=12 mm: diameter 4 mm, depth 5 mm from Z=25, flat floor Z=20 mm.
- The blind holes have no openings on the underside. Two other circular features are through-holes and do open on the underside.
- In SolidWorks, measure diameter on each blind bore, then select its flat floor and the surrounding top face to check 8 mm / 5 mm separation. A section view can make the retained floor visible. Expect one solid and volume 147,153.451272 mm³.
- In Blender, use the usual 0.001 import scale and inspect from above/below; the top view alone cannot prove blind depth. Overall dimensions remain 100 × 60 × 25 mm.
