import QtQuick
import FormNative
import QtQuick.Controls

// Progress of an install you can trust: one segment per item (so it is determinate: "2 of 3"), the newest line the
// command printed while it runs, and the whole log in a drawer that opens by itself when something fails.
// Every line the commands print is here; nothing is summarised away.
// It is drawn in one place only, where the job was started (Store.installFrom): a row's Install opens it under that
// row, a button for several items (Install selected, Set up automatically, a setup run) under that button.
Column {
    id: lg
    objectName: "installLog"
    width: parent ? parent.width : 0
    property string place: "panel"           // the place this log stands for: a registry id, or "panel", "caps", …
    readonly property bool open: Store.installLogOpen
    readonly property var job: Store.installJob
    readonly property var lines: Store.installLog
    readonly property var steps: job && job.steps ? job.steps : []
    readonly property int done: steps.filter(function (s) { return s.state === "done" }).length
    readonly property int failed: steps.filter(function (s) { return s.state === "failed" }).length
    // the step being worked on; a step waiting for the person only when nothing else runs (waiting does not hold up the rest)
    readonly property var now: { for (var i = 0; i < steps.length; i++) if (steps[i].state === "running") return steps[i]
        for (var j = 0; j < steps.length; j++) if (steps[j].state === "needs_user") return steps[j]; return null }
    readonly property var you: job && job.waiting_for_you ? job.waiting_for_you : null     // hands-free setup paused for the person
    readonly property bool onlyYou: !!job && !!job.only_waiting                             // nothing else left: the clock is stopped
    readonly property bool auto: !!job && job.kind === "auto"
    readonly property bool running: !!job && job.state === "running"
    function items(n) { return n === 1 ? "1 item" : n + " items" }
    function label(s) { var it = Store.softwareItem(s.id); return it ? (it.module ? it.module.label : it.label) : (s.label || s.id) }
    readonly property bool removing: !!job && job.kind === "remove"        // Remove everything Form Studio installed
    readonly property var failedStep: { for (var i = 0; i < steps.length; i++) if (steps[i].state === "failed") return steps[i]; return null }
    // Skip on a failed item: set up without it; the card no longer lists it (Settings › Modules still can install it)
    property var skippedFailed: ({})
    readonly property var failedSteps: steps.filter(function (s) { return s.state === "failed" && !skippedFailed[(job ? job.id : "") + "/" + s.id] })
    readonly property int skippedN: steps.filter(function (s) { return s.state === "skipped" || (s.state === "failed" && !!skippedFailed[(job ? job.id : "") + "/" + s.id]) }).length
    function skipFailed(id) { var m = Object.assign({}, skippedFailed); m[(job ? job.id : "") + "/" + id] = true; skippedFailed = m }
    // Retry runs the same kind of job again, for the items that failed only, in the same place
    function retry(ids) {
        if (!ids.length || Store.installing) return
        if (auto) Store.runSetup(ids, Store.installFrom)
        else Store.installSoftware(ids, Store.installFrom)
    }
    readonly property string pct: now && now.progress >= 0 ? " · " + now.progress + "%" : ""
    visible: !!job && Store.installFrom === place
    spacing: 8
    Connections { target: Store; function onInstallJobChanged() { if (Store.installJob && Store.installJob.state === "failed") Store.installLogOpen = true } }
    // what is happening, in words
    Item { width: parent.width; height: 22
        Row { spacing: 8; anchors.verticalCenter: parent.verticalCenter
            Spinner { visible: lg.running; size: 13; anchors.verticalCenter: parent.verticalCenter }
            Icon { visible: !lg.running; size: 14; anchors.verticalCenter: parent.verticalCenter
                name: lg.failedSteps.length ? "circle_alert" : lg.job && lg.job.state === "cancelled" ? "circle_x" : lg.done === 0 && lg.skippedN ? "skip_forward" : "circle_check"
                color: lg.failedSteps.length ? Theme.signal : lg.job && lg.job.state === "cancelled" || (lg.done === 0 && lg.skippedN) ? Theme.ink3 : Theme.pass }
            Txt { font.weight: Theme.wMedium; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap
                text: !lg.job ? "" : lg.you && (lg.onlyYou || !lg.now || lg.now.state !== "running") ? "Waiting for you: " + lg.label(lg.you) + ", or Skip" : lg.running && lg.auto ? "Setting up " + Math.min(lg.steps.length, lg.done + lg.failed + 1) + " of " + lg.steps.length + (lg.now ? " · " + lg.label(lg.now) : "") + lg.pct
                    : lg.running && lg.removing ? "Removing " + Math.min(lg.steps.length, lg.done + lg.failed + 1) + " of " + lg.steps.length + (lg.now ? " · " + lg.label(lg.now) : "")
                    : lg.removing ? (lg.failedSteps.length ? lg.items(lg.failedSteps.length) + " could not be removed" : "Removed " + lg.done + " of " + lg.steps.length)
                    : lg.running ? "Installing " + Math.min(lg.steps.length, lg.done + lg.failed + 1) + " of " + lg.steps.length + (lg.now ? " · " + lg.label(lg.now) : "") + lg.pct
                    : lg.failedSteps.length ? lg.items(lg.failedSteps.length) + " did not install" : lg.job.state === "cancelled" ? "Cancelled. " + lg.done + " of " + lg.steps.length + " installed"
                    : lg.skippedN && lg.done === 0 ? "Skipped " + lg.items(lg.skippedN)
                    : "Installed " + lg.done + " of " + lg.steps.length + (lg.skippedN ? " · " + lg.skippedN + " skipped" : "") }
            // the clock counts only the time Form Studio itself works: it stops while only the person can move the setup on
            Txt { kind: "fine"; mono: true; anchors.verticalCenter: parent.verticalCenter; visible: !!lg.job; text: lg.job ? Math.round(lg.job.seconds) + " s" + (lg.onlyYou ? " · paused" : "") : "" }
            Tag { visible: !!lg.job && !!lg.job.fake; text: "simulated"; kind: "simulated"; anchors.verticalCenter: parent.verticalCenter } }
        Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 4
            Btn { objectName: "installLogCopy"; small: true; kind: "quiet"; visible: lg.lines.length > 0
                readonly property int st: lg.copied
                icon: st === 1 ? "check" : "copy"; text: st === 1 ? "Copied" : st === -1 ? "Select and copy" : "Copy log"
                tip: st === -1 ? "The system did not take it: the log is open and selected, press " + (Bridge.platform === "darwin" ? "⌘C" : "Ctrl+C") : "Copies every line of the log"
                onClicked: lg.copyLog() }
            Btn { objectName: "installLogToggle"; small: true; kind: "quiet"
                icon: lg.open ? "chevron_up" : "chevron_down"; text: (lg.open ? "Hide the log" : "Show the log") + " · " + lg.lines.length
                onClicked: Store.installLogOpen = !Store.installLogOpen } } }
    // What did not install, each with why and what to do: Retry, its download page, the command to run by hand. A
    // failure never pauses setup: the rest finished, and nothing here holds Form Studio up.
    Rectangle { objectName: "installFailed"; visible: !lg.running && lg.failedSteps.length > 0; width: parent.width
        height: fc.implicitHeight + 24; radius: 14; color: Theme.alpha(Theme.signal, 0.07)
        Column { id: fc; x: 14; y: 12; width: parent.width - 28; spacing: 10
            Item { width: parent.width; height: 24
                Row { spacing: 8; anchors.verticalCenter: parent.verticalCenter
                    Icon { name: "circle_alert"; size: 14; color: Theme.signal; anchors.verticalCenter: parent.verticalCenter }
                    Txt { font.weight: Theme.wSemi; anchors.verticalCenter: parent.verticalCenter
                        text: lg.items(lg.failedSteps.length) + " did not install. Everything else is set up." } }
                Btn { objectName: "installRetryAll"; visible: lg.failedSteps.length > 1; small: true; kind: "primary"; icon: "refresh_cw"
                    text: "Retry all"; enabled: !Store.installing; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    onClicked: lg.retry(lg.failedSteps.map(function (s) { return s.id })) } }
            Repeater { model: lg.failedSteps
                Column { id: fr; required property var modelData; width: fc.width; spacing: 6
                    readonly property var help: modelData.help || ({})
                    Txt { width: parent.width; font.weight: Theme.wMedium; text: lg.label(fr.modelData) }
                    Txt { width: parent.width; kind: "fine"; tone: 2; text: fr.modelData.message || "It did not finish." }
                    // a Form Studio Live remedy for this failure: what it means and the one thing to do
                    Row { objectName: "installRemedyLine"; visible: !!fr.modelData.remedy; width: parent.width; spacing: 8
                        Tag { id: rtag; text: "updated guidance"; anchors.top: parent.top }
                        Txt { width: parent.width - rtag.width - 8; kind: "fine"
                            text: fr.modelData.remedy ? fr.modelData.remedy.message + (fr.modelData.remedy.hint ? " " + fr.modelData.remedy.hint : "") : "" } }
                    Repeater { model: fr.help.commands || []
                        Rectangle { required property var modelData; width: fr.width; height: fcmd.implicitHeight + 16; radius: Theme.rSm; color: Theme.glassWell; border.color: Theme.rule
                            Txt { id: fcmd; x: 10; y: 8; width: parent.width - 96; mono: true; font.pixelSize: 11; wrapMode: Text.WrapAnywhere; text: parent.modelData }
                            Btn { small: true; kind: "quiet"; icon: "copy"; text: "Copy"; anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                                onClicked: { Bridge.copy(parent.modelData); Store.toast("Copied the command") } } } }
                    Row { spacing: 8
                        // its own Retry is beside it: a remedy's "retry" shows no second one (RemedyBtn.retryable false)
                        RemedyBtn { objectName: "installRemedy"; remedy: fr.modelData.remedy || null; surface: "setup"; kind: "default" }
                        Btn { objectName: "installRetry"; small: true; kind: lg.failedSteps.length > 1 ? "quiet" : "primary"; icon: "refresh_cw"; text: "Retry"
                            enabled: !Store.installing; onClicked: lg.retry([fr.modelData.id]) }
                        Btn { objectName: "installFailedSkip"; small: true; kind: "quiet"; text: "Skip"
                            tip: "Go on without it. Settings › Modules can install it later."; onClicked: lg.skipFailed(fr.modelData.id) }
                        Btn { objectName: "installFailedPage"; small: true; kind: "quiet"; icon: "external_link"; visible: !!fr.help.url
                            text: (fr.help.commands || []).length ? "How to do it by hand" : "Download page"
                            onClicked: Bridge.openLink(fr.help.url) }
                        Btn { small: true; kind: "quiet"; icon: "list"; text: lg.open ? "Hide the log" : "Show the log"
                            onClicked: Store.installLogOpen = !Store.installLogOpen } } } } } }
    // one segment per item. The model is the count, so a poll that brings the same steps again keeps the segments
    // (and the travelling light) instead of making them anew every 400 ms
    Row { width: parent.width; spacing: 4
        Repeater { model: lg.steps.length
            Rectangle { id: seg; required property int index
                readonly property var modelData: lg.steps[index] || ({ id: "", state: "" })
                width: (lg.width - (lg.steps.length - 1) * 4) / Math.max(1, lg.steps.length); height: 4; radius: 2
                color: modelData.state === "done" ? Theme.pass : modelData.state === "failed" && !lg.skippedFailed[(lg.job ? lg.job.id : "") + "/" + modelData.id] ? Theme.signal
                    : modelData.state === "failed" ? Theme.ink4 : modelData.state === "needs_user" ? Theme.amber
                    : modelData.state === "skipped" ? Theme.ink4 : modelData.state === "running" ? Theme.alpha(Theme.datum, 0.3) : Theme.rule2
                Behavior on color { Tint { duration: Theme.base } }
                // the item being installed: a light that travels, because how long a download takes is not known
                Rectangle { visible: seg.modelData.state === "running"; height: parent.height; width: Math.max(24, parent.width * 0.3); radius: 2; color: Theme.datum
                    SequentialAnimation on x { running: seg.modelData.state === "running" && lg.visible; loops: Animation.Infinite
                        NumberAnimation { from: 0; to: seg.width - Math.max(24, seg.width * 0.3); duration: 900; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 0; duration: 900; easing.type: Easing.InOutSine } } }
                HoverHandler { id: sh }
                Tip { show: sh.hovered; text: lg.label(seg.modelData) + " · " + seg.modelData.state + (seg.modelData.message ? " · " + seg.modelData.message : "") } } } }
    // the one thing only the person can do; the engine checks every few seconds and continues by itself
    Rectangle { objectName: "installYourTurn"; visible: !!lg.you; width: parent.width; height: yt.implicitHeight + 24; radius: 14
        color: Theme.alpha(Theme.amber, 0.09)
        Column { id: yt; x: 14; y: 12; width: parent.width - 28; spacing: 8
            Row { spacing: 8
                Icon { name: lg.you && lg.you.action && lg.you.action.kind === "signin" ? "shield_check" : "download"; size: 14; color: Theme.amber; anchors.verticalCenter: parent.verticalCenter }
                Txt { font.weight: Theme.wSemi; anchors.verticalCenter: parent.verticalCenter
                    text: !lg.you ? "" : "Waiting for you: " + (lg.you.action && lg.you.action.kind === "signin" ? "sign in" : lg.you.action && lg.you.action.kind === "command" ? "run one command" : "install " + lg.label(lg.you)) + ", or Skip" } }
            Txt { kind: "fine"; tone: 2; width: parent.width; text: lg.you && lg.you.action ? lg.you.action.text : "" }
            // a registration Form Studio could not do: the exact command, ready to copy (this installation's path)
            Repeater { model: lg.you && lg.you.action && lg.you.action.commands ? lg.you.action.commands : []
                Rectangle { required property var modelData; width: yt.width; height: cmdTxt.implicitHeight + 16; radius: Theme.rSm; color: Theme.glassWell; border.color: Theme.rule
                    Txt { id: cmdTxt; x: 10; y: 8; width: parent.width - 96; mono: true; font.pixelSize: 11; wrapMode: Text.WrapAnywhere; text: parent.modelData }
                    Btn { small: true; kind: "quiet"; icon: "copy"; text: "Copy"; anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                        onClicked: { Bridge.copy(parent.modelData); Store.toast("Copied the command") } } } }
            Row { spacing: 8
                Btn { small: true; kind: "primary"; icon: "external_link"; visible: !!lg.you && !!lg.you.action && !!lg.you.action.url
                    text: lg.you && lg.you.action && lg.you.action.kind === "signin" ? "Open the sign-in page" : lg.you && lg.you.action && lg.you.action.kind === "command" ? "How to do it by hand" : "Open the download page"
                    onClicked: Bridge.openLink(lg.you.action.url) }
                Btn { small: true; kind: "quiet"; text: "Skip this"; onClicked: Store.skipInstall(lg.you.id) }
                Row { spacing: 6; anchors.verticalCenter: parent.verticalCenter
                    Spinner { size: 11; anchors.verticalCenter: parent.verticalCenter }
                    Txt { kind: "fine"; text: "Checking every few seconds"; anchors.verticalCenter: parent.verticalCenter } } } } }
    // the newest line, while the drawer is closed
    Txt { visible: !lg.open && lg.lines.length > 0; width: parent.width; mono: true; font.pixelSize: 11; tone: 3
        elide: Text.ElideRight; wrapMode: Text.NoWrap
        text: lg.lines.length ? (lg.lines[lg.lines.length - 1].kind === "cmd" ? "$ " : "") + lg.lines[lg.lines.length - 1].text : "" }
    // the whole log: text a person can select and copy (a line, a few, or all of it with Copy log), never pictures of
    // lines. One TextEdit, so a selection runs across lines; it follows the newest line unless the person scrolled up
    // to read or is selecting.
    function plain() { return lg.lines.map(function (l) { return (l.kind === "cmd" ? "$ " : "") + l.text }).join("\n") }
    function esc(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    readonly property string rich: lg.lines.map(function (l) {
        var c = l.kind === "cmd" ? Theme.ink : l.kind === "err" ? Theme.signal : l.kind === "note" ? Theme.amber : Theme.ink3
        return "<span style=\"color:" + c + "\">" + lg.esc((l.kind === "cmd" ? "$ " : "") + l.text) + "</span>" }).join("<br>")
    Rectangle { objectName: "installLogBody"; visible: lg.open; width: parent.width; height: 168; radius: Theme.rMd; color: Theme.glassWell; border.color: Theme.rule; clip: true
        Flickable {
            id: list; objectName: "installLogScroll"; anchors.fill: parent; anchors.margins: 8; anchors.rightMargin: 4; clip: true
            boundsBehavior: Flickable.StopAtBounds; contentWidth: width; contentHeight: logText.implicitHeight
            interactive: false                                      // a drag selects text; the wheel and the bar scroll
            readonly property bool atEnd: contentY >= contentHeight - height - 24
            property bool follow: true
            WheelHandler { acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: function (e) {
                    var d = e.pixelDelta.y !== 0 ? e.pixelDelta.y : e.angleDelta.y / 3
                    list.contentY = Math.max(0, Math.min(list.contentHeight - list.height, list.contentY - d))
                    list.follow = list.atEnd } }
            function toEnd() { if (follow && !logText.selectedText) contentY = Math.max(0, contentHeight - height) }
            onContentHeightChanged: Qt.callLater(toEnd)
            onVisibleChanged: if (visible) { follow = true; Qt.callLater(toEnd) }
            ScrollBar.vertical: ScrollBar { width: 6; onPressedChanged: if (!pressed) list.follow = list.atEnd }
            TextEdit {
                id: logText; objectName: "installLogText"
                width: list.width - 8
                readOnly: true; selectByMouse: true; persistentSelection: true
                textFormat: TextEdit.RichText; wrapMode: TextEdit.WrapAnywhere
                text: lg.rich
                font.family: Theme.mono; font.pixelSize: 11
                color: Theme.ink3; selectionColor: Theme.alpha(Theme.datum, 0.35); selectedTextColor: Theme.ink
                renderType: Theme.textRender
                Accessible.role: Accessible.StaticText
                Accessible.name: lg.plain()
            } }
    }
    property int copied: 0
    function copyLog() {
        var ok = Bridge.copy(lg.plain())
        lg.copied = ok ? 1 : -1
        copiedT.restart()
        if (!ok) { Store.installLogOpen = true; Qt.callLater(function () { logText.selectAll() }) }   // ready for Ctrl/Cmd+C
        return ok }
    Timer { id: copiedT; interval: 1800; onTriggered: lg.copied = 0 }
}
