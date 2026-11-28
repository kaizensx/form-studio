import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import FormNative
import "F.js" as F

// A design's knowledge (wave P, form/knowledge.py), the Overview's second page: what is known besides the geometry,
// kept with the design across conversations. The agent reads the same record (get_project's `knowledge`).
//   · what it is (the description Search matches), then a line to add a note, a decision or a question
//   · decisions, each with its source line: yours, the agent's, the questions you answered in a conversation and
//     Form Studio's own log; open questions with an answer field; notes; files by kind; documents from templates
//     (an FMEA says how many of its rows a passing check covers); the family
// Evidence is said as it is: a note is specified (it names a source) or assumed; measured only when you measured
// it and said with what.
Column {
    id: kn
    objectName: "knowledge"
    property string pid: Store.pid
    property var k: null
    property bool busy: false
    spacing: 18
    function load() {
        if (!pid) return
        Store.get("/knowledge/" + pid).then(function (r) { if (r.project === kn.pid) kn.k = r }, function () {})
    }
    onPidChanged: { k = null; load() }
    Component.onCompleted: load()
    function post(rest, body, said) {
        kn.busy = true
        return Store.post("/knowledge/" + pid + rest, body).then(function (r) { kn.busy = false; if (said) Store.toast(said); kn.load(); return r },
                                                                 function (e) { kn.busy = false; Store.fail(e); return null })
    }
    function srcLine(n) {
        var s = n.source || {}
        var who = n.by === "person" ? "You" : n.by === "Form Studio" ? "Form Studio" : Store.who(n.by)
        var where = s.type === "conversation" ? "in “" + (s.ref || "a conversation") + "”" : s.type === "engine" ? (s.ref ? "the " + s.ref + " log" : "")
                  : s.ref ? s.ref : s.quote ? "“" + s.quote + "”" : ""
        return [who, where, n.instrument ? "with " + n.instrument : "", n.at ? F.ago(n.at) : ""].filter(function (x) { return !!x }).join(" · ")
    }

    // ── what it is ──
    Column { width: parent.width; spacing: 6
        Txt { kind: "cap"; text: "What it is" }
        Txt { objectName: "knowledgeDescription"; width: parent.width; tone: 2; lineHeight: 1.35
            text: kn.k ? kn.k.description : "Reading…" }
        Txt { kind: "fine"; width: parent.width; text: "Search finds this design by these words, on this computer." } }

    // ── add ──
    Rectangle {
        id: addBox; objectName: "knowledgeAdd"
        width: parent.width; height: ac.implicitHeight + 24; radius: Theme.rMd + 2
        color: Theme.glass; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
        property string kind: "note"
        property string ev: "assumed"
        Column { id: ac; x: 12; y: 12; width: parent.width - 24; spacing: 10
            Field { id: addText; objectName: "knowledgeText"; width: parent.width
                placeholder: addBox.kind === "decision" ? "What was decided, e.g. countersunk screws, not pan head"
                           : addBox.kind === "question" ? "What is still open, e.g. which wall plugs?"
                           : "What is known, e.g. the shelf is pine, 18 mm" }
            Row { spacing: 10
                Seg { objectName: "knowledgeKind"; implicitHeight: 30; value: addBox.kind; onPicked: function (v) { addBox.kind = v }
                    model: [{ value: "note", text: "Note" }, { value: "decision", text: "Decision" }, { value: "question", text: "Question" }] }
                Seg { objectName: "knowledgeEvidence"; implicitHeight: 30; visible: addBox.kind !== "question"; value: addBox.ev; onPicked: function (v) { addBox.ev = v }
                    model: [{ value: "assumed", text: "Assumed", tip: "Not checked: the agent treats it as a guess" },
                            { value: "specified", text: "Specified", tip: "From a source someone can check: a datasheet, a standard, a link, your words" },
                            { value: "measured", text: "Measured", tip: "You measured it. Say with what." }] } }
            Field { id: addSrc; objectName: "knowledgeSource"; visible: addBox.kind !== "question" && addBox.ev !== "assumed"; width: parent.width
                placeholder: addBox.ev === "measured" ? "With what: calipers, a steel rule, a scale…" : "Where it comes from: a datasheet, a standard, a link, who said it" }
            Item { width: parent.width; height: 30
                Txt { kind: "fine"; width: parent.width - addBtn.width - 12; anchors.verticalCenter: parent.verticalCenter
                    text: addBox.ev === "measured" && addBox.kind !== "question" ? "Measured is only for what you measured yourself. The agent can never write it."
                        : "The agent reads this in every conversation about the design." }
                Btn { id: addBtn; objectName: "knowledgeAddBtn"; anchors.right: parent.right; small: true; kind: "primary"; icon: "plus"
                    text: addBox.kind === "decision" ? "Add decision" : addBox.kind === "question" ? "Add question" : "Add note"
                    enabled: addText.text.trim().length > 0 && (addBox.kind === "question" || addBox.ev === "assumed" || addSrc.text.trim().length > 0)
                    onClicked: {
                        var meas = addBox.kind !== "question" && addBox.ev === "measured"
                        var body = { text: addText.text, kind: meas ? "measurement" : addBox.kind, evidence: addBox.kind === "question" ? "" : addBox.ev }
                        if (meas) { body.instrument = addSrc.text; body.source = { type: "person" } }
                        else if (addBox.ev === "specified" && addBox.kind !== "question") body.source = { type: /^https?:/.test(addSrc.text) ? "link" : "document", ref: addSrc.text }
                        kn.post("/notes", body).then(function (r) { if (r) { addText.text = ""; addSrc.text = "" } })
                    } } } } }

    // ── lists ──
    component Head: Item { id: hd
        property string title: ""
        property string note: ""
        property int count: 0
        width: kn.width; height: 26
        Txt { id: ht; font.weight: Theme.wSemi; font.pixelSize: 14; text: hd.title; anchors.verticalCenter: parent.verticalCenter }
        Txt { anchors.left: ht.right; anchors.leftMargin: 10; anchors.baseline: ht.baseline; kind: "fine"; tone: 3; text: hd.note }
        Txt { anchors.right: parent.right; anchors.baseline: ht.baseline; mono: true; font.pixelSize: 11; tone: 3; text: String(hd.count) } }
    component Row_: Item { id: nr
        property var n: null
        property bool removable: !!n && !!n.id && (n.evidence !== "measured" || n.by === "person")
        width: kn.width; height: nc.implicitHeight + 14
        Rectangle { anchors.fill: parent; radius: 10; color: nm.containsMouse ? Theme.washHover : "transparent" }
        MouseArea { id: nm; anchors.fill: parent; hoverEnabled: true }
        Column { id: nc; x: 10; y: 7; width: parent.width - 20 - (rm.visible ? 30 : 0); spacing: 3
            Row { spacing: 8; width: parent.width
                Ev { text: nr.n ? (nr.n.evidence === "recorded" ? "recorded" : nr.n.evidence) : ""; lit: true; anchors.baseline: nt.baseline }
                Txt { id: nt; width: parent.width - 90; wrapMode: Text.WordWrap; text: nr.n ? nr.n.text + (nr.n.answer ? "  →  " + nr.n.answer : "") : "" } }
            Txt { kind: "fine"; tone: 3; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: nr.n ? kn.srcLine(nr.n) : "" } }
        Btn { id: rm; visible: nr.removable && (nm.containsMouse || hovered); anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
            small: true; kind: "quiet"; icon: "x"; tip: "Remove"; onClicked: kn.post("/notes/" + nr.n.id, { remove: true }, "Removed") } }

    Column { width: parent.width; spacing: 4; visible: !!kn.k
        Head { title: "Decisions"; note: "with where each came from"; count: kn.k ? kn.k.decisions.length : 0 }
        Txt { visible: kn.k && kn.k.decisions.length === 0; kind: "fine"; text: "None yet. A question you answer in a conversation lands here." }
        Repeater { model: kn.k ? kn.k.decisions.slice(0, 12) : []
            Row_ { required property var modelData; n: modelData; objectName: "knowledgeDecision" } } }

    Column { width: parent.width; spacing: 4; visible: !!kn.k && kn.k.open_questions.length > 0
        Head { title: "Open questions"; note: "the agent asks before it guesses"; count: kn.k ? kn.k.open_questions.length : 0 }
        Repeater { model: kn.k ? kn.k.open_questions : []
            Item { id: oq; required property var modelData; width: kn.width; height: 70
                Txt { x: 10; y: 6; width: parent.width - 20; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: oq.modelData.text }
                Field { id: ans; objectName: "knowledgeAnswer"; x: 10; y: 30; width: parent.width - 20 - ab.width - 8; visible: !!oq.modelData.id; placeholder: "Your answer" }
                Btn { id: ab; x: ans.x + ans.width + 8; y: 30; small: true; visible: !!oq.modelData.id; text: "Answer"; enabled: ans.text.trim().length > 0
                    onClicked: kn.post("/notes/" + oq.modelData.id, { answer: ans.text }, "Answered") }
                Txt { visible: !oq.modelData.id; x: 10; y: 34; kind: "fine"; text: "From the brief. Answer it in the conversation." } } } }

    Column { width: parent.width; spacing: 4; visible: !!kn.k
        Head { title: "Notes"; note: "known, measured, referenced"; count: kn.k ? kn.k.notes.filter(function (n) { return n.kind !== "decision" && n.kind !== "question" }).length : 0 }
        Txt { visible: kn.k && kn.k.notes.filter(function (n) { return n.kind !== "decision" && n.kind !== "question" }).length === 0; kind: "fine"
            text: "Sizes you measured, what the datasheet says, why the wall is 2.4 mm. The agent reads them." }
        Repeater { model: kn.k ? kn.k.notes.filter(function (n) { return n.kind !== "decision" && n.kind !== "question" }) : []
            Row_ { required property var modelData; n: modelData; objectName: "knowledgeNote" } } }

    // ── files ──
    Column { width: parent.width; spacing: 6; visible: !!kn.k
        readonly property var groups: kn.k ? [["attached", "Attached"], ["documents", "Documents"], ["exports", "Exports"], ["references", "References"], ["releases", "Releases"]]
                                          .filter(function (g) { return kn.k.files[g[0]].length > 0 }) : []
        Head { title: "Files"; note: "by kind"; count: kn.k ? Object.keys(kn.k.files).reduce(function (a, g) { return a + kn.k.files[g].length }, 0) : 0 }
        Repeater { model: parent.groups
            Row { required property var modelData; spacing: 10; width: kn.width
                Txt { kind: "cap"; width: 96; text: modelData[1] }
                Txt { kind: "fine"; tone: 2; width: kn.width - 106; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: kn.k.files[modelData[0]].map(function (f) { return f.name }).join("  ·  ") } } }
        Row { spacing: 8
            Btn { objectName: "knowledgeAttach"; small: true; icon: "paperclip"; text: "Attach a file…"; onClicked: Store.ask(attachDlg) }
            Btn { small: true; kind: "quiet"; icon: "folder_open"; text: "Show the folder"; onClicked: Bridge.openProjectFolder(kn.pid + "/knowledge") } } }
    FileDialog { id: attachDlg; title: "Attach a file to this design"; fileMode: FileDialog.OpenFile
        onAccepted: kn.post("/files", { path: decodeURIComponent(String(selectedFile).replace(/^file:\/\//, "")) }, "Attached: it is kept with the design") }

    // ── documents ──
    Column { width: parent.width; spacing: 6; visible: !!kn.k
        Head { title: "Documents"; note: "from a template, filled from the brief and the checks"; count: kn.k ? kn.k.docs.length : 0 }
        Flow { width: kn.width; spacing: 8
            Repeater { model: kn.k ? kn.k.templates : []
                Btn { required property var modelData; objectName: "knowledgeTemplate_" + modelData.id; small: true; kind: "quiet"; icon: "plus"; text: modelData.title
                    onClicked: kn.post("/docs", { template: modelData.id }, modelData.title + " added") } } }
        Repeater { model: kn.k ? kn.k.docs : []
            Item { id: dr; required property var modelData; width: kn.width; height: dc.implicitHeight + 12
                property bool open: false
                property string text: ""
                Column { id: dc; x: 10; y: 6; width: parent.width - 20; spacing: 6
                    Item { width: parent.width; height: 24
                        Txt { text: dr.modelData.title; font.weight: Theme.wMedium; anchors.verticalCenter: parent.verticalCenter }
                        Txt { visible: !!dr.modelData.coverage; anchors.right: db.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; kind: "fine"
                            color: dr.modelData.coverage && dr.modelData.coverage.rows && dr.modelData.coverage.covered === dr.modelData.coverage.rows ? Theme.pass : Theme.ink3
                            text: dr.modelData.coverage ? dr.modelData.coverage.covered + " of " + dr.modelData.coverage.rows + " rows covered by a passing check" : "" }
                        Btn { id: db; anchors.right: parent.right; small: true; kind: "quiet"; text: dr.open ? "Close" : "Open"
                            onClicked: { if (dr.open) { dr.open = false; return }
                                Store.get("/knowledge/" + kn.pid + "/docs/" + dr.modelData.slug).then(function (r) { dr.text = r.text; ed.text = r.text; dr.open = true }, Store.fail) } } }
                    TextArea { id: ed; visible: dr.open; width: parent.width; wrapMode: TextEdit.Wrap; font.family: Theme.mono; font.pixelSize: 12; color: Theme.ink
                        background: Rectangle { radius: 8; color: Theme.well; border.color: ed.activeFocus ? Theme.datum : Theme.rule } }
                    Btn { visible: dr.open && ed.text !== dr.text; small: true; kind: "primary"; text: "Save"
                        onClicked: kn.post("/docs/" + dr.modelData.slug, { text: ed.text }, "Saved").then(function () { dr.text = ed.text }) } } } } }

    Column { width: parent.width; spacing: 4; visible: !!kn.k && kn.k.family.length > 0
        Head { title: "Family"; note: "copies, variants and concepts of this design"; count: kn.k ? kn.k.family.length : 0 }
        Repeater { model: kn.k ? kn.k.family : []
            Btn { required property var modelData; small: true; kind: "quiet"; icon: "arrow_up_right"; text: modelData.name; onClicked: { Store.overview = false; Store.open(modelData.id) } } } }

    Txt { kind: "fine"; width: parent.width; text: kn.k ? kn.k.evidence_rule : "" }
}
