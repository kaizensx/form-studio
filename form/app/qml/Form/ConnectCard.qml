import QtQuick

// "Connect an agent", where it is needed: the chat when no agent works and the model menu (Settings › Agents has
// the same rows, with its status strip).
// Lists what is on this computer (GET /connect, form/connect.py) and recommends ONE: an installed, signed-in agent >
// an installed one to sign in > one to install > a model on this computer (no account). One button runs the whole
// chain in sight: install, sign in in a terminal window, check again, a tiny real test message (Store.connectAgent).
Column {
    id: cc
    objectName: "connectCard"
    property bool compact: false                  // the chat: a narrower column, the other choices folded
    property bool showOthers: !compact
    signal useFromApp()                           // "Use Form Studio from your app" was pressed
    readonly property var info: Store.connectInfo
    readonly property string recId: info ? info.recommended || "" : ""
    readonly property var rec: recId ? Store.connectRow(recId) : null
    readonly property var run: Store.connectRun && Store.connectRun.id === recId ? Store.connectRun : null
    readonly property var others: info ? info.chat.filter(function (r) { return r.id !== cc.recId }) : []
    spacing: 12
    Component.onCompleted: Store.loadConnect()

    function verb(r) {
        if (!r || !r.action) return ""
        if (r.action.kind === "test" && r.signed_in === true) return "Test and use"
        return r.action.label
    }
    function dot(r) {
        return r.state === "ready" ? Theme.pass : r.state === "signin" ? Theme.amber : Theme.ink4
    }

    // the real reason chat cannot answer, when it is not "nothing is set up" (Store.chatBlocker): chat turned off, an
    // agent to sign in or to test, another agent that is ready. Its one button does it; the list below stays.
    readonly property var blocker: Store.chatBlocker && Store.chatBlocker.kind !== "install" ? Store.chatBlocker : null
    Column { objectName: "connectBlocker"; visible: !!cc.blocker; width: parent.width; spacing: 8
        Txt { objectName: "connectBlockerTitle"; kind: cc.compact ? "lead" : "h3"; width: parent.width; font.weight: Theme.wSemi; text: cc.blocker ? cc.blocker.title : "" }
        Txt { tone: 2; width: parent.width; lineHeight: 1.35; font.pixelSize: 13; visible: text !== ""; text: cc.blocker ? cc.blocker.text : "" }
        Btn { objectName: "connectBlockerAct"; kind: "primary"; small: cc.compact; text: cc.blocker ? cc.blocker.label : ""
            onClicked: Store.runChatBlocker(cc.blocker) } }
    Txt { kind: cc.compact ? "lead" : "h3"; width: parent.width; font.weight: Theme.wSemi; text: "Connect an agent"; visible: !cc.blocker }
    Txt { tone: 2; width: parent.width; lineHeight: 1.35; font.pixelSize: 13; visible: !cc.blocker
        text: "Chat here runs an agent on your own account, with all of Form Studio's tools. One button installs it, opens its sign-in and sends a test message." }

    Txt { visible: !cc.info; tone: 3; text: Store.connectLoading ? "Looking for agents on this computer…" : "Could not look for agents."; font.pixelSize: 13 }

    // ── the one recommendation ──
    Rectangle {
        id: recBox; objectName: "connectRecommended"
        visible: !!cc.rec; width: parent.width; radius: 14; color: Theme.glass
        border.width: 1; border.color: Theme.alpha(Theme.datum, 0.35)
        implicitHeight: recCol.implicitHeight + 28
        Column { id: recCol; x: 16; y: 14; width: parent.width - 32; spacing: 6
            Row { spacing: 8; width: parent.width
                Rectangle { width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter; color: cc.rec ? cc.dot(cc.rec) : Theme.ink4 }
                Txt { text: cc.rec ? cc.rec.label : ""; font.weight: Theme.wSemi; anchors.verticalCenter: parent.verticalCenter }
                Tag { text: "Recommended"; tint: Theme.datum; anchors.verticalCenter: parent.verticalCenter } }
            Txt { objectName: "connectRecLine"; width: parent.width; font.pixelSize: 13; color: Theme.ink2; text: cc.rec ? cc.rec.line : "" }
            Txt { kind: "fine"; tone: 3; width: parent.width; wrapMode: Text.Wrap; visible: text !== ""; text: cc.rec ? cc.rec.how || "" : "" }
            // the chain, every step in sight
            Column { visible: !!cc.run; width: parent.width; spacing: 6; topPadding: 4
                Repeater { model: cc.run ? cc.run.steps : []
                    Row { required property var modelData; spacing: 8; width: parent.width
                        Item { width: 16; height: 16
                            Spinner { anchors.centerIn: parent; size: 13; visible: modelData.state === "run" }
                            Icon { anchors.centerIn: parent; size: 14; visible: modelData.state !== "run"
                                name: modelData.state === "done" ? "circle_check" : modelData.state === "fail" ? "circle_alert"
                                    : modelData.state === "you" ? "user" : modelData.state === "skip" ? "check" : "circle"
                                color: modelData.state === "done" ? Theme.pass : modelData.state === "fail" ? Theme.signal
                                     : modelData.state === "you" ? Theme.amber : Theme.ink4 } }
                        Column { width: parent.width - 24; spacing: 1
                            Txt { text: modelData.label; font.pixelSize: 13; font.weight: modelData.state === "run" || modelData.state === "you" ? Theme.wMedium : Theme.wBody
                                color: modelData.state === "wait" ? Theme.ink3 : Theme.ink }
                            Txt { kind: "fine"; tone: modelData.state === "fail" ? 1 : 3; width: parent.width; wrapMode: Text.Wrap
                                visible: text !== ""; text: modelData.note || ""
                                color: modelData.state === "fail" ? Theme.signal : Theme.ink3 } } } } }
            InstallLog { visible: !!cc.run && Store.installFrom === "connect" && cc.run.steps[0].key === "install" && cc.run.steps[0].state !== "done"
                width: parent.width; place: "connect" }
            Row { spacing: 8; topPadding: 4
                Btn { objectName: "connectGo"; kind: "primary"; small: cc.compact
                    visible: !cc.run || cc.run.state === "failed" || (cc.run.state === "done" && !cc.rec.test)
                    icon: cc.rec && cc.rec.action && cc.rec.action.kind === "open" ? "external_link" : "zap"
                    text: cc.run && cc.run.state === "failed" ? "Try again" : cc.verb(cc.rec)
                    onClicked: Store.connectAgent(cc.recId) }
                Btn { objectName: "connectSignedIn"; kind: "primary"; small: cc.compact; visible: !!cc.run && cc.run.state === "you"
                    icon: "check"; text: "I signed in"; tip: "Go on to the test message"; onClicked: Store.connectSignedIn() }
                Btn { visible: !!cc.run && cc.run.state === "you"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Open the window again"
                    onClicked: Store.connectSignIn(cc.recId) }
                Txt { visible: !!cc.run && cc.run.state === "done" && !!cc.rec.test && cc.rec.test.ok; anchors.verticalCenter: parent.verticalCenter
                    color: Theme.pass; font.pixelSize: 13; font.weight: Theme.wMedium; text: "Connected. New conversations use " + (cc.rec ? cc.rec.label : "") + "." } } } }

    // ── the other choices on this computer ──
    Btn { visible: cc.compact && cc.others.length > 0; small: true; kind: "quiet"; icon: cc.showOthers ? "chevron_up" : "chevron_down"
        text: cc.showOthers ? "Fewer choices" : "Other agents (" + cc.others.length + ")"; onClicked: cc.showOthers = !cc.showOthers }
    Rectangle { visible: cc.showOthers && cc.others.length > 0; width: parent.width; radius: 14; color: Theme.glass
        implicitHeight: oth.implicitHeight
        Column { id: oth; width: parent.width
            Repeater { model: cc.showOthers ? cc.others : []
                Item { id: orow; required property var modelData; required property int index
                    readonly property var t: Store.connectTest[modelData.id] || null
                    readonly property bool mine: !!Store.connectRun && Store.connectRun.id === modelData.id
                    width: oth.width; height: Math.max(ol.implicitHeight, 28) + 18
                    Rectangle { visible: orow.index > 0; width: parent.width - 28; x: 14; height: 1; color: Theme.rule }
                    Rectangle { x: 14; y: ol.y + 6; width: 7; height: 7; radius: 3.5; color: cc.dot(orow.modelData) }
                    Column { id: ol; x: 30; width: parent.width - 30 - ob.width - (orb.visible ? orb.width + 8 : 0) - 24; anchors.verticalCenter: parent.verticalCenter; spacing: 1
                        Txt { text: orow.modelData.label; font.pixelSize: 13; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; tone: 3; width: parent.width; wrapMode: Text.Wrap
                            text: orow.mine && Store.connectRun.state !== "done"
                                  ? Store.connectRun.steps.filter(function (x) { return x.state !== "wait" && x.state !== "skip" }).map(function (x) { return x.label + ": " + (x.note || x.state) }).slice(-1)[0] || orow.modelData.line
                                  : orow.t && orow.t.state === "done" ? (orow.t.ok ? "Connected: it replied “" + orow.t.reply + "”" : "Test failed: " + (orow.t.hint || orow.t.error))
                                  : orow.modelData.line } }
                    // the failed test's Form Studio Live remedy (form/connect.py test.remedy): its one button
                    RemedyBtn { id: orb; objectName: "connectRemedy"; anchors.right: ob.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        remedy: orow.t && orow.t.state === "done" && !orow.t.ok ? orow.t.remedy || null : null; surface: "connect"; kind: "default" }
                    Btn { id: ob; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; small: true
                        kind: "quiet"; text: orow.mine && Store.connectRun.state === "you" ? "I signed in" : cc.verb(orow.modelData)
                        busy: (orow.mine && Store.connectRun.state === "running") || (!!orow.t && orow.t.state === "running")
                        icon: orow.modelData.action && orow.modelData.action.kind === "open" ? "external_link" : ""
                        onClicked: orow.mine && Store.connectRun.state === "you" ? Store.connectSignedIn() : Store.connectAgent(orow.modelData.id) } } } } }

    Row { spacing: 8; visible: !!cc.info
        Btn { objectName: "connectFromApp"; small: true; kind: "quiet"; icon: "share_2"; text: "Use Form Studio from your app instead…"
            tip: "Cursor, Claude Desktop, VS Code, Antigravity: Form Studio's tools inside them"; onClicked: cc.useFromApp() }
        Btn { small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"; busy: Store.connectLoading
            onClicked: { Store.loadConnect(); Store.refreshAgents() } } }
}
