import QtQuick
import FormNative

// The whole installer registry in its groups, with one install button, a re-check and the live log.
// Used by the setup checklist sheet (SetupSheet.qml); Settings › Modules has its own rows (SettingsModules.qml). Each group is a titled card of rows (SetupList):
// installed or not, Install, and "Use in Form Studio" for what is installed.
Column {
    id: sp
    width: parent ? parent.width : 0
    spacing: 18
    readonly property var sw: Store.software
    readonly property int chosen: Store.installChosen.length
    property bool actions: true              // false when the host (Settings) puts Install / Check again in its action bar
    property bool intro: true                // false when the host says it in its own page header
    property bool skipModules: false         // only what is not a module (the setup checklist sheet lists both)
    function isModule(id) { var r = Store.softwareItem(id); return !!r && !!r.module }
    readonly property var list: sw ? sw.software.filter(function (r) { return r.id !== "claude.signin" && !r.absent && !(sp.skipModules && !!r.module) }) : []
    readonly property int nInstalled: list.filter(function (r) { return r.status === "ok" }).length
    readonly property int nOff: list.filter(function (r) { return r.status === "ok" && !!r.use && !Store.useOn(r) }).length
    // what each group is, in one line under its title
    readonly property var subs: ({
        engine: "Form Studio's own parts.",
        ai: "Anthropic's agent, on your own account.",
        agents: "Other agents that can drive Form Studio. Pick one per conversation.",
        cad: "Apps Form Studio runs in the background or hands a design to.",
        slicer: "Only for 3D printing. One slicer is enough." })
    Txt { visible: sp.intro; tone: 2; width: parent.width
        text: "What else Form Studio uses on this computer. Only the CAD kernel is required. Install sets one up in one click, and every command is shown before it runs. Once something is installed, “Use in Form Studio” says whether Form Studio calls it." }
    // at a glance
    Row { objectName: "softwareSummary"; visible: !!sp.sw; spacing: 8
        Repeater {
            model: [{ n: sp.nInstalled, t: "installed", c: Theme.pass }, { n: sp.nInstalled - sp.nOff, t: "in use", c: Theme.datum },
                    { n: sp.nOff, t: "switched off", c: Theme.ink3 }, { n: sp.list.length - sp.nInstalled, t: "available", c: Theme.ink3 }]
            Rectangle {
                required property var modelData
                visible: modelData.n > 0 || modelData.t === "installed"
                width: chip.implicitWidth + 22; height: 26; radius: 13; color: Theme.glass
                Row { id: chip; anchors.centerIn: parent; spacing: 6
                    Rectangle { width: 6; height: 6; radius: 3; color: parent.parent.modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Txt { kind: "fine"; mono: true; tone: 1; color: Theme.ink; text: String(parent.parent.modelData.n); anchors.verticalCenter: parent.verticalCenter }
                    Txt { kind: "fine"; tone: 2; text: parent.parent.modelData.t; anchors.verticalCenter: parent.verticalCenter } } }
        }
        Txt { anchors.verticalCenter: parent.verticalCenter; kind: "fine"; visible: !!sp.sw && sp.sw.packaged; leftPadding: 4
            text: "Packaged app: the CAD kernel and the standard parts are included." } }
    Row { spacing: 8; visible: sp.actions
        Btn { kind: "primary"; icon: "download"; enabled: sp.chosen > 0; busy: Store.installing
            text: Store.installing ? "Installing…" : sp.chosen ? "Install " + sp.chosen + " selected" : "Install selected"
            onClicked: Store.installSoftware() }
        Btn { objectName: "autoSetup"; visible: !Store.installing; icon: "sparkles"; text: "Set up automatically"
            tip: "Install what Form Studio needs by itself; it pauses only when you have to sign in or download something"
            onClicked: Store.autoSetup(true) }
        Btn { visible: Store.installing; icon: "x"; text: "Cancel"; onClicked: Store.cancelInstall() }
        Btn { icon: "refresh_cw"; text: "Check again"; busy: Store.softwareChecking; enabled: !Store.installing
            onClicked: { Store.checkSoftware(); Store.checkSetup() } } }
    // the log of Install selected and Set up automatically: under their buttons. A row's own Install opens its log
    // under that row instead (SetupList), so one job is never shown twice.
    InstallLog { width: parent.width; place: "panel" }
    // made once per group id: a new read of the software list updates the groups in place (see SetupList)
    readonly property string gsig: sp.sw ? sp.sw.groups.map(function (g) { return g.id }).join("|") : ""
    readonly property var gkeys: gsig === "" ? [] : gsig.split("|")
    readonly property var gById: { var m = ({}); if (sp.sw) sp.sw.groups.forEach(function (g) { m[g.id] = g }); return m }
    Repeater {
        model: sp.gkeys
        Column {
            id: grp
            required property string modelData
            readonly property var g: sp.gById[modelData] || ({ id: modelData, title: "", items: [] })
            readonly property var ids: grp.g.items.filter(function (id) { return !(sp.skipModules && sp.isModule(id)) })
            width: sp.width; spacing: 8; visible: list.rows.length > 0 && ids.length > 0
            Column { width: parent.width; spacing: 2
                Txt { kind: "cap"; text: grp.g.title + (grp.g.id === "slicer" && !Store.printOn ? "  ·  3D printing is off" : "") }
                Txt { kind: "fine"; tone: 3; width: parent.width; visible: text !== ""; text: sp.subs[grp.g.id] || "" } }
            SetupList { id: list; width: parent.width; ids: grp.ids }
            Loader { width: parent.width; active: grp.g.id === "ai"; visible: active; sourceComponent: ClaudeSignIn {} }     // the AI group only
        }
    }
    SetupList { visible: !sp.sw; width: parent.width; all: true }
    Rectangle { visible: !!Store.setup; width: parent.width; height: 44; radius: 14; color: Theme.glass
        Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; mono: true; width: parent.width - 28 - cp.width - 8; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
            text: Store.setup ? "MCP server for agents: " + Store.setup.mcp_command : "" }
        Btn { id: cp; small: true; kind: "quiet"; icon: "copy"; text: "Copy"; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
            onClicked: { Bridge.copy(Store.setup.mcp_command); Store.toast("Copied the MCP command") } } }
}
