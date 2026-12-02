import QtQuick
import QtQuick.Controls
import "F.js" as F

// ‹ 2/3 ›: which of the conversation's designs is in front, and the way to the others. A conversation that made
// more than one design (an alternative, a concept carried on, a replacement) shows this in its header and on the
// card of each design in the thread. The arrows step through them; the count opens them side by side, each with
// its picture, and one click puts it in front. A design in the trash is listed, dimmed, and cannot be opened.
//
// It reads Store.convChoices ([{ project, name, head, role, why, active }], oldest first) and Store.activeDesign (the
// conversation's chosen design), and chooses with Store.selectDesign(id).
Item {
    id: ds
    objectName: "designSwitch"
    property var designs: Store.convChoices
    property string active: Store.activeDesign
    property string own: ""                  // on a design's card in the thread: that design (the count says its place)
    readonly property var live: designs.filter(function (d) { return d.live !== false })
    readonly property int at: { for (var i = 0; i < live.length; i++) if (live[i].project === active) return i; return -1 }
    readonly property int ownAt: { for (var i = 0; i < live.length; i++) if (live[i].project === own) return i; return -1 }
    readonly property int shownAt: own !== "" ? ownAt : at
    readonly property bool front: own === "" || own === active
    readonly property alias opened: pop.opened
    readonly property bool on: designs.length > 1 && live.length > 0      // (not `visible`: that is false inside anything hidden)
    visible: on
    implicitWidth: on ? cap.width : 0; implicitHeight: 26
    width: implicitWidth; height: implicitHeight
    function step(by) {
        if (live.length < 2) return
        var from = at >= 0 ? at : (by > 0 ? -1 : 0)
        Store.selectDesign(live[(from + by + live.length) % live.length].project)
    }
    // what a design that is not in front is to the conversation: why it stepped behind, else its role
    function roleSay(d) {
        return ({ concept: "a concept", replaced: "replaced", set_aside: "set aside" })[d.why]
            || ({ concept: "a concept", continued: "carried on here", alternative: "an alternative" })[d.role] || "" }
    Accessible.role: Accessible.Grouping
    Accessible.name: "Design " + (at + 1) + " of " + live.length + (at >= 0 ? ": " + live[at].name : "")

    Rectangle { id: cap; height: 26; radius: 13; width: 24 + mid.width + 24
        color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.06 : 0.04); border.width: 1
        border.color: pop.opened ? Theme.alpha(Theme.datum, 0.5) : ds.front ? Theme.rule2 : Theme.rule
        Behavior on border.color { Tint {} }
        // ‹
        Item { id: prev; objectName: "designPrev"; width: 24; height: 26
            Accessible.role: Accessible.Button; Accessible.name: "Previous design"; Accessible.onPressAction: ds.step(-1)
            Rectangle { x: 2; y: 2; width: 22; height: 22; radius: 11; color: pm.pressed ? Theme.washPress : pm.containsMouse ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
            Icon { anchors.centerIn: parent; anchors.horizontalCenterOffset: 1; name: "chevron_left"; size: 13; color: pm.containsMouse ? Theme.ink : Theme.ink2
                scale: pm.pressed ? Theme.from(0.86) : 1; Behavior on scale { Glide { duration: Theme.press } } }
            MouseArea { id: pm; anchors.fill: parent; anchors.topMargin: -7; anchors.bottomMargin: -7; anchors.leftMargin: -6; hoverEnabled: true; onClicked: ds.step(-1) }
            Tip { show: pm.containsMouse && !pop.opened; text: "The design before" } }
        // 2/3: the count; it opens the designs side by side
        Item { id: mid; objectName: "designCount"; x: 24; height: 26; width: cnt.implicitWidth + 12
            Accessible.role: Accessible.Button; Accessible.name: "Choose a design"; Accessible.onPressAction: pop.open()
            Rectangle { y: 2; width: parent.width; height: 22; radius: Theme.rXs; color: mm.pressed ? Theme.washPress : mm.containsMouse || pop.opened ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
            Txt { id: cnt; objectName: "designCountText"; anchors.centerIn: parent; mono: true; font.pixelSize: 12; font.weight: Theme.wMedium; wrapMode: Text.NoWrap
                color: ds.front ? Theme.ink : Theme.ink2
                text: (ds.shownAt >= 0 ? ds.shownAt + 1 : "–") + "/" + ds.live.length }
            MouseArea { id: mm; anchors.fill: parent; anchors.topMargin: -7; anchors.bottomMargin: -7; hoverEnabled: true; onClicked: pop.opened ? pop.close() : pop.open() }
            Tip { show: mm.containsMouse && !pop.opened
                text: (ds.shownAt >= 0 ? ds.live[ds.shownAt].name + " · " : "") + F.plural(ds.live.length, "design") + " in this conversation" } }
        // ›
        Item { id: next; objectName: "designNext"; x: 24 + mid.width; width: 24; height: 26
            Accessible.role: Accessible.Button; Accessible.name: "Next design"; Accessible.onPressAction: ds.step(1)
            Rectangle { x: 0; y: 2; width: 22; height: 22; radius: 11; color: nm.pressed ? Theme.washPress : nm.containsMouse ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
            Icon { anchors.centerIn: parent; anchors.horizontalCenterOffset: -1; name: "chevron_right"; size: 13; color: nm.containsMouse ? Theme.ink : Theme.ink2
                scale: nm.pressed ? Theme.from(0.86) : 1; Behavior on scale { Glide { duration: Theme.press } } }
            MouseArea { id: nm; anchors.fill: parent; anchors.topMargin: -7; anchors.bottomMargin: -7; anchors.rightMargin: -6; hoverEnabled: true; onClicked: ds.step(1) }
            Tip { show: nm.containsMouse && !pop.opened; text: "The design after" } }
    }

    // the designs, side by side: made only while it is open (each picture is a live view of the design's head)
    Pop {
        id: pop; objectName: "designPicker"
        y: ds.height + 6; origin: Popup.TopRight
        readonly property int cols: Math.min(3, Math.max(1, ds.designs.length))
        width: cols * 112 + (cols - 1) * 6 + 2 * padding
        x: Math.round(ds.width - width)
        padding: 8
        contentItem: Column { spacing: 8
            Txt { kind: "cap"; text: F.plural(ds.designs.length, "design") + " in this conversation"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Grid { columns: pop.cols; spacing: 6
                Repeater { model: pop.opened ? ds.designs : []
                    Rectangle { id: tile; objectName: "designPick"; required property var modelData; required property int index
                        readonly property bool here: modelData.project === ds.active
                        readonly property bool alive: modelData.live !== false
                        readonly property string title: modelData.name
                        readonly property string say: ds.roleSay(modelData)
                        width: 112; height: 118; radius: Theme.rMd
                        color: tm.pressed ? Theme.washPress : tm.containsMouse && alive ? Theme.washHover : "transparent"
                        border.width: 1; border.color: here ? Theme.alpha(Theme.datum, 0.6) : tm.containsMouse && alive ? Theme.rule3 : Theme.rule
                        opacity: 0; scale: tm.pressed && alive ? Theme.from(0.97) : 1
                        Behavior on color { Tint {} } Behavior on border.color { Tint {} } Behavior on scale { Glide { duration: Theme.press } }
                        // each arrives a beat after the one before
                        Component.onCompleted: tin.start()
                        SequentialAnimation { id: tin; PauseAnimation { duration: tile.index * 30 }
                            ParallelAnimation { Glide { target: tile; property: "opacity"; to: tile.alive ? 1 : 0.5; duration: Theme.pop }
                                Glide { target: rise; property: "y"; from: Theme.shift(4); to: 0; duration: Theme.move(Theme.pop) } } }
                        transform: Translate { id: rise }
                        Accessible.role: Accessible.Button; Accessible.name: modelData.name + (here ? ", in front" : "") + (alive ? "" : ", in the trash")
                        Accessible.onPressAction: if (alive) { Store.selectDesign(modelData.project); pop.close() }
                        Rectangle { x: 5; y: 5; width: 102; height: 74; radius: Theme.rMd - 5; color: Theme.plate; clip: true
                            MiniView { visible: tile.alive; anchors.fill: parent; projectId: tile.alive ? tile.modelData.project : ""; turning: tm.containsMouse }
                            Icon { visible: !tile.alive; anchors.centerIn: parent; name: "trash_2"; size: 14; color: Theme.ink4 }
                            Txt { x: 6; y: 4; mono: true; font.pixelSize: Theme.tCap; color: tile.here ? Theme.datum : Theme.ink3; text: String(tile.index + 1) } }
                        Txt { x: 8; y: 84; width: parent.width - 16; font.pixelSize: 12; font.weight: tile.here ? Theme.wSemi : Theme.wMedium; tone: tile.here ? 1 : 2
                            elide: Text.ElideRight; wrapMode: Text.NoWrap; text: tile.modelData.name }
                        Txt { x: 8; y: 100; width: parent.width - 16; kind: "fine"; tone: 3; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            color: tile.here ? Theme.datum : Theme.ink3
                            text: !tile.alive ? "in the trash" : tile.here ? "in front" : tile.say !== "" ? tile.say : F.pad(tile.modelData.head) }
                        MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true; enabled: tile.alive
                            cursorShape: tile.alive && !tile.here ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: { Store.selectDesign(tile.modelData.project); pop.close() } }
                        Tip { show: tm.containsMouse; text: !tile.alive ? tile.modelData.name + " is in the trash" : tile.here ? tile.modelData.name + " is in front" : "Put " + tile.modelData.name + " in front" }
                    } } } }
    }
}
