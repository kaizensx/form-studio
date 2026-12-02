import QtQuick
import QtQuick.Shapes as QS

// Waiting on you: a faint arc of light travelling slowly round one control's outline. It means exactly one thing,
// the work is stopped until you act here, so at most one control in the window shows it (Feel.waitingOn: the newest
// claim wins) and it stops the moment it is answered. Put it inside the control, like Glow:
//     Waiting { key: "measure-ask"; waiting: !answered; radius: card.radius }
// The arc is a dash about a sixth of the outline, its ends softened by two fainter, longer dashes around it.
// Software rendering and reduced motion: the outline is drawn in datum at 40 %, still.
Item {
    id: w
    property string key: ""
    property bool waiting: false
    property real radius: Theme.rLg
    readonly property bool mine: waiting && key !== "" && Feel.waitingOn === key
    anchors.fill: parent
    enabled: false
    z: 6
    property string _held: ""
    function sync() {
        var want = waiting && key ? key : ""
        if (_held && _held !== want) Feel.releaseWait(_held)
        if (want && want !== _held) Feel.claimWait(want)
        _held = want
    }
    onWaitingChanged: sync()
    onKeyChanged: sync()
    Component.onCompleted: sync()
    Component.onDestruction: if (_held) Feel.releaseWait(_held)
    readonly property bool still: Theme.reduced || GraphicsInfo.api === GraphicsInfo.Software
    opacity: mine ? 1 : 0
    visible: opacity > 0.001
    Behavior on opacity { NumberAnimation { duration: w.mine ? Theme.slow : Theme.exit } }
    Accessible.ignored: true

    // the still edge
    Rectangle { visible: w.still; anchors.fill: parent; radius: w.radius; color: "transparent"; border.width: 1.5; border.color: Theme.alpha(Theme.datum, 0.4) }

    // the travelling arc
    readonly property real sw: 1.5
    readonly property real r: Math.min(radius, width / 2, height / 2)
    readonly property real per: Math.max(1, 2 * (width + height) - 8 * r + 2 * Math.PI * r)
    property real phase: 0                    // 0..1 round the outline
    NumberAnimation on phase { running: w.mine && !w.still && w.visible; from: 0; to: 1; duration: Theme.waitTurn; loops: Animation.Infinite }
    QS.Shape {
        visible: !w.still
        anchors.fill: parent
        preferredRendererType: QS.Shape.CurveRenderer
        WaitArc { w: w; len: 0.26; alpha: 0.12 }
        WaitArc { w: w; len: 0.2; alpha: 0.22 }
        WaitArc { w: w; len: 0.14; alpha: 0.55 }
    }
}
