import QtQuick
import FormNative

// Settings › About › Licences: the one place in the app that names what Form Studio is built on. Form Studio's own
// licence and the fonts that ship inside it (their full texts, unfolded on Read), every section of
// THIRD_PARTY_NOTICES.md as it is written (GET /api/licences), and the licence and source files the module mirror
// keeps next to each file it carries.
Column {
    id: lv
    objectName: "licencesView"
    width: parent ? parent.width : 0
    spacing: 12
    property var info: null
    property string shown: ""                 // the bundled licence or notice section that is unfolded
    property var glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)
    Component.onCompleted: Store.get("/licences").then(function (r) { lv.info = r }, function () { lv.info = { notices: [], mirror: null } })
    readonly property var bundled: [
        { id: "FORM", label: "Form Studio", what: "This program", lic: "AGPL-3.0 (with design exception)" },
        { id: "Geist", label: "Geist", what: "Interface typeface", lic: "SIL OFL 1.1" },
        { id: "GeistMono", label: "Geist Mono", what: "Numbers and code", lic: "SIL OFL 1.1" },
        { id: "InstrumentSans", label: "Instrument Sans", what: "Lettering on share cards and renders", lic: "SIL OFL 1.1" },
        { id: "lucide", label: "Lucide", what: "Icons", lic: "ISC" }]
    readonly property var sections: lv.info ? lv.info.notices : []

    Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860)
        text: "Form Studio is licensed under AGPL-3.0-or-later, with a design exception: what you design and export is yours. It ships and installs open-source software under its own licences; each one's notice is kept here in full, and the module mirror keeps every file's licence next to it, with the exact source of each copyleft component." }
    Txt { visible: !lv.info; kind: "fine"; tone: 3; text: "Reading the licences…" }

    component Entry: Column {
        id: en
        property string key: ""
        property string label: ""
        property string sub: ""
        property string lic: ""
        property string body: ""             // the text shown when unfolded
        property int row: 0
        width: lv.width
        Rectangle { width: parent.width; height: 44; radius: 12; color: en.row % 2 === 0 ? lv.glass3 : "transparent"
            Txt { x: 14; width: parent.width * 0.42; anchors.verticalCenter: parent.verticalCenter; text: en.label; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
            Txt { x: 14 + parent.width * 0.42 + 8; width: parent.width - x - 200; anchors.verticalCenter: parent.verticalCenter; tone: 2; font.pixelSize: 12; text: en.sub; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
            Row { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Txt { kind: "fine"; tone: 2; text: en.lic; anchors.verticalCenter: parent.verticalCenter }
                Btn { objectName: "licenceRead"; small: true; kind: "quiet"; text: lv.shown === en.key ? "Hide" : "Read"; anchors.verticalCenter: parent.verticalCenter
                    onClicked: lv.shown = lv.shown === en.key ? "" : en.key } } }
        Rectangle { visible: lv.shown === en.key; width: parent.width; height: visible ? 200 : 0; radius: Theme.rMd; color: Theme.glassWell; border.color: Theme.rule; clip: true
            Flickable { anchors.fill: parent; anchors.margins: 10; contentHeight: lt.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                Txt { id: lt; width: parent.width; mono: true; font.pixelSize: 11; tone: 2; text: lv.shown === en.key ? en.body : "" } } }
    }

    Txt { kind: "cap"; text: "In the app" }
    Column { width: parent.width
        Repeater { model: lv.bundled
            Entry { required property var modelData; required property int index
                key: "b:" + modelData.id; label: modelData.label; sub: modelData.what; lic: modelData.lic; row: index
                body: lv.shown === key ? Bridge.licence(modelData.id) : "" } } }

    Txt { kind: "cap"; text: "Notices"; visible: lv.sections.length > 0; topPadding: 8 }
    Column { width: parent.width
        Repeater { model: lv.sections
            Entry { required property var modelData; required property int index
                key: "n:" + index; label: modelData.title; row: index
                sub: modelData.names.length ? modelData.names.slice(0, 4).join(", ") + (modelData.names.length > 4 ? " and " + (modelData.names.length - 4) + " more" : "") : ""
                body: modelData.text } } }

    Txt { kind: "cap"; text: "Module mirror"; visible: !!(lv.info && lv.info.mirror); topPadding: 8 }
    Txt { visible: !!(lv.info && lv.info.mirror); tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860)
        text: lv.info && lv.info.mirror ? lv.info.mirror.licence_files + " licence files and " + lv.info.mirror.sources.length
              + " source archives, kept with the module files in " + lv.info.mirror.repo + " (" + lv.info.mirror.tag + ")." : "" }
    Column { width: parent.width; visible: !!(lv.info && lv.info.mirror)
        Repeater { model: lv.info && lv.info.mirror ? lv.info.mirror.sources : []
            Rectangle { required property var modelData; required property int index
                width: lv.width; height: 40; radius: 12; color: index % 2 === 0 ? lv.glass3 : "transparent"
                Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 170; text: "Source of " + parent.modelData.package + " " + parent.modelData.version; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
                Btn { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; small: true; kind: "quiet"; icon: "external_link"; text: "Source"
                    tip: parent.modelData.name; onClicked: Bridge.openLink(parent.modelData.url) } } } }
}
