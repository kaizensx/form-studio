import QtQuick
import QtQuick3D

// A familiar object beside the part, at true scale, so a size reads at a glance: a bank card (ISO/IEC 7810 ID-1,
// 85.60 x 53.98 x 0.76 mm), a coin (Ø 23.25 x 2.33 mm, the size of a one-euro coin), an AA cell (Ø 14.5 x 50.5 mm)
// or an adult hand lying flat, palm down (about 19 cm from wrist to fingertip, 8.4 cm across the palm), drawn here
// from boxes, cylinders and spheres: a plain stand-in for scale, not anatomy.
// Our own primitives, matte, in the part's clay at a lower contrast, standing on the floor just right of the part's
// box. Never part of the design, its checks or its exports; not pickable. In the viewport's Z-up node (design mm).
//     ScaleObject { kind: Feel.scaleObject; lo: vp.dimLo; hi: vp.dimHi }
Node {
    id: so
    property string kind: ""                   // "" | card | coin | aa
    property vector3d lo: Qt.vector3d(0, 0, 0)
    property vector3d hi: Qt.vector3d(0, 0, 0)
    readonly property real gap: Math.max(6, (hi.x - lo.x) * 0.12)
    readonly property var size: kind === "card" ? [85.6, 53.98, 0.76] : kind === "coin" ? [23.25, 23.25, 2.33] : kind === "aa" ? [50.5, 14.5, 14.5] : kind === "hand" ? [104, 190, 28] : [0, 0, 0]
    visible: kind !== ""
    // in front of the part by its left end; the hand, being long, lies beside its left side instead, along it
    position: kind === "hand" ? Qt.vector3d(lo.x - gap - size[0] / 2, (lo.y + hi.y) / 2, lo.z)
                              : Qt.vector3d(lo.x + size[0] / 2, lo.y - gap - size[1] / 2, lo.z)
    PrincipledMaterial { id: mat; baseColor: Qt.tint(Theme.clay, Theme.alpha(Theme.benchGround, 0.42)); roughness: 0.92; specularAmount: 0.15 }
    // the card: a thin slab with its bottom on the floor
    Model { visible: so.kind === "card"; source: "#Cube"; pickable: false; castsShadows: true; receivesShadows: true
        scale: Qt.vector3d(0.856, 0.5398, 0.0076); position: Qt.vector3d(0, 0, 0.38); materials: [mat] }
    // the coin: a short cylinder standing flat (Qt's #Cylinder runs along its Y axis, 100 units tall and wide)
    Model { visible: so.kind === "coin"; source: "#Cylinder"; pickable: false; castsShadows: true; receivesShadows: true
        eulerRotation.x: 90; scale: Qt.vector3d(0.2325, 0.0233, 0.2325); position: Qt.vector3d(0, 0, 1.165); materials: [mat] }
    // the cell: lying on its side along X, with its button at the + end
    Node { visible: so.kind === "aa"; position: Qt.vector3d(0, 0, 7.25)
        Model { source: "#Cylinder"; pickable: false; castsShadows: true; receivesShadows: true
            eulerRotation.z: 90; scale: Qt.vector3d(0.145, 0.494, 0.145); position: Qt.vector3d(-0.6, 0, 0); materials: [mat] }
        Model { source: "#Cylinder"; pickable: false; castsShadows: true; receivesShadows: true
            eulerRotation.z: 90; scale: Qt.vector3d(0.055, 0.012, 0.055); position: Qt.vector3d(24.65, 0, 0); materials: [mat] } }
    // the hand: a palm, four fingers and a thumb, fingers pointing away from the viewer (+Y); #Cylinder runs along Y
    Node { visible: so.kind === "hand"
        Model { source: "#Cube"; pickable: false; castsShadows: true; receivesShadows: true          // the palm, 84 x 95 x 26
            scale: Qt.vector3d(0.84, 0.95, 0.26); position: Qt.vector3d(-6, -47.5, 13); materials: [mat] }
        Repeater3D {
            model: [{ x: -36, len: 62, d: 16 }, { x: -16, len: 77, d: 18 }, { x: 4, len: 82, d: 19 }, { x: 24, len: 75, d: 18 }]
            Node { required property var modelData
                position: Qt.vector3d(modelData.x + modelData.d / 2 - 6, 0, modelData.d / 2)
                Model { source: "#Cylinder"; pickable: false; castsShadows: true; receivesShadows: true
                    scale: Qt.vector3d(parent.modelData.d / 100, parent.modelData.len / 100, parent.modelData.d / 100)
                    position: Qt.vector3d(0, parent.modelData.len / 2, 0); materials: [mat] }
                Model { source: "#Sphere"; pickable: false; castsShadows: true; receivesShadows: true
                    scale: Qt.vector3d(parent.modelData.d / 100, parent.modelData.d / 100, parent.modelData.d / 100)
                    position: Qt.vector3d(0, parent.modelData.len, 0); materials: [mat] } } }
        Node { position: Qt.vector3d(-48, -62, 10.5); eulerRotation.z: 38                // the thumb, out to the side away from the part
            Model { source: "#Cylinder"; pickable: false; castsShadows: true; receivesShadows: true
                scale: Qt.vector3d(0.21, 0.6, 0.21); position: Qt.vector3d(0, 30, 0); materials: [mat] }
            Model { source: "#Sphere"; pickable: false; castsShadows: true; receivesShadows: true
                scale: Qt.vector3d(0.21, 0.21, 0.21); position: Qt.vector3d(0, 60, 0); materials: [mat] } }
    }
}
