#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-08-dry-grass-awns
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 08 · dryGrassAwns — Irregular dry grass seed clusters with bent stiff awns
// =============================================================================
// Physical & literature grounding:
//   - Architecture: Dried wild-oat / needlegrass (Avena / Stipa-like) panicle
//     culm bearing 12 irregular overlapping papery spikelet husks (glumes &
//     lemmas) and 44 sparse, stiff, silica-sheathed awns. Each awn roots
//     directly inside a spikelet lemma, rises as a stiff lower column, then
//     breaks at a geniculate knee bend into a slender tapered upper subule.
//   - Primary references:
//     * Elbaum et al. (2007), "The Role of Wheat Awns in the Seed Dispersal
//       Unit", Science 316 — hygroscopic awn column, geniculate bend & silica
//       epidermal stiffness.
//     * Marschner et al. (2003), ACM TOG — cylindrical R/TT scattering lobes
//       adapted for waxy silica-cuticle plant bristles (eta ~ 1.52).
//     * Artiukh (2026), Cocoon notes — minimum-1-pixel energy-preserving
//       ribbon coverage for orbit-stable silhouettes.
//
// Optical approximations (explicit):
//   - Waxy silica epidermis on dry grass awns produces a strong grazing rim
//     highlight and warm golden forward-scattered TT glow; modeled analytically
//     with cylindrical Fresnel R + forward TT + warm straw diffuse.
//   - Spikelet husks (glumes/lemmas) use an analytic translucent papery wrap
//     and thin-edge backlight transmission rather than subsurface path tracing.
//   - Shadowing uses soft SDF shadow rays against the culm and spikelet cluster.
//
// Documented entry points:
//   vec3  culmCenter(float y)
//   void  spikeletPose(int idx, float seed, out vec3 root, out vec3 tip, out vec3 dir, out float rad)
//   float clusterSDF(vec3 p, out int hitPart, out float huskU)
//   vec3  evalAwn(int id, float s, float seed, out vec3 tangent, out float rad)
//   vec3  shadeAwn(vec3 p, vec3 T, vec3 V, float strawVar, float sh, LightRig rig)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit, 4=Custom),
//   uLightDir, uInternalLight (backlit/rim accent), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Component/Awn ID, 3=Coverage/Rim)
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
const int   NUM_SPIKELETS = 12;
const int   NUM_AWNS      = 44;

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

// Gently bowed central grass culm (stem) for y in [-0.85, 0.30]
vec3 culmCenter(float y) {
    float t = clamp((y + 0.85) / 1.15, 0.0, 1.0);
    return vec3(0.055 * sin(t * 2.1 - 0.3) - 0.03 * t, y, 0.035 * cos(t * 1.9) - 0.035);
}

// Deterministic irregular spikelet placement along the upper culm
void spikeletPose(int idx, float seed, out vec3 root, out vec3 tip, out vec3 dir, out float rad) {
    float fi = float(idx);
    vec3 r = hash31(fi * 4.13 + seed * 13.7 + 2.5);
    float frac = (fi + 0.4) / float(NUM_SPIKELETS);
    float y = mix(-0.36, 0.24, pow(frac, 0.92)) + (r.x - 0.5) * 0.04;
    // Irregular phyllotaxis around the culm
    float az = fi * 2.39996 + (r.y - 0.5) * 0.45;
    float tilt = mix(0.68, 0.26, frac) + (r.z - 0.5) * 0.16;

    root = culmCenter(y);
    dir = normalize(vec3(sin(tilt) * cos(az), cos(tilt), sin(tilt) * sin(az)));
    float len = mix(0.24, 0.16, frac) * (0.85 + 0.30 * r.x);
    tip = root + dir * len;
    rad = mix(0.042, 0.028, frac) * (0.88 + 0.24 * r.y);
}

// Capsule-spindle SDF for a papery grass spikelet husk
float spindleSDF(vec3 p, vec3 a, vec3 b, float rMax, out float uOut) {
    vec3 pa = p - a, ba = b - a;
    float ba2 = dot(ba, ba);
    float h = clamp(dot(pa, ba) / max(ba2, 1e-6), 0.0, 1.0);
    uOut = h;
    // Bulging lemma belly tapering cleanly to both base and pointed tip
    float prof = sin(pow(h, 0.78) * PI) * rMax + 0.004 * (1.0 - h);
    vec3 q = pa - ba * h;
    // Slight papery flattening perpendicular to radial direction
    float d = length(q) - prof;
    return d;
}

float clusterSDF(vec3 p, out int hitPart, out float huskU) {
    // 1. Central culm stem
    float yc = clamp(p.y, -0.85, 0.26);
    vec3 cPos = culmCenter(yc);
    float rStem = mix(0.022, 0.011, clamp((yc + 0.85) / 1.11, 0.0, 1.0));
    // Subtle botanical node swelling
    float nodeBump = exp(-pow((yc + 0.54) * 26.0, 2.0)) * 0.005;
    float dStem = length(p - cPos) - (rStem + nodeBump);
    float bestD = dStem;
    hitPart = 0;
    huskU = clamp((yc + 0.85) / 1.11, 0.0, 1.0);

    // 2. 12 irregular spikelets
    for (int i = 0; i < NUM_SPIKELETS; i++) {
        vec3 a, b, dir; float rad;
        spikeletPose(i, uSeed, a, b, dir, rad);
        // Tight bounding sphere prune
        vec3 mid = 0.5 * (a + b);
        float bRad = 0.5 * length(b - a) + rad + 0.02;
        if (length(p - mid) - bRad > bestD) continue;

        float u;
        float dSp = spindleSDF(p, a, b, rad, u);
        // Longitudinal chaff rib relief (Lipschitz-safe)
        vec3 local = p - mix(a, b, u);
        float ang = atan(local.z, local.x);
        dSp += sin(ang * 7.0 + float(i) * 1.7) * 0.0014 * sin(u * PI);

        if (dSp < bestD) {
            bestD = dSp;
            hitPart = i + 1;
            huskU = u;
        }
    }
    return bestD;
}

float clusterSDFOnly(vec3 p) {
    int hp; float hu;
    return clusterSDF(p, hp, hu);
}

vec3 clusterNormal(vec3 p) {
    vec2 e = vec2(0.0015, -0.0015);
    return normalize(
        e.xyy * clusterSDFOnly(p + e.xyy) +
        e.yyx * clusterSDFOnly(p + e.yyx) +
        e.yxy * clusterSDFOnly(p + e.yxy) +
        e.xxx * clusterSDFOnly(p + e.xxx)
    );
}

// ------------------------------------------------------------------ stiff bent awns (geniculate)
// Each awn roots directly inside a spikelet lemma (zero floating roots), rises stiffly,
// then breaks at a characteristic knee bend (s ~ 0.58) into a slender tapered tip.
vec3 evalAwn(int id, float s, float seed, out vec3 tangent, out float rad) {
    float fid = float(id);
    vec3 r1 = hash31(fid * 2.71 + seed * 19.3 + 4.1);
    vec3 r2 = hash31(fid * 6.13 + seed * 11.9 + 8.7);

    int spIdx = id % NUM_SPIKELETS;
    vec3 spRoot, spTip, spDir; float spRad;
    spikeletPose(spIdx, seed, spRoot, spTip, spDir, spRad);

    // Root firmly on the upper dorsal ridge of the spikelet (u in [0.55, 0.96])
    float uAttach = mix(0.55, 0.96, r1.x);
    vec3 p0 = mix(spRoot, spTip, uAttach);

    // Stiff lower awn column direction: continues outward & upward from spikelet
    vec3 upBias = normalize(spDir + vec3(0.0, 0.55, 0.0) + (r1 - 0.5) * 0.38);
    float len = mix(0.52, 0.98, r1.y) * (id < 24 ? 1.0 : 0.62); // long primary awns + shorter bristles

    // Knee point (geniculate bend around s = 0.55)
    vec3 pKnee = p0 + upBias * (len * 0.54);

    // Sharp botanical knee bend outward/sideways into a springy, slightly arching subule tip
    vec3 bendAxis = normalize(cross(upBias, vec3(r2.x - 0.5, 0.25, r2.y - 0.5) + vec3(0.001)));
    float bendAmt = mix(0.32, 0.72, r2.z) * (id < 24 ? 1.0 : 0.55);
    vec3 tipDir = normalize(upBias * cos(bendAmt) + bendAxis * sin(bendAmt) + vec3(0.0, -0.18 * bendAmt, 0.0));
    vec3 pTip = pKnee + tipDir * (len * 0.52);

    // Piecewise C1-smoothed geniculate curve: stiff lower shaft + sharp knee + stiff upper subule
    float kneeS = 0.54;
    vec3 pos, dpos;
    if (s < kneeS) {
        float u = s / kneeS;
        // Very slight stiff bow in lower column
        vec3 midA = mix(p0, pKnee, 0.5) + vec3(0.0, 0.015 * len, 0.0);
        float om = 1.0 - u;
        pos  = om * om * p0 + 2.0 * om * u * midA + u * u * pKnee;
        dpos = (2.0 * om * (midA - p0) + 2.0 * u * (pKnee - midA)) / kneeS;
    } else {
        float u = (s - kneeS) / (1.0 - kneeS);
        // Smooth blend right at the knee, then straight/stiffly arching upper subule
        vec3 midB = mix(pKnee, pTip, 0.5) + tipDir * (0.02 * len) - vec3(0.0, 0.025 * len, 0.0);
        float om = 1.0 - u;
        pos  = om * om * pKnee + 2.0 * om * u * midB + u * u * pTip;
        dpos = (2.0 * om * (midB - pKnee) + 2.0 * u * (pTip - midB)) / (1.0 - kneeS);
    }

    tangent = normalize(dpos + vec3(1e-6));
    // Stiff tapered bristle: thicker lower column tapering to a needle-sharp tip
    float rBase = (id < 24 ? 0.0052 : 0.0034) * (0.85 + 0.30 * r2.x);
    rad = rBase * mix(1.0, 0.15, pow(s, 0.75));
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
    vec3 diff = (ro + rd * t) - (a + ab * u);
    return vec3(length(diff), t, u);
}

// Orbit-stable energy-preserving sub-pixel coverage
float awnCoverage(float dist, float rad, float pxWorld) {
    float halfW = max(rad, 0.58 * pxWorld);
    float edge = smoothstep(halfW + 0.65 * pxWorld, halfW - 0.65 * pxWorld, dist);
    float thin = clamp((2.0 * rad) / max(pxWorld, 1e-5), 0.0, 1.0);
    return edge * pow(thin, 0.72);
}

// ------------------------------------------------------------------ lighting & silica-straw shading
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
    float rimBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        // Front / Key
        rig.keyDir  = normalize(vec3(0.42, 0.55, 0.72));
        rig.keyCol  = vec3(1.00, 0.94, 0.84) * 3.1 * mKey;
        rig.fillDir = normalize(vec3(-0.70, 0.28, 0.65));
        rig.fillCol = vec3(0.48, 0.60, 0.82) * 0.48 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        // Grazing / Raking: strong golden-white grazing highlight along stiff awns & chaff ribs
        rig.keyDir  = normalize(vec3(0.95, 0.18, 0.24));
        rig.keyCol  = vec3(1.00, 0.88, 0.68) * 3.8 * mKey;
        rig.fillDir = normalize(vec3(-0.65, 0.30, 0.65));
        rig.fillCol = vec3(0.40, 0.54, 0.76) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(-0.88, 0.18, -0.44));
        rig.rimCol  = vec3(1.00, 0.92, 0.76) * 0.85 * mRim;
    } else if (uLightPreset == 3) {
        // Backlit: late-afternoon golden-hour glow through awns and papery glume margins
        rig.keyDir  = normalize(vec3(-0.22, 0.34, -0.91));
        rig.keyCol  = vec3(1.00, 0.88, 0.66) * (3.4 + 1.4 * rimBoost) * mKey;
        rig.fillDir = normalize(vec3(0.35, 0.32, 0.88));
        rig.fillCol = vec3(0.45, 0.56, 0.78) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(0.38, 0.22, -0.90));
        rig.rimCol  = vec3(1.00, 0.94, 0.80) * (1.6 + 0.9 * rimBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.45, 0.5, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.94, 0.84) * 3.3 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.32, 0.60));
        rig.fillCol = vec3(0.46, 0.58, 0.80) * 0.36 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.5, 0.32, -0.85));
        rig.rimCol  = vec3(1.00, 0.92, 0.76) * (1.3 * rimBoost) * mRim;
    } else {
        // Hero: warm low-angle side key + crisp opposite rim for golden-hour grass grazing highlight
        rig.keyDir  = normalize(vec3(0.68, 0.42, 0.60));
        rig.keyCol  = vec3(1.00, 0.91, 0.76) * 2.9 * mKey;
        rig.fillDir = normalize(vec3(-0.72, 0.28, 0.62));
        rig.fillCol = vec3(0.45, 0.58, 0.80) * 0.38 * mFill;
        rig.rimDir  = normalize(vec3(-0.42, 0.36, -0.83));
        rig.rimCol  = vec3(1.00, 0.93, 0.80) * (2.6 + 1.2 * rimBoost) * mRim;
    }
    return rig;
}

float softShadowCluster(vec3 p, vec3 L) {
    float t = 0.015;
    float res = 1.0;
    for (int i = 0; i < 16; i++) {
        float d = clusterSDFOnly(p + L * t);
        if (d < 0.001) return 0.08;
        res = min(res, 10.0 * d / t);
        t += clamp(d, 0.014, 0.12);
        if (t > 1.0) break;
    }
    return clamp(res, 0.08, 1.0);
}

float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 shadeAwn(vec3 p, vec3 T, vec3 V, float strawVar, float sAlong, LightRig rig) {
    // Dry straw-gold cellulose with bleached pale tips
    vec3 baseCol = mix(vec3(0.42, 0.29, 0.13), vec3(0.66, 0.52, 0.28), strawVar);
    vec3 albedo = mix(baseCol, vec3(0.76, 0.66, 0.44), smoothstep(0.45, 1.0, sAlong) * 0.55);

    vec3 col = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sh = (i == 0) ? softShadowCluster(p, L) : 1.0;
        float sI = clamp(dot(L, T), -1.0, 1.0);
        float sR = clamp(dot(V, T), -1.0, 1.0);
        float th = 0.5 * (asin(sI) + asin(sR));
        float td = 0.5 * (asin(sI) - asin(sR));
        vec3 Lp = L - T * sI;
        vec3 Vp = V - T * sR;
        float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
        float chalf = sqrt(0.5 + 0.5 * cphi);
        float shalf = sqrt(0.5 - 0.5 * cphi);
        float cd = max(cos(td), 0.26);
        float cI = sqrt(max(1.0 - sI * sI, 0.0));
        float norm = cI / (cd * cd);

        // Waxy silica cuticle: crisp uncolored R grazing glint + warm translucent TT
        float F = 0.045 + 0.955 * pow(1.0 - cd * chalf, 5.0);
        float beta = 0.125;
        vec3 R = vec3(F * 0.36 * chalf * gaussLobe(th, beta)) * norm;
        vec3 TT = (1.0 - F) * (1.0 - F) * albedo * 0.72 * (exp(-5.0 * chalf * chalf) + pow(shalf, 10.0)) * gaussLobe(th, 0.8 * beta + 0.03) * norm;
        vec3 diff = albedo * 0.28 * cI;

        col += ((R + diff) * sh + TT * mix(0.25, 1.0, sh)) * lc;
    }
    return col;
}

vec3 shadeCluster(vec3 p, vec3 N, vec3 V, int hitPart, float huskU, LightRig rig) {
    float n1 = vnoise3(p * 28.0);
    vec3 stemCol = mix(vec3(0.24, 0.19, 0.10), vec3(0.38, 0.30, 0.15), n1);
    vec3 huskBase = mix(vec3(0.32, 0.22, 0.10), vec3(0.58, 0.44, 0.22), smoothstep(0.0, 0.85, huskU));
    huskBase *= 0.85 + 0.30 * hash11(float(hitPart) * 3.71 + uSeed * 5.1);
    vec3 albedo = (hitPart == 0) ? stemCol : huskBase;
    float rough = (hitPart == 0) ? 0.55 : 0.46;

    vec3 col = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sh = (i == 0) ? softShadowCluster(p + N * 0.005, L) : 1.0;
        float nl = max(dot(N, L), 0.0);
        float wrapNL = clamp((dot(N, L) + 0.25) / 1.25, 0.0, 1.0);
        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.0);
        float nv = max(dot(N, V), 0.02);
        float F = 0.04 + 0.96 * pow(1.0 - max(dot(H, V), 0.0), 5.0);
        float a2 = rough * rough * rough * rough;
        float denom = nh * nh * (a2 - 1.0) + 1.0;
        float D = a2 / max(PI * denom * denom, 1e-5);
        float spec = F * D / max(4.0 * nl * nv + 0.1, 0.1) * nl;

        // Papery chaff rim translucency under grazing/backlight
        float trans = (hitPart > 0 ? 1.0 : 0.15) * pow(max(dot(-V, L), 0.0), 3.0) * (0.35 + 0.65 * huskU) * 0.55;
        float grazingRim = pow(1.0 - nv, 3.0) * max(dot(L, -V) * 0.5 + 0.5, 0.0) * 0.22;

        col += ((albedo * (wrapNL / PI) + vec3(spec)) * sh + albedo * (trans + grazingRim)) * lc;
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

    // Deep charcoal-umber studio backdrop (highlights golden grazing awns cleanly)
    vec3 bg = mix(vec3(0.015, 0.014, 0.016), vec3(0.032, 0.030, 0.034), clamp(uv.y + 0.5, 0.0, 1.0));
    bg *= clamp(1.0 - 0.24 * dot(uv, uv), 0.6, 1.0);

    // 1. Raymarch culm & irregular spikelet seed clusters
    float tClus = 1e5;
    bool hitClus = false;
    vec3 clusCol = bg;
    vec3 bestTan = vec3(0.0);
    float bestId = 0.0;

    {
        vec3 oc = ro - vec3(0.0, -0.22, 0.0);
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 0.85 * 0.85;
        float disc = b * b - c;
        if (disc > 0.0) {
            float t = max(0.01, -b - sqrt(disc));
            float tMax = -b + sqrt(disc);
            for (int i = 0; i < 80; i++) {
                vec3 p = ro + rd * t;
                float d = clusterSDFOnly(p);
                if (d < 0.0006) {
                    tClus = t;
                    hitClus = true;
                    break;
                }
                t += d * 0.88;
                if (t > tMax) break;
            }
        }
    }

    if (hitClus) {
        vec3 pHit = ro + rd * tClus;
        int hp; float hu;
        clusterSDF(pHit, hp, hu);
        vec3 N = clusterNormal(pHit);
        clusCol = shadeCluster(pHit, N, -rd, hp, hu, rig);
        bestTan = N;
        bestId = 0.08 + 0.03 * float(hp);
    }

    // 2. Analytic stiff bent awns (5 segments each for crisp geniculate knee)
    vec3 accumCol = vec3(0.0);
    float accumAlpha = 0.0;
    float bestT = tClus;

    {
        vec3 oc = ro - vec3(0.0, 0.16, 0.0);
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 1.35 * 1.35;
        if (b * b - c > 0.0) {
            vec3 V = -rd;
            for (int i = 0; i < NUM_AWNS; i++) {
                vec3 tPrev; float rPrev;
                vec3 pPrev = evalAwn(i, 0.0, uSeed, tPrev, rPrev);

                float bestD = 1e5, bestTSeg = 1e5, bestS = 0.0, bestRad = rPrev;
                vec3 bestTDir = tPrev;
                for (int seg = 1; seg <= 5; seg++) {
                    float s1 = float(seg) * 0.20;
                    vec3 tCur; float rCur;
                    vec3 pCur = evalAwn(i, s1, uSeed, tCur, rCur);
                    vec3 res = raySegClosest(ro, rd, pPrev, pCur);
                    if (res.x < bestD) {
                        bestD = res.x;
                        bestTSeg = res.y;
                        bestS = mix(s1 - 0.20, s1, res.z);
                        bestTDir = normalize(mix(tPrev, tCur, res.z));
                        bestRad = mix(rPrev, rCur, res.z);
                    }
                    pPrev = pCur; tPrev = tCur; rPrev = rCur;
                }

                if (bestTSeg < tClus + 0.005) {
                    float pxW = bestTSeg * pxScale;
                    float cov = awnCoverage(bestD, bestRad, pxW);
                    if (cov > 0.005) {
                        vec3 pF = ro + rd * bestTSeg;
                        float sVar = hash11(float(i) * 5.17 + uSeed * 7.3);
                        vec3 fCol = shadeAwn(pF, bestTDir, V, sVar, bestS, rig);
                        float w = cov * (1.0 - accumAlpha);
                        accumCol += fCol * w;
                        accumAlpha = clamp(accumAlpha + w, 0.0, 1.0);
                        if (bestTSeg < bestT && cov > 0.20) {
                            bestT = bestTSeg;
                            bestTan = bestTDir;
                            bestId = 0.45 + 0.52 * sVar;
                        }
                    }
                }
            }
        }
    }

    vec3 col = clusCol * (1.0 - accumAlpha) + accumCol;

    if (uDebugMode == 1) {
        vec3 nVis = (bestT < 1e4) ? bestTan * 0.5 + 0.5 : vec3(0.05);
        fragColor = vec4(nVis, 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(vec3(accumAlpha, hitClus ? 0.4 : 0.0, 0.15), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
