#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-09-polar-bear-coat
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 09 · polarBearCoat — Polar bear (Ursus maritimus) dorsal shoulder coat
// =============================================================================
// Anatomical & optical grounding:
//   - Species / region: Polar bear (Ursus maritimus), dorsal shoulder / hump.
//   - Primary sources:
//     * Koon (1998), "Is polar bear hair fiber optic?", Applied Optics 37(15):
//       3198-3200, https://doi.org/10.1364/AO.37.003198
//       (Refutes UV fiber-optic waveguiding; measures 2-8 dB/mm visible
//       attenuation. Establishes that the white/ivory appearance comes from
//       unpigmented keratin + strong internal scattering at the porous hollow
//       medulla, over black skin.)
//     * Cui et al. (2018), "A Thermally Insulating Textile Inspired by Polar
//       Bear Hair", Adv. Mater. 30(14):1706807,
//       https://doi.org/10.1002/adma.201706807
//       (Documents the porous air-filled hollow medulla inside coarse guard
//       hairs over dense insulating underfur.)
//   - Rendering references:
//     * Yan et al. (2015), "Physically-Accurate Fur Reflectance", ACM TOG
//       https://doi.org/10.1145/2816795.2818080 (double-cylinder medulla
//       scattering lobe: isotropic medullary scattering + outer cuticle R).
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//
// Optical validation note:
//   - Because Koon (1998) rules out lossless light-piping, we do NOT add an
//     artificial emissive/glow rim or fiber-optic core brightening. Instead,
//     the shading model combines: (1) low-absorption unpigmented keratin with
//     subtle warm ivory/sebum tint, (2) broad medullary internal scattering
//     (Yan 2015), (3) crisp outer-cortex Fresnel sheen (R), and (4) physically
//     attenuated forward transmission (TT) gated by local coat optical depth
//     and black basal skin occlusion—yielding layered silhouette volume without
//     a blown-out white halo.
//
// Artistic approximations (flagged explicitly):
//   - Body form is an idealized ursid dorsal shoulder/hump rather than a full
//     bear mesh.
//   - Guard-hair lock clusters are resolved as continuous 3D volumetric tufts
//     with macro-clumping and micro-strand modulation, using seam-free 3D
//     Voronoi cell coordinates (no polar UV pinch).
//
// Explicit entry points:
//   FurSpec furSpecDefault()
//   float   furBaseSDF(vec3 p, FurSpec s)
//   float   furOuterBound(vec3 p, FurSpec s)
//   vec3    furFlowDir(vec3 p, vec3 n, FurSpec s)
//   vec4    furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
//                     out vec3 tangent, out vec3 albedo, out float rough, out int compId)
//   vec3    furShadeFibre(vec3 T, vec3 N, vec3 L, vec3 V, vec3 albedo,
//                         float rough, float shadow, float scatter, int compId)
//   vec3    furRender(vec3 ro, vec3 rd, FurSpec s)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov
//   uLightMode (int)    0=Hero studio, 1=Neutral comparable, 2=Grazing, 3=Backlight
//   uColorMode (int)    0=Natural ivory-white, 1=Neutral grayscale, 2=Layer ID (underfur/guard)
//   uDensity (float)    [0.35, 2.0] default 1.0
//   uLength (float)     [0.35, 2.0] default 1.0
//   uModeParam (float)  [0.0, 1.0]  0=clean Arctic ivory, 1=warmer weathered/sebum-tinted coat
//   uSeed (float)       stable disorder seed
//   uDebugMode (int)    0=Beauty, 1=Tangent, 2=Component ID, 3=Step budget
//   uBgColor (vec3)     negative = default studio backdrop
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightMode;
uniform int   uColorMode;
uniform float uDensity;
uniform float uLength;
uniform float uModeParam;
uniform float uSeed;
uniform int   uDebugMode;
uniform vec3  uBgColor;

out vec4 fragColor;

const float PI  = 3.14159265359;

struct FurSpec {
    float furHeight;      // max guard-hair coat thickness
    float underFrac;      // underfur height fraction
    float layRatio;       // directional sweep/droop
    float guardFreq;      // coarse guard-hair tuft frequency
    float underFreq;      // dense fine underfur frequency
    float density;
    float betaGuard;
    float betaUnder;
    float weather;        // 0=clean ivory .. 1=warmer weathered yellow-ivory
    float seed;
    int   colorMode;
    int   lightMode;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.furHeight = 0.135 * lenMul;
    s.underFrac = 0.48;
    s.layRatio  = 1.25;
    s.guardFreq = 26.0 * sqrt(denMul);
    s.underFreq = 58.0 * sqrt(denMul);
    s.density   = denMul;
    s.betaGuard = 0.22;
    s.betaUnder = 0.36;
    s.weather   = clamp(uModeParam, 0.0, 1.0);
    s.seed      = uSeed;
    s.colorMode = uColorMode;
    s.lightMode = uLightMode;
    return s;
}

// ------------------------------------------------------------------ hashing & 3D noise
float hash12(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float hash13(vec3 q) {
    q = fract(q * 0.1031);
    q += dot(q, q.zyx + 31.32);
    return fract((q.x + q.y) * q.z);
}
vec3 hash33(vec3 q) {
    q = fract(q * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yxz + 33.33);
    return fract((q.xxy + q.yxx) * q.zyx);
}
float vnoise3(vec3 p) {
    vec3 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x),
            mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
        mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x),
            mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y),
        f.z
    );
}
float fbm3(vec3 p) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 4; i++) {
        s += a * vnoise3(p);
        p = p * 2.03 + vec3(3.1, 1.7, 5.3);
        a *= 0.5;
    }
    return s;
}

// Seam-free 3D Voronoi cell distance (eliminates all polar/UV seams)
void voronoi3Fast(vec3 x, float jitter, out float f1, out vec3 cellRnd) {
    vec3 n = floor(x), f = x - n;
    float md = 8.0;
    vec3 bestR = vec3(0.5);
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 r = hash33(n + g);
                vec3 d = g + 0.5 + jitter * (r - 0.5) - f;
                float l2 = dot(d, d);
                if (l2 < md) {
                    md = l2;
                    bestR = r;
                }
            }
        }
    }
    f1 = sqrt(md);
    cellRnd = bestR;
}

// ------------------------------------------------------------------ anatomical base form
// Ursid dorsal shoulder hump: broad convex torso with subtle scapular ridge
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 q = p;
    // Slight dorsal-scapular arch along X and broad flank fullness
    q.y -= 0.055 * exp(-q.x * q.x * 2.2) * smoothstep(-0.3, 0.4, q.y);
    vec3 r = vec3(0.84, 0.64, 0.60);
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

float furOuterBound(vec3 p, FurSpec s) {
    return furBaseSDF(p, s) - s.furHeight * 1.15;
}

vec3 baseNormal(vec3 p, FurSpec s) {
    vec2 e = vec2(1.8e-3, -1.8e-3);
    return normalize(
        e.xyy * furBaseSDF(p + e.xyy, s) +
        e.yyx * furBaseSDF(p + e.yyx, s) +
        e.yxy * furBaseSDF(p + e.yxy, s) +
        e.xxx * furBaseSDF(p + e.xxx, s)
    );
}

// ------------------------------------------------------------------ regional flow field
// Polar bear shoulder coat sweeps downward along the flanks and caudally (+X),
// parting softly over the dorsal ridge without a sharp seam.
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    float ridgePart = smoothstep(0.15, 0.65, abs(n.y));
    vec3 sweep = vec3(0.52, -0.82, 0.14 * sign(p.z + 1e-4) * (1.0 - ridgePart));
    // Add broad natural shaggy wave variation
    float w = fbm3(p * 2.6 + vec3(s.seed)) - 0.5;
    sweep.x += w * 0.35;
    sweep.z += (vnoise3(p * 3.2 + 7.1 + s.seed) - 0.5) * 0.25;
    vec3 t = sweep - n * dot(sweep, n);
    float tl = length(t);
    if (tl < 1e-4) {
        t = normalize(cross(n, vec3(0.0, 0.0, 1.0)));
    } else {
        t /= tl;
    }
    return t;
}

// ------------------------------------------------------------------ procedural fur sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 flow = furFlowDir(p, n, s);
    vec3 bitan = normalize(cross(n, flow));

    // Back-trace curved hair trajectory to root on skin surface
    // Guard hairs emerge steeply through the dense underfur, then arch gently downward
    float archBack = h * s.layRatio * (0.35 + 0.65 * hNorm * hNorm);
    vec3 pRoot = p - flow * archBack;
    // Project pRoot onto skin surface for exact root-locked cell ownership
    float dRoot = furBaseSDF(pRoot, s);
    pRoot -= n * dRoot;

    // Macro shaggy tuft clumping (polar bear coat breaks into soft irregular stepped tufts)
    float clumpNoise = fbm3(pRoot * 5.2 + vec3(s.seed, 2.3, 1.1));
    float clumpWarp = (clumpNoise - 0.5) * 0.055 * hNorm;
    vec3 pShaggy = pRoot + bitan * clumpWarp + flow * (clumpWarp * 0.4);

    // 1. Dense fine underfur bed (0 .. underFrac)
    float ufD; vec3 ufRnd;
    voronoi3Fast(pRoot * s.underFreq + vec3(s.seed * 3.1), 0.85, ufD, ufRnd);
    float ufMaxH = s.underFrac * (0.82 + 0.34 * ufRnd.x);
    float ufRad = mix(0.56, 0.14, clamp(hNorm / max(ufMaxH, 0.05), 0.0, 1.0));
    float underOcc = (hNorm < ufMaxH) ? smoothstep(ufRad + 0.18, ufRad - 0.12, ufD) : 0.0;
    // Dense insulating wool packing near the black skin
    float underBase = smoothstep(s.underFrac * 0.92, 0.05, hNorm) * 0.92;
    float underDensity = max(underOcc * 0.88, underBase);

    // 2. Coarse hollow-medulla guard-hair tufts (extending to hNorm = 1.0)
    // Slight wavy curl along each guard lock
    float wavePhase = hNorm * 4.2 + clumpNoise * 6.283;
    vec3 pGuard = pShaggy + bitan * (0.012 * sin(wavePhase) * hNorm);
    float gD1; vec3 gRnd1;
    voronoi3Fast(pGuard * s.guardFreq + vec3(s.seed * 5.7, 1.3, 4.1), 0.88, gD1, gRnd1);
    // Secondary finer guard-strand pass so individual coarse shafts read inside tufts
    float gD2; vec3 gRnd2;
    voronoi3Fast(pGuard * (s.guardFreq * 1.62) + vec3(11.3, s.seed * 2.9, 6.7), 0.86, gD2, gRnd2);

    // Tuft length envelope varies organically across the shoulder
    float tuftEnv = 0.72 + 0.32 * clumpNoise;
    float gLen1 = clamp((0.68 + 0.36 * gRnd1.x) * tuftEnv, 0.35, 1.05);
    float gLen2 = clamp((0.56 + 0.42 * gRnd2.x) * tuftEnv, 0.30, 1.00);

    float gT1 = clamp(hNorm / max(gLen1, 0.05), 0.0, 1.0);
    float gT2 = clamp(hNorm / max(gLen2, 0.05), 0.0, 1.0);
    // Coarse guard hairs stay substantial through midlength then taper smoothly
    float gRad1 = mix(0.46, 0.07, pow(gT1, 1.35));
    float gRad2 = mix(0.38, 0.05, pow(gT2, 1.25));

    float gOcc1 = (hNorm < gLen1) ? smoothstep(gRad1 + 0.14, gRad1 - 0.10, gD1) : 0.0;
    float gOcc2 = (hNorm < gLen2) ? smoothstep(gRad2 + 0.14, gRad2 - 0.10, gD2) : 0.0;
    float guardDensity = max(gOcc1, gOcc2 * 0.82);

    // Combine underfur + guard hairs
    bool isGuard = (guardDensity > underDensity * 0.65) || (hNorm > s.underFrac * 0.85);
    float totalDen = max(underDensity, guardDensity);
    // Soft tip fade at outer bound
    totalDen *= smoothstep(1.06, 0.86, hNorm);
    totalDen *= clamp(s.density, 0.35, 2.0);

    // Tangent: underfur is loftier/more matte; guard hairs sweep along the shoulder flow
    vec3 rPick = isGuard ? (gOcc1 >= gOcc2 ? gRnd1 : gRnd2) : ufRnd;
    float lift = isGuard ? mix(0.62, 0.22, hNorm) : mix(0.85, 0.55, hNorm);
    vec3 curlD = bitan * (0.18 * cos(wavePhase) + (rPick.y - 0.5) * 0.28);
    tangent = normalize(flow + n * lift + curlD);

    // Albedo & roughness
    if (s.colorMode == 1) {
        // Neutral comparable grayscale (same mean mid-gray across all 10 studies)
        float v = mix(0.38, 0.56, rPick.z) * mix(0.76, 1.05, hNorm);
        if (!isGuard) v *= 0.86;
        albedo = vec3(v);
        rough = isGuard ? s.betaGuard : s.betaUnder;
        compId = isGuard ? 1 : 0;
    } else if (s.colorMode == 2) {
        // Layer diagnostic: warm gold = guard hairs, cool slate = dense underfur
        albedo = isGuard ? vec3(0.86, 0.66, 0.32) : vec3(0.30, 0.44, 0.62);
        rough = isGuard ? s.betaGuard : s.betaUnder;
        compId = isGuard ? 1 : 0;
    } else {
        // Natural polar bear ivory-white (unpigmented keratin + subtle sebum warmth)
        // Slightly cooler/darker near the black skin root, warm ivory along shaft, cleaner tips
        vec3 cleanIvory   = vec3(0.86, 0.84, 0.79);
        vec3 warmWeath    = vec3(0.85, 0.79, 0.66);
        vec3 baseIvory    = mix(cleanIvory, warmWeath, s.weather * 0.75 + 0.25 * clumpNoise);
        vec3 underIvory   = mix(vec3(0.74, 0.71, 0.65), vec3(0.76, 0.69, 0.56), s.weather);
        // Subtle per-hair variation (never pure sterile 1.0 white)
        vec3 hairCol = isGuard
            ? baseIvory * mix(0.92, 1.03, rPick.z)
            : underIvory * mix(0.88, 1.00, rPick.z);
        // Basal shadow/cooling near black skin
        hairCol *= mix(0.68, 1.02, smoothstep(0.0, 0.55, hNorm));
        albedo = hairCol;
        rough = isGuard ? s.betaGuard : s.betaUnder;
        compId = isGuard ? 1 : 0;
    }

    return vec4(albedo, totalDen);
}

// ------------------------------------------------------------------ Hollow-medulla fibre shading
// Combines outer keratin cuticle Fresnel R with Yan (2015) isotropic medullary
// scattering and depth-controlled TT forward transmission (no emissive white glow).
float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 furShadeFibre(vec3 T, vec3 N, vec3 L, vec3 V, vec3 albedo,
                   float rough, float shadow, float scatter, int compId) {
    float sI = clamp(dot(L, T), -1.0, 1.0);
    float sR = clamp(dot(V, T), -1.0, 1.0);
    float tI = asin(sI), tR = asin(sR);
    float th = 0.5 * (tI + tR), td = 0.5 * (tI - tR);

    vec3 Lp = L - T * sI, Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
    float chalf = sqrt(0.5 + 0.5 * cphi);
    float shalf = sqrt(0.5 - 0.5 * cphi);
    float cd = max(cos(td), 0.28);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = cI / (cd * cd);

    float F = 0.046 + 0.954 * pow(clamp(1.0 - cd * chalf, 0.0, 1.0), 5.0);
    float tilt = 0.045;

    // 1. Crisp outer keratin cuticle reflection (R) - stronger on coarse guard hairs
    float rScale = (compId == 1) ? 0.26 : 0.14;
    vec3 R = vec3(F * rScale * chalf * gaussLobe(th + 2.0 * tilt, rough)) * norm;

    // 2. Hollow porous medulla internal scattering (Yan 2015 double-cylinder):
    //    Strong broad diffuse-like multiple scattering inside the hollow core
    //    gives polar bear fur its dense, chalky-silky opaque body without glowing.
    float nlWrap = clamp((dot(N, L) + 0.42) / 1.42, 0.0, 1.0);
    float medPhase = 0.45 + 0.55 * cI;
    vec3 medullaDiff = albedo * nlWrap * medPhase * 0.72;

    // 3. Controlled forward transmission (TT) through unpigmented hollow guard tips:
    //    Bounded strictly by `scatter` (which decays with optical depth & black skin)
    //    so backlit edges show warm translucent depth without a white halo.
    float nTT = exp(-5.5 * chalf * chalf) * 0.40 + pow(shalf, 10.0) * 0.55;
    vec3 warmTint = albedo * vec3(1.02, 0.98, 0.90);
    vec3 TT = (1.0 - F) * warmTint * 0.28 * nTT * gaussLobe(th - tilt, rough * 0.85 + 0.08) * norm;

    vec3 spec = clamp(R, 0.0, 1.1) * 0.48;
    vec3 trans = clamp(TT, 0.0, 0.65) * scatter;

    return medullaDiff * shadow + spec * shadow + trans;
}

// ------------------------------------------------------------------ lighting rigs
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.45);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.52);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(1.85, 1.78, 1.68);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.24, 0.27, 0.32);
        amb = vec3(0.11, 0.12, 0.14);
    } else if (mode == 3) {
        // Backlight: controlled rim illumination (cool Arctic sky fill + crisp rear sun)
        L1 = normalize(vec3(-0.22, 0.45, -0.88));
        C1 = vec3(1.95, 1.88, 1.76);
        L2 = normalize(vec3(0.55, 0.38, 0.74));
        C2 = vec3(0.32, 0.36, 0.42);
        amb = vec3(0.12, 0.14, 0.17);
    } else {
        // Hero studio lighting: crisp slightly warm key + cool Arctic sky fill
        L1 = normalize(vec3(0.60, 0.76, 0.56));
        C1 = vec3(1.42, 1.38, 1.32);
        L2 = normalize(vec3(-0.74, 0.40, -0.54));
        C2 = vec3(0.48, 0.56, 0.68);
        amb = vec3(0.19, 0.21, 0.24);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    // Slightly darker cool slate studio backdrop so pale ivory coat edge reads cleanly
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.14, 0.16, 0.19), vec3(0.24, 0.27, 0.31), smoothstep(0.2, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.78 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.52 * exp(-r2 * 1.05);
            vec3 flr = vec3(0.18, 0.19, 0.21) * sh;
            float fog = exp(-tf * 0.14);
            return mix(sky, flr, fog);
        }
    }
    return sky;
}

// ------------------------------------------------------------------ volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    float bRad = 1.15 + s.furHeight * 1.2;
    float b = dot(ro, rd);
    float c = dot(ro, ro) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return bg;
    float tNear = max(0.0, -b - sqrt(disc));
    float tFar  = -b + sqrt(disc);
    if (tFar <= 0.0) return bg;

    float t = tNear;
    bool hitEnv = false;
    for (int i = 0; i < 48; i++) {
        float d = furOuterBound(ro + rd * t, s);
        if (d < 0.002) { hitEnv = true; break; }
        t += max(d * 0.85, 0.004);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 19.0);
    float stepBase = clamp(s.furHeight / 26.0, 0.0032, 0.0095);
    t += jitter * stepBase;

    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 72; i++) {
        volSteps = i;
        if (trans < 0.015 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);

        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }
        if (dBase > s.furHeight * 1.18) {
            t += max((dBase - s.furHeight) * 0.75, stepBase * 1.5);
            continue;
        }

        float hNorm = clamp(dBase / max(s.furHeight, 1e-4), 0.0, 1.0);
        vec3 n = baseNormal(p, s);

        vec3 T, alb;
        float rough;
        int compId;
        vec4 samp = furSample(p, n, dBase, hNorm, s, T, alb, rough, compId);

        if (samp.a > 0.005) {
            // Two-tier self-shadowing: pale coat scatters light deeper than dark fur,
            // yet still attenuates toward the black basal skin so volume reads cleanly.
            float selfDepth = (1.0 - hNorm) * s.density;
            float nDotL1 = dot(n, L1);
            float nDotL2 = dot(n, L2);
            float bodyVis1 = smoothstep(-0.28, 0.25, nDotL1);
            float sh1 = exp(-1.35 * selfDepth / max(0.32, nDotL1 + 0.42)) * bodyVis1;
            // Subtle warm multiple-scattered bounce inside the pale fleece
            float ms1 = 0.22 * exp(-0.55 * selfDepth) * smoothstep(-0.45, 0.35, nDotL1);
            float sh2 = exp(-1.15 * selfDepth) * smoothstep(-0.32, 0.35, nDotL2);

            // Controlled backlit transmission: only outer tips transmit cleanly,
            // gated by grazing view-normal angle and decaying with depth.
            float edgeGate = smoothstep(0.45, 0.96, hNorm) * (1.0 - 0.72 * selfDepth);
            float backGate1 = smoothstep(-0.15, 0.65, -dot(rd, L1));
            float rimScatter1 = edgeGate * (0.28 + 0.72 * backGate1);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1 + ms1, rimScatter1, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, edgeGate * 0.25, compId) * C2
                     + alb * amb * mix(0.36, 0.95, hNorm);

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 1 ? vec3(0.88, 0.70, 0.30) : vec3(0.28, 0.46, 0.68);
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 72.0, hNorm, 0.25);

            float sigmaT = samp.a * 24.0 * (0.135 / max(s.furHeight, 0.04));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    // Black pigmented polar bear skin beneath the dense underfur
    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.16)
                     : (s.colorMode == 2) ? vec3(0.10, 0.12, 0.16)
                     : vec3(0.032, 0.030, 0.034);
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.30 + C2 * nl2 * 0.25 + amb * 0.35);
        accum += trans * skinLit;
        trans = 0.0;
    }

    return accum + trans * bg;
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 ro = (length(uCamPos) > 1e-4) ? uCamPos : vec3(0.38, 0.36, 2.30);
    vec3 ta = uCamTarget;
    float fov = (uCamFov > 1.0) ? uCamFov : 34.0;

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(rt * uv.x + up * uv.y + fw * fl);

    FurSpec s = furSpecDefault();
    vec3 col = furRender(ro, rd, s);
    col = acesToneMap(col);
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
