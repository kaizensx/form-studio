import QtQuick

// The one gentle note about sponsoring Form Studio (Store.sponsorNote): a card in the toasts' place and style, after
// the third file saved out of Form Studio or release recorded. It never blocks anything, never comes back after
// "Don't remind me again" or "Sponsor", and "Not now" waits 30 days (Store.sponsorAnswer).
Item {
    id: sn
    objectName: "sponsorNote"
    width: 404; height: card.height
    visible: opacity > 0.01
    opacity: Store.sponsorNote ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Store.sponsorNote ? Theme.base : Theme.exit } }
    transform: Translate { y: Store.sponsorNote ? 0 : Theme.shift(Theme.rise); Behavior on y { Glide { duration: Theme.move(Theme.base) } } }
    Glass {
        id: card
        source: Store.backdrop; shadow: false
        width: parent.width; height: col.implicitHeight + 28; radius: Theme.rLg
        Shadow { radius: card.radius; spread: 20; drop: 9 }
        Rectangle { anchors.fill: parent; radius: card.radius; color: Theme.alpha(Theme.plate3, card.blurred ? 0.58 : 0.85) }
        Icon { x: 14; y: 15; name: "heart"; size: 15; color: Theme.ink2 }
        Column { id: col; x: 38; y: 13; width: parent.width - 38 - 16; spacing: 10
            Column { width: parent.width; spacing: 2
                Txt { text: "Form Studio is free and open source"; width: parent.width; font.weight: Theme.wSemi }
                Txt { kind: "fine"; text: "If it helps you, you can sponsor it."; width: parent.width; color: Theme.ink2 } }
            Row { spacing: 4; x: -10
                Btn { objectName: "sponsorNoteSponsor"; small: true; icon: "heart"; text: "Sponsor"; tip: "Opens github.com/sponsors/kaizensx in your browser"
                    onClicked: Store.sponsorAnswer("sponsor") }
                Btn { objectName: "sponsorNoteLater"; small: true; kind: "quiet"; text: "Not now"; tip: "Asks again at most once, a month from now"
                    onClicked: Store.sponsorAnswer("later") }
                Btn { objectName: "sponsorNoteNever"; small: true; kind: "quiet"; text: "Don’t remind me again"
                    onClicked: Store.sponsorAnswer("never") } } }
    }
}
