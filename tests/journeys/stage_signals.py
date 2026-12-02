"""The stage's own signals (docs/plans/2026-11-30-horizonx-ideas.md): a familiar object beside the part, the drop
target's edge lamp, the develop sweep on a refreshed Home card, a revision opening into the compare sheet, and the
agent's reach under the prompt."""
from _lib import make, open_project, wait_job

DATA = "fresh"
S = {}


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "Stage box", open=False)
    wait_job(ui, S["pid"])


def journey_agent_reach_and_lamp(ui):
    ui.wait_until(lambda: ui.find(name="agentReach") is not None, 10, "what the agent may use, under the prompt")
    ui.check(ui.find(name="reach_kernel") is not None, "the kernel chip")
    # a file dragged toward the composer: its rim lights toward the pointer (the drag is reported as the drop areas do)
    comp = ui.item("startComposer")
    from PySide6.QtCore import QPointF
    p = comp.mapToScene(QPointF(comp.width() * 0.5, comp.height() + 40))
    ui.run_js("Feel.dragAt = Qt.point(%f, %f); Feel.dragging = true" % (p.x(), p.y()))
    ui.wait(500)
    ui.shot("edge-lamp")
    ui.run_js("Feel.dragging = false")


def journey_develop_sweep(ui):
    ui.run_js("Store.reloadStudio()")
    ui.wait_until(lambda: (ui.js("Feel.seenRev[%r] || 0" % S["pid"]) or 0) >= 1, 10, "Home's picture of the design")
    spec = [x for x in ui.api("/projects/" + S["pid"])["recipe"]["params"] if x["key"] == "wall"][0]
    ui.api("/projects/" + S["pid"] + "/commit", {"values": {"wall": spec["default"] + 0.4}, "provenance": {}, "note": "thicker", "origin": "agent:test"})
    ui.run_js("Store.reloadStudio()")
    ui.wait_until(lambda: ui.js("Feel.sweeps") >= 1, 10, "a sweep across the card that changed")
    ui.shot("develop-sweep")


def journey_scale_object_and_compare(ui):
    open_project(ui, S["pid"])
    ui.run_js('Feel.scaleObject = "card"')
    ui.settle(700)
    ui.shot("scale-card")
    ui.run_js('Feel.scaleObject = ""')
    # a revision in the Overview opens the compare sheet out of its own row
    ui.run_js("Store.overview = true")
    row = ui.wait_until(lambda: ui.find(name="overviewRev-1"), 5, "r01 in the Overview")
    ui.click(row)
    ui.wait_until(lambda: ui.js("Store.sheet && Store.sheet.kind") == "compare", 5, "the compare sheet")
    ui.wait(80)
    ui.shot("card-to-sheet-mid")
    ui.wait_until(lambda: ui.find(name="sheetCard") is not None, 3, "the sheet")
