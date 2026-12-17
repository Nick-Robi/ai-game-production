#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// 04_volcanic_pumice_vesicles.glsl
// Angular fractured chunk of pale gray-cream rhyolitic volcanic pumice
// resting on a dark studio bench: multi-scale directional stretched gas
// vesicles, razor-thin vitreous bubble walls with micro-glints, dusty-dark
// interior cavities, and uOpen geological cross-section slicing.
// ============================================================================

const float PI = 3.14159265359;

// --- Fast deterministic 3D hashes ---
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

// --- Smooth 3D value noise & fBm ---
float vnoise(vec3 p) {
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

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.80,  0.60,  0.00,
        -0.60,  0.80,  0.00,
         0.00,  0.00,  1.00
    );
    for (int i = 0; i < 3; i++) {
        v += a * vnoise(p);
        p = rot * p * 2.04 + vec3(13.7, 7.1, 19.3);
        a *= 0.5;
    }
    return v;
}

float fbm4(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.80,  0.60,  0.00,
        -0.60,  0.80,  0.00,
         0.00,  0.00,  1.00
    );
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = rot * p * 2.03 + vec3(11.3, 5.7, 17.9);
        a *= 0.5;
    }
    return v;
}

// --- Smooth boolean operators ---
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// --- Volcanic flow-aligned coordinate transform ---
// Aligns X with the eruption shear/stretch vector so vesicles elongate
// naturally along slightly curved flow bands.
vec3 toFlowSpace(vec3 p) {
    const mat3 flowMat = mat3(
         0.832,  0.416,  0.367,
        -0.464,  0.884,  0.056,
        -0.301, -0.217,  0.929
    );
    vec3 q = flowMat * (p - vec3(0.0, 0.58, 0.0));
    // Gentle magma-flow streamline curvature
    q.y += 0.055 * sin(q.x * 2.6 + q.z * 1.4);
    q.z += 0.045 * cos(q.x * 2.2 - q.y * 1.7);
    return q;
}

// --- Fast 8-neighbor (2x2x2) 3D jittered Voronoi sphere cavity field ---
// Returns vec2(dClosest, dSecondClosest) in cell-local distance units.
// Jitter is kept within [0.20, 0.80] so 2x2x2 around floor(p - 0.5) is exact.
vec2 vesicleLayer(vec3 p, float density, float rMin, float rMax, vec3 seedOffset) {
    vec3 base = floor(p - 0.5);
    float d1 = 1e5;
    float d2 = 1e5;

    for (int z = 0; z <= 1; z++) {
        for (int y = 0; y <= 1; y++) {
            for (int x = 0; x <= 1; x++) {
                vec3 cell = base + vec3(float(x), float(y), float(z));
                vec3 h = hash33(cell + seedOffset);
                float occ = hash13(cell * 1.73 + seedOffset + 4.19);
                if (occ > density) continue;

                vec3 center = cell + mix(vec3(0.20), vec3(0.80), h);
                float rad = mix(rMin, rMax, fract(h.x * 7.13 + h.z * 3.71));
                float d = length(p - center) - rad;

                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }
    return vec2(d1, d2);
}

// --- Angular fractured pumice outer hull (before vesicle carving) ---
float mapRockHull(vec3 p) {
    vec3 q = p - vec3(0.0, 0.58, 0.0);

    // Conchoidal fracture displacement (low + medium angular ridges)
    float nLow = fbm3(q * 1.75 + vec3(2.4, 1.1, 3.7)) - 0.5;
    float nRidge = abs(vnoise(q * 3.8 + vec3(5.2, 2.9, 1.4)) - 0.5);
    float disp = nLow * 0.145 + (0.25 - nRidge) * 0.045;

    // 11 tilted cleavage planes forming an asymmetric angular specimen
    float d = -1e5;
    d = smax(d, dot(q, normalize(vec3( 0.00,  0.96,  0.28))) - 0.54, 0.055); // upper-front roof
    d = smax(d, dot(q, normalize(vec3( 0.35,  0.88, -0.32))) - 0.50, 0.055); // upper-back slope
    d = smax(d, dot(q, normalize(vec3(-0.78,  0.56,  0.26))) - 0.56, 0.048); // left upper facet
    d = smax(d, dot(q, normalize(vec3( 0.86,  0.34,  0.38))) - 0.62, 0.048); // right front facet
    d = smax(d, dot(q, normalize(vec3( 0.72,  0.22, -0.66))) - 0.58, 0.050); // right rear facet
    d = smax(d, dot(q, normalize(vec3(-0.88, -0.18, -0.44))) - 0.56, 0.048); // left rear cliff
    d = smax(d, dot(q, normalize(vec3(-0.62, -0.22,  0.75))) - 0.58, 0.045); // front-left face
    d = smax(d, dot(q, normalize(vec3( 0.18, -0.12,  0.98))) - 0.55, 0.045); // front cleavage face
    d = smax(d, dot(q, normalize(vec3(-0.14,  0.08, -0.98))) - 0.54, 0.050); // rear face
    d = smax(d, dot(q, normalize(vec3( 0.58, -0.68,  0.44))) - 0.56, 0.050); // lower-right chamfer
    d = smax(d, dot(q, normalize(vec3(-0.55, -0.72, -0.42))) - 0.56, 0.050); // lower-left chamfer

    d += disp;

    // Grounded flat-ish base resting cleanly on studio bench y = 0
    float basePlane = -p.y + 0.002 + 0.008 * vnoise(p * 7.0);
    d = smax(d, basePlane, 0.022);
    return d;
}

// --- Geological cross-section slice plane controlled by uOpen (0..1) ---
float mapSlicePlane(vec3 p) {
    float openAmt = clamp(uOpen, 0.0, 1.0);
    if (openAmt <= 0.0001) return -10.0;
    vec3 nSlice = normalize(vec3(0.28, 0.18, 0.943));
    float offset = mix(0.84, -0.06, openAmt);
    float microSaw = (vnoise(p * 18.0) - 0.5) * 0.003;
    return dot(p - vec3(0.0, 0.56, 0.0), nSlice) - offset + microSaw;
}

// --- Multi-scale directional stretched vesicle cavity SDF ---
// Returns negative values inside gas cavities, positive in solid volcanic glass.
float mapVesicles(vec3 p) {
    vec3 q = toFlowSpace(p);

    // Scale 1: Macro elongated gas caverns (2.2:1 stretch along flow X)
    vec3 s1 = vec3(2.25, 4.95, 4.95);
    vec2 v1 = vesicleLayer(q * s1, 0.68, 0.24, 0.44, vec3(1.3, 4.7, 9.1));
    float d1 = v1.x / 4.95;

    // Scale 2: Meso frothy bubbles packing the septa (1.85:1 stretch)
    vec3 s2 = vec3(5.6, 10.4, 10.4);
    vec2 v2 = vesicleLayer(q * s2, 0.82, 0.22, 0.41, vec3(21.7, 13.2, 5.9));
    float d2 = v2.x / 10.4;

    // Scale 3: Fine micro-vesicles creating frothy volcanic glass texture (1.45:1)
    vec3 s3 = vec3(14.5, 21.0, 21.0);
    vec2 v3 = vesicleLayer(q * s3, 0.86, 0.20, 0.37, vec3(47.1, 31.8, 19.4));
    float d3 = v3.x / 21.0;

    // Union of all cavity scales (smin merges adjacent coalescing bubbles)
    float dCav = smin(d1, d2, 0.008);
    dCav = smin(dCav, d3, 0.0035);
    return dCav;
}

// --- Complete hero pumice SDF ---
float mapHero(vec3 p) {
    // Fast bounding sphere early-out around the pumice chunk
    float dBound = length(p - vec3(0.0, 0.58, 0.0)) - 1.18;
    if (dBound > 0.14) return dBound;

    float dHull = mapRockHull(p);
    float dSlice = mapSlicePlane(p);
    float dBody = smax(dHull, dSlice, 0.006);

    // Only evaluate multi-scale vesicles near or inside the rock hull
    if (dBody > 0.08) return dBody;

    float dCav = mapVesicles(p);
    // Boolean subtraction of gas vesicles with tiny smooth lip for glassy rims
    float dPumice = smax(dBody, -dCav, 0.0045);
    return dPumice;
}

// --- Full scene SDF (bench at y = 0 + hero pumice) ---
float map(vec3 p) {
    float dBench = p.y;
    float dHero = mapHero(p);
    return min(dBench, dHero);
}

// --- Unit-weight tetrahedral normal (zero-bug rule #1) ---
vec3 calcNormal(vec3 p) {
    const float e = 0.00075;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// --- Clean hero-only soft shadow (zero-bug rule #3: no ph!) ---
float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// --- Multi-scale cavity ambient occlusion ---
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 6; i++) {
        float h = 0.012 + 0.038 * float(i) * float(i) * 0.42;
        float d = map(p + n * h);
        occ += clamp((h - d) / h, 0.0, 1.0) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 0.72 * occ, 0.06, 1.0);
}

// --- Studio environment with overhead/side softboxes + negative-fill flags ---
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = rd.y;
    // Neutral studio cyclorama base
    vec3 col = mix(vec3(0.032, 0.033, 0.036), vec3(0.078, 0.080, 0.085), smoothstep(-0.2, 0.75, y));

    if (lightMode == 0) {
        // Hero: warm-neutral key softbox upper-left-front, cool fill right, crisp rim
        float keyBox = smoothstep(0.68, 0.90, dot(rd, normalize(vec3(-0.62, 0.66, 0.42))));
        float fillBox = smoothstep(0.55, 0.86, dot(rd, normalize(vec3(0.76, 0.42, 0.49))));
        float rimStrip = smoothstep(0.74, 0.93, dot(rd, normalize(vec3(0.18, 0.58, -0.79))));
        float topScrim = smoothstep(0.50, 0.92, y);

        col += vec3(1.15, 1.11, 1.05) * keyBox * 1.45;
        col += vec3(0.52, 0.57, 0.65) * fillBox * 0.55;
        col += vec3(0.95, 0.97, 1.02) * rimStrip * 0.95;
        col += vec3(0.22, 0.23, 0.25) * topScrim;

        // Negative-fill flags on lower sides to carve contrast on vitreous bubble walls
        float negLeft = smoothstep(0.72, 0.94, dot(rd, normalize(vec3(-0.92, -0.05, -0.38))));
        float negRight = smoothstep(0.72, 0.94, dot(rd, normalize(vec3(0.94, -0.08, -0.32))));
        col *= 1.0 - 0.72 * max(negLeft, negRight);
    } else if (lightMode == 1) {
        // Pure neutral grayscale studio calibration
        float keyBox = smoothstep(0.68, 0.90, dot(rd, normalize(vec3(-0.58, 0.68, 0.45))));
        float fillBox = smoothstep(0.55, 0.86, dot(rd, normalize(vec3(0.74, 0.44, 0.50))));
        float rimStrip = smoothstep(0.75, 0.94, dot(rd, normalize(vec3(0.12, 0.58, -0.80))));
        col = vec3(mix(0.036, 0.085, smoothstep(-0.2, 0.8, y)));
        col += vec3(1.38) * keyBox;
        col += vec3(0.42) * fillBox;
        col += vec3(0.82) * rimStrip;
        float negFlag = smoothstep(0.74, 0.95, abs(rd.x) * (1.0 - abs(rd.y)));
        col *= 1.0 - 0.65 * negFlag;
    } else if (lightMode == 2) {
        // Grazing raking side strip softbox
        float rakeBox = smoothstep(0.76, 0.94, dot(rd, normalize(vec3(-0.94, 0.24, 0.24))));
        float weakFill = smoothstep(0.50, 0.85, dot(rd, normalize(vec3(0.68, 0.55, 0.48))));
        col *= 0.65;
        col += vec3(1.25, 1.18, 1.08) * rakeBox * 1.65;
        col += vec3(0.28, 0.31, 0.36) * weakFill * 0.45;
        float negTop = smoothstep(0.65, 0.92, dot(rd, normalize(vec3(0.25, 0.88, -0.40))));
        col *= 1.0 - 0.60 * negTop;
    } else {
        // Backlit translucent rim softbox
        float backBox = smoothstep(0.60, 0.88, dot(rd, normalize(vec3(-0.12, 0.42, -0.90))));
        float bounceFill = smoothstep(0.45, 0.85, dot(rd, normalize(vec3(0.10, 0.32, 0.94))));
        col *= 0.70;
        col += vec3(1.32, 1.24, 1.12) * backBox * 1.85;
        col += vec3(0.32, 0.34, 0.38) * bounceFill * 0.48;
        float negSide = smoothstep(0.70, 0.94, abs(rd.x));
        col *= 1.0 - 0.68 * negSide;
    }

    return col;
}

// --- GGX microfacet specular helper ---
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// --- ACES filmic tone mapping ---
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// --- Micro-vesicle bump perturbation for crisp vitreous glass glints ---
vec3 perturbPumiceNormal(vec3 p, vec3 N, float cavityMask) {
    vec3 q = toFlowSpace(p);
    // Fine frothy glass filaments aligned with flow direction
    vec3 qs = q * vec3(28.0, 48.0, 48.0);
    const float e = 0.08;
    float c0 = fbm3(qs);
    float cx = fbm3(qs + vec3(e, 0.0, 0.0)) - c0;
    float cy = fbm3(qs + vec3(0.0, e, 0.0)) - c0;
    float cz = fbm3(qs + vec3(0.0, 0.0, e)) - c0;
    vec3 grad = vec3(cx, cy, cz) / e;
    // Remove component parallel to N
    grad -= N * dot(grad, N);
    float strength = mix(0.20, 0.12, cavityMask);
    return normalize(N - grad * strength);
}

// --- Local vesicle structural diagnostics at the shaded hit point ---
void inspectPumicePoint(vec3 p, out float cavityDepth, out float rimMask, out float septumMask, out float cutMask) {
    float dHull = mapRockHull(p);
    float dSlice = mapSlicePlane(p);
    float dBody = smax(dHull, dSlice, 0.006);

    // Deeper inside the original hull => deeper inside a carved vesicle
    cavityDepth = clamp(-dBody / 0.16, 0.0, 1.0);

    // Clean geological cut surface mask
    cutMask = (uOpen > 0.001) ? smoothstep(0.025, 0.002, abs(dSlice)) * step(dHull, 0.01) : 0.0;

    // Inspect vesicle layers to locate razor-thin septa (where two bubbles nearly meet)
    vec3 q = toFlowSpace(p);
    vec2 v1 = vesicleLayer(q * vec3(2.25, 4.95, 4.95), 0.68, 0.24, 0.44, vec3(1.3, 4.7, 9.1));
    vec2 v2 = vesicleLayer(q * vec3(5.6, 10.4, 10.4), 0.82, 0.22, 0.41, vec3(21.7, 13.2, 5.9));

    float sep1 = smoothstep(0.28, 0.02, abs(v1.y - v1.x));
    float sep2 = smoothstep(0.32, 0.03, abs(v2.y - v2.x));
    septumMask = clamp(max(sep1, sep2 * 0.85), 0.0, 1.0);

    // Razor-thin vitreous bubble rim where cavity opens onto hull or cut plane
    rimMask = smoothstep(0.032, 0.002, abs(dBody)) * smoothstep(0.04, 0.0, min(v1.x / 4.95, v2.x / 10.4));
    rimMask = clamp(rimMask + septumMask * 0.55, 0.0, 1.0);
}

// --- Lighting configuration per uLightMode ---
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 L3, out vec3 C3) {
    if (mode == 0) {
        // Hero 3-point museum studio
        L1 = normalize(vec3(-0.62, 0.66, 0.42));
        C1 = vec3(2.35, 2.26, 2.12);
        L2 = normalize(vec3(0.78, 0.42, 0.46));
        C2 = vec3(0.68, 0.74, 0.84);
        L3 = normalize(vec3(0.18, 0.54, -0.82));
        C3 = vec3(1.35, 1.38, 1.44);
    } else if (mode == 1) {
        // Pure neutral grayscale studio
        L1 = normalize(vec3(-0.58, 0.68, 0.45));
        C1 = vec3(2.30);
        L2 = normalize(vec3(0.75, 0.44, 0.49));
        C2 = vec3(0.68);
        L3 = normalize(vec3(0.14, 0.56, -0.82));
        C3 = vec3(1.15);
    } else if (mode == 2) {
        // Low-angle raking grazing light
        L1 = normalize(vec3(-0.94, 0.22, 0.25));
        C1 = vec3(2.85, 2.68, 2.45);
        L2 = normalize(vec3(0.68, 0.54, 0.49));
        C2 = vec3(0.45, 0.49, 0.56);
        L3 = normalize(vec3(0.28, 0.42, -0.86));
        C3 = vec3(0.82, 0.85, 0.90);
    } else {
        // Backlit translucent rim lighting
        L1 = normalize(vec3(-0.14, 0.42, -0.90));
        C1 = vec3(2.95, 2.78, 2.52);
        L2 = normalize(vec3(0.52, 0.58, 0.62));
        C2 = vec3(0.55, 0.58, 0.64);
        L3 = normalize(vec3(-0.76, 0.36, -0.54));
        C3 = vec3(1.45, 1.40, 1.32);
    }
}

vec3 shadePBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0, float shadow) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F = F_Schlick(VoH, F0);
    float D = D_GGX(NoH, rough);
    float G = G_SchlickGGX(NoV, NoL, rough);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 0.001);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL * shadow;
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    // --- Camera setup (uCamMode: 0=hero, 1=~2.5x macro) ---
    float sway = sin(uTime * 0.24) * 0.14;
    vec3 target;
    vec3 ro;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro inspection of stretched vesicles & glassy septa
        float ang = 0.38 + sway * 0.55;
        target = vec3(0.06, 0.62, 0.18 - uOpen * 0.16);
        ro = target + vec3(sin(ang) * 1.28, 0.34, cos(ang) * 1.28);
        focal = 2.65;
    } else {
        // Hero museum 3/4 view
        float ang = 0.42 + sway;
        target = vec3(0.0, 0.54, 0.0);
        ro = vec3(sin(ang) * 3.05, 1.38, cos(ang) * 3.05);
        focal = 2.15;
    }

    vec3 fwd = normalize(target - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * focal + right * uv.x + up * uv.y);

    // --- Raymarching ---
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00055) {
            hit = true;
            break;
        }
        t += d * 0.78;
        if (t > tMax) break;
    }

    vec3 col;
    if (!hit) {
        col = sampleStudioEnv(rd, uLightMode);
    } else {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-bug rule #2: exact bench detection
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;

        vec3 L1, C1, L2, C2, L3, C3;
        getLights(uLightMode, L1, C1, L2, C2, L3, C3);

        float ao = calcAO(p, N);
        // Zero-bug rule #3: clean hero-only soft shadow, bias p+N*0.014, tMin=0.025
        float sh1 = calcSoftShadow(p + N * 0.014, L1, 0.025, 4.5, 14.0);
        float sh3 = calcSoftShadow(p + N * 0.014, L3, 0.025, 4.5, 10.0);

        if (isBench) {
            // --- Dark matte mineral studio bench ---
            float grain = fbm4(p * 11.5);
            float microGrain = vnoise(p * 52.0);
            float radial = exp(-dot(p.xz, p.xz) * 0.14);

            vec3 benchAlbedo = vec3(0.044, 0.046, 0.050) * (0.86 + 0.28 * grain) * (0.94 + 0.12 * microGrain);
            benchAlbedo *= mix(0.65, 1.08, radial);
            float benchRough = mix(0.52, 0.68, grain);
            vec3 F0 = vec3(0.035);

            // Subtle tabletop micro-normal
            vec3 Nb = normalize(N + vec3(vnoise(p * 38.0) - 0.5, 0.0, vnoise(p * 38.0 + 7.1) - 0.5) * 0.035);

            col = vec3(0.0);
            col += shadePBR(Nb, V, L1, C1, benchAlbedo, benchRough, F0, sh1);
            col += shadePBR(Nb, V, L2, C2, benchAlbedo, benchRough, F0, 0.85);
            col += shadePBR(Nb, V, L3, C3, benchAlbedo, benchRough, F0, sh3);

            // Studio environment reflection & ambient fill
            vec3 R = reflect(-V, Nb);
            vec3 envSpec = sampleStudioEnv(R, uLightMode);
            vec3 envDiff = sampleStudioEnv(Nb, uLightMode);
            vec3 Fv = F_Schlick(max(dot(Nb, V), 0.0), F0);
            col += benchAlbedo * envDiff * 0.55 * ao;
            col += envSpec * Fv * (1.0 - benchRough) * 0.55 * ao;

            // Gentle studio horizon mist so bench blends into dark cyclorama
            float distFade = smoothstep(4.0, 12.5, t);
            col = mix(col, sampleStudioEnv(rd, uLightMode), distFade);
        } else {
            // --- Rhyolitic volcanic pumice specimen ---
            float cavityDepth, rimMask, septumMask, cutMask;
            inspectPumicePoint(p, cavityDepth, rimMask, septumMask, cutMask);

            vec3 qFlow = toFlowSpace(p);
            vec3 Np = perturbPumiceNormal(p, N, cavityDepth);

            // Pale gray-cream rhyolitic glass matrix with subtle flow banding
            float band = fbm3(vec3(qFlow.x * 1.4, qFlow.y * 5.8, qFlow.z * 5.8));
            float fineVar = fbm4(qFlow * 16.0);
            float speck = smoothstep(0.86, 0.94, vnoise(qFlow * 42.0)); // tiny dark biotite/obsidian phenocrysts

            vec3 creamGlass = vec3(0.79, 0.76, 0.70);
            vec3 ashGray = vec3(0.58, 0.57, 0.54);
            vec3 paleRim = vec3(0.86, 0.84, 0.79);
            vec3 deepDust = vec3(0.16, 0.155, 0.148);

            vec3 albedo = mix(ashGray, creamGlass, smoothstep(0.28, 0.72, band));
            albedo *= 0.90 + 0.20 * fineVar;
            // Freshly sliced geological interior is slightly cleaner and crisper
            albedo = mix(albedo, vec3(0.82, 0.80, 0.75) * (0.92 + 0.16 * fineVar), cutMask * 0.45);
            // Razor-thin frothy rims catch lighter chalky-vitreous scatter
            albedo = mix(albedo, paleRim, rimMask * 0.32);
            // Deep interior cavities transition to dusty-dark volcanic ash
            albedo = mix(albedo, deepDust, smoothstep(0.08, 0.88, cavityDepth) * 0.78);
            // Tiny dark volcanic mineral specks
            albedo = mix(albedo, vec3(0.11, 0.105, 0.10), speck * 0.55 * (1.0 - cavityDepth));

            // Roughness: frothy matrix is matte-satin, bubble walls & rims are glassy
            float baseRough = mix(0.66, 0.42, rimMask);
            baseRough = mix(baseRough, 0.78, cavityDepth * 0.65);
            baseRough = clamp(baseRough - 0.10 * septumMask, 0.22, 0.85);
            vec3 F0 = vec3(0.042); // volcanic glass IOR ~ 1.50

            // Direct PBR studio lights
            col = vec3(0.0);
            col += shadePBR(Np, V, L1, C1, albedo, baseRough, F0, sh1);
            col += shadePBR(Np, V, L2, C2, albedo, baseRough, F0, 0.82);
            col += shadePBR(Np, V, L3, C3, albedo, baseRough, F0, sh3);

            // Vitreous micro-glints on razor-thin volcanic glass bubble walls
            float sparkleNoise = vnoise(qFlow * 78.0 + Np * 2.4);
            float glintMask = smoothstep(0.68, 0.92, sparkleNoise) * (0.35 + 0.65 * rimMask) * (1.0 - cavityDepth * 0.65);
            vec3 H1 = normalize(V + L1);
            vec3 H3 = normalize(V + L3);
            float glint1 = pow(max(dot(Np, H1), 0.0), 96.0) * sh1;
            float glint3 = pow(max(dot(Np, H3), 0.0), 80.0) * sh3;
            col += (C1 * glint1 + C3 * glint3) * glintMask * 0.55;

            // Semi-translucent thin-wall vitreous subsurface scattering
            // Probe local rock thickness along key & back light directions
            float thick1 = clamp(1.0 + mapHero(p + L1 * 0.055) * 14.0, 0.0, 1.0);
            float thick3 = clamp(1.0 + mapHero(p + L3 * 0.055) * 14.0, 0.0, 1.0);
            float thinness = clamp((0.35 + 0.65 * rimMask) * (0.4 + 0.6 * septumMask), 0.0, 1.0);
            float backScatter1 = pow(clamp(dot(V, -L1 + Np * 0.35), 0.0, 1.0), 3.0) * thick1;
            float backScatter3 = pow(clamp(dot(V, -L3 + Np * 0.35), 0.0, 1.0), 3.0) * thick3;
            vec3 sssTint = vec3(0.95, 0.86, 0.72);
            float sssBoost = (uLightMode == 3) ? 1.55 : 0.72;
            col += sssTint * (C1 * backScatter1 + C3 * backScatter3) * thinness * sssBoost * 0.42;

            // Studio sky diffuse & glossy vitreous rim reflection
            vec3 R = reflect(-V, Np);
            vec3 envDiff = sampleStudioEnv(Np, uLightMode);
            vec3 envSpec = sampleStudioEnv(R, uLightMode);
            vec3 Fv = F_Schlick(max(dot(Np, V), 0.0), F0);

            // Cavity darkening preserves deep cavernous contrast without crushing to 0
            float cavAO = ao * mix(1.0, 0.34, smoothstep(0.15, 0.95, cavityDepth));
            col += albedo * envDiff * 0.68 * cavAO;
            col += envSpec * Fv * mix(0.28, 0.85, rimMask) * ao;

            // Subtle bench bounce onto lower pumice facets
            float downMask = clamp(-Np.y * 0.5 + 0.5, 0.0, 1.0);
            col += albedo * vec3(0.05, 0.052, 0.056) * downMask * ao;
        }
    }

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Exposure & ACES filmic tone mapping (keeps hero lum cleanly in 12..245)
    col *= 0.92;
    col = acesToneMap(col);
    // Gentle studio floor lift to prevent 0% pure black pixels in deepest cavities
    col = mix(vec3(0.022), col, 0.978);
    // sRGB gamma encode
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
