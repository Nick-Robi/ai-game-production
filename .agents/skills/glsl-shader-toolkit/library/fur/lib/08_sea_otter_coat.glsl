#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-08-sea-otter-coat
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 08 · seaOtterCoat — Sea otter (Enhydra lutris) ultra-dense pelage (dry & wet)
// =============================================================================
// Anatomical grounding:
//   - Species / region: Sea otter (Enhydra lutris), dorsal-lateral torso pelage.
//   - Primary sources:
//     * Williams, T. D., Allen, D. D., Groff, J. M., & Glass, R. L. (1992),
//       "An analysis of California sea otter (Enhydra lutris) pelage and
//       integument", Marine Mammal Science
//       https://doi.org/10.1111/j.1748-7692.1992.tb00120.x
//       (densest mammalian fur: ~100,000-160,000 hairs/cm^2; compound bundles
//       of 1 guard hair + 30-70 ultra-fine wavy underhairs 8-12 um wide,
//       underfur ~15-20 mm, guard hairs ~22-30 mm).
//     * Kenyon, K. W. (1969), "The sea otter in the Eastern Pacific Ocean",
//       North American Fauna https://doi.org/10.3996/nafa.68.0001
//       (interlocking underfur traps insulating air; wetted outer fibres
//       cohere by surface tension into parted, dark, sleek tufts over the
//       drier insulating underlayer).
//   - Rendering references:
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//     * Yan et al. (2015), ACM TOG https://doi.org/10.1145/2816795.2818080
//
// Artistic approximations (flagged explicitly):
//   - Base form is an idealized streamlined marine torso swell rather than a
//     full sea otter mesh.
//   - Ultra-fine ~10 um underhairs are far below pixel footprint; dry mode
//     represents the micro-fibre cushion via multi-octave fine-strand volume
//     filtering + subtle emergent guard hairs, while wet mode resolves
//     capillary-cohered macro-clumps and parted valleys explicitly.
//   - Surface clumping (`clumpAmt`) and wet-film specular sheen (`sheenAmt`)
//     are parameterized and computed independently in `furSample` and
//     `furShadeFibre`.
//
// Geometry & coverage method:
//   - Continuous 3D ray-stepped high-density pelage volume with seamless
//     3D-projected coordinates. In dry mode (`uModeParam = 0`), a lofty,
//     velvety high-density underfur cushion sits under sparse longer guard
//     hairs. In wetted/parted mode (`uModeParam = 1`), capillary attraction
//     pulls upper fibres into pointed Voronoi-parted ridges exposing deeper
//     parting valleys, while an independent water-film clearcoat lobe adds
//     sharp wet Fresnel sheen and optical wet-darkening.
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
//   uResolution (vec2), uTime (float)
//   uCamPos, uCamTarget (vec3), uCamFov (float, deg)
//   uLightMode (int)    0=Hero studio, 1=Neutral comparable, 2=Grazing, 3=Backlight
//   uColorMode (int)    0=Natural sea otter, 1=Neutral grayscale, 2=Clump/Sheen diagnostic
//   uDensity (float)    [0.35, 2.0] default 1.0 (pelage density)
//   uLength (float)     [0.35, 2.0] default 1.0 (coat height)
//   uModeParam (float)  [0.0, 1.0]  0.0=Dry lofted pelage, 1.0=Wetted & parted pelage
//   uSeed (float)       stable disorder seed
//   uDebugMode (int)    0=Beauty, 1=Normal/Tangent, 2=Component ID, 3=Step budget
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
const float TAU = 6.28318530718;

struct FurSpec {
    float furHeight;      // max coat height (underfur + guard tips)
    float underRatio;     // fraction of height occupied by dense underfur
    float strandFreq;     // fine pelage fibre frequency
    float clumpFreq;      // capillary wet-clump frequency
    float clumpAmt;       // independent surface clumping & parting [0, 1]
    float sheenAmt;       // independent water-film wet sheen & darkening [0, 1]
    float density;        // optical density multiplier
    float betaDry;        // dry fine-fibre roughness (soft plush sheen)
    float betaWet;        // wet-film clearcoat roughness (sleek specular)
    float seed;
    int   colorMode;
    int   lightMode;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    float wet = clamp(uModeParam, 0.0, 1.0);
    // Wetted pelage compresses slightly in loft (~18%) as outer tips cohere
    s.furHeight  = 0.082 * lenMul * mix(1.0, 0.84, wet);
    s.underRatio = 0.74;
    s.strandFreq = 135.0 * sqrt(denMul);
    s.clumpFreq  = 9.5;
    // Independent physical levers: clumping ramps slightly ahead of full water film,
    // and can be decoupled in diagnostic mode (uColorMode == 2)
    s.clumpAmt   = smoothstep(0.0, 0.90, wet);
    s.sheenAmt   = smoothstep(0.10, 1.0, wet);
    s.density    = denMul;
    s.betaDry    = 0.28;
    s.betaWet    = 0.095;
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
vec2 hash22(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.xx + q.yz) * q.zy);
}
vec3 hash33(vec3 q) {
    q = fract(q * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yxz + 33.33);
    return fract((q.xxy + q.yxx) * q.zyx);
}
float vnoise2(vec2 p) {
    vec2 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash12(i), hash12(i + vec2(1, 0)), f.x),
               mix(hash12(i + vec2(0, 1)), hash12(i + vec2(1, 1)), f.x), f.y);
}
float fbm2(vec2 p) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = mat2(1.6, 1.2, -1.2, 1.6) * p;
        a *= 0.5;
    }
    return s;
}

// Seamless 3D Voronoi for capillary wet clumps (returns F1, border dist, cell rnd, vec to center)
vec4 voronoiClump3D(vec3 x, float jitter, out vec3 toCenter) {
    vec3 n = floor(x), f = x - n;
    float md = 8.0, md2 = 8.0;
    vec3 mr = vec3(0.0), mg = vec3(0.0);
    for (int k = -1; k <= 1; k++)
    for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
        vec3 g = vec3(float(i), float(j), float(k));
        vec3 r = g + 0.5 + jitter * (hash33(n + g) - 0.5) - f;
        float d = dot(r, r);
        if (d < md) {
            md2 = md;
            md = d;
            mr = r;
            mg = g;
        } else if (d < md2) {
            md2 = d;
        }
    }
    toCenter = mr;
    float f1 = sqrt(md);
    float edge = sqrt(md2) - f1;
    vec3 cid = hash33(n + mg);
    return vec4(f1, edge, cid.x, cid.y);
}

// ------------------------------------------------------------------ anatomical base form
// Streamlined sea otter dorsal-lateral torso form
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 q = p;
    vec3 r = vec3(0.88, 0.58, 0.56);
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    float dEll = k0 * (k0 - 1.0) / max(k1, 1e-4);
    // Subtle organic marine torso swell
    float swell = 0.008 * sin(q.x * 3.8 + 0.4) * exp(-q.y * q.y * 2.5);
    return dEll - swell;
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

// Hydrodynamic streamlined flow (cranial -> caudal along +X, gentle ventral sweep)
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    float swirl = 0.16 * sin(p.x * 2.6 + p.z * 2.1 + s.seed * 1.9);
    // Streamlined dorsal-to-ventral & caudal flow; keeps flow poles off the side profile
    vec3 desired = normalize(vec3(0.56, -0.80 + swirl * 0.35, -0.14 * p.x));
    vec3 t = desired - n * dot(desired, n);
    float tl = length(t);
    if (tl < 1e-4) t = normalize(cross(n, vec3(0.0, 0.0, 1.0)));
    else t /= tl;
    return t;
}

// Seamless triplanar/cylindrical fine-fibre evaluator
void nearestFineStrand(vec2 uv, float jitter, out float dist, out vec2 rnd) {
    vec2 i = floor(uv), f = uv - i;
    float md = 8.0;
    vec2 bestR = vec2(0.5);
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(float(x), float(y));
            vec2 r = hash22(i + g);
            vec2 d = g + 0.5 + jitter * (r - 0.5) - f;
            float l2 = dot(d, d);
            if (l2 < md) {
                md = l2;
                bestR = r;
            }
        }
    }
    dist = sqrt(md);
    rnd = bestR;
}

// ------------------------------------------------------------------ procedural fur sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 flow = furFlowDir(p, n, s);
    vec3 bitan = normalize(cross(n, flow));

    // Hydrodynamic layback increases when wetted (water drags outer coat sleeker)
    float layRatio = mix(1.15, 2.25, s.clumpAmt);
    vec3 pRoot = p - flow * (h * layRatio * (0.55 + 0.45 * hNorm));

    // Seamless 3D wet-clump Voronoi field stretched along hydrodynamic flow
    vec3 clumpCoord = pRoot * s.clumpFreq + vec3(s.seed * 2.3, 0.0, s.seed * 1.7);
    // Anisotropically stretch clumps along flow direction so wet tufts form sleek pointed locks
    clumpCoord -= flow * dot(clumpCoord, flow) * 0.52;
    vec3 toCenter;
    vec4 vc = voronoiClump3D(clumpCoord, 0.85, toCenter);
    float cDist = vc.x;   // 0 at clump core, ~0.7 at parting valley
    float cEdge = vc.y;   // 0 right in the parted crease between tufts
    float cLenVar = mix(0.76, 1.12, vc.z);

    // Capillary clumping pulls upper fibres toward the clump center, opening parted valleys
    float pullProfile = smoothstep(0.18, 0.92, hNorm) * s.clumpAmt;
    // Pointed wet-tuft envelope: shrinks radially toward tip when clumped
    float clumpRadius = mix(1.35, mix(0.62, 0.10, pow(hNorm, 1.05)), s.clumpAmt);
    float wetClumpMask = smoothstep(clumpRadius + 0.12, clumpRadius - 0.10, cDist);
    // Deep parting crease between wetted clumps (exposes dark damp undercoat, never bare hole)
    float partCrease = mix(1.0, smoothstep(0.04, 0.32, cEdge), pullProfile * 0.94);
    // Seamless wrapped azimuthal coordinates for fine underfur & guard hair striations
    float theta = atan(pRoot.x, pRoot.z);
    float Nwrap = floor(s.strandFreq * 0.72 + 0.5);
    vec2 stUV = vec2((theta / TAU + 0.5) * Nwrap, pRoot.y * s.strandFreq * 0.42);
    // Pull fine strands slightly toward clump centers when wet
    vec2 pullUV = vec2(dot(toCenter, bitan), dot(toCenter, flow)) * (pullProfile * 2.4);
    stUV -= pullUV;

    // 1. Ultra-dense fine underfur layer (dense plush cushion in dry mode; compressed base in wet)
    float dU; vec2 rndU;
    nearestFineStrand(stUV, 0.88, dU, rndU);
    float uLen = s.underRatio * mix(0.86, 1.08, rndU.x) * mix(1.0, cLenVar, s.clumpAmt * 0.7);
    float uRad = mix(0.56, 0.12, clamp(hNorm / max(uLen, 0.05), 0.0, 1.0));
    float uStrand = (hNorm < uLen) ? smoothstep(uRad + 0.20, uRad - 0.12, dU) : 0.0;
    // Ultra-dense interlocking air-trapping underfur base (100k+ hairs/cm^2)
    float uPlush = smoothstep(s.underRatio * 1.02, 0.08, hNorm) * mix(0.92, 0.48, s.clumpAmt);
    float uOcc = max(uStrand * 0.92, uPlush);
    // Apply parting valleys only to the upper wetted half (deep base stays insulated & dense)
    uOcc *= mix(1.0, wetClumpMask * partCrease, smoothstep(0.14, 0.56, hNorm) * s.clumpAmt);

    // 2. Sparser, slightly longer emergent guard hairs (~22-30 mm, pale-frosted tips)
    float dG; vec2 rndG;
    nearestFineStrand(stUV * 0.54 + vec2(19.3, 11.7), 0.85, dG, rndG);
    float gLen = mix(0.76, 1.06, rndG.x) * mix(1.0, cLenVar, s.clumpAmt);
    float gRad = mix(0.38, 0.06, clamp(hNorm / max(gLen, 0.05), 0.0, 1.0));
    float gOcc = (hNorm < gLen) ? smoothstep(gRad + 0.14, gRad - 0.08, dG) * step(0.32, rndG.y) : 0.0;
    gOcc *= mix(1.0, wetClumpMask, s.clumpAmt * 0.90);

    bool isGuard = (gOcc > uOcc * 0.62) && (hNorm > 0.36);
    float density = clamp(max(uOcc, gOcc) * smoothstep(1.03, 0.84, hNorm) * s.density, 0.0, 1.0);

    // Fibre tangent: dry underfur stands plumper (~42 deg); wet clumps sweep sleekly & converge
    vec3 clumpPullDir = (length(toCenter) > 1e-4) ? normalize(toCenter - n * dot(toCenter, n)) : vec3(0.0);
    float lift = mix(mix(0.68, 0.34, hNorm), mix(0.36, 0.10, hNorm), s.clumpAmt);
    vec3 baseTan = normalize(flow + n * lift + bitan * ((rndU.y - 0.5) * mix(0.36, 0.12, s.clumpAmt)));
    tangent = normalize(baseTan + clumpPullDir * (pullProfile * 0.42));

    // Roughness controlled by independent sheenAmt (dry plush vs wet water-film)
    float localWetFilm = s.sheenAmt * smoothstep(0.18, 0.68, hNorm);
    rough = mix(s.betaDry, s.betaWet, localWetFilm);
    compId = isGuard ? 1 : 0;

    // Colour & material variation
    float tone = isGuard ? rndG.y : rndU.y;
    if (s.colorMode == 1) {
        // Neutral comparable grayscale
        float v = mix(0.34, 0.52, tone) * mix(0.72, 1.04, hNorm);
        // Independent wet-film optical darkening (TIR inside water layer)
        v *= mix(1.0, 0.62, localWetFilm);
        albedo = vec3(v);
    } else if (s.colorMode == 2) {
        // Clump vs Sheen diagnostic: shows clump cores (amber), parting valleys (navy), guard tips (cyan)
        vec3 diag = mix(vec3(0.12, 0.22, 0.48), vec3(0.84, 0.58, 0.20), wetClumpMask * partCrease);
        if (isGuard) diag = mix(diag, vec3(0.25, 0.82, 0.86), 0.65);
        albedo = diag;
    } else {
        // Natural California/Northern sea otter: rich deep chocolate-espresso underfur,
        // slightly lighter warm grizzled-silver/taupe guard hair tips (dry), darkening sharply when wet
        vec3 underCol = mix(vec3(0.085, 0.056, 0.038), vec3(0.165, 0.115, 0.080), tone);
        vec3 guardCol = mix(vec3(0.14, 0.10, 0.072), vec3(0.34, 0.28, 0.22), smoothstep(0.55, 0.98, hNorm) * tone);
        vec3 col = isGuard ? guardCol : underCol;
        // Root-to-tip depth gradient (darker trapped-air base, softer pale-frosted dry surface)
        col *= mix(0.58, 1.06, hNorm);
        // Independent wet-film optical darkening (reduces diffuse bounce when coated in water)
        col *= mix(1.0, 0.48, localWetFilm);
        albedo = col;
    }

    return vec4(albedo, density);
}

// ------------------------------------------------------------------ Marschner + independent wet-film clearcoat
float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 fibrePigment(vec3 c, float beta) {
    float b2 = beta * beta;
    float k = 5.969 - 0.215 * beta + 2.532 * b2 - 10.73 * b2 * beta + 5.574 * b2 * b2;
    vec3 l = log(clamp(c, 1e-4, 0.999)) / k;
    return l * l;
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

    // Derive independent wet-film weight from roughness transition (rough -> betaWet)
    float wetFilm = clamp((0.28 - rough) / 0.185, 0.0, 1.0);

    float F = 0.045 + 0.955 * pow(clamp(1.0 - cd * chalf, 0.0, 1.0), 5.0);
    vec3 sigma = fibrePigment(albedo, max(rough, 0.14));
    float ct = sqrt(max(1.0 - (1.0 - cd * cd) / 2.4, 0.22));
    vec3 A1 = exp(-sigma * (0.85 + 0.35 * chalf * chalf) / ct);

    float tilt = 0.040;
    // Dry plush cuticle reflection (broad, velvety)
    vec3 R_dry = vec3(F * 0.22 * chalf * gaussLobe(th + 2.0 * tilt, max(rough, 0.20))) * norm;
    // Independent water-film clearcoat reflection (tight, sleek, high grazing Fresnel)
    float Fw = 0.035 + 0.965 * pow(clamp(1.0 - max(dot(N, V), 0.0), 0.0, 1.0), 3.6);
    vec3 R_wet = vec3((0.40 * F + 0.60 * Fw) * 0.92 * chalf * gaussLobe(th + tilt, 0.078)) * norm;
    vec3 R = mix(R_dry, R_wet, wetFilm);

    float nTT = exp(-8.0 * chalf * chalf) * 0.45 + pow(shalf, 16.0) * 0.65;
    vec3 TT = (1.0 - F) * (1.0 - F) * A1 * sqrt(A1) * 0.32 * nTT * gaussLobe(th - tilt, 0.65 * rough + 0.05) * norm;
    vec3 TRT = (1.0 - F) * (1.0 - F) * 0.12 * A1 * A1 * (0.4 + 0.6 * chalf) * gaussLobe(th - 3.0 * tilt, 2.0 * max(rough, 0.16)) * norm;

    // Velvety dry multiple scattering vs suppressed wet diffuse
    float nl = clamp((dot(N, L) + 0.42) / 1.42, 0.0, 1.0);
    float velvetRim = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 2.4) * (1.0 - wetFilm) * 0.32;
    vec3 diff = albedo * ((0.52 * nl + 0.48 * cI * nl) * 0.92 + velvetRim * nl);

    vec3 spec = clamp(R + TRT, 0.0, 2.25) * mix(0.42, 1.25, wetFilm);
    vec3 trans = clamp(TT, 0.0, 1.1) * scatter;

    return (diff + spec) * shadow + trans;
}

// ------------------------------------------------------------------ lighting rigs
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.55);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.55);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(2.15, 2.05, 1.92);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.24, 0.26, 0.30);
        amb = vec3(0.10);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.22, 0.48, -0.88));
        C1 = vec3(2.40, 2.30, 2.15);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.32, 0.34, 0.38);
        amb = vec3(0.11);
    } else {
        L1 = normalize(vec3(0.62, 0.74, 0.58));
        C1 = vec3(1.68, 1.60, 1.48);
        L2 = normalize(vec3(-0.72, 0.38, -0.58));
        C2 = vec3(0.58, 0.64, 0.74);
        amb = vec3(0.21, 0.22, 0.24);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.21, 0.21, 0.22), vec3(0.33, 0.34, 0.36), smoothstep(0.25, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.70 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.46 * exp(-r2 * 1.15);
            vec3 flr = vec3(0.245, 0.24, 0.23) * sh;
            return mix(sky, flr, exp(-tf * 0.14));
        }
    }
    return sky;
}

// ------------------------------------------------------------------ main volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    float bRad = 1.08 + s.furHeight * 1.2;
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
        if (d < 0.0018) { hitEnv = true; break; }
        t += max(d * 0.85, 0.004);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 19.0);
    float stepBase = clamp(s.furHeight / 24.0, 0.0024, 0.0068);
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
        if (dBase > s.furHeight * 1.16) {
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
            float selfDepth = (1.0 - hNorm) * s.density;
            float nDotL1 = dot(n, L1);
            float bodyVis1 = smoothstep(-0.22, 0.26, nDotL1);
            // Deeper shadowing inside parted wet valleys
            float valleyOcc = mix(1.0, 0.55 + 0.45 * smoothstep(0.18, 0.85, hNorm), s.clumpAmt);
            float sh1 = exp(-1.85 * selfDepth / max(0.32, nDotL1 + 0.36)) * bodyVis1 * valleyOcc;
            float sh2 = exp(-1.35 * selfDepth) * smoothstep(-0.30, 0.36, dot(n, L2)) * valleyOcc;
            float rimScatter = smoothstep(0.32, 0.96, hNorm) * (1.0 - 0.6 * selfDepth);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.45, compId) * C2
                     + alb * amb * mix(0.35, 1.0, hNorm) * valleyOcc;

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 1 ? vec3(0.25, 0.82, 0.86) : vec3(0.84, 0.55, 0.22);
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 72.0, hNorm, 0.2);

            float sigmaT = samp.a * 54.0 * (0.082 / max(s.furHeight, 0.02));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.16)
                     : (s.colorMode == 2) ? vec3(0.10, 0.16, 0.32)
                     : vec3(0.045, 0.032, 0.024);
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.28 + C2 * nl2 * 0.22 + amb * 0.35);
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
    FurSpec s = furSpecDefault();
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 ro = (length(uCamPos) > 1e-4) ? uCamPos : vec3(0.36, 0.44, 2.22);
    vec3 ta = uCamTarget;
    float fov = (uCamFov > 1.0) ? uCamFov : 34.0;

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

    vec3 col = furRender(ro, rd, s);
    if (uDebugMode == 0) {
        col = acesToneMap(col);
        col = pow(col, vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
