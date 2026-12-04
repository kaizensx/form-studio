import QtQuick

// "Use Form Studio from your app": Form Studio's tools inside Cursor, Claude Desktop, VS Code, Antigravity, Windsurf
// and the agent CLIs (over MCP; the same tools, the full set). Each app found on this computer gets one Add (a merge
// into its config file, with a backup; other servers stay) and the line it needs afterwards ("then restart Cursor").
Column {
    id: ac
    objectName: "appsCard"
    readonly property var apps: Store.connectInfo ? Store.connectInfo.apps : []
    readonly property int toAdd: apps.filter(function (a) { return !!a.action }).length
    property bool busyAll: false
    spacing: 10
    Component.onCompleted: Store.loadConnect()

    Txt { visible: ac.apps.length === 0 && !!Store.connectInfo; tone: 3; font.pixelSize: 13; width: parent.width; wrapMode: Text.Wrap
        text: "None of the apps Form Studio knows (Cursor, Claude Desktop, VS Code, Antigravity, Windsurf, Claude Code, Codex, Gemini CLI) was found on this computer. docs/MCP.md shows how to add Form Studio's tools to any other app by hand." }
    Rectangle { visible: ac.apps.length > 0; width: parent.width; radius: 16; color: Theme.glass; implicitHeight: al.implicitHeight
        Column { id: al; width: parent.width
            Repeater { model: ac.apps
                Item { id: ar; required property var modelData; required property int index
                    objectName: "appRow"
                    property bool working: false
                    width: al.width; height: Math.max(acol.implicitHeight, 28) + 22
                    Rectangle { visible: ar.index > 0; x: 16; width: parent.width - 32; height: 1; color: Theme.rule }
                    Rectangle { x: 16; y: acol.y + 6.5; width: 7; height: 7; radius: 3.5
                        color: ar.modelData.state === "added" ? Theme.pass : ar.modelData.state === "repair" ? Theme.amber : Theme.ink4 }
                    Column { id: acol; x: 32; width: parent.width - 32 - abtn.width - 28; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                        Txt { text: ar.modelData.line; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; wrapMode: Text.Wrap
                            color: ar.modelData.state === "added" ? Theme.pass : ar.modelData.state === "repair" ? Theme.amber : Theme.ink3
                            text: ar.modelData.state === "added" ? "Added. " + ar.modelData.label + " can use every Form Studio tool."
                                : ar.modelData.state === "repair" ? ar.modelData.detail
                                : "Not added yet" + (ar.modelData.restart ? ": press Add, " + ar.modelData.restart + "." : ".") }
                        Txt { kind: "fine"; tone: 4; width: parent.width; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; font.pixelSize: 11
                            visible: !!ar.modelData.config; text: "MCP server “form” in " + (ar.modelData.config || "") } }
                    Row { id: abtn; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                        Btn { visible: !!ar.modelData.deeplink && ar.modelData.state !== "added"; small: true; kind: "quiet"; icon: "external_link"
                            tip: "Open " + ar.modelData.label + "'s own install screen for Form Studio's tools"
                            onClicked: Bridge.openLink(ar.modelData.deeplink) }
                        Btn { objectName: "appAdd"; visible: !!ar.modelData.action; small: true; kind: "primary"; busy: ar.working
                            text: ar.modelData.action ? ar.modelData.action.label : ""
                            onClicked: { ar.working = true; Store.addApp(ar.modelData.id).then(function () { ar.working = false }, function () { ar.working = false }) } }
                        Btn { objectName: "appRemove"; visible: ar.modelData.removable && (!ar.modelData.action || ar.modelData.state === "repair"); small: true; kind: "quiet"; icon: "trash_2"; tip: "Take Form Studio's tools out of " + ar.modelData.label
                            onClicked: Store.removeApp(ar.modelData.id) } } } } } }
    Row { spacing: 8
        Btn { objectName: "appsAddAll"; visible: ac.toAdd > 1; small: true; icon: "plus"; busy: ac.busyAll
            text: "Add to all " + ac.toAdd + " apps found"
            onClicked: { ac.busyAll = true; Store.addAllApps().then(function () { ac.busyAll = false }, function () { ac.busyAll = false }) } }
        Btn { small: true; kind: "quiet"; icon: "book_open"; text: "Other apps: how to add by hand"
            onClicked: Bridge.openLink("https://github.com/kaizensx/form-studio/blob/main/docs/MCP.md") } }
}
