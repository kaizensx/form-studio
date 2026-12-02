import QtQuick
import "Matcaps.js" as Matcaps

// One matcap of the library in miniature: its base lit from the upper left (as shaders/clay.frag lights it), a
// highlight where it has one, a dark floor in the metals.
Item {
    id: mb
    property string matcap: "pearl"
    readonly property var m: Matcaps.byId(matcap)
    readonly property bool metal: matcap === "steel" || matcap === "gold"
    readonly property bool matte: matcap === "blueclay"
    implicitWidth: 14; implicitHeight: 14
    Rectangle { anchors.fill: parent; radius: width / 2
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.lighter(mb.m.base, mb.metal ? 1.7 : 1.35) }
            GradientStop { position: mb.metal ? 0.48 : 0.6; color: mb.m.base }
            GradientStop { position: mb.metal ? 0.52 : 1; color: mb.metal ? Qt.darker(mb.m.base, 2.6) : Qt.darker(mb.m.base, 1.7) }
            GradientStop { position: 1; color: Qt.darker(mb.m.base, mb.metal ? 1.8 : 1.7) } }
        border.width: 1; border.color: Theme.alpha(Theme.lineBase, 0.16) }
    Rectangle { visible: !mb.matte; x: parent.width * 0.24; y: parent.height * 0.18; width: parent.width * 0.26; height: width; radius: width / 2
        color: Qt.rgba(1, 1, 1, mb.matcap === "graphite" || mb.metal ? 0.85 : 0.55) }
}
