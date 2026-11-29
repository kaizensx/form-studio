<p align="center">
  <a href="https://kaizensx.github.io/form-studio/"><img src="docs/readme/banner.png" width="828" alt="Form Studio. Describe anything. The open-source AI CAD studio. Beside it, a planetary gear stage built by Form Studio: a graphite ring gear, a steel sun gear and three cyan planets, meshed."></a>
</p>

<h1 align="center">Form Studio</h1>

<p align="center"><b>An engineer-grade agent builds what you describe as real, editable CAD.</b><br>
Parametric B-rep CAD, every requirement proved on the solid, on your computer.</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-arm64.zip"><img src="docs/readme/download-macos-arm64.svg" width="168" height="56" alt="Download for macOS, Apple silicon"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-x64.zip"><img src="docs/readme/download-macos-x64.svg" width="168" height="56" alt="Download for macOS, Intel"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-windows-x64.zip"><img src="docs/readme/download-windows-x64.svg" width="168" height="56" alt="Download for Windows, x64"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest/download/FORM-linux-x64.tar.gz"><img src="docs/readme/download-linux-x64.svg" width="168" height="56" alt="Download for Linux, x64"></a>
</p>

<p align="center">
  <sub><a href="https://github.com/kaizensx/form-studio/releases/latest"><b>Version 1.2.0</b></a>: the proof sheet, design intelligence, engineering engines &nbsp;·&nbsp; <a href="#new-in-12">What is new</a> &nbsp;·&nbsp; <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#try">Try it in your browser</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#tour">A tour of the app</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/#faq">Questions</a> &nbsp;·&nbsp; <a href="https://kaizensx.github.io/form-studio/docs/">Docs</a> &nbsp;·&nbsp; <a href="https://discord.gg/b6ZgyndkmS">Discord</a></sub>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/building-dark.svg">
    <img src="docs/readme/building-light.svg" width="828" alt="The Form Studio 1.2.0 workspace, drawn, while a design builds: a sensor case, line 6 of the tree, Board screw holes, being built. The design and the four modes stand across the top, the ribbon of tools under them from edge to edge, and under the ribbon the conversation's column with the project rail inside it, the stage, the view cube and the tree. The part stands in a pool of light with its size so far on dimension lines; the features built so far are solid and the rest of the design is a faint plot. The tree lists the 13 features in build order.">
  </picture>
</p>

<p align="center"><sub><b>New in 1.2.</b> Design intelligence: sourced rules, a critique, intent edits and feature repair. One feature per operation, with every value a parameter. Engines for strength, drawings with GD&T, CNC, sheet metal, cost and tolerances. Modules pinned from Form Studio's own mirror. <a href="#new-in-12">Details</a>.</sub></p>

<p align="center">
  <img src="docs/readme/made-planetary.jpg" width="202" alt="A planetary gear stage: a steel sun gear, three cyan planets and a graphite ring gear.">
  <img src="docs/readme/made-ratchet.jpg" width="202" alt="A ratchet wrench pulled apart into its handle, wheel, pawl and cover.">
  <img src="docs/readme/made-vase.jpg" width="202" alt="A copper vase with spiral flutes.">
  <img src="docs/readme/made-game-chest.jpg" width="202" alt="A stylised treasure chest as a textured game asset.">
  <br>
  <img src="docs/readme/made-cam.jpg" width="202" alt="A cam and follower mechanism on a base plate.">
  <img src="docs/readme/made-shade.jpg" width="202" alt="A domed lampshade perforated with rows of holes that grow towards the rim.">
  <img src="docs/readme/made-speaker.jpg" width="202" alt="A cube speaker with a perforated grille.">
  <img src="docs/readme/made-bottle.jpg" width="202" alt="A clear bottle with a blue screw cap.">
  <br>
  <sub>Mechanisms, assemblies, organic shells, products and game assets (Beta): every picture is a real build, an original design written as parametric code. <a href="https://kaizensx.github.io/form-studio/#make">See what it makes</a> · <a href="https://kaizensx.github.io/form-studio/measure/">How we measure</a></sub>
</p>

<p align="center">
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/ci.yml?query=branch%3Amain"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/ci.yml?branch=main&label=CI&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/actions/workflows/codeql.yml"><img alt="CodeQL" src="https://img.shields.io/github/actions/workflow/status/kaizensx/form-studio/codeql.yml?branch=main&label=CodeQL&style=flat-square"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/kaizensx/form-studio"><img alt="OpenSSF Scorecard" src="https://img.shields.io/ossf-scorecard/github.com/kaizensx/form-studio?label=OpenSSF%20Scorecard&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/kaizensx/form-studio?label=release&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/kaizensx/form-studio/total?style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/github/license/kaizensx/form-studio?label=licence&style=flat-square"></a>
  <a href="https://github.com/kaizensx/form-studio/discussions"><img alt="Discussions" src="https://img.shields.io/github/discussions/kaizensx/form-studio?style=flat-square"></a>
</p>

**Form Studio is the open-source AI CAD studio: describe anything, and an engineer-grade agent builds it as real, editable CAD.** Type what you need, drop a photo or a sketch, or bring a part. The agent of your choice writes a parametric design as code, and the CAD kernel builds it as a B-rep solid while you watch: features you can click, parameters you can change, and every revision checked on the solid itself. Take it out as STEP for your CAD program or a CNC shop, as meshes for renders and the web, or to your own slicer if you print. Everything runs on your computer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-1-dark.svg">
    <img src="docs/readme/numbers-1-light.svg" width="414" alt="174 MCP tools for any agent. 20 design skills your agent loads.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/numbers-2-dark.svg">
    <img src="docs/readme/numbers-2-light.svg" width="414" alt="18 agent apps, model APIs and local models. 0 uploads of your files by Form Studio on its own.">
  </picture>
</p>

<a id="new-in-12"></a>
## New in 1.2

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-proof-dark.svg">
    <img src="docs/readme/feature-proof-light.svg" width="414" alt="The proof sheet of a bolted flange: the bore, the boss and the wall thickness pass; 4 x Ø5.2 mm on a Ø60 mm bolt circle fails, because the holes were made Ø5. One edit op, set_param hole_d = 5.2, rebuilds the holes, and all 4 requirements pass at r02.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-intel-dark.svg">
    <img src="docs/readme/feature-intel-light.svg" width="414" alt="Design intelligence: the critique of the gusseted bracket in five parts; the safe fix root_r = 2 raises its score from 96.2 to 97.8 and can be undone. 12 design rules with their sources; preflight catches 20 of 20 of each new mistake, with 0 false alarms on 67 exemplars.">
  </picture>
</p>

| | |
|---|---|
| **The proof sheet** | The brief's numbers become requirements with a tolerance and a source. An audit refuses a brief whose numbers cannot all hold, before any code. After each build the kernel measures every requirement on the solid and marks it PASS, FAIL or UNPROVEN, with the feature that must meet it. |
| **Design intelligence** | Twelve design rules, each with its source, checked on the design's parameters. A critique in five parts (manufacturability, strength, aesthetics, editability, ergonomics) ranks fixes; a safe fix is applied as one revision and undone rule by rule. Intent edits ("taller", "stronger", "lighter") keep the ratios and leave the fits alone. A failing fillet, chamfer, boolean, loft or shell gets the known rewrites tried. Design tables make a checked family of variants, and any design can be explained in words. Preflight catches 20 of 20 of each new mistake before the kernel runs, with 0 false alarms on 67 exemplars ([benchmark](docs/benchmarks/design-intel.md)). |
| **One feature per operation, every value a parameter** | A feature makes one operation. Preflight warns when one joins several, and one edit splits it, accepted only when the solid stays the same. Sizes, offsets, angles, counts and radii an agent writes become parameters named after the feature. |
| **174 MCP tools** | Five new ones: `design_rules`, `intent_edit`, `repair_feature`, `design_table` and `explain_design`. |

## How it works
## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/steps-1-dark.svg">
    <img src="docs/readme/steps-1-light.svg" width="414" alt="1, Describe: words, a photo, a sketch, a part or a link. 2, Build: your agent writes real parametric CAD, and it grows in front of you.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/steps-2-dark.svg">
    <img src="docs/readme/steps-2-light.svg" width="414" alt="3, Review: every revision is checked on the solid itself; 5 of 5 checks pass on the planetary gear stage. 4, Make: STEP for CAD and CNC, meshes for renders, your slicer if you print.">
  </picture>
</p>

Form Studio sits between your agent and the CAD kernel and keeps the record of what was designed, checked and released. Every number carries how it is known, every revision is kept, and an output is current only when it exists under the hash of its inputs, so a changed clearance invalidates exactly what depends on it.

<details>
<summary><b>What runs where</b></summary>
<br>

```mermaid
flowchart LR
  you(["You: words, a photo,<br/>a sketch, a part, a link"]) --> agent["Your agent<br/>app, model API or local model"]
  agent -- "174 MCP tools · form CLI" --> engine["Form Studio engine<br/>parameters with provenance<br/>revisions · hashed outputs"]
  engine --> kernel["CAD kernel<br/>B-rep solids, feature by feature"]
  kernel --> checks["Checks<br/>solid · mesh · fits · joints"]
  checks --> release{{"You approve<br/>files frozen with SHA-256"}}
  release --> out["STEP · STL · OBJ · GLB<br/>renders · your slicer"]
  classDef datum fill:#3ee6ff,stroke:#0b0b0c,color:#0b0b0c
  classDef plate fill:#19191a,stroke:#2f2f31,color:#f4f3f1
  class release datum
  class agent,engine,kernel,checks,out plate
```

| Principle | What it means |
|---|---|
| **Local** | Form Studio never uploads your files on its own. With a cloud AI agent, the conversation and the renders you share go to that agent's provider. |
| **A person releases** | Agents propose and build; only you approve the files. |
| **Every number says how it is known** | Computed, heuristic, modelled, simulated, measured or assumed. |
| **Nothing exists only in the window** | Every action is also a `form` command and an MCP tool. |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
</details>

## The workspace

A design has four modes: **Design**, **Check**, **Make** and **Document**, each with one line of state (how many features, what is left to review, which routes are ready, how many sheets). The mode's tools stand in a labelled ribbon in captioned groups, the model, each result, the drawing and the report open as document tabs beside the design's name, and a project rail keeps Home, the Bench and your recent designs one click away. The pane on the right is the mode's chapter of the **Bench** (⌘B for all of it): every study, route and document in one row grammar, a state, a name, a short number and the word that says how it is known.

| | |
|---|---|
| **Results on the part** | Select a row and its result is drawn on the design from the file its engine stored: the stress field with its peak, held faces and loads, singular zones hatched; manufacturability per face with each fix previewed as a ghost; CNC toolpaths with a timeline and the simulated stock; bends folding flat and back; motion over its cycle with the smallest gap; the tolerance loop's faces; the drawing sheet, whose dimensions you type over. A strip under the part gives the scale, how the result is known and what it does not tell. |
| **Analysis maps and shading** | Zebra stripes, curvature (mean, Gaussian or largest) and draft against a pull direction with a threshold, computed from the B-rep, each legend stating its limits. Five shadings: Studio, Clay, Technical with hidden edges dashed, X-ray and Silhouette. A hatched section cap, before and after on the stage, and a view cube with all 26 views. |
| **Change it where it stands** | Drag a face or a round feature's handle and the part rebuilds in the kernel as it moves; move, rotate and scale with the gizmo, written into the design; type the value while you drag; double-click an overall dimension on the model and type the size, and Form Studio solves the parameter that sets it. Each is one revision, refused with the reason when the design cannot take it. |
| **A card for every feature** | Fillets, chamfers, holes, patterns, shells, extrudes, cuts, revolves, sweeps, lofts, ribs, mirrors and drafts open as property cards. Extrude and cut take end conditions (blind, through all, up to next, up to a face or a vertex, offset, mid-plane, a second direction, draft, thin wall), previewed in the kernel with the change in volume, then OK or Cancel. |
| **Every number editable** | Sizes, offsets, angles, counts and radii an agent writes become parameters named after the feature, and a code feature's card shows each operation's numbers. One feature makes one operation, and a click picks one part alone, then its feature, its face and its edge. |
| **Knowledge** | The Overview's Knowledge page keeps what the design is, its notes, decisions and open questions, each with its evidence, and requirements, a PRD, an FMEA or a design review from templates. Your agent reads it in every conversation. |
| **A first run that builds something** | Welcome, the agent to start with, 3D models or 3D printing, then three parts to try, each a real brief built in the kernel, and a guided first edit. |

More in [docs/APP.md](docs/APP.md).

## Design

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-start-dark.svg">
    <img src="docs/readme/feature-start-light.svg" width="414" alt="Start from anything: words, a photo with a coin for scale, a sketch with real dimensions, a STEP, STL or 3MF part, a PDF drawing or a link, in one composer.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-shape-dark.svg">
    <img src="docs/readme/feature-shape-light.svg" width="414" alt="Shapes, not just boxes: an ergonomic mouse shell, 64.1 × 118.6 × 38.0 mm, lofted through rounded sections and hollowed to an even 1.8 mm wall, with a thumb scoop, split buttons and a wheel slot.">
  </picture>
</p>

Start from words, a photo with a card or coin for scale, a sketch with real dimensions, a part to design around, a PDF drawing or a link. For a new idea the agent proposes several genuinely different concepts, each a real CAD model, and you pick one. When a number decides the fit, it asks you to measure it and shows where. The result is a parametric design, not a frozen mesh: every face belongs to a named feature, and every parameter has a unit, a range and a source.

**Design intelligence** reviews what was built. Twelve design rules, each with its source, are checked on the design's parameters; a score covers manufacturability, strength proxies, aesthetics and editability, and the fixes are ranked as edits you can apply as one revision and undo rule by rule. Say "taller", "stronger" or "lighter" and the change keeps the design's ratios and leaves its fits alone. A failing fillet, chamfer, boolean, loft or shell gets the known rewrites tried for it, a design table makes a checked family of variants, and any design can be explained in words. The [benchmark](docs/benchmarks/design-intel.md) runs it on 57 exemplars.

## Engineer

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-gears-dark.svg">
    <img src="docs/readme/feature-gears-light.svg" width="414" alt="Mechanisms that mesh: the planetary gear stage seen from above, turning with the carrier held: sun 12, planets 18, ring 48 teeth; 1 : 5 with the ring held, 1 : 4 reversed with the carrier held.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-move-dark.svg">
    <img src="docs/readme/feature-move-light.svg" width="414" alt="Assemblies that move: the hinged box's lid swings on the lid hinge from 0 to 110 degrees; the lid hinge moves freely, 0 mm³ at 107 positions.">
  </picture>
</p>

Agents design with engineering parts that carry their sources: ISO 273 screw clearances, heat-set insert pockets, nut traps, bearing seats, printable threads and involute gears. Assemblies are declared as parts, joints and mates; every joint is swept through its range and checked for collisions, with Assembled and Exploded views and assembly instructions as a PDF. Constraints refuse impossible combinations with the feature, the parameters and a way forward, and an optimiser finds the best values under the requirements you state.

The **parts catalogue** carries maker hardware from the makers' own drawings: NEMA 8 to 23 steppers, T-slot profiles with their nuts and brackets, miniature linear rails, bearings and idlers, single-board computers and microcontroller boards, servos, fans, micro switches, buttons and DC jacks. Each is a parametric model whose every number names the datasheet, where on it and the date it was read; see it over its mating cut, and place it on a picked hole or face in one action, with the cut made, the part in the parts list and the fit checked ([docs/PARTS_CATALOGUE.md](docs/PARTS_CATALOGUE.md)).

Under the design, the engineering engines run on the solid itself: strength studies with a stated error and named singularities, engineering drawings with ISO 286 fits and GD&T, STEP with PMI, tolerance stack-ups found through the mates, inverse design and topology optimisation written back as features, lattices, calculators that write the part, mass properties from the B-rep and motion studies.

Bring a circuit board (a `.kicad_pcb` board file or IDF) and the agent makes an enclosure around it: standoffs on its mounting holes, openings aligned to its connectors, a lid with a lip. The board is checked against the enclosure on the solids at every revision, so a moved connector or a taller part shows up as a failed check; with the Board module installed, its DRC and ERC run on the board and it writes the fab files ([docs/BOARDS.md](docs/BOARDS.md)).

A library of design helpers gives the agent proven building blocks for mechanisms (hinges, snap fits, bayonets, ratchets, cams, gear trains and planetary sets), for surfaces (lofts, sweeps, shells and variable fillets), for organic forms (helmet shells, grips, handles) and for texture (knurls and embossed patterns on the solid itself, fine grain as a mesh texture), each with typed fallbacks and a clear error when a value cannot work.

## Reconstruct

Bring the part you already have, from whatever program or scanner made it: STEP, IGES, STL, OBJ, 3MF, PLY, glTF, Collada, VRML, VTK, a point cloud (XYZ, PTS, LAS, E57), a DXF or SVG drawing, or a zip of them. A board, a phone or a motor becomes a reference the design is built around, with clearance cut from the real geometry. A photo of a broken part with a card or coin beside it starts **Replace a broken part**: sizes estimated from the photo stay *assumed* until you measure the ones that decide the fit, then the agent designs the replacement and strengthens it where it broke.

Whatever you bring is assessed first. **Triage** reads a mesh, a STEP, a photo, a sketch, a PDF, a link or plain words, says what it is and takes the right route by itself; `form triage FILE` prints the same assessment in a terminal. A mesh is repaired on a copy (sliver triangles, flipped faces, small holes, flat openings, loose debris; every repair is listed and no vertex is moved) and classed mechanical, organic or mixed from its own surface.

| What you bring | What it becomes |
|---|---|
| A mechanical part that closes | Parametric CAD, verified against the mesh |
| A smooth closed sculpt | A surface body: NURBS faces over a cage you can edit, with STEP |
| A scan or sculpt with fine detail, handles or many triangles | A mesh body with Scale and Flat base, into which exact CAD features are cut |
| Several closed bodies | One design, one part per body |
| A surface that does not close | A reference to design around; nothing is guessed |

**Make editable** turns a mechanical mesh or scan into CAD you can change: it always builds an exact solid from the triangles, then fits planes, cylinders, cones, spheres and tori where the surface allows and, for a part that is one extrusion or one revolution, rebuilds the profile, holes and patterns as parameters. A report gives the two-sided deviation, the volume change and how much of the area became parametric; anything that does not fit within tolerance stays exact rather than being guessed.

## Review

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-proved-dark.svg">
    <img src="docs/readme/feature-proved-light.svg" width="414" alt="Proved on the solid: 7 of 8 checks pass on the planetary gearbox and one asks for a look; 7 computed and 1 heuristic.">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-release-dark.svg">
    <img src="docs/readme/feature-release-light.svg" width="414" alt="Release what you approved: STEP, STL, OBJ and GLB of the planetary gear stage with their SHA-256 hashes.">
  </picture>
</p>

Every revision is checked on the B-rep and its mesh: a valid solid, a closed export mesh, the STL against the CAD volume, the STEP re-imported in FreeCAD, fits, joints and loads. Each result says whether it was computed, a stated rule of thumb or a model. Compare any two revisions on the solids themselves, branch, keep variants, and go back at any point. Only a person approves a release, and its files are frozen with their hashes and a report of every check. For the part you made, a test plan says what to measure, with which instrument and limits, and the results report holds only what was measured: it is never a pass while anything is unchecked. **Scan check** measures a 3D scan of the made part against the design: aligned, its signed deviation drawn on the part, the regions beyond the tolerance, fitted spheres, cylinders and planes with their uncertainties, and the scan's accuracy kept assumed until you give it ([docs/SCAN_CHECK.md](docs/SCAN_CHECK.md)). Designs and conversations are backed up on a schedule to a folder you choose, or a Git repository you own.

## Make it

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-slicer-dark.svg">
    <img src="docs/readme/feature-slicer-light.svg" width="414" alt="Your slicer, if you print: one layer of the planetary gearbox, its ring, gears and carrier laid out on the plate, drawn line type by line type from the slicer's G-code by the Slicing module, with a slicer for most printers and one each for Bambu, Prusa, QIDI, Elegoo and Snapmaker printers.">
  </picture>
</p>

One design, the output you need:

| Output | What you get |
|---|---|
| **CAD exchange** | STEP from the B-rep, re-imported in FreeCAD as a check; a native FreeCAD PartDesign feature tree (sketches, pads, holes, fillets, patterns, a spreadsheet of the parameters) with editable history, recomputed in FreeCAD and checked against the solid; and OpenSCAD designs welcome as a source. |
| **CNC, laser and moulding** | Mark a design *Just a 3D model* for its process: its thinnest feature is compared with what that process can make, and no print checks get in the way. Give it an engineering material (aluminium 6061 or 7075, steel, stainless, brass, titanium, woods, POM and more) for its look and its computed mass. 3-axis toolpaths and G-code run on a stock model that measures gouge and leftover; manufacturability for CNC, moulding and printing comes with fixes that are proved by checking again; and cost per process comes from sourced, dated rates. |
| **Sheet metal and cut services** | Bent parts from flanges, hems and reliefs, a flat pattern DXF proved by folding back, and a preflight against a cut service's dated rule tables per material and thickness, each row ✅, ❌ or ❓ with its page and date. Nothing is uploaded and nothing is ordered. |
| **Textures** | Knurl, hex, leather, wood, carbon, brick, Voronoi or any grayscale image as one feature with two parameters: the STEP keeps the smooth solid, the meshes carry the texture, and every result is audited closed with no crossing triangles ([docs/TEXTURES.md](docs/TEXTURES.md)). |
| **Process meshes** | Watertight, sliver-free meshes of the solid at a target edge length, with min angle, aspect, slivers and deviation from the surface stated beside the kernel's own tessellation ([docs/MESHING.md](docs/MESHING.md)). |
| **Renders and the web** | OBJ and GLB, four-view sheets, turntable videos and photoreal renders in Blender. |
| **Game engines (Beta)** | Four levels of detail inside triangle budgets, UVs, baked textures and collision, for Unreal, Unity, Godot and glTF. Every asset passes its technical checks; visual quality is still improving. |
| **3D printing (optional)** | Your own slicer with your printer's presets, slices played back layer by layer, every printer you have compared, fits modelled against your printer's accuracy. Turn it on when you print; it stays out of the way when you do not. |

Also in Form Studio: makers' generators for name tags, lithophanes, Gridfinity bins, knobs, hooks, hinged boxes, threaded jars and spur gears in one click, automatic refinement you can undo change by change, a switch in Settings for every engine you install, concepts that come back as several genuinely different designs, screw bosses and snap-fit hooks placed with a click, text on any flat face, what changed between two revisions on the solids, assembly instructions as a PDF and turntable videos. All of it is in the [changelog](CHANGELOG.md) and [docs/FEATURES.md](docs/FEATURES.md).

> [!NOTE]
> Nothing on this page is mocked up. The parts are the CAD kernel's own meshes and edges, and the gears turn by their own tooth counts. The two designs at the top are parametric CAD code in [`scripts/readme_designs/`](scripts/readme_designs), built through the same `create_design` tool an agent calls; the checks, ratios, G-code layer, joint sweep and file hashes are what a real run of the engine produced. [`scripts/readme_art.py`](scripts/readme_art.py) draws every picture again from a fresh run.

## Install

Download the app for your platform and open it. The first start installs what is missing (the standard-parts libraries, an agent and its sign-in, and a slicer only if you print), one click of consent each, in its own window.

The first start asks what you want to make and installs only that: mechanical parts, an agent, photoreal renders, CAD exchange, mesh to CAD, or 3D printing. Turn any of them on later in Settings › Set up for.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-modules-dark.svg">
    <img src="docs/readme/feature-modules-light.svg" width="414" alt="The module mirror: each module's files with their size and SHA-256, the Stable, Preview and Dev update channels and rollback.">
  </picture>
</p>

**Modules come from Form Studio's own mirror, at the version it was tested with.** Every file a module or program uses is listed in a lock that ships with the app, with its size and SHA-256, and installs from the mirror into Form Studio's own folder, never a system folder and without administrator rights; a copy you installed yourself can run instead. A daily compatibility watch runs every new release of each program through Form Studio's adapters on macOS, Windows and Linux, and Settings › Modules says on each row whether the version that runs is known to work ([Compatibility](https://kaizensx.github.io/form-studio/compat/)). Settings › Setup & Updates measures this computer, lists what you have and what you need for what you make, sets it all up in one click, checks the health of what is installed with Repair, and takes app updates in Stable, Preview or Dev channels, applied on restart with one-click rollback ([docs/SETUP_AND_UPDATES.md](docs/SETUP_AND_UPDATES.md)).

<details>
<summary><b>macOS</b> &nbsp;·&nbsp; Apple silicon and Intel</summary>
<br>

Download [`FORM-macos-arm64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-arm64.zip) or [`FORM-macos-x64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-macos-x64.zip), unzip it, then right-click **Form Studio.app** › **Open** the first time. Or from a terminal:

```bash
curl -LsSf https://raw.githubusercontent.com/kaizensx/form-studio/main/install.sh | sh
form app
```
</details>

<details>
<summary><b>Windows</b> &nbsp;·&nbsp; 10 and 11</summary>
<br>

Download [`FORM-windows-x64.zip`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-windows-x64.zip), unzip it and run `FORM.exe`; in SmartScreen choose **More info** › **Run anyway**. Or from a terminal:

```powershell
uv tool install --python 3.12 "form-studio[all] @ git+https://github.com/kaizensx/form-studio"
form app
```
</details>

<details>
<summary><b>Linux</b> &nbsp;·&nbsp; x64</summary>
<br>

Download [`FORM-linux-x64.tar.gz`](https://github.com/kaizensx/form-studio/releases/latest/download/FORM-linux-x64.tar.gz), unpack it and run `FORM/FORM`. Or from a terminal:

```bash
curl -LsSf https://raw.githubusercontent.com/kaizensx/form-studio/main/install.sh | sh
form app
```
</details>

Every release ships with `SHA256SUMS`, signed build provenance and an SBOM, and is published only when its commit passes the release gate ([docs/RELEASING.md](docs/RELEASING.md)). The [Status page](https://kaizensx.github.io/form-studio/status/) shows the latest versions, the last nightly run per system and the mirror's health.

## Use it from your agent

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-talk-dark.svg">
    <img src="docs/readme/feature-talk-light.svg" width="414" alt="Talk to any model. Agent apps: Claude Code, Codex, Gemini CLI, Cursor CLI, OpenCode, Qwen Code, GitHub Copilot CLI. Model APIs: Anthropic, OpenAI, Gemini, OpenRouter, Mistral, xAI, DeepSeek, Groq. Local: Ollama, LM Studio, llama.cpp.">
  </picture>
</p>

Form Studio is an MCP server. Add it once and your agent can design, check, review and prepare a release from its own window while the open app follows along. `form setup` finds the agents on your computer and writes the entry for you.

<details>
<summary><b>Claude Code</b></summary>
<br>

```bash
claude mcp add --scope user form -- form-mcp
```

Twenty design skills (intake, parametric design, industrial design, assemblies and mechanisms, remodel from mesh, strength studies, design review and more) install as a plugin:

```bash
claude plugin marketplace add kaizensx/form-studio
claude plugin install form@form-studio
```
</details>

<details>
<summary><b>Codex</b></summary>
<br>

```bash
codex mcp add form -- form-mcp
```
</details>

<details>
<summary><b>Gemini CLI</b> &nbsp;·&nbsp; <code>~/.gemini/settings.json</code></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

<details>
<summary><b>Cursor</b> &nbsp;·&nbsp; <code>~/.cursor/mcp.json</code></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

<details>
<summary><b>Claude Desktop and any other MCP client</b></summary>
<br>

```json
{ "mcpServers": { "form": { "command": "form-mcp" } } }
```
</details>

Agents follow the same rules as the app: units in millimetres, preview before commit, provenance kept honest, and no release without a person. The guide for coding agents is [AGENTS.md](AGENTS.md); every tool is in [docs/MCP.md](docs/MCP.md).

## Headless

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/feature-headless-dark.svg">
    <img src="docs/readme/feature-headless-light.svg" width="414" alt="Everything headless: form state planetary-gearbox prints the design as JSON, with every parameter's provenance and every check.">
  </picture>
</p>

Every action is a `form` command that prints JSON, and every MCP tool can be called as `form tool NAME '{json}'`.

```bash
form start --text "a planetary stage, 1:5, on a 5 mm shaft" --purpose model    # start from words
form start --text "a hook for my headphones under the desk" --photo desk.jpg    # from words and a photo
form new "Desk stand" device_stand device_width=75.6                            # from a building block
form commit desk-stand lean=18 --expect-head 1                                  # a new revision, rebuilt and checked
form diff desk-stand 1 2 --png diff.png                                         # what changed in the solid
form triage scan.stl                                                            # what a file is, and the route it takes
form tool get_project '{"project": "desk-stand"}'                               # any MCP tool, from the shell
```

| | |
|---|---|
| **Every command** | [docs/CLI.md](docs/CLI.md) |
| **174 MCP tools** | [docs/MCP.md](docs/MCP.md) |
| **How the engine is built** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| **Strength studies and their verification** | [docs/STRENGTH.md](docs/STRENGTH.md) |
| **Engineering calculators and their verification** | [docs/CALCULATORS.md](docs/CALCULATORS.md) |
| **CNC toolpaths and their stock simulation** | [docs/CAM.md](docs/CAM.md) |
| **Print physics: orientation, strength as printed, warp risk** | [docs/PRINT_PHYSICS.md](docs/PRINT_PHYSICS.md) |
| **Inverse design and topology optimisation, with their verification** | [docs/OPTIMISATION.md](docs/OPTIMISATION.md) |
| **Cost per process, with sourced rates** | [docs/COST.md](docs/COST.md) |
| **Tolerance stack-up and its verification** | [docs/TOLERANCES.md](docs/TOLERANCES.md) |
| **Lattices and TPMS infill, with their verification** | [docs/LATTICES.md](docs/LATTICES.md) |
| **Displacement textures as a feature** | [docs/TEXTURES.md](docs/TEXTURES.md) |
| **Process-grade meshes with their quality numbers** | [docs/MESHING.md](docs/MESHING.md) |
| **Scan check: a scan against the design** | [docs/SCAN_CHECK.md](docs/SCAN_CHECK.md) |
| **A profile from a photo, and four-bar synthesis** | [docs/PHOTO_AND_LINKAGES.md](docs/PHOTO_AND_LINKAGES.md) |
| **Manufacturability, with proved fixes** | [docs/MANUFACTURABILITY.md](docs/MANUFACTURABILITY.md) |
| **Sheet metal, flat patterns and service preflight** | [docs/SHEET_METAL.md](docs/SHEET_METAL.md) |
| **Parts from the makers' own drawings** | [docs/PARTS_CATALOGUE.md](docs/PARTS_CATALOGUE.md) |
| **Makers' generators: name tags, lithophanes, bins, jars, gears** | [docs/MAKERS.md](docs/MAKERS.md) |
| **Design intelligence benchmark** | [docs/benchmarks/design-intel.md](docs/benchmarks/design-intel.md) |
| **Setup, modules and updates** | [docs/SETUP_AND_UPDATES.md](docs/SETUP_AND_UPDATES.md) |
| **Releases and supported versions** | [docs/RELEASING.md](docs/RELEASING.md) |

## Community

**[Join the Form Studio Discord](https://discord.gg/b6ZgyndkmS)**: help, the things people made, ideas and every release as it ships.

| | |
|---|---|
| **[Q&A](https://github.com/kaizensx/form-studio/discussions/categories/q-a)** | How to do something, or help with setup. |
| **[Agents and models](https://github.com/kaizensx/form-studio/discussions/categories/agents-models)** | Which agents and models design well, and how to connect them. |
| **[Ideas](https://github.com/kaizensx/form-studio/discussions/categories/ideas)** | Talk an idea through before it becomes a feature request. |
| **[Show and tell](https://github.com/kaizensx/form-studio/discussions/categories/show-and-tell)** | The things you made, and how they came out. |
| **[Printers and slicers](https://github.com/kaizensx/form-studio/discussions/categories/printers-slicers)** | Presets, filaments and slicer questions, answered by people who print. |

**Contributing.** Design helpers, agent integrations, software adapters and measured results are all welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Branch from `dev` and open the pull request against it.

**Security.** Report a vulnerability privately as described in [SECURITY.md](SECURITY.md). [Code of Conduct](CODE_OF_CONDUCT.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md)

## Licence

Form Studio is MIT licensed, except the folder [`form/recon/cadfit/`](form/recon/cadfit/PERMISSION.md), which is under its own licence (CC BY-NC 4.0, non-commercial). The Gridfinity system was created by Zack Freedman and SKÅDIS is a product of IKEA; Form Studio's building blocks follow their published dimensions and are not affiliated with either.

[Open-source licences](THIRD_PARTY_NOTICES.md)
