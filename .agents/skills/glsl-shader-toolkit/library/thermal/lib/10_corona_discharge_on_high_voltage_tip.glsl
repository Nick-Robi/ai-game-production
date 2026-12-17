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
// Constants & Geometry Parameters
// ============================================================================
const float PI = 3.14159265359;
const float TAU = 6.28318530718;
const vec3 TIP_POS = vec3(0.0, 2.18, 0.0);

// Material IDs
const int MAT_BENCH     = 0;
const int MAT_BASE      = 1; // Dark gunmetal machined base & hex bolts
const int MAT_PORCELAIN = 2; // Glazed ribbed HV porcelain insulator
const int MAT_STEEL     = 3; // Polished machined stainless steel (cap, toroid, needle)

// ============================================================================
// Hash & Procedural Noise
// ============================================================================
float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(mix(hash13(i + vec3(0, 0, 0)), hash13(i + vec3(1, 0, 0)), f.x),
            mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
        mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x),
            mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y),
        f.z
    );
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        v += a * hash12(floor(p));
        vec2 f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        vec2 i2 = floor(p);
        float n = mix(
            mix(hash12(i2), hash12(i2 + vec2(1.0, 0.0)), f.x),
            mix(hash12(i2 + vec2(0.0, 1.0)), hash12(i2 + vec2(1.0, 1.0)), f.x),
            f.y
        );
        v = v - a * hash12(i2) + a * n;
        p = m * p * 2.07;
        a *= 0.5;
    }
    return v;
}

// ============================================================================
// SDF Primitives & Smooth Booleans
// ============================================================================
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float sdCylinder(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCappedCone(vec3 p, float h, float r1, float r2) {
    vec2 q = vec2(length(p.xz), p.y);
    vec2 k1 = vec2(r2, h);
    vec2 k2 = vec2(r2 - r1, 2.0 * h);
    vec2 ca = vec2(q.x - min(q.x, (q.y < 0.0) ? r1 : r2), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / dot(k2, k2), 0.0, 1.0);
    float s = (cb.x < 0.0 && ca.y < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(dot(ca, ca), dot(cb, cb)));
}

float sdRoundCone(vec3 p, float r1, float r2, float h) {
    vec2 q = vec2(length(p.xz), p.y);
    float b = clamp((r1 - r2) / h, -0.999, 0.999);
    float a = sqrt(1.0 - b * b);
    float k = dot(q, vec2(-b, a));
    if (k < 0.0) return length(q) - r1;
    if (k > a * h) return length(q - vec2(0.0, h)) - r2;
    return dot(q, vec2(a, b)) - r1;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdHexPrism(vec3 p, vec2 h) {
    const vec3 k = vec3(-0.8660254, 0.5, 0.57735);
    p = abs(p);
    p.xz -= 2.0 * min(dot(k.xy, p.xz), 0.0) * k.xy;
    vec2 d = vec2(
        length(p.xz - vec2(clamp(p.x, -k.z * h.x, k.z * h.x), h.x)) * sign(p.z - h.x),
        p.y - h.y
    );
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

// ============================================================================
// Hero Apparatus SDF (Grounded at y = 0.0)
// ============================================================================
// Returns vec2(distance, materialID)
vec2 mapHeroMat(vec3 p) {
    float rXZ = length(p.xz);

    // 1. Dark Gunmetal Grounding Plinth & Bolts (y = 0.0 .. 0.145)
    float dFlange = sdCylinder(p - vec3(0.0, 0.042, 0.0), 0.69, 0.036) - 0.008;
    float dCollar = sdRoundCone(p - vec3(0.0, 0.08, 0.0), 0.54, 0.48, 0.065) - 0.006;
    float dBase = min(dFlange, dCollar);

    // 6 radial hex bolts on the flange
    float ang6 = atan(p.z, p.x);
    float sec6 = floor(ang6 / (TAU / 6.0) + 0.5) * (TAU / 6.0);
    vec2 bp = mat2(cos(sec6), sin(sec6), -sin(sec6), cos(sec6)) * p.xz;
    vec3 pBolt = vec3(bp.x - 0.605, p.y - 0.095, bp.y);
    float dBolt = sdHexPrism(pBolt, vec2(0.036, 0.018)) - 0.003;
    dBase = min(dBase, dBolt);

    vec2 res = vec2(dBase, float(MAT_BASE));

    // 2. Glazed Porcelain Ribbed Insulator Pedestal (y = 0.14 .. 1.18)
    float dCore = sdRoundCone(p - vec3(0.0, 0.14, 0.0), 0.285, 0.215, 1.04);

    // 5 sculpted porcelain umbrella sheds (ribs) with gentle taper & rain-shed profile
    float dSheds = 1e5;
    for (int i = 0; i < 5; i++) {
        float fi = float(i);
        float cy = 0.26 + fi * 0.205;
        float shedR = 0.495 - fi * 0.018;
        // Asymmetric umbrella shed: sloped top, gently curved outer rim
        vec3 q = p - vec3(0.0, cy, 0.0);
        float rimDrop = 0.024 * smoothstep(0.20, shedR, rXZ);
        q.y += rimDrop;
        // Exact NaN-free capped cone with rounded ceramic lip
        float dDisk = sdCappedCone(q, 0.022, shedR, shedR * 0.72) - 0.014;
        dSheds = min(dSheds, dDisk);
    }
    float dPorcelain = smin(dCore, dSheds, 0.038);

    if (dPorcelain < res.x) {
        res = vec2(dPorcelain, float(MAT_PORCELAIN));
    }

    // 3. Machined Stainless-Steel Cap, Grading Toroid & HV Discharge Needle
    // Stepped mounting cap on top of porcelain (y = 1.17 .. 1.39)
    float dCapBase = sdRoundCone(p - vec3(0.0, 1.17, 0.0), 0.265, 0.255, 0.12) - 0.006;
    float dCapChamfer = sdRoundCone(p - vec3(0.0, 1.29, 0.0), 0.255, 0.175, 0.095) - 0.005;
    float dSteel = smin(dCapBase, dCapChamfer, 0.012);

    // HV Corona Grading Toroid (Stress-control ring at y = 1.38)
    float dToroid = sdTorus(p - vec3(0.0, 1.38, 0.0), vec2(0.44, 0.068));
    dSteel = min(dSteel, dToroid);

    // 3 radial struts connecting central cap to grading toroid (120 deg apart)
    float ang3 = atan(p.z, p.x);
    float sec3 = floor(ang3 / (TAU / 3.0) + 0.5) * (TAU / 3.0);
    vec2 sp = mat2(cos(sec3), sin(sec3), -sin(sec3), cos(sec3)) * p.xz;
    vec3 pStrut = vec3(sp.x, p.y, sp.y);
    float dStrut = sdCapsule(pStrut, vec3(0.16, 1.34, 0.0), vec3(0.41, 1.38, 0.0), 0.026);
    dSteel = smin(dSteel, dStrut, 0.016);

    // Needle Collet Chuck (y = 1.38 .. 1.54)
    float dChuck = sdRoundCone(p - vec3(0.0, 1.38, 0.0), 0.135, 0.105, 0.155) - 0.004;
    dSteel = smin(dSteel, dChuck, 0.01);

    // Sharp Precision HV Discharge Needle (y = 1.53 .. 2.18)
    // Lower taper + ultra-fine upper needle tip
    float dNeedleLower = sdRoundCone(p - vec3(0.0, 1.53, 0.0), 0.088, 0.032, 0.36);
    float dNeedleUpper = sdRoundCone(p - vec3(0.0, 1.88, 0.0), 0.032, 0.0075, 0.295);
    float dNeedle = smin(dNeedleLower, dNeedleUpper, 0.015);
    dSteel = smin(dSteel, dNeedle, 0.008);

    if (dSteel < res.x) {
        res = vec2(dSteel, float(MAT_STEEL));
    }

    return res;
}

float mapHero(vec3 p) {
    return mapHeroMat(p).x;
}

// ============================================================================
// Normals, Soft Shadow & AO (Zero-Bug Rules Enforced)
// ============================================================================
// Rule 1: Unit-weight tetrahedral normals
vec3 calcHeroNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.00055;
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Rule 3: Clean hero-only soft shadow (no ph), tMin=0.025, step max(h, 0.015)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.001) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.055 * float(i);
        float d = min(p.y + h * n.y, mapHero(p + n * h));
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.1 * occ, 0.08, 1.0);
}

// ============================================================================
// Studio Sky Environment (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = rd.y;

    // Base dark laboratory cyclorama gradient (never pure black)
    vec3 baseLow  = vec3(0.032, 0.035, 0.044);
    vec3 baseMid  = vec3(0.052, 0.058, 0.072);
    vec3 baseHigh = vec3(0.075, 0.082, 0.100);

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        baseLow  = vec3(0.055);
        baseMid  = vec3(0.095);
        baseHigh = vec3(0.145);
    } else if (lightMode == 2) {
        // Grazing: deeper moody studio
        baseLow  = vec3(0.024, 0.026, 0.032);
        baseMid  = vec3(0.038, 0.042, 0.052);
        baseHigh = vec3(0.055, 0.060, 0.074);
    } else if (lightMode == 3) {
        // Backlit: cool silhouette cyclorama
        baseLow  = vec3(0.028, 0.032, 0.042);
        baseMid  = vec3(0.050, 0.058, 0.078);
        baseHigh = vec3(0.082, 0.092, 0.118);
    }

    vec3 col = mix(baseLow, baseMid, smoothstep(-0.15, 0.25, y));
    col = mix(col, baseHigh, smoothstep(0.25, 0.85, y));

    // Studio softbox panels
    vec3 keyDir  = normalize(vec3(-0.62, 0.58, 0.52));
    vec3 rimDir  = normalize(vec3( 0.74, 0.44, -0.50));
    vec3 topDir  = normalize(vec3( 0.05, 0.96, 0.26));
    vec3 backDir = normalize(vec3(-0.10, 0.28, -0.95));

    float keyBox = smoothstep(0.76, 0.94, dot(rd, keyDir));
    float rimBox = smoothstep(0.80, 0.95, dot(rd, rimDir));
    float topBox = smoothstep(0.78, 0.95, dot(rd, topDir));
    float backBox = smoothstep(0.74, 0.94, dot(rd, backDir));

    // Negative-fill flags on left/right horizon for sculpted metallic contrast
    float negFlagL = smoothstep(0.65, 0.88, dot(rd, normalize(vec3(-0.92, 0.10, -0.35))));
    float negFlagR = smoothstep(0.68, 0.90, dot(rd, normalize(vec3( 0.90, 0.08,  0.42))));
    float negMask = 1.0 - 0.65 * max(negFlagL, negFlagR);
    col *= negMask;

    if (lightMode == 0) {
        col += vec3(0.92, 0.95, 1.02) * keyBox * 1.45;
        col += vec3(0.78, 0.88, 1.05) * rimBox * 1.15;
        col += vec3(0.85, 0.90, 0.98) * topBox * 0.65;
    } else if (lightMode == 1) {
        col += vec3(1.0) * keyBox * 1.70;
        col += vec3(1.0) * rimBox * 1.15;
        col += vec3(1.0) * topBox * 0.85;
    } else if (lightMode == 2) {
        vec3 grazeDir = normalize(vec3(0.95, 0.18, 0.22));
        float grazeBox = smoothstep(0.82, 0.96, dot(rd, grazeDir));
        col += vec3(1.00, 0.96, 0.92) * grazeBox * 2.10;
        col += vec3(0.70, 0.80, 0.96) * rimBox * 0.55;
    } else {
        col += vec3(0.88, 0.94, 1.08) * backBox * 2.40;
        col += vec3(0.72, 0.84, 1.02) * rimBox * 1.25;
        col += vec3(0.75, 0.80, 0.90) * topBox * 0.45;
    }

    return col;
}

// ============================================================================
// Corona Discharge Physics & Volumetric Plasma Integration
// ============================================================================
float coronaFlicker(float t) {
    // 60Hz AC hum + stochastic HV ionization crackle
    float ac = 0.92 + 0.08 * sin(t * 24.0);
    float n1 = sin(t * 17.3 + 1.1) * sin(t * 31.7 + 0.4);
    float n2 = hash11(floor(t * 18.0));
    return clamp(ac + 0.10 * n1 + 0.08 * (n2 - 0.5), 0.72, 1.22);
}

// Compute distance from point q (relative to TIP_POS) to a single branching streamer
// Returns vec2(trunkBrightness, branchBrightness)
vec2 evalStreamer(vec3 q, int idx, float voltage, float t) {
    float fi = float(idx);
    // Keep hero (voltage=0) visibly active with crisp St. Elmo's tufts; voltage=1 cranks vigorous
    float v = mix(0.38, 1.0, voltage);
    float thresh = fi / 8.0;
    float activeMask = smoothstep(thresh * 0.72 - 0.14, thresh * 0.72 + 0.18, v);
    if (activeMask <= 0.001) return vec2(0.0);

    // Per-streamer stochastic flicker & phase
    float seed = fi * 13.71 + 4.3;
    float timeSlot = floor(t * (7.0 + 4.0 * hash11(seed)) + seed);
    float jitter = hash11(timeSlot + seed * 3.1);
    float flicker = 0.65 + 0.35 * sin(t * (14.0 + fi * 2.7) + seed) * (0.6 + 0.4 * jitter);

    // Base launch direction radiating upward & outward from needle tip
    float az = fi * 2.399963 + 0.22 * sin(t * 2.1 + fi * 1.9); // Golden angle spread
    float elev = mix(0.24, 0.86, hash11(seed + 1.7));
    float fan = mix(0.72, 1.12, v);
    vec3 dir = normalize(vec3(cos(az) * (1.0 - elev * 0.58) * fan, elev + 0.24, sin(az) * (1.0 - elev * 0.58) * fan));

    // Streamer length grows vigorously with voltage
    float baseLen = mix(0.24, 0.78, pow(v, 0.9)) * (0.72 + 0.42 * hash11(seed + 5.2));
    float s = dot(q, dir);
    if (s < -0.02 || s > baseLen + 0.14) return vec2(0.0);

    float sc = clamp(s, 0.0, baseLen);
    float u = sc / max(baseLen, 0.001);

    // Organic electric-field kink/writhing along the trunk
    vec3 upRef = abs(dir.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
    vec3 t1 = normalize(cross(dir, upRef));
    vec3 t2 = cross(dir, t1);

    float wiggleAmp = 0.062 * u * (0.55 + 0.65 * v);
    float w1 = sin(u * 9.5 - t * 9.0 + seed) * 0.65 + sin(u * 21.0 + t * 15.0 + seed * 2.0) * 0.35;
    float w2 = cos(u * 8.2 - t * 7.5 + seed * 1.3) * 0.65 + sin(u * 19.0 - t * 13.0 + seed) * 0.35;
    vec3 spinePt = dir * sc + t1 * (w1 * wiggleAmp) + t2 * (w2 * wiggleAmp) + vec3(0.0, 0.045 * u * u, 0.0);

    float dTrunk = length(q - spinePt);
    float radius = mix(0.022, 0.009, pow(u, 0.7));
    float pulse = 0.76 + 0.24 * sin(u * 12.0 - t * 22.0 + seed);
    float fade = smoothstep(1.0, 0.12, u) * smoothstep(-0.015, 0.02, s);
    // Crisp filament core + soft plasma sheath so rays never step over streamers
    float core = exp(-dTrunk / (radius * 0.55));
    float aura = 0.42 * exp(-dTrunk / (radius * 1.45));
    float trunkGlow = (core + aura) * fade * pulse * activeMask * flicker;

    // Secondary Y-fork branch splitting off at ~38-58% of trunk length
    float branchGlow = 0.0;
    float forkU = 0.34 + 0.22 * hash11(seed + 9.4);
    if (u > forkU - 0.10) {
        float forkS = forkU * baseLen;
        vec3 forkOrigin = dir * forkS + t1 * (sin(forkU * 9.5 - t * 9.0 + seed) * 0.65 * 0.062 * forkU * (0.55 + 0.65 * v));
        vec3 bDir = normalize(dir + t1 * (0.56 * (hash11(seed + 2.3) > 0.5 ? 1.0 : -1.0)) + t2 * 0.30 + vec3(0.0, 0.16, 0.0));
        float bLen = baseLen * (0.52 - 0.10 * forkU);
        vec3 qb = q - forkOrigin;
        float sb = dot(qb, bDir);
        if (sb > -0.015 && sb < bLen + 0.08) {
            float sbc = clamp(sb, 0.0, bLen);
            float ub = sbc / max(bLen, 0.001);
            vec3 bSpine = bDir * sbc + t2 * (sin(ub * 11.0 - t * 11.0 + seed * 1.7) * 0.032 * ub);
            float dBranch = length(qb - bSpine);
            float bRad = mix(0.015, 0.007, ub);
            float bFade = smoothstep(1.0, 0.10, ub) * smoothstep(0.0, 0.035, sb) * smoothstep(0.32, 0.62, v);
            branchGlow = (exp(-dBranch / (bRad * 0.60)) + 0.35 * exp(-dBranch / (bRad * 1.50))) * bFade * activeMask * flicker;
        }
    }

    return vec2(trunkGlow, branchGlow);
}

// Integrate volumetric corona plasma along camera ray from tNear to tFar
vec3 integrateCorona(vec3 ro, vec3 rd, float tMax, float voltage, float t, float coronaVis) {
    if (coronaVis <= 0.001) return vec3(0.0);

    // Generous bounding sphere around needle tip and streamer plume
    vec3 center = TIP_POS + vec3(0.0, mix(0.16, 0.28, voltage), 0.0);
    float boundR = mix(0.58, 1.15, voltage);

    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - boundR * boundR;
    float disc = b * b - c;
    if (disc < 0.0) return vec3(0.0);

    float sqrtD = sqrt(disc);
    float t0 = max(0.05, -b - sqrtD);
    float t1 = min(tMax, -b + sqrtD);
    if (t1 <= t0) return vec3(0.0);

    const int STEPS = 64;
    float dt = (t1 - t0) / float(STEPS);
    // Subtle ray dither to eliminate banding
    float dither = hash12(gl_FragCoord.xy + fract(t) * 37.0);
    float rayT = t0 + dt * dither;

    float flk = coronaFlicker(t);
    vec3 accum = vec3(0.0);

    // Plasma palette: hot lavender-white core, electric blue-violet body, deep UV-violet aura
    vec3 colCore   = vec3(0.88, 0.84, 1.00);
    vec3 colMid    = vec3(0.44, 0.34, 1.00);
    vec3 colUV     = vec3(0.38, 0.10, 0.90);
    vec3 colBlue   = vec3(0.24, 0.46, 1.00);

    for (int i = 0; i < STEPS; i++) {
        vec3 p = ro + rd * rayT;
        vec3 q = p - TIP_POS;
        float rTip = length(q);
        // Smooth radial falloff to 0 before bounding sphere edge (zero hard circle)
        float sphereFade = smoothstep(boundR, boundR * 0.35, length(p - center));

        // 1. Tight ionized corona sheath hugging the sharp needle tip & upper taper
        float dNeedleSeg = sdCapsule(p, vec3(0.0, 1.94, 0.0), TIP_POS, 0.006);
        float sheathScale = mix(0.016, 0.036, voltage);
        float sheath = exp(-max(dNeedleSeg, 0.0) / sheathScale) * smoothstep(-0.26, 0.02, q.y);
        float tipBead = exp(-rTip / mix(0.026, 0.055, voltage));

        // 2. Soft UV atmospheric ionization halo around tip (faded cleanly inside boundR)
        float haloR = mix(0.11, 0.28, voltage);
        float nHalo = 0.78 + 0.22 * vnoise3(q * 7.5 - vec3(0.0, t * 2.4, 0.0));
        float halo = exp(-rTip / haloR) * nHalo * mix(0.22, 0.62, voltage) * sphereFade;

        // 3. Branching St. Elmo's-fire brush streamers
        float strMain = 0.0;
        float strFork = 0.0;
        if (q.y > -0.05 && sphereFade > 0.001) {
            for (int s = 0; s < 8; s++) {
                vec2 sv = evalStreamer(q, s, voltage, t);
                strMain += sv.x;
                strFork += sv.y;
            }
        }

        // Combine emission with physically evocative color temperature
        vec3 eSheath = mix(colUV, colCore, clamp(tipBead * 1.15, 0.0, 1.0)) * (sheath * 2.0 + tipBead * 3.4) * mix(0.60, 1.25, voltage) * sphereFade;
        vec3 eHalo   = mix(colUV, colMid, 0.35) * halo * 0.68;
        vec3 eStr    = (mix(colBlue, colCore, clamp(strMain * 0.55, 0.0, 1.0)) * strMain * 12.0
                     + mix(colUV, colBlue, 0.55) * strFork * 8.5) * sphereFade;

        accum += (eSheath + eHalo + eStr) * dt * flk;
        rayT += dt;
    }

    return accum * coronaVis;
}

// ============================================================================
// PBR GGX Shading Helpers
// ============================================================================
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k);
    float gL = NoL / (NoL * (1.0 - k) + k);
    return gV * gL;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 shadeLight(vec3 N, vec3 V, vec3 L, vec3 radiance, vec3 albedo, float metallic, float rough, float clearcoat) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;

    // Optional glazed porcelain clearcoat lobe
    vec3 ccSpec = vec3(0.0);
    if (clearcoat > 0.01) {
        float ccD = D_GGX(NoH, 0.025);
        float ccG = G_Smith(NoV, NoL, 0.14);
        vec3 ccF = F_Schlick(VoH, vec3(0.055));
        ccSpec = clearcoat * (ccD * ccG * ccF) / (4.0 * NoV * NoL + 0.001);
    }

    return (diff + spec + ccSpec) * radiance * NoL;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Main Shader Entry
// ============================================================================
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);
    float voltage = clamp(uOpen, 0.0, 1.0);
    float coronaVis = (uLightMode == 1) ? 0.0 : 1.0;

    // Camera setup: uCamMode 0 = Hero 3/4 view, 1 = ~2.5x Macro on needle tip & toroid
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(0.98, 2.08, 1.52);
        ta = vec3(0.0, 2.04, 0.0);
        focal = 2.45;
    } else {
        ro = vec3(2.85, 1.95, 4.35);
        ta = vec3(0.0, 1.12, 0.0);
        focal = 2.05;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * focal);

    // Raymarch scene: hero apparatus + studio bench plane (y = 0)
    float t = 0.0;
    float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        float dScene = min(p.y, dHero);
        if (dScene < 0.0007) {
            hit = true;
            break;
        }
        t += dScene;
        if (t > tMax) break;
    }

    vec3 col = sampleStudioEnv(rd, uLightMode);
    float hitDist = tMax;

    if (hit) {
        hitDist = t;
        vec3 p = ro + rd * t;
        vec2 heroData = mapHeroMat(p);
        float dHero = heroData.x;

        // Rule 2: Exact bench classification
        bool isBench = (p.y <= dHero + 0.001);
        int matID = isBench ? MAT_BENCH : int(heroData.y + 0.5);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcHeroNormal(p);
        vec3 V = -rd;

        // Material properties
        vec3 albedo = vec3(0.5);
        float metallic = 0.0;
        float rough = 0.5;
        float clearcoat = 0.0;

        if (matID == MAT_BENCH) {
            // Dark satin slate / anodized lab bench with subtle micro-grain
            float grain = fbm2(p.xz * 12.0);
            float fine  = fbm2(p.xz * 48.0);
            albedo = mix(vec3(0.048, 0.052, 0.060), vec3(0.072, 0.077, 0.088), grain);
            rough = mix(0.32, 0.46, fine);
            metallic = 0.06;
        } else if (matID == MAT_BASE) {
            // Bead-blasted dark gunmetal steel plinth & hex bolts
            float micro = fbm2(vec2(atan(p.z, p.x) * 8.0, p.y * 40.0));
            albedo = mix(vec3(0.16, 0.17, 0.19), vec3(0.22, 0.23, 0.26), micro);
            metallic = 0.82;
            rough = 0.34;
        } else if (matID == MAT_PORCELAIN) {
            // High-gloss glazed HV porcelain insulator (cool dove-ivory ceramic)
            float subtleVar = 0.96 + 0.04 * sin(p.y * 18.0);
            albedo = vec3(0.68, 0.71, 0.75) * subtleVar;
            metallic = 0.0;
            rough = 0.24;
            clearcoat = 0.95;
        } else {
            // Machined polished stainless steel (cap, grading toroid, sharp needle)
            // Fine circumferential lathe turning lines
            float lathe = sin(p.y * 280.0) * 0.5 + 0.5;
            albedo = vec3(0.84, 0.86, 0.89);
            metallic = 0.96;
            rough = mix(0.11, 0.19, lathe);
            // Extra-bright mirror polish on the grading toroid and needle tip
            if (p.y > 1.85 || length(p.xz) > 0.34) {
                rough = mix(0.08, 0.14, lathe);
            }
        }

        // Pure neutral grayscale override for uLightMode == 1
        if (uLightMode == 1) {
            float l = dot(albedo, vec3(0.299, 0.587, 0.114));
            albedo = vec3(l);
        }

        // Studio lighting setup per uLightMode
        vec3 keyDir, rimDir, fillDir;
        vec3 keyCol, rimCol, fillCol;
        if (uLightMode == 0) {
            keyDir  = normalize(vec3(-0.62, 0.62, 0.48));
            rimDir  = normalize(vec3( 0.72, 0.46, -0.52));
            fillDir = normalize(vec3( 0.20, 0.92,  0.34));
            keyCol  = vec3(1.55, 1.60, 1.72);
            rimCol  = vec3(1.10, 1.24, 1.48);
            fillCol = vec3(0.32, 0.36, 0.44);
        } else if (uLightMode == 1) {
            keyDir  = normalize(vec3(-0.60, 0.64, 0.48));
            rimDir  = normalize(vec3( 0.72, 0.46, -0.52));
            fillDir = normalize(vec3( 0.15, 0.94,  0.30));
            keyCol  = vec3(1.85);
            rimCol  = vec3(1.20);
            fillCol = vec3(0.45);
        } else if (uLightMode == 2) {
            // Grazing raking light
            keyDir  = normalize(vec3( 0.94, 0.22,  0.24));
            rimDir  = normalize(vec3(-0.76, 0.35, -0.54));
            fillDir = normalize(vec3( 0.00, 0.95,  0.30));
            keyCol  = vec3(2.15, 2.05, 1.95);
            rimCol  = vec3(0.55, 0.65, 0.82);
            fillCol = vec3(0.18, 0.20, 0.26);
        } else {
            // Backlit silhouette
            keyDir  = normalize(vec3(-0.12, 0.36, -0.92));
            rimDir  = normalize(vec3( 0.78, 0.42, -0.46));
            fillDir = normalize(vec3(-0.45, 0.72,  0.52));
            keyCol  = vec3(2.35, 2.50, 2.85);
            rimCol  = vec3(1.30, 1.45, 1.75);
            fillCol = vec3(0.22, 0.26, 0.34);
        }

        // Rule 3: Soft shadows with bias p + N * 0.014
        vec3 shadowOrig = p + N * 0.014;
        float shKey = calcSoftShadow(shadowOrig, keyDir, 6.0, 10.0);
        float shRim = calcSoftShadow(shadowOrig, rimDir, 6.0, 12.0);
        float ao    = calcAO(p, N);

        vec3 Lo = vec3(0.0);
        Lo += shadeLight(N, V, keyDir,  keyCol  * shKey, albedo, metallic, rough, clearcoat);
        Lo += shadeLight(N, V, rimDir,  rimCol  * shRim, albedo, metallic, rough, clearcoat);
        Lo += shadeLight(N, V, fillDir, fillCol * ao,    albedo, metallic, rough, clearcoat);

        // Image-based studio reflection & ambient fill
        vec3 R = reflect(-V, N);
        vec3 envRefl = sampleStudioEnv(R, uLightMode);
        vec3 envDiff = sampleStudioEnv(N, uLightMode);
        vec3 F0 = mix(vec3(0.04), albedo, metallic);
        vec3 F_env = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - max(dot(N, V), 0.0), 0.0, 1.0), 5.0);

        vec3 ambDiff = (1.0 - F_env) * (1.0 - metallic) * albedo * envDiff * 0.85;
        vec3 ambSpec = F_env * envRefl * mix(1.0, 0.25, rough);
        if (clearcoat > 0.01) {
            float fCC = 0.055 + 0.945 * pow(clamp(1.0 - max(dot(N, V), 0.0), 0.0, 1.0), 5.0);
            ambSpec += clearcoat * fCC * envRefl * 0.85;
        }
        Lo += (ambDiff + ambSpec) * ao;

        // ====================================================================
        // Real-Time Corona Plasma Illumination & Reflections on Steel/Porcelain
        // ====================================================================
        if (coronaVis > 0.001) {
            vec3 plasmaPos = TIP_POS + vec3(0.0, 0.09, 0.0);
            vec3 toPlasma = plasmaPos - p;
            float distP = length(toPlasma);
            vec3 L_plasma = toPlasma / max(distP, 0.001);

            // Corona light intensity scales strongly with voltage + subtle flicker
            float flk = coronaFlicker(uTime);
            float pPower = mix(0.28, 2.65, pow(voltage, 0.9)) * flk;
            float atten = 1.0 / (0.14 + distP * distP * 1.45);

            // Hero shadow against plasma light (toroid & upper ribs cast realistic shade)
            float shPlasma = 1.0;
            if (distP > 0.06) {
                shPlasma = calcSoftShadow(shadowOrig, L_plasma, max(distP - 0.05, 0.03), 7.0);
            }

            vec3 plasmaCol = vec3(0.50, 0.36, 1.00) * pPower * atten * (0.20 + 0.80 * shPlasma);
            // Slightly broader rough reflection for the volumetric plasma cloud
            float plasmaRough = max(rough, 0.16);
            Lo += shadeLight(N, V, L_plasma, plasmaCol, albedo, metallic, plasmaRough, clearcoat);

            // Soft violet wrap-scatter right along the needle tip and chamfered collet
            float tipWrap = exp(-distP * 3.8) * mix(0.18, 0.72, voltage) * flk;
            Lo += vec3(0.45, 0.28, 1.00) * tipWrap * (0.35 + 0.65 * max(dot(N, L_plasma), 0.0)) * (metallic * 0.7 + 0.3);
        }

        // Gentle bench distance vignette into studio cyclorama
        if (isBench) {
            float benchFade = smoothstep(2.6, 8.8, length(p.xz));
            Lo = mix(Lo, sampleStudioEnv(rd, uLightMode), benchFade);
        }

        col = Lo;
    }

    // Integrate volumetric UV-violet plasma corona & branching streamers in front of hit geometry
    vec3 coronaEmission = integrateCorona(ro, rd, hitDist, voltage, uTime, coronaVis);
    col += coronaEmission;

    // Subtle photographic lens bloom around the corona tip
    if (coronaVis > 0.001) {
        vec3 toTip = TIP_POS - ro;
        float tProj = dot(toTip, rd);
        if (tProj > 0.0 && tProj < hitDist + 0.25) {
            float perp = length(toTip - rd * tProj);
            float flk = coronaFlicker(uTime);
            float glow = exp(-perp * mix(7.5, 4.2, voltage)) * mix(0.06, 0.24, voltage) * flk;
            col += vec3(0.36, 0.18, 0.92) * glow;
        }
    }

    // Studio exposure, ACES tone mapping & sRGB gamma (hero lum cleanly 10-248, 0% black/clipped)
    col *= 1.05;
    col = acesToneMap(col);
    col = pow(col, vec3(1.0 / 2.2));
    // Gentle studio black-floor lift and highlight headroom
    col = mix(vec3(0.042), vec3(0.965), col);

    fragColor = vec4(col, 1.0);
}
