import QtQuick
import QtQuick.Shapes
import QtQuick.Effects
import "F.js" as F

// Home's designs, under the composer, standing on a stage: the edge of a wide elliptic floor drawn as one line of cool
// light across the window, and each family's face (always assembled, MiniView) standing on it in its own pool of
// cyan light, rim-lit from behind. With more designs than fit, arrows at the ends page through them; "All N designs"
// opens the whole shelf.
Item {
    id: ps
    objectName: "homePedestals"
    property var families: []                 // Home.families: { root, face, members, count }
    property var host: null                   // Home: its card menu and the shelf
    property int total: 0                     // every design (for "All N designs")
    property real stageW: width               // the window's width: the floor's edge runs across all of it
    property real stageX: 0                   // where this item stands in that width
    property real stageLeft: 0                // the floor starts here (right of the history)
    property int page: 0
    readonly property real inner: width - 2 * 60
    readonly property int per: Math.max(3, Math.min(5, Math.floor(inner / 190)))
    readonly property int pages: Math.max(1, Math.ceil(families.length / per))
    readonly property var shown: families.slice(page * per, page * per + per)
    readonly property real slot: Math.floor(inner / per)
    readonly property real partH: Math.round(Math.max(130, Math.min(200, slot * 0.92)))
    readonly property real lift: 26              // how much higher the floor's edge is at the ends of the row than in the middle
    readonly property real baseY: lift + partH * 0.8           // where the middle part stands (its foot)
    // the floor's edge: an ellipse across the window whose top passes through every part's foot
    readonly property real rx: Math.max(stageW * 0.95, inner * 1.1)
    readonly property real ry: { var dx = inner / 2; var k = 1 - (dx * dx) / (rx * rx); return lift / Math.max(0.02, 1 - Math.sqrt(Math.max(0, k))) }
    function footY(cx) { var dx = cx - width / 2; var k = Math.max(0, 1 - (dx * dx) / (rx * rx)); return baseY + ry - ry * Math.sqrt(k) }
    onFamiliesChanged: if (page > pages - 1) page = Math.max(0, pages - 1)
    readonly property real endFoot: footY(60 + (inner - per * slot) / 2 + slot / 2)
    implicitHeight: endFoot + partH * 0.3 + 18 + 50 + 44
    function go(d) { var p = Math.max(0, Math.min(pages - 1, page + d)); if (p !== page) { page = p; fadeIn.restart() } }
    Keys.onLeftPressed: go(-1)
    Keys.onRightPressed: go(1)

    // ── the floor and its edge of light, across the whole window ──
    Item {
        id: floor; x: ps.stageLeft - ps.stageX; width: ps.stageW - ps.stageLeft; height: ps.baseY + ps.ry + 40; clip: true
        readonly property real cx: ps.stageX - ps.stageLeft + ps.width / 2
        readonly property real cy: ps.baseY + ps.ry
        // the floor below the edge: dark glass, a breath of cool light just under the horizon that dies away toward you
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 0; y1: floor.cy - ps.ry; x2: 0; y2: floor.cy - ps.ry + 220
                    GradientStop { position: 0; color: Theme.alpha("#8fd8ff", Theme.dark ? 0.06 : 0.05) }
                    GradientStop { position: 0.35; color: Theme.alpha("#5fb8e0", Theme.dark ? 0.025 : 0.02) }
                    GradientStop { position: 1; color: Theme.alpha("#5fb8e0", 0) } }
                startX: floor.cx - ps.rx; startY: floor.cy
                PathArc { x: floor.cx + ps.rx; y: floor.cy; radiusX: ps.rx; radiusY: ps.ry }
                PathArc { x: floor.cx - ps.rx; y: floor.cy; radiusX: ps.rx; radiusY: ps.ry } } }
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            // the edge: a glow of cyan, blurred, with a faint brighter core inside it
            layer.enabled: true
            layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 56; blurMultiplier: 0.4 }
            ShapePath { fillColor: "transparent"; strokeWidth: 26; strokeColor: Theme.alpha(Theme.datum, Theme.dark ? 0.085 : 0.06); capStyle: ShapePath.RoundCap
                startX: floor.cx - ps.rx; startY: floor.cy
                PathArc { x: floor.cx + ps.rx; y: floor.cy; radiusX: ps.rx; radiusY: ps.ry } }
            ShapePath { fillColor: "transparent"; strokeWidth: 4; strokeColor: Theme.alpha(Theme.datumHi, Theme.dark ? 0.24 : 0.17); capStyle: ShapePath.RoundCap
                startX: floor.cx - ps.rx; startY: floor.cy
                PathArc { x: floor.cx + ps.rx; y: floor.cy; radiusX: ps.rx; radiusY: ps.ry } }
        }
    }

    Item {
        id: row; x: 60; width: ps.inner; height: ps.baseY + 70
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
                readonly property real cx: Math.round((row.width - k * ps.slot) / 2 + (index + 0.5) * ps.slot)
                readonly property real foot: ps.footY(row.x + cx)
                objectName: "homePedestal"
                property string title: p ? p.name : ""
                width: ps.slot; height: ps.partH * 1.1 + 52
                x: cx - width / 2
                y: foot - ps.partH * 0.8
                // the pool of cyan light it stands in: a flat ellipse of light, blurred so it fades to nothing on every side
                Item {
                    id: pool; width: ps.slot * 1.1; height: 130; anchors.horizontalCenter: parent.horizontalCenter
                    y: ps.partH * 0.8 - height / 2
                    opacity: pd.hot ? 1 : 0.85; Behavior on opacity { NumberAnimation { duration: Theme.base } }
                    layer.enabled: true
                    layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 64; blurMultiplier: 0.6 }
                    Ellipse { anchors.centerIn: parent; width: ps.slot * 0.58; height: 30; fill: Theme.alpha(Theme.datum, Theme.dark ? 0.7 : 0.45) }
                    Ellipse { anchors.centerIn: parent; width: ps.slot * 0.3; height: 12; fill: Theme.alpha(Theme.datumHi, Theme.dark ? 0.95 : 0.6) } }
                // its reflection in the glass floor: the live part, upside down about its foot, fading out and a little soft
                Item {
                    id: refl; width: mv.width; height: ps.partH; anchors.horizontalCenter: parent.horizontalCenter
                    y: 2 * ps.partH * 0.8 - ps.partH; opacity: pd.hot ? 0.34 : 0.24
                    Behavior on opacity { NumberAnimation { duration: Theme.base } }
                    layer.enabled: true
                    layer.effect: MultiEffect { maskEnabled: true; maskSource: reflMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0; blurEnabled: true; blur: 0.25; blurMax: 12 }
                    ShaderEffectSource { anchors.fill: parent; sourceItem: mv; hideSource: false; live: true; textureMirroring: ShaderEffectSource.NoMirroring } }
                Item { id: reflMask; width: refl.width; height: refl.height; visible: false; layer.enabled: true
                    Rectangle { anchors.fill: parent
                        gradient: Gradient {
                            GradientStop { position: 0; color: "white" }
                            GradientStop { position: 0.22; color: "white" }
                            GradientStop { position: 0.46; color: Qt.rgba(1, 1, 1, 0) } } } }
                // it rises into place when the page shows, one after another
                opacity: 0
                property real rise: 26
                transform: Translate { y: pd.rise }
                Component.onCompleted: arrive.start()
                SequentialAnimation { id: arrive
                    PauseAnimation { duration: 120 + pd.index * 70 }
                    ParallelAnimation {
                        NumberAnimation { target: pd; property: "opacity"; to: 1; duration: 700; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.32, 0.72, 0, 1, 1, 1] }
                        NumberAnimation { target: pd; property: "rise"; to: 0; duration: 900; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.32, 0.72, 0, 1, 1, 1] } } }
                MiniView {
                    id: mv; width: Math.min(pd.width - 8, ps.partH * 1.15); height: ps.partH; anchors.horizontalCenter: parent.horizontalCenter
                    projectId: pd.p ? pd.p.id : ""; turning: pd.hot; cutout: true
                    transform: Translate { y: pd.hot ? -Theme.shift(6) : 0; Behavior on y { Glide { duration: Theme.base } } } }
                Column {
                    y: ps.partH * 1.1; width: parent.width - 12; x: 6; spacing: 5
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
    // a filled ellipse (the pools are drawn as ellipses and blurred, so they fall off softly on every side)
    component Ellipse: Shape {
        id: el
        property color fill: "white"
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeWidth: -1; fillColor: el.fill
            startX: 0; startY: el.height / 2
            PathArc { x: el.width; y: el.height / 2; radiusX: el.width / 2; radiusY: el.height / 2 }
            PathArc { x: 0; y: el.height / 2; radiusX: el.width / 2; radiusY: el.height / 2 } }
    }
    // paging: an arrow at each end of the row, only when there is somewhere to go
    component Arrow: Item {
        id: ar
        property int dir: 1
        readonly property bool can: dir < 0 ? ps.page > 0 : ps.page < ps.pages - 1
        objectName: dir < 0 ? "homePedPrev" : "homePedNext"
        visible: ps.pages > 1
        width: 40; height: 40; y: ps.lift + ps.partH * 0.45 - 20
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
        anchors.horizontalCenter: parent.horizontalCenter; y: ps.endFoot + ps.partH * 0.3 + 18 + 52; spacing: 14; height: 28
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
