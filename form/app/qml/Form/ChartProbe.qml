import QtQuick

// One inspector for every chart: a hairline that snaps to the nearest computed sample (never an interpolated value:
// it shows only what was computed), a dot on each series there, and a small readout with the sample's values, their
// units and how they are known. Arrow keys step sample by sample, Home and End go to the ends. Lay it over a chart:
//     ChartProbe { anchors.fill: parent; count: n; axis: "x"
//                  posOf: function (i) { return px }                 // the sample's place along the axis, in pixels
//                  dotsOf: function (i) { return [{ x, y, color }] }
//                  linesOf: function (i) { return ["z 12.0 mm", "412 mm² · computed"] } }
// Follows the pointer without easing; appears in Theme.fast. Nothing moves by itself, so reduced motion changes nothing.
Item {
    id: cp
    property int count: 0
    property string axis: "x"               // x: samples run left to right; y: bottom to top
    property var posOf: function (i) { return 0 }
    property var dotsOf: function (i) { return [] }
    property var linesOf: function (i) { return [] }
    property int at: -1
    property bool hovering: false
    property bool tracks: true              // false: the chart has its own pointer handling and sets `at`/`hovering`
    readonly property bool on: at >= 0 && at < count && (hovering || activeFocus)
    activeFocusOnTab: count > 0
    Accessible.role: Accessible.Slider
    Accessible.name: "Chart probe"
    Accessible.description: on ? linesOf(at).join(", ") : ""
    function nearest(p) {                    // the samples are in order along the axis: a binary search
        if (count < 1) return -1
        var lo = 0, hi = count - 1, up = posOf(count - 1) >= posOf(0)
        while (hi - lo > 1) { var mid = (lo + hi) >> 1, v = posOf(mid); if ((v < p) === up) lo = mid; else hi = mid }
        return Math.abs(posOf(lo) - p) <= Math.abs(posOf(hi) - p) ? lo : hi
    }
    Keys.onLeftPressed: at = Math.max(0, (at < 0 ? 0 : at) - (axis === "x" ? 1 : -1) * 1)
    Keys.onRightPressed: at = Math.min(count - 1, (at < 0 ? 0 : at) + 1)
    Keys.onDownPressed: if (axis === "y") at = Math.max(0, (at < 0 ? 0 : at) - 1)
    Keys.onUpPressed: if (axis === "y") at = Math.min(count - 1, (at < 0 ? 0 : at) + 1)
    Keys.onPressed: function (e) { if (e.key === Qt.Key_Home) { at = 0; e.accepted = true } else if (e.key === Qt.Key_End) { at = count - 1; e.accepted = true } }
    onActiveFocusChanged: if (activeFocus && at < 0) at = 0
    MouseArea {
        anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton; enabled: cp.tracks
        onPositionChanged: function (e) { cp.hovering = true; cp.at = cp.nearest(cp.axis === "x" ? e.x : e.y) }
        onExited: cp.hovering = false
    }
    Item {
        anchors.fill: parent
        opacity: cp.on ? 1 : 0
        visible: opacity > 0.001
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        readonly property real p: cp.on ? cp.posOf(cp.at) : 0
        Rectangle { visible: cp.axis === "x"; x: Math.round(parent.p); width: 1; height: parent.height; color: Theme.rule3 }
        Rectangle { visible: cp.axis === "y"; y: Math.round(parent.p); height: 1; width: parent.width; color: Theme.rule3 }
        Repeater {
            model: cp.on ? cp.dotsOf(cp.at) : []
            Rectangle { required property var modelData
                x: modelData.x - 3.5; y: modelData.y - 3.5; width: 7; height: 7; radius: 3.5
                color: modelData.color; border.width: 1.5; border.color: Theme.plate2 }
        }
        Rectangle {
            id: card
            readonly property real px: cp.axis === "x" ? parent.p : cp.width * 0.5
            readonly property real py: cp.axis === "y" ? parent.p : 6
            x: Math.max(0, Math.min(cp.width - width, px + 10 + width > cp.width ? px - 10 - width : px + 10))
            y: cp.axis === "y" ? Math.max(0, Math.min(cp.height - height, py - height - 8 < 0 ? py + 8 : py - height - 8)) : 6
            width: rc.implicitWidth + 16; height: rc.implicitHeight + 10; radius: Theme.rSm
            color: Theme.glassSolid; border.color: Theme.rule2
            Column { id: rc; x: 8; y: 5; spacing: 1
                Repeater { model: cp.on ? cp.linesOf(cp.at) : []
                    Txt { required property var modelData; required property int index; objectName: index === 0 ? "probeRead" : ""
                        text: modelData; mono: true; kind: "fine"; color: index === 0 ? Theme.ink : Theme.ink2; wrapMode: Text.NoWrap } } }
        }
    }
    FocusRing { on: cp.activeFocus; radius: Theme.rSm }
}
