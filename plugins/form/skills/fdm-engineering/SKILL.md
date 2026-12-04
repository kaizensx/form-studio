---
name: fdm-engineering
description: Engineer a Form Studio part for FDM printing — orientation, material, load direction, walls, overhangs, supports, first layer, warp, heat and creep. Use when the design's purpose is print and you are choosing how a part is printed or what it is printed in, or when a printed part carries load or lives somewhere hot, wet or sunny. For a model made another way use sheet-metal-and-cnc.
---

# FDM engineering

FORM tools: `form_overview()`, `set_print_setup()`, `suggest_orientation()`, `print_orient()`, `print_strength()`,
`print_warp()`, `compare_printers()`, `get_project()`, `render()`, `analyze()`, `optimize()`, `preview_change()`.

Only for a design whose purpose is print. Numbers here are starting hypotheses. The filament's datasheet, printed
coupons and the selected slicer profile win.

1. Confirm printer, nozzle, material and plate from `form_overview()` (presets read from the slicer). Do not assume
   the installed nozzle or filament. Respect the printer envelope minus the plate margin.
2. Service conditions: load magnitude and direction, static / sustained / cyclic / impact, temperature, water, UV,
   chemicals. Material first candidates: PLA for indoor, stiff, low-temperature parts (creeps under sustained load,
   softens near 55 °C); PETG for general functional parts and damp places; TPU for grip and bumpers. Hot car, sun,
   weather or demanding load: reassess the polymer and process; do not promise PLA or PETG on an open printer is enough.
3. Orientation. `suggest_orientation()` ranks the ways the part can lie on the plate; `print_orient()` searches every
   direction over support, time, strength, surface and tip-over and returns the Pareto front (`pick=` writes the
   choice, `verify=N` slices the best). Choose for the load path first (no small layer-bonded root in peel under
   sustained load), then visible faces and removable supports. `set_print_setup(orientation=...)` applies one, and
   `open_in_slicer()` keeps it. Print settings you decide go in as given: `set_print_setup(print_overrides=
   {infill, walls, layer})` for every slice, or `open_in_slicer(settings={layer, walls, infill, pattern, support,
   brim, seam, load_bearing})`; a part is load-bearing there only when you say so or a strength study loads it.
   One part of several: `set_part_print(project, part, orientation=, material=, layer_mm=)` (part ids from
   `plate_plan`); a part with its own material or layer height gets its own plate, sliced with it, and the plates
   3MF (`plate_plan(write_3mf=true)`) carries the layer height on that part. Never set one part's layer height
   for the whole design.
4. Walls: with a 0.4 mm nozzle start at 1.2–1.6 mm for low load and check the slice gives continuous perimeters
   (`min_wall_mm` in checks; `analyze(map="thickness")` shows where). Overhangs: 45° from vertical is a heuristic,
   not a limit; prefer chamfers and 45° ceilings. No sealed cavities that need support. Keep fit-critical features
   off the first layer or relieve the bottom edge, but not together with slicer elephant-foot compensation unless
   measured.
5. Strength as printed: `print_strength()` solves a strength study with a layered material in the print
   orientation and gives the safety factor across the layers and how it changes with orientation. `statics.*`
   metrics are simple models. More infill does not fix a poor load path, and neither result is a test of a printed
   part: escalate to another material, process or qualified testing when the consequence of failure is high.
6. Warp: `print_warp()` is an indicator from a layer-shrinkage model, never a predicted lift. Say so.

Design-for-printing rules in short (bed orientation, overhangs, bridges, walls, clearances per side, layer
direction, texture scale, splitting large shells): `references/dfm.md`, the same text as `design_guide(topic="dfm")`.

Form Studio never writes generic G-code and never starts a print. A slice is a simulation; report it as one.
