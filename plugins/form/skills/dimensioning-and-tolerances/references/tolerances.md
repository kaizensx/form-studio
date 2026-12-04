DIMENSIONING AND TOLERANCES: function picks the fit, the process says whether it can be held

CHOOSE THE FIT FROM THE FUNCTION (ISO 286, hole basis; limits below are for Ø10, from craft.iso_fit(code, 10))
  Function                              Fit      Hole          Shaft           Clearance (- = interference)
  runs in a plain bearing               H8/f7    10.000-10.022  9.972-9.987    +0.013 to +0.050
  slides, located precisely, by hand    H7/g6    10.000-10.015  9.986-9.995    +0.005 to +0.029
  snug, assembled by hand, no play      H7/h6    10.000-10.015  9.991-10.000    0.000 to +0.024
  located, light press or tap           H7/k6    10.000-10.015  10.001-10.010  -0.010 to +0.014
  firm location, pressed                H7/n6    10.000-10.015  10.010-10.019  -0.019 to +0.005
  press fit, holds without locking      H7/p6    10.000-10.015  10.015-10.024  -0.024 to  0.000
  permanent, shrink or heavy press      H7/s6    10.000-10.015  10.023-10.032  -0.032 to -0.008
  loose, dirty or hot                   H9/d9    10.000-10.036  9.924-9.960    +0.040 to +0.112
  The limits change with the diameter: ask for yours, never scale these.
    calculate(calculator="fit", inputs={"fit": "H7/g6", "diameter": 8})
      -> "H7/g6 Ø8: +5 to +29 µm at 20 °C (clearance)". With t_min, t_max, hole_material and shaft_material in
         the inputs: the fit across that span from each material's sourced expansion (a plastic housing on a
         metal shaft changes class with heat). A material with no sourced coefficient leaves the span under
         not_computed until you give alpha_hole or alpha_shaft (1/K) from its datasheet; it is never assumed.
    In code: craft.iso_fit("H7/g6", 8) -> hole, shaft, clearance, kind, use, source. craft.hole_limits("H", 7, 8)
    and craft.shaft_limits("g", 6, 8) give one side. craft.bearing_fit("608", "shaft") -> k5, 8.001-8.007 (a
    maker's recommendation for a rotating inner ring: heuristic, and labelled so).
  Deviations that are not tabulated are refused with the reason ("Shaft deviation 'c' is not tabulated here").

WHAT EACH PROCESS HOLDS (starting hypotheses; a shop's or a printer's own numbers win, and are then specified)
  Process                     Holds about          So for a fit
  CNC milling and turning     ±0.05 mm general,    ISO 286 fits as drawn; reamed or bored for H7
                              IT7 on a bored hole
  sheet metal, laser cut      ±0.1 mm on the cut,  slots and tabs with 0.1-0.2 mm per side; never an ISO fit on a
                              more across a bend   dimension that crosses a bend
  injection moulding          ±0.1 mm, more on     fits on steel-safe features; draft on every wall of the fit
                              large sizes
  FDM printing                ±0.1 to 0.2 mm       clearance per side from the table below; ream or drill to size
                                                   for a true H7; a coupon before the part (fit-calibration)
  SLA, SLS, MJF               ±0.1 mm typical      clearance per side 0.1-0.2; holes print undersize
  The checks and the tolerance stack use the printer's calibration when there is one, else FDM ±0.2 mm, assumed.

PRINTED CLEARANCES, PER SIDE (FDM, 0.4 mm nozzle; assumed until a coupon of this printer and material confirms)
  press fit, a magnet or bearing pushed in       0.05-0.10
  snug location, removable by hand               0.10-0.15
  sliding, a lid or a drawer                     0.20-0.30
  free running, a pin in a hole                  0.25-0.35
  print-in-place, two bodies printed together    0.35-0.50
  Per side c means hole = shaft + 2c. A "0.3 mm gap" with no word is ambiguous: write "0.3 mm total (0.15 per side)".
  Horizontal holes print oval and small, vertical ones round and slightly small: a clearance proved on one does
  not carry to the other.

HOLES FOR SCREWS (never typed: read from the standard)
  Clearance holes, ISO 273 medium:  M2 2.4   M2.5 2.9   M3 3.4   M4 4.5   M5 5.5   M6 6.6 mm
  On a design that exists, one feature in the source:
    add_feature(project, kind="hole", picks=[{"at": [x, y, z]}], standard="clearance", size="M4", fit="normal")
        fit close | normal | loose; style plain | counterbore | countersink; depth 0 = through
    add_feature(project, kind="hole", picks=[...], standard="tapped", size="M4")      the ISO tap drill
    add_feature(project, kind="hole", picks=[...], standard="iso286", nominal=6, fit="H7")
        -> "Added Ø6 H7 hole: Ø6.006 mm through" (mid-tolerance; limits 6.000-6.012 in the result)
    standard_part(action="place", project=..., spec=..., at=[x, y, z])   the part, its hole and its fit check
  In code (form.parts; cutters open at z = 0 going down):
    parts.screw_clearance("M3", 10)  -> hole 3.4, counterbore 5.98 x 3.2 for the socket head
    parts.heat_insert_pocket("M3")   -> hole 4.0, depth 6.7, boss_min_d 7.2
    parts.bolted_joint("M3", clamp=4, into="insert")  -> both cuts and a stock screw length
  A hole added by a pick can thin a neighbour: read the proof sheet and analyze(map="thickness") afterwards.

PARAMETERS THAT STAY HONEST
  Param("cell_h", "Cell height", 20.0, 10, 39, 0.1, "mm", "brief", "cell", "Cell datasheet, p. 2", "specified")
  Param("clearance", "Clearance per side", 0.25, 0.1, 0.6, 0.05, "mm", "interface", "bay")       # assumed
  Param("elephant", "First-layer relief", 0.3, 0, 0.6, 0.1, "mm", "process", "bay")              # assumed
  * brief = a fact about the world; interface = how parts meet; process = how it is made. A fit is brief +
    interface, never one blended number.
  * A measured value comes from the person: ask_measurement(project, param, question, where=..., tolerance_mm=...)
    asks, and commits the answer with the instrument. Calipers read to about ±0.05 mm; a ruler or a photo is not
    a measurement of a fit.
  * commit_change(project, values, provenance={"cell_h": {"source": "specified", "note": "datasheet rev C"}})
    records a source with a change. sigma (mm) feeds the fit model and the stack.
  * Derive the mating size in code (cavity = nominal + 2 * clearance) and report it in derived(), so the drawing
    and the checks show the number that will be made.

TOLERANCE STACK FROM NUMBERS (dimensions the person gives; no design)
  tolerance_stack(rows=[{"name": "Pocket", "nominal": 22.30, "tol": 0.08, "sign": 1},
                        {"name": "Bearing", "nominal": 7.00, "tol": "+0/-0.12", "sign": -1}, ...], spec=[0.05, 0.45])
  * sign +1: the dimension opens the gap; -1: it closes it. tol: ±t, [lower, upper] deviations, "+0/-0.12", or
    plus= and minus=. dist per row: normal (±3 sigma = tol, default) or uniform.
  * Returns worst case, RSS, Monte Carlo, Cpk, each row's share, can_go_negative, and fix: the nominal change that
    centres the gap (per row), or the tolerance to remove (one row alone, or all alike). files: report.md,
    stack.csv, histogram.png, input.json (with project=, beside the design). Quote them; do not redo the arithmetic.

TOLERANCE STACK (a gap between two faces, across parts)
  tolerance_stack(project, a={"at": [x, y, z], "part": "cell"}, b={"at": [x, y, z], "part": "bay"},
                  tolerances={"cell_h": [-0.2, 0.3], "bay_h": 0.2}, spec=[0.1, 1.2])
  * a and b are points on the two faces as built (the frame measure and analyze_selection use). The direction
    defaults to face A's outward normal.
  * The loop is found from the declared mates: no Mate between the parts along the direction, no loop. Declare a
    Mate (contact, slip, pin, press, thread, snap) for every pair that touches by design.
  * Each parameter's effect on the gap is measured by rebuilding the CAD (finite differences), so angles count.
  * Tolerances, first that applies: the ones you pass ({param: ±t or [lower, upper]}), the drawing's ISO 286 fits,
    a parameter's provenance sigma, the drawing's ISO 2768 class, the process, else ISO 2768-m, assumed. Every
    contributor comes back with its evidence and the rule that set it.
  * spec=[LSL, USL] is what the gap must stay within; the default lower limit is 0, assumed.
  * t_min, t_max in °C add the gap over temperature from each part's sourced expansion; a part without one needs
    alpha={part: 1/K}. It is never assumed.
  Read: headline; worst_case (min, max: every contributor at its limit at once); rss (statistical, independent
  contributors); monte_carlo (seeded) with out_of_spec; capability.cpk; contributions (percent of variance);
  suggestions (what halving a tolerance buys). save=True keeps it with the design; get_tolerance_stack reads it.
  Worst case below the lower limit means some assemblies will not go together: move the nominal or tighten the
  largest contributor. Cpk under 1.33 on a gap that matters is not capable; say so.

WORKED STACK (built as written)

```python
from build123d import Align, Box, Pos
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Assembly, Mate, Param, Part

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Battery bay", "A cell that seats on the floor of a bay; the gap to the bay's roof must stay open."
    solids = 2
    params = [Param("bay_h", "Bay inner height", 20.6, 15, 40, 0.1, "mm", "interface", "bay"),
              Param("cell_h", "Cell height", 20.0, 10, 39, 0.1, "mm", "brief", "cell", "Cell datasheet", "specified"),
              Param("wall", "Wall", 3, 2, 6, 0.5, "mm", "form", "bay")]

    @feature("Bay")
    def bay(self, v, body):
        outer = Box(50, 30, v["bay_h"] + 2 * v["wall"], align=A)
        return outer - Pos(0, 0, v["wall"]) * Box(44, 31, v["bay_h"], align=A)

    @feature("Cell", parts=1)
    def cell(self, v, body):
        cell = Pos(80, 0, 0) * Box(40, 26, v["cell_h"], align=A)          # modelled beside the bay
        return craft.parts(bay=body, cell=cell)

    def assembly(self, v):
        return Assembly(
            parts=[Part("bay", "Bay", (0, 0, 1)),
                   Part("cell", "Cell", (80, 0, 1), move=(-80, 0, v["wall"]), explode=(0, -60, 0),
                        note="Slide the cell in until it sits on the floor.")],
            mates=[Mate("cell", "bay", "contact", 0.0, "Cell on the bay floor")])
```

  Two parts need a brief with "two-part" and a plan that declares parts and clearances before create_design.
  The checks then read "Parts do not overlap when assembled: 0 mm³" and "Cell on the bay floor: contact fit: 0 mm".
  tolerance_stack(project="battery-bay", a={"at": [80, 0, 20], "part": "cell"}, b={"at": [0, 0, 23.6], "part": "bay"},
                  tolerances={"cell_h": [-0.2, 0.3], "bay_h": 0.2}, spec=[0.1, 1.2])
    -> "gap 0.600 mm; worst case 0.100 to 1.000, RSS 0.230 to 0.870; Cpk 1.41"
       contributors: Cell height 61 % of the variance, Bay inner height 39 %; loop cell -> bay through the seat
       suggestion: halve the cell height's tolerance -> Cpk 1.91 (computed; its cost is a rule of thumb, assumed)
  Reading it: the worst case just meets the 0.1 mm lower limit; the cell, a bought part, is the larger contributor
  and cannot be tightened, so the honest fix is 0.1 mm more bay height, then the stack again.

ON THE DRAWING
  drawing(project, sheet="A3") dimensions size parameters from the B-rep, each at most once, and reports how many
  it bound (report.completeness) and, for each one not shown, what it drives. What the person states goes in spec
  and is stored with the design:
    spec={"general": "m",                                              # ISO 2768 class for untoleranced sizes
          "fits": [{"class": "H7", "at": {"feature": "bore", "cylinder": True, "d": 30}}],
          "datums": [{"letter": "A", "at": {"feature": "disc", "normal": [0, 0, -1]}}],
          "gdt": [{"type": "position", "value": 0.1, "datums": ["A"], "at": {"feature": "holes", "cylinder": True, "d": 5.2}}],
          "surface": [{"ra": 1.6, "at": {"feature": "bore", "cylinder": True, "d": 30}}]}
  A position frame needs its datums to locate the feature: give the planar datums that locate it (for a bore
  through a block, A the mounting face, B and C two side faces). The drawing then writes boxed (basic)
  dimensions from B and C to every axis the frame controls, drops the toleranced pitch and location sizes of that
  feature, and hangs the frame under the feature's size callout; report.basic says what was located and what
  could not be. A note "Material: ..." fills the title block when the design has no material.
  GD&T is drawn only where declared: do not invent datums or tolerances the person did not ask for. export_pmi
  writes STEP AP242 with that PMI and reads it back. check_drawing compares a person's drawing with the part;
  a digit you cannot read is marked unsure, never guessed.

SAY IT RIGHT
  "Ø8 H7/g6: clearance 5 to 29 µm at 20 °C (ISO 286, specified)."   "0.25 mm per side, assumed; print a coupon."
  "Worst case 0.10 mm, Cpk 1.41 with the tolerances given."        Never: "it will fit."
