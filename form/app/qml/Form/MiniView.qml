import QtQuick

// A live 3D card of one project: the real head geometry, turning slowly while hovered.
Item {
    id: mv
    property string projectId: ""
    property bool turning: false
    property bool cutout: false               // the part alone, no floor or backdrop (Home's designs, over its room)
    property bool fine: false                 // the workspace's rendering: shadow map, AO, full MSAA (Home's designs)
    property bool loaded: false
    property var bbox: null                   // the head's box, [[x, y, z], [x, y, z]] in mm, once loaded
    property bool failed: false
    onProjectIdChanged: load()
    Component.onCompleted: load()
    property var _view: null                  // the head's model once read; drawn as soon as the 3D view is built
    function load() {
        if (!projectId) return
        loaded = false; failed = false; _view = null
        var want = projectId
        Store.thumbView(projectId).then(function (v) {
            if (mv.projectId !== want) return
            v.companions = []
            mv.bbox = v.bbox || null
            mv._view = v; mv._show()
        }, function () { if (mv.projectId === want) mv.failed = true })
    }
    function _show() {
        var vp = vpLd.item
        if (!vp || !_view || loaded) return
        vp.setModel(_view); vp.setView("iso", false); vp.dist *= 0.82; loaded = true
    }
    // while the kernel answers: a band of light crosses the empty frame, then the part cross-fades in over it.
    // A design that cannot be read says so with a mark instead.
    Item { id: wait; anchors.fill: parent; clip: true
        opacity: mv.loaded ? 0 : 1; visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: Theme.cross; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Fade { id: band; visible: !mv.failed; width: parent.width * 0.6; height: parent.height * 2.2; y: -parent.height * 0.6; rotation: 18
            across: true; stops: 3
            c0: Theme.alpha(Theme.lineBase, 0); c1: Theme.alpha(Theme.lineBase, Theme.dark ? 0.045 : 0.06); p1: 0.5
            c2: Theme.alpha(Theme.lineBase, 0); p2: 1
            x: Theme.reduced ? parent.width * 0.2 : -width
            SequentialAnimation on x { running: wait.visible && !mv.failed && !Theme.reduced; loops: Animation.Infinite
                NumberAnimation { from: -band.width; to: wait.width; duration: 1300; easing.type: Easing.InOutSine }
                PauseAnimation { duration: 260 } } }
        Icon { anchors.centerIn: parent; name: "circle_alert"; size: 22; color: Theme.ink4; visible: mv.failed } }
    // a set of parts is always shown put together: never its print layout, never pulled apart. The 3D view is the
    // heavy part of a card: it is built on its own, a slice at a time (asynchronous), so a screen with a row of cards
    // (Home) is not held up by building them all in one step; the band of light stands in meanwhile
    Loader { id: vpLd; anchors.fill: parent; asynchronous: true; onLoaded: mv._show()
        sourceComponent: Component {
            Viewport { lite: true; interactive: false; asmMode: "assembled"; cutout: mv.cutout; fine: mv.fine; showDims: false; showCompanions: false; spin: mv.turning
                opacity: mv.loaded ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.cross; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } } } }
}
