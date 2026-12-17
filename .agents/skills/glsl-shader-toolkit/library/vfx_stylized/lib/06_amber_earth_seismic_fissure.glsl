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
// 06_amber_earth_seismic_fissure.glsl
// Bold Spider-Verse / Hades / Valorant stylized cel-shaded 3D seismic earth
// fissure splitting a dark ink-grouted charcoal tiled arena floor:
//   - Stepped molten yellow-orange lava cracks & recessed magma crater
//   - Sharp ink-outlined faceted terracotta-brown rock spikes erupting in V
//   - Fractured dark charcoal stone slabs with glowing magma cliff walls
//   - Chunky flat-shaded ochre dust clouds & rising glowing ember plume
//
// Controls:
//   uTime      : seamless 3-second loop pulsing magma, floating dust & embers
//   uOpen      : 0..1 widens seismic fissure & raises erupting rock spikes
//   uLightMode : 0 = arena key + magma uplight, 1 = crisp rim key, 2 = magma night
//   uCamMode   : 0 = hero 3/4 view, 1 = low close-up, 2 = tactical orbit
// ============================================================================

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Shared style contract & stylized palette
const vec3 COL_FLOOR       = vec3(0.08, 0.09, 0.12);
const vec3 COL_FLOOR_HI    = vec3(0.14, 0.145, 0.175);
const vec3 COL_INK         = vec3(0.026, 0.020, 0.026);
const vec3 COL_CLIFF_DARK  = vec3(0.24, 0.09, 0.06);
const vec3 COL_CLIFF_MID   = vec3(0.48, 0.17, 0.09);

const vec3 COL_ROCK_SHADOW = vec3(0.26, 0.12, 0.09);
const vec3 COL_ROCK_MID    = vec3(0.68, 0.34, 0.19);
const vec3 COL_ROCK_HI     = vec3(0.91, 0.65, 0.45);

const vec3 COL_LAVA_RED    = vec3(0.80, 0.14, 0.04);
const vec3 COL_LAVA_ORANGE = vec3(0.98, 0.45, 0.06);
const vec3 COL_LAVA_YELLOW = vec3(1.00, 0.78, 0.18);
const vec3 COL_LAVA_CORE   = vec3(1.00, 0.94, 0.62);

const vec3 COL_DUST_SHADOW = vec3(0.64, 0.32, 0.16);
const vec3 COL_DUST_MID    = vec3(0.88, 0.55, 0.29);
const vec3 COL_DUST_HI     = vec3(0.96, 0.77, 0.52);

const float MAT_FLOOR  = 1.0;
const float MAT_LAVA   = 2.0;
const float MAT_SPIKE  = 3.0;
const float MAT_DEBRIS = 4.0;
const float MAT_DUST   = 5.0;

// ----------------------------------------------------------------------------
// Utility & Noise
// ----------------------------------------------------------------------------

float loopPhase() {
    return fract(uTime / 3.0);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float valueNoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 3; i++) {
        v += a * valueNoise2(p);
        p = m * p * 2.07 + vec2(13.1, 7.7);
        a *= 0.5;
    }
    return v;
}

// Voronoi returning vec2(distToCenter, edgeDist)
vec2 voronoiCrack(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    vec2 mg, mr;
    float md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
            }
        }
    }
    float md2 = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            if (dot(mr - r, mr - r) > 0.0001) {
                md2 = min(md2, dot(0.5 * (mr + r), normalize(r - mr)));
            }
        }
    }
    return vec2(sqrt(md), md2);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// 3-band quantized cel ramp with crisp anti-aliased graphic edges
float cel3(float v, float t1, float t2) {
    float b1 = smoothstep(t1 - 0.03, t1 + 0.03, v);
    float b2 = smoothstep(t2 - 0.03, t2 + 0.03, v);
    return 0.5 * b1 + 0.5 * b2;
}

// ----------------------------------------------------------------------------
// Scene Globals (computed once per pixel)
// ----------------------------------------------------------------------------

struct SceneParams {
    float openErupt;
    float tLoop;
    float magmaPulse;
    float emitScale;
};

SceneParams makeParams() {
    SceneParams sp;
    float o = clamp(uOpen, 0.0, 1.0);
    sp.openErupt = mix(0.78, 1.15, smoothstep(0.0, 1.0, o));
    sp.tLoop = loopPhase() * TAU;
    sp.magmaPulse = 0.5 + 0.5 * sin(sp.tLoop);
    sp.emitScale = (uLightMode == 1) ? 0.0 : 1.0;
    return sp;
}

// ----------------------------------------------------------------------------
// Fissure Field (2D signed distance: < 0 inside molten chasm, > 0 on rock slab)
// ----------------------------------------------------------------------------

float fissureCenterX(float z) {
    return 0.18 * sin(z * 1.45 + 0.35)
         + 0.09 * sin(z * 3.6 - 0.9)
         + 0.04 * cos(z * 7.1 + 0.4);
}

float fissureSDF2D(vec2 xz, float openErupt) {
    // Jagged rock-fracture domain perturbation
    float jag = (valueNoise2(xz * 3.2 + vec2(2.1, -1.3)) - 0.5) * 0.16
              + (valueNoise2(xz * 7.5 + vec2(-4.2, 5.1)) - 0.5) * 0.06;

    // 1. Central erupting magma crater
    vec2 craterP = xz - vec2(0.0, -0.52);
    craterP.x *= 0.88;
    float dCrater = length(craterP) - (0.76 * openErupt) + jag * 0.85;

    // 2. Forward meandering seismic trench cutting toward camera (z > -0.55)
    float cx = fissureCenterX(xz.y);
    float halfW = (0.16 + 0.12 * smoothstep(-0.2, 2.3, xz.y)) * openErupt;
    float trenchEnd = smoothstep(-0.75, -0.25, xz.y);
    float dTrench = abs(xz.x - cx) - halfW * trenchEnd + jag * 0.72;
    dTrench = max(dTrench, -0.68 - xz.y);

    // 3. Foreground right-branching lava pool/crack
    vec2 branchR = xz - vec2(0.65, 1.55);
    branchR = rot2(0.55) * branchR;
    float dBranchR = max(abs(branchR.y) - 0.11 * openErupt, abs(branchR.x) - 0.75) + jag * 0.55;

    // 4. Mid-left jagged cross-fracture
    vec2 branchL = xz - vec2(-0.75, 0.75);
    branchL = rot2(-0.35) * branchL;
    float dBranchL = max(abs(branchL.y) - 0.055 * openErupt, abs(branchL.x) - 0.65) + jag * 0.45;

    float d = smin(dCrater, dTrench, 0.10);
    d = smin(d, dBranchR, 0.08);
    d = smin(d, dBranchL, 0.06);
    return d;
}

// ----------------------------------------------------------------------------
// Faceted Rock Spike & Debris Primitives
// ----------------------------------------------------------------------------

// Sharp ink-friendly faceted rock spike built from intersecting tapered planes
float sdFacetedSpike(vec3 p, vec3 basePos, float tiltZ, float tiltX, float yaw, float height, float baseRad) {
    vec3 q = p - basePos;
    q.xz = rot2(yaw) * q.xz;
    q.xy = rot2(tiltZ) * q.xy;
    q.yz = rot2(tiltX) * q.yz;

    // Bounding sphere quick-reject
    float h = max(height, 0.15);
    float b = length(q - vec3(0.0, h * 0.45, 0.0)) - (h * 0.62 + baseRad);
    if (b > 0.35) return b;

    float t = clamp(q.y / h, 0.0, 1.0);
    // Slight stepped chisel taper near mid-height for stylized silhouette
    float chisel = 1.0 - 0.09 * smoothstep(0.42, 0.55, t) + 0.04 * smoothstep(0.68, 0.76, t);
    float r = baseRad * (1.0 - 0.96 * pow(t, 1.08)) * chisel;

    // 5 asymmetric angled facets around the spike
    float f0 = dot(q.xz, vec2( 0.00,  1.00)) - r * 0.92;
    float f1 = dot(q.xz, vec2( 0.94,  0.34)) - r * 0.88;
    float f2 = dot(q.xz, vec2( 0.58, -0.81)) - r * 0.95;
    float f3 = dot(q.xz, vec2(-0.62, -0.78)) - r * 0.86;
    float f4 = dot(q.xz, vec2(-0.95,  0.31)) - r * 0.90;

    // Subtle angular rock notch along the shaft
    float notch = 0.018 * sin(q.y * 5.2 + yaw * 3.0) * (1.0 - t);

    float dSide = smax(f0, f1, 0.014);
    dSide = smax(dSide, f2, 0.014);
    dSide = smax(dSide, f3, 0.014);
    dSide = smax(dSide, f4, 0.014);
    dSide += notch;

    float dCapTop = q.y - h;
    float dCapBot = -q.y - 0.28;
    return smax(dSide, max(dCapTop, dCapBot), 0.012);
}

// Angular faceted stone chunk
float sdRockChunk(vec3 p, vec3 pos, float rad, float yaw) {
    vec3 q = p - pos;
    q.xz = rot2(yaw) * q.xz;
    q.xy = rot2(0.32) * q.xy;
    float d = dot(abs(q), normalize(vec3(0.75, 1.0, 0.65))) - rad;
    d = smax(d, abs(q.x) - rad * 0.88, 0.015);
    d = smax(d, abs(q.z) - rad * 0.82, 0.015);
    d = smax(d, q.y - rad * 0.68, 0.015);
    d = smax(d, -q.y - rad * 0.55, 0.015);
    return d;
}

// ----------------------------------------------------------------------------
// Complete 3D Scene SDF -> vec2(dist, matID)
// ----------------------------------------------------------------------------

vec2 opU(vec2 a, vec2 b) {
    return (a.x < b.x) ? a : b;
}

vec2 mapScene(vec3 p, SceneParams sp) {
    float oe = sp.openErupt;
    float tL = sp.tLoop;

    // 1. Arena floor slabs & recessed molten lava chasm
    // Fast-path skip expensive fissure/noise evaluation when well above the floor
    float dFloor;
    float dLava;
    if (p.y > 0.35) {
        dFloor = p.y - 0.14;
        dLava = p.y + 0.36 * oe;
    } else {
        float fis = fissureSDF2D(p.xz, oe);
        float heave = 0.085 * oe * exp(-max(fis, 0.0) * 2.1) * step(-0.15, fis);
        float slabStep = 0.015 * floor(valueNoise2(p.xz * 2.8) * 3.0) * smoothstep(2.2, 0.2, abs(fis));
        float floorTopY = heave + slabStep;
        dFloor = smax(p.y - floorTopY, -fis, 0.025);

        float lavaWave = 0.014 * sin(p.x * 5.0 + tL) * cos(p.z * 4.0 - tL);
        dLava = p.y - (-0.36 * oe + lavaWave);
    }

    vec2 res = opU(vec2(dFloor, MAT_FLOOR), vec2(dLava, MAT_LAVA));

    // 2. Erupting Faceted Terracotta Rock Spikes (coarse bounding-sphere guard)
    if (length(p - vec3(0.0, 1.0, -0.2)) < 3.0) {
        float dSpikes = 1e5;

        // Hero Left & Right massive V-spikes
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3(-0.62, -0.18, -0.45),  0.34,  0.08,  0.42, 2.38 * oe, 0.34));
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3( 0.64, -0.18, -0.48), -0.36,  0.07, -0.38, 2.46 * oe, 0.36));

        // Inner crater framing spikes
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3(-0.34, -0.22, -0.82),  0.14, -0.06,  1.10, 1.26 * oe, 0.20));
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3( 0.32, -0.22, -0.85), -0.15, -0.05, -0.95, 1.32 * oe, 0.21));

        // Mid-foreground flanking spikes
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3(-1.02, -0.12,  0.36),  0.40,  0.18,  0.75, 1.15 * oe, 0.21));
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3( 0.94, -0.12,  0.44), -0.34,  0.16, -0.65, 0.94 * oe, 0.18));

        // Outer small bristling spikes
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3(-1.26, -0.10, -0.26),  0.46,  0.05,  1.65, 0.70 * oe, 0.14));
        dSpikes = min(dSpikes, sdFacetedSpike(p, vec3( 1.24, -0.10, -0.24), -0.44,  0.04, -1.55, 0.72 * oe, 0.14));

        res = opU(res, vec2(dSpikes, MAT_SPIKE));
    }

    // 3. Scattered angular rock debris chunks (coarse AABB/cylinder guard)
    if (abs(p.y) < 1.6 && length(p.xz) < 2.8) {
        float dDebris = 1e5;
        dDebris = min(dDebris, sdRockChunk(p, vec3(-0.32, 0.08, 1.52), 0.14, 0.4));
        dDebris = min(dDebris, sdRockChunk(p, vec3(-1.38, 0.05, 0.85), 0.12, 1.2));
        dDebris = min(dDebris, sdRockChunk(p, vec3( 1.32, 0.06, 0.88), 0.13, 2.1));
        dDebris = min(dDebris, sdRockChunk(p, vec3( 0.88, 0.04, 1.92), 0.10, 0.9));
        // Floating rock shard caught in central updraft
        float floatY = 0.07 * sin(tL + 0.8);
        dDebris = min(dDebris, sdRockChunk(p, vec3(-0.22, 1.05 * oe + floatY, -0.52), 0.075, tL * 0.2 + 0.5));

        res = opU(res, vec2(dDebris, MAT_DEBRIS));
    }

    // 4. Chunky Flat-Shaded Ochre Dust Clouds (per-cluster bounding sphere guards)
    float dDust = 1e5;
    float bob1 = 0.05 * sin(tL);
    float bob2 = 0.05 * cos(tL + 1.2);

    // Bottom-left foreground billowing cloud
    if (length(p - vec3(-1.25, 0.28, 2.10)) < 1.35) {
        float c = length(p - vec3(-1.38, 0.30 + bob1, 2.02)) - 0.44 * oe;
        c = smin(c, length(p - vec3(-1.02, 0.16 + bob2, 2.18)) - 0.34 * oe, 0.16);
        c = smin(c, length(p - vec3(-1.72, 0.48 - bob1, 1.85)) - 0.40 * oe, 0.18);
        c = smin(c, length(p - vec3(-0.78, 0.08 + bob1, 2.42)) - 0.26 * oe, 0.14);
        dDust = min(dDust, c);
    }

    // Right-side curling dust cloud
    if (length(p - vec3(1.65, 0.60, 0.18)) < 1.35) {
        float c = length(p - vec3(1.42, 0.46 + bob2, 0.32)) - 0.28 * oe;
        c = smin(c, length(p - vec3(1.76, 0.62 + bob1, 0.12)) - 0.36 * oe, 0.16);
        c = smin(c, length(p - vec3(2.10, 0.82 - bob2, -0.08)) - 0.42 * oe, 0.18);
        c = smin(c, length(p - vec3(1.12, 0.34 + bob1, 0.46)) - 0.18 * oe, 0.12);
        dDust = min(dDust, c);
    }

    // Central rising stylized dust puff above magma core
    if (length(p - vec3(0.05, 1.18 * oe, -0.57)) < 0.72) {
        float rise = 0.09 * sin(tL - 0.5);
        float c = length(p - vec3(0.06, 1.22 * oe + rise, -0.58)) - 0.22 * oe;
        c = smin(c, length(p - vec3(-0.08, 1.14 * oe - rise * 0.6, -0.54)) - 0.16 * oe, 0.11);
        c = smin(c, length(p - vec3(0.18, 1.12 * oe + rise * 0.5, -0.60)) - 0.15 * oe, 0.11);
        dDust = min(dDust, c);
    }

    res = opU(res, vec2(dDust, MAT_DUST));
    return res;
}

// ----------------------------------------------------------------------------
// Raymarch & Unit-Weight Normal / Crease Detection
// ----------------------------------------------------------------------------

vec2 raymarch(vec3 ro, vec3 rd, SceneParams sp) {
    float t = 0.0;
    float matID = 0.0;
    for (int i = 0; i < 64; i++) {
        vec3 p = ro + rd * t;
        if (p.y > 3.2 && rd.y > 0.0) break;
        vec2 h = mapScene(p, sp);
        if (h.x < 0.003) {
            matID = h.y;
            break;
        }
        t += h.x * 0.92;
        if (t > 16.0) break;
    }
    return vec2(t, matID);
}

// Exact unit-weight tetrahedron normal
vec3 calcNormal(vec3 p, SceneParams sp) {
    const float h = 0.0028;
    const vec2 k = vec2(1.0, -1.0);
    vec3 n = k.xyy * mapScene(p + k.xyy * h, sp).x +
             k.yyx * mapScene(p + k.yyx * h, sp).x +
             k.yxy * mapScene(p + k.yxy * h, sp).x +
             k.xxx * mapScene(p + k.xxx * h, sp).x;
    float len = length(n);
    return (len > 1e-6) ? (n / len) : vec3(0.0, 1.0, 0.0);
}

// Soft stylized shadow (quantized in shading for crisp graphic look)
float calcShadow(vec3 ro, vec3 rd, float mint, float maxt, SceneParams sp) {
    float res = 1.0;
    float t = mint;
    for (int i = 0; i < 16; i++) {
        float h = mapScene(ro + rd * t, sp).x;
        res = min(res, 10.0 * h / t);
        t += clamp(h, 0.05, 0.35);
        if (res < 0.02 || t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Stylized crease / ridge detector from SDF second derivative
float calcCrease(vec3 p, vec3 n, SceneParams sp) {
    float e = 0.018;
    float d0 = mapScene(p, sp).x;
    vec3 t1 = normalize(abs(n.y) < 0.9 ? cross(n, vec3(0.0, 1.0, 0.0)) : cross(n, vec3(1.0, 0.0, 0.0)));
    vec3 t2 = cross(n, t1);
    float lap = abs(mapScene(p + t1 * e, sp).x + mapScene(p - t1 * e, sp).x - 2.0 * d0)
              + abs(mapScene(p + t2 * e, sp).x + mapScene(p - t2 * e, sp).x - 2.0 * d0);
    return smoothstep(0.0045, 0.016, lap);
}

// ----------------------------------------------------------------------------
// Stylized Material Shaders
// ----------------------------------------------------------------------------

// Stepped molten lava texture
vec3 shadeLava(vec3 p, SceneParams sp) {
    vec2 uv = p.xz * 1.85;
    // Periodic gentle drift over 3s loop
    vec2 drift = vec2(0.12 * sin(sp.tLoop), 0.14 * cos(sp.tLoop));
    vec2 warp = vec2(fbm2(uv * 1.4 + drift), fbm2(uv * 1.4 - drift + 4.3));
    vec2 vor = voronoiCrack(uv * 1.55 + warp * 0.55);

    // Distance to crater core intensifies heat
    float coreDist = length(p.xz - vec2(0.0, -0.52));
    float coreBoost = exp(-coreDist * 1.15);

    // Hot veins along Voronoi cell edges + pulsing heat pools
    float vein = 1.0 - smoothstep(0.02, 0.14, vor.y);
    float heat = clamp(0.42 + 0.34 * vein + 0.32 * coreBoost + 0.14 * sp.magmaPulse - 0.22 * vor.x, 0.0, 1.0);

    // Quantized stepped magma bands (crimson -> burnt orange -> yellow -> hot core)
    vec3 col = COL_LAVA_RED;
    col = mix(col, COL_LAVA_ORANGE, smoothstep(0.24, 0.29, heat));
    col = mix(col, COL_LAVA_YELLOW, smoothstep(0.50, 0.56, heat));
    col = mix(col, COL_LAVA_CORE,   smoothstep(0.76, 0.83, heat));

    // Dark ink-red crust island lines
    float crustLine = smoothstep(0.04, 0.01, abs(vor.y - 0.18)) * (1.0 - coreBoost);
    col = mix(col, COL_LAVA_RED * 0.65, crustLine * 0.65);

    // Mute magma emission in neutral grayscale mode
    if (sp.emitScale < 0.5) {
        float g = mix(0.22, 0.46, heat);
        col = vec3(g);
    }

    return col;
}

// Dark ink-grouted charcoal tiled arena floor + fractured cliff walls
vec3 shadeFloor(vec3 p, vec3 n, vec3 rd, vec3 lightDir, float sh, SceneParams sp) {
    float fis = fissureSDF2D(p.xz, sp.openErupt);
    float isCliff = 1.0 - smoothstep(0.45, 0.72, n.y);

    // Subtle tile grid & circular arena boundary
    vec2 gridUV = p.xz * 0.85;
    vec2 gFrac = abs(fract(gridUV - 0.5) - 0.5) / max(fwidth(gridUV), vec2(0.004));
    float gridLine = 1.0 - smoothstep(0.0, 2.2, min(gFrac.x, gFrac.y));

    float tileId = hash21(floor(gridUV));
    vec3 baseFloor = mix(COL_FLOOR, COL_FLOOR_HI, 0.28 + 0.45 * tileId);

    // Circular arena rim stripe in the far background (matching reference)
    float arenaR = length(p.xz - vec2(0.0, -0.35));
    float rimRing = smoothstep(3.85, 3.92, arenaR) * (1.0 - smoothstep(4.28, 4.35, arenaR));
    float rimInk = smoothstep(0.05, 0.01, abs(arenaR - 3.88)) + smoothstep(0.05, 0.01, abs(arenaR - 4.32));
    baseFloor = mix(baseFloor, vec3(0.54, 0.15, 0.11), rimRing * 0.85);

    // Top surface cel lighting
    float ndotl = dot(n, lightDir);
    float lit = cel3(ndotl * (0.45 + 0.55 * sh), 0.15, 0.55);
    vec3 topCol = mix(baseFloor * 0.72, baseFloor * 1.38, lit);

    // Crisp black-ink tile grout lines
    topCol = mix(topCol, COL_INK, clamp(gridLine * 0.85 + rimInk * 0.9, 0.0, 1.0));

    // Fractured vertical cliff wall shading (warm terracotta-rust lit from below by lava)
    float magmaUp = clamp(0.65 - p.y * 1.4, 0.0, 1.0);
    float cliffCel = cel3(dot(n, normalize(vec3(-p.x, 0.2, 0.4))) * 0.5 + 0.5, 0.35, 0.72);
    vec3 cliffCol = mix(COL_CLIFF_DARK, COL_CLIFF_MID, cliffCel);
    // Vertical fracture ink striations on cliff face
    float striation = smoothstep(0.06, 0.015, abs(fract(p.x * 3.8 + p.z * 3.8 + fbm2(p.xz * 4.0) * 0.4) - 0.5));
    cliffCol = mix(cliffCol, COL_INK, striation * 0.55);
    // Intense upward amber magma glow on cliff walls
    cliffCol += mix(COL_LAVA_ORANGE, COL_LAVA_YELLOW, magmaUp) * (0.42 + 0.25 * sp.magmaPulse) * magmaUp * sp.emitScale;

    vec3 col = mix(topCol, cliffCol, isCliff);

    // Glowing magma rim along fissure lip + jagged surface branch cracks
    float lipGlow = exp(-max(fis, 0.0) * 5.2) * (0.75 + 0.25 * sp.magmaPulse);
    vec2 vor = voronoiCrack(p.xz * 2.1 + vec2(0.4, -0.7));
    float nearFissure = exp(-max(fis, 0.0) * 1.65);
    float crackMask = (1.0 - smoothstep(0.012, 0.055, vor.y)) * smoothstep(0.22, 0.65, nearFissure);

    vec3 crackCol = mix(COL_LAVA_ORANGE, COL_LAVA_YELLOW, smoothstep(0.04, 0.012, vor.y));
    col += COL_LAVA_ORANGE * lipGlow * 0.48 * (1.0 - isCliff) * sp.emitScale;
    col = mix(col, mix(COL_INK, crackCol, sp.emitScale), crackMask * 0.92);

    // Warm orange bounce light across the slabs radiating from the central crater
    float craterGlow = exp(-length(p.xz - vec2(0.0, -0.45)) * 0.52);
    col += vec3(0.42, 0.14, 0.04) * craterGlow * (0.35 + 0.15 * sp.magmaPulse) * sp.emitScale;

    // Bold comic ink lip along the sharp cliff edge
    float lipInk = smoothstep(0.065, 0.012, abs(fis)) * (1.0 - isCliff * 0.4);
    col = mix(col, COL_INK, lipInk * 0.72 * (1.0 - crackMask));

    // Subtle halftone comic stipple in deep slab shadows
    vec2 stp = floor(gl_FragCoord.xy * 0.5);
    float stipple = step(0.65, hash21(stp)) * (1.0 - sh) * (1.0 - isCliff) * 0.08;
    col += vec3(0.28, 0.12, 0.05) * stipple;

    return col;
}

// Faceted terracotta-brown rock spikes with glowing basal magma cracks & ink contours
vec3 shadeSpike(vec3 p, vec3 n, vec3 rd, vec3 lightDir, float sh, float crease, SceneParams sp) {
    float ndotl = dot(n, lightDir);
    float band = cel3(ndotl * (0.35 + 0.65 * sh), 0.16, 0.58);

    // 3-band terracotta palette
    vec3 col = mix(COL_ROCK_SHADOW, COL_ROCK_MID, smoothstep(0.0, 0.5, band));
    col = mix(col, COL_ROCK_HI, smoothstep(0.5, 1.0, band));

    // Subtle dark volcanic rock tint near sharp tips
    float tipDark = smoothstep(1.2, 2.3, p.y);
    col = mix(col, col * vec3(0.88, 0.85, 0.88), tipDark * 0.35);

    // Strong upward amber magma bounce lighting on lower spike faces
    float hFactor = clamp(1.0 - (p.y + 0.15) / (1.35 * sp.openErupt + 0.1), 0.0, 1.0);
    float downFacing = clamp(0.55 - 0.55 * n.y, 0.0, 1.0);
    vec3 magmaBounce = mix(COL_LAVA_ORANGE, COL_LAVA_YELLOW, hFactor * 0.6);
    col += magmaBounce * hFactor * (0.38 + 0.32 * downFacing) * (0.8 + 0.2 * sp.magmaPulse) * sp.emitScale;

    // Glowing magma fracture veins climbing up from the spike base
    vec2 vor = voronoiCrack(vec2(p.x * 2.4 + p.z * 1.9, p.y * 2.1));
    float veinReach = clamp(1.0 - (p.y + 0.05) / (1.15 * sp.openErupt + 0.15), 0.0, 1.0);
    float vein = (1.0 - smoothstep(0.015, 0.065, vor.y)) * smoothstep(0.18, 0.58, veinReach);
    vec3 veinCol = mix(COL_LAVA_ORANGE, COL_LAVA_CORE, smoothstep(0.05, 0.015, vor.y) * (0.7 + 0.3 * sp.magmaPulse));
    col = mix(col, mix(COL_INK, veinCol, sp.emitScale), vein * 0.95);

    // Upper dry dark comic fracture lines
    float dryCrack = (1.0 - smoothstep(0.012, 0.032, vor.y)) * smoothstep(0.35, 0.05, veinReach);
    col = mix(col, COL_INK, dryCrack * 0.65);

    // Bold black-ink Fresnel silhouette + faceted ridge crease contours
    float ndotv = max(dot(n, -rd), 0.0);
    float fresnelInk = 1.0 - smoothstep(0.14, 0.25, ndotv);
    float inkMask = clamp(max(fresnelInk, crease * 0.85), 0.0, 1.0);
    col = mix(col, COL_INK, inkMask * (1.0 - vein * 0.7));

    return col;
}

// Chunky flat-shaded ochre dust clouds
vec3 shadeDust(vec3 p, vec3 n, vec3 rd, vec3 lightDir, SceneParams sp) {
    float ndotl = dot(n, lightDir);
    float band = cel3(ndotl, 0.05, 0.48);

    vec3 col = mix(COL_DUST_SHADOW, COL_DUST_MID, smoothstep(0.0, 0.5, band));
    col = mix(col, COL_DUST_HI, smoothstep(0.5, 1.0, band));

    // Warm under-glow from the magma fissure
    float under = clamp(0.5 - 0.5 * n.y, 0.0, 1.0) * exp(-length(p.xz) * 0.45);
    col += COL_LAVA_ORANGE * under * (0.28 + 0.12 * sp.magmaPulse) * sp.emitScale;

    // Soft stylized burnt-umber comic contour on cloud rims
    float ndotv = max(dot(n, -rd), 0.0);
    float rimInk = 1.0 - smoothstep(0.12, 0.24, ndotv);
    col = mix(col, vec3(0.24, 0.10, 0.06), rimInk * 0.78);

    return col;
}

// ----------------------------------------------------------------------------
// Atmospheric Magma Plume & Rising Stylized Embers
// ----------------------------------------------------------------------------

vec3 addAtmosphereAndEmbers(vec3 col, vec3 ro, vec3 rd, float hitT, SceneParams sp) {
    // 1. Volumetric amber magma glow rising from the central crater
    vec3 corePos = vec3(0.0, 0.22 * sp.openErupt, -0.52);
    float tProj = clamp(dot(corePos - ro, rd), 0.0, hitT);
    vec3 closest = ro + rd * tProj;
    float dCore = length((closest - corePos) * vec3(1.0, 0.62, 1.0));
    float glow = exp(-dCore * 1.45) * sp.openErupt * (0.78 + 0.22 * sp.magmaPulse);
    col += mix(COL_LAVA_ORANGE, COL_LAVA_YELLOW, exp(-dCore * 2.4)) * glow * 0.42;

    // 2. Stylized rising ember flecks in the central updraft (seamless 3s loop)
    for (int i = 0; i < 10; i++) {
        float fi = float(i);
        float seed = hash21(vec2(fi * 17.3, 4.1));
        float life = fract(loopPhase() + seed);
        float angle = fi * 2.39996 + life * 2.4;
        float rad = (0.10 + 0.36 * life) * sp.openErupt;
        vec3 ep = vec3(
            cos(angle) * rad,
            0.12 + life * 2.25 * sp.openErupt,
            -0.52 + sin(angle) * rad * 0.7
        );
        float te = dot(ep - ro, rd);
        if (te > 0.1 && te < hitT) {
            float d = length((ro + rd * te) - ep);
            float sz = mix(0.036, 0.012, life);
            float ember = 1.0 - smoothstep(sz * 0.45, sz, d);
            float fade = smoothstep(0.0, 0.12, life) * (1.0 - smoothstep(0.75, 1.0, life));
            vec3 eCol = mix(COL_LAVA_YELLOW, COL_LAVA_ORANGE, life);
            col = mix(col, eCol, ember * fade * 0.92);
        }
    }

    return col;
}

// ----------------------------------------------------------------------------
// Main
// ----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);
    SceneParams sp = makeParams();

    // Camera setup (3 modes)
    vec3 ro, ta;
    float fl = 1.58;
    if (uCamMode == 1) {
        ro = vec3(-1.35, 1.55, 2.75);
        ta = vec3(0.05, 0.52, -0.15);
        fl = 1.48;
    } else if (uCamMode == 2) {
        float a = 0.55 * sin(sp.tLoop);
        ro = vec3(2.85 * sin(a), 3.15, 3.65 * cos(a));
        ta = vec3(0.0, 0.32, -0.15);
        fl = 1.55;
    } else {
        // Hero 3/4 view matching reference composition
        ro = vec3(0.0, 2.52, 3.62);
        ta = vec3(0.0, 0.42, -0.22);
        fl = 1.58;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Key light direction by uLightMode
    vec3 lightDir;
    if (uLightMode == 1) {
        lightDir = normalize(vec3(-0.65, 0.72, -0.45));
    } else if (uLightMode == 2) {
        lightDir = normalize(vec3(0.25, 0.42, -0.65));
    } else {
        lightDir = normalize(vec3(0.58, 0.78, 0.36));
    }

    // Background stylized dark arena backdrop (never pure black)
    vec3 bgCol = mix(vec3(0.055, 0.052, 0.068), vec3(0.11, 0.075, 0.070), smoothstep(-0.1, 0.55, uv.y));

    vec2 hit = raymarch(ro, rd, sp);
    float t = hit.x;
    float matID = hit.y;

    vec3 col = bgCol;
    if (matID > 0.5) {
        vec3 p = ro + rd * t;
        vec3 n = calcNormal(p, sp);

        if (matID < 1.5) {
            float sh = calcShadow(p + n * 0.02, lightDir, 0.04, 5.5, sp);
            col = shadeFloor(p, n, rd, lightDir, sh, sp);
        } else if (matID < 2.5) {
            col = shadeLava(p, sp);
        } else if (matID < 3.5) {
            float sh = calcShadow(p + n * 0.02, lightDir, 0.04, 4.5, sp);
            float crease = calcCrease(p, n, sp);
            col = shadeSpike(p, n, rd, lightDir, sh, crease, sp);
        } else if (matID < 4.5) {
            float sh = calcShadow(p + n * 0.02, lightDir, 0.04, 3.5, sp);
            float crease = calcCrease(p, n, sp);
            col = shadeSpike(p, n, rd, lightDir, sh, crease, sp) * 0.82;
        } else {
            col = shadeDust(p, n, rd, lightDir, sp);
        }

        // Subtle warm distance haze blending into arena background
        float fog = 1.0 - exp(-max(t - 4.2, 0.0) * 0.16);
        col = mix(col, bgCol, clamp(fog, 0.0, 0.75));
    }

    // Additive central magma glow & rising stylized embers (muted in grayscale mode)
    if (sp.emitScale > 0.5) {
        col = addAtmosphereAndEmbers(col, ro, rd, (matID > 0.5) ? t : 12.0, sp);
    }

    // Subtle graphic vignette
    float vig = 1.0 - 0.16 * dot(uv, uv);
    col *= clamp(vig, 0.76, 1.0);

    // Soft highlight shoulder to prevent clipping (<1% clip) while preserving cel punch
    float peak = max(col.r, max(col.g, col.b));
    if (peak > 0.85) {
        float compressed = 0.85 + 0.135 * tanh((peak - 0.85) * 2.2);
        col *= compressed / peak;
    }

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = max(vec3(lum), vec3(0.022));
    } else {
        // Lift absolute floor slightly above zero (<2% pure black)
        col = max(col, vec3(0.022, 0.018, 0.024));
    }

    col = clamp(col, 0.0, 0.992);
    if (any(isnan(col)) || any(isinf(col))) {
        col = (uLightMode == 1) ? vec3(0.09) : COL_FLOOR;
    }

    fragColor = vec4(col, 1.0);
}
