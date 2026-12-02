#version 440
// A layer cut to a rounded rectangle (RoundClip.qml): the picture inside, nothing outside, and the edge
// antialiased over one device pixel, worked out from the corner's exact distance (no mask texture, no steps).
// Built into round.frag.qsb (see the note at the top of RoundClip.qml); the .qsb is what the app loads.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;           // this item, in item px
    float radiusTop;     // the top corners' radius, item px
    float radiusBottom;  // the bottom corners' radius, item px
    float aa;            // one device pixel, in item px (1 / devicePixelRatio)
};
layout(binding = 1) uniform sampler2D source;
void main()
{
    vec2 h = size * 0.5;
    vec2 p = qt_TexCoord0 * size - h;
    float r = clamp(p.y < 0.0 ? radiusTop : radiusBottom, 0.0, min(h.x, h.y));
    vec2 q = abs(p) - (h - vec2(r));
    float d = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;    // < 0 inside
    float m = clamp(0.5 - d / max(aa, 1e-4), 0.0, 1.0);
    fragColor = texture(source, qt_TexCoord0) * (m * qt_Opacity);
}
