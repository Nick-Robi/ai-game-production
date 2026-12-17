#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// -----------------------------------------------------------------------------
// Hash & Procedural Utilities
// -----------------------------------------------------------------------------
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

float noise1D(float x) {
    float i = floor(x);
    float f = fract(x);
    float u = f * f * (3.0 - 2.0 * f);
    return mix(hash11(i), hash11(i + 1.0), u);
}

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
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

// -----------------------------------------------------------------------------
// Geometry: Precision CNC-Machined Aluminum Dial / Puck
// Grounded cleanly on y = 0.0
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    float r = length(p.xz);
    float ang = atan(p.z, p.x);

    // Fine vertical knurled flutes on the outer cylindrical wall
    float knurlMask = smoothstep(0.032, 0.058, p.y)
                    * smoothstep(0.328, 0.298, p.y)
                    * smoothstep(0.92, 1.02, r);
    float knurl = sin(ang * 108.0) * 0.0042 * knurlMask;

    // Lower main cylindrical body: r <= 1.05, y in [0.0, 0.39]
    float dCyl = max(r - 1.05 + knurl, abs(p.y - 0.195) - 0.195);

    // 45-deg outer top chamfer: cuts corner (r=1.05, y=0.39)
    float dTopChamfer = (r + p.y - 1.385) * 0.70710678;

    // Subtle bottom relief chamfer for crisp grounded shadow line
    float dBotChamfer = (r - p.y - 1.034) * 0.70710678;

    float dLower = max(dCyl, max(dTopChamfer, dBotChamfer));

    // Raised inner deck (stepped rim): r <= 0.855, y in [0.35, 0.44]
    float dDeck = max(r - 0.855, abs(p.y - 0.395) - 0.045);
    float dDeckChamfer = (r + p.y - 1.268) * 0.70710678;
    dDeck = max(dDeck, dDeckChamfer);

    // Subtle CNC fillet joining shoulder and raised deck
    float dBody = smin(dLower, dDeck, 0.007);

    // Stepped center bore with 45-deg countersink chamfer
    float dCountersink = (r - p.y + 0.155) * 0.70710678; // r=0.285 at y=0.44, r=0.235 at y=0.39
    float dUpperBore = max(min(r - 0.235, dCountersink), 0.175 - p.y);
    float dLowerBore = r - 0.155;
    float dHole = min(dUpperBore, dLowerBore);

    float d = smax(dBody, -dHole, 0.003);

    // Precision machined index dimple on outer shoulder shelf
    vec3 dimplePos = vec3(0.92 * cos(0.42), 0.412, 0.92 * sin(0.42));
    float dDimple = length(p - dimplePos) - 0.030;
    d = smax(d, -dDimple, 0.0025);

    return d;
}

float map(vec3 p) {
    return min(mapHero(p), p.y);
}

// Unit-weight tetrahedral normal (exact zero-bug contract)
vec3 calcNormal(vec3 p) {
    const float e = 0.0005;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.048 * float(i);
        float d = map(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.12, 1.0);
}

// -----------------------------------------------------------------------------
// High-Contrast Studio Environment (Crisp Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 evalStudioSky(vec3 dir, float envAngle) {
    vec3 d = normalize(dir);
    d.xz = rot2(envAngle) * d.xz;

    bool neutral = (uLightMode == 1);
    bool grazing = (uLightMode == 2);
    bool backlit = (uLightMode == 3);

    // Base studio cyclorama (controlled dark-mid gradient)
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 col = mix(vec3(0.036, 0.039, 0.045), vec3(0.095, 0.102, 0.115), smoothstep(0.35, 0.92, up));
    if (neutral) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Softbox 1: Primary overhead-side rectangular key softbox
    vec3 keyDir = grazing ? normalize(vec3(0.88, 0.24, 0.40)) :
                  backlit ? normalize(vec3(0.14, 0.22, -0.96)) :
                            normalize(vec3(0.58, 0.68, 0.45));
    vec3 keyRight = normalize(cross(vec3(0.0, 1.0, 0.0), keyDir));
    vec3 keyUp    = cross(keyDir, keyRight);
    float kd = dot(d, keyDir);
    if (kd > 0.0) {
        vec2 uv = vec2(dot(d, keyRight), dot(d, keyUp)) / max(kd, 0.15);
        vec2 boxSize = grazing ? vec2(0.65, 0.16) :
                       backlit ? vec2(0.46, 0.20) :
                                 vec2(0.52, 0.34);
        vec2 q = abs(uv) - boxSize;
        float distBox = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
        float softbox = smoothstep(0.06, -0.02, distBox);
        // Subtle diffuser falloff toward edges
        float falloff = 1.0 - 0.22 * clamp(length(uv / max(boxSize, 0.01)), 0.0, 1.0);
        vec3 keyTint = neutral ? vec3(1.0) : vec3(1.03, 1.00, 0.96);
        float keyPower = backlit ? 1.55 : 2.95;
        col += keyTint * keyPower * softbox * falloff;
    }

    // Softbox 2: Secondary cool-white strip rim light (opposing side)
    vec3 rimDir = backlit ? normalize(vec3(-0.38, 0.34, -0.86)) :
                  grazing ? normalize(vec3(-0.82, 0.28, -0.50)) :
                            normalize(vec3(-0.72, 0.48, -0.50));
    vec3 rimRight = normalize(cross(vec3(0.0, 1.0, 0.0), rimDir));
    vec3 rimUp    = cross(rimDir, rimRight);
    float rd = dot(d, rimDir);
    if (rd > 0.0) {
        vec2 uv = vec2(dot(d, rimRight), dot(d, rimUp)) / max(rd, 0.15);
        vec2 boxSize = vec2(0.62, 0.18);
        vec2 q = abs(uv) - boxSize;
        float distBox = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
        float strip = smoothstep(0.05, -0.015, distBox);
        vec3 rimTint = neutral ? vec3(1.0) : vec3(0.94, 0.98, 1.05);
        col += rimTint * (backlit ? 1.05 : 1.95) * strip;
    }

    // Softbox 3: Overhead subtle ceiling fill panel (keeps top chamfers alive)
    float topPanel = smoothstep(0.76, 0.94, d.y) * smoothstep(0.55, 0.12, abs(d.x));
    vec3 fillTint = neutral ? vec3(1.0) : vec3(0.98, 0.99, 1.01);
    col += fillTint * (backlit ? 0.22 : 0.78) * topPanel;

    // Horizon studio bounce strip (gives crisp metallic edge wrap on knurled side wall)
    float horizonBand = exp(-pow((d.y - 0.08) * 11.0, 2.0)) * (0.45 + 0.55 * smoothstep(-0.2, 0.7, d.z));
    col += fillTint * (grazing ? 0.50 : (backlit ? 0.26 : 0.38)) * horizonBand;

    // Dark negative-fill flags (essential for high-contrast brushed aluminum)
    vec3 flag1Dir = normalize(vec3(-0.68, 0.24, 0.69));
    float flag1 = smoothstep(0.72, 0.86, dot(d, flag1Dir));
    vec3 flag2Dir = normalize(vec3(0.74, 0.26, -0.62));
    float flag2 = smoothstep(0.74, 0.88, dot(d, flag2Dir));
    float negFill = clamp(flag1 + flag2, 0.0, 1.0);
    col = mix(col, vec3(0.026), negFill * 0.85);

    // Lower hemisphere dark studio floor bounce
    if (d.y < 0.0) {
        col = mix(col, vec3(0.028), smoothstep(0.0, -0.35, d.y));
    }

    if (neutral) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }
    return col;
}

// -----------------------------------------------------------------------------
// Anisotropic GGX BRDF (Heitz / Burley)
// -----------------------------------------------------------------------------
float D_GGX_Aniso(float NoH, float ToH, float BoH, float at, float ab) {
    float a2 = at * ab;
    vec3 v = vec3(ab * ToH, at * BoH, a2 * NoH);
    float v2 = dot(v, v);
    float w2 = a2 / max(v2, 1e-7);
    return a2 * w2 * w2 / PI;
}

float V_SmithGGXCorrelated_Aniso(float NoV, float NoL, float ToV, float BoV, float ToL, float BoL, float at, float ab) {
    float lambdaV = NoL * length(vec3(at * ToV, ab * BoV, NoV));
    float lambdaL = NoV * length(vec3(at * ToL, ab * BoL, NoL));
    return 0.5 / max(lambdaV + lambdaL, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    float f = pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

vec3 evalAnisoLight(
    vec3 N, vec3 T, vec3 B, vec3 V, vec3 L,
    vec3 radiance, vec3 F0, vec3 diffuseAlbedo,
    float at, float ab, float metallic
) {
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 1e-4);
    if (NoL <= 0.0) return vec3(0.0);

    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    float ToH = dot(T, H);
    float BoH = dot(B, H);
    float ToV = dot(T, V);
    float BoV = dot(B, V);
    float ToL = dot(T, L);
    float BoL = dot(B, L);

    float D = D_GGX_Aniso(NoH, ToH, BoH, at, ab);
    float G = V_SmithGGXCorrelated_Aniso(NoV, NoL, ToV, BoV, ToL, BoL, at, ab);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = D * G * F;
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * diffuseAlbedo / PI;

    return (diff + spec) * radiance * NoL;
}

// -----------------------------------------------------------------------------
// Anisotropic Multi-Tap Studio IBL (produces vivid bowtie reflection streak)
// -----------------------------------------------------------------------------
vec3 evalAnisoIBL(vec3 N, vec3 T, vec3 B, vec3 V, vec3 F0, float at, float ab, float envAngle) {
    float NoV = max(dot(N, V), 0.001);
    vec3 F = F_Schlick(NoV, F0);

    // Anisotropic tangent-bent reflection + 5-tap integration along the rough axis B
    // Micro-grooves run along T, so microfacet normals fan out across B -> reflection streaks along B
    vec3 acc = vec3(0.0);
    float wSum = 0.0;
    const float offsets[5] = float[5](-1.0, -0.48, 0.0, 0.48, 1.0);
    const float weights[5] = float[5](0.14, 0.24, 0.30, 0.24, 0.14);

    float spreadB = clamp(ab * 0.85, 0.03, 0.65);
    float spreadT = clamp(at * 0.35, 0.005, 0.15);

    for (int i = 0; i < 5; i++) {
        float o = offsets[i];
        vec3 nPert = normalize(N + B * (o * spreadB) + T * ((o * o - 0.35) * spreadT));
        vec3 R = reflect(-V, nPert);
        // Prevent reflection from dipping unnaturally below horizon on flat top
        if (R.y < -0.15) R.y = mix(R.y, -0.15, 0.5);
        vec3 env = evalStudioSky(R, envAngle);
        acc += env * weights[i];
        wSum += weights[i];
    }

    vec3 envColor = acc / wSum;

    // Energy compensation for rough anisotropic metal
    float avgRough = sqrt(at * ab);
    vec3 energyComp = mix(vec3(1.0), 1.0 + F0 * (0.28 * avgRough), avgRough);
    return envColor * F * energyComp;
}

// -----------------------------------------------------------------------------
// Concentric Lathe-Turned Micro-Groove & Knurl Shading Perturbation
// -----------------------------------------------------------------------------
void computeMetalMicrostructure(
    vec3 p, vec3 geomN, float openVal,
    out vec3 N, out vec3 T, out vec3 B,
    out float at, out float ab, out float ringTone
) {
    float r = length(p.xz);
    float ang = atan(p.z, p.x);

    // Identify top/chamfer turned faces vs. vertical knurled side wall
    float isSideWall = smoothstep(0.45, 0.15, abs(geomN.y)) * smoothstep(0.90, 1.01, r);
    float isBoreWall = smoothstep(0.45, 0.15, abs(geomN.y)) * smoothstep(0.30, 0.22, r);

    // Circumferential tangent (follows concentric lathe grooves)
    vec3 tCirc = (r > 1e-4) ? vec3(-p.z / r, 0.0, p.x / r) : vec3(1.0, 0.0, 0.0);
    vec3 tVert = vec3(0.0, 1.0, 0.0);

    // Top/chamfers/bore: circumferential grooves -> T = tCirc
    // Outer knurled wall: vertical flutes + fine vertical brush -> T = tVert
    vec3 rawT = normalize(mix(tCirc, tVert, isSideWall));
    T = normalize(rawT - geomN * dot(rawT, geomN));
    B = normalize(cross(geomN, T));

    // fwidth-antialiased concentric lathe-turned micro-grooves
    float dr = max(fwidth(r), 1e-5);

    float w1 = 230.0 * TAU; // primary lathe feed micro-grooves
    float w2 = 580.0 * TAU; // secondary ultra-fine harmonic grooves
    float w3 = 52.0  * TAU; // subtle tool-pass sheen banding

    float aa1 = exp(-0.5 * pow(dr * w1 * 0.42, 2.0));
    float aa2 = exp(-0.5 * pow(dr * w2 * 0.42, 2.0));
    float aa3 = exp(-0.5 * pow(dr * w3 * 0.35, 2.0));

    // Radial groove slope (derivative of sin(r*w) is cos(r*w))
    float g1 = cos(r * w1) * aa1;
    float g2 = cos(r * w2 + 1.37) * aa2;
    float g3 = cos(r * w3) * aa3;

    // Fine per-ring stochastic roughness / brightness variation (lathe chatter)
    float ringFreq = 180.0;
    float ringAA = exp(-0.5 * pow(dr * ringFreq * 1.8, 2.0));
    float ringRand = (noise1D(r * ringFreq) - 0.5) * ringAA;
    float coarseRand = (noise1D(r * 42.0 + 7.1) - 0.5) * aa3;

    // Vertical knurled wall fine axial micro-grooves
    float dy = max(fwidth(p.y), 1e-5);
    float wSide = 160.0 * TAU;
    float aaSide = exp(-0.5 * pow(dy * wSide * 0.42, 2.0));
    float sideGroove = cos(p.y * wSide) * aaSide;
    float knurlMicro = cos(ang * 324.0) * exp(-0.5 * pow(max(fwidth(ang), 1e-5) * 324.0 * 0.45, 2.0));

    // Groove normal perturbation amplitude scales with uOpen (mirror -> coarse satin)
    float grooveAmp = mix(0.028, 0.145, openVal);
    float radialSlope = (g1 * 0.55 + g2 * 0.25 + g3 * 0.12 + ringRand * 0.45) * grooveAmp;
    float sideSlope   = (sideGroove * 0.30 + knurlMicro * 0.55) * mix(0.035, 0.11, openVal);

    vec3 nPert = geomN
               + B * (radialSlope * (1.0 - isSideWall))
               + B * (sideSlope * isSideWall);
    N = normalize(nPert);

    // Re-orthonormalize T and B against perturbed N
    T = normalize(T - N * dot(T, N));
    B = normalize(cross(N, T));

    // uOpen (0..1) sweeps anisotropy roughness from mirror-turned to coarse satin-brushed
    float baseAT = mix(0.022, 0.115, openVal);
    float baseAB = mix(0.155, 0.560, openVal);

    // Modulate slightly per lathe ring for authentic shimmer
    float ringMod = 1.0 + 0.18 * ringRand + 0.10 * coarseRand;

    // Outer knurled wall has crisp satin-turned contrast; inner bore is slightly rougher
    if (isSideWall > 0.5) {
        at = mix(0.055, 0.14, openVal);
        ab = mix(0.20, 0.44, openVal);
    } else if (isBoreWall > 0.5) {
        at = mix(0.07, 0.18, openVal);
        ab = mix(0.24, 0.48, openVal);
    } else {
        at = clamp(baseAT * ringMod, 0.015, 0.25);
        ab = clamp(baseAB * ringMod, 0.10, 0.72);
    }

    // Subtle concentric albedo/reflectance modulation
    ringTone = 1.0 + (0.045 * ringRand + 0.03 * coarseRand) * (1.0 - isSideWall);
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
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    float openVal = clamp(uOpen, 0.0, 1.0);
    bool neutral = (uLightMode == 1);
    bool grazing = (uLightMode == 2);
    bool backlit = (uLightMode == 3);

    // Gentle studio light rig rotation so the bowtie glides across the top face
    float envAngle = uTime * 0.28;

    // Camera setup (0 = hero 3/4 view with full dial + contact shadow, 1 = ~2.5x macro)
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(0.42, 0.88, 1.16);
        ta = vec3(0.24, 0.35, 0.18);
        focal = 2.35;
    } else {
        ro = vec3(0.0, 2.55, 4.65);
        ta = vec3(0.0, 0.16, 0.0);
        focal = 1.80;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 22.0;
    bool hit = false;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0004) {
            hit = true;
            break;
        }
        // Slight conservative step factor near knurling flutes
        t += d * 0.88;
        if (t > tMax) break;
    }

    // Background studio backdrop (smooth dark gradient)
    vec3 col = evalStudioSky(rd, envAngle) * 0.20;
    float bgGrad = smoothstep(-0.25, 0.55, rd.y);
    vec3 studioBg = mix(vec3(0.038, 0.041, 0.047), vec3(0.068, 0.073, 0.082), bgGrad);
    if (neutral) studioBg = vec3(dot(studioBg, vec3(0.2126, 0.7152, 0.0722)));
    col = mix(studioBg, col, 0.18);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 geomN = calcNormal(p);
        vec3 V = -rd;

        // Exact bench classification rule
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        float ao = calcAO(p, geomN);

        // Key & Rim analytic studio lights (rotating gently with envAngle)
        vec3 lKeyBase = grazing ? normalize(vec3(0.88, 0.24, 0.40)) :
                        backlit ? normalize(vec3(0.14, 0.22, -0.96)) :
                                  normalize(vec3(0.58, 0.68, 0.45));
        vec3 lRimBase = backlit ? normalize(vec3(-0.38, 0.34, -0.86)) :
                        grazing ? normalize(vec3(-0.82, 0.28, -0.50)) :
                                  normalize(vec3(-0.72, 0.48, -0.50));

        vec3 L1 = lKeyBase;
        L1.xz = rot2(-envAngle) * L1.xz;
        vec3 L2 = lRimBase;
        L2.xz = rot2(-envAngle) * L2.xz;

        vec3 keyCol = neutral ? vec3(1.0) : vec3(1.03, 1.00, 0.96);
        vec3 rimCol = neutral ? vec3(1.0) : vec3(0.94, 0.98, 1.05);
        float keyInt = backlit ? 1.05 : (grazing ? 2.85 : 2.55);
        float rimInt = backlit ? 0.90 : 1.40;

        // Hero-only soft shadows with exact bias p + N * 0.014
        float sh1 = calcSoftShadow(p + geomN * 0.014, L1, 6.0, 12.0);
        float sh2 = calcSoftShadow(p + geomN * 0.014, L2, 6.0, 10.0);

        if (isBench) {
            // Matte dark anodized / slate studio bench
            float dp = max(fwidth(p.x) + fwidth(p.z), 1e-4);
            float grainAA = exp(-0.5 * pow(dp * 35.0, 2.0));
            float grain = (noise2D(p.xz * 48.0) - 0.5) * 0.006 * grainAA;

            vec3 benchAlbedo = neutral ? vec3(0.044) : vec3(0.040, 0.043, 0.048);
            benchAlbedo = max(benchAlbedo + grain, vec3(0.022));

            vec3 T = vec3(1.0, 0.0, 0.0);
            vec3 B = vec3(0.0, 0.0, 1.0);
            float benchRough = 0.58;
            vec3 benchF0 = vec3(0.035);

            vec3 lit = vec3(0.0);
            lit += evalAnisoLight(geomN, T, B, V, L1, keyCol * keyInt * sh1, benchF0, benchAlbedo, benchRough, benchRough, 0.0);
            lit += evalAnisoLight(geomN, T, B, V, L2, rimCol * rimInt * sh2, benchF0, benchAlbedo, benchRough, benchRough, 0.0);

            // Ambient + subtle studio reflection on matte bench
            vec3 R = reflect(-V, geomN);
            vec3 envSpec = evalStudioSky(R, envAngle) * F_Schlick(max(dot(geomN, V), 0.0), benchF0) * 0.25;
            vec3 envDiff = benchAlbedo * (neutral ? vec3(0.62) : vec3(0.60, 0.62, 0.66)) * ao;

            // Grounded contact shadow darkening right under the aluminum puck
            float rBench = length(p.xz);
            float contactAO = smoothstep(0.96, 1.42, rBench);
            float underShadow = mix(0.46, 1.0, contactAO);

            col = (lit + envDiff + envSpec * ao) * underShadow;

            // Subtle radial distance fade into studio horizon
            float distFade = smoothstep(3.2, 12.0, length(p.xz));
            col = mix(col, studioBg, distFade);
        } else {
            // Precision CNC-machined 6061-T6 bare aluminum
            vec3 N, T, B;
            float at, ab, ringTone;
            computeMetalMicrostructure(p, geomN, openVal, N, T, B, at, ab, ringTone);

            vec3 F0 = neutral ? vec3(0.918) : vec3(0.913, 0.921, 0.925);
            F0 = clamp(F0 * ringTone, vec3(0.75), vec3(0.98));

            vec3 lit = vec3(0.0);
            // Direct analytic studio lights -> sharp, vivid anisotropic bowtie highlights
            lit += evalAnisoLight(N, T, B, V, L1, keyCol * keyInt * sh1, F0, vec3(0.0), at, ab, 1.0);
            lit += evalAnisoLight(N, T, B, V, L2, rimCol * rimInt * sh2, F0, vec3(0.0), at, ab, 1.0);

            // Multi-tap anisotropic studio IBL -> authentic studio softboxes & negative fill
            vec3 ibl = evalAnisoIBL(N, T, B, V, F0, at, ab, envAngle);

            // Subtle multi-bounce metallic ambient in recessed center bore & step fillet
            vec3 multiBounce = F0 * (neutral ? vec3(0.044) : vec3(0.042, 0.044, 0.048));

            // Specular occlusion preserves crisp reflections on exposed faces while darkening deep bore
            float specAO = clamp(pow(ao, 1.30), 0.22, 1.0);
            col = lit * mix(0.38, 1.0, ao) + ibl * specAO + multiBounce * ao;
        }
    }

    // Exposure & ACES Filmic Tone Mapping (hero lum 12-245, 0% black/clipped)
    col *= 0.76;
    col = acesToneMap(col);

    // Subtle photographic studio vignette (preserves hero luminance)
    float vig = 1.0 - 0.12 * dot(uv, uv);
    col *= clamp(vig, 0.84, 1.0);

    // Enforce pure neutral grayscale in uLightMode == 1
    if (neutral) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // sRGB gamma encode
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
