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
// Physarum polycephalum — 3D Anastomosing Slime Mold Vein Network on Damp Bark
// ============================================================================

const float PI = 3.14159265359;

// --- Hashing & Noise ---
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float noise2(vec2 p) {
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
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm2Fine(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 6; i++) {
        v += a * noise2(p);
        p = rot * p * 2.05 + vec2(13.7, 29.3);
        a *= 0.5;
    }
    return v;
}

// --- Smooth Boolean Primitives ---
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Distance to 2D line segment + parameter t in [0, 1]
vec2 sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return vec2(length(pa - ba * h), h);
}

// Approximate distance to 2D quadratic Bezier (3-segment smooth polyline)
vec2 sdQuadCurve(vec2 p, vec2 a, vec2 b, vec2 c) {
    vec2 p1 = mix(mix(a, b, 0.333), mix(b, c, 0.333), 0.333);
    vec2 p2 = mix(mix(a, b, 0.667), mix(b, c, 0.667), 0.667);
    vec2 s0 = sdSegment2D(p, a, p1);
    vec2 s1 = sdSegment2D(p, p1, p2);
    vec2 s2 = sdSegment2D(p, p2, c);
    vec2 best = vec2(s0.x, s0.y * 0.333);
    if (s1.x < best.x) best = vec2(s1.x, 0.333 + s1.y * 0.333);
    if (s2.x < best.x) best = vec2(s2.x, 0.667 + s2.y * 0.333);
    return best;
}

// Voronoi edge distance (F2 - F1) for authentic anastomosing vein loops
// Returns vec2(edgeDist, cellHash)
vec2 voronoiEdge(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);

    vec2 mg, mr;
    float md = 8.0;
    float id = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            o = 0.14 + 0.72 * o;
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                id = hash21(n + g);
            }
        }
    }

    md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            o = 0.14 + 0.72 * o;
            vec2 r = g + o - f;
            if (dot(mr - r, mr - r) > 1e-5) {
                md = min(md, dot(0.5 * (mr + r), normalize(r - mr)));
            }
        }
    }
    return vec2(md, id);
}

// ============================================================================
// Bark Specimen Geometry
// ============================================================================

// Planform SDF of the natural broken rotting bark slab
float barkPlanSDF(vec2 xz) {
    vec2 q = xz;
    // Slight natural curve along x
    q.y -= 0.04 * sin(q.x * 1.8 + 0.4);
    float edgeNoise = (fbm2(xz * 2.6 + vec2(3.1, 7.4)) - 0.5) * 0.11;
    float chipNoise = (noise2(xz * 8.5 + vec2(1.2, 5.9)) - 0.5) * 0.025;
    vec2 b = vec2(1.02, 0.64);
    vec2 d = abs(q) - b;
    float box = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - 0.08;
    return box + edgeNoise + chipNoise;
}

// Smooth arched base height of the bark slab
float barkArchY(vec2 xz) {
    float archZ = cos(clamp(xz.y * 1.62, -1.48, 1.48));
    float archX = 0.86 + 0.14 * cos(clamp(xz.x * 1.15, -1.48, 1.48));
    float undul = 0.024 * sin(xz.x * 2.4 + 0.5) * cos(xz.y * 2.9 - 0.3);
    return 0.075 + 0.275 * archZ * archX + undul;
}

// Longitudinal bark fissures and flaky plate micro-relief
float barkRelief(vec2 xz) {
    vec2 warp = vec2(
        fbm2(xz * 2.1 + vec2(4.2, 1.7)) - 0.5,
        fbm2(xz * 2.5 + vec2(8.1, 6.3)) - 0.5
    );
    vec2 p = xz + warp * vec2(0.08, 0.09);

    // Primary longitudinal ridges and deep fissures
    float ridge1 = abs(sin(p.y * 14.5 + fbm2(vec2(p.x * 2.4, p.y * 5.0)) * 3.4));
    float fissure1 = smoothstep(0.0, 0.36, ridge1);

    // Secondary finer bark plates
    float ridge2 = abs(sin(p.y * 31.0 + fbm2(vec2(p.x * 5.2, p.y * 9.5)) * 2.8));
    float fissure2 = smoothstep(0.0, 0.45, ridge2);

    // Transverse bark plate cracks
    float crack = fbm2(vec2(p.x * 6.5, p.y * 3.5));
    float plates = smoothstep(0.25, 0.78, crack);

    float h = -0.028 * (1.0 - fissure1)
              - 0.011 * (1.0 - fissure2)
              + 0.012 * (plates - 0.5);
    return h;
}

float barkHeight(vec2 xz) {
    return barkArchY(xz) + barkRelief(xz);
}

float mapBark(vec3 p) {
    float h = barkHeight(p.xz);
    float dTop = (p.y - h) * 0.58;
    float dBot = -p.y;
    float plan = barkPlanSDF(p.xz);
    // Slight natural outward taper toward the grounded base
    float dSide = (plan - 0.035 * (1.0 - smoothstep(0.0, 0.22, p.y))) * 0.72;
    float d = smax(dTop, dSide, 0.042);
    d = smax(d, dBot, 0.012);
    return d;
}

// ============================================================================
// Physarum polycephalum — Hierarchical Veins, Anastomoses & Foraging Fan
// ============================================================================

struct SlimeField {
    float sdf;          // 3D signed distance to plasmodium
    float thickness;    // local vein/fan thickness (for SSS)
    float flowPhase;    // distance along transport network (for peristaltic wave)
    float fanMask;      // 1 at thin advancing foraging fan, 0 on mature trunk veins
    float prox2D;       // 2D distance to nearest slime (for wet bark halo)
};

// Evaluates the colony envelope (negative inside colonized area, 0 at advancing fan margin)
// Also returns angular lobe info for ruffled foraging front
vec2 colonyEnvelope(vec2 xz, float openAmt, out float radFromOrigin) {
    vec2 origin = vec2(-0.62, 0.06);
    vec2 rel = xz - origin;
    radFromOrigin = length(rel);
    float ang = atan(rel.y, rel.x);

    // Directional growth bias: spreads predominantly across +x and slightly +/-z
    float dirBias = 0.55 + 0.45 * cos(ang * 0.85 - 0.08);
    // 3-4 major advancing foraging fan lobes
    float macroLobes = 0.14 * sin(ang * 3.0 + 0.65)
                     + 0.08 * cos(ang * 5.0 - 0.9)
                     + 0.05 * sin(ang * 2.0 - 0.4);

    // Fine scalloped/ruffled protoplasmic margin (smooth Lipschitz slope)
    float warpN = fbm2(xz * 5.0 + vec2(2.3, 9.1)) - 0.5;
    float ruffles = 0.026 * sin(ang * 18.0 + warpN * 4.2)
                  + 0.011 * cos(ang * 32.0 - warpN * 3.0);

    // Expansion controlled by uOpen (0..1)
    float baseReach = mix(0.62, 1.38, openAmt);
    float reach = baseReach * dirBias + macroLobes * (0.65 + 0.45 * openAmt) + ruffles + warpN * 0.09;

    // Keep colony gracefully on top of the bark slab (inset from bark edge)
    float barkEdge = barkPlanSDF(xz) + 0.11;
    float dColony = smax(radFromOrigin - reach, barkEdge, 0.09);

    return vec2(dColony, ruffles);
}

SlimeField evalSlime(vec3 p) {
    SlimeField sf;
    vec2 xz = p.xz;
    float openAmt = clamp(uOpen, 0.0, 1.0);
    float hBark = barkHeight(xz);
    float dy = p.y - hBark;

    float radOrg = 0.0;
    vec2 env = colonyEnvelope(xz, openAmt, radOrg);
    float dCol = env.x;
    float ruffles = env.y;

    // Gentle peristaltic shuttle streaming wave traveling along the network
    float waveMain = sin(radOrg * 15.0 - uTime * 2.6) * 0.5 + 0.5;
    float waveCounter = sin(radOrg * 9.0 + uTime * 1.7 + 1.2) * 0.5 + 0.5;
    float pulse = mix(waveMain, waveCounter, 0.28);

    // Organic domain warp for veins so they weave naturally over bark ridges
    vec2 vWarp = vec2(
        fbm2(xz * 3.6 + vec2(1.4, 5.2)) - 0.5,
        fbm2(xz * 3.6 + vec2(7.8, 2.1)) - 0.5
    ) * 0.085;
    vec2 wp = xz + vWarp;

    // --- Layer A: Primary & Secondary Hierarchical Trunk Conduits ---
    // Growth reach scales endpoints softly with uOpen
    float g = mix(0.55, 1.0, openAmt);
    vec2 org = vec2(-0.62, 0.06);

    float dTrunk = 1e5;
    float trunkR = 0.022;
    float trunkFlow = radOrg;

    // Trunk 1: Main central-upper sweeping conduit
    {
        vec2 c = sdQuadCurve(wp, org, vec2(-0.18, 0.18), mix(org, vec2(0.52, 0.16), g));
        float r = mix(0.030, 0.011, c.y) * (0.93 + 0.14 * pulse);
        float d = c.x - r;
        if (d < dTrunk) { dTrunk = d; trunkR = r; trunkFlow = c.y * 1.2; }
    }
    // Trunk 2: Lower-central primary conduit
    {
        vec2 c = sdQuadCurve(wp, org, vec2(-0.12, -0.14), mix(org, vec2(0.46, -0.22), g));
        float r = mix(0.028, 0.010, c.y) * (0.93 + 0.14 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.018);
        if (d < dTrunk + 0.01) { trunkR = max(trunkR, r); }
    }
    // Trunk 3: Upper-left fanning branch
    {
        vec2 c = sdQuadCurve(wp, vec2(-0.34, 0.14), vec2(-0.08, 0.34), mix(vec2(-0.34, 0.14), vec2(0.28, 0.42), g));
        float r = mix(0.020, 0.0085, c.y) * (0.94 + 0.12 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.016);
    }
    // Trunk 4: Mid-right fork (hero macro junction!)
    {
        vec2 c = sdQuadCurve(wp, vec2(-0.02, 0.14), vec2(0.24, 0.04), mix(vec2(-0.02, 0.14), vec2(0.68, -0.02), g));
        float r = mix(0.021, 0.008, c.y) * (0.94 + 0.12 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.016);
    }
    // Trunk 5: Lower fork toward front-right
    {
        vec2 c = sdQuadCurve(wp, vec2(-0.14, -0.12), vec2(0.14, -0.30), mix(vec2(-0.14, -0.12), vec2(0.54, -0.34), g));
        float r = mix(0.018, 0.0075, c.y) * (0.94 + 0.12 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.015);
    }
    // Trunk 6: Anastomosing cross-bridge linking upper and lower trunks
    {
        vec2 c = sdQuadCurve(wp, vec2(0.06, 0.14), vec2(0.12, -0.04), vec2(0.04, -0.18));
        float r = 0.0135 * (0.94 + 0.12 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.014);
    }
    // Trunk 7: Rear-left feeder branch
    {
        vec2 c = sdQuadCurve(wp, org, vec2(-0.74, -0.12), mix(org, vec2(-0.82, -0.28), g));
        float r = mix(0.019, 0.008, c.y) * (0.94 + 0.12 * pulse);
        float d = c.x - r;
        dTrunk = smin(dTrunk, d, 0.015);
    }
    // Colony origin plasmodial hub (thick coalesced node)
    {
        float dHub = length(wp - org) - 0.055;
        dTrunk = smin(dTrunk, dHub, 0.025);
    }

    // Clip trunks softly to colony envelope
    dTrunk = smax(dTrunk, dCol + 0.01, 0.03);

    // --- Layer B: Two-Scale Anastomosing Voronoi Reticular Vein Mesh ---
    // Radial flow distortion stretches loops gently along growth direction
    vec2 radialDir = normalize(xz - org + vec2(1e-4));
    vec2 flowWarp = wp + radialDir * (0.04 * sin(radOrg * 8.0)) + vWarp * 0.6;

    // Medium anastomosing loops (cell size ~ 0.18)
    vec2 vMed = voronoiEdge(flowWarp * 5.6 + vec2(2.1, 4.7));
    float medWidth = mix(0.0125, 0.0072, clamp(radOrg * 0.72, 0.0, 1.0)) * (0.93 + 0.14 * pulse);
    float dMed = vMed.x / 5.6 - medWidth;
    // Fade out medium mesh slightly outside colony
    dMed = smax(dMed, dCol + 0.015, 0.025);

    // Fine capillary anastomosing web (cell size ~ 0.085), strongest toward the foraging zone
    vec2 vFine = voronoiEdge(flowWarp * 11.8 + vec2(8.3, 1.9));
    float fineZone = smoothstep(0.18, 0.65, radOrg) * smoothstep(0.02, -0.18, dCol);
    float fineWidth = mix(0.0042, 0.0068, fineZone) * (0.95 + 0.10 * pulse);
    float dFine = vFine.x / 11.8 - fineWidth;
    dFine = smax(dFine, dCol + 0.008, 0.02);

    // Combine hierarchical trunks + medium & fine anastomoses with smooth biological junctions
    float dVein2D = smin(dTrunk, dMed, 0.014);
    dVein2D = smin(dVein2D, dFine, 0.008);

    // Estimate local tube radius based on which layer dominates
    float rTube = 0.0095;
    rTube = mix(rTube, 0.014, smoothstep(0.018, -0.004, dMed));
    rTube = mix(rTube, trunkR, smoothstep(0.022, -0.005, dTrunk));
    rTube *= (0.93 + 0.14 * pulse);

    // Convert 2D vein network to true 3D glossy rounded tubes hugging the curved bark
    // Tube center sits slightly nestled on the bark so it clings organically
    float tubeD2 = max(dVein2D + rTube, 0.0);
    float dTube3D = length(vec2(tubeD2, (dy - rTube * 0.42) * 1.12)) - rTube;

    // --- Layer C: Ruffled Fan-Shaped Advancing Foraging Front ---
    // Continuous protoplasmic sheet right along the advancing leading edge (-0.15 < dCol < 0)
    float fanBand = smoothstep(-0.18, -0.035, dCol) * smoothstep(0.015, -0.012, dCol);
    // Fine radiating micro-veinlets embedded in the foraging fan
    float angOrg = atan(xz.y - org.y, xz.x - org.x);
    float microRibs = 0.5 + 0.5 * sin(angOrg * 54.0 + fbm2(xz * 12.0) * 4.5);
    float fanThick = (0.009 + 0.0045 * microRibs + 0.003 * smoothstep(-0.04, -0.008, dCol))
                   * smoothstep(-0.20, -0.05, dCol);

    // 3D ruffled fan sheet SDF (rounded plump leading lip)
    float dFanEdge = max(dCol, -(dCol + 0.16));
    float dFan3D = length(vec2(max(dFanEdge, 0.0), max(dy - fanThick, 0.0)))
                 + min(max(dFanEdge, dy - fanThick), 0.0) - 0.0045;
    // Prevent fan underneath bark
    dFan3D = max(dFan3D, -dy - 0.008);

    // Smoothly fuse the tubular vein network into the ruffled advancing foraging fan
    float dSlime = smin(dTube3D, dFan3D, 0.010);

    // Keep slime cleanly above bench
    dSlime = smax(dSlime, -p.y + 0.003, 0.008);

    sf.sdf = dSlime * 0.55;
    sf.thickness = clamp(max(rTube * 2.0, fanThick * 1.6) / 0.055, 0.0, 1.0);
    sf.flowPhase = trunkFlow;
    sf.fanMask = clamp(fanBand * (1.0 - smoothstep(0.005, -0.012, dTrunk)), 0.0, 1.0);
    sf.prox2D = min(max(dVein2D, 0.0), max(dCol, 0.0));
    return sf;
}

// ============================================================================
// Scene SDF
// ============================================================================

float mapHero(vec3 p) {
    // Fast conservative bounding box skip
    float dBox = sdBox(p - vec3(0.0, 0.26, 0.0), vec3(1.26, 0.34, 0.86));
    if (dBox > 0.08) return dBox;

    float dBark = mapBark(p);
    float dSlime = evalSlime(p).sdf;
    return smin(dBark, dSlime, 0.0045);
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normal (exact zero-bug contract)
vec3 calcNormal(vec3 p) {
    const float e = 0.0006;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Hero-only soft shadow (clean res = min(res, k*h/t), no ph)
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.002 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Short-range ambient occlusion
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.032 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.12, 1.0);
}

// ============================================================================
// Studio Sky, Softboxes, Negative-Fill Flags & Lighting
// ============================================================================

vec3 studioEnv(vec3 rd, int lightMode) {
    // Base studio cyclorama gradient
    float up = clamp(rd.y, 0.0, 1.0);
    vec3 baseCol = mix(vec3(0.11, 0.115, 0.125), vec3(0.24, 0.25, 0.27), pow(up, 0.65));

    // Overhead primary museum softbox
    vec3 sb1Dir = normalize(vec3(-0.35, 0.88, 0.32));
    float sb1 = smoothstep(0.76, 0.94, dot(rd, sb1Dir));

    // Side fill softbox
    vec3 sb2Dir = normalize(vec3(0.78, 0.42, 0.45));
    float sb2 = smoothstep(0.80, 0.96, dot(rd, sb2Dir));

    // Rim strip softbox (creates razor-crisp highlights along wet slime tubes)
    vec3 sb3Dir = normalize(vec3(0.18, 0.55, -0.82));
    float sb3 = smoothstep(0.84, 0.97, dot(rd, sb3Dir));

    // Negative-fill flags (dark matte studio panels for rich glossy contrast)
    float negFlagL = smoothstep(0.58, 0.82, dot(rd, normalize(vec3(-0.92, 0.12, -0.35))));
    float negFlagR = smoothstep(0.65, 0.88, dot(rd, normalize(vec3(0.92, 0.08, -0.32))));

    vec3 env = baseCol;
    if (lightMode == 0) {
        env += sb1 * vec3(1.65, 1.58, 1.48);
        env += sb2 * vec3(0.65, 0.74, 0.88);
        env += sb3 * vec3(1.25, 1.15, 0.98);
    } else if (lightMode == 1) {
        // Pure neutral grayscale studio
        env = vec3(mix(0.16, 0.32, pow(up, 0.65)));
        env += sb1 * vec3(1.45);
        env += sb2 * vec3(0.72);
        env += sb3 * vec3(0.95);
    } else if (lightMode == 2) {
        // Grazing raking studio
        vec3 sbGraze = normalize(vec3(-0.92, 0.26, 0.28));
        float sbG = smoothstep(0.82, 0.96, dot(rd, sbGraze));
        env = mix(vec3(0.08, 0.085, 0.095), vec3(0.18, 0.19, 0.21), pow(up, 0.7));
        env += sbG * vec3(2.15, 1.98, 1.75);
        env += sb2 * vec3(0.42, 0.48, 0.58);
    } else {
        // Backlit studio
        env = mix(vec3(0.09, 0.095, 0.105), vec3(0.20, 0.21, 0.23), pow(up, 0.7));
        env += sb3 * vec3(2.55, 2.32, 1.95);
        env += sb1 * vec3(0.55, 0.58, 0.64);
    }

    // Apply negative-fill flags
    env *= (1.0 - 0.68 * negFlagL) * (1.0 - 0.55 * negFlagR);
    return env;
}

// GGX Microfacet Specular
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float gv = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float gl = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / (gv + gl + 1e-5);
}

vec3 F_Schlick(float VoH, vec3 f0) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalBRDF(vec3 N, vec3 V, vec3 L, vec3 albedo, float rough, vec3 f0, float wrap) {
    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoL = max(dot(N, L), 0.0);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float diffWrap = clamp((dot(N, L) + wrap) / (1.0 + wrap), 0.0, 1.0);
    vec3 diff = (albedo / PI) * diffWrap;

    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float G = V_SmithGGX(NoV, NoL, a);
    vec3 F = F_Schlick(VoH, f0);
    vec3 spec = D * G * F * NoL;

    return diff * (1.0 - F) + spec;
}

// ACES Filmic Tone Mapping (Narkowicz)
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

float luma(vec3 c) {
    return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

// ============================================================================
// Main Shading
// ============================================================================

vec3 shade(vec3 p, vec3 ro, vec3 rd, float t) {
    vec3 V = -rd;
    float dHero = mapHero(p);
    bool isBench = (p.y <= dHero + 0.001);

    vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
    float ao = calcAO(p, N);

    // Configure 3-point studio lighting by uLightMode
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    float shadowSoft = 14.0;

    if (uLightMode == 0) {
        // Hero: warm museum key, cool fill, warm-gold rim
        keyDir  = normalize(vec3(-0.62, 0.84, 0.52));
        keyCol  = vec3(2.45, 2.36, 2.20);
        fillDir = normalize(vec3(0.80, 0.48, 0.36));
        fillCol = vec3(0.68, 0.76, 0.88);
        rimDir  = normalize(vec3(0.28, 0.58, -0.82));
        rimCol  = vec3(1.55, 1.44, 1.24);
    } else if (uLightMode == 1) {
        // Pure neutral grayscale studio
        keyDir  = normalize(vec3(-0.58, 0.85, 0.55));
        keyCol  = vec3(2.25);
        fillDir = normalize(vec3(0.78, 0.50, 0.38));
        fillCol = vec3(0.80);
        rimDir  = normalize(vec3(0.25, 0.60, -0.80));
        rimCol  = vec3(1.15);
    } else if (uLightMode == 2) {
        // Grazing raking light
        keyDir  = normalize(vec3(-0.92, 0.25, 0.30));
        keyCol  = vec3(3.10, 2.86, 2.52);
        fillDir = normalize(vec3(0.65, 0.70, 0.30));
        fillCol = vec3(0.45, 0.52, 0.62);
        rimDir  = normalize(vec3(0.45, 0.35, -0.82));
        rimCol  = vec3(0.95, 0.90, 0.82);
        shadowSoft = 18.0;
    } else {
        // Backlit translucency showcase
        keyDir  = normalize(vec3(0.14, 0.46, -0.88));
        keyCol  = vec3(3.20, 2.95, 2.55);
        fillDir = normalize(vec3(-0.48, 0.72, 0.65));
        fillCol = vec3(0.72, 0.78, 0.86);
        rimDir  = normalize(vec3(0.75, 0.52, -0.40));
        rimCol  = vec3(1.35, 1.22, 1.02);
        shadowSoft = 12.0;
    }

    // Soft shadow with exact contract bias p + N * 0.014
    float shKey = softShadow(p + N * 0.014, keyDir, 4.5, shadowSoft);

    vec3 col = vec3(0.0);

    if (isBench) {
        // Matte-satin dark slate studio bench
        float grain = fbm2(p.xz * 7.5) * 0.035 + noise2(p.xz * 32.0) * 0.012;
        vec3 benchCol = vec3(0.175, 0.180, 0.192) + grain - 0.02;
        // Soft studio spotlight pool around specimen
        float pool = exp(-dot(p.xz, p.xz) * 0.14);
        benchCol *= mix(0.62, 1.12, pool);
        if (uLightMode == 1) benchCol = vec3(luma(benchCol));

        float rough = 0.48 + 0.12 * noise2(p.xz * 9.0);
        vec3 f0 = vec3(0.035);

        col += evalBRDF(N, V, keyDir, benchCol, rough, f0, 0.0) * keyCol * shKey;
        col += evalBRDF(N, V, fillDir, benchCol, rough, f0, 0.0) * fillCol * (0.4 + 0.6 * ao);
        col += evalBRDF(N, V, rimDir, benchCol, rough, f0, 0.0) * rimCol * (0.3 + 0.7 * ao);

        // Ambient + soft studio reflection
        vec3 R = reflect(-V, N);
        vec3 env = studioEnv(R, uLightMode);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), f0);
        col += benchCol * studioEnv(N, uLightMode) * 0.28 * ao;
        col += env * F * (1.0 - rough) * 0.35 * ao;

        // Subtle warm golden bounce light on bench near specimen
        if (uLightMode != 1) {
            float bounce = exp(-dot(p.xz, p.xz) * 0.85) * (1.0 - shKey * 0.4);
            col += vec3(0.045, 0.032, 0.004) * bounce * ao;
        }
    } else {
        // Determine bark vs. Physarum slime mold blend
        float dBark = mapBark(p);
        SlimeField sf = evalSlime(p);
        float slimeMask = smoothstep(0.004, -0.003, sf.sdf - dBark);

        // --- Bark Material ---
        float relief = barkRelief(p.xz);
        float microGrain = fbm2Fine(vec2(p.x * 16.0, p.z * 42.0));
        float mossPatch = smoothstep(0.62, 0.84, fbm2(p.xz * 3.8 + vec2(5.1, 2.7)))
                        * smoothstep(-0.024, -0.004, relief);

        vec3 barkDark = vec3(0.038, 0.027, 0.021);
        vec3 barkMid  = vec3(0.115, 0.082, 0.058);
        vec3 barkRidg = vec3(0.165, 0.122, 0.088);
        vec3 barkCol = mix(barkDark, barkMid, smoothstep(-0.032, 0.004, relief));
        barkCol = mix(barkCol, barkRidg, smoothstep(0.002, 0.016, relief) * microGrain);
        barkCol = mix(barkCol, vec3(0.068, 0.085, 0.045), mossPatch * 0.38);

        // Wet mucilage halo on bark right beside the slime veins
        float wetHalo = exp(-sf.prox2D * 18.0);
        barkCol *= mix(1.0, 0.62, wetHalo);
        float barkRough = mix(0.56, 0.14, wetHalo);
        barkRough = mix(barkRough, 0.32, smoothstep(0.002, -0.022, relief));

        // --- Physarum polycephalum Material ---
        // Peristaltic shuttle streaming internal luminescence wave
        float streamWave = 0.5 + 0.5 * sin(sf.flowPhase * 14.0 - uTime * 2.8);
        float microMottle = fbm2(p.xz * 26.0 + vec2(uTime * 0.08, -uTime * 0.05));

        vec3 slimeDeep   = vec3(0.76, 0.44, 0.015);  // rich amber-gold in thick trunk cores
        vec3 slimeGold   = vec3(0.96, 0.72, 0.035);  // classic vibrant Physarum yellow-gold
        vec3 slimeLemon  = vec3(1.00, 0.86, 0.16);   // translucent luminous foraging fan edge

        vec3 slimeCol = mix(slimeGold, slimeDeep, sf.thickness * 0.52);
        slimeCol = mix(slimeCol, slimeLemon, sf.fanMask * 0.65);
        slimeCol *= (0.92 + 0.14 * streamWave + 0.06 * (microMottle - 0.5));

        // Combine bark & slime surface properties
        vec3 albedo = mix(barkCol, slimeCol, slimeMask);
        float rough = mix(barkRough, mix(0.11, 0.16, sf.fanMask), slimeMask);
        vec3 f0 = mix(vec3(0.032), vec3(0.044), slimeMask);
        float wrap = mix(0.06, 0.42, slimeMask);

        if (uLightMode == 1) {
            albedo = vec3(luma(albedo));
        }

        // Direct PBR lighting
        col += evalBRDF(N, V, keyDir, albedo, rough, f0, wrap) * keyCol * shKey;
        col += evalBRDF(N, V, fillDir, albedo, rough, f0, wrap) * fillCol * (0.45 + 0.55 * ao);
        col += evalBRDF(N, V, rimDir, albedo, rough, f0, wrap) * rimCol * (0.35 + 0.65 * ao);

        // Warm Yellow-Amber Subsurface Scattering (SSS) for Physarum
        if (slimeMask > 0.01) {
            vec3 sssTint = mix(vec3(1.00, 0.78, 0.14), vec3(0.98, 0.48, 0.02), sf.thickness * 0.7);
            if (uLightMode == 1) sssTint = vec3(luma(sssTint));

            float thinFactor = mix(1.0, 0.48, sf.thickness) + 0.45 * sf.fanMask;

            // Forward translucency from key and rim lights
            float backKey = pow(clamp(dot(V, -keyDir + N * 0.42), 0.0, 1.0), 2.8);
            float backRim = pow(clamp(dot(V, -rimDir + N * 0.45), 0.0, 1.0), 2.4);
            float sssStrength = (uLightMode == 3) ? 1.45 : 0.72;

            vec3 sss = sssTint * thinFactor * sssStrength * (
                backKey * keyCol * (0.35 + 0.65 * shKey) +
                backRim * rimCol * 0.85 +
                0.18 * (0.6 + 0.4 * streamWave) * (keyCol * 0.25 + fillCol * 0.35)
            );
            col += sss * slimeMask;

            // Mucilaginous clearcoat wet specular layer (sharp studio softbox reflection)
            float coatRough = 0.075;
            vec3 R = reflect(-V, N);
            vec3 envCoat = studioEnv(R, uLightMode);
            float NoV = max(dot(N, V), 0.001);
            float fresnel = 0.04 + 0.96 * pow(1.0 - NoV, 4.5);

            // Extra sharp clearcoat highlights from key & rim
            vec3 Hk = normalize(V + keyDir);
            vec3 Hr = normalize(V + rimDir);
            float specCoatK = D_GGX(max(dot(N, Hk), 0.0), coatRough * coatRough) * 0.04 * max(dot(N, keyDir), 0.0) * shKey;
            float specCoatR = D_GGX(max(dot(N, Hr), 0.0), coatRough * coatRough) * 0.035 * max(dot(N, rimDir), 0.0);

            col += (envCoat * fresnel * 0.95 + specCoatK * keyCol + specCoatR * rimCol) * slimeMask;
        }

        // Studio environment ambient & reflection for bark + base
        vec3 R = reflect(-V, N);
        vec3 envRefl = studioEnv(R, uLightMode);
        vec3 envDiff = studioEnv(N, uLightMode);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), f0);

        col += albedo * envDiff * mix(0.32, 0.42, slimeMask) * ao;
        col += envRefl * F * (1.0 - rough) * mix(0.55, 0.25, slimeMask) * ao;
    }

    // Gentle studio atmospheric depth blend toward far backdrop
    float fog = 1.0 - exp(-max(t - 5.8, 0.0) * 0.16);
    vec3 bgCol = studioEnv(rd, uLightMode) * 0.48;
    col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
    return col;
}

// ============================================================================
// Camera & Raymarch Entry
// ============================================================================

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera rig: 0 = hero specimen framing (bounded on bench), 1 = ~2.5x macro on veins & fan
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(0.18, 1.15, 1.52);
        ta = vec3(0.06, 0.28, 0.00);
        focal = 1.68;
    } else {
        ro = vec3(-0.04, 2.45, 4.15);
        ta = vec3(-0.02, 0.14, 0.00);
        focal = 1.60;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch with conservative near-surface step multiplier to prevent SDF overstep
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 220; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045 * max(1.0, t * 0.25)) {
            hit = true;
            break;
        }
        t += (d < 0.22) ? d * 0.45 : d * 0.85;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        col = shade(ro + rd * t, ro, rd, t);
    } else {
        col = studioEnv(rd, uLightMode) * 0.48;
    }

    // Subtle museum lens vignette (gentle so corners stay clean)
    float vig = 1.0 - 0.16 * dot(uv, uv);
    col *= vig;

    // Exposure & ACES Filmic Tone Mapping
    float exposure = (uLightMode == 3) ? 0.96 : 1.04;
    col = acesToneMap(col * exposure);

    // Enforce pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(luma(col));
    }

    // Soft lift & rolloff to keep hero lum cleanly within 12..245 (0% black/clipped)
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));
    col = col * 0.93 + 0.032;

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
