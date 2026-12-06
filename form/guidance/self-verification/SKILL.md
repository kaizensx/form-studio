---
name: self-verification
description: Verify your own Form Studio work before claiming it — read the build result, look at the renders, measure the interfaces, read the proof sheet and the checks, then report only what was established. Use when you are about to say a design is done, fixed, changed as asked or correct, after every create or edit, and whenever the person asks "is it right?", for any purpose (model or print). For print readiness specifically, continue with verify-print.
---

# Self-verification

FORM tools: `verify()`, `get_project()`, `render()`, `render_photo()`, `measure()`, `analyze()`, `analyze_selection()`,
`geometry_diff()`, `compare_revisions()`, `critique()`, `get_design_source()`, `explain_design()`.

A build that succeeded is not a design that is right. Run this loop after every change; the checklist with the
result fields to read: `references/verify.md`, the same text as `design_guide(topic="verify")`.

1. **Result.** Read what the call returned before anything else: `head`, `verdict`, `blocking`, each entry of
   `changed` (a `status` of `skipped`, only after `partial=True`, means the feature is not in the solid),
   `partial`, `proof.summary`.
2. **Look.** The sheet and section every build returns (`render(view="sheet")` for a revision you did not just
   build): every view, the underside, the section. For several parts also `render(view="assembled")` and `render(view="exploded")`. Name what you see against what was asked,
   feature by feature. Use `render(highlight="<feature id>")` when a feature cannot be found by eye.
3. **Measure.** Every dimension you are about to state, on the solid: `measure(project, at=[x, y, z])` for a hole
   or boss diameter and the face under a point, `measure(from_point=, to_point=)` for a distance,
   `analyze(map="thickness")` for the thinnest wall and where it is. Inputs echoed back are not measurements.
4. **Prove.** `verify(project)`: one call that waits for the checks, exports and proof, then says `done` and lists
   every `open` item (FAIL, unchecked, UNPROVEN or pending proof, skipped feature, fallback, stale export, timed
   out, and `completeness`: parts that rest on each other with no joint, a fit sized to its mating part with no
   clearance, a knob or handle with no grip). While done is false, fix or state each one. `get_project()` has the same answer and the proof sheet row
   by row, every check with its evidence class, `craft_fallbacks`, the release gate's reasons. FAIL and UNPROVEN rows are findings, not noise. A failing check words its
   failure ("Intermediate shaft collides: at least 1.12 mm deep at -610°"): quote that line, not the check's name.
5. **Compare.** After an edit, `geometry_diff(project, a=<previous rev>)`: material was added and removed only
   where the change was meant to be. A diff elsewhere is a regression.
6. **Critique** a briefed or styled design with `critique()` and answer its checklist from the pictures.
7. **Report** the revision number, what was verified and how (looked, measured, proved), what is assumed, and what
   was not verified. Words such as "done", "works" and "fits" need a row behind them. Name the files with their
   paths from `verify`'s `output_files`: they are the head revision's only (STEP, STL, 3MF, a pair per part,
   documents such as the parts list or cost); numbers you quote come from that same revision. Every file a tool
   hands on (G-code, drawings, board fab files, renders, reports, flat patterns) is in the design's `outputs/`
   folder and listed in that tool's `delivered`; earlier revisions' files are in `outputs/history/`.

Stop and fix when any step disagrees with the request. Do not report first and verify later.
