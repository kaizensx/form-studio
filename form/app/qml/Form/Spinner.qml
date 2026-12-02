import QtQuick
import QtQuick.Window
import QtQuick.Shapes

// Indeterminate progress: the Matriz (Logo.qml, brand/README.md) machined over and over, small. The datum holds
// still; the stock fades in, its corners are cut, then the F's stem and its two arms, it holds, and the next piece of
// stock comes in. The same cut as the opening screen (Splash.qml), in 1.4 s: a quick loop reads as a quick app.
// With reduced motion it is the finished mark, its datum breathing slowly; stopped, the finished mark at rest.
//
// By default it is the mark itself: the plate in Theme.markPart, the datum in the accent. Given another `color` (a
// primary button passes its ink, a tool its own hue) it is one colour, as the mono mark: the datum in `color`, the
// plate a quieter tone of it, so it reads on any ground it is put on. Every corner lands on a device pixel, as in
// Logo.qml. The plate is one ShapePath whose corners are numeric bindings: no strings or arrays are made per frame.
//
// phase says what the agent is doing, each a small variation of the same mark (no new art):
//   build  the whole cut, as above (the default)        read   the mark rests cut, the datum breathes slowly
//   check  the top arm is re-cut, a short scan           write  the middle arm ticks like a caret
//   wait   still and lit: it is waiting for you          Reduced motion: the finished mark, its datum breathing.
Item {
    id: sp
    property bool running: visible
    property int size: 14
    property string phase: "build"
    property color color: Theme.datum                     // the datum; the accent draws the mark in its own colours
    readonly property bool brand: Qt.colorEqual(color, Theme.markOrigin)
    readonly property color plate: brand ? Theme.markPart : Theme.alpha(color, 0.62)
    implicitWidth: size; implicitHeight: size
    width: size; height: size

    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real k: size / 98 * dpr                // one unit of the owner's 98 square, in device pixels
    readonly property bool calm: Theme.reduced || !running || phase === "wait" || phase === "read"
    readonly property bool full: !calm && phase === "build"   // the whole cut; check and write move one arm only

    property real t: 1                                       // 0..1 through one cut
    NumberAnimation on t { running: !sp.calm; from: 0; to: 1; duration: sp.phase === "check" ? 900 : sp.phase === "write" ? 1300 : 1400; loops: Animation.Infinite }
    // each step's share of the loop, eased out (cubic). Each is a binding of its own: a binding that calls a function
    // of the spinner is evaluated once more while the spinner is torn down, and fails there ("is not a function").
    readonly property real stock: !full ? 1 : t < 0.86 ? Math.min(1, 0.2 + t / 0.08) : Math.max(0.2, 1 - (t - 0.86) / 0.12)
    readonly property real big: { if (!full) return 1; var q = Math.max(0, Math.min(1, (t - 0.06) / 0.18)); return 1 - Math.pow(1 - q, 3) }
    readonly property real cham: { if (!full) return 1; var q = Math.max(0, Math.min(1, (t - 0.12) / 0.16)); return 1 - Math.pow(1 - q, 3) }
    readonly property real plunge: { if (!full) return 1; var q = Math.max(0, Math.min(1, (t - 0.28) / 0.16)); return 1 - Math.pow(1 - q, 3) }
    readonly property real armTop: { if (calm) return 1; if (phase === "check") return 0.35 + 0.65 * Math.abs(Math.cos(t * Math.PI)); if (!full) return 1; var q = Math.max(0, Math.min(1, (t - 0.42) / 0.14)); return 1 - Math.pow(1 - q, 3) }
    readonly property real armMid: { if (calm) return 1; if (phase === "write") return t < 0.5 ? 1 : 0; if (!full) return 1; var q = Math.max(0, Math.min(1, (t - 0.50) / 0.14)); return 1 - Math.pow(1 - q, 3) }
    // the pocket as it is cut, in units (Logo.qml `plate`): the stem's foot, then how far each arm reaches
    readonly property real py: 23 + 54 * plunge
    readonly property real xa: 47 + 29 * armTop
    readonly property real xb: 47 + 19 * armMid

    property real breath: 1                                  // the datum at rest, with reduced motion
    SequentialAnimation on breath { running: sp.running && (Theme.reduced || sp.phase === "read"); loops: Animation.Infinite
        NumberAnimation { to: 0.45; duration: 1200; easing.type: Easing.InOutSine }
        NumberAnimation { to: 1; duration: 1200; easing.type: Easing.InOutSine }
        onRunningChanged: if (!running) sp.breath = 1 }

    // the plate is made the first time the spinner is seen: a workspace holds about 130 spinners, nearly all hidden
    // (a button's busy state, a row's running study), and each plate is a shape of 17 segments (launch B5)
    property bool _seen: visible
    onVisibleChanged: if (visible) _seen = true
    Loader { anchors.fill: parent; active: sp._seen; sourceComponent: plateShape }
    Component { id: plateShape
    Shape {
        anchors.fill: parent
        opacity: sp.stock
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: sp.plate; strokeColor: "transparent"; fillRule: ShapePath.OddEvenFill
            // the plate: the large chamfer at the top left, 14-unit chamfers top right and bottom left
            startX: Math.round(46 * sp.big * sp.k) / sp.dpr; startY: 0
            PathLine { x: Math.round((98 - 14 * sp.cham) * sp.k) / sp.dpr; y: 0 }
            PathLine { x: Math.round(98 * sp.k) / sp.dpr; y: Math.round(14 * sp.cham * sp.k) / sp.dpr }
            PathLine { x: Math.round(98 * sp.k) / sp.dpr; y: Math.round(98 * sp.k) / sp.dpr }
            PathLine { x: Math.round(14 * sp.cham * sp.k) / sp.dpr; y: Math.round(98 * sp.k) / sp.dpr }
            PathLine { x: 0; y: Math.round((98 - 14 * sp.cham) * sp.k) / sp.dpr }
            PathLine { x: 0; y: Math.round(46 * sp.big * sp.k) / sp.dpr }
            PathLine { x: Math.round(46 * sp.big * sp.k) / sp.dpr; y: 0 }
            // the F pocket, cut through it
            PathMove { x: Math.round(30 * sp.k) / sp.dpr; y: Math.round(23 * sp.k) / sp.dpr }
            PathLine { x: Math.round(sp.xa * sp.k) / sp.dpr; y: Math.round(23 * sp.k) / sp.dpr }
            PathLine { x: Math.round(sp.xa * sp.k) / sp.dpr; y: Math.round(Math.min(39, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(47 * sp.k) / sp.dpr; y: Math.round(Math.min(39, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(47 * sp.k) / sp.dpr; y: Math.round(Math.min(47, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(sp.xb * sp.k) / sp.dpr; y: Math.round(Math.min(47, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(sp.xb * sp.k) / sp.dpr; y: Math.round(Math.min(62, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(47 * sp.k) / sp.dpr; y: Math.round(Math.min(62, sp.py) * sp.k) / sp.dpr }
            PathLine { x: Math.round(47 * sp.k) / sp.dpr; y: Math.round(sp.py * sp.k) / sp.dpr }
            PathLine { x: Math.round(30 * sp.k) / sp.dpr; y: Math.round(sp.py * sp.k) / sp.dpr }
            PathLine { x: Math.round(30 * sp.k) / sp.dpr; y: Math.round(23 * sp.k) / sp.dpr }
        }
    } }
    Rectangle {                                              // the datum
        width: Math.max(1, Math.round(18 * sp.k)) / sp.dpr; height: width
        color: sp.color; opacity: sp.breath; antialiasing: false
    }
}
