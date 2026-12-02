"""The rest of pass 1.3's interaction ideas (docs/plans/2026-11-30-horizonx-ideas.md): a reference read with the
engine's own progress drawn on it, the selection path repeated in the Annotate panel, the hatched share card, export
and layer presets, per-message web, first-run sound and the Matriz spinner."""
import os
import shutil
from pathlib import Path

from _lib import make, open_project, wait_job, open_sheet_wait, close_sheet_esc

DATA = "fresh"
S = {}


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["pid"] = make(ui, "storage_box", "More box", open=False)
    wait_job(ui, S["pid"])
    open_project(ui, S["pid"])


def journey_export_preset(ui):
    ui.run_js("Store.settings({ export_quality: 'fine' })")
    ui.wait_until(lambda: (ui.js("Store.data && Store.data.presets && Store.data.presets.export_now") or "") == "fine", 20, "the fine export preset")
    p = ui.api("/projects/" + S["pid"])["project"]
    ui.eq(p.get("export_quality"), "fine", "the design keeps its export preset")
    ui.run_js("Store.settings({ export_quality: 'standard' })")
    ui.wait_until(lambda: ui.js("Store.data.presets.export_now") == "standard", 20, "back to standard")


def journey_hatched_share_card(ui):
    ui.run_js('Store.openSheet("share")')
    open_sheet_wait(ui, "share")
    ui.click_text("Hatched")
    ui.wait_until(lambda: ui.js("Store.sheet && Store.sheet.kind") == "share", 2, "the share sheet")
    ui.settle(4000)
    ui.shot("share-hatched")
    close_sheet_esc(ui)


def journey_web_per_message(ui):
    ui.run_js("Store.chatWebOff = true")
    ui.run_js("Store.send('Measure nothing, just say hi')")
    ui.wait_until(lambda: ui.store.get("chatBusy") is False, 60, "the reply")
    cid = ui.store.get("convId")
    items = ui.api("/conversations/" + cid)["items"]
    ui.eq(items[0].get("reach"), {"web": False}, "the message went without the web, and says so")
    ui.run_js("Store.chatWebOff = false")


def refs(ui):
    return [r for r in ui.api("/projects/" + S["pid"])["project"]["brief"].get("references", []) if r.get("kind") == "part"]


def journey_reference_read_with_progress(ui):
    st = ui.studio
    stl = next(Path(st.dir(S["pid"])).rglob("*.stl"))
    src = Path(os.environ["FORM_UITEST_TMP"]) / "ref_box.stl"
    shutil.copyfile(stl, src)
    ui.run_js("Store.importPart(Bridge.fileUrl(%r))" % str(src))
    ui.wait_until(lambda: any(r["file"].startswith("ref_box") for r in refs(ui)), 60, "the reference imported")
    f = [r["file"] for r in refs(ui) if r["file"].startswith("ref_box")][0]
    ui.run_js("Store.makeEditable(%r)" % f)
    seen = []

    def moving():
        p = ui.js("Store.reconProgress")
        if p:
            seen.append(float(p.get("fraction") or 0))
        return len([x for x in seen if x > 0]) >= 1
    ui.wait_until(moving, 120, "the engine's progress, read back while it works")
    ui.shot("reference-read")
    ui.wait_until(lambda: ui.js("Store.reconProgress") is None, 400, "the rebuild to finish")
    ui.check(seen == sorted(seen), f"the band only moves forward: {seen[:12]}")
