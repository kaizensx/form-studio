import QtQuick
import FormNative

// A block of code in a reply, as an item of its own: an inset well with cut corners, the language it was fenced with
// as a caption, the code in mono, wrapped inside the column (at a word where it can, anywhere where it must), and
// Copy under the pointer. (Inside the reply's rich text a block of code was a table cell with a background: a plain
// rectangle with square corners.)
Rectangle {
    id: cb
    objectName: "codeBlock"
    property string code: ""
    property string lang: ""
    property bool caret: false               // the reply is still being written inside this block
    readonly property string text: body.text  // (what the interface tests read: the code, and the caret while it is written)
    radius: Theme.rMd
    color: Theme.dark ? Theme.well : Theme.alpha(Theme.lineBase, 0.045)
    border.width: 1; border.color: Theme.rule
    implicitHeight: body.y + body.implicitHeight + 11
    Accessible.role: Accessible.StaticText
    Accessible.name: (lang ? lang + " code: " : "Code: ") + code
    Txt { id: cap; visible: cb.lang !== ""; x: 12; y: 8; kind: "cap"; tone: 3; text: cb.lang; wrapMode: Text.NoWrap
        width: Math.min(implicitWidth, cb.width - 60); elide: Text.ElideRight }
    Txt { id: body; objectName: "codeText"; x: 12; y: cap.visible ? 27 : 10; width: cb.width - 24
        mono: true; font.pixelSize: Theme.tBody - 1; lineHeight: 1.45; wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: cb.caret ? cb.code + "▏" : cb.code }
    HoverHandler { id: hh }
    // Copy, made the first time the pointer comes to the block
    property bool met: false
    Connections { target: hh; enabled: !cb.met; function onHoveredChanged() { if (hh.hovered) cb.met = true } }
    Loader { active: cb.met; anchors.right: parent.right; anchors.rightMargin: 4; y: 4
        sourceComponent: Rectangle { width: copy.width; height: copy.height; radius: Theme.rSm; color: Theme.plate3; border.color: Theme.rule2
            opacity: hh.hovered || copy.hovered ? 1 : 0; visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            Btn { id: copy; objectName: "codeCopy"; small: true; kind: "quiet"; icon: "copy"; tip: "Copy the code"
                onClicked: { Bridge.copy(cb.code); Store.toast("Copied") } } } }
}
