import QtQuick

// The workspace's room with no part in it: the same Viewport floor seen from the workspace's three-quarter view
// (its lights, its tone curve, its pool of cool light on the floor), the same vignette and the same key light
// (Theme.keyW/keyH/keyK) as Workspace.qml lays over its 3D view. Home stands in it (Main.qml), so Home and the
// workspace are one room and cannot drift apart. Nothing else is painted: no horizon, no blooms, no coloured light.
//
//   keyX, keyY   where the key light falls, in px: the floor's pool is centred under it and the key's pool on it
//   poolPx       how large the floor's pool reads, in px (its radius)
Item {
    id: sr
    property real keyX: width / 2
    property real keyY: height * 0.55
    // how much of the key's own pool shows. In a workspace its middle falls on the part and only its edge lights the
    // floor beside it; with nothing standing in the middle the whole of it would read twice as bright as there, so
    // Home shows the part of it a workspace shows (measured against the workspace: the floor beside the part)
    property real keyShare: 0.3
    // (measured against the workspace at 1600 x 1000: the far wall, the floor beside the part and the foot of the
    // window read within a level or two of the workspace's)
    property real poolPx: Math.max(width, height) * 0.42
    Viewport {
        id: vp; objectName: "studioRoomFloor"
        anchors.fill: parent
        lite: true; interactive: false; showDims: false; showCompanions: false; showOrigin: false; floorGrid: false
        // the floor's origin (the middle of its pool) lands on the key point: across by the free area, up and down by
        // the lift (which does not change the framing)
        target: Qt.vector3d(0, 0, 0)
        insetLeft: Math.max(0, 2 * sr.keyX - width); insetRight: Math.max(0, width - 2 * sr.keyX)
        lift: Math.round(height / 2 - sr.keyY)
        // far enough back that the pool (Viewport's uPoolR, in mm) is poolPx across at the key point
        dist: Math.max(1, groundSpan * 1.1 / Math.max(1, sr.poolPx) * Math.max(1, height) / (2 * Math.tan(13 * Math.PI / 180)) / Math.max(1, fitK))
    }
    // the corners of the room fall away (as over the workspace's view)
    Room { anchors.fill: parent; wall: false; poolK: 0 }
    // the key light at rest, as it falls in the workspace
    Room { anchors.fill: parent; wall: false; vignetteK: 0; breathe: false
        poolX: sr.keyX / Math.max(1, sr.width); poolY: sr.keyY / Math.max(1, sr.height)
        poolW: Theme.keyW; poolH: Theme.keyH; poolK: Theme.keyK * sr.keyShare }
}
