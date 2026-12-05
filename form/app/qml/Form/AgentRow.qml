import QtQuick
import FormNative

// One agent on Settings › Agents (and in the launcher, Welcome.qml): an agent app (CLI), a model provider's API, or a
// local model server, in the row grammar of StateRow. `a` is its entry from GET /chat (form/agents); `k` the state of
// its API key from GET /secrets (never the key).
//
//   an agent app        Not installed → Install, here, with the log under the row
//                       Sign in needed → Sign in (a terminal window with the agent's own sign-in)
//                       Ready → Test (one short message);  Test failed → Test again, with the real error
//   a provider's API    Needs a key → Add key;  Ready, the key stored privately or read from the environment
//   a local server      Running, with its models;  Not running
// Behind the chevron: Make default, its command and models, Sign in again, Remove key, and How to remove, which folds
// out the exact command for this computer's shell, selectable with Copy (Form Studio never uninstalls another
// installer's program itself). A program an uninstall left behind (a launcher whose package is gone, a.leftover) is
// Not installed: Install, and How to remove for the file left over.
StateRow {
    id: ag
    property var a: ({})
    property var k: null
    property var sheet: null                 // Settings: the Claude Code command row edits studio.toml through its Save bar
    signal saveKey(string value)
    signal clearKey()
    readonly property var si: a.signin || null
    readonly property bool api: a.kind === "api"
    readonly property bool local: api && !!a.local
    readonly property int count: (a.models || []).filter(function (m) { return m.id !== "default" }).length
    readonly property bool needsKey: api && !local && !!k && !k.set && !k.from_env
    readonly property bool keyBad: api && !local && !!k && (k.set || k.from_env) && !a.available
    readonly property var t: Store.connectTest[a.id] || null          // the last Test, when there was one
    readonly property bool testing: !!t && t.state === "running"
    readonly property bool testFailed: !!t && t.state === "done" && !t.ok
    // installed (a.cli), not only available: an agent whose last run said "not signed in" is not available, and that
    // is exactly when Sign in is needed
    readonly property bool installed: !api && !!a.cli
    readonly property bool leftover: !api && !installed && !!a.leftover
    readonly property var un: a.uninstall || null
    readonly property bool canRemove: (installed || leftover) && !!un && ((un.commands || []).length > 0 || !!un.url)
    property bool removeOpen: false
    readonly property bool signedOut: installed && !!si && si.signed_in === false
    readonly property bool canSignIn: installed && ["claude", "codex", "gemini", "antigravity", "qwen", "opencode", "copilot", "cursor"].indexOf(a.id) >= 0
    readonly property bool untested: a.available && String(a.verified).indexOf("not run") === 0
    readonly property bool isDefault: Store.chatDefault.agent === a.id && !!a.available
    // installing it here: its row in the installer registry (form/installer.py), the same id
    readonly property var sw: !api ? Store.softwareItem(a.id) : null
    readonly property var step: Store.installStep(a.id)
    readonly property bool starting: Store.installStarting !== "" && Store.installStarting === a.id
    readonly property bool queued: starting || (Store.installing && !!step && ["running", "waiting", "downloading", "needs_user"].indexOf(step.state) >= 0)
    readonly property bool failed: !queued && !!step && step.state === "failed"
    readonly property bool hosts: Store.installFrom === a.id && !!Store.installJob
    property bool keying: false
    onKChanged: if (k && k.set) keying = false
    sid: a.id || ""
    anchor: "agent:" + (a.id || "")
    moreName: "agentMore"
    name: a.label || ""
    meta: isDefault ? "default" : ""
    busy: queued || testing
    tag: !api ? (starting ? "Starting" : queued ? "Installing" : failed ? "Did not install" : !installed ? "Not installed"
                 : signedOut ? "Sign in needed" : testing ? "Testing" : testFailed ? "Test failed" : a.available ? "Ready" : "Not ready")
         : local ? (a.available ? "Running" : "Not running")
         : needsKey ? "Needs a key" : keyBad ? "Check the key" : a.available ? "Ready" : "Not set up"
    tagTint: queued || testing ? Theme.datum : failed || testFailed ? Theme.signal : signedOut || keyBad || (installed && !a.available) ? Theme.amber
           : a.available ? Theme.pass : Theme.ink2
    dot: queued || testing ? Theme.datum : failed || testFailed ? Theme.signal : signedOut || keyBad || (installed && !a.available) ? Theme.amber
       : a.available ? Theme.pass : "transparent"
    ring: !(a.available || installed || queued || failed || keyBad)
    line: {
        if (!api) {
            if (!installed) return a.why || "Not installed."
            if (si && si.how) return si.how
            return a.available ? (a.cli || "Installed") : (a.why || "Installed")
        }
        var n = count + (count === 1 ? " model" : " models")
        if (local) return a.available ? n + " · " + (a.cli || "") : (a.why || "Not running on this computer.")
        if (needsKey) return (k && k.help) || a.why || "Add your key to use it."
        if (keyBad) return (k && k.set ? "Stored privately on this computer. " : "") + (a.why || "The key did not work.")
        if (k && k.from_env) return n + " · key from " + (k.env_name || k.env)
        if (k && k.set) return n + " · Stored privately on this computer. It is not shown again."
        return a.why || n
    }
    lineColor: signedOut || keyBad ? Theme.amber : Theme.ink2

    // How to remove: the row opens and the box folds out under its buttons (never only a tooltip, never a toast)
    function howToRemove() { if (!canRemove) return; open = true; removeOpen = !removeOpen }

    action: [
        Btn { objectName: "agentInstall"; readonly property string sid: ag.a.id || ""; small: true; text: "Install"
            visible: !ag.api && !ag.installed && !ag.queued && !ag.failed && !!ag.sw && ag.sw.installable; enabled: !Store.installing
            tip: "Installs it here; the log shows each step. You sign in afterwards."; onClicked: Store.installRow(ag.a.id, ag) },
        Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Download page"
            visible: !ag.api && !ag.installed && !ag.queued && !ag.failed && !!ag.sw && !ag.sw.installable && !!ag.sw.manual
            onClicked: Bridge.openLink(ag.sw.manual) },
        Btn { small: true; kind: "quiet"; text: "Cancel"; visible: ag.queued && ag.hosts; onClicked: Store.cancelInstall() },
        Btn { objectName: "agentRetry"; small: true; icon: "refresh_cw"; text: "Retry"; visible: ag.failed && !!ag.sw && ag.sw.installable
            enabled: !Store.installing; onClicked: Store.installRow(ag.a.id, ag) },
        Btn { objectName: "agentSignIn"; readonly property string sid: ag.a.id || ""; visible: ag.signedOut && ag.canSignIn; small: true; kind: "primary"
            text: "Sign in"; tip: "Opens a terminal window with " + (ag.a.label || "the agent") + "'s own sign-in; Form Studio checks again when you come back"
            onClicked: Store.connectSignIn(ag.a.id) },
        Btn { objectName: "agentTestBtn"; readonly property string sid: ag.a.id || ""; visible: ag.installed && !ag.signedOut && !ag.queued; small: true
            kind: ag.testFailed ? "default" : "quiet"; text: ag.testFailed ? "Test again" : "Test"; busy: ag.testing
            tip: "Sends one short message and shows the reply or the real error"; onClicked: Store.testAgent(ag.a.id) },
        Btn { objectName: "agentAddKey"; readonly property string sid: ag.a.id || ""; visible: ag.needsKey && !ag.keying; small: true; text: "Add key"
            onClicked: ag.keying = true }
    ]
    below: [
        Row { objectName: "secretEdit"; visible: ag.keying; spacing: 8
            Field { id: kf; objectName: "secretField"; width: 240; placeholder: "Paste the key"; mono: true
                input.echoMode: TextInput.Password; onAccepted: function (t) { if (t.trim()) ag.saveKey(t.trim()) } }
            Btn { objectName: "secretSave"; small: true; kind: "primary"; text: "Save key"; enabled: kf.text.trim().length > 0
                anchors.verticalCenter: parent.verticalCenter; onClicked: ag.saveKey(kf.text.trim()) }
            Btn { visible: !!ag.k && !!ag.k.url; small: true; kind: "quiet"; icon: "external_link"; text: "Get a key"; anchors.verticalCenter: parent.verticalCenter
                onClicked: Bridge.openLink(ag.k.url) }
            Btn { small: true; kind: "quiet"; text: "Cancel"; anchors.verticalCenter: parent.verticalCenter; onClicked: { kf.text = ""; ag.keying = false } } },
        Txt { objectName: "agentTest"; width: parent ? parent.width : 0; kind: "fine"; wrapMode: Text.Wrap; visible: !!ag.t && ag.t.state === "done"
            color: ag.t && ag.t.ok ? Theme.pass : Theme.signal
            text: !ag.t ? "" : ag.t.ok ? "Connected: it replied “" + ag.t.reply + "”" : "Test failed: " + ((ag.t.hint ? ag.t.hint + " " : "") + (ag.t.error || "no reply")) },
        Txt { width: parent ? parent.width : 0; kind: "fine"; color: Theme.signal; visible: ag.failed && !ag.hosts
            text: ag.failed ? "Did not install: " + (ag.step.message || "it did not finish") + ". Nothing was changed." : "" },
        Loader { objectName: "rowInstallLog"; readonly property string sid: ag.a.id || ""; width: parent ? parent.width : 0
            active: ag.hosts; visible: active; sourceComponent: InstallLog { place: ag.a.id } }
    ]

    // ── the detail ──
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; mono: true; font.pixelSize: 11; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
        visible: text !== ""; text: (ag.a.cli || "") + (ag.count ? "  ·  " + ag.count + " listed models" : "") }
    Txt { width: parent ? parent.width : 0; kind: "fine"; tone: 3; visible: ag.untested
        text: ag.api ? "Follows the provider's documented API; not yet verified with a live reply."
                     : "Follows the agent's documented options and output; not yet verified with a live reply." }
    // Claude Code's own command, when it is not on the PATH (studio.toml chat.cli)
    SettingsRows { visible: ag.a.id === "claude" && !!ag.sheet && rows.length > 0; sheet: ag.sheet
        rows: ag.a.id === "claude" && ag.sheet ? ag.sheet.rowsOf("chat", function (x) { return x.key === "chat.cli" }) : [] }
    // the row's quieter actions wrap onto a second line rather than cut a label short
    Flow { width: parent ? parent.width : 0; spacing: 8
        Txt { visible: ag.isDefault; kind: "fine"; tone: 2; text: "New conversations use it."; height: 24; verticalAlignment: Text.AlignVCenter; wrapMode: Text.NoWrap }
        Btn { objectName: "agentMakeDefault"; readonly property string sid: ag.a.id || ""; visible: !!ag.a.available && !ag.isDefault; small: true; kind: "quiet"
            icon: "pin"; text: "Make default"
            onClicked: Store.post("/chat/defaults", { agent: ag.a.id, model: ag.a.last_model || "default", effort: "" }).then(function () { Store.reloadStudio() }, Store.fail) }
        Btn { visible: ag.canSignIn && !ag.signedOut; small: true; kind: "quiet"; icon: "user"; text: "Sign in again"
            tip: "Opens a terminal window with " + (ag.a.label || "the agent") + "'s own sign-in"; onClicked: Store.connectSignIn(ag.a.id) }
        Btn { objectName: "secretRemove"; visible: !!ag.k && ag.k.set; small: true; kind: "quiet"; icon: "trash_2"; text: "Remove key"
            tip: "Deletes the key Form Studio kept for it"; onClicked: { kf.text = ""; ag.clearKey() } }
        Btn { visible: !!ag.k && ag.k.set; small: true; kind: "quiet"; text: "Replace key"; onClicked: ag.keying = true }
        Btn { objectName: "agentRemove"; readonly property string sid: ag.a.id || ""; visible: ag.canRemove; small: true; kind: "quiet"
            icon: ag.removeOpen ? "chevron_up" : "trash_2"; text: ag.leftover ? "How to delete what is left" : "How to remove"; active: ag.removeOpen
            onClicked: ag.howToRemove() } }
    RemoveHow { objectName: "agentRemoveHow"; sid: ag.a.id || ""; visible: ag.removeOpen && ag.canRemove; label: ag.a.label || ""
        lead: ag.leftover ? "Nothing of " + (ag.a.label || "it") + " works here any more: " + ag.a.leftover.path + " was left behind ("
                            + ag.a.leftover.why + "). Install it again, or delete it" + ((ag.un.commands || []).length ? " in " + (ag.un.shell || "a terminal") + ":" : ".") : ""
        commands: ag.un ? ag.un.commands || [] : []; shell: ag.un ? ag.un.shell || "" : ""
        note: ag.un ? ag.un.note || "" : ""; url: ag.un ? ag.un.url || "" : ""
        onClose: ag.removeOpen = false }
}
