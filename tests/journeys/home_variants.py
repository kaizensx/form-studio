"""Home layouts side by side: the same designs and conversations shown in each Home variant (Home.variant), one
screenshot each. Used to choose the Home layout from real pictures of the app; FORM_HOME_VARIANTS lists which."""
import os
import time

from _lib import wait_job

DATA = "fresh"
DESIGNS = [("Sofa arm outlet holder", "hook"), ("Double badge holder", "enclosure"), ("Shower holder", "planter"),
           ("Cable clip", "knob"), ("Drawer bin", "gridfinity")]
TALKS = ["A holder for the outlet on the sofa arm", "Two badges in one holder, with slack", "The broken shower holder"]


def conv(ui, title, project):
    m = ui.api("/conversations", {"project": project, "agent": "fake"})
    store = ui.studio.chat.store
    store.append(m["id"], {"t": "user", "text": title})
    store.append(m["id"], {"t": "text", "text": "Done. Revision r01 builds and every check passes."})
    store.append(m["id"], {"t": "end", "steps": 1, "seconds": 1})
    store.update(m["id"], title=title, title_auto=False, messages=2, events=3, project=project,
                 designs=[{"project": project, "role": "made", "ts": time.time(), "state": "live"}])
    return m["id"]


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ids = []
    for n, r in DESIGNS:
        ids.append(ui.studio.create(n, r, "", None)["id"])
        time.sleep(0.05)
    for pid in ids[:3]:
        ui.api("/projects/" + pid + "/run", {"nodes": [], "force": False})
    for pid in ids[:3]:
        wait_job(ui, pid)
    g = ui.api("/projects/" + ids[2])["gate"]
    ui.api("/projects/" + ids[2] + "/approve", {"acknowledged": [w["id"] for w in g.get("warnings") or []], "note": ""})
    for t, pid in zip(TALKS, ids):
        conv(ui, t, pid)
    ui.run_js("Store.reloadStudio(); Store.loadConvs()")
    ui.settle(1500)
    home = ui.item("homeView", timeout=20)
    for v in (os.environ.get("FORM_HOME_VARIANTS") or "current").split(","):
        home.setProperty("variant", "" if v == "current" else v)
        ui.settle(2600)
        ui.shot("home-" + v)
