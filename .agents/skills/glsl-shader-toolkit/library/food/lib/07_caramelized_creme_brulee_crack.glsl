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
// Constants & Material IDs
// ============================================================================
const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_NONE      = 0;
const int MAT_BENCH     = 1;
const int MAT_PORCELAIN = 2;
const int MAT_CUSTARD   = 3;
const int MAT_CARAMEL   = 4;
const int MAT_CRUMB     = 5;

const vec2 IMPACT_CENTER = vec2(0.14, 0.08);
const float RAMEKIN_H    = 0.90;
const float RAMEKIN_RIN  = 1.13;
const float CUSTARD_Y    = 0.775;

// ============================================================================
// Safe Math & Procedural Noise Helpers
// ============================================================================
float safeSqrt(float x) { return sqrt(max(x, 0.0)); }

vec3 safeNorm(vec3 v) {
    float l = dot(v, v);
    return l > 1e-10 ? v * inversesqrt(l) : vec3(0.0, 1.0, 0.0);
}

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

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float vnoise3(vec3 p) {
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
    return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// ============================================================================
// Caramel Fracture Geometry (9 Voronoi Shards around Spoon Impact)
// ============================================================================
const int NUM_SHARDS = 9;

// Pre-arranged organic shard seeds: 4 inner impact shards + 5 outer crust plates
const vec2 SHARD_SEEDS[NUM_SHARDS] = vec2[NUM_SHARDS](
    vec2( 0.27,  0.22), // 0: inner NE
    vec2(-0.08,  0.23), // 1: inner NW
    vec2(-0.04, -0.10), // 2: inner SW
    vec2( 0.34, -0.09), // 3: inner SE
    vec2( 0.72,  0.48), // 4: outer NE
    vec2(-0.48,  0.66), // 5: outer NW
    vec2(-0.74, -0.22), // 6: outer W
    vec2(-0.10, -0.74), // 7: outer S
    vec2( 0.76, -0.44)  // 8: outer SE
);

// Effective crack opening parameter: even at uOpen=0, a crisp freshly-tapped
// spoon fracture is visible; uOpen=1 depresses and opens the shards dramatically.
float crackAmount() {
    float o = clamp(uOpen, 0.0, 1.0);
    return mix(0.32, 1.0, o);
}

// Slight organic warp of XZ coordinates for natural glass-fracture edges
vec2 warpCrackXZ(vec2 xz) {
    float n1 = vnoise2(xz * 4.5 + vec2(3.1, 7.4)) - 0.5;
    float n2 = vnoise2(xz * 9.2 + vec2(11.3, 2.7)) - 0.5;
    return xz + vec2(n1 * 0.055 + n2 * 0.018, (n2 - n1) * 0.042);
}

// Sugar-glass surface micro-bubbles & torched blisters (continuous heightfield)
float caramelBlisters(vec2 xz) {
    float b1 = vnoise2(xz * 8.5 + vec2(1.7, 4.3));
    float b2 = vnoise2(xz * 19.0 + vec2(9.2, 2.1));
    float ridge = smoothstep(0.60, 0.88, b1) * 0.015 + smoothstep(0.68, 0.94, b2) * 0.007;
    // Slight wavy caramelized sugar pool undulation
    float wave = (fbm2(xz * 3.0 + vec2(0.5, 1.9)) - 0.5) * 0.014;
    return wave + ridge;
}

// Signed distance to a single fractured caramel shard `idx`
// Uses exact perpendicular bisector planes against all other Voronoi seeds.
float sdShard(vec3 p, int idx, vec2 wp) {
    vec2 seed = SHARD_SEEDS[idx];
    float open = crackAmount();

    // Distance from spoon impact governs how much this shard depresses & tilts
    vec2 fromImp = seed - IMPACT_CENTER;
    float distImp = length(fromImp);
    vec2 dirImp = distImp > 1e-4 ? fromImp / distImp : vec2(1.0, 0.0);

    bool isInner = (idx < 4);

    // Depression depth into the custard
    float dep = isInner
        ? mix(0.025, 0.145, open) * (1.0 - 0.35 * distImp)
        : mix(0.003, 0.028, open) * smoothstep(1.1, 0.45, distImp);

    // Tilt angle (radians): inner shards tip inward into the spoon crater
    float tilt = isInner
        ? mix(0.11, 0.42, open) * (0.85 + 0.30 * hash12(seed * 13.7))
        : mix(0.015, 0.075, open) * (0.7 + 0.4 * hash12(seed * 21.3));

    // Slight radial pull-apart so cracks open cleanly and reveal custard
    float gap = isInner
        ? mix(0.008, 0.030, open)
        : mix(0.005, 0.014, open);

    // Compute exact 2D signed distance to the Voronoi polygon of shard `idx`
    float dPoly = -1e5;
    for (int j = 0; j < NUM_SHARDS; j++) {
        if (j == idx) continue;
        vec2 sj = SHARD_SEEDS[j];
        vec2 mid = 0.5 * (seed + sj);
        vec2 n2 = sj - seed;
        float lenN = length(n2);
        vec2 dirN = n2 / max(lenN, 1e-5);
        // Perpendicular signed distance to bisector plane (negative inside cell)
        float dPlane = dot(wp - mid, dirN) + gap;
        dPoly = max(dPoly, dPlane);
    }

    // Clip shard to inside of ramekin cavity
    float dRim = length(p.xz) - (RAMEKIN_RIN + 0.012);
    dPoly = max(dPoly, dRim);

    // Also create a small central spoon-crush notch right at IMPACT_CENTER for inner shards
    if (isInner) {
        float holeR = mix(0.035, 0.155, open);
        float dHole = holeR - length(wp - IMPACT_CENTER);
        dPoly = max(dPoly, dHole);
    }

    // Pivot point for shard tilt: outer edge of shard stays anchored higher,
    // inner edge toward IMPACT_CENTER dips down into the custard
    vec2 pivot = seed + dirImp * (isInner ? 0.16 : 0.24);
    float proj = dot(p.xz - pivot, -dirImp); // positive moving toward impact

    // Local tilted height of the sugar-glass sheet
    float baseY = CUSTARD_Y + 0.024 - dep;
    float tiltY = baseY - proj * tan(tilt);

    // Add caramelized blister relief on the top face
    float relief = caramelBlisters(p.xz);
    float halfThick = 0.019;

    // Vertical slab distance
    float dy = abs(p.y - (tiltY + relief * 0.5)) - (halfThick + relief * 0.5);
    // Correct for plane slope so SDF stays Euclidean
    dy *= cos(tilt);

    // Combine 2D polygon extrusion with vertical slab, with crisp glassy bevel
    vec2 q = vec2(dPoly, dy);
    float bevel = 0.0045;
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bevel;
    return d;
}

// ============================================================================
// Component SDFs
// ============================================================================

// Fluted White Porcelain Ramekin grounded at y = 0
float sdRamekin(vec3 p) {
    // Quick bounding cylinder check
    float r = length(p.xz);
    if (r > 1.55 || p.y < -0.20 || p.y > 1.15) {
        return length(vec2(max(r - 1.38, 0.0), max(abs(p.y - 0.46) - 0.52, 0.0))) + 0.05;
    }

    // Subtle taper from base (1.13) to top rim (1.27)
    float t = clamp(p.y / RAMEKIN_H, 0.0, 1.0);
    float rOuter = mix(1.12, 1.26, smoothstep(0.0, 1.0, t));

    // Foot ring step at the very bottom (y = 0.0 .. 0.07)
    float footInset = 0.055 * (1.0 - smoothstep(0.035, 0.085, p.y));
    rOuter -= footInset;

    // Classic French vertical flutes (32 crisp ribs) along the exterior mid-wall
    float ang = atan(p.z, p.x + 1e-7);
    float fluteMask = smoothstep(0.10, 0.19, p.y) * (1.0 - smoothstep(0.73, 0.84, p.y));
    // Smooth C-infinity flute profile (no infinite derivative at groove bottoms)
    float fluteWave = 0.5 + 0.5 * cos(ang * 32.0);
    float fluteDepth = 0.034 * fluteMask * (fluteWave * (0.65 + 0.35 * fluteWave));
    rOuter += fluteDepth;

    // Smooth rolled lip bulge near y = RAMEKIN_H
    float lipBulge = 0.020 * exp(-pow((p.y - 0.875) / 0.055, 2.0));
    rOuter += lipBulge;

    // Outer solid cylinder-frustum with rounded bottom and top edges
    float dOuterWall = r - rOuter;
    float dBottom = -p.y;
    float dTop = p.y - RAMEKIN_H;

    // Smoothly bevel bottom edge & top lip
    float dBody = smax(dOuterWall, dBottom, 0.020);
    dBody = smax(dBody, dTop, 0.034);

    // Inner cavity (negative inside hollow interior, open to y = +infinity!)
    float rInner = mix(1.01, RAMEKIN_RIN, smoothstep(0.10, 0.90, t));
    float dCavWall = r - rInner;
    float dCavFloor = 0.11 - p.y;
    float dCavity = smax(dCavWall, dCavFloor, 0.06);

    // Subtract open-top cavity from solid body with smooth rolled inner lip
    float dRamekin = smax(dBody, -dCavity, 0.022);

    return dRamekin * 0.58;
}

// Creamy Vanilla-Bean Custard filling inside the ramekin
float sdCustard(vec3 p) {
    float r = length(p.xz);
    if (r > 1.25 || p.y < 0.35 || p.y > 0.95) {
        return length(vec2(max(r - 1.14, 0.0), max(abs(p.y - 0.65) - 0.20, 0.0))) + 0.05;
    }

    float open = crackAmount();
    // Spoon depression crater in the soft custard beneath the impact
    float dImp = length(p.xz - IMPACT_CENTER);
    float crater = mix(0.035, 0.145, open) * exp(-dImp * dImp * 5.2);
    // Subtle raised cream ridge around the spoon indentation
    float rimPush = mix(0.004, 0.016, open) * exp(-pow((dImp - 0.36) / 0.14, 2.0));
    // Gentle meniscus rising slightly where custard meets the porcelain wall
    float meniscus = 0.014 * smoothstep(0.92, RAMEKIN_RIN, r);
    // Soft organic custard surface waviness
    float ripple = (vnoise2(p.xz * 7.5 + vec2(4.2, 1.8)) - 0.5) * 0.0045;

    float surfY = CUSTARD_Y - crater + rimPush + meniscus + ripple;
    float dTop = p.y - surfY;
    float dWall = r - (RAMEKIN_RIN - 0.004);
    float dBot = 0.45 - p.y;

    return max(max(dTop, dWall), dBot);
}

// Fractured Caramelized Sugar-Glass Crust (evaluates closest 3 shards for watertight edges)
float sdCaramelCrust(vec3 p) {
    float r = length(p.xz);
    if (r > 1.26 || p.y < 0.48 || p.y > 0.98) {
        return length(vec2(max(r - 1.15, 0.0), max(abs(p.y - 0.77) - 0.14, 0.0))) + 0.04;
    }

    vec2 wp = warpCrackXZ(p.xz);

    // Find 3 nearest Voronoi seeds so every edge & triple-junction is exact
    int id0 = 0, id1 = 1, id2 = 2;
    float d0 = 1e9, d1 = 1e9, d2 = 1e9;
    for (int i = 0; i < NUM_SHARDS; i++) {
        vec2 diff = wp - SHARD_SEEDS[i];
        float d = dot(diff, diff);
        if (d < d0) {
            d2 = d1; id2 = id1;
            d1 = d0; id1 = id0;
            d0 = d;  id0 = i;
        } else if (d < d1) {
            d2 = d1; id2 = id1;
            d1 = d;  id1 = i;
        } else if (d < d2) {
            d2 = d;  id2 = i;
        }
    }

    float s0 = sdShard(p, id0, wp);
    float s1 = sdShard(p, id1, wp);
    float s2 = sdShard(p, id2, wp);
    float dCrust = min(s0, min(s1, s2));

    // Thin caramelized sugar meniscus ring fused to the inner porcelain wall
    float dMen = length(vec2(r - (RAMEKIN_RIN - 0.010), p.y - (CUSTARD_Y + 0.025))) - 0.017;
    dCrust = smin(dCrust, dMen, 0.012);

    return dCrust * 0.72;
}

// A few tiny fractured amber sugar splinters resting near the spoon crack
float sdSugarCrumbs(vec3 p) {
    float open = crackAmount();
    float d = 1e5;

    // 4 small angular amber sugar fragments near the fracture rim
    vec3 c0 = vec3(0.06, CUSTARD_Y + 0.024 - 0.05 * open, 0.36);
    vec3 c1 = vec3(0.42, CUSTARD_Y + 0.028 - 0.02 * open, 0.16);
    vec3 c2 = vec3(-0.18, CUSTARD_Y + 0.022 - 0.03 * open, 0.02);
    vec3 c3 = vec3(0.22, CUSTARD_Y + 0.015 - 0.06 * open, -0.22);

    vec3 q0 = abs(p - c0) - vec3(0.032, 0.010, 0.022);
    d = min(d, length(max(q0, 0.0)) + min(max(q0.x, max(q0.y, q0.z)), 0.0) - 0.004);

    vec3 q1 = abs(p - c1) - vec3(0.024, 0.009, 0.028);
    d = min(d, length(max(q1, 0.0)) + min(max(q1.x, max(q1.y, q1.z)), 0.0) - 0.003);

    vec3 q2 = abs(p - c2) - vec3(0.020, 0.008, 0.016);
    d = min(d, length(max(q2, 0.0)) + min(max(q2.x, max(q2.y, q2.z)), 0.0) - 0.003);

    vec3 q3 = abs(p - c3) - vec3(0.026, 0.009, 0.018);
    d = min(d, length(max(q3, 0.0)) + min(max(q3.x, max(q3.y, q3.z)), 0.0) - 0.003);

    return d;
}

// ============================================================================
// Distance-Only Scene SDF & Material ID Lookup
// ============================================================================
float map(vec3 p) {
    float d = p.y; // Studio bench at y = 0
    d = min(d, sdRamekin(p));
    d = min(d, sdCustard(p));
    d = min(d, sdCaramelCrust(p));
    d = min(d, sdSugarCrumbs(p));
    return d;
}

int identifyMaterial(vec3 p) {
    float dBench = p.y;
    float dRam   = sdRamekin(p);
    float dCust  = sdCustard(p);
    float dCar   = sdCaramelCrust(p);
    float dCrumb = sdSugarCrumbs(p);

    float dMin = dBench;
    int mat = MAT_BENCH;

    if (dRam < dMin)   { dMin = dRam;   mat = MAT_PORCELAIN; }
    if (dCust < dMin)  { dMin = dCust;  mat = MAT_CUSTARD; }
    if (dCar < dMin)   { dMin = dCar;   mat = MAT_CARAMEL; }
    if (dCrumb < dMin) { dMin = dCrumb; mat = MAT_CRUMB; }

    return mat;
}

// Exact tetrahedron normal with unit-sign weights
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.00055;
    return safeNorm(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// ============================================================================
// Raymarching, Soft Shadows & Ambient Occlusion
// ============================================================================
float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.01;
    for (int i = 0; i < 144; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0004 * max(1.0, t * 0.42)) return t;
        t += d;
        if (t > tMax) break;
    }
    return -1.0;
}

// Shadow-caster SDF (excludes infinite bench plane to avoid grazing self-shadowing)
float mapShadow(vec3 p) {
    float d = sdRamekin(p);
    d = min(d, sdCustard(p));
    d = min(d, sdCaramelCrust(p));
    d = min(d, sdSugarCrumbs(p));
    return d;
}

// Smooth soft shadow (simple k*h/t penumbra, zero ph zebra bands)
float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 48; i++) {
        float h = mapShadow(ro + rd * t);
        if (h < 0.0004) return 0.0;
        res = min(res, k * h / t);
        t += clamp(h, 0.015, 0.16);
        if (t > tMax) break;
    }
    res = clamp(res, 0.0, 1.0);
    return res * res * (3.0 - 2.0 * res);
}

float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i) * float(i) * 0.4;
        float d = map(pos + nor * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.0, 1.0);
}

// ============================================================================
// Procedural Studio Environment (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 sampleStudioEnv(vec3 dir, int lightMode) {
    vec3 d = safeNorm(dir);
    float up = clamp(d.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 skyBot = vec3(0.055, 0.052, 0.050);
    vec3 skyMid = vec3(0.14, 0.135, 0.132);
    vec3 skyTop = vec3(0.24, 0.235, 0.230);

    if (lightMode == 1) { // Neutral grayscale studio
        skyBot = vec3(0.08);
        skyMid = vec3(0.17);
        skyTop = vec3(0.26);
    } else if (lightMode == 2) { // Grazing raking — moodier ambient
        skyBot = vec3(0.035, 0.034, 0.034);
        skyMid = vec3(0.085, 0.082, 0.080);
        skyTop = vec3(0.14, 0.14, 0.15);
    } else if (lightMode == 3) { // Backlit / rim — deep moody studio
        skyBot = vec3(0.030, 0.028, 0.026);
        skyMid = vec3(0.075, 0.068, 0.062);
        skyTop = vec3(0.13, 0.125, 0.12);
    }

    vec3 col = mix(skyBot, skyMid, smoothstep(-0.15, 0.25, up));
    col = mix(col, skyTop, smoothstep(0.25, 0.85, up));

    // Overhead main studio softbox (rectangular diffused light)
    vec3 sbPos = d / max(d.y, 0.05);
    float sbMain = smoothstep(0.0, 0.12, d.y) *
                   (1.0 - smoothstep(0.55, 0.95, abs(sbPos.x + 0.35))) *
                   (1.0 - smoothstep(0.45, 0.85, abs(sbPos.z - 0.15)));

    // Key side softbox
    vec3 keyDir = safeNorm(vec3(-0.68, 0.58, 0.45));
    if (lightMode == 2) keyDir = safeNorm(vec3(-0.92, 0.24, 0.30));
    if (lightMode == 3) keyDir = safeNorm(vec3( 0.22, 0.36, -0.90));

    float keyBox = smoothstep(0.76, 0.94, dot(d, keyDir));

    // Rim strip softbox (catches porcelain rim & caramel glass edges)
    vec3 rimDir = safeNorm(vec3(0.62, 0.44, -0.65));
    if (lightMode == 3) rimDir = safeNorm(vec3(-0.35, 0.30, -0.88));
    float rimBox = smoothstep(0.82, 0.96, dot(d, rimDir));

    // Negative-fill black flags on flanks (essential for glossy glass/porcelain contrast)
    float negFlagL = smoothstep(0.55, 0.82, dot(d, safeNorm(vec3(0.88, 0.18, 0.44))));
    float negFlagR = smoothstep(0.62, 0.86, dot(d, safeNorm(vec3(-0.75, 0.15, -0.64))));
    col *= (1.0 - 0.65 * negFlagL) * (1.0 - 0.50 * negFlagR);

    // Light colors by mode
    vec3 keyCol = vec3(1.00, 0.95, 0.88);
    vec3 rimCol = vec3(0.95, 0.97, 1.00);
    vec3 topCol = vec3(0.98, 0.97, 0.95);

    if (lightMode == 1) {
        keyCol = vec3(1.0);
        rimCol = vec3(0.96);
        topCol = vec3(0.98);
    } else if (lightMode == 2) {
        keyCol = vec3(1.05, 0.90, 0.72);
        rimCol = vec3(0.75, 0.84, 0.96);
    } else if (lightMode == 3) {
        keyCol = vec3(1.15, 0.86, 0.56);
        rimCol = vec3(1.10, 0.88, 0.64);
        topCol = vec3(0.75, 0.78, 0.85);
    }

    float sbGain  = (lightMode == 2) ? 0.55 : ((lightMode == 3) ? 0.45 : 1.05);
    float keyGain = (lightMode == 2) ? 2.40 : ((lightMode == 3) ? 2.80 : 1.95);
    float rimGain = (lightMode == 3) ? 2.30 : 1.25;

    col += topCol * sbMain * sbGain;
    col += keyCol * keyBox * keyGain;
    col += rimCol * rimBox * rimGain;

    return col;
}

// ============================================================================
// GGX Microfacet PBR Helpers
// ============================================================================
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * denom * denom, 1e-6);
}

float G_SchlickGGX(float NoV, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    return NoV / max(NoV * (1.0 - k) + k, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    return G_SchlickGGX(NoV, rough) * G_SchlickGGX(NoL, rough);
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float f = pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

vec3 evalPBRLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0, float sssAmt, vec3 sssCol) {
    vec3 H = safeNorm(V + L);
    float NoV = max(dot(N, V), 1e-4);
    float NoL = max(dot(N, L), 0.0);
    float NoH = max(dot(N, H), 0.0);
    float HoV = max(dot(H, V), 0.0);

    vec3 F = F_Schlick(HoV, F0);
    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);

    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo * (NoL / PI);

    // Soft wrap subsurface scattering for custard / translucent porcelain / amber caramel
    vec3 sss = vec3(0.0);
    if (sssAmt > 0.0) {
        float wrap = clamp((dot(N, L) + 0.55) / 1.55, 0.0, 1.0);
        float back = pow(clamp(dot(V, -L + N * 0.35), 0.0, 1.0), 3.0);
        sss = sssCol * sssAmt * (wrap * 0.45 + back * 0.55) / PI;
    }

    return (diff + spec + sss) * lightCol;
}

// ============================================================================
// Procedural Material Shaders
// ============================================================================

// Vanilla bean specks (Madagascar vanilla seeds embedded in custard)
float vanillaSpecks(vec3 p) {
    // 2 scales of distinct dark organic vanilla pod seeds in 3D
    vec3 g1 = floor(p * 22.0);
    vec3 f1 = fract(p * 22.0);
    float r1 = hash13(g1 + vec3(1.3, 7.1, 3.7));
    float speck1 = 0.0;
    if (r1 > 0.62) {
        vec3 c = 0.18 + 0.64 * vec3(hash13(g1 + 11.1), hash13(g1 + 23.7), hash13(g1 + 41.3));
        float d = length((f1 - c) * vec3(1.0, 1.35, 1.0));
        speck1 = 1.0 - smoothstep(0.08, 0.21, d);
    }

    vec3 g2 = floor(p * 44.0);
    vec3 f2 = fract(p * 44.0);
    float r2 = hash13(g2 + vec3(5.9, 2.3, 9.1));
    float speck2 = 0.0;
    if (r2 > 0.68) {
        vec3 c = 0.18 + 0.64 * vec3(hash13(g2 + 19.3), hash13(g2 + 37.9), hash13(g2 + 53.1));
        float d = length(f2 - c);
        speck2 = (1.0 - smoothstep(0.08, 0.23, d)) * 0.85;
    }

    return clamp(speck1 + speck2, 0.0, 1.0);
}

// Torched-amber caramel color & optical density field
void evalCaramelProperties(vec3 p, vec3 N, out vec3 amberTint, out float charMask, out float bubbleRim, out float rough) {
    vec2 xz = p.xz;
    float r = length(xz);

    // Organic blowtorch mottling: rich golden-amber to deep burnt mahogany
    float mottle = fbm2(xz * 2.8 + vec2(2.3, 1.1));
    float fine   = fbm2(xz * 9.5 + vec2(7.4, 5.2));

    // Blister bubble peaks scorch darker at their crests
    float blis = caramelBlisters(xz);
    float blisterPeak = smoothstep(0.007, 0.019, blis);

    // Darker torch-kissed rim near the porcelain edge
    float edgeTorch = smoothstep(0.80, 1.13, r) * 0.62;

    // Combined scorch factor (0 = rich golden-amber, 1 = dark burnt mahogany)
    float scorch = clamp(mottle * 0.86 + fine * 0.30 + blisterPeak * 0.62 + edgeTorch - 0.08, 0.0, 1.0);

    // Dark burnt-sugar bubble spots
    float bubNoise = vnoise2(xz * 15.5 + vec2(3.8, 8.9));
    float darkBubbles = smoothstep(0.70, 0.88, bubNoise) * smoothstep(0.24, 0.70, scorch);
    charMask = clamp(smoothstep(0.60, 0.92, scorch) * 0.72 + darkBubbles * 0.88, 0.0, 1.0);

    // Deep torched caramel palette (rich golden-amber -> mahogany -> charred sugar)
    vec3 honeyGold  = vec3(0.68, 0.24, 0.02);
    vec3 deepAmber  = vec3(0.26, 0.055, 0.006);
    vec3 burntSugar = vec3(0.038, 0.010, 0.003);

    amberTint = mix(honeyGold, deepAmber, smoothstep(0.14, 0.66, scorch));
    amberTint = mix(amberTint, burntSugar, charMask);

    // Fractured glass side edges (where N is more horizontal) glow warm amber-orange
    float edgeFacet = 1.0 - smoothstep(0.30, 0.72, abs(N.y));
    amberTint = mix(amberTint, vec3(0.86, 0.36, 0.04), edgeFacet * 0.68);

    bubbleRim = blisterPeak;
    // Ultra-glossy glass on smooth zones, slightly rougher on dark charred bubbles
    rough = mix(0.038, 0.105, charMask * 0.68 + fine * 0.18);
    rough = mix(rough, 0.028, edgeFacet);
}

// ============================================================================
// Lighting Setup & Shading
// ============================================================================
void getLightRig(int lightMode,
                 out vec3 keyDir, out vec3 keyCol,
                 out vec3 fillDir, out vec3 fillCol,
                 out vec3 rimDir, out vec3 rimCol) {
    if (lightMode == 1) {
        // Neutral grayscale studio
        keyDir  = safeNorm(vec3(-0.62, 0.68, 0.40));
        keyCol  = vec3(2.55);
        fillDir = safeNorm(vec3( 0.72, 0.45, 0.52));
        fillCol = vec3(0.65);
        rimDir  = safeNorm(vec3( 0.55, 0.48, -0.68));
        rimCol  = vec3(1.15);
    } else if (lightMode == 2) {
        // Grazing raking low-angle key light
        keyDir  = safeNorm(vec3(-0.92, 0.25, 0.30));
        keyCol  = vec3(3.35, 2.85, 2.20);
        fillDir = safeNorm(vec3( 0.75, 0.52, 0.40));
        fillCol = vec3(0.32, 0.36, 0.42);
        rimDir  = safeNorm(vec3( 0.58, 0.36, -0.73));
        rimCol  = vec3(1.10, 1.22, 1.38);
    } else if (lightMode == 3) {
        // Dramatic backlit / rim light for glowing amber translucency
        keyDir  = safeNorm(vec3( 0.20, 0.40, -0.89));
        keyCol  = vec3(3.60, 2.65, 1.65);
        fillDir = safeNorm(vec3(-0.62, 0.55, 0.56));
        fillCol = vec3(0.42, 0.40, 0.38);
        rimDir  = safeNorm(vec3(-0.55, 0.42, -0.72));
        rimCol  = vec3(1.95, 1.55, 1.15);
    } else {
        // Mode 0: Hero culinary editorial studio
        keyDir  = safeNorm(vec3(-0.64, 0.66, 0.39));
        keyCol  = vec3(2.75, 2.55, 2.28);
        fillDir = safeNorm(vec3( 0.72, 0.46, 0.51));
        fillCol = vec3(0.54, 0.56, 0.62);
        rimDir  = safeNorm(vec3( 0.56, 0.44, -0.70));
        rimCol  = vec3(1.55, 1.38, 1.15);
    }
}

vec3 shade(vec3 p, vec3 rd, vec3 N, int mat) {
    vec3 V = -rd;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(uLightMode, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float ao = calcAO(p, N);
    float shKey = calcSoftShadow(p + N * 0.014, keyDir, 0.025, 5.5, 9.0);
    float shRim = calcSoftShadow(p + N * 0.014, rimDir, 0.025, 5.0, 8.0);

    vec3 col = vec3(0.0);

    // ------------------------------------------------------------------------
    // MAT_BENCH: Honed Dark Studio Tabletop (y = 0)
    // ------------------------------------------------------------------------
    if (mat == MAT_BENCH) {
        float grain = fbm2(p.xz * 2.4 + vec2(3.1, 7.2));
        float micro = vnoise2(p.xz * 26.0);
        vec3 baseCol = mix(vec3(0.088, 0.084, 0.080), vec3(0.125, 0.118, 0.112), grain);
        baseCol *= (0.94 + 0.12 * micro);
        if (uLightMode == 1) {
            baseCol = vec3(dot(baseCol, vec3(0.299, 0.587, 0.114))) * 1.15;
        }

        // Smooth radial studio vignette on the bench
        float r = length(p.xz);
        float benchGrad = mix(1.08, 0.52, smoothstep(1.2, 7.5, r));
        baseCol *= benchGrad;

        // Smooth analytical contact occlusion under the ramekin foot ring (no rings/banding)
        float contactAO = smoothstep(0.95, 1.55, r);
        float softGroundAO = mix(0.24, 1.0, contactAO) * ao;

        // Micro-perturbed normal for honed slate sheen
        vec3 nBench = safeNorm(N + vec3((micro - 0.5) * 0.025, 0.0, (grain - 0.5) * 0.025));
        float rough = mix(0.32, 0.44, grain);
        vec3 F0 = vec3(0.038);

        col += evalPBRLight(nBench, V, keyDir,  keyCol  * shKey, baseCol, rough, F0, 0.0, vec3(0.0));
        col += evalPBRLight(nBench, V, fillDir, fillCol * softGroundAO, baseCol, rough, F0, 0.0, vec3(0.0));
        col += evalPBRLight(nBench, V, rimDir,  rimCol  * shRim, baseCol, rough, F0, 0.0, vec3(0.0));

        // Subtle environment reflection + diffuse ambient
        vec3 R = reflect(-V, nBench);
        vec3 envRefl = sampleStudioEnv(R, uLightMode);
        vec3 envDiff = sampleStudioEnv(nBench, uLightMode);
        vec3 Fenv = F_Schlick(max(dot(nBench, V), 0.0), F0);

        // Soft warm bounce from the white porcelain ramekin onto the nearby bench
        float bounceProx = exp(-max(r - 1.15, 0.0) * 1.8) * smoothstep(0.8, 1.18, r);
        vec3 ramBounce = vec3(0.12, 0.115, 0.105) * bounceProx * (0.4 + 0.6 * shKey);

        col += baseCol * envDiff * 0.45 * softGroundAO;
        col += envRefl * Fenv * (1.0 - rough * 0.7) * softGroundAO * 0.65;
        col += ramBounce * baseCol * 2.2;
        return col;
    }

    // ------------------------------------------------------------------------
    // MAT_PORCELAIN: Glazed White Fluted French Ramekin
    // ------------------------------------------------------------------------
    if (mat == MAT_PORCELAIN) {
        float r = length(p.xz);
        // Unglazed matte ceramic stoneware on the bottom foot ring (y < 0.068)
        float unglazed = 1.0 - smoothstep(0.045, 0.075, p.y);
        // Subtle toasted caramel kiss along the inner rim lip
        float innerRimToast = smoothstep(RAMEKIN_RIN + 0.04, RAMEKIN_RIN - 0.01, r) *
                              smoothstep(0.75, 0.87, p.y) *
                              smoothstep(0.92, 0.85, p.y) *
                              (0.45 + 0.55 * fbm2(p.xz * 7.0));

        vec3 glazeCol = vec3(0.92, 0.915, 0.90);
        vec3 footCol  = vec3(0.78, 0.76, 0.72);
        vec3 albedo = mix(glazeCol, footCol, unglazed);
        albedo = mix(albedo, vec3(0.55, 0.24, 0.07), innerRimToast * 0.45);

        if (uLightMode == 1) {
            albedo = vec3(dot(albedo, vec3(0.299, 0.587, 0.114)));
        }

        // Crisp glazed porcelain specular with subtle ceramic subsurface softness
        float rough = mix(0.085, 0.52, unglazed);
        vec3 F0 = vec3(0.046);
        vec3 sssCol = (uLightMode == 1) ? vec3(0.78) : vec3(0.92, 0.84, 0.72);

        col += evalPBRLight(N, V, keyDir,  keyCol  * shKey, albedo, rough, F0, 0.16, sssCol);
        col += evalPBRLight(N, V, fillDir, fillCol * ao,    albedo, rough, F0, 0.10, sssCol);
        col += evalPBRLight(N, V, rimDir,  rimCol  * shRim, albedo, rough, F0, 0.18, sssCol);

        // Studio softbox reflection on glazed porcelain
        vec3 R = reflect(-V, N);
        vec3 envRefl = sampleStudioEnv(R, uLightMode);
        vec3 envDiff = sampleStudioEnv(N, uLightMode);
        vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), F0);

        col += albedo * envDiff * 0.42 * ao;
        col += envRefl * Fenv * mix(0.92, 0.15, unglazed) * ao;

        // Warm amber bounce from caramel onto the inner rim wall
        if (r < RAMEKIN_RIN + 0.06 && p.y > 0.72) {
            float innerFace = smoothstep(0.72, 0.85, p.y) * max(0.0, -dot(N.xz, normalize(p.xz + 1e-6)));
            vec3 amberBounce = (uLightMode == 1) ? vec3(0.12) : vec3(0.26, 0.11, 0.02);
            col += amberBounce * innerFace * (0.4 + 0.6 * shKey) * 0.55;
        }
        return col;
    }

    // ------------------------------------------------------------------------
    // MAT_CUSTARD: Pale Velvety Vanilla-Bean-Speckled Custard
    // ------------------------------------------------------------------------
    if (mat == MAT_CUSTARD) {
        // Rich creamy vanilla custard base
        vec3 creamCol = vec3(0.93, 0.835, 0.61);
        // Slightly richer golden warmth deeper in the spoon crater
        float dImp = length(p.xz - IMPACT_CENTER);
        creamCol = mix(vec3(0.91, 0.78, 0.52), creamCol, smoothstep(0.08, 0.45, dImp));

        // Real scraped vanilla bean specks (sharp surface seeds + soft subsurface seeds)
        float specks = vanillaSpecks(p);
        float subSpecks = vanillaSpecks(p - vec3(0.0, 0.014, 0.0)) * 0.45;
        vec3 beanCol = vec3(0.035, 0.020, 0.012);

        vec3 albedo = mix(creamCol, vec3(0.50, 0.40, 0.26), subSpecks);
        albedo = mix(albedo, beanCol, specks * 0.96);

        if (uLightMode == 1) {
            albedo = vec3(dot(albedo, vec3(0.299, 0.587, 0.114)));
        }

        // Subtle velvety micro-texture on the custard surface
        float micro = vnoise2(p.xz * 42.0) - 0.5;
        vec3 nCust = safeNorm(N + vec3(micro * 0.025, 0.0, (vnoise2(p.xz * 42.0 + 9.1) - 0.5) * 0.025));

        float rough = mix(0.23, 0.36, specks);
        vec3 F0 = vec3(0.036);
        vec3 sssCol = (uLightMode == 1) ? vec3(0.80) : vec3(0.98, 0.76, 0.38);

        // Warm amber caustics/transmission tinted shadow under nearby overhanging shards!
        vec3 shKeyTint = mix(vec3(0.32, 0.11, 0.02), vec3(1.0), shKey);
        if (uLightMode == 1) shKeyTint = vec3(mix(0.22, 1.0, shKey));

        col += evalPBRLight(nCust, V, keyDir,  keyCol  * shKeyTint, albedo, rough, F0, 0.42, sssCol);
        col += evalPBRLight(nCust, V, fillDir, fillCol * ao,        albedo, rough, F0, 0.25, sssCol);
        col += evalPBRLight(nCust, V, rimDir,  rimCol  * shRim,     albedo, rough, F0, 0.30, sssCol);

        vec3 R = reflect(-V, nCust);
        vec3 envRefl = sampleStudioEnv(R, uLightMode);
        vec3 envDiff = sampleStudioEnv(nCust, uLightMode);
        vec3 Fenv = F_Schlick(max(dot(nCust, V), 0.0), F0);

        col += albedo * envDiff * 0.48 * ao;
        col += envRefl * Fenv * 0.52 * ao;
        return col;
    }

    // ------------------------------------------------------------------------
    // MAT_CARAMEL & MAT_CRUMB: Glossy Translucent Torched-Amber Sugar Glass
    // ------------------------------------------------------------------------
    vec3 amberTint;
    float charMask, bubbleRim, rough;
    evalCaramelProperties(p, N, amberTint, charMask, bubbleRim, rough);

    // Micro-normal perturbation for glossy torched sugar ripples & conchoidal crack facets
    float edgeFacet = 1.0 - smoothstep(0.28, 0.72, abs(N.y));
    float eps = 0.003;
    float bC = caramelBlisters(p.xz);
    float bX = caramelBlisters(p.xz + vec2(eps, 0.0));
    float bZ = caramelBlisters(p.xz + vec2(0.0, eps));
    vec3 gradB = vec3((bX - bC) / eps, 0.0, (bZ - bC) / eps);

    // Conchoidal fracture micro-facets along cracked shard sides
    float facetN = (vnoise3(p * 38.0) - 0.5) * 0.22 * edgeFacet;
    vec3 nGlass = safeNorm(N - gradB * 0.14 + vec3(facetN, facetN * 0.4, -facetN));

    // Sugar glass IOR ~ 1.54 -> F0 ~ 0.054 for crisp mirror-gloss pop
    vec3 F0 = vec3(0.054);
    float NoV = max(dot(nGlass, V), 1e-4);
    vec3 F_view = F_Schlick(NoV, F0);

    // --- Beer-Lambert Translucent Transmission through Amber Sugar Glass ---
    // Estimate optical path through the ~0.042 thick caramel shard to the custard beneath
    vec3 refrDir = refract(-V, nGlass, 1.0 / 1.54);
    float slabDist = 0.042 / max(abs(refrDir.y), 0.24);
    vec3 underP = p + refrDir * slabDist;

    // Sample pale vanilla custard visible through the translucent amber glass
    float underSpecks = vanillaSpecks(underP);
    vec3 underCustard = mix(vec3(0.92, 0.80, 0.54), vec3(0.06, 0.035, 0.018), underSpecks * 0.70);

    // Absorption coefficient sigma_a: rich torched amber-mahogany, heavily absorbing in charred spots
    vec3 sigmaA = mix(vec3(5.8, 20.5, 56.0), vec3(34.0, 62.0, 98.0), charMask);
    // Thinner optical attenuation on fractured glass edges so they glow like amber jewels
    sigmaA *= mix(1.0, 0.42, edgeFacet);
    vec3 transmittance = exp(-sigmaA * slabDist * 2.2);

    // Internal transmitted illumination (lit custard underneath + direct backlight transmission)
    float backTrans = pow(clamp(dot(V, -keyDir + nGlass * 0.35), 0.0, 1.0), 2.5) * (0.45 + 0.55 * shKey);
    float rimTrans  = pow(clamp(dot(V, -rimDir + nGlass * 0.35), 0.0, 1.0), 2.5) * (0.40 + 0.60 * shRim);
    vec3 glowAmber  = vec3(0.98, 0.32, 0.02) * (1.0 - charMask * 0.84);

    vec3 transmitted = underCustard * transmittance * (0.35 + 0.70 * shKey) * ao;
    transmitted += glowAmber * (backTrans * 0.72 + rimTrans * 0.65 + edgeFacet * 0.35 * (0.3 + 0.7 * shKey));

    if (uLightMode == 1) {
        amberTint   = vec3(dot(amberTint,   vec3(0.299, 0.587, 0.114)));
        transmitted = vec3(dot(transmitted, vec3(0.299, 0.587, 0.114)));
        glowAmber   = vec3(dot(glowAmber,   vec3(0.299, 0.587, 0.114)));
    }

    // Surface PBR reflection + rich caramel body
    vec3 surfAlbedo = amberTint * 0.45;
    col += evalPBRLight(nGlass, V, keyDir,  keyCol  * shKey, surfAlbedo, rough, F0, 0.22, glowAmber);
    col += evalPBRLight(nGlass, V, fillDir, fillCol * ao,    surfAlbedo, rough, F0, 0.08, glowAmber);
    col += evalPBRLight(nGlass, V, rimDir,  rimCol  * shRim, surfAlbedo, rough, F0, 0.32, glowAmber);

    // Combine transmitted amber glass body with crisp mirror specular reflection
    col += transmitted * (1.0 - F_view) * 0.85;

    // Crisp mirror reflection of the studio softboxes & negative-fill flags
    vec3 R = reflect(-V, nGlass);
    vec3 envRefl = sampleStudioEnv(R, uLightMode);
    // Secondary crisp clearcoat highlight for wet/glassy torched-sugar pop
    vec3 Hk = safeNorm(V + keyDir);
    float coatSpec = D_GGX(max(dot(nGlass, Hk), 0.0), 0.028) * 0.065 * shKey * max(dot(nGlass, keyDir), 0.0);
    col += keyCol * coatSpec;

    col += envRefl * (F_view * 1.45 + 0.032) * (1.0 - rough * 1.5) * (0.45 + 0.55 * ao);

    // Sparkling internal reflection catch along broken shard edges
    col += (uLightMode == 1 ? vec3(0.45) : vec3(0.95, 0.52, 0.14)) *
           edgeFacet * pow(1.0 - NoV, 2.0) * (0.35 + 0.65 * shKey) * 0.55;

    return col;
}

// ============================================================================
// Camera & ACES Filmic Tone Mapping
// ============================================================================
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // Subtle organic studio camera drift so motion feels refined, never dizzying
    float drift = sin(uTime * 0.28) * 0.055;

    vec3 ro, ta;
    float fov;

    if (uCamMode == 1) {
        // ~2.5x Macro Close-Up on the cracked amber sugar glass & vanilla custard
        float az = -0.35 + drift * 0.7;
        float el = 0.64;
        float dist = 1.58;
        ta = vec3(IMPACT_CENTER.x + 0.02, CUSTARD_Y - 0.01, IMPACT_CENTER.y + 0.02);
        ro = ta + vec3(sin(az) * cos(el), sin(el), cos(az) * cos(el)) * dist;
        fov = 2.15;
    } else {
        // Hero Studio Framing: full fluted porcelain ramekin + cracked caramel top
        float az = -0.26 + drift;
        float el = 0.56;
        float dist = 3.95;
        ta = vec3(0.0, 0.44, 0.0);
        ro = ta + vec3(sin(az) * cos(el), sin(el), cos(az) * cos(el)) * dist;
        fov = 1.95;
    }

    vec3 ww = safeNorm(ta - ro);
    vec3 uu = safeNorm(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = safeNorm(uv.x * uu + uv.y * vv + fov * ww);

    // Background studio cyclorama
    vec3 col = sampleStudioEnv(rd, uLightMode) * 0.65;

    float tMax = 14.0;
    float t = raymarch(ro, rd, tMax);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        int mat = identifyMaterial(p);
        col = shade(p, rd, N, mat);

        // Gentle atmospheric studio depth fade on the distant bench
        if (mat == MAT_BENCH) {
            float fog = 1.0 - exp(-max(t - 4.2, 0.0) * 0.14);
            vec3 fogCol = sampleStudioEnv(vec3(rd.x, max(rd.y, 0.04), rd.z), uLightMode) * 0.58;
            col = mix(col, fogCol, clamp(fog, 0.0, 0.85));
        }
    }

    // Subtle photographic lens vignette
    float vig = 1.0 - 0.18 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // Guarantee pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }

    // Calibrated exposure & ACES Filmic tone mapping (keeps hero lum in 15-235)
    col *= 1.06;
    col = acesFilm(col);

    // Lift deep floor shadows subtly to avoid 0% pure black or 100% clipped white
    col = mix(vec3(0.004), vec3(0.92), col);

    // sRGB gamma encode + subtle 1-LSB anti-banding dither
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    float dither = (hash12(gl_FragCoord.xy) - 0.5) / 255.0;
    col = clamp(col + dither, 0.0, 1.0);

    fragColor = vec4(col, 1.0);
}
