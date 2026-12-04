# Boards and enclosures

Bring a circuit board and the agent designs an enclosure for it, for the request: where it goes and how it is used.
Form Studio gives it the board's facts, a fit contract and a skeleton, never a template, and checks whatever it
writes against the board on the solids, at every revision. When the board changes, the code is kept and the checks
say what no longer lines up, which opening or standoff moved and by how much.

```
form board import board.kicad_pcb                       # the board's facts, the fit contract, a skeleton (no design)
form board check <project>                              # the board against the enclosure, DRC/ERC, fab limits
form board import board-v2.kicad_pcb --project <project> # the board changed: the checks say what moved
form board fab <project>                                # Gerbers, drill, pick-and-place, BOM, board STEP (Board module)
```

MCP: `board_import`, `board_check`, `board_fab`. The Bench lists **Board and enclosure**, **Board checks** and
**Board fab files** for a design with a board. The code is `form/board/`. The board itself (schematic, placement,
routing) is designed with `board_schematic`, `board_place` and `board_route`: see
[K2](#k2-schematic-placement-and-routing) below.

## Reading a board

| File | Read by | What comes out |
|---|---|---|
| `.kicad_pcb` board file (format versions 5 to 9) | Form Studio's own S-expression parser (`form/board/sexpr.py`); no module needed | outline and its holes and cut-outs (`Edge.Cuts`, arcs included), thickness, every footprint with its courtyard (pads when it has none), side, rotation and the height its footprint states, mounting holes, keep-out zones, track widths, vias, pad drills and annular rings |
| `.kicad_pro` project file beside it | JSON | the board's own rules: minimum clearance, track width, net classes |
| IDF 3.0 `.emn` with its `.emp` | `form/board/idf.py` | outline (arcs included), thickness, drilled holes, placed parts with outline and height from the library |
| A board STEP (`step=`) | the kernel (`op_board_step`) | each part's height, measured over its courtyard; the STEP moved into the enclosure for drawing |

IPC-2581 is not read yet; export IDF or the `.kicad_pcb` instead.

**The board frame.** Millimetres; x right, y away from the viewer seen from the top (the board file's y points down, so it is
negated), z up from the board's underside; origin at the centre of the outline's bounding box. The board model
keeps where that centre is in the file, and a board imported again into the same design is placed in the first
import's frame, so a connector that moved reads as moved.

**Heights are never guessed.** They come from a footprint property (`Height`, `Component Height`, `3D Height`,
`Max Height`), an IDF library, a board STEP, or the person (`heights={"C1": 10.5}`). A part without one is "not
checked" against the lid, never a pass. With the Board module installed its own STEP export is used by default (`use_kicad_step=False` skips it).

**Mounting holes** are mounting-hole footprints, non-plated holes of 2.1 mm and more, and round holes in the outline.
Each gets the largest metric screw whose ISO 273 close clearance hole fits it (Ø3.2 takes M3).

**Connectors** are footprints whose reference starts with J, P, CN, CON, USB or X (and a connector-like library name,
or J, USB, CN). Each mates through the board edge its courtyard comes within 2.5 mm of (overhangs included);
further in, it mates from above. The plug's envelope is the USB Type-C specification's overmold maximum
(12.35 × 6.5 mm, specified) for a USB-C receptacle, otherwise the connector's face plus 1.5 mm per side, marked
assumed. `connectors={"J2": {"side": "+x", "plug": [w, h]}}` overrides both.

## The enclosure

`board_import` makes no design and no shell. It returns what an enclosure for the board must respect, in the board
frame, and a skeleton the agent designs the enclosure on (`form/board/skeleton.py`):

| Returned | What it holds |
|---|---|
| `facts` | mounting holes with the screw that fits, the heat-set insert pocket and the clearance hole (from the tables); each connector's plug envelope and the wall it mates through; the board's keep-outs; each courtyard with its height; the tallest part on each side |
| `faces` | every part the person sees, presses or plugs in, from `form/board/model.py` `faces()`: buttons, LEDs, IR emitters and receivers, light sensors, displays, knobs, connectors from above, sound and air vents, radio modules (keep metal away), batteries (reached with the lid off), each with where it looks |
| `contract` | one requirement per row `board_check(what="fit")` measures, with its numbers |
| `skeleton` | a FeatureDesign source with `BOARD` (the board constant, named with its SHA-256), `FIT` (the contract's words), `openings()` and `extent()` (where to open and how big, as data), `board_layout()` (where the board sits and which part holds it), `std_parts()` (an insert under each hole) and no geometry |

The agent designs the enclosure for the request (a handheld remote, a wall box with keyholes, a DIN-rail case with
its 35 mm clip, a windshield mount, a desk stand) as its own features on the skeleton, and creates it with
`create_design`. The board comes into that design by the `BOARD` in its code (it waits under
`<data>/.cache/board-import/<sha>/` until then; `board_import(file, project=...)` attaches it to a design later). From
then on it is drawn in the part `board_layout()["board_part"]` names (`<project>/board/board-view.json`: solder mask,
component bodies, from the board STEP when there is one, otherwise a block per part of known height, connector
shells, tracks and pads), follows that part assembled and pulled apart, is in every render, in the GLB export (nodes
`board_*`, each material its own) and in render_photo, and is not printed; it is drawn again when the design moves it. It is also kept as a reference part (`board.step`) a design can read.

`FIT` says how the design reaches each face and holds the board, and the agent changes its words when its design
does it differently: a face is `"open"`, `"press"` (a hole, or a post or membrane within `press_max` mm of a
button's actuator), `"pipe"` (a light pipe it models), `"lid_off"`, `"no_metal"` (a radio) or `"covered"` on
purpose; `support` is `"standoffs"`, `"pins"`, `"slots"` or `"ledge"`; `access` is where the board's screws are driven
from. `faces={"U4": {"kind": "led"}}` or `{"looks": "+y" | "up" | "none"}` corrects the face model.

`board_place` and `board_route` never rewrite the enclosure's code. They change the board model, measure the fit
again on the solids, and report the misfits with what moved (`moved`: which mounting hole, opening or face, by how
many mm, against the `BOARD` the code was written for) and `board_constant_edit`, the `edit_design` op that puts the
board as it is now into `BOARD`; the agent applies it and follows what moved. `board_import(file, project=...)` does
the same for a changed board file.

### The generic starting point

`board_import(..., starting_point=True)` (CLI `--starting-point`) writes Form Studio's generic enclosure
(`form/board/enclosure.py`) as a design, or over the project's code: a rounded box, the board on standoffs with
inserts (or a ledge), an opening at each connector and part the person uses, a flush lid with a lip, screwed through
the board's own holes with countersunk screws or snapped on. It knows nothing of the request, says so in its result
(`generic`), and is never the default.

## The checks

**Board and enclosure** (`board_check what="fit"`): the board as it is now in the project against the head
revision's solids, put together by the design's `assembly()` in the frame of the part that holds the board, and held
to its `FIT`. It works on any enclosure that has `board_layout()`. Every row is computed on the B-rep in the kernel
worker (`form/board/fit.py`); `misfits` lists the rows that fail, each with what moved since the design's `BOARD`.

| Row | How |
|---|---|
| Board to enclosure | the board's slab (outline, holes, cut-outs) against the walls at its height: overlap volume and the smallest gap |
| Standoff under each hole | point tests: material under the hole's ring, nothing above the board's underside, a pocket under the hole (`support: "pins"`: a pin up through the hole) |
| Board held (`slots`, `ledge`) | material just under the board's edge at 12 points, on at least two sides |
| Connector plug | the plug's envelope swept 30 mm out from the connector's face, intersected with the box and the lid as assembled; the opening's centre tested open mid-wall and the wall tested solid just beyond the plug and its clearance; the distance the plug must reach from the outer face |
| Faces | each part the person uses, reached as `FIT` says: a column over its face (the body of an LED, a knob's shaft, the middle of a display) clear to the outside; a side-looking part's face (round for a round LED) swept 30 mm through its wall; a button through a hole or with material within `press_max` (2 mm) over its actuator (whether a tab flexes is not checked); 5 × 5 straight paths out over a buzzer or an air sensor; no mounting hole within 10 mm of a radio module |
| Parts against the enclosure | each part of known height as its courtyard extruded, against the enclosure as assembled; the closest gap to what covers the board |
| Screwdriver | a path straight down to each board screw (the pan head's diameter from the tables, + 0.5 mm per side, assumed for the driver), against the parts and the box |

**Board checks** (`what="board"`):

- **The Board module's DRC and ERC**, when the Board module is installed: its board DRC and schematic ERC with
  every severity, as JSON; the report is kept as the module wrote it and read into rows that say "Board module DRC"
  or "Board module ERC". Without the module, the result says it is not installed and names the install route
  (Settings › Modules › Board module, `form install kicad`); nothing is run in its place. ERC needs the
  `.kicad_sch` beside the board.
- **Fab limits** for JLCPCB, PCBWay and OSH Park (`form/board/fabs.py`): track width, track to track spacing
  (computed on the track segments of different nets; pads, vias and zones are the Board module DRC's job), the board's own
  clearance rule, the smallest plated and via drill, non-plated holes, annular rings, board size and thickness. Every
  limit is quoted from the fab's own capability page with its URL and the date it was read (2026-11-28):

| Fab, process | Trace / space | Drill | Annular ring | Board size | Page |
|---|---|---|---|---|---|
| JLCPCB 1-2 layers, 1 oz | 0.10 / 0.10 mm | 0.15 mm (NPTH 0.50) | 0.18 min, 0.25 recommended | 3 × 3 to 670 × 600 mm | https://jlcpcb.com/capabilities/pcb-capabilities |
| JLCPCB multilayer, 1 oz | 0.09 / 0.09 mm | 0.15 mm | 0.15 min, 0.20 recommended | 3 × 3 to 663 × 593 mm (4-layer) | same |
| PCBWay standard | 0.1 / 0.1 mm | 0.15 mm (under 0.2 costs more) | 0.15 mm | 3 × 3 to 600 × 1200 mm (1-2 layers), 560 × 1150 (multilayer) | https://www.pcbway.com/capabilities.html |
| OSH Park 2 layer | 0.1524 / 0.1524 mm | 0.254 mm | 0.127 mm | 6.35 × 6.35 to 406.4 × 558.8 mm, 1.6 mm thick | https://docs.oshpark.com/services/two-layer/ |
| OSH Park 4 layer | 0.127 / 0.127 mm | 0.254 mm | 0.1016 mm | same | https://docs.oshpark.com/services/four-layer/ |

A limit is the fab's published claim about its standard process, not an approval. No findings from the Board module is that
module's result, not a manufacturability approval. Read the fab's page again before ordering.

## Fab files

`board_fab` has the Board module write Gerbers, drill files with a PDF map, pick-and-place positions, the BOM and the
board STEP into `<project>/board/fab/<board hash>/`. Gerbers without an Edge.Cuts layer are
called out. Without the Board module only the board STEP is made, from Form Studio's plain model, and it says so. Nothing is
uploaded or sent to a fab.

## Files and evidence

The board's files are copied into `<project>/board/` (the `.kicad_pcb` with its `.kicad_pro` and `.kicad_sch`, or
the `.emn` with its `.emp`) and never changed where they are. `board.json` is the board model; `p["board"]` records
the file, its SHA-256 and its key. The fit check is keyed by the head's geometry and the board model; the board
checks by the board, the Board module's version and the fab table's date; a change to any of them makes the Bench entry stale.

## K2: schematic, placement and routing

The board itself is designed here, on the same board file formats, so a product's board and its enclosure are
designed together. Everything below is Form Studio's own code; no code of the Board or Routing module is in it.

```
form board schematic edit new.kicad_sch --lib My.kicad_sym --ops @ops.json   # place symbols, join pins, annotate
form board schematic netlist <project or file.kicad_sch>                     # nets with their pins, parts with footprints
form board schematic erc <project or file.kicad_sch>                         # Form Studio's subset, then the Board module's when installed
form board schematic to_board file.kicad_sch --size 40,30 --out board.kicad_pcb
form board place <project or board.kicad_pcb> [--check-only]                 # against the enclosure's constraints
form board route <project or board.kicad_pcb> [--engine form|freerouting]    # segments and vias into the .kicad_pcb
form board copper <project or board.kicad_pcb>                               # Form Studio's geometric check of the copper
```

MCP: `board_schematic`, `board_place`, `board_route`. The Bench adds **Board copper**, **Board placement** and
**Schematic checks**. In a design the files worked on are the copies in `<project>/board/`; every change keeps the
version it replaced in `<project>/board/history/`, and the board model is read again so the fit check goes stale. On
a file outside a design the result goes to a new file (`out=`, default `<name>-routed.kicad_pcb` and the like); the
file given is never written.

### Who checked what

| Result | Whose it is | When it runs |
|---|---|---|
| `check` of `board_route`, **Board copper** | "Form Studio geometric check (not the Board module's DRC)" | always |
| `kicad_drc` of `board_route` | The Board module's DRC report, read as the module wrote it | only when the Board module is installed; otherwise it says it did not run |
| `form` of `board_schematic erc`, **Schematic checks** | "Form Studio ERC (a subset; not the Board module's ERC)" | always |
| `kicad` of `board_schematic erc` | The Board module's ERC report | only when the Board module is installed |

No findings from Form Studio's checks is not the Board module's verdict, and neither is a manufacturability approval. Each
result lists what it does not look at (`not_checked`).

### Schematic (`form/board/schematic.py`)

`.kicad_sch` (format versions 6 to 9) is read into a tree and written back atom for atom: a quoted string stays quoted, a bare
symbol stays bare, and what Form Studio does not understand is kept as it was.

**The netlist.** A pin's connection point is its symbol's position plus the pin's library position turned by the
symbol's rotation (the format's orientation matrices: 0° x, −y; 90° −y, −x; 180° −x, y; 270° y, x) and then its mirror.
A wire joins what is at its two ends; a pin, label, junction or another wire's end lying on a wire joins it; two
wires that only cross do not join without a junction. Labels with the same text name one net; a power symbol names a
global net by its Value. Unnamed nets are `Net-(R1-Pad1)`, single pins `unconnected-(U2-PA1)`. This sheet only:
sub-sheets are listed, not opened, and buses are not expanded; the result says so.

**Form Studio's ERC subset.** Pins not connected (a no-connect mark or a no-connect pin excuses one), power inputs
no power output or `PWR_FLAG` drives, inputs nothing drives, two drivers on one net (output and power-output pairs,
open collector against a push-pull output), dangling labels, missing and duplicate references. The pin-pair table is
Form Studio's own short list, not the Board module's full matrix.

**Editing.** Operations in order, all or nothing: `place` (the library symbol is copied into the file, as the format
expects; `extends` is resolved), `net` (a label on each pin), `connect` (a wire; refused when it would run over another
pin), `wire`, `label`, `power`, `junction`, `no_connect`, `set`, `remove`, `annotate`. Symbols come from the
`.kicad_sym` libraries on the person's computer: `[cad] kicad_symbols` (or `$FORM_KICAD_SYMBOLS`), then the libraries
beside the Board module's program the flow runs (the copy `form install kicad` put in the modules folder, else the
person's own: `KiCad.app/Contents/SharedSupport` on macOS, `share/kicad` beside `bin/kicad-cli` on Windows and Linux), then
the module's own `KICAD<n>_SYMBOL_DIR` and the folders its installers use, or `libraries=[...]`. Footprints are found the
same way. A symbol is found by its block in the file, so a large library costs only the symbol asked for. Nothing is
downloaded.

**To a board.** `to_board` makes a new `.kicad_pcb` from the netlist: each part's footprint is read from the
person's `.pretty` folders and its pads are given their nets. A part whose footprint is not named or not found is
listed in `missing`, never replaced by a guess. Footprints go on the top side.

### Placement (`form/board/place.py`)

| Constraint | Where it comes from |
|---|---|
| a connector that mates through a wall stays put | the board model's connectors (the enclosure's openings are cut for them) |
| the screw head and its driver over each mounting hole, the standoff under it | the mounting holes; the head diameter from the standard-parts tables + 0.5 mm, the standoff's diameter from the enclosure's parameters |
| the room under the lid, less under the lid's lip along the walls | the enclosure's `board_layout()` and `lip_h`, `lip_wall`, `lip_clearance` |
| the room under the board | the standoff height above the floor |
| the board's own keep-out areas that forbid footprints, or tracks on a part's side (a pad there could never be wired), the outline, cut-outs | the board file |
| a gap between courtyards (0.25 mm) and to the edge (0.5 mm, or the board's copper-to-edge clearance when larger) | assumed, and said |

Forces first (a spring from each pad to the centroid of its net's other pads, a push off overlaps, out of keep-outs
and back inside the outline, a step that shrinks; no random numbers), then each part goes to the nearest position on
a 0.5 mm grid where every constraint holds, largest first, then rotations and swaps of like parts that shorten the
wires. A part with no legal position stays where it was and is reported. A part without a height is "not checked"
against the lid. The check is on courtyard rectangles in the plane; the 3D fit is `board_check what="fit"`.

The silkscreen follows: each reference that lands over a pad (the Board module's `silk_over_copper`), over another reference
(`silk_overlap`) or at the board edge (`silk_edge_clearance`) is moved to the nearest free spot around its own
courtyard, upright, at 1 mm (0.9 or 0.8 mm when that is what fits; 0.8 mm is the Board module's minimum text height), 0.15 mm off
every pad and 0.5 mm inside the edge, first clear of the other parts' courtyards. A reference with no room anywhere goes
to the fab layer and is listed (`references.to_fab`). References already clear are not touched; `board_route` does the
same after routing. On a packed small board this was most of what the Board module's DRC reported.

**What is left, grouped.** `board_place`, `board_route` and `board_check(what="board")` return `findings`: every
finding of Form Studio's copper check, its silkscreen check, its dangling-copper check (`track_dangling`,
`via_dangling`), the placement check and the Board module's DRC when it ran, grouped by type with the count, up to three examples,
who found it and the fix (which tool and argument, or what to set in the Board module). Without the Board module the note says these are
Form Studio's checks of the same rules, not the Board module's report.

### The router (`form/board/route.py`)

1. **The grid.** Track centres run on a square grid. For each net class every cell is marked with the copper a track
   of that class centred there would come too close to: pads, kept tracks and vias of other nets, the board edge,
   non-plated holes, keep-out areas. A second map does the same for a via centre.
2. **Why a grid path is legal between its points.** For a need R (half the track width plus the clearance to the
   other copper) cells are blocked within ρ = √(R² + g²/2) of that copper, g the pitch. Take a point P of the other
   copper and a step AB of length s ≤ g√2 between two free cells. If the nearest point Q of AB to P is inside the
   step, PA² = PQ² + QA² and one end is within s/2 of Q, so min(PA, PB)² ≤ PQ² + g²/2; both ends are at least ρ
   away, so PQ ≥ R. The pitch is chosen so that tracks k cells apart are exactly at their rule:
   g = (w + c)/√(k² − ½), 0.1017 mm for 0.2 mm tracks 0.2 mm apart.
3. **Search.** A\* over (layer, cell), eight moves, an octile heuristic to the target's box, a cost per bend and per
   via; or Lee's wavefront (four moves, cells expanded in order of cost) on grids under 40 000 cells. Multi-pin nets
   are joined as a minimum spanning tree (Prim), each pad routed to the tree grown so far.
4. **Net order.** Shortest span first, ties by name; nothing is random, so the same board gives the same file.
5. **Rip-up and reroute.** A net with no way is routed once more with other nets' copper allowed at a high cost; the
   nets that path crosses are removed and queued behind it. A net can force at most four rip-ups.
6. **Negotiated congestion** (PathFinder; McMurchie and Ebeling, 1995), for what rip-up leaves: every net is routed
   with sharing allowed, and a cell's cost grows with its present sharing and its history of sharing until no two
   nets share. When it does not settle, the nets still in conflict are removed and reported.
7. **Pull-tight.** Each path is shortened to straight and 45° legs. Every new segment is tested in closed form
   against the real copper shapes (`form/board/geom.py`), not the grid, before it replaces the grid path. Junctions,
   vias and pad entries stay where they are.
8. **Rules.** Width, clearance, via size and drill per net class from the `.kicad_pro` beside the board (classes,
   `netclass_patterns`, `netclass_assignments`), the board's edge and hole clearances from its design rules. Without
   a `.kicad_pro`, the format's defaults for a new project are used and marked assumed.
9. **Output.** `(segment ...)` and `(via ...)` in the `.kicad_pcb`, with ids derived from the copper so a rerun
   writes the same file.

A net that cannot be finished is in `unrouted` with the reason, the pads left out and the pads that were joined.

**Numbers on the synthetic boards** (`form/board/synth.py`; made-up boards, this machine, pure Python):

| Board | Nets routed | Segments | Vias | Rip-ups | Negotiation rounds | Own check | Time |
|---|---|---|---|---|---|---|---|
| header, SOIC-16, eight 0603 parts, 40 × 30 mm, 2 layers | 16 of 16 | 114 | 4 | 0 | 0 | 0 findings, tightest gap 0.210 mm (0.2 needed) | 0.3 s |
| the same with a pad walled in by a keep-out | 15 of 16, the pad named | 114 | 4 | 0 | 0 | 0 findings, 1 connection not made | 0.3 s |
| rooms (one layer), first pass only | 1 of 2 | | | 0 | 0 | | 0.1 s |
| rooms, rip-up and reroute | 2 of 2 | 15 | 0 | 1 | 0 | 0 findings | 0.1 s |
| rooms, negotiated congestion only | 2 of 2 | 13 | 0 | 0 | 8 | 0 findings | 0.4 s |
| channel of 8 tracks (one layer), first pass only | 7 of 8 | | | 0 | 0 | | 0.2 s |
| channel of 8 tracks, rip-up and reroute | 8 of 8 | | 0 | 1 | 0 | 0 findings | 0.2 s |
| channel of 8 tracks, negotiated congestion only | 7 of 8 | | | 0 | 40, not settled | 0 findings, 1 connection not made | 9 s |

Negotiation alone does not settle a channel that holds exactly its tracks; rip-up does. None of these boards was
checked by the Board module's DRC here: this machine does not have it installed.

**Limits.** Two layers (F.Cu and B.Cu; inner layers are left alone). Through vias only. Zone fills are not seen:
fill the zones again in your board editor. No differential pairs, length matching or teardrops. Arcs already on the board are
treated as their chord. Pure Python: a board is capped at 450 000 cells per layer, above which the pitch grows and
the result says so.

### Form Studio's geometric check (`form/board/drc.py`)

Every copper shape is a convex skeleton grown by a radius (a circle is a point, a track or oval pad a segment, a
rectangle its corners, a rounded rectangle the rectangle shrunk by its corner radius), so the gap between two is the
distance between skeletons minus both radii, exactly. It reports copper of different nets closer than the larger of
their class clearances, tracks and vias against the board edge, non-plated holes and keep-outs, drilled holes too
close, widths under the board's minimum, and for each net the groups of pads its copper does not join. Not looked
at, and listed: zone fills, mask and silkscreen, courtyards, annular rings, differential pairs, `.kicad_dru` rules,
pads of one footprint against each other; a custom-shaped pad is its bounding rectangle.

### The Routing module (`form/board/specctra.py`)

The Routing module is a separate program; Form Studio does not contain it. It is an opt-in module: Settings ›
Modules › Routing module installs the tested version (its `.jar`) and the Java runtime it was tested with into Form
Studio's own folder from the module mirror; to run your own copy instead, `[cad] freerouting` gives the path of the
`.jar` or launcher and "Use my own copy" is turned on. `[use] freerouting` is off until the person turns it on.
`board_route
engine="freerouting"` then writes a Specctra `.dsn` (outline, keep-outs, every pad's shape where it is on the board,
nets, classes, kept wiring as protected), runs the Routing module on it as its own
process, reads the `.ses` and writes its wires and vias into the `.kicad_pcb`, checked like any other copper. When
it is not installed or not on, the result says so and nothing is routed.

### What is tested, and what is not

`tests/test_board_k2.py`, on synthetic boards and libraries: the writer gives back the tree it read (board and
schematic); the netlist of hand-written wires, junctions, crossings, rotations and mirrors; the ERC subset's
findings; the router to completion with no clearance violation, measured by the check and again by a separate
segment-distance formula; an unreachable pad reported; rip-up and negotiation each finishing the rooms board;
determinism; planted violations found by the check; placement constraints; the `.dsn` and `.ses`; the Routing module never
started unless installed and on.

Not verified here, because this machine has neither module: a routed board through the Board module's DRC (the test
is skipped without it), files written here opened in a board editor, the pin positions of a schematic drawn in a
board editor (the matrices above are the format's as documented, exercised only on hand-written files), and the
`.dsn` read by the Routing module itself (the hand-over is exercised with a stand-in program).

`tests/test_board_kicad_loop.py` is the whole loop against the Board module where it is installed: the schematic
through its ERC, a board made from the netlist and routed by Form Studio through its DRC (no clearance, short or
unconnected error, as Form Studio's own check says), and its Gerbers (with the outline), drill, placement and board
STEP. Without the module those three tests are skipped with the reason, and the half of the loop Form Studio makes
(the board from the netlist, routed in full, clean by its own check, written to file) runs everywhere. Last run on
2026-11-30 on a Mac without the module: skipped; set `FORM_KICAD_CLI` to point it at one.
