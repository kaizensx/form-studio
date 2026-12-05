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
//
// Opened on a study already defined (Store.strengthSetup.edit: its id; "Set the material" on a row whose study cannot
// run, or Edit beside it), it starts from that study: its held faces, its loads and its material, and Save replaces
// it (the same id) instead of adding a second one beside it. Supports and loads this setup does not draw (a roller, a
// pressure, a thermal condition) are kept as they were.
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
    // the study this setup edits ("" for a new one), and its definition as stored
    readonly property string editId: Store.strengthSetup && Store.strengthSetup.edit ? Store.strengthSetup.edit : ""
    property var orig: null
    readonly property string kind: orig && orig.kind ? orig.kind : "static"
    // a material whose Young's modulus or Poisson's ratio no source gives (PETG, ASA, the woods, PTFE, 4140 steel):
    // the person gives each missing value, with where it is from
    property string poisson: ""
    property string modulus: ""                // Young's modulus, GPa
    property string poissonFrom: ""
    readonly property string matKey: material !== "" ? material : (Store.project && Store.project.material ? Store.project.material : "")
    readonly property var missing: { var c = Store.materialCat ? Store.materialCat.materials : []
        for (var i = 0; i < c.length; i++) if (c[i].id === matKey)
            return c[i].mech_missing ? c[i].mech_missing : (c[i].poisson_sourced === false ? ["poisson"] : [])
        return [] }
    readonly property bool needPoisson: missing.indexOf("poisson") >= 0
    readonly property bool needE: missing.indexOf("E") >= 0
    readonly property bool poissonOk: !needPoisson || (parseFloat(poisson) > 0 && parseFloat(poisson) < 0.5)
    readonly property bool modulusOk: !needE || parseFloat(modulus) > 0
    // a design with no material of its own needs one picked here: the solver assumes none
    readonly property bool needMaterial: !(Store.project && Store.project.material)
    readonly property bool needHeld: ["static", "buckling", "thermal_stress"].indexOf(kind) >= 0
    readonly property bool needLoads: ["static", "buckling"].indexOf(kind) >= 0
    // what a material lacks is read from the materials catalogue, which is loaded when the setup opens: until it is
    // here a material that lacks a value would look complete, and Save would write a study that cannot run
    readonly property bool catalogued: !!Store.materialCat
    readonly property bool ready: (held.length > 0 || !needHeld) && (loads.length > 0 || !needLoads)
                                  && (!needMaterial || material !== "") && (catalogued || matKey === "") && poissonOk && modulusOk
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
    // the nearest of the six directions to a force vector, and its size in newtons
    function dirOf(v) { var best = "-z", bd = -2, n = Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) || 1
        for (var k in dirs) { var u = dirs[k], d = (u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) / n; if (d > bd) { bd = d; best = k } }
        return { dir: best, n: Math.round(n * 1000) / 1000 } }
    function drawn(f) { return f.type === "fixed" }
    function drawnLoad(l) { return l.type === "force" && !!l.vector }
    // start from the stored study: its held faces, its forces, its material and the values given for it
    function load(d) {
        orig = d
        var h = [], ls = []
        ;(d.fixtures || []).filter(drawn).forEach(function (f) { (f.faces || []).forEach(function (x) { h.push(x.at || x) }) })
        ;(d.loads || []).filter(drawnLoad).forEach(function (l) { var o = dirOf(l.vector); (l.faces || []).forEach(function (x) { ls.push({ at: x.at || x, n: o.n, dir: o.dir }) }) })
        held = h; loads = ls
        var m = d.material
        if (m && typeof m === "object") {
            material = m.key || m.material || ""
            if (m.poisson !== undefined) poisson = String(m.poisson)
            if (m.E_GPa !== undefined) modulus = String(m.E_GPa)
            poissonFrom = m.source || ""
            fModulus.text = modulus; fPoisson.text = poisson; fFrom.text = poissonFrom
        } else material = m || ""
    }
    function definition() {
        var d = { kind: kind, name: orig && orig.name ? orig.name : layers ? "As printed" : "Static",
                  fixtures: held.map(function (p) { return { type: "fixed", faces: [p] } }),
                  loads: loads.map(function (l) { var u = ss.dirs[l.dir]; return { type: "force", faces: [l.at], vector: u.map(function (x) { return x * Number(l.n) }) } }) }
        if (orig) {                             // what this setup does not draw is kept as it was
            d = Object.assign({}, orig, d)
            delete d.id; delete d.rev; delete d.ts; delete d.by; delete d.material; delete d.ignored
            d.fixtures = d.fixtures.concat((orig.fixtures || []).filter(function (f) { return !drawn(f) }))
            d.loads = d.loads.concat((orig.loads || []).filter(function (l) { return !drawnLoad(l) }))
        }
        if (material) d.material = material
        if ((needPoisson && poissonOk) || (needE && modulusOk)) {
            var m = { key: matKey, source: poissonFrom.trim() }
            if (needPoisson) m.poisson = parseFloat(poisson)
            if (needE) m.E_GPa = parseFloat(modulus)
            d.material = m
        }
        if (layers && !d.layers) d.layers = { orientation: "setup", sweep: "auto" }
        return d
    }
    function save() {
        saving = true; said = ""
        // Save either saves (the setup closes, a toast says so) or says here why it did not: never nothing
        Store.defineStrength(definition(), editId).then(function (r) {
            ss.saving = false
            if (r && r.error) { ss.said = r.error; return }
            ss.said = ""
        }, function (e2) { ss.saving = false; ss.said = (e2 && e2.message ? e2.message : "It was not saved.") + " Try Save again." })
    }
    Component.onCompleted: {
        Store.loadMaterials()
        if (editId && e) { var rows = e.studies || []
            for (var i = 0; i < rows.length; i++) if (rows[i].id === editId && rows[i].definition) { load(rows[i].definition); break } }
    }
    Component.onDestruction: if (picking) Store.endPick()
    // a pick ended elsewhere (Esc, another tool, the design opened again) ends here too: the button said "Click a face
    // on the part…" with nothing waiting for the click, and the next press only put it back
    Connections { target: Store; function onFacePickChanged() { if (!Store.facePick && ss.picking) ss.picking = "" } }
    // a catalogue that did not come (the engine was busy) is asked for again, never left as a Save that stays grey
    Timer { interval: 2000; repeat: true; running: !ss.catalogued; onTriggered: Store.loadMaterials() }
    // what is done next stays in view as the setup grows (a held face's row, a load and its force, the material's
    // missing values): the pane scrolls, and its foot would otherwise hide the next button, and a press meant for it
    // would land on whatever lies beyond the pane
    readonly property Item nextUp: picking === "held" || (needHeld && !held.length) ? pickHeldBtn
        : picking === "load" || (needLoads && !loads.length) ? pickLoadBtn
        : needMaterial && material === "" ? matPick : !(poissonOk && modulusOk) ? missingCol : saveRow
    function keepInView() {
        var f = ss.parent
        while (f && f.objectName !== "inspector") f = f.parent
        if (!f || !nextUp || !nextUp.visible) return
        var p = nextUp.mapToItem(f.contentItem, 0, 0)
        Store.showInspector(p.y - 8, nextUp.height + 16)
    }
    Timer { id: keep; interval: 60; onTriggered: ss.keepInView() }
    onHeightChanged: keep.restart()
    onNextUpChanged: keep.restart()

    Txt { width: parent.width; kind: "fine"; tone: 2; objectName: "strengthSetupSays"
        text: ss.editId ? "Change the study “" + (ss.orig && ss.orig.name ? ss.orig.name : ss.editId) + "”: Save replaces it."
            : ss.layers ? "Pick the faces that are held and the faces that are loaded. It is solved with a layered material in the print orientation of the setup, and the other orientations are compared."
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
    Btn { id: pickHeldBtn; objectName: "strengthPickHeld"; small: true; icon: "map_pin"; active: ss.picking === "held"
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
    Btn { id: pickLoadBtn; objectName: "strengthPickLoad"; small: true; icon: "arrow_down_to_line"; active: ss.picking === "load"
        text: ss.picking === "load" ? "Click a face on the part…" : ss.loads.length ? "Add a load" : "Pick a loaded face"; onClicked: ss.pick("load") }

    // material (and the orientation, as printed)
    Txt { kind: "cap"; text: ss.layers ? "Material and orientation" : "Material"; height: 18; verticalAlignment: Text.AlignVCenter }
    Pick { id: matPick; objectName: "strengthMaterial"; width: Math.min(ss.width, 240); height: 28; value: ss.material
        model: (ss.needMaterial ? [{ value: "", text: "Pick a material" }] : [{ value: "", text: "The design’s material" }]).concat((Store.materialCat ? Store.materialCat.materials : []).map(function (m) { return { value: m.id, text: m.label } }))
        onPicked: function (v) { ss.material = v } }
    // no source gives this material's Young's modulus or Poisson's ratio: the study cannot run without them, and
    // nothing is assumed
    Column { id: missingCol; objectName: "strengthPoisson"; visible: ss.needPoisson || ss.needE; width: parent.width; spacing: 6
        Txt { width: parent.width; kind: "fine"; tone: 2
            text: "No datasheet in Form Studio's library gives " + (ss.needE && ss.needPoisson ? "Young's modulus or Poisson's ratio" : ss.needE ? "Young's modulus" : "Poisson's ratio")
                  + " for this material, and the study needs " + (ss.needE && ss.needPoisson ? "both" : "it") + ". Give " + (ss.needE && ss.needPoisson ? "them" : "it")
                  + " from your material's datasheet; " + (ss.needE && ss.needPoisson ? "they are" : "it is") + " kept with the study as given by you." }
        Row { spacing: 8
            Field { id: fModulus; objectName: "strengthModulusValue"; visible: ss.needE; width: 96; height: 28; numeric: true; unit: "GPa"; placeholder: "11"
                onEdited: function (t) { ss.modulus = t } }
            Field { id: fPoisson; objectName: "strengthPoissonValue"; visible: ss.needPoisson; width: 96; height: 28; numeric: true; placeholder: "0.38"
                onEdited: function (t) { ss.poisson = t } }
            Field { id: fFrom; objectName: "strengthPoissonFrom"; width: Math.max(140, Math.min(ss.width - 8 - (ss.needE ? 104 : 0) - (ss.needPoisson ? 104 : 0), 260)); height: 28; placeholder: "From (datasheet, page)"
                onEdited: function (t) { ss.poissonFrom = t } } } }
    Txt { visible: ss.layers; width: parent.width; kind: "fine"; tone: 3
        text: "Solved as the print setup lies on the plate, and in the other orientations to compare; the orientation is changed in Make › Print orient." }

    Txt { objectName: "strengthSetupError"; visible: text !== ""; width: parent.width; kind: "fine"; color: Theme.signal; text: ss.said }
    Row { id: saveRow; spacing: 8
        Btn { objectName: "strengthSave"; small: true; kind: "primary"; enabled: ss.ready && !ss.saving; busy: ss.saving
            text: ss.editId ? "Save the change" : "Save the study"
            tip: ss.ready ? "" : !ss.catalogued && ss.matKey !== "" ? "Reading the materials library…" : ss.needMaterial && ss.material === "" && ss.held.length && ss.loads.length ? "This design has no material: pick the one it is made of."
                 : !ss.modulusOk ? "Give the material's Young's modulus in GPa." : !ss.poissonOk ? "Give the material's Poisson's ratio (between 0 and 0.5)." : "A study needs at least one held face and one load."
            onClicked: ss.save() }
        Btn { objectName: "strengthCancel"; small: true; kind: "quiet"; text: "Cancel"; onClicked: { if (ss.picking) Store.endPick(); Store.strengthSetup = null } } }
}
