import QtQuick

// One row of the Bench (direction I, decision 4): the same grammar for a feature, a study, a route and a document.
//   a state dot · a name · a number · the word that says how the number is known
// state: "ok" | "warn" | "fail" | "none" (not run: a ring) | "stale" (an amber ring) | "live" (running, cyan).
// A row with no number says its state in words in the number's place (`word`: not run, describes r05, needs joints);
// a row that cannot run is `dim`. The selected row is on raised glass with its evidence word lit; what it opens is
// drawn under the list (BenchCard), never inside the row. While the pointer is on a row, the feature or region it is
// about (`lights`) is lit on the part, and its run mark stands in the tail (`runIcon`; empty: none).
Item {
    id: br
    property string state: "none"
    property string name: ""
    property string sub: ""              // a second line under the name (the Bench sheet's rows); empty: one line
    property string value: ""
    property string evidence: ""
    property string word: ""             // the state in words, when there is no number to show
    property color wordColor: Theme.ink3
    property bool dim: false
    property bool selected: false
    property bool chevron: false         // the row leads back: a ‹ in the gutter
    property string lights: ""           // a feature id: lit on the part while the pointer is on the row
    property string runIcon: ""          // the run mark under the pointer
    property string runTip: ""
    property string tip: ""
    property int gutter: 28              // where the dot's column begins
    property bool starred: false         // pinned: it leads its chapter and is in the ribbon's More (Store.benchStar)
    property bool starrable: false
    signal starClicked()
    readonly property bool hovered: bm.containsMouse || gm.containsMouse || sm.containsMouse
    readonly property int line: sub !== "" ? 50 : 32
    signal clicked()
    signal run()
    width: parent ? parent.width : 0
    height: line
    readonly property color dot: state === "ok" ? Theme.pass : state === "warn" || state === "stale" ? Theme.amber : state === "fail" ? Theme.signal : state === "live" ? Theme.datum : Theme.ink3
    readonly property bool ring: state === "none" || state === "stale"
    Rectangle { anchors.fill: parent; radius: 10
        color: br.selected ? Theme.glass2 : bm.pressed ? Theme.washPress : br.hovered ? Theme.washHover : "transparent"
        Behavior on color { Tint {} } }
    Item { x: br.gutter; width: 22; height: br.line; opacity: br.dim ? 0.5 : 1
        Icon { visible: br.chevron; anchors.centerIn: parent; name: "chevron_left"; size: 13; color: Theme.ink3 }
        Rectangle { id: mark; objectName: "benchDot"; visible: !br.chevron; anchors.centerIn: parent; width: 7; height: 7; radius: 3.5
            color: br.ring ? "transparent" : br.dot; border.width: br.ring ? 1.5 : 0; border.color: br.dot
            Glow { color: Theme.datum; blur: 8; strength: 0.8; on: br.state === "live" }
            SequentialAnimation on opacity { running: br.state === "live" && !Theme.reduced && br.visible; loops: Animation.Infinite
                NumberAnimation { to: 0.45; duration: 620; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 620; easing.type: Easing.InOutSine } } }
        // a row whose verdict changed (a re-run, a rebuild): its mark morphs to the new state, holds, and gives the
        // dot back, so only the rows that changed move (StateMark.qml). Never on first draw.
        StateMark { id: sMark; objectName: "benchStateMark"; anchors.centerIn: parent; size: 12; visible: opacity > 0.01; opacity: 0
            kind: br.verdict; color: br.dot }
        SequentialAnimation { id: changed
            PropertyAction { target: mark; property: "opacity"; value: 0 }
            NumberAnimation { target: sMark; property: "opacity"; to: 1; duration: Theme.fast }
            PauseAnimation { duration: 1400 }
            NumberAnimation { target: sMark; property: "opacity"; to: 0; duration: Theme.exit }
            NumberAnimation { target: mark; property: "opacity"; to: 1; duration: Theme.fast } } }
    readonly property string verdict: state === "ok" ? "ok" : state === "fail" ? "fail" : state === "warn" ? "warn" : ""
    property string _seen: ""
    property bool _drawn: false
    Component.onCompleted: { _seen = verdict; _drawn = true }
    onVerdictChanged: {
        if (_drawn && verdict !== "" && _seen !== "" && verdict !== _seen && !chevron) changed.restart()
        if (verdict !== "") _seen = verdict
    }
    Column { x: br.gutter + 30; anchors.verticalCenter: parent.verticalCenter; width: Math.max(40, (star.visible ? star.x : tail.x) - x - 8); spacing: 1; opacity: br.dim ? 0.5 : 1
        Txt { id: nm; width: parent.width; text: br.name; font.weight: br.selected ? Theme.wSemi : Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap }
        Txt { visible: br.sub !== ""; width: parent.width; text: br.sub; kind: "fine"; tone: 3; elide: Text.ElideRight; wrapMode: Text.NoWrap } }
    // the tail: the number and how it is known, or the state in words. In the sheet's two-line rows they stack.
    Grid { id: tail; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
        // on one line the name would be cut (Mass & inertia beside "no material chosen" and COMPUTED in the docked
        // pane): the number and its evidence word stack, right-aligned, and the name keeps its words (frame-fit)
        readonly property bool crowded: br.sub === "" && br.word === "" && ev.text !== ""
            && br.gutter + 30 + Math.ceil(nm.implicitWidth) + 8 + Math.ceil(val.implicitWidth) + 9 + Math.ceil(ev.implicitWidth) + 10 + (star.visible ? star.width + 4 : 0) > br.width
        // as many columns as cells shown: an empty third column kept its spacing and stood the tail 18 px short of the edge
        columns: br.sub !== "" || crowded ? 1 : Math.max(1, (val.text !== "" ? 1 : 0) + (ev.text !== "" ? 1 : 0) + (br.word !== "" ? 1 : 0)); columnSpacing: 9; rowSpacing: 2; horizontalItemAlignment: Grid.AlignRight; verticalItemAlignment: Grid.AlignVCenter
        opacity: go.visible ? 0 : 1
        readonly property real room: Math.max(60, br.width - br.gutter - 30 - Math.min(Math.ceil(nm.implicitWidth) + 2, br.width * 0.5) - 30)      // the name first: the number takes what is left
        Txt { id: val; objectName: "benchValue"; visible: text !== ""; mono: true; font.pixelSize: br.sub !== "" ? 12 : 11; font.weight: Theme.wMedium; tone: br.sub !== "" ? 1 : 2
            text: br.word !== "" ? "" : br.value; opacity: br.dim ? 0.5 : 1; wrapMode: Text.NoWrap; elide: Text.ElideRight
            // a short number (the engine's `row`, at most 28 characters: SF 2.41, gap 3.000 mm, no editable
            // features; form/studies.py row()) is always whole and the name gives way to it; only a longer sentence
            // standing in for one (an entry with no `row`) is cut to the room
            width: br.value.length <= 28 ? implicitWidth : Math.min(implicitWidth, tail.room - (br.sub !== "" ? 0 : ev.implicitWidth + 9)) }
        Ev { id: ev; visible: text !== ""; text: br.word !== "" ? "" : br.evidence; lit: br.selected }
        Txt { objectName: "benchState"; visible: text !== ""; font.pixelSize: 11; color: br.wordColor; opacity: br.dim ? 0.75 : 1
            text: br.word; wrapMode: Text.NoWrap; elide: Text.ElideRight; width: Math.min(implicitWidth, tail.room) } }
    MouseArea { id: bm; anchors.fill: parent; hoverEnabled: true; onClicked: br.clicked()
        onContainsMouseChanged: if (br.lights !== "" && Store.viewer) Store.viewer.hovered = containsMouse ? br.lights : (Store.viewer.hovered === br.lights ? "" : Store.viewer.hovered) }
    Item { id: go; objectName: "benchRun"; anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24
        visible: br.runIcon !== "" && br.hovered && br.word !== ""
        Rectangle { anchors.fill: parent; radius: 7; color: gm.containsMouse ? Theme.plate4 : Theme.plate3 }
        Icon { anchors.centerIn: parent; size: 12; color: Theme.ink; name: br.runIcon }
        MouseArea { id: gm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: br.run() } }
    // the star: on the row while the pointer is on it, and always once it is starred (in the brand's accent)
    Item { id: star; objectName: "benchStar"; width: 22; height: 22; anchors.verticalCenter: parent.verticalCenter
        x: Math.round(Math.min(tail.x, go.x) - width - 4)
        visible: br.starrable && (br.starred || br.hovered)
        Rectangle { anchors.fill: parent; radius: 6; color: sm.containsMouse ? Theme.washHover : "transparent" }
        Icon { anchors.centerIn: parent; size: 12; name: "star"; color: br.starred ? Theme.datum : Theme.ink3; opacity: br.starred || sm.containsMouse ? 1 : 0.7 }
        MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: br.starClicked() } }
    Tip { show: sm.containsMouse; text: br.starred ? "Unstar: it goes back to its place in the list" : "Star: it leads its chapter and is in the ribbon's More, on every design" }
    Tip { show: bm.containsMouse && !gm.containsMouse && !sm.containsMouse && br.tip !== ""; text: br.tip }
    Tip { show: gm.containsMouse && br.runTip !== ""; text: br.runTip }
}
