QUICK START: design it yourself, as code (this page is all most designs need)

A Form Studio design is one Python file with one FeatureDesign class: one @feature method per feature, in build
order. Form Studio builds it in the CAD kernel (build123d on OpenCascade), names every face after its feature and
returns a six-view sheet and a section with every build. Recipes (create_project) are only for standard parts
(gridfinity, pegboard, hose adapters, test coupons): design everything else here.

  from build123d import Box, Cylinder, Pos               # the ALGEBRA API only: Box(...), a + b, a - b, Pos(...) * s
  from form.featureprog import FeatureDesign, feature    # never BuildPart / with-blocks
  from form.recipes.base import Param

  class Design(FeatureDesign):
      title, summary = "Bracket", "A plate with a bore."
      params = [Param("w", "Width", 60, 20, 200, 1, "mm", "form", "plate"),
                Param("bore_d", "Bore", 8, 3, 20, 0.5, "mm", "interface", "bore")]

      @feature("Plate")                                # the skeleton: the main body only
      def plate(self, v, body):
          return Box(v["w"], 40, 6)

      @feature("Bore", role="interface")              # each later feature: the body so far -> the body after it
      def bore(self, v, body):
          return body - Cylinder(v["bore_d"] / 2, 20)

Param(key, label, default, min, max, step, unit, group, feature, doc, provenance). group: "brief" (facts about the
world), "interface" (how parts meet), "form" (free choices), "process" (how it is made). provenance: "assumed" for
your own numbers, "specified" for a datasheet or standard (name it in doc), "measured" only for a number the person
measured. Plain numbers written in a feature become parameters on their own (lift): do not declare one per number.

THE LOOP
  1. create_design with the skeleton (one feature, or a few simple ones). Look at the sheet and section it returns.
  2. Add one feature per call: edit_design(project, expect_head=N, ops=[{"op": "insert", "feature": "ribs",
     "code": "def ribs(self, v, body): ...", "after": "plate", "label": "Ribs"}]). Only that feature builds; the
     ones before it load from their checkpoints.
  3. Change one with edit_design ops: {"op": "replace", "feature": "bore", "code": ...} (a whole feature),
     {"op": "replace", "find": "exact text", "with": "new"} (a small fix), {"op": "set_param", "param": "w",
     "value": 70}, {"op": "delete", "feature": ...}, {"op": "insert", "def": "ring", "code": ...} (helpers, one or
     several). A find matches with indentation and spacing ignored and each number as itself or as the parameter it
     was lifted into ("lifted" in every result says which); not found, the error shows the nearest lines as a diff.
     An op that cannot be applied comes back in "failed" while the others land: send only that one again. Values
     only: preview_change, then commit_change. Never resend the file; update_design(source=) is for a different
     design.
  4. A feature that fails comes back diagnosed (the line, the cause, ranked fixes) with the body unchanged: apply
     the first fix. Two retries, then defer it, go on, and name it in your reply. design_guide(topic="recovery").
  5. A risky feature with two or three plausible constructions (a loft or a sweep): build_candidates once.
  6. verify(project) before you say it is done: done must be true, or say each open item.

ONE FEATURE PER OPERATION
  A feature is what the person clicks, changes, suppresses or deletes: one part, one cut, one fillet set, one
  pattern. Never "Lid and pins": write "Lid" and "Pins". Several parts: a feature that adds parts says so,
  @feature("Lenses", parts=2), returning craft.parts(**craft.named_parts(body), lens_l=a, lens_r=b). solids is the
  sum of the parts= of the features not suppressed (a skeleton without parts= is one body): never keep solids = N
  by hand, not even when you suppress, restore or move a feature.

BUILD ROBUSTLY (form.craft)
  craft.safe_union, safe_cut, safe_loft, safe_fillet, safe_chamfer, safe_shell retry the way the kernel needs and
  note what they gave up. Fillets and finishes last, on walls with margin; never shrink an interface to make a
  boolean work. A hollow wall is an offset of the outer surface (craft.shell), not a second shape placed by eye.

A COMPLETE PRODUCT, NOT A SHAPE (verify lists what is missing as open: completeness)
  The part a helper or a recipe gives you is where the design starts. Before you call it done, it has what the
  thing needs to work in a hand, on a desk, against its mating part:
    * parts that rest on each other: a joint at the parting line (craft.lip_joint, craft.shell_lip) and what holds
      it (screws in bosses, craft.cantilever_snap, magnets); never a flat butt joint
    * a part that goes over, onto or around something: its size plus a clearance (craft.clearance("slide",
      process, material)), and what keeps it there (a screw, a wedge, a pad, a snap)
    * a knob, dial, handle or cap: a grip (flutes, lobes, a knurl, wings), a pointer or skirt where it helps
    * edges a hand touches rounded; fillets at the roots of bosses, ribs and hooks
  An engineer adds these without being asked; so do you.

WHAT THE PERSON SAID IS A CONTRACT
  Numbers in the request: design_brief first. It reads them ("4 x Ø5.2 on a 60 mm bolt circle", "2.4 mm wall",
  "80 x 60 x 20 mm"; a bearing's or a board's size stays context) and returns its audit at the top: settle
  audit.settle_first with the person before code. create_design(plan=<brief id>) then measures each requirement:
  the proof sheet, PASS, FAIL or UNPROVEN. UNPROVEN is not a pass. A feature can promise its share:
  @feature("Bolt holes", expects=[contract.bolt_circle(4, 5.2, 60)]) (from form import contract).

PREFLIGHT
  Every build checks the source first, without the kernel, and returns every problem at once: an unknown name or
  keyword (with the closest real ones), a v["key"] that is not a Param, a constraint its own values violate, a
  clockwise Polygon extruded upward. Fix them all in one go. A correct design never needs preflight="warn": use it
  only when a finding is wrong about the design (it is logged for review).

MORE, WHEN YOU NEED IT (each a design_guide topic)
  contract    the full Recipe contract and rules (constraints, derived, measure, fit, assembly, references)
  sketch      add_feature(kind="extrude" | "cut" | "revolve", sketch=...) and its schema
  hardware    form.parts: screws, inserts, nuts, bearings, threads, gears (never guess their sizes)
  assemblies  assembly(): parts, joints, mates      robust   heavy designs, solid counts, refinement
  marks       text and patterns                     openscad a design written in OpenSCAD
  large       many parts: copies made once, one part exported, timeouts
  freecad     FreeCAD PartDesign files              index    every other guide, with when to read it
