import QtQuick
import "Matcaps.js" as Matcaps

// The matcap library (wave M), a column of balls under the shading chip while Matcap is the shading: one click puts
// that material on the part (Store.matcap). Its name and what it shows are in the tooltip.
Glass {
    id: ms
    objectName: "matcapStrip"
    property bool shown: false
    width: 32; height: col.implicitHeight + 10; radius: 16
    opacity: shown ? 1 : 0; visible: opacity > 0.01
    Behavior on opacity { NumberAnimation { duration: Theme.pop } }
    Column { id: col; anchors.horizontalCenter: parent.horizontalCenter; y: 5; spacing: 2
        Repeater { model: Matcaps.LIST
            Item { id: cell; required property var modelData
                objectName: "matcap_" + modelData.id
                readonly property bool on: Store.matcap === modelData.id
                width: 26; height: 26
                Rectangle { anchors.fill: parent; radius: 13; color: cm.containsMouse ? Theme.washHover : "transparent"
                    border.width: cell.on ? 1.5 : 0; border.color: Theme.datum }
                MatcapBall { anchors.centerIn: parent; width: 16; height: 16; matcap: cell.modelData.id }
                MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: Store.matcap = cell.modelData.id }
                Tip { show: cm.containsMouse; text: cell.modelData.name + " · " + cell.modelData.note } } } }
}
