import QtQuick
import QtQuick3D
import FormNative

// A mechanism's path as a multiple exposure: the moving parts drawn again, faintly, at even steps of the cycle the
// engine solved (Results.r.poses), older poses fainter, so the swept space and the tight moment read in one still view.
// A pose whose smallest gap (the engine's clearance series, computed) comes within the tolerance is drawn amber, and
// signal where the parts touch; never guessed: a pose without a measured gap stays neutral. The strip's scrub keeps
// the solid pose. Shares the parts' geometry, so the cost is draw calls: 8 poses, 4 in software rendering.
// Turned on by "Show path" beside play in the legend strip (Results.strobe). It is static by nature, so reduced motion
// keeps it (it stands in for playback).
Repeater3D {
    id: ms
    property Item vp
    readonly property var r: Results.kind === "motion" ? Results.r : null
    readonly property bool on: !!vp && !!r && Results.strobe && !!vp.asm && !!r.poses && r.poses.length > 1
    readonly property int n: GraphicsInfo.api === GraphicsInfo.Software ? 4 : 8
    // the smallest gap measured at time t: the series' nearest sample
    function gapAt(t) {
        var s = r && r.clearance ? r.clearance.series || [] : [], best = null, bd = 1e9
        for (var i = 0; i < s.length; i++) { var d = Math.abs(s[i].t - t); if (d < bd && s[i].mm !== null && s[i].mm !== undefined) { bd = d; best = s[i].mm } }
        return best
    }
    readonly property var ghosts: {
        if (!on) return []
        var out = [], P = r.poses, T = r.times || [], tol = r.clearance ? r.clearance.tolerance_mm || 0 : 0
        var parts = vp.asm.parts || []
        // which parts move over the cycle: their place at the first and last pose differ
        var moving = parts.filter(function (x) {
            if (!x.placement) return false
            var a = vp._xf(x, "assembled", P[0]), b = vp._xf(x, "assembled", P[Math.floor((P.length - 1) / 2)]), c = vp._xf(x, "assembled", P[P.length - 1])
            return a.pos.minus(b.pos).length() > 0.01 || a.pos.minus(c.pos).length() > 0.01 || Math.abs(a.rot.scalar - b.rot.scalar) > 1e-4 || Math.abs(a.rot.scalar - c.rot.scalar) > 1e-4
        })
        for (var k = 0; k < n; k++) {
            var i = Math.round(k * (P.length - 1) / Math.max(1, n - 1))
            var g = gapAt(T[i] !== undefined ? T[i] : 0)
            var tint = g === null ? "" : g <= 0 ? "signal" : tol && g < tol ? "amber" : ""
            for (var m = 0; m < moving.length; m++) {
                var xf = vp._xf(moving[m], "assembled", P[i])
                out.push({ pid: moving[m].id, pos: xf.pos, rot: xf.rot, a: 0.1 + 0.22 * (k + 1) / n, tint: tint })
            }
        }
        return out
    }
    model: ghosts
    Node {
        id: gn
        required property var modelData
        position: modelData.pos
        rotation: modelData.rot
        Repeater3D {
            model: ms.vp && ms.vp.model ? (ms.vp._meshByPart[gn.modelData.pid] || []) : []
            Model {
                required property var modelData
                pickable: false; castsShadows: false; receivesShadows: false
                geometry: MeshGeometry { positions: modelData.positions; indices: modelData.indices }
                materials: PrincipledMaterial {
                    baseColor: gn.modelData.tint === "signal" ? Theme.signal : gn.modelData.tint === "amber" ? Theme.amber : Theme.clay
                    opacity: gn.modelData.tint ? Math.min(0.55, gn.modelData.a + 0.15) : gn.modelData.a
                    alphaMode: PrincipledMaterial.Blend; roughness: 0.9; depthDrawMode: Material.NeverDepthDraw
                    cullMode: Material.BackFaceCulling }
            }
        }
    }
}
