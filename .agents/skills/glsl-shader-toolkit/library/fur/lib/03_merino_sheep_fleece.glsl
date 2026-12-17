#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-03-merino-sheep-fleece
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 03 · merinoSheepFleece — Merino sheep (Ovis aries) mid-side wool fleece
// =============================================================================
// Anatomical grounding:
//   - Species / region: Merino sheep (Ovis aries), mid-side / flank fleece.
//   - Primary sources:
//     * Goldsworthy & Lang (1954), "49—The Relationship of Fibre Form and
//       Staple Crimp in Merino Wool", J. Textile Inst. Trans.
//       https://doi.org/10.1080/19447027.1954.10807279
//       (fine ~17-21 um crimped wool fibres bundled into coherent polygonal
//       staples with synchronized sinusoidal/helical crimp waves).
//     * Chapman & Jackson (1972), "Response to selection in Australian Merino
//       sheep. V. Inheritance of abnormal staple crimp", Aust. J. Agric. Res.
//       https://doi.org/10.1071/ar9720363
//       (irregular staple boundaries, blocky tip structure, fleece compression).
//   - Rendering references:
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//     * Yan et al. (2015), ACM TOG https://doi.org/10.1145/2816795.2818080
//
// Artistic approximations (flagged explicitly):
//   - Base body is an idealized curved mid-side barrel swatch in a studio.
//   - Individual ~19 um wool fibres are represented as a multi-scale crimped
//     procedural field inside irregular polygonal Voronoi staple volumes, plus
//     a fine crimped flyaway halo at staple tips; exact micron-scale threads
//     are filtered into macro staple crimp bands and micro-fibre relief.
//
// Geometry & coverage method:
//   - Continuous 3D ray-stepped volumetric fleece over an exact curved base
//     SDF (`furBaseSDF`). Staples are defined by domain-warped 3D Voronoi cells
//     evaluated in seam-free 3D surface coordinates, with irregular polygonal
//     fissures, per-staple height/tilt compression, blocky weathered tips, and
//     internal coherent crimp waves along the staple shaft (no repeated noodle
//     tiling).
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
//   uResolution (vec2), uTime (float), uCamPos/uCamTarget (vec3), uCamFov (float)
//   uLightMode (int)    0=Hero studio, 1=Neutral comparable, 2=Grazing, 3=Backlight
//   uColorMode (int)    0=Natural lanolin-cream wool, 1=Neutral grayscale, 2=Staple ID
//   uDensity (float)    [0.35, 2.0] default 1.0 (staple & fibre packing density)
//   uLength (float)     [0.35, 2.0] default 1.0 (staple length / fleece loft)
//   uModeParam (float)  [0.0, 1.0]  0=compressed dense fleece, 1=parted open staples
//   uSeed (float)       stable disorder seed
//   uDebugMode (int)    0=Beauty, 1=Tangent, 2=Staple/Fissure ID, 3=Step budget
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

const float PI = 3.14159265359;

struct FurSpec {
    float furHeight;      // thick wool staple loft
    float stapleFreq;     // irregular wool staples per world unit
    float crimpFreq;      // crimp cycles along staple height
    float density;        // optical density multiplier
    float beta;           // broad matte-wool roughness
    float partAmount;     // staple parting / compression release
    float seed;
    int   colorMode;
    int   lightMode;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.furHeight  = 0.145 * lenMul;
    s.stapleFreq = 5.4 * mix(0.85, 1.15, clamp((denMul - 0.35) / 1.65, 0.0, 1.0));
    s.crimpFreq  = 42.0 * lenMul;
    s.density    = denMul;
    s.beta       = 0.36;
    s.partAmount = clamp(uModeParam, 0.0, 1.0);
    s.seed       = uSeed;
    s.colorMode  = uColorMode;
    s.lightMode  = uLightMode;
    return s;
}

// ------------------------------------------------------------------ hashing & noise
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
    return mix(mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x),
                   mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
               mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x),
                   mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z);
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

// Exact-border 3D Voronoi (3x3x3 inner search, fast and seam-free on curved surfaces)
// Returns (edgeDist, F1, cellId) and outputs cellRnd3
vec3 voronoiStaple(vec3 x, float jitter, out vec3 cellRnd, out vec3 toCenter) {
    vec3 n = floor(x), f = x - n;
    vec3 mg = vec3(0.0), mr = vec3(0.0);
    float md = 8.0;
    for (int k = -1; k <= 1; k++)
    for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
        vec3 g = vec3(float(i), float(j), float(k));
        vec3 r = g + 0.5 + jitter * (hash33(n + g) - 0.5) - f;
        float d = dot(r, r);
        if (d < md) { md = d; mr = r; mg = g; }
    }
    float me = 8.0;
    for (int k = -1; k <= 1; k++)
    for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
        if (i == 0 && j == 0 && k == 0) continue;
        vec3 g = mg + vec3(float(i), float(j), float(k));
        vec3 r = g + 0.5 + jitter * (hash33(n + g) - 0.5) - f;
        vec3 dr = r - mr;
        float dr2 = dot(dr, dr);
        if (dr2 > 1e-5) {
            me = min(me, 0.5 * (dot(r, r) - md) * inversesqrt(dr2));
        }
    }
    cellRnd = hash33(n + mg + 17.3);
    toCenter = mr;
    return vec3(me, sqrt(md), hash13(n + mg));
}

// ------------------------------------------------------------------ anatomical base form
// Rounded sheep mid-side / shoulder cushion (slightly fuller than zebra flank)
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 r = vec3(0.66, 0.52, 0.48);
    vec3 qn = p / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    float dEll = k0 * (k0 - 1.0) / max(k1, 1e-4);
    // Subtle organic body contour undulation
    float bodyRoll = 0.010 * (vnoise3(p * 2.5 + s.seed) - 0.5);
    return dEll + bodyRoll;
}

float furOuterBound(vec3 p, FurSpec s) {
    return furBaseSDF(p, s) - s.furHeight * 1.32;
}

vec3 baseNormal(vec3 p, FurSpec s) {
    vec2 e = vec2(2.0e-3, -2.0e-3);
    return normalize(
        e.xyy * furBaseSDF(p + e.xyy, s) +
        e.yyx * furBaseSDF(p + e.yyx, s) +
        e.yxy * furBaseSDF(p + e.yxy, s) +
        e.xxx * furBaseSDF(p + e.xxx, s)
    );
}

// ------------------------------------------------------------------ regional flow field
// Merino wool grows mostly outward with gentle gravitational slump downward (-Y)
// and slight caudal drift (+X), plus per-staple compression lean.
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    vec3 grav = vec3(0.18, -0.92, -0.05);
    vec3 t = grav - n * dot(grav, n);
    float tl = length(t);
    if (tl < 1e-4) t = normalize(cross(n, vec3(0.0, 0.0, 1.0)));
    else t /= tl;
    return t;
}

// ------------------------------------------------------------------ procedural merino fleece sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 flow = furFlowDir(p, n, s);
    vec3 bitan = normalize(cross(n, flow));

    // Project onto skin surface so staples stay anchored to their skin follicles
    // with gentle gravitational slump along height
    float slump = h * (0.28 + 0.22 * hNorm);
    vec3 pRoot = p - n * h - flow * slump;

    // Domain warp in 3D surface space breaks Voronoi regularity into organic,
    // irregular polygonal wool staples (prevents repeating grid or noodle look)
    vec3 warp1 = vec3(
        fbm3(pRoot * 3.1 + vec3(s.seed, 1.2, 4.5)) - 0.5,
        fbm3(pRoot * 3.1 + vec3(5.3, s.seed, 2.1)) - 0.5,
        fbm3(pRoot * 3.1 + vec3(2.7, 6.4, s.seed)) - 0.5
    );
    vec3 stapleCoord = (pRoot + warp1 * 0.14) * s.stapleFreq;

    // Slight compression bend of each staple near the tips
    vec3 cRnd, toC;
    vec3 vor = voronoiStaple(stapleCoord, 0.88, cRnd, toC);
    float edgeDist = vor.x;   // 0 at staple boundary fissure, ~0.45 at staple core
    float f1       = vor.y;
    float stapleId = vor.z;

    // Sub-staple secondary clustering (creates irregular compound locks inside major staples)
    vec3 subRnd, subToC;
    vec3 subVor = voronoiStaple(stapleCoord * 2.15 + vec3(7.1, 3.3, 11.4), 0.85, subRnd, subToC);

    // Per-staple irregular height & blocky domed tip profile with granular wool-tuft relief
    float stapleTop = 0.66 + 0.24 * cRnd.x + 0.08 * (subRnd.x - 0.5);
    float crownDome = mix(0.72, 1.00, smoothstep(0.0, 0.24, edgeDist));

    // Natural parting fissures between staples: wider near the tips and under parting mode
    float gapWidth = mix(0.010, 0.070 + 0.085 * s.partAmount, smoothstep(0.18, 0.88, hNorm));
    float subGap = mix(0.0, 0.048 + 0.03 * s.partAmount, smoothstep(0.42, 0.90, hNorm));

    // Irregular wavy boundary edges (crimp interlocking across staple walls)
    float edgeNoise = (vnoise3(p * 24.0 + vec3(stapleId * 13.0)) - 0.5) * 0.085
                    + (vnoise3(p * 54.0 + vec3(stapleId * 7.0)) - 0.5) * 0.038;
    float stapleMask = smoothstep(gapWidth - 0.035, gapWidth + 0.075, edgeDist + edgeNoise);
    float subMask = mix(0.68, 1.0, smoothstep(subGap - 0.015, subGap + 0.045, subVor.x));

    // Coherent helical crimp waves inside each wool staple (Goldsworthy & Lang 1954)
    float crimpPhase = stapleId * 27.3 + cRnd.y * 6.2831;
    vec3 crimpAxis1 = normalize(flow * cos(cRnd.z * 6.2831) + bitan * sin(cRnd.z * 6.2831));
    vec3 crimpAxis2 = normalize(cross(n, crimpAxis1));

    float crimpWave = sin(hNorm * s.crimpFreq + crimpPhase);
    float crimpWave2 = cos(hNorm * s.crimpFreq * 0.97 + crimpPhase + 1.3);

    // Fine fibre strands oscillating along the staple crimp wave
    vec3 pCrimped = pRoot + crimpAxis1 * (crimpWave * 0.010) + crimpAxis2 * (crimpWave2 * 0.0065);
    float fineFibres = vnoise3(pCrimped * 78.0 + vec3(0.0, hNorm * 16.0, 0.0));
    float tipCurl    = vnoise3(pRoot * 34.0 + warp1 * 3.5);
    float tipMicro   = vnoise3(p * 95.0 + crimpAxis1 * crimpWave * 1.6);
    float microFuzz  = vnoise3(p * 145.0 + vec3(stapleId * 9.0));
    float crownFibre = 0.45 * tipCurl + 0.35 * tipMicro + 0.20 * microFuzz;

    // Granular woolly top surface: sub-tufts & crimped micro-tips break up any smooth blockiness
    float localTop = stapleTop * crownDome
                   + (tipCurl - 0.5) * 0.13
                   + (tipMicro - 0.5) * 0.075
                   + (fineFibres - 0.5) * 0.045;

    // Core wool body inside the staple
    float heightMask = smoothstep(localTop + 0.04, localTop - 0.065, hNorm);
    float coreWool = stapleMask * subMask * heightMask;

    // Crimped surface texture modulation: distinct horizontal crimp waves on staple walls
    // and fibrous curly micro-tufts across the weathered wool crown
    float wallZone = smoothstep(0.26, 0.03, edgeDist) * smoothstep(0.12, 0.88, hNorm);
    float crimpRidge = 0.5 + 0.5 * sin(hNorm * s.crimpFreq + crimpPhase + (fineFibres - 0.5) * 2.8);
    float texMod = mix(0.48 + 0.56 * crownFibre, 0.42 + 0.60 * crimpRidge, wallZone);
    texMod *= (0.68 + 0.40 * fineFibres);

    // Tight crimped wisp fuzz right on the staple surface + stray bridging fibres in crevices
    float haloZone = smoothstep(localTop - 0.04, localTop + 0.01, hNorm)
                   * smoothstep(localTop + 0.07, localTop + 0.01, hNorm)
                   * stapleMask * smoothstep(1.0, 0.92, hNorm);
    float flyaway = haloZone * smoothstep(0.50, 0.86, microFuzz) * 0.36;
    float bridgeFibre = (1.0 - stapleMask) * heightMask * smoothstep(0.0, 0.09, edgeDist)
                      * smoothstep(0.18, 0.80, hNorm) * smoothstep(0.68, 0.92, tipMicro) * 0.32;
    float baseWool = smoothstep(0.24, 0.02, hNorm) * 0.92;

    float density = max(max(coreWool * texMod, max(flyaway, bridgeFibre)), baseWool);
    density = clamp(density * s.density, 0.0, 1.0);

    // Fibre tangent: mostly outward along staple axis, tilted by compression and
    // strongly modulated by helical crimp derivative (causes soft broken sheen)
    vec3 stapleLean = (cRnd.yzx - 0.5) * 0.38;
    stapleLean -= n * dot(stapleLean, n);
    float crimpDeriv = cos(hNorm * s.crimpFreq + crimpPhase) * 0.45;
    vec3 crimpTilt = crimpAxis1 * crimpDeriv + crimpAxis2 * (-sin(hNorm * s.crimpFreq + crimpPhase) * 0.28);
    // At the weathered tip, fibres curl over tangentially to form the blocky lock cap
    float tipBend = smoothstep(localTop - 0.16, localTop, hNorm);
    vec3 tipDir = normalize(toC - n * dot(toC, n) + flow * 0.25 + 1e-4);
    tangent = normalize(n * mix(1.0, 0.35, tipBend) + flow * 0.28 + stapleLean + crimpTilt + tipDir * (0.55 * tipBend));

    // Colour & material variation
    float tipWeather = smoothstep(0.55, 0.98, hNorm);
    float fissureClean = smoothstep(0.02, 0.14, edgeDist); // deeper cleaner ivory inside fissures
    if (s.colorMode == 1) {
        // Neutral comparable grayscale (same mean ~0.46 as other studies)
        float v = mix(0.36, 0.55, 0.5 * tipCurl + 0.5 * crimpRidge);
        v *= mix(0.68, 1.04, smoothstep(0.0, 0.85, hNorm));
        v *= mix(0.76, 1.02, fissureClean);
        albedo = vec3(v);
        rough = s.beta;
        compId = wallZone > 0.4 ? 1 : 0;
    } else if (s.colorMode == 2) {
        // Diagnostic Staple ID colors
        albedo = 0.35 + 0.45 * cRnd;
        rough = 0.35;
        compId = int(stapleId * 16.0);
    } else {
        // Natural Merino wool: clean bright ivory inside staples, slightly warmer
        // lanolin-cream and subtle dust-tan weathering on the outer blocky tips
        vec3 innerIvory  = vec3(0.84, 0.81, 0.74);
        vec3 lanolinMid  = vec3(0.77, 0.72, 0.61);
        vec3 weatheredTip = vec3(0.64, 0.59, 0.49);
        vec3 baseWoolCol = mix(innerIvory, lanolinMid, smoothstep(0.2, 0.75, hNorm));
        baseWoolCol = mix(baseWoolCol, weatheredTip, tipWeather * (0.45 + 0.45 * cRnd.y));
        // Subtle per-staple tone variation
        baseWoolCol *= (0.90 + 0.20 * cRnd.z);
        // Crisp crimped wool fibre micro-contrast on crowns & staple walls
        baseWoolCol *= mix(0.76 + 0.36 * crownFibre, 0.70 + 0.42 * crimpRidge, wallZone);
        // Deep fissure crevice occlusion
        baseWoolCol *= mix(0.54, 1.0, smoothstep(0.0, 0.13, edgeDist));
        albedo = baseWoolCol;
        rough = mix(s.beta, s.beta * 1.18, tipWeather);
        compId = (flyaway > coreWool * 0.5) ? 2 : (wallZone > 0.45 ? 1 : 0);
    }

    return vec4(albedo, density);
}

// ------------------------------------------------------------------ wool fibre shading
// High-scattering, broad-roughness matte wool (strong multiple scattering, soft rim)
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
    float cd = max(cos(td), 0.32);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = cI / (cd * cd);

    float F = 0.042 + 0.958 * pow(clamp(1.0 - cd * chalf, 0.0, 1.0), 5.0);
    // Broad, soft wool cuticle reflection (never glossy or metallic)
    vec3 R = vec3(F * 0.14 * chalf * gaussLobe(th + 0.06, rough)) * norm;
    // Soft multi-scattered forward translucency at fine crimped wool edges
    float nTT = exp(-4.5 * chalf * chalf) * 0.45 + pow(shalf, 6.0) * 0.45;
    vec3 TT = albedo * (1.0 - F) * 0.34 * nTT * gaussLobe(th - 0.03, rough * 0.95) * norm;

    // Strong wrapped multiple-scattering diffuse characteristic of dense crimped wool
    float nl = clamp((dot(N, L) + 0.45) / 1.45, 0.0, 1.0);
    vec3 diff = albedo * (0.64 * nl + 0.36 * cI * nl) * 0.88;
    // Warm subsurface bounce inside dense wool staples
    float wrapBack = clamp((dot(N, L) + 0.72) / 1.72, 0.0, 1.0);
    vec3 ms = albedo * albedo * wrapBack * 0.24;

    vec3 spec = clamp(R, 0.0, 0.55) * 0.32;
    vec3 trans = clamp(TT, 0.0, 0.70) * scatter * 0.72;

    return (diff + ms) * shadow + spec * shadow + trans;
}

// ------------------------------------------------------------------ lighting rigs
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.48);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.52);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(1.95, 1.88, 1.78);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.20, 0.22, 0.25);
        amb = vec3(0.10);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.22, 0.48, -0.88));
        C1 = vec3(2.15, 2.08, 1.96);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.30, 0.32, 0.36);
        amb = vec3(0.11);
    } else {
        L1 = normalize(vec3(0.60, 0.74, 0.56));
        C1 = vec3(1.55, 1.49, 1.39);
        L2 = normalize(vec3(-0.72, 0.38, -0.58));
        C2 = vec3(0.52, 0.57, 0.65);
        amb = vec3(0.20, 0.21, 0.22);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.17, 0.175, 0.185), vec3(0.28, 0.29, 0.31), smoothstep(0.25, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.78 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.50 * exp(-r2 * 1.1);
            vec3 flr = vec3(0.21, 0.21, 0.205) * sh;
            return mix(sky, flr, exp(-tf * 0.14));
        }
    }
    return sky;
}

// ------------------------------------------------------------------ main volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    float bRad = 1.25 + s.furHeight * 1.45;
    float b = dot(ro, rd);
    float c = dot(ro, ro) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return bg;
    float tNear = max(0.0, -b - sqrt(disc));
    float tFar  = -b + sqrt(disc);
    if (tFar <= 0.0) return bg;

    // March to outer fleece envelope
    float t = tNear;
    bool hitEnv = false;
    for (int i = 0; i < 48; i++) {
        float d = furOuterBound(ro + rd * t, s);
        if (d < 0.002) { hitEnv = true; break; }
        t += max(d * 0.85, 0.005);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 17.0);
    float stepBase = clamp(s.furHeight / 28.0, 0.0032, 0.0095);
    t += jitter * stepBase;

    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 84; i++) {
        volSteps = i;
        if (trans < 0.015 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);

        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }
        if (dBase > s.furHeight * 1.35) {
            t += max((dBase - s.furHeight * 1.30) * 0.75, stepBase * 1.4);
            continue;
        }

        float hNorm = max(dBase / max(s.furHeight, 1e-4), 0.0);
        vec3 n = baseNormal(p, s);

        vec3 T, alb;
        float rough;
        int compId;
        vec4 samp = furSample(p, n, dBase, hNorm, s, T, alb, rough, compId);

        if (samp.a > 0.008) {
            // Directional staple self-shadowing: probe one short step toward key light
            // so irregular staple blocks cast real crisp shadows into adjacent fissures!
            vec3 pL = p + L1 * (s.furHeight * 0.24);
            float dBaseL = furBaseSDF(pL, s);
            float hNormL = max(dBaseL / max(s.furHeight, 1e-4), 0.0);
            float occL = 0.0;
            if (dBaseL > 0.0 && dBaseL < s.furHeight * 1.30) {
                vec3 Td, albd; float rdum; int cid;
                occL = furSample(pL, n, dBaseL, hNormL, s, Td, albd, rdum, cid).a;
            } else if (dBaseL <= 0.0) {
                occL = 1.0;
            }

            float selfDepth = (1.0 - hNorm) * (0.85 + 0.55 * s.density);
            float nDotL1 = dot(n, L1);
            float bodyVis1 = smoothstep(-0.24, 0.25, nDotL1);
            float sh1 = exp(-1.25 * selfDepth - 1.35 * occL) * bodyVis1;
            float sh2 = exp(-1.05 * selfDepth) * smoothstep(-0.30, 0.35, dot(n, L2));

            float rimScatter = smoothstep(0.45, 0.96, hNorm) * (1.0 - 0.55 * selfDepth);

            // Soft normal perturbation from staple dome/fissure micro-relief
            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.45, compId) * C2
                     + alb * amb * mix(0.32, 1.0, hNorm);

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 2 ? vec3(0.9, 0.7, 0.2) : (compId == 1 ? vec3(0.2, 0.75, 0.5) : vec3(0.3, 0.45, 0.8));
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 84.0, hNorm, 0.2);

            // High optical density per staple so wool blocks read solid & voluminous
            float sigmaT = samp.a * 42.0 * (0.145 / max(s.furHeight, 0.03));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.20) : vec3(0.42, 0.36, 0.31);
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.22 + C2 * nl2 * 0.18 + amb * 0.30);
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

    vec3 ro = (length(uCamPos) > 1e-4) ? uCamPos : vec3(0.40, 0.48, 2.25);
    vec3 ta = uCamTarget;
    float fov = (uCamFov > 1.0) ? uCamFov : 34.0;

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);

    FurSpec spec = furSpecDefault();
    vec3 col = furRender(ro, rd, spec);
    if (uDebugMode == 0) {
        col = acesToneMap(col);
        col = pow(max(col, 0.0), vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
