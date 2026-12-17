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
// Constants & Specimen Parameters (ASTM E8 Round Tensile Specimen on V-Blocks)
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float SPEC_Y = 0.72;       // Centerline height of specimen above bench (y=0)
const float R_GAUGE = 0.215;     // Nominal gauge section radius
const float R_GRIP = 0.340;      // Cylindrical grip shoulder radius
const float VBLOCK_X = 1.24;     // Center X of each precision studio V-block
const float VBLOCK_HX = 0.155;   // Half-width of V-block along X
const float VBLOCK_HZ = 0.42;    // Half-depth of V-block along Z
const float VBLOCK_TOP = 0.76;   // Top face Y of V-block

// -----------------------------------------------------------------------------
// Hash & Procedural Noise Helpers
// -----------------------------------------------------------------------------
float hash13(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.zyx + 31.32);
    return fract((p.x + p.y) * p.z);
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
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
    for (int i = 0; i < 3; i++) {
        v += a * noise3(p);
        p = p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

// Smooth cellular dimple field for polycrystalline orange-peel slip rumpling
float orangePeelField(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 g = vec3(float(x), float(y), float(z));
                vec3 cell = i + g;
                vec3 jitter = vec3(
                    hash13(cell + vec3(1.3, 4.7, 2.1)),
                    hash13(cell + vec3(7.1, 2.3, 9.4)),
                    hash13(cell + vec3(3.9, 8.2, 5.6))
                );
                vec3 r = g + 0.15 + 0.70 * jitter - f;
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
    return sqrt(d2) - sqrt(d1);
}

// -----------------------------------------------------------------------------
// Tensile Necking & 45-Degree Luders Shear Band Mechanics
// -----------------------------------------------------------------------------
float getPull() {
    return clamp(uOpen, 0.0, 1.0);
}

// Returns vec2(neckMask, neckRadiusReduction)
vec2 neckingProfile(float x, float pull) {
    float sigma = mix(0.31, 0.215, pull);
    float u = x / sigma;
    // Bridgman-like localized hourglass waist with smooth inflection shoulders
    float g = exp(-0.5 * u * u);
    float core = exp(-0.5 * u * u * 1.65);
    float neckMask = clamp(0.68 * g + 0.32 * core, 0.0, 1.0);
    float depth = mix(0.024, 0.114, smoothstep(0.0, 1.0, pull));
    return vec2(neckMask, depth * neckMask);
}

// Crisp 45-degree diagonal Luders shear bands flanking the neck
// Returns vec2(signedRelief, bandMask)
vec2 ludersBands(vec3 q, float pull) {
    // q is in specimen-local coords: q.y = p.y - SPEC_Y
    float ax = abs(q.x);
    float gaugeHalf = 0.72 + 0.11 * pull;

    // Envelope: strongest flanking the neck shoulders, fading into fillets and dead center
    float outerEnv = 1.0 - smoothstep(gaugeHalf - 0.14, gaugeHalf + 0.02, ax);
    float centerDip = smoothstep(0.03, 0.19, ax);
    float env = outerEnv * mix(0.38, 1.0, centerDip);
    if (env <= 0.001) return vec2(0.0);

    // Subtle polycrystalline waviness so bands feel metallurgical, not sterile
    float warp = (fbm3(q * 9.5 + vec3(2.3, 1.1, 4.7)) - 0.5) * 0.026;

    // Conjugate 45-degree oblique shear planes wrapping the 3D cylinder
    float sA = (q.x + 0.88 * q.y + 0.47 * q.z) * 0.7071 + warp;
    float sB = (q.x - 0.88 * q.y + 0.47 * q.z) * 0.7071 - warp * 0.85;

    // Discrete propagating Luders band centers flanking the neck
    float spread = 1.0 + 0.24 * pull;
    float w1 = mix(0.017, 0.013, pull);
    float w2 = mix(0.022, 0.016, pull);

    float bandMask = 0.0;
    float relief = 0.0;

    // Primary right-flank and left-flank 45-deg bands (sA family)
    float dA1 = sA - 0.24 * spread;
    float dA2 = sA - 0.41 * spread;
    float dA3 = sA + 0.27 * spread;
    float dA4 = sA + 0.45 * spread;

    float bA1 = exp(-(dA1 * dA1) / (w1 * w1));
    float bA2 = exp(-(dA2 * dA2) / (w2 * w2)) * 0.82;
    float bA3 = exp(-(dA3 * dA3) / (w1 * w1));
    float bA4 = exp(-(dA4 * dA4) / (w2 * w2)) * 0.78;

    // Conjugate 45-deg crossing bands (sB family)
    float dB1 = sB - 0.29 * spread;
    float dB2 = sB - 0.47 * spread;
    float dB3 = sB + 0.23 * spread;
    float dB4 = sB + 0.40 * spread;

    float bB1 = exp(-(dB1 * dB1) / (w1 * w1)) * 0.92;
    float bB2 = exp(-(dB2 * dB2) / (w2 * w2)) * 0.72;
    float bB3 = exp(-(dB3 * dB3) / (w1 * w1)) * 0.95;
    float bB4 = exp(-(dB4 * dB4) / (w2 * w2)) * 0.76;

    // Sharp shear-step relief: slight recessed trough with a crisp slip lip
    relief -= 0.85 * (bA1 + bA3 + 0.85 * (bB1 + bB3)) + 0.65 * (bA2 + bA4 + bB2 + bB4);
    relief += 0.35 * (
        (dA1 / w1) * bA1 + (dA3 / w1) * bA3 +
        (dB1 / w1) * bB1 + (dB3 / w1) * bB3
    );

    bandMask = clamp(bA1 + bA2 + bA3 + bA4 + bB1 + bB2 + bB3 + bB4, 0.0, 1.0);
    float strength = mix(0.55, 1.0, smoothstep(0.0, 0.85, pull));
    return vec2(relief * env * strength, bandMask * env * strength);
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------
float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// Specimen SDF (ASTM E8 Round Tensile Bar with Threads, Neck & Luders Relief)
// -----------------------------------------------------------------------------
float sdSpecimen(vec3 p) {
    float pull = getPull();
    vec3 q = p - vec3(0.0, SPEC_Y, 0.0);
    float ax = abs(q.x);
    float r = length(q.yz);

    // Axial zones (elongate slightly with uOpen)
    float stretch = 0.11 * pull;
    float xGaugeEnd = 0.72 + stretch;
    float xFilletEnd = 0.96 + stretch;
    float xThreadStart = 1.44 + stretch;
    float xEnd = 1.98 + stretch;

    // 1. Base radius profile: gauge -> smooth fillet -> grip shoulder
    float tFillet = clamp((ax - xGaugeEnd) / (xFilletEnd - xGaugeEnd), 0.0, 1.0);
    // Concave ASTM transition fillet (quarter-circle-like smooth ramp)
    float filletCurve = 1.0 - sqrt(max(0.0, 1.0 - tFillet * tFillet));
    float baseR = mix(R_GAUGE, R_GRIP, smoothstep(0.0, 1.0, mix(tFillet, filletCurve, 0.55)));

    // 2. Smooth localized hourglass necking constriction at center
    vec2 neck = neckingProfile(q.x, pull);
    float gaugeOnly = 1.0 - smoothstep(xGaugeEnd - 0.10, xGaugeEnd + 0.05, ax);
    baseR -= neck.y * gaugeOnly;

    // 3. Subtle geometric Luders shear band relief on gauge flanks
    vec2 lud = ludersBands(q, pull);
    baseR += lud.x * 0.0028 * gaugeOnly;

    // 4. Precision M-series helical screw threads on outer grip ends
    float threadEnv = smoothstep(xThreadStart, xThreadStart + 0.045, ax)
                    * (1.0 - smoothstep(xEnd - 0.055, xEnd - 0.015, ax));
    float lipScale = 1.0;
    if (threadEnv > 0.001) {
        float pitch = 0.056;
        float phi = atan(q.z, q.y);
        float phase = fract(q.x / pitch + phi / (2.0 * PI));
        // Rounded 60-degree ISO metric thread profile
        float tri = abs(phase - 0.5) * 2.0; // 0 at root, 1 at crest
        float crest = smoothstep(0.08, 0.90, tri);
        float root = smoothstep(0.0, 0.18, tri);
        float prof = mix(root, crest, 0.5);
        // Slightly recessed major diameter at threads with crisp grooves
        baseR -= (0.006 + 0.023 * (1.0 - prof)) * threadEnv;
        lipScale = 0.58;
    }

    // 5. End-face bevel chamfer & lathe center-drill dimple
    float endChamfer = smoothstep(xEnd - 0.032, xEnd, ax) * 0.024;
    baseR -= endChamfer;

    // Bounded cylinder SDF
    vec2 d2 = vec2(r - baseR, ax - xEnd);
    float d = min(max(d2.x, d2.y), 0.0) + length(max(d2, 0.0));

    // Tiny lathe center-drill conical dimple on the two end faces
    if (ax > xEnd - 0.08 && r < 0.09) {
        float dimple = (r - 0.055 + (xEnd - ax) * 0.85) * 0.7;
        d = max(d, -dimple);
    }

    return d * lipScale;
}

// -----------------------------------------------------------------------------
// Studio Precision V-Blocks SDF (Supporting Grip Shoulders Flush on Bench)
// -----------------------------------------------------------------------------
float sdVBlocks(vec3 p) {
    vec3 q = p;
    q.x = abs(q.x) - VBLOCK_X;

    // Main rectangular precision-ground block resting on y = 0..VBLOCK_TOP
    float halfH = VBLOCK_TOP * 0.5;
    vec3 bPos = vec3(q.x, q.y - halfH, q.z);
    float dBlock = sdBox(bPos, vec3(VBLOCK_HX - 0.010, halfH - 0.010, VBLOCK_HZ - 0.010)) - 0.010;

    // Exact 90-degree V-groove tangent to R_GRIP = 0.340 at y = SPEC_Y = 0.72
    // Vertex y_v = SPEC_Y - R_GRIP * sqrt(2) = 0.72 - 0.48083 = 0.23917
    float yVertex = SPEC_Y - R_GRIP * 1.41421356;
    // Distance inside the V-wedge (negative inside the cutout)
    float dV = (abs(q.z) - (q.y - yVertex)) * 0.70710678;
    // Small machining relief slot at bottom of V-groove
    float dRelief = sdBox(vec3(q.x, q.y - (yVertex - 0.012), q.z), vec3(VBLOCK_HX + 0.05, 0.035, 0.045));
    float dCut = min(dV, dRelief);

    // Side clamping slots along the front/back faces of the V-block (classic machinist V-block)
    float dSideSlot = sdBox(vec3(q.x, q.y - 0.30, abs(q.z) - VBLOCK_HZ), vec3(VBLOCK_HX + 0.05, 0.085, 0.065));
    dCut = min(dCut, dSideSlot);

    // Subtract V-groove & clamping slots from block with crisp chamfered edge
    float d = max(dBlock, -dCut);

    // Subtle bottom relief foot pad so it seats cleanly on the bench
    float dBaseNotch = sdBox(vec3(q.x, q.y, q.z), vec3(VBLOCK_HX + 0.05, 0.016, 0.16));
    d = max(d, -dBaseNotch);

    return d;
}

// Hero SDF (Specimen + V-Blocks, excluding bench)
float mapHero(vec3 p) {
    return min(sdSpecimen(p), sdVBlocks(p));
}

// Full Scene SDF
float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule 1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.00055;
    const vec2 k = vec2(1., -1.);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Rule 3: no ph, bias 0.014, tMin 0.025)
// -----------------------------------------------------------------------------
float calcShadow(vec3 p, vec3 N, vec3 L, float maxDist) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    float k = 12.0;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0004) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > maxDist) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient Occlusion (short-range crevice darkening)
float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.042 * float(i);
        float d = map(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.3 * occ, 0.12, 1.0);
}

// -----------------------------------------------------------------------------
// High-Contrast Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, float rough, int lightMode) {
    rd = normalize(rd);

    // Base studio cyclorama: dark neutral backdrop with subtle vertical lift
    vec3 env = mix(vec3(0.055, 0.058, 0.064), vec3(0.16, 0.17, 0.19), smoothstep(-0.15, 0.85, rd.y));

    // Floor bounce for downward reflections
    if (rd.y < 0.0) {
        env = mix(vec3(0.075, 0.078, 0.084), vec3(0.032, 0.034, 0.038), smoothstep(0.0, -0.7, rd.y));
    }

    float blur = mix(0.025, 0.38, rough * rough);

    // 1. Overhead elongated studio strip softbox (runs along specimen X axis)
    float topMask = smoothstep(0.55 - blur, 0.82 + blur, rd.y)
                  * (1.0 - smoothstep(0.18 + blur, 0.52 + blur, abs(rd.z - 0.16)));
    vec3 topCol = vec3(1.00, 0.99, 0.97) * 3.1;

    // 2. Front-left key softbox
    vec3 keyDir = normalize(vec3(-0.52, 0.62, 0.58));
    float keySpot = smoothstep(0.76 - blur * 0.7, 0.94 + blur * 0.15, dot(rd, keyDir));
    vec3 keyCol = vec3(1.00, 0.96, 0.91) * 3.6;

    // 3. Back-right rim kicker strip
    vec3 rimDir = normalize(vec3(0.58, 0.42, -0.69));
    float rimSpot = smoothstep(0.74 - blur * 0.7, 0.95 + blur * 0.15, dot(rd, rimDir));
    vec3 rimCol = vec3(0.86, 0.93, 1.00) * 3.2;

    // 4. Negative-fill black studio flags (crucial for crisp high-contrast metallic sheen!)
    float flagL = smoothstep(0.55, 0.82, dot(rd, normalize(vec3(-0.88, 0.12, -0.20))));
    float flagR = smoothstep(0.58, 0.85, dot(rd, normalize(vec3(0.86, 0.18, 0.35))));
    float flagFrontLow = smoothstep(0.65, 0.90, dot(rd, normalize(vec3(0.0, 0.18, 0.98))));
    float negFill = clamp(max(max(flagL, flagR), flagFrontLow * 0.72), 0.0, 1.0);

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        topCol = vec3(2.9);
        keyCol = vec3(3.4);
        rimCol = vec3(2.8);
    } else if (lightMode == 2) {
        // Grazing raking light: dim overhead, strong low-angle side raker
        topCol *= 0.32;
        keyCol *= 0.25;
        vec3 grazeDir = normalize(vec3(-0.86, 0.24, 0.44));
        float grazeSpot = smoothstep(0.78 - blur * 0.6, 0.96 + blur * 0.12, dot(rd, grazeDir));
        env += vec3(1.00, 0.97, 0.92) * 4.4 * grazeSpot;
        rimCol *= 0.9;
    } else if (lightMode == 3) {
        // Backlit rim: dramatic bright back softbox silhouette + soft front bounce
        topCol *= 0.45;
        keyCol *= 0.30;
        vec3 backDir = normalize(vec3(-0.08, 0.28, -0.95));
        float backBox = smoothstep(0.62 - blur * 0.5, 0.88 + blur * 0.15, dot(rd, backDir));
        env += vec3(0.95, 0.97, 1.00) * 4.6 * backBox;
        rimCol *= 1.35;
    }

    env += topCol * topMask + keyCol * keySpot + rimCol * rimSpot;
    // Apply negative-fill flags (darkens reflections to crisp studio contrast, never pure 0)
    env *= mix(1.0, 0.16, negFill * (1.0 - 0.55 * rough));

    if (lightMode == 1) {
        float l = dot(env, vec3(0.2126, 0.7152, 0.0722));
        env = vec3(l);
    }
    return env;
}

// -----------------------------------------------------------------------------
// PBR Microfacet Shading (GGX + Schlick)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float rough, float shadow) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0001) return vec3(0.0);

    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    float a = max(rough * rough, 0.006);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL * shadow;
}

// -----------------------------------------------------------------------------
// Micro-Surface Normal Perturbation (Lathe Turning + Orange-Peel + Luders)
// -----------------------------------------------------------------------------
float specimenMicroHeight(vec3 q, float pull, float neckMask, float gaugeMask, float threadMask) {
    // 1. Fine lathe-turned circumferential grooves on glossy elastic/shoulder metal
    float latheAtten = (1.0 - 0.85 * neckMask * mix(0.45, 1.0, pull)) * (1.0 - 0.7 * threadMask);
    float lathe = (sin(q.x * 360.0) * 0.6 + sin(q.x * 740.0 + 1.3) * 0.4) * 0.00042 * latheAtten;

    // 2. Polycrystalline orange-peel plastic slip rumpling in the necking waist
    float plasticMask = neckMask * gaugeMask * mix(0.38, 1.0, pull);
    float peel = 0.0;
    if (plasticMask > 0.02) {
        // Axially elongated grains following tensile plastic flow
        vec3 grainCoord = vec3(q.x / (1.0 + 0.45 * pull), q.y, q.z);
        float c1 = orangePeelField(grainCoord * 42.0);
        float c2 = fbm3(grainCoord * 88.0 + vec3(3.1, 7.4, 2.2));
        peel = (c1 * 0.65 + (c2 - 0.5) * 0.55) * 0.0024 * plasticMask;
    }

    // 3. Crisp 45-degree Luders shear band micro-steps & slip lines
    vec2 lud = ludersBands(q, pull);
    float slipLines = sin((q.x + 0.88 * q.y + 0.47 * q.z) * 290.0) * 0.00035 * lud.y;
    float ludMicro = (lud.x * 0.0022 + slipLines) * gaugeMask;

    return lathe + peel + ludMicro;
}

vec3 perturbSpecimenNormal(vec3 p, vec3 N, float pull, float neckMask, float gaugeMask, float threadMask) {
    vec3 q = p - vec3(0.0, SPEC_Y, 0.0);
    const float eps = 0.0014;
    float h0 = specimenMicroHeight(q, pull, neckMask, gaugeMask, threadMask);
    float hx = specimenMicroHeight(q + vec3(eps, 0.0, 0.0), pull, neckMask, gaugeMask, threadMask);
    float hy = specimenMicroHeight(q + vec3(0.0, eps, 0.0), pull, neckMask, gaugeMask, threadMask);
    float hz = specimenMicroHeight(q + vec3(0.0, 0.0, eps), pull, neckMask, gaugeMask, threadMask);
    vec3 grad = vec3(hx - h0, hy - h0, hz - h0) / eps;
    // Project gradient onto tangent plane
    vec3 tGrad = grad - N * dot(grad, N);
    return normalize(N - tGrad * 1.35);
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Scene Shading
// -----------------------------------------------------------------------------
vec3 shade(vec3 p, vec3 V, float tHit, int lightMode) {
    float dHero = mapHero(p);
    // Zero-Bug Rule 2: exact bench classification
    bool isBench = (p.y <= dHero + 0.001);

    vec3 N = calcNormal(p);
    float ao = calcAO(p, N);

    // Light rig configuration by uLightMode
    vec3 L1 = normalize(vec3(-0.48, 0.72, 0.50));
    vec3 C1 = vec3(1.00, 0.96, 0.91) * 2.35;
    vec3 L2 = normalize(vec3(0.62, 0.44, -0.65));
    vec3 C2 = vec3(0.84, 0.92, 1.00) * 1.45;
    vec3 L3 = normalize(vec3(0.08, 0.94, 0.33));
    vec3 C3 = vec3(0.98, 0.98, 1.00) * 0.95;

    if (lightMode == 1) {
        C1 = vec3(2.25);
        C2 = vec3(1.35);
        C3 = vec3(0.95);
    } else if (lightMode == 2) {
        // Grazing raking light across the specimen axis
        L1 = normalize(vec3(-0.84, 0.28, 0.46));
        C1 = vec3(1.00, 0.96, 0.90) * 3.10;
        L2 = normalize(vec3(0.75, 0.25, -0.60));
        C2 = vec3(0.86, 0.92, 1.00) * 1.15;
        C3 = vec3(0.95, 0.96, 1.00) * 0.35;
    } else if (lightMode == 3) {
        // Backlit studio rim
        L1 = normalize(vec3(-0.15, 0.36, -0.92));
        C1 = vec3(0.94, 0.97, 1.00) * 3.20;
        L2 = normalize(vec3(0.68, 0.48, -0.55));
        C2 = vec3(1.00, 0.96, 0.90) * 1.65;
        L3 = normalize(vec3(0.12, 0.55, 0.82));
        C3 = vec3(0.92, 0.94, 0.98) * 0.65;
    }

    vec3 albedo;
    float metallic;
    float rough;

    if (isBench) {
        // Matte dark slate studio tabletop with subtle fine grain
        float grain = fbm3(vec3(p.x * 10.0, 0.0, p.z * 10.0));
        albedo = mix(vec3(0.085, 0.088, 0.094), vec3(0.115, 0.119, 0.126), grain);
        metallic = 0.04;
        rough = mix(0.68, 0.82, grain);
    } else {
        float dSpec = sdSpecimen(p);
        float dVBlk = sdVBlocks(p);
        bool isSpecimen = (dSpec <= dVBlk + 0.0005);

        if (isSpecimen) {
            float pull = getPull();
            vec3 q = p - vec3(0.0, SPEC_Y, 0.0);
            float ax = abs(q.x);
            float stretch = 0.11 * pull;
            float xGaugeEnd = 0.72 + stretch;
            float xThreadStart = 1.44 + stretch;

            float gaugeMask = 1.0 - smoothstep(xGaugeEnd - 0.08, xGaugeEnd + 0.06, ax);
            float threadMask = smoothstep(xThreadStart - 0.01, xThreadStart + 0.04, ax);

            vec2 neck = neckingProfile(q.x, pull);
            float plasticNeck = neck.x * gaugeMask * mix(0.32, 1.0, pull);
            vec2 lud = ludersBands(q, pull);
            float ludMask = lud.y * gaugeMask;

            // Perturb micro-normal for turned steel, orange-peel waist, and crisp 45-deg Luders bands
            N = perturbSpecimenNormal(p, N, pull, neck.x, gaugeMask, threadMask);

            // Mild steel base reflectance: bright silver-steel with subtle warm-cool machining patina
            float microVar = fbm3(q * 18.0);
            vec3 turnedSteel = mix(vec3(0.68, 0.70, 0.73), vec3(0.76, 0.77, 0.79), microVar);

            // Frosty matte plastic-slip appearance in necking zone & Luders shear bands
            vec3 frostySteel = vec3(0.64, 0.65, 0.67);
            vec3 ludersTint = vec3(0.54, 0.56, 0.59);

            // Slight oil-darkening in thread roots
            float r = length(q.yz);
            float threadRoot = threadMask * smoothstep(R_GRIP - 0.008, R_GRIP - 0.028, r);

            albedo = mix(turnedSteel, frostySteel, plasticNeck * 0.72);
            albedo = mix(albedo, ludersTint, ludMask * 0.52);
            albedo *= mix(1.0, 0.52, threadRoot);

            metallic = mix(0.94, 0.78, plasticNeck * 0.65);
            metallic = mix(metallic, 0.74, ludMask * 0.45);
            metallic = mix(metallic, 0.80, threadRoot);

            // Glossy turned brushed steel (0.17) -> frosty satin-matte orange-peel neck (0.48)
            rough = mix(0.17, 0.49, plasticNeck);
            // Crisp matte shear sheen along 45-degree Luders bands
            rough = max(rough, mix(0.17, 0.42, ludMask));
            rough = mix(rough, 0.34, threadMask * 0.55 + threadRoot * 0.45);
        } else {
            // Precision-ground dark blued/gunmetal tool steel V-blocks
            float grind = sin(p.x * 240.0 + p.z * 60.0) * 0.5 + 0.5;
            float micro = fbm3(p * 24.0);
            albedo = mix(vec3(0.15, 0.16, 0.18), vec3(0.21, 0.22, 0.25), 0.6 * micro + 0.4 * grind);
            metallic = 0.82;
            rough = mix(0.28, 0.38, micro);
            // Subtle machined ground-surface normal grain
            vec3 gN = normalize(N + vec3(0.0, (grind - 0.5) * 0.025, (micro - 0.5) * 0.025));
            N = gN;
        }
    }

    if (lightMode == 1) {
        albedo = vec3(dot(albedo, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Direct lights with hero-only soft shadows
    float sh1 = calcShadow(p, N, L1, 6.0);
    float sh2 = calcShadow(p, N, L2, 6.0);
    float sh3 = isBench ? calcShadow(p, N, L3, 4.5) : 1.0;

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, L1, C1, albedo, metallic, rough, sh1);
    col += evalDirectLight(N, V, L2, C2, albedo, metallic, rough, sh2);
    col += evalDirectLight(N, V, L3, C3, albedo, metallic, rough, sh3);

    // Image-Based Studio Environment (Diffuse + Specular Reflection)
    vec3 R = reflect(-V, N);
    float NoV = max(dot(N, V), 0.001);
    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    vec3 F_env = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NoV, 5.0);

    vec3 envSpec = sampleStudioEnv(R, rough, lightMode);
    vec3 envDiff = sampleStudioEnv(N, 0.92, lightMode);

    vec3 kD_env = (1.0 - F_env) * (1.0 - metallic);
    float specAO = clamp(mix(ao, 1.0, 0.35), 0.20, 1.0);
    col += (kD_env * albedo * envDiff * 0.42 * ao) + (F_env * envSpec * 0.68 * specAO);

    // Subtle bench distance vignette fade into studio backdrop
    if (isBench) {
        float fog = 1.0 - exp(-0.011 * tHit * tHit);
        vec3 bg = sampleStudioEnv(vec3(0.0, 0.02, -1.0), 0.85, lightMode) * 0.42;
        col = mix(col, bg, clamp(fog, 0.0, 0.88));
    }

    return col;
}

// -----------------------------------------------------------------------------
// Raymarching & Main Entry
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4 studio view, 1 = ~2.5x macro on neck & Luders bands
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.18, 1.04, 2.02);
        ta = vec3(0.00, SPEC_Y, 0.00);
        fl = 2.15;
    } else {
        ro = vec3(0.60, 1.66, 5.25);
        ta = vec3(0.00, 0.62, 0.00);
        fl = 1.90;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 22.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        col = shade(p, -rd, t, uLightMode);
    } else {
        // Seamless studio cyclorama backdrop
        col = sampleStudioEnv(rd, 0.85, uLightMode) * 0.42;
        // Soft studio horizon glow behind the specimen
        float backGlow = exp(-6.0 * abs(rd.y - 0.02)) * exp(-1.8 * rd.x * rd.x);
        col += vec3(0.06, 0.065, 0.075) * backGlow * (uLightMode == 3 ? 2.4 : 1.0);
        if (uLightMode == 1) {
            col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
        }
    }

    // Gentle optical vignette
    vec2 qv = gl_FragCoord.xy / uResolution.xy - 0.5;
    col *= 1.0 - 0.16 * dot(qv, qv);

    // ACES Filmic Tone Mapping + sRGB Gamma
    col = acesToneMap(col * 1.05);
    col = pow(col, vec3(1.0 / 2.2));

    if (uLightMode == 1) {
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }

    fragColor = vec4(col, 1.0);
}
