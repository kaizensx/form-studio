BRIEF TO CONTRACT: say what must be true so the kernel can check it

FROM WORDS TO REQUIREMENTS
  The person says                    Write in requirements                         Source of the number
  "bolts to my motor"                the motor's pattern from its drawing:          specified (read_document; name the
                                     "4 x Ø3.4 on a 31 mm square" as assertions     drawing and page in dimensions)
  "fits my phone"                    the measured body with its case                measured (ask_measurement)
  "sturdy", "won't snap"             a load and a support, then a strength study     ask what it carries; never invent
  "about hand sized"                 a bbox with a wide tol                          assumed, and said so
  "a lid that stays on"              "two-part", the retention as a mechanism        the clearance is yours: assumed
  "nice", "premium"                  style=, not a requirement                       scored by critique, never asserted
  One requirement per line. A line holds one thing the kernel can measure, or one thing only a person can judge.

WHAT THE PARSER READS (goal, requirements and constraints are all read)
  "4 x Ø5.2 on a 60 mm bolt circle"   bolt_circle     "Ø30 bore"                   cylinder (of bore)
  "80 x 60 x 20 mm"                   bbox            "80 mm outside diameter"     cylinder (outer)
  "base / overall diameter 160 mm"    cylinder (outer, text "overall Ø160 mm")
  "2.4 mm wall"                       min_wall        "M6 thread"                  thread
  "two-part"                          part_count      "four M5 holes on a 100 x 60 mm pattern"  hole_rect
  Not read: a size with two numbers ("60 x 40 mm plate"), a thickness on its own ("8 mm thick"), counts in words
  ("three slots"), anything relative ("twice as wide"). Pass those as assertions.
  Every number that is read becomes an assertion, in the goal too: "bolts a Ø30 tube to a plate" in the goal adds a
  second Ø30 cylinder beside the bore. Keep the goal to what it is and does.

ASSERTION KINDS (assertions=[{...}]; each may carry tol in mm, axis, and feature = the id that must meet it)
  kind          fields                         measured as
  bbox          size [x, y, z]                 the bounding box of the solid
  volume        mm3, op (max | min | eq)       the solid's volume; give tol (the audit asks when it is missing)
  part_count    count                          separate solids
  face_count    count, of                      faces of a kind
  hole_count    count, d                       round holes of that diameter
  cylinder      d, of (any | boss | bore)      a cylindrical face of that diameter; with no such face, an outside
                                               diameter (outer, or of any | boss) is the round outer envelope about
                                               the part's axis: a knurled or fluted rim has no face at Ø but has that
                                               envelope (measured_text says "outer envelope")
  bolt_circle   count, hole_d, circle_d        holes of hole_d whose centres lie on circle_d
  pattern       count, pitch, hole_d           equally spaced holes in a row
  hole_rect     count, a, b, hole_d (optional) holes on an a x b rectangle: one at each corner, the rest on it or
                                               inside it; without hole_d, holes of any one diameter (a screw named,
                                               not its hole)
  min_wall      t                              the thinnest opposing-wall distance sampled (evidence: computed)
  thread        major, pitch                   a thread present on that diameter (evidence: heuristic)
  tol defaults to 0.1 mm and is then labelled "default tolerance (assumed)". State it when the function needs
  another: a clearance hole can take 0.2, a bearing seat cannot.

THE AUDIT (arithmetic on the stated numbers; nothing is measured)
  conflicting   two different values for the same thing; holes or a bore that leave less than the stated wall
  impossible    a zero or negative value; holes too big for their circle or overlapping on it; a bolt circle or a
                diameter larger than the stated box; a bore as large as the outside diameter or larger; two walls
                thicker than the box; a pitch that leaves no thread
  missing       a volume without a tolerance
  Example, refused: "4 x Ø5.2 on a 60 mm bolt circle" with "40 x 40 x 8 mm" returns
    Impossible: a Ø60 circle of Ø5.2 holes is 65.2 mm across; the largest size is 40 mm.
  Put audit.ask to the person as it is. Do not choose which number to keep.
  It checks the stated numbers against each other, not the design: read the numbers yourself as well.

WORKED EXAMPLE (built as written; 4 of 4 requirements proved)
  design_brief(name="Flange", purpose="model", goal="A round flange that joins a tube to a plate.",
      requirements=["4 x Ø5.2 on a 60 mm bolt circle", "Ø30 bore", "80 mm outside diameter"],
      assertions=[{"kind": "min_wall", "t": 3}],
      dimensions={"bolt_circle": {"value": 60, "unit": "mm", "source": "assumed"}})
    -> brief "b-…", contract.assertions: bolt_circle, cylinder Ø30 (bore), cylinder Ø80, min_wall 3; audit ok
  plan_design(brief="b-…", features=[{"id": "disc", "label": "Disc", "how": "Cylinder od x t"},
      {"id": "bore", "label": "Bore", "how": "Cylinder cut through"},
      {"id": "holes", "label": "Bolt holes", "how": "PolarLocations, four Cylinder cuts"}])
  create_design(name="Flange", plan="b-…", purpose="model", source=<the file below>)

```python
from build123d import Cylinder, PolarLocations
from form import contract
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title, summary = "Flange", "A round flange with a bore and four bolt holes."
    params = [Param("od", "Outside diameter", 80, 50, 160, 1, "mm", "form", "disc"),
              Param("t", "Thickness", 8, 4, 20, 0.5, "mm", "form", "disc"),
              Param("bore_d", "Bore", 30, 10, 60, 0.5, "mm", "interface", "bore"),
              Param("hole_d", "Bolt hole", 5.2, 3, 9, 0.1, "mm", "interface", "holes"),
              Param("pcd", "Bolt circle", 60, 40, 140, 1, "mm", "interface", "holes")]

    @feature("Disc")
    def disc(self, v, body):
        return Cylinder(v["od"] / 2, v["t"])

    @feature("Bore", role="interface", expects=[contract.cylinder(30, of="bore")])
    def bore(self, v, body):
        return body - Cylinder(v["bore_d"] / 2, v["t"] + 1)

    @feature("Bolt holes", role="interface", expects=[contract.bolt_circle(4, 5.2, 60)])
    def holes(self, v, body):
        for loc in PolarLocations(v["pcd"] / 2, 4):
            body = body - loc * Cylinder(v["hole_d"] / 2, v["t"] + 1)
        return body
```

  The proof sheet of that build:
    walls at least 3 mm                    7.4 mm thinnest of 10 samples   ±0.1   computed   PASS
    4 x Ø5.2 mm on a Ø60 mm bolt circle    4 x Ø5.2 on Ø60                 ±0.1   computed   PASS
    Ø30 mm bore                            Ø30 mm (nearest)                ±0.1   computed   PASS
    Ø80 mm cylinder                        Ø80 mm (nearest)                ±0.1   computed   PASS

WHEN A ROW FAILS (three real cases from this design)
  * A value moved off its requirement. hole_d set to 5.0: the holes feature misses its expects, and the edit is
    refused with nothing saved: "Feature holes did not build: ... measured 0 hole(s) Ø5.2 (round holes found:
    Ø30)". Keep the value, or change the requirement with the person and write the brief again; never loosen tol
    to turn a row green. (With partial=True the revision is saved with holes left out, its row FAIL, release
    blocked: only to keep working.)
  * A later feature broke an earlier promise. A reamed hole added beside the bolt circle left 2.3 mm to the next
    hole: "walls at least 3 mm" went from PASS to FAIL at that feature. Repair the feature the row names.
  * The geometry was simply wrong. A mirrored snap hook pointed down and the box came out 33.4 mm tall against a
    bbox of 19.1: FAIL at the first build, fixed with one edit_design op.
  UNPROVEN means the kernel could not measure it on this revision. It is an open question, never a pass.
  A diameter no face has, with only other faces far from it (more than 5 % or 1 mm off), is UNPROVEN with
  "unmatched": it is not measured against a different face, and it holds a release until the requirement is
  stated so it can be measured (an outer diameter, an extent) or the design changes. A face close to the size
  (the one meant, made wrong) is a FAIL against it; counts (hole_count, n x Ø) stay counts.

EXPECTS HELPERS (from form import contract; same fields as the kinds above)
  contract.bbox(x, y, z, tol=None, any_order=False)        contract.volume(mm3, op="max", tol=None)
  contract.part_count(n)                                    contract.face_count(n, of="any", op="eq")
  contract.hole_count(n, d, tol=None, axis="")              contract.cylinder(d, of="any", count=None, length=None)
  contract.bolt_circle(count, hole_d, circle_d, tol=None)   contract.pattern(count, pitch, hole_d, tol=None)
  contract.min_wall(t, tol=None)                            contract.thread(major, pitch=None, tol=None)
  Use the brief's own numbers in expects, not v[...]: the promise is the requirement, the parameter is the attempt.

REPORTING
  Quote the sheet's summary line ("4 of 4 requirements proved (r01)"), name every FAIL and UNPROVEN row, and say
  that it is measured on the kernel's solid: it is not a physical result. A release waits while a row fails.
