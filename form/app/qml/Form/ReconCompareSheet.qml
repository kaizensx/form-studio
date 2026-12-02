import QtQuick
import FormNative
import "F.js" as F

// Competing reconstructions of an imported mesh, side by side (wave R; form/recon/compare.py): each route the
// reconstruction can run, run for real on the mesh, with its deviation map coloured against the same tolerance and the
// numbers it measured. Opened from Brief › Reference parts › Compare routes. Props: { file }. "Use this route" makes
// the design by that route (Store.makeEditable with its layer and tolerance). Nothing here is estimated.
Column {
    id: rc
    objectName: "reconCompareSheet"
    readonly property var props: Store.sheet && Store.sheet.props ? Store.sheet.props : ({})
    readonly property string file: props.file || ""
    property string title: "Compare reconstructions"
    property string note: file + (res ? " · " + F.fmt(res.tolerance_mm, 3) + " mm asked · " + F.fmt(res.seconds, 0) + " s in all" : "")
    property int sheetWidth: Theme.sheetXxl
    spacing: 14
    property var res: null
    property bool busy: false
    property string error: ""
    readonly property var layerOf: ({ exact: 0, surfaces: 1, features: 2, loose: 2 })
    function run(force) {
        busy = true; error = ""
        Store.ppost("/reconstruct_compare", { file: rc.file, tolerance: 0.02, budget_s: 90, force: !!force }).then(function (r) {
            rc.res = r; rc.busy = false }, function (e) { rc.busy = false; rc.error = e && e.message ? e.message : String(e) })
    }
    Component.onCompleted: if (file) run(false)

    Row { visible: rc.busy; spacing: 10
        Spinner { anchors.verticalCenter: parent.verticalCenter }
        Txt { tone: 2; anchors.verticalCenter: parent.verticalCenter
              text: "Running four routes on the mesh, each measured against it. This takes a few minutes." } }
    Note { visible: rc.error !== ""; kind: "signal"; title: "The comparison did not finish"; text: rc.error; width: parent.width }
    Txt { kind: "fine"; tone: 2; width: parent.width; visible: !!rc.res
          text: rc.res ? "Best by the rule: " + rc.res.rule + ". The maps are coloured against " + F.fmt(rc.res.tolerance_mm, 3)
                         + " mm: clay under half of it, amber within it, red over it." : "" }
    Row { id: cards; spacing: 12; visible: !!rc.res
        Repeater { model: rc.res ? rc.res.candidates : []
            Rectangle { id: card; required property var modelData
                objectName: "reconCandidate_" + modelData.id
                width: Math.floor((rc.width - 36) / 4); height: col.implicitHeight + 24; radius: 16
                color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.035 : 0.03)
                border.width: 1; border.color: modelData.best ? Theme.alpha(Theme.datum, 0.6) : Theme.rule
                Column { id: col; x: 12; y: 12; width: parent.width - 24; spacing: 8
                    Rectangle { width: parent.width; height: width * 0.75; radius: 10; color: "#f4f1ea"; clip: true
                        Image { anchors.fill: parent; fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; mipmap: true
                                source: card.modelData.image ? Bridge.fileUrl(card.modelData.image) : "" }
                        Txt { anchors.centerIn: parent; visible: !card.modelData.image; tone: 3; text: card.modelData.error ? "no solid" : "no map" } }
                    Row { spacing: 8
                        Txt { text: card.modelData.label; font.weight: Theme.wSemi }
                        Tag { visible: !!card.modelData.best; text: "best"; kind: "PASS"; anchors.verticalCenter: parent.verticalCenter } }
                    Txt { kind: "fine"; tone: 3; width: parent.width; text: card.modelData.what }
                    Column { width: parent.width; visible: !!card.modelData.ok
                        KV { first: true; k: "From the mesh"; value: card.modelData.ok ? F.fmt(card.modelData.hausdorff_mm, 4) + " mm" : ""
                             Tag { text: "computed"; anchors.verticalCenter: parent.verticalCenter } }
                        KV { k: "Within " + (rc.res ? F.fmt(rc.res.tolerance_mm, 3) : "") + " mm"; value: card.modelData.within_tolerance ? "yes" : "no" }
                        KV { k: "Driven by Params"; value: F.fmt(card.modelData.driven_by_params_pct || 0, 0) + " %" }
                        KV { k: "Analytic faces"; value: F.fmt(card.modelData.parametric_area_pct || 0, 0) + " %" }
                        KV { k: "Frozen facets"; value: F.fmt(card.modelData.frozen_area_pct || 0, 0) + " %" }
                        KV { k: "Over the tolerance"; value: card.modelData.deviation ? F.fmt(card.modelData.deviation.over_tolerance_pct, 2) + " % of it" : "not measured" }
                        KV { k: "Layer reached"; value: String(card.modelData.layer) }
                        KV { k: "Time"; value: F.fmt(card.modelData.seconds, 0) + " s" } }
                    Txt { kind: "fine"; tone: 2; width: parent.width; visible: !!card.modelData.note || !!card.modelData.error
                          text: card.modelData.note || card.modelData.error || "" }
                    Btn { objectName: "reconUse_" + card.modelData.id; small: true; kind: card.modelData.best ? "primary" : "quiet"
                          visible: !!card.modelData.ok; text: "Use this route"
                          onClicked: { Store.openSheet(null); Store.makeEditable(rc.file, { layer: rc.layerOf[card.modelData.id], tolerance: card.modelData.tolerance_mm }) } } } } } }
    property Component footer: Component { Row { spacing: 8
        Btn { text: "Run again"; icon: "refresh_cw"; enabled: !rc.busy; onClicked: rc.run(true) }
        Btn { text: "Close"; onClicked: Store.openSheet(null) } } }
}
