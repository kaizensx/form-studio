GRIPS AND ERGONOMICS: size from the hand, shape for the force, texture last

WHAT FORM STUDIO KNOWS, WITH ITS SOURCE (specified)
  craft.ANSUR_HAND = {"length": 194, "breadth": 90}     ANSUR II, mean male hand, mm
  power grip diameter 31 to 38 mm for the most force     power-grip studies, as cited in craft.grip_sections
  craft.grip_sections: diameter 0.40 x hand breadth, length hand breadth + 20 mm, swell at 40 % of the length
  palm-grip mouse: 0.62 to 0.68 x hand length long, 0.62 to 0.72 x hand breadth wide   makers' size charts (a rule of
                                                                                       thumb, and labelled so)
  Everything below this line is a starting point with no sourced table in Form Studio. Mark it assumed, and settle
  it with the person: whose hand, gloves or not, wet or dry, how hard they pull.

STARTING POINTS (assumed; confirm or measure)
  Grip           What to size                             Start at            Notes
  power          diameter at the swell                    32 to 36 mm         smaller for precision work, never
                 smallest diameter                        24 to 28 mm         under 20 for a tool that is pushed hard
                 length                                   110 to 125 mm       hand breadth + 20, + 10 more for gloves
  pull handle    clear span inside                        100 to 120 mm       four fingers; one finger: 25 to 30
                 clearance under the bar                  30 to 40 mm         knuckles must clear what is behind
                 bar section                              16 to 25 mm across  round or oval, never a thin blade
  knob, fingers  diameter                                 12 to 25 mm         height at least 12 mm to get hold of
  knob, hand     diameter                                 35 to 60 mm         torque rises with diameter
  pinch tab      width x depth                            12 x 8 mm or more   ribbed or dished
  finger scoop   width, depth                             18 to 22, 6 to 10   a sphere or a slot, edges rounded
  button, pad    diameter                                 10 mm or more       dished 0.5 to 1 mm, or domed
  Left and right: a symmetric section serves both hands. Shape for one hand only when the person asks.

SHAPE BEFORE TEXTURE (what stops slipping and turning is geometry)
  It must not        Do this                                        With
  turn in the hand   an oval section, flatter across one axis       craft.grip(flat=0.85)
  slide along        a swell at the palm; a flare or guard at the   craft.grip(d_max, d_min); craft.grip_sections
                     working end; a pommel at the other
  dig in             rounded ends and no edge where the palm bears  craft.grip(end_r=...), craft.safe_fillet
  pinch fingers      a pull handle whose feet blend into the part   craft.handle(span, rise, section_w, section_h)
  hide its use       a scoop or a dish where the finger goes        a sphere or cylinder cut, edges rounded after
  Helpers (form.craft; all along Z from z = 0 unless said):
    craft.grip(length=110, d_max=34, d_min=26, flat=0.85, finger_grooves=0, groove_depth=1.2, end_r=4.0)
        a spline profile that swells at 40 % of its length, oval section, rounded ends. finger_grooves fix the hand
        to one size and one position: leave them at 0 unless the person asks.
    craft.grip_sections(length, hand_breadth)   the sections of a power grip from a hand breadth, to loft yourself
    craft.handle(span=100, rise=32, section_w=22, section_h=16, n=2.6, foot=6)
        a D pull handle: a superellipse section swept over an arch from (-span/2, 0, 0) to (span/2, 0, 0), feet
        sunk foot mm below z = 0 to fuse into the part
    craft.mouse_envelope(...)                    a palm-grip mouse's size ranges from the hand (surfacing-organic)

GRIP SURFACE: CHOOSE THE TIER BY WHAT IT DOES
  The surface            Tier                Call                                         In the STEP   Editable as
  transmits torque or    B-rep knurl         craft.knurl(diameter, height, pitch=1.6,     yes           parameters
  force (a knob rim, a                       depth=0.5, kind="diamond" | "straight")
  collar, a thumbwheel)
  stops a flat face      B-rep ribs or       patterns.grip_ribs(w, d, rib_w=1.2,          yes           parameters
  sliding (a pad, a      cells               pitch=3.0, height=0.8);
  tab, a slider)                             craft.emboss_cells(w, d, cell=6, kind="pyramids")
  ribs round a cylinder  B-rep ribs          craft.wrapped_ribs(radius, height, count=12,  yes           parameters
                                             rib_w=2, rib_h=1)
  is only felt (a soft   mesh texture        texture(project, kind="leather" | "knurl" |   no: the STEP  tex_depth,
  touch on a handle, a                       "hex" | "ribs" | ..., depth=0.25, scale=2.5,  keeps the     tex_scale;
  non-slip sheen)                            features=["grip"])                            smooth body   remove=True
  Rules:
  * One grip treatment per surface, and it is the last feature (role="finish"). The body must be right first.
  * Depth and pitch that can be made: on a 0.4 mm nozzle a texture survives above about 0.8 mm in plan and 0.3 mm
    in depth; a knurl at pitch 1.6 to 2.0, depth 0.5 to 0.6 prints and still feels like a knurl. Deeper is not
    grippier: it is sharper.
  * The wall under a cut texture keeps the minimum plus the cut depth (craft.finish_cut makes each cut only as deep
    as its wall allows). Raised ribs and cells thin nothing.
  * Keep it off sockets, bores, seal faces, labels and the first layer of a print. With texture(): features=[...]
    limits it to named features, exclude=[box, ...] keeps a field smooth, skip_down_deg leaves the underside plain.
  * Say "mesh texture; STEP carries the smooth body" whenever the tier is mesh.

WORKED EXAMPLE (built as written: a power-grip tool handle with a knurled collar)
  A handle is an organic form for the staged gate: design_brief(name="Tool handle", goal="A power-grip handle for
  a hand tool, with a knurled collar and a blade socket.", requirements=["Ø6.2 bore for the blade"],
  unknowns=["hand size of the user: ANSUR II mean assumed"]), plan_design(features grip, collar, socket;
  textures=["knurled collar: B-rep (craft.knurl), it does work"]), then create_design(plan=...).

```python
from build123d import Align, Cylinder, Pos
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param, RecipeError

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Tool handle", "A power-grip handle with a knurled collar and a blade socket."
    params = [Param("length", "Grip length", 110, 90, 140, 1, "mm", "form", "grip",
                    "Hand breadth 90 mm (ANSUR II mean, craft.ANSUR_HAND) plus 20 mm."),
              Param("d_max", "Largest diameter", 34, 28, 42, 0.5, "mm", "form", "grip"),
              Param("d_min", "Smallest diameter", 26, 20, 34, 0.5, "mm", "form", "grip"),
              Param("collar_h", "Collar height", 12, 8, 20, 0.5, "mm", "form", "collar"),
              Param("socket_d", "Blade socket", 6.2, 3, 10, 0.1, "mm", "interface", "socket")]

    def constraints(self, v):
        if v["d_min"] >= v["d_max"]:
            return [RecipeError("The grip has no swell.", "grip", "Make the smallest diameter less than the largest.",
                                ["d_min", "d_max"])]
        return []

    @feature("Grip")
    def grip(self, v, body):
        return craft.grip(v["length"], v["d_max"], v["d_min"], flat=0.85, end_r=3)

    @feature("Collar", role="finish")
    def collar(self, v, body):
        ring = craft.knurl(v["d_min"] + 2, v["collar_h"], pitch=2.0, depth=0.6)
        return craft.safe_union(body, Pos(0, 0, v["length"] - 0.2) * ring)

    @feature("Blade socket", role="interface")
    def socket(self, v, body):
        top = v["length"] + v["collar_h"]
        return craft.safe_cut(body, Pos(0, 0, top - 30) * Cylinder(v["socket_d"] / 2, 31, align=A))
```

  Result: one valid solid, 34.0 x 28.9 x 121.8 mm (the 0.85 flat makes the section 34 by 28.9), the Ø6.2 bore row
  PASS, no craft fallbacks. With the default end_r=4 the build reported "safe_fillet: 4 mm did not fit; used 3 mm":
  ask for the radius the end can take.
  Then the soft touch on the grip only, as one removable feature:
    texture(project="tool-handle", kind="leather", depth=0.25, scale=2.5, features=["grip"], expect_head=2)
      -> "Texture: leather, 0.25 mm deep, 2.5 mm (a feature: the STEP keeps the smooth body; the STL, OBJ, GLB
         and the stage carry the texture, and so does a release's 3MF; texture(out="x.3mf") writes one now)."
  The collar's knurl is B-rep (it takes the torque and is in the STEP); the leather is mesh (it is only felt).

A KNOB: DESIGN IT YOURSELF
  There is no one-call knob over MCP: the knob is your design, from the numbers. What to decide, each a parameter:
  the grip diameter (a turn grip for fingertips is about 20 to 45 mm; larger takes more torque), the height, the
  grip (a B-rep knurl or ribs where it takes torque, as its own feature), a dished or domed cap, a pointer if the
  position matters, and the D-shaft bore: the shaft diameter and its flat are measured or specified, the bore is
  the shaft plus the fit model's clearance, with an optional set-screw pilot. Mark the bore role="interface".

LOOK, MEASURE, SAY
  * render_photo close-ups from two sides: does the swell sit where the palm is, do the ends look kind to a hand,
    is the texture visible at its real depth (do not deepen it to show in a picture).
  * measure(at=...) on the swell and the waist; measure(from_point=, to_point=) for the clearance under a pull bar.
  * critique for a handle that must also look right: the silhouette should read as a handle from the side.
  * Report what it was sized from ("ANSUR II mean hand, specified; the 34 mm swell is inside the 31 to 38 mm
    power-grip range"), what is assumed (the user's hand, gloves), the texture tier, and ask for a hand on a real
    one. No check here scores comfort.
