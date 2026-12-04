---
name: modular-storage
description: Design Gridfinity bins and baseplates, drawer dividers and custom tool inserts in Form Studio. Use when the person wants to organise a drawer, toolbox or desk with bins, dividers or pockets.
---

# Modular storage

FORM tools: `make_gridfinity()`, `create_design()`, `brief_presets()`, `describe_recipe()`, `create_project()`,
`ask_measurement()`, `preview_change()`, `commit_change()`, `slice_test_piece()`, `render()`.

1. Read the real drawer: inner width, depth and usable height to the lowest obstruction (`ask_measurement()`; a
   drawer is measured, not guessed). `brief_presets(preset="organizer")` lists the questions. Check what base or
   bins already exist.
2. Gridfinity in one call: `make_gridfinity(preset="bin" | "tray" | "parts_tray" | "baseplate", values={...})`;
   `describe_recipe(recipe="gridfinity_bin")` lists the parameters (Gridfinity is a standard interface, so the
   generator keeps it exact). A divided insert sized to the drawer: design it yourself with `create_design()`, the
   drawer's inner size less a stated clearance, the rows, columns, wall and floor as parameters. Small boxes and
   battery or card holders: the `storage_box` and `battery_holder` recipes; `edit_design(ops=[{"op": "eject"}])`
   makes one the design's own code to edit. Keep the reusable base interface separate from
   the object pockets; do not change the grid interface to fit a pocket.
3. Pockets: measured tool sizes plus a stated per-side clearance; finger access for every tool; walls thick enough
   between pockets (check `min_wall_mm`). The drawer must still close with the tallest tool in place.
4. For a print, make one cell or `slice_test_piece()` first and check it seats on the person's base before the set.

Ecosystem names are not fit guarantees: verify against the person's real base and tools.
