import QtQuick
import QtQuick.Controls
import "F.js" as F
import "DesignSteps.js" as Steps

// The workspace while a design is being made, before the agent has created it. One composition in the middle of the
// free stage, in two acts:
//
//   before there is geometry   the bench (DesignBench.qml): the mark's datum on a drawing's origin; once the brief
//                              states a size, the envelope plotted from it with its dimensions, and what the contract
//                              will check as chips. Under it the step being taken, large, over a scale that moves as
//                              the agent writes, and the live plan (DesignPlan.qml): done steps ticked, the current
//                              one lit, a failed one with its reason and Retry.
//   once stages arrive         the real part, as the kernel builds it: each stage grows in over the one before
//                              (Viewport's build-up), a scan line passes over it with the feature's name, the camera
//                              turns slowly round it, the cue names the feature in large type and the plan stands in
//                              a pane at the side. When the design is saved the camera comes home and the workspace
//                              takes over in place.
//
// Every word and line is from the run: the agent's calls and their results, the brief's contract, the kernel's
// stages. Nothing counts on its own and nothing is predicted. The design is attached the moment it exists
// (Store.follow opens it); concepts open their own view. A conversation opened from the list that has made no design
// yet lands here too (Store.convNoDesign): it says so and offers to go on, never the Home question.
Item {
    id: dz
    objectName: "designingView"
    readonly property var me: Store.chatItems.filter(function (e) { return e.t === "user" })
    readonly property var first: me.length ? me[me.length - 1] : null
    readonly property var pics: first && first.attachments ? first.attachments : []
    readonly property bool done: !Store.chatBusy && (Store.convNoDesign || Store.chatItems.some(function (e) { return e.t === "end" || e.t === "error" }))
    // Start blank: nothing asked yet, nothing on the plate
    readonly property bool empty: Store.blankCanvas && dz.me.length === 0 && !Store.chatBusy

    // ── the run, as steps (DesignSteps.js) ──
    // the stages this build has drawn, in order
    readonly property var built: { var b = Store.building, out = []
        for (var i = 0; b && i < Store.stageLog.length; i++) { var e = Store.stageLog[i]
            if (e.draft === b.draft && !out.some(function (o) { return o.at === e.at })) out.push({ at: e.at, label: e.label || e.feature }) }
        return out }
    readonly property var rows: Steps.rows(Store.chatItems, Store.chatTools, Store.chatLive, Store.chatBusy, Store.chatAsking, built, Store.building ? Store.building.at : 0)
    // The plan's rows are kept in step with the run, row by row: a step that changes state is the same row.
    ListModel { id: plan }
    property bool filled: false              // the rows of a run that was already under way are simply there; later ones arrive
    onRowsChanged: sync()
    Timer { id: fill; interval: 0; onTriggered: dz.filled = true }
    Component.onCompleted: { sync(); ready = true }
    function sync() {
        var rs = dz.rows, i
        for (i = 0; i < rs.length; i++) {
            if (i >= plan.count) { plan.append(rs[i]); continue }
            var o = plan.get(i), r = rs[i]
            if (o.key !== r.key || o.label !== r.label || o.st !== r.st || o.why !== r.why || o.hint !== r.hint || o.n !== r.n) plan.set(i, r)
        }
        if (plan.count > rs.length) plan.remove(rs.length, plan.count - rs.length)
        if (!filled) fill.restart()
    }
    readonly property string retryKey: { for (var i = rows.length - 1; i >= 0; i--) if (rows[i].st === "failed") return rows[i].key; return "" }
    function liveLine() {
        if (Store.chatAsking) return "Waiting for your answer"
        if (!Store.chatBusy) return dz.done ? (Store.convConcepts.length ? "Concepts are ready: pick one, or open them below"
                                                 : Store.convNoDesign ? "This conversation has not made a design yet" : "The agent answered without creating a design") : "Starting the agent"
        return Steps.current(dz.rows) || "Thinking it through"
    }
    // what the brief's contract will check (the newest design_brief result of this run: form/cite.py brief_requirements)
    readonly property var brief: { var it = Store.chatItems, t = Store.chatTools
        for (var i = it.length - 1; i >= 0; i--) { var e = it[i]
            if (e.t === "user") break
            if (e.t === "tool") { var r = t[e.id]; if (r && r.brief && r.brief.length) return r.brief } }
        return [] }
    readonly property var envelope: { for (var i = 0; i < brief.length; i++) if (brief[i].size) return brief[i]; return null }
    // how much the agent has written in this run, in characters (thinking, words, code): the scale under the line moves by it
    property real written: 0
    property int _chars: 0
    Connections { target: Store
        function onChatLiveChanged() { var c = Store.chatLive ? (Store.chatLive.chars || 0) : 0
            if (c > dz._chars) dz.written += c - dz._chars; else if (c < dz._chars) dz.written += c
            dz._chars = c }
        function onStageSettlingChanged() { if (Store.stageSettling) dz.comeHome() } }

    // the stages of the design as they build (Store.showStage), before it is saved
    readonly property bool staged: !!Store.building && !Store.building.project
    // The free stage, as in a workspace: the part stands on the bar's centre line (the window's) whenever there is room
    // on both sides of it (at least 60 % of the free width, left of the plan once stages arrive); else in the middle.
    // Once the conversation is the column on the left (Main.qml: it outgrew the panel under the stage), the stage
    // begins right of it and its centre line is the middle of what is left, as in a workspace.
    readonly property bool col: Store.talkCol > 0
    readonly property real freeL: col ? Store.talkCol + 40 : 40
    readonly property real freeR: width - (staged ? Theme.paneW + Theme.edge + 20 : 40)
    readonly property real axisX: col ? (freeL + freeR) / 2 : Store.barX + Store.barW / 2
    readonly property real halfW: Math.min(axisX - freeL, freeR - axisX)
    readonly property bool centred: 2 * halfW >= 0.6 * (freeR - freeL)
    readonly property real stageL: centred ? axisX - halfW : freeL
    readonly property real stageR: centred ? axisX + halfW : freeR
    // The middle of the free stage: what stands on the stage (the composition while the agent works, the key light, the
    // blank canvas, the cue) is centred on it. It glides when the stage changes (the column arrives or folds).
    readonly property real midX: (stageL + stageR) / 2
    property bool ready: false
    property real cx: midX
    Behavior on cx { enabled: dz.ready && !Theme.reduced; NumberAnimation { duration: 340; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
    // above the conversation: the panel under the stage while it is one, the foot of the window once it is a column
    property real floorY: Math.min(height, Store.barY)
    Behavior on floorY { enabled: dz.ready && !Theme.reduced; NumberAnimation { duration: 340; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
    // how much room the composition has, and so how large it is set: 0 a low stage (no bench), 1 a laptop (`snug`: a
    // smaller bench and a shorter plan while the conversation's panel takes the foot), 2 a large display
    readonly property real freeH: Math.min(height, Store.barY) - Theme.paneTop
    readonly property int tier: freeH >= 860 && stageR - stageL >= 1000 ? 2 : freeH >= 400 ? 1 : 0
    readonly property bool snug: tier === 1 && freeH < 540
    readonly property real colW: Math.max(240, Math.min(stageR - stageL - 2 * Theme.s10, tier === 2 ? 760 : 560))
    onStageLChanged: dvp.layoutChanged(); onStageRChanged: dvp.layoutChanged()      // a view panned or zoomed goes back to the middle when the stage changes
    // the room: what the panes of this screen blur
    Item { id: studio; anchors.fill: parent
    Viewport { id: dvp; objectName: "designingViewport"; anchors.fill: parent; lite: false; interactive: true; showDims: false; showCompanions: false
        showOrigin: dz.staged                    // the floor's cross belongs to a part; before there is one the bench stands here
        floorGrid: Store.floorGrid; insetTop: Theme.paneTop + 4; insetLeft: dz.stageL; insetRight: dz.width - dz.stageR
        insetBottom: Math.max(60, dz.height - (dz.staged ? stageCap.y - 10 : Store.barY) + 26)
        Component.onCompleted: { setModel(null); setView("iso", false); Store.stageViewer = dvp; Store.backdrop = studio }
        Component.onDestruction: if (Store.stageViewer === dvp) Store.stageViewer = null }
    Room { anchors.fill: parent; wall: false; poolK: 0 }
    }
    // the key light: it breathes while the agent thinks, and narrows and warms once stages arrive
    Room { objectName: "designingLight"; anchors.fill: parent; wall: false; vignetteK: 0; poolX: dz.cx / Math.max(1, dz.width); poolY: dz.staged ? 0.5 : 0.46
        poolW: dz.staged ? 640 : 900; poolH: dz.staged ? 300 : 380; poolK: Theme.dark ? (dz.staged ? 0.11 : 0.06) : (dz.staged ? 0.5 : 0.3); breathe: !dz.staged
        Behavior on poolW { NumberAnimation { duration: Theme.move(600); easing.type: Easing.InOutQuad } }
        Behavior on poolK { NumberAnimation { duration: 600; easing.type: Easing.InOutQuad } } }

    // ── the camera turns slowly round the part while it builds ──
    // It eases up to its speed and down again; a hand on the view takes the camera for the rest of the build. When the
    // design is saved (Store.stageSettling) it comes home to the view the workspace opens in, the short way round,
    // and only then does the workspace take over: the part does not jump. Reduce Motion: the camera stays where it is.
    property bool took: false                // the person turned the view themselves
    property bool homing: false
    readonly property bool turning: staged && Store.chatBusy && !Theme.reduced && !took && !homing && !Store.stageSettling
    property real turnV: turning ? 4 : 0     // degrees per second
    Behavior on turnV { NumberAnimation { duration: 900; easing.type: Easing.InOutSine } }
    FrameAnimation { running: dz.turnV > 0.02 && !dz.homing && dz.visible; onTriggered: { dvp.tween = false; dvp.az += frameTime * dz.turnV } }
    onStagedChanged: if (!staged) took = false
    Binding { target: Store; property: "stageOrbit"; value: dz.staged && !Theme.reduced && !dz.took }
    Connections { target: dvp; function onTouched() { dz.took = true } }
    function comeHome() {
        var d = (-34 - dvp.az) % 360
        if (d > 180) d -= 360; else if (d < -180) d += 360
        if (took || Theme.reduced || Math.abs(d) < 0.5) { Store.stageSettling = false; return }
        homing = true; dvp.tween = false
        home.from = dvp.az; home.to = dvp.az + d; home.duration = Math.max(260, Math.min(1100, Math.abs(d) * 9))
        home.restart()
    }
    NumberAnimation { id: home; target: dvp; property: "az"; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMove
        onFinished: { dz.homing = false; Store.stageSettling = false } }
    Component.onDestruction: { Store.stageOrbit = false; Store.stageSettling = false }

    // ── a stage lands: a scan line passes down over the part, carrying the feature's name ──
    // Worked out once per stage (the part's box on screen, eight points); then one number animates. Not with Reduce Motion.
    Item {
        id: scan; anchors.fill: parent; z: 5; visible: sweep.running
        property real t: 0
        property real bx: 0
        property real by: 0
        property real bw: 0
        property real bh: 0
        property int at: 0
        property string label: ""
        readonly property real k: t < 0.12 ? t / 0.12 : t > 0.78 ? (1 - t) / 0.22 : 1
        function fire() {
            if (Theme.reduced || !dz.staged || !Store.building) return
            var b = dvp.bounds, x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9
            for (var i = 0; i < 8; i++) {
                var q = dvp._px(Qt.vector3d(i & 1 ? b.hi.x : b.lo.x, i & 2 ? b.hi.y : b.lo.y, i & 4 ? b.hi.z : b.lo.z))
                if (!q) return
                x0 = Math.min(x0, q.x); x1 = Math.max(x1, q.x); y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y)
            }
            bx = x0 - 18; by = y0 - 6; bw = x1 - x0 + 36; bh = y1 - y0 + 12
            label = (Store.building.at < 10 ? "0" : "") + Store.building.at + "  " + String(Store.building.label || "").toUpperCase()
            sweep.restart()
        }
        NumberAnimation { id: sweep; target: scan; property: "t"; from: 0; to: 1; duration: 640; easing.type: Easing.InOutSine }
        Timer { id: scanDue; interval: 150; onTriggered: scan.fire() }       // once the stage's own edges are traced
        Connections { target: Store; function onBuildingChanged() { var b = Store.building
            if (b && !b.project && b.at !== scan.at) { scan.at = b.at; scanDue.restart() } else if (!b) scan.at = 0 } }
        Item { x: Math.round(scan.bx); y: Math.round(scan.by + scan.t * scan.bh); width: Math.round(scan.bw); height: 1; opacity: scan.k
            Rectangle { y: -30; width: parent.width; height: 30
                gradient: Gradient { GradientStop { position: 0; color: Theme.alpha(Theme.datum, 0) } GradientStop { position: 1; color: Theme.alpha(Theme.datum, 0.13) } } }
            Rectangle { anchors.fill: parent; color: Theme.datum; Glow { blur: 10; strength: 0.7 } }
            // the feature's name rides on a small solid tag: it reads over the part, the floor and the line's own glow
            Rectangle { objectName: "scanTag"; x: parent.width + 6; y: -Math.round(height / 2); width: scanLabel.implicitWidth + 14; height: scanLabel.implicitHeight + 6
                radius: height / 2; color: Theme.alpha(Theme.glassSolid, 0.9); border.width: 1; border.color: Theme.rule2
                Txt { id: scanLabel; objectName: "scanLabel"; x: 7; anchors.verticalCenter: parent.verticalCenter; mono: true; kind: "fine"; color: Theme.datum; wrapMode: Text.NoWrap
                    font.letterSpacing: 1.2; font.weight: Theme.wMedium; text: scan.label } } }
    }

    // ── before there is geometry: the composition in the middle of the free stage ──
    // When a part stands behind it all the same (a design being rewritten builds over the saved one, a run that goes
    // on after its build stopped leaves the last stage drawn), the words get a pane: the room blurred under a veil of
    // the solid pane, so the step reads over a light part and a dark one, in either theme.
    Glass {
        id: stateBack; objectName: "designingBacking"; source: studio; radius: 30; legible: Theme.dark ? 0.72 : 0.55
        readonly property bool over: !!dvp.model && dvp.model.mesh && dvp.model.mesh.length > 0
        readonly property int pad: 24
        rest: over && state.visible ? state.opacity : 0; visible: opacity > 0.01
        width: Math.min(state.width + 2 * pad, dz.width - 2 * Theme.edge); height: state.height + 2 * pad
        x: Math.round(state.x + (state.width - width) / 2); y: Math.round(state.y - pad)
    }
    Column {
        id: state; objectName: "designingState"; visible: !dz.empty && opacity > 0.01
        opacity: dz.staged ? 0 : 1; Behavior on opacity { NumberAnimation { duration: Theme.cross } }
        width: Math.round(dz.colW); x: Math.round(dz.cx - width / 2); spacing: 0
        // It stands in the middle of what is free, measured with the plan at its full height: steps that arrive never move it.
        readonly property real want: height - ledger.height + ledger.maxRows * ledger.rowH
        property real topY: Math.round(Theme.paneTop + Math.max(dz.tier === 0 ? 4 : 12, (dz.floorY - Theme.s4 - Theme.paneTop - want) / 2))
        Behavior on topY { enabled: dz.ready && dz.filled && !Theme.reduced; NumberAnimation { duration: Theme.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        y: topY
        DesignBench { id: bench; objectName: "designingBench"; anchors.horizontalCenter: parent.horizontalCenter; visible: dz.tier > 0
            k: dz.tier === 2 ? 1.5 : dz.snug ? 0.85 : 1; live: Store.chatBusy; opacity: dz.done ? 0.5 : 1
            size: dz.envelope ? dz.envelope.size : null; how: dz.envelope ? dz.envelope.how : "specified" }
        Item { width: 1; height: dz.tier === 2 ? Theme.s10 : dz.snug ? Theme.s6 : Theme.s8; visible: bench.visible }
        // DESIGNING  0:42 — the caption stands on the centre line; the clock hangs off its right, so it never pulls it aside
        Item { anchors.horizontalCenter: parent.horizontalCenter; width: cap.implicitWidth; height: cap.implicitHeight
            Txt { id: cap; kind: "cap"; color: Theme.datum; objectName: "designingCaption"; wrapMode: Text.NoWrap; text: dz.done ? (Store.convConcepts.length ? "Concepts made" : "No design yet") : "Designing" }
            Txt { objectName: "designingClock"; visible: Store.chatBusy && Store.chatSeconds >= 1; mono: true; kind: "fine"; tone: 3; wrapMode: Text.NoWrap
                anchors.left: cap.right; anchors.leftMargin: 10; anchors.baseline: cap.baseline
                text: Math.floor(Store.chatSeconds / 60) + ":" + (Store.chatSeconds % 60 < 10 ? "0" : "") + Math.floor(Store.chatSeconds % 60) } }
        Item { width: 1; height: Theme.s2 }
        // the step being taken, large; a new step comes up out of a short fade
        Txt { id: line; objectName: "designingLine"; anchors.horizontalCenter: parent.horizontalCenter; horizontalAlignment: Text.AlignHCenter
            kind: dz.done ? (dz.tier === 2 ? "h1" : "h2") : dz.tier === 2 ? "hero" : dz.tier === 1 ? "h1" : "h2"; text: dz.liveLine()
            width: Math.min(implicitWidth, state.width); wrapMode: dz.done ? Text.WordWrap : Text.NoWrap; elide: Text.ElideRight; maximumLineCount: 2
            onTextChanged: if (dz.ready && dz.filled) turn.restart()
            NumberAnimation { id: turn; target: line; property: "opacity"; from: 0.25; to: 1; duration: Theme.cross; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Item { width: 1; height: Theme.s3; visible: tape.visible }
        // the scale: a window on a tape that runs as the agent writes (its thinking, its words, the design's code)
        Item { id: tape; objectName: "designingTape"; visible: Store.chatBusy; anchors.horizontalCenter: parent.horizontalCenter; width: 201; height: 9; clip: true
            property real run: Theme.reduced ? 0 : dz.written / 14          // px
            Behavior on run { enabled: dz.ready; NumberAnimation { duration: 460 } }
            Row { x: -(tape.run % 40) - 40; spacing: 7; height: parent.height
                Repeater { model: 37
                    Rectangle { required property int index; width: 1; height: index % 5 === 0 ? 7 : 4; y: parent.height - height
                        color: Theme.alpha(Theme.lineBase, index % 5 === 0 ? 0.42 : 0.24) } } }
            Rectangle { width: 1; height: parent.height; color: Theme.rule3 }
            Rectangle { x: parent.width - 1; width: 1; height: parent.height; color: Theme.rule3 }
            Rectangle { x: 100; width: 1; height: parent.height; color: Theme.datum } }
        // a conversation whose designs were all moved to the trash says so, rather than pretending it made none
        Item { width: 1; height: Theme.s2; visible: trashed.visible }
        Txt { id: trashed; visible: dz.done && Store.convNoDesign && Store.designsHere.length > 0; kind: "body"; tone: 2; width: Math.min(parent.width, 460); wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            anchors.horizontalCenter: parent.horizontalCenter
            text: Store.designsHere.length === 1 ? "Its design, “" + Store.designsHere[0].name + "”, is in the trash (.trash in your projects folder)."
                : F.plural(Store.designsHere.length, "design") + " it made are in the trash (.trash in your projects folder)." }
        // what the contract will check: the brief's requirements as the kernel read them, each with how it is known
        Item { width: 1; height: Theme.s4; visible: chips.visible }
        Row { id: chips; objectName: "designingChips"; anchors.horizontalCenter: parent.horizontalCenter; spacing: 6; visible: reqs.length > 0 && !dz.done
            readonly property var names: ({ bbox: "Size", extent: "Extent", volume: "Volume", part_count: "Parts", face_count: "Faces", hole_count: "Holes",
                                            cylinder: "Diameter", bolt_circle: "Bolt circle", pattern: "Pattern", min_wall: "Wall", thread: "Thread" })
            // the size is on the bench when there is one; the rest are chips, as many as the stage is wide
            readonly property var reqs: dz.brief.filter(function (r) { return !(r.size && bench.visible) })
            readonly property int room: dz.colW >= 700 ? 4 : dz.colW >= 520 ? 3 : 2
            Repeater { model: chips.reqs.slice(0, chips.room)
                Rectangle { id: chip; objectName: "reqChip"; required property var modelData; required property int index
                    height: 26; radius: 13; color: Theme.washHover; border.color: Theme.rule2; width: inner.width + 22
                    Accessible.name: (chips.names[modelData.kind] || modelData.kind) + ": " + modelData.text + ", " + modelData.how
                    property real k: 0
                    opacity: k; transform: Translate { y: (1 - chip.k) * Theme.shift(4) }
                    SequentialAnimation { running: true
                        PauseAnimation { duration: chip.index * Theme.stagger }
                        NumberAnimation { target: chip; property: "k"; to: 1; duration: Theme.pop; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
                    Row { id: inner; x: 11; spacing: 7; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: 5; height: 5; radius: 2.5; color: Theme.evidence(chip.modelData.how); anchors.verticalCenter: parent.verticalCenter }
                        Ev { text: chips.names[chip.modelData.kind] || chip.modelData.kind; anchors.verticalCenter: parent.verticalCenter }
                        Txt { kind: "fine"; tone: 1; color: Theme.ink; wrapMode: Text.NoWrap; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, chips.room > 2 ? 150 : 190); text: chip.modelData.text } } } }
            Txt { visible: chips.reqs.length > chips.room; kind: "fine"; tone: 3; wrapMode: Text.NoWrap; anchors.verticalCenter: parent.verticalCenter; leftPadding: 4
                text: "+" + (chips.reqs.length - chips.room) } }
        Item { width: 1; height: dz.tier === 0 ? Theme.s3 : Theme.s5 }
        // the live plan
        // as wide as its words, so the list is centred as a whole under the line (its marks stay in one column);
        // it widens smoothly when a longer step arrives
        DesignPlan { id: ledger; objectName: "designingLedger"; anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(Math.min(Math.max(ledger.natural, 120), ledger.wideW, parent.width))
            Behavior on width { enabled: dz.ready && dz.filled && !Theme.reduced; NumberAnimation { duration: Theme.cross; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            steps: plan; maxRows: (dz.tier === 2 ? 7 : dz.tier === 1 && !dz.snug ? 5 : 3) + (dz.done ? 3 : 0); ended: dz.done; retryKey: dz.retryKey; arrive: dz.filled }
        Item { width: 1; height: Theme.s5; visible: dz.done }
        // the way back to what this conversation made: its concepts waiting for a pick and its designs, always in
        // reach from here (owner feedback 12-05: "no way found to return to the designs")
        Row { id: wayBack; objectName: "designingWayBack"; anchors.horizontalCenter: parent.horizontalCenter; spacing: 8
            visible: !Store.chatBusy && (Store.convConcepts.length > 0 || Store.liveDesignsHere.length > 0)
            Repeater { model: Store.convConcepts
                Btn { required property var modelData; objectName: "designingConcepts"; kind: "primary"; icon: "layout_grid"
                    text: "Show the concepts" + (Store.convConcepts.length > 1 ? " · " + modelData.name : "")
                    tip: "The concepts of " + modelData.name + ": look at each, pick one or ask for a mix"; onClicked: Store.openConcepts(modelData.id) } }
            Repeater { model: Store.liveDesignsHere
                Btn { required property var modelData; objectName: "designingOpenDesign"; icon: "box"; text: "Open " + modelData.name
                    tip: "Open this design of the conversation"; onClicked: Store.open(modelData.project, "conv") } } }
        Item { width: 1; height: Theme.s3; visible: wayBack.visible && dz.done }
        Row { id: ends; objectName: "designingEnds"; anchors.horizontalCenter: parent.horizontalCenter; visible: dz.done; spacing: 8
            Btn { objectName: "designingContinue"; kind: "primary"; icon: "message_square"; text: "Continue the conversation"; visible: Store.chatReady && Store.convId !== ""
                tip: "Say what to make; it appears here as it is built"; onClicked: { Store.talkOpen = true; Store.chatFocus++ } }
            Btn { objectName: "designingHome"; icon: "arrow_left"; text: "Back to Home"; onClicked: Store.leaveDesigning() }
            Btn { kind: Store.convId !== "" && Store.chatReady ? "quiet" : "primary"; icon: "square_dashed"; text: "Start from a block"; tip: "A rounded block with its width, depth, height and corners as sliders, no agent needed"
                onClicked: run(function () { return Store.startBlock("") }) } }
    }

    // the cue while the stages arrive: the build's lower third above the bar, as in the workspace. A new design does
    // not say what comes next (the agent is still writing it), so only what was built before is named.
    Item {
        id: stageCap; objectName: "stageCaption"; z: 6
        readonly property string caption: Store.buildingText
        function before() {
            var b = Store.building
            for (var i = Store.stageLog.length - 1; b && i >= 0; i--) { var e = Store.stageLog[i]; if (e.draft === b.draft && e.at === b.at - 1) return e.label || "" }
            return "" }
        width: Math.round(dz.col ? Math.max(360, Math.min(600, dz.stageR - dz.stageL)) : Math.max(360, Store.barW)); x: Math.round(dz.col ? dz.midX - width / 2 : Store.barX + (Store.barW - width) / 2)
        height: stageLedger.height; y: Math.round(Store.barY - height - Math.max(26, Math.min(116, dz.height * 0.129)))     // the lower third, as in a workspace
        onXChanged: stageLedger.place(); onYChanged: stageLedger.place()
        opacity: dz.staged ? 1 : 0; visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: dz.staged ? Theme.base : 420 } }
        Cue { id: stageLedger; width: parent.width; pulse: true; source: studio
            label: Store.building ? Store.building.label : ""; at: Store.building ? Store.building.at : 0; of: Store.building ? Store.building.of : 0
            before: stageCap.before() }
    }
    // the plan beside the part while it builds: the same rows, in a pane
    Glass {
        id: dprog; objectName: "designingProgram"; source: studio; z: 6; legible: Theme.dark ? 0.72 : 0.55     // it stands over the turning part
        width: Theme.paneW; radius: Theme.rPane; x: dz.width - Theme.edge - width; y: Theme.paneTop
        readonly property int fit: Math.max(3, Math.floor((dz.height - Theme.paneTop - Theme.edge - 64) / side.rowH))
        height: 52 + side.height + 12
        opacity: dz.staged && plan.count > 0 ? 1 : 0; visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: Theme.base } }
        Txt { id: dpt; x: 18; y: 6 + (40 - height) / 2; text: "Plan"; font.weight: Theme.wSemi; font.pixelSize: 14; font.letterSpacing: -0.15 }
        Txt { anchors.right: parent.right; anchors.rightMargin: 18; anchors.baseline: dpt.baseline; mono: true; font.pixelSize: 11; font.weight: Theme.wMedium; font.letterSpacing: 1.5; font.capitalization: Font.AllUppercase; color: Theme.datum
            text: Store.building && Store.building.of > 1 ? Store.building.at + " of " + Store.building.of : "building" }
        DesignPlan { id: side; x: 16; y: 50; width: parent.width - 32; steps: plan; maxRows: Math.min(12, dprog.fit); ended: dz.done; retryKey: dz.retryKey; arrive: dz.filled }
    }

    // Model it by hand: the first profile is drawn here, on a plane of the empty floor (SketchOnPart.qml)
    SketchOnPart { id: dsketch; anchors.fill: parent; z: 4; vp: dvp; source: studio
        capX: Math.round(dz.stageL); capY: Theme.paneTop; capMax: Math.max(240, dz.stageR - dz.stageL)
        midX: dz.midX; footY: Math.min(dz.height - Theme.edge, Store.barY - Theme.gap)
        Component.onCompleted: Store.sketchHost = dsketch
        Component.onDestruction: if (Store.sketchHost === dsketch) Store.sketchHost = null }

    // the blank canvas: the empty studio floor and the ways to put something on it
    Column {
        objectName: "blankCanvas"; visible: dz.empty && !dsketch.on
        x: Math.round(dz.midX - width / 2); y: Math.round((parent.height - height) / 2 - 70); spacing: 12; width: Math.min(dz.stageR - dz.stageL - 80, 620)
        Txt { kind: "cap"; color: Theme.datum; anchors.horizontalCenter: parent.horizontalCenter; text: "Blank canvas" }
        Txt { kind: "h2"; anchors.horizontalCenter: parent.horizontalCenter; horizontalAlignment: Text.AlignHCenter; width: parent.width
            text: "Nothing here yet" }
        Txt { kind: "body"; tone: 2; anchors.horizontalCenter: parent.horizontalCenter; horizontalAlignment: Text.AlignHCenter; width: parent.width; wrapMode: Text.WordWrap
            text: Store.chatReady ? "Say what goes here in the bar below, draw it, or bring a part you have."
                                  : "Draw it, bring a part you have, or start from a block you shape with sliders. Connect an agent (“Connect an agent” by the prompt) to describe it in words." }
        Item { width: 1; height: 4 }
        Row { anchors.horizontalCenter: parent.horizontalCenter; spacing: 8
            Btn { objectName: "blankByHand"; kind: "primary"; icon: "cuboid"; text: "Model it by hand"; tip: "Draw a profile, dimension it and extrude it: a design in code, no agent needed"
                onClicked: Store.openSheet("handsketch", { mode: "new", plane: { datum: "XY", offset: 0 } }) }
            Btn { objectName: "blankSketch"; icon: "pen_tool"; text: "Sketch it"; onClicked: Store.openSheet("sketch") }
            Btn { objectName: "blankImport"; icon: "import"; text: "Import a part or project"; onClicked: Store.openSheet("import") }
            Btn { objectName: "blankBlock"; icon: "cuboid"; text: "Start from a block"; tip: "A rounded block with its width, depth, height and corners as sliders, no agent needed"
                onClicked: run(function () { return Store.startBlock("") }) }
            Btn { kind: "quiet"; icon: "arrow_left"; text: "Home"; onClicked: Store.home() } }
    }

    // what you gave it, kept in view: the photo, the sketch, the part
    Row {
        visible: dz.pics.length > 0; anchors.left: parent.left; anchors.top: parent.top; anchors.topMargin: 84; spacing: 8
        anchors.leftMargin: dz.col ? Store.talkCol + Theme.gap : Theme.edge        // right of the conversation column once there is one
        Txt { kind: "cap"; text: "Working from"; anchors.verticalCenter: parent.verticalCenter; rightPadding: 4 }
        Repeater { model: dz.pics.slice(0, 5)
            Rectangle { required property var modelData; readonly property bool pic: modelData.kind === "image"
                width: pic ? 64 : wl.implicitWidth + 40; height: pic ? 64 : 32; radius: Theme.rMd; color: Theme.plate2; border.color: Theme.rule2; clip: !pic; anchors.verticalCenter: parent.verticalCenter
                RoundImage { visible: parent.pic; anchors.fill: parent; anchors.margins: 1; radius: Theme.rMd - 1; sourceSize.width: 160
                    source: parent.pic && Store.convId ? Store.attachmentUrl(parent.modelData.file) : "" }
                Icon { visible: !parent.pic; x: 10; size: 13; color: Theme.ink2; anchors.verticalCenter: parent.verticalCenter
                    name: parent.modelData.kind === "sketch" ? "pen_tool" : parent.modelData.kind === "cad" ? "cuboid" : "file_text" }
                Txt { id: wl; visible: !parent.pic; x: 30; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap
                    text: parent.modelData.kind === "sketch" ? "Sketch" : parent.modelData.name } } }
    }
}
