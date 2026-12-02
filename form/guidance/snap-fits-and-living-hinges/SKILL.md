---
name: snap-fits-and-living-hinges
description: Design joints that flex — cantilever snap hooks, annular (ring) snaps, clips, detents and living hinges — sized by permissible strain from the material's sourced properties, built with form.craft, oriented so the flexing section lies along the layers, and checked. Use when a part must click, clip or snap on, stay closed without screws, be separable or permanent by its hook angle, or fold on a thin web. For pin hinges, sliders, gears and multi-part motion use assemblies-and-mechanisms.
---

# Snap fits and living hinges

FORM tools: `calculate()`, `design_brief()`, `plan_design()`, `create_design()`, `add_feature()`, `edit_design()`,
`get_project()`, `render()`, `strength_study()`, `set_print_setup()`, `slice_test_piece()`.

A snap is a beam that must bend by its undercut and survive. Size it before drawing it. Equations, defaults, the
helpers and a worked cover: `references/snaps.md`, the same text as `design_guide(topic="snaps")`.

1. **Choose the joint from what it must do:** cantilever hook (most cases), annular snap (round caps), detent
   (positions), living hinge (folds, only in a material that takes it). Decide separable or permanent: the return
   angle, 90° locks, 30° to 45° releases.
2. **Size it:** `calculate(calculator="snapfit", inputs={"kind": "cantilever", "material": "PETG", "length": 15,
   "width": 6, "undercut": 1.0})` returns the thickness the strain allows, the deflection force and what it could
   not compute (give `mu` for mating force; `use="frequent"` for a joint opened often). Quote each value with its
   evidence word. A hinge: `calculate(calculator="hinge", inputs={...})`.
3. **A snap is a mechanism for the staged gate:** `design_brief()` then `plan_design()` before `create_design()`.
4. **Build it** with `craft.cantilever_snap`, `craft.annular_snap`, `craft.detent` or `craft.living_hinge`, fused
   with `craft.safe_union`; or on an existing flat face in one action, `add_feature(kind="snap_hook", at=, normal=,
   length=, thickness=, width=, lip=, up=)`. Give it `role="interface"` so refinement leaves it exact.
5. **Give it room and a way in:** a window or slot for the lip, clearance behind the beam for its deflection, a
   lead-in chamfer on the mating edge, a fillet at the root, and a way to release it if it is meant to open.
6. **Make it along the layers.** A printed beam bends in XY, lying flat; standing up it breaks at a layer line.
   Read the strain check in `get_project()`.
7. **Look and check:** `render(view="sheet")` for which way each lip points, the proof sheet, then a real test
   piece before the whole part: only a printed hook tests strain, root radius and relaxation.

Never promise a living hinge in PLA or PETG, never quote a mating force the calculator left under `not_computed`,
and never treat the strain check as a fatigue result.
