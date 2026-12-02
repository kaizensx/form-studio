"""Wave R: Describe › Reference parts › Compare routes runs every reconstruction route on the imported mesh for real
and shows them side by side, each map coloured against the same tolerance, each with what it measured; the best by
the stated rule is marked and each offers Use this route. Pictures for the crops: recon-compare-*.png."""
from pathlib import Path

from _lib import open_project, wait_job
from remodel import SOURCE, puck

DATA = "fresh"


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    stl = puck(Path(__import__("os").environ.get("FORM_UITEST_TMP", ".")) / "puck.stl")
    st = ui.studio
    p = st.create_design("Compare puck", SOURCE, references=[str(stl)], purpose="model")
    pid = p["id"]
    st.run(pid)
    wait_job(ui, pid)
    open_project(ui, pid)
    ui.run_js("Store.setStage('brief')")
    ui.settle(600)
    ui.wait_until(lambda: ui.exists("compareRoutes"), 10, "Compare routes beside the mesh")
    b = ui.item("compareRoutes")
    ui.scroll_to(b, 0.5)
    ui.click(b)
    ui.wait_until(lambda: ui.exists("reconCompareSheet"), 10, "the comparison sheet")
    ui.settle(400)
    ui.shot("recon-compare-running")
    ui.wait_until(lambda: ui.exists("reconCandidate_exact"), 700, "the four routes to finish")
    ui.settle(1200)
    res = ui.js("JSON.stringify(Store.sheet ? Store.sheet.kind : '')")
    ui.check("reconCompare" in res, "the sheet is still the comparison")
    r = ui.api(f"/projects/{pid}/reconstruct_compare", {"file": "puck.stl", "tolerance": 0.02, "budget_s": 90})   # cached
    ids = [c["id"] for c in r["candidates"]]
    ui.eq(ids, ["exact", "surfaces", "features", "loose"], "four routes")
    ui.check(r["best"] is not None, f"a best route by the rule ({r['best']})")
    for c in r["candidates"]:
        ui.check(ui.exists("reconCandidate_" + c["id"]), f"{c['id']} is a card")
        if c["ok"]:
            ui.check(Path(c["image"]).is_file(), f"{c['id']} has its deviation map")
            ui.check(ui.exists("reconUse_" + c["id"]), f"{c['id']} can be used")
        print(f"ROUTE {c['id']:9s} ok={c['ok']} layer={c.get('layer')} h={c.get('hausdorff_mm')} params={c.get('driven_by_params_pct')} "
              f"analytic={c.get('parametric_area_pct')} {c['seconds']} s {c.get('note') or c.get('error') or ''}", flush=True)
    ui.shot("recon-compare")
