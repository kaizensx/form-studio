Assemblies: parts, joints, chains, couplings, loops, mates, hardware (design_guide(topic="assemblies")).
The core contract is design_guide(topic="core"); mechanisms (gears, hinges, linkages) design_guide(topic="mechanisms").

ASSEMBLIES (for solids >= 2; without one the app can show the parts only as modelled and pulled apart, never
  assembled, and checks nothing about how they meet)
  from form.recipes.base import Access, Assembly, Hardware, Mate, Part, fixed, hinge, slide  (and cylindrical, ball,
       Coupling, gears, rack, lead_screw, cam, Loop)
  Part(id, label, solid, move, rotate, explode, note, attach="")   solid = index of the printed body, numbered left to
       right on the plate (bounding-box centre X, then Y, then Z), OR an (x, y, z) point inside that body as built: use a
       point whenever parts share an axis (a gearbox's housing, suns and carriers), so you never count solids by hand.
       Assembled placement = Pos(*move) * Rot(*rotate) applied to the
       part as printed. explode = offset in mm for the exploded view, RELATIVE TO ITS PARENT (a child separates with its
       parent and then by its own offset). List parts in assembly order; note is the assembly step ("Press the lid on.").
       attach="arm": the part is rigidly fixed to the arm and moves with it (a bolt in its hole, a cap on a tube).
  hinge(part, axis, origin, (lo_deg, hi_deg), samples, parent="", step=0, id=, label=) / slide(part, axis, (lo, hi), samples,
       parent="") / fixed(part, parent): the joint moves `part` AND everything attached below it, relative to `parent`
       ("" = the world). Axis and origin are in the assembled frame with every joint at 0; a child joint's axis rides
       with its parent's motion. 0 is the assembled position. step > 0 = a ratchet or detent: only multiples of step are
       checked (the positions it can rest at). samples = the coarse sweep; Form Studio adds positions near contact.
  KINEMATIC CHAINS: the parts form a tree. Each part has at most ONE link to a parent: attach=..., or one joint that
       moves it. Example, a wall arm with a tilting cup:
         Part("base", ...),                                   # fixed to the world
         Part("pin", ..., attach="base"),                    # rides with the base
         Part("arm", ...), Part("cup", ...), Part("cup_bolt", ..., attach="cup"),
         joints=[hinge("arm", (1, 0, 0), pivot1, (-60, 60), parent="base", id="arm_tilt", label="Arm tilt"),
                 hinge("cup", (1, 0, 0), pivot2, (-90, 90), parent="arm", id="cup_tilt", label="Cup tilt")]
       Moving Arm tilt swings the arm, the cup and the cup bolt together; Cup tilt swings the cup and its bolt about an
       axis that is wherever the arm put it. Never give a part both attach= and a joint, or two joints.
  MORE JOINTS: cylindrical(part, axis, origin, (lo_deg, hi_deg), (lo_mm, hi_mm), parent=) turns and slides on one axis
       (pose [deg, mm]); ball(part, origin, (lo_deg, hi_deg), parent=) turns every way (pose [rx, ry, rz]).
  COUPLINGS: couplings=[gears("pinion", "wheel", 12, 36), rack("pinion", "rack", pitch_d), lead_screw("screw", "nut",
       lead), cam("camshaft", "follower", [(deg, value), ...]), Coupling(driver, follower, ratio, offset)]: the
       follower joint is driven by the driver joint (each in its own unit). Gears still mesh as modelled solids, with
       their backlash as the gap; the coupling says how they turn together.
  CLOSED LOOPS: a four-bar is a tree (ground -> crank -> coupler; ground -> rocker) plus loops=[Loop("coupler",
       "rocker", at=pin_point, axis=(0, 0, 1))]: the point is on both parts at rest and stays common to both; with axis
       it is a pin. motion_study solves the loop per frame (Newton on the loop-closure equations) and reports frames
       the linkage cannot reach. A Loop pair is not booleaned (it touches by design, like a Mate).
  Mate(a, b, kind, clearance, label): two parts that touch or interlock BY DESIGN, kind = pin | thread | slip | snap |
       press | contact. Declare one for every pin in its hole and every thread in its thread: they are then not booleaned
       (fine threads are slow and always "collide"); their gap is measured once and compared with clearance (designed
       gap per side, mm). Everything not mated is checked for overlap at rest and through every joint's motion.
  Hardware(name, size, qty, source, note, after=part_id, access=(Access(at, axis, tool_d, length),))
       bought parts for the BOM; access = a straight tool path ending at the screw head, pointing the way it is driven,
       checked against the parts in place after `after`.
  Assembly(parts, joints, hardware, mates, clearance_warn=0.1, budget_s=None, couplings=[], loops=[])   budget_s:
       seconds for the assembly checks (default [assembly].budget_s = 45); when it runs out the checks say which ranges
       they reached, never "clear".
  After it builds: motion_study (drivers over time, loops closed, traces with velocity and acceleration, clearance along
  the whole cycle, holding torque under gravity, video=True for an MP4), robot_files (URDF, SRDF, MJCF with inertia from
  the B-rep; give each part a material), assembly_sequence (a feasible order and each part's insertion direction; the
  exploded view and the instructions follow it).
  Form Studio then checks, from the solids: overlap when assembled, the smallest gap, each mated fit, each joint swept
  through its range with its whole chain (first contact angle, worst overlap; free between samples is proven where the
  clearance exceeds the travel, otherwise reported as sampled only), and tool access. A wrong declaration (unknown part,
  loop, two parents) is refused by create_design/update_design with the reason.
  The app shows Assembled / Exploded / Print layout with a slider per joint, and a release adds BOM.csv and ASSEMBLY.md.
