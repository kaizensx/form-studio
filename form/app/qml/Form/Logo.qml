import QtQuick
import QtQuick.Window
import QtQuick.Shapes
import "LogoPaths.js" as LP

// The Form Studio mark and wordmark, drawn as vectors in Theme colours (sources and rules: brand/README.md).
// The mark is the Matriz: a chamfered plate with the F cut out of it, and the datum square at its top left. The
// geometry is the owner's (brand/masters/), in a 98-unit square; every corner is moved to the nearest device pixel,
// so the mark stays sharp at any size. `size` is the mark's height. The lockup is the owner's: the wordmark starts
// 139 units from the mark's left edge and 24 units down, at 0.067 units per font unit (brand/lockup.svg).
//
// The reveal (Splash.qml) drives the cut: `stock` fades the plate in, `land` brings the datum down, `chamferBig`
// and `chamfer` cut the corners, `plunge` cuts the F's stem and `armTop` / `armMid` its two arms. At rest all are 1.
Item {
    id: lg
    property int size: 12
    property bool mark: true
    property bool word: true
    property color part: Theme.markPart
    property color origin: Theme.markOrigin
    property color ink: Theme.markInk      // "Form"
    property color ink2: Theme.markInk2    // "Studio", lighter
    // the reveal: 0 = uncut stock, 1 = the finished mark
    property real stock: 1
    property real land: 1
    property real chamferBig: 1
    property real chamfer: 1
    property real plunge: 1
    property real armTop: 1
    property real armMid: 1
    property real wordIn: 1

    readonly property real u: size / LP.side                    // one unit of the owner's 98 square
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real markW: mark ? size : 0
    readonly property real cap: LP.capHeight * LP.wordK * u
    readonly property real k: LP.wordK * u
    readonly property real wordX: mark ? LP.wordX * u : 0
    readonly property real wordW: word ? LP.width * k : 0

    implicitWidth: Math.ceil(word ? wordX + wordW : markW)
    implicitHeight: size
    baselineOffset: Math.round(LP.wordY * u + cap)

    function px(v) { return Math.round(v * lg.u * lg.dpr) / lg.dpr }
    function ring(pts) {
        var s = ""
        for (var i = 0; i < pts.length; i++) s += (i ? " L " : "M ") + px(pts[i][0]) + " " + px(pts[i][1])
        return s + " Z "
    }
    // the plate as it is being machined; with every progress at 1 it is exactly LP.outer and LP.pocket
    readonly property string plate: {
        var b = chamferBig, c = chamfer
        var outer = [[46 * b, 0], [98 - 14 * c, 0], [98, 14 * c], [98, 98], [14 * c, 98], [0, 98 - 14 * c], [0, 46 * b]]
        var d = ring(outer)
        if (plunge > 0) {
            var y = 23 + 54 * plunge, xa = 47 + 29 * armTop, xb = 47 + 19 * armMid
            d += ring([[30, 23], [xa, 23], [xa, Math.min(39, y)], [47, Math.min(39, y)], [47, Math.min(47, y)], [xb, Math.min(47, y)],
                       [xb, Math.min(62, y)], [47, Math.min(62, y)], [47, y], [30, y]])
        }
        return d
    }

    Item {
        visible: lg.mark
        width: lg.size; height: lg.size
        Shape {
            anchors.fill: parent
            opacity: lg.stock
            preferredRendererType: Shape.CurveRenderer
            ShapePath { fillColor: lg.part; strokeColor: "transparent"; fillRule: ShapePath.OddEvenFill
                PathSvg { path: lg.plate } }
        }
        Rectangle {                                                        // the datum
            width: lg.px(18); height: width; color: lg.origin
            y: -lg.px(14) * (1 - lg.land); opacity: Math.min(1, lg.land * 1.6)
        }
    }
    Shape {
        visible: lg.word
        x: lg.wordX - 10 * lg.u * (1 - lg.wordIn); y: LP.wordY * lg.u
        opacity: lg.wordIn
        width: lg.wordW; height: lg.cap
        preferredRendererType: Shape.CurveRenderer
        ShapePath { fillColor: lg.ink; strokeColor: "transparent"; fillRule: ShapePath.WindingFill; scale: Qt.size(lg.k, lg.k)
            PathSvg { path: LP.form } }
        ShapePath { fillColor: lg.ink2; strokeColor: "transparent"; fillRule: ShapePath.WindingFill; scale: Qt.size(lg.k, lg.k)
            PathSvg { path: LP.studio } }
    }
}
