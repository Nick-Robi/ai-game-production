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
// 10 — Bioluminescent Mycelial Rhizomorphs (Panellus stipticus / Armillaria)
// Split, decaying dark fibrous hardwood log section grounded on a dark studio
// bench, interlaced with a branching 3D network of ghostly foxfire mycelial
// rhizomorph cords and delicate cottony hyphal fans.
// ============================================================================

const float PI = 3.14159265359;
const float MAX_DIST = 18.0;

// --- Hash & Value Noise ---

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

float noise3(vec3 p) {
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
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.04 + vec3(13.7, 7.3, 19.1);
        a *= 0.5;
    }
    return v;
}

float ridgedFbm3(vec3 p) {
    float v = 0.0;
    float a = 0.52;
    for (int i = 0; i < 3; i++) {
        float n = 1.0 - abs(noise3(p) * 2.0 - 1.0);
        v += a * n * n;
        p = p * 2.12 + vec3(5.2, 11.4, 3.7);
        a *= 0.48;
    }
    return v;
}

// --- SDF Primitives & Smooth Booleans ---

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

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
    float r = mix(ra, rb, h);
    return length(pa - ba * h) - r;
}

// Curved rhizomorph strand with subtle organic wave and nodal swelling
float sdRhizoStrand(vec3 p, vec3 a, vec3 b, float ra, float rb, float arch, float seed) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float len2 = dot(ba, ba);
    float h = clamp(dot(pa, ba) / len2, 0.0, 1.0);
    vec3 mid = mix(a, b, h);

    // Organic perpendicular bow + subtle sinuous wriggle
    float bow = sin(h * PI) * arch;
    float wriggle = sin(h * 11.0 + seed * 6.2831) * 0.008 * sin(h * PI);
    mid.y += bow;
    mid.z += wriggle;
    mid.x += cos(h * 9.0 + seed * 4.1) * 0.005 * sin(h * PI);

    // Subtle biological thickening at cord forks/nodes
    float nodePulse = 1.0 + 0.18 * exp(-pow((h - 0.5) * 4.5, 2.0));
    float r = mix(ra, rb, h) * nodePulse;
    return length(p - mid) - r;
}

// Delicate flattened cottony hyphal fan disc clinging to split wood
float sdHyphalFan(vec3 p, vec3 center, vec3 normalDir, vec3 fanAxis, float rad, float thick) {
    vec3 q = p - center;
    vec3 n = normalize(normalDir);
    vec3 f = normalize(fanAxis - n * dot(fanAxis, n));
    vec3 s = cross(n, f);

    float u = dot(q, f);
    float v = dot(q, s);
    float w = dot(q, n);

    // Wedge-shaped fan opening along +u
    float r2d = length(vec2(u - rad * 0.25, v * 1.15));
    float angle = atan(v, u + 0.02);
    float fanMask = abs(angle) - 1.05;
    float radial = r2d - rad * (0.85 + 0.18 * cos(angle * 7.0));

    // Gossamer ruffled height
    float ruffle = 0.005 * sin(angle * 14.0) * smoothstep(0.02, rad, r2d);
    float dPlane = abs(w - ruffle) - thick * (1.0 - 0.45 * clamp(r2d / rad, 0.0, 1.0));
    float dShape = max(radial, fanMask * rad * 0.35);

    vec2 d2 = vec2(max(dShape, 0.0), max(dPlane, 0.0));
    return min(max(dShape, dPlane), 0.0) + length(d2) - 0.003;
}

// --- Log Space Transformation ---

vec3 toLogSpace(vec3 p) {
    p.xz = rot2(-0.24) * p.xz;
    return p;
}

// --- Split Decaying Hardwood Log SDF ---
// Returns vec2(dist, surfaceTag):
// surfaceTag: 0.0 = outer bark, 1.0 = exposed split heartwood/sapwood

vec2 mapLogBody(vec3 p) {
    vec3 lp = toLogSpace(p);

    // Main log center with gentle organic bow along X
    float bendY = 0.035 * sin(lp.x * 1.7 + 0.4);
    float bendZ = 0.045 * cos(lp.x * 1.35 - 0.3);
    vec3 q = lp - vec3(0.0, 0.34 + bendY, -0.04 + bendZ);

    // Cylindrical coordinates along the log axis (X)
    float ang = atan(q.y, q.z);
    float rad = length(q.yz);

    // Taper & gnarled bulge along length
    float baseR = 0.39 + 0.035 * sin(q.x * 2.1 + 0.8) - 0.025 * q.x * q.x;

    // Deep longitudinal hardwood bark furrows & cracked ridges
    float barkRidge = ridgedFbm3(vec3(q.x * 2.6, ang * 3.8, rad * 4.0));
    float barkCrack = noise3(vec3(q.x * 7.5, ang * 9.0, 1.7));
    float barkDisp = (barkRidge - 0.42) * 0.048 - smoothstep(0.68, 0.88, barkCrack) * 0.022;

    float dCyl = rad - (baseR + barkDisp);

    // Jagged fractured/splintered ends along X (~ -0.96 to +0.96)
    float splinterEndL = 0.13 * ridgedFbm3(vec3(q.y * 8.5, q.z * 8.5, 1.2))
                       + 0.05 * sin(ang * 5.0 + q.y * 12.0);
    float splinterEndR = 0.14 * ridgedFbm3(vec3(q.y * 8.0 + 3.1, q.z * 8.0, 4.7))
                       + 0.05 * cos(ang * 4.0 - q.z * 10.0);
    float dEnds = max(-q.x - (0.94 + splinterEndL), q.x - (0.96 + splinterEndR));

    // Stepped longitudinal grain tear-out on the ends
    float dMain = smax(dCyl, dEnds, 0.025);

    // Deep diagonal split wedge carving open the upper-front face of the log
    // Exposes splintered fibrous heartwood and creates a dramatic rot cavity
    vec3 sp = q;
    float splitWave = 0.045 * sin(sp.x * 3.2 + 0.7) + 0.025 * ridgedFbm3(vec3(sp.x * 4.5, sp.y * 9.0, sp.z * 9.0));
    float splitPlaneA = dot(sp - vec3(0.0, 0.04, 0.04), normalize(vec3(0.06, 0.76, 0.65))) + splitWave;
    float splitPlaneB = dot(sp - vec3(0.0, 0.02, 0.06), normalize(vec3(-0.08, 0.32, 0.94))) - 0.04 + splitWave * 0.8;
    // Wedge carve: negative inside the wedge where both planes are positive
    float dSplitWedge = -smin(splitPlaneA, splitPlaneB, 0.045);

    // Longitudinal fibrous wood grain & stepped splinters on the split face
    float woodGrain = (ridgedFbm3(vec3(sp.x * 3.8, sp.y * 18.0, sp.z * 18.0)) - 0.45) * 0.026;
    float stepTear = (noise3(vec3(sp.x * 6.5, sp.y * 24.0, sp.z * 24.0)) - 0.5) * 0.014;
    float dSplitCarve = dSplitWedge + woodGrain + stepTear;

    // Deep heartwood decay hollow running inside the split seam (negative inside)
    vec3 hp = q - vec3(0.02, 0.04, 0.14);
    float hollowNoise = (fbm3(hp * vec3(3.5, 9.0, 9.0)) - 0.45) * 0.05;
    float dHollow = length(vec3(hp.x * 0.42, (hp.y - 0.02) * 1.55, (hp.z - 0.08) * 1.15)) - (0.21 + hollowNoise);

    // Combine split carve and heartwood hollow (negative where material is removed)
    float dCut = smin(dSplitCarve, dHollow, 0.035);
    float dLog = smax(dMain, -dCut, 0.018);

    // Flatten the very bottom slightly so the log rests naturally on y = 0.0
    float dBottom = -lp.y + 0.002;
    dLog = smax(dLog, dBottom, 0.025);

    // Track whether the surface is exposed split wood (1.0) or outer bark (0.0)
    float isSplit = smoothstep(-0.015, 0.02, (-dCut) - dMain);
    // Ends are also exposed cross-grain wood
    float isEnd = smoothstep(-0.02, 0.015, dEnds - dCyl);
    float woodTag = clamp(max(isSplit, isEnd), 0.0, 1.0);

    // --- Secondary Cleaved Hardwood Slab resting on the front-right bench ---
    vec3 cp = lp - vec3(0.32, 0.09, 0.50);
    cp.xz = rot2(0.32) * cp.xz;
    cp.yz = rot2(0.28) * cp.yz;

    float slabGrain = (ridgedFbm3(vec3(cp.x * 4.2, cp.y * 16.0, cp.z * 14.0)) - 0.45) * 0.018;
    float slabEnd = 0.05 * ridgedFbm3(vec3(cp.y * 10.0, cp.z * 10.0, 2.3));
    vec3 sb = vec3(0.42 + slabEnd, 0.068, 0.165);
    vec3 sd = abs(cp) - sb;
    float dSlab = length(max(sd, 0.0)) + min(max(sd.x, max(sd.y, sd.z)), 0.0) - 0.024 + slabGrain;
    // Curve the outer bark underside of the slab
    float slabCurve = length(vec2(cp.y + 0.24, cp.z)) - 0.30;
    dSlab = smax(dSlab, slabCurve, 0.02);
    // Ground cleanly on y = 0.0
    dSlab = smax(dSlab, -lp.y + 0.002, 0.015);

    float slabWoodTag = smoothstep(-0.02, 0.03, cp.y);

    float finalD = min(dLog, dSlab);
    float finalTag = (dSlab < dLog) ? slabWoodTag : woodTag;

    // Tiny grounded bark splinter chips near the base for museum realism
    vec3 kp1 = lp - vec3(-0.36, 0.022, 0.42);
    kp1.xz = rot2(-0.55) * kp1.xz;
    float dChip1 = length(max(abs(kp1) - vec3(0.085, 0.014, 0.032), 0.0)) - 0.008;

    vec3 kp2 = lp - vec3(0.68, 0.018, 0.34);
    kp2.xz = rot2(0.72) * kp2.xz;
    float dChip2 = length(max(abs(kp2) - vec3(0.062, 0.011, 0.024), 0.0)) - 0.006;

    float dChips = min(dChip1, dChip2);
    if (dChips < finalD) {
        finalD = dChips;
        finalTag = 0.35;
    }

    return vec2(finalD * 0.85, finalTag);
}

// --- 3D Branching Bioluminescent Mycelial Rhizomorph Network + Hyphal Fans ---
// Returns vec2(dist, typeTag):
// typeTag: 0.0 = thick braided rhizomorph cord, 1.0 = delicate cottony hyphal fan

vec2 mapRhizomorphs(vec3 p) {
    vec3 lp = toLogSpace(p);

    // Fast bounding sphere early-out for rays far from the log
    float dBound = length(lp - vec3(0.05, 0.32, 0.18)) - 1.35;
    if (dBound > 0.25) {
        return vec2(dBound, 0.0);
    }

    float dCords = 1e5;

    // 1. Primary trunk rhizomorph snaking through the central heartwood hollow
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.62, 0.30, 0.20), vec3(-0.18, 0.36, 0.16), 0.017, 0.021, 0.035, 0.11), 0.018);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.18, 0.36, 0.16), vec3(0.24, 0.33, 0.20), 0.021, 0.019, -0.028, 0.27), 0.018);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.24, 0.33, 0.20), vec3(0.68, 0.38, 0.12), 0.019, 0.013, 0.042, 0.43), 0.016);

    // 2. Upper split-lip climbing branches wrapping over the splintered rim
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.18, 0.36, 0.16), vec3(-0.34, 0.62, 0.04), 0.016, 0.011, 0.030, 0.59), 0.015);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.34, 0.62, 0.04), vec3(-0.56, 0.68, -0.10), 0.011, 0.008, 0.022, 0.71), 0.012);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.02, 0.35, 0.18), vec3(0.10, 0.60, 0.02), 0.015, 0.010, 0.028, 0.83), 0.015);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.10, 0.60, 0.02), vec3(0.32, 0.69, -0.08), 0.010, 0.007, 0.025, 0.92), 0.012);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.10, 0.60, 0.02), vec3(-0.06, 0.71, -0.12), 0.009, 0.006, 0.018, 0.17), 0.012);

    // 3. Lower-front cascading cords draping out of the split onto the bark & bench
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.28, 0.33, 0.18), vec3(-0.46, 0.16, 0.34), 0.014, 0.010, -0.020, 0.31), 0.014);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.46, 0.16, 0.34), vec3(-0.72, 0.10, 0.32), 0.010, 0.007, 0.015, 0.49), 0.012);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.04, 0.34, 0.19), vec3(0.00, 0.18, 0.36), 0.015, 0.011, -0.018, 0.64), 0.014);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.00, 0.18, 0.36), vec3(-0.18, 0.06, 0.44), 0.010, 0.007, 0.012, 0.78), 0.012);

    // 4. Dramatic 3D bridging rhizomorphs spanning the gap to the cleaved slab!
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.16, 0.32, 0.21), vec3(0.28, 0.17, 0.44), 0.015, 0.012, -0.032, 0.19), 0.015);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.28, 0.17, 0.44), vec3(0.50, 0.14, 0.52), 0.012, 0.008, 0.016, 0.37), 0.013);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.32, 0.34, 0.19), vec3(0.44, 0.16, 0.46), 0.012, 0.009, -0.025, 0.53), 0.013);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.08, 0.24, 0.31), vec3(0.18, 0.14, 0.48), 0.010, 0.007, -0.016, 0.68), 0.012);

    // 5. Fine dichotomous anastomosing tendrils inside the hollow & right flank
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.46, 0.36, 0.16), vec3(0.64, 0.56, 0.02), 0.012, 0.008, 0.022, 0.84), 0.013);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(0.46, 0.36, 0.16), vec3(0.76, 0.24, 0.24), 0.011, 0.007, -0.015, 0.96), 0.012);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.48, 0.31, 0.21), vec3(-0.76, 0.46, 0.12), 0.012, 0.008, 0.024, 0.23), 0.012);
    dCords = smin(dCords, sdRhizoStrand(lp, vec3(-0.18, 0.36, 0.16), vec3(-0.08, 0.48, 0.08), 0.011, 0.007, 0.015, 0.41), 0.013);

    // Micro-braided fibrous cord texture displacement
    float braid = (ridgedFbm3(lp * 28.0) - 0.5) * 0.0038;
    dCords += braid;

    // --- Delicate Cottony Hyphal Fans flaring from cord tips ---
    float dFans = 1e5;
    dFans = min(dFans, sdHyphalFan(lp, vec3(-0.06, 0.47, 0.11), vec3(0.0, 0.58, 0.81), vec3(0.25, 0.85, -0.45), 0.13, 0.008));
    dFans = min(dFans, sdHyphalFan(lp, vec3(0.26, 0.38, 0.17), vec3(0.08, 0.62, 0.78), vec3(0.75, 0.55, -0.35), 0.14, 0.008));
    dFans = min(dFans, sdHyphalFan(lp, vec3(-0.34, 0.58, 0.07), vec3(-0.12, 0.75, 0.65), vec3(-0.70, 0.55, -0.45), 0.11, 0.007));
    dFans = min(dFans, sdHyphalFan(lp, vec3(0.36, 0.17, 0.46), vec3(0.05, 0.94, 0.34), vec3(0.80, -0.10, 0.55), 0.12, 0.007));
    dFans = min(dFans, sdHyphalFan(lp, vec3(-0.46, 0.22, 0.30), vec3(-0.20, 0.42, 0.88), vec3(-0.75, -0.50, 0.40), 0.10, 0.007));
    dFans = min(dFans, sdHyphalFan(lp, vec3(0.58, 0.44, 0.10), vec3(0.25, 0.68, 0.69), vec3(0.85, 0.45, -0.25), 0.10, 0.007));

    // Cottony lacy fibrous modulation on hyphal fans
    float lace = (ridgedFbm3(lp * 34.0 + vec3(2.1, 0.7, 4.3)) - 0.42) * 0.007;
    dFans += lace;

    // Smooth blend where cords flare into cottony fans
    float dCombined = smin(dCords, dFans, 0.014);
    float fanTag = smoothstep(-0.012, 0.012, dCords - dFans);

    // Keep everything cleanly above bench
    dCombined = smax(dCombined, -lp.y + 0.003, 0.008);

    return vec2(dCombined, fanTag);
}

// --- Combined Hero SDF & Full Scene SDF ---

float mapHero(vec3 p) {
    float dLog = mapLogBody(p).x;
    float dRhizo = mapRhizomorphs(p).x;
    return min(dLog, dRhizo);
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// --- Zero-Bug Rule (1): Unit-Weight Tetrahedral Normals ---

vec3 calcNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Direction toward nearest bioluminescent rhizomorph cord
vec3 calcRhizoDir(vec3 p) {
    const float e = 0.008;
    const vec2 k = vec2(1.0, -1.0);
    vec3 g = k.xyy * mapRhizomorphs(p + k.xyy * e).x +
             k.yyx * mapRhizomorphs(p + k.yyx * e).x +
             k.yxy * mapRhizomorphs(p + k.yxy * e).x +
             k.xxx * mapRhizomorphs(p + k.xxx * e).x;
    float l = length(g);
    return (l > 1e-5) ? (-g / l) : vec3(0.0, 1.0, 0.0);
}

// --- Zero-Bug Rule (3): Clean Hero-Only Soft Shadow (no ph!) ---

float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.005 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// --- Ambient Occlusion ---

float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.048 * float(i);
        float d = mapScene(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.06, 1.0);
}

// --- Studio Environment: Softboxes + Negative-Fill Flags ---

vec3 studioEnv(vec3 rd) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base dark museum studio cyclorama gradient
    vec3 baseCol = mix(vec3(0.032, 0.036, 0.044), vec3(0.068, 0.078, 0.094), smoothstep(-0.2, 0.85, y));
    if (uLightMode == 1) {
        baseCol = vec3(mix(0.10, 0.22, smoothstep(-0.2, 0.85, y)));
    } else if (uLightMode == 2) {
        baseCol = mix(vec3(0.026, 0.028, 0.034), vec3(0.055, 0.060, 0.072), smoothstep(-0.2, 0.85, y));
    } else if (uLightMode == 3) {
        baseCol = mix(vec3(0.028, 0.034, 0.042), vec3(0.062, 0.074, 0.092), smoothstep(-0.2, 0.85, y));
    }

    // Overhead diffused studio softbox
    vec3 topDir = normalize(vec3(-0.15, 0.94, 0.30));
    float topBox = smoothstep(0.62, 0.94, dot(rd, topDir));

    // Side strip softbox (key)
    vec3 keyBoxDir = normalize(vec3(-0.72, 0.56, 0.40));
    if (uLightMode == 2) keyBoxDir = normalize(vec3(-0.92, 0.24, 0.30));
    if (uLightMode == 3) keyBoxDir = normalize(vec3(-0.20, 0.44, -0.88));
    float keyBox = smoothstep(0.76, 0.96, dot(rd, keyBoxDir));

    // Rim strip softbox
    vec3 rimBoxDir = normalize(vec3(0.76, 0.42, -0.50));
    float rimBox = smoothstep(0.78, 0.96, dot(rd, rimBoxDir));

    // Negative-fill flags (dark matte flags on sides to carve sculptural contrast)
    float negFlagL = smoothstep(0.62, 0.86, dot(rd, normalize(vec3(-0.92, 0.08, -0.38))));
    float negFlagR = smoothstep(0.58, 0.84, dot(rd, normalize(vec3(0.90, 0.06, 0.42))));
    float negMask = 1.0 - 0.72 * clamp(negFlagL + negFlagR, 0.0, 1.0);

    vec3 col = baseCol * negMask;

    if (uLightMode == 1) {
        col += vec3(0.58) * topBox * 0.55;
        col += vec3(0.78) * keyBox * 0.65;
        col += vec3(0.52) * rimBox * 0.50;
    } else if (uLightMode == 2) {
        col += vec3(0.32, 0.35, 0.40) * topBox * 0.25;
        col += vec3(0.92, 0.86, 0.78) * keyBox * 0.85;
        col += vec3(0.45, 0.54, 0.62) * rimBox * 0.45;
    } else if (uLightMode == 3) {
        col += vec3(0.28, 0.34, 0.42) * topBox * 0.30;
        col += vec3(0.88, 0.94, 1.00) * keyBox * 1.15;
        col += vec3(0.55, 0.68, 0.76) * rimBox * 0.65;
    } else {
        // Hero low-key museum studio
        col += vec3(0.36, 0.44, 0.54) * topBox * 0.40;
        col += vec3(0.52, 0.58, 0.66) * keyBox * 0.48;
        col += vec3(0.62, 0.74, 0.84) * rimBox * 0.52;
    }

    return col;
}

// --- Bioluminescence Wave & Spectrum ---

float bioBreath(vec3 lp) {
    float spread = clamp(uOpen, 0.0, 1.0);
    // Gentle traveling metabolic wave along the log + fine shimmer
    float wave1 = 0.5 + 0.5 * sin(uTime * 1.15 - lp.x * 2.6 + lp.z * 1.8);
    float wave2 = 0.5 + 0.5 * sin(uTime * 0.72 + lp.x * 4.1 - lp.y * 3.5);
    float pulse = mix(0.76, 1.16, 0.65 * wave1 + 0.35 * wave2);
    return pulse * mix(0.75, 1.65, spread);
}

vec3 foxfireColor(float density, float fanTag) {
    // Panellus stipticus / Armillaria foxfire spectrum (~525nm emerald-cyan)
    vec3 deepCyan = vec3(0.05, 0.78, 0.68);
    vec3 emeraldCore = vec3(0.18, 0.98, 0.58);
    vec3 brightNode = vec3(0.42, 1.00, 0.70);
    vec3 c = mix(emeraldCore, deepCyan, fanTag * 0.55);
    c = mix(c, brightNode, smoothstep(0.55, 1.0, density) * 0.55);
    return c;
}

// --- GGX Microfacet PBR Helpers ---

float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_SchlickGGX(float NoV, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    return NoV / max(NoV * (1.0 - k) + k, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    return G_SchlickGGX(NoV, rough) * G_SchlickGGX(NoL, rough);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0, float sssAmt, vec3 sssCol) {
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    vec3 outCol = (diff + spec) * lightCol * NoL;

    // Subtle wrap / translucent forward scattering for cottony hyphal fans & damp wood edges
    if (sssAmt > 0.001) {
        float wrap = max(0.0, (dot(N, L) + 0.55) / 1.55);
        float back = pow(clamp(dot(V, -L + N * 0.35), 0.0, 1.0), 3.0);
        outCol += sssCol * lightCol * (wrap * 0.25 + back * 0.55) * sssAmt;
    }
    return outCol;
}

// --- ACES Filmic Tone Mapping ---

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// --- Main Render ---

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4, uCamMode 1 = ~2.5x Macro
    vec3 ro = vec3(0.36, 1.06, 2.26);
    vec3 ta = vec3(0.02, 0.30, 0.04);
    float fl = 1.85;

    if (uCamMode == 1) {
        ro = vec3(0.22, 0.66, 1.02);
        ta = vec3(0.08, 0.34, 0.14);
        fl = 2.62;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

    // Raymarch + cheap atmospheric bioluminescent halo accumulation
    float t = 0.0;
    bool hit = false;
    float haloAccum = 0.0;
    float bioScale = (uLightMode == 1) ? 0.0 : 1.0;
    float spread = clamp(uOpen, 0.0, 1.0);

    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);

        // Soft ghostly foxfire aura around rhizomorph cords in dark air
        if (bioScale > 0.5 && t > 0.25 && t < 4.5) {
            float dRh = mapRhizomorphs(p).x;
            float aura = exp(-max(dRh, 0.0) * mix(16.0, 10.5, spread));
            haloAccum += aura * min(d, 0.08) * 0.16;
        }

        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > MAX_DIST) break;
    }

    vec3 col = studioEnv(rd);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Zero-Bug Rule (2): Exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        float ao = calcAO(p, N);
        vec3 lp = toLogSpace(p);

        // Material properties
        vec3 albedo = vec3(0.08);
        float rough = 0.65;
        vec3 F0 = vec3(0.04);
        float sssAmt = 0.0;
        vec3 sssCol = vec3(0.0);
        vec3 emissive = vec3(0.0);
        bool isRhizoMat = false;
        float dRhizoAtP = mapRhizomorphs(p).x;

        if (isBench) {
            // Dark matte slate studio bench with fine mineral grain
            float benchGrain = fbm3(vec3(p.xz * 7.5, 1.2));
            float microSpeck = noise3(vec3(p.xz * 42.0, 3.7));
            float radialFalloff = smoothstep(3.8, 0.4, length(p.xz));

            if (uLightMode == 1) {
                albedo = vec3(mix(0.16, 0.23, benchGrain)) * mix(0.82, 1.0, radialFalloff);
                rough = mix(0.46, 0.64, microSpeck);
            } else {
                albedo = mix(vec3(0.042, 0.046, 0.052), vec3(0.068, 0.074, 0.082), benchGrain);
                albedo *= mix(0.75, 1.05, radialFalloff);
                rough = mix(0.36, 0.56, microSpeck);
            }
            F0 = vec3(0.045);
        } else {
            vec2 logInfo = mapLogBody(p);
            vec2 rhizoInfo = mapRhizomorphs(p);
            isRhizoMat = (rhizoInfo.x <= logInfo.x + 0.0012);

            if (isRhizoMat) {
                float fanTag = rhizoInfo.y;
                float fibreTex = ridgedFbm3(lp * 32.0);
                float cottonTex = fbm3(lp * 22.0 + vec3(4.2));

                if (uLightMode == 1) {
                    // Pure neutral grayscale sculptural clay/ivory for clean cord inspection
                    albedo = vec3(mix(0.56, 0.72, fanTag * 0.5 + fibreTex * 0.35));
                    rough = mix(0.42, 0.74, fanTag);
                    F0 = vec3(0.04);
                } else {
                    // Ghostly pale translucent mycelial cords & cottony hyphal fans
                    vec3 cordBase = mix(vec3(0.24, 0.34, 0.30), vec3(0.42, 0.56, 0.48), fibreTex);
                    vec3 fanBase = mix(vec3(0.36, 0.48, 0.44), vec3(0.58, 0.70, 0.64), cottonTex);
                    albedo = mix(cordBase, fanBase, fanTag);
                    rough = mix(0.38, 0.78, fanTag);
                    F0 = vec3(0.042);
                    sssAmt = mix(0.55, 0.92, fanTag);
                    sssCol = vec3(0.22, 0.95, 0.64);

                    // Living foxfire bioluminescence
                    float breath = bioBreath(lp);
                    float nodeGlow = smoothstep(0.25, 0.95, fibreTex);
                    float fanLace = smoothstep(0.18, 0.85, cottonTex);
                    float intensity = mix(1.05 + 0.55 * nodeGlow, 0.65 + 0.75 * fanLace, fanTag);
                    intensity *= breath * mix(0.62, 1.35, spread);
                    if (uLightMode == 2) intensity *= 0.72;
                    if (uLightMode == 3) intensity *= 0.88;

                    emissive = foxfireColor(nodeGlow, fanTag) * intensity;
                }
            } else {
                // Split decaying hardwood log (outer furrowed dark bark vs exposed splintered heartwood)
                float woodTag = logInfo.y;
                float grain = ridgedFbm3(vec3(lp.x * 4.5, lp.y * 22.0, lp.z * 22.0));
                float fineFibre = noise3(vec3(lp.x * 16.0, lp.y * 46.0, lp.z * 46.0));
                float decayPatch = fbm3(lp * 5.2 + vec3(3.1, 1.4, 7.2));
                float dampness = smoothstep(0.38, 0.76, decayPatch);

                // Subtle micro-mycelial web spreading into adjacent wood crevices & pores
                float webNoise = ridgedFbm3(lp * 18.0 + vec3(0.0, 2.3, 1.1));
                float spreadRadius = mix(0.06, 0.22, spread);
                float nearCord = exp(-max(dRhizoAtP, 0.0) / spreadRadius);
                float microWeb = smoothstep(0.54 - 0.16 * spread, 0.86, webNoise) * nearCord;

                if (uLightMode == 1) {
                    // Pure neutral grayscale differentiating dark bark and lighter split heartwood
                    float barkLum = mix(0.14, 0.24, grain * 0.7 + fineFibre * 0.3);
                    float woodLum = mix(0.28, 0.44, grain * 0.65 + fineFibre * 0.35);
                    albedo = vec3(mix(barkLum, woodLum, woodTag));
                    rough = mix(0.76, 0.62, woodTag) - 0.12 * dampness;
                    F0 = vec3(0.038);
                } else {
                    // Rich decaying dark walnut/oak bark & damp splintered heartwood
                    vec3 barkDark = vec3(0.048, 0.038, 0.032);
                    vec3 barkMid  = vec3(0.115, 0.088, 0.068);
                    vec3 barkMoss = vec3(0.062, 0.082, 0.056);
                    vec3 barkCol = mix(barkDark, barkMid, grain * 0.75 + fineFibre * 0.25);
                    barkCol = mix(barkCol, barkMoss, smoothstep(0.52, 0.82, decayPatch) * 0.45);

                    vec3 heartDark = vec3(0.072, 0.052, 0.038);
                    vec3 heartWarm = vec3(0.185, 0.132, 0.088);
                    vec3 heartRot  = vec3(0.095, 0.076, 0.058);
                    vec3 woodCol = mix(heartDark, heartWarm, grain * 0.7 + fineFibre * 0.3);
                    woodCol = mix(woodCol, heartRot, dampness * 0.55);

                    albedo = mix(barkCol, woodCol, woodTag);
                    // Faint whitish-green hyphal frost where micro-mycelium colonizes wood fibres
                    albedo = mix(albedo, vec3(0.26, 0.36, 0.31), microWeb * 0.45);

                    rough = mix(0.80, 0.64, woodTag) - 0.18 * dampness;
                    rough = clamp(rough, 0.34, 0.88);
                    F0 = vec3(0.042);

                    // Subtle foxfire glow seeping into colonized damp wood fibres
                    float breath = bioBreath(lp);
                    emissive = foxfireColor(0.3, 0.5) * microWeb * breath * mix(0.14, 0.52, spread);
                    if (uLightMode == 2) emissive *= 0.65;
                }
            }
        }

        // --- Studio Lighting Rig ---
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float shadowSoft = 10.0;

        if (uLightMode == 1) {
            // Neutral sculptural inspection lighting
            keyDir  = normalize(vec3(-0.62, 0.72, 0.52));
            fillDir = normalize(vec3(0.75, 0.48, 0.55));
            rimDir  = normalize(vec3(0.28, 0.62, -0.78));
            keyCol  = vec3(2.45);
            fillCol = vec3(0.78);
            rimCol  = vec3(1.15);
            shadowSoft = 10.0;
        } else if (uLightMode == 2) {
            // Grazing raking key light across wood grain, bark furrows & cords
            keyDir  = normalize(vec3(-0.90, 0.26, 0.34));
            fillDir = normalize(vec3(0.70, 0.45, 0.55));
            rimDir  = normalize(vec3(0.42, 0.52, -0.75));
            keyCol  = vec3(2.65, 2.45, 2.20);
            fillCol = vec3(0.32, 0.38, 0.46);
            rimCol  = vec3(0.85, 0.98, 1.12);
            shadowSoft = 16.0;
        } else if (uLightMode == 3) {
            // Backlit dramatic rim lighting
            keyDir  = normalize(vec3(-0.24, 0.48, -0.84));
            fillDir = normalize(vec3(0.55, 0.55, 0.62));
            rimDir  = normalize(vec3(0.72, 0.42, -0.55));
            keyCol  = vec3(2.90, 3.15, 3.45);
            fillCol = vec3(0.38, 0.44, 0.54);
            rimCol  = vec3(1.45, 1.65, 1.85);
            shadowSoft = 12.0;
        } else {
            // Hero low-key moody museum studio
            keyDir  = normalize(vec3(-0.56, 0.76, 0.42));
            fillDir = normalize(vec3(0.74, 0.42, 0.52));
            rimDir  = normalize(vec3(0.34, 0.58, -0.74));
            keyCol  = vec3(1.55, 1.66, 1.84);
            fillCol = vec3(0.32, 0.38, 0.48);
            rimCol  = vec3(1.18, 1.32, 1.50);
            shadowSoft = 10.0;
        }

        // Zero-Bug Rule (3): Hero-only soft shadow with bias p + N * 0.014
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 5.5, shadowSoft);
        float shRim = calcSoftShadow(p + N * 0.014, rimDir, 4.5, 8.0);

        vec3 Lo = vec3(0.0);
        Lo += evalDirectLight(N, V, keyDir, keyCol * shKey, albedo, rough, F0, sssAmt, sssCol);
        Lo += evalDirectLight(N, V, fillDir, fillCol * ao, albedo, rough, F0, sssAmt * 0.4, sssCol);
        Lo += evalDirectLight(N, V, rimDir, rimCol * mix(0.25, 1.0, shRim), albedo, rough, F0, sssAmt * 0.8, sssCol);

        // --- Local Bioluminescent Bounce Illumination onto Adjacent Wood, Bark & Bench ---
        if (uLightMode != 1) {
            float breath = bioBreath(lp);
            float spreadBoost = mix(0.72, 1.85, spread);
            vec3 bioCol = vec3(0.14, 0.98, 0.62) * breath * spreadBoost;
            if (uLightMode == 2) bioCol *= 0.72;

            // 1. Exact SDF-driven proximity illumination from nearest rhizomorph cord
            vec3 Lrhizo = calcRhizoDir(p);
            float dSafe = max(dRhizoAtP, 0.008);
            float atten = 1.0 / (1.0 + dSafe * dSafe * mix(46.0, 22.0, spread));
            float wrapN = max(0.12, (dot(N, Lrhizo) + 0.45) / 1.45);
            vec3 Hbio = normalize(V + Lrhizo);
            float specBio = pow(max(dot(N, Hbio), 0.0), mix(18.0, 6.0, rough)) * (1.0 - rough * 0.7) * 0.35;

            Lo += bioCol * atten * (albedo * wrapN * 1.45 + vec3(specBio)) * mix(0.45, 1.0, ao);

            // 2. Two soft area-light proxies for broad eerie emerald-cyan wash on bench & cavity
            vec3 proxyA = vec3(0.05, 0.34, 0.19);
            vec3 toA = proxyA - lp;
            float distA = length(toA);
            vec3 dirA = toA / max(distA, 0.001);
            float attA = 1.0 / (1.0 + distA * distA * 7.5);
            Lo += bioCol * 0.42 * attA * albedo * max(0.15, dot(N, dirA)) * ao;

            vec3 proxyB = vec3(0.34, 0.18, 0.45);
            vec3 toB = proxyB - lp;
            float distB = length(toB);
            vec3 dirB = toB / max(distB, 0.001);
            float attB = 1.0 / (1.0 + distB * distB * 10.0);
            Lo += bioCol * 0.32 * attB * albedo * max(0.15, dot(N, dirB)) * ao;
        }

        // Studio IBL Ambient & Specular Reflection
        vec3 R = reflect(-V, N);
        vec3 envDiff = studioEnv(N);
        vec3 envSpec = studioEnv(R);
        vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), F0);
        float specMask = (1.0 - rough * 0.78);

        vec3 ambient = (1.0 - Fenv) * albedo * envDiff * ao * 0.85
                     + Fenv * envSpec * specMask * ao * 0.65;

        col = ambient + Lo + emissive;

        // Subtle studio depth integration on far bench horizon
        if (isBench) {
            float fog = smoothstep(3.2, 11.5, t);
            col = mix(col, studioEnv(rd), fog);
        }
    }

    // Add soft ghostly foxfire atmospheric halo in dark studio air
    if (uLightMode != 1) {
        float haloScale = mix(0.32, 0.72, spread);
        if (uLightMode == 2) haloScale *= 0.6;
        vec3 haloCol = vec3(0.09, 0.92, 0.62) * min(haloAccum, 0.55) * haloScale;
        col += haloCol;
    }

    // Pure neutral grayscale enforcement in uLightMode == 1
    if (uLightMode == 1) {
        float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(luma);
    }

    // Gentle exposure & studio ACES Filmic tone mapping
    float exposure = (uLightMode == 1) ? 1.05 : 1.12;
    col = acesToneMap(col * exposure);

    // Subtle museum vignette (never crushes to pure black)
    float vig = 1.0 - 0.22 * dot(uv, uv);
    col *= clamp(vig, 0.76, 1.0);

    // sRGB encode & strict hero luminance guardrail (10–246 / 255 -> 0.04–0.96)
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    col = clamp(col, vec3(0.045), vec3(0.96));

    fragColor = vec4(col, 1.0);
}
