import QtQuick
import FormNative

// A command to run by hand, as text a person can take: in mono, wrapped inside the box, selectable with the mouse
// (and Ctrl/Cmd+C), and Copy beside it. Copy says on its own face whether the text reached the clipboard ("Copied", or
// "Select and copy" when the system refused it), so the answer is where the person is looking, also inside a sheet
// that covers the toasts. One command per line; Copy takes them all, a line each, as a terminal runs them.
Rectangle {
    id: cb
    objectName: "commandBox"
    property string text: ""
    property string sid: ""                              // whose command it is, for the journeys
    property int copied: 0                               // 0 nothing yet · 1 copied · -1 the system refused
    readonly property alias selectedText: te.selectedText
    signal didCopy(bool ok)
    function copy() {
        var ok = Bridge.copy(cb.text)
        cb.copied = ok ? 1 : -1
        back.restart()
        if (!ok) te.selectAll()                          // the text is ready for Ctrl/Cmd+C
        didCopy(ok)
        return ok
    }
    width: parent ? parent.width : 0
    implicitHeight: Math.max(te.implicitHeight + 16, copyBtn.height + 12)
    height: implicitHeight
    radius: Theme.rSm
    color: Theme.glassWell
    border.width: 1; border.color: Theme.rule
    Timer { id: back; interval: 1800; onTriggered: cb.copied = 0 }
    TextEdit {
        id: te
        objectName: "commandText"
        readonly property string sid: cb.sid
        x: 10; y: 8; width: cb.width - copyBtn.width - 28
        text: cb.text
        readOnly: true; selectByMouse: true; persistentSelection: false
        textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere
        font.family: Theme.mono; font.pixelSize: 11
        color: Theme.ink; selectionColor: Theme.alpha(Theme.datum, 0.35); selectedTextColor: Theme.ink
        renderType: Theme.textRender
        Accessible.role: Accessible.StaticText
        Accessible.name: cb.text
    }
    Btn {
        id: copyBtn
        objectName: "commandCopy"
        readonly property string sid: cb.sid
        small: true; kind: "quiet"
        icon: cb.copied === 1 ? "check" : "copy"
        text: cb.copied === 1 ? "Copied" : cb.copied === -1 ? "Select and copy" : "Copy"
        tip: cb.copied === -1 ? "The system did not take it: the text is selected, press " + (Bridge.platform === "darwin" ? "⌘C" : "Ctrl+C") : ""
        anchors.right: parent.right; anchors.rightMargin: 6; y: 6
        onClicked: cb.copy()
    }
}
