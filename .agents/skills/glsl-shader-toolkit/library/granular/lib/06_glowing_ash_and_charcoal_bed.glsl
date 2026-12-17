#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// 06 — Glowing Ash & Charcoal Bed
// Shallow hearth/brazier mound of fractured cubic-checkered hardwood charcoal
// chunks partially buried in fluffy powdery white-gray wood ash, with
// sheltered incandescent blackbody ember crevices illuminating adjacent ash.
// ============================================================================

const float PI = 3.14159265359;
const float MAX_DIST = 18.0;

// --- Hashing & Procedural Noise ---

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * noise3(p);
        p = p * 2.04 + vec3(13.7, 29.3, 7.1);
        a *= 0.5;
    }
    return v;
}

// --- SDF Primitives & Operators ---

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

// --- Cubic-Checkered Hardwood Charcoal Chunk SDF ---
// Returns vec2(sdf, crackMask) where crackMask in [0,1] peaks inside
// deep shrinkage fissures ("alligatoring" checks typical of oak charcoal).
vec2 sdCharcoalChunk(vec3 p, vec3 center, vec3 halfSize, vec3 angles, float seed) {
    vec3 q = p - center;
    // Fast bounding sphere cull before trig/noise
    float boundR = length(halfSize) + 0.09;
    float distBound = length(q) - boundR;
    if (distBound > 0.22) {
        return vec2(distBound, 0.0);
    }

    // Orient chunk in 3D
    q.xz = rot2(angles.y) * q.xz;
    q.xy = rot2(angles.z) * q.xy;
    q.yz = rot2(angles.x) * q.yz;

    // Slight natural log-split taper & gentle bow along wood fiber (x axis)
    float along = clamp(q.x / max(halfSize.x, 0.05), -1.0, 1.0);
    q.y += 0.018 * sin(along * 2.6 + seed * 6.28);
    vec3 hs = halfSize;
    hs.yz *= (1.0 - 0.14 * along * along + 0.08 * sin(along * 3.1 + seed * 4.0));

    // Base fractured prism
    float d = sdRoundBox(q, hs, 0.014);

    // Chipped/fractured angular facets so chunks look hand-broken
    float chip = (noise3(q * 6.5 + vec3(seed * 19.3, seed * 7.1, seed * 11.7)) - 0.5) * 0.036;
    // Diagonal shear cleave on ends
    float cleave = dot(q, normalize(vec3(0.75, 0.45, -0.48))) - (hs.x * 0.92 + 0.02);
    d = max(d, cleave - 0.035);
    d += chip;

    // Cubic-checkered wood charcoal fissures:
    // Transverse checks (across grain, x) + longitudinal splits (along grain, y/z)
    vec3 warp = vec3(
        noise3(q * 11.0 + seed * 5.0) - 0.5,
        noise3(q * 11.0 + seed * 5.0 + 17.3) - 0.5,
        noise3(q * 11.0 + seed * 5.0 + 41.7) - 0.5
    ) * 0.022;
    vec3 cq = q + warp;

    // Scale grid for rectangular/cubic charcoal alligatoring
    vec3 cellFreq = vec3(19.0, 23.0, 23.0);
    vec3 g = abs(fract(cq * cellFreq + vec3(seed * 3.1, seed * 5.7, seed * 2.3)) - 0.5);

    // Sharp V-groove fissures along all three axes
    float tx = 1.0 - smoothstep(0.0, 0.11, g.x); // transverse cross-grain cracks
    float ty = 1.0 - smoothstep(0.0, 0.095, g.y);
    float tz = 1.0 - smoothstep(0.0, 0.095, g.z);

    // Dominant crack network
    float crack = max(tx, max(ty, tz) * 0.88);
    // Secondary finer hairline checks
    vec3 g2 = abs(fract(cq * cellFreq * 2.1 + 0.37) - 0.5);
    float fineCrack = 1.0 - smoothstep(0.0, 0.075, min(g2.x, min(g2.y, g2.z)));

    // Subtle wood-fiber striation along x
    float grain = (noise3(vec3(q.x * 9.0, q.y * 42.0, q.z * 42.0) + seed * 13.0) - 0.5) * 0.0045;

    // Carve cracks inward into the charcoal SDF
    float crackDepth = crack * 0.0145 + fineCrack * 0.0042;
    d += crackDepth + grain;

    return vec2(d, clamp(crack + fineCrack * 0.45, 0.0, 1.0));
}

// --- Powdery Wood Ash Mound SDF ---
float mapAshMound(vec3 p) {
    vec2 xz = p.xz;
    // Slight organic elliptical asymmetry
    vec2 q = vec2(xz.x * 0.94, xz.y * 1.05);
    float r = length(q);

    // Angular modulation of the hearth mound footprint
    float ang = atan(q.y, q.x);
    float rimWarp = 0.12 * sin(ang * 2.0 + 0.6)
                  + 0.07 * cos(ang * 3.0 - 1.1)
                  + 0.05 * sin(ang * 5.0 + 2.3);
    float rEff = max(0.0, r + rimWarp * smoothstep(0.18, 1.15, r));

    // Shallow brazier mound profile (broad, grounded, tapering smoothly to y=0)
    float mound = 0.34 * exp(-rEff * rEff * 1.12);
    // Gentle recessed central ember crater where chunks nestle
    float crater = 0.085 * exp(-rEff * rEff * 4.4);
    mound -= crater;

    // Soft blown-ash drifts & powdery ridges
    float drift = (fbm2(xz * 1.85 + vec2(2.4, -1.7)) - 0.46) * 0.115 * exp(-rEff * rEff * 0.82);
    // Fine flocculent powdery ash clumps
    float powder = (fbm2(xz * 8.5 + vec2(-5.2, 3.8)) - 0.5) * 0.022 * smoothstep(1.65, 0.25, rEff);
    // Subtle micro-crumbly surface roughness
    float crumb = (noise3(p * 26.0) - 0.5) * 0.0065 * smoothstep(1.55, 0.35, rEff);

    // Low feathered ash apron tapering cleanly into the studio bench
    float footprint = smoothstep(1.58, 0.52, rEff);
    float h = max(0.0, (mound + drift + powder + crumb) * footprint);

    // Subtle scattered ash-puff rim around the perimeter
    float skirt = smoothstep(1.75, 1.08, rEff) * smoothstep(0.85, 1.32, rEff);
    h += skirt * max(0.0, fbm2(xz * 4.2 + 9.1) - 0.42) * 0.032;

    // True 3D vertical distance scaled conservatively for Lipschitz safety
    return (p.y - h) * 0.82;
}

// --- Full Charcoal Bed (Hero Chunks + Buried Ember Nuggets) ---
// Returns vec3(dCharcoal, crackMask, chunkId)
vec3 mapCharcoalBed(vec3 p) {
    float d = 1e5;
    float crack = 0.0;
    float id = 0.0;

    // Bounding cull for the whole hearth
    float hearthBound = length(p - vec3(0.0, 0.18, 0.0)) - 1.72;
    if (hearthBound > 0.35) {
        return vec3(hearthBound, 0.0, 0.0);
    }

    vec2 c;

    // 1. Central hero bridge log — spans over the hottest sheltered ember cave
    c = sdCharcoalChunk(p, vec3(-0.08, 0.28, 0.04), vec3(0.30, 0.095, 0.105), vec3(0.18, 0.42, -0.14), 1.13);
    if (c.x < d) { d = c.x; crack = c.y; id = 1.0; }

    // 2. Right-center propped hardwood billet — creates deep glowing notch with #1
    c = sdCharcoalChunk(p, vec3(0.24, 0.25, -0.12), vec3(0.26, 0.09, 0.10), vec3(-0.22, -0.78, 0.26), 2.37);
    if (c.x < d) { d = c.x; crack = c.y; id = 2.0; }

    // 3. Front-left thick cubic-fractured oak chunk — half-buried in powdery ash
    c = sdCharcoalChunk(p, vec3(-0.34, 0.21, 0.28), vec3(0.22, 0.095, 0.115), vec3(0.28, 1.12, 0.16), 3.71);
    if (c.x < d) { d = c.x; crack = c.y; id = 3.0; }

    // 4. Back-center charred split log — frames the silhouette and shelters core
    c = sdCharcoalChunk(p, vec3(-0.02, 0.27, -0.34), vec3(0.29, 0.088, 0.098), vec3(-0.15, 0.16, -0.22), 4.59);
    if (c.x < d) { d = c.x; crack = c.y; id = 4.0; }

    // 5. Front-right angular chunk — tilted toward viewer, catches key light
    c = sdCharcoalChunk(p, vec3(0.32, 0.19, 0.27), vec3(0.21, 0.082, 0.096), vec3(0.34, -0.45, -0.19), 5.23);
    if (c.x < d) { d = c.x; crack = c.y; id = 5.0; }

    // 6. Deep core coal nestled beneath #1 and #2 — intensely incandescent
    c = sdCharcoalChunk(p, vec3(0.08, 0.17, 0.14), vec3(0.16, 0.075, 0.088), vec3(-0.31, 0.92, 0.11), 6.41);
    if (c.x < d) { d = c.x; crack = c.y; id = 6.0; }

    // 7. Far-left half-submerged charcoal block
    c = sdCharcoalChunk(p, vec3(-0.62, 0.14, -0.06), vec3(0.19, 0.078, 0.095), vec3(0.14, -1.05, 0.24), 7.83);
    if (c.x < d) { d = c.x; crack = c.y; id = 7.0; }

    // 8. Back-left fractured stump
    c = sdCharcoalChunk(p, vec3(-0.42, 0.19, -0.42), vec3(0.18, 0.082, 0.090), vec3(-0.26, 0.68, -0.18), 8.19);
    if (c.x < d) { d = c.x; crack = c.y; id = 8.0; }

    // 9. Far-right shoulder chunk partially veiled by ash drift
    c = sdCharcoalChunk(p, vec3(0.64, 0.13, 0.02), vec3(0.18, 0.074, 0.088), vec3(0.21, 0.52, -0.25), 9.47);
    if (c.x < d) { d = c.x; crack = c.y; id = 9.0; }

    // 10. Front-center low ember chunk bridging into ash apron
    c = sdCharcoalChunk(p, vec3(-0.02, 0.13, 0.54), vec3(0.16, 0.066, 0.078), vec3(0.19, -0.24, 0.12), 10.63);
    if (c.x < d) { d = c.x; crack = c.y; id = 10.0; }

    // 11. Back-right buried billet
    c = sdCharcoalChunk(p, vec3(0.46, 0.16, -0.45), vec3(0.19, 0.075, 0.085), vec3(-0.18, -1.22, 0.15), 11.29);
    if (c.x < d) { d = c.x; crack = c.y; id = 11.0; }

    // 12. Fallen small charcoal nugget resting on front-left ash skirt
    c = sdCharcoalChunk(p, vec3(-0.78, 0.055, 0.56), vec3(0.088, 0.048, 0.056), vec3(0.22, 0.85, -0.14), 12.77);
    if (c.x < d) { d = c.x; crack = c.y; id = 12.0; }

    // 13. Fallen small charcoal nugget resting on front-right bench edge
    c = sdCharcoalChunk(p, vec3(0.84, 0.046, 0.48), vec3(0.074, 0.042, 0.052), vec3(-0.16, -0.62, 0.21), 13.51);
    if (c.x < d) { d = c.x; crack = c.y; id = 13.0; }

    // 14. Interstitial smaller glowing coals packed inside the central hearth pocket
    float rXZ = length(p.xz);
    if (rXZ < 1.05 && p.y < 0.42) {
        vec2 cell = floor(p.xz * 4.2);
        vec2 f = fract(p.xz * 4.2) - 0.5;
        float hCell = hash12(cell + 31.7);
        if (hCell > 0.28) {
            vec2 jitter = (vec2(hash12(cell + 1.3), hash12(cell + 7.9)) - 0.5) * 0.42;
            vec3 localP = vec3((f.x - jitter.x) / 4.2, p.y - (0.14 + 0.08 * hCell) * exp(-rXZ * rXZ * 1.4), (f.y - jitter.y) / 4.2);
            localP.xz = rot2(hCell * 6.283) * localP.xz;
            localP.xy = rot2((hCell - 0.5) * 0.7) * localP.xy;
            vec3 hs = vec3(0.052, 0.036, 0.044) * (0.78 + 0.42 * hash12(cell + 19.1));
            float dn = sdRoundBox(localP, hs, 0.008);
            // Micro-check cracks on small coals
            vec3 cg = abs(fract(localP * 32.0 + hCell * 5.0) - 0.5);
            float nCrack = 1.0 - smoothstep(0.0, 0.12, min(cg.x, min(cg.y, cg.z)));
            dn += nCrack * 0.0045;
            if (dn < d) {
                d = dn;
                crack = nCrack;
                id = 20.0 + hCell;
            }
        }
    }

    return vec3(d, crack, id);
}

// --- Combined Hero SDF (Ash Mound + Charcoal Bed) ---
float mapHero(vec3 p) {
    float dAsh = mapAshMound(p);
    vec3 ch = mapCharcoalBed(p);
    // Soft powdery tuck where ash banks up against charcoal chunks
    return smin(dAsh, ch.x, 0.016);
}

// --- Full Scene SDF (Bench at y = 0 + Hero) ---
float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// --- Unit-Weight Tetrahedral Normal (QA Contract Rule 1) ---
vec3 calcHeroNormal(vec3 p) {
    const float h = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// --- Clean Hero-Only Soft Shadow (QA Contract Rule 3) ---
float calcSoftShadow(vec3 p, vec3 N, vec3 L) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    const float k = 14.0;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0008) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 4.5) break;
    }
    return clamp(res, 0.0, 1.0);
}

// --- Multi-Scale Ambient Occlusion ---
float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i) * float(i) * 0.45;
        float d = mapScene(p + N * h);
        occ += max(0.0, h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.06, 1.0);
}

// --- Physical Blackbody Ember Color Ramp ---
// temp in [0..1.5]: 0 = dark carbon, 0.3 = cherry red, 0.7 = fiery orange,
// 1.1+ = fanned incandescent yellow-orange
vec3 blackbodyColor(float temp) {
    float t = clamp(temp, 0.0, 1.45);
    vec3 c0 = vec3(0.0);
    vec3 c1 = vec3(0.42, 0.015, 0.002);  // deep cherry red (~950K)
    vec3 c2 = vec3(1.15, 0.11, 0.008);   // glowing crimson-red (~1250K)
    vec3 c3 = vec3(1.85, 0.52, 0.045);   // hot ember orange (~1550K)
    vec3 c4 = vec3(2.45, 1.38, 0.24);    // fanned golden-orange (~1950K)
    vec3 c5 = vec3(2.90, 2.35, 1.15);    // bright yellow-white core (~2400K)

    vec3 col = mix(c0, c1, smoothstep(0.02, 0.22, t));
    col = mix(col, c2, smoothstep(0.20, 0.46, t));
    col = mix(col, c3, smoothstep(0.42, 0.74, t));
    col = mix(col, c4, smoothstep(0.70, 1.06, t));
    col = mix(col, c5, smoothstep(1.02, 1.42, t));
    return col;
}

// --- Volumetric Sheltered Ember Heat Field ---
// Evaluates how hot a point p in the hearth is, driven by:
// - radial hearth core proximity
// - sheltered crevice / pocket occlusion (ao + ash-charcoal seam + cubic cracks)
// - slow convective breathing draft (uTime)
// - fanning intensity (uOpen 0..1)
float evalEmberHeat(vec3 p, vec3 N, float ao, float dAsh, float dChar, float crackMask, float isCharcoal) {
    float fan = clamp(uOpen, 0.0, 1.0);
    float r = length(p.xz * vec2(0.95, 1.05));

    // Hearth core radius expands gently as uOpen fans the bed hotter
    float coreRadius = mix(0.68, 0.92, fan);
    float coreZone = smoothstep(coreRadius + 0.24, 0.14, r);

    // Convective breathing wave across the coal bed (gentle oxygen draft)
    float breath1 = 0.5 + 0.5 * sin(uTime * 0.95 + p.x * 2.8 - p.z * 2.1 + fbm2(p.xz * 2.3) * 3.5);
    float breath2 = 0.5 + 0.5 * sin(uTime * 1.65 - p.x * 3.6 + p.z * 3.1 + 1.4);
    float breath = mix(0.78, 1.14, 0.65 * breath1 + 0.35 * breath2);

    // Sheltered crevices: low AO, undersides (low N.y), and deep seams between ash & charcoal
    float shelter = smoothstep(0.86, 0.22, ao);
    float underside = smoothstep(0.55, -0.35, N.y);
    float seam = exp(-abs(dAsh - dChar) * 26.0);

    // Cubic-checkered charcoal cracks glow strongly when inside the hot core
    float crackGlow = crackMask * isCharcoal * (0.52 + 0.48 * shelter);

    // Ash only glows right at deep sheltered coal-seam pockets, never on exposed upper crusts
    float ashCore = (1.0 - isCharcoal) * seam * shelter * smoothstep(0.45, 0.05, p.y);
    float charCore = isCharcoal * (shelter * 0.72 + underside * 0.46 + seam * 0.42 + crackGlow * 0.85);

    // Fine ember granulation so glow has organic micro-hotspots
    float micro = 0.72 + 0.52 * fbm3(p * 11.5 + vec3(0.0, uTime * 0.08, 0.0));

    float rawHeat = coreZone * (charCore + ashCore * 0.85) * micro * breath;

    // Fanning raises both baseline temperature and peak incandescent reach
    float heat = rawHeat * mix(0.92, 1.52, fan) + coreZone * shelter * seam * fan * 0.26;
    return clamp(heat, 0.0, 1.45);
}

// --- Studio Environment Map (Softboxes + Negative-Fill Flags) ---
vec3 evalStudioEnv(vec3 dir, int mode) {
    vec3 d = normalize(dir);
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);

    // Base studio cyclorama gradient
    vec3 baseLow  = vec3(0.055, 0.056, 0.060);
    vec3 baseHigh = vec3(0.165, 0.172, 0.185);
    vec3 env = mix(baseLow, baseHigh, smoothstep(0.32, 0.95, up));

    // Overhead main softbox
    vec3 sbTop = normalize(vec3(-0.35, 0.88, 0.32));
    float topBox = smoothstep(0.72, 0.96, dot(d, sbTop));

    // Side fill softbox (cool studio daylight)
    vec3 sbFill = normalize(vec3(0.82, 0.36, 0.44));
    float fillBox = smoothstep(0.76, 0.96, dot(d, sbFill));

    // Rim strip softbox behind mound
    vec3 sbRim = normalize(vec3(-0.12, 0.42, -0.90));
    float rimBox = smoothstep(0.80, 0.97, dot(d, sbRim));

    // Negative-fill studio flags (carve crisp dark contrast on charcoal facets)
    vec3 flagL = normalize(vec3(-0.92, 0.16, -0.35));
    vec3 flagR = normalize(vec3(0.88, 0.10, -0.46));
    float negFlag = max(smoothstep(0.76, 0.95, dot(d, flagL)),
                        smoothstep(0.78, 0.95, dot(d, flagR)));

    if (mode == 1) {
        // Pure neutral grayscale studio environment
        float g = mix(0.09, 0.22, smoothstep(0.3, 0.95, up));
        g += topBox * 0.72 + fillBox * 0.38 + rimBox * 0.25;
        g *= (1.0 - 0.65 * negFlag);
        return vec3(g);
    } else if (mode == 2) {
        // Grazing mode: dimmer overhead, crisp low side raking box
        vec3 sbGraze = normalize(vec3(-0.94, 0.20, 0.26));
        float grazeBox = smoothstep(0.82, 0.97, dot(d, sbGraze));
        env *= 0.65;
        env += grazeBox * vec3(1.15, 1.08, 0.98);
        env += fillBox * vec3(0.18, 0.21, 0.25);
        env *= (1.0 - 0.72 * negFlag);
        return env;
    } else if (mode == 3) {
        // Backlit mode: strong rear softbox, soft front bounce
        env *= 0.68;
        env += rimBox * vec3(1.35, 1.32, 1.28);
        env += topBox * vec3(0.24, 0.25, 0.28);
        env *= (1.0 - 0.60 * negFlag);
        return env;
    }

    // Hero mode (mode == 0): warm key softbox, cool fill softbox, subtle rim
    env += topBox * vec3(0.78, 0.75, 0.72);
    env += fillBox * vec3(0.32, 0.37, 0.45);
    env += rimBox * vec3(0.36, 0.39, 0.44);
    env *= (1.0 - 0.68 * negFlag);
    return env;
}

// --- ACES Filmic Tone Mapping ---
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// --- GGX Microfacet Specular Helper ---
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * denom * denom, 0.0001);
}

float G_SchlickGGX(float NoV, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    return NoV / max(NoV * (1.0 - k) + k, 0.0001);
}

vec3 evalBRDF(vec3 N, vec3 V, vec3 L, vec3 albedo, float rough, vec3 F0, float wrap) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Wrapped Oren-Nayar-like diffuse for powdery ash & matte carbon
    float diffWrap = max(0.0, (dot(N, L) + wrap) / ((1.0 + wrap) * (1.0 + wrap)));
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - VoH, 5.0);
    float D = D_GGX(NoH, rough);
    float G = G_SchlickGGX(NoV, rough) * G_SchlickGGX(max(NoL, 0.001), rough);
    vec3 spec = (D * G * F) / max(4.0 * NoV * max(NoL, 0.001), 0.001);

    vec3 kD = (1.0 - F);
    return kD * albedo * (diffWrap / PI) + spec * NoL;
}

// --- Raymarcher ---
float marchScene(vec3 ro, vec3 rd) {
    float t = 0.02;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0006) return t;
        t += d * 0.76;
        if (t > MAX_DIST) break;
    }
    return -1.0;
}

// --- Main ---
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera rig: 0 = Hero tabletop study, 1 = ~2.5x macro into ember crevices
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro framing centered on the glowing charcoal-ash crevices
        ro = vec3(0.42, 0.84, 1.08);
        ta = vec3(0.04, 0.21, 0.04);
        fov = 1.85;
    } else {
        // Hero 3/4 studio framing of the full shallow hearth mound on bench
        ro = vec3(0.78, 1.56, 2.52);
        ta = vec3(0.0, 0.16, 0.02);
        fov = 1.48;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Studio backdrop
    vec3 bg = evalStudioEnv(rd, uLightMode);
    if (uLightMode == 1) {
        bg = vec3(mix(0.14, 0.24, smoothstep(-0.25, 0.55, uv.y)));
    } else {
        bg = mix(bg, vec3(0.065, 0.068, 0.074), 0.35);
    }

    float t = marchScene(ro, rd);
    vec3 col = bg;

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);

        // QA Contract Rule 2: Exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N;
        vec3 albedo;
        float rough;
        vec3 F0;
        float wrap = 0.08;
        vec3 emission = vec3(0.0);
        vec3 emberBounce = vec3(0.0);

        float ao = calcAO(p, isBench ? vec3(0.0, 1.0, 0.0) : calcHeroNormal(p));

        if (isBench) {
            // Subtle micro-textured dark slate studio bench
            float g1 = fbm2(p.xz * 7.5);
            float g2 = noise2(p.xz * 34.0);
            vec2 bGrad = vec2(
                noise2((p.xz + vec2(0.01, 0.0)) * 24.0) - noise2((p.xz - vec2(0.01, 0.0)) * 24.0),
                noise2((p.xz + vec2(0.0, 0.01)) * 24.0) - noise2((p.xz - vec2(0.0, 0.01)) * 24.0)
            );
            N = normalize(vec3(-bGrad.x * 0.08, 1.0, -bGrad.y * 0.08));

            // Faint powdery ash fallout dusting on the bench near the mound perimeter
            float r = length(p.xz);
            float fallout = smoothstep(2.05, 1.18, r) * smoothstep(0.32, 0.78, fbm2(p.xz * 5.2 + 4.1));
            vec3 slateCol = mix(vec3(0.095, 0.096, 0.102), vec3(0.135, 0.134, 0.138), g1 * 0.7 + g2 * 0.3);
            vec3 dustCol  = vec3(0.46, 0.45, 0.44);
            albedo = mix(slateCol, dustCol, fallout * 0.38);
            rough = mix(0.62, 0.92, fallout * 0.38);
            F0 = vec3(0.032);
            wrap = 0.05;

            if (uLightMode == 1) {
                float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
                albedo = vec3(mix(0.22, 0.42, clamp(lum * 1.8, 0.0, 1.0)));
            } else {
                // Soft warm hearth radiance spilling subtly onto the bench near the base
                float fan = clamp(uOpen, 0.0, 1.0);
                float spill = exp(-max(0.0, r - 0.95) * 2.2) * (0.12 + 0.18 * fan);
                emberBounce = vec3(1.0, 0.28, 0.04) * spill * (0.35 + 0.65 * ao);
            }
        } else {
            N = calcHeroNormal(p);

            // Classify hero surface: charcoal chunk vs powdery wood ash
            float dAsh = mapAshMound(p);
            vec3 ch = mapCharcoalBed(p);
            float dChar = ch.x;
            float crackMask = ch.y;
            float chunkId = ch.z;

            // Smooth blend right at the ash-to-charcoal tuck seam
            float isCharcoal = smoothstep(0.012, -0.008, dChar - dAsh);

            // Fine powdery ash film dusting upward-facing charcoal ledges & lower skirts
            float ashNoise = fbm3(p * 14.0 + vec3(3.1, 1.7, -2.4));
            float dustOnChar = isCharcoal
                * smoothstep(0.42, 0.88, N.y)
                * smoothstep(0.44, 0.74, ashNoise)
                * (1.0 - crackMask * 0.88)
                * smoothstep(0.18, 0.85, length(p.xz));

            // --- Charcoal Material ---
            // Rich carbon black with micro-crystalline graphite sheen & wood-grain variation
            float microGrain = noise3(p * 48.0 + chunkId * 3.7);
            float sparkle = smoothstep(0.72, 0.96, noise3(p * 85.0 + N * 2.0));
            vec3 charAlbedo = mix(vec3(0.032, 0.031, 0.033), vec3(0.068, 0.066, 0.069), microGrain);
            // Slightly cooler silvery-gray char on aged outer faces
            float silverChar = smoothstep(0.55, 0.92, N.y) * smoothstep(0.35, 0.85, fbm3(p * 9.0));
            charAlbedo = mix(charAlbedo, vec3(0.145, 0.142, 0.140), silverChar * 0.45);
            float charRough = mix(0.56, 0.34, sparkle * 0.65) + crackMask * 0.28;
            vec3 charF0 = vec3(mix(0.042, 0.078, sparkle));

            // --- Fluffy Powdery Wood Ash Material ---
            float ashMottle = fbm3(p * 9.5 + vec3(7.2, -3.4, 2.1));
            float ashFine = noise3(p * 52.0);
            // Tiny black carbon flecks scattered in the white-gray wood ash
            float carbonFleck = smoothstep(0.79, 0.90, noise3(p * 36.0 + vec3(11.3, 5.7, 19.1)));
            vec3 ashLight = vec3(0.72, 0.70, 0.67); // warm powdery wood-ash white
            vec3 ashMid   = vec3(0.46, 0.45, 0.44); // soft cool wood-ash gray
            vec3 ashAlbedo = mix(ashMid, ashLight, smoothstep(0.24, 0.78, ashMottle * 0.75 + ashFine * 0.25));
            ashAlbedo = mix(ashAlbedo, vec3(0.09, 0.088, 0.09), carbonFleck * 0.75);
            // Slightly darker ash deep in the central hearth pit
            ashAlbedo *= mix(0.76, 1.0, smoothstep(0.15, 0.95, length(p.xz)));

            // Combine charcoal + ash + surface ash dusting
            float effectiveAsh = clamp((1.0 - isCharcoal) + dustOnChar * 0.78, 0.0, 1.0);
            albedo = mix(charAlbedo, ashAlbedo, effectiveAsh);
            rough  = mix(charRough, 0.94, effectiveAsh);
            F0     = mix(charF0, vec3(0.022), effectiveAsh);
            wrap   = mix(0.06, 0.34, effectiveAsh); // powdery diffuse wrap on ash

            if (uLightMode == 1) {
                // Mode 1: Pure neutral grayscale with emission suppressed for geometry inspection
                float charGray = mix(0.16, 0.26, microGrain) * (1.0 - 0.35 * crackMask);
                float ashGray  = mix(0.54, 0.74, smoothstep(0.22, 0.78, ashMottle * 0.75 + ashFine * 0.25));
                albedo = vec3(mix(charGray, ashGray, effectiveAsh));
                rough  = mix(0.52, 0.88, effectiveAsh);
                F0     = vec3(0.035);
                emission = vec3(0.0);
                emberBounce = vec3(0.0);
            } else {
                // Compute physical blackbody ember heat at this point
                float heat = evalEmberHeat(p, N, ao, dAsh, dChar, crackMask, isCharcoal);

                // Direct incandescence from hot charcoal crevices & deep ember seams
                float emitStrength = mix(1.05, 1.85, clamp(uOpen, 0.0, 1.0));
                emission = blackbodyColor(heat) * emitStrength;

                // Local warm ember illumination lighting adjacent ash edges & charcoal facets
                // Sample ember proximity slightly inward/downward toward the sheltered pockets
                vec3 pIn = p - N * 0.035 + vec3(0.0, -0.04, 0.0);
                float dAshIn = mapAshMound(pIn);
                float dCharIn = mapCharcoalBed(pIn).x;
                float rCore = length(p.xz * vec2(0.95, 1.05));
                float fan = clamp(uOpen, 0.0, 1.0);

                // Nearby crevice radiance: strongest on ash lips & charcoal bevels facing the hot bed
                float nearBed = smoothstep(mix(0.95, 1.22, fan), 0.12, rCore);
                float creviceNear = exp(-min(abs(dAshIn), abs(dCharIn)) * 14.0);
                float facingEmber = clamp(0.65 - 0.55 * N.y, 0.12, 1.0);
                float breathBounce = 0.88 + 0.12 * sin(uTime * 0.95 + p.x * 2.4 - p.z * 1.9);

                float bounceIntensity = nearBed * creviceNear * facingEmber
                    * (0.35 + 0.65 * (1.0 - ao * 0.65))
                    * mix(0.52, 1.35, fan) * breathBounce;

                // Warm orange-red radiosity illuminates adjacent powdery ash edges vividly
                vec3 bounceTint = mix(vec3(1.0, 0.22, 0.025), vec3(1.0, 0.44, 0.08), fan);
                emberBounce = bounceTint * bounceIntensity * albedo * (1.15 + 0.75 * effectiveAsh);
            }
        }

        // --- Lighting Rig per uLightMode ---
        vec3 V = -rd;
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio light
            keyDir  = normalize(vec3(-0.55, 0.74, 0.38));
            fillDir = normalize(vec3(0.72, 0.45, 0.52));
            rimDir  = normalize(vec3(0.15, 0.52, -0.84));
            keyCol  = vec3(2.35);
            fillCol = vec3(0.78);
            rimCol  = vec3(0.62);
        } else if (uLightMode == 2) {
            // Grazing raking side key light
            keyDir  = normalize(vec3(-0.95, 0.21, 0.23));
            fillDir = normalize(vec3(0.70, 0.55, 0.45));
            rimDir  = normalize(vec3(0.25, 0.35, -0.90));
            keyCol  = vec3(2.85, 2.72, 2.52);
            fillCol = vec3(0.36, 0.40, 0.48);
            rimCol  = vec3(0.45, 0.47, 0.52);
        } else if (uLightMode == 3) {
            // Backlit rim light
            keyDir  = normalize(vec3(-0.18, 0.42, -0.89));
            fillDir = normalize(vec3(0.45, 0.52, 0.72));
            rimDir  = normalize(vec3(0.78, 0.38, -0.50));
            keyCol  = vec3(3.10, 3.02, 2.95);
            fillCol = vec3(0.48, 0.52, 0.58);
            rimCol  = vec3(1.15, 1.12, 1.10);
        } else {
            // Mode 0: Hero studio tabletop photography lighting
            keyDir  = normalize(vec3(-0.52, 0.76, 0.39));
            fillDir = normalize(vec3(0.76, 0.42, 0.49));
            rimDir  = normalize(vec3(0.12, 0.48, -0.87));
            keyCol  = vec3(1.95, 1.90, 1.84);
            fillCol = vec3(0.54, 0.62, 0.76);
            rimCol  = vec3(0.68, 0.72, 0.80);
        }

        // Clean hero-only soft shadows for primary key
        float shKey = calcSoftShadow(p, N, keyDir);

        vec3 Lo = vec3(0.0);
        Lo += evalBRDF(N, V, keyDir,  albedo, rough, F0, wrap) * keyCol  * shKey;
        Lo += evalBRDF(N, V, fillDir, albedo, rough, F0, wrap) * fillCol * (0.45 + 0.55 * ao);
        Lo += evalBRDF(N, V, rimDir,  albedo, rough, F0, wrap) * rimCol  * (0.35 + 0.65 * ao);

        // Studio IBL diffuse + specular reflection
        vec3 R = reflect(-V, N);
        float NoV = max(dot(N, V), 0.0);
        vec3 Fenv = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NoV, 5.0);
        vec3 envDiff = evalStudioEnv(N, uLightMode);
        vec3 envSpec = evalStudioEnv(R, uLightMode);

        vec3 ambient = (1.0 - Fenv) * albedo * envDiff * (0.42 + 0.58 * ao)
                     + Fenv * envSpec * mix(0.85, 0.16, rough) * (0.35 + 0.65 * ao);

        // Subtle powdery rim scatter on fluffy ash edges
        if (!isBench) {
            float rimScatter = pow(1.0 - NoV, 3.2) * wrap * 0.45;
            ambient += albedo * envDiff * rimScatter * ao;
        }

        col = Lo + ambient + emberBounce + emission;

        // Subtle studio distance blending on far bench edges
        if (isBench) {
            float fog = smoothstep(3.6, 10.5, t);
            col = mix(col, bg, fog);
        }
    }

    // Gentle exposure & ACES Filmic tone mapping
    col *= (uLightMode == 1) ? 1.05 : 1.02;
    col = acesFilm(col);

    // Subtle studio vignette
    vec2 qv = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.86 + 0.14 * pow(16.0 * qv.x * qv.y * (1.0 - qv.x) * (1.0 - qv.y), 0.22);
    col *= vig;

    // Preserve dynamic range: avoid pure 0 black crush & flat 1.0 clipping
    col = mix(vec3(0.012), vec3(0.965), col);

    // sRGB gamma encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
