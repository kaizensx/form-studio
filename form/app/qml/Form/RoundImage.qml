import QtQuick

// A picture cut to a rounded rectangle (RoundClip): every picture shown inside a rounded card uses it. It fills its
// frame, cropped and centred, unless `fillMode` says otherwise (a drawing or a page is shown whole: PreserveAspectFit).
// `radius` is the card's inner radius: its own radius less the margin the picture stands in, so the corners are
// concentric. The Image's own properties are here as aliases; `image` is the Image for anything else.
//
//   Rectangle { radius: Theme.rSm; color: Theme.plate; border.color: Theme.rule2
//       RoundImage { anchors.fill: parent; anchors.margins: 1; radius: Theme.rSm - 1; source: url; sourceSize.width: 160 } }
RoundClip {
    id: ri
    property alias image: im
    property alias source: im.source
    property alias status: im.status
    property alias fillMode: im.fillMode
    property alias sourceSize: im.sourceSize
    property alias asynchronous: im.asynchronous
    property alias cache: im.cache
    property alias mipmap: im.mipmap
    property alias paintedWidth: im.paintedWidth
    property alias paintedHeight: im.paintedHeight
    Image { id: im; anchors.fill: parent; fillMode: Image.PreserveAspectCrop; asynchronous: true; smooth: true; mipmap: true }
}
