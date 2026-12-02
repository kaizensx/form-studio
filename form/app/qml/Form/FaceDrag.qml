import QtQuick
import "F.js" as F

// Direct manipulation on the stage (wave N; form/dragface.py). Cmd-drag (Ctrl-drag on Windows and Linux) a face of the
// part, or drag the handle drawn on a selected round feature (a fillet, a hole's wall, a boss): the engine finds the
// parameter that moves that face (one rebuild per parameter, measured along the face's normal), then the pointer's
// travel along the normal on screen becomes the parameter's value. The part rebuilds in the kernel as it moves (the
// draft preview). Shift snaps: the value to whole steps, the face level with another flat face parallel to it.
// On release the value is committed as one revision. A value the design refuses (a constraint, a failed build) is
// not saved: the readout says why and the part snaps back. A drag over a draft that was already open adds to that
// draft instead (its other changes are not committed for you).
// Typed values: while the drag is under way, typing a number shows it beside the pointer, and Enter sets exactly that
// value (not rounded to a step; outside the parameter's range it is refused with the range) and ends the drag there.
// Every other press passes through to the viewport underneath (orbit, pick, measure, annotate).
Item {
    id: fd
    objectName: "faceDrag"
    required property var vp
    property bool active: false              // a drag is under way
    property bool asking: false              // waiting for the engine to say which parameter
    property var info: null                  // the engine's answer: { best, candidates, feature_label, text, snaps }
    property real travel: 0                  // mm along the face's normal
    property real value: NaN
    property real from: NaN
    property point down
    property point at
    property var dir: null                   // screen pixels per mm along the face's normal
    property bool ownDraft: true             // no draft was open when the drag began: release commits it
    property bool shift: false
    property string snapped: ""              // what the face snapped to ("" none)
    // after release: "" | "building" (the last value is built) | "saving" | "saved" | "refused" | "kept" (a draft)
    property string phase: ""
    property string said: ""                 // the outcome in words (the refusal's reason)
    readonly property var best: info && info.best ? info.best : null
    property real _typedWait: NaN            // a number typed and entered before the engine said which parameter
    property bool _typedDone: false          // ended by Enter: the mouse's release that follows changes nothing
    TypeIn { id: typeIn
        onEntered: function (v) { if (!fd.best) { fd._typedWait = v; return } fd.typed(v) }
        onCancelled: if (fd.active) { fd.active = false; typeIn.stop(); if (fd.best && !isNaN(fd.value)) { fd.value = fd.from; Store.setParam(fd.best.key, fd.from, true) } fd.finish() } }
    readonly property alias typedText: typeIn.text
    // Enter on a typed number: exactly that value, or the range it must be in
    function typed(v) {
        var b = best
        typeIn.stop()
        if (v < b.min - 1e-9 || v > b.max + 1e-9) {
            active = false; _typedDone = true
            if (!isNaN(value) && value !== from) Store.setParam(b.key, from, true)
            value = v; phase = "refused"
            said = b.label + " is between " + F.fmt(b.min, 2) + " and " + F.fmt(b.max, 2) + (b.unit ? " " + b.unit : "") + ": " + F.fmt(v, 2) + " is not kept."
            hide.interval = 6000; hide.restart()
            return
        }
        value = v
        Store.setParam(b.key, v)
        active = false; _typedDone = true
        finish()
    }

    function valueFor(mm) {                  // dragface.value_for: travel → value, on its step, in its range
        var b = best
        var v = b.value + mm / b.rate
        var st = b.step || 0
        if (shift) st = Math.max(st, b.unit === "mm" || !b.unit ? 1 : (st || 1) * 5)      // Shift: whole steps
        if (st) v = Math.round(v / st) * st
        return Math.min(b.max, Math.max(b.min, v))
    }
    function impact() {                      // the draft's computed volume change, when the preview has it
        var pv = Store.preview
        if (!pv || !pv.impact || !pv.impact.metrics) return ""
        var m = pv.impact.metrics.filter(function (x) { return x.key === "volume" })[0]
        if (!m) return ""
        var d = m.to - m.from
        return "Volume " + F.fmt(m.to, 1) + " cm³ (" + (d >= 0 ? "+" : "−") + F.fmt(Math.abs(d), 2) + ")"
    }

    // a drag starts at a surface point: from a Cmd-press on the part, or a press on a handle
    function begin(h, x, y) {
        down = Qt.point(x, y); at = down
        travel = 0; info = null; value = NaN; from = NaN; active = true; asking = true; snapped = ""; phase = ""; said = ""
        _typedWait = NaN; _typedDone = false; typeIn.start()
        hide.stop(); settle.stop()
        ownDraft = !Store.hasDraft
        // which way the face's normal points on screen, in pixels per millimetre
        var s = Qt.vector3d(h.shown[0], h.shown[1], h.shown[2]).plus(vp.shift)
        // the normal as drawn: a part of an assembly is turned by its placement (h.normal stays in the part's own frame,
        // which is what the engine measures in)
        var ns = h.normalShown || h.normal
        var n = Qt.vector3d(ns[0], ns[1], ns[2])
        var a = vp._px(s), b = vp._px(s.plus(n.times(10)))
        var dx = a && b ? (b.x - a.x) / 10 : 0, dy = a && b ? (b.y - a.y) / 10 : 0
        // a face seen square-on: pull up to push it out
        dir = Math.hypot(dx, dy) > 0.15 / Math.max(1e-6, vp.mmPerPx) ? Qt.point(dx, dy) : Qt.point(0, -1 / Math.max(1e-6, vp.mmPerPx))
        // from the open draft's values, so a second drag carries on from where the first left the parameter
        Store.ppost("/drag_face", { at: h.at, normal: h.normal, values: Store.draftValues || ({}) }).then(function (r) {
            fd.asking = false
            fd.info = r
            if (r.best) { fd.from = r.best.value; fd.apply() }
            if (r.best && !isNaN(fd._typedWait)) { var tv = fd._typedWait; fd._typedWait = NaN; fd.typed(tv); return }
            if (!fd.active) fd.finish()
        }, function (err) { fd.asking = false; fd.info = { text: err && err.message ? err.message : "This face could not be traced to a parameter." } })
    }
    function move(x, y, mods) {
        at = Qt.point(x, y)
        if (typeIn.typing) return                // a typed number holds the value; the pointer only carries the readout
        shift = !!(mods & Qt.ShiftModifier)
        var d = dir, mx = x - down.x, my = y - down.y
        var t = (mx * d.x + my * d.y) / (d.x * d.x + d.y * d.y)
        snapped = ""
        // Shift: level with another flat face parallel to this one, when the pointer is within 8 px of it
        if (shift && info && info.snaps) {
            var pxmm = Math.hypot(d.x, d.y), near = null
            for (var i = 0; i < info.snaps.length; i++) {
                var sn = info.snaps[i]
                if (Math.abs(sn.travel_mm - t) * pxmm <= 8 && (!near || Math.abs(sn.travel_mm - t) < Math.abs(near.travel_mm - t))) near = sn
            }
            if (near) { t = near.travel_mm; snapped = "level with " + near.label }
        }
        travel = t
        apply()
    }
    function apply() {
        if (!best) return
        var v = valueFor(travel)
        if (v === value) return
        value = v
        Store.setParam(best.key, v)
    }
    // released: wait for the last value's build, then keep it as one revision or say why not and put it back
    function finish() {
        if (asking) return                              // begin() calls this again with the engine's answer
        if (!best || isNaN(value) || Math.abs(value - from) < 1e-9) { phase = ""; hide.restart(); return }
        phase = "building"; settle.n = 0; settle.restart()
    }
    function _settled() {
        var key = best.key, dv = Store.draftValues || ({})
        if (Store._pvBusy || Store._pvAgain || Store._previewTimer.running) return false
        if (Store.draftError) return true
        return !!Store.preview && (dv[key] === undefined || Math.abs(dv[key] - value) < 1e-9)
    }
    Timer { id: settle; interval: 60; repeat: true; property int n: 0
        onTriggered: {
            n++
            if (!fd._settled() && n < 1500) return
            stop()
            var key = fd.best.key, e = Store.draftError
            if (e || n >= 1500) {
                fd.phase = "refused"
                fd.said = e ? (e.message || "The design refused this value.") + (e.hint ? " " + e.hint : "") : "The kernel did not finish building it."
                if (fd.ownDraft) Store.discard(); else Store.setParam(key, fd.from, true)     // snap back
                // (the readout keeps the value that was tried, in the signal colour, with the reason under it)
                hide.interval = 6000; hide.restart()
                return
            }
            if (!fd.ownDraft) { fd.phase = "kept"; fd.said = "Added to the open draft: commit or discard it with its other changes."; hide.interval = 3600; hide.restart(); return }
            fd.phase = "saving"
            Store.draftNote = "Dragged " + fd.best.label + " from " + F.fmt(fd.from, 2) + " to " + F.fmt(fd.value, 2) + (fd.best.unit ? " " + fd.best.unit : "")
            Store.draftOrigin = "user"
            var head = Store.project ? Store.project.head : 0
            Store.commit()
            saved.head = head; saved.n = 0; saved.restart()
        } }
    Timer { id: saved; interval: 80; repeat: true; property int head: 0; property int n: 0
        onTriggered: {
            n++
            if (Store.project && Store.project.head > head && !Store.hasDraft) { stop(); fd.phase = "saved"; fd.said = "Saved as " + F.pad(Store.project.head); hide.interval = 2600; hide.restart() }
            else if (Store.draftError || n > 400) { stop(); fd.phase = "refused"; fd.said = Store.draftError ? Store.draftError.message : "It could not be saved."
                if (fd.ownDraft) Store.discard(); hide.interval = 6000; hide.restart() }
        } }
    Timer { id: hide; interval: 2600; onTriggered: if (!fd.active) { fd.info = null; fd.phase = ""; fd.said = "" } }

    MouseArea {
        id: area
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onPressed: function (e) {
            var cmd = !!(e.modifiers & Qt.ControlModifier)
            if (!cmd || !fd.vp.interactive || fd.vp.measuring || fd.vp.selecting || fd.vp.mapShown || !Store.pid || fd.busy) { e.accepted = false; return }
            var h = fd.vp.hitAt(e.x, e.y)
            if (!h) { e.accepted = false; return }
            fd.begin(h, e.x, e.y)
        }
        onPositionChanged: function (e) { if (fd.active) fd.move(e.x, e.y, e.modifiers) }
        onReleased: fd.release()
        onCanceled: fd.release()
    }
    readonly property bool busy: phase === "building" || phase === "saving"
    // the mouse let go: a number being typed keeps the drag open until Enter (or Esc); else the value is kept
    function release() {
        if (_typedDone) { _typedDone = false; return }
        if (typeIn.typing && active) return
        active = false; typeIn.stop(); finish()
    }

    // ── handles: a round feature that is selected (a fillet, a hole's wall, a boss) shows where to drag it ──
    property var handles: []
    property string _hkey: ""
    // on a part of an assembly too: the feature's part is found from what is drawn, and its handle rides with the part
    // (where it is assembled, exploded or swung by a joint)
    readonly property string handlePart: vp.asm && Store.feature ? vp.partOfFeature(Store.feature) : ""
    readonly property string handleKey: Store.feature && Store.project && (!vp.asm || handlePart !== "") && !vp.mapShown && !vp.sketching && !Store.compare && vp.interactive && !vp.lite
                                        ? Store.pid + "|" + Store.project.head + "|" + Store.feature + "|" + handlePart + "|" + JSON.stringify(Store.draftValues || {}) : ""
    onHandleKeyChanged: handleFetch.restart()
    Timer { id: handleFetch; interval: 220
        onTriggered: {
            // never while a drag is under way: a new list would make the handle being held anew and drop its press
            if (fd.active || fd.busy) { restart(); return }
            var k = fd.handleKey
            if (!k) { fd.handles = []; fd._hkey = ""; return }
            if (k === fd._hkey) return
            fd._hkey = k
            Store.ppost("/drag_handles", { feature: Store.feature, values: Store.draftValues || ({}) }).then(function (r) {
                if (fd._hkey !== k || fd.active) return
                // of the points round the face, the one that turns about 55° from the eye: on the side you see, and
                // with room on screen to drag along its normal
                var ra = fd.vp.az * Math.PI / 180, re = fd.vp.el * Math.PI / 180
                var eye = [Math.sin(ra) * Math.cos(re), -Math.cos(ra) * Math.cos(re), Math.sin(re)]
                var pts = (r.handles || []).filter(function (h) { return h.face !== "plane" }), bestH = null, bs = 9
                var pt = fd.handlePart
                pts = pts.map(function (h) { return fd.placed(h, pt) })
                pts.forEach(function (h) { var c = h.normalShown[0] * eye[0] + h.normalShown[1] * eye[1] + h.normalShown[2] * eye[2]
                    var sc = c < 0.12 ? 5 + Math.abs(c) : Math.abs(c - 0.57); if (sc < bs) { bs = sc; bestH = h } })
                fd.handles = bestH ? [bestH] : []
            }, function () { if (fd._hkey === k) fd.handles = [] })
        } }
    // a handle where it is drawn: on a part of an assembly, moved and turned by the part's placement now
    function placed(h, part) {
        if (!part) return { at: h.at, shown: h.at, normal: h.normal, normalShown: h.normal, face: h.face, part: "" }
        var x = vp.partXf(vp.partById(part)), a = Qt.vector3d(h.at[0], h.at[1], h.at[2]), n = Qt.vector3d(h.normal[0], h.normal[1], h.normal[2])
        var s = x.rot.times(a).plus(x.pos), m = x.rot.times(n)
        return { at: h.at, shown: [s.x, s.y, s.z], normal: h.normal, normalShown: [m.x, m.y, m.z], face: h.face, part: part }
    }
    Repeater {
        model: fd.handles
        Item {
            id: hd
            objectName: "dragHandle"
            required property var modelData
            // re-placed as the part moves (a joint, the explode): the handle stays on its face
            readonly property var h: { var _d = [fd.vp.pose, fd.vp.explode, fd.vp.asmMode]; return fd.placed(modelData, modelData.part || "") }
            // where it is on screen, and which way the normal points there (follows the camera)
            readonly property var px: { var _d = [fd.vp.dist, fd.vp.az, fd.vp.el, fd.vp.target, fd.vp.shift, fd.vp.fitK, fd.vp.width, fd.vp.height, fd.vp.shownLeft, fd.vp.shownTop, h]
                return fd.vp.designPx(Qt.vector3d(h.shown[0], h.shown[1], h.shown[2])) }
            readonly property var tip: { var _d = px, s = h.shown, n = h.normalShown
                return fd.vp.designPx(Qt.vector3d(s[0] + n[0] * 8, s[1] + n[1] * 8, s[2] + n[2] * 8)) }
            readonly property real ang: px && tip ? Math.atan2(tip.y - px.y, tip.x - px.x) * 180 / Math.PI : -90
            // it stays while it is dragged (its press holds the pointer) and only fades
            visible: !!px
            opacity: fd.active || fd.busy ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            x: px ? px.x - 14 : 0; y: px ? px.y - 14 : 0; width: 28; height: 28
            // a ring with an arrow along the face's normal: drag along it
            Rectangle { anchors.centerIn: parent; width: hm.containsMouse || hm.pressed ? 16 : 13; height: width; radius: width / 2
                color: Theme.alpha(Theme.plate2, 0.92); border.width: 2; border.color: Theme.datum
                Behavior on width { NumberAnimation { duration: Theme.fast } } }
            Item { anchors.centerIn: parent; width: 28; height: 2; rotation: hd.ang
                Rectangle { x: 18; y: -1; width: 8; height: 2; radius: 1; color: Theme.datum }
                Rectangle { x: 23; y: -3; width: 2; height: 6; radius: 1; color: Theme.datum; rotation: 0 } }
            MouseArea { id: hm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.SizeAllCursor; preventStealing: true
                onPressed: function (e) { var p = mapToItem(fd, e.x, e.y); fd.begin(hd.h, p.x, p.y) }
                onPositionChanged: function (e) { if (fd.active) { var p = mapToItem(fd, e.x, e.y); fd.move(p.x, p.y, e.modifiers) } }
                onReleased: fd.release()
                onCanceled: fd.release() }
            Tip { show: hm.containsMouse && !hm.pressed; text: "Drag to change it. Shift snaps to whole steps and to other faces. Released, it is saved as one revision." }
        }
    }

    // the readout beside the pointer: what is changing, from what to what, and what it does
    Rectangle {
        id: tag
        objectName: "faceDragTag"
        visible: fd.active || !!fd.info || fd.phase !== ""
        // beside the pointer, never under the pane at the stage's right or the view cube beside it
        readonly property real roomR: Math.min(fd.width, fd.vp.labelRight > 0 ? fd.vp.labelRight - 84 : fd.width) - 8
        x: Math.max(8, Math.min(fd.at.x + 16, roomR - width)); y: Math.max(8, fd.at.y - height - 14)
        width: Math.min(420, col.implicitWidth + 18); height: col.implicitHeight + 12; radius: Theme.rXs
        color: Theme.alpha(Theme.plate2, 0.96); border.color: Theme.alpha(fd.phase === "refused" ? Theme.signal : Theme.datum, 0.55)
        Column {
            id: col
            x: 9; y: 6; spacing: 2
            Txt {
                objectName: "faceDragLabel"
                kind: "fine"; tone: 1; mono: !!fd.best; wrapMode: Text.NoWrap; color: fd.phase === "refused" ? Theme.signal : Theme.datum
                text: fd.asking ? "Finding what drives this face…" + (fd.typedText ? "  " + fd.typedText + " ⏎" : "")
                    : fd.best && fd.typedText && fd.active ? fd.best.label + "  " + F.fmt(fd.from, 2) + " → " + fd.typedText + " " + (fd.best.unit || "") + "   Enter sets it"
                    : fd.best ? fd.best.label + "  " + F.fmt(fd.from, 2) + " → " + F.fmt(isNaN(fd.value) ? fd.from : fd.value, 2) + " " + (fd.best.unit || "")
                    : fd.info && fd.info.text ? fd.info.text : ""
            }
            Txt {
                kind: "fine"; tone: 3; wrapMode: Text.NoWrap
                visible: !!fd.best && fd.phase === ""
                text: fd.best ? (fd.snapped ? "Shift: " + fd.snapped : (fd.info.feature_label || "") + " · " + F.fmt(Math.abs(fd.best.rate), 2) + " mm per " + (fd.best.unit || "unit"))
                                + (fd.impact() ? " · " + fd.impact() : "") + (fd.active && !fd.typedText ? " · type a number for an exact value" : "") : ""
            }
            Txt {
                objectName: "faceDragOutcome"
                kind: "fine"; tone: fd.phase === "refused" ? 1 : 2; width: Math.min(400, implicitWidth); wrapMode: Text.WordWrap
                visible: fd.phase !== ""
                color: fd.phase === "refused" ? Theme.signal : Theme.ink2
                text: fd.phase === "building" ? "Building it in the kernel…" : fd.phase === "saving" ? "Saving…" : fd.said
            }
        }
    }
}
