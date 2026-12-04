import QtQuick
import QtQuick.Dialogs
import FormNative
import "F.js" as F

// Settings › Setup & Updates: what this computer has, what you need, the health check, updates of the app and its
// modules, offline bundles, and the network. One page of titled groups on thin glass (Lightdesk), one cyan.
//
//   This computer       GET /setup/inventory: the machine, and counts of programs, agents and modules found
//   What you need       GET /setup/plan: You have · You need · Optional, each with its size, a time and why; one
//                       "Set up everything I need" (POST /setup/plan/run) after the disk check; the rows show the
//                       run's progress (Store.installJob: downloading first, several files at once, then installing)
//   Health              GET /setup/doctor; Check now; Repair reinstalls what is broken and says why
//   Updates             this version, a download that applies on restart and the
//                       version kept for rollback, module updates (allowed only when the compatibility list says they
//                       work), advisories (looked up only when asked)
//   Offline             import a bundle from a folder or a USB drive (every file checked), or write one
//   Network             where the proxy and the certificates come from; the network rows of studio.toml; a test
// Programs' compatibility verdicts are Settings › Modules's (compat.py); this page links there and does not repeat them.
Column {
    id: sp
    objectName: "setupPage"
    property var sheet: null                // the Settings sheet (SettingsRows edits, pending changes)
    width: parent ? parent.width : 0
    spacing: 26
    readonly property color glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)

    property var inv: null
    property var plan: null
    property var health: null
    property var app: null
    property var mods: null
    property var adv: null
    property var netInfo: null
    property var bundle: null
    property bool planLoading: false
    property string closing: ""             // "Closing Form Studio to put 1.0.2 in place…" between the click and the quit
    readonly property var failed: app && app.outcome && app.outcome.state === "failed" ? app.outcome : null
    // Restart to update / Roll back / Retry: the engine starts the helper, the page says what happens, then the app
    // quits (a moment later, so the words are seen). A refusal is shown and nothing quits.
    function restartFor(path) {
        return Store.post(path, {}).then(function (r) { sp.closing = r.text || "Closing Form Studio…"; quitSoon.start() },
                                         function (e) { Store.fail(e); sp.loadApp() })
    }
    Timer { id: quitSoon; interval: 900; onTriggered: Qt.quit() }
    function size(n) { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " kB" : "" }
    function time(s) { s = Math.round(Number(s) || 0); return s < 60 ? "under a minute" : s < 3600 ? "about " + Math.round(s / 60) + " min" : "about " + (s / 3600).toFixed(1) + " h" }
    function loadInv(refresh) { return Store.get("/setup/inventory" + (refresh ? "?refresh=1" : "")).then(function (r) { sp.inv = r; return r }, function () {}) }
    function loadPlan() { sp.planLoading = true; return Store.get("/setup/plan").then(function (r) { sp.plan = r; sp.planLoading = false; return r }, function (e) { sp.planLoading = false; Store.fail(e) }) }
    function loadHealth() { return Store.get("/setup/doctor").then(function (r) { sp.health = r }, function () {}) }
    // Form Studio Live (form/live): one line, what is in use and when it was checked
    property var live: null
    function loadLive() { return Store.get("/live").then(function (r) { sp.live = r }, function () {}) }
    function loadApp() { return Store.get("/updates/app").then(function (r) { sp.app = r }, function () {}) }
    function loadMods(force) { return Store.get("/updates/modules" + (force ? "?force=1" : "")).then(function (r) { sp.mods = r }, function () {}) }
    function loadNet() { return Store.get("/network").then(function (r) { sp.netInfo = r }, function () {}) }
    function loadBundle() { return Store.get("/setup/bundle").then(function (r) { sp.bundle = r }, function () {}) }
    Component.onCompleted: { loadInv(false); loadPlan(); loadHealth(); loadApp(); loadLive(); loadMods(false); loadNet(); loadBundle(); if (!Store.update) Store.checkUpdates(false) }
    Connections { target: Store; function onInstallingChanged() { if (!Store.installing) { sp.loadPlan(); sp.loadInv(true); sp.loadHealth() } } }
    Timer { interval: 1200; repeat: true; running: (!!sp.health && sp.health.running) || (!!sp.bundle && sp.bundle.running) || (!!sp.app && !!sp.app.job && sp.app.job.state === "running")
        onTriggered: { if (sp.health && sp.health.running) sp.loadHealth(); if (sp.bundle && sp.bundle.running) sp.loadBundle(); if (sp.app && sp.app.job && sp.app.job.state === "running") sp.loadApp() } }

    // ── a titled group, the same as the other Settings pages ──
    component Group: Column {
        id: grp
        property string title: ""
        property string sub: ""
        property string applies: ""
        default property alias content: inner.data
        width: parent ? parent.width : 0; spacing: 12
        Column { width: parent.width; spacing: 3
            Row { spacing: 10
                Txt { text: grp.title; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
                Txt { kind: "fine"; mono: true; tone: 3; visible: text !== ""; text: grp.applies; anchors.verticalCenter: parent.verticalCenter } }
            Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860); visible: text !== ""; text: grp.sub } }
        Column { id: inner; width: parent.width; spacing: 10 }
    }
    // one row of a list: a dot, a title, one fine line, a value on the right and its actions
    component Line: Item {
        id: ln
        property string title: ""
        property string line: ""
        property string value: ""
        property color dot: "transparent"
        property bool ring: false
        property color lineColor: Theme.ink3
        default property alias actions: acts.data
        width: parent ? parent.width : 0; height: Math.max(52, col.implicitHeight + 18)
        Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: ln.dot
            border.width: ln.ring ? 1.5 : 0; border.color: Theme.ink3 }
        Column { id: col; x: 36; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - acts.width - valTxt.width - 34; spacing: 3
            Txt { width: parent.width; text: ln.title; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
            Txt { width: parent.width; kind: "fine"; color: ln.lineColor; text: ln.line; visible: text !== ""; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight } }
        Txt { id: valTxt; anchors.right: acts.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
            kind: "fine"; tone: 2; text: ln.value; horizontalAlignment: Text.AlignRight }
        Row { id: acts; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 6 }
    }
    component Plate: Rectangle { width: parent ? parent.width : 0; radius: 16; color: Theme.glass; default property alias body: pcol.data
        height: pcol.implicitHeight + 8
        Column { id: pcol; y: 4; width: parent.width } }

    // ── This computer ─────────────────────────────────────────────────────────────────────────────────────────────
    readonly property var mach: sp.inv ? sp.inv.machine : null
    function gpuText(m) {
        if (!m || !m.gpu || !m.gpu.length) return "No GPU reported"
        return m.gpu.map(function (g) { return g.name + (g.api ? " · " + g.api : "") }).join(", ") }
    function countOf(list, pred) { return list ? list.filter(pred).length : 0 }
    Group { title: "This computer"; sub: "Measured here, without the network. It is kept for a few hours; Look again measures now."
        Rectangle { objectName: "setupMachine"; width: parent.width; height: 96; radius: 16; color: Theme.glass
            Rectangle { x: 18; y: 18; width: 38; height: 38; radius: Theme.rMd; color: Theme.glass2
                Icon { anchors.centerIn: parent; name: "monitor"; size: 17; color: Theme.ink2 } }
            Column { x: 70; y: 16; width: parent.width - 70 - lookBtn.width - 36; spacing: 4
                Txt { width: parent.width; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !sp.mach ? "Measuring…" : sp.mach.os + " " + sp.mach.os_version + "  ·  " + sp.mach.arch + "  ·  " + (sp.mach.cpu || "") }
                Txt { width: parent.width; kind: "fine"; tone: 2; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !sp.mach ? "" : Math.round(sp.mach.ram_bytes / 1073741824) + " GB memory  ·  " + sp.gpuText(sp.mach) }
                Txt { width: parent.width; kind: "fine"; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
                    color: sp.mach && !sp.mach.writable ? Theme.amber : Theme.ink3
                    text: !sp.mach ? "" : sp.size(sp.mach.disk_free_bytes) + " free at " + sp.mach.data_dir + (sp.mach.writable ? "" : "  ·  cannot be written to") } }
            Btn { id: lookBtn; objectName: "setupLookAgain"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"
                anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                onClicked: run(function () { return sp.loadInv(true).then(function () { return sp.loadPlan() }) }) } }
        Row { spacing: 8; visible: !!sp.inv
            Repeater { model: sp.inv ? [
                    { k: "Programs", v: sp.countOf(sp.inv.programs, function (p) { return p.found }) + " of " + sp.inv.programs.length + " found" },
                    { k: "Agents", v: sp.countOf(sp.inv.agents, function (a) { return a.found }) + " found" },
                    { k: "Modules", v: sp.countOf(sp.inv.modules, function (m) { return m.state === "ready" || m.state === "builtin" }) + " ready"
                                       + (sp.countOf(sp.inv.modules, function (m) { return m.state === "broken" }) ? "  ·  " + sp.countOf(sp.inv.modules, function (m) { return m.state === "broken" }) + " broken" : "") },
                    { k: "Printers", v: sp.inv.purpose.printing ? (sp.inv.printers.count + " set up") : "printing is off" }] : []
                Rectangle { required property var modelData; height: 30; radius: 15; width: chip.implicitWidth + 24; color: sp.glass3; border.color: Theme.rule
                    Txt { id: chip; anchors.centerIn: parent; kind: "fine"; tone: 2; text: modelData.k + "  " + modelData.v } } } }
    }

    // ── What you need ─────────────────────────────────────────────────────────────────────────────────────────────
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
        if (s && s.state === "done") return "Ready"
        return it.state === "broken" ? "Broken" : it.state === "update" ? "Needs update" : it.status === "have" ? "Ready" : "Not installed" }
    function rowLine(it) {
        var s = sp.stepOf(it.id)
        if (s && s.state === "failed") return s.message + (s.remedy ? " " + s.remedy.message + (s.remedy.hint ? " " + s.remedy.hint : "") : "")
        return it.why }
    Group { title: "What you need"; objectName: "setupPlanGroup"
        sub: "From what you make: what Form Studio is set up for, your printers and the designs you have (boards, assemblies, strength studies). Sizes are this computer's; times use " + (sp.plan && sp.plan.speed.measured ? "the speed your last downloads ran at." : "an assumed 8 MB/s until a download is measured.")
        Txt { visible: !sp.plan; kind: "fine"; tone: 3; text: "Working out what you need…" }
        // the printer brand, when printing is on: the slicing module follows it
        Row { spacing: 12; visible: !!sp.plan && sp.plan.printing
            Txt { kind: "fine"; tone: 2; text: "Your printer"; anchors.verticalCenter: parent.verticalCenter }
            Seg { objectName: "setupBrand"
                value: Store.config ? (Store.config.settings.filter(function (r) { return r.key === "setup.printer_brand" })[0] || { value: "" }).value : ""
                model: [{ value: "", text: "From my printers" }, { value: "bambu", text: "Bambu" }, { value: "prusa", text: "Prusa" },
                        { value: "qidi", text: "QIDI" }, { value: "elegoo", text: "Elegoo" }, { value: "snapmaker", text: "Snapmaker" },
                        { value: "orca", text: "Other" }]
                onPicked: function (v) { Store.post("/setup/brand", { brand: v }).then(function (r) { sp.plan = r; Store.loadConfig() }, Store.fail) } } }
        Plate { objectName: "setupNeed"; visible: !!sp.plan
            Line { visible: !!sp.plan && sp.plan.need.length === 0; title: "Nothing more to install"; dot: Theme.pass
                line: "Everything you need is here. Optional modules are below; install one when you want it." }
            Repeater { model: sp.plan ? sp.plan.need : []
                Line { required property var modelData; objectName: "setupNeedRow"; readonly property string sid: modelData.id
                    title: modelData.label; line: sp.rowLine(modelData)
                    lineColor: sp.stepOf(modelData.id) && sp.stepOf(modelData.id).state === "failed" ? Theme.amber : Theme.ink3
                    dot: sp.stepOf(modelData.id) && sp.stepOf(modelData.id).state === "done" ? Theme.pass : modelData.state === "broken" ? Theme.amber : Theme.datum
                    value: (modelData.size_bytes ? sp.size(modelData.size_bytes) + "  ·  " + sp.time(modelData.seconds) + "  ·  " : "") + sp.rowState(modelData)
                    Btn { small: true; kind: "quiet"; visible: !modelData.installable; text: "Modules…"; onClicked: sp.sheet.tab = "software" }
                    Btn { small: true; kind: "quiet"; visible: modelData.installable && modelData.noncommercial; text: "Licence…"
                        tip: "Non-commercial: accept its licence on its row under Modules"; onClicked: sp.sheet.tab = "software" } } } }
        // the disk check and the one action
        Note { width: parent.width; kind: "amber"; visible: !!sp.plan && !sp.plan.disk.ok; title: "Not enough room"
            text: sp.plan ? sp.plan.disk.message : "" }
        Row { spacing: 10; visible: !!sp.plan
            Btn { objectName: "setupRunPlan"; kind: "primary"; icon: "download"
                text: Store.installing ? "Setting up…" : "Set up everything I need"
                busy: Store.installing; enabled: !!sp.plan && sp.plan.run.length > 0 && sp.plan.disk.ok && !Store.installing
                onClicked: run(function () { return Store.startInstallJob("plan", Store.post("/setup/plan/run", {}), true) }) }
            Btn { visible: Store.installing; kind: "quiet"; icon: "x"; text: "Cancel"; onClicked: Store.cancelInstall() }
            Txt { anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2
                text: !sp.plan ? "" : sp.plan.run.length ? "In all " + sp.size(sp.plan.bytes) + ", " + sp.time(sp.plan.seconds) + ". Room checked first: " + sp.size(sp.plan.disk.free_bytes) + " free."
                    : (sp.plan.licence_first.length ? "A non-commercial module asks for its licence on its row first." : "") } }
        // the setup run's log, under its button
        InstallLog { width: parent.width; place: "plan" }
        Txt { visible: !!sp.plan && sp.plan.have.length > 0; kind: "cap"; text: "You have" }
        Flow { width: parent.width; spacing: 8; visible: !!sp.plan && sp.plan.have.length > 0
            Repeater { model: sp.plan ? sp.plan.have : []
                Rectangle { required property var modelData; height: 30; radius: 15; width: hv.implicitWidth + 34; color: sp.glass3; border.color: Theme.rule
                    Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 3.5; color: Theme.pass }
                    Txt { id: hv; x: 25; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; text: modelData.label } } } }
        Txt { visible: !!sp.plan && sp.plan.optional.length > 0; kind: "cap"; text: "Optional" }
        Plate { objectName: "setupOptional"; visible: !!sp.plan && sp.plan.optional.length > 0
            Repeater { model: sp.plan ? sp.plan.optional : []
                Column { id: opt; required property var modelData; width: parent ? parent.width : 0
                    Line { title: opt.modelData.label; line: opt.modelData.why; ring: true
                        value: (opt.modelData.size_bytes ? sp.size(opt.modelData.size_bytes) + "  ·  " + sp.time(opt.modelData.seconds) : "")
                        Btn { objectName: "setupOptionalInstall"; readonly property string sid: opt.modelData.id; small: true; kind: "quiet"; text: "Install"
                            visible: opt.modelData.installable && !opt.modelData.noncommercial
                            busy: Store.installStarting === opt.modelData.id
                            enabled: !Store.installing && !!Store.softwareItem(opt.modelData.id) && Store.softwareItem(opt.modelData.id).installable
                            onClicked: Store.installRow(opt.modelData.id, opt) }
                        Btn { small: true; kind: "quiet"; text: "Modules…"; visible: !opt.modelData.installable || opt.modelData.noncommercial
                            onClicked: sp.sheet.tab = "software" } }
                    // the log of the install this row started, under the row
                    Loader { objectName: "rowInstallLog"; readonly property string sid: opt.modelData.id; x: 36; width: parent.width - 36 - 14
                        active: Store.installFrom === opt.modelData.id && !!Store.installJob; visible: active
                        sourceComponent: InstallLog { place: opt.modelData.id; bottomPadding: 12 } } } } }
    }

    // ── Health ─────────────────────────────────────────────────────────────────────────────────────────────────────
    readonly property var last: sp.health ? sp.health.last : null
    Group { title: "Health"; objectName: "setupHealth"
        sub: "Each module checked against the SHA-256 of every file it was installed with, each program started once (5 seconds at most), and the data folder. Once a day while Form Studio is open, or now."
        Rectangle { width: parent.width; height: 72; radius: 16; color: Theme.glass
            Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd
                color: sp.last && !sp.last.ok ? Theme.alpha(Theme.amber, 0.14) : Theme.glass2
                Icon { anchors.centerIn: parent; name: sp.last && !sp.last.ok ? "shield_alert" : "shield_check"; size: 17
                    color: sp.last && !sp.last.ok ? Theme.amber : sp.last ? Theme.pass : Theme.ink3 } }
            Column { x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - hb.width - 36; spacing: 3
                Txt { objectName: "setupHealthTitle"; width: parent.width; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: sp.health && sp.health.running ? "Checking…" : !sp.last ? "Not checked yet"
                        : sp.last.ok ? "Everything checks out" : F.plural(sp.last.broken.length, "module") + " need" + (sp.last.broken.length === 1 ? "s" : "") + " repair" }
                Txt { width: parent.width; kind: "fine"; tone: 3; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !sp.last ? "" : F.ago(sp.last.ts)[0].toUpperCase() + F.ago(sp.last.ts).slice(1) + "  ·  " + F.plural(sp.last.checks.length, "item") + " checked in " + sp.last.seconds + " s"
                          + (sp.last.warnings.length ? "  ·  " + sp.last.warnings[0] : "") } }
            Row { id: hb; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Btn { objectName: "setupCheckNow"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check now"; busy: !!sp.health && sp.health.running
                    onClicked: Store.post("/setup/doctor/run", {}).then(function (r) { sp.health = r }, Store.fail) }
                Btn { objectName: "setupRepair"; small: true; icon: "wrench"; text: "Repair"; visible: !!sp.last && sp.last.repairable.length > 0
                    enabled: !Store.installing
                    onClicked: Store.startInstallJob("health", Store.post("/setup/doctor/repair", {}), false) } } }
        // the repair's log, under its button
        InstallLog { width: parent.width; place: "health" }
        Plate { visible: !!sp.last && sp.last.broken.length > 0
            Repeater { model: sp.last ? sp.last.broken : []
                Line { required property var modelData; title: modelData.label; dot: Theme.amber; line: modelData.why[0].toUpperCase() + modelData.why.slice(1)
                    value: modelData.ours ? "Repair reinstalls it" : "Yours" } } }
    }

    // ── Updates ────────────────────────────────────────────────────────────────────────────────────────────────────
    Group { title: "Updates"; objectName: "setupUpdates"
        sub: "The app and its modules update separately. A module changes only when the lock for this version allows it and the compatibility list says it works; an older Form Studio keeps its own."
        Rectangle { objectName: "settingsVersion"; width: parent.width; height: 72; radius: 16; color: Theme.glass
            Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd; color: Theme.glass2
                Logo { word: false; size: 20; anchors.centerIn: parent } }
            Column { x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - ub.width - 36; spacing: 3
                Row { spacing: 8
                    Txt { text: "Form Studio"; font.weight: Theme.wSemi }
                    Txt { mono: true; tone: 2; text: Bridge.version; anchors.verticalCenter: parent.verticalCenter } }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    color: Store.update && Store.update.available ? Theme.datum : Theme.ink3
                    text: sp.closing !== "" ? sp.closing
                        : sp.app && sp.app.applying ? "Form Studio " + sp.app.applying.version + " is being put in place…"
                        : sp.app && sp.app.pending ? "Form Studio " + sp.app.pending.version + " is ready: it is put in place when you restart."
                        : sp.app && sp.app.job && sp.app.job.state === "running" ? "Downloading " + sp.app.job.version + "… " + (sp.app.job.total ? Math.round(100 * sp.app.job.got / sp.app.job.total) + "%" : sp.size(sp.app.job.got))
                        : sp.app && sp.app.job && sp.app.job.state === "failed" ? sp.app.job.message
                        : Store.update && Store.update.available ? "Form Studio " + Store.update.latest + " is out."
                        : Store.update && Store.update.held ? Store.update.held.text
                        : Store.update && Store.update.enabled === false ? "Update checks are off." : "Looked for once a day, from public release information on GitHub." } }
            Row { id: ub; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Btn { small: true; kind: "quiet"; icon: "sparkle"; text: "What’s new"; onClicked: Store.showWhatsNew() }
                Btn { objectName: "setupDownloadUpdate"; small: true; icon: "download"; text: "Download"
                    visible: !!Store.update && Store.update.available && !!sp.app && sp.app.packaged && !sp.app.pending && !(sp.app.job && sp.app.job.state === "running")
                    onClicked: run(function () { return Store.post("/updates/download", {}).then(function () { return sp.loadApp() }, Store.fail) }) }
                Btn { objectName: "setupRestartUpdate"; small: true; kind: "primary"; icon: "refresh_cw"
                    text: sp.closing !== "" ? "Restarting…" : sp.failed ? "Retry" : "Restart to update"
                    busy: sp.closing !== ""; enabled: sp.closing === ""
                    visible: !!sp.app && !!sp.app.pending && !sp.app.applying
                    onClicked: run(function () { return sp.restartFor("/updates/apply") }) }
                Btn { small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check now"; visible: !(sp.app && sp.app.pending)
                    onClicked: run(function () { return Store.checkUpdates(true).then(function (u) {
                        if (u && u.available) { if (!(sp.app && sp.app.packaged)) { Store.updateHidden = false; Store.openSheet("update") } }
                        else if (u && u.held) Store.toast("Not yet for this copy", u.held.text)
                        else if (u && !u.enabled) Store.updatesOff(u)
                        else if (u && u.latest) Store.toast("Form Studio " + u.current + " is up to date")
                        else Store.toast("Could not reach GitHub", "Nothing changed. Try again later.") }) }) } } }
        // the last update could not be put in place: why (from the helper's log), Retry, and the installer
        Plate { objectName: "setupUpdateFailed"; visible: !!sp.failed
            Line { title: sp.failed && sp.failed.action === "rollback" ? "Going back did not work" : "The update was not put in place"
                dot: Theme.signal; line: sp.failed ? sp.failed.text : ""
                Btn { objectName: "setupRetryUpdate"; small: true; kind: "primary"; icon: "refresh_cw"; text: "Retry"
                    visible: !!sp.app && sp.app.packaged && !sp.app.pending && !!Store.update && Store.update.available
                    onClicked: run(function () { return Store.post("/updates/download", {}).then(function () { return sp.loadApp() }, Store.fail) }) }
                Btn { objectName: "setupInstallerLink"; small: true; kind: "quiet"; icon: "external_link"
                    text: sp.app && sp.app.installer_url ? "Download the installer" : "Release page"
                    onClicked: Bridge.openLink(sp.app && sp.app.installer_url ? sp.app.installer_url : sp.app.releases) }
                Btn { objectName: "setupDismissUpdate"; small: true; kind: "quiet"; icon: "x"; tip: "Dismiss"
                    onClicked: Store.post("/updates/dismiss", {}).then(function (r) { sp.app = r }, Store.fail) } } }
        Plate { visible: !!sp.app && !!sp.app.previous
            Line { title: "Go back to " + (sp.app && sp.app.previous ? sp.app.previous.version : ""); dot: Theme.ink3
                line: "Kept from before the last update. Your designs are not touched; the app restarts."
                Btn { objectName: "setupRollback"; small: true; kind: "quiet"; icon: "rotate_ccw"; text: "Roll back"
                    enabled: sp.closing === ""
                    onClicked: run(function () { return sp.restartFor("/updates/rollback") }) } } }
        Plate { objectName: "setupLive"; visible: !!sp.live
            Line { title: "Form Studio Live"; dot: sp.live && sp.live.source === "live" ? Theme.datum : Theme.ink3
                line: !sp.live ? "" : (sp.live.line || "Bundled guidance is in use.") + " Signed guidance and fixes for known errors, checked once a day; nothing about you is sent."
                Btn { objectName: "setupLiveCheck"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check now"; visible: !!sp.live && sp.live.enabled
                    onClicked: run(function () { return Store.post("/live/refresh", {}).then(function (r) { sp.live = r; liveAgain.restart() }, Store.fail) }) }
                Timer { id: liveAgain; interval: 4000; onTriggered: sp.loadLive() } } }
        Plate { objectName: "setupModuleUpdates"
            Line { title: "Modules"; dot: sp.mods && sp.mods.allowed && sp.mods.allowed.length ? Theme.datum : Theme.pass
                line: !sp.mods ? "Reading…" : !sp.mods.offered ? "The modules this version pins (" + sp.mods.using + ") are the newest it may use."
                    : sp.mods.allowed.length ? F.plural(sp.mods.allowed.length, "program") + " in " + sp.mods.offered + " " + (sp.mods.allowed.length === 1 ? "is" : "are") + " known to work with this version."
                    : sp.mods.offered + " is out; nothing in it is known yet to work with this version, so nothing changes."
                Btn { small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check"; onClicked: run(function () { return sp.loadMods(true) }) }
                Btn { objectName: "setupAcceptModules"; small: true; text: "Take them"; visible: !!sp.mods && !!sp.mods.allowed && sp.mods.allowed.length > 0
                    onClicked: Store.post("/updates/modules/accept", {}).then(function (r) { Store.toast(r.message, ""); sp.loadMods(false); Store.checkSoftware() }, Store.fail) }
                Btn { small: true; kind: "quiet"; text: "Go back"; visible: !!sp.mods && !!sp.mods.accepted
                    onClicked: Store.post("/updates/modules/revert", {}).then(function () { sp.loadMods(false); Store.checkSoftware() }, Store.fail) } }
            Repeater { model: sp.mods ? sp.mods.changes : []
                Line { required property var modelData; title: modelData.label; ring: !modelData.allowed; dot: modelData.allowed ? Theme.datum : "transparent"
                    value: modelData.from + " → " + modelData.to; line: modelData.allowed ? "Works with this version" : modelData.why } } }
        Plate { objectName: "setupAdvisories"
            Line { title: "Security advisories"; dot: sp.adv && sp.adv.items.length ? Theme.amber : sp.adv ? Theme.pass : "transparent"; ring: !sp.adv
                line: !sp.adv ? "For the libraries of the modules installed here, from the open vulnerability database (osv.dev). Looked up only when you ask; package names and versions are sent, nothing about this computer."
                    : sp.adv.error ? sp.adv.error : sp.adv.items.length ? F.plural(sp.adv.items.length, "advisory").replace("advisorys", "advisories") + " affect the versions in use." : "None affect the versions in use (" + F.plural(sp.adv.looked_up || 0, "package") + " looked up " + F.ago(sp.adv.checked) + ")."
                Btn { objectName: "setupLookAdvisories"; small: true; kind: "quiet"; icon: "shield_check"; text: sp.adv ? "Look again" : "Look up"
                    onClicked: run(function () { return Store.get("/updates/advisories?force=1").then(function (r) { sp.adv = r }, Store.fail) }) } }
            Repeater { model: sp.adv ? sp.adv.items : []
                Line { required property var modelData; title: modelData.package + " " + modelData.version + "  ·  " + modelData.id; dot: Theme.amber
                    line: modelData.summary + "  " + modelData.action_text; value: modelData.severity
                    Btn { small: true; kind: modelData.action === "update" ? "primary" : "quiet"; visible: modelData.action === "update"; text: "Update to fix"
                        onClicked: { Store.updateHidden = false; Store.openSheet("update") } } } } }
        SettingsRows { sheet: sp.sheet; rows: sp.sheet ? sp.sheet.rowsOf("updates", function (r) { return r.key.indexOf("network.") !== 0 }) : [] }
    }

    // ── Offline ────────────────────────────────────────────────────────────────────────────────────────────────────
    FolderDialog { id: importDlg; title: "Choose the folder or USB drive that holds the bundle"
        onAccepted: Store.post("/setup/bundle/import", { path: sp.sheet.localPath(selectedFolder) }).then(function (r) {
            Store.toast("Imported " + F.plural(r.imported, "file") + " (" + sp.size(r.bytes) + ")", r.note); sp.loadBundle(); sp.loadPlan() }, Store.fail) }
    FolderDialog { id: makeDlg; title: "Choose where to write the bundle"
        onAccepted: Store.post("/setup/bundle/make", { out: sp.sheet.localPath(selectedFolder), target: "plan" }).then(function (r) { sp.bundle = r }, Store.fail) }
    Group { title: "Offline"; objectName: "setupOffline"
        sub: "For a computer that cannot reach the module mirror: write a bundle of what this plan needs on one that can, then import it here from a folder or a USB drive. Every file is checked against this version's lock; one wrong file refuses the whole bundle."
        Plate {
            Line { title: sp.bundle && sp.bundle.stored.files ? F.plural(sp.bundle.stored.files, "file") + " kept for offline installs" : "No offline files here"
                line: sp.bundle && sp.bundle.running ? "Writing the bundle…" : sp.bundle && sp.bundle.error ? sp.bundle.error
                    : sp.bundle && sp.bundle.result && sp.bundle.result.out ? "Written: " + sp.bundle.result.out + " (" + sp.size(sp.bundle.result.bytes) + ")" : "Imported files are read instead of the network."
                value: sp.bundle && sp.bundle.stored.bytes ? sp.size(sp.bundle.stored.bytes) : ""
                Btn { objectName: "setupImportBundle"; small: true; icon: "folder_open"; text: "Import…"; onClicked: Store.ask(importDlg) }
                Btn { objectName: "setupMakeBundle"; small: true; kind: "quiet"; icon: "package"; text: "Make a bundle…"; busy: !!sp.bundle && sp.bundle.running; onClicked: Store.ask(makeDlg) }
                Btn { small: true; kind: "quiet"; text: "Delete"; visible: !!sp.bundle && sp.bundle.stored.files > 0
                    onClicked: Store.post("/setup/bundle/forget", {}).then(function () { sp.loadBundle() }, Store.fail) } } }
    }

    // ── Network ────────────────────────────────────────────────────────────────────────────────────────────────────
    property var netTest: null
    Group { title: "Network"; objectName: "setupNetwork"
        sub: "On a company network: the system's proxy and certificates are used as they are. Name a proxy or your company's CA certificate only when downloads fail."
        Plate {
            Line { objectName: "setupNetworkStatus"; title: !sp.netInfo ? "Reading…" : sp.netInfo.proxy.source === "none" ? "Direct, no proxy" : "Proxy " + sp.netInfo.proxy.url
                dot: sp.netTest ? (sp.netTest.ok ? Theme.pass : Theme.amber) : Theme.ink3
                lineColor: sp.netTest && !sp.netTest.ok ? Theme.amber : Theme.ink3
                line: sp.netTest ? sp.netTest.message : !sp.netInfo ? "" : (sp.netInfo.proxy.source === "none" ? "" : "From " + ({ settings: "the setting below", environment: "HTTPS_PROXY", system: "the system's settings" })[sp.netInfo.proxy.source] + ".  ")
                      + "Certificates: " + sp.netInfo.trust.text + "." + (sp.netInfo.problems.length ? "  " + sp.netInfo.problems[0] : "") + (sp.netInfo.fallback ? "  " + sp.netInfo.fallback : "")
                Btn { objectName: "setupNetworkTest"; small: true; kind: "quiet"; icon: "globe"; text: "Test"
                    onClicked: run(function () { return Store.post("/network/test", {}).then(function (r) { sp.netTest = r; sp.loadNet() }, Store.fail) }) } } }
        SettingsRows { sheet: sp.sheet; rows: sp.sheet ? sp.sheet.rowsOf("updates", function (r) { return r.key.indexOf("network.") === 0 }) : [] }
    }
}
