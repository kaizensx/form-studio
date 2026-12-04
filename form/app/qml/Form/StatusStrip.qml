import QtQuick

// The strip at the top of Settings › Agents and › Modules: what on the page needs the person, each with the one button
// that deals with it (Install, Sign in, Repair, Show). The rail's badge counts the same items, so the number beside
// the page's name is the number of lines here. With nothing to do it is one calm line saying where things stand.
//   items: [{ id, text, sub, label, run() }]
Rectangle {
    id: ss
    objectName: "statusStrip"
    property var items: []
    property string okText: ""
    property string okSub: ""
    readonly property bool calm: items.length === 0
    width: parent ? parent.width : 0
    visible: !calm || okText !== ""
    height: calm ? okRow.height : col.implicitHeight + 10
    radius: 16
    color: calm ? Theme.glass : Theme.alpha(Theme.amber, Theme.dark ? 0.08 : 0.07)
    // nothing to do: where things stand, in one line
    Item { id: okRow; visible: ss.calm; width: parent.width; height: Math.max(48, okCol.implicitHeight + 20)
        Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: Theme.pass }
        Column { id: okCol; x: 36; width: parent.width - 52; anchors.verticalCenter: parent.verticalCenter; spacing: 2
            Txt { objectName: "statusOk"; width: parent.width; text: ss.okText; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Txt { width: parent.width; visible: text !== ""; kind: "fine"; tone: 2; text: ss.okSub; elide: Text.ElideRight; wrapMode: Text.NoWrap } } }
    Column { id: col; visible: !ss.calm; y: 5; width: parent.width
        Repeater { model: ss.items
            Item { id: it; required property var modelData; required property int index
                objectName: "statusItem"; readonly property string sid: modelData.id || ""
                width: col.width; height: Math.max(46, ic.implicitHeight + 18)
                Rectangle { visible: it.index > 0; x: 16; width: parent.width - 32; height: 1; color: Theme.alpha(Theme.amber, 0.16) }
                Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: Theme.amber }
                Column { id: ic; x: 36; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - btn.width - 30; spacing: 2
                    Txt { width: parent.width; text: it.modelData.text; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                    Txt { width: parent.width; visible: !!it.modelData.sub; kind: "fine"; tone: 2; text: it.modelData.sub || ""
                        wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight } }
                Btn { id: btn; objectName: "statusAct"; readonly property string sid: it.modelData.id || ""; small: true
                    anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    kind: it.index === 0 ? "primary" : "default"; text: it.modelData.label || "Show"
                    enabled: !(it.modelData.needsFree && Store.installing)
                    onClicked: run(function () { return it.modelData.run ? it.modelData.run() : null }) } } } }
}
