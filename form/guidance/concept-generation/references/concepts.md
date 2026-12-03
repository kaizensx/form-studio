CONCEPTS: three or four structurally different designs on one board, then stop

WHEN (decide before any tool)
  The request is ...                                             Do
  a named object, construction free ("a headphone hook")         a board: propose_concepts, then stop
  "show me options", "other ideas", "a different direction"      a board
  dimensions, a drawing, a file, a photo to reproduce            one design: design_brief / create_design, no board
  a change to the design on the page                             edit_design, no board
  "which size is best", "lighter", "cheaper"                     one design, explored: explore_alternatives, optimize
  a mix of two concepts already on the board                     one more concept: propose_concepts(group=<id>)

WHAT MAKES CONCEPTS DIFFERENT (pick one axis per concept; a concept is a different answer, not a different number)
  Axis                  Answers that are different concepts
  how it mounts         clamp on an edge | screws through a plate | adhesive pad | hangs over | magnet | freestanding
  how it holds          cradle under | grip from the sides | hook over | clip with a spring arm | slot it slides into
  how it opens          lift-off lid | sliding lid | hinge | threaded cap | snap cover | bayonet
  load path             cantilever from a wall | strut to the floor | tension strap | arch between two supports
  number of parts       one monolith | body and cap | flat parts that slot together | body plus bought hardware
  how it is made        printed in one piece | flat-cut sheet, bent | turned | two halves joined
  Not different: the same construction at three sizes, wall thicknesses, corner radii, colours or textures.

THE CALL (one call makes the board)
  propose_concepts(name="Headphone hook", brief="A hook to hang headphones at a desk.", concepts=[
      {"title": "Clamp hook",    "rationale": "Grips the desk edge, no holes, moves with you.",
       "source": <design code>, "material": "PETG"},
      {"title": "Screw-on hook", "rationale": "Two screws under the top: strongest, hidden, permanent.",
       "source": <design code>, "material": "PETG"},
      {"title": "Side saddle",   "rationale": "Adhesive pad on the side panel; a wide saddle spares the headband.",
       "source": <design code>, "material": "PETG"}])
  * 2 to 4 concepts in a call, at most 6 on a board. title: two or three words. rationale: one line that says what
    this approach gives and what it costs. material: a materials-library key (PETG, PLA, AL-6061, ...); without one
    a print concept is shown in PLA, marked assumed.
  * source: a complete design as for create_design, 20 to 40 lines: the skeleton and the interface that makes it
    this concept. No fillets, text or mesh texture yet; refinement and the picked design's own features add those.
  * The material and look asked for go on EVERY concept. A request that names a material, finish or texture ("a
    handle in carbon", "a wooden box", "matte black") is answered by each concept's look: give each source an
    appearance() zone on its visible features, e.g.
        def appearance(self, v):
            return [{"features": ["grip"], "finish": "carbon", "color": "#2a2c30"}]
    (finishes: matte, petg, silk, gloss, carbon, smoke, rubber, metal; or "material": "oak"). Only the look, not the
    mesh texture: a displaced mesh costs seconds per concept, the look costs nothing, and the texture is added to the
    picked concept right after the pick. A concept that declares no look gets the asked look's colour on the design
    (the result's "look" says which); a concept for a "carbon handle" never shows as grey clay.
  * Each concept becomes its own project ("Headphone hook · A", "· B", "· C") and is exported and checked.
  * One conversation has one open board. A propose_concepts call made while that board is open joins it, with or
    without group= (up to 6 members); a call that would not fit starts a new board and the old one is closed as
    superseded. The person sees one picker that fills in, never two.
  * Returns the board: id (the group), members [{project, letter, title, rationale, numbers}], failed. numbers holds
    size_mm, volume_cm3 and mass_g with the material and how it is known ("computed: volume × 1280 kg/m³ (PETG)").

A BOARD THAT BUILDS (three sources, each one FeatureDesign; built with the kernel as written)

```python
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title, summary = "Clamp hook", "A C-clamp that grips the desk edge; the hook hangs below."
    params = [Param("desk_t", "Desk thickness", 25, 12, 45, 0.5, "mm", "brief", "clamp"),
              Param("w", "Width", 30, 20, 50, 1, "mm", "form", "clamp")]

    @feature("Clamp")
    def clamp(self, v, body):
        t = v["desk_t"]
        c = Box(60, v["w"], t + 12) - Pos(-6, 0, 0) * Box(60, v["w"] + 1, t)
        return Pos(0, 0, (t + 12) / 2) * c

    @feature("Hook")
    def hook(self, v, body):
        arm = Pos(24, 0, -25) * Box(8, v["w"], 50)
        lip = Pos(4, 0, -46) * Box(40, v["w"], 8) + Pos(-14, 0, -38) * Box(6, v["w"], 16)
        return body + arm + lip
```

```python
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title, summary = "Screw-on hook", "A plate screwed under the desk with a deep J hook."
    params = [Param("w", "Width", 30, 20, 50, 1, "mm", "form", "plate")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(0, 0, -3) * Box(70, v["w"], 6)

    @feature("Hook")
    def hook(self, v, body):
        return body + Pos(0, 0, -28) * Box(8, v["w"], 44) + Pos(18, 0, -46) * Box(44, v["w"], 8) \
            + Pos(37, 0, -38) * Box(6, v["w"], 16)

    @feature("Screw holes", role="interface")
    def screws(self, v, body):
        for x in (-25, 25):
            body = body - Pos(x, 0, -3) * Cylinder(2.2, 8)
        return body
```

```python
from build123d import Box, Cylinder, Pos, Rot
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title, summary = "Side saddle", "A wide saddle on an adhesive pad stuck to the desk's side panel."
    params = [Param("saddle_r", "Saddle radius", 30, 20, 45, 1, "mm", "form", "saddle")]

    @feature("Pad")
    def pad(self, v, body):
        return Pos(-2, 0, 0) * Box(4, 60, 80)

    @feature("Saddle")
    def saddle(self, v, body):
        r = v["saddle_r"]
        ring = Rot(0, 90, 0) * (Cylinder(r, 40) - Cylinder(r - 5, 41))
        half = ring - Pos(0, 0, -r) * Box(60, 3 * r, 2 * r)
        return body + Pos(20, 0, 0) * half + Pos(38, 0, r + 3) * Box(4, 20, 10)
```

  What that board returned: A 60 x 30 x 87 mm, 62.7 g; B 75 x 30 x 50 mm, 43.2 g; C 44 x 60 x 80 mm, 47.6 g, each
  mass computed on the B-rep in PETG. Three ways to mount, three load paths: a real choice.

THE REPLY (then stop)
  One line per concept, in the board's order, with numbers read from the result, never from memory:
    A · Clamp hook: grips the desk edge, no holes. 60 x 30 x 87 mm, 63 g PETG.
    B · Screw-on hook: two screws under the top, strongest and hidden. 75 x 30 x 50 mm, 43 g.
    C · Side saddle: adhesive pad, a wide saddle that spares the headband. 44 x 60 x 80 mm, 48 g.
  Say what is assumed for all of them (the desk thickness here), ask which one, and offer the letters with
  suggest_replies. Do not render, critique, refine or extend any concept in this turn.

AFTER THE ANSWER
  They picked on the board            the app runs this conversation again with "Picked B (title). Continue with
                                      the rest of the request (...)": finish the request on the picked design (the
                                      texture, holes, sizes the concept left out). Never propose concepts again
                                      in that run (it is refused).
  "B", "the screw one"                pick_concept(group, project="headphone-hook-b"): B keeps its project id,
                                      takes the name "Headphone hook" and becomes the conversation's design.
                                      A and C stay as its alternatives (the result lists them): in its family,
                                      nothing deleted, not designs of their own. keep_others=True only when the
                                      person asks to keep them as separate designs.
  "actually, show me A again"         the person puts an alternative in front themselves; the design named as the
                                      current project is then A. get_project before you change anything.
  "B, but with A's clamp"             propose_concepts(name, [one mixed concept], group=<id>), then stop again
  "none of these"                     ask what was missing; dismiss_concepts(group, keep="none") when they say so,
                                      then a new board only if the answer changes the approach
  no answer yet                       wait. Never pick for the person and never keep designing "meanwhile".
  "B", "the screw one" also carries on: after pick_concept, in the same reply, do the rest of the request.
  Then develop the picked project as one design: get_design_source once, edit_design ops, look after each change.
  First what the concepts left out of the request: a texture asked for (texture(project, kind="carbon", ...) or a
  mesh_texture() feature, with its appearance() zone), holes, sizes. The request is done only when all of it is.
  A complex picked concept (a mechanism, several parts) still needs design_brief(project=<picked>) and plan_design
  before features are added.

WHAT GOES WRONG
  * Stray designs. An option made with create_design, duplicate_project or save_variant is a design the person
    never asked for. Alternatives exist as members of the one board and, after the pick, behind the picked design.
  * A second attempt as a second design. When the first build of a request came out badly, the better one says
    create_design(relation="replaces"): a new revision of the design in front. A new design made by the same request
    takes over and the earlier attempt becomes its alternative; it is never left as a separate design.
  * relation, exactly: "replaces" a new revision of the design in front; "part_of" one more part of it; "alternative"
    a separate design in its family; "new" an unrelated design. In Form Studio's chat a create_design with a design
    in front and no relation is refused.
  * Restyles as concepts. If two members would survive the same sentence of rationale, merge them.
  * Over-built concepts. A concept that took ten features to draw hides its idea and takes minutes to build. Keep
    the skeleton and the one interface that defines it.
  * A concept in "failed". The others are kept. Say which failed and why in one line; repair it only if it was the
    structurally interesting one: propose_concepts(name, [repaired], group=<id>).
  * Numbers that do not compare. Give every concept the same material and the same brief dimensions, or the masses
    on the cards mislead.
