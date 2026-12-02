import QtQuick
import "F.js" as F

// Reading a reference: while a mesh is rebuilt as CAD, a band passes down through it as far as the engine has got,
// and the stage it is on is named beside it ("Finding planes, cylinders, cones, spheres and tori"). The band's place
// is the pipeline's own fraction (form/recon/pipeline.py, read back through Store.reconProgress): it moves only when
// the engine reports, never by a timer, and it never goes back. Reduced motion: no band; the stage and the share done.
//     ReferenceScan { anchors.fill: parent; vp: vp }
Item {
    id: rs
    property Item vp
    enabled: false
    readonly property var pr: Store.reconProgress
    readonly property bool on: !!pr && !!vp && Store.pid === Store._reconPid
    visible: on
    Accessible.role: Accessible.ProgressBar
    Accessible.name: on ? pr.text : ""
    // the reference's box on screen: the eight corners of what is shown, projected
    readonly property rect box: {
        if (!on || !vp._px) return Qt.rect(0, 0, 0, 0)
        var lo = vp.dimLo, hi = vp.dimHi, x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9
        for (var i = 0; i < 8; i++) {
            var q = vp._px(Qt.vector3d(i & 1 ? hi.x : lo.x, i & 2 ? hi.y : lo.y, i & 4 ? hi.z : lo.z))
            if (!q) continue
            x0 = Math.min(x0, q.x); y0 = Math.min(y0, q.y); x1 = Math.max(x1, q.x); y1 = Math.max(y1, q.y)
        }
        return x1 > x0 ? Qt.rect(x0, y0, x1 - x0, y1 - y0) : Qt.rect(0, 0, 0, 0)
    }
    readonly property real f: on ? Math.max(0, Math.min(1, Number(pr.fraction) || 0)) : 0
    property real shown: f
    Behavior on shown { enabled: !Theme.reduced; NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
    // what has been read: a faint wash over the box above the band
    Rectangle { visible: !Theme.reduced && rs.box.width > 0
        x: rs.box.x - 8; y: rs.box.y - 8; width: rs.box.width + 16; height: Math.max(0, (rs.box.height + 16) * rs.shown)
        color: Theme.alpha(Theme.datum, 0.05) }
    // the band
    Item { visible: !Theme.reduced && rs.box.width > 0
        x: rs.box.x - 8; width: rs.box.width + 16; height: Theme.s6
        y: rs.box.y - 8 + (rs.box.height + 16) * rs.shown - height
        Rectangle { anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0) }
                GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0.22) } } }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.datum } }
    // the stage, beside the box
    Rectangle {
        x: Math.max(rs.vp ? rs.vp.insetLeft + 8 : 8, Math.min(rs.width - (rs.vp ? rs.vp.insetRight : 0) - width - 12, rs.box.x + rs.box.width + 16)); y: Math.max(12, rs.box.y - 8 + (rs.box.height + 16) * rs.shown - height / 2)
        width: col.implicitWidth + 20; height: col.implicitHeight + 12; radius: Theme.rSm
        color: Theme.alpha(Theme.frame, Theme.dark ? 0.78 : 0.86); border.color: Theme.rule2
        Column { id: col; x: 10; y: 6; spacing: 2
            Txt { objectName: "reconStage"; text: rs.on ? rs.pr.text : ""; font.pixelSize: 12; wrapMode: Text.NoWrap }
            Txt { text: rs.on ? F.fmt(rs.f * 100, 0) + "% · as the engine reports it" : ""; mono: true; kind: "fine"; tone: 3; wrapMode: Text.NoWrap } }
    }
}
