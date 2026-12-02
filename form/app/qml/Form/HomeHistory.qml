import QtQuick
import QtQuick.Controls
import FormNative
import "F.js" as F

// Home's conversation history, at the left: the workspace's conversation column (its x, width, glass and foot) with
// the logo at its head, one column from the top row's margin to the foot (Home.qml places it), and the workspace's
// rail at its left (32 px buttons 34 apart, a hairline between the rail and the column). Folded (Store.homeHistory,
// remembered) only the rail stays, the mark at its head:
// open, a new conversation, the latest conversations as discs, and Trash and Settings. Opened the glass widens to
// the column's width over Theme.base with the app's easing, and the conversations fade in beside the rail: search,
// then every conversation by when it last changed (Today, This week, Earlier), each with the part it made.
Item {
    id: hh
    objectName: "homeHistory"
    property real fullH: 600                   // from the line under the ribbon to an edge above the window's foot
    property Item backdrop: null               // what its glass blurs: the room behind Home, as the workspace's panes blur the 3D view
    readonly property bool open: Store.homeHistory
    property real openW: 324                   // the workspace column's glass: its rail's room and the column
    property real w: open ? openW : 44
    Behavior on w { enabled: !Theme.reduced; NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    width: w; height: fullH
    Behavior on y { enabled: !Theme.reduced; NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    property real btnInset: 0                  // the window buttons' room at the top left, in the window (a Mac's)
    // the column's head is its title bar: as tall as the top row's capsules and on their centre line, so the window
    // buttons (centred on that line, Main.centerButtons) have even room above and below them
    // folded on a Mac with its buttons the head is a capsule of its own above the rail (titleCap), and the rail has none
    readonly property bool capHead: !open && btnInset > 0
    readonly property real headH: capHead ? 0 : Theme.capH
    readonly property real inset: 16          // what stands in the head starts this far in from the glass's edge
    readonly property real buttonsW: 54       // AppKit's three window buttons: 14 px each, 20 px apart
    // opened on a Mac with its buttons: the buttons, a gap as wide as the inset, then the lockup
    readonly property real lockupX: btnInset > 0 ? inset + buttonsW + inset : pane.x + 4
    readonly property Item logoItem: capHead ? capMark : lockup   // where the opening screen's lockup lands (Frame.columnLogo)
    property string query: ""
    // one row per conversation thread (its newest branch), with something said in it
    readonly property var threads: {
        var seen = {}, out = [], q = query.trim().toLowerCase()
        var cs = (Store.convs || []).slice().sort(function (a, b) { return (b.updated || 0) - (a.updated || 0) })
        for (var i = 0; i < cs.length; i++) {
            var c = cs[i], t = c.thread || c.id
            if (c.messages <= 0 || seen[t]) continue
            seen[t] = true
            if (q && String(c.title || "").toLowerCase().indexOf(q) < 0) continue
            out.push(c)
        }
        return out
    }
    function groupOf(ts) {
        var now = new Date(), d = new Date((ts || 0) * 1000)
        var start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
        return d.getTime() >= start ? "Today" : d.getTime() >= start - 6 * 86400000 ? "This week" : "Earlier"
    }
    // the conversation's chosen design (the one it opens on), else the newest it made that is still there
    function designOf(c) {
        var ds = Store.convDesigns(c).filter(function (d) { return d.live })
        for (var i = 0; i < ds.length; i++) if (ds[i].project === c.project) return ds[i]
        return ds.length ? ds[ds.length - 1] : null
    }
    function nameOf(pid) { var ps = Store.studio ? Store.studio.projects : []; for (var i = 0; i < ps.length; i++) if (ps[i].id === pid) return ps[i].name; return "" }
    function openConv(c) { Store.talkOpen = true; Store.openConv(c.id) }
    function newConv() { Store.newChat(); Store.talkOpen = true }
    Component.onCompleted: Store.loadConvs()

    // ── folded on a Mac: the title bar as a capsule above the rail, the window buttons and the mark in one row, as the
    // opened head holds them; its left edge is the rail's, and the rail starts one gap under it ──
    Glass {
        id: titleCap; objectName: "historyTitleCap"; source: hh.backdrop; visible: opacity > 0.01; opacity: hh.capHead ? 1 : 0
        Behavior on opacity { enabled: !Theme.reduced; NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        y: Theme.capY - Theme.paneTop          // (the folded rail stands on paneTop: Home.historyTop)
        width: hh.inset + hh.buttonsW + hh.inset + capMark.width + hh.inset; height: Theme.capH; radius: height / 2
        Logo { id: capMark; objectName: "historyCapMark"; word: false; size: 18; opacity: Frame.logoHeld ? 0 : 1
            x: hh.inset + hh.buttonsW + hh.inset; y: Math.round((Theme.capH - height) / 2) } }

    // ── the column's glass: the rail always, the conversations beside it while opened ──
    Glass {
        id: frame; source: hh.backdrop; width: hh.w; height: hh.fullH; radius: Theme.rPane
        // the head: the logo on the top row's centre line (the column starts on the row's margin, Theme.capY). Folded
        // the mark alone; opened the lockup, on the column's text line, or on a Mac after the window buttons that stand
        // in the head (Home.qml moves them there: Frame.buttonsLeft)
        Item { id: cell; objectName: "historyHead"; visible: !hh.capHead; width: frame.width; height: hh.headH; clip: true
            Logo { id: lockup; objectName: "historyLogo"; size: hh.open ? 24 : 18; word: hh.open; opacity: Frame.logoHeld ? 0 : 1
                x: hh.open ? hh.lockupX : Math.round((44 - width) / 2); y: Math.round((Theme.capH - height) / 2) }
            Rectangle { x: 10; width: parent.width - 20; y: parent.height - 1; height: 1; color: Theme.rule } }
        Column { id: rcol; objectName: "homeHistoryRail"; x: 6; y: hh.headH + 5; spacing: 2
            RailBtn { objectName: hh.open ? "historyRailFold" : "historyUnfold"; icon: hh.open ? "panel_left_close" : "panel_left_open"
                tip: hh.open ? "Fold the history to the rail" : "Open the conversation history"; onClicked: Store.homeHistory = !hh.open }
            RailBtn { icon: "message_square_plus"; tip: "A new conversation"; keys: "Ctrl+Shift+O"; onClicked: hh.newConv() }
            Item { width: 32; height: 9; visible: hh.threads.length > 0; Rectangle { x: 8; y: 4; width: 16; height: 1; color: Theme.rule } }
            Repeater { model: hh.threads.slice(0, Math.max(0, Math.min(6, Math.floor((hh.fullH - 220) / 34))))
                RailBtn { required property var modelData
                    letter: (modelData.title || "?").replace(/^[^A-Za-z0-9]+/, "").charAt(0).toUpperCase() || "?"
                    lit: Store.convId === modelData.id && Store.talkOpen; busy: modelData.state === "running"
                    tip: (modelData.title || "Untitled") + " · " + F.ago(modelData.updated)
                    onClicked: hh.openConv(modelData) } }
            Item { width: 32; height: 9; Rectangle { x: 8; y: 4; width: 16; height: 1; color: Theme.rule } }
            RailBtn { icon: "trash_2"; tip: "Recently deleted designs you can put back"; onClicked: Store.openSettings("backups") }
            RailBtn { icon: "sliders_horizontal"; tip: "Settings"; keys: "Ctrl+,"; onClicked: Store.openSettings("general") } }
        // the hairline between the rail and the column, as in a workspace
        Rectangle { x: 49; y: hh.headH + 10; width: 1; height: parent.height - hh.headH - 20; color: Theme.rule; opacity: pane.opacity; visible: opacity > 0.01 }
    Item {
        id: pane; objectName: "homeHistoryPane"; x: 56; y: hh.headH; width: hh.openW - 56; height: hh.fullH - hh.headH; clip: true
        opacity: hh.open ? 1 : 0; visible: opacity > 0.01
        Behavior on opacity { enabled: !Theme.reduced; NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Item { id: head; x: 4; y: 8; width: parent.width - 12; height: 32
            Row { anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Txt { text: "Conversations"; font.pixelSize: 15; font.weight: Theme.wSemi; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
                Txt { mono: true; tone: 3; font.pixelSize: 11; text: String(hh.threads.length); anchors.verticalCenter: parent.verticalCenter; visible: hh.threads.length > 0 } }
            Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Btn { objectName: "historyNew"; kind: "quiet"; small: true; icon: "message_square_plus"; tip: "A new conversation"; keys: "Ctrl+Shift+O"; onClicked: hh.newConv() }
                Btn { objectName: "historyFold"; kind: "quiet"; small: true; icon: "panel_left_close"; tip: "Fold the history to the rail"; onClicked: Store.homeHistory = false } } }
        Field { id: search; objectName: "historySearch"; x: 0; y: head.y + head.height + 8; width: parent.width - 10; placeholder: "Search conversations"
            onEdited: function (t) { hh.query = t } }
        ListView {
            id: list; objectName: "historyList"
            x: -4; y: search.y + search.height + 8; width: parent.width - 2; height: foot.y - y - 6; clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { width: 6 }
            model: hh.threads
            // each row says its group above it when the group changes (a JS list has no roles for ListView sections)
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                readonly property var d: hh.designOf(modelData)
                readonly property string grp: hh.groupOf(modelData.updated)
                readonly property bool newGroup: index === 0 || hh.groupOf(hh.threads[index - 1].updated) !== grp
                objectName: "historyRow"
                readonly property string convId: modelData.id
                width: list.width; height: (newGroup ? 30 : 0) + 54
                Txt { visible: row.newGroup; x: 8; y: 8; kind: "cap"; tone: 3; font.letterSpacing: 0.8; text: row.grp.toUpperCase() }
                Rectangle { id: hit; y: row.newGroup ? 30 : 0; width: parent.width; height: 52; radius: Theme.rMd
                    readonly property bool lit: Store.convId === row.modelData.id && Store.talkOpen
                    color: rm.pressed ? Theme.washPress : lit ? Theme.washOn : rm.containsMouse ? Theme.washHover : "transparent"
                    Behavior on color { Tint {} }
                    Rectangle { id: th; x: 8; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; radius: Theme.rSm; color: Theme.plate; border.color: Theme.rule2
                        RoundClip { anchors.fill: parent; anchors.margins: 1; radius: Theme.rSm - 1; visible: !!row.d
                            MiniView { anchors.fill: parent; projectId: row.d ? row.d.project : "" } }
                        Icon { anchors.centerIn: parent; visible: !row.d; name: "message_square"; size: 15; color: Theme.ink3 } }
                    Column { x: th.x + th.width + 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - x - 12; spacing: 3
                        Row { width: parent.width; spacing: 6
                            Rectangle { visible: row.modelData.state === "running" || row.modelData.state === "asking"; width: 6; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter
                                color: row.modelData.state === "running" ? Theme.datum : Theme.amber }
                            Txt { width: parent.width - 12; text: row.modelData.title || "Untitled"; font.pixelSize: 13; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                color: rm.containsMouse || hit.lit ? Theme.ink : Theme.ink2 } }
                        Txt { width: parent.width; kind: "fine"; tone: 3; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            text: (row.d ? hh.nameOf(row.d.project) + " · " : "") + F.ago(row.modelData.updated) } }
                    MouseArea { id: rm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: hh.openConv(row.modelData)
                        // the design's picture beside the pointer (RowPreview.qml)
                        onPositionChanged: function (e) {
                            if (!row.d) { preview.leave(preview.key); return }
                            var h = hh.headOf(row.d.project)
                            preview.track(row.modelData.id, Store.thumb(row.d.project, h), hh.nameOf(row.d.project), F.pad(h) + " · " + F.ago(row.modelData.updated), mapToItem(preview.topLayer, e.x, e.y))
                        }
                        onExited: preview.leave(row.modelData.id) } }
            }
        }
        // nothing here yet: one sentence and the one action that fills it (EmptyState.qml)
        EmptyState { objectName: "historyEmpty"; shown: hh.threads.length === 0; x: 20; y: list.y + 16; width: parent.width - 40; small: true
            title: hh.query ? "Nothing matches" : "No conversations yet"
            text: hh.query ? "No conversation matches “" + hh.query + "”." : "Your conversations with the agent appear here, each with the design it made."
            action: hh.query ? "" : "New design"; actionIcon: "plus"
            onAct: Store.startNew() }
        Item { id: foot; x: -4; y: parent.height - height - 8; width: parent.width - 4; height: 34
            Rectangle { width: parent.width; height: 1; color: Theme.rule; y: -4 }
            Row { anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Btn { kind: "quiet"; small: true; icon: "import"; text: "Import…"; tip: "A .formstudio project, a .formproj, or a conversation"; onClicked: Store.openSheet("import") }
                Btn { kind: "quiet"; small: true; icon: "folder_open"; tip: "Open the projects folder: " + Bridge.dataDirShort; onClicked: Bridge.openDataFolder() } } }
    }
    }

    // one button of the rail (the workspace's rail buttons: 32 px, a round wash under the pointer)
    component RailBtn: Item {
        id: rb
        property string icon: ""
        property string letter: ""
        property string tip: ""
        property string keys: ""
        property bool lit: false
        property bool busy: false
        signal clicked()
        width: 32; height: 32
        Rectangle { anchors.fill: parent; radius: 16; color: rbm.pressed ? Theme.washPress : rbm.containsMouse ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
        Icon { visible: rb.icon !== ""; anchors.centerIn: parent; name: rb.icon; size: 16; color: rbm.containsMouse ? Theme.ink : Theme.ink2 }
        Rectangle { visible: rb.letter !== ""; anchors.centerIn: parent; width: 22; height: 22; radius: 11
            color: rb.lit ? Theme.alpha(Theme.datum, 0.16) : Theme.glass2; border.width: 1; border.color: rb.lit ? Theme.alpha(Theme.datum, 0.7) : Theme.rule2
            Txt { anchors.centerIn: parent; text: rb.letter; mono: true; font.pixelSize: 11; font.weight: Theme.wSemi; topPadding: 0; bottomPadding: 0; lineHeight: 1
                color: rb.lit ? Theme.datum : Theme.ink2; wrapMode: Text.NoWrap } }
        Rectangle { visible: rb.busy; width: 6; height: 6; radius: 3; color: Theme.datum; x: parent.width - 8; y: 3 }
        MouseArea { id: rbm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: rb.clicked() }
        Tip { show: rbm.containsMouse; text: rb.tip; keys: rb.keys }
    }
    function headOf(pid) { var ps = Store.studio ? Store.studio.projects : []; for (var i = 0; i < ps.length; i++) if (ps[i].id === pid) return ps[i].head || 0; return 0 }
    RowPreview { id: preview; objectName: "historyPreview" }      // a design's picture beside the pointer
}
