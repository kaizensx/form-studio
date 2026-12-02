import QtQuick

// An empty list or panel says what would be here in one sentence and offers the one action that fills it. Shown only
// when the list is loaded and empty (never while it loads: that keeps its own spinner). When a list becomes empty
// because its last item left, the lines arrive a beat later, one after another (title, sentence, action), so the
// change reads as "now empty", not as a failure to load. Reduced motion: they fade in without rising.
//     EmptyState { shown: loaded && count === 0; icon: "history"; title: "No conversations yet"
//                  text: "Each conversation with the agent lands here with the design it made."; action: "New design"
//                  onAct: ... }
Column {
    id: es
    property bool shown: false
    property string icon: ""
    property string title: ""
    property string text: ""
    property string action: ""             // the one action, or "" when the sentence says what to do
    property string actionIcon: ""
    property bool small: false             // inside a narrow pane: smaller type, no icon
    property bool center: true
    signal act()
    spacing: small ? 4 : 8
    width: parent ? parent.width : 0
    visible: shown
    Accessible.role: Accessible.StaticText
    Accessible.name: title + ". " + text
    property bool _wasFull: false          // the list had items: the empty state arrives with a beat
    property bool _arrive: false
    onShownChanged: {
        if (shown && _wasFull && !Theme.reduced) { _arrive = true; play.restart() } else if (shown) { _arrive = false; reveal(1) }
        if (!shown) _wasFull = true
    }
    Component.onCompleted: reveal(1)
    property real k0: 1
    property real k1: 1
    property real k2: 1
    property real k3: 1
    function reveal(v) { k0 = v; k1 = v; k2 = v; k3 = v }
    SequentialAnimation {
        id: play
        PropertyAction { target: es; properties: "k0,k1,k2,k3"; value: 0 }
        PauseAnimation { duration: Theme.base }
        ParallelAnimation {
            SequentialAnimation { PauseAnimation { duration: 0 } NumberAnimation { target: es; property: "k0"; to: 1; duration: Theme.panel; easing.type: Easing.OutCubic } }
            SequentialAnimation { PauseAnimation { duration: Theme.stagger } NumberAnimation { target: es; property: "k1"; to: 1; duration: Theme.panel; easing.type: Easing.OutCubic } }
            SequentialAnimation { PauseAnimation { duration: Theme.stagger * 2 } NumberAnimation { target: es; property: "k2"; to: 1; duration: Theme.panel; easing.type: Easing.OutCubic } }
            SequentialAnimation { PauseAnimation { duration: Theme.stagger * 3 } NumberAnimation { target: es; property: "k3"; to: 1; duration: Theme.panel; easing.type: Easing.OutCubic } }
        }
    }
    Icon { visible: es.icon !== "" && !es.small; name: es.icon; size: 20; color: Theme.ink3
        anchors.horizontalCenter: es.center ? parent.horizontalCenter : undefined
        opacity: es.k0; transform: Translate { y: Theme.shift(Theme.rise) * (1 - es.k0) } }
    Txt { objectName: "emptyTitle"; text: es.title; width: parent.width; font.weight: Theme.wSemi; font.pixelSize: es.small ? 13 : 15
        horizontalAlignment: es.center ? Text.AlignHCenter : Text.AlignLeft
        opacity: es.k1; transform: Translate { y: Theme.shift(Theme.rise) * (1 - es.k1) } }
    Txt { visible: es.text !== ""; text: es.text; width: parent.width; tone: 2; kind: es.small ? "fine" : "body"; lineHeight: 1.25
        horizontalAlignment: es.center ? Text.AlignHCenter : Text.AlignLeft
        opacity: es.k2; transform: Translate { y: Theme.shift(Theme.rise) * (1 - es.k2) } }
    Item { visible: es.action !== ""; width: parent.width; height: eb.height + (es.small ? 4 : 8)
        opacity: es.k3; transform: Translate { y: Theme.shift(Theme.rise) * (1 - es.k3) }
        Btn { id: eb; objectName: "emptyAction"; y: es.small ? 4 : 8; small: es.small; text: es.action; icon: es.actionIcon
            x: es.center ? (parent.width - width) / 2 : 0; onClicked: es.act() } }
}
