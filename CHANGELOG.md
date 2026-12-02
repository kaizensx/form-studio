# Changelog

## Unreleased

### Added

- **A check for any FreeCAD PartDesign file.** `inspect_fcstd` (and `form fcstd lint FILE`) opens a `.FCStd` in FreeCAD and says, in plain words with the native fix for each: how many Bodies carry geometry, whether the part is one valid solid backed by its Tip, every baked or non-PartDesign shape (Part::Feature, Part primitives, binders, a base feature, a Boolean of Bodies), features after the Tip, and any feature that changed nothing, such as a Pocket that cuts air. It reports face, edge and vertex counts, volume, area and the boxes, and with a list of dimensions it says where each one is held (a sketch, a feature, only the solid, only a spreadsheet cell) or the nearest values when the model lacks it.
- **Read drawings sent as pictures.** `read_document` looks closer: a region of the page enlarged up to six times (a
  PDF rendered again at that resolution). `drawing_views` finds the views, the title block and the notes on a sheet,
  names the views from their layout and returns a readable tile of each, with text and its confidence when the
  optional OCR module is installed. `drawing_to_cad` answers a picture with its views to read instead of refusing it.
- **Compare a model with its drawing.** `compare_drawing` lays a design or an .FCStd, STEP or BREP file over the
  drawing's views at one shared scale, shows where lines agree and where they do not, and judges the dimensions you
  typed against the model.

### For agents

- **Refusals that name the input.** A tool no longer fails with a bare "Error executing tool": a sketch, a revolve's axis, an import or a missing parameter is refused with the field to change and the form it takes.
- **Sketches an agent can find.** `design_guide(topic="sketch")` gives the exact sketch schema with worked examples (a revolve's half section, a cut, holes); common spellings (`type`, `a`/`b`, `from`/`to`, `center`, `radius`) are read as the canonical form.
- **A full specification is built.** A request whose dimensions are given is built with staged advice instead of being refused for a brief and plan; the staged route stays for vague, styled and many-part designs.
- **Quieter results.** `create_design`, `update_design`, `add_feature` and `edit_design` answer with a short status (`verbose=True` for the whole project), and the core design guide is split into topics (sketch, hardware, assemblies, marks, robust, openscad).

## 1.0.0 (2026-12-02)

Form Studio is an open-source AI CAD studio for macOS, Windows and Linux. Describe a part or a product in words, a
sketch, a photo or a mesh; your agent writes it as parametric CAD, a real CAD kernel builds it, and Form Studio checks
every revision on the solid and keeps a record of how each number is known. Printing is there when you want it.

If you installed an earlier test build of Form Studio, download this release once by hand; it does not update from those builds.

### Design

- **Start from anything.** Words, a sketch with real dimensions, a photo with a card, coin or ruler for scale, a PDF drawing, a link, or a STEP, STL or 3MF part. A triage step says what it is and takes the right route.
- **Bring files from any program.** STL, OBJ, 3MF, PLY, OFF, AMF, glTF, Collada, X3D, VRML and VTK meshes; XYZ, PTS, LAS and E57 point clouds; STEP, IGES and BREP as exact CAD; DXF and SVG profiles; zip archives of any of them.
- **Concepts first.** A new idea comes back as several genuinely different concepts, each real CAD; the one you pick becomes the design and the others stay behind it as alternatives.
- **Parametric, editable CAD.** The design grows feature by feature while you watch. One feature makes one operation, every value is a named parameter, and a change rebuilds only what depends on it. Drag a face, type a dimension on the model, pick a fillet's edges again or edit the code beside the tree.
- **Design intelligence.** Sourced design rules, a critique with ranked fixes you can undo, intent edits ("taller", "lighter") that keep fits alone, and repairs for a failing fillet, boolean, loft or shell.

### Proof

- **The proof sheet.** A brief becomes a contract: each requirement with its tolerance and source, measured by the kernel on the solid and marked PASS, FAIL or UNPROVEN.
- **Every number says how it is known.** Computed, heuristic, modelled, simulated, measured or assumed. Only a person approves a release, and its files are frozen with SHA-256 hashes and a report of every check.

### Assemblies and mechanisms

- **Assemblies that move.** Joints form chains, mates are fits rather than collisions, and every joint is swept through its range for collisions. Drag a part along its joint; Assembled, Exploded and Print layout views, and assembly instructions as a PDF.
- **Gears, hinges, snaps and threads.** Built from a helper library and checked as fits, with parts from the makers' own drawings (steppers, rails, T-slot, boards, servos, fans) placed on a picked hole.

### Mesh to CAD

- **Meshes become editable designs.** A mesh, scan or sculpt is repaired, every repair listed, and rebuilt as clean CAD checked against it. Compare routes side by side, each with its deviation map; a moved mesh is aligned first.

### Engineering and making

- **Drawings.** Engineering drawings with ISO 286 fits, GD&T and STEP with PMI.
- **CAM.** 3-axis CNC toolpaths run on a stock model, sheet metal with flat patterns, and cost per process.
- **Studies.** Strength with a stated error and a second solver, tolerance stack-ups through the mates, topology optimisation, lattices, textures, scan checks and mass properties.
- **Printing, when you want it.** Off until you turn it on. Your own slicer slices every revision with your printer's presets, the print plays back from the G-code, and every printer you have is compared side by side.

### Agents

- **Any agent, any model.** Agent apps, model APIs and local models, chosen on Home and per conversation.
- **MCP and the CLI.** 182 MCP tools and 28 design skills for any agent, and every action as a `form` command that prints JSON.
- **Live progress.** The live line names the tool that runs, the feature being built and the plan's step, with the steps that finished last and their times. A large design's exports and proofs run in the background.
- **Resume after network drops.** A dropped network is waited for and the request goes on from its last finished step on the same session. Retry continues from where it stopped instead of starting again.

### Privacy and licence

- **Private by default.** One anonymous daily count with an off switch. Usage statistics are opt-in, sent as a daily summary of counts and ranges, never designs, text, paths or names, kept 12 months in the EU and deleted on request.
- **You choose, on Home.** A calm card asks once whether to share statistics; "Yes, help improve Form Studio" and "No thanks" weigh the same, and it links to exactly what is sent.
- **Problem and crash reports (opt-in).** Where in Form Studio's own code a problem happened, never the message, your files or values; Settings › Privacy shows each record as it would be sent.
- **Report a problem** opens a GitHub issue with your version, system and latest problem signature filled in.
- **Community tuning.** A small signed pack of what shared statistics teach (time limits, routes, guide topics), used beside what your own computer learned. Fetching it sends nothing about you.
- **The privacy page.** Every field that can be sent is listed on the [privacy page](https://github.com/kaizensx/form-studio/blob/main/docs/PRIVACY.md).
- **AGPL-3.0-or-later with a design exception.** What you design and export is yours. Contributions are accepted under a one-time Contributor Licence Agreement.
