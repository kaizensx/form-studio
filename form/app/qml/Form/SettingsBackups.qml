import QtQuick
import FormNative
import "F.js" as F

// Settings › Backups (form/backup.py): GET /backup is the status, the backups in the folder and Recently deleted. The
// last backup and Back up now, the schedule and the folder, a Git repository, the backups in the folder (Verify,
// Restore) and Recently deleted (Put back).
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    property var bk: null
    function loadBackup() { Store.get("/backup").then(function (r) { pg.bk = r }, function () {}) }
    Timer { interval: 1500; repeat: true; running: !!pg.bk && pg.bk.running; onTriggered: pg.loadBackup() }
    readonly property bool bkSaved: !!pg.bk && (!!pg.bk.settings.folder || !!pg.bk.settings.git_remote)
    function backupNow() {
        Store.post("/backup/run", {}).then(function () {
            Store.toast("Backing up", "Every design and conversation, then every file is read back and checked.")
            pg.bk = Object.assign({}, pg.bk, { running: true }) }, Store.fail) }
    function verifyBackup(name) {
        Store.post("/backup/verify", { name: name }).then(function (r) {
            Store.toast(r.ok ? "Backup verified" : "This backup is damaged",
                        r.ok ? F.plural(r.checked, "file") + " match their SHA-256"
                             : r.damaged.length + " damaged, " + r.missing.length + " missing, " + r.extra.length + " unexpected") }, Store.fail) }
    function restoreBackup(name) {
        Store.post("/backup/restore", { name: name }).then(function (r) {
            Store.toast(r.restored.length ? "Restored " + F.plural(r.restored.length, "design") : "Nothing to restore",
                        r.skipped.length ? F.plural(r.skipped.length, "design") + " already here, kept as they are." : "Every file was checked against the backup first.")
            Store.reloadStudio(); pg.loadBackup() }, Store.fail) }
    function undelete(entry) {
        Store.post("/backup/undelete", { entry: entry }).then(function (r) {
            Store.toast("Put back", (r.renamed_from ? "As " + r.id + ": the name was taken. " : "")
                        + (r.conversations_reattached ? F.plural(r.conversations_reattached, "conversation") + " attached again." : ""))
            Store.reloadStudio(); pg.loadBackup() }, Store.fail) }
    // one quiet row of a list on glass: a title, one fine line, its actions on the right
    component BkRow: Item {
        id: br
        property string title: ""
        property string line: ""
        property bool mono: false
        property color lineColor: Theme.ink3
        default property alias actions: acts.data
        width: parent ? parent.width : 0; height: 52
        Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - acts.width - 12; spacing: 3
            Txt { text: br.title; mono: br.mono; font.weight: Theme.wMedium; width: parent.width; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
            Txt { kind: "fine"; text: br.line; color: br.lineColor; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap } }
        Row { id: acts; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 6 }
    }
    Component.onCompleted: pg.loadBackup()
    SettingsGroup { title: "Last backup"; anchor: "group:last-backup"; sub: pg.bk ? pg.bk.note : ""
        Rectangle { id: bkNow; objectName: "settingsBackupStatus"; width: parent.width; height: 72; radius: 16; color: Theme.glass
            readonly property var last: pg.bk ? pg.bk.last : null
            readonly property var ok: pg.bk ? pg.bk.last_ok : null
            Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd; color: Theme.glass2
                Icon { name: "archive"; size: 17; anchors.centerIn: parent; color: Theme.ink2 } }
            Column { x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - nowBtn.width - 36; spacing: 3
                Txt { width: parent.width; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !pg.bk ? "Reading…" : pg.bk.running ? "Backing up…"
                        : bkNow.ok ? "Last backup " + F.ago(bkNow.ok.ts)
                            + (bkNow.ok.folder ? " · " + F.bytes(bkNow.ok.folder.bytes) + " · " + (bkNow.ok.folder.verified ? "every file verified" : "not verified") : "")
                            + (bkNow.ok.git ? " · pushed to Git" : "")
                        : "No backup yet" }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    color: pg.bk && (pg.bk.problem || (bkNow.last && !bkNow.last.ok)) ? Theme.amber : Theme.ink3
                    text: !pg.bk ? "" : pg.bk.problem ? pg.bk.problem.message + " " + pg.bk.problem.hint
                        : bkNow.last && !bkNow.last.ok && bkNow.last.error ? "The last run did not finish: " + bkNow.last.error.message
                        : !pg.bkSaved ? "Choose a backup folder below, then save."
                        : !pg.bk.settings.enabled ? "Automatic backups are off: back up by hand, or turn them on below."
                        : pg.bk.next ? (pg.bk.due ? "Due now: the next one starts within minutes" : "Next in about " + F.dur(Math.max(60, pg.bk.next - Date.now() / 1000))) + ", while Form Studio is open"
                        : "" } }
            Btn { id: nowBtn; objectName: "backupNow"; readonly property string settingsAnchor: "act:backup-now"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                small: true; kind: "primary"; icon: "archive"; text: "Back up now"; busy: !!pg.bk && pg.bk.running
                enabled: pg.bkSaved && !(pg.bk && pg.bk.running) && pg.sheet.dirtyIn("backups") === 0
                tip: pg.sheet.dirtyIn("backups") ? "Save your changes first" : ""
                onClicked: pg.backupNow() } } }
    SettingsGroup { title: "Schedule and folder"; anchor: "group:schedule"; sub: "Each backup is one .zip file with the SHA-256 of every file in it."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("backups", function (r) { return r.key.indexOf("backup.git") !== 0 }) } }
    SettingsGroup { title: "Git repository"; anchor: "group:git"; sub: "Optional: a private repository you created. Pushed with your own Git sign-in; Form Studio never creates one and never stores a password."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("backups", function (r) { return r.key.indexOf("backup.git") === 0 }) } }
    SettingsGroup { title: "Backups in the folder"; anchor: "group:backups"; visible: !!pg.bk && pg.bk.count > 0
        sub: pg.bk ? F.plural(pg.bk.count, "backup") + " · " + F.bytes(pg.bk.bytes) + ". Restore puts back the designs and conversations that are not here; nothing here is overwritten." : ""
        Rectangle { width: parent.width; height: bkList.implicitHeight + 8; radius: 16; color: Theme.glass
            Column { id: bkList; y: 4; width: parent.width
                Repeater { model: pg.bk ? pg.bk.backups.slice(0, 8) : []
                    BkRow { id: bkRow; required property var modelData
                        title: modelData.name; mono: true; line: F.bytes(modelData.bytes) + " · " + F.ago(modelData.mtime)
                        Btn { small: true; kind: "quiet"; icon: "shield_check"; text: "Verify"; onClicked: pg.verifyBackup(bkRow.modelData.name) }
                        Btn { small: true; kind: "quiet"; icon: "history"; text: "Restore"; onClicked: pg.restoreBackup(bkRow.modelData.name) } } } } } }
    SettingsGroup { title: "Recently deleted"; anchor: "group:deleted"; sub: "Deleted designs stay here for 30 days. After that, one leaves only when a verified backup holds it."
        Txt { visible: !!pg.bk && pg.bk.deleted.length === 0; kind: "fine"; tone: 3; text: "Nothing deleted." }
        Rectangle { objectName: "backupDeleted"; visible: !!pg.bk && pg.bk.deleted.length > 0; width: parent.width; height: delList.implicitHeight + 8; radius: 16; color: Theme.glass
            Column { id: delList; y: 4; width: parent.width
                Repeater { model: pg.bk ? pg.bk.deleted : []
                    BkRow { id: delRow; required property var modelData
                        title: modelData.name
                        line: "Deleted " + F.ago(modelData.deleted_ts) + " · "
                              + (modelData.expired ? "kept: no backup holds it yet" : F.plural(modelData.days_left, "day") + " left")
                              + (modelData.backup ? " · in " + modelData.backup : "")
                        lineColor: modelData.expired ? Theme.amber : Theme.ink3
                        Btn { small: true; kind: "quiet"; icon: "rotate_ccw"; text: "Put back"; onClicked: pg.undelete(delRow.modelData.entry) } } } } } }
}
