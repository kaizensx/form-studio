import QtQuick
import FormNative

// Settings › Agents › Connected apps: Form Studio's tools inside the apps found on this computer (Cursor, Claude
// Desktop, VS Code, Antigravity, Windsurf and the agent CLIs, over MCP; the same tools, the full set). Each app is one
// row in the grammar of StateRow: Added, Not added (Add) or Needs repair (Repair). Add merges one entry into the app's
// own settings file and keeps a backup; the app's other tools stay. Disconnect takes Form Studio's entry out again.
// The command any other app needs is at the foot, ready to copy.
Column {
    id: ac
    objectName: "appsCard"
    readonly property var apps: Store.connectInfo ? Store.connectInfo.apps : []
    readonly property int toAdd: apps.filter(function (a) { return !!a.action }).length
    property bool busyAll: false
    spacing: 10
    width: parent ? parent.width : 0
    Component.onCompleted: Store.loadConnect()

    Txt { visible: ac.apps.length === 0 && !!Store.connectInfo; tone: 3; font.pixelSize: 12; width: parent.width; wrapMode: Text.Wrap
        text: "No app that can use Form Studio's tools was found on this computer. Any app that speaks MCP can, with the command below." }
    Plate { visible: ac.apps.length > 0
        Repeater { model: ac.apps
            StateRow { id: ar; required property var modelData; required property int index
                property bool working: false
                objectName: "appRow"; sid: modelData.id; anchor: "app:" + modelData.id; moreName: "appMore"; first: index === 0
                name: modelData.label
                line: modelData.state === "added" ? "Can use every Form Studio tool." : modelData.state === "repair" ? modelData.detail
                    : modelData.restart ? "After Add, " + modelData.restart + "." : "Add writes one entry in its settings, with a backup."
                lineColor: modelData.state === "repair" ? Theme.amber : Theme.ink2
                tag: modelData.state === "added" ? "Added" : modelData.state === "repair" ? "Needs repair" : "Not added"
                tagTint: modelData.state === "added" ? Theme.pass : modelData.state === "repair" ? Theme.amber : Theme.ink2
                dot: modelData.state === "added" ? Theme.pass : modelData.state === "repair" ? Theme.amber : "transparent"
                ring: modelData.state !== "added" && modelData.state !== "repair"
                action: Btn { objectName: "appAdd"; readonly property string sid: ar.modelData.id; visible: !!ar.modelData.action; small: true
                    kind: ar.modelData.state === "repair" ? "primary" : "default"; busy: ar.working
                    text: ar.modelData.action ? ar.modelData.action.label : ""
                    tip: "Writes one entry in " + ar.modelData.label + "'s settings and keeps a backup; its other tools stay"
                    onClicked: { ar.working = true; Store.addApp(ar.modelData.id).then(function () { ar.working = false }, function () { ar.working = false }) } }
                Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; font.pixelSize: 11
                    visible: !!ar.modelData.config; text: "MCP server “form” in " + (ar.modelData.config || "") }
                Row { spacing: 8
                    Btn { visible: !!ar.modelData.deeplink && ar.modelData.state !== "added"; small: true; kind: "quiet"; icon: "external_link"
                        text: "Open in " + ar.modelData.label; tip: "Its own install screen for Form Studio's tools"
                        onClicked: Bridge.openLink(ar.modelData.deeplink) }
                    Btn { objectName: "appRemove"; readonly property string sid: ar.modelData.id; visible: !!ar.modelData.removable; small: true; kind: "quiet"
                        icon: "x"; text: "Disconnect"; tip: "Takes Form Studio's tools out of " + ar.modelData.label + "; its other tools stay"
                        onClicked: Store.removeApp(ar.modelData.id) } } } } }
    Row { spacing: 8
        Btn { objectName: "appsAddAll"; visible: ac.toAdd > 1; small: true; icon: "plus"; busy: ac.busyAll
            text: "Add to all " + ac.toAdd + " apps"
            onClicked: { ac.busyAll = true; Store.addAllApps().then(function () { ac.busyAll = false }, function () { ac.busyAll = false }) } }
        Btn { small: true; kind: "quiet"; icon: "book_open"; text: "Add to another app by hand"
            tip: "docs/MCP.md: the entry any MCP app takes"; onClicked: Bridge.openLink("https://github.com/kaizensx/form-studio/blob/main/docs/MCP.md") } }
    // the command itself, for an app Form Studio does not know
    Rectangle { objectName: "mcpCommand"; readonly property string settingsAnchor: "act:mcp-command"; visible: !!Store.setup
        width: parent.width; height: 44; radius: 14; color: Theme.glass
        Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; mono: true; width: parent.width - 28 - cp.width - 8; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
            text: Store.setup ? "MCP command: " + Store.setup.mcp_command : "" }
        Btn { id: cp; small: true; kind: "quiet"; icon: "copy"; text: "Copy"; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
            onClicked: { Bridge.copy(Store.setup.mcp_command); Store.toast("Copied the MCP command") } } }
}
