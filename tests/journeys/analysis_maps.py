"""Wave M, analysis maps: zebra stripes for continuity, curvature (mean, Gaussian, largest principal) and draft against
a pull direction with a pass/fail threshold. Each is computed by the engine from the B-rep (form/analysis.py), drawn on
the part, and the legend strip says what it is and what it does not tell. Zebra follows the camera: an orbit moves the
stripes. Pictures for the crops: map-<name>.png."""
import json

from _lib import make
from shading import orbit_ms
from stage_idle import frames

DATA = "fresh"
S = {}


def show(ui, name):
    ui.run_js(f"Store.setAnalysis('{name}')")
    ui.wait_until(lambda: ui.js("!!Store.analysis && Store.analysis.map === '%s' && !Store.analysisBusy" % name), 240, f"the {name} map")
    ui.wait_until(lambda: ui.js("Store.viewer.mapMix") > 0.99, 10, "the map on the part")
    ui.settle(900)


def timed(ui, name):
    """Orbit with the map on: the render thread's frame time (FRAME), then a still view draws nothing (IDLE)."""
    mean, mx = orbit_ms(ui)
    print(f"FRAME map-{name:9s} render+sync mean {mean:5.2f} ms  max {mx:5.2f} ms", flush=True)
    ui.run_js("Store.resetView()")
    ui.settle(1000)
    n = frames(ui, 2000)
    print(f"IDLE  map-{name:9s} {n} frames in 2 s", flush=True)
    ui.check(n <= 1, f"a still {name} map draws nothing ({n})")


def strip_text(ui):
    ui.wait_until(lambda: ui.exists("stripTitle"), 10, "the legend strip")
    return ui.item("stripTitle").property("text")


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["adapter"] = make(ui, "hose_adapter", "Map adapter")      # cones, cylinders and tori: real curvature
    ui.settle(1200)
    names = [m["value"] for m in json.loads(ui.js("JSON.stringify(Store.analysisMaps)"))]
    for m in ("zebra", "curvature", "draft"):
        ui.check(m in names, f"{m} is one of the maps: {names}")


def journey_zebra_follows_the_camera(ui):
    show(ui, "zebra")
    ui.eq(ui.js("Store.analysis.evidence"), "computed", "evidence")
    ui.check(ui.js("Store.analysis.normals.length") > 100, "the map carries the B-rep's normals")
    ui.check(ui.js("Store.viewer.analysis.zebra.stripes") >= 8, "stripes")
    title = strip_text(ui)
    ui.check("Zebra" in title, f"the strip names it: {title}")
    ui.check("interpolated" in ui.js("Store.analysis.legend.not"), "the strip's limits say the normal is interpolated")
    ui.run_js("Store.resetView()")
    ui.settle(1000)
    ui.shot("map-zebra")
    a = ui.win.grabWindow()
    ui.drag("viewport", (60, 0), fx=0.55, fy=0.5)
    ui.settle(900)
    b = ui.win.grabWindow()
    # the part's middle: the stripes moved with the camera (a fixed texture would turn with the part)
    w, h = a.width(), a.height()
    diff = 0
    for i in range(40):
        for j in range(30):
            x, y = int(w * (0.42 + 0.16 * i / 39)), int(h * (0.35 + 0.3 * j / 29))
            diff += abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness()) > 60
    ui.check(diff > 40, f"an orbit moves the stripes ({diff} of 1200 samples changed)")
    timed(ui, "zebra")


def journey_curvature_three_kinds(ui):
    show(ui, "curvature")
    ui.check("1/mm" in ui.js("Store.analysisShown.legend.unit"), "mean curvature is in 1/mm")
    ui.check("GeomLProp" in ui.js("Store.analysisShown.legend.what"), "the strip says how it is computed")
    ui.shot("map-curvature-mean")
    first = ui.js("Store.analysisShown.values")
    for kind, unit in (("gaussian", "1/mm²"), ("max", "1/mm")):
        ui.click("curvSeg", fx=0.5 if kind == "gaussian" else 0.85)
        ui.wait_until(lambda: ui.js("Store.curvKind") == kind, 5, kind)
        ui.settle(600)
        ui.eq(ui.js("Store.analysisShown.legend.unit"), unit, f"{kind}'s unit")
        ui.check(ui.js("Store.analysisShown.values") != first, f"{kind} carries its own values")
        ui.check(ui.js("Store.analysisShown.legend.title") in ("Gaussian curvature", "Largest principal curvature"), "the strip names it")
        ui.shot(f"map-curvature-{kind}")
    ui.run_js("Store.curvKind = 'mean'")
    timed(ui, "curvature")


def journey_draft_with_pull_and_threshold(ui):
    S["box"] = make(ui, "storage_box", "Map box")
    ui.settle(1200)
    show(ui, "draft")
    st = json.loads(ui.js("JSON.stringify(Store.analysis.stats)"))
    ui.check(st["fail_pct"] > 5, f"a box with straight walls fails draft on its walls: {st}")
    ui.eq(ui.js("Store.analysis.verdict"), "fail", "verdict")
    ui.check("undercut" in ui.js("Store.analysis.legend.not"), "the strip says it does not find undercuts")
    ui.shot("map-draft-z")
    ui.run_js("Store.setDraft('+x', 3)")
    ui.wait_until(lambda: ui.js("!!Store.analysis && Store.analysis.draft && Store.analysis.draft.pull === '+x' && Store.analysis.draft.min_deg === 3"), 120, "the map along +X at 3°")
    st2 = json.loads(ui.js("JSON.stringify(Store.analysis.stats)"))
    ui.check(st2["fail_pct"] != st["fail_pct"], f"another pull fails other faces: {st2['fail_pct']} vs {st['fail_pct']}")
    ui.settle(900)
    ui.shot("map-draft-x3")
    timed(ui, "draft")
    ui.run_js("Store.setDraft('+z', 1)")
    ui.run_js("Store.setAnalysis('')")
    ui.wait_until(lambda: not ui.js("!!Store.viewer._map"), 10, "the map off")
    ui.no_warnings()
