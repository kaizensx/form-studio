// CNC toolpaths (form/app/resultgeo.py PathGeometry), one draw: each segment a quad uWidth render pixels wide, as
// wideline.vert draws an edge. Every corner carries the segment's two ends (VERTEX, NORMAL), (side, end) in UV0, its
// operation's colour and, in UV1, the seconds at the segment's end and 1 for a rapid.
VARYING vec4 cpColor;
VARYING vec2 cpT;
VARYING float vSide;
void MAIN()
{
    cpColor = COLOR;
    cpT = UV1;
    vec4 va = VIEW_MATRIX * (MODEL_MATRIX * vec4(VERTEX, 1.0));
    vec4 vb = VIEW_MATRIX * (MODEL_MATRIX * vec4(NORMAL, 1.0));
    va.xyz *= 0.9985;                       // a hair closer to the eye, so a path wins over the stock it cut
    vb.xyz *= 0.9985;
    vec4 ca = PROJECTION_MATRIX * va;
    vec4 cb = PROJECTION_MATRIX * vb;
    float side = UV0.x;
    vec4 c = mix(ca, cb, UV0.y);
    vec2 d = (cb.xy / max(abs(cb.w), 1e-5) - ca.xy / max(abs(ca.w), 1e-5)) * 0.5 * uViewport;
    float len = length(d);
    vec2 dir = len > 1e-4 ? d / len : vec2(1.0, 0.0);
    float hw = 0.5 * uWidth + 1.0;          // a pixel more for the soft edge campath.frag draws
    c.xy += vec2(-dir.y, dir.x) * side * hw / (0.5 * uViewport) * c.w;
    vSide = side * hw;
    POSITION = c;
}
