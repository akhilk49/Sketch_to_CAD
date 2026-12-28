# 50 drawings through the real app: results, shortfalls and fixes

24 December 2026. Web app with the Claude API (claude-opus-5-5), describe-first flow, separate test storage.
App code was not changed. API cost: about $23.66 (computed from the recorded tokens, not from an invoice).

## Short answer

**Claude's CAD is better than the app lets you see.** Most losses come from three places in the app: it does not
ask about some facts, it ignores answers given at the review step, and its checks refuse good models and good repairs.

| | First build | After repairs |
|---|---|---|
| Model delivered | 38 of 50 | 40 of 50 |
| Exact match (overlap 0.995 or more) | 17 | 26 |
| Overlap 0.9 or more | 27 | 32 |
| Mean overlap of delivered models | 0.886 | 0.940 |

Overlap = shared volume / combined volume with the true part; 1.0 = identical.

## How it was tested

- 50 new parts (8 simple, 14 medium, 28 complex): brackets, turned parts, housings, smooth products, mixed.
  20 clean drawings, 20 hand sketches, 10 3D sketches. Every drawing comes from exact CAD, so the truth is known.
- Five separate agents designed the parts. Each then acted as the designer of its own 10: it answered only what the app asked.
- Flow: describe, answers, CAD request, review questions, confirm, generate, then up to two repairs for failed or weak parts.
- The app asked 153 questions before the CAD step. The designers listed 122 needed facts it never asked for, 31 of them major.

## Results by type (first build)

| Group | Parts | Built | Mean overlap | Exact |
|---|---|---|---|---|
| Clean drawings | 20 | 15 | 0.991 | 13 |
| Hand sketches | 20 | 14 | 0.883 | 4 |
| 3D sketches | 10 | 9 | 0.715 | 0 |
| Simple | 8 | 8 | 0.957 | 6 |
| Medium | 14 | 12 | 0.951 | 6 |
| Complex | 28 | 18 | 0.811 | 5 |
| Smooth products (group d) | 10 | 4 | 0.751 | 0 |

Complexity alone is not the problem: the hydraulic manifold, valve body, fluid box and heat sink were exact at the first
build. Missing information and smooth shapes are.

## Shortfalls, most important first

### 1. Answers to the review-step questions change nothing
12 parts got a second question round after the CAD script was written. The app stores the answer, marks the question resolved and builds
the old script. Checked on 6 parts: the script is byte-for-byte the same before and after the answer. The screen gives no warning.
Example c08: the answer says "round, 14 mm", the model has 15 x 10 rectangles.

### 2. The app refuses good models
12 first builds were refused. Four of those models were rebuilt outside the app's checks and scored **1.000, 0.973, 0.960 and 0.941**.
- **Section check bug** (a09, b04, b08, and later b10): the check assumes every slice is centred on the whole part. A correct
  slice that sits to one side is refused, with a message whose actual and expected sizes are equal. b04 and b10 were exact matches.
- **Wrong overall size** (c06, d05): Claude gave the body size as the overall size and forgot parts that stick out. The model has them; the check refuses it.
- **0.05 mm size limit on smooth shapes** (d03, d02 after repair): d02 was refused at 158.0504 mm for 158; d03 at 0.18, then 0.064 mm per side.
- **STEP save changes the volume** (d01, d09): the known problem with revolved and smooth shapes. Three repairs that had the app's suggested fix did not solve it.
- Others: folded surface (d06), worker resource limit (d10), and script errors (e07, e10).

### 3. Repairs are refused for being right
Of 37 repair requests, 16 were refused after being paid for (3 more refusals were my test script's mistake and are not counted).
- 13 changed an overall size, a centre or a section check. Usually the first proposal had it wrong. The user cannot fix the
  centre or the section checks on screen, only in raw JSON.
- 3 failed with "Review item IDs must be unique". Likely cause: the app sends its own three standard notes to Claude and then adds them again to the reply.

**Repairs that got through worked very well.** With clear feedback, 9 of 10 became exact: for example the impeller 0.641 to 1.000, pipe elbow 0.385
to 1.000, lantern 0.614 to 1.000. The tenth, the vase, went from 0.726 to 0.873. Three of the nine needed raw JSON edits first.

### 4. The app does not ask about what it cannot see
- **Underside and inside:** a07's sheet says "underside not shown"; the app noted that and did not ask. Internal ribs, posts and partitions were missed in c02, c08 and c10.
- **Estimates that decide the shape:** main sizes, positions and angles are listed as "ESTIMATE" instead of asked (a04 height, b09 slot angle, e08 bend radius).
- **Smooth shapes:** it asks for sizes at the ends and the middle, then guesses the curve between them (d02, d08).
- The limit is 6 questions per drawing.

### 5. Descriptions of detailed parts are thrown away
A component may have at most 8 sizes, but Claude is never told. 4 of 54 describe replies were rejected and still paid for (b04, d03, d04, d05).
b04 passed on a retry. The other three passed after the limit was raised in the test copy.

### 6. 3D sketches can come out mirrored
Labelled views put the front at -Y. For an unlabelled 3D sketch the app tells Claude to put the front at +Y. b10 came out mirrored (0.298);
the repaired model is exact but blocked by the section check.

### 7. Smaller points
- Reopening a finished session shows "Not generated" although the model exists.
- After one answer, the app calls the session "human engineering corrections" and advises starting again.
- Shallow features drawn in plain sight are sometimes missed (underside channels in a05 and a10, wire notch in c05).

## Recommended fixes, in this order

| # | Fix | Size | Your decision needed? |
|---|---|---|---|
| 1 | Section check: compare the slice's size, not its position | small | no, bug fix |
| 2 | Unique IDs in repairs; raise the 8-size limit and tell Claude about it | small | no, bug fix |
| 3 | Review answers: block Generate until the answers are sent to Claude for an updated script | medium | yes: one more paid request (about $0.18) |
| 4 | Let a repair change sizes, centres and checks **that Claude proposed**; show old and new, and ask for confirmation again. Values you typed stay locked | medium | yes: changes an AGENTS.md rule |
| 5 | Better questions: always ask about underside and inside; ask about estimates that set the main shape or a position; quarter-point sizes for smooth shapes; up to 10 questions | small | no |
| 6 | One front/back rule for all drawings | small | no |
| 7 | Overall size must include everything that sticks out; Claude checks this before replying | small | no |
| 8 | Smooth shapes: size limit relative to part size, and a real fix for the STEP save problem | larger | yes: tolerance rule |
| 9 | Show the last model when a session is reopened | small | no |

Fixes 1 to 7 cover most of the losses seen on mechanical parts. Smooth products need 8 as well, and more work after that.
Rerunning the same 50 drawings after the fixes gives a direct before/after comparison for about $20 to $25.

**Status, later on 24 December 2026:** fixes 1, 2, 5, 6, 7 and 9 are in the app code. 501 tests pass. The wrongly refused models
a09, b04, b08 and b10 now build unchanged through the real checks (`replay.py`). The prompt changes (5, 6, 7) were tried on 10 weak drawings, see the second round below. Fixes 3, 4 and 8 wait for founder decisions.

## Second round after the fixes: 10 weak drawings (24 December 2026)

Same drawings, new requests with the changed prompts and checks. Data: `outputs/workflow50/round2` (`ROUND=round2`).

| Part | First build before | First build now | After one repair now |
|---|---|---|---|
| a04 | 0.861 | 0.997 | not needed |
| a10 | 0.935 | 0.987 | 1.000 |
| b08 | refused | 1.000 | not needed |
| b10 | 0.298 | 0.998 | not needed |
| c06 | refused | 0.990 | refused: STL not closed (posts exactly tangent to the wall, as in the brief) |
| c09 | 0.614 | 0.984 | refused by its own locked section check; 1.000 without that check |
| c10 | 0.763 | 0.929 | refused by its own locked section check; 1.000 without that check |
| d08 | 0.614 | 0.848 | built, about 0.89 (approximate, measured on the mesh) |
| e08 | 0.385 | 1.000 | not needed |
| e09 | 0.787 | 0.993 | 1.000 |

- First builds: 10 of 10 built (8 before), mean 0.972 (0.657 over the 8 built before). All overall sizes right. No mirrored or turned part.
- Questions: 62 (47 before). Important facts nobody asked about: 1 (16 before).
- The c09 review answer (roof top 60, not 55) did not change the model, as in finding 3 of the first round.
- c09 and c10 repairs were correct, but Claude's own section check from the earlier, wrong values stays locked (fix 4, founder decision). On c10 Claude asked to move the check and the answer could not do it.
- Eight repair requests ended in a network error when several (about 2.8 MB each) were sent at once; the same four went through one at a time. The app only sends one at a time per user, so this concerns the test runner. The cause is not proven.
- Cost: $4.63 recorded. The eight dropped requests returned no usage; if all were billed, roughly $1.60 more.
- Limits: one run per part. The designer answers were written by the same assistant that made the fixes and knew what was missed before, and were sometimes fuller than the question, so part of the gain comes from the answers. The parts were chosen as weak, so some improvement is expected by chance. No regression check on drawings that were already good.

**Status after the second round:** fixes 3 (send review answers back) and 4 (repairs may change Claude's own values, each confirmed) are built. Not yet tried with the real Claude API. Fix 8 (smooth shapes) is open.

**Follow-up, 24 December 2026:** one more paid repair for c09 ($0.14) was refused because it left the CAD code unchanged. That rule is fixed. In a free replay with a simulated reply that corrects only the outdated section check, c09 and c10 both build at 1.000. A real repair under the new rule has not got through yet. c06 and c10 were at the limit of three repair requests.

**Follow-up, 28 December 2026:** with the rule fixed, one real repair each for c09 and c10 went through ($0.28 in total). Claude kept the code and corrected only its outdated section check; both parts now build and match the true part exactly (1.000). c06 is still refused for its open mesh.

## Limits of this test

- One run per part. Scores vary between runs.
- The drawings are synthetic and made by AI agents, not by human designers.
- Repair feedback was written after comparing with the true CAD, so it is more exact than a real user's. Read the "after repairs" results as an upper bound.
- Wrong overall sizes were typed in correctly before repairs. Eight parts also got raw JSON edits that a normal user would not make.
- The scorer lines parts up by their centre, so one wrong outer size lowers the score of everything else (e09: 0.787, or 0.908 lined up on its shaft).
- The causes in shortfall 4 come from the designer agents' comparisons; only some were checked again.
- Not tested: the sketch measuring tool (boxes and a known size), the one-step flow, SolidWorks import.

## Files

`parts_*.py` (parts), `draw.py` (drawings), `serve.py` (test server), `run.py` (runner), `probe_refused.py` (rebuilds refused models for analysis),
`summary.py` (all numbers above). Drawings, answers, models and sessions are in `outputs/workflow50/`, which is not in Git.

## All parts

| Part | Level | Style | First build | Final |
|---|---|---|---|---|
| a01 Slotted adjustment plate | simple | clean | 1.000 | 1.000 |
| a02 Vise soft jaw | simple | hand | 1.000 | 1.000 |
| a03 Gusseted angle bracket | medium | clean | 1.000 | 1.000 |
| a04 Clevis mount | medium | hand | 0.861 | 1.000 |
| a05 Shaft clamp block | medium | persp | 0.920 | 1.000 |
| a06 Motor mount bracket | complex | clean | 1.000 | 1.000 |
| a07 Stepped fixture block | complex | clean | 0.904 | 1.000 |
| a08 Dovetail slide carriage | complex | hand | 0.995 | 0.995 |
| a09 Tilting camera mount | complex | hand | refused | refused |
| a10 Bearing pillow block | complex | persp | 0.935 | 0.935 |
| b01 Flanged hub | simple | clean | 1.000 | 1.000 |
| b02 Wire spool | simple | hand | 1.000 | 1.000 |
| b03 V-belt pulley | medium | clean | 1.000 | 1.000 |
| b04 Gearbox shaft | complex | clean | refused | refused |
| b05 Valve body | complex | clean | 1.000 | 1.000 |
| b06 Offset pipe reducer | medium | hand | 1.000 | 1.000 |
| b07 Engine piston | complex | hand | 0.901 | 1.000 |
| b08 Lens barrel with foot | complex | hand | refused | refused |
| b09 Bayonet cap | medium | persp | 0.904 | 1.000 |
| b10 Eccentric drive | complex | persp | 0.298 | 0.298 |
| c01 Drawer organiser tray | simple | clean | 1.000 | 1.000 |
| c02 Battery cover | simple | hand | 0.929 | 0.929 |
| c03 DIN-rail module case | medium | clean | 1.000 | 1.000 |
| c04 Distance sensor housing | medium | persp | 0.918 | 1.000 |
| c05 Motor end bell | medium | clean | 0.960 | 0.960 |
| c06 Cable junction box | complex | hand | refused | refused |
| c07 Two-chamber fluid box | complex | clean | 1.000 | 1.000 |
| c08 Bench instrument case | complex | hand | 0.938 | 0.938 |
| c09 Garden lantern body | complex | persp | 0.614 | 1.000 |
| c10 Router shell | complex | hand | 0.763 | 0.763 |
| d01 Screwdriver handle | complex | clean | refused | refused |
| d02 Door lever handle | complex | hand | 0.821 | 0.821 |
| d03 Perfume bottle | medium | clean | refused | refused |
| d04 Vase | simple | hand | 0.726 | 0.873 |
| d05 TV remote, curved back | complex | clean | refused | 0.980 |
| d06 Joystick grip | complex | hand | refused | 0.857 |
| d07 Soap dish | medium | persp | 0.845 | 0.845 |
| d08 Kettle handle | complex | persp | 0.614 | 0.614 |
| d09 Razor handle | medium | hand | refused | refused |
| d10 Game controller top shel | complex | clean | refused | refused |
| e01 Ratchet wheel | simple | clean | 1.000 | 1.000 |
| e02 Disc cam | medium | hand | 1.000 | 1.000 |
| e03 Angled nozzle block | medium | clean | 1.000 | 1.000 |
| e04 Finned heat sink with mo | complex | clean | 1.000 | 1.000 |
| e05 Hydraulic manifold | complex | clean | 1.000 | 1.000 |
| e06 Impeller, 7 curved blade | complex | hand | 0.641 | 1.000 |
| e07 Handwheel, 3 spokes | complex | hand | refused | refused |
| e08 Pipe elbow with two flan | complex | persp | 0.385 | 1.000 |
| e09 Universal joint yoke | complex | hand | 0.787 | 0.787 |
| e10 Crane hook | complex | persp | refused | refused |
