# Design brief

How Form Studio's desktop app looks, is organised and moves, and why. The visual direction (Lightdesk: a room, panes
of glass over the 3D view, the program and the bar) is in `docs/design/DIRECTION.md`. The tokens live in
`form/app/qml/Form/Theme.qml`; the rules for writing QML are in `form/app/qml/CONTRIBUTING-UI.md`. This page is the
intent those two serve. Change it first, then the code.

## Intent

Form Studio is a creation tool. A person describes something and watches it become real, editable CAD. The interface
is a bench: quiet, exact, and always pointed at the part. It is a native desktop app and should feel like one: no web
page furniture, no decoration that carries no meaning, nothing that moves without a reason.

Three tests for any screen:

1. **One focal point.** Home's is the question and the composer. The workspace's is the part. A sheet's is its primary
   action. If two things compete, one of them is too loud.
2. **Creation first.** The words on screen follow the work: describe, design, review, make. 3D printing is one way to
   make and appears only when it is turned on, and then only where the printer matters. Not printing is the normal
   case and needs no label.
3. **Honest.** Every number says how it is known, and nothing is drawn that the engine did not compute.

## Organisation

| Screen | What it is for | Order of what is on it |
|---|---|---|
| Opening | Under a second while the engine starts | The mark drawn on its origin, the name, one status line |
| First run | Three choices, then only what was chosen is downloaded | Rail of steps, the step, the log |
| Home | Start a design; find the ones you made | One centred stage: the question and composer, concepts waiting for a pick above it, then the designs standing on the floor (one per family, arrows to page, All N designs), then conversations; the conversation history at the left |
| Workspace | One design | The part, edge to edge. Over it, as panes of glass: the top row (the design and its document tabs, the four modes, search, the Bench and Settings), the tool ribbon across the window under it, then on one line the conversation's column with the project rail (left), the stage, the view cube and the pane, the Bench's chapter for the mode (right). The size line sits bottom left and the legend strip under the part while a result is drawn on it |
| Designing | A design being made, or a conversation with none yet | The bench in the middle of the stage (the datum, then the envelope and requirements the brief states), the step being taken and the live plan; then the real part building under a turning camera, the cue and the plan in its pane; or "No design yet", why a step failed with Retry, and Continue the conversation |
| Sheets | One task that needs the whole attention | Title, body, actions with the primary one last |

**The modes** are the flow of making something, left to right: **Design** (features and parameters), **Check**
(every check and study with its evidence; Fit is a study here for a design made for printing), **Make** (the release
gate, approval and the files, and the routes to make the part) and **Document** (what can be handed on: drawings,
lists, instructions, reports). What a design is for and what is known lives in the **Overview** (the design's name,
Ctrl/⌘ I), which was the Describe stage. The engine, the CLI, MCP and the code keep the ids `brief`, `shape`, `fit`,
`prove`, `release` and `document`; the old words still find each place in the command palette.

**The Bench** is the one grammar for results: every study, route and document of a design is a row with a state
mark, a name, a number and the word that says how the number is known. The pane is the Bench's chapter for the mode;
Ctrl/⌘ B shows all four chapters on one sheet. A result is drawn on the part only while it describes the revision on
screen.

**Design families.** A design and everything that came from it (copies, saved variants, the concept that was picked)
share `lineage.root`. Home shows one card per family: the member changed last is its face, a count opens the family
under its row, the first design first. Conversations are grouped the same way by `thread`.

**Top row.** Three capsules on one centre line: the design (the mark goes Home), its revision and release state and
its document tabs; the four modes; search, the Bench and Settings. It never labels a design as "not for printing".
The printer chip (`PrinterChip.qml`) sits in the right capsule for a design made for printing. **The ribbon** under
it holds the mode's tools in captioned groups between four that never move (Select, Measure, Section, Annotate);
Hide folds it into a capsule at the right end of its own row.

**Conversations and designs.** Opening a conversation lands on its design within a second; with several, a strip
under its title lists them; with none, Designing says "No design yet". Once the person has worked on the open design
(selected a feature, changed a value, opened it themselves), an agent working elsewhere is named with Show and never
jumped to.

**The ground.** Every design stands on a neutral studio floor: matte, fading to the horizon, a faint origin cross and a
scale cue (a round length at the part's distance). The viewport's `stageMode` is `studio` by default and `plate` only
in Check and Make of a design made for printing, or on **Show build plate**: then the printer's plate, its 10 mm
grid and its outline ease in, and leave on the way back. Home, cards and Designing are always studio.

## Appearance

Two appearances, one design: the dark studio (the default) and paper (light). Settings ›
Appearance chooses Dark, Light or Match system. Every colour token is a pair, so a screen that uses only tokens is
right in both; a hard-coded colour is a bug.

| | Dark | Light |
|---|---|---|
| Bench (`plate`) | near-black `#0b0b0c` | paper `#eeece8` |
| Panels, cards, raised (`plate1…3`) | each step lighter | each step whiter |
| Inputs (`well`) | darkest | white |
| Ink (`ink…ink4`) | `#f4f3f1` to `#4d4c4a` | `#161616` to `#b3b1ac` |
| The room (`room`: top, upper wall, lit floor, foot) | `#0a0a0b`, `#131314`, `#1b1b1c`, `#0d0d0e` | `#e6e3de`, `#efede9`, `#f6f5f2`, `#e4e1dc` |
| The key light (`key`) and the pool under the part (`benchPool`) | cool blue `#cfe5ff`, `#1c242a` | white `#ffffff`, `#fdfcfa` |
| Edges and washes | white at 5 to 20 % | near-black at 5 to 26 % |
| Datum (the one accent) | electric cyan `#3ee6ff` | deep cyan `#06708d` (4.8:1 on paper) |
| Pass, review, fail (state only) | `#7bd88f`, `#f2c36b`, `#ff6f51` | `#1a7a3a`, `#a86a00`, `#c8452b` |
| The part (`clay`) | `#d8d3c8` | the same |

**Depth** comes from the surface steps and a hairline edge, not from heavy shadows. Shadows are kept for things that
float (menus, sheets, toasts, a card under the pointer) and are drawn at 30 % strength in light. Higher always means
nearer the light.

**Colour is evidence**, never decoration: datum is specified or selected, pass is measured or settled, amber is
assumed or simulated, signal is a failure, blueprint is a draft or a comparison. One accent per view.

**Other themes** come from the same tokens. Settings › Appearance › Theme can make every colour from three (a room,
a text and an accent): each derived colour is moved only as far as it takes to meet its contrast, and the ratios are
listed. High contrast is black and white with solid panes.

**Pictures** (thumbnails, photos, renders, previews, drawings) are cut to the rounded corners of the card they sit
in, concentric with its edge. **The busy mark** is the Matriz cut from its plate in a quick loop, as on the opening
screen; with reduced motion it is the finished mark, its datum breathing slowly.

## Type

Geist for words, Geist Mono for numbers and lettering, lucide for icons. The scale steps by about 1.2 from 13 px, and
nothing on any screen is smaller than 11 px:

`tCap 11 · tFine 11 · tBody 13 · tLead 15 · tH3 18 · tH2 22 · tH1 30 · tHero 44 · tCue 54 · tDisplay 68`

An evidence word (COMPUTED, SIMULATED, ASSUMED...) is always Geist Mono capitals at 11 px (`tEv`).

Hierarchy comes from weight and tone before size: a value is 620 and full ink, a label 520 and second ink, a note 420
and third ink. Large type is set tighter, small capitals wider. `tDisplay` is used once in the app, for Home's
question.

## Space

A 4 px base: `s1 4 · s2 8 · s3 12 · s4 16 · s5 20 · s6 24 · s8 32 · s10 40 · s12 48 · s16 64`. Inside a control 8;
between related rows 12; card padding 16; between groups 24; between the bands of a page 48 to 64. Radii
`6 · 9 · 12 · 18 · 26` (`rXs` to `rXl`, sheets 26), concentric when nested. Control heights `26 · 30 · 38`. Sheets come
in five widths (`480 · 640 · 840 · 1080`, and `1200` for a room of its own such as Settings); do not invent a sixth.

## Motion

Motion explains a change of place or state and then gets out of the way. Ease-out for anything arriving or answering,
ease-in-out for something already on screen that travels; no bounce, no overshoot.

| Token | ms | For |
|---|---|---|
| `press` | 110 | a control answering a press |
| `fast` | 120 | hover and colour |
| `pop` | 150 | menus, popovers, tooltips |
| `base` | 180 | sheets, toasts, a family opening |
| `screen` | 240 | one screen handing over to the next |
| `slow` | 320 | first-run and entrance moments |
| `exit` | 110 | anything leaving: always faster than it came |

Things used all day (the palette, keyboard actions, tabs switched from the keyboard) do not animate. When the system
asks for reduced motion, movement and scale are dropped and only opacity and colour change (`Theme.move`,
`Theme.shift`, `Theme.from`).

**The opening screen** is the one authored moment. The mark, the Matriz, is a datum and a machined plate, so the
app opens the way a part is made: two construction lines come in from the window's edges and meet where the datum
lands, then the plate is machined from square stock, the chamfers first and the F pocket after, and the name sets
beside it as the lockup (brand/build.py's timeline, 0.86 s, the same as the website's animated lockup). When the
engine is ready the lockup travels to the top bar and lands on the logo that stays, while the plate fades to Home
behind it. No cut, no flash, and no longer than the engine needs, so the mark is always finished.

The lockup is centred in the window, with the bar and one status line centred under it.
That line is bound to what has really happened (`Store.bootStatus`, fed by `/api/boot` and `/api/studio`): the
engine answering, the CAD kernel answering, the designs and setup being read. The bar is indeterminate; nothing
feeds it a fraction, so it never shows one. While the lockup travels the top bar holds its own logo back, so there
are never two.

## What this pass changed

1.2.0 (2026-12-05):

- The conversation stays beside the part whenever the window is 1200 px or wider; a click into the view, orbiting
  and Esc no longer fold it, and the mouse wheel scrolls it without zooming the part.
- Words in the app can be selected and copied: replies, messages, errors, finished steps, notes and results.
- A tooltip is never a target: it takes no press, also while it fades out.
- The strength setup keeps its buttons in view: picking a face no longer opens the selection panel under the pane,
  and the pane scrolls to what comes next.
- An out-of-date step says "From r03" with Rebuild, instead of a struck-through "Stale".

1.0.0 (the pass first planned as 1.2, before the versions restarted):

- Four modes (Design, Check, Make, Document) replace the five stages; the Overview holds what Describe held; the
  Bench gives every study, route and document one row grammar, and its results are drawn on the part.
- A two-row frame: the top row's three capsules, then the ribbon across the window; the conversation's column, the
  stage, the cube and the pane start on one line under it, and the project rail sits inside the column.
- The studio light is cool blue in the dark appearance (the key, the room and the pool under the part).
- Home is one centred stage: the composer in the middle, the designs standing on the floor, the history at the left.
- Geist replaces Instrument Sans; the smallest type is 11 px.
- The mark is the Matriz: a chamfered plate with the F cut out and the datum square (`#3ee6ff` on the room,
  `#06708d` on paper); the opening screen machines it.

Before that:

- Creation-first shell: no printer or purpose in the top bar; the studio floor instead of a build plate everywhere
  but Fit, Review and Make of a print; conversations open their designs, with a strip for several and "No design yet"
  for none; a new design is a 3D model unless printing is asked for.

- The opening screen was rebuilt (it was a centred mark on banded glow rings, held for 2.3 s).
- Home groups designs into families and puts designs before conversations; the sentence under the question shows only
  on a first visit.
- The stages are named for what you do in them.
- A light appearance, and the 3D bench's colours as tokens.
- Screen changes take 240 ms instead of 380.
