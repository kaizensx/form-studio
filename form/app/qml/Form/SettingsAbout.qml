import QtQuick
import FormNative

// Settings › About: the version you run, this computer as measured (MachineCard), the settings file every page edits,
// sponsorship, and Licences: the one place the app names what it is built on (LicencesView).
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    readonly property var cfg: sheet ? sheet.cfg : null
    SettingsGroup { title: "Form Studio"; anchor: "group:version"; sub: "The version you run and where your designs are kept."
        Column { width: parent.width
            KV { first: true; k: "Version"; value: Bridge.version }
            KV { k: "Interface"; value: "Qt " + Bridge.qtVersion + " · Python " + Bridge.pythonVersion }
            KV { k: "Project folder"; value: Bridge.dataDirShort } } }
    MachineCard { width: parent.width }
    SettingsGroup { title: "The settings file"; anchor: "group:file"
        sub: "Every page here is kept in one text file. Form Studio rewrites only the keys you change and keeps a backup next to it."
        Rectangle { objectName: "settingsFile"; width: parent.width; height: 48; radius: 16; color: Theme.glass
            Txt { x: 18; anchors.verticalCenter: parent.verticalCenter; mono: true; kind: "fine"; tone: 2; width: parent.width - 36 - cpPath.width - 8
                elide: Text.ElideMiddle; wrapMode: Text.NoWrap; text: pg.cfg ? pg.cfg.path_short + (pg.cfg.exists ? "" : "   (not written yet)") : "" }
            Btn { id: cpPath; objectName: "settingsCopyPath"; readonly property string settingsAnchor: "act:copy-path"; small: true; kind: "quiet"; icon: "copy"; text: "Copy path"
                anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                enabled: !!pg.cfg; onClicked: { Bridge.copy(pg.cfg.path); Store.toast("Copied the path", pg.cfg.path_short) } } } }
    SettingsGroup { title: "Sponsor"; anchor: "group:sponsor"; objectName: "settingsSponsor"; sub: "Form Studio is free and open source. If it helps you, you can sponsor its work."
        Btn { objectName: "settingsSponsorBtn"; kind: "quiet"; icon: "heart"; text: "Sponsor on GitHub"; x: -13
            tip: "Opens github.com/sponsors/kaizensx in your browser"; onClicked: Store.sponsorOpen() } }
    SettingsGroup { title: "Licences"; anchor: "group:licences"; objectName: "settingsLicences"
        LicencesView { width: parent.width } }
}
