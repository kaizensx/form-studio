"""Lists and what they hold (docs/plans/2026-11-30-horizonx-ideas.md): an empty list's sentence and one action, the
selection path at the foot of the stage, Bench rows that glide when re-ordered, the size drum and the chart probe."""
from _lib import make, open_project, phone_dock, wait_job, mode_key

DATA = "fresh"
S = {}


def room(ui, u, v):
    vp = ui.item("viewport")
    l, t, r, b = (float(vp.property(k)) for k in ("insetLeft", "insetTop", "insetRight", "insetBottom"))
    return (l + u * (vp.width() - l - r)) / vp.width(), (t + v * (vp.height() - t - b)) / vp.height()


def journey_selection_path(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = phone_dock(ui, open=False)
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])
    ui.settle(600)
    # Annotate with nothing picked: the panel's empty state says what to do
    ui.key("N")
    ui.wait_until(lambda: ui.find(name="selectionEmpty") is not None, 5, "the selection's empty state")
    ui.expect("Nothing selected")
    ui.settle(300)
    ui.shot("selection-empty")
    ui.key("V")
    ui.wait_until(lambda: ui.store.get("selecting") is False, 3, "back to Select")
    for u, v in ((0.5, 0.5), (0.45, 0.55), (0.55, 0.45), (0.5, 0.62)):
        ui.click("viewport", *room(ui, u, v))
        try:
            ui.wait_until(lambda: ui.store.get("feature") or ui.store.get("parts"), 3, "a pick on the part")
            break
        except Exception:
            ui.wait(450)
    path = ui.wait_until(lambda: ui.find(name="pickPath"), 3, "the selection path at the foot of the stage")
    ui.check(path.property("width") > 60, "the path has its levels")
    ui.settle(400)
    ui.shot("selection-path")
    ui.key("Alt+Up")
    ui.wait_until(lambda: not ui.store.get("feature") or ui.store.get("parts"), 3, "Alt+Up selects the level above")
    ui.key("Escape")
    # the Annotate panel repeats the path at its head once a face is picked
    ui.key("N")
    ui.wait_until(lambda: ui.store.get("selecting") is True, 3, "Annotate")
    for u, v in ((0.5, 0.5), (0.45, 0.55), (0.55, 0.45)):
        ui.click("viewport", *room(ui, u, v))
        try:
            ui.wait_until(lambda: (ui.store.get("selection") or {}).get("items"), 20, "a face analysed")
            break
        except Exception:
            ui.wait(450)
    ui.wait_until(lambda: ui.find(name="panelPickPath") is not None, 5, "the path at the head of the Annotate panel")
    ui.settle(300)
    ui.shot("selection-path-panel")
    ui.key("V")


def journey_bench_rows_glide(ui):
    ui.key(mode_key(2))
    ui.wait_until(lambda: ui.store.get("stage") == "prove", 3, "Check")
    ui.wait_until(lambda: ui.find(name="bench-checks"), 10, "the Bench")
    ids = ui.js("Store.bench.entries.filter(function (e) { return Store.benchChapter(e) === 'check' && e.state !== 'n/a' }).map(function (e) { return e.id })")
    ui.check(len(ids) >= 3, "rows to re-order")
    last = ids[-1]
    y0 = ui.item("bench-" + last).property("y")
    ui.run_js("Store.benchStar(%r)" % last)
    ui.wait(60)
    y_mid = ui.item("bench-" + last).property("y")
    ui.wait_until(lambda: ui.item("bench-" + last).property("y") < y0 - 10, 3, "the starred row to reach the top")
    ui.settle(400)
    y1 = ui.item("bench-" + last).property("y")
    ui.check(y0 > y_mid > y1, f"it travelled there: y {y0:.0f}, mid-way {y_mid:.0f}, at rest {y1:.0f}")
    ui.shot("bench-starred-top")
    ui.run_js("Store.benchStar(%r)" % last)
