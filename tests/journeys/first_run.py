"""First run on an empty data folder: the launcher (what do you want to make, your agent, set up), then the first run
over Home (wave T: welcome, the agent, what it is for, three parts to try), a part built for real, the guided first edit
(a real revision) and the five-place tour; shown once. Then the empty Home whose composer is the way to start; a
design is made from a recipe and opens. No examples ship with Form Studio.

Nothing is installed: the journeys run with FORM_NO_AUTO_SETUP=1, and the last step is left with "Open"."""
DATA = "empty"


def run(ui):
    ui.wait_until(lambda: ui.store.get("welcome") is True, 30, "the first-run screen")
    ui.eq(ui.api("/studio")["projects"], [], "a new data folder starts with no projects")
    # step 1: what do you want to make? capability cards with a live download total
    ui.expect("Step 1 of 3")
    ui.expect("What do you want to make?")
    ui.wait_until(lambda: ui.store.get("software") is not None and ui.js("!!Store.caps"), 90, "the software check")
    cards = [c["id"] for c in ui.js("Store.caps.capabilities")]
    ui.eq(cards[-1], "print", "3D printing is the last card")
    chosen = ui.js("Store.caps.chosen")
    ui.check("print" not in chosen and "core" in chosen and "parts" in chosen, f"printing is opt-in: {chosen}")
    total = ui.item("welcomeDownloadTotal")
    before = ui.js("Store.caps.capabilities.filter(function (c) { return c.id === 'render' })[0].size_mb")
    ui.settle(400)
    ui.shot("first-run-step1-make")
    if before:                                         # Blender is not here: ticking renders adds it to the total at once
        ui.click("capCard_render")
        ui.wait_until(lambda: ui.sees("MB", total) or ui.sees("GB", total), 3, "the download total to count Blender")
        ui.settle(300)
        ui.shot("first-run-step1-total")
        ui.click("capCard_render")                     # and off again: nothing optional for this run
        ui.settle(200)
    ui.click_text("Continue")
    ui.wait_until(lambda: ui.api("/capabilities")["decided"] is True, 10, "the choice to be written")
    ui.check("print" not in ui.api("/capabilities")["chosen"], "printing stays off")
    # step 2: your agent
    ui.expect("Step 2 of 3")
    ui.expect("Your agent")
    ui.run_js("var p = {}; Store.software.software.forEach(function (r) { p[r.id] = false }); Store.installPick = p")   # nothing is installed in a test
    ui.settle(300)
    ui.shot("first-run-step2-agent")
    ui.click_text("Continue")
    # step 3: only what was chosen
    ui.expect("Step 3 of 3")
    ui.wait_until(lambda: ui.find(name="welcomeInstallList") is not None, 10, "the install list")
    ui.settle(400)
    ui.shot("first-run-step3-setup")
    ids = ui.api("/capabilities")["install"]
    ui.check(not any(i.startswith("slicer.") for i in ids), f"no slicer is installed for someone who did not choose printing: {ids}")
    rows = {r["id"]: r for r in ui.js("Store.software.software")}
    ui.check(not any(rows.get(i, {}).get("noncommercial") for i in ids), f"no non-commercial module in the run: {ids}")
    ui.check(not set(ids) & {"recon.learned", "recon.cadfit", "fea", "exemplars.cadevolve", "exemplars.library",
                             "exemplars.library.study"}, f"no optional module nobody chose: {ids}")
    ui.eq(ui.store.get("onboardStep"), 2, "the step reached is remembered")
    ui.wait_until(lambda: ui.api("/setup/state")["onboarding"]["step"] == 2, 5, "the engine to save the step")
    ui.click_text("Back")
    ui.settle()
    ui.expect("Step 2 of 3")
    ui.click_text("Continue")
    ui.settle()
    if ui.find(name="welcomeOpenWithout") is not None:
        ui.click("welcomeOpenWithout")
    else:
        ui.click_text("Open Form Studio")
    ui.wait_until(lambda: ui.store.get("welcome") is False, 5, "the first-run screen to close")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.wait_until(lambda: ui.api("/setup/state")["first_run"] is False, 5, "the engine to remember that setup was seen")
    first_steps(ui)
    # Store.home() changes the screen before the asynchronous Home loader finishes.
    ui.wait_until(lambda: ui.exists("startComposer"), 10, "Home's composer after the tour")
    ui.settle(400)
    ui.shot("first-run-home-empty")
    ui.check(ui.exists("startComposer"), "the empty Home is the composer")
    ui.expect("What do you want to make?")
    ui.check(ui.find(name="printerChip") is None and not ui.sees("not for printing", "topBar"), "no printer talk in the top bar")
    # no examples: Import brings in only work made elsewhere
    if not ui.sees("Import…"):                  # with designs, Import is on the shelf ("All N designs")
        ui.click("homeAllDesigns")
        ui.wait_until(lambda: ui.sees("Import…"), 5, "the shelf")
    ui.click_text("Import…")
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "import", 5, "the Import sheet")
    ui.settle()
    ui.check(not ui.exists(text="Examples that ship with Form Studio", exact=False), "no examples ship with Form Studio")
    ui.key("Escape")
    ui.wait_until(lambda: ui.store.get("sheet") is None, 4, "the sheet to close")
    # a first design, built from a recipe, opens as a 3D model
    r = ui.api("/projects", {"name": "Desk stand", "recipe": "device_stand", "brief": "", "values": None})
    pid = r["id"]
    ui.wait_until(lambda: all(v["state"] in ("current", "failed", "off") or v.get("unavailable")
                              for v in ui.api("/projects/" + pid)["status"].values()), 300, "the design's pipeline")
    ui.run_js("Store.reloadStudio().then(function () { Store.open(%r) })" % pid)
    ui.wait_until(lambda: ui.store.get("screen") == "work" and ui.store.get("pid") == pid, 60, "the design to open")
    d = ui.api("/projects/" + pid)
    ui.eq(d["purpose"]["purpose"], "model", "a new design is a 3D model")
    st = d["status"]
    ui.check(all(v["state"] in ("current", "off") or v.get("unavailable") for v in st.values()), f"the pipeline finished: {st}")
    ui.check("fit" not in [s["id"] for s in ui.js("Store.stages")], "no Fit stage while printing is off")
    ui.idle(300)
    ui.settle(600)
    ui.shot("first-run-design-open")


def first_steps(ui):
    """The first run over Home, a part built for real, the first edit and the tour (FirstRun.qml, Tour.qml)."""
    ui.wait_until(lambda: ui.api("/firstrun")["show"] is True, 10, "the engine to start the first run")
    ui.wait_until(lambda: ui.exists("firstRunCard"), 10, "the first run's card")
    ui.settle(600)
    ui.expect("Describe it. Form Studio engineers it.")
    ui.shot("first-run-t1-welcome")
    ui.click("firstRunNext")
    ui.wait_until(lambda: ui.api("/firstrun")["step"] == "agent", 5, "the agent step to be saved")
    ui.expect("Who designs with you")
    for a in ui.js("Store.chatAgents"):                 # only agents found on this computer are offered
        ui.eq(ui.exists("firstRunAgent_" + a["id"]), bool(a["available"]), f"{a['id']} offered only when it is here")
    ui.settle(400)
    ui.shot("first-run-t2-agent")
    ui.click("firstRunNext")
    ui.expect("What will you make?")
    ui.check(ui.exists("firstRunPurpose_model") and ui.exists("firstRunPurpose_print"), "a 3D model or 3D printing")
    ui.click("firstRunPurpose_print")
    ui.settle(300)
    ui.expect("3D printing is off", ui.item("firstRunCard"))         # printing was not chosen in the launcher: nothing installs by itself
    ui.shot("first-run-t3-purpose")
    # sound is offered here once, and stays off unless it is turned on
    ui.check(ui.exists("firstRunSound"), "first run offers sound")
    ui.eq(ui.js("Feel.sound"), "off", "sound is off by default")
    ui.check(ui.js("Feel.soundOffered") is True, "the offer is remembered")
    ui.click("firstRunPurpose_model")
    ui.click("firstRunNext")
    ui.expect("Build a first part, for real")
    for sid in ("bracket", "enclosure", "hinge"):
        ui.check(ui.exists("firstRunSample_" + sid), f"the part to try: {sid}")
    ui.settle(400)
    ui.shot("first-run-t4-try")
    before = len(ui.api("/studio")["projects"])
    ui.click("firstRunSample_bracket")
    ui.wait_until(lambda: ui.store.get("screen") == "work", 120, "the bracket to be built and open")
    st = ui.api("/firstrun")
    pid = st["sample"]
    ui.eq(len(ui.api("/studio")["projects"]), before + 1, "one real design was made")
    d = ui.api("/projects/" + pid)
    ui.check("18 mm" in d["project"]["brief"]["text"], "it carries a real brief")
    ui.eq(d["purpose"]["purpose"], "model", "made as a 3D model, as chosen")
    ui.wait_until(lambda: ui.exists("firstEditApply"), 120, "the first edit's card")
    ui.idle(300)
    ui.settle(600)
    ui.shot("first-run-t5-edit")
    ui.fill(ui.item("firstEditValue"), "400")                # out of range: said on the card, nothing kept
    ui.click("firstEditApply")
    ui.wait_until(lambda: ui.sees("outside", ui.item("firstEdit")), 20, "the range to be said on the card")
    ui.eq(ui.api("/projects/" + pid)["project"]["head"], 1, "nothing was kept")
    ui.fill(ui.item("firstEditValue"), "145")
    ui.click("firstEditApply")
    ui.wait_until(lambda: ui.api("/projects/" + pid)["project"]["head"] == 2, 60, "the first edit to be a revision")
    rev = ui.api("/projects/" + pid)["project"]["revisions"][-1]
    ui.eq(rev["values"]["arm"], 145, "the value typed is the one kept")
    ui.eq(rev["origin"], "user", "the person made it")
    ui.wait_until(lambda: ui.exists("firstEditTour"), 10, "the tour button")
    ui.settle(400)
    ui.shot("first-run-t6-edited")
    ui.click("firstEditTour")
    ui.wait_until(lambda: ui.exists("tourCard"), 10, "the tour")
    titles = []
    for k in range(5):
        ui.settle(500)
        titles.append(ui.item("tourTitle").property("text"))
        ui.shot(f"first-run-t7-tour{k + 1}")
        ui.click("tourNext")
    ui.eq(titles, ["Talk to the agent", "The stages", "The tree", "The tools", "The palette"], "five places")
    ui.wait_until(lambda: ui.api("/firstrun")["done"] is True, 5, "the first run to be done")
    ui.check(not ui.exists("tourCard") and not ui.exists("firstRunCard"), "nothing of it stays on screen")
    ui.eq(ui.api("/firstrun/start", {})["show"], False, "closing the launcher again never shows it again")
    ui.run_js("Store.home()")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.check(not ui.exists("firstRunCard"), "Home without the first run")
