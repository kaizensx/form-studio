# Engineered showcase designs

Six multi-part designs made in Form Studio's own engine (build123d on OpenCascade) and checked by it: three
engineering assemblies (a gearbox, a pan-tilt head, a bench vise) and three consumer products (headphones, a
mechanical keyboard, a desk lamp). Each one was built the way an agent builds a design: a brief with a contract (`design_brief`), a feature plan
(`plan_design`), the skeleton first, then one feature per edit, then the assembly with joints, mates and explode
offsets, then the pipeline (exports and checks) and a critique pass. `scripts/media/showcase/engineered.py` repeats
the whole run and writes the files listed below.

Every number on this page was printed by that run: the proof sheet, the checks and the derived values are copied
from the engine's output files in each folder. Standard dimensions (bearings, dowels, O-ring, motor pattern, keys,
clearance holes) come from the tables in `form/catalog.py` and `form/parts.py`, which name their sources. Values that
are a design choice are marked "assumed" in each design's parameter list.

All six are 3D models, not prints (purpose "model"; process CNC on the engineering ones). The assembly checks' review threshold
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
| `assembled.png`, `exploded.png`, `iso.png` | The engine's renders (`render` views "assembled", "exploded", "iso"), coloured by feature |
| `photo-assembled.png`, `photo-exploded.png` | Consumer products only: Blender renders of the same geometry with the design's `appearance()` materials, placed by its `assembly()` (`scripts/media/showcase/product_shots.py`). Invented light and material on real geometry: an illustration, not a photograph of a product |

# Engineering assemblies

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

Proof sheet: 9 of 9 requirements proved (r41)

| Check | Value | Status |
|---|---|---|
| 25 valid parts | 25 solids | PASS |
| Export mesh is closed | 1,070,604 triangles | PASS |
| STL matches the CAD solid | 0.010% volume | PASS |
| Overall size | 116.0 × 116.0 × 140.0 mm | PASS |
| Thinnest feature | 0.80 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.50 mm | PASS |
| Input shaft moves freely | 0 mm³ at 97 positions | PASS |
| Stage 1 carrier moves freely | 0 mm³ at 59 positions | PASS |
| Output shaft moves freely | 0 mm³ at 13 positions | PASS |
| Stage 1 planet 1 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 1 planet 2 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 1 planet 3 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 1 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 2 spin moves freely | 0 mm³ at 129 positions | PASS |
| Stage 2 planet 3 spin moves freely | 0 mm³ at 129 positions | PASS |
| Assembly checks finished in their time budget | 236.1 s of 600 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | PASS |
| Joined pairs (mates), each measured at rest | 31 rows | PASS |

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

Proof sheet: 8 of 8 requirements proved (r37)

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
| Assembly checks finished in their time budget | 116.1 s of 300 s | PASS |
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

Proof sheet: 6 of 6 requirements proved (r30)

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
| Assembly checks finished in their time budget | 35.6 s of 300 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Jaw travel per turn | 4 mm | pitch x starts (Tr16x4) |
| Turns from closed to the largest opening | 20  | largest opening / lead |
| Thread lead angle | 5.197 deg | atan(lead / (pi d2)), d2 = d - P/2 |
| Self-locking margin (friction angle - lead angle, mu 0.15 assumed) | 3.631 deg | atan(mu / cos 15 deg) - lead angle; > 0 holds under load |
| Thread pitch diameter d2 | 14 mm | ISO 2904: d - P/2 |

# Consumer products

## Over-ear headphones (`headphones/`)

![Over-ear headphones, photographed](headphones/photo-assembled.png)
![Over-ear headphones, exploded](headphones/photo-exploded.png)

The cups are lofted through soft superellipse sections (n 2.6 at the rim, 2.4 at the crown) and hollowed by inset
sections; each carries an inlaid cap with a 0.8 mm shadow gap. The cushions are pillow rings whose face and ear opening
are rounded in their own sections, so no fillet is needed on the skin. Inside each cup a baffle sits on a ledge with a
40 mm-class driver envelope behind it; the right cup has a power button, a USB-C port and an LED hole. Each cup tilts on
two pins in a yoke whose arc follows the cup's own superellipse 5 mm off it; the yoke rides a slider in a hinge block,
and the hinge block folds at the end of a lofted headband with a soft pad under it. 19 parts; the left side is the
mirror image of the right, except the controls.

Joints: fold (0 to 80° each side), size slider (0 to 10 mm), cup tilt (8° each way), button press (0.6 mm).

Aesthetic rubric (critique, r20): mean 3.88 of 5, gate not reached; detail rhythm 3 (a plain slider bar, cushions without seams), all others 4.

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| 19 separate part(s) | 19 solid(s) | exact | computed | PASS |
| Ø40 mm boss | Ø40 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø3.1 mm bore | Ø3.1 mm (nearest) | ±0.1 mm | computed | PASS |

Proof sheet: 3 of 3 requirements proved (r20)

| Check | Value | Status |
|---|---|---|
| 19 valid parts | 19 solids | PASS |
| Export mesh is closed | 2,171,776 triangles | PASS |
| STL matches the CAD solid | 0.030% volume | PASS |
| Overall size | 247.6 × 92.0 × 234.8 mm | PASS |
| Thinnest feature | 0.80 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.05 mm | PASS |
| Slider in the yoke's socket: contact fit | 0 mm | PASS |
| Cap on the cup: contact fit | 0 mm | PASS |
| Baffle on its ledge: contact fit | 0 mm | PASS |
| Driver on the baffle: contact fit | 0 mm | PASS |
| Cushion on the cup's rim: contact fit | 0 mm | PASS |
| Slider in the yoke's socket: contact fit | 0 mm | PASS |
| Cap on the cup: contact fit | 0 mm | PASS |
| Baffle on its ledge: contact fit | 0 mm | PASS |
| Driver on the baffle: contact fit | 0 mm | PASS |
| Cushion on the cup's rim: contact fit | 0 mm | PASS |
| Fold, R moves freely | 0 mm³ at 97 positions | PASS |
| Size slider, R moves freely | 0 mm³ at 81 positions | PASS |
| Cup tilt, R moves freely | 0 mm³ at 9 positions | PASS |
| Fold, L moves freely | 0 mm³ at 97 positions | PASS |
| Size slider, L moves freely | 0 mm³ at 81 positions | PASS |
| Cup tilt, L moves freely | 0 mm³ at 9 positions | PASS |
| Button press moves freely | 0 mm³ at 6 positions | PASS |
| Assembly checks finished in their time budget | 29.7 s of 600 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.002% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Width over the cups | 247.6 mm | 2 (gap / 2 + cushion + cup depth + cap) |
| Ear opening area | 2436 mm2 | superellipse area 4ab G(1+1/n)^2 / G(1+2/n) |

## 65 % mechanical keyboard (`keyboard-65/`)

![65 % keyboard, photographed](keyboard-65/photo-assembled.png)
![65 % keyboard, exploded layer stack](keyboard-65/photo-exploded.png)

68 keys on a 19.05 mm pitch. The case is split at the gasket line: the bottom half tucks under through four lofted
sections, the top frame is crowned by a quarter-ellipse of sections and its key opening flares into a rounded mouth,
so every visible case edge is rounded in the loft rather than filleted. The plate floats on four gasket strips at its ends
between the halves; MX-style switch envelopes clip through 14 mm cutouts onto a PCB with a USB-C receptacle; plate stabilisers
sit under the four long keys. The keycaps follow an original cylindrical row profile: each row has its own height and
top tilt, the top is crowned by its loft sections and dished by a cylinder across the key; every keycap is hollow with
a Ø6 cross stem (and two more over the stabilisers on the long keys). Two flip-out feet turn on pins in pockets under the
back; two pads and a brass badge finish the case. 153 parts.

Joints: each foot flips out through 90° on Ø2 pins.

Aesthetic rubric (critique, r34): mean 3.62 of 5, gate not reached; continuity capped at 2 by the sharp-edge count (84 % of edge length, mostly the switch, plate and PCB envelopes inside) and would-sell held to 3 by it, the rest 4.

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| 153 separate part(s) | 153 solid(s) | exact | computed | PASS |
| Ø6 mm boss | Ø6 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø2.1 mm bore | Ø2.1 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø2 mm boss | Ø2 mm (nearest) | ±0.1 mm | computed | PASS |

Proof sheet: 4 of 4 requirements proved (r34)

| Check | Value | Status |
|---|---|---|
| 153 valid parts | 153 solids | PASS |
| Export mesh is closed | 1,729,216 triangles | PASS |
| STL matches the CAD solid | 0.054% volume | PASS |
| Overall size | 331.2 × 121.9 × 34.1 mm | PASS |
| Thinnest feature | 0.85 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.05 mm | PASS |
| Left foot moves freely | 0 mm³ at 13 positions | PASS |
| Right foot moves freely | 0 mm³ at 13 positions | PASS |
| Assembly checks finished in their time budget | 9.7 s of 600 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.000% volume | PASS |
| Joined pairs (mates), each measured at rest | 224 rows | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Keys | 68  | 65 % layout, 16 u x 5 rows |
| Case width | 331.2 mm | 16 u + 2 (plate margin + 1.6 + wall) |
| Case depth | 121.7 mm | 5 u + 2 (plate margin + 1.6 + wall) |
| Plate top over the PCB | 5 mm | MX-style stack |

## Articulated desk lamp (`desk-lamp/`)

![Desk lamp, photographed](desk-lamp/photo-assembled.png)
![Desk lamp, exploded](desk-lamp/photo-exploded.png)

A weighted base turned from a spline profile that leaves the desk almost vertical and lands near flat on the crown,
with a steel weight in a pocket underneath and a pad under that. A turret swivels on a spigot seated in a recess in the
base. The lower arm is two side plates joined by two spacer tubes that also guide the cable; the upper arm is a single
tapering section. The upper arm turns between the lower arm's plates at the elbow, the lower arm's plates straddle the
turret's blade at the shoulder, and the head's cheeks straddle the upper arm's end. Each pivot carries a brass knob with
a diamond knurl (B-rep, `craft.knurl`); the shoulder and the elbow carry torsion springs on posts. The head is lofted
through superellipse sections and hollowed by inset sections, with five vent slots, an LED board on two posts and an
opal diffuser recessed 1 mm on a ledge. 14 parts.

Joints: swivel (150° each way), shoulder (30° back to 20° forward), elbow (35° each way), head tilt (40° each way).

Aesthetic rubric (critique, r28): mean 3.5 of 5, gate not reached; continuity capped at 2 by the sharp-edge count (the springs' sweep edges and the arms' joints to their hubs, which are not blended), radius hierarchy and would-sell 3, the rest 4.

| Requirement | Measured | Tolerance | Evidence | Status |
|---|---|---|---|---|
| 14 separate part(s) | 14 solid(s) | exact | computed | PASS |
| Ø158 mm boss | Ø158 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø20.2 mm bore | Ø20.2 mm (nearest) | ±0.1 mm | computed | PASS |
| Ø127.2 mm boss | Ø127.2 mm (nearest) | ±0.1 mm | computed | PASS |

Proof sheet: 4 of 4 requirements proved (r28)

| Check | Value | Status |
|---|---|---|
| 14 valid parts | 14 solids | PASS |
| Export mesh is closed | 994,546 triangles | PASS |
| STL matches the CAD solid | 0.037% volume | PASS |
| Overall size | 429.6 × 161.0 × 318.4 mm | PASS |
| Thinnest feature | 0.84 mm | PASS |
| Parts do not overlap when assembled | 0 mm³ | PASS |
| Smallest gap between parts | 0.20 mm | PASS |
| Turret on the base: contact fit | 0 mm | PASS |
| Weight in its pocket: contact fit | 0 mm | PASS |
| Pad under the base: contact fit | 0 mm | PASS |
| LED board on its posts: contact fit | 0 mm | PASS |
| Diffuser on its ledge: contact fit | 0 mm | PASS |
| Swivel moves freely | 0 mm³ at 25 positions | PASS |
| Shoulder moves freely | 0 mm³ at 33 positions | PASS |
| Elbow moves freely | 0 mm³ at 65 positions | PASS |
| Head tilt moves freely | 0 mm³ at 65 positions | PASS |
| Assembly checks finished in their time budget | 11.7 s of 600 s | PASS |
| Re-imported in FreeCAD | valid · Δ 0.002% volume | PASS |

| Derived value | Value | Formula |
|---|---|---|
| Reach to the head's tip | 348.9 mm | shoulder + both arms + head |
| Diffuser height above the desk | 212.7 mm | head pivot - 20 - head height + 1 |
| Head tip beyond the base rim | 268.9 mm | reach - base radius |

# What these checks do and do not show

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
- The consumer products were also scored against the engine's aesthetic rubric (`critique` with eight 0-5 scores
  from the photos, capped by what the geometry supports). None reached its gate (mean 4, nothing under 3); the scores
  are listed in each section. The rubric's continuity cap counts sharp edge length, which includes internal parts.
- Boxy sections are rounded rectangles (lines and arcs), not superellipses. On a superellipse spline section with an
  exponent of 6 or more (a keyboard case, a keycap) the kernel's B-rep volume came out 3 to 17 % off the mesh's, which
  the "STL matches the CAD solid" check caught; rounded rectangles measure within 0.03 %. Soft forms (n 2.3 to 2.6:
  the ear cups, the cushions, the lamp head) measure within the check's 0.2 %.
- Nothing here was made or measured physically. Strength, gear tooth load, bearing life and lubrication are not
  analysed.
