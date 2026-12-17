#version 300 es
precision highp float;
precision highp int;

// ============================================================================
// 03_marbled_beef_muscle_and_fat.glsl
// Prime Wagyu Ribeye / Striploin Cut — Muscle Fascicles, Branching Intramuscular
// Marbling, Outer Fat Cap, Wet Myoglobin Sheen & Deep Red-Amber Subsurface
// Scattering on a Studio Bench.
//
// Uniforms:
//   uResolution : viewport dimensions in pixels
//   uTime       : elapsed time in seconds
//   uOpen       : 0.0 (USDA Choice) .. 1.0 (A5 Wagyu BMS 12 marbling grade)
//   uLightMode  : 0 = Hero studio, 1 = Neutral grayscale, 2 = Grazing raking,
//                 3 = Backlit / rim
//   uCamMode    : 0 = Hero 3/4 framing, 1 = ~2.5x Macro close-up on fibres & fat
// ============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform float uOpen;
uniform int   uLightMode;
uniform int   uCamMode;

out vec4 fragColor;

const float PI = 3.14159265359;

// ----------------------------------------------------------------------------
// Safe math helpers
// ----------------------------------------------------------------------------
float safeSqrt(float x) { return sqrt(max(x, 0.0)); }
float safePow(float x, float y) { return pow(max(x, 1e-6), y); }
vec3  safePow3(vec3 x, vec3 y) { return pow(max(x, vec3(1e-6)), y); }
vec3  safeNorm(vec3 v) {
    float l2 = dot(v, v);
    return (l2 > 1e-12) ? v * inversesqrt(l2) : vec3(0.0, 1.0, 0.0);
}
vec2  safeNorm2(vec2 v) {
    float l2 = dot(v, v);
    return (l2 > 1e-12) ? v * inversesqrt(l2) : vec2(1.0, 0.0);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// ----------------------------------------------------------------------------
// Deterministic procedural hashes & noise (zero external assets)
// ----------------------------------------------------------------------------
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
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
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

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * vnoise3(p);
        p = p * 2.05 + vec3(13.7, 29.3, 47.1);
        a *= 0.5;
    }
    return v;
}

// Voronoi edge distance (returns vec2(edgeDist, cellId)) for branching marbling
// and perimysium fascicle septa
vec2 voronoiEdge(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);

    vec2 mg = vec2(0.0);
    vec2 mr = vec2(0.0);
    float md = 8.0;
    float id = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                id = o.x;
            }
        }
    }

    md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            vec2 diff = r - mr;
            if (dot(diff, diff) > 1e-5) {
                float d = dot(0.5 * (mr + r), safeNorm2(diff));
                md = min(md, d);
            }
        }
    }
    return vec2(md, id);
}

// ----------------------------------------------------------------------------
// Anatomical Steak Contour & Muscle Flow Coordinates
// ----------------------------------------------------------------------------
float sdEllipseApprox(vec2 p, vec2 ab) {
    vec2 q = p / max(ab, vec2(1e-4));
    float k0 = length(q);
    float k1 = length(q / max(ab, vec2(1e-4)));
    return (k0 < 1e-5) ? -min(ab.x, ab.y) : k0 * (k0 - 1.0) / max(k1, 1e-5);
}

// 2D anatomical ribeye/striploin silhouette in XZ plane
// - Main longissimus dorsi eye centered around (-0.08, 0.06)
// - Spinalis dorsi cap curving along the back-left (-0.18, -0.30)
// - Gently tapered tail extending toward (+0.52, 0.04)
float steakContour2D(vec2 xz) {
    // Organic butcher-cut contour warp
    float w1 = sin(xz.x * 3.1 + 0.4) * 0.035 + cos(xz.y * 4.2 - 0.5) * 0.024;
    float w2 = (vnoise2(xz * 3.4 + vec2(4.2, 1.7)) - 0.5) * 0.045;
    vec2 p = xz + vec2(w2 * 0.65, w1);

    // Lobe 1: Main longissimus dorsi eye
    vec2 p1 = rot2(-0.12) * (p - vec2(-0.08, 0.07));
    float dEye = sdEllipseApprox(p1, vec2(0.58, 0.37));

    // Lobe 2: Upper spinalis dorsi cap (curved ribeye cap)
    vec2 p2 = rot2(0.24) * (p - vec2(-0.18, -0.24));
    float dCap = sdEllipseApprox(p2, vec2(0.52, 0.22));

    // Lobe 3: Tapered striploin tail on +X
    vec2 p3 = rot2(0.18) * (p - vec2(0.46, 0.05));
    float dTail = sdEllipseApprox(p3, vec2(0.32, 0.23));

    float d = smin(dEye, dCap, 0.14);
    d = smin(d, dTail, 0.16);
    return d;
}

// Signed distance to the intermuscular seam dividing longissimus eye & spinalis cap
float intermuscularSeamDist(vec2 xz) {
    // Curved arc sweeping from (-0.65, -0.06) through (-0.10, -0.14) to (+0.38, -0.22)
    float arcY = -0.12 - 0.16 * (xz.x + 0.15) * (xz.x + 0.15)
                 + 0.04 * sin(xz.x * 5.2 + 0.7)
                 + (vnoise2(xz * 4.5 + vec2(2.1, 8.3)) - 0.5) * 0.045;
    return xz.y - arcY; // negative = spinalis cap, positive = longissimus eye
}

// Local 2D muscle-fibre coordinates aligned to anatomical grain
// Returns vec2(alongFibre, acrossFibre)
vec2 muscleFibreCoords(vec3 p, float seamSigned) {
    // Slight 3D slant so fibres also show realistic cross-cut angle on the vertical sides
    vec2 q = p.xz + vec2(p.y * 0.38, -p.y * 0.22);

    // Gentle anatomical curvature of fascicle bundles
    float swirl = 0.22 * sin(q.x * 2.4 + q.y * 1.9);
    float regionMix = smoothstep(-0.04, 0.04, seamSigned);

    // Longissimus eye: bundles sweep diagonally (~24 deg)
    vec2 eyeUV = rot2(0.42 + swirl * 0.45) * q;
    // Spinalis cap: bundles curve along the cap arc (~-28 deg)
    vec2 capUV = rot2(-0.48 - swirl * 0.55) * q;

    vec2 uv = mix(capUV, eyeUV, regionMix);
    // Slight organic waviness along the bundles
    uv.y += 0.032 * sin(uv.x * 9.5 + vnoise2(q * 6.0) * 2.2);
    return uv;
}

// ----------------------------------------------------------------------------
// Fast Distance-Only SDF: map(p)
// Studio bench is at y = 0.0; steak rests grounded on y = 0.0.
// ----------------------------------------------------------------------------
float mapSteak(vec3 p) {
    float d2 = steakContour2D(p.xz);

    // Thick-cut height profile (~0.45 thick in center, gentle organic butcher crown)
    float crown = 0.024 * exp(-dot(p.xz - vec2(-0.05, 0.02), p.xz - vec2(-0.05, 0.02)) * 2.8);
    float wave = (vnoise2(p.xz * 2.8 + vec2(9.1, 3.4)) - 0.5) * 0.018;
    float capArc = smoothstep(0.12, -0.22, p.z - 0.22 * p.x);
    float capPlump = 0.012 * smoothstep(-0.20, 0.0, d2) * capArc;
    float topY = 0.435 + crown + wave + capPlump;

    // Extrude smoothly from y = 0.0 to y = topY with soft butcher-cut bevels
    float halfH = 0.5 * topY;
    float dy = abs(p.y - halfH) - halfH;

    // Slightly rounder top bevel, firmer grounded bottom contact
    float bevel = mix(0.024, 0.040, smoothstep(0.08, 0.36, p.y));
    vec2 w = vec2(d2 + bevel, dy + bevel);
    float dBase = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - bevel;

    // 3D Micro-Relief (smoothly faded to 0 at dBase = 0.045 so SDF is C1 continuous for shadows)
    if (dBase < 0.045) {
        float reliefFade = smoothstep(0.045, 0.012, dBase);
        float seam = intermuscularSeamDist(p.xz);
        float topMask = smoothstep(0.18, 0.38, p.y);

        // Intermuscular fat kernel / seam soft indentation
        float seamCrease = exp(-(seam * seam) / 0.0022) * smoothstep(0.02, -0.10, d2);
        dBase += 0.0060 * seamCrease * topMask * reliefFade;

        // Directional 3D muscle-fibre fascicle bundles (real micro-grooved grain)
        vec2 fuv = muscleFibreCoords(p, seam);
        float fatCapRegion = smoothstep(-0.14, -0.02, d2) * capArc;

        // Coarse fascicle bundle pillows + fine micro-grooves
        float bundleWave = sin(fuv.y * 58.0 + 1.8 * vnoise2(fuv * vec2(5.0, 22.0)));
        float fineGroove = sin(fuv.y * 165.0 + 3.0 * vnoise2(fuv * vec2(12.0, 40.0)));
        float muscleRelief = (0.0024 * bundleWave + 0.0010 * fineGroove) * (1.0 - 0.75 * fatCapRegion);

        // Soft lobular dimpling on outer fat cap
        float fatDimple = (vnoise3(p * 18.0) - 0.5) * 0.0032 * fatCapRegion;

        // Slight proud marbling ridge micro-relief
        float veinWarp = vnoise2(fuv * vec2(4.5, 9.0));
        float veinBump = abs(sin(fuv.y * 28.0 + veinWarp * 4.5));
        float veinRelief = 0.0013 * smoothstep(0.82, 0.98, veinBump) * (0.35 + 0.65 * clamp(uOpen, 0.0, 1.0));

        // Attenuate displacement near bottom contact so steak rests cleanly at y = 0
        float contactGuard = smoothstep(0.015, 0.09, p.y);
        dBase -= (muscleRelief + fatDimple + veinRelief) * contactGuard * (0.45 + 0.55 * topMask) * reliefFade;
    }

    // Clamp bottom so it never pokes below the studio bench y = 0.0
    dBase = max(dBase, -p.y);
    return dBase;
}

float map(vec3 p) {
    float dBench = p.y;
    float dSteak = mapSteak(p);
    return min(dBench, dSteak);
}

// Normal with exact unit-sign tetrahedron weights (no normal bias bug)
vec3 calcNormalSteak(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.0011;
    return safeNorm(
        k.xyy * mapSteak(p + k.xyy * e) +
        k.yyx * mapSteak(p + k.yyx * e) +
        k.yxy * mapSteak(p + k.yxy * e) +
        k.xxx * mapSteak(p + k.xxx * e)
    );
}

// ----------------------------------------------------------------------------
// Raymarching, Soft Contact Shadows & Ambient Occlusion
// ----------------------------------------------------------------------------
// Returns vec2(t, matId): matId = 0 sky, 1 bench, 2 steak
vec2 raymarch(vec3 ro, vec3 rd) {
    float t = 0.0;
    float tMax = 14.0;
    float hitMat = 0.0;

    // Analytic bench hit distance for clean distant floor fallback
    float tBench = (rd.y < -1e-4) ? (-ro.y / rd.y) : tMax;

    for (int i = 0; i < 112; i++) {
        vec3 p = ro + rd * t;
        float dS = mapSteak(p);
        float dB = p.y;
        float d = min(dS, dB);

        if (d < 0.00055 * (1.0 + 0.15 * t)) {
            hitMat = (dS <= dB + 0.0008) ? 2.0 : 1.0;
            return vec2(t, hitMat);
        }
        t += d * 0.88;
        if (t > tMax || t > tBench + 0.02) break;
    }

    if (tBench > 0.0 && tBench < tMax) {
        return vec2(tBench, 1.0);
    }
    return vec2(tMax, 0.0);
}

// Smooth soft shadow with no stepped rings or floating slivers
float calcSoftShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float res = 1.0;
    float t = mint;
    float ph = 1e10;
    for (int i = 0; i < 48; i++) {
        float h = mapSteak(ro + rd * t);
        if (h < 0.0005) return 0.0;
        float y = (h * h) / max(2.0 * ph, 1e-6);
        float d = safeSqrt(h * h - y * y);
        res = min(res, k * d / max(0.002, t - y));
        ph = h;
        t += clamp(h, 0.010, 0.24);
        if (t > maxt) break;
    }
    return smoothstep(0.0, 1.0, clamp(res, 0.0, 1.0));
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.015 + 0.042 * float(i);
        float d = map(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.12, 1.0);
}

// ----------------------------------------------------------------------------
// Tissue Anatomy Evaluation: Muscle Fibres, Fat Cap, Seam & Branching Marbling
// ----------------------------------------------------------------------------
struct TissueSample {
    float fatMask;        // 0 = pure crimson muscle, 1 = pure ivory adipose
    float fatCapMask;     // outer creamy fat cap & intermuscular kernel
    float marblingVein;   // delicate intramuscular branching veins
    float fibreRidge;     // 0..1 directional muscle-fibre striation height
    float fascicleId;     // per-bundle variation
    float septumCrevice;  // micro-groove depth between fascicles
    float wetness;        // local moisture film intensity
    vec3  fibreTangent;   // 3D world-space direction along muscle fibres
};

TissueSample evalTissue(vec3 p, vec3 n) {
    TissueSample ts;
    float grade = clamp(uOpen, 0.0, 1.0); // 0=Choice, 0.5=Prime, 1.0=A5 Wagyu

    float d2 = steakContour2D(p.xz);
    float seam = intermuscularSeamDist(p.xz);

    // 1. Outer Creamy Fat Cap — restricted to dorsal back & back-right rim only
    //    so front and left-front side walls expose rich deep crimson raw muscle
    float capNoise = (fbm2(p.xz * 4.8 + vec2(3.1, 7.4)) - 0.5) * 0.055;
    float capArc = smoothstep(0.08, -0.24, p.z - 0.24 * p.x);
    float capThickness = mix(0.0, 0.165, capArc) * mix(0.85, 1.12, grade);
    float outerCap = smoothstep(-capThickness - 0.022, -capThickness + 0.020, d2 + capNoise)
                   * smoothstep(0.06, 0.36, capArc);

    // 2. Intermuscular Ribeye Fat Seam & Kernel (between longissimus & spinalis)
    vec2 kernelPos = p.xz - vec2(0.04, -0.14);
    float kernelDist = length(kernelPos * vec2(1.15, 1.85)) + capNoise * 0.65;
    float fatKernel = smoothstep(0.115 + 0.035 * grade, 0.035, kernelDist);

    float seamWidth = mix(0.016, 0.032, grade) + 0.012 * vnoise2(p.xz * 7.0);
    float seamMask = smoothstep(seamWidth + 0.018, seamWidth * 0.25, abs(seam))
                   * smoothstep(0.38, 0.08, p.x);

    float macroFat = clamp(max(outerCap, max(fatKernel, seamMask * 0.92)), 0.0, 1.0);

    // 3. Muscle Fibre Fascicle Bundles (anisotropic directional grain)
    vec2 fuv = muscleFibreCoords(p, seam);
    float regionMix = smoothstep(-0.04, 0.04, seam);
    float flowAngle = mix(-0.48, 0.42, regionMix);
    ts.fibreTangent = safeNorm(vec3(cos(flowAngle), 0.18, sin(flowAngle)));

    // Domain warp for organic biological bundling
    vec2 warp = vec2(
        fbm2(fuv * 3.8 + vec2(1.3, 5.7)) - 0.5,
        fbm2(fuv * 3.8 + vec2(8.9, 2.4)) - 0.5
    );
    vec2 wuv = fuv + warp * 0.16;

    // Fascicle Voronoi cells stretched along the fibre axis
    vec2 fascicleCell = voronoiEdge(wuv * vec2(3.6, 13.5));
    float perimysiumEdge = fascicleCell.x;
    ts.fascicleId = fascicleCell.y;

    // Fine internal muscle-fibre micro-striations
    float striation1 = 0.5 + 0.5 * sin(wuv.y * 150.0 + 3.2 * vnoise2(wuv * vec2(10.0, 35.0)));
    float striation2 = 0.5 + 0.5 * sin(wuv.y * 290.0 + 2.4 * vnoise2(wuv * vec2(18.0, 62.0)));
    float bundleCross = smoothstep(0.0, 0.18, perimysiumEdge);
    ts.fibreRidge = mix(0.25, 1.0, bundleCross) * (0.62 * striation1 + 0.38 * striation2);
    ts.septumCrevice = 1.0 - smoothstep(0.0, 0.14, perimysiumEdge);

    // 4. Branching Intramuscular Adipose Marbling (Choice -> A5 Wagyu)
    // Scale 1: Primary branching veins along major fascicle boundaries
    vec2 vPrimary = voronoiEdge(wuv * vec2(2.6, 5.2) + warp * 0.45);
    float w1 = mix(0.024, 0.088, grade);
    float vein1 = 1.0 - smoothstep(w1 * 0.25, w1, vPrimary.x);
    // Modulate thickness organically so veins taper & branch naturally
    float branchMod1 = smoothstep(0.28 - 0.18 * grade, 0.72 - 0.15 * grade,
                                  fbm2(wuv * 4.2 + vec2(5.1, 1.9)));
    vein1 *= mix(0.35, 1.0, branchMod1);

    // Scale 2: Secondary spiderweb marbling between medium bundles
    vec2 vSecondary = voronoiEdge(wuv * vec2(5.8, 11.8) + warp * 0.72 + vec2(3.7, 9.1));
    float w2 = mix(0.010, 0.085, safePow(grade, 0.85));
    float vein2 = (1.0 - smoothstep(w2 * 0.2, w2, vSecondary.x))
                * smoothstep(0.05, 0.45, grade);
    float branchMod2 = smoothstep(0.36 - 0.24 * grade, 0.78 - 0.22 * grade,
                                  fbm2(wuv * 8.5 + vec2(11.3, 4.7)));
    vein2 *= mix(0.2, 1.0, branchMod2);

    // Scale 3: Delicate A5 Wagyu "sashi" lacy frost micro-veins
    vec2 vSashi = voronoiEdge(wuv * vec2(12.5, 22.0) + warp * 1.05 + vec2(17.2, 6.4));
    float w3 = mix(0.004, 0.082, smoothstep(0.28, 1.0, grade));
    float vein3 = (1.0 - smoothstep(w3 * 0.15, w3, vSashi.x))
                * smoothstep(0.25, 0.92, grade);
    float sashiLace = smoothstep(0.32, 0.72, vnoise2(wuv * 16.0 + vec2(2.8, 14.1)));
    vein3 *= sashiLace;

    // Combine intramuscular marbling with slight density boost near seam & cap
    float seamBoost = 0.22 * exp(-(seam * seam) / 0.018);
    float intraMarbling = clamp(max(vein1, max(vein2 * 0.94, vein3 * 0.86)) + seamBoost * vein1, 0.0, 1.0);

    // Soft organic feathering on side walls too (using 3D noise so sides have authentic through-marbling)
    float sideFade = mix(0.88, 1.0, smoothstep(0.2, 0.8, abs(n.y)));
    intraMarbling *= sideFade;

    ts.fatCapMask = macroFat;
    ts.marblingVein = intraMarbling * (1.0 - macroFat);
    ts.fatMask = clamp(max(macroFat, intraMarbling), 0.0, 1.0);

    // Wet myoglobin moisture film: slightly higher on cut top face and in fascicle grooves
    float moistNoise = fbm2(p.xz * 12.0 + vec2(6.4, 2.1));
    ts.wetness = clamp(
        0.58 + 0.24 * smoothstep(0.15, 0.85, n.y)
             + 0.18 * ts.septumCrevice
             + 0.12 * (moistNoise - 0.5)
             - 0.18 * ts.fatCapMask,
        0.25, 1.0
    );
    return ts;
}

// High-frequency micro-normal perturbation for razor-sharp macro close-ups
vec3 perturbSteakNormal(vec3 p, vec3 n, TissueSample ts) {
    float e = 0.0022;
    float seam = intermuscularSeamDist(p.xz);
    vec2 fuv0 = muscleFibreCoords(p, seam);
    vec2 fuvX = muscleFibreCoords(p + vec3(e, 0.0, 0.0), seam);
    vec2 fuvZ = muscleFibreCoords(p + vec3(0.0, 0.0, e), seam);

    // Muscle fibre micro-grooves + fat dimple height
    float h0 = 0.0022 * sin(fuv0.y * 160.0 + 2.8 * vnoise2(fuv0 * vec2(10.0, 34.0))) * (1.0 - ts.fatMask * 0.78)
             + 0.0012 * sin(fuv0.y * 310.0 + 1.8 * vnoise2(fuv0 * vec2(18.0, 58.0))) * (1.0 - ts.fatMask * 0.85)
             + 0.0014 * (vnoise3(p * 32.0) - 0.5) * ts.fatMask
             + 0.0016 * ts.marblingVein;
    float hx = 0.0022 * sin(fuvX.y * 160.0 + 2.8 * vnoise2(fuvX * vec2(10.0, 34.0))) * (1.0 - ts.fatMask * 0.78)
             + 0.0012 * sin(fuvX.y * 310.0 + 1.8 * vnoise2(fuvX * vec2(18.0, 58.0))) * (1.0 - ts.fatMask * 0.85)
             + 0.0014 * (vnoise3((p + vec3(e, 0.0, 0.0)) * 32.0) - 0.5) * ts.fatMask
             + 0.0016 * ts.marblingVein;
    float hz = 0.0022 * sin(fuvZ.y * 160.0 + 2.8 * vnoise2(fuvZ * vec2(10.0, 34.0))) * (1.0 - ts.fatMask * 0.78)
             + 0.0012 * sin(fuvZ.y * 310.0 + 1.8 * vnoise2(fuvZ * vec2(18.0, 58.0))) * (1.0 - ts.fatMask * 0.85)
             + 0.0014 * (vnoise3((p + vec3(0.0, 0.0, e)) * 32.0) - 0.5) * ts.fatMask
             + 0.0016 * ts.marblingVein;

    vec3 grad = vec3((hx - h0) / e, 0.0, (hz - h0) / e);
    // Project gradient onto surface tangent plane
    grad -= n * dot(grad, n);
    return safeNorm(n - grad * 0.55);
}

// ----------------------------------------------------------------------------
// Procedural Studio Sky / Softboxes + Negative-Fill Flags
// ----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    vec3 d = safeNorm(rd);
    float up = clamp(d.y, -1.0, 1.0);

    // Base dark-to-mid studio cyclorama gradient
    vec3 skyLow  = vec3(0.075, 0.078, 0.085);
    vec3 skyMid  = vec3(0.145, 0.148, 0.158);
    vec3 skyHigh = vec3(0.21,  0.215, 0.23);

    if (lightMode == 1) {
        skyLow  = vec3(0.11);
        skyMid  = vec3(0.19);
        skyHigh = vec3(0.25);
    } else if (lightMode == 2) {
        skyLow  = vec3(0.055, 0.058, 0.064);
        skyMid  = vec3(0.095, 0.098, 0.108);
        skyHigh = vec3(0.135, 0.138, 0.148);
    } else if (lightMode == 3) {
        skyLow  = vec3(0.048, 0.046, 0.052);
        skyMid  = vec3(0.082, 0.078, 0.088);
        skyHigh = vec3(0.12,  0.115, 0.128);
    }

    vec3 env = mix(skyLow, skyMid, smoothstep(-0.15, 0.25, up));
    env = mix(env, skyHigh, smoothstep(0.25, 0.85, up));

    // Overhead softbox
    float ohBox = smoothstep(0.62, 0.92, d.y) * smoothstep(0.65, 0.15, abs(d.x)) * smoothstep(0.65, 0.15, abs(d.z));
    // Key softbox (front-left elevated)
    vec3 keyDir = safeNorm(vec3(-0.62, 0.62, 0.48));
    float keyBox = smoothstep(0.76, 0.95, dot(d, keyDir));
    // Rim softbox (back-right / back-left)
    vec3 rimDir = safeNorm(vec3(0.45, 0.48, -0.75));
    float rimBox = smoothstep(0.78, 0.96, dot(d, rimDir));
    // Negative-fill flags (dark cards on right-front and far-left for crisp specular contrast)
    vec3 negDir1 = safeNorm(vec3(0.82, 0.25, 0.50));
    float negFlag1 = smoothstep(0.72, 0.90, dot(d, negDir1));
    vec3 negDir2 = safeNorm(vec3(-0.88, 0.20, -0.42));
    float negFlag2 = smoothstep(0.74, 0.91, dot(d, negDir2));

    if (lightMode == 0) {
        env += vec3(1.15, 1.12, 1.08) * ohBox * 1.15;
        env += vec3(1.45, 1.38, 1.28) * keyBox * 1.55;
        env += vec3(1.15, 1.22, 1.35) * rimBox * 1.10;
        env *= (1.0 - 0.58 * negFlag1) * (1.0 - 0.45 * negFlag2);
    } else if (lightMode == 1) {
        env += vec3(1.25) * ohBox * 1.20;
        env += vec3(1.35) * keyBox * 1.35;
        env += vec3(1.05) * rimBox * 0.90;
        env *= (1.0 - 0.42 * negFlag1);
    } else if (lightMode == 2) {
        vec3 rakeDir = safeNorm(vec3(-0.90, 0.28, 0.32));
        float rakeBox = smoothstep(0.80, 0.96, dot(d, rakeDir));
        env += vec3(1.65, 1.52, 1.38) * rakeBox * 1.85;
        env += vec3(0.75, 0.80, 0.88) * ohBox * 0.55;
        env *= (1.0 - 0.65 * negFlag1);
    } else {
        vec3 backDir = safeNorm(vec3(-0.18, 0.42, -0.89));
        float backBox = smoothstep(0.74, 0.95, dot(d, backDir));
        env += vec3(1.85, 1.62, 1.38) * backBox * 2.15;
        env += vec3(0.95, 1.00, 1.12) * rimBox * 1.10;
        env += vec3(0.65, 0.68, 0.74) * ohBox * 0.45;
        env *= (1.0 - 0.55 * negFlag1);
    }

    // Subtle ground bounce below horizon
    if (d.y < 0.0) {
        env = mix(env, vec3(0.06, 0.062, 0.068), smoothstep(0.0, -0.35, d.y));
    }
    return env;
}

// ----------------------------------------------------------------------------
// PBR Microfacet GGX Helpers
// ----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) * 0.125;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float f = safePow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

// ----------------------------------------------------------------------------
// Lighting Rig Configuration per uLightMode
// ----------------------------------------------------------------------------
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float envScale;
};

LightRig getLightRig(int mode) {
    LightRig lr;
    if (mode == 1) {
        // Neutral grayscale studio calibration
        lr.keyDir  = safeNorm(vec3(-0.55, 0.70, 0.46));
        lr.keyCol  = vec3(2.35);
        lr.fillDir = safeNorm(vec3(0.72, 0.52, 0.45));
        lr.fillCol = vec3(0.85);
        lr.rimDir  = safeNorm(vec3(0.28, 0.55, -0.78));
        lr.rimCol  = vec3(1.10);
        lr.envScale = 0.85;
    } else if (mode == 2) {
        // Grazing raking light across muscle fascicles
        lr.keyDir  = safeNorm(vec3(-0.91, 0.27, 0.30));
        lr.keyCol  = vec3(3.15, 2.92, 2.65);
        lr.fillDir = safeNorm(vec3(0.65, 0.62, 0.44));
        lr.fillCol = vec3(0.42, 0.46, 0.54);
        lr.rimDir  = safeNorm(vec3(0.42, 0.36, -0.83));
        lr.rimCol  = vec3(1.45, 1.48, 1.58);
        lr.envScale = 0.62;
    } else if (mode == 3) {
        // Backlit / Rim: ignites deep red-amber muscle SSS & waxy fat translucency
        lr.keyDir  = safeNorm(vec3(-0.22, 0.44, -0.87));
        lr.keyCol  = vec3(3.45, 2.95, 2.48);
        lr.fillDir = safeNorm(vec3(-0.48, 0.58, 0.65));
        lr.fillCol = vec3(0.62, 0.64, 0.72);
        lr.rimDir  = safeNorm(vec3(0.62, 0.46, -0.63));
        lr.rimCol  = vec3(1.75, 1.65, 1.55);
        lr.envScale = 0.58;
    } else {
        // 0: Hero food-photography studio
        lr.keyDir  = safeNorm(vec3(-0.56, 0.68, 0.47));
        lr.keyCol  = vec3(2.65, 2.52, 2.36);
        lr.fillDir = safeNorm(vec3(0.74, 0.48, 0.46));
        lr.fillCol = vec3(0.72, 0.77, 0.86);
        lr.rimDir  = safeNorm(vec3(0.32, 0.52, -0.79));
        lr.rimCol  = vec3(1.55, 1.58, 1.68);
        lr.envScale = 0.82;
    }
    return lr;
}

// ----------------------------------------------------------------------------
// Subsurface Scattering Thickness Estimation
// ----------------------------------------------------------------------------
float estimateSubsurface(vec3 p, vec3 n, vec3 lDir) {
    // Sample inside the steak along the light vector + bent normal to measure translucency
    float s1 = clamp(mapSteak(p + lDir * 0.055) / 0.055, 0.0, 1.0);
    float s2 = clamp(mapSteak(p + lDir * 0.145) / 0.145, 0.0, 1.0);
    float s3 = clamp(mapSteak(p + (lDir - n * 0.35) * 0.11) / 0.11, 0.0, 1.0);
    return clamp(0.45 * s1 + 0.35 * s2 + 0.20 * s3, 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Steak Shading (Muscle Fibres + Intramuscular Fat + Wet Sheen + Deep SSS)
// ----------------------------------------------------------------------------
vec3 shadeSteak(vec3 p, vec3 v, vec3 nGeom, LightRig lr) {
    TissueSample ts = evalTissue(p, nGeom);
    vec3 n = perturbSteakNormal(p, nGeom, ts);

    // Ensure perturbed normal stays on viewer hemisphere
    if (dot(n, v) < 0.02) {
        n = safeNorm(mix(n, nGeom, 0.55));
    }

    float ao = calcAO(p, nGeom);

    // --- 1. Anatomically calibrated Albedo ---
    // Rich deep raw prime Wagyu crimson-ruby muscle with per-fascicle myoglobin variation
    vec3 muscleCore   = vec3(0.175, 0.011, 0.010);
    vec3 muscleBright = vec3(0.315, 0.026, 0.020);
    vec3 muscleDeep   = vec3(0.082, 0.006, 0.006);

    vec3 muscleCol = mix(muscleCore, muscleBright, 0.30 + 0.48 * ts.fibreRidge + 0.22 * ts.fascicleId);
    // Darker rich burgundy inside fascicle micro-grooves
    muscleCol = mix(muscleCol, muscleDeep, 0.52 * ts.septumCrevice);
    // Subtle translucent ruby-silver epimysium sheen along fine septa
    muscleCol += vec3(0.018, 0.007, 0.007) * smoothstep(0.58, 0.96, ts.septumCrevice) * (1.0 - ts.fatMask);

    // Creamy Wagyu ivory-butter adipose fat
    float fatWarmth = fbm2(p.xz * 7.5 + vec2(4.1, 8.2));
    vec3 fatIvory = mix(vec3(0.84, 0.78, 0.68), vec3(0.93, 0.89, 0.80), fatWarmth);
    // Thin intramuscular veins have subtle warm blush at very thin edges, crisp ivory in cores
    vec3 veinCol = mix(vec3(0.58, 0.26, 0.22), fatIvory, smoothstep(0.10, 0.58, ts.marblingVein));
    vec3 fatCol = mix(veinCol, fatIvory, ts.fatCapMask);

    vec3 albedo = mix(muscleCol, fatCol, ts.fatMask);

    // --- 2. Surface Roughness & Wet Myoglobin Clearcoat ---
    float baseRough = mix(
        mix(0.30, 0.45, ts.septumCrevice), // taut moist muscle
        mix(0.26, 0.36, fatWarmth),        // waxy creamy fat
        ts.fatMask
    );
    float coatRough = mix(0.135, 0.072, ts.wetness);
    float coatWeight = mix(0.62, 0.38, ts.fatCapMask) * ts.wetness;

    vec3 F0Base = mix(vec3(0.025), vec3(0.030), ts.fatMask);
    vec3 F0Coat = vec3(0.022); // water / myoglobin juice film IOR ~1.34

    // --- 3. Subsurface Scattering Tint ---
    // Muscle: deep blood-crimson-amber; Fat: warm buttery-peach translucency
    vec3 sssTint = mix(vec3(0.68, 0.055, 0.012), vec3(0.94, 0.74, 0.48), ts.fatMask);

    if (uLightMode == 1) {
        albedo  = vec3(dot(albedo,  vec3(0.2126, 0.7152, 0.0722)));
        sssTint = vec3(dot(sssTint, vec3(0.2126, 0.7152, 0.0722)));
    }

    vec3 col = vec3(0.0);
    float NoV = max(dot(n, v), 0.001);

    // Evaluate 3 studio lights (Key, Fill, Rim)
    vec3 lDirs[3] = vec3[3](lr.keyDir, lr.fillDir, lr.rimDir);
    vec3 lCols[3] = vec3[3](lr.keyCol, lr.fillCol, lr.rimCol);

    for (int i = 0; i < 3; i++) {
        vec3 l = lDirs[i];
        vec3 lc = lCols[i];
        float sh = (i == 0) ? calcSoftShadow(p + nGeom * 0.004, l, 0.015, 3.5, 9.0)
                 : (i == 2) ? calcSoftShadow(p + nGeom * 0.004, l, 0.015, 3.5, 7.0)
                 : 1.0;

        float NoL = max(dot(n, l), 0.0);
        vec3 h = safeNorm(v + l);
        float NoH = max(dot(n, h), 0.0);
        float VoH = max(dot(v, h), 0.0);

        // Wrapped diffuse for soft biological tissue
        float wrap = mix(0.28, 0.42, ts.fatMask);
        float diffWrap = clamp((dot(n, l) + wrap) / ((1.0 + wrap) * (1.0 + wrap)), 0.0, 1.0);

        // Base specular lobe
        float D = D_GGX(NoH, baseRough * baseRough);
        float G = G_Smith(NoV, max(NoL, 0.001), baseRough);
        vec3  F = F_Schlick(VoH, F0Base);
        vec3  specBase = (D * G * F) / max(4.0 * NoV * max(NoL, 0.001), 1e-4);

        // Wet myoglobin clearcoat lobe
        float Dc = D_GGX(NoH, coatRough * coatRough);
        float Gc = G_Smith(NoV, max(NoL, 0.001), coatRough);
        vec3  Fc = F_Schlick(VoH, F0Coat);
        vec3  specCoat = coatWeight * (Dc * Gc * Fc) / max(4.0 * NoV * max(NoL, 0.001), 1e-4);

        vec3 kD = (1.0 - F) * (1.0 - 0.35 * Fc * coatWeight);

        // Deep Red-Amber / Waxy Subsurface Scattering
        float sssThick = estimateSubsurface(p, nGeom, l);
        float backScatter = safePow(clamp(dot(v, -safeNorm(l + n * 0.45)), 0.0, 1.0), 3.4);
        float sssStrength = mix(0.22, 0.36, ts.fatMask);
        if (uLightMode == 3 && i != 1) sssStrength *= 2.05;
        vec3 sss = sssTint * sssStrength * (0.34 * sssThick + 0.66 * backScatter * (0.35 + 0.65 * sssThick));

        // Combine direct light contribution
        vec3 direct = (kD * albedo / PI) * (NoL * sh + 0.18 * diffWrap * (0.35 + 0.65 * sh))
                    + (specBase + specCoat) * NoL * sh
                    + sss * (0.25 + 0.75 * sh);

        col += direct * lc;
    }

    // --- 4. Studio Environment Reflections & Ambient ---
    vec3 r = reflect(-v, n);
    vec3 envSpecBase = sampleStudioEnv(mix(r, n, baseRough * 0.55), uLightMode);
    vec3 envSpecCoat = sampleStudioEnv(mix(r, n, coatRough * 0.35), uLightMode);
    vec3 envDiff     = sampleStudioEnv(n, uLightMode);

    vec3 FvBase = F_Schlick(NoV, F0Base);
    vec3 FvCoat = F_Schlick(NoV, F0Coat);

    // Soft grazing fresnel sheen along moist muscle & fat bevels
    float fresnelRim = safePow(1.0 - NoV, 4.0);
    vec3 ambientDiff = albedo * envDiff * 0.48 * ao;
    vec3 ambientSpec = envSpecBase * FvBase * (1.0 - 0.55 * baseRough) * ao
                     + envSpecCoat * FvCoat * coatWeight * (0.72 + 0.28 * fresnelRim) * ao;

    // Subtle internal warm ambient SSS bounce so crimson muscle stays rich
    vec3 ambientSSS = sssTint * albedo * 0.06 * ao;

    col += (ambientDiff + ambientSpec + ambientSSS) * lr.envScale;
    return col;
}

// ----------------------------------------------------------------------------
// Studio Bench Shading (y = 0.0) with Smooth Contact Shadow & Subtle Moisture Halo
// ----------------------------------------------------------------------------
vec3 shadeBench(vec3 p, vec3 v, LightRig lr) {
    vec3 n = vec3(0.0, 1.0, 0.0);

    // Subtle matte charcoal-slate butcher studio surface
    float micro = fbm2(p.xz * 7.5 + vec2(2.3, 5.1));
    float fine  = vnoise2(p.xz * 42.0);
    float distCenter = length(p.xz);

    vec3 benchBase = mix(vec3(0.095, 0.098, 0.105), vec3(0.132, 0.135, 0.142), micro);
    benchBase *= 0.94 + 0.12 * fine;
    if (uLightMode == 1) {
        float g = dot(benchBase, vec3(0.3333));
        benchBase = vec3(g * 1.15);
    }

    // Gentle radial studio vignette on the bench
    float vig = smoothstep(5.5, 0.8, distCenter);
    benchBase *= mix(0.68, 1.0, vig);

    // Subtle wet myoglobin/moisture halo right around the steak base perimeter
    float dContour = steakContour2D(p.xz);
    float dampRing = smoothstep(0.085, -0.01, dContour) * smoothstep(-0.08, 0.015, dContour);
    float dampNoise = smoothstep(0.28, 0.78, fbm2(p.xz * 14.0 + vec2(1.7, 9.2)));
    float damp = dampRing * (0.45 + 0.55 * dampNoise);

    benchBase = mix(benchBase, benchBase * vec3(0.76, 0.52, 0.50), damp * 0.65);
    float rough = mix(0.62 - 0.08 * micro, 0.14, damp * 0.82);

    // Smooth soft contact shadow + AO (zero stepped rings)
    float ao = calcAO(p + vec3(0.0, 0.002, 0.0), n);
    // Extra smooth analytic contact crease right beneath the steak overhang
    float contactTight = smoothstep(-0.03, 0.09, dContour);
    ao *= mix(0.34, 1.0, contactTight);

    float shKey = calcSoftShadow(p + vec3(0.0, 0.003, 0.0), lr.keyDir, 0.012, 4.5, 8.5);
    float shRim = calcSoftShadow(p + vec3(0.0, 0.003, 0.0), lr.rimDir, 0.012, 4.5, 7.0);

    vec3 col = vec3(0.0);
    float NoV = max(dot(n, v), 0.001);
    vec3 F0 = mix(vec3(0.035), vec3(0.025), damp);

    vec3 lDirs[3] = vec3[3](lr.keyDir, lr.fillDir, lr.rimDir);
    vec3 lCols[3] = vec3[3](lr.keyCol, lr.fillCol, lr.rimCol);
    float shs[3]  = float[3](shKey, 1.0, shRim);

    for (int i = 0; i < 3; i++) {
        vec3 l = lDirs[i];
        float NoL = max(dot(n, l), 0.0);
        vec3 h = safeNorm(v + l);
        float NoH = max(dot(n, h), 0.0);
        float VoH = max(dot(v, h), 0.0);

        float D = D_GGX(NoH, rough * rough);
        float G = G_Smith(NoV, max(NoL, 0.001), rough);
        vec3  F = F_Schlick(VoH, F0);
        vec3 spec = (D * G * F) / max(4.0 * NoV * max(NoL, 0.001), 1e-4);

        col += ((1.0 - F) * benchBase / PI + spec) * NoL * shs[i] * lCols[i];
    }

    vec3 r = reflect(-v, n);
    vec3 envDiff = sampleStudioEnv(n, uLightMode);
    vec3 envSpec = sampleStudioEnv(mix(r, n, rough * 0.72), uLightMode);
    vec3 Fv = F_Schlick(NoV, F0);

    col += (benchBase * envDiff * 0.58 + envSpec * Fv * (1.0 - 0.55 * rough)) * ao * lr.envScale;

    // Smooth horizon mist blend into studio cyclorama
    float fog = smoothstep(3.2, 11.5, distCenter);
    vec3 bg = sampleStudioEnv(vec3(v.x, max(-v.y, 0.02), v.z), uLightMode) * lr.envScale;
    col = mix(col, bg, fog * 0.85);

    return col;
}

// ----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (calibrated for hero lum 15..235, 0% clip/black)
// ----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Camera Setup (uCamMode: 0 = Hero 3/4, 1 = ~2.5x Macro Close-Up)
// ----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    // Very gentle breathing turntable drift so the specular sheen feels alive
    float drift = 0.14 * sin(uTime * 0.28);

    if (uCamMode == 1) {
        // ~2.5x Macro Close-Up right onto the muscle fascicle bundles,
        // branching ivory marbling veins & intermuscular seam
        ta = vec3(-0.02, 0.36, -0.05);
        float yaw = 0.32 + drift * 0.45;
        float dist = 0.82;
        ro = ta + vec3(sin(yaw) * dist, 0.58, cos(yaw) * dist);
        fov = 0.72;
    } else {
        // Hero 3/4 elevated food-photography framing
        ta = vec3(0.02, 0.20, -0.02);
        float yaw = 0.24 + drift;
        float dist = 2.08;
        ro = ta + vec3(sin(yaw) * dist, 1.24, cos(yaw) * dist);
        fov = 0.76;
    }
}

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 ww = safeNorm(ta - ro);
    vec3 uu = safeNorm(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = safeNorm(cross(uu, ww));
    vec3 rd = safeNorm(uv.x * uu + uv.y * vv + (1.0 / max(fov, 0.1)) * ww);

    LightRig lr = getLightRig(uLightMode);

    vec2 hit = raymarch(ro, rd);
    vec3 col;

    if (hit.y > 1.5) {
        // Steak hit
        vec3 p = ro + rd * hit.x;
        vec3 nGeom = calcNormalSteak(p);
        col = shadeSteak(p, -rd, nGeom, lr);
    } else if (hit.y > 0.5) {
        // Studio bench hit
        vec3 p = ro + rd * hit.x;
        col = shadeBench(p, -rd, lr);
    } else {
        // Studio cyclorama backdrop
        col = sampleStudioEnv(rd, uLightMode) * lr.envScale;
    }

    // Gentle exposure & ACES filmic tone mapping
    float exposure = (uLightMode == 3) ? 1.00 : 0.92;
    col *= exposure;
    col = acesFilm(col);

    // Guarantee pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Subtle lens vignette (keeps corners well above pure black)
    vec2 q = gl_FragCoord.xy / res - 0.5;
    col *= 1.0 - 0.14 * dot(q, q);

    // Convert linear -> sRGB with gentle studio toe & highlight ceiling (hero lum 15..235, 0% clip/black)
    col = safePow3(col, vec3(1.0 / 2.2));
    col = mix(vec3(0.045), vec3(0.910), col);

    fragColor = vec4(col, 1.0);
}
