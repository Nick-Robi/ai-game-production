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
// Constants & Material IDs
// ============================================================================
const float PI = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_BENCH    = 0;
const int MAT_PCB_TOP  = 1;
const int MAT_PCB_EDGE = 2;
const int MAT_GOLD     = 3;
const int MAT_SOLDER   = 4;
const int MAT_PIN      = 5;
const int MAT_FLUX     = 6;

const float PCB_HX = 1.42;
const float PCB_HZ = 1.12;
const float PCB_H  = 0.24;
const float PAD_R  = 0.44;
const float PIN_R  = 0.105;
const float PIN_H  = 1.06;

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

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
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

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);

    float n000 = hash12(i.xy + vec2(i.z * 17.0, i.z * 31.0));
    float n100 = hash12(i.xy + vec2(1.0 + i.z * 17.0, i.z * 31.0));
    float n010 = hash12(i.xy + vec2(i.z * 17.0, 1.0 + i.z * 31.0));
    float n110 = hash12(i.xy + vec2(1.0 + i.z * 17.0, 1.0 + i.z * 31.0));

    float z1 = i.z + 1.0;
    float n001 = hash12(i.xy + vec2(z1 * 17.0, z1 * 31.0));
    float n101 = hash12(i.xy + vec2(1.0 + z1 * 17.0, z1 * 31.0));
    float n011 = hash12(i.xy + vec2(z1 * 17.0, 1.0 + z1 * 31.0));
    float n111 = hash12(i.xy + vec2(1.0 + z1 * 17.0, 1.0 + z1 * 31.0));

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
        v += a * noise2(p);
        p = m * p * 2.04 + vec2(13.1, 7.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.03 + vec3(7.3, 11.7, 5.1);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi for SAC305 dendritic solidification crystal grains
// Returns: x = F1, y = F2 - F1 (grain boundary distance), z = cell hash
vec3 voronoi3(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    float cid = 0.0;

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
                    cid = o.x;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    return vec3(sqrt(md1), sqrt(md2) - sqrt(md1), cid);
}

// ============================================================================
// SDF Primitives & PCB Trace Layout
// ============================================================================
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h);
}

// Copper traces routed under the emerald solder mask
float pcbTraceMask(vec2 p) {
    float d = 1e5;
    // Main power/signal trace exiting right with 45-deg miter
    d = min(d, sdSegment2D(p, vec2(0.40, 0.0), vec2(0.74, 0.0)));
    d = min(d, sdSegment2D(p, vec2(0.74, 0.0), vec2(1.06, -0.32)));
    d = min(d, sdSegment2D(p, vec2(1.06, -0.32), vec2(1.40, -0.32)));

    // Secondary trace routing top-left to via 1
    d = min(d, sdSegment2D(p, vec2(-0.36, -0.18), vec2(-0.62, -0.44)));
    d = min(d, sdSegment2D(p, vec2(-0.62, -0.44), vec2(-0.88, -0.44)));

    // Parallel differential pair passing along front edge
    d = min(d, sdSegment2D(p, vec2(-1.40, 0.72), vec2(-0.40, 0.72)));
    d = min(d, sdSegment2D(p, vec2(-0.40, 0.72), vec2(-0.18, 0.94)));
    d = min(d, sdSegment2D(p, vec2(-0.18, 0.94), vec2(0.68, 0.94)));
    d = min(d, sdSegment2D(p, vec2(0.68, 0.94), vec2(0.92, 0.70)));
    d = min(d, sdSegment2D(p, vec2(0.92, 0.70), vec2(0.92, 0.48)));

    d = min(d, sdSegment2D(p, vec2(-1.40, 0.82), vec2(-0.46, 0.82)));
    d = min(d, sdSegment2D(p, vec2(-0.46, 0.82), vec2(-0.24, 1.04)));
    d = min(d, sdSegment2D(p, vec2(-0.24, 1.04), vec2(0.74, 1.04)));

    // Rear bus trace
    d = min(d, sdSegment2D(p, vec2(-1.40, -0.82), vec2(0.55, -0.82)));
    d = min(d, sdSegment2D(p, vec2(0.55, -0.82), vec2(0.82, -0.55)));
    d = min(d, sdSegment2D(p, vec2(0.82, -0.55), vec2(1.40, -0.55)));

    return smoothstep(0.036, 0.022, d);
}

// Organic amber rosin flux puddle radius around the solder fillet
float fluxOuterRadius(vec2 xz) {
    float ang = atan(xz.y, xz.x);
    float lobe = 0.075 * sin(ang * 2.0 + 0.6)
               + 0.055 * cos(ang * 3.0 - 1.1)
               + 0.032 * sin(ang * 5.0 + 2.3)
               + 0.020 * cos(ang * 7.0 - 0.4);
    float n = (fbm2(xz * 3.2 + vec2(2.4, -1.7)) - 0.5) * 0.08;
    float coldShrink = mix(1.0, 0.92, clamp(uOpen, 0.0, 1.0));
    return (0.64 + lobe + n) * coldShrink;
}

// ============================================================================
// Solder Fillet Profile (uOpen = 0: ideal concave SAC305 -> 1: cold joint)
// ============================================================================
float filletHeight() {
    float cold = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));
    return mix(0.49, 0.41, cold);
}

float filletRadiusAt(float u, float ang, vec3 p) {
    float cold = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));

    // Ideal capillary concave meniscus: smooth wetting from pad up the pin
    float rIdeal = PIN_R + (0.372 - PIN_R) * pow(max(1.0 - u, 0.0), 2.35);
    // Subtle organic wetting ripple around base
    float idealWave = (0.005 * sin(ang * 3.0 + 0.5) + 0.003 * cos(ang * 5.0 - 1.2)) * (1.0 - u);
    rIdeal += idealWave;

    // Cold-solder joint: poorly wetted, convex balled-up bulge, retracted at pad base
    float bulge = sin(pow(clamp(u, 0.0, 1.0), 0.72) * PI);
    float rCold = PIN_R + 0.215 * bulge + 0.075 * (1.0 - u) * smoothstep(0.0, 0.14, u);
    // Lumpy asymmetrical cold-solder lobing
    float coldLump = 0.026 * sin(ang * 2.0 - 0.7 + u * 2.2) * bulge
                   + 0.018 * cos(ang * 3.0 + 1.4 - u * 3.5) * bulge
                   + 0.014 * (fbm3(p * 7.5 + vec3(1.2, 3.4, 2.1)) - 0.5) * (0.35 + 0.65 * bulge);
    rCold += coldLump;

    return mix(rIdeal, rCold, cold);
}

// ============================================================================
// Scene SDFs (Hero Objects + Bench)
// ============================================================================
float sdPCB(vec3 p) {
    // Grounded cleanly on y = 0.0 (height PCB_H = 0.24)
    vec3 q = p - vec3(0.0, PCB_H * 0.5, 0.0);
    float bevel = 0.014;
    float d = sdRoundBox(q, vec3(PCB_HX - bevel, PCB_H * 0.5 - bevel, PCB_HZ - bevel), bevel);

    // Subtle raised copper trace relief under solder mask on top face
    if (p.y > PCB_H - 0.03 && abs(p.x) < PCB_HX && abs(p.z) < PCB_HZ) {
        float tr = pcbTraceMask(p.xz);
        d -= tr * 0.0042 * smoothstep(PCB_H - 0.025, PCB_H, p.y);
    }

    // Drilled via holes at secondary vias
    float v1 = length(p.xz - vec2(-0.88, -0.44)) - 0.035;
    float v2 = length(p.xz - vec2(0.92, 0.48)) - 0.035;
    float holes = min(v1, v2);
    d = max(d, -holes);
    return d;
}

float sdGoldPads(vec3 p) {
    // Central ENIG circular annular pad sitting slightly proud of PCB top
    float r = length(p.xz);
    vec2 qMain = vec2(r - PAD_R, abs(p.y - (PCB_H + 0.004)) - 0.005);
    float dMain = length(max(qMain, 0.0)) + min(max(qMain.x, qMain.y), 0.0) - 0.002;
    // Inner plated through-hole bore
    dMain = max(dMain, -(r - (PIN_R - 0.005)));

    // Two secondary plated vias with gold annular rings
    float r1 = length(p.xz - vec2(-0.88, -0.44));
    vec2 q1 = vec2(r1 - 0.085, abs(p.y - (PCB_H + 0.0035)) - 0.004);
    float d1 = length(max(q1, 0.0)) + min(max(q1.x, q1.y), 0.0) - 0.0015;
    d1 = max(d1, -(r1 - 0.035));

    float r2 = length(p.xz - vec2(0.92, 0.48));
    vec2 q2 = vec2(r2 - 0.085, abs(p.y - (PCB_H + 0.0035)) - 0.004);
    float d2 = length(max(q2, 0.0)) + min(max(q2.x, q2.y), 0.0) - 0.0015;
    d2 = max(d2, -(r2 - 0.035));

    return min(dMain, min(d1, d2));
}

float sdLeadPin(vec3 p) {
    // Cylindrical tinned-copper lead pin emerging from PCB through-hole
    float y0 = PCB_H - 0.02;
    float y1 = PCB_H + PIN_H;
    float r = length(p.xz);

    // Slight conical/chamfered wire-cutter bevel at the top tip
    float tipTaper = smoothstep(y1 - 0.055, y1, p.y) * 0.028;
    float dCyl = r - (PIN_R - tipTaper);
    float dY = max(y0 - p.y, p.y - y1);
    float d = length(max(vec2(dCyl, dY), 0.0)) + min(max(dCyl, dY), 0.0) - 0.004;

    // Slight diagonal flush-cutter shear plane on top face
    float shear = (p.y - (y1 - 0.012) + 0.14 * p.x) * 0.99;
    d = max(d, shear);
    return d;
}

float sdSolderFillet(vec3 p) {
    float y0 = PCB_H + 0.006;
    float hf = filletHeight();
    float y1 = y0 + hf;
    float r = length(p.xz);
    float ang = atan(p.z, p.x);

    float u = clamp((p.y - y0) / hf, 0.0, 1.0);
    float rProf = filletRadiusAt(u, ang, p);

    // Numerical slope for Lipschitz-safe revolution distance
    float du = 0.015;
    float rPrev = filletRadiusAt(max(u - du, 0.0), ang, p);
    float rNext = filletRadiusAt(min(u + du, 1.0), ang, p);
    float drdy = (rNext - rPrev) / ((min(u + du, 1.0) - max(u - du, 0.0)) * hf + 1e-4);

    float dRad = (r - rProf) / sqrt(1.0 + drdy * drdy);
    float dCap = max(y0 - p.y, p.y - y1);

    float d = length(max(vec2(dRad, dCap), 0.0)) + min(max(dRad, dCap), 0.0) - 0.005;

    // Fine granular displacement on cold solder joint
    float cold = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));
    if (cold > 0.01 && abs(d) < 0.06) {
        vec3 v = voronoi3(p * 26.0);
        float grain = (v.x - 0.35) * 0.009 * cold;
        d += grain;
    }

    return d * 0.85;
}

float sdFluxHalo(vec3 p) {
    float r = length(p.xz);
    float rOut = fluxOuterRadius(p.xz);
    float edgeDist = rOut - r;

    // Smooth dome height profile with subtle surface-tension bead near rim
    float t = clamp(edgeDist / max(rOut - 0.28, 0.1), 0.0, 1.0);
    float bead = 0.0055 * smoothstep(0.0, 0.14, t) * smoothstep(0.36, 0.12, t);
    float dome = 0.016 * smoothstep(0.0, 0.35, t) + bead;
    // Thickens slightly right where it meets the solder fillet meniscus
    dome += 0.010 * exp(-max(r - 0.36, 0.0) * 14.0);

    float baseH = PCB_H + (r < PAD_R ? 0.008 : 0.001);
    float topY = baseH + dome;

    float dRadial = r - rOut;
    float dVert = max(baseH - 0.004 - p.y, p.y - topY);
    float d = length(max(vec2(dRadial, dVert), 0.0)) + min(max(dRadial, dVert), 0.0) - 0.003;
    return d;
}

// Hero-only SDF (everything except the infinite studio bench)
float mapHero(vec3 p) {
    float d = sdPCB(p);
    d = min(d, sdGoldPads(p));
    d = min(d, sdLeadPin(p));
    d = min(d, sdSolderFillet(p));
    d = min(d, sdFluxHalo(p));
    return d;
}

// Hero SDF returning (distance, materialId)
vec2 mapHeroMat(vec3 p) {
    float dPCB = sdPCB(p);
    int matPCB = (p.y > PCB_H - 0.016) ? MAT_PCB_TOP : MAT_PCB_EDGE;
    vec2 res = vec2(dPCB, float(matPCB));

    float dGold = sdGoldPads(p);
    if (dGold < res.x) res = vec2(dGold, float(MAT_GOLD));

    float dFlux = sdFluxHalo(p);
    if (dFlux < res.x) res = vec2(dFlux, float(MAT_FLUX));

    float dSolder = sdSolderFillet(p);
    if (dSolder < res.x) res = vec2(dSolder, float(MAT_SOLDER));

    float dPin = sdLeadPin(p);
    if (dPin < res.x) res = vec2(dPin, float(MAT_PIN));

    return res;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// ============================================================================
// Normals, Soft Shadow & Ambient Occlusion
// ============================================================================
// Rule 1: Unit-weight tetrahedral normals
vec3 calcNormalHero(vec3 p, float eps) {
    const vec2 k = vec2(1., -1.);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

// Rule 3: Clean hero-only soft shadow (no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 p, vec3 N, vec3 rd, float maxT, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > maxT) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = mapScene(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.2 * occ, 0.12, 1.0);
}

// ============================================================================
// High-Contrast Studio Environment & Lighting Modes
// ============================================================================
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
};

LightRig getLightRig(int mode) {
    LightRig rig;
    if (mode == 1) {
        // Pure neutral grayscale studio lighting
        rig.keyDir  = normalize(vec3(-0.62, 0.72, 0.48));
        rig.keyCol  = vec3(3.15);
        rig.fillDir = normalize(vec3(0.75, 0.45, 0.35));
        rig.fillCol = vec3(1.15);
        rig.rimDir  = normalize(vec3(0.18, 0.52, -0.84));
        rig.rimCol  = vec3(1.75);
    } else if (mode == 2) {
        // Grazing low-angle raking light to reveal dendritic grain & weave
        rig.keyDir  = normalize(vec3(-0.92, 0.24, 0.30));
        rig.keyCol  = vec3(4.10, 3.85, 3.45);
        rig.fillDir = normalize(vec3(0.85, 0.32, 0.42));
        rig.fillCol = vec3(0.62, 0.70, 0.82);
        rig.rimDir  = normalize(vec3(0.30, 0.28, -0.91));
        rig.rimCol  = vec3(1.55, 1.60, 1.70);
    } else if (mode == 3) {
        // Backlit rim & amber rosin transmission showcase
        rig.keyDir  = normalize(vec3(-0.22, 0.42, -0.88));
        rig.keyCol  = vec3(4.35, 3.95, 3.40);
        rig.fillDir = normalize(vec3(-0.65, 0.55, 0.52));
        rig.fillCol = vec3(0.72, 0.78, 0.88);
        rig.rimDir  = normalize(vec3(0.68, 0.48, -0.55));
        rig.rimCol  = vec3(2.40, 2.25, 2.05);
    } else {
        // Mode 0: Hero studio lighting (warm-neutral softbox key + cool fill + crisp rim)
        rig.keyDir  = normalize(vec3(-0.58, 0.74, 0.46));
        rig.keyCol  = vec3(3.35, 3.22, 3.00);
        rig.fillDir = normalize(vec3(0.78, 0.42, 0.36));
        rig.fillCol = vec3(1.00, 1.12, 1.28);
        rig.rimDir  = normalize(vec3(0.22, 0.50, -0.84));
        rig.rimCol  = vec3(1.85, 1.92, 2.05);
    }
    return rig;
}

// High-contrast studio cyclorama with rectangular softboxes & dark negative-fill flags
vec3 sampleStudioEnv(vec3 rd, float rough, int mode) {
    float y = rd.y;
    float blur = mix(0.025, 0.45, rough * rough);

    // Base studio gradient (dark lower floor bounce, mid-dark studio walls)
    vec3 baseFloor = vec3(0.045, 0.048, 0.055);
    vec3 baseWall  = vec3(0.11, 0.12, 0.135);
    vec3 baseCeil  = vec3(0.22, 0.23, 0.25);

    if (mode == 1) {
        baseFloor = vec3(0.05);
        baseWall  = vec3(0.12);
        baseCeil  = vec3(0.23);
    } else if (mode == 2) {
        baseFloor = vec3(0.03, 0.032, 0.036);
        baseWall  = vec3(0.075, 0.08, 0.09);
        baseCeil  = vec3(0.14, 0.145, 0.16);
    } else if (mode == 3) {
        baseFloor = vec3(0.035, 0.038, 0.042);
        baseWall  = vec3(0.08, 0.085, 0.095);
        baseCeil  = vec3(0.16, 0.17, 0.19);
    }

    vec3 col = mix(baseFloor, baseWall, smoothstep(-0.20, 0.18, y));
    col = mix(col, baseCeil, smoothstep(0.20, 0.85, y));

    LightRig rig = getLightRig(mode);

    // Key softbox (crisp bright studio bank)
    float keyAlign = dot(rd, rig.keyDir);
    float keyBox = smoothstep(0.76 - blur * 0.45, 0.90 + blur * 0.08, keyAlign);
    // Slight softbox louver / frame edge contrast
    col += rig.keyCol * 0.82 * keyBox;

    // Overhead strip softbox (gives clean liquid highlight bands across concave solder fillet)
    vec3 topStripDir = normalize(vec3(0.05, 0.94, 0.18));
    float topStrip = smoothstep(0.84 - blur * 0.4, 0.95, dot(rd, topStripDir));
    vec3 stripTint = (mode == 1) ? vec3(1.0) : vec3(0.98, 0.99, 1.02);
    col += stripTint * 1.45 * topStrip;

    // Secondary fill softbox
    float fillBox = smoothstep(0.74 - blur * 0.45, 0.92, dot(rd, rig.fillDir));
    col += rig.fillCol * 0.65 * fillBox;

    // Rim / back strip light
    float rimBox = smoothstep(0.72 - blur * 0.4, 0.91, dot(rd, rig.rimDir));
    col += rig.rimCol * 0.78 * rimBox;

    // Dark negative-fill flags (crucial for high-contrast metallic sculpting!)
    float negFlag1 = smoothstep(0.78 - blur * 0.25, 0.92, dot(rd, normalize(vec3(0.45, 0.26, 0.85))));
    float negFlag2 = smoothstep(0.80 - blur * 0.25, 0.93, dot(rd, normalize(vec3(-0.82, 0.30, -0.48))));
    col *= (1.0 - 0.78 * negFlag1) * (1.0 - 0.72 * negFlag2);

    return max(col, vec3(0.015));
}

// ============================================================================
// GGX PBR Shading Helpers
// ============================================================================
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float rough, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.002);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL;
}

// ============================================================================
// Detailed Surface Patterns (PCB Silkscreen, FR-4 Weave, Dendritic SAC305)
// ============================================================================
float pcbSilkscreen(vec2 p) {
    float r = length(p);
    // Circular component courtyard ring around pad
    float ring = smoothstep(0.012, 0.004, abs(r - 0.56));
    // Break ring into 4 crisp technical arcs
    float ang = atan(p.y, p.x);
    float arcMask = smoothstep(0.18, 0.25, abs(sin(ang * 2.0)));
    ring *= arcMask;

    // Pin-1 indicator triangle/dot at (-0.64, 0.36)
    float dot1 = smoothstep(0.042, 0.030, length(p - vec2(-0.66, 0.36)));

    // Fine board edge alignment tick marks
    float tickX = smoothstep(0.009, 0.003, abs(fract(p.x * 4.0 + 0.5) - 0.5));
    float tickBand = smoothstep(0.025, 0.010, abs(abs(p.y) - 0.99));
    float ticks = tickX * tickBand * step(abs(p.x), 1.20);

    // Simple crisp "P1" legend strokes at (-1.05, 0.28)
    vec2 q = p - vec2(-1.08, 0.24);
    float s = 1e5;
    // 'P'
    s = min(s, sdSegment2D(q, vec2(0.0, 0.0), vec2(0.0, 0.16)));
    s = min(s, sdSegment2D(q, vec2(0.0, 0.16), vec2(0.08, 0.16)));
    s = min(s, sdSegment2D(q, vec2(0.08, 0.16), vec2(0.08, 0.085)));
    s = min(s, sdSegment2D(q, vec2(0.08, 0.085), vec2(0.0, 0.085)));
    // '1'
    s = min(s, sdSegment2D(q, vec2(0.16, 0.0), vec2(0.16, 0.16)));
    s = min(s, sdSegment2D(q, vec2(0.13, 0.13), vec2(0.16, 0.16)));
    s = min(s, sdSegment2D(q, vec2(0.13, 0.0), vec2(0.19, 0.0)));
    float legend = smoothstep(0.013, 0.006, s);

    return clamp(max(max(ring, dot1), max(ticks, legend)), 0.0, 1.0);
}

// Compute underlying substrate color & roughness (used both directly and under translucent flux)
void evalPCBSubstrate(vec2 xz, out vec3 albedo, out float metallic, out float rough, out vec3 F0, out vec2 microGrad) {
    float r = length(xz);
    float r1 = length(xz - vec2(-0.88, -0.44));
    float r2 = length(xz - vec2(0.92, 0.48));
    bool onGold = (r < PAD_R) || (r1 < 0.085) || (r2 < 0.085);

    if (onGold) {
        // ENIG immersion gold pad
        float radial = noise2(vec2(atan(xz.y, xz.x) * 18.0, r * 65.0));
        float fine = noise2(xz * 120.0);
        albedo = vec3(0.95, 0.76, 0.30) * (0.94 + 0.10 * radial);
        // Subtle heat/flux tint very close to solder boundary
        float heatRing = exp(-max(r - 0.36, 0.0) * 18.0);
        albedo = mix(albedo, vec3(0.84, 0.62, 0.24), heatRing * 0.28);
        metallic = 1.0;
        F0 = albedo;
        rough = mix(0.18, 0.27, 0.6 * radial + 0.4 * fine);
        microGrad = vec2(radial - 0.5, fine - 0.5) * 0.025;
    } else {
        // Emerald green solder mask over woven FR-4 fiberglass + copper traces
        float wx = sin(xz.x * 54.0);
        float wz = sin(xz.y * 54.0);
        float weave = 0.5 + 0.5 * (wx * wz);
        float tr = pcbTraceMask(xz);
        float maskClearance = smoothstep(PAD_R + 0.032, PAD_R + 0.008, r);

        vec3 deepEmerald  = vec3(0.018, 0.145, 0.068);
        vec3 lightEmerald = vec3(0.042, 0.235, 0.105);
        vec3 traceEmerald = vec3(0.075, 0.340, 0.135);

        vec3 baseGreen = mix(deepEmerald, lightEmerald, weave * 0.75 + 0.15 * fbm2(xz * 8.0));
        baseGreen = mix(baseGreen, traceEmerald, tr * 0.85);
        // Slightly darker solder-mask dam around pad edge
        baseGreen *= (1.0 - 0.32 * maskClearance);

        float silk = pcbSilkscreen(xz);
        albedo = mix(baseGreen, vec3(0.86, 0.87, 0.84), silk);
        metallic = 0.0;
        F0 = vec3(0.042);
        rough = mix(0.17 + 0.06 * (1.0 - weave), 0.54, silk);
        microGrad = vec2(cos(xz.x * 54.0) * wz, wx * cos(xz.y * 54.0)) * 0.022 * (1.0 - silk);
    }
}

// ============================================================================
// Main Shading Function
// ============================================================================
vec3 shadeSurface(vec3 p, vec3 N, vec3 V, int matId, bool isBench) {
    LightRig rig = getLightRig(uLightMode);
    float cold = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));

    vec3 albedo = vec3(0.5);
    float metallic = 0.0;
    float rough = 0.4;
    vec3 F0 = vec3(0.04);
    vec3 Nmod = N;

    if (isBench || matId == MAT_BENCH) {
        // Matte dark slate-charcoal ESD studio bench
        float g1 = noise2(p.xz * 28.0);
        float g2 = fbm2(p.xz * 4.5);
        float radFade = smoothstep(5.5, 0.8, length(p.xz));
        albedo = mix(vec3(0.036, 0.039, 0.045), vec3(0.062, 0.066, 0.074), radFade * 0.65 + g2 * 0.35);
        if (uLightMode == 1) albedo = vec3(dot(albedo, vec3(0.333)));
        metallic = 0.0;
        F0 = vec3(0.035);
        rough = 0.38 + 0.10 * g1;
        Nmod = normalize(N + vec3((g1 - 0.5) * 0.018, 0.0, (noise2(p.xz * 28.0 + 7.1) - 0.5) * 0.018));
    } else if (matId == MAT_PCB_EDGE) {
        // Cut FR-4 fiberglass laminate edge
        float ply = sin(p.y * 165.0) * 0.5 + 0.5;
        float fib = fbm2(vec2(p.x + p.z, p.y) * 24.0);
        albedo = mix(vec3(0.34, 0.36, 0.25), vec3(0.49, 0.51, 0.37), 0.55 * ply + 0.45 * fib);
        metallic = 0.0;
        F0 = vec3(0.04);
        rough = 0.68 + 0.10 * fib;
    } else if (matId == MAT_PCB_TOP || matId == MAT_GOLD) {
        vec2 mg;
        evalPCBSubstrate(p.xz, albedo, metallic, rough, F0, mg);
        Nmod = normalize(N + vec3(mg.x, 0.0, mg.y));
    } else if (matId == MAT_PIN) {
        // Tinned-copper component lead pin with axial drawing striations
        float ang = atan(p.z, p.x);
        float stria = noise2(vec2(ang * 24.0, p.y * 4.5));
        float micro = noise2(vec2(ang * 58.0, p.y * 16.0));
        // Exposed warm copper core on the flush-cut top shear bevel
        float isCutTip = smoothstep(PCB_H + PIN_H - 0.022, PCB_H + PIN_H - 0.008, p.y) * smoothstep(0.55, 0.85, N.y);
        vec3 tinF0 = vec3(0.84, 0.85, 0.87) * (0.94 + 0.08 * stria);
        vec3 cuF0  = vec3(0.93, 0.59, 0.42);
        albedo = mix(tinF0, cuF0, isCutTip);
        metallic = 1.0;
        F0 = albedo;
        rough = mix(0.15 + 0.09 * stria + 0.04 * micro, 0.24, isCutTip);

        // Axial normal perturbation from wire drawing
        vec3 tangent = normalize(vec3(-p.z, 0.0, p.x) + 1e-4);
        Nmod = normalize(N + tangent * (stria - 0.5) * 0.055 * (1.0 - isCutTip));
    } else if (matId == MAT_SOLDER) {
        // SAC305 Lead-Free Solder Fillet (Sn96.5 Ag3.0 Cu0.5)
        // Multi-scale dendritic solidification crystals + interdendritic boundaries
        vec3 vCoarse = voronoi3(p * 24.0);
        vec3 vFine   = voronoi3(p * 64.0 + vec3(vCoarse.z * 3.1));

        // Dendritic fern-like micro-striation oriented per crystal grain
        float cellAng = vCoarse.z * TAU;
        vec2 dDir = vec2(cos(cellAng), sin(cellAng));
        float dendrite = sin(dot(p.xz * 120.0, dDir) + p.y * 95.0 + vFine.x * 6.0) * 0.5 + 0.5;
        float grainEdge = smoothstep(0.08, 0.0, vCoarse.y);

        // Ideal SAC305: bright satin-pewter metallic with subtle dendritic relief
        // Cold solder (uOpen -> 1): dull oxidized frosty gray, heavy granular crystal roughness
        vec3 idealF0 = vec3(0.77, 0.78, 0.80) * (0.94 + 0.08 * vCoarse.z - 0.07 * grainEdge);
        vec3 coldF0  = vec3(0.54, 0.55, 0.56) * (0.86 + 0.16 * vFine.x - 0.16 * grainEdge);

        albedo = mix(idealF0, coldF0, cold);
        metallic = mix(0.98, 0.78, cold);
        F0 = mix(albedo, vec3(0.56, 0.57, 0.58), cold * 0.25);

        float idealRough = 0.15 + 0.09 * grainEdge + 0.05 * dendrite + 0.04 * vFine.x;
        float coldRough  = 0.46 + 0.24 * grainEdge + 0.14 * (1.0 - vFine.x) + 0.08 * dendrite;
        rough = mix(idealRough, coldRough, cold);

        // Micro-normal perturbation for dendritic crystal facets
        vec3 cellTilt = (hash33(floor(p * 24.0) + vCoarse.z * 11.0) - 0.5);
        vec3 fineTilt = (hash33(floor(p * 64.0) + vFine.z * 17.0) - 0.5);
        float bumpAmp = mix(0.055, 0.28, cold);
        Nmod = normalize(N + (cellTilt * 0.65 + fineTilt * 0.35) * bumpAmp);
    } else if (matId == MAT_FLUX) {
        // Translucent Glossy Amber Rosin Flux Halo (clearcoat + Beer-Lambert refraction)
        float r = length(p.xz);
        float rOut = fluxOuterRadius(p.xz);
        float edgeT = clamp((rOut - r) / max(rOut - 0.30, 0.1), 0.0, 1.0);

        // Slight organic surface ripples & tiny micro-bubbles
        float ripple = fbm2(p.xz * 22.0);
        float bubble = smoothstep(0.86, 0.94, noise2(p.xz * 65.0));
        Nmod = normalize(N + vec3((ripple - 0.5) * 0.03, 0.0, (noise2(p.xz * 22.0 + 5.3) - 0.5) * 0.03));

        // Refract into rosin (IOR 1.54) to sample underlying gold pad / emerald PCB
        vec3 refrDir = refract(-V, Nmod, 1.0 / 1.54);
        float layerThick = (0.015 * smoothstep(0.0, 0.35, edgeT) + 0.012 * exp(-max(r - 0.36, 0.0) * 12.0));
        float pathLen = layerThick / max(abs(refrDir.y), 0.22);
        vec2 subXZ = p.xz + refrDir.xz * pathLen * 0.45;

        vec3 subAlb, subF0;
        float subMet, subRough;
        vec2 subMG;
        evalPCBSubstrate(subXZ, subAlb, subMet, subRough, subF0, subMG);
        vec3 subN = normalize(vec3(subMG.x, 1.0, subMG.y));

        // Shade underlying substrate
        float shKey = calcSoftShadow(p, N, rig.keyDir, 3.0, 14.0);
        float ao = calcAO(p, N);
        vec3 subCol = vec3(0.0);
        subCol += evalDirectLight(subN, V, rig.keyDir, rig.keyCol, subAlb, subMet, subRough, subF0) * shKey;
        subCol += evalDirectLight(subN, V, rig.fillDir, rig.fillCol, subAlb, subMet, subRough, subF0) * (0.4 + 0.6 * ao);
        subCol += evalDirectLight(subN, V, rig.rimDir, rig.rimCol, subAlb, subMet, subRough, subF0) * (0.3 + 0.7 * ao);
        vec3 subEnvDiff = sampleStudioEnv(subN, 0.95, uLightMode);
        vec3 subEnvSpec = sampleStudioEnv(reflect(-V, subN), subRough, uLightMode);
        vec3 subFres = F_Schlick(max(dot(subN, V), 0.0), subF0);
        subCol += (subEnvDiff * subAlb * (1.0 - subMet) * 0.32 + subEnvSpec * subFres * 0.85) * ao;

        // Beer-Lambert warm honey-amber rosin absorption (darkens/chars slightly when cold-soldered)
        vec3 sigmaAmber = mix(vec3(10.0, 26.0, 82.0), vec3(18.0, 42.0, 105.0), cold);
        vec3 transmittance = exp(-sigmaAmber * pathLen * 1.45);
        // Subtle warm internal scatter / backlit amber glow in thick rosin meniscus
        float backAlign = pow(clamp(dot(V, -rig.keyDir), 0.0, 1.0), 2.5);
        float rimAlign  = pow(clamp(dot(V, -rig.rimDir), 0.0, 1.0), 2.5);
        vec3 amberGlow  = vec3(0.85, 0.42, 0.06) * (0.14 + 0.45 * backAlign + 0.35 * rimAlign) * smoothstep(0.0, 0.025, layerThick);
        if (uLightMode == 3) amberGlow *= 2.4;

        vec3 underLayer = subCol * transmittance + amberGlow * (1.0 - transmittance.b) * (0.4 + 0.6 * shKey);
        underLayer = mix(underLayer, vec3(0.65, 0.38, 0.12), bubble * 0.25);

        // Top glassy rosin specular reflection (IOR 1.54 -> F0 = 0.045)
        float fluxRough = mix(0.045, 0.14, cold) + 0.02 * ripple;
        vec3 F = F_Schlick(max(dot(Nmod, V), 0.0), vec3(0.045));
        vec3 specDirect = vec3(0.0);
        specDirect += evalDirectLight(Nmod, V, rig.keyDir, rig.keyCol, vec3(0.0), 0.0, fluxRough, vec3(0.045)) * shKey;
        specDirect += evalDirectLight(Nmod, V, rig.fillDir, rig.fillCol, vec3(0.0), 0.0, fluxRough, vec3(0.045));
        specDirect += evalDirectLight(Nmod, V, rig.rimDir, rig.rimCol, vec3(0.0), 0.0, fluxRough, vec3(0.045));
        vec3 specEnv = sampleStudioEnv(reflect(-V, Nmod), fluxRough, uLightMode) * F * (0.55 + 0.45 * ao);

        return underLayer * (1.0 - F) + specDirect + specEnv;
    }

    // Standard PBR evaluation for non-flux materials
    float shKey = calcSoftShadow(p, N, rig.keyDir, 3.8, 14.0);
    float shRim = calcSoftShadow(p, N, rig.rimDir, 3.2, 10.0);
    float ao = calcAO(p, N);

    vec3 col = vec3(0.0);
    col += evalDirectLight(Nmod, V, rig.keyDir, rig.keyCol, albedo, metallic, rough, F0) * shKey;
    col += evalDirectLight(Nmod, V, rig.fillDir, rig.fillCol, albedo, metallic, rough, F0) * (0.35 + 0.65 * ao);
    col += evalDirectLight(Nmod, V, rig.rimDir, rig.rimCol, albedo, metallic, rough, F0) * mix(0.25, 1.0, shRim);

    // Studio IBL diffuse & specular
    vec3 R = reflect(-V, Nmod);
    float NoV = max(dot(Nmod, V), 0.0);
    vec3 F_env = F_Schlick(NoV, F0);
    vec3 kD = (1.0 - F_env) * (1.0 - metallic);

    vec3 envDiff = sampleStudioEnv(Nmod, 0.96, uLightMode);
    vec3 envSpec = sampleStudioEnv(R, rough, uLightMode);

    // Subtle specular AO for metals so crevices stay rich and grounded
    float specAO = clamp(pow(NoV + ao, exp2(-16.0 * rough - 1.0)) - 1.0 + ao, 0.15, 1.0);
    col += kD * albedo * envDiff * 0.34 * ao;
    col += envSpec * F_env * mix(0.95, 0.55, rough) * specAO;

    // Subtle warm gold/emerald bounce onto the lower concave solder fillet
    if (matId == MAT_SOLDER) {
        float bounceMask = smoothstep(PCB_H + 0.24, PCB_H + 0.02, p.y) * max(-Nmod.y * 0.5 + 0.5, 0.0);
        vec3 padBounce = mix(vec3(0.22, 0.16, 0.05), vec3(0.08, 0.08, 0.08), float(uLightMode == 1));
        col += padBounce * albedo * bounceMask * 0.22 * ao;
    }

    return col;
}

// ============================================================================
// Tone Mapping (ACES Filmic) & Raymarching
// ============================================================================
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup: Mode 0 = hero 3/4 view, Mode 1 = ~2.5x macro close-up
    float orbit = 0.54 + 0.16 * sin(uTime * 0.28);
    vec3 ta, ro;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x tight macro focused on solder fillet, dendritic grain, pin & flux halo
        ta = vec3(0.03, 0.41, 0.0);
        float dist = 1.32;
        ro = ta + vec3(sin(orbit) * dist, 0.62, cos(orbit) * dist);
        focal = 1.95;
    } else {
        // Hero 3/4 studio macro framing the grounded PCB coupon + fillet + pin
        ta = vec3(0.0, 0.38, 0.02);
        float dist = 3.10;
        ro = ta + vec3(sin(orbit) * dist, 1.62, cos(orbit) * dist);
        focal = 1.78;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;

    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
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
        float dHero = mapHero(p);
        // Rule 2: Explicit bench identification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N;
        int matId;
        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
            matId = MAT_BENCH;
        } else {
            float eps = mix(0.0008, 0.0004, float(uCamMode == 1));
            N = calcNormalHero(p, eps);
            matId = int(mapHeroMat(p).y + 0.5);
        }

        col = shadeSurface(p, N, -rd, matId, isBench);

        // Gentle studio distance mist on far bench horizon
        if (isBench) {
            float fog = 1.0 - exp(-0.0045 * t * t);
            vec3 bgCol = sampleStudioEnv(rd, 0.55, uLightMode) * 0.45;
            col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
        }
    } else {
        // Soft studio backdrop
        col = sampleStudioEnv(rd, 0.65, uLightMode) * 0.42;
    }

    // Exposure + ACES Filmic Tone Mapping (calibrated for lum 12-245, 0% black/clipped)
    float exposure = (uLightMode == 2) ? 1.02 : ((uLightMode == 3) ? 0.92 : 0.98);
    col = acesToneMap(col * exposure) * 0.88;

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    // Mode 1: pure neutral grayscale output
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Subtle 1-LSB triangular dither to prevent gradient banding
    float dither = (hash12(gl_FragCoord.xy) - 0.5) / 255.0;
    col = clamp(col + dither, 0.0, 1.0);

    fragColor = vec4(col, 1.0);
}
