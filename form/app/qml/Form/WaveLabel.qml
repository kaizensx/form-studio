import QtQuick

// The busy wave on the one filled button: its label as one Text per letter, each breathing ink 0.7 → 1 → 0.7, a
// stagger after the letter before, one breath per Theme.breathe. Indeterminate and honest: it claims no fraction.
// Only made while busy (the caller's Loader); a screen reader hears the word once (the letters are ignored).
// Under reduced motion the caller shows the plain label instead.
Row {
    id: wl
    property string text: ""
    property color color: Theme.sendInk
    property font font
    property bool running: true
    Accessible.ignored: true
    Repeater {
        model: wl.text.split("")
        Text {
            required property string modelData
            required property int index
            text: modelData; renderType: Theme.textRender; color: wl.color
            font: wl.font
            opacity: 0.7
            SequentialAnimation on opacity {
                loops: Animation.Infinite; running: wl.running && wl.visible
                PauseAnimation { duration: index * Theme.stagger }
                NumberAnimation { to: 1; duration: Theme.breathe / 4; easing.type: Easing.InOutSine }
                NumberAnimation { to: 0.7; duration: Theme.breathe / 4; easing.type: Easing.InOutSine }
                PauseAnimation { duration: Math.max(0, Theme.breathe / 2 - index * Theme.stagger) }
            }
        }
    }
}
