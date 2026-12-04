import QtQuick
import QtQuick.Controls
import FormNative
import "F.js" as F

// The first run (wave T, form/firstrun.py), once, after the launcher (Welcome.qml) has set Form Studio up.
//   over Home, one pane of glass, four short steps:
//     welcome · who designs with you (only the agents really found here) · what it is for (a 3D model, or 3D printing
//     and a printer if they print) · three parts to try, each a real brief built in the kernel
//   over the part that opened: the first edit (one real parameter change, a new revision), then a tour of five places
//   (Tour.qml): the composer, the stages, the tree (the Program), the tool dock, the palette. The tour waits while the agent works.
// Every step can be skipped; "Skip" ends it for good. Help › Show Me Around brings the tour back.
// Lightdesk: glass over the room, one cyan, Geist, nothing under 11 px.
Item {
    id: fr
    objectName: "firstRun"
    readonly property var st: Store.firstRun
    readonly property string step: st ? st.step : "welcome"
    readonly property var cardSteps: ["welcome", "agent", "purpose", "try"]
    readonly property int at: cardSteps.indexOf(step)
    readonly property bool carded: at >= 0 && Store.screen === "home"
    readonly property bool coaching: step === "edit" && Store.screen === "work" && !!st && Store.pid === st.sample
    readonly property bool touring: step === "tour" && Store.screen === "work"
    property string building: ""              // the part being built for real
    property string purpose: Store.newPurposeEffective === "print" ? "print" : "model"
    readonly property var ready: Store.chatAgents.filter(function (a) { return a.available })
    function go(name) { Store.firstRunStep(name) }
    function next() { go(cardSteps[Math.min(cardSteps.length - 1, at + 1)]) }
    // where the tour comes back from: the Help menu on macOS, the window's menu (☰) elsewhere; the palette everywhere
    readonly property string againWhere: Theme.mac ? "Help › Show Me Around" : "The menu (☰) › Show me around"
    function skip() { Store.finishFirstRun("skipped"); Store.toast("Skipped", fr.againWhere + " brings the tour back.") }

    // ── the cards over Home ──────────────────────────────────
    // the veil reaches over the top bar too (the bar's capsules stand below its strip), so no capsule is half dimmed;
    // the strip itself keeps its clicks and its drag
    Rectangle { anchors.fill: parent; anchors.topMargin: -Theme.paneTop; visible: fr.carded; color: Theme.alpha(Theme.plate, Theme.dark ? 0.8 : 0.74)
        MouseArea { anchors.fill: parent; anchors.topMargin: Theme.paneTop; hoverEnabled: true; onWheel: function (w) { w.accepted = true } } }
    Glass {
        id: card; objectName: "firstRunCard"
        visible: fr.carded
        width: Math.min(620, parent.width - 48); height: cc.implicitHeight + 48 + foot.height
        anchors.centerIn: parent; anchors.verticalCenterOffset: -20
        radius: Theme.rPane
        Rectangle { anchors.fill: parent; radius: card.radius; color: Theme.alpha(Theme.plate1, card.blurred ? 0.82 : 0.92) }
        transform: Translate { id: cardShift }
        // a step arrives the way you are going (from the right forward, from the left back); the card stays put
        property int was: fr.at
        property int dir: 1
        ParallelAnimation { id: arrive
            Glide { target: cc; property: "opacity"; from: 0; to: 1; duration: Theme.screen }
            Glide { target: ccShift; property: "x"; from: Theme.shift(24) * card.dir; to: 0; duration: Theme.move(Theme.screen) } }
        Connections { target: fr; function onStepChanged() {
            card.dir = fr.at >= card.was ? 1 : -1; card.was = fr.at; arrive.restart()
            try { cc.Accessible.announce("Step " + (fr.at + 1) + " of " + fr.cardSteps.length, Accessible.Polite) } catch (e) {}
        } }
        Column {
            id: cc; x: 32; y: 30; width: parent.width - 64; spacing: 18; transform: Translate { id: ccShift }
            Row { spacing: 8
                Repeater { model: fr.cardSteps.length
                    Rectangle { required property int index; width: index === fr.at ? 22 : 7; height: 7; radius: 3.5
                        color: index <= fr.at ? Theme.datum : Theme.rule2
                        Behavior on width { NumberAnimation { duration: Theme.base } } } } }
            Column { width: parent.width; spacing: 8
                Txt { kind: "cap"; color: Theme.datum
                    text: ["Welcome", "Your agent", "What it is for", "Try a part"][Math.max(0, fr.at)] }
                Txt { objectName: "firstRunTitle"; kind: "h1"; width: parent.width; font.pixelSize: 30; font.letterSpacing: -1.2
                    text: fr.step === "welcome" ? "Describe it. Form Studio engineers it."
                        : fr.step === "agent" ? "Who designs with you"
                        : fr.step === "purpose" ? "What will you make?"
                        : "Build a first part, for real" }
                Txt { kind: "lead"; tone: 2; width: parent.width; lineHeight: 1.35
                    text: fr.step === "welcome" ? "Every design is real, editable CAD from a kernel, and every number says how it is known: computed, specified, assumed or measured by you. A minute here: your agent, what you make, and a first part you change yourself."
                        : fr.step === "agent" ? "The agent designs in the conversation, with Form Studio's tools, on your own account or computer. Pick the one to start with; each conversation can use another."
                        : fr.step === "purpose" ? "New designs start as what you choose here. You can say otherwise in any request, and change it in Settings."
                        : "Each one is a real brief. Pick one: the kernel builds it now, and then you make the first change." } }

            // agent: only what was found on this computer
            Column { visible: fr.step === "agent"; width: parent.width; spacing: 8
                Repeater { model: fr.step === "agent" ? fr.ready : []
                    Rectangle { id: ag; required property var modelData
                        readonly property bool on: Store.chatAgent === modelData.id
                        objectName: "firstRunAgent_" + modelData.id
                        width: cc.width; height: 52; radius: Theme.rMd + 2
                        color: on ? Theme.alpha(Theme.datum, Theme.dark ? 0.1 : 0.07) : am.containsMouse ? Theme.glass2 : Theme.glass
                        border.color: on ? Theme.datum : Theme.dark ? Theme.glassEdge : Theme.rule; border.width: on ? 1.5 : 1
                        Behavior on color { Tint {} }
                        Icon { x: 16; anchors.verticalCenter: parent.verticalCenter; name: ag.modelData.kind === "api" ? (ag.modelData.local ? "cuboid" : "globe") : "monitor"; size: 16; color: ag.on ? Theme.datum : Theme.ink2 }
                        Column { x: 46; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 90; spacing: 2
                            Txt { text: ag.modelData.label; font.weight: Theme.wSemi; wrapMode: Text.NoWrap; elide: Text.ElideRight; width: parent.width }
                            Txt { kind: "fine"; tone: 2; wrapMode: Text.NoWrap; elide: Text.ElideRight; width: parent.width
                                text: ag.modelData.kind === "api" ? (ag.modelData.local ? "A local model: nothing leaves this computer" : "A model API, with your key") : "An agent app, on its own account" } }
                        Icon { visible: ag.on; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; name: "check"; size: 15; color: Theme.datum }
                        MouseArea { id: am; anchors.fill: parent; hoverEnabled: true; onClicked: Store.setChatChoice(ag.modelData.id) } } }
                Rectangle { visible: fr.ready.length === 0; width: cc.width; height: na.implicitHeight + 28; radius: Theme.rMd + 2; color: Theme.glass; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
                    Column { id: na; x: 16; y: 14; width: parent.width - 32; spacing: 8
                        Txt { font.weight: Theme.wSemi; text: "No agent was found here yet" }
                        Txt { kind: "fine"; tone: 2; width: parent.width; text: "Everything else works without one: the part you try next is built by the kernel, and you edit it by hand. Add an agent app, a model API key or a local model when you like." }
                        Btn { objectName: "firstRunSetupAgent"; small: true; icon: "settings"; text: "Set up an agent"; onClicked: { Store.setOnboardStep(1); Store.checkSoftware(); Store.welcome = true } } } } }

            // purpose: a 3D model or 3D printing; a printer only for someone who prints
            Column { visible: fr.step === "purpose"; width: parent.width; spacing: 10
                Row { id: pr; width: parent.width; spacing: 10
                    Repeater {
                        model: [{ id: "model", icon: "cuboid", title: "3D models", sub: "STEP, STL, 3MF and drawings, for any way of making it: CNC, laser, moulding, rendering" },
                                { id: "print", icon: "printer", title: "3D printing", sub: "The same CAD, checked for printing and sliced for your printer" }]
                        Rectangle { id: pc; required property var modelData
                            readonly property bool on: fr.purpose === modelData.id
                            objectName: "firstRunPurpose_" + modelData.id
                            width: (pr.width - 10) / 2; height: pcc.implicitHeight + 28; radius: Theme.rMd + 2
                            color: on ? Theme.alpha(Theme.datum, Theme.dark ? 0.1 : 0.07) : pm.containsMouse ? Theme.glass2 : Theme.glass
                            border.color: on ? Theme.datum : Theme.dark ? Theme.glassEdge : Theme.rule; border.width: on ? 1.5 : 1
                            Behavior on color { Tint {} }
                            Column { id: pcc; x: 16; y: 14; width: parent.width - 32; spacing: 6
                                Icon { name: pc.modelData.icon; size: 18; color: pc.on ? Theme.datum : Theme.ink2 }
                                Txt { text: pc.modelData.title; font.weight: Theme.wSemi }
                                Txt { kind: "fine"; tone: 2; width: parent.width; text: pc.modelData.sub } }
                            MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; onClicked: fr.purpose = pc.modelData.id } } } }
                Rectangle { visible: fr.purpose === "print"; width: parent.width; height: 48; radius: 24; color: Theme.glass; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
                    Txt { x: 18; width: parent.width - 36 - pb.width; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; wrapMode: Text.NoWrap; elide: Text.ElideRight
                        text: !Store.printOn ? "3D printing is off. Turning it on installs a slicer, only when you click."
                            : Store.printerName ? "Checked and sliced for " + Store.printerName : "A printer is optional: choose one now or later" }
                    Btn { id: pb; objectName: "firstRunPrinter"; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; small: true
                        icon: "printer"; text: !Store.printOn ? "Turn on 3D printing" : Store.printerName ? "Change printer" : "Choose a printer"
                        onClicked: Store.printOn ? Store.openSheet("printer") : Store.setCap("print", true) } }
                // sound is offered once, here, and stays off unless it is turned on (Feel.qml, Settings › Appearance)
                Rectangle { objectName: "firstRunSound"; width: parent.width; height: 48; radius: 24; color: Theme.glass; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
                    Component.onCompleted: Feel.soundOffered = true
                    Txt { x: 18; width: parent.width - 36 - sndT.width; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; wrapMode: Text.NoWrap; elide: Text.ElideRight
                        text: "A short sound when a build finishes or the agent waits for you, while you are in another window" }
                    Toggle { id: sndT; objectName: "firstRunSoundToggle"; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                        checked: Feel.sound !== "off"; onToggled: function (on) { Feel.sound = on ? "subtle" : "off"; Feel.soundAway = true; if (on) Feel.play("tick") } } } }

            // three parts to try: real briefs
            Column { visible: fr.step === "try"; width: parent.width; spacing: 8
                Repeater { model: fr.st && fr.step === "try" ? fr.st.samples : []
                    Rectangle { id: sc; required property var modelData
                        objectName: "firstRunSample_" + modelData.id
                        readonly property bool mine: fr.building === modelData.id
                        width: cc.width; height: 74; radius: Theme.rMd + 2
                        color: sm.containsMouse && !fr.building ? Theme.glass2 : Theme.glass
                        border.color: mine ? Theme.datum : sm.containsMouse && !fr.building ? Theme.alpha(Theme.datum, 0.5) : Theme.dark ? Theme.glassEdge : Theme.rule
                        opacity: fr.building && !mine ? 0.45 : 1
                        Behavior on color { Tint {} }
                        Rectangle { x: 14; anchors.verticalCenter: parent.verticalCenter; width: 40; height: 40; radius: 12; color: Theme.alpha(Theme.datum, Theme.dark ? 0.12 : 0.08)
                            Icon { anchors.centerIn: parent; name: sc.modelData.icon; size: 18; color: Theme.datum } }
                        Column { x: 68; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 68 - 110; spacing: 3
                            Txt { text: sc.modelData.title; font.weight: Theme.wSemi }
                            Txt { kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: "“" + sc.modelData.brief + "”" } }
                        Row { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                            Spinner { visible: sc.mine; size: 12; anchors.verticalCenter: parent.verticalCenter }
                            Txt { kind: "fine"; color: sc.mine ? Theme.datum : Theme.ink3; anchors.verticalCenter: parent.verticalCenter; text: sc.mine ? "Building…" : "Build it" } }
                        MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; enabled: !fr.building; onClicked: fr.build(sc.modelData.id) } } }
                Txt { kind: "fine"; width: parent.width; text: "Built on this computer in the CAD kernel. It is yours to change or delete like any design." }
                // optional, never installed from here: the Study library is offered in Settings › Modules
                Rectangle { objectName: "firstRunLibrary"; visible: !!(fr.st && fr.st.suggest_library); width: parent.width; height: 48; radius: 24
                    color: Theme.glass; border.color: Theme.dark ? Theme.glassEdge : Theme.rule
                    Txt { x: 18; width: parent.width - 36 - lb.width; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; wrapMode: Text.NoWrap; elide: Text.ElideRight
                        text: "Optional: a study library of real CAD models for the agent (1.2 GB)" }
                    Btn { id: lb; objectName: "firstRunLibraryOpen"; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; small: true
                        icon: "library"; text: "See it in Settings"; onClicked: Store.openSettings("software") } } }
        }
        Item { id: foot; anchors.bottom: parent.bottom; width: parent.width; height: 72
            Rectangle { x: 32; width: parent.width - 64; height: 1; color: Theme.rule }
            Row { x: 24; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                Btn { kind: "quiet"; icon: "arrow_left"; text: "Back"; visible: fr.at > 0 && !fr.building; onClicked: fr.go(fr.cardSteps[fr.at - 1]) }
                Btn { objectName: "firstRunSkip"; kind: "quiet"; text: "Skip"; visible: !fr.building; tip: fr.againWhere + " brings it back"; onClicked: fr.skip() } }
            Btn { objectName: "firstRunNext"; anchors.right: parent.right; anchors.rightMargin: 32; anchors.verticalCenter: parent.verticalCenter
                visible: fr.step !== "try"; kind: "primary"; large: true; icon: "arrow_right"; autoBusy: false
                text: fr.step === "welcome" ? "Show me" : "Continue"
                onClicked: { if (fr.step === "purpose") fr.keepPurpose(); fr.next() } } }
    }
    function keepPurpose() {
        Store.setNewPurpose(fr.purpose === "print" && Store.printOn ? "print" : "")
        if (Store.printOn) Store.saveConfig({ "general.new_designs": fr.purpose === "print" ? "print" : "model" }, true)
    }
    function build(id) {
        fr.building = id
        Store.post("/firstrun/sample", { id: id, purpose: fr.purpose === "print" && Store.printOn ? "print" : "model" }).then(function (r) {
            Store.firstRun = Object.assign({}, Store.firstRun, { step: "edit", sample: r.project, edit: r.edit })
            fr.edit = r.edit
            if (r.job) Store.track(r.job)
            Store.reloadStudio().then(function () { Store.open(r.project); fr.building = "" })
        }, function (e) { fr.building = ""; Store.fail(e) })
    }

    // ── the first edit, over the part that opened ─────────────
    property var edit: st && st.edit ? st.edit : null
    readonly property var param: {
        if (!fr.coaching || !Store.data || !fr.edit) return null
        var ps = Store.data.recipe ? Store.data.recipe.params : []
        for (var i = 0; i < ps.length; i++) if (ps[i].key === fr.edit.param) return ps[i]
        return null
    }
    readonly property var now: fr.param && Store.data ? Store.data.project.revisions.filter(function (r) { return r.n === Store.data.project.head })[0].values[fr.param.key] : undefined
    property bool edited: false
    property bool applying: false
    Glass {
        id: coach; objectName: "firstEdit"
        visible: fr.coaching
        width: Math.min(420, parent.width - 48); height: ec.implicitHeight + 36
        anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 96
        radius: Theme.rPane
        Rectangle { anchors.fill: parent; radius: coach.radius; color: Theme.alpha(Theme.plate1, coach.blurred ? 0.82 : 0.92); border.color: Theme.alpha(Theme.datum, 0.45) }
        Column { id: ec; x: 22; y: 18; width: parent.width - 44; spacing: 10
            Txt { kind: "cap"; color: Theme.datum; text: fr.edited ? "Your first edit is in" : "Your first edit" }
            Txt { kind: "h3"; width: parent.width; text: fr.edited ? "A new revision, built by the kernel" : (fr.edit ? fr.edit.say : "Change one number") }
            Txt { kind: "fine"; tone: 2; width: parent.width; lineHeight: 1.3
                text: fr.edited ? "The history keeps every revision: the Overview lists them, and any earlier one can be compared or made the head again."
                    : fr.param ? fr.param.label + " is " + F.fmt(fr.now, 1) + " " + (fr.param.unit || "") + " (" + (fr.param.provenance || "assumed") + "). Try " + fr.param.min + " to " + fr.param.max + " " + (fr.param.unit || "") + ": the kernel rebuilds it and keeps the change as a revision."
                    : "Waiting for the part to build…" }
            Item { width: parent.width; height: 34
            Row { visible: !fr.edited && !!fr.param; spacing: 8; anchors.verticalCenter: parent.verticalCenter
                Field { id: ev; objectName: "firstEditValue"; width: 120; numeric: true; unit: fr.param ? fr.param.unit || "" : ""; text: fr.edit ? String(fr.edit.to) : ""
                    onAccepted: apply.clicked(); onEdited: error = "" }
                Btn { id: apply; objectName: "firstEditApply"; kind: "primary"; icon: "check"; text: "Apply"; enabled: !fr.applying && ev.text.trim() !== "" && Number(ev.text) !== fr.now
                    onClicked: {
                        var v = {}; v[fr.param.key] = Number(ev.text); fr.applying = true
                        Store.ppost("/commit", { values: v, note: "First edit: " + fr.param.label + " " + F.fmt(fr.now, 1) + " → " + ev.text + " " + (fr.param.unit || ""), origin: "user" }).then(function (r) {
                            fr.edited = true; fr.applying = false
                            if (r.job) Store.track(r.job)
                            Store.refresh(true)
                        }, function (e) { fr.applying = false; ev.error = e && e.message ? e.message : "That did not build" }) } } }
                Btn { objectName: "firstEditTour"; visible: fr.edited; kind: "primary"; icon: "arrow_right"; text: "Show me around"; anchors.verticalCenter: parent.verticalCenter; onClicked: fr.go("tour") }
                Btn { kind: "quiet"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: fr.edited ? "I'm done" : "Skip"
                    onClicked: fr.edited ? Store.finishFirstRun("done") : fr.skip() } }
            Txt { visible: ev.error !== "" && !fr.edited; kind: "fine"; color: Theme.signal; width: parent.width; text: ev.error + (ev.error ? ". Nothing was kept." : "") } }
    }

    // ── the tour ───────────────────────────────────────────────
    Loader { anchors.fill: parent; active: fr.touring; sourceComponent: Tour { onFinished: Store.finishFirstRun("done") } }
}
