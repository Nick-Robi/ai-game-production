#version 300 es
// Goosebumps (cutis anserina / piloerection) on a curved forearm skin specimen.
// WebGL2 / GLSL ES 3.00 standalone procedural study.
// uOpen (0..1) drives piloerection from flat resting skin to pronounced follicular domes with erect vellus hairs.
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

const float MAT_SKIN = 1.0;
const float MAT_HAIR = 2.0;

// Forearm arch geometry constants
const float R_ARM = 2.60;
const float ARM_CY = -2.05; // Crown height at x=0 is R_ARM + ARM_CY = 0.55
const float HEX_SCALE = 5.6;

// --- Math & Hash Utilities (NaN-proof) ---

float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
float safePow(float x, float y) { return pow(max(x, 1e-6), y); }

vec3 safeNorm(vec3 v) {
    return v * inversesqrt(max(dot(v, v), 1e-12));
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

vec4 hash42(vec2 p) {
    vec4 p4 = fract(vec4(p.xyxy) * vec4(0.1031, 0.1030, 0.0973, 0.1099));
    p4 += dot(p4, p4.wzxy + 33.33);
    return fract((p4.xxyz + p4.yzzw) * p4.zywx);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.52;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = rot * p * 2.03 + vec2(9.7, 5.3);
        a *= 0.48;
    }
    return v;
}

float phaseNoise(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0 - 0.5;
}

float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Tapered 3D capsule segment SDF from a (radius ra) to b (radius rb)
float sdTaperedSeg(vec3 p, vec3 a, vec3 b, float ra, float rb, out float tOut) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float baba = max(dot(ba, ba), 1e-8);
    float t = sat(dot(pa, ba) / baba);
    tOut = t;
    float r = mix(ra, rb, t);
    return length(pa - ba * t) - r;
}

// --- Curved Forearm Coordinate Mapping ---

// Map world point p to local forearm surface coordinates:
// u = circumferential arc length, v = longitudinal forearm axis, h = radial height above base epidermis
vec3 worldToSkin(vec3 p) {
    float dy = max(p.y - ARM_CY, 0.25);
    float u = R_ARM * atan(p.x, dy);
    float v = p.z;
    float h = sqrt(p.x * p.x + dy * dy) - R_ARM;
    return vec3(u, v, h);
}

// Specimen footprint signed distance in (u, v)
float specimenPlanSD(vec2 uv) {
    return sdRoundBox2(uv, vec2(0.96, 0.78), 0.16);
}

// Hexagonal lattice helpers (axial basis e1=(1,0), e2=(0.5, sqrt(3)/2))
vec2 hexCellToUV(vec2 cell, vec4 rnd) {
    vec2 center = vec2(cell.x + 0.5 * cell.y, 0.8660254 * cell.y);
    vec2 jitter = (rnd.xy - 0.5) * 0.44;
    return (center + jitter) / HEX_SCALE;
}

vec2 uvToBaseHexCell(vec2 uv) {
    vec2 q = uv * HEX_SCALE;
    float gy = q.y * 1.1547005; // 1 / (sqrt(3)/2)
    float gx = q.x - 0.5 * gy;
    return floor(vec2(gx, gy) + 0.5);
}

vec2 hexNeighborOffset(int idx) {
    // Center-first order for tight early pruning
    if (idx == 0) return vec2(0.0, 0.0);
    if (idx == 1) return vec2(1.0, 0.0);
    if (idx == 2) return vec2(-1.0, 0.0);
    if (idx == 3) return vec2(0.0, 1.0);
    if (idx == 4) return vec2(0.0, -1.0);
    if (idx == 5) return vec2(1.0, -1.0);
    return vec2(-1.0, 1.0);
}

// Local piloerection level for a given follicle
float folliclePilo(vec4 rnd) {
    float p = sat(uOpen);
    float staged = sat((p - 0.14 * rnd.y) / 0.86);
    return mix(p, staged, 0.42);
}

// Follicular dome height contribution + collar dimple + pore ostium at (u, v)
void evalFollicleField(vec2 uv, float edgeMask, out float hOut, out float domeApexOut, out float collarOut, out float poreOut) {
    vec2 baseCell = uvToBaseHexCell(uv);
    float hSum = 0.0;
    float apexMax = 0.0;
    float collarMax = 0.0;
    float poreMax = 0.0;

    for (int i = 0; i < 7; i++) {
        vec2 cell = baseCell + hexNeighborOffset(i);
        vec4 rnd = hash42(cell);
        vec2 site = hexCellToUV(cell, rnd);

        // Fade follicles cleanly near specimen cut edges
        float sEdge = smoothstep(-0.02, -0.17, specimenPlanSD(site));
        if (sEdge <= 0.001) continue;

        vec2 d = uv - site;
        float r2 = dot(d, d);
        if (r2 > 0.024) continue; // Exact support cutoff (> 3.2 * sigma)

        float lp = folliclePilo(rnd);
        float sz = 0.86 + 0.28 * rnd.x;
        float sigma = mix(0.033, 0.047, lp) * sz;
        float invS2 = 1.0 / max(sigma * sigma, 1e-6);

        // Raised arrector pili follicular dome
        float gDome = exp(-r2 * invS2);
        float hDome = mix(0.011, 0.059, lp) * sz * sEdge;

        // Subtle depressed contraction collar ring around the dome base during piloerection
        float r = sqrt(max(r2, 1e-8));
        float gCollar = exp(-sq((r - 1.52 * sigma) / (0.50 * sigma)));
        float hCollar = -0.011 * lp * sEdge * gCollar;

        // Tiny follicular pore ostium at dome center
        float gPore = exp(-r2 / (0.011 * 0.011));
        float hPore = -0.0052 * sEdge * gPore;

        hSum += hDome * gDome + hCollar + hPore;
        apexMax = max(apexMax, gDome * lp * sEdge);
        collarMax = max(collarMax, gCollar * lp * sEdge);
        poreMax = max(poreMax, gPore * sEdge);
    }

    hOut = hSum * edgeMask;
    domeApexOut = sat(apexMax * edgeMask);
    collarOut = sat(collarMax * edgeMask);
    poreOut = sat(poreMax * edgeMask);
}

// Distance-only skin height (fast path for marching)
float evalFollicleHeight(vec2 uv, float edgeMask) {
    float hOut, a, c, pr;
    evalFollicleField(uv, edgeMask, hOut, a, c, pr);
    return hOut;
}

// 3D curved tapered vellus hair shafts anchored in each follicular dome
float evalHairsDist(vec3 uvh, float planSD, float dBest, out float hairTOut) {
    hairTOut = 0.0;
    // Exact conservative shell lower bound: only prune when strictly >= dBest (zero shadow discontinuities)
    float hairLB = max(max(planSD - 0.16, uvh.z - 0.27), -0.04 - uvh.z);
    if (hairLB >= dBest) {
        return dBest;
    }

    vec2 baseCell = uvToBaseHexCell(uvh.xy);
    float dMin = dBest;
    float tBest = 0.0;

    for (int i = 0; i < 7; i++) {
        vec2 cell = baseCell + hexNeighborOffset(i);
        vec4 rnd = hash42(cell);
        vec2 site = hexCellToUV(cell, rnd);

        float sEdge = smoothstep(-0.04, -0.18, specimenPlanSD(site));
        if (sEdge <= 0.05) continue;

        // Quick horizontal distance prune
        vec2 dHoriz = uvh.xy - site;
        if (dot(dHoriz, dHoriz) > 0.075) continue;

        float lp = folliclePilo(rnd);
        float sz = 0.86 + 0.28 * rnd.x;
        float hRoot = mix(0.011, 0.059, lp) * sz * sEdge - 0.006;

        // Natural forearm hair flow direction + per-follicle organic angle jitter
        float az = 1.16 + (rnd.z - 0.5) * 0.42;
        vec2 dirUV = vec2(cos(az), sin(az));

        // Piloerection lifts hair from ~17 deg (flat resting) to ~71 deg (erect)
        float sway = (uTime > 0.0001) ? 0.028 * sin(uTime * 1.7 + rnd.w * 6.283) * (0.25 + 0.75 * lp) : 0.0;
        float elev = mix(0.30, 1.24, lp) + (rnd.w - 0.5) * 0.10 + sway;
        float cosE = cos(elev);
        float sinE = sin(elev);

        float hairLen = (0.165 + 0.055 * rnd.w) * (0.75 + 0.25 * sEdge);

        // 2-segment gently curved vellus shaft (slight natural tip droop)
        vec3 p0 = vec3(site, hRoot);
        vec3 dir1 = vec3(dirUV * cosE, sinE);
        vec3 p1 = p0 + dir1 * (hairLen * 0.52);

        float elevTip = max(elev - 0.16, 0.12);
        vec3 dir2 = vec3(dirUV * cos(elevTip), sin(elevTip));
        vec3 p2 = p1 + dir2 * (hairLen * 0.48);

        float t1, t2;
        float d1 = sdTaperedSeg(uvh, p0, p1, 0.0045, 0.0029, t1);
        float d2 = sdTaperedSeg(uvh, p1, p2, 0.0029, 0.0013, t2);

        if (d1 < dMin) {
            dMin = d1;
            tBest = t1 * 0.52;
        }
        if (d2 < dMin) {
            dMin = d2;
            tBest = 0.52 + t2 * 0.48;
        }
    }

    hairTOut = tBest;
    return dMin;
}

// Skin specimen body SDF
float sdSkinSpecimen(vec3 p, vec3 uvh, float planSD) {
    // Low-frequency organic forearm musculature undulation
    float macroWave = 0.010 * sin(uvh.x * 2.4 + 0.4) * cos(uvh.y * 2.1 - 0.3);
    // Smooth edgeMask is identically 0 for planSD >= 0.01 (C2-continuous everywhere, no uvh.z jump)
    float edgeMask = smoothstep(0.01, -0.14, planSD);

    float hFoll = 0.0;
    if (edgeMask > 0.0001) {
        hFoll = evalFollicleHeight(uvh.xy, edgeMask);
    }

    // Top epidermis surface with conservative Lipschitz scaling for steep goosebump domes
    float dTop = (uvh.z - (macroWave + hFoll)) * 0.62;
    // Softly beveled specimen perimeter & flat bench contact at y = 0
    float dSide = planSD;
    float dSlab = smax(dSide, dTop, 0.048);
    float dBottom = -p.y;
    return smax(dSlab, dBottom, 0.024);
}

// Distance-only SDF for fast raymarching, shadows, and AO
float mapDist(vec3 p) {
    vec3 uvh = worldToSkin(p);
    float planSD = specimenPlanSD(uvh.xy);
    float dSkin = sdSkinSpecimen(p, uvh, planSD);
    float hairT;
    return evalHairsDist(uvh, planSD, dSkin, hairT);
}

// Material + hair parameter query evaluated once at hit point
void mapShadeInfo(vec3 p, out float matId, out float hairT) {
    vec3 uvh = worldToSkin(p);
    float planSD = specimenPlanSD(uvh.xy);
    float dSkin = sdSkinSpecimen(p, uvh, planSD);
    float dHair = evalHairsDist(uvh, planSD, 1e3, hairT);
    matId = (dHair <= dSkin + 0.0008) ? MAT_HAIR : MAT_SKIN;
}

// --- Raymarching, Normals, Shadows, AO ---

vec3 calcNormal(vec3 p) {
    const vec2 e = vec2(0.00075, -0.00075);
    return safeNorm(
        e.xyy * mapDist(p + e.xyy) +
        e.yyx * mapDist(p + e.yyx) +
        e.yxy * mapDist(p + e.yxy) +
        e.xxx * mapDist(p + e.xxx)
    );
}

float traceSpecimen(vec3 ro, vec3 rd, float tMax) {
    // Bounding sphere around curved forearm patch centered at (0, 0.36, 0), radius 1.48
    vec3 oc = ro - vec3(0.0, 0.36, 0.0);
    float b = dot(oc, rd);
    float c = dot(oc, oc) - 1.48 * 1.48;
    float disc = b * b - c;
    if (disc < 0.0) return -1.0;
    float sqD = sqrt(max(disc, 0.0));
    float t = max(0.002, -b - sqD);
    float tEnd = min(tMax, -b + sqD);
    if (t > tEnd) return -1.0;

    for (int i = 0; i < 185; i++) {
        float d = mapDist(ro + rd * t);
        if (d < 0.00038) return t;
        t += max(0.00030, d * 0.78);
        if (t > tEnd) break;
    }
    return -1.0;
}

float softShadow(vec3 p, vec3 l, float kSoft) {
    float res = 1.0;
    float t = 0.009;
    for (int i = 0; i < 42; i++) {
        float d = mapDist(p + l * t);
        res = min(res, clamp(kSoft * d / max(t, 0.004), 0.04, 1.0));
        if (res < 0.05) break;
        t += clamp(d * 0.78, 0.005, 0.14);
        if (t > 2.2) break;
    }
    return sat(res);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float weight = 0.58;
    for (int i = 1; i <= 4; i++) {
        float h = 0.012 * float(i * i);
        float d = mapDist(p + n * h);
        occ += max(0.0, h - d) * weight / max(h, 1e-4);
        weight *= 0.56;
    }
    return clamp(1.0 - 0.74 * occ, 0.14, 1.0);
}

// --- Studio Lighting & Environment ---

struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float envScale;
    float ambScale;
    float shadowK;
    float sssBoost;
};

LightRig getLightRig(vec3 p) {
    LightRig r;
    if (uLightMode == 1) {
        // Neutral-light grayscale
        r.keyDir = safeNorm(vec3(-2.5, 4.0, 1.8) - p * 0.18);
        r.keyCol = vec3(0.92);
        r.fillDir = safeNorm(vec3(2.8, 2.1, 0.8) - p * 0.15);
        r.fillCol = vec3(0.28);
        r.rimDir = safeNorm(vec3(0.3, 1.6, -3.2) - p * 0.12);
        r.rimCol = vec3(0.26);
        r.envScale = 0.65;
        r.ambScale = 0.18;
        r.shadowK = 7.0;
        r.sssBoost = 0.0;
    } else if (uLightMode == 2) {
        // Grazing raking light throwing follicular domes, hairs, and skin furrows into crisp relief
        r.keyDir = safeNorm(vec3(-4.6, 0.68, 0.85) - p * 0.08);
        r.keyCol = vec3(2.05, 1.88, 1.68);
        r.fillDir = safeNorm(vec3(2.5, 1.3, 1.6) - p * 0.10);
        r.fillCol = vec3(0.17, 0.23, 0.31);
        r.rimDir = safeNorm(vec3(1.5, 0.55, -2.8) - p * 0.10);
        r.rimCol = vec3(0.40, 0.44, 0.50);
        r.envScale = 0.48;
        r.ambScale = 0.15;
        r.shadowK = 11.5;
        r.sssBoost = 0.78;
    } else if (uLightMode == 3) {
        // Backlit / rim light illuminating translucent vellus hairs & goosebump dome rims
        r.keyDir = safeNorm(vec3(-0.7, 1.15, -3.6) - p * 0.10);
        r.keyCol = vec3(2.15, 1.84, 1.48);
        r.fillDir = safeNorm(vec3(-2.2, 2.4, 2.2) - p * 0.12);
        r.fillCol = vec3(0.24, 0.30, 0.38);
        r.rimDir = safeNorm(vec3(1.6, 0.90, -2.9) - p * 0.10);
        r.rimCol = vec3(1.42, 1.25, 1.05);
        r.envScale = 0.58;
        r.ambScale = 0.16;
        r.shadowK = 8.5;
        r.sssBoost = 2.30;
    } else {
        // Mode 0: Studio hero lighting (sculptural studio contrast)
        r.keyDir = safeNorm(vec3(-2.6, 3.6, 1.8) - p * 0.20);
        r.keyCol = vec3(1.00, 0.94, 0.87);
        r.fillDir = safeNorm(vec3(2.8, 2.0, 0.5) - p * 0.16);
        r.fillCol = vec3(0.24, 0.31, 0.40);
        r.rimDir = safeNorm(vec3(0.4, 1.5, -3.3) - p * 0.14);
        r.rimCol = vec3(0.56, 0.51, 0.45);
        r.envScale = 0.76;
        r.ambScale = 0.15;
        r.shadowK = 7.5;
        r.sssBoost = 1.0;
    }
    return r;
}

vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 baseSky = mix(vec3(0.036, 0.041, 0.052), vec3(0.23, 0.27, 0.32), smoothstep(-0.22, 0.78, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.16, a.y);
    float blur = 0.08 + rough * 0.86;

    float keyBox = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.60) - 0.58, abs(uv.y + 0.30) - 0.78));
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.24) - 0.17, abs(uv.y - 0.20) - 1.48));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.58) - 0.24, abs(uv.x) - 1.65));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float vertBank = exp(-sq((az + 0.90) / (0.10 + rough * 0.50)))
                   * smoothstep(-0.55, -0.12, a.y) * (1.0 - smoothstep(0.42, 0.82, a.y));
    float rimBank = exp(-sq((az - 2.38) / (0.18 + rough * 0.55)))
                  * smoothstep(-0.20, 0.02, a.y) * (1.0 - smoothstep(0.48, 0.84, a.y));

    vec3 col = baseSky + vec3(1.50, 1.58, 1.68) * vertBank + vec3(1.15, 0.96, 0.80) * rimBank;
    col = col * (1.0 - 0.80 * negFlag * above)
        + above * (vec3(1.80, 1.72, 1.60) * keyBox + vec3(1.24, 1.48, 1.82) * sideStrip);

    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    } else if (uLightMode == 2) {
        col *= 0.42;
    } else if (uLightMode == 3) {
        col = col * 0.40 + vec3(1.45, 1.18, 0.90) * exp(-sq((az + 1.57) / (0.28 + rough * 0.6))) * smoothstep(-0.1, 0.35, a.y);
    }
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.015);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.006, pow(max(rough, 0.05), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    float vis = ndl / (4.0 * (ndl + 0.15) * (ndv + 0.15));
    return min(4.0, d * vis);
}

// --- Tier 3: fwidth-Filtered Polygonal Epidermal Micro-Furrows (Sulci Cutis) ---

vec3 perturbForearmSkinNormal(vec2 uv, vec3 n, float domeApex, float topMask, out float furrowMask) {
    // Three intersecting epidermal furrow families forming authentic triangular/rhomboidal micro-relief
    float warp = 0.26 * noise2(uv * 9.5 + vec2(2.3, -1.7));
    float u1 = (uv.x * 0.86 + uv.y * 0.51) * 34.0 + warp;
    float u2 = (uv.x * 0.86 - uv.y * 0.51) * 31.0 - warp * 0.8;
    float u3 = (uv.x * 0.22 + uv.y * 0.97) * 26.0 + warp * 0.6;

    float fw = max(fwidth(u1), max(fwidth(u2), fwidth(u3)));
    float atten = (1.0 - smoothstep(0.26, 1.05, fw)) * topMask;

    // Taut stretching over raised goosebump domes reduces furrow depth at the apex
    float stretch = 1.0 - 0.58 * domeApex;

    float ph1 = u1 * 2.0 * PI;
    float ph2 = u2 * 2.0 * PI;
    float ph3 = u3 * 2.0 * PI;

    float c1 = 0.5 + 0.5 * cos(ph1);
    float c2 = 0.5 + 0.5 * cos(ph2);
    float c3 = 0.5 + 0.5 * cos(ph3);

    float g1 = pow(max(c1, 1e-4), 4.5);
    float g2 = pow(max(c2, 1e-4), 4.5);
    float g3 = pow(max(c3, 1e-4), 5.0);
    furrowMask = sat(max(max(g1, g2), 0.72 * g3) * atten * stretch);

    float d1 = -sin(ph1) * pow(max(c1, 1e-4), 3.5);
    float d2 = -sin(ph2) * pow(max(c2, 1e-4), 3.5);
    float d3 = -sin(ph3) * pow(max(c3, 1e-4), 4.0);

    vec2 gradUV = (vec2(0.86, 0.51) * d1 + vec2(0.86, -0.51) * d2 + vec2(0.22, 0.97) * 0.65 * d3)
                * (0.072 * atten * stretch);

    vec3 tU = safeNorm(cross(vec3(0.0, 0.0, 1.0), n));
    vec3 tV = safeNorm(cross(n, tU));
    return safeNorm(n - tU * gradUV.x - tV * gradUV.y);
}

// --- Physically Based Shading ---

vec3 shadeSpecimen(vec3 p, vec3 nGeom, vec3 rd, float matId, float hairT) {
    vec3 v = -rd;
    LightRig rig = getLightRig(p);
    float shKey = softShadow(p + nGeom * 0.0022, rig.keyDir, rig.shadowK);
    float ao = calcAO(p, nGeom);

    vec3 uvh = worldToSkin(p);
    float planSD = specimenPlanSD(uvh.xy);
    float edgeMask = smoothstep(0.01, -0.14, planSD);

    if (matId == MAT_HAIR) {
        // Fine golden-brown translucent vellus keratin hair shaft
        vec3 rootCol = vec3(0.24, 0.16, 0.10);
        vec3 tipCol = vec3(0.56, 0.44, 0.28);
        vec3 hairAlbedo = mix(rootCol, tipCol, smoothstep(0.05, 0.95, hairT));

        if (uLightMode == 1) {
            hairAlbedo = vec3(mix(0.22, 0.58, hairT));
        }

        // Cylindrical/Marschner-inspired wrap diffuse + strong translucent backlit TT lobe
        float ndlKey = max(dot(nGeom, rig.keyDir), 0.0);
        float wrapK = sat((dot(nGeom, rig.keyDir) + 0.65) / 1.65);
        float wrapF = sat((dot(nGeom, rig.fillDir) + 0.55) / 1.55);

        float cosI = sat(dot(nGeom, v));
        float rimGlow = safePow(1.0 - cosI, 2.0);
        float backTrans = safePow(sat(dot(v, -rig.keyDir + nGeom * 0.30)), 2.2) * 0.85
                        + safePow(sat(dot(v, -rig.rimDir + nGeom * 0.30)), 2.0) * 1.10;

        vec3 transTint = (uLightMode == 1) ? vec3(0.65) : vec3(0.88, 0.70, 0.42);
        vec3 trans = transTint * (backTrans + 0.35 * rimGlow) * (0.48 + 0.45 * hairT) * (0.65 + 0.55 * rig.sssBoost)
                   * (rig.keyCol * 0.55 + rig.rimCol * 0.95);

        vec3 diff = hairAlbedo * (
            rig.keyCol * wrapK * mix(0.32, 1.0, shKey) +
            rig.fillCol * wrapF +
            rig.rimCol * (0.45 * max(dot(nGeom, rig.rimDir), 0.0)) +
            vec3(rig.ambScale * 0.85)
        );

        float spec = ggxSpec(nGeom, v, rig.keyDir, 0.28) * shKey * 0.75
                   + ggxSpec(nGeom, v, rig.rimDir, 0.26) * 0.65;
        vec3 specCol = (uLightMode == 1) ? vec3(0.85) : vec3(0.92, 0.80, 0.62);

        return max(ao * (diff + trans) + specCol * spec * 0.42, vec3(0.0));
    }

    // Epidermis + follicular domes (MAT_SKIN)
    float hFoll, domeApex, collar, pore;
    evalFollicleField(uvh.xy, edgeMask, hFoll, domeApex, collar, pore);

    // Mask furrows strictly to the curved top epidermis so bevel/vertical side walls stay clean
    float topMask = smoothstep(0.0, -0.09, planSD) * smoothstep(0.35, 0.72, nGeom.y);
    float furrowMask = 0.0;
    vec3 n = perturbForearmSkinNormal(uvh.xy, nGeom, domeApex, topMask, furrowMask);

    float ndlKey = dot(n, rig.keyDir);
    float ndlFill = max(dot(n, rig.fillDir), 0.0);
    float ndlRim = max(dot(n, rig.rimDir), 0.0);
    float cosI = sat(dot(n, v));

    // Natural forearm skin pigmentation with melanin/hemoglobin micro-variation
    float mottle1 = fbm2(uvh.xy * 3.8 + vec2(1.7, -2.1));
    float mottle2 = fbm2(uvh.xy * 13.5 + vec2(-4.2, 3.6));
    vec3 skinBase = mix(vec3(0.54, 0.36, 0.27), vec3(0.64, 0.44, 0.34), mottle1);
    skinBase *= (0.94 + 0.11 * mottle2);

    // Subtle physiological blanching on stretched goosebump peaks (capillary compression)
    // and warm subdermal blush in the contracted collar around each dome
    skinBase = mix(skinBase, vec3(0.70, 0.53, 0.43), domeApex * 0.26);
    skinBase = mix(skinBase, vec3(0.56, 0.33, 0.27), collar * 0.22);

    // Darken recessed epidermal furrows and follicular pore ostia
    skinBase *= (1.0 - 0.15 * furrowMask) * (1.0 - 0.28 * pore);

    // Clean anatomical specimen side bevel tone
    float sideBevel = smoothstep(-0.08, 0.02, planSD);
    skinBase = mix(skinBase, vec3(0.56, 0.41, 0.34), sideBevel * 0.32);

    if (uLightMode == 1) {
        float lum = dot(skinBase, vec3(0.299, 0.587, 0.114));
        skinBase = vec3(mix(0.32, 0.74, sat(lum)));
    }

    // Physically inspired RGB wrap subsurface scattering
    vec3 wrapKey = vec3(
        sat((ndlKey + 0.54) / 1.54),
        sat((ndlKey + 0.28) / 1.28),
        sat((ndlKey + 0.14) / 1.14)
    );
    float termBand = exp(-sq((ndlKey - 0.06) / 0.38)) * shKey;
    vec3 sssCol = vec3(0.76, 0.25, 0.16) * termBand * 0.22 * rig.sssBoost;

    // Backlit dome & specimen-rim translucent glow
    float rimFresnel = safePow(1.0 - cosI, 2.5);
    float backScatter = safePow(sat(dot(v, -rig.keyDir + n * 0.38)), 2.2) * (0.40 + 0.70 * domeApex)
                      + safePow(sat(dot(v, -rig.rimDir + n * 0.38)), 2.2) * (0.40 + 0.65 * domeApex);
    vec3 backTrans = vec3(0.84, 0.28, 0.16) * (0.24 * backScatter + 0.14 * rimFresnel) * rig.sssBoost
                   * (rig.keyCol * 0.45 + rig.rimCol * 0.85);
    if (uLightMode == 1) {
        sssCol = vec3(0.0);
        backTrans = vec3(0.0);
    }

    vec3 diff = skinBase * (
        rig.keyCol * wrapKey * mix(0.22, 1.0, shKey) +
        rig.fillCol * (0.26 + 0.74 * ndlFill) +
        rig.rimCol * (0.38 * ndlRim) +
        vec3(rig.ambScale * (0.68 + 0.32 * max(n.y, 0.0)))
    ) + sssCol + backTrans;

    // Lipid/sebum specular: tighter/glossier on taut stretched goosebump peaks, rougher in furrows
    float rough = clamp(0.38 - 0.10 * domeApex + 0.10 * furrowMask + 0.05 * mottle2, 0.20, 0.62);
    float F = 0.028 + 0.972 * safePow(1.0 - cosI, 5.0);
    vec3 refl = reflect(rd, n);
    vec3 env = studioSky(refl, p, rough) * rig.envScale;
    vec3 specDirect = rig.keyCol * 0.56 * ggxSpec(n, v, rig.keyDir, rough) * shKey
                    + rig.fillCol * 0.36 * ggxSpec(n, v, rig.fillDir, rough)
                    + rig.rimCol * 0.55 * ggxSpec(n, v, rig.rimDir, rough);

    return max(ao * diff + F * (env * (0.50 + 0.50 * shKey) + specDirect) * ao, vec3(0.0));
}

// --- Grounded Studio Bench ---

vec3 shadeBench(vec3 p, vec3 rd) {
    LightRig rig = getLightRig(p);
    vec3 baseCol = vec3(0.23, 0.24, 0.255) * (0.985 + 0.025 * phaseNoise(p * 220.0));
    if (uLightMode == 1) baseCol = vec3(0.25);
    if (uLightMode == 2) baseCol *= 0.76;
    if (uLightMode == 3) baseCol *= 0.62;

    float shRay = softShadow(p + vec3(0.0, 0.004, 0.0), rig.keyDir, rig.shadowK * 0.80);
    float dNear = mapDist(vec3(p.x, 0.02, p.z));
    float contactAO = smoothstep(-0.02, 0.25, dNear);
    float sh = mix(0.18, 1.0, shRay * (0.48 + 0.52 * contactAO));

    float r2 = dot(p.xz - vec2(-0.10, 0.04), p.xz - vec2(-0.10, 0.04));
    float pool = 0.42 + 0.68 * exp(-0.14 * r2);

    float cosI = sat(-rd.y);
    float F = 0.025 + 0.22 * safePow(1.0 - cosI, 4.0);
    vec3 refl = studioSky(reflect(rd, vec3(0.0, 1.0, 0.0)), p, 0.65) * rig.envScale * 0.16;

    return max(baseCol * sh * pool + F * refl * sh, vec3(0.0));
}

// --- Camera & Frame Render ---

vec3 renderSample(vec2 offset) {
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up skimming across follicular domes, furrows, and emerging vellus hairs
        eye = vec3(0.62, 0.90, 0.88);
        at = vec3(0.02, 0.54, 0.02);
        focal = 4.55;
    } else {
        // Hero 3/4 oblique studio view of the curved forearm skin specimen
        eye = vec3(1.66, 1.72, 2.02);
        at = vec3(0.0, 0.34, 0.02);
        focal = 2.95;
    }

    vec3 fwd = safeNorm(at - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - res) / min(res.y, res.x * 0.75);
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float tBench = (rd.y < -0.0015) ? min(FAR, -eye.y / rd.y) : FAR;
    float tHit = traceSpecimen(eye, rd, tBench);

    if (tHit > 0.0) {
        vec3 p = eye + rd * tHit;
        vec3 n = calcNormal(p);
        float matId, hairT;
        mapShadeInfo(p, matId, hairT);
        return shadeSpecimen(p, n, rd, matId, hairT);
    }

    if (tBench < FAR) {
        vec3 pBench = eye + rd * tBench;
        vec3 bench = shadeBench(pBench, rd);
        float fog = smoothstep(3.6, 13.5, tBench);
        vec3 bg = vec3(0.085, 0.095, 0.11) * (uLightMode == 3 ? 0.55 : 1.0);
        return mix(bench, bg, fog);
    }

    vec3 bg = mix(vec3(0.08, 0.09, 0.105), vec3(0.14, 0.155, 0.175), sat(rd.y * 1.5 + 0.2));
    return bg * (uLightMode == 3 ? 0.55 : 1.0);
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

void main() {
    vec3 c0 = renderSample(vec2(-0.24, 0.18));
    vec3 c1 = renderSample(vec2(0.24, -0.18));
    vec3 linear = max(0.5 * (c0 + c1), vec3(0.0));
    vec3 mapped = acesToneMap(linear * 0.90);
    vec3 srgb = pow(max(mapped, vec3(1e-6)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
