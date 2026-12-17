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
// Constants & Safe Math Helpers
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float IOR_SUCROSE = 1.54;
const float IOR_SYRUP = 1.48;

const int MAT_BENCH = 1;
const int MAT_WOOD = 2;
const int MAT_CRYSTAL = 3;
const int MAT_SYRUP = 4;

vec3 safeNormalize(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

vec2 safeNormalize(vec2 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec2(1.0, 0.0);
}

float safeAtan(float y, float x) {
    return (abs(x) < 1e-6 && abs(y) < 1e-6) ? 0.0 : atan(y, x);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash31(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i + vec2(0.0, 0.0)), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// Stick Frame & Crystal Growth Parameters
// -----------------------------------------------------------------------------
float getGrow() {
    float o = clamp(uOpen, 0.0, 1.0);
    return mix(0.32, 1.0, smoothstep(0.0, 1.0, o));
}

void getStickEndpoints(float grow, out vec3 stickA, out vec3 stickB) {
    // Bare wooden handle tip rests on studio bench at y = 0.052;
    // crystal-laden tip rises at an angle supported by the lower facets on y = 0.
    stickA = vec3(-1.38, 0.052, 0.24);
    stickB = vec3(1.02, 0.14 + 0.35 * grow, -0.18);
}

// Transform world point p into local stick coordinates:
// x = along stick [0..L], y = local up, z = local side
vec3 toStickLocal(vec3 p, vec3 stickA, vec3 stickB, out float stickLen) {
    vec3 ab = stickB - stickA;
    stickLen = length(ab);
    vec3 tx = ab / max(stickLen, 1e-5);
    vec3 upRef = vec3(0.0, 1.0, 0.0);
    vec3 tz = safeNormalize(cross(tx, upRef));
    vec3 ty = safeNormalize(cross(tz, tx));
    vec3 d = p - stickA;
    return vec3(dot(d, tx), dot(d, ty), dot(d, tz));
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------
float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

// Sharp monoclinic sucrose prism with beveled pinacoid & dome cleavage planes
float sdMonoclinicCrystal(vec3 q, vec3 sz) {
    // Characteristic monoclinic shear (~103 deg beta angle)
    q.x += 0.22 * q.y;

    // 6 prism faces (hexagonal/rhombic sucrose habit)
    float d1 = abs(q.x) - sz.x;
    float d2 = abs(q.x * 0.54 + q.z * 0.841) - sz.z;
    float d3 = abs(-q.x * 0.46 + q.z * 0.888) - sz.z * 1.04;

    // Basal & tilted dome cleavage planes
    float d4 = abs(q.y) - sz.y;
    float d5 = (q.y * 0.80 + q.x * 0.45 + q.z * 0.39) - sz.y * 0.92;
    float d6 = (-q.y * 0.82 + q.x * 0.36 - q.z * 0.44) - sz.y * 0.90;

    // Very tight smax keeps flat cleavage planes razor-sharp while giving
    // micro-beveled ridges that catch crisp specular glints
    float k = 0.0035;
    float dSide = smax(d1, smax(d2, d3, k), k);
    float dCap = smax(d4, smax(d5, d6, k), k);
    return smax(dSide, dCap, k);
}

// Wooden stick SDF (slightly tapered dowel with subtly rounded ends)
float sdWoodenStick(vec3 p, vec3 stickA, vec3 stickB) {
    vec3 pa = p - stickA;
    vec3 ba = stickB - stickA;
    float ba2 = max(dot(ba, ba), 1e-6);
    float h = clamp(dot(pa, ba) / ba2, 0.0, 1.0);
    float r = mix(0.050, 0.054, h);
    // Subtle flat-cut end feel via rounded cylinder
    vec3 proj = pa - ba * h;
    float dRadial = length(proj) - r;
    float len = sqrt(ba2);
    float along = dot(pa, ba / len);
    float dEnd = max(-along, along - len);
    vec2 w = vec2(dRadial, dEnd);
    return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.008;
}

// Crystal cluster SDF (distance-only, fast bounding-capsule early exit)
float sdCrystalCluster(vec3 p, vec3 stickA, vec3 stickB, float grow) {
    vec3 cA = mix(stickA, stickB, 0.32);
    vec3 cB = mix(stickA, stickB, 0.98);
    float boundR = 0.22 + 0.34 * grow;
    float dBound = sdCapsule(p, cA, cB, boundR);
    if (dBound > 0.14) {
        return dBound;
    }

    float stickLen;
    vec3 lp = toStickLocal(p, stickA, stickB, stickLen);

    float d = 1e5;

    // 24 deterministic monoclinic sucrose crystals nucleated in a dense
    // crystallographic spiral around the stick (seed core + hero outer prisms)
    const int NUM_CRYSTALS = 24;
    for (int i = 0; i < NUM_CRYSTALS; i++) {
        float fi = float(i);
        float frac = fi / float(NUM_CRYSTALS - 1);

        // Staggered nucleation: inner seed prisms exist at uOpen=0,
        // outer large facets grow aggressively as uOpen -> 1
        float tier = hash11(fi * 7.31 + 1.7);
        float localGrow = clamp((grow - 0.18 * tier) / (1.0 - 0.18 * tier), 0.18, 1.0);
        float sizeScale = mix(0.42, 1.0, localGrow);

        // Position along the upper 62% of the stick
        float tAlong = mix(0.36, 0.96, frac) + (hash11(fi * 13.7 + 2.1) - 0.5) * 0.04;
        float xPos = tAlong * stickLen;

        // Taper envelope: thickest in the middle-upper cluster, tapering at base & tip
        float env = sin(clamp((tAlong - 0.30) / 0.72, 0.0, 1.0) * PI);
        env = 0.48 + 0.52 * pow(max(env, 0.0), 0.65);

        // Golden-angle azimuth around the stick
        float ang = fi * 2.3999632 + 0.45;
        float radOffset = (0.048 + 0.115 * grow * env) * (0.72 + 0.52 * hash11(fi * 5.13 + 3.9));
        vec3 center = vec3(xPos, sin(ang) * radOffset, cos(ang) * radOffset);

        vec3 q = lp - center;

        // Orient crystal outward from stick + crystallographic tilt
        float tilt1 = ang + (hash11(fi * 19.1 + 0.3) - 0.5) * 0.65;
        float tilt2 = (hash11(fi * 23.3 + 4.2) - 0.5) * 1.15;
        float tilt3 = (hash11(fi * 29.7 + 8.1) - 0.5) * 1.10;

        q.yz = rot2(-tilt1) * q.yz;
        q.xy = rot2(tilt2) * q.xy;
        q.xz = rot2(tilt3) * q.xz;

        // Monoclinic prism dimensions
        float baseR = (0.068 + 0.072 * hash11(fi * 11.3 + 5.5)) * sizeScale * env;
        float aspectY = 1.15 + 0.85 * hash11(fi * 17.9 + 9.1);
        float aspectZ = 0.78 + 0.42 * hash11(fi * 31.1 + 2.7);
        vec3 sz = vec3(baseR, baseR * aspectY, baseR * aspectZ);

        // Make 4 hero facets slightly larger & bolder for strong silhouette & macro drama
        if (i == 6 || i == 11 || i == 15 || i == 19) {
            sz *= vec3(1.24, 1.28, 1.18);
        }

        float dc = sdMonoclinicCrystal(q, sz);
        d = min(d, dc);
    }

    // Add 3 bold terminal cap crystals at the very tip of the stick
    for (int j = 0; j < 3; j++) {
        float fj = float(j);
        float ang = fj * 2.09439 + 0.8;
        vec3 center = vec3(stickLen * 0.99, sin(ang) * 0.045 * grow, cos(ang) * 0.045 * grow);
        vec3 q = lp - center;
        q.yz = rot2(-ang) * q.yz;
        q.xy = rot2(0.55 + 0.25 * fj) * q.xy;
        vec3 sz = vec3(0.085, 0.135, 0.078) * mix(0.45, 1.0, grow);
        d = min(d, sdMonoclinicCrystal(q, sz));
    }

    return d;
}

// Wet sugar-syrup meniscus at the bench contact footprint & stick-base collar
float sdSyrupMeniscus(vec3 p, vec3 stickA, vec3 stickB, float grow, float dCrystal) {
    // 1. Bench puddle & capillary meniscus climbing slightly up lower crystals
    vec3 poolCenter = mix(stickA, stickB, 0.66);
    vec2 dp = p.xz - poolCenter.xz;

    // Align ellipse roughly along stick XZ projection
    vec2 stickDir = safeNormalize(vec2(stickB.x - stickA.x, stickB.z - stickA.z));
    vec2 stickPerp = vec2(-stickDir.y, stickDir.x);
    vec2 ep = vec2(dot(dp, stickDir), dot(dp, stickPerp));

    // Organic syrup puddle footprint
    float angP = safeAtan(ep.y, ep.x);
    float wobble = 0.05 * sin(angP * 3.0 + 0.8)
                 + 0.03 * cos(angP * 5.0 - 0.5);
    float rx = 0.52 + 0.26 * grow + wobble;
    float rz = 0.26 + 0.16 * grow + wobble * 0.6;
    float ellip = length(ep / vec2(rx, rz)) - 1.0;
    float dPuddle2D = ellip * min(rx, rz);

    // Thin glossy puddle dome on y = 0, rising gently near crystal walls (meniscus)
    float meniscusLift = 0.032 * exp(-max(dCrystal, 0.0) * 14.0);
    float puddleHeight = (0.011 + meniscusLift) * smoothstep(0.08, -0.06, dPuddle2D);
    float dBenchSyrup = max(p.y - puddleHeight, dPuddle2D * 0.85);

    // Smooth capillary fillet between crystal base and bench puddle
    float dFillet = smin(dCrystal + 0.018, p.y - 0.008, 0.045);
    dBenchSyrup = min(dBenchSyrup, max(dFillet, dPuddle2D - 0.06));

    // 2. Wet syrup collar clinging to the wooden stick right at the crystal base
    vec3 collarA = mix(stickA, stickB, 0.27);
    vec3 collarB = mix(stickA, stickB, 0.37);
    float dCollar = sdCapsule(p, collarA, collarB, 0.059 + 0.008 * grow);

    return min(dBenchSyrup, dCollar);
}

// -----------------------------------------------------------------------------
// Scene Map (Fast, Distance-Only for Raymarching & Normals)
// -----------------------------------------------------------------------------
float map(vec3 p) {
    float grow = getGrow();
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);

    float dBench = p.y;
    float dStick = sdWoodenStick(p, stickA, stickB);
    float dCrystal = sdCrystalCluster(p, stickA, stickB, grow);
    // Prevent crystals from poking below bench plane y = 0
    dCrystal = max(dCrystal, -p.y - 0.002);
    float dSyrup = sdSyrupMeniscus(p, stickA, stickB, grow, dCrystal);

    return min(min(dBench, dStick), min(dCrystal, dSyrup));
}

// Material classification evaluated only at the hit point
int classifyMaterial(vec3 p) {
    float grow = getGrow();
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);

    float dBench = p.y;
    float dStick = sdWoodenStick(p, stickA, stickB);
    float dCrystal = max(sdCrystalCluster(p, stickA, stickB, grow), -p.y - 0.002);
    float dSyrup = sdSyrupMeniscus(p, stickA, stickB, grow, dCrystal);

    float dMin = dBench;
    int mat = MAT_BENCH;
    if (dStick < dMin) {
        dMin = dStick;
        mat = MAT_WOOD;
    }
    if (dSyrup < dMin) {
        dMin = dSyrup;
        mat = MAT_SYRUP;
    }
    if (dCrystal <= dMin + 0.0015) {
        mat = MAT_CRYSTAL;
    }
    return mat;
}

// Crystal-only SDF for internal refraction raymarching
float mapCrystalOnly(vec3 p) {
    float grow = getGrow();
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);
    return max(sdCrystalCluster(p, stickA, stickB, grow), -p.y - 0.002);
}

// Unit-sign tetrahedral normals (bug-guarded)
vec3 calcNormal(vec3 p) {
    const float e = 0.0006;
    const vec2 k = vec2(1.0, -1.0);
    return safeNormalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

vec3 calcCrystalNormal(vec3 p) {
    const float e = 0.0006;
    const vec2 k = vec2(1.0, -1.0);
    return safeNormalize(
        k.xyy * mapCrystalOnly(p + k.xyy * e) +
        k.yyx * mapCrystalOnly(p + k.yyx * e) +
        k.yxy * mapCrystalOnly(p + k.yxy * e) +
        k.xxx * mapCrystalOnly(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Lighting Rig & Procedural Studio Environment
// -----------------------------------------------------------------------------
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float saturation;
    float envGain;
};

LightRig getLightRig() {
    LightRig r;
    if (uLightMode == 1) {
        // 1: Neutral grayscale studio
        r.keyDir = safeNormalize(vec3(0.55, 0.72, 0.42));
        r.keyCol = vec3(1.0) * 2.55;
        r.fillDir = safeNormalize(vec3(-0.72, 0.48, 0.50));
        r.fillCol = vec3(0.96) * 0.85;
        r.rimDir = safeNormalize(vec3(-0.35, 0.52, -0.78));
        r.rimCol = vec3(1.0) * 1.45;
        r.saturation = 0.0;
        r.envGain = 0.95;
    } else if (uLightMode == 2) {
        // 2: Grazing raking light
        r.keyDir = safeNormalize(vec3(0.88, 0.24, 0.41));
        r.keyCol = vec3(1.0, 0.90, 0.76) * 3.25;
        r.fillDir = safeNormalize(vec3(-0.65, 0.55, 0.52));
        r.fillCol = vec3(0.70, 0.80, 0.95) * 0.52;
        r.rimDir = safeNormalize(vec3(-0.78, 0.28, -0.56));
        r.rimCol = vec3(1.0, 0.84, 0.62) * 1.85;
        r.saturation = 1.0;
        r.envGain = 0.78;
    } else if (uLightMode == 3) {
        // 3: Backlit / rim translucent showcase
        r.keyDir = safeNormalize(vec3(0.18, 0.42, -0.89));
        r.keyCol = vec3(1.0, 0.88, 0.70) * 3.50;
        r.fillDir = safeNormalize(vec3(0.65, 0.55, 0.52));
        r.fillCol = vec3(0.80, 0.87, 0.98) * 0.68;
        r.rimDir = safeNormalize(vec3(-0.55, 0.62, -0.56));
        r.rimCol = vec3(1.0, 0.92, 0.78) * 2.20;
        r.saturation = 1.0;
        r.envGain = 0.85;
    } else {
        // 0: Hero studio
        r.keyDir = safeNormalize(vec3(0.54, 0.70, 0.46));
        r.keyCol = vec3(1.0, 0.95, 0.88) * 2.75;
        r.fillDir = safeNormalize(vec3(-0.76, 0.44, 0.48));
        r.fillCol = vec3(0.78, 0.86, 0.98) * 0.82;
        r.rimDir = safeNormalize(vec3(-0.28, 0.48, -0.83));
        r.rimCol = vec3(1.0, 0.89, 0.72) * 1.95;
        r.saturation = 1.0;
        r.envGain = 1.0;
    }
    return r;
}

vec3 applyDesat(vec3 c, float sat) {
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    return mix(vec3(l), c, sat);
}

// Procedural studio sky with overhead & side softboxes + negative-fill flags
vec3 sampleStudioEnv(vec3 rd, LightRig rig) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Smooth curved cyclorama backdrop
    vec3 lowCol = vec3(0.16, 0.15, 0.145);
    vec3 midCol = vec3(0.32, 0.31, 0.30);
    vec3 topCol = vec3(0.20, 0.21, 0.23);
    vec3 env = y > 0.0
        ? mix(midCol, topCol, pow(max(y, 0.0), 0.65))
        : mix(midCol, lowCol, pow(max(-y, 0.0), 0.55));

    // Softbox 1: Key overhead-right rectangular studio softbox
    vec3 sb1Dir = rig.keyDir;
    vec3 sb1U = safeNormalize(cross(sb1Dir, vec3(0.0, 1.0, 0.0)));
    vec3 sb1V = safeNormalize(cross(sb1U, sb1Dir));
    float d1 = dot(rd, sb1Dir);
    if (d1 > 0.2) {
        vec2 uv1 = vec2(dot(rd, sb1U), dot(rd, sb1V)) / max(d1, 0.2);
        vec2 box1 = smoothstep(vec2(0.46, 0.32), vec2(0.32, 0.20), abs(uv1));
        float softbox1 = box1.x * box1.y;
        env += rig.keyCol * softbox1 * 1.45;
    }

    // Softbox 2: Cool side fill strip softbox
    vec3 sb2Dir = rig.fillDir;
    vec3 sb2U = safeNormalize(cross(sb2Dir, vec3(0.0, 1.0, 0.0)));
    vec3 sb2V = safeNormalize(cross(sb2U, sb2Dir));
    float d2 = dot(rd, sb2Dir);
    if (d2 > 0.2) {
        vec2 uv2 = vec2(dot(rd, sb2U), dot(rd, sb2V)) / max(d2, 0.2);
        vec2 box2 = smoothstep(vec2(0.28, 0.52), vec2(0.16, 0.36), abs(uv2));
        float softbox2 = box2.x * box2.y;
        env += rig.fillCol * softbox2 * 1.25;
    }

    // Softbox 3: Rim / back strip light for crystal internal fire
    vec3 sb3Dir = rig.rimDir;
    vec3 sb3U = safeNormalize(cross(sb3Dir, vec3(0.0, 1.0, 0.0)));
    vec3 sb3V = safeNormalize(cross(sb3U, sb3Dir));
    float d3 = dot(rd, sb3Dir);
    if (d3 > 0.2) {
        vec2 uv3 = vec2(dot(rd, sb3U), dot(rd, sb3V)) / max(d3, 0.2);
        vec2 box3 = smoothstep(vec2(0.55, 0.22), vec2(0.36, 0.12), abs(uv3));
        float softbox3 = box3.x * box3.y;
        env += rig.rimCol * softbox3 * 1.65;
    }

    // Negative-fill dark studio flags on far left & right to carve crisp dark
    // edges in crystal reflections (essential for glass/crystal photography)
    float negFlagL = smoothstep(0.68, 0.90, dot(rd, safeNormalize(vec3(-0.92, 0.10, -0.35))));
    float negFlagR = smoothstep(0.72, 0.92, dot(rd, safeNormalize(vec3(0.92, 0.08, -0.38))));
    env *= (1.0 - 0.72 * max(negFlagL, negFlagR));

    env *= rig.envGain;
    return applyDesat(env, rig.saturation);
}

// -----------------------------------------------------------------------------
// Soft Shadows, Ambient Occlusion & Refracted Caustics
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float res = 1.0;
    float t = mint;
    float ph = 1e10;
    for (int i = 0; i < 42; i++) {
        float h = map(ro + rd * t);
        if (h < 0.0005) {
            return 0.0;
        }
        // Improved continuous penumbra formula (zero stepped rings)
        float y = (h * h) / max(2.0 * ph, 1e-6);
        float d = sqrt(max(h * h - y * y, 0.0));
        res = min(res, k * d / max(0.0001, t - y));
        ph = h;
        t += clamp(h, 0.015, 0.22);
        if (t > maxt || res < 0.005) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Shadow ignoring translucent crystals (for transmitted light / caustic base)
float calcOpaqueShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float grow = getGrow();
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);

    float res = 1.0;
    float t = mint;
    for (int i = 0; i < 24; i++) {
        float h = sdWoodenStick(ro + rd * t, stickA, stickB);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / max(t, 0.001));
        t += clamp(h, 0.02, 0.25);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.075 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.08, 1.0);
}

// Physically inspired refracted caustics cast by the sucrose crystal cluster onto y = 0
vec3 calcBenchCaustics(vec3 p, vec3 L, vec3 lightCol, float grow) {
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);

    vec3 cA = mix(stickA, stickB, 0.30);
    vec3 cB = mix(stickA, stickB, 1.00);

    // Quick ray-capsule proximity test toward light L
    float tMin = 0.04;
    float tMax = 1.85;
    float t = tMin;
    float insidePath = 0.0;
    float minD = 1e5;
    vec3 bestPos = p;
    bool hitCrystal = false;

    for (int i = 0; i < 26; i++) {
        vec3 q = p + L * t;
        float dCap = sdCapsule(q, cA, cB, 0.24 + 0.35 * grow);
        if (dCap > 0.35 && t > 0.6) break;
        float dc = mapCrystalOnly(q);
        if (dc < minD) {
            minD = dc;
            bestPos = q;
        }
        if (dc < 0.0) {
            hitCrystal = true;
            insidePath += 0.065;
            t += 0.065;
        } else {
            t += clamp(dc, 0.025, 0.16);
        }
        if (t > tMax) break;
    }

    if (!hitCrystal && minD > 0.06) {
        return vec3(0.0);
    }

    // Facet normal at the crystal entry/focus point
    vec3 nC = calcCrystalNormal(bestPos);
    vec3 refr = refract(-L, nC, 1.0 / IOR_SUCROSE);
    float focus = pow(max(dot(safeNormalize(refr), vec3(0.0, -1.0, 0.0)), 0.0), 3.0);

    // Crisp faceted caustic web driven by projected crystal normal & interference
    vec2 projUV = bestPos.xz * 7.5 + nC.xz * 2.6;
    float n1 = noise2(projUV);
    float n2 = noise2(projUV * 1.85 + vec2(nC.x * 3.1, -nC.z * 3.1));
    float ridge1 = 1.0 - abs(n1 * 2.0 - 1.0);
    float ridge2 = 1.0 - abs(n2 * 2.0 - 1.0);
    float filament = pow(max(ridge1 * ridge2, 0.0), 2.4) * 2.4;

    // Soft envelope + sharp core filaments
    float edgeMask = smoothstep(0.06, -0.02, minD);
    float thick = clamp(insidePath, 0.05, 0.65);

    // Beer-Lambert amber-gold sucrose transmission tint
    vec3 beer = exp(-vec3(0.22, 0.58, 1.48) * thick * 2.1);

    // Subtle chromatic dispersion fringe on bright caustic lines
    float disp = 0.14 * filament;
    vec3 causticTint = beer * vec3(1.0 + disp, 1.0, max(1.0 - disp * 0.8, 0.2));

    // Opaque wooden stick still blocks caustics where it shadows the bench
    float stickVis = calcOpaqueShadow(p + vec3(0.0, 0.004, 0.0), L, 0.03, 1.8, 14.0);

    float intensity = edgeMask * (0.32 + 1.15 * focus + 0.95 * filament) * stickVis;
    return lightCol * causticTint * intensity * 0.58;
}

// -----------------------------------------------------------------------------
// PBR & Shading Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-6);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float x = clamp(1.0 - cosTheta, 0.0, 1.0);
    float x2 = x * x;
    return F0 + (1.0 - F0) * (x2 * x2 * x);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 Lcol, vec3 albedo, float rough, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 1e-4);
    vec3 H = safeNormalize(L + V);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 kD = (vec3(1.0) - F);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * Lcol * NoL;
}

// -----------------------------------------------------------------------------
// Material Shaders
// -----------------------------------------------------------------------------
vec3 shadeWood(vec3 p, vec3 N, vec3 V, LightRig rig, float grow, bool submerged) {
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);
    float stickLen;
    vec3 lp = toStickLocal(p, stickA, stickB, stickLen);
    float tAlong = clamp(lp.x / max(stickLen, 1e-5), 0.0, 1.0);

    // Fine pale birch/maple wood grain along stick axis
    float ang = safeAtan(lp.z, lp.y);
    float ring = sin(length(lp.yz) * 185.0 + noise2(vec2(lp.x * 6.5, ang * 2.0)) * 5.0);
    float fiber = fbm2(vec2(lp.x * 24.0, ang * 6.0));
    float grain = mix(ring * 0.5 + 0.5, fiber, 0.65);

    vec3 paleWood = mix(vec3(0.76, 0.64, 0.48), vec3(0.60, 0.46, 0.31), grain * 0.65);

    // Wet sugar-syrup soak near the crystal base (tAlong >= 0.24)
    float wetMask = submerged ? 1.0 : smoothstep(0.21, 0.35, tAlong);
    vec3 albedo = mix(paleWood, paleWood * vec3(0.62, 0.54, 0.44), wetMask * 0.78);
    albedo = applyDesat(albedo, rig.saturation);

    float rough = mix(0.56, 0.14, wetMask);
    vec3 F0 = mix(vec3(0.035), vec3(0.045), wetMask);

    float shKey = submerged ? 0.65 : calcSoftShadow(p + N * 0.003, rig.keyDir, 0.015, 2.2, 10.0);
    float ao = submerged ? 0.55 : calcAO(p, N);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, rig.keyDir, rig.keyCol, albedo, rough, F0) * shKey;
    col += evalDirectLight(N, V, rig.fillDir, rig.fillCol, albedo, rough, F0) * (0.4 + 0.6 * ao);
    col += evalDirectLight(N, V, rig.rimDir, rig.rimCol, albedo, rough, F0) * (0.5 + 0.5 * ao);

    // Studio diffuse + glossy wet clearcoat reflection
    vec3 envDiff = sampleStudioEnv(N, rig) * 0.42;
    vec3 envSpec = sampleStudioEnv(reflect(-V, N), rig);
    vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), F0);
    col += (albedo * envDiff + envSpec * Fenv * mix(0.25, 0.95, wetMask)) * ao;

    return col;
}

vec3 shadeBench(vec3 p, vec3 N, vec3 V, LightRig rig, float grow) {
    // Pale warm architectural limestone/plaster studio bench with fine micro-grain
    float micro = fbm2(p.xz * 6.5);
    float fine = noise2(p.xz * 38.0);
    vec3 baseCol = mix(vec3(0.58, 0.56, 0.53), vec3(0.65, 0.63, 0.60), micro * 0.6 + fine * 0.4);

    // Subtle radial studio backdrop falloff so edges stay rich, never blown out
    float rDist = length(p.xz);
    baseCol *= mix(1.0, 0.64, smoothstep(1.2, 5.5, rDist));
    baseCol = applyDesat(baseCol, rig.saturation);

    // Smooth soft contact shadow (no stepped rings)
    float shKey = calcSoftShadow(p + N * 0.003, rig.keyDir, 0.015, 3.2, 7.5);
    float shOpaque = calcOpaqueShadow(p + N * 0.003, rig.keyDir, 0.02, 3.0, 10.0);
    // Translucent crystal shadow is softer and slightly luminous compared to solid wood
    float softShadow = mix(shKey, shOpaque, 0.34);

    float ao = calcAO(p, N);

    // Extra smooth contact shadow directly under the stick & cluster footprint
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);
    float dStickProj = sdCapsule(vec3(p.x, 0.06, p.z), stickA, stickB, 0.05);
    float contactAO = smoothstep(0.0, 0.22, dStickProj);
    ao *= mix(0.52, 1.0, contactAO);

    float rough = 0.68 - 0.10 * fine;
    vec3 F0 = vec3(0.032);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, rig.keyDir, rig.keyCol, baseCol, rough, F0) * softShadow;
    col += evalDirectLight(N, V, rig.fillDir, rig.fillCol, baseCol, rough, F0) * (0.45 + 0.55 * ao);
    col += evalDirectLight(N, V, rig.rimDir, rig.rimCol, baseCol, rough, F0) * (0.35 + 0.65 * ao);

    // Refracted amber sucrose caustics projected onto the bench
    vec3 caustics = calcBenchCaustics(p, rig.keyDir, rig.keyCol, grow);
    if (uLightMode == 3) {
        // Extra rim caustic glow when backlit
        caustics += calcBenchCaustics(p, rig.rimDir, rig.rimCol, grow) * 0.55;
    }
    col += applyDesat(caustics, rig.saturation) * baseCol * 1.45;

    // Studio environment bounce
    vec3 envDiff = sampleStudioEnv(N, rig) * 0.36;
    vec3 envSpec = sampleStudioEnv(reflect(-V, N), rig) * 0.16;
    col += (baseCol * envDiff + envSpec * F_Schlick(max(dot(N, V), 0.0), F0)) * ao;

    return col;
}

vec3 shadeSyrup(vec3 p, vec3 N, vec3 V, LightRig rig, float grow) {
    // Glossy wet amber sugar-syrup meniscus (IOR 1.48)
    float F0_s = 0.0375; // ((1.48-1)/(1.48+1))^2
    vec3 F0 = vec3(F0_s);
    float NoV = max(dot(N, V), 0.0);
    vec3 F = F_Schlick(NoV, F0);

    // Underlying bench or wood seen through thin amber syrup layer
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);
    float dStick = sdWoodenStick(p, stickA, stickB);

    vec3 underCol;
    float syrupThick;
    if (dStick < 0.035 && p.y > 0.04) {
        underCol = shadeWood(p, N, V, rig, grow, true);
        syrupThick = 0.12;
    } else {
        underCol = shadeBench(vec3(p.x, 0.0, p.z), vec3(0.0, 1.0, 0.0), V, rig, grow);
        // Darken wet bench slightly under syrup & add amber Beer-Lambert tint
        syrupThick = 0.18 + p.y * 5.0;
        underCol *= 0.72;
    }

    vec3 beer = exp(-vec3(0.28, 0.68, 1.62) * syrupThick);
    beer = applyDesat(beer, rig.saturation);

    // Crisp wet clearcoat reflections & highlights
    vec3 R = reflect(-V, N);
    vec3 envRefl = sampleStudioEnv(R, rig);

    vec3 spec = vec3(0.0);
    spec += evalDirectLight(N, V, rig.keyDir, rig.keyCol, vec3(0.0), 0.045, F0);
    spec += evalDirectLight(N, V, rig.fillDir, rig.fillCol, vec3(0.0), 0.065, F0);
    spec += evalDirectLight(N, V, rig.rimDir, rig.rimCol, vec3(0.0), 0.045, F0);

    return underCol * beer * (1.0 - F) + envRefl * F * 1.15 + spec * 1.25;
}

// Refractive sucrose crystal shader (IOR 1.54, internal light trapping, Beer-Lambert amber, dispersion)
vec3 shadeCrystal(vec3 p, vec3 N, vec3 V, LightRig rig, float grow) {
    vec3 stickA, stickB;
    getStickEndpoints(grow, stickA, stickB);

    // Subtle sucrose step-growth micro-striations along crystal cleavage faces
    float stickLen;
    vec3 lp = toStickLocal(p, stickA, stickB, stickLen);
    float stria = sin(dot(lp, vec3(52.0, 38.0, 44.0)) + noise3(lp * 18.0) * 1.6) * 0.012;
    vec3 Ns = safeNormalize(N + vec3(stria, -stria * 0.5, stria * 0.7));

    float NoV = max(dot(Ns, V), 0.0);
    float F0_c = 0.0452; // ((1.54 - 1.0)/(1.54 + 1.0))^2
    vec3 F0 = vec3(F0_c);
    vec3 F = F_Schlick(NoV, F0);

    // 1. Exterior reflection & razor-sharp sparkling facet highlights
    vec3 R_ext = reflect(-V, Ns);
    vec3 envRefl = sampleStudioEnv(R_ext, rig);

    // Subtle bench bounce in downward reflections
    if (R_ext.y < 0.0) {
        float tBench = -p.y / min(R_ext.y, -0.02);
        if (tBench > 0.0 && tBench < 4.0) {
            vec3 bp = p + R_ext * tBench;
            vec3 bCol = mix(vec3(0.42, 0.40, 0.38), vec3(0.24, 0.23, 0.22), smoothstep(0.2, 3.0, length(bp.xz)));
            envRefl = mix(envRefl, applyDesat(bCol, rig.saturation), 0.55);
        }
    }

    vec3 specDirect = vec3(0.0);
    specDirect += evalDirectLight(Ns, V, rig.keyDir, rig.keyCol, vec3(0.0), 0.032, F0) * 1.35;
    specDirect += evalDirectLight(Ns, V, rig.fillDir, rig.fillCol, vec3(0.0), 0.048, F0) * 1.15;
    specDirect += evalDirectLight(Ns, V, rig.rimDir, rig.rimCol, vec3(0.0), 0.028, F0) * 1.45;

    // 2. Internal refracted ray march (IOR 1.54) with optical path length,
    // submerged stick intersection, and Total Internal Reflection (TIR) light trapping
    vec3 rdIn = refract(-V, Ns, 1.0 / IOR_SUCROSE);
    if (length(rdIn) < 0.01) {
        rdIn = reflect(-V, Ns);
    } else {
        rdIn = safeNormalize(rdIn);
    }

    vec3 pos = p - Ns * 0.008;
    float opticalDist = 0.0;
    bool hitStickInside = false;
    bool exited = false;
    vec3 exitPos = pos;
    vec3 exitN = -Ns;

    for (int i = 0; i < 20; i++) {
        float dStick = sdWoodenStick(pos, stickA, stickB);
        if (dStick < 0.003) {
            hitStickInside = true;
            break;
        }
        float dC = mapCrystalOnly(pos);
        if (dC > 0.002 && i > 1) {
            exited = true;
            exitPos = pos;
            exitN = calcCrystalNormal(pos);
            break;
        }
        float stepLen = clamp(min(abs(dC), dStick), 0.014, 0.085);
        pos += rdIn * stepLen;
        opticalDist += stepLen;
        if (opticalDist > 0.85) break;
    }

    // Beer-Lambert amber-clear sucrose absorption:
    // thin edges stay gem-clear, thick core glows warm honey-amber
    vec3 sigmaA = vec3(0.22, 0.62, 1.58) * 1.85;
    vec3 transmittance = exp(-sigmaA * max(opticalDist, 0.03));
    transmittance = applyDesat(transmittance, rig.saturation);

    vec3 internalCol = vec3(0.0);

    if (hitStickInside) {
        // See the wet wooden stick refracted through the amber sucrose core
        vec3 stickN = safeNormalize(pos - mix(stickA, stickB, clamp(dot(pos - stickA, stickB - stickA) / max(dot(stickB - stickA, stickB - stickA), 1e-5), 0.0, 1.0)));
        internalCol = shadeWood(pos, stickN, -rdIn, rig, grow, true) * 1.15;
    } else {
        // Exit face: check for Total Internal Reflection (IOR 1.54 -> 1.0)
        vec3 nOut = dot(rdIn, exitN) > 0.0 ? exitN : -exitN;
        vec3 refrOut = refract(rdIn, -nOut, IOR_SUCROSE);
        float cosExit = clamp(dot(-rdIn, -nOut), 0.0, 1.0);
        vec3 F_exit = F_Schlick(cosExit, F0);

        if (length(refrOut) < 0.01) {
            // Total Internal Reflection! Bounce internally for sparkling light trapping
            vec3 tirDir = reflect(rdIn, -nOut);
            vec3 tirEnv = sampleStudioEnv(tirDir, rig);
            // Extra internal amber absorption on second bounce
            vec3 tirBeer = exp(-sigmaA * 0.22);
            internalCol = tirEnv * applyDesat(tirBeer, rig.saturation) * 1.55;
        } else {
            refrOut = safeNormalize(refrOut);
            // Subtle chromatic dispersion across R/G/B (sucrose Abbe ~ 55)
            vec3 rDir = safeNormalize(refrOut + nOut * 0.016);
            vec3 bDir = safeNormalize(refrOut - nOut * 0.016);

            vec3 envR = sampleStudioEnv(rDir, rig);
            vec3 envG = sampleStudioEnv(refrOut, rig);
            vec3 envB = sampleStudioEnv(bDir, rig);
            vec3 refrEnv = vec3(envR.r, envG.g, envB.b);

            // If refracted exit ray hits the studio bench, sample lit bench + caustics
            if (refrOut.y < -0.02 && exitPos.y > 0.005) {
                float tB = -exitPos.y / refrOut.y;
                if (tB > 0.0 && tB < 3.5) {
                    vec3 bp = exitPos + refrOut * tB;
                    vec3 benchRefr = shadeBench(bp, vec3(0.0, 1.0, 0.0), -refrOut, rig, grow);
                    refrEnv = mix(refrEnv, benchRefr, 0.85);
                }
            }

            // Internal reflection component trapped inside the facet
            vec3 tirDir = reflect(rdIn, -nOut);
            vec3 innerRefl = sampleStudioEnv(tirDir, rig) * 1.25;
            internalCol = mix(refrEnv, innerRefl, clamp(F_exit.r * 1.35, 0.0, 0.88));
        }

        // Backlit / forward-scattering internal crystal glow (especially rich in Mode 3)
        float backKey = pow(max(dot(-V, -rig.keyDir), 0.0), 3.0);
        float backRim = pow(max(dot(-V, -rig.rimDir), 0.0), 2.5);
        vec3 sssTint = applyDesat(vec3(1.0, 0.78, 0.42), rig.saturation);
        float sssBoost = (uLightMode == 3) ? 0.58 : 0.24;
        internalCol += (rig.keyCol * backKey + rig.rimCol * backRim) * sssTint * sssBoost * exp(-opticalDist * 1.1);
    }

    // Subtle milky-sugar micro-crystal nucleation veil right next to the stick core
    float distToStick = sdWoodenStick(p, stickA, stickB);
    float veil = exp(-max(distToStick, 0.0) * 11.0) * (0.28 + 0.22 * noise3(p * 28.0));
    vec3 veilCol = applyDesat(vec3(0.95, 0.88, 0.76), rig.saturation) * (0.35 + 0.65 * max(dot(Ns, rig.keyDir), 0.0));
    internalCol = mix(internalCol, veilCol, clamp(veil * 0.45, 0.0, 0.45));

    // Combine refracted body + external reflection + crisp sparkling facet highlights
    vec3 col = internalCol * transmittance * (1.0 - F) + envRefl * F * 1.15 + specDirect;

    // Subtle micro-edge sparkle along sharp cleavage ridges
    float ridge = length(Ns - calcCrystalNormal(p + Ns * 0.004));
    float edgeGlint = smoothstep(0.08, 0.42, ridge) * (0.35 + 0.65 * max(dot(Ns, rig.keyDir), 0.0));
    col += applyDesat(rig.keyCol + rig.rimCol * 0.6, rig.saturation) * edgeGlint * 0.14;

    return col;
}

// -----------------------------------------------------------------------------
// Camera & ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    float grow = getGrow();
    float idleOrbit = sin(uTime * 0.22) * 0.04;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on hero crystal facets, internal reflections & syrup meniscus
        ta = vec3(0.22, 0.14 + 0.16 * grow, -0.02);
        vec3 offset = vec3(0.18, 0.42, 1.08);
        offset.xz = rot2(idleOrbit * 0.7) * offset.xz;
        ro = ta + offset;
        fov = 1.85;
    } else {
        // Hero 3/4 studio framing: full stick, crystal cluster, meniscus & bench caustics
        ta = vec3(-0.06, 0.15 + 0.10 * grow, 0.02);
        vec3 offset = vec3(0.32, 0.96, 2.48);
        offset.xz = rot2(idleOrbit) * offset.xz;
        ro = ta + offset;
        fov = 1.65;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 cw = safeNormalize(ta - ro);
    vec3 cu = safeNormalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = safeNormalize(cross(cu, cw));
    vec3 rd = safeNormalize(uv.x * cu + uv.y * cv + fov * cw);

    LightRig rig = getLightRig();
    float grow = getGrow();

    // Primary raymarch
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00055 * (1.0 + t * 0.35)) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;
        int mat = classifyMaterial(p);

        if (mat == MAT_BENCH) {
            col = shadeBench(p, N, V, rig, grow);
        } else if (mat == MAT_WOOD) {
            col = shadeWood(p, N, V, rig, grow, false);
        } else if (mat == MAT_SYRUP) {
            col = shadeSyrup(p, N, V, rig, grow);
        } else {
            col = shadeCrystal(p, N, V, rig, grow);
        }

        // Gentle studio atmospheric perspective into cyclorama horizon
        float fog = 1.0 - exp(-0.012 * t * t);
        vec3 bgCol = sampleStudioEnv(rd, rig);
        col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
    } else {
        col = sampleStudioEnv(rd, rig);
    }

    // Subtle lens vignette (keeps corners soft, never crushes to 0)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.80, 1.0);

    // Calibrated exposure + ACES filmic tone mapping (hero lum safely in 15..235)
    col *= 0.92;
    col = acesFilm(max(col, vec3(0.0)));
    // Soft floor lift so 0% pixels hit pure 0 black
    col = mix(vec3(0.018), vec3(0.965), col);

    // sRGB gamma encode
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
