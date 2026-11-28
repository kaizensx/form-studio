// A wide edge (wideline.vert): full colour across uWidth pixels with one pixel of soft edge each side, cut by the
// section plane and Compare's wipe line like wipeline.frag. uDash > 0 dashes it every uDash pixels along its length
// (Technical's hidden edges).
VARYING vec3 wpos;
VARYING float vSide;
VARYING float vAlong;
void MAIN()
{
    if (uClip > 0.5 && dot(wpos, uClipN) > uClipD)
        discard;
    if (uWipe >= 0.0 && (FRAGCOORD.x - uWipe) * uWipeSide > 0.0)
        discard;
    if (uDash > 0.0 && fract(vAlong / uDash) > 0.56)
        discard;
    float cover = clamp(0.5 * uWidth + 0.5 - abs(vSide), 0.0, 1.0);
    float a = uColor.a * cover;
    if (a < 0.004)
        discard;
    FRAGCOLOR = vec4(uColor.rgb * a, a);
}
