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
// Constants & Material IDs
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float Y_SHEET = 0.72;
const float X_HALF  = 1.42;
const float Z_HALF  = 0.88;

const float MAT_BENCH         = 0.0;
const float MAT_MEMBRANE      = 1.0;
const float MAT_DARK_ANODIZED = 2.0;
const float MAT_BRUSHED_ALUM  = 3.0;

// -----------------------------------------------------------------------------
// Hash & Procedural Micro-Noise
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2D(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylinderY(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCylinderX(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.yz), p.x)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCappedConeY(vec3 p, float h, float r1, float r2) {
    vec2 q = vec2(length(p.xz), p.y);
    vec2 k1 = vec2(r2, h);
    vec2 k2 = vec2(r2 - r1, 2.0 * h);
    vec2 ca = vec2(q.x - min(q.x, (q.y < 0.0) ? r1 : r2), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / dot(k2, k2), 0.0, 1.0);
    float s = (cb.x < 0.0 && ca.y < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(dot(ca, ca), dot(cb, cb)));
}

// Exact, branch-cut-free 2D distance to a rolled circular lip arc.
// Starts tangent to horizontal at (0,0) and curls toward (-x, dir*y) up to thetaMax < PI.
float sdArcLip(vec2 p, float R, float thetaMax, float dir) {
    if (R < 1e-4 || thetaMax < 1e-3) {
        return length(p);
    }
    vec2 c = vec2(0.0, dir * R);
    vec2 v = p - c;
    float a = atan(-v.x, -dir * v.y);
    if (a >= 0.0 && a <= thetaMax) {
        return abs(length(v) - R);
    }
    vec2 p0 = vec2(0.0, 0.0);
    vec2 p1 = vec2(-R * sin(thetaMax), dir * R * (1.0 - cos(thetaMax)));
    return min(length(p - p0), length(p - p1));
}

// -----------------------------------------------------------------------------
// Crack Kinematics & Membrane Parameters
// -----------------------------------------------------------------------------
float getOpen() {
    float base = clamp(uOpen, 0.0, 1.0);
    float tremor = 0.008 * sin(uTime * 1.45) * (0.4 + 0.6 * base);
    return clamp(base + tremor, 0.0, 1.0);
}

float getCrackTipZ(float openVal) {
    // Propagates from front (+0.42) across the sheet to (-0.56) as uOpen goes 0..1
    return mix(0.42, -0.56, openVal);
}

float getCrackCenterX(float z, float zTip) {
    float s = max(z - zTip, 0.0);
    // Subtle organic micro-meander along the propagating tear path
    return 0.016 * sin(z * 3.1 + 0.5) * smoothstep(0.0, 0.45, s);
}

// Half-gap opening between the two torn lips behind the tip
float getCrackGap(float sp, float openVal) {
    float wOpen = mix(0.24, 0.56, openVal);
    // Crisp razor-sharp V-cusp right at sp=0 transitioning smoothly to wide separation
    return wOpen * sp * (0.34 + 0.66 * smoothstep(0.0, 0.65, sp)) / (0.65 + 0.45 * sp);
}

// Out-of-plane curl radius for rolled lip trailing behind tip
float getCurlRadius(float sp, float openVal, float scale) {
    float rMax = mix(0.072, 0.132, openVal) * scale;
    return rMax * smoothstep(0.0, 0.68, sp) * pow(clamp(sp * 1.25, 0.0, 1.0), 0.35);
}

// Stress-concentrated thinning & crazing field around the crack tip
float getStressField(vec3 p, float openVal) {
    vec3 q = p - vec3(0.0, Y_SHEET, 0.0);
    float zTip = getCrackTipZ(openVal);
    float xc = getCrackCenterX(q.z, zTip);
    float dx = q.x - xc;
    float s = q.z - zTip; // s < 0 is ahead of the crack tip

    // Butterfly / kidney-shaped Mode-I stress halo ahead of the crack tip
    float rAhead = length(vec2(dx * 0.92, (s + 0.075) * 1.15));
    float ang = atan(abs(dx), max(-s, 0.001));
    float lobe = 1.0 + 0.28 * sin(ang * 2.0);
    float tipHalo = exp(-rAhead * rAhead * (9.5 / (lobe * lobe))) * smoothstep(0.18, -0.02, s);

    // Tight intense core right at the razor-sharp crack tip
    float rCore = length(vec2(dx * 1.15, s * 1.35));
    float tipCore = exp(-rCore * rCore * 38.0);

    // Subtle stretched edge rim along the torn curled lips
    float sp = max(s, 0.0);
    float gap = getCrackGap(sp, openVal);
    float edgeDist = abs(abs(dx) - gap);
    float lipStrain = exp(-edgeDist * edgeDist * 65.0) * smoothstep(0.0, 0.12, sp) * 0.42;

    return clamp(tipHalo * 0.85 + tipCore * 0.95 + lipStrain, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Tearing Membrane SDF (Hero Elastomer Sheet)
// -----------------------------------------------------------------------------
float mapMembraneHalf(vec3 q, float side, float openVal, float zTip) {
    float zClamped = clamp(q.z, -Z_HALF, Z_HALF);
    float dz = abs(q.z) - Z_HALF;

    float xc = getCrackCenterX(zClamped, zTip);
    float s = zClamped - zTip;
    float sp = max(s, 0.0);

    // Right half (side = +1) curls UP (+1); Left half (side = -1) curls DOWN (-1)
    // producing authentic mixed Mode-III / Mode-I out-of-plane rolled lips.
    float dir = side;
    float curlScale = (side > 0.0) ? 1.0 : 0.86;

    float gap = getCrackGap(sp, openVal);
    float R = getCurlRadius(sp, openVal, curlScale);
    float thetaMax = mix(0.68, 0.91, openVal) * PI * smoothstep(0.0, 0.62, sp);

    // Horizontal coordinate u = 0 at the tangent join between flat sheet and rolled lip
    float xStart = gap + R;
    float u = side * (q.x - xc) - xStart;
    float uMax = (X_HALF + 0.04 - side * xc) - xStart;

    // Smooth Mode-III anti-symmetric out-of-plane peel decaying cleanly toward fixed clamps
    float distFromTear = clamp(side * (q.x - xc) / X_HALF, 0.0, 1.0);
    float clampDecay = pow(1.0 - distFromTear, 1.85);
    float mode3Y = side * mix(0.032, 0.072, openVal) * smoothstep(0.0, 0.55, sp) * clampDecay;

    // Subtle elastic tension dimple & Poisson ripples near the crack tip
    float rTip = length(vec2(q.x - xc, s));
    float tensionWave = 0.0055 * sin(zClamped * 12.0 - side * q.x * 5.0)
                      * exp(-rTip * 2.4) * smoothstep(-0.35, 0.25, s) * clampDecay;
    float catenary = -0.014 * (1.0 - pow(clamp(q.x / X_HALF, -1.0, 1.0), 2.0));

    float yl = q.y - mode3Y - tensionWave - catenary;

    // Distance to flat tensioned sheet portion
    float uClamped = clamp(u, 0.0, max(uMax, 0.0));
    float dFlat = length(vec2(u - uClamped, yl));

    // Distance to smoothly curled out-of-plane rolled lip
    float dArc = sdArcLip(vec2(u, yl), R, thetaMax, dir);
    float dCross = (sp > 1e-4) ? min(dFlat, dArc) : dFlat;

    // Combine with finite Z extent
    float d3 = length(vec2(dCross, max(dz, 0.0)));

    // Local sheet half-thickness: thins sharply in the stress-concentrated halo ahead of tip
    float rHalo = length(vec2((q.x - xc) * 0.95, s + 0.05));
    float thinFactor = exp(-rHalo * rHalo * 12.0) * smoothstep(0.22, -0.05, s);
    float halfT = 0.022 * (1.0 - 0.50 * thinFactor);

    // Subtle rolled bead along the free lip edge for tactile specular catch
    if (sp > 0.01) {
        vec2 pEnd = vec2(-R * sin(thetaMax), dir * R * (1.0 - cos(thetaMax)));
        float dTipLip = length(vec2(u, yl) - pEnd);
        halfT += 0.0035 * exp(-dTipLip * dTipLip * 160.0);
    }

    return d3 - halfT;
}

float mapMembrane(vec3 p) {
    vec3 q = p - vec3(0.0, Y_SHEET, 0.0);
    // Cheap bounding box early-out for fast raymarching & shadows
    float dBox = sdRoundBox(q, vec3(X_HALF + 0.14, 0.42, Z_HALF + 0.14), 0.02);
    if (dBox > 0.25) return dBox;

    float openVal = getOpen();
    float zTip = getCrackTipZ(openVal);

    float dRight = mapMembraneHalf(q,  1.0, openVal, zTip);
    float dLeft  = mapMembraneHalf(q, -1.0, openVal, zTip);
    // Conservative Lipschitz factor (0.72) accounts for smooth Z-gradient of gap/curl
    return min(dRight, dLeft) * 0.72;
}

// -----------------------------------------------------------------------------
// Opposing Laboratory Tensile Grips & Bench Stanchions
// -----------------------------------------------------------------------------
vec2 mapHardware(vec3 p) {
    // Symmetric left & right laboratory grips
    vec3 s = vec3(abs(p.x), p.y, p.z);

    // 1. Dark anodized aluminum clamping jaw plates (upper & lower)
    float dJawTop = sdRoundBox(s - vec3(1.56, Y_SHEET + 0.068, 0.0), vec3(0.18, 0.048, 0.94), 0.012);
    float dJawBot = sdRoundBox(s - vec3(1.56, Y_SHEET - 0.068, 0.0), vec3(0.18, 0.048, 0.94), 0.012);
    // Thin dark grip spacer bridging jaws behind the membrane
    float dJawBack = sdRoundBox(s - vec3(1.66, Y_SHEET, 0.0), vec3(0.08, 0.065, 0.92), 0.010);
    // Heavy chamfered base plate anchored on studio bench (y = 0)
    float dBase = sdRoundBox(s - vec3(1.88, 0.036, 0.0), vec3(0.32, 0.036, 0.52), 0.010);
    // Side stiffening gusset on pedestal
    float dGusset = sdRoundBox(s - vec3(1.88, 0.16, 0.0), vec3(0.20, 0.12, 0.06), 0.012);

    float dDark = min(min(dJawTop, dJawBot), min(dJawBack, min(dBase, dGusset)));

    // 2. Brushed silver aluminum clevis, tension rod, stanchion column & clamping bolts
    float dClevis = sdRoundBox(s - vec3(1.86, Y_SHEET, 0.0), vec3(0.14, 0.105, 0.34), 0.018);
    float dRod = sdCylinderX(s - vec3(2.14, Y_SHEET, 0.0), 0.046, 0.22);
    float dCollar = sdCylinderX(s - vec3(2.04, Y_SHEET, 0.0), 0.068, 0.04);
    float dPost = sdCylinderY(s - vec3(1.88, Y_SHEET * 0.5, 0.0), 0.072, Y_SHEET * 0.5 - 0.02);
    float dFlange = sdCappedConeY(s - vec3(1.88, 0.10, 0.0), 0.045, 0.13, 0.085);

    // 4 socket-head stainless clamping bolts along the upper jaw
    float bz = clamp(round((s.z + 0.225) / 0.45) * 0.45 - 0.225, -0.675, 0.675);
    float dBolts = sdCylinderY(vec3(s.x - 1.56, s.y - (Y_SHEET + 0.124), s.z - bz), 0.034, 0.018);

    // 2 base mounting bolts
    float bmz = (s.z >= 0.0) ? 0.36 : -0.36;
    float dBaseBolts = sdCylinderY(vec3(s.x - 1.88, s.y - 0.082, s.z - bmz), 0.032, 0.014);

    float dAlum = min(min(dClevis, min(dRod, dCollar)), min(min(dPost, dFlange), min(dBolts, dBaseBolts)));

    if (dDark < dAlum) {
        return vec2(dDark, MAT_DARK_ANODIZED);
    }
    return vec2(dAlum, MAT_BRUSHED_ALUM);
}

// -----------------------------------------------------------------------------
// Scene SDFs (Hero-only & Full Scene with Studio Bench)
// -----------------------------------------------------------------------------
vec2 mapHero(vec3 p) {
    float dMem = mapMembrane(p);
    vec2 hw = mapHardware(p);
    if (dMem < hw.x) {
        return vec2(dMem, MAT_MEMBRANE);
    }
    return hw;
}

vec2 mapScene(vec3 p) {
    vec2 hero = mapHero(p);
    if (p.y < hero.x) {
        return vec2(p.y, MAT_BENCH);
    }
    return hero;
}

// Zero-bug rule (1): Unit-weight tetrahedral normals
vec3 calcNormalHero(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e).x +
        k.yyx * mapHero(p + k.yyx * e).x +
        k.yxy * mapHero(p + k.yxy * e).x +
        k.xxx * mapHero(p + k.xxx * e).x
    );
}

// Zero-bug rule (3): Clean hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t).x;
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 9.0) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Translucent shadow transmission estimate for bench caustics under the elastomer
float calcMembraneShadow(vec3 ro, vec3 rd) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 40; i++) {
        float h = mapMembrane(ro + rd * t);
        if (h < 0.001) return 0.0;
        res = min(res, 8.0 * h / t);
        t += max(h, 0.02);
        if (t > 5.0) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.025 + 0.085 * float(i);
        float d = mapScene(pos + h * nor).x;
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.12, 1.0);
}

// 3-tap subsurface thickness probe inside the elastomer along direction dir
float sampleThickness(vec3 p, vec3 dir) {
    float accum = 0.0;
    float d1 = mapMembrane(p + dir * 0.028);
    float d2 = mapMembrane(p + dir * 0.068);
    float d3 = mapMembrane(p + dir * 0.135);
    accum += max(-d1, 0.0) * 1.4 + max(-d2, 0.0) * 1.1 + max(-d3, 0.0) * 0.8;
    // Also factor proximity to opposite face
    float openAir = clamp((d1 + d2) * 5.0, 0.0, 1.0);
    return clamp(0.18 + accum * 9.0 - openAir * 0.12, 0.04, 1.4);
}

// -----------------------------------------------------------------------------
// High-Contrast Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd) {
    float up = clamp(rd.y, -1.0, 1.0);
    // Clean studio cyclorama base (non-black floor so no crushed shadows)
    vec3 col = mix(vec3(0.08, 0.085, 0.095), vec3(0.20, 0.21, 0.23), smoothstep(-0.2, 0.85, up));

    // Mode-dependent softbox placement
    vec3 keyBoxDir = normalize(vec3(-0.52, 0.76, 0.38));
    vec3 rimBoxDir = normalize(vec3( 0.68, 0.56, -0.48));
    vec3 backBoxDir = normalize(vec3(0.0, 0.28, -0.96));

    if (uLightMode == 2) {
        // Grazing raking softbox
        keyBoxDir = normalize(vec3(-0.88, 0.26, 0.39));
        rimBoxDir = normalize(vec3( 0.85, 0.34, -0.40));
    } else if (uLightMode == 3) {
        // Strong backlit softbox
        keyBoxDir = normalize(vec3(-0.35, 0.60, 0.72));
        backBoxDir = normalize(vec3(0.08, 0.32, -0.94));
    }

    // Rectangular overhead/key softbox
    float kDot = dot(rd, keyBoxDir);
    float keyBox = smoothstep(0.84, 0.93, kDot);
    // Rim softbox
    float rDot = dot(rd, rimBoxDir);
    float rimBox = smoothstep(0.86, 0.94, rDot);
    // Rear backlit strip softbox
    float bDot = dot(rd, backBoxDir);
    float backBox = smoothstep(0.76, 0.89, bDot);

    // Negative-fill studio flags (dark sculptural contrast strips on sides)
    float negFlagL = smoothstep(0.68, 0.86, dot(rd, normalize(vec3(-0.92, 0.12, -0.35))));
    float negFlagR = smoothstep(0.72, 0.88, dot(rd, normalize(vec3( 0.90, 0.08,  0.42))));
    col *= (1.0 - 0.58 * max(negFlagL, negFlagR));

    vec3 keyTint  = (uLightMode == 1) ? vec3(1.0) : vec3(1.02, 0.98, 0.93);
    vec3 rimTint  = (uLightMode == 1) ? vec3(1.0) : vec3(0.90, 0.95, 1.04);
    vec3 backTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.05, 0.94, 0.82);

    float keyPower  = (uLightMode == 3) ? 1.1 : 2.35;
    float rimPower  = (uLightMode == 2) ? 2.1 : 1.55;
    float backPower = (uLightMode == 3) ? 3.8 : 0.75;

    col += keyTint  * keyBox  * keyPower;
    col += rimTint  * rimBox  * rimPower;
    col += backTint * backBox * backPower;

    // Subtle overhead studio ceiling strip
    float strip = smoothstep(0.90, 0.97, rd.y) * smoothstep(0.65, 0.15, abs(rd.x));
    col += vec3(0.95) * strip * 1.1;

    if (uLightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }
    return col;
}

// -----------------------------------------------------------------------------
// PBR GGX Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxV = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxL = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / (ggxV + ggxL + 1e-5);
}

vec3 F_Schlick(float u, vec3 f0) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - u, 0.0, 1.0), 5.0);
}

vec3 evalDirectPBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, float metal, vec3 f0) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.012);
    float D = D_GGX(NoH, a);
    float Vis = V_SmithGGX(NoV, NoL, a);
    vec3 F = F_Schlick(VoH, f0);

    vec3 spec = D * Vis * F;
    vec3 kD = (1.0 - F) * (1.0 - metal);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * lightCol * NoL;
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
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Lighting Setup by uLightMode
// -----------------------------------------------------------------------------
void getLightRig(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol) {
    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting
        keyDir  = normalize(vec3(-0.50, 0.78, 0.38));
        keyCol  = vec3(2.85);
        fillDir = normalize(vec3( 0.68, 0.52, 0.52));
        fillCol = vec3(0.85);
        backDir = normalize(vec3( 0.12, 0.42, -0.90));
        backCol = vec3(1.55);
    } else if (uLightMode == 2) {
        // Grazing raking light skimming membrane & curled lips
        keyDir  = normalize(vec3(-0.88, 0.28, 0.38));
        keyCol  = vec3(3.40, 3.15, 2.85);
        fillDir = normalize(vec3( 0.78, 0.44, 0.44));
        fillCol = vec3(0.65, 0.72, 0.85);
        backDir = normalize(vec3( 0.35, 0.32, -0.88));
        backCol = vec3(1.90, 1.65, 1.35);
    } else if (uLightMode == 3) {
        // Dramatic warm backlit transmission
        keyDir  = normalize(vec3(-0.35, 0.64, 0.68));
        keyCol  = vec3(1.35, 1.32, 1.28);
        fillDir = normalize(vec3( 0.65, 0.48, 0.58));
        fillCol = vec3(0.55, 0.62, 0.75);
        backDir = normalize(vec3( 0.05, 0.36, -0.93));
        backCol = vec3(4.80, 3.90, 2.90);
    } else {
        // Mode 0: Hero museum studio rig
        keyDir  = normalize(vec3(-0.50, 0.78, 0.38));
        keyCol  = vec3(2.95, 2.84, 2.68);
        fillDir = normalize(vec3( 0.68, 0.52, 0.52));
        fillCol = vec3(0.76, 0.84, 0.96);
        backDir = normalize(vec3( 0.12, 0.42, -0.90));
        backCol = vec3(2.10, 1.80, 1.48);
    }
}

// -----------------------------------------------------------------------------
// Main Shading
// -----------------------------------------------------------------------------
vec3 shade(vec3 p, vec3 ro, vec3 rd, float dHero, float matID) {
    // Zero-bug rule (2): Bench hit detection
    bool isBench = (p.y <= dHero + 0.001);
    vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormalHero(p);
    vec3 V = -rd;

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol;
    getLightRig(keyDir, keyCol, fillDir, fillCol, backDir, backCol);

    // Zero-bug rule (3): Clean hero-only soft shadow with bias p + N * 0.014
    float shKey  = calcSoftShadow(p + N * 0.014, keyDir, 10.0);
    float shBack = calcSoftShadow(p + N * 0.014, backDir, 8.0);
    float ao = calcAO(p, N);

    vec3 col = vec3(0.0);

    if (isBench) {
        // Studio laboratory bench surface (matte-satin architectural stone/slate)
        float grain = fbm2(p.xz * 4.5);
        float fine  = noise2D(p.xz * 28.0);
        // Subtle laboratory calibration grid lines etched very faintly on bench
        vec2 gridUV = abs(fract(p.xz * 2.0 + 0.5) - 0.5);
        float gridLine = 1.0 - smoothstep(0.004, 0.014, min(gridUV.x, gridUV.y));
        float gridFade = exp(-dot(p.xz, p.xz) * 0.14);

        vec3 benchAlbedo = mix(vec3(0.25, 0.255, 0.265), vec3(0.31, 0.315, 0.325), grain);
        benchAlbedo *= (0.97 + 0.06 * fine);
        benchAlbedo = mix(benchAlbedo, benchAlbedo * 0.88, gridLine * gridFade * 0.45);
        if (uLightMode == 1) {
            float g = dot(benchAlbedo, vec3(0.299, 0.587, 0.114));
            benchAlbedo = vec3(g);
        }

        float rough = mix(0.46, 0.62, grain);
        vec3 f0 = vec3(0.04);

        // Colored amber-red translucent shadow transmission under the elastomer!
        float shMemKey = calcMembraneShadow(p + N * 0.014, keyDir);
        vec3 shadowTintKey = vec3(shKey);
        if (uLightMode != 1) {
            // Where membrane casts shadow (shMemKey < 1) and hardware doesn't fully block
            float memMask = (1.0 - shMemKey) * smoothstep(1.52, 1.28, abs(p.x));
            vec3 amberTransmit = vec3(0.56, 0.14, 0.05) * (uLightMode == 3 ? 0.55 : 0.42);
            shadowTintKey = mix(vec3(shKey), max(vec3(shKey), amberTransmit), memMask);
        } else {
            float memMask = (1.0 - shMemKey) * smoothstep(1.52, 1.28, abs(p.x));
            shadowTintKey = mix(vec3(shKey), max(vec3(shKey), vec3(0.24)), memMask);
        }

        col += evalDirectPBR(N, V, keyDir, keyCol, benchAlbedo, rough, 0.0, f0) * shadowTintKey;
        col += evalDirectPBR(N, V, fillDir, fillCol, benchAlbedo, rough, 0.0, f0) * (0.45 + 0.55 * ao);
        col += evalDirectPBR(N, V, backDir, backCol, benchAlbedo, rough, 0.0, f0) * (0.35 + 0.65 * shBack);

        // Ambient & softbox bench reflection
        vec3 R = reflect(-V, N);
        vec3 envRefl = sampleStudioEnv(R);
        vec3 envDiff = sampleStudioEnv(N);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), f0);
        col += benchAlbedo * envDiff * 0.36 * ao;
        col += envRefl * F * mix(0.32, 0.12, rough) * ao;

        // Subtle studio radial vignette on far bench
        float distFade = exp(-dot(p.xz, p.xz) * 0.032);
        vec3 bgCol = sampleStudioEnv(rd);
        col = mix(bgCol, col, clamp(distFade, 0.0, 1.0));
    } else if (matID < 1.5) {
        // -----------------------------------------------------------------
        // MAT_MEMBRANE: Translucent Amber-Red Latex / Silicone Elastomer
        // -----------------------------------------------------------------
        float openVal = getOpen();
        float stress = getStressField(p, openVal);

        // Subtle micro-molded elastomer surface grain perturbation
        float g1 = noise2D(p.xz * 42.0 + p.y * 15.0);
        float g2 = noise2D(p.xz * 85.0 - p.y * 22.0);
        vec3 microN = normalize(vec3(g1 - 0.5, 0.0, g2 - 0.5));
        N = normalize(N + microN * mix(0.016, 0.038, stress));

        // Rich amber-red base shifting to pale stretched thinning halo at crack tip
        vec3 deepAmberRed = vec3(0.46, 0.055, 0.022);
        vec3 warmAmber    = vec3(0.84, 0.24, 0.055);
        vec3 paleHalo     = vec3(0.96, 0.68, 0.50);

        float thickness = sampleThickness(p, -keyDir);
        float thickBack = sampleThickness(p, -backDir);

        vec3 albedo = mix(deepAmberRed, warmAmber, clamp(0.45 - thickness * 0.35, 0.0, 1.0));
        // Pale stretched stress-whitening halo ahead of crack tip & along torn lip
        albedo = mix(albedo, paleHalo, smoothstep(0.12, 0.92, stress) * 0.86);

        if (uLightMode == 1) {
            // Pure neutral grayscale preserving thinning-halo contrast
            float luma = mix(0.24, 0.78, smoothstep(0.12, 0.92, stress));
            albedo = vec3(luma);
        }

        // Glossy elastomer surface (slightly micro-crazed in peak stress halo)
        float roughPrimary = mix(0.14, 0.27, stress);
        float roughSheen   = 0.42;
        vec3 f0 = vec3(0.044); // Silicone/latex IOR ~1.52

        // Direct PBR lighting (dual-lobe specular: crisp primary + soft elastomer sheen)
        col += evalDirectPBR(N, V, keyDir,  keyCol,  albedo, roughPrimary, 0.0, f0) * (0.28 + 0.72 * shKey);
        col += evalDirectPBR(N, V, fillDir, fillCol, albedo, roughPrimary, 0.0, f0) * ao;
        col += evalDirectPBR(N, V, backDir, backCol, albedo, roughPrimary, 0.0, f0) * (0.35 + 0.65 * shBack);

        // Secondary broader specular sheen for wet elastomer depth
        vec3 Hk = normalize(V + keyDir);
        float specSheen = D_GGX(max(dot(N, Hk), 0.0), roughSheen * roughSheen) * 0.06 * max(dot(N, keyDir), 0.0);
        col += keyCol * specSheen * (0.35 + 0.65 * shKey);

        // Warm Subsurface Scattering & Beer-Lambert Transmission
        vec3 sigmaT = (uLightMode == 1) ? vec3(2.4) : vec3(1.15, 4.10, 8.20);
        // Thinning halo transmits dramatically more light!
        float effThickKey  = thickness * mix(1.0, 0.34, stress);
        float effThickBack = thickBack * mix(1.0, 0.30, stress);

        vec3 transKey  = exp(-effThickKey  * sigmaT);
        vec3 transBack = exp(-effThickBack * sigmaT);

        // Forward-scattered backlit glow (strongest along curled lips & thin crack-tip halo)
        float fwdBack = pow(clamp(dot(V, normalize(-backDir + N * 0.42)), 0.0, 1.0), 3.0);
        float fwdKey  = pow(clamp(dot(V, normalize(-keyDir  + N * 0.42)), 0.0, 1.0), 3.0);
        float wrapBack = clamp((dot(-N, backDir) + 0.55) / 1.55, 0.0, 1.0);
        float wrapKey  = clamp((dot( N, keyDir)  + 0.45) / 1.45, 0.0, 1.0);

        float sssBoost = (uLightMode == 3) ? 1.55 : 0.85;
        vec3 sssTint = (uLightMode == 1) ? vec3(0.68) : mix(vec3(1.0, 0.36, 0.09), vec3(1.0, 0.72, 0.48), stress);

        vec3 sss = vec3(0.0);
        sss += backCol * transBack * (0.28 * wrapBack + 0.85 * fwdBack) * sssTint * sssBoost;
        sss += keyCol  * transKey  * (0.16 * wrapKey  + 0.42 * fwdKey)  * sssTint * 0.65;
        // Internal scatter glow from the studio bench bounce below
        sss += vec3(0.28, 0.14, 0.07) * (uLightMode == 1 ? vec3(0.22) / vec3(0.28, 0.14, 0.07) : vec3(1.0))
             * transKey * clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * 0.45;
        col += sss * (0.45 + 0.55 * ao);

        // Crisp studio softbox reflections & Fresnel rim on curled rolled lips
        vec3 R = reflect(-V, N);
        vec3 envRefl = sampleStudioEnv(R);
        vec3 envDiff = sampleStudioEnv(N);
        float NoV = max(dot(N, V), 0.0);
        vec3 F = F_Schlick(NoV, f0);

        col += albedo * envDiff * 0.22 * ao;
        col += envRefl * F * mix(1.05, 0.65, roughPrimary) * (0.5 + 0.5 * ao);
    } else if (matID < 2.5) {
        // -----------------------------------------------------------------
        // MAT_DARK_ANODIZED: Satin Dark-Anodized Laboratory Jaw & Base
        // -----------------------------------------------------------------
        float micro = fbm2(p.xz * 26.0 + p.y * 18.0);
        vec3 albedo = mix(vec3(0.09, 0.095, 0.105), vec3(0.12, 0.125, 0.135), micro);
        if (uLightMode == 1) {
            albedo = vec3(dot(albedo, vec3(0.299, 0.587, 0.114)));
        }
        float rough = mix(0.28, 0.38, micro);
        float metal = 0.78;
        vec3 f0 = mix(vec3(0.04), albedo, metal);

        col += evalDirectPBR(N, V, keyDir,  keyCol,  albedo, rough, metal, f0) * shKey;
        col += evalDirectPBR(N, V, fillDir, fillCol, albedo, rough, metal, f0) * ao;
        col += evalDirectPBR(N, V, backDir, backCol, albedo, rough, metal, f0) * (0.3 + 0.7 * shBack);

        vec3 R = reflect(-V, N);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), f0);
        col += sampleStudioEnv(R) * F * 0.65 * ao;
        col += albedo * sampleStudioEnv(N) * 0.25 * ao;
    } else {
        // -----------------------------------------------------------------
        // MAT_BRUSHED_ALUM: Brushed Silver Aluminum Clevis, Post & Bolts
        // -----------------------------------------------------------------
        float brush = noise2D(vec2(p.z * 95.0, p.x * 12.0 + p.y * 12.0));
        vec3 albedo = mix(vec3(0.68, 0.70, 0.73), vec3(0.78, 0.80, 0.83), brush);
        if (uLightMode == 1) {
            albedo = vec3(dot(albedo, vec3(0.299, 0.587, 0.114)));
        }
        float rough = mix(0.20, 0.30, brush);
        float metal = 0.92;
        vec3 f0 = mix(vec3(0.04), albedo, metal);

        col += evalDirectPBR(N, V, keyDir,  keyCol,  albedo, rough, metal, f0) * shKey;
        col += evalDirectPBR(N, V, fillDir, fillCol, albedo, rough, metal, f0) * ao;
        col += evalDirectPBR(N, V, backDir, backCol, albedo, rough, metal, f0) * (0.35 + 0.65 * shBack);

        vec3 R = reflect(-V, N);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), f0);
        col += sampleStudioEnv(R) * F * 0.78 * ao;
        col += albedo * sampleStudioEnv(N) * 0.12 * ao;
    }

    return col;
}

// -----------------------------------------------------------------------------
// Camera Setup (uCamMode: 0 = Hero, 1 = ~2.5x Macro on Crack Tip)
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    float openVal = getOpen();
    float zTip = getCrackTipZ(openVal);

    if (uCamMode == 1) {
        // ~2.5x macro close-up focused directly on the propagating crack tip & curled lips
        ta = vec3(0.02, Y_SHEET + 0.02, zTip + 0.14);
        ro = ta + vec3(0.58, 0.78, 1.02);
        fov = 1.85;
    } else {
        // Hero 3/4 studio view framing both lab grips, membrane, tear & bench shadow
        ta = vec3(0.0, 0.58, 0.04);
        ro = vec3(1.18, 2.02, 2.86);
        fov = 1.65;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    float matID = -1.0;
    bool hit = false;

    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        vec2 res = mapScene(p);
        if (res.x < 0.0006) {
            matID = res.y;
            hit = true;
            break;
        }
        t += res.x;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p).x;
        col = shade(p, ro, rd, dHero, matID);
    } else {
        col = sampleStudioEnv(rd);
    }

    // Subtle photographic vignette (never crushes hero or edges to black)
    vec2 qv = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * qv.x * qv.y * (1.0 - qv.x) * (1.0 - qv.y), 0.18);
    col *= vig;

    // ACES Filmic Tone Mapping + sRGB Gamma
    col = acesToneMap(col * 0.92);
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    // Subtle 8-bit dither to prevent studio backdrop banding
    float dither = (hash12(gl_FragCoord.xy) - 0.5) / 255.0;
    col = clamp(col + dither, 0.0, 1.0);

    fragColor = vec4(col, 1.0);
}
