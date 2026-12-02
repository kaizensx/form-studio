import QtQuick
import FormNative

// The consent moment on Home (Store.statsAsk, form/telemetry.py, docs/PRIVACY.md), and afterwards, for a person who
// said yes, one optional question at a time (Store.statsQuestion, form/usage_app.py).
//
//   · consent: what is shared and what never is, why a yes helps, that Settings changes it anytime. Two answers of the
//     same kind and the same width, nothing chosen before the click, and "No thanks" is never smaller or quieter.
//     Asked once; asked again only when a major version adds a kind of data, and then it says what is new.
//     One plain line says the anonymous daily count (form/ping.py) is on, with its own switch; the first count waits
//     until this card (or Settings › Privacy) has been shown.
//   · count: for a person who answered before that line existed, the line and its switch on their own, once.
//   · heard: "How did you hear about Form Studio?", one choice from a fixed list, or Skip. Once.
//   · nps: "How likely are you to recommend Form Studio?", 0 to 10, or Not now. After the third accepted design, at
//     most every 90 days.
// Nothing here is free text, and an answer is kept only while the person shares.
Item {
    id: cc
    objectName: "consentCard"
    readonly property string mode: Store.statsAsk ? "consent" : Store.statsCountNotice ? "count" : Store.statsQuestion
    readonly property bool shown: mode !== ""
    property string shownMode: "consent"           // what the card holds while it fades out
    onModeChanged: { if (mode !== "") shownMode = mode; if (mode === "consent" || mode === "count") Store.statsNoticed() }
    Component.onCompleted: if (mode === "consent" || mode === "count") Store.statsNoticed()
    readonly property bool countOn: !!Store.stats && !!Store.stats.count && !!Store.stats.count.setting
    width: 480; height: card.height
    visible: opacity > 0.01
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: cc.shown ? Theme.slow : Theme.exit; easing.type: Easing.OutCubic } }
    transform: Translate { y: cc.shown ? 0 : Theme.shift(Theme.rise); Behavior on y { Glide { duration: Theme.move(Theme.slow) } } }
    readonly property bool reask: !!Store.stats && !!Store.stats.reask
    readonly property var newKinds: Store.stats && Store.stats.new_kinds ? Store.stats.new_kinds : []
    readonly property var heardChoices: [
        { id: "github", text: "GitHub" }, { id: "search", text: "A search engine" }, { id: "youtube", text: "YouTube" },
        { id: "reddit", text: "Reddit" }, { id: "x", text: "X / Twitter" }, { id: "discord", text: "Discord" },
        { id: "friend", text: "A friend or colleague" }, { id: "blog", text: "A blog or article" },
        { id: "ai_assistant", text: "An AI assistant" }, { id: "other", text: "Somewhere else" }]

    Glass {
        id: card
        source: Store.backdrop; shadow: false
        width: parent.width; height: body.implicitHeight + 44; radius: Theme.rXl
        Shadow { radius: card.radius; spread: 26; drop: 12 }
        Rectangle { anchors.fill: parent; radius: card.radius; color: Theme.alpha(Theme.plate3, card.blurred ? 0.62 : 0.9) }
        // a hairline of light along the top edge, as on the app's raised glass
        Rectangle { x: card.radius; width: parent.width - 2 * card.radius; height: 1; color: Theme.gleam; opacity: 0.5 }
        Column {
            id: body
            x: 22; y: 22; width: parent.width - 44; spacing: 14

            Row { spacing: 12; width: parent.width
                Rectangle { id: badge; width: 34; height: 34; radius: 17; color: Theme.alpha(Theme.datum, 0.1)
                    border.width: 1; border.color: Theme.alpha(Theme.datum, 0.24)
                    Icon { anchors.centerIn: parent; size: 16; color: Theme.datum
                        name: cc.shownMode === "consent" || cc.shownMode === "count" ? "shield_check" : cc.shownMode === "nps" ? "heart" : "sparkle" } }
                Column { width: parent.width - badge.width - 12; spacing: 3; anchors.verticalCenter: parent.verticalCenter
                    Txt { objectName: "consentTitle"; width: parent.width; font.pixelSize: Theme.tLead; font.weight: Theme.wSemi
                        text: cc.shownMode === "heard" ? "How did you hear about Form Studio?"
                            : cc.shownMode === "nps" ? "How likely are you to recommend Form Studio?"
                            : cc.shownMode === "count" ? "An anonymous daily count"
                            : cc.reask ? "Something new to ask you" : "Help make Form Studio better" }
                    Txt { kind: "fine"; tone: 3; width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight
                        text: cc.shownMode === "consent" ? "Usage statistics and problem reports"
                            : cc.shownMode === "count" ? "No id of any kind · one switch" : "Optional · one choice · no text" } } }

            // ── consent ──
            Column { visible: cc.shownMode === "consent"; width: parent.width; spacing: 10
                Txt { width: parent.width; tone: 2; lineHeight: 1.35; visible: !cc.reask
                    text: "Share numbers about how the app is used, and reports when something goes wrong or crashes. Never your designs, your files or your words." }
                Column { width: parent.width; spacing: 6; visible: cc.reask
                    Txt { width: parent.width; tone: 2; lineHeight: 1.35
                        text: "Since you last answered, Form Studio can also share these numbers. Never your designs, your files or your words." }
                    Repeater { model: cc.newKinds
                        delegate: Row { required property var modelData; spacing: 8; width: body.width
                            Rectangle { width: 5; height: 5; radius: 2.5; color: Theme.datum; y: 7 }
                            Txt { width: parent.width - 13; tone: 2; lineHeight: 1.3; text: modelData.text.charAt(0).toUpperCase() + modelData.text.slice(1) } } } }
                Txt { width: parent.width; tone: 2; lineHeight: 1.35
                    text: "Saying yes helps make Form Studio better for everyone: it learns which approaches work, and crashes get fixed faster. You can change this anytime in Settings." } }

            // ── the anonymous daily count: on by default, said here with its own switch (consent and count) ──
            Rectangle { objectName: "consentCountRow"; visible: (cc.shownMode === "consent" || cc.shownMode === "count") && !!Store.stats && !Store.stats.killed
                width: parent.width; height: countLine.implicitHeight + 20; radius: 12; color: Theme.alpha(Theme.datum, 0.05)
                border.width: 1; border.color: Theme.alpha(Theme.datum, 0.14)
                Txt { id: countLine; objectName: "consentCountLine"; x: 12; anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 24 - countSwitch.width - 10; tone: 2; lineHeight: 1.3
                    text: cc.countOn ? "An anonymous daily count (version, system, whether it started) is on; turn it off here or in Settings"
                                     : "An anonymous daily count (version, system, whether it started) is off; turn it on here or in Settings" }
                Toggle { id: countSwitch; objectName: "consentCount"; anchors.right: parent.right; anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter; checked: cc.countOn
                    onToggled: function (on) { Store.statsCount(on) } } }
            Row { visible: cc.shownMode === "count"; spacing: 2; x: -10
                Btn { objectName: "countGotIt"; small: true; text: "Got it"; onClicked: Store.statsNoticeDone = true }
                Btn { small: true; kind: "quiet"; icon: "external_link"; text: "Privacy page"
                    tip: "What the count is, why it is anonymous, how to turn it off"
                    onClicked: Bridge.openLink(Store.stats ? Store.stats.privacy_url : "https://kaizensx.github.io/form-studio/docs/privacy.html") } }
            Row { visible: cc.shownMode === "consent"; width: parent.width; spacing: 8
                Btn { objectName: "consentYes"; width: (parent.width - 8) / 2; text: "Yes, help improve Form Studio"
                    tip: "Turns on the daily statistics and problem reports. Settings › Privacy shows them and turns them off."
                    onClicked: Store.statsAnswer(true) }
                Btn { objectName: "consentNo"; width: (parent.width - 8) / 2; text: "No thanks"
                    tip: "Nothing is sent. You will not be asked again for this version."
                    onClicked: Store.statsAnswer(false) } }
            Row { visible: cc.shownMode === "consent"; spacing: 2; x: -10
                Btn { objectName: "consentSeeSent"; small: true; kind: "quiet"; icon: "eye"; text: "See exactly what is sent"
                    tip: "Settings › Privacy: the exact JSON, every field, and the problems kept on this computer"
                    onClicked: Store.statsSeeSent() }
                Btn { objectName: "consentPrivacy"; small: true; kind: "quiet"; icon: "external_link"; text: "Privacy page"
                    tip: "What is collected and why, retention, deletion, contact"
                    onClicked: Bridge.openLink(Store.stats ? Store.stats.privacy_url : "https://kaizensx.github.io/form-studio/docs/privacy.html") } }

            // ── how did you hear about Form Studio ──
            Flow { visible: cc.shownMode === "heard"; width: parent.width; spacing: 6
                Repeater { model: cc.heardChoices
                    delegate: Btn { required property var modelData; objectName: "heard_" + modelData.id; small: true
                        text: modelData.text; onClicked: Store.statsQuestionAnswer("heard", modelData.id) } } }

            // ── how likely are you to recommend it ──
            Column { visible: cc.shownMode === "nps"; width: parent.width; spacing: 6
                Row { id: npsRow; width: parent.width; spacing: 4
                    Repeater { model: 11
                        delegate: Btn { required property int index; objectName: "nps_" + index; small: true
                            width: (npsRow.width - 10 * npsRow.spacing) / 11; text: String(index)
                            onClicked: Store.statsQuestionAnswer("nps", index) } } }
                Item { width: parent.width; height: lo.height
                    Txt { id: lo; kind: "fine"; tone: 3; text: "Not likely" }
                    Txt { kind: "fine"; tone: 3; text: "Very likely"; anchors.right: parent.right } } }

            Item { visible: cc.shownMode === "heard" || cc.shownMode === "nps"; width: parent.width; height: skip.height
                Txt { kind: "fine"; tone: 3; width: parent.width - skip.width - 12; anchors.verticalCenter: parent.verticalCenter
                    text: "Sent with your statistics as " + (cc.shownMode === "nps" ? "0–6, 7–8 or 9–10" : "one choice from this list") + "." }
                Btn { id: skip; objectName: "questionSkip"; small: true; kind: "quiet"; anchors.right: parent.right; anchors.rightMargin: -10
                    text: cc.shownMode === "nps" ? "Not now" : "Skip"
                    onClicked: Store.statsQuestionAnswer(cc.shownMode, null) } }
        }
    }
}
