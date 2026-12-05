import QtQuick
import "F.js" as F

// The property card of one body or part (pick-edit): what a click on the stage or a Bodies row in the tree selects.
// Its name, volume and box (from the engine's view: bodies[], computed on the B-rep), the features that made its faces
// (each opens that feature), the features that only moved it, whether it is drawn, and its own colour and material.
Column {
    id: bc
    objectName: "bodyCard"
    readonly property var ids: Store.parts
    readonly property var b: ids.length === 1 ? Store.bodyById(ids[0]) : null
    width: parent ? parent.width : 0
    visible: ids.length > 0
    function label(fid) { var f = Store.featureById(fid); return f ? f.label : fid }
    Item { width: parent.width; height: 34
        Btn { kind: "quiet"; small: true; icon: "x"; text: "Close"; tip: "Back to the design's general values"; x: -8; anchors.verticalCenter: parent.verticalCenter; onClicked: Store.pickParts([]) } }
    Row { spacing: 8
        Txt { objectName: "bodyTitle"; kind: "h2"; text: bc.b ? bc.b.label : F.plural(bc.ids.length, "part") }
        Tag { text: bc.ids.length > 1 ? "selected" : (Store.bodies.length > 1 ? "part" : "body"); anchors.verticalCenter: parent.verticalCenter } }
    Txt { visible: !!bc.b; tone: 2; width: parent.width; topPadding: 4
        text: bc.b && bc.b.volume_mm3 !== null ? F.fmt(bc.b.volume_mm3 / 1000, 2) + " cm³ · " + (bc.b.bbox ? [0, 1, 2].map(function (i) { return F.fmt(bc.b.bbox[1][i] - bc.b.bbox[0][i], 1) }).join(" × ") + " mm" : "") : "" }
    Sec { title: "Made by"; visible: !!bc.b && bc.b.features.length > 0; note: bc.b ? String(bc.b.features.length) : ""
        Flow { width: parent.width; spacing: Theme.s1
            Repeater { model: bc.b ? bc.b.features : []
                Btn { required property var modelData; objectName: "bodyFeature-" + modelData; small: true; kind: "quiet"; icon: "box"; text: bc.label(modelData)
                    tip: "Open " + bc.label(modelData) + ": the faces it made on this part"; onClicked: Store.select(modelData) } } }
        Txt { visible: !!bc.b && bc.b.moved_by.length > 0; width: parent.width; kind: "fine"; tone: 2
            text: bc.b && bc.b.moved_by.length ? "Moved by " + bc.b.moved_by.map(bc.label).join(", ") + ", which only places it: its faces stay the features' that made them." : "" } }
    Sec { title: "Shown"
        Row { spacing: 10
            Toggle { objectName: "bodyShown"; checked: bc.ids.every(function (x) { return Store.hiddenParts.indexOf(x) < 0 })
                onToggled: function (c) { for (var i = 0; i < bc.ids.length; i++) if ((Store.hiddenParts.indexOf(bc.ids[i]) < 0) === !c) Store.togglePart(bc.ids[i]) } }
            Txt { anchors.verticalCenter: parent.verticalCenter; tone: 2; text: "Drawn on the stage (exports and checks always include it)" } }
        Row { spacing: 10
            Toggle { objectName: "bodySeeThrough"; checked: bc.ids.length > 0 && bc.ids.every(function (x) { return Store.seeThroughParts.indexOf(x) >= 0 })
                onToggled: function (c) { for (var i = 0; i < bc.ids.length; i++) if ((Store.seeThroughParts.indexOf(bc.ids[i]) >= 0) !== c) Store.toggleSeeThrough(bc.ids[i]) } }
            Txt { anchors.verticalCenter: parent.verticalCenter; tone: 2; text: "See through: a veil with its edges, so what is behind or inside shows" } } }
    Appearance { only: bc.ids.map(function (x) { return x === "body" ? "" : x }) }
}
