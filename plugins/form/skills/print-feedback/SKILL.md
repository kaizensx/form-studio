---
name: print-feedback
description: Turn a real print's outcome into the next Form Studio revision — failed prints, warping, poor fit, broken parts, photos of the result, measurements of the made part. Use when the person reports what happened after printing or making the part.
---

# Print feedback

FORM tools: `get_project()`, `record_physical_result()`, `compare_revisions()`, `geometry_diff()`, `preview_change()`,
`commit_change()`, `project_knowledge()`, `form_overview()`.

1. Collect what distinguishes causes: photos under ordinary light, the measured deviation (calipers), material and
   nozzle, orientation, which revision was printed and any slicer setting the person changed. Ask only for evidence
   that separates causes.
2. Separate geometry causes (wrong interface, thin root), process causes (first layer, cooling, supports, seam) and
   material causes (moisture, creep, heat). Rank the plausible causes and propose the smallest test that tells them
   apart. Change one variable at a time where you can.
3. Record only what the person observed: `record_physical_result(kind="fit", result=...)` for this part,
   `kind="widths"` for measured pairs, `kind="test", test=, values=[...]` against a test of the test plan. Never
   record a result the person did not report.
4. Keep the printed revision; make the fix a new revision (`preview_change()`, then `commit_change()` with a note that
   names the observation). `compare_revisions()` and `geometry_diff()` show what changed since the printed one.
5. Keep the lesson with the design: `project_knowledge(action="add", kind="note", ...)` with the person's words as
   the source.

Printer state: `form_overview()` reports the configured printer. Form Studio only reads; it never starts, pauses or
uploads a print. A camera frame or status is only as fresh as its timestamp: do not infer adhesion or a successful
print from a stale frame, and do not claim to be monitoring a print. Never promise strength from appearance.
