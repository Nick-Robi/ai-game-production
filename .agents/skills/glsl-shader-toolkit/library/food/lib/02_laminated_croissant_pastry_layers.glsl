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
// 02_laminated_croissant_pastry_layers.glsl
// Museum-grade 3D halved artisan butter croissant grounded on a studio bench.
// Glossy egg-washed overlapping rolled spiral pastry leaves, flaking papery
// shards, and a clean cross-section cutaway exposing concentric laminated
// butter-separated dough sheets arching around airy golden honeycomb alveoli.
// ============================================================================

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// --- Safe math helpers ---
vec3 safeNormalize(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

vec2 safeNormalize2(vec2 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec2(1.0, 0.0);
}

float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

float safePow(float x, float y) {
    return pow(max(x, 0.0), y);
}

float safeAtan(float y, float x) {
    return atan(y, abs(x) < 1e-6 && abs(y) < 1e-6 ? 1e-6 : x);
}

vec2 rotXZ(vec2 v, float a) {
    float c = cos(a), s = sin(a);
    return vec2(v.x * c - v.y * s, v.x * s + v.y * c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// --- Procedural hashes & noise ---
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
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
        p = p * 2.04 + vec3(13.7, 29.3, 41.1);
        a *= 0.5;
    }
    return v;
}

// Fast Voronoi returning vec2(f1, f2 - f1) for honeycomb alveoli walls
vec2 voronoiAlveoli(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.14 + 0.72 * o) - f;
            float d = dot(r, r);
            if (d < md1) {
                md2 = md1;
                md1 = d;
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    float d1 = safeSqrt(md1);
    float d2 = safeSqrt(md2);
    return vec2(d1, d2 - d1);
}

// ============================================================================
// Croissant Pose & Transform Helpers
// ============================================================================

struct CroissantPose {
    vec3 posA;
    float angA;
    vec3 posB;
    float angB;
    float openAmt;
};

CroissantPose getPose() {
    float op = clamp(uOpen, 0.0, 1.0);
    CroissantPose cp;
    // Left half (local q.x <= 0): angled +36..43 deg so its cut face & full crescent body face +Z
    cp.posA = vec3(-0.24 - 0.14 * op, 0.0, 0.06 - 0.02 * op);
    cp.angA = 0.62 + 0.12 * op;
    // Right half (local q.x >= 0): angled -50..-57 deg so its laminated honeycomb cutaway faces +Z
    cp.posB = vec3(0.24 + 0.15 * op, 0.0, 0.14 + 0.04 * op);
    cp.angB = -0.88 - 0.12 * op;
    cp.openAmt = op;
    return cp;
}

vec3 toLocalHalf(vec3 p, vec3 pos, float ang) {
    vec3 q = p - pos;
    q.xz = rotXZ(q.xz, -ang);
    return q;
}

// ============================================================================
// Laminated Honeycomb Cross-Section Field
// Returns vec4(cavityDepth, sheetWall, alveolusMask, crustRing)
// ============================================================================
vec4 evalCrossSectionField(vec2 uv, float openAmt, float halfSign) {
    // Shift spiral core slightly lower to match oven-sprung arch
    vec2 core = vec2(0.02 * halfSign, -0.10);
    vec2 p2 = uv - core;

    // Gentle organic dough-rise undulation
    vec2 warp = vec2(
        sin(p2.y * 4.8 + 0.7 * halfSign) * 0.055 + (noise2(p2 * 3.4 + 2.1) - 0.5) * 0.09,
        cos(p2.x * 4.4 - 0.5 * halfSign) * 0.055 + (noise2(p2 * 3.4 + 9.3) - 0.5) * 0.09
    );
    vec2 pw = p2 + warp;

    float r = length(pw);
    float ang = safeAtan(pw.y, pw.x);
    float rCrust = length(uv);

    // Concentric spiral dough lamination (11-12 primary rolled sheets)
    float spiralPhase = r * 11.2 + (ang / TAU) * 1.0 * halfSign;
    float spiralWave = abs(sin(spiralPhase * PI));
    // Crisp wafer-thin laminated dough sheet walls
    float sheetWall = 1.0 - smoothstep(0.05, 0.24, spiralWave);
    float sheetOpen = smoothstep(0.10, 0.36, spiralWave);

    // Secondary finer butter-separated sub-laminae
    float fineWave = abs(sin((r * 26.0 + (ang / TAU) * 2.0 * halfSign + 0.35 * noise2(pw * 6.0)) * PI));
    float fineSheet = 1.0 - smoothstep(0.04, 0.22, fineWave);

    // Tangentially-elongated honeycomb alveoli via dual-scale Voronoi
    vec2 v1 = voronoiAlveoli(pw * vec2(6.4, 7.6) + vec2(3.1 * halfSign, 1.7));
    vec2 v2 = voronoiAlveoli(pw * vec2(13.2, 14.8) + vec2(7.3, -2.4 * halfSign));

    float cellOpen1 = smoothstep(0.07, 0.26, v1.y);
    float cellOpen2 = smoothstep(0.06, 0.24, v2.y);

    // Interior crumb zone (leaves crisp laminated outer crust collar)
    float crumbZone = smoothstep(0.93, 0.72, rCrust);
    // Airier larger pockets in the center, tighter near the crust
    float airiness = mix(0.65, 1.0, smoothstep(0.75, 0.15, r));

    float macroAlv = sheetOpen * cellOpen1 * crumbZone * airiness;
    float microAlv = (1.0 - fineSheet * 0.7) * cellOpen2 * crumbZone * 0.65;
    float alv = clamp(macroAlv * 0.88 + microAlv * 0.42, 0.0, 1.0);

    // Crisp outer crust rim mask
    float crustRing = smoothstep(0.76, 0.96, rCrust);

    // Physical cavity depth carved into cut face
    float depth = (macroAlv * (0.046 + 0.026 * openAmt) + microAlv * (0.016 + 0.008 * openAmt));
    // Slight thin laminated step grooves even in the outer crust collar
    float crustGroove = (1.0 - smoothstep(0.05, 0.20, fineWave)) * crustRing * (0.009 + 0.007 * openAmt);
    depth += crustGroove;

    return vec4(depth, clamp(sheetWall + fineSheet * 0.45, 0.0, 1.0), alv, crustRing);
}

// ============================================================================
// Single Croissant Half SDF (distance-only for fast raymarching)
// halfSign: -1.0 for left half (q.x <= 0), +1.0 for right half (q.x >= 0)
// ============================================================================
float sdCroissantHalf(vec3 q, float halfSign, float openAmt) {
    // Bounding sphere quick reject
    vec3 bCenter = vec3(0.48 * halfSign, 0.30, 0.04);
    float dBound = length(q - bCenter) - 0.88;
    if (dBound > 0.25) return dBound;

    // Crescent spine coordinates
    float halfLen = 1.08;
    float s = q.x / halfLen;
    float sClamped = clamp(s, -0.97, 0.97);
    float dxEnd = (s - sClamped) * halfLen;

    // Parabolic crescent curve in XZ (tips curl gently forward)
    float zSpine = 0.25 * q.x * q.x - 0.08;
    float slope = 0.50 * q.x;
    float invSlope = 1.0 / safeSqrt(1.0 + slope * slope);
    float u = (q.z - zSpine) * invSlope;

    // Plump oval cross-section tapering toward pointed tips
    float t = clamp(abs(sClamped), 0.0, 1.0);
    float taper = safePow(max(1.0 - t * t, 0.0), 0.58);
    float rx = 0.38 * taper + 0.035;
    float ry = 0.34 * taper + 0.032;
    float yCenter = 0.285 * taper + 0.040;
    float v = q.y - yCenter;

    // Normalized cross-section coordinates
    vec2 uv = vec2(u / max(rx, 0.01), v / max(ry, 0.01));

    // Base smooth ovaloid distance
    float k0 = length(vec3(dxEnd / max(rx, 0.04), uv.x, uv.y));
    float dBody = (k0 - 1.0) * min(rx, ry) * 0.92;

    // Overlapping rolled spiral pastry leaves (stepped wraps from center to tips)
    float wrapCoord = abs(s) * 4.4 - 0.14 * clamp(uv.x, -1.0, 1.0) + 0.06 * sin(q.z * 5.0);
    float bandF = fract(wrapCoord);
    // Smooth terraced wrap profile: crisp lip near bandF=0.92, tuck groove at bandF=0.08
    float lip = smoothstep(0.0, 0.16, bandF) * (1.0 - 0.35 * smoothstep(0.16, 0.88, bandF));
    float curlLip = exp(-safePow((bandF - 0.88) * 7.5, 2.0)) * (0.014 + 0.010 * openAmt);
    float wrapDisp = (lip - 0.52) * 0.034 * taper + curlLip * taper;

    // Central crown peak (rolled triangle tip resting on top center)
    float crown = exp(-s * s * 14.0) * smoothstep(0.15, 0.85, uv.y) * 0.022;

    // Flaking papery shards & lamination relief along wrap edges
    float edgeMask = smoothstep(0.72, 0.94, bandF) + smoothstep(0.14, 0.0, bandF);
    float flakeNoise = noise3(q * vec3(14.0, 22.0, 14.0) + vec3(0.0, halfSign * 3.1, 0.0));
    float flakeLift = smoothstep(0.58, 0.92, flakeNoise) * edgeMask * (0.012 + 0.014 * openAmt) * taper;

    // Subtle oven-baked blister undulation on exterior
    float blister = (noise3(q * 9.5) - 0.5) * 0.011 * taper;

    // Combine exterior relief (damped near bottom baked base)
    float topMask = smoothstep(0.02, 0.14, q.y);
    dBody -= (wrapDisp + crown + flakeLift + blister) * topMask;

    // Smoothly flatten bottom against the baking sheet / studio bench (y = 0)
    dBody = smax(dBody, -q.y, 0.042);

    // Cut cross-section plane at q.x = 0 with real 3D carved honeycomb alveoli
    float dPlane = -q.x * halfSign;
    // Only evaluate detailed honeycomb relief near the cut plane for speed
    if (abs(dPlane) < 0.14 && k0 < 1.25) {
        vec4 cs = evalCrossSectionField(uv, openAmt, halfSign);
        float cutDepth = cs.x;
        // Slight crisp flaky collar overhang at outer crust rim
        float rimCollar = cs.w * (0.008 + 0.006 * openAmt) * topMask;
        dPlane += (cutDepth - rimCollar) * 0.72;
    }

    // Smooth intersection of body and cut plane (crisp cut edge)
    float dHalf = smax(dBody, dPlane, 0.008);
    return dHalf * 0.72;
}

// ============================================================================
// Scattered Crisp Golden Pastry Flakes / Crumbs on the Studio Bench
// ============================================================================
float sdCrumbs(vec3 p, float openAmt) {
    // Quick vertical reject above crumbs
    if (p.y > 0.09) return p.y - 0.05;

    float d = 1e5;
    // 6 deterministic crisp flaky pastry shards resting near the cut seam
    vec3 c0 = vec3(0.01, 0.009, 0.36 + 0.04 * openAmt);
    vec3 c1 = vec3(-0.12 - 0.04 * openAmt, 0.007, 0.44);
    vec3 c2 = vec3(0.16 + 0.04 * openAmt, 0.008, 0.47);
    vec3 c3 = vec3(0.04, 0.006, 0.56);
    vec3 c4 = vec3(-0.28, 0.007, 0.34);
    vec3 c5 = vec3(0.32 + 0.05 * openAmt, 0.006, 0.38);

    vec3 q;
    q = p - c0; q.xz = rotXZ(q.xz, 0.5);
    d = min(d, length(q / vec3(0.032, 0.008, 0.020)) * 0.008 - 0.008);

    q = p - c1; q.xz = rotXZ(q.xz, -0.8);
    d = min(d, length(q / vec3(0.024, 0.006, 0.015)) * 0.006 - 0.006);

    q = p - c2; q.xz = rotXZ(q.xz, 1.1);
    d = min(d, length(q / vec3(0.028, 0.007, 0.017)) * 0.007 - 0.007);

    q = p - c3; q.xz = rotXZ(q.xz, 0.2);
    d = min(d, length(q / vec3(0.018, 0.005, 0.012)) * 0.005 - 0.005);

    q = p - c4; q.xz = rotXZ(q.xz, -0.4);
    d = min(d, length(q / vec3(0.022, 0.006, 0.013)) * 0.006 - 0.006);

    q = p - c5; q.xz = rotXZ(q.xz, 0.9);
    d = min(d, length(q / vec3(0.020, 0.005, 0.014)) * 0.005 - 0.005);

    return max(d, -p.y);
}

// ============================================================================
// Distance-Only Scene Map (fast & Lipschitz-safe)
// ============================================================================
float mapHero(vec3 p) {
    CroissantPose cp = getPose();
    vec3 qA = toLocalHalf(p, cp.posA, cp.angA);
    vec3 qB = toLocalHalf(p, cp.posB, cp.angB);
    float dA = sdCroissantHalf(qA, -1.0, cp.openAmt);
    float dB = sdCroissantHalf(qB,  1.0, cp.openAmt);
    float dC = sdCrumbs(p, cp.openAmt);
    return min(min(dA, dB), dC);
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// Normal bug guard: tetrahedron finite differences with unit-sign weights
vec3 calcNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return safeNormalize(
        k.xyy * map(p + k.xyy * eps) +
        k.yyx * map(p + k.yyx * eps) +
        k.yxy * map(p + k.yxy * eps) +
        k.xxx * map(p + k.xxx * eps)
    );
}

// ============================================================================
// Soft Shadows & Ambient Occlusion (smooth, ring-free)
// ============================================================================
float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    float ph = 1e10;
    for (int i = 0; i < 42; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        float y = h * h / max(2.0 * ph, 1e-6);
        float d = safeSqrt(h * h - y * y);
        res = min(res, k * d / max(t - y, 1e-4));
        ph = h;
        t += clamp(h, 0.012, 0.16);
        if (t > tMax || res < 0.002) break;
    }
    res = clamp(res, 0.0, 1.0);
    return res * res * (3.0 - 2.0 * res);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.014 + 0.042 * float(i) * float(i);
        float d = map(p + n * h);
        occ += max(h - d, 0.0) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.1 * occ, 0.12, 1.0);
}

// Smooth analytical bench contact AO (zero stepped rings)
float calcBenchContactAO(vec3 p) {
    float d1 = mapHero(p + vec3(0.0, 0.035, 0.0));
    float d2 = mapHero(p + vec3(0.0, 0.12, 0.0));
    float d3 = mapHero(p + vec3(0.0, 0.28, 0.0));
    float ao = smoothstep(0.0, 0.18, d1) * 0.45
             + smoothstep(0.0, 0.34, d2) * 0.35
             + smoothstep(0.0, 0.58, d3) * 0.20;
    return clamp(0.18 + 0.82 * ao, 0.18, 1.0);
}

// ============================================================================
// Procedural Studio Sky: Softboxes + Negative-Fill Flags
// ============================================================================
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    vec3 dir = safeNormalize(rd);
    float y = dir.y;

    // Base studio cyclorama dome (smooth across horizon, no flat bands)
    vec3 skyLow  = vec3(0.11, 0.106, 0.102);
    vec3 skyHigh = vec3(0.23, 0.225, 0.220);
    if (lightMode == 1) {
        skyLow  = vec3(0.13, 0.13, 0.13);
        skyHigh = vec3(0.25, 0.25, 0.25);
    } else if (lightMode == 2) {
        skyLow  = vec3(0.065, 0.062, 0.058);
        skyHigh = vec3(0.14, 0.14, 0.145);
    } else if (lightMode == 3) {
        skyLow  = vec3(0.05, 0.052, 0.058);
        skyHigh = vec3(0.11, 0.115, 0.13);
    }
    vec3 col = mix(skyLow, skyHigh, smoothstep(-0.35, 0.78, y));

    // Helper softbox lobes (kept elevated above horizon to avoid background horizon artifacts)
    vec3 keyDir  = safeNormalize(vec3(-0.62, 0.68, 0.40));
    vec3 fillDir = safeNormalize(vec3( 0.78, 0.46, 0.44));
    vec3 rimDir  = safeNormalize(vec3( 0.28, 0.66, -0.70));
    vec3 topDir  = safeNormalize(vec3(-0.05, 0.96, 0.25));

    vec3 keyCol  = vec3(1.18, 1.07, 0.94);
    vec3 fillCol = vec3(0.42, 0.47, 0.54);
    vec3 rimCol  = vec3(1.05, 0.95, 0.82);

    if (lightMode == 1) { // Neutral grayscale studio
        keyCol  = vec3(1.05);
        fillCol = vec3(0.50);
        rimCol  = vec3(0.85);
    } else if (lightMode == 2) { // Grazing raking side light
        keyDir  = safeNormalize(vec3(-0.92, 0.24, 0.30));
        fillDir = safeNormalize(vec3( 0.85, 0.28, 0.44));
        rimDir  = safeNormalize(vec3( 0.52, 0.36, -0.78));
        keyCol  = vec3(1.38, 1.18, 0.96);
        fillCol = vec3(0.22, 0.25, 0.30);
        rimCol  = vec3(0.88, 0.82, 0.74);
    } else if (lightMode == 3) { // Backlit / rim
        keyDir  = safeNormalize(vec3(-0.45, 0.45, 0.77));
        fillDir = safeNormalize(vec3( 0.60, 0.35, 0.72));
        rimDir  = safeNormalize(vec3( 0.08, 0.42, -0.90));
        keyCol  = vec3(0.40, 0.42, 0.46);
        fillCol = vec3(0.26, 0.29, 0.34);
        rimCol  = vec3(1.75, 1.50, 1.18);
    }

    // Soft rectangular-feel softbox falloffs
    float sKey  = smoothstep(0.76, 0.96, dot(dir, keyDir));
    float sFill = smoothstep(0.68, 0.94, dot(dir, fillDir));
    float sRim  = smoothstep(0.72, 0.95, dot(dir, rimDir));
    float sTop  = smoothstep(0.78, 0.97, dot(dir, topDir));

    col += keyCol  * sKey  * 1.65;
    col += fillCol * sFill * 0.95;
    col += rimCol  * sRim  * 1.45;
    col += vec3(0.55, 0.54, 0.52) * sTop * (lightMode == 3 ? 0.35 : 0.75);

    // Negative-fill flags on lower sides for crisp pastry contrast
    float negFlagL = smoothstep(0.70, 0.94, dot(dir, safeNormalize(vec3(-0.92, 0.08, -0.35))));
    float negFlagR = smoothstep(0.72, 0.95, dot(dir, safeNormalize(vec3( 0.94, 0.06, -0.25))));
    col *= (1.0 - 0.52 * negFlagL) * (1.0 - 0.46 * negFlagR);

    return max(col, vec3(0.02));
}

// ============================================================================
// Lighting Setup per uLightMode
// ============================================================================
struct StudioLights {
    vec3 keyDir;  vec3 keyCol;
    vec3 fillDir; vec3 fillCol;
    vec3 rimDir;  vec3 rimCol;
};

StudioLights getLights(int mode) {
    StudioLights L;
    if (mode == 1) { // Neutral grayscale
        L.keyDir  = safeNormalize(vec3(-0.60, 0.70, 0.39));
        L.keyCol  = vec3(2.15);
        L.fillDir = safeNormalize(vec3( 0.76, 0.44, 0.48));
        L.fillCol = vec3(0.72);
        L.rimDir  = safeNormalize(vec3( 0.26, 0.55, -0.79));
        L.rimCol  = vec3(1.15);
    } else if (mode == 2) { // Grazing raking
        L.keyDir  = safeNormalize(vec3(-0.92, 0.25, 0.30));
        L.keyCol  = vec3(2.85, 2.42, 1.96);
        L.fillDir = safeNormalize(vec3( 0.80, 0.36, 0.48));
        L.fillCol = vec3(0.36, 0.40, 0.46);
        L.rimDir  = safeNormalize(vec3( 0.48, 0.34, -0.81));
        L.rimCol  = vec3(1.25, 1.12, 0.96);
    } else if (mode == 3) { // Backlit / rim
        L.keyDir  = safeNormalize(vec3(-0.48, 0.48, 0.74));
        L.keyCol  = vec3(0.78, 0.80, 0.84);
        L.fillDir = safeNormalize(vec3( 0.64, 0.36, 0.68));
        L.fillCol = vec3(0.42, 0.46, 0.52);
        L.rimDir  = safeNormalize(vec3( 0.06, 0.40, -0.91));
        L.rimCol  = vec3(3.40, 2.82, 2.12);
    } else { // 0: Hero studio
        L.keyDir  = safeNormalize(vec3(-0.58, 0.70, 0.42));
        L.keyCol  = vec3(2.38, 2.14, 1.86);
        L.fillDir = safeNormalize(vec3( 0.78, 0.44, 0.45));
        L.fillCol = vec3(0.62, 0.70, 0.80);
        L.rimDir  = safeNormalize(vec3( 0.26, 0.56, -0.79));
        L.rimCol  = vec3(1.65, 1.46, 1.20);
    }
    return L;
}

// ============================================================================
// Physically-Inspired Shading (GGX + Clearcoat Egg Wash + Crumb SSS)
// ============================================================================
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 f0) {
    return f0 + (1.0 - f0) * safePow(1.0 - clamp(VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectBRDF(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float rough, vec3 f0,
    float coatWeight, float coatRough,
    float sssWeight, vec3 sssCol
) {
    vec3 H = safeNormalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Base specular + diffuse
    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, f0);
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 diff = (1.0 - F) * albedo / PI;

    // Glossy baked egg-wash clearcoat on exterior pastry ridges
    vec3 coat = vec3(0.0);
    if (coatWeight > 0.001) {
        float Dc = D_GGX(NoH, coatRough);
        float Gc = G_Smith(NoV, NoL, coatRough);
        vec3  Fc = F_Schlick(VoH, vec3(0.045));
        coat = coatWeight * (Dc * Gc * Fc) / max(4.0 * NoV * NoL, 1e-4);
    }

    // Warm butter-crumb subsurface / wrap translucency
    float wrap = max((dot(N, L) + 0.45) / 1.45, 0.0);
    float backLit = safePow(max(dot(V, -L + N * 0.35), 0.0), 2.5);
    vec3 sss = sssWeight * sssCol * (wrap * 0.28 + backLit * 0.55) / PI;

    return ((diff + spec + coat) * NoL + sss) * lightCol;
}

// ============================================================================
// Material Evaluation at Hit Point (Croissant Exterior, Cutaway, Crumbs, Bench)
// ============================================================================
struct SurfaceMat {
    vec3 albedo;
    float rough;
    vec3 f0;
    float coatWeight;
    float coatRough;
    float sssWeight;
    vec3 sssCol;
    vec3 bumpN;
    float cavityAO;
};

SurfaceMat evalCroissantMaterial(vec3 p, vec3 N, vec3 q, float halfSign, float openAmt, bool isCrumb) {
    SurfaceMat m;
    m.f0 = vec3(0.04);
    m.coatWeight = 0.0;
    m.coatRough = 0.24;
    m.sssWeight = 0.0;
    m.sssCol = vec3(0.95, 0.62, 0.22);
    m.bumpN = N;
    m.cavityAO = 1.0;

    if (isCrumb) {
        float g = fbm3(p * 38.0);
        m.albedo = mix(vec3(0.58, 0.32, 0.11), vec3(0.84, 0.58, 0.26), g);
        m.rough = mix(0.42, 0.68, g);
        m.coatWeight = 0.25;
        m.coatRough = 0.30;
        m.sssWeight = 0.25;
        return m;
    }

    // Spine & cross-section coordinates
    float halfLen = 1.08;
    float s = q.x / halfLen;
    float sClamped = clamp(s, -0.97, 0.97);
    float zSpine = 0.25 * q.x * q.x - 0.08;
    float slope = 0.50 * q.x;
    float invSlope = 1.0 / safeSqrt(1.0 + slope * slope);
    float u = (q.z - zSpine) * invSlope;
    float t = clamp(abs(sClamped), 0.0, 1.0);
    float taper = safePow(max(1.0 - t * t, 0.0), 0.58);
    float rx = 0.38 * taper + 0.035;
    float ry = 0.34 * taper + 0.032;
    float yCenter = 0.285 * taper + 0.040;
    float v = q.y - yCenter;
    vec2 uv = vec2(u / max(rx, 0.01), v / max(ry, 0.01));

    // Detect whether this hit is on the cut cross-section face vs. exterior crust
    // Local cut face sits near q.x * halfSign in [0.0, 0.12] (covers carved honeycomb pockets)
    float cutDist = q.x * halfSign;
    float cutMask = smoothstep(0.115, 0.025, cutDist);
    // Also check normal alignment with cut plane (-halfSign in local X)
    vec3 cutNormalWorld = vec3(-halfSign, 0.0, 0.0);
    CroissantPose cp = getPose();
    float ang = halfSign < 0.0 ? cp.angA : cp.angB;
    cutNormalWorld.xz = rotXZ(cutNormalWorld.xz, ang);
    cutNormalWorld = safeNormalize(cutNormalWorld);
    float cutFacing = smoothstep(0.05, 0.50, dot(N, cutNormalWorld));
    float isCut = clamp(cutMask * (0.55 + 0.45 * cutFacing), 0.0, 1.0);

    // --- 1. Exterior: Golden-Brown Glossy Egg-Washed Rolled Pastry ---
    float wrapCoord = abs(s) * 4.4 - 0.14 * clamp(uv.x, -1.0, 1.0) + 0.06 * sin(q.z * 5.0);
    float bandF = fract(wrapCoord);
    float creaseMask = smoothstep(0.24, 0.0, bandF); // pale golden tuck crease
    float ridgeMask  = smoothstep(0.55, 0.92, bandF); // browned raised edge

    float bakeVar = fbm3(q * 7.5 + vec3(1.2, 0.4, 2.7));
    float microBlister = noise3(q * 36.0);
    float fineFlake = noise3(q * vec3(22.0, 48.0, 22.0));

    // Maillard browning gradient: darker glossy mahogany-amber on upper crown & wrap crests,
    // lighter honey-cream in the tucked fold creases and near the flat baked bottom
    float heightBake = smoothstep(0.03, 0.52, q.y) * (0.65 + 0.35 * bakeVar);
    float tipBake = smoothstep(0.55, 0.98, abs(s)) * 0.28;
    float brownFactor = clamp(heightBake * 0.85 + ridgeMask * 0.25 + tipBake - creaseMask * 0.52, 0.0, 1.0);

    vec3 colCrease = vec3(0.84, 0.63, 0.31); // pale buttery-gold crease
    vec3 colGolden = vec3(0.62, 0.33, 0.11); // rich golden-amber crust
    vec3 colDark   = vec3(0.30, 0.11, 0.032); // deep caramelized Maillard crest
    vec3 extAlbedo = mix(colCrease, colGolden, smoothstep(0.05, 0.55, brownFactor));
    extAlbedo = mix(extAlbedo, colDark, smoothstep(0.52, 0.96, brownFactor));

    // Papery flaking shards along wrap lips are slightly paler & drier
    float shardEdge = smoothstep(0.76, 0.94, bandF) * smoothstep(0.56, 0.86, fineFlake);
    extAlbedo = mix(extAlbedo, vec3(0.78, 0.54, 0.24), shardEdge * 0.45);
    // Tiny toasted micro-blister speckles
    extAlbedo *= mix(0.88, 1.08, smoothstep(0.35, 0.82, microBlister));

    // Egg-wash gloss: high clearcoat on browned crowns, matte in creases & papery flakes
    float extRough = mix(0.46, 0.25, brownFactor);
    extRough = mix(extRough, 0.62, shardEdge * 0.75 + creaseMask * 0.45);
    float extCoat = clamp((0.80 - creaseMask * 0.70 - shardEdge * 0.60) * smoothstep(0.05, 0.25, q.y), 0.05, 0.80);
    float extCoatRough = mix(0.24, 0.14, brownFactor);

    // --- 2. Cutaway Cross-Section: Laminated Sheets & Golden Honeycomb Alveoli ---
    vec4 cs = evalCrossSectionField(uv, openAmt, halfSign);
    float sheetWall = cs.y;
    float alvMask   = cs.z;
    float crustRing = cs.w;

    float crumbTex = fbm2(uv * 16.0 + vec2(halfSign * 3.7, 1.4));
    // Warm ivory-butter dough sheets vs. glowing golden-honey alveoli walls
    vec3 colDoughSheet = vec3(0.94, 0.81, 0.52);
    vec3 colButterGlow = vec3(0.82, 0.58, 0.24);
    vec3 colCavityDeep = vec3(0.36, 0.19, 0.055);

    vec3 cutAlbedo = mix(colButterGlow, colDoughSheet, clamp(sheetWall * 0.88 + 0.12 * crumbTex, 0.0, 1.0));
    // Deepen inside alveoli pockets for rich 3D depth
    cutAlbedo = mix(cutAlbedo, colCavityDeep, alvMask * 0.64);
    // Transition smoothly into the crisp flaky golden-brown crust collar at the rim
    cutAlbedo = mix(cutAlbedo, extAlbedo * 0.95, smoothstep(0.48, 0.95, crustRing));

    // Subtle buttery sheen on smooth stretched alveoli walls, softer matte on cut dough edges
    float cutRough = mix(0.56, 0.34, alvMask * 0.7);
    cutRough = mix(cutRough, 0.48, crustRing);
    float cutAO = mix(1.0, 0.38, alvMask * 0.85);

    // --- Blend Exterior & Cutaway ---
    m.albedo     = mix(extAlbedo, cutAlbedo, isCut);
    m.rough      = mix(extRough, cutRough, isCut);
    m.coatWeight = mix(extCoat, 0.06 * (1.0 - crustRing), isCut);
    m.coatRough  = mix(extCoatRough, 0.32, isCut);
    m.sssWeight  = mix(0.18, 0.72 * (1.0 - crustRing * 0.65), isCut);
    m.sssCol     = mix(vec3(0.82, 0.42, 0.12), vec3(1.0, 0.76, 0.30), isCut);
    m.cavityAO   = mix(1.0 - creaseMask * 0.32, cutAO, isCut);

    // Micro-bump detail (lamination striations & baked micro-blisters)
    float eps = 0.0025;
    float b0, bx, by, bz;
    if (isCut > 0.5) {
        // Fine concentric micro-laminae & silky alveolus wall ripples
        vec2 p2 = uv - vec2(0.02 * halfSign, -0.10);
        float r0 = length(p2);
        float lam0 = sin(r0 * 140.0 + fbm2(uv * 18.0) * 4.0) * 0.35 + fbm2(uv * 32.0) * 0.65;
        vec2 uvX = uv + vec2(eps * 2.5, 0.0);
        vec2 uvY = uv + vec2(0.0, eps * 2.5);
        float lamX = sin(length(uvX - vec2(0.02 * halfSign, -0.10)) * 140.0 + fbm2(uvX * 18.0) * 4.0) * 0.35 + fbm2(uvX * 32.0) * 0.65;
        float lamY = sin(length(uvY - vec2(0.02 * halfSign, -0.10)) * 140.0 + fbm2(uvY * 18.0) * 4.0) * 0.35 + fbm2(uvY * 32.0) * 0.65;
        vec3 localGrad = vec3(0.0, lamY - lam0, lamX - lam0);
        localGrad.xz = rotXZ(localGrad.xz, ang);
        m.bumpN = safeNormalize(N - localGrad * (0.28 + 0.14 * openAmt));
    } else {
        // Crisp blistered egg-wash skin + delicate flaky layer ridges
        b0 = noise3(q * 42.0) * 0.6 + noise3(q * vec3(18.0, 56.0, 18.0)) * 0.4;
        bx = noise3((q + vec3(eps, 0.0, 0.0)) * 42.0) * 0.6 + noise3((q + vec3(eps, 0.0, 0.0)) * vec3(18.0, 56.0, 18.0)) * 0.4;
        by = noise3((q + vec3(0.0, eps, 0.0)) * 42.0) * 0.6 + noise3((q + vec3(0.0, eps, 0.0)) * vec3(18.0, 56.0, 18.0)) * 0.4;
        bz = noise3((q + vec3(0.0, 0.0, eps)) * 42.0) * 0.6 + noise3((q + vec3(0.0, 0.0, eps)) * vec3(18.0, 56.0, 18.0)) * 0.4;
        vec3 gLoc = vec3(bx - b0, by - b0, bz - b0);
        gLoc.xz = rotXZ(gLoc.xz, ang);
        m.bumpN = safeNormalize(N - gLoc * 0.42);
    }

    return m;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Camera Setup (uCamMode: 0=hero framing, 1=~2.5x macro close-up)
// ============================================================================
void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    CroissantPose cp = getPose();
    float sway = sin(uTime * 0.25) * 0.025;

    if (uCamMode == 1) {
        // ~2.5x macro close-up aimed dead-center onto Half B's 3D laminated honeycomb cutaway + flaky rim
        vec2 localCutCenterXZ = rotXZ(vec2(0.0, -0.08), cp.angB);
        ta = cp.posB + vec3(localCutCenterXZ.x, 0.31, localCutCenterXZ.y);
        vec2 cutNormalXZ = rotXZ(vec2(-1.0, 0.0), cp.angB);
        vec3 viewDir = safeNormalize(vec3(cutNormalXZ.x + sway * 0.4, 0.14, cutNormalXZ.y));
        ro = ta + viewDir * 0.96;
        fov = 0.72;
    } else {
        // Hero 3/4 studio framing showing BOTH full curved crescent halves (tips uncropped) + angled cutaways
        ta = vec3(-0.04, 0.22, -0.06);
        ro = vec3(0.02 + sway * 1.4, 1.18, 3.05);
        fov = 0.92;
    }
}

// ============================================================================
// Main Raymarching & Rendering
// ============================================================================
void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 ww = safeNormalize(ta - ro);
    vec3 uu = safeNormalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = safeNormalize(uv.x * uu + uv.y * vv + (1.0 / max(fov, 0.1)) * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 22.0;
    bool hit = false;
    for (int i = 0; i < 115; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00055 * (1.0 + 0.35 * t)) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    StudioLights L = getLights(uLightMode);
    vec3 col = sampleStudioEnv(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        // Determine if hit is studio bench (y = 0) or croissant/crumbs
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            vec3 N = vec3(0.0, 1.0, 0.0);
            // Subtle honed warm-gray stone studio bench with micro-grain
            float grain = fbm2(p.xz * 7.5) * 0.55 + noise2(p.xz * 28.0) * 0.45;
            vec3 benchCol = mix(vec3(0.16, 0.155, 0.148), vec3(0.20, 0.193, 0.184), grain);
            if (uLightMode == 1) {
                benchCol = mix(vec3(0.18), vec3(0.22), grain);
            } else if (uLightMode == 3) {
                benchCol = mix(vec3(0.10, 0.102, 0.108), vec3(0.135, 0.138, 0.145), grain);
            }
            float benchRough = mix(0.58, 0.72, grain);

            // Smooth soft contact shadow + analytical contact AO (zero stepped rings)
            float shKey  = calcSoftShadow(p + N * 0.004, L.keyDir,  0.018, 3.2, 6.5);
            float shFill = calcSoftShadow(p + N * 0.004, L.fillDir, 0.022, 3.2, 4.5);
            float shRim  = calcSoftShadow(p + N * 0.004, L.rimDir,  0.022, 3.2, 5.5);
            float cAO    = calcBenchContactAO(p);

            vec3 direct = vec3(0.0);
            direct += evalDirectBRDF(N, V, L.keyDir,  L.keyCol,  benchCol, benchRough, vec3(0.03), 0.0, 0.4, 0.0, vec3(0.0)) * shKey;
            direct += evalDirectBRDF(N, V, L.fillDir, L.fillCol, benchCol, benchRough, vec3(0.03), 0.0, 0.4, 0.0, vec3(0.0)) * shFill;
            direct += evalDirectBRDF(N, V, L.rimDir,  L.rimCol,  benchCol, benchRough, vec3(0.03), 0.0, 0.4, 0.0, vec3(0.0)) * shRim;

            vec3 R = reflect(-V, N);
            vec3 envDiff = sampleStudioEnv(N, uLightMode) * benchCol * 0.48;
            vec3 envSpec = sampleStudioEnv(R, uLightMode) * F_Schlick(max(dot(N, V), 0.0), vec3(0.03)) * (1.0 - benchRough) * 0.55;

            col = (direct + envDiff + envSpec) * cAO;

            // Gentle studio cyclorama horizon blend so bench meets studio backdrop seamlessly (no hard band)
            float distFade = smoothstep(2.0, 7.2, length(p.xz));
            vec3 horizonCol = sampleStudioEnv(rd, uLightMode);
            col = mix(col, horizonCol, distFade);
        } else {
            // Identify which croissant half or crumb was hit
            CroissantPose cp = getPose();
            vec3 qA = toLocalHalf(p, cp.posA, cp.angA);
            vec3 qB = toLocalHalf(p, cp.posB, cp.angB);
            float dA = sdCroissantHalf(qA, -1.0, cp.openAmt);
            float dB = sdCroissantHalf(qB,  1.0, cp.openAmt);
            float dC = sdCrumbs(p, cp.openAmt);

            bool isCrumb = (dC < dA) && (dC < dB);
            bool isHalfA = (!isCrumb) && (dA < dB);
            vec3 q = isHalfA ? qA : qB;
            float halfSign = isHalfA ? -1.0 : 1.0;

            float nEps = (uCamMode == 1) ? 0.0008 : 0.0014;
            vec3 N = calcNormal(p, nEps);
            SurfaceMat mat = evalCroissantMaterial(p, N, q, halfSign, cp.openAmt, isCrumb);
            vec3 Nb = mat.bumpN;

            // Shadows & AO
            float shKey  = calcSoftShadow(p + N * 0.005, L.keyDir,  0.015, 2.8, 9.0);
            float shFill = calcSoftShadow(p + N * 0.005, L.fillDir, 0.020, 2.8, 6.0);
            float shRim  = calcSoftShadow(p + N * 0.005, L.rimDir,  0.020, 2.8, 7.5);
            float ao     = calcAO(p, N) * mat.cavityAO;

            // Direct studio lights
            vec3 direct = vec3(0.0);
            direct += evalDirectBRDF(Nb, V, L.keyDir,  L.keyCol,  mat.albedo, mat.rough, mat.f0, mat.coatWeight, mat.coatRough, mat.sssWeight, mat.sssCol) * mix(0.18, 1.0, shKey);
            direct += evalDirectBRDF(Nb, V, L.fillDir, L.fillCol, mat.albedo, mat.rough, mat.f0, mat.coatWeight, mat.coatRough, mat.sssWeight, mat.sssCol) * mix(0.28, 1.0, shFill);
            direct += evalDirectBRDF(Nb, V, L.rimDir,  L.rimCol,  mat.albedo, mat.rough, mat.f0, mat.coatWeight, mat.coatRough, mat.sssWeight, mat.sssCol) * mix(0.16, 1.0, shRim);

            // Studio IBL (softbox reflections on egg-wash clearcoat + warm ambient fill)
            vec3 R = reflect(-V, Nb);
            float NoV = max(dot(Nb, V), 0.0);
            vec3 envDiff = sampleStudioEnv(Nb, uLightMode) * mat.albedo * 0.42;
            vec3 envBaseSpec = sampleStudioEnv(R, uLightMode) * F_Schlick(NoV, mat.f0) * (1.0 - mat.rough * 0.72) * 0.50;
            vec3 envCoatSpec = sampleStudioEnv(R, uLightMode) * F_Schlick(NoV, vec3(0.045)) * mat.coatWeight * (1.0 - mat.coatRough * 0.65) * 0.70;

            // Warm bounce from studio bench onto lower croissant underside
            float bounceMask = clamp(-Nb.y * 0.5 + 0.5, 0.0, 1.0);
            vec3 benchBounce = mat.albedo * vec3(0.16, 0.14, 0.12) * bounceMask * 0.55;

            col = direct * mix(0.55, 1.0, ao) + (envDiff + envBaseSpec + envCoatSpec + benchBounce) * ao;
        }
    }

    // Calibrated studio exposure & ACES filmic tone mapping (hero lum 15-235, 0% clipped)
    float exposure = (uLightMode == 3) ? 0.88 : 0.85;
    col *= exposure;
    col = acesFilm(col);

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Neutral grayscale post-calibration when uLightMode == 1
    if (uLightMode == 1) {
        float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(luma);
    }

    // sRGB output encoding with gentle floor/ceiling calibration (hero lum cleanly within 15-235)
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    col = clamp(col * 0.90 + 0.025, 0.025, 0.915);

    fragColor = vec4(col, 1.0);
}
