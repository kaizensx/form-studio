import QtQuick
import QtQuick3D
import FormNative

// Lines drawn over the part (an arrow, a bend line, a traced path): a flat list of xyz pairs in the part's frame.
// One draw: each segment a screen-facing quad `weight` pixels wide (WideLineGeometry, shaders/overline.vert) with a
// soft edge, at the front of the depth range. (It was drawn `passes` times, one-pixel lines a fraction of a pixel
// aside: on a software renderer a sheet-metal flat pattern's three lines were twelve draws, and turning the view
// cost the render thread twice the part's time.)
Node {
    id: ol
    property var points: []
    property color color: "#ffffff"
    property real weight: 2              // pixels
    property var port: null              // the viewport (its size and pixel ratio give the render pixels)
    property real depth: 0               // orders overlays among themselves (larger = further back)
    readonly property real dpr: port && port.dpr ? port.dpr : 1
    // (geo is null for the instant a result's overlay is taken down, between its context going and the item going)
    Model { visible: ol.visible && !!geo && geo.count > 0; pickable: false; castsShadows: false
        geometry: WideLineGeometry { id: geo; points: ol.visible ? ol.points : [] }
        materials: CustomMaterial { shadingMode: CustomMaterial.Unshaded; fragmentShader: "shaders/wideline.frag"; vertexShader: "shaders/overline.vert"
            depthDrawMode: Material.NeverDepthDraw; cullMode: Material.NoCulling
            sourceBlend: CustomMaterial.One; destinationBlend: CustomMaterial.OneMinusSrcAlpha
            property real uWidth: ol.weight * ol.dpr
            property vector2d uViewport: ol.port && ol.port.renderPx ? ol.port.renderPx : Qt.vector2d(1, 1)
            property real uDepth: ol.depth
            property color uColor: ol.color
            property real uWipe: -1; property real uWipeSide: 1; property real uDash: 0
            property vector3d uClipN; property real uClipD; property real uClip: 0 } }
}
