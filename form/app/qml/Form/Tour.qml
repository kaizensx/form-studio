import QtQuick
import FormNative

// A tour of five places in the design window (wave T): a cyan ring around each and a pane of glass beside it with
// one sentence. It finds each place by its objectName, so it never changes the window it shows. While the agent is
// working the tour waits, and says so. A place that is folded away is described in the middle of the window instead.
Item {
    id: tour
    objectName: "tour"
    signal finished()
    property int i: 0
    readonly property var stops: [
        { target: "composer", title: "Talk to the agent", text: "Say what to make or change, in words, with a photo or a sketch. The agent works with Form Studio's tools and shows every step." },
        { target: "stageTabs", title: "The stages", text: "Design, Check, Make and Document: the same design, seen for what you are doing now. Hover one to see its key." },
        { target: "programPane", title: "The tree", text: "The design as its features, in order, each with its numbers and how each one is known. Click one to change it." },
        { target: "toolRibbon", title: "The tools", text: "Tools for the stage you are in: sketch, measure, section, fillet and more, each on the part itself. The eye at its end folds them to the right." },
        { target: "", title: "The palette", keys: "Ctrl+K", text: "Every command, every design and everything you wrote, found by a few letters. Tab searches inside notes, documents and conversations too." }
    ]
    readonly property var stop: stops[i]
    readonly property bool waiting: Store.chatBusy
    property rect r: Qt.rect(0, 0, 0, 0)
    function find(it, name) {
        if (!it || !it.visible) return null
        if (it.objectName === name && it.width > 0 && it.height > 0) return it
        var kids = it.children || []
        for (var k = 0; k < kids.length; k++) { var f = find(kids[k], name); if (f) return f }
        return null
    }
    function place() {
        var t = stop.target ? find(tour.Window.contentItem, stop.target) : null
        if (!t) { r = Qt.rect(0, 0, 0, 0); return }
        var p = t.mapToItem(tour, 0, 0)
        r = Qt.rect(p.x, p.y, t.width, t.height)
    }
    onIChanged: place()
    Component.onCompleted: place()
    onWidthChanged: place()
    onHeightChanged: place()
    Timer { interval: 400; repeat: true; running: true; onTriggered: tour.place() }        // panes fold and move
    readonly property bool found: r.width > 0

    Rectangle { anchors.fill: parent; color: Theme.alpha(Theme.plate, 0.18)
        MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: function (w) { w.accepted = true } } }
    Rectangle { objectName: "tourRing"; visible: tour.found
        x: tour.r.x - 6; y: tour.r.y - 6; width: tour.r.width + 12; height: tour.r.height + 12; radius: Theme.rMd + 4
        color: "transparent"; border.color: Theme.datum; border.width: 1.5
        Behavior on x { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
        Behavior on height { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } } }

    Glass {
        id: tip; objectName: "tourCard"
        width: 340; height: tc.implicitHeight + 36; radius: Theme.rPane
        // beside the place: right of it when there is room, else left, else under it; centred when it is not shown
        x: !tour.found ? (tour.width - width) / 2
           : tour.r.x + tour.r.width + 24 + width < tour.width - 16 ? tour.r.x + tour.r.width + 24
           : tour.r.x - 24 - width > 16 ? tour.r.x - 24 - width : Math.max(16, Math.min(tour.width - width - 16, tour.r.x))
        y: !tour.found ? (tour.height - height) / 2
           : Math.max(16, Math.min(tour.height - height - 16, (tour.r.x + tour.r.width + 24 + width < tour.width - 16 || tour.r.x - 24 - width > 16) ? tour.r.y + tour.r.height / 2 - height / 2 : tour.r.y + tour.r.height + 20))
        Behavior on x { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: Theme.base; easing.type: Easing.OutCubic } }
        Rectangle { anchors.fill: parent; radius: tip.radius; color: Theme.alpha(Theme.plate1, tip.blurred ? 0.84 : 0.94); border.color: Theme.alpha(Theme.datum, 0.4) }
        Column { id: tc; x: 20; y: 18; width: parent.width - 40; spacing: 8
            Txt { kind: "cap"; color: Theme.datum; text: (tour.i + 1) + " of " + tour.stops.length }
            Row { spacing: 10
                Txt { objectName: "tourTitle"; kind: "h3"; text: tour.stop.title }
                Kbd { visible: !!tour.stop.keys; keys: tour.stop.keys || ""; anchors.verticalCenter: parent.verticalCenter } }
            Txt { kind: "fine"; tone: 2; width: parent.width; lineHeight: 1.3
                text: tour.waiting ? "The agent is working. The tour goes on when it is done." : tour.stop.text + (!tour.found && tour.stop.target ? " (It is folded away now; it opens from the top bar.)" : "") }
            Item { width: parent.width; height: 30
                Btn { kind: "quiet"; small: true; text: "End the tour"; anchors.verticalCenter: parent.verticalCenter; onClicked: tour.finished() }
                Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                    Btn { small: true; kind: "quiet"; icon: "arrow_left"; visible: tour.i > 0; onClicked: tour.i-- }
                    Btn { objectName: "tourNext"; small: true; kind: "primary"; enabled: !tour.waiting
                        icon: tour.i < tour.stops.length - 1 ? "arrow_right" : "check"; text: tour.i < tour.stops.length - 1 ? "Next" : "Done"
                        onClicked: tour.i < tour.stops.length - 1 ? tour.i++ : tour.finished() } } } }
    }
}
