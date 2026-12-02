import QtQuick

// "Latest": the way back to the newest message, shown at the foot of the transcript once the reader has scrolled
// away from it. While they read, what the agent adds never moves the page; the pill says "New below" when something
// arrived meanwhile. It rises in from below its place and leaves faster than it came.
Item {
    id: jp
    objectName: "jumpLatest"
    property bool on: false                // the reader is away from the end
    property int unseen: 0                 // blocks that arrived since
    signal jump()
    readonly property bool fresh: unseen > 0
    width: cap.width; height: 30
    opacity: on ? 1 : 0; visible: opacity > 0.01; enabled: on
    scale: on ? (ma.pressed ? Theme.from(0.96) : 1) : Theme.from(0.94)
    transform: Translate { y: jp.on ? 0 : Theme.shift(6); Behavior on y { Glide { duration: Theme.move(Theme.pop) } } }
    Behavior on opacity { NumberAnimation { duration: jp.on ? Theme.pop : Theme.exit; easing.type: Easing.OutCubic } }
    Behavior on scale { Glide { duration: Theme.press } }
    Accessible.role: Accessible.Button
    Accessible.name: fresh ? "New messages below. Go to the latest" : "Go to the latest message"
    Accessible.onPressAction: jp.jump()
    Shadow { radius: 15; spread: 16; drop: 6; strength: Theme.dark ? 0.7 : 0.4 }
    Rectangle { id: cap; height: 30; radius: 15; width: row.width + 24
        color: ma.containsMouse ? Theme.plate4 : Theme.plate3; border.width: 1; border.color: jp.fresh ? Theme.alpha(Theme.datum, 0.5) : Theme.rule2
        Behavior on color { Tint {} } Behavior on border.color { Tint {} }
        Rectangle { x: parent.radius; width: parent.width - 2 * parent.radius; height: 1; color: Theme.gleam }
        Row { id: row; x: 11; anchors.verticalCenter: parent.verticalCenter; spacing: 7
            Rectangle { visible: jp.fresh; width: 6; height: 6; radius: 1.5; color: Theme.datum; anchors.verticalCenter: parent.verticalCenter }
            Txt { objectName: "jumpLatestText"; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; font.weight: Theme.wMedium; wrapMode: Text.NoWrap
                text: jp.fresh ? "New below" : "Latest" }
            Icon { name: "arrow_down_to_line"; size: 13; color: jp.fresh ? Theme.datum : Theme.ink2; anchors.verticalCenter: parent.verticalCenter } }
        MouseArea { id: ma; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: jp.jump() }
        Tip { show: ma.containsMouse; text: "Go to the newest message" } }
}
