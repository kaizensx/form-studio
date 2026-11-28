import QtQuick
import FormNative
import "F.js" as F

// Service preflight (form/sheet/preflight.py): the design's flat pattern or profile against a cut service's dated
// limits for the material and thickness picked here. Each row is ✅ ❌ ❓ with the page it comes from and the date it
// was read. "Fetch the current published specs" first shows the pages it would read; only a second click requests
// them. Nothing is uploaded and nothing is ordered.
Column {
    id: sp
    objectName: "servicePreflightSheet"
    property string title: "Service preflight"
    property string note: "A cut service's published limits, checked before you send the file. Nothing is uploaded or ordered."
    property int sheetWidth: Theme.sheetM
    property var services: []
    property string service: ""
    property string material: ""
    property real thickness: 0
    property var result: null
    property var plan: null
    property var fetched: null
    property bool useFetched: false
    property bool busy: false
    property bool fetching: false
    property string err: ""
    spacing: 12

    readonly property var svc: { for (var i = 0; i < services.length; i++) if (services[i].id === service) return services[i]; return null }
    readonly property var mat: { if (!svc) return null; for (var i = 0; i < svc.materials.length; i++) if (svc.materials[i].id === material) return svc.materials[i]; return null }

    Component.onCompleted: Store.pget("/service/specs").then(function (r) {
        sp.services = r.services
        sp.plan = r
        if (r.services.length) { sp.service = r.services[0].id; sp.material = r.services[0].materials[0].id }
    }, function (e) { sp.err = e.message || String(e) })

    function run() {
        if (!material || busy) return
        busy = true
        Store.pget("/service?service=" + service + "&material=" + material + (thickness ? "&thickness=" + thickness : "")
                   + (useFetched ? "&fetched=1" : ""))
            .then(function (r) { sp.busy = false; sp.result = r; sp.err = "" }, function (e) { sp.busy = false; sp.result = null; sp.err = e.message || String(e) })
    }
    function accept() { run() }
    function fetchNow() {
        fetching = true
        Store.ppost("/service_specs", { service: service, confirm: true })
            .then(function (r) { sp.fetching = false; sp.fetched = r; if (r.kept) sp.useFetched = true },
                  function (e) { sp.fetching = false; sp.err = e.message || String(e) })
    }
    function fmtv(v, u) {
        if (v === null || v === undefined) return ""
        var n = function (x) { return Math.abs(x - Math.round(x)) < 1e-9 ? String(Math.round(x)) : F.fmt(x, 3) }
        if (typeof v === "object" && v.length !== undefined)     // a list from the engine (not always a JS Array)
            return Array.prototype.slice.call(v).map(function (x) { return F.fmt(x, 1) }).join(" × ") + (u ? " " + u : "")
        return (typeof v === "number" ? n(v) : String(v)) + (u ? " " + u : "")
    }

    property Component footer: Row { spacing: 8
        Btn { kind: "quiet"; text: "Close"; onClicked: Store.openSheet(null) }
        Btn { objectName: "preflightRun"; kind: "primary"; icon: "check"; text: "Check against the limits"; busy: sp.busy
            busyText: "Unfolding and checking…"; enabled: !!sp.material; onClicked: sp.run() } }

    Txt { kind: "cap"; text: "Cut service" }
    Seg { objectName: "preflightService"; model: sp.services.map(function (s) { return { value: s.id, text: s.label } })
        value: sp.service; onPicked: function (v) { sp.service = v; sp.result = null } }
    Txt { kind: "cap"; text: "Material" }
    Seg { objectName: "preflightMaterial"; model: sp.svc ? sp.svc.materials.map(function (m) { return { value: m.id, text: m.label.split(" (")[0] } }) : []
        value: sp.material; onPicked: function (v) { sp.material = v; sp.thickness = 0; sp.result = null } }
    Txt { kind: "cap"; text: "Thickness (mm) · the design's own when none is picked" }
    Flow { width: parent.width; spacing: 6
        Btn { small: true; kind: sp.thickness === 0 ? "primary" : "quiet"; text: "The design's"; onClicked: sp.thickness = 0 }
        Repeater { model: sp.mat ? sp.mat.thicknesses_mm : []
            Btn { required property var modelData; small: true; kind: sp.thickness === modelData ? "primary" : "quiet"
                text: F.fmt(modelData, 3); onClicked: sp.thickness = modelData } } }

    Rectangle { width: parent.width; height: 1; color: Theme.rule }
    Column { width: parent.width; spacing: 6
        Row { spacing: 8
            Btn { objectName: "preflightFetchPlan"; small: true; kind: "quiet"; icon: "download"; text: "Fetch the current published specs…"
                visible: !sp.planShown; onClicked: sp.planShown = true }
            Toggle { visible: !!sp.fetched && sp.fetched.kept; checked: sp.useFetched; onToggled: sp.useFetched = !sp.useFetched }
            Txt { visible: !!sp.fetched && sp.fetched.kept; kind: "fine"; text: "Use the fetched tables" } }
        Column { width: parent.width; spacing: 4; visible: sp.planShown
            Txt { width: parent.width; kind: "fine"; wrapMode: Text.Wrap; text: sp.plan ? sp.plan.sends : "" }
            Repeater { model: sp.plan ? sp.plan.urls : []
                Txt { required property var modelData; width: sp.width; kind: "fine"; mono: true; tone: 2; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; text: modelData } }
            Btn { objectName: "preflightFetch"; small: true; kind: "primary"; text: "Read these pages now"; busy: sp.fetching; busyText: "Reading…"
                onClicked: sp.fetchNow() } }
        Txt { visible: !!sp.fetched; width: parent.width; kind: "fine"; wrapMode: Text.Wrap
            text: !sp.fetched ? "" : sp.fetched.kept ? "Read " + sp.fetched.read + ": " + sp.fetched.rows.cut_size + " size rows, " + sp.fetched.rows.bend
                + " bending rows; " + sp.fetched.changes.length + " differ from the shipped table." + (sp.fetched.errors.length ? " " + sp.fetched.errors.length + " page(s) failed." : "")
                : (sp.fetched.note || "Nothing was kept.") } }
    Column { width: parent.width; spacing: 4; visible: !!sp.result
        Row { spacing: 8
            Tag { text: sp.result ? sp.result.verdict : ""; kind: sp.result && sp.result.verdict === "pass" ? "PASS" : sp.result && sp.result.verdict === "fail" ? "FAIL" : "WARN" }
            Txt { kind: "fine"; tone: 2; text: sp.result ? "table " + sp.result.table + ", read " + sp.result.table_read + (sp.result.stale ? " (over 90 days ago)" : "") : "" } }
        Repeater { model: sp.result ? sp.result.rows : []
            Column { required property var modelData; required property int index; objectName: "preflightRow-" + index
                width: sp.width; spacing: 1
                Row { spacing: 8; width: parent.width
                    Txt { text: modelData.mark || ""; width: 20 }
                    Txt { width: parent.width - 220; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: modelData.title }
                    Txt { width: 190; kind: "fine"; mono: true; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; wrapMode: Text.NoWrap
                        text: sp.fmtv(modelData.value, modelData.unit) + (modelData.limit !== null && modelData.limit !== undefined && typeof modelData.limit !== "object" ? "  limit " + sp.fmtv(modelData.limit, "") : "") } }
                Txt { x: 28; width: parent.width - 28; kind: "fine"; tone: 3; wrapMode: Text.Wrap; visible: text !== ""
                    text: [modelData.note || modelData.reason || "", modelData.source || ""].filter(function (s) { return s }).join(" · ") } } } }

    property bool planShown: false
    Txt { kind: "fine"; width: parent.width; color: Theme.amber; visible: sp.err !== ""; text: sp.err; wrapMode: Text.Wrap }
}
