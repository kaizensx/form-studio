---
name: cad-core
description: Write a Form Studio design as code (build123d on OpenCascade) that builds, is editable through named Params and passes the checks, and change it with edit_design ops instead of resending the file. Use when calling create_design, add_feature, edit_design or update_design for anything the built-in recipes do not cover, and when you need the contract, the rules, form.parts, assemblies, text and patterns, or a worked example. A build that failed: failure-recovery. A complex design: staged-design.
---

# CAD core: the design contract

FORM tools: `design_guide()`, `design_brief()`, `create_design()`, `edit_design()`, `add_feature()`,
`update_design()`, `build_candidates()`, `repair_feature()`, `render()`, `get_project()`, `get_design_source()`,
`refine_design()`.

A Form Studio design is one Python file with one design class. The kernel builds it, names every face after the
feature that made it, and derives STEP, STL, checks and pictures from it. The source is the only authority.

1. Read `references/contract.md` before the first `create_design()`: skeleton first, editing by ops, the contract,
   the rules and the workflow. `design_guide(topic="core")` returns the same text; for a design whose purpose is print
   it swaps rules 5 and 6 for bed orientation, overhang and wall rules. The rest is one topic each, read when the
   design needs it: `references/sketch.md` (topic `sketch`: extrude, cut and revolve from a sketch, its exact schema
   and worked examples), `hardware.md` (`form.parts`), `assemblies.md`, `marks.md` (text and patterns),
   `robust.md` (when a build fails or looks wrong, heavy designs, refinement) and `openscad.md`.
2. Skeleton first, one validated feature at a time: `create_design()` with the skeleton feature only, look at
   `render(view="sheet")`, then one `edit_design(ops=[{"op": "insert", "feature": ..., "code": ...}])` per feature
   (the one way to add a feature; add_feature(kind="code") is the same op). A feature that fails
   twice is deferred and listed; it never blocks the design.
3. One feature per independent operation (a part, a cut, a fillet set, a layout), never "Lid and pins". Write plain
   numbers in features: they are lifted into parameters on their own.
4. Change a design by naming what changes: `get_design_source()` once (it returns one method per feature and the
   feature ids), then `edit_design()` with ops (replace, insert, delete, set_param; suppress, restore, move,
   rename, split for the feature tree). One call is one build and one revision; only the changed feature and the
   ones after it are built. `update_design(source=...)` is for a different design, never for a change.
5. Say what must be true and let the kernel check it: `design_brief()` returns the contract (kernel-checkable
   assertions) and an audit of missing, conflicting or impossible numbers to settle before coding;
   `@feature(..., expects=[contract.bolt_circle(4, 5.2, 60)])` makes a feature fail where it misses, with measured
   against wanted; `get_project()` returns the proof sheet. Claim only its PASS rows (the brief-to-contract skill).
6. The source is checked before the kernel runs (preflight) and every problem comes back at once: violated
   constraints, unknown names and keywords, undeclared parameters, a clockwise Polygon extruded upward, a thread
   pair that does not engage. Fix them all in one call.
7. A build that fails comes back diagnosed. Apply its first fix, or `repair_feature()`; a risky step with two or
   three plausible constructions: `build_candidates()` builds and scores them in parallel; you keep one. The ladder
   is in the failure-recovery skill.
8. Worked examples that build: `references/example-recipe.md` (a two-part box written as a Recipe) and
   `references/example-features.md` (a FeatureDesign with one method per feature).
9. Nothing is added to your design after a build unless you ask. `refine_design(action="propose")` builds candidate
   refine changes (fillet tiers, an edge break, a grip zone, ribs, ...) that keep the checks, the brief and the faces
   of fit, access, mechanism and interface features, each measured and drawn; the head stays as it is. Apply only
   the ones that serve the design (`action="apply", names=[...]`); `action="undo"` takes one out again. Give fit,
   access, mechanism and interface features those roles so they stay exact.
10. Before you say it is done: read the result, look at the sheet, measure, read the proof sheet (the
    self-verification skill).

Complex designs (a mechanism, an organic or styled form, a texture, several parts) are staged: see the staged-design
skill. A new idea with no fixed construction starts with concept-generation. Meshes to make editable: see
remodel-from-mesh.

Units are mm, degrees and grams. A dimension is `specified` only with a named source, `measured` only when the person
measured it and told you, otherwise `assumed`. The design source runs in Form Studio's kernel worker: write geometry,
never file, network or process access.
