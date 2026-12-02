// An overlay line (OverLine: an arrow, a bend line, a traced path) as one quad a segment, uWidth render pixels wide
// (WideLineGeometry, like wideline.vert), drawn at the front of the depth range as overlay.vert does: uDepth orders
// overlays among themselves (larger = further back). One draw a line, where several one-pixel passes were drawn.
VARYING vec3 wpos;
VARYING float vSide;
VARYING float vAlong;
void MAIN()
{
    vec4 wa = MODEL_MATRIX * vec4(VERTEX, 1.0);
    vec4 wb = MODEL_MATRIX * vec4(NORMAL, 1.0);
    vec4 ca = PROJECTION_MATRIX * (VIEW_MATRIX * wa);
    vec4 cb = PROJECTION_MATRIX * (VIEW_MATRIX * wb);
    float e = UV0.y;
    float side = UV0.x;
    vec4 c = mix(ca, cb, e);
    wpos = mix(wa.xyz, wb.xyz, e);
    vec2 sa = ca.xy / max(abs(ca.w), 1e-5) * 0.5 * uViewport;
    vec2 sb = cb.xy / max(abs(cb.w), 1e-5) * 0.5 * uViewport;
    vec2 d = sb - sa;
    float len = length(d);
    vec2 dir = len > 1e-4 ? d / len : vec2(1.0, 0.0);
    vec2 across = vec2(-dir.y, dir.x);
    float hw = 0.5 * uWidth + 1.0;
    c.xy += across * side * hw / (0.5 * uViewport) * c.w;
    vSide = side * hw;
    vAlong = e * len;
    c.z = (0.0005 + uDepth) * c.w;
    POSITION = c;
}
