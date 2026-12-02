import QtQuick

// A drop target's edge as a strip of glass with one lamp in it, only while a file is dragged over the window: the
// lamp stands at the point of the rim nearest the pointer and brightens as the pointer comes nearer (a quick rise, a
// slower fade), so the file's destination shows before the pointer gets there. Datum only. Put it inside the target:
//     EdgeLamp { radius: card.radius }
// The pointer comes from Feel.dragAt (window pixels), which every drop area of the window reports (DragWatch.qml).
// Software rendering and reduced motion: the lamp does not travel; the whole rim lights by distance.
Item {
    id: el
    property real radius: Theme.rLg
    anchors.fill: parent
    enabled: false
    z: 7
    readonly property bool still: Theme.reduced || GraphicsInfo.api === GraphicsInfo.Software
    // the pointer in this item's pixels, and the nearest point of the rim
    readonly property point p: Feel.dragging ? mapFromItem(null, Feel.dragAt.x, Feel.dragAt.y) : Qt.point(-1e4, -1e4)
    readonly property var near: {
        var x = Math.max(0, Math.min(width, p.x)), y = Math.max(0, Math.min(height, p.y))
        var inside = p.x >= 0 && p.x <= width && p.y >= 0 && p.y <= height
        if (inside) {                                     // inside: the nearest side
            var d = [p.x, width - p.x, p.y, height - p.y], m = Math.min.apply(null, d)
            if (m === d[0]) x = 0; else if (m === d[1]) x = width; else if (m === d[2]) y = 0; else y = height
        }
        var side = x <= 0.5 ? "l" : x >= width - 0.5 ? "r" : y <= 0.5 ? "t" : "b"
        return { x: x, y: y, side: side, dist: inside ? 0 : Math.hypot(p.x - x, p.y - y) }
    }
    readonly property real reach: Theme.s16 * 2
    readonly property real want: { if (!Feel.dragging) return 0; var t = Math.max(0, Math.min(1, 1 - near.dist / reach)); return t * t * (3 - 2 * t) }
    property real lit: want
    Behavior on lit { NumberAnimation { duration: el.want > el.lit ? Theme.fast : Theme.base * 3; easing.type: Easing.OutCubic } }
    visible: lit > 0.005
    Accessible.ignored: true
    // the rim: faint everywhere the lamp is not, the whole of it where the lamp cannot travel
    Rectangle { anchors.fill: parent; radius: el.radius; color: "transparent"; border.width: 1
        border.color: Theme.alpha(Theme.datum, (el.still ? 0.75 : 0.22) * el.lit) }
    // the lamp: a short bright stretch of the rim, along the side it is on, and a soft bloom just outside
    Item {
        visible: !el.still
        readonly property bool horiz: el.near.side === "t" || el.near.side === "b"
        readonly property real len: Theme.s16 * 2.5
        x: horiz ? Math.max(0, Math.min(el.width - len, el.near.x - len / 2)) : (el.near.side === "l" ? -3 : el.width - 3)
        y: horiz ? (el.near.side === "t" ? -3 : el.height - 3) : Math.max(0, Math.min(el.height - len, el.near.y - len / 2))
        width: horiz ? len : 6; height: horiz ? 6 : len
        opacity: el.lit
        Rectangle { anchors.centerIn: parent; width: parent.horiz ? parent.width : 2; height: parent.horiz ? 2 : parent.height; radius: 1
            gradient: Gradient { orientation: parent.parent.horiz ? Gradient.Horizontal : Gradient.Vertical
                GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0) }
                GradientStop { position: 0.5; color: Theme.datum }
                GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0) } } }
        Rectangle { anchors.centerIn: parent; width: parent.horiz ? parent.width * 0.7 : 6; height: parent.horiz ? 6 : parent.height * 0.7; radius: 3
            opacity: 0.35
            gradient: Gradient { orientation: parent.parent.horiz ? Gradient.Horizontal : Gradient.Vertical
                GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0) }
                GradientStop { position: 0.5; color: Theme.alpha(Theme.datum, 0.6) }
                GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0) } } }
    }
}
