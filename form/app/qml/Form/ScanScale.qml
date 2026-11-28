import QtQuick

// The scale of a scan check (LegendStrip): signed deviation from -span to +span on the diverging ramp the scan is
// drawn in (Results.devAt), the tolerance band marked, and the readings at both ends and in the middle.
Item {
    id: ss
    property var d: null
    readonly property bool on: !!d && d.kind === "scan"
    readonly property real span: on ? d.range[1] : 1
    readonly property real tol: on ? d.tolerance : 0
    objectName: "scanScale"
    width: parent ? parent.width : 300; height: 30; visible: on
    function at(v) { return v >= 0 ? 0.6 + 0.4 * Math.min(1, v / span) : 0.6 * (1 - Math.min(1, -v / span)) }
    Canvas { id: bar; width: parent.width; height: 8; y: 2
        readonly property real t: ss.tol
        onTChanged: requestPaint(); onWidthChanged: requestPaint(); Component.onCompleted: requestPaint()
        Connections { target: Theme; function onDarkChanged() { bar.requestPaint() } }
        onPaint: { var g = getContext("2d"), gr = g.createLinearGradient(0, 0, width, 0); g.reset()
            for (var i = 0; i <= 20; i++) { var v = -ss.span + 2 * ss.span * i / 20; gr.addColorStop(i / 20, Results.devAt(ss.at(v))) }
            g.fillStyle = gr; g.beginPath(); g.roundedRect(0, 0, width, height, 4, 4); g.fill()
            // the tolerance band: two ticks at -tol and +tol
            g.fillStyle = Theme.ink
            for (var s = -1; s <= 1; s += 2) { var x = width * (0.5 + 0.5 * s * Math.min(1, ss.tol / ss.span)); g.fillRect(Math.round(x) - 1, -3, 2, height + 6) } } }
    Txt { y: 15; mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.NoWrap; text: Results.fmt(-ss.span, "mm") + "  missing" }
    Txt { y: 15; x: Math.round(parent.width / 2 - width / 2); mono: true; font.pixelSize: 11; tone: 2; wrapMode: Text.NoWrap
        text: "±" + Results.fmt(ss.tol, "mm") + " tolerance" }
    Txt { y: 15; anchors.right: parent.right; mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.NoWrap; text: "extra  +" + Results.fmt(ss.span, "mm") }
}
