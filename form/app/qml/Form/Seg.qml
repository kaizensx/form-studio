import QtQuick

// Segmented control. model: [{ value, text, off, tip, badge }] or [string]. Left/Right move when it has keyboard focus.
// The selection is one raised thumb that glides to the option you click (a pick made with the keys lands at once).
// An item with off: true is shown but cannot be picked; its tip says why. badge: a small calm tag after the text
// ("Beta").
Rectangle {
    id: g
    property var model: []
    property var value: null
    signal picked(var value)
    implicitHeight: 30; implicitWidth: row.implicitWidth + 6; radius: height / 2
    opacity: enabled ? 1 : 0.5
    color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.07 : 0.05); border.color: Theme.rule
    activeFocusOnTab: true
    function _v(m) { return m.value !== undefined ? m.value : m }
    function _step(d) {
        for (var i = 0; i < model.length; i++) if (_v(model[i]) === value) {
            for (var k = i + d; k >= 0 && k < model.length; k += d) if (!model[k].off) { picked(_v(model[k])); return }
            return
        }
    }
    Keys.onLeftPressed: { _slide = false; _step(-1) }
    Keys.onRightPressed: { _slide = false; _step(1) }
    property Item _cur: null               // the option that is on
    property bool _slide: false            // the next move of the thumb glides (a click), or lands at once (keys, first layout)
    Rectangle { id: thumb; visible: !!g._cur; y: 3; height: g.height - 6; radius: height / 2
        x: g._cur ? row.x + g._cur.x : 0; width: g._cur ? g._cur.width : 0
        color: Theme.dark ? Theme.glass2 : Theme.plate3; border.width: Theme.dark ? 0 : 1; border.color: Theme.rule
        Rectangle { x: parent.radius; width: parent.width - 2 * parent.radius; y: 0; height: 1; color: Qt.rgba(1, 1, 1, Theme.dark ? 0.12 : 0) }
        Behavior on x { enabled: g._slide; NumberAnimation { duration: Theme.move(Theme.ui); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Behavior on width { enabled: g._slide; NumberAnimation { duration: Theme.move(Theme.ui); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }
    FocusRing { on: g.activeFocus; radius: g.radius + 3 }
    Row {
        id: row; x: 3; anchors.verticalCenter: parent.verticalCenter; spacing: 0     // centred whatever height the caller gives
        Repeater {
            model: g.model
            Rectangle {
                required property var modelData
                readonly property var v: g._v(modelData)
                readonly property bool on: v === g.value
                readonly property bool off: !!modelData.off
                width: lr.implicitWidth + 22; height: g.height - 6; radius: height / 2
                color: on || off ? "transparent" : sm.pressed ? Theme.washPress : sm.containsMouse ? Theme.washHover : "transparent"
                onOnChanged: if (on) g._cur = this; else if (g._cur === this) g._cur = null
                Component.onCompleted: if (on) g._cur = this
                Behavior on color { Tint {} }
                Row { id: lr; anchors.centerIn: parent; spacing: 5
                    Text { id: l; anchors.verticalCenter: parent.verticalCenter; text: modelData.text !== undefined ? modelData.text : modelData; renderType: Theme.textRender
                        font.family: Theme.sans; font.pixelSize: 12; font.weight: lr.parent.on ? Theme.wSemi : Theme.wMedium; color: lr.parent.on ? Theme.ink : lr.parent.off ? Theme.ink4 : sm.containsMouse ? Theme.ink : Theme.ink2 }
                    // made only for an option that has one (a workspace has about 170 options, few with a badge)
                    Loader { active: !!modelData.badge; visible: active; anchors.verticalCenter: parent.verticalCenter
                        sourceComponent: BetaTag { text: modelData.badge || ""; tip: ""; implicitHeight: 15 } } }
                MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; cursorShape: parent.off ? Qt.ArrowCursor : Qt.PointingHandCursor
                    onClicked: if (!parent.off) { g._slide = true; g.picked(parent.v) } }
                Tip { show: sm.containsMouse && !!modelData.tip; text: modelData.tip || "" }
            }
        }
    }
}
