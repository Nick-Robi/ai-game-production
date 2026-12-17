#version 300 es
// Dichroic kiln-fused glass: 3D stepped kiln-fused optical glass art block and
// prism grounded on a studio bench with soft fire-slumped corners; embedded
// multi-layer thin-film interference planes produce vivid complementary color
// shifts between reflected wavelengths (magenta-gold-cyan) and transmitted
// complementary caustics cast onto the studio bench below.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;
out vec4 fragColor;

const float PI  = 3.14159265;
const float TAU = 6.28318530;
const float FAR = 18.0;
const float IOR_GLASS = 1.52;
const float IOR_FILM  = 2.28; // TiO2/SiO2 high-index dichroic stack

// -----------------------------------------------------------------------------
// Math & NaN-safe helpers
// -----------------------------------------------------------------------------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }

vec3 safeNorm(vec3 v) {
    float l2 = dot(v, v);
    return l2 > 1e-12 ? v * inversesqrt(l2) : vec3(0.0, 1.0, 0.0);
}

float safePow(float x, float e) {
    return pow(max(x, 1e-6), e);
}

float safeAtan(float y, float x) {
    return (abs(x) + abs(y) > 1e-6) ? atan(y, x) : 0.0;
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float hash31(vec3 p) {
    vec3 q = fract(p * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

// -----------------------------------------------------------------------------
// 3D Stepped Kiln-Fused Dichroic Glass Art Block / Prism SDF
// Strictly Lipschitz-clean rounded-box & prism stack with fire-slumped fillets.
// -----------------------------------------------------------------------------
float map(vec3 p) {
    vec3 q = p;
    q.xz = rot2(0.24) * q.xz;

    // Tier 1: Broad fire-slumped optical crystal base plinth
    float dTier1 = sdRoundBox(q - vec3(0.0, 0.115, 0.0), vec3(0.55, 0.120, 0.37), 0.046);

    // Tier 2: Offset architectural stepped middle slab fused onto base
    vec3 p2 = q - vec3(0.06, 0.275, -0.02);
    p2.xz = rot2(-0.07) * p2.xz;
    float dTier2 = sdRoundBox(p2, vec3(0.37, 0.155, 0.27), 0.042);

    // Tier 3: Crown optical prism with angled fire-polished top bevel
    vec3 p3 = q - vec3(-0.04, 0.445, -0.01);
    p3.xz = rot2(0.05) * p3.xz;
    float dCrownBox = sdRoundBox(p3, vec3(0.245, 0.175, 0.205), 0.038);
    vec3 prismN = safeNorm(vec3(0.38, 0.89, 0.25));
    float dPrismCut = dot(p3 - vec3(0.0, 0.105, 0.0), prismN);
    float dTier3 = smax(dCrownBox, dPrismCut, 0.034);

    // Smooth kiln-fused transitions between stepped layers
    float d = smin(dTier1, dTier2, 0.034);
    d = smin(d, dTier3, 0.030);

    // Subtle fire-polished thermal meniscus pillowing on upper horizontal faces
    float pillow = 0.0022 * sin(q.x * 7.0 + 0.6) * cos(q.z * 7.8 - 0.3) * smoothstep(0.08, 0.22, q.y);
    d += pillow;

    // Clean flat ground base resting stably on studio bench y = 0.0
    d = smax(d, -p.y + 0.001, 0.010);
    return d;
}

// -----------------------------------------------------------------------------
// Embedded Internal Dichroic Thin-Film Planes (encapsulated inside clear glass)
// -----------------------------------------------------------------------------
float dichroicPlane1(vec3 p) {
    vec3 q = p;
    q.xz = rot2(0.24) * q.xz;
    float wave = 0.044 * sin(q.x * 4.2 + 0.35) + 0.028 * cos(q.z * 5.0 - 0.4);
    vec3 n1 = safeNorm(vec3(-0.34, 0.78, 0.52));
    return dot(q - vec3(0.01, 0.255, 0.0), n1) - wave;
}

float dichroicPlane2(vec3 p) {
    vec3 q = p;
    q.xz = rot2(0.24) * q.xz;
    float wave = 0.018 * sin(q.x * 5.8 - q.z * 4.6 + 0.8);
    vec3 n2 = safeNorm(vec3(0.20, 0.95, -0.24));
    return dot(q - vec3(0.0, 0.172, 0.0), n2) - wave;
}

vec3 calcDichroicNormal1(vec3 p) {
    const vec2 e = vec2(0.0010, 0.0);
    return safeNorm(vec3(
        dichroicPlane1(p + e.xyy) - dichroicPlane1(p - e.xyy),
        dichroicPlane1(p + e.yxy) - dichroicPlane1(p - e.yxy),
        dichroicPlane1(p + e.yyx) - dichroicPlane1(p - e.yyx)
    ));
}

vec3 calcDichroicNormal2(vec3 p) {
    const vec2 e = vec2(0.0010, 0.0);
    return safeNorm(vec3(
        dichroicPlane2(p + e.xyy) - dichroicPlane2(p - e.xyy),
        dichroicPlane2(p + e.yxy) - dichroicPlane2(p - e.yxy),
        dichroicPlane2(p + e.yyx) - dichroicPlane2(p - e.yyx)
    ));
}

// -----------------------------------------------------------------------------
// Physically Based 6-Band Multi-Layer Thin-Film Interference
// Narrowband 4th-order dielectric stack stopband: R(lam) = sin^4(PI * opd / lam)
// Strictly energy-conserving: reflRGB + transRGB == vec3(1.0)
// Guarantees saturated jewel-tone magenta <-> gold <-> cyan reflection and
// exact complementary emerald <-> sapphire <-> ruby transmission.
// -----------------------------------------------------------------------------
float stopbandR(float opd, float lambda) {
    float s = sin(PI * opd / lambda);
    float s2 = s * s;
    return s2 * s2; // sharp stopband peak with deep zero between orders
}

void airyDichroic(float cosThetaGlass, float thicknessNm, out vec3 reflRGB, out vec3 transRGB) {
    float cG = clamp(abs(cosThetaGlass), 0.05, 1.0);
    float sinG2 = max(0.0, 1.0 - cG * cG);
    float ratio = IOR_GLASS / IOR_FILM;
    float cosFilm = sqrt(max(1e-4, 1.0 - ratio * ratio * sinG2));

    // Optical path difference in nanometers (tuned for 1st/2nd-order vivid chromaticity)
    float opd = 2.0 * IOR_FILM * thicknessNm * cosFilm;

    // 6-band visible spectrum evaluation (650, 600, 555, 515, 475, 435 nm)
    float r0 = stopbandR(opd, 650.0);
    float r1 = stopbandR(opd, 600.0);
    float r2 = stopbandR(opd, 555.0);
    float r3 = stopbandR(opd, 515.0);
    float r4 = stopbandR(opd, 475.0);
    float r5 = stopbandR(opd, 435.0);

    // Normalized RGB projection (column sums == 1.0 so R + T == 1.0 identically)
    float R = 0.56 * r0 + 0.44 * r1;
    float G = 0.20 * r1 + 0.50 * r2 + 0.30 * r3;
    float B = 0.12 * r3 + 0.46 * r4 + 0.42 * r5;

    reflRGB  = clamp(vec3(R, G, B), 0.0, 1.0);
    transRGB = clamp(vec3(1.0) - reflRGB, 0.0, 1.0);

    if (uLightMode == 1) {
        float lumR = dot(reflRGB, vec3(0.299, 0.587, 0.114));
        reflRGB  = vec3(lumR);
        transRGB = vec3(1.0 - lumR);
    }
}

// Local film optical thickness in nm: tuned so uOpen=0 spans magenta -> gold -> cyan
// across the curved embedded planes; uOpen (0..1) sweeps optical thickness & hue shift.
float filmThicknessNm(vec3 p, int layerIdx) {
    vec3 q = p;
    q.xz = rot2(0.24) * q.xz;
    float spatial = 105.0 * q.x + 60.0 * q.z + 28.0 * sin(q.x * 4.5 + q.y * 3.5);
    float openSweep = 210.0 * sat(uOpen);
    float baseNm = (layerIdx == 1) ? 248.0 : 302.0;
    return baseNm + spatial + openSweep;
}

// -----------------------------------------------------------------------------
// Raymarching & Normals (Conservative Lipschitz + Bisection Refinement)
// -----------------------------------------------------------------------------
float traceBlock(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    float tPrev = t;
    for (int i = 0; i < 180; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00035) {
            // 3-step bisection refinement for zero bevel stepping
            float a = tPrev;
            float b = t;
            for (int k = 0; k < 3; k++) {
                float m = 0.5 * (a + b);
                if (map(ro + rd * m) < 0.0) b = m;
                else a = m;
            }
            return 0.5 * (a + b);
        }
        tPrev = t;
        t += max(0.00028, d * 0.58);
        if (t > maxT) break;
    }
    return -1.0;
}

vec3 calcNormal(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * map(p + e.xyy) +
        e.yyx * map(p + e.yyx) +
        e.yxy * map(p + e.yxy) +
        e.xxx * map(p + e.xxx)
    );
}

// -----------------------------------------------------------------------------
// Studio Lighting & Dark-Field Procedural Softbox Sky (negative-fill contrast)
// -----------------------------------------------------------------------------
void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-1.9, 2.8, -1.3) - p * 0.18);
        keyCol  = vec3(1.00);
        fillDir = safeNorm(vec3(2.4, 2.0, 1.4) - p * 0.18);
        fillCol = vec3(0.32);
        rimDir  = safeNorm(vec3(0.8, 1.9, -2.8) - p * 0.18);
        rimCol  = vec3(0.38);
    } else if (uLightMode == 2) {
        keyDir  = safeNorm(vec3(-3.3, 1.05, -0.85) - p * 0.15);
        keyCol  = vec3(1.42, 1.36, 1.28);
        fillDir = safeNorm(vec3(2.4, 1.7, 1.6) - p * 0.15);
        fillCol = vec3(0.16, 0.21, 0.28);
        rimDir  = safeNorm(vec3(1.5, 1.2, -2.4) - p * 0.15);
        rimCol  = vec3(0.38, 0.42, 0.50);
    } else if (uLightMode == 3) {
        keyDir  = safeNorm(vec3(-0.35, 1.45, -3.1) - p * 0.15);
        keyCol  = vec3(1.45, 1.38, 1.28);
        fillDir = safeNorm(vec3(-2.0, 2.2, 2.0) - p * 0.15);
        fillCol = vec3(0.18, 0.22, 0.28);
        rimDir  = safeNorm(vec3(2.2, 1.3, -1.8) - p * 0.15);
        rimCol  = vec3(0.68, 0.66, 0.62);
    } else {
        keyDir  = safeNorm(vec3(-1.95, 2.65, -1.35) - p * 0.18);
        keyCol  = vec3(1.22, 1.18, 1.12);
        fillDir = safeNorm(vec3(2.5, 1.9, 1.5) - p * 0.18);
        fillCol = vec3(0.26, 0.33, 0.44);
        rimDir  = safeNorm(vec3(0.6, 2.1, -2.7) - p * 0.18);
        rimCol  = vec3(0.52, 0.52, 0.56);
    }
}

vec3 studioSky(vec3 d, vec3 p, float rough) {
    // Dark-field gallery studio cyclorama so jewel-toned dichroic reflections shine
    vec3 c = mix(vec3(0.016, 0.019, 0.025), vec3(0.095, 0.112, 0.138), smoothstep(-0.22, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.05 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.040 + rough * 0.70;

    // Crisp overhead key softbox
    float keyPanel  = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.72) - 0.56, abs(uv.y + 0.42) - 0.58));
    // Cool right rim strip
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.32) - 0.18, abs(uv.y - 0.15) - 1.25));
    // Wide negative-fill black flag directly behind the prism reflection zone
    float negFlag   = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 0.85) - 0.75, abs(uv.x + 0.05) - 1.45));
    float above = smoothstep(0.03, 0.22, a.y);

    float az = safeAtan(a.z, a.x);
    float sideStrip = exp(-sq((az + 1.10) / (0.10 + rough * 0.42))) *
                      smoothstep(-0.32, 0.05, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));
    float rimStrip  = exp(-sq((az - 2.30) / (0.14 + rough * 0.46))) *
                      smoothstep(-0.22, 0.08, a.y) * (1.0 - smoothstep(0.50, 0.84, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(1.55) : vec3(1.62, 1.58, 1.50);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.05) : vec3(1.08, 1.26, 1.52);
    vec3 sideCol = (uLightMode == 1) ? vec3(1.15) : vec3(1.22, 1.26, 1.32);
    vec3 rimCol  = (uLightMode == 1) ? vec3(0.95) : vec3(1.02, 0.96, 0.88);

    c += sideCol * sideStrip + rimCol * rimStrip;
    c = c * (1.0 - 0.88 * negFlag * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        float backBox = exp(-sq((az + 1.57) / (0.34 + rough * 0.40))) * smoothstep(-0.18, 0.35, a.y);
        c = c * 0.36 + vec3(2.10, 1.98, 1.84) * backBox;
    }
    return c;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.015);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0022, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.5, a2 * ndl / max(denom * 4.0 * (ndl + 0.12) * (ndv + 0.12), 1e-5));
}

// -----------------------------------------------------------------------------
// Studio Bench & Transmitted Complementary Dichroic Caustic
// -----------------------------------------------------------------------------
vec3 benchBaseColor(vec3 p) {
    float g1 = vnoise2(p.xz * 72.0);
    float g2 = vnoise2(p.xz * 190.0 + vec2(3.7, 2.1));
    float grain = 0.55 * g1 + 0.45 * g2;
    vec3 base = (uLightMode == 1) ? vec3(0.18) : vec3(0.125, 0.130, 0.140);
    return base * (0.94 + 0.10 * grain);
}

vec3 evalBenchCaustic(vec3 fp, vec3 keyDir) {
    vec3 oc = fp - vec3(0.0, 0.30, 0.0);
    float b = dot(oc, keyDir);
    float c = dot(oc, oc) - 0.82 * 0.82;
    if (c > 0.0 && b > 0.0) return vec3(1.0);
    if (b * b - c < 0.0) return vec3(1.0);

    // Conservative raymarch toward key light with bisection hit refinement
    float tHit = -1.0;
    float t = 0.01;
    float tPrev = t;
    float minD = 1e4;
    for (int i = 0; i < 64; i++) {
        float d = map(fp + keyDir * t);
        minD = min(minD, d);
        if (d < 0.0010) {
            float a = tPrev;
            float hi = t;
            for (int k = 0; k < 3; k++) {
                float m = 0.5 * (a + hi);
                if (map(fp + keyDir * m) < 0.0) hi = m;
                else a = m;
            }
            tHit = 0.5 * (a + hi);
            break;
        }
        tPrev = t;
        t += clamp(d * 0.62, 0.005, 0.14);
        if (t > 2.4) break;
    }

    if (tHit < 0.0) {
        float soft = smoothstep(0.0, 0.055, minD);
        return vec3(mix(0.80, 1.0, soft));
    }

    vec3 pIn = fp + keyDir * tHit;
    vec3 nIn = calcNormal(pIn, 0.0020);
    vec3 lightIn = refract(-keyDir, nIn, 1.0 / IOR_GLASS);
    if (dot(lightIn, lightIn) < 1e-5) lightIn = -keyDir;

    vec3 transTotal = vec3(1.0);
    float prevF1 = dichroicPlane1(pIn);
    float prevF2 = dichroicPlane2(pIn);
    float pathGlass = 0.0;
    float causticFocus = 0.0;
    vec3 pCur = pIn + keyDir * 0.012;
    vec3 pPrev = pIn;
    bool hitAnyPlane = false;

    for (int i = 0; i < 36; i++) {
        float d = map(pCur);
        if (d > 0.003 && i > 0) break;
        pathGlass += 0.020;

        float f1 = dichroicPlane1(pCur);
        if (prevF1 * f1 <= 0.0 && d < -0.018) {
            float frac = clamp(abs(prevF1) / max(abs(prevF1) + abs(f1), 1e-5), 0.0, 1.0);
            vec3 pCross = mix(pPrev, pCur, frac);
            vec3 n1 = calcDichroicNormal1(pCross);
            float cosT = abs(dot(lightIn, n1));
            vec3 r1, t1;
            airyDichroic(cosT, filmThicknessNm(pCross, 1), r1, t1);
            // Vivid complementary spectral transmission onto the studio bench
            transTotal *= mix(vec3(0.08), t1 * 1.65, 0.96);
            causticFocus += 0.85;
            hitAnyPlane = true;
        }
        prevF1 = f1;

        float f2 = dichroicPlane2(pCur);
        if (prevF2 * f2 <= 0.0 && d < -0.022) {
            float frac = clamp(abs(prevF2) / max(abs(prevF2) + abs(f2), 1e-5), 0.0, 1.0);
            vec3 pCross = mix(pPrev, pCur, frac);
            vec3 n2 = calcDichroicNormal2(pCross);
            float cosT = abs(dot(lightIn, n2));
            vec3 r2, t2;
            airyDichroic(cosT, filmThicknessNm(pCross, 2), r2, t2);
            transTotal *= mix(vec3(0.12), t2 * 1.50, 0.88);
            causticFocus += 0.55;
            hitAnyPlane = true;
        }
        prevF2 = f2;

        pPrev = pCur;
        pCur += keyDir * 0.020;
    }

    vec3 nOut = calcNormal(pCur, 0.0025);
    float bend = length(cross(nIn, nOut));
    float curvedLens = smoothstep(0.06, 0.82, bend) * 1.30 + 0.30 * abs(nIn.y - nOut.y);

    vec3 glassAbs = exp(-vec3(0.24, 0.12, 0.16) * pathGlass);
    float focusGain = (hitAnyPlane ? 0.85 : 0.45) + 1.15 * curvedLens + 0.48 * causticFocus;

    vec3 caustic = transTotal * glassAbs * focusGain;
    return clamp(caustic, vec3(0.10), vec3(2.40));
}

vec3 shadeBench(vec3 fp, vec3 rd, float floorT) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec3 caustic = evalBenchCaustic(fp, keyDir);

    float dBase = map(fp + vec3(0.0, 0.012, 0.0));
    float contactAO = smoothstep(-0.01, 0.20, dBase);
    contactAO = mix(0.22, 1.0, contactAO);

    float vig = 0.42 + 0.62 * exp(-0.15 * dot(fp.xz - vec2(0.06, 0.08), fp.xz - vec2(0.06, 0.08)));
    vec3 bCol = benchBaseColor(fp);

    vec3 lit = bCol * vig * (
        0.22 * contactAO +
        0.92 * max(keyDir.y, 0.0) * keyCol * caustic * (0.40 + 0.60 * contactAO) +
        0.22 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    float ndv = sat(-rd.y);
    float F = 0.02 + 0.14 * safePow(1.0 - ndv, 4.0);
    lit += F * studioSky(reflect(rd, vec3(0.0, 1.0, 0.0)), fp, 0.62) * 0.16 * contactAO * vig;

    float fog = smoothstep(3.8, 13.5, floorT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.09) : vec3(0.052, 0.058, 0.068);
    return mix(max(vec3(0.0), lit), bgCol, fog);
}

// -----------------------------------------------------------------------------
// Trapped Kiln-Fusion Seed Micro-Bubbles
// -----------------------------------------------------------------------------
float evalKilnBubble(vec3 p) {
    if (abs(p.y - 0.180) > 0.052) return 1.0;
    vec3 cell = floor(p * 26.0);
    float h = hash31(cell);
    if (h < 0.87) return 1.0;
    vec3 offset = vec3(hash31(cell + 1.7), hash31(cell + 5.3), hash31(cell + 9.1));
    vec3 center = (cell + 0.25 + 0.50 * offset) / 26.0;
    float radius = mix(0.0020, 0.0044, hash31(cell + 13.7));
    return length(p - center) - radius;
}

// -----------------------------------------------------------------------------
// Physically Based Kiln-Fused Dichroic Glass Shading
// Bisection-refined exit & dichroic plane intersections (zero zebra-banding),
// vivid jewel-tone magenta-gold-cyan reflections + exact complementary
// transmission through crystal-clear kiln-fused glass.
// -----------------------------------------------------------------------------
vec3 shadeDichroicGlass(vec3 pHit, vec3 nHit, vec3 rd, float pxSize, float fwHint) {
    vec3 v = -rd;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(pHit, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float aaScale = clamp(fwHint, pxSize * 0.5, pxSize * 3.5);
    float microFade = 1.0 - smoothstep(0.0010, 0.0070, aaScale);

    float ripple = sin(pHit.x * 52.0 + pHit.z * 46.0) * cos(pHit.y * 58.0);
    vec3 nSurf = safeNorm(nHit + vec3(0.003, 0.0015, -0.003) * ripple * microFade);

    float ndv = sat(dot(nSurf, v));
    float F0 = 0.043;
    float F = F0 + (1.0 - F0) * safePow(1.0 - ndv, 5.0);

    vec3 reflDir = reflect(rd, nSurf);
    vec3 reflEnv = studioSky(reflDir, pHit, 0.028);
    vec3 surfSpec = (
        keyCol  * ggxSpec(nSurf, v, keyDir,  0.026) +
        fillCol * ggxSpec(nSurf, v, fillDir, 0.034) * 0.70 +
        rimCol  * ggxSpec(nSurf, v, rimDir,  0.030) * 0.85
    );
    vec3 outerRefl = reflEnv + surfSpec;

    vec3 rdIn = refract(rd, nSurf, 1.0 / IOR_GLASS);
    if (dot(rdIn, rdIn) < 1e-6) rdIn = reflDir;

    vec3 sigmaGlass = (uLightMode == 1) ? vec3(0.32) : vec3(0.34, 0.16, 0.20);

    vec3 pos = pHit + rdIn * 0.003;
    vec3 posPrev = pos;
    vec3 throughput = vec3(1.0);
    vec3 accumDichro = vec3(0.0);
    float totalGlassDist = 0.0;
    float prevF1 = dichroicPlane1(pos);
    float prevF2 = dichroicPlane2(pos);
    bool hitFilm1 = false;
    bool hitFilm2 = false;
    bool exited = false;
    int tirBounces = 0;

    const int INT_STEPS = 96;
    float stepLen = 0.006;

    for (int i = 0; i < INT_STEPS; i++) {
        float dBlock = map(pos);

        if (dBlock > 0.0 && i > 0) {
            // 5-step bisection refinement on the exact glass exit surface
            vec3 a = posPrev;
            vec3 b = pos;
            for (int k = 0; k < 5; k++) {
                vec3 mid = 0.5 * (a + b);
                if (map(mid) > 0.0) b = mid;
                else a = mid;
            }
            pos = 0.5 * (a + b);

            vec3 nExit = calcNormal(pos, 0.0010);
            if (dot(nExit, rdIn) < 0.0) nExit = -nExit;

            vec3 rdOut = refract(rdIn, -nExit, IOR_GLASS);
            if (dot(rdOut, rdOut) < 1e-6 && tirBounces < 1) {
                // Smooth internal TIR prism reflection!
                rdIn = reflect(rdIn, -nExit);
                pos -= nExit * 0.0035;
                posPrev = pos;
                tirBounces++;
                prevF1 = dichroicPlane1(pos);
                prevF2 = dichroicPlane2(pos);
                hitFilm1 = false;
                hitFilm2 = false;
                continue;
            } else {
                exited = true;
                break;
            }
        }

        totalGlassDist += stepLen;

        // --- Embedded Dichroic Thin-Film Plane 1 (Primary Diagonal Ribbon) ---
        float f1 = dichroicPlane1(pos);
        if (!hitFilm1 && prevF1 * f1 <= 0.0 && dBlock < -0.022) {
            hitFilm1 = true;
            // 4-step bisection onto the exact curved dichroic plane
            vec3 a = posPrev;
            vec3 b = pos;
            float fa = prevF1;
            for (int k = 0; k < 4; k++) {
                vec3 mid = 0.5 * (a + b);
                float fm = dichroicPlane1(mid);
                if (fa * fm <= 0.0) b = mid;
                else { a = mid; fa = fm; }
            }
            vec3 pFilm = 0.5 * (a + b);

            vec3 nFilm = calcDichroicNormal1(pFilm);
            if (dot(nFilm, rdIn) > 0.0) nFilm = -nFilm;

            float cosInc = clamp(-dot(rdIn, nFilm), 0.05, 1.0);
            vec3 R_d, T_d;
            airyDichroic(cosInc, filmThicknessNm(pFilm, 1), R_d, T_d);

            vec3 filmReflDir = reflect(rdIn, nFilm);
            // Balanced studio light + ambient reflection so pure R_d hue stays jewel-saturated
            vec3 filmSky = studioSky(filmReflDir, pFilm, 0.075);
            vec3 filmSpec = (
                keyCol  * ggxSpec(nFilm, -rdIn, keyDir,  0.070) * 1.15 +
                fillCol * ggxSpec(nFilm, -rdIn, fillDir, 0.085) * 0.75 +
                rimCol  * ggxSpec(nFilm, -rdIn, rimDir,  0.075) * 0.95
            );
            vec3 attenHere = exp(-sigmaGlass * totalGlassDist);
            vec3 dichroLight = clamp(filmSky * 0.85 + filmSpec + vec3(0.42), vec3(0.0), vec3(2.2));
            accumDichro += throughput * attenHere * R_d * dichroLight;

            // Remaining ray continues with exact complementary transmittance T_d!
            throughput *= mix(vec3(1.0), T_d, 0.94);
        }
        prevF1 = f1;

        // --- Embedded Dichroic Thin-Film Plane 2 (Stepped Fusion Seam Plane) ---
        float f2 = dichroicPlane2(pos);
        if (!hitFilm2 && prevF2 * f2 <= 0.0 && dBlock < -0.026) {
            hitFilm2 = true;
            vec3 a = posPrev;
            vec3 b = pos;
            float fa = prevF2;
            for (int k = 0; k < 4; k++) {
                vec3 mid = 0.5 * (a + b);
                float fm = dichroicPlane2(mid);
                if (fa * fm <= 0.0) b = mid;
                else { a = mid; fa = fm; }
            }
            vec3 pFilm = 0.5 * (a + b);

            vec3 nFilm = calcDichroicNormal2(pFilm);
            if (dot(nFilm, rdIn) > 0.0) nFilm = -nFilm;

            float cosInc = clamp(-dot(rdIn, nFilm), 0.05, 1.0);
            vec3 R_d, T_d;
            airyDichroic(cosInc, filmThicknessNm(pFilm, 2), R_d, T_d);

            vec3 filmReflDir = reflect(rdIn, nFilm);
            vec3 filmSky = studioSky(filmReflDir, pFilm, 0.085);
            vec3 filmSpec = (
                keyCol * ggxSpec(nFilm, -rdIn, keyDir, 0.080) * 0.95 +
                rimCol * ggxSpec(nFilm, -rdIn, rimDir, 0.085) * 0.85
            );
            vec3 attenHere = exp(-sigmaGlass * totalGlassDist);
            vec3 dichroLight = clamp(filmSky * 0.78 + filmSpec + vec3(0.36), vec3(0.0), vec3(1.9));
            accumDichro += throughput * attenHere * R_d * dichroLight * 0.86;
            throughput *= mix(vec3(1.0), T_d, 0.88);
        }
        prevF2 = f2;

        // --- Trapped Kiln-Fusion Seed Micro-Bubbles ---
        if (microFade > 0.15 && dBlock < -0.03) {
            float dBub = evalKilnBubble(pos);
            if (dBub < 0.0016) {
                vec3 attenHere = exp(-sigmaGlass * totalGlassDist);
                accumDichro += throughput * attenHere * vec3(1.05, 1.08, 1.12) * 0.35 * microFade;
            }
        }

        // Conservative sphere-traced internal step (prevents overshoot & zebra banding)
        float nearPlane = min(abs(f1), abs(f2));
        float safeBound = max(0.0022, abs(dBlock) * 0.52);
        stepLen = clamp(min(safeBound, nearPlane * 0.55), 0.0022, 0.014);
        posPrev = pos;
        pos += rdIn * stepLen;
    }

    vec3 attenTotal = exp(-sigmaGlass * totalGlassDist);
    vec3 bgCol = vec3(0.0);

    if (exited) {
        vec3 nExit = calcNormal(pos, 0.0010);
        if (dot(nExit, rdIn) < 0.0) nExit = -nExit;

        vec3 rdOut = refract(rdIn, -nExit, IOR_GLASS);
        if (dot(rdOut, rdOut) < 1e-6) {
            bgCol = studioSky(reflect(rdIn, -nExit), pos, 0.06) * 0.90;
        } else {
            float cosOut = sat(dot(-rdIn, nExit));
            float Fout = F0 + (1.0 - F0) * safePow(1.0 - cosOut, 5.0);
            float floorT = (rdOut.y < -0.001) ? min(FAR, -pos.y / rdOut.y) : FAR;
            vec3 behind;
            if (floorT < FAR) {
                behind = shadeBench(pos + rdOut * floorT, rdOut, floorT);
            } else {
                behind = studioSky(rdOut, pos, 0.12) * ((uLightMode == 3) ? 0.88 : 0.42);
            }
            vec3 intRefl = studioSky(reflect(rdIn, -nExit), pos, 0.06);
            bgCol = mix(behind, intRefl, Fout);
        }
    } else {
        bgCol = studioSky(rdIn, pos, 0.08) * 0.65;
    }

    vec3 refracted = accumDichro + throughput * attenTotal * bgCol;
    // Single energy-conserving Fresnel blend (no double-counted outer specular)
    vec3 finalCol = mix(refracted, outerRefl, F);

    if (uLightMode == 1) {
        float lum = dot(finalCol, vec3(0.299, 0.587, 0.114));
        finalCol = vec3(lum);
    }
    return max(vec3(0.0), finalCol);
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping with Soft Highlight Rolloff (0.0% clipping)
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    x = x / (1.0 + x * 0.08);
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera & Per-Sample Render
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.055 * sin(uTime * 0.65);
    if (uCamMode == 1) {
        ro = vec3(0.32 + sway * 0.4, 0.78, 0.96);
        ta = vec3(0.02, 0.28, 0.00);
        focal = 4.25;
    } else {
        ro = vec3(0.42 + sway, 1.46, 2.08);
        ta = vec3(0.08, 0.24, 0.10);
        focal = 2.55;
    }
}

vec3 renderSample(vec2 offset, float fwHint) {
    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 fwd = safeNorm(ta - ro);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float floorT = (rd.y < -0.001) ? min(FAR, -ro.y / rd.y) : FAR;
    float t = traceBlock(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        vec3 n = calcNormal(p, clamp(pxSize * 0.70, 0.00045, 0.0018));
        return shadeDichroicGlass(p, n, rd, pxSize, fwHint);
    }

    if (floorT >= FAR) {
        return studioSky(rd, vec3(0.0), 0.72) * 0.22;
    }

    return shadeBench(ro + rd * floorT, rd, floorT);
}

void main() {
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 1.00);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
