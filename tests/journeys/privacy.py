"""Usage statistics and problem reports, opt-in (form/telemetry.py, form/crash.py, form/usage_app.py, ConsentCard.qml,
Settings › Privacy).

The consent moment on Home asks once, with two answers of the same kind and width and nothing chosen before the click;
"See exactly what is sent" opens the exact JSON; "No thanks" leaves everything off and the card does not come back.
Settings › Privacy turns sharing on and off, shows the JSON with the new fields, lists Recent problems (a planted
error's message and path never show) and "Report a problem" opens a prefilled issue with the signature only. With a
yes, one optional question at a time: how you heard about Form Studio, then, after three accepted designs, how
likely you are to recommend it. A major version that adds kinds of data asks again, saying what is new. "Delete my
data" makes a new id; the tuning line says what is in use. The card says in its own line, with its own switch, that the
anonymous daily count is on, and the count waits until the card was shown. Nothing is sent: there is no endpoint
(FORM_STATS_ENDPOINT=off, or this computer's unused port) and the daily thread is off.

Crops at 200 % of the card in each state and of Recent problems are saved beside the screenshots.

Environment (tests/test_ui_journeys.py test_privacy, test_privacy_light): FORM_APPEARANCE picks the appearance."""
import json
import time
from pathlib import Path

from _lib import open_sheet_wait


def crop(ui, name, item, pad=14):
    """The item at 200 %, saved beside the screenshots (FORM_UITEST_OUT)."""
    from PySide6.QtCore import QRect, Qt
    it = ui.item(item) if isinstance(item, str) else item
    ui._pump(120)
    img = ui.grab()
    if img.isNull():
        return
    dpr = img.devicePixelRatio() or 1.0
    p = it.mapToScene(it.boundingRect().topLeft())
    r = QRect(int((p.x() - pad) * dpr), int((p.y() - pad) * dpr), int((it.width() + 2 * pad) * dpr),
              int((it.height() + 2 * pad) * dpr))
    c = img.copy(r).scaled(int(r.width() * 2 / dpr), int(r.height() * 2 / dpr), Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
    ui.out.mkdir(parents=True, exist_ok=True)
    c.save(str(Path(ui.out) / f"{name}-200.png"))


def close_sheet(ui):
    ui.run_js("Store.openSheet(null)")
    ui.wait_until(lambda: not ui.js("!!Store.sheet"), 5, "the sheet to close")


def run(ui):
    theme = "dark" if ui.js("Theme.dark") else "light"
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    from form import crash, usage_app, usage_log
    data = ui.api("/stats")
    ui.check(data["share"] is False and (data["endpoint"] == "" or data["endpoint"].startswith("http://127.0.0.1")),
             f"off, nowhere to send: {data}")
    d = next(r["value"] for r in ui.api("/config")["settings"] if r["key"] == "data.dir")
    for name in ("create_design", "edit_design", "render"):
        usage_log.record("tool", name, ms=1200, solids=2, faces=300, data_dir=d, t=time.time() - 86400)

    # ── the consent moment on Home ──
    ui.run_js("Store.welcome = false; Store.firstRun = null; Store.loadStats()")
    ui.wait_until(lambda: ui.js("Store.statsAsk") is True, 10, "the consent card")
    ui.wait_until(lambda: ui.item("consentCard").property("opacity") > 0.99, 5, "the card to arrive")
    ui.eq(ui.js("Store.screen"), "home", "it is asked on Home")
    yes, no = ui.item("consentYes"), ui.item("consentNo")
    ui.eq(yes.property("kind"), no.property("kind"), "Yes and No thanks look the same")
    ui.check(abs(yes.width() - no.width()) < 1 and abs(yes.height() - no.height()) < 1, "and are the same size")
    ui.check(no.isVisible() and no.property("enabled"), "No thanks is never hidden")
    words = " ".join(ui.texts(ui.item("consentCard")))
    for w in ("Never your designs, your files or your words", "better for everyone", "crashes get fixed faster",
              "anytime in Settings", "Yes, help improve Form Studio", "No thanks", "See exactly what is sent", "Privacy page"):
        ui.check(w in words, f"the card says {w!r}: {words}")
    ui.check(ui.api("/stats")["share"] is False, "nothing is on before an answer")
    # the anonymous count: one plain line with its own switch, and showing the card lets it go from now on
    line = ui.item("consentCountLine").property("text")
    ui.eq(line, "An anonymous daily count (version, system, whether it started) is on; turn it off here or in Settings",
          "the card says the count is on")
    ui.eq(ui.item("consentCount").property("checked"), True, "its switch is on")
    ui.wait_until(lambda: ui.api("/stats")["count"]["noticed"] is True, 5, "the card to count as shown")
    ui.click("consentCount")
    ui.wait_until(lambda: ui.api("/stats")["count"]["on"] is False, 5, "the count off from the card")
    ui.wait_until(lambda: "is off" in ui.item("consentCountLine").property("text"), 5, "the line to say off")
    ui.click("consentCount")
    ui.wait_until(lambda: ui.api("/stats")["count"]["on"] is True, 5, "and on again")
    ui.check(ui.js("Store.statsAsk") is True, "the switch does not answer the card")
    ui.shot(f"consent-card-{theme}")
    crop(ui, f"consent-card-{theme}", "consentCard")

    # "See exactly what is sent": Settings › Privacy with the JSON already open, every field of a day
    ui.click("consentSeeSent")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.exists("statsPendingJson") and ui.item("statsPendingJson").property("code"), 10, "the JSON")
    shown = json.loads(ui.item("statsPendingJson").property("code"))
    ui.check({"days", "install_id", "schema"} <= set(shown), f"the batch as it is sent: {sorted(shown)}")
    ui.check(ui.js("Store.statsAsk") is False, "the card steps aside while a sheet is open")
    close_sheet(ui)
    ui.check(ui.js("Store.statsAsk") is True, "looking does not answer")
    ui.click("consentNo")
    ui.wait_until(lambda: ui.js("Store.statsAsk") is False, 5, "the card to go")
    st = ui.api("/stats")
    ui.check(st["share"] is False and st["asked"] is True and st["ask"] is False, f"answered no, not asked again: {st}")
    ui.check(st["questions"] == {"heard": False, "nps": False}, "no question for a person who does not share")

    # ── Settings › Privacy ──
    ui.run_js("Store.openSettings('privacy')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.exists("statsShare") and ui.exists("statsTuning"), 10, "the Privacy page")
    ui.eq(ui.item("settingsSheet").property("pageTitle"), "Privacy", "Privacy is in front")
    ui.eq(ui.item("statsCount").property("checked"), True, "the anonymous count is on by default")
    ui.check("app_version" in " ".join(ui.texts(ui.item("statsCountRow"))), "the row shows what the count sends")
    ui.click("statsCount")
    ui.wait_until(lambda: ui.api("/stats")["count"]["on"] is False, 5, "the count to be off")
    ui.click("statsCount")
    ui.wait_until(lambda: ui.api("/stats")["count"]["on"] is True, 5, "and on again")
    ui.eq(ui.item("statsShare").property("checked"), False, "the switch is off")
    ui.click("statsShare")
    ui.wait_until(lambda: ui.api("/stats")["share"] is True, 5, "sharing to be on")
    ui.eq(ui.api("/stats")["kinds"], ["design_use", "app_use", "problems"], "the yes covers every kind it named")
    ui.click("statsSeeSent")
    ui.wait_until(lambda: ui.exists("statsPendingJson") and ui.item("statsPendingJson").property("code"), 10, "the pending JSON")
    shown = json.loads(ui.item("statsPendingJson").property("code"))
    ui.check({"days", "install_id", "schema"} <= set(shown), "the batch as it is sent")
    ui.check("/" not in json.dumps(shown["days"]), "no path in what is sent")
    # nothing waiting yet: today so far, with every field a day carries
    usage_log.record("design", "passed", n=2, part="bracket", d="0123456789ab", data_dir=d)
    ui.click("statsSeeSent")
    ui.click("statsSeeSent")
    ui.wait_until(lambda: ui.exists("statsExampleJson") and ui.item("statsExampleJson").property("code"), 10, "today's example")
    example = json.loads(ui.item("statsExampleJson").property("code"))
    need = {"tries_to_pass", "proof", "agents", "exports", "screens", "panels", "funnel", "hardware", "frames", "crashes",
            "heard_from", "nps", "settings_changed", "mcp_clients"}
    ui.check(need <= set(example), f"the new fields are shown: {sorted(need - set(example))}")
    ui.eq(example["tries_to_pass"], {"bracket": {"2": 1}}, "as buckets")
    ui.check("settings_privacy" in example["panels"], f"the pages opened are counted by id: {example['panels']}")
    ui.check("0123456789ab" not in ui.item("statsExampleJson").property("code"), "the local design key is not shown or sent")
    ui.settle(300)
    ui.shot(f"privacy-settings-{theme}")

    # Recent problems: a planted error shows by kind, class and Form Studio's own frames, never its message or path
    try:
        usage_app.bucket(5, None)
    except TypeError as e:
        e.args = ("No such file: /Users/alice/secret.step",)
        sig = crash.record_exception(e, "engine", d)
    close_sheet(ui)
    ui.run_js("Store.openSettings('privacy')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.exists("statsProblem0"), 10, "the problem listed")
    words = " ".join(ui.texts(ui.item("statsProblemsGroup")))
    ui.check("Unexpected error · TypeError" in words and sig in words, f"by kind, class and signature: {words}")
    ui.check("alice" not in words and "secret" not in words, "never the message or a path")
    ui.click("statsProblem0")
    ui.settle(200)
    crop(ui, f"privacy-problems-{theme}", "statsProblem0")
    n = len(ui.outside)
    ui.click("statsReport")
    ui.wait_until(lambda: len(ui.outside) > n, 5, "the issue page asked for")
    kind, url = ui.outside[-1]
    ui.check(kind == "link" and "issues/new" in url and sig in url and "alice" not in url, f"a prefilled issue: {url}")
    close_sheet(ui)

    # ── with a yes: one optional question at a time ──
    ui.run_js("Store.loadStats()")
    ui.wait_until(lambda: ui.js("Store.statsQuestion") == "heard", 10, "how did you hear")
    ui.wait_until(lambda: ui.item("consentCard").property("opacity") > 0.99, 5, "the card")
    crop(ui, f"question-heard-{theme}", "consentCard")
    ui.click("heard_github")
    ui.wait_until(lambda: ui.js("Store.statsQuestion") == "", 5, "the question to go")
    today = [r for r in usage_log.read_day(d, usage_log.day_of(time.time())) if r.get("name") == "heard"]
    ui.eq([r.get("item") for r in today], ["github"], "one choice from the list is kept")
    for _ in range(3):
        usage_app.accepted(d)
    ui.run_js("Store.statsQuestionDone = false; Store.loadStats()")
    ui.wait_until(lambda: ui.js("Store.statsQuestion") == "nps", 10, "how likely")
    ui.wait_until(lambda: ui.item("consentCard").property("opacity") > 0.99, 5, "the card")
    ui.check(ui.exists("nps_0") and ui.exists("nps_10") and ui.exists("questionSkip"), "0 to 10, and Not now")
    crop(ui, f"question-nps-{theme}", "consentCard")
    ui.click("nps_9")
    ui.wait_until(lambda: ui.js("Store.statsQuestion") == "", 5, "the question to go")
    ui.check(ui.api("/stats")["questions"] == {"heard": False, "nps": False}, "neither is asked again now")

    # ── a major version that adds kinds asks again, saying what is new ──
    ui.api("/config", {"values": {"stats.kinds": "design_use", "stats.asked": "0.9.0"}})   # the engine's own settings
    ui.run_js("Store.statsDismissed = false; Store.loadStats()")
    ui.wait_until(lambda: ui.js("Store.statsAsk") is True, 10, "asked again")
    ui.wait_until(lambda: ui.item("consentCard").property("opacity") > 0.99, 5, "the card")
    words = " ".join(ui.texts(ui.item("consentCard")))
    ui.check("Since you last answered" in words and "Problem and crash reports" in words, f"says what is new: {words}")
    crop(ui, f"consent-reask-{theme}", "consentCard")
    ui.click("consentYes")
    ui.wait_until(lambda: ui.js("Store.statsAsk") is False, 5, "answered")
    ui.eq(ui.api("/stats")["kinds"], ["design_use", "app_use", "problems"], "the new yes covers the new kinds")

    # ── delete and turn off ──
    ui.run_js("Store.openSettings('privacy')")
    open_sheet_wait(ui, "settings")
    ui.wait_until(lambda: ui.exists("statsDelete"), 10, "the Privacy page")
    before = ui.api("/stats")["install_id"]
    ui.click("statsDelete")
    ui.settle(200)
    ui.click("statsDelete")                                   # the second press confirms
    ui.wait_until(lambda: ui.api("/stats")["install_id"] != before, 15, "a new install id")
    ui.click("statsShare")
    ui.wait_until(lambda: ui.api("/stats")["share"] is False, 15, "sharing to be off again")
    ui.check("built-in defaults" in " ".join(ui.texts(ui.item("statsTuningRow"))), "no tuning pack: the built-in defaults")
    ui.check(not ui.api("/stats")["last_sent"], "nothing was sent: no endpoint answered")
