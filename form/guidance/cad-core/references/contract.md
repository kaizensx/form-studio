SKELETON FIRST, ONE VALIDATED FEATURE AT A TIME (do this for every design that is more than a block)
  1. Write the design as a FeatureDesign: one @feature method per feature, in build order. The first one returns the
     skeleton (the main body only); each later one takes the body so far and returns the body after it. Declare
     every Param up front: one that names a feature not written yet waits for it (changing params later changes
     the shared code and rebuilds every feature).
  2. create_design with the skeleton feature only. It is on screen in seconds. render / look at the sheet before
     you commit to more.
  3. Add one feature per call, always the same way: edit_design(project, ops=[{"op": "insert", "feature": "bore",
     "code": "def bore(self, v, body): ...", "label": "Bore"}]). Only that feature is built; the ones before it load
     from their checkpoints. Fix one with edit_design(project, ops=[{"op": "replace", "feature": "bore", "code":
     ...}]) (EDIT, DO NOT RESEND below). add_feature(kind="code") and update_design(feature=) are the same op.
     Look after every feature that changes the silhouette.
  4. A feature that fails comes back with its diagnosis and the body unchanged. Retry it at most 2 times (apply the
     diagnosis' first fix, then a simpler construction). Still failing: defer it, go on with the next feature, and
     list every deferred feature in your final message. Never let one feature block the design.
  5. A risky single feature (a loft, a band on a skin, a texture, a tight boolean) with two or three plausible
     constructions: build_candidates(project=..., candidates=[{label, feature, code}, ...]). The versions share
     the checkpoint of the features before it and are built in parallel; the best is kept.
  6. design_brief gives the route (prismatic, revolve, skin+features, mechanism) and plan_design returns these
     steps in order with their risk and fallback; plan helpers must exist (unknown names are refused).
  7. ONE FEATURE PER INDEPENDENT OPERATION. A feature is what the person clicks, changes, suppresses or deletes:
     one part (or one pattern of copies of it), one cut, one fillet set, one layout. Never "Lid and pins", "Thumb
     scoop and lanyard slot", "Three plates and pins": write "Lid", "Pins", "Thumb scoop", "Lanyard slot", each
     its own method, with parts=N on the ones that add parts. A feature that only moves parts (a print layout)
     is its own last feature: it lights nothing on the stage and its parts keep the faces of the features that
     made them. Preflight warns ("lump") on a label that joins operations and on a method whose new parts share
     no geometry; edit_design(ops=[{"op": "split", "feature": ...}]) splits one, checked to build the same solid.
     Every number you write in a feature becomes a parameter on its own (create and update lift it, named after
     the feature, the call and the argument): write plain numbers, do not invent parameters for every one.

  from build123d import Box, Cylinder, Pos
  from form.featureprog import FeatureDesign, feature
  from form.recipes.base import Param

  class Design(FeatureDesign):
      title, summary = "Bracket", "A plate with a bore."
      params = [Param("w", "Width", 60, 20, 200, 1, "mm", "form", "plate"),
                Param("bore_d", "Bore", 8, 3, 20, 0.5, "mm", "interface", "bore")]

      @feature("Plate")                                # the skeleton: create_design with only this one
      def plate(self, v, body):
          return Box(v["w"], 40, 6)

      @feature("Bore", role="interface")              # then edit_design(ops=[{"op": "insert", "feature": "bore", ...}])
      def bore(self, v, body):
          return body - Cylinder(v["bore_d"] / 2, 20)
  (example_source_features has the complete file with fillets and slots; setup(self, v) returns a dict every
  feature reads as self.ctx["key"]: a feature rebuilds only when an entry it reads changes value, so an edit to
  setup() does not rebuild the features before the first one that reads a changed entry.) Several parts: start from
  a one-solid skeleton; each part is a feature that says how many parts it adds, @feature("Lenses", parts=2),
  returning craft.parts(**craft.named_parts(body), lens_l=a, lens_r=b). When a feature says parts=, solids is the
  sum of parts= of the features that are not suppressed (a skeleton without parts= is one body): never keep
  solids = N in step by hand, not even when you suppress, restore or move a feature. Declare a
  larger solids only for parts not written yet; every revision is saved while parts are still to come. A slow feature gets
  @feature(..., budget=seconds); one that hangs is stopped and left out, and the features before it are kept.

EDIT, DO NOT RESEND (every change after the first build)
  Read the source once: get_design_source(project) returns it in canonical form, one method per feature, with the
  feature ids (feature="bore" returns that one method and the values it reads). Then name what changes:
    edit_design(project, expect_head=N, ops=[
      {"op": "replace", "feature": "bore", "code": "def bore(self, v, body): ..."},       # one feature
      {"op": "replace", "def": "constraints", "code": "def constraints(self, v): ..."},   # a helper or method
      {"op": "replace", "find": "amount=L", "with": "amount=-L"},                         # text found once
      {"op": "insert", "def": "ring", "code": "_CACHE = {}\n\ndef ring(r): ..."},          # helpers, one or several
      {"op": "insert", "feature": "ribs", "code": "...", "after": "plate", "label": "Ribs", "role": "structure"},
      {"op": "insert", "param": {"key": "rib_t", "label": "Rib", "default": 2, "min": 1, "max": 4}},
      {"op": "delete", "feature": "ribs"},
      {"op": "set_param", "param": "wall", "value": 2.4}])            # with default/min/max: the declaration too
  A feature made by hand (add_feature kinds extrude, cut, revolve, fillet, chamfer, hole, draft, sweep, loft,
  mirror, split...) is changed after it was made with redefine_feature(project, feature, change={...}): its end
  condition, the edges or faces it was picked on (edges_at, faces_at, path_at, section_faces, plane_at), a hole's
  standard and size in place. A part is placed with place_part(project, part, move=, rotate=, joint=). Each is one
  revision; preview=True on redefine_feature saves nothing; checkout_revision undoes.
  One call is one build and one revision. Only the changed feature and the ones after it are built; the rest load
  from their checkpoints. The result lists what was built, not the file. A small fix inside a long feature is a
  find/with; a rewritten feature is a replace by name. A find is matched as written, else with indentation and
  spacing ignored and each number as itself or as the parameter it was lifted into, so text you wrote before the
  lift still finds; "lifted" in every create/update/edit result says what each number now reads ({from, to, line}).
  Not found: the error shows the nearest lines as a diff (+ is the source): copy those. An op that cannot be
  applied comes back in "failed" while the others are applied: send only that one again. update_design(source=...) is for a different design, not for
  a change. A design written as a plain Recipe is edited the same way: its build() is lifted into one method per
  Stage (kept only when the kernel finds the same volume, faces and bounding box), and those are its feature ids.

THE CONTRACT AND THE PROOF SHEET (done is not correct)
  A valid solid says nothing about whether the four holes are there. design_brief turns the brief into a contract:
  assertions the kernel checks ("4 x Ø5.2 on a 60 mm bolt circle", "2.4 mm wall", "80 x 60 x 20 mm"), and an audit
  of missing, conflicting or impossible numbers to settle with the person before any code. A feature promises its
  share: @feature("Bolt holes", role="interface", expects=[contract.bolt_circle(4, 5.2, 60)]) (from form import
  contract) fails that feature with measured against wanted. get_project and every commit return the proof sheet:
  PASS, FAIL or UNPROVEN per requirement. UNPROVEN is not a pass; claim only the PASS rows. The whole of it:
  design_guide(topic="brief").

PREFLIGHT (before the kernel, all at once)
  create_design, update_design and edit_design first check the source without building anything and return every
  problem together: a constraint its own values violate; a name, keyword or enum member build123d, form.craft,
  form.parts or form.patterns do not have (with the closest real ones); a v["key"] that is not a Param; a Polygon
  whose points wind clockwise and is extruded with a positive amount (it goes to -Z: list points counter-clockwise);
  a bolt and its threaded hole that share too little flank (give both the same nominal major_d and set the play
  with clearance=, never both); a thread the contract asks for that nothing makes (a plain bore holds no bolt);
  Warnings: edges()[3] (select
  what a feature made instead: craft.made_by(after, before) for its edges, "faces" for its faces, or filter_by /
  sort_by / group_by), a fillet of every edge placed before a pattern (finish last), and a label that joins
  operations (said once, when it first appears). Errors refuse the call; fix them all in one go. A correct design
  never needs preflight="warn": use it only when a finding is wrong about the design (it is logged for review).

A Form Studio design is one Python file that defines one subclass of Recipe. Form Studio imports it, builds it in the
CAD kernel (build123d on OpenCascade), attributes every face to a feature, and runs the full pipeline:
renders, checks, exports (STEP, STL, OBJ, GLB and a 3MF), revisions, optimizer, animation, release.

CONTRACT
  from build123d import *                      # algebra API only: Box, Cylinder, Pos, Rot, Plane, fillet, ...
  from form.recipes.base import Feature, Param, Recipe, RecipeError, Stage

  class Design(Recipe):
      title, summary = "...", "..."
      solids = 1                               # separate bodies in the result (2 for case + lid)
      params = [Param(key, label, default, min, max, step, unit, group, feature, doc, provenance), ...]
                                               # provenance of the default: "assumed" (yours), "specified" (a
                                               # datasheet or standard named in doc), "measured" only from the person
      features = [Feature(id, label, role), ...]          # role: structure | interface | access | finish
      fit = None or {"cavity": derived_key, "mating": param_key, "clearance": param_key,
                     "label": "...", "per_side": True, "window": [min_gap, max_gap]}
      def constraints(self, v): return [RecipeError(msg, feature, hint, [param keys]), ...]
      def build(self, v): return [Stage(feature_id, whole_solid_after_this_feature), ...]
      def derived(self, v): return [{"key", "label", "value", "unit", "feature", "formula", "interface": bool}]
      def measure(self, v, faces_by_feature): return [{"key", "label", "intended", "modelled"}]   # read back off the solid
      def statics(self, v, volume_mm3, com): return {"some_metric": x, "checks": [{...}]}          # optional models
      def test_piece(self, v, shape): return (small_solid, {"label", "doc", "height"})              # optional
      def assembly(self, v): return Assembly(parts=[Part(...)], joints=[hinge(...)], hardware=[Hardware(...)])  # optional

RULES
  1. Units: mm, degrees, grams. Every Param has a unit and a range. Integers use step=1 and unit "".
  2. group: "brief" = facts about the world (measure them; record provenance), "interface" = how parts
     meet (clearances), "form" = free design choices, "process" = printing assumptions.
  3. Use the build123d ALGEBRA API (Box(...), a + b, a - b, Pos(...) * shape). Do NOT use BuildPart/with-blocks:
     objects created inside an active builder silently join the part.
  4. Each Stage holds the WHOLE solid after that feature. Order matters: a face belongs to the last stage
     that created its surface. Give each feature its own stage so renders and impact can name it.
  5. Model each part in the coordinates it is used in (base on z = 0 where it has one). Put multiple parts side
     by side with a gap and set solids = N, or declare an assembly() so they are shown in place.
  6. Design for how it will be made when the person says (CNC, moulding, casting, sheet metal: the checks name the
     smallest feature that process holds). Otherwise favour proportion and finish: real fillets and chamfers,
     consistent wall thickness, no knife edges.
  6a. Decorative finishes go LAST and only on walls with margin. Flutes, grooves, knurls, grip textures, parting
     lines, recessed panels, edge chamfers over many small edges: build them after every structural feature, as
     their own feature with role="finish", and only where the wall under them is at least the print minimum
     (1.2 mm on a 0.4 nozzle: max(2 line widths, 3 nozzle widths)) PLUS the cut depth. A finish that would leave
     less is left out of the build with the measured wall and where; craft.finish_cut(body, cuts, depth) makes each
     cut only as deep as the wall behind it allows. Never chamfer or fillet across a texture's edges: soften the
     ends first, then cut the texture, or the export slows to a crawl and the mesh comes out open.
  6b. A hollow structural shell (a corbel, a box section, a hollow arm) keeps at least its stated wall
     everywhere. An inner cavity is an OFFSET of the outer surface (offset_2d / craft.shell / the same ellipse with
     both semi-axes reduced by t about the SAME centre), never a second shape placed by eye: two ellipses with
     different centres or ratios leave a wall that thins to a third of t partway round the curve. Measure it
     (analyze map="thickness") before adding anything to it. A structural wall under 3 nozzle widths FAILS the
     Thinnest-wall check; it is not a warning to explain away.
  7. Dimensions from datasheets or drawings (open them with read_document): put them in params with
     provenance="specified" and the source in doc ("Raspberry Pi 5 mechanical drawing"). Values the user
     measured: provenance="measured". Your own estimates stay "assumed". Say in your reply which you could not confirm.
  8. constraints() must catch every combination that would build something useless or invalid, naming the
     feature, the parameters, and a fix.
  9. After every create/update: render(view="sheet") and LOOK. Most mistakes are visible before any check.
 10. Fit: if something must slide in/onto the part, declare `fit`, derive the cavity and measure() it.

 11. Designing around an existing part (a board, a device, a motor): import its STEP or STL with
     import_reference(project, path) (or create_design(..., references=[path])). In build(),
     self.reference("pi5.step") returns it as a build123d shape in the file's own coordinates; cut its bounding box
     or a few chosen features, not the whole file. Its dimensions are "computed" from the file, not "measured".
 12. A mesh-only design can be written in OpenSCAD: create_design(..., language="openscad") (design_guide(topic=
     "openscad")). Prefer Python when the part needs STEP, feature-level edits or a fit interface.

MORE TOPICS (read the one the design needs; each is a design_guide topic)
  sketch      add_feature(kind="extrude" | "cut" | "revolve", sketch=...): the exact sketch schema and worked
              examples (a revolve's half section, a cut, holes). Sketch features export as native sketch features.
  hardware    form.parts: screws, inserts, nuts, bearings, threads, gears, bolted joints (never guess their sizes)
  assemblies  assembly(): parts, joints, kinematic chains, couplings, closed loops, mates, hardware and access
  marks       text and marks (form.marks) and vent, perforation, slot, knurl and rib patterns (form.patterns)
  robust      a build that fails or looks wrong: the robust helpers, solid counts, heavy designs, refinement
  openscad    a design written in OpenSCAD
  index       every other guide with when to read it (concepts, brief, recovery, verify, tolerances, ...)

FREECAD FILES (.FCStd)
  Before you finish any FreeCAD PartDesign file (one your own FreeCAD script wrote, or freecad_partdesign's export),
  run inspect_fcstd(path, dimensions=[{"name": ..., "value": ...}, ...]) with the dimensions of the brief (CLI:
  form fcstd lint part.FCStd --dims '[...]'). Fix every error it reports the native way it names (one Body; one
  solid backed by the Tip; sketches with Pad, Pocket, Revolution, Groove, Hole and patterns instead of a baked
  Part::Feature, a Part primitive or a second Body), and every feature that "changed nothing" (a Pocket cutting air
  or pointing the wrong way). A dimension "not carried" is a value the model lacks: compare it with the nearest
  candidates; "solid only" means no sketch or feature holds it, so constrain it in a sketch where it is a design
  value. Run it again after each fix.
  A file with scripted objects (FeaturePython, Python proxies, a type from a module that is not FreeCAD's own) is
  refused before FreeCAD opens it, since opening it runs their code. Pass allow_python=True (CLI --allow-python) only for a file the person says they trust.
  freecad_partdesign is strict by default: a step with no native form, or a design of several solids, is refused,
  and nothing is written or replaced. Rebuild each refused step with the construction it names (refused[].use), or
  make the design one solid. strict=False (CLI --not-strict) writes such steps as frozen solids: a file to look at,
  not native PartDesign. Say so when you hand it over.
  An export of a large design (an assembly of many parts) takes minutes. Send quick calls first (backup,
  export_project): an agent's changing calls run one at a time, so a call sent after it waits for it.

WORKFLOW
  design_guide -> write source -> create_design -> render -> get_project (checks, the proof sheet, slice)
  -> fix with edit_design (ops, not the file) -> request_release. Parameter-only changes: preview_change /
  commit_change, as for any project.

  Anything complex (a mechanism, an organic or styled form, a texture, several parts) is staged: create_design
  asks for the brief and plan below, unless the request is already a full specification (its dimensions given, or
  one solid whose only complexity is a mechanism word in its name); then it builds and says staged_advice.
  One conversation has one design in front: a second create_design says its relation to it
  (replaces: a new revision of it; part_of: one more part; alternative: a separate design in its family; new).
  A new idea goes to a concept board first (design_guide(topic="concepts")): the picked concept becomes the
  conversation's design and the others stay as its alternatives.
    1. design_brief: requirements, key dimensions with their source, constraints, style, and the unknowns (list
       them; never guess a dimension that changes fit, load or safety: ask_user / ask_measurement). It returns
       the contract and its audit (THE CONTRACT AND THE PROOF SHEET above): settle the audit before coding.
    2. design_guide(topic=...) for the topics the brief needs, and design_examples(query) for a close exemplar.
       Read the exemplar's source: it shows the construction a top designer would use.
    3. plan_design: every feature with HOW it is built (which form.craft helper, which sections), the parts, key
       dimensions, mechanisms with their clearances, textures with their tier, and the risks.
    4. create_design(..., plan=<brief id>) with the skeleton feature only: it returns a six-view sheet and a
       section. LOOK at both. Then the plan's steps one edit_design insert op at a time (SKELETON FIRST above).
    5. critique(project): close-ups per feature, metrics, a checklist. Fix with edit_design, critique again.
       A briefed design cannot be released until its head revision has a critique pass.
  The helper library for all of this is form.craft (topics surfacing, mechanisms, organic, texture).
  Every other guide, with when to read it: design_guide(topic="index"). The ones for a moment: concepts (a new
  idea), brief (requirements the kernel checks), recovery (a build that failed), verify (before you say done).

WHEN IT FAILS
  A failed build comes back diagnosed (the operation, the feature, the line, the likely cause and ranked fixes):
  apply the first fix, do not guess. A refusal names the input it could not use: change that input, never send the
  same call again. The robust helpers (craft.safe_union, safe_cut, safe_loft, safe_fillet, safe_shell), solid counts
  per stage, heavy designs and refinement: design_guide(topic="robust"); the retry ladder: topic="recovery".
