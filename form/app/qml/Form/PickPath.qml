import QtQuick

// What is picked, and what holds it: Design › Part › Feature › Face, a slim capsule at the foot of the stage while
// something is selected. A click on a level selects that level (the face's feature, the feature's part, nothing);
// Alt+Up selects the parent level, Alt+Down goes back to the child last left. Levels that stay keep their place when
// the path changes; new ones arrive at the end, old ones leave from where they were, and the capsule's width follows.
// A long path folds its middle into "…", which opens on a click. Reduced motion: levels come and go by opacity.
Glass {
    id: pp
    objectName: "pickPath"
    property var levels: []                 // [{ key, kind, text, act }] from the outermost
    property var lastHit: null              // the last pick on the part: { part, feature, kind }
    property bool unfolded: false
    property bool shortcuts: true           // Alt+Up and Alt+Down: only the stage's path owns them
    property var _child: null               // the level last left by Alt+Up, for Alt+Down
    source: Store.backdrop
    radius: height / 2
    height: 32
    width: Math.min(maxW, list.contentWidth + 16)
    property real maxW: 600
    Behavior on width { enabled: !Theme.reduced; Glide { duration: Theme.ui } }
    visible: levels.length > 1
    opacity: visible ? 1 : 0
    Accessible.role: Accessible.PageTabList
    Accessible.name: "Selection path: " + levels.map(function (l) { return l.text }).join(", ")

    readonly property bool folds: levels.length > 4 && !unfolded
    // the levels shown: the ends, with the middle folded into one "…" when the path is long
    readonly property var shown: folds ? [levels[0], { key: "fold", kind: "fold", text: "…" }].concat(levels.slice(-2)) : levels
    // keep a ListModel in step with `shown`: a shared prefix stays, the rest leaves and arrives (keyed, so a level that
    // stays is the same delegate)
    ListModel { id: lm }
    onShownChanged: {
        var i = 0
        while (i < lm.count && i < shown.length && lm.get(i).key === shown[i].key) { lm.setProperty(i, "text", shown[i].text); i++ }
        while (lm.count > i) lm.remove(lm.count - 1)
        for (var k = i; k < shown.length; k++) lm.append({ key: shown[k].key, kind: shown[k].kind, text: shown[k].text })
    }
    function act(i) {
        var l = shown[i]
        if (!l) return
        if (l.kind === "fold") { unfolded = true; return }
        var full = levels.filter(function (x) { return x.key === l.key })[0]
        if (full && full.act) full.act()
    }
    function up() {
        if (levels.length < 2) return
        _child = levels[levels.length - 1]
        var p = levels[levels.length - 2]
        if (p.act) p.act()
    }
    function down() { if (_child && _child.act) { var c = _child; _child = null; c.act() } }
    Shortcut { sequence: "Alt+Up"; enabled: pp.shortcuts && pp.visible && !!pp.Window.window; onActivated: pp.up() }
    Shortcut { sequence: "Alt+Down"; enabled: pp.shortcuts && !!pp._child && !!pp.Window.window; onActivated: pp.down() }
    onLevelsChanged: if (levels.length <= 4) unfolded = false

    ListView {
        id: list
        x: 8; height: parent.height; width: parent.width - 16
        orientation: ListView.Horizontal; interactive: false; clip: true
        model: lm
        spacing: 0
        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.ui } }
        remove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.exit } }
        displaced: Transition { NumberAnimation { property: "x"; duration: Theme.move(Theme.ui); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove } }
        delegate: Item {
            id: crumb
            required property int index
            required property string text
            required property string kind
            readonly property bool last: index === lm.count - 1
            width: sep.width + lbl.implicitWidth + 16; height: list.height
            Txt { id: sep; visible: crumb.index > 0; width: visible ? implicitWidth + 2 : 0; text: "›"; tone: 3; anchors.verticalCenter: parent.verticalCenter }
            Rectangle { x: sep.width + 2; anchors.verticalCenter: parent.verticalCenter; width: lbl.implicitWidth + 12; height: 24; radius: 12
                color: cm.pressed ? Theme.washPress : cm.containsMouse && !crumb.last ? Theme.washHover : "transparent"
                Behavior on color { Tint {} }
                Txt { id: lbl; anchors.centerIn: parent; text: crumb.text; wrapMode: Text.NoWrap; font.pixelSize: 12
                    font.weight: crumb.last ? Theme.wSemi : Theme.wMedium; color: crumb.last ? Theme.ink : Theme.ink2
                    mono: crumb.kind === "face" || crumb.kind === "edge" || crumb.kind === "point" } }
            MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; enabled: !crumb.last; cursorShape: crumb.last ? Qt.ArrowCursor : Qt.PointingHandCursor
                onClicked: pp.act(crumb.index) }
            Accessible.role: Accessible.PageTab
            Accessible.name: crumb.text
            Accessible.selected: crumb.last
        }
    }
}
