#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// -----------------------------------------------------------------------------
// Silica Aerogel ("Frozen Smoke") — Volumetric Rayleigh Scattering Study
// Physically modeled lambda^-4 scattering (IOR 1.03) in a chipped monolithic
// nanoporous silica cylinder on a dark charcoal studio bench with warm backlight.
// -----------------------------------------------------------------------------

const float PI = 3.14159265359;
const float AEROGEL_IOR = 1.03;

// Rayleigh scattering coefficients proportional to lambda^-4
// R ~ 650nm, G ~ 532nm, B ~ 450nm -> strong blue attenuation yields rich golden-amber transmission
const vec3 BETA_RAYLEIGH = vec3(0.18, 0.62, 1.88);
// Weak silica absorption enhancing warm honey-amber tone at high optical depth
const vec3 BETA_ABSORB   = vec3(0.02, 0.06, 0.16);
// Position of soft warm backlit studio diffuser scrim behind the bench
const float BACK_WALL_Z  = -1.55;

// --- Hash & 3D Value Noise ---
float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise3D(vec3 p) {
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
        v += a * noise3D(p);
        p = p * 2.03 + vec3(13.7, 7.3, 19.1);
        a *= 0.5;
    }
    return v;
}

// --- Smooth Boolean Helpers ---
float smax(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return max(a, b) + h * h * k * 0.25;
}

float sdEllipsoid(vec3 p, vec3 r) {
    float k0 = length(p / r);
    float k1 = length(p / (r * r));
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

// --- Hero SDF: Chipped Monolithic Silica Aerogel Puck ---
// Base sits flush on y = 0.0, radius ~ 0.78, height ~ 0.74.
float mapHero(vec3 p) {
    const float R = 0.78;
    const float H = 0.37;
    const float bevel = 0.032;

    // Slight supercritical-drying meniscus on the top face
    float rCyl = length(p.xz);
    float topMask = smoothstep(0.35, 0.72, p.y);
    float meniscus = 0.018 * (1.0 - smoothstep(0.0, R * 0.92, rCyl)) * topMask;

    // Base rounded cylinder resting on y = 0.0
    vec2 q = vec2(rCyl - (R - bevel), abs(p.y - H) - (H - bevel));
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bevel;
    d += meniscus;

    // Subtle cylindrical mold striations (very faint, preserves smooth glass-foam look)
    float moldBand = sin(p.y * 54.0 + 0.6 * sin(atan(p.z, p.x) * 3.0)) * 0.0009;
    d += moldBand * smoothstep(0.04, 0.14, p.y) * smoothstep(0.73, 0.65, p.y);

    // Delicate chipped / scalloped conchoidal fractures along the brittle edges
    // 1. Primary hero conchoidal scallop on upper-front-right rim
    vec3 c1 = p - vec3(0.68, 0.72, 0.36);
    float chip1 = sdEllipsoid(c1, vec3(0.24, 0.19, 0.22));
    // Subtle conchoidal rib ripple inside the fracture cup
    chip1 += 0.0028 * sin(length(c1) * 95.0) * smoothstep(0.26, 0.12, length(c1));

    // 2. Secondary overlapping scallop along front-right rim
    vec3 c2 = p - vec3(0.46, 0.76, 0.60);
    float chip2 = sdEllipsoid(c2, vec3(0.16, 0.13, 0.16));

    // 3. Delicate front-left upper rim flake
    vec3 c3 = p - vec3(-0.56, 0.75, 0.52);
    float chip3 = sdEllipsoid(c3, vec3(0.15, 0.11, 0.14));

    // 4. Side-left mid-upper scalloped nick
    vec3 c4 = p - vec3(-0.78, 0.56, -0.14);
    float chip4 = sdEllipsoid(c4, vec3(0.14, 0.17, 0.18));

    // 5. Small rear-right rim chip catching backlight
    vec3 c5 = p - vec3(0.32, 0.75, -0.68);
    float chip5 = sdEllipsoid(c5, vec3(0.18, 0.12, 0.15));

    // 6. Subtle lower-right edge flake (kept safely above y = 0.05)
    vec3 c6 = p - vec3(0.73, 0.17, 0.32);
    float chip6 = sdEllipsoid(c6, vec3(0.11, 0.085, 0.12));

    d = smax(d, -chip1, 0.012);
    d = smax(d, -chip2, 0.010);
    d = smax(d, -chip3, 0.010);
    d = smax(d, -chip4, 0.012);
    d = smax(d, -chip5, 0.011);
    d = smax(d, -chip6, 0.009);

    return d * 0.90;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// --- Zero-Bug Rule 1: Unit-Weight Tetrahedral Normals ---
vec3 calcNormalHero(vec3 p) {
    const float e = 0.0006;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// --- Zero-Bug Rule 3: Clean Hero-Only Soft Shadow (no ph) ---
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.002 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// --- Studio Lighting Rig Parameters ---
struct StudioRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 backDir;
    vec3 backCol;
    vec3 topCol;
    float backPanelGain;
    float neutralMix;
};

StudioRig getStudioRig() {
    StudioRig rig;
    float tDrift = sin(uTime * 0.25) * 0.04;

    if (uLightMode == 1) {
        // Pure neutral grayscale studio illumination (material's own Rayleigh physics)
        rig.keyDir  = normalize(vec3(-0.62 + tDrift, 0.68, 0.42));
        rig.keyCol  = vec3(1.55);
        rig.fillDir = normalize(vec3(0.75, 0.42, 0.50));
        rig.fillCol = vec3(0.52);
        rig.backDir = normalize(vec3(0.05, 0.24, -0.97));
        rig.backCol = vec3(1.90);
        rig.topCol  = vec3(0.85);
        rig.backPanelGain = 1.15;
        rig.neutralMix = 1.0;
    } else if (uLightMode == 2) {
        // Grazing raking side light highlighting chipped conchoidal edges
        rig.keyDir  = normalize(vec3(0.92, 0.22 + tDrift * 0.5, 0.30));
        rig.keyCol  = vec3(2.25, 2.30, 2.40);
        rig.fillDir = normalize(vec3(-0.82, 0.35, 0.45));
        rig.fillCol = vec3(0.32, 0.38, 0.48);
        rig.backDir = normalize(vec3(-0.10, 0.20, -0.97));
        rig.backCol = vec3(1.55, 1.32, 1.02);
        rig.topCol  = vec3(0.45, 0.50, 0.58);
        rig.backPanelGain = 0.88;
        rig.neutralMix = 0.0;
    } else if (uLightMode == 3) {
        // Strong warm backlit silhouette turning core into glowing golden-amber
        rig.keyDir  = normalize(vec3(-0.55, 0.72, 0.42));
        rig.keyCol  = vec3(0.45, 0.50, 0.62);
        rig.fillDir = normalize(vec3(0.68, 0.40, 0.55));
        rig.fillCol = vec3(0.18, 0.22, 0.30);
        rig.backDir = normalize(vec3(0.02 + tDrift, 0.22, -0.97));
        rig.backCol = vec3(3.80, 2.85, 1.85);
        rig.topCol  = vec3(0.38, 0.42, 0.50);
        rig.backPanelGain = 2.65;
        rig.neutralMix = 0.0;
    } else {
        // Mode 0: Hero studio — cool-white softbox key + warm backlit studio zone
        rig.keyDir  = normalize(vec3(-0.62 + tDrift, 0.72, 0.42));
        rig.keyCol  = vec3(1.55, 1.65, 1.82);
        rig.fillDir = normalize(vec3(0.78, 0.38, 0.48));
        rig.fillCol = vec3(0.35, 0.42, 0.52);
        rig.backDir = normalize(vec3(0.04, 0.22, -0.97));
        rig.backCol = vec3(2.85, 2.25, 1.58);
        rig.topCol  = vec3(0.78, 0.84, 0.94);
        rig.backPanelGain = 1.65;
        rig.neutralMix = 0.0;
    }
    return rig;
}

// --- Soft Warm Backlit Studio Diffuser Wall at z = BACK_WALL_Z ---
vec3 evalBackWall(vec3 pWall, StudioRig rig) {
    // Dark charcoal cyclorama surrounds a soft luminous warm backlit diffuser zone
    vec2 center = vec2(-0.22, 0.46);
    vec2 d = (pWall.xy - center) / vec2(1.15, 0.68);
    float r2 = dot(d, d);

    float softHalo = exp(-r2 * 0.85);
    float brightCore = exp(-r2 * 2.60);
    // Gentle vertical fade near bench contact so seam stays soft & natural
    float floorFade = smoothstep(-0.04, 0.14, pWall.y);

    vec3 darkCyclo = vec3(0.008, 0.009, 0.012);
    vec3 warmDiffuser = mix(vec3(1.38, 1.02, 0.64), vec3(1.15, 1.15, 1.15), rig.neutralMix);

    // Negative-fill flags darkening far left & right edges
    float negFlag = smoothstep(0.95, 2.1, abs(pWall.x));
    vec3 col = darkCyclo + warmDiffuser * (softHalo * 0.42 + brightCore * 1.15) * floorFade * rig.backPanelGain;
    col *= mix(1.0, 0.45, negFlag);
    return col;
}

// --- Studio Environment Sky with Softboxes, Warm Backlit Zone & Negative-Fill Flags ---
vec3 evalStudioSky(vec3 rd, StudioRig rig) {
    // Dark charcoal studio cyclorama base (low lum so blue Rayleigh scatter pops)
    float horizon = smoothstep(-0.15, 0.50, rd.y);
    vec3 baseCol = mix(vec3(0.008, 0.009, 0.012), vec3(0.018, 0.020, 0.026), horizon);

    // Overhead diffused studio softbox
    float topBox = smoothstep(0.62, 0.90, rd.y) * smoothstep(0.55, 0.08, abs(rd.x));
    baseCol += rig.topCol * topBox * 0.78;

    // Key softbox panel
    float keySpot = pow(max(dot(rd, rig.keyDir), 0.0), 14.0);
    baseCol += rig.keyCol * keySpot * 0.55;

    // Soft warm backlit studio zone behind the aerogel puck
    vec3 backAxis = normalize(vec3(-0.14, 0.05, -0.99));
    float backDot = dot(rd, backAxis);
    float backHalo = smoothstep(0.70, 0.985, backDot);
    float backCore = smoothstep(0.90, 0.992, backDot);
    vec3 warmTint = mix(vec3(1.32, 0.98, 0.62), vec3(1.05, 1.05, 1.05), rig.neutralMix);
    float backZone = (backHalo * 0.42 + backCore * 1.05) * rig.backPanelGain;
    baseCol += warmTint * backZone;

    // Negative-fill studio flags on left & right flanks to sculpt dark contrast
    float leftFlag  = smoothstep(0.54, 0.82, -rd.x) * smoothstep(-0.10, 0.35, rd.y) * smoothstep(0.75, 0.25, rd.y);
    float rightFlag = smoothstep(0.58, 0.86,  rd.x) * smoothstep(-0.10, 0.35, rd.y) * smoothstep(0.75, 0.25, rd.y);
    float negFill = max(leftFlag, rightFlag);
    baseCol *= mix(1.0, 0.38, negFill);

    return baseCol;
}

// --- Rayleigh Phase Function ---
float rayleighPhase(float cosTheta) {
    return 0.75 * (1.0 + cosTheta * cosTheta);
}

// --- Nanoporous Internal Density Field ---
float aerogelDensity(vec3 p, float openVal) {
    // Subtle frozen-smoke cloudlets & radial mold-wall densification
    float r = length(p.xz) / 0.78;
    float edgeDense = 1.0 + 0.16 * smoothstep(0.65, 1.0, r);
    float n1 = fbm3(p * 4.2 + vec3(0.0, 0.3, 0.0));
    float n2 = noise3D(p * 11.5);
    float wisps = 0.84 + 0.32 * n1 + 0.08 * (n2 - 0.5);
    // Subtle internal stress veil near the primary chipped corner
    float stress = exp(-length(p - vec3(0.54, 0.62, 0.28)) * 5.5) * 0.38;
    float baseDensity = mix(0.52, 1.95, openVal);
    return baseDensity * edgeDense * wisps + stress * mix(0.35, 1.0, openVal);
}

// --- Fast Analytical Distance Approximation to Puck Surface for In-Scatter Shadow ---
float approxExitDist(vec3 p, vec3 ldir) {
    // Approximate distance to the cylinder boundary (R=0.78, y in [0, 0.74])
    // Used inside volumetric Rayleigh marching for smooth optical depth toward lights
    float tY = (ldir.y > 0.001) ? (0.74 - p.y) / ldir.y :
               (ldir.y < -0.001) ? (-p.y / ldir.y) : 10.0;
    vec2 ro = p.xz;
    vec2 rd = ldir.xz;
    float a = dot(rd, rd);
    float tR = 10.0;
    if (a > 1e-5) {
        float b = dot(ro, rd);
        float c = dot(ro, ro) - 0.78 * 0.78;
        float disc = max(b * b - a * c, 0.0);
        tR = (-b + sqrt(disc)) / a;
    }
    return clamp(min(tY, tR), 0.02, 1.65);
}

// --- Dark Charcoal Studio Bench Shading ---
vec3 shadeBench(vec3 p, vec3 rd, StudioRig rig, float openVal) {
    vec3 N = vec3(0.0, 1.0, 0.0);
    // Rich dark charcoal slate/matte micro-grain
    float grain1 = fbm3(vec3(p.xz * 7.5, 1.3));
    float grain2 = noise3D(vec3(p.xz * 34.0, 4.7));
    vec3 albedo = vec3(0.015, 0.016, 0.019) * (0.86 + 0.22 * grain1 + 0.07 * grain2);

    // Subtle micro-bump on bench normal
    vec2 eps = vec2(0.015, 0.0);
    float gx = fbm3(vec3((p.xz + eps.xy) * 7.5, 1.3)) - grain1;
    float gz = fbm3(vec3((p.xz + eps.yx) * 7.5, 1.3)) - grain1;
    N = normalize(vec3(-gx * 0.14, 1.0, -gz * 0.14));

    // Zero-Bug Rule 3: Clean hero-only soft shadow with bias p + N * 0.014
    float shKey  = softShadow(p + N * 0.014, rig.keyDir, 5.5, 8.0);
    float shBack = softShadow(p + N * 0.014, rig.backDir, 5.5, 6.0);

    // Translucent aerogel casts a partially transmitted warm amber shadow onto the dark bench
    float tauShadow = mix(0.65, 1.60, openVal);
    vec3 transTint = exp(-(BETA_RAYLEIGH + BETA_ABSORB) * tauShadow);
    vec3 keyShadowCol  = mix(transTint * 0.45, vec3(1.0), shKey);
    vec3 backShadowCol = mix(transTint * 0.65, vec3(1.0), shBack);

    // Soft ambient occlusion directly beneath the puck footprint
    float rCyl = length(p.xz);
    float contactAO = smoothstep(0.72, 1.22, rCyl);
    contactAO = mix(0.22, 1.0, contactAO);

    // Diffuse lighting on dark charcoal bench
    float diffKey  = max(dot(N, rig.keyDir), 0.0);
    float diffFill = max(dot(N, rig.fillDir), 0.0);
    float diffBack = max(dot(N, rig.backDir), 0.0);

    vec3 col = albedo * (
        rig.keyCol  * diffKey  * keyShadowCol  * 0.52 +
        rig.fillCol * diffFill * 0.36 +
        rig.backCol * diffBack * backShadowCol * 0.48 +
        rig.topCol  * 0.16 * contactAO
    );

    // Subtle satin bench reflection of studio sky + warm backlight
    vec3 R = reflect(rd, N);
    float NoV = max(dot(N, -rd), 0.0);
    float fres = 0.018 + 0.11 * pow(1.0 - NoV, 4.0);
    vec3 envRefl = evalStudioSky(R, rig);

    // Subtle ghostly smoky-blue/amber bounce reflection near the puck base
    float nearPuck = exp(-max(rCyl - 0.78, 0.0) * 3.0) * smoothstep(0.55, 0.80, rCyl);
    vec3 aerogelBounce = mix(vec3(0.12, 0.25, 0.44), vec3(0.42, 0.22, 0.07), smoothstep(0.1, -0.5, p.z));

    col += envRefl * fres * (0.35 + 0.65 * shBack) * contactAO;
    col += aerogelBounce * nearPuck * 0.11 * (0.65 + 0.55 * openVal);

    // Distance falloff into dark charcoal studio cyclorama
    float distFade = smoothstep(3.2, 11.5, length(p.xz));
    vec3 horizonCol = evalStudioSky(normalize(vec3(rd.x, max(rd.y, 0.02), rd.z)), rig);
    col = mix(col, horizonCol, distFade);

    return col;
}

// --- Helper: Sample Background Behind Any Ray (Bench vs Backlit Diffuser Wall vs Sky) ---
vec3 sampleBackdrop(vec3 ro, vec3 rd, StudioRig rig, float openVal) {
    float tWall = 1e6;
    if (rd.z < -0.001) {
        float tw = (BACK_WALL_Z - ro.z) / rd.z;
        if (tw > 0.0) tWall = tw;
    }
    float tBench = 1e6;
    if (rd.y < -0.001) {
        float tb = -ro.y / rd.y;
        if (tb > 0.0) tBench = tb;
    }

    if (tBench < tWall && tBench < 14.0) {
        return shadeBench(ro + rd * tBench, rd, rig, openVal);
    }
    if (tWall < 14.0) {
        vec3 pWall = ro + rd * tWall;
        if (pWall.y >= -0.02) {
            return evalBackWall(pWall, rig);
        }
    }
    return evalStudioSky(rd, rig);
}

// --- Ray-Sphere Bounding Intersection for Volumetric March ---
vec2 intersectSphere(vec3 ro, vec3 rd, vec3 center, float rad) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - rad * rad;
    float h = b * b - c;
    if (h < 0.0) return vec2(-1.0);
    h = sqrt(h);
    return vec2(-b - h, -b + h);
}

// --- Volumetric Rayleigh Shading of the Silica Aerogel Monolith ---
vec3 shadeAerogel(vec3 pEntry, vec3 rd, vec3 NEntry, StudioRig rig, float openVal) {
    // Ultra-low IOR (1.03) refraction
    vec3 rdIn = refract(rd, NEntry, 1.0 / AEROGEL_IOR);
    if (length(rdIn) < 0.001) rdIn = rd;
    rdIn = normalize(rdIn);

    // Bounding sphere enclosing the puck (center (0, 0.37, 0), radius 1.02)
    vec2 sp = intersectSphere(pEntry, rdIn, vec3(0.0, 0.37, 0.0), 1.02);
    float tMax = max(sp.y, 0.05);

    // Clamp against bench plane y = 0.0 if ray travels downward inside the puck
    bool hitsBenchInside = false;
    if (rdIn.y < -0.0005) {
        float tPlane = -pEntry.y / rdIn.y;
        if (tPlane > 0.005 && tPlane < tMax) {
            tMax = tPlane;
            hitsBenchInside = true;
        }
    }

    // Volumetric Rayleigh raymarch through the monolithic aerogel
    const int STEPS = 34;
    float dt = tMax / float(STEPS);
    vec3 transmittance = vec3(1.0);
    vec3 scattered = vec3(0.0);

    // Phase functions for each studio light
    float phKey  = rayleighPhase(dot(rdIn, rig.keyDir));
    float phFill = rayleighPhase(dot(rdIn, rig.fillDir));
    float phBack = rayleighPhase(dot(rdIn, rig.backDir));

    // Extinction & scattering coefficients
    vec3 betaExt = BETA_RAYLEIGH + BETA_ABSORB;
    // Keep smoky-blue side scatter vivid without washing out golden transmission in backlit / high-uOpen
    float backlitAtten = (uLightMode == 3) ? 0.58 : 1.0;
    float scatterGain = mix(0.46, 0.76, openVal) * backlitAtten;

    vec3 pLastInside = pEntry;
    float totalOpticalDepth = 0.0;

    for (int i = 0; i < STEPS; i++) {
        float t = (float(i) + 0.5) * dt;
        vec3 q = pEntry + rdIn * t;
        float d = mapHero(q);

        // Smooth interior mask so scalloped edges & chips stay anti-aliased
        float inside = smoothstep(0.007, -0.014, d);
        if (inside < 0.001) continue;

        pLastInside = q;
        float rho = aerogelDensity(q, openVal) * inside;
        float dTau = rho * dt;
        totalOpticalDepth += dTau;

        // Distance from interior point q toward studio lights for self-attenuation
        float dKey  = approxExitDist(q, rig.keyDir);
        float dFill = approxExitDist(q, rig.fillDir);
        float dBack = approxExitDist(q, rig.backDir);
        float dTop  = max(0.74 - q.y, 0.03);

        float avgRho = mix(0.55, 1.75, openVal);
        vec3 Tkey  = exp(-betaExt * (dKey  * avgRho * 0.72));
        vec3 Tfill = exp(-betaExt * (dFill * avgRho * 0.75));
        vec3 Tback = exp(-betaExt * (dBack * avgRho * 0.65));
        vec3 Ttop  = exp(-betaExt * (dTop  * avgRho * 0.70));

        // Single-scattered Rayleigh radiance (proportional to BETA_RAYLEIGH -> smoky sky-blue!)
        vec3 directLight =
            rig.keyCol  * Tkey  * phKey  * 0.28 +
            rig.fillCol * Tfill * phFill * 0.22 +
            rig.backCol * Tback * phBack * 0.14 +
            rig.topCol  * Ttop  * 0.24;

        // Subtle multiple-scattering isotropic haze inside nanoporous silica
        vec3 multiScatter = (rig.topCol * 0.16 + rig.keyCol * 0.08 + rig.backCol * 0.05) *
                            (0.22 + 0.35 * openVal);

        // Edge-proximity highlight (thin silica meniscus & chipped ridges catch extra icy-blue scatter)
        float edgeGlow = exp(-max(-d, 0.0) * 16.0) * 0.42;

        vec3 dScat = BETA_RAYLEIGH * (directLight + multiScatter) * (1.0 + edgeGlow) * scatterGain * dTau;

        // Exact step integration against transmittance
        vec3 stepT = exp(-betaExt * dTau);
        scattered += transmittance * dScat;
        transmittance *= stepT;
    }

    // Evaluate background or bench seen THROUGH the aerogel (transmitted light!)
    vec3 bgTransmitted;
    if (hitsBenchInside) {
        vec3 pBenchHit = pEntry + rdIn * tMax;
        bgTransmitted = shadeBench(pBenchHit, rdIn, rig, openVal) * 0.55;
    } else {
        // Exit refraction back into air (IOR 1.03 -> 1.00)
        vec3 NExit = calcNormalHero(pLastInside);
        vec3 rdOut = refract(rdIn, -NExit, AEROGEL_IOR);
        if (length(rdOut) < 0.001) rdOut = rdIn;
        rdOut = normalize(rdOut);

        // Sample bench, warm backlit studio diffuser wall, or sky
        bgTransmitted = sampleBackdrop(pLastInside + rdOut * 0.015, rdOut, rig, openVal);

        // Subtle exit-face grazing internal reflection
        float NoVExit = max(dot(NExit, rdIn), 0.0);
        float fresExit = 0.010 + 0.14 * pow(1.0 - NoVExit, 4.5);
        scattered += transmittance * evalStudioSky(reflect(rdIn, -NExit), rig) * fresExit * 0.28;
    }

    // Physically driven golden-amber transmission from Beer-Lambert lambda^-4 extinction:
    // BETA_RAYLEIGH = (0.18, 0.62, 1.88) attenuates blue ~10x more strongly than red in exp(-beta * tau),
    // turning the warm backlit studio diffuser behind the puck into luminous golden-amber!
    float amberBoost = mix(1.05, 1.55, openVal) * ((uLightMode == 3) ? 1.25 : 1.0);
    vec3 transmittedCol = bgTransmitted * transmittance * amberBoost;

    // --- Entry Surface Reflection (IOR 1.03 + Nanoporous Frosty Micro-Sheen) ---
    float NoV = max(dot(NEntry, -rd), 0.0);
    float fresPhys = 0.00022 + (1.0 - 0.00022) * pow(1.0 - NoV, 5.0);
    float fresRim  = 0.008 + 0.22 * pow(1.0 - NoV, 4.2);

    vec3 R = reflect(rd, NEntry);
    vec3 envRefl = evalStudioSky(R, rig);

    // Crisp specular glint on chipped conchoidal ridges and top bevel
    vec3 Hkey = normalize(rig.keyDir - rd);
    vec3 Hback = normalize(rig.backDir - rd);
    float specKey  = pow(max(dot(NEntry, Hkey), 0.0), 96.0) * 0.52;
    float specBack = pow(max(dot(NEntry, Hback), 0.0), 64.0) * 0.42;
    float specBroad = pow(max(dot(NEntry, Hkey), 0.0), 16.0) * 0.07;

    // Curvature-accentuated icy-blue edge shimmer on scalloped chips
    float chipRim = pow(1.0 - NoV, 3.2) * (0.20 + 0.26 * openVal);
    vec3 icyEdge = vec3(0.38, 0.68, 1.08);

    vec3 surfaceCol =
        envRefl * (fresPhys * 0.85 + fresRim * 0.24) +
        rig.keyCol  * (specKey + specBroad) * (0.35 + 0.65 * fresRim) +
        rig.backCol * specBack * (0.30 + 0.70 * fresRim) +
        icyEdge * chipRim * 0.20;

    return transmittedCol + scattered + surfaceCol;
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

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    float openVal = clamp(uOpen, 0.0, 1.0);
    StudioRig rig = getStudioRig();

    // Camera framing: Mode 0 = hero 3/4 view; Mode 1 = ~2.5x macro on chipped upper-right rim
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro focusing on the scalloped conchoidal fracture & frozen-smoke core
        ro = vec3(1.16, 0.88, 1.38);
        ta = vec3(0.36, 0.56, 0.22);
        fov = 1.95;
    } else {
        // Hero museum view: full monolith, dark charcoal bench, warm backlit scrim behind puck
        ro = vec3(0.62, 0.78, 2.55);
        ta = vec3(0.02, 0.36, 0.0);
        fov = 1.65;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Primary Raymarch (stop at BACK_WALL_Z if we reach the studio diffuser wall)
    float tWall = 16.0;
    if (rd.z < -0.001) {
        float tw = (BACK_WALL_Z - ro.z) / rd.z;
        if (tw > 0.0) tWall = min(tWall, tw);
    }

    float t = 0.0;
    bool hit = false;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d;
        if (t > tWall) break;
    }

    vec3 col;
    if (!hit) {
        if (tWall < 15.9) {
            vec3 pWall = ro + rd * tWall;
            col = (pWall.y >= -0.02) ? evalBackWall(pWall, rig) : evalStudioSky(rd, rig);
        } else {
            col = evalStudioSky(rd, rig);
        }
    } else {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-Bug Rule 2: Exact bench vs hero classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, rd, rig, openVal);
        } else {
            vec3 N = calcNormalHero(p);
            col = shadeAerogel(p, rd, N, rig, openVal);
        }
    }

    // Subtle studio vignette
    vec2 qv = gl_FragCoord.xy / uResolution;
    float vig = 0.84 + 0.16 * pow(16.0 * qv.x * qv.y * (1.0 - qv.x) * (1.0 - qv.y), 0.20);
    col *= vig;

    // ACES filmic tone mapping calibrated for hero lum 15-245 (0% black/clipped)
    col *= 1.02;
    col = acesToneMap(col);

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Calibrated toe (linear 0.0025 -> sRGB ~17/255) & ceiling (0.91 -> ~244/255)
    col = mix(vec3(0.0025), vec3(0.910), col);

    // sRGB gamma encoding
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
