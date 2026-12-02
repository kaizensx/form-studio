// An edge as a quad uWidth render pixels wide (WideLineGeometry): each corner carries the segment's two ends
// (VERTEX, NORMAL) and (side, end) in UV0. Both ends are projected, the corner is pushed sideways on screen by half the
// width (plus a pixel for the soft edge wideline.frag draws), so the line is the same width at any distance and in
// either camera. uViewport is the render target in pixels. uNear > 0.5 puts it at the near plane, so the hidden
// edges of Technical and X-ray are drawn through the part (the depth of what covers them is not asked).
VARYING vec3 wpos;
VARYING float vSide;
VARYING float vAlong;
void MAIN()
{
    vec4 wa = MODEL_MATRIX * vec4(VERTEX, 1.0);
    vec4 wb = MODEL_MATRIX * vec4(NORMAL, 1.0);
    vec4 va = VIEW_MATRIX * wa;
    vec4 vb = VIEW_MATRIX * wb;
    va.xyz *= 0.9985;                      // a hair closer to the eye, so a line wins over the face it lies on
    vb.xyz *= 0.9985;
    vec4 ca = PROJECTION_MATRIX * va;
    vec4 cb = PROJECTION_MATRIX * vb;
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
    if (uNear > 0.5)
        c.z = mix(NEAR_CLIP_VALUE, 1.0, 0.0005) * c.w;
    POSITION = c;
}
