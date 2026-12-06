import QtQuick
import QtQuick.Dialogs
import FormNative
import "F.js" as F

// Settings › Updates & network: updates of the app and of its modules, advisories, offline bundles and the network.
//
//   Updates             the daily check first (its switch), then this version, a download that applies on restart
//                       and the version kept for rollback
//   Module updates      allowed only when the compatibility list says they work with this version
//   Security advisories looked up only when asked
//   Offline             import a bundle from a folder or a USB drive (every file checked), or write one
//   Network             where the proxy and the certificates come from; the network rows of studio.toml; a test
// What this computer needs and the health check are on Modules (SetupPlan.qml); the machine on About (MachineCard.qml).
Column {
    id: sp
    objectName: "updatesPage"
    property var sheet: null                // the Settings sheet (SettingsRows edits, pending changes)
    width: parent ? parent.width : 0
    spacing: 26
    property var app: null
    property var mods: null
    property var adv: null
    property var netInfo: null
    property var bundle: null
    property string closing: ""             // "Closing Form Studio to put 1.0.2 in place…" between the click and the quit
    property string closingNotice: ""       // what happens next: it closes, installs and opens again by itself
    readonly property var failed: app && app.outcome && app.outcome.state === "failed" ? app.outcome : null
    // Restart to update / Roll back / Retry: the engine starts the helper, the page says what happens (closes, puts it
    // in place, opens again by itself; the Windows installer takes 1-3 minutes with a progress window), then the app
    // quits a few seconds later, so the words are read. A refusal is shown and nothing quits.
    function restartFor(path) {
        return Store.post(path, {}).then(function (r) { sp.closing = r.text || "Closing Form Studio…"; sp.closingNotice = r.notice || ""
                                                         quitSoon.interval = sp.closingNotice !== "" ? 4500 : 900; quitSoon.start() },
                                         function (e) { Store.fail(e); sp.loadApp() })
    }
    Timer { id: quitSoon; interval: 900; onTriggered: Qt.quit() }
    function size(n) { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " kB" : "" }
    // Form Studio Live (form/live): one line, what is in use and when it was checked
    property var live: null
    function loadLive() { return Store.get("/live").then(function (r) { sp.live = r }, function () {}) }
    function loadApp() { return Store.get("/updates/app").then(function (r) { sp.app = r }, function () {}) }
    function loadMods(force) { return Store.get("/updates/modules" + (force ? "?force=1" : "")).then(function (r) { sp.mods = r }, function () {}) }
    function loadNet() { return Store.get("/network").then(function (r) { sp.netInfo = r }, function () {}) }
    function loadBundle() { return Store.get("/setup/bundle").then(function (r) { sp.bundle = r }, function () {}) }
    Component.onCompleted: { loadApp(); loadLive(); loadMods(false); loadNet(); loadBundle(); if (!Store.update) Store.checkUpdates(false) }
    Timer { interval: 1200; repeat: true; running: (!!sp.bundle && sp.bundle.running) || (!!sp.app && !!sp.app.job && sp.app.job.state === "running")
        onTriggered: { if (sp.bundle && sp.bundle.running) sp.loadBundle(); if (sp.app && sp.app.job && sp.app.job.state === "running") sp.loadApp() } }

    // ── Updates ────────────────────────────────────────────────────────────────────────────────────────────────────
    SettingsGroup { title: "Updates"; objectName: "setupUpdates"; anchor: "group:updates"
        sub: "Form Studio looks for a newer version once a day, from public release information on GitHub. Nothing is downloaded until you choose."
        SettingsRows { sheet: sp.sheet; rows: sp.sheet ? sp.sheet.rowsOf("updates", function (r) { return r.key.indexOf("network.") !== 0 }) : [] }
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
                        : Store.update && Store.update.enabled === false ? (Store.update.off_by === "env" ? "Update checks are off for this run: the environment says so (FORM_NO_UPDATE_CHECK)." : "Update checks are off: turn them on above.") : "Looked for once a day, from public release information on GitHub." } }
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
                Btn { objectName: "setupCheckUpdates"; readonly property string settingsAnchor: "act:check-updates"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check now"; visible: !(sp.app && sp.app.pending)
                    onClicked: run(function () { return Store.checkUpdates(true).then(function (u) {
                        if (u && u.available) { if (!(sp.app && sp.app.packaged)) { Store.updateHidden = false; Store.openSheet("update") } }
                        else if (u && u.held) Store.toast("Not yet for this copy", u.held.text)
                        else if (u && !u.enabled) Store.updatesOff(u)
                        else if (u && u.latest) Store.toast("Form Studio " + u.current + " is up to date")
                        else Store.toast("Could not reach GitHub", "Nothing changed. Try again later.") }) }) } } }
        // the moment before the app closes for an update: it opens again by itself, so nobody waits on an empty screen
        Note { objectName: "setupClosingNotice"; width: parent.width; kind: "blue"; visible: sp.closingNotice !== ""
            title: "Form Studio opens again by itself"; text: sp.closingNotice }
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
        Plate { objectName: "setupLive"; readonly property string settingsAnchor: "act:live"; visible: !!sp.live
            Line { title: "Form Studio Live"; dot: sp.live && sp.live.source === "live" ? Theme.datum : Theme.ink3
                line: !sp.live ? "" : (sp.live.line || "Bundled guidance is in use.") + " Signed guidance and fixes for known errors, checked once a day; nothing about you is sent."
                Btn { objectName: "setupLiveCheck"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check now"; visible: !!sp.live && sp.live.enabled
                    onClicked: run(function () { return Store.post("/live/refresh", {}).then(function (r) { sp.live = r; liveAgain.restart() }, Store.fail) }) }
                Timer { id: liveAgain; interval: 4000; onTriggered: sp.loadLive() } } }
    }
    SettingsGroup { title: "Module updates"; anchor: "group:module-updates"
        sub: "The app and its modules update separately. A module changes only when the lock for this version allows it and the compatibility list says it works; an older Form Studio keeps its own."
        Plate { objectName: "setupModuleUpdates"
            Line { title: "Modules"; dot: sp.mods && sp.mods.allowed && sp.mods.allowed.length ? Theme.datum : Theme.pass
                line: !sp.mods ? "Reading…" : !sp.mods.offered ? "The modules this version pins (" + sp.mods.using + ") are the newest it may use."
                    : sp.mods.allowed.length ? F.plural(sp.mods.allowed.length, "module") + " in " + sp.mods.offered + " " + (sp.mods.allowed.length === 1 ? "is" : "are") + " known to work with this version."
                    : sp.mods.offered + " is out; nothing in it is known yet to work with this version, so nothing changes."
                Btn { small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"; onClicked: run(function () { return sp.loadMods(true) }) }
                Btn { objectName: "setupAcceptModules"; small: true; text: "Take them"; visible: !!sp.mods && !!sp.mods.allowed && sp.mods.allowed.length > 0
                    onClicked: Store.post("/updates/modules/accept", {}).then(function (r) { Store.toast(r.message, ""); sp.loadMods(false); Store.checkSoftware() }, Store.fail) }
                Btn { small: true; kind: "quiet"; text: "Go back"; visible: !!sp.mods && !!sp.mods.accepted
                    onClicked: Store.post("/updates/modules/revert", {}).then(function () { sp.loadMods(false); Store.checkSoftware() }, Store.fail) } }
            Repeater { model: sp.mods ? sp.mods.changes : []
                Line { required property var modelData; title: (function (it) { return !it ? modelData.label : it.module ? it.module.label : it.label })(Store.softwareItem(modelData.id)); ring: !modelData.allowed; dot: modelData.allowed ? Theme.datum : "transparent"
                    value: modelData.from + " → " + modelData.to; line: modelData.allowed ? "Works with this version" : modelData.why } } }
    }
    SettingsGroup { title: "Security advisories"; anchor: "group:advisories"
        sub: "For the libraries of the modules installed here, from the open vulnerability database (osv.dev). Looked up only when you ask."
        Plate { objectName: "setupAdvisories"
            Line { title: !sp.adv ? "Not looked up yet" : sp.adv.error ? "Could not look them up" : sp.adv.items.length ? F.plural(sp.adv.items.length, "advisory").replace("advisorys", "advisories") + " to read" : "None affect the versions in use"; dot: sp.adv && sp.adv.items.length ? Theme.amber : sp.adv ? Theme.pass : "transparent"; ring: !sp.adv
                line: !sp.adv ? "Package names and versions are sent, nothing about this computer."
                    : sp.adv.error ? sp.adv.error : sp.adv.items.length ? "They affect versions in use here; each says what fixes it." : F.plural(sp.adv.looked_up || 0, "package") + " looked up " + F.ago(sp.adv.checked) + "."
                Btn { objectName: "setupLookAdvisories"; small: true; kind: "quiet"; icon: "shield_check"; text: sp.adv ? "Look again" : "Look up"
                    onClicked: run(function () { return Store.get("/updates/advisories?force=1").then(function (r) { sp.adv = r }, Store.fail) }) } }
            Repeater { model: sp.adv ? sp.adv.items : []
                Line { required property var modelData; title: modelData.package + " " + modelData.version + "  ·  " + modelData.id; dot: Theme.amber
                    line: modelData.summary + "  " + modelData.action_text; value: modelData.severity
                    Btn { small: true; kind: modelData.action === "update" ? "primary" : "quiet"; visible: modelData.action === "update"; text: "Update to fix"
                        onClicked: { Store.updateHidden = false; Store.openSheet("update") } } } } }
    }

    // ── Offline ────────────────────────────────────────────────────────────────────────────────────────────────────
    FolderDialog { id: importDlg; title: "Choose the folder or USB drive that holds the bundle"
        onAccepted: Store.post("/setup/bundle/import", { path: sp.sheet.localPath(selectedFolder) }).then(function (r) {
            Store.toast("Imported " + F.plural(r.imported, "file") + " (" + sp.size(r.bytes) + ")", r.note); sp.loadBundle(); Store.checkSoftware() }, Store.fail) }
    FolderDialog { id: makeDlg; title: "Choose where to write the bundle"
        onAccepted: Store.post("/setup/bundle/make", { out: sp.sheet.localPath(selectedFolder), target: "plan" }).then(function (r) { sp.bundle = r }, Store.fail) }
    SettingsGroup { title: "Offline"; objectName: "setupOffline"; anchor: "group:offline"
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
    SettingsGroup { title: "Network"; objectName: "setupNetwork"; anchor: "group:network"
        sub: "On a company network: the system's proxy and certificates are used as they are. Name a proxy or your company's CA certificate only when downloads fail."
        Plate {
            Line { objectName: "setupNetworkStatus"; title: !sp.netInfo ? "Reading…" : sp.netInfo.proxy.source === "none" ? "Direct, no proxy" : "Proxy " + sp.netInfo.proxy.url
                dot: sp.netTest ? (sp.netTest.ok ? Theme.pass : Theme.amber) : Theme.ink3
                lineColor: sp.netTest && !sp.netTest.ok ? Theme.amber : Theme.ink3
                line: sp.netTest ? sp.netTest.message : !sp.netInfo ? "" : (sp.netInfo.proxy.source === "none" ? "" : "From " + ({ settings: "the setting below", environment: "HTTPS_PROXY", system: "the system's settings" })[sp.netInfo.proxy.source] + ".  ")
                      + "Certificates: " + sp.netInfo.trust.text + "." + (sp.netInfo.problems.length ? "  " + sp.netInfo.problems[0] : "") + (sp.netInfo.fallback ? "  " + sp.netInfo.fallback : "")
                Btn { objectName: "setupNetworkTest"; readonly property string settingsAnchor: "act:network-test"; small: true; kind: "quiet"; icon: "globe"; text: "Test"
                    onClicked: run(function () { return Store.post("/network/test", {}).then(function (r) { sp.netTest = r; sp.loadNet() }, Store.fail) }) } } }
        SettingsRows { sheet: sp.sheet; rows: sp.sheet ? sp.sheet.rowsOf("updates", function (r) { return r.key.indexOf("network.") === 0 }) : [] }
    }
}
