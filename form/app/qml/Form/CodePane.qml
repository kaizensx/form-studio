import QtQuick
import FormNative
import "F.js" as F

// The design's source under the tree (Shape.qml, Source): the same thing the values, the handles and the agent change.
// It follows the tree: the open feature's method is lit and scrolled to, and a click on a method opens that feature
// (on the part and in the tree). Python is coloured with Theme's colours (form/app/codesyntax.py).
// Read-only by default. The Edit switch makes it editable; Preview builds the edit without saving it (the part shows
// the draft over a ghost of the head), Rebuild saves it as one revision through the edit protocol: every feature
// method whose text changed is replaced (POST /code, form/modelling.py code_ops), so only those features and the ones
// after them are built again; the ones before load from their checkpoints. Text outside the methods, a feature
// added or removed, or code that does not parse is refused with the reason, and nothing is saved.
// The expand button gives the pane the height of the panel for long sources.
Rectangle {
    id: cp
    objectName: "codePane"
    property var tree: null                     // GET /tree: source, and each feature's lines
    property var lit: null                      // [first, last] line of the open feature's method
    property bool editing: false
    property bool full: false
    property var pv: null                       // POST /code preview
    property var err: null
    property bool busy: false
    property bool saving: false
    property int _seq: 0
    readonly property string source: tree && tree.source ? String(tree.source).replace(/\s+$/, "") + "\n" : ""
    readonly property bool changed: editing && te.text !== source
    readonly property real lineH: te.lineCount > 0 ? te.contentHeight / te.lineCount : 16
    readonly property int nLines: Math.max(1, te.lineCount)
    radius: 10; color: Theme.glassWell; border.color: editing ? Theme.alpha(Theme.datum, 0.5) : Theme.rule; clip: true
    height: head.height + (full ? 560 : Math.min(264, nLines * lineH + 16)) + (editing ? foot.height : 0)

    onSourceChanged: if (!editing) te.text = source
    Component.onCompleted: te.text = source
    onLitChanged: follow()
    onVisibleChanged: follow()
    function follow() { if (lit && visible) fl.contentY = Math.max(0, Math.min((lit[0] - 2) * lineH, fl.contentHeight - fl.height)) }
    function featureAt(line) {
        var rs = tree ? tree.features : []
        for (var i = 0; i < rs.length; i++) if (rs[i].lines && line >= rs[i].lines[0] && line <= rs[i].lines[1]) return rs[i].id
        return ""
    }
    function setEditing(on) {
        if (!on && changed) { discard(); return }
        editing = on; pv = null; err = null
        if (on) {                                   // the caret at the open feature's method, which stays in view
            var at = 0
            if (lit) { var ls = te.text.split("\n"); for (var i = 0; i < lit[0] - 1 && i < ls.length; i++) at += ls[i].length + 1 }
            te.cursorPosition = at
            te.forceActiveFocus()
            follow()
        }
    }
    function discard() {
        _seq++; editing = false; pv = null; err = null; busy = false
        te.text = source
        Store.showHead()
    }
    function body(preview) { return { source: te.text, preview: preview, expect_head: Store.project ? Store.project.head : null } }
    function preview() {
        if (!changed) return
        var seq = ++_seq
        busy = true; err = null
        Store.ppost("/code", body(true)).then(function (r) {
            if (seq !== cp._seq) return
            cp.busy = false; cp.pv = r.preview
            cp.err = r.preview.ok ? null : { message: r.preview.refused, hint: r.preview.next || "" }
            if (r.preview.ok && Store.viewer && r.preview.view) { Store.viewer.setModel(r.preview.view); Store.viewer.setGhost(Store.view) }
        }, function (e) { if (seq !== cp._seq) return; cp.busy = false; cp.pv = null; cp.err = e })
    }
    function rebuild() {
        if (!changed) return
        saving = true; err = null
        Store.ensureConv().then(function (cid) {
            return Store.ppost("/code", Object.assign(body(false), { conversation: cid }))
        }).then(function (r) {
            cp.saving = false; cp.editing = false; cp.pv = null
            Store.toast(r.said, "Saved as " + F.pad(r.head) + ". " + (r.reused ? F.plural(r.reused, "feature") + " loaded from checkpoints; " : "")
                        + "the checks run again.")
            if (r.job) Store.track(r.job)
            Store.refresh(true)
            Store._chatTick()
        }, function (e) { cp.saving = false; cp.err = e })
    }

    // ── the head: what it is, the edit switch, the expand button ──
    Item {
        id: head
        width: parent.width; height: 32
        Txt { x: 12; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; wrapMode: Text.NoWrap
            text: cp.editing ? (cp.changed ? "Editing · not saved" : "Editing") : "Read-only · " + F.plural(cp.nLines, "line") }
        Row { anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            Txt { anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; text: "Edit" }
            Toggle { objectName: "codeEdit"; anchors.verticalCenter: parent.verticalCenter; checked: cp.editing; enabled: !cp.saving
                onToggled: function (c) { cp.setEditing(c) } }
            Btn { objectName: "codeFull"; small: true; kind: "quiet"; icon: "chevrons_up_down"
                tip: cp.full ? "Shorter" : "Taller: more of the source at once"; onClicked: { cp.full = !cp.full; cp.follow() } } }
        Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Theme.rule }
    }

    // ── the code: numbers, the lit method, the coloured text ──
    Flickable {
        id: fl
        objectName: "codeFlick"
        y: head.height; x: 0; width: parent.width; height: parent.height - head.height - (cp.editing ? foot.height : 0)
        contentWidth: Math.max(width, te.x + te.width + 8); contentHeight: te.contentHeight + 16
        clip: true; boundsBehavior: Flickable.StopAtBounds
        Rectangle { objectName: "codeLit"; visible: !!cp.lit; x: 0; width: fl.contentWidth
            y: 8 + (cp.lit ? cp.lit[0] - 1 : 0) * cp.lineH; height: cp.lit ? (cp.lit[1] - cp.lit[0] + 1) * cp.lineH : 0
            color: Theme.alpha(Theme.datum, Theme.dark ? 0.14 : 0.1) }
        // the line numbers stay put when a long line is scrolled sideways
        Rectangle { z: 1; x: fl.contentX; y: 0; width: 36; height: fl.contentHeight; color: Theme.glassWell; visible: fl.contentX > 0 }
        Column { z: 2; x: fl.contentX + 4; y: 8; width: 26
            Repeater { model: cp.nLines
                Txt { required property int index; width: 26; height: cp.lineH; horizontalAlignment: Text.AlignRight; mono: true; font.pixelSize: 11; wrapMode: Text.NoWrap
                    readonly property bool on: !!cp.lit && index + 1 >= cp.lit[0] && index + 1 <= cp.lit[1]
                    color: on ? Theme.datum : Theme.ink4; text: index + 1 } } }
        TextEdit {
            id: te
            objectName: "codeText"
            x: 40; y: 8; width: Math.max(fl.width - 48, te.implicitWidth + 4)
            readOnly: !cp.editing
            selectByMouse: true; persistentSelection: true
            textFormat: TextEdit.PlainText; wrapMode: TextEdit.NoWrap
            font.family: Theme.mono; font.pixelSize: 11
            color: Theme.ink2; selectionColor: Theme.alpha(Theme.datum, 0.35); selectedTextColor: Theme.ink
            tabStopDistance: 4 * 6.6
            Keys.onTabPressed: function (e) { if (cp.editing) { te.insert(te.cursorPosition, "    "); e.accepted = true } else e.accepted = false }
            Keys.onEscapePressed: function (e) { if (cp.editing && !cp.changed) { cp.setEditing(false); e.accepted = true } else e.accepted = false }
            onCursorRectangleChanged: if (cp.editing) {               // keep the caret in view while typing
                if (cursorRectangle.y + y < fl.contentY) fl.contentY = Math.max(0, cursorRectangle.y + y - 8)
                else if (cursorRectangle.y + y + cursorRectangle.height > fl.contentY + fl.height) fl.contentY = cursorRectangle.y + y + cursorRectangle.height - fl.height + 8 }
            CodeHighlighter { document: te.textDocument; keyword: Theme.blueprint; decorator: Theme.blueprint; string: Theme.dark ? Theme.clay : Qt.darker(Theme.clay, 1.6)
                              number: Theme.ink; comment: Theme.ink4; param: Theme.datum }
        }
        // read-only: a click on a method opens that feature (on the part and in the tree)
        MouseArea { objectName: "codeClick"; x: te.x; y: te.y; width: te.width; height: te.height; enabled: !cp.editing
            cursorShape: Qt.PointingHandCursor
            onClicked: function (m) { var f = cp.featureAt(Math.floor(m.y / cp.lineH) + 1); if (f && f !== Store.feature) Store.select(f) } }
    }

    // ── editing: what the kernel says, and the two ways out ──
    Column {
        id: foot
        visible: cp.editing
        y: parent.height - height; x: 10; width: parent.width - 20; spacing: 6; topPadding: 8; bottomPadding: 10
        Rectangle { x: -10; width: parent.width + 20; height: 1; color: Theme.rule }
        Txt { objectName: "codeOutcome"; width: parent.width; kind: "fine"; visible: text !== ""
            color: cp.err ? Theme.amber : Theme.ink2
            text: cp.err ? (cp.err.message || "Refused.") + (cp.err.hint ? " " + cp.err.hint : "")
                : cp.busy ? "Building in the kernel…"
                : cp.pv && cp.pv.ok ? (cp.pv.volume_mm3.change >= 0 ? "+" : "−") + F.fmt(Math.abs(cp.pv.volume_mm3.change), 1) + " mm³ of material · computed (B-rep), on the draft; nothing is saved until Rebuild"
                : cp.changed ? "Only the methods that changed are built again." : "Edit a feature's method; the rest is read-only here." }
        Row { spacing: 8
            Btn { objectName: "codeRebuild"; small: true; kind: "primary"; text: "Rebuild"; busy: cp.saving; busyText: "Saving…"; enabled: cp.changed && !cp.busy
                tip: "Save the edited methods as one revision; only they and what follows are built again"; onClicked: cp.rebuild() }
            Btn { objectName: "codePreview"; small: true; kind: "quiet"; text: "Preview"; busy: cp.busy; enabled: cp.changed && !cp.saving
                tip: "Build it on the part without saving"; onClicked: cp.preview() }
            Btn { objectName: "codeDiscard"; small: true; kind: "quiet"; text: "Discard"; enabled: cp.changed && !cp.saving
                tip: "Back to the head's code"; onClicked: cp.discard() } }
    }
}
