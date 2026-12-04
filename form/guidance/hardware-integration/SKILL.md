---
name: hardware-integration
description: Design purchased hardware into a Form Studio part — screws, nuts, heat-set inserts, threads, magnets, bearings, motors, rails, boards — from the standards' tables and makers' datasheets, with the matching hole, pocket or seat, and a parts list. Use when a part is fastened, threaded, carries an insert, a magnet or a bearing, mounts a bought component, or needs a bill of purchased parts.
---

# Hardware integration

FORM tools: `standard_part()`, `catalogue_parts()`, `add_feature()`, `redefine_feature()`, `calculate()`, `bom()`, `read_document()`,
`design_guide()`, `edit_design()`, `slice_test_piece()`, `render()`, `measure()`, `board_schematic()`, `board_place()`, `board_route()`,
`board_check()`, `board_fab()`.

Never type a screw, insert, bearing or thread dimension. Read it from the table, or from the maker's drawing.

1. Identify the exact standard and size (ISO 4762 M3×10, a named insert, a 608 bearing). Three sources, in order:

   | The part is | Call | You get |
   |---|---|---|
   | a standard fastener or bearing | `standard_part(action="search", query="m3 socket")`, then `action="place"` | the part on a hole or face, its hole, counterbore or seat cut as a feature, the fit checked, a parts-list row |
   | maker hardware (steppers, rails, T-slot, boards, servos, fans, switches) | `catalogue_parts(action="search" / "describe" / "place")` | dimensions with their document and date, the mating cut, a picture over it |
   | something else with a datasheet | `read_document()` | the drawing as images: record head envelope, hole and engagement as **specified** parameters, the source in the parameter doc |

2. Size the joint when it carries load: `calculate(calculator="fastener", inputs={...})` (screw size from the load,
   preload, tightening torque, thread stripping, or an insert boss). Quote each value as computed, specified or
   assumed, and what it left under `not_computed`.
3. A hole on a design that exists: `add_feature(kind="hole", picks=[{"at": [x, y, z]}], standard="clearance",
   size="M4", fit="normal")`, `standard="tapped"` for the tap drill, `style="counterbore"` or `"countersink"`;
   `add_feature(kind="boss", at=, normal=, size="M3", hole="insert")` for a boss with its insert pocket.
   A hole that is already there changes standard in place: `redefine_feature` with change={"standard":
   "clearance" | "tapped" | "iso286" | "plain", "size": "M4", "fit": "normal", "style": "counterbore"}; the sizes
   come from the standard, with the source in each parameter's doc. Never retype a diameter to change a screw size.
4. In code, `form.parts` (the cad-core contract lists every call): `parts.bolted_joint(size, clamp, into=...)` cuts
   the clearance and counterbore, the insert pocket, nut trap or tap hole, and picks a stock screw length with
   enough engagement; `joint.hardware(qty, after=...)` and `parts.bearing("608").bom()` give BOM rows that carry
   the standard and a computed mass. Lead screws (`trapezoidal_thread`), bottle caps (`bottle_thread`), sprockets
   and chain (`sprocket`, `chain_drive`) and stock pipe (`pipe_socket`) come from published standards too.
   Exemplars: `lead_screw_axis`, `chain_drive`, `bottle_pipe_adapter`.
5. Threads. A modelled thread pair needs the same nominal major diameter on both parts and its play in
   `clearance=` only (preflight refuses a pair that barely engages); declare `Mate(kind="thread", axis=, origin=)`
   so it is checked as a thread. Printed threads suit pitch 1 mm and up; below that use a tap, a heat-set insert or
   a self-tapping pilot. Real fasteners beat tiny printed replicas for repeated service.
6. Inserts: the insert maker's hole size, a boss of at least the published minimum (`["boss_min_d"]`), sized for the
   load path around it, not just the hole. Magnets and bearings: a press fit needs a coupon when printed (see
   fit-calibration); state per-side clearance.
7. Assembly access: every fastener reachable with a real tool, in an order that works (`Hardware(..., access=...)`
   is checked). Render the assembled state.
8. The parts list: `bom(project)` by designation with quantity, material and mass. Add a supplier's part number only
   when the person gives it, or from a page at a link they gave (`bom(action="add_supplier", url=...)`). Never
   invent SKUs, prices or links.

9. Boards (KiCad): `board_schematic(action="symbols", query=)` looks up symbols in the KiCad libraries beside the
   KiCad that runs (`form install kicad` or Settings › Modules installs one); with no libraries, its message says
   how to get them. Without KiCad, say so in the first line of the reply and offer to install it
   (`install_software("kicad")`); never make an enclosure around an imagined board without saying that the board
   is assumed and that no board exists yet.
   Order: schematic → `to_board` (add mounting holes: `MountingHole:MountingHole_3.2mm_M3` near the corners, so
   the lid screws through them) → `board_import` (the enclosure and the board drawn inside it) → `board_place`
   and `board_route` with project= (the enclosure follows a placement by itself while its code is the generated
   one; the result's "enclosure" says what happened) → `board_check` → `board_fab`. Route with net classes:
   `board_route(net_classes={"Power": {"track_width": 0.8, "nets": [...]}}, fab="jlcpcb")`. Read board_import's
   "faces": every button, LED, IR emitter or receiver, sensor, display, knob and connector gets its opening from
   it; a part named oddly is marked with `faces={"U4": {"kind": "led"}}`, a direction with `{"looks": "+y"}`.
   Render the assembled and exploded views and look: the board must be in the box. After `board_place` or
   `board_route` changes the board, run `board_check` and `board_fab` again: each fab export starts from an empty
   folder and lists what it wrote; the BOM needs the schematic (`board_fab(schematic=...)` when it was not beside
   the board).

After placing hardware, read the proof sheet and the thinnest wall: a new hole can thin its neighbour.
