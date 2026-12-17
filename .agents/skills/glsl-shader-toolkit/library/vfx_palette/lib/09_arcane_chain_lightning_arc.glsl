#version 300 es
precision highp float;
precision highp int;

uniform vec2  uResolution;
uniform float uTime;
uniform float uOpen;
uniform int   uLightMode;
uniform int   uCamMode;

out vec4 fragColor;

// ============================================================================
// UNIFIED ARCANE PALETTE (LOCKED)
// ============================================================================
const vec3 COL_FLOOR  = vec3(0.03, 0.05, 0.12);
const vec3 COL_COBALT = vec3(0.08, 0.32, 0.98);
const vec3 COL_CYAN   = vec3(0.10, 0.85, 1.00);
const vec3 COL_GOLD   = vec3(1.00, 0.68, 0.18);
const vec3 COL_CORE   = vec3(1.00, 0.96, 0.86);

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Pylon world base centers & tip apexes
const vec3 P0_BASE = vec3(-1.26, 0.0,  0.66);
const vec3 P1_BASE = vec3( 0.04, 0.0, -0.78);
const vec3 P2_BASE = vec3( 1.30, 0.0,  0.60);

const float P0_H = 1.36;
const float P1_H = 1.44;
const float P2_H = 1.38;

const vec3 P0_TIP = vec3(-1.26, 1.36,  0.66);
const vec3 P1_TIP = vec3( 0.04, 1.44, -0.78);
const vec3 P2_TIP = vec3( 1.30, 1.38,  0.60);

const float MAT_FLOOR    = 1.0;
const float MAT_PEDESTAL = 2.0;
const float MAT_OBSIDIAN = 3.0;

// ============================================================================
// DETERMINISTIC HASHES & NOISE (NaN-SAFE)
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

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec3 hash31(float p) {
    vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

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
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.03 + vec2(11.3, 7.1);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi cell + fracture edge distance for obsidian crystal facets & veins
vec2 voronoi3Edge(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    float d1 = sqrt(max(md1, 1e-6));
    float d2 = sqrt(max(md2, 1e-6));
    return vec2(d1, d2 - d1);
}

// ============================================================================
// SDF PRIMITIVES & SCULPTED OBELISK PYLONS
// ============================================================================
float sdHex2D(vec2 p, float r) {
    const vec3 k = vec3(-0.866025404, 0.5, 0.577350269);
    p = abs(p);
    p -= 2.0 * min(dot(k.xy, p), 0.0) * k.xy;
    p -= vec2(clamp(p.x, -k.z * r, k.z * r), r);
    return length(p) * sign(p.y);
}

float sdBevelHexTier(vec3 p, float y0, float y1, float r, float bevel) {
    float h = 0.5 * (y1 - y0);
    float yc = 0.5 * (y0 + y1);
    float dy = abs(p.y - yc) - h;
    float dh = sdHex2D(p.xz, r);
    // Chamfer top rim
    float chamf = dh + max(p.y - (y1 - bevel), 0.0) * 0.85;
    vec2 q = vec2(max(dh, chamf), dy);
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - 0.008;
}

vec2 opU(vec2 a, vec2 b) {
    return (a.x < b.x) ? a : b;
}

vec2 sdPylon(vec3 p, vec3 basePos, float height, float yaw) {
    vec3 q = p - basePos;
    // Quick bounding sphere/cylinder reject
    float rBound = length(vec2(max(length(q.xz) - 0.56, 0.0), max(abs(q.y - height * 0.5) - (height * 0.55 + 0.12), 0.0)));
    if (rBound > 0.35) {
        return vec2(rBound + 0.25, MAT_OBSIDIAN);
    }

    q.xz = rot2(yaw) * q.xz;

    // 1. Floor medallion ring
    float rXZ = length(q.xz);
    float dRing = max(rXZ - 0.48, abs(q.y - 0.009) - 0.009);
    dRing = max(dRing, -(abs(rXZ - 0.445) - 0.008) * 0.5 - (0.014 - q.y));

    // 2. Two-tier beveled hexagonal stone pedestal
    float dTier1 = sdBevelHexTier(q, 0.0, 0.088, 0.355, 0.025);
    float dTier2 = sdBevelHexTier(q, 0.082, 0.162, 0.295, 0.024);
    float dPed = min(dRing, min(dTier1, dTier2));

    // 3. Tapered faceted obsidian obelisk shaft + chiseled pyramid apex
    float shoulderY = height - 0.29;
    float tShaft = clamp((q.y - 0.15) / max(shoulderY - 0.15, 0.01), 0.0, 1.0);
    float rShaft = mix(0.242, 0.158, tShaft);

    // Taper smoothly to pointed crystal tip above shoulderY
    float tTip = clamp((q.y - shoulderY) / max(height - shoulderY, 0.01), 0.0, 1.0);
    float rOb = mix(rShaft, 0.010, tTip);

    // Subtle hexagonal cross-section slightly rotated for sculpted facet look
    vec2 obXZ = rot2(0.5236) * q.xz;
    float dHex = sdHex2D(obXZ, rOb);

    // Vertical bounds of obelisk
    float dVert = max(0.145 - q.y, q.y - height);
    float dOb = max(dHex * 0.86, dVert);

    // Subtle chiseled obsidian facet planes (Lipschitz-safe small displacement)
    float facetCut = sin(q.y * 7.5 + atan(obXZ.y, obXZ.x) * 3.0) * 0.0045
                   + sin(q.y * 13.0 - obXZ.x * 11.0 + obXZ.y * 9.0) * 0.0025;
    dOb += facetCut * smoothstep(0.18, 0.35, q.y) * (1.0 - 0.7 * tTip);

    return opU(vec2(dPed, MAT_PEDESTAL), vec2(dOb, MAT_OBSIDIAN));
}

// Floor tile coordinates & grout SDF
void tileInfo(vec2 xz, out vec2 tileId, out vec2 localUV, out float grout) {
    vec2 p = rot2(0.35) * xz;
    float tileSize = 1.24;
    vec2 g = p / tileSize;
    tileId = floor(g);
    localUV = fract(g) - 0.5;
    vec2 edge = 0.5 - abs(localUV);
    float dEdge = min(edge.x, edge.y) * tileSize;
    grout = smoothstep(0.018, 0.003, dEdge);
}

vec2 mapScene(vec3 p) {
    // Wet tiled obsidian floor
    vec2 tid, luv;
    float grout;
    tileInfo(p.xz, tid, luv, grout);
    float tileJitter = (hash12(tid) - 0.5) * 0.004;
    float dFloor = p.y - tileJitter + grout * 0.012;

    vec2 res = vec2(dFloor, MAT_FLOOR);
    res = opU(res, sdPylon(p, P0_BASE, P0_H,  0.22));
    res = opU(res, sdPylon(p, P1_BASE, P1_H, -0.08));
    res = opU(res, sdPylon(p, P2_BASE, P2_H, -0.26));
    return res;
}

// Pylons-only SDF for fast planar reflection raymarch
vec2 mapPylonsOnly(vec3 p) {
    vec2 res = sdPylon(p, P0_BASE, P0_H,  0.22);
    res = opU(res, sdPylon(p, P1_BASE, P1_H, -0.08));
    res = opU(res, sdPylon(p, P2_BASE, P2_H, -0.26));
    return res;
}

// Unit-weight tetrahedral normal (zero-bug rule)
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float eps = 0.0014;
    return normalize(
        k.xyy * mapScene(p + k.xyy * eps).x +
        k.yyx * mapScene(p + k.yyx * eps).x +
        k.yxy * mapScene(p + k.yxy * eps).x +
        k.xxx * mapScene(p + k.xxx * eps).x
    );
}

vec3 calcPylonNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float eps = 0.0018;
    return normalize(
        k.xyy * mapPylonsOnly(p + k.xyy * eps).x +
        k.yyx * mapPylonsOnly(p + k.yyx * eps).x +
        k.yxy * mapPylonsOnly(p + k.yxy * eps).x +
        k.xxx * mapPylonsOnly(p + k.xxx * eps).x
    );
}

// ============================================================================
// RAYMARCHING & SOFT SHADOWS / AO
// ============================================================================
vec2 raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.02;
    float mat = -1.0;
    for (int i = 0; i < 96; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapScene(p);
        if (h.x < 0.0012 * (1.0 + t * 0.25)) {
            mat = h.y;
            break;
        }
        t += h.x * 0.92;
        if (t > tMax) break;
    }
    return vec2(t, mat);
}

vec2 raymarchPylons(vec3 ro, vec3 rd, float tMax) {
    float t = 0.02;
    float mat = -1.0;
    for (int i = 0; i < 42; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapPylonsOnly(p);
        if (h.x < 0.0025 * (1.0 + t * 0.3)) {
            mat = h.y;
            break;
        }
        t += h.x * 0.95;
        if (t > tMax) break;
    }
    return vec2(t, mat);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.03 + 0.09 * float(i);
        float d = mapScene(p + n * h).x;
        occ += (h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 1.8 * occ, 0.15, 1.0);
}

float softShadow(vec3 ro, vec3 rd, float tMin, float tMax) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 24; i++) {
        float h = mapPylonsOnly(ro + rd * t).x;
        res = min(res, 9.0 * h / max(t, 0.001));
        t += clamp(h, 0.03, 0.28);
        if (res < 0.02 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// ============================================================================
// ANALYTICAL 3D CHAIN-LIGHTNING ENGINE (SEAMLESS 3-SECOND LOOP)
// ============================================================================
// Exact closest distance between ray (ro + t*rd, t>=0) and 3D segment (a..b)
float raySegDist(vec3 ro, vec3 rd, vec3 a, vec3 b, out float tRay, out float uSeg) {
    vec3 v = b - a;
    vec3 w = ro - a;
    float vv = max(dot(v, v), 1e-6);
    float rv = dot(rd, v);
    float rw = dot(rd, w);
    float vw = dot(v, w);
    float denom = max(vv - rv * rv, 1e-5);

    tRay = (rv * vw - vv * rw) / denom;
    uSeg = (vw + rv * tRay) / vv;

    if (uSeg < 0.0) {
        uSeg = 0.0;
        tRay = max(0.0, -rw);
    } else if (uSeg > 1.0) {
        uSeg = 1.0;
        tRay = max(0.0, -dot(rd, ro - b));
    } else if (tRay < 0.0) {
        tRay = 0.0;
        uSeg = clamp(vw / vv, 0.0, 1.0);
    }

    vec3 pRay = ro + rd * tRay;
    vec3 pSeg = a + v * uSeg;
    return length(pRay - pSeg);
}

void addBoltSeg(
    vec3 ro, vec3 rd, float tMax,
    vec3 a, vec3 b,
    float radius, float intensity, float chainPhase,
    inout vec3 accum
) {
    float tRay, uSeg;
    float d = raySegDist(ro, rd, a, b, tRay, uSeg);
    if (tRay <= 0.001 || tRay > tMax + 0.04) return;

    float occ = smoothstep(tMax + 0.04, tMax - 0.03, tRay);
    float dn = d / max(radius, 1e-4);

    // Subtle chain-link energy nodes along the plasma filament
    float linkMod = 0.84 + 0.24 * pow(0.5 + 0.5 * sin(uSeg * PI * 3.0 + chainPhase), 2.0);

    // Three-layer Pixar plasma profile: white-gold core + electric cyan sheath + deep cobalt corona
    float core   = exp(-dn * dn * 1.95);
    float sheath = 1.0 / (1.0 + dn * dn * 0.42);
    float corona = 1.0 / (1.0 + dn * dn * 0.032);

    vec3 col = COL_CORE * (core * 2.1 * linkMod)
             + COL_CYAN * (sheath * 0.92 * linkMod)
             + COL_COBALT * (corona * 0.26);

    accum += col * intensity * occ;
}

// Periodic 3D jagged offset in a 3-second loop (18 crackle frames per 3s)
vec3 boltJitter(float seed, float idx, float snapA, float snapB, float blend, float amp) {
    vec3 jA = hash31(seed * 37.1 + idx * 13.7 + snapA * 5.3) - 0.5;
    vec3 jB = hash31(seed * 37.1 + idx * 13.7 + snapB * 5.3) - 0.5;
    return mix(jA, jB, blend) * amp;
}

// Primary arched bolt between two 3D points
void evalBridgeBolt(
    vec3 ro, vec3 rd, float tMax,
    vec3 pStart, vec3 pEnd, float bowY, float seed,
    float snapA, float snapB, float blend, float phase,
    float thick, float intensity,
    inout vec3 accum
) {
    const int SEGS = 8;
    vec3 prev = pStart;
    for (int i = 1; i <= SEGS; i++) {
        float u = float(i) / float(SEGS);
        float env = sin(u * PI);
        vec3 baseP = mix(pStart, pEnd, u);
        baseP.y += bowY * env;
        vec3 jit = boltJitter(seed, float(i), snapA, snapB, blend, 0.26) * env;
        vec3 curr = (i == SEGS) ? pEnd : (baseP + jit);
        addBoltSeg(ro, rd, tMax, prev, curr, thick, intensity, phase + float(i) * 1.4, accum);
        prev = curr;
    }
}

// Dramatic sweeping upper arcane lightning whip from center pylon curving upper-left -> top
vec3 sweepCurve(float u, float loopAng) {
    // Cubic Bezier matching the sweeping upper-left crescent in reference
    vec3 c0 = P1_TIP;
    vec3 c1 = vec3(-0.85, 1.98, -0.25);
    vec3 c2 = vec3(-1.82, 2.38,  0.10);
    vec3 c3 = vec3( 0.22, 2.52, -0.95);
    float m = 1.0 - u;
    vec3 p = m*m*m*c0 + 3.0*m*m*u*c1 + 3.0*m*u*u*c2 + u*u*u*c3;
    // Gentle seamless 3s breathing sway
    p.y += 0.05 * sin(loopAng + u * 4.0) * sin(u * PI);
    p.x += 0.04 * cos(loopAng + u * 3.0) * sin(u * PI);
    return p;
}

void evalLightningSystem(vec3 ro, vec3 rd, float tMax, float energyScale, inout vec3 accum) {
    if (energyScale <= 0.001) return;

    float loopT = fract(uTime / 3.0);
    float loopAng = loopT * TAU;

    // 18 crackle states per 3s loop with snappy transition
    float fSnap = loopT * 18.0;
    float snapA = mod(floor(fSnap), 18.0);
    float snapB = mod(snapA + 1.0, 18.0);
    float blend = smoothstep(0.65, 1.0, fract(fSnap));

    float flicker = 0.90 + 0.10 * sin(loopAng * 6.0) * cos(loopAng * 3.0 + 0.7);
    float phase = loopAng * 4.0;
    float open = clamp(uOpen, 0.0, 1.0);

    vec3 boltCol = vec3(0.0);

    // 1. Primary bridge: Left tip -> Center tip
    evalBridgeBolt(ro, rd, tMax, P0_TIP, P1_TIP, 0.24, 1.1, snapA, snapB, blend, phase, 0.023, 0.92 * flicker, boltCol);

    // 2. Primary bridge: Center tip -> Right tip
    evalBridgeBolt(ro, rd, tMax, P1_TIP, P2_TIP, 0.22, 2.3, snapA, snapB, blend, phase + 1.7, 0.023, 0.92 * flicker, boltCol);

    // 3. Sweeping upper chain-lightning arc from center pylon curving high to upper-left
    {
        const int WSEGS = 10;
        vec3 prev = P1_TIP;
        for (int i = 1; i <= WSEGS; i++) {
            float u = float(i) / float(WSEGS);
            vec3 baseP = sweepCurve(u, loopAng);
            float env = sin(u * PI) * (1.0 - 0.25 * u);
            vec3 jit = boltJitter(3.7, float(i), snapA, snapB, blend, 0.28) * env;
            vec3 curr = baseP + jit;
            float taper = mix(1.0, 0.35, u * u);
            float fadeTail = smoothstep(1.0, 0.62, u);
            addBoltSeg(ro, rd, tMax, prev, curr, 0.020 * taper, 0.78 * fadeTail * flicker, phase + float(i) * 1.8, boltCol);
            prev = curr;
        }
    }

    // 4. Secondary crackling filaments (always present softly, supercharged by uOpen 0..1)
    float forkBoost = mix(0.45, 1.15, open);
    // Twin delicate companion arcs hugging the primary bridges
    evalBridgeBolt(ro, rd, tMax, P0_TIP + vec3(0.02, -0.04, 0.0), P1_TIP, 0.33, 4.9, snapA, snapB, blend, phase + 2.1, 0.011, 0.42 * forkBoost, boltCol);
    evalBridgeBolt(ro, rd, tMax, P1_TIP, P2_TIP + vec3(-0.02, -0.04, 0.0), 0.08, 5.7, snapA, snapB, blend, phase + 0.9, 0.011, 0.40 * forkBoost, boltCol);

    // Outward branching forks supercharged by uOpen
    int numForks = 3 + int(floor(open * 5.0 + 0.5));
    for (int f = 0; f < 8; f++) {
        if (f >= numForks) break;
        float ff = float(f);
        float branchFade = (f < 3) ? 1.0 : smoothstep(float(f - 3) * 0.18, float(f - 2) * 0.20, open);
        if (branchFade <= 0.01) continue;

        vec3 origin;
        vec3 dir;
        if (f == 0) {
            origin = mix(P0_TIP, P1_TIP, 0.52) + vec3(0.0, 0.18, 0.0);
            dir = vec3(-0.45, 0.42, -0.25);
        } else if (f == 1) {
            origin = mix(P1_TIP, P2_TIP, 0.48) + vec3(0.0, 0.16, 0.0);
            dir = vec3(0.48, 0.34, -0.18);
        } else if (f == 2) {
            origin = sweepCurve(0.38, loopAng);
            dir = vec3(-0.42, -0.22, 0.32);
        } else if (f == 3) {
            origin = P0_TIP;
            dir = vec3(-0.62, 0.48, 0.18);
        } else if (f == 4) {
            origin = P2_TIP;
            dir = vec3(0.65, 0.44, 0.22);
        } else if (f == 5) {
            origin = mix(P0_TIP, P2_TIP, 0.45) + vec3(0.0, 0.12, 0.0);
            dir = vec3(0.15, -0.35, 0.45);
        } else if (f == 6) {
            origin = sweepCurve(0.62, loopAng);
            dir = vec3(0.55, 0.38, -0.22);
        } else {
            origin = P1_TIP;
            dir = vec3(0.12, 0.72, -0.36);
        }

        // 3-segment jagged fork branch
        vec3 fp = origin;
        float lenScale = mix(0.65, 1.18, open);
        for (int s = 1; s <= 3; s++) {
            float su = float(s) / 3.0;
            vec3 jit = boltJitter(10.0 + ff * 3.1, float(s), snapA, snapB, blend, 0.26);
            vec3 fn = origin + (dir * lenScale) * su + jit * su;
            float segThick = mix(0.011, 0.0055, su);
            float segInt = 0.55 * (1.0 - 0.55 * su) * branchFade * forkBoost * flicker;
            addBoltSeg(ro, rd, tMax, fp, fn, segThick, segInt, phase + ff, boltCol);
            fp = fn;
        }
    }

    // 5. Explosive plasma convergence nodes at the three pylon tips
    vec3 tips[3];
    tips[0] = P0_TIP;
    tips[1] = P1_TIP;
    tips[2] = P2_TIP;
    float tipStrength[3];
    tipStrength[0] = 0.78;
    tipStrength[1] = 1.25; // Center junction brightest, matching reference
    tipStrength[2] = 0.78;

    for (int i = 0; i < 3; i++) {
        vec3 toTip = tips[i] - ro;
        float tTip = dot(toTip, rd);
        if (tTip > 0.0 && tTip < tMax + 0.06) {
            float dTip = length(toTip - rd * tTip);
            float occ = smoothstep(tMax + 0.06, tMax - 0.04, tTip);
            float cGlow = exp(-dTip * dTip * 135.0);
            float sGlow = 1.0 / (1.0 + dTip * dTip * 28.0);
            float halo  = 1.0 / (1.0 + dTip * dTip * 4.5);
            vec3 nodeCol = COL_CORE * (cGlow * 1.45)
                         + COL_CYAN * (sGlow * 0.55)
                         + COL_COBALT * (halo * 0.16);
            boltCol += nodeCol * tipStrength[i] * flicker * occ;
        }
    }

    accum += boltCol * energyScale;
}

// ============================================================================
// ARCANE GOLDEN RUNE GLYPHS & DRIFTING SPARKS
// ============================================================================
float sdSeg2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}

// Crisp geometric arcane rune glyphs inspired by reference
float sdArcaneRune(vec2 p, int id) {
    if (id == 0) {
        // 4-point concave arcane diamond star
        vec2 q = abs(p);
        float d1 = sdSeg2D(q, vec2(0.0, 0.42), vec2(0.14, 0.14));
        float d2 = sdSeg2D(q, vec2(0.14, 0.14), vec2(0.42, 0.0));
        float dDot = length(p) - 0.045;
        return min(min(d1, d2), dDot);
    } else if (id == 1) {
        // Hourglass / Gemini arcane rune
        float topBar = sdSeg2D(p, vec2(-0.24,  0.34), vec2(0.24,  0.34));
        float botBar = sdSeg2D(p, vec2(-0.24, -0.34), vec2(0.24, -0.34));
        float midBar = sdSeg2D(p, vec2(-0.14,  0.00), vec2(0.14,  0.00));
        float leftC  = sdSeg2D(vec2(abs(p.x) - 0.16 + 0.06 * cos(p.y * 5.0), p.y), vec2(0.0, -0.34), vec2(0.0, 0.34));
        return min(min(topBar, botBar), min(midBar, leftC));
    } else if (id == 2) {
        // Crossed crescent / arcane A-sigil
        float dRing = abs(length(p - vec2(0.0, 0.04)) - 0.24);
        float dBar  = sdSeg2D(p, vec2(-0.32, -0.08), vec2(0.32,  0.14));
        float dVert = sdSeg2D(p, vec2( 0.00, -0.32), vec2(0.00,  0.34));
        return min(dRing, min(dBar, dVert));
    } else {
        // Arcane solar eye rune
        float dRing = abs(length(p) - 0.28);
        float dDot  = length(p) - 0.06;
        float dLine = sdSeg2D(p, vec2(-0.36, 0.0), vec2(0.36, 0.0));
        return min(dRing, min(dDot, dLine));
    }
}

void addSpark(vec3 ro, vec3 rd, float tMax, vec3 pos, float size, float bright, inout vec3 accum) {
    vec3 toP = pos - ro;
    float t = dot(toP, rd);
    if (t <= 0.01 || t > tMax) return;
    float d = length(toP - rd * t);
    float dn = d / max(size, 1e-4);
    float core = exp(-dn * dn * 2.2);
    float halo = 1.0 / (1.0 + dn * dn * 0.28);
    accum += (COL_CORE * core * 1.4 + COL_GOLD * halo * 0.55) * bright;
}

void addBillboardRune(vec3 ro, vec3 rd, float tMax, vec3 pos, vec3 camR, vec3 camU, float scale, int runeId, float bright, inout vec3 accum) {
    vec3 toP = pos - ro;
    float t = dot(toP, rd);
    if (t <= 0.02 || t > tMax) return;
    vec3 diff = (ro + rd * t) - pos;
    vec2 uv = vec2(dot(diff, camR), dot(diff, camU)) / max(scale, 1e-4);
    if (dot(uv, uv) > 0.65) return;
    float d = sdArcaneRune(uv, runeId);
    float line = exp(-d * d * 520.0);
    float glow = 1.0 / (1.0 + d * d * 55.0);
    accum += (COL_CORE * line * 1.15 + COL_GOLD * glow * 0.42) * bright;
}

void evalGoldenSparksAndRunes(
    vec3 ro, vec3 rd, float tMax,
    vec3 camR, vec3 camU, float energyScale,
    inout vec3 accum
) {
    if (energyScale <= 0.001) return;

    float loopT = fract(uTime / 3.0);
    float loopAng = loopT * TAU;
    float open = clamp(uOpen, 0.0, 1.0);
    vec3 goldCol = vec3(0.0);

    // 1. Floating golden runes along the sweeping upper lightning crescent
    for (int i = 0; i < 6; i++) {
        float fi = float(i);
        float u = 0.28 + fi * 0.135;
        vec3 baseP = sweepCurve(u, loopAng);
        vec3 offset = vec3(
            0.22 * sin(fi * 2.4 + loopAng),
            0.16 * cos(fi * 1.9 + loopAng) + 0.14,
            0.14 * sin(fi * 3.1 - loopAng)
        );
        float pulse = 0.72 + 0.28 * sin(loopAng * 2.0 + fi * 1.3);
        addBillboardRune(ro, rd, tMax, baseP + offset, camR, camU, 0.18, i & 3, 0.78 * pulse, goldCol);
    }

    // 2. Drifting golden ember sparks along the upper crescent arc
    for (int i = 0; i < 16; i++) {
        float fi = float(i);
        float u = fract(fi * 0.0625 + 0.14);
        vec3 baseP = sweepCurve(u, loopAng);
        vec3 h = hash31(fi * 17.3 + 4.1) - 0.5;
        vec3 drift = vec3(
            sin(loopAng + fi * 1.7) * 0.10,
            cos(loopAng + fi * 2.3) * 0.08,
            sin(loopAng * 2.0 + fi * 1.1) * 0.08
        );
        vec3 sp = baseP + h * vec3(0.65, 0.48, 0.45) + drift;
        float tw = 0.55 + 0.45 * sin(loopAng * 3.0 + fi * 2.7);
        float sz = mix(0.011, 0.022, hash11(fi * 9.1));
        addSpark(ro, rd, tMax, sp, sz, 0.85 * tw * mix(0.85, 1.25, open), goldCol);
    }

    // 3. Floor-skimming S-curve stream of golden sparks weaving between pylons into foreground
    for (int i = 0; i < 18; i++) {
        float fi = float(i);
        float u = fi / 17.0;
        // S-curve from left-mid -> between pylons -> front-right -> front-center
        float ang = u * 4.4 - 0.6;
        vec3 curveP = vec3(
            sin(ang) * 0.92 + 0.12 * cos(u * 6.0),
            0.035 + 0.09 * hash11(fi * 5.7) + 0.025 * sin(loopAng + fi * 1.9),
            mix(-0.25, 1.85, u) + 0.18 * cos(ang * 1.4)
        );
        vec3 jitter = (hash31(fi * 29.1 + 8.3) - 0.5) * vec3(0.28, 0.05, 0.24);
        float tw = 0.60 + 0.40 * sin(loopAng * 2.0 + fi * 3.1);
        float sz = mix(0.010, 0.021, hash11(fi * 13.3));
        addSpark(ro, rd, tMax, curveP + jitter, sz, 0.90 * tw, goldCol);
    }

    accum += goldCol * energyScale;
}

// Floor-projected glowing golden arcane runes (appear crisp on floor & in wet reflections)
vec3 evalFloorRunes(vec3 p) {
    float loopAng = fract(uTime / 3.0) * TAU;
    vec3 glow = vec3(0.0);

    vec2 rPos[4];
    rPos[0] = vec2(-0.55,  0.18);
    rPos[1] = vec2( 0.58,  1.22);
    rPos[2] = vec2(-0.08,  1.72);
    rPos[3] = vec2( 0.88,  0.86);

    float rScale[4];
    rScale[0] = 0.24;
    rScale[1] = 0.28;
    rScale[2] = 0.34;
    rScale[3] = 0.16;

    for (int i = 0; i < 4; i++) {
        vec2 uv = (p.xz - rPos[i]) / rScale[i];
        uv = rot2(0.32 * float(i) - 0.25) * uv;
        if (dot(uv, uv) < 0.55) {
            float d = sdArcaneRune(uv, (i + 1) & 3);
            float line = exp(-d * d * 560.0);
            float halo = 1.0 / (1.0 + d * d * 48.0);
            float pulse = 0.78 + 0.22 * sin(loopAng * 2.0 + float(i) * 1.6);
            glow += (COL_CORE * line * 1.35 + COL_GOLD * halo * 0.48) * pulse;
        }
    }
    return glow;
}

// ============================================================================
// PBR LIGHTING & MATERIAL SHADING
// ============================================================================
void getKeyLight(out vec3 lDir, out vec3 lCol, out vec3 fillDir, out vec3 fillCol, out vec3 ambCol) {
    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting
        lDir    = normalize(vec3(0.55, 0.78, 0.45));
        lCol    = vec3(1.55);
        fillDir = normalize(vec3(-0.65, 0.45, -0.35));
        fillCol = vec3(0.55);
        ambCol  = vec3(0.24);
    } else if (uLightMode == 2) {
        // Grazing low-angle dramatic rim key
        lDir    = normalize(vec3(0.88, 0.18, 0.38));
        lCol    = vec3(0.85, 0.94, 1.15) * 1.45;
        fillDir = normalize(vec3(-0.75, 0.22, -0.55));
        fillCol = COL_COBALT * 0.55;
        ambCol  = COL_FLOOR * 1.65;
    } else if (uLightMode == 3) {
        // Strong cool backlit silhouette
        lDir    = normalize(vec3(-0.18, 0.42, -0.89));
        lCol    = mix(COL_CYAN, vec3(0.88, 0.95, 1.0), 0.55) * 1.75;
        fillDir = normalize(vec3(0.45, 0.65, 0.42));
        fillCol = COL_COBALT * 0.38;
        ambCol  = COL_FLOOR * 1.55;
    } else {
        // Hero cinematic Pixar arcane lighting
        lDir    = normalize(vec3(0.48, 0.75, 0.44));
        lCol    = vec3(0.68, 0.78, 0.98) * 1.05;
        fillDir = normalize(vec3(-0.62, 0.42, -0.65));
        fillCol = COL_COBALT * 0.52;
        ambCol  = COL_FLOOR * 1.85;
    }
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = normalize(v + l);
    float ndh = max(dot(n, h), 0.0);
    float a = max(rough * rough, 0.002);
    float a2 = a * a;
    float denom = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / (PI * denom * denom + 1e-5);
}

vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// Shade a pylon surface (used both for primary rays and wet-floor planar reflections)
vec3 shadePylon(vec3 p, vec3 n, vec3 v, float mat, float emissiveScale, float ao) {
    vec3 lDir, lCol, fillDir, fillCol, ambCol;
    getKeyLight(lDir, lCol, fillDir, fillCol, ambCol);

    // Subtle crystal facet micro-normal perturbation on obsidian
    vec2 vor = voronoi3Edge(p * 4.4);
    float veinMask = smoothstep(0.065, 0.008, vor.y);

    vec3 albedo;
    float rough;
    vec3 F0;

    if (uLightMode == 1) {
        albedo = (mat == MAT_PEDESTAL) ? vec3(0.36) : vec3(0.22);
        rough  = (mat == MAT_PEDESTAL) ? 0.34 : 0.22;
        F0     = vec3(0.05);
    } else if (mat == MAT_PEDESTAL) {
        float grain = fbm2(p.xz * 14.0 + p.y * 8.0);
        albedo = mix(vec3(0.065, 0.082, 0.135), vec3(0.11, 0.135, 0.195), grain);
        rough  = mix(0.24, 0.42, grain);
        F0     = vec3(0.08, 0.09, 0.12);
    } else {
        // Sculpted dark volcanic obsidian
        float grain = fbm2(p.xy * 7.0 + p.zy * 5.0);
        albedo = mix(vec3(0.020, 0.028, 0.060), vec3(0.045, 0.062, 0.115), grain);
        rough  = mix(0.11, 0.24, grain);
        F0     = vec3(0.06, 0.08, 0.12);
    }

    float ndv = max(dot(n, v), 0.001);
    vec3 F = fresnelSchlick(ndv, F0);

    // Key + Fill directional lights
    float ndl1 = max(dot(n, lDir), 0.0);
    float ndl2 = max(dot(n, fillDir), 0.0);
    vec3 col = albedo * ambCol * ao;
    col += (albedo * (1.0 - F) / PI + F * ggxSpec(n, v, lDir, rough)) * lCol * ndl1;
    col += (albedo * (1.0 - F) / PI + F * ggxSpec(n, v, fillDir, rough + 0.08)) * fillCol * ndl2;

    // Vivid electric blue-cyan dynamic lighting from the 3 lightning tips + upper arc
    if (emissiveScale > 0.001) {
        vec3 lights[4];
        lights[0] = P0_TIP + vec3(0.0, 0.05, 0.0);
        lights[1] = P1_TIP + vec3(0.0, 0.06, 0.0);
        lights[2] = P2_TIP + vec3(0.0, 0.05, 0.0);
        lights[3] = vec3(-0.65, 2.05, -0.25);

        vec3 lColors[4];
        lColors[0] = mix(COL_COBALT, COL_CYAN, 0.58) * 1.45;
        lColors[1] = mix(COL_COBALT, COL_CYAN, 0.72) * 2.10;
        lColors[2] = mix(COL_COBALT, COL_CYAN, 0.58) * 1.45;
        lColors[3] = mix(COL_COBALT, COL_CYAN, 0.45) * 1.25;

        for (int i = 0; i < 4; i++) {
            vec3 toL = lights[i] - p;
            float d2 = dot(toL, toL) + 0.18;
            vec3 L = normalize(toL);
            float ndl = max(dot(n, L), 0.0);
            float att = 1.0 / d2;
            float spec = ggxSpec(n, v, L, rough);
            col += (albedo * (1.0 - F) * 0.55 + F * spec * 1.35) * lColors[i] * ndl * att * emissiveScale;
        }

        // Subtle warm golden bounce on lower pedestal & obelisk edges from floor rune stream
        vec3 toGold = vec3(0.15, 0.10, 1.15) - p;
        float gd2 = dot(toGold, toGold) + 0.45;
        float gNdl = max(dot(n, normalize(toGold)), 0.0);
        col += (albedo * 0.4 + F * ggxSpec(n, v, normalize(toGold), rough + 0.12)) * COL_GOLD * (0.42 * gNdl / gd2) * emissiveScale;

        // Glowing internal cyan obsidian fracture veins (concentrated toward upper half)
        if (mat == MAT_OBSIDIAN) {
            float hMask = smoothstep(0.32, 1.28, p.y);
            float veinGlow = veinMask * (0.14 + 0.72 * hMask);
            col += mix(COL_COBALT, COL_CYAN, 0.65) * veinGlow * 0.68 * emissiveScale;

            // Subtle cyan energy seam right at the base of the obelisk where it meets the pedestal
            float seam = exp(-abs(p.y - 0.17) * 32.0);
            col += COL_CYAN * seam * 0.34 * emissiveScale;

            // Carved glowing golden arcane rune on front-facing facet of left pylon (matching 09.png!)
            vec3 lp = p - P0_BASE;
            if (length(lp.xz) < 0.35 && lp.y > 0.72 && lp.y < 1.18 && n.z > 0.35) {
                vec2 ruv = vec2(lp.x, lp.y - 0.94) / 0.16;
                float rd = sdArcaneRune(ruv, 1);
                float rLine = exp(-rd * rd * 420.0);
                float rHalo = 1.0 / (1.0 + rd * rd * 42.0);
                col += (COL_CORE * rLine * 1.1 + COL_GOLD * rHalo * 0.45) * emissiveScale;
            }
        }
    }

    // Crisp cool rim edge highlight
    float rim = pow(clamp(1.0 - ndv, 0.0, 1.0), 3.6);
    vec3 rimCol = (uLightMode == 1) ? vec3(0.35) : mix(COL_COBALT, COL_CYAN, 0.45) * 0.42;
    col += rimCol * rim * ao;

    return col;
}

// ============================================================================
// SKY / ATMOSPHERIC ARENA BACKGROUND
// ============================================================================
vec3 evalBackground(vec3 rd) {
    if (uLightMode == 1) {
        float g = clamp(0.18 + 0.14 * max(rd.y, 0.0), 0.14, 0.36);
        return vec3(g);
    }
    float horizon = exp(-abs(rd.y) * 5.0);
    vec3 bg = COL_FLOOR * (1.10 + 0.55 * horizon);
    bg += COL_COBALT * (0.065 * horizon + 0.03 * clamp(rd.y, 0.0, 1.0));
    if (uLightMode == 3) {
        // Backlit cool horizon rim glow
        float back = pow(max(dot(rd, normalize(vec3(-0.12, 0.16, -0.98))), 0.0), 6.0);
        bg += mix(COL_COBALT, COL_CYAN, 0.4) * back * 0.45;
    }
    return bg;
}

// ============================================================================
// ACES TONE MAPPING (ZERO-BUG RULE)
// ============================================================================
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// ============================================================================
// MAIN RENDER PIPELINE
// ============================================================================
void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // Camera setup (0 = Hero cinematic 3/4 matching 09.png, 1 = ~2.5x macro on lightning junction)
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        ro  = vec3(-0.35, 1.92, 1.95);
        ta  = vec3(-0.18, 1.32, -0.35);
        fov = 1.68; // ~2.5x closer framing on tips, crystal facets & plasma junction
    } else {
        ro  = vec3( 0.06, 3.05, 4.15);
        ta  = vec3(-0.04, 1.08, 0.08);
        fov = 1.24;
    }

    vec3 camF = normalize(ta - ro);
    vec3 camR = normalize(cross(camF, vec3(0.0, 1.0, 0.0)));
    vec3 camU = cross(camR, camF);
    vec3 rd   = normalize(camF * fov + camR * uv.x + camU * uv.y);

    float emissiveScale = (uLightMode == 1) ? 0.0 : 1.0;

    // Primary raymarch
    const float T_MAX = 26.0;
    vec2 hit = raymarch(ro, rd, T_MAX);
    float tHit = hit.x;
    float mat  = hit.y;

    vec3 col = evalBackground(rd);

    if (mat > 0.5) {
        vec3 p = ro + rd * tHit;
        vec3 n = calcNormal(p);
        vec3 v = -rd;
        float ao = calcAO(p, n);

        if (mat == MAT_FLOOR) {
            vec3 lDir, lCol, fillDir, fillCol, ambCol;
            getKeyLight(lDir, lCol, fillDir, fillCol, ambCol);

            vec2 tid, luv;
            float grout;
            tileInfo(p.xz, tid, luv, grout);

            // Wet puddle distribution: glossy mirror puddles + damp textured stone islands
            float puddleNoise = fbm2(p.xz * 0.48 + vec2(1.8, -0.9));
            float wet = smoothstep(0.36, 0.62, puddleNoise) * (1.0 - grout * 0.85);

            // Subtle stone micro-bump (smoothed inside wet puddles)
            float micro = fbm2(p.xz * 8.5 + tid * 3.1);
            vec3 bumpN = normalize(n + vec3(
                (micro - 0.5) * 0.085 * (1.0 - wet * 0.88),
                0.0,
                (fbm2(p.xz * 8.5 + vec2(4.2, 2.7)) - 0.5) * 0.085 * (1.0 - wet * 0.88)
            ));

            float rough = mix(0.36, 0.045, wet);
            vec3 baseAlbedo;
            vec3 F0;
            if (uLightMode == 1) {
                baseAlbedo = vec3(0.27 + (hash12(tid) - 0.5) * 0.04) * (1.0 - grout * 0.35);
                F0 = vec3(0.05);
            } else {
                float tVar = hash12(tid);
                baseAlbedo = COL_FLOOR * mix(0.82, 1.35, tVar) * (1.0 - grout * 0.55);
                baseAlbedo *= mix(1.0, 0.68, wet); // Wet obsidian looks darker & richer
                F0 = mix(vec3(0.045, 0.058, 0.095), vec3(0.11, 0.14, 0.21), wet);
            }

            float ndv = max(dot(bumpN, v), 0.001);
            vec3 F = fresnelSchlick(ndv, F0);
            float sh = softShadow(p + bumpN * 0.02, lDir, 0.04, 6.0);

            // Base directional lighting on wet tiles
            float ndl1 = max(dot(bumpN, lDir), 0.0);
            float ndl2 = max(dot(bumpN, fillDir), 0.0);
            col = baseAlbedo * ambCol * ao;
            col += (baseAlbedo * (1.0 - F) / PI + F * ggxSpec(bumpN, v, lDir, rough)) * lCol * ndl1 * (0.28 + 0.72 * sh);
            col += (baseAlbedo * (1.0 - F) / PI + F * ggxSpec(bumpN, v, fillDir, rough + 0.10)) * fillCol * ndl2;

            // Direct cyan-cobalt illumination from the 3 pylon tips + upper lightning arc onto wet tiles
            if (emissiveScale > 0.001) {
                vec3 pLights[4];
                pLights[0] = P0_TIP;
                pLights[1] = P1_TIP;
                pLights[2] = P2_TIP;
                pLights[3] = vec3(-0.55, 2.05, -0.20);

                vec3 pLCols[4];
                pLCols[0] = mix(COL_COBALT, COL_CYAN, 0.60) * 1.15;
                pLCols[1] = mix(COL_COBALT, COL_CYAN, 0.75) * 1.65;
                pLCols[2] = mix(COL_COBALT, COL_CYAN, 0.60) * 1.15;
                pLCols[3] = mix(COL_COBALT, COL_CYAN, 0.45) * 1.10;

                for (int i = 0; i < 4; i++) {
                    vec3 toL = pLights[i] - p;
                    float d2 = dot(toL, toL) + 0.55;
                    vec3 L = normalize(toL);
                    float ndl = max(dot(bumpN, L), 0.0);
                    float spec = ggxSpec(bumpN, v, L, mix(0.28, 0.075, wet));
                    col += (baseAlbedo * 0.55 + F * spec * (0.45 + 0.95 * wet)) * pLCols[i] * (ndl / d2) * emissiveScale;
                }
            }

            // TRUE PLANAR REFLECTION ON WET OBSIDIAN TILES
            vec3 rDir = reflect(rd, bumpN);
            rDir.y = max(rDir.y, 0.01);
            vec3 rRo = p + vec3(0.0, 0.012, 0.0);

            vec3 reflCol = evalBackground(rDir);
            vec2 rHit = raymarchPylons(rRo, rDir, 10.0);
            float rTMax = (rHit.y > 0.5) ? rHit.x : 10.0;
            if (rHit.y > 0.5) {
                vec3 rp = rRo + rDir * rHit.x;
                vec3 rn = calcPylonNormal(rp);
                reflCol = shadePylon(rp, rn, -rDir, rHit.y, emissiveScale, 0.85);
            }

            // Vivid blue-cyan lightning reflections & golden spark reflections across wet tiles!
            if (emissiveScale > 0.001) {
                vec3 rBolt = vec3(0.0);
                evalLightningSystem(rRo, rDir, rTMax, emissiveScale, rBolt);
                // Slightly soften & cool-shift reflected lightning on rougher damp stone
                reflCol += rBolt * mix(0.38, 0.92, wet);

                vec3 rGold = vec3(0.0);
                evalGoldenSparksAndRunes(rRo, rDir, rTMax, camR, camU, emissiveScale, rGold);
                reflCol += rGold * mix(0.28, 0.82, wet);
            }

            float reflStrength = mix(0.24, 0.88, wet) * (0.42 + 0.58 * F.b);
            col += reflCol * reflStrength * ao;

            // Floor-projected arcane golden rune glyphs
            if (emissiveScale > 0.001) {
                col += evalFloorRunes(p) * emissiveScale;
            }
        } else {
            col = shadePylon(p, n, v, mat, emissiveScale, ao);
        }

        // Smooth cinematic distance fog (keeps horizon rich deep obsidian, never pure black)
        float fog = 1.0 - exp(-tHit * tHit * 0.0125);
        col = mix(col, evalBackground(rd), clamp(fog, 0.0, 0.92));
    }

    // Additive 3D analytical chain-lightning & drifting golden rune sparks (properly depth-occluded)
    if (emissiveScale > 0.001) {
        float occT = (mat > 0.5) ? tHit : T_MAX;
        evalLightningSystem(ro, rd, occT, emissiveScale, col);
        evalGoldenSparksAndRunes(ro, rd, occT, camR, camU, emissiveScale, col);
    }

    // Subtle cinematic vignette (gentle so corners stay >2% above pure black)
    float vig = 1.0 - 0.22 * dot(uv * vec2(0.75, 0.92), uv * vec2(0.75, 0.92));
    col *= clamp(vig, 0.72, 1.0);

    // Pure neutral grayscale guarantee for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // ACES filmic tone mapping + sRGB gamma (0% NaN, <1% clipped, <2% black)
    col = acesToneMap(max(col, vec3(0.0)) * 0.92);
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
