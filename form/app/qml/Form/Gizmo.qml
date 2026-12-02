import QtQuick
import "F.js" as F

// The move, rotate and scale gizmo (tool Move, key Q): a part of an assembly, or the body of a one-body design, placed
// on the stage. Arrows move along X, Y and Z; rings turn about them, through the part's middle; the square scales the
// body about its middle (a part's size comes from its features, so parts are not scaled). Shift snaps to whole
// millimetres, 5° or tenths. While dragging, typing a number shows it beside the pointer and Enter takes exactly that.
//
// Nothing is moved by a transform the design does not know about. During the drag the part is drawn where it would go
// (Viewport.gizmoPv, a preview); on release the change is sent to the engine (POST place, form/stagetools.py), which
// writes it into the design's source (a Part's move= and rotate= in assembly(), or the body's placement feature) and
// saves one revision; the part on the stage is then the rebuilt one. A refusal (a building block without source, a
// placement written as an expression) is said under the pointer and the part goes back.
// Parts are placed at rest: the gizmo puts every joint at 0 and shows the parts assembled.
// A part on a slide, hinge or cylindrical joint has one more handle in the datum colour: an arrow along the slide
// (Move) or a ring about the hinge's own axis (Rotate). It moves the part within its travel, with everything below it
// in the tree; on release that pose becomes the part's rest (POST place with joint=, form/stagetools.py place_joint):
// its declaration, the joints below it and its own range are written, so the ends of its travel stay put.
Item {
    id: gz
    objectName: "gizmo"
    required property var vp
    property bool on: false
    property string mode: "move"                  // move | rotate | scale
    property string partId: ""                    // the assembly part being placed ("" with an assembly: none yet)
    readonly property bool asm: !!vp.asm
    readonly property var part: asm && partId ? vp.partById(partId) : null
    readonly property bool ready: on && !!vp.model && (asm ? !!part : true) && !vp.sketching && !vp.mapShown
    // the parts that ride with it (attach=, no joint between): the engine moves them the same way
    readonly property var attached: {
        if (!part || !vp.asm) return []
        var out = [], ps = vp.asm.parts, grow = true, set = {}
        set[part.id] = true
        while (grow) { grow = false
            for (var i = 0; i < ps.length; i++) if (!set[ps[i].id] && ps[i].parent && set[ps[i].parent] && !ps[i].joint) { set[ps[i].id] = true; out.push(ps[i].id); grow = true } }
        return out
    }
    // where it is drawn: the part's middle (assembled, at rest) or the body's, in design millimetres
    // its own joint, when it has one that moves along or about one axis
    readonly property var joint: { if (!part || !vp.jointOf) return null; var j = vp.jointOf(part.id)
        return j && (j.kind === "slide" || j.kind === "hinge" || j.kind === "cylindrical") ? j : null }
    readonly property bool jointHere: !!joint && (joint.kind === "slide" ? mode === "move" : mode === "rotate")
    readonly property vector3d jAxis: joint ? Qt.vector3d(joint.axis[0], joint.axis[1], joint.axis[2]).normalized() : Qt.vector3d(0, 0, 1)
    // the point of the joint's axis nearest the part's middle: where its ring is drawn and what it turns about
    readonly property vector3d jAbout: {
        if (!joint || !joint.origin) return centre
        var o = Qt.vector3d(joint.origin[0], joint.origin[1], joint.origin[2])
        return o.plus(jAxis.times(centre.minus(o).dotProduct(jAxis)))
    }
    readonly property var jRange: joint && joint.range ? joint.range : [-1e9, 1e9]
    // every part below it in the tree (attached or jointed): what the joint handle carries
    readonly property var below: {
        if (!part || !vp.asm) return []
        var out = [], ps = vp.asm.parts, grow = true, set = {}
        set[part.id] = true
        while (grow) { grow = false
            for (var i = 0; i < ps.length; i++) if (!set[ps[i].id] && ps[i].parent && set[ps[i].parent]) { set[ps[i].id] = true; out.push(ps[i].id); grow = true } }
        return out
    }
    readonly property vector3d centre: {
        var b = part ? part.bbox : vp.model && vp.model.bbox ? vp.model.bbox : null
        return b ? Qt.vector3d((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2, (b[0][2] + b[1][2]) / 2) : Qt.vector3d(0, 0, 0)
    }
    readonly property var axes: [Qt.vector3d(1, 0, 0), Qt.vector3d(0, 1, 0), Qt.vector3d(0, 0, 1)]
    readonly property var axisName: ["X", "Y", "Z"]
    readonly property var tones: Theme.dark ? ["#e27d6f", "#7fc79a", "#7ea7f0"] : ["#c4584a", "#3f9a64", "#3f6fcc"]
    // drag state
    property bool active: false
    property int axis: -1                         // the handle held: 0..2 an axis (arrow or ring), 3 the scale square
    property point down
    property point at
    property real amount: 0                       // mm (move), degrees (rotate) or the factor (scale)
    property string phase: ""                     // "" | "saving" | "saved" | "refused"
    property string said: ""
    property bool waiting: false                  // the engine saved it: the preview stays until the rebuilt part lands
    readonly property string unit: mode === "move" ? "mm" : mode === "rotate" ? "°" : "×"

    onOnChanged: {
        if (on && asm) { if (Store.asmMode !== "assembled") Store.setAsmMode("assembled"); if (Object.keys(Store.pose || {}).length) Store.pose = ({}) }
        if (!on) { vp.gizmoPv = null; active = false; typeIn.stop() }
    }
    onPartIdChanged: { phase = ""; said = "" }
    Connections { target: gz.vp
        function onPickedHit(h) { if (gz.on && gz.asm && h && h.part && !gz.active) gz.partId = h.part }
        function onModelChanged() { if (gz.waiting) { gz.waiting = false; gz.vp.gizmoPv = null } } }
    Connections { target: Store; function onPidChanged() { gz.partId = ""; gz.vp.gizmoPv = null; gz.mode = "move" } }

    // ── where things are on screen ──
    function px(p) { return vp.designPx(p) }
    readonly property var _camKey: [vp.dist, vp.az, vp.el, vp.target, vp.shift, vp.fitK, vp.width, vp.height, vp.shownLeft, vp.shownTop, centre, ready]
    readonly property point c2: { var _d = _camKey; var p = ready ? px(centre) : null; return p ? p : Qt.point(-1000, -1000) }
    readonly property real mmPx: Math.max(1e-6, vp.mmPerPx)
    readonly property real armPx: 84
    function dirOf(i) {                           // screen direction (unit) and pixels per mm of axis i (4: the joint's)
        var _d = _camKey
        var ax = i === 4 ? jAxis : axes[i]
        var a = px(centre), b = px(centre.plus(ax.times(10 * mmPx)))
        if (!a || !b) return { x: 0, y: 0, k: 0 }
        var dx = (b.x - a.x), dy = (b.y - a.y), l = Math.hypot(dx, dy)
        return { x: l > 1e-6 ? dx / l : 0, y: l > 1e-6 ? dy / l : 0, k: l / (10 * mmPx) }
    }
    function ring(i, n) {                         // screen points of the ring about axis i (radius: armPx * 0.72 on screen)
        var _d = _camKey
        var ax = i === 4 ? jAxis : axes[i], u, w, r = armPx * (i === 4 ? 0.95 : 0.72) * mmPx, out = [], c0 = i === 4 ? jAbout : centre
        if (i === 4) { var ref = Math.abs(ax.x) < 0.9 ? Qt.vector3d(1, 0, 0) : Qt.vector3d(0, 1, 0)
            u = ref.minus(ax.times(ref.dotProduct(ax))).normalized(); w = ax.crossProduct(u) }
        else { u = axes[(i + 1) % 3]; w = axes[(i + 2) % 3] }
        for (var k = 0; k <= n; k++) {
            var t = k / n * 2 * Math.PI, p = px(c0.plus(u.times(r * Math.cos(t))).plus(w.times(r * Math.sin(t))))
            if (p) out.push(p)
        }
        return out
    }
    function facing(i) {                          // the axis points towards the eye (+1) or away (-1)
        var ra = vp.az * Math.PI / 180, re = vp.el * Math.PI / 180
        var b = [Math.sin(ra) * Math.cos(re), -Math.cos(ra) * Math.cos(re), Math.sin(re)]
        if (i === 4) return jAxis.x * b[0] + jAxis.y * b[1] + jAxis.z * b[2] >= 0 ? 1 : -1
        return b[i] >= 0 ? 1 : -1
    }
    // a handle's name, centred on (x, y) with a halo so it reads over the part and the floor alike
    function label(g, t, x, y) {
        g.font = "600 11px sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"
        g.lineWidth = 4; g.strokeStyle = Theme.alpha(Theme.dark ? "#000000" : "#ffffff", 0.7); g.strokeText(t, x, y)
        g.fillStyle = Theme.datum; g.fillText(t, x, y)
        g.textAlign = "start"; g.textBaseline = "alphabetic"
    }
    readonly property point jc2: { var _d = _camKey; var p = ready && joint ? px(jAbout) : null; return p ? p : c2 }
    // the handle under (x, y): 0..2 arrow or ring, 3 the scale square, -1 none
    function handleAt(x, y) {
        if (!ready) return -1
        var best = -1, bd = 9
        for (var i = 0; i < 3; i++) {
            if (mode === "move" || mode === "scale") {
                var d = dirOf(i); if (!d.k) continue
                var ex = c2.x + d.x * armPx, ey = c2.y + d.y * armPx
                var t = Math.max(0.18, Math.min(1, ((x - c2.x) * d.x + (y - c2.y) * d.y) / armPx))
                var q = Math.hypot(x - (c2.x + d.x * armPx * t), y - (c2.y + d.y * armPx * t))
                if (mode === "move" && q < bd) { bd = q; best = i }
            } else {
                var pts = ring(i, 48)
                for (var k = 1; k < pts.length; k++) {
                    var a = pts[k - 1], b = pts[k], vx = b.x - a.x, vy = b.y - a.y, L = vx * vx + vy * vy
                    var s = L > 0 ? Math.max(0, Math.min(1, ((x - a.x) * vx + (y - a.y) * vy) / L)) : 0
                    var dd = Math.hypot(x - a.x - s * vx, y - a.y - s * vy)
                    if (dd < bd) { bd = dd; best = i }
                }
            }
        }
        if (mode === "scale" && !asm && Math.abs(x - (c2.x + 46)) <= 9 && Math.abs(y - (c2.y - 46)) <= 9) return 3
        if (jointHere) {                          // the joint's own handle, in the datum colour
            if (joint.kind === "slide") {
                var jd = dirOf(4)
                if (jd.k) { var jt = Math.max(0.18, Math.min(1, ((x - c2.x) * jd.x + (y - c2.y) * jd.y) / (armPx * 1.25)))
                    if (Math.hypot(x - (c2.x + jd.x * armPx * 1.25 * jt), y - (c2.y + jd.y * armPx * 1.25 * jt)) < bd) { bd = 0; best = 4 } }
            } else {
                var jp = ring(4, 48)
                for (var m = 1; m < jp.length; m++) {
                    var ja = jp[m - 1], jb = jp[m], jx = jb.x - ja.x, jy = jb.y - ja.y, jl = jx * jx + jy * jy
                    var js = jl > 0 ? Math.max(0, Math.min(1, ((x - ja.x) * jx + (y - ja.y) * jy) / jl)) : 0
                    if (Math.hypot(x - ja.x - js * jx, y - ja.y - js * jy) < bd) { bd = 0; best = 4 }
                }
            }
        }
        return mode === "scale" ? -1 : best
    }

    // ── the drag ──
    function begin(i, x, y) {
        axis = i; down = Qt.point(x, y); at = down; active = true; phase = ""; said = ""; amount = mode === "scale" ? 1 : 0
        typeIn.start(); preview()
    }
    function move(x, y, mods) {
        at = Qt.point(x, y)
        if (typeIn.typing) return
        var snap = !!(mods & Qt.ShiftModifier), v
        if (axis === 4) {                         // along or about the joint, within its travel
            if (joint.kind === "slide") {
                var jd = dirOf(4)
                v = jd.k ? ((x - down.x) * jd.x + (y - down.y) * jd.y) / jd.k : 0
                v = snap ? Math.round(v) : Math.round(v / 0.1) * 0.1
            } else {
                var b0 = Math.atan2(down.y - jc2.y, down.x - jc2.x), b1 = Math.atan2(y - jc2.y, x - jc2.x)
                var dj = (b1 - b0) * 180 / Math.PI
                while (dj > 180) dj -= 360
                while (dj < -180) dj += 360
                v = -dj * facing(4)
                v = snap ? Math.round(v / 5) * 5 : Math.round(v)
            }
            amount = Math.max(jRange[0], Math.min(jRange[1], v))
            preview()
            return
        }
        if (mode === "move") {
            var d = dirOf(axis)
            v = d.k ? ((x - down.x) * d.x + (y - down.y) * d.y) / d.k : 0
            if (snap) v = Math.round(v)
            else v = Math.round(v / 0.1) * 0.1
        } else if (mode === "rotate") {
            var a0 = Math.atan2(down.y - c2.y, down.x - c2.x), a1 = Math.atan2(y - c2.y, x - c2.x)
            var dv = (a1 - a0) * 180 / Math.PI
            while (dv > 180) dv -= 360
            while (dv < -180) dv += 360
            v = -dv * facing(axis)
            v = snap ? Math.round(v / 5) * 5 : Math.round(v)
        } else {
            var r0 = Math.max(8, Math.hypot(down.x - c2.x, down.y - c2.y)), r1 = Math.hypot(x - c2.x, y - c2.y)
            v = Math.max(0.05, r1 / r0)
            v = snap ? Math.max(0.1, Math.round(v * 10) / 10) : Math.round(v * 100) / 100
        }
        amount = v
        preview()
    }
    function preview() {
        var ids = part ? [part.id].concat(axis === 4 ? below : attached) : []
        if (axis === 4) {
            var jp = { ids: ids, body: false, about: jAbout, move: Qt.vector3d(0, 0, 0), axis: jAxis, deg: 0, scale: 1 }
            if (joint.kind === "slide") jp.move = jAxis.times(amount); else jp.deg = amount
            vp.gizmoPv = jp
            return
        }
        var pv = { ids: ids, body: !asm, about: centre, move: Qt.vector3d(0, 0, 0), axis: Qt.vector3d(0, 0, 1), deg: 0, scale: 1 }
        if (mode === "move") pv.move = axes[axis].times(amount)
        else if (mode === "rotate") { pv.axis = axes[axis]; pv.deg = amount }
        else pv.scale = amount
        vp.gizmoPv = pv
    }
    function release() {
        if (!active) return
        if (typeIn.typing) return                 // a number being typed: Enter takes it, Esc goes back to the pointer
        active = false; typeIn.stop()
        send()
    }
    function cancel() { active = false; typeIn.stop(); vp.gizmoPv = null; amount = 0; phase = "" }
    function send() {
        var still = mode === "scale" ? Math.abs(amount - 1) < 1e-9 : Math.abs(amount) < 1e-9
        if (still) { vp.gizmoPv = null; return }
        var c = [centre.x, centre.y, centre.z], body = { part: part ? part.id : "", about: c, attached: attached,
            label: part ? part.label : "", expect_head: Store.project ? Store.project.head : undefined }
        if (axis === 4) body = { part: part.id, joint: amount, label: part.label, expect_head: body.expect_head }
        var ax = [0, 0, 0]; ax[axis === 3 ? 2 : axis] = 1
        if (mode === "move") body.move = [ax[0] * amount, ax[1] * amount, ax[2] * amount]
        else if (mode === "rotate") body.rotate = { axis: ax, deg: amount, about: c }
        else body.scale = amount
        phase = "saving"; said = ""
        var head = body.expect_head
        Store.ppost("/place", body).then(function (r) {
            gz.phase = "saved"; gz.said = (r.note || "Placed") + " · saved as " + F.pad(r.head)
            gz.waiting = true; Store.refresh(true)
            if (r.job) Store.track(r.job)
            hideT.interval = 3200; hideT.restart()
        }, function (e) {
            gz.phase = "refused"; gz.said = (e && e.message ? e.message : "It could not be placed.") + (e && e.hint ? " " + e.hint : "")
            gz.vp.gizmoPv = null; hideT.interval = 7000; hideT.restart()
        })
    }
    Timer { id: hideT; onTriggered: if (!gz.active) { gz.phase = ""; gz.said = "" } }
    TypeIn { id: typeIn
        onEntered: function (v) {
            if (!gz.active) return
            if (gz.mode === "scale" && !(v > 0)) { gz.phase = "refused"; gz.said = "A scale is a number above zero."; return }
            if (gz.axis === 4 && (v < gz.jRange[0] || v > gz.jRange[1])) {
                var lo = gz.jRange[0], hi = gz.jRange[1], u = gz.joint.kind === "slide" ? " mm" : "°"
                gz.cancel(); gz._enterDone = true
                gz.phase = "refused"; gz.said = "Its travel is " + F.fmt(lo, 0) + " to " + F.fmt(hi, 0) + u + "; nothing was saved."
                hideT.interval = 7000; hideT.restart(); return }
            gz.amount = v; typeIn.stop(); gz.preview(); gz.active = false; gz._enterDone = true; gz.send()
        }
        onCancelled: gz.cancel() }
    property bool _enterDone: false
    readonly property alias typedText: typeIn.text

    // ── input: presses on a handle only; everything else goes through to the stage (orbit, pick a part) ──
    MouseArea {
        anchors.fill: parent
        enabled: gz.ready && gz.phase !== "saving"
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        property int hot: -1
        cursorShape: hot >= 0 ? Qt.SizeAllCursor : Qt.ArrowCursor
        onPositionChanged: function (e) { if (gz.active) gz.move(e.x, e.y, e.modifiers); else hot = gz.handleAt(e.x, e.y) }
        onPressed: function (e) {
            var h = gz.handleAt(e.x, e.y)
            if (h < 0) { e.accepted = false; return }
            gz._enterDone = false
            gz.begin(h, e.x, e.y)
        }
        onReleased: { if (gz._enterDone) { gz._enterDone = false; return } gz.release() }
        onCanceled: gz.release()
    }

    // ── drawing ──
    Canvas {
        id: art
        anchors.fill: parent
        visible: gz.ready
        property var key: [gz._camKey, gz.mode, gz.axis, gz.active, gz.amount, Theme.dark, gz.c2, gz.jointHere]
        onKeyChanged: requestPaint()
        onPaint: {
            var g = getContext("2d"); g.reset()
            if (!gz.ready) return
            var c = gz.c2
            g.lineCap = "round"; g.lineJoin = "round"
            for (var i = 0; i < 3; i++) {
                var lit = gz.active && gz.axis === i, dim = gz.active && gz.axis !== i
                g.globalAlpha = dim ? 0.25 : 1
                g.strokeStyle = gz.tones[i]; g.fillStyle = gz.tones[i]
                if (gz.mode === "move" || gz.mode === "scale") {
                    var d = gz.dirOf(i); if (!d.k) continue
                    var ex = c.x + d.x * gz.armPx, ey = c.y + d.y * gz.armPx
                    // a soft halo under each line, so it reads over the part and the floor alike
                    g.strokeStyle = Theme.alpha(Theme.dark ? "#000000" : "#ffffff", dim ? 0 : 0.55); g.lineWidth = lit ? 7 : 5.5
                    g.beginPath(); g.moveTo(c.x + d.x * 14, c.y + d.y * 14); g.lineTo(ex, ey); g.stroke()
                    g.strokeStyle = gz.tones[i]; g.lineWidth = lit ? 3.2 : 2.4
                    g.beginPath(); g.moveTo(c.x + d.x * 14, c.y + d.y * 14); g.lineTo(ex, ey); g.stroke()
                    if (gz.mode === "move") {               // an arrowhead
                        var nx = -d.y, ny = d.x
                        g.beginPath(); g.moveTo(ex + d.x * 11, ey + d.y * 11); g.lineTo(ex + nx * 5, ey + ny * 5); g.lineTo(ex - nx * 5, ey - ny * 5); g.closePath(); g.fill()
                    } else { g.beginPath(); g.arc(ex, ey, 3, 0, 2 * Math.PI); g.fill() }
                    g.globalAlpha = dim ? 0.25 : 0.9
                    g.font = "600 10px sans-serif"; g.fillText(gz.axisName[i], ex + d.x * 16 - 3, ey + d.y * 16 + 4)
                } else {
                    var pts = gz.ring(i, 64)
                    for (var pass = dim ? 1 : 0; pass < 2; pass++) {          // a dimmed ring has no halo
                        g.strokeStyle = pass ? gz.tones[i] : Theme.alpha(Theme.dark ? "#000000" : "#ffffff", 0.5)
                        g.lineWidth = pass ? (lit ? 3.2 : 2.2) : (lit ? 7 : 5.5)
                        g.beginPath()
                        for (var k = 0; k < pts.length; k++) { if (k) g.lineTo(pts[k].x, pts[k].y); else g.moveTo(pts[k].x, pts[k].y) }
                        g.stroke()
                    }
                }
            }
            g.globalAlpha = 1
            // the joint's own handle: along the slide, or a ring about the hinge's axis, in the datum colour
            if (gz.jointHere) {
                var jl = gz.active && gz.axis === 4, jdim = gz.active && gz.axis !== 4
                g.globalAlpha = jdim ? 0.25 : 1
                if (gz.joint.kind === "slide") {
                    var jd = gz.dirOf(4)
                    if (jd.k) {
                        var L = gz.armPx * 1.25, jx = c.x + jd.x * L, jy = c.y + jd.y * L, bx = c.x - jd.x * L * 0.45, by = c.y - jd.y * L * 0.45
                        g.strokeStyle = Theme.alpha(Theme.dark ? "#000000" : "#ffffff", jdim ? 0 : 0.55); g.lineWidth = jl ? 8 : 6.5
                        g.beginPath(); g.moveTo(bx, by); g.lineTo(jx, jy); g.stroke()
                        g.strokeStyle = Theme.datum; g.fillStyle = Theme.datum; g.lineWidth = jl ? 3.6 : 2.8
                        g.setLineDash([6, 4]); g.beginPath(); g.moveTo(bx, by); g.lineTo(c.x, c.y); g.stroke(); g.setLineDash([])
                        g.beginPath(); g.moveTo(c.x, c.y); g.lineTo(jx, jy); g.stroke()
                        var nx = -jd.y, ny = jd.x
                        g.beginPath(); g.moveTo(jx + jd.x * 12, jy + jd.y * 12); g.lineTo(jx + nx * 6, jy + ny * 6); g.lineTo(jx - nx * 6, jy - ny * 6); g.closePath(); g.fill()
                        gz.label(g, gz.joint.label || "Joint", jx + jd.x * 20, jy + jd.y * 20)
                    }
                } else {
                    var rp = gz.ring(4, 72)
                    for (var jpass = jdim ? 1 : 0; jpass < 2; jpass++) {
                        g.strokeStyle = jpass ? Theme.datum : Theme.alpha(Theme.dark ? "#000000" : "#ffffff", 0.5)
                        g.lineWidth = jpass ? (jl ? 3.6 : 2.6) : (jl ? 8 : 6.5)
                        g.beginPath()
                        for (var q = 0; q < rp.length; q++) { if (q) g.lineTo(rp[q].x, rp[q].y); else g.moveTo(rp[q].x, rp[q].y) }
                        g.stroke()
                    }
                    if (rp.length) {                       // the name outside the ring, where it reaches furthest on screen
                        var far = rp[0], fd = -1
                        for (var r2 = 0; r2 < rp.length; r2++) { var dd2 = Math.hypot(rp[r2].x - gz.jc2.x, rp[r2].y - gz.jc2.y); if (dd2 > fd) { fd = dd2; far = rp[r2] } }
                        var ux = fd > 0 ? (far.x - gz.jc2.x) / fd : 0, uy = fd > 0 ? (far.y - gz.jc2.y) / fd : -1
                        gz.label(g, gz.joint.label || "Hinge", far.x + ux * 22, far.y + uy * 22)
                    }
                }
                g.globalAlpha = 1
            }
            // the middle, and in Scale the square that scales the body
            g.fillStyle = Theme.alpha(Theme.plate2, 0.95); g.strokeStyle = Theme.ink2; g.lineWidth = 1.4
            g.beginPath(); g.arc(c.x, c.y, 4.5, 0, 2 * Math.PI); g.fill(); g.stroke()
            if (gz.mode === "scale" && !gz.asm) {
                g.strokeStyle = Theme.datum; g.lineWidth = gz.axis === 3 && gz.active ? 2.6 : 1.8
                g.beginPath(); g.moveTo(c.x + 8, c.y - 8); g.lineTo(c.x + 40, c.y - 40); g.stroke()
                g.fillStyle = Theme.alpha(Theme.datum, 0.9); g.fillRect(c.x + 39, c.y - 53, 14, 14)
            }
        }
    }

    // ── the modes, under the tool ribbon's line: Move, Rotate, Scale, and what is being placed ──
    Glass {
        id: bar
        objectName: "gizmoBar"
        visible: gz.on && !!gz.vp.model
        // under the ribbon: on its left edge and as wide as it, one line high (the frame grid's lineH); without the
        // ribbon, at the free stage's corner, sized to what it shows
        readonly property bool onLine: gz.vp.lineW > 0
        x: onLine ? Math.round(gz.vp.lineX) : Math.round(Math.max(12, gz.vp.shownLeft + 12)); y: onLine ? Math.round(gz.vp.lineY) : Math.round(gz.vp.shownTop + 12)
        width: onLine ? Math.round(gz.vp.lineW) : row.implicitWidth + 16; height: Theme.lineH; radius: Theme.lineH / 2
        Row {
            id: row
            x: 6; anchors.verticalCenter: parent.verticalCenter; spacing: 6
            Seg {
                objectName: "gizmoMode"
                anchors.verticalCenter: parent.verticalCenter
                model: gz.asm ? [{ value: "move", text: "Move" }, { value: "rotate", text: "Rotate" }]
                              : [{ value: "move", text: "Move" }, { value: "rotate", text: "Rotate" }, { value: "scale", text: "Scale" }]
                value: gz.mode
                onPicked: function (v) { gz.mode = v }
            }
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                kind: "fine"; tone: 2; wrapMode: Text.NoWrap
                text: gz.asm ? (gz.part ? gz.part.label + (gz.attached.length ? " with " + gz.attached.length + " attached" : "") + " · at rest"
                                          + (gz.joint ? (gz.jointHere ? " · the lit handle moves it along " + (gz.joint.label || "its joint") : " · " + (gz.joint.kind === "slide" ? "Move" : "Rotate") + " shows its joint's handle") : "")
                                        : "Click a part to place it")
                             : "The body · written as its Placement feature"
            }
        }
    }

    // ── the readout beside the pointer ──
    Rectangle {
        id: tag
        objectName: "gizmoTag"
        visible: gz.on && (gz.active || gz.phase !== "")
        // beside the pointer, never under the pane at the stage's right or the view cube beside it
        readonly property real roomR: Math.min(gz.width, gz.vp.labelRight > 0 ? gz.vp.labelRight - 84 : gz.width) - 8
        x: Math.max(8, Math.min(gz.at.x + 16, roomR - width)); y: Math.max(bar.y + bar.height + 8, gz.at.y - height - 14)      // under the modes bar
        width: Math.min(440, col.implicitWidth + 18); height: col.implicitHeight + 12; radius: Theme.rXs
        color: Theme.alpha(Theme.plate2, 0.96); border.color: Theme.alpha(gz.phase === "refused" ? Theme.signal : Theme.datum, 0.55)
        Column {
            id: col
            x: 9; y: 6; spacing: 2
            Txt {
                objectName: "gizmoValue"
                kind: "fine"; tone: 1; mono: true; wrapMode: Text.NoWrap; color: gz.phase === "refused" ? Theme.signal : Theme.datum
                text: {
                    if (gz.axis === 4 && gz.joint) {
                        var ju = gz.joint.kind === "slide" ? " mm" : "°", jr = " (travel " + F.fmt(gz.jRange[0], 0) + " to " + F.fmt(gz.jRange[1], 0) + ju + ")"
                        if (gz.typedText && gz.active) return "Along " + (gz.joint.label || "the joint") + "  " + gz.typedText + ju + "   Enter sets it"
                        return "Along " + (gz.joint.label || "the joint") + "  " + (gz.amount >= 0 ? "+" : "−") + F.fmt(Math.abs(gz.amount), gz.joint.kind === "slide" ? 1 : 0) + ju + jr
                    }
                    var what = gz.mode === "move" ? "Move " + gz.axisName[gz.axis] : gz.mode === "rotate" ? "Turn about " + gz.axisName[gz.axis] : "Scale"
                    if (gz.typedText && gz.active) return what + "  " + gz.typedText + (gz.mode === "rotate" ? "°" : " " + gz.unit) + "   Enter sets it"
                    var v = gz.mode === "scale" ? "×" + F.fmt(gz.amount, 2) : (gz.amount >= 0 ? "+" : "−") + F.fmt(Math.abs(gz.amount), gz.mode === "move" ? 1 : 0) + (gz.mode === "rotate" ? "°" : " mm")
                    return gz.axis < 0 ? "" : what + "  " + v
                }
            }
            Txt {
                kind: "fine"; tone: 3; wrapMode: Text.NoWrap
                visible: gz.active && !gz.typedText
                text: "Shift snaps · type a number for an exact value"
            }
            Txt {
                objectName: "gizmoOutcome"
                kind: "fine"; tone: gz.phase === "refused" ? 1 : 2; width: Math.min(420, implicitWidth); wrapMode: Text.WordWrap
                visible: gz.phase !== ""
                color: gz.phase === "refused" ? Theme.signal : Theme.ink2
                text: gz.phase === "saving" ? "Writing it into the design…" : gz.said
            }
        }
    }
}
