import QtQuick
import FormNative
import QtQuick.Dialogs

// One mesh generator on Settings › Modules (form/generate): words or a picture to a mesh, rebuilt as CAD. The same
// row grammar as a module (StateRow). Each is off until its "Use in Form Studio" switch is on; a hosted one needs the
// person's own key, added on this row and kept in a private file (form/secrets.py); TRELLIS.2 runs on this computer
// from a folder the person installed it in. Turning one on sends nothing: Home › Or make › More › Generate shows what
// a run sends, to whom, before it sends it.
//
//   Not available   (not wired into Form Studio)     none          its licence and why
//   Needs a key     a hosted one without a key       Add key       the field, Get a key, where requests go
//   Not set up      TRELLIS.2 not found              Choose folder its requirements
//   Off / On        ready to use                     none          Use in Form Studio, Remove key, the licence
StateRow {
    id: gr
    property var g: ({ id: "", title: "", kind: "", implemented: true, enabled: false, ready: false, why: "", hosts: [], licence: "", licence_url: "", requirements: "", secret: "" })
    property var k: null                     // its key's state from GET /secrets: set, from_env (never the key itself)
    signal changed()
    readonly property bool hosted: g.kind === "hosted"
    readonly property bool hasKey: !!k && (k.set || k.from_env)
    readonly property bool setUp: !g.implemented ? false : hosted ? hasKey : !!g.installed
    property bool keying: false              // the key field is open
    sid: g.id
    anchor: "gen:" + g.id
    objectName: "generatorRow"
    moreName: "generatorMore"
    name: String(g.title || "").replace(/\s*\([^)]*\)\s*$/, "")
    line: (g.inputs && g.inputs.length === 1 && g.inputs[0] === "image" ? "A mesh from a picture" : "A mesh from words or a picture")
          + (!g.implemented ? ". Listed, not wired into this version" : hosted ? ", made by " + name + " on your key" : ", made on this computer")
    meta: hosted ? "hosted" : "local"
    tag: !g.implemented ? "Not available" : hosted && !hasKey ? "Needs a key" : !hosted && !g.installed ? "Not set up"
       : !g.enabled ? "Off" : g.ready ? "On" : "Cannot run here"
    tagTint: setUp && g.enabled && g.ready ? Theme.pass : setUp && g.enabled ? Theme.amber : Theme.ink2
    dot: setUp && g.enabled && g.ready ? Theme.pass : setUp && g.enabled ? Theme.amber : "transparent"
    ring: !(setUp && g.enabled)

    function enable(on) { Store.post("/generate/enable", { provider: g.id, on: on }).then(function () { gr.changed() }, Store.fail) }
    function saveKey(v) {
        return Store.post("/secrets", { name: g.secret, value: v }).then(function (r) {
            gr.keying = false
            Store.toast(r.key.label + " saved", "Kept in a private file on this computer and sent only to " + gr.name + ".")
            gr.changed() }, Store.fail) }
    function clearKey() {
        return Store.post("/secrets", { name: g.secret, clear: true }).then(function (r) {
            Store.toast(r.key.label + " removed", ""); gr.changed() }, Store.fail) }
    FolderDialog { id: trellisDlg; title: "Choose the TRELLIS.2 folder"
        onAccepted: Store.post("/generate/trellis2", { folder: decodeURIComponent(String(selectedFolder)).replace(/^file:\/\/\/?(?=[A-Za-z]:)/, "").replace(/^file:\/\//, "") })
                        .then(function () { Store.toast("TRELLIS.2 found", "Its licence was checked. Turn it on below when you want it."); gr.changed() }, Store.fail) }

    action: [
        Btn { objectName: "generatorAddKey"; readonly property string sid: gr.g.id; small: true; text: "Add key"
            visible: gr.g.implemented && gr.hosted && !gr.hasKey && !gr.keying; onClicked: gr.keying = true },
        Btn { objectName: "generatorFolder"; readonly property string sid: gr.g.id; small: true; icon: "folder_open"; text: "Choose folder…"
            visible: gr.g.implemented && !gr.hosted && !gr.g.installed
            tip: "The folder you installed TRELLIS.2 in; its licence is checked before it is used"; onClicked: Store.ask(trellisDlg) }
    ]
    below: [
        Txt { width: parent ? parent.width : 0; kind: "fine"; color: gr.setUp && gr.g.enabled && !gr.g.ready ? Theme.amber : Theme.ink3
            visible: text !== "" && !gr.keying && (!gr.setUp || (gr.g.enabled && !gr.g.ready))
            text: !gr.g.implemented ? String(gr.g.requirements || "").replace(/^Not available:\s*(\w)/, function (m, c) { return c.toUpperCase() }) : gr.hosted && !gr.hasKey ? gr.g.requirements : String(gr.g.why || "").replace(/^Not set up\.\s*/, "") },
        Row { objectName: "generatorKeyEdit"; readonly property string sid: gr.g.id; visible: gr.keying; spacing: 8
            Field { id: kf; objectName: "generatorKeyField"; width: 260; placeholder: "Paste the " + gr.name + " API key"; mono: true
                input.echoMode: TextInput.Password; onAccepted: function (t) { if (t.trim()) gr.saveKey(t.trim()) } }
            Btn { objectName: "generatorSaveKey"; small: true; kind: "primary"; text: "Save key"; enabled: kf.text.trim().length > 0
                anchors.verticalCenter: parent.verticalCenter; onClicked: gr.saveKey(kf.text.trim()) }
            Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Get a key"; anchors.verticalCenter: parent.verticalCenter
                visible: !!(gr.k && gr.k.url) || !!gr.g.licence_url; onClicked: Bridge.openLink(gr.k && gr.k.url ? gr.k.url : gr.g.licence_url) }
            Btn { small: true; kind: "quiet"; text: "Cancel"; anchors.verticalCenter: parent.verticalCenter; onClicked: { kf.text = ""; gr.keying = false } } }
    ]

    Rectangle { objectName: "generatorUsePanel"; readonly property string sid: gr.g.id; visible: gr.setUp
        width: parent ? parent.width : 0; height: guc.implicitHeight + 22; radius: Theme.rMd
        color: gr.g.enabled ? Theme.alpha(Theme.datum, Theme.dark ? 0.06 : 0.055) : Theme.alpha(Theme.lineBase, 0.025)
        border.color: gr.g.enabled ? Theme.alpha(Theme.datum, 0.3) : Theme.rule
        Column { id: guc; x: 14; y: 11; width: parent.width - 28 - gsw.width - 16; spacing: 3
            Row { spacing: 8
                Txt { text: "Use in Form Studio"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; mono: true; tone: 3; text: "Applies at once"; anchors.verticalCenter: parent.verticalCenter } }
            Txt { kind: "fine"; tone: 2; width: parent.width
                text: (gr.g.enabled ? "On: Generate offers it. " : "Off: Generate does not offer it. ") + "Turning it on sends nothing; each run shows what it sends first." } }
        Toggle { id: gsw; objectName: "generatorUse"; readonly property string sid: gr.g.id
            anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
            checked: !!gr.g.enabled; onToggled: function (on) { gr.enable(on) } } }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; wrapMode: Text.WordWrap; visible: gr.hosted && gr.g.hosts && gr.g.hosts.length > 0
        text: gr.g.hosts ? "A run sends your words or picture to " + gr.g.hosts.join(" and ") + ", billed to your account with " + gr.name + "." : "" }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; wrapMode: Text.WordWrap; visible: !!gr.g.note; text: gr.g.note || "" }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; wrapMode: Text.WordWrap; visible: !!gr.k && gr.k.from_env
        text: gr.k && gr.k.from_env ? "Its key comes from " + (gr.k.env_name || gr.k.env) + " in your environment." : "" }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; wrapMode: Text.WordWrap; visible: !!gr.g.licence; text: "Licence: " + (gr.g.licence || "") }
    Row { spacing: 8
        Btn { objectName: "generatorClearKey"; readonly property string sid: gr.g.id; small: true; kind: "quiet"; icon: "trash_2"; text: "Remove key"
            visible: gr.hosted && !!gr.k && gr.k.set; tip: "Deletes the key Form Studio kept for " + gr.name; onClicked: gr.clearKey() }
        Btn { small: true; kind: "quiet"; icon: "folder_open"; text: "Choose another folder…"; visible: !gr.hosted && !!gr.g.installed
            onClicked: Store.ask(trellisDlg) }
        Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Its terms and licence"; visible: !!gr.g.licence_url
            onClicked: Bridge.openLink(gr.g.licence_url) } }
}
