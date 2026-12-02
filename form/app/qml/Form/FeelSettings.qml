import QtQuick

// Settings › Appearance: the viewport's instruments and sound (Feel.qml). Every switch applies at once.
Column {
    id: fs
    width: parent ? parent.width : 0
    spacing: 26
    component Row2: Rectangle {
        id: rw
        property string title: ""
        property string text: ""
        default property alias control: slot.data
        width: fs.width; height: 62; radius: 16; color: Theme.glass
        Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - slot.width - 16; spacing: 3
            Txt { text: rw.title; font.weight: Theme.wMedium }
            Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: rw.text } }
        Item { id: slot; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
            width: childrenRect.width; height: childrenRect.height }
    }
    component Head: Column {
        id: hd
        property string title: ""
        property string sub: ""
        width: fs.width; spacing: 3
        Row { spacing: 10
            Txt { text: hd.title; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
            Txt { kind: "fine"; mono: true; tone: 3; text: "Applies at once"; anchors.verticalCenter: parent.verticalCenter } }
        Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860); visible: text !== ""; text: hd.sub }
    }
    Column { width: parent.width; spacing: 12
        Head { title: "Instruments"; sub: "What the viewport adds where precision is the point." }
        Row2 { objectName: "settingsMarkPicks"; title: "Mark picks"; text: "Where a measuring or selecting click landed, with the point in mm and its snap."
            Toggle { objectName: "markPicksToggle"; checked: Feel.markPicks; onToggled: function (on) { Feel.markPicks = on } } }
        Row2 { title: "Instrument cursor in Measure, Section and Sketch"; text: "Hairlines across the stage, a ruler in millimetres and the point under the pointer."
            Toggle { objectName: "instrumentCursorToggle"; checked: Feel.instrumentCursor; onToggled: function (on) { Feel.instrumentCursor = on } } }
        Row2 { title: "Sketch grid"; text: Feel.gridNear ? "Shown around the pointer, so the profile stays clean." : "Shown over the whole sketch plane."
            Seg { objectName: "gridNearSeg"; model: [{ value: true, text: "Around the pointer" }, { value: false, text: "Everywhere" }]
                value: Feel.gridNear; onPicked: function (v) { Feel.gridNear = v } } }
    }
    Column { width: parent.width; spacing: 12
        Head { title: "Sound"; sub: "Six short sounds, each with one meaning: a pick lands, done, the agent is waiting for you, a result needs a look, something failed, a release approved. Never for typing or hovering." }
        Row2 { objectName: "settingsSound"; title: "Sound"; text: Feel.sound === "off" ? "Off. Every sound has a visual twin, so nothing is lost." : Feel.sound === "subtle" ? "Quiet, under the room." : "At a normal level."
            Row { spacing: 8
                Btn { small: true; kind: "quiet"; icon: "play"; tip: "Play the six sounds"; visible: Feel.sound !== "off"; anchors.verticalCenter: parent.verticalCenter
                    onClicked: demo.restart() }
                Seg { objectName: "soundSeg"; model: [{ value: "off", text: "Off" }, { value: "subtle", text: "Subtle" }, { value: "full", text: "Full" }]
                    value: Feel.sound; onPicked: function (v) { Feel.sound = v; if (v !== "off") Feel.play("tick") } } } }
        Row2 { visible: Feel.sound !== "off"; title: "Done and waiting only in the background"; text: "A build that finishes or a question for you sounds only while you are in another window."
            Toggle { objectName: "soundAwayToggle"; checked: Feel.soundAway; onToggled: function (on) { Feel.soundAway = on } } }
    }
    // the demo: each sound once, a beat apart (done and look play here even in the foreground)
    property int _i: 0
    Timer { id: demo; interval: 650; repeat: true
        onRunningChanged: if (running) fs._i = 0
        onTriggered: {
            var k = ["tick", "done", "look", "review", "fail", "released"][fs._i++]
            if (!k) { stop(); return }
            var away = Feel.soundAway; Feel.soundAway = false; Feel.play(k); Feel.soundAway = away
        } }
}
