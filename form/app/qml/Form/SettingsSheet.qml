import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import FormNative
import "F.js" as F
import "SettingsPages.js" as Pages

// Settings (direction I): a bare column of pages on the left under the word "Settings", one page on the right, on
// one deep pane of glass. No title bar and no action bar: the sheet lays out its whole card (bareHead, fillsBody:
// SheetHost.qml), the nav stays put and only the page scrolls. Each thing has one home
// (docs/plans/2026-12-04-settings-redesign.md); each page is its own file:
//
//   General              what Form Studio is set up for, how designs are refined, the project folder and Open in…
//                        (SettingsGeneral.qml)
//   Agents               chat on or off and its defaults, every agent in one list (apps, provider APIs, your providers,
//                        local models), connected apps over MCP, what agents may do (SettingsAgents.qml)
//   Modules              everything installable that is not an agent: modules, mesh generators, apps on this computer,
//                        slicers; the setup plan and the health check (SettingsModules.qml)
//   Printing             only with the 3D printing capability: the default printer, the slicer, plates, the fallbacks
//   Costs                the cost models' rates: published (cited, dated), assumed parameters, or yours per shop
//   Appearance           dark, light or the system's; theme, motion, sound
//   Backups              the last backup, the schedule and destinations, verify and restore, Recently deleted
//   Updates & network    app and module updates, advisories, offline bundles, the proxy and a company CA
//   Privacy              usage statistics (opt-in), problem reports, community tuning, the local log
//   About                the version, this computer, the settings file, sponsor, licences
//
// Agents and Modules open with a status strip naming what needs the person; the rail's badge counts the same lines
// (Store.agentIssues, Store.moduleIssues). Rows with a state share one grammar (StateRow: a Tag, one action, the
// rest behind a chevron). A page is titled groups (SettingsGroup). Rows that edit studio.toml collect in `edits`;
// while there are any, a bar floats at the foot of the page with what is saved where, Revert and Save: only the
// changed keys are rewritten, comments and other keys stay, and the previous file is kept as a backup next to it
// (form/config_edit.py). Switches inside a row's detail apply at once and say so.
// Open with Store.openSettings(page, anchor): page is an id of SettingsPages.js or an older one (apps, advanced,
// engines…), anchor a row's place ("chat.budget_usd_per_message", "sw:kicad", "agent:codex", "group:network").
// The search under the title finds settings, modules, agents, groups and actions, and a result opens the exact row.
Item {
    id: st
    objectName: "settingsSheet"
    property string title: "Settings"
    property int sheetWidth: Theme.sheetXxl
    property int sheetHeight: 780
    property bool fillsBody: true
    property bool bareHead: true              // no title bar: the word "Settings" stands over the nav (SheetHost.qml)
    implicitHeight: sheetHeight
    readonly property int railW: 208
    readonly property bool narrow: width < 860
    // a quieter plate than `glass`: a tile that is off
    readonly property color glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)
    // the pages (SettingsPages.js, shared with the palette); Agents and Modules carry how many lines their strip has
    readonly property var sections: Pages.shown(Store.printOn).map(function (p) {
        var n = p.value === "software" ? Store.moduleIssues.length : p.value === "chat" ? Store.agentIssues.length : 0
        return n ? Object.assign({}, p, { badge: n }) : p })
    readonly property var tabNames: Pages.names
    readonly property var section: { for (var i = 0; i < sections.length; i++) if (sections[i].value === tab) return sections[i]; return sections[0] }
    readonly property string pageTitle: searching ? "Search" : section.text        // the page in front, by name
    function accept() { if (dirty > 0) save() }
    readonly property var props: Store.sheet && Store.sheet.props ? Store.sheet.props : ({})
    property string tab: Pages.resolve(props.tab || "general", Store.printOn)
    property bool modulesMade: false              // Modules was opened once: its page is kept (see its Loader)
    onTabChanged: { if (tab === "software") modulesMade = true; pane._anchor = null; pane._watch(null); pane.contentY = 0; pane._keepY = 0
        if (tab) Store.useNote({ event: "panel", item: "settings_" + tab })        // pages opened (form/usage_app.py)
        if (tab === "chat") lookAtAgents() }
    // Agents shows what is installed now: each opening looks again (an agent installed or removed while Form Studio
    // ran, a file an uninstall left behind), not what the last look found
    function lookAtAgents() { if (!Store.agentsChecking) Store.refreshAgents() }
    // opened again (a link from a toast, the palette, or after it was closed: the sheet is kept between openings):
    // that page, at that row, fresh; closed, it goes back to General so the page in front is made anew next time
    onPropsChanged: {
        if (props.anchor) jump(props.tab, props.anchor)
        else { search.text = ""; st.query = ""; st.tab = Pages.resolve(props.tab || "general", Store.printOn) }
        if (st.tab === "chat") lookAtAgents()          // opened again on the same page: no tab change, still a fresh look
    }
    property string query: ""                  // the search: settings, modules, agents, groups and actions
    property var edits: ({})                   // key → new value, not yet saved
    property int rev: 0                        // bumped on Revert and Save so the fields show the stored values again
    readonly property var cfg: Store.config
    readonly property int dirty: F.keys(edits).length
    readonly property bool searching: query.trim() !== ""
    readonly property var shownRows: cfg ? cfg.settings.filter(function (r) { return !r.hidden && !(r.tab === "printer" && !Store.printOn) }) : []
    function rowsOf(tab, pick) { return shownRows.filter(function (r) { return r.tab === tab && (!pick || pick(r)) }) }
    function rowOf(key) { var l = shownRows.filter(function (r) { return r.key === key }); return l.length ? l : [] }
    function dirtyIn(tab) { var n = 0; if (cfg) cfg.settings.forEach(function (r) { if (r.tab === tab && st.edits[r.key] !== undefined) n++ }); return n }
    function isDefault(r) { return st.same(st.current(r), r["default"]) }
    function rangeError(r, t) {
        if (t === "" || isNaN(Number(t))) return "A number"
        var v = Number(t)
        if ((r.min !== undefined && v < r.min) || (r.max !== undefined && v > r.max)) return "Between " + r.min + " and " + r.max + (r.unit ? " " + r.unit : "")
        return "" }
    function agentChoices() {
        return [{ value: "", text: "Automatic: the first one available" }].concat(Store.chatAgents.map(function (a) {
            return { value: a.id, text: a.label + (a.available ? "" : "  · not set up") } })) }
    function agentFor() { var id = st.edits["chat.agent"] !== undefined ? st.edits["chat.agent"] : (Store.chatDefault.agent || ""); return Store.agentInfo(id) }
    function modelChoices(v) {
        var a = st.agentFor(), out = (a && a.models ? a.models : []).map(function (m) { return { value: m.id, text: m.label || m.id } })
        if (!out.some(function (o) { return o.value === "default" })) out.unshift({ value: "default", text: "Default" })
        if (v && !out.some(function (o) { return o.value === v })) out.push({ value: v, text: v })
        return out }
    function effortChoices(v) {
        var a = st.agentFor(), e = a && a.efforts ? a.efforts : []
        var out = [{ value: "", text: "The agent's default" }].concat(e.map(function (x) { return { value: x, text: x } }))
        if (v && e.indexOf(v) < 0) out.push({ value: v, text: v })
        return out }
    // closing with changes not saved: the first Esc, X or click beside the sheet keeps it open and the save bar asks
    // Save or Discard; closing again discards them, and says so
    property bool closeAsked: false
    onDirtyChanged: if (dirty === 0) closeAsked = false
    function canClose() {
        if (st.dirty === 0) return true
        if (!st.closeAsked) { st.closeAsked = true; return false }
        Store.toast(F.plural(st.dirty, "change") + " not saved", "Settings kept what was saved before.")
        return true
    }
    function discardAndClose() { st.edits = ({}); st.rev++; Store.openSheet(null) }
    function saveAndClose() { Store.saveConfig(st.edits).then(function (r) { if (r) { st.edits = ({}); st.rev++; Store.openSheet(null) } }) }
    Component.onDestruction: if (Store.sheetGuard === st.canClose) Store.sheetGuard = null
    Component.onCompleted: { if (st.tab === "software") st.modulesMade = true; Store.sheetGuard = st.canClose; if (!Store.config) Store.loadConfig(); if (!Store.software) Store.checkSoftware(); if (!Store.caps) Store.loadCaps()
        if (!Store.setup) Store.checkSetup(); if (!Store.connectInfo) Store.loadConnect()
        st.loadKeys(); st.loadProviders(); st.loadGenerators(); Store.loadSetupPlan()
        if (props.addProvider) st.editingProvider = null
        if (st.tab === "chat") st.lookAtAgents()
        if (props.anchor) st.jump(st.tab, props.anchor) }

    // API keys: kept by Form Studio in a private file, never shown back; only "set" or "not set" comes from the engine
    property var keys: []
    function loadKeys() { Store.get("/secrets").then(function (r) { st.keys = r.keys }, function () {}) }
    function keyFor(name) { for (var i = 0; i < st.keys.length; i++) if (st.keys[i].name === name) return st.keys[i]; return null }
    function saveKey(name, value) {
        return Store.post("/secrets", { name: name, value: value }).then(function (r) {
            st.keys = r.keys; Store.toast(r.key.label + " saved", "Kept in a private file on this computer and sent only to its provider.")
            Store.checkSoftware(); Store.refreshAgents(); st.loadGenerators() }, Store.fail) }
    function clearKey(name) {
        return Store.post("/secrets", { name: name, clear: true }).then(function (r) {
            st.keys = r.keys; Store.toast(r.key.label + " removed", ""); Store.checkSoftware(); Store.refreshAgents(); st.loadGenerators() }, Store.fail) }
    // providers you added by address (form/agents/custom.py): their settings from GET /providers, their models from /chat
    property var providers: []
    property var editingProvider: undefined      // undefined: no editor; null: adding; a provider: editing it
    function loadProviders() { Store.get("/providers").then(function (r) { st.providers = r.providers }, function () {}) }
    // mesh generators (form/generate): their rows are on Modules, their keys on their rows
    property var generators: []
    function loadGenerators() { Store.get("/generate/providers").then(function (r) { st.generators = r.providers || [] }, function () {}) }

    function same(a, b) { return JSON.stringify(a) === JSON.stringify(b) }
    function current(r) { return st.edits[r.key] !== undefined ? st.edits[r.key] : r.value }
    function setEdit(r, v) {
        var e = Object.assign({}, st.edits)
        if (st.same(v, r.value)) delete e[r.key]; else e[r.key] = v
        st.edits = e
    }
    function save() { Store.saveConfig(st.edits).then(function (r) { if (r) { st.edits = ({}); st.rev++ } }) }
    function localPath(url) {
        var s = decodeURIComponent(String(url))
        if (Bridge.platform.indexOf("win") === 0) return s.replace(/^file:\/\/\//, "").replace(/\//g, "\\")
        return s.replace(/^file:\/\//, "")
    }
    property var pathRow: null
    function choosePath(r) { st.pathRow = r; if (r.key === "data.dir" || r.key === "backup.folder") Store.ask(folderDlg); else Store.ask(fileDlg) }
    FolderDialog { id: folderDlg; title: st.pathRow && st.pathRow.key === "backup.folder" ? "Choose the backup folder" : "Choose the project folder"; onAccepted: if (st.pathRow) st.setEdit(st.pathRow, st.localPath(selectedFolder)) }
    FileDialog { id: fileDlg; title: st.pathRow && st.pathRow.key === "network.ca_file" ? "Choose your company's CA certificate" : "Choose the program"; onAccepted: if (st.pathRow) st.setEdit(st.pathRow, st.localPath(selectedFile)) }

    // ── the search: one index of what Settings holds ─────────────────────────────────────────────────────────────
    // settings (studio.toml rows), modules and apps, mesh generators, agents, connected apps, groups and actions; a
    // result names its page and group, and opening it scrolls to the exact row and lights it (jump)
    readonly property var index: {
        var out = [], names = Pages.names, print = Store.printOn
        shownRows.forEach(function (r) {
            out.push({ kind: "setting", tab: r.tab, anchor: r.key, text: r.label, sub: r.help || "", words: r.key + " " + (r.unlocks || "") }) })
        var sw = Store.software ? Store.software.software : []
        sw.forEach(function (r) {
            if (r.absent || r.id === "data" || r.group === "ai" || r.group === "agents" || r.id.indexOf(".signin") > 0) return
            if (r.group === "slicer" && !print) return
            var m = r.module
            out.push({ kind: "module", tab: "software", anchor: "sw:" + r.id, text: m ? m.label : r.label, sub: m ? m.purpose : r.why,
                       words: r.label + " " + (r.about || "") + " " + (r.licence || "") }) })
        st.generators.forEach(function (g) {
            out.push({ kind: "module", tab: "software", anchor: "gen:" + g.id, text: String(g.title).replace(/\s*\([^)]*\)\s*$/, ""),
                       sub: "Mesh generator", words: "mesh generator " + (g.kind || "") }) })
        ;(Store.chatAgents || []).forEach(function (a) {
            out.push({ kind: "agent", tab: "chat", anchor: a.custom ? "provider:" + a.id : "agent:" + a.id, text: a.label,
                       sub: a.kind === "api" ? (a.local ? "Local model" : a.custom ? "Your provider" : "Provider API") : "Agent app",
                       words: "agent " + (a.cli || "") }) })
        ;(Store.connectInfo ? Store.connectInfo.apps : []).forEach(function (a) {
            out.push({ kind: "agent", tab: "chat", anchor: "app:" + a.id, text: "Form Studio's tools in " + a.label, sub: "Connected app", words: "mcp " + a.label }) })
        Pages.groups.forEach(function (g) { if (!g.print || print) out.push({ kind: "group", tab: g.tab, anchor: g.anchor, text: g.text, sub: "", words: g.words }) })
        Pages.actions.forEach(function (g) { if (!g.print || print) out.push({ kind: "action", tab: g.tab, anchor: g.anchor, text: g.text, sub: "", words: g.words }) })
        return out.filter(function (x) { return !!names[x.tab] })
    }
    readonly property var kindOrder: ({ setting: 0, action: 1, module: 2, agent: 3, group: 4 })
    readonly property var found: {
        if (!searching) return []
        var q = query.trim().toLowerCase(), words = q.split(/\s+/)
        var hits = []
        st.index.forEach(function (x) {
            var text = x.text.toLowerCase(), all = (x.text + " " + x.sub + " " + x.words + " " + (Pages.names[x.tab] || "")).toLowerCase()
            if (!words.every(function (w) { return all.indexOf(w) >= 0 })) return
            var score = text === q ? 4 : text.indexOf(q) === 0 ? 3 : text.indexOf(q) >= 0 ? 2 : words.every(function (w) { return text.indexOf(w) >= 0 }) ? 1.5 : 1
            hits.push(Object.assign({ score: score }, x)) })
        hits.sort(function (a, b) { return b.score - a.score || st.kindOrder[a.kind] - st.kindOrder[b.kind] || a.text.localeCompare(b.text) })
        return hits.slice(0, 40)
    }
    function groupOf(x) {
        if (x.kind === "group") return ""
        if (x.kind === "setting") {
            var gs = { "chat.enabled": "group:chat", "chat.agent": "group:chat", "chat.model": "group:chat", "chat.effort": "group:chat", "chat.auto_effort": "group:chat", "chat.cli": "group:agents" }
            var g = gs[x.anchor]
            if (!g && x.tab === "chat") g = "group:limits"
            if (!g && x.tab === "software") g = "group:apps"
            if (!g && x.tab === "updates") g = x.anchor.indexOf("network.") === 0 ? "group:network" : "group:updates"
            if (!g && x.tab === "general") g = x.anchor.indexOf("refine.") === 0 ? "group:designing" : "group:designs"
            if (!g && x.tab === "backups") g = x.anchor.indexOf("backup.git") === 0 ? "group:git" : "group:schedule"
            if (!g && x.tab === "printer") g = ["printer.name", "printer.envelope_mm", "slicer.timeout_s"].indexOf(x.anchor) >= 0 ? "group:fallbacks" : "group:slicing"
            if (!g && x.tab === "privacy") g = "group:stats"
            for (var i = 0; g && i < Pages.groups.length; i++) if (Pages.groups[i].anchor === g && Pages.groups[i].tab === x.tab) return Pages.groups[i].text
            return ""
        }
        if (x.anchor.indexOf("gen:") === 0) return "Mesh generators"
        if (x.anchor.indexOf("app:") === 0) return "Connected apps"
        if (x.anchor.indexOf("sw:") === 0) { var it = Store.softwareItem(x.anchor.slice(3))
            return !it ? "" : it.group === "slicer" ? "Slicers" : it.module ? "Modules" : "Apps on this computer" }
        if (x.kind === "agent") return x.sub
        return ""
    }
    function openFirst() { if (st.found.length) st.jump(st.found[0].tab, st.found[0].anchor) }

    // ── going to a page, and to one row on it ────────────────────────────────────────────────────────────────────
    function go(v) { search.text = ""; st.query = ""; st.tab = Pages.resolve(v, Store.printOn) }
    // the page, then the row: the page is made over a few frames (Modules asynchronously), so the row is looked for
    // until it is there (3 s at most); then it is brought into view, its detail opened, and it lights for a moment
    property string _want: ""
    property int _tries: 0
    function jump(tab, anchor) {
        st.go(tab)
        st._want = anchor || ""; st._tries = 0
        if (st._want) jumpT.restart()
    }
    function findAnchor(it, a) {
        if (!it) return null
        if (it.settingsAnchor === a && it.visible !== false) return it
        var kids = it.children || []
        for (var i = 0; i < kids.length; i++) { var f = st.findAnchor(kids[i], a); if (f) return f }
        return null
    }
    Timer { id: jumpT; interval: 60; repeat: true
        onTriggered: {
            var it = st.findAnchor(page, st._want)
            if (!it || it.height <= 0) { if (++st._tries > 50) stop(); return }
            stop()
            if (it.hasDetail !== undefined && it.open !== undefined && st._want.indexOf("group:") !== 0) it.open = true
            Qt.callLater(function () { st.reveal(it, true); flash.show(it); st._held = it; st._holds = 0; holdT.restart() }) } }
    // the page is still arriving above the row for a moment (the plan, a status line, rows read again): the row is
    // kept where the jump put it until that settles, unless the reader scrolls
    property var _held: null
    property int _holds: 0
    Timer { id: holdT; interval: 100; repeat: true
        onTriggered: {
            if (!st._held || ++st._holds > 15 || pane.moving) { stop(); st._held = null; return }
            try { st.reveal(st._held, true) } catch (e) { stop(); st._held = null } } }
    // Bring something into view at once (a jump's row, the provider editor), so it is under the pointer and never below
    // the sheet's edge. The columns are laid out first: a new item has no place yet. `top`: put it near the top.
    function reveal(it, top) {
        if (!it) return
        for (var p = it.parent; p && p !== pane.contentItem; p = p.parent) if (p.forceLayout) p.forceLayout()
        var y = it.mapToItem(pane.contentItem, 0, 0).y
        if (top || y < pane.contentY + 8 || y + it.height > pane.contentY + pane.height - 24) {
            pane.contentY = Math.max(0, Math.min(y - (top ? 28 : 20), Math.max(0, pane.contentHeight - pane.height)))
            pane._keepY = pane.contentY
        }
    }

    // ── the nav: the word, the search, then the pages. Nothing is boxed: the one plate is the page you are on ────
    Item { id: rail; x: 17; width: st.railW; height: parent.height
        property Item cur: null                // the row of the page in front: the highlight sits behind it
        Txt { x: 12; y: 22; height: 36; verticalAlignment: Text.AlignVCenter; text: "Settings"; lineHeight: 1.0
            font.pixelSize: 24; font.weight: Theme.wSemi; font.letterSpacing: -0.7 }
        Field { id: search; objectName: "settingsSearch"; x: 0; y: 68; width: parent.width; placeholder: "Search settings"
            onEdited: function (t) { st.query = t; pane.contentY = 0 }
            onAccepted: function (t) { st.openFirst() } }
        // the one highlight: it glides from page to page (it jumps with Reduce Motion)
        Rectangle { id: navHi; visible: !!rail.cur && !st.searching; radius: 12; color: Theme.glass2
            x: nav.x; width: nav.width; height: 36
            y: rail.cur && rail.cur.parent ? nav.y + rail.cur.parent.y + rail.cur.y : 0
            Rectangle { visible: Theme.dark; x: 12; width: parent.width - 24; height: 1; color: Qt.rgba(1, 1, 1, 0.08) }
            property bool settled: false
            Component.onCompleted: Qt.callLater(function () { navHi.settled = true })
            Behavior on y { enabled: navHi.settled; Glide { duration: Theme.move(Theme.base) } } }
        Column { id: nav; objectName: "settingsNav"; x: 0; y: 114; width: parent.width; spacing: 2
            opacity: st.searching ? 0.55 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.fast } }
            Repeater {
                model: st.sections
                Column {
                    id: ni
                    required property var modelData
                    required property int index
                    readonly property bool on: modelData.value === st.tab && !st.searching
                    readonly property bool head: index > 0 && st.sections[index - 1].group !== modelData.group
                    readonly property int pending: st.dirtyIn(modelData.value)
                    width: nav.width
                    Item { visible: ni.head; width: 1; height: 10 }           // a breath between the groups, no caption
                    Rectangle { id: navRow; objectName: "settingsNav_" + ni.modelData.value; width: parent.width; height: 36; radius: 12
                        color: !ni.on && nm.containsMouse ? Theme.washHover : "transparent"
                        readonly property bool on: ni.on
                        onOnChanged: if (on) rail.cur = navRow
                        Component.onCompleted: if (on) rail.cur = navRow
                        activeFocusOnTab: true
                        Keys.onReturnPressed: st.go(ni.modelData.value)
                        Keys.onSpacePressed: st.go(ni.modelData.value)
                        Behavior on color { Tint {} }
                        FocusRing { on: parent.activeFocus; radius: parent.radius + 2 }
                        Icon { x: 12; anchors.verticalCenter: parent.verticalCenter; name: ni.modelData.icon; size: 16; color: ni.on ? Theme.ink : Theme.ink3 }
                        Txt { x: 39; anchors.verticalCenter: parent.verticalCenter; text: ni.modelData.text; wrapMode: Text.NoWrap; lineHeight: 1.0
                            font.weight: ni.on ? Theme.wSemi : Font.Normal; color: ni.on ? Theme.ink : Theme.ink2 }
                        // unsaved changes on this page, or things that want attention (the page's status strip)
                        Rectangle { visible: ni.pending > 0; anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter
                            width: 6; height: 6; radius: 3; color: Theme.blueprint }
                        Rectangle { objectName: "settingsBadge_" + ni.modelData.value; visible: !!ni.modelData.badge && ni.pending === 0
                            anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                            width: bt.implicitWidth + 10; height: 16; radius: 8; color: Theme.alpha(Theme.amber, 0.14)
                            Text { id: bt; anchors.centerIn: parent; text: ni.modelData.badge ? String(ni.modelData.badge) : ""; color: Theme.amber; font.family: Theme.mono; font.pixelSize: 11; renderType: Theme.textRender } }
                        MouseArea { id: nm; anchors.fill: parent; hoverEnabled: true; onClicked: st.go(ni.modelData.value) } }
                }
            }
        }
        // what you run
        Row { x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 20; spacing: 6
            Txt { kind: "fine"; tone: 3; text: "Form Studio"; anchors.verticalCenter: parent.verticalCenter }
            Txt { kind: "fine"; tone: 3; mono: true; text: Bridge.version; anchors.verticalCenter: parent.verticalCenter } }
    }

    // ── the page ─────────────────────────────────────────────────────────────────────────────────────────────────
    Flickable {
        id: pane
        objectName: "settingsScroll"
        x: rail.x + st.railW + 12; width: parent.width - x; y: 1; height: parent.height - 2
        clip: true; boundsBehavior: Flickable.StopAtBounds
        contentHeight: page.implicitHeight + 28 + 40 + (saveBar.shown ? 56 : 0)
        // The page keeps its place while its rows are laid out again (the settings, the modules or the plan answer
        // a moment after the page opens, or after a choice is saved): rebuilt rows shrink the page for an instant,
        // the view was pulled to the top by it and stayed there, and what was under the pointer moved away. Where
        // the reader put the page is kept (_keepY: set by scrolling, by reveal() and by a tab's change) and given
        // back as the page grows again; a page that stays shorter keeps its new end after a second.
        // The view's own move to fit a shorter page (_fit) is not the reader's, so it never replaces _keepY.
        property real _keepY: 0
        property real _lastH: 0
        property bool _fitting: false
        onContentYChanged: if (!_fitting && contentHeight === _lastH) _keepY = contentY
        onContentHeightChanged: {
            _lastH = contentHeight
            _keepY = Math.max(0, _keepY + _anchorShift())
            _fit()
            keepSettle.restart()
            reanchorLater.restart()              // nested rows may take their places a moment after the page's height
        }
        function _fit() {
            var y = Math.min(_keepY, Math.max(0, contentHeight - height))
            if (Math.abs(contentY - y) > 0.5 && !moving) { _fitting = true; contentY = y; _fitting = false }
        }
        // The row whose Install was pressed stays where it is on screen: when a log above it closes (the last
        // install's) or something above it is laid out again, the view moves with the row instead of the row moving
        // under the pointer. Growth below the row (its own log opening) moves nothing.
        property var _anchor: null
        property real _anchorAt: 0
        function _anchorY() {
            try { return _anchor && _anchor.visible ? _anchor.mapToItem(contentItem, 0, 0).y : -1 } catch (e) { return -1 }
        }
        function _anchorShift() {
            var y = _anchorY()
            if (y < 0) return 0
            var d = y - _anchorAt, seen = _anchorAt + 24 > contentY && _anchorAt < contentY + height
            _anchorAt = y
            return seen && Math.abs(d) > 0.5 ? d : 0          // only while the row is on screen
        }
        function _reanchor() { var d = _anchorShift(); if (d) { _keepY = Math.max(0, _keepY + d); _fit() } }
        // a log closing above and the row's own log opening can leave the page's height as it was: the row and each
        // item it sits in are watched for a move as well, which a layout reports before the frame is drawn
        property var _watched: []
        function _watch(it) {
            _watched.forEach(function (p) { try { p.yChanged.disconnect(pane._reanchor) } catch (e) {} })
            var list = []
            for (var p = it; p && p !== contentItem; p = p.parent) { p.yChanged.connect(pane._reanchor); list.push(p) }
            _watched = list
        }
        Connections { target: Store
            function onInstallAnchorChanged() { pane._anchor = Store.installAnchor; pane._anchorAt = pane._anchorY(); pane._watch(pane._anchor) } }
        Component.onDestruction: _watch(null)
        Timer { id: keepSettle; interval: 1000; onTriggered: pane._keepY = pane.contentY }
        // (a timer, not Qt.callLater: it goes with the sheet, so a sheet closed in the meantime runs nothing)
        Timer { id: reanchorLater; interval: 0; onTriggered: pane._reanchor() }
        ScrollBar.vertical: ScrollBar { width: 6; policy: pane.contentHeight > pane.height + 1 ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        Column {
            id: page; x: 18; y: 27; width: pane.width - 18 - 30; spacing: 22
            // a search says what it found; a page needs no title of its own: the nav names it
            Column { visible: st.searching; width: parent.width; spacing: 3
                Txt { objectName: "settingsTitle"; text: "Search"; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15 }
                Txt { tone: 2; width: parent.width; font.pixelSize: 12
                    text: st.found.length ? F.plural(st.found.length, "result") + " for “" + st.query.trim() + "”. Return opens the first."
                                          : "Nothing in Settings matches “" + st.query.trim() + "”. Try another word: a module, an agent or what a setting does." } }
            Plate { objectName: "settingsResults"; visible: st.searching && st.found.length > 0
                Repeater { model: st.searching ? st.found : []
                    Item { id: res; required property var modelData; required property int index
                        objectName: "searchResult"; readonly property string anchor: modelData.anchor; readonly property string tabId: modelData.tab
                        readonly property var row: modelData.kind === "setting" ? (st.rowOf(modelData.anchor)[0] || null) : null
                        width: parent ? parent.width : 0; height: Math.max(52, rc.implicitHeight + 18)
                        activeFocusOnTab: true
                        Keys.onReturnPressed: st.jump(modelData.tab, modelData.anchor)
                        Keys.onSpacePressed: st.jump(modelData.tab, modelData.anchor)
                        FocusRing { on: res.activeFocus; radius: 12 }
                        Rectangle { visible: res.index > 0; x: 16; width: parent.width - 32; height: 1; color: Theme.rule }
                        Rectangle { x: 4; y: 4; width: parent.width - 8; height: parent.height - 8; radius: 12
                            color: rm.pressed ? Theme.washPress : rm.containsMouse ? Theme.washHover : "transparent"
                            Behavior on color { Tint {} } }
                        Icon { x: 16; anchors.verticalCenter: parent.verticalCenter; size: 15; color: Theme.ink3
                            name: ({ setting: "sliders_horizontal", action: "arrow_right", module: "package", agent: "sparkles", group: "list" })[res.modelData.kind] || "search" }
                        Column { id: rc; x: 42; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 42 - val.width - 40; spacing: 2
                            Txt { kind: "fine"; tone: 3; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                text: (st.tabNames[res.modelData.tab] || "") + (st.groupOf(res.modelData) ? "  ›  " + st.groupOf(res.modelData) : "") }
                            Txt { width: parent.width; text: res.modelData.text; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                            Txt { width: parent.width; visible: text !== ""; kind: "fine"; tone: 2; text: res.modelData.sub; elide: Text.ElideRight; wrapMode: Text.NoWrap } }
                        // a setting shows what it is set to now
                        Txt { id: val; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, 220); mono: true; kind: "fine"; tone: 2; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
                            text: !res.row ? "" : res.row.type === "bool" ? (st.current(res.row) ? "On" : "Off")
                                : (Array.isArray(st.current(res.row)) ? st.current(res.row).join(" × ") : String(st.current(res.row) === null || st.current(res.row) === undefined ? "" : st.current(res.row)))
                                  + (res.row.unit && String(st.current(res.row)) !== "" ? " " + res.row.unit : "") }
                        MouseArea { id: rm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: st.jump(res.modelData.tab, res.modelData.anchor) } } } }
            // a page is laid out once the settings are read, so nothing on it moves under the pointer when they arrive
            Txt { visible: !st.cfg && !st.searching; tone: 2; text: "Reading the settings…" }
            // only the page in front is made. Modules, the one long page, is made over the next frames (asynchronous):
            // the sheet is on screen at once instead of after some 600 ms of rows built in one frame
            Loader { width: parent.width; active: !st.searching && st.tab === "general" && !!st.cfg; visible: active; sourceComponent: Component { SettingsGeneral { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "chat" && !!st.cfg; visible: active; sourceComponent: Component { SettingsAgents { sheet: st } } }
            // once asked for it stays made (hidden on the other pages): an asynchronous Loader turned off while it was
            // still building left a second copy of the page behind, drawn over the next one
            Loader { width: parent.width; active: st.modulesMade; visible: !st.searching && st.tab === "software"; asynchronous: true; sourceComponent: Component { SettingsModules { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "printer" && !!st.cfg; visible: active; sourceComponent: Component { SettingsPrinting { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "costs"; visible: active; sourceComponent: costsPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "appearance"; visible: active; sourceComponent: Component { SettingsAppearance { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "backups" && !!st.cfg; visible: active; sourceComponent: Component { SettingsBackups { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "updates" && !!st.cfg; visible: active; sourceComponent: Component { SettingsUpdates { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "privacy"; visible: active; sourceComponent: Component { SettingsPrivacy { sheet: st } } }
            Loader { width: parent.width; active: !st.searching && st.tab === "about"; visible: active; sourceComponent: Component { SettingsAbout { sheet: st } } }
        }
        // where a jump landed: the row lights for a moment, then the light fades (it follows the row while it lasts)
        Rectangle { id: flash; objectName: "settingsFlash"; z: 5; radius: 14; color: Theme.alpha(Theme.datum, Theme.dark ? 0.10 : 0.08)
            border.width: 1; border.color: Theme.alpha(Theme.datum, 0.55); opacity: 0; visible: opacity > 0.01
            property Item target: null
            function place() { if (!target) return; try { var p = target.mapToItem(pane.contentItem, 0, 0)
                x = p.x - 4; y = p.y - 2; width = target.width + 8; height = (target.headH !== undefined ? target.headH : Math.min(target.height, 400)) + 4 } catch (e) { target = null } }
            function show(it) { target = it; place(); fl.restart() }
            Timer { interval: 50; repeat: true; running: flash.visible; onTriggered: flash.place() }
            SequentialAnimation { id: fl
                NumberAnimation { target: flash; property: "opacity"; to: 1; duration: Theme.fast }
                PauseAnimation { duration: 900 }
                NumberAnimation { target: flash; property: "opacity"; to: 0; duration: Theme.slow }
                ScriptAction { script: flash.target = null } } }
    }
    // the page slides under the sheet's edges
    Fade { x: pane.x; y: 1; width: pane.width - 1; height: 16; opacity: pane.atYBeginning ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        c0: Theme.alpha(Theme.shade, Theme.dark ? 0.26 : 0.07); c1: "transparent" }
    Fade { x: pane.x; y: parent.height - 17; width: pane.width - 1; height: 16; opacity: pane.atYEnd || pane.contentHeight <= pane.height ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        c0: "transparent"; c1: Theme.alpha(Theme.shade, Theme.dark ? 0.3 : 0.08) }

    // ── unsaved changes: a bar that floats at the foot of the page while there are any ──────────────────────────
    Item { id: saveBar; objectName: "settingsSaveBar"
        readonly property bool shown: st.dirty > 0
        x: pane.x + 18; width: pane.width - 18 - 30; height: 48; y: parent.height - height - 18
        opacity: shown ? 1 : 0; visible: opacity > 0.001
        Behavior on opacity { NumberAnimation { duration: Theme.base } }
        transform: Translate { y: saveBar.shown ? 0 : Theme.shift(8); Behavior on y { Glide { duration: Theme.base } } }
        Shadow { radius: 16; spread: 22; drop: 10; strength: Theme.dark ? 0.8 : 0.35 }
        Rectangle { anchors.fill: parent; radius: 16; color: Theme.glassSolid; border.width: 1; border.color: Theme.dark ? Theme.glassEdge : Theme.rule2 }
        Txt { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - saveActs.width - 12; kind: "fine"; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
            color: st.closeAsked || st.cfg && st.cfg.env_overrides.length > 0 ? Theme.amber : Theme.ink2
            text: !st.cfg ? "" : st.closeAsked ? F.plural(st.dirty, "change") + " not saved. Save before closing?"
                : st.cfg.env_overrides.length > 0 ? "Set outside the file for this run: " + st.cfg.env_overrides.join(", ") + ". Those win."
                : (st.cfg.exists ? "Saved to " : "Will create ") + st.cfg.path_short + " · a backup is kept on every save" }
        Row { id: saveActs; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 6
            Btn { objectName: "settingsRevert"; small: true; kind: "quiet"; text: st.closeAsked ? "Discard and close" : "Revert"
                onClicked: { if (st.closeAsked) st.discardAndClose(); else { st.edits = ({}); st.rev++ } } }
            Btn { objectName: "settingsSave"; small: true; kind: "primary"; icon: "check"; keys: "Return"
                text: st.closeAsked ? "Save and close" : "Save " + F.plural(Math.max(1, st.dirty), "change"); onClicked: st.closeAsked ? st.saveAndClose() : st.save() } } }

    // ── Costs: the rates cost estimates use, per shop (form/costing/rates.py) ─────────────────────────────────────
    Component { id: costsPage
        Column { spacing: 26
            SettingsGroup { title: "Rates"; anchor: "group:rates"; applies: "Applies at once"
                sub: "Each rate is published (with its source and the date it was read), yours, or an assumed process parameter. Money is never assumed."
                CostRates { objectName: "settingsCostRates" } } } }
}
