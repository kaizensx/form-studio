import QtQuick

// Where a dragged file is, anywhere in the window, for the drop targets' edge lamps (EdgeLamp.qml). It lies under
// everything: a drag over a real drop target goes to that target (which reports its position too, Feel.dragMove);
// a drag anywhere else comes here, is followed, and a drop here does nothing.
DropArea {
    id: dw
    anchors.fill: parent
    z: -100
    onEntered: function (d) { d.accepted = d.hasUrls || d.hasText; Feel.dragMove(dw, d.x, d.y) }
    onPositionChanged: function (d) { Feel.dragMove(dw, d.x, d.y) }
    onExited: Feel.dragEnd()
    onDropped: function (d) { d.accepted = false; Feel.dragEnd() }
}
