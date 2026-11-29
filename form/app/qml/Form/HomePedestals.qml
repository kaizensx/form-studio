import QtQuick
import QtQuick.Shapes
import "F.js" as F

// Home's designs, under the composer: each family's face stands on its own pedestal of cool light, in a shallow arc
// that opens upward around the composer (the middle ones nearest and largest, the outer ones a little higher, smaller
// and dimmer). A part is always shown assembled, never in its print layout or pulled apart (MiniView). With more
// designs than fit, arrows at the ends of the arc page through them; "All N designs" opens the whole shelf.
Item {
    id: ps
    objectName: "homePedestals"
    property var families: []                 // Home.families: { root, face, members, count }
    property var host: null                   // Home: its card menu and the shelf
    property int total: 0                     // every design (for "All N designs")
    property int page: 0
    readonly property int per: Math.max(3, Math.min(6, Math.floor((width - 2 * 56) / 168)))
    readonly property int pages: Math.max(1, Math.ceil(families.length / per))
    readonly property var shown: families.slice(page * per, page * per + per)
    readonly property real slot: Math.floor((width - 2 * 56) / per)
    readonly property real arc: 44                // how much higher the outer pedestals stand than the middle ones
    readonly property real partH: Math.round(Math.min(150, slot * 0.82))
    onFamiliesChanged: if (page > pages - 1) page = Math.max(0, pages - 1)
    implicitHeight: arc + partH + 22 + 46 + 40
    function go(d) { var p = Math.max(0, Math.min(pages - 1, page + d)); if (p !== page) { page = p; fadeIn.restart() } }
    Keys.onLeftPressed: go(-1)
    Keys.onRightPressed: go(1)

    Item {
        id: row; x: 56; width: parent.width - 112; height: ps.arc + ps.partH + 22 + 46
        opacity: 1
        NumberAnimation { id: fadeIn; target: row; property: "opacity"; from: 0.2; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }
        Repeater {
            model: ps.shown
            Item {
                id: pd
                required property var modelData
                required property int index
                readonly property var p: modelData.face
                readonly property int k: ps.shown.length
                readonly property real t: k > 1 ? (index - (k - 1) / 2) / ((k - 1) / 2) : 0      // -1 … 1 across the arc
                readonly property bool hot: pm.containsMouse
                objectName: "homePedestal"
                property string title: p ? p.name : ""
                width: ps.slot; height: row.height - ps.arc
                x: Math.round((row.width - k * ps.slot) / 2 + index * ps.slot)
                y: Math.round(ps.arc * (1 - t * t))        // the middle sits lowest, the ends rise
                scale: 1 - 0.14 * t * t
                opacity: 1 - 0.22 * t * t
                transformOrigin: Item.Bottom
                // the pool of light it stands in, and the thin ring of the pedestal's edge
                Shape {
                    id: pool; width: ps.slot * 0.92; height: 44; anchors.horizontalCenter: parent.horizontalCenter; y: ps.partH - 48
                    opacity: pd.hot ? 1 : 0.78; Behavior on opacity { NumberAnimation { duration: Theme.base } }
                    ShapePath {
                        strokeWidth: -1
                        fillGradient: RadialGradient {
                            centerX: pool.width / 2; centerY: pool.height / 2; focalX: centerX; focalY: centerY
                            centerRadius: pool.width / 2
                            GradientStop { position: 0; color: Theme.alpha(Theme.datum, Theme.dark ? 0.42 : 0.3) }
                            GradientStop { position: 0.45; color: Theme.alpha(Theme.datum, Theme.dark ? 0.14 : 0.1) }
                            GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0) } }
                        startX: 0; startY: pool.height / 2
                        PathArc { x: pool.width; y: pool.height / 2; radiusX: pool.width / 2; radiusY: pool.height / 2 }
                        PathArc { x: 0; y: pool.height / 2; radiusX: pool.width / 2; radiusY: pool.height / 2 } }
                    ShapePath {
                        fillColor: "transparent"; strokeWidth: 1
                        strokeColor: Theme.alpha(Theme.datum, pd.hot ? 0.8 : 0.45)
                        startX: pool.width * 0.2; startY: pool.height / 2
                        PathArc { x: pool.width * 0.8; y: pool.height / 2; radiusX: pool.width * 0.3; radiusY: 9 }
                        PathArc { x: pool.width * 0.2; y: pool.height / 2; radiusX: pool.width * 0.3; radiusY: 9 } } }
                MiniView {
                    id: mv; width: ps.partH * 1.12; height: ps.partH; anchors.horizontalCenter: parent.horizontalCenter
                    projectId: pd.p ? pd.p.id : ""; turning: pd.hot; cutout: true
                    transform: Translate { y: pd.hot ? -Theme.shift(5) : 0; Behavior on y { Glide { duration: Theme.base } } } }
                Column {
                    y: ps.partH + 22; width: parent.width - 12; x: 6; spacing: 4
                    Row { anchors.horizontalCenter: parent.horizontalCenter; spacing: 6; width: Math.min(implicitWidth, parent.width)
                        Txt { id: nm; text: pd.title; font.pixelSize: 13; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            width: Math.min(implicitWidth, pd.width - 12 - (fam.visible ? fam.width + 6 : 0)); color: pd.hot ? Theme.ink : Theme.ink2 }
                        Rectangle { id: fam; visible: pd.modelData.count > 1; anchors.verticalCenter: nm.verticalCenter; height: 16; radius: 8
                            width: famT.implicitWidth + 10; color: Theme.glass2
                            Txt { id: famT; anchors.centerIn: parent; mono: true; font.pixelSize: 10; tone: 2; text: "+" + (pd.modelData.count - 1) } } }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.NoWrap
                        text: pd.p ? F.pad(pd.p.head) + " · " + (pd.p.approved_rev === pd.p.head ? "released" : F.ago(pd.p.updated)) : ""
                        color: pd.p && pd.p.approved_rev === pd.p.head ? Theme.pass : Theme.ink3 } }
                MouseArea {
                    id: pm; anchors.fill: parent; anchors.bottomMargin: 6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (e) {
                        if (e.button === Qt.RightButton) { if (ps.host) ps.host.openMenu(pd.p, pd, e.x, e.y) }
                        else Store.open(pd.p.id) } }
                Tip { show: pm.containsMouse && !pm.pressed; text: pd.p ? "Open " + pd.p.name + (pd.modelData.count > 1 ? " · " + F.plural(pd.modelData.count, "design") + " in its family" : "") : "" }
            }
        }
    }
    // paging: an arrow at each end of the arc, only when there is somewhere to go
    component Arrow: Item {
        id: ar
        property int dir: 1
        readonly property bool can: dir < 0 ? ps.page > 0 : ps.page < ps.pages - 1
        objectName: dir < 0 ? "homePedPrev" : "homePedNext"
        visible: ps.pages > 1
        width: 40; height: 40; y: ps.arc + ps.partH * 0.45 - 20
        opacity: can ? 1 : 0.35; Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Glass { anchors.fill: parent; radius: 20; flat: true }
        Rectangle { anchors.fill: parent; radius: 20; color: am.pressed ? Theme.washPress : am.containsMouse && ar.can ? Theme.washHover : "transparent" }
        Icon { anchors.centerIn: parent; name: ar.dir < 0 ? "chevron_left" : "chevron_right"; size: 16; color: ar.can ? Theme.ink : Theme.ink3 }
        MouseArea { id: am; anchors.fill: parent; hoverEnabled: true; cursorShape: ar.can ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: ps.go(ar.dir) }
        Tip { show: am.containsMouse; text: ar.can ? (ar.dir < 0 ? "Newer designs" : "Older designs") : (ar.dir < 0 ? "These are the newest" : "These are the oldest") }
    }
    Arrow { dir: -1; x: 4 }
    Arrow { dir: 1; x: ps.width - width - 4 }
    // where you are among the pages, and the whole shelf
    Row {
        anchors.horizontalCenter: parent.horizontalCenter; y: row.y + row.height + 6; spacing: 14; height: 28
        Row { visible: ps.pages > 1; spacing: 6; anchors.verticalCenter: parent.verticalCenter
            Repeater { model: ps.pages
                Rectangle { required property int index; width: index === ps.page ? 16 : 6; height: 6; radius: 3
                    color: index === ps.page ? Theme.datum : Theme.ink4; Behavior on width { NumberAnimation { duration: Theme.base } }
                    MouseArea { anchors.fill: parent; anchors.margins: -5; onClicked: ps.go(index - ps.page) } } } }
        Btn { objectName: "homeAllDesigns"; kind: "quiet"; small: true; icon: "layout_grid"; anchors.verticalCenter: parent.verticalCenter
            text: "All " + F.plural(ps.total, "design"); tip: "Every design, with filters, sorting and families"
            onClicked: if (ps.host) ps.host.shelf = true }
    }
}
