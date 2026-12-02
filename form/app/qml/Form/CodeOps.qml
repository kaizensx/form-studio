import QtQuick
import "F.js" as F

// The operations inside a feature written as code (form/codeops.py, GET /tree row.ops): a fillet, a chamfer, a hole,
// a pattern, a boolean, a move, a solid, each its own section, as a hand-made feature's card shows its own. A number
// that is a parameter is a value row (ParamRow): the kernel previews a change at once and the feature rebuilds from
// the checkpoint of the one before it. What is not editable says why: a literal left as written, an edge set chosen
// by code that is not picked again on the stage. Nothing here is computed; the lines are read from the source.
Column {
    id: co
    objectName: "codeOps"
    property var ops: []
    property string fid: ""
    property var params: []                  // the feature's own parameters: those no operation reads are listed last
    readonly property var rest: { var seen = ({}); for (var i = 0; i < ops.length; i++) for (var j = 0; j < ops[i].params.length; j++) seen[ops[i].params[j].key] = true
        return params.filter(function (p) { return !seen[p.key] }) }
    width: parent ? parent.width : 0
    spacing: 2
    visible: ops.length > 0
    function spec(k) {
        var ps = Store.recipe ? Store.recipe.params : []
        for (var i = 0; i < ps.length; i++) if (ps[i].key === k) return ps[i]
        return null
    }
    Repeater {
        model: co.ops
        Sec {
            id: sec
            required property var modelData
            required property int index
            objectName: "codeOp-" + modelData.kind + "-" + index
            title: modelData.name
            note: "line " + modelData.line
            tag: modelData.editable ? "" : "fixed"
            Txt { width: parent.width; mono: true; font.pixelSize: 11; tone: 2; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText
                text: sec.modelData.call }
            Txt { visible: !!sec.modelData.acts_on; width: parent.width; kind: "fine"; tone: 2
                text: "Acts on " + (sec.modelData.acts_on || "") }
            Column { width: parent.width
                Repeater { model: sec.modelData.params
                    ParamRow { required property var modelData; visible: !!co.spec(modelData.key); p: co.spec(modelData.key) || ({ key: modelData.key, label: modelData.key, default: 0, min: 0, max: 1, step: 0.1, unit: "" }) } } }
            Txt { objectName: "codeOpWhy"; visible: !sec.modelData.editable && !!sec.modelData.why; width: parent.width; kind: "fine"; tone: 2
                text: sec.modelData.why || "" }
            Txt { objectName: "codeOpRepick"; visible: !!sec.modelData.repick && !sec.modelData.repick.available; width: parent.width; kind: "fine"; tone: 2
                text: sec.modelData.repick ? sec.modelData.repick.why : "" }
            Txt { visible: sec.modelData.editable && sec.modelData.literals.length > 0; width: parent.width; kind: "fine"; tone: 3
                text: "Left as written: " + sec.modelData.literals.map(function (x) { return x.literal + " (" + x.why + ")" }).join("; ") }
        }
    }
    Sec { title: "Other values"; visible: co.rest.length > 0; note: String(co.rest.length)
        Column { width: parent.width
            Repeater { model: co.rest
                ParamRow { required property var modelData; p: modelData } } } }
}
