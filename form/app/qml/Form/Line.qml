import QtQuick

// One row of a list on a Plate: a dot, a title, one fine line, a value on the right and its actions.
Item {
    id: ln
    property string title: ""
    property string line: ""
    property string value: ""
    property color dot: "transparent"
    property bool ring: false
    property color lineColor: Theme.ink3
    property string anchor: ""
    readonly property string settingsAnchor: anchor
    default property alias actions: acts.data
    width: parent ? parent.width : 0; height: Math.max(52, col.implicitHeight + 18)
    Rectangle { visible: ln.dotted; x: 16; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: ln.dot
        border.width: ln.ring ? 1.5 : 0; border.color: Theme.ink3 }
    readonly property bool dotted: ln.ring || ln.dot.a > 0
    Column { id: col; x: ln.dotted ? 36 : 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - x - acts.width - valTxt.width - 34; spacing: 3
        Txt { width: parent.width; text: ln.title; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
        Txt { width: parent.width; kind: "fine"; color: ln.lineColor; text: ln.line; visible: text !== ""; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight } }
    Txt { id: valTxt; anchors.right: acts.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
        kind: "fine"; tone: 2; text: ln.value; horizontalAlignment: Text.AlignRight }
    Row { id: acts; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 6 }
}
