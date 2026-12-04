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
  9. Every create and edit returns a six-view sheet and a section: LOOK at them. Most mistakes are visible before
     any check. render(view=...) is for another angle or a candidate.
 10. Fit: if something must slide in/onto the part, declare `fit`, derive the cavity and measure() it.

 11. Designing around an existing part (a board, a device, a motor): import its STEP or STL with
     import_reference(project, path) (or create_design(..., references=[path])). In build(),
     self.reference("pi5.step") returns it as a build123d shape in the file's own coordinates; cut its bounding box
     or a few chosen features, not the whole file. Its dimensions are "computed" from the file, not "measured".
 12. A mesh-only design can be written in OpenSCAD: create_design(..., language="openscad") (design_guide(topic=
     "openscad")). Prefer Python when the part needs STEP, feature-level edits or a fit interface.

FEATUREDESIGN DETAILS (the quick start, core, has the loop)
  setup(self, v) returns a dict every feature reads as self.ctx["key"]: a feature rebuilds only when an entry it
  reads changes value. Several parts: start from a one-solid skeleton; each part is a feature that says how many
  parts it adds, @feature("Lenses", parts=2), returning craft.parts(**craft.named_parts(body), lens_l=a, lens_r=b).
  When the first feature says parts=, solids is the sum of parts= of the features that are not suppressed. A slow
  feature gets @feature(..., budget=seconds); one that hangs is stopped and left out, the features before it kept.
  A feature that only moves parts (a print layout) is its own last feature. Preflight warns ("lump") on a label
  that joins operations; edit_design(ops=[{"op": "split", "feature": ...}]) splits one, checked to build the
  same solid. A design written as a plain Recipe is edited the same way: its build() is lifted into one method per
  Stage (kept only when the kernel finds the same volume, faces and bounding box), and those are its feature ids.
  A feature made by hand (add_feature kinds extrude, cut, revolve, fillet, chamfer, hole, draft, sweep, loft,
  mirror, split...) is changed after it was made with redefine_feature(project, feature, change={...}); a part is
  placed with place_part(project, part, move=, rotate=, joint=). checkout_revision undoes any revision.

STAGED DESIGN (optional, for a mechanism, a styled form or several parts)
  design_brief (its audit first: settle it), plan_design (every feature with how it is built and its risks; it
  checks the helpers you name exist), create_design(plan=<brief id>) with the skeleton, then one edit_design insert
  per planned feature, then critique(project). Code is never refused for its words: a complex source is built and
  comes back with staged_advice. verify(project) before you say it is done.

WHEN IT FAILS
  A failed build comes back diagnosed (the operation, the feature, the line, the likely cause and ranked fixes):
  apply the first fix, do not guess. A refusal names the input it could not use: change that input, never send the
  same call again. The robust helpers (craft.safe_union, safe_cut, safe_loft, safe_fillet, safe_shell), solid counts
  per stage, heavy designs and refinement: design_guide(topic="robust"); the retry ladder: topic="recovery".
