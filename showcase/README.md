# Engineered showcase designs

Three multi-part mechanical assemblies designed in Form Studio's own engine (build123d on OpenCascade) and checked by
it. Each one was built the way an agent builds a design: a brief with a contract (`design_brief`), a feature plan
(`plan_design`), the skeleton first, then one feature per edit, then the assembly with joints, mates and explode
offsets, then the pipeline (exports and checks) and a critique pass. `scripts/media/showcase/engineered.py` repeats
the whole run and writes the files listed below.

Every number on this page was printed by that run: the proof sheet, the checks and the derived values are copied
from the engine's output files in each folder. Standard dimensions (bearings, dowels, O-ring, motor pattern, keys,
clearance holes) come from the tables in `form/catalog.py` and `form/parts.py`, which name their sources. Values that
are a design choice are marked "assumed" in each design's parameter list.

The designs are for machining, not printing (purpose "model", process CNC). The assembly checks' review threshold
for small gaps is set per design to a machining value (`clearance_warn`, 0.01 or 0.02 mm instead of the 0.1 mm used
for printed parts); fits that are finer than the mesh tolerance (±0.10 mm) are declared as contact or press mates and
reported as such, not as measured clearances.

## Contents of each folder

| File | What it is |
|---|---|
| `design.py` | The design source as the engine holds it: one method per feature, every literal a parameter |
| `brief.json`, `plan.json` | The brief (with its contract assertions) and the feature plan the build started from |
| `<name>.step` | The head revision, all parts, as exported by the engine |
| `parts/*.stl`, `parts/*.glb` | Each part on its own, placed as assembled (mm in STL, m in glTF) |
| `features.glb` | One mesh per feature and part (the faces that feature made), placed as assembled |
| `explode.json` | Per part: the declared explode offset (relative to its parent) and the resolved offset; joints and couplings |
| `features.json` | Parameters with value and provenance, the feature tree, derived values, bought parts |
| `proof.json` | The proof sheet: each contract requirement, what was measured, tolerance, evidence, status |
| `checks.json` | Every check row of the head revision, in the engine's wording |
| `assembled.png`, `exploded.png`, `iso.png` | The engine's renders (`render` views "assembled", "exploded", "iso") |

## Two-stage planetary gearbox (`planetary-gearbox/`)

![Planetary gearbox, assembled](planetary-gearbox/assembled.png)
![Planetary gearbox, exploded](planetary-gearbox/exploded.png)

A 25:1 inline gearhead. The input pinion shaft runs in a 6000 bearing in the input cover; its sun (module 1, 12 teeth)
drives three 18-tooth planets inside a 48-tooth ring cut in the stage-1 housing section. The stage-1 carrier is a
cage (rear plate, three webs between the planets, front plate) whose hub carries the stage-2 sun (module 1.25, 12
teeth); stage 2 has the same tooth counts in a ring cut in the output housing. The output carrier is one piece with a
Ø12 output shaft that runs in a 6201 and a 6001 with a spacer between their inner rings, is retained by a bearing cap
on three M3 screws, and carries a DIN 6885 A 4 x 4 x 18 key and an M4 centre hole. Planets turn on ISO 8734 dowels
pressed into the carriers (5 x 20 and 6 x 24), their bores 0.03 mm over the dowel (inside the H7/f7 range at 5 mm).
Four ISO 4762 M4 screws clamp the input cover and the stage-1 ring to the output housing; locating spigots centre
each joint; an ISO 3601 036 O-ring in a static axial gland seals the input cover. The mounting flange has 4 x Ø6.6
holes on a 100 mm bolt circle. Involute teeth come from the gear generator in `form.parts` (py_gearworks), with
0.08 mm backlash per mesh. 25 parts.

Joints: input shaft, both carriers and every planet turn; couplings declare the ratios (carrier = sun x Zs / (Zs + Zr),
planet relative to its carrier = -Zr / Zp).

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| 4 x Ø6.6 mm on a Ø100 mm bolt circle | 4 x Ø6.6 on Ø100 | ±0.1 mm | computed | PASS |
| 25 separate part(s) | 25 solid(s) | exact | computed | PASS |
| Ø12 mm boss | Ø12 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø32 mm bore | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø28 mm bore | Ø28 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø26 mm bore | Ø26 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø116 mm boss | Ø116 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø12 mm cylinder | Ø12 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø10 mm boss | Ø10 mm (nearest) | ±0.1 mm | computed | PASS |

Proof sheet: 9 of 9 requirements proved (r40)

| Check | Value | Status |
|---|---|---|
| 25 valid parts | 25 solids | PASS |
| Export mesh is closed | 1,070,604 triangles | PASS |
| STL matches the CAD solid | 0.010% volume | PASS |
| Overall size | 116.0 × 116.0 × 140.0 mm | PASS |
| Thinnest feature | 0.80 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.50 mm | PASS |
| O-ring in its groove: contact fit | 0 mm | PASS |
| O-ring squeeze: press fit | 0.23 mm | PASS |
| 6000 on the input journal: contact fit | 0 mm | PASS |
| 6201 on the output journal: contact fit | 0 mm | PASS |
| 6001 on the output journal: contact fit | 0 mm | PASS |
| Spacer on the 6201 inner ring: contact fit | 0 mm | PASS |
| Spacer on the 6001 inner ring: contact fit | 0 mm | PASS |
| Sun 1 / planet 1.1 mesh: contact fit | 0.04 mm | PASS |
| Ring 1 / planet 1.1 mesh: contact fit | 0.03 mm | PASS |
| Sun 2 / planet 2.1 mesh: contact fit | 0.04 mm | PASS |
| Ring 2 / planet 2.1 mesh: contact fit | 0.03 mm | PASS |
| Dowel 1.1 in the carrier: press fit | 0.00 mm gap | PASS |
| Dowel 2.1 in the carrier: press fit | 0.00 mm gap | PASS |
| Planet 1.1 on its dowel: contact fit | 0.01 mm | PASS |
| Planet 2.1 on its dowel: contact fit | 0.01 mm | PASS |
| Sun 1 / planet 1.2 mesh: contact fit | 0.04 mm | PASS |
| Ring 1 / planet 1.2 mesh: contact fit | 0.03 mm | PASS |
| Sun 2 / planet 2.2 mesh: contact fit | 0.04 mm | PASS |
| Ring 2 / planet 2.2 mesh: contact fit | 0.03 mm | PASS |
| Dowel 1.2 in the carrier: press fit | 0.00 mm gap | PASS |
| Dowel 2.2 in the carrier: press fit | 0.00 mm gap | PASS |
| Planet 1.2 on its dowel: contact fit | 0.01 mm | PASS |
| Planet 2.2 on its dowel: contact fit | 0.01 mm | PASS |
| Sun 1 / planet 1.3 mesh: contact fit | 0.04 mm | PASS |
| Ring 1 / planet 1.3 mesh: contact fit | 0.03 mm | PASS |
| Sun 2 / planet 2.3 mesh: contact fit | 0.04 mm | PASS |
| Ring 2 / planet 2.3 mesh: contact fit | 0.03 mm | PASS |
| Dowel 1.3 in the carrier: press fit | 0.00 mm gap | PASS |
| Dowel 2.3 in the carrier: press fit | 0.00 mm gap | PASS |
| Planet 1.3 on its dowel: contact fit | 0.01 mm | PASS |
| Planet 2.3 on its dowel: contact fit | 0.01 mm | PASS |
| Input shaft moves freely | 0 mm³ at 97 positions | PASS |
| Stage 1 carrier moves freely | 0 mm³ at 77 positions | PASS |
| Output shaft moves freely | 0 mm³ at 13 positions | PASS |
| Stage 1 planet 1 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 1 planet 2 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 1 planet 3 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 1 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 2 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 3 spin moves freely | 0 mm³ at 129 positions | PASS |
| Assembly checks finished in their time budget | 202.9 s of 600 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Stage 1 reduction | 5  | 1 + Zr / Zs (ring fixed, sun in, carrier out) |
| Stage 2 reduction | 5  | 1 + Zr / Zs |
| Overall reduction | 25  | i1 x i2 |
| Stage 1 ring teeth | 48  | Zs + 2 Zp |
| Stage 2 ring teeth | 48  | Zs + 2 Zp |
| Stage 1 centre distance | 15 mm | m (Zs + Zp) / 2 |
| Stage 2 centre distance | 18.75 mm | m (Zs + Zp) / 2 |
| Stage 1 assembly condition (Zs + Zr) / 3 | 20  | whole number for three equally spaced planets |
| Stage 2 assembly condition (Zs + Zr) / 3 | 20  | whole number for three equally spaced planets |
| Stage 1 sun/planet contact ratio | 1.475  | involute, 20 deg, standard addendum (form.parts) |
| Stage 2 sun/planet contact ratio | 1.475  | involute, 20 deg, standard addendum (form.parts) |
| Cover spigot fit H7/g6 at 56 mm, clearance max | 0.059 mm | ISO 286 |
| Reference: H7/f7 at 5 mm, clearance max | 0.034 mm | ISO 286 |

## Pan-tilt head (`pan-tilt-head/`)

![Pan-tilt head, assembled](pan-tilt-head/assembled.png)
![Pan-tilt head, exploded](pan-tilt-head/exploded.png)

Two axes on NEMA 17 steppers (31 mm square bolt pattern, Ø22 pilot, as tabulated in `form/catalog.py`). The pan motor
hangs under the deck of a round base and drives the yoke's Ø8 spindle through a beam coupling, so the motor's own
bearings carry no overturning load. The spindle runs in two 608 bearings in a gusseted column: the yoke rests on the
upper bearing's inner ring, a DIN 705 collar under the lower bearing takes lift. The cradle runs on Ø8 trunnions in a
608 in each arm; the tilt motor sits on a square flange at the end of the right arm's coupling housing and drives the
right trunnion through a second beam coupling. The arms are ribbed and gusseted at the root; cable channels run
through the deck, the yoke plate and up the inside of both arms. 13 parts.

Joints: pan about Z (-180 to 180°), tilt about the trunnion axis (-90 to 90°, cradle tilting inside the yoke).
Key parameters: base Ø110, yoke inside width 132 mm, tilt axis 100 mm above the yoke plate, cradle plate 60 mm
below the tilt axis, 1.5 mm between each cheek and its arm, spindle column Ø40.
Bought parts in the bill of materials: 2 x 4 ISO 4762 M3 x 8 (motors), 4 ISO 4762 M4 x 8 (bottom cover).

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| 4 x Ø3.4 mm on a Ø43.84 mm bolt circle | 4 x Ø3.4 on Ø43.841 | ±0.1 mm | computed | PASS |
| 4 x Ø3.4 mm on a Ø43.84 mm bolt circle | 4 x Ø3.4 on Ø43.841 | ±0.1 mm | computed | PASS |
| 4 x Ø22 mm bore | 4 x Ø22 | ±0.1 mm | computed | PASS |
| 13 separate part(s) | 13 solid(s) | exact | computed | PASS |
| Ø22 mm cylinder | Ø22 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø8 mm cylinder | Ø8 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø22.2 mm cylinder | Ø22.2 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø18 mm cylinder | Ø18 mm (nearest) | ±0.1 mm | computed | PASS |

Proof sheet: 8 of 8 requirements proved (r36)

| Check | Value | Status |
|---|---|---|
| 13 valid parts | 13 solids | PASS |
| Export mesh is closed | 79,550 triangles | PASS |
| STL matches the CAD solid | 0.022% volume | PASS |
| Overall size | 235.0 × 110.0 × 248.5 mm | PASS |
| Thinnest feature | 0.80 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.50 mm | PASS |
| Spindle in the lower 608: contact fit | 0 mm | PASS |
| Spindle in the upper 608, yoke on its inner ring: contact fit | 0 mm | PASS |
| Collar under the lower 608: contact fit | 0 mm | PASS |
| Coupling on the pan motor shaft: contact fit | 0 mm | PASS |
| Pan motor pilot in the deck: contact fit | 0 mm | PASS |
| Left trunnion in its 608: contact fit | 0 mm | PASS |
| Right trunnion in its 608: contact fit | 0 mm | PASS |
| Coupling on the tilt motor shaft: contact fit | 0 mm | PASS |
| Pan moves freely | 0 mm³ at 160 positions | PASS |
| Tilt moves freely | 0 mm³ at 119 positions | PASS |
| Assembly checks finished in their time budget | 69.8 s of 300 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.012% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Cradle swing radius | 69.46 mm | hypot(drop, depth / 2) |
| Cradle swing clearance to the yoke plate | 30.54 mm | axis height - swing radius |
| Tilt axis height above the bench | 227.5 mm | stack of the base, column and yoke |
| NEMA 17 hole circle | 43.84 mm | 31 mm square x sqrt 2 |

## Precision bench vise (`precision-vise/`)

![Precision vise, assembled](precision-vise/assembled.png)
![Precision vise, exploded](precision-vise/exploded.png)

90 mm jaws, 0.5 to 80 mm opening. A Tr16x4 lead screw (ISO 2904, single start, modelled on the screw and in the nut
with 0.15 mm diametral clearance on each) turns in a 6002 bearing in the end block: a shoulder on the screw bears on
the inner ring when clamping, a DIN 705 collar outside the block takes the opening load. The screw drives a
replaceable nut whose flange runs under the ways in a T-slot and holds the moving jaw down; the jaw's tongue guides it
in the slot's neck with 0.1 mm per side. Both jaws carry replaceable grooved jaw plates on two ISO 10642 M6
countersunk screws each. The base flange has four open clamp slots; a crank handle fits the screw's 14 mm hex. The
thread's ends run into relief counterbores in the nut and a chamfered core on the screw. 9 parts.

Joints: the screw turns (checked over one turn) and the jaw slides from 0.5 to 80 mm opening; a lead-screw coupling
declares 4 mm of travel per turn. The thread mate is checked for engagement on the solids.

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| M16x4 thread | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |
| Ø32 mm bore | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| 9 separate part(s) | 9 solid(s) | exact | computed | PASS |
| Ø32 mm cylinder | Ø32 mm (nearest) | ±0.1 mm | computed | PASS |
| M16x4 thread | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |
| M16x4 thread | 137 helical face(s) at Ø16 | ±0.1 mm | heuristic | PASS |

Proof sheet: 6 of 6 requirements proved (r29)

| Check | Value | Status |
|---|---|---|
| 9 valid parts | 9 solids | PASS |
| Export mesh is closed | 121,834 triangles | PASS |
| STL matches the CAD solid | 0.001% volume | PASS |
| Overall size | 311.5 × 122.0 × 94.0 mm | PASS |
| Thinnest feature | 0.90 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.05 mm | PASS |
| Tr16x4 in the nut: thread fit | 0.02 mm | PASS |
| Tr16x4 in the nut: thread engages | 3017.2 mm³ engaged, 3.18 mm deep over 46.0 mm | PASS |
| Screw journal in the 6002: contact fit | 0 mm | PASS |
| Moving jaw on the ways: contact fit | 0 mm | PASS |
| Nut flange under the ways: slip fit | 0.10 mm | PASS |
| Lead screw turn moves freely | 0 mm³ at 97 positions | PASS |
| Jaw travel moves freely | 0 mm³ at 33 positions | PASS |
| Assembly checks finished in their time budget | 26.1 s of 300 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Jaw travel per turn | 4 mm | pitch x starts (Tr16x4) |
| Turns from closed to the largest opening | 20  | largest opening / lead |
| Thread lead angle | 5.197 deg | atan(lead / (pi d2)), d2 = d - P/2 |
| Self-locking margin (friction angle - lead angle, mu 0.15 assumed) | 3.631 deg | atan(mu / cos 15 deg) - lead angle; > 0 holds under load |
| Thread pitch diameter d2 | 14 mm | ISO 2904: d - P/2 |

## What these checks do and do not show

- "Parts do not overlap" and the joint sweeps compare every pair of parts that is not joined by design, on the mesh
  (±0.10 mm) with overlaps confirmed by B-rep booleans. A sweep that reports "free over the whole range" means the
  clearance exceeded how far any point travels between samples; otherwise the row says it was sampled only.
- Pairs declared as mates (gear meshes, bearings on journals, dowels, the lead-screw thread) are not booleaned against
  each other; their gap is measured once at rest. A gear mesh is therefore checked at the modelled tooth phase only.
  The joint sweeps move one joint at a time; the couplings (gear ratios, the screw lead) are used by `motion_study`,
  not by the sweeps.
- Bearings are modelled as their ISO 15 envelope (rings and recessed shields, no balls or cage). The pan-tilt head's
  couplings are an Ø18 x 25 envelope with 5 and 8 mm bores, not a vendor model. Motors are the catalogue's NEMA 17
  envelope (frame, pilot, shaft) with a 40 mm body chosen here.
- "Thinnest feature" is a heuristic over surface samples against the 0.8 mm CNC rule of thumb. On the vise the thread
  faces and the thread relief counterbores are left out of it (`wall_exempt`): a thread's run-out is an acute edge by
  geometry, not a thin wall.
- No drawing is included yet. On these assemblies the engine's `drawing` tool tries to place every size parameter
  (over a hundred, because every literal is a parameter), finds no scale that fits an A3 sheet and falls back to 1:100
  with the views collapsed; `engineered.py export` keeps it only with `DRAWING=1`. This is a defect of `form/drawing`
  to fix before the drawings are published.
- Nothing here was made or measured physically. Strength, gear tooth load, bearing life and lubrication are not
  analysed.
