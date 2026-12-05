import QtQuick
import FormNative

// The one button of a Form Studio Live remedy (form/live/actions.py), the same in every place an error is shown: the
// chat's error card, the setup failure card, the setup plan rows on Modules, a Bench card and the Connect card. The action
// comes from the fixed list below; a type this version does not know, or one the place cannot carry out (Retry where
// it has none, the agent menu outside the chat), shows no button: every button acts or is not shown.
// The label is the fixed one for the type (actions.LABELS); only settings and retry may carry a pack's own words. An
// install never starts here: the button opens the module's row on Settings › Modules, where the person presses Install.
// The remedy's appearance and a press are noted in the local usage log (POST /live/hit), never anything else.
Btn {
    id: rb
    property var remedy: null            // {id, message, hint, action: {type, label, page | id | adapter | url | text}, live}
    property string surface: ""          // chat | setup | connect | study | slicer
    property bool retryable: false       // the place has its own Retry: retry() is it
    signal retry()
    signal switchAgent()
    readonly property var act: remedy && remedy.action ? remedy.action : null
    readonly property var types: ["settings", "install", "signin", "retry", "check_updates", "switch_agent", "open_url", "copy"]
    readonly property bool can: !!act && types.indexOf(act.type) >= 0 && (act.type !== "retry" || retryable)
                                && (act.type !== "switch_agent" || surface === "chat")
    // the same fixed labels as form/live/actions.py LABELS
    readonly property var labels: ({ settings: "Open Settings", install: "Install…", signin: "Sign in", retry: "Retry",
                                     check_updates: "Check for updates", switch_agent: "Use another agent…",
                                     open_url: "Open the page", copy: "Copy" })
    readonly property string label: !act ? "" : (act.type === "settings" || act.type === "retry") && act.label ? act.label
                                    : (labels[act.type] || "")
    visible: can
    small: true
    kind: "primary"
    text: label
    icon: !act ? "" : act.type === "open_url" ? "external_link" : act.type === "copy" ? "copy" : act.type === "install" ? "download"
        : act.type === "retry" ? "rotate_cw" : act.type === "switch_agent" ? "repeat" : act.type === "signin" ? "user" : "settings"
    tip: act && act.type === "copy" ? act.text : act && act.type === "open_url" ? act.url : ""
    onRemedyChanged: if (remedy && remedy.id) Store.liveHit(remedy.id, "shown")
    Component.onCompleted: if (remedy && remedy.id) Store.liveHit(remedy.id, "shown")
    onClicked: {
        if (!can) return
        Store.liveHit(remedy.id, "action")
        switch (act.type) {
        case "settings": Store.openSettings(act.page, act.anchor || ""); break
        case "check_updates": Store.openSettings("updates"); break
        case "install": Store.openSettings("software", "sw:" + act.id); break
        case "signin": Store.connectSignIn(act.adapter); break
        case "retry": rb.retry(); break
        case "switch_agent": rb.switchAgent(); break
        case "open_url": Bridge.openLink(act.url); break
        case "copy": Bridge.copy(act.text); Store.toast("Copied", act.text); break
        }
    }
}
