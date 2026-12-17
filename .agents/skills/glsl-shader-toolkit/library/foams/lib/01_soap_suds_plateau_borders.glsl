#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265359;

// -----------------------------------------------------------------------------
// Hash & Noise Utilities
// -----------------------------------------------------------------------------

vec3 hash33(vec3 p) {
    p = vec3(
        dot(p, vec3(127.1, 311.7, 74.7)),
        dot(p, vec3(269.5, 183.3, 246.1)),
        dot(p, vec3(113.5, 271.9, 124.6))
    );
    return fract(sin(p) * 43758.5453123);
}

float hash31(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i + vec2(0.0, 0.0));
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);

    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));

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
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.02 + vec3(13.7, 29.3, 7.9);
        a *= 0.5;
    }
    return v;
}

// Crisp polynomial smooth-min for wet 120-degree Plateau meniscus fillets
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Macro Foam Mound Envelope & Multi-Scale Laguerre/Voronoi Soap Suds SDF
// -----------------------------------------------------------------------------

// Compact organic mound envelope resting cleanly on y = 0
float moundEnvelope(vec3 p) {
    vec3 q1 = (p - vec3(-0.02, 0.10, 0.02)) / vec3(0.86, 0.68, 0.82);
    float d1 = (length(q1) - 1.0) * 0.68;

    vec3 q2 = (p - vec3(0.42, 0.04, 0.24)) / vec3(0.56, 0.42, 0.52);
    float d2 = (length(q2) - 1.0) * 0.42;

    vec3 q3 = (p - vec3(-0.44, 0.06, -0.20)) / vec3(0.54, 0.44, 0.50);
    float d3 = (length(q3) - 1.0) * 0.44;

    vec3 q4 = (p - vec3(0.05, 0.42, -0.04)) / vec3(0.44, 0.38, 0.42);
    float d4 = (length(q4) - 1.0) * 0.38;

    float d = smin(d1, d2, 0.28);
    d = smin(d, d3, 0.28);
    d = smin(d, d4, 0.24);
    return d;
}

struct FoamData {
    float dist;
    float d1;
    float d2;
    float d3;
    vec3 cellCenter;
    float cellRadius;
    float cellId;
};

// Evaluate packed Laguerre-sphere bubbles on a jittered 3D lattice.
// Uses pure spherical bubbles + tight meniscus fillet so every cap is a taut
// spherical dome meeting neighbors at crisp ~120-degree Plateau borders.
void evalBubbleLayer(
    vec3 p,
    float cellSize,
    float minRadFrac,
    float maxRadFrac,
    float envMin,
    float envMax,
    float minY,
    float maxY,
    float plateauK,
    float layerSeed,
    inout float dUnion,
    inout FoamData info,
    bool collectInfo
) {
    vec3 sp = p / cellSize;
    vec3 ip = floor(sp);

    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 cell = ip + vec3(float(x), float(y), float(z));
                vec3 rnd = hash33(cell + vec3(layerSeed * 19.37, layerSeed * 7.13, layerSeed * 31.11));

                // Jittered bubble center strictly inside cell (no 3x3x3 neighbor wrap seams)
                vec3 center = (cell + 0.20 + 0.60 * rnd) * cellSize;

                if (center.y < minY || center.y > maxY) continue;

                float env = moundEnvelope(center);
                if (env < envMin || env > envMax) continue;

                // Pure spherical radius (taut surface-tension dome profile, zero conical peaks)
                float radFrac = mix(minRadFrac, maxRadFrac, fract(rnd.x * 3.71 + rnd.y * 2.13));
                float r = cellSize * radFrac;

                float dSphere = length(p - center) - r;

                // Crisp concave wet Plateau meniscus junction
                dUnion = smin(dUnion, dSphere, plateauK);

                if (collectInfo) {
                    if (dSphere < info.d1) {
                        info.d3 = info.d2;
                        info.d2 = info.d1;
                        info.d1 = dSphere;
                        info.cellCenter = center;
                        info.cellRadius = r;
                        info.cellId = hash31(cell + vec3(layerSeed * 11.7));
                    } else if (dSphere < info.d2) {
                        info.d3 = info.d2;
                        info.d2 = dSphere;
                    } else if (dSphere < info.d3) {
                        info.d3 = dSphere;
                    }
                }
            }
        }
    }
}

// Fast hero SDF for raymarching, normals, and soft shadows (zero spatial cutoffs)
float mapHero(vec3 p) {
    // Generous conservative bounding sphere skip for empty space
    float dBound = length(p - vec3(0.0, 0.36, 0.0)) - 1.55;
    if (dBound > 0.30) return dBound;

    float openVal = clamp(uOpen, 0.0, 1.0);

    // uOpen coarsens bubbles via Ostwald ripening / coalescence
    float s1 = mix(0.32, 0.42, openVal);
    float s2 = mix(0.18, 0.23, openVal);

    float d = 1e5;
    FoamData dummy;

    // Layer 1: Hero large taut spherical bubbles across the entire mound
    evalBubbleLayer(
        p, s1, 0.62, 0.80, -10.0, 0.02,
        s1 * 0.22, 1.15,
        0.020, 1.0,
        d, dummy, false
    );

    // Layer 2: Medium interstitial suds packing the outer skirt & crevices
    evalBubbleLayer(
        p, s2, 0.58, 0.76, -0.22, 0.12,
        s2 * 0.24, 0.92,
        0.013, 2.0,
        d, dummy, false
    );

    // Layer 3: Fine micro-foam bubbles nestled around the wet base collar
    // Always evaluated safely inside the bounding sphere (no hard p.y clipping plane!)
    float s3 = 0.105;
    evalBubbleLayer(
        p, s3, 0.56, 0.74, -0.05, 0.19,
        0.035, 0.24,
        0.008, 3.0,
        d, dummy, false
    );

    // Softly seat the bottom against the slate bench plane y = 0
    d = smax(d, -p.y - 0.008, 0.018);
    return d;
}

// Full scene SDF: foam mound + dark slate studio bench (y = 0)
float map(vec3 p) {
    float dHero = mapHero(p);
    return min(dHero, p.y);
}

// Detailed Laguerre/Voronoi foam query evaluated once at hit point
FoamData queryFoam(vec3 p) {
    FoamData info;
    info.dist = 1e5;
    info.d1 = 1e5;
    info.d2 = 1e5;
    info.d3 = 1e5;
    info.cellCenter = p;
    info.cellRadius = 0.2;
    info.cellId = 0.5;

    float openVal = clamp(uOpen, 0.0, 1.0);
    float s1 = mix(0.32, 0.42, openVal);
    float s2 = mix(0.18, 0.23, openVal);

    float d = 1e5;
    evalBubbleLayer(
        p, s1, 0.62, 0.80, -10.0, 0.02,
        s1 * 0.22, 1.15,
        0.020, 1.0,
        d, info, true
    );
    evalBubbleLayer(
        p, s2, 0.58, 0.76, -0.22, 0.12,
        s2 * 0.24, 0.92,
        0.013, 2.0,
        d, info, true
    );
    float s3 = 0.105;
    evalBubbleLayer(
        p, s3, 0.56, 0.74, -0.05, 0.19,
        0.035, 0.24,
        0.008, 3.0,
        d, info, true
    );
    info.dist = smax(d, -p.y - 0.008, 0.018);
    return info;
}

// -----------------------------------------------------------------------------
// Normals, Soft Shadows & Ambient Occlusion
// -----------------------------------------------------------------------------

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0010;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Rule (3): Clean res = min(res, k*h/t) hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 p, vec3 N, vec3 L, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 6.0) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.022 + 0.068 * float(i);
        float d = map(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.1 * occ, 0.10, 1.0);
}

// -----------------------------------------------------------------------------
// Airy Thin-Film Soap Iridescence (Spectral 5-Band Evaluation)
// -----------------------------------------------------------------------------

float fresnelSchlick(float cosTheta, float f0) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// Airy reflectance of a thin soap film (n = 1.333) in air at wavelength lambdaNm
float airyReflectance(float dNm, float cosThetaT, float R0, float lambdaNm) {
    float delta = (4.0 * PI * 1.333 * dNm * cosThetaT) / lambdaNm;
    float s = sin(0.5 * delta);
    float s2 = s * s;
    float oneMinusR = 1.0 - R0;
    return (4.0 * R0 * s2) / (oneMinusR * oneMinusR + 4.0 * R0 * s2);
}

// 5-wavelength spectral Airy interference mapped to vivid physical linear RGB
vec3 soapFilmIridescence(float dNm, float cosThetaI) {
    float nFilm = 1.333;
    float sin2I = max(0.0, 1.0 - cosThetaI * cosThetaI);
    float cosThetaT = sqrt(max(0.05, 1.0 - sin2I / (nFilm * nFilm)));

    float R0 = fresnelSchlick(cosThetaI, 0.025);

    float r640 = airyReflectance(dNm, cosThetaT, R0, 640.0);
    float o585 = airyReflectance(dNm, cosThetaT, R0, 585.0);
    float g530 = airyReflectance(dNm, cosThetaT, R0, 530.0);
    float c485 = airyReflectance(dNm, cosThetaT, R0, 485.0);
    float b445 = airyReflectance(dNm, cosThetaT, R0, 445.0);

    vec3 col;
    col.r = 0.65 * r640 + 0.35 * o585 + 0.05 * b445;
    col.g = 0.20 * o585 + 0.58 * g530 + 0.22 * c485;
    col.b = 0.25 * c485 + 0.75 * b445;
    return clamp(col, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky Dome with Dual Softboxes & Negative-Fill Flags
// -----------------------------------------------------------------------------

vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = rd.y;

    // Deep moody tabletop studio cyclorama so iridescent films pop with high contrast
    vec3 zenithCol  = vec3(0.048, 0.055, 0.068);
    vec3 horizonCol = vec3(0.028, 0.032, 0.040);
    vec3 floorCol   = vec3(0.015, 0.017, 0.021);

    if (lightMode == 1) {
        zenithCol  = vec3(0.058);
        horizonCol = vec3(0.034);
        floorCol   = vec3(0.018);
    } else if (lightMode == 2) {
        zenithCol  = vec3(0.032, 0.036, 0.044);
        horizonCol = vec3(0.022, 0.024, 0.030);
        floorCol   = vec3(0.012, 0.014, 0.018);
    } else if (lightMode == 3) {
        // Backlit: dark moody studio with a subtle central halo behind the mound
        zenithCol  = vec3(0.032, 0.036, 0.045);
        horizonCol = vec3(0.042, 0.046, 0.054);
        floorCol   = vec3(0.014, 0.016, 0.020);
    }

    vec3 env = mix(horizonCol, zenithCol, smoothstep(0.0, 0.75, y));
    env = mix(floorCol, env, smoothstep(-0.25, 0.05, y));

    // Negative-fill flags (dark velvet panels flanking sides for crisp dark reflection bands)
    float flagL = smoothstep(0.55, 0.80, dot(rd, normalize(vec3(-0.92, 0.14, 0.35))))
                * smoothstep(-0.15, 0.08, y) * smoothstep(0.60, 0.32, y);
    float flagR = smoothstep(0.55, 0.82, dot(rd, normalize(vec3(0.94, 0.10, 0.24))))
                * smoothstep(-0.15, 0.08, y) * smoothstep(0.58, 0.28, y);
    env *= (1.0 - 0.76 * max(flagL, flagR));

    // Dual rectangular studio softboxes (crisp dual catchlights on every bubble dome!)
    vec3 sb1Dir, sb2Dir, sb1Col, sb2Col;
    float sb1Size, sb2Size;

    if (lightMode == 2) {
        sb1Dir  = normalize(vec3(-0.88, 0.26, 0.39));
        sb2Dir  = normalize(vec3(0.64, 0.70, -0.32));
        sb1Col  = vec3(3.4, 3.22, 2.98);
        sb2Col  = vec3(0.95, 1.05, 1.22);
        sb1Size = 0.21;
        sb2Size = 0.19;
    } else if (lightMode == 3) {
        sb1Dir  = normalize(vec3(0.06, 0.32, -0.94));
        sb2Dir  = normalize(vec3(-0.56, 0.76, 0.33));
        sb1Col  = vec3(2.8, 2.68, 2.52);
        sb2Col  = vec3(1.15, 1.24, 1.38);
        sb1Size = 0.28;
        sb2Size = 0.18;
    } else {
        sb1Dir  = normalize(vec3(-0.56, 0.72, 0.41));
        sb2Dir  = normalize(vec3(0.68, 0.56, -0.47));
        sb1Col  = (lightMode == 1) ? vec3(3.15) : vec3(3.25, 3.14, 3.00);
        sb2Col  = (lightMode == 1) ? vec3(1.85) : vec3(1.75, 1.92, 2.18);
        sb1Size = 0.22;
        sb2Size = 0.20;
    }

    // Rectangular softbox 1
    vec3 u1 = normalize(cross(vec3(0.0, 1.0, 0.0), sb1Dir));
    vec3 v1 = cross(sb1Dir, u1);
    float d1 = dot(rd, sb1Dir);
    if (d1 > 0.2) {
        vec2 uv1 = vec2(dot(rd, u1), dot(rd, v1)) / d1;
        vec2 box1 = abs(uv1) / vec2(sb1Size * 1.32, sb1Size * 0.82);
        float mask1 = smoothstep(1.04, 0.88, max(box1.x, box1.y));
        float vig1 = 1.0 - 0.16 * dot(box1, box1);
        env += sb1Col * mask1 * clamp(vig1, 0.75, 1.0);
    }

    // Rectangular softbox 2
    vec3 u2 = normalize(cross(vec3(0.0, 1.0, 0.0), sb2Dir));
    vec3 v2 = cross(sb2Dir, u2);
    float d2 = dot(rd, sb2Dir);
    if (d2 > 0.2) {
        vec2 uv2 = vec2(dot(rd, u2), dot(rd, v2)) / d2;
        vec2 box2 = abs(uv2) / vec2(sb2Size * 1.08, sb2Size * 0.86);
        float mask2 = smoothstep(1.04, 0.86, max(box2.x, box2.y));
        float vig2 = 1.0 - 0.14 * dot(box2, box2);
        env += sb2Col * mask2 * clamp(vig2, 0.76, 1.0);
    }

    return env;
}

// -----------------------------------------------------------------------------
// Studio Light Rig
// -----------------------------------------------------------------------------

void getLights(
    int lightMode,
    out vec3 L1, out vec3 C1,
    out vec3 L2, out vec3 C2
) {
    if (lightMode == 1) {
        L1 = normalize(vec3(-0.56, 0.72, 0.41));
        C1 = vec3(1.50);
        L2 = normalize(vec3(0.68, 0.56, -0.47));
        C2 = vec3(0.72);
    } else if (lightMode == 2) {
        L1 = normalize(vec3(-0.88, 0.26, 0.39));
        C1 = vec3(1.85, 1.75, 1.62);
        L2 = normalize(vec3(0.64, 0.70, -0.32));
        C2 = vec3(0.42, 0.48, 0.56);
    } else if (lightMode == 3) {
        L1 = normalize(vec3(0.06, 0.34, -0.94));
        C1 = vec3(1.75, 1.66, 1.54);
        L2 = normalize(vec3(-0.56, 0.76, 0.33));
        C2 = vec3(0.40, 0.45, 0.52);
    } else {
        L1 = normalize(vec3(-0.56, 0.72, 0.41));
        C1 = vec3(1.55, 1.49, 1.43);
        L2 = normalize(vec3(0.68, 0.56, -0.47));
        C2 = vec3(0.66, 0.74, 0.86);
    }
}

// GGX Microfacet Specular
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float gv = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float gl = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(gv + gl, 1e-5);
}

vec3 evalGGX(vec3 N, vec3 V, vec3 L, float rough, vec3 F0) {
    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoL = max(dot(N, L), 0.0);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    float a = max(rough * rough, 0.0018);
    float D = D_GGX(NoH, a);
    float Vis = V_SmithGGX(NoV, NoL, a);
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - VoH, 5.0);
    return D * Vis * F * NoL;
}

// -----------------------------------------------------------------------------
// Shading: Glossy Translucent Soap Suds & Dark Wet Slate Bench
// -----------------------------------------------------------------------------

vec3 shadeSoapSuds(vec3 p, vec3 N, vec3 V, int lightMode) {
    FoamData foam = queryFoam(p);

    // Plateau border & triple-junction masks from Laguerre distances
    float edgeGap = max(foam.d2 - foam.d1, 0.0);
    float vertGap = max(foam.d3 - foam.d1, 0.0);
    float plateauMask = exp(-edgeGap * 36.0);
    float vertexMask  = exp(-vertGap * 20.0);
    float wetChannel  = clamp(plateauMask * 0.90 + vertexMask * 0.35, 0.0, 1.0);
    float capMask     = 1.0 - wetChannel;

    // Local zenith on this spherical bubble dome
    vec3 localN = normalize(p - foam.cellCenter + vec3(1e-5));
    float NoV = clamp(dot(N, V), 0.001, 1.0);

    // Gravity-drained + Marangoni swirling film thickness (nm)
    float openVal = clamp(uOpen, 0.0, 1.0);
    float tFlow = uTime * 0.14;
    vec3 swirlCoord = localN * 2.7 + vec3(foam.cellId * 11.3, -tFlow * 0.45, foam.cellId * 5.7);
    float swirl1 = fbm3(swirlCoord);
    float swirl2 = fbm3(swirlCoord * 1.9 + vec3(swirl1 * 1.65, tFlow * 0.35, -swirl1 * 1.2));

    // Gravity drainage: thinner at top of dome, thicker near Plateau equator
    float gravDrain = clamp(0.56 - 0.50 * localN.y, 0.0, 1.0);
    float cellPhase = fract(foam.cellId * 1.6180339);

    // uOpen (0..1) drains and shifts thickness into vivid higher-order rainbow bands
    float baseNm   = mix(240.0, 440.0, openVal) + cellPhase * mix(150.0, 260.0, openVal);
    float spanNm   = mix(330.0, 720.0, openVal);
    float swirlAmp = mix(185.0, 320.0, openVal);

    float filmNm = baseNm + gravDrain * spanNm + (swirl2 - 0.5) * swirlAmp;
    filmNm += wetChannel * 460.0;

    // 5-band Airy thin-film iridescence
    vec3 irid = soapFilmIridescence(filmNm, NoV);
    float iridLuma = dot(irid, vec3(0.2126, 0.7152, 0.0722));
    float satBoost = mix(1.52, 1.82, openVal) * capMask;
    vec3 iridVivid = max(mix(vec3(iridLuma), irid, satBoost), vec3(0.0));
    if (lightMode == 1) {
        iridVivid = vec3(iridLuma);
    }

    vec3 L1, C1, L2, C2;
    getLights(lightMode, L1, C1, L2, C2);

    float sh1 = calcSoftShadow(p, N, L1, 10.0);
    float sh2 = calcSoftShadow(p, N, L2, 8.0);
    float ao  = calcAO(p, N);

    // Deep Fresnel-gated optical model:
    // On open spherical caps, normal incidence is dark/translucent looking into the
    // shadowed foam interior over dark slate, so iridescence & dual softboxes POP!
    // On wet Plateau borders, thicker liquid scatters crisp pearly-white light.
    float F_grazing = pow(1.0 - NoV, 2.2);
    float F_fresnel = fresnelSchlick(NoV, 0.025);

    // Translucent interior body (kept deep & sculpted, never washed-out white)
    vec3 capInterior = (lightMode == 1) ? vec3(0.16) : vec3(0.14, 0.16, 0.19);
    vec3 plateauBody = (lightMode == 1) ? vec3(0.68) : vec3(0.72, 0.76, 0.80);
    vec3 bodyAlbedo  = mix(capInterior, plateauBody, wetChannel * 0.85);

    float wrap1 = clamp((dot(N, L1) + 0.35) / 1.35, 0.0, 1.0);
    float wrap2 = clamp((dot(N, L2) + 0.35) / 1.35, 0.0, 1.0);

    // Controlled forward translucency / backlit rim glow
    float sss1 = pow(clamp(dot(V, -L1 + N * 0.38), 0.0, 1.0), 3.0);
    float sss2 = pow(clamp(dot(V, -L2 + N * 0.38), 0.0, 1.0), 3.0);
    float thick1 = clamp(1.0 + mapHero(p + L1 * 0.24) * 2.5, 0.10, 1.0);
    float sssGain = (lightMode == 3) ? 0.72 : 0.26;

    vec3 diff = bodyAlbedo * (
        C1 * (wrap1 * mix(0.18, 1.0, sh1) + sss1 * sssGain * thick1) +
        C2 * (wrap2 * mix(0.22, 1.0, sh2) + sss2 * sssGain * 0.5)
    ) * (0.32 + 0.68 * ao);

    // Subtle internal polygonal refraction wall behind translucent outer caps
    vec3 refrDir = refract(-V, N, 1.0 / 1.15);
    float innerWall = exp(-abs(mapHero(p + refrDir * 0.08)) * 22.0);
    vec3 wallTint = (lightMode == 1) ? vec3(0.32) : vec3(0.34, 0.38, 0.44);
    diff += wallTint * innerWall * capMask * 0.12 * ao;

    // Studio environment reflection (dual softboxes + negative-fill flags)
    vec3 R = reflect(-V, N);
    vec3 envRefl = sampleStudioEnv(R, lightMode);
    vec3 envAmb  = sampleStudioEnv(N, lightMode);
    diff += bodyAlbedo * envAmb * 0.45 * ao;

    // Fresnel-gated Airy thin-film reflection on spherical bubble domes
    // Strongest at grazing angles and where softboxes reflect; stays dark-glossy in negative-fill zones
    float capRough = mix(0.020, 0.065, wetChannel);
    vec3 filmGate = mix(
        iridVivid * (0.95 + 1.45 * F_grazing) + vec3(F_fresnel * 0.35),
        vec3(0.12 + 0.85 * F_fresnel),
        wetChannel * 0.85
    );
    vec3 envSpec = envRefl * filmGate;

    // Iridescent thin-film sheen (gated by Fresnel & lighting so dark cores stay deep)
    vec3 iridSheen = iridVivid * capMask * (0.14 + 0.78 * F_grazing)
                   * (0.35 + 0.65 * (sh1 * 0.7 + sh2 * 0.3)) * (0.45 + 0.55 * ao);
    if (lightMode == 1) {
        iridSheen = vec3(dot(iridSheen, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Razor-sharp dual softbox GGX catchlights
    vec3 F0_cap = mix(max(iridVivid * 0.35, vec3(0.045)), vec3(0.04), wetChannel);
    vec3 spec1 = evalGGX(N, V, L1, capRough, F0_cap) * C1 * mix(0.20, 1.0, sh1);
    vec3 spec2 = evalGGX(N, V, L2, capRough * 1.2, F0_cap) * C2 * mix(0.20, 1.0, sh2);

    // Crisp luminous wet Plateau border meniscus highlight tracing the 120-degree foam web
    vec3 plateauRim = (lightMode == 1 ? vec3(0.82) : vec3(0.84, 0.90, 0.96))
                    * wetChannel * (0.16 + 0.42 * F_grazing)
                    * (0.35 + 0.65 * (sh1 * 0.65 + sh2 * 0.35)) * ao;

    vec3 col = diff + envSpec + iridSheen + (spec1 + spec2) * 0.78 + plateauRim;

    // Backlit mode (uLightMode == 3): crisp luminous iridescent rim & Plateau web over dark core
    if (lightMode == 3) {
        float rim = pow(1.0 - NoV, 2.8);
        vec3 rimCol = mix(vec3(0.95, 0.92, 0.86), iridVivid * 1.6 + vec3(0.35), 0.55);
        col += rimCol * rim * (0.42 * capMask + 0.25 * wetChannel) * (0.4 + 0.6 * thick1);
    }

    return col;
}

vec3 shadeSlateBench(vec3 p, vec3 V, int lightMode) {
    vec2 uv = p.xz;
    float grain1 = fbm2(uv * vec2(2.6, 4.0) + vec2(4.2, -1.7));
    float grain2 = fbm2(uv * 12.5 + vec2(grain1 * 2.1));
    float micro  = noise2(uv * 40.0);

    float eps = 0.008;
    float h0 = grain1 * 0.6 + grain2 * 0.3 + micro * 0.1;
    float hx = fbm2((uv + vec2(eps, 0.0)) * vec2(2.6, 4.0) + vec2(4.2, -1.7)) * 0.6
             + fbm2((uv + vec2(eps, 0.0)) * 12.5 + vec2(grain1 * 2.1)) * 0.3;
    float hz = fbm2((uv + vec2(0.0, eps)) * vec2(2.6, 4.0) + vec2(4.2, -1.7)) * 0.6
             + fbm2((uv + vec2(0.0, eps)) * 12.5 + vec2(grain1 * 2.1)) * 0.3;

    // Wet soapy puddle apron around the foam mound footprint
    float dMound = mapHero(p + vec3(0.0, 0.03, 0.0));
    float damp = clamp(smoothstep(0.62, 0.02, dMound + (grain1 - 0.5) * 0.16), 0.0, 1.0);

    vec3 N = normalize(vec3(
        (h0 - hx) * 0.26 * (1.0 - 0.68 * damp),
        1.0,
        (h0 - hz) * 0.26 * (1.0 - 0.68 * damp)
    ));

    // Deep dark honed slate stone (darker & glossier where wet)
    vec3 slateDry = (lightMode == 1)
        ? vec3(0.034 + 0.012 * grain1 + 0.006 * grain2)
        : vec3(0.028, 0.031, 0.038) + vec3(0.010, 0.012, 0.015) * grain1 + vec3(0.005, 0.006, 0.008) * grain2;
    vec3 albedo = slateDry * mix(1.0, 0.62, damp);

    float rough = mix(0.40 + 0.12 * grain2, 0.075 + 0.035 * micro, damp);

    vec3 L1, C1, L2, C2;
    getLights(lightMode, L1, C1, L2, C2);

    float sh1 = calcSoftShadow(p, N, L1, 9.0);
    float sh2 = calcSoftShadow(p, N, L2, 7.0);
    float ao  = calcAO(p, N);

    float NoL1 = max(dot(N, L1), 0.0);
    float NoL2 = max(dot(N, L2), 0.0);
    float NoV  = max(dot(N, V), 0.001);

    vec3 envAmb = sampleStudioEnv(N, lightMode);
    vec3 diff = albedo * (
        C1 * NoL1 * sh1 +
        C2 * NoL2 * sh2 +
        envAmb * 0.60 + vec3(0.014)
    ) * ao;

    // Glossy reflection of studio softboxes & subtle iridescent bubble bounce on wet slate
    vec3 R = reflect(-V, N);
    vec3 envRefl = sampleStudioEnv(R, lightMode);
    float F = fresnelSchlick(NoV, mix(0.032, 0.048, damp));

    vec3 specDirect = (
        evalGGX(N, V, L1, rough, vec3(0.04)) * C1 * sh1 +
        evalGGX(N, V, L2, rough, vec3(0.04)) * C2 * sh2
    );

    vec3 foamBounce = (lightMode == 1 ? vec3(0.18) : vec3(0.20, 0.19, 0.24))
                    * damp * smoothstep(0.65, 0.0, dMound) * (0.25 + 0.75 * (sh1 * 0.6 + sh2 * 0.4));

    vec3 col = diff
             + envRefl * F * mix(0.22, 0.72, damp) * ao
             + specDirect * mix(0.40, 0.92, damp)
             + foamBounce * 0.16;

    // Smooth distance blend into dark studio backdrop
    float distFade = smoothstep(4.2, 12.5, length(p.xz));
    vec3 bgHorizon = sampleStudioEnv(normalize(vec3(p.x, 0.02, p.z)), lightMode);
    col = mix(col, bgHorizon, distFade * 0.88);

    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping & sRGB Encoding
// -----------------------------------------------------------------------------

vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

vec3 linearToSRGB(vec3 c) {
    return pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2));
}

// -----------------------------------------------------------------------------
// Main Raymarch & Camera Setup
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera framing:
    // 0 = Hero studio framing (full mound + wet dark slate apron + contact shadow with clean margin)
    // 1 = ~2.5x Macro zoomed into spherical bubble domes & 120-degree Plateau borders
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.24, 1.08, 1.92);
        ta = vec3(0.02, 0.46, 0.06);
        fl = 2.45;
    } else {
        ro = vec3(0.14, 2.28, 4.95);
        ta = vec3(0.00, 0.36, 0.00);
        fl = 1.95;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Conservative raymarch
    float t = 0.0;
    float tMax = 20.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0007) {
            hit = true;
            break;
        }
        t += d * 0.88;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule (2): Exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeSlateBench(p, -rd, uLightMode);
        } else {
            vec3 N = calcNormal(p);
            col = shadeSoapSuds(p, N, -rd, uLightMode);
        }
    } else {
        col = sampleStudioEnv(rd, uLightMode);
    }

    // Pure neutral grayscale enforcement in uLightMode == 1
    if (uLightMode == 1) {
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero lum 12-245, 0% black/clipped)
    float exposure = (uLightMode == 3) ? 0.92 : 1.05;
    col = acesFilm(col * exposure);

    // Subtle toe & shoulder ceiling: lumMin ~ 14-22, lumMax ~ 230-244 (0% black/clipped)
    col = mix(vec3(0.0020), vec3(0.910), col);
    col = linearToSRGB(col);

    // Subtle studio vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy - 0.5;
    col *= (1.0 - 0.09 * dot(q, q));

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
