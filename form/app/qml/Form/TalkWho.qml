import QtQuick

// Who is answering: the agent's tag over the first thing it says or does in a turn. A small square (the datum of the
// mark, in the agent's own colour: Theme.agent), its name lettered like a drawing's caption, and the model in the
// muted ink beside it. While that turn is still being written the square breathes; with reduced motion it is still.
Item {
    id: who
    objectName: "agentTag"
    property string label: ""              // "Claude Code"
    property string model: ""              // "Opus 5.5"
    property bool live: false              // this turn is being written now
    implicitHeight: 16
    Accessible.role: Accessible.StaticText
    Accessible.name: label + (model ? ", " + model : "") + (live ? ", working" : "")
    Rectangle { id: sq; x: 1; width: 7; height: 7; radius: 1.5; anchors.verticalCenter: parent.verticalCenter; color: Theme.agent
        Rectangle { anchors.centerIn: parent; width: 15; height: 15; radius: 4; color: Theme.alpha(Theme.agent, 0.2); visible: who.live
            SequentialAnimation on scale { running: who.live && who.visible && !Theme.reduced; loops: Animation.Infinite; alwaysRunToEnd: true
                NumberAnimation { to: 1.3; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 0.9; duration: 700; easing.type: Easing.InOutSine } } } }
    Txt { id: name; objectName: "agentTagName"; x: 16; anchors.verticalCenter: parent.verticalCenter; kind: "cap"; color: Theme.strong(Theme.agent); wrapMode: Text.NoWrap
        width: Math.min(implicitWidth, who.width - 16); elide: Text.ElideRight; text: who.label }
    Txt { x: name.x + name.width + 8; anchors.baseline: name.baseline; mono: true; font.pixelSize: Theme.tCap; tone: 3; wrapMode: Text.NoWrap; readonly property bool same: who.model.toLowerCase() === who.label.toLowerCase()
        visible: who.model !== "" && !same && width > 30; width: Math.max(0, Math.min(implicitWidth, who.width - x)); elide: Text.ElideRight; text: who.model }
}
