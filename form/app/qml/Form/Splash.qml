import QtQuick
import FormNative

// The opening screen while the engine starts, about a second.
//
// One idea: the mark is a datum and a machined plate, so the app opens the way a part is made. Two construction lines
// come in from the window's edges and meet where the datum lands; then the plate is machined from square stock, the
// chamfers first and the F pocket after (its stem plunged, then its two arms fed out), and the name sets beside it
// as the brand lockup. The timeline is brand/build.py's TIMELINE (the website's brand/animated-*.svg uses the same
// numbers): 0.86 s in all. The lockup is centred in the window and the one status line sits centred under it; that
// line says what the engine is really doing.
//
// The hand-off is the point: when the app is ready the lockup travels to where the top bar's logo sits and lands on it
// at the same size, while the plate fades to show Home behind. There is no cut, no flash, and the logo you watched
// being made is the one that stays. `landOn` is that logo (see Main.qml). If the engine is ready before the mark is
// finished, the hand-off waits for it.
// Reduced motion: the finished lockup, then a plain fade.
Item {
    id: sp
    objectName: "splash"
    property bool done: false
    property string status: ""                        // what is really happening (Store.bootStatus); empty shows no words
    property Item landOn: null                        // the top bar's Logo; without one it lands top left
    property point landing: Qt.point(24, 15)
    property int landingSize: 14
    readonly property int s: 98                       // the mark's height here: one px per unit of the owner's square
    readonly property real u: s / 98
    property bool built: calm                         // the reveal has finished
    readonly property bool calm: Theme.reduced
    readonly property real homeX: Math.round((width - lock.width) / 2)
    readonly property real homeY: Math.round(height * 0.46 - s / 2)
    // 0 while it waits in the middle, 1 once it has landed on the top bar
    property real go: 0
    readonly property bool showing: plate.opacity > 0.001 || lock.opacity > 0.001      // false once it has handed over
    visible: showing
    readonly property bool carrying: showing && go < 1      // the lockup is still on its way: the top bar holds its own logo back until it lands

    onDoneChanged: if (done && built) handOver()
    onBuiltChanged: if (done && built) handOver()
    function handOver() {
        if (leave.running || go > 0) return
        if (landOn) { landing = landOn.mapToItem(sp, 0, 0); landingSize = landOn.size }
        if (calm) { go = 1; lock.opacity = 0 }          // no travel: the real logo is already there under the fade
        leave.start()
    }
    SequentialAnimation { id: leave
        ParallelAnimation {
            NumberAnimation { target: quiet; property: "opacity"; to: 0; duration: Theme.exit }
            NumberAnimation { target: sp; property: "go"; to: 1; duration: Theme.move(Theme.screen + 80); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove }
            SequentialAnimation { PauseAnimation { duration: Theme.move(60) }
                NumberAnimation { target: plate; property: "opacity"; to: 0; duration: Theme.screen; easing.type: Easing.OutCubic } } }
        // it has landed on the real logo: let go of it
        NumberAnimation { target: lock; property: "opacity"; to: 0; duration: Theme.exit } }

    // the room the app opens in: the key light falls on the mark. It fades to show Home, which stands in the same room.
    Item { id: plate; anchors.fill: parent
        Rectangle { anchors.fill: parent; color: Theme.plate }
        Room { anchors.fill: parent; poolX: 0.5; poolY: 0.46; poolW: 820; poolH: 440; poolK: Theme.dark ? 0.16 : 1 }
        MouseArea { anchors.fill: parent; enabled: !sp.done; hoverEnabled: true; onWheel: function (w) { w.accepted = true } } }

    // everything that belongs to the splash only and leaves first: the construction lines and the status
    Item { id: quiet; anchors.fill: parent
        readonly property real ox: sp.homeX + 9 * sp.u          // the datum's centre
        readonly property real oy: sp.homeY + 9 * sp.u
        property real reach: sp.calm ? 1 : 0                    // how far the lines have been drawn, 0..1
        NumberAnimation on reach { running: !sp.calm; to: 1; duration: 420; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
        // X comes in from the left edge and Y from the top, and they meet at the datum. They are drawn outward from the origin and are faintest far from it.
        Rectangle { y: Math.round(quiet.oy); height: 1; width: Math.round(quiet.ox * quiet.reach); x: Math.round(quiet.ox - width)
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0.04) } GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0.42) } } }
        Rectangle { x: Math.round(quiet.ox); width: 1; height: Math.round(quiet.oy * quiet.reach); y: Math.round(quiet.oy - height)
            gradient: Gradient {
                GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0.04) } GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0.42) } } }
        // ticks every 18 units along both: the datum's own size, the module of the mark
        Repeater { model: 10
            Rectangle { required property int index; readonly property int n: index + 2
                x: Math.round(quiet.ox - n * 18 * sp.u); y: Math.round(quiet.oy) - 3; width: 1; height: 7; color: Theme.datum
                opacity: quiet.reach * Math.max(0, 0.5 - n * 0.06) } }
        Repeater { model: 10
            Rectangle { required property int index; readonly property int n: index + 2
                y: Math.round(quiet.oy - n * 18 * sp.u); x: Math.round(quiet.ox) - 3; height: 1; width: 7; color: Theme.datum
                opacity: quiet.reach * Math.max(0, 0.5 - n * 0.06) } }

        Column { anchors.horizontalCenter: parent.horizontalCenter; y: Math.round(sp.homeY + sp.s + 56); spacing: 12
            opacity: sp.calm ? 1 : 0
            // the status arrives with the name, so it is never read under half a lockup
            SequentialAnimation on opacity { running: !sp.calm; PauseAnimation { duration: 600 } NumberAnimation { to: 1; duration: 220; easing.type: Easing.OutCubic } }
            // Indeterminate, always: how long the kernel takes is not known and nothing feeds this a real fraction, so it
            // never pretends to be one. It says "working", the line under it says on what.
            Rectangle { id: rail; width: 120; height: 2; radius: 1; color: Theme.rule2; clip: true; anchors.horizontalCenter: parent.horizontalCenter
                Rectangle { id: seg; width: 40; height: 2; radius: 1; color: Theme.datum; x: sp.calm ? 40 : -width
                    SequentialAnimation on x { loops: Animation.Infinite; running: sp.visible && !sp.calm && !sp.done
                        NumberAnimation { from: -seg.width; to: rail.width; duration: 1100; easing.type: Easing.InOutCubic } PauseAnimation { duration: 120 } } } }
            Txt { objectName: "splashStatus"; kind: "fine"; tone: 3; text: sp.status; anchors.horizontalCenter: parent.horizontalCenter
                height: Theme.tFine + 4 } }          // the row keeps its height when there are no words
        Txt { anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 28; mono: true; font.pixelSize: Theme.tFine; tone: 4
            text: Bridge.version }
    }

    // the lockup: drawn at 98, it lands on the top bar at `landingSize` (the same drawing, scaled about its corner)
    Item {
        id: lock
        width: word.implicitWidth; height: sp.s
        transformOrigin: Item.TopLeft
        x: sp.homeX + (sp.landing.x - sp.homeX) * sp.go
        y: sp.homeY + (sp.landing.y - sp.homeY) * sp.go
        scale: 1 + (sp.landingSize / sp.s - 1) * sp.go
        // the mark and the name, made: the datum lands, the corners are cut, the F pocket is cut
        Logo { id: word; size: sp.s
            stock: sp.calm ? 1 : 0; land: sp.calm ? 1 : 0; chamferBig: sp.calm ? 1 : 0; chamfer: sp.calm ? 1 : 0
            plunge: sp.calm ? 1 : 0; armTop: sp.calm ? 1 : 0; armMid: sp.calm ? 1 : 0; wordIn: sp.calm ? 1 : 0 }
        // brand/build.py TIMELINE, in ms: stock 0-120, datum 0-240, big chamfer 160-420, small chamfers 220-440,
        // stem 400-580, top arm 520-720, middle arm 560-760, the name 600-860. All with Theme.easeOut.
        ParallelAnimation {
            running: !sp.calm
            onFinished: sp.built = true
            NumberAnimation { target: word; property: "stock"; to: 1; duration: 120; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            NumberAnimation { target: word; property: "land"; to: 1; duration: 240; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            SequentialAnimation { PauseAnimation { duration: 160 }
                NumberAnimation { target: word; property: "chamferBig"; to: 1; duration: 260; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            SequentialAnimation { PauseAnimation { duration: 220 }
                NumberAnimation { target: word; property: "chamfer"; to: 1; duration: 220; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            SequentialAnimation { PauseAnimation { duration: 400 }
                NumberAnimation { target: word; property: "plunge"; to: 1; duration: 180; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            SequentialAnimation { PauseAnimation { duration: 520 }
                NumberAnimation { target: word; property: "armTop"; to: 1; duration: 200; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            SequentialAnimation { PauseAnimation { duration: 560 }
                NumberAnimation { target: word; property: "armMid"; to: 1; duration: 200; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            SequentialAnimation { PauseAnimation { duration: 600 }
                NumberAnimation { target: word; property: "wordIn"; to: 1; duration: 260; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        }
    }
}
