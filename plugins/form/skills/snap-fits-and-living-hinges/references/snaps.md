SNAP FITS AND LIVING HINGES: a beam that bends by its undercut and survives

CHOOSE THE JOINT
  It must                                   Use                          Helper
  hold a cover, a clip, a battery door      cantilever hook              craft.cantilever_snap
  hold a round cap or a lens ring           annular snap (bead, groove)  craft.annular_snap
  click into positions                      detent bump and dimples      craft.detent, craft.ratchet
  twist and lock                            bayonet                      craft.bayonet
  fold on itself, thousands of times        living hinge, PP, PE, nylon  craft.living_hinge
                                            or TPU only
  fold a few times, or in PLA or PETG       a pin hinge instead          craft.pin_hinge (assemblies-and-mechanisms)
  Separable or permanent is the return angle: 90 degrees cannot be pulled apart, 30 to 45 releases under a pull.

SIZE IT BEFORE YOU DRAW IT (calculate saves nothing; every value is computed, specified or assumed, with its source)
  calculate(calculator="snapfit", inputs={"kind": "cantilever", "material": "PETG", "length": 15, "width": 6,
                                          "undercut": 1.0})
    -> "Strain 1.88 % of 1.88 % allowed; h = 2.83 mm, y = 1.00 mm, deflection force 18.2 N"
       not_computed: mating and separation force (no friction value for this material: give mu)
  the same with "mu": 0.3 and "use": "frequent"
    -> "Strain 1.13 % of 1.13 % allowed; h = 1.70 mm, y = 1.00 mm, mating force 4.17 N, locks"
  calculate(calculator="snapfit", inputs={"kind": "annular", "material": "PETG", "diameter": 20, "wall": 1.6})
    -> "Hoop strain 1.88 % of 1.88 % allowed; undercut 0.38 mm on Ø20, deflection force 322 N"
  Give the length, the width and the undercut and it solves the thickness the strain allows. Inputs worth knowing:
    material       a materials-library key: modulus, elongation and strength come from its datasheet
    direction      xy (bends along the layers, lying flat: the default) or z (across them: weaker)
    use            single | frequent (60 % of the permissible strain)
    return_angle   90 locks; 30 to 45 separable          lead_angle   30 by default
    taper          constant | thickness_half | width_quarter (a tapered beam spreads the strain: longer life)
    allow_strain   your own value overrides the rest       mu          friction, for the mating force
  Forces use the datasheet modulus, an upper estimate; the caveats say so. Repeat them.
  build=True writes the hook as its own design; project= with at= and normal= puts it on a face of an existing one.

THE EQUATIONS IT USES (rectangular cantilever, constant section; Bayer's snap-fit guide)
  strain   e = 1.5 * t * y / L^2          t thickness, y undercut (deflection), L length
  so       a longer beam or a thinner one lowers strain; doubling L quarters it
  force    P = (b * t^2 / 6) * E * e / L  b width; force goes with t squared
  mating   W = P * (mu + tan a) / (1 - mu * tan a)
  Rules of thumb while sketching (check with calculate): L at least 5 x t, undercut 0.5 to 1.5 mm for a hand-sized
  cover, root fillet at least half of t, width 4 to 10 mm. craft.cantilever_snap checks e against the material's
  permissible strain when you pass material= (the same rule as calculate: half the elongation at break, 60 % of it
  for a joint opened often), else allow_strain, else 2 % (labelled heuristic). Leave length out and it sizes the
  beam to that strain.

THE HELPERS (each returns a Mech: ["name"] is a solid or a dimension, .dims, .checks, .derived(feature))
  craft.cantilever_snap(length=None, thickness=1.6, width=6, undercut=0.8, lead_angle=30, return_angle=90,
                        material="PETG", use="frequent", clearance=None, process="fdm", root_r=None)
                                                  ["hook"]: beam along +Z from z = 0, lip toward +X, centred on Y,
                                                  root fillets (half t) on both faces at z = 0. dims: strain,
                                                  allowed_strain (with its source), length_for_strain, engagement
                                                  (undercut less the catch clearance; WARN under 0.5 mm)
  craft.lip_joint(width, length, wall, corner_r=, clearance=None)   a box and its lid, two case halves: the lip
                                                  for the lower rim, the rebate cutter for the upper; locates the
                                                  lid so the snaps only hold it
  craft.clearance("snap" | "lip" | "slide" | "pin", process, material)   the gap per side every helper defaults to
  craft.annular_snap(d=20, undercut=0.4, height=8, wall=1.6, lead_angle=30, clearance=0.1, allow_strain=0.03)
                                                  ["male"] bead and ["groove_cutter"]; the female ring must stretch
  craft.detent(ball_d=3, depth=0.8, clearance=0.1)   the bump for one part, the dimple cutter for the other
  craft.living_hinge(width=30, gap=6, web_t=0.5, panel_t=3, panel_len=25, material="PP")   ["hinge"]: two panels
                                                  and the web; warns for PLA and PETG
  Placing a hook: Pos(x, y, z_face - 0.2) * hook sinks its root 0.2 mm into the body so the fuse is clean.
  The opposite hook is hook.mirror(Plane.YZ): lip toward -X. A bare hook.mirror() mirrors about XY and points the
  hook down. Hanging from a lid with the lip toward -Y: Pos(...) * Rot(0, 0, -90) * Rot(180, 0, 0) * hook.
  On a design that exists: add_feature(project, kind="snap_hook", at=[x, y, z], normal=[0, 0, 1], length=15,
  thickness=1.6, width=8, lip=0.8, up=[0, 1, 0]) adds one hook on that face as a feature and returns its strain
  check ("Hook strain when it snaps: 0.85 %", e = 1.5 * 1.6 * 0.8 / 15^2).

WORKED EXAMPLE (built as written: a cover plate with two hooks, lips outward)
  Brief first (a snap is a mechanism): design_brief(name="Snap cover", goal="A cover plate with two cantilever snap
  hooks that clip into slots of an existing case.", assertions=[{"kind": "bbox", "size": [60, 40, 19.1], "tol": 0.5}]),
  plan_design with features plate and hooks and the mechanism named, then create_design(plan=...).

```python
from build123d import Align, Box, Plane, Pos
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Snap cover", "A cover plate with two cantilever hooks sized by strain."
    params = [Param("w", "Width", 60, 30, 120, 1, "mm", "form", "plate"),
              Param("d", "Depth", 40, 20, 80, 1, "mm", "form", "plate"),
              Param("hook_l", "Hook length", 15, 8, 30, 0.5, "mm", "interface", "hooks"),
              Param("hook_t", "Hook thickness", 1.6, 1.0, 3.0, 0.1, "mm", "interface", "hooks"),
              Param("undercut", "Undercut", 0.8, 0.3, 1.5, 0.1, "mm", "interface", "hooks")]

    @feature("Plate")
    def plate(self, v, body):
        return Box(v["w"], v["d"], 2.4, align=A)

    @feature("Hooks", role="interface")
    def hooks(self, v, body):
        snap = craft.cantilever_snap(v["hook_l"], v["hook_t"], 8, v["undercut"])
        hook = snap["hook"]                                  # beam along +Z, lip toward +X
        x = v["w"] / 2 - 4
        right = Pos(x, 0, 2.2) * hook
        left = Pos(-x, 0, 2.2) * hook.mirror(Plane.YZ)       # lip toward -X
        return craft.safe_union(body, right, left)

    def derived(self, v):
        snap = craft.cantilever_snap(v["hook_l"], v["hook_t"], 8, v["undercut"])
        return snap.derived("hooks")
```

  Result: one valid solid, 60 x 40 x 18.9 mm, the bbox row PASS; strain 0.85 % against 2 % allowed (heuristic).
  The first attempt used hook.mirror() and the proof row failed at 33.4 mm tall: the front view showed one hook
  pointing down. Look at which way every lip points before anything else.
  Words matter to the gate: a brief or a feature label containing "lid", "removable" or "separate" makes the
  design multi-part, and the plan must then declare parts and clearances.

WHAT THE MATING PART NEEDS
  * A catch: a window, a slot or a ledge the lip drops behind, undercut + 0.2 mm deep, with 0.2 to 0.3 mm of
    clearance per side on the hook's width.
  * Room to bend: free space behind the beam of at least the undercut plus 0.5 mm over its whole length.
  * A lead-in: a chamfer on the edge the lip rides over, so the hook is bent by a ramp and not by a corner.
  * A way out for a separable joint: a 30 to 45 degree return angle, or a slot for a tool or a fingernail.
  * Two hooks facing opposite ways (as above) centre the cover; one hook needs a fixed lug on the far side.

MAKING IT
  Printed       the beam lies flat, its length in XY: strain then runs along the filament. A hook standing in Z
                is held by layer adhesion and snaps off; lay the part so the hooks are flat, or print them as a
                separate clip. set_print_setup(orientation=...) and read the orientation comparison.
                PETG, ABS, nylon take strain; PLA is brittle and creeps: thinner and longer, or single use.
  Moulded       taper the beam, radius the root, mind the undercut: a hook needs a side action, a lifter or a
                window under it (manufacturability(process="injection") names which).
  Machined      snaps are rare; prefer a screw, or a separate spring clip.
  Root          always a fillet (half of t or more). A sharp root is the stress concentration every snap dies at;
                a strength study will name it as a singularity until it is rounded.

LIVING HINGES
  calculate(calculator="hinge", inputs={"mode": "moulded", "resin": "pp"})
    -> "Moulded PP hinge: web 0.3 mm over a 1.5 mm land, relief radius 0.75 mm"; valid for injection-moulded
       polypropylene only (it survives by orientation of the resin, flexed right after moulding).
  calculate(calculator="hinge", inputs={"mode": "elastic", "material": "TPU", "thickness": 0.6, "angle": 180})
    -> "web 0.60 mm over 0.6 mm": a soft material folds flat on a short web.
  calculate(calculator="hinge", inputs={"mode": "elastic", "material": "PETG", "thickness": 0.5, "angle": 180})
    -> "web 0.50 mm over 69.7 mm": to stay elastic a PETG web must be 70 mm long. That is the honest answer to
       "a living hinge in PETG": it is not one. Offer TPU, PP, a pin hinge, or a hinge that bends only a little.
  A printed web: 0.3 to 0.8 mm, two or three layers, laid flat with the lines running across the fold.
  craft.living_hinge reports the material as a WARN for PLA and PETG; do not report that design as a hinge that
  lasts.

CHECK AND SAY
  * get_project: the strain row with its evidence (computed from the calculator, heuristic from the craft check).
  * A hook that carries a real load: calculate(..., build=True, fea=True) defines a strength study of the hook's
    deflection, or strength_study on the built part with the root face fixed and the lip face loaded.
  * Report: the strain against the allowed value and where that value came from, the force as an upper estimate,
    separable or locking, and that fatigue, creep and relaxation are not computed. Ask for one printed hook before
    the whole part.
