#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-05-lion-mane
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 05 · lionMane — African lion (Panthera leo) neck & shoulder mane
// =============================================================================
// Anatomical grounding:
//   - Species / region: Adult male African lion (Panthera leo), dorsal neck
//     crest and lateral shoulder collar.
//   - Primary sources:
//     * West & Packer (2002), "Sexual Selection, Temperature, and the Lion's
//       Mane", Science 297(5585):1339-1343.
//       https://doi.org/10.1126/science.1073257
//       (mane length, regional darkness/melanism variation across shoulder and
//       chest vs crown, and open ventilated lock structure).
//   - Rendering references:
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//     * Kajiya & Kay (1989), SIGGRAPH https://doi.org/10.1145/74333.74361
//
// Artistic approximations (flagged explicitly):
//   - Underlying anatomy is an idealized asymmetric neck-and-shoulder collar
//     arch rather than a full head/torso mesh, allowing 360-degree inspection of
//     lock attachment, directional weight, and open perimeter.
//   - Coarse lock tufts are modeled as curved 3D Voronoi strand bundles with
//     gravity sag and per-lock S-wave curl, rather than individually simulated
//     strands.
//
// Geometry & coverage method:
//   - Ray-stepped volumetric curved-tuft lock field over an asymmetric neck
//     collar SDF (`furBaseSDF`). Unlike dense closed shells (zebra, rex, otter),
//     the mane uses large, separated, gravity-weighted lock bundles whose
//     centerlines curve outward from the collar and droop downward/backward with
//     asymmetric parting and S-wave curl. Each lock tapers to a frayed, curved
//     tuft tip, producing a deeply broken, open silhouette perimeter with clear
//     inter-lock air gaps and readable root attachment.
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
//   uLightMode  0=Hero studio, 1=Neutral comparable, 2=Grazing, 3=Backlight
//   uColorMode  0=Natural tawny-to-dark mane, 1=Neutral grayscale, 2=Lock/Undercoat ID
//   uDensity    [0.35, 2.0] default 1.0 (lock fullness & strand packing)
//   uLength     [0.35, 2.0] default 1.0 (lock length & gravitational drape)
//   uModeParam  [0.0, 1.0]  melanism level (0=golden-chestnut, 1=dark melanistic mane)
//   uSeed       stable disorder seed
//   uDebugMode  0=Beauty, 1=Tangent, 2=Lock ID, 3=Step budget
//   uBgColor    negative = default studio backdrop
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
    float maxLen;         // outer lock reach (world)
    float gravitySag;     // downward curvature weight
    float lockScale;      // macro lock bundle frequency
    float strandFreq;     // intra-lock fibre frequency
    float density;
    float beta;
    float melanism;
    float seed;
    int   colorMode;
    int   lightMode;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.maxLen     = 0.25 * lenMul;
    s.gravitySag = 0.18 * lenMul;
    s.lockScale  = 4.6;
    s.strandFreq = 42.0 * sqrt(denMul);
    s.density    = denMul;
    s.beta       = 0.19;
    s.melanism   = clamp(uModeParam, 0.0, 1.0);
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
        p = p * 2.03 + vec3(2.3, 4.1, 1.7);
        a *= 0.5;
    }
    return s;
}

// Fast 3D Voronoi for seam-free lock bundles around the neck collar
void voronoiLocks3D(vec3 x, float jitter, out float f1, out float f2, out vec3 cellRnd, out vec3 toCenter) {
    vec3 n = floor(x), f = x - n;
    float d1 = 8.0, d2 = 8.0;
    vec3 bestR = vec3(0.5);
    vec3 bestV = vec3(0.0);
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 r = hash33(n + g);
                vec3 v = g + 0.5 + jitter * (r - 0.5) - f;
                float d = dot(v, v);
                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                    bestR = r;
                    bestV = v;
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }
    f1 = sqrt(d1);
    f2 = sqrt(d2);
    cellRnd = bestR;
    toCenter = bestV;
}

// ------------------------------------------------------------------ anatomical base form
// Asymmetric lion neck/shoulder collar: slightly broader ventrally, arched crest
// dorsally, tilted slightly so root attachment and downward drape read cleanly.
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 q = p - vec3(0.0, 0.08, 0.0);
    // Subtle organic asymmetry so the collar is not a sterile geometric sphere
    q.x += 0.025 * sin(q.y * 2.8 + 0.4);
    q.z += 0.020 * cos(q.x * 2.4 - 0.3);
    // Asymmetric neck-and-shoulder collar arch (narrower at dorsal crown, broader at shoulders)
    vec3 r = vec3(0.32, 0.30, 0.27);
    r.x *= mix(1.16, 0.84, smoothstep(-0.24, 0.26, q.y));
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

float furOuterBound(vec3 p, FurSpec s) {
    // Generous envelope accounting for downward gravity drape on lower locks
    float extraDown = smoothstep(0.18, -0.45, p.y) * s.gravitySag * 0.45;
    return furBaseSDF(p, s) - (s.maxLen * 1.12 + extraDown);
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
// Locks radiate out from the dorsal neck crest, part smoothly & asymmetrically
// off-center (no hard seam!), sweep laterally over the shoulders, and hang with gravity.
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    float partLine = 0.055 + 0.045 * sin(p.y * 3.2 + p.z * 2.1 + s.seed);
    float side = smoothstep(-0.22, 0.22, p.x - partLine) * 2.0 - 1.0;
    float sway = 0.22 * sin(p.y * 3.4 + p.z * 2.6 + s.seed * 1.3);
    vec3 sweep = vec3(side * (0.48 + 0.16 * sway), -0.86, -0.26 + 0.18 * sin(p.x * 3.1));
    vec3 tang = sweep - n * min(dot(sweep, n), 0.12);
    float l = length(tang);
    return l > 1e-4 ? tang / l : vec3(0.0, -1.0, 0.0);
}

// ------------------------------------------------------------------ procedural fur sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 flow = furFlowDir(p, n, s);
    vec3 sideDir = cross(flow, n);
    float sl = length(sideDir);
    sideDir = sl > 1e-4 ? sideDir / sl : normalize(cross(flow, vec3(1.0, 0.0, 0.0)));

    // Back-trace along curved, gravity-weighted lock trajectory to skin attachment root
    vec3 grav = vec3(0.0, -1.0, 0.0);
    float sag = pow(hNorm, 1.55) * s.gravitySag;
    vec3 pRoot = p - n * (h * 0.92) - flow * (h * 0.58) - grav * (sag * 0.72);

    // Project root strictly onto the 2D collar manifold (unit sphere around collar center)
    // so 3D Voronoi cells never jump radially mid-air (eliminates any floating/detached tips).
    vec3 collarCenter = vec3(0.0, 0.08, 0.0);
    vec3 uRoot = normalize(pRoot - collarCenter);

    // S-wave curl tangent to the unit sphere along the lock length (organic wavy locks)
    vec3 wavePhase = uRoot * 4.2 + vec3(s.seed * 3.1, 1.7, 2.9);
    float curlFreq = 4.2;
    float phA = hNorm * curlFreq + vnoise3(wavePhase) * TAU;
    float phB = hNorm * (curlFreq * 0.82) + vnoise3(wavePhase + 7.3) * TAU;
    vec3 curlTan = (sideDir * sin(phA) + cross(uRoot, sideDir) * cos(phB)) * (0.09 * hNorm * hNorm);
    vec3 uCurled = normalize(uRoot + curlTan);

    // Primary macro locks: seam-free 3D Voronoi evaluated strictly on S^2
    vec3 lockCoord = uCurled * s.lockScale + vec3(s.seed * 1.3, 0.0, s.seed * 0.7);
    float f1, f2;
    vec3 lockRnd, toCenter;
    voronoiLocks3D(lockCoord, 0.88, f1, f2, lockRnd, toCenter);

    // Asymmetric regional lock length (longer on lower shoulders & mane ruff, shorter on crown)
    float regionLen = mix(1.08, 0.72, smoothstep(-0.45, 0.65, uRoot.y));
    float asym = 1.0 + 0.16 * sin(uRoot.x * 3.8 - uRoot.z * 2.6 + s.seed);
    float lockLen = clamp((0.48 + 0.56 * lockRnd.x) * regionLen * asym, 0.28, 1.06);

    float u = clamp(hNorm / max(lockLen, 0.08), 0.0, 1.0);
    // Crisp tapering lock cross-section: open air gaps between locks from u > 0.25
    float lockRad = mix(0.46, 0.04, pow(u, 0.80));
    float ribbonWarp = 1.0 + 0.22 * sin(lockRnd.y * TAU + u * 3.6);
    float lockDist = f1 * ribbonWarp;
    float lockMask = (hNorm < lockLen) ? smoothstep(lockRad + 0.05, lockRad - 0.06, lockDist) : 0.0;

    // Secondary finer stray curved tufts anchored on S^2 for broken, open perimeter
    vec3 subCoord = normalize(uRoot + curlTan * 1.4) * (s.lockScale * 1.75) + vec3(5.3, 2.7, 9.1);
    float sf1, sf2;
    vec3 subRnd, subToC;
    voronoiLocks3D(subCoord, 0.90, sf1, sf2, subRnd, subToC);
    float subLen = clamp((0.52 + 0.52 * subRnd.x) * regionLen, 0.28, 1.04);
    float us = clamp(hNorm / max(subLen, 0.08), 0.0, 1.0);
    float subRad = mix(0.32, 0.03, pow(us, 0.75));
    float subMask = (hNorm < subLen && subRnd.z > 0.40)
                  ? smoothstep(subRad + 0.04, subRad - 0.05, sf1) : 0.0;

    // Crisp intra-lock fibre striations evaluated on S^2 (continuous from root to tip)
    vec3 strandCoord = uCurled * s.strandFreq;
    float str1 = vnoise3(strandCoord);
    float str2 = vnoise3(strandCoord * 2.15 + 11.3);
    float strandTex = mix(str1, str2, 0.45);

    // Fibrous separation inside each lock + frayed wispy tips as u -> 1
    float fibreCarve = smoothstep(0.12 + 0.36 * u, 0.60 + 0.24 * u, strandTex);
    float mainDens = lockMask * mix(0.48, 1.0, fibreCarve) * smoothstep(1.0, 0.80, u);
    float subDens  = subMask  * smoothstep(0.22 + 0.34 * us, 0.70 + 0.20 * us, strandTex) * smoothstep(1.0, 0.78, us);

    // Shorter dense basal collar anchoring roots cleanly to the neck skin
    float underLen = 0.26 + 0.08 * lockRnd.z;
    float underMask = smoothstep(underLen, 0.02, hNorm) * mix(0.68, 1.0, str1);

    float rawDens = max(max(mainDens, subDens * 0.90), underMask * 0.88);
    float density = clamp(rawDens * s.density, 0.0, 1.0);
    density *= smoothstep(1.04, 0.88, hNorm);

    // Curved lock tangent with S-wave derivative
    float dCurlA = cos(phA) * 0.26 * hNorm;
    vec3 activeRnd = (subDens > mainDens) ? subRnd : lockRnd;
    vec3 lockT = normalize(mix(n * 0.75 + flow * 0.65, flow * 0.68 + grav * 0.74, smoothstep(0.0, 0.72, hNorm))
                           + sideDir * dCurlA + (activeRnd - 0.5) * 0.16);
    tangent = lockT;

    bool isUnder = (underMask * 0.85 > max(mainDens, subDens * 0.92));
    compId = isUnder ? 0 : 1;
    float activeU = (subDens > mainDens) ? us : u;

    // Colour & material variation
    if (s.colorMode == 1) {
        float lockTone = mix(0.28, 0.60, activeRnd.y);
        float v = lockTone * mix(0.55, 1.12, activeU) * mix(0.76, 1.18, strandTex);
        albedo = vec3(v);
        rough = s.beta;
    } else if (s.colorMode == 2) {
        albedo = isUnder ? vec3(0.28, 0.34, 0.42)
                         : mix(vec3(0.78, 0.46, 0.16), vec3(0.22, 0.56, 0.74), activeRnd.y);
        rough = 0.24;
    } else {
        // Natural African lion mane (West & Packer 2002):
        // Golden-tawny crown & roots, chestnut mid-locks, dark umber lower shoulder & tips
        float darkZone = smoothstep(0.26, -0.32, pRoot.y) * 0.62
                       + smoothstep(0.18, 0.88, activeU) * 0.36
                       + (activeRnd.z - 0.5) * 0.30;
        darkZone = clamp(darkZone + s.melanism * 0.48, 0.0, 1.0);

        vec3 tawny    = vec3(0.60, 0.38, 0.14);
        vec3 chestnut = vec3(0.24, 0.115, 0.050);
        vec3 umber    = vec3(0.048, 0.032, 0.022);

        vec3 lockCol = mix(tawny, chestnut, smoothstep(0.14, 0.62, darkZone));
        lockCol = mix(lockCol, umber, smoothstep(0.54, 0.96, darkZone));

        // Crisp strand-to-strand luminance contrast
        lockCol *= mix(0.68, 1.24, strandTex);
        // Root cavity depth
        lockCol *= mix(0.50, 1.06, smoothstep(0.0, 0.42, hNorm));
        albedo = lockCol;
        rough = mix(s.beta * 1.15, s.beta * 0.85, activeU);
    }

    return vec4(albedo, density);
}

// ------------------------------------------------------------------ fibre shading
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

    float F = 0.045 + 0.955 * pow(clamp(1.0 - cd * chalf, 0.0, 1.0), 5.0);
    vec3 sigma = fibrePigment(albedo, rough);
    float ct = sqrt(max(1.0 - (1.0 - cd * cd) / 2.4, 0.22));
    vec3 A1 = exp(-sigma * (0.85 + 0.35 * chalf * chalf) / ct);

    float tilt = 0.042;
    // Coarse lion hair has a warm broad sheen, not a slick mirror highlight
    vec3 R = vec3(F * 0.22 * chalf * gaussLobe(th + 2.0 * tilt, rough * 1.15)) * norm;
    float nTT = exp(-7.5 * chalf * chalf) * 0.45 + pow(shalf, 14.0) * 0.75;
    vec3 TT = (1.0 - F) * (1.0 - F) * A1 * sqrt(A1) * 0.48 * nTT * gaussLobe(th - tilt, 0.7 * rough + 0.05) * norm;
    vec3 TRT = (1.0 - F) * (1.0 - F) * 0.16 * A1 * A1 * (0.4 + 0.6 * chalf) * gaussLobe(th - 3.0 * tilt, 2.0 * rough) * norm;

    float nl = clamp((dot(N, L) + 0.38) / 1.38, 0.0, 1.0);
    vec3 diff = albedo * (0.52 * nl + 0.48 * cI * nl) * 0.92;
    vec3 spec = clamp(R + TRT, 0.0, 1.25) * 0.42;
    vec3 trans = clamp(TT, 0.0, 1.45) * scatter;

    return diff * shadow + spec * shadow + trans;
}

// ------------------------------------------------------------------ lighting & backdrop
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.55);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.55);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(2.10, 2.00, 1.88);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.24, 0.26, 0.30);
        amb = vec3(0.11);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.22, 0.45, -0.88));
        C1 = vec3(2.45, 2.28, 2.05);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.32, 0.34, 0.38);
        amb = vec3(0.11);
    } else {
        L1 = normalize(vec3(0.60, 0.74, 0.56));
        C1 = vec3(1.70, 1.60, 1.44);
        L2 = normalize(vec3(-0.74, 0.36, -0.56));
        C2 = vec3(0.56, 0.62, 0.74);
        amb = vec3(0.20, 0.20, 0.22);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.20, 0.20, 0.21), vec3(0.32, 0.33, 0.35), smoothstep(0.25, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.98 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.50 * exp(-r2 * 0.95);
            vec3 flr = vec3(0.24, 0.235, 0.225) * sh;
            return mix(sky, flr, exp(-tf * 0.14));
        }
    }
    return sky;
}

// ------------------------------------------------------------------ volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd);

    float bRad = 0.55 + s.maxLen + s.gravitySag * 0.65;
    float b = dot(ro, rd);
    float c = dot(ro, ro) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return bg;
    float tNear = max(0.0, -b - sqrt(disc));
    float tFar  = -b + sqrt(disc);
    if (tFar <= 0.0) return bg;

    // March to outer lock envelope
    float t = tNear;
    bool hitEnv = false;
    for (int i = 0; i < 48; i++) {
        float d = furOuterBound(ro + rd * t, s);
        if (d < 0.003) { hitEnv = true; break; }
        t += max(d * 0.85, 0.005);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 17.0);
    float stepBase = clamp(s.maxLen / 34.0, 0.006, 0.016);
    t += jitter * stepBase;
    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 92; i++) {
        volSteps = i;
        if (trans < 0.015 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);

        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }
        float localEnv = s.maxLen * (1.12 + smoothstep(0.25, -0.55, p.y) * 0.35);
        if (dBase > localEnv) {
            t += max((dBase - localEnv) * 0.72, stepBase * 1.4);
            continue;
        }

        float hNorm = clamp(dBase / max(localEnv, 1e-4), 0.0, 1.0);
        vec3 n = baseNormal(p, s);

        vec3 T, alb;
        float rough;
        int compId;
        vec4 samp = furSample(p, n, dBase, hNorm, s, T, alb, rough, compId);

        if (samp.a > 0.008) {
            // Directional lock self-shadowing (one cheap offset tap toward key light)
            vec3 pSh = p + L1 * (s.maxLen * 0.22);
            float dSh = furBaseSDF(pSh, s);
            float shOcc = 0.0;
            if (dSh > 0.0 && dSh < localEnv) {
                vec3 dummyT, dummyAlb; float dummyR; int dummyId;
                vec4 shSamp = furSample(pSh, n, dSh, clamp(dSh / localEnv, 0.0, 1.0), s, dummyT, dummyAlb, dummyR, dummyId);
                shOcc = shSamp.a;
            }
            float selfDepth = (1.0 - hNorm) * s.density;
            float nDotL1 = dot(n, L1);
            float bodyVis1 = smoothstep(-0.28, 0.28, nDotL1);
            float sh1 = exp(-1.55 * selfDepth - 1.45 * shOcc) * bodyVis1;
            float sh2 = exp(-1.15 * selfDepth) * smoothstep(-0.32, 0.35, dot(n, L2));

            // Warm backlit glow through thin outer lock tips
            float rimScatter = smoothstep(0.25, 0.92, hNorm) * (1.0 - 0.55 * shOcc);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.45, compId) * C2
                     + alb * amb * mix(0.32, 1.0, hNorm);

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 1 ? vec3(0.85, 0.52, 0.20) : vec3(0.25, 0.45, 0.72);
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 92.0, hNorm, 0.2);

            float sigmaT = samp.a * 48.0 * (0.25 / max(s.maxLen, 0.08));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.18)
                     : vec3(0.14, 0.09, 0.05);
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.28 + C2 * nl2 * 0.25 + amb * 0.38);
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
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);

    vec3 ro = uCamPos;
    vec3 fwd = normalize(uCamTarget - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    float f = 1.0 / tan(radians(clamp(uCamFov, 15.0, 75.0)) * 0.5);
    vec3 rd = normalize(fwd * f + right * uv.x + up * uv.y);

    vec3 col = furRender(ro, rd, s);
    if (uDebugMode == 0) {
        col = acesToneMap(col);
        col = pow(col, vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
