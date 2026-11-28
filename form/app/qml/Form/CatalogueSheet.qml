import QtQuick
import FormNative
import "F.js" as F

// The parts catalogue (form/catalogue.py): every standard and maker part in one list, by category. Pick one to see
// it standing over its mating cut, its dimensions with the document each was read from and the date, and the
// parts-list row it makes. Placing is the same one action as Standard parts: snap to the point picked in Annotate,
// cut the holes or pocket, record the part, check its fit.
Column {
    id: cs
    objectName: "catalogueSheet"
    property string title: "Catalogue parts"
    property string note: at ? "Place at " + at.map(function (x) { return F.fmt(x, 1) }).join(", ") + " mm (snaps to the hole or face)"
                             : "Every number names its datasheet or standard. To place a part, pick a hole or a face in Annotate first."
    property int sheetWidth: Theme.sheetL
    property int sheetHeight: 560
    readonly property var item: Store.sheet && Store.sheet.props ? Store.sheet.props.item : null
    readonly property var at: item && item.on ? item.on : null
    readonly property var normal: item && item.normal ? item.normal : null
    property var results: []
    property var cats: []
    property string cat: ""
    property var picked: null
    property var detail: null
    property bool busy: false
    property string err: ""
    spacing: 12

    function load() {
        Store.pget("/catalogue?q=" + encodeURIComponent(query.text) + "&category=" + encodeURIComponent(cs.cat))
            .then(function (r) { cs.results = r.results; cs.cats = r.categories; cs.err = "" },
                  function (e) { cs.results = []; cs.err = e.message || String(e) })
    }
    property int _ask: 0                  // the newest pick: an older answer arriving late is dropped
    function pick(m) {
        cs.picked = m
        cs.detail = null
        var n = ++cs._ask
        Store.pget("/catalogue/item?spec=" + encodeURIComponent(JSON.stringify(m.spec)))
            .then(function (r) { if (n === cs._ask) cs.detail = r }, function (e) { cs.err = e.message || String(e) })
    }
    function previewUrl(m) {
        return m ? Bridge.baseUrl + "/api/projects/" + Store.pid + "/catalogue/preview.png?spec=" + encodeURIComponent(JSON.stringify(m.spec)) : ""
    }
    function dimRows(d) {
        if (!d || !d.dims) return []
        var out = []
        for (var k in d.dims) { var v = d.dims[k]; if (v.unit !== "" || v.value) out.push({ name: k, v: v }) }
        return out
    }
    Component.onCompleted: load()
    Timer { id: typing; interval: 220; onTriggered: cs.load() }

    function accept() {
        if (!picked || !at || busy) return
        busy = true
        Store.ppost("/part_place", { spec: picked.spec, at: at, normal: normal, expect_head: Store.project ? Store.project.head : null })
            .then(function (r) {
                cs.busy = false
                var f = r.fit && r.fit.rows.length ? r.fit.rows[0] : null
                Store.toast("Placed as " + F.pad(r.head), r.designation + (f ? " · fit " + f.status : ""))
                if (r.job) Store.track(r.job)
                Store.refresh(true)
                Store.openSheet(null)
            }, function (e) { cs.busy = false; Store.fail(e) })
    }

    property Component footer: Row { spacing: 8
        Btn { kind: "quiet"; text: "Close"; onClicked: Store.openSheet(null) }
        Btn { objectName: "cataloguePlace"; kind: "primary"; icon: "wrench"; text: "Place on the picked point"; busy: cs.busy
            busyText: "Cutting and checking…"; enabled: !!cs.picked && !!cs.at; onClicked: cs.accept() } }

    Field { id: query; objectName: "catalogueSearch"; width: parent.width
        placeholder: "NEMA 17, MGN12H, Raspberry Pi 5, 688, SG90, 4010 fan, HNTT8…"
        onEdited: typing.restart(); onAccepted: cs.load() }

    Flow { width: parent.width; spacing: 6
        Btn { small: true; kind: cs.cat === "" ? "primary" : "quiet"; text: "All"; onClicked: { cs.cat = ""; cs.load() } }
        Repeater { model: cs.cats
            Btn { required property var modelData; objectName: "catalogueCat-" + modelData.id; small: true
                kind: cs.cat === modelData.id ? "primary" : "quiet"; text: modelData.label + " " + modelData.count
                onClicked: { cs.cat = modelData.id; cs.load() } } } }

    Row { width: parent.width; spacing: 16; height: cs.sheetHeight - 110
        ListView { id: list; objectName: "catalogueList"; width: Math.round(parent.width * 0.42); height: parent.height; clip: true
            model: cs.results; spacing: 2
            delegate: Rectangle { required property var modelData; required property int index
                objectName: "catalogueItem-" + index
                width: list.width; height: rc.implicitHeight + 12; radius: 10
                color: cs.picked && cs.picked.designation === modelData.designation ? Theme.alpha(Theme.datum, 0.16) : (ma.containsMouse ? Theme.glass : "transparent")
                Column { id: rc; x: 10; y: 6; width: parent.width - 20; spacing: 2
                    Txt { width: parent.width; text: modelData.designation; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                    Txt { width: parent.width; kind: "fine"; tone: 2; elide: Text.ElideRight; wrapMode: Text.NoWrap
                        text: modelData.category_label + " · " + (modelData.sources.length ? (modelData.sources[0].publisher || modelData.sources[0].title) : modelData.standard) } }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: cs.pick(modelData) } } }

        Flickable { width: parent.width - list.width - 16; height: parent.height; clip: true
            contentHeight: dc.implicitHeight; boundsBehavior: Flickable.StopAtBounds
            Column { id: dc; width: parent.width; spacing: 10
                Txt { visible: !cs.picked; width: parent.width; kind: "fine"; tone: 2; text: "Pick a part to see it over its mating cut." }
                Rectangle { visible: !!cs.picked; width: parent.width; height: Math.round(width * 0.62); radius: 12; color: Theme.plate2; clip: true
                    Image { objectName: "cataloguePreview"; anchors.fill: parent; anchors.margins: 2; fillMode: Image.PreserveAspectFit
                        asynchronous: true; mipmap: true; source: cs.previewUrl(cs.picked) } }
                Txt { visible: !!cs.picked; width: parent.width; kind: "h3"; wrapMode: Text.Wrap; text: cs.picked ? cs.picked.designation : "" }
                Flow { visible: !!cs.detail; width: parent.width; spacing: 6
                    Tag { text: "specified " + (cs.detail ? cs.detail.evidence.specified : 0); kind: "specified" }
                    Tag { visible: !!cs.detail && cs.detail.evidence.assumed > 0; text: "assumed " + (cs.detail ? cs.detail.evidence.assumed : 0); kind: "assumed" }
                    Tag { visible: !!cs.detail && cs.detail.evidence.computed > 0; text: "computed " + (cs.detail ? cs.detail.evidence.computed : 0); kind: "computed" } }
                Repeater { model: cs.dimRows(cs.detail)
                    Row { required property var modelData; width: dc.width; spacing: 8
                        Tag { text: modelData.v.provenance; kind: modelData.v.provenance }
                        Txt { width: 150; kind: "fine"; mono: true; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: modelData.name.replace(/_/g, " ") + (modelData.v.unit !== "" ? "  " + F.fmt(modelData.v.value, 2) + " " + modelData.v.unit : "") }
                        Txt { width: dc.width - 240; kind: "fine"; tone: 3; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: modelData.v.provenance === "specified" ? modelData.v.source.split(": ").slice(-1)[0] : modelData.v.source } } }
                Txt { visible: !!cs.detail; kind: "cap"; text: "Documents" }
                Repeater { model: cs.detail ? cs.detail.sources : []
                    Txt { required property var modelData; width: dc.width; kind: "fine"; tone: 2; wrapMode: Text.Wrap
                        text: (modelData.title || "") + (modelData.publisher ? ", " + modelData.publisher : "") + (modelData.published ? " (" + modelData.published + ")" : "") + (modelData.read ? " · read " + modelData.read : "") + (modelData.url ? "\n" + modelData.url : "") } }
                Txt { visible: !!cs.detail; kind: "cap"; text: "Parts-list row" }
                Txt { visible: !!cs.detail; width: dc.width; kind: "fine"; wrapMode: Text.Wrap
                    text: cs.detail ? cs.detail.bom_row.designation + " · " + cs.detail.bom_row.source + " · no price; supplier numbers only from you or a page you link" : "" } } } }
    Txt { kind: "fine"; width: parent.width; color: Theme.amber; visible: cs.err !== ""; text: cs.err }
}
