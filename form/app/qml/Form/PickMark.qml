import QtQuick
import "F.js" as F

// Where a pick landed: a small cross on the point, a ring of ticks that travels a short way out and fades (majors
// every quarter turn lead, minors trail), and the hit in design millimetres beside it in mono, with the snap word when
// the engine snapped. Placed once at the pick; it does not follow the camera (it has gone before a turn matters).
// Plain Items: no shader, cheap in software. Reduced motion: no travel, the ring is drawn at its final radius and fades.
Item {
    id: pm
    property var at: [0, 0, 0]            // the hit, design mm
    property string snap: ""              // VERTEX, MIDPOINT, CENTRE, ON FACE...
    property real t: 0                    // 0..1 through the ring's travel
    property real readK: 1                // the readout's own fade (it stays after the ring)
    readonly property real r: Theme.reduced ? 36 : 10 + 26 * t
    signal finished()
    width: 1; height: 1
    enabled: false
    Accessible.ignored: true              // the same numbers are in the Measure panel and the selection
    // the ring: 24 ticks, majors (every 6th) longest, halves next
    Repeater {
        model: 24
        Rectangle {
            required property int index
            readonly property bool major: index % 6 === 0
            readonly property bool half: index % 3 === 0
            // majors lead: the minors trail behind them by their length
            readonly property real lag: major ? 0 : half ? 0.08 : 0.16
            readonly property real k: Theme.reduced ? 1 : Math.max(0, Math.min(1, (pm.t - lag) / (1 - lag)))
            width: 1; height: major ? 10 : half ? 7 : 4
            antialiasing: true
            color: Theme.datum
            x: -0.5; y: -pm.r * (Theme.reduced ? 1 : (0.75 + 0.25 * k)) - height
            opacity: (1 - pm.t) * (Theme.reduced ? 1 : Math.min(1, k * 3)) * (major ? 1 : 0.7)
            transform: Rotation { origin.x: 0.5; origin.y: -y; angle: index * 15 }
        }
    }
    // the cross on the exact point
    Rectangle { x: -6; y: -0.5; width: 12; height: 1; color: Theme.ink2; opacity: pm.readK }
    Rectangle { x: -0.5; y: -6; width: 1; height: 12; color: Theme.ink2; opacity: pm.readK }
    Rectangle { x: -2; y: -2; width: 4; height: 4; radius: 2; color: Theme.datum; opacity: pm.readK }
    // the readout: upper left of the point (the instrument cursor reads lower right), flipped to stay inside
    Rectangle { x: read.x - 5; y: read.y - 3; width: read.width + 10; height: read.height + 6; radius: Theme.rXs
        color: Theme.alpha(Theme.frame, Theme.dark ? 0.7 : 0.78); opacity: pm.readK }
    Column {
        id: read
        readonly property bool flipX: pm.x - 14 - width < 8
        readonly property bool flipY: pm.y - 12 - height < 8
        x: flipX ? 14 : -14 - width; y: flipY ? 12 : -12 - height
        spacing: 1; opacity: pm.readK
        Txt { objectName: "pickMarkRead"; mono: true; kind: "fine"; color: Theme.ink2; wrapMode: Text.NoWrap
            text: "X " + F.fmt(pm.at[0], 2) + "  Y " + F.fmt(pm.at[1], 2) + "  Z " + F.fmt(pm.at[2], 2) + " mm" }
        Txt { visible: pm.snap !== ""; text: pm.snap; mono: true; kind: "fine"; color: Theme.datum; wrapMode: Text.NoWrap
            font.pixelSize: Theme.tEv; font.letterSpacing: Theme.evTrack }
    }
    SequentialAnimation {
        running: true
        NumberAnimation { target: pm; property: "t"; from: 0; to: 1; duration: Theme.reduced ? Theme.moment : Theme.mark
            easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
        PauseAnimation { duration: 1200 }          // the numbers are what is read: they stay a little longer
        NumberAnimation { target: pm; property: "readK"; to: 0; duration: Theme.exit }
        ScriptAction { script: pm.finished() }
    }
}
