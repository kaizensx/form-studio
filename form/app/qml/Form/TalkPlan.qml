import QtQuick
import "F.js" as F

// The agent's plan, before a big change: the steps its plan_design call returned, numbered. When the agent then asks
// for approval (an ask_user approval card that follows the plan), the question is answered here: Approve sends its
// first choice, Edit puts the keyboard in the prompt, where what you write goes back as the answer. With no question
// the card is the plan and nothing more: it never says "approved" unless you answered.
//
// Once the agent builds, the plan is a record: each step says whether a call is working on it, has finished it or
// failed at it, in a mark and in words (`states`, from the engine's stream: form/chat.py, "step" on a tool call and
// its result). A step no call has served stays as it was, numbered: nothing here guesses how far the agent got.
TalkCard {
    id: plan
    objectName: "planCard"
    property var steps: []                   // lines
    property var states: ({})                // step number (from 1) → { status: active | done | failed, why }
    property var q: null                     // the approval that goes with it, or null: { id, choices, open, answer }
    signal edit()
    readonly property bool waiting: !!q && q.open
    readonly property var given: q && q.answer ? q.answer : null
    readonly property bool approved: !!given && !!q.choices.length && (given.choices || []).indexOf(q.choices[0]) >= 0 && !given.text
    function count(what) { var n = 0; for (var k in states) if (states[k] && states[k].status === what) n++; return n }
    readonly property int done: count("done")
    readonly property int failed: count("failed")
    readonly property int active: count("active")
    readonly property bool live: done + failed + active > 0
    title: "Plan"
    lit: waiting
    note: waiting ? "waits for you"
        : live ? done + " of " + steps.length + " done" + (failed ? " · " + failed + " failed" : "")
        : approved ? "approved by you" : given && given.text ? "changed by you" : given ? "answered by you" : F.plural(steps.length, "step")
    noteColor: waiting ? Theme.datum : failed ? Theme.strong(Theme.signal) : Theme.ink3
    Accessible.role: Accessible.List
    Accessible.name: "Plan, " + note
    Repeater {
        model: plan.steps.length             // (a count, not the lines: a step that changes state is the same row)
        Item {
            id: row
            objectName: "planStep"
            required property int index
            readonly property string line: plan.steps[index] || ""
            readonly property var st: plan.states[index + 1] || null
            readonly property string status: st ? st.status : "pending"
            readonly property string why: st && st.why ? st.why : ""
            width: parent.width; height: Math.max(23, lbl.implicitHeight + 5) + (whyTxt.visible ? whyTxt.implicitHeight + 2 : 0)
            Accessible.role: Accessible.ListItem
            Accessible.name: (index + 1) + ". " + line
            Accessible.description: ({ pending: "waiting", active: "under way", done: "done", failed: "failed" + (why ? ": " + why : "") })[status]
            // its number while nothing has worked on it; then the mark of what happened
            Txt { visible: row.status === "pending"; x: 0; anchors.baseline: lbl.baseline; width: 16; mono: true; font.pixelSize: 12; tone: 3; text: row.index + 1 }
            Item { id: mark; objectName: "planStepMark"; visible: row.status !== "pending"; x: -1; y: 4; width: 16; height: 16
                opacity: visible ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                Spinner { anchors.centerIn: parent; size: 13; visible: row.status === "active"; running: visible; color: Theme.agent }
                Icon { anchors.centerIn: parent; size: 14; visible: row.status === "done"; name: "check"; color: Theme.pass }
                Icon { anchors.centerIn: parent; size: 14; visible: row.status === "failed"; name: "x"; color: Theme.signal } }
            Txt { id: lbl; x: 20; y: 2; width: parent.width - 20; font.pixelSize: 13; lineHeight: 1.3; wrapMode: Text.WordWrap; text: row.line
                tone: row.status === "done" ? 2 : 1; font.weight: row.status === "active" ? Theme.wMedium : Theme.wBody }
            Txt { id: whyTxt; objectName: "planStepWhy"; visible: row.status === "failed" && row.why !== ""; x: 20; y: lbl.y + lbl.implicitHeight + 1; width: parent.width - 20
                kind: "fine"; color: Theme.strong(Theme.signal); wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight; text: row.why }
        }
    }
    Txt { visible: !!plan.given && !!plan.given.text; width: parent.width; topPadding: 6; kind: "fine"; tone: 2; wrapMode: Text.WordWrap
        text: plan.given && plan.given.text ? "You: " + plan.given.text : "" }
    Item { visible: plan.waiting; width: parent.width; height: visible ? 42 : 0
        Row { y: 10; spacing: 6
            Btn { objectName: "planApprove"; small: true; kind: "primary"; icon: "check"; text: plan.q && plan.q.choices.length ? plan.q.choices[0] : "Approve"
                onClicked: Store.answerAsk(plan.q.id, "", [plan.q.choices[0]]) }
            Btn { objectName: "planEdit"; small: true; kind: "quiet"; icon: "pencil"; text: "Edit"; tip: "Say what to change: your words go back to the agent as the answer"
                onClicked: plan.edit() }
            Btn { objectName: "planSkip"; visible: !!plan.q && plan.q.choices.length > 1; small: true; kind: "quiet"; text: plan.q && plan.q.choices.length > 1 ? plan.q.choices[1] : ""
                onClicked: Store.answerAsk(plan.q.id, "", [plan.q.choices[1]]) } } }
}
