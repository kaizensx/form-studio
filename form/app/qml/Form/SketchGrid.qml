import QtQuick

// The sketch's snap grid, only where the pen is: strong at the pointer, gone a short way off, so the profile being
// drawn is never under a full grid. When the pointer leaves it holds for a moment, then fades. Placing a point sends
// one faint ring out along the grid from it (the sketch's own pick mark). Settings › Appearance › Instruments can draw
// it everywhere instead. The plane is seen straight on (a sketch on a part turns the camera to it; the hand-sketch
// editor is flat), so the grid is drawn in pixels from the plane's own millimetres (pxOf, mmOf). Redrawn on pointer
// moves only; nothing runs at rest. Reduced motion: no ring; the grid shows and fades by opacity.
//     SketchGrid { active; pxOf: function ([u, v]) { return point }; mmOf: function (x, y) { return [u, v] }
//                  snapMm; mmPerPx; pointer; pointerIn }      and ping(x, y) when a point is placed
Item {
    id: sg
    property bool active: false
    property var pxOf: function (p) { return Qt.point(0, 0) }
    property var mmOf: function (x, y) { return null }
    property real snapMm: 1
    property real mmPerPx: 0.1
    property point pointer: Qt.point(-1, -1)
    property bool pointerIn: false
    function ping(x, y) { if (!Theme.reduced && on) { ring.x = x; ring.y = y; pulse.restart() } }
    enabled: false
    readonly property bool on: active
    // the grid's step: the snap step, thinned to 1, 5, 10 or 50 mm until lines are at least 8 px apart
    readonly property real step: { var g = snapMm, s = [g, 1, 5, 10, 50, 100]; for (var i = 0; i < s.length; i++) if (s[i] >= g && s[i] / Math.max(1e-6, mmPerPx) >= 8) return s[i]; return 100 }
    readonly property real reachPx: Feel.gridNear ? Theme.s16 * 1.75 : Math.max(width, height)
    property point at: Qt.point(-1, -1)
    property real lit: 0
    Behavior on lit { NumberAnimation { duration: sg.lit > 0.5 ? Theme.develop : Theme.fast } }
    Timer { id: hold; interval: Theme.slow; onTriggered: sg.lit = 0 }
    onPointerChanged: { if (!on) return; at = pointer; lit = 1; hold.stop(); cv.requestPaint() }
    onPointerInChanged: if (!pointerIn) hold.restart()
    Canvas {
        id: cv
        anchors.fill: parent
        visible: sg.on && sg.lit > 0.001
        opacity: sg.lit
        renderStrategy: Canvas.Cooperative
        onPaint: {
            var c = getContext("2d"); c.reset()
            if (!sg.on || sg.at.x < 0) return
            var m = sg.mmOf(sg.at.x, sg.at.y)
            if (!m) return
            var R = sg.reachPx, rmm = R * sg.mmPerPx, g = sg.step, seg = 10
            var x0 = Math.floor((m[0] - rmm) / g) * g, x1 = Math.ceil((m[0] + rmm) / g) * g
            var y0 = Math.floor((m[1] - rmm) / g) * g, y1 = Math.ceil((m[1] + rmm) / g) * g
            if ((x1 - x0) / g > 400 || (y1 - y0) / g > 400) return
            var base = Theme.lineBase
            c.lineWidth = 1
            function line(ax, ay, bx, by, major) {            // a grid line in short pieces, each as strong as it is near
                for (var k = 0; k < seg; k++) {
                    var p = sg.pxOf([ax + (bx - ax) * k / seg, ay + (by - ay) * k / seg]), q = sg.pxOf([ax + (bx - ax) * (k + 1) / seg, ay + (by - ay) * (k + 1) / seg])
                    var d = Math.hypot((p.x + q.x) / 2 - sg.at.x, (p.y + q.y) / 2 - sg.at.y)
                    var a = Feel.gridNear ? Math.max(0, 1 - d / R) : 1
                    a = a * a * (3 - 2 * a) * (major ? 0.32 : 0.16) * (Theme.dark ? 1 : 1.4)
                    if (a < 0.01) continue
                    c.strokeStyle = Qt.rgba(base.r, base.g, base.b, a)
                    c.beginPath(); c.moveTo(Math.round(p.x) + 0.5, Math.round(p.y) + 0.5); c.lineTo(Math.round(q.x) + 0.5, Math.round(q.y) + 0.5); c.stroke()
                }
            }
            for (var x = x0; x <= x1 + 1e-9; x += g) line(x, y0, x, y1, Math.abs(x / (g * 5) - Math.round(x / (g * 5))) < 1e-6)
            for (var y = y0; y <= y1 + 1e-9; y += g) line(x0, y, x1, y, Math.abs(y / (g * 5) - Math.round(y / (g * 5))) < 1e-6)
        }
    }
    // the ring a placed point sends out along the grid
    Rectangle {
        id: ring
        property real r: 0
        width: 2 * r; height: width; radius: r
        transform: Translate { x: -ring.r; y: -ring.r }
        color: "transparent"; border.width: 1; border.color: Theme.datum
        opacity: 0; visible: opacity > 0
        ParallelAnimation { id: pulse
            NumberAnimation { target: ring; property: "r"; from: 4; to: Theme.s12; duration: Theme.mark; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            NumberAnimation { target: ring; property: "opacity"; from: 0.55; to: 0; duration: Theme.mark } }
    }
}
