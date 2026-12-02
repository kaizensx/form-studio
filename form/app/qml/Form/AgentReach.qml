import QtQuick

// What the agent may use in this conversation, as small chips under the prompt: Form Studio's kernel and tools, the
// web, your attached files. Each chip is on or off, and an off chip says why on hover. The state comes from the agent
// adapter's own report (Store.chatAgentInfo.reach, form/agents) and the chat settings, never a fixed list. Where the
// web can be used, its chip turns it off and on for the next messages (Store.chatWebOff; the message carries it and
// the transcript records it). Where it cannot, the chip says why and opens Settings › Agents & models.
Row {
    id: ar
    spacing: 6
    readonly property var a: Store.chatAgentInfo
    readonly property var reach: a && a.reach ? a.reach : null
    readonly property bool webSetting: !Store.chat || Store.chat.web !== false
    readonly property var chips: !reach ? [] : [
        { id: "kernel", icon: "cuboid", text: "Kernel", on: !!reach.kernel, why: "Form Studio's CAD kernel and tools: designs, checks, renders" },
        { id: "web", icon: "globe", text: "Web", on: !!reach.web && webSetting && !Store.chatWebOff, toggles: !!reach.web && webSetting,
          why: !reach.web ? "Web: " + (a.kind === "api" ? (a.local ? "off for local models" : "this model API is called without web tools") : a.label + " is not given web tools here")
             : !webSetting ? "Web: off in Settings › Agents & models"
             : Store.chatWebOff ? "Web: off for your next messages. Click to allow it again" : "Web search and pages, for datasheets and standards. Click to leave it out of your next messages" },
        { id: "files", icon: "paperclip", text: "Your files", on: !!reach.files, why: "Only the files you attach to a message" }
    ]
    visible: chips.length > 0
    Accessible.role: Accessible.List
    Accessible.name: "The agent may use: " + chips.filter(function (c) { return c.on }).map(function (c) { return c.text }).join(", ")
    Repeater {
        model: ar.chips
        Rectangle {
            id: chip
            required property var modelData
            objectName: "reach_" + modelData.id
            height: 22; radius: 11; width: cr.implicitWidth + 16
            color: cm.containsMouse ? Theme.washHover : "transparent"; border.color: modelData.on ? Theme.rule2 : Theme.rule
            Behavior on color { Tint {} }
            Row { id: cr; anchors.centerIn: parent; spacing: 5
                Icon { name: chip.modelData.icon; size: 11; color: chip.modelData.on ? Theme.ink2 : Theme.ink4; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: chip.modelData.text; font.pixelSize: 11; color: chip.modelData.on ? Theme.ink2 : Theme.ink4; wrapMode: Text.NoWrap
                    font.strikeout: !chip.modelData.on; anchors.verticalCenter: parent.verticalCenter } }
            Accessible.role: Accessible.StaticText
            Accessible.name: modelData.text + (modelData.on ? ": on" : ": off") + ". " + modelData.why
            MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; cursorShape: chip.modelData.id === "web" ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: {
                    if (chip.modelData.id !== "web") return
                    if (chip.modelData.toggles) Store.chatWebOff = !Store.chatWebOff
                    else Store.openSheet("settings", { tab: "chat" })
                } }
            Accessible.checkable: chip.modelData.id === "web" && !!chip.modelData.toggles
            Accessible.checked: chip.modelData.on
            Tip { show: cm.containsMouse; text: chip.modelData.why }
        }
    }
}
