"""Home: filter, sort, design families (one card per family), a card's and a pedestal's menu (rename, duplicate, export as .formstudio, move to trash), and what happens to a deleted
design's conversations."""
import sys
import zipfile

from _lib import wait_job

DATA = "fresh"
NAMES = ["Zebra hook", "Alpha knob", "Mango planter", "Bravo bin", "Delta coupon", "Echo dock", "Kilo box"]
RECIPES = ["hook", "knob", "planter", "gridfinity", "coupon", "dock", "enclosure"]


def projects(ui):
    return ui.api("/studio")["projects"]


def frames(ui, ms):
    """How many frames the window draws in ms while nothing is touched."""
    n = [0]

    def tick():
        n[0] += 1
    ui.win.frameSwapped.connect(tick)
    ui._pump(ms)
    ui.win.frameSwapped.disconnect(tick)
    return n[0]


def card(ui, name):
    return ui.wait_until(lambda: next((c for c in ui.find_all(name="projectCard") if ui.sees(name, c)), None), 8, f"the card of {name}")


def shown_names(ui):
    return [c.property("title") for c in ui.find_all(name="projectCard")]


def menu(ui, name, entry):
    c = card(ui, name)
    ui.right_click(c, 0.5, 0.4)
    ui.settle(250)
    ui.click_text(entry)
    ui.settle(200)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    # seven designs straight in the engine (no pipeline runs: Home does not need them built) and one released
    ids = {}
    for n, r in zip(NAMES, RECIPES):
        ids[n] = ui.studio.create(n, r, "", None)["id"]
    rel = ids["Echo dock"]
    ui.api("/projects/" + rel + "/run", {"nodes": [], "force": False})
    wait_job(ui, rel)
    g = ui.api("/projects/" + rel)["gate"]
    ui.api("/projects/" + rel + "/approve", {"acknowledged": [w["id"] for w in g.get("warnings") or []], "note": ""})
    # a conversation about the design that will be deleted
    conv = ui.api("/conversations", {"project": ids["Zebra hook"], "agent": "fake"})
    ui.run_js("Store.reloadStudio()")
    # Home's stage: one page of pedestals under the composer, arrows for the rest, and "All 7 designs" for the shelf
    ui.wait_until(lambda: ui.find_all(name="homePedestal") or None, 20, "the pedestals")
    ui.check(0 < len(ui.find_all(name="homePedestal")) < 7, "one page of designs, not all of them")
    ui.check(ui.exists("homePedNext"), "an arrow to the next designs")
    more = ui.item("homeAllDesigns", timeout=20)
    ui.check(ui.sees("All 7 designs", more), "the shelf link counts every design")
    # Home at rest draws nothing: no clock, no shimmer, no breathing light while the window is not touched. (The
    # pointer first goes where nothing answers to it: a pedestal under it turns its part, as it should while hovered.)
    # The keyboard leaves the composer too: its caret blinks twice a second by design (Caret.qml), which is a field
    # waiting for words, not Home redrawing.
    ui.hover("homeTitle")
    ui.run_js("win.contentItem.forceActiveFocus()")
    # (at rest means once the parts have arrived: each is read from the kernel and cross-fades in when it is there)
    ui.wait_until(lambda: all(p.property("partShown") for p in ui.find_all(name="homePedestal")), 30, "the parts to arrive")
    ui.settle(1500)
    n = frames(ui, 2000)
    print(f"HOME IDLE: {n} frames in 2 s", flush=True)
    ui.check(n <= 2, f"Home redraws at rest: {n} frames in 2 s")
    ui.shot("home-stage")
    ui.click(more)
    ui.wait_until(lambda: len(ui.find_all(name="projectCard")) == 7, 20, "seven cards")
    # nothing is in the trash yet, so the shelf has no Trash link; a card's second line says what the design is,
    # and the one whose checks ran and pass says nothing more
    ui.check(not ui.exists("homeTrash"), "no Trash link while the trash is empty")
    summary = {p["name"]: p.get("checks") for p in projects(ui)}
    ui.check(summary["Echo dock"] and summary["Echo dock"]["rev"] == 1 and summary["Zebra hook"] is None,
             f"the list carries the head's checks, counted, only where they ran: {summary}")
    echo = card(ui, "Echo dock")
    want = summary["Echo dock"]
    line = ui.item("cardSecondText", within=echo).property("text")
    if want["fail"]:
        ui.check(line.startswith(f"{want['fail']} check") and "fail" in line, f"a failing check leads the second line: {line}")
    elif want["warn"]:
        ui.check(line.startswith(f"{want['warn']} check") and "to review" in line, f"a check to review leads the second line: {line}")
    else:
        ui.check("check" not in line and ui.find(name="cardCheckDot", within=echo) is None, f"all passing: the line says what the design is: {line}")
    ui.settle(900)
    ui.shot("home-shelf")

    # ── filter ──
    ui.click_text("Released")
    ui.wait_until(lambda: shown_names(ui) == ["Echo dock"], 3, "only the released design")
    ui.click_text("In progress")
    ui.wait_until(lambda: len(shown_names(ui)) == 6 and "Echo dock" not in shown_names(ui), 3, "the six unreleased designs")
    ui.click_text("All")
    ui.wait_until(lambda: len(shown_names(ui)) == 7, 3, "all seven again")
    # ── sort ──
    ui.click_text("Last changed")
    ui.wait_until(lambda: shown_names(ui) == sorted(NAMES), 3, "the designs by name")
    ui.click_text("Name")
    ui.wait_until(lambda: shown_names(ui)[0] == "Echo dock", 3, "the designs by last change")
    ui.settle(300)

    # ── rename from the card's menu ──
    menu(ui, "Alpha knob", "Rename")
    ui.wait_until(lambda: ui.win.activeFocusItem() is not None and "TextInput" in ui.win.activeFocusItem().metaObject().className(),
                  3, "the name field to take the keyboard")
    ui.settle(200)                # past the moment the closing menu hands focus back
    ui.clear()
    ui.type("Volume knob")
    ui.key("Return")
    ui.wait_until(lambda: "Volume knob" in shown_names(ui), 2, "the card to show the new name at once")
    ui.wait_until(lambda: any(p["name"] == "Volume knob" for p in projects(ui)), 30, "the new name in the engine")
    # the renamed design is now the last one changed: wait for the grid to finish moving it to the front, or the
    # next right-click lands on whichever card slides under the pointer
    ui.wait_until(lambda: shown_names(ui)[0] == "Volume knob", 10, "the renamed design to move to the front")
    ui.settle(500)
    card(ui, "Volume knob")

    # ── duplicate ──
    menu(ui, "Bravo bin", "Duplicate")
    ui.wait_until(lambda: len(projects(ui)) == 8, 10, "a copy in the engine")
    copy = [p for p in projects(ui) if p["id"] not in ids.values()][0]
    ui.check("Bravo bin" in copy["name"] and copy["id"] != ids["Bravo bin"], f"the copy is its own project: {copy['name']}")
    # ── a design and its copy are one family: one card with a count, and the family opens under its row ──
    ui.eq(copy["lineage"]["root"], ids["Bravo bin"], "the copy records where it came from")
    ui.wait_until(lambda: shown_names(ui)[0] == copy["name"], 10, "the family to move to the front, showing its newest design")
    ui.eq(len(ui.find_all(name="projectCard")), 7, "the copy did not add a card: it joined its family")
    fam = card(ui, copy["name"])
    ui.eq(fam.property("count"), 2, "the card counts the family")
    ui.check(not ui.exists("familyMember"), "the family is closed until asked for")
    ui.settle(500)                # the grid has stopped moving
    ui.click(ui.item("familyToggle", within=fam))
    ui.wait_until(lambda: len(ui.find_all(name="familyMember")) == 2, 5, "both designs of the family")
    ui.eq([m.property("title") for m in ui.find_all(name="familyMember")], ["Bravo bin", copy["name"]], "the first design first, then its copy")
    ui.settle(700)
    ui.shot("home-family-open")
    ui.click("familyClose")
    ui.wait_until(lambda: not ui.exists("familyMember"), 3, "the family to close")
    ui.settle(300)

    # ── export: one .formstudio file ──
    menu(ui, "Delta coupon", "Export…")
    arch = ui.saved(ids["Delta coupon"] + ".formstudio", 30)
    names = zipfile.ZipFile(arch).namelist() if zipfile.is_zipfile(arch) else []
    ui.check("manifest.json" in names and "project/project.json" in names, f"the archive holds the project: {names[:5]}")

    # ── the "…" button opens the same menu ──
    c = card(ui, "Kilo box")
    ui.hover(c, 0.5, 0.4)
    ui.settle(250)
    ui.click(ui.item("cardMore", within=c))
    ui.settle(250)
    ui.expect("Move to trash…")
    ui.key("Escape")
    ui.settle(250)

    # ── move to trash: asks first, keeps the files, detaches the conversation ──
    menu(ui, "Zebra hook", "Move to trash…")
    ui.eq(len(projects(ui)), 8, "nothing is deleted before the confirmation")
    ui.settle(200)
    ui.shot("home-delete-confirm")
    ui.click_text("Move to trash")
    ui.wait_until(lambda: len(projects(ui)) == 7 and not any(p["id"] == ids["Zebra hook"] for p in projects(ui)), 10, "the design to leave the list")
    from pathlib import Path
    data_dir = Path(ui.bridge._data)
    ui.check(any(d.name.startswith(ids["Zebra hook"] + "-") for d in (data_dir / ".trash").iterdir()), "the folder is in .trash, not erased")
    meta = [c for c in ui.api("/conversations")["conversations"] if c["id"] == conv["id"]][0]
    ui.eq(meta["project"], None, "the conversation no longer points at the deleted design")
    ui.eq(meta["project_was"]["name"], "Zebra hook", "and remembers what it was about")
    ui.wait_until(lambda: len(ui.find_all(name="projectCard")) == 6, 5, "six cards: seven designs, two of them one family")
    # the shelf now has its Trash link with the count; it opens Recently deleted (Settings › Backups)
    trash = ui.item("homeTrash", timeout=10)
    ui.check(ui.sees("Trash · 1", trash), f"the link counts what is in the trash: {ui.texts(trash)}")
    ui.eq(ui.api("/studio")["trash"], 1, "the engine counts the trash")
    ui.settle(300)
    ui.shot("home-trash-link")
    ui.click(trash)
    ui.wait_until(lambda: (ui.store.get("sheet") or {}).get("kind") == "settings", 5, "Settings to open")
    ui.wait_until(lambda: ui.item("settingsSheet").property("pageTitle") == "Backups" and ui.exists("backupDeleted"), 10, "Recently deleted")
    ui.expect("Zebra hook", within=ui.item("backupDeleted"))
    ui.key("Escape")
    ui.wait_until(lambda: ui.store.get("sheet") is None, 4, "the sheet to close")
    ui.settle(300)

    # ── a click opens a design ──
    ui.click(card(ui, "Echo dock"), 0.5, 0.4)
    ui.wait_until(lambda: ui.store.get("screen") == "work" and ui.store.get("pid") == rel, 30, "the design to open")
    ui.idle(120)
    if sys.platform == "darwin":
        # the native menu bar owns ⌘⇧H on macOS (MacMenu.qml), and a synthetic key never reaches it: the logo goes Home
        ui.click("homeButton")
    else:
        ui.key("Ctrl+Shift+H")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 5, "Home again")
    ui.settle(600)
    ui.shot("home-after")

    # back on Home's stage (the shelf closed): the pedestals
    ui.item("homeView").setProperty("shelf", False)
    ui.wait_until(lambda: ui.find_all(name="homePedestal") or None, 10, "the pedestals again")
    ui.settle(400)
    # ── the same menu on a pedestal: a pedestal has no room to rename or confirm in place, so both open a popover ──
    def pedestal(name):
        return ui.wait_until(lambda: next((p for p in ui.find_all(name="homePedestal") if ui.sees(name, p)), None), 8,
                             f"the pedestal of {name}")
    ui.right_click(pedestal("Kilo box"), 0.5, 0.4)
    ui.settle(250)
    ui.click_text("Rename")
    ui.item("homeRenameField", timeout=3)
    ui.wait_until(lambda: ui.win.activeFocusItem() is not None and "TextInput" in ui.win.activeFocusItem().metaObject().className(),
                  3, "the pedestal's rename field to take the keyboard")
    ui.clear()
    ui.type("Kilo crate")
    ui.key("Return")
    ui.wait_until(lambda: any(p["name"] == "Kilo crate" for p in projects(ui)), 30, "the pedestal's rename in the engine")
    ui.settle(500)
    ui.right_click(pedestal("Kilo crate"), 0.5, 0.4)
    ui.settle(250)
    ui.click_text("Move to trash…")
    ui.item("homeTrashYes", timeout=3)
    ui.click_text("Keep")
    ui.settle(300)
    ui.eq(len(projects(ui)), 7, "Keep on the pedestal's confirmation deletes nothing")
    ui.right_click(pedestal("Kilo crate"), 0.5, 0.4)
    ui.settle(250)
    ui.click_text("Duplicate")
    ui.wait_until(lambda: len(projects(ui)) == 8, 10, "the pedestal's Duplicate makes a copy")
    ui.settle(500)
