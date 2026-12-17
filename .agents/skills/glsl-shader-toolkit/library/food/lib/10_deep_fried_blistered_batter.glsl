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
// Math & Safety Utilities
// ============================================================================

const float PI = 3.14159265359;
const float MAX_DIST = 18.0;
const float SURF_EPS = 0.0007;

vec3 safeNormalize(vec3 v) {
    float l2 = dot(v, v);
    return v * inversesqrt(max(l2, 1e-12));
}

float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

float safePow(float x, float y) {
    return pow(max(x, 1e-6), y);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// ============================================================================
// Fast 3D Procedural Noise & Blister Cellular Fields
// ============================================================================

float hash13(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

vec3 hash33(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.xxy + p.yxx) * p.zyx);
}

float vnoise(vec3 p) {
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

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * vnoise(p);
        p = p * 2.07 + vec3(13.1, 7.7, 5.3);
        a *= 0.5;
    }
    return v;
}

float ridgedFbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        float n = 1.0 - abs(vnoise(p) * 2.0 - 1.0);
        v += a * n * n;
        p = p * 2.13 + vec3(5.7, 11.3, 9.1);
        a *= 0.5;
    }
    return v;
}

// Returns vec3(blisterHeight, burstMask, cellId)
// Blister domes puff outward; ~38% of domes have a popped/burst micro-steam crater at the apex
vec3 blisterField(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);

    float minD2 = 8.0;
    float secondD2 = 8.0;
    float bestId = 0.0;

    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 g = vec3(float(x), float(y), float(z));
                vec3 rnd = hash33(i + g);
                vec3 o = 0.14 + 0.72 * rnd;
                vec3 r = g + o - f;
                float d2 = dot(r, r);
                if (d2 < minD2) {
                    secondD2 = minD2;
                    minD2 = d2;
                    bestId = rnd.x;
                } else if (d2 < secondD2) {
                    secondD2 = d2;
                }
            }
        }
    }

    float d = safeSqrt(minD2);
    // Smooth hemispherical dome profile
    float dome = smoothstep(0.62, 0.0, d);
    dome = safeSqrt(dome);

    // Popped / burst micro-steam blister crater for a subset of cells
    float isBurst = smoothstep(0.58, 0.68, bestId);
    float craterRim = smoothstep(0.38, 0.22, d) * smoothstep(0.08, 0.22, d);
    float craterPit = smoothstep(0.24, 0.05, d);

    float h = dome * (1.0 - 0.55 * isBurst) + isBurst * (craterRim * 0.42 - craterPit * 0.52);
    float crevice = smoothstep(0.02, 0.22, safeSqrt(secondD2) - d);
    h *= (0.45 + 0.55 * crevice);

    return vec3(h, isBurst * craterPit, bestId);
}

// Fast 2D-like 3D blister height for SDF displacement (1-pass 3x3x3 Worley)
float blisterDispFast(vec3 p) {
    vec3 b = blisterField(p);
    return b.x;
}

// ============================================================================
// Specimen SDF (Distance-Only, Fast, Lipschitz-Safe)
// ============================================================================

// Cutaway plane signed distance (positive = removed side)
float cutawayPlane(vec3 p) {
    // Angled clean bite/section on front-right end facing the hero camera
    vec3 q = p - vec3(0.42, 0.34, 0.14);
    float d = dot(q, safeNormalize(vec3(0.86, 0.16, 0.48)));
    // Subtle organic scalloped bite/knife-cut undulation
    float scallop = 0.022 * sin(q.z * 7.5 + 0.6) * cos(q.y * 6.0)
                  + 0.012 * (vnoise(p * 9.0) - 0.5);
    return d + scallop;
}

// Base smooth core of the plump curved tempura / fried-batter specimen
float baseSpecimenSDF(vec3 p) {
    // Gentle organic banana/fillet curve along X
    vec3 q = p - vec3(-0.08, 0.34, 0.0);
    q.z -= 0.12 * sin(q.x * 1.45);
    q.y -= 0.04 * cos(q.x * 1.7);

    // Taper slightly toward the left tail, fuller near the cutaway section
    float taper = clamp(1.0 + 0.22 * q.x - 0.10 * q.x * q.x, 0.58, 1.18);
    vec3 s = vec3(0.96, 0.36 * taper, 0.44 * taper);

    // Ellipsoid SDF approximation (Lipschitz-safe)
    vec3 ps = q / s;
    float k0 = length(ps);
    float k1 = length(ps / s);
    float ell = k0 * (k0 - 1.0) / max(k1, 1e-4);

    // Rest flat on the studio bench at y=0 (softly flattened bottom contact pad)
    float bottomFlat = -(p.y - 0.012);
    return smax(ell, bottomFlat, 0.075);
}

// Scattered crispy golden batter crumbs resting on the bench near the cutaway
float crumbsSDF(vec3 p) {
    if (p.y > 0.16 || p.y < -0.05) return 0.5;
    float d = 1e5;

    // 5 small crispy crumbs positioned near the cutaway edge
    vec3 c0 = p - vec3(0.68, 0.024, 0.26);
    d = min(d, length(c0 * vec3(1.0, 1.5, 1.2)) - 0.036);

    vec3 c1 = p - vec3(0.56, 0.018, 0.44);
    d = min(d, length(c1 * vec3(1.2, 1.6, 0.9)) - 0.026);

    vec3 c2 = p - vec3(0.82, 0.014, 0.08);
    d = min(d, length(c2 * vec3(0.9, 1.7, 1.3)) - 0.022);

    vec3 c3 = p - vec3(0.44, 0.015, 0.53);
    d = min(d, length(c3 * vec3(1.3, 1.6, 1.1)) - 0.020);

    vec3 c4 = p - vec3(0.74, 0.012, 0.37);
    d = min(d, length(c4 * vec3(1.1, 1.8, 1.0)) - 0.016);

    if (d < 0.06) {
        d -= (vnoise(p * 34.0) - 0.5) * 0.014;
    }
    return d * 0.85;
}

// Specimen SDF with full 3D blistered crust & clean cutaway
float specimenSDF(vec3 p) {
    float base = baseSpecimenSDF(p);
    // Continuous bounding early-out (matches 0.52 Lipschitz factor with zero jump)
    if (base > 0.34) return base * 0.52;

    float cut = cutawayPlane(p);

    // Mask crust displacement off cleanly on the cutaway interior face
    // and fade smoothly to 0 before the bounding shell at base == 0.34
    float cutMask = smoothstep(-0.04, -0.14, cut);
    float boundFade = smoothstep(0.32, 0.16, base);

    // 1) Craggy overhanging crispy tempura ridges
    vec3 warp = p + 0.09 * vec3(
        vnoise(p * 3.8 + vec3(1.2, 3.4, 2.1)) - 0.5,
        vnoise(p * 3.8 + vec3(5.1, 0.7, 4.3)) - 0.5,
        vnoise(p * 3.8 + vec3(2.8, 6.2, 1.9)) - 0.5
    );
    float ridges = ridgedFbm3(warp * 3.6);
    float overhang = smoothstep(0.32, 0.85, ridges) * 0.082;

    // 2) Macro & micro 3D steam blister domes (with burst craters)
    float blistLarge = blisterDispFast(p * 5.2 + vec3(0.3, 0.7, 1.1));
    float blistMed   = blisterDispFast(p * 10.5 + vec3(4.2, 1.9, 3.3));

    // Keep underside slightly calmer where it rests on the bench
    float groundCalm = smoothstep(0.0, 0.12, p.y);
    float disp = (overhang + blistLarge * 0.060 + blistMed * 0.025) * groundCalm * cutMask * boundFade;

    // Subtle flaky fiber relief on the exposed cutaway interior face
    float cutRelief = (fbm3(p * vec3(14.0, 22.0, 16.0)) - 0.5) * 0.011 * (1.0 - cutMask) * boundFade;

    // Tight 0.52 Lipschitz step factor eliminates overstep specks on craggy overhangs
    float crusty = (base - disp) * 0.52;
    float sliced = smax(crusty, cut + cutRelief, 0.015);

    // Ensure it never dips below the bench plane y=0
    return smax(sliced, -p.y, 0.008);
}

// Unified distance-only scene map(p)
float map(vec3 p) {
    float bench = p.y;
    float spec = specimenSDF(p);
    float crumbs = crumbsSDF(p);
    return min(bench, min(spec, crumbs));
}

// ============================================================================
// Normals, Soft Shadows & Ambient Occlusion
// ============================================================================

// Unit-sign tetrahedral normal (guard against normal bug)
vec3 calcNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    vec3 n = k.xyy * map(p + k.xyy * eps)
           + k.yyx * map(p + k.yyx * eps)
           + k.yxy * map(p + k.yxy * eps)
           + k.xxx * map(p + k.xxx * eps);
    return safeNormalize(n);
}

// High-frequency micro-crunch & oil-crevice bump perturbation for shading
vec3 perturbCrustNormal(vec3 p, vec3 n, float cutFactor, out float microCrevice, out float blisterPop, out float ridgePeak) {
    vec3 b1 = blisterField(p * 5.2 + vec3(0.3, 0.7, 1.1));
    vec3 b2 = blisterField(p * 11.2 + vec3(4.2, 1.9, 3.3));
    vec3 b3 = blisterField(p * 22.0 + vec3(8.1, 2.3, 6.7));

    blisterPop = clamp(b1.y * 0.85 + b2.y * 0.65, 0.0, 1.0);
    ridgePeak = ridgedFbm3(p * 3.8);
    microCrevice = clamp(1.0 - (b1.x * 0.5 + b2.x * 0.35 + b3.x * 0.25), 0.0, 1.0);

    // Micro-bump gradient via finite difference
    float e = 0.0022;
    vec3 grad = vec3(0.0);

    if (cutFactor < 0.85) {
        // Crispy fried starch micro-granules & fine blister ripples
        float c0 = fbm3(p * 32.0) * 0.55 + b3.x * 0.45;
        float cx = fbm3((p + vec3(e, 0.0, 0.0)) * 32.0) * 0.55 + blisterField((p + vec3(e, 0.0, 0.0)) * 22.0 + vec3(8.1, 2.3, 6.7)).x * 0.45;
        float cy = fbm3((p + vec3(0.0, e, 0.0)) * 32.0) * 0.55 + blisterField((p + vec3(0.0, e, 0.0)) * 22.0 + vec3(8.1, 2.3, 6.7)).x * 0.45;
        float cz = fbm3((p + vec3(0.0, 0.0, e)) * 32.0) * 0.55 + blisterField((p + vec3(0.0, 0.0, e)) * 22.0 + vec3(8.1, 2.3, 6.7)).x * 0.45;
        grad = (vec3(cx, cy, cz) - c0) / e * 0.0022 * (1.0 - cutFactor);
    }

    if (cutFactor > 0.15) {
        // Tender flaky interior muscle/crumb fibers + tiny steam pores
        vec3 fp = p * vec3(24.0, 42.0, 28.0);
        float f0 = fbm3(fp);
        float fx = fbm3(fp + vec3(e * 24.0, 0.0, 0.0));
        float fy = fbm3(fp + vec3(0.0, e * 42.0, 0.0));
        float fz = fbm3(fp + vec3(0.0, 0.0, e * 28.0));
        grad += (vec3(fx, fy, fz) - f0) / e * 0.0009 * cutFactor;
    }

    // Project gradient onto tangent plane so normal stays clean
    grad -= n * dot(grad, n);
    return safeNormalize(n - grad);
}

// Smooth soft shadow (no stepped rings or cutoff boundaries)
float calcSoftShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float res = 1.0;
    float t = mint;
    for (int i = 0; i < 64; i++) {
        float h = map(ro + rd * t);
        if (h < 0.0006) return 0.0;
        res = min(res, k * h / max(t, 0.001));
        t += clamp(h, 0.015, 0.20);
        if (t > maxt || res < 0.004) break;
    }
    return smoothstep(0.0, 1.0, clamp(res, 0.0, 1.0));
}

// Multi-scale ambient occlusion
float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 6; i++) {
        float h = 0.018 + 0.055 * float(i) * float(i) / 5.0;
        float d = map(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.08, 1.0);
}

// Fast subsurface thickness estimate along light vector
float calcSSS(vec3 pos, vec3 ldir) {
    float d1 = map(pos + ldir * 0.055);
    float d2 = map(pos + ldir * 0.14);
    float t1 = clamp(1.0 + d1 / 0.055, 0.0, 1.0);
    float t2 = clamp(1.0 + d2 / 0.14, 0.0, 1.0);
    return clamp(t1 * 0.6 + t2 * 0.4, 0.0, 1.0);
}

// ============================================================================
// Procedural Studio Sky / Softbox Reflection Environment
// ============================================================================

struct StudioLights {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    vec3 envTint;
    float envGain;
    float shadowSharpness;
};

StudioLights getStudioLights(int mode) {
    StudioLights L;
    if (mode == 1) {
        // 1: Neutral grayscale studio (balanced 5500K neutral white lights)
        L.keyDir = safeNormalize(vec3(-0.62, 0.76, 0.55));
        L.keyCol = vec3(2.35);
        L.fillDir = safeNormalize(vec3(0.78, 0.42, 0.46));
        L.fillCol = vec3(0.85);
        L.rimDir = safeNormalize(vec3(-0.35, 0.55, -0.82));
        L.rimCol = vec3(1.55);
        L.envTint = vec3(1.0);
        L.envGain = 0.72;
        L.shadowSharpness = 6.5;
    } else if (mode == 2) {
        // 2: Grazing raking light (low-elevation side key sculpting blister relief)
        L.keyDir = safeNormalize(vec3(-0.92, 0.24, 0.31));
        L.keyCol = vec3(3.10, 2.75, 2.35);
        L.fillDir = safeNormalize(vec3(0.75, 0.48, 0.45));
        L.fillCol = vec3(0.32, 0.36, 0.44);
        L.rimDir = safeNormalize(vec3(0.45, 0.32, -0.84));
        L.rimCol = vec3(1.25, 1.10, 0.92);
        L.envTint = vec3(0.95, 0.93, 0.90);
        L.envGain = 0.46;
        L.shadowSharpness = 9.0;
    } else if (mode == 3) {
        // 3: Backlit / rim (strong rear warm-white softbox + twin edge kickers)
        L.keyDir = safeNormalize(vec3(-0.22, 0.46, -0.86));
        L.keyCol = vec3(3.40, 2.95, 2.40);
        L.fillDir = safeNormalize(vec3(0.68, 0.52, 0.52));
        L.fillCol = vec3(0.50, 0.55, 0.64);
        L.rimDir = safeNormalize(vec3(0.72, 0.38, -0.58));
        L.rimCol = vec3(2.15, 1.80, 1.42);
        L.envTint = vec3(0.92, 0.90, 0.88);
        L.envGain = 0.50;
        L.shadowSharpness = 5.8;
    } else {
        // 0: Hero studio (warm culinary key softbox, cool fill, crisp golden rim)
        L.keyDir = safeNormalize(vec3(-0.56, 0.78, 0.52));
        L.keyCol = vec3(2.65, 2.44, 2.15);
        L.fillDir = safeNormalize(vec3(0.80, 0.38, 0.46));
        L.fillCol = vec3(0.62, 0.70, 0.82);
        L.rimDir = safeNormalize(vec3(-0.32, 0.52, -0.80));
        L.rimCol = vec3(1.95, 1.65, 1.28);
        L.envTint = vec3(1.0, 0.98, 0.95);
        L.envGain = 0.68;
        L.shadowSharpness = 6.0;
    }
    return L;
}

// Rectangular softbox helper on unit sphere
float softbox(vec3 rd, vec3 centerDir, vec2 halfSize, float softness) {
    vec3 up = abs(centerDir.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
    vec3 right = safeNormalize(cross(up, centerDir));
    vec3 orthoUp = safeNormalize(cross(centerDir, right));
    float d = dot(rd, centerDir);
    if (d <= 0.05) return 0.0;
    vec2 uv = vec2(dot(rd, right), dot(rd, orthoUp)) / d;
    vec2 q = abs(uv) - halfSize;
    float dist = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    return smoothstep(softness, -softness * 0.4, dist);
}

// Studio environment for reflections & background cyclorama
vec3 evalStudioEnv(vec3 rd, StudioLights L, float roughness, bool isBackground) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Smooth studio cyclorama gradient (warm charcoal-taupe in hero, clean neutral gray in mode 1)
    vec3 lowCol, midCol, topCol;
    if (uLightMode == 1) {
        lowCol = vec3(0.11, 0.11, 0.11);
        midCol = vec3(0.19, 0.19, 0.19);
        topCol = vec3(0.27, 0.27, 0.27);
    } else if (uLightMode == 2) {
        lowCol = vec3(0.07, 0.065, 0.06);
        midCol = vec3(0.13, 0.125, 0.12);
        topCol = vec3(0.18, 0.175, 0.17);
    } else if (uLightMode == 3) {
        lowCol = vec3(0.08, 0.075, 0.07);
        midCol = vec3(0.16, 0.15, 0.14);
        topCol = vec3(0.24, 0.22, 0.20);
    } else {
        lowCol = vec3(0.09, 0.082, 0.074);
        midCol = vec3(0.17, 0.158, 0.145);
        topCol = vec3(0.24, 0.228, 0.215);
    }

    vec3 col = mix(lowCol, midCol, smoothstep(-0.15, 0.28, y));
    col = mix(col, topCol, smoothstep(0.25, 0.85, y));

    if (isBackground) {
        // Subtle studio backdrop vignette / soft overhead falloff for depth
        float backGlow = smoothstep(0.55, -0.35, length(rd.xy - vec2(0.0, 0.12)));
        col *= (0.78 + 0.34 * backGlow);
        if (uLightMode == 3) {
            // Subtle warm halo behind the specimen in backlit mode
            float halo = safePow(max(dot(rd, safeNormalize(vec3(-0.12, 0.16, -0.98))), 0.0), 6.0);
            col += vec3(0.26, 0.21, 0.16) * halo;
        }
        return col;
    }

    // Softboxes & negative-fill flags for crisp specular reflections on oil & bench
    float blur = mix(0.05, 0.42, roughness);

    // Overhead main studio softbox
    float sbTop = softbox(rd, safeNormalize(vec3(-0.22, 0.94, 0.24)), vec2(0.55, 0.38), blur);
    // Key side softbox
    float sbKey = softbox(rd, L.keyDir, vec2(0.42, 0.34), blur);
    // Rim strip softbox
    float sbRim = softbox(rd, L.rimDir, vec2(0.58, 0.18), blur);
    // Secondary crisp specular strip for glistening oil catchlights
    float sbStrip = softbox(rd, safeNormalize(vec3(0.58, 0.66, 0.48)), vec2(0.14, 0.55), blur * 0.7);

    // Negative-fill dark flags on the sides to carve dark contrast bands in the oil sheen
    float negFlag1 = softbox(rd, safeNormalize(vec3(0.92, 0.18, -0.34)), vec2(0.32, 0.65), 0.15 + blur * 0.5);
    float negFlag2 = softbox(rd, safeNormalize(vec3(-0.88, 0.16, -0.44)), vec2(0.28, 0.55), 0.15 + blur * 0.5);

    col *= (1.0 - 0.68 * max(negFlag1, negFlag2));
    col += L.envTint * sbTop * 1.45 * (1.0 - 0.5 * roughness);
    col += L.keyCol * sbKey * 0.85;
    col += L.rimCol * sbRim * 0.90;
    col += L.fillCol * sbStrip * 1.15;

    return col * L.envGain;
}

// ============================================================================
// Cook-Torrance GGX Dual-Lobe BRDF
// ============================================================================

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * max(d * d, 1e-6));
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxV = NoL * safeSqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxL = NoV * safeSqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(ggxV + ggxL, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 f0) {
    return f0 + (1.0 - f0) * safePow(1.0 - VoH, 5.0);
}

vec3 shadeDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float roughBase, float roughOil, float oilWeight,
    vec3 sssCol, float sssAmt, float shadow
) {
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 1e-4);
    vec3 H = safeNormalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Diffuse lobe (energy-conserving wrap for food softness)
    float wrapDiff = clamp((dot(N, L) + 0.18) / 1.18, 0.0, 1.0);
    vec3 diff = (albedo / PI) * mix(NoL, wrapDiff, 0.25);

    // Base dry starch / interior specular lobe
    float a1 = max(roughBase * roughBase, 0.015);
    vec3 F1 = F_Schlick(VoH, vec3(0.032));
    float D1 = D_GGX(NoH, a1);
    float V1 = V_SmithGGX(NoV, max(NoL, 1e-4), a1);
    vec3 spec1 = D1 * V1 * F1 * NoL;

    // Glistening frying-oil clearcoat specular lobe (sharp catchlights in crevices & domes)
    float a2 = max(roughOil * roughOil, 0.004);
    vec3 F2 = F_Schlick(VoH, vec3(0.048));
    float D2 = D_GGX(NoH, a2);
    float V2 = V_SmithGGX(NoV, max(NoL, 1e-4), a2);
    vec3 spec2 = D2 * V2 * F2 * NoL * oilWeight;

    // Subsurface back-translucency through thin crispy blister domes & tender interior
    vec3 backH = safeNormalize(L + N * 0.42);
    float backScatter = safePow(clamp(dot(V, -backH), 0.0, 1.0), 3.0);
    vec3 sss = sssCol * sssAmt * (0.28 + 0.95 * backScatter) * (0.35 + 0.65 * shadow);

    return (diff * (1.0 - 0.5 * F2 * oilWeight) + spec1 + spec2) * lightCol * shadow + sss * lightCol;
}

// ============================================================================
// Material Evaluation
// ============================================================================

vec3 shadeSpecimen(vec3 p, vec3 nGeo, vec3 rd, StudioLights L) {
    vec3 V = -rd;
    float fry = clamp(uOpen, 0.0, 1.0);

    // Determine cutaway face vs outer crust vs porous batter shell rim
    float cutD = cutawayPlane(p);
    float cutFace = smoothstep(-0.042, -0.006, cutD);

    // Radial depth inside the cutaway cross-section (0 at outer edge -> 1 deep inside tender core)
    float baseD = baseSpecimenSDF(p);
    float shellDepth = smoothstep(-0.025, -0.105, baseD);
    float interiorCore = cutFace * shellDepth;
    float batterWallRing = cutFace * (1.0 - shellDepth);

    // Micro-bump & blister structural masks
    float microCrevice, blisterPop, ridgePeak;
    vec3 N = perturbCrustNormal(p, nGeo, cutFace, microCrevice, blisterPop, ridgePeak);

    // Macro variation for authentic uneven deep-frying Maillard browning
    float maillardNoise = fbm3(p * 4.5 + vec3(2.1, 0.8, 5.4));
    float tipExposure = clamp(ridgePeak * 0.68 + (1.0 - microCrevice) * 0.45 + maillardNoise * 0.25, 0.0, 1.0);

    // --- 1) Outer Blistered Crispy Batter Albedo (driven by uOpen 0..1) ---
    // uOpen = 0.0: delicate pale blond tempura
    vec3 paleCrevice = vec3(0.76, 0.62, 0.36);
    vec3 paleMid     = vec3(0.66, 0.47, 0.21);
    vec3 paleTip     = vec3(0.46, 0.27, 0.10);

    // uOpen = 1.0: deep golden-brown extra-crispy crunch
    vec3 darkCrevice = vec3(0.44, 0.22, 0.075);
    vec3 darkMid     = vec3(0.28, 0.115, 0.032);
    vec3 darkTip     = vec3(0.11, 0.038, 0.011);

    vec3 cCrevice = mix(paleCrevice, darkCrevice, fry);
    vec3 cMid     = mix(paleMid, darkMid, fry);
    vec3 cTip     = mix(paleTip, darkTip, fry);

    vec3 crustAlbedo = mix(cCrevice, cMid, smoothstep(0.20, 0.68, tipExposure));
    crustAlbedo = mix(crustAlbedo, cTip, smoothstep(0.62, 0.96, tipExposure));

    // Burst steam-blister pits reveal slightly lighter airy fried starch inside the popped dome
    vec3 burstInnerCol = mix(vec3(0.72, 0.56, 0.31), vec3(0.46, 0.25, 0.09), fry);
    crustAlbedo = mix(crustAlbedo, burstInnerCol * 0.72, blisterPop * 0.65);

    // Subtle crisp toasted starch speckles
    float starchSpeck = smoothstep(0.64, 0.88, vnoise(p * 46.0));
    crustAlbedo = mix(crustAlbedo, crustAlbedo * 1.18 + vec3(0.05, 0.035, 0.015), starchSpeck * 0.35 * (1.0 - fry * 0.4));

    // --- 2) Batter Wall Cross-Section Ring (porous golden-pale fried crust edge) ---
    float pore = smoothstep(0.32, 0.68, vnoise(p * 52.0));
    vec3 wallAlbedo = mix(vec3(0.78, 0.67, 0.46), vec3(0.62, 0.46, 0.24), fry * 0.75);
    wallAlbedo *= (0.76 + 0.28 * pore);

    // --- 3) Pale Tender Cooked Interior (moist, flaky white meat / tender fish core) ---
    float fiber = fbm3(p * vec3(18.0, 38.0, 22.0));
    float flakeSeam = smoothstep(0.66, 0.86, ridgedFbm3(p * vec3(10.0, 18.0, 14.0)));
    vec3 tenderAlbedo = mix(vec3(0.79, 0.73, 0.62), vec3(0.87, 0.82, 0.72), fiber);
    tenderAlbedo = mix(tenderAlbedo, vec3(0.70, 0.62, 0.50), flakeSeam * 0.38);

    // Blend materials cleanly across outer crust -> batter ring -> pale tender interior
    vec3 albedo = mix(crustAlbedo, wallAlbedo, batterWallRing);
    albedo = mix(albedo, tenderAlbedo, interiorCore);

    // --- Surface Roughness & Oil-Glistening Film ---
    // Oil pools in crevices and coats taut blister domes; dry powdery starch on sharp ridges
    float oilPool = clamp(microCrevice * 0.85 + (1.0 - tipExposure) * 0.30, 0.0, 1.0);
    float oilFilm = mix(0.48, 0.95, oilPool) * (1.0 - blisterPop * 0.45);
    // Slightly more oil sheen on rich dark-fried crust, moist sheen on tender interior
    float oilWeight = mix(oilFilm * (0.85 + 0.25 * fry), 0.25, batterWallRing);
    oilWeight = mix(oilWeight, 0.52, interiorCore);

    float roughBase = mix(0.64, 0.56, fry);
    roughBase = mix(roughBase, 0.72, batterWallRing);
    roughBase = mix(roughBase, 0.42, interiorCore);

    float roughOil = mix(0.12, 0.065, oilPool);
    roughOil = mix(roughOil, 0.22, interiorCore);

    // --- Subsurface Scattering Color & Thickness ---
    float sssThick = calcSSS(p, L.keyDir);
    vec3 crustSSS = mix(vec3(0.88, 0.52, 0.14), vec3(0.62, 0.22, 0.04), fry);
    vec3 tenderSSS = vec3(0.86, 0.68, 0.52);
    vec3 sssCol = mix(crustSSS, tenderSSS, interiorCore);
    float sssAmt = mix(0.18 + 0.28 * tipExposure, 0.34, interiorCore) * sssThick;
    if (uLightMode == 3) sssAmt *= 1.65;

    // --- AO & Soft Shadows ---
    float ao = calcAO(p, nGeo);
    // Deepen micro-crevice AO for crisp blister separation
    float microAO = mix(1.0, 0.55 + 0.45 * (1.0 - microCrevice), 1.0 - cutFace);
    ao *= microAO * (1.0 - 0.35 * blisterPop);

    float shKey = calcSoftShadow(p + nGeo * 0.004, L.keyDir, 0.015, 3.2, L.shadowSharpness);
    float shRim = calcSoftShadow(p + nGeo * 0.004, L.rimDir, 0.02, 2.8, 4.5);

    // --- Direct Studio Lighting ---
    vec3 col = vec3(0.0);
    col += shadeDirectLight(N, V, L.keyDir,  L.keyCol,  albedo, roughBase, roughOil, oilWeight, sssCol, sssAmt, shKey);
    col += shadeDirectLight(N, V, L.fillDir, L.fillCol, albedo, roughBase, roughOil, oilWeight, sssCol, sssAmt * 0.35, 0.55 + 0.45 * ao);
    col += shadeDirectLight(N, V, L.rimDir,  L.rimCol,  albedo, roughBase, roughOil, oilWeight, sssCol, sssAmt * 0.90, shRim);

    // --- Procedural Studio IBL (Diffuse + Sharp Oil Specular Reflections) ---
    vec3 R = reflect(-V, N);
    float NoV = max(dot(N, V), 0.0);
    vec3 Fenv = F_Schlick(NoV, vec3(0.045));

    vec3 envDiff = evalStudioEnv(N, L, 0.92, false);
    vec3 envSpecBase = evalStudioEnv(R, L, roughBase, false);
    vec3 envSpecOil  = evalStudioEnv(R, L, roughOil, false);

    col += albedo * envDiff * ao * 0.52;
    col += envSpecBase * Fenv * ao * 0.35;
    col += envSpecOil * Fenv * oilWeight * (0.38 + 0.62 * ao) * 0.85;

    return col;
}

vec3 shadeBench(vec3 p, vec3 rd, StudioLights L) {
    vec3 V = -rd;

    // Subtle honed culinary slate / matte stone bench texture
    float g1 = fbm3(vec3(p.x * 3.2, 0.0, p.z * 3.2));
    float g2 = vnoise(vec3(p.x * 26.0, 1.3, p.z * 26.0));
    float grain = g1 * 0.65 + g2 * 0.35;

    // Subtle micro-normal perturbation on bench stone
    float e = 0.006;
    float gx = vnoise(vec3((p.x + e) * 26.0, 1.3, p.z * 26.0)) - g2;
    float gz = vnoise(vec3(p.x * 26.0, 1.3, (p.z + e) * 26.0)) - g2;
    vec3 N = safeNormalize(vec3(-gx * 0.08, 1.0, -gz * 0.08));

    vec3 baseCol;
    if (uLightMode == 1) {
        baseCol = mix(vec3(0.125), vec3(0.165), grain);
    } else {
        baseCol = mix(vec3(0.105, 0.098, 0.092), vec3(0.148, 0.138, 0.128), grain);
    }

    // Distance fade softly into the studio cyclorama backdrop
    float dist = length(p.xz);
    float rough = mix(0.38, 0.50, grain);

    // Smooth soft contact shadow + AO (zero stepped rings or jagged front rim)
    float ao = calcAO(p, vec3(0.0, 1.0, 0.0));
    float benchK = L.shadowSharpness * 0.58;
    float shKey = calcSoftShadow(p + vec3(0.0, 0.012, 0.0), L.keyDir, 0.024, 6.5, benchK);
    float shRim = calcSoftShadow(p + vec3(0.0, 0.012, 0.0), L.rimDir, 0.024, 6.0, 3.2);

    // Smooth analytical contact shadow directly beneath the specimen footprint (uses smooth base SDF)
    float dBase = smax(baseSpecimenSDF(p + vec3(0.0, 0.02, 0.0)), cutawayPlane(p), 0.06);
    float contactAO = smoothstep(-0.06, 0.52, dBase);
    float combinedAO = mix(ao, contactAO, 0.55) * (0.34 + 0.66 * contactAO);

    vec3 col = vec3(0.0);
    col += shadeDirectLight(N, V, L.keyDir,  L.keyCol,  baseCol, rough, 0.18, 0.14, vec3(0.0), 0.0, shKey);
    col += shadeDirectLight(N, V, L.fillDir, L.fillCol, baseCol, rough, 0.18, 0.10, vec3(0.0), 0.0, 0.45 + 0.55 * combinedAO);
    col += shadeDirectLight(N, V, L.rimDir,  L.rimCol,  baseCol, rough, 0.18, 0.14, vec3(0.0), 0.0, shRim);

    // Soft studio reflection & warm golden bounce from the fried specimen onto the bench
    vec3 R = reflect(-V, N);
    float NoV = max(dot(N, V), 0.0);
    vec3 F = F_Schlick(NoV, vec3(0.038));

    vec3 envDiff = evalStudioEnv(N, L, 0.9, false);
    vec3 envSpec = evalStudioEnv(R, L, rough, false);
    col += baseCol * envDiff * combinedAO * 0.50;
    col += envSpec * F * (0.35 + 0.65 * combinedAO) * 0.65;

    // Subtle warm bounced light from the golden crust onto nearby bench surface
    float bounceMask = smoothstep(0.75, 0.02, dBase) * (1.0 - smoothstep(-0.02, 0.08, -dBase));
    vec3 bounceCol = mix(vec3(0.26, 0.16, 0.06), vec3(0.18, 0.08, 0.02), clamp(uOpen, 0.0, 1.0));
    if (uLightMode == 1) bounceCol = vec3(0.10);
    col += bounceCol * bounceMask * 0.16 * (0.4 + 0.6 * shKey);

    // Seamless studio sweep transition into background
    float fog = smoothstep(3.2, 11.5, dist);
    vec3 bg = evalStudioEnv(rd, L, 0.5, true);
    return mix(col, bg, fog);
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// ============================================================================
// Camera & Main Raymarch
// ============================================================================

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // Gentle subtle studio orbit motion (zero-centered at uTime=0 for ideal hero frame)
    float sway = sin(uTime * 0.35) * 0.14;

    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up aimed onto burst steam blisters & oil-glistening craggy crust
        // with the crispy cutaway rim edge framing only the right ~1/4 of the shot
        ta = vec3(-0.14, 0.42, 0.20);
        vec3 off = vec3(0.08, 0.54, 1.02);
        off.xz = rot2(sway * 0.55) * off.xz;
        ro = ta + off;
        focal = 2.45;
    } else {
        // Hero 3/4 culinary studio framing showing full specimen, cutaway & crumbs
        ta = vec3(0.06, 0.27, 0.04);
        vec3 off = vec3(1.18, 0.98, 2.22);
        off.xz = rot2(sway) * off.xz;
        ro = ta + off;
        focal = 1.92;
    }

    vec3 ww = safeNormalize(ta - ro);
    vec3 uu = safeNormalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = safeNormalize(cross(uu, ww));
    vec3 rd = safeNormalize(uv.x * uu + uv.y * vv + focal * ww);

    StudioLights L = getStudioLights(uLightMode);

    // Raymarch scene
    float t = 0.0;
    bool hit = false;
    for (int i = 0; i < 150; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < SURF_EPS * (1.0 + t * 0.35)) {
            hit = true;
            break;
        }
        t += d;
        if (t > MAX_DIST) break;
    }

    vec3 col;
    if (!hit) {
        col = evalStudioEnv(rd, L, 0.5, true);
    } else {
        vec3 p = ro + rd * t;
        float dBench = p.y;
        float dFood = min(specimenSDF(p), crumbsSDF(p));

        if (dBench < dFood) {
            col = shadeBench(p, rd, L);
        } else {
            float eps = mix(0.0012, 0.0022, clamp(t * 0.25, 0.0, 1.0));
            vec3 nGeo = calcNormal(p, eps);
            col = shadeSpecimen(p, nGeo, rd, L);
        }
    }

    // Mode 1: Pure neutral grayscale check (preserve clean studio tonal range)
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Subtle photographic vignette (never crushing to black)
    vec2 q = gl_FragCoord.xy / res;
    float vig = 0.86 + 0.14 * safePow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // Calibrated exposure + ACES tone mapping (keeps hero lum cleanly inside 15..235)
    col *= 1.02;
    col = acesToneMap(col);

    // Lift ultra-deep shadows slightly above pure black & cap peak below clip
    col = mix(vec3(0.0045), vec3(0.88), col);

    // sRGB encode
    col = vec3(
        safePow(col.r, 1.0 / 2.2),
        safePow(col.g, 1.0 / 2.2),
        safePow(col.b, 1.0 / 2.2)
    );

    fragColor = vec4(col, 1.0);
}
