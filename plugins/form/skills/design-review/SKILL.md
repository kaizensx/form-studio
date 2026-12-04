---
name: design-review
description: Review a Form Studio revision from designer, engineer and maker perspectives with the silhouette, relationships and details rubric, the proof sheet, the design rules and a recorded critique. Use when asked for a design review or critique of a design that exists, or before request_release on a part people will see or handle. For checking your own work after each change use self-verification.
---

# Design review

FORM tools: `get_project()`, `render()`, `render_photo()`, `get_design_source()`, `explain_design()`,
`compare_revisions()`, `geometry_diff()`, `critique()`, `design_rules()`, `manufacturability()`,
`strength_study()`, `refine_design()`, `preview_change()`.

Review the actual current revision, not a memory of it. `get_project()` for head, checks and proof; then
`render(view="sheet")`, `render(view="bottom")` and `render(view="iso_back")`. Use the same views between revisions;
`compare_revisions()` and `geometry_diff()` for what changed.

Three scales
1. **Silhouette** (front, left, top): is the mass balanced, the useful volume clear, does it look stable and intentional?
2. **Relationships**: spacing, wall thickness, corner families, repeated features, contact points. A small radius
   hierarchy beats unrelated fillets everywhere.
3. **Details**: seam location, entry chamfers, finger relief, drainage, tool access, the underside and the assembled
   state. For a print also the print orientation and support scars.

`critique()` records the review against the head revision (close-ups per feature, metrics, a checklist, aesthetic
scores from photos); a briefed design cannot be released without a critique pass. Refine changes you applied
(`refine_design(action="apply")`) are their own "Refined" revision: review it like any other, and
`refine_design(action="undo")` can take one change out.

A design with a brief carries a proof sheet in `get_project()` (`proof`): each requirement of the brief with what
the kernel measured on this revision, the tolerance, the evidence class and PASS, FAIL or UNPROVEN. Start the
engineering pass there: a FAIL is a finding with its feature already named, UNPROVEN is an open question, and
neither is a physical result. `design_rules(project)` scores manufacturability, strength proxies, aesthetics and
editability, each deduction with its cause, source and a fix as an edit op.

Three passes
- Designer: proportion, interaction, finish.
- Engineer: interfaces, load path, assembly, tolerances (read the checks and fit model). For a part that carries a
  load, a strength study answers the load path with numbers (`strength_study()`, the strength-studies skill): quote
  its evidence class and its lower safety factor, and never the stress at a singularity it names.
- Maker: can it be made by its process. A print: orientation, layer direction at loaded roots, overhangs, supports,
  seams (read the simulated slice). A model with a process: `manufacturability()` (the sheet-metal-and-cnc skill).

Score each 0–5 and explain the two weakest with evidence from the renders or checks:
function and fit · proportion · geometric coherence · manufacturing integration · assembly and use · visual restraint.

Then list concrete defects, each with the parameter or feature to change and the expected effect. Offer to try the
top one with `preview_change()`; do not commit without the person. Reject for any critical functional defect
regardless of the average. Scores organise critique; they are subjective, not a certification, and not physical
validation.
