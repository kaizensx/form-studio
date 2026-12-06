# Working on FORM's native interface

The app is Qt Quick (QML) on PySide6. No web view. Everything is in `form/app/qml/Form/`.

## Run and check

**No test window is ever seen on a developer's desktop.** People work at the Mac while agents test. On a Mac,
`--shot`, `--check`, `--tree` and `--uitest` draw the window invisibly by default (`form/app/macghost.py`): the real
app on the real GPU, in a background-only process (no Dock icon, not in Cmd-Tab, never the front app), its window at
alpha 0, ignoring the mouse, out of Mission Control, never made key, raised or activated. `ui.shot` and `--shot`
grab the real app. `FORM_WINDOW_SHOW=1` shows the window, for a person who asks to watch.

```bash
FORM_DATA=$PWD/.dev/data-x FORM_CONFIG=/nonexistent .venv/bin/python -m form.app --check                       # load, print QML warnings
FORM_DATA=... .venv/bin/python -m form.app --shot out.png --project hallway-phone-dock --stage fit --wait 4500  # screenshot of a stage
FORM_DATA=... .venv/bin/python -m form.app --shot out.png --project ID --eval 'Store.openSheet("alternatives")' # run JS first
uv run --no-project --with pyobjc-framework-Quartz --with pyobjc-framework-Cocoa --with pillow \
    python scripts/check_invisible.py home bracket_by_hand stage_space      # prove from outside nothing was seen
```

`--shot` prints every QML warning. A screen is done when it prints `ok: 0 warning(s)` and the screenshot looks right.
`--size 1440x1200` gives a taller window so a long panel is visible. Run `scripts/check_invisible.py` after changing
`macghost.py`, `_ghost` in `main.py` or the focus code in `uitest.py`: it watches the front app, the window list and
screen captures while journeys run, and fails when the journey's process came to the front, showed a window with
alpha above 0, or was not background-only.

On Windows the app refuses these modes unless `FORM_UI_HOST=1` (set by CI runners only). Anywhere with Docker, the
journeys also run in a Linux container with a virtual screen and Mesa's software OpenGL (Colima on a Mac):

```bash
scripts/ui_headless.sh home stage_space                 # journeys by name, one container
scripts/ui_headless.sh -j 2 home stage_space bench      # two containers at once (a log each in .dev/ui-headless/runs/)
scripts/ui_headless.sh --shots stage_space              # then list its screenshots (.dev/ui-headless/shots/<test>/)
scripts/ui_headless.sh -e FORM_SPACE_REPORT=1 stage_space   # an environment variable for the journeys
SRC=/path/to/worktree scripts/ui_headless.sh home       # another checkout (an agent's worktree)
```

The image is built once per `scripts/headless/Dockerfile` and `requirements.lock` and reused; uv's downloads stay in
the Docker volume `form-studio-uv-cache`. A journey's app peaks near 2.5 GB, so `-j` is capped at the Docker VM's
memory over 3 GB. Frames there are drawn in software (about 110 ms at 1440 x 900) and the window is the active one:
journeys wait on conditions, a time limit follows the machine (`ui.slow`), and an idle check (no redraws at rest)
is never relaxed for it.

## Interaction tests: press the buttons

A screenshot does not show that a button works. `tests/journeys/*.py` drive the real window with synthetic mouse and
key events (`form/app/uitest.py`) and assert outcomes in the engine. Each journey runs in its own process with its own
data folder, window settings and a stand-in agent CLI; no model, no network, no native dialog, nothing opened outside.

```bash
FORM_UI_TESTS=1 .venv/bin/python -m unittest tests.test_ui_journeys            # all journeys (invisible on a Mac)
FORM_UI_SHOTS=.dev/uitest FORM_UI_TESTS=1 .venv/bin/python -m unittest tests.test_ui_journeys.Journeys.test_design   # one, keep its screenshots
FORM_DATA=/tmp/x FORM_CONFIG=/nonexistent .venv/bin/python -m form.app --uitest tests/journeys/tools.py::journey_measure
```

```python
def run(ui):                                   # or several functions named journey_…, run in file order
    ui.click("stage-fit")                      # by objectName; ui.click_text("Commit as r02") by what it reads
    ui.fill("fitHi", "0.5", enter=True)        # click a field, replace its text, press Return
    ui.key("Ctrl+K"); ui.type("measure"); ui.key("Return")
    ui.drag(beam, (40, 0)); ui.wheel("viewport", 240); ui.right_click("viewport")
    ui.wait_until(lambda: ui.store.get("measuring") is True, 3, "measuring")      # conditions, never sleeps
    ui.eq(ui.api("/projects/" + pid)["project"]["head"], 2)                       # the engine, not the screen
    ui.shot("fit-window")
```

- A control a journey presses needs an `objectName` (or a text that is unique where it is looked for with `within=`).
  `tests/test_qa.py` fails when a journey names one the QML no longer has.
- Open native dialogs with `Store.ask(dlg)`, never `dlg.open()`: under test the dialog is answered with a path in the
  test's folder (`ui.saved("name.step")`, `ui.pick_file(path)`), and its own `onAccepted` runs as usual.
- `Bridge.reveal / openLink / openDataFolder` are recorded under test (`ui.outside`) instead of opening Finder or a browser.
- A journey fails on any QML warning. `FORM_UITEST_WATCHDOG=120` prints every thread's stack if the event loop blocks.
- A new shortcut goes in `ShortcutsSheet.qml`; `tests/journeys/shell.py` presses every key the sheet lists.

Ghost mode drives the window with synthetic events and gives it Qt's focus without the system's
(`ghost_focus` in `main.py`), so shortcuts fire while the person at the desk keeps the keyboard.

## Rules

- **QML's JavaScript is ES2016.** No `async/await`, no object spread (`{...a}`; use `Object.assign`). Promises, arrow functions,
  template strings, `?.` and `??` work.
- **`font.pixelSize` must be a whole number.**
- **Engine data is compared with null loosely.** The bridge hands each reply to QML as a QVariant, and a Python `None`
  arrives as `undefined`, so `x === null` on an engine value is never true and an unknown reads as a value. Write
  `x == null` / `x != null` (null or undefined). `tests/test_qa.py` keeps the interface free of strict null tests.
- **Words people keep are selectable.** A reply, a message, a log, a result or a note is a `Prose` (or `Md`), whose
  words can be selected and copied and whose links open; `Txt` stays for labels, buttons and numbers. A command a
  person runs by hand is a `CommandBox`.
- **A tooltip is never a target.** `Tip` takes no press, also while it fades: it stands over the control above the one
  it explains. Never put something to click inside a `Tip`; a control that must answer a click is a `Pop`.
- **Never mutate Store objects in place.** Replace them (`Store.x = Object.assign({}, Store.x, {...})`), or bindings do not update.
- **Never hard-code a colour, font or radius.** Use `Theme`. Colour means evidence: `Theme.pass` settled/measured, `Theme.datum`
  specified/selected, `Theme.amber` assumed/simulated/review, `Theme.signal` fail, `Theme.blueprint` draft/compare. One accent per view.
- **Honesty labels stay.** Every number shows how it is known (`Tag` with `measured | specified | assumed | photo | simulated |
  physical | calibrated | computed`). A slice is "simulated". A fit yield is "modelled". Do not soften or drop these words.
- Panels are a `Column { width: parent ? parent.width : 0 }` of `Sec` groups; the inspector is 360 px wide inside its padding.
- Numbers use `Txt { mono: true }`. Text wraps by default; add `wrapMode: Text.NoWrap; elide: Text.ElideRight` for single lines.
- Inside `Repeater` delegates declare `required property var modelData` (and `required property int index` if used).
- Animate only `opacity`, `scale`, `x`/`y`, colour, and only with the motion tokens below. Nothing that is used all day
  animates (the palette, keyboard actions, tab switches made from the keyboard).
- Every interactive element has hover, pressed, keyboard-focus (`FocusRing`) and disabled states. Use the shared controls
  and you get them; a hand-made `Rectangle` + `MouseArea` owes all four (`Theme.washHover / washPress / washOn`).
- New components must be added to `qmldir` if `Main.qml` uses them (files inside `Form/` see each other without it).
- **A click never builds a screen in one frame.** Home and the workspace load `asynchronous` (built in frame-sized
  slices by `form/app/incubate.py`); a panel or sheet that is closed most of the time is a `Loader` made the first time
  it opens, then kept. `tests/journeys/nav_speed.py` measures Back and opening a design (the click, the longest frame
  gap) and writes `nav-speed.txt` beside its screenshots. `tests/journeys/smooth_slides.py` times every frame of Back and of
  the panes that slide (first frame, p95, worst) and holds what moves: a pane leaving a screen fades where it stands
  (Main.qml `Store.leavingWork`), it never reshapes or chases its own width, and the next screen arrives in place.
  Do the dear work of a transition (letting go of a transcript, rebuilding lists) after it, not on the press. In a
  journey, `Store.screen === "work"` means the workspace is being built: wait for `Store.viewer` (as `open_project` in
  `tests/journeys/_lib.py` does) before checking it.

## Design tokens (`Theme.qml`)

The intent behind them is in `docs/DESIGN.md`. Every colour is a pair (dark, light): `Theme.dark` says which is
showing, and `FORM_APPEARANCE=light` (or `dark`) forces one for a run, for screenshots and journeys in both. Look at
every screen you change in both.

The look (Settings › Appearance › Theme, `ThemeLook.qml`) is `Theme.look`: `standard` is the values written in
`Theme.qml`; `seeds` derives every surface, ink and accent from three colours (`seedSurface`, `seedInk`,
`seedAccent`) with their contrasts checked, and `contrast` is the high-contrast set (`ThemeSeeds.js`). A colour token
reads `_c.<name> || (its own pair)`: a new colour token that a look must change gets an entry in `ThemeSeeds.js`;
one derived from another token (`agent: blueprint`) follows it on its own.

| Group | Tokens |
|---|---|
| The room and its panes | `frame` (the window and the 3D view's ground) · `edge 20` · `gap 12` · `rPane`/`rPanel 22` · `panelEdge`. Anything that floats is `Glass { source: Store.backdrop }` (`flat: true` inside something that scrolls); it uses `glass`, `glassTint`, `glassEdge`, and `glassSolid` when nothing can be blurred. Inside a pane: `glass2` (raised, selected), `glassWell` (the prompt). The one filled button is `send` / `sendInk`. See `docs/design/DIRECTION.md` |
| Surfaces, low to high | `well` (inputs) `plate` (the bench) `plate1` (panels) `plate2` (cards, sheets) `plate3` (menus, buttons) `plate4` |
| Ink | `ink` `ink2` `ink3` `ink4` (primary … muted) |
| Edges | `rule` 7 % · `rule2` 12 % · `rule3` 20 % (hovered or raised) · `focus` (keyboard ring). A low-opacity white (dark) or near-black (light), never a solid grey |
| Washes over any plate | `washHover` `washPress` `washOn` (selected) · `scrim` behind sheets |
| Meaning | `datum` (+ `datumHi`, `datumInk`) `blueprint` `amber` `signal` `pass` `clay`; `Theme.evidence(kind)` |
| The mark and the bench | `markPart` (the logo's plate) · `markOrigin` (its datum square) · `benchGround` `benchPool` `benchLine` `benchPlate` `benchGrid` `benchEdge` (the 3D bench: floor, its pool of light, its 10 mm grid, the printer's plate) · `gleam` (light on a raised top edge) · `lineBase` (what edges and washes are an alpha of) |
| Space | `s1 4` `s2 8` `s3 12` `s4 16` `s5 20` `s6 24` `s8 32` `s10 40` `s12 48` `s16 64` |
| Type | `tCap 10` `tFine 11` `tBody 13` `tLead 15` `tH3 18` `tH2 22` `tH1 30` `tHero 44` `tDisplay 52` · weights `wBody 420` `wMedium 520` `wSemi 620` `wBold 700` |
| Radii | `rXs 4` `rSm 6` `rMd 9` `rLg 14` `rXl 18`. Nested radii are concentric: inner = outer − padding |
| Control heights | `hSm 24` `hMd 28` `hLg 34` |
| Sheet widths | `sheetS 480` `sheetM 640` `sheetL 840` `sheetXl 1080` |
| Motion | `press 110` (a control answering) · `fast 120` (hover, colour) · `pop 150` (menus, tooltips) · `base 180` (sheets, toasts) · `exit 110` (anything leaving) · `slow 320` (entrances) · `stagger 45` |
| Motion, workspace | `ui 170` (tool options, inspector sections) · `cross 240` (cross-fades of the part) · `camera 420` · `part 300` (assembly parts travelling). `Motion.qml` only renames these for older code; use `Theme` |
| Motion, signals | `mark 420` (a pick mark's ring) · `waitTurn 6000` (one turn of the waiting ring) · `breathe 2400` (one breath of the busy wave) |
| Easing (bezier points) | `easeOut` entering and answering · `easeMove` moving on screen · `easeDrawer` sliding panels |

`Theme.reduced` is read once at start from the OS "reduce motion" setting (or `FORM_REDUCED_MOTION=1`). Write movement so
it disappears when it is set: `Theme.move(ms)` → 0, `Theme.shift(px)` → 0, `Theme.from(scale)` → 1. Opacity and colour
still animate. Use the presets instead of spelling the curve out:

```qml
Behavior on scale { Glide { duration: Theme.press } }          // Glide = NumberAnimation with easeOut
Behavior on color { Tint {} }                                   // Tint  = ColorAnimation, Theme.fast
scale: pressed ? Theme.from(0.97) : 1                           // never from 0; never ease-in
```

Shortcuts are written the Qt way everywhere (`"Ctrl+Shift+O"`) and shown the platform's way by `Kbd` and
`Theme.keyText(seq)` (⇧⌘O on macOS).

## Components (all in the `Form` module; files in the same folder see each other without imports)

| Component | Use |
|---|---|
| `Txt { kind; mono; tone }` | all text. kind: `body fine cap lead h3 h2 h1 hero`. tone 1–4 = primary…muted |
| `FeedView { model; delegate; footer; estimate; stick }` | a long column of blocks of very different heights (the transcript). Never a `ListView` for that: it guesses the heights of rows it has not made, so the content's height, the scroll bar and "at the end" all move while you scroll. Blocks keep their place; `stick` follows the newest, `unseen` counts what arrived while the reader was elsewhere |
| `Prose { words; text; textFormat; kind; tone; mono }` | words a person may keep (a reply, a message, a log, a result, a note): the same type as `Txt`, selectable with the mouse and copied with Ctrl/⌘ C or a right click, a web address a link |
| `MdLive { source; caret }` | a reply while it is written: laid out once per new word for the feed to follow; once written it is an `Md` |
| `CommandBox { text; sid }` | a command to run by hand: mono, selectable, Copy beside it that says on its own face whether the text reached the clipboard ("Copied", or "Select and copy") |
| `RemoveHow { label; lead; commands; shell; url }` | how to remove a program Form Studio did not install, folded out under its row: the words, the commands for this computer's shell in a `CommandBox`, the publisher's page, Look again |
| `Md { source }` | Markdown from an agent or a release note (selectable). Never `Text.MarkdownText`: Qt indents every list 40 px. `form/app/markdown.py` turns it into rich text with lists on the 8 px grid |
| `Icon { name; size; color }` | Lucide glyph; names are in `Icons.qml` (underscores: `"arrow_left"`) |
| `Btn { text; icon; kind; small; large; active; busy; tip; keys; onClicked }` | kind: `default primary quiet danger`. `busy` shows a spinner and ignores presses; `keys: "Ctrl+K"` adds the shortcut to the tooltip. Tab reaches it, Space/Enter press it |
| `Tag { text; kind }` | evidence / status chip; colour from `Theme.evidence(kind)` |
| `Sec { title; note; tag }` | titled group; children stack in a column, spacing 8 |
| `Cap { text; note; tag }` | caption line |
| `KV { k; sub; value; tag; first }` | key/value row; children go on the right instead of `value` |
| `Delta { label; from; to; unit; tint; tick }` | a change, from → to; `tick` counts a numeric `to` up from `start` over `Theme.cross` (set at once with reduced motion) |
| `Note { kind; title; text }` | kind: `plain amber red green blue`; children allowed |
| `Field { text; placeholder; numeric; unit; error; busy; bare; onAccepted(text); onEdited(text) }` | one-line input. `error: "Why it is wrong"` turns the edge red and shows the sentence under it; `bare` drops the well (palette) |
| `Area { text; placeholder; minLines; submitOnEnter; onSubmit(text); onBlurred(text) }` | multi-line input |
| `Beam { from; to; step; value; base; tint; onMoved(value) }` | slider |
| `Detent { stops; recommended; low; high; value; onPicked(v) }` | a choice of a few named levels: `stops: [{ value, text, note }]`, the recommended stop marked, the trade at each end |
| `SizeDrum { sizes; value; note; onPicked(v) }` | an ordered list of standard sizes on a drum, with what the size means beside it |
| `EmptyState { shown; title; text; action; onAct() }` | an empty list: one sentence and one action, arriving a beat after the list empties |
| `ChartProbe { count; posOf; dotsOf; linesOf }` | lay over a chart: snaps to computed samples, keys step them |
| `Waiting { key; waiting }` | the waiting ring on the one control the work waits on (`Feel.claimWait`) |
| `EdgeLamp {}` | inside a drop target: its rim lights toward a dragged file |
| `Feel` (singleton) | instrument and sound switches, `Feel.play(kind)` for the six sounds, `Feel.waitingOn`, the drag position |
| `Pick { model:[{value,text}]; value; onPicked(value) }` | dropdown (keyboard: Space/Down opens, arrows, Enter) |
| `Seg { model; value; onPicked(value) }` | segmented control: a choice among a few options inside a panel. The selection is one thumb that glides to a clicked option and lands at once for the keys |
| `Tabs { model:[{value,text,badge?}]; value; onPicked(value) }` | sections of a sheet or panel; the marker slides. Do not use `Seg` as tabs |
| `Check { checked; onToggled(checked) }` | checkbox: a choice confirmed later by a button |
| `Toggle { checked; onToggled(checked) }` | on/off switch: a setting that applies at once |
| `Pop { origin; … }` | a popover (`QtQuick.Controls.Popup`): grows from `origin` (`Popup.TopLeft`, `Popup.BottomLeft` …), shadow, Esc closes |
| `PopMenu { model:[{text,icon?,keys?,danger?,enabled?,checked?,run()} \| {sep:true}] }` | a menu; `open()` or `openAt(item, x, y)` for a right-click. Arrows, Enter, Esc |
| `Kbd { keys: "Ctrl+K"; quiet }` | shortcut hint as key caps |
| `Spinner { size; color; phase }` · `Shadow { radius }` · `FocusRing { on; radius }` | indeterminate progress (the Matriz cut in a loop; the default colour is the mark's own). `phase` is what the agent is doing: `build` (the whole cut, the default), `read` (the mark rests, the datum breathes), `check` (the top arm re-cut), `write` (the middle arm ticks), `wait` (still); with reduced motion it is the finished mark · drop shadow for a floating surface · keyboard focus ring |
| `CodeBlock { code; lang; caret }` | a block of code in a reply: an inset well with cut corners, its language as a caption, mono, wrapped inside the column, Copy under the pointer. Never code inside `Md`'s rich text |
| `CodePane { tree; lit; editing }` | the design's source under the tree, coloured by `form/app/codesyntax.py`, following the open feature. Edit, Preview and Rebuild go through `POST /code` (one revision, only the changed methods built again) |
| `PickPath { levels; lastHit }` | what is picked and what holds it (Design › Part › Feature › Face); a click selects a level, Alt+Up and Alt+Down climb |
| `StateMark { kind; color; size }` | a state that changes (tick, cross, review) morphs its strokes instead of swapping; drawn only on a change for the same row |
| `DesignSwitch { own }` | ‹ 2/3 ›: which of the conversation's designs is in front. Reads `Store.convChoices` and `Store.activeDesign`, chooses with `Store.selectDesign(id)` |
| `Toasts` (in `Main.qml`) | every toast: `Store.toast(msg, hint, bad)`. A hairline shows the time left and stops while the pointer or the keyboard is on the stack; older toasts stack behind the newest; F6 reaches them, Esc dismisses. Never a toast of your own |
| `RoundImage { source; radius; fillMode }` · `RoundClip { radius; topRadius; bottomRadius }` | every picture, and every live view (`MiniView`, a small `Viewport`), inside a rounded card: cut to the card's inner radius (its radius less the margin), cropped and centred by default. `clip: true` on a rounded Rectangle cuts to its square bounds and leaves square corners |
| `ParamRow { p; prov }` | a recipe parameter bound to the draft; `prov: true` adds source and ±σ |
| `Tip { text; keys; show }` | tooltip, put inside the hovered item. After one has shown, its neighbours open without delay. It lets every press through to what is under it |
| `RowPreview { }` | a row's picture beside the pointer (`track(key, image, title, sub, mapToItem(prev.topLayer, x, y))`, `leave(key)`). Declare it anywhere: its card stands on the window's top layer (`Overlay.overlay`), over every menu, placed by `Place.along` (beside the point, flipped at the far edge, kept 8 px inside). Anything else that floats beside a point uses `Place.js` the same way; popovers get it from `Popup.margins` |
| `Viewport`, `MiniView { projectId; turning }` | 3D |
| `BuildLedger { label; at; of; running; pulse }` | the build's caption over the part: the feature arriving, "6 of 12", a progress hairline. The parent places and fades it |
| `Fold { title; note; tag; key; openByDefault }` | a section that folds. Its content fades and settles 6 px into place; its height is never animated |
| `Logo { size; mark; word }` | the Form Studio mark and wordmark as vectors in Theme colours (`size` = mark height: 18 beside a design's name, 24 on Home, 28 to 32 in About and on first run; corners snap to device pixels). Never write the name as styled text; rules in `brand/README.md` |
| `StateRow { name; line; meta; tag; tagTint; dot; action; anchor; below; detail }` | Settings' one row for anything with a state (a module, an app on this computer, a slicer, a mesh generator, an agent, a provider, a connected app): dot, name and one line, size in mono, where it stands as a `Tag`, the one action, a chevron for the rest (Use in Form Studio, path, Remove…). `below` holds the install log or an error while it lasts. Never a row layout of your own for these |
| `SettingsGroup { title; sub; applies; anchor }` · `SettingsRows { rows; sheet }` | a titled group on a Settings page (`anchor` "group:<id>" for the search and links) · its card of `studio.toml` rows from `GET /config` |
| `StatusStrip { items: [{id, text, sub, label, run()}]; okText }` | the strip at the top of Settings › Agents and › Modules: what needs the person, each with its one button; the rail's badge counts its lines. Nothing to do: one calm line |
| `RemedyBtn { remedy; surface; retryable }` | the one button of a Form Studio Live remedy wherever an error is shown (chat, setup, Connect, study). Types and labels are the fixed list of `form/live/actions.py`; an unknown type or one the place cannot do shows no button, and an install only opens the row on Modules |

`import "SettingsPages.js" as SP` is the one table of Settings: its pages in rail order (`SP.pages`, `SP.shown(printOn)`), old ids and names (`SP.resolve`), and the groups and actions the search finds. A new page, group or searchable action is added there and nowhere else; every "Settings › <page>" text names a page of it (`tests/test_settings_names.py`).

`import "F.js" as F` gives `F.fmt(v, d)`, `F.trim(v, d)`, `F.pad(rev)` → `r04`, `F.dur(seconds)`, `F.ago(ts)`, `F.keys(o)`, `F.vals(o)`, `F.plural(n, word)`.
`import FormNative` gives `Bridge`: `Bridge.baseUrl`, `Bridge.save(apiPath, fileUrl) → bool`, `Bridge.downloads() → url`, `Bridge.reveal(fileUrl)`,
`Bridge.dataUrl(fileUrl) → "data:…"`, `Bridge.copy(text)`, `Bridge.openLink(url)`.

## Store (singleton) — what the old web bench called `S` and `A`

State: `Store.data` (project state: `.project .recipe .status .checks .fit .slice .exports .gate .approval .releases .calibration .actions .costs`),
`Store.project`, `Store.recipe`, `Store.head` (head revision: `.values .provenance .note .ts`), `Store.values` (head + draft),
`Store.view` (head geometry), `Store.preview` (draft geometry + impact), `Store.shown` (preview or view), `Store.studio` (`.env .projects .recipes .chat`),
`Store.slicer`, `Store.pid`, `Store.stage`, `Store.feature`, `Store.hasDraft`, `Store.draftValues`, `Store.draftProv`, `Store.job` ("" when idle),
`Store.ack` (array), `Store.compare` (`{rev, view, diff}`), `Store.layers` (`{count, z, types, n}`), `Store.sheet` (`{kind, props}`), `Store.viewer`.

Engine calls return Promises: `Store.pget(rest)`, `Store.ppost(rest, body)` (current project), `Store.get(path)`, `Store.post(path, body)`.
Errors are `{ message, hint }`; `Store.fail(e)` shows one as a toast. `Store.file(rest)` is an http URL for `Image.source`
(e.g. `Store.file("slice/current/plate_1.png")`); for downloads use `Bridge.save("/projects/" + Store.pid + "/file/…", fileUrl)` with a
`FileDialog { fileMode: FileDialog.SaveFile }` from `QtQuick.Dialogs`.

The conversation: `Store.convChoices` (its designs, `[{ project, name, head, role, why, active }]`, oldest first),
`Store.activeDesign` (the one in front) and `Store.selectDesign(id)`; `Store.chatPhase` (`read build check write
wait`, the agent's glyph). A plan ticks from the stream, never from a guess (`form/chat.py`, "the stream contract"):
a `plan_design` result carries `plan_steps` `[{ n, id, label, tool }]`; a call that serves a step carries
`step: { n, id, status: "active" }`, its result `step` with `done` or `failed`, and `plan_marks` for the features a
partial build left out; a call that can be run again carries `retry: true` (`cite.RETRYABLE`). A step no call has
served is pending.

Actions: `refresh(withView)`, `setParam(key, value, immediate)`, `setProv(key, {source, sigma})`, `loadDraft(values, origin, note)`,
`discard()`, `commit()`, `checkout(n)`, `select(featureId)`, `hover(featureId)`, `run(nodes, force)`, `settings(body)`, `track(jobId)`,
`setStage(id)`, `setView(name)`, `setSection(axis, t)`, `setAck(id, on)`, `compareWith(n)`, `marker(check)`, `showLayers(on)`, `setLayer(n)`,
`openSheet(kind, props)` / `openSheet(null)`, `toast(msg, hint, bad)`, `spec(key)`, `featureById(id)`, `revision(n)`, `reloadStudio()`.

More shell state: `Store.talkWidth`, `Store.showImage(url, caption, note)` (the lightbox), `Store.renameProject(id, name)`,
`Store.duplicateProject(id)`, `Store.deleteProject(id)` (moves it to `.trash` in the projects folder).

## Sheets

A sheet is a `Column` in its own file, registered in `SheetHost.qml`'s `files` map and opened with `Store.openSheet(kind, props)`.
The host draws the header, the padding, the scrolling body with soft edges, and the action bar, so a sheet declares only:

```qml
Column {
    id: sh
    property string title: "Share card"
    property string note: "1600 × 900 PNG of r04"            // optional line under the title
    property int sheetWidth: Theme.sheetL                    // sheetS | sheetM | sheetL | sheetXl, nothing else
    readonly property var tabs: [{ value: "a", text: "First" }, { value: "b", text: "Second" }]   // optional; the host renders them
    property string tab: "a"
    property int sheetHeight: 520                            // optional: fixed body height so tabs do not make the card jump
    property Item firstFocus: name.input                     // optional: what has the keyboard when it opens
    function accept() { save() }                             // optional: Enter, when no field took it
    property Component footerLeft: Row { Btn { kind: "quiet"; text: "Open the folder" } }       // secondary, or one status line
    property Component footer: Row { spacing: 8              // primary LAST: it sits at the right edge
        Btn { kind: "quiet"; text: "Cancel"; onClicked: Store.openSheet(null) }
        Btn { kind: "primary"; text: "Save"; busy: sh.saving; onClicked: sh.accept() } }
    spacing: 14                                              // no bottomPadding: the host pads
    …
}
```

Esc closes; Tab and Shift+Tab stay inside the sheet; it enters at scale 0.97 → 1 with a fade in 180 ms and leaves in 110 ms.

## The window

`Main.qml` remembers the window's place and size, the agent column's width (drag its edge; double-click resets) and the
recent palette commands, in the platform's settings store (`QtCore.Settings`). On macOS `MacMenu.qml` is the native menu
bar; elsewhere the same actions are in the top bar's menu button. A new command should be added in three places: its
button, `Palette.qml` (`add(group, id, icon, text, hint, run, keys)`), and `MacMenu.qml`.
`Shape.qml`, `DraftCard.qml` and `ParamRow.qml` are the reference for style and density.
