#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// =============================================================================
// 05_arcane_homing_orb_trail.glsl
// Levitating high-velocity arcane homing energy orb streaking above a dark wet
// tiled obsidian arena floor: incandescent white-cyan swirling core enclosed by
// two counter-rotating tilted golden-cyan gyroscopic orbital rings, trailing a
// curved luminous cobalt-cyan volumetric comet tail laced with spiraling golden
// stardust sparks and casting a vivid gliding pool of cyan & gold light.
// =============================================================================

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Unified Arcane Palette (Locked)
const vec3 COL_FLOOR  = vec3(0.03, 0.05, 0.12);
const vec3 COL_COBALT = vec3(0.08, 0.32, 0.98);
const vec3 COL_CYAN   = vec3(0.10, 0.85, 1.00);
const vec3 COL_GOLD   = vec3(1.00, 0.68, 0.18);
const vec3 COL_CORE   = vec3(1.00, 0.96, 0.86);

// -----------------------------------------------------------------------------
// Math & Procedural Noise Utilities
// -----------------------------------------------------------------------------
mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

mat3 rotXYZ(vec3 e) {
    vec3 c = cos(e);
    vec3 s = sin(e);
    mat3 rx = mat3(1.0, 0.0, 0.0,  0.0, c.x, -s.x,  0.0, s.x, c.x);
    mat3 ry = mat3(c.y, 0.0, s.y,  0.0, 1.0, 0.0,  -s.y, 0.0, c.y);
    mat3 rz = mat3(c.z, -s.z, 0.0,  s.z, c.z, 0.0,  0.0, 0.0, 1.0);
    return rz * ry * rx;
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

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float vnoise3(vec3 p) {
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
    return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.04 + vec2(13.7, 7.1);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * vnoise3(p);
        p = p * 2.07 + vec3(11.3, 5.7, 17.1);
        a *= 0.5;
    }
    return v;
}

// Seamless looping 3D flow noise along a 1D advection axis
float loopFbm3(vec3 p, float phase, vec3 vel) {
    float p0 = fract(phase);
    float p1 = fract(phase + 0.5);
    float w0 = 1.0 - abs(2.0 * p0 - 1.0);
    float w1 = 1.0 - abs(2.0 * p1 - 1.0);
    float n0 = fbm3(p - vel * p0);
    float n1 = fbm3(p - vel * p1 + vec3(19.3, 7.1, 13.7));
    return n0 * w0 + n1 * w1;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

// -----------------------------------------------------------------------------
// Animation & Scene Rig (3-second seamless loop)
// -----------------------------------------------------------------------------
struct SceneRig {
    float loopPhase;
    float loopAngle;
    float charge;
    vec3 orbPos;
    vec3 tailP0;
    vec3 tailP1;
    vec3 tailP2;
    mat3 ring1Mat;
    mat3 ring2Mat;
    mat3 ring3Mat;
};

SceneRig buildRig(float time, float openVal) {
    SceneRig rig;
    rig.loopPhase = fract(time / 3.0);
    rig.loopAngle = rig.loopPhase * TAU;
    rig.charge    = clamp(openVal, 0.0, 1.0);

    // Subtle hovering oscillation synced to 3s loop
    float bob = sin(rig.loopAngle) * 0.045;
    float sway = cos(rig.loopAngle) * 0.025;
    rig.orbPos = vec3(-0.38 + sway, 0.96 + bob, 0.08);

    // Sweeping curved homing comet tail arcing up-right and back
    rig.tailP0 = rig.orbPos;
    rig.tailP1 = vec3(0.55, 1.48 + bob * 0.5, -0.32);
    rig.tailP2 = vec3(2.05, 1.98 - bob * 0.4, -1.15);

    // Two counter-rotating tilted gyroscopic rings + delicate inner harmonic ring
    float a1 = rig.loopAngle * 2.0;
    float a2 = -rig.loopAngle * 2.0;
    float wob = sin(rig.loopAngle) * 0.08;

    rig.ring1Mat = rotXYZ(vec3(0.58 + wob, 0.22, -0.52)) * rotXYZ(vec3(0.0, a1, 0.0));
    rig.ring2Mat = rotXYZ(vec3(-0.62, -0.28 + wob, 0.66)) * rotXYZ(vec3(0.0, a2, 0.0));
    rig.ring3Mat = rotXYZ(vec3(0.24, 0.15, 0.38 - wob)) * rotXYZ(vec3(0.0, a1 * 1.5, 0.0));
    return rig;
}

// Quadratic Bezier evaluation and tangent
vec3 evalTail(SceneRig rig, float s) {
    float u = 1.0 - s;
    return u * u * rig.tailP0 + 2.0 * u * s * rig.tailP1 + s * s * rig.tailP2;
}

vec3 evalTailDeriv(SceneRig rig, float s) {
    return 2.0 * (1.0 - s) * (rig.tailP1 - rig.tailP0) + 2.0 * s * (rig.tailP2 - rig.tailP1);
}

// Fast accurate closest point parameter s in [0, 1] on quadratic Bezier
float closestTailParam(SceneRig rig, vec3 p) {
    // Coarse projection onto chord + 3 Newton refinement steps
    vec3 chord = rig.tailP2 - rig.tailP0;
    float s = clamp(dot(p - rig.tailP0, chord) / max(dot(chord, chord), 1e-5), 0.0, 1.0);
    vec3 dd = 2.0 * (rig.tailP2 - 2.0 * rig.tailP1 + rig.tailP0);
    for (int i = 0; i < 3; i++) {
        vec3 c = evalTail(rig, s) - p;
        vec3 d = evalTailDeriv(rig, s);
        float num = dot(c, d);
        float den = dot(d, d) + dot(c, dd);
        s = clamp(s - num / max(abs(den), 1e-4) * sign(den + 1e-6), 0.0, 1.0);
    }
    return s;
}

// -----------------------------------------------------------------------------
// Solid Geometry SDF (Floor + Orb Core + Sculpted Gyroscopic Rings)
// Material IDs: 1.0 = wet obsidian floor, 2.0 = gyro ring gold, 3.0 = orb core
// -----------------------------------------------------------------------------
float floorHeight(vec2 xz, out float groutMask, out float puddleMask, out float tileId) {
    // Rotate tile grid for dramatic diagonal perspective across the arena
    vec2 p = rot2(0.46) * (xz * 0.92);
    vec2 cell = floor(p);
    vec2 f = fract(p) - 0.5;
    tileId = hash12(cell);

    // Beveled obsidian stone tile seam
    vec2 edge = 0.5 - abs(f);
    float dEdge = min(edge.x, edge.y);
    groutMask = 1.0 - smoothstep(0.014, 0.036, dEdge);

    // Subtle per-tile height offset + micro stone relief
    float tileLift = (tileId - 0.5) * 0.008;
    float stoneGrain = (fbm2(xz * 3.8 + tileId * 11.0) - 0.5) * 0.007;
    float finePits = (vnoise2(xz * 22.0) - 0.5) * 0.0022;

    // Organic wet puddles pooling across tiles
    float pNoise = fbm2(xz * 0.68 + vec2(3.1, -1.7));
    puddleMask = smoothstep(0.36, 0.62, pNoise + tileLift * 8.0);

    float h = tileLift + (stoneGrain + finePits) * (1.0 - 0.72 * puddleMask) - groutMask * 0.022;
    return h;
}

vec2 mapSolid(vec3 p, SceneRig rig) {
    // 1. Wet obsidian arena floor
    float gMask, pMask, tId;
    float fh = floorHeight(p.xz, gMask, pMask, tId);
    float dFloor = p.y - fh;
    vec2 res = vec2(dFloor, 1.0);

    // 2. Sculpted counter-rotating gyroscopic rings (physical metal-energy bands)
    vec3 q = p - rig.orbPos;
    float rBound = length(q);
    if (rBound < 1.15) {
        vec3 q1 = rig.ring1Mat * q;
        float dR1Main = sdTorus(q1, vec2(0.56, 0.017));
        float dR1Sub  = sdTorus(q1, vec2(0.65, 0.0085));

        vec3 q2 = rig.ring2Mat * q;
        float dR2Main = sdTorus(q2, vec2(0.47, 0.015));
        float dR2Sub  = sdTorus(q2, vec2(0.54, 0.0075));

        vec3 q3 = rig.ring3Mat * q;
        float dR3     = sdTorus(q3, vec2(0.35, 0.0065));

        float dRings = min(min(dR1Main, dR1Sub), min(min(dR2Main, dR2Sub), dR3));
        if (dRings < res.x) {
            res = vec2(dRings, 2.0);
        }

        // 3. Inner incandescent core sphere (visible as solid clay sphere in uLightMode 1)
        float dCore = rBound - 0.21;
        if (dCore < res.x) {
            res = vec2(dCore, 3.0);
        }
    }
    return res;
}

// Unit-weight tetrahedron normals (QA contract)
vec3 calcNormal(vec3 p, SceneRig rig) {
    const float eps = 0.0018;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapSolid(p + k.xyy * eps, rig).x +
        k.yyx * mapSolid(p + k.yyx * eps, rig).x +
        k.yxy * mapSolid(p + k.yxy * eps, rig).x +
        k.xxx * mapSolid(p + k.xxx * eps, rig).x
    );
}

// -----------------------------------------------------------------------------
// Volumetric Energy, Gyroscopic Glow, Comet Tail & Spiraling Sparks
// -----------------------------------------------------------------------------
vec3 evalArcaneVolume(vec3 ro, vec3 rd, float maxT, SceneRig rig, bool isReflection) {
    // Bounding sphere encompassing orb + comet tail
    vec3 bCenter = vec3(0.62, 1.32, -0.45);
    float bRad = 2.35;
    vec3 oc = ro - bCenter;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return vec3(0.0);

    float sDisc = sqrt(disc);
    float t0 = max(0.02, -b - sDisc);
    float t1 = min(maxT, -b + sDisc);
    if (t1 <= t0) return vec3(0.0);

    int steps = isReflection ? 22 : 44;
    float dt = (t1 - t0) / float(steps);

    // Subtle interleaved jitter to eliminate banding
    float jitter = hash12(gl_FragCoord.xy + vec2(isReflection ? 37.0 : 0.0)) - 0.5;
    float t = t0 + (0.5 + jitter * 0.65) * dt;

    float boost = 1.0 + 0.72 * rig.charge;
    vec3 accum = vec3(0.0);

    for (int i = 0; i < 44; i++) {
        if (i >= steps) break;
        vec3 p = ro + rd * t;
        vec3 q = p - rig.orbPos;
        float rOrb = length(q);

        // --- A. Incandescent White-Cyan Swirling Orb Core & Plasma Shell ---
        if (rOrb < 0.95) {
            // 3D swirling plasma coordinates
            vec3 swirlP = q;
            swirlP.xz = rot2(rig.loopAngle * 2.0 + rOrb * 5.0) * swirlP.xz;
            swirlP.xy = rot2(-rig.loopAngle + rOrb * 3.5) * swirlP.xy;
            float plasma = loopFbm3(swirlP * 4.8, rig.loopPhase, vec3(0.0, 2.5, 0.0));
            float filaments = smoothstep(0.32, 0.78, plasma);

            // Inner tight white-cyan nucleus (avoids flat white blowout in macro)
            float coreGlow = exp(-rOrb * rOrb * 46.0);
            // Mid swirling cobalt-cyan plasma shell with high-contrast filaments
            float shellDist = abs(rOrb - 0.26);
            float shellGlow = exp(-shellDist * shellDist * 145.0) * (0.28 + 1.45 * filaments);
            float crest = pow(filaments, 3.2) * exp(-shellDist * shellDist * 120.0);
            // Controlled outer cobalt-cyan corona
            float corona = exp(-rOrb * 4.4) * (0.22 + 0.32 * plasma);

            vec3 orbCol =
                mix(COL_CYAN, COL_CORE, 0.72) * (coreGlow * 2.15) +
                mix(COL_COBALT, COL_CYAN, clamp(filaments * 1.2, 0.0, 1.0)) * (shellGlow * 1.32) +
                COL_CORE * (crest * 0.78) +
                mix(COL_COBALT, COL_CYAN, 0.45) * (corona * 0.52);

            accum += orbCol * dt * boost;

            // --- B. Luminous Counter-Rotating Gyroscopic Orbital Rings ---
            vec3 q1 = rig.ring1Mat * q;
            float d1a = abs(sdTorus(q1, vec2(0.56, 0.012)));
            float d1b = abs(sdTorus(q1, vec2(0.65, 0.005)));
            float ang1 = atan(q1.z, q1.x);
            float pulse1 = 0.70 + 0.30 * sin(ang1 * 3.0 - rig.loopAngle * 2.0);

            vec3 q2 = rig.ring2Mat * q;
            float d2a = abs(sdTorus(q2, vec2(0.47, 0.010)));
            float d2b = abs(sdTorus(q2, vec2(0.54, 0.004)));
            float ang2 = atan(q2.z, q2.x);
            float pulse2 = 0.70 + 0.30 * sin(ang2 * 3.0 + rig.loopAngle * 2.0);

            vec3 q3 = rig.ring3Mat * q;
            float d3 = abs(sdTorus(q3, vec2(0.35, 0.005)));

            float gGold1 = exp(-d1a * 58.0) * pulse1 + 0.72 * exp(-d1b * 72.0);
            float gCyan1 = exp(-d1a * 17.0) * 0.35 + exp(-d1b * 24.0) * 0.28;

            float gGold2 = exp(-d2a * 60.0) * pulse2 + 0.72 * exp(-d2b * 76.0);
            float gCyan2 = exp(-d2a * 18.0) * 0.35 + exp(-d2b * 26.0) * 0.28;

            float gCyan3 = exp(-d3 * 62.0) * 0.72;

            vec3 ringCol =
                mix(COL_GOLD, COL_CORE, 0.14) * (gGold1 + gGold2) * 1.95 +
                mix(COL_COBALT, COL_CYAN, 0.68) * (gCyan1 + gCyan2 + gCyan3) * 0.92;

            accum += ringCol * dt * boost;
        }

        // --- C. Curved Luminous Cobalt-Cyan Volumetric Comet Tail ---
        float s = closestTailParam(rig, p);
        vec3 cp = evalTail(rig, s);
        vec3 diff = p - cp;
        float distTail = length(diff);

        float tailRadius = mix(0.24, 0.032, pow(s, 0.75)) * (1.0 + 0.18 * rig.charge);
        if (distTail < tailRadius * 3.8) {
            vec3 tang = normalize(evalTailDeriv(rig, s));
            vec3 refUp = abs(tang.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
            vec3 side = normalize(cross(refUp, tang));
            vec3 upv  = cross(tang, side);
            vec2 localXY = vec2(dot(diff, side), dot(diff, upv));
            float theta = atan(localXY.y, localXY.x);

            // Seamless streaming plasma turbulence moving along the tail
            float streamNoise = loopFbm3(
                vec3(s * 5.5, localXY * 4.2),
                rig.loopPhase * 2.0,
                vec3(2.8, 0.0, 0.0)
            );

            // Helical energy ribbon twisting down the comet tail
            float helix = 0.5 + 0.5 * cos(theta * 2.0 - s * 16.0 + rig.loopAngle * 3.0);
            float helix2 = 0.5 + 0.5 * cos(theta * 3.0 + s * 11.0 - rig.loopAngle * 2.0);

            // Fade smoothly at orb junction and taper cleanly at trailing tip
            float env = smoothstep(0.02, 0.11, s) * (1.0 - smoothstep(0.88, 1.0, s));
            float rNorm = distTail / max(tailRadius, 1e-4);

            // Incandescent spine + cobalt-cyan volumetric plume
            float spine = exp(-rNorm * rNorm * 9.5) * (0.75 + 0.55 * helix);
            float plume = exp(-rNorm * rNorm * 1.9) * (0.35 + 0.95 * streamNoise) * (0.65 + 0.45 * helix2);

            // Spiraling golden filament laced through the comet tail
            float goldHelix = pow(helix, 5.0) * exp(-abs(rNorm - 0.55) * 4.5) * (0.5 + 0.5 * streamNoise);

            vec3 tailCol =
                mix(COL_CYAN, COL_CORE, 0.62) * (spine * 2.6) +
                mix(COL_COBALT, COL_CYAN, clamp(1.0 - rNorm * 0.45, 0.0, 1.0)) * (plume * 1.45) +
                mix(COL_GOLD, COL_CORE, 0.35) * (goldHelix * 2.1);

            accum += tailCol * env * dt * boost;

            // Bright golden-white trailing spark tip at s ~ 1.0
            float dTip = length(p - rig.tailP2);
            if (dTip < 0.22) {
                float tipGlow = exp(-dTip * dTip * 180.0);
                accum += mix(COL_GOLD, COL_CORE, 0.65) * (tipGlow * 5.2 * dt * boost);
            }
        }

        t += dt;
    }

    // --- D. Analytic Spiraling Golden Stardust Sparks & Arcane Glints ---
    // Exact ray-point distance along the ray for crisp, bokeh-sharp sparks
    vec3 sparks = vec3(0.0);
    int numSparks = isReflection ? 18 : 34;
    for (int i = 0; i < 34; i++) {
        if (i >= numSparks) break;
        float fi = float(i);
        float seed = fract(sin(fi * 91.37 + 17.13) * 43758.5453);
        float seed2 = fract(sin(fi * 47.19 + 5.71) * 29183.1234);

        // Stream sparks seamlessly from orb to tail tip over the 3s loop
        float s = fract(fi / float(numSparks) + rig.loopPhase * (1.0 + floor(seed * 2.0)));
        vec3 baseP = evalTail(rig, s);
        vec3 tang = normalize(evalTailDeriv(rig, s));
        vec3 refUp = abs(tang.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
        vec3 side = normalize(cross(refUp, tang));
        vec3 upv  = cross(tang, side);

        // Helical spiral radius around the comet tail
        float spiralAng = s * 14.0 + fi * 2.39996 + rig.loopAngle * 2.0;
        float rad = mix(0.32, 0.06, s) * (0.45 + 0.95 * seed);
        vec3 spPos = baseP + (cos(spiralAng) * side + sin(spiralAng) * upv) * rad;

        // Closest approach to ray
        float proj = dot(spPos - ro, rd);
        if (proj > 0.05 && proj < maxT) {
            vec3 closest = ro + rd * proj;
            float d = length(spPos - closest);
            float twinkle = 0.55 + 0.45 * sin(rig.loopAngle * 3.0 + fi * 5.1);
            float fade = smoothstep(0.02, 0.12, s) * (1.0 - smoothstep(0.86, 1.0, s));
            float sz = mix(0.011, 0.020, seed2);
            float core = exp(-(d * d) / (sz * sz));
            float halo = exp(-d / (sz * 3.8)) * 0.28;
            vec3 sCol = mix(COL_GOLD, COL_CORE, clamp(core * 0.8 + seed2 * 0.25, 0.0, 1.0));
            sparks += sCol * (core * 2.4 + halo) * twinkle * fade * boost;
        }
    }

    // --- E. Delicate Orbiting Golden Arcane Diamond Glints around the Orb ---
    if (!isReflection) {
        for (int j = 0; j < 8; j++) {
            float fj = float(j);
            float ang = fj * (TAU / 8.0) + rig.loopAngle * (mod(fj, 2.0) < 0.5 ? 1.0 : -1.0);
            float elev = sin(fj * 2.1 + rig.loopAngle) * 0.38;
            float orbR = 0.72 + 0.22 * fract(fj * 0.618);
            vec3 gp = rig.orbPos + vec3(cos(ang) * orbR, elev, sin(ang) * orbR);

            float proj = dot(gp - ro, rd);
            if (proj > 0.05 && proj < maxT) {
                vec3 closest = ro + rd * proj;
                vec3 delta = gp - closest;
                // 4-point arcane diamond star silhouette in view plane
                vec3 camRight = normalize(cross(vec3(0.0, 1.0, 0.0), rd));
                vec3 camUp = cross(rd, camRight);
                vec2 dp = vec2(dot(delta, camRight), dot(delta, camUp));
                float dDiamond = (abs(dp.x) + abs(dp.y)) * 0.78;
                float dCross = min(abs(dp.x) + abs(dp.y) * 5.0, abs(dp.y) + abs(dp.x) * 5.0);
                float ringRune = exp(-abs(dDiamond - 0.024) * 140.0) * 0.85;
                float starCore = exp(-dCross * 75.0) * 1.1;
                float pulse = 0.6 + 0.4 * sin(rig.loopAngle * 2.0 + fj * 1.7);
                sparks += mix(COL_GOLD, COL_CORE, 0.45) * (ringRune + starCore) * pulse * boost;
            }
        }
    }

    return accum + sparks;
}

// -----------------------------------------------------------------------------
// PBR Shading Helpers (GGX Specular + Fresnel)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadePointLight(
    vec3 p, vec3 N, vec3 V, vec3 albedo, float rough, vec3 F0,
    vec3 lPos, vec3 lCol, float lRad
) {
    vec3 Lvec = lPos - p;
    float dist = max(length(Lvec), 0.08);
    vec3 L = Lvec / dist;
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(L + V);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Representative sphere/area attenuation for smooth gliding light pool
    float atten = 1.0 / (dist * dist + lRad * lRad);

    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F  = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 diff = (1.0 - F) * albedo / PI;
    return (diff + spec) * lCol * NoL * atten;
}

// -----------------------------------------------------------------------------
// Background Arena Atmosphere
// -----------------------------------------------------------------------------
vec3 evalBackground(vec3 rd, int lightMode) {
    float elev = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    if (lightMode == 1) {
        return mix(vec3(0.06), vec3(0.15), elev);
    }
    vec3 deepArena = COL_FLOOR * 0.055;
    vec3 horizonHaze = mix(COL_FLOOR * 0.16, COL_COBALT * 0.032, 0.34);
    vec3 col = mix(horizonHaze, deepArena, smoothstep(0.42, 0.86, elev));

    // Subtle atmospheric moonlight/rim scatter in backlit mode
    if (lightMode == 3) {
        vec3 backDir = normalize(vec3(0.35, 0.32, -0.88));
        float sunAmt = pow(max(dot(rd, backDir), 0.0), 6.0);
        col += mix(COL_COBALT, COL_CYAN, 0.35) * sunAmt * 0.32;
    }
    return col;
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
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);
    SceneRig rig = buildRig(uTime, uOpen);

    // Camera setup (uCamMode: 0 = hero 3/4 arena shot, 1 = ~2.5x macro on orb & rings)
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        ro = rig.orbPos + vec3(-0.35, 0.34, 1.58);
        ta = rig.orbPos + vec3(0.06, -0.02, 0.0);
        fov = 1.68;
    } else {
        ro = vec3(-0.62, 2.32, 3.65);
        ta = vec3(0.28, 0.96, -0.25);
        fov = 1.38;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarch solid geometry (wet obsidian floor + physical gyro rings + core)
    float t = 0.0;
    float matId = -1.0;
    float maxDist = 24.0;
    for (int i = 0; i < 88; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapSolid(p, rig);
        if (h.x < 0.0012) {
            matId = h.y;
            break;
        }
        t += h.x * 0.85;
        if (t > maxDist) break;
    }

    float boost = 1.0 + 0.72 * rig.charge;
    bool neutralMode = (uLightMode == 1);

    // Directional studio/arena key light based on uLightMode
    vec3 keyDir, keyCol;
    if (uLightMode == 1) {
        keyDir = normalize(vec3(-0.55, 0.78, 0.45));
        keyCol = vec3(1.15);
    } else if (uLightMode == 2) {
        // Grazing raking light across the wet obsidian tiles
        keyDir = normalize(vec3(0.92, 0.14, -0.36));
        keyCol = mix(COL_CYAN, COL_GOLD, 0.45) * 1.45;
    } else if (uLightMode == 3) {
        // Strong dramatic backlit rim
        keyDir = normalize(vec3(0.32, 0.36, -0.88));
        keyCol = mix(COL_COBALT, COL_CORE, 0.40) * 1.85;
    } else {
        // Hero cinematic cool arena moonlight (kept dark so obsidian tiles stay deep)
        keyDir = normalize(vec3(-0.45, 0.65, -0.60));
        keyCol = mix(COL_COBALT, COL_CYAN, 0.22) * 0.24;
    }

    vec3 col = evalBackground(rd, uLightMode);
    float solidT = (matId > 0.0) ? t : maxDist;

    if (matId > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p, rig);
        vec3 V = -rd;
        float NoV = max(dot(N, V), 0.001);

        if (matId < 1.5) {
            // --- Wet Tiled Obsidian Arena Floor ---
            float groutMask, puddleMask, tileId;
            floorHeight(p.xz, groutMask, puddleMask, tileId);

            vec3 albedo = COL_FLOOR * (0.48 + 0.34 * tileId) * (1.0 - 0.65 * groutMask);
            float rough = mix(0.24, 0.032, puddleMask);
            rough = mix(rough, 0.68, groutMask);
            vec3 F0 = mix(vec3(0.055), vec3(0.135), puddleMask);

            if (neutralMode) {
                float lum = mix(0.14, 0.24, tileId) * (1.0 - 0.5 * groutMask);
                albedo = vec3(lum);
                F0 = vec3(0.05);
            }

            // Deep obsidian ambient fill (high-contrast dark arena floor)
            vec3 ambCol = neutralMode ? vec3(0.10) : mix(COL_FLOOR * 0.28, COL_COBALT * 0.025, 0.22);
            vec3 floorCol = albedo * ambCol * (1.0 - 0.45 * groutMask);

            // Key directional light
            vec3 L = keyDir;
            float NoL = max(dot(N, L), 0.0);
            vec3 H = normalize(L + V);
            float D = D_GGX(max(dot(N, H), 0.0), rough);
            float G = G_Smith(NoV, NoL, rough);
            vec3 F  = F_Schlick(max(dot(V, H), 0.0), F0);
            floorCol += ((1.0 - F) * albedo / PI + (D * G * F) / max(4.0 * NoV * NoL, 1e-4)) * keyCol * NoL;

            // Vivid gliding pool of cyan & gold light cast by the orb & comet tail
            if (!neutralMode) {
                // Primary orb cyan-white pool
                floorCol += shadePointLight(
                    p, N, V, albedo, rough, F0,
                    rig.orbPos, mix(COL_CYAN, COL_CORE, 0.16) * 6.8 * boost, 0.36
                );
                // Warm arcane gold ring glow directly below orb
                floorCol += shadePointLight(
                    p, N, V, albedo, rough, F0,
                    rig.orbPos + vec3(0.06, -0.24, 0.16), COL_GOLD * 5.2 * boost, 0.44
                );
                // Comet tail light samples along the spline
                vec3 tMid1 = evalTail(rig, 0.35);
                vec3 tMid2 = evalTail(rig, 0.72);
                floorCol += shadePointLight(
                    p, N, V, albedo, rough, F0,
                    tMid1, mix(COL_COBALT, COL_CYAN, 0.60) * 3.6 * boost, 0.56
                );
                floorCol += shadePointLight(
                    p, N, V, albedo, rough, F0,
                    tMid2, mix(COL_GOLD, COL_CYAN, 0.35) * 2.8 * boost, 0.65
                );

                // Crisp wet-obsidian planar/raytraced reflection of orb, rings & tail
                vec3 refRd = reflect(rd, N);
                if (refRd.y > 0.005) {
                    vec3 reflVol = evalArcaneVolume(p + N * 0.015, refRd, 14.0, rig, true);
                    vec3 reflBg = evalBackground(refRd, uLightMode);
                    vec3 fres = F_Schlick(NoV, F0);
                    float wetReflect = mix(0.35, 1.0, puddleMask) * (1.0 - 0.80 * groutMask);
                    floorCol += (reflBg * 0.45 + reflVol * 1.48) * fres * wetReflect * 3.4;
                }
            } else {
                // Subtle neutral contact shadow under orb in clay/grayscale mode
                float distUnder = length(p.xz - rig.orbPos.xz);
                floorCol *= mix(0.72, 1.0, smoothstep(0.15, 1.25, distUnder));
            }

            // Distance atmospheric haze blending seamlessly into dark arena background
            float fog = 1.0 - exp(-0.0048 * t * t);
            col = mix(floorCol, evalBackground(rd, uLightMode), clamp(fog, 0.0, 0.94));

        } else if (matId < 2.5) {
            // --- Sculpted Gyroscopic Orbital Rings ---
            vec3 albedo = neutralMode ? vec3(0.58) : COL_GOLD;
            float rough = neutralMode ? 0.32 : 0.18;
            vec3 F0 = neutralMode ? vec3(0.08) : vec3(0.95, 0.68, 0.22);

            float NoL = max(dot(N, keyDir), 0.0);
            vec3 H = normalize(keyDir + V);
            float D = D_GGX(max(dot(N, H), 0.0), rough);
            float G = G_Smith(NoV, NoL, rough);
            vec3 F  = F_Schlick(max(dot(V, H), 0.0), F0);

            col = albedo * (neutralMode ? 0.24 : 0.14)
                + ((1.0 - F) * albedo / PI + (D * G * F) / max(4.0 * NoV * NoL, 1e-4)) * keyCol * NoL;

            if (!neutralMode) {
                float rim = pow(1.0 - NoV, 2.2);
                col += mix(COL_GOLD, COL_CORE, 0.16) * (1.05 * boost) + COL_CYAN * (rim * 0.85 * boost);
            } else {
                // Muted neutral specular rim in grayscale mode
                col += vec3(0.12) * pow(1.0 - NoV, 2.5);
            }

        } else {
            // --- Inner Incandescent Orb Core ---
            if (neutralMode) {
                float NoL = max(dot(N, keyDir), 0.0);
                float rim = pow(1.0 - NoV, 2.4);
                col = vec3(0.18 + 0.58 * NoL + 0.16 * rim);
            } else {
                float fres = pow(1.0 - NoV, 1.8);
                vec3 swirlN = N;
                swirlN.xz = rot2(rig.loopAngle * 2.0) * swirlN.xz;
                swirlN.xy = rot2(-rig.loopAngle) * swirlN.xy;
                float nCore = loopFbm3(swirlN * 4.2, rig.loopPhase, vec3(0.0, 2.0, 0.0));
                float hotCenter = pow(NoV, 3.2);
                vec3 swirlCol = mix(COL_COBALT, COL_CYAN, smoothstep(0.28, 0.78, nCore));
                swirlCol = mix(swirlCol, COL_CORE, clamp(hotCenter * 0.72 + fres * 0.18, 0.0, 0.85));
                col = swirlCol * (1.28 * boost);
            }
        }
    }

    // Composite volumetric arcane orb corona, gyroscopic energy, comet tail & golden sparks
    vec3 vol = evalArcaneVolume(ro, rd, solidT, rig, false);
    if (neutralMode) {
        // Pure neutral grayscale with emission strongly muted so 3D form reads cleanly
        float volLum = dot(vol, vec3(0.2126, 0.7152, 0.0722));
        col += vec3(volLum * 0.09);
    } else {
        col += vol;
    }

    // Gentle exposure, subtle cinematic vignette, ACES tone mapping & sRGB encode
    float vig = 1.0 - 0.26 * dot(uv, uv);
    col *= max(vig, 0.42);
    float exposure = neutralMode ? 1.05 : (uCamMode == 1 ? 0.68 : 0.82);
    col = acesToneMap(col * exposure);

    // Deep obsidian shadow floor (~10-16 sRGB) preventing crushed 0.0 pure black
    col = max(col, neutralMode ? vec3(0.025) : vec3(0.0012, 0.0019, 0.0038));
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
