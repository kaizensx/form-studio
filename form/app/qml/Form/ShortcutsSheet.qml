import QtQuick
import FormNative

// Keyboard shortcuts, in one place. Opened with "?".
// Keys are written the Qt way ("Ctrl+K"); Kbd shows them the platform's way (⌘K on macOS).
// Every row here is pressed by tests/journeys/shell.py, which fails if a key does not do what its row says.
Column {
    id: sh
    objectName: "shortcutsSheet"
    property string title: "Keyboard shortcuts"
    property string note: "Single keys work while a design is open and you are not typing"
    property int sheetWidth: Theme.sheetXl
    spacing: 16
    readonly property int gap: 36
    // three columns; each holds one or more titled groups
    readonly property var columns: [
        [{ title: "Viewport tools", rows: [
            ["V", "Select: click a feature, drag to orbit"],
            ["M", "Measure distances, faces and diameters"],
            ["N", "Annotate: pick, paint or lasso, keep, ask the agent"],
            ["X", "Section cut on or off; held, X-ray"],
            ["Space", "Held over a draft: the committed state"],
            ["A", "Analyze: thickness, zebra, curvature, draft and more"],
            ["E", "Assembly views and joints"],
            ["Q", "Move, rotate or scale with the gizmo; type a number while dragging"],
            ["T", "History: the revision timeline"],
            ["Esc", "Leave the tool or clear the selection"]] },
         { title: "Conversation", rows: [
            ["Return", "Send the message"],
            ["Shift+Return", "A new line in the message"],
            ["Up", "Bring back your last message"]] }],
        [{ title: "View and features", rows: [
            ["F", "Frame the selected feature, or the whole part"],
            ["1", "Iso view"], ["2", "Front view"], ["3", "Side view"], ["4", "Top view"], ["5", "Underside view"],
            [".", "Reset the view"],
            ["H", "Hide or show the selected feature"],
            ["Alt+H", "Show all features"],
            ["Right-click", "Quick actions for a feature"],
            ["Alt+click", "List everything under the pointer"],
            ["Double-click", "On a dimension: type the size"]] },
         { title: "Inside Measure and Annotate", rows: [
            ["D", "Measure: distance"], ["G", "Measure or Annotate: face"], ["O", "Measure: diameter"],
            ["R", "Annotate: edge"], ["P", "Annotate: point"], ["B", "Annotate: brush"], ["L", "Annotate: lasso"],
            ["[", "Brush smaller"], ["]", "Brush larger"],
            ["Shift+Click", "Add to the selection"], ["Alt+Drag", "Orbit while painting"]] }],
        [{ title: "Everywhere", rows: [
            ["Ctrl+K", "Search and commands"],
            ["Ctrl+N", "New design"],
            ["Ctrl+Shift+O", "New conversation"],
            ["Ctrl+J", "Show or hide the conversation"],
            ["Ctrl+.", "Focus: the part alone, both side columns away"],
            ["Ctrl+Shift+H", "All designs"],
            ["Ctrl+[", "Back to all designs"],
            ["Ctrl+,", "Settings"],
            [Theme.modeMod + "+1", "Design"], [Theme.modeMod + "+2", "Check"], [Theme.modeMod + "+3", "Make"], [Theme.modeMod + "+4", "Document"], [Theme.tabMod + "+1", "The model tab; 2 to 9 the next tabs"], ["Ctrl+I", "Overview of the design"],
            ["Ctrl+Return", "Commit the draft"],
            ["?", "This sheet"]] }]]
    // Pressing a combination while the sheet is open lights its caps: shortcuts are learnt by trying them. The keys are
    // caught here (not sent on to the app) except Esc and ?, which still close the sheet.
    property Item firstFocus: catcher
    property string lit: ""                  // the combination last pressed, normalised
    function norm(seq) { return String(seq).split("+").map(function (k) { return k.toLowerCase() }).sort().join("+") }
    function seqOf(e) {
        var mods = []
        if (e.modifiers & Qt.ControlModifier) mods.push("Ctrl")
        if (e.modifiers & Qt.MetaModifier) mods.push("Meta")
        if (e.modifiers & Qt.AltModifier) mods.push("Alt")
        var names = {}; names[Qt.Key_Return] = "Return"; names[Qt.Key_Enter] = "Return"; names[Qt.Key_Delete] = "Delete"; names[Qt.Key_Backspace] = "Backspace"
        names[Qt.Key_Up] = "Up"; names[Qt.Key_Down] = "Down"; names[Qt.Key_Left] = "Left"; names[Qt.Key_Right] = "Right"; names[Qt.Key_Tab] = "Tab"
        names[Qt.Key_Space] = "Space"; names[Qt.Key_Home] = "Home"; names[Qt.Key_End] = "End"; names[Qt.Key_Question] = "?"
        var k = names[e.key] || (e.key >= Qt.Key_F1 && e.key <= Qt.Key_F12 ? "F" + (e.key - Qt.Key_F1 + 1) : "")
        if (!k && e.key >= 0x20 && e.key < 0x7f) k = String.fromCharCode(e.key)
        if (!k) return ""
        if ((e.modifiers & Qt.ShiftModifier) && k !== "?") mods.push("Shift")
        return mods.concat([k]).join("+")
    }
    Item { id: catcher; width: 1; height: 1; focus: true
        Keys.onShortcutOverride: function (e) { if (e.key !== Qt.Key_Escape && e.key !== Qt.Key_Question) e.accepted = true }
        Keys.onPressed: function (e) {
            if (e.key === Qt.Key_Escape || e.key === Qt.Key_Shift || e.key === Qt.Key_Control || e.key === Qt.Key_Meta || e.key === Qt.Key_Alt) return
            var q = sh.seqOf(e)
            if (!q) return
            e.accepted = true
            sh.lit = sh.norm(q); unlit.restart()
            var hit = sh.all.some(function (r) { return sh.norm(r[0]) === sh.lit })
            try { catcher.Accessible.announce(hit ? sh.all.filter(function (r) { return sh.norm(r[0]) === sh.lit })[0][1] : "Not a shortcut", Accessible.Polite) } catch (x) {}
        } }
    Timer { id: unlit; interval: Theme.press * 6; onTriggered: sh.lit = "" }
    // flat list, for the tests and anything else that wants every row
    readonly property var all: { var o = []; columns.forEach(function (c) { c.forEach(function (g) { g.rows.forEach(function (r) { o.push(r) }) }) }); return o }

    Row { width: parent.width; spacing: sh.gap
        Repeater { model: sh.columns
            Column { id: colm; required property var modelData; width: (sh.width - sh.gap * 2) / 3; spacing: 18
                Repeater { model: colm.modelData
                    Column { id: g; required property var modelData; width: colm.width; spacing: 0
                        Txt { kind: "cap"; text: g.modelData.title; height: 24 }
                        Repeater { model: g.modelData.rows
                            Item { id: r; required property var modelData; required property int index
                                // a long line wraps to a second line rather than losing its end (frame-fit)
                                width: g.width; height: Math.max(32, lt.implicitHeight + 12)
                                Txt { id: lt; text: r.modelData[1]; tone: 2; anchors.verticalCenter: parent.verticalCenter; width: parent.width - kr.width - 16; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
                                Kbd { id: kr; keys: r.modelData[0]; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                    pressed: sh.lit !== "" && sh.norm(r.modelData[0]) === sh.lit } } } } } } } }

    Txt { kind: "fine"; width: parent.width
        text: "Single keys work while a design is open, not while you type in a field or the conversation. E needs a design with several parts; Esc also closes whatever is open; ↑ works while the message box is empty. Hiding a feature is visual only; the solid, checks and exports do not change." }
}
