import QtQuick
import QtQuick.Controls

// The sheet system. One modal sheet at a time, centred over a scrim.
//
// A sheet is a `Column` in its own file, registered in `files` below. The host draws everything around it, so every
// sheet has the same header, padding, scrolling and action bar. What a sheet may declare:
//   property string title              the header (required)
//   property int sheetWidth            Theme.sheetS | sheetM | sheetL | sheetXl
//   property string note               one quiet line under the title
//   property string badge              optional: a small calm tag after the title ("Beta"); badgeTip says what it means
//   property var tabs; property string tab     [{ value, text, badge? }] — the host shows them under the header and sets `tab`
//   property Component footer          the actions, a Row: primary button LAST (it sits at the right edge)
//   property Component footerLeft      secondary things at the left of the action bar (a Row: quiet buttons, a status line)
//   property int sheetHeight           a fixed body height, for sheets whose tabs would otherwise make the card jump
//   property bool fillsBody            the sheet lays out the whole body itself, edge to edge, and scrolls its own
//                                      panes (Settings: a navigation rail beside the page); the host then does not scroll
//   function accept()                  run by Enter when no field has taken it (and by nothing else)
// Esc closes (Store.closeSheet: a sheet with unsaved changes may ask first). Tab and Shift+Tab stay inside the sheet. The body scrolls under soft edges when it is longer than the window.
// The card is a pane of glass over the room (Glass.qml) with a tint under its content, so a form stays legible.
// Motion: it rises 12 px, scales 0.98 → 1 and fades in 200 ms; it leaves in 110 ms; only the fade with reduced motion.
Item {
    id: host
    anchors.fill: parent; z: 40
    readonly property var files: ({ "import": "ImportSheet.qml", generate: "GenerateSheet.qml", alternatives: "Alternatives.qml", photo: "PhotoSheet.qml", ring: "RingSheet.qml", setup: "SetupSheet.qml", settings: "SettingsSheet.qml", update: "UpdateSheet.qml", slicer: "SlicerSheet.qml", render: "PhotoRenderSheet.qml", variants: "VariantsSheet.qml", share: "ShareSheet.qml", shortcuts: "ShortcutsSheet.qml", about: "AboutSheet.qml", whatsnew: "WhatsNew.qml", printer: "PrinterSheet.qml",
                                    sketch: "SketchSheet.qml", concepts: "ConceptsSheet.qml", text: "TextSheet.qml", feature: "FeatureSheet.qml", turntable: "TurntableSheet.qml",
                                    lighter: "LighterSheet.qml", replace: "ReplaceSheet.qml", game: "GameSheet.qml", handsketch: "SketchEditor.qml",
                                    parts: "PartsSheet.qml", compare: "CompareSheet.qml",
                                    catalogue: "CatalogueSheet.qml", servicePreflight: "ServicePreflightSheet.qml",
                                    reconCompare: "ReconCompareSheet.qml" })
    readonly property bool open: !!Store.sheet
    readonly property Item sheet: ld.item
    readonly property bool fills: !!sheet && sheet.fillsBody === true
    readonly property bool bare: !!sheet && sheet.bareHead === true      // no title bar: the sheet lays out the whole card (Settings)
    property string file: ""                 // stays set while the sheet fades out
    visible: scrim.opacity > 0.001
    onOpenChanged: {
        if (open) { file = files[Store.sheet.kind] || ""; host.fromOrigin(Store.sheet.props && Store.sheet.props.origin); Qt.callLater(card.grab); landed.restart() }
        // the closing sheet lets go of the keyboard now, not when it is unloaded after its fade: the Shortcuts sheet
        // holds every key but Esc and ? while it has it, so Ctrl+K pressed right after Esc opened nothing
        else { if (card.activeFocus) card.focus = false; host.toOrigin(); unload.restart() }
    }
    // ── card to sheet: a sheet opened from a card (props.origin: that Item) grows out of the card's own rectangle,
    //    its surface widening from there (no spring, no overshoot), and closes back into it, faster, giving the
    //    keyboard back to the card. Reduced motion: the usual fade. ──
    property real o: 0                       // 1: the card's rectangle; 0: the sheet's own
    property rect from: Qt.rect(0, 0, 0, 0)
    property Item origin: null
    function fromOrigin(it) {
        origin = null; o = 0
        if (!it || Theme.reduced || !it.visible || it.width < 1) return
        var p = it.mapToItem(host, 0, 0)
        from = Qt.rect(p.x, p.y, it.width, it.height)
        origin = it
        o = 1; grow.restart()
        wantLines = true; Qt.callLater(host.lines)
    }
    // the sheet's lines arrive after its shape, one after another (only when it grew out of a card)
    property bool wantLines: false
    function lines() {
        if (!wantLines || !sheet) return
        wantLines = false
        var kids = sheet.children, n = 0
        for (var i = 0; i < kids.length && n < 10; i++) {
            var k = kids[i]
            if (!k.visible || k.opacity !== 1 || k.height < 1) continue
            k.opacity = 0
            lineIn.createObject(host, { tgt: k, delay: Math.round(Theme.sheet / 2) + n * Theme.stagger }).start()
            n++
        }
    }
    onSheetChanged: if (wantLines) Qt.callLater(host.lines)
    Component { id: lineIn
        SequentialAnimation { id: la
            property Item tgt
            property int delay: 0
            PauseAnimation { duration: la.delay }
            NumberAnimation { target: la.tgt; property: "opacity"; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }
            ScriptAction { script: la.destroy() } } }
    function toOrigin() {
        if (!origin || Theme.reduced) return
        shrink.restart()
        var it = origin
        Qt.callLater(function () { try { if (it && it.visible) it.forceActiveFocus(Qt.OtherFocusReason) } catch (e) {} })
    }
    NumberAnimation { id: grow; target: host; property: "o"; to: 0; duration: Theme.sheet; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
    NumberAnimation { id: shrink; target: host; property: "o"; to: 1; duration: Theme.exit; easing.type: Easing.InCubic
        onFinished: { host.origin = null; host.o = 0 } }
    Connections { target: Store; function onSheetChanged() { if (Store.sheet) { host.file = host.files[Store.sheet.kind] || ""; flick.contentY = 0; Qt.callLater(card.grab) } } }
    Timer { id: unload; interval: Theme.exit + 40; onTriggered: if (!host.open) host.file = "" }
    Timer { id: landed; interval: Theme.sheet + 30; onTriggered: pane.place() }          // the glass looks through where the card came to rest

    Rectangle { id: scrim; anchors.fill: parent; color: Theme.scrim; opacity: host.open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: host.open ? Theme.base : Theme.exit } }
        MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: Store.closeSheet(); onWheel: function (w) { w.accepted = true } } }

    FocusScope {
        id: card
        objectName: "sheetCard"
        readonly property int pad: host.bare ? 0 : 24
        readonly property int headH: host.bare ? 0 : host.sheet && host.sheet.note ? 68 : 58       // a title with a line under it needs the same air above as beside
        readonly property int tabsH: tabs.visible ? 34 : 0
        readonly property int footH: foot.visible ? 60 : 0
        readonly property real bodyH: host.sheet ? (host.sheet.sheetHeight ? host.sheet.sheetHeight : host.sheet.implicitHeight) : 160
        anchors.horizontalCenter: parent.horizontalCenter
        // the frame grid: a sheet starts on the panes' line, under the top row (never across its capsules), and ends an edge above the foot
        y: Math.max(Theme.paneTop, Math.round((parent.height - height) / 2 - parent.height * 0.02))
        width: Math.min(parent.width - (host.bare && parent.width >= 1200 ? 240 : 64), host.sheet && host.sheet.sheetWidth ? host.sheet.sheetWidth : Theme.sheetM)
        height: Math.min(parent.height - Theme.paneTop - Theme.edge, headH + tabsH + bodyH + pad + (foot.visible || host.bare ? 0 : 4) + footH)
        opacity: host.open ? 1 : 0
        scale: host.open ? 1 : Theme.from(0.98)
        transform: [
            Scale { origin.x: card.width / 2; origin.y: card.height / 2
                xScale: 1 + host.o * (Math.max(0.05, host.from.width / Math.max(1, card.width)) - 1)
                yScale: 1 + host.o * (Math.max(0.05, host.from.height / Math.max(1, card.height)) - 1) },
            Translate { x: host.o * (host.from.x + host.from.width / 2 - card.x - card.width / 2)
                        y: host.o * (host.from.y + host.from.height / 2 - card.y - card.height / 2) },
            Translate { y: host.open || host.o > 0 ? 0 : Theme.shift(12)
                Behavior on y { Glide { duration: host.open ? Theme.sheet : Theme.exit } } } ]
        Behavior on opacity { NumberAnimation { duration: host.open ? Theme.sheet : Theme.exit; easing.type: Easing.OutCubic } }
        Behavior on scale { Glide { duration: host.open ? Theme.sheet : Theme.exit } }
        onYChanged: pane.place()
        onWidthChanged: pane.place()
        onHeightChanged: pane.place()

        // A focused control moves Tab along the window's whole chain by itself, so the card never sees the key.
        // Two guards, first and last in the card, catch the keyboard on its way out and send it round.
        Item { id: guardStart; width: 1; height: 1; activeFocusOnTab: true
            onActiveFocusChanged: if (activeFocus) card.wrap(false) }
        function wrap(forward) {
            var n = (forward ? guardStart : guardEnd).nextItemInFocusChain(forward), guard = 0
            while (n && (n === guardStart || n === guardEnd) && guard++ < 4) n = n.nextItemInFocusChain(forward)
            if (n && inside(n) && n !== guardStart && n !== guardEnd) n.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason)
            else sink.forceActiveFocus()          // a sheet with nothing to tab to: the keyboard rests on the card
        }
        Item { id: sink }
        function inside(it) { while (it) { if (it === card) return true; it = it.parent } return false }
        function grab() { if (!host.open) return; card.forceActiveFocus(); if (host.sheet && host.sheet.firstFocus) host.sheet.firstFocus.forceActiveFocus() }
        // keep Tab inside the sheet
        function step(forward) {
            var w = card.Window.window, cur = w ? w.activeFocusItem : null
            var start = cur && inside(cur) ? cur : card
            var n = start.nextItemInFocusChain(forward), guard = 0
            while (n && (!inside(n) || n === guardStart || n === guardEnd) && guard++ < 400) n = n.nextItemInFocusChain(forward)
            if (n && inside(n) && n !== card) n.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason)
        }
        Keys.onTabPressed: step(true)
        Keys.onBacktabPressed: step(false)
        Keys.onReturnPressed: function (e) { if (host.sheet && host.sheet.accept) host.sheet.accept(); else e.accepted = false }
        Keys.onEnterPressed: function (e) { if (host.sheet && host.sheet.accept) host.sheet.accept(); else e.accepted = false }
        Keys.onEscapePressed: Store.closeSheet()

        Glass { id: pane; anchors.fill: parent; radius: Theme.rXl; source: Store.backdrop
            // the tint under the content: a sheet is read, so it is denser than a pane of the workspace
            Rectangle { anchors.fill: parent; radius: Theme.rXl; color: Theme.alpha(Theme.plate1, pane.blurred ? 0.8 : 0.9) } }
        MouseArea { anchors.fill: parent; onWheel: function (w) { w.accepted = true } }

        // header
        Column { visible: !host.bare; x: card.pad; width: parent.width - card.pad * 2 - 36; anchors.verticalCenter: head.verticalCenter; spacing: 1
            Row { width: parent.width; spacing: 8
                Txt { id: sheetTitle; kind: "lead"; font.weight: Theme.wSemi; font.letterSpacing: -0.2; text: host.sheet && host.sheet.title ? host.sheet.title : ""
                    width: Math.min(implicitWidth, parent.width - (sheetBadge.visible ? sheetBadge.width + 8 : 0)); elide: Text.ElideRight; wrapMode: Text.NoWrap }
                BetaTag { id: sheetBadge; anchors.verticalCenter: sheetTitle.verticalCenter
                    visible: !!(host.sheet && host.sheet.badge); text: host.sheet && host.sheet.badge ? host.sheet.badge : ""
                    tip: host.sheet && host.sheet.badgeTip ? host.sheet.badgeTip : "" } }
            Txt { kind: "fine"; visible: text !== ""; text: host.sheet && host.sheet.note ? host.sheet.note : ""; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap } }
        Item { id: head; width: parent.width; height: card.headH }
        Btn { kind: "quiet"; icon: "x"; tip: "Close"; keys: "Esc"; anchors.right: parent.right; anchors.rightMargin: 14; y: host.bare ? 14 : Math.round((card.headH - height) / 2); activeFocusOnTab: false; z: 2
            onClicked: Store.closeSheet() }
        Tabs { id: tabs; visible: !!host.sheet && !!host.sheet.tabs && host.sheet.tabs.length > 0
            x: card.pad; y: card.headH - 4; width: parent.width - card.pad * 2
            model: visible ? host.sheet.tabs : []; value: visible ? host.sheet.tab : null
            onPicked: function (v) { host.sheet.tab = v; flick.contentY = 0 } }

        // body
        Flickable {
            id: flick
            objectName: "sheetScroll"
            x: 0; y: card.headH + card.tabsH; width: parent.width; height: parent.height - y - card.footH - (foot.visible || host.bare ? 0 : 4)
            clip: true; boundsBehavior: Flickable.StopAtBounds; interactive: !host.fills
            contentHeight: host.fills ? height : (host.sheet ? host.sheet.implicitHeight : 0) + card.pad + (tabs.visible ? 18 : 2)
            ScrollBar.vertical: ScrollBar { width: 6; policy: flick.contentHeight > flick.height + 1 ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
            Loader { id: ld; x: host.fills ? 1 : card.pad; y: host.fills ? 0 : tabs.visible ? 18 : 2
                width: flick.width - (host.fills ? 2 : card.pad * 2); height: host.fills ? flick.height : undefined; source: host.file }
        }
        // scroll shadows: the body slides under the header and the action bar
        Fade { x: 1; y: flick.y; width: parent.width - 2; height: 18; opacity: flick.atYBeginning ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            c0: Theme.alpha(Theme.shade, Theme.dark ? 0.26 : 0.07); c1: "transparent" }
        Fade { x: 1; y: flick.y + flick.height - 18; width: parent.width - 2; height: 18; opacity: flick.atYEnd || flick.contentHeight <= flick.height ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            c0: "transparent"; c1: Theme.alpha(Theme.shade, Theme.dark ? 0.3 : 0.08) }

        // action bar: secondary left, primary right
        Item {
            id: foot
            visible: !!host.sheet && (!!host.sheet.footer || !!host.sheet.footerLeft)
            anchors.bottom: parent.bottom; width: parent.width; height: 60
            Loader { id: fl; x: card.pad; anchors.verticalCenter: parent.verticalCenter; width: Math.max(0, parent.width - card.pad * 2 - fr.width - 16); clip: true
                sourceComponent: host.sheet && host.sheet.footerLeft ? host.sheet.footerLeft : null }
            Loader { id: fr; anchors.right: parent.right; anchors.rightMargin: card.pad; anchors.verticalCenter: parent.verticalCenter
                sourceComponent: host.sheet && host.sheet.footer ? host.sheet.footer : null }
        }
        Item { id: guardEnd; width: 1; height: 1; activeFocusOnTab: true
            onActiveFocusChanged: if (activeFocus) card.wrap(true) }
    }
}
