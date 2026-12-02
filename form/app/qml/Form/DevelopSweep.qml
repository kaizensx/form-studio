import QtQuick

// "This design changed since you looked", said once at the moment it happens: when a card's design gets a new
// revision while Home is open (an agent working in the background), a soft band of lighter tone sweeps across the
// picture, left to right over Theme.develop, its leading edge broken into small square cells. Monochrome, never a
// rainbow. Nothing is drawn at rest: the cells exist only during the sweep. Software and reduced motion: one soft
// cross-fade of light over the picture instead.
//     DevelopSweep { anchors.fill: picture; rev: card.p.head }
Item {
    id: ds
    property int rev: 0
    property string key: ""                   // the design: what was last seen is kept per design (Feel.seenRev), so a
                                              // card rebuilt by a refresh of Home still knows its picture changed
    enabled: false
    clip: true
    property real p: 0                        // 0..1 across
    property bool running: false
    readonly property bool plain: Theme.reduced || GraphicsInfo.api === GraphicsInfo.Software
    readonly property int cell: Theme.s2
    function check() {
        if (!key || rev <= 0) return
        var was = Feel.seenRev[key]
        if (was !== undefined && rev > was) go()
        if (was !== rev) { var m = Object.assign({}, Feel.seenRev); m[key] = rev; Feel.seenRev = m }
    }
    Component.onCompleted: check()
    onRevChanged: check()
    onKeyChanged: check()
    function go() { running = true; Feel.sweeps++; sweep.restart() }
    SequentialAnimation { id: sweep
        NumberAnimation { target: ds; property: "p"; from: 0; to: 1; duration: Theme.develop; easing.type: Easing.InOutCubic }
        ScriptAction { script: ds.running = false } }
    Accessible.ignored: true
    // software / reduced motion: a single soft wash that fades
    Rectangle { visible: ds.running && ds.plain; anchors.fill: parent; color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.08 : 0.1)
        opacity: 1 - ds.p }
    // the band, behind its edge
    Item {
        visible: ds.running && !ds.plain
        anchors.fill: parent
        readonly property real edge: ds.p * (ds.width + Theme.s12) - Theme.s4
        Rectangle { x: parent.edge - Theme.s12; width: Theme.s12; height: parent.height
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.alpha(Theme.lineBase, 0) }
                GradientStop { position: 1; color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.1 : 0.12) } } }
        // the leading edge in cells: each row's cell sits a little ahead or behind (a fixed hash, so nothing shimmers)
        Repeater {
            model: ds.running && !ds.plain ? Math.ceil(ds.height / ds.cell) : 0
            Rectangle { required property int index
                readonly property real off: ((index * 73 + 19) % 7) / 6 * ds.cell * 2
                x: Math.round((parent.edge + off) / ds.cell) * ds.cell; y: index * ds.cell; width: ds.cell; height: ds.cell
                color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.16 : 0.18) }
        }
    }
}
