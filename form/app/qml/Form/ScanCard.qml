import QtQuick
import "F.js" as F

// A scan check's numbers in the Bench's opened row (ResultCard): how much of the scan is within the tolerance, the
// spread, the alignment, the stated uncertainty and where the scan's accuracy comes from, the thinnest wall, and the
// largest regions of extra or missing material. Every value is the engine's (form/scan via form/resultview.py).
Column {
    id: sc
    objectName: "scanCard"
    property var r: null
    readonly property bool on: !!r && r.kind === "scan" && r.state === "current"
    visible: on
    width: parent ? parent.width : 300
    spacing: 2
    component Row2: Item {
        property string k: ""
        property string v: ""
        property string ev: ""
        property string note: ""
        width: sc.width; height: Math.max(20, 20 + (nt.visible ? nt.implicitHeight + 1 : 0))
        Txt { id: kt; text: parent.k; tone: 2; y: 1; width: Math.min(implicitWidth, parent.width * 0.5); elide: Text.ElideRight; wrapMode: Text.NoWrap }
        Ev { id: et; text: parent.ev; anchors.right: parent.right; anchors.baseline: kt.baseline }
        Txt { objectName: "scanValue"; text: parent.v; mono: true; anchors.right: et.left; anchors.rightMargin: et.text !== "" ? 10 : 0; anchors.baseline: kt.baseline; wrapMode: Text.NoWrap }
        Txt { id: nt; visible: text !== ""; text: parent.note; kind: "fine"; tone: 3; y: 20; width: parent.width }
    }
    readonly property var s: on ? r.stats : ({})
    readonly property var u: on ? r.uncertainty : ({})
    Row2 { k: "Within ±" + (sc.on ? Results.fmt(sc.r.tolerance, "mm") : ""); v: sc.on ? F.fmt(100 * sc.s.within_tol_share, 1) + " %" : ""; ev: "measured" }
    Row2 { k: "RMS"; v: sc.on ? Results.fmt(sc.s.rms_mm, "mm") : ""; ev: "measured" }
    Row2 { k: "Range"; v: sc.on ? Results.fmt(sc.s.min_mm, "") + " to " + (sc.s.max_mm > 0 ? "+" : "") + Results.fmt(sc.s.max_mm, "mm") : ""; ev: "measured" }
    Row2 { k: "Alignment"; v: sc.on && sc.r.alignment.rms_mm !== undefined && sc.r.alignment.rms_mm !== null ? Results.fmt(sc.r.alignment.rms_mm, "mm") + " RMS" : ""; ev: "computed"
        note: sc.on ? (sc.r.alignment.how || "") + (sc.r.alignment.ambiguous ? ". " + sc.r.alignment.ambiguous : "") : "" }
    Row2 { objectName: "scanUncertainty"; k: "Uncertainty (k = 1)"; v: sc.on ? "±" + Results.fmt(sc.u.u_max_mm, "mm") : ""; ev: sc.on && sc.r.accuracy_given ? "given" : "assumed"
        note: sc.on ? "Scan accuracy " + Results.fmt(sc.u.scan_mm, "mm") + (sc.r.accuracy_given ? " (given)" : " (assumed: give the scanner's figure)") + ", alignment up to " + Results.fmt(sc.u.pose_max_mm, "mm") + ", design tessellation " + Results.fmt(sc.u.cad_chord_mm, "mm") + "." : "" }
    Row2 { visible: sc.on && !!sc.r.thickness && sc.r.thickness.min_mm !== undefined; k: "Thinnest wall of the scan"; v: visible ? Results.fmt(sc.r.thickness.min_mm, "mm") : ""; ev: "measured"
        note: visible ? F.fmt(100 * sc.r.thickness.measured_share, 0) + " % of the scan has an answer; the rest looks out through an opening." : "" }
    Repeater { model: sc.on ? (sc.r.regions || []).slice(0, 4) : []
        Row2 { required property var modelData; objectName: "scanRegion"; k: modelData.kind.charAt(0).toUpperCase() + modelData.kind.slice(1)
            v: (modelData.peak_mm > 0 ? "+" : "") + Results.fmt(modelData.peak_mm, "mm"); ev: "measured"
            note: F.fmt(modelData.area_mm2, 1) + " mm² at " + modelData.at.map(function (x) { return F.fmt(x, 1) }).join(", ") } }
    Txt { visible: sc.on; width: sc.width; kind: "fine"; tone: 3; topPadding: 4; text: sc.on ? sc.r.not : "" }
}
