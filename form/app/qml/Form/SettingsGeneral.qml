import QtQuick
import FormNative

// Settings › General: what this copy of Form Studio is for (the "Set up for" tiles; each installs what it needs after
// you click, and off hides it while its modules stay installed, with Manage to see them on Modules), how a design is
// refined after it builds, and where designs live and what they open in. The modules themselves are on Modules only.
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    SettingsGroup { title: "Set up for"; anchor: "group:setup-for"; applies: "Applies at once"
        sub: "What this copy of Form Studio is for. Turning one on installs only what it needs, after you click; turning it off hides it."
        Txt { visible: !Store.caps; kind: "fine"; tone: 3; text: "Reading what Form Studio is set up for…" }
        CapCards { objectName: "settingsCaps"; width: parent.width; settings: true; pick: Store.caps ? Store.caps.chosen : []
            onToggled: function (id, on) { Store.setCap(id, on) }
            onManage: function (id) { pg.sheet.jump("software", "group:modules") } }
        InstallLog { width: parent.width; place: "caps" } }
    SettingsGroup { title: "Designing"; anchor: "group:designing"; sub: "What happens to a design after it builds."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("general", function (r) { return r.key.indexOf("refine.") === 0 }) }
        // what design refinement learned on this computer (form/refine/ledger.py), and what timing taught it
        Plate { Line { objectName: "settingsRefineLedger"; anchor: "act:reset-refine"; width: parent.width
            title: "What refinement learned"; line: "Which refinements helped which kinds of design, kept on this computer only"
            Btn { objectName: "refineLedgerReset"; small: true; kind: "quiet"; icon: "rotate_ccw"; text: "Reset"; onClicked: Store.resetRefineLedger() } }
        // how long work takes here (form/metrics.py): it sizes kernel time limits; nothing is sent anywhere
          Line { objectName: "settingsTimings"; anchor: "act:forget-timings"; width: parent.width
            title: "What timing taught it"; line: "How long builds, exports and checks take here, by size: it sizes time limits. Kept on this computer only"
            Btn { objectName: "metricsForget"; small: true; kind: "quiet"; icon: "rotate_ccw"; text: "Forget"; onClicked: Store.forgetMetrics() } } } }
    SettingsGroup { title: "Your designs"; anchor: "group:designs"; sub: "Designs, their history and releases are plain files in one folder."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("general", function (r) { return r.key.indexOf("refine.") !== 0 }) }
        Item { width: parent.width; height: 28
            Btn { objectName: "openDataFolder"; readonly property string settingsAnchor: "act:open-folder"; small: true; icon: "folder_open"; text: "Open the project folder"
                anchors.verticalCenter: parent.verticalCenter; onClicked: Bridge.openDataFolder() }
            Row { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                Icon { name: "lock"; size: 14; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter }
                Txt { tone: 2; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter; lineHeight: 1.0
                    text: "Designs stay on this computer. Form Studio never starts a print, a machine or an upload by itself." } } } }
}
