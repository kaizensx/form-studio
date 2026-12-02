import QtQuick
import QtQuick.Shapes as QS

// One dash of the waiting ring (Waiting.qml): `len` of the outline, at `alpha`, centred on w.phase.
QS.ShapePath {
    property var w                          // the Waiting item: its size, radius, outline length and phase
    property real len: 1                // share of the outline
    property real alpha: 1
    strokeColor: Theme.alpha(Theme.datum, alpha); strokeWidth: w.sw; fillColor: "transparent"
    capStyle: QS.ShapePath.RoundCap
    strokeStyle: QS.ShapePath.DashLine
    dashPattern: [w.per * len / w.sw, w.per * (1 - len) / w.sw]
    dashOffset: -(w.phase * w.per - w.per * len / 2) / w.sw
    startX: w.r; startY: 0.75
    PathLine { x: w.width - w.r; y: 0.75 }
    PathArc { x: w.width - 0.75; y: w.r; radiusX: w.r - 0.75; radiusY: w.r - 0.75 }
    PathLine { x: w.width - 0.75; y: w.height - w.r }
    PathArc { x: w.width - w.r; y: w.height - 0.75; radiusX: w.r - 0.75; radiusY: w.r - 0.75 }
    PathLine { x: w.r; y: w.height - 0.75 }
    PathArc { x: 0.75; y: w.height - w.r; radiusX: w.r - 0.75; radiusY: w.r - 0.75 }
    PathLine { x: 0.75; y: w.r }
    PathArc { x: w.r; y: 0.75; radiusX: w.r - 0.75; radiusY: w.r - 0.75 }
}
