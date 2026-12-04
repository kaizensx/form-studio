When a build fails or looks wrong, heavy designs, and refinement (design_guide(topic="robust")).
The retry ladder is design_guide(topic="recovery"); the core contract is design_guide(topic="core").

WHEN IT FAILS OR LOOKS WRONG
  * A failed build comes back diagnosed: the operation (fillet, loft, fuse, cut, shell...), the feature, the line,
    the likely cause read from the shapes on that line (an invalid operand, parts 0.01 mm apart, sections with 6 and
    14 edges, a fillet wider than the shortest edge) and ranked fixes. Apply the first fix; do not guess.
  * Write risky operations with the robust helpers; each retries the way OCCT needs and notes what it gave up:
      craft.safe_union(a, b, ...) / craft.safe_cut(body, tool) / craft.fuse / craft.cut   one boolean engine: the plain
                                       boolean first, verified; on failure it measures overlap, gap and shared faces,
                                       names the cause (coincident faces, grazing tool, invalid operand, parts that
                                       touch) and tries only that cause's repairs; the error carries the numbers.
                                       Separate parts are never fused: use craft.parts(name=solid, ...)
      craft.safe_loft(sections)        smooth, re-seamed and resampled sections (craft.reseam), ruled, pairwise
      craft.safe_fillet / craft.safe_chamfer   smaller sizes, then edge by edge
      craft.safe_shell(solid, t, openings)     arc, intersection offset, then thinner walls
      craft.repair(shape), craft.inspect(shape)   ShapeFix + face merge; validity, faults, shortest edge
  * Two or three plausible constructions for a risky step: write them all and call build_candidates once. They build
    in parallel (one kernel worker each), are scored (builds, brief targets, quality, robustness, editability over
    each parameter's range); nothing is kept until you choose (keep=<label>); failures carry their diagnosis.
  * design_examples(technique="...") returns just the block of an exemplar that does one thing well.
  * "The result is N solid(s); this design declares M. Solids per stage: ..." Read the per-stage counts: the step
    where the count jumps is the one that split a body (a slit that runs out of material) or fused two parts (they
    touch: leave 0.3 mm). "The X step left no solid": a boolean failed there; overlap by 0.2 mm, keep it off a loft
    seam, or simplify the shape.
  * get_project's craft_fallbacks lists every helper that could not do what you asked (a fillet built smaller or edge
    by edge, a loft in runs) and every stage that is not a valid solid. Fix them or say so; never hide them.
  * Check a risky boolean yourself while you write: (a - b).is_valid. A smooth loft through sections that are close
    together AND shifted sideways can fold over itself; its booleans then come back invalid and larger, not smaller.
  * Heavy designs (a helmet, 15 gears, a 250-part assembly) take minutes to export and check. No call waits for that:
    after a change the result's "pipeline" says "running" with a job and an estimate, and the exports and checks start
    once you stop changing the design for a moment (the next change replaces them). Keep working; call
    get_job(project, job) or run_pipeline(project) when you need the files or the checks. A proof of the brief that
    does not fit its time limit is measured in the background ("pending"), and one too large to prove on this
    computer says "not measured: too large to prove within N s": report it as UNPROVEN, never as a pass.
  * A timeout says the real elapsed time, the limit (sized from the design's solids and faces and what such work took
    on this computer) and any time queued for a kernel worker. A second timeout of the same work is a sign to split
    the work (fewer solids per feature, a coarser STL), not to call it again.
  * Through form tool (the CLI), pictures come back as file paths under "images": open them, they are the sheet,
    the section and the close-ups.

AFTER THE BUILD: REFINEMENT (when you ask for it)
  * Nothing is added to a design behind your back. refine_design(action="propose") tries each refine operator alone
    on the head (named refine features, role="refine": fillet tiers, an edge break, a parting line, a draft, a grip
    texture, a recessed panel, button pads, ribs; materials and contrast) and returns the ones that pass every gate:
    the checks do not get worse, the faces of fit, access, mechanism and interface features are unchanged, the walls
    hold and the brief's requirements still pass. Each comes with the code it adds, the measured change and a
    picture; the head does not move. refine_design(action="apply", names=[...]) lands exactly the ones you pick as
    one revision "Refined: N changes"; action="undo" (feature=...) takes one out again.
  * The measures are heuristics: a proposal that lowers a score is not better by itself. Apply what serves the
    design and its brief; leave the rest. style= works in a named style; without one there is no house look.
  * A plain Recipe can be refined too: its build() becomes the skeleton feature of a FeatureDesign and the refine
    features follow it.
  * Automatic refinement (a background revision after every build) runs only when the person turns it on in
    Settings › General › Designing, or refine_design(action="on") for one design. It is stricter: features without a
    role stay frozen, it never adds parts or paint, and the brief's requirements must still pass. refine = False on
    the design class stops it for that design. Game assets also need Settings › General › Refine game assets
    ([refine] game = true) or action="on".
