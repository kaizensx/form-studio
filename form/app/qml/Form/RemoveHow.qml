import QtQuick
import FormNative

// How to remove a program Form Studio did not install (an agent app, the person's own slicer): Form Studio never
// uninstalls another installer's program, so it says how, in the open, where the button was pressed. It folds out
// under the row like an install log: what to do in words, the exact commands for this computer's shell in a
// CommandBox (selectable, with Copy), the publisher's page, and Look again to check once it is done.
Rectangle {
    id: rh
    objectName: "removeHow"
    property string sid: ""
    property string label: ""                 // the program, by name
    property string lead: ""                  // the sentence above the commands
    property var commands: []
    property string shell: ""                 // where to run them ("PowerShell", "a terminal")
    property string note: ""
    property string url: ""
    property bool lookAgain: true             // offer Look again (Store.refreshAgents)
    signal close()
    width: parent ? parent.width : 0
    height: col.implicitHeight + 24
    radius: Theme.rMd
    color: Theme.well
    border.width: 1; border.color: Theme.rule2
    Column {
        id: col; x: 12; y: 12; width: parent.width - 24; spacing: 9
        Item { width: parent.width; height: Math.max(head.implicitHeight, 24)
            Txt { id: head; objectName: "removeHowLead"; width: parent.width - 40; anchors.verticalCenter: parent.verticalCenter
                kind: "fine"; tone: 1; wrapMode: Text.Wrap
                text: rh.lead !== "" ? rh.lead
                    : rh.commands.length ? "Form Studio never removes a program another installer put there. To remove " + rh.label
                      + ", run " + (rh.commands.length > 1 ? "these lines" : "this") + " in " + (rh.shell || "a terminal") + ":"
                    : "Form Studio never removes a program another installer put there. Its publisher's page says how to remove " + rh.label + "." }
            Btn { objectName: "removeHowClose"; readonly property string sid: rh.sid; small: true; kind: "quiet"; icon: "x"
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; tip: "Close"; onClicked: rh.close() } }
        CommandBox { objectName: "removeHowCommand"; visible: rh.commands.length > 0; sid: rh.sid
            text: rh.commands.join("\n") }
        Txt { visible: rh.note !== ""; width: parent.width; kind: "fine"; tone: 2; wrapMode: Text.Wrap; text: rh.note }
        Flow { width: parent.width; spacing: 8
            Btn { objectName: "removeHowGuide"; readonly property string sid: rh.sid; visible: rh.url !== ""; small: true; kind: "quiet"
                icon: "external_link"; text: rh.commands.length ? "The publisher's page" : "Open the publisher's page"
                onClicked: Bridge.openLink(rh.url) }
            Btn { objectName: "removeHowLook"; readonly property string sid: rh.sid; visible: rh.lookAgain; small: true; kind: "quiet"
                icon: "refresh_cw"; text: "Look again"; busy: Store.agentsChecking || Store.softwareChecking
                tip: "Once it is removed: Form Studio checks this computer again"
                onClicked: { Store.refreshAgents(); Store.checkSoftware() } } }
    }
}
