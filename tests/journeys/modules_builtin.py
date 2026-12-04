"""Settings › Modules: a module inside the app reads ready, never "Not installed" with Get it (launch B3).

The app asks the engine for the survey and the capabilities at the same moment (opening Settings does), and each
request runs on its own thread. Here they are asked many times at once, as fast as the engine answers, before the
page is read: the standard parts module and the CAD kernel stay ready on every answer, and their rows show it.
(tests/test_builtin_modules.py has the cause: two threads emptying the import system's cache at once.)
"""
import json
import threading
import urllib.request

from software_engines import _row, crop

DATA = "fresh"
BUILTIN = ("kernel", "parts")


def run(ui):
    # many surveys at once, on the engine's request threads, while the Settings sheet opens
    ui.run_js('Store.openSettings("software")')
    answers = []

    def ask(path):
        with urllib.request.urlopen(ui.base + "/api" + path, timeout=120) as r:
            answers.append((path, json.loads(r.read())))
    ts = [threading.Thread(target=ask, args=(p,)) for _ in range(6) for p in ("/install", "/capabilities", "/install/auto")]
    for t in ts:
        t.start()
    ui.wait_until(lambda: not any(t.is_alive() for t in ts), 120, "the surveys asked at once")
    surveys = [a for p, a in answers if p == "/install"]
    ui.check(len(surveys) == 6, f"{len(surveys)} surveys answered")
    for s in surveys:
        for r in s["software"]:
            if r["id"] in BUILTIN:
                ui.check(r["status"] == "ok" and r["module"]["state"] == "ready",
                         f"{r['id']} on a concurrent survey: {r['status']} / {r['module']['state']} ({r['detail']})")
    print(f"ok   {len(surveys)} surveys asked at once with {len(ts) - len(surveys)} other requests: kernel and parts ready on every one", flush=True)

    ui.run_js("Store.checkSoftware()")
    ui.wait_until(lambda: ui.store.get("software") is not None and not ui.store.get("softwareChecking"), 90, "the software check")
    ui.wait_until(lambda: _row(ui, "moduleRow", "parts") is not None, 30, "the module rows")
    ui.settle(500)
    for sid in BUILTIN:
        row = _row(ui, "moduleRow", sid)
        st = (ui.find_all(name="rowState", within=row, shown=False) or [None])[0]
        ui.check(st is not None and st.property("text") in ("Installed", "In the app"), f"{sid} reads {st.property('text') if st else None}")
        get = _row(ui, "moduleGet", sid)
        ui.check(get is None or not get.isVisible(), f"{sid} offers no Get it")
        txt = " ".join(ui.texts(row))
        ui.check("Not installed" not in txt and "Get it" not in txt, f"{sid}: {txt[:160]}")
        print(f"ok   {sid}: {st.property('text')}, no Get it", flush=True)
    row = _row(ui, "moduleRow", "parts")
    ui.scroll_to(row)
    ui.settle(300)
    crop(ui, row, "b3-parts-row-" + ("dark" if ui.js("Theme.dark") else "light"))
    ui.shot("modules-builtin")
    ui.no_warnings()
