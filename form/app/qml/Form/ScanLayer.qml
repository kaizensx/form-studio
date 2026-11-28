import QtQuick
import QtQuick3D
import FormNative

// A scan check on the part (form/scan, form-scan-view/1): the scan, aligned onto the design, drawn in place of the
// clay part and coloured by its signed deviation on a diverging scale: missing material toward the blue end, extra
// material toward the warm end, the design's surface itself in the middle colour. The scale is Results.devAt, the
// legend is ScanScale. Nothing here computes: the arrays are the check's own file.
Node {
    id: sl
    property var host: null
    readonly property var r: host ? host.r : null
    readonly property bool on: !!host && !!r && host.kind === "scan" && !!r.range && !!r.file
    property alias scanGeo: sgeo
    Model {
        objectName: "scanModel"
        visible: sl.on; pickable: false
        geometry: ResultGeometry { id: sgeo
            source: sl.on ? ({ file: sl.r.file, kind: "scan", lo: sl.r.range[0], hi: sl.r.range[1] }) : ({}) }
        materials: CustomMaterial {
            shadingMode: CustomMaterial.Shaded; cullMode: Material.NoCulling
            vertexShader: "shaders/field.vert"; fragmentShader: "shaders/field.frag"
            property real uDeform: 0; property real uScale: 0; property real uDevelop: 1; property real uMix: 1
            property real uGlow: 0.0                       // a deviation is not a hot spot: no glow at either end
            property color uLow: Results.devLow; property color uMid: Results.devMid; property color uHigh: Results.devHigh
            property real uDither: sl.host && sl.host.port ? sl.host.port.ditherK : 1; property real uFilmic: Theme.dark ? 1 : 0
            property vector3d uClipN: sl.host && sl.host.port ? sl.host.port.clipN : Qt.vector3d(0, 1, 0)
            property real uClipD: sl.host && sl.host.port ? sl.host.port.clipD : 0
            property real uClip: sl.host && sl.host.port && sl.host.port.clipOn ? 1 : 0
        }
    }
    // the largest regions beyond the tolerance: a hairline box round each
    OverLine { objectName: "scanRegions"; visible: sl.on; port: sl.host ? sl.host.port : null; depth: 0.2; weight: 1
        points: { if (!sl.on) return []
            var out = [], rs = (sl.r.regions || []).slice(0, 4)
            function c(a, b, m) { return [m & 1 ? b[0] : a[0], m & 2 ? b[1] : a[1], m & 4 ? b[2] : a[2]] }
            for (var k = 0; k < rs.length; k++) { var lo = rs[k].box[0], hi = rs[k].box[1]
                for (var i = 0; i < 8; i++) for (var bit = 1; bit < 8; bit <<= 1) if (!(i & bit)) { var p = c(lo, hi, i), q = c(lo, hi, i | bit); out.push(p[0], p[1], p[2], q[0], q[1], q[2]) } }
            return out }
        color: Theme.alpha(Theme.ink, 0.5) }
}
