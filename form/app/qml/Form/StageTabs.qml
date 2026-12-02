import QtQuick
import "F.js" as F

// The four modes of a design as one glass capsule in the top bar: Design, Check, Make, Document. It is one height
// with the rest of the top row (Theme.capH) and its words stand on the row's baseline. Where a mode stands (how many
// features, what the checks say, whether it can be released, how many documents there are) is said in its tooltip;
// a state worth seeing at a glance (all pass, to review, failed, a draft open, released) is a dot after the word.
// The lit segment glides to the mode you pick (180 ms). Green, amber and red are states, never decoration.
// Describe is the Overview (the design capsule opens it) and Fit is a study in Check: neither is a mode.
Glass {
    id: tabs
    objectName: "stageTabs"
    property real room: 600                   // the width it may take
    readonly property var d: Store.data
    readonly property int at: { for (var i = 0; i < Store.stages.length; i++) if (Store.stages[i].id === Store.mode) return i; return 0 }
    function stageNote(id) {
        if (!d || !Store.head || !d.recipe) return ["", ""]
        var roll = d.checks ? d.checks.rollup : null
        if (id === "shape") return [Store.hasDraft ? "Draft open" : F.plural(d.recipe.features.length, "feature"), Store.hasDraft ? "draft" : ""]
        if (id === "prove") return !roll ? ["Not current", "warn"] : roll.FAIL ? [roll.FAIL + " failed", "fail"] : roll.WARN ? [roll.WARN + " to review", "warn"] : ["All pass", "ok"]
        if (id === "release") return d.approval.state === "approved" ? ["Released", "ok"] : d.gate.ready ? ["Ready", ""] : ["Not ready", ""]
        if (id === "document") { var n = Store.documentCount; return [n ? F.plural(n, "document") : "None yet", ""] }
        return ["", ""]
    }
    // what each mode said when it was last open, per design: a mode not lit whose state changed since then shows a
    // beacon under its word (datum: something new; signal: a new failure). The two beats: the lit segment glides
    // first, the beacons settle a moment later. On the lit mode there is none.
    property var seen: ({})
    function sig(id) { var n = stageNote(id); return n[0] + "|" + n[1] }
    function markSeen(id) { if (!Store.pid || !d) return; var k = Store.pid + ":" + id, v = sig(id); if (seen[k] === v) return; var o = Object.assign({}, seen); o[k] = v; seen = o }
    function fresh(id) { if (!Store.pid || !d) return false; var k = Store.pid + ":" + id; return seen[k] !== undefined && seen[k] !== sig(id) }
    Connections { target: Store
        function onModeChanged() { tabs.markSeen(Store.mode) }
        function onPidChanged() { Qt.callLater(function () { for (var i = 0; i < Store.stages.length; i++) tabs.markSeen(Store.stages[i].id) }) }
        function onDataChanged() { tabs.markSeen(Store.mode); for (var i = 0; i < Store.stages.length; i++) { var k = Store.pid + ":" + Store.stages[i].id; if (tabs.seen[k] === undefined) tabs.markSeen(Store.stages[i].id) } } }
    function noteColor(c) { return c === "ok" ? Theme.pass : c === "warn" ? Theme.amber : c === "fail" ? Theme.signal : c === "draft" ? Theme.datum : Theme.ink3 }

    // each segment is 112 wide when there is room for that, wider when its words need it
    property var needs: [0, 0, 0, 0]
    function setNeed(i, w) { if (needs[i] === w) return; var n = needs.slice(); n[i] = w; needs = n }
    readonly property int count: Store.stages.length
    readonly property real least: Math.max(64, Math.min(112, (room - 8 - 2 * (count - 1)) / Math.max(1, count)))
    function segW(i) { return Math.max(least, Math.min(needs[i] + 32, Math.max(least, (room - 8) / Math.max(1, count)))) }
    // as wide as it is when every segment has its words in full (the top bar centres it when there is room for that)
    readonly property real natural: { var t = 8; for (var i = 0; i < count; i++) t += Math.max(64, needs[i] + 32) + (i ? 2 : 0); return t }
    readonly property real total: { var t = 8; for (var i = 0; i < count; i++) t += segW(i) + (i ? 2 : 0); return t }
    width: Math.min(room, total); height: Theme.capH; radius: height / 2

    Rectangle { id: lit; y: 4; height: tabs.height - 8; radius: height / 2; color: Theme.dark ? Theme.glass2 : Theme.plate3
        readonly property Item seg: stageRep.made >= 0 && stageRep.count > tabs.at ? stageRep.itemAt(tabs.at) : null
        property bool settled: false
        x: seg ? row.x + seg.x : 0; width: seg ? seg.width : 0
        Component.onCompleted: Qt.callLater(function () { lit.settled = true })
        Behavior on x { enabled: lit.settled; NumberAnimation { duration: Theme.move(Theme.mode); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Behavior on width { enabled: lit.settled; NumberAnimation { duration: Theme.move(Theme.mode); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        border.width: Theme.dark ? 0 : 1; border.color: Theme.rule
        Rectangle { x: parent.radius; width: parent.width - 2 * parent.radius; y: 0; height: 1; color: Qt.rgba(1, 1, 1, Theme.dark ? 0.12 : 0) } }
    Row { id: row; x: 4; y: 4; height: tabs.height - 8; spacing: 2
        Repeater {
            id: stageRep; property int made: 0; onItemAdded: made++; onItemRemoved: made++   // itemAt() readers depend on this
            model: Store.stages
            Item {
                id: tab
                objectName: "stage-" + modelData.id
                required property var modelData
                required property int index
                readonly property bool on: Store.mode === modelData.id
                readonly property var note: tabs.stageNote(modelData.id)
                readonly property bool dotted: note[1] !== ""
                readonly property real need: Math.ceil(tl.implicitWidth) + (dotted ? 12 : 0)
                onNeedChanged: tabs.setNeed(index, need)
                Component.onCompleted: tabs.setNeed(index, need)
                width: tabs.segW(index); height: row.height
                Rectangle { anchors.fill: parent; radius: height / 2; color: tab.on ? "transparent" : tm.pressed ? Theme.washPress : tm.containsMouse ? Theme.washHover : "transparent"
                    Behavior on color { Tint {} } }
                Item { anchors.horizontalCenter: parent.horizontalCenter; width: tab.need; height: parent.height
                    Txt { id: tl; objectName: "stageTitle"; text: tab.modelData.title; font.weight: Theme.wSemi; font.pixelSize: 13; font.letterSpacing: -0.1
                        anchors.baseline: parent.verticalCenter; anchors.baselineOffset: Theme.capBase
                        color: tab.on || tm.containsMouse ? Theme.ink : Theme.ink2; Behavior on color { Tint {} } wrapMode: Text.NoWrap }
                    // the state, at a glance: on the words' x-height, after the word
                    Rectangle { objectName: "stageDot-" + tab.modelData.id; visible: tab.dotted; width: 6; height: 6; radius: 3
                        x: tl.width + 6; y: Math.round(parent.height / 2 + Theme.capBase - 4.5 - height / 2)
                        color: tabs.noteColor(tab.note[1]); Behavior on color { Tint {} } }
                    // the beacon: something waits in this mode
                    Rectangle { objectName: "stageBeacon-" + tab.modelData.id; width: 5; height: 5; radius: 2.5
                        anchors.horizontalCenter: tl.horizontalCenter
                        readonly property bool want: !tab.on && tabs.fresh(tab.modelData.id)
                        onWantChanged: if (want && tab.note[1] === "warn") Feel.play("review")
                        y: Math.round(parent.height / 2 + Theme.capBase + 5) + (want ? 0 : Theme.shift(3))
                        opacity: want ? 1 : 0; visible: opacity > 0.01
                        color: tab.note[1] === "fail" ? Theme.signal : Theme.datum
                        Behavior on opacity { SequentialAnimation { PauseAnimation { duration: Theme.press } NumberAnimation { duration: Theme.pop } } }
                        Behavior on y { SequentialAnimation { PauseAnimation { duration: Theme.press } Glide { duration: Theme.move(Theme.pop) } } } } }
                Accessible.role: Accessible.PageTab
                Accessible.name: tab.modelData.title
                Accessible.description: (tab.note[0] || "") + (!tab.on && tabs.fresh(tab.modelData.id) ? (tab.note[1] === "fail" ? ", new failure" : ", something new") : "")
                MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true; onClicked: Store.setStage(tab.modelData.id) }
                Tip { show: tm.containsMouse; below: true; clearTo: Frame.topClear; rest: 600; text: (tab.note[0] ? tab.note[0] + ". " : "") + tab.modelData.hint
                      keys: Theme.modeMod + "+" + Store.stageKey[tab.modelData.id] }
            }
        }
    }
}
