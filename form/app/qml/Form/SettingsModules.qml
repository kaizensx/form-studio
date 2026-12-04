import QtQuick
import FormNative

// Settings › Modules: everything Form Studio can install that is not an agent, in one place.
//
//   the status strip     what needs the person (a failed install, a needed module, an update), each with its button;
//                        the rail's badge is the same count (Store.moduleIssues)
//   What you need        the setup plan and "Set up everything I need" when something is missing; the health check
//                        (SetupPlan.qml)
//   the filter           All · Installed · Updates · Needs attention, and a name filter
//   Modules              each adds one thing to Form Studio (form/modules/registry.py), by its neutral name
//   Mesh generators      words or a picture to a mesh, with the person's key on the row (GeneratorRow)
//   Apps on this computer  Blender, OpenSCAD, FreeCAD: where each is, which copy runs, whether Form Studio uses it
//   Slicers              only with 3D printing on
// Every row is a ModuleRow (StateRow): its state as a Tag, the one action, the rest behind the chevron. Agents and
// Form Studio's tools in other apps are on Agents, never here.
Column {
    id: pg
    objectName: "modulesPanel"
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    property string showing: "all"              // all | installed | updates | attention
    property string filter: ""
    readonly property var rows: Store.software ? Store.software.software.filter(function (r) {
        return !r.absent && r.id !== "data" && r.group !== "ai" && r.group !== "agents" && r.id.indexOf(".signin") < 0 }) : []
    readonly property var byId: { var o = ({}); pg.rows.forEach(function (r) { o[r.id] = r }); return o }
    readonly property var issueIds: Store.moduleIssues.map(function (i) { return i.id })
    function failedNow(id) { var s = Store.installStep(id); return !!s && s.state === "failed" && !Store.installing }
    function passes(r) {
        var st = r.state
        if (pg.showing === "installed" && ["installed", "in_app", "own", "update", "attention"].indexOf(st) < 0) return false
        if (pg.showing === "updates" && st !== "update") return false
        if (pg.showing === "attention" && !(st === "update" || st === "attention" || pg.failedNow(r.id) || pg.issueIds.indexOf(r.id) >= 0)) return false
        var q = pg.filter.trim().toLowerCase()
        if (!q) return true
        var m = r.module
        return ((m ? m.label + " " + m.purpose : "") + " " + r.label + " " + r.why).toLowerCase().indexOf(q) >= 0 }
    function genPasses(g) {
        var on = !!g.enabled
        if (pg.showing === "installed" && !on) return false
        if (pg.showing === "updates") return false
        if (pg.showing === "attention" && !(on && !g.ready)) return false
        var q = pg.filter.trim().toLowerCase()
        return !q || (g.title + " mesh generator " + g.kind).toLowerCase().indexOf(q) >= 0 }
    // the sections: one list of ids each, made once per id (a new read of the software list updates rows in place)
    // (a string changes only when it differs: the Repeaters below are given a new list only when the set of rows does)
    function sigOf(pick) { return pg.rows.filter(function (r) { return pick(r) && pg.passes(r) }).map(function (r) { return r.id }).join("|") }
    readonly property string modSig: sigOf(function (r) { return !!r.module && r.module.group === "modules" })
    readonly property string appSig: sigOf(function (r) { return !r.module && r.group === "cad" })
    readonly property string slicerSig: Store.printOn ? sigOf(function (r) { return r.group === "slicer" }) : ""
    readonly property var modIds: modSig === "" ? [] : modSig.split("|")
    readonly property var appIds: appSig === "" ? [] : appSig.split("|")
    readonly property var slicerIds: slicerSig === "" ? [] : slicerSig.split("|")
    readonly property var blank: ({ id: "", label: "", why: "", state: "", reason: "", installed_by: "", use: null, module: null, program: null, methods: [] })
    readonly property var gens: sheet ? sheet.generators.filter(pg.genPasses) : []
    readonly property string genSig: gens.map(function (g) { return g.id }).join("|")
    readonly property var genBlank: ({ id: "", title: "", kind: "", implemented: false, enabled: false, ready: false, why: "", hosts: [], licence: "", licence_url: "", requirements: "", secret: "" })
    readonly property var genIds: genSig === "" ? [] : genSig.split("|")
    readonly property var genById: { var o = ({}); if (sheet) sheet.generators.forEach(function (g) { o[g.id] = g }); return o }
    readonly property bool none: modIds.length + appIds.length + slicerIds.length + gens.length === 0
    function runIssue(i) {
        if (i.act === "install") { Store.installRow(i.id, null); pg.sheet.jump("software", i.anchor); return null }
        pg.sheet.jump("software", i.anchor)
        return null }

    StatusStrip { items: Store.moduleIssues.map(function (i) { return Object.assign({ run: function () { return pg.runIssue(i) }, needsFree: i.act === "install" }, i) }) }
    SetupPlan { sheet: pg.sheet; width: parent.width }

    // ── the filter ──
    Item { width: parent.width; height: 32
        Seg { id: showSeg; objectName: "modulesShow"; anchors.verticalCenter: parent.verticalCenter; value: pg.showing
            model: [{ value: "all", text: "All" }, { value: "installed", text: "Installed" }, { value: "updates", text: "Updates" }, { value: "attention", text: "Needs attention" }]
            onPicked: function (v) { pg.showing = v } }
        Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            Field { objectName: "modulesFilter"; width: 200; placeholder: "Filter by name"; onEdited: function (t) { pg.filter = t } }
            Btn { objectName: "modulesCheck"; readonly property string settingsAnchor: "act:check-modules"; small: true; kind: "quiet"; icon: "refresh_cw"
                text: "Check again"; busy: Store.softwareChecking; enabled: !Store.installing; anchors.verticalCenter: parent.verticalCenter
                tip: "Looks again at what is installed on this computer"; onClicked: { Store.checkSoftware(); Store.checkSetup(); pg.sheet.loadGenerators() } } } }
    Txt { visible: !Store.software; tone: 2; text: "Looking at what is installed…" }
    Txt { objectName: "modulesNone"; visible: !!Store.software && pg.none; tone: 2; width: parent.width
        text: pg.showing === "updates" ? "No update is waiting. Updates & network says when a newer set of modules is allowed."
            : pg.showing === "attention" ? "Nothing needs attention." : "Nothing matches “" + pg.filter.trim() + "”." }

    SettingsGroup { title: "Modules"; anchor: "group:modules"; visible: pg.modIds.length > 0
        sub: "Each adds one thing to Form Studio. Every file is pinned and checked before it is used; nothing is installed until you choose Install."
        Plate { Repeater { model: pg.modIds
            ModuleRow { required property string modelData; required property int index
                r: pg.byId[modelData] || pg.blank; sheet: pg.sheet; first: index === 0 } } } }
    SettingsGroup { title: "Mesh generators"; anchor: "group:generators"; visible: pg.gens.length > 0
        sub: "Words or a picture to a mesh, rebuilt as CAD. Each is off until you turn it on; a hosted one runs on your own key. Turning one on sends nothing."
        Plate { Repeater { model: pg.genIds
            GeneratorRow { required property string modelData; required property int index
                g: pg.genById[modelData] || pg.genBlank; k: g.secret ? pg.sheet.keyFor(g.secret) : null; first: index === 0
                onChanged: { pg.sheet.loadGenerators(); pg.sheet.loadKeys() } } } } }
    SettingsGroup { title: "Apps on this computer"; anchor: "group:apps"; visible: pg.appIds.length > 0
        sub: "Programs Form Studio runs in the background or hands a design to. Form Studio can install the version it was tested with, or use yours."
        Plate { Repeater { model: pg.appIds
            ModuleRow { required property string modelData; required property int index
                r: pg.byId[modelData] || pg.blank; sheet: pg.sheet; first: index === 0 } } } }
    SettingsGroup { title: "Slicers"; anchor: "group:slicers"; visible: pg.slicerIds.length > 0
        sub: "For 3D printing. One slicer is enough: the one for your printer. Settings › Printing chooses which one slices."
        Plate { Repeater { model: pg.slicerIds
            ModuleRow { required property string modelData; required property int index
                r: pg.byId[modelData] || pg.blank; sheet: pg.sheet; first: index === 0 } } } }

    // ── at the foot: everything Form Studio installed, in one go (GET/POST /api/install/remove-all) ──
    property var removal: null               // what it would take, read when the question opens
    property bool removeAsk: false
    function askRemoveAll() { pg.removeAsk = true; pg.removal = null
        return Store.get("/install/remove-all").then(function (r) { pg.removal = r }, Store.fail) }
    function sizeText(n) { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " kB" : "nothing" }
    SettingsGroup { title: "Remove everything Form Studio installed"; anchor: "act:remove-all"; visible: pg.showing === "all" && pg.filter.trim() === ""
        sub: "Every module, data set and program copy Form Studio downloaded, and its entry in the apps it was added to. Your designs, settings and the programs you installed yourself stay."
        Plate { objectName: "removeAllPlate"
            Line { title: pg.removeAsk && pg.removal ? (pg.removal.items.length ? "Removes " + pg.removal.items.length + (pg.removal.items.length === 1 ? " item" : " items") + ", " + pg.sizeText(pg.removal.bytes) : "Nothing to remove")
                                                     : "Free the space Form Studio's modules take"
                line: pg.removeAsk && pg.removal ? (pg.removal.items.length ? pg.removal.items.map(function (i) { return i.label + " (" + pg.sizeText(i.bytes) + ")" }).join(", ") + "."
                                                                            : "Form Studio has installed nothing here that it can remove.")
                                                   + (pg.removal.apps.length ? " Takes Form Studio's tools out of " + pg.removal.apps.join(", ") + "." : "")
                    : pg.removeAsk ? "Working out what Form Studio installed…" : "Each module can be installed again later, one by one or with Set up everything I need."
                Btn { objectName: "removeAll"; visible: !pg.removeAsk; small: true; kind: "quiet"; icon: "trash_2"; text: "Remove everything…"; enabled: !Store.installing
                    onClicked: run(function () { return pg.askRemoveAll() }) }
                Btn { objectName: "removeAllAccept"; visible: pg.removeAsk && !!pg.removal && (pg.removal.items.length > 0 || pg.removal.apps.length > 0); small: true; kind: "danger"; icon: "trash_2"
                    text: "Remove everything"; enabled: !Store.installing
                    onClicked: { pg.removeAsk = false; Store.startInstallJob("removeall", Store.post("/install/remove-all", {}), false, function () { Store.checkSoftware() }) } }
                Btn { visible: pg.removeAsk; small: true; kind: "quiet"; text: "Cancel"; onClicked: pg.removeAsk = false } }
            Txt { visible: pg.removeAsk && !!pg.removal; x: 18; width: parent.width - 36; bottomPadding: 12; kind: "fine"; tone: 2
                text: pg.removal ? "Kept: " + pg.removal.kept : "" } }
        InstallLog { width: parent.width; place: "removeall" } }
}
