import QtQuick
import "F.js" as F

// The strength setup, in the opened Bench row (BenchCard.qml): what a strength study needs before it can run, picked
// on the part. Run on a strength row with no study defined opens this instead of running empty (owner-fix-1).
//
//   Held     faces that do not move, each picked on the part (a click on a face; its point is kept, design mm)
//   Loads    faces that are pushed, each with a force in newtons and a direction
//   Material the design's own, or one from the library (E, Poisson's ratio, yield, with their sources)
//   As printed (print.strength) the layered material in the design's print orientation, and the sweep of the others
//
// Save writes the definition into the design (POST strength_define, form/fea/study.py define); the row then runs it,
// or says what it still needs (the Strength module). Nothing here is assumed: a study needs a support and a load.
Column {
    id: ss
    objectName: "strengthSetup"
    property var e: null                       // the Bench entry (strength or print.strength)
    readonly property bool layers: !!e && e.id === "print.strength"
    property var held: []                      // [[x, y, z]]
    property var loads: []                     // [{ at: [x, y, z], n: 100, dir: "-z" }]
    property string material: ""
    property string picking: ""                // "held" | "load" while the next click on the part is taken
    property string said: ""                   // what the engine answered, in place
    property bool saving: false
    // a material whose Poisson's ratio no source gives (PETG, ASA): the person gives it, with where it is from
    property string poisson: ""
    property string poissonFrom: ""
    readonly property string matKey: material !== "" ? material : (Store.project && Store.project.material ? Store.project.material : "")
    readonly property bool needPoisson: { var c = Store.materialCat ? Store.materialCat.materials : []
        for (var i = 0; i < c.length; i++) if (c[i].id === matKey) return c[i].poisson_sourced === false; return false }
    readonly property bool poissonOk: !needPoisson || (parseFloat(poisson) > 0 && parseFloat(poisson) < 0.5)
    // a design with no material of its own needs one picked here: the solver assumes none
    readonly property bool needMaterial: !(Store.project && Store.project.material)
    readonly property bool ready: held.length > 0 && loads.length > 0 && (!needMaterial || material !== "") && poissonOk
    spacing: 8
    readonly property var dirs: ({ "-z": [0, 0, -1], "+z": [0, 0, 1], "-x": [-1, 0, 0], "+x": [1, 0, 0], "-y": [0, -1, 0], "+y": [0, 1, 0] })
    function pt(a) { return a ? a.map(function (v) { return F.fmt(v, 1) }).join(", ") : "" }
    function pick(what) {
        if (picking === what) { Store.endPick(); picking = ""; return }
        picking = what; said = ""
        Store.pickOnStage("face", function (at) {
            ss.picking = ""
            if (!at) return
            if (what === "held") ss.held = ss.held.concat([at])
            else ss.loads = ss.loads.concat([{ at: at, n: 100, dir: "-z" }])
        })
        Store.selNote(what === "held" ? "Click the face that is held still." : "Click the face the load pushes on.")
    }
    function setLoad(i, k, v) { var a = ss.loads.slice(); a[i] = Object.assign({}, a[i]); a[i][k] = v; ss.loads = a }
    function definition() {
        var d = { kind: "static", name: layers ? "As printed" : "Static",
                  fixtures: held.map(function (p) { return { type: "fixed", faces: [p] } }),
                  loads: loads.map(function (l) { var u = ss.dirs[l.dir]; return { type: "force", faces: [l.at], vector: u.map(function (x) { return x * Number(l.n) }) } }) }
        if (material) d.material = material
        if (needPoisson && poissonOk)
            d.material = { key: matKey, poisson: parseFloat(poisson), source: poissonFrom.trim() }
        if (layers) d.layers = { orientation: "setup", sweep: "auto" }
        return d
    }
    function save() {
        saving = true; said = ""
        Store.defineStrength(definition()).then(function (r) {
            ss.saving = false
            if (r && r.error) { ss.said = r.error; return }
            ss.said = ""
        })
    }
    Component.onCompleted: Store.loadMaterials()
    Component.onDestruction: if (picking) Store.endPick()

    Txt { width: parent.width; kind: "fine"; tone: 2; objectName: "strengthSetupSays"
        text: ss.layers ? "Pick the faces that are held and the faces that are loaded. It is solved with a layered material in the print orientation of the setup, and the other orientations are compared."
                        : "Pick the faces that are held and the faces that are loaded. Stress, displacement and a safety factor against the material’s yield." }

    // held
    Txt { kind: "cap"; text: "Held"; height: 18; verticalAlignment: Text.AlignVCenter }
    // (counts, not the arrays: an edit replaces the array, and a model of it would make the rows anew under the
    // keyboard, so a force typed in would lose its field after the first key)
    Repeater { model: ss.held.length
        Item { required property int index; readonly property var modelData: ss.held[index] || [0, 0, 0]; width: ss.width; height: 24
            Txt { objectName: "strengthHeld"; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; mono: true; text: "fixed · " + ss.pt(modelData) + " mm" }
            Btn { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; small: true; kind: "quiet"; icon: "x"; tip: "Remove"
                onClicked: { var a = ss.held.slice(); a.splice(index, 1); ss.held = a } } } }
    Btn { objectName: "strengthPickHeld"; small: true; icon: "map_pin"; active: ss.picking === "held"
        text: ss.picking === "held" ? "Click a face on the part…" : ss.held.length ? "Add a held face" : "Pick a held face"; onClicked: ss.pick("held") }

    // loads
    Txt { kind: "cap"; text: "Loads"; height: 18; verticalAlignment: Text.AlignVCenter }
    Repeater { model: ss.loads.length
        Column { required property int index; readonly property var modelData: ss.loads[index] || { at: [0, 0, 0], n: 0, dir: "-z" }; width: ss.width; spacing: 4
            Item { width: parent.width; height: 24
                Txt { objectName: "strengthLoad"; anchors.verticalCenter: parent.verticalCenter; kind: "fine"; tone: 2; mono: true; text: "force · " + ss.pt(modelData.at) + " mm" }
                Btn { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; small: true; kind: "quiet"; icon: "x"; tip: "Remove"
                    onClicked: { var a = ss.loads.slice(); a.splice(index, 1); ss.loads = a } } }
            Row { spacing: 6
                Field { objectName: "strengthForce"; width: 96; height: 28; numeric: true; unit: "N"; Component.onCompleted: text = String(modelData.n)
                    onEdited: function (t) { var v = parseFloat(t); if (!isNaN(v) && v > 0) ss.setLoad(index, "n", v) } }
                Pick { objectName: "strengthDir"; width: 132; height: 28; value: modelData.dir
                    model: [{ value: "-z", text: "Along −Z" }, { value: "+z", text: "Along +Z" }, { value: "-x", text: "Along −X" }, { value: "+x", text: "Along +X" }, { value: "-y", text: "Along −Y" }, { value: "+y", text: "Along +Y" }]
                    onPicked: function (v) { ss.setLoad(index, "dir", v) } } } } }
    Btn { objectName: "strengthPickLoad"; small: true; icon: "arrow_down_to_line"; active: ss.picking === "load"
        text: ss.picking === "load" ? "Click a face on the part…" : ss.loads.length ? "Add a load" : "Pick a loaded face"; onClicked: ss.pick("load") }

    // material (and the orientation, as printed)
    Txt { kind: "cap"; text: ss.layers ? "Material and orientation" : "Material"; height: 18; verticalAlignment: Text.AlignVCenter }
    Pick { objectName: "strengthMaterial"; width: Math.min(ss.width, 240); height: 28; value: ss.material
        model: (ss.needMaterial ? [{ value: "", text: "Pick a material" }] : [{ value: "", text: "The design’s material" }]).concat((Store.materialCat ? Store.materialCat.materials : []).map(function (m) { return { value: m.id, text: m.label } }))
        onPicked: function (v) { ss.material = v } }
    // no source gives this material's Poisson's ratio: the study cannot run without one, and nothing is assumed
    Column { objectName: "strengthPoisson"; visible: ss.needPoisson; width: parent.width; spacing: 6
        Txt { width: parent.width; kind: "fine"; tone: 2
            text: "No datasheet in Form Studio's library gives Poisson's ratio for this material, and the study needs one. Give it from your material's datasheet; it is kept with the study as given by you." }
        Row { spacing: 8
            Field { objectName: "strengthPoissonValue"; width: 96; height: 28; numeric: true; placeholder: "0.38"
                onEdited: function (t) { ss.poisson = t } }
            Field { objectName: "strengthPoissonFrom"; width: Math.min(ss.width - 104, 260); height: 28; placeholder: "From (datasheet, page)"
                onEdited: function (t) { ss.poissonFrom = t } } } }
    Txt { visible: ss.layers; width: parent.width; kind: "fine"; tone: 3
        text: "Solved as the print setup lies on the plate, and in the other orientations to compare; the orientation is changed in Make › Print orient." }

    Txt { objectName: "strengthSetupError"; visible: text !== ""; width: parent.width; kind: "fine"; color: Theme.signal; text: ss.said }
    Row { spacing: 8
        Btn { objectName: "strengthSave"; small: true; kind: "primary"; enabled: ss.ready && !ss.saving; busy: ss.saving
            text: "Save the study"; tip: ss.ready ? "" : ss.needMaterial && ss.material === "" && ss.held.length && ss.loads.length ? "This design has no material: pick the one it is made of." : !ss.poissonOk ? "Give the material's Poisson's ratio (between 0 and 0.5)." : "A study needs at least one held face and one load."; onClicked: ss.save() }
        Btn { objectName: "strengthCancel"; small: true; kind: "quiet"; text: "Cancel"; onClicked: { if (ss.picking) Store.endPick(); Store.strengthSetup = null } } }
}
