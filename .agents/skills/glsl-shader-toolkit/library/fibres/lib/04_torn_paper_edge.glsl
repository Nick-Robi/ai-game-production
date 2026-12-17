#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-04-torn-paper-edge
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 04 · tornPaperEdge — Handmade cotton-rag paper torn into cellulose fibrils
// =============================================================================
// Physical & literature grounding:
//   - Architecture: a slightly curled, compressed handmade cotton-rag sheet
//     cleaved along an irregular diagonal deckled tear bevel (delaminated upper
//     and lower felt plies) with 64 explicit kinked, curled cellulose fibrils
//     rooted directly inside the torn bevel edge.
//   - Primary references:
//     * Kubelka & Munk (1931), "Ein Beitrag zur Optik der Farbanstriche",
//       Z. Tech. Phys. 12 — turbid-medium diffuse reflectance & transmittance
//       of fibrous paper sheets.
//     * Donner & Jensen (2005), "Light Diffusion in Multi-Layered Translucent
//       Materials", ACM TOG 24(3) — thin-bevel subsurface/transmitted warmth.
//     * Niskanen (2008), "Paper Physics", Paperi ja Puu — cellulose fibre
//       flocculation, delaminated tear zone, and feathered fibril pull-out.
//
// Optical approximations (explicit):
//   - Subsurface diffusion through the tapered deckle bevel is modeled via an
//     analytic local thickness estimate (thinning smoothly from full sheet
//     thickness to zero at the frayed margin) driving Beer-Lambert warm-cream
//     transmission rather than multi-dipole integration.
//   - Protruding cellulose fibrils use analytic 4-segment kinked curves with
//     energy-preserving sub-pixel coverage and high-roughness cellulose
//     scattering (strong grazing/backlit translucency, matte front appearance).
//
// Documented entry points:
//   float tearLineX(float y, float seed)
//   float paperSheetY(vec2 xz)
//   float paperSDF(vec3 p, out float bevelMask, out float localThick)
//   vec3  paperNormal(vec3 p)
//   vec3  evalFibril(int id, float s, float seed, out vec3 tanDir, out float rad)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit, 4=Custom),
//   uLightDir, uInternalLight (translucency accent), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Component ID, 3=Thickness/Coverage)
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
const int   NUM_FIBRILS = 64;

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
float hash12(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float vnoise2(vec2 p) {
    vec2 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), f.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}
float fbm2(vec2 p) {
    float s = 0.0, a = 0.5;
    mat2 rot = mat2(0.8, -0.6, 0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = rot * p * 2.05 + vec2(5.7, 11.3);
        a *= 0.5;
    }
    return s;
}

// Irregular deckled tear boundary x_tear(y) running across the sheet
float tearLineX(float y, float seed) {
    float macro = 0.08 * sin(y * 2.6 + seed * 1.7) + 0.05 * cos(y * 5.8 - seed);
    float jagged = (fbm2(vec2(y * 6.5 + seed * 3.1, 1.7)) - 0.5) * 0.16;
    return 0.10 + macro + jagged - y * 0.14;
}

// Gentle 3D paper curl z(x, y)
float sheetZ(vec2 xy) {
    float curl = 0.16 * xy.x * xy.x - 0.06 * xy.y * xy.y;
    float edgeLift = 0.05 * smoothstep(-0.2, 0.35, xy.x) * sin(xy.y * 2.4 + 0.5);
    return curl + edgeLift;
}

// Paper sheet SDF (occupies x <= tearLineX(y), y in [-0.78, 0.78], x >= -1.05)
float paperSDF(vec3 p, out float bevelMask, out float localThick) {
    float zMid = sheetZ(p.xy);
    float dz = p.z - zMid;

    float tx = tearLineX(p.y, uSeed);
    // Delaminated step: upper ply tears ~0.075 back from lower fibrous deckle lip
    float bevelWidth = 0.11 + 0.05 * fbm2(vec2(p.y * 9.0 + uSeed, 4.2));
    float dEdge = p.x - tx; // < 0 inside sheet, > 0 past tear

    // Local half-thickness tapers down across the feathered bevel zone
    float bevelT = clamp(-dEdge / bevelWidth, 0.0, 1.0); // 0 at ragged tip, 1 in full sheet
    float fullHalfT = 0.022;
    float microFelt = (fbm2(p.xy * 36.0 + vec2(uSeed * 2.1)) - 0.5) * 0.0045;
    float fineFloc  = (vnoise2(p.xy * 110.0) - 0.5) * 0.0018;
    // Asymmetric stepped delamination: top surface drops earlier than bottom ply
    float topH = fullHalfT * smoothstep(0.18, 0.95, bevelT) + microFelt + fineFloc;
    float botH = fullHalfT * smoothstep(0.0, 0.45, bevelT) + microFelt * 0.8;

    float dZ = max(dz - topH, -dz - botH);

    // Outer clean bounds (top, bottom, left margins)
    float dBounds = max(max(abs(p.y) - 0.78, -p.x - 1.05), dEdge);
    float d = max(dZ, dBounds);

    // Soft bevel rounding so raymarching is Lipschitz-clean
    if (dEdge > 0.0 && dZ > 0.0) d = length(vec2(dEdge, dZ));

    bevelMask = 1.0 - smoothstep(0.0, 0.92, bevelT);
    localThick = clamp((topH + botH) / (2.0 * fullHalfT), 0.02, 1.0);
    return d * 0.85;
}

float paperSDFOnly(vec3 p) {
    float bm, lt;
    return paperSDF(p, bm, lt);
}

vec3 paperNormal(vec3 p) {
    vec2 e = vec2(0.0018, -0.0018);
    return normalize(
        e.xyy * paperSDFOnly(p + e.xyy) +
        e.yyx * paperSDFOnly(p + e.yyx) +
        e.yxy * paperSDFOnly(p + e.yxy) +
        e.xxx * paperSDFOnly(p + e.xxx)
    );
}

// Explicit short irregular cellulose fibrils rooted inside the torn bevel edge
vec3 evalFibril(int id, float s, float seed, out vec3 tanDir, out float rad) {
    float fid = float(id);
    vec3 r1 = hash31(fid * 2.13 + seed * 17.3 + 1.5);
    vec3 r2 = hash31(fid * 4.71 + seed * 9.1  + 5.2);

    // Distribute along the tear edge y in [-0.74, 0.74]
    float y0 = mix(-0.74, 0.74, (fid + 0.5 + (r1.x - 0.5) * 0.7) / float(NUM_FIBRILS));
    float tx = tearLineX(y0, seed);
    // Root firmly INSIDE the torn bevel (-0.055 .. -0.012 behind the ragged tip) -> zero floating roots
    float x0 = tx - mix(0.012, 0.055, r1.y);
    float z0 = sheetZ(vec2(x0, y0)) + (r1.z - 0.5) * 0.014;
    vec3 p0 = vec3(x0, y0, z0);

    // Short irregular pull-out length (0.07 .. 0.22)
    float len = mix(0.075, 0.23, pow(r2.x, 1.35));
    // Direction generally outward (+X) with strong organic splay & curl
    float angY = (r2.y - 0.5) * 1.15;
    float angZ = (r2.z - 0.5) * 0.65;
    vec3 dir = normalize(vec3(cos(angY), sin(angY), angZ));

    // Kinked quadratic-like curl
    vec3 p1 = p0 + dir * (len * 0.52) + vec3(0.0, (r1.z - 0.5) * 0.045, (r2.y - 0.5) * 0.03);
    vec3 p2 = p0 + dir * len + vec3(0.0, (r1.x - 0.5) * 0.09, (r1.y - 0.5) * 0.06);

    float om = 1.0 - s;
    vec3 pos = om * om * p0 + 2.0 * om * s * p1 + s * s * p2;
    vec3 dpos = 2.0 * om * (p1 - p0) + 2.0 * s * (p2 - p1);
    tanDir = normalize(dpos + vec3(1e-6));

    // Irregular cotton cellulose ribbon radius with slight tip taper
    float rBase = mix(0.0018, 0.0042, r1.y);
    rad = rBase * mix(1.0, 0.28, pow(s, 0.75));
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

struct LightRig {
    vec3 keyDir;  vec3 keyCol;
    vec3 fillDir; vec3 fillCol;
    vec3 rimDir;  vec3 rimCol;
};

LightRig getLightRig() {
    LightRig rig;
    float mKey  = ((uLightMask & 1) != 0) ? 1.0 : 0.0;
    float mFill = ((uLightMask & 2) != 0) ? 1.0 : 0.0;
    float mRim  = ((uLightMask & 4) != 0) ? 1.0 : 0.0;
    float transBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        // Front / Key (reveals matte cotton paper surface & subtle bevel shadow)
        rig.keyDir  = normalize(vec3(-0.35, 0.45, 0.82));
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.1 * mKey;
        rig.fillDir = normalize(vec3(0.65, 0.25, 0.65));
        rig.fillCol = vec3(0.58, 0.66, 0.82) * 0.45 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.1, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        // Grazing / Raking (carves dramatic paper flocculation relief & fibril shadows)
        rig.keyDir  = normalize(vec3(0.96, 0.18, 0.20));
        rig.keyCol  = vec3(1.00, 0.91, 0.78) * 3.6 * mKey;
        rig.fillDir = normalize(vec3(-0.60, 0.35, 0.50));
        rig.fillCol = vec3(0.45, 0.56, 0.76) * 0.25 * mFill;
        rig.rimDir  = normalize(vec3(0.45, -0.15, -0.88));
        rig.rimCol  = vec3(1.00, 0.88, 0.70) * 0.75 * mRim;
    } else if (uLightPreset == 3) {
        // Backlit (strong warm-cream translucency through thinned deckle bevel & fibrils!)
        rig.keyDir  = normalize(vec3(0.18, 0.20, -0.96));
        rig.keyCol  = vec3(1.00, 0.92, 0.76) * (3.4 + 1.2 * transBoost) * mKey;
        rig.fillDir = normalize(vec3(-0.35, 0.40, 0.85));
        rig.fillCol = vec3(0.44, 0.54, 0.72) * 0.24 * mFill;
        rig.rimDir  = normalize(vec3(0.52, 0.15, -0.84));
        rig.rimCol  = vec3(1.00, 0.88, 0.66) * (1.4 + 0.8 * transBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.5, 0.4, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.95, 0.88) * 3.3 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.35, 0.55));
        rig.fillCol = vec3(0.48, 0.58, 0.76) * 0.35 * mFill;
        rig.rimDir  = normalize(vec3(0.4, 0.2, -0.9));
        rig.rimCol  = vec3(1.00, 0.90, 0.74) * (1.2 * transBoost) * mRim;
    } else {
        // Hero: raking warm key + soft back-edge rim to showcase deckle & fibrils
        rig.keyDir  = normalize(vec3(0.76, 0.44, 0.48));
        rig.keyCol  = vec3(1.00, 0.94, 0.85) * 2.9 * mKey;
        rig.fillDir = normalize(vec3(-0.70, 0.32, 0.55));
        rig.fillCol = vec3(0.48, 0.58, 0.78) * 0.36 * mFill;
        rig.rimDir  = normalize(vec3(0.32, 0.18, -0.93));
        rig.rimCol  = vec3(1.00, 0.88, 0.68) * (2.2 + 1.1 * transBoost) * mRim;
    }
    return rig;
}

float paperShadow(vec3 p, vec3 L) {
    float t = 0.008;
    float res = 1.0;
    for (int i = 0; i < 18; i++) {
        float d = paperSDFOnly(p + L * t);
        if (d < 0.0006) return 0.08;
        res = min(res, 12.0 * d / t);
        t += clamp(d, 0.008, 0.08);
        if (t > 0.65) break;
    }
    return clamp(res, 0.08, 1.0);
}

vec3 shadePaper(vec3 p, vec3 N, vec3 V, float bevelMask, float localThick, LightRig rig) {
    // Warm unbleached cotton-rag diffuse albedo (no baked specular)
    float floc = fbm2(p.xy * 18.0 + vec2(uSeed));
    float fine = vnoise2(p.xy * 95.0);
    vec3 sheetAlb = mix(vec3(0.76, 0.72, 0.64), vec3(0.85, 0.81, 0.73), floc * 0.7 + fine * 0.3);
    // Torn bevel exposes slightly brighter, fluffier raw cellulose fibres
    vec3 albedo = mix(sheetAlb, vec3(0.89, 0.85, 0.77), bevelMask * 0.55);

    // Subtle crevice AO along the stepped delamination ledge
    float ao = mix(0.74, 1.0, smoothstep(0.0, 0.35, localThick));

    vec3 col = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sh = (i == 0) ? paperShadow(p + N * 0.004, L) : 1.0;
        float nl = max(dot(N, L), 0.0);
        // Oren-Nayar-like matte paper diffuse (slightly flat near grazing)
        float wrapNL = clamp((dot(N, L) + 0.08) / 1.08, 0.0, 1.0);
        vec3 diff = albedo * (mix(nl, wrapNL, 0.25) / PI) * sh * ao;

        // Very broad matte cellulose sheen (high roughness ~0.78)
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), 10.0) * 0.035 * nl * sh;

        // Kubelka-Munk / subsurface transmission through thinned deckle bevel
        float backNL = max(dot(-N, L), 0.0);
        float fwd = pow(max(dot(-V, L), 0.0), 2.2) * 0.75 + 0.25;
        vec3 transAtten = exp(-vec3(1.1, 1.55, 2.35) * (localThick * 2.4));
        vec3 trans = transAtten * (0.25 + 0.75 * backNL) * fwd * (0.45 + 0.95 * bevelMask) * 0.65;

        col += (diff + vec3(spec) + trans) * lc;
    }
    return col;
}

vec3 shadeFibril(vec3 T, vec3 V, LightRig rig, float s) {
    vec3 col = vec3(0.0);
    vec3 celAlb = vec3(0.90, 0.86, 0.78);
    // Root AO where fibril emerges from torn paper mat
    float rootAO = mix(0.55, 1.0, smoothstep(0.0, 0.28, s));
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;
        float sI = clamp(dot(L, T), -1.0, 1.0);
        float cI = sqrt(max(1.0 - sI * sI, 0.0));
        vec3 H = normalize(L + V);
        float sinTH = sqrt(max(1.0 - dot(T, H) * dot(T, H), 0.0));
        // Coarse matte cellulose cylinder diffuse + warm forward translucency
        float diff = cI * 0.28 * rootAO;
        float spec = pow(sinTH, 18.0) * 0.12 * cI;
        float trans = pow(max(dot(-V, L), 0.0), 2.5) * 0.52 * cI;
        col += (celAlb * (diff + trans) + vec3(spec)) * lc;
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
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 34.0);
    float fLen = 0.5 / tan(0.5 * fovRad);
    vec3 rd = normalize(fw * fLen + rt * uv.x + up * uv.y);
    float pxScale = (2.0 * tan(0.5 * fovRad)) / max(uResolution.y, 1.0);

    LightRig rig = getLightRig();
    vec3 V = -rd;

    // Dark warm-charcoal workbench backdrop so bright cotton fibres pop cleanly
    vec3 bg = mix(vec3(0.018, 0.019, 0.023), vec3(0.034, 0.036, 0.042), clamp(uv.y + 0.5, 0.0, 1.0));

    // 1. Raymarch torn paper sheet SDF
    float tPaper = 1e5;
    vec3 paperCol = bg;
    vec3 paperN = vec3(0.0);
    float paperThick = 0.0;
    float paperBevel = 0.0;
    bool hitPaper = false;
    {
        vec3 bc = vec3(-0.35, 0.0, 0.05);
        vec3 oc = ro - bc;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 1.25 * 1.25;
        float disc = b * b - c;
        if (disc > 0.0) {
            float t = max(0.05, -b - sqrt(disc));
            float tMax = -b + sqrt(disc);
            for (int i = 0; i < 84; i++) {
                vec3 p = ro + rd * t;
                float d = paperSDFOnly(p);
                if (d < 0.0005) {
                    tPaper = t;
                    hitPaper = true;
                    break;
                }
                t += clamp(d, 0.001, 0.08);
                if (t > tMax) break;
            }
        }
    }
    if (hitPaper) {
        vec3 pHit = ro + rd * tPaper;
        paperSDF(pHit, paperBevel, paperThick);
        paperN = paperNormal(pHit);
        paperCol = shadePaper(pHit, paperN, V, paperBevel, paperThick, rig);
    }

    // 2. Analytic protruding cellulose fibrils along the torn bevel edge
    vec3 fibAccum = vec3(0.0);
    float fibAlpha = 0.0;
    float bestT = tPaper;
    vec3 bestTan = paperN;
    float bestId = hitPaper ? mix(0.18, 0.42, paperBevel) : 0.0;

    // Bounding cylinder/sphere check around the tear zone
    vec3 tearCenter = vec3(0.12, 0.0, 0.02);
    vec3 ocF = ro - tearCenter;
    float bF = dot(ocF, rd);
    float cF = dot(ocF, ocF) - 0.92 * 0.92;
    if (bF * bF - cF > 0.0) {
        for (int i = 0; i < NUM_FIBRILS; i++) {
            vec3 tPrev; float rPrev;
            vec3 pPrev = evalFibril(i, 0.0, uSeed, tPrev, rPrev);
            float bestD = 1e5, bestTS = 1e5, bestS = 0.0, bestR = rPrev;
            vec3 bestTD = tPrev;
            for (int seg = 1; seg <= 4; seg++) {
                float s1 = float(seg) * 0.25;
                vec3 tCur; float rCur;
                vec3 pCur = evalFibril(i, s1, uSeed, tCur, rCur);
                vec3 res = raySegClosest(ro, rd, pPrev, pCur);
                if (res.x < bestD) {
                    bestD = res.x;
                    bestTS = res.y;
                    bestS = mix(s1 - 0.25, s1, res.z);
                    bestTD = normalize(mix(tPrev, tCur, res.z));
                    bestR = mix(rPrev, rCur, res.z);
                }
                pPrev = pCur; tPrev = tCur; rPrev = rCur;
            }
            if (bestTS < tPaper + 0.008) {
                float pxW = bestTS * pxScale;
                float halfW = max(bestR, 0.55 * pxW);
                float cov = smoothstep(halfW + 0.65 * pxW, halfW - 0.65 * pxW, bestD)
                          * pow(clamp(2.0 * bestR / max(pxW, 1e-5), 0.0, 1.0), 0.78);
                if (cov > 0.005) {
                    vec3 fc = shadeFibril(bestTD, V, rig, bestS);
                    float w = cov * (1.0 - fibAlpha);
                    fibAccum += fc * w;
                    fibAlpha = clamp(fibAlpha + w, 0.0, 1.0);
                    if (bestTS < bestT && cov > 0.18) {
                        bestT = bestTS;
                        bestTan = bestTD;
                        bestId = 0.65 + 0.30 * hash11(float(i) * 2.71);
                    }
                }
            }
        }
    }

    vec3 col = paperCol * (1.0 - fibAlpha) + fibAccum;

    if (uDebugMode == 1) {
        fragColor = vec4(bestT < 1e4 ? bestTan * 0.5 + 0.5 : vec3(0.04), 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(hitPaper || fibAlpha > 0.05 ? vec3(paperThick, paperBevel, fibAlpha) : vec3(0.04), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
