# Features

Everything Form Studio does, from the first idea to the released files: describe anything, and an agent builds it as
real, editable CAD. Each capability is available in the desktop app, as a `form` command ([CLI reference](CLI.md)) and
as an MCP tool ([MCP reference](MCP.md)), unless noted. 3D printing is optional and has its own section near the end.

- [Start from anything](#start-from-anything)
- [Makers' generators and generated meshes](#makers-generators-and-generated-meshes)
- [Concepts and measurements](#concepts-and-measurements)
- [Designing](#designing)
- [Design intelligence](#design-intelligence)
- [Assemblies](#assemblies)
- [Optimisation and alternatives](#optimisation-and-alternatives)
- [Parts you already have](#parts-you-already-have)
- [Standard parts and the parts list](#standard-parts-and-the-parts-list)
- [Boards and enclosures](#boards-and-enclosures)
- [Meshes rebuilt as clean CAD by the agent](#meshes-rebuilt-as-clean-cad-by-the-agent)
- [Mesh to editable CAD](#mesh-to-editable-cad)
- [The Bench: every study, route and document, as a record](#the-bench-every-study-route-and-document-as-a-record)
- [Checks and evidence](#checks-and-evidence)
- [Strength studies](#strength-studies)
- [Engineering calculators](#engineering-calculators)
- [Lattices and TPMS infill](#lattices-and-tpms-infill)
- [Textures, process meshes and scan checks](#textures-process-meshes-and-scan-checks)
- [Starts from a photo and from a motion](#starts-from-a-photo-and-from-a-motion)
- [Tolerance stack-up](#tolerance-stack-up)
- [Analysis, measurement and annotations](#analysis-measurement-and-annotations)
- [Revisions, branches and variants](#revisions-branches-and-variants)
- [Colours and materials](#colours-and-materials)
- [Mass properties and engineering materials](#mass-properties-and-engineering-materials)
- [Pictures: renders, share cards, animations](#pictures-renders-share-cards-animations)
- [Game assets](#game-assets)
- [Release](#release)
- [Engineering drawings, GD&T and PMI](#engineering-drawings-gdt-and-pmi)
- [Working with other software](#working-with-other-software)
- [Conversations and agents](#conversations-and-agents)
- [Any model, any provider](#any-model-any-provider)
- [Test plan and results report](#test-plan-and-results-report)
- [Moving and sharing designs](#moving-and-sharing-designs)
- [Building blocks for agents](#building-blocks-for-agents)
- [3D printing (optional)](#3d-printing-optional)
  - [For a printer, or just a 3D model](#for-a-printer-or-just-a-3d-model)
  - [Fit](#fit)
  - [Printers, slicing and print simulation](#printers-slicing-and-print-simulation)
- [Setup, settings and updates](#setup-settings-and-updates)
- [On GitHub](#on-github)

---

## Start from anything

![Home: one composer for words, photos, sketches, files and links, with every design below](images/home.webp)

Home is one composer for whatever you have.

| Start with | What happens |
|---|---|
| **Words** | Describe the part, typed or dictated. |
| **A photo** | Drop or paste it. With a bank card, a coin or a ruler in the picture, the agent estimates sizes from it, labels them "estimated from the photo" and keeps them *assumed* until you measure. |
| **A sketch** | Draw it on the sketch pad. The agent receives the shapes as structured geometry in millimetres, and the picture. |
| **A part** | A file to design around or start from, up to 2 GB: meshes (STL, OBJ, 3MF, PLY, OFF, AMF, glTF and GLB, Collada DAE, X3D, VRML, VTK, VTP and VTU), scans as point clouds (XYZ, PTS, LAS, E57, or a PLY of vertices), CAD (STEP, IGES, OpenCASCADE BREP), drawings (DXF, SVG) and zip archives of any of these. `form formats` lists them with their units. A file from your disk is cloned into the conversation, never read whole, so a 500 MB scan attaches at once. |
| **A drawing** | A PDF datasheet or mechanical drawing, read as images so its dimensions survive. |
| **A link** | Pasted on Home or in a chat, the engine fetches it: a file link (any part, scan, drawing or zip Form Studio reads, a PDF or a picture) is downloaded, streamed to disk with its progress. A Printables model page has its part files downloaded with the title, author and licence, kept with each file. A MakerWorld or Thingiverse page says why its files cannot be fetched and how to get them; a signed MakerWorld download link copied from your browser is fetched at once, before it expires. Any other page is passed to the agent as a link. |

Drop or paste files anywhere on Home. Under the composer, **Make it for** chooses what starts next (Anything; My
printer, only when 3D printing is on; Game asset, Beta), and **Start blank** opens an empty design in the workspace
with no agent. From a terminal:
`form start --text … --photo … --sketch … --file … --link …` or `form start --blank`.

![A photo on the composer, ready to send](images/start-photo.webp)

**The sketch pad.** Lines, rectangles, circles, arcs, freehand strokes and dimensions in millimetres, snapped to a
5 mm grid and to the points already drawn (Alt draws freely), with undo and redo. A typed dimension is *stated* and
overrides the drawn length. The agent extrudes or revolves the shapes faithfully.

![The sketch pad: a rectangle, a circle and a stated 70 mm dimension](images/sketch.webp)

**The workspace opens at once.** Sending from Home shows the design being made, with what the agent is doing, and
attaches the design the moment it exists. Each new build grows into the viewport feature by feature, in build order,
each one named as it arrives.

![A design being built, feature by feature](images/building.webp)

- **Replace a broken part.** On Home, **Replace a broken part** takes a photo of the part with a card, coin or ruler
  beside it, what it is and where it broke; the agent estimates sizes from the photo, asks for the ones that decide the
  fit and designs the replacement. `form replace`; MCP `replace_part_guide`.

## Makers' generators and generated meshes

One click on Home, one MCP tool each, or `form make`: name tags and keychains, lithophanes and reliefs, Gridfinity
bins and trays, knobs, cable clips, hooks, phone and tablet stands, drawer dividers, hinged boxes with a
print-in-place hinge sized from the fit model, threaded jars (printing or ISO metric) and spur-gear pairs. Each one
is a parametric design that passes the print checks at its presets. A mesh generator you set up (TRELLIS.2 here,
Meshy or Tripo on your key; no default) turns words or a picture into a mesh, which is split into parts and rebuilt
as CAD with a deviation map per part, labelled generated by its provider. [MAKERS.md](MAKERS.md)

## Concepts and measurements

![Concepts side by side, each a real CAD model with its size and volume](images/concepts.webp)

- **Concepts first.** For a new idea the agent proposes three or four genuinely different concepts, each a real CAD
  model, side by side and turning, with a line on each and its computed size and volume. Continue with one, or ask in
  words for a mix ("the base of A with the hook of C"). Concepts the agent builds in several goes land in the same
  picker as they finish, with a card for the ones still building. MCP `propose_concepts`, `pick_concept`,
  `list_concepts`; `form concepts`.
- **The pick is the design.** The concept you pick becomes the conversation's design. The ones you passed over, and a
  first attempt a later design replaced, stay behind it as alternatives in its family, not as separate designs on
  Home and in the project rail.
- **Measure this.** When the agent needs a real number it shows where to measure on a picture or a diagram, the unit,
  the tolerance that matters and what the design assumes now. The number you enter is committed as a new revision
  with how you measured it (calipers, ruler, tape, or an estimate kept as *assumed*), and the part updates. MCP
  `ask_measurement`.

![Measure this: where to measure, the tolerance, and what the design assumes now](images/measure-this.webp)

## Designing

- **A real CAD kernel.** Every design is B-rep geometry built by the CAD kernel, exported as STEP, STL,
  OBJ and GLB. Designs are Python or OpenSCAD.
- **Parameters with provenance.** Every value has a unit, a range, a group (brief, interface, form, process) and a
  source: measured, specified, assumed, estimated from a photo, computed.
- **Features you can click.** Each face of the solid is attributed to the feature that made it, so you can select a
  feature on the model, change it, hide it, and see which features a change touched.
- **Edits that name what changes.** An agent changes one feature, one helper or one parameter by name (`edit_design`),
  not by sending the file again. A design written as one build function is first rewritten as one method per
  feature, and kept only when the kernel finds the same volume, faces and bounding box; then only the changed feature
  and those after it are built.
- **Mistakes found before the kernel runs.** A design's code is checked without building anything, and every problem
  comes back at once: a constraint its own values break, a name or argument the CAD library does not have, a
  parameter that is read but not declared, a polygon wound the wrong way for its extrusion, a bolt and a threaded
  hole that barely engage.
- **Drafts with computed impact.** A change is built for real before it is saved: the features and interface
  dimensions it moves, the change in stability and fit, and which outputs it would invalidate.
- **Constraints that explain themselves.** An impossible combination is refused with the feature, the parameters
  involved and a way forward.
- **Drag a face, change the parameter behind it.** ⌘-drag (Ctrl-drag) a face in the viewport: the parameter that
  moves that face (measured by rebuilding, one parameter at a time) follows the pointer, the part rebuilds live and
  the draft shows its impact. Top of a box: its height; its side: its width; a sculpted brow: the brow handle.
- **Constrained sketches.** `form.sketch2d` places lines, arcs and circles from constraints (coincident, horizontal,
  vertical, parallel, perpendicular, tangent, equal, symmetric, midpoint, on) and named dimensions (length,
  distance, radius, diameter, angle). Every named dimension is a parameter, so changing one re-solves the profile and
  keeps its intent: arcs stay tangent, slots stay centred. A 30-entity, 40-constraint sketch solves in about a
  millisecond, in plain Python.
- **Sculpted bodies, exactly.** Organic shapes (helmets, masks, cowls, character props) are subdivision cages turned
  into exact NURBS solids (`form.craft.subd`): a skin is one bicubic B-spline surface, C2 inside, trimmed by a circle
  of its parameters; a shell is its skin, its inside and a ruled rim, three faces. Named handles on the cage (a brow,
  cheekbones, a jaw, a crown) are parameters. Closed props are Catmull-Clark cages made into bicubic patches, G1 at
  the extraordinary points and within a measured angle along their borders.
- **Sculpted meshes as surfaces or as mesh bodies.** `form.meshbody` turns a sculpted mesh (a 200,000-triangle
  helmet in about a minute) into a closed, three-face NURBS solid within a stated tolerance, measured both ways, with
  its cage to edit; or keeps fine sculpted detail as a mesh and cuts exact features into it (optional).
  Each body says its tier: surface body, mesh body or parametric CAD.
- **Hybrid designs.** Exact CAD on a sculpted skin: magnet pockets on bosses grown from the inside, a split plane held
  by magnets, openings from a constrained sketch. The character-mask exemplar shows the whole route.
- **Hardware with sources.** `form.parts` provides screw clearances (ISO 273), heat-set insert pockets, nut traps,
  magnet pockets, bearing seats, printable threads and involute gears, each dimension with its source.
- **Text and patterns.** Embossed or debossed lettering with a shipped font, revision stamps on the underside, hex
  vents, perforations, slots, knurls and grip ribs, with web-thickness checks.
- **Reference parts.** Import a STEP, IGES or BREP, a mesh or a scan of the thing your part must fit (a circuit board, a
  phone, a motor); a zip imports every part in it. It is drawn as a blueprint companion, and a design can cut
  clearance from it with `self.reference("pi5.step")`.
- **Files from any program.** One table (`form/formats.py`, `form formats`) says what is read, and every way a file
  comes in uses it. Meshes: STL, OBJ, 3MF, PLY (ASCII or binary; vertex colours noted, not used), OFF, AMF (plain or
  zipped), glTF and GLB (node transforms applied; Draco-compressed files are refused by name), Collada DAE, X3D, VRML
  (2.0), VTK legacy, VTP and VTU (solid cells give their outer surface). Point clouds from scanners: XYZ, PTS, LAS
  (uncompressed) and E57 (every scan placed by its pose), and a PLY of vertices: a surface is made from the points
  first (normals from the neighbours, a signed distance, marching tetrahedra; a few seconds, the grid size reported)
  and then routed like a mesh; where the scan has no points the surface stays open. CAD: STEP, IGES, OpenCASCADE
  BREP. Drawings: DXF and SVG, read for their outlines and sizes (route profile). Zip archives of any of these are
  unpacked safely (no file outside its folder, sizes bounded) and each file triaged. Units: converted where the file
  states them (3MF, AMF, Collada, STEP, IGES, DXF, SVG) or the format fixes them (glTF, LAS, E57: metres; glTF and
  Collada Y-up turned to Z-up); STL, OBJ, PLY, OFF, X3D, VRML and VTK carry none, so millimetres are assumed and a
  size that makes no sense is asked about. Written as well as STEP, STL, 3MF, OBJ and GLB: USDZ for AR Quick Look, with
  the optional `usd` extra (Pixar's usd-core, under the Tomorrow Open Source Technology License TOST-1.0, a modified
  Apache-2.0; not installed by default and not in `all`). Not read: FBX (no reader with a licence that can ship), USD and USDZ
  (Pixar's usd-core is about 100 MB), LAZ, IFC and native SolidWorks, Inventor, Fusion or Creo parts.
- **3MF from any slicer.** 3MF files are read with lib3mf, including the production-extension layout that slicers
  for Bambu printers, for most printers and MakerWorld write (meshes in `3D/Objects/*.model`). Each object is a named part where the slicer
  placed it, with its plate and filament colour; modifier volumes are left out of the shape. OBJ files keep their
  named objects apart.
- **Big meshes, checked first.** `form mesh-preflight FILE` and MCP `mesh_preflight` give a mesh's triangles, size,
  whether it is closed, its class (light to very heavy) and estimated seconds to read and analyse it, in about a
  second for 1.2 million triangles and instantly the second time. A heavy mesh also gets a lighter copy of about
  200,000 triangles for the 3D view; it is for display only, and every analysis and import uses the file itself.
- **Model links for agents.** MCP `fetch_link` downloads what a link points to from the engine, so an agent whose
  sandbox has no network still gets the file; `resolve_model_page` says what a model page is (title, author,
  licence, files) without downloading. Requests carry a generic Form Studio user agent and nothing about you, no
  cookies and no sign-in.
- **Datasheets and drawings.** The agent reads PDFs and images, from a file or an https link, as pictures, so the
  dimensions in a mechanical drawing survive (`read_document`). It can look closer: a region of the page (pixels or
  fractions) comes back enlarged up to six times, a PDF rendered again at that resolution with the text inside the
  region, and a labelled pixel grid helps pick the region.
- **Drawings sent as pictures.** `drawing_views` finds the blocks on a sheet (each orthographic view, isometric,
  hatched section, the title block, tables and notes), names the views from how they line up (first and third angle,
  always marked as read from the layout) and returns a tile of each at a scale that makes its dimension text
  readable. With the optional OCR module installed it also lists the text with boxes and confidence; a word whose
  confidence is low, whose numbers could be letters, or whose sign may have been lost is marked unsure.
- **The model laid over its drawing.** `compare_drawing` draws a design or a CAD file (.FCStd, read without
  FreeCAD from its PartDesign Body; STEP; BREP) in every direction with hidden lines, fits each view of the sheet
  with the direction, quarter turn, scale and place where its lines land on the drawing, shares one scale across
  the sheet, and returns per view the share of the model's lines found on the drawing, the drawing's ink the model
  does not explain, boxes where either is missing, an overlay and the two side by side; dimensions you typed from
  the drawing are judged against the model's sizes. Nothing is graded: the agent decides what is wrong.
- **Every design on Home**, each design family standing assembled on Home's floor, with arrows to page through
  them; **All N designs** opens the whole shelf, filtered by released and in progress; rename, duplicate, export or
  move to the trash. Opening one lands on the conversation's chosen design at its head revision. Hovering a
  conversation shows its design, and a design that gains a revision is swept once by a band of light.
- **The code pane edits.** Source in the tree shows the design's code coloured, with the open feature's method lit;
  a click on a method opens that feature. The Edit switch makes it editable: Preview builds the change on the part,
  and Rebuild saves the changed methods as one revision and builds only them and what follows.

<!-- optional: design helpers (WP mechanisms, surfacing, texture). Drop this item if the helper library is not in the release. -->
- **Design helpers.** Proven building blocks for mechanisms (hinges, snap fits, bayonets, ratchets, cams, gear trains
  and planetary sets), surfaces (lofts, sweeps, shells and variable fillets) and texture (knurls and embossed patterns
  on the solid; finer texture as a mesh for renders, labelled as such), each with typed fallbacks and a clear error.
<!-- /optional -->

## Design intelligence

- **Complex designs are staged.** For a mechanism, an organic or styled form, a texture or several parts, the agent
  first writes a structured brief (requirements, key dimensions with their source, and the unknowns it could not
  settle, listed rather than guessed), then a feature plan (every feature with how it will be built, mechanisms with
  their clearances, textures with their tier, and the risks). Form Studio refuses to build a complex design without
  a plan (`design_brief`, `plan_design`, `create_design(plan=...)`).
- **The agent looks at every revision.** Creating or changing a design returns a six-view sheet and a section cut
  through its centre, so walls, voids and clearances are seen, not assumed.
- **Critique before release.** `critique` renders a close-up of every feature and computes metrics from the solid:
  the smallest fillet, the share of sharp edges, mirror symmetry, proportions against classic
  ratios, the mix of planar and free-form surface, sliver faces and planned features that are missing, with a
  checklist to answer by looking. It also checks every lofted skin for folds, measures wall thickness by rays (thin
  spots and walls the inner surface breaks through are shown where they are) and lists sharp turns in the
  silhouettes. When the brief names a product class (a full-face or cycling helmet, a computer mouse, a bottle), the
  side, front and top silhouettes are compared with the class outline, the proportions with the range of real
  products (with sources) and its signature is checked (an eye port and a visor, a neck opening, a palm hump, a
  scroll wheel); the agent must then say whether it reads as one after looking (`reads_as`). All of it is labelled
  heuristic. A briefed design cannot be released until its revision has a recorded critique.
- **Design rules with their sources.** `design_rules` reads the design's intent from its code: each parameter's role
  (wall, height, rib, boss, round, clearance, hole, snap hook), its axis, the features that read it, and whether it is
  a fit that edits must keep. It then checks twelve rules for the process and material, each citing a published
  source and where in it: rib, boss, draft and corner rules for injection moulding, the FDM wall floor, the inside
  corner radius against the wall, ISO 273 screw clearances, ISO 286 fits, snap-hook strain from the Bayer guide, living hinges, and
  heat-set insert bores. Without a project it gives the rules to design to before any code exists.
- **A self-critique that proposes edits.** The same tool scores manufacturability, strength proxies (the smallest
  section modulus at mid-height, rounds against walls, sharp creases), aesthetics and editability. Every deduction
  names its cause and its evidence class. Ergonomics is listed and not scored, because Form Studio has no sourced
  table for it yet. Fixes come ranked as `edit_design` ops. A fix is safe when it moves a free form parameter toward
  the source's limit, stays inside the parameter's range and passes the design's own constraints. `apply=True` keeps
  every safe fix as one revision and scores it again; `undo="<rule>"` or `undo="all"` puts the values back as a new
  revision. These fixes are their own revision, not part of refinement: refinement adds geometry features, and
  these are parameter values.
- **Refinement when you ask for it.** Refine in the workspace (`refine_design(action="propose")`) proposes fillet
  tiers, an edge break, a draft, a grip zone, ribs and more, each tried alone, built, checked and drawn in the
  design's colours; tick the ones you want and Apply lands exactly those as one revision, each undoable. A proposal
  is offered only when the checks do not get worse, the interfaces are unchanged and the proof sheet still passes.
  Automatic refinement after every build is off by default (Settings › General › Designing).
- **Edits in words.** `intent_edit` turns "a little taller", "20 % wider", "stronger", "lighter" or "height to 50 mm"
  into parameter changes. Walls, ribs and rounds keep their ratio to the size they follow (`keep="sizes"` moves the
  driver alone). Fits, clearances and holes stay unless the words name them, and "lighter" never goes under the
  process floor. A direction the design has no parameter for is said, not guessed.
- **Repair of a failing feature.** `repair_feature` reads the diagnosis and tries the known rewrites for that cause in
  order, each built by the kernel, at most three: `craft.safe_fillet` then half and quarter radius, `safe_chamfer`,
  `safe_cut`, `safe_union` and `safe_intersect`, `safe_loft`, `safe_shell`. It returns the first that builds as an
  `edit_design` op, with every attempt and its result, and never deletes a feature. On the benchmark's synthetic
  failures it built 7 of 51 (3 fillets, 4 fuses; none of the 12 too-thick shells).
- **Design tables and explanations.** `design_table` makes a family of one design from rows of values or from scales
  (S, M, L); each row is checked against the constraints and the rules before anything is built, and good rows can
  be saved as variants. `explain_design` says in words what the design is, how it is built feature by feature, where
  it meets other parts and how the rules stand.
- **Three more preflight checks.** Before the kernel runs, a parameter whose default is outside its own range, a
  zero-size box, radius or extrude, and a fillet or chamfer at least half the smallest primitive it rounds are
  caught, with the line and the fix. They raise no alarm on any of the shipped exemplars. The benchmark is in
  [docs/benchmarks/design-intel.md](benchmarks/design-intel.md).
- **A helper library for real design work.** `form.craft` gives designs lofts through superellipse and spline
  sections, sweeps, revolves, shells (including section-inset shells for lofted domes), safe and variable fillets;
  mechanisms with their numbers (print-in-place pin and living hinges, cantilever and annular snaps with their
  strain, bayonets, dovetails, detents, ratchets, cams with their pressure angle, four-bar linkages with their
  Grashof class and transmission angle, gear trains and planetary sets with their assembly conditions); ISO 286
  limits and fits and bearing seat tolerances; ribs, gussets, boss arrays and lattices; and section-loft bodies for
  helmets, grips and handles. Organic products are drawn as guide curves in three views and turned into sections
  (`profile_sections`), with product families sized from named proportions: full-face and cycling helmets from an
  EN 960 headform and ANSUR II head data, a palm-grip mouse from the hand, power grips, and drinks bottles with a
  PCO 1881 neck. Pads, trim, scoops, spoilers and panels follow the surface (`surface_band`), openings are drawn in
  two views (`two_view_cutter`), vent grilles are real geometry (`slot_grille`), and booleans on free-form shells
  fall back to fuzzy ones. Every helper checks its numbers and names the fix; fallbacks are reported.
- **Texture in two honest tiers.** B-rep texture is real geometry in the CAD solid (an exact diamond or straight
  knurl, spiral ribs as one smooth skin, wrapped ribs, embossed cells), capped at about 2,000 elements. Fine texture
  (leather grain, a carbon-like twill, stone-like cells, noise, hexagons, a heightmap image) is a mesh texture: the
  STL, OBJ, GLB and the renders carry it, labelled "mesh texture; STEP carries the smooth body". The six-view sheet
  of a textured design includes a zoomed tile of the texture, where it can be seen.
- **Guides by topic and worked examples.** `design_guide(topic=...)` covers surfacing, mechanisms, organic forms,
  texture, aesthetics, and design for printing (only for designs that are printed). `design_examples` serves 43
  complete exemplar designs to the agent only (they never appear as projects), in seven categories: mechanical (a
  linear slide, a shaft coupler, a pillow block, a cam follower, a gusseted bracket, a 2020 corner bracket, a belt
  idler, a quick-release clamp, a camera plate, a drone arm, a cable-chain link, an action-camera mount), consumer
  products (an ergonomic mouse, an earbud case, a game controller, a headphone hook, a desk organiser, a soap dish, a
  wall hook, a lens cap, a table lamp), organic forms (a character cowl, a prop mask, a creature horn, an ergonomic
  handle), textured parts (a knurled knob, a hex-relief planter, a perforated lampshade, a woven basket, a fluted cup,
  a bike grip, a spiral-ribbed vase), assemblies (a planetary gearbox, a hinged case, a ratchet wrench, a bottle and
  cap, a robot head), helmets (carbon full-face, open-face, sci-fi prop) and enclosures (an electronics box with
  insert bosses and a seal lip, a sliding battery box, a handheld shell). Search is ranked (BM25 over names, tags,
  techniques and lessons), filters by category, and `technique="..."` returns just the block of build() that does
  one thing well.
- **Robust kernel operations.** `craft.safe_union`, `safe_cut`, `safe_intersect`, `safe_loft`, `safe_fillet`,
  `safe_chamfer`, `safe_shell` and `safe_sweep` retry the way the CAD kernel needs (fuzzy booleans, shapes repaired with
  ShapeFix and face merging, loft sections re-seamed and resampled, ruled and pairwise lofts, smaller fillets,
  thinner walls) and note what they gave up; `craft.repair` and `craft.inspect` fix and report a shape. They never
  hide a real problem: a gap is closed only under 0.05 mm, a cut that removes nothing fails, a section with a hole is
  never filled.
- **Build diagnosis.** A design that does not build comes back with the operation that failed, the feature and the
  line, the likely cause read from the shapes on that line (an invalid operand and its faults, how far apart two
  parts are, how many edges each loft section has, a fillet wider than the shortest edge, the solids per stage) and
  ranked fixes, in plain words; the kernel's own text is kept for reference (evidence: heuristic).
- **Candidates in parallel.** `build_candidates` builds two to six versions of a risky design or step at once, one
  kernel worker each, scores them (valid with the declared solids, brief targets, critique quality and the product
  class silhouette, robustness, and editability: the share of parameters that build at both ends of their range)
  and keeps the best as the design. Concepts (`propose_concepts`) are built in parallel too, and the ones that build
  are kept when others fail. The kernel runs as a pool of workers (`[kernel] workers`, default one per performance
  core up to 4).
- **A design bench.** `tests/design_bench` holds 40 briefs scored automatically (staging, builds, planned features
  present, craft and form metrics, integrity and, for product classes, the silhouette); a design that does not read
  as its class, or has a folded skin or a broken-through wall, cannot pass. The exemplars are built and checked
  against it in the test suite. `scripts/design_eval.py` runs the evaluation briefs through a real agent and records
  first-build and final-build rates and scores; `scripts/bench_timing.py` times the bench on one worker and on the
  pool.

## Assemblies

![An assembly with its joint sliders](images/assembly.webp)

Six multi-part designs built this way, each with its brief, feature plan, exports, proof sheet and every check, are
in [`showcase/`](../showcase/README.md): a two-stage planetary gearbox (25 parts), over-ear headphones (19 parts), a
65 % mechanical keyboard (153 parts), an articulated desk lamp (14 parts), a pan-tilt head on two NEMA 17 steppers
(13 parts) and a precision bench vise (9 parts).

- **Assembled, Exploded and Print layout** for every design that says how its parts go together. Designs with separate
  bodies that do not say show Assembled as unavailable, explain why and offer to ask the agent to add it.
- **Joints that form chains.** A part can be fixed to another (`Part(attach="arm")`) or move on a joint mounted on
  another part (`hinge(..., parent="arm")`), so turning an arm swings the cup on it and the bolt in the cup, in the
  viewport sliders, the views and the checks. Exploded offsets are relative to the parent. Ratchet joints (`step=15`)
  are checked at the positions they click to.
- **Joined parts are fits.** `Mate(a, b, "pin" | "thread" | ...)` declares a pin in its hole or a thread in its thread;
  the pair is measured against its clearance instead of being reported as a collision, and a thread's phase is
  searched.
- **Checks from the solids:** overlap when assembled, the smallest gap, every declared fit, each joint swept through
  its range with everything it carries (the first contact angle when there is one), and whether a screwdriver reaches
  every screw.
- **Seconds, within a budget.** Parts are compared on their meshes and booleaned only where they meet; sweeps refine
  near contact and prove motion free between positions where the clearance allows. The checks run in their own time
  budget (`[assembly].budget_s`, 45 s) with progress, and a partial result says which range was checked.
- **Declarations are checked** when a design is created or updated: an unknown part, a loop or a part with two parents
  is refused with the reason.
- **A bill of materials** for the bought hardware; a release adds `BOM.csv` and `ASSEMBLY.md`.
- **Assembly instructions as a PDF.** A parts page with each part's computed volume, then one page per part in the
  order the assembly attaches them, at its exploded offset with an arrow to where it seats. `form instructions`; MCP
  `assembly_instructions`.
- **Cylindrical and ball joints, couplings and closed loops.** `cylindrical(...)`, `ball(...)`; `gears`, `rack`,
  `lead_screw`, `cam` or any `Coupling(driver, follower, ratio, offset)`; `Loop(a, b, at, axis)` closes a linkage.
- **Motion studies.** Drivers over time (ramp, keyframes, speed, sine), couplings applied and loops solved per frame
  by Newton's method on the loop-closure equations; frames a linkage cannot reach are listed, near-dead points flagged.
  Traces of points with path, velocity and acceleration; joints with theirs. Clearance between every pair moving
  relative to each other at every frame (smallest gap, when, the first contact; intervals between frames proven free
  or sampled only). Holding torque under gravity per driven joint, by virtual work on the parts' masses. An MP4 of the
  motion. `form motion`; MCP `motion_study`, `animate(kind="motion")`.
- **Robot files.** URDF, SRDF and MJCF with a link per part, inertia from the B-rep (mass, centre and tensor in the
  link frame), visual STL and collision (the Collision module or convex hulls), health checks, and loading by the Robot
  simulation module when installed (the MJCF also stepped for a second, simulated), else structural validation, stated. `form urdf`,
  `form mjcf`; MCP `robot_files`.
- **Drag a part along its joint.** In an assembly, Move shows a handle along a slide and Rotate a ring about a
  hinge. The pose you leave it in becomes its rest, written into the declaration, and the joint's travel moves with
  it so its ends stay where they were. MCP `place_part`; `form place --joint`.
- **Mechanism path.** Show path, beside play in a motion study's strip, draws the moving parts along their cycle:
  amber within the clearance limit, red at contact.
- **Assembly sequence.** An order the parts can go together in and each part's insertion direction, from contact
  normals and a collision sweep (geometric feasibility, limits stated). The exploded view and the instructions follow
  it. `form sequence`; MCP `assembly_sequence`.

| | |
|---|---|
| ![Exploded view: each part separated from its parent](images/assembly-exploded.webp) | ![A hinge swept through its range](images/assembly-joint.webp) |

## Optimisation and alternatives

- **Make it lighter.** Tools › Make it lighter tries thinner walls and floors, larger lightening pockets and lighter
  slicer settings, and shows only candidates that keep every passing check passing, each with its computed mass and the
  slicer's grams before and after. **Apply** commits the one you choose. `form lighter`; MCP `make_lighter`,
  `apply_lighter`.

- **Goal seek** (`optimize`): search parameter ranges for the lightest, smallest or strongest design that still passes
  its constraints, for example the lightest bracket with a safety factor of at least 3. Every candidate is a real
  kernel build.
- **Inverse design** (`inverse_design`): state the requirement and get the variants that meet it, on a Pareto front
  over two or three objectives (lighter against stiffer). A surrogate chooses what to try; every reported variant is
  built by the kernel and solved by the strength study, and the budget used is stated.
  [OPTIMISATION.md](OPTIMISATION.md).
- **Topology optimisation as features** (`topology_optimise`): the material that carries no load is found on the
  strength study's mesh and written back as lightening pockets, named features with parameters for rib inset,
  corner radius and web thickness. The rebuilt part is studied again; when features cannot be fitted, a labelled
  mesh body is offered instead.
- **Alternatives:** a grid of real variants over one or two parameters, ranked by objectives you weight (less
  material, harder to tip, fit yield, smaller footprint).

## Parts you already have

- **Design around a real part.** Import a STEP or STL of the thing your part must fit (a circuit board, a phone, a
  motor). It is drawn as a blueprint companion, and the design cuts clearance from its real geometry with
  `self.reference("pi5.step")`. Its dimensions are *computed* from the file. MCP `import_reference`. A mesh has
  **Make editable** next to it (below).
- **Replace a broken part.** A photo with a card, coin or ruler beside it gives the scale; sizes read from it stay
  *assumed* until you measure the ones that decide the fit, and the agent designs the replacement and strengthens it
  where it broke. `form replace`; MCP `replace_part_guide`.
- **Meshes stay honest.** An STL, 3MF or OpenSCAD mesh brought into the kernel keeps every triangle as a face. Volume,
  wall thickness and exports work on it; it is never written to STEP or called a CAD solid.

## Standard parts and the parts list

- **A library generated from the standards' tables.** Socket head cap screws (ISO 4762, and DIN 912 ordered as its
  successor), button heads (ISO 7380-1), countersunk screws (ISO 10642), hex nuts (ISO 4032), washers (ISO 7089),
  brass heat-set inserts (CNC Kitchen datasheet), deep-groove ball bearings 60x, 62x, 6xx and 608 (ISO 15), dowel pins
  (ISO 8734), shaft collars (DIN 705 A), ground shafts and LM6/8/10/12UU bushings (THK catalogue), GT2 pulleys and
  belts, NEMA 17 and 23 motors (NEMA ICS 16 envelope), V-Slot 2020 and 2040 extrusion with T-nuts (OpenBuilds), NdFeB
  disc magnets with their grade (N35 to N52), and O-rings (ISO 3601-1) with their gland. Every dimension names its
  table; a size that is not in a table is refused, and a value no source gives is marked assumed. Every part is real
  CAD; threads are cosmetic and say so. Designations are the ones a buyer orders by ("ISO 4762 M5×12 A2-70").
  MCP `standard_part`, `form parts`.
- **Maker hardware from the makers' drawings.** NEMA 8, 11 and 14 steppers (Nanotec, STEPPERONLINE), MISUMI 3030 and
  4040 T-slot profiles with HNTT nuts and HBLFSN brackets, HIWIN MGN7 to MGN15 rails and blocks, 68x bearings (NSK,
  NTN, SMB), GT2 idlers, Raspberry Pi 4, 5, Zero 2 W and Pico, Arduino Uno and Nano, ESP32-DevKitC, a USB-C breakout,
  SG90 and MG996R servos, 4010 and 5015 fans, Omron SS-5, D2F and B3F switches and two DC jacks. Every number names
  the document, where on it and the date it was read; what no document gives is assumed and says why. Bench › Design ›
  Catalogue parts shows each over its mating cut and places it in one action. A vendor STEP you attach is a part with
  its link and date. See docs/PARTS_CATALOGUE.md. MCP `catalogue_parts`.
- **Pick a hole or a face, and the part is placed in one action.** A point on a hole's wall snaps to the hole's axis
  and opening; a point on a flat face to the face. The host's thickness there picks the cut depth and a screw's stock
  length. The matching clearance hole and counterbore (ISO 273), insert pocket, nut trap, bearing seat, housing bore,
  magnet pocket, gland or motor mount is cut into the design as a feature of its source (a new revision, built in the
  kernel), and the part enters the assembly as purchased. The fit is checked on the B-rep: the part as fitted is
  intersected with the cut host (a clearance part must not touch it; an insert or press-fit pin must grip), and the
  clearance per side is computed from the two tables. In the app: select a point, **Part here…**, or Bench › Standard
  parts.
- **A parts list a buyer can order from.** Purchased items grouped by designation with quantity, material and mass
  (the maker's catalogue value when it gives one, else the modelled volume on the B-rep times the sourced density,
  else none), and the made parts with their mass (mass properties). CSV and a PDF page for the drawing set. Bench ›
  Parts list; MCP `bom`; `form bom`.
- **Supplier numbers only from you.** A part number is recorded only when you type it, or from a page at a link you
  give, stamped with who added it, the link and the date; none is ever generated. An optional catalogue service is in
  Settings, off by default: before each search it says what is sent (the designation only) and to whom, and waits for
  you. No provider is configured yet, so nothing is sent.


## Boards and enclosures

- **A board read with no module needed.** A `.kicad_pcb` board file (format versions 5 to 9) is read by Form Studio's own parser: outline
  with its holes and cut-outs, thickness, every footprint's courtyard, side and the height it states, mounting holes
  with the screw that fits, connectors and the edge they mate through, keep-outs, track widths, drills and annular
  rings, and the rules in its `.kicad_pro`. IDF 3.0 (`.emn` with `.emp`) too. A board STEP gives measured heights.
- **An enclosure designed for the request, not a template.** The board comes with its facts (mounting holes with
  their screws and inserts, each plug's envelope, every button, light, IR emitter or receiver, sensor, display, knob,
  vent, radio antenna and battery) and a skeleton with no geometry; the agent designs the enclosure for where it goes
  and how it is used (handheld, wall, DIN rail, windshield, desk), as editable features. Form Studio's generic box is
  there only when asked for (`starting_point=True`).
- **Proved to fit, on the solids, whoever wrote the enclosure.** Its parts put together; board to wall, what holds
  the board, each plug swept out through its wall, each part the person uses reached (an opening over it, a window
  in line with it, a post within reach of a button), every part of known height under the lid, a screwdriver's way to
  each board screw. When the board changes, the code is never rewritten: the checks say what no longer lines up, and
  which opening or standoff moved by how much. Bench › Board and enclosure.
- **The Board module for the rest.** Its DRC and ERC reported as its own, Gerbers, drill files, pick-and-place, BOM
  and the board STEP, when the Board module is installed (an opt-in module otherwise). JLCPCB, PCBWay and OSH Park's published
  limits, quoted with page and date. MCP `board_import`, `board_check`, `board_fab`; `form board`. See
  [BOARDS.md](BOARDS.md).
- **The board designed here too.** Schematics (`.kicad_sch`) read, edited and written (`board_schematic`: netlist,
  Form Studio's own ERC subset, symbols from the symbol libraries on your computer), parts placed against the enclosure's
  openings, standoffs and lid (`board_place`), and the board routed on two layers by Form Studio's own router with
  rip-up and negotiated congestion (`board_route`), written as real tracks and vias into the `.kicad_pcb`. Each
  result says who checked it: Form Studio's geometric check always, the Board module's DRC when it is installed.
  The Routing module is an opt-in second router.


## Meshes rebuilt as clean CAD by the agent

When you bring meshes to make editable or to understand, the agent rebuilds them as CAD that reads like a part
designed from scratch: named features, Params for the dimensions that matter, and edges only where the part has
edges. The meshes stay in the design as blueprint references and are never used as the design itself. The staged
workflow is `design_guide(topic="reference_parts")`; **Rebuild as editable CAD** in the Overview › Reference parts starts it.

- **Read the mesh.** `analyze_reference` (`form analyze-reference <project> <mesh> [--levels JSON]`) cuts sections in
  the three principal planes at the levels where the part changes and returns them as pictures with dimensions and
  as vector outlines (loops described as circles, slots, rectangles with their corner radius, or outlines, and each
  as lines and arcs with centres and radii). It lists the features with their sizes: holes and bosses (diameter,
  depth, through or blind), openings (pockets, slots, cutouts; repeated ones with count and pitch), plates, walls,
  ribs, rails and grooves (opposite parallel faces with material or air between them, checked inside the solid),
  levels of the flat faces (steps), ramps with their angle, rise and run, draft, fillets and round edges with radii,
  chamfers with width and angles, detail areas (text, embossing, knurls), symmetry with the largest deviation from
  the mirror image, and wall thicknesses. Results are kept with the project and returned instantly the next time.
- **Understand how parts move.** `analyze_assembly` (`form analyze-assembly <project> FIXED OTHER...`) takes several
  meshes in the positions they were given: mating surfaces with their area and gap, the smallest clearance per pair,
  and for every part against the fixed one the distance it can slide along each axis and turn about the round faces
  they share, the bumps on the way (detents, snaps or flexing arms, with how deep they press) and where it stops. It
  names the joints (a slide along an axis with its range, a hinge with its axis and range) and couplings between
  moving parts: a slide meeting a part that turns is a rack on a gear (or a cam) with its ratio, a slide on a leaning
  face is a ramp with how far it pushes. Parts are rigid; springs and gravity are not simulated.
- **Check the rebuild.** `compare_to_reference` (`form compare-reference <project> <mesh> [--part P] [--align auto|on|off]
  [--png FILE]`) measures the design, or one part of its assembly, against the mesh: two-sided Hausdorff, mean and 99th percentile,
  a picture of both coloured by deviation, the worst regions by where they are (in words and coordinates, with the
  nearest feature) and whether the design has extra or missing material there, and per feature the largest
  deviation and, for holes, bosses and fillets, the design's own diameter or radius next to the mesh's. The default
  limit for a remodel is 0.1 mm.

## Mesh to editable CAD

Bring a mesh or a scan (any format above) and Form Studio rebuilds it as CAD, then measures how close the result is to the mesh.
**Triage first.** Whatever is brought is assessed before anything is built: `form triage FILE` (MCP `triage`) reads a
mesh, repairs a copy and measures it (triangles, size, a guess at the units, open and non-manifold edges before and
after the safe repairs, bodies, genus, and how much of the surface is the flat and ruled geometry CAD makes), classes
it mechanical, organic or mixed, and chooses the route. A point cloud is made a surface first. It also routes STEP,
IGES and BREP (CAD reference), DXF and SVG (profile), a zip (each file inside), a photo, a PDF, a link and plain words.

| The mesh is | Route | Result |
|---|---|---|
| a mechanical or mixed part that closes | parametric | the reconstruction below, verified against the mesh |
| a smooth sculpt, one body, no handles | surface body | NURBS faces over a cage to edit; STEP; taken only within 0.1 % of its size |
| a scan or sculpt with detail, handles or many triangles | mesh body | the repaired mesh (a lighter working copy when heavy, its distance from the file measured) with Scale and Flat base; exact cuts; STL and 3MF |
| several separate closed bodies | assembly | one design, one part per body |
| a surface that does not close | reference only | kept to design around; nothing is guessed |

Safe repairs run first and are listed: sliver triangles hanging off an edge, wrong-way triangles, small holes, flat
openings, loose debris. Vertices are never moved. A file whose size makes no sense in millimetres is asked about once
(`--units m`) before anything is built. `reconstruct` runs the triage itself; `--route` forces one.

**Make editable** on an imported mesh (the Overview › Reference parts), `form reconstruct FILE [--name] [--tolerance MM]
[--layer 0|1|2]`, or the MCP tool `reconstruct`. The result is a new design; the original mesh stays beside it in
blueprint, and the report, the deviation map and every solid are kept in the design's `reconstruction` folder.
Several meshes of one product (`form reconstruct A.stl B.stl C.stl`, MCP `reconstruct(files=[...])`) become **one
design with one part per mesh**, in the positions the files give; each part keeps its own parameters, named after the
part (`base__fillet1_r`), and a part that cannot be reconstructed is reported while the others are kept.

Every result leads with **editable**: the share of its surface that its Params make (sketches, extrusions, holes,
fillets), then its distance to the mesh (two-sided Hausdorff) and whether that is within the tolerance you asked
for. A result outside the tolerance is still offered when it is the best verified one, and says so. The share of
the area on planes, cylinders and other analytic surfaces is in the report too, but a solid can be all analytic and
still not editable.

  A mesh that is the design only moved or turned (an export placed on the print bed, a model whose origin moved)
  is aligned first by the best rigid fit: the result says "moved 106 mm (x -80, y -70, z 0)" and the turn in
  degrees, gives the deviation after alignment, and keeps the numbers as placed (`unaligned`). A small offset that
  aligning does not remove is reported as the design's difference, with what aligning would give.

**Compare routes** beside Make editable (and `form reconstruct FILE --compare`, MCP `compare_reconstructions`) runs
every route on the mesh for real and shows them side by side: the exact solid, the fitted surfaces, the full feature
route and the feature route at twice the tolerance. Each card has its deviation map, coloured against the tolerance
you asked for (so a looser route shows what it gave up), its distance to the mesh, whether that is within the
tolerance, the share driven by Params, on analytic faces and frozen, the volume against the mesh and the seconds it
took; a route that stopped short says why, in the pipeline's words. The best is marked by a stated rule (within the
tolerance, then Params, then analytic faces, then distance), and **Use this route** makes the design by it. Nothing
is estimated: every number is a run's. On a stepped bracket with a 90 s budget per route, the fitted surfaces won
(0.0017 mm, 100 % analytic) while the full route, out of time for its surface layer, ended on the exact solid.

- **Sketches and extrusions first (beta).** The part is read the way it was modelled: along its main direction it
  is cut at every height a mesh vertex sits at, each section's loops become sketches of lines, arcs and rounded
  corners (corners where the neighbouring lines and arcs meet, line directions snapped to 15° steps), and a loop that
  does not change between two levels becomes an extrusion, one that changes linearly between two faces (a chamfer, a
  draft) a ruled loft between two sketches. Coordinates, levels, radii and diameters are pooled across the whole part:
  values within a quarter of the tolerance become one Param, snapped to a round number when that is within reach,
  mirrored about the centre plane when both sides agree, diameters snapped to standard hole sizes, each Param saying
  where its value came from. Holes and pockets are cuts, bosses and steps are additions, in the order the levels nest.
  What does not read as a sketch (a rounded top, a curved or freeform band) is kept as the mesh's own slices and
  booleaned in: the rest stays parametric, and editable says how much. Blocks of levels that hold a cross hole or a
  rounding seen from the side are carved by the sketches seen along the other axes when that verifies better. When this
  verifies with most of the surface editable, it is the result in seconds; otherwise the layers below run and the
  verified result with the most editable surface wins. Several parts of one mechanism can have their meeting
  dimensions tied (walls facing across a gap, a pin in a hole) as one Param plus a clearance
  (`form.recon.assembly`).
- **What is recognised is editable at once (beta).** Right after the exact solid, a floor is built on it: teeth
  repeated round an axis are found first and become one tooth sketch, extruded and repeated as a polar pattern (its
  pitch, first angle and levels are Params, its band cut from the solid), and the planes the solid has become
  dimensions, largest first: a thickness to the opposite face, a width between two mirrored faces, or a level, each
  kept only when moving it 0.5 mm still builds one valid solid. Everything else stays the solid's own faces, exactly.
  So a part whose surfaces were recognised is never 0 % editable because one route failed somewhere else. Every later
  route is a candidate against this floor and gets time in proportion to what it can still add (budget by predicted
  gain); a sketch program that cannot beat it is not built. Details and measurements: `docs/RECON_EDITABILITY.md`.
- **Layer 0: the mesh as an exact solid.** Vertices are welded, every triangle becomes a planar face, the faces
  are sewn into a solid and coplanar facets are merged. The two-sided Hausdorff distance to the mesh is at float
  precision. Open boundaries and non-manifold edges are reported; holes are closed only as a listed repair.
- **Layer 1 (beta): analytic and freeform faces.** Regions are grown over the mesh and fitted with planes,
  cylinders, cones, spheres and tori. A region is accepted only when every vertex on it is within the tolerance
  (default 0.02 mm) and its facets are no farther from the surface than the mesh's own chord error. Smooth regions
  that no simple surface explains (a sculpted handle, a scan, a blob) are fitted with bicubic B-spline patches
  instead, each through its vertices within a third of the tolerance, and reported as "freeform (B-spline fitted)".
  Faces are trimmed along lines, circles and arcs through the mesh's boundary points where the boundary is one; as
  an option (`brep.EXACT_EDGES`) the edge where two fitted planes meet is their exact intersection line, trimmed at
  corners moved onto every plane round them, with the mesh's own boundaries wherever that does not close into a valid
  solid. The faces are sewn, with frozen facets for whatever is left, into one solid. The report gives the share of
  area that is parametric
  (analytic), freeform and frozen.
- **Layer 2 (beta): a feature tree.** The features of the Layer 1 solid are found and taken off it: holes (plain,
  counterbored, countersunk, blind or through, on any axis), constant-radius fillets and equal-distance chamfers. What
  is left becomes the base of a parametric design: an extrusion stack (the base, steps and bosses, pockets and
  cutouts, with heights, depths and rectangle and circle sizes as Params), a revolution (diameters and heights as
  Params, turned fillets and chamfers rounded in the profile), or, when the base is neither, the reconstructed solid
  itself, kept exactly (with its analytic, freeform and frozen faces) under parametric features. The features go back
  on as real operations: fillets and chamfers on the edges nearest where they were (radius and distance are Params),
  holes with their diameters snapped to standard sizes (ISO 273 clearances, tap drills, drill sizes), counterbore and
  countersink sizes and depths, and holes of one kind on a grid, a line or a circle as one pattern with pitch Params.
  A spur gear is recognised from its outline (tooth count, module and pressure angle from involute flanks) and
  becomes a parametric gear: the gear Form Studio makes (`form.parts.spur_gear`) when that is it, otherwise an
  involute outline with its tip and root as the mesh has them. Every value has provenance "computed from mesh";
  mirror planes and rotational symmetry are reported. The design is rebuilt and compared with the mesh; a feature that
  does not verify is left in the base and named in the report, and the recipe is used only when it is within the
  limit. The report also gives the share of the area the Params drive.
- **Drawn like a part.** A mesh or a faceted solid is shaded smooth, and only creases sharper than 25° and
  boundaries are drawn as edges (the 3D view, card thumbnails and render sheets).
- **Verification, every time.** Editable share (the share of the design's Params that are real dimensions, such as
  lengths, diameters, radii, angles and levels rather than the positions of sketch corners, and that move 0.5 mm with
  the design still building; a design is titled "(editable)" only from 50%, "(partly editable)" below that and
  "(exact copy)" at 0%), the share of the surface parametric features make, two-sided Hausdorff distance (samples of a tessellation triangle
  laid outside its own face are checked against the solid and left out), volume difference, parametric, freeform and
  frozen area, and a deviation map coloured against the tolerance. Progress is reported about every second while it
  runs. `scripts/recon_bench.py` measures editable share, deviation, time and a sweep of every Param (does it change
  the part, does the part rebuild over its range) and writes `docs/RECON_BENCH.md`.

What it does not do (yet): a part whose surfaces curve across every axis (a casting, a scan, a rounded top)
keeps those parts as the mesh's own slices, exact but not editable; the sketches route reads one main direction plus
the three axes, not tilted ones. A large part takes longer than 30 s. In the feature tree, a base that is neither an
extrusion stack nor a revolution stays an embedded solid under its parametric features: exact to the mesh, but its
outline is not a set of Params. Fillets of varying radius, fillets whose sharp edge cannot be
rebuilt, and holes that cannot be taken off the solid stay in the base and are listed. Outline coordinates of an
extrusion stack are numbers read off the mesh (only rectangles and circles get size Params), and a fillet or chamfer
finds its edge near where it was, so a large change of a height can leave it without an edge (the rebuild then
says which). Freeform patches meet along the mesh's edges between them, so their boundaries follow the triangles; a
freeform patch is smooth CAD within the tolerance but not a dimension you can change. Gears: spur gears only (no
helical, bevel or internal gears), and the module and pressure angle assume no profile shift. Accuracy is measured
against the mesh, not the original object: a mesh's own chord error and scan noise are in the input, and a coarse
mesh of a curved surface can be farther from any smooth surface than the tolerance (the gear flanks of a default STL
export are 0.03 to 0.04 mm from the gear they came from). Units are millimetres unless the file says otherwise (3MF
does). Nothing is decimated: a mesh over 200,000 triangles shows progress and takes minutes.

## The Bench: every study, route and document, as a record

One registry (`form/studies.py`) lists everything that can be asked of a design, in three groups: **Studies**
(Review: checks, assembly and joint sweep, the brief's requirements, wall thickness, overhangs, layer cross-section,
small features, fit, design critique, slice, print simulation, print orientation, every printer, cost, make it
lighter), **Routes** (Make: STEP/STL/OBJ/GLB, 3MF with colours, slicer project, FreeCAD macro, project archive, game
asset, release) and **Documents** (Make: parts list, assembly notes, motion checks, print report, measurement plan,
assembly instructions, four-view sheet, photoreal render, turntable, share card, test plan, results report). Each entry has a state (never run,
current, stale, failed, running, unavailable with why, n/a with why), the revision it describes, its headline number
with its evidence class, and a run action wired to the same code as its own tool. Results are stored beside the
revision under a key of its inputs, so a new revision makes them stale by construction and nothing is ever marked
current by hand. The same listing is `list_studies` / `run_study` / `get_study` over MCP and `form study` in the
terminal; later studies register into it (`studies.PROVIDERS`) and appear everywhere at once. Mass and inertia, the
materials with the document each value comes from (`form/massprops.py`) and the feature tree's state (`Features`:
built, suppressed by hand, left out with the reason; `form/modelling.py`) are registered this way. A change made by
hand is one revision of the design's code, so the studies of the revision before it show stale.

## Checks and evidence

![Check: the checks of a revision, each with its evidence](images/prove.webp)

Each revision is rebuilt and checked on the solid. The standard checks for a printed part:

| Check | Evidence |
|---|---|
| One valid solid | computed |
| Interfaces as modelled (intended vs measured on the solid) | computed |
| Export mesh is closed | computed |
| STL matches the CAD solid | computed |
| Fits the build volume | computed |
| Thinnest wall | computed |
| Unsupported overhangs | computed |
| Bridged ceilings | heuristic |
| Plate contact | heuristic |
| Tip-over resistance (statics) | model |
| Fit within the tolerance window | model |
| Re-imported in FreeCAD (when installed) | computed |

Building blocks and assemblies add their own: a bracket's bending safety factor, a box's lid swing, the clearance of a pin in
its hole. **Every result says how it is known** (computed, heuristic, model, simulated, measured, physical) and
clicking a result shows where on the part it was found.

**The brief as a contract, proved on the solid.** A brief's requirements become assertions the kernel checks: sizes,
volume, the number of parts, holes of a diameter, a cylinder's diameter and axis, a bolt circle or a row of holes,
the thinnest wall, the presence of a thread. Each carries its tolerance and where it came from (the brief's own
words, a named dimension, the design's code). Before any code, the numbers themselves are audited: what is missing,
what conflicts and what cannot be built is reported once. Every assertion is owed by one feature; a feature can
promise its own (`expects=`), and a miss stops at that feature with what was measured against what was wanted.
Each revision then has a proof sheet: one row per requirement with the measurement, the tolerance, the evidence
class and PASS, FAIL or UNPROVEN. A failed requirement blocks release; a row that could not be measured is never
shown as a pass.

**Thinnest wall measures walls.** In a design of several parts each wall is measured inside its own part, so a bolt
resting in its nut is not a 0 mm wall, and only faces within 30° of parallel count, so a tapered edge is not a wall
either. A real thin fin still fails.

## Strength studies

"Will it hold?" on any design, with the error stated. Pick the faces that are held and the faces that are loaded;
the solid is meshed into quadratic tetrahedra, finer on fillets and holes, and solved again and again until the
answer stops changing. The full method and the verification table are in [STRENGTH.md](STRENGTH.md).

| Study | Result |
|---|---|
| Linear static | Safety factor against the material's yield, peak von Mises stress ± its error, largest displacement |
| Modal | Natural frequencies and mode shapes, held or as a free body |
| Linear buckling | The factor on the loads at which the perfect elastic part buckles |
| Steady heat | Temperature range, the heat through each condition, the heat balance |
| Thermal stress | The static result of a temperature field, with any loads |

- **Supports and loads on picked faces:** fixed, roller, pin and hold; force, pressure, a bolt's preload and gravity;
  temperature, convection and heat for thermal studies. A
  design of several parts is solved assembled, bonded where the parts touch, with a material for each.
- **Evidence:** `simulated (FEA, linear static, converged to 1.1 %)`. The convergence of every refinement is kept,
  the reactions are balanced against the loads, and a study that does not converge says so and gives no safety
  factor.
- **Singularities are named.** Stress at a sharp inside corner, or at the edge of a rigid support where it keeps
  growing, is listed with its location and growth and left out of the verdict.
- **Sourced materials.** Young's modulus, Poisson's ratio, yield and density come with their documents; nothing is
  defaulted. PLA, ABS, PC, nylon, PMMA and PEEK have a sourced Poisson's ratio; for PETG and ASA, which have none, the
  study's setup asks for the value from your datasheet and keeps it as given by you.
- **Verified.** Sixteen cases, each quantity within its tolerance: beams, a plate with a hole, a thick cylinder,
  NAFEMS LE1 and LE10, frequencies, Euler buckling, heat through a wall and a pipe, thermal stress.
- **Curved elements.** Mid-side nodes lie on the geometry, so fillets and bores are curved in the model.
- **A second solver.** When FreeCAD's solver (`ccx`) is installed, a linear static study is solved again on the same
  mesh by that independent program, and the Bench row says whether the two agree, with both numbers
  ([STRENGTH.md](STRENGTH.md#a-second-solver-on-the-same-mesh)).
- **A hand estimate** from beam theory sits beside the result where the part is a bar fixed at one end.
- **As a constraint:** `optimize` and `make_lighter` keep `fea.safety_factor >= 2` on candidates they solve, and say
  which ones those were.
- **Stored with the revision.** A result goes stale after any change to the geometry, the loads, the material or
  the engine, and says which revision it describes.
- **As printed:** `print_strength` solves the same loads with a layered material in the print orientation, and
  `print_orient` and `print_warp` cover what the orientation does to supports, time, surface and warping
  ([PRINT_PHYSICS.md](PRINT_PHYSICS.md)).
- **Headless:** `strength_study`, `get_strength_study`; `form strength
  static|modal|buckling|thermal|thermal_stress|run|list|show|verify`. Runs in the background with progress and
  cancel; a typical bracket converges in about 10 s.
- **Optional module:** the Strength module, in its own pinned environment (about 190 MB), installed from Settings.

## Engineering calculators

A part sized from what it has to do, by a named standard's equations, and written as a design with parameters. The
equations, the sources and the verification table are in [CALCULATORS.md](CALCULATORS.md).

| Calculator | Sizes | Follows |
|---|---|---|
| Snap joint | Cantilever hooks (three arm designs) and annular snaps by permissible strain; deflection, mating and separation force | Bayer, *Snap-Fit Joints for Plastics* |
| Living hinge | Elastic by strain for printed parts; moulded polypropylene and polyethylene from cited practice | Pure bending; Protolabs and moulders' guides |
| Spring | Compression, extension and torsion: rate, corrected stress, solid length, buckling, natural frequency; a printed-spring mode | EN 13906-1, -2, -3 |
| Bolted joint | Screw size from the load, preload, tightening torque, working stress, thread stripping; a boss with a heat-set insert | VDI 2230 Part 1 (simplified), ISO 898-1 |
| Gears | Spur and helical pairs with profile shift, internal pairs, rack and pinion: contact ratio, undercut, backlash, bending | ISO 21771; Lewis bending |
| Cam | A plate cam from a motion law: velocity and acceleration peaks, pressure angle, undercut | Norton, *Design of Machinery* |
| Fit at temperature | An ISO 286 fit's clearance or interference over a temperature span | ISO 286, ISO 1, sourced expansion |

- **Every number says how it is known:** computed (with its equation), specified (with its source) or assumed (with
  why). A material value with no source is not guessed: the result that needs it is left out, and the sheet says what
  to give.
- **It writes the part.** One parameter per sized dimension, one feature per solid step. A snap hook or an insert
  boss can also go onto a face of another design.
- **The calculation stays with the design.** Every revision runs it again on its own values, so a dragged dimension
  changes the verdict. The Bench entry *Engineering calculation* shows it.
- **Verified.** 72 quantities from published worked examples and reference tables, each within its accepted error;
  the solids are measured against their sheets, a gear's tooth against the exact involute to 0.002 mm, and meshed pairs share no volume.
- **Simplifications are stated on the sheet:** the VDI 2230 core, Lewis bending with no ISO 6336 factors, printed
  springs and hinges with their caveats.
- **Headless:** `calculate`; `form calc <calculator> key=value ... [--build]`, `form calc list|show|verify`.
**Manufacturability, with fixes that are proved.** For CNC (3, 4 and 5 axes), injection moulding and five printing
technologies (FDM, SLA, SLS, MJF, LPBF), every rule is measured on the exact solid and every limit names its source
and the date it was read. Moulding proposes a pull direction (searched over the Gaussian sphere for the least
undercut) and the parting line, says which undercuts need a side action or a lifter, checks draft per face and
estimates clamp tonnage; CNC finds what the stated cutter cannot reach, the fewest setups, internal corners against
the tool and the cavity depth, tool reach and holes. Results are drawn on the part. A fix (draft, corner radius,
escape holes, a wall or hole parameter) is written into the source, checked before it is saved, saved as a revision
and checked again; it is called fixed only by that second check. `form dfm`; MCP `manufacturability`, `apply_fix`.
See [MANUFACTURABILITY.md](MANUFACTURABILITY.md).

**Sheet metal and cut parts.** Bent parts designed from flanges, hems, jogs, reliefs and louvres
(`form.sheet.build`), unfolded on the exact solid with a DIN 6935 K-factor worked out from each bend's radius and
thickness (or a cited table, or your shop's value), and proved by folding the flat back onto the part within 0.01 mm.
The flat pattern DXF has closed cut contours (holes as circles), bend lines up and down with angle, radius and K
notes, a BEND_ZONE layer with each bend's tangent lines, etch, and a note block with thickness, material, blank size,
the K-factor and its source, bend allowance and deduction and the bend order; a proven flat pattern also comes as a
STEP of the flat blank. Only a flat pattern that folds back is written. Any DXF can be checked before a laser, waterjet or router cuts
it, every rule with its fabricator source; a bend order is found with a stated press-brake model; flat parts export
as profiles with optional kerf; a cut-service preflight checks material, thickness, size, flanges, bend radius and holes against dated
rule tables, each row ✅ ❌ ❓ with its page, without sending anything; the current published specs are fetched only when you ask. `form sheet`; MCP `flat_pattern`, `cut_file_check`, `bend_order`, `service_preflight`. See
[SHEET_METAL.md](SHEET_METAL.md).

**CNC, 3-axis: toolpaths checked on a stock simulation.** Facing, adaptive clearing at constant engagement,
finishing of floors and walls, the outline with tabs, drilling with pecks and helical boring, chamfering, and 3D
finishing in parallel passes and waterlines, from the design's own solid with Form Studio's own drop-cutter. Plans
are made the way a shop works: a sawn blank larger than the part with the outline machined all round, wide faces
faced with a face mill, every drilled hole spotted first, the model's own chamfers cut, and on a machining centre two
setups, the part turned over and its underside faced to thickness. Each setup says what holds it (the vise keeps
3 mm clear under a chamfer, or a plate with how deep the cuts go into it), and coolant follows the material. Speeds
and feeds are chip load × flutes × RPM from a cited table, drills and chamfer mills from their own cited tables, and
the cycle time uses the named machine's published limits (a Haas VF-2's when none is named, said as assumed); what no
source covers is assumed and says so. Each post delivers the G-code of every setup and a setup sheet to the design's
outputs folder. The G-code
is written for Grbl, LinuxCNC, Fanuc, Haas or Marlin, read back as that controller reads it, and run on a model of
the stock with the tools' real shapes: gouge (the exact distance of the part's surface into the cutter), leftover
volume and where it is, rapids through stock, shank and holder collisions, and the cycle time under your machine's
limits. A program goes into a release only with a current simulation, nothing assumed and your approval, labelled
"simulated, not proven on a machine" until you record what it did on one. MCP `cam_plan`, `cam_post`,
`cam_simulate`; `form cam`. See [CAM.md](CAM.md).
**Cost per process, with sourced rates.** What a design costs by FDM, SLA, SLS, MJF, metal LPBF, 3-axis CNC,
injection moulding or sheet metal, plus the parts you buy, built from its own drivers: the slicer's grams and hours,
the CAM simulation's cycle time, the setups, projected area and walls that manufacturability measures, and the sheet
unfold's flat area, cut length and bends. Moulding follows Boothroyd, Dewhurst and Knight: clamp force and machine,
fill, cooling and resetting times, mould base and cavity hours. Every rate is published, cited and dated, or a
process parameter labelled assumed; money is never assumed, and a line nobody priced is left out and says what to
set. Cost per part against quantity, the cheapest process at each quantity and where one process overtakes another
("Injection moulding costs less per part than FDM printing from about 628 parts"), each with its arithmetic. Each
common material of each process has its own dated price (PETG, ASA, TPU, nylon, PC filament; 7075, steel, stainless,
brass, acetal stock; PC, acetal, PA6 granulate), CNC is costed at a job shop's full hourly rate with setups counted
from the CAM plan, and the mould is priced today, beside the range moulding services publish: a small part's tool is a
simple tool plus each side action, counted as the tool parts that move. The comparison is delivered as a cost curve (CSV and a chart with the crossovers marked), a sensitivity
table of what moves the numbers most, and a report; a part that fails moulding gets the changes to make, and the
changed design is costed on the same curve. Your shop's rates and currency in Settings › Costs. `form cost`; MCP `estimate_cost`, `cost_compare`, `cost_rates`; the
Bench's Cost per process. See [COST.md](COST.md).

## Lattices and TPMS infill

Fill a design, or a box inside it, with a lattice and leave a skin round it. The method, the scaling laws and the
verification table are in [LATTICES.md](LATTICES.md).

- **Cells.** Struts: BCC, FCC, octet, Kelvin. TPMS: gyroid, Schwarz P, Schwarz D (diamond), Neovius, each as a sheet
  or a network. Sized by relative density, wall or strut diameter.
- **B-rep where it can be, and it says which.** Struts are real cylinders and node spheres fused in the CAD kernel (an exact
  B-rep, written to STEP) up to about 900 struts, a mesh body above. A TPMS has no exact B-rep: a faceted B-rep cut
  into the exact body while small, a mesh body when large. The result names the output and the reason.
- **Graded.** Uniform, by distance from the boundary, a point or a plane, or by the von Mises field of a strength
  study.
- **Numbers with their kind.** Relative density computed on the cell and measured on the built solid; stiffness and
  strength *computed (scaling law)* by Gibson and Ashby, with one cell solved by finite elements beside it on request.
- **Printability.** The thinnest strut or wall against the process's sourced limit, and for resin and powder the
  closed voids a skin leaves and whether the pores let the material out.

`form lattice`; MCP `lattice_properties`, `lattice_fill`; the Bench's Lattice infill.

## Textures, process meshes and scan checks

- **Displacement textures as a feature**: knurl, hex, leather, wood, carbon, brick, Voronoi, noise, ribs or an
  image, on a design (two parameters; the STEP keeps the smooth solid) or on any mesh file, with no UV seam, picked
  by face, box or angle, and audited closed, oriented and free of self-intersection. [TEXTURES.md](TEXTURES.md)
- **Process-grade meshes** of the solid or a STEP file: watertight, conforming, the solid's edges kept, curvature-
  adaptive, sliver-free, with min angle, aspect, slivers and deviation stated. [MESHING.md](MESHING.md)
- **Scan check**: a scan aligned onto the design with its signed deviation on the part, regions, wall thickness,
  fitted spheres, cylinders and planes and the measurements between them with their uncertainty, flatbed images,
  cleanup with a measured reduction, and a solid from the scan; the scan's accuracy assumed until given.
  [SCAN_CHECK.md](SCAN_CHECK.md)

`form texture`, `form mesh quality`, `form scan`; MCP `texture`, `mesh_quality`, `scan_check`; the Bench's Texture
(Design), Scan check (Check) and Mesh quality (Make).

## Starts from a photo and from a motion

- **A photo with a reference object to a profile.** A flat part beside a bank card, a coin or two ruler marks becomes
  a `form.sketch2d` profile of lines, arcs and circles in millimetres, each dimension with its uncertainty and marked
  *estimated from the photo*. `form photo-profile`; MCP `photo_profile`.
- **Four-bar synthesis.** Three poses (Burmester), three angle pairs (Freudenstein) or a path (optimisation, error
  stated); Grashof, transmission angle and defect checks; played by the motion solver against the targets; written
  as an assembly on request. `form linkage`; MCP `linkage_synthesis`.

See [PHOTO_AND_LINKAGES.md](PHOTO_AND_LINKAGES.md).

## Tolerance stack-up

Pick the two faces of a gap in an assembly, and Form Studio finds the loop of dimensions that sets it, then says how
far the gap moves. The method, the rules and the verification table are in [TOLERANCES.md](TOLERANCES.md).

- **The loop is found, not drawn by hand.** A graph search over the declared mates keeps the ones that hold the parts
  along the gap: a seat (a lid on a rim, a screw head on a lid) or a radial fit (a pin in a hole, which floats by its
  clearance). Each part on the path contributes the distance between the faces the loop enters and leaves by. The
  links add up to the measured gap exactly, and the result says so.
- **Sensitivities from the real rebuild.** Every length and angle parameter is nudged both ways and the design is
  rebuilt, so an angle counts as it should. A parameter that only places a part is named as not moving the gap.
- **Tolerances with their source:** the request; the drawing's ISO 286 fits; a measured parameter's sigma; the
  drawing's ISO 2768 class; for a printed part, the printer's calibration or FDM ±0.2 mm, assumed; else ISO 2768-m,
  assumed. Declared position and profile tolerances on the loop's faces are converted by a stated rule.
- **Worst case, RSS and Monte Carlo** (seeded, with a histogram), Cpk and the share out of spec, and a contribution
  chart with each tolerance's share of the variance.
- **Over a temperature span**, from each part's sourced expansion. A part with no sourced coefficient leaves the
  result out and says what to give.
- **What to tighten first**, with the effect computed and a cost hint labelled assumed.
- **Kept with the design.** The Bench entry *Tolerance stack-up* is stale after any change and says which revision
  it describes. The result carries the loop's faces and segments for the viewport to light on the parts.
- **Headless:** `tolerance_stack`, `get_tolerance_stack`; `form stack run|add|list|show|rerun|rm`.

## Analysis, measurement and annotations

| | |
|---|---|
| ![Wall-thickness map](images/app-thickness.webp) | ![Overhang map](images/app-overhang.webp) |
| **Wall thickness**, from thousands of surface samples, with the thinnest spot marked. | **Overhangs** by angle, flat ceilings, bridges and plate contact. |

- **Maps on the model:** wall thickness, overhang, layer cross-section and small features, computed from the real
  geometry. Each map's legend is a strip under the part: its scale, how it is known, and what it does not tell you.
- **Measure (M):** point-to-point distance with snapping, face area and tilt, and exact hole diameters from the solid.
  It works on every multi-part design and in every view (print layout, assembled, exploded); clicks answer at once and
  measurements follow the parts.
- **Instruments on the stage.** A measuring or selecting click leaves a brief mark on the spot with the point in
  millimetres and, once the engine snaps, the snap. In Measure, Section and a sketch the pointer becomes hairlines, a
  millimetre ruler and the point under it. A sketch's snap grid shows near the pointer, or everywhere. Each is set in
  Settings › Appearance.
- **Selection path.** While something is picked, the foot of the stage names it and what holds it (design, part,
  feature, face); a click on a level, or Alt+Up, selects the level above.
- **Charts and choices you can read exactly.** The section profile, the fit model and the print layers show their
  computed samples under the pointer or the arrow keys, never an interpolated value. Choices that are a few named
  levels (turntable frames, photo render quality, agent effort, STL export quality, layer height) are sliders with a
  recommended stop and the trade at each end. Hole sizes turn on a drum of standard sizes, each with its clearance
  or tap drill.
- **A familiar object for scale.** From the shading chip, a bank card, a coin, an AA cell or a hand stands beside the
  part at true size.
- **Annotate (N):** pick faces, edges and points, or brush and lasso regions on the part, and see area, tilt,
  overhang, wall thickness, curvature and height above the bed computed on the solid. Keep a selection with a name and
  a note as a pin on its revision, ask the agent about it with the exact numbers, or cut a section through it.
  `form select`, `form annotations`; MCP `analyze_selection`, `annotate`, `list_annotations`.
- **Text on any flat face.** In Annotate, pick a point on a flat face and choose **Text here…**: raised or sunk,
  cap height and depth, with stroke width and cap height checked against your nozzle as you type. **Add to design**
  writes the lettering into the design's own code as a feature and builds a new revision. `form engrave`; MCP
  `add_text`, `remove_text`.
- **Screw bosses and snap-fit hooks where you click.** In Annotate, **Feature here…** on a flat face adds a screw
  boss (M2 to M5, with the ISO tap drill, a heat-set insert hole or the ISO 273 clearance) or a cantilever snap-fit
  hook, checked against your nozzle and written into the design's code. `form feature`; MCP `add_feature`,
  `remove_feature`.
- **Fillet, chamfer, hole, pattern and shell by picking.** In Annotate, **Fillet or chamfer…** on picked edges, or
  **Hole or shell…** on a flat face (hole sizes from ISO 273, the tap drill table or an ISO 286 fit; plain,
  counterbore or countersink); in the Program, a line's **Pattern…** repeats it in a line or around an axis.
  **Preview** builds the draft in the kernel with its change in volume; **Add to design** writes one feature method
  and its parameters into the design's code, so the agent, `optimize` and `geometry_diff` work on it like any other.
  Picked edges and faces are stable queries (the features that made them, their kind, direction and place), not
  indexes. `form model`; MCP `add_feature` (kinds `fillet`, `chamfer`, `hole`, `pattern`, `shell`).
- **Sketch on a plane or a face, then extrude, cut or revolve.** **Model it by hand** on the blank canvas, **Sketch
  here…** on a picked flat face, or the dock's **Sketch**: lines, rectangles and circles that snap horizontal and
  vertical, dimensions solved live by form.sketch2d with the degrees of freedom left, each dimension a parameter of
  the design. The sketch is data inside its feature's method, so `get_sketch` and `edit_sketch` (MCP) and `form
  sketch` read and change exactly what the editor shows.
- **Sketch repair and auto-constrain.** `repair_sketch` closes gaps up to a tolerance, removes zero-length and
  duplicate edges, merges collinear segments and reports self-intersections; `constrain_sketch` adds the coincident,
  horizontal, vertical, concentric, tangent, parallel, perpendicular, equal, symmetric (about the origin's axes) and
  fix constraints the geometry shows, then dimensions at round values until no degree of freedom is left. Both
  report the degrees of freedom before and after and every point that moved, with any beyond the tolerance listed
  apart. A DXF profile is read, repaired and constrained in one call (`constrain_sketch(path=...)`).
- **End conditions on extrude, cut and revolve.** Blind, through all, up to next, up to a picked face, up to a
  vertex, offset from a face, mid-plane; a second direction with its own condition; reverse; a draft angle; a thin
  wall (one side, centred, or two thicknesses). A revolve turns by an angle, two angles, centred, or up to a face
  through its axis. Each number is a parameter of the design. `form model --end`; MCP `add_feature` (`options`).
- **Sweep, loft and rib.** A profile swept along a sketched path or a chain of the part's edges, with a twist; a
  loft through two or more sections, ruled or smooth, where a section can be a flat face picked on the part, when
  the loft is made or later from its card; a rib from an open line, grown out to the faces it meets. Added, cut, or
  kept as a new body.
- **Pick again after the fact.** A fillet's or chamfer's edges, a draft's faces, a sweep's path and a mirror's or
  split's plane are picked again from the feature's card, on the part as it stood before that feature. The kernel
  previews the change; OK saves one revision, with Undo beside it. MCP `redefine_feature`; `form redefine`.
- **A hole's standard, changed in place.** On the hole's card: clearance, tapped, ISO 286 or plain, the screw size,
  the fit, and a counterbore or countersink. Every size comes from the standard with its source.
- **Mirror, draft, move face, thicken.** Mirror features or the whole body about a plane or a face; draft picked
  faces against a neutral plane; push or pull a face, written as a parametric offset; thicken a face or a sketch.
- **Multi-body.** A sketch extruded as a new body, a thicken as a new body, or a split by a plane makes a design of
  several bodies; combine, subtract or intersect them, each named by a point inside it.
- **Variable-radius fillet.** The radius runs linearly from one end of each edge to the other (the CAD kernel's
  two-radius fillet); made at the radii given or refused.
- **Datum planes and axes.** Offset and turned from XY, XZ, YZ or a face, or through three points; axes through two
  points, along an edge or where two planes meet. Sketches, mirrors and splits use datum planes, and a datum's
  offset is a parameter, so changing it moves everything on it. Every one of these is a named feature with
  parameters in the design's code, previewed in the kernel and refused with the reason when it cannot be made.
  The FreeCAD PartDesign export writes Pad/Pocket types, two-angle revolutions, Pipe, Loft, Mirrored, Draft and
  datum Planes natively. What PartDesign has no feature for (rib, thin wall, twist, move face, thicken, split,
  boolean, variable fillet) is rebuilt from native pieces where it can be; otherwise the export is refused, since it
  is strict by default, naming the step and the native construction to use. `strict=False` (`--not-strict`) writes
  such a step frozen and says so.
- **The feature tree by hand.** The Program's rollback bar shows the part as it stood after any feature, from the
  checkpoints and without saving; each line's menu suppresses, restores, renames and moves it and says what it
  depends on; a line dragged by its number moves it. A move that empties a feature, or puts one before a feature it
  reads, is refused with the reason. `form tree`, `form render --upto`; MCP `edit_design` ops `suppress`, `restore`,
  `move`, `rename`, `render(upto=)`, `get_design_source` (`tree`).
- **Section (X):** a clipping plane through the solid with filled cut faces.
- **Orientation finder:** ranks print orientations by overhang area, support, contact and height, with the numbers
  behind the ranking, and applies the one you choose.
- **Tip-over and statics:** where the centre of mass sits, and the push that tips the part, from the solid and the
  slicer's mass.

![Annotate: a selection on the solid with its computed numbers](images/annotate.webp)

![Measure: a distance across the part, snapped to its faces](images/app-measure.webp)

## Revisions, branches and variants

![The revision timeline under the viewport](images/app-timeline.webp)

- **Every commit is a revision.** Revisions record their origin (you, the CLI, or the agent by name) and never
  overwrite each other: an agent that commits against an older head is refused.
- **Timeline.** Scrub through revisions in the viewport, play them as a morph, and export the morph as GIF or WebP.
- **Branches.** Check out any earlier revision and continue from it; nothing is deleted.
- **Compare.** Parameters, features, interface dimensions, stability and fit between any two revisions.
- **What changed, on the solids.** Comparing with head also compares the two solids in the kernel: material added in
  green and removed in red, with the volume and number of regions of each, computed with booleans on the B-rep.
  `form diff`; MCP `geometry_diff`.
- **Variants.** Named sets of values kept next to the revisions ("Travel version", "Thick walls"), compared side by
  side on a variants board and promoted to a revision when you choose.

![Variants](images/app-variants.webp)

## Colours and materials

![Colours and materials per part, drawn in the viewport](images/appearance.webp)

- **Per design or per part**, drawn in the viewport and exported as a 3MF with colours.
- **Used in the checks:** heat, sunlight, warping, and flexible or fibre-filled filament.
- **Picks the filament.** A material selects the printer's matching filament preset, one material per plate.
  `form appearance`, `form material`; MCP `set_appearance`.
- **A matcap library.** Matcap under the shading ball opens seven materials lit from the eye for reading a form
  (pearl, graphite, red wax, jade, steel, blue clay, gold); one click puts each on the part.

## Mass properties and engineering materials

- **Mass, centre of mass, inertia tensor and principal axes, computed on the B-rep** (in the CAD kernel), per part
  and for the whole design. An assembly is reported assembled, at any pose of its joints (`pose={"lid_hinge": 90}`);
  each part's tensor is rotated with it and the parts are combined with the parallel-axis theorem. Units mm, g,
  g·mm² (also kg·m²). Verified against closed-form solids (box, cylinder, hollow tube, hollow sphere, two offset
  bodies, a hinged arm in three poses) to 1e-6 relative in `tests/test_massprops.py`.
- **Every density says where it comes from.** A part's mass is its B-rep volume times its material's density, and the
  result names the document the density was read from. A part without a material has no mass: the volume centroid
  is given instead, never a default. A what-if material is computed without saving anything.
- **A sourced materials library** (`form/material_data.py`, read through `form/material_library.py`): density,
  Young's modulus, Poisson's ratio, yield and ultimate strength, elongation, thermal expansion and conductivity, heat
  deflection, for 10 printing filaments and 18 engineering metals, plastics and woods. Every value carries its source
  document, URL, the line it was read from and the date it was read (2026-11-28; Poisson's ratios of PLA, ABS, PC, nylon, PMMA, PEEK and copper 2026-12-03). Printed filaments carry the
  manufacturer's X-Y and Z specimen values and the Z knock-down that follows from them (labelled modelled). A value no
  source gave is reported as unsourced (PETG's Poisson's ratio, PTFE's tensile modulus, ...), never filled in.
- **In the window:** the grams on the size line, pressed, show the centre of mass and the principal axes on the
  part and a glass readout with the mass, its material and density source, the centre, the principal moments and one
  line per part; the same toggle is in Analyze. Concept cards show each concept's mass and material.
- MCP `mass_properties`; `form mass <project> [--part P] [--pose JSON] [--material M] [--frame as_built|assembled]`,
  `form materials [ID]`.

## Pictures: renders, share cards, animations

| | |
|---|---|
| ![Blender render: desk scene, matte blue PLA](images/render-desk-blue.webp) | ![Share card](images/share-card.webp) |
| **Photoreal render** with Blender: studio, desk or dark scenes, matte, PETG, silk, gloss paint, carbon twill, smoked polycarbonate, rubber or metal, any colour, from any angle, layer lines at the slicer's layer height. A design that declares material zones gets each its own material (a smoked visor, rubber trim, a carbon shell). | **Share card**: the part with its dimensions, print time, filament, checks and fit, each labelled with its evidence. |

- **Engine renders** in any view or as a four-view sheet, in the design's looks as the viewport shows them (or one colour per feature with `colour="features"`), for agents to look at their work.
- **One rule for looks**, the same in the viewport, renders, refine pictures and photos: a part's own colour, then the `appearance()` zone on its faces, then the whole design's colour, then the material's colour, else clay. A whole-design colour lies under the zones and never hides them. STEP and GLB carry the source's zones; a 3MF carries one colour per printed body (the part's, else the design's, else the material's).
- **Turntable videos:** Release › Share › **Turntable…** renders the part turning once as MP4, PNG frames, WebP or GIF. `form turntable`; MCP `turntable`.
- **Turntables and revision morphs** as GIF or WebP (`form animate`, `form history --gif`).
- **Hatched illustrations.** The part in ink on paper, with hatching that follows the light: on the share card, from
  the photo render sheet without Blender, and in assembly instructions. `form render --style hatched`,
  `form instructions --style hatched`.
- Renders are illustrations and are labelled as such; they are never evidence.

## Game assets

- **Make it for: Game asset.** On Home, in the brief, or by saying so: a design whose purpose is "game" is never sliced
  or checked against a printer. It stays real CAD (STEP exports as always).
- **The Game asset sheet** builds the asset in Blender: LOD0 to LOD3 at triangle budgets (subdivision cage levels
  first; decimated LODs are automatic retopology and say so), UVs, baked base colour, normal, ORM and AO maps at 1k,
  2k or 4k, and convex-hull collision (the Collision module as an optional one-click module). The viewport switches LODs with each
  one's triangle count against its budget, and shows the asset shaded with its maps, as a UV checker, one map as it
  is stored, or as a wireframe.
- **Engine presets**: glTF and Godot (GLB, metres, +Y up), Unity (FBX, metres) and Unreal (FBX, centimetres, Z up,
  collision hulls `UCX_<asset>_LOD0_NN` named after the LOD0 mesh). Export saves every file as one zip.
- **Checked from the written files**: budgets, closed and manifold, flipped faces, UVs inside 0..1, UV overlap,
  texel density, scale, the baked normal map facing out of the surface, and FBX/USD read back at the design's size.
  Agents use `model_mesh` (a cage modelled in Blender by declarative ops, streamed into the app) and `game_asset`.
  Measured on six original briefs: [Game bench](GAME_BENCH.md).

## Release

![Release: the gate, the frozen files with hashes, and the history](images/release.webp)

- **A release gate** lists what is current, what is stale and what needs acknowledgement.
- **One approval, by a person**, freezes STEP, STL, OBJ, GLB, 3MF and G-code with SHA-256 hashes and a report of every
  check and its evidence. No agent can approve.
- **Released over failed checks, on the record.** Tick each failed check and write why; the release, its manifest and
  its report say it was released with failed checks. Missing or stale files still block.
- **Verify at any time** that a release still matches its hashes; a later commit marks it superseded.
- **Save files…** puts every file of a release in one .zip (STEP, STL, the sliced 3MF, G-code, report, documents and
  manifest); **Show in Finder** opens its folder. `form release-files`.

## Engineering drawings, GD&T and PMI

- **Views from the B-rep.** The CAD kernel's hidden-line removal draws the front, top and right views in first or third angle
  (ISO 5456-2) and an isometric; visible edges wide, tangent edges narrow, hidden edges dashed and left out where a
  visible edge covers them (ISO 128-2). A full section through the bores with 45° hatching and its cutting plane; a
  detail view, circled and lettered, of a chamfer too small to read at the sheet's scale.
- **The sheet.** A4 to A0 and ANSI A to E. The views fix the scale: the largest ISO 5455 scale at which they fit, or
  one step below it so that every dimension fits. A sheet still crowded there leaves out its least important
  dimensions (radii first, then hole locations, then diameters; never a size parameter or an overall size) rather
  than shrink the views further, and the report lists each one it left out. An ISO 5457 border with centring marks and an ISO 7200 title block: title, number, revision, date, material and
  computed mass when the design has a material, the general tolerance, the projection symbol and the geometry hash
  (the release hash once released). A field Form Studio does not know stays empty.
- **Dimensions are the parameters.** Sizes are measured on the solid (plane levels, hole and boss diameters, radii,
  pitches) and each size parameter is bound to the size it equals; with `prove` (the default) the design is built
  again with the parameter nudged to prove which size moves. The report states "N of N size parameters dimensioned,
  0 twice", lists the parameters with no size of their own and what each drives, and `form drawing set` (or the
  app) changes a dimension by committing its parameter.
- **Assembly drawings.** For a design with several parts, `drawing` with `kind="assembly"` makes sheet 1: views
  without hidden lines, a full section through the middle with each part hatched at its own angle and spacing, item
  balloons (ISO 6433) kept in order round the view so leaders do not cross, and the parts list above the title block
  (ISO 7573: item, quantity, part name, material as declared). It carries only the overall sizes and the interface
  sizes, the diameters that reach the outside of the assembly. Equal parts are one item with a quantity. Each item
  then gets its own dimensioned detail sheet, numbered N of M. Every sheet is written as SVG, PDF and PNG, with one
  PDF of all the sheets. `kind="assembly_only"` makes sheet 1 alone.
- **Placement without overlaps.** Linear dimensions are packed into tiers per view side, shortest nearest the part;
  text never sits on an extension line; baseline dimensions nest and chain dimensions share a line (ISO 129-1,
  `"holes": "baseline" | "chain"`); leaders, frames and symbols search for free space. Every sheet reports its
  overlaps (none on a good sheet).
- **Tolerances.** ISO 286 fits computed from the standard's formulas (IT5 to IT11, shaft deviations d to u and their
  holes with the delta rule), checked against the published tables; ISO 2768 general tolerances by class.
- **GD&T and surface texture, only where declared.** Feature control frames (ISO 1101 / ASME Y14.5), datum
  features (ISO 5459) and surface symbols (ISO 21920-1) from the design's `drawing(v)` method or the person's
  `drawing(spec=...)`; a declaration that breaks the standard is refused with the reason. A position frame's
  feature is located by boxed (basic, theoretically exact) dimensions from the frame's planar datums, in place of
  toleranced pitch and location sizes that would conflict with it, and the frame hangs under the feature's size
  callout; a section never takes a datum's letter, repeated notes are written once, and a "Material:" note fills
  an empty title block.
- **Files.** Vector PDF by Qt with the fonts embedded, SVG, DXF (one layer per line type), paper and night PNGs, and
  the sheet as a scene graph (`sheet.json`) for the app's sheet pane.
- **STEP AP242 with semantic PMI.** The drawing's dimensions with their limits, datums and geometric tolerances on
  the solid's faces through the CAD kernel's XCAF document; the file is read back and each annotation compared with what was
  written. `export_pmi`, `form drawing pmi`.
- **Check against a drawing.** `check_drawing` / `form drawing check` reads a person's drawing (a PDF's text layer
  or DXF entities exactly; an image through the agent's rows, each with its place on the sheet), and gives one row
  per dimension: expected and measured, the tolerance used, PASS, FAIL or UNSURE, a crop of the sheet and a render
  with the measured feature lit. The check reads no pixels itself, so nothing it was not sure of is reported as read.
- **From a 2D drawing to editable 3D CAD.** `drawing_to_cad` (and the triage route `drawing`) reads a multi-view
  engineering drawing (a PDF's text layer and vector paths, DXF entities, SVG elements; a picture or a scan is not
  built from pixels: it comes back with its views and tiles to read, status "raster"), finds the views and the projection (first or third angle, from the sheet,
  else from where the plan view sits, reported as assumed), picks the scale the dimensions confirm, and recognises
  extrusions, holes, counterbores, slots, fillets, chamfers and turned parts with bolt circles. The result is a
  FeatureDesign in which every level, diameter, radius and position is a parameter: "specified" when it is a
  dimension written on the drawing, "assumed" when it was measured off the lines or inferred, each with its note.
  The design is built, projected again by the drawing's own hidden-line views and laid on the input: the share of
  line length matched within 0.1 mm both ways and every dimension judged on the rebuilt B-rep are reported as
  measured. Missing views, views that do not line up, a dimension no drawn length carries or a stated scale that
  disagrees come back as questions, and nothing is made.

## Working with other software

| Program | What Form Studio does with it |
|---|---|
| FreeCAD | Opens the STEP, runs a re-import check, writes a macro with every parameter in a spreadsheet, and exports a native PartDesign feature tree (`freecad_partdesign`, `form export fcstd`): sketches with constraints and named dimensions, Pad, Pocket, Revolution, Groove, Fillet, Chamfer, Hole with ISO sizes, Linear and Polar patterns, Thickness, sizes bound to a Params spreadsheet; built and recomputed in FreeCAD, each feature checked against Form Studio's solid, free code rebuilt natively (Fillet and Chamfer on rounded or bevelled edges; Pad, Pocket, Revolution, Groove or Loft per added or cut piece); strict by default: a file is written only when it is one Body, one solid and native features only, else each step with no native form is refused with the construction to use, a design of several solids is refused before FreeCAD runs, and nothing is written or replaced (`strict=False`, `--not-strict`, writes such steps frozen, said so, one Body per part); each step is checked against the volume it changes, so a small feature on a large part cannot hide; the kept script rebuilds the file and any edited states (`states`) with FreeCAD alone. A lint for any `.FCStd` (`inspect_fcstd`, `form fcstd lint`): one non-empty Body, one valid solid backed by its Tip, every shape-bearing object that is not a native PartDesign feature, features that changed nothing (a Pocket cutting air), counts, volume, area, boxes, and a dimension self-check that says where each given value is carried (sketch, feature, solid only, spreadsheet only) or the nearest candidates; a file with scripted objects (FeaturePython, Python proxies, a type from a module that is not FreeCAD's own) is refused before FreeCAD opens it, since opening it would run their code (`allow_python=True`, `--allow-python`, for a file you trust) |
| OpenSCAD | Builds `.scad` designs; Customizer ranges become parameters |
| Blender | Photoreal renders; its 3D-Print Toolbox checks when the add-on is installed |
| Your slicer | Slices, and opens the 3MF or G-code in it |
| Any MCP client | The full engine over 183 tools ([MCP reference](MCP.md)) |
| Any HTTP client | The same tools as a local HTTP API with an OpenAPI 3.1 spec: `form serve-api` ([HTTP API](HTTP_API.md)) |

When a program's version outside the supported range is why something failed, the error names the supported versions
and what to do.

## Conversations and agents

![A conversation: the agent's steps, the view it looked at and its answer](images/app-chat.webp)

- **An agent per conversation.** Each conversation picks its agent, model and reasoning effort: Claude Code, Codex,
  Antigravity CLI, Gemini CLI, Cursor CLI, OpenCode, Qwen Code or GitHub Copilot CLI, a model API, a local model, or a provider you
  added. Model names carry their version ("Opus 5.5"), taken from what the agent reports, in the picker and on every
  reply. Effort follows the task: a mesh to make editable, a mechanism, a styled form, a texture or several parts
  runs at high effort, a new design at least medium; it is never lowered (`[chat] auto_effort`).
- **Agents told their sandbox.** Each agent's instructions say what it cannot do in a Form Studio run (Codex: a
  read-only shell with no network; Claude: no shell) and which Form Studio tools to use instead, so no steps are spent
  on `python`, `curl` or `cat`.
- **Usage limits, calmly.** An agent that reaches its plan's limit is named with when it can work again and what is
  kept; the CLI's upgrade and purchase links are never shown.
- **Many conversations.** Tied to a design or free-standing; searchable, pinnable, renamable. Opening a conversation
  opens its design. The conversation is a glass column on the left of the stage and stays beside the part whenever
  the window is 1200 px or wider: a click into the 3D view, orbiting or Esc leave it open; the button at the left of
  the top row, the one in its header or Ctrl/⌘ J open and close it, and in a narrower window the closed conversation
  is a bar under the part. Drag its edge to resize it (the width is remembered); the mouse wheel scrolls it without
  zooming the part. **Focus** (Ctrl/⌘ .) steps both side columns away and leaves the part alone.
- **Chosen on Home too.** A chip beside Design it in Home's composer names the agent, the model and the effort the
  next design is made with, and opens the same picker.
- **One request, one design.** A conversation keeps every design it made or touched, in order, with its role (made,
  concept, continued) and whether it is still there or in the trash; each design records the conversation and request
  that made it. Designs one request makes share one family, so Home shows them as one card. In a conversation that
  already has a design, the agent says what new code is for: a new revision, a part of it, an alternative or something
  new. A design brief serves every design of its request. Attaching a file before writing makes a draft that becomes a
  conversation when you send; one never sent is cleared.
- **Visible work.** The agent's tool calls fold into a group of steps, the views it rendered appear inline, and time,
  tokens and cost are shown per reply. Retry any reply with another model. Each turn starts under the agent's name
  and model, in its own colour, and its glyph shows whether it reads, builds, checks, writes or waits for you.
- **The plan ticks.** While the agent builds, each step of its plan shows whether it is under way, done or failed,
  with the reason. A failed step opens into a card with the engine's sentence and its hint; Retry runs that one call
  again with the same arguments, without sending the message again, and the agent is told with your next message.
- **Stopped means stopped.** A reply you stop is marked Stopped and offers Continue.
- **The design being made.** While the agent works, the middle of the stage shows the datum, the envelope and
  requirements the brief states, the step in large type and the live plan. Once the kernel builds, the part grows in
  stage by stage under a slowly turning camera, each feature named as it lands.
- **Several designs, one switcher.** A conversation with more than one design shows ‹ 2/3 › beside its title and on
  each design's card: the arrows step through them, the count opens them side by side, and the one you choose
  becomes the conversation's front design.
- **Requirements read back.** Quantities you type (a size, a wall, a thread, a bolt circle) appear as chips over the
  prompt, on Home and in the conversation, as the design will be checked against them. An empty prompt under a part
  offers numbered chips of what can be asked of it.
- **What the agent may use.** Chips under the prompt name the kernel, the web and your files, and say why one is
  off. The Web chip leaves the web out of your next messages, and the conversation records it.
- **Every reply gives the answer.** A turn ends on what was made or changed, the key numbers, the files with their
  full paths, what is assumed and what is open, never only on a pointer to buttons or a view: Form Studio asks the
  agent once for the answer when it did not give one. What the head revision still has open is added once, in words,
  under "Still open". `verify(project)` gives an agent the same done-or-open answer in one call.
- **Replies that read well.** A reply is written at a steady pace with a caret after the last word; scroll up and
  the page stays put, with Latest at the foot to return. Code is a rounded block with its language and Copy.
  Attached photos show as pictures, one large or several as tiles. Replies, your own messages, errors and the steps a
  request finished can be selected and copied, and a web address in a message is a link.
- **Questions as cards.** When the agent needs a decision it asks in the conversation with choices, several choices,
  your own words or an approval, and waits for your answer. `form chat` asks in the terminal.
- **Suggested replies, change cards and revision links.** A reply can end with suggested next messages. A reply that
  changed the design shows r01 → r02 with Compare and Go back. A revision name like r04 opens it.
- **Fix with your agent.** Failed checks, pipeline steps, slices, drafts that do not build and Blender renders have a
  Fix button that sends the failure, with its evidence, to the design's conversation.
- **Suggestions for the open design**, in an empty conversation, from its real state: what fails, what to review,
  which numbers are still assumed.
- **Live follow.** When an agent in another window (Claude Code in a terminal, Cursor) changes a design over MCP, the
  open app shows the new revision, labelled with the agent that made it.
- **Agents know what you make.** The in-app agent and MCP clients are told whether you print and what each design is
  for, so a designer is never asked about a printer.
- **Design skills.** Twenty-eight design skills carry the practice of designing for manufacture: intake, concept
  generation, brief to contract, parametric design, industrial design, design review, failure recovery,
  self-verification, tolerances, snap fits, grips, sheet metal and CNC, assemblies and mechanisms, strength studies,
  FDM engineering, release and more. Claude Code installs them as a plugin
  (`claude plugin marketplace add kaizensx/form-studio`); other agents read the same `SKILL.md` files.

## Any model, any provider

![Settings › Agents: agent apps, provider keys and local models in one place](images/settings-agents.webp)

- **Model APIs:** Anthropic, OpenAI, Gemini, OpenRouter, Mistral, xAI, DeepSeek and Groq, found from your keys. No
  agent app is needed; Form Studio runs the conversation and gives the model its tools.
- **Local models:** Ollama, LM Studio and llama.cpp, found from their running servers.
- **Add any provider by its address.** Settings › Agents › Add a provider… (or `form providers add URL`) takes a base
  URL and an optional key, finds the format (OpenAI-, Anthropic- or Gemini-compatible, with or without `/v1`, or
  Ollama), reads the models and which of them call tools, and shows what it found, for example "Connected:
  OpenAI-compatible, 374 models, tools supported by 323 of 374", before you save. It sends one real test message
  ("Reply OK", a few tokens) and, when the server does not list tool support, one ping-tool request, so a llama.cpp,
  LM Studio, vLLM or Ollama server is marked as calling tools only when a model did; a refusal shows the server's own
  words, and a model still loading ends in a timeout that says so. The key is kept in Form Studio's private secrets
  file and never shown again. Saved providers can be edited, tested on one model or removed.
- **Test connection always ends.** Each agent app's test runs it headless with a 90-second limit and ends with the
  reply, the error and what the program wrote, or the command it ran. On Windows the program is also looked for where
  its own installer puts it (Qwen Code's `%USERPROFILE%\.qwen\bin\qwen\qwen.exe`, npm's `.cmd` shims, winget,
  scoop, `%LOCALAPPDATA%\Programs`).
- **Fewer tools up front.** Agents without tool search (model APIs, Codex, Gemini CLI, Cursor, OpenCode and the other
  CLIs) start with a core of Form Studio's tools and load a pack (strength, mesh, drawing, board, cam, print,
  assembly and more) with `load_tools` when the work needs it; Claude Code gets every tool. `[chat] <agent>_toolset`
  in studio.toml chooses another set. Every tool reads its arguments strictly: a key, value or option it would not
  use is refused by name with the accepted ones, never dropped.
- **Agents may think for a long time.** A silent agent is stopped after 20 minutes by default (Settings › Agents ›
  Stop a silent agent after; 0 never stops it); anything it does starts the count again.
- **Install and remove the publisher's way.** Each agent app installs with its publisher's own method for your
  system (PowerShell installers, winget or Homebrew), and How to remove shows the exact command to copy. A program
  left behind by an uninstall reads Not installed, with the file named and the command that deletes it.
- **Chat off says so.** With "Chat with an agent in Form Studio" turned off, the prompt, the agent selector and
  Settings say "Chat is off" with Turn on chat, never "No agent is connected"; agents keep their state and Test.
- **A model menu for hundreds of models.** Search, vendor sections, ↑ ↓ and Return, free models marked, the models you
  used pinned under Recent. Batch-only variants and models without tool calls are left out.
- **No surprise default.** A provider's Default is the model you last used with it; until then the menu asks you to
  pick one. Switching agents brings back the model you last used with that agent. When an agent states its own
  default (Codex's config, Gemini CLI's and OpenCode's settings, or the version it reported on its last run), the
  menu names it: "Default · GPT-6.1-Sol".

![The model menu, searching a provider's models](images/model-picker.webp)

![Add a provider: the address, what was found, and the models it lists](images/provider-added.webp)

## Test plan and results report

- **Test plan** (`form/reports.py`): one test per requirement of the brief, per fit (ISO 286 holes and pairs, the fit
  window, assembly mates), per critical dimension (brief and interface parameters, measured or specified values, the
  overall size) and per strength-study load. Each says the instrument (10:1 rule), the limits and their source
  (untoleranced: ISO 2768-1 m), the readings and when it passes. PDF set in Geist (`form/pdfdoc.py`: vector text,
  fonts embedded), Markdown and a checklist CSV that is filled in and recorded with `form testplan record --csv`.
- **Results** are recorded only as measured (`record_physical_result(kind="test")`), with the instrument and the limits
  they were judged against.
- **Results report**: design, revision and hashes; every check and study with its evidence class and stated error;
  the physical results against the plan; open items; a verdict that is PASS only with every required test measured
  and nothing open. A claim with no physical test (a face count) is listed as not tested, with why.

## Moving and sharing designs

- **One file per design.** Export a design with its revisions, conversations and the code it was built from as one
  `.formstudio` file, and import it on another computer. Clashing ids get new ones and nothing is overwritten; older
  `.formproj` files still import. `form export`, `form import`; MCP `export_project`, `import_project`.
- **Conversations** export alone as Markdown (to read) or JSON (to import again). `form export-conversation`.
- **Every file you take away, in one folder.** Each design has `outputs/` in its folder with the head revision's
  files: STEP, STL, OBJ, GLB (in metres, as glTF is) and 3MF, a STEP and STL per part of an assembly, and every file a
  tool makes to hand on: G-code and setup sheets (`outputs/cam/`), drawings (`outputs/drawing/`), board fab files with
  a Gerber zip (`outputs/board/`), robot files, renders, reports, cost curves and flat patterns, named
  `<design>_rNN_...`. When the design moves to a new revision, the previous files move to `outputs/history/`. Each
  result lists its files with full paths (`delivered`), and `get_project` and `verify` list the head's
  (`output_files`); the command line and the app deliver to the same place.
- **Backups** (`form/backup.py`): every design and conversation on a schedule to a folder you choose, optionally pushed to a Git repository you own with your own credentials (never created for you, never a stored password). One .zip per backup with the SHA-256 of every file, verified after writing, the oldest pruned; a restore writes back the same bytes. Settings › Backups, `form backup`, MCP `backup`.
- **Recently deleted**: 30 days with the days left and the backup that holds each design; put back with its conversations; after 30 days a design leaves only when a verified backup holds it.

## Building blocks for agents

Inside the engine, recipes are parametric building blocks written as code, each with its own engineering checks. An
agent may start a design from one when it fits (`describe_recipe`, then `create_project`) and change anything after
that. They are internal: Form Studio does not offer them to people as a library, and every design starts from what the
person describes. Designs made from one open, build and release like any other.

For developers: `form recipes list|inspect|install|uninstall|source`, `form recipes export|import|derive` (a recipe
as one `.formrecipe` file, or a design turned into a recipe), and [Writing a recipe](RECIPES.md).

## 3D printing (optional)

Printing is one way out among several. Turn it on when you print and every design can be checked for your printer,
sliced by your own slicer and played back; leave it off and none of it gets in the way.

### For a printer, or just a 3D model

![A 3D model in Check: size, solid, mesh and STEP round trip, with no print checks](images/model-prove.webp)

Every design has a **purpose**: *For 3D printing*, or *Just a 3D model* for rendering, CAD exchange, CNC, laser
cutting, moulding or visualisation. New designs start from your answer on Home; change it any time in the Overview or
from the top bar. `form new … --purpose model --process cnc`, `form purpose <project> model`.

- **A 3D model is checked as a model.** Size, a valid solid, a closed mesh, the STEP round trip, loads and assembly
  checks run; overhangs, bridges, plate contact, the build volume, nozzle walls, the printer-accuracy fit model and the
  slice do not, and Review says so. The thinnest feature is compared with the process you name (about 0.8 mm for CNC
  or injection moulding, 2 mm for casting). The pipeline has no Slice step and the Fit study is hidden.
- **Its release** holds STEP, STL, 3MF, OBJ and GLB, a four-view sheet and an iso render, with no G-code and no print
  report.
- **3D printing is optional.** It is off until you turn it on in the launcher or in Settings › General › Set up
  for. While it is off there is no printer chip, no Fit study, no slicer install, no print rows in Check, no Printing
  tab and no print tools for agents (they answer "printing is off; enable it in Settings"). New designs are 3D models.
  People who already printed before this change keep printing: a configured slicer or printer, or designs made for
  printing, turn it on once at the first start.
- **Design only.** Slicing is optional per design, for every design, or when no slicer is installed. Checks, exports,
  renders and releases work without it, and the release says what it does not cover.

![The release of a 3D model: STEP, STL, 3MF, OBJ, GLB and rendered views](images/model-release.webp)

### Fit

![Fit: a section through the pocket and the modelled chance of fitting](images/app-fit.webp)

The gap between a printed cavity and the object it holds is modelled from three uncertainties: the object's
dimension (measured, specified or assumed), the printer's bias and spread for this filament, and the tolerance window
you accept. Form Studio reports:

- the **chance the gap lands in the window**, with the chance of too tight and too loose;
- a **section** through the interface with the clearance per side;
- the **recommended clearance** for a centred gap;
- the **cheapest way to raise the odds**: measure the object, print the fit coupon, or print a thin test ring cut from
  the real interface (`slice_test_piece`).

Measurements from a printed coupon calibrate the printer profile and are reused by every later design.

### Printers, slicing and print simulation

![The print simulated from the slicer's G-code, layer by layer](images/print-sim.webp)

- **Your slicer, your presets.** The Slicing module: a slicer for most printers, and one each for Bambu, Prusa, QIDI,
  Elegoo and Snapmaker printers. Packed profiles (`.opc`) from the slicer for most printers are read directly; a profile never has to be exported by
  hand.
- **Every printer you have.** Form Studio finds every printer set up in every installed slicer and lets you choose
  printer, filament and process per design or as the default. Slicing, the bed size and the nozzle checks follow the
  choice, at once: Settings, the top bar, the plate and the open design's checks update without a restart.
  `form printers`; MCP `list_printers`, `choose_printer`.
- **Several plates.** A design whose parts do not fit one plate is laid out part by part on as many plates as needed,
  each in its own orientation and sliced, with time, filament and cost added up, never off a plate: the packer turns
  parts about Z and keeps the gap, the brim's room and the bed's excluded zones clear. The 3D view shows every plate.
  The 3MF carries every plate the way the slicer reads plates (plate entries for the slicers for Bambu printers and
  most printers, a bed grid for the slicer for Prusa printers), and Open in slicer opens them all. A part too big for any plate is named, with what would fit it.
  Each part can have its own orientation, material and layer height (`set_part_print`): parts that differ in
  material or layer height go on separate plates, each sliced with its own filament and layer height, and the 3MF
  carries the layer height on the object.
  Review and the print simulation switch between plates. `form plates`, `form pack --3mf DIR`; MCP `plate_plan`,
  `set_part_print`, `open_in_slicer(copies=N)`.
- **Watch it print.** The G-code is read back and played in 3D with a nozzle marker, line-type filters, a per-layer time
  chart and the slicer's own time and filament estimate. Jump to the next bridge or overhang wall.
- **Copies on a plate:** does N fit, how they pack, and how many plates they take.
- **Cost:** filament, electricity and machine time from the slice and your prices. Form Studio never guesses a price.

![Several plates in Check, each sliced on its own](images/plates.webp)

- **Open in your slicer, ready to print.** Check › **Open in slicer** (the slicer you chose
  for your printer) chooses the settings for this part on this printer and says why, one line each, labelled computed or
  heuristic: the orientation finder's first choice, layer height from the nozzle and the part's slopes and size, walls
  and top and bottom layers from its load and thinnest wall, infill and pattern, supports only where overhangs need
  them (tree or normal), a brim for tall, narrow or warping parts, the seam, the filament for its material and the
  speed profile (one of the printer's own process presets). It starts from the slicer's preset and overrides only
  those keys, slices for real so time and grams show first, writes a project 3MF with the plate, the oriented part,
  the settings and the filament, reads the settings back from it and opens it in the slicer. `form slicer-open`;
  MCP `open_in_slicer`.
- **Every printer you have, compared.** Check › Every printer slices the design for real on each printer set up in
  each installed slicer, with its own process and filament, and shows time, filament and cost side by side with the
  fastest, least filament and cheapest marked. `form compare-printers`; MCP `compare_printers`.

## Setup, settings and updates

![Settings › General: how you use Form Studio](images/settings-general.webp)

- **Setup by itself.** First start installs what Form Studio needs (the standard-parts libraries, a slicer if you
  print, an agent and its sign-in) and pauses only when you have to sign in or download something, then carries on.
  Every command is shown before it runs. `form setup --auto` does the same headless.
- **Settings** (Ctrl/⌘ ,), with search over settings, modules, agents and actions that opens the exact row: a rail of
  pages (General, Agents, Modules, Printing, Costs, Appearance, Backups, Updates & network, Privacy, About), each thing
  in one place, with a status strip on Agents and Modules naming what needs you. Every optional module or app that is installed has a **Use in
  Form Studio** switch: off, it stays installed and Form Studio never calls it. Agent,
  model and effort are picked from what is set up; slicers and programs (Blender, OpenSCAD, FreeCAD, Claude Code) show
  whether and where they were found, with Browse as a fallback and what each one unlocks; numbers are checked as you
  type; every value can be reset to its default. Changes apply at once.
- **Feedback on every click.** Buttons show a spinner and a working label while the engine works; a bar under the top
  bar names any work over 300 ms with progress, and a toast says when it finished or failed. A toast shows the time
  it has left, waits while hovered or focused, is announced to screen readers and is reached with F6.
- **Installs from the row.** Install starts on the first press; its log opens directly under the row, and the page
  stays where it was.
- **One row for anything with a state.** Modules, apps, slicers, mesh generators, agents, providers and connected apps
  read the same way: where it stands as a tag (Installed, Not installed, Update available, Sign in needed, Ready),
  the one thing to do now, and the rest behind a chevron (Remove… says how much it frees).
- **Remove everything Form Studio installed.** At the foot of Settings › Modules: every module, data set and program
  copy Form Studio downloaded, with its size, and the apps its tools are taken out of. Your designs, settings and own
  programs stay.
- **Form Studio Live.** Once a day a small signed file explains known errors where they appear, tagged *updated
  guidance*, with one button that opens the right place. Nothing about you is sent, anything that does not verify is
  ignored, and Settings › Updates & network or `form live off` turns it off.
- **A theme from three colours, and high contrast.** Settings › Appearance › Theme makes every colour from a room, a
  text and an accent colour, each contrast checked and listed. High contrast gives black and white with solid panes.
- **Sound, off by default.** Six short sounds, each with one meaning (a pick lands, done, waiting for you, a result
  to look at, a failure, a release approved), offered once at first run and under Settings › Appearance. Every sound
  has a visual twin.
- **Search by meaning.** Search (Ctrl/⌘ K) also finds designs and notes whose words differ but mean the same ("a
  cradle for my phone" finds a device stand), on this computer only: by a local embedding model when one is already
  installed, otherwise by a built-in vocabulary of related words.
- **What's New** after every update, once, and any time from About and Help. Updates come from one release line,
  the releases on `main`.
- **Command palette** (Ctrl/⌘ K) for every action and every design.

![Command palette](images/app-palette.webp)

## On GitHub

- **Pull requests** that touch the engine's building blocks or the interface get before and after pictures.
- **A nightly slicer compatibility matrix** (every sample design through every slicer CI installs) and **benchmarks** are
  published on the website: [compatibility](https://kaizensx.github.io/form-studio/compat/) and
  [benchmarks](https://kaizensx.github.io/form-studio/bench/).
- **Releases** ship with `SHA256SUMS`, build provenance and an SBOM.
