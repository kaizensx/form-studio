import QtQuick
import FormNative
import "F.js" as F

// Settings › Privacy: usage statistics (opt-in): the daily count, the switch, the exact JSON a batch sends, the
// service's address, Delete my data; Recent problems; the community tuning pack; the local log (form/telemetry.py,
// form/tuning.py, docs/PRIVACY.md).
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    property var statsPending: null            // GET /stats/pending, while "See what is sent" is open
    property bool statsConfirmDelete: false
    property var statsProblems: null           // GET /stats/problems: Recent problems (form/crash.py)
    property int problemOpen: -1               // the problem whose record is shown
    function loadPending() { Store.get("/stats/pending").then(function (r) { pg.statsPending = r }, Store.fail) }
    function loadProblems() { Store.get("/stats/problems").then(function (r) { pg.statsProblems = r }, function () {}) }
    readonly property var kindWords: ({ exception: "Unexpected error", kernel_crash: "Kernel stopped", kernel_timeout: "Kernel timed out",
                                        native: "Native crash", qt_fatal: "Interface fatal error", qt_critical: "Interface error", hang: "Interface not answering" })
    Component.onCompleted: { Store.statsNoticed(); Store.loadStats(); pg.statsPending = null; pg.statsConfirmDelete = false; pg.problemOpen = -1; pg.loadProblems()
        if (Store.statsShowSent) { Store.statsShowSent = false; pg.loadPending() } }
    SettingsGroup { title: "Anonymous daily count"; anchor: "group:count"; applies: "Applies at once"
        sub: "Once a day: the day, the version, the operating system, the processor family and whether it started cleanly. "
             + "No id of any kind; the service only adds one to a daily total."
        Rectangle { objectName: "statsCountRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
            Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - countT.width - 12; spacing: 3
                Txt { text: "Send an anonymous daily count"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: { var x = Store.stats
                        if (!x || !x.count) return "Reading…"
                        if (x.killed) return "Off for this run: FORM_NO_TELEMETRY is set"
                        if (!x.count.setting) return "Off. Nothing is sent."
                        var e = x.count.example
                        return "On: " + JSON.stringify({ day: e.day, app_version: e.app_version, os: e.os, arch: e.arch, started_ok: e.started_ok })
                               + (x.configured ? "" : " · not sent until the statistics service is set up") } } }
            Toggle { id: countT; objectName: "statsCount"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                checked: !!Store.stats && !!Store.stats.count && Store.stats.count.setting; enabled: !!Store.stats && !Store.stats.killed
                onToggled: function (on) { Store.statsCount(on) } } } }
    SettingsGroup { title: "Usage statistics and problem reports"; anchor: "group:stats"; applies: "Applies at once"
        sub: "A daily summary of timings, failures, the screens used, how app updates went and problem reports, in counts and names from fixed lists. "
             + "Never your designs, chat text, prompts, file paths or names. Off unless you turn it on; See what is sent shows it exactly."
        Rectangle { objectName: "statsShareRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
            Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - shareT.width - 12; spacing: 3
                Txt { text: "Share usage statistics"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: { var x = Store.stats
                        if (!x) return "Reading…"
                        if (x.killed) return "Off for this run: FORM_NO_TELEMETRY is set"
                        if (!x.share) return "Off. Nothing is sent."
                        if (!x.configured) return "On. The statistics service is not set up yet, so the summary stays on this computer"
                        return "On since " + x.since + (x.last_sent ? " · last sent " + x.last_sent : " · nothing sent yet") } } }
            Toggle { id: shareT; objectName: "statsShare"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                checked: !!Store.stats && Store.stats.share; enabled: !!Store.stats && !Store.stats.killed
                onToggled: function (on) { Store.statsAnswer(on).then(function () { if (pg.statsPending) pg.loadPending() }) } } }
        Row { spacing: 8
            Btn { objectName: "statsSeeSent"; readonly property string settingsAnchor: "act:see-sent"; small: true; icon: "eye"; text: pg.statsPending ? "Hide what is sent" : "See what is sent"
                onClicked: { if (pg.statsPending) pg.statsPending = null; else pg.loadPending() } }
            Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Privacy page"; tip: "What is collected and why, retention, deletion, contact"
                onClicked: Bridge.openLink(Store.stats ? Store.stats.privacy_url : "https://kaizensx.github.io/form-studio/docs/privacy.html") }
            Btn { objectName: "statsDelete"; readonly property string settingsAnchor: "act:delete-data"; small: true; kind: pg.statsConfirmDelete ? "danger" : "quiet"; icon: "trash_2"
                text: pg.statsConfirmDelete ? "Delete everything sent from this computer" : "Delete my data"
                tip: "The statistics service deletes every summary sent with this computer's id, and a new random id is made"
                onClicked: { if (!pg.statsConfirmDelete) { pg.statsConfirmDelete = true; return }
                    pg.statsConfirmDelete = false; Store.statsDelete().then(function () { if (pg.statsPending) pg.loadPending() }) } }
            Btn { visible: pg.statsConfirmDelete; small: true; kind: "quiet"; text: "Cancel"; onClicked: pg.statsConfirmDelete = false } }
        SettingsRows { sheet: pg.sheet; rows: pg.sheet ? pg.sheet.rowsOf("privacy") : [] }
        Column { width: parent.width; spacing: 6; visible: !!pg.statsPending
            Txt { kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.WordWrap
                text: !pg.statsPending ? "" : (pg.statsPending.sharing
                    ? (pg.statsPending.days.length ? "The next batch, exactly as it is sent" + (pg.statsPending.endpoint ? " to " + pg.statsPending.endpoint : "") + ":"
                                                   : "Nothing is waiting to be sent; the summary of a day is sent the day after.")
                    : "Nothing is sent while statistics are off. This is what a day would look like, from your last day on this computer:")
                    + "  Install id " + (Store.stats ? Store.stats.install_id + "…" : "") + " is random and renewed by Delete my data." }
            CodeBlock { objectName: "statsPendingJson"; width: parent.width; lang: "json"; code: pg.statsPending ? pg.statsPending.json : "" }
            // nothing waiting yet: today so far, with every field a day carries (it is sent only after the day ends)
            Txt { kind: "fine"; tone: 2; width: parent.width; wrapMode: Text.WordWrap; visible: !!pg.statsPending && !!pg.statsPending.example_json
                text: "Today so far, as one day of the batch: every field it carries. Counts and ranges only; nothing here names a design, a file or you." }
            CodeBlock { objectName: "statsExampleJson"; width: parent.width; lang: "json"; visible: !!pg.statsPending && !!pg.statsPending.example_json
                code: pg.statsPending && pg.statsPending.example_json ? pg.statsPending.example_json : "" } } }
    SettingsGroup { objectName: "statsProblemsGroup"; title: "Recent problems"; anchor: "group:problems"
        sub: "Errors, crashes and moments the interface stopped answering in the last 30 days, kept on this computer. With "
             + "statistics on, each record below is sent once: where it happened in Form Studio's own code, never the message or your files."
        Column { width: parent.width; spacing: 6
            Rectangle { visible: !!pg.statsProblems && pg.statsProblems.problems.length === 0; width: parent.width; height: 48; radius: 16; color: Theme.glass
                Row { x: 18; spacing: 10; anchors.verticalCenter: parent.verticalCenter
                    Icon { name: "circle_check"; size: 15; color: Theme.pass; anchors.verticalCenter: parent.verticalCenter }
                    Txt { objectName: "statsNoProblems"; tone: 2; text: "No problems in the last 30 days."; anchors.verticalCenter: parent.verticalCenter } } }
            Repeater { model: pg.statsProblems ? pg.statsProblems.problems.slice(0, 12) : []
                delegate: Rectangle { required property var modelData; required property int index
                    objectName: "statsProblem" + index
                    width: parent.width; radius: 16; color: pm.containsMouse ? Theme.glass2 : Theme.glass
                    height: pCol.implicitHeight + 24
                    Behavior on color { Tint {} }
                    MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: pg.problemOpen = pg.problemOpen === index ? -1 : index }
                    Column { id: pCol; x: 18; y: 12; width: parent.width - 36; spacing: 6
                        Item { width: parent.width; height: pT.height
                            Txt { id: pT; width: parent.width - pN.width - 12; font.weight: Theme.wMedium; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                text: (pg.kindWords[modelData.kind] || modelData.kind) + " · " + modelData.error }
                            Txt { id: pN; anchors.right: parent.right; kind: "fine"; tone: 2; mono: true
                                text: "×" + modelData.n + " · " + modelData.last + (modelData.sent ? " · sent" : "") } }
                        Txt { kind: "fine"; tone: 2; mono: true; width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight
                            text: modelData.sig + " · " + modelData.where + " · " + (modelData.frames.length ? modelData.frames[0] : "no frame of Form Studio's own") }
                        CodeBlock { visible: pg.problemOpen === index; width: parent.width; lang: "json"
                            code: pg.problemOpen === index ? JSON.stringify({ kind: modelData.kind, where: modelData.where, error: modelData.error,
                                                                             frames: modelData.frames, dropped: modelData.dropped }, null, 1) : "" } } } } }
        Row { spacing: 8
            Btn { objectName: "statsReport"; readonly property string settingsAnchor: "act:report"; small: true; icon: "circle_alert"; text: "Report a problem"
                tip: "A new GitHub issue with your version, your system and the latest problem's signature; you write the rest"
                onClicked: Store.reportProblem() } } }
    SettingsGroup { title: "Community tuning"; anchor: "group:tuning"; applies: "Applies at once"
        sub: "What everyone's shared statistics teach (time limits by design size, build routes, refinements people undo), signed "
             + "and checked before use. What this computer learned wins once it has enough. Fetching it sends nothing about you."
        Rectangle { objectName: "statsTuningRow"; width: parent.width; height: 62; radius: 16; color: Theme.glass
            Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - tuneT.width - 12; spacing: 3
                Txt { text: "Use community tuning"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: { var t = Store.stats ? Store.stats.tuning : null
                        if (!t) return "Reading…"
                        if (!t.on) return "Off. Form Studio uses its built-in defaults and what this computer learned."
                        if (t.in_use) return "Uses community tuning from " + t.date
                        return "No tuning pack yet. Form Studio uses its built-in defaults and what this computer learned." } } }
            Toggle { id: tuneT; objectName: "statsTuning"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                checked: !!Store.stats && Store.stats.tuning.on; onToggled: function (on) { Store.statsTuning(on) } } } }
    SettingsGroup { title: "On this computer"; anchor: "group:local-log"
        sub: "Timings and failures, kept in the project folder for up to 90 days to size time limits from your own use. "
             + "It leaves this computer only as the summary above, and only when shared."
        Rectangle { width: parent.width; height: 62; radius: 16; color: Theme.glass
            Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - clrLocal.width - 12; spacing: 3
                Txt { text: "Local log"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !Store.stats ? "" : Store.stats.metrics_off ? "Off for this run: FORM_NO_METRICS is set"
                        : F.plural(Store.stats.local_days, "day") + " kept in .metrics in the project folder" } }
            Btn { id: clrLocal; objectName: "statsForgetLocal"; readonly property string settingsAnchor: "act:clear-log"; anchors.right: parent.right; anchors.rightMargin: 18
                anchors.verticalCenter: parent.verticalCenter; small: true; icon: "trash_2"; text: "Clear"
                onClicked: Store.statsForgetLocal() } } }
}
