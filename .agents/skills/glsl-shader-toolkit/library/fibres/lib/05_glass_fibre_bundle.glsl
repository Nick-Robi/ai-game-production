#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-05-glass-fibre-bundle
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 05 · glassFibreBundle — Bent borosilicate glass-fibre optical bundle
// =============================================================================
// Physical & literature grounding:
//   - Architecture: 48 smooth cylindrical borosilicate optical fibres (eta ~ 1.50)
//     clamped inside a dark anodized aluminium ferrule on the left, sweeping
//     through a graceful ~60-degree bend and fanning slightly toward irregularly
//     cleaved circular end-faces on the right.
//   - Primary references:
//     * Snyder & Love (1983), "Optical Waveguide Theory", Chapman & Hall —
//       total internal reflection (TIR) core guidance and macro-bend radiation
//       loss on the outer curvature radius.
//     * Hecht (2017), "Optics", 5th ed. — dielectric Fresnel reflection (n=1.50)
//       and numerical-aperture exit cone from cleaved fibre ends.
//     * Marschner et al. (2003), ACM TOG — cylindrical R/TT dielectric lobes
//       with very narrow longitudinal roughness for drawn glass glints.
//
// Optical approximations (explicit):
//   - External side lighting uses analytic cylindrical Fresnel R + refracted TT
//     with faint borosilicate green-aqua absorption, plus ferrule shadow casting.
//   - End-lit TIR transport (controlled independently by uInternalLight) is
//     approximated analytically rather than tracing internal bounce rays:
//     (1) guided core radiance propagates along s in [0,1] with slight
//     exponential attenuation and exits through exact analytic cleaved end-face
//     discs with an NA-like directional lobe; (2) curvature-dependent macro-bend
//     leakage radiates softly from the outer side of the bend proportional to
//     local curvature kappa(s).
//   - When uInternalLight == 0 (e.g. Front/Key and Grazing presets), the fibres
//     respond purely to external side illumination, cleanly separating end
//     illumination from ordinary glass reflection.
//
// Documented entry points:
//   float ferruleSDF(vec3 p)
//   vec3  ferruleNormal(vec3 p)
//   vec3  evalGlassFibre(int id, float s, float seed, out vec3 tanDir, out vec3 bendOut, out float curv)
//   bool  intersectDisc(vec3 ro, vec3 rd, vec3 c, vec3 n, float r, out float tHit)
//   vec3  shadeGlassSide(vec3 p, vec3 T, vec3 bendOut, float curv, float s, vec3 V, LightRig rig, float idHash)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit/End-Lit, 4=Custom),
//   uLightDir, uInternalLight (end-lit TIR injection [0..2]), uExposure,
//   uLightMask, uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=ID, 3=Optical/TIR)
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
const int   NUM_FIBRES = 48;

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

// ------------------------------------------------------------------ dark anodized ferrule SDF
// Sits around x in [-1.18, -0.70], centered at y = -0.34, z = 0.0, tilted slightly upward
vec3 toFerruleLocal(vec3 p) {
    vec3 q = p - vec3(-0.92, -0.34, 0.0);
    // Rotate by -14 deg around Z so ferrule axis aims gently up-right along bundle entry
    float c = cos(-0.24), s = sin(-0.24);
    return vec3(c * q.x - s * q.y, s * q.x + c * q.y, q.z);
}

float ferruleSDF(vec3 p) {
    vec3 q = toFerruleLocal(p);
    float r = length(q.yz);
    // Outer stepped anodized barrel: length 0.44 along local X
    float rad = 0.155;
    // Chamfered front lip near q.x = +0.22
    rad -= 0.018 * smoothstep(0.15, 0.22, q.x);
    // Subtle machined grip grooves in the middle
    float grooves = sin(q.x * 130.0) * 0.0022 * smoothstep(-0.16, -0.12, q.x) * smoothstep(0.10, 0.06, q.x);
    vec2 dCyl = vec2(r - (rad + grooves), abs(q.x) - 0.22);
    float dOuter = min(max(dCyl.x, dCyl.y), 0.0) + length(max(dCyl, 0.0)) - 0.006;

    // Hollow front bore recess so fibres emerge cleanly from inside the collar
    float dBore = max(0.118 - r, 0.14 - q.x);
    return max(dOuter, -dBore);
}

vec3 ferruleNormal(vec3 p) {
    vec2 e = vec2(0.0012, -0.0012);
    return normalize(
        e.xyy * ferruleSDF(p + e.xyy) +
        e.yyx * ferruleSDF(p + e.yyx) +
        e.yxy * ferruleSDF(p + e.yxy) +
        e.xxx * ferruleSDF(p + e.xxx)
    );
}

// ------------------------------------------------------------------ analytic glass fibre curve
// Evaluates smooth cubic Bezier curve for fibre `id` at s in [0, 1]
vec3 evalGlassFibre(int id, float s, float seed, out vec3 tanDir, out vec3 bendOut, out float curv, out float rad) {
    float fid = float(id);
    vec3 rnd  = hash31(fid * 1.73 + seed * 17.1 + 2.3);
    vec3 rnd2 = hash31(fid * 3.19 + seed * 11.7 + 5.9);

    // Sunflower / Vogel packing inside the ferrule bore (r <= 0.105)
    float frac = (fid + 0.5) / float(NUM_FIBRES);
    float ang = fid * 2.39996323 + (rnd.x - 0.5) * 0.16;
    float rRoot = 0.102 * sqrt(frac);
    vec2 offRoot = vec2(cos(ang), sin(ang)) * rRoot;

    // Entry point firmly inside ferrule bore
    vec3 ferrAxis = normalize(vec3(cos(0.24), sin(0.24), 0.0));
    vec3 ferrUp   = vec3(-ferrAxis.y, ferrAxis.x, 0.0);
    vec3 ferrSide = vec3(0.0, 0.0, 1.0);
    vec3 p0 = vec3(-0.92, -0.34, 0.0) + ferrAxis * 0.17 + ferrUp * offRoot.x + ferrSide * offRoot.y;

    // Control point 1: continues smoothly out of the ferrule along ferrAxis
    vec3 p1 = p0 + ferrAxis * (0.58 + 0.06 * rnd.y);

    // Control point 2: sweeps upward and curves toward viewer-right (+X, +Y, slight +Z)
    float twistAng = ang + 0.45 + (rnd2.x - 0.5) * 0.18;
    float rMid = rRoot * 1.18;
    vec3 p2 = vec3(0.08, 0.36, 0.02)
            + vec3(0.0, cos(twistAng) * rMid, sin(twistAng) * rMid)
            + (rnd - 0.5) * 0.035;

    // Control point 3 (cleaved end-face): fans gently open and angles slightly toward camera (+Z)
    // so circular cleaved end-faces are clearly legible in hero & backlit views
    float fanAng = twistAng + 0.25 + (rnd2.y - 0.5) * 0.22;
    float rTip = rRoot * 2.45 + 0.015 * rnd.z;
    float lenJitter = (rnd2.z - 0.5) * 0.22;
    vec3 tipCenter = vec3(0.72 + lenJitter * 0.65, 0.16 + lenJitter * 0.30, 0.42 + lenJitter * 0.45);
    vec3 p3 = tipCenter + vec3(cos(fanAng) * rTip * 0.22, cos(fanAng) * rTip, sin(fanAng) * rTip * 1.15);
    // Cubic Bezier position, 1st and 2nd derivatives
    float om = 1.0 - s;
    float om2 = om * om;
    float s2 = s * s;
    vec3 pos = om2 * om * p0 + 3.0 * om2 * s * p1 + 3.0 * om * s2 * p2 + s2 * s * p3;
    vec3 d1  = 3.0 * om2 * (p1 - p0) + 6.0 * om * s * (p2 - p1) + 3.0 * s2 * (p3 - p2);
    vec3 d2  = 6.0 * om * (p2 - 2.0 * p1 + p0) + 6.0 * s * (p3 - 2.0 * p2 + p1);

    float speed = max(length(d1), 1e-5);
    tanDir = d1 / speed;
    // Curvature vector points inward; outer bend direction is opposite
    vec3 accPerp = d2 - tanDir * dot(d2, tanDir);
    float accLen = length(accPerp);
    curv = clamp(accLen / (speed * speed), 0.0, 4.0);
    bendOut = accLen > 1e-5 ? -accPerp / accLen : vec3(0.0, 1.0, 0.0);

    // Uniform drawn glass cladding diameter with subtle per-fibre variation
    rad = 0.0102 * (0.86 + 0.28 * rnd.x);
    return pos;
}

// Closest distance between ray (ro, rd) and line segment (a, b): returns (dist, tRay, uSeg)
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

// Exact ray-disc intersection for cleaved circular end-faces
bool intersectDisc(vec3 ro, vec3 rd, vec3 c, vec3 n, float r, out float tHit, out float rNorm) {
    float denom = dot(rd, n);
    if (abs(denom) < 1e-5) return false;
    float t = dot(c - ro, n) / denom;
    if (t < 0.01) return false;
    vec3 d = (ro + rd * t) - c;
    float dist2 = dot(d, d);
    if (dist2 > r * r) return false;
    tHit = t;
    rNorm = sqrt(dist2) / max(r, 1e-5);
    return true;
}

// ------------------------------------------------------------------ lighting rig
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

    if (uLightPreset == 1) {
        // Front / Key (external light only when uInternalLight == 0)
        rig.keyDir  = normalize(vec3(0.35, 0.58, 0.73));
        rig.keyCol  = vec3(0.98, 0.99, 1.00) * 3.4 * mKey;
        rig.fillDir = normalize(vec3(-0.70, 0.25, 0.65));
        rig.fillCol = vec3(0.50, 0.64, 0.85) * 0.55 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        // Grazing / Raking (sweeps razor-sharp cylindrical glints along bend)
        rig.keyDir  = normalize(vec3(0.92, 0.28, 0.26));
        rig.keyCol  = vec3(1.00, 0.94, 0.86) * 4.0 * mKey;
        rig.fillDir = normalize(vec3(-0.60, 0.35, 0.55));
        rig.fillCol = vec3(0.38, 0.52, 0.78) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(-0.85, 0.20, -0.45));
        rig.rimCol  = vec3(0.80, 0.92, 1.00) * 0.55 * mRim;
    } else if (uLightPreset == 3) {
        // Backlit / End-Lit mode (subdued cool back-rim so TIR end-glow dominates clearly)
        rig.keyDir  = normalize(vec3(-0.25, 0.45, -0.86));
        rig.keyCol  = vec3(0.78, 0.90, 1.00) * 1.9 * mKey;
        rig.fillDir = normalize(vec3(0.40, 0.25, 0.85));
        rig.fillCol = vec3(0.35, 0.48, 0.70) * 0.18 * mFill;
        rig.rimDir  = normalize(vec3(0.45, 0.55, -0.70));
        rig.rimCol  = vec3(0.85, 0.95, 1.00) * 1.4 * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.4, 0.55, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(0.98, 0.99, 1.00) * 3.5 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.30, 0.55));
        rig.fillCol = vec3(0.45, 0.60, 0.82) * 0.40 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.5, 0.35, -0.85));
        rig.rimCol  = vec3(0.85, 0.94, 1.00) * 0.90 * mRim;
    } else {
        // Hero: crisp overhead-side key + cool rim + active end-lit TIR glow
        rig.keyDir  = normalize(vec3(0.42, 0.68, 0.60));
        rig.keyCol  = vec3(0.96, 0.98, 1.00) * 3.0 * mKey;
        rig.fillDir = normalize(vec3(-0.75, 0.25, 0.58));
        rig.fillCol = vec3(0.42, 0.58, 0.82) * 0.42 * mFill;
        rig.rimDir  = normalize(vec3(-0.32, 0.42, -0.85));
        rig.rimCol  = vec3(0.84, 0.94, 1.00) * 1.8 * mRim;
    }
    return rig;
}

float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

// External side reflection + transmission + macro-bend TIR leakage for a smooth glass cylinder
vec3 shadeGlassSide(vec3 p, vec3 N, vec3 T, vec3 bendOut, float curv, float s, vec3 V, LightRig rig, float idHash, float endGlow) {
    float nv = clamp(dot(N, V), 0.02, 1.0);
    // Borosilicate glass Fresnel (n = 1.50, F0 = 0.04)
    float F = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
    vec3 glassTint = vec3(0.82, 0.96, 0.95);

    // Subtle dark-studio environment Fresnel rim so clear glass reads against dark ground
    vec3 Rvec = reflect(-V, N);
    float envGrad = smoothstep(-0.2, 0.8, Rvec.y);
    vec3 envCol = mix(vec3(0.03, 0.045, 0.065), vec3(0.18, 0.24, 0.32), envGrad);
    vec3 col = envCol * F * 1.65;

    // External light lobes: razor-sharp specular glints (R) + clean refracted body (TT)
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sI = clamp(dot(L, T), -1.0, 1.0);
        float sR = clamp(dot(V, T), -1.0, 1.0);
        float th = 0.5 * (asin(sI) + asin(sR));
        float td = 0.5 * (asin(sI) - asin(sR));
        vec3 Lp = L - T * sI;
        vec3 Vp = V - T * sR;
        float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
    float chalf = sqrt(0.5 + 0.5 * cphi);
    float shalf = sqrt(0.5 - 0.5 * cphi);
    float cd = max(cos(td), 0.58);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = min(cI / (cd * cd), 2.5);

    // Very smooth drawn silica surface: narrow R glint + secondary specular
    vec3 H = normalize(L + V);
    float nh = max(dot(N, H), 0.0);
    float glint = pow(nh, 180.0) * 1.45 + pow(nh, 36.0) * 0.14;
    vec3 R = vec3(F * 0.22 * chalf * gaussLobe(th, 0.06) * norm + glint * (0.22 + 0.78 * F));

    // Transmitted refracted glow through the glass core (energy-bounded)
    vec3 TT = (1.0 - F) * (1.0 - F) * glassTint * 0.045 * (exp(-5.0 * chalf * chalf) + pow(shalf, 8.0)) * gaussLobe(th, 0.14) * norm;

    // Subtle internal caustic edge highlight
    float edgeRim = pow(1.0 - nv, 2.6) * (0.20 + 0.80 * max(dot(N, L), 0.0));
    col += (R + TT + glassTint * edgeRim * 0.055) * lc;
    }

    // Controllable End-Lit TIR macro-bend leakage (zero when uInternalLight == 0)
    if (endGlow > 0.001) {
        // Distinct cool-cyan guided core spectrum so end-lit transport visually separates from white side reflection
        vec3 coreTint = mix(vec3(0.22, 0.72, 1.00), vec3(0.58, 0.92, 1.00), idHash);
        // Leaky modes escape mainly on the outer side of the tightest bend
        float outerFacing = pow(max(dot(N, bendOut), 0.0), 1.8);
        float bendLeak = smoothstep(0.55, 1.95, curv) * (0.18 + 0.82 * outerFacing);
        float shaftScatter = 0.008 + 0.14 * bendLeak;
        float coreProfile = pow(nv, 1.6);
        col += coreTint * endGlow * shaftScatter * coreProfile * exp(-0.18 * s);
    }

    return col;
}

// Shade cleaved circular fibre end-face (bright directional TIR exit cone when end-lit)
vec3 shadeCleavedEnd(vec3 N, vec3 V, float rNorm, LightRig rig, float idHash, float endGlow) {
    vec3 col = vec3(0.0);
    float nv = max(dot(N, V), 0.02);
    float F = 0.04 + 0.96 * pow(1.0 - nv, 5.0);

    // External reflection off the flat glass cleave
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), 120.0) * (0.2 + 0.8 * F);
        col += vec3(spec) * lc;
    }

    // Guided TIR exit light through the inner core (rNorm < 0.82 is core, outer ring is cladding)
    if (endGlow > 0.001) {
        float coreMask = smoothstep(0.96, 0.58, rNorm);
        float naCone = 0.55 + 2.8 * pow(nv, 1.6);
        vec3 tipCol = mix(vec3(0.32, 0.82, 1.00), vec3(0.92, 0.98, 1.00), 0.40 + 0.60 * idHash);
        col += tipCol * endGlow * coreMask * naCone * 5.2;
    }
    return col;
}

vec3 shadeFerrule(vec3 p, vec3 N, vec3 V, LightRig rig) {
    // Dark bead-blasted anodized aluminium collar
    vec3 albedo = vec3(0.028, 0.031, 0.038);
    float rough = 0.34;
    vec3 col = vec3(0.005, 0.007, 0.010);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;
        float nl = max(dot(N, L), 0.0);
        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.0);
        float nv = max(dot(N, V), 0.02);
        float F = 0.08 + 0.92 * pow(1.0 - max(dot(H, V), 0.0), 5.0);
        float a2 = rough * rough * rough * rough;
        float denom = nh * nh * (a2 - 1.0) + 1.0;
        float D = a2 / max(PI * denom * denom, 1e-5);
        float spec = F * D / max(4.0 * nl * nv + 0.1, 0.1) * nl;
        col += (albedo * (nl / PI) + vec3(spec) * 0.65) * lc;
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
    float endGlow = ((uLightMask & 4) != 0) ? clamp(uInternalLight, 0.0, 2.0) : 0.0;

    // Dark optical-bench backdrop so both glass glints and TIR tip glow separate cleanly
    vec3 bg = mix(vec3(0.008, 0.011, 0.017), vec3(0.020, 0.026, 0.038), clamp(uv.y + 0.5, 0.0, 1.0));
    bg *= clamp(1.0 - 0.28 * dot(uv, uv), 0.5, 1.0);

    // 1. Raymarch dark aluminium ferrule
    float tFerr = 1e5;
    vec3 ferrCol = bg;
    vec3 ferrN = vec3(0.0);
    bool hitFerr = false;
    {
        vec3 fc = vec3(-0.92, -0.34, 0.0);
        vec3 oc = ro - fc;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 0.34 * 0.34;
        if (b * b - c > 0.0) {
            float t = max(0.01, -b - sqrt(b * b - c));
            float tMax = -b + sqrt(b * b - c);
            for (int i = 0; i < 48; i++) {
                float d = ferruleSDF(ro + rd * t);
                if (d < 0.0006) { tFerr = t; hitFerr = true; break; }
                t += d * 0.92;
                if (t > tMax) break;
            }
        }
    }
    if (hitFerr) {
        vec3 pH = ro + rd * tFerr;
        ferrN = ferruleNormal(pH);
        ferrCol = shadeFerrule(pH, ferrN, -rd, rig);
    }

    // 2. Analytic multi-segment glass fibres + exact cleaved end-face discs
    // Translucent front-to-back approximation: track closest opaque/front glass + additive internal glints
    vec3 accumGlass = vec3(0.0);
    float accumAlpha = 0.0;
    float bestT = tFerr;
    vec3  bestTan = ferrN;
    float bestId = hitFerr ? 0.12 : 0.0;
    float bestTirVis = 0.0;

    vec3 V = -rd;
    // Bounding sphere around entire bent bundle
    vec3 bc = vec3(-0.05, 0.08, 0.12);
    vec3 ocb = ro - bc;
    float bb = dot(ocb, rd);
    float cb = dot(ocb, ocb) - 1.38 * 1.38;

    if (bb * bb - cb > 0.0) {
        for (int i = 0; i < NUM_FIBRES; i++) {
            float idHash = hash11(float(i) * 4.13 + uSeed * 7.7 + 1.0);
            vec3 tPrev, bPrev; float cPrev, rPrev;
            vec3 pPrev = evalGlassFibre(i, 0.0, uSeed, tPrev, bPrev, cPrev, rPrev);

            float bestD = 1e5;
            float bestTSeg = 1e5;
            float bestS = 0.0;
            vec3  bestP = pPrev;
            vec3  bestTDir = tPrev;
            vec3  bestBend = bPrev;
            float bestCurv = cPrev;
            float bestRad = rPrev;
            vec3  bestCylCenter = pPrev;

            for (int seg = 1; seg <= 12; seg++) {
                float s1 = float(seg) / 12.0;
                vec3 tCur, bCur; float cCur, rCur;
                vec3 pCur = evalGlassFibre(i, s1, uSeed, tCur, bCur, cCur, rCur);

                vec3 res = raySegClosest(ro, rd, pPrev, pCur);
                if (res.x < bestD) {
                    bestD = res.x;
                    bestTSeg = res.y;
                    bestS = mix(s1 - 1.0 / 12.0, s1, res.z);
                    bestCylCenter = mix(pPrev, pCur, res.z);
                    bestP = ro + rd * res.y;
                    bestTDir = normalize(mix(tPrev, tCur, res.z));
                    bestBend = normalize(mix(bPrev, bCur, res.z));
                    bestCurv = mix(cPrev, cCur, res.z);
                    bestRad = mix(rPrev, rCur, res.z);
                }
                pPrev = pCur; tPrev = tCur; bPrev = bCur; cPrev = cCur; rPrev = rCur;
            }

            // Check cleaved circular end-face disc at s = 1.0 (pPrev, tPrev, rPrev)
            float tDisc, rNorm;
            bool hitDisc = intersectDisc(ro, rd, pPrev, tPrev, rPrev * 1.05, tDisc, rNorm);
            if (hitDisc && tDisc < tFerr) {
                vec3 nFace = dot(tPrev, V) >= 0.0 ? tPrev : -tPrev;
                vec3 dCol = shadeCleavedEnd(nFace, V, rNorm, rig, idHash, endGlow);
                float covD = smoothstep(1.0, 0.82, rNorm);
                float w = covD * (1.0 - accumAlpha * 0.55);
                accumGlass += dCol * w;
                accumAlpha = clamp(accumAlpha + covD * 0.85 * (1.0 - accumAlpha), 0.0, 1.0);
                if (tDisc < bestT) {
                    bestT = tDisc;
                    bestTan = nFace;
                    bestId = 0.25 + 0.72 * idHash;
                    bestTirVis = clamp(endGlow * 0.9, 0.0, 1.0);
                }
                continue;
            }

            // Otherwise evaluate smooth cylindrical glass wall
            if (bestTSeg < tFerr) {
                float pxW = bestTSeg * pxScale;
                float halfW = max(bestRad, 0.55 * pxW);
                float edge = smoothstep(halfW + 0.6 * pxW, halfW - 0.6 * pxW, bestD);
                if (edge > 0.005) {
                    // Reconstruct true cylindrical surface normal at ray hit
                    vec3 off = bestP - bestCylCenter;
                    vec3 radial = off - bestTDir * dot(off, bestTDir);
                    float rLen = length(radial);
                    float zDepth = sqrt(max(bestRad * bestRad - rLen * rLen, 0.0));
                    vec3 viewPerp = normalize(V - bestTDir * dot(V, bestTDir) + vec3(1e-6));
                    vec3 N = normalize(radial + viewPerp * zDepth + vec3(1e-6));

                    // Back-face Fresnel + glass transparency: clear in center, more opaque at rim
                    float nv = clamp(dot(N, V), 0.05, 1.0);
                    float opacity = mix(0.86, 0.36, nv) * edge;

                    vec3 gCol = shadeGlassSide(bestP, N, bestTDir, bestBend, bestCurv, bestS, V, rig, idHash, endGlow);
                    // Strict energy-bounded front-to-back accumulation (prevents bundle washout)
                    float w = opacity * (1.0 - accumAlpha);
                    accumGlass += gCol * w;
                    accumAlpha = clamp(accumAlpha + w, 0.0, 0.96);
                    if (bestTSeg < bestT && edge > 0.25) {
                        bestT = bestTSeg;
                        bestTan = N;
                        bestId = 0.25 + 0.72 * idHash;
                        bestTirVis = clamp(endGlow * smoothstep(0.35, 1.8, bestCurv) * 0.6, 0.0, 1.0);
                    }
                }
            }
        }
    }

    vec3 col = ferrCol * (1.0 - accumAlpha * 0.78) + accumGlass;

    if (uDebugMode == 1) {
        vec3 nVis = (bestT < 1e4) ? bestTan * 0.5 + 0.5 : vec3(0.05);
        fragColor = vec4(nVis, 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(vec3(bestTirVis, accumAlpha, hitFerr ? 0.4 : 0.0), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
