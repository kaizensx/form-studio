FAILURE RECOVERY: read the diagnosis, change one thing, build once

WHAT CAME BACK (find your case first)
  You got                                               It means                           Go to
  a refusal before any build, several problems listed    preflight: nothing was built       PREFLIGHT
  "Feature X did not build: The fillet on line N ..."    a kernel failure, no revision made THE LADDER
  a revision whose changed list has status "skipped"     that feature is not in the solid   SKIPPED AND PARTIAL
  partial: {...} and a blocked release gate              saved with the feature left out    SKIPPED AND PARTIAL
  craft_fallbacks in get_project                         a safe helper built less than      FALLBACKS
                                                         you asked for
  "The result is N solid(s); this design declares M"     a body split, or two parts fused   SOLID COUNT
  verdict FAIL, blocking [...]                           a check or a proof row fails       CHECKS THAT FAIL
  "This is a complex design; brief and plan it"          the staged gate, not a failure     design_brief, plan_design
  "... has no plan yet", "must declare parts"            the plan is missing something      plan_design with what it names
  the same refusal twice                                 you repeated the call              read its hint; change the call
  "expect_head" refused                                  the head moved: the person edited  get_project and get_design_source
                                                         in the app, or ran a call again    again; then write
  a note: "the person ran these calls again"             a call of yours was repeated from  read the design again before
                                                         Form Studio with the same arguments relying on what you saw

THE LADDER (one rung per call; at most two retries per feature, then defer)
  1. The diagnosis' first fix, as one edit_design op. Or repair_feature(project, feature): it diagnoses, tries the
     known rewrites for that cause in order (each built by the kernel) and returns the first that builds as an
     edit_design op, with every one it tried. apply=True keeps it. It never deletes a feature.
     It needs the feature in the design: for one that never got in, send it once with partial=True (it is saved
     left out), then repair_feature(project, feature).
  2. A simpler construction of the same feature (the table below, column "Then").
  3. Two or three constructions at once: build_candidates(project=..., candidates=[{label, feature, code}, ...]).
     They share the checkpoints before the feature, build in parallel and the best is kept; failures carry their
     diagnosis.
  4. Defer. Leave the feature out, continue with the next, and list it as deferred in the reply with its diagnosis
     in one line. One feature never blocks the design.

BY OPERATION (cause as the kernel reports it; the first fix first)
  Operation   Usual cause                                   First fix                           Then
  fillet      radius at least half the shortest edge or     radius under half that edge;        fillet before the cuts that
              face beside it; a seam or tangent edge in     craft.safe_fillet(shape, edges, r)   make short edges; one edge loop
              the set; a corner it cannot close                                                 at a time; round the profile
                                                                                                or the section instead
  chamfer     longer than a neighbouring face               shorter; craft.safe_chamfer         fewer edges at once
  cut         the tool ends exactly on a face, is tangent   push the tool 0.2 mm past the       move it off a loft seam; round
              to one, or runs along a loft seam             face; craft.safe_cut(body, tool)    the cutter, not the cavity
  fuse        the parts only touch, share a coincident      overlap by 0.2 mm with its own      craft.inspect each operand;
              face, or do not reach                         surface; craft.safe_union(a, b)     separate parts go in craft.parts
  loft        sections with different point counts or       same count and seam on every        fewer sections; ruled between
              seams; sections crossing or in one plane      section; craft.safe_loft(sections)  neighbours; craft.checked_body
  sweep       the path bends tighter than the profile's     a larger bend radius;               craft.safe_sweep; sections
              half-width                                    craft.plane_on_path for the start   along the path with a fixed x_dir
  shell       wall thicker than the smallest inside         a thinner wall, or round tight      craft.section_shell or
              radius: the offset folds                      corners first; craft.safe_shell     craft.inset_body for a lofted body
  revolve     the profile crosses the axis or itself        keep r >= 0; craft.revolve_profile  close the profile explicitly
  extrude     the profile is not a closed face              close the wire; non-zero amount     draw it on one plane
  A Python error (NameError, KeyError on v["..."], an empty selection indexed) is a code mistake: fix the name, make
  every v["key"] a Param, select with filter_by / sort_by / craft.made_by(after, before) instead of edges()[3].

A REAL ONE, START TO END (a flange 8 mm thick; the rim round asked for 6 mm)
  edit_design(project, ops=[{"op": "insert", "feature": "rim", "label": "Rim round", "role": "finish",
      "code": "def rim(self, v, body):\n    from build123d import fillet\n    return fillet(body.edges(), 6)"}])
  -> Feature rim did not build: The fillet on line 36 (Rim round) could not be built: the fillet size 6 mm is at
     least half the shortest edge on body (8 mm). Hint: Use a fillet size under 4 mm here, or fillet before the
     step that made the 8 mm edge. ... Robust helper: craft.safe_fillet(shape, edges, radius)
  No revision was made. Rung 1, either way:
    a. the first fix yourself: the same op with craft.safe_fillet(body, <the rim edges>, 6); or
    b. the same call with partial=True (saved with rim skipped), then repair_feature(project, feature="rim")
       -> fixed: true, strategy "safe_fillet", op {"op": "replace", "feature": "rim", "code": "... return
          craft.safe_fillet(body, body.edges(), v[\"rim_fillet_radius\"])"}; repair_feature(apply=True) keeps it.
  Then get_project -> craft_fallbacks: "safe_fillet: 6 mm did not fit; used 3 mm". The design builds, and the rim
  is 3 mm, not 6. Say so, or make the part thicker: a fallback is never reported as what was asked for.

PREFLIGHT (the source is checked before the kernel; errors refuse, and all come back together)
  a constraint its own default values violate            fix the default or the constraint
  a name or keyword build123d / form.craft does not have take the closest real name it offers
  v["key"] that is not a Param                           declare the Param, or use the right key
  a Polygon wound clockwise, extruded upward             list the points counter-clockwise
  a bolt and its threaded hole that barely engage        the same nominal major_d on both; play in clearance= only
  a thread the contract asks for that nothing makes      cut the thread (parts.thread) or change the requirement
  parts= adding up to more than solids                   say parts= on the first feature: solids follows
  Warnings (edges()[3], a fillet of every edge before a pattern, a label that joins two operations) do not block.
  Fix them when you touch that feature. preflight="warn" builds anyway: use it only to see a kernel diagnosis you
  need, never to ship.

SKIPPED AND PARTIAL
  * A feature whose expects is missed refuses the call like a feature that fails: nothing is saved, and the
    error names the feature with measured against wanted. With partial=True the revision is saved with it skipped:
    the proof row reads FAIL, changed shows {"feature": "holes", "status": "skipped"} and the part on screen lacks
    that feature. Repair the feature or restore the value at once.
  * partial=True on create, add or edit saves a revision with the failing feature left out and blocks the release:
    "r5 is a partial build: feature rim did not build and is left out." Use it to keep working, never to finish.
  * Features after a skipped one are built on the body without it. Look at the sheet before trusting them.

FALLBACKS (get_project -> craft_fallbacks)
  Every safe helper notes what it gave up: a fillet at 75, 50 or 25 % of the radius or edge by edge, a loft built
  ruled or in runs, a shell with a thinner wall, a finish cut left out because the wall under it was too thin.
  For each note: change the geometry so the request fits, or change the request to what fits, or tell the person
  what the solid has. A helper's own default can cause one too (craft.grip rounds its ends by 4 mm unless you pass
  end_r).

SOLID COUNT
  "Solids per stage: ..." Read the counts: the step where the number jumps is the one to fix.
  one more than declared    a cut ran out of material and split the body: shorten the slit or leave a web
  one fewer than declared   two parts touch and fused: leave 0.3 mm between printed parts, or return them with
                            craft.parts(name=solid, ...) and declare solids = N
  "left no solid"           a boolean returned nothing: overlap by 0.2 mm, keep it off a seam, simplify the tool

CHECKS THAT FAIL (verdict FAIL; blocking lists them)
  One valid solid            an operand was invalid: craft.inspect(shape) per stage, craft.repair as a last resort
  Export mesh is closed      open, non-manifold, flipped, duplicate or degenerate faces (the detail names which); a
                             texture's size is not one of them. A chamfer crossed fine edges: soften the ends first
  Thinnest wall / feature    measure it: analyze(map="thickness") gives the place; an inner cavity must be an
                             offset of the outer surface (craft.shell, offset_2d), never a second shape by eye
  Parts overlap assembled    a part is not where its mate is: check placement, declare the Mate for pairs that
                             touch by design
  a proof row                the feature it names (design_guide(topic="brief"), WHEN A ROW FAILS)
  While blocking is not empty the design is not done. Fix each, or say plainly which checks fail and what that
  means. Never delete a check, a requirement or a feature to get a clean report.

WHEN THE CONSTRUCTION ITSELF IS WRONG
  Three failures on one feature usually mean the approach is wrong, not the number.
  * design_examples(technique="...") returns the block of an exemplar that does that one thing.
  * Change the order: fillet before shelling, big radii before small, body fillets before pockets, finishes last.
  * Change the method: put the rounding in the section (a superellipse) so no fillet is left to fail; round the
    cutter before the cut; cut a flat land before a pocket on a dome.
  * Check a risky boolean while you write it: (a - b).is_valid.
  * Went backwards? checkout_revision(project, rev) makes the last good revision the head again.

WHAT TO SAY
  What was asked, what was built, what is deferred or fell back, in that order, with the numbers the tools
  returned. A deferred feature and a fallback are part of the result, not footnotes.
