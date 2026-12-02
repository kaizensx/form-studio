import QtQuick
import QtQuick.Shapes as QS

// A state mark that changes instead of swapping: two strokes whose ends travel between a tick (pass), a cross (fail)
// and a closing ring's chord (review), so after a rebuild the eye catches which rows changed state. Drawn only on a
// change of state for the same row, never on first draw: BenchRow lays it over its dot for a moment, then the dot
// returns. Colour follows the state with Tint. Reduced motion: the colour changes, the strokes land at once.
Item {
    id: sm
    property string kind: ""                  // ok | fail | warn | other
    property color color: Theme.ink3
    property real size: 12
    width: size; height: size
    enabled: false
    // each state as two strokes in a unit square: [x1, y1, x2, y2] for stroke A and B
    function geo(s) {
        if (s === "ok") return [[0.16, 0.52, 0.42, 0.76], [0.42, 0.76, 0.86, 0.26]]
        if (s === "fail") return [[0.22, 0.22, 0.78, 0.78], [0.78, 0.22, 0.22, 0.78]]
        if (s === "warn") return [[0.5, 0.18, 0.5, 0.6], [0.5, 0.8, 0.5, 0.82]]
        return [[0.3, 0.5, 0.7, 0.5], [0.3, 0.5, 0.7, 0.5]]
    }
    property var from: geo(kind)
    property var to: geo(kind)
    property real k: 1
    readonly property var g: [0, 1].map(function (i) { return [0, 1, 2, 3].map(function (j) { return (sm.from[i][j] + (sm.to[i][j] - sm.from[i][j]) * sm.k) * sm.size }) })
    property string _was: kind
    onKindChanged: {
        from = geo(_was); to = geo(kind); _was = kind
        k = Theme.reduced ? 1 : 0
        if (!Theme.reduced) morph.restart()
    }
    NumberAnimation { id: morph; target: sm; property: "k"; from: 0; to: 1; duration: Theme.ui; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove }
    property color tint: color
    Behavior on tint { Tint {} }
    QS.Shape {
        anchors.fill: parent
        preferredRendererType: QS.Shape.CurveRenderer
        QS.ShapePath { strokeColor: sm.tint; strokeWidth: 1.6; fillColor: "transparent"; capStyle: QS.ShapePath.RoundCap
            startX: sm.g[0][0]; startY: sm.g[0][1]; PathLine { x: sm.g[0][2]; y: sm.g[0][3] } }
        QS.ShapePath { strokeColor: sm.tint; strokeWidth: 1.6; fillColor: "transparent"; capStyle: QS.ShapePath.RoundCap
            startX: sm.g[1][0]; startY: sm.g[1][1]; PathLine { x: sm.g[1][2]; y: sm.g[1][3] } }
    }
}
