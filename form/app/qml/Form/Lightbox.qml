import QtQuick

// An image shown large over the window (a render the agent looked at, an attached photo). Click or Esc closes.
Item {
    id: lb
    anchors.fill: parent; z: 70
    readonly property bool open: !!Store.lightbox
    property var last: null
    onOpenChanged: if (open) last = Store.lightbox
    visible: bg.opacity > 0.001
    Rectangle { id: bg; anchors.fill: parent; color: Theme.alpha(Theme.frame, 0.9); opacity: lb.open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: lb.open ? Theme.base : Theme.exit } } }
    MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: Store.lightbox = null; onWheel: function (w) { w.accepted = true } }
    Item {
        anchors.fill: parent; anchors.margins: 56; anchors.bottomMargin: 84
        opacity: lb.open ? 1 : 0; scale: lb.open ? 1 : Theme.from(0.97)
        Behavior on opacity { NumberAnimation { duration: lb.open ? Theme.base : Theme.exit } }
        Behavior on scale { Glide { duration: lb.open ? Theme.base : Theme.exit } }
        Rectangle { anchors.centerIn: parent; width: im.width + 2; height: im.height + 2; radius: Theme.rMd; color: Theme.plate1; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
            visible: im.status === Image.Ready
            Shadow { radius: parent.radius; spread: 44; drop: 18 } }
        // the picture whole, at the size that fits, its corners concentric with the frame behind it
        RoundImage { id: im; anchors.centerIn: parent; radius: Theme.rMd - 1; source: lb.last ? lb.last.url : ""
            readonly property real k: sourceSize.width > 0 && sourceSize.height > 0 ? Math.min(parent.width / sourceSize.width, parent.height / sourceSize.height) : 0
            width: Math.round(sourceSize.width * k); height: Math.round(sourceSize.height * k) }
        Spinner { anchors.centerIn: parent; visible: im.status === Image.Loading; size: 18 }
        Txt { anchors.centerIn: parent; visible: im.status === Image.Error; tone: 2; text: "This image is no longer on disk." }
    }
    // the caption, on its own capsule of glass under the picture
    Glass { visible: lb.open; flat: true; radius: Theme.rLg; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 18
        width: cap.width + 40; height: cap.height + 18 }
    Column { id: cap; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 27; spacing: 3; opacity: lb.open ? 1 : 0
        Txt { anchors.horizontalCenter: parent.horizontalCenter; font.weight: Theme.wSemi; text: lb.last ? lb.last.caption : "" }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; kind: "fine"; text: lb.last && lb.last.note ? lb.last.note : "Click anywhere or press Esc to close" } }
    Btn { kind: "quiet"; icon: "x"; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 16; anchors.topMargin: 56; visible: lb.open; onClicked: Store.lightbox = null }
}
