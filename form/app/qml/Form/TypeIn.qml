import QtQuick

// A number typed while dragging (wave N's readout, the gizmo): the keys go here while a drag is under way, so a value
// can be given exactly instead of by hand. Digits, a point, a minus and Backspace build it; Enter gives `entered` with
// the number exactly as typed; Esc clears it (a second Esc cancels the drag). The text is shown by whoever owns it,
// beside the pointer. Shortcuts of the window (1 to 5, E, X...) do not fire while it holds the keys.
Item {
    id: ti
    objectName: "typeIn"
    property string text: ""                 // what has been typed ("" = nothing: the pointer decides)
    property bool live: false                // listening (a drag is under way)
    readonly property bool typing: text !== ""
    readonly property real value: typing && isFinite(Number(text)) ? Number(text) : NaN
    signal entered(real v)
    signal cancelled()
    width: 0; height: 0
    function start() { text = ""; live = true; forceActiveFocus() }
    function stop() { live = false; text = "" }
    Keys.onShortcutOverride: function (e) { e.accepted = ti.live && ti._ours(e) }
    function _ours(e) {
        return (e.text >= "0" && e.text <= "9" && e.text.length === 1) || e.text === "." || e.text === "," || e.text === "-"
            || e.key === Qt.Key_Backspace || e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Escape
    }
    Keys.onPressed: function (e) {
        if (!ti.live) return
        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
            e.accepted = true
            if (ti.typing && isFinite(ti.value)) { var v = ti.value; ti.entered(v) }
            return
        }
        if (e.key === Qt.Key_Escape) { e.accepted = true; if (ti.typing) ti.text = ""; else ti.cancelled(); return }
        if (e.key === Qt.Key_Backspace) { e.accepted = true; ti.text = ti.text.slice(0, -1); return }
        var c = e.text === "," ? "." : e.text
        if (c === "-") { e.accepted = true; ti.text = ti.text.charAt(0) === "-" ? ti.text.slice(1) : "-" + ti.text; return }
        if (c === "." && ti.text.indexOf(".") >= 0) { e.accepted = true; return }
        if ((c >= "0" && c <= "9" && c.length === 1) || c === ".") { e.accepted = true; ti.text += c }
    }
}
