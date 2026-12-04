import QtQuick
import FormNative
import "F.js" as F

// The top of Settings › Modules: what this computer still needs for what you make, and its health.
//
//   What you need   GET /setup/plan: the modules Form Studio needs for what it is set up for, your printers and the
//                   designs you have (boards, assemblies, strength studies), each with its size, a time and why; one
//                   "Set up everything I need" (POST /setup/plan/run) after the disk check; the rows show the run's
//                   progress (Store.installJob: downloading first, several files at once, then installing). With
//                   nothing to install it is one quiet line. Optional modules are the page's own rows.
//   Health          GET /setup/doctor: each module checked against the SHA-256 of every file it was installed with,
//                   each program started once, the data folder; Run the health check, and Repair when it finds damage.
Column {
    id: sp
    objectName: "setupPlan"
    property var sheet: null
    width: parent ? parent.width : 0
    spacing: 14
    property var plan: null
    property var health: null
    property bool planLoading: false
    function size(n) { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " kB" : "" }
    function time(s) { s = Math.round(Number(s) || 0); return s < 60 ? "under a minute" : s < 3600 ? "about " + Math.round(s / 60) + " min" : "about " + (s / 3600).toFixed(1) + " h" }
    function loadPlan() { sp.planLoading = true; return Store.get("/setup/plan").then(function (r) { sp.plan = r; Store.setupPlan = r; sp.planLoading = false; return r }, function (e) { sp.planLoading = false; Store.fail(e) }) }
    function loadHealth() { return Store.get("/setup/doctor").then(function (r) { sp.health = r }, function () {}) }
    Component.onCompleted: { loadPlan(); loadHealth() }
    Connections { target: Store; function onInstallingChanged() { if (!Store.installing) { sp.loadPlan(); sp.loadHealth() } } }
    Timer { interval: 1200; repeat: true; running: !!sp.health && sp.health.running; onTriggered: sp.loadHealth() }
    readonly property var job: Store.installJob
    function stepOf(id) { return Store.installStep(id) }
    function rowState(it) {
        var s = sp.stepOf(it.id)
        if (s && Store.installing) {
            if (s.state === "downloading") return "Downloading " + Math.max(0, s.progress) + "%"
            if (s.state === "running") return "Installing" + (s.progress >= 0 ? " " + s.progress + "%" : "…")
            if (s.state === "waiting") return "Waiting"
        }
        if (s && s.state === "failed") return "Did not install"
        if (s && s.state === "done") return "Installed"
        return it.state === "broken" ? "Broken" : it.state === "update" ? "Update available" : it.status === "have" ? "Installed" : "Not installed" }
    // a failed step's reason, with the Form Studio Live remedy for it when there is one (form/live)
    function failLine(s) { return s.message + (s.remedy ? " " + s.remedy.message + (s.remedy.hint ? " " + s.remedy.hint : "") : "") }
    readonly property bool needs: !!plan && plan.need.length > 0
    readonly property var last: sp.health ? sp.health.last : null

    // ── what you need ──
    SettingsGroup { objectName: "setupPlanGroup"; anchor: "group:plan"; visible: sp.needs || (Store.installFrom === "plan" && !!Store.installJob)
        title: "What you need"
        sub: "From what you make: what Form Studio is set up for, your printers and your designs. Sizes are this computer's; times use "
             + (sp.plan && sp.plan.speed.measured ? "the speed your last downloads ran at." : "an assumed 8 MB/s until a download is measured.")
        // the printer brand, when printing is on: the slicing module follows it
        Row { spacing: 12; visible: !!sp.plan && sp.plan.printing
            Txt { kind: "fine"; tone: 2; text: "Your printer"; anchors.verticalCenter: parent.verticalCenter }
            Seg { objectName: "setupBrand"
                value: Store.config ? (Store.config.settings.filter(function (r) { return r.key === "setup.printer_brand" })[0] || { value: "" }).value : ""
                model: [{ value: "", text: "From my printers" }, { value: "bambu", text: "Bambu" }, { value: "prusa", text: "Prusa" },
                        { value: "qidi", text: "QIDI" }, { value: "elegoo", text: "Elegoo" }, { value: "snapmaker", text: "Snapmaker" },
                        { value: "orca", text: "Other" }]
                onPicked: function (v) { Store.post("/setup/brand", { brand: v }).then(function (r) { sp.plan = r; Store.setupPlan = r; Store.loadConfig() }, Store.fail) } } }
        Plate { objectName: "setupNeed"; visible: !!sp.plan && sp.plan.need.length > 0
            Repeater { model: sp.plan ? sp.plan.need : []
                Line { required property var modelData; objectName: "setupNeedRow"; readonly property string sid: modelData.id
                    title: modelData.label; line: sp.stepOf(modelData.id) && sp.stepOf(modelData.id).state === "failed" ? sp.failLine(sp.stepOf(modelData.id)) : modelData.why
                    lineColor: sp.stepOf(modelData.id) && sp.stepOf(modelData.id).state === "failed" ? Theme.amber : Theme.ink3
                    dot: sp.stepOf(modelData.id) && sp.stepOf(modelData.id).state === "done" ? Theme.pass : modelData.state === "broken" ? Theme.amber : Theme.datum
                    value: (modelData.size_bytes ? sp.size(modelData.size_bytes) + "  ·  " + sp.time(modelData.seconds) + "  ·  " : "") + sp.rowState(modelData)
                    Btn { small: true; kind: "quiet"; visible: !modelData.installable || modelData.noncommercial; text: modelData.noncommercial ? "Licence…" : "Show"
                        tip: modelData.noncommercial ? "Non-commercial: accept its licence on its row below" : "Its row below says what it needs"
                        onClicked: sp.sheet.jump("software", "sw:" + modelData.id) } } } }
        // the disk check and the one action
        Note { width: parent.width; kind: "amber"; visible: !!sp.plan && !sp.plan.disk.ok; title: "Not enough room"
            text: sp.plan ? sp.plan.disk.message : "" }
        Row { spacing: 10; visible: !!sp.plan
            Btn { objectName: "setupRunPlan"; kind: "primary"; icon: "download"
                text: Store.installing && Store.installFrom === "plan" ? "Setting up…" : "Set up everything I need"
                busy: Store.installing && Store.installFrom === "plan"; enabled: !!sp.plan && sp.plan.run.length > 0 && sp.plan.disk.ok && !Store.installing
                onClicked: run(function () { return Store.startInstallJob("plan", Store.post("/setup/plan/run", {}), true) }) }
            Btn { visible: Store.installing && Store.installFrom === "plan"; kind: "quiet"; icon: "x"; text: "Cancel"; onClicked: Store.cancelInstall() }
            Txt { anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2
                text: !sp.plan ? "" : sp.plan.run.length ? "In all " + sp.size(sp.plan.bytes) + ", " + sp.time(sp.plan.seconds) + ". Room checked first: " + sp.size(sp.plan.disk.free_bytes) + " free."
                    : (sp.plan.licence_first.length ? "A non-commercial module asks for its licence on its row first." : "") } }
        // the setup run's log, under its button
        InstallLog { width: parent.width; place: "plan" } }

    // ── health, and nothing more to install: one plate of two quiet lines ──
    Plate { objectName: "setupHealth"; readonly property string settingsAnchor: "act:health"
        Line { visible: !!sp.plan && !sp.needs; title: "Nothing more to install"; dot: Theme.pass; anchor: "group:plan"
            line: "Everything Form Studio needs for what you make is here. Optional modules are below; install one when you want it." }
        Line { objectName: "setupHealthLine"
            title: sp.health && sp.health.running ? "Checking…" : !sp.last ? "Health: not checked yet"
                 : sp.last.ok ? "Health: everything checks out" : "Health: " + F.plural(sp.last.broken.length, "module") + " need" + (sp.last.broken.length === 1 ? "s" : "") + " repair"
            dot: !sp.last ? "transparent" : sp.last.ok ? Theme.pass : Theme.amber; ring: !sp.last
            line: !sp.last ? "Every file of each module checked against its SHA-256, each program started once. Daily while Form Studio is open."
                : F.ago(sp.last.ts)[0].toUpperCase() + F.ago(sp.last.ts).slice(1) + "  ·  " + F.plural(sp.last.checks.length, "item") + " checked in " + sp.last.seconds + " s"
                  + (sp.last.warnings.length ? "  ·  " + sp.last.warnings[0] : "")
            lineColor: sp.last && !sp.last.ok ? Theme.amber : Theme.ink3
            Btn { objectName: "setupRepair"; small: true; icon: "wrench"; text: "Repair"; visible: !!sp.last && sp.last.repairable.length > 0
                enabled: !Store.installing; tip: "Installs again what the check found damaged, and says why"
                onClicked: Store.startInstallJob("health", Store.post("/setup/doctor/repair", {}), false) }
            Btn { objectName: "setupCheckNow"; small: true; kind: "quiet"; icon: "shield_check"; text: "Run the health check"; busy: !!sp.health && sp.health.running
                onClicked: Store.post("/setup/doctor/run", {}).then(function (r) { sp.health = r }, Store.fail) } }
        Repeater { model: sp.last ? sp.last.broken : []
            Line { required property var modelData; title: modelData.label; dot: Theme.amber; line: modelData.why[0].toUpperCase() + modelData.why.slice(1)
                value: modelData.ours ? "Repair installs it again" : "Yours" } } }
    // the repair's log, under its button
    InstallLog { width: parent.width; place: "health" }
}
