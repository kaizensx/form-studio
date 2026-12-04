---
name: industrial-design
description: Develop the form and appearance of a Form Studio design — design language, proportion, continuity, radius hierarchy, surface breaks, detail rhythm, materials and colour — and polish it until it reads as a product. Use when the person cares how it looks or feels, asks for something nicer, premium or beautiful, before or while modelling. For critiquing a finished revision use design-review; for different structural approaches to a new idea use concept-generation.
---

# Industrial design that can be evaluated

FORM tools: `design_guide()`, `design_examples()`, `render()`, `render_photo()`, `critique()`, `set_appearance()`,
`preview_change()`, `commit_change()`, `edit_design()`, `refine_design()`.

Adjectives such as "premium" are not acceptance criteria. Translate intent into observable geometry.

1. Establish use, visible faces, material and two or three real references. Say what transfers from each: silhouette,
   mass distribution, edge transitions, reveal depth, hardware treatment. Do not copy logos.
2. Write the design language before any code, three to five lines: the archetype, the one gesture, the proportion
   system, three radius tiers in mm, where the surface break runs, the two or three materials. Read two close
   exemplars first with `design_examples()`.
3. Default direction: quiet objects, clean silhouette, restrained transitions, purposeful negative space, concealed or
   aligned fixings, tactile finger access, a logical seam. The manufacturing process should explain the details.
4. When the construction itself is open (how it holds, mounts or opens), that is a concept board, not styling: the
   concept-generation skill. Three corner radii on one box are not three concepts.
5. Details: a radius hierarchy of three tiers instead of unrelated fillets; entry chamfers; finger relief; drainage
   where water can stand; seams and split lines away from the main visible face; text and logos optional, off by
   default. Never drop rounding because a fillet failed: a smaller radius, one edge loop at a time, or rounding in
   the section.
6. Judge the surface it will really have. For a print: the filament surface, not a metallic render; no grooves or
   text below a printable scale; a chamfer instead of a bottom fillet that would print unsupported.
7. Look, score, fix: `render_photo()` from three angles, then `critique(project, aesthetic={...}, reads_as=...)`,
   scored honestly from the photos. Fix the lowest item with `edit_design()` and critique again, at least two passes
   for a "make it beautiful" request. The gate is a mean of 4 with nothing under 3.

The method, step by step (design language, proportion system, continuity, radius hierarchy, surface breaks and
shadow gaps, detail rhythm, material and colour, then look, score, fix): `references/aesthetics.md`, the same text as
`design_guide(topic="aesthetics")`.

The refinement engine proposes, it does not decide: `refine_design(action="propose")` offers fillet tiers, an edge
break, a parting line, grip, materials and contrast, each kept only when the checks pass and interface faces are
unchanged, each drawn. You hold the design language: apply only what belongs to it (`action="apply"`), in the style
you name (`style=`); without one there is no house look.

Never improve looks by shrinking a required clearance or thinning a load-bearing root. Stop when the requirements are
met and no visible or manufacturing defect remains; do not iterate on cosmetics forever. A critique score is
heuristic evidence, not a verdict: ask the person for a photo of the first real one under ordinary light.
