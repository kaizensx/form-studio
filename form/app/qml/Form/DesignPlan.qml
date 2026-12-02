import QtQuick

// The live plan of a design being made: the agent's steps as a list that keeps itself. A step that is done is ticked,
// the one under way is marked and lit, a failed one says why in a plain sentence (and, once the run has ended, offers
// to try again). The newest step is at the foot; when there are more than fit, the list moves up and the oldest leave
// at the top. The rows are a ListModel the Designing screen keeps in step with the run (DesignSteps.js), so a step
// that changes state is the same row: nothing is rebuilt.
Item {
    id: plan
    property var steps: null                 // ListModel: { key, label, st, why, hint, n }
    property int maxRows: 6                  // how many rows show at once (a failed row is taller: it counts as two)
    property bool ended: false               // the run is over: the last failed step offers Retry
    property string retryKey: ""             // that step's key
    property bool arrive: true               // new rows fade and rise in (off while the list is first filled)
    readonly property int rowH: 26
    readonly property int count: steps ? steps.count : 0
    implicitWidth: 340
    // As tall as the newest rows that fit whole in maxRows lines (a failed step is taller than a line: it carries its
    // reason); the step at the foot always shows. Worked out when a row arrives or changes height, never per frame.
    property real shownH: 0
    // The width the rows need (the mark, the widest label, its count; a failed row the full width for its reason),
    // so a parent can set the list as narrow as its words and centre it as a whole. It only grows while the list
    // has rows: a short step arriving never pulls the list sideways.
    property real natural: 0
    readonly property real wideW: 340
    function fit() {
        var cap = maxRows * rowH, h = 0, w = rep.count ? natural : 0, full = false
        for (var i = rep.count - 1; i >= 0; i--) { var it = rep.itemAt(i)
            if (!it) continue
            w = Math.max(w, it.want)
            if (full || (h > 0 && h + it.height > cap + 0.5)) { full = true; continue }
            h += it.height }
        shownH = h
        natural = Math.ceil(w)
    }
    // (a timer of its own, not a delayed call: it goes with the list when the screen is left mid-run)
    Timer { id: due; interval: 0; onTriggered: plan.fit() }
    function refit() { due.restart() }
    onMaxRowsChanged: refit()
    implicitHeight: shownH
    height: implicitHeight; clip: col.height > height + 1

    Column {
        id: col; width: parent.width
        // the list stands on its foot: older rows leave at the top
        y: Math.min(0, plan.height - height)
        Behavior on y { enabled: plan.arrive && !Theme.reduced; NumberAnimation { duration: Theme.cross; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Repeater {
            id: rep; model: plan.steps
            onItemAdded: plan.refit(); onItemRemoved: plan.refit()
            Item {
                id: row
                required property int index
                required property string key
                required property string label
                required property string st
                required property string why
                required property string hint
                required property int n
                readonly property bool now: st === "now" || st === "wait"
                readonly property bool failed: st === "failed"
                readonly property bool last: index === plan.count - 1
                readonly property bool retry: failed && plan.ended && key === plan.retryKey
                // rows about to leave at the top go quiet first
                readonly property int age: plan.count - 1 - index
                width: col.width; height: failed ? plan.rowH + more.height + 6 : plan.rowH
                objectName: failed ? "planFailed" : now ? "planNow" : "planRow"
                Accessible.role: Accessible.ListItem; Accessible.name: label
                Accessible.description: failed ? "failed: " + why : now ? "under way" : st === "done" ? "done" : ""
                property real k: 1
                // a row the top edge would cut is not drawn at all
                readonly property bool whole: y + col.y >= -1
                onHeightChanged: plan.refit()
                readonly property real want: failed ? plan.wideW : 26 + words.implicitWidth + (times.visible ? times.implicitWidth + 8 : 0)
                onWantChanged: plan.refit()
                opacity: !whole ? 0 : k * (failed || now ? 1 : Math.max(0.35, 1 - Math.max(0, age - 2) * 0.16))
                transform: Translate { y: (1 - row.k) * Theme.shift(Theme.rise) }
                Component.onCompleted: if (plan.arrive) { k = 0; come.start() }
                NumberAnimation { id: come; target: row; property: "k"; to: 1; duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }

                // the mark: a tick, the running mark, a cross, a ring
                Item { id: mark; width: 16; height: plan.rowH
                    Icon { anchors.centerIn: parent; name: "check"; size: 13; color: Theme.ink3; opacity: row.st === "done" ? 1 : 0
                        scale: row.st === "done" ? 1 : Theme.from(0.6)
                        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                        Behavior on scale { NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }
                    Spinner { objectName: row.st === "now" ? "designingDot" : ""; anchors.centerIn: parent; size: 13; visible: row.st === "now" }
                    Icon { anchors.centerIn: parent; name: "message_square"; size: 13; color: Theme.datum; visible: row.st === "wait" }
                    Icon { anchors.centerIn: parent; name: "x"; size: 13; color: Theme.signal; visible: row.failed }
                    Rectangle { anchors.centerIn: parent; width: 7; height: 7; radius: 3.5; color: "transparent"; border.color: Theme.ink4; visible: row.st === "idle" } }
                Txt { id: words; x: 26; width: parent.width - 26 - (times.visible ? times.width + 8 : 0); height: plan.rowH; verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.NoWrap; elide: Text.ElideRight; text: row.label
                    font.weight: row.now ? Theme.wSemi : Theme.wMedium; color: row.now || row.failed ? Theme.ink : Theme.ink2
                    Behavior on color { Tint {} } }
                Txt { id: times; visible: row.n > 1; anchors.right: parent.right; height: plan.rowH; verticalAlignment: Text.AlignVCenter
                    mono: true; kind: "fine"; tone: 3; wrapMode: Text.NoWrap; text: row.n + "×" }
                // why it failed, in the engine's own sentence; what to do about it; and, at the end of the run, Retry
                Column { id: more; visible: row.failed; x: 26; y: plan.rowH - 3; width: parent.width - 26; spacing: 3
                    Txt { objectName: "planWhy"; width: parent.width; kind: "fine"; tone: 2; maximumLineCount: 2; elide: Text.ElideRight; text: row.why }
                    Txt { visible: row.hint !== ""; width: parent.width; kind: "fine"; tone: 3; maximumLineCount: 1; elide: Text.ElideRight; text: row.hint }
                    Item { visible: row.retry; width: 1; height: 2 }
                    Btn { objectName: "planRetry"; visible: row.retry; small: true; icon: "rotate_cw"; text: "Retry"
                        tip: Store.retryTip(); onClicked: Store.retryChat() } }
            }
        }
    }
}
