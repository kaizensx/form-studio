import QtQuick

// A choice that is really a few named levels, drawn as a graduated caliper rule (Beam's look): a tick at each stop,
// small ticks between, one stop marked RECOMMENDED, a caption at each end naming the trade ("Faster" ... "Finer"),
// and a jaw that is drawn into the nearest stop as it nears it, so a drag always ends on a meaningful value.
// The readout on the right says the stop's name and its real value.
//   stops: [{ value, text, note }]   note: what the value is ("0.05 mm chord")
//   recommended: index               low / high: the captions at the ends
//   value; signal picked(value)
// Keys: Left/Right and Home/End step stops and land at once. Reduced motion: no pull, the jaw lands at once.
Item {
    id: d
    property var stops: []
    property int recommended: -1
    property string low: ""
    property string high: ""
    property var value: null
    property real readW: 150                  // room for the readout
    signal picked(var value)
    readonly property int n: stops.length
    readonly property int at: { for (var i = 0; i < n; i++) if (stops[i].value === value) return i; return -1 }
    readonly property real railW: Math.max(40, width - readW - 16)
    function px(i) { return n > 1 ? 5 + i / (n - 1) * (railW - 10) : railW / 2 }
    implicitWidth: 360; implicitHeight: 44
    activeFocusOnTab: true
    opacity: enabled ? 1 : 0.4
    Accessible.role: Accessible.Slider
    Accessible.name: low && high ? low + " to " + high : "Level"
    Accessible.description: at >= 0 ? stops[at].text + (stops[at].note ? ", " + stops[at].note : "") + (at === recommended ? ", recommended" : "") : ""
    function step(k) { var i = Math.max(0, Math.min(n - 1, (at < 0 ? recommended : at) + k)); if (n && i !== at) { snapNow = true; picked(stops[i].value); Feel.play("tick") } }
    property bool snapNow: false
    Keys.onLeftPressed: step(-1)
    Keys.onRightPressed: step(1)
    Keys.onPressed: function (e) {
        if (e.key === Qt.Key_Home) { step(-n); e.accepted = true } else if (e.key === Qt.Key_End) { step(n); e.accepted = true }
    }

    Item {
        id: rail
        width: d.railW; height: 26
        FocusRing { on: d.activeFocus; radius: Theme.rSm; gap: 4 }
        // the rule
        Rectangle { y: 12; width: parent.width; height: 2; radius: 1; color: Theme.rule3 }
        // small ticks between stops
        Repeater {
            model: Math.max(0, (d.n - 1) * 3)
            Rectangle { required property int index
                readonly property int seg: Math.floor(index / 3)
                readonly property int sub: index % 3 + 1
                x: d.px(seg) + (d.px(seg + 1) - d.px(seg)) * sub / 4; y: 9; width: 1; height: 4; color: Theme.rule2 }
        }
        // a tick at each stop; the recommended one is the short datum tick
        Repeater {
            model: d.stops
            Item { required property int index
                Rectangle { x: d.px(parent.index) - 0.5; y: 3; width: parent.index === d.recommended ? 2 : 1; height: 10; color: parent.index === d.recommended ? Theme.datum : Theme.ink3 }
                MouseArea { x: d.px(parent.index) - 10; width: 20; y: 0; height: 26; cursorShape: Qt.PointingHandCursor
                    onClicked: { d.snapNow = false; d.picked(d.stops[parent.index].value); Feel.play("tick") } } }
        }
        // the jaw: pulled into a stop as it nears it, landing on the nearest when let go
        Rectangle {
            id: jaw
            readonly property real rest: d.at >= 0 ? d.px(d.at) - 5 : 0
            property real drag: -1
            x: ma.pressed && drag >= 0 ? drag : rest; y: 6; width: 10; height: 14; radius: 2
            color: ma.pressed || ma.containsMouse || d.activeFocus ? Theme.datum : Theme.ink
            Behavior on x { enabled: !ma.pressed && !d.snapNow; Glide { duration: Theme.move(Theme.press) } }
            Behavior on color { Tint {} }
            onRestChanged: Qt.callLater(function () { d.snapNow = false })
        }
        MouseArea {
            id: ma; anchors.fill: parent; anchors.margins: -4; hoverEnabled: true; preventStealing: true
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.PointingHandCursor
            function nearest(x) { var b = 0, bd = 1e9; for (var i = 0; i < d.n; i++) { var dd = Math.abs(d.px(i) - x); if (dd < bd) { bd = dd; b = i } } return b }
            function follow(mx) {
                var x = Math.max(5, Math.min(d.railW - 5, mx - 4)), i = nearest(x)
                var gap = d.n > 1 ? (d.railW - 10) / (d.n - 1) : 1, off = x - d.px(i)
                // within the last third of the gap the jaw eases toward the stop (a pull, no spring, no overshoot)
                var k = Theme.reduced ? 0 : Math.min(1, Math.abs(off) / (gap / 3))
                jaw.drag = d.px(i) + off * (Theme.reduced ? 0 : k * k) - 5
                if (d.stops[i].value !== d.value) { d.snapNow = true; d.picked(d.stops[i].value); Feel.play("tick") }
            }
            onPressed: function (e) { d.forceActiveFocus(); follow(e.x) }
            onPositionChanged: function (e) { if (pressed) follow(e.x) }
            onReleased: jaw.drag = -1
        }
    }
    // the captions at the ends, and RECOMMENDED under its stop
    Txt { y: 28; kind: "fine"; tone: 3; text: d.low; visible: text !== "" }
    Txt { y: 28; kind: "fine"; tone: 3; text: d.high; visible: text !== ""; x: d.railW - implicitWidth }
    Txt { visible: d.recommended >= 0 && d.n > 0; y: 28; mono: true; color: Theme.datum; text: "RECOMMENDED"
        font.pixelSize: Theme.tEv; font.letterSpacing: Theme.evTrack
        x: Math.max(d.low ? 60 : 0, Math.min(d.railW - implicitWidth - (d.high ? 60 : 0), d.px(d.recommended) - implicitWidth / 2)) }
    // the readout: the stop's name and its real value
    Column {
        x: d.railW + 16; y: 3; width: d.readW; spacing: 1
        Txt { objectName: "detentRead"; text: d.at >= 0 ? d.stops[d.at].text : "—"; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight; width: parent.width }
        Txt { kind: "fine"; mono: true; tone: 3; visible: text !== ""; text: d.at >= 0 && d.stops[d.at].note ? d.stops[d.at].note : ""; wrapMode: Text.NoWrap; elide: Text.ElideRight; width: parent.width }
    }
}
