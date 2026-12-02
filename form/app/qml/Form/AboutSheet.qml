import QtQuick
import FormNative

// About FORM: the version you run, and the way to the licences (Settings › About › Licences).
Column {
    id: ab
    property string title: "About Form Studio"
    property int sheetWidth: Theme.sheetM
    readonly property var env: Store.studio ? Store.studio.env : null
    spacing: 18
    // quiet buttons stand on their own padding: moved out by it, their icons line up with the words above them
    property Component footerLeft: Row { spacing: 4; transform: Translate { x: -13 }
        Btn { kind: "quiet"; icon: "external_link"; text: "Source"; onClicked: Bridge.openLink("https://github.com/kaizensx/form-studio") }
        Btn { kind: "quiet"; icon: "sparkle"; text: "What’s new"; onClicked: Store.showWhatsNew() }
        Btn { kind: "quiet"; icon: "circle_alert"; text: "Report a problem"; objectName: "aboutReport"; tip: "A new GitHub issue with your version, system and the latest problem signature; you write the rest"; onClicked: Store.reportProblem() } }
    property Component footer: Row { spacing: 8
        Btn { text: "Check for updates"; icon: "refresh_cw"; onClicked: { Store.openSheet(null); Store.checkUpdates(true).then(function (u) {
            if (u && u.available) { Store.updateHidden = false; Store.openSheet("update") }
            else if (u && !u.enabled) Store.toast("Update checks are off", "[updates] check = false or FORM_NO_UPDATE_CHECK=1")
            else if (u && u.latest) Store.toast("Form Studio " + u.current + " is up to date")
            else Store.toast("Could not reach GitHub", "Nothing changed. Try again later.") }) } } }

    Row { spacing: 16
        Rectangle { width: 56; height: 56; radius: Theme.rLg; color: Theme.glass2
            Logo { word: false; size: 28; anchors.centerIn: parent } }
        Column { spacing: 3; anchors.verticalCenter: parent.verticalCenter
            Row { spacing: 10
                Logo { mark: false; size: 32 }
                Txt { mono: true; tone: 2; text: Bridge.version; anchors.baseline: parent.children[0].baseline } }
            Txt { tone: 2; width: ab.width - 72; text: "An agent designs parts with a real CAD kernel and an honest record of what is known." } } }

    Column { width: parent.width
        KV { first: true; k: "CAD kernel"; value: ab.env && ab.env.kernel ? "Ready" : "starting…" }
        KV { k: "Slicing module"; value: Store.slicer.available ? "Ready" + (Store.slicer.version ? " · " + Store.slicer.version : "") : "none found" }
        KV { k: "Interface"; value: "Qt " + Bridge.qtVersion + " · Python " + Bridge.pythonVersion }
        KV { k: "Projects folder"; value: Bridge.dataDirShort.length > 46 ? "…" + Bridge.dataDirShort.slice(-45) : Bridge.dataDirShort
            Btn { small: true; kind: "quiet"; icon: "folder_open"; tip: "Open the folder"; onClicked: Bridge.openDataFolder() } } }

    Row { spacing: 8; x: -13
        Btn { objectName: "aboutLicences"; kind: "quiet"; icon: "scroll_text"; text: "Open-source licences"
            tip: "Settings › About › Licences"; onClicked: Store.openSettings("about") }
        // Form Studio is free and open source: a quiet way to support it, always here
        Btn { objectName: "aboutSponsor"; kind: "quiet"; icon: "heart"; text: "Sponsor"; tip: "Form Studio is free and open source. Opens github.com/sponsors/kaizensx in your browser."
            onClicked: Store.sponsorOpen() } }
    Txt { kind: "fine"; width: parent.width
        text: "Form Studio runs on this computer. It sends nothing anywhere on its own; an agent you connect uses your own account with its provider." }
}
