# Direction I: Lightdesk, one bench

Date: 2026-11-28. Status: **approved; being built on the branch `direction-i`.** What is built is listed in [Built so far](#built-so-far-branch-direction-i); the rest of this page is the proposal as it was drawn.

Direction I keeps Lightdesk (`docs/design/DIRECTION.md`): the room, the warm pool, glass panes, one cyan, Geist and
Geist Mono, the film-title cue, the conversation on the left, the pane on the right, the floating dock. It changes
where things live, so that the waves in `docs/plans/2026-11-27-beyond-studio.md` (A to L) and
The niche sweep (private operations repository) (M to W) fit without a ribbon, a tab grid or a second window.

- [The idea in one paragraph](#the-idea-in-one-paragraph)
- [The map](#the-map)
- [Decisions, and why](#decisions-and-why)
- [Where each thing lives](#where-each-thing-lives)
- [How the eye travels](#how-the-eye-travels)
- [Screens](#screens)
- [Signature moments](#signature-moments)
- [Motion spec](#motion-spec)
- [What changed from Lightdesk](#what-changed-from-lightdesk)
- [What is real in the pictures](#what-is-real-in-the-pictures)
- [What was checked, and what was not](#what-was-checked-and-what-was-not)
- [Choices for the owner](#choices-for-the-owner)
- [How the pictures are made](#how-the-pictures-are-made)

## The idea in one paragraph

Everything the app can do to a design is one of four verbs: **Design** it, **Check** it, **Make** it, **Document**
it. Those are the four modes at the top of the window, and the four chapters of **the Bench**. The pane on the right
is always the Bench's chapter for the mode you are in, written in one row grammar: a state, a name, a number, and
the word that says how the number is known. Open the Bench (Ctrl/⌘ B) and the pane widens into all four chapters at
once. A result is never a new page: it appears on the part, and a legend under the part says how it is known and
what it does not tell.

## The map

```
┌─ design capsule ──────────┐      ┌─ modes ──────────────────────────┐      ┌─ app ───────────────┐
│ mark · name · rev · state │      │ Design   Check   Make   Document │      │ activity  ⌘K  ⌘B  ⚙ │
│ opens: Overview           │      │ one line of state under each     │      │ printer (Make only) │
└───────────────────────────┘      └──────────────────────────────────┘      └─────────────────────┘
┌─ conversation ─┐ ┌dock┐ ┌─ tool options ─────────┐        ┌cube┐ ┌─ pane: the Bench, docked ───┐
│ picker, New,   │ │ 4  │ └────────────────────────┘        │    │ │ Design   → the tree, with   │
│ Fold           │ │uni-│                                   └────┘ │            the rollback bar │
│                │ │ver-│            THE STAGE              shading│ Check    → studies          │
│ what was said: │ │sal │                                          │ Make     → routes           │
│ steps, plan,   │ │ ── │        the part, in the room             │ Document → documents        │
│ replies with   │ │mode│   dimensions, sketches, handles,         │ ─────────────────────────── │
│ sources,       │ │tools│  maps and markers are drawn on it       │ the selected row, opened:   │
│ revision cards,│ │    │                                          │ values or Source            │
│ hand-edit notes│ └────┘                                          │                             │
│                │                                                 │                             │
│ ─────────────  │  size line          ┌─ result strip ─────────┐   │ ─────────────────────────── │
│ prompt, agent  │  mass, how known    │ legend · error · limits │   │ pipeline, one line          │
└────────────────┘  or a key hint      └─────────────────────────┘  └─────────────────────────────┘

Sheets over the stage (the conversation stays):   Bench open (⌘B) · Overview (design capsule)
Sheets over the window:                           Palette (⌘K) · Settings · Home
```

Fixed positions at 1440 × 900: edge 20, gap 12. Conversation 340 wide, pane 332 wide, dock 48 wide at the stage's
left edge, stage 644 wide between them. Top row on one centre line.

## Decisions, and why

| # | Decision | Why |
|---|---|---|
| 1 | **Four modes: Design, Check, Make, Document.** Today's five stages become four | They are the plan's own grouping (its parity matrix and the Bench's groups). One set of words for the modes, the Bench, the palette and the CLI means a person learns the app once. Five stages plus a Bench with different groups would be two maps of the same place |
| 2 | **Describe becomes the Overview**, opened from the design capsule | The brief, the measured values and the purpose describe the design, not a step of work. As a mode it sat empty most of the day. As the Overview it also holds what wave P adds: decisions with their source, open questions, files by kind, the family, revisions |
| 3 | **Fit becomes a study in Check** | Fit yield is a model with an evidence class, exactly what a study is. As a row it gets a state, staleness and a place in the report for free |
| 4 | **The right pane is the Bench, docked.** One pane, one row grammar, in every mode | Today the pane changes its whole character per stage. With studies, routes and documents arriving it would have to become tabs. One grammar (state dot, name, number, evidence word) reads the same for a feature, a study, a route and a sheet |
| 5 | **The Bench opens into a sheet** of four columns, no tabs (Ctrl/⌘ B, or the button in the top right) | The reference has a Toolbox of 32 tools in four tabs: three quarters are always hidden. Thirty rows fit on one sheet at 50 px each. Everything is visible, each with its state, and a row that cannot run is dimmed and says what it needs |
| 6 | **A selected row opens in place**, under the list | No modal, no second pane. The list stays as the way out. The opened row takes what it needs; the list keeps its size |
| 7 | **Results live on the part; a strip under the part is their legend** | The legend is where the eye already is. It always carries three things: the scale, how the result is known (with the error), and what it does not tell. That is the honesty rule made into a component, shared by stress, thickness, draft, deviation, layers and stock |
| 8 | **The tool dock is mode-aware:** four universal tools (Select, Measure, Section, Annotate), then the mode's own | Hand modelling adds nine tools to today's eleven. One list of twenty is a ribbon standing up. Per mode the dock never passes fourteen, and it is the same capsule in the same place |
| 9 | **Tool options sit at the head of the stage**, one capsule, always in the same spot | Beside the active tool they crossed the part (tried in the first render, rejected). A fixed place also means the hand learns it |
| 10 | **The tree's gutter is the rollback bar** | Lightdesk's one drawn line was the listing's gutter, lit as the build's progress. Dragging it is the same picture run by hand: no new control is drawn |
| 11 | **The lower half of the Design pane is Values or Source** (wave U) | Code, slider and handle change one value. Showing the method under the tree, with the selected feature's lines lit, says that without a paragraph. Off by default; a person who never asks never sees code |
| 12 | **A view cube and a shading chip** at the stage's top right (wave M) replace the row of view buttons | Five buttons for views were the widest thing at the foot of the stage. The cube does the same in 64 px and leaves the foot for the size line and the result strip |
| 13 | **Every reply that rests on something ends in Sources** (wave O), built from the tool log | A number in a reply carries a superscript; the block says simulated, specified, opened. The app's brand is honesty: this is where a first-time visitor sees it |
| 14 | **In Document the conversation folds to the bar** and the sheet takes the stage | A drawing at fit-to-stage with the column open had 5 px dimension text. Folded, an A4 sheet at 1:1 shows at 3 px per mm and its text is 11 px. Calm mode already exists; Document uses it by default |
| 15 | **The printer chip shows only in Make**, and only with a print route | It is a property of one route, not of the app. Elsewhere its place holds the activity line |
| 16 | **Sheets over the stage are denser glass** (80 % plate) | Thirty rows of text over a blurred clay part were not readable at the first render. A sheet is for reading; the room still shows around it |

## Where each thing lives

| Thing | Lives in | Shown when |
|---|---|---|
| Feature tree, rollback bar, suppress, reorder, rename, author marks | Design pane | Always in Design |
| Sketch, extrude, cut, revolve; fillet, chamfer, hole, pattern, shell | Dock, Design group | In Design |
| Sketch on a face, constraints as glyphs, degrees of freedom | On the part; counts and values in the opened row | While a sketch is open |
| Edge handles, gizmos with a number field, edit a dimension on the model | On the part | While the tool is active or a dimension is double-clicked |
| Source of the design | Design pane, lower half, Source | On request |
| Contract (proof sheet), make it lighter, optimise, variants, refine, catalogue parts (maker hardware from dated datasheets, placed with their mating cut) | Bench, Design chapter; palette; completions in the conversation | Bench open; proof rows also while a build runs |
| Checks, mass and inertia, strength, modes, thickness, machinability and other DFM, fit, interference, motion | Check pane (Bench, Check chapter) | In Check; result on the part with its strip |
| Fixtures and loads | Dock, Check group (anchor); drawn on the part | While a study is being set up or shown |
| Analysis maps (thickness, draft, access, zebra, curvature), X-ray, explode | Dock, Check group; strip as legend | In Check |
| 3D print (plates, slice, print simulation), CNC with stock simulation, STEP with PMI, flat pattern, service preflight (a cut service's dated limits, ✅ ❌ ❓ per row), robot files, board and enclosure, renders | Make pane (Bench, Make chapter) | In Make; plates or stock on the stage, a timeline in the strip |
| Printer and slicer | Top right chip; Settings › Printing | In Make with a print route |
| Drawings with GD&T, parts list, standard parts, assembly steps, test plan, report, release | Document pane (Bench, Document chapter) | In Document; the sheet on the stage |
| Brief, purpose, measured values, decisions, open questions, files, family, revisions and branches | Overview (design capsule) | On request |
| Conversations, model picker, attachments, plan card, sources, live status, hand-edit notes | Conversation column | Always; folds to the bar |
| Every action, design, feature, study, document and setting | Palette, Ctrl/⌘ K | On request |
| Designs, families, import, trash, first-day starts | Home | Before a design is open |
| Set up for, agents and connected apps, modules and mesh generators with size and state, printing, costs, appearance, backups, updates and network, privacy | Settings (ten pages, each thing in one place; a status strip on Agents and Modules) | On request |
| Triage of any input, scans to CAD | Home's composer and the conversation (unchanged) | When something is dropped |
| Texture (a displacement texture as a feature, its export mesh audited) | Bench, Design chapter; the textured part on the stage | In Design; the stage always draws it |
| Scan check (a scan's deviation, regions, wall thickness, fits) | Bench, Check chapter; the scan on the part, coloured, with its strip | In Check, once a scan is attached |
| Mesh quality (a process-grade mesh of the solid with its numbers) | Bench, Make chapter | In Make |

## How the eye travels

1. **Top centre: where am I.** Four words; the lit one is the mode, the line under each is its state.
2. **Centre: the part.** Still the only bright thing. Whatever the mode adds is drawn on it.
3. **Right: what there is to ask.** The list for this mode, then the one thing you opened.
4. **Under the part: can I trust it.** The strip: scale, evidence, limits. Or the size line when nothing is shown.
5. **Left: what was said.** The record, read when you want the reason.

The hand follows the same path the other way: say it on the left, or pick a tool from the dock and work on the part.

## Screens

All at 1440 × 900, rendered at 2x, dark and light. HTML is the screen's name with `.html`.

| Screen | Dark | Light |
|---|---|---|
| Home | `home-dark.webp` | `home-light.webp` |
| Designing (the agent builds) | `designing-dark.webp` | `designing-light.webp` |
| Design: tree, rollback bar, hand tools, sketch on a face | `design-dark.webp` | `design-light.webp` |
| Design: a picked edge with its handle, and the Source pane | `design-edge-dark.webp` | `design-edge-light.webp` |
| Bench, open | `bench-dark.webp` | `bench-light.webp` |
| Overview of a design | `overview-dark.webp` | `overview-light.webp` |
| Check: a strength study | `study-dark.webp` | `study-light.webp` |
| Document: a drawing sheet | `drawing-dark.webp` | `drawing-light.webp` |
| Make: multi-plate print | `make-print-dark.webp` | `make-print-light.webp` |
| Make: CNC with the stock simulation | `make-cam-dark.webp` | `make-cam-light.webp` |
| Settings | `settings-dark.webp` | `settings-light.webp` |
| Command palette | `palette-dark.webp` | `palette-light.webp` |
| Variant: the sheet as white paper in the dark room | `drawing-paper-dark.webp` | |
| Storyboards of the three moments | `moment-develop-dark.webp`, `moment-rollback-dark.webp`, `moment-unfold-dark.webp` | |

## Signature moments

Each is a real capability shown, not decoration, and each can be skipped by a key or a click.

1. **A result develops.** When a study's result is first shown, the map comes up on the part from the peak outward,
   like a print in the tray; the legend settles; the error statement lights last. 520 ms. A result that did not
   converge never plays it: it shows its reason.
2. **A feature lights as the bar passes.** Drag the rollback bar through the tree: the part steps back under it from
   the kernel's checkpoints, the feature the bar passes flashes its edges once in cyan, later cuts stay as faint
   outlines. The bar itself has no easing; it is under the pointer.
3. **The sheet unfolds from the part.** Going to Document, the part's visible edges light, the camera turns to the
   front, the top and side views swing out on the hinges a third-angle sheet implies, and land on the paper.
   Dimensions fade in last. 480 ms, once per visit.

## Motion spec

Lightdesk's tokens stay (`Theme.qml`: press, ui, cross, camera, part; `easeOut`, `easeMove`). New entries only:

| What | Duration | Easing | Notes |
|---|---|---|---|
| Mode change: the lit segment glides, the pane's rows cross-fade | 180 ms | ease-out (0.16, 1, 0.3, 1) | The pane keeps its frame; only its rows change. The dock's mode group fades, the universal four do not move |
| Bench opens: the pane's left edge travels to the stage's left edge | 220 ms | ease-out | Columns fade in over the last 120 ms, staggered 20 ms. Closing is 160 ms |
| A row opens in place | 140 ms | ease-out | Height and opacity; the list above does not move |
| Tool options change | 0 ms | none | Used all day: a cut |
| Rollback bar | follows the pointer | none | Feature flash 140 ms linear in, ease-out; row glass 80 ms. Budget: under 100 ms from position to solid |
| Result develops | 520 ms in all | ease-out | Mask radius 0 to 320 ms; legend and error line 320 to 520 ms |
| Sheet unfolds | 480 ms in all | ease-in-out (0.65, 0, 0.35, 1) for the fold | Edges 0 to 140, fold 140 to 340, landing 340 to 480, dimensions +120 |
| Strip appears under the part | 180 ms | ease-out | 8 px rise, as panes do today |
| Handle drag, scrubbed number | follows the pointer | none | The draft's impact number updates when the kernel answers; it never animates toward a value it does not have |
| Sources block under a reply | 120 ms | ease-out | Opacity only, after the text has finished streaming |
| Stock or layer scrub | follows the pointer | none | Playing: real time scaled so a whole job takes 8 s at most |

Rules: nothing over 520 ms; nothing that is used every minute animates; a signature moment plays once per result
or visit and is cut by any input; Reduce Motion turns each into a cross-fade of 160 ms or less.

## What changed from Lightdesk

| Lightdesk today | Direction I | Why |
|---|---|---|
| Five stages: Describe, Design, Fit, Review, Make | Four modes: Design, Check, Make, Document | Decisions 1 to 3 |
| The pane is a different panel per stage; the pipeline is a second pane | One pane, one row grammar; the pipeline is its last line (as the app already does) | Decision 4 |
| No single place for studies, routes and documents | The Bench, docked and open | Decision 5; plan wave A |
| Eleven tools in one dock | Four universal, then the mode's; options at the head of the stage | Decisions 8 and 9 |
| View buttons at the foot of the stage | View cube and shading chip, top right | Decision 12 |
| The gutter line shows build progress | It also is the rollback bar | Decision 10 |
| Replies end in text | Replies end in Sources; numbers carry superscripts | Decision 13 |
| Describe as a stage | Overview from the design capsule, with decisions, questions, files, family | Decision 2 |
| Printer always in the top right | Only in Make with a print route | Decision 15 |
| Smallest type 9.5 px (role words in the listing) | Smallest type 11 px | The brief's "nothing tiny" |
| Role words (STRUCTURE, ACCESS) on each feature | The feature's own value and who made it | The role told less than the value; author marks are wave O |

Unchanged: the room and pool, glass, cyan as the one accent, Geist, the cue while building, the conversation
column and its fold, the prompt's thin caret and `›`, numbered completions, dimension tags on the part, evidence
words in mono capitals, pass and review as state colours only.

## What is real in the pictures

| In the pictures | How it is known |
|---|---|
| The part (a NEMA 17 motor mount), each stage of it, its 30 faces | **Computed**: built with build123d on OCCT by `tools/build.py`, stage by stage |
| 56.0 × 52.0 × 62.0 mm, 38.98 cm³; 39.87 cm³ at step 5 | **Computed** by the kernel in that build |
| 105.2 g | **Computed**: that volume × 2.70 g/cm³ (6061, a typical handbook density) |
| 22 mm pilot, 31 mm screw square, 3.4 mm clearance holes | **Specified**: the NEMA 17 frame and ISO 273 medium clearance for M3, from memory of those standards, not opened for this work |
| The drawing's views | **Computed**: OCCT hidden-line removal of that solid (`tools/hlr.py`). The dimensions drawn are the build's own values |
| The stock in the CNC screen; 137.0 of 213.8 cm³ removed | **Simulated** for these mockups: a height-map stock removal at 0.1 mm for a Ø6 flat tool with 2 mm steps (`tools/fields.py`). It is not the app's CAM, which does not exist yet |
| Sketches, handles, dimension lines, loads | Drawn over the render through the render's own camera, so they sit where the geometry is |
| The plate layouts | The real part, placed by hand at a 60 mm pitch on a 180 mm plate |
| Hand estimate 21.6 MPa | **Computed** here: 250 N × 29 mm over a 56 × 6 mm section (bh²/6 = 336 mm³) |
| **The stress map and every strength number** (14.2 MPa, 19.4, 0.006 mm, ≤ 2.8 %, 0.04 %, the convergence points) | **Illustrative.** No solver ran. The field is a hand-shaped function in `tools/fields.py`. They show how a result would read, not what this part does |
| 276 MPa yield for 6061-T6 | A typical handbook value, quoted from memory |
| Print time, filament, CAM time, file sizes, engine sizes, "98 %" fit, check counts, conversation text, dates, costs, the code in the Source pane | **Illustrative** demo values and wording |
| Echo dock, Kilo box thumbnails on Home | The app's own 3D view, cut out for direction H |

In the app each of these would carry its evidence word, as the mockups show. In this folder the last three rows are
invented for the demonstration and must not be quoted as results.

## What was checked, and what was not

Checked on the renders, at 200 % crops, dark and light: the tree and its opened row, the conversation with Sources,
the top row, the sketch on the face (registered to the face; the gusset in front masks it), the edge handle, the
legend strip, the Bench's rows, the drawing's front view and whole sheet, Home's shelf, the contract card. Found and
fixed on the way: a tool-options capsule crossing the part, a title capsule laid out in a column, a hint running
into the size line, stretched state dots, truncated labels, the picture's rectangle showing in light, a bloom that
hazed the whole part, text under 11 px on the sheet, sketch tint drawn over a gusset that hides it.

Not done, or not verified:

- **Not built.** These are HTML pictures. Glass here is `backdrop-filter`; in Qt it is `Glass.qml`, and the look of
  dense sheets over the room has to be checked there.
- **The part pictures are offline renders** (Blender Cycles of the kernel's mesh), chosen to match the app's clay.
  They are a target for the viewport, not a capture of it. The glow on the stress map in particular (an emissive
  map plus a bloom) has no equivalent in the app's view today.
- No hover, pressed, focus, empty, error or loading states were drawn, and no window under 1440 px.
- Only one state per screen. Assemblies, a failed study, a stale Bench, a design for moulding, sheet metal, motion,
  boards and the test plan have a place in the map but no picture.
- Light theme: every screen was rendered and looked at whole; fewer 200 % crops than dark.
- The storyboards are three stills each. The timings are a specification, not something watched in motion.
- Banding: looked for at 200 % on the room and the pools and not seen; the pages carry a fine noise layer, as the
  app dithers in its shaders. Not checked on an 8-bit external display.
- Wording was written for the pictures and has not had a copy pass.

## Choices for the owner

Each is drawn one way; the other way is described (or rendered, where said).

1. **Modes.** (a) Four modes, with Describe as the Overview and Fit as a study: drawn. (b) Keep Describe as a first
   mode, five in all: more familiar, but one mode is then a form rather than work on the part.
2. **The sheet in the dark theme.** (a) A night sheet, ink in light on a dark plate, dimensions in cyan:
   `drawing-dark.webp`. (b) White paper in the dark room, as it will print: `drawing-paper-dark.webp`. P would
   switch between them either way; the question is the default.
3. **The dock.** (a) Vertical at the stage's left edge, as today: drawn. (b) Horizontal under the part: closer to
   the hand, but it competes with the result strip and with the bar when the conversation is folded.
4. **The stress map's colours.** (a) One hue: clay, then cyan, then white at the peak, so the part "lights where it
   works" and cyan stays the only accent: drawn. (b) A conventional many-colour scale as an option in the legend,
   for people who read results in other tools all day.
5. **Feature rows.** (a) The value and who made it: drawn. (b) Keep the role word (STRUCTURE, ACCESS) as today and
   show the value only in the opened row.

## How the pictures are made

```
.venv/bin/python docs/design/directions/i/tools/build.py  OUT     # the part, stage by stage (kernel)
.venv/bin/python docs/design/directions/i/tools/fields.py OUT     # illustrative stress mesh; stock height map
.venv/bin/python docs/design/directions/i/tools/hlr.py    OUT     # hidden-line views
blender -b --python docs/design/directions/i/tools/render.py -- OUT RENDERS    # Cycles, transparent, orthographic
.venv/bin/python docs/design/directions/i/tools/assets.py OUT RENDERS          # feather, WebP, assets/geo.js
.venv/bin/python docs/design/directions/i/tools/shoot.py [screen ...]          # the screens, 2880 × 1800 WebP
```

`assets/geo.js` holds the cameras' projections, the hidden-line paths and the computed numbers the pages read.
The plate renders were made in a second run after a spacing change; `assets.py` expects all renders and one `proj.json` in RENDERS.
The screens are saved as WebP at quality 95 (about 300 kB each) rather than PNG (about 1.5 MB each).

## The frame grid

One spacing scale, one radius scale and one capsule height for every screen (branch `frame-fit`; the tokens are in
`Theme.qml`, measured by `tests/journeys/frame_fit.py` and `stage_space.py`).

| Token | Value | Where |
|---|---|---|
| Spacing | multiples of 4 px; the usual steps 4, 8, 12, 16, 20, 24 | Every gap and inset |
| `edge` | 20 | The window's edge to a pane, a capsule, a sheet's foot |
| `gap` | 12 | Between panes, between the column (or the folded rail) and the stage, between the stage's glass and the cube |
| `capGap`, `gridGap` | 8 | The design capsule to its tabs; a line of glass (the ribbon, the options capsule) to what stands under it |
| `capY`, `capH` | 16, 44 | Every top-row capsule: the design capsule, the tabs, the modes, the tools capsule. Radius `capH / 2` |
| `capBase` | 5 | A top-row word's baseline stands this far below the capsule's centre line: the design's name, a tab, a mode and the search key share one baseline |
| `paneTop` | 72 | The top row's foot (60) plus `gap`. The panes, the view cube, the ribbon, the column, the rail and every sheet start here; nothing crosses the top row |
| `lineH` | 40 | A line of glass on the stage: the ribbon (its buttons 32), the options capsule |
| Radius | capsules `h / 2`; panes `rPane` 22; sheets `rXl` 26; cards `rLg` 18, `rMd` 12, `rSm` 9, `rXs` 6 | Nested radii are concentric: inner = outer − padding |

Rules:

1. **The top row is one height.** The modes are a one-line control like their neighbours: each mode's word, and a
   6 px dot after it when its state is worth seeing at a glance (all pass, to review, failed, a draft open,
   released). The line that was under each word (13 features, All pass, Ready, None yet) is its tooltip, with the key.
   The two-line capsule was 52 px and stood 4 px proud of the row on both sides.
2. **Equal gaps.** The tabs stand `capGap` from the design capsule; the modes stand in the middle of the room between
   the tabs (or the design capsule) and the tools capsule, so their gap is the same on both sides (at least 12 px).
3. **Two rows, then the work** (owner-fix-1). Row 1 is the top capsules. Row 2 is the ribbon, from the window's left
   gutter to its right one (`edge`), within 1 px. Under it, `gridGap` below, is one line (`Frame.underTop`): the
   conversation's column, the stage, the view cube and the pane all start on it, within 1 px, and every sheet over the
   stage starts there too. Nothing stands beside the ribbon. Without the ribbon the line is `paneTop`.
   **In the ribbon** the tools stand in one block, one width in every mode (the widest mode's natural width with up to
   24 px more at each rule), centred, so the four universal tools never move. Inside it every mode's groups are
   distributed evenly: the room a mode leaves, measured on what is drawn, is shared by all its rules, the one before
   Hide included, so the gaps are equal within a pixel and there is no empty stretch before Hide; the room before the
   first tool and after Hide is the same. A sparse mode does not scatter: a gap between its groups grows to 44 px at
   most, and then the four stay at the left end, Hide at the right, and the mode's groups stand together in the middle
   of the room between them. Captions, icons and labels stand on one centre line: an icon's middle and
   the middle of a word's capitals, within 1 px. A narrow band collapses as before (labels from the right, then More,
   then the captions); a tool is measured with the label it shows now.
4. **Under the ribbon, the stage's edges.** Every capsule that opens under the ribbon (the tool options with the
   assembly's sliders, the sketch, the history, the gizmo's modes) stands on the line under the ribbon, from the
   stage's left edge (right of the column, or of the folded rail on its edge) to `gap` left of the view cube, within
   1 px, `lineH` high (taller only when it wraps), radius `lineH / 2`. It never crosses the column or the pane.
   Without the ribbon they stand right of the dock, sized to what they show.
5. **The rail joins the conversation.** With the column open the folded rail is part of it: a 44 px strip at the
   column's left, at its head, inside the column's glass (which reaches to the gutter), a hairline between it and the
   conversation. With the conversation folded to the bar it is a floating capsule centred vertically between the line
   under the ribbon and `edge` above the window's foot, within 2 px, and the stage, the dock and the size line start
   right of it. It glides between the two in 220 ms (at once under Reduce Motion). Opened it is a pane from the line
   to the foot.
6. **Sheets start on the panes' line** (`paneTop`) and end `edge` above the window's foot; a veil (the first run's
   too) covers the top row whole, never half a capsule. Engine work named while a sheet, the Bench, the Overview or the
   palette is open stands on the top row's centre line, not over the sheet's title.

## Approved (2026-11-28)

The owner approved direction I with the recommended choices: four modes (Describe becomes the Overview, Fit a
study in Check); the drawing sheet in the dark theme is a night sheet with cyan dimensions, and a key switches it
to white paper; the dock stays vertical at the stage's left edge; stress maps use one hue (clay to cyan to white),
with a many-colour scale as a legend option; feature rows show their value and who made the feature.

## Built so far (branch `direction-i`)

| Part | State |
|---|---|
| Tokens: 11 px minimum, edge 20, pane 332, the evidence word, the motion durations | Built |
| Four modes with a line of state; Describe as the Overview; Fit as a study in Check; Document | Built. The Overview holds the brief and the revisions; decisions, open questions, files by kind and the family are not built |
| View cube and shading chip; no view buttons at the foot | Built. The chip lists the build plate, the floor grid and the dimensions; the 3D view has no other shading modes yet |
| Legend strip under the part | Built for the four analysis maps (one band per stop) and, as `LegendStrip.qml`, for the results of the later engines: a continuous scale with the peak and the value under the pointer, the stated error, the evidence and *Not told here*; a timeline for CNC and motion |
| One row grammar (`BenchRow.qml`) | Built (branch `direction-i-2`). Every row of Check, Make and Document, and of the Bench sheet, is a `BenchRow`: mark, name, number, evidence word, or the state in words. No hand-written rows remain; Fit is the engine's entry. Slice, print simulation and CNC are listed in Make |
| The pane as the Bench's chapter, the selected row opened under the list (`Bench.qml`, `BenchCard.qml`) | Built. The checks (Check) and the release gate (Make) still open as the panels they were, under the list. For an entry drawn on the part the card also has its result area (`ResultCard.qml`): a strength study's lines and convergence plot, a check's rules, a setup's operations, the bends, the joints. Not built: the mockup's Make it lighter, Add to report and Setup buttons in the card |
| The Bench as a sheet, Ctrl/⌘ B (`BenchSheet.qml`) | Built: four columns (two or one in a narrow window), filters, find, the selected row at the foot with its request. Not built: Edit the request, Pin, engine install progress in the foot |
| The tree: value and author per row, the rollback bar lighting the feature it passes, Values or Source | Built. The author is the origin of the first revision whose build log names the feature. Source is read-only and not syntax-coloured. The opened feature is the parameter panel that existed, not the mockup's card with constraints |
| Hovering a row lights its feature or region on the part | Built for the tree and for Fit (its clearance feature), and for the rules of a manufacturability check (the rule's faces). Other studies do not name a region yet, so their rows light nothing |
| The palette's ranking | Built: tiers by closeness; the modes answer to their old names |
| The conversation: Sources, the plan card, the live line, hand-edit notes, saved prompts, commands on the selection (`form/cite.py`, `TalkSources.qml`, `TalkPlan.qml`, `TalkCard.qml`) | Built (branch `di-talk-home`). Sources come from the turn's tool calls and their results' evidence classes; a number in the reply is marked only when it stands in a source's result. Figures that stand in a source's result are set in mono; rows without a number say what was given and not opened, opened earlier, or that the reply's figures are model knowledge (branch `di-talk-2`). Not built: naming a saved prompt, saved prompts on the Bench, Skip on a plan the agent did not ask about. Author marks are the tree's (built earlier); a message has none |
| Home | Built (branch `di-home-settings-2`): the composer, the numbered starts, Make it for with the agent and model chip in the composer next to Design it (`ModelChip.qml`, shared with the conversation's composer), the makers' generators as one quiet *Or make* line with More, the shelf with its count, filters, sort, families and a **Trash · n** link that opens Recently deleted, and the check state leading a card's second line (a dot and "1 check to review" or "n checks fail", from `/api/studio` `projects[].checks`, the head's current checks). No index number on a card. At rest Home draws no frame (0 frames in 2 s, `home.py`). Not as drawn: the top bar's logo stands where Lightdesk put it; all-passing designs say what they are, as the mockup's other cards do |
| Settings | Built (branch `di-home-settings-2`, then `feat-settings`, docs/plans/2026-12-04-settings-redesign.md direction A): the word *Settings* over a bare nav with its search, no title bar and no action bar. Ten pages, nine with printing off: General, Agents, Modules, Printing, Costs, Appearance, Backups, Updates & network, Privacy, About; each thing has one home (no Engines list on General, no agents on Modules, no Other apps or Advanced page). Agents and Modules open with a status strip naming what needs the person, with its button; the rail's badge counts its lines. Rows with a state share one grammar (`StateRow.qml`: dot, name and line, size in mono, a state Tag, one action, a chevron for the rest): modules, apps on this computer, slicers, mesh generators, agents, providers and connected apps. The search finds settings, modules, agents, groups and actions and opens the exact row, lit for a moment; every "Settings › X" in the app opens X (`Store.openSettings(page, anchor)`, `Store.settingsLink`, a toast's Open). A Save bar floats in only while something is unsaved. Not as drawn: the nav keeps its search field |
| The palette | Built: lit well, the design as scope, grey group names, one lit row, Saved prompts; a row's preview (a feature's value, a study's headline, a design's revision and checks, a conversation's age) in mono at the right edge; the open design's features under *In <design>*; **Tab: search everywhere** quotes the line of the message that holds the words (`GET /conversations?q=`, `form/conversations.py`) and lists settings by name, Tab again goes back. The ranking keeps its tiers. Not as drawn: no *every key* sheet behind `?` |
| The Designing screen | Uses the conversation's live line and the same words for a tool. Its layout is unchanged |
| The mode-aware dock and tool options capsule, sketch on a face | Not built: the dock is still one list, and the sketch a sheet |
| The mode-aware dock and tool options capsule | Built (branch `di-dock-sketch`). Four universal tools, a rule, then the mode's group, cross-faded in 180 ms; the capsule at the head of the stage, in one place for every tool. Check has no fixtures, X-ray or motion tools and Make no orient, plates or CAM tools: those have nothing to drive yet, so the groups hold what exists (Analyze, Centre of mass, Assembly, History; Simulate the print, Print layout, Game asset, Photo render; Views, dimensions, Frame, Photo render). Pattern selects a feature and opens its panel in the tree rather than working on the part |
| Sketch on a face | Built (`SketchOnPart.qml`; polished on `di-polish-stage-2`): face or datum plane picked, the face under the pointer lit from the kernel's outline before the click (planar faces only), the camera eased normal to it and orthographic while the sketch is open, the part a ghost drawn after its own depth pass, the profile's lines 3D lines hidden by what stands in front of them, dimensions with witness lines, a dimension line and arrows, symbols and tags seated clear of each other and of the profile (since `di-polish-3` greedily, each at the cheapest free seat round what it holds, the rings reaching further on a small profile), the capsule on one line (what the selection allows behind More), Extrude, Cut or Revolve with the kernel's preview; a revolve's outline dashed with the circles of its farthest and nearest points. Hole is Shift+H (Show all features Alt+H); A, E and T go to Check and light the dock. The opened row in the pane (constraints, 2 of 2 dimensions) is not built: the count is in the capsule. The sheet is the fallback on a software renderer |
| Results on the part from the later engines (strength, DFM, CAM, sheet flat, the drawing sheet, motion) | Not built. `integrate-2` is merged: every one of its studies, routes and documents is a row of the docked Bench and of the sheet, and opens as the same card (headline, evidence, request, file). Nothing of theirs is drawn on the part yet, and the drawing has no sheet pane |
| The three signature moments | Not built. The rollback bar lights the feature it passes (a 420 ms highlight), without the outlines of later cuts |
| Results on the part from the later engines (strength, DFM, CAM, sheet flat, the drawing sheet, motion) | Built (branch `di-results`; `Results.qml`, `ResultLayer.qml`, `ResultLabels.qml`, `LegendStrip.qml`, `ResultCard.qml`, `DrawingPane.qml`, `form/resultview.py`, `form/app/resultgeo.py`), each from the file its engine stored. Strength: one hue or many colours, peak, locks and load arrows, singular zones hatched, deformed shape, swinging modes, convergence plot. DFM: per-face status, markers, parting line, pull, a rule's faces lit, a fix previewed as a ghost and applied. CNC: toolpaths by operation, scrub and play, the stock at the end of a setup with its marks. Sheet metal: bend notes, Folded or Flat. Motion: scrub and play, traces, the gap over the cycle. The drawing: the engine's scene graph as night or paper, dimensions selectable, one bound to a parameter typed over. Not as drawn: no bloom (the hot end of the one-hue scale is emissive, which the dark room's tone curve keeps soft); the stock is the end of a setup, not a moment along it (the engine stores no other); the tool options capsule (Stress, Displacement, Safety factor) is not built, the switches are in the strip; fixtures are lock chips at the face, not drawn into it; Document does not fold the conversation by itself. Since `di-polish-stage-2`: the tolerance loop (links along the gap's direction, the gap lit, a cross in each face, the lengths; the parts stand assembled), the topology run (density as material removed, played once from the even start through the stored iterations, then scrubbed), the inverse design and print orientation fronts as a chart in the card (a point opens as the draft, or shows its numbers). Since `di-polish-3`: the loop's faces lit from their own triangles (the gap's two in the accent, the chain's in amber); a picked orientation turns the part on the stage, about its middle, onto that side (a preview; Use this writes the print setup, As designed turns it back); the topology run checked with the FEA engine, its timeline a plot of the compliance per iteration; topology and inverse design, Design entries, drawn once opened from the Bench sheet, their row and card over the tree; the lattice drawn alone inside its region with the relative density on the scale (`lattice_view`). Not as drawn: the size dimensions are hidden while the part is turned, and the flat labels of measurements on it are not turned with it; the lattice's skin is not drawn (its region box is); a very fine lattice draws its first 600,000 triangles |
| The three signature moments | *A result develops* is built for converged strength studies (the map from the peak outward over 320 ms, the legend and the error line to 520 ms, once per result, cut by input, a 160 ms cross-fade under Reduce Motion; never for a study that did not converge). *The sheet unfolds* is built in the sheet pane (the plate and the front view, the projected views swinging out from the edge they share with it, dimensions last; 480 ms, cut by input): it does not start from the 3D part's lit edges or turn the camera. The rollback bar lights the feature it passes (a 420 ms highlight), without the outlines of later cuts |
| The version compare sheet (`CompareSheet.qml`, `form/proapi.py`) | Built (branch `pro-surfaces`). One model (the newer solid, what changed lit, the older edges as ghosts), side by side with one camera, the script as a coloured line diff; dimensions old → new; volume, size and bodies of both solids and the material added and removed from `geometry_diff`; each feature added, removed, changed with why, suppressed or the same. Opened from a revision card, the Overview's revisions and a feature's menu. Not built: a removed feature drawn as its own solid (it is only the older revision's edges) |
| The feature property card (`FeatureCard.qml`, `FeatureKinds.js`) | Built for every hand kind: fields write the feature's parameters as a kernel-previewed draft with its volume change, then OK / Cancel; the picked-feature panel previews live and ends in OK. Since `pro-surfaces-2`, wired to the engine's end conditions (`more-features`): extrude and cut have the Direction 1 end condition (blind, through all, up to next, up to face, up to vertex, offset from face, mid-plane), the face or vertex picked on the stage, offset, reverse, draft, Direction 2 and a thin wall; a revolve its angle or up to face, mid-plane, the other way, reverse; sweep, loft, rib, mirror, draft, move face, thicken, boolean, split, variable fillet and datum planes their own fields. A choice rewrites the feature's call (`POST /redefine`, `form/feature_redefine.py`) and is built in the kernel before OK. While the card is open the draft panel shows no Commit / Discard of its own, and the card body has its own scrim. Not built: re-picking a fillet's edges or a draft's faces from the card, a hole's standard changed in place, a sweep's path or a loft's sections re-drawn from the card (Edit sketch is there for extrude, cut and revolve), a split or mirror plane that is a face or a datum plane changed from the card (only XY / XZ / YZ). A face picked for Up to face goes through the stage's Annotate pick, with no lit preview of the face under the pointer |
| The Bench sheet as tiles (`BenchTiles.qml`, `BenchTiles.js`) | Built: a List / Tiles switch; each chapter tiled Analysis, Manufacturing, Documents; icon, short name, one sentence, our state dot, number and evidence word, Run |
| The tree's extra rows (`TreeExtras.qml`, `TreeSketch.qml`, `TreeEye.qml`) | Built: Equations, Material, Purchased parts, Origin with XY / XZ / YZ (a plane starts a sketch), an eye per feature (view only), the sketch under its extrude, cut or revolve, and PMI from the drawing spec (`GET /pmi`). Not built: PMI views, an annotation picked on the part from its row |
| The study card's verdict and load scale (`StudyVerdict.qml`) | Built: one sentence with the stated-error bound rounded down; for linear static only, a ¼ to 4 × slider labelled "linear: exact for this model" that scales the factor, peak stress and displacement. The map and its legend stay at 1 × (said under the slider). Checked on a fixture result here; on a solved study only where the FEA engine is installed |
| The pro frame: a labelled ribbon per mode, document tabs, a project rail | Built (branch `pro-frame`; `ToolRibbon.qml`, `RibbonBtn.qml`, `ToolSet.js`, `DocTabStrip.qml`, `Frame.qml`, `ProjectRail.qml`). This revisits decision 8: the mode's tools are a slim band of glass at the head of the stage (38 px; the stage gives up 44 px of height and no width), icon and label, in captioned groups (Design: Create, Modify, Reference, Insert; Check: Inspect, Studies, Review; Make: Print, Machine, Output; Document: Sheets, Lists, Picture); the dock keeps the four universal tools. In a narrow stage the groups lose their labels from the right, then the captions go, then the last tools move into More; it never wraps. Hide folds it back into the icon dock as it was (remembered). A tool shows only when it can do something: Sweep, Loft, Rib, Mirror, Draft, Split, Move face, Plane and Axis wait for the engine to list their feature kind (`GET /studio` `feature_kinds`), and the studies, routes and documents (Strength, DFM, Fit, Stack-up, Motion, Print orient, CAM, Flat pattern, Board, Drawing, PMI, BOM, Report, Lattice) for their Bench entry; they open that entry's row in the pane. Tabs: the model, then each result drawn on the part, the drawing, the report, a version compare and a CNC job, in a capsule beside the design capsule; the modes leave the window's centre line only when the tabs need the room, and the tabs fold to the one in front and a count before the modes shrink. Close, drag to reorder, ⌘1..9 (Alt elsewhere); the modes moved to ⌃1..4. Restored per design. The rail: Home, the Bench, recent designs with their conversation counts, Trash, Settings; 44 px folded (beside the conversation's column, which gives it the room, or under the dock when the conversation is the bar; in a low window it keeps Home, the Bench and Settings), 220 px opened, remembered. The feature kinds of `more-features` are on `dev`: Sweep to Axis show, and since the window has no panel for them yet, each writes its request in the conversation for the person to finish (the agent adds it with add_feature). The stage keeps the room (`tests/journeys/stage_space.py`, the part's box projected against the free stage): the legend strips fold to one line by default (the stated error, the limits and the controls unfold; a study that did not converge says so folded), the bar is one 52 px line while nothing is written (suggestions, the agent and model and the hints on focus; no status line while nothing happens), the shading chip is a 32 px ball under the 64 px cube, and a pane folded by hand stays folded across runs. Free stage height in Check with a result: 372 → 579 px at 1440 × 900, 272 → 479 at 1280 × 800, 172 → 379 at 1100 × 700. Not built: the second slim row for tabs (they fold to a count instead), a panel in the window for the new feature kinds and a tool's own property card (`pro-surfaces`), a narrower pane (it stays 332 px) |
| Stage room | Built (branch `stage-room`). With the ribbon showing, its first group is Select, Measure, Section and Annotate as icons (never into More; no mode's group repeats them) and there is no tool dock in the stage; Hide brings the dock back with the four and the mode's tools. The stage starts 16 px right of the conversation's column, or right of the folded project rail, which now stands under the ribbon at the stage's edge. The options capsule is one 40 px line sized to what it shows (hidden bars and buttons no longer count towards its size), at the ribbon's right end when the line has room, else under its left end, and it is not shown while the tool says nothing: Analyze taken up by a map goes with the map, Check's tools are put down outside Check. The workspace frames the part by its box (`Viewport.fill` 0.86 with its dimension lines; the box alone measures 77 % of the binding side) and stands it 3 % of the free height above the middle (`Viewport.lift`; the box measures 0.3 to 1.9 % above, with perspective). Tabs carry short names with the full one in the tooltip. Counts in sentences use the sans with tabular figures (`Txt.count`); values with units stay mono. The column's composer is one line idle. A Bench card taller than the pane keeps its buttons at the pane's foot (`cardFoot`). Not changed: the height share of a wide flat part (its width binds), the 332 px pane; the ribbon's captions drop in more windows now that the four are in it |
| Ribbon fold | Built (branch `ribbon-fold`; `ToolRibbon.qml`, `Workspace.qml`). The eye no longer brings the tool dock back at the stage's left edge (the dock is gone): it folds the ribbon toward its own right end, on its row, into a capsule as wide as what it holds (Select, Measure, Section, Annotate as icons, More with every other tool of the mode by group and the starred rows, Show), its right edge on the top row's capsules'. The glass glides between the two widths in 320 ms on the drawer's easing with its right edge still; folding, the capsule's tools fade in at once where they will stand; unfolding, the band's tools come in over the last part of the glide, cut at the glass's ends. The row, the stage's head, the column, the cube and the pane do not move. Remembered. `tests/journeys/ribbon_fold.py` |
| Stage room 3 | Built (branch `stage-room-3`). The conversation column in a workspace is 320 px from the window's gutter (`Store.colWidth`, the folded rail's room included; it was 340), dragged by its edge from 280 to 520 px (never leaving the stage and the panes under 700 px), double-click for 320, remembered with the window (`colWidth`); the Home drawer keeps its own `talkWidth`. The part is framed again as the edge moves. With the column open the free stage is 20 px wider (708 × 685 at 1440 × 900, 548 × 585 at 1280 × 800, 656 × 485 at 1100 × 700) and the part's box 15 to 18 px wider at the same 77 % fill; dragged to 520 the free stage is 508 px wide and the part still fills 76 %. A front's hover label takes the nearest seat (eight round the point, then a 6 px grid) that crosses neither the front's line nor a point, on a plate of its own. The lattice on paper has its own ramp, slate `#5f7491` to datum `#06708d` to ink `#0e3550`, each stop 3.7:1 or more against the light room; graphite keeps the one-hue ramp; the strip draws the lattice's own ramp. While a stack-up is drawn the parts are the sketch's veil (`Viewport.xray`; back faces of a veil are dropped) and the loop's faces are drawn in front of the part's depth, the gap's two in front of the chain's and writing depth so no veil washes them out. Wave M: the section's cap is hatched at 45° (clay and result shaders), and an orbit let go while moving coasts (at most 240°/s, a 90 ms decay, 22° of travel at most) and stops below 4°/s (none under Reduce Motion). Not built from wave M: shading presets (Clay, Matcap, Technical), zebra, curvature and draft maps, an X-ray key, clarify selection, before/after, wider edge lines |
| Waves M and N (`waves-m-n`) | Built (branch `waves-m-n`). Shading presets on the ball under the view cube (`Store.shading`, `clay.frag` `uShade`): Studio, Clay (a matcap lit from the eye), Technical (flat paper or slate, ink edges, the hidden edges dashed 5 px through the part), X-ray (the ghost veil on every feature but the selected one, all edges through it at a third) and Silhouette (one ink, no edges); X held 250 ms is X-ray while it is down, a tap still cuts the section (`Bridge.keyHeld`). Maps zebra, curvature (mean, Gaussian, largest; one computation, switched in the window) and draft (pull ±X/±Y/±Z, threshold 0.5 to 5°) from `form/analysis.py`, from the B-rep's normals (now also sent with every map and used to shade it) and GeomLProp; zebra is drawn in the shader for the live camera with the engine's formula. Space held over a draft shows the head (`Store.peekHead`); Before / after splits against head − 1 with Compare's wipe. Edges are `WideLineGeometry` quads (`wideline.vert`), 1 render px framed, up to 1.75 (2×) or 1.6 (1×) as the part's projected size falls from 240 to 70 px (Technical 1.25 times that). Frame time on the render thread (View3D renderStats render + sync, orbiting, this Mac, ghost window; dark and light at 1440 × 900 and 1100 × 700): the presets on the storage box 1.1 to 2.8 ms mean, 5.3 ms worst; the maps on the hose adapter 1.2 to 2.1 ms mean, 3.6 ms worst; a still view draws 0 frames in 2 s in every preset and map. Edge width measured 1.00 render px framed (1.13 at 1100 × 700) and 1.74 with the part 73 px on screen. Wave N: a face or handle drag commits one revision on release when no draft was open (else it joins the draft), Shift snaps to whole steps and to parallel flat faces (`dragface.snap_levels`), a refused value shows the recipe's reason and is discarded; handles (`/drag_handles`) are drawn on the selected feature's largest round face, at the point turned about 55° from the eye. A sketch dimension drags sideways. Since built on `stage-tools` (the next row): handles on an assembly's parts, the gizmo, typed values, a dimension edited on the model, the view cube's edge and corner picks, clarify selection. Not built: a matcap library |
| Stage tools (`stage-tools`) | Built (branch `stage-tools`). Look: Silhouette is one ink on the paper (`clay.frag` uShade 4: flat, +0.3 % of paper on faces that look up, up to 50 % of paper within about 10° of edge-on (a smoothstep of 1 − |n·v| from 0.84 to 1), mixed in linear light), X-ray a cool glass (slate on paper, pale in the dark room; alpha 0.07 facing the eye to 0.57 at the outline) with visible edges at 94 to 96 % ink and hidden ones at 42 to 44 %; curvature (`form/analysis.py` `curvature_ramp`) is clay inside |k| < 0.12 of the 95th-percentile scale, a tint up to 20 % of the hue at the scale and the full hue only from twice it; draft colours only the failing area in full (a deeper signal, 236/98/74), a passing face 22 % of its side's hue at the threshold, gone 12° past it; the legends state each threshold (`ANALYSIS_VERSION` 9). Gizmo (`Gizmo.qml`, tool Move, Q; `form/stagetools.py` `place`, POST `place`): arrows, rings through the part's middle and, on a one-body design, a scale square; a drag is previewed on the stage (`Viewport.gizmoPv`) and written on release as one revision: an assembly part's `Part(move=, rotate=)` rewritten from `D · Pos(move) · Rot(rotate)` (parts attached with `attach=` get the same change; a joint's axis is left as declared), a body's `placement` feature (move, a turn and a uniform scale about the body's centre, as numbers); parts are placed at rest; a building block or a computed placement is refused with the reason. Typed values (`TypeIn.qml`) while a face, handle or gizmo drag is held: Enter sets exactly the number, out of range is refused with the range. A dimension number on the stage takes a double click (`Viewport.editDim`, POST `dim_edit`, kernel op `dim_param`): the parameter is the one that changes that extent most and the others least (a rebuild per mm parameter), its value solved by up to six secant rebuilds to 0.01 mm, or clamped at the range with a sentence. Handles on assembly parts: the feature's part from the drawn meshes, the handle placed and turned with the part. The view cube (`ViewCube.qml`) is drawn from the camera; a face's middle, an edge's band (25 % of the edge) or a corner looks from that one of the 26 directions (the house's iso, front, side and top for those four), the camera glides (`Viewport.setAzEl`). Clarify selection: faces within max(0.25 mm, 2 px) in depth, or an Alt-click, list what is under the pointer (`pickAll`). Bench speed: Enter in the sheet's find runs the first match that fits (starred first, then a label that starts with the words); a star (`Store.benchStar`, kept in this computer's settings) leads its chapter and is in the ribbon's More; an n/a row has Start (`form/benchcards.py` `starter`, none when the reason is a setting); the opened row shows an example picture and Works on / You give / You get / Needs with module sizes from the lock (`benchcards.card`). The 9 pictures are rendered by Form Studio from bundled samples at build time (`scripts/bench_examples.py --if-stale`, run by `deploy_mac.sh` and the app build; a manifest keys each to the sample's source and the renderer's version; the four map pictures are the maps computed on the samples). Not built: scale for an assembly's parts (their size comes from their features), the gizmo with joints away from rest, local (part-frame) axes, a matcap library |
| Project knowledge, wave P (`form/knowledge.py`, `Knowledge.qml`, the Overview's Knowledge page) | Built (branch `waves-p-t`). The Overview has two pages, Brief and Knowledge, and the sheet starts right of the folded project rail (`Workspace.sheetL`, since `stage-room-3`; the Bench sheet too). Knowledge says what the design is (the description Search matches) and takes a note, a decision or a question, each with its evidence: assumed, specified (with a source) or measured (only by the person, with the instrument). Decisions list the person's and the agent's, the questions answered in conversations (with the conversation) or on the page (specified: the person's word), and Form Studio's own log; open questions take an answer; files by kind; documents from four templates (requirements, PRD, FMEA, design review), the FMEA with how many rows a passing check covers; the family. The agent reads it: `knowledge` in `get_project`, the in-app agent's instructions, and the MCP tools `project_knowledge` and `search_projects`. The palette's search everywhere adds designs by what they are, features, parameters, notes, documents and files. Recently deleted with 30 days was already built (wave L). Not built: local embeddings for search (it matches words, with a few near words) |
| First run, wave T (`form/firstrun.py`, `FirstRun.qml`, `Tour.qml`) | Built (branch `waves-p-t`). Once, after the launcher: a pane of glass over Home with four steps (welcome; the agents found on this computer; 3D models or 3D printing, with a printer only for printing; three parts to try, each a real brief built in the kernel), then over the part a guided first edit (one real parameter, a new revision; a value out of range is said on the card and nothing is kept) and a tour of five places found by name (the composer, the stages, the tree, the tool dock, the palette) that waits while the agent works. Skip ends it for good; Help › Show Me Around and the palette bring it back. A data folder from before never sees it |
| The frame grid (`frame-fit`; `Theme.qml`, `TopBar.qml`, `StageTabs.qml`, `DocTabStrip.qml`, `ToolRibbon.qml`, `RibbonBtn.qml`, `SheetHost.qml`, `ActivityBar.qml`, `FirstRun.qml`, `ShortcutsSheet.qml`) | Built. See [The frame grid](#the-frame-grid). Every top-row capsule is 44 px on the 38 px centre line (the modes were 52 px, 12..64) and the design name, a tab, a mode and the search key stand on one baseline (43 px, measured at 1440, 1280 and 1100). The modes are one line, a dot for a state, the old second line in the tooltip; they stand mid-way between their neighbours (gaps 12.3 / 11.7 at 1100, 33.3 / 34.2 at 1280). The ribbon (40 px, buttons 32) is centred in its band within 1 px at every size measured, spreads its rules by up to 16 px and is one width in every mode (the widest mode's), so the four tools never move; it steps back under a window sheet. `paneTop` is 72 (was 76) and the head under the ribbon 48 (was 44), so the free stage is unchanged (708 × 685 at 1440 × 900 with the column). The folded rail stands 12 px from the column (was 8). Sheets start at `paneTop` and never cross the top row; the first run veils the whole top row; engine work named under a sheet stands on the top row; shortcut lines wrap to two lines instead of losing their end. Also: a module's or an engine's line in Settings wraps to two lines instead of losing its end; a Bench row whose name would be cut stacks its number over its evidence word (Mass & inertia in the docked pane); Home's Make it for and Or make rows start on the composer's inner edge, and the shelf follows the options 40 to 64 px below them (it was 52 to 95); About's quiet buttons stand out by their padding so their icons line up with the words above; the Bench sheet's chapters flow into columns: in four columns a chapter less than half the longest stands under the chapter that leaves the columns most even (Design under Make) only when that column still stands whole in the view: at 1440 × 900 it would push four Make rows out of view, so the four columns stay there; in two columns each chapter goes under the shorter column |
| Owner fix 1 (`owner-fix-1`; `ToolRibbon.qml`, `RibbonBtn.qml`, `ProjectRail.qml`, `Main.qml`, `Workspace.qml`, `ToolCapsule.qml`, `Gizmo.qml`, `BenchCard.qml`, `Bench.qml`, `BenchSheet.qml`, `StrengthSetup.qml`, `ContextMenu.qml`, `Home.qml`, `form/benchcards.py` `next_step`) | Built. Every Bench row's button follows the entry's `next` step (run, setup, install, settings, start, agent, release, none): Strength and Strength as printed with no study defined open the strength setup in the row's card (held faces and loaded faces picked on the part, force and direction, material, the print orientation for the printed one; saved with POST `strength_define`), a missing module offers its install with its size, a missing slice or export that step, and a row nothing can help says why in place; a refused Run is said under the row. The frame is two rows, then the work: the ribbon across the window between its gutters, and under it the column, the stage, the view cube and the pane on one line (frame grid rules 3 to 5). In the ribbon the tools stand in one centred block, one width in every mode, each mode's groups sharing the room it leaves between all the rules (measured on what is drawn); captions, icons and labels stand on the middle of a word's capitals. Every capsule under the ribbon stands on the stage's edges. The folded rail is a strip inside the conversation's column while it is open, and a capsule centred vertically while the conversation is the bar. Home: the composer leads, one quiet line of starts, the rest behind More ways to start. Measured by `every_action.py`, `frame_fit.py` and `stage_space.py` (`_layout.py`). Not built: a load or support drawn on the part while it is set up (the picks are listed in the card), the other study kinds (modal, buckling, thermal) in the setup |
| UI land (`ui-land`; `Workspace.qml`, `Shape.qml`, `Talk.qml`, `ActivityBar.qml`, `TopBar.qml`, `Store.qml`) | Built. The workspace frames the part's box at 74 to 75 % of the free stage's binding side (`Viewport.fill` 0.83; it was 0.86, 77 %), its middle 0.4 to 2.3 % of the free height above the free stage's middle (`Viewport.lift`, 3 %), measured by `stage_space.py` at 1440, 1280 and 1100, column open and folded, Design and Check; the check is now 70 to 80 %. A feature opened on the part or in the tree scrolls the pane as little as it takes to show its head and first rows (`Store.showInspector`), and again when a draft takes the pane's foot. The design strip's cards share the column's width when they would run past it (76 px at least). A map's legend over the bar stands on the bar's edges. Engine work named while a sheet covers the top row takes the modes capsule's place and the row's 44 px height. The pane steps back under the Overview. Not changed: the 332 px pane, the 320 px column |
| One solid at a time and everything editable (`form/moves.py`, `form/lumps.py`, `form/lift.py`, `form/codeops.py`, `BodyCard.qml`, `CodeOps.qml`) | Built (branch `pick-edit`). A click on the stage selects the part (or the body) under the pointer and lights it alone; a second click on it (or Tab) goes down to the feature that made the face there, then the face, then the edge; Shift adds parts. A feature row lights only the faces that feature made; a feature that only moves parts (a print layout, slid or turned a quarter) owns no faces and draws the parts it moved as outlines. The tree has a Parts (or Bodies) row with one row per solid: its eye hides it on the stage, its swatch is its colour, a click opens its card (volume, size, the features that made it, the ones that moved it, colour and material). Parts made by craft.parts keep their code names and ids when a layout moves them. A code feature's card has a section per operation (solid, boolean, fillet, chamfer, hole, pattern, shell, move) with its numbers as value rows; literals left as written and code-chosen edges say why. Not built: re-picking a code feature's edges on the stage (the card says so); a layout's outlines use the ghost shading, not a separate outline pass |
