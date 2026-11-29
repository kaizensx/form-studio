import QtQuick
import "F.js" as F

// Home's designs, under the composer: one row of parts drawn exactly as the workspace draws a part (the same
// Viewport with its lights, its clay, its edges and its shadows, always assembled: MiniView), standing in the
// workspace's own room, which Home draws behind the whole screen (Home.qml, `room`). Nothing of its own is lit here:
// no floor, no pools, no reflections. With more designs than fit, arrows at the ends page through them; "All N
// designs" opens the whole shelf.
Item {
    id: ps
    objectName: "homePedestals"
    property var families: []                 // Home.families: { root, face, members, count }
    property var host: null                   // Home: its card menu and the shelf
    property int total: 0                     // every design (for "All N designs")
    property int page: 0
    readonly property real inner: width - 2 * 60
    readonly property int per: Math.max(3, Math.min(5, Math.floor(inner / 190)))
    readonly property int pages: Math.max(1, Math.ceil(families.length / per))
    readonly property var shown: families.slice(page * per, page * per + per)
    readonly property real slot: Math.floor(inner / per)
    readonly property real partH: Math.round(Math.max(130, Math.min(190, slot * 0.86)))
    readonly property real partCy: partH / 2          // the middle of the row of parts: Home's key light falls there
    readonly property real captionY: partH + 12
    implicitHeight: captionY + 44 + 22 + 28
    onFamiliesChanged: if (page > pages - 1) page = Math.max(0, pages - 1)
    function go(d) { var p = Math.max(0, Math.min(pages - 1, page + d)); if (p !== page) { page = p; fadeIn.restart() } }
    Keys.onLeftPressed: go(-1)
    Keys.onRightPressed: go(1)

    Item {
        id: row; x: 60; width: ps.inner; height: ps.captionY + 44
        NumberAnimation { id: fadeIn; target: row; property: "opacity"; from: 0.15; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }
        Repeater {
            model: ps.shown
            Item {
                id: pd
                required property var modelData
                required property int index
                readonly property var p: modelData.face
                readonly property int k: ps.shown.length
                readonly property bool hot: pm.containsMouse
                objectName: "homePedestal"
                property string title: p ? p.name : ""
                width: ps.slot; height: row.height
                x: Math.round((row.width - k * ps.slot) / 2 + index * ps.slot)
                // it arrives when the page shows, one after another: a fade and a short rise
                opacity: 0
                property real rise: Theme.shift(14)
                transform: Translate { y: pd.rise }
                Component.onCompleted: arrive.start()
                SequentialAnimation { id: arrive
                    PauseAnimation { duration: 80 + pd.index * 50 }
                    ParallelAnimation {
                        NumberAnimation { target: pd; property: "opacity"; to: 1; duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                        NumberAnimation { target: pd; property: "rise"; to: 0; duration: Theme.move(Theme.slow + 80); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }
                // the part as the workspace draws it (it turns slowly while the pointer is over it)
                MiniView {
                    id: mv; width: Math.min(pd.width - 8, ps.partH * 1.2); height: ps.partH; anchors.horizontalCenter: parent.horizontalCenter
                    projectId: pd.p ? pd.p.id : ""; turning: pd.hot; cutout: true; fine: true }
                Column {
                    y: ps.captionY; width: parent.width - 12; x: 6; spacing: 4
                    Row { anchors.horizontalCenter: parent.horizontalCenter; spacing: 6; width: Math.min(implicitWidth, parent.width)
                        Txt { id: nm; text: pd.title; font.pixelSize: 14; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            width: Math.min(implicitWidth, pd.width - 12 - (fam.visible ? fam.width + 6 : 0)); color: Theme.ink }
                        Rectangle { id: fam; visible: pd.modelData.count > 1; anchors.verticalCenter: nm.verticalCenter; height: 16; radius: 8
                            width: famT.implicitWidth + 10; color: Theme.glass2
                            Txt { id: famT; anchors.centerIn: parent; mono: true; font.pixelSize: 10; tone: 2; text: "+" + (pd.modelData.count - 1) } } }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; mono: true; font.pixelSize: 11; wrapMode: Text.NoWrap
                        text: pd.p ? F.pad(pd.p.head) + " · " + (pd.p.approved_rev === pd.p.head ? "released" : F.ago(pd.p.updated)) : ""
                        color: pd.p && pd.p.approved_rev === pd.p.head ? Theme.pass : Theme.ink3 } }
                MouseArea {
                    id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: function (e) {
                        if (e.button === Qt.RightButton) { if (ps.host) ps.host.openMenu(pd.p, pd, e.x, e.y) }
                        else Store.open(pd.p.id) } }
                Tip { show: pm.containsMouse && !pm.pressed; text: pd.p ? "Open " + pd.p.name + (pd.modelData.count > 1 ? " · " + F.plural(pd.modelData.count, "design") + " in its family" : "") : "" }
            }
        }
    }
    // paging: an arrow at each end of the row, only when there is somewhere to go
    component Arrow: Item {
        id: ar
        property int dir: 1
        readonly property bool can: dir < 0 ? ps.page > 0 : ps.page < ps.pages - 1
        objectName: dir < 0 ? "homePedPrev" : "homePedNext"
        visible: ps.pages > 1
        width: 40; height: 40; y: Math.round(ps.partCy - 20)
        opacity: can ? 1 : 0.35; Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Glass { anchors.fill: parent; radius: 20; flat: true }
        Rectangle { anchors.fill: parent; radius: 20; color: am.pressed ? Theme.washPress : am.containsMouse && ar.can ? Theme.washHover : "transparent" }
        Icon { anchors.centerIn: parent; name: ar.dir < 0 ? "chevron_left" : "chevron_right"; size: 16; color: ar.can ? Theme.ink : Theme.ink3 }
        MouseArea { id: am; anchors.fill: parent; hoverEnabled: true; cursorShape: ar.can ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: ps.go(ar.dir) }
        Tip { show: am.containsMouse; text: ar.can ? (ar.dir < 0 ? "Newer designs" : "Older designs") : (ar.dir < 0 ? "These are the newest" : "These are the oldest") }
    }
    Arrow { dir: -1; x: 6 }
    Arrow { dir: 1; x: ps.width - width - 6 }
    // where you are among the pages, and the whole shelf
    Row {
        anchors.horizontalCenter: parent.horizontalCenter; y: ps.captionY + 44 + 22; spacing: 14; height: 28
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
