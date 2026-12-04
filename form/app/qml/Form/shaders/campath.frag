// CNC toolpaths, coloured by operation. Nothing after uNow (seconds) is drawn; the last uTail seconds are at full
// strength and what was cut before them is quieter, so the eye finds the tool. Rapids are faint. Scrubbing moves
// uNow, never the buffer. Full strength across uWidth pixels, one pixel of soft edge each side.
VARYING vec4 cpColor;
VARYING vec2 cpT;
VARYING float vSide;
void MAIN()
{
    if (cpT.x > uNow)
        discard;
    float recent = 1.0 - smoothstep(0.0, uTail, uNow - cpT.x);
    float a = cpT.y > 0.5 ? 0.22 : mix(uPast, 1.0, recent);
    // the strength the four one-pixel passes this replaced reached where two of them overlapped
    a = 1.0 - (1.0 - a) * (1.0 - a);
    a *= clamp(0.5 * uWidth + 0.5 - abs(vSide), 0.0, 1.0);
    if (a < 0.004)
        discard;
    FRAGCOLOR = vec4(cpColor.rgb * a, a);
}
