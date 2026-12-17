#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-01-zebra-flank
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 01 · zebraFlank — Plains zebra (Equus quagga) mid-flank coat
// =============================================================================
// Anatomical grounding:
//   - Species / region: Plains zebra (Equus quagga), mid-flank over barrel/ribs.
//   - Primary sources:
//     * Cobb & Cobb (2019), "Do zebra stripes influence thermoregulation?",
//       J. Nat. Hist. https://doi.org/10.1080/00222933.2019.1607600
//       (short ~5-10 mm flat-lying flank pelage; differential black/white hair
//       micro-elevation & cuticle luster).
//     * Caro (2016), "Zebra Stripes", Univ. Chicago Press
//       https://doi.org/10.7208/chicago/9780226411156.001.0001
//       (vertical-to-oblique flank stripe tapering and follicle-level pigment).
//   - Rendering references:
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//     * Kajiya & Kay (1989), SIGGRAPH https://doi.org/10.1145/74333.74361
//
// Artistic approximations (flagged explicitly):
//   - Body form is an idealized curved flank barrel section resting in a studio
//     cyclorama rather than a full quadruped mesh.
//   - Fibre scale is enlarged ~2.5x relative to real ~45 um hair diameter so
//     individual strand texture resolves cleanly at hero & close-up framing.
//
// Geometry & coverage method:
//   - Continuous 3D ray-stepped volumetric fur shell over an exact curved flank
//     SDF (`furBaseSDF`). No discrete polygon shells (eliminates layer banding
//     and edge-on collapse) and no 2D polar/cylindrical UV seams: both stripes
//     and follicles are evaluated in seam-free 3D space at the back-traced skin
//     root `pRoot`, guaranteeing follicle-registered feathered stripe edges.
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
//   uResolution (vec2), uCamPos/uCamTarget (vec3), uCamFov (float, deg)
//   uLightMode (int)    0=Hero studio, 1=Neutral comparable, 2=Grazing, 3=Backlight
//   uColorMode (int)    0=Natural stripes, 1=Neutral grayscale, 2=Uniform coat test
//   uDensity (float)    [0.35, 2.0] default 1.0
//   uLength (float)     [0.35, 2.0] default 1.0
//   uModeParam (float)  [0.0, 1.0]  0=crisp stripes, 1=adds subtle shadow stripes
//   uSeed (float)       stable disorder seed
//   uDebugMode (int)    0=Beauty, 1=Tangent/Normal, 2=Stripe Root ID, 3=Steps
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
    float furHeight;
    float layRatio;
    float strandFreq;
    float density;
    float beta;
    float cuticleTilt;
    float seed;
    int   colorMode;
    int   lightMode;
    float modeParam;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.furHeight   = 0.030 * lenMul;
    s.layRatio    = 2.85;
    s.strandFreq  = 64.0 * pow(denMul, 0.35);
    s.density     = denMul;
    s.beta        = 0.115;
    s.cuticleTilt = 0.052;
    s.seed        = uSeed;
    s.colorMode   = uColorMode;
    s.lightMode   = uLightMode;
    s.modeParam   = clamp(uModeParam, 0.0, 1.0);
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
    return mix(
        mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x),
            mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
        mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x),
            mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y),
        f.z);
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

// ------------------------------------------------------------------ anatomical base form
float furBaseSDF(vec3 p, FurSpec s) {
    // Anatomical equine barrel / mid-flank section: smooth curved torso saddle
    // with gentle dorsal arch and subtle ribcage undulation.
    vec3 q = p;
    q.y -= 0.055 * (1.0 - q.x * q.x);
    vec3 r = vec3(0.86, 0.52, 0.46);
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    float dEll = k0 * (k0 - 1.0) / max(k1, 1e-4);
    float ribs = 0.004 * sin(q.x * 17.0 + q.y * 2.2) * exp(-q.y * q.y * 5.0);
    return dEll - ribs;
}

float furOuterBound(vec3 p, FurSpec s) {
    return furBaseSDF(p, s) - s.furHeight * 1.12;
}

vec3 baseNormal(vec3 p, FurSpec s) {
    vec2 e = vec2(1.5e-3, -1.5e-3);
    return normalize(
        e.xyy * furBaseSDF(p + e.xyy, s) +
        e.yyx * furBaseSDF(p + e.yyx, s) +
        e.yxy * furBaseSDF(p + e.yxy, s) +
        e.xxx * furBaseSDF(p + e.xxx, s)
    );
}

// ------------------------------------------------------------------ regional flow field
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    float whorl = 0.20 * sin(p.x * 2.2 - p.y * 1.5 + s.seed * 1.7);
    vec3 desired = normalize(vec3(0.84, -0.50 + whorl * 0.28, -0.15 * p.x));
    vec3 t = desired - n * dot(desired, n);
    float tl = length(t);
    if (tl < 1e-4) t = normalize(cross(n, vec3(0.0, 1.0, 0.0)));
    else t /= tl;
    return t;
}

// Seam-free 3D follicle-registered zebra stripe pattern evaluated at skin root pRoot
float zebraStripeAtRoot(vec3 pRoot, FurSpec s) {
    float warp = 0.16 * (fbm3(pRoot * 2.6 + vec3(s.seed, 1.3, 2.7)) - 0.5);
    float hipTilt = smoothstep(0.05, 0.72, pRoot.x) * 0.55 * pRoot.y;
    float phase = (pRoot.x * 4.6 + hipTilt + warp * 2.8) * PI;
    float forkZone = exp(-pow((pRoot.x - 0.10) * 3.8, 2.0)) * smoothstep(-0.08, 0.36, pRoot.y);
    phase += forkZone * 1.15 * sin(pRoot.y * 5.5 + 0.4);
    float wave = sin(phase);
    float bias = mix(-0.08, 0.08, smoothstep(-0.42, 0.42, pRoot.y));
    float stripe = smoothstep(-0.18 + bias, 0.18 + bias, wave);
    float shadowStripe = s.modeParam * 0.38 * smoothstep(0.55, 0.95, -sin(phase * 2.0)) * (1.0 - stripe);
    return clamp(stripe + shadowStripe, 0.0, 1.0);
}

// Seam-free 3D jittered fibre lattice (distance measured perpendicular to hair normal)
void nearestStrand3D(vec3 uvw, vec3 n, float jitter, out float dist, out vec3 cellRnd) {
    vec3 i = floor(uvw), f = uvw - i;
    float md = 8.0;
    vec3 bestR = vec3(0.5);
    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 g = vec3(float(x), float(y), float(z));
                vec3 r = hash33(i + g);
                vec3 d = g + 0.5 + jitter * (r - 0.5) - f;
                vec3 dt = d - n * dot(d, n);
                float l2 = dot(dt, dt) + 0.25 * dot(d, n) * dot(d, n);
                if (l2 < md) {
                    md = l2;
                    bestR = r;
                }
            }
        }
    }
    dist = sqrt(md);
    cellRnd = bestR;
}

// ------------------------------------------------------------------ procedural fur sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 flow = furFlowDir(p, n, s);
    vec3 bitan = normalize(cross(n, flow));

    // Back-trace curved hair shaft to its exact skin follicle root
    float curveBack = h * s.layRatio * (0.62 + 0.38 * hNorm);
    vec3 pRoot = p - flow * curveBack;

    // Stripe pigment locked to follicle root (Cobb & Cobb 2019; Caro 2016)
    float stripeMask = zebraStripeAtRoot(pRoot, s);
    float heightVar = 1.0 + 0.06 * stripeMask;

    // Seam-free 3D follicle lattice
    vec3 uvw = pRoot * s.strandFreq;
    uvw += 0.22 * (vnoise3(pRoot * 16.0 + s.seed) - 0.5) * bitan;

    float d1; vec3 rnd1;
    nearestStrand3D(uvw, n, 0.80, d1, rnd1);

    float len1 = (0.72 + 0.34 * rnd1.x) * heightVar;
    float rad1 = mix(0.52, 0.07, clamp(hNorm / max(len1, 0.05), 0.0, 1.0));
    float occ1 = (hNorm < len1) ? smoothstep(rad1 + 0.16, rad1 - 0.10, d1) : 0.0;

    // Secondary fine micro-strand modulation for dense equine coat packing
    float micro = vnoise3((pRoot - flow * h * 0.8) * (s.strandFreq * 1.85) + vec3(7.1, 3.3, 5.9));
    float occ2 = smoothstep(0.32, 0.78, micro) * smoothstep(1.0, 0.25, hNorm) * 0.82;

    float basePack = smoothstep(0.42, 0.04, hNorm) * 0.85;
    float density = clamp(max(max(occ1, occ2), basePack), 0.0, 1.0);
    density *= smoothstep(1.02, 0.82, hNorm);
    density *= clamp(s.density, 0.35, 2.0);

    float lift = mix(0.38, 0.13, hNorm);
    tangent = normalize(flow + n * lift + bitan * ((rnd1.y - 0.5) * 0.14));

    float hairTone = mix(rnd1.z, micro, 0.45);
    if (s.colorMode == 1) {
        float v = mix(0.36, 0.56, hairTone) * mix(0.74, 1.04, hNorm);
        albedo = vec3(v);
        rough = s.beta;
        compId = 0;
    } else if (s.colorMode == 2) {
        vec3 baseU = mix(vec3(0.32, 0.27, 0.22), vec3(0.46, 0.40, 0.34), hairTone);
        albedo = baseU * mix(0.76, 1.05, hNorm);
        rough = s.beta;
        compId = 0;
    } else {
        vec3 darkCol  = mix(vec3(0.028, 0.025, 0.023), vec3(0.055, 0.046, 0.040), hairTone);
        vec3 lightCol = mix(vec3(0.70, 0.67, 0.61), vec3(0.84, 0.81, 0.75), hairTone);
        albedo = mix(lightCol, darkCol, stripeMask);
        albedo *= mix(0.72, 1.02, hNorm);
        rough = mix(s.beta * 1.08, s.beta * 0.86, stripeMask);
        compId = stripeMask > 0.5 ? 1 : 0;
    }

    return vec4(albedo, density);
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

    float F = 0.046 + 0.954 * pow(clamp(1.0 - cd * chalf, 0.0, 1.0), 5.0);
    vec3 sigma = fibrePigment(albedo, rough);
    float ct = sqrt(max(1.0 - (1.0 - cd * cd) / 2.4, 0.22));
    vec3 A1 = exp(-sigma * (0.85 + 0.35 * chalf * chalf) / ct);

    float tilt = 0.052;
    vec3 R = vec3(F * 0.30 * chalf * gaussLobe(th + 2.0 * tilt, rough)) * norm;
    float nTT = exp(-8.0 * chalf * chalf) * 0.45 + pow(shalf, 16.0) * 0.7;
    vec3 TT = (1.0 - F) * (1.0 - F) * A1 * sqrt(A1) * 0.35 * nTT * gaussLobe(th - tilt, 0.6 * rough + 0.04) * norm;
    vec3 TRT = (1.0 - F) * (1.0 - F) * 0.14 * A1 * A1 * (0.4 + 0.6 * chalf) * gaussLobe(th - 3.0 * tilt, 2.0 * rough) * norm;

    float nl = clamp((dot(N, L) + 0.35) / 1.35, 0.0, 1.0);
    vec3 diff = albedo * (0.55 * nl + 0.45 * cI * nl) * 0.85;

    vec3 spec = clamp(R * 1.45 + TRT, 0.0, 1.95) * 0.65;
    vec3 trans = clamp(TT, 0.0, 1.2) * scatter;

    return (diff * shadow + spec * shadow + trans);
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
        C1 = vec3(2.10, 2.02, 1.90);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.22, 0.24, 0.28);
        amb = vec3(0.10);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.22, 0.48, -0.88));
        C1 = vec3(2.35, 2.25, 2.10);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.32, 0.34, 0.38);
        amb = vec3(0.11);
    } else {
        L1 = normalize(vec3(0.62, 0.74, 0.58));
        C1 = vec3(1.68, 1.60, 1.48);
        L2 = normalize(vec3(-0.72, 0.38, -0.58));
        C2 = vec3(0.58, 0.64, 0.74);
        amb = vec3(0.20, 0.21, 0.23);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.20, 0.20, 0.21), vec3(0.32, 0.33, 0.35), smoothstep(0.25, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.64 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.48 * exp(-r2 * 1.25);
            vec3 flr = vec3(0.24, 0.235, 0.225) * sh;
            float fog = exp(-tf * 0.14);
            return mix(sky, flr, fog);
        }
    }
    return sky;
}

// ------------------------------------------------------------------ main volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    float bRad = 1.12 + s.furHeight;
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
        if (d < 0.0015) { hitEnv = true; break; }
        t += max(d * 0.85, 0.004);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 17.0);
    float stepBase = clamp(s.furHeight / 20.0, 0.0014, 0.005);
    t += jitter * stepBase;

    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 64; i++) {
        volSteps = i;
        if (trans < 0.015 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);

        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }
        if (dBase > s.furHeight * 1.15) {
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
            float bodyVis1 = smoothstep(-0.22, 0.25, nDotL1);
            float sh1 = exp(-1.65 * selfDepth / max(0.30, nDotL1 + 0.35)) * bodyVis1;
            float sh2 = exp(-1.25 * selfDepth) * smoothstep(-0.30, 0.35, dot(n, L2));

            float rimScatter = smoothstep(0.35, 0.95, hNorm) * (1.0 - 0.65 * selfDepth);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.5, compId) * C2
                     + alb * amb * mix(0.45, 1.0, hNorm);

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 1 ? vec3(0.85, 0.25, 0.15) : vec3(0.20, 0.65, 0.85);
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 64.0, hNorm, 0.2);

            float sigmaT = samp.a * 52.0 * (0.030 / max(s.furHeight, 0.010));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.01) {
        vec3 n = baseNormal(skinPos, s);
        float st = zebraStripeAtRoot(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.22)
                     : (s.colorMode == 2) ? vec3(0.18, 0.15, 0.12)
                     : mix(vec3(0.28, 0.25, 0.23), vec3(0.03, 0.028, 0.026), st);
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.35 + C2 * nl2 * 0.30 + amb * 0.45);
        if (uDebugMode == 1) skinLit = n * 0.5 + 0.5;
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

    vec3 ro = (dot(uCamPos, uCamPos) > 1e-4) ? uCamPos : vec3(0.42, 0.48, 2.55);
    vec3 ta = uCamTarget;
    float fov = (uCamFov > 1.0) ? uCamFov : 34.0;

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(rt * uv.x + up * uv.y + fw * fl);

    FurSpec s = furSpecDefault();
    vec3 col = furRender(ro, rd, s);

    if (uDebugMode == 0) {
        col = acesToneMap(col);
        col = pow(max(col, 0.0), vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
