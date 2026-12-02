// The part: matte clay, cut by the section plane. Back faces are the cut and read as solid datum colour, hatched.
// With an analysis map on (uMap → 1) the base colour comes from the mesh's vertex colours instead of uColor.
// uRim lights the silhouette of a selected or hovered feature (black = none). It is never added to a map:
// analysis colours are shown as the engine computed them. Compare cuts it at a vertical line on screen (uWipe).
void MAIN()
{
    if (uClip > 0.5 && dot(VAR_WORLD_POSITION, uClipN) > uClipD)
        discard;
    // Compare's wipe line (uWipe: its x in render pixels, below zero = off): this side keeps what is left of it
    // (uWipeSide > 0) or right of it
    if (uWipe >= 0.0 && (FRAGCOORD.x - uWipe) * uWipeSide > 0.0)
        discard;
    BASE_COLOR = vec4(mix(uColor.rgb, VAR_COLOR.rgb, uMap), 1.0);
    ROUGHNESS = 0.76;
    METALNESS = 0.0;
    vec3 n = normalize(NORMAL);
    float edge = 1.0 - clamp(abs(dot(n, normalize(VIEW_VECTOR))), 0.0, 1.0);
    // studio ambient, as a white room gives it: a little from everywhere, more from the floor that bounces the key
    // back up. The lights all come from above, so without it a face that looks down (the view from below) is black.
    // Scene space is Y-up: n.y = -1 faces the floor.
    float down = clamp(-n.y, 0.0, 1.0);
    vec3 ambient = BASE_COLOR.rgb * (0.06 + 0.34 * down * down);
    // a soft sheen at grazing angles, as a studio's walls give a satin surface (never on an analysis map)
    vec3 sheen = BASE_COLOR.rgb * 0.05 * pow(edge, 3.0) * (1.0 - uMap);
    EMISSIVE_COLOR = ambient + sheen + uGlow.rgb + uRim.rgb * pow(edge, 2.6) * (1.0 - uMap);
    // wave M's shading presets (Store.shading), never on an analysis map: uShade 1 clay (a matcap lit from the eye:
    // a key from the upper left of the view, a soft fill and a rim, no shadow or reflection), 2 technical (flat
    // uFlat with a faint tone by facing so faces still part), 4 silhouette (uFlat alone). 0 is the studio above;
    // X-ray (3) is the ghost below with every edge drawn by the Viewport.
    if (uShade > 0.5 && uShade < 1.5) {
        vec3 vn = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
        float key = clamp(dot(vn, normalize(vec3(-0.45, 0.6, 0.66))) * 0.5 + 0.5, 0.0, 1.0);
        float rim = pow(1.0 - clamp(vn.z, 0.0, 1.0), 2.4);
        vec3 c = uColor.rgb;
        EMISSIVE_COLOR = c * (0.4 + 0.6 * key) + vec3(0.07) * rim + uGlow.rgb + uRim.rgb * pow(edge, 2.6);
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        SPECULAR_AMOUNT = 0.0;
    } else if (uShade > 1.5 && uShade < 2.5) {
        vec3 vn = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
        EMISSIVE_COLOR = uFlat.rgb * (0.94 + 0.06 * clamp(vn.z, 0.0, 1.0)) + uGlow.rgb * 2.0;
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        SPECULAR_AMOUNT = 0.0;
    } else if (uShade > 4.5) {
        // a matcap from the library (Matcaps.js; uShade = 5 + its index, uFlat its base colour): lit from the eye, so
        // it is the same from every side and only the form changes it. Per matcap: how far the light wraps round,
        // the highlight's strength and tightness, the rim's colour; the metals reflect a studio instead (a softbox
        // above a dark floor, their horizon at the view's), which shows flatness and continuity across blends.
        vec3 vn = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
        int mi = int(uShade - 5.0 + 0.5);
        vec3 base = uFlat.rgb;
        float specK = 0.4; float specP = 40.0; float wrap = 0.3; float metal = 0.0;
        vec3 rimC = vec3(0.10, 0.10, 0.11);
        if (mi == 1) { specK = 0.9; specP = 70.0; wrap = 0.1; rimC = vec3(0.05, 0.07, 0.10); }
        else if (mi == 2) { specK = 0.55; specP = 28.0; wrap = 0.5; rimC = base * 0.35; }
        else if (mi == 3) { specK = 0.35; specP = 22.0; wrap = 0.6; rimC = vec3(0.10, 0.20, 0.14); }
        else if (mi == 4) { metal = 1.0; }
        else if (mi == 5) { specK = 0.0; specP = 12.0; wrap = 0.25; rimC = vec3(0.06, 0.06, 0.07); }
        else if (mi == 6) { metal = 1.0; }
        vec3 L = normalize(vec3(-0.45, 0.6, 0.66));
        vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
        float d = clamp((dot(vn, L) + wrap) / (1.0 + wrap), 0.0, 1.0);
        float sp = specK * pow(clamp(dot(vn, H), 0.0, 1.0), specP);
        float rim = pow(1.0 - clamp(vn.z, 0.0, 1.0), 2.2);
        vec3 c = base * (0.16 + 0.84 * d) + vec3(sp) + rimC * rim;
        if (metal > 0.5) {
            vec3 sky = mix(base * 1.2, vec3(1.0), 0.35);
            vec3 floorC = base * 0.16;
            c = mix(floorC, sky, smoothstep(-0.2, 0.35, vn.y)) + vec3(0.85) * pow(clamp(dot(vn, H), 0.0, 1.0), 90.0) + base * 0.25 * rim;
        }
        EMISSIVE_COLOR = c + uGlow.rgb + uRim.rgb * pow(edge, 2.6);
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        SPECULAR_AMOUNT = 0.0;
    } else if (uShade > 3.5) {
        // silhouette: one ink laid on the paper, not a black block. It is flat (the outline is the point), lifts a
        // breath on faces that look up, as ink thins where the brush leaves the page, and gives way to the paper only
        // at grazing angles, so the outline of a curved part is soft. The mix is in linear light, where a few per cent
        // of paper is already a visible lift: the shares are small on purpose. Paper: the stage's (light or slate).
        vec3 vn = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
        vec3 paper = uFilmic > 0.5 ? vec3(0.018, 0.020, 0.024) : vec3(0.80, 0.78, 0.74);
        float lift = 0.003 * clamp(n.y, 0.0, 1.0);
        float soft = 0.5 * smoothstep(0.84, 1.0, 1.0 - clamp(abs(vn.z), 0.0, 1.0));   // only within about 10° of edge-on
        EMISSIVE_COLOR = mix(uFlat.rgb, paper, clamp(lift + soft, 0.0, 1.0)) + uGlow.rgb;
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        SPECULAR_AMOUNT = 0.0;
    }
    // zebra (uZebra: the number of stripes; 0 = off): light bars reflected in the surface. The phase is the angle of
    // the reflected view above the view's horizon, as form/analysis.py zebra_field computes it, from the normal the
    // map's mesh carries (the B-rep's own). The band's edge is smoothed over one pixel's change of phase.
    if (uZebra > 0.5) {
        vec3 v = normalize(CAMERA_POSITION - VAR_WORLD_POSITION);     // towards the eye
        vec3 r = 2.0 * dot(n, v) * n - v;
        vec3 up = normalize(vec3(VIEW_MATRIX[0][1], VIEW_MATRIX[1][1], VIEW_MATRIX[2][1]));
        float ph = acos(clamp(dot(r, up), -1.0, 1.0)) / 3.14159265 * uZebra;
        float t = 0.5 + 0.5 * cos(6.2831853 * ph);
        float w = max(fwidth(t), 1e-4);
        float band = smoothstep(0.5 - w, 0.5 + w, t);
        EMISSIVE_COLOR = mix(vec3(0.011, 0.011, 0.012), vec3(0.84, 0.83, 0.79), band);
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        SPECULAR_AMOUNT = 0.0;
    }
    // a ghost (uGhost → 1: a sketch is open on the part): the clay thinned to a veil, firmer where the surface turns
    // away from the eye, so the silhouette still reads. The material blends it after a depth pass of its own
    // (Viewport.qml), so only the nearest surface is drawn; its own light is halved, so no face burns out.
    // (a veil has no inside: its back faces would draw the section's cap through it)
    if (uGhost > 0.5 && !gl_FrontFacing)
        discard;
    if (uGhost > 0.0 && uShade > 2.5 && uShade < 3.5) {
        // X-ray: a cool tinted glass, not washed-out clay. On paper it is a slate veil (it darkens the page), in the
        // dark room a pale one; nearly clear where it faces the eye and firm where it turns away, so the form reads
        // from its own outline and the edges drawn through it stay crisp over a quiet field
        vec3 tint = uFilmic > 0.5 ? vec3(0.42, 0.50, 0.58) : vec3(0.10, 0.14, 0.19);
        EMISSIVE_COLOR = tint + uGlow.rgb;
        BASE_COLOR = vec4(0.0, 0.0, 0.0, mix(1.0, 0.07 + 0.5 * pow(edge, 1.8), uGhost));
        SPECULAR_AMOUNT = 0.0;
    } else if (uGhost > 0.0) {
        BASE_COLOR.a = mix(1.0, 0.2 + 0.4 * pow(edge, 1.6), uGhost);
        EMISSIVE_COLOR *= mix(1.0, 0.5, uGhost);
    }
    if (!gl_FrontFacing) {
        // the section's cap: what the cut opens is solid material, drawn flat in the datum's green with a drafting
        // hatch at 45 degrees (9 render pixels apart, about 2 wide, their edges smoothed), as a drawing hatches a cut
        BASE_COLOR = vec4(0.0, 0.0, 0.0, 1.0);
        float hd = fract((FRAGCOORD.x - FRAGCOORD.y) / 9.0);
        float hl = 1.0 - smoothstep(0.06, 0.16, min(hd, 1.0 - hd));
        EMISSIVE_COLOR = vec3(0.36, 0.56, 0.49) * (1.0 - 0.38 * hl);
        ROUGHNESS = 1.0;
    }
}
// The lit colour is dithered before it is written (uDither: how many 8-bit steps): a smooth face lit across a few
// steps is otherwise drawn as bands. The noise is fixed to the pixels, so a still view is not redrawn for it. The
// colour here is linear and the step is one of the display's, so it is scaled by the display curve's slope at this
// tone; it is centred (two samples, triangular), so the tone is kept.
float pixelHash(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
void POST_PROCESS()
{
    COLOR_SUM = vec4(DIFFUSE.rgb + SPECULAR + EMISSIVE, DIFFUSE.a);
    vec3 x = max(COLOR_SUM.rgb, vec3(1e-4));
    // how far one display step is in linear light at this tone: the display's gamma, and in the dark room the
    // filmic curve before it (uFilmic), which flattens the bright tones
    vec3 step1 = 2.2 * pow(x, vec3(0.545));
    if (uFilmic > 0.5) {
        vec3 num = x * (x + 0.0245786) - 0.000090537;
        vec3 den = x * (0.983729 * x + 0.432951) + 0.238081;
        vec3 f = num / den;
        vec3 df = ((2.0 * x + 0.0245786) * den - num * (1.967458 * x + 0.432951)) / (den * den);
        step1 = min(2.2 * pow(max(f, vec3(1e-4)), vec3(0.545)) / max(df, vec3(0.03)), vec3(12.0));
    }
    float n = pixelHash(gl_FragCoord.xy) + pixelHash(gl_FragCoord.xy + vec2(37.0, 17.0)) - 1.0;
    COLOR_SUM.rgb += n * uDither / 255.0 * step1;
}
