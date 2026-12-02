import QtQuick
import "F.js" as F

// Home's designs, under the composer: one row of parts drawn exactly as the workspace draws a part (the same
// Viewport with its lights, its clay, its edges and its shadows, always assembled: MiniView), standing in the
// workspace's own room, which Main draws behind the whole of Home (StudioRoom). Nothing of its own is lit here:
// no floor, no pools, no reflections. Each part carries the workspace's own labels: its name on the glass tag the
// workspace shows over a feature, and its size in the mono of the workspace's size line. With more designs than
// fit, arrows at the ends page through them; "All N designs" opens the whole shelf.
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
    readonly property real headH: 34                  // the row's heading
    readonly property real partCy: headH + partH / 2  // the middle of the row of parts: Home's key light falls there
    readonly property real captionY: partH + 10       // (in the row) each part's tag and its size
    readonly property real footY: headH + captionY + 50 + 16
    implicitHeight: footY + 28
    onFamiliesChanged: if (page > pages - 1) page = Math.max(0, pages - 1)
    function go(d) { var p = Math.max(0, Math.min(pages - 1, page + d)); if (p !== page) { page = p; fadeIn.restart() } }
    Keys.onLeftPressed: go(-1)
    Keys.onRightPressed: go(1)
    function sizeOf(b) {                      // the workspace's size line: "108 × 160 × 32 mm"
        if (!b || !b[0] || !b[1]) return ""
        return [0, 1, 2].map(function (i) { return F.trim(b[1][i] - b[0][i], 1) }).join(" × ") + " mm"
    }

    // the heading: lettered as the drawing's captions are, between two hairlines that fade out across the row
    Item {
        id: head; objectName: "homeDesignsHead"; x: 60; width: ps.inner; height: ps.headH
        Txt { id: headT; anchors.horizontalCenter: parent.horizontalCenter; y: 4; kind: "cap"; tone: 3
            text: "Your designs" + (ps.pages > 1 ? " · " + (ps.page + 1) + " of " + ps.pages : "") }
        Rectangle { width: Math.max(0, headT.x - 18); height: 1; anchors.verticalCenter: headT.verticalCenter
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.alpha(Theme.rule, 0) } GradientStop { position: 1; color: Theme.rule } } }
        Rectangle { x: headT.x + headT.width + 18; width: Math.max(0, parent.width - x); height: 1; anchors.verticalCenter: headT.verticalCenter
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.rule } GradientStop { position: 1; color: Theme.alpha(Theme.rule, 0) } } }
    }

    Item {
        id: row; x: 60; y: ps.headH; width: ps.inner; height: ps.captionY + 50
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
                readonly property bool released: !!p && p.approved_rev === p.head
                objectName: "homePedestal"
                property string title: p ? p.name : ""
                readonly property bool partShown: mv.loaded || mv.failed      // its part has arrived (or said it cannot be read)
                width: ps.slot; height: row.height
                x: Math.round((row.width - k * ps.slot) / 2 + index * ps.slot)
                // it arrives when the page shows, one after another: a fade and a short rise, the app's own easing
                opacity: 0
                property real rise: Theme.shift(14)
                transform: Translate { y: pd.rise }
                Component.onCompleted: arrive.start()
                SequentialAnimation { id: arrive
                    PauseAnimation { duration: 80 + pd.index * Theme.stagger * 2 }
                    ParallelAnimation {
                        NumberAnimation { target: pd; property: "opacity"; to: 1; duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                        NumberAnimation { target: pd; property: "rise"; to: 0; duration: Theme.move(Theme.slow + 80); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } }
                // the part as the workspace draws it (it turns slowly while the pointer is over it)
                MiniView {
                    id: mv; width: Math.min(pd.width - 8, ps.partH * 1.2); height: ps.partH; anchors.horizontalCenter: parent.horizontalCenter
                    projectId: pd.p ? pd.p.id : ""; turning: pd.hot; cutout: true; fine: true }
                // a new revision while Home is open: a band sweeps across the part once (DevelopSweep.qml)
                DevelopSweep { objectName: "developSweep"; anchors.fill: mv; key: pd.p ? pd.p.id : ""; rev: pd.p ? pd.p.head || 0 : 0 }
                // its name on the workspace's feature tag (glass, a hairline, the name and a quiet second word), and
                // its size in the mono of the workspace's size line
                Rectangle {
                    id: tag; objectName: "homePedestalTag"
                    y: ps.captionY; anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(tagRow.implicitWidth + 20, pd.width - 10); height: 26; radius: 13
                    color: Theme.glassSolid; border.color: pd.hot ? Theme.rule3 : Theme.rule2
                    Behavior on border.color { Tint {} }
                    Row { id: tagRow; anchors.centerIn: parent; spacing: 6
                        Txt { id: nm; text: pd.title; font.pixelSize: 12; font.weight: 550; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            width: Math.min(implicitWidth, pd.width - 30 - (role.visible ? role.width + 6 : 0) - (fam.visible ? fam.width + 6 : 0)) }
                        // (the name comes first: in a narrow slot the second word gives way to it)
                        Txt { id: role; kind: "fine"; wrapMode: Text.NoWrap; anchors.verticalCenter: nm.verticalCenter
                            visible: nm.implicitWidth + implicitWidth + 6 + (fam.visible ? fam.width + 6 : 0) <= pd.width - 30
                            text: pd.p ? (pd.released ? "released" : F.pad(pd.p.head)) : ""; color: pd.released ? Theme.pass : Theme.ink3 }
                        Rectangle { id: fam; visible: pd.modelData.count > 1; anchors.verticalCenter: nm.verticalCenter; height: 16; radius: 8
                            width: famT.implicitWidth + 10; color: Theme.glass2
                            Txt { id: famT; anchors.centerIn: parent; mono: true; font.pixelSize: 10; tone: 2; text: "+" + (pd.modelData.count - 1) } } } }
                Txt { objectName: "homePedestalSize"; y: tag.y + tag.height + 8; anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(implicitWidth, pd.width - 10); elide: Text.ElideRight
                    mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.NoWrap
                    text: { var s = ps.sizeOf(mv.bbox); return pd.p ? s || F.ago(pd.p.updated) : "" } }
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
        anchors.horizontalCenter: parent.horizontalCenter; y: ps.footY; spacing: 14; height: 28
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
