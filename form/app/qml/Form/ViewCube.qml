import QtQuick

// The view cube: where you look from, at the stage's top right (direction I, decision 12). It is the camera's own
// cube: drawn from where the camera stands, so it turns as the part is orbited. Every one of the 26 standard views is
// on it: a face's middle is a face view (6), the band along an edge looks along that edge (12), the square at a
// corner looks from that corner (8). The camera glides there. The region under the pointer is lit, and the view you
// are looking from is drawn in the accent. A double click still looks from under. Keys 1 to 5 as before.
// Names: the faces are front (−Y), back, left (−X), side (+X, the side view), top and bottom; an edge or corner is its
// faces' names joined ("top-front", "top-front-side"); the corner front-left-top is the house's three-quarter "iso".
// Front, side, top and iso look as keys 2, 3, 4 and 1 do (a hair above the horizon, the framed three-quarter view);
// the rest look straight along their direction.
Glass {
    id: vc
    objectName: "viewCube"
    width: 64; height: 64; radius: 20
    property string view: Store.viewName
    signal picked(string name, real az, real el)
    Component.onCompleted: Store.viewCube = vc
    Component.onDestruction: if (Store.viewCube === vc) Store.viewCube = null
    readonly property var vp: Store.viewer
    readonly property real az: vp ? vp.az : -34
    readonly property real el: vp ? vp.el : 28.4
    readonly property color line: Theme.ink2
    readonly property color face: Theme.glass2
    readonly property color lit: Theme.alpha(Theme.datum, Theme.dark ? 0.26 : 0.2)
    readonly property color hot: Theme.alpha(Theme.datum, Theme.dark ? 0.42 : 0.34)
    readonly property real k: 12.5                   // pixels per half edge of the cube
    property var over: null                          // the region under the pointer: { d: [x, y, z], name }

    // the camera's frame from its azimuth and elevation (Viewport.fitDist: the eye sits along `back`)
    function frame(a, e) {
        var ra = a * Math.PI / 180, re = e * Math.PI / 180
        var b = [Math.sin(ra) * Math.cos(re), -Math.cos(ra) * Math.cos(re), Math.sin(re)]
        var r = [Math.cos(ra), Math.sin(ra), 0]
        var u = [b[1] * r[2] - b[2] * r[1], b[2] * r[0] - b[0] * r[2], b[0] * r[1] - b[1] * r[0]]
        if (u[2] < 0) u = [-u[0], -u[1], -u[2]]
        return { b: b, r: r, u: u }
    }
    function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
    function proj(f, p) { return [32 + vc.k * dot(p, f.r), 32 - vc.k * dot(p, f.u)] }
    // the six faces: normal n and two axes u, v in it
    readonly property var faces: [
        { n: [0, -1, 0], u: [1, 0, 0], v: [0, 0, 1] }, { n: [0, 1, 0], u: [-1, 0, 0], v: [0, 0, 1] },
        { n: [-1, 0, 0], u: [0, -1, 0], v: [0, 0, 1] }, { n: [1, 0, 0], u: [0, 1, 0], v: [0, 0, 1] },
        { n: [0, 0, 1], u: [1, 0, 0], v: [0, 1, 0] }, { n: [0, 0, -1], u: [1, 0, 0], v: [0, -1, 0] }]
    function nameOf(d) {
        var bits = []
        if (d[2] > 0) bits.push("top"); if (d[2] < 0) bits.push("bottom")
        if (d[1] < 0) bits.push("front"); if (d[1] > 0) bits.push("back")
        if (d[0] < 0) bits.push("left"); if (d[0] > 0) bits.push("side")
        var n = bits.join("-")
        return n === "top-front-left" ? "iso" : n
    }
    function label(name) {
        if (name === "iso") return "Iso (top, front, left)"
        var words = { top: "top", bottom: "bottom", under: "under", front: "front", back: "back", left: "left", side: "right side" }
        var s = name.split("-").map(function (w) { return words[w] || w }).join(", ")
        return s.charAt(0).toUpperCase() + s.slice(1) + (name.indexOf("-") < 0 ? " view" : name.split("-").length === 2 ? " (an edge)" : " (a corner)")
    }
    // the camera's azimuth and elevation that look from direction d at the part (the house's iso keeps its own)
    function azEl(d) {
        var nm = nameOf(d)
        if (vp && ["iso", "front", "side", "top"].indexOf(nm) >= 0) return vp.views[nm]      // the house's own, as keys 1 to 4
        var l = Math.hypot(d[0], d[1], d[2]), e = Math.asin(d[2] / l) * 180 / Math.PI
        var a = Math.abs(d[0]) + Math.abs(d[1]) < 1e-9 ? 0 : Math.atan2(d[0], -d[1]) * 180 / Math.PI
        return [a, Math.max(-89, Math.min(89, e))]
    }
    // what is under (x, y) of this item: the nearest face facing the camera, and its band: middle, edge or corner
    function regionAt(x, y) {
        var f = frame(az, el), best = null
        for (var i = 0; i < faces.length; i++) {
            var F = faces[i], c = dot(F.n, f.b)
            if (c <= 0.02) continue
            var o = proj(f, F.n), pu = proj(f, [F.n[0] + F.u[0], F.n[1] + F.u[1], F.n[2] + F.u[2]]), pv = proj(f, [F.n[0] + F.v[0], F.n[1] + F.v[1], F.n[2] + F.v[2]])
            var ax = pu[0] - o[0], ay = pu[1] - o[1], bx = pv[0] - o[0], by = pv[1] - o[1], det = ax * by - ay * bx
            if (Math.abs(det) < 1e-6) continue
            var dx = x - o[0], dy = y - o[1], s = (dx * by - dy * bx) / det, t = (ax * dy - ay * dx) / det
            if (Math.abs(s) > 1.04 || Math.abs(t) > 1.04) continue
            if (best && best.c >= c) continue
            var su = s < -0.5 ? -1 : s > 0.5 ? 1 : 0, tv = t < -0.5 ? -1 : t > 0.5 ? 1 : 0
            var d = [F.n[0] + su * F.u[0] + tv * F.v[0], F.n[1] + su * F.u[1] + tv * F.v[1], F.n[2] + su * F.u[2] + tv * F.v[2]]
            best = { c: c, d: d, name: nameOf(d), face: i, su: su, tv: tv }
        }
        return best
    }
    // where a named region is drawn now, in this item's pixels (the journeys click it), or null when it faces away
    function pointOf(name) {
        for (var y = 6; y < 58; y += 1) for (var x = 6; x < 58; x += 1) {
            var r = regionAt(x, y)
            if (r && r.name === name) {
                var n = 0, sx = 0, sy = 0
                for (var yy = y; yy < Math.min(58, y + 14); yy++) for (var xx = 6; xx < 58; xx++) {
                    var q = regionAt(xx, yy); if (q && q.name === name) { n++; sx += xx; sy += yy } }
                return n ? Qt.point(sx / n, sy / n) : Qt.point(x, y)
            }
        }
        return null
    }
    // the view the camera looks from now, if it is one of the 26 (within 2°)
    readonly property string current: {
        var f = frame(az, el), best = ""
        for (var x = -1; x <= 1; x++) for (var y = -1; y <= 1; y++) for (var z = -1; z <= 1; z++) {
            if (!x && !y && !z) continue
            var ae = azEl([x, y, z]), g = frame(ae[0], ae[1])
            if (dot(f.b, g.b) > Math.cos(2 * Math.PI / 180)) best = nameOf([x, y, z])
        }
        return best
    }

    Rectangle { anchors.fill: parent; anchors.margins: 4; radius: vc.radius - 4; color: cm.pressed ? Theme.washPress : cm.containsMouse ? Theme.washHover : "transparent"
        Behavior on color { Tint {} } }
    Canvas {
        id: art
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        property var key: [vc.az, vc.el, vc.over ? vc.over.name : "", vc.current, Theme.dark, vc.line, vc.face]
        onKeyChanged: requestPaint()
        onPaint: {
            var g = getContext("2d"), f = vc.frame(vc.az, vc.el)
            g.reset()
            g.lineJoin = "round"; g.lineCap = "round"
            var order = vc.faces.map(function (F, i) { return { F: F, i: i, c: vc.dot(F.n, f.b) } }).filter(function (o) { return o.c > 0.02 })
            order.sort(function (a, b) { return a.c - b.c })
            function pt(F, s, t) { return vc.proj(f, [F.n[0] + s * F.u[0] + t * F.v[0], F.n[1] + s * F.u[1] + t * F.v[1], F.n[2] + s * F.u[2] + t * F.v[2]]) }
            function quad(F, s0, t0, s1, t1) {
                var a = pt(F, s0, t0), b = pt(F, s1, t0), c = pt(F, s1, t1), d = pt(F, s0, t1)
                g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.lineTo(c[0], c[1]); g.lineTo(d[0], d[1]); g.closePath()
            }
            var band = [[-1, -0.5], [-0.5, 0.5], [0.5, 1]]
            for (var k = 0; k < order.length; k++) {
                var F = order[k].F
                // the face in glass, a breath lighter the more it faces you, so the cube reads as a solid
                quad(F, -1, -1, 1, 1)
                g.fillStyle = vc.face; g.fill()
                g.fillStyle = Qt.rgba(1, 1, 1, (Theme.dark ? 0.05 : 0.18) * order[k].c); g.fill()
                // its nine regions: the current view in the accent, the one under the pointer brighter
                for (var a = 0; a < 3; a++) for (var b = 0; b < 3; b++) {
                    var d = [F.n[0] + (a - 1) * F.u[0] + (b - 1) * F.v[0], F.n[1] + (a - 1) * F.u[1] + (b - 1) * F.v[1], F.n[2] + (a - 1) * F.u[2] + (b - 1) * F.v[2]]
                    var nm = vc.nameOf(d), hov = vc.over && vc.over.name === nm, cur = vc.current === nm
                    if (!hov && !cur) continue
                    quad(F, band[a][0], band[b][0], band[a][1], band[b][1])
                    g.fillStyle = hov ? vc.hot : vc.lit; g.fill()
                }
                // the face's outline, and faint lines that part its edge bands from its middle
                g.lineWidth = 1.1; g.strokeStyle = vc.line
                quad(F, -1, -1, 1, 1); g.stroke()
                g.lineWidth = 0.6; g.strokeStyle = Theme.alpha(vc.line, 0.32)
                for (var m = 0; m < 2; m++) {
                    var e0 = [-0.5, 0.5][m], p0 = pt(F, e0, -1), p1 = pt(F, e0, 1), q0 = pt(F, -1, e0), q1 = pt(F, 1, e0)
                    g.beginPath(); g.moveTo(p0[0], p0[1]); g.lineTo(p1[0], p1[1]); g.moveTo(q0[0], q0[1]); g.lineTo(q1[0], q1[1]); g.stroke()
                }
            }
        }
    }
    MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true
        onPositionChanged: function (e) { vc.over = vc.regionAt(e.x, e.y) }
        onExited: vc.over = null
        onClicked: function (e) { var r = vc.regionAt(e.x, e.y); if (!r) return; var ae = vc.azEl(r.d); vc.picked(r.name, ae[0], ae[1]) }
        onDoubleClicked: { var ae = vc.vp ? vc.vp.views.under : [-35.5, -41]; vc.picked("under", ae[0], ae[1]) } }
    // the view you picked is the one you are on: its name, for a moment, and the camera stays (Store.setView)
    property string flashText: ""
    property bool flashOn: false
    function flash(name) { flashText = label(name); flashOn = false; flashOn = true; flashOff.restart() }
    Timer { id: flashOff; interval: 1200; onTriggered: vc.flashOn = false }
    Tip { objectName: "viewFlash"; show: vc.flashOn; rest: 0; text: vc.flashText }
    Tip { show: cm.containsMouse && !cm.pressed && !!vc.over && !vc.flashOn      // over the cube: the shading chip stands under it
        text: vc.over ? vc.label(vc.over.name) + ". Double-click looks from under." : ""
        keys: vc.over ? (({ iso: "1", front: "2", side: "3", top: "4" })[vc.over.name] || "") : "" }
}
