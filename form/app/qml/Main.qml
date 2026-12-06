import QtQuick
import QtQuick.Window
import QtCore
import Form
import FormNative

// Form Studio — the window (Lightdesk). One room: Home is where a design starts; a workspace is the 3D view edge to
// edge with every control a pane of glass over it, and the conversation one bar under the part.
Window {
    id: win
    property string startProject: ""
    property string startStage: ""
    property bool headless: false
    readonly property bool mac: Bridge.platform === "darwin"
    readonly property bool full: visibility === Window.FullScreen
    // a workspace fills the window with its 3D view; Home and the first run stand in the window's own room
    readonly property bool plates: Store.screen === "work" || Store.screen === "designing"
    visible: true; color: Theme.frame
    // macOS draws the window title over our own top bar (the title bar is see-through), so it stays empty there;
    // the Dock, the app menu and Mission Control still say Form Studio. Windows and Linux show it in their frame.
    title: mac ? "" : Store.project ? Store.project.name + (Store.hasDraft ? " (draft)" : "") + " — Form Studio" : "Form Studio"
    minimumWidth: 1100; minimumHeight: 700
    // on macOS the content runs under a transparent title bar, so the window buttons sit in our own bar
    flags: mac ? Qt.Window | Qt.ExpandedClientAreaHint | Qt.NoTitleBarBackgroundHint : Qt.Window

    // ── remembered between runs: window place and size, the agent column, recent commands ──
    Settings { id: mem; category: "window"
        property real x: -1; property real y: -1; property real w: 0; property real h: 0
        property real talkWidth: 340; property real colWidth: 320; property bool talkOpen: true; property string recent: "[]"; property bool paneFolded: false
        // Home's history column: folded to its rail until the person opens it (a new key: the old one was saved open
        // by default on every quit, so it never said what anyone chose)
        property bool homeHistoryOpen: false }
    property bool restored: false
    function restore() {
        if (!headless) {
            if (mem.w >= minimumWidth && mem.h >= minimumHeight) { width = Math.min(mem.w, Screen.desktopAvailableWidth); height = Math.min(mem.h, Screen.desktopAvailableHeight) }
            // only where it is still on a screen
            if (mem.x >= 0 && mem.y >= 0 && mem.x < Screen.virtualX + Screen.desktopAvailableWidth - 120 && mem.y < Screen.virtualY + Screen.desktopAvailableHeight - 120) { x = mem.x; y = mem.y }
            Store.talkWidth = Math.max(talk.minW, Math.min(talk.maxW, mem.talkWidth)); Store.colWidth = Math.max(talk.colMin, Math.min(talk.colMax, mem.colWidth)); Store.talkOpen = mem.talkOpen && width >= 1200      // a narrow window starts with the conversation folded: the part and its panes first
            try { Store.paletteRecent = JSON.parse(mem.recent) } catch (e) { Store.paletteRecent = [] }
            Store.paneFolded = mem.paneFolded; Store.homeHistory = mem.homeHistoryOpen
        }
        restored = true
    }
    function remember() {
        if (!restored || headless) return
        if (visibility === Window.Windowed) { mem.x = x; mem.y = y; mem.w = width; mem.h = height }
        mem.talkWidth = Store.talkWidth; mem.colWidth = Store.colWidth; mem.talkOpen = Store.talkOpen; mem.recent = JSON.stringify(Store.paletteRecent); mem.paneFolded = Store.paneFolded; mem.homeHistoryOpen = Store.homeHistory
    }
    Timer { id: later; interval: 600; onTriggered: win.remember() }
    onXChanged: later.restart(); onYChanged: later.restart()
    onWidthChanged: { later.restart(); buttons.restart() } onHeightChanged: { later.restart(); buttons.restart() }
    // macOS: the window buttons sit on the top row's centre line, as far in from the side as the row's capsules begin
    // below the top (TopBar.buttonsX); AppKit puts them back after a resize or full screen, so they are moved again then
    function centerButtons() { if (mac && !full && !headless) Bridge.centerWindowButtons(win, top.capY * 2 + top.capH, Frame.buttonsLeft > 0 ? Frame.buttonsLeft : top.buttonsX) }
    Connections { target: Frame; function onButtonsLeftChanged() { buttons.restart() } }
    Timer { id: buttons; interval: 0; onTriggered: win.centerButtons() }
    onVisibilityChanged: buttons.restart()
    onActiveChanged: buttons.restart()
    onClosing: remember()
    Connections { target: Store
        function onTalkWidthChanged() { later.restart() }
        function onTalkOpenChanged() { later.restart() }
        function onPaletteRecentChanged() { later.restart() }
        function onPaneFoldedChanged() { later.restart() } }
    Component.onCompleted: { setBackdrop(); restore(); buttons.restart(); Store.boot(startProject, startStage); Store.bootSetup(headless); Store.checkWhatsNew(headless) }

    // the native menu bar (macOS). Elsewhere the same actions are in the top bar's menu button and the palette.
    Loader { active: win.mac; sourceComponent: MacMenu { onFullScreen: win.visibility = win.full ? Window.Windowed : Window.FullScreen } }

    // the room behind Home, the first run and the opening screen: what their glass blurs. A workspace brings its own
    // (the 3D view) and puts it in Store.backdrop while it is in front. It is the workspace's own room with no part in
    // it (owner: Home looks exactly like the inside of the app), its key light falling where Home shows your designs.
    StudioRoom { id: room; anchors.fill: parent; visible: !win.plates
        readonly property var homeAt: homeLd.item ? homeLd.item.keyAt : null
        keyX: homeAt ? stage.x + homeAt.x : width / 2
        keyY: homeAt ? stage.y + homeAt.y : height * 0.55 }
    function setBackdrop() { if (!win.plates) Store.backdrop = room }
    Connections { target: Store; function onScreenChanged() { win.setBackdrop() } }

    // the project rail of a workspace (ProjectRail.qml): folded, the conversation's column gives it its 52 px, so the
    // stage keeps its width; opened, the column and the stage move right of it
    readonly property bool railOn: Store.screen === "work" && !Store.focusView
    readonly property int homeColW: talk.colW          // Home's history is the workspace's column: the same width
    readonly property real railRoom: railOn ? (Frame.railOpen ? 220 + Theme.gap : 44 + Theme.gap) : 0
    ProjectRail {
        id: rail; z: 7; source: Store.backdrop
        col: talk.col
        visible: win.railOn && Store.screen === "work"
        fullH: win.height - Frame.underTop - Theme.edge
        // (owner-fix-1) With the conversation's column open the rail is part of it: a slim strip at the column's left
        // inside the column's own glass (Talk.glassLeft), at its head. Folded to the bar it is a floating capsule centred
        // between the line under the ribbon and the window's foot, at every size. Opened it is a pane from that line to
        // the foot. It glides between the two (Theme.base; at once under Reduce Motion).
        inColumn: talk.col && !Frame.railOpen
        x: Theme.edge; y: tall || inColumn ? Frame.underTop : Math.round(Frame.underTop + (fullH - height) / 2)
        Behavior on y { enabled: win.restored && !Theme.reduced; NumberAnimation { duration: Theme.move(220); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    }

    TopBar { id: top;width: parent.width; inset: win.mac && !win.full ? top.buttonsX + 54 + 8 : 0; z: 10; logoHeld: splash.visible && splash.carrying }
    Binding { target: Frame; property: "logoHeld"; value: splash.visible && splash.carrying }

    // The conversation. In a workspace: one bar under the part, clear of the view buttons on its left and the panes on
    // its right; it opens upward into the transcript sheet with a spring and folds back while a build plays. On Home:
    // a glass column on the left once a conversation is under way.
    Talk {
        id: talk
        z: 6
        // In a workspace the conversation, once something was said, is a glass column on the left: under the top row,
        // down to the foot of the window, with the gutters of the panes on the right. The stage is what is left
        // between the two. Folded (Ctrl+J, the column's own button) it is the bar under the part, as it is before
        // anything was said. (A window under 1200 px has room for the column or the panes, not both: Workspace.panesOff.)
        // While a design is being made the conversation starts as the panel under the stage. Once it holds more than
        // that panel shows (tool results, errors, a question with its replies) it is the same column on the left, and
        // stays it for this conversation: the stage keeps the rest of the window instead of being covered from below.
        property bool grown: false
        // (more than the panel shows by a few lines; a question that does not fit in it, at once)
        readonly property real overflow: barHeight + bodyWant - sheetMax
        readonly property bool outgrown: Store.screen === "designing" && bar && !cueing && !empty && (overflow > 120 || (!!Store.chatAsking && overflow > 1))
        onOutgrownChanged: if (outgrown) grown = true
        Connections { target: Store
            function onConvIdChanged() { talk.grown = talk.outgrown }           // another conversation starts as the panel again
            function onScreenChanged() { if (Store.screen === "home") talk.grown = false } }
        onEmptyChanged: if (empty) grown = false
        // In a workspace wide enough for both (Store.talkWide) the conversation is the column beside the part whenever
        // it is open, even before anything was said: one place, opened and closed only by the person (the toggle at the
        // left of the top row, the column's own button, Ctrl+J). Nothing else folds it: a click into the 3D view or Esc
        // never does (owner feedback 12-05: "clicking into the viewer made the chat vanish").
        readonly property bool wantCol: Store.talkOpen && !Store.focusView
                                        && (Store.screen === "work" ? !Store.talkCalm && (!empty || Store.talkWide)
                                            : !empty && Store.screen === "designing" && grown && win.width >= 1040)
        // `col` follows `wantCol`: at once in a workspace (the column fades in where it stands), and while a design is
        // being made by gliding there: the words fade, the pane travels to its new place and shape, the words return
        property bool col: false
        property bool gliding: false
        onWantColChanged: {
            if (wantCol === col || frozen) return
            if (Store.screen === "designing" && win.restored && talk.shown) glide.restart()
            else { glide.stop(); gliding = false; veil = 1; col = wantCol }
        }
        SequentialAnimation { id: glide
            ScriptAction { script: talk.gliding = true }
            NumberAnimation { target: talk; property: "veil"; to: 0; duration: Theme.fast; easing.type: Easing.OutCubic }
            ScriptAction { script: talk.col = talk.wantCol }
            PauseAnimation { duration: Theme.move(talk.glideMs) }
            ScriptAction { script: talk.gliding = false }
            NumberAnimation { target: talk; property: "veil"; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }
        }
        readonly property int glideMs: 340
        // In a workspace the column is 320 px from the window's gutter to its right edge (the folded rail's room
        // included) unless its edge was dragged: 280 to 520, never leaving the stage and the panes under 700 px,
        // remembered with the window. A single exchange needs no more; the part keeps the rest.
        readonly property int colMin: 280
        readonly property int colMax: 520
        readonly property int colW: Math.round(Math.max(colMin, Math.min(colMax, win.width - 700, Store.colWidth)))
        // Back: the conversation leaves with its design. It stays where it stood, in the shape it had, and fades with
        // the workspace (Store.leavingWork, just before the screen changes); then it is parked beside the window. It
        // used to turn into Home's drawer on the press (full height, a frame), shrink its width over 300 ms (every
        // message laid out again on each frame, while its x chased the width and stood still) and only then slide left
        property bool frozen: false
        property rect frozenAt: Qt.rect(0, 0, 0, 0)
        property bool frozenBar: false
        property bool frozenDrawer: false
        Connections { target: Store
            function onLeavingWork() {
                if (!win.restored || !talk.visible || talk.opacity < 0.01) return
                talk.frozenAt = Qt.rect(talk.x, talk.y, talk.width, talk.height)
                talk.frozenBar = talk.bar; talk.frozenDrawer = talk.drawer; talk.frozen = true
                // Drawn on the processor, or with reduced motion, there is no fade: the pane goes at once and is let
                // go once Home is the screen. A fade of 0 ms finished inside this call, before the screen changed:
                // the pane was let go still on the design's screen (shown, so opaque again), and on Home it slid off
                // as the drawer it turned into, Home's stage and its menu following it (nightly, launch B9)
                if (talkGo.duration > 0) talkGo.restart()
                else { talkGo.stop(); talk.opacity = 0; Qt.callLater(talk.letGo) } } }
        // the leaving pane let go: parked where the screen now in front puts it (Home: beside the window)
        function letGo() { if (!frozen) return; frozen = false; col = wantCol; if (shown) opacity = 1 }
        NumberAnimation { id: talkGo; target: talk; property: "opacity"; to: 0; duration: Bridge.softwareGpu ? 0 : Theme.move(Theme.screen)
            easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut
            onFinished: talk.letGo() }
        onShownChanged: if (shown && !frozen) { talkGo.stop(); opacity = 1 }
        // (a wide workspace with the column open has no bar too: the conversation is the column, never also under the
        // part. Closed by the person, the bar comes back under the part, so there is always a place to write and to open
        // the conversation again (owner 12-06: "se fechar o chat de lado não o consigo abrir por lado nenhum"). Calm,
        // folded without being closed, is still the bar)
        bar: frozen ? frozenBar : win.plates && !col && !(Store.screen === "work" && Store.talkWide && !Store.talkCalm && Store.talkOpen)
        docked: col
        drawer: frozen ? frozenDrawer : Store.screen !== "work"
        onScreen: shown
        readonly property int minW: 300
        readonly property int maxW: Math.max(minW, Math.min(560, win.width - 760))
        property bool dragging: false
        readonly property bool shown: Store.screen === "designing" ? true : Store.screen === "work" ? col || !Store.talkWide || Store.talkCalm || !Store.talkOpen
                                    : Store.screen === "home" ? Store.talkOpen && !Store.convLeaving && (Store.chatItems.length > 0 || Store.chatBusy) : false
        // the bar: where it may be, and how tall
        readonly property bool tight: win.width < 1300                         // the view buttons fold to one
        readonly property real leftLimit: (tight ? 140 : 328) + (win.railOn && Frame.railOpen ? 220 + Theme.gap : 0)     // the opened rail moves the size line right
        readonly property real rightLimit: win.width - Theme.edge - Theme.paneW - Theme.gap
        // One rule for where the bar stands: on the window's centre line, as wide as fits there between the view
        // buttons and the panes (600 at most). Only in a window so narrow that this would leave it under 440 px does
        // it stand in the middle of the free strip between them instead.
        readonly property real axisRoom: 2 * Math.min(win.width / 2 - leftLimit, rightLimit - win.width / 2)
        readonly property bool centred: axisRoom >= 440
        readonly property real barW: Math.round(centred ? Math.min(600, axisRoom) : Math.max(360, Math.min(600, rightLimit - leftLimit)))
        readonly property real barX: Math.round(centred ? (win.width - barW) / 2 : leftLimit + (rightLimit - leftLimit - barW) / 2)
        // open, it is a drawer as tall as what was said and never more than 40 % of the window: the stage keeps the rest
        readonly property real sheetMax: Math.round(Math.max(barHeight + 150, win.height * 0.4))
        readonly property real sheetH: Math.round(Math.max(barHeight + 150, Math.min(sheetMax, barHeight + bodyWant)))
        // k: 0 folded .. 1 open; a spring carries it (Reduce Motion: it is there at once and only the words fade). The
        // height takes k clamped to 0..1: the spring's swing past open would lift the drawer over its 40 % and drop it
        // back, a dip of a few px just as a growing conversation glides to its column (designing_stage)
        property real k: expanded ? 1 : 0
        Behavior on k { enabled: win.restored && !Theme.reduced; SpringAnimation { spring: Theme.springK; damping: Theme.springDamp; mass: 0.9; epsilon: 0.001 } }
        roomAbove: win.height - 110
        width: frozen ? frozenAt.width : bar ? barW : col ? colW - (win.railOn && !Frame.railOpen ? 52 : 0) : Math.max(minW, Math.min(maxW, Store.talkWidth))
        height: frozen ? frozenAt.height : bar ? Math.round(barHeight + (sheetH - barHeight) * Math.max(0, Math.min(1, k))) : col ? win.height - Frame.underTop - Theme.edge : win.height - top.height - Theme.gap
        x: frozen ? frozenAt.x : bar ? barX : col ? Theme.edge + win.railRoom : shown ? Theme.gap : -width - Theme.gap - 40
        y: frozen ? frozenAt.y : bar ? win.height - Theme.edge - height : col ? Frame.underTop : top.height
        // the folded rail stands in the column's glass, at its left (owner-fix-1)
        glassLeft: col && win.railOn && !Frame.railOpen ? win.railRoom : 0
        // the column and the bar are two places: one fades in where it stands, it does not fly across the part
        onColChanged: if (win.restored && Store.screen === "work") swap.restart()
        NumberAnimation { id: swap; target: talk; property: "opacity"; from: 0; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }
        // where the column ends, for the workspace: its tools and its stage begin right of it
        Binding { target: Store; property: "talkCol"; value: talk.col ? Theme.edge + talk.colW + (win.railOn && Frame.railOpen ? 220 + Theme.gap : 0) : 0 }
        // a window with room for the conversation and the panes side by side (Workspace.panesOff: 1200 px)
        Binding { target: Store; property: "talkWide"; value: win.width >= 1200 }
        Behavior on y { enabled: talk.gliding; NumberAnimation { duration: Theme.move(talk.glideMs); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
        Behavior on height { enabled: talk.gliding; NumberAnimation { duration: Theme.move(talk.glideMs); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
        Behavior on x { enabled: !talk.frozen && (talk.opacity > 0.01 || talk.shown) && (talk.gliding || (!talk.bar && !talk.col)); NumberAnimation { duration: Theme.move(talk.gliding ? talk.glideMs : 260); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
        Behavior on width { enabled: !talk.frozen && (talk.opacity > 0.01 || talk.shown) && (talk.gliding || (!talk.bar && !talk.col && !talk.dragging && win.restored && talk.shown)); NumberAnimation { duration: Theme.move(talk.gliding ? talk.glideMs : 260); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer } }
        // where the bar is, for the screen in front: the camera keeps the part clear of it, the cue sits above it
        onYChanged: if (bar) Store.barY = y
        onBarChanged: Store.barY = bar ? y : win.height
        Binding { target: Store; property: "barRestY"; value: talk.bar ? win.height - Theme.edge - talk.restHeight : win.height }
        onXChanged: if (bar) Store.barX = x
        onWidthChanged: if (bar) Store.barW = width
        Component.onCompleted: { col = wantCol; Store.barY = bar ? y : win.height; Store.barX = x; Store.barW = width }
        // the column on Home: drag the edge to resize; double-click puts it back
        MouseArea {
            objectName: "talkEdge"
            visible: talk.shown && !talk.bar; z: 9
            anchors.right: parent.right; anchors.rightMargin: -4; width: 9; height: parent.height
            hoverEnabled: true; cursorShape: Qt.SplitHCursor; preventStealing: true
            property real x0: 0; property real w0: 0
            // (in a workspace the column's own width; on Home the drawer's)
            onPressed: function (e) { talk.dragging = true; Store.talkDragging = true; x0 = mapToItem(null, e.x, 0).x; w0 = talk.col ? talk.colW : talk.width }
            onPositionChanged: function (e) {
                if (!pressed) return
                var w = w0 + mapToItem(null, e.x, 0).x - x0
                if (talk.col) Store.colWidth = Math.round(Math.max(talk.colMin, Math.min(talk.colMax, win.width - 700, w)))
                else Store.talkWidth = Math.max(talk.minW, Math.min(talk.maxW, w)) }
            onReleased: { talk.dragging = false; Store.talkDragging = false }
            onDoubleClicked: if (talk.col) Store.colWidth = 320; else Store.talkWidth = 340
        }
    }
    Item {
        id: stage
        // a workspace runs under the top bar's capsules, edge to edge; Home starts below them
        y: win.plates ? 0 : top.height; height: parent.height - y
        // on Home a conversation drawer that is open pushes the stage (and Home's menu) right of it; one that is
        // leaving (Back: it fades where it stood) does not, so Home and its menu arrive in their place at
        // once instead of waiting at the right and then sliding left behind the leaving pane
        x: win.plates || talk.frozen ? 0 : Math.max(0, talk.x + talk.width); width: parent.width - x
        // One screen hands over to the next along one axis, depth: going deeper (Home -> designing -> the workspace)
        // the new screen pushes in from slightly small; coming back it fades in where it stands. Its panels then
        // arrive a beat apart (each screen staggers its own). Reduced motion: a plain fade.
        readonly property var order: ({ boot: -1, home: 0, designing: 1, work: 2 })
        property string was: "boot"
        function enter(it) {
            var prev = stage.was; stage.was = Store.screen
            if (!it || prev === "boot") return
            // the saved design taking over from the stages drawn while it built: the part stays where it is
            if (Store.calmArrive) { Store.calmArrive = false; arrive.stop(); it.opacity = 1; it.scale = 1; return }
            // drawn on the processor, a screen is there at once: its fade was three or four frames of ~80 ms each
            if (Theme.cpuDrawn) { arrive.stop(); it.opacity = 1; it.scale = 1
                if (Store.workHeld && homeLd.item && it === homeLd.item) Store.releaseWork()
                return }
            var deeper = (stage.order[Store.screen] || 0) >= (stage.order[prev] || 0)
            arrive.target = it
            // coming back (Back to Home) it only fades in: scaled down from 1.025 its menu at the left edge travelled
            // 17 px left and back while it arrived (owner, 12-01: "the menu takes a while to go to the left")
            arriveScale.from = Theme.from(deeper ? 0.975 : 1)
            arrive.restart()
        }
        ParallelAnimation { id: arrive; property Item target: null
            NumberAnimation { target: arrive.target; property: "opacity"; from: 0; to: 1; duration: Theme.screen * 0.7; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            NumberAnimation { id: arriveScale; target: arrive.target; property: "scale"; to: 1; duration: Theme.move(Theme.screen); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            // Home is in front: the design kept behind it goes now, not while Home was arriving
            onStopped: if (Store.workHeld && homeLd.item && arrive.target === homeLd.item) Store.releaseWork() }
        // Home and a design's workspace are built a slice per frame (asynchronous, form/app/incubate.py), so a click
        // never holds the window. Opening a design: its room is there at once and the workspace fades in over it when
        // built (the fade it always had). Back: the design fades out where it is while Home is built over it, and is
        // taken down only once Home has arrived (Store.workHeld). From the designing screen the workspace is built in
        // one step: there the part must not leave the stage for a frame (Store.calmArrive).
        Loader { id: homeLd; anchors.fill: parent; active: Store.screen === "home"; asynchronous: true; z: 1
            sourceComponent: Home {}
            // a Home being built (asynchronous) is not drawn: Qt puts its objects in the window as they are made, before
            // their bindings, and Back drew one or two frames of a half-made Home (its history column at the window's
            // edge, 20 px left of its place, then jumping right). It is drawn once complete, and fades in from there
            visible: status !== Loader.Loading
            // where Home starts in the window, and the workspace column's width: its history stands in that frame
            onLoaded: { item.winTop = Qt.binding(function () { return stage.y }); item.colW = Qt.binding(function () { return win.homeColW })
                item.btnInset = Qt.binding(function () { return top.inset }); stage.enter(item)
                // asked for the composer's keyboard (New design, a Bench starter) while Home was still being built
                if (focusLater) { focusLater = false; Store.startFocus++ } }
            property bool focusLater: false
            property var turn: null                   // Home's stage turn (Home.turn), stopped as Home goes
            onItemChanged: if (item) turn = item.turn
            Connections { target: homeLd.item; function onTurnChanged() { if (homeLd.item) homeLd.turn = homeLd.item.turn } }
            onActiveChanged: if (!active && turn) { turn.stop(); turn = null }
            Connections { target: Store; function onStartFocusChanged() { if (!homeLd.item) homeLd.focusLater = true } } }
        // the window's own frame, whatever the stage does around Home: a design fading out does not move or resize
        Loader { id: workLd; objectName: "workLoader"; x: -stage.x; y: -stage.y; width: win.width; height: win.height
            active: Store.screen === "work" || Store.workHeld; enabled: Store.screen === "work"
            // a workspace being built (asynchronous) is not drawn: Qt puts it in the window as its first objects are
            // made, and each slice of it was a frame of a half-made design. The room behind it stands meanwhile, light
            // to draw; drawn on the processor (no GPU) every one of those frames re-drew the 3D view, about 80 ms each,
            // and they were most of opening a design there (launch B5)
            visible: (Store.screen === "work" && status !== Loader.Loading) || (Store.workHeld && !!item && item.opacity > 0.01)
            onLoaded: { dropStale(); stage.enter(item) } sourceComponent: Workspace {}
            asynchronous: stage.was !== "designing"
            // One design, one workspace. A workspace is made over many frames and handed to the Loader a moment after
            // it is complete; let go of in that moment (Home and back quickly, on a slow machine: a Windows runner
            // took 1 to 4 s between the two), the Loader dropped the handover but the workspace stood on as its child,
            // drawn and taking keys beside the next one (two ? shortcuts, an ambiguous key that did nothing). Any
            // workspace here that is not the Loader's own item is taken down: when the Loader lets go, and when the
            // next one is handed over.
            onActiveChanged: if (!active) Qt.callLater(dropStale)
            function dropStale() {
                for (var i = workLd.children.length - 1; i >= 0; i--) {
                    var c = workLd.children[i]
                    if (c !== workLd.item && c.objectName === "workspace") { c.visible = false; c.parent = null; Bridge.dispose(c) }
                }
            } }
        // (drawn on the CPU, a fading 3D view takes the frames Home is built in: it goes at once there)
        NumberAnimation { id: leave; target: workLd.item; property: "opacity"; to: 0; duration: Bridge.softwareGpu ? 0 : Theme.move(Theme.screen); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
        Connections { target: Store
            function onScreenChanged() {
                if (Store.screen === "home" && Store.workHeld && workLd.item) { if (arrive.target === workLd.item) arrive.stop(); leave.restart() }
                else if (Store.screen !== "home") { leave.stop(); freeGpuCache.stop(); Store.releaseWork() }
                else if (Store.workspacesAlive === 0) freeGpuCache.restart() }
            function onWorkspacesAliveChanged() { if (Store.workspacesAlive === 0) freeGpuCache.restart(); else freeGpuCache.stop() } }
        // The 3D renderer keeps its caches per window, not per view: the shader resource bindings and pipelines a
        // workspace's View3D made (keyed by its own buffers and textures) outlived the view, 0.9 MB of heap a trip into
        // a design and back on a Mac and 3 to 8 MB of resident memory on Linux and Windows (launch B8,
        // tests/journeys/workspace_freed.py). Once the workspace is gone, the window lets go of what nothing draws
        // with any more; the next design makes what it needs again. A frame later the allocator gives the freed pages
        // back to the system (glibc keeps them otherwise: Linux's resident memory grew while its heap in use did not).
        // Only on Home with no design on its way: a design opened just before the 400 ms is built a slice per frame
        // before its workspace counts as alive, and letting go then took the caches it was making from under it
        // (journey smooth_slides, reenter); leaving Home stops the timer, and the next design keeps the caches.
        Timer { id: freeGpuCache; interval: 400
            onTriggered: if (Store.opening) restart()              // asked again once the design is in front or not coming
                else if (Store.workspacesAlive === 0 && Store.screen === "home" && !Store.workHeld) { win.releaseResources(); win.update(); Store.gpuReleases++; trimHeap.restart() } }
        Timer { id: trimHeap; interval: 300; onTriggered: if (Store.workspacesAlive === 0) Bridge.trimHeap() }
        Loader { anchors.fill: parent
            active: Store.screen === "designing"; onLoaded: stage.enter(item); sourceComponent: Designing {} }
    }
    Loader { anchors.top: top.bottom; anchors.bottom: parent.bottom; width: parent.width; z: 30; active: Store.welcome; sourceComponent: Welcome {} }
    // the first run, once, after the launcher: its cards over Home, a first edit and a tour over the design (FirstRun.qml)
    Loader { anchors.top: top.bottom; anchors.bottom: parent.bottom; width: parent.width; z: 29; active: Store.firstRunOn && Store.screen !== "boot"; sourceComponent: FirstRun {} }
    // the opening screen: the mark is drawn on its origin while the engine starts, then travels to the top bar's logo.
    // It stays until the mark is drawn (under a second), never longer than the engine needs.
    Splash { id: splash; anchors.fill: parent; z: 90; visible: !win.headless && !Bridge.underTest && showing; landOn: top.logo
        status: Store.bootStatus
        done: Store.screen !== "boot" && splashMin.ran
        Timer { id: splashMin; property bool ran: win.headless; interval: Theme.reduced ? 300 : 800; running: true; onTriggered: ran = true } }
    MorphFrame { id: morph; anchors.fill: parent; z: 85
        to: { var p = stage.mapToItem(null, 0, 0); return Qt.rect(p.x, p.y, stage.width, stage.height) } }
    Connections { target: Store; function onMorphFrom(r) { morph.play(r) } }
    DragWatch { }                                        // where a dragged file is, for the drop targets' edge lamps
    AppearanceFade { target: win.contentItem }          // dark and light as one cross-fade (Settings › Appearance)
    Toasts { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 18; z: 80
        anchors.bottomMargin: 18 + (sponsorNote.visible ? sponsorNote.height + 8 : 0) + (consentCard.visible ? consentCard.height + 8 : 0) }
    // the one gentle note about sponsoring, in the toasts' corner (Store.sponsorNote)
    SponsorNote { id: sponsorNote; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 18; z: 79 }
    // the consent moment on Home, once, above it (Store.statsAsk), then one optional question (Store.statsQuestion)
    ConsentCard { id: consentCard; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 22; z: 79
        anchors.bottomMargin: 22 + (sponsorNote.visible ? sponsorNote.height + 8 : 0) }
    ActivityBar { y: 0; width: parent.width; z: 70; barH: top.capY * 2 + top.capH; slotX: top.freeX; slotW: top.freeW
        capH: top.capH; modesX: top.modesX; modesW: top.modesW
        dropX: win.plates ? talk.barX + talk.barW / 2 : -1 }          // named engine work over 300 ms, with progress
    SheetHost {}
    Exports {}
    Palette { id: palette }
    Lightbox {}

    // Shortcuts. The native menu claims the same keys on macOS; Qt then reports them as ambiguous and hands the press to
    // one of the two, so each handler answers both signals and exactly one runs.
    function esc() {
        if (Store.lightbox) Store.lightbox = null
        else if (Store.paletteOpen) Store.paletteOpen = false
        else if (Store.ctxMenu) Store.ctxMenu = null
        else if (Store.sheet) Store.closeSheet()
        else if (Store.sketchHost && Store.sketchHost.busyHere) Store.sketchHost.leave()     // a sketch on the part: the line being drawn, the selection, then an empty sketch
        else if (Store.benchOpen) { if (Store.benchFind) Store.benchFind = ""; else Store.benchOpen = false }
        else if (Store.compare) Store.endCompare()
        else if (Store.measuring) Store.setMeasuring(false)
        else if (Store.selecting && Store.selItems.length) Store.selClear()
        else if (Store.selecting) Store.setSelecting(false)
        else if (Store.annFocus) Store.focusAnnotation(null)
        else if (Store.layers) Store.showLayers(false)
        else if (Store.feature) Store.select("")
        else if (Store.focusView) Store.focusView = false
        // (nothing else to leave: the conversation stays where the person put it; Ctrl+J or its toggle folds it)
    }
    function stageKey(id) { if (Store.data) Store.setStage(id) }
    function commitKey() { if (Store.hasDraft && !Store.draftError) Store.commit() }
    // While the first-run launcher covers the window, only Esc and Settings answer: the rest would change the screen
    // under it (a palette command, a new design) with nothing to see until the launcher closes.
    Shortcut { sequences: ["Ctrl+K"]; enabled: !Store.welcome; onActivated: Store.paletteOpen = !Store.paletteOpen; onActivatedAmbiguously: Store.paletteOpen = !Store.paletteOpen }
    Shortcut { sequence: "Escape"; onActivated: win.esc() }
    Shortcut { sequence: Theme.modeMod + "+1"; enabled: !Store.welcome; onActivated: win.stageKey("shape"); onActivatedAmbiguously: win.stageKey("shape") }
    Shortcut { sequence: Theme.modeMod + "+2"; enabled: !Store.welcome; onActivated: win.stageKey("prove"); onActivatedAmbiguously: win.stageKey("prove") }
    Shortcut { sequence: Theme.modeMod + "+3"; enabled: !Store.welcome; onActivated: win.stageKey("release"); onActivatedAmbiguously: win.stageKey("release") }
    Shortcut { sequence: Theme.modeMod + "+4"; enabled: !Store.welcome; onActivated: win.stageKey("document"); onActivatedAmbiguously: win.stageKey("document") }
    // the document tabs: 1 is the model, 2..8 the tabs after it, 9 the last (as in a browser)
    function tabKey(n) { if (Store.screen === "work" && !Store.sheet && !Store.paletteOpen) Frame.activateIndex(n === 9 ? Frame.all.length - 1 : n - 1) }
    Repeater { model: 9
        Item { required property int index
            Shortcut { sequence: Theme.tabMod + "+" + (index + 1); enabled: !Store.welcome; onActivated: win.tabKey(index + 1); onActivatedAmbiguously: win.tabKey(index + 1) } } }
    Shortcut { sequence: "Ctrl+I"; enabled: !Store.welcome && Store.screen === "work" && !!Store.data; onActivated: Store.toggleOverview(); onActivatedAmbiguously: Store.toggleOverview() }
    Shortcut { sequence: "Ctrl+B"; enabled: !Store.welcome && Store.screen === "work" && !!Store.data; onActivated: Store.toggleBench(); onActivatedAmbiguously: Store.toggleBench() }
    Shortcut { sequence: "Ctrl+Return"; enabled: !Store.welcome; onActivated: win.commitKey(); onActivatedAmbiguously: win.commitKey() }
    function newDesign() { Store.startNew() }
    Shortcut { sequences: [StandardKey.New]; enabled: !Store.welcome; onActivated: win.newDesign(); onActivatedAmbiguously: win.newDesign() }
    Shortcut { sequence: "Ctrl+J"; enabled: !Store.welcome; onActivated: Store.toggleTalk(); onActivatedAmbiguously: Store.toggleTalk() }
    // Focus: both side columns step away and the part has the window; again to bring them back
    function focusKey() { if (Store.screen === "work" && !Store.sheet) Store.focusView = !Store.focusView }
    Shortcut { sequence: "Ctrl+."; enabled: !Store.welcome; onActivated: win.focusKey(); onActivatedAmbiguously: win.focusKey() }
    Shortcut { sequences: ["Ctrl+,"]; onActivated: Store.openSettings("general"); onActivatedAmbiguously: Store.openSettings("general") }      // Settings (⌘, on macOS)
    Shortcut { sequence: "Ctrl+Shift+O"; enabled: !Store.welcome; onActivated: { Store.newChat(); Store.talkOpen = true } onActivatedAmbiguously: { Store.newChat(); Store.talkOpen = true } }
    Shortcut { sequence: "Ctrl+Shift+H"; enabled: !Store.welcome; onActivated: Store.home(); onActivatedAmbiguously: Store.home() }
    // back: out of a design to all designs, as in a browser or the Finder (the title capsule's ‹ does the same)
    function back() { if (Store.sheet || Store.paletteOpen) return; if (Store.screen === "work" || Store.screen === "designing") Store.home() }
    Shortcut { sequence: "Ctrl+["; enabled: !Store.welcome; onActivated: win.back(); onActivatedAmbiguously: win.back() }
}
