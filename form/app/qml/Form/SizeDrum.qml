import QtQuick

// A drum for an ordered list of standard sizes (M2 … M6, gauges, bearing series): the chosen size on the reading line,
// its neighbours above and below smaller and quieter, one wheel notch, arrow key or drag step per size, and a firm
// settle with no overshoot. A free number field invites M5.3; seeing the neighbours makes "one size up" obvious.
//     sizes: ["M2", "M2.5", ...]; value; signal picked(value); note: function (size) { return "clearance 3.4 mm" }
// Reduced motion: the drum steps without gliding.
Item {
    id: dr
    property var sizes: []
    property var value: null
    property var note: function (s) { return "" }
    signal picked(var value)
    readonly property int at: Math.max(0, sizes.indexOf(value))
    readonly property int rowH: 22
    property real pos: at                          // the drum's turn, in sizes
    Behavior on pos { enabled: !drag.active; NumberAnimation { duration: Theme.move(Theme.press); easing.type: Easing.OutCubic } }
    implicitWidth: 220; implicitHeight: rowH * 3 + 8
    clip: true
    activeFocusOnTab: true
    Accessible.role: Accessible.SpinBox
    Accessible.name: "Size"
    Accessible.description: String(value) + (note(value) ? ", " + note(value) : "")
    function go(i) { i = Math.max(0, Math.min(sizes.length - 1, i)); if (sizes[i] !== value) { picked(sizes[i]); Feel.play("tick") } pos = i }
    onAtChanged: if (!drag.active) pos = at
    Keys.onUpPressed: go(at - 1)
    Keys.onDownPressed: go(at + 1)
    // the reading line
    Rectangle { x: 0; y: (dr.height - dr.rowH) / 2; width: dr.drumW; height: dr.rowH; radius: Theme.rSm; color: Theme.washOn; border.color: dr.activeFocus ? Theme.focus : Theme.rule }
    readonly property real drumW: 68
    Repeater {
        model: dr.sizes
        Txt {
            required property var modelData
            required property int index
            readonly property real d: index - dr.pos
            visible: Math.abs(d) < 2.2
            width: dr.drumW; horizontalAlignment: Text.AlignHCenter; mono: true; wrapMode: Text.NoWrap
            text: modelData
            y: dr.height / 2 + d * dr.rowH * (1 - 0.08 * Math.abs(d)) - implicitHeight / 2
            scale: 1 - 0.14 * Math.min(1.5, Math.abs(d))
            opacity: Math.max(0, 1 - 0.55 * Math.abs(d))
            font.weight: Math.abs(d) < 0.5 ? Theme.wSemi : Theme.wBody
            color: Math.abs(d) < 0.5 ? Theme.ink : Theme.ink3
        }
    }
    // beside the drum: what the size means (clearance, tap drill), from the standards table
    Txt { objectName: "sizeNote"; x: dr.drumW + 12; width: dr.width - x; anchors.verticalCenter: parent.verticalCenter
        kind: "fine"; mono: true; tone: 2; text: dr.note(dr.value); wrapMode: Text.WordWrap }
    MouseArea {
        width: dr.drumW; height: dr.height; cursorShape: Qt.SizeVerCursor
        onWheel: function (w) { dr.forceActiveFocus(); var n = w.angleDelta.y !== 0 ? -Math.sign(w.angleDelta.y) : -Math.sign(w.pixelDelta.y); if (n) dr.go(dr.at + n) }
        onClicked: function (m) { dr.forceActiveFocus(); var off = Math.round((m.y - dr.height / 2) / dr.rowH); if (off) dr.go(dr.at + off) }
        DragHandler { id: drag; target: null; yAxis.enabled: true; xAxis.enabled: false
            property real start: 0
            onActiveChanged: { if (active) start = dr.pos; else dr.go(Math.round(dr.pos)) }
            onTranslationChanged: if (active) dr.pos = Math.max(0, Math.min(dr.sizes.length - 1, start - translation.y / dr.rowH)) }
    }
}
