---
name: strength-studies
description: Answer "will it hold?" on a FORM design with a strength study — supports and loads on picked faces, a sourced material, a result read with its convergence and its singularities. Use when asked about strength, stiffness, safety factor, deflection, natural frequency, buckling, temperature or thermal stress, or before calling a load-bearing part ready.
---

# Strength studies

FORM tools: `analyze_selection()`, `strength_study()`, `get_strength_study()`, `set_appearance()`, `optimize()`,
`make_lighter()`, `inverse_design()`, `get_inverse_design()`, `topology_optimise()`, `get_topology()`,
`apply_topology()`, `print_strength()`, `edit_design()`.

A study is a simulation with a stated error. Report it as one: quote the evidence class it returns
(`simulated (FEA, linear static, converged to 1.8 %)`), never "it will hold" on its own. Full method, limits and the
verification table: `references/strength.md`.

1. **Ask what the part must carry** when the person has not said: how big the load is, where it acts, where the part
   is held. A load you invent makes every number after it meaningless. Mark an assumed load as assumed.
2. **Pick faces as points.** A support or a load sits on a face, given as a point on it, `[x, y, z]` in design
   millimetres on the part as printed. Check each point with `analyze_selection(items=[{"kind": "face", "at": [...]}])`
   first: it names the face, its type and its area. A hole's wall is a cylinder; pick a point on the wall, not on the
   axis. Never load a point or an edge.
3. **Hold it the way it is held.** `fixed` for a face that is clamped or glued, `pin` for a hole on a shaft or a bolt
   that may turn, `roller` for a face resting on a surface or a symmetry plane, `hold` for single directions. The
   supports together must stop the part moving and turning as a whole, or the study is refused.
4. **Give the material.** When the person has not said what it is made of and the design has no material, ask
   (`ask_user` with the likely choices): the material decides the answer, so never pick one silently.
   `material="AL-6061"` reads Young's modulus, Poisson's ratio, yield and density with their sources (PLA, ABS, PC,
   nylon, PMMA, PEEK, the metals and POM have a sourced Poisson's ratio). When a value is missing the study says which
   (PETG, ASA, TPU and the CF filaments have no sourced Poisson's ratio; the woods and 4140 steel have neither value,
   PTFE no Young's modulus); give it with where it is from
   (`{"key": "PETG", "poisson": 0.38, "source": "<datasheet, page>"}`), and say that it is assumed when you have no
   source. Without a yield strength there is no safety factor: do not make one up from a typical number.
   `form_overview` says whether the Strength module is installed; when it is not, the study refuses: tell the person
   what it adds (Settings › Modules installs it).
5. **Run and wait.** `strength_study(...)` starts it in the background; `get_strength_study(project, study,
   wait_s=60)` returns it. A typical bracket takes 10 to 30 s.
6. **Read the result in this order:**
   - `converged`. If false, say so with `not_converged_because`; there is no safety factor to quote. Refine the
     question (a smaller part of the load case, `mesh.budget_s`), do not round the number up.
   - `safety_factor.low`, the value with the stated error applied, and `safety_factor.against` (yield, or for a
     printed filament the ultimate strength across the layers).
   - `singularities`. Each is a place whose stress was left out because it has no finite value: a sharp inside
     corner, the edge of a rigid support. **Never quote the stress there as the part's stress**, and never use
     `max_von_mises_MPa_anywhere` of a level as a result. For a sharp inside corner the fix is a fillet: propose it
     with `edit_design()`, run the study again, and the corner then has a real number.
   - `cross_check`. When an independent solver is installed, a linear static study is solved again on the same
     mesh by it. `ran: true` with `agrees` says whether largest displacement (within 2 %) and peak stress outside
     the singular zones (within 10 %) match; quote both numbers. `ran: false` carries `why`: say the result was not
     cross-checked. Agreement is two solvers on one mesh and one set of assumptions, not a test of the part.
   - `hand_estimate`. Where the part reads as a bar fixed at one end, the beam-theory value is beside the result. A
     simulated peak far above it means a stress concentration; far below it, check the loads.
   - `equilibrium`, `material_notes` and `assumptions`: linear elastic, small displacement, a printed part solved
     solid and isotropic. Several parts are bonded only where they touch: `bonding` names the pairs and any part with
     a gap (not bonded, no contact modelled). Say so when a part the person expects to bear on another has a gap.
7. **After any change to the design the study is stale.** `get_strength_study` says which revision the stored result
   describes. Run it again before repeating its numbers. To change one input of a saved study (another material, a
   finer mesh), pass it with `study="<id>"`: the study is changed and runs again.

Every key of a support, a load, a thermal condition and a material is read or refused by name: when a call is refused,
fix the key it names (`yield_MPa`, not `yield`), never drop it.

Loads that are not a plain force: a torque or bending moment is `{"type": "moment", "faces": [...], "vector": [Mx,
My, Mz]}` in N mm (never two forces); a force acting off the part (a lever, a handle, an arm) is `remote_force` with
`"point"`; a pin in a hole is `bearing` on the bore (cosine pressure, not a force spread evenly). A support that gives
is a `spring` (`stiffness_N_mm` for the face); a known movement is a `displacement` (then quote `reactions`).
Several ways the part is used (lifted, dropped, clamped): `load_cases=[{"name", "loads"}]`, and quote the governing
case with the lowest factor. A brittle material (cast iron, glass, ceramic, an SLA resin print) is judged by its
largest principal stress against `uts_MPa` (`criterion` "auto" does it; give `ucs_MPa` for compression): quote
`criterion.used` and both factors in `criterion.side_by_side`, never von Mises alone for a brittle part.

Other kinds: `modal` (natural frequencies; no supports means a free body), `buckling` (the factor on the loads at
which a slender part buckles; a real part buckles earlier), `thermal` (steady temperatures and heat flow from
`thermal=[...]` conditions) and `thermal_stress` (the stress that temperature field causes).

Making it lighter or stronger: `optimize(..., constraints=["fea.safety_factor >= 2"])` and
`make_lighter(require=["fea.safety_factor >= 2"])` solve the study on real candidates, a bounded number of them. Only
candidates listed under `strength.solved` with `ok` were checked; say how many were.

A requirement instead of a guess ("hold 250 N with a safety factor of 3, as light as possible"): define the study,
then `inverse_design(minimize=["mass_g"], require=["fea.safety_factor >= 3"])`. It searches the design's parameters
and returns a Pareto front in which every variant was built and solved; quote the budget it used and say the front
is approximate. Removing the material that carries no load: `topology_optimise(volfrac=0.5)` finds the layout on the
study's mesh and rebuilds it as lightening pockets (features with `topo_inset`, `topo_fillet`, `topo_web`), then
studies the rebuilt part. Report the rebuilt part's studied safety factor, never the density field's; when the
outcome is "mesh body", say that it is a mesh and not editable CAD. Nothing changes until `apply_topology`.
Pockets go along the pull direction: for a bracket or an arm loaded in its own plane, pull through its thickness
(the side view becomes a truss); the default is the thinnest direction of the box. The run finishes inside
`budget_s` (240 s by default, meshing included): a mesh too fine for the limit is made coarser before it starts
and a run that reaches the limit returns its layout so far (`stopped` says so). The regions kept solid around the
held and loaded faces shrink by themselves on a thin part (`notes` says by how much); a pocket that would cut a
member through is left out and listed in `pockets_left_out`. Quote those lines; do not retry with other `h` or
`rmin` hoping for a different answer.

A printed part: `print_strength(project, study=...)` solves the same study with a layered material in the print
orientation and gives the safety factor across the layers.

What a study does not tell you: fatigue, impact, creep, yielding, layer adhesion of a print, a bolted joint opening,
sliding contact. Say so when the question touches one of them. A study is evidence, not a certificate, and not a
test of the made part.
