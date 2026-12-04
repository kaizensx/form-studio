import QtQuick

// Toasts: bottom right, newest at the bottom. Each is a pane of glass with a state dot: green when it went well, red
// when it failed. They fade in and rise 8 px, wait (longer for a failure), and leave faster than they came.
//
// The wait is visible: a hairline along each toast's foot runs down with the time it has left, and stops while the
// pointer rests on the stack or the toast has the keyboard. With more than two, older toasts sit compressed behind
// the newest (a step up and a little smaller each); resting the pointer on the stack fans them out to read.
// Each toast is an alert for a screen reader: announced politely, or assertively for a failure. F6 takes the
// keyboard to the newest toast, Up and Down move between them, Esc dismisses the one in focus.
// A toast can sit on a button anywhere (a sheet's, a setup step's Continue): it lets clicks through and turns
// see-through under the pointer, so nothing below is ever blocked.
Item {
    id: tc
    width: 348
    readonly property int n: Store.toasts.length
    readonly property bool fanned: n <= 2 || hov.hovered || focusedIx >= 0
    property int focusedIx: -1
    property bool linkHover: false                   // the pointer is on a toast's Open: it stays solid to be read and pressed
    property var heights: ({})                       // toast id → its card's height
    height: n ? stackH : 0
    // the height of the column when fanned, and where each toast sits (from the bottom): newest at the bottom
    function above(i) {                              // the space taken by toasts newer than i, fanned
        var s = 0, a = Store.toasts
        for (var k = i + 1; k < a.length; k++) s += (heights[a[k].id] || 60) + 8
        return s
    }
    readonly property real stackH: {
        var s = 0, a = Store.toasts
        for (var k = 0; k < a.length; k++) s += (heights[a[k].id] || 60) + (k ? 8 : 0)
        return fanned ? s : (a.length ? heights[a[a.length - 1].id] || 60 : 0) + Math.max(0, Math.min(2, a.length - 1)) * Theme.s2
    }
    HoverHandler { id: hov }
    Shortcut { sequence: "F6"; enabled: tc.n > 0; context: Qt.ApplicationShortcut; onActivated: tc.focusAt(tc.n - 1) }
    function focusAt(i) {
        var it = rep.itemAt(Math.max(0, Math.min(n - 1, i)))
        if (it) it.forceActiveFocus(Qt.TabFocusReason)
    }
    Repeater {
        id: rep
        model: Store.toasts
        Item {
            id: t
            required property var modelData
            required property int index
            objectName: "toast_" + modelData.id
            property bool leaving: false
            // The list is replaced whenever a toast comes or goes, which rebuilds every card. A card that was already
            // on screen must neither rise in again nor start its wait over: both go by when the toast was made.
            readonly property int life: modelData.bad ? 7000 : 3400
            readonly property int age0: Date.now() - (modelData.ts || Date.now())
            readonly property int level: tc.n - 1 - index          // 0: the newest
            readonly property bool paused: hov.hovered || activeFocus
            property real remain: Math.max(0, life - age0)           // ms of its wait still to run
            width: tc.width; height: card.height
            // fanned: a column; stacked: behind the newest, a step up and smaller per level, the third and older hidden
            y: tc.fanned ? tc.height - height - tc.above(index) : tc.height - height - Math.min(level, 2) * Theme.s2
            z: -level
            scale: tc.fanned ? 1 : Theme.from(Math.pow(0.96, Math.min(level, 2)))
            transformOrigin: Item.Bottom
            opacity: (tc.fanned || level <= 2 ? 1 : 0) * (hov.hovered && !tc.linkHover ? (tc.n > 2 ? 0.62 : 0.18) : 1) * (!tc.fanned && level > 0 ? 1 - 0.25 * level : 1)
            Behavior on y { enabled: t.age0 > 250; Glide { duration: Theme.move(Theme.base) } }
            Behavior on scale { Glide { duration: Theme.base } }
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            onHeightChanged: { if (!t.modelData) return; var h = Object.assign({}, tc.heights); h[t.modelData.id] = height; tc.heights = h }
            // ── a screen reader hears it; the keyboard can reach it ──
            activeFocusOnTab: false
            Accessible.role: Accessible.AlertMessage
            Accessible.name: modelData.msg + (modelData.hint ? ". " + modelData.hint : "")
            Accessible.description: modelData.bad ? "Failed" : "Done"
            Keys.onShortcutOverride: function (e) { if (e.key === Qt.Key_Escape) e.accepted = true }
            Keys.onEscapePressed: t.leave()
            Keys.onUpPressed: tc.focusAt(index - 1)
            Keys.onDownPressed: tc.focusAt(index + 1)
            onActiveFocusChanged: tc.focusedIx = activeFocus ? index : (tc.focusedIx === index ? -1 : tc.focusedIx)
            FocusRing { on: t.activeFocus; radius: Theme.rLg + 3 }
            function leave() { if (leaving) return; leaving = true; if (activeFocus) tc.focusAt(index - 1); out.start() }
            Glass {
                id: card
                source: Store.backdrop; shadow: false
                width: parent.width; height: tcol.implicitHeight + 26; radius: Theme.rLg
                opacity: t.age0 > 250 ? 1 : 0; y: t.age0 > 250 ? 0 : Theme.shift(Theme.rise)
                Shadow { radius: card.radius; spread: 20; drop: 9 }
                Rectangle { anchors.fill: parent; radius: card.radius; color: Theme.alpha(Theme.plate3, card.blurred ? 0.58 : 0.85) }
                Rectangle { x: 16; y: 20; width: 6; height: 6; radius: 3; color: t.modelData.bad ? Theme.signal : Theme.pass
                    Rectangle { anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: Theme.alpha(parent.color, 0.18) } }
                Column { id: tcol; x: 32; y: 13; width: parent.width - 32 - 16; spacing: 2
                    Txt { text: t.modelData.msg; width: parent.width; font.weight: Theme.wSemi }
                    Txt { kind: "fine"; visible: t.modelData.hint !== ""; text: t.modelData.hint; width: parent.width; color: Theme.ink2 }
                    // it names a place in Settings: one press opens that page at that row (Store.settingsLink)
                    Item { visible: !!t.modelData.link; width: parent.width; height: visible ? 30 : 0
                        Btn { objectName: "toastOpen"; y: 6; small: true; kind: "quiet"; icon: "arrow_right"; x: -10
                            text: t.modelData.link ? "Open " + t.modelData.link.text : ""
                            onHoveredChanged: tc.linkHover = hovered
                            onClicked: { var l = t.modelData.link; tc.linkHover = false; Store.openSettings(l.tab, l.anchor); t.leave() } } } }
                // the time it has left: a hairline along the foot, inside the rounded corners. Information, so it
                // runs with reduced motion too.
                Item { x: card.radius; y: card.height - 3; width: card.width - 2 * card.radius; height: 1
                    Rectangle { objectName: "toastTime"; height: 1; width: parent.width * Math.max(0, Math.min(1, t.remain / t.life))
                        color: t.modelData.bad ? Theme.alpha(Theme.signal, 0.55) : Theme.rule3 } }
            }
            Component.onCompleted: {
                if (t.age0 <= 250) {
                    inn.start()
                    try { t.Accessible.announce(t.Accessible.name, t.modelData.bad ? Accessible.Assertive : Accessible.Polite) } catch (e) {}
                    if (t.modelData.bad) Feel.play("fail")
                }
            }
            SequentialAnimation { id: inn
                ParallelAnimation {
                    Glide { target: card; property: "opacity"; to: 1; duration: Theme.base }
                    Glide { target: card; property: "y"; to: 0; duration: Theme.move(Theme.base) } }
                ScriptAction { script: card.place() } }
            SequentialAnimation { id: out
                ParallelAnimation {
                    NumberAnimation { target: card; property: "opacity"; to: 0; duration: Theme.exit }
                    NumberAnimation { target: card; property: "y"; to: Theme.shift(4); duration: Theme.exit } }
                ScriptAction { script: Store.dropToast(t.modelData.id) } }
            // the clock: a tick every 100 ms while it is not paused; the hairline follows it
            Timer { running: !t.paused && !t.leaving && t.remain > 0; interval: 100; repeat: true
                onTriggered: { t.remain = Math.max(0, t.remain - 100); if (t.remain <= 0) t.leave() } }
            Timer { running: !t.paused && !t.leaving && t.remain <= 0; interval: 600; onTriggered: t.leave() }
        }
    }
}
