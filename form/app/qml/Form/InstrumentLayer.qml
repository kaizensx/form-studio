import QtQuick
import "F.js" as F

// The viewport's instrument layer, over the 3D view and taking no input:
//   pick marks      where each pick that gives geometry landed (Measure points, annotate picks, a face or solid
//                   picked in Select), at most three alive; the snap word arrives when the engine has snapped
//   the cursor      in Measure, Section and a sketch: hairlines, a ruler in mm and the point under the pointer
// The hit under the pointer is read at most every 40 ms, only while the pointer moves (no loop at rest).
Item {
    id: il
    property Item vp
    // (enabled: only the selection path takes clicks; the marks and the cursor are disabled items)
    readonly property bool cursorOn: !!vp && vp.instrumentOn

    // ── pick marks ──
    property var marks: []                   // [{ id, x, y, at, snap }]
    property int _mid: 0
    function mark(x, y, at, snap) {
        if (!Feel.markPicks) return
        var m = marks.slice(-2)              // the oldest goes when a fourth arrives
        m.push({ id: ++_mid, x: x, y: y, at: at, snap: snap || "" })
        marks = m
        Feel.play("tick")
    }
    function drop(id) { marks = marks.filter(function (m) { return m.id !== id }) }
    function snapWord(k) {
        k = String(k).toLowerCase()
        if (k.indexOf("mid") >= 0) return "MIDPOINT"
        if (k.indexOf("vertex") >= 0 || k.indexOf("corner") >= 0) return "VERTEX"
        if (k.indexOf("cent") >= 0) return "CENTRE"
        return ({ vertex: "VERTEX", corner: "VERTEX", midpoint: "MIDPOINT", mid: "MIDPOINT", center: "CENTRE", centre: "CENTRE",
                  surface: "ON FACE", face: "ON FACE", edge: "EDGE", point: "POINT", origin: "ORIGIN", grid: "GRID" })[String(k).toLowerCase()] || String(k).toUpperCase()
    }
    Connections {
        target: il.vp
        function onPickLanded(x, y, hit) {
            if (!hit) return
            il.mark(x, y, hit.at, Store.measuring ? "" : Store.selecting ? String(Store.selMode).toUpperCase() : "ON FACE")
            if (!Store.measuring) il.lastHit = { part: hit.part || "", feature: hit.feature || "", kind: Store.selecting ? Store.selMode : "face" }
        }
    }
    // Measure: the engine snaps the point (Store.measureClick); the newest mark takes its snap and moves to it
    Connections {
        target: Store
        function onMeasureFromChanged() {
            var f = Store.measureFrom
            if (f && f.snap) il._snapNewest(f.snap, f.shown, f.at)
        }
        function onMeasuresChanged() {
            var m = Store.measures.length ? Store.measures[Store.measures.length - 1] : null
            if (!m || m.kind !== "distance" || !m.context) return
            var w = String(m.context).split(" · ")[0].split(" to ")
            if (w.length === 2) il._snapNewest(w[1], null, m.b)
        }
    }
    function _snapNewest(kind, shown, at) {
        if (!marks.length) return
        var m = marks.slice(), last = Object.assign({}, m[m.length - 1])
        last.snap = snapWord(kind)
        if (at) last.at = at
        if (shown && vp && vp.designPx) { var p = vp.designPx(Qt.vector3d(shown[0], shown[1], shown[2])); if (p) { last.x = p.x; last.y = p.y } }
        m[m.length - 1] = last; marks = m
    }
    Repeater {
        model: il.marks
        PickMark {
            required property var modelData
            x: modelData.x; y: modelData.y; at: modelData.at; snap: modelData.snap
            onFinished: il.drop(modelData.id)
        }
    }

    // ── the selection path: what is picked, inside what (PickPath.qml) ──
    property var lastHit: null
    readonly property var path: {
        var p = Store.project, out = []
        if (!p || !vp || Store.measuring) return out
        var sel = Store.selection && Store.selection.items && Store.selection.items.length ? Store.selection.items[0] : null
        var partId = Store.parts.length ? Store.parts[0] : sel ? sel.part || "" : lastHit && Store.feature && lastHit.feature === Store.feature ? lastHit.part : ""
        var f = Store.feature ? Store.featureById(Store.feature) : sel && sel.feature ? Store.featureById(sel.feature) : null
        if (!partId && !f && !sel) return out
        out.push({ key: "design:" + p.id, kind: "design", text: p.name, act: function () { Store.select(""); if (Store.selecting) Store.selAdd([], false) } })
        var b = partId ? Store.bodyById(partId) : null
        if (partId) out.push({ key: "part:" + partId, kind: "part", text: b && b.label ? b.label : partId, act: function () { Store.pickParts([partId]) } })
        if (f) out.push({ key: "feature:" + f.id, kind: "feature", text: f.label || f.id, act: function () { Store.select(f.id) } })
        if (sel) out.push({ key: "sel:" + (sel.kind || "face") + ":" + (sel.index !== undefined ? sel.index : (Store.selection.items.length)), kind: sel.kind || "face",
                            text: (sel.kind === "edge" ? "Edge" : sel.kind === "point" ? "Point" : sel.kind === "region" ? "Region" : "Face") + (sel.index !== undefined ? " " + sel.index : "")
                                  + (Store.selection.items.length > 1 ? " +" + (Store.selection.items.length - 1) : ""), act: null })
        return out
    }
    Binding { target: il.vp; property: "pickPath"; value: il.path; when: !!il.vp }
    PickPath {
        levels: il.path
        maxW: il.vp ? Math.max(200, il.width - il.vp.insetLeft - il.vp.insetRight - 40) : 600
        x: il.vp ? Math.round(il.vp.insetLeft + (il.width - il.vp.insetLeft - il.vp.insetRight - width) / 2) : 0
        y: il.vp ? Math.round(il.height - il.vp.insetBottom - height - 6) : 0
        enabled: true
    }

    // ── a reference being read: the band follows the engine's progress (ReferenceScan.qml) ──
    ReferenceScan { anchors.fill: parent; vp: il.vp }

    // ── the instrument cursor ──
    property var hover: null                 // the hit under the pointer (Measure, Section)
    // millimetres per pixel at the depth of what is under the pointer: two rays a few pixels either side of it meet
    // the plane through the hit that faces the camera, and their distance apart is measured there. A sketch is seen
    // straight on (no perspective), and off the part the camera's own scale at its target is used.
    readonly property real depthMmPerPx: {
        if (!vp) return 0.1
        var h = hover
        if (!h || vp.sketching || !vp.rayPlane) return vp.mmPerPx
        var a = vp.az * Math.PI / 180, e = vp.el * Math.PI / 180
        var n = Qt.vector3d(Math.sin(a) * Math.cos(e), -Math.cos(a) * Math.cos(e), Math.sin(e))
        var o = Qt.vector3d(h.shown[0], h.shown[1], h.shown[2])
        var p1 = vp.rayPlane(h.x - 10, h.y, o, n), p2 = vp.rayPlane(h.x + 10, h.y, o, n)
        if (!p1 || !p2) return vp.mmPerPx
        var d = p2.minus(p1).length() / 20
        return d > 1e-6 && isFinite(d) ? d : vp.mmPerPx
    }
    Timer { id: read; interval: 40; onTriggered: il.hover = il.vp && !il.vp.sketching ? il.vp.hitAt(il.vp.pointer.x, il.vp.pointer.y) : null }
    Connections { target: il.vp; enabled: il.cursorOn; function onPointerChanged() { if (!read.running) read.start() } }
    InstrumentCursor {
        id: cur
        objectName: "instrumentCursor"
        anchors.fill: parent
        visible: il.cursorOn
        at: il.vp ? il.vp.pointer : Qt.point(0, 0)
        mmPerPx: il.depthMmPerPx
        l: il.vp ? il.vp.insetLeft : 0; t: il.vp ? il.vp.insetTop : 0
        r: il.vp ? width - il.vp.insetRight : width; b: il.vp ? height - il.vp.insetBottom : height
        readout: !il.vp ? "" : il.vp.sketching ? il.vp.pointerRead
               : il.hover ? "X " + F.fmt(il.hover.at[0], 2) + "  Y " + F.fmt(il.hover.at[1], 2) + "  Z " + F.fmt(il.hover.at[2], 2) + " mm" : ""
        snap: !il.vp ? "" : il.vp.sketching ? il.vp.pointerSnap : il.hover ? "ON FACE" : "OFF THE PART"
    }
}
