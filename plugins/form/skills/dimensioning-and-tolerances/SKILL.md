---
name: dimensioning-and-tolerances
description: Dimension a Form Studio design so parts meet as intended — choose a fit (ISO 286 for machined parts, clearance per side for printed ones), size holes for standard screws, keep nominal, clearance and process allowance apart, record where every number came from, check a gap with a tolerance stack, and put it on a drawing. Use when something must slide, locate, press or clear, when a hole takes a screw, pin, shaft or bearing, when asked "what tolerance" or "will it still fit at worst case", or when making a drawing with fits or GD&T. For calibrating a printer's fit from coupons use fit-calibration.
---

# Dimensioning and tolerances

FORM tools: `calculate()`, `add_feature()`, `standard_part()`, `measure()`, `tolerance_stack()`,
`get_tolerance_stack()`, `ask_measurement()`, `commit_change()`, `drawing()`, `export_pmi()`, `check_drawing()`,
`set_print_setup()`.

Fit tables, hole sizes, the stack-up method and a worked stack: `references/tolerances.md`, the same text as
`design_guide(topic="tolerances")`.

1. **Name the function of each interface first:** runs, slides, locates, presses, clears, seals. The function picks
   the fit; the process decides whether the fit can be held as made.
2. **Three numbers, three parameters.** The nominal size of the mating thing (group `brief`, with its source), the
   clearance (group `interface`, per side, said so in the label) and any process allowance (group `process`).
   Never fold a clearance into a nominal.
3. **Machined or moulded:** an ISO 286 fit. `calculate(calculator="fit", inputs={"fit": "H7/g6", "diameter": 8})`
   gives the limits and the clearance range, over a temperature span when asked; `add_feature(kind="hole",
   standard="iso286", nominal=8, fit="H7", picks=[{"at": [x, y, z]}])` cuts the hole at mid-tolerance.
4. **Printed:** ISO 286 is micrometres and a print holds about a tenth of a millimetre. Use a clearance per side
   from the table, state it as assumed until a coupon confirms it, and set the acceptable gap with
   `set_print_setup(fit_gap_min_mm=, fit_gap_max_mm=)`.
5. **Screws and standard parts:** never type a hole size. `add_feature(kind="hole", standard="clearance",
   size="M4", fit="normal")`, `standard_part(action="place", ...)` or `form.parts` in code read the standard's
   table.
6. **Provenance on every interface number:** measured only when the person measured it (`ask_measurement()`
   records how), specified with the named document, otherwise assumed. Pass it with `commit_change(provenance=)`.
7. **A gap that matters across parts:** `tolerance_stack(project, a={...}, b={...}, spec=[lsl, usl])` finds the loop
   through the mates and returns worst case, RSS, Monte Carlo, Cpk and each contributor's share. Tighten the
   largest contributor, not all of them. Numbers the person gives (a part list with nominals and tolerances, no
   design needed): `tolerance_stack(rows=[{"name", "nominal", "tol", "sign"}], spec=[lsl, usl])`, which also writes
   the report, the CSV and the histogram; never do a stack by hand.
8. **Confirm on the solid:** `measure(at=...)` on the hole wall, then the drawing: `drawing(project)` dimensions
   the size parameters from the solid; fits, datums and GD&T appear only where you declare them in `spec`.

Say per side or total every time you state a clearance, and never call a modelled fit a tested one.
