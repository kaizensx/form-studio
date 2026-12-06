DESIGN FOR A PROCESS (purpose "model"): CNC, sheet metal, flat cutting, moulding

SET THE PROCESS FIRST
  create_design(..., purpose="model", process="cnc" | "sheet_metal" | "laser" | "injection" | "casting" | "render" |
                "cad" | "other")       or, on a design that exists, set_print_setup(project, purpose="model", process=...)
  The checks then name the smallest feature that process holds, and print checks are not run. Do not mention
  printers, slicers, filament or print orientation.
  design_rules(process="cnc", material=...) with no project returns the rules to design to, each with its
  published source; with a project it checks them on the design's parameters and scores the result.

WHICH PROCESS (when the person has not said; say that you chose, and why)
  The part is ...                                          Usually                 Because
  a block or housing in metal, a few to a few hundred      CNC milling             no tooling; cost is machine time
  round, a shaft, a bush, a knob in metal                  turning                 model it as a revolve
  a bracket, a panel, a chassis, a cover in metal          sheet metal             fast, cheap, stiff when bent
  a flat plate, a gasket, a face panel                     laser, waterjet, router one profile, no bends
  a plastic part in the hundreds or more                   injection moulding      tooling repaid by the count
  one to a few dozen plastic parts, shape free             printing                no tooling (fdm-engineering)
  cost_compare gives the crossover quantities for the design in hand; quote those, not a rule of thumb.

CNC (3-axis unless the person has more)
  Design
  * Inside vertical corners take the cutter's radius: make it a parameter (group "process") a little above the tool
    radius, and at least a third of the pocket's depth. Round the cutter, not the cavity: fillet the pocket tool
    before the cut.
  * Everything reachable from as few directions as possible; each direction is a setup. Pockets open to the top.
  * Depth: pockets no deeper than about four tool diameters; holes at standard drill sizes, depth within the
    rule's ratio; walls above the rule's minimum (metal and plastic differ).
  * No texture, no knife edges, no undercuts on 3 axes. Outside corners may be sharp; chamfers are cheap.
  Check and make
    manufacturability(project, process="cnc", options={"tool_d": 6, "material": "metal"})      axes: 3 | 4 | 5
      rows: cnc.access, cnc.corner_tool, cnc.corner_depth, cnc.reach, cnc.wall, cnc.hole_depth, cnc.hole_min,
            cnc.hole_drill, cnc.setups. findings give the place; fixes the proposed edits.
    apply_fix(project, process="cnc", fix="corner_radius", options={...})    apply=False previews; fixed is true only
      when the check passes on the new head; a fix that worsens another rule is a trade and is not applied unless
      accept_trades.
    cam_plan(project, tools=["6mm-flat", "4.5mm-drill"], material="aluminum")
      operations from the shape, speeds and feeds from cited tables: end mills by chip load, drills by feed per
      revolution (peck when deeper than 3 x D), chamfer mills at their effective diameter; "assumed" lists what has
      no source (plunge rates, a tool's stick-out, a material with no row, the machine's limits). Each assumed item
      blocks a release. machine={name: "haas-vf2"} takes a machine's published limits; {kind: "router"|"vmc",
      rapid, max_rpm, travel: [x, y, z], ...} sets them by hand; with neither, a VF-2's limits are assumed and
      machine_assumed says so. The clearing stepdown is held to the material (half the diameter in steel).
      "unreached" lists every feature no setup reaches (an underside pocket, a side hole) with proposed_setups: add
      them (setups=["+Z", "-Z", "+X"]).
      workholding: "auto" (default) on a machining centre machines the top, then turns the part over and faces its
      underside (setup 2), held by its own sides; the blank gets the skin that needs under the part (stock
      margin_bottom, or the extra of stock size) and the outline is cut round the part into that skin, no tabs. "one"
      (or "tabs") is a single setup with the outline cut through on tabs, on a plate or spoilboard; a router and a
      part with no straight side to hold get that. Each setup's workholding.text says what holds it, where and how
      deep the cuts go below the blank. The vise keeps 3 mm clear under a chamfer cut along a gripped edge and
      grips lower when it must; with no room left to grip, the plan clamps the part to a plate and says why.
      stock: not given is a sawn blank 3 mm larger a side, outline machined all round; {"margin_xy": 0} is a
      cut-to-size blank. Wide faces get a face mill (yours, else one from the library, marked assumed;
      face_mill: "off" faces with the end mill). Every drilled hole is spotted first with a spot drill or pointed
      chamfer mill from the tools (spot: false leaves it out; with no such tool the plan says so).
    cam_post(project, machine="grbl" | "linuxcnc" | "fanuc" | "haas" | "marlin")
      writes the G-code, reads it back as that controller would and runs it on a stock model: gouge, leftover,
      rapids through stock, holder collisions, cycle time. Always "simulated, not proven on a machine". The verdict
      fails on leftover beyond leftover_tolerance, on an unreached feature and on a move beyond machine.travel.
      The programs of every setup (one file per tool on grbl and marlin) and setup-sheet.md are delivered to the
      design's outputs/cam/ folder, named <design>_rNN_...; the result's delivered lists them. Quote the paths whole.
    cam_simulate(project) says whether that simulation is still current after a change.

  Worked block (built as written)

```python
from build123d import Align, Axis, Box, Cylinder, Pos, fillet
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Sensor block", "A milled block: one pocket from the top, corners at the cutter radius."
    params = [Param("w", "Width", 60, 30, 150, 1, "mm", "form", "block"),
              Param("d", "Depth", 40, 20, 100, 1, "mm", "form", "block"),
              Param("h", "Height", 20, 8, 50, 0.5, "mm", "form", "block"),
              Param("pocket_depth", "Pocket depth", 12, 2, 30, 0.5, "mm", "interface", "pocket"),
              Param("corner_r", "Pocket corner radius", 4.0, 0, 10, 0.1, "mm", "process", "pocket",
                    "Above the 3 mm radius of a 6 mm end mill, and a third of the pocket depth.")]

    @feature("Block")
    def block(self, v, body):
        return Box(v["w"], v["d"], v["h"], align=A)

    @feature("Pocket", role="interface")
    def pocket(self, v, body):
        tool = Box(v["w"] - 16, v["d"] - 16, v["pocket_depth"] + 1, align=A)
        if v["corner_r"] > 0:
            tool = fillet(tool.edges().filter_by(Axis.Z), v["corner_r"])
        return body - Pos(0, 0, v["h"] - v["pocket_depth"]) * tool

    @feature("Mounting holes", role="interface")
    def holes(self, v, body):
        for x in (-v["w"] / 2 + 4, v["w"] / 2 - 4):
            body = body - Pos(x, 0, 0) * Cylinder(2.25, v["h"] + 1, align=A)
        return body
```

    With corner_r = 0 (sharp pocket corners), manufacturability(process="cnc", options={"tool_d": 6, ...}) returned
    "CNC machining: fail (2 fail, 2 warn)": cnc.access (149 mm² no setup reaches) and cnc.corner_tool (0 against
    3 mm), with the fix "Internal vertical corners raised to the Ø6 mm tool's radius 3 mm or more (8 sharp edges
    filleted)". The design has the parameter, so the fix is one value: commit_change(values={"corner_r": 4.0}).
    Checked again: every corner and access row passes; one warn stays (hole depth 4.4 x its diameter, warn above
    4). Say the warn; do not hide it.
    cam_plan with a 6 mm flat end mill and a 4.5 mm drill in aluminum, then cam_post(machine="grbl"): a 1969-line
    program, simulation verdict pass, gouge 0.006 mm, cycle time 4 min 6 s on assumed machine limits; simulated,
    not proven on a machine.

SHEET METAL
  Design
  * One thickness everywhere: the stock gauge the shop or service lists, not a round number (2.0 mm aluminum is
    not offered where 2.032 mm, 0.080 in, is).
  * Flat faces joined by cylindrical bends. Inside radius about the thickness, as a "process" parameter; model the
    bend as a quarter ring so the solid is what is made.
  * Holes and slots clear of bends and edges (the checks give the distances); flanges long enough for the die.
  * No fillets across the thickness, no second thickness, no formed features (louvres, dimples): they are named
    as what cannot be unfolded.
  Check and make
    flat_pattern(project, options={"material": "al_5052_h32" | "al_6061_t6" | "steel_mild" | "steel_304" | "copper"})
      unfolds with a bend allowance whose K-factor is DIN 6935 from each bend's r/t by default (k= for the shop's
      own value; method="table" for the generic table, a rule of thumb), folds it back and compares with the solid
      (verify.max_mm against 0.01 mm), and writes the DXF (CUT, BEND_UP, BEND_DOWN, BEND_ZONE tangent lines, ETCH,
      NOTES with K, its source, BA and BD per bend) and the flat blank as STEP, both also in the design's outputs
      folder ("document"). Quote their paths whole. kind="profile" with kerf= is the outline of a flat part for
      laser, waterjet or router.
    manufacturability(project, process="sheet_metal", options={"material": ...})   unfold, fold back, flange length,
      hole to edge and to bend, hems.
    bend_order(project)        an order a press brake can form, with a stated tool model; its limits: a 2D
      cross-section, no springback.
    cut_file_check(project=..., process="laser" | "waterjet" | "router", options={"t": 2})   or path= for a DXF
    service_preflight(project, material="al_5052_h32")     against a cut service's dated tables; each row ✅ ❌ ❓
      with the page and the date it was read. Nothing is uploaded and nothing is ordered. service_specs fetches
      the service's current tables only when the person asks.

  Worked bracket (built as written)

```python
from build123d import Align, Box, Cylinder, Pos, Rot
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param, RecipeError

LO = (Align.MIN, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Angle bracket", "A bent sheet bracket: one thickness, one bend, holes clear of the bend."
    params = [Param("t", "Sheet thickness", 2.0, 0.8, 4, 0.1, "mm", "process", "base"),
              Param("r", "Inside bend radius", 2.0, 0.5, 6, 0.1, "mm", "process", "bend"),
              Param("a", "Base flange", 40, 15, 120, 1, "mm", "form", "base"),
              Param("b", "Upright flange", 30, 15, 120, 1, "mm", "form", "upright"),
              Param("w", "Width", 30, 12, 100, 1, "mm", "form", "base"),
              Param("hole_d", "Hole", 4.5, 2.5, 9, 0.1, "mm", "interface", "holes")]

    def constraints(self, v):
        if v["r"] < v["t"] * 0.5:
            return [RecipeError("The bend is tighter than half the thickness.", "bend",
                                "Use an inside radius of at least the sheet thickness.", ["r", "t"])]
        return []

    @feature("Base")
    def base(self, v, body):
        return Box(v["a"], v["w"], v["t"], align=LO)

    @feature("Bend")
    def bend(self, v, body):
        R = v["r"] + v["t"]
        ring = Rot(90, 0, 0) * (Cylinder(R, v["w"]) - Cylinder(v["r"], v["w"] + 1))
        quarter = ring & (Pos(-R / 2, 0, -R / 2) * Box(R, v["w"], R))
        return body + Pos(0, 0, R) * quarter

    @feature("Upright")
    def upright(self, v, body):
        R = v["r"] + v["t"]
        return body + Pos(-R, 0, R) * Box(v["t"], v["w"], v["b"], align=LO)

    @feature("Holes", role="interface")
    def holes(self, v, body):
        R = v["r"] + v["t"]
        body = body - Pos(v["a"] - 10, 0, 0) * Cylinder(v["hole_d"] / 2, 3 * v["t"])
        return body - Pos(-R, 0, R + v["b"] - 10) * Rot(0, 90, 0) * Cylinder(v["hole_d"] / 2, 3 * v["t"])
```

    flat_pattern(options={"material": "al_5052_h32"}): flat 74.18 x 30 mm, one bend B1 of 90° up, r 2.0, K 0.33,
    allowance 4.178 mm; folded back within 0.01 mm (verify pass). manufacturability(process="sheet_metal"):
    "Sheet metal: pass (8 rules pass)". bend_order: feasible, B1. cut_file_check(laser, t=2): "pass (10 rules pass)".
    service_preflight(material="al_5052_h32"): fail, "Thickness offered": 2.0 mm is not listed, nearest 2.032 mm
    (0.080 in). The geometry was right and the stock was not: set t to the listed gauge and run it again.

INJECTION MOULDING
  Design: one pull direction; draft on every wall along it (more on textured faces); walls even and inside the
  resin's range, ribs thinner than the wall they stiffen; no undercut unless the person accepts a side action;
  generous inside radii.
    manufacturability(project, process="injection", options={"resin": "abs", "pull": "auto"})
      rows: injection.undercut, injection.draft, injection.wall_min, injection.wall_max, injection.projected_area,
      injection.depth, injection.tonnage. On the block above it returned "fail (1 fail)": draft 0° against 0.5°,
      with the fix "Draft 2° on every face along the pull +Z, about the parting plane at 0 mm" (apply_fix).
    analyze(project, map="draft", pull="+z", min_draft=1.0) draws it; normals only, so it does not find hidden
    undercuts. Say so.

COST (when the person asks, or to choose a process)
  cost_compare(project, quantities=[1, 10, 100, 1000]) -> the cheapest process at each quantity, switches (for the
  block: "Injection moulding costs less per part than FDM printing from about 532 parts") and every crossover with
  its arithmetic. estimate_cost(project, process=, quantities=) is one process in detail. Each line shows its
  formula and evidence: sourced, specified (the person's rates, cost_rates), assumed, computed or simulated.
  It is a quote-style estimate for comparing designs and processes, not a quote: use those words.
  * Material: options.fdm.material, options.cnc.stock, options.injection.resin. Every common material has its own
    sourced price (cost_rates lists them); never give one material's price under another's id.
  * Deliverables: the outputs folder gets the report, the lines CSV, the cost curve (CSV and PNG chart, crossovers
    marked, the published mould range as a band) and the sensitivity table. Quote the top sensitivity rows.
  * Mould: the geometry model in today's prices, beside the published low/typical/high tool price (mould_range).
    A small part's tool is a simple tool plus each side action, counted as the tool parts that move (one slide per
    side of the tool, one lifter per region); an undercut under 4 mm² is noted, not priced. The "Side actions" line
    says how the count was made: quote it.
  * A part that fails moulding (thick sections, no draft): redesign lists the changes. Build the cored, drafted
    variant as its own design, check it (manufacturability, injection), then cost_compare(project, variants=[id]).

DRAWING AND HAND-OFF
  A machined or bent part goes out with a drawing: drawing(project, sheet="A3", spec={...}) with fits and GD&T only
  where the person states them (design_guide(topic="tolerances")). STEP is the geometry authority; the DXF, the
  G-code and the drawing are derived from the same revision and say which.

SAY IT RIGHT
  "CNC check with a 6 mm cutter: all corner and access rules pass; one warn, hole depth 4.4 x diameter."
  "Flat pattern 74.2 x 30 mm, folded back within 0.01 mm (computed); K = 0.325 from DIN 6935 at r/t = 1, your
  shop's value would replace it."     "Program simulated on grbl: no gouge or collision; not proven on a machine."
  Never "ready to machine", "the shop will accept it" or a price as a fact.
