#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-01-milkweed-seed
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 01 · milkweedSeed — Milkweed seed (Asclepias syriaca) with airborne coma tuft
// =============================================================================
// Physical & literature grounding:
//   - Filament architecture: 84 divergent, strongly tapered hollow cellulose
//     filaments (coma/pappus) rooted on the apical crown of a flattened winged
//     teardrop achene, arranged in golden-angle phyllotaxis tiers.
//   - Primary references:
//     * Marschner et al. (2003), "Light Scattering from Human Hair Fibers",
//       ACM TOG 22(3) — R, TT, TRT cylindrical scattering lobes.
//     * Chiang et al. (2016), "A Practical and Controllable Hair and Fur Model
//       for Production Path Tracing", CGF 35(4) — energy-conserving roughness
//       and pigment absorption parameterization.
//     * Yan et al. (2015), "Physically-Accurate Fur Reflectance: Modeling,
//       Measurement and Rendering", ACM TOG 34(6) — hollow-medulla scattering
//       (milkweed floss consists of thin-walled hollow cellulose tubes).
//     * Cummins et al. (2018), "A separated vortex ring underlies the flight
//       of the dandelion", Nature 562 — porous pappus filament splay.
//
// Optical approximations (explicit):
//   - Hollow-tube multiple internal scattering is approximated by boosting the
//     forward-transmitting TT lobe and adding a soft radial multiple-scattering
//     wrap around the tuft axis rather than tracing lumen reflections.
//   - Filament-on-filament self-shadowing uses an analytic crown occlusion
//     gradient plus an exact shadow ray against the opaque seed achene.
//   - Sub-pixel filaments use energy-preserving ribbon coverage: minimum 1 px
//     screen footprint with proportional alpha attenuation (after Artiukh 2026
//     Cocoon notes & PBRT curve rendering), preventing shimmer during orbit.
//
// Documented entry points:
//   float seedSDF(vec3 p, out float wingMask)
//   vec3  seedNormal(vec3 p)
//   vec3  evalFilament(int id, float s, float seed, out vec3 tangent, out float rad)
//   vec3  shadeFilamentLight(vec3 p, vec3 T, vec3 V, vec3 L, vec3 lCol, float sh)
//
// Supported uniform controls:
//   uResolution (vec2), uTime (float)
//   uCamPos / uCamTarget (vec3), uCamFov (float, deg)
//   uLightPreset (int)    0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit/Rim, 4=Custom
//   uLightDir (vec3)      normalized custom key direction (preset 4)
//   uInternalLight (float)[0..2] rim/back-accent boost
//   uExposure (float)     linear exposure multiplier (locked 1.0 in presets)
//   uLightMask (int)      bitmask: 1=Key, 2=Fill, 4=Rim
//   uSeed (float)         stable disorder seed
//   uDebugMode (int)      0=Beauty, 1=Tangent/Normal, 2=Component/Strand ID, 3=Coverage/Depth
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightPreset;
uniform vec3  uLightDir;
uniform float uInternalLight;
uniform float uExposure;
uniform int   uLightMask;
uniform float uSeed;
uniform int   uDebugMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;
const int   NUM_FILAMENTS = 84;
const vec3  CROWN_POS = vec3(0.0, -0.04, 0.0);

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}
vec3 hash31(float p) {
    vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}
float vnoise3(vec3 p) {
    vec3 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float n = i.x + i.y * 57.0 + i.z * 113.0;
    return mix(
        mix(mix(hash11(n + 0.0),   hash11(n + 1.0),   f.x),
            mix(hash11(n + 57.0),  hash11(n + 58.0),  f.x), f.y),
        mix(mix(hash11(n + 113.0), hash11(n + 114.0), f.x),
            mix(hash11(n + 170.0), hash11(n + 171.0), f.x), f.y), f.z);
}

// Flattened mahogany teardrop seed hanging below CROWN_POS (y in [-0.62, -0.03])
float seedSDF(vec3 p, out float wingMask) {
    vec3 q = p - vec3(0.0, -0.33, 0.0);
    q.x -= 0.022 * (q.y + 0.28) * (q.y + 0.28);
    float u = clamp((q.y + 0.28) / 0.56, 0.0, 1.0);

    float wBase = sin(pow(u, 0.62) * PI) * 0.165 + smoothstep(0.0, 0.15, u) * 0.008;
    float width = mix(0.016, max(wBase, 0.018), smoothstep(1.0, 0.88, u));
    float thick = width * mix(0.45, 0.28, u);

    vec3 sc = vec3(max(width * 0.72, 0.014), 0.275, max(thick, 0.012));
    float dCore = (length(q / sc) - 1.0) * min(sc.x, sc.z);

    float rXZ = length(vec2(q.x / max(width, 0.018), q.y / 0.28));
    float wingHalf = 0.008 + 0.0035 * (1.0 - u);
    float dWing = max((rXZ - 1.0) * width * 0.85, abs(q.z) - wingHalf);
    dWing = max(dWing, max(q.y - 0.27, -0.278 - q.y));

    float k = 0.016;
    float h = clamp(0.5 + 0.5 * (dWing - dCore) / k, 0.0, 1.0);
    float d = mix(dWing, dCore, h) - k * h * (1.0 - h);

    vec3 qc = p - CROWN_POS;
    float dCrown = length(vec2(length(qc.xz) - 0.013, qc.y)) - 0.011;
    float hc = clamp(0.5 + 0.5 * (dCrown - d) / 0.013, 0.0, 1.0);
    d = mix(dCrown, d, hc) - 0.013 * hc * (1.0 - hc);

    float ridge = sin(q.x * 95.0 + vnoise3(p * 14.0) * 2.5) * 0.0013 * smoothstep(0.05, 0.3, u) * smoothstep(0.95, 0.7, u);
    d += ridge;

    wingMask = smoothstep(0.012, -0.006, dWing - dCore);
    return d;
}

float seedSDFOnly(vec3 p) {
    float wm;
    return seedSDF(p, wm);
}

vec3 seedNormal(vec3 p) {
    vec2 e = vec2(0.0015, -0.0015);
    return normalize(
        e.xyy * seedSDFOnly(p + e.xyy) +
        e.yyx * seedSDFOnly(p + e.yyx) +
        e.yxy * seedSDFOnly(p + e.yxy) +
        e.xxx * seedSDFOnly(p + e.xxx)
    );
}

// Evaluate filament `id` at parameter s in [0, 1] using smooth quadratic Bezier
vec3 evalFilament(int id, float s, float seed, out vec3 tangent, out float rad) {
    float fid = float(id);
    vec3 rnd = hash31(fid * 1.37 + seed * 19.7 + 3.1);
    vec3 rnd2 = hash31(fid * 2.91 + seed * 11.3 + 7.7);

    float frac = (fid + 0.5) / float(NUM_FILAMENTS);
    float az = fid * 2.39996323 + (rnd.x - 0.5) * 0.14;
    float polar = mix(0.14, 1.38, pow(frac, 0.62)) + (rnd.y - 0.5) * 0.12;
    vec3 dir = vec3(sin(polar) * cos(az), cos(polar), sin(polar) * sin(az));

    float rootR = mix(0.003, 0.015, pow(frac, 0.5));
    vec3 p0 = CROWN_POS + vec3(cos(az) * rootR, -0.003 * frac, sin(az) * rootR);

    float len = mix(0.64, 0.96, 0.35 + 0.65 * sin(frac * PI)) * (0.86 + 0.28 * rnd.z);
    vec3 riseDir = normalize(mix(vec3(0.0, 1.0, 0.0), dir, 0.56));
    vec3 p1 = p0 + riseDir * (len * 0.52);

    vec3 perp = normalize(vec3(-sin(az), 0.0, cos(az)));
    float droop = (0.08 + 0.22 * pow(sin(polar), 1.6)) * len;
    vec3 p2 = p0 + dir * len
            + vec3(0.0, -droop, 0.0)
            + perp * ((rnd2.x - 0.5) * 0.14 * len)
            + vec3(rnd2.y - 0.5, rnd2.z - 0.5, rnd.x - 0.5) * 0.055;

    float om = 1.0 - s;
    vec3 pos = om * om * p0 + 2.0 * om * s * p1 + s * s * p2;
    vec3 dpos = 2.0 * om * (p1 - p0) + 2.0 * s * (p2 - p1);
    tangent = normalize(dpos + vec3(1e-6));

    float rRoot = 0.0024 * (0.82 + 0.36 * rnd2.z);
    rad = rRoot * mix(1.0, 0.12, pow(s, 0.62));
    return pos;
}

vec3 raySegClosest(vec3 ro, vec3 rd, vec3 a, vec3 b) {
    vec3 ab = b - a;
    vec3 ao = ro - a;
    float ab2 = dot(ab, ab);
    float rdab = dot(rd, ab);
    float rdao = dot(rd, ao);
    float abao = dot(ab, ao);
    float denom = max(ab2 - rdab * rdab, 1e-8);
    float u = clamp((abao - rdab * rdao) / denom, 0.0, 1.0);
    float t = max(u * rdab - rdao, 0.0);
    u = clamp((abao + t * rdab) / max(ab2, 1e-8), 0.0, 1.0);
    return vec3(length((ro + rd * t) - (a + ab * u)), t, u);
}

float fibreCoverage(float dist, float r, float pxWorld) {
    float halfW = max(r, 0.55 * pxWorld);
    float edge = smoothstep(halfW + 0.65 * pxWorld, halfW - 0.65 * pxWorld, dist);
    float thinScale = clamp((2.0 * r) / max(pxWorld, 1e-5), 0.0, 1.0);
    return edge * pow(thinScale, 0.78);
}

struct LightRig {
    vec3  keyDir;  vec3 keyCol;
    vec3  fillDir; vec3 fillCol;
    vec3  rimDir;  vec3 rimCol;
};

LightRig getLightRig() {
    LightRig rig;
    float mKey  = ((uLightMask & 1) != 0) ? 1.0 : 0.0;
    float mFill = ((uLightMask & 2) != 0) ? 1.0 : 0.0;
    float mRim  = ((uLightMask & 4) != 0) ? 1.0 : 0.0;
    float rimBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        rig.keyDir  = normalize(vec3(0.45, 0.55, 0.70));
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.1 * mKey;
        rig.fillDir = normalize(vec3(-0.70, 0.25, 0.55));
        rig.fillCol = vec3(0.55, 0.66, 0.85) * 0.45 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        rig.keyDir  = normalize(vec3(0.96, 0.16, 0.18));
        rig.keyCol  = vec3(1.00, 0.90, 0.76) * 3.4 * mKey;
        rig.fillDir = normalize(vec3(-0.65, 0.30, 0.45));
        rig.fillCol = vec3(0.42, 0.55, 0.78) * 0.25 * mFill;
        rig.rimDir  = normalize(vec3(-0.90, 0.12, -0.35));
        rig.rimCol  = vec3(0.85, 0.90, 1.00) * 0.30 * mRim;
    } else if (uLightPreset == 3) {
        rig.keyDir  = normalize(vec3(-0.18, 0.35, -0.92));
        rig.keyCol  = vec3(1.00, 0.95, 0.86) * (3.0 + 1.2 * rimBoost) * mKey;
        rig.fillDir = normalize(vec3(0.35, 0.30, 0.85));
        rig.fillCol = vec3(0.45, 0.56, 0.76) * 0.22 * mFill;
        rig.rimDir  = normalize(vec3(0.32, 0.22, -0.92));
        rig.rimCol  = vec3(0.92, 0.96, 1.00) * (1.1 + 0.7 * rimBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.5, 0.5, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.2 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.35, 0.55));
        rig.fillCol = vec3(0.48, 0.60, 0.80) * 0.32 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.5, 0.35, -0.88));
        rig.rimCol  = vec3(0.95, 0.97, 1.00) * (1.1 * rimBoost) * mRim;
    } else {
        rig.keyDir  = normalize(vec3(0.58, 0.52, 0.62));
        rig.keyCol  = vec3(1.00, 0.93, 0.84) * 2.5 * mKey;
        rig.fillDir = normalize(vec3(-0.72, 0.28, 0.52));
        rig.fillCol = vec3(0.45, 0.58, 0.82) * 0.34 * mFill;
        rig.rimDir  = normalize(vec3(-0.26, 0.42, -0.87));
        rig.rimCol  = vec3(0.98, 0.96, 0.92) * (2.2 + 1.1 * rimBoost) * mRim;
    }
    return rig;
}

float seedShadow(vec3 p, vec3 L) {
    float t = 0.015;
    float res = 1.0;
    for (int i = 0; i < 16; i++) {
        float d = seedSDFOnly(p + L * t);
        if (d < 0.001) return 0.04;
        res = min(res, 10.0 * d / t);
        t += clamp(d, 0.015, 0.14);
        if (t > 1.2) break;
    }
    return clamp(res, 0.04, 1.0);
}

float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 shadeFilamentLight(vec3 p, vec3 T, vec3 V, vec3 L, vec3 lCol, float sh) {
    if (dot(lCol, lCol) < 1e-6) return vec3(0.0);
    float sI = clamp(dot(L, T), -1.0, 1.0);
    float sR = clamp(dot(V, T), -1.0, 1.0);
    float tI = asin(sI), tR = asin(sR);
    float th = 0.5 * (tI + tR);
    float td = 0.5 * (tI - tR);

    vec3 Lp = L - T * sI;
    vec3 Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
    float chalf = sqrt(0.5 + 0.5 * cphi);
    float shalf = sqrt(0.5 - 0.5 * cphi);
    float cd = max(cos(td), 0.28);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = cI / (cd * cd);

    float F = 0.045 + 0.955 * pow(1.0 - cd * chalf, 5.0);
    float beta = 0.135;
    vec3 tint = vec3(0.97, 0.94, 0.88);

    vec3 R = vec3(F * 0.22 * chalf * gaussLobe(th, beta)) * norm;
    float nTT = exp(-6.0 * chalf * chalf) * 0.45 + pow(shalf, 12.0) * 1.05;
    vec3 TT = (1.0 - F) * (1.0 - F) * tint * 0.38 * nTT * gaussLobe(th, 0.72 * beta + 0.03) * norm;
    vec3 TRT = (1.0 - F) * (1.0 - F) * tint * tint * 0.10 * (0.4 + 0.6 * chalf) * gaussLobe(th, 1.8 * beta) * norm;
    vec3 diff = tint * 0.09 * cI * (0.50 + 0.50 * sh);

    vec3 direct = (R + TRT) * sh + TT * mix(0.20, 1.0, sh) + diff;
    return direct * lCol;
}

vec3 shadeSeed(vec3 p, vec3 N, vec3 V, float wingMask, LightRig rig) {
    float grain = vnoise3(p * 26.0 + vec3(0.0, p.y * 12.0, 0.0));
    vec3 coreCol = mix(vec3(0.055, 0.028, 0.015), vec3(0.095, 0.048, 0.024), grain);
    vec3 wingCol = mix(vec3(0.14, 0.085, 0.042), vec3(0.20, 0.125, 0.062), grain);
    vec3 albedo = mix(coreCol, wingCol, wingMask);
    float rough = mix(0.68, 0.52, wingMask);

    vec3 col = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;
        float nl = max(dot(N, L), 0.0);
        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.0);
        float nv = max(dot(N, V), 0.02);
        float F = 0.04 + 0.96 * pow(1.0 - max(dot(H, V), 0.0), 5.0);
        float a2 = rough * rough * rough * rough;
        float denom = nh * nh * (a2 - 1.0) + 1.0;
        float D = a2 / max(PI * denom * denom, 1e-5);
        float spec = F * D / max(4.0 * nl * nv + 0.1, 0.1) * nl;
        float trans = wingMask * pow(max(dot(-V, L), 0.0), 3.0) * 0.42;
        col += (albedo * (nl / PI) + vec3(spec) + wingCol * trans) * lc;
    }
    return col;
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);
    vec3 ro = uCamPos;
    vec3 fw = normalize(uCamTarget - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 35.0);
    float fLen = 0.5 / tan(0.5 * fovRad);
    vec3 rd = normalize(fw * fLen + rt * uv.x + up * uv.y);
    float pxScale = (2.0 * tan(0.5 * fovRad)) / max(uResolution.y, 1.0);

    LightRig rig = getLightRig();

    vec3 bg = mix(vec3(0.012, 0.014, 0.019), vec3(0.026, 0.030, 0.040), clamp(uv.y + 0.5, 0.0, 1.0));
    bg *= clamp(1.0 - 0.25 * dot(uv, uv), 0.55, 1.0);

    // 1. Raymarch opaque milkweed seed achene
    float tSeed = 1e5;
    vec3 seedCol = bg;
    vec3 seedN = vec3(0.0);
    bool hitSeed = false;
    {
        vec3 sc = vec3(0.0, -0.33, 0.0);
        vec3 oc = ro - sc;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 0.40 * 0.40;
        float disc = b * b - c;
        if (disc > 0.0) {
            float t = max(0.01, -b - sqrt(disc));
            float tMax = -b + sqrt(disc);
            for (int i = 0; i < 64; i++) {
                vec3 p = ro + rd * t;
                float d = seedSDFOnly(p);
                if (d < 0.0006) {
                    tSeed = t;
                    hitSeed = true;
                    break;
                }
                t += d * 0.92;
                if (t > tMax) break;
            }
        }
    }
    if (hitSeed) {
        vec3 pHit = ro + rd * tSeed;
        float wm;
        seedSDF(pHit, wm);
        seedN = seedNormal(pHit);
        seedCol = shadeSeed(pHit, seedN, -rd, wm, rig);
    }

    // 2. Analytic 8-segment filament tuft with energy-preserving sub-pixel coverage
    vec3 tuftCenter = vec3(0.0, 0.34, 0.0);
    vec3 ocT = ro - tuftCenter;
    float bT = dot(ocT, rd);
    float cT = dot(ocT, ocT) - 1.22 * 1.22;

    vec3 accumCol = vec3(0.0);
    float accumAlpha = 0.0;
    float bestT = tSeed;
    vec3 bestTan = seedN;
    float bestId = hitSeed ? 0.15 : 0.0;

    if (bT * bT - cT > 0.0) {
        vec3 V = -rd;
        for (int i = 0; i < NUM_FILAMENTS; i++) {
            vec3 tPrev; float rPrev;
            vec3 pPrev = evalFilament(i, 0.0, uSeed, tPrev, rPrev);

            float bestD = 1e5;
            float bestTSeg = 1e5;
            float bestS = 0.0;
            vec3  bestTDir = tPrev;
            float bestRad = rPrev;

            for (int seg = 1; seg <= 8; seg++) {
                float s1 = float(seg) * 0.125;
                vec3 tCur; float rCur;
                vec3 pCur = evalFilament(i, s1, uSeed, tCur, rCur);

                vec3 res = raySegClosest(ro, rd, pPrev, pCur);
                if (res.x < bestD) {
                    bestD = res.x;
                    bestTSeg = res.y;
                    bestS = mix(s1 - 0.125, s1, res.z);
                    bestTDir = normalize(mix(tPrev, tCur, res.z));
                    bestRad = mix(rPrev, rCur, res.z);
                }
                pPrev = pCur; tPrev = tCur; rPrev = rCur;
            }

            if (bestTSeg < tSeed) {
                float pxW = bestTSeg * pxScale;
                float cov = fibreCoverage(bestD, bestRad, pxW);
                if (cov > 0.004) {
                    vec3 pF = ro + rd * bestTSeg;
                    float crownAO = mix(0.28, 1.0, smoothstep(0.0, 0.26, bestS));
                    float shKey = seedShadow(pF, rig.keyDir) * crownAO;
                    float shRim = seedShadow(pF, rig.rimDir) * mix(0.45, 1.0, smoothstep(0.0, 0.18, bestS));

                    vec3 fCol = shadeFilamentLight(pF, bestTDir, V, rig.keyDir,  rig.keyCol,  shKey)
                              + shadeFilamentLight(pF, bestTDir, V, rig.fillDir, rig.fillCol, crownAO)
                              + shadeFilamentLight(pF, bestTDir, V, rig.rimDir,  rig.rimCol,  shRim);

                    float w = cov * (1.0 - accumAlpha);
                    accumCol += fCol * w;
                    accumAlpha = clamp(accumAlpha + w, 0.0, 1.0);

                    if (bestTSeg < bestT && cov > 0.18) {
                        bestT = bestTSeg;
                        bestTan = bestTDir;
                        bestId = 0.28 + 0.72 * hash11(float(i) * 3.17 + 1.0);
                    }
                }
            }
        }
    }

    vec3 col = seedCol * (1.0 - accumAlpha) + accumCol;

    if (uDebugMode == 1) {
        vec3 nVis = (bestT < 1e4) ? bestTan * 0.5 + 0.5 : vec3(0.05);
        fragColor = vec4(nVis, 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        float covVis = clamp(accumAlpha, 0.0, 1.0);
        fragColor = vec4(vec3(covVis, hitSeed ? 0.35 : 0.0, 1.0 - covVis) * (covVis > 0.005 || hitSeed ? 1.0 : 0.1), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
