#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-06-musk-ox-skirt
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 06 · muskOxSkirt — Muskox (Ovibos moschatus) flank skirt & inner qiviut wool
// =============================================================================
// Anatomical grounding:
//   - Species / region: Muskox (Ovibos moschatus), mid-flank & ventral skirt.
//   - Primary sources:
//     * Flood, Tedesco & Rowland (1989), "The hair follicle density and seasonal
//       shedding cycle of the muskox (Ovibos moschatus)", Can. J. Zool. 67(5),
//       https://doi.org/10.1139/z89-164
//       (extreme bimodal pelage: very fine, dense, crimped inner qiviut wool
//       ~14-18 um beneath coarse, 30-60+ cm vertically hanging guard hairs).
//     * Rowell et al. (2024), "Variation in Muskox (Ovibos moschatus) Guard Hair
//       Growth Rates", J. Wildl. Dis. https://doi.org/10.7589/jwd-d-23-00101
//       (long continuous guard-hair growth forming the characteristic shaggy
//       vertical skirt curtain).
//   - Rendering references:
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//     * Kajiya & Kay (1989), SIGGRAPH https://doi.org/10.1145/74333.74361
//
// Artistic approximations (flagged explicitly):
//   - Base form is an arched flank/rib-wall swatch rather than a full bovid
//     torso; the skirt hangs freely below the ventral belly edge to expose the
//     vertical curtain silhouette and sparse outer guard strands.
//   - Guard-hair strand clusters are resolved at ~1.5-2.5 mm visual scale so
//     individual coarse hanging fibres read crisply against both neutral and
//     dark backdrops without sub-pixel aliasing.
//
// Structural differentiation from Lion mane (05_lion_mane.glsl):
//   - Instead of radial curved locks fanning outward with an open spiky collar
//     perimeter, the musk ox coat forms a heavy, broadly hanging vertical
//     curtain draping straight down (-Y) over a dense pale-taupe qiviut wool
//     underlayer, ending in a shaggy, tiered vertical hem with sparse wispy
//     outer guard strands.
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
//   uLightMode (0=Hero, 1=Neutral, 2=Grazing, 3=Backlight)
//   uColorMode (0=Natural dark umber + saddle + qiviut, 1=Neutral grayscale, 2=Component ID)
//   uDensity   [0.35, 2.0] default 1.0
//   uLength    [0.35, 2.0] default 1.0 (scales skirt hang length)
//   uModeParam [0.0, 1.0]  0=full winter skirt, 1=parted/shedding qiviut exposure
//   uSeed, uDebugMode (0=Beauty, 1=Tangent, 2=Qiviut/Guard ID, 3=Steps), uBgColor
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
    float qiviutHeight;   // dense inner wool thickness
    float skirtDrop;      // downward hang below ventral belly
    float curtainThick;   // radial thickness of hanging guard-hair curtain
    float density;
    float lengthMul;
    float betaGuard;
    float betaQiviut;
    float seed;
    int   colorMode;
    int   lightMode;
    float modeParam;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.qiviutHeight = 0.085 * mix(0.65, 1.25, clamp(lenMul * 0.5, 0.0, 1.0));
    s.skirtDrop    = 0.58 * lenMul;
    s.curtainThick = 0.175;
    s.density      = denMul;
    s.lengthMul    = lenMul;
    s.betaGuard    = 0.21;
    s.betaQiviut   = 0.44;
    s.seed         = uSeed;
    s.colorMode    = uColorMode;
    s.lightMode    = uLightMode;
    s.modeParam    = clamp(uModeParam, 0.0, 1.0);
    return s;
}

// ------------------------------------------------------------------ hashing & noise
float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}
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

// ------------------------------------------------------------------ anatomical flank & curtain frame
// Arched dorsal/flank torso form centered at y = +0.22 so the long skirt has room to hang down.
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 q = p - vec3(0.0, 0.22, 0.0);
    // Horizontal barrel flank (wider in X, moderately deep in Z, arched in Y)
    vec3 r = vec3(0.74, 0.44, 0.50);
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

// Draped curtain mid-surface: hugs the upper body above y = 0.22, then hangs
// straight down as a vertical elliptic cylinder below y = 0.22 (gravity drape!).
float curtainSurfaceSDF(vec3 p, FurSpec s) {
    vec3 q = p - vec3(0.0, 0.22, 0.0);
    // Clamp y <= 0 to 0 so the flank cross-section extrudes vertically downward
    vec3 qc = vec3(q.x, max(q.y, 0.0), q.z);
    // Slight inward/outward gentle sway as the skirt hangs down
    float hang = max(-q.y, 0.0);
    float swayX = 0.032 * hang * sin(q.z * 2.6 + s.seed * 1.9);
    float swayZ = 0.025 * hang * cos(q.x * 2.2 + s.seed * 1.3);
    qc.x -= swayX;
    qc.z -= swayZ;
    // Slight natural flare of the skirt near the bottom hem
    float flare = 1.0 + 0.07 * smoothstep(0.0, 0.75, hang);
    vec3 r = vec3(0.74 * flare, 0.44, 0.50 * flare);
    vec3 qn = qc / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

float furOuterBound(vec3 p, FurSpec s) {
    float dBase = furBaseSDF(p, s) - (s.qiviutHeight + s.curtainThick + 0.04);
    float dCurt = curtainSurfaceSDF(p, s) - (s.curtainThick + 0.06);
    float bottomY = -0.22 - s.skirtDrop - 0.14;
    float dVert = max(bottomY - p.y, p.y - (0.22 + 0.44 + s.curtainThick + 0.06));
    float dSkirtBox = max(dCurt, dVert);
    return min(dBase, dSkirtBox);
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

vec3 curtainNormal(vec3 p, FurSpec s) {
    vec2 e = vec2(2.0e-3, -2.0e-3);
    return normalize(
        e.xyy * curtainSurfaceSDF(p + e.xyy, s) +
        e.yyx * curtainSurfaceSDF(p + e.yyx, s) +
        e.yxy * curtainSurfaceSDF(p + e.yxy, s) +
        e.xxx * curtainSurfaceSDF(p + e.xxx, s)
    );
}

// Seamless cylindrical arc-length coordinate around the flank perimeter (zero atan seam!)
// Uses periodic sin/cos embedding + wrapped cell index so there is never a seam at pi/-pi.
vec2 wrapCurtainCell(float theta, float freq, out float cellIdx, out float localU) {
    // Integer count of cells around full 2*PI perimeter -> exact wrap!
    float N = floor(freq + 0.5);
    float u = (theta / TAU + 0.5) * N; // [0, N)
    float i0 = floor(u);
    cellIdx = mod(i0, N);
    localU = u - i0;
    return vec2(u, N);
}

// Regional flow: broadly downward (-Y) along the flank, parting gently at the dorsal ridge
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    vec3 down = vec3(0.0, -1.0, 0.0);
    vec3 t = down - n * dot(down, n);
    float tl = length(t);
    if (tl < 1e-3) {
        // Near dorsal crown: gently part outward to left/right flanks
        vec3 side = normalize(vec3(p.x * 0.25, -0.15, p.z + (p.z >= 0.0 ? 0.08 : -0.08)));
        t = normalize(side - n * dot(side, n));
    } else {
        t /= tl;
    }
    return t;
}

// Evaluate one layer of vertical hanging guard-hair curtain at cylindrical angle theta,
// radial offset rOff from curtainSurfaceSDF, and world height y.
// Returns (density, strandTone, tipFactor, lateralSlope)
vec4 evalCurtainLayer(float theta, float rOff, float y, float layerIdx, float Nstrips,
                      float rCenter, float rThick, float yBottomBase, FurSpec s,
                      out float strandIdOut, out float swayDeriv) {
    float N = floor(Nstrips + 0.5);
    float uRaw = (theta / TAU + 0.5) * N;
    // Gentle vertical wave along the hanging curtain (broad drape, NOT tight curls)
    float yRel = clamp((0.55 - y) / max(0.75 + s.skirtDrop, 0.2), 0.0, 1.4);
    float wavePhase = y * 3.1 + layerIdx * 2.7 + s.seed * 3.1;
    float sway = 0.36 * yRel * sin(wavePhase + sin(theta * 3.0 + layerIdx));
    swayDeriv = 0.36 * yRel * 3.1 * cos(wavePhase + sin(theta * 3.0 + layerIdx)) / max(N, 1.0);

    float u = uRaw + sway;
    float baseCell = floor(u);

    float bestOcc = 0.0;
    float bestTone = 0.5;
    float bestTip = 0.0;
    float bestId = 0.0;

    // Check 3 neighboring vertical strand ribbons around the wrapped perimeter
    for (int k = -1; k <= 1; k++) {
        float cid = mod(baseCell + float(k) + N * 4.0, N);
        vec2 rnd = hash22(vec2(cid + layerIdx * 37.0, 11.3 + s.seed * 7.1));
        vec2 rnd2 = hash22(vec2(cid * 1.7 + layerIdx * 19.0, 29.1 + s.seed * 3.7));

        // Broad curtain sheet parting (macro gaps between hanging panels, stronger when shedding)
        float panelWave = sin(theta * 7.0 + layerIdx * 1.9 + s.seed * 2.3)
                        + 0.55 * sin(theta * 13.0 - layerIdx * 1.1 + s.seed * 4.1);
        float partMask = smoothstep(-0.85 + s.modeParam * 0.95, 0.15 + s.modeParam * 0.75, panelWave);

        // Each strand has its own root height (higher on dorsal saddle, lower on flanks)
        float yTop = 0.52 + 0.14 * rnd2.x;
        // Individual shaggy hem drop (long hanging curtain with irregular vertical fringes)
        float dropVar = mix(0.62, 1.18, rnd.x) * (0.85 + 0.25 * sin(theta * 5.0 + 1.1 + s.seed));
        float yBot = yBottomBase - s.skirtDrop * dropVar * (0.78 + 0.22 * partMask);

        if (y > yTop || y < yBot) continue;

        float along = clamp((yTop - y) / max(yTop - yBot, 0.08), 0.0, 1.0);
        // Radial position of this strand: emerges from body at top, drapes into curtain thickness
        float rTarget = rCenter + (rnd2.y - 0.5) * rThick * (0.35 + 0.65 * smoothstep(0.0, 0.35, along));
        // Slight outward splay near bottom hem for wispy outer strands
        rTarget += (layerIdx > 1.5 ? 0.022 * along * along : 0.006 * along);

        // Horizontal ribbon center within cell + fine internal micro-strand waviness
        float centerU = (baseCell + float(k)) + 0.5 + 0.38 * (rnd.y - 0.5)
                      + 0.12 * sin(y * 9.5 + rnd.x * TAU);
        float du = abs(u - centerU);

        // Broad overlapping curtain locks for L0/L1; thinner stray guard strands for L2
        float halfW = mix(0.72, 0.14, pow(along, 1.35)) * mix(0.78, 1.24, rnd2.x);
        if (layerIdx > 1.5) halfW *= 0.44; // sparse outer wispy guard hairs

        float dr = abs(rOff - rTarget);
        float halfR = rThick * mix(0.48, 0.18, pow(along, 1.15));
        if (layerIdx > 1.5) halfR = max(halfR * 0.62, 0.017); // >= 2 ray steps thick -> zero stipple

        // Elliptical cross-section of a coarse guard-hair lock/strand
        float dNorm = length(vec2(du / max(halfW, 0.04), dr / max(halfR, 0.012)));
        // Fine individual fibre striations inside each broad hanging lock
        float stria = 0.50 + 0.50 * sin((u - centerU) * 16.0 + rnd.x * 12.0 + y * 1.8);
        float occ = smoothstep(1.12, 0.36, dNorm) * mix(0.68, 1.0, stria);

        // Soft fade at very top root merge & ragged bottom tips
        occ *= smoothstep(0.0, 0.07, along) * smoothstep(1.0, 0.80, along);
        // Sparse outer strands: keep ~40% of outer strands so individual fibres stand out against dark bg
        if (layerIdx > 1.5) {
            occ *= step(0.60, rnd2.x);
        } else {
            occ *= mix(0.48, 1.0, partMask);
        }

        if (occ > bestOcc) {
            bestOcc = occ;
            bestTone = rnd.y;
            bestTip = along;
            bestId = cid;
        }
    }

    strandIdOut = bestId;
    return vec4(bestOcc, bestTone, bestTip, swayDeriv);
}

// ------------------------------------------------------------------ procedural fur sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    float theta = atan(p.x, p.z);
    float dCurt = curtainSurfaceSDF(p, s);

    // 1. Dense inner qiviut underwool hugging the body SDF (h = furBaseSDF)
    float qOcc = 0.0;
    float qTone = 0.5;
    float qNorm = clamp(h / max(s.qiviutHeight, 1e-4), 0.0, 1.0);
    if (h >= 0.0 && h < s.qiviutHeight * 1.05) {
        // Fine crimped wool texture using seamless 3D coordinates (no polar seam)
        vec3 qp = p * 26.0 + vec3(s.seed * 3.1, 0.0, s.seed * 1.7);
        float crimp = sin(qp.y * 2.4 + vnoise2(qp.xz * 0.9) * 4.5);
        float tufts = fbm2(vec2(theta * 6.0, p.y * 14.0) + s.seed);
        float dens = smoothstep(1.0, 0.12, qNorm) * (0.72 + 0.28 * tufts) * (0.82 + 0.18 * crimp);
        // Solid basal wool near skin
        dens = max(dens, smoothstep(0.45, 0.04, qNorm) * 0.92);
        qOcc = clamp(dens * s.density, 0.0, 1.0);
        qTone = tufts;
    }

    // 2. Three overlapping vertical guard-hair curtain layers
    float id0, sw0, id1, sw1, id2, sw2;
    float freqScale = sqrt(clamp(s.density, 0.35, 2.0));

    // Inner heavy curtain: hugs qiviut, hangs to mid-skirt
    // Inner heavy curtain: hugs qiviut, hangs to mid-skirt, softens lower body edge
    vec4 L0 = evalCurtainLayer(theta, dCurt, p.y, 0.0, 34.0 * freqScale,
                               0.052, 0.072, -0.14, s, id0, sw0);
    // Mid broad hanging curtain: main shaggy skirt volume
    vec4 L1 = evalCurtainLayer(theta, dCurt, p.y, 1.0, 44.0 * freqScale,
                               0.102, 0.080, -0.24, s, id1, sw1);
    // Sparse outer wispy guard strands: long individual fibres visible against dark backdrop
    vec4 L2 = evalCurtainLayer(theta, dCurt, p.y, 2.0, 62.0 * freqScale,
                               0.152, 0.062, -0.32, s, id2, sw2);
    float gOcc = max(L0.x, max(L1.x, L2.x));
    float gTone = L2.x >= max(L0.x, L1.x) ? L2.y : (L1.x >= L0.x ? L1.y : L0.y);
    float gTip  = L2.x >= max(L0.x, L1.x) ? L2.z : (L1.x >= L0.x ? L1.z : L0.z);
    float gSway = L2.x >= max(L0.x, L1.x) ? sw2  : (L1.x >= L0.x ? sw1  : sw0);

    // Choose dominant component (guard hair sits outside qiviut)
    bool isGuard = (gOcc > qOcc * 0.55) && (gOcc > 0.02);
    float totalOcc = clamp(max(qOcc, gOcc * clamp(s.density, 0.35, 2.0)), 0.0, 1.0);

    vec3 flow = furFlowDir(p, n, s);
    vec3 azDir = normalize(vec3(cos(theta), 0.0, -sin(theta)));

    if (isGuard) {
        compId = (L2.x >= max(L0.x, L1.x)) ? 2 : 1; // 2=sparse outer guard, 1=main skirt guard
        // Vertical hanging tangent with gentle drape sway
        vec3 hangDir = normalize(vec3(0.0, -1.0, 0.0) + azDir * (gSway * 0.55));
        float onBody = smoothstep(-0.08, 0.25, p.y);
        tangent = normalize(mix(hangDir, flow, onBody * 0.65) + n * (0.08 * (1.0 - gTip)));
        rough = s.betaGuard;
    } else {
        compId = 0; // inner qiviut wool
        tangent = normalize(flow + n * 0.45 + azDir * (0.25 * (qTone - 0.5)));
        rough = s.betaQiviut;
    }

    // Colour & material variation
    if (s.colorMode == 1) {
        // Neutral comparable grayscale
        float v = isGuard ? mix(0.32, 0.52, gTone) * mix(0.82, 1.08, gTip)
                          : mix(0.46, 0.60, qTone) * mix(0.75, 1.0, qNorm);
        albedo = vec3(v);
    } else if (s.colorMode == 2) {
        // Component ID diagnostic (qiviut=warm cream, main skirt=blue, outer sparse strands=amber)
        albedo = (compId == 0) ? vec3(0.75, 0.68, 0.55)
               : (compId == 1) ? vec3(0.24, 0.50, 0.78)
                               : vec3(0.92, 0.58, 0.16);
    } else {
        if (isGuard) {
            // Muskox dark chocolate-umber skirt + warm taupe dorsal saddle + subtle weathered tips
            float saddle = smoothstep(0.24, 0.56, p.y) * smoothstep(0.50, 0.05, abs(p.x));
            vec3 darkSkirt = mix(vec3(0.045, 0.032, 0.025), vec3(0.105, 0.076, 0.056), gTone);
            vec3 saddleCol = mix(vec3(0.22, 0.17, 0.125), vec3(0.32, 0.25, 0.185), gTone);
            vec3 tipBleach = vec3(0.16, 0.118, 0.086);
            vec3 col = mix(darkSkirt, saddleCol, saddle * 0.70);
            // Weathered lighter tips (subtle, never harsh white strings)
            col = mix(col, tipBleach, smoothstep(0.62, 1.0, gTip) * (compId == 2 ? 0.50 : 0.32));
            albedo = col;
        } else {
            // Qiviut inner wool: soft muted ash-brown / warm gray-taupe
            albedo = mix(vec3(0.24, 0.20, 0.17), vec3(0.38, 0.33, 0.28), qTone) * mix(0.68, 1.0, qNorm);
        }
    }

    return vec4(albedo, totalOcc);
}

// ------------------------------------------------------------------ Marschner/Chiang fibre shading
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

    float tilt = (compId == 0) ? 0.025 : 0.052;
    vec3 R = vec3(F * 0.24 * chalf * gaussLobe(th + 2.0 * tilt, rough)) * norm;
    float nTT = exp(-7.0 * chalf * chalf) * 0.45 + pow(shalf, 14.0) * 0.85;
    vec3 TT = (1.0 - F) * (1.0 - F) * A1 * sqrt(A1) * 0.48 * nTT * gaussLobe(th - tilt, 0.6 * rough + 0.05) * norm;
    vec3 TRT = (1.0 - F) * (1.0 - F) * 0.14 * A1 * A1 * (0.4 + 0.6 * chalf) * gaussLobe(th - 3.0 * tilt, 2.0 * rough) * norm;

    float nl = clamp((dot(N, L) + 0.42) / 1.42, 0.0, 1.0);
    vec3 diff = albedo * (0.48 * nl + 0.52 * cI * nl) * 0.92;

    float specScale = (compId == 0) ? 0.18 : (compId == 2 ? 0.44 : 0.36);
    vec3 spec = clamp(R + TRT, 0.0, 1.2) * specScale;
    // Outer sparse guard hairs catch rim transmission cleanly against dark backdrops
    vec3 trans = clamp(TT, 0.0, 1.2) * scatter * (compId == 2 ? 1.15 : 0.70);

    return diff * shadow + spec * shadow + trans;
}

// ------------------------------------------------------------------ lighting & studio
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.55);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.55);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(2.10, 2.02, 1.90);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.26, 0.28, 0.32);
        amb = vec3(0.11);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.20, 0.42, -0.90));
        C1 = vec3(2.45, 2.35, 2.15);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.32, 0.34, 0.38);
        amb = vec3(0.12);
    } else {
        // Cool Arctic daylight key + crisp rim to separate dark umber guard strands
        L1 = normalize(vec3(0.60, 0.72, 0.58));
        C1 = vec3(1.75, 1.72, 1.68);
        L2 = normalize(vec3(-0.74, 0.32, -0.58));
        C2 = vec3(0.82, 0.88, 0.98);
        amb = vec3(0.22, 0.23, 0.25);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    return mix(vec3(0.22, 0.23, 0.25), vec3(0.35, 0.37, 0.40), smoothstep(0.2, 0.9, g));
}

// ------------------------------------------------------------------ volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    // Bounding sphere centered slightly below origin to cover the hanging skirt
    vec3 bCenter = vec3(0.0, -0.06, 0.0);
    float bRad = 1.18 + s.skirtDrop * 0.55;
    vec3 oc = ro - bCenter;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return bg;
    float tNear = max(0.0, -b - sqrt(disc));
    float tFar  = -b + sqrt(disc);
    if (tFar <= 0.0) return bg;

    // March to outer envelope
    float t = tNear;
    bool hitEnv = false;
    for (int i = 0; i < 48; i++) {
        float d = furOuterBound(ro + rd * t, s);
        if (d < 0.004) { hitEnv = true; break; }
        t += max(d * 0.82, 0.006);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 19.0);
    float stepBase = 0.0085;
    t += jitter * stepBase;

    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 132; i++) {
        volSteps = i;
        if (trans < 0.015 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);
        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }

        float dEnv = furOuterBound(p, s);
        if (dEnv > 0.03) {
            t += max(dEnv * 0.80, stepBase * 1.6);
            continue;
        }

        float dCurt = curtainSurfaceSDF(p, s);
        vec3 n = (dBase < s.qiviutHeight * 1.15) ? baseNormal(p, s) : curtainNormal(p, s);
        float hNorm = clamp(dCurt / max(s.curtainThick, 1e-4), 0.0, 1.0);

        vec3 T, alb;
        float rough;
        int compId;
        vec4 samp = furSample(p, n, dBase, hNorm, s, T, alb, rough, compId);

        if (samp.a > 0.005) {
            // Self-shadowing: deeper inside the hanging skirt or under the ventral belly is darker
            float radialDepth = (1.0 - clamp(dCurt / (s.curtainThick + 0.04), 0.0, 1.0));
            float bellyAO = mix(0.48, 1.0, smoothstep(-0.55, 0.25, p.y));
            float nDotL1 = dot(n, L1);
            float sh1 = exp(-1.55 * radialDepth * s.density) * smoothstep(-0.35, 0.35, nDotL1) * bellyAO;
            float sh2 = exp(-1.15 * radialDepth * s.density) * smoothstep(-0.40, 0.35, dot(n, L2)) * mix(0.65, 1.0, bellyAO);

            // Rim/backlit transmission strongest on sparse outer skirt strands & lower hem
            float rimScatter = smoothstep(0.25, 0.95, hNorm) * (compId == 2 ? 1.15 : 0.65);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.85, compId) * C2
                     + alb * amb * mix(0.42, 1.0, hNorm) * bellyAO;

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = (compId == 0) ? vec3(0.85, 0.78, 0.62) : (compId == 1 ? vec3(0.22, 0.52, 0.85) : vec3(0.95, 0.58, 0.15));
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 110.0, hNorm, 0.2);

            float sigmaT = samp.a * (compId == 0 ? 34.0 : (compId == 2 ? 26.0 : 32.0));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.22) : vec3(0.14, 0.12, 0.10);
        vec3 skinLit = skinCol * (C1 * max(dot(n, L1), 0.0) * 0.30 + C2 * max(dot(n, L2), 0.0) * 0.25 + amb * 0.45);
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
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);
    vec3 camPos = length(uCamPos) > 0.001 ? uCamPos : vec3(0.30, 0.14, 2.55);
    vec3 camTgt = uCamTarget;
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 35.0);

    vec3 fwd = normalize(camTgt - camPos);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd + (uv.x * right + uv.y * up) * (2.0 * tan(0.5 * fovRad)));

    FurSpec s = furSpecDefault();
    vec3 col = furRender(camPos, rd, s);
    if (uDebugMode == 0) {
        col = acesToneMap(col);
        col = pow(col, vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
