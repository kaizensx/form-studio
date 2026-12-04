# Strength studies

"Will it hold?" answered on a design: pick the faces that are held and the faces that are loaded, and get stress,
displacement and a safety factor against the material's yield, with the discretisation error stated. The same engine
gives natural frequencies, the load at which a slender part buckles, steady temperatures and thermal stress.

Every result carries its evidence class: `simulated (FEA, linear static, converged to 1.1 %)`. A study that does not
reach its tolerance reads `simulated (FEA, linear static, not converged)`, says why, and gives no safety factor.

- [What a study is](#what-a-study-is)
- [Supports and loads](#supports-and-loads)
- [Materials](#materials)
- [How the error is stated](#how-the-error-is-stated)
- [Singularities](#singularities)
- [A hand estimate beside the result](#a-hand-estimate-beside-the-result)
- [Heat and thermal stress](#heat-and-thermal-stress)
- [Strength as a constraint in a search](#strength-as-a-constraint-in-a-search)
- [What the model does not cover](#what-the-model-does-not-cover)
- [Verification](#verification)
- [Timings](#timings)
- [Tools and commands](#tools-and-commands)
- [Stored results and staleness](#stored-results-and-staleness)
- [Field data](#field-data)
- [The Strength module](#the-strength-module)
- [The Bench entry](#the-bench-entry)

## What a study is

| Kind | Answers | Headline |
|---|---|---|
| `static` | Stress and displacement under the loads | Safety factor, peak von Mises stress ± error, largest displacement |
| `modal` | The frequencies the part rings at | Natural frequencies in Hz (a part with no supports is a free body) |
| `buckling` | When a slender part gives way sideways | The factor on the loads at which the perfect elastic part buckles |
| `thermal` | How hot it gets and how much heat it carries | Temperature range and the heat through the part |
| `thermal_stress` | The stress a temperature field causes, with any loads | As `static`, with the temperature range |

The solid is the design's B-rep. The Strength module meshes it into tetrahedra, with more elements on fillets and around holes.
The elements are quadratic (10-node) and isoparametric: the mid-side node of every edge lies on the geometry, so a
fillet or a bore is a curved surface in the model, not a row of flat facets. A design that declares an assembly is solved assembled, with its parts
bonded where they touch and a material for each part. Only where they touch: `bonding` in the result lists the pairs
that touch and the parts with a gap, which are not bonded (contact is not modelled), and a part with a gap and no
support of its own is refused.

## Supports and loads

A face is picked as a point on it, `[x, y, z]` in design millimetres on the part as printed, the same points
`analyze_selection` takes.

| Support | Meaning |
|---|---|
| `fixed` | No movement in any direction |
| `roller` | Free to slide in the face, held across it: a part resting on a surface, or a symmetry plane |
| `pin` | A cylindrical face that may turn about its axis and is held across and along it |
| `hold` | No movement along the directions given (`"directions": [[0, 0, 1]]`), free in the others |
| `displacement` | The face moved by `"vector": [ux, uy, uz]` mm (`null` leaves a direction free); `reactions` gives the force it takes |
| `spring` | An elastic support: `k_N_mm3` across the face and `k_tangent_N_mm3` along it (N per mm of movement per mm² of face), or `stiffness_N_mm` / `stiffness_tangent_N_mm` for the whole face. A rubber foot, a soft mount, a joint that gives |

| Load | Unit | Meaning |
|---|---|---|
| `force` | N | A force vector spread evenly over the picked faces |
| `pressure` | MPa | Pushes on the face along its normal |
| `preload` | N | A bolt's clamping force: two equal and opposite forces pressing two face sets together. A modelled connector: the bolt's own stiffness is not in the model |
| `gravity` | g | The part's own weight in a direction |
| `moment` | N mm | A couple on the faces (`"vector": [Mx, My, Mz]`): a torque on a shaft's end, a bending moment on a beam's end. Spread as t = ω × r from the faces' centroid with ω = J⁻¹ M (J the faces' area inertia), so it adds no force: T r / J on a round face, M c / I on a flat one |
| `remote_force` | N | A force acting at `"point": [x, y, z]` off the part (a lever, a handle, a load on an arm), carried by the faces as the force plus its couple (p − c) × F |
| `bearing` | N | A pin pressing on a bore: p₀ cos θ on the half facing the load, none on the other, scaled to the force (p₀ = 4 F / (π d t) on a full bore). The axis is the bore's own unless `"axis"` is given; `loads[].peak_pressure_MPa` gives p₀ |

**Load cases.** `"load_cases": [{"name": "lifting", "loads": [...]}, {"name": "dropped", "loads": [...]}]` solves
each case alone, each refined to its own tolerance; `loads` are added to every case. The lowest safety factor (its
lower value) governs: `safety_factor.case` and `governing_case` name it, `load_cases` lists every case's factor,
peak stress and displacement, and the study is converged only when every case is. `get_strength_study(study=["a",
"b"])` reads several saved static studies the same way, and a search's `fea.safety_factor` constraint takes them as
`study=["a", "b"]` (the worst governs).

**The failure criterion.** `"criterion": "auto"` (the default) judges a ductile material by von Mises against its
yield strength, and a brittle one by Rankine's maximum normal stress: the largest principal stress against the
ultimate tensile strength (`uts_MPa`), the smallest against the compressive strength (`ucs_MPa`; without it the
tensile strength is used in compression too, on the safe side). Brittle is a material given with `"brittle": true`,
or one whose name says cast iron, glass, ceramic, porcelain, alumina, zirconia, concrete, stone, graphite or resin
(SLA prints). `"von_mises"` or `"max_principal"` asks for one. `criterion.side_by_side` gives both factors whenever
both can be judged, and the refinement continues until the governing criterion's own peak settles.

Loads act on faces, never on a point or an edge: a point load has no finite stress under it. A static or buckling
study whose supports leave a rigid motion free is refused, with the number of motions that are free.

## Materials

A study uses four numbers: Young's modulus, Poisson's ratio, the yield strength and the density. Each comes from the
materials library with the document it was read from, or is given with the study together with its source.

```json
{"material": "AL-6061"}
{"material": {"name": "S355JR", "E_GPa": 210, "poisson": 0.3, "yield_MPa": 355, "density_kg_m3": 7850,
              "source": "EN 10025-2, mill certificate 4711"}}
{"material": {"key": "PLA", "poisson": 0.35}}
```

Nothing is defaulted. Without Young's modulus or Poisson's ratio the study is refused and names the missing value.
The library has neither for the woods (oak, white oak, walnut, maple, pine) or alloy steel 4140, no Young's modulus
for PTFE and no Poisson's ratio for PETG, ASA, TPU and the carbon-filled filaments: give them with the study
(`{"key": "OAK", "E_GPa": ..., "poisson": ..., "source": "<datasheet, page>"}`), or in the window's setup.
Without a yield strength the study runs and reports stress and displacement, and no safety factor. A value given
without a source is recorded as `assumed`.

A printed filament is solved as a solid isotropic part with the in-plane modulus of the datasheet's specimens. Its
strength is the weakest sourced direction, the ultimate strength across the layers when the datasheet has it, and the
datasheet's Z / X-Y ratio is named in the result as the knock-down applied. Layers, infill and walls are not simulated.

A study with a `layers` block solves the printed part as a layered (transversely isotropic) solid instead: the
datasheet's in-plane and Z moduli, turned to the print orientation, with the safety factor across the layers and in
them and the same loads solved for the other orientations. `print_strength` defines one;
[PRINT_PHYSICS.md](PRINT_PHYSICS.md#strength-as-printed) has where each constant comes from and what is assumed.

## How the error is stated

The mesh is refined until the answer stops changing.

1. The solid is meshed and solved at least three times. For a static study each new mesh is finer where the error
   indicator of the last one is large (Zienkiewicz-Zhu stress recovery), so the elements go to the fillets, the holes
   and the load path. The surface is meshed again from the B-rep at every level, corners and mid-side nodes on the
   geometry. Each level has at least 1.5 times the elements of the one before.
2. Every level is kept in the result: unknowns, strain energy, largest displacement, peak von Mises stress and the
   error indicator in the energy norm.
3. The stated error of a quantity is **twice its last change** where the last three levels shrink steadily, or
   the remaining change by Aitken's extrapolation when that is larger. Where the levels go up and down, it is
   **twice the larger of the last two changes**: a peak read off a mesh does not converge smoothly, and one small
   step between two meshes is not taken as convergence. It is an estimate with a margin, not a mathematical bound.
   Where the levels move one way without shrinking there is nothing to extrapolate from, and the stated error is
   twice the sum of the last two changes.
4. A study is converged when the stated error of the peak stress is within 5 % and that of the displacement within
   1 % (1 % for a frequency, 2 % for a buckling factor), and the reactions balance the loads. The tolerances can be
   tightened per study.
5. Reactions at the supports are summed and compared with the applied loads, forces and moments; the residual is in
   the result.

The safety factor is the strength over the peak von Mises stress outside the singular zones. It comes with a lower
value that applies the stated error, and with the source of the strength it is measured against.

## Singularities

At a sharp inside corner the elastic stress is unbounded (Williams, 1952): the number a mesh gives there grows with
every refinement and is a property of the mesh, not of the part. Form Studio finds these edges on the mesh (two faces
that meet at more than 180° inside the solid, turning by more than 15°), holds refinement back there, and leaves the
stress within a stated radius of them out of the peak and the safety factor. The radius is 2 % of the part's diagonal
(at least 0.5 mm) and can be set per study.

The edge of a fixed face and the edge of a loaded face are treated the same way when the peak is there and the stress
there rises at each of the last two refinements, by more than 8 % in all: a perfectly rigid support and a load that
ends abruptly are models with a singular line. Stress that merely has not settled yet is not called singular; the
study keeps refining, or ends as not converged.

Each one is listed in the result with where it is, why it is singular, how many nodes were left out, and the stress
there at every refinement, so the growth is visible. The fix for a sharp corner is a fillet; with a fillet the
stress converges and counts.

## A hand estimate beside the result

Where the part reads as a prismatic bar fixed at one end (a cantilever, a strut, a tie rod), a static result carries
`hand_estimate`: the beam-theory stress at the fixed end and the deflection at the load, from section properties
measured on the solid. Its evidence class is `computed (closed form: Euler-Bernoulli beam, section properties measured
on the solid)`, and it shares nothing with the solver.

It applies when the solid is one part, at least three times longer than wide, with the same cross-section along its
length (four slices agree within 8 %), one fixed end face and forces as loads. For anything else it says why no
formula fits: `{"applies": false, "why": "not slender: 80 mm long and 60 mm wide"}`. An estimate that does not fit is
not offered. It leaves out shear deflection and every stress concentration, so a simulated peak well above it points
to a fillet, a hole or a notch the formula does not know.

## A second solver on the same mesh

When an independent finite-element program is installed (`ccx`, which comes with FreeCAD; `form/fea/ccx.py` finds
it on the PATH, in FreeCAD's own folder, at `$FORM_CCX` or at `[fea].ccx` in `studio.toml`), a linear static study is
solved a second time by it, and the result carries `cross_check`: the study's finest mesh (the same 10-node
tetrahedra, curved sides included), the same nodal forces and the same supports (fixed faces as fixed nodes, rollers,
pins and held directions as equations), solved by that program's own elements, assembly and equation solver. The
largest displacement and the whole displacement field (relative L2 difference) must agree within 2 %, and the peak
von Mises stress outside the singular zones within 10 % (the two programs recover nodal stress differently). The
Bench row shows it as *Second solver: agrees* or *differs*, with both numbers.

It is not run for thermal stress (the temperature field is Form Studio's own) or for a layered printed material (the
second program is given isotropic materials only), and without the program the record says so:
`{"ran": false, "why": "No independent solver is installed ..."}`. A study stored before the program was installed
gets its cross-check when it is run again. `FORM_CCX=none` turns it off. `tests/test_fea_crosscheck.py` runs a
cantilever and the plate with a hole on rollers through both when both are installed; on 2026-11-30 the displacement
agreed to 1e-6 and the peak stress to 0.04 %.

## Heat and thermal stress

`thermal` solves steady heat conduction on the same mesh. Conditions sit on picked faces:

| Condition | Unit | Meaning |
|---|---|---|
| `temperature` | °C | The face is held at this temperature |
| `convection` | W/(m² K), °C | Exchange with a fluid at `ambient_C` with coefficient `h_W_m2K` |
| `heat` | W | Heat entering, spread evenly over the faces |
| `heat_flux` | W/m² | Heat entering per area |

A face with no condition is insulated, which is also what a symmetry plane is. At least one temperature or convection
must set the level. The result gives the temperature range with where, the heat through each condition, and the heat
balance (heat in against heat out), which must close.

`thermal_stress` solves that temperature field first and then the static study with the strain α (T − `reference_C`)
added: expansion the supports or the part itself hold back becomes stress, expansion that is free does not. Supports
and loads are as for a static study; the result is a static result with the temperatures beside it.

The material needs its thermal conductivity (`k_W_mK`) for a heat study, and its expansion coefficient (`cte_per_K`)
as well for thermal stress, each from the library with its source or given with one. Steady state only; conductivity
and expansion do not vary with temperature; no radiation.

## Strength as a constraint in a search

`optimize` and `make_lighter` take a static study as a constraint:

```bash
form optimize bracket --vary t:3:10 --minimize solid_mass_g --require "fea.safety_factor>=2"
form lighter bracket --require "fea.safety_factor>=2"
```

A solve costs seconds and a search builds dozens of candidates, so the study is not solved on every one. The search
runs first on what the kernel computes for each candidate. The study is then solved on real candidates, best first,
and by halving between one that failed and one that passed, within 8 solves and 300 s. The winner is the best
candidate that was itself solved and met the constraint; `strength.solved` lists every one with its numbers and
evidence, and a candidate that was not solved is never called feasible. The result says that the search was not
steered by the strength constraint.

`fea.safety_factor` is the lower value, with the stated error applied. `fea.peak_von_mises_MPa` and
`fea.max_displacement_mm` are available too. A candidate whose study does not converge, or on which a picked face is
no longer there, fails the constraint with that reason. With a strength requirement `make_lighter` does not offer
lower infill or fewer walls: the study is of a solid part.

## What the model does not cover

- **Linear elastic material.** No yielding, no creep, no fatigue, no impact. A safety factor below 1 means the linear
  model predicts yield; it does not say how the part fails.
- **Small strain and small displacement.** The load does not change the shape it acts on.
- **Curved faces are followed by quadratic element sides,** not exactly. Where a curved side would turn an element
  inside out, the whole mesh falls back to straight sides and the result's `mesh.element` says so.
- **Isotropic, homogeneous solids,** unless the study has a `layers` block (a printed part as a transversely
  isotropic solid, static studies of one solid only). Infill, walls and raster direction are never in the model.
- **Bonded contact only.** Parts are joined where they touch; sliding, opening and friction are not modelled.
- **Linear buckling** is the load of the perfect elastic part. A real part, never perfectly straight, buckles
  earlier.
- **A study is evidence, not a certificate.** It does not replace a test of the made part.

## Verification

The solver is checked against cases with a known answer, through the same code path a design's study takes: the Strength
module's meshing, faces found from picked points, supports, loads, refinement and the stated error. Each quantity has the
tolerance it must meet. `tests/test_fea_verification.py` runs the suite; this table is written from a run by
`scripts/gen_strength_docs.py`.

<!-- verification:begin -->
| Case | Quantity | Reference | Expected | Got | Error | Tolerance | Pass |
|---|---|---|---|---|---|---|---|
| Cantilever beam, end load | tip deflection | Timoshenko beam: F L^3/(3 E I) + F L/(kappa G A) | 0.19162 mm | 0.19161 mm | 0.01 % | 1.0 % | PASS |
|  | tip deflection (Euler-Bernoulli, no shear) | F L^3/(3 E I) | 0.19048 mm | 0.19161 mm | 0.59 % | 1.5 % | PASS |
|  | bending stress near mid-span, top fibre | M c / I at that node | 29.926 MPa | 29.924 MPa | 0.01 % | 2.0 % | PASS |
|  | hand estimate: stress at the fixed end | M c / I; the estimate measures the section on the mesh | 60 MPa | 60 MPa | 0.00 % | 0.5 % | PASS |
|  | hand estimate: deflection at the load | F L^3/(3 E I); the estimate measures the section on the mesh | 0.19048 mm | 0.19048 mm | 0.00 % | 0.5 % | PASS |
| Plate with a hole in tension | peak stress at the hole / applied stress (Kt, gross) | Howland/Heywood in Peterson, chart 4.1 (d/W = 0.2); Kirsch gives 3 for an infinite plate | 3.1488 | 3.1556 | 0.22 % | 3.0 % | PASS |
| Thick cylinder under internal pressure | peak von Mises stress (at the bore) | Lame, plane strain | 231.32 MPa | 231.53 MPa | 0.09 % | 2.0 % | PASS |
|  | radial displacement of the bore | Lame, plane strain | 0.018159 mm | 0.018158 mm | 0.00 % | 1.0 % | PASS |
| Cantilever under its own weight | tip deflection under gravity | w L^4/(8 E I) | 0.035192 mm | 0.035203 mm | 0.03 % | 1.0 % | PASS |
| Two bonded solids in series | elongation of two bonded solids | F L1/(E1 A) + F L2/(E2 A) | 0.0085714 mm | 0.0085714 mm | 0.00 % | 0.5 % | PASS |
|  | safety factor (the weaker solid governs) | yield / (F / A) | 24 | 24 | 0.00 % | 1.0 % | PASS |
| Block under a bolt preload | shortening under a bolt preload | N L/(E A) | 0.0029762 mm | 0.0029762 mm | 0.00 % | 0.5 % | PASS |
|  | stress under a bolt preload | N / A | 12.5 MPa | 12.5 MPa | 0.00 % | 1.0 % | PASS |
| NAFEMS LE1: elliptic membrane | stress yy at D (2, 0) | NAFEMS, The Standard NAFEMS Benchmarks (1990), test LE1: 92.7 MPa (plane stress) | 92.7 MPa | 92.518 MPa | 0.20 % | 2.0 % | PASS |
| NAFEMS LE10: thick plate under pressure | stress yy at D (2, 0, top) | NAFEMS, The Standard NAFEMS Benchmarks (1990), test LE10: -5.38 MPa | -5.38 MPa | -5.2714 MPa | 2.02 % | 3.0 % | PASS |
| Natural frequencies of a cantilever | mode 1: first bending, thin direction | Euler-Bernoulli, beta L = 1.8751 | 104.44 Hz | 104.88 Hz | 0.42 % | 2.0 % | PASS |
|  | mode 2: first bending, stiff direction | Euler-Bernoulli, beta L = 1.8751 | 208.88 Hz | 209.04 Hz | 0.08 % | 2.0 % | PASS |
|  | mode 3: second bending, thin direction | Euler-Bernoulli, beta L = 4.6941 | 654.51 Hz | 655.57 Hz | 0.16 % | 2.0 % | PASS |
| Natural frequencies of a free beam | free-free mode 1: bending, thin direction | Euler-Bernoulli, beta L = 4.7300 | 664.56 Hz | 663.28 Hz | 0.19 % | 2.0 % | PASS |
|  | free-free mode 2: bending, stiff direction | Euler-Bernoulli, beta L = 4.7300 | 1329.1 Hz | 1317.5 Hz | 0.88 % | 2.0 % | PASS |
| Euler buckling of a column | buckling load factor | Euler: pi^2 E I/(4 L^2) / P | 10.795 | 10.815 | 0.18 % | 2.0 % | PASS |
| Heat through a wall with convection | heat through the wall | q = (T1 - Ta) / (L / k + 1 / h), times the area | 38.4 W | 38.4 W | 0.00 % | 0.5 % | PASS |
|  | temperature of the convective face | Ta + q / h | 68 C | 68 C | 0.00 % | 0.5 % | PASS |
| Heat through a pipe wall | heat through the wall (a quarter) | 2 pi k L (Ti - To) / ln(ro / ri) | 169.96 W | 169.96 W | 0.00 % | 0.5 % | PASS |
|  | temperature at mid-wall (span minus the worst node error) | T(r) = Ti - (Ti - To) ln(r / ri) / ln(ro / ri) | 150 K | 149.99 K | 0.01 % | 0.5 % | PASS |
| Thermal stress in a bar that cannot expand | stress in a bar that cannot expand | E alpha dT | 201.6 MPa | 201.6 MPa | 0.00 % | 0.5 % | PASS |
|  | sideways growth of the free faces | (1 + nu) alpha dT a | 0.01248 mm | 0.01248 mm | 0.00 % | 0.5 % | PASS |
| Thermal stress in a thick cylinder | hoop stress at the bore (hot side, compression) | Timoshenko and Goodier, Theory of Elasticity, art. 151: long cylinder, steady radial heat flow | -330.47 MPa | -329.97 MPa | 0.15 % | 2.0 % | PASS |
|  | hoop stress at the outside (cold side, tension) | the same solution at r = ro | 209.53 MPa | 209.17 MPa | 0.17 % | 2.0 % | PASS |
| Sharp inside corner (singularity) | the sharp inside corner is named and its stress left out | Williams (1952): the stress at a re-entrant corner is unbounded | yes | yes |  |  | PASS |
| Layered material pulled at 30 degrees to its build direction | elongation of the bar | sigma L / E(30 deg), Lekhnitskii / Jones eq. 2.97 | 0.028005 mm | 0.028005 mm | 0.00 % | 0.1 % | PASS |
|  | stress along the bar, everywhere | F / A | 1 MPa | 1 MPa | 0.00 % | 0.1 % | PASS |
|  | largest tension across the layers | sigma cos^2(30 deg): the normal stress on a plane at 30 deg | 0.75 MPa | 0.75 MPa | 0.00 % | 0.1 % | PASS |
|  | largest shear between the layers | sigma sin cos | 0.43301 MPa | 0.43301 MPa | 0.00 % | 0.1 % | PASS |
|  | safety factor across the layers | Z strength / tension across | 33.333 | 33.333 | 0.00 % | 0.1 % | PASS |
| Cantilever of a layered material, three build directions | tip deflection, printed standing (E across the layers along the beam) | Timoshenko beam: F L^3/(3 E I) + F L/(kappa G A), E along the beam, G of the bending plane | 2.0133 mm | 2.0132 mm | 0.01 % | 1.0 % | PASS |
|  | largest displacement, printed flat (in-plane E along the beam) | Timoshenko beam: F L^3/(3 E I) + F L/(kappa G A), E along the beam, G of the bending plane | 1.5518 mm | 1.5561 mm | 0.27 % | 1.5 % | PASS |
|  | largest displacement, printed on its side (bending in the layer plane) | Timoshenko beam: F L^3/(3 E I) + F L/(kappa G A), E along the beam, G of the bending plane; in the layers G = E_p / (2 (1 + nu_p)) | 1.5477 mm | 1.552 mm | 0.28 % | 1.5 % | PASS |
|  | deflection standing / flat | ratio of the two | 1.2974 | 1.2974 | 0.00 % | 1.0 % | PASS |
|  | bending stress near mid-span, top fibre (tension across the layers, standing) | M c / I at that node: statically determinate, the same for any material | 3.0399 MPa | 3.0402 MPa | 0.01 % | 2.0 % | PASS |
| Round shaft in torsion (a couple) | peak von Mises stress, sqrt(3) T r / J | torsion of a round shaft: tau = T r / J, J = pi r^4 / 2 | 110.27 MPa | 111.34 MPa | 0.97 % | 3.0 % | PASS |
|  | angle of twist at the free end | T L / (G J) | 0.007882 rad | 0.007882 rad | 0.00 % | 2.0 % | PASS |
|  | the couple applied (moment of the nodal forces) | the moment given | 1e+05 N mm | 1e+05 N mm | 0.00 % | 0.0 % | PASS |
| Cantilever under a pure moment | bending stress, top fibre at mid-span | M c / I | 60 MPa | 60 MPa | 0.00 % | 1.0 % | PASS |
|  | peak von Mises stress | M c / I | 60 MPa | 60 MPa | 0.00 % | 2.0 % | PASS |
|  | tip deflection under a pure moment | M L^2 / (2 E I) | 0.28571 mm | 0.28571 mm | 0.00 % | 1.0 % | PASS |
| Remote force beyond a cantilever's end | tip deflection (force at the tip plus its couple) | F L^3/(3 E I) + F L/(kappa G A) + (F a) L^2/(2 E I) | 0.33448 mm | 0.33446 mm | 0.00 % | 1.5 % | PASS |
|  | bending stress near mid-span, top fibre | F (L + a - x) c / I | 59.926 MPa | 59.924 MPa | 0.00 % | 2.0 % | PASS |
| Bearing load on a bore | bearing load: resultant along the load | the force given | -2000 N | -2000 N | 0.00 % | 0.1 % | PASS |
|  | bearing load: peak pressure | p0 = 4 F / (pi d t) for p0 cos(theta) on half the bore | 12.732 MPa | 12.732 MPa | 0.00 % | 1.0 % | PASS |
|  | bearing load: no force across the load | 1 + |F_y| / F | 1 | 1 | 0.00 % | 0.1 % | PASS |
| Bar on an elastic support (spring) | end movement: spring and bar in series | F / k + F L / (E A) | 1.0048 mm | 1.0048 mm | 0.00 % | 0.5 % | PASS |
|  | reactions balance the load (springs count) | 1 + the force residual | 1 | 1 | 0.00 % | 0.0 % | PASS |
| Bar stretched by a prescribed displacement | stress from a prescribed stretch | E dx / L | 210 MPa | 210 MPa | 0.00 % | 0.5 % | PASS |
|  | force needed for it (the moved face's reaction) | E A dx / L | 21000 N | 21000 N | 0.00 % | 0.5 % | PASS |
| Brittle shaft in torsion: max-principal beside von Mises | safety factor, largest principal stress (Rankine) | uts / tau (in pure shear the principal stresses are +tau and -tau) | 3.1416 | 3.0936 | 1.53 % | 3.0 % | PASS |
|  | von Mises beside it | yield / (sqrt(3) tau) | 1.8138 | 1.8057 | 0.45 % | 3.0 % | PASS |
|  | peak largest principal stress | tau | 63.662 MPa | 64.65 MPa | 1.55 % | 3.0 % | PASS |
| Two load cases: the lower safety factor governs | governing case is the heavier one | the lowest safety factor governs | yes | yes |  |  | PASS |
|  | study safety factor (the heavier case) | yield / (F / A) | 8.3333 | 8.3333 | 0.00 % | 0.5 % | PASS |
|  | the lighter case's own safety factor | yield / (F / A) | 25 | 25 | 0.00 % | 0.5 % | PASS |

| Case | Study | Refinements | Unknowns | Stated error | Converged | Time |
|---|---|---|---|---|---|---|
| Cantilever beam, end load | static | 3 | 4,380 | 0.5 % | yes | 0.28 s |
| Plate with a hole in tension | static | 4 | 43,461 | 0.7 % | yes | 3.31 s |
| Thick cylinder under internal pressure | static | 3 | 12,345 | 0.3 % | yes | 0.74 s |
| Cantilever under its own weight | static | 3 | 2,574 | 0.1 % | yes | 0.1 s |
| Two bonded solids in series | static | 3 | 3,996 | 0.1 % | yes | 0.18 s |
| Block under a bolt preload | static | 3 | 27,339 | 0.1 % | yes | 1.5 s |
| NAFEMS LE1: elliptic membrane | static | 4 | 27,453 | 0.6 % | yes | 1.48 s |
| NAFEMS LE10: thick plate under pressure | static | 4 | 70,632 | 1.9 % | yes | 5.52 s |
| Natural frequencies of a cantilever | modal | 3 | 3,474 | 0.2 % | yes | 0.18 s |
| Natural frequencies of a free beam | modal | 3 | 3,474 | 0.1 % | yes | 0.17 s |
| Euler buckling of a column | buckling | 3 | 5,541 | 0.5 % | yes | 0.24 s |
| Heat through a wall with convection | thermal | 3 | 15,379 | 0.1 % | yes | 1.31 s |
| Heat through a pipe wall | thermal | 3 | 3,489 | 0.1 % | yes | 0.2 s |
| Thermal stress in a bar that cannot expand | static | 3 | 5,418 | 0.1 % | yes | 0.26 s |
| Thermal stress in a thick cylinder | static | 4 | 32,976 | 0.3 % | yes | 2.03 s |
| Sharp inside corner (singularity) | static | 5 | 105,135 | 4.5 % | yes | 7.22 s |
| Layered material pulled at 30 degrees to its build direction | static | 3 | 38,457 | 0.1 % | yes | 2.1 s |
| Cantilever of a layered material, three build directions | static | 3 | 4,563 | 0.6 % | yes | 0.33 s |
| Round shaft in torsion (a couple) | static | 3 | 35,283 | 2.2 % | yes | 1.96 s |
| Cantilever under a pure moment | static | 3 | 4,269 | 0.1 % | yes | 0.2 s |
| Remote force beyond a cantilever's end | static | 3 | 4,380 | 0.4 % | yes | 0.19 s |
| Bearing load on a bore | static | 4 | 49,590 | 1.2 % | yes | 2.92 s |
| Bar on an elastic support (spring) | static | 3 | 2,862 | 0.1 % | yes | 0.14 s |
| Bar stretched by a prescribed displacement | static | 3 | 3,609 | 0.1 % | yes | 0.18 s |
| Brittle shaft in torsion: max-principal beside von Mises | static | 3 | 29,700 | 0.2 % | yes | 1.61 s |
| Two load cases: the lower safety factor governs | static | 3 | 3,612 | 0.1 % | yes | 0.38 s |

61 quantities in 26 cases, all within tolerance; 34.73 s in total. Run on 2026-12-04 with Netgen 6.2.2608, scikit-fem 12.0.2, SciPy 1.18.1, PyAMG 5.4.1 and NumPy 2.5.5.
<!-- verification:end -->

The cases:

- **Cantilever beam.** 100 × 10 × 10 mm, 100 N at the free end, ν = 0. Deflection against Timoshenko's beam with
  shear (κ = 10(1 + ν)/(12 + 11ν)) and against Euler-Bernoulli; bending stress against M c / I. The hand estimate
  is checked here too: it must give the root stress and the tip deflection of beam theory.
- **Plate with a hole.** A 200 × 100 × 2 mm strip with a 20 mm hole in 100 MPa tension, one eighth by symmetry,
  solved to a stress tolerance of 2 %.
  Howland's solution for a finite width as fitted by Heywood (Peterson's Stress Concentration Factors, chart 4.1):
  Ktn = 2 + 0.284(1 − d/W) − 0.600(1 − d/W)² + 1.32(1 − d/W)³ on the net section. Kirsch's infinite plate gives 3.
- **Thick cylinder.** Inner radius 20 mm, outer 40 mm, 100 MPa inside, plane strain, a quarter by symmetry, solved
  to a stress tolerance of 2 %. Lamé's
  hoop, radial and axial stress at the bore, and the bore's radial displacement.
- **Self weight.** A cantilever under gravity, w L⁴ / (8 E I).
- **Two bonded solids.** Steel and aluminium end to end in tension: springs in series, and the weaker solid sets the
  safety factor.
- **Bolt preload.** A block clamped by a preload: N L / (E A) and N / A.
- **Shaft in torsion.** A round shaft fixed at one end with a torque as a couple on the other: von Mises √3 T r / J
  and the twist T L / (G J) (Saint-Venant; round sections do not warp, so the fixed end is exact).
- **Cantilever under a moment.** Pure bending: M c / I at mid-span and the tip deflection M L² / (2 E I).
- **Remote force.** A force 50 mm beyond a cantilever's end, carried by the end face: Timoshenko's tip deflection
  plus the couple's M L² / (2 E I), and the bending stress F (L + a − x) c / I.
- **Bearing load.** 2 kN across a 20 mm bore 10 mm thick: the resultant and the peak pressure 4 F / (π d t).
- **Spring support.** A bar on an elastic end support: F / k + F L / (E A), with the springs' forces in the balance.
- **Prescribed displacement.** A bar stretched 0.1 mm: E Δ / L and the force at the moved face.
- **Brittle shaft in torsion.** Grey cast iron in pure shear: the max-principal factor uts / τ and von Mises beside
  it (Shigley, 5-9).
- **Two load cases.** The heavier of two tension cases governs, and each case keeps its own factor.
- **NAFEMS LE1, elliptic membrane.** The published benchmark (The Standard NAFEMS Benchmarks, 1990): a quarter of an
  elliptic plate 0.1 m thick with 10 MPa outward on its outer edge; the direct stress σyy at point D is 92.7 MPa.
- **NAFEMS LE10, thick plate.** The same outline 0.6 m thick, 1 MPa on the upper face, held along the mid-plane edge
  of its outer face; σyy at D on the top surface is −5.38 MPa. The support along an edge is a singular line: the
  study names it and leaves the stress within 300 mm of it out, and the benchmark point lies far from it.
- **Natural frequencies.** A clamped-free and a free-free steel beam against Euler-Bernoulli,
  f = (βL)² / (2π L²) · √(E I / ρ A) with βL = 1.8751, 4.6941 and 4.7300 (Blevins, table 8-1).
- **Euler column.** A clamped-free column, P = π² E I / (4 L²).
- **Heat through a wall.** A 20 mm wall held at 100 °C with convection on the other side: q = (T1 − Ta) / (L/k + 1/h)
  and the temperature of the convective face.
- **Heat through a pipe wall.** Radial conduction, Q = 2π k L (Ti − To) / ln(ro/ri), and the logarithmic temperature
  profile at mid-wall.
- **Thermal stress in a held bar.** A bar that cannot grow along its length, heated by 80 K: σ = E α ΔT, and the
  sideways growth (1 + ν) α ΔT.
- **Thermal stress in a thick cylinder.** 200 °C inside and 50 °C outside, plane strain: the hoop stress at the bore
  and at the outside (Timoshenko and Goodier, Theory of Elasticity, art. 151).
- **Sharp inside corner.** An L-bracket without a fillet: the study must name the corner, show its stress growing with
  refinement, and report a peak that leaves it out.

Run it yourself:

```bash
form strength verify            # JSON: every case, expected, got, error, tolerance, pass
form strength verify cantilever plate_with_hole
```

## Timings

A typical bracket, solved to convergence: an aluminium L-bracket 80 × 40 × 60 mm, 6 mm thick, with a 6 mm fillet and
three 6 mm holes, fixed at the two base holes and loaded at the hole of the upright.

<!-- timings:begin -->
| Study | Time | Unknowns | Tetrahedra | Refinements | Evidence | Result |
|---|---|---|---|---|---|---|
| static | 9.3 s | 106,110 | 22,470 | 3 | simulated (FEA, linear static, converged to 1.8 %) | peak von Mises 50.4 MPa, safety factor 5.48 |
| modal | 10.9 s | 71,583 | 13,103 | 3 | simulated (FEA, modal, converged to 0.5 %) | first frequencies 925, 1357, 3154 Hz |
| buckling | 19.0 s | 71,583 | 13,103 | 3 | simulated (FEA, linear buckling, converged to 0.4 %) | load factor 151.6 |

Machine: arm64, Darwin 27.3.0, 18 cores. The time is the whole study in the engine: every mesh, every solve, the stress recovery and the field data.
<!-- timings:end -->

A study runs in the background. It reports its progress (meshing, solving refinement n with its unknowns) and can be
cancelled at any time; a cancelled run stores nothing. A study stops refining when the next level would pass its time
budget (90 s by default) or its limit of unknowns (600,000 for a static study, 160,000 for modal and buckling), and
then says that it stopped before converging.

## Tools and commands

Two MCP tools, and the same from the terminal with JSON output.

| MCP tool | Command | Does |
|---|---|---|
| `strength_study` | `form strength static\|modal\|buckling\|thermal\|thermal_stress <project> ...` | Defines a study and runs it. With no definition: the design's studies and their states |
| `strength_study(study=...)` | `form strength run <project> <study>` | Runs a saved study again |
| `get_strength_study` | `form strength show <project> <study>` | State, progress, the result, the field file; `cancel=True` stops a running study |
| | `form strength list <project>` | The design's studies with their states |
| | `form strength verify` | The verification suite |

`form study strength ...`, `form study static ...`, `form study modal ...`, `form study buckling ...` and
`form study thermal ...` are the same commands; `form study list|run|show` is the Bench, which lists Strength among
every study of the design.

```bash
form strength static bracket --fix 33,20,3 --fix 65,20,3 --force 3,20,45:300,0,-200 --material AL-6061
form strength modal bracket --fix 33,20,3 --modes 4 --material AL-6061
form strength thermal heatsink --temperature 0,0,0:80 --convection 20,5,30:15:25 \
     --material '{"k_W_mK": 167, "source": "6061-T6 datasheet"}'
form strength buckling column --fix 5,5,0 --force 5,5,200:0,0,-1000 \
     --material '{"E_GPa": 210, "poisson": 0.3, "yield_MPa": 355, "density_kg_m3": 7850, "source": "EN 10025-2"}'
```

```json
{"project": "bracket", "kind": "static", "material": "AL-6061",
 "fixtures": [{"type": "fixed", "faces": [[33, 20, 3], [65, 20, 3]]}],
 "loads": [{"type": "force", "faces": [[3, 20, 45]], "vector": [300, 0, -200]}]}
```

The command exits 0 with a converged result, 3 when the study ran and did not converge, and 1 on an error.

What a result holds: `headline`, `evidence`, `how_known`, `converged` (and `not_converged_because`),
`safety_factor` (`value`, `low`, `against`, `strength_source`, `at`), `peak_von_mises_MPa` and `peak_at`,
`max_displacement_mm`, `discretisation_error`, `singularities`, `equilibrium`, `convergence.levels`, `mesh`,
`materials` (every number with its source), `assumptions`, `faces` (what each picked point landed on),
`hand_estimate`, and for the other kinds `frequencies_Hz`, `modes`, `load_factor` and `meaning`, or `t_min_C`,
`t_max_C`, `heat_through_W`, `conditions` and `heat_balance`.

## Stored results and staleness

A study's definition is kept in the project file. Its result is stored beside the revision under a key made of:

- the geometry key of the revision (the design's code, the kernel and the parameter values),
- the definition (kind, supports, loads, mesh options),
- the numbers of every material used,
- the Strength module and the versions of its libraries.

A result is current only when it exists under the key of the head revision. After a change to the geometry, the
loads, a material's sourced value or the Strength module, the stored result is stale: it is still shown, marked with the
revision it describes, and its field is no longer drawn. Nothing marks a result current by hand.

## Field data

For the viewport: the outside surface of the finest mesh with per-vertex results. `get_strength_study` returns
`field_file`, a JSON file beside the result (`<project>/artifacts/studies/strength.<study>/<key>.field.json`).

```json
{"format": "form.fea.field/1", "version": 1, "study": "s1a2b3c", "rev": 4, "kind": "static", "frame": "as built",
 "evidence": "simulated (FEA, linear static, converged to 1.1 %)",
 "units": {"length": "mm", "stress": "MPa", "frequency": "Hz"},
 "vertices": 5195, "triangles": 10398,
 "positions": "<base64: float32 little-endian, 3 per vertex>",
 "indices":   "<base64: uint32 little-endian, 3 per triangle, outward winding>",
 "face":      "<base64: uint32, one per triangle: the B-rep face it lies on>",
 "fields": {
   "displacement":  {"type": "f4", "components": 3, "data": "<base64>"},
   "von_mises":     {"type": "f4", "components": 1, "data": "<base64>"},
   "safety_factor": {"type": "f4", "components": 1, "data": "<base64>"},
   "singular":      {"type": "u1", "components": 1, "data": "<base64>"}},
 "ranges": {"von_mises": [0.02, 124.0], "safety_factor": [2.2, 13800.0], "displacement": [-0.31, 0.21]}}
```

- `displacement`: mm, per vertex. Add a multiple of it to `positions` for the deformed shape.
- `von_mises`: MPa, the smoothed nodal stress.
- `safety_factor`: strength over von Mises stress at that vertex; absent when no strength is sourced.
- `singular`: 1 where the vertex lies in a singular zone that was left out of the verdict. Draw these differently:
  their stress is not a result.
- `stress`: MPa, the smoothed stress tensor per vertex, six components (xx, yy, zz, xy, yz, zx) in the study's frame.
  The orientation search reads it to find the tension across the layers in any print orientation.
- A layered study adds `across_layers` (MPa, the tension normal to the layer plane, 0 where it is compressive) and
  `interlayer_shear` (MPa).
- A heat study has `temperature` (°C) and `heat_flux` (W/m²); a thermal stress study adds `temperature` to the
  static fields.
- A modal or buckling study has `modes` instead: `count` shapes of 3 components per vertex, each scaled so its largest
  component is 1, with `mode_frequencies_Hz` or `mode_load_factors`.
- `frame` is `as built` for one solid and `assembled` for a design of several parts.

About 120 bytes per vertex; a bracket's field is 0.3 to 0.7 MB.

## The Strength module

The solver is an optional module in its own pinned environment, installed from Settings, Modules
with one click (about 190 MB, measured on macOS arm64). Form Studio itself stays importable without it; the solver runs out of
process. The module meshes the B-rep into tetrahedra, gives the shape functions of the quadratic tetrahedron, and
solves with sparse matrices, a direct factorisation, Lanczos eigenvalues and an algebraic multigrid preconditioner.

How it solves: the elements are isoparametric (a quadratic tetrahedron on a quadratic mesh), integrated
with a 14-point rule; element matrices are assembled from the shape-function gradients; one load case is solved by conjugate
gradients preconditioned with smoothed-aggregation multigrid, using the six rigid-body modes as its near-null space
(a sparse direct factorisation below 15,000 unknowns); frequencies and buckling factors come from shift-invert
Lanczos on a factorisation made once.

## The Bench entry

The Bench lists one entry, **Strength**: current only when every study of the design is current for the head
revision, stale when any is, with the lowest safety factor as its headline and a run action that solves every study
that is not current. `form study list <project>` and `list_studies` show it with every other study, route and
document; `form study run <project> strength` solves what is stale. It is registered by `form/fea/bench.py` through
the Bench's hook for later waves (`studies.PROVIDERS`).

In the window the opened row lists each study with its state, **Edit** and **Remove**. A study that cannot run because
of its material (no material, or a value no source gives) makes the row's button **Set the material**, which opens the
setup on that study: its held faces, its loads and its material, with a field for each missing value (Young's modulus,
Poisson's ratio) and where it is from. Save replaces that study; it never adds a second one beside it. Without the
Strength module a defined study says "cannot run yet" and the button installs the module. A run under way shows
**Stop**; a study is solved by one run at a time, and a second Run returns the run already going.

[Open-source licences](../THIRD_PARTY_NOTICES.md)
