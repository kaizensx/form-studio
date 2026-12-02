import QtQuick
import QtQuick.Shapes
import "F.js" as F

// The bench before there is a part: the datum the design will be built from, drawn as a drawing's origin. The mark's
// own datum square sits on the origin with its three axes and their ticks. Once the brief states an overall size
// (`size`, millimetres, from the design_brief result: form/cite.py brief_requirements), the envelope the part must fit
// is plotted from that origin, one stroke group after another, with its three dimensions on the edges they measure.
// Nothing here is a guess: with no stated size there is no box.
//
// Everything is worked out once per size (three path strings and a few label positions); only opacity animates.
Item {
    id: bench
    property var size: null                  // [x, y, z] in mm, or null
    property string how: "specified"         // how the size is known: specified | measured | assumed
    property bool live: true                 // the agent is working: the datum is lit
    property real k: 1                       // 1 on a laptop, larger on a large stage
    readonly property bool boxed: !!size && size.length === 3
    implicitWidth: Math.round(320 * k); implicitHeight: Math.round(150 * k)
    width: implicitWidth; height: implicitHeight

    // a dimetric drawing: X runs right and a little towards the reader, Y right and away, Z up
    readonly property real ax: 0.951
    readonly property real ay: 0.309
    readonly property real bx: 0.788
    readonly property real by: 0.616
    readonly property var geo: {
        var w = bench.width, h = bench.height
        if (!bench.boxed) return { s: 1, ox: Math.round(w * 0.36), oy: Math.round(h * 0.74), base: "", up: "", top: "", hid: "", lx: null, ly: null, lz: null }
        var X = size[0], Y = size[1], Z = size[2], padX = 38, padY = 20
        var wp = X * ax + Y * bx, hp = X * ay + Y * by + Z
        var s = Math.min((w - 2 * padX) / wp, (h - 2 * padY) / hp)
        var ox = (w - wp * s) / 2, oy = (h - hp * s) / 2 + (Y * by + Z) * s
        function p(x, y, z) { return (ox + (x * ax + y * bx) * s).toFixed(1) + " " + (oy + (x * ay - y * by - z) * s).toFixed(1) }
        function q(x, y, z) { return Qt.point(ox + (x * ax + y * bx) * s, oy + (x * ay - y * by - z) * s) }
        return { s: s, ox: Math.round(ox), oy: Math.round(oy),
            base: "M " + p(0, 0, 0) + " L " + p(X, 0, 0) + " L " + p(X, Y, 0),
            up: "M " + p(0, 0, 0) + " L " + p(0, 0, Z) + " M " + p(X, 0, 0) + " L " + p(X, 0, Z) + " M " + p(X, Y, 0) + " L " + p(X, Y, Z),
            top: "M " + p(0, 0, Z) + " L " + p(X, 0, Z) + " L " + p(X, Y, Z) + " L " + p(0, Y, Z) + " Z",
            hid: "M " + p(0, 0, 0) + " L " + p(0, Y, 0) + " L " + p(X, Y, 0) + " M " + p(0, Y, 0) + " L " + p(0, Y, Z),
            lx: q(X / 2, 0, 0), ly: q(X, Y / 2, 0), lz: q(0, 0, Z / 2) }
    }

    // the three stroke groups arrive in order when a size is first stated; a size that changes is simply redrawn
    property real k1: boxed ? 1 : 0
    property real k2: boxed ? 1 : 0
    property real k3: boxed ? 1 : 0
    Behavior on k1 { NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    Behavior on k2 { SequentialAnimation { PauseAnimation { duration: bench.boxed ? 140 : 0 }
        NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }
    Behavior on k3 { SequentialAnimation { PauseAnimation { duration: bench.boxed ? 280 : 0 }
        NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }

    // the axes: hairlines that fade out along their length, a tick every 12 px, lettered at the end
    component Axis: Item {
        id: axis
        property real angle: 0
        property real len: 110
        property string letter: ""
        x: bench.geo.ox; y: bench.geo.oy; width: 1; height: 1
        opacity: bench.boxed ? 0 : 0.9; visible: opacity > 0.01; Behavior on opacity { NumberAnimation { duration: Theme.cross } }
        Rectangle { id: line; width: axis.len; height: 1; transformOrigin: Item.Left; rotation: axis.angle; antialiasing: true
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.datum } GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0) } }
            Repeater { model: Math.max(0, Math.floor(axis.len / 12) - 2)
                Rectangle { required property int index; x: (index + 1) * 12; y: -2; width: 1; height: 5; antialiasing: true
                    color: Theme.datum; opacity: Math.max(0, 0.7 - (index + 1) * 12 / axis.len * 0.75) } } }
        Txt { visible: !bench.boxed; mono: true; kind: "fine"; tone: 3; text: axis.letter; wrapMode: Text.NoWrap
            x: Math.round(Math.cos(axis.angle * Math.PI / 180) * (axis.len * 0.62) - width / 2 + (axis.angle < -80 ? -10 : 0))
            y: Math.round(Math.sin(axis.angle * Math.PI / 180) * (axis.len * 0.62) - height / 2 + (axis.angle < -80 ? 0 : 11)) }
    }
    Axis { angle: 18; len: Math.round(118 * bench.k); letter: "X" }
    Axis { angle: -38; len: Math.round(118 * bench.k); letter: "Y" }
    Axis { angle: -90; len: Math.round(84 * bench.k); letter: "Z" }

    // the envelope
    component Stroke: Shape {
        id: st
        property string d: ""
        property bool dashed: false
        anchors.fill: parent; visible: opacity > 0.01 && d !== ""; preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeColor: st.dashed ? Theme.alpha(Theme.datum, 0.45) : Theme.datum; strokeWidth: 1; fillColor: "transparent"
            strokeStyle: st.dashed ? ShapePath.DashLine : ShapePath.SolidLine; dashPattern: [3, 4]
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            PathSvg { path: st.d } }
    }
    Stroke { objectName: "benchEnvelope"; d: bench.geo.base; opacity: bench.k1 }
    Stroke { d: bench.geo.up; opacity: bench.k2 }
    Stroke { d: bench.geo.top; opacity: bench.k3 }
    Stroke { d: bench.geo.hid; dashed: true; opacity: bench.k3 }
    // its dimensions, on the edges they measure
    component Dim: Txt {
        property var at: null
        property real v: 0
        property real dx: 0
        property real dy: 0
        visible: !!at && opacity > 0.01; opacity: bench.k3
        mono: true; kind: "fine"; tone: 2; wrapMode: Text.NoWrap; text: F.trim(v, 1)
        x: at ? Math.round(at.x - width / 2 + dx) : 0; y: at ? Math.round(at.y - height / 2 + dy) : 0
    }
    Dim { objectName: "benchDimX"; at: bench.geo.lx; v: bench.boxed ? bench.size[0] : 0; dx: -8; dy: 13 }
    Dim { at: bench.geo.ly; v: bench.boxed ? bench.size[1] : 0; dx: 16; dy: 9 }
    Dim { at: bench.geo.lz; v: bench.boxed ? bench.size[2] : 0; dx: -(width / 2 + 9); dy: 0 }

    // the datum: the mark's square, on the origin. It is lit while the agent works.
    Rectangle {
        id: datum; objectName: "benchDatum"
        readonly property int side: Math.round(9 * bench.k)
        x: bench.geo.ox - Math.floor(side / 2); y: bench.geo.oy - Math.floor(side / 2); width: side; height: side; color: Theme.markOrigin
        Behavior on x { enabled: bench.ready && !Theme.reduced; NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove } }
        Behavior on y { enabled: bench.ready && !Theme.reduced; NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove } }
        Glow { id: lit; blur: 14; strength: 0.9; radius: 1; opacity: bench.live ? 1 : 0; on: bench.visible
            Behavior on opacity { enabled: !lit.breathing; NumberAnimation { duration: Theme.cross } }
            readonly property bool breathing: bench.live && bench.visible && !Theme.reduced
            SequentialAnimation on opacity { running: lit.breathing; loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 1200; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 1200; easing.type: Easing.InOutSine } } }
    }
    property bool ready: false
    Component.onCompleted: ready = true

    // ENVELOPE  SPECIFIED: how the size is known, as on every number in the app
    Row { visible: opacity > 0.01; opacity: bench.k3; spacing: 8; anchors.horizontalCenter: parent.horizontalCenter; y: parent.height - 4
        Txt { kind: "cap"; text: "Envelope"; anchors.verticalCenter: parent.verticalCenter }
        Txt { mono: true; kind: "fine"; tone: 2; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter
            text: bench.boxed ? F.trim(bench.size[0], 1) + " × " + F.trim(bench.size[1], 1) + " × " + F.trim(bench.size[2], 1) + " mm" : "" }
        Ev { text: bench.how; lit: true; anchors.verticalCenter: parent.verticalCenter } }
}
