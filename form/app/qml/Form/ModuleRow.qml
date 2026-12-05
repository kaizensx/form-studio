import QtQuick
import FormNative
import "F.js" as F

// One installable thing on Settings › Modules: a module, an app on this computer or a slicer, in the row grammar of
// StateRow. `r` is its row of GET /api/install (form/installer.py survey), with `state`, `reason` and `installed_by`
// from installer.row_state: the one reading of where it stands.
//
//   state         the Tag                 the one action        the detail behind the chevron
//   in_app        In the app              none                  what it gives, licence
//   missing       Not installed           Install               what it adds, its size, the commands an install runs
//   installing    Installing 40%          Cancel                the log under the row
//   failed        Did not install         Retry                 the reason; the log and "How to do it by hand"
//   installed     Installed / Switched off none                 Use in Form Studio, location, version, Remove…
//   update        Update available        Update                the versions
//   own           Your copy               none                  Form Studio's tested copy or my own copy; the path
//
// A non-commercial module asks once, on its row, before anything starts. Remove deletes only what Form Studio
// downloaded and says how much; a program the person installed says so, and how to remove it themselves.
StateRow {
    id: mr
    property var r: ({ id: "", label: "", why: "", state: "", reason: "", installed_by: "", use: null, module: null, program: null, methods: [] })
    property var sheet: null                 // the Settings sheet: the path rows edit studio.toml through its Save bar
    readonly property var m: r.module || null
    readonly property var prog: r.program || null
    readonly property var step: Store.installStep(r.id)
    readonly property bool starting: Store.installStarting !== "" && Store.installStarting === r.id
    readonly property bool queued: starting || (Store.installing && !!step && ["running", "waiting", "downloading", "needs_user"].indexOf(step.state) >= 0)
    readonly property bool failed: !queued && !!step && step.state === "failed"
    readonly property bool hosts: Store.installFrom === r.id && !!Store.installJob     // its own install: the log is here
    readonly property string st: r.state || ""
    readonly property bool has: ["installed", "in_app", "update", "own", "attention"].indexOf(st) >= 0
    readonly property bool used: !r.use || Store.useOn(r)
    readonly property string size: m && m.size ? m.size : prog && prog.size ? prog.size : ""
    readonly property bool canInstall: !!r.installable && (st === "missing" || st === "update")
    // the path a program is found at, edited here instead of on a page of its own
    readonly property string pathKey: ({ openscad: "cad.openscad", blender: "blender.app", freecad: "cad.freecad", kicad: "cad.kicad_cli" })[r.id] || ""
    readonly property var ownCopy: prog && prog.own ? prog.own : null
    readonly property bool twoCopies: !!prog && !!prog.pinned && prog.pinned.available && !!ownCopy
    property bool asking: false              // the licence line is showing
    property bool removing: false            // the Remove question is showing
    sid: r.id
    anchor: "sw:" + r.id
    objectName: "moduleRow"
    moreName: "moduleMore"
    name: m ? m.label : r.label
    line: m ? m.purpose : mr.firstSentence(r.why)
    meta: st === "in_app" || r.installed_by === "you" ? "" : size
    tip: r.about && r.about !== mr.line ? r.about : ""
    busy: queued
    tag: starting ? "Starting" : queued ? mr.progress(step) : failed ? "Did not install"
       : st === "in_app" ? "In the app" : st === "installed" ? (used ? "Installed" : "Switched off")
       : st === "update" ? "Update available" : st === "own" ? (used ? "Your copy" : "Switched off")
       : st === "attention" ? "Needs attention" : st === "unavailable" ? "Not for this computer"
       : st === "not_needed" ? "Not needed" : "Not installed"
    tagTint: queued ? Theme.datum : failed ? Theme.signal : (st === "installed" || st === "own") && used ? Theme.pass
           : st === "update" || st === "attention" ? Theme.amber : Theme.ink2
    dot: queued ? Theme.datum : failed ? Theme.signal : st === "update" || st === "attention" ? Theme.amber
       : has && used ? Theme.pass : "transparent"
    ring: !queued && !failed && !(has && used) && st !== "update" && st !== "attention"

    function firstSentence(s) {
        var t = String(s || "").replace(/^Optional[^:]*:\s*/, "").replace(/\s*\([^)]*\)/g, "")
        var cut = t.search(/\.\s/); if (cut > 0) t = t.slice(0, cut)
        return t.replace(/\.\s*$/, "") }
    function progress(s) {
        if (!s) return "Waiting"
        if (s.state === "downloading") return "Downloading " + Math.max(0, s.progress) + "%"
        if (s.state === "running") return "Installing" + (s.progress >= 0 ? " " + s.progress + "%" : "")
        if (s.state === "needs_user") return "Waiting for you"
        return "Waiting" }
    function install() { if (r.noncommercial && st !== "update") asking = true; else Store.installRow(r.id, mr) }
    // the person's own installation: Form Studio never removes it, and says how they can, in a box that folds out
    // under the row's buttons (it was a toast, gone before it was read, and hidden behind the sheet)
    property bool removeHowOpen: false
    function howToRemove() { open = true; removeHowOpen = !removeHowOpen }
    function removeSteps() {
        var p = Bridge.platform, n = mr.name
        return p === "darwin" ? "To remove " + n + ": quit it, then drag it from its folder (" + (ownCopy ? ownCopy.where : "Applications") + ") to the Bin. Form Studio then stops finding it."
            : p.indexOf("win") === 0 ? "To remove " + n + ": in Windows, open Installed apps (in the Windows settings), find " + n + " and choose Uninstall."
            : "To remove " + n + ": use the package manager you installed it with (apt, dnf, flatpak, snap…)." }
    function setOwn(on) {
        var v = ({}); v[ownCopy.key] = on
        return Store.saveConfig(v, true).then(function (res) {
            if (!res) return null
            Store.toast(on ? "Form Studio now runs your own copy" : "Form Studio runs its tested copy again",
                        on ? "Yours may be another version than the one Form Studio was tested with." : "Version " + prog.pinned.version + ", in Form Studio's folder.")
            return Store.checkSoftware() }) }
    function pickCopy(v) {
        if (v === "own") return setOwn(true)
        if (prog.pinned.installed) return setOwn(false)
        Store.installRow(r.id, mr)               // the tested copy is not here yet: installing it is the choice
        return null }

    // ── the one action ──
    action: [
        Btn { objectName: "moduleCancel"; readonly property string sid: mr.r.id; visible: mr.queued && mr.hosts; small: true; kind: "quiet"; text: "Cancel"
            tip: "Stops the install. Nothing half-installed is kept."; onClicked: Store.cancelInstall() },
        Btn { objectName: "moduleRetry"; readonly property string sid: mr.r.id; visible: mr.failed && !!mr.r.installable; small: true; icon: "refresh_cw"; text: "Retry"
            enabled: !Store.installing; onClicked: Store.installRow(mr.r.id, mr) },
        Btn { objectName: "moduleInstall"; readonly property string sid: mr.r.id; small: true
            visible: !mr.queued && !mr.failed && !mr.asking && mr.canInstall
            text: mr.st === "update" ? "Update" : "Install"; enabled: !Store.installing
            tip: mr.st === "update" ? "Installs the version this Form Studio was tested with, then replaces the old one"
                                    : "Every file is checked before it is used; the log shows each step"
            onClicked: mr.install() },
        Btn { objectName: "moduleGet"; readonly property string sid: mr.r.id; small: true; kind: "quiet"; icon: "external_link"; text: "Download page"
            visible: !mr.queued && !mr.failed && mr.st === "missing" && !mr.r.installable && !!mr.r.manual && !(mr.m && mr.m.kind === "builtin")
            tip: "Form Studio cannot install it here; its own page can"; onClicked: Bridge.openLink(mr.r.manual) }
    ]

    // ── what belongs to the row while it lasts ──
    below: [
        Txt { objectName: "moduleReason"; readonly property string sid: mr.r.id; width: parent ? parent.width : 0; kind: "fine"
            visible: text !== "" && !mr.queued && !mr.failed && ["missing", "unavailable", "attention", "not_needed"].indexOf(mr.st) >= 0
            color: mr.st === "attention" ? Theme.amber : Theme.ink3; text: mr.r.reason || "" },
        Txt { objectName: "moduleFailed"; readonly property string sid: mr.r.id; width: parent ? parent.width : 0; kind: "fine"; color: Theme.signal
            visible: mr.failed && !mr.hosts
            text: mr.failed ? "Did not install: " + (mr.step.message || "it did not finish") + ". Nothing was changed; Retry tries again." : "" },
        // a non-commercial module: one line, then Install accepts it
        Row { visible: mr.asking; spacing: 10
            Txt { kind: "fine"; tone: 2; anchors.verticalCenter: parent.verticalCenter
                text: "Non-commercial use only. Installing accepts its licence (Settings › About › Licences)." }
            Btn { objectName: "moduleAccept"; readonly property string sid: mr.r.id; small: true; kind: "primary"; text: "Accept and install"
                onClicked: { mr.asking = false; Store.installRow(mr.r.id, mr) } }
            Btn { small: true; kind: "quiet"; text: "Cancel"; onClicked: mr.asking = false } },
        // the log of the install this row started (made only while it is this row's)
        Loader { objectName: "rowInstallLog"; readonly property string sid: mr.r.id; width: parent ? parent.width : 0
            active: mr.hosts; visible: active; sourceComponent: InstallLog { place: mr.r.id } }
    ]

    // ── the detail ──
    Txt { objectName: "moduleAbout"; readonly property string sid: mr.r.id; width: parent ? parent.width : 0; tone: 2; font.pixelSize: 12; lineHeight: 1.3
        visible: text !== "" && text !== mr.line; text: mr.r.about || mr.r.why || "" }
    Txt { width: parent ? parent.width : 0; kind: "fine"; visible: !!mr.r.gives && mr.r.gives !== mr.line && mr.r.gives !== mr.r.about; textFormat: Text.StyledText; color: Theme.ink2
        text: mr.r.gives ? "<font color='" + Theme.ink3 + "'>What it gives you</font>&nbsp;&nbsp;" + String(mr.r.gives).replace(/&/g, "&amp;").replace(/</g, "&lt;") : "" }
    // Use in Form Studio: installed is one thing, used is another
    Rectangle { objectName: "moduleUsePanel"; readonly property string sid: mr.r.id; visible: mr.has && !!mr.r.use
        width: parent ? parent.width : 0; height: useCol.implicitHeight + 22; radius: Theme.rMd
        color: mr.used ? Theme.alpha(Theme.datum, Theme.dark ? 0.06 : 0.055) : Theme.alpha(Theme.lineBase, 0.025)
        border.color: mr.used ? Theme.alpha(Theme.datum, 0.3) : Theme.rule
        Behavior on color { Tint {} }
        Column { id: useCol; x: 14; y: 11; width: parent.width - 28 - useSw.width - 16; spacing: 3
            Row { spacing: 8
                Txt { text: "Use in Form Studio"; font.weight: Theme.wMedium }
                Txt { objectName: "moduleUseWord"; kind: "fine"; font.weight: Theme.wMedium; anchors.verticalCenter: parent.verticalCenter
                    color: mr.used ? Theme.datum : Theme.ink3; text: mr.used ? "On" : "Off: installed, never called" }
                Txt { kind: "fine"; mono: true; tone: 3; text: "Applies at once"; anchors.verticalCenter: parent.verticalCenter } }
            Txt { kind: "fine"; tone: 2; width: parent.width; text: mr.r.use ? mr.r.use.effect : "" }
            Txt { kind: "fine"; tone: 3; width: parent.width; visible: !!mr.r.use && !!mr.r.use.locked_by
                text: mr.r.use ? "Set for this run by " + mr.r.use.locked_by + ". That wins until Form Studio restarts without it." : "" } }
        Toggle { id: useSw; objectName: "moduleUse"; readonly property string sid: mr.r.id
            anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
            checked: mr.used; enabled: !(mr.r.use && mr.r.use.locked_by) && !Store.installing
            onToggled: function (on) { Store.setUse(mr.r, on) } } }
    // which copy runs: the one Form Studio was tested with, or the person's own
    Column { objectName: "moduleCopy"; readonly property string sid: mr.r.id; visible: mr.twoCopies; width: parent ? parent.width : 0; spacing: 6
        Row { spacing: 12
            Txt { text: "Runs"; font.weight: Theme.wMedium; anchors.verticalCenter: parent.verticalCenter }
            Seg { objectName: "moduleCopyPick"; readonly property string sid: mr.r.id; enabled: !Store.installing
                value: !mr.twoCopies ? "" : !mr.prog.pinned.installed ? "own" : mr.ownCopy.on ? "own" : "tested"
                model: [{ value: "tested", text: mr.twoCopies && !mr.prog.pinned.installed ? "Form Studio's tested copy · install" : "Form Studio's tested copy" },
                        { value: "own", text: "My own copy" }]
                onPicked: function (v) { mr.pickCopy(v) } } }
        Txt { objectName: "ownCopyNote"; readonly property string sid: mr.r.id; kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.WordWrap
            text: !mr.twoCopies ? "" : "Yours: " + (mr.ownCopy.version || "its version is not reported") + " in " + (mr.ownCopy.where || mr.ownCopy.path)
                  + ". Tested: " + mr.prog.pinned.version + (mr.prog.pinned.installed ? ", installed in Form Studio's folder." : ", not installed" + (mr.size ? " (" + mr.size + ")." : "."))
                  + (mr.prog.compat && mr.prog.compat.listed ? " " + (mr.ownCopy.on || !mr.prog.pinned.installed ? mr.prog.compat.text : mr.prog.compat.pinned_text) : "") } }
    // where the program is, when Form Studio should look somewhere else
    SettingsRows { visible: mr.pathKey !== "" && !!mr.sheet && rows.length > 0; sheet: mr.sheet
        rows: mr.pathKey !== "" && mr.sheet ? mr.sheet.rowsOf("software", function (x) { return x.key === mr.pathKey }) : [] }
    // the facts: where it is, its version, its licence
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; visible: text !== ""; wrapMode: Text.WordWrap
        text: [mr.has && mr.r.detail && mr.st !== "attention" ? mr.r.detail : "", mr.r.version ? "Version " + mr.r.version : "",
               mr.size && mr.st !== "in_app" ? "Size " + mr.size : ""].filter(function (x) { return x }).join("   ·   ") }
    Txt { width: parent ? parent.width : 0; kind: "fine"; visible: !!mr.r.licence; color: mr.r.noncommercial ? Theme.amber : Theme.ink3
        text: "Licence: " + (mr.r.licence || "") + (mr.r.noncommercial && !/non-commercial/i.test(mr.r.licence || "") ? " (non-commercial use only)" : "") }
    Txt { objectName: "moduleCompat"; readonly property string sid: mr.r.id; width: parent ? parent.width : 0; kind: "fine"
        visible: text !== "" && !mr.twoCopies; color: Theme.ink3; wrapMode: Text.WordWrap
        text: mr.m && mr.m.compat && mr.m.compat.listed ? (mr.st === "own" ? mr.m.compat.text : mr.m.compat.pinned_text) : "" }
    // the exact commands, before anything runs
    Rectangle { visible: mr.canInstall && !!mr.r.plan && mr.r.plan.commands.length > 0 && mr.r.plan.kind !== "login"
        width: parent ? parent.width : 0; height: cmds.implicitHeight + 16; radius: Theme.rSm; color: Theme.well; border.color: Theme.rule
        Txt { id: cmds; x: 10; y: 8; width: parent.width - 20; mono: true; font.pixelSize: 11; tone: 2; wrapMode: Text.WrapAnywhere
            text: mr.r.plan ? mr.r.plan.commands.map(function (c) { return (mr.r.plan.kind === "action" ? "" : "$ ") + c }).join("\n") : "" } }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 2; visible: mr.r.installed_by === "you" && mr.st !== "attention"
        text: "Installed by you. Form Studio does not remove it." }
    Flow { width: parent ? parent.width : 0; spacing: 8; visible: !mr.removing
        Btn { objectName: "moduleRemove"; readonly property string sid: mr.r.id; small: true; kind: "quiet"; icon: "trash_2"; text: "Remove…"
            visible: !!mr.r.removable && mr.has && !mr.queued; enabled: !Store.installing
            tip: "Deletes what Form Studio downloaded for it. You can install it again any time."; onClicked: mr.removing = true }
        Btn { objectName: "moduleHowRemove"; readonly property string sid: mr.r.id; small: true; kind: "quiet"; icon: mr.removeHowOpen ? "chevron_up" : "trash_2"
            text: "How to remove"; active: mr.removeHowOpen
            visible: mr.r.installed_by === "you" && mr.has && !mr.r.removable; onClicked: mr.howToRemove() }
        Btn { small: true; kind: "quiet"; icon: "external_link"; text: "How to do it by hand"
            visible: mr.canInstall && !!mr.r.manual; onClicked: Bridge.openLink(mr.r.manual) }
        Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Project page"; visible: !!mr.r.homepage && mr.has
            onClicked: Bridge.openLink(mr.r.homepage) } }
    RemoveHow { objectName: "moduleRemoveHow"; sid: mr.r.id; visible: mr.removeHowOpen && mr.r.installed_by === "you" && mr.has
        label: mr.name; lead: mr.removeSteps(); url: mr.r.homepage || ""; onClose: mr.removeHowOpen = false }
    // Remove asks once: what goes, and that designs stay
    Rectangle { objectName: "moduleRemoveConfirm"; readonly property string sid: mr.r.id; visible: mr.removing
        width: parent ? parent.width : 0; height: rmc.implicitHeight + 22; radius: Theme.rMd; color: Theme.well; border.color: Theme.rule2
        Column { id: rmc; x: 12; y: 11; width: parent.width - 24; spacing: 9
            Txt { kind: "fine"; tone: 2; width: parent.width
                text: "Removes " + (mr.size ? mr.size + " that " : "what ") + "Form Studio downloaded for " + mr.name + ". Your designs are not affected, and you can install it again any time." }
            Row { spacing: 8
                Btn { objectName: "moduleRemoveAccept"; small: true; kind: "danger"; icon: "trash_2"; text: "Remove"
                    onClicked: run(function () { return Store.removeSoftware(mr.r.id).then(function () { mr.removing = false }) }) }
                Btn { small: true; kind: "quiet"; text: "Cancel"; onClicked: mr.removing = false } } } }
}
