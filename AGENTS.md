# Form Studio: instructions for coding agents

This file is for any agent (Codex, Claude Code, Gemini CLI, Cursor, ...). `CLAUDE.md` and `GEMINI.md` point here.

## Using Form Studio to design a part

Prefer the MCP server (`form-mcp`). Without MCP, the `form` CLI does the same and prints JSON.

| Step | MCP tool | CLI |
|---|---|---|
| See what exists | `form_overview` | `form doctor`, `form list` |
| Design a part or product: write it as code (the usual case) | `design_guide` (a short quick start) → `create_design` → `edit_design` (ops, not the file) | — |
| Say it is done only when it is | `verify` (`done` true, or state every `open` item); `get_project` carries the same `done` and `open` | `form state <project>` |
| A standard part only (gridfinity, pegboard, hose adapter, test coupon) | `describe_recipe` → `create_project` | `form new "Bin" gridfinity_bin` |
| Start from words, photos, a sketch, files or links | — (Home in the app) | `form start --text "a hook for my desk" --photo desk.jpg` |
| A blank design to shape | — | `form start --blank --name "Bracket"` |
| Offer different concepts for a new idea, then let the person pick | `propose_concepts` → `pick_concept`, `list_concepts` | `form concepts`, `form concepts pick <group> <project>` |
| Read the design | `get_project` | `form state <project>` |
| Try a change, save nothing | `preview_change` | `form preview <project> lean=18` |
| Look at it | `render` (`view="sheet"` for four views) | `form render <project> --view sheet` |
| Keep a change | `commit_change` with `expect_head` | `form commit <project> lean=18 --expect-head 3` |
| Regenerate outputs | `run_pipeline` / `get_job` | `form run <project>` |
| Every study, route and document with its state (the Bench) | `list_studies` → `run_study`, `get_study` | `form study list <project>`, `form study run <project> map.thickness` |
| Ask for release | `request_release` (the user approves in the app) | — |
| Say what must be true, and read what was measured | `design_brief` (its audit first, then the contract) → `get_project` (`proof`) | — |
| Read a datasheet or drawing | `read_document` (PDF pages as images) | — |
| Find the best design under constraints | `optimize` | `form optimize <p> --vary arm_t:4:20 --minimize solid_mass_g --require "statics.safety_factor>=3"` |
| Say what the part must do and get the variants that do it (a Pareto front; every variant built and studied) | `inverse_design` → `get_inverse_design` | `form optimize pareto <p> --minimize mass_g --minimize fea.max_displacement_mm --require "fea.safety_factor>=3"` |
| Remove the material that carries no load, written back as features (pockets with parameters), studied again | `topology_optimise` → `get_topology` → `apply_topology` | `form optimize topology <p> --volfrac 0.5`, `form optimize topology <p> --apply` |
| Show motion | `animate` (turntable or morph) | `form animate <p> --morph 1:4` |
| Check this machine | `setup_status` (never run fixes without asking) | `form setup --check` |
| Ask the person a blocking question | `ask_user` (a card in Form Studio's chat; elsewhere it tells you to ask yourself) | `form chat` prompts in the terminal |
| Ask the person to measure a dimension | `ask_measurement` (where, tolerance, diagram; the answer is committed with how it was measured) | `form chat` prompts in the terminal |
| Offer next steps | `suggest_replies` (up to three buttons under the reply) | — |
| Mass, centre of mass, inertia (per part, assembled at a pose) and the sourced materials library | `mass_properties` | `form mass <p> --pose '{"lid_hinge": 90}'`, `form materials AL-6061` |
| Put text on a flat face (a feature in the source) | `add_text`, `remove_text` | `form engrave <p> TEXT --at x,y,z --normal x,y,z` |
| Will it hold: stress, displacement and a safety factor with a stated error; frequencies; buckling | `strength_study` → `get_strength_study` | `form strength static <p> --fix x,y,z --force x,y,z:Fx,Fy,Fz --material AL-6061` |
| Print orientation over support, time, strength, surface and tip-over: the Pareto front, the pick written to the print setup, the model checked against real slices | `print_orient` (`pick=` writes the choice; `verify=N` slices the best) | `form print orient <p> --cosmetic x,y,z --study S --verify 3`, `form print orient <p> --pick ID` |
| Strength of the part as printed: a layered material in the print orientation, the safety factor across the layers and how it changes with orientation | `print_strength` → `get_strength_study` (`result.layers`) | `form print strength <p> --study S` |
| Warp risk (an indicator, never a predicted lift) | `print_warp` | `form print warp <p> --chamber 45` |
| Size a snap fit, living hinge, spring, bolted joint, gear pair, cam or fit from a standard's equations, and write it as a design | `calculate` (`build=True` writes the design; every number is computed, specified or assumed, with its equation and source) | `form calc spring wire_d=1.6 mean_d=14 active=6 force=40 wire=music --build`, `form calc list` |
| Work the feature tree: suppress, restore, move, rename; see the part up to one feature | `edit_design` ops `suppress`/`restore`/`move`/`rename`, `render(upto=)`, `get_design_source` (`tree`) | `form tree <p> [suppress\|restore\|move\|rename F]`, `form tree <p> --upto F` |
| Fillet, chamfer, hole (ISO 273, tap drill, ISO 286), pattern or shell on picked geometry (one feature in the source) | `add_feature` kinds `fillet`, `chamfer`, `hole`, `pattern`, `shell` (`preview=True` saves nothing) | `form model <p> fillet --at x,y,z --radius 2` |
| Read or change a feature's sketch (constraints, dimensions as parameters); extrude, cut or revolve one (the schema and worked examples: `design_guide(topic="sketch")`) | `get_sketch`, `edit_sketch`; `add_feature` kinds `extrude`, `cut`, `revolve` | `form sketch <p> F`, `form model <p> extrude --sketch s.json` |
| End conditions (up to next, up to face, vertex, offset, mid-plane, two directions, draft, thin); sweep, loft, rib, mirror, draft, move face, thicken, boolean, split, variable fillet, datum planes and axes (one feature each in the source) | `add_feature` with `options` (kinds `sweep`, `loft`, `rib`, `mirror`, `draft`, `move_face`, `thicken`, `boolean`, `split`, `variable_fillet`, `datum_plane`, `datum_axis`) | `form model <p> cut --sketch s.json --end next`, `form model <p> mirror --opt plane="YZ"` |
| Change a hand feature after it was made: its choices, the edges, faces, path, sections or plane it was picked on, a hole's standard (one revision; picks read on the part before the feature) | `redefine_feature` (`change`: `edges_at`, `faces_at`, `path_at`, `section_faces`, `plane_at`, `standard`, `size`, `fit`, `style`, `end`...) | `form redefine <p> fillet_1 --opt edges_at=[[0,0,5],[60,0,5]]` |
| Place a part as the gizmo does, or drag it along its joint (that pose becomes its rest, the travel shifts with it) | `place_part` (`move`, `rotate`, `scale`, `joint`) | `form place <p> --part arm --joint 30` |
| Find a standard part (screw, insert, bearing, motor...) and place it on a hole or face: its hole cut, its fit checked | `standard_part` (search, describe, place, fit) | `form parts search "m3 socket"`, `form parts place <p> --spec iso4762:M3 --at x,y,z` |
| Maker hardware from dated datasheets (steppers, rails, T-slot, boards, servos, fans, switches, jacks) by category, with a picture over its mating cut; place it in one action; a vendor STEP the person attached as a part | `catalogue_parts` (search, describe, preview, place, attach_step) | `form parts catalogue "mgn12h"`, `form parts preview board:rpi5 --out pi5.png`, `form parts attach part.step --name N --vendor MISUMI` |
| The parts list to buy from, and supplier numbers the person gives | `bom` | `form bom <p> --csv parts.csv --pdf parts.pdf` |
| A circuit board: its facts, fit contract and a skeleton (no shell); the agent designs the enclosure for the request and the fit is proved on the solids; KiCad's own DRC/ERC and fab files when it is installed | `board_import` → `create_design` (skeleton + your features) → `board_check`, `board_fab` | `form board import board.kicad_pcb`, `form board check <p>` |
| Design the board itself on KiCad's files: schematic (netlist, Form Studio's ERC subset, edits), placement against the enclosure, routing; say who checked each result (Form Studio's check, or KiCad's when installed) | `board_schematic`, `board_place`, `board_route` | `form board schematic netlist <p>`, `form board place <p>`, `form board route <p>` |
| See what changed in the solid between revisions | `geometry_diff` | `form diff <p> 1 3 --png diff.png` |
| Can it be made (CNC, moulding, FDM, SLA, SLS, MJF, LPBF), with fixes proved by checking again | `manufacturability` → `apply_fix` | `form dfm <p> --process cnc --set tool_d=6 --set material=metal [--fix RULE]` |
| Sheet metal: flat pattern DXF (proved by folding back), cut-file check, bend order, a cut service's dated limits (✅ ❌ ❓ per row); its current published specs only when the person asks | `flat_pattern`, `cut_file_check`, `bend_order`, `service_preflight`, `service_specs` | `form sheet flat <p> --set material=steel_mild`, `form sheet check part.dxf --set t=2` |
| CNC, 3-axis: toolpaths, G-code for a controller, read back and run on a stock model (gouge, leftover, collisions, cycle time); simulated, not proven on a machine | `cam_plan` → `cam_post` → `cam_simulate` | `form cam plan <p> --tool 6mm-flat --material aluminum`, `form cam post <p> --machine grbl` |
| What it costs by each process (printing, CNC, moulding, sheet metal, bought parts), per part against quantity and where one overtakes another; every rate sourced, yours or assumed | `estimate_cost` (`process`, `quantities`), `cost_compare`, `cost_rates` | `form cost compare <p>`, `form cost <p> --process injection --qty 1000`, `form cost rates` |
| A print-ready, editable part in one call: name tag or keychain, lithophane, Gridfinity, knob, cable clip, hook, stand, drawer divider, hinged box, threaded jar, spur gears | `make_name_tag`, `make_lithophane`, ... `make_spur_gears` (docs/MAKERS.md) | `form make list`, `form make name_tag keychain --text MAYA` |
| A mesh from words or a picture by a generator the person set up (opt-in, told what is sent), split into parts and rebuilt as CAD | `mesh_generators` → `generate_mesh` | `form generate list`, `form generate run tripo --image lamp.png` |
| Assess anything the person brings (mesh, STEP, photo, PDF, link, words) and get the route | `triage` | `form triage scan.stl` |
| Turn an STL, OBJ or 3MF into a design by the route its triage chooses (parametric CAD, a surface body, a mesh body, parts) | `reconstruct` | `form reconstruct part.stl --tolerance 0.02` |
| The competing reconstructions of a mesh side by side (exact solid, fitted surfaces, features, features at twice the tolerance), each run and measured, with its deviation map | `compare_reconstructions` | `form reconstruct part.stl --compare` |
| Rebuild a mesh by hand: what is left to add or cut, then tune the sizes | `reference_residual`, `fit_params`, `compare_to_reference` | — |
| The design as a FreeCAD PartDesign feature tree (sketches, pads, holes, fillets, patterns, a Params spreadsheet), recomputed and checked in FreeCAD | `freecad_partdesign` | `form export fcstd <p> --out part.FCStd --edit w=80` |
| Check any FreeCAD PartDesign file (yours or the export) before handing it over: one Body, one solid backed by its Tip, only native features, features that change the solid, and where each dimension of the brief is carried | `inspect_fcstd` | `form fcstd lint part.FCStd --dims '[{"name": "width", "value": 40}]'` |
| Assembly instructions as a PDF | `assembly_instructions` | `form instructions <p> --out steps.pdf` |
| The gap between two faces of an assembly: its loop through the mates, worst case, RSS, Monte Carlo, Cpk, each tolerance's share, at a temperature span, what to tighten | `tolerance_stack` (`save=True` keeps it; the Bench entry `stack`), `get_tolerance_stack` | `form stack run <p> --a 100,0,0@screw --b 0,0,8 --tol screw_l=0.2 --temps -20,80` |
| A strut lattice or TPMS inside a design, with a skin: B-rep or mesh (it says which and why), density, stiffness by scaling law, printability | `lattice_properties` (saves nothing) → `lattice_fill` | `form lattice props gyroid cell=8 density=0.2`, `form lattice fill <p> octet cell=8 strut_d=1 skin=1.2` |
| A displacement texture (knurl, hex, leather, wood, carbon, brick, Voronoi, an image) as a feature of a design (STEP stays smooth) or on a mesh file, audited closed and unfolded | `texture` | `form texture design <p> knurl depth=0.4 scale=2`, `form texture mesh part.stl hex out=part.3mf` |
| A watertight, sliver-free process mesh of the solid or a STEP file, with its quality numbers | `mesh_quality` | `form mesh quality <p> target=1`, `form mesh quality --step part.step` |
| A 3D scan against the design: deviation map, regions, wall thickness; fits and distances; flatbed images; cleanup; a solid (scan accuracy assumed unless given) | `scan_check` (`action=check\|fit\|measure\|thickness\|flatbed\|clean\|to_step`) | `form scan check <p> scan.stl tol=0.1`, `form scan measure scan.stl sphere at=... sphere at=...` |
| A flat part's outline from a photo with a card, coin or ruler: a sketch in mm, every dimension with ± and "estimated from the photo" | `photo_profile` (`build=True` extrudes it; parameters stay assumed) | `form photo-profile part.jpg --card` |
| A four-bar linkage from three poses, three angle pairs or a path: lengths, Grashof, transmission angle, defects, played against the targets | `linkage_synthesis` (`build=True` writes the assembly) | `form linkage motion --poses '[...]'` |
| An engineering drawing from the solid (dimensions bound to parameters, fits, GD&T only where declared) | `drawing` | `form drawing <p> --sheet A3 --out part.pdf` |
| STEP AP242 with PMI, read back | `export_pmi` | `form drawing pmi <p>` |
| Check a person's drawing against the part (never guess a digit: mark it unsure) | `check_drawing` | `form drawing check <p> theirs.pdf` |
| Turn a dimensioned multi-view drawing (PDF, DXF, SVG) into an editable design, verified by drawing it again | `drawing_to_cad` | — |
| Read a drawing sent as a picture or a scan: the views and a readable tile of each (OCR candidates with the optional module); any region enlarged | `drawing_views`, `read_document(region=, scale=)` | `form tool drawing_views '{"source": "sheet.png"}'` |
| Lay a design or an .FCStd / STEP / BREP over the drawing it came from: overlays per view at one scale, typed dimensions judged on the model (nothing graded) | `compare_drawing` | `form tool compare_drawing '{"source": "sheet.png", "model": "part.FCStd"}'` |
| Play a mechanism: loops, couplings, traces, clearance along the cycle, holding torque, an MP4 | `motion_study` | `form motion <p> --drivers '[{"joint": "crank", "from": 0, "to": 360}]'` |
| URDF, SRDF and MJCF with inertia from the B-rep, checked and parsed back | `robot_files` | `form urdf <p>`, `form mjcf <p>` |
| A feasible assembly order and insertion directions (the explode and instructions follow it) | `assembly_sequence` | `form sequence <p>` |
| What to measure on the made part (each requirement, fit, critical dimension and load), with a checklist | `test_plan` | `form testplan <p>` |
| Record what the person measured against a test | `record_physical_result(kind="test", test=, values=)` | `form testplan record <p> TEST 8.01 8.02` |
| The results report: measured results, every check and study with its evidence, open items, verdict | `results_report` | `form report <p>` |
| Backups of designs and conversations; Recently deleted | `backup` (restore only when the person asks) | `form backup status\|run\|verify\|restore` |

Every design has a **purpose**: `print` (for 3D printing) or `model` (just a 3D model: rendering, CAD exchange, CNC,
laser, moulding). `get_project` reports it and `form_overview` says whether the person prints at all (`has_printer`).
For a model, never ask about a printer, slicer, filament or orientation: print checks and slicing do not apply. Pass
`purpose` (and for a model `process`) to `create_project` / `create_design` when the person says what it is for.

Rules that keep the record honest:

1. **Units:** mm, degrees, grams. For a standard part made from a recipe, only use parameter keys that `describe_recipe` lists.
2. **Preview, then commit.** Pass `expect_head` so you never overwrite someone else's newer revision.
3. **Provenance is evidence.** Mark a value `measured` only when the user measured it and gave you the number. Ask how they measured it, for example with calipers. Otherwise it stays `assumed`.
4. **Never invent physical results.** `record_physical_result` is only for what the user reports after a real print,
   a real machining run or a measurement of the part. A results report is a pass only when every required test was
   measured; say its verdict as it is.
5. **Name evidence classes correctly.** A slice is a simulation. A CNC program is "simulated, not proven on a machine" until the person records what it did on one. Fit yield is a statistical model. Checks are labelled computed, heuristic or model. Say which one you are reporting.
6. **You cannot approve a release.** The user approves in the app's Make mode, after reviewing the checks and acknowledging the warnings.
7. **No printing, no uploads.** Form Studio never sends files to a printer or a service, and you must not either unless the user explicitly asks.
8. **Done is the server's answer.** Call `verify(project)` before you say a design is done. While `done` is false, fix
   or state every item of `open` (a FAIL, checks not run, an UNPROVEN or pending proof row, a skipped feature, a craft
   fallback, stale exports, a timed-out check). Form Studio's own chat holds a reply to the same rule.
9. **Hand over files by their whole path.** Every file a person takes away is in the design's `outputs/` folder,
   head revision only (`outputs/history/` keeps earlier ones): each tool lists what it wrote under `delivered`, and
   `get_project` and `verify` list the head's `output_files`. Name those paths in full; never point at a cache.
10. **Arguments are read strictly.** A key, value or option a tool does not read is refused by name with the accepted
    ones, closest first. Fix the call; never repeat it unchanged. A tool that is not listed (agents that start with
    the core toolset) is loaded with `load_tools(pack)`.

## Recipes (internal building blocks)

Recipes are parametric building blocks inside the engine, for standard parts only (gridfinity, pegboard, hose
adapters, test coupons). Design everything else yourself with `create_design`; do not offer recipes, a recipe list or
a gallery to the person. Every design starts from what the person describes. There is no public recipe library,
community gallery or submission form.

The makers' generators (`make_*`, `form make`, docs/MAKERS.md) are the exception Home shows: a name tag, a
lithophane, a jar and the rest, made in one call as editable designs. Use one when the person asks for exactly that.

Built-in: `gridfinity_bin`, `gridfinity_baseplate`, `storage_box`, `pegboard`, `device_stand`, `cable_organizer`, `desk_hanger`, `shelf_bracket`, `hose_adapter`, `plant_pot`, `vase`, `battery_holder`, `enclosure`, `coupon`.
Retired (`legacy`, never listed, but designs that use them still build): `dock`, `gridfinity`, `hook`, `planter`, `gear_pair`, `knob`, `hinged_box`.
To write a new built-in one, see `docs/RECIPES.md`.

## Skills

Form Studio's design and print-engineering practice is written as skills in `plugins/form/skills/<name>/SKILL.md`
(intake, concept-generation, brief-to-contract, staged-design, cad-core, parametric-design, failure-recovery,
explore-variants, industrial-design, surfacing-organic, grips-and-ergonomics, texture, assemblies-and-mechanisms,
snap-fits-and-living-hinges, hardware-integration, dimensioning-and-tolerances, modular-storage, remodel-from-mesh,
game-asset, self-verification, design-review, strength-studies, sheet-metal-and-cnc, fdm-engineering,
fit-calibration, verify-print, print-feedback, release). Each says when to use it and which MCP tools to call;
longer texts, with worked examples that a test builds with the kernel, sit in its `references/`. An agent without
skills reads the same texts with a tool: `design_guide(topic="index")` lists every one with when to read it,
`design_guide(topic="<skill name>")` returns a skill, and each reference is a topic (`concepts`, `brief`,
`recovery`, `verify`, `tolerances`, `snaps`, `grips`, `processes`, ...). `design_brief` names the topics a
brief's words call for (`read_topics`). Claude Code installs them as a plugin (`claude plugin marketplace add
kaizensx/form-studio`, then `claude plugin install form@form-studio`); other agents: read the matching `SKILL.md`
before that kind of task.

The source is `form/guidance/<name>/` (one text, three readers): `design_guide(topic)` returns its reference files
unchanged, `form/mcp_skills.py` serves it over MCP (`skills/list`, `skills/get`, `resources/read` at
`skill://<name>/SKILL.md`; `skills_extension()` is what the server registers), and `scripts/gen_skills.py` writes
`plugins/form/skills`. Edit `form/guidance`, then run `.venv/bin/python scripts/gen_skills.py`; a test fails on drift.
A new skill also goes in `guidance.GROUPS` (the index), this list, `plugins/form/README.md` and the README's count
(`tests/test_guidance_index.py` checks each); a reference with a design in a fenced `python` block is built by that
test, so write only examples that build.
Skill text is instructions an agent follows: no steps that fetch, download or run anything the person did not give.

## Working on Form Studio's code

- **One geometry authority:** a recipe in `form/recipes/`, built by build123d (OCCT). STEP, STL, checks and slices are derived from it and are never edited by hand.
- **Never mark anything current by hand.** An artifact is current only when it exists under the key `Studio.keys` computes from the head revision's inputs. If an input matters, put it in the key.
- **OCCT runs only in the worker process** (`form/worker.py`). The MCP server, the app's engine and the CLI must stay importable without it.
- **Software Form Studio drives sits behind adapters** (`form/adapters/`). To add a slicer, write a module with the interface described in `form/adapters/__init__.py`, register it in `SLICERS`, and select it with `[slicer].kind`.
- **New recipe:** subclass `Recipe` with typed `Param`s, ordered `Stage`s named after `Feature`s, and `constraints()` that return `RecipeError`s naming a feature, the parameters involved and a hint.
- **Modules move to the newest version that passes our real tests.** Before module, adapter or lock work, check
  upstream: the compatibility watch's list (`compat.json` on the mirror's `compat` branch) and the upstream radar's
  reports. Every version we work with is stored on the module mirror, which is append-only: never delete or replace
  a tag or an asset there. `compat.json` only gains fields. Supported Form Studio versions are dev, the latest release
  and the release before it. `docs/WORKFLOW.md` (*The newest version that passes*) and `docs/RELEASING.md` (*Supported
  versions*) have the details.
- **Nothing given is dropped.** A tool's dicts, lists and choices are read with `form/strict.py` and checked at the MCP
  entry by a check registered in `form/argcheck/` (`@check("tool")`), whose accepted keys come from the module that
  reads them. A new tool or option gets its entry check; `tests/test_no_silent_keys.py` calls every object or list
  argument with a bogus key and it must be refused by name.
- **Files a person takes away go through `form/outputs.py`.** A tool that writes something to hand on (G-code,
  drawings, fab files, reports) delivers it to the design's `outputs/` (`outputs.deliver`, `outputs.attach` for a
  result kept as a document) and returns the paths under `delivered`; `artifacts/` stays the keyed cache. The folder
  holds the head revision only. Such a tool is listed in `outputs.DELIVERS` (or `NOT_DELIVERED` with the reason);
  `tests/test_deliver.py` checks every tool whose description names a file it writes.
- **Project mutations take `Studio.lock(pid)`.** It locks across processes, because the app, MCP servers and the CLI can run at the same time.
- **No test window is ever seen on the owner's desktop.** On a Mac, journeys, `form.app --shot`, `--check`, `--tree`
  and `--uitest` draw an invisible window by default (`form/app/macghost.py`; real GPU, an accessory app with no Dock icon, alpha 0,
  never activated); `FORM_WINDOW_SHOW=1` is the only way to show it, and only when a person asks. Never call
  `requestActivate()` or `raise_()` in ghost mode. `scripts/check_invisible.py` proves invisibility from outside.
  The Linux container (`scripts/ui_headless.sh [-j N] [--shots] <journey> ...`) is an optional fallback for Linux and CI, not
  used on the Mac unless asked. `docs/WORKFLOW.md` and `form/app/qml/CONTRIBUTING-UI.md` have the details.
- **CI: the nightly run decides a release** (`.github/workflows/nightly.yml`, `docs/RELEASING.md`). Only the unit
  suite on macOS, Windows and Linux and the essential journeys on each (`scripts/ci/ui_shards.py` `ESSENTIAL`: the app
  opens, a design is created, Settings, checks and exports) block a release. Every other journey, the speed and timing
  ones too, reports: its failure opens an item on the operations repository and never holds a release; never add a
  speed or timing journey to `ESSENTIAL`. After a night that failed in a few shards, run only those again:
  `gh workflow run nightly.yml -f ref=<full sha> -f shards="journeys:Windows x64:6,essentials:Linux x64"` (the unit
  suites always run in full); with no code change,
  `gh run rerun <run> --failed`. Never run the whole nightly again for a few shards. A partial run passes only when
  every shard it ran and every unit suite passed on its commit and every shard it skipped passed on that commit or
  an ancestor; the record (`status/nightly.json`, `carried`) and the release gate name where each was carried from.
- **The interface reuses its shared pieces** (`form/app/qml/CONTRIBUTING-UI.md`, *Components*): a picture or live view
  in a rounded card is `RoundImage` or `RoundClip` (never `clip: true`); the transcript is a `FeedView`; code in a
  reply is a `CodeBlock`; words a person may keep are a `Prose` (selectable), a command to run by hand a
  `CommandBox`; a message is `Store.toast` (the one `Toasts` stack); a choice of named levels is `Detent`,
  a standard size `SizeDrum`, an empty list `EmptyState`, a chart's inspector `ChartProbe`; a Settings row with a state
  is a `StateRow`, a page's "what needs you" a `StatusStrip`, a Live remedy's button a `RemedyBtn`, and the pages,
  groups and search actions of Settings live only in `SettingsPages.js`; colours are `Theme`
  tokens, which the theme from three colours and high contrast derive (`ThemeSeeds.js`). Home and the workspace are
  built a slice per frame (`form/app/incubate.py`); engine data is compared with null loosely (`== null`: the
  bridge turns a `None` into `undefined`, `tests/test_qa.py`); a `Tip` takes no press; a plan ticks from the conversation's stream contract
  (`form/chat.py`), never from a guess.
- **Usage statistics are opt-in and carry nothing identifying** (`docs/PRIVACY.md`). The local log is
  `form/usage_log.py` (`<data>/.metrics/events-*.jsonl`; the anonymous daily count, on by default, is `form/ping.py`:
  exactly `ping.FIELDS`, never an id of any kind, only counters on the Worker; `record()` / `timed()` / `note_size()` are the seam for new
  timings; design outcomes go through the hooks in `form/usage_signal.py`, keyed by fixed lists and a salted local
  design key that is never sent; every MCP tool call is timed through `wrap_tool`; how the app itself is used, and the
  two optional questions, go through `form/usage_app.py`, whose fixed lists are exported to the Worker as
  `services/telemetry/src/lists.json` (regenerate from `usage_app.lists()` when a list changes, add-only); problems
  and crashes go through `form/crash.py`: `crash.record_exception(e, where)` at a place that swallows an unexpected
  error, `crash.record_kernel` for the kernel, `crash.install(where)` once per process; a record holds only the error
  class and Form Studio's own frames, never a message, a value or a path). `form/telemetry.py` makes the daily summary and sends it
  only after the person said yes, and only the kinds of data that yes covered (`DATA_KINDS`, `[stats] kinds`; a new
  kind of data asks again, after a major version); the consent card is `ConsentCard.qml` on Home; `form/tuning.py` reads the signed community tuning pack; `form/stats_routes.py`
  serves Settings › Privacy. The service is `services/telemetry/` (Cloudflare Worker, D1 in the EU, deployed by
  `.github/workflows/telemetry-deploy.yml`). Rules: never add a field that could carry text a person wrote, a path, a
  name, geometry or an address; a new field goes in `telemetry.FIELDS`, the Worker's `FIELDS` and its validation, the
  privacy page's table, and the tests (`tests/test_telemetry.py`, `tests/test_tuning.py`, `tests/test_signal.py`,
  `tests/test_crash.py`, `tests/test_app_use.py`, `services/telemetry/test`, journey `privacy.py`); names stay snake_case identifiers from the code; local data wins over the tuning pack;
  never send anything before the yes and never weaken the kill switches (`FORM_NO_TELEMETRY`, `FORM_NO_TUNING`,
  `FORM_NO_METRICS`, `FORM_NO_CRASH`). The owner's dashboard is served by the Worker at `/dashboard` (static files in
  `services/telemetry/dashboard/`, no data in them, strict CSP: no inline script or style, no `innerHTML`); its data
  routes (`/v1/stats`, `/v1/stats/growth`, `/v1/stats/marketing`, `/v1/stats/algorithm`, `/v1/stats/live`,
  `/v1/stats/github`) all need the bearer
  `STATS_TOKEN` and never return an install id. A new field the app sends gets a panel there with an honest empty
  state ("No data yet"), never a made-up number; sample data lives only in `services/telemetry/test/sample.js`
  (`npm run dashboard:sample` to look locally). Marketing numbers come from `scripts/telemetry/collect_marketing.py`
  (`.github/workflows/marketing-collect.yml`, hourly and idempotent: one row per day and source, every source optional). The site's only third-party request is
  the Cloudflare Web Analytics beacon (`site/tools/chrome.py` `WEB_ANALYTICS_TOKEN`; empty turns it off).
- **Licence.** Form Studio's own code is AGPL-3.0-or-later (`LICENSE`) with the design exception
  (`LICENSE-EXCEPTION.md`: designs, recipes and exported files belong to their authors; MCP, CLI and HTTP clients
  are separate works). Third-party code keeps its own licence (`THIRD_PARTY_NOTICES.md`);
  a new dependency must be AGPL-compatible (the dependency review denies GPL-2.0-only and non-free licences).
  Contributors sign the CLA (`CLA.md`) once, by a comment on their first pull request.

Commands:

```
./run.sh                                            # set up .venv and start the engine on 127.0.0.1
.venv/bin/python -m form.app                        # the desktop app from source (for a person; journeys and --shot are invisible on a Mac)
scripts/ui_headless.sh -j 2 [journey ...]           # interface journeys in the Linux container (Xvfb, Mesa)
.venv/bin/python -m unittest discover -s tests      # includes an MCP stdio end-to-end test
.venv/bin/python scripts/acceptance.py              # writes docs/ACCEPTANCE_RUN.md
.venv/bin/python scripts/make_media.py              # regenerates docs/assets from real builds
.venv/bin/python scripts/readme_art.py              # the README's pictures (docs/readme/*.svg), drawn from a real engine and slicer run
.venv/bin/python scripts/readme_showcase.py         # the README's showcase: each design in showcase/ drawn exploding, and its section of the README
.venv/bin/python scripts/make_app_media.py          # app animations, recorded from the real app window (the website draws the app in code)
.venv/bin/python site/tools/export_proof.py         # the home page's proof sheet, stamped from a real run of scripts/proof_demo.py
.venv/bin/python scripts/media/showcase/product_shots.py  # product pictures for the site and README (scripts/media/showcase/README.md)
.venv/bin/python scripts/gen_mcp_docs.py            # regenerates docs/MCP.md
.venv/bin/python scripts/build_native.py            # the native speed-ups (.fast/ports -> .fast/lib); the Python stays the fallback
.venv/bin/python scripts/gen_preflight_api.py       # regenerates form/preflight_api.json (the API preflight checks names against)
.venv/bin/python scripts/proof_demo.py              # brief with a trap, a red proof row, one edit op, a green sheet (real MCP, no model)
python3 scripts/ci/next_version.py                  # the next release's version by docs/RELEASING.md, and whether it is ready
python3 scripts/ci/release_gate.py --tag vX.Y.Z     # every release condition on the tag's commit (docs/RELEASING.md, The release system)
# scripts/ci/*, scripts/status.py and scripts/compat/* run on Python 3.12 even from a Mac's system python3 (3.9): they
# start themselves again with .venv, python3.12 or uv (scripts/ci/pyver.py)
```

Branches: `main` holds releases; `dev` is where work lands first. Open pull requests against `dev`. There is one
release line, `vX.Y.Z` from `main` (a fix is a patch release): no previews, no dev builds, no update channels, and
the version is shown plain `X.Y.Z` (`docs/RELEASING.md`).
How a branch gets from a worktree to `dev` (naming, required tests, `scripts/premerge.sh`, crops, conflicts, handing
off) is `docs/WORKFLOW.md`; every wave and branch with its state is `docs/STATUS.md` (`scripts/status.py`).
