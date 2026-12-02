---
name: verify-print
description: Verify a Form Studio revision before calling it printable or ready to print — regeneration, checks, measured interfaces, views, the simulated slice, the evidence stage. Use when a design whose purpose is print has changed geometry or exports, and whenever the person asks "is it ready to print?" or "will it print?". For checking any design after a change, print or not, use self-verification first.
---

# Verify before you say "ready to print"

FORM tools: `run_pipeline()`, `get_job()`, `get_project()`, `render()`, `print_simulation()`, `slice_test_piece()`,
`setup_status()`, `open_in()`, `compare_to_reference()`.

1. `run_pipeline()` (poll `get_job()` if it is still running; after a change of a large design the exports and
   checks run in the background, and `get_job()` follows a job a newer change replaced to the one that runs now).
   Every output must be **current** for the head revision; stale, failed or missing outputs mean you are not looking
   at this design.
2. `get_project()`: read `verdict` and `blocking`, every check with its evidence class (computed, heuristic, model),
   the proof sheet and the gate reasons. Confirm solid count, envelope against the printer, and the **interface**
   dimensions measured off the solid — not only the overall size or the input values.
3. Look: `render(view="sheet")`, `render(view="bottom")`, and a highlight of the interface
   (`render(highlight="feature_id")`). Confirm the images are of the current revision.
4. Slice: read the slicer machine, nozzle, filament and plate from `get_project()`; a slice is a **simulation** with the
   slicer's estimates. `print_simulation(layer=...)` draws the sliced print at a layer and lists the bridge and
   overhang layers: look at the first layer, overhangs, supports and interface layers.
5. A design rebuilt from a mesh: `compare_to_reference()` for each part, against its tolerance (0.1 mm by default).
   When it aligned the mesh first (`alignment.applied`: the mesh was only moved or turned, as a print export
   placed on the bed is), report the motion and the deviation after it, and keep `unaligned` in mind: an
   aligned pass means the shape matches, not that the design sits where the mesh does.
6. If the slicer or kernel is missing, `setup_status()` says what and the command to fix it. Ask the person to run
   `form setup`; never run fixes yourself. Finish the checks that do not need it and name the missing evidence.

Report the highest stage actually reached, with a PASS / FAIL / NOT RUN list tied to the revision number:
draft → geometry checked → sliced and inspected (simulated) → physically validated for stated conditions (only with a
real print the person reported). Never turn a failed or unexecuted check into a pass, and never delete a check to get a
clean report. `open_in(what="3mf")` opens the slicer project for the person; it does not print.
