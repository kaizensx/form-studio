pragma Singleton
import QtQuick
import QtCore
import FormNative

// How the interface answers: the viewport's instruments, sound, and the one control the work waits on.
// (docs/plans/2026-11-30-horizonx-ideas.md: pick mark, instrument cursor, local sketch grid, sound, waiting ring.)
// Every switch is remembered between runs (Settings › Appearance › Instruments and Sound).
QtObject {
    id: feel
    // ── the viewport's instruments ──
    property bool markPicks: true            // a measured burst where a pick landed (PickMark.qml)
    property bool instrumentCursor: true     // hairlines, a ruler in mm and the snap word in Measure, Section and Sketch
    property bool gridNear: true             // the sketch grid shows around the pointer (false: everywhere)
    property string scaleObject: ""          // a familiar object beside the part: "" | card | coin | aa | hand (ScaleObject.qml)
    // ── sound: off by default; six meanings (scripts/make_sounds.py) ──
    property string sound: "off"             // off | subtle | full
    property bool soundAway: true            // done and look only when the window is in the background
    property bool soundOffered: false        // first run offered sound once
    property Settings _mem: Settings { category: "feel"
        property alias markPicks: feel.markPicks; property alias instrumentCursor: feel.instrumentCursor
        property alias gridNear: feel.gridNear; property alias scaleObject: feel.scaleObject; property alias sound: feel.sound; property alias soundAway: feel.soundAway
        property alias soundOffered: feel.soundOffered }

    // the last time each kind played: one per kind per 120 ms, so a burst is one sound
    property var _last: ({})
    property string lastSound: ""            // what the last play() asked for (journeys read it; under test nothing plays)
    function play(kind) {
        if (sound === "off") return false
        if ((kind === "done" || kind === "look") && soundAway && Qt.application.state === Qt.ApplicationActive) return false
        var now = Date.now()
        if (now - (_last[kind] || 0) < 120) return false
        var l = Object.assign({}, _last); l[kind] = now; _last = l
        lastSound = kind
        return Bridge.playSound(kind, sound === "subtle")
    }

    // done: the agent's turn ends (a build, a reply); the other meanings are played where they happen (toasts: fail;
    // waiting ring: look; a new review in a mode: review; an approval: released; a pick or a detent: tick)
    property var _turn: Connections { target: Store; function onChatBusyChanged() { if (!Store.chatBusy) feel.play("done") } }

    // ── waiting on you: at most one control in the window shows the ring (Waiting.qml) ──
    // A control claims it with its own key while the work is stopped on it, and lets it go when answered. The newest
    // claim wins; letting go of a key that is not the owner changes nothing.
    property string waitingOn: ""
    property var _waits: []
    function claimWait(key) { if (!key) return; _waits = _waits.filter(function (k) { return k !== key }).concat([key]); waitingOn = key; play("look") }
    function releaseWait(key) { _waits = _waits.filter(function (k) { return k !== key }); waitingOn = _waits.length ? _waits[_waits.length - 1] : "" }

    // ── a file dragged over the window (DragWatch.qml and the drop areas report it; EdgeLamp.qml reads it) ──
    property bool dragging: false
    property point dragAt: Qt.point(0, 0)        // window pixels
    property var _dragOff: Timer { interval: 120; onTriggered: feel.dragging = false }
    function dragMove(item, x, y) { var p = item.mapToItem(null, x, y); dragAt = Qt.point(p.x, p.y); dragging = true; _dragOff.stop() }
    function dragEnd() { _dragOff.restart() }        // a drag that moves from one drop area to the next stays on

    // ── the revision each design's Home picture last showed (DevelopSweep.qml), for this run ──
    property var seenRev: ({})
    property int sweeps: 0                   // how many sweeps ran (journeys read it)

    // ── the appearance cross-fade (AppearanceFade.qml): while it runs, colour Behaviors may skip their own fade ──
    property bool switching: false
}
