"""The last of pass 1.3's ideas, looked at (docs/plans/2026-11-30-horizonx-ideas.md): Home with no designs, the
hand for scale, hover previews of revisions and Bench maps, the hand-sketch editor's grid, document-tab beacons,
the instrument cursor's depth scale and the probe on a legend's time scale."""
from _lib import make, open_project, wait_job, mode_key, open_sheet_wait

DATA = "fresh"
S = {}


def room(ui, u, v):
    vp = ui.item("viewport")
    l, t, r, b = (float(vp.property(k)) for k in ("insetLeft", "insetTop", "insetRight", "insetBottom"))
    return (l + u * (vp.width() - l - r)) / vp.width(), (t + v * (vp.height() - t - b)) / vp.height()


def journey_home_without_designs(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.wait_until(lambda: ui.find(name="homeEmpty") is not None, 10, "Home's empty state")
    ui.expect("No designs yet")
    ui.check(ui.find(name="emptyAction", within=ui.item("homeEmpty")) is None, "Start blank is offered once, in Home's own line")
    ui.settle(600)
    ui.shot("home-empty")


def journey_setup(ui):
    S["pid"] = make(ui, "storage_box", "Gaps box", open=False)
    wait_job(ui, S["pid"])
    spec = [p for p in ui.api("/projects/" + S["pid"])["recipe"]["params"] if p["key"] == "wall"][0]
    ui.api("/projects/" + S["pid"] + "/commit", {"values": {"wall": spec["default"] + 0.6}, "provenance": {}, "note": "thicker wall", "origin": "user"})
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])
    ui.settle(800)


def journey_hand_for_scale(ui):
    ui.run_js('Feel.scaleObject = "hand"')
    ui.settle(800)
    ui.shot("scale-hand")
    ui.run_js('Feel.scaleObject = ""')


def journey_depth_scale(ui):
    ui.key("M")
    ui.wait_until(lambda: ui.store.get("measuring") is True, 3, "Measure")
    ui.hover("viewport", *room(ui, 0.5, 0.55))
    ui.hover("viewport", *room(ui, 0.51, 0.56))
    ui.wait_until(lambda: "mm" in (ui.item("instrumentRead").property("text") or ""), 3, "a hit under the pointer")
    near = float(ui.item("instrumentCursor").property("mmPerPx"))
    cam = float(ui.item("viewport").property("mmPerPx"))
    ui.check(0.3 < near / cam < 3, f"the scale at the part's depth is near the camera's: {near:.4f} vs {cam:.4f} mm/px")
    ui.key("V")


def journey_revision_preview(ui):
    ui.run_js("Store.overview = true")
    row = ui.wait_until(lambda: ui.find(name="overviewRev-1"), 5, "r01 in the Overview")
    ui.hover(row, 0.5, 0.5)
    ui.hover(row, 0.55, 0.5)
    ui.wait_until(lambda: ui.find(name="rowPreviewImage") is not None and
                  any(float(i.property("progress")) >= 1 and float(i.property("paintedWidth")) > 0 for i in ui.find_all(name="rowPreviewImage")), 30, "r01's picture beside the pointer")
    ui.settle(400)
    ui.shot("preview-revision")
    ui.run_js("Store.overview = false")


def journey_bench_map_preview_and_tab_beacon(ui):
    ui.key(mode_key(2))
    ui.wait_until(lambda: ui.store.get("stage") == "prove", 3, "Check")
    ui.api("/projects/" + S["pid"] + "/analysis?map=thickness")          # the map computed (what Run does)
    ui.run_js("Store.loadBench()")
    ui.wait_until(lambda: (ui.js("(Store.benchEntry('map.thickness') || {}).state") or "") == "current", 30, "the thickness map current")
    ui.scroll_to(ui.item("bench-map.thickness"), 0.5)
    r = ui.item("bench-map.thickness")
    ui.hover(r, 0.4, 0.5)
    ui.hover(r, 0.45, 0.5)
    # (the RowPreview stays where it is declared, with no size; its card stands on the window's top layer)
    prev = lambda: (ui.find_all(name="benchPreview", shown=False) or [None])[0]        # noqa: E731
    ui.wait_until(lambda: prev() is not None and float(prev().property("opacity")) > 0.5, 10, "the map's picture beside the pointer")
    ui.settle(1500)
    ui.shot("preview-bench-map")
    # a tab for the study beside the model's (a map draws on the part, so it does not open one itself), then the
    # study run again while the model is in front: its tab shows it is building
    ui.run_js("Frame.tabs = Frame.tabs.concat([Frame._describe('result:map.thickness')])")
    ui.wait_until(lambda: ui.find(name="docTab-result:map.thickness") is not None, 10, "the study's tab")
    ui.run_js("Store.benchAct(Store.benchEntry('map.thickness'))")
    ui.wait_until(lambda: ui.find(name="docTabBeacon-result:map.thickness") is not None, 20, "the tab's beacon while it builds or once it has a new result")
    ui.shot("tab-beacon")


def journey_editor_grid(ui):
    ui.key(mode_key(1))
    # the editor as a sheet (on a design, Sketch opens the sketch on the part instead; this is the editor itself)
    ui.run_js('Store.sheet = { kind: "handsketch", props: { mode: "add", plane: { datum: "XY", offset: 0 } } }')
    pad = ui.wait_until(lambda: ui.find(name="sketchEdPad"), 10, "the hand-sketch editor")
    ui.hover(pad, 0.5, 0.5)
    ui.hover(pad, 0.52, 0.5)
    ui.settle(300)
    ui.shot("editor-grid")
    ui.key("Escape")
