import QtQuick
import FormNative
import "F.js" as F

// The selected row of the Bench, opened under the list (direction I, decision 6): what it found, how that is known,
// what you get and what it needs, the exact request Run makes, and the buttons. No modal and no second pane: the list
// above stays as the way out. Everything it says is the engine's entry (form/studies.py); a row that has not run
// shows no number, and one that cannot run says what it needs.
Rectangle {
    id: card
    objectName: "benchCard"
    property var e: null
    property bool wide: false            // the Bench sheet's foot: the request and the buttons side by side
    readonly property bool off: !!e && (e.state === "unavailable" || e.state === "n/a")
    readonly property bool has: !!e && (e.state === "current" || e.state === "stale") && !!e.headline
    // the headline's first number stands large; the words around it say what it is
    readonly property var cut: { var m = has && e ? /^(.*?)(\d[\d.,]*(?:\s?(?:of|×|h|\/)\s?\d[\d.,]*)*)(.*)$/.exec(e.headline) : null
        return rcard.lead ? rcard.lead : m ? [m[2], (m[1] + " " + m[3]).replace(/\s+/g, " ").replace(/^[\s·]+|[\s·]+$/g, "")] : ["", has && e ? e.headline : ""] }
    // a step the entry needs before it can run (form/benchcards.py next_step): its setup, its module, a setting.
    // The button says that step, never a Run that does nothing (owner-fix-1)
    readonly property var step: e ? Store.benchStep(e) : null
    readonly property bool setupOpen: !!e && !!Store.strengthSetup && Store.strengthSetup.entry === e.id
    readonly property string action: !e || e.state === "running" || setupOpen ? "" : step ? (step.kind === "none" || step.kind === "start" ? "" : step.label || "")
        : off ? "" : e.by === "agent" ? "Ask your agent" : e.by === "person" ? "Go to the release"
        : e.state === "current" ? (opens && !drawn ? openWord : "Run again") : e.state === "stale" ? "Run for " + Store.revWord(e.head) : "Run"
    // what a current entry opens in the window (Store.openStudy); any other with a file shows the file
    readonly property var surfaces: ["simulate", "mass", "slicerOpen", "lighter", "share", "turntable", "render", "game", "parts", "catalogue", "servicePreflight", "fit", "orient", "exportProject"]
    readonly property bool surface: !!e && ((e.app || "").indexOf("map.") === 0 || surfaces.indexOf(e.app || "") >= 0)
    // an entry whose result is drawn on the part, or as the sheet, while its row is the selected one (Results.qml)
    readonly property bool drawn: Results.draws(e)
    readonly property bool filed: !!e && !!e.files && e.files.length > 0
    readonly property bool opens: !!e && e.state === "current" && e.by === "engine" && (surface || filed)
    readonly property string openWord: !e ? "" : (e.app || "").indexOf("map.") === 0 ? "Show on the part" : e.app === "simulate" ? "Play it" : e.app === "mass" ? "Show the centre of mass"
        : e.app === "slicerOpen" ? "Open in the slicer" : surface ? "Open" : "Show the file"
    function act() { if (!e) return; if (step) { Store.benchDo(e); return } if (drawn && e.state === "current") Store.runStudy(e.id, true); else if (opens && surface) Store.openStudy(e); else if (opens) Bridge.reveal(Bridge.fileUrl(e.files[0])); else Store.runStudy(e.id, e.state === "current") }
    // the foot of the card's buttons, in the card: a pane too short to show them keeps a copy at its own foot
    readonly property real actsFoot: col.y + acts.y + acts.height
    readonly property bool actsOn: acts.visible
    width: parent ? parent.width : 0
    height: e ? col.implicitHeight + 28 : 0; visible: !!e
    radius: 14; color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.045 : 0.035); border.color: Theme.rule
    Column { id: col; x: 14; y: 14; width: parent.width - 28; spacing: 9
        Item { width: parent.width; height: 20
            Txt { objectName: "cardName"; anchors.verticalCenter: parent.verticalCenter; font.weight: Theme.wSemi; font.pixelSize: 14; font.letterSpacing: -0.15; text: card.e ? card.e.label : ""
                width: parent.width - says.width - 26; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Rectangle { anchors.right: says.left; anchors.rightMargin: 7; anchors.verticalCenter: parent.verticalCenter; width: 6; height: 6; radius: 3
                readonly property string k: card.e ? Store.benchDot(card.e) : "none"
                readonly property color c: k === "ok" ? Theme.pass : k === "warn" || k === "stale" ? Theme.amber : k === "fail" ? Theme.signal : k === "live" ? Theme.datum : Theme.ink3
                color: k === "none" || k === "stale" ? "transparent" : c; border.width: k === "none" || k === "stale" ? 1 : 0; border.color: c }
            Txt { id: says; objectName: "cardState"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 3; wrapMode: Text.NoWrap
                text: card.e ? Store.benchSays(card.e) : "" } }
        // the number, then how it is known
        Flow { visible: card.has; width: parent.width; spacing: 8
            Txt { objectName: "cardNumber"; visible: text !== ""; text: card.cut[0]; mono: true; count: /^\d+$/.test(text); font.pixelSize: 28; font.weight: Font.Light; tone: 1; wrapMode: Text.NoWrap; height: 34; verticalAlignment: Text.AlignBottom }
            Txt { visible: text !== ""; text: card.cut[1]; tone: 2; width: Math.min(implicitWidth, col.width); height: 31; verticalAlignment: Text.AlignBottom; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Ev { objectName: "cardEvidence"; text: card.e ? (rcard.lead ? Store.evWord(card.e.evidence) : card.e.evidence || "") : ""; lit: true; height: 30; verticalAlignment: Text.AlignBottom } }
        Txt { visible: !!card.e && card.e.state === "failed"; width: parent.width; color: Theme.signal
            text: card.e && card.e.error ? (card.e.error.message || "It failed.") + (card.e.error.hint ? " " + card.e.error.hint : "") : "" }
        // a Form Studio Live remedy for this failure (form/studies.py error.remedy): what it means, and one button
        Row { objectName: "cardRemedy"; readonly property var rem: card.e && card.e.state === "failed" && card.e.error ? card.e.error.remedy || null : null
            visible: !!rem; width: parent.width; spacing: 8
            Tag { id: crt; text: "updated guidance"; anchors.top: parent.top }
            Txt { width: parent.width - crt.width - (crb.visible ? crb.width + 8 : 0) - 8; kind: "fine"
                text: parent.rem ? parent.rem.message + (parent.rem.hint ? " " + parent.rem.hint : "") : "" }
            RemedyBtn { id: crb; remedy: parent.rem; surface: "study"; kind: "default" } }
        Txt { visible: text !== "" && !card.drawn; width: parent.width; kind: "fine"; tone: 2; text: card.e && card.has ? card.e.detail || "" : "" }
        // what the result says, line by line (a strength study's convergence, a check's rules, a setup's operations)
        ResultCard { id: rcard; e: card.drawn ? card.e : null; width: parent.width }
        Txt { visible: text !== ""; width: parent.width; kind: "fine"; tone: 3; text: card.e ? card.e.note || "" : "" }
        // the strength studies the row holds, each with its state: one is changed or removed here (a study that cannot
        // run is never a dead end: its setup opens on it, and Save replaces it)
        Column { objectName: "cardStudies"; visible: !card.setupOpen && !!card.e && (card.e.id === "strength" || card.e.id === "print.strength") && (card.e.studies || []).length > 0
            width: parent.width; spacing: 2
            Repeater { model: card.e && card.e.studies ? card.e.studies : []
                Item { required property var modelData; width: col.width; height: 26
                    Txt { objectName: "cardStudy"; anchors.verticalCenter: parent.verticalCenter; width: parent.width - edit.width - rm.width - 12; kind: "fine"; tone: 2; elide: Text.ElideRight; wrapMode: Text.NoWrap
                        text: (modelData.name || modelData.id) + " · " + Store.benchSays({ state: modelData.state, head: card.e.head, rev: modelData.rev || modelData.last_rev }) }
                    Btn { id: edit; objectName: "cardStudyEdit"; anchors.right: rm.left; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; small: true; kind: "quiet"
                        visible: modelData.state !== "running"; text: "Edit"; tip: "Change its faces, loads or material; Save replaces it"
                        onClicked: Store.strengthSetup = { entry: card.e.id, edit: modelData.id } }
                    Btn { id: rm; objectName: "cardStudyRemove"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; small: true; kind: "quiet"; icon: "x"
                        visible: modelData.state !== "running"; tip: "Remove this study and its results"; onClicked: Store.removeStrength(modelData.id) } } } }
        // the strength setup, on the part, while it is open for this row
        Loader { active: card.setupOpen; visible: active; width: parent.width
            sourceComponent: StrengthSetup { width: col.width; e: card.e } }
        // what stands between this row and a result, in place: the step's reason, or what the engine last answered
        Txt { objectName: "cardStepWhy"; visible: text !== "" && !card.setupOpen; width: parent.width; kind: "fine"; color: Theme.strong(Theme.amber)
            text: card.step && card.step.why && !card.off ? card.step.why : "" }
        Txt { objectName: "cardSaid"; visible: text !== ""; width: parent.width; kind: "fine"; color: Theme.signal
            text: card.e && Store.benchSaid[card.e.id] ? Store.benchSaid[card.e.id] : "" }
        Repeater { model: !card.e || card.setupOpen ? [] : [["You get", card.e.doc || ""], ["Needs", card.off ? card.e.why || "" : ""], ["Made of", card.has ? "" : (card.e.inputs || []).join(", ")],
                                         ["File", card.e.files && card.e.files.length ? String(card.e.files[0]).replace(/^.*[\/\\]/, "") + (card.e.files.length > 1 ? " and " + (card.e.files.length - 1) + " more" : "") : ""]]
                                        .filter(function (r) { return r[1] !== "" })
            Item { required property var modelData; width: col.width; height: Math.max(16, dv.implicitHeight)
                Txt { kind: "fine"; tone: 3; text: modelData[0]; width: 58; wrapMode: Text.NoWrap }
                Txt { id: dv; x: 62; width: parent.width - 62; kind: "fine"; tone: 2; text: modelData[1] } } }
        Rectangle { visible: rq.text !== ""; width: parent.width; height: rq.implicitHeight + 14; radius: 8; color: Theme.glassWell
            // the request breaks where code reads on: at a space or a hyphen, or after an opening bracket, a comma or
            // an "=" (a zero-width break is offered there), never inside a name; only a name wider than the whole
            // line is cut where it must be. `request` is the text as Run sends it.
            Txt { id: rq; objectName: "cardRequest"; x: 9; y: 7; width: parent.width - 18; mono: true; font.pixelSize: 11; tone: 2; wrapMode: Text.Wrap
                readonly property string request: card.e && !card.off ? Store.benchRequest(card.e) : ""
                text: request.replace(/([(=,])/g, "$1\u200b") } }
        Row { id: acts; spacing: 8; visible: card.action !== "" || (!!card.e && card.e.state === "running") || (!!card.step && !!card.step.then && !card.setupOpen)
            Btn { objectName: "cardRun"; small: true; kind: "primary"; visible: card.action !== ""; text: card.action
                icon: card.step ? Store.benchStepIcon(card.step) : card.e && card.e.by === "agent" ? "sparkles" : ""; onClicked: card.act() }
            // a setup that leaves one more step (the module it runs, not installed here): that step too
            Btn { objectName: "cardThen"; small: true; visible: !!card.step && !!card.step.then && !card.setupOpen; text: card.step && card.step.then ? card.step.then.label : ""
                icon: "download"; onClicked: Store.installModule(card.step.then.module, card.step.then.label) }
            Btn { objectName: "cardAgain"; small: true; visible: card.opens && !card.drawn; text: "Run again"; onClicked: Store.runStudy(card.e.id, true) }
            Btn { small: true; kind: "quiet"; visible: !!card.e && card.e.state === "running"; busy: true; text: "Running…"; enabled: false }
            // a run under way stops here: the job stops at its next step and stores nothing
            Btn { objectName: "cardCancel"; small: true; kind: "quiet"; icon: "x"; visible: !!card.e && card.e.state === "running" && !!card.e.job
                text: "Stop"; tip: "Stop the run; nothing is stored"; onClicked: Store.cancelJob(card.e.job) }
            Btn { objectName: "cardReveal"; small: true; kind: "quiet"; visible: card.filed && !(card.opens && !card.surface); text: "Show the file"
                onClicked: Bridge.reveal(Bridge.fileUrl(card.e.files[0])) } }
    }
}
