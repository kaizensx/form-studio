import QtQuick
import FormNative

// Settings › Modules: every module by its neutral name (form/modules/registry.py), one row each. A row says what the
// module adds, its size on this computer, where it stands (Not installed, Installing 40%, Ready, Needs update to the
// pinned version) and the one thing to do about it: Install, Update or Remove. A module that is installed and has a
// "Use in Form Studio" switch shows it. A non-commercial module asks once, on its row, before it installs.
// The rows come from the installer survey (GET /api/install, row.module); licences are under Settings › About.
Column {
    id: mp
    objectName: "modulesPanel"
    width: parent ? parent.width : 0
    spacing: 22
    property var glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)
    property string confirming: ""           // the non-commercial row whose licence line is showing
    property string removing: ""             // the row whose Remove question is showing
    readonly property var rows: Store.software ? Store.software.software.filter(function (r) { return !!r.module }) : []
    readonly property var byId: { var o = ({}); mp.rows.forEach(function (r) { o[r.id] = r }); return o }
    readonly property var blank: ({ id: "", label: "", why: "", status: "info", installable: false, use: null, manual: "",
                                    module: { state: "", label: "", purpose: "", group: "", kind: "", size: "" } })
    readonly property var groups: [
        { id: "modules", title: "Modules", sub: "Each adds one thing to Form Studio. Every file is pinned and checked before it is used; nothing is installed until you choose Install." },
        { id: "slicing", title: "Slicing", sub: Store.printOn ? "Only for 3D printing. One slicing module is enough: pick the one for your printer." : "Only for 3D printing, which is off. Turn it on under General." }]
    function stateText(r, step) {
        if (step && step.state === "downloading") return "Downloading " + Math.max(0, step.progress) + "%"
        if (step && step.state === "running") return "Installing" + (step.progress >= 0 ? " " + step.progress + "%" : "…")
        if (step && step.state === "waiting") return "Waiting"
        if (step && step.state === "failed") return "Did not install"
        var s = r.module.state
        return s === "ready" ? (r.module.kind === "builtin" ? "In the app" : "Ready") : s === "update" ? "Needs update"
             : s === "own" ? "Your own copy" : s === "unavailable" ? "Not for this computer" : "Not installed" }
    function stateTint(r) {
        var s = r.module.state
        return s === "ready" ? Theme.pass : s === "update" || s === "own" ? Theme.amber : "transparent" }
    // programs installed both ways: Form Studio's tested copy runs unless the person picks their own
    readonly property var owns: Store.software ? Store.software.software.filter(function (r) {
        return !!r.program && !!r.program.own && !!r.program.pinned && r.program.pinned.installed }) : []
    function ownNote(o) {
        var differs = !!o.version && !!o.tested && o.version.indexOf(o.tested) < 0
        return "Yours: " + (o.version || "its version is not reported") + "  ·  in " + (o.where || o.path)
             + (differs ? "  ·  not the version Form Studio was tested with (" + o.tested + ")" : "") }
    // the compatibility watch's verdict for the copy that runs (form/modules/compat.py); nothing while there is no list
    function compatText(m) {
        var c = m ? m.compat : null
        if (!c || !c.listed) return ""
        return (m.state === "own" || (m.own && m.own.on)) ? c.text : c.pinned_text }
    function compatBad(m) {
        var c = m ? m.compat : null
        return !!c && c.action === "offer_pinned" && (m.state === "own" || (!!m.own && m.own.on)) }
    function setOwn(r, on) {
        var v = ({}); v[r.program.own.key] = on
        return Store.saveConfig(v, true).then(function (res) {
            if (!res) return null
            Store.toast(on ? "Form Studio now runs your own copy" : "Form Studio runs its tested copy again",
                        on ? "Yours may be another version than the one Form Studio was tested with." : "Version " + r.program.pinned.version + ", in Form Studio's folder.")
            return Store.checkSoftware() }) }

    Row { spacing: 8
        Btn { objectName: "modulesCheck"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Check again"; busy: Store.softwareChecking; enabled: !Store.installing
            onClicked: Store.checkSoftware() }
        Btn { visible: Store.installing; small: true; kind: "quiet"; icon: "x"; text: "Cancel"; onClicked: Store.cancelInstall() } }

    Repeater {
        model: mp.groups
        Column {
            id: grp
            required property var modelData
            readonly property var list: mp.rows.filter(function (r) { return r.module.group === grp.modelData.id })
            // made once per id: a new read of the software list updates the rows in place (see SetupList)
            readonly property string sig: list.map(function (r) { return r.id }).join("|")
            readonly property var keys: sig === "" ? [] : sig.split("|")
            width: mp.width; spacing: 10; visible: list.length > 0
            Column { width: parent.width; spacing: 3
                Txt { text: grp.modelData.title; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
                Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860); text: grp.modelData.sub } }
            Column { width: parent.width
                Repeater { model: grp.keys
                    Rectangle { id: row; required property string modelData; required property int index
                        readonly property var r: mp.byId[modelData] || mp.blank
                        readonly property var m: r.module
                        readonly property var step: Store.installStep(r.id)
                        readonly property bool starting: Store.installStarting !== "" && Store.installStarting === r.id
                        readonly property bool queued: starting || !!step && (step.state === "running" || step.state === "waiting")
                        readonly property bool hosts: Store.installFrom === r.id && !!Store.installJob     // its log is under it
                        readonly property bool ready: m.state === "ready"
                        readonly property bool asking: mp.confirming === r.id
                        readonly property bool removingThis: mp.removing === r.id
                        readonly property real sizeW: mp.width < 760 ? 0 : 92
                        readonly property real stateW: 132
                        readonly property real actW: 176
                        objectName: "moduleRow"; readonly property string sid: r.id
                        readonly property real baseH: Math.max(52, Math.ceil(txts.implicitHeight) + 16)
                        readonly property real askH: asking || removingThis ? 30 : 0
                        width: grp.width; height: baseH + askH + (rlog.active ? rlog.height + 14 : 0); radius: 12; color: index % 2 === 0 ? mp.glass3 : "transparent"
                        Rectangle { x: 13; y: 22; width: 7; height: 7; radius: 3.5; color: mp.stateTint(row.r)
                            border.width: row.ready || row.m.state === "update" ? 0 : 1.5; border.color: Theme.ink3 }
                        Column { id: txts; x: 34; y: 8; width: parent.width - x - row.sizeW - row.stateW - row.actW - 24; spacing: 2
                            Txt { width: parent.width; text: row.m.label; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                            Txt { width: parent.width; tone: 2; font.pixelSize: 12; text: row.m.purpose; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 1.0 }
                            Txt { objectName: "moduleCompat"; readonly property string sid: row.r.id; width: parent.width; font.pixelSize: 11
                                visible: text !== ""; text: mp.compatText(row.m); color: mp.compatBad(row.m) ? Theme.amber : Theme.ink3
                                wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 1.0 } }
                        MouseArea { id: rm; x: 0; width: parent.width - row.actW - 12; height: row.baseH; hoverEnabled: true }
                        Tip { show: rm.containsMouse; text: row.r.about || row.m.purpose }
                        Txt { visible: row.sizeW > 0; x: parent.width - row.actW - row.stateW - row.sizeW - 12; y: 18; width: row.sizeW - 8
                            mono: true; tone: 2; font.pixelSize: 11; text: row.m.size || ""; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                        Row { x: parent.width - row.actW - row.stateW - 12; y: 16; width: row.stateW; spacing: 6
                            Spinner { visible: row.queued; size: 12; anchors.verticalCenter: parent.verticalCenter }
                            Txt { objectName: "moduleState"; kind: "fine"; anchors.verticalCenter: parent.verticalCenter
                                color: row.m.state === "update" && !row.queued ? Theme.amber : row.ready || row.queued ? Theme.ink2 : Theme.ink3
                                text: row.starting ? "Starting…" : mp.stateText(row.r, row.step) } }
                        Row { anchors.right: parent.right; anchors.rightMargin: 12; y: 13; spacing: 8; layoutDirection: Qt.RightToLeft
                            Btn { objectName: "moduleInstall"; readonly property string sid: row.r.id; small: true
                                visible: !row.queued && !row.asking && row.r.installable && (row.m.state === "missing" || row.m.state === "update" || row.m.state === "own")
                                text: row.m.state === "update" ? "Update" : row.m.state === "own" ? "Install tested" : "Install"; enabled: !Store.installing
                                tip: row.m.state === "update" ? "Installs the version this Form Studio pins, then replaces the old one"
                                   : row.m.state === "own" ? "Installs the version Form Studio was tested with into its own folder; your copy stays as it is"
                                   : "Every file is checked before it is used; the log shows each step"
                                onClicked: { if (row.r.noncommercial && row.m.state !== "update") mp.confirming = row.r.id; else Store.installRow(row.r.id, row) } }
                            Btn { objectName: "moduleRemove"; readonly property string sid: row.r.id; small: true; kind: "quiet"
                                visible: !row.queued && row.ready && !!row.r.removable && !row.removingThis; text: "Remove"; enabled: !Store.installing
                                tip: "Deletes what Form Studio downloaded for it. Install it again any time."
                                onClicked: mp.removing = row.r.id }
                            Toggle { objectName: "moduleUse"; readonly property string sid: row.r.id; anchors.verticalCenter: parent.verticalCenter
                                visible: !row.queued && (row.ready || row.m.state === "own") && !!row.r.use; checked: Store.useOn(row.r); enabled: !(row.r.use && row.r.use.locked_by) && !Store.installing
                                onToggled: function (on) { Store.setUse(row.r, on) } }
                            // a download page, for what Form Studio cannot install itself; never for a module inside the app
                            Btn { objectName: "moduleGet"; readonly property string sid: row.r.id; small: true; kind: "quiet"
                                visible: !row.queued && row.m.state === "missing" && !row.r.installable && !!row.r.manual && row.m.kind !== "builtin"
                                icon: "external_link"; text: "Get it"; tip: "Opens its download page"; onClicked: Bridge.openLink(row.r.manual) } }
                        // a non-commercial module: one line, then Install
                        Row { visible: row.asking; x: 34; y: row.baseH - 2; spacing: 10
                            Txt { kind: "fine"; tone: 2; anchors.verticalCenter: parent.verticalCenter
                                text: "Non-commercial use only. Installing accepts its licence (Settings › About › Licences)." }
                            Btn { objectName: "moduleAccept"; small: true; kind: "primary"; text: "Accept and install"
                                onClicked: { mp.confirming = ""; Store.installRow(row.r.id, row) } }
                            Btn { small: true; kind: "quiet"; text: "Cancel"; onClicked: mp.confirming = "" } }
                        // Remove asks once: what goes, and that designs stay
                        Row { objectName: "moduleRemoveConfirm"; readonly property string sid: row.r.id; visible: row.removingThis; x: 34; y: row.baseH - 2; spacing: 10
                            Txt { kind: "fine"; tone: 2; anchors.verticalCenter: parent.verticalCenter
                                text: "Deletes what Form Studio downloaded for it. Your designs are not affected." }
                            Btn { objectName: "moduleRemoveAccept"; small: true; kind: "danger"; text: "Remove"
                                onClicked: { mp.removing = ""; Store.removeSoftware(row.r.id) } }
                            Btn { small: true; kind: "quiet"; text: "Cancel"; onClicked: mp.removing = "" } }
                        // the log of the install this row started, under the row (made only while it is this row's)
                        Loader { id: rlog; objectName: "rowInstallLog"; readonly property string sid: row.r.id
                            x: 34; y: row.baseH + row.askH; width: parent.width - 34 - 14; active: row.hosts; visible: active
                            sourceComponent: InstallLog { place: row.r.id } } } } } } }
    // "Use my own copy": a second switch for a program that is here twice, the tested copy and the person's own
    Column {
        id: own
        objectName: "ownCopies"
        width: mp.width; spacing: 10; visible: mp.owns.length > 0
        Column { width: parent.width; spacing: 3
            Txt { text: "Your own copies"; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
            Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860)
                text: "Form Studio runs the version it was tested with, from its own folder. You can run the copy you installed yourself instead; it is left as it is either way." } }
        Column { width: parent.width
            Repeater { model: mp.owns
                Rectangle { id: orow; required property var modelData; required property int index
                    readonly property var r: modelData
                    readonly property var o: r.program.own
                    objectName: "ownCopyRow"; readonly property string sid: r.id
                    width: own.width; height: 52; radius: 12; color: index % 2 === 0 ? mp.glass3 : "transparent"
                    Rectangle { x: 13; y: 22; width: 7; height: 7; radius: 3.5; color: orow.o.on ? Theme.amber : Theme.pass }
                    Column { x: 34; y: 8; width: parent.width - x - ownSw.width - 24; spacing: 2
                        Txt { width: parent.width; text: orow.r.module ? orow.r.module.label : orow.r.label; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                        Txt { objectName: "ownCopyNote"; width: parent.width; tone: 2; font.pixelSize: 12; text: mp.ownNote(orow.o) + (orow.r.program.compat && orow.r.program.compat.listed && orow.r.program.compat.own ? "  ·  " + orow.r.program.compat.text : ""); elide: Text.ElideMiddle; wrapMode: Text.NoWrap; lineHeight: 1.0 } }
                    Row { id: ownSw; anchors.right: parent.right; anchors.rightMargin: 12; y: 15; spacing: 8
                        Btn { objectName: "ownCopyUseTested"; readonly property string sid: orow.r.id; small: true; kind: "quiet"
                            visible: orow.o.on && !!orow.r.program.compat && orow.r.program.compat.action === "offer_pinned"
                            text: "Use tested copy"; enabled: !Store.installing; anchors.verticalCenter: parent.verticalCenter
                            tip: orow.r.program.compat ? orow.r.program.compat.text : ""
                            onClicked: mp.setOwn(orow.r, false) }
                        Txt { kind: "fine"; tone: 2; anchors.verticalCenter: parent.verticalCenter; text: "Use my own copy" }
                        Toggle { objectName: "ownCopyUse"; readonly property string sid: orow.r.id; anchors.verticalCenter: parent.verticalCenter
                            checked: orow.o.on; enabled: !Store.installing
                            onToggled: function (on) { mp.setOwn(orow.r, on) } } } } } } }
}
