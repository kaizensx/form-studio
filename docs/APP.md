# The desktop app

Form Studio is a native desktop app for macOS, Windows and Linux, written in Qt Quick on PySide6. The interface and
the 3D viewport are drawn on the GPU by Qt; the CAD engine runs in the same process, with the geometry kernel in an
isolated worker. There is no browser and no web view.

## Install

Download the bundle for your system from the [latest release](https://github.com/kaizensx/form-studio/releases/latest):

| System | File | First launch |
|---|---|---|
| macOS, Apple Silicon | `FORM-macos-arm64.zip` | Unzip, then right-click **Form Studio.app** › **Open** |
| macOS, Intel | `FORM-macos-x64.zip` | The same |
| Windows 10 and 11 | `FormStudio-windows-x64-setup.exe` | Run the setup (per user, no admin); in SmartScreen choose **More info** › **Run anyway** |
| Windows, portable | `FORM-windows-x64-portable.zip` | Extract all first, then run `FORM.exe`: it needs the `_internal` folder next to it |
| Linux x64 | `FORM-linux-x64.tar.gz` | Unpack and run `FORM/FORM` |

On first start a launcher asks three things. **What do you want to make?** shows a card for each thing Form Studio
can be set up for: parametric CAD (always on), mechanical parts, mesh to CAD, photoreal renders (Blender), CAD exchange
(FreeCAD and OpenSCAD) and, last and optional, 3D printing (one slicer). Each card names what it installs, and the total
download updates as you tick. **Your agent** picks who designs with you: an agent app, a model API key or a local model.
**Set up** then installs only what you chose, one item after another, with every command in the log; it pauses only
when you have to sign in or download something yourself, and carries on once that is done. An item that cannot be
installed never pauses it: the run finishes, and a card under it names each item that did not install, with why,
**Retry**, **Skip**, its download page or the command to run by hand, and **Retry all**. Nothing is downloaded before
that step. Change any of it later in Settings › General › Set up for.

### It does not open

Every start writes a short startup log: what was loaded, the graphics mode chosen, how long each step took, and the
full error when something fails. The last five starts are kept.

| System | Startup log |
|---|---|
| Windows | `%LOCALAPPDATA%\Form Studio\logs` |
| macOS | `~/Library/Logs/Form Studio` |
| Linux | `~/.local/state/form-studio/logs` |

When a start fails, Form Studio says so in a system dialog with the log's location. To look without opening the app,
run `FORM.exe --diagnose` (in CMD, `start /wait FORM.exe --diagnose`): it prints the versions, the graphics backends
the system offers and where the log is. Attach the log when you [report it](https://github.com/kaizensx/form-studio/issues).

- **Extract the whole zip first.** `FORM.exe` needs the `_internal` folder beside it; started from inside the zip,
  it cannot find it.
- **SmartScreen:** choose **More info**, then **Run anyway**.
- **No window, a virtual machine or Remote Desktop:** a window that does not draw on the GPU is started again once in
  safe graphics, and that choice is kept. Ask for it with `FORM.exe --safe-graphics` (the 3D view becomes sheets);
  `--gpu-graphics` tries the GPU again.
- **A second click** while it starts brings the running window to the front; it does not start another copy.

### From Python

```bash
curl -LsSf https://raw.githubusercontent.com/kaizensx/form-studio/main/install.sh | sh    # macOS and Linux
form app
```

The script installs its package installer if it is missing (after asking), then Form Studio with its own
Python 3.12, then runs `form setup`. On Windows, or to manage the install yourself:

```bash
uv tool install --python 3.12 "form-studio[all] @ git+https://github.com/kaizensx/form-studio"
```

## The window

| Area | What it holds |
|---|---|
| **Top** (the first row) | Three capsules over the view, all 44 px on one centre line. Left: the design, its revision and release state (the mark goes Home; the arrow opens the menu), then its document tabs: the model, each result opened on the part, the drawing, the results report, a version compare and a CNC job, closed, dragged into order and switched with ⌘1 to ⌘9 (Alt elsewhere). Centre: the four modes, Design, Check, Make and Document, one word each, with a small dot when the mode's state is worth a glance (the line of state is its tooltip). Right: search (Ctrl/⌘ K), the Bench (Ctrl/⌘ B) and Settings. The design's name opens the Overview (Ctrl/⌘ I). Work that takes longer than 300 ms is named beside them with progress |
| **Tool ribbon** (the second row) | Across the window between its gutters. Select (V), Measure (M), Section (X) and Annotate (N) at its left end, Hide at its right, and between them the mode's tools with their icons and names in captioned groups: Create, Modify, Reference and Insert in Design; Inspect, Studies and Review in Check; Print, Machine and Output in Make; Sheets, Lists and Picture in Document. The groups share the room evenly and stand together in the middle of a sparse mode; the four tools never move. A study, route or document in the ribbon opens its row of the Bench; a tool that cannot work now says why when it is clicked. In a narrow window the ribbon gives up labels, then captions, then puts the last tools under More. Hide (the eye at its right end) folds it in one glide into a small capsule at the right end of its own row: the four tools, More with every tool of the mode, and Show; nothing under it moves, and the choice is remembered per window. Keys are in the tooltips and answer in their mode only |
| **Viewport** (the whole window) | The kernel's geometry, one mesh per feature, with its dimensions, in a pool of light on a studio floor with an origin cross and a scale cue. The printer's build plate appears only in Check and Make of a design made for printing, or from the shading chip in Design and Document |
| **Under the ribbon** | One line where the conversation's column, the stage, the view cube and the pane all start. The options of the active tool (Measure, Section, Analyze, Assembly with its sliders, Annotate), the sketch's capsule, the history and the gizmo's modes stand on it, from the stage's left edge to the view cube, one line high |
| **Project rail** (left) | Home, the Bench, the designs you worked on last with how many conversations each has, Trash and Settings. With the conversation open it is a slim strip at the left of the conversation's column, inside the same glass; with the conversation folded it is a floating capsule in the middle of the left edge. Opened, it is a 220 px pane with the names |
| **Sketch on the part** | Sketch, Extrude, Cut or Revolve, then a click on a flat face (or XY, XZ, YZ in the capsule): the camera turns to look straight at the plane and the profile is drawn on it in the 3D view, the face tinted. Line (L), Arc (A), Circle (C), Rectangle (R), Dimension (D), Select (V). Clicks snap to points, midpoints of lines, the face's corners, the origin and a 1 mm grid (0.5 mm zoomed in). Constraints are small symbols beside what they hold; a dimension is a value you click and type in place. Select one or two things and the capsule offers what can be said about them: horizontal, vertical, parallel, perpendicular, equal, tangent, coincident, midpoint, on, symmetric, fix, and angle or distance dimensions. The capsule counts the degrees of freedom left (computed by the solver). At the foot: Extrude, Cut or Revolve with a depth; a dashed outline shows where it ends, and for a design that is open the kernel builds a preview on the part with its change in volume (computed). Enter builds it as one feature of the code; Esc ends the line, then the selection; Cancel leaves. Alt-drag turns the view. Where there is no 3D view (a software renderer) the sketch opens as the sheet it was |
| **Size** (bottom left) | Width × depth × height and volume of what is on screen |
| **View cube and shading chip** (top right of the stage) | A face of the cube is a view: top, front, side; its rim is Iso and a double click looks from under. The chip under it switches the build plate of a design made for printing, the floor's 10 mm grid and the overall dimensions |
| **Legend strip** (under the part) | While a map or a result is shown on the part: its scale with the unit, how the result is known (for a simulation, the stated error) and what it does not tell. For a CNC setup or a motion study it is a timeline: drag to scrub, the round button plays |
| **Pane** (right) | The panel of the mode you are in. In Design it is the features in build order as a numbered listing; click a line for its parameters. While a design builds, the line being built is lit and the built ones are ticked |
| **Pipeline** (the foot of the pane) | One line: a dot for each step (Parameters, Solid, Exports, Checks, Slice, Release), the revision and what its checks found, and Auto. A step is current only when it describes the revision on screen. A 3D model, or a design that is not sliced, has no Slice step |
| **Conversation** (left) | A glass column on the left, beside the part whenever the window is 1200 px or wider (also before anything was said): the conversation picker, New and Fold at its head, the messages, the agent's steps, its plan as a card (approved or edited on the card when it asks), the views it looked at and attachments, and the prompt at its foot. A reply that rests on tool results ends in **Sources**: one numbered row per tool call with how it is known (SIMULATED, COMPUTED, SPECIFIED, OPENED, MEASURED, ASSUMED), read from the tool log, and a number in the reply carries a row's index when it stands in that row's result. While the agent works a line says what it is doing, the tool and the step. What you change by hand between replies is one note ("By hand since the last reply"), and the agent reads it with your next message. The bookmark on a message of yours saves it as a command for the palette. With something picked on the part the prompt starts with it ("On 2 edges") and the message goes with its numbers. Drag its edge to resize it (300 to 480 px, remembered); the mouse wheel scrolls it without zooming the part. A click into the 3D view, orbiting or Esc leave it open: Ctrl/⌘ J, the button at the left of the top row or Fold in its header open and close it. Closed, or in a narrower window, it is one bar under the part: what the agent is doing, numbered suggestions (keys 1 to 4) and the prompt, one line while a build plays; taking up the prompt brings it back. Replies, your messages, errors and finished steps can be selected and copied (right click: Copy, Select all), and a web address is a link. Paste a link to attach the file it points at |
| **Stage** | What the column and the pane leave. The part, its dimension lines, the build's title and the print simulation are framed in it, and the camera returns the part to its middle when a column folds, opens or is resized. **Focus** (Ctrl/⌘ .) steps both side columns away; the tab on the pane's edge folds the pane alone. In a window under 1200 px, opening the conversation folds the panes to one button |

While a design builds, a pane in the lower part of the stage shows the feature being made in large type, its number, a
track with one segment per step and the features before and after. Before the kernel builds, while the agent works,
the middle of the stage shows the datum, the envelope and requirements the brief states, the step being taken and a
live plan that ticks each step; a failed step says why and offers Retry. While something is picked, a capsule at the
foot of the stage names it and what holds it (design, part, feature, face); Alt+Up selects the level above. The caret in every text field is a thin lit line
of the accent. Shadows, glows, glass and the room are dithered, so no gradient shows bands.

### The four modes

| Mode | What you do there |
|---|---|
| **Design** | Features in build order and their parameters. Select a feature on the model or in the list and change it; dragging a slider rebuilds the part in place while you drag, and the draft shows its computed impact before you commit |
| **Check** | Every check with its evidence, print orientation, the plates, and the slice: time, filament, layers, Watch it print. A 3D model shows the checks that apply to it and says which do not. **Fit** is a study here, for a design made for 3D printing: a row with its modelled yield that opens the fit model for each interface (a section, the clearance, the chance of fitting and how to raise it) |
| **Make** | The release gate, approval (over failed checks only with a reason for each, on the record), the released files with their hashes, and the revision history. With 3D printing on, a 3D model is marked for printing here in one click |
| **Document** | What can be handed on: the parts list, assembly notes and instructions, the print report, the measurement plan, the four-view sheet, the photo render, the turntable and the share card, each the engine's own entry with its state. The drawing, the robot files and the board's fab files are rows here too |

**The Overview** (click the design's name, or Ctrl/⌘ I) is a sheet over the stage: what the part is for and its
purpose (for 3D printing, or just a 3D model and how it will be made), the dimensions you measured with their
provenance, reference photos and imported parts, and the revisions with who made each. It was the Describe stage.

**The Bench.** The pane on the right is the Bench's chapter for the mode you are in: the tree in Design, the
studies in Check, the routes in Make, the documents in Document. Every row reads the same way: a state mark, the
name, the number, and the word that says how the number is known (COMPUTED, SIMULATED, MODELLED…). A row with no
number says its state in words in the number's place: *not run*, *describes r02* (stale, in amber), *cannot run yet*
(dimmed), *not requested*. Click a row and it opens under the list: what it found, what you get, what it needs, the
exact request Run makes (the same call the CLI and MCP make) and the buttons. The list stays as the way out. The row
that is the mode's own subject opens as that mode's panel: the checks in Check, the release gate in Make. A current
map also goes onto the part.

**Ctrl/⌘ B** (or the button in the top right) opens the Bench as a sheet over the stage: all four chapters as
columns, every entry with its state and one line of what it is, filters (All, Current, Stale, Not run, Needs
something), a find field (`/`), and the selected row at the foot with its request, Run and *Open in Check*. Esc
clears the find, then closes it.

The engine decides every state from keys: an entry is current only when a result exists for the head revision's
inputs, and a stale one names the revision it describes. The agent runs the same entries with `list_studies`,
`run_study` and `get_study`, and the terminal with `form study list|run|show <project> [id]`. The command palette
finds every entry. Studies only the agent can do (the design critique) ask the agent; the release is only ever yours.

**The tree** (Design) lists the features in build order. Each line shows the values the feature is made of and a
mark for who made it (you, or the agent; the tip names the revision). Its gutter carries the rollback bar: drag it
up and the part steps back to how it stood after that feature, from the kernel's checkpoints; the feature the bar
passes lights once on the part; nothing is saved. A selected feature opens under the tree with its parameters.
**Values | Source** at the head of the tree switches what is under it: *Source* shows the design's code with the
open feature's lines lit.

Ctrl/⌘ 1 to 4 go to Design, Check, Make and Document. The CLI, MCP and `--stage` keep the engine's ids (`shape`,
`prove`, `release`, `document`; `brief` opens the Overview and `fit` the Fit study), and the names the places had
before (Describe, Review, Brief, Shape, Prove, Release) still find them in the command palette.

| Key | Does |
|---|---|
| Ctrl/⌘ K | Search and commands: every action and every design |
| Ctrl/⌘ B | The Bench: every study, route and document on one sheet |
| Ctrl/⌘ N | New design: Home, with the composer ready |
| Ctrl/⌘ Shift O | New conversation |
| Ctrl/⌘ J | Show or hide the conversation |
| Ctrl/⌘ . | Focus: the part alone, both side columns away |
| Ctrl/⌘ [ | Back to all designs |
| Ctrl/⌘ Shift H | All designs (Home) |
| Ctrl/⌘ , | Settings |
| Ctrl/⌘ 1 to 4 | Design, Check, Make, Document |
| Ctrl/⌘ I | The Overview of the design |
| Ctrl/⌘ Return | Commit the draft |
| ? | All keys |

## Home

Home is where a design starts and where the work you already did waits, one centred stage in the window's room.

- **The question and the composer.** "What do you want to make?" over one pane that takes words, a photo, a sketch,
  a part or a drawing, or a link (or a file dropped anywhere on Home: photos, parts, meshes, scans, drawings, zips,
  links). Under it, the numbered ways to start (Start blank, Replace a broken part, and More ways to start), **Make
  it for** (Anything; My printer, only when 3D printing is on; Game asset, Beta) and the makers' generators (a name
  tag, a lithophane, a jar...), each of which makes a real, editable design.
- **Concepts waiting for a pick.** When the agent proposed several concepts and none is picked yet, the group is
  offered above the question, also while a conversation is open.
- **Your designs.** Each design family (a design with its copies, variants and picked concepts, which share
  `lineage.root`) stands assembled on the stage's floor in its own pool of light. With more than fit, arrows at the
  ends page through them, and **All N designs** opens the whole shelf, filtered by All, In progress and Released,
  with Import and Trash. Then your recent conversations.
- **The conversation history** at the left: opened, a pane the height of the window with search and every
  conversation by when it last changed (Today, This week, Earlier), each with the part it made; folded, the rail's
  capsule with a new conversation, the latest ones and Trash and Settings. It starts folded and remembers when you
  open it. Home centres in the room to the right of the opened history. Hovering a conversation shows its design.
- **Opening a design** lands on the conversation's chosen design at its head revision, never an earlier attempt.

Nothing on Home is pre-made: no gallery, no example projects. Every design starts from what you describe.

## Results on the part

Select a current row in Check, Make or Document and its result is drawn on the design. Nothing is drawn for a row
that never ran, failed or describes an older revision: the opened row says so.

| Row | On the part | In the strip and the opened row |
|---|---|---|
| Strength | The stress field, the peak with its number, a lock on each held face, an arrow for each load, singular zones hatched and marked *left out* | The scale to the peak; One hue or Many colours; As built or Deformed × N; a modal study's shapes with Swing. The row: every result line with how it is known, the convergence plot, a switch between the design's studies |
| A manufacturability check | Pass, warn and fail per face, a marker at each finding, the parting line and the pull | The row lists the rules: the pointer on one lights its faces. *Preview the fix* builds the fix without saving and draws it as a ghost, with Before, After, Apply fix and Cancel |
| CNC, 3-axis | Toolpaths by operation up to the second shown, the tool's tip, and at the end of the setup the simulated stock with gouge and leftover marks | The timeline, one span per operation; the row lists the operations (click one to go to its end) |
| Flat pattern, DXF | Bend lines (cyan up, amber down) with angle and radius; Folded or Flat | The bends with their K-factor and its source |
| Motion | The mechanism at the moment shown, traced paths, the smallest gap | The gap over the cycle with the tolerance and the first contact; the joints' values at that moment |
| Drawing | The sheet takes the stage | Night or paper (P), zoom with the wheel, pan by dragging, 0 fits. Click a dimension to select it; Enter or a double-click types over one that is bound to a parameter |

A result that develops on the part the first time it is shown is a converged study; one that did not converge is
drawn with its reason and no stated error.

In the viewport:

| Key | Does |
|---|---|
| V | Select: click a feature, drag to orbit |
| M | Measure distances, faces and diameters |
| X | Section cut on or off |
| N | Annotate: pick, paint or lasso, keep, ask the agent |
| A | Analyze: thickness, overhang and other maps |
| E | Assembly views and joints |
| T | History: the revision timeline |
| F | Frame the selected feature, or the whole part |
| 1 to 5 | Iso, front, side, top and underside views |
| . | Reset the view |
| H / Shift H | Hide the selected feature / show all |
| Esc | Leave the tool or clear the selection |

Drag to orbit, right-drag or Shift-drag to pan, scroll or pinch to zoom. Right-click a feature for quick actions.

**Drag a face to change it.** ⌘-drag (Ctrl-drag on Windows and Linux) on a face: Form Studio finds the parameter that
moves that face (it rebuilds the design once per parameter and measures how far the face travels along its normal, and
how much else changes) and the drag sets it. A readout beside the pointer names the parameter, from and to, how many
millimetres the face moves per unit and the draft's volume change; the part rebuilds as you pull. Releasing keeps the
change as a draft: commit or discard it like any other. Pull the top of a box and its height changes, its side and
its width does, a helmet's brow and the brow handle moves.

While measuring or annotating: D distance, G face, O diameter, R edge, P point, B brush, L lasso, [ and ] brush size,
Shift-click adds to the selection, Alt-drag orbits while painting.

In the conversation: Return sends, Shift Return adds a line, Up brings back your last message.

## Settings

Settings (Ctrl/⌘ ,) edits `studio.toml` for you, with a backup of the file. Each thing has one home. The rail on the
left lists ten pages (nine while 3D printing is off): General, Agents, Modules, Printing, Costs, Appearance, Backups,
Updates & network, Privacy and About. Agents and Modules open with a status strip that names what needs you, each
line with the one button that deals with it (Install, Sign in, Repair, Add to all); the number beside the page's name
on the rail is the number of lines in its strip.

Everything that has a state reads the same way: a dot, its name and one line of what it is, its size, where it
stands as a tag (Installed, Not installed, Installing 40%, Did not install, Update available, Your copy, Switched off,
Sign in needed, Needs a key, Ready), the one thing to do now, and a chevron for the rest ("Use in Form Studio", the
path, which copy runs, Remove…, How to remove). Install starts on the first press; its log opens directly under that
row, and the page stays where it was. Remove says how much it frees and that your designs stay. A program you
installed yourself says so, and Form Studio never removes it.

The search box finds settings, modules, agents, groups and actions ("back up now", "proxy", "board"); a result names
its page and group, and opening it shows that page scrolled to the row, lit for a moment. Return opens the first
result. Every hint in the app that names a place in Settings ("… in Settings › Agents › Spending cap per message")
opens that row: a toast that names one has an **Open** button. Numbers are checked as you type, every value can be
reset to its default, and changes apply at once where they say so: choosing the default printer updates the printer
chip, the plate and the open design's checks without a restart.

**Toasts** sit at the bottom right. Each shows the time it has left and waits while hovered or focused; older ones stack behind the newest. They are announced to screen readers, F6 takes the keyboard to the newest, and Esc dismisses it.

![Settings › General](images/settings-general.webp)

| Page | Holds |
|---|---|
| General | **Set up for**: the same cards as the launcher. Turning one on installs only what it needs; turning one off hides it, its modules stay installed, and **Manage** shows them on Modules. **Designing**: automatic refinement after a build (off by default; **Refine** in the workspace proposes changes to pick from), what refinement and timing learned. **Your designs**: the project folder, the supplier catalogue, which programs "Open in CAD" and "Open in viewer" use |
| Agents | Chat on or off and the agent, model and effort for new conversations. Every agent in one list: agent apps on this computer (Install, here, with its log; Sign in; Test), provider APIs (Add key, stored privately and never shown again), providers you added by address, local models. **Connected apps**: Form Studio's tools inside Cursor, Claude Desktop, VS Code, Google Antigravity, Windsurf and the agent CLIs (Add, Repair, Disconnect), and the MCP command for any other app. **What agents may do**: web lookups, a spending cap per message, how long an agent waits for your answers, how long a silent agent may think before it is stopped (20 minutes; 0 never), opening Form Studio when an outside agent starts working |
| Modules | **What you need** for what you make, with sizes, times and one **Set up everything I need**, and the health check with Repair. A filter (All, Installed, Updates, Needs attention) and a name filter. **Modules**, **Mesh generators** (TRELLIS.2 on this computer; Meshy and Tripo on your own key, added on their row), **Apps on this computer** (Blender, OpenSCAD, FreeCAD: where each is, which copy runs, whether Form Studio uses it) and **Slicers** (with 3D printing on). At the foot, **Remove everything Form Studio installed**: it names what goes and how much space it frees, keeps your designs, settings and your own programs, and shows its progress in the log |
| Printing | The default printer, filament and process, from every printer set up in your slicers; the slicer, and whether designs made for printing are sliced; the keep-out margin and the gap between parts on a plate; which program "Open in slicer" uses; and the printer name, bed size and slice time limit used while no printer is chosen. Shown only when 3D printing is on |
| Costs | The rates the cost models use: published (with source and date), yours per shop, or an assumed process parameter |
| Appearance | Dark, Light or Match system, applied at once; the Theme (Standard, Three colours or High contrast); Reduce motion; instruments and sound |
| Backups | The last backup and Back up now; on a schedule (hourly, daily, weekly) to a folder you choose, how many to keep, with or without conversations and built outputs; optionally a Git repository you created, pushed with your own sign-in; the backups in the folder with Verify and Restore; Recently deleted, 30 days, with Put back |
| Updates & network | The daily check for a newer Form Studio first, then this version: **Restart to update** installs it (a copy installed with the Windows setup runs the new setup silently, a portable copy is replaced in place; a failed update puts the old version back and says why), Roll back, and the Form Studio Live line. Module updates, allowed only when the compatibility list says they work. Security advisories, looked up only when you ask. Offline bundles. The network: proxy, hosts to reach directly, a company CA certificate, and a test |
| Privacy | The anonymous daily count (version, OS, processor family, started cleanly; no id), with its switch. Usage statistics, off until you choose Share: the switch, **See what is sent** (the exact JSON of the next daily summary), the statistics service's address, **Delete my data**. Recent problems with Report a problem, the community tuning pack and its switch, and the local log with Clear ([PRIVACY.md](PRIVACY.md)) |
| About | The version, this computer as measured (system, memory, GPU, free room, what was found), the settings file with Copy path, Sponsor, and Licences |

Older links keep working: a page id an earlier Form Studio used (`apps`, `engines`, `advanced`, `agents`) opens the
page that now holds what it meant.

![Settings › Agents](images/settings-agents.webp)

![Settings › Modules: the status strip, the plan, the filter and the rows](images/settings-modules.webp)

![Settings › Printing: the default printer from your slicers, and how designs are sliced](images/settings-printing.webp)

## Rules the app keeps

- It never starts a print and never uploads a design.
- A slice is labelled **simulated**, a fit yield **modelled**, a strength figure a **model** with its assumptions.
- Only a person approves a release, with a deliberate action in the Make mode.
- The app, the CLI and the MCP server can work on the same project folder at the same time.

## Build from source

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv -e ".[all]" pyinstaller
.venv/bin/python -m form.app                          # run from source
.venv/bin/pyinstaller packaging/form.spec --noconfirm # build the bundle into dist/
```

The bundle is about 800 MB unpacked, because it carries the CAD kernel and Qt. Notes for working on the
interface: [form/app/qml/CONTRIBUTING-UI.md](../form/app/qml/CONTRIBUTING-UI.md).
