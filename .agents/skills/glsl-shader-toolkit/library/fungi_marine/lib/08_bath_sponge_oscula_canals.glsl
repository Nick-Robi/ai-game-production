#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// -----------------------------------------------------------------------------
// Hash & 3D Value / Worley Noise Helpers
// -----------------------------------------------------------------------------
float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float vnoise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);

    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = rot * p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

// 3D Worley distance (returns vec2(F1, F2 - F1)) for ostia pores & septa
vec2 worley3D(vec3 p) {
    vec3 n = floor(p);
    vec3 f = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o * 0.82 + 0.09 - f;
                float d = dot(r, r);
                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }
    float f1 = sqrt(d1);
    float f2 = sqrt(d2);
    return vec2(f1, f2 - f1);
}

// 3D Gyroid field for trabecular fibrous spongin reticulum
float gyroid(vec3 p) {
    return dot(sin(p), cos(p.yzx));
}

// -----------------------------------------------------------------------------
// SDF Primitives & Smooth Booleans
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdTaperedCapsule(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - mix(ra, rb, h);
}

// -----------------------------------------------------------------------------
// Anatomical Cutaway Plane (uOpen: 0 -> 1)
// -----------------------------------------------------------------------------
float cutawayPlaneSDF(vec3 p) {
    if (uOpen <= 0.001) return -10.0;
    vec3 cutN = normalize(vec3(0.84, 0.08, 0.53));
    // Sweep cleanly from outside the sponge (1.35) to slightly right of center (0.04)
    float cutOffset = mix(1.38, 0.04, smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0)));
    return dot(p, cutN) - cutOffset;
}

// -----------------------------------------------------------------------------
// Spongia officinalis SDF
// -----------------------------------------------------------------------------
// Helper returning both distance and anatomical diagnostic channels
// outInfo = vec4(canalDepthMask, ostiaMask, cutFaceMask, fibrousMask)
float mapHeroDetail(vec3 p, out vec4 outInfo) {
    outInfo = vec4(0.0);

    // Quick bounding sphere for far rays
    float bound = length(p - vec3(0.0, 0.56, 0.0)) - 1.52;
    if (bound > 0.35) {
        return bound;
    }

    // Gentle organic low-frequency warp for natural asymmetrical Mediterranean bath sponge
    vec3 q = p;
    vec3 warp = vec3(
        fbm3(p * 1.15 + vec3(1.3, 4.1, 2.7)) - 0.5,
        fbm3(p * 1.15 + vec3(6.2, 1.9, 8.4)) - 0.5,
        fbm3(p * 1.15 + vec3(9.1, 5.5, 3.2)) - 0.5
    );
    q += warp * 0.14;

    // 1. Multi-lobe organic cushion dome grounded at y = 0
    vec3 pCore = q - vec3(0.0, 0.44, 0.0);
    float dDome = length(pCore / vec3(1.02, 0.78, 0.96)) - 0.96;
    dDome *= 0.80;

    // Secondary natural pillowing lobes
    float l1 = length((q - vec3(-0.46, 0.52,  0.32)) / vec3(0.56, 0.50, 0.54)) * 0.52 - 0.52;
    float l2 = length((q - vec3( 0.50, 0.46,  0.26)) / vec3(0.54, 0.46, 0.52)) * 0.48 - 0.48;
    float l3 = length((q - vec3( 0.06, 0.68, -0.34)) / vec3(0.58, 0.56, 0.52)) * 0.54 - 0.54;
    float l4 = length((q - vec3(-0.42, 0.42, -0.44)) / vec3(0.50, 0.44, 0.48)) * 0.46 - 0.46;
    float l5 = length((q - vec3( 0.48, 0.38, -0.40)) / vec3(0.48, 0.42, 0.46)) * 0.44 - 0.44;

    float dBody = smin(dDome, l1, 0.28);
    dBody = smin(dBody, l2, 0.28);
    dBody = smin(dBody, l3, 0.26);
    dBody = smin(dBody, l4, 0.26);
    dBody = smin(dBody, l5, 0.26);

    // Flatten and gently tuck the base so it seats naturally on y = 0 studio bench
    float basePlane = -p.y + 0.002;
    float baseTuck = smoothstep(0.18, 0.0, p.y) * 0.045;
    dBody = smax(dBody + baseTuck, basePlane, 0.06);

    // 2. Raised volcano-like exhalant chimneys (Oscula) + deep plunging canals
    // 6 prominent oscula distributed across apical crown and upper shoulders
    vec3 oscTop[6];
    vec3 oscBot[6];
    float oscRimR[6];
    float oscHoleR[6];

    oscTop[0] = vec3(-0.08, 1.18,  0.04); oscBot[0] = vec3(-0.03, 0.24,  0.02); oscRimR[0] = 0.22; oscHoleR[0] = 0.115;
    oscTop[1] = vec3(-0.56, 0.96,  0.34); oscBot[1] = vec3(-0.18, 0.30,  0.10); oscRimR[1] = 0.17; oscHoleR[1] = 0.088;
    oscTop[2] = vec3( 0.48, 0.90,  0.32); oscBot[2] = vec3( 0.14, 0.28,  0.10); oscRimR[2] = 0.16; oscHoleR[2] = 0.082;
    oscTop[3] = vec3( 0.16, 1.12, -0.42); oscBot[3] = vec3( 0.04, 0.30, -0.10); oscRimR[3] = 0.18; oscHoleR[3] = 0.095;
    oscTop[4] = vec3(-0.48, 0.82, -0.42); oscBot[4] = vec3(-0.16, 0.28, -0.14); oscRimR[4] = 0.15; oscHoleR[4] = 0.075;
    oscTop[5] = vec3( 0.56, 0.78, -0.34); oscBot[5] = vec3( 0.20, 0.26, -0.12); oscRimR[5] = 0.14; oscHoleR[5] = 0.070;

    float dCanals = 1e5;
    for (int i = 0; i < 6; i++) {
        vec3 a = oscBot[i];
        vec3 b = oscTop[i];
        vec3 dir = normalize(b - a);
        // Volcano-like raised collar cone
        float collar = sdTaperedCapsule(q, a + (b - a) * 0.45, b, oscRimR[i] * 1.48, oscRimR[i] * 0.86);
        dBody = smin(dBody, collar, 0.16);

        // Exhalant chimney bore extending slightly past top to open cleanly
        vec3 boreTop = b + dir * 0.18;
        float bore = sdTaperedCapsule(q, a, boreTop, oscHoleR[i] * 0.62, oscHoleR[i]);
        dCanals = smin(dCanals, bore, 0.07);
    }

    // Branching internal aquiferous chambers (atrium + lateral excurrent branches)
    float atrium = length((q - vec3(0.02, 0.32, 0.0)) / vec3(0.24, 0.16, 0.22)) * 0.18 - 0.18;
    float br1 = sdTaperedCapsule(q, vec3(0.02, 0.32, 0.0), vec3( 0.46, 0.52,  0.14), 0.085, 0.045);
    float br2 = sdTaperedCapsule(q, vec3(0.02, 0.32, 0.0), vec3( 0.38, 0.26,  0.34), 0.078, 0.040);
    float br3 = sdTaperedCapsule(q, vec3(0.02, 0.32, 0.0), vec3(-0.42, 0.48,  0.12), 0.080, 0.042);
    float br4 = sdTaperedCapsule(q, vec3(0.02, 0.32, 0.0), vec3( 0.28, 0.66, -0.22), 0.075, 0.040);
    float br5 = sdTaperedCapsule(q, vec3(0.02, 0.32, 0.0), vec3( 0.18, 0.24, -0.38), 0.072, 0.036);
    float br6 = sdTaperedCapsule(q, vec3(0.24, 0.44, 0.08), vec3( 0.58, 0.34, -0.06), 0.055, 0.028);

    float dInternal = smin(atrium, br1, 0.07);
    dInternal = smin(dInternal, br2, 0.07);
    dInternal = smin(dInternal, br3, 0.07);
    dInternal = smin(dInternal, br4, 0.07);
    dInternal = smin(dInternal, br5, 0.07);
    dInternal = smin(dInternal, br6, 0.06);

    dCanals = smin(dCanals, dInternal, 0.08);

    // Subtle organic undulation along canal walls
    float canalNoise = (fbm3(p * 5.2) - 0.5) * 0.026;
    dCanals += canalNoise;

    // Carve oscula chimneys & aquiferous canals out of the sponge body
    float dSponge = smax(dBody, -dCanals, 0.045);

    // 3. Hierarchical inhalant micro-pores (ostia) & 3D fibrous spongin reticulum
    // Only evaluate heavy cellular/gyroid porosity near the sponge shell or cut face
    float dCut = cutawayPlaneSDF(p);
    float nearShell = min(abs(dSponge), abs(dCut));

    float ostiaMask = 0.0;
    float fibrousMask = 0.0;

    if (nearShell < 0.24) {
        // Medium sub-dermal ostia pores (clustered irregular pits)
        vec2 wMed = worley3D(p * 6.8 + warp * 0.6);
        // Pore pits where F1 is small; raised fibrous septa where F2-F1 is small
        float medPore = smoothstep(0.36, 0.11, wMed.x);
        float medSepta = smoothstep(0.22, 0.02, wMed.y);

        // Fine inhalant micro-pores
        vec2 wFine = worley3D(p * 16.5 + vec3(3.7, 1.2, 5.4));
        float finePore = smoothstep(0.38, 0.14, wFine.x);

        // 3D trabecular spongin fiber lattice (anastomosing gyroid)
        float g1 = abs(gyroid(p * 15.5 + warp * 1.4));
        float g2 = abs(gyroid(p * 31.0 + vec3(2.1, 4.7, 1.3)));
        float trabeculae = smoothstep(0.42, 0.06, g1) * 0.72 + smoothstep(0.45, 0.08, g2) * 0.28;

        // Reduce pore carving slightly right at the bottom contact rim so base stays grounded
        float baseProtect = smoothstep(0.01, 0.12, p.y);

        // Carve pores & fibrous channels into the SDF
        float poreCarve = (medPore * 0.028 + finePore * 0.010) * baseProtect;
        float fiberRelief = (medSepta * 0.008 + trabeculae * 0.006) * baseProtect;

        // Inside the anatomical cutaway interior, add deeper porous choanocyte chambers
        float interiorFactor = smoothstep(-0.08, -0.26, dBody) * smoothstep(0.01, 0.15, uOpen);
        float internalPorosity = smoothstep(0.34, 0.10, wMed.x) * 0.022 + smoothstep(0.55, 0.95, g1) * 0.018;

        dSponge += poreCarve - fiberRelief + internalPorosity * interiorFactor;

        ostiaMask = clamp(medPore * 0.75 + finePore * 0.45, 0.0, 1.0);
        fibrousMask = clamp(trabeculae * 0.7 + medSepta * 0.45, 0.0, 1.0);
    }

    // 4. Anatomical Cutaway (uOpen)
    float cutFaceMask = 0.0;
    if (uOpen > 0.001) {
        // Subtle fibrous micro-serration on the cut edge so it reads as sectioned organic tissue
        float cutRipple = (fbm3(p * 18.0) - 0.5) * 0.004;
        float dCutPlane = dCut + cutRipple;
        float dSliced = smax(dSponge, dCutPlane, 0.008);
        cutFaceMask = smoothstep(0.022, 0.002, abs(dSliced - dCutPlane));
        dSponge = dSliced;
    }

    // Canal depth mask: high inside oscular chimneys & internal aquiferous canals
    float canalMask = smoothstep(0.08, -0.02, dCanals);

    outInfo = vec4(canalMask, ostiaMask, cutFaceMask, fibrousMask);
    return dSponge;
}

float mapHero(vec3 p) {
    vec4 dummy;
    return mapHeroDetail(p, dummy);
}

float map(vec3 p) {
    float dHero = mapHero(p);
    float dBench = p.y;
    return min(dHero, dBench);
}

// -----------------------------------------------------------------------------
// Normals: Unit-weight tetrahedral normals (Zero-Bug Rule 1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0014;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Micro-bump normal perturbation for velvety dry-spongin fibrous detail
vec3 perturbSponginNormal(vec3 p, vec3 N, float cutFaceMask) {
    const float e = 0.0035;
    float freq = mix(42.0, 56.0, cutFaceMask);
    float h0 = abs(gyroid(p * freq)) * 0.6 + fbm3(p * freq * 0.65) * 0.4;
    float hx = abs(gyroid((p + vec3(e, 0.0, 0.0)) * freq)) * 0.6 + fbm3((p + vec3(e, 0.0, 0.0)) * freq * 0.65) * 0.4;
    float hy = abs(gyroid((p + vec3(0.0, e, 0.0)) * freq)) * 0.6 + fbm3((p + vec3(0.0, e, 0.0)) * freq * 0.65) * 0.4;
    float hz = abs(gyroid((p + vec3(0.0, 0.0, e)) * freq)) * 0.6 + fbm3((p + vec3(0.0, 0.0, e)) * freq * 0.65) * 0.4;
    vec3 grad = vec3(hx - h0, hy - h0, hz - h0) / e;
    // Project gradient onto tangent plane
    grad -= N * dot(grad, N);
    float strength = mix(0.016, 0.010, cutFaceMask);
    return normalize(N - grad * strength);
}

// -----------------------------------------------------------------------------
// Hero-only Soft Shadow (Zero-Bug Rule 3: clean min(res, k*h/t), no ph!)
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0006) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 5.5) break;
    }
    return clamp(res, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Ambient Occlusion (multi-scale cavity darkening for oscula & ostia)
// -----------------------------------------------------------------------------
float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.025 + 0.075 * float(i);
        float d = map(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.06, 1.0);
}

// -----------------------------------------------------------------------------
// Subsurface Scattering / Backlit Translucency Estimator
// -----------------------------------------------------------------------------
float calcSSS(vec3 p, vec3 N, vec3 L) {
    float s1 = clamp(mapHero(p + L * 0.065) / 0.065, 0.0, 1.0);
    float s2 = clamp(mapHero(p + L * 0.180) / 0.180, 0.0, 1.0);
    float s3 = clamp(mapHero(p + N * 0.04 + L * 0.12) / 0.14, 0.0, 1.0);
    return clamp(s1 * 0.50 + s2 * 0.35 + s3 * 0.15, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky Environment with Softboxes & Negative-Fill Flags (Zero-Bug Rule 4)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd, int lightMode) {
    float y = rd.y;
    // Neutral studio sweep base
    vec3 lowCol  = vec3(0.14, 0.135, 0.13);
    vec3 midCol  = vec3(0.24, 0.235, 0.23);
    vec3 highCol = vec3(0.32, 0.32, 0.33);

    if (lightMode == 1) {
        lowCol  = vec3(0.16);
        midCol  = vec3(0.26);
        highCol = vec3(0.34);
    } else if (lightMode == 2) {
        lowCol  = vec3(0.08, 0.08, 0.085);
        midCol  = vec3(0.15, 0.15, 0.16);
        highCol = vec3(0.20, 0.20, 0.22);
    } else if (lightMode == 3) {
        lowCol  = vec3(0.07, 0.065, 0.06);
        midCol  = vec3(0.14, 0.135, 0.13);
        highCol = vec3(0.24, 0.23, 0.22);
    }

    vec3 env = mix(lowCol, midCol, smoothstep(-0.25, 0.18, y));
    env = mix(env, highCol, smoothstep(0.18, 0.85, y));

    // Overhead studio softbox
    vec3 topDir = normalize(vec3(-0.15, 0.94, 0.25));
    float topBox = smoothstep(0.68, 0.92, dot(rd, topDir));
    // Key side softbox
    vec3 keyBoxDir = normalize(vec3(-0.68, 0.54, 0.48));
    float keyBox = smoothstep(0.76, 0.94, dot(rd, keyBoxDir));
    // Cool-neutral fill card
    vec3 fillDir = normalize(vec3(0.82, 0.30, 0.46));
    float fillBox = smoothstep(0.72, 0.93, dot(rd, fillDir));

    // Negative-fill flags (dark studio gobos for crisp specimen modeling)
    vec3 negFlag1 = normalize(vec3(0.76, 0.12, -0.62));
    float flag1 = smoothstep(0.68, 0.88, dot(rd, negFlag1));
    vec3 negFlag2 = normalize(vec3(-0.84, 0.08, -0.52));
    float flag2 = smoothstep(0.72, 0.90, dot(rd, negFlag2));

    vec3 warmWhite = (lightMode == 1) ? vec3(1.0) : vec3(1.04, 0.99, 0.93);
    vec3 coolWhite = (lightMode == 1) ? vec3(1.0) : vec3(0.92, 0.96, 1.04);

    if (lightMode == 3) {
        // Strong backlit softbox behind the sponge
        vec3 backBoxDir = normalize(vec3(-0.12, 0.36, -0.92));
        float backBox = smoothstep(0.72, 0.95, dot(rd, backBoxDir));
        env += warmWhite * backBox * 1.65;
        env += warmWhite * topBox * 0.28;
    } else if (lightMode == 2) {
        // Grazing side strip softbox
        vec3 grazeBoxDir = normalize(vec3(-0.94, 0.22, 0.24));
        float grazeBox = smoothstep(0.78, 0.95, dot(rd, grazeBoxDir));
        env += warmWhite * grazeBox * 1.15;
        env += coolWhite * topBox * 0.22;
    } else {
        env += warmWhite * topBox * 0.65;
        env += warmWhite * keyBox * 0.55;
        env += coolWhite * fillBox * 0.28;
    }

    // Apply negative-fill flags
    env *= (1.0 - 0.55 * flag1) * (1.0 - 0.48 * flag2);
    return env;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Raymarching
// -----------------------------------------------------------------------------
float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.02;
    for (int i = 0; i < 160; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0007 * (1.0 + t * 0.15)) {
            return t;
        }
        // Conservative step multiplier for high-frequency fibrous porosity
        t += d * 0.58;
        if (t > tMax) break;
    }
    return -1.0;
}

// -----------------------------------------------------------------------------
// Main
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Subtle idle camera drift when uTime > 0, rock-solid hero framing at uTime = 0
    float orbit = sin(uTime * 0.22) * 0.10;
    vec3 ro;
    vec3 ta;
    float fov;

    if (uCamMode == 1) {
        // ~2.5x Macro framing on oscula chimneys, ostia pores, and cutaway canals
        float ang = 0.42 + orbit * 0.6;
        ro = vec3(sin(ang) * 1.48, 1.08, cos(ang) * 1.48);
        ta = vec3(0.06, 0.72, 0.06);
        fov = 2.05;
    } else {
        // Hero full-specimen museum framing grounded on studio bench
        float ang = 0.36 + orbit;
        ro = vec3(sin(ang) * 3.15, 1.56, cos(ang) * 3.15);
        ta = vec3(0.0, 0.48, 0.0);
        fov = 1.68;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Background studio infinity sweep
    vec3 col = studioEnv(rd, uLightMode);
    // Gentle studio vignette on backdrop
    float bgGrad = smoothstep(-0.15, 0.55, rd.y);
    col = mix(col * 0.85, col * 1.05, bgGrad);

    float t = raymarch(ro, rd, 22.0);
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec4 info;
        float dHero = mapHeroDetail(p, info);

        // Zero-Bug Rule 2: Exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;

        // Lighting rig per uLightMode
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float keyInt, fillInt, rimInt, envInt;
        float shadowK = 10.0;

        if (uLightMode == 1) {
            // 1: Pure neutral grayscale
            keyDir  = normalize(vec3(-0.62, 0.72, 0.48));
            fillDir = normalize(vec3( 0.78, 0.36, 0.50));
            rimDir  = normalize(vec3( 0.25, 0.52, -0.82));
            keyCol  = vec3(1.0);
            fillCol = vec3(1.0);
            rimCol  = vec3(1.0);
            keyInt  = 1.85;
            fillInt = 0.42;
            rimInt  = 0.55;
            envInt  = 0.52;
        } else if (uLightMode == 2) {
            // 2: Grazing raking side light
            keyDir  = normalize(vec3(-0.95, 0.20, 0.24));
            fillDir = normalize(vec3( 0.65, 0.55, 0.52));
            rimDir  = normalize(vec3( 0.45, 0.35, -0.82));
            keyCol  = vec3(1.05, 0.96, 0.86);
            fillCol = vec3(0.84, 0.90, 1.00);
            rimCol  = vec3(1.00, 0.92, 0.82);
            keyInt  = 2.35;
            fillInt = 0.24;
            rimInt  = 0.42;
            envInt  = 0.36;
            shadowK = 14.0;
        } else if (uLightMode == 3) {
            // 3: Backlit edge SSS showcase
            keyDir  = normalize(vec3(-0.18, 0.46, -0.87));
            fillDir = normalize(vec3(-0.55, 0.42,  0.72));
            rimDir  = normalize(vec3( 0.68, 0.52, -0.52));
            keyCol  = vec3(1.10, 0.94, 0.76);
            fillCol = vec3(0.86, 0.90, 0.98);
            rimCol  = vec3(1.08, 0.92, 0.72);
            keyInt  = 2.60;
            fillInt = 0.45;
            rimInt  = 0.90;
            envInt  = 0.40;
            shadowK = 9.0;
        } else {
            // 0: Museum Hero studio lighting
            keyDir  = normalize(vec3(-0.60, 0.74, 0.46));
            fillDir = normalize(vec3( 0.80, 0.34, 0.48));
            rimDir  = normalize(vec3( 0.32, 0.50, -0.80));
            keyCol  = vec3(1.04, 0.98, 0.90);
            fillCol = vec3(0.86, 0.92, 1.02);
            rimCol  = vec3(1.06, 0.94, 0.78);
            keyInt  = 1.90;
            fillInt = 0.38;
            rimInt  = 0.68;
            envInt  = 0.48;
        }

        float ao = calcAO(p, N);
        // Zero-Bug Rule 3: bias p + N * 0.014
        float sh = calcSoftShadow(p + N * 0.014, keyDir, shadowK);

        if (isBench) {
            // Museum studio stone/plaster bench with subtle micro-grain
            float r2 = dot(p.xz, p.xz);
            float grain = fbm3(vec3(p.xz * 7.5, 1.2)) * 0.05 + fbm3(vec3(p.xz * 26.0, 3.1)) * 0.02;
            vec3 benchAlbedo = vec3(0.29, 0.285, 0.275) + grain - 0.03;
            if (uLightMode == 1) {
                benchAlbedo = vec3(dot(benchAlbedo, vec3(0.299, 0.587, 0.114)));
            }

            float ndl = max(dot(N, keyDir), 0.0);
            float ndf = max(dot(N, fillDir), 0.0);
            vec3 direct = keyCol * keyInt * ndl * mix(0.16, 1.0, sh)
                        + fillCol * fillInt * ndf * 0.85;
            vec3 envDiff = studioEnv(N, uLightMode) * envInt * ao;

            // Subtle warm bounce from the honey sponge onto the bench near the base
            float spongeNear = exp(-max(dHero, 0.0) * 3.8);
            vec3 bounceTint = (uLightMode == 1) ? vec3(0.16) : vec3(0.24, 0.16, 0.07);
            vec3 spongeBounce = bounceTint * spongeNear * 0.35 * (0.4 + 0.6 * sh);

            // Soft specular sheen on bench
            vec3 H = normalize(keyDir + V);
            float spec = pow(max(dot(N, H), 0.0), 28.0) * 0.06 * sh;

            vec3 benchCol = benchAlbedo * (direct + envDiff) + spongeBounce + keyCol * spec;

            // Seamless infinity-cove fade into studio backdrop
            float fade = smoothstep(2.4, 11.5, sqrt(r2));
            col = mix(benchCol, col, fade);
        } else {
            // Spongia officinalis natural golden-honey fibrous spongin
            float canalMask   = info.x;
            float ostiaMask   = info.y;
            float cutFaceMask = info.z;
            float fibrousMask = info.w;

            // Perturb normal for velvety fibrous spongin micro-relief
            vec3 Nf = perturbSponginNormal(p, N, cutFaceMask);

            // Multi-scale organic color variation
            float macroVar = fbm3(p * 2.2 + vec3(4.1, 1.7, 2.9));
            float fineVar  = fbm3(p * 14.0 + vec3(8.3, 2.4, 6.1));

            // Natural Mediterranean bath sponge palette:
            // Pale honey-wheat tips, rich golden-ochre body, deep toasted-amber pores & canals
            vec3 colTip    = vec3(0.84, 0.67, 0.39);
            vec3 colMid    = vec3(0.66, 0.45, 0.19);
            vec3 colPore   = vec3(0.32, 0.18, 0.07);
            vec3 colCanal  = vec3(0.19, 0.10, 0.04);
            vec3 colCut    = vec3(0.76, 0.56, 0.28);

            // Height & exposure sun-bleaching on upper crown
            float crownSun = smoothstep(0.15, 1.10, p.y) * smoothstep(-0.1, 0.75, N.y);
            vec3 albedo = mix(colMid, colTip, clamp(crownSun * 0.55 + fibrousMask * 0.40 + (macroVar - 0.5) * 0.35, 0.0, 1.0));
            albedo = mix(albedo, colPore, ostiaMask * 0.68);
            albedo = mix(albedo, colCanal, canalMask * 0.85);

            // Clean anatomical cutaway cross-section coloration
            if (cutFaceMask > 0.01) {
                vec3 cutTex = mix(colCut, colPore * 1.15, ostiaMask * 0.62 + (1.0 - fibrousMask) * 0.28);
                cutTex = mix(cutTex, colCanal * 0.95, canalMask * 0.90);
                albedo = mix(albedo, cutTex, cutFaceMask);
            }

            // Fine fibrous tonal speckle
            albedo *= 0.90 + 0.20 * fineVar;

            // Pure neutral grayscale override for uLightMode == 1
            if (uLightMode == 1) {
                float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
                albedo = vec3(lum);
            }

            // Diffuse shading with soft wrap for fibrous porous scattering
            float ndlRaw = dot(Nf, keyDir);
            float ndl = max(ndlRaw, 0.0);
            float ndlWrap = clamp((ndlRaw + 0.28) / 1.28, 0.0, 1.0);
            float ndf = max(dot(Nf, fillDir), 0.0);
            float ndr = max(dot(Nf, rimDir), 0.0);
            float ndv = max(dot(Nf, V), 0.001);

            // Rough fibrous dry-spongin broad specular
            vec3 Hk = normalize(keyDir + V);
            float spec = pow(max(dot(Nf, Hk), 0.0), 14.0) * 0.075 * (0.4 + 0.6 * fibrousMask) * sh;

            // Velvety dry-spongin grazing micro-fuzz (sheen)
            float fresnelVelvet = pow(1.0 - ndv, 2.8);
            vec3 velvetCol = (uLightMode == 1) ? vec3(0.75) : vec3(0.95, 0.79, 0.50);
            float velvetMask = (1.0 - canalMask * 0.8) * (0.45 + 0.55 * fibrousMask) * (1.0 - cutFaceMask * 0.5);
            vec3 velvetSheen = velvetCol * fresnelVelvet * velvetMask * (0.18 + 0.32 * sh) * ao;

            // Warm backlit edge SSS through thin oscula rims & porous edges
            float sssKey = calcSSS(p, N, keyDir);
            float sssRim = calcSSS(p, N, rimDir);
            float backViewKey = pow(clamp(dot(V, -keyDir), 0.0, 1.0), 2.5);
            float backViewRim = pow(clamp(dot(V, -rimDir), 0.0, 1.0), 2.2);

            float sssBoost = (uLightMode == 3) ? 1.55 : 0.62;
            vec3 sssTint = (uLightMode == 1) ? vec3(0.62) : vec3(0.98, 0.56, 0.16);
            vec3 sssLight = sssTint * (
                sssKey * (0.35 + 0.95 * backViewKey) * keyInt * 0.38 +
                sssRim * (0.30 + 0.85 * backViewRim) * rimInt * 0.36
            ) * sssBoost * (0.35 + 0.65 * fresnelVelvet) * (1.0 - canalMask * 0.55);

            // Deep cavity darkening inside oscula chimneys and internal canals
            float cavityAO = ao * mix(1.0, 0.42, canalMask) * mix(1.0, 0.72, ostiaMask);

            vec3 directDiff =
                keyCol  * keyInt  * mix(ndl, ndlWrap, 0.35) * mix(0.08, 1.0, sh) +
                fillCol * fillInt * ndf * (0.5 + 0.5 * ao) +
                rimCol  * rimInt  * ndr * (0.35 + 0.65 * fresnelVelvet);

            vec3 envDiff = studioEnv(Nf, uLightMode) * envInt * cavityAO;

            // Subtle warm ground bounce from bench onto lower flanks
            float benchBounce = clamp(0.5 - 0.5 * Nf.y, 0.0, 1.0) * smoothstep(0.85, 0.0, p.y);
            vec3 groundCol = (uLightMode == 1) ? vec3(0.22) : vec3(0.28, 0.24, 0.18);

            col = albedo * (directDiff * mix(0.55, 1.0, cavityAO) + envDiff + groundCol * benchBounce * 0.45)
                + keyCol * spec
                + velvetSheen
                + sssLight;
        }
    }

    // Calibrated exposure + ACES Filmic tone mapping (keeps hero lum cleanly in 12-245)
    col *= 0.92;
    col = acesFilm(col);
    col = pow(col, vec3(1.0 / 2.2));

    // Gentle studio edge vignette
    vec2 qv = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * qv.x * qv.y * (1.0 - qv.x) * (1.0 - qv.y), 0.18);
    col *= vig;

    fragColor = vec4(col, 1.0);
}
