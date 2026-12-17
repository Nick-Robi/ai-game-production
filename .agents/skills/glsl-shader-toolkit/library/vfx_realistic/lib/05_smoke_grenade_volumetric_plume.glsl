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
// 05_smoke_grenade_volumetric_plume.glsl
// Photorealistic study: olive-drab segmented military grenade canister resting
// on dark rocky gravel, venting a dense sculptural billowing silver-grey
// volumetric smoke plume backlit by warm golden-cream sunlit Mie scattering.
//
// uLightMode:
//   0 = Hero photoreal (warm backlit rim, dark gravel, cool ambient fill)
//   1 = Pure neutral grayscale study (R == G == B)
//   2 = Grazing raking key light
//   3 = Strong backlit Mie-scattering rim light
//
// uCamMode:
//   0 = Hero framing
//   1 = ~2.5x macro close-up on grenade vent, metal spoon, pull ring & smoke
// ============================================================================

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const vec3 GREN_POS = vec3(0.42, 0.0, 0.0);
const vec3 VENT_POS = vec3(0.31, 0.905, 0.015);

// Material IDs
const int MAT_GROUND   = 0;
const int MAT_OLIVE    = 1;
const int MAT_GUNMETAL = 2;
const int MAT_RING     = 3;

// ----------------------------------------------------------------------------
// Math & Hashing Utilities
// ----------------------------------------------------------------------------

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

// Interleaved Gradient Noise for clean blue-noise-like raymarch jitter
float ign(vec2 fragCoord) {
    vec3 magic = vec3(0.06711056, 0.00583715, 52.9829189);
    return fract(magic.z * fract(dot(fragCoord, magic.xy)));
}

// Smooth 2D value noise
float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.04 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// Fast 3D value noise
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

// 5-octave 3D Sculptural Cauliflower FBM: rounded bulbous puffs with crisp deep creases
float billowFbm3(vec3 p) {
    float v = 0.0;
    float a = 0.50;
    float norm = 0.0;
    const mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 5; i++) {
        float n = noise3(p);
        // Sharp crease between rounded cauliflower domes
        float b = 1.0 - abs(n * 2.0 - 1.0);
        b = b * b;
        v += a * b;
        norm += a;
        p = m * p * 2.08 + vec3(13.7, -9.4, 21.3);
        a *= 0.50;
    }
    return v / norm;
}

// Fast 2-octave billow for shadow marching
float billowFbm3Low(vec3 p) {
    const mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    float n1 = 1.0 - abs(noise3(p) * 2.0 - 1.0);
    float n2 = 1.0 - abs(noise3(m * p * 2.08 + vec3(13.7, -9.4, 21.3)) * 2.0 - 1.0);
    return 0.66 * (n1 * n1) + 0.34 * (n2 * n2);
}

// Divergence-free-like curl offset for authentic turbulent smoke swirling
vec3 curlWarp(vec3 p, float t) {
    vec3 q = p * 1.55;
    float nx = noise3(q + vec3(0.0, t * 0.28, 3.7)) - 0.5;
    float ny = noise3(q + vec3(7.1, -t * 0.24, 1.3)) - 0.5;
    float nz = noise3(q + vec3(-4.3, 5.9, t * 0.22)) - 0.5;
    // Secondary finer curl
    vec3 q2 = p * 3.4 - vec3(t * 0.35, -t * 0.42, 0.0);
    float fx = noise3(q2 + vec3(2.1, 8.4, 0.5)) - 0.5;
    float fy = noise3(q2 + vec3(6.3, 1.2, 4.9)) - 0.5;
    float fz = noise3(q2 + vec3(9.7, 3.5, 2.8)) - 0.5;
    return vec3(nx, ny, nz) * 0.42 + vec3(fx, fy, fz) * 0.16;
}

// ----------------------------------------------------------------------------
// SDF Primitives
// ----------------------------------------------------------------------------

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylinder(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

// ----------------------------------------------------------------------------
// Rocky Gravel Terrain SDF (Voronoi angular stones + fine grit)
// ----------------------------------------------------------------------------

vec2 voronoiPebbles(vec2 p) {
    vec2 n = floor(p);
    vec2 f = fract(p);

    float md = 8.0;
    float md2 = 8.0;
    vec2 mr = vec2(0.0);
    float cid = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.15 + 0.70 * o) - f;
            float d = mix(length(r), max(abs(r.x), abs(r.y)) * 1.12, 0.34);
            if (d < md) {
                md2 = md;
                md = d;
                mr = r;
                cid = hash12(n + g + 19.3);
            } else if (d < md2) {
                md2 = d;
            }
        }
    }

    float edge = clamp(md2 - md, 0.0, 1.0);
    float tilt = dot(mr, normalize(vec2(cid - 0.5, fract(cid * 17.3) - 0.5))) * 0.28;
    float rockMask = smoothstep(0.02, 0.22, edge);
    float h = rockMask * (0.35 + 0.65 * fract(cid * 7.13)) * clamp(1.0 - md * 1.15 + tilt, 0.0, 1.0);
    return vec2(h, cid);
}

float groundHeight(vec2 xz, out float rockId) {
    float distCam = length(xz - vec2(0.0, 0.3));
    float dofSoft = smoothstep(3.8, 1.4, distCam); // soften far rocks for out-of-focus falloff

    float base = (fbm2(xz * 0.65 + vec2(3.1, 1.7)) - 0.5) * 0.042;
    base += clamp(-xz.y * 0.028, -0.04, 0.09);

    float dGren = length(xz - GREN_POS.xz);
    float clearFoot = smoothstep(0.18, 0.40, dGren);

    vec2 bigPeb = voronoiPebbles(xz * 2.15 + vec2(4.2, -1.9));
    float bigMask = step(0.45, bigPeb.y) * clearFoot;
    float hBig = bigPeb.x * 0.092 * bigMask * (0.35 + 0.65 * dofSoft);

    vec2 medPeb = voronoiPebbles(xz * 6.4 + vec2(-2.7, 5.3));
    float hMed = medPeb.x * 0.034 * (0.35 + 0.65 * clearFoot) * (0.30 + 0.70 * dofSoft);

    float hFine = (noise2(xz * 26.0) - 0.5) * 0.008 * dofSoft;

    rockId = (hBig > hMed * 0.9) ? bigPeb.y : medPeb.y;
    return base + max(hBig, hMed) + hFine;
}

float sdGround(vec3 p, out float rockId) {
    float h = groundHeight(p.xz, rockId);
    return (p.y - h) * 0.65;
}

// ----------------------------------------------------------------------------
// Olive-Drab Ribbed Pineapple Grenade SDF
// ----------------------------------------------------------------------------

float sdSpoon(vec3 q) {
    float d = 1e5;
    vec3 p1 = q - vec3(0.035, 1.002, 0.0);
    d = min(d, sdRoundBox(p1, vec3(0.115, 0.011, 0.048), 0.006));

    vec3 a = vec3(0.135, 0.996, 0.0);
    vec3 b = vec3(0.245, 0.855, 0.0);
    vec3 c = vec3(0.325, 0.560, 0.0);
    vec3 e = vec3(0.352, 0.220, 0.0);
    vec3 f = vec3(0.340, 0.135, 0.0);

    vec3 qs = q;
    qs.z = max(abs(q.z) - 0.036, 0.0);
    float dArm = sdCapsule(qs, a, b, 0.014);
    dArm = smin(dArm, sdCapsule(qs, b, c, 0.013), 0.025);
    dArm = smin(dArm, sdCapsule(qs, c, e, 0.012), 0.035);
    dArm = smin(dArm, sdCapsule(qs, e, f, 0.011), 0.018);

    float widthTap = mix(0.042, 0.026, clamp((0.95 - q.y) / 0.82, 0.0, 1.0));
    float dZClip = abs(q.z) - widthTap;
    dArm = smax(dArm, dZClip, 0.006);

    return smin(d, dArm, 0.014);
}

float sdGrenade(vec3 p, out int matId, out float grooveMask) {
    vec3 q = p - GREN_POS;
    q.xz = rot2(-0.14) * q.xz;

    matId = MAT_OLIVE;
    grooveMask = 1.0;

    // 1. Main Pineapple Segmented Body
    float cy = 0.405;
    float hy = 0.385;
    float yn = clamp((q.y - cy) / hy, -1.0, 1.0);
    float rProfile = 0.278 * sqrt(max(1.0 - yn * yn * 0.92, 0.02));
    rProfile *= mix(0.86, 1.0, smoothstep(-1.0, -0.25, yn));
    rProfile *= mix(1.0, 0.74, smoothstep(0.55, 1.0, yn));

    float rXZ = length(q.xz);
    float dBody = rXZ - rProfile;
    dBody = smax(dBody, q.y - 0.765, 0.055);
    dBody = smax(dBody, 0.022 - q.y, 0.032);

    float segBand = smoothstep(0.08, 0.16, q.y) * smoothstep(0.74, 0.65, q.y);
    if (segBand > 0.001) {
        float ang = atan(q.z, q.x);
        float nVert = 10.0;
        float uAng = abs(fract(ang * nVert / TAU + 0.5) - 0.5) * 2.0;
        float uRow = abs(fract((q.y - 0.13) * 6.55) - 0.5) * 2.0;

        float gV = smoothstep(0.03, 0.26, uAng);
        float gH = smoothstep(0.04, 0.28, uRow);
        float ribBlock = gV * gH;

        float pillow = 0.008 * sin(uAng * PI * 0.5) * sin(uRow * PI * 0.5);
        float grooveDepth = (1.0 - ribBlock) * 0.024 - pillow;
        dBody += grooveDepth * segBand;
        grooveMask = mix(1.0, ribBlock, segBand);
    }

    float dBasePlug = sdCylinder(q - vec3(0.0, 0.035, 0.0), 0.135, 0.018);
    dBody = smin(dBody, dBasePlug, 0.012);
    float dMin = dBody;

    // 2. Metallic Neck / Collar
    float dNeck = sdCylinder(q - vec3(0.0, 0.805, 0.0), 0.108, 0.068);
    float dFlange = sdCylinder(q - vec3(0.0, 0.772, 0.0), 0.128, 0.016);
    dNeck = smin(dNeck, dFlange, 0.008);
    if (dNeck < dMin) {
        dMin = dNeck;
        matId = MAT_GUNMETAL;
        grooveMask = 1.0;
    }

    // 3. Fuse Head / Striker Housing
    vec3 qFuse = q - vec3(0.015, 0.922, 0.0);
    float dFuse = sdRoundBox(qFuse, vec3(0.112, 0.064, 0.062), 0.016);
    vec3 qVent = q - vec3(-0.105, 0.905, 0.0);
    float dVentBoss = sdCylinder(qVent.yxz, 0.044, 0.032);
    float dVentHole = sdCylinder(qVent.yxz - vec3(0.0, 0.025, 0.0), 0.026, 0.035);
    dFuse = smin(dFuse, dVentBoss, 0.012);
    dFuse = smax(dFuse, -dVentHole, 0.006);
    if (dFuse < dMin) {
        dMin = dFuse;
        matId = MAT_GUNMETAL;
        grooveMask = 1.0;
    }

    // 4. Olive-Drab Safety Lever (Spoon)
    float dSp = sdSpoon(q);
    if (dSp < dMin) {
        dMin = dSp;
        matId = MAT_OLIVE;
        grooveMask = 1.0;
    }

    // 5. Steel Pull Ring & Cotter Pin
    float dPin = sdCylinder((q - vec3(0.115, 0.915, 0.068)).xzy, 0.018, 0.030);
    vec3 qRing = q - vec3(0.185, 0.808, 0.118);
    qRing.xz = rot2(-0.42) * qRing.xz;
    qRing.yz = rot2(0.28) * qRing.yz;
    float dRing = sdTorus(qRing.xzy, vec2(0.122, 0.0135));
    float dHardware = min(dPin, dRing);
    if (dHardware < dMin) {
        dMin = dHardware;
        matId = MAT_RING;
        grooveMask = 1.0;
    }

    return dMin;
}

// ----------------------------------------------------------------------------
// Complete Scene SDF
// ----------------------------------------------------------------------------

struct HitInfo {
    float d;
    int matId;
    float aux;
};

HitInfo mapScene(vec3 p) {
    float rockId;
    float dG = sdGround(p, rockId);

    HitInfo res;
    res.d = dG;
    res.matId = MAT_GROUND;
    res.aux = rockId;

    if (length(p - (GREN_POS + vec3(0.05, 0.52, 0.02))) < 0.92) {
        int gMat;
        float gMask;
        float dGren = sdGrenade(p, gMat, gMask);
        if (dGren < res.d) {
            res.d = dGren;
            res.matId = gMat;
            res.aux = gMask;
        }
    }
    return res;
}

float mapDist(vec3 p) {
    return mapScene(p).d;
}

// Unit-sign tetrahedral normal
vec3 calcNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapDist(p + k.xyy * eps) +
        k.yyx * mapDist(p + k.yyx * eps) +
        k.yxy * mapDist(p + k.yxy * eps) +
        k.xxx * mapDist(p + k.xxx * eps)
    );
}

float calcSolidShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(ro + rd * t);
        if (h < 0.001) return 0.0;
        res = min(res, k * h / t);
        t += clamp(h, 0.015, 0.16);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = mapDist(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Volumetric Smoke Plume Field (Continuous Nozzle Jet -> Sculptural Billows)
// ----------------------------------------------------------------------------

// Smooth continuous plume centerline starting right at the grenade vent nozzle
vec3 plumeSpine(float s) {
    // Starts at VENT_POS (0.31, 0.905, 0.015), blasts left-upward then curls into tall crown
    float x = VENT_POS.x - 1.32 * pow(s, 0.88) - 0.12 * sin(s * 3.8);
    float y = VENT_POS.y + 1.48 * pow(s, 0.92) + 0.06 * sin(s * 5.2);
    float z = VENT_POS.z + 0.16 * sin(s * 3.2) - 0.22 * s * s;
    return vec3(x, y, z);
}

// Continuous distance & closest parameter s along the plume spine
float evalPlumeEnvelope(vec3 p, float t, out float sOut) {
    vec3 rel = p - VENT_POS;
    vec3 axis = normalize(vec3(-0.66, 0.74, -0.09));
    float s = clamp(dot(rel, axis) / 1.98, 0.0, 1.0);
    sOut = s;

    // 1-step refinement toward true closest point on spine
    vec3 sp0 = plumeSpine(s);
    vec3 sp1 = plumeSpine(clamp(s + 0.02, 0.0, 1.0));
    vec3 tang = normalize(sp1 - sp0 + vec3(1e-5));
    s = clamp(s + dot(p - sp0, tang) / 1.98 * 0.55, 0.0, 1.0);
    sOut = s;

    vec3 sp = plumeSpine(s);

    // Radius expands smoothly from tight nozzle stream (0.048) to dense billowing crown (0.64)
    float rSpine = mix(0.048, 0.64, pow(s, 0.78));
    // Slight breathing expansion in the mid-plume cauliflower mass
    rSpine += 0.08 * sin(s * PI) * (0.85 + 0.15 * sin(t * 1.2 + s * 4.0));

    float dSpine = length(p - sp) - rSpine;

    // Sculptural overlapping cauliflower sub-knuckles smoothly unioned (no pinched balls!)
    float p1 = sin(t * 1.35) * 0.025;
    float p2 = cos(t * 1.05 + 1.1) * 0.032;

    // Central hero cauliflower knuckle right above-left of grenade (iconic dense cool-grey mass)
    float dKnuckle = length((p - vec3(-0.16, 1.38 + p1, 0.14)) * vec3(0.95, 1.08, 1.02)) - 0.40;
    // Lower-left billowing fold tucked beside the central mass
    float dSideLobe = length((p - vec3(-0.56, 1.46 - p1, -0.02)) * vec3(0.92, 1.05, 1.05)) - 0.36;
    // Upper-left sunlit crown lobe
    float dCrown = length((p - vec3(-0.74, 1.92 + p2, -0.06)) * vec3(0.90, 0.96, 1.08)) - 0.54;

    float dShape = smin(dSpine, dKnuckle, 0.16);
    dShape = smin(dShape, dSideLobe, 0.18);
    dShape = smin(dShape, dCrown, 0.22);

    // Cleanly trim only behind the solid fuse nozzle plane so smoke emerges forward-left from port
    float nozzlePlane = dot(p - (VENT_POS + vec3(0.025, -0.015, 0.0)), normalize(vec3(0.84, -0.54, 0.0)));
    dShape = smax(dShape, nozzlePlane, 0.035);

    // Convert SDF to soft-bounded field in [0, 1]
    float envCore = 1.0 - smoothstep(-0.18, 0.22, dShape);

    // Subtle wispy sunlit haze skirt on lower-left and soft upper-right curl
    float dMist = length((p - vec3(-0.88, 1.16, -0.18)) * vec3(0.85, 1.15, 1.2)) - 0.44;
    float envMist = (1.0 - smoothstep(-0.10, 0.32, dMist)) * 0.34;

    float dWisp = length((p - vec3(-0.08, 1.98, -0.22)) * vec3(1.12, 0.88, 1.25)) - 0.36;
    float envWisp = (1.0 - smoothstep(-0.10, 0.28, dWisp)) * 0.38;

    return max(envCore, max(envMist, envWisp));
}

// Full-detail volumetric smoke density (high-frequency cauliflower turbulence)
float sampleSmoke(vec3 p, float t, out float age) {
    float env = evalPlumeEnvelope(p, t, age);
    if (env <= 0.003) return 0.0;

    // Continuous advection & curl warp along the venting flow
    vec3 flowDir = normalize(vec3(-0.64, 0.76, -0.09));
    vec3 advP = p - flowDir * (t * 0.62);

    // Stronger swirl & curl warp as plume expands aloft, tighter high-speed turbulence at vent
    vec3 warp = curlWarp(advP, t) * mix(0.28, 0.62, pow(age, 0.65));
    vec3 q = advP + warp;

    // Multi-scale cauliflower billow FBM (higher freq near nozzle, layered puffs aloft)
    float freq = mix(5.4, 2.55, pow(age, 0.62));
    float billow = billowFbm3(q * freq);
    float microBillow = billowFbm3Low(q * freq * 2.45 - flowDir * t * 0.95);

    // Deeply carve cauliflower crevices into the envelope so it reads as sculpted opaque billows
    float carve = mix(0.42, 0.72, smoothstep(0.02, 0.75, age));
    float field = env - carve * (1.0 - billow) - 0.16 * (1.0 - microBillow);

    // Crisp opaque billowing density ramp (eliminates soft Gaussian look!)
    float dens = smoothstep(0.04, 0.34, field);
    // Boost density near the pressurized nozzle and dense central knuckle
    float peakDens = mix(6.8, 3.8, age);
    float openScale = mix(0.88, 1.0, clamp(uOpen, 0.0, 1.0));
    return dens * peakDens * openScale;
}

// Fast low-octave smoke density for 6-step Beer-Lambert self-shadowing
float sampleSmokeShadow(vec3 p, float t) {
    float age;
    float env = evalPlumeEnvelope(p, t, age);
    if (env <= 0.008) return 0.0;

    vec3 flowDir = normalize(vec3(-0.64, 0.76, -0.09));
    vec3 advP = p - flowDir * (t * 0.62);
    float freq = mix(4.8, 2.45, pow(age, 0.62));
    float billow = billowFbm3Low(advP * freq);

    float carve = mix(0.38, 0.66, smoothstep(0.02, 0.75, age));
    float field = env - carve * (1.0 - billow);
    float dens = smoothstep(0.04, 0.34, field);
    return dens * mix(6.0, 3.5, age);
}

// Henyey-Greenstein phase function
float hgPhase(float cosTheta, float g) {
    float g2 = g * g;
    float denom = max(1.0 + g2 - 2.0 * g * cosTheta, 0.001);
    return (1.0 - g2) / (4.0 * PI * pow(denom, 1.5));
}

vec2 intersectBox(vec3 ro, vec3 rd, vec3 bMin, vec3 bMax) {
    vec3 invR = 1.0 / rd;
    vec3 t0s = (bMin - ro) * invR;
    vec3 t1s = (bMax - ro) * invR;
    vec3 tSmaller = min(t0s, t1s);
    vec3 tBigger  = max(t0s, t1s);
    float tNear = max(max(tSmaller.x, tSmaller.y), tSmaller.z);
    float tFar  = min(min(tBigger.x, tBigger.y), tBigger.z);
    return vec2(max(tNear, 0.0), tFar);
}

// ----------------------------------------------------------------------------
// Lighting Configuration
// ----------------------------------------------------------------------------

struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 ambCool;
    vec3 ambWarm;
    vec3 rimDir;
    vec3 rimCol;
    float mieBoost;
    float bgWarm;
};

LightRig getLightRig(int mode) {
    LightRig L;
    if (mode == 1) {
        // Pure neutral grayscale study
        L.keyDir   = normalize(vec3(-0.78, 0.46, -0.34));
        L.keyCol   = vec3(2.85);
        L.ambCool  = vec3(0.22);
        L.ambWarm  = vec3(0.24);
        L.rimDir   = normalize(vec3(-0.72, 0.36, -0.58));
        L.rimCol   = vec3(1.55);
        L.mieBoost = 1.05;
        L.bgWarm   = 0.70;
    } else if (mode == 2) {
        // Grazing raking key light
        L.keyDir   = normalize(vec3(-0.94, 0.17, 0.29));
        L.keyCol   = vec3(1.00, 0.90, 0.74) * 3.15;
        L.ambCool  = vec3(0.14, 0.19, 0.27);
        L.ambWarm  = vec3(0.38, 0.28, 0.16);
        L.rimDir   = normalize(vec3(-0.80, 0.25, -0.54));
        L.rimCol   = vec3(1.00, 0.82, 0.52) * 1.35;
        L.mieBoost = 0.90;
        L.bgWarm   = 0.60;
    } else if (mode == 3) {
        // Strong backlit Mie-scattering rim light
        L.keyDir   = normalize(vec3(-0.56, 0.34, -0.75));
        L.keyCol   = vec3(1.00, 0.78, 0.44) * 3.90;
        L.ambCool  = vec3(0.12, 0.17, 0.26);
        L.ambWarm  = vec3(0.42, 0.28, 0.14);
        L.rimDir   = normalize(vec3(-0.48, 0.30, -0.82));
        L.rimCol   = vec3(1.00, 0.74, 0.36) * 2.55;
        L.mieBoost = 1.85;
        L.bgWarm   = 1.18;
    } else {
        // Mode 0: Hero photoreal matching reference 05.png
        L.keyDir   = normalize(vec3(-0.82, 0.42, -0.39));
        L.keyCol   = vec3(1.00, 0.80, 0.48) * 3.15;
        L.ambCool  = vec3(0.15, 0.20, 0.29);
        L.ambWarm  = vec3(0.44, 0.30, 0.14);
        L.rimDir   = normalize(vec3(-0.74, 0.35, -0.57));
        L.rimCol   = vec3(1.00, 0.78, 0.42) * 2.10;
        L.mieBoost = 1.38;
        L.bgWarm   = 0.95;
    }
    return L;
}

// ----------------------------------------------------------------------------
// Background & Atmospheric Sunlit Haze (smooth out-of-focus falloff)
// ----------------------------------------------------------------------------

vec3 evalBackground(vec3 rd, vec2 uv, LightRig L) {
    // Deep moody dark charcoal-slate backdrop on the right (lumMin >= 2, no harsh horizon)
    vec3 darkSlate = vec3(0.014, 0.017, 0.023);
    vec3 midSlate  = vec3(0.022, 0.026, 0.034);
    vec3 bg = mix(darkSlate, midSlate, smoothstep(-0.25, 0.45, rd.y));

    // Warm sunlit upper-left backlight haze entering behind the smoke plume
    float sunAlign = max(dot(rd, L.keyDir), 0.0);
    float upperLeftGlow = smoothstep(0.12, -0.58, uv.x) * smoothstep(-0.14, 0.48, uv.y);
    vec3 warmHaze = mix(vec3(0.38, 0.27, 0.14), vec3(0.88, 0.76, 0.56), pow(upperLeftGlow, 1.4));
    bg += warmHaze * (pow(upperLeftGlow, 2.0) * 0.46 + pow(sunAlign, 5.5) * 0.38) * L.bgWarm;

    // Soft smoky mid-left ambient haze
    float lowLeftMist = smoothstep(0.18, -0.52, uv.x) * smoothstep(-0.36, 0.06, uv.y) * smoothstep(0.35, -0.05, uv.y);
    bg += vec3(0.085, 0.075, 0.062) * lowLeftMist * L.bgWarm * 0.55;

    return bg;
}

// ----------------------------------------------------------------------------
// PBR Shading for Grenade & Rocky Gravel
// ----------------------------------------------------------------------------

float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 0.0001);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadeSolid(vec3 p, vec3 n, vec3 rd, HitInfo hit, LightRig L, vec3 bgCol, float t) {
    vec3 v = -rd;

    if (hit.matId == MAT_GROUND) {
        float distCam = length(p.xz - vec2(0.0, 0.3));
        float dofSoft = smoothstep(3.8, 1.3, distCam);
        float e = 0.006;
        float b0 = fbm2(p.xz * 24.0) * 0.65 + noise2(p.xz * 72.0) * 0.35;
        float bx = fbm2((p.xz + vec2(e, 0.0)) * 24.0) * 0.65 + noise2((p.xz + vec2(e, 0.0)) * 72.0) * 0.35;
        float bz = fbm2((p.xz + vec2(0.0, e)) * 24.0) * 0.65 + noise2((p.xz + vec2(0.0, e)) * 72.0) * 0.35;
        vec3 bump = vec3((b0 - bx) / e, 0.0, (b0 - bz) / e) * 0.022 * dofSoft;
        n = normalize(n + bump);
    } else if (hit.matId == MAT_OLIVE) {
        float e = 0.004;
        float b0 = noise3(p * 68.0) * 0.6 + noise3(p * 150.0) * 0.4;
        float bx = noise3((p + vec3(e, 0.0, 0.0)) * 68.0) * 0.6 + noise3((p + vec3(e, 0.0, 0.0)) * 150.0) * 0.4;
        float by = noise3((p + vec3(0.0, e, 0.0)) * 68.0) * 0.6 + noise3((p + vec3(0.0, e, 0.0)) * 150.0) * 0.4;
        float bz = noise3((p + vec3(0.0, 0.0, e)) * 68.0) * 0.6 + noise3((p + vec3(0.0, 0.0, e)) * 150.0) * 0.4;
        n = normalize(n + vec3(b0 - bx, b0 - by, b0 - bz) * 0.32);
    } else {
        float b0 = noise3(p * 95.0);
        float bx = noise3((p + vec3(0.003, 0.0, 0.0)) * 95.0);
        float by = noise3((p + vec3(0.0, 0.003, 0.0)) * 95.0);
        n = normalize(n + vec3(b0 - bx, b0 - by, 0.0) * 0.16);
    }

    vec3 albedo = vec3(0.10);
    float rough = 0.65;
    float metal = 0.0;
    float cavity = 1.0;

    if (hit.matId == MAT_GROUND) {
        float rId = hit.aux;
        float grit = fbm2(p.xz * 18.0);
        vec3 rockDark  = vec3(0.048, 0.052, 0.058);
        vec3 rockLight = vec3(0.138, 0.135, 0.130);
        vec3 rockWarm  = vec3(0.120, 0.104, 0.086);
        albedo = mix(rockDark, rockLight, smoothstep(0.25, 0.85, rId) * 0.72 + grit * 0.28);
        albedo = mix(albedo, rockWarm, smoothstep(0.65, 0.95, fract(rId * 13.7)) * 0.35);
        rough = mix(0.58, 0.86, grit);
        metal = 0.02;
    } else if (hit.matId == MAT_OLIVE) {
        float grime = fbm2(p.xy * 12.0 + p.z * 8.0);
        vec3 oliveBase = vec3(0.175, 0.205, 0.088);
        vec3 oliveDark = vec3(0.080, 0.096, 0.044);
        vec3 edgeMetal = vec3(0.28, 0.29, 0.24);
        cavity = mix(0.32, 1.0, hit.aux);
        float edgeWear = smoothstep(0.62, 0.96, hit.aux) * smoothstep(0.55, 0.82, grime) * 0.28;
        albedo = mix(oliveDark, oliveBase, cavity * (0.78 + 0.22 * grime));
        albedo = mix(albedo, edgeMetal, edgeWear);
        rough = mix(0.34, 0.56, 1.0 - edgeWear * 1.4) + (1.0 - cavity) * 0.22;
        metal = mix(0.18, 0.52, edgeWear);
    } else if (hit.matId == MAT_GUNMETAL) {
        float wear = fbm2(p.xy * 22.0 + p.z * 14.0);
        albedo = mix(vec3(0.082, 0.088, 0.096), vec3(0.18, 0.19, 0.20), wear * 0.55);
        rough = mix(0.30, 0.48, wear);
        metal = 0.76;
    } else {
        albedo = vec3(0.58, 0.60, 0.62);
        rough = 0.24;
        metal = 0.92;
    }

    float shSolid = calcSolidShadow(p + n * 0.004, L.keyDir, 0.02, 3.2, 14.0);
    float ao = calcAO(p, n) * cavity;

    // Volumetric smoke shadow projected onto ground & grenade
    float smokeTau = 0.0;
    for (int i = 0; i < 3; i++) {
        float sd = 0.35 + 0.55 * float(i);
        smokeTau += sampleSmokeShadow(p + L.keyDir * sd, t) * 0.20;
    }
    float shSmoke = exp(-smokeTau * 0.65);

    // Dramatic warm golden sunlit streak cutting diagonally across gravel beneath plume (matching 05.png)
    float shaft = 1.0;
    vec3 shaftTint = vec3(1.0);
    if (hit.matId == MAT_GROUND && uLightMode != 2) {
        vec2 gRel = p.xz - vec2(0.06, 0.24);
        vec2 beamDir = normalize(vec2(0.82, 0.57));
        float across = abs(dot(gRel, vec2(-beamDir.y, beamDir.x)));
        float along  = dot(gRel, beamDir);
        float corridor = smoothstep(0.72, 0.14, across) * smoothstep(-1.45, -0.25, along) * smoothstep(1.85, 0.35, along);
        shaft = mix(0.10, 1.55, corridor);
        shaftTint = mix(vec3(0.85, 0.90, 1.0), vec3(1.12, 0.96, 0.72), corridor);
    }

    float sh = shSolid * shSmoke * shaft;

    vec3 h = normalize(L.keyDir + v);
    float NoL = max(dot(n, L.keyDir), 0.0);
    float NoV = max(dot(n, v), 0.001);
    float NoH = max(dot(n, h), 0.0);
    float VoH = max(dot(v, h), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metal);
    float D = D_GGX(NoH, rough);
    float G = G_SchlickGGX(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metal);
    vec3 direct = (kD * albedo / PI + spec) * (L.keyCol * shaftTint) * NoL * sh;

    // Crisp backlit warm rim light along left grenade ribs & gravel edges
    vec3 hr = normalize(L.rimDir + v);
    float fresnel = pow(1.0 - NoV, 3.8);
    float rimFacing = smoothstep(-0.25, 0.85, dot(n, L.rimDir));
    float rimSpec = D_GGX(max(dot(n, hr), 0.0), max(rough * 0.85, 0.16)) * 0.25;
    vec3 rimLight = L.rimCol * (fresnel * 0.48 + rimSpec * (0.25 + 0.75 * metal)) * rimFacing * shSolid * (0.30 + 0.70 * min(shaft, 1.2));

    // Subtle cool front-right fill so grenade ribs & pull ring read crisply
    vec3 fillDir = normalize(vec3(0.55, 0.42, 0.72));
    float fillNoL = max(dot(n, fillDir), 0.0);
    vec3 fillH = normalize(fillDir + v);
    float fillSpec = D_GGX(max(dot(n, fillH), 0.0), max(rough, 0.25)) * 0.14;
    vec3 fillLight = (kD * albedo / PI * 0.55 + F0 * fillSpec) * L.ambCool * 1.45 * fillNoL * ao;

    // Warm bounce from sunlit gravel onto lower grenade ribs
    float upMask = clamp(0.5 - 0.5 * n.y, 0.0, 1.0);
    float nearGround = exp(-max(p.y, 0.0) * 1.8);
    vec3 bounce = albedo * (1.0 - metal * 0.5) * L.ambWarm * upMask * nearGround * 0.60 * ao;

    // Hemispheric ambient
    vec3 hemi = mix(L.ambCool * 0.35, L.ambCool * 0.95, 0.5 + 0.5 * n.y) * albedo * (1.0 - metal * 0.65) * ao;

    vec3 col = direct + rimLight + fillLight + bounce + hemi;

    // Soft out-of-focus background falloff on distant gravel — completely eliminates harsh horizon line!
    if (hit.matId == MAT_GROUND) {
        float dist = length(p.xz - vec2(0.0, 0.25));
        float farFade = smoothstep(1.45, 4.10, dist);
        // Also gently soften anything far behind the grenade (negative z)
        float backFade = smoothstep(-0.35, -2.25, p.z);
        float blendBg = clamp(max(farFade, backFade * 0.92), 0.0, 1.0);
        col = mix(col, bgCol, blendBg);
    }

    return col;
}

// ----------------------------------------------------------------------------
// Volumetric Smoke Raymarcher (Deep Sculptural Self-Shadow + Golden Mie Rim)
// ----------------------------------------------------------------------------

void marchSmokePlume(
    vec3 ro, vec3 rd, float tMax, float jitter, LightRig L, float t,
    out vec3 outScatter, out float outTrans
) {
    outScatter = vec3(0.0);
    outTrans = 1.0;

    vec3 bMin = vec3(-2.15, 0.45, -1.15);
    vec3 bMax = vec3( 0.55, 2.85,  1.05);
    vec2 hitBox = intersectBox(ro, rd, bMin, bMax);

    float tStart = hitBox.x;
    float tEnd   = min(hitBox.y, tMax);
    if (tStart >= tEnd) return;

    const int STEPS = 64;
    float stepLen = (tEnd - tStart) / float(STEPS);
    float rayT = tStart + jitter * stepLen;

    // Dual-lobe Henyey-Greenstein phase function
    float cosTheta = dot(rd, L.keyDir);
    float hgFwd  = hgPhase(cosTheta, 0.74);
    float hgBack = hgPhase(cosTheta, -0.22);

    // Extinction coefficient (opaque sculptural military smoke)
    float sigmaT = 3.15;

    for (int i = 0; i < STEPS; i++) {
        if (outTrans < 0.012) break;

        vec3 p = ro + rd * rayT;
        float age = 0.0;
        float dens = sampleSmoke(p, t, age);

        if (dens > 0.005) {
            // 6-step exponential Beer-Lambert self-shadowing toward key light
            float tauL = 0.0;
            float sDist = 0.042;
            for (int j = 0; j < 6; j++) {
                float sd = sampleSmokeShadow(p + L.keyDir * sDist, t);
                tauL += sd * sDist * 1.45;
                sDist *= 1.72;
            }

            // Directional surface relief derivative along key light (carves crisp cauliflower ridges!)
            float dLight = sampleSmokeShadow(p + L.keyDir * 0.055, t);
            float ridgeSlope = clamp((dens - dLight) * 0.28 + 0.5, 0.0, 1.0);

            // Strong Beer-Lambert self-shadowing: thick camera-facing billows stay rich medium-dark grey,
            // while thin left/back edges transmit bright sunlit gold!
            float T_direct = exp(-tauL * 2.15);
            float T_multi  = 0.24 * exp(-tauL * 0.58) + 0.055 * exp(-tauL * 0.16);
            float directAtten = T_direct + T_multi;

            // Powder effect accentuates dark crevices inside billowing cauliflower folds
            float powder = 1.0 - 0.68 * exp(-dens * 1.35);
            float relief = mix(0.45, 1.25, ridgeSlope);

            // ONLY the sunlit left/back thin rim gets intense warm golden-amber Mie forward scattering
            float backlitRim = exp(-tauL * 1.35) * smoothstep(0.10, -0.88, p.x);
            float thinSubsurf = max(exp(-tauL * 0.72) - exp(-tauL * 2.40), 0.0);

            // Direct sunlit ridge illumination (sculpted silver-grey on thick ridges, warm gold on backlit rim)
            vec3 ridgeCol = mix(vec3(0.76, 0.78, 0.82), L.keyCol * 0.36, clamp(T_direct * 1.4, 0.0, 1.0));
            vec3 directLight = ridgeCol * directAtten * relief * (0.42 + hgBack * 1.85) * mix(0.65, 1.0, powder);

            // Intense golden-cream Mie backlit edge (matches 05.png left rim!)
            vec3 goldenRim = L.rimCol * (backlitRim * (0.35 + hgFwd * 1.65 * L.mieBoost) + thinSubsurf * 0.62 * L.mieBoost);

            // Deep cool blue-grey ambient in shadowed cauliflower folds (medium-to-dark sculptural grey!)
            // Vertical gradient + local crevice occlusion
            float topAO = smoothstep(0.72, 2.25, p.y);
            float creviceAO = mix(0.32, 1.0, clamp(ridgeSlope * 0.7 + exp(-dens * 0.38) * 0.3, 0.0, 1.0));
            vec3 coolAmbient = mix(L.ambCool * 0.34, L.ambCool * 1.18, topAO) * creviceAO;

            // Subtle warm bounce from the sunlit gravel below
            float bounceMask = exp(-max(p.y - 0.85, 0.0) * 1.75) * smoothstep(0.45, -0.75, p.x);
            vec3 groundBounce = L.ambWarm * bounceMask * 0.24;

            // Neutral cool silver-grey smoke albedo
            vec3 smokeAlbedo = mix(vec3(0.62, 0.65, 0.69), vec3(0.72, 0.73, 0.75), age);
            vec3 scatterCol = smokeAlbedo * (directLight + coolAmbient + groundBounce) + goldenRim * 0.68;

            // Beer-Lambert integration
            float stepTrans = exp(-dens * stepLen * sigmaT);
            outScatter += outTrans * (1.0 - stepTrans) * scatterCol;
            outTrans *= stepTrans;
        }

        rayT += stepLen;
    }
}

// ----------------------------------------------------------------------------
// Fine Backlit Ash & Dust Motes (concentrated ONLY near backlit smoke edge)
// ----------------------------------------------------------------------------

vec3 evalDustMotes(vec2 uv, float t, LightRig L, float smokeTrans) {
    vec3 col = vec3(0.0);

    // Tightly restrict motes to the backlit air immediately around the left/lower-left smoke plume
    // (zero star-like dots across the right sky!)
    float zoneLeft = smoothstep(0.06, -0.34, uv.x) * smoothstep(-0.28, 0.08, uv.y) * smoothstep(0.42, 0.02, uv.y);
    // Thin edge around the rising vent mist
    float zoneVent = exp(-length((uv - vec2(-0.08, 0.02)) * vec2(3.5, 4.5)));
    float plumeMask = clamp(max(zoneLeft, zoneVent * 0.65), 0.0, 1.0);
    if (plumeMask < 0.01) return col;

    for (int layer = 0; layer < 2; layer++) {
        float fl = float(layer);
        float scale = (layer == 0) ? 22.0 : 38.0;
        vec2 drift = vec2(-0.16, 0.22) * t * (0.65 + 0.35 * fl);
        vec2 p = uv * scale - drift;
        vec2 id = floor(p);
        vec2 f = fract(p) - 0.5;

        float h = hash12(id + fl * 47.3);
        if (h > 0.84) {
            vec2 off = (hash22(id + fl * 91.1) - 0.5) * 0.66;
            float d = length(f - off);
            float rad = mix(0.024, 0.068, fract(h * 19.7));
            float speck = smoothstep(rad, rad * 0.18, d);

            vec3 moteCol = mix(L.keyCol * 0.38, L.rimCol * 0.62, fract(h * 7.3));
            col += speck * plumeMask * moteCol * (0.25 + 0.75 * smokeTrans);
        }
    }
    return col;
}

// ----------------------------------------------------------------------------
// ACES Filmic Tonemapping
// ----------------------------------------------------------------------------

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Main
// ----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;
    float t = uTime;

    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on grenade vent, metal spoon, pull ring & dense swirling smoke folds
        ta = GREN_POS + vec3(-0.08, 0.85, 0.02);
        ro = ta + vec3(-0.06, 0.07, 1.38);
        fl = 1.46;
    } else {
        // Hero photoreal framing matching reference 05.png
        ta = vec3(-0.03, 0.72, 0.0);
        ro = vec3(-0.05, 0.88, 3.52);
        fl = 1.40;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

    LightRig L = getLightRig(uLightMode);

    // 1. Raymarch solid scene
    float tHit = 12.0;
    bool hitSolid = false;
    HitInfo hit;
    hit.d = 1e5;
    hit.matId = MAT_GROUND;
    hit.aux = 0.0;

    float rayT = 0.05;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * rayT;
        HitInfo h = mapScene(p);
        if (h.d < 0.0008 * max(1.0, rayT * 0.5)) {
            tHit = rayT;
            hit = h;
            hitSolid = true;
            break;
        }
        rayT += h.d;
        if (rayT > 12.0) break;
    }

    // 2. Shade solid surface or moody backlit background
    vec3 bgCol = evalBackground(rd, uv, L);
    vec3 sceneCol = bgCol;

    if (hitSolid) {
        vec3 p = ro + rd * tHit;
        float eps = (hit.matId == MAT_GROUND) ? 0.0025 : 0.0012;
        vec3 n = calcNormal(p, eps);
        sceneCol = shadeSolid(p, n, rd, hit, L, bgCol, t);
    }

    // 3. Raymarch volumetric smoke plume
    float jitter = ign(gl_FragCoord.xy);
    vec3 smokeLight;
    float smokeTrans;
    marchSmokePlume(ro, rd, tHit, jitter, L, t, smokeLight, smokeTrans);

    vec3 col = sceneCol * smokeTrans + smokeLight;

    // 4. Fine sunlit dust & ash motes concentrated near backlit smoke
    col += evalDustMotes(uv, t, L, smokeTrans);

    // 5. Photographic exposure & ACES filmic tonemapping
    col *= 0.94;
    col = acesToneMap(col);
    col = min(col, vec3(0.985));

    // Gentle edge vignette
    float vig = 1.0 - 0.16 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Linear -> sRGB with clean dark floor (lumMin >= 2, %black < 2%)
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    col = max(col, vec3(0.016));

    // Mode 1: pure neutral grayscale study (R == G == B)
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    fragColor = vec4(col, 1.0);
}
