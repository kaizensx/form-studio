import QtQuick

// One plate of thin glass that holds a list of rows (Line, StateRow): rows set themselves apart (StateRow with a hairline, Line with its own air).
Rectangle {
    width: parent ? parent.width : 0; radius: 16; color: Theme.glass
    default property alias body: pcol.data
    height: pcol.implicitHeight + 8
    Column { id: pcol; y: 4; width: parent.width }
}
