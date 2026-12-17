#version 300 es
// Trabecular spongy bone cutaway: 3D proximal femur specimen with dense ivory
// cortical shell cleanly sectioned to expose an anisotropic load-aligned 3D
// trabecular strut lattice and deep marrow cavities on a studio bench.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;
out vec4 fragColor;

const float PI = 3.14159265;
const float FAR = 18.0;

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

float hash31(vec3 p) {
    vec3 q = fract(p * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);
    return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
}

float fbm3(vec3 p) {
    float s = 0.55 * vnoise3(p);
    s += 0.29 * vnoise3(p * 2.07 + vec3(11.3, 5.7, 3.1));
    s += 0.16 * vnoise3(p * 4.19 + vec3(2.9, 17.1, 8.3));
    return s;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    vec3 ba = b - a;
    float baba = max(dot(ba, ba), 1e-6);
    float h = clamp(dot(p - a, ba) / baba, 0.0, 1.0);
    return length(p - a - ba * h) - mix(ra, rb, h);
}

// -----------------------------------------------------------------------------
// Specimen geometry: Proximal femur (shaft, trochanter, neck, head)
// Resting naturally on the studio bench y = 0.0.
// -----------------------------------------------------------------------------
const vec3 P_SHAFT = vec3(-0.96, 0.24, 0.16);
const vec3 P_TROCH = vec3(-0.24, 0.28, -0.04);
const vec3 P_GTROC = vec3(-0.38, 0.34, -0.25);
const vec3 P_NECK  = vec3(0.28,  0.34,  0.02);
const vec3 P_HEAD  = vec3(0.62,  0.32,  0.07);

// Smooth organic outer bone envelope (cortical exterior)
float boneOuter(vec3 p) {
    float dShaft = sdCapsule(p, P_SHAFT, P_TROCH, 0.225, 0.255);
    float dNeck  = sdCapsule(p, P_TROCH, P_NECK,  0.225, 0.182);
    float dHead  = length(p - P_HEAD) - 0.315;
    float dGTroc = length((p - P_GTROC) * vec3(1.0, 1.08, 0.92)) - 0.205;
    // Lesser trochanter subtle bump on inferior-medial side
    float dLTroc = length(p - vec3(-0.34, 0.17, 0.19)) - 0.125;

    float d = smin(dShaft, dNeck, 0.13);
    d = smin(d, dGTroc, 0.14);
    d = smin(d, dLTroc, 0.09);
    d = smin(d, dHead, 0.11);

    // Subtle anatomical surface undulation (muscle attachment ridges & condylar contours)
    float undul = 0.008 * sin(p.x * 6.5 + p.z * 4.2) * cos(p.y * 7.0 - p.x * 3.0);
    d += undul;

    // Clean transverse distal saw-cut at the left end of the shaft
    vec3 sawN = safeNorm(vec3(-0.94, 0.08, 0.33));
    float distalCut = dot(p - vec3(-0.92, 0.24, 0.14), sawN);
    d = smax(d, distalCut, 0.012);

    // Rest cleanly on studio bench y = 0.0 (no penetration below table)
    d = smax(d, -p.y + 0.002, 0.015);
    return d;
}

// Anatomical cutaway plane slicing the front-top of the neck, trochanter & head.
// Negative = inside retained bone; positive = removed cutaway half-space.
float cutawayPlane(vec3 p) {
    float openShift = 0.065 * sat(uOpen);
    // Angled plane facing upward and toward the hero camera
    vec3 cutN = safeNorm(vec3(-0.08, 0.66, 0.75));
    vec3 cutOrigin = vec3(0.06, 0.34, 0.06) - cutN * openShift;
    float plane = dot(p - cutOrigin, cutN);
    // Gentle surgical step so the distal shaft cylinder remains mostly intact
    // while the trochanter, neck, and femoral head are cleanly sectioned open.
    float windowMask = smoothstep(-0.70, -0.26, p.x);
    return mix(plane - 0.24, plane, windowMask);
}

// Cortical wall thickness varies anatomically: thick in shaft/calcar, thin on head
float corticalThickness(vec3 p) {
    float headFade = smoothstep(0.10, 0.56, p.x);
    float calcarBoost = (1.0 - smoothstep(0.12, 0.32, p.y)) * smoothstep(-0.55, 0.15, p.x) * (1.0 - headFade);
    return mix(0.048, 0.024, headFade) + 0.018 * calcarBoost;
}

// Principal stress trajectory coordinates (Wolff's Law):
// Warps space along compressive & tensile arches through the femoral neck.
vec3 stressWarp(vec3 p) {
    vec3 q = p;
    // Arching curvature from inferior neck/calcar up into the superior femoral head
    float neckT = clamp((p.x + 0.35) / 0.95, 0.0, 1.0);
    float arch = 0.24 * sin(neckT * PI * 0.95) - 0.14 * neckT;
    q.y -= arch;
    // Radial fan inside the femoral head toward the articular surface
    vec3 hd = p - P_HEAD;
    float hr = length(hd);
    float headW = exp(-hr * hr * 6.5);
    q.yz += headW * 0.18 * hd.yz;
    // Gentle organic non-periodicity warp so struts look biological, not crystalline
    vec3 w = vec3(
        sin(p.y * 9.3 + p.z * 7.1),
        sin(p.z * 8.7 - p.x * 6.9),
        sin(p.x * 7.8 + p.y * 8.4)
    );
    q += 0.022 * w;
    return q;
}

// True 3D anisotropic open-cell trabecular bone strut lattice SDF.
// Negative = solid bone strut; positive = open marrow cavity.
float trabecularLattice(vec3 p, float dInnerShell) {
    vec3 q = stressWarp(p);

    // Primary load-aligned compressive/tensile gyroid sheets
    // Elongated along principal stress axis (x-dominant with arched tilt)
    vec3 q1 = q;
    q1.xy = rot2(0.28) * q1.xy;
    vec3 f1 = vec3(19.0, 31.0, 29.0);
    vec3 s1 = q1 * f1;
    float g1 = dot(sin(s1), cos(s1.yzx));

    // Secondary intersecting tensile arch gyroid (perforates sheets into rods & struts)
    vec3 q2 = q;
    q2.xy = rot2(-0.62) * q2.xy;
    q2.yz = rot2(0.45) * q2.yz;
    vec3 f2 = vec3(26.0, 24.0, 33.0);
    vec3 s2 = q2 * f2 + vec3(1.7, 2.9, 0.8);
    float g2 = dot(sin(s2), cos(s2.yzx));

    // Fine tertiary cross-trabeculae (smaller delicate struts inside main cavities)
    vec3 s3 = q * vec3(46.0, 44.0, 48.0) + vec3(4.1, 1.3, 2.7);
    float g3 = dot(sin(s3), cos(s3.yzx));

    // Anatomical density modulation:
    // Denser near the endosteal cortical border and femoral head weight-bearing dome;
    // slightly more open in Ward's triangle (central neck) and distal medullary canal.
    float endosteal = exp(-max(-dInnerShell, 0.0) * 26.0);
    float wardsOpen = exp(-dot(p - vec3(-0.08, 0.30, 0.02), p - vec3(-0.08, 0.30, 0.02)) * 18.0);
    float marrowCanal = 1.0 - smoothstep(-0.78, -0.32, p.x);

    float wallT = 0.40 + 0.24 * endosteal - 0.07 * wardsOpen - 0.16 * marrowCanal;
    float poreCut = 0.42 - 0.18 * endosteal + 0.12 * wardsOpen + 0.28 * marrowCanal;

    // Sheet-to-rod conversion: keep solid where |g1| < wallT AND g2 > -poreCut
    // Normalize by conservative gradient bound (~48.0) for Lipschitz <= 1
    float dSheet = (abs(g1) - wallT) / 48.0;
    float dFenest = (poreCut - g2) / 48.0;
    float dPrimary = smax(dSheet, dFenest, 0.008);

    // Secondary tensile rod network
    float dSheet2 = (abs(g2) - (wallT * 0.82)) / 50.0;
    float dFenest2 = ((poreCut + 0.08) - g1) / 50.0;
    float dSecondary = smax(dSheet2, dFenest2, 0.008);

    // Combine intersecting compressive & tensile trabecular arches smoothly
    float dStruts = smin(dPrimary, dSecondary, 0.006);

    // Delicate fine cross-bridges in deeper trabecular web
    float dFine = (abs(g3) - 0.22) / 76.0;
    float dFineBridge = smax(dFine, (0.35 - g1) / 48.0, 0.005);
    dStruts = smin(dStruts, dFineBridge + 0.003, 0.004);

    // Organic strut thickness micro-variation
    dStruts += 0.0018 * sin(p.x * 55.0 + p.y * 43.0) * cos(p.z * 51.0);

    return dStruts;
}

// Distance-only map(p) for fast raymarching, normals, AO, and soft shadows.
float map(vec3 p) {
    float dOut = boneOuter(p);
    float dCut = cutawayPlane(p);
    float thick = corticalThickness(p);
    float dInner = dOut + thick; // negative inside the cancellous core

    // 1. Cortical outer shell (hollowed by dInner, cleanly sectioned by dCut)
    float dShell = max(dOut, -dInner);
    dShell = smax(dShell, dCut, 0.0045);

    // 2. Exact conservative lower-bound pruning for the cancellous trabecular core:
    // dCore >= max(dInner - 0.006, dCut + 0.003) everywhere, so skip only when
    // smin(dShell, dCore, 0.0035) is mathematically identical to dShell.
    float coreLB = max(dInner - 0.006, dCut + 0.003);
    if (coreLB >= dShell + 0.0035) {
        return dShell;
    }

    float dTrab = trabecularLattice(p, dInner);
    // Recess the trabecular cut face very slightly (0.003) behind the crisp cortical rim
    float dTrabClipped = smax(dTrab, dCut + 0.003, 0.003);
    float dCore = max(dInner - 0.006, dTrabClipped);
    // Deepest marrow floor (so rays never leak infinitely inside hollow distal canal)
    float dMarrowFloor = max(dInner + 0.02, dCut + 0.155);
    dCore = min(dCore, dMarrowFloor);
    return smin(dShell, dCore, 0.0035);
}

// Classify hit point for shading (called once at the final surface hit)
// Returns vec3(matID, cavityDepth, corticalRimMask)
// matID: 0 = outer cortical bone, 1 = sawn cortical cross-section, 2 = trabecular struts, 3 = deep marrow cavity
vec3 classifyHit(vec3 p) {
    float dOut = boneOuter(p);
    float dCut = cutawayPlane(p);
    float thick = corticalThickness(p);
    float dInner = dOut + thick;

    float cavityDepth = max(0.0, -dCut);
    // Check if on the distal saw-cut or main cutaway cortical rim
    vec3 sawN = safeNorm(vec3(-0.94, 0.08, 0.33));
    float distalCut = dot(p - vec3(-0.92, 0.24, 0.14), sawN);

    bool inCore = (dInner < 0.002);
    bool onCutRim = (!inCore) && (abs(dCut) < 0.0085 || abs(distalCut) < 0.012);

    if (inCore) {
        float dMarrowFloor = max(dInner + 0.02, dCut + 0.155);
        if (dMarrowFloor < 0.005 && cavityDepth > 0.13) {
            return vec3(3.0, cavityDepth, 0.0);
        }
        return vec3(2.0, cavityDepth, 0.0);
    }
    if (onCutRim) {
        return vec3(1.0, cavityDepth, 1.0);
    }
    return vec3(0.0, cavityDepth, 0.0);
}

// -----------------------------------------------------------------------------
// Raymarching, Normals, Shadows, AO
// -----------------------------------------------------------------------------
float trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 165; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045) return t;
        // Conservative step scaling for trabecular lattice stability
        float stepScale = (d < 0.04) ? 0.68 : 0.85;
        t += max(0.00035, d * stepScale);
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

float softShadow(vec3 ro, vec3 rd, float maxT, float k) {
    float res = 1.0;
    float t = 0.012;
    for (int i = 0; i < 38; i++) {
        float d = map(ro + rd * t);
        if (d < 0.0003) return 0.04;
        res = min(res, clamp(k * d / t, 0.04, 1.0));
        t += clamp(d * 0.72, 0.006, 0.14);
        if (t > maxT) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float weight = 1.0;
    float r = 0.008;
    // Multi-scale AO: tight taps for trabecular pores + wider taps for deep cavities
    for (int i = 0; i < 5; i++) {
        float d = map(p + n * r);
        occ += max(0.0, (r - d) / r) * weight;
        r *= 2.15;
        weight *= 0.62;
    }
    return clamp(1.0 - 0.56 * occ, 0.06, 1.0);
}

// -----------------------------------------------------------------------------
// Procedural Studio Sky (softboxes + negative-fill flags)
// -----------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 c = mix(vec3(0.04, 0.044, 0.052), vec3(0.24, 0.27, 0.31), smoothstep(-0.22, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.025 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.08 + rough * 0.82;

    // Overhead warm key softbox
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.55) - 0.68, abs(uv.y - 0.25) - 0.78));
    // Cool right rim/fill strip
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.28) - 0.22, abs(uv.y + 0.20) - 1.35));
    // Negative-fill black flag for crisp studio contrast
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y + 1.55) - 0.30, abs(uv.x - 0.10) - 1.65));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = (abs(a.x) + abs(a.z) > 1e-6) ? atan(a.z, a.x) : 0.0;
    float sideWin = exp(-sq((az + 1.15) / (0.14 + rough * 0.52))) *
                    smoothstep(-0.35, 0.0, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(1.65) : vec3(1.85, 1.74, 1.58);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.15) : vec3(1.25, 1.48, 1.82);
    vec3 winCol  = (uLightMode == 1) ? vec3(1.20) : vec3(1.35, 1.28, 1.15);

    c += winCol * sideWin;
    c = c * (1.0 - 0.78 * negFlag * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        // Strong backlit softbox behind the specimen
        float backPanel = exp(-sq((az + 1.60) / (0.32 + rough * 0.45))) * smoothstep(-0.15, 0.35, a.y);
        c = c * 0.45 + vec3(2.8, 2.55, 2.2) * backPanel;
    }
    return c;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.02);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.008, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.0, a2 * ndl / max(denom * 4.0 * (ndl + 0.14) * (ndv + 0.14), 1e-5));
}

// -----------------------------------------------------------------------------
// Studio Bench Floor & Contact Shadow
// -----------------------------------------------------------------------------
vec3 benchColor(vec3 p) {
    float grain = vnoise3(vec3(p.xz * 85.0, 0.5)) * 0.5 + vnoise3(vec3(p.xz * 210.0, 1.7)) * 0.5;
    vec3 base = (uLightMode == 1) ? vec3(0.24) : vec3(0.175, 0.180, 0.192);
    return base * (0.94 + 0.10 * grain);
}

// -----------------------------------------------------------------------------
// Main Specimen Shading (Ivory SSS, Osteon Micro-Detail, Trabecular Ochre)
// -----------------------------------------------------------------------------
void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        // Neutral-light grayscale calibration
        keyDir  = safeNorm(vec3(-1.8, 3.2, 2.4) - p * 0.25);
        keyCol  = vec3(1.18);
        fillDir = safeNorm(vec3(2.4, 1.8, 1.0) - p * 0.2);
        fillCol = vec3(0.42);
        rimDir  = safeNorm(vec3(0.4, 2.0, -2.8) - p * 0.2);
        rimCol  = vec3(0.38);
    } else if (uLightMode == 2) {
        // Grazing raking light to accentuate trabecular depth & cut rim
        keyDir  = safeNorm(vec3(-3.4, 0.92, 1.35) - p * 0.2);
        keyCol  = vec3(1.55, 1.44, 1.28);
        fillDir = safeNorm(vec3(2.2, 1.6, 1.5) - p * 0.2);
        fillCol = vec3(0.22, 0.26, 0.34);
        rimDir  = safeNorm(vec3(1.2, 1.2, -2.6) - p * 0.2);
        rimCol  = vec3(0.35, 0.38, 0.44);
    } else if (uLightMode == 3) {
        // Backlit / rim light revealing ivory & thin trabecular translucency
        keyDir  = safeNorm(vec3(0.3, 1.45, -3.2) - p * 0.2);
        keyCol  = vec3(1.65, 1.42, 1.12);
        fillDir = safeNorm(vec3(-2.0, 2.2, 2.2) - p * 0.2);
        fillCol = vec3(0.26, 0.30, 0.38);
        rimDir  = safeNorm(vec3(2.4, 1.1, -1.8) - p * 0.2);
        rimCol  = vec3(0.85, 0.72, 0.56);
    } else {
        // Studio hero lighting: warm key softbox + cool fill + crisp rim
        keyDir  = safeNorm(vec3(-1.9, 3.1, 2.3) - p * 0.22);
        keyCol  = vec3(1.32, 1.22, 1.08);
        fillDir = safeNorm(vec3(2.6, 1.9, 0.8) - p * 0.2);
        fillCol = vec3(0.34, 0.41, 0.52);
        rimDir  = safeNorm(vec3(0.6, 2.1, -2.7) - p * 0.2);
        rimCol  = vec3(0.55, 0.52, 0.48);
    }
}

vec3 shadeBone(vec3 p, vec3 n, vec3 rd, float tHit, float pxSize, float fwGrad) {
    vec3 cls = classifyHit(p);
    float matID = cls.x;
    float cavityDepth = cls.y;

    // Clamped fwidth-filtered micro-detail attenuation (anti-aliased at all distances)
    float aaScale = clamp(fwGrad, pxSize * 0.6, pxSize * 3.5);
    float microFade = 1.0 - smoothstep(0.0012, 0.0075, aaScale);

    // Procedural bone micro-detail (osteon pores, Haversian striations, trabecular grain)
    float mottle = fbm3(p * 6.5);
    float stria  = sin(p.x * 18.0 + p.y * 85.0 + 3.0 * mottle) * 0.5 + 0.5;
    float osteon = vnoise3(p * 110.0);
    float finePore = smoothstep(0.76, 0.90, vnoise3(p * 155.0 + vec3(3.2, 1.7, 5.1)));

    // Subtle micro-normal perturbation filtered by microFade
    vec3 nPerturb = vec3(
        vnoise3(p * 95.0 + vec3(0.3, 0.0, 0.0)) - vnoise3(p * 95.0 - vec3(0.3, 0.0, 0.0)),
        vnoise3(p * 95.0 + vec3(0.0, 0.3, 0.0)) - vnoise3(p * 95.0 - vec3(0.0, 0.3, 0.0)),
        vnoise3(p * 95.0 + vec3(0.0, 0.0, 0.3)) - vnoise3(p * 95.0 - vec3(0.0, 0.0, 0.3))
    );
    float bumpAmp = (matID == 0.0) ? 0.06 : ((matID == 1.0) ? 0.09 : 0.14);
    n = safeNorm(n + nPerturb * bumpAmp * microFade);

    // Base albedo & roughness per anatomical tissue zone
    vec3 albedo;
    float rough;
    float sssAmt;

    if (matID < 0.5) {
        // Outer dense ivory cortical shell
        vec3 ivoryLight = vec3(0.86, 0.80, 0.69);
        vec3 ivoryWarm  = vec3(0.72, 0.63, 0.49);
        albedo = mix(ivoryWarm, ivoryLight, 0.45 + 0.45 * mottle);
        albedo *= 0.96 + 0.05 * stria * microFade;
        albedo *= 1.0 - 0.14 * finePore * microFade;
        rough = 0.31 + 0.08 * (1.0 - mottle);
        sssAmt = 0.32;
    } else if (matID < 1.5) {
        // Cleanly sectioned cortical bone cross-section (lamellar ivory)
        float lamella = 0.5 + 0.5 * sin(boneOuter(p) * 320.0 + mottle * 4.5);
        vec3 cutIvory = mix(vec3(0.84, 0.77, 0.64), vec3(0.92, 0.86, 0.74), 0.5 + 0.4 * lamella * microFade);
        // Subtle Haversian osteon pinholes on cut face
        float haversian = smoothstep(0.80, 0.93, osteon);
        albedo = cutIvory * (1.0 - 0.22 * haversian * microFade);
        rough = 0.36;
        sssAmt = 0.28;
    } else if (matID < 2.5) {
        // Anisotropic 3D trabecular bone struts: warm ivory on outer tips -> rich ochre deep inside
        float depthT = sat(cavityDepth / 0.125);
        vec3 strutOuter = vec3(0.83, 0.74, 0.58);
        vec3 strutMid   = vec3(0.62, 0.44, 0.26);
        vec3 strutDeep  = vec3(0.24, 0.13, 0.07);
        albedo = mix(strutOuter, strutMid, smoothstep(0.0, 0.58, depthT));
        albedo = mix(albedo, strutDeep, smoothstep(0.52, 1.0, depthT));
        albedo *= 0.90 + 0.18 * mottle;
        rough = 0.42 + 0.12 * depthT;
        // Thin trabecular struts transmit warm subsurface light
        sssAmt = 0.55 * (1.0 - 0.65 * depthT);
    } else {
        // Deepest marrow cavity recess
        albedo = vec3(0.11, 0.055, 0.032) * (0.85 + 0.3 * mottle);
        rough = 0.62;
        sssAmt = 0.08;
    }

    if (uLightMode == 1) {
        // Neutral grayscale mode preserving anatomical value contrast
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(mix(0.18, 0.74, sat(lum)));
    }

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + n * 0.0028, keyDir, 2.2, 6.5);
    float ao = calcAO(p, n);

    // Extra deep-cavity ambient attenuation inside trabecular pores
    float cavityAtten = (matID >= 2.0) ? exp(-cavityDepth * 7.5) : 1.0;
    float combinedAO = ao * mix(0.22, 1.0, cavityAtten);

    vec3 v = -rd;
    float ndl = max(dot(n, keyDir), 0.0);
    float ndf = max(dot(n, fillDir), 0.0);
    float ndr = max(dot(n, rimDir), 0.0);

    // Warm ivory-ochre subsurface scattering (wrapped diffuse + backlit transmission)
    float wrapKey = sat((dot(n, keyDir) + 0.42) / 1.42);
    vec3 sssTint = (uLightMode == 1) ? vec3(0.55) : vec3(0.88, 0.52, 0.24);
    float backScatter = safePow(sat(dot(v, -keyDir) * 0.5 + 0.5), 3.0) * (0.35 + 0.65 * (1.0 - ndl));
    // Measure local thickness along key light for true thin-strut transmission
    float thinCheck = sat(1.0 + map(p + keyDir * 0.025) * 28.0);
    vec3 sss = sssTint * sssAmt * (
        0.24 * wrapKey * (0.35 + 0.65 * sh) * keyCol +
        0.48 * backScatter * thinCheck * keyCol * ((uLightMode == 3) ? 1.8 : 0.7)
    );

    // Diffuse
    vec3 hemiAmb = (uLightMode == 1)
        ? mix(vec3(0.14), vec3(0.30), 0.5 + 0.5 * n.y)
        : mix(vec3(0.12, 0.10, 0.09), vec3(0.28, 0.30, 0.34), 0.5 + 0.5 * n.y);

    vec3 diff = albedo * (
        hemiAmb * combinedAO +
        keyCol * ndl * sh +
        fillCol * ndf * (0.35 + 0.65 * combinedAO) +
        rimCol * ndr * (0.45 + 0.55 * combinedAO)
    );

    // Fresnel + studio specular reflection
    float ndv = sat(dot(n, v));
    float F = 0.036 + 0.964 * safePow(1.0 - ndv, 5.0);
    vec3 refl = reflect(rd, n);
    vec3 env = studioSky(refl, p, rough);

    vec3 spec = (
        keyCol  * ggxSpec(n, v, keyDir,  rough) * sh +
        fillCol * ggxSpec(n, v, fillDir, rough) * 0.75 +
        rimCol  * ggxSpec(n, v, rimDir,  rough) * 0.85
    );

    vec3 col = diff + sss * combinedAO + F * (env * (0.32 + 0.68 * sh) * combinedAO + spec * (0.55 + 0.45 * combinedAO));
    return max(vec3(0.0), col);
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
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera & Per-Sample Render
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.06 * sin(uTime * 0.7);
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the femoral neck cortical-to-trabecular cutaway
        ro = vec3(0.02 + sway * 0.4, 1.02, 1.06);
        ta = vec3(0.14, 0.34, 0.02);
        focal = 4.35;
    } else {
        // Hero 3/4 studio framing showing full proximal femur resting on bench
        ro = vec3(-0.08 + sway, 1.78, 2.28);
        ta = vec3(-0.08, 0.27, 0.02);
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
    float t = trace(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        vec3 n = calcNormal(p, clamp(pxSize * 0.75, 0.0005, 0.0022));
        return shadeBone(p, n, rd, t, pxSize, fwHint);
    }

    // Background / studio bench
    if (floorT >= FAR) {
        vec3 bg = studioSky(rd, vec3(0.0), 0.75) * 0.22;
        return bg;
    }

    vec3 fp = ro + rd * floorT;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    // Raymarched soft shadow + tight contact AO directly under bone resting points
    float sh = softShadow(fp + vec3(0.0, 0.004, 0.0), keyDir, 2.6, 5.2);
    float contactD = boneOuter(fp + vec3(0.0, 0.015, 0.0));
    float contactAO = smoothstep(-0.01, 0.22, contactD);
    contactAO = mix(0.32, 1.0, contactAO);

    // Subtle studio pool-of-light vignette on bench
    float vig = 0.42 + 0.65 * exp(-0.14 * dot(fp.xz - vec2(-0.05, 0.05), fp.xz - vec2(-0.05, 0.05)));
    vec3 bCol = benchColor(fp);
    vec3 nFloor = vec3(0.0, 1.0, 0.0);

    vec3 floorLit = bCol * vig * (
        0.26 * contactAO +
        0.74 * max(keyDir.y, 0.0) * keyCol * sh * (0.45 + 0.55 * contactAO) +
        0.22 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    // Subtle grazing reflection on matte studio bench
    float ndv = sat(-rd.y);
    float F = 0.02 + 0.16 * safePow(1.0 - ndv, 4.0);
    floorLit += F * studioSky(reflect(rd, nFloor), fp, 0.68) * 0.18 * sh * contactAO * vig;

    // Gentle distance fog blending bench seamlessly into studio cyclorama
    float fog = smoothstep(3.8, 13.5, floorT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.11) : vec3(0.085, 0.090, 0.102);
    return mix(max(vec3(0.0), floorLit), bgCol, fog);
}

void main() {
    // Compute fwidth in uniform control flow for silhouette-clean micro-detail AA
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    // 2-tap rotated grid supersampling for crisp edges & trabecular struts
    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 1.12);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
