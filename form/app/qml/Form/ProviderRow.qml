import QtQuick
import FormNative

// One provider you added by URL, in Settings › Agents › Your providers, in the row grammar of StateRow: Ready or Not
// answering, with Test as its one action. `p` is its entry from GET /providers (never the key), `a` its agent from
// GET /chat (models, availability). Test asks one model, on your click, whether it calls tools or takes images
// (POST /providers/probe: a few tokens); the answer is kept and shown in the model menu. Edit and Remove are behind
// the chevron; Remove asks once and deletes its key too.
StateRow {
    id: pr
    property var p: ({})
    property var a: null
    signal edit()
    signal changed()
    property bool testing: false
    property bool confirm: false
    property string testModel: ""
    property var probe: null
    property bool working: false
    readonly property var models: a && a.models ? a.models.filter(function (m) { return m.id !== "default" }) : []
    readonly property bool up: !!a && a.available
    sid: p.id || ""
    anchor: "provider:" + (p.id || "")
    moreName: "providerMore"
    name: p.name || ""
    // never "Looking…" for ever: chat off says so with its button; a provider missing from the agent list after a
    // look says so with Look again; only while a look is running does it say Looking
    readonly property bool off: !Store.chatOn
    readonly property bool looking: !a && Store.agentsChecking
    line: off && !up ? "Chat is off, so Form Studio does not use this provider. Turn on chat to use it."
        : up ? models.length + (models.length === 1 ? " model" : " models")
               + ({ yes: " · tools supported", some: " · tools on some models", no: " · no tool support listed", unknown: " · tool support not listed" })[p.tools || "unknown"]
               + (p.key_set ? " · key stored privately, not shown again" : p.local ? " · no key" : "")
        : a ? (a.why || "Not answering.") : looking ? "Looking…" : "Not checked yet. Press Look again."
    lineColor: up || looking ? Theme.ink2 : Theme.amber
    meta: p.format || ""
    tag: up ? (off ? "Chat off" : "Ready") : off ? "Chat off" : a ? "Not answering" : looking ? "Looking" : "Not checked"
    tagTint: up && !off ? Theme.pass : looking ? Theme.ink2 : Theme.amber
    dot: up && !off ? Theme.pass : looking ? "transparent" : Theme.amber
    ring: looking
    function test(what) {
        pr.working = true; pr.probe = null
        Store.post("/providers/probe", { id: pr.p.id, model: pr.testModel || (pr.models[0] || {}).id, what: what }).then(function (r) {
            pr.working = false; pr.probe = r.probe; Store.refreshAgents(); pr.changed()
        }, function (e) { pr.working = false; Store.fail(e) })
    }
    action: [
        Btn { objectName: "providerChatOn"; visible: pr.off; small: true; kind: "quiet"; icon: "power"; text: "Turn on chat"
            onClicked: Store.turnOnChat() },
        Btn { objectName: "providerLookAgain"; visible: !pr.off && !pr.up && !pr.looking; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"
            onClicked: Store.refreshAgents() },
        Btn { objectName: "providerTest"; visible: pr.up && !pr.off; small: true; kind: "quiet"; icon: "flask_conical"; text: "Test"; active: pr.testing
            tip: "Ask one model whether it calls tools or takes images"; onClicked: pr.testing = !pr.testing } ]
    // test one model: does it call tools, does it take images
    below: Rectangle { visible: pr.testing; width: parent ? parent.width : 0; height: tcol.implicitHeight + 20; radius: Theme.rMd; color: Theme.glassWell; border.color: Theme.rule
        Column { id: tcol; x: 10; y: 10; width: parent.width - 20; spacing: 8
            Txt { kind: "fine"; width: parent.width
                text: "Sends one short message to the model you pick (a few tokens, billed like any other). Form Studio's agent needs tool calls." }
            Row { spacing: 8
                Pick { width: Math.min(320, tcol.width - 260); value: pr.testModel || (pr.models[0] || {}).id
                    model: pr.models.map(function (m) { return { value: m.id, text: m.label + (m.tools === true ? "  ✓ tools" : m.tools === false ? "  · no tools" : "") } })
                    onPicked: function (v) { pr.testModel = v; pr.probe = null } }
                Btn { small: true; text: "Tool calls"; icon: "wrench"; busy: pr.working; enabled: pr.models.length > 0; anchors.verticalCenter: parent.verticalCenter
                    objectName: "providerProbeTools"; onClicked: pr.test("tools") }
                Btn { small: true; text: "Images"; icon: "image"; enabled: !pr.working && pr.models.length > 0; anchors.verticalCenter: parent.verticalCenter
                    onClicked: pr.test("images") } }
            Txt { visible: !!pr.probe; kind: "fine"; width: parent.width
                color: !pr.probe ? Theme.ink3 : pr.probe.result === true ? Theme.pass : pr.probe.result === false ? Theme.signal : Theme.amber
                text: pr.probe ? pr.probe.model + ": " + pr.probe.message : "" } } }

    Txt { kind: "fine"; tone: 3; mono: true; font.pixelSize: 11; width: parent ? parent.width : 0; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; text: pr.p.base || "" }
    Row { spacing: 8; visible: !pr.confirm
        Btn { small: true; kind: "quiet"; icon: "pencil"; text: "Edit"; objectName: "providerEdit"; onClicked: pr.edit() }
        Btn { small: true; kind: "quiet"; icon: "trash_2"; text: "Remove…"; objectName: "providerRemove"; onClicked: pr.confirm = true } }
    Row { spacing: 8; visible: pr.confirm
        Txt { kind: "fine"; tone: 2; anchors.verticalCenter: parent.verticalCenter; text: "Removes " + (pr.p.name || "it") + " and the key Form Studio kept for it." }
        Btn { small: true; kind: "danger"; icon: "trash_2"; text: "Remove"; objectName: "providerRemoveYes"
            onClicked: Store.post("/providers/remove", { id: pr.p.id }).then(function () {
                Store.toast("Removed " + pr.p.name, "Its key was deleted from this computer."); pr.confirm = false; Store.refreshAgents(); pr.changed() }, Store.fail) }
        Btn { small: true; kind: "quiet"; text: "Keep"; onClicked: pr.confirm = false } }
}
