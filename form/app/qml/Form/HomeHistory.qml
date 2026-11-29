import QtQuick
import QtQuick.Controls
import FormNative
import "F.js" as F

// Home's conversation history, at the left. Opened (Store.homeHistory, remembered) it is a pane of glass the height of
// the window: search, then every conversation by when it last changed (Today, This week, Earlier), each with the part
// it made. Folded it is the rail's capsule (the same look as ProjectRail): open, a new conversation, the latest
// conversations as discs, and Trash and Settings.
Item {
    id: hh
    objectName: "homeHistory"
    property real fullH: 600                   // the room under the top row
    property Item backdrop: null               // what its glass blurs: Home's stage, as the workspace's panes blur the 3D view
    readonly property bool open: Store.homeHistory
    readonly property real openW: 300
    width: open ? openW : 44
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
    function designOf(c) { var ds = Store.convDesigns(c).filter(function (d) { return d.live }); return ds.length ? ds[ds.length - 1] : null }
    function nameOf(pid) { var ps = Store.studio ? Store.studio.projects : []; for (var i = 0; i < ps.length; i++) if (ps[i].id === pid) return ps[i].name; return "" }
    function openConv(c) { Store.talkOpen = true; Store.openConv(c.id) }
    function newConv() { Store.newChat(); Store.talkOpen = true }
    Component.onCompleted: Store.loadConvs()

    // ── opened ──
    Glass {
        id: pane; objectName: "homeHistoryPane"; source: hh.backdrop; visible: hh.open; width: hh.openW; height: hh.fullH; radius: Theme.rPane
        Item { id: head; x: 16; y: 12; width: parent.width - 28; height: 32
            Row { anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Txt { text: "Conversations"; font.pixelSize: 15; font.weight: Theme.wSemi; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter }
                Txt { mono: true; tone: 3; font.pixelSize: 11; text: String(hh.threads.length); anchors.verticalCenter: parent.verticalCenter; visible: hh.threads.length > 0 } }
            Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Btn { objectName: "historyNew"; kind: "quiet"; small: true; icon: "message_square_plus"; tip: "A new conversation"; keys: "Ctrl+Shift+O"; onClicked: hh.newConv() }
                Btn { objectName: "historyFold"; kind: "quiet"; small: true; icon: "panel_left_close"; tip: "Fold the history to the rail"; onClicked: Store.homeHistory = false } } }
        Field { id: search; objectName: "historySearch"; x: 12; y: head.y + head.height + 8; width: parent.width - 24; placeholder: "Search conversations"
            onEdited: function (t) { hh.query = t } }
        ListView {
            id: list; objectName: "historyList"
            x: 8; y: search.y + search.height + 8; width: parent.width - 16; height: foot.y - y - 6; clip: true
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
                    Rectangle { id: th; x: 8; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; radius: Theme.rSm; color: Theme.plate; border.color: Theme.rule2; clip: true
                        MiniView { anchors.fill: parent; anchors.margins: 1; projectId: row.d ? row.d.project : ""; visible: !!row.d }
                        Icon { anchors.centerIn: parent; visible: !row.d; name: "message_square"; size: 15; color: Theme.ink3 } }
                    Column { x: th.x + th.width + 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - x - 12; spacing: 3
                        Row { width: parent.width; spacing: 6
                            Rectangle { visible: row.modelData.state === "running" || row.modelData.state === "asking"; width: 6; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter
                                color: row.modelData.state === "running" ? Theme.datum : Theme.amber }
                            Txt { width: parent.width - 12; text: row.modelData.title || "Untitled"; font.pixelSize: 13; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                color: rm.containsMouse || hit.lit ? Theme.ink : Theme.ink2 } }
                        Txt { width: parent.width; kind: "fine"; tone: 3; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            text: (row.d ? hh.nameOf(row.d.project) + " · " : "") + F.ago(row.modelData.updated) } }
                    MouseArea { id: rm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: hh.openConv(row.modelData) } }
            }
        }
        Txt { visible: hh.threads.length === 0; x: 20; y: list.y + 12; width: parent.width - 40; tone: 3; wrapMode: Text.WordWrap
            text: hh.query ? "No conversation matches “" + hh.query + "”." : "Your conversations with the agent appear here, each with the design it made." }
        Item { id: foot; x: 8; y: parent.height - height - 8; width: parent.width - 16; height: 34
            Rectangle { width: parent.width; height: 1; color: Theme.rule; y: -4 }
            Row { anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Btn { kind: "quiet"; small: true; icon: "import"; text: "Import…"; tip: "A .formstudio project, a .formproj, or a conversation"; onClicked: Store.openSheet("import") }
                Btn { kind: "quiet"; small: true; icon: "folder_open"; tip: "Open the projects folder: " + Bridge.dataDirShort; onClicked: Bridge.openDataFolder() } }
            Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                Btn { kind: "quiet"; small: true; icon: "trash_2"; tip: "Recently deleted designs you can put back"; onClicked: Store.openSettings("backups") } } }
    }

    // ── folded: the rail's capsule ──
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
    Glass {
        id: rail; objectName: "homeHistoryRail"; source: hh.backdrop; visible: !hh.open; width: 44; radius: 22
        height: rcol.implicitHeight + 12; y: Math.round((hh.fullH - height) / 2)
        Column { id: rcol; x: 6; y: 6; spacing: 2
            RailBtn { objectName: "historyUnfold"; icon: "panel_left_open"; tip: "Open the conversation history"; onClicked: Store.homeHistory = true }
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
    }
}
