import QtQuick
import FormNative

// Settings › Printing, only with the 3D printing capability: the default printer, picked from the printers set up in
// your slicers; the slicer and the plates; and what the checks use while no printer is chosen.
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    readonly property var fallbacks: ["printer.name", "printer.envelope_mm", "slicer.timeout_s"]
    SettingsGroup { title: "Default printer"; anchor: "group:printer"; applies: "Applies at once"
        Rectangle { id: dpCard; objectName: "settingsDefaultPrinter"
            width: parent.width; height: Math.max(dp.implicitHeight + 30, 72); radius: 16; color: Theme.glass
            readonly property var sl: Store.slicer || ({ available: false })
            Rectangle { x: 18; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: Theme.rMd
                color: dpCard.sl.available ? Theme.alpha(Theme.datum, 0.12) : Theme.glass2
                Icon { anchors.centerIn: parent; name: "printer"; size: 17; color: dpCard.sl.available ? Theme.datum : Theme.ink3 } }
            Column { id: dp; x: 70; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70 - 18 - chooseBtn.width - 12; spacing: 3
                Txt { objectName: "settingsPrinterName"; font.weight: Theme.wSemi; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: dpCard.sl.available ? dpCard.sl.presets.machine.name : "No slicer can be read" }
                Txt { kind: "fine"; width: parent.width; wrapMode: Text.Wrap
                    text: dpCard.sl.available ? dpCard.sl.presets.filament.name + "  ·  " + dpCard.sl.presets.process.name + "  ·  " + (dpCard.sl.label || "")
                          + (Store.studio && Store.studio.env.printer && Store.studio.env.printer.slicer ? "  ·  chosen in Form Studio" : "  ·  as selected in the slicer")
                        : (dpCard.sl.reason || "Install a slicer under Settings › Modules › Slicers, or set the bed size below.") } }
            Btn { id: chooseBtn; objectName: "settingsChoosePrinter"; readonly property string settingsAnchor: "act:choose-printer"; icon: "printer"; text: "Choose printer…"
                anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                tip: "Every printer set up in your slicers, with its filaments and processes"; onClicked: Store.openSheet("printer") } }
        // the slicer's own selection is not chosen in Form Studio yet: one click makes the checks use its bed
        Note { id: adopt; objectName: "settingsAdoptPrinter"; width: parent.width; kind: "plain"
            readonly property var sl: Store.slicer || ({ available: false })
            readonly property var pr: Store.studio ? Store.studio.env.printer : null
            visible: !!sl.available && !!pr && !pr.machine && !!sl.envelope_mm
                     && sl.envelope_mm.map(Math.round).join() !== pr.envelope_mm.map(Math.round).join()
            title: "The checks use " + (pr ? pr.envelope_mm.join(" × ") : "") + " mm"
            text: visible ? sl.label + " slices on " + sl.presets.machine.name + " (" + sl.envelope_mm.map(function (x) { return Math.round(x) }).join(" × ") + " mm). Make it the default so the checks use the same bed." : ""
            Btn { small: true; icon: "pin"; text: "Make it the default"
                onClicked: Store.post("/printers/use", { "default": true, kind: adopt.sl.kind, machine: adopt.sl.presets.machine.name,
                                                         filament: adopt.sl.presets.filament.name, process: adopt.sl.presets.process.name })
                    .then(function () { return Store.reloadStudio() }).then(function () { Store.loadConfig(); if (Store.pid) Store.refresh().then(function () { Store.rerunIfStale() }) }, Store.fail) } } }
    SettingsGroup { title: "Slicing and plates"; anchor: "group:slicing"; sub: "Which slicer makes the slices, and how parts sit on the bed."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("printer", function (r) { return pg.fallbacks.indexOf(r.key) < 0 }) }
        Row { spacing: 10
            Btn { small: true; icon: "printer"; text: "Compare slicers…"; onClicked: Store.openSheet("slicer") }
            Btn { small: true; kind: "quiet"; icon: "package"; text: "Slicers on Modules"; tip: "Install, update or remove a slicer"
                onClicked: pg.sheet.jump("software", "group:slicers") } } }
    SettingsGroup { title: "When no printer is chosen"; anchor: "group:fallbacks"
        sub: "What the checks use until a default printer is chosen above, and how long a slice may take."
        SettingsRows { sheet: pg.sheet; rows: pg.sheet.rowsOf("printer", function (r) { return pg.fallbacks.indexOf(r.key) >= 0 }) } }
}
