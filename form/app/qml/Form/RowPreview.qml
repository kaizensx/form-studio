import QtQuick
import QtQuick.Controls
import "F.js" as F
import "Place.js" as Place

// A picture of what a row is, beside the pointer: people remember parts by shape, not by name. One per list. It
// appears after a short dwell (once one has shown, the next row's shows at once, like tooltips), follows the pointer
// at a fixed offset, flipped to stay inside, and swaps its picture between rows without appearing again. A static
// image (the design's thumbnail), never a live 3D view. Not for touch or keyboard focus. Reduced motion: no trailing.
//     RowPreview { id: prev }   …   onPositionChanged: prev.track(row.key, image, title, sub, mapToItem(prev.topLayer, e.x, e.y))
//                                    onExited: prev.leave(row.key)
// It lives on the window's top layer (Overlay.overlay, above every popover and menu), wherever it is declared: a
// list inside a menu (the conversations under the conversation's title) shows its picture over the menu, never
// under it. Its place is collision-aware: right of and below the pointer, flipped to the other side when that would
// leave the window, then kept 8 px inside every edge (left and top too), as Pop and Tip are.
Item {
    id: rp
    property string key: ""
    property string image: ""
    property string title: ""
    property string sub: ""
    property bool on: false
    property point at: Qt.point(0, 0)
    enabled: false
    width: 0; height: 0                  // it stays where it is declared (that is how it knows its window); the card
                                         // it shows stands on the window's top layer, `topLayer`
    readonly property Item topLayer: Overlay.overlay
    readonly property bool soft: !Theme.reduced && GraphicsInfo.api !== GraphicsInfo.Software
    opacity: on ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: rp.on ? Theme.pop : Theme.exit } }
    property real _seen: 0
    Timer { id: dwell; interval: 450; onTriggered: rp.on = true }
    Timer { id: gone; interval: 80; onTriggered: { rp.on = false; rp.key = ""; rp._seen = Date.now() } }
    function track(k, img, t, s, p) {
        gone.stop()
        at = p
        if (k === key) return
        key = k; image = img || ""; title = t || ""; sub = s || ""
        if (!img) { on = false; dwell.stop(); return }
        if (on || Date.now() - _seen < 600) { on = true; dwell.stop() } else dwell.restart()
    }
    function leave(k) { if (k === key) { dwell.stop(); gone.restart() } }
    function hide() { dwell.stop(); on = false; key = "" }
    // anything that covers or replaces the list takes the picture away with it: a pointer that never left the row
    // (a sheet opened over it, a mode or screen change) must not leave a picture standing on top
    Connections { target: Store
        function onSheetChanged() { rp.hide() }
        function onScreenChanged() { rp.hide() }
        function onModeChanged() { rp.hide() }
        function onOverviewChanged() { rp.hide() } }
    Item {
        id: pane; objectName: "rowPreviewPane"
        parent: rp.topLayer || rp
        z: 1000                          // over the popovers that share the layer
        enabled: false
        width: Theme.sheetS / 2; height: card.height
        readonly property real _pw: parent ? parent.width : 0
        readonly property real _ph: parent ? parent.height : 0
        x: Math.round(Place.along(rp.at.x, width, _pw, Theme.s5, 8))
        y: Math.round(Place.along(rp.at.y, height, _ph, Theme.s5, 8))
        Behavior on x { enabled: rp.soft && rp.opacity > 0.5; NumberAnimation { duration: 60; easing.type: Easing.OutCubic } }
        Behavior on y { enabled: rp.soft && rp.opacity > 0.5; NumberAnimation { duration: 60; easing.type: Easing.OutCubic } }
        opacity: rp.opacity
        visible: opacity > 0.01
        Glass {
            id: card
            source: Store.backdrop; width: parent.width; height: pic.height + meta.implicitHeight + 22; radius: Theme.rLg
            Rectangle { anchors.fill: parent; radius: card.radius; color: Theme.alpha(Theme.plate3, card.blurred ? 0.55 : 0.9) }
            Rectangle { id: pic; x: 8; y: 8; width: parent.width - 16; height: Math.round(width * 0.72); radius: Theme.rLg - 8; color: Theme.plate; clip: true
                Image { objectName: "rowPreviewImage"; anchors.fill: parent; source: rp.image; fillMode: Image.PreserveAspectFit; asynchronous: true; cache: true; smooth: true } }
            Column { id: meta; x: 12; y: pic.y + pic.height + 6; width: parent.width - 24; spacing: 1
                Txt { text: rp.title; width: parent.width; font.weight: Theme.wSemi; wrapMode: Text.NoWrap; elide: Text.ElideRight }
                Txt { visible: text !== ""; text: rp.sub; width: parent.width; mono: true; kind: "fine"; tone: 3; wrapMode: Text.NoWrap; elide: Text.ElideRight } }
        }
    }
}
