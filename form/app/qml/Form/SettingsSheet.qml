import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import FormNative
import "F.js" as F
import "SettingsPages.js" as Pages

// Settings (direction I): a bare column of pages on the left under the word "Settings", one page on the right, on
// one deep pane of glass. No title bar and no action bar: the sheet lays out its whole card (bareHead, fillsBody:
// SheetHost.qml), the nav stays put and only the page scrolls.
//
//   General              what Form Studio is set up for (tiles with a switch), the engines (and mesh generators)
//                        with their licence, size and state, how designs are refined, the project folder
//   Agents & models      every way chat can reach a model, and the defaults for new conversations
//   Modules              every module by its neutral name: what it adds, its size, Not installed / Installing x% /
//                        Ready / Needs update, Install, Update or Remove (ModulesPanel); then agents and other apps
//   Printing             only with the 3D printing capability: the default printer, the slicer, the plate
//   Costs                the cost models' rates: published (cited, dated), assumed parameters, or yours per shop
//   Other apps           where Blender, OpenSCAD and FreeCAD are, and what "Open in…" hands files to
//   Appearance           dark, light or the system's; Reduce motion
//   Backups              the schedule and destinations, the last backup, verify and restore, Recently deleted
//   Setup & Updates      what this computer has and what you need (one "Set up everything I need"), the health
//                        check and Repair, app and module updates, rollback, advisories, offline
//                        bundles, the proxy and a company CA (SetupPage.qml)
//   Privacy              usage statistics (opt-in): the switch, the exact JSON a batch sends, Delete my data; the
//                        community tuning pack; the local log (form/telemetry.py, form/tuning.py, docs/PRIVACY.md)
//   Advanced             limits and fallbacks, with the key each one has in studio.toml
//   About                the version, and Licences: the one place the app names what it is built on (LicencesView)
//
// A page is titled groups of rows on thin glass. Rows that edit studio.toml collect in `edits`; while there are any, a
// bar floats at the foot of the page with what is saved where, Revert and Save: only the changed keys are rewritten,
// comments and other keys stay, and the previous file is kept as a backup next to it (form/config_edit.py). Things
// that apply at once say so and do not wait for Save: appearance, "Set up for" (form/capabilities.py: on installs
// what it needs, off hides it and never uninstalls), the default printer, and "Use in Form Studio".
// Open with Store.openSettings("general" | "printer" | "chat" | "costs" | "apps" | "appearance" | "backups" | "updates" | "privacy" | "advanced" | "software" | "about").
// The search under the title finds rows on every page.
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
    // a quieter plate than `glass`: every other row of a list, a tile that is off
    readonly property color glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)
    // the pages (SettingsPages.js, shared with the palette); Modules carries how many items need attention
    readonly property var sections: Pages.shown(Store.printOn).map(function (p) {
        return p.value === "software" ? Object.assign({}, p, { badge: Store.setupAttention && Store.setupAttention.length ? Store.setupAttention.length : 0 }) : p })
    readonly property var tabNames: Pages.names
    readonly property var section: { for (var i = 0; i < sections.length; i++) if (sections[i].value === tab) return sections[i]; return sections[0] }
    readonly property string pageTitle: searching ? "Search" : section.text        // the page in front, by name
    function accept() { if (dirty > 0) save() }
    readonly property var props: Store.sheet && Store.sheet.props ? Store.sheet.props : ({})
    property string tab: props.tab === "printer" && !Store.printOn ? "general" : (props.tab || "general")
    onTabChanged: { pane._anchor = null; pane._watch(null); pane.contentY = 0
        if (tab) Store.useNote({ event: "panel", item: "settings_" + tab }) }       // pages opened (form/usage_app.py)
    property string query: ""                  // Settings search: rows from every page whose label, help or key match
    property var edits: ({})                   // key → new value, not yet saved
    property int rev: 0                        // bumped on Revert and Save so the fields show the stored values again
    readonly property var cfg: Store.config
    readonly property int dirty: F.keys(edits).length
    readonly property bool searching: query.trim() !== ""
    function matches(r) { var q = query.trim().toLowerCase(); return (r.label + " " + (r.help || "") + " " + r.key + " " + (st.tabNames[r.tab] || "")).toLowerCase().indexOf(q) >= 0 }
    readonly property var shownRows: cfg ? cfg.settings.filter(function (r) { return !r.hidden && !(r.tab === "printer" && !Store.printOn) }) : []
    readonly property var found: searching ? shownRows.filter(st.matches) : []
    function rowsOf(tab, pick) { return shownRows.filter(function (r) { return r.tab === tab && (!pick || pick(r)) }) }
    function isDefaultsRow(r) { return ["chat.agent", "chat.model", "chat.effort", "chat.auto_effort"].indexOf(r.key) >= 0 }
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
    Component.onCompleted: { Store.sheetGuard = st.canClose; if (!Store.config) Store.loadConfig(); if (!Store.software) Store.checkSoftware(); if (!Store.caps) Store.loadCaps(); st.loadKeys(); st.loadProviders()
        if (props.addProvider) st.editingProvider = null }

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
    readonly property var cliAgents: Store.chatAgents.filter(function (a) { return a.kind !== "api" })
    readonly property var apiAgents: Store.chatAgents.filter(function (a) { return a.kind === "api" && !a.local && !a.custom })
    readonly property var localAgents: Store.chatAgents.filter(function (a) { return a.kind === "api" && a.local && !a.custom })
    // providers you added by address (form/agents/custom.py): their settings from GET /providers, their models from /chat
    property var providers: []
    property var editingProvider: undefined      // undefined: no editor; null: adding; a provider: editing it
    function loadProviders() { Store.get("/providers").then(function (r) { st.providers = r.providers }, function () {}) }
    function agentOf(id) { return Store.agentInfo(id) }

    // mesh generators (form/generate): words or a picture to a mesh, rebuilt as CAD. Each is off until its switch
    // here is on; a hosted one also needs its key (Agents & models). Nothing is sent by turning one on.
    property var generators: []
    function loadGenerators() { Store.get("/generate/providers").then(function (r) { st.generators = r.providers || [] }, function () {}) }
    function setGenerator(id, on) { Store.post("/generate/enable", { provider: id, on: on }).then(function () { st.loadGenerators() }, Store.fail) }

    // the engines on General: everything Form Studio runs or hands a design to, agents apart (they have their page)
    readonly property var engineRows: Store.software ? Store.software.software.filter(function (r) {
        var g = st.groupOf(r.id)
        return r.id !== "claude.signin" && r.id !== "data" && !r.absent && g !== "ai" && g !== "agents" && (g !== "slicer" || Store.printOn) })
        .map(function (r) { return { r: r, name: st.shortName(r.label), why: st.shortWhy(r.why), meta: st.engineMeta(r) } }) : []
    // made once per id: a new read of the software list updates the rows in place (see SetupList)
    readonly property string engineSig: engineRows.map(function (e) { return e.r.id }).join("|")
    readonly property var engineKeys: engineSig === "" ? [] : engineSig.split("|")
    readonly property var engineById: { var m = ({}); engineRows.forEach(function (e) { m[e.r.id] = e }); return m }
    // the mesh generators' rows, in the same few words
    readonly property var generatorRows: st.generators.map(function (g) {
        var lic = String(g.licence || "").split(/[;(:]/)[0].trim()
        return { g: g, name: st.shortName(g.title),
                 why: g.kind === "local" ? "a mesh from words or a picture, made here" : "a mesh from words or a picture, on your key",
                 meta: [/terms of service|licen[cs]e/i.test(lic) ? "" : lic, g.kind === "local" ? "on this computer" : "hosted"].filter(function (x) { return x }).join(" · ") } })
    // an engine's row says it in a few words: the registry's long sentences stay in the tip and on Modules
    function shortName(s) { return String(s || "").replace(/\s*\([^)]*\)\s*$/, "") }
    function shortWhy(s) {
        var t = String(s || "").replace(/^Optional[^:]*:\s*/, "").replace(/\s*\([^)]*\)/g, "").replace(/\.\s*$/, "")
        var cut = t.search(/\.\s/); if (cut > 0) t = t.slice(0, cut)
        var w = t.split(" ")[0]; return w.slice(1) === w.slice(1).toLowerCase() ? t[0].toLowerCase() + t.slice(1) : t }
    function shortLicence(s) {
        return String(s || "").replace(/\s*\([^)]*\)/g, "").split(/[;,]\s*/).map(function (x) { return x.trim() })
            .map(function (x) { return x.replace(/-Clause$/, "") }).filter(function (x, i, a) { return x && a.indexOf(x) === i }).join(", ") }
    function shortSize(r) {
        var g = st.groupOf(r.id)
        if (r.id === "kernel" || r.id === "parts") return "in the app"
        if (g === "cad" || g === "slicer") return "your copy"          // their own program, the person's copy
        var m = String(r.size || "").match(/(\d[\d.,]*)\s*(KB|MB|GB)/)
        return m ? m[1] + " " + m[2] : "" }
    function engineMeta(r) { return r.module && r.module.size ? r.module.size : st.shortSize(r) }
    function groupOf(id) {
        var gs = Store.software ? Store.software.groups : []
        for (var i = 0; i < gs.length; i++) if (gs[i].items.indexOf(id) >= 0) return gs[i].id
        return "" }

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

    // ── the nav: the word, the search, then the pages. Nothing is boxed: the one plate is the page you are on ────
    Item { id: rail; x: 17; width: st.railW; height: parent.height
        property Item cur: null                // the row of the page in front: the highlight sits behind it
        Txt { x: 12; y: 22; height: 36; verticalAlignment: Text.AlignVCenter; text: "Settings"; lineHeight: 1.0
            font.pixelSize: 24; font.weight: Theme.wSemi; font.letterSpacing: -0.7 }
        Field { id: search; objectName: "settingsSearch"; x: 0; y: 68; width: parent.width; placeholder: "Search settings"
            onEdited: function (t) { st.query = t; pane.contentY = 0 } }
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
                        // unsaved changes on this page, or things that want attention
                        Rectangle { visible: ni.pending > 0; anchors.right: parent.right; anchors.rightMargin: 13; anchors.verticalCenter: parent.verticalCenter
                            width: 6; height: 6; radius: 3; color: Theme.blueprint }
                        Rectangle { visible: !!ni.modelData.badge && ni.pending === 0; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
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
    function go(v) { search.text = ""; st.query = ""; st.tab = v }
    // Bring something that just appeared on the page (the provider editor) into view at once, so its first field is
    // under the pointer and never below the sheet's edge. The columns are laid out first: a new item has no place yet.
    function reveal(it) {
        if (!it) return
        for (var p = it.parent; p && p !== pane.contentItem; p = p.parent) if (p.forceLayout) p.forceLayout()
        var y = it.mapToItem(pane.contentItem, 0, 0).y
        if (y < pane.contentY + 8 || y + it.height > pane.contentY + pane.height - 24)
            pane.contentY = Math.max(0, Math.min(y - 20, Math.max(0, pane.contentHeight - pane.height)))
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
                    text: st.found.length ? F.plural(st.found.length, "setting") + " on every page match “" + st.query.trim() + "”."
                                          : "No setting matches “" + st.query.trim() + "”." } }
            // a page is laid out once the settings are read, so nothing on it moves under the pointer when they arrive
            Txt { visible: !st.cfg; tone: 2; text: "Reading the settings…" }
            SettingsRows { visible: st.searching && st.found.length > 0; sheet: st; rows: st.searching ? st.found : [] }
            // only the page in front is made. Modules, the one long page, is made over the next frames (asynchronous):
            // the sheet is on screen at once instead of after some 600 ms of rows built in one frame
            Loader { width: parent.width; active: !st.searching && st.tab === "general" && !!st.cfg; visible: active; sourceComponent: generalPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "chat" && !!st.cfg; visible: active; sourceComponent: agentsPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "software"; visible: active; asynchronous: true; sourceComponent: softwarePage }
            Loader { width: parent.width; active: !st.searching && st.tab === "printer" && !!st.cfg; visible: active; sourceComponent: printingPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "apps" && !!st.cfg; visible: active; sourceComponent: appsPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "costs"; visible: active; sourceComponent: costsPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "appearance"; visible: active; sourceComponent: appearancePage }
            Loader { width: parent.width; active: !st.searching && st.tab === "backups" && !!st.cfg; visible: active; sourceComponent: backupsPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "updates" && !!st.cfg; visible: active; sourceComponent: updatesPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "privacy"; visible: active; sourceComponent: privacyPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "advanced" && !!st.cfg; visible: active; sourceComponent: advancedPage }
            Loader { width: parent.width; active: !st.searching && st.tab === "about"; visible: active; sourceComponent: aboutPage }
        }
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

    // a titled group on a page: its title, a mono note for what applies at once, one quiet line, then its rows
    component Group: Column {
        id: grp
        property string title: ""
        property string sub: ""
        property string applies: ""          // "Applies at once" for things that do not wait for Save
        default property alias content: inner.data
        width: parent ? parent.width : 0; spacing: 12
        Column { width: parent.width; spacing: 3
            Row { spacing: 10
                Txt { text: grp.title; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
                Txt { kind: "fine"; mono: true; tone: 3; visible: text !== ""; text: grp.applies; anchors.verticalCenter: parent.verticalCenter } }
            Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860); visible: text !== ""; text: grp.sub } }
        Column { id: inner; width: parent.width; spacing: 10 }
    }

    // ── General ──────────────────────────────────────────────────────────────────────────────────────────────────
    Component { id: generalPage
        Column { spacing: 26
            Component.onCompleted: st.loadGenerators()
            Group { title: "Set up for"
                sub: "What this copy of Form Studio is for. Each choice installs only what it needs, after you click. Off hides it and uninstalls nothing."
                Txt { visible: !Store.caps; kind: "fine"; tone: 3; text: "Reading what Form Studio is set up for…" }
                CapCards { objectName: "settingsCaps"; width: parent.width; settings: true; pick: Store.caps ? Store.caps.chosen : []
                    onToggled: function (id, on) { Store.setCap(id, on) } }
                InstallLog { width: parent.width; place: "caps" } }
            // every engine by name, with its licence and size and where it stands. A switch says whether Form Studio
            // calls one that is installed; Install sets one up; the rest is on Modules.
            Group { title: "Engines"
                sub: "Each with its size here. Nothing is downloaded until you choose Install; Modules has them all."
                Txt { visible: !Store.software; kind: "fine"; tone: 3; text: "Looking at what is installed…" }
                Column { id: engList; objectName: "settingsEngines"; width: parent.width; visible: st.engineRows.length > 0
                    Repeater { model: st.engineKeys
                        Rectangle { id: er; required property string modelData; required property int index
                            readonly property var e: st.engineById[modelData] || ({ r: { id: "", label: "", why: "", status: "info", use: null, installable: false }, name: "", why: "", meta: "" })
                            readonly property var r: e.r
                            readonly property var step: Store.installStep(r.id)
                            readonly property bool starting: Store.installStarting !== "" && Store.installStarting === r.id
                            readonly property bool queued: starting || !!step && (step.state === "running" || step.state === "waiting")
                            readonly property bool hosts: Store.installFrom === r.id && !!Store.installJob     // its log is under it
                            readonly property real baseH: Math.max(44, Math.ceil(Math.max(en.implicitHeight, ew.implicitHeight)) + 18)
                            readonly property bool ok: r.status === "ok"
                            readonly property bool locked: !!r.use && r.use.locked_by !== ""
                            readonly property real metaW: st.narrow ? 0 : Math.min(270, Math.round(width * 0.3))
                            readonly property real nameW: Math.min(220, Math.round(width * 0.21))
                            objectName: "engineRow"; readonly property string sid: r.id
                            width: engList.width; height: baseH + (elog.active ? elog.height + 14 : 0); radius: 12; color: index % 2 === 0 ? st.glass3 : "transparent"
                            // the log of the install this row started, under the row (made only while it is this row's)
                            Loader { id: elog; objectName: "rowInstallLog"; readonly property string sid: er.r.id
                                x: 34; y: er.baseH; width: parent.width - 34 - 14; active: er.hosts; visible: active
                                sourceComponent: InstallLog { place: er.r.id } }
                            Item { width: parent.width; height: er.baseH
                            Rectangle { x: 13; width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter
                                color: er.ok ? Theme.pass : "transparent"; border.width: er.ok ? 0 : 1.5; border.color: Theme.ink3 }
                            Txt { id: en; x: 34; width: er.nameW; anchors.verticalCenter: parent.verticalCenter; text: er.e.name; font.weight: Theme.wSemi; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 1.0 }
                            Txt { id: ew; x: 34 + er.nameW + 12; width: Math.max(0, parent.width - x - er.metaW - 12 - 128); anchors.verticalCenter: parent.verticalCenter; tone: 2; font.pixelSize: 12
                                text: er.e.why; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 1.0 }
                            Txt { visible: er.metaW > 0; x: parent.width - 128 - er.metaW; width: er.metaW - 8; anchors.verticalCenter: parent.verticalCenter; mono: true; tone: 2; font.pixelSize: 11
                                text: er.e.meta; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                            MouseArea { id: erm; anchors.fill: parent; anchors.rightMargin: 128; hoverEnabled: true; onClicked: st.go("software") }
                            Tip { show: erm.containsMouse; text: er.r.label + ": " + (er.r.about || er.r.why) + (er.r.size ? "\nSize: " + er.r.size : "") }
                            // where it stands, and the one thing to do about it
                            Row { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                Spinner { visible: er.queued; size: 12; anchors.verticalCenter: parent.verticalCenter }
                                Txt { visible: er.queued; kind: "fine"; tone: 2; text: er.starting ? "Starting…" : er.step && er.step.state === "running" ? "Installing…" : "Waiting"; anchors.verticalCenter: parent.verticalCenter }
                                Txt { visible: !er.queued && er.ok && !!er.r.use; kind: "fine"; tone: 3; anchors.verticalCenter: parent.verticalCenter; text: Store.useOn(er.r) ? "In use" : "Off" }
                                Toggle { objectName: "engineUse"; readonly property string sid: er.r.id; visible: !er.queued && er.ok && !!er.r.use; anchors.verticalCenter: parent.verticalCenter
                                    checked: Store.useOn(er.r); enabled: !er.locked && !Store.installing
                                    onToggled: function (on) { Store.setUse(er.r, on) } }
                                Rectangle { visible: !er.queued && er.ok && !er.r.use; width: inT.implicitWidth + 22; height: 26; radius: 13; color: "transparent"; border.width: 1; border.color: Theme.rule2
                                    anchors.verticalCenter: parent.verticalCenter
                                    Txt { id: inT; anchors.centerIn: parent; font.pixelSize: 12; tone: 2; text: "Installed"; lineHeight: 1.0 } }
                                Btn { objectName: "engineInstall"; readonly property string sid: er.r.id; small: true; anchors.verticalCenter: parent.verticalCenter
                                    visible: !er.queued && !er.ok && er.r.status !== "info" && er.r.installable; text: "Install"; enabled: !Store.installing
                                    tip: er.r.noncommercial ? "Non-commercial use only: accept it on Modules first" : "Every file is checked before it is used"
                                    onClicked: { if (er.r.noncommercial) st.go("software"); else Store.installRow(er.r.id, er) } }
                                Btn { small: true; kind: "quiet"; anchors.verticalCenter: parent.verticalCenter
                                    visible: !er.queued && !er.ok && !(er.r.status !== "info" && er.r.installable); text: er.r.status === "info" ? "Details" : "Not found"
                                    tip: "Where it is looked for, and its page: Modules"; onClicked: st.go("software") } } } } }
                    // the mesh generators (form/generate): words or a picture to a mesh, rebuilt as CAD. Each is off
                    // until its switch here is on; a hosted one also needs its key (Agents & models). A switch sends
                    // nothing: Home › Or make › More › Generate shows what a run sends before it sends it.
                    Repeater { model: st.generatorRows
                        Rectangle { id: gr; required property var modelData; required property int index
                            readonly property var g: modelData.g
                            readonly property real metaW: st.narrow ? 0 : Math.min(270, Math.round(width * 0.3))
                            readonly property real nameW: Math.min(220, Math.round(width * 0.21))
                            objectName: "generatorRow"; readonly property string sid: g.id
                            width: engList.width; height: 44; radius: 12; color: (st.engineRows.length + index) % 2 === 0 ? st.glass3 : "transparent"
                            Rectangle { x: 13; width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter
                                color: gr.g.ready ? Theme.pass : "transparent"; border.width: gr.g.ready ? 0 : 1.5; border.color: Theme.ink3 }
                            Txt { x: 34; width: gr.nameW; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.name; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                            Txt { x: 34 + gr.nameW + 12; width: Math.max(0, parent.width - x - gr.metaW - 12 - 128); anchors.verticalCenter: parent.verticalCenter; tone: 2; font.pixelSize: 12
                                text: gr.modelData.why; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                            Txt { visible: gr.metaW > 0; x: parent.width - 128 - gr.metaW; width: gr.metaW - 8; anchors.verticalCenter: parent.verticalCenter; mono: true; tone: 2; font.pixelSize: 11
                                text: gr.modelData.meta; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                            MouseArea { id: grm; anchors.fill: parent; anchors.rightMargin: 128; hoverEnabled: true }
                            Tip { show: grm.containsMouse; text: gr.g.title + ": " + gr.g.why + (gr.g.licence ? "\nLicence: " + gr.g.licence : "") }
                            Row { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                Txt { kind: "fine"; tone: 3; anchors.verticalCenter: parent.verticalCenter
                                    text: !gr.g.implemented ? "Not yet" : gr.g.enabled ? (gr.g.ready ? "On" : "Needs set-up") : "Off" }
                                Toggle { objectName: "generatorUse"; readonly property string sid: gr.g.id; anchors.verticalCenter: parent.verticalCenter
                                    checked: !!gr.g.enabled; enabled: !!gr.g.implemented
                                    onToggled: function (on) { st.setGenerator(gr.g.id, on) } } } } } }
                Row { spacing: 8; height: 20
                    Icon { name: "lock"; size: 14; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter }
                    Txt { tone: 2; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter; lineHeight: 1.0
                        text: "Designs stay on this computer. Form Studio never starts a print, a machine or an upload by itself." } } }
            Group { title: "Designing"; sub: "What happens to a design after it builds."
                SettingsRows { sheet: st; rows: st.rowsOf("general", function (r) { return r.key.indexOf("refine.") === 0 }) }
                // what design refinement learned on this computer (form/refine/ledger.py)
                Rectangle { objectName: "settingsRefineLedger"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - resetLedger.width - 12; spacing: 3
                        Txt { text: "What refinement learned"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: "Which refinements helped which kinds of design, kept on this computer only" } }
                    Btn { id: resetLedger; objectName: "refineLedgerReset"; anchors.right: parent.right; anchors.rightMargin: 18
                        anchors.verticalCenter: parent.verticalCenter; small: true; icon: "rotate_ccw"; text: "Reset"
                        onClicked: Store.resetRefineLedger() } }
                // how long work takes here (form/metrics.py): it sizes kernel time limits; nothing is sent anywhere
                Rectangle { objectName: "settingsTimings"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - forgetTimings.width - 12; spacing: 3
                        Txt { text: "What timing taught it"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: "How long builds, exports and checks take here, by size: sizes time limits. Kept on this computer only" } }
                    Btn { id: forgetTimings; objectName: "metricsForget"; anchors.right: parent.right; anchors.rightMargin: 18
                        anchors.verticalCenter: parent.verticalCenter; small: true; icon: "rotate_ccw"; text: "Forget"
                        onClicked: Store.forgetMetrics() } } }
            Group { title: "Your designs"; sub: "Designs, their history and releases are plain files in one folder."
                SettingsRows { sheet: st; rows: st.rowsOf("general", function (r) { return r.key.indexOf("refine.") !== 0 }) }
                Row { spacing: 8
                    Btn { small: true; icon: "folder_open"; text: "Open the project folder"; onClicked: Bridge.openDataFolder() } } }
        } }

    // ── Appearance: how it looks, and how much it moves ──────────────────────────────────────────────────────────
    Component { id: appearancePage
        Column { spacing: 26
            Group { title: "Appearance"; applies: "Applies at once"
                sub: Bridge.appearanceOverride ? "Set to " + Bridge.appearanceOverride + " for this run by FORM_APPEARANCE."
                   : Theme.appearance === "system" ? "Follows the system: " + (Theme.dark ? "dark" : "light") + " now." : "The same bench, at night or by day."
                Row { id: looks; objectName: "appearanceSeg"; spacing: 10; enabled: !Bridge.appearanceOverride; opacity: enabled ? 1 : 0.5
                    Repeater {
                        model: [{ value: "dark", text: "Dark" }, { value: "light", text: "Light" }, { value: "system", text: "Match system" }]
                        Rectangle {
                            id: look
                            required property var modelData
                            readonly property bool on: (Bridge.appearanceOverride || Theme.appearance) === modelData.value
                            objectName: "appearance_" + modelData.value
                            width: Math.floor((looks.parent.width - 20) / 3); height: 104; radius: 16
                            color: on ? Theme.glass2 : lm.containsMouse ? Theme.glass : st.glass3
                            border.width: 1; border.color: on ? Theme.alpha(Theme.datum, 0.45) : Theme.rule
                            Behavior on color { Tint {} }
                            // a small picture of the bench in that appearance
                            Item { id: pic; x: 12; y: 12; width: parent.width - 24; height: 52; clip: true
                                Repeater {
                                    model: look.modelData.value === "system" ? [true, false] : [look.modelData.value === "dark"]
                                    Rectangle {
                                        required property bool modelData
                                        required property int index
                                        readonly property bool dk: modelData
                                        x: index * pic.width / 2; width: look.modelData.value === "system" ? pic.width / 2 : pic.width; height: pic.height
                                        radius: Theme.rSm; color: dk ? "#0b0b0c" : "#eeece8"; border.color: dk ? "#2a2a2c" : "#d9d6d1"; clip: true
                                        Rectangle { x: 8; y: 8; width: 26; height: parent.height - 16; radius: 5; color: dk ? "#1c1c1e" : "#ffffff" }
                                        Rectangle { x: 42; y: 10; width: Math.max(10, parent.width - 62); height: 5; radius: 2.5; color: dk ? "#f4f3f1" : "#161616"; opacity: 0.8 }
                                        Rectangle { x: 42; y: 21; width: Math.max(8, parent.width - 84); height: 4; radius: 2; color: dk ? "#74736f" : "#8b8a86"; opacity: 0.7 }
                                        Rectangle { x: 42; y: 33; width: 22; height: 9; radius: 4.5; color: dk ? "#3ee6ff" : "#06708d" } } } }
                            Txt { x: 14; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; text: look.modelData.text
                                font.weight: look.on ? Theme.wSemi : Theme.wMedium; color: look.on ? Theme.ink : Theme.ink2 }
                            Icon { visible: look.on; name: "circle_check"; size: 15; color: Theme.datum; anchors.right: parent.right; anchors.rightMargin: 12
                                anchors.bottom: parent.bottom; anchors.bottomMargin: 12 }
                            MouseArea { id: lm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: Theme.setAppearance(look.modelData.value) } }
                    } } }
            ThemeLook {}                       // wave W: standard, three colours or high contrast (ThemeLook.qml)
            // Reduce Motion: every movement becomes a short fade (Theme.move, Theme.shift). The system's own
            // setting turns it on too, and then this switch only says so.
            Group { title: "Motion"; applies: "Applies at once"
                Rectangle { objectName: "settingsReduceMotion"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - rmT.width - 16; spacing: 3
                        Txt { text: "Reduce motion"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: Bridge.reducedMotion ? "On: this computer asks apps to reduce motion." : "Panes, the build and results arrive with a short fade instead of moving. Follows the system's setting too." } }
                    Toggle { id: rmT; objectName: "reduceMotionToggle"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        checked: Theme.reduced; enabled: !Bridge.reducedMotion; opacity: enabled ? 1 : 0.5
                        onToggled: function (on) { Theme.reduceMotion = on } } } }
            FeelSettings { }          // instruments and sound (Feel.qml)
        } }

    // ── Agents & models: every way chat can reach a model, set up or not ─────────────────────────────────────────
    Component { id: agentsPage
        Column { spacing: 26
            // the two ways, in plain words (form/connect.py)
            Rectangle { objectName: "twoWays"; width: parent.width; radius: 16; color: Theme.glass; implicitHeight: ways.implicitHeight + 28
                Grid { id: ways; x: 18; y: 14; width: parent.width - 36; columns: 2; columnSpacing: 24; rowSpacing: 4
                    readonly property real cw: (width - columnSpacing) / 2
                    Txt { width: ways.cw; font.weight: Theme.wSemi; text: "Chat here" }
                    Txt { width: ways.cw; font.weight: Theme.wSemi; text: "Use Form Studio from your app" }
                    Txt { width: ways.cw; kind: "fine"; tone: 2; wrapMode: Text.Wrap
                        text: "Form Studio's own chat runs an agent on your account: Claude Code, Codex, Antigravity CLI, Gemini CLI, Qwen Code, OpenCode, Copilot, Cursor CLI, a provider's API key or a model on this computer. The agent needs to be installed and signed in." }
                    Txt { width: ways.cw; kind: "fine"; tone: 2; wrapMode: Text.Wrap
                        text: "Form Studio's tools inside Cursor, Claude Desktop, VS Code, Antigravity, Windsurf or an agent in your terminal (over MCP). Same tools, the full set; you chat in that app. It needs one entry in the app's settings, which Add writes." }
                    Btn { small: true; kind: "quiet"; icon: "chevron_down"; text: "Agents for chat"; onClicked: st.reveal(chatAgentsGroup) }
                    Btn { small: true; kind: "quiet"; icon: "chevron_down"; text: "Your apps"; onClicked: st.reveal(appsGroup) } } }
            ConnectCard { visible: !Store.chat.available; width: parent.width; onUseFromApp: st.reveal(appsGroup) }
            Group { title: "Defaults for new conversations"; sub: "Each conversation can also pick its own agent and model."
                visible: st.rowsOf("chat").length > 0
                SettingsRows { sheet: st; rows: st.rowsOf("chat", st.isDefaultsRow) } }
            Group { id: chatAgentsGroup; title: "Chat here: agent apps on this computer"
                sub: "Each runs on your own account with all of Form Studio's tools. Sign in opens a terminal window with the agent's own sign-in; Test sends one short message."
                Rectangle { visible: st.cliAgents.length > 0; width: parent.width; height: agList.implicitHeight; radius: 16
                    color: Theme.glass
                    Column { id: agList; width: parent.width
                        Repeater {
                            model: st.cliAgents
                            AgentRow { width: agList.width; a: modelData; first: index === 0; objectName: "agentRow"
                                required property var modelData
                                required property int index
                                onInstall: st.go("software") }
                        } } } }
            Group { id: appsGroup; title: "Use Form Studio from your app"
                sub: "Form Studio's tools inside the apps found on this computer (over MCP). Add writes one entry in the app's settings and keeps a backup; the app's other tools stay."
                AppsCard { width: parent.width } }
            Group { title: "Model provider APIs"
                sub: "Form Studio talks to the provider directly, with its own tools; no other app is needed. A key set in your environment is found by itself. Keys you add are kept in a private file on this computer and sent only to their provider."
                Rectangle { visible: st.apiAgents.length > 0; width: parent.width; height: apList.implicitHeight; radius: 16
                    color: Theme.glass
                    Column { id: apList; width: parent.width
                        Repeater {
                            model: st.apiAgents
                            AgentRow { width: apList.width; a: modelData; first: index === 0; k: st.keyFor(modelData.key || "")
                                objectName: "secretRow"                 // every provider API row takes a key
                                required property var modelData
                                required property int index
                                onSaveKey: function (v) { return st.saveKey(modelData.key, v) }
                                onClearKey: st.clearKey(modelData.key) }
                        } } } }
            // providers you added by address: any server in a format Form Studio speaks
            Group { title: "Your providers"
                sub: "A model service that is not listed above, a company gateway or a server on your network. Give its address; Form Studio finds the format, the models and whether they call tools."
                Loader { id: editorLd; visible: active; width: parent.width; active: st.editingProvider !== undefined
                    onLoaded: st.reveal(editorLd)
                    sourceComponent: ProviderEditor { width: parent ? parent.width : 600; editing: st.editingProvider
                        onClosed: st.editingProvider = undefined
                        onSaved: function (p) { st.editingProvider = undefined; st.loadProviders(); st.loadKeys(); Store.refreshAgents() } } }
                Rectangle { visible: st.providers.length > 0; width: parent.width; height: cpList.implicitHeight; radius: 16
                    color: Theme.glass
                    Column { id: cpList; width: parent.width
                        Repeater {
                            model: st.providers
                            ProviderRow { width: cpList.width; p: modelData; a: st.agentOf(modelData.id); first: index === 0; objectName: "providerRow"
                                required property var modelData
                                required property int index
                                onEdit: st.editingProvider = modelData
                                onChanged: st.loadProviders() }
                        } } }
                Btn { objectName: "addProvider"; small: true; icon: "plus"; text: "Add a provider…"; visible: st.editingProvider !== null
                    onClicked: st.editingProvider = null } }
            Group { title: "Local models"
                sub: "Servers on this computer, found on their usual ports. Nothing leaves this computer. The model must support tool calls."
                Rectangle { visible: st.localAgents.length > 0; width: parent.width; height: loList.implicitHeight; radius: 16
                    color: Theme.glass
                    Column { id: loList; width: parent.width
                        Repeater {
                            model: st.localAgents
                            AgentRow { width: loList.width; a: modelData; first: index === 0; objectName: "localRow"
                                required property var modelData
                                required property int index }
                        } } }
                Btn { small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"; busy: Store.agentsChecking; onClicked: Store.refreshAgents() } }
            Group { title: "What agents may do"; sub: "Chat itself, the web, spending and the page outside agents open."
                visible: st.rowsOf("chat").length > 0
                SettingsRows { sheet: st; rows: st.rowsOf("chat", function (r) { return !st.isDefaultsRow(r) }) } }
        } }

    // ── Modules ───────────────────────────────────────────────────────────────────────────────────────
    Component { id: softwarePage
        Column { spacing: 26
            ModulesPanel { width: parent.width }
            Group { title: "Agents and other apps"; sub: "Agents that can drive Form Studio, and apps it hands a design to."
                SoftwarePanel { skipModules: true; intro: false } }
        } }

    // ── About: the version, and the licences of everything Form Studio ships or installs ─────────────────────
    Component { id: aboutPage
        Column { spacing: 26
            Group { title: "Form Studio"; sub: "The version you run and where your designs are kept."
                Column { width: parent.width
                    KV { first: true; k: "Version"; value: Bridge.version }
                    KV { k: "Interface"; value: "Qt " + Bridge.qtVersion + " · Python " + Bridge.pythonVersion }
                    KV { k: "Projects folder"; value: Bridge.dataDirShort } } }
            Group { title: "Sponsor"; objectName: "settingsSponsor"; sub: "Form Studio is free and open source. If it helps you, you can sponsor its work."
                Btn { objectName: "settingsSponsorBtn"; kind: "quiet"; icon: "heart"; text: "Sponsor on GitHub"; x: -13
                    tip: "Opens github.com/sponsors/kaizensx in your browser"; onClicked: Store.sponsorOpen() } }
            Group { title: "Licences"; objectName: "settingsLicences"
                LicencesView { width: parent.width } }
        } }

    // ── Printing: the default printer, picked from the printers set up in your slicers ───────────────────────────
    Component { id: printingPage
        Column { spacing: 26
            Group { title: "Default printer"; applies: "Applies at once"
                Rectangle { id: dpCard; objectName: "settingsDefaultPrinter"
                    width: parent.width; height: Math.max(dp.implicitHeight + 30, 72); radius: 16; color: Theme.glass
                    readonly property var sl: Store.slicer || ({ available: false })
                    Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd
                        color: dpCard.sl.available ? Theme.alpha(Theme.datum, 0.12) : Theme.glass2
                        Icon { anchors.centerIn: parent; name: "printer"; size: 17; color: dpCard.sl.available ? Theme.datum : Theme.ink3 } }
                    Column { id: dp; x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - 18 - chooseBtn.width - 12; spacing: 3
                        Txt { objectName: "settingsPrinterName"; font.weight: Theme.wSemi; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: dpCard.sl.available ? dpCard.sl.presets.machine.name : "No slicer can be read" }
                        Txt { kind: "fine"; width: parent.width; wrapMode: Text.Wrap
                            text: dpCard.sl.available ? dpCard.sl.presets.filament.name + "  ·  " + dpCard.sl.presets.process.name + "  ·  " + (dpCard.sl.label || "")
                                  + (Store.studio && Store.studio.env.printer && Store.studio.env.printer.slicer ? "  ·  chosen in Form Studio" : "  ·  as selected in the slicer")
                                : (dpCard.sl.reason || "Install a slicer under Modules, or set the bed size under Advanced.") } }
                    Btn { id: chooseBtn; objectName: "settingsChoosePrinter"; icon: "printer"; text: "Choose printer…"
                        anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        tip: "Every printer set up in your slicers, with its filaments and processes"; onClicked: Store.openSheet("printer") } }
                // the slicer's own selection is not chosen in Form Studio yet: one click makes the checks use its bed
                Note { id: adopt; objectName: "settingsAdoptPrinter"; width: parent.width; kind: "plain"
                    readonly property var sl: Store.slicer || ({ available: false })
                    readonly property var pr: Store.studio ? Store.studio.env.printer : null
                    visible: !!sl.available && !!pr && !pr.machine && !!sl.envelope_mm
                             && sl.envelope_mm.map(Math.round).join() !== pr.envelope_mm.map(Math.round).join()
                    title: "The checks use " + (pr ? pr.envelope_mm.join(" × ") : "") + " mm"
                    text: visible ? sl.label + " slices on " + sl.presets.machine.name + " (" + sl.envelope_mm.map(function (x) { return Math.round(x) }).join(" × ") + " mm). Make it the default so the checks use the same bed." : ""
                    Btn { small: true; icon: "pin"; text: "Make it the default"
                        onClicked: Store.post("/printers/use", { "default": true, kind: adopt.sl.kind, machine: adopt.sl.presets.machine.name,
                                                                 filament: adopt.sl.presets.filament.name, process: adopt.sl.presets.process.name })
                            .then(function () { return Store.reloadStudio() }).then(function () { Store.loadConfig(); if (Store.pid) Store.refresh().then(function () { Store.rerunIfStale() }) }, Store.fail) } } }
            Group { title: "Slicing and plates"; sub: "Which slicer makes the slices, and how parts sit on the bed."
                SettingsRows { sheet: st; rows: st.rowsOf("printer") }
                Row { spacing: 10
                    Btn { small: true; icon: "printer"; text: "Compare slicers…"; onClicked: Store.openSheet("slicer") }
                    Btn { small: true; kind: "quiet"; icon: "package"; text: "Slicers under Modules"; onClicked: st.tab = "software" } } }
        } }

    // ── Costs: the rates cost estimates use, per shop (form/costing/rates.py) ─────────────────────────────────────
    Component { id: costsPage
        Column { spacing: 26
            Group { title: "Rates"; applies: "Applies at once"
                sub: "Each rate is published (with its source and the date it was read), yours, or an assumed process parameter. Money is never assumed."
                CostRates { objectName: "settingsCostRates" } } } }

    // ── Other apps ───────────────────────────────────────────────────────────────────────────────────────────────
    Component { id: appsPage
        Column { spacing: 26
            Group { title: "Where they are"; sub: "Leave a path empty and Form Studio looks in the usual places. Whether Form Studio uses an app that is installed is its switch under Modules."
                SettingsRows { sheet: st; rows: st.rowsOf("apps", function (r) { return r.type === "path" }) } }
            Group { title: "Open in…"; sub: "What a file is handed to when you open it from Form Studio."
                SettingsRows { sheet: st; rows: st.rowsOf("apps", function (r) { return r.type !== "path" }) } }
        } }

    // ── Backups (form/backup.py): GET /backup is the status, the backups in the folder and Recently deleted ─────────
    property var bk: null
    function loadBackup() { Store.get("/backup").then(function (r) { st.bk = r }, function () {}) }
    Timer { interval: 1500; repeat: true; running: st.tab === "backups" && !!st.bk && st.bk.running; onTriggered: st.loadBackup() }
    readonly property bool bkSaved: !!st.bk && (!!st.bk.settings.folder || !!st.bk.settings.git_remote)
    function backupNow() {
        Store.post("/backup/run", {}).then(function () {
            Store.toast("Backing up", "Every design and conversation, then every file is read back and checked.")
            st.bk = Object.assign({}, st.bk, { running: true }) }, Store.fail) }
    function verifyBackup(name) {
        Store.post("/backup/verify", { name: name }).then(function (r) {
            Store.toast(r.ok ? "Backup verified" : "This backup is damaged",
                        r.ok ? F.plural(r.checked, "file") + " match their SHA-256"
                             : r.damaged.length + " damaged, " + r.missing.length + " missing, " + r.extra.length + " unexpected") }, Store.fail) }
    function restoreBackup(name) {
        Store.post("/backup/restore", { name: name }).then(function (r) {
            Store.toast(r.restored.length ? "Restored " + F.plural(r.restored.length, "design") : "Nothing to restore",
                        r.skipped.length ? F.plural(r.skipped.length, "design") + " already here, kept as they are." : "Every file was checked against the backup first.")
            Store.reloadStudio(); st.loadBackup() }, Store.fail) }
    function undelete(entry) {
        Store.post("/backup/undelete", { entry: entry }).then(function (r) {
            Store.toast("Put back", (r.renamed_from ? "As " + r.id + ": the name was taken. " : "")
                        + (r.conversations_reattached ? F.plural(r.conversations_reattached, "conversation") + " attached again." : ""))
            Store.reloadStudio(); st.loadBackup() }, Store.fail) }
    // one quiet row of a list on glass: a title, one fine line, its actions on the right
    component BkRow: Item {
        id: br
        property string title: ""
        property string line: ""
        property bool mono: false
        property color lineColor: Theme.ink3
        default property alias actions: acts.data
        width: parent ? parent.width : 0; height: 52
        Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - acts.width - 12; spacing: 3
            Txt { text: br.title; mono: br.mono; font.weight: Theme.wMedium; width: parent.width; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
            Txt { kind: "fine"; text: br.line; color: br.lineColor; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap } }
        Row { id: acts; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 6 }
    }
    Component { id: backupsPage
        Column { spacing: 26
            Component.onCompleted: st.loadBackup()
            Group { title: "Now"; sub: st.bk ? st.bk.note : ""
                Rectangle { id: bkNow; objectName: "settingsBackupStatus"; width: parent.width; height: 72; radius: 16; color: Theme.glass
                    readonly property var last: st.bk ? st.bk.last : null
                    readonly property var ok: st.bk ? st.bk.last_ok : null
                    Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd; color: Theme.glass2
                        Icon { name: "archive"; size: 17; anchors.centerIn: parent; color: Theme.ink2 } }
                    Column { x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - nowBtn.width - 36; spacing: 3
                        Txt { width: parent.width; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: !st.bk ? "Reading…" : st.bk.running ? "Backing up…"
                                : bkNow.ok ? "Last backup " + F.ago(bkNow.ok.ts)
                                    + (bkNow.ok.folder ? " · " + F.bytes(bkNow.ok.folder.bytes) + " · " + (bkNow.ok.folder.verified ? "every file verified" : "not verified") : "")
                                    + (bkNow.ok.git ? " · pushed to Git" : "")
                                : "No backup yet" }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            color: st.bk && (st.bk.problem || (bkNow.last && !bkNow.last.ok)) ? Theme.amber : Theme.ink3
                            text: !st.bk ? "" : st.bk.problem ? st.bk.problem.message + " " + st.bk.problem.hint
                                : bkNow.last && !bkNow.last.ok && bkNow.last.error ? "The last run did not finish: " + bkNow.last.error.message
                                : !st.bkSaved ? "Choose a backup folder below, then save."
                                : !st.bk.settings.enabled ? "Automatic backups are off: back up by hand, or turn them on below."
                                : st.bk.next ? (st.bk.due ? "Due now: the next one starts within minutes" : "Next in about " + F.dur(Math.max(60, st.bk.next - Date.now() / 1000))) + ", while Form Studio is open"
                                : "" } }
                    Btn { id: nowBtn; objectName: "backupNow"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        small: true; kind: "primary"; icon: "archive"; text: "Back up now"; busy: !!st.bk && st.bk.running
                        enabled: st.bkSaved && !(st.bk && st.bk.running) && st.dirtyIn("backups") === 0
                        tip: st.dirtyIn("backups") ? "Save your changes first" : ""
                        onClicked: st.backupNow() } } }
            Group { title: "Schedule and folder"; sub: "Each backup is one .zip file with the SHA-256 of every file in it."
                SettingsRows { sheet: st; rows: st.rowsOf("backups", function (r) { return r.key.indexOf("backup.git") !== 0 }) } }
            Group { title: "Git repository"; sub: "Optional: a private repository you created. Pushed with your own Git sign-in; Form Studio never creates one and never stores a password."
                SettingsRows { sheet: st; rows: st.rowsOf("backups", function (r) { return r.key.indexOf("backup.git") === 0 }) } }
            Group { title: "Backups in the folder"; visible: !!st.bk && st.bk.count > 0
                sub: st.bk ? F.plural(st.bk.count, "backup") + " · " + F.bytes(st.bk.bytes) + ". Restore puts back the designs and conversations that are not here; nothing here is overwritten." : ""
                Rectangle { width: parent.width; height: bkList.implicitHeight + 8; radius: 16; color: Theme.glass
                    Column { id: bkList; y: 4; width: parent.width
                        Repeater { model: st.bk ? st.bk.backups.slice(0, 8) : []
                            BkRow { id: bkRow; required property var modelData
                                title: modelData.name; mono: true; line: F.bytes(modelData.bytes) + " · " + F.ago(modelData.mtime)
                                Btn { small: true; kind: "quiet"; icon: "shield_check"; text: "Verify"; onClicked: st.verifyBackup(bkRow.modelData.name) }
                                Btn { small: true; kind: "quiet"; icon: "history"; text: "Restore"; onClicked: st.restoreBackup(bkRow.modelData.name) } } } } } }
            Group { title: "Recently deleted"; sub: "Deleted designs stay here for 30 days. After that, one leaves only when a verified backup holds it."
                Txt { visible: !!st.bk && st.bk.deleted.length === 0; kind: "fine"; tone: 3; text: "Nothing deleted." }
                Rectangle { objectName: "backupDeleted"; visible: !!st.bk && st.bk.deleted.length > 0; width: parent.width; height: delList.implicitHeight + 8; radius: 16; color: Theme.glass
                    Column { id: delList; y: 4; width: parent.width
                        Repeater { model: st.bk ? st.bk.deleted : []
                            BkRow { id: delRow; required property var modelData
                                title: modelData.name
                                line: "Deleted " + F.ago(modelData.deleted_ts) + " · "
                                      + (modelData.expired ? "kept: no backup holds it yet" : F.plural(modelData.days_left, "day") + " left")
                                      + (modelData.backup ? " · in " + modelData.backup : "")
                                lineColor: modelData.expired ? Theme.amber : Theme.ink3
                                Btn { small: true; kind: "quiet"; icon: "rotate_ccw"; text: "Put back"; onClicked: st.undelete(delRow.modelData.entry) } } } } } }
        } }

    // ── Updates ──────────────────────────────────────────────────────────────────────────────────────────────────
    Component { id: updatesPage
        SetupPage { sheet: st } }

    // ── Privacy: usage statistics (opt-in), community tuning, the local log ──────────────────────────────────────
    property var statsPending: null            // GET /stats/pending, while "See what is sent" is open
    property bool statsConfirmDelete: false
    property var statsProblems: null           // GET /stats/problems: Recent problems (form/crash.py)
    property int problemOpen: -1               // the problem whose record is shown
    function loadPending() { Store.get("/stats/pending").then(function (r) { st.statsPending = r }, Store.fail) }
    function loadProblems() { Store.get("/stats/problems").then(function (r) { st.statsProblems = r }, function () {}) }
    readonly property var kindWords: ({ exception: "Unexpected error", kernel_crash: "Kernel stopped", kernel_timeout: "Kernel timed out",
                                        native: "Native crash", qt_fatal: "Interface fatal error", qt_critical: "Interface error", hang: "Interface not answering" })
    Component { id: privacyPage
        Column { spacing: 26
            Component.onCompleted: { Store.statsNoticed(); Store.loadStats(); st.statsPending = null; st.statsConfirmDelete = false; st.problemOpen = -1; st.loadProblems()
                if (Store.statsShowSent) { Store.statsShowSent = false; st.loadPending() } }
            Group { title: "Anonymous daily count"; applies: "Applies at once"
                sub: "Once a day Form Studio says that a copy ran: the day, its version, the operating system, the processor family "
                     + "and whether it started cleanly. No id of any kind, so a count cannot be linked to you or to this computer; "
                     + "the service only adds one to a daily total. It shows how many copies run each version and whether starts fail."
                Rectangle { objectName: "statsCountRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - countT.width - 12; spacing: 3
                        Txt { text: "Send an anonymous daily count"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: { var x = Store.stats
                                if (!x || !x.count) return "Reading…"
                                if (x.killed) return "Off for this run: FORM_NO_TELEMETRY is set"
                                if (!x.count.setting) return "Off. Nothing is sent."
                                var e = x.count.example
                                return "On: " + JSON.stringify({ day: e.day, app_version: e.app_version, os: e.os, arch: e.arch, started_ok: e.started_ok })
                                       + (x.configured ? "" : " · not sent until the statistics service is set up") } } }
                    Toggle { id: countT; objectName: "statsCount"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        checked: !!Store.stats && !!Store.stats.count && Store.stats.count.setting; enabled: !!Store.stats && !Store.stats.killed
                        onToggled: function (on) { Store.statsCount(on) } } } }
            Group { title: "Usage statistics and problem reports"; applies: "Applies at once"
                sub: "A daily summary that helps make Form Studio faster and more reliable: how long each tool takes and how it fails, "
                     + "how designs get to good, which screens and features are used, start and frame times, the class of your "
                     + "hardware, and reports of problems and crashes (where in Form Studio's own code they happened). Counts, "
                     + "ranges and names from fixed lists only. Never your designs, geometry, chat text, prompts, file paths, "
                     + "project or file names. Off unless you turn it on."
                Rectangle { objectName: "statsShareRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - shareT.width - 12; spacing: 3
                        Txt { text: "Share usage statistics"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: { var x = Store.stats
                                if (!x) return "Reading…"
                                if (x.killed) return "Off for this run: FORM_NO_TELEMETRY is set"
                                if (!x.share) return "Off. Nothing is sent."
                                if (!x.configured) return "On. The statistics service is not set up yet, so the summary stays on this computer"
                                return "On since " + x.since + (x.last_sent ? " · last sent " + x.last_sent : " · nothing sent yet") } } }
                    Toggle { id: shareT; objectName: "statsShare"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        checked: !!Store.stats && Store.stats.share; enabled: !!Store.stats && !Store.stats.killed
                        onToggled: function (on) { Store.statsAnswer(on).then(function () { if (st.statsPending) st.loadPending() }) } } }
                Row { spacing: 8
                    Btn { objectName: "statsSeeSent"; small: true; icon: "eye"; text: st.statsPending ? "Hide what is sent" : "See what is sent"
                        onClicked: { if (st.statsPending) st.statsPending = null; else st.loadPending() } }
                    Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Privacy page"; tip: "What is collected and why, retention, deletion, contact"
                        onClicked: Bridge.openLink(Store.stats ? Store.stats.privacy_url : "https://kaizensx.github.io/form-studio/docs/privacy.html") }
                    Btn { objectName: "statsDelete"; small: true; kind: st.statsConfirmDelete ? "danger" : "quiet"; icon: "trash_2"
                        text: st.statsConfirmDelete ? "Delete everything sent from this computer" : "Delete my data"
                        tip: "The statistics service deletes every summary sent with this computer's id, and a new random id is made"
                        onClicked: { if (!st.statsConfirmDelete) { st.statsConfirmDelete = true; return }
                            st.statsConfirmDelete = false; Store.statsDelete().then(function () { if (st.statsPending) st.loadPending() }) } }
                    Btn { visible: st.statsConfirmDelete; small: true; kind: "quiet"; text: "Cancel"; onClicked: st.statsConfirmDelete = false } }
                Column { width: parent.width; spacing: 6; visible: !!st.statsPending
                    Txt { kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.WordWrap
                        text: !st.statsPending ? "" : (st.statsPending.sharing
                            ? (st.statsPending.days.length ? "The next batch, exactly as it is sent" + (st.statsPending.endpoint ? " to " + st.statsPending.endpoint : "") + ":"
                                                           : "Nothing is waiting to be sent; the summary of a day is sent the day after.")
                            : "Nothing is sent while statistics are off. This is what a day would look like, from your last day on this computer:")
                            + "  Install id " + (Store.stats ? Store.stats.install_id + "…" : "") + " is random and renewed by Delete my data." }
                    CodeBlock { objectName: "statsPendingJson"; width: parent.width; lang: "json"; code: st.statsPending ? st.statsPending.json : "" }
                    // nothing waiting yet: today so far, with every field a day carries (it is sent only after the day ends)
                    Txt { kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.WordWrap; visible: !!st.statsPending && !!st.statsPending.example_json
                        text: "Today so far, as one day of the batch: every field it carries. Counts and ranges only; nothing here names a design, a file or you." }
                    CodeBlock { objectName: "statsExampleJson"; width: parent.width; lang: "json"; visible: !!st.statsPending && !!st.statsPending.example_json
                        code: st.statsPending && st.statsPending.example_json ? st.statsPending.example_json : "" } } }
            Group { objectName: "statsProblemsGroup"; title: "Recent problems"
                sub: "Errors, crashes and moments the interface stopped answering in the last 30 days, kept on this computer. With "
                     + "statistics on, each kind is counted per day and its record below is sent once: the kind, where it happened, "
                     + "the error's class and the places in Form Studio's own code. Never the message, your files or values."
                Column { width: parent.width; spacing: 6
                    Rectangle { visible: !!st.statsProblems && st.statsProblems.problems.length === 0; width: parent.width; height: 48; radius: 16; color: Theme.glass
                        Row { x: 18; spacing: 10; anchors.verticalCenter: parent.verticalCenter
                            Icon { name: "circle_check"; size: 15; color: Theme.pass; anchors.verticalCenter: parent.verticalCenter }
                            Txt { objectName: "statsNoProblems"; tone: 2; text: "No problems in the last 30 days."; anchors.verticalCenter: parent.verticalCenter } } }
                    Repeater { model: st.statsProblems ? st.statsProblems.problems.slice(0, 12) : []
                        delegate: Rectangle { required property var modelData; required property int index
                            objectName: "statsProblem" + index
                            width: parent.width; radius: 16; color: pm.containsMouse ? Theme.glass2 : Theme.glass
                            height: pCol.implicitHeight + 24
                            Behavior on color { Tint {} }
                            MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: st.problemOpen = st.problemOpen === index ? -1 : index }
                            Column { id: pCol; x: 18; y: 12; width: parent.width - 36; spacing: 6
                                Item { width: parent.width; height: pT.height
                                    Txt { id: pT; width: parent.width - pN.width - 12; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                        text: (st.kindWords[modelData.kind] || modelData.kind) + " · " + modelData.error }
                                    Txt { id: pN; anchors.right: parent.right; kind: "fine"; tone: 2; mono: true
                                        text: "×" + modelData.n + " · " + modelData.last + (modelData.sent ? " · sent" : "") } }
                                Txt { kind: "fine"; tone: 2; mono: true; width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                    text: modelData.sig + " · " + modelData.where + " · " + (modelData.frames.length ? modelData.frames[0] : "no frame of Form Studio's own") }
                                CodeBlock { visible: st.problemOpen === index; width: parent.width; lang: "json"
                                    code: st.problemOpen === index ? JSON.stringify({ kind: modelData.kind, where: modelData.where, error: modelData.error,
                                                                                     frames: modelData.frames, dropped: modelData.dropped }, null, 1) : "" } } } } }
                Row { spacing: 8
                    Btn { objectName: "statsReport"; small: true; icon: "circle_alert"; text: "Report a problem"
                        tip: "A new GitHub issue with your version, your system and the latest problem's signature; you write the rest"
                        onClicked: Store.reportProblem() } } }
            Group { title: "Community tuning"; applies: "Applies at once"
                sub: "A small pack of what everyone's shared statistics teach (time limits by design size, the build route that works "
                     + "best for a kind of brief, refinements people undo), signed and checked before use. What this computer learned "
                     + "wins once it has enough of its own. Fetching it sends nothing about you."
                Rectangle { objectName: "statsTuningRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - tuneT.width - 12; spacing: 3
                        Txt { text: "Use community tuning"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: { var t = Store.stats ? Store.stats.tuning : null
                                if (!t) return "Reading…"
                                if (!t.on) return "Off. Form Studio uses its built-in defaults and what this computer learned."
                                if (t.in_use) return "Uses community tuning from " + t.date
                                return "No tuning pack yet. Form Studio uses its built-in defaults and what this computer learned." } } }
                    Toggle { id: tuneT; objectName: "statsTuning"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                        checked: !!Store.stats && Store.stats.tuning.on; onToggled: function (on) { Store.statsTuning(on) } } } }
            Group { title: "On this computer"
                sub: "Timings and failures are kept in a log in the project folder for up to 90 days, so Form Studio can size its time "
                     + "limits and choose strategies from your own use. It leaves this computer only as the summary above, and only when shared."
                Rectangle { width: parent.width; height: 62; radius: 16; color: Theme.glass
                    Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - clrLocal.width - 12; spacing: 3
                        Txt { text: "Local log"; font.weight: Theme.wMedium }
                        Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: !Store.stats ? "" : Store.stats.metrics_off ? "Off for this run: FORM_NO_METRICS is set"
                                : F.plural(Store.stats.local_days, "day") + " kept in .metrics in the project folder" } }
                    Btn { id: clrLocal; objectName: "statsForgetLocal"; anchors.right: parent.right; anchors.rightMargin: 18
                        anchors.verticalCenter: parent.verticalCenter; small: true; icon: "trash_2"; text: "Clear"
                        onClicked: Store.statsForgetLocal() } } }
        } }

    // ── Advanced ─────────────────────────────────────────────────────────────────────────────────────────────────
    Component { id: advancedPage
        Column { spacing: 26
            Group { title: "Limits and fallbacks"
                SettingsRows { sheet: st; rows: st.rowsOf("advanced") } }
            Group { title: "The file"; sub: "Everything here is kept in one text file. Form Studio rewrites only the keys you change and keeps a backup."
                Rectangle { width: parent.width; height: 48; radius: 16; color: Theme.glass
                    Txt { x: 18; anchors.verticalCenter: parent.verticalCenter; mono: true; kind: "fine"; tone: 2; width: parent.width - 36 - cpPath.width - 8
                        elide: Text.ElideMiddle; wrapMode: Text.NoWrap; text: st.cfg ? st.cfg.path_short + (st.cfg.exists ? "" : "   (not written yet)") : "" }
                    Btn { id: cpPath; small: true; kind: "quiet"; icon: "copy"; text: "Copy path"; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                        onClicked: { Bridge.copy(st.cfg.path); Store.toast("Copied the path") } } } }
        } }
}
