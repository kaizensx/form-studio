import QtQuick
import QtQuick.Window

// Cuts what it holds to a rounded rectangle: a picture or a live 3D view inside a rounded card, so nothing pokes out
// of the card's corners. `clip: true` on a rounded Rectangle cuts to its square bounds, not to its corners.
//
//   Rectangle { radius: Theme.rMd; border.color: Theme.rule; color: Theme.plate
//       RoundClip { anchors.fill: parent; anchors.margins: 1; radius: Theme.rMd - 1      // concentric with the card
//           MiniView { anchors.fill: parent; projectId: p } } }
//
// For a picture use RoundImage, which is this with an Image in it. The radius is the container's inner radius: its
// own radius less the margin the content stands in. `topRadius` and `bottomRadius` round only one end (a view at
// the top of a card whose lower half is text). The cut is a shader (shaders/round.frag) on the item's layer: the
// corner's exact distance, antialiased over one device pixel, so it stays sharp at any scale. After changing
// round.frag, build it again:
//   pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o shaders/round.frag.qsb shaders/round.frag
// A software renderer has no shaders: there it clips to the square bounds, as before.
Item {
    id: rc
    property real radius: Theme.rMd
    property real topRadius: radius
    property real bottomRadius: radius
    readonly property bool cut: GraphicsInfo.api !== GraphicsInfo.Software && (topRadius > 0 || bottomRadius > 0)
    clip: !cut
    layer.enabled: cut && visible && width > 0 && height > 0
    layer.smooth: true
    layer.effect: ShaderEffect {
        property var source
        property size size: Qt.size(width, height)
        property real radiusTop: rc.topRadius
        property real radiusBottom: rc.bottomRadius
        property real aa: 1 / (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1)
        fragmentShader: "shaders/round.frag.qsb"
    }
}
