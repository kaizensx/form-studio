---
name: staged-design
description: Stage a complex Form Studio design (a mechanism, an organic or styled form, a texture, several parts) through brief, guide topics, exemplars, plan, skeleton, one feature at a time, proof, critique and refinement. Use when a request is more than a simple prismatic part, or when create_design refuses a design as complex until it has a brief and a plan.
---

# Staged design

FORM tools: `design_brief()`, `design_guide()`, `design_examples()`, `plan_design()`, `create_design()`,
`add_feature()`, `edit_design()`, `repair_feature()`, `get_project()`, `build_candidates()`, `render()`,
`render_photo()`, `critique()`, `refine_design()`, `ask_user()`, `ask_measurement()`.

Form Studio enforces this for complex designs: `create_design()` refuses one without a plan and gives the reasons
(a heuristic read from the words of the brief and the source: "snap", "handle", "lid", `solids = 2`).

A new idea with no fixed construction comes before all of this: the concept-generation skill, then stage the
concept the person picks.

1. **Brief.** `design_brief()`: goal, requirements, key dimensions with their source (measured, specified or
   assumed), constraints, style and the unknowns. Never guess a dimension that changes fit, load or safety: ask with
   `ask_user()` or `ask_measurement()`, one question at a time, at most three per task. The brief returns the guide
   topics and exemplars to read (`read_topics`), and the contract: the requirements as assertions the kernel will
   check (add `assertions` for what the words do not say) with an audit of what is missing, conflicting or
   impossible in the numbers. Put `audit.ask` to the person once, before any code; a brief whose numbers cannot all
   hold is refused by `plan_design()` and `create_design()` until it is written again. How to write requirements
   the kernel can check: the brief-to-contract skill.
2. **Read.** `design_guide()` for each topic the brief names. The brief returns the closest exemplars' techniques
   and code blocks: learn the construction, do not copy the form; the silhouette, proportions and details are
   yours. `design_examples(technique=...)` for a construction you need; `design_examples(name=...)` gives a whole
   exemplar only when you need it.
3. **Plan.** `plan_design()`: every feature with how it is built (which form.craft helper, which sections), the parts,
   key dimensions, mechanisms with their clearances, textures with their tier, and a route per feature. Unknown
   helper names are refused; each step comes back with its risk and fallback. A design the words make multi-part
   must declare `parts` and `clearances` (and `magnets` when it has them).
4. **Skeleton.** `create_design()` with `plan=<brief id>` and only the skeleton feature. Look at the six-view sheet
   and the section it returns before adding anything. Use the plan's feature ids as they are: in Form Studio's chat
   the person watches the plan tick, a step is done when the call that names its feature succeeds (the skeleton:
   the plan's first `create_design()`), and a feature a partial build left out is marked failed with the reason.
5. **One feature at a time.** `edit_design(ops=[{"op": "insert", "feature": ...}])` per plan step; give the feature that owes a requirement
   `expects=[...]` so a miss fails there, with measured against wanted. A failure comes back diagnosed: apply the
   first fix with `edit_design()` (one op, one build) or `repair_feature()`, retry at most twice, then defer it and
   list it. A risky step with several constructions: `build_candidates()`. The ladder: the failure-recovery skill.
6. **Proof.** `get_project()` returns the proof sheet: every requirement with what the kernel measured, the
   tolerance, the evidence class and PASS, FAIL or UNPROVEN. Repair a FAIL at the feature it names. In your summary
   claim only PASS rows, name every FAIL and UNPROVEN row, and never call the sheet a physical result.
7. **Critique.** `critique()` with close-ups, metrics and a checklist; for a design that must look good, score the
   aesthetic items from `render_photo()` pictures. Fix the lowest item and critique again. A briefed design cannot be
   released until its head revision has a critique pass.
8. **Refinement, when you choose.** `refine_design(action="propose")` offers measured, drawn refine changes that keep
   the checks, the brief and the interface faces; the head stays as it is. Apply the ones that serve the design
   (`action="apply", names=[...]`); `action="undo"` takes one out again.

One request makes one design, and a conversation has one design in front. A second `create_design()` states its
relation to it: `replaces` (a new revision of it: a better attempt at the same request), `part_of` (one more part
of it), `alternative` (a separate design in its family) or `new` (unrelated). The person can put another of the
conversation's designs in front, or run one of your calls again from Form Studio; a note with their next message
says so. Read `get_project()` again before relying on what you saw.
