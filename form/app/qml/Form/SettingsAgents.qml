import QtQuick
import FormNative

// Settings › Agents: everything about who answers. The status strip first (an agent to sign in, Form Studio's tools to
// repair in an app, no agent at all), then chat on or off with the defaults for new conversations, then every agent in
// one list under four headings (agent apps on this computer, provider APIs, your providers, local models), then the
// apps that use Form Studio's tools over MCP (Connected apps), then what agents may do. Every agent row has the same
// grammar (AgentRow on StateRow): its state, the one thing to do, the rest behind the chevron. Installing an agent
// app happens on its row, with the log under it; nothing sends the person to another page to do it.
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    readonly property var cliAgents: Store.chatAgents.filter(function (a) { return a.kind !== "api" })
    readonly property var apiAgents: Store.chatAgents.filter(function (a) { return a.kind === "api" && !a.local && !a.custom })
    readonly property var localAgents: Store.chatAgents.filter(function (a) { return a.kind === "api" && a.local && !a.custom })
    readonly property var ready: Store.chatAgents.filter(function (a) { return a.available })
    readonly property var def: Store.agentInfo(Store.chatDefault.agent || "")
    readonly property var chatKeys: ["chat.enabled", "chat.agent", "chat.model", "chat.effort", "chat.auto_effort"]
    function runIssue(i) {
        if (i.act === "chat_on") return Store.turnOnChat()
        if (i.act === "signin") return Store.connectSignIn(i.id)
        if (i.act === "addapp") return Store.addApp(i.id)
        if (i.act === "addall") return Store.addAllApps()
        if (i.act === "install") { Store.installRow(i.id, null); pg.sheet.jump("chat", i.anchor); return null }
        pg.sheet.jump("chat", i.anchor)
        return null }
    StatusStrip { id: strip
        items: Store.agentIssues.map(function (i) { return Object.assign({ run: function () { return pg.runIssue(i) } }, i) })
        okText: pg.ready.length === 0 ? "" : "Chat is ready: new conversations use " + (pg.def && pg.def.available ? pg.def.label : pg.ready[0].label) + "."
        okSub: pg.ready.length > 1 ? pg.ready.length + " agents can answer; each conversation can pick its own." : "" }
    SettingsGroup { title: "Chat in Form Studio"; anchor: "group:chat"
        sub: "Form Studio's own chat runs an agent on your account. Each conversation can also pick its own agent and model."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("chat", function (r) { return pg.chatKeys.indexOf(r.key) >= 0 })
            .sort(function (a, b) { return pg.chatKeys.indexOf(a.key) - pg.chatKeys.indexOf(b.key) }) } }
    SettingsGroup { id: agentsGroup; title: "Agents"; anchor: "group:agents"
        sub: "Each runs on your own account with all of Form Studio's tools. Install, sign in and test each one on its row."
        Txt { kind: "cap"; text: "Agent apps on this computer" }
        Plate { visible: pg.cliAgents.length > 0
            Repeater { model: pg.cliAgents
                AgentRow { objectName: "agentRow"; a: modelData; first: index === 0; sheet: pg.sheet
                    required property var modelData
                    required property int index } } }
        Item { width: 1; height: 4 }
        SettingsGroup { anchor: "group:apis"; title: ""; sub: ""
            Txt { kind: "cap"; text: "Provider APIs" }
            Txt { kind: "fine"; tone: 2; width: parent.width
                text: "Form Studio talks to the provider directly. A key in your environment is found by itself; a key you add is kept in a private file on this computer and sent only to its provider." }
            Plate { visible: pg.apiAgents.length > 0
                Repeater { model: pg.apiAgents
                    AgentRow { objectName: "secretRow"; a: modelData; first: index === 0; k: pg.sheet.keyFor(modelData.key || "")
                        required property var modelData
                        required property int index
                        onSaveKey: function (v) { return pg.sheet.saveKey(modelData.key, v) }
                        onClearKey: pg.sheet.clearKey(modelData.key) } } } }
        Item { width: 1; height: 4 }
        // providers you added by address: any server in a format Form Studio speaks
        SettingsGroup { anchor: "group:providers"; title: ""; sub: ""
            Item { width: parent.width; height: 24
                Txt { kind: "cap"; text: "Your providers"; anchors.verticalCenter: parent.verticalCenter }
                Btn { objectName: "addProvider"; readonly property string settingsAnchor: "act:add-provider"; small: true; kind: "quiet"; icon: "plus"; text: "Add a provider…"
                    visible: pg.sheet.editingProvider === undefined || !!pg.sheet.editingProvider; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    onClicked: pg.sheet.editingProvider = null } }
            Txt { kind: "fine"; tone: 2; width: parent.width; visible: pg.sheet.providers.length === 0 && pg.sheet.editingProvider === undefined
                text: "None yet. A model service that is not listed above, a company gateway or a server on your network: give its address and Form Studio finds the format, the models and whether they call tools." }
            Loader { id: editorLd; visible: active; width: parent.width; active: pg.sheet.editingProvider !== undefined
                onLoaded: pg.sheet.reveal(editorLd)
                sourceComponent: ProviderEditor { width: parent ? parent.width : 600; editing: pg.sheet.editingProvider
                    onClosed: pg.sheet.editingProvider = undefined
                    onSaved: function (p) { pg.sheet.editingProvider = undefined; pg.sheet.loadProviders(); pg.sheet.loadKeys(); Store.refreshAgents() } } }
            Plate { visible: pg.sheet.providers.length > 0
                Repeater { model: pg.sheet.providers
                    ProviderRow { objectName: "providerRow"; p: modelData; a: Store.agentInfo(modelData.id); first: index === 0
                        required property var modelData
                        required property int index
                        onEdit: pg.sheet.editingProvider = modelData
                        onChanged: pg.sheet.loadProviders() } } } }
        Item { width: 1; height: 4 }
        SettingsGroup { anchor: "group:local"; title: ""; sub: ""
            Item { width: parent.width; height: 24
                Txt { kind: "cap"; text: "Local models"; anchors.verticalCenter: parent.verticalCenter }
                Btn { objectName: "agentsLookAgain"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"; busy: Store.agentsChecking
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; onClicked: Store.refreshAgents() } }
            Txt { kind: "fine"; tone: 2; width: parent.width
                text: pg.localAgents.some(function (a) { return a.available })
                    ? "Servers on this computer, found on their usual ports. Nothing leaves this computer. The model must support tool calls."
                    : "No model server is running on this computer. Start one (Ollama, LM Studio, llama.cpp) with a model that calls tools, then Look again." }
            Plate { visible: pg.localAgents.length > 0
                Repeater { model: pg.localAgents
                    AgentRow { objectName: "localRow"; a: modelData; first: index === 0
                        required property var modelData
                        required property int index } } } } }
    SettingsGroup { id: appsGroup; title: "Connected apps"; anchor: "group:apps"
        sub: "Form Studio's tools inside another app, over MCP: the same tools, the full set, and you chat in that app. Add writes one entry in the app's settings and keeps a backup."
        AppsCard { width: parent.width } }
    SettingsGroup { title: "What agents may do"; anchor: "group:limits"; sub: "The web, spending, how long an agent waits for you, and the page outside agents open."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("chat", function (r) { return pg.chatKeys.indexOf(r.key) < 0 && r.key !== "chat.cli" }) } }
}
