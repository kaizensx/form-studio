"""Installing from Settings, the way a person does it: scroll to a row, press Install once. The install starts on that
first press, the page does not move (its scroll place and the row's place on screen stay), and the install's log is
drawn once, directly under the row that was pressed: on Modules (a module row and an app row) and on General
(an engine row). Install selected draws its log under its own buttons and on no row. The page also keeps its place
while its rows are laid out again, and opens without building the page in the same frame. 200% crops of each row
with its log land in .dev/craft/settings-install/.

Environment (tests/test_ui_journeys.py test_settings_install): FORM_INSTALL_FAKE (every command is a harmless
stand-in; nothing is installed), FORM_SETUP_PRETEND_MISSING names the rows that are offered for install."""
import json
import time
from pathlib import Path

from _lib import open_sheet_wait

DATA = "fresh"
ROOT = Path(__file__).resolve().parents[2]
CRAFT = ROOT / ".dev" / "craft" / "settings-install"


def _row(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def _ancestor(it, names):
    p = it.parentItem()
    while p is not None:
        if p.objectName() in names:
            return p
        p = p.parentItem()
    return None


def _top(item):
    return item.mapToScene(item.boundingRect().topLeft()).y()


def crop(ui, item, name):
    """A 200% crop of one item, clipped to what the page shows."""
    from PIL import Image
    full = ui.shot(f"_{name}-full")
    img = Image.open(full)
    dpr = img.width / max(1, ui.win.width())
    p = item.mapToScene(item.boundingRect().topLeft())
    x, y, bottom = p.x(), p.y(), p.y() + item.height()
    pane = ui.find(name="settingsScroll")
    if pane is not None:
        sp = pane.mapToScene(pane.boundingRect().topLeft())
        bottom, y = min(bottom, sp.y() + pane.height()), max(y, sp.y())
    box = [int(round(v * dpr)) for v in (x - 8, y - 8, x + item.width() + 8, bottom + 4)]
    box = [max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3])]
    out = img.crop(box)
    if dpr < 2:
        out = out.resize((round(out.width * 2 / dpr), round(out.height * 2 / dpr)), Image.LANCZOS)
    CRAFT.mkdir(parents=True, exist_ok=True)
    out.save(CRAFT / f"{name}.png")
    full.unlink(missing_ok=True)


def open_tab(ui, tab, ready):
    ui.run_js("Store.openSheet('')")
    ui.settle(300)
    t = ui.js("(function(){ var t = Date.now(); Store.openSettings('%s'); return Date.now() - t })()" % tab)
    # the page is made after the sheet is on screen (Loader asynchronous): opening does not build it in one frame
    # measured: the time is the sheet's own objects made in the call (loadConfig, checkSoftware and loadCaps take 0 to
    # 1 ms); 7 to 50 ms on a Mac, 224 to 275 ms on a Windows runner whose machine speed reads 2.6. The bound follows the
    # machine's speed as every timed check does; building a long page in the call again still fails it
    ui.check(t < 150 * ui.slow, f"Settings › {tab} opened in {t} ms of script time (the page is built after the first frame)")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.find(name=ready) is not None, 20, f"Settings › {tab}")
    # Settings reads the software list again on opening: wait for it, so the press below is not raced by it (the
    # rows no longer rebuild when it lands, but the test means to check the press, not the read)
    ui.wait_until(lambda: not ui.js("Store.softwareChecking"), 60, "the software check")
    # Modules is made over several frames (an asynchronous Loader): its panel exists before the page is placed (a
    # Windows runner's failure shot showed the sheet with an empty page). Wait for the page itself, on screen, longer
    # than the view and no longer growing, before scrolling to a row on it
    pane = ui.item("settingsScroll")
    seen = []

    def laid_out():
        it = ui.find(name=ready)
        h = float(pane.property("contentHeight"))
        seen.append(h)
        return (it is not None and it.isVisible() and h > float(pane.property("height")) + 200
                and len(seen) >= 3 and seen[-3] == seen[-2] == h)
    ui.wait_until(laid_out, 30, f"Settings › {tab}: the page laid out")
    ui.settle(500)


def press_install(ui, row_name, button_name, sid, label):
    """Scroll to the row, press its Install once and follow the install to its end. Returns the row.

    The row stays where it is on screen the whole time. contentY stays exactly as it was too, unless the last
    install's log was open above the row: that log closes, and the view moves by its height with the row."""
    btn = ui.wait_until(lambda: _row(ui, button_name, sid), 20, f"{label}'s Install button")
    row = _ancestor(btn, {row_name})
    ui.check(row is not None, f"{label}: the button is on its row")
    ui.scroll_to(btn)
    ui.settle(400)
    pane = ui.item("settingsScroll")
    y0, top0 = float(pane.property("contentY")), _top(row)
    ui.check(y0 > 0, f"{label}: the row is down the page (contentY {y0:.0f})")
    above = any(lg.isVisible() and _top(lg) < top0 for lg in ui.find_all(name="installLog"))
    moves, tops = [], []

    def moved():
        moves.append(float(pane.property("contentY")))
        tops.append(_top(row))
    pane.contentYChanged.connect(moved)
    job_before = ui.js("Store.installJob ? Store.installJob.id : ''")
    t0 = time.time()
    ui.click(btn)                                                       # one press, never a second one
    job = ui.wait_until(lambda: ui.js(f"Store.installJob && Store.installJob.id !== {job_before!r} ? Store.installJob : null"),
                        10, f"{label}: the install to start on the first press")
    started = time.time() - t0
    ui.eq([s["id"] for s in job["steps"]], [sid], f"{label}: exactly the pressed row is installed")
    ui.eq(ui.js("Store.installFrom"), sid, f"{label}: the job belongs to the pressed row")
    ui.check(started < 3, f"{label}: the install started {started:.2f} s after the press")
    print(f"settings_install: {label} started {started * 1000:.0f} ms after the press", flush=True)

    def one_log_under_row(when):
        ui.settle(150)                                                  # the row grows by the log in the next layout
        logs = [lg for lg in ui.find_all(name="installLog") if lg.isVisible()]
        ui.eq(len(logs), 1, f"{label}, {when}: one install log on the page, not {len(logs)}")
        lg = logs[0]
        ui.check(_ancestor(lg, {row_name}) is row, f"{label}, {when}: the log is inside the pressed row")
        top = _top(row)
        ui.check(abs(top - top0) < 1, f"{label}, {when}: the row stayed where it was on screen ({top0:.0f} → {top:.0f})")
        ui.check(_top(lg) > top + 20 and _top(lg) + lg.height() <= top + row.height() + 1,
                 f"{label}, {when}: the log is under the row's title, within the row "
                 f"(row {top:.0f}..{top + row.height():.0f}, log {_top(lg):.0f}..{_top(lg) + lg.height():.0f})")
        return lg

    one_log_under_row("while it runs")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 60, f"{label}: the install to end")
    ui.eq(ui.js("Store.installJob.state"), "done", f"{label}: the (simulated) install finished")
    ui.wait_until(lambda: not ui.js("Store.softwareChecking"), 60, "the software check after the install")
    ui.settle(1200)                                                     # the rows are read again after an install
    lg = one_log_under_row("when it is done")
    ui.check(ui.sees("Installed 1 of 1", lg), f"{label}: the log says it finished")
    ui.check(all(abs(t - top0) < 1 for t in tops), f"{label}: the row never moved on screen: {sorted(set(round(t) for t in tops))[:8]}")
    if not above:
        ui.check(not moves and abs(float(pane.property("contentY")) - y0) < 0.5,
                 f"{label}: contentY never changed ({y0:.0f} → {sorted(set(round(m) for m in moves))[:8]})")
    print(f"settings_install: {label}: contentY {y0:.0f} → {float(pane.property('contentY')):.0f}"
          f"{' (the last log above it closed)' if above else ''}; row on screen {top0:.0f} → {_top(row):.0f}", flush=True)
    return row


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.checkSoftware()")
    ui.wait_until(lambda: ui.store.get("software") is not None, 90, "the software check")

    # Modules: a module row (its log in the row, under its title)
    open_tab(ui, "software", "modulesPanel")
    row = press_install(ui, "moduleRow", "moduleInstall", "kicad", "a module")
    crop(ui, row, "module-row-log")
    # an app's row on the same page (SetupList)
    row = press_install(ui, "softwareRow", "softwareInstall", "openscad", "an app")
    crop(ui, row, "app-row-log")
    ui.check(not any(lg.isVisible() for lg in ui.find_all(name="installLog") if _ancestor(lg, {"moduleRow"})),
             "the module row's log went when another row's install started")

    # General › Engines: the same, on the engine's row
    open_tab(ui, "general", "settingsEngines")
    row = press_install(ui, "engineRow", "engineInstall", "freerouting", "an engine")
    crop(ui, row, "engine-row-log")

    # Install selected: its log under its buttons, on no row
    open_tab(ui, "software", "modulesPanel")
    # only this one ticked: every installable row starts ticked by its default (Store.checkSoftware), and with a package
    # manager on the PATH the apps it can install are rows too
    ui.run_js("Store.installPick = ({})")
    ui.run_js("Store.setInstallPick('game.coacd', true)")
    btn = ui.wait_until(lambda: next((b for b in ui.find_all(text="Install 1 selected", exact=False) if b.isVisible()), None), 10,
                        "Install selected")
    ui.scroll_to(btn)
    ui.click(btn)
    ui.wait_until(lambda: ui.js("Store.installFrom === 'panel' && !!Store.installJob"), 10, "the selected install to start")
    logs = [lg for lg in ui.find_all(name="installLog") if lg.isVisible()]
    ui.eq(len(logs), 1, "one log for Install selected")
    ui.check(_ancestor(logs[0], {"moduleRow", "softwareRow", "engineRow"}) is None, "Install selected's log is not on a row")
    ui.wait_until(lambda: ui.js("Store.installJob.state") != "running", 60, "the selected install to end")

    # the page keeps its place while its rows are laid out again: here the list goes for a moment (the page is
    # drawn short) and comes back where it was.
    pane = ui.item("settingsScroll")
    btn = _row(ui, "moduleInstall", "freerouting") or _row(ui, "moduleRow", "freerouting")
    if btn is not None:
        ui.scroll_to(btn)
    ui.settle(400)
    y0 = float(pane.property("contentY"))
    ui.check(y0 > 200, f"scrolled down the page ({y0:.0f})")
    kept = ui.js("Store.software")
    ui.run_js("Store.software = null")
    ui.settle(120)
    ui.check(float(pane.property("contentHeight")) < y0 + pane.height(), "the page was short for a moment")
    ui.run_js("Store.software = " + json.dumps(kept))
    ui.settle(400)
    ui.check(abs(float(pane.property("contentY")) - y0) < 0.5, f"the page kept its place: {pane.property('contentY')} vs {y0}")
    ui.no_warnings()
