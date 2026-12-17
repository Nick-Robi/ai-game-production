#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-07-fern-frond
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 07 · fern_frond — Compound fern frond (Polystichum / Dryopteris) with
//                   coherent central rachis & staggered tapered pinnae
// =============================================================================
// Botanical structure:
//   - Gracefully arching, slightly S-curved central rachis (stipe + axis)
//     tapering continuously from the scaly basal stipe to the delicate apex.
//   - O(1) periodic domain-folded evaluation of staggered pinnae on both sides
//     (left & right shifted by half-period, checking only local neighbor cells
//     k-1, k, k+1 — zero O(N) all-pairs loops!).
//   - Lanceolate overall frond envelope: basal pinnae shorter, broadest at
//     ~32% length, tapering smoothly to an acuminate pinnatifid apex.
//   - Each pinna has scalloped/pinnule-lobed margins, its own tapering costa
//     (midvein) joining cleanly into the central rachis, and pinnate venation.
//
// Documented entry points:
//   float rachisX(float z)
//   float rachisY(float z)
//   void  evalFernFrond(vec3 p, out float dTotal, out float part, out vec4 attr)
//   vec3  leafNormal(vec3 p, float eps)
//   vec3  shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale)
//   void  main()
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform float uWindStrength; // 0 = original still study, 1 = full gust
uniform vec3 uWindDirection; // object-space direction; zero selects the showcase wind
uniform vec3 uWindWaveVector; // world-space cycles per unit; zero = simultaneous arrival
uniform vec3 uWindAnchorWorld; // world position of the planted frond
uniform highp uint uWindID; // persistent instance ID
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightPreset;
uniform vec3  uLightDir;
uniform float uExposure;
uniform int   uDebugMode;

out vec4 fragColor;

const float PI = 3.14159265359;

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

float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

vec2 boxIntersect(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 inv = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-7))) * 1e-7);
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    return vec2(max(max(tsm.x, tsm.y), tsm.z), min(min(tbg.x, tbg.y), tbg.z));
}

// Coherent central rachis spine: z in [-0.95, 0.96] (stipe [-0.95, -0.62], blade [-0.62, 0.96])
float rachisX(float z) {
    float u = clamp((z + 0.95) / 1.91, 0.0, 1.0);
    return 0.055 * sin(u * PI * 1.15 - 0.35);
}

float rachisY(float z) {
    float u = clamp((z + 0.95) / 1.91, 0.0, 1.0);
    return 0.16 * sin(u * PI * 0.86) - 0.12 * u * u * u;
}

// Inlined subset of common/wind.glsl for standalone shader hosts.
float windSpringHarmonic(float phase, float n) {
    float ratio = n / 3.35;
    float realPart = 1. - ratio * ratio;
    float loss = 2. * .24 * ratio;
    return (realPart * cos(n * phase) + loss * sin(n * phase))
           / (realPart * realPart + loss * loss);
}

// Returns dimensionless bend, axial roll (radians) and dimensionless edge flex.
vec3 windResponse(float seconds, float period, float intensity, float flutterPhase) {
    float strength = clamp(intensity, 0., 1.);
    if (strength == 0. || period <= 0.) return vec3(0.);
    float phase = 6.28318530718 * (mod(seconds, period) / period);
    float gust = .5 - .5 * cos(phase);
    gust *= gust;
    gust *= gust;
    // sin(phase/2)^8, expanded into four harmonics. Each harmonic gets
    // its own amplitude and phase lag, so the stalk recoils on release.
    float bend = (35. - 56.*windSpringHarmonic(phase,1.) + 28.*windSpringHarmonic(phase,2.)
                  - 8.*windSpringHarmonic(phase,3.) + windSpringHarmonic(phase,4.)) / 128.;
    float load = strength * gust;
    float flutter = smoothstep(.18, .76, load);
    return vec3(strength * bend,
                    .16 * load + .43 * flutter * sin(8.*phase + flutterPhase - .55),
                    flutter * sin(8.*phase + flutterPhase - 1.18));
}

// Deterministic [0,1) variate. Keep the same persistent ID through reordering/LOD.
float windTrait(highp uint id, highp uint stream) {
    highp uint x = id * 747796405u + stream * 2891336453u + 1u;
    x ^= x >> 16u;
    x *= 2246822519u;
    x ^= x >> 13u;
    x *= 3266489917u;
    x ^= x >> 16u;
    return float(x >> 8u) / 16777216.;
}

// waveVector points downwind, in gust cycles per world unit. Its reciprocal
// magnitude is the distance between fronts. Use the same field for all leaves.
// One period contains one main gust. The envelope repeats after three gusts.
vec3 windInstanceSample(float seconds, float period, float intensity,
                        vec3 restAnchorWorld, vec3 waveVector, highp uint persistentID) {
    if (period <= 0. || intensity <= 0.) return vec3(0.);
    float cycles = mod(seconds, 3. * period) / period - dot(restAnchorWorld, waveVector);
    float envelope = .84 + .16*cos(2.09439510239 * cycles);
    float lag = .035 * (windTrait(persistentID, 0u) - .5);
    float flutterPhase = 6.28318530718 * windTrait(persistentID, 1u);
    vec3 response = windResponse((cycles-lag)*period, period,
                                 clamp(intensity, 0., 1.) * envelope, flutterPhase);
    response.x *= mix(.82, 1.18, windTrait(persistentID, 2u));
    response.yz *= mix(.75, 1.25, windTrait(persistentID, 3u));
    return response;
}

mat3 windFrame(vec3 axis, vec3 direction) {
    float axisLength = length(axis);
    vec3 z = axisLength > 0.0 ? axis / axisLength : vec3(0., 0., 1.);
    vec3 y = direction - z * dot(direction, z);
    if (dot(y, y) <= 1e-10 * dot(direction, direction)) {
        vec3 ref = abs(z.y) < .9 ? vec3(0., 1., 0.) : vec3(1., 0., 0.);
        y = ref - z * dot(ref, z);
    }
    y = normalize(y);
    return mat3(cross(y, z), y, z);
}

float windTransverseLoad(mat3 frame, vec3 direction) {
    float speed = length(direction);
    if (speed == 0.) return 0.;
    return min(1., length(cross(frame[2], direction / speed)));
}

// pose.x is tip displacement in object units, pose.y is tip twist in radians.
// The two ends join constant poses with zero first derivative.
vec2 windSection(float station, float span, vec2 pose) {
    return span > 0. ? pose * smoothstep(0., span, station) : vec2(0.);
}

vec2 windRotate(vec2 p, float angle) {
    float c = cos(angle), s = sin(angle);
    return mat2(c, s, -s, c) * p;
}

vec3 windRestPoint(vec3 point, vec3 anchor, mat3 frame, float span, vec2 pose) {
    if (span <= 0. || all(equal(pose, vec2(0.)))) return point;
    vec3 p = transpose(frame) * (point - anchor);
    if (p.z <= 0.) return point;
    vec2 section = windSection(p.z, span, pose);
    p.xy = windRotate(p.xy - vec2(0., section.x), -section.y);
    return anchor + frame * p;
}

// queryRadius bounds transverse distance over the entire marched WORLD
// region (in the same coordinate system as the anchor), including empty space.
float windMarchScale(float queryRadius, float span, vec2 pose) {
    if (span <= 0.) return 1.;
    float shear = (1.5 / span) * (abs(pose.x)
                + abs(pose.y) * (max(0., queryRadius) + abs(pose.x)));
    return 2. / (sqrt(4. + shear * shear) + shear);
}

const vec3 fernMin = vec3(-.62,-.24,-1.04);
const vec3 fernMax = vec3(.62,.30,1.06);
const float fernSpan = 1.76;
vec3 fernAnchor;
mat3 fernFrame;
vec2 fernPose = vec2(0.);
vec2 pinnaResponse = vec2(0.);
vec3 fernPadding = vec3(0.);
float fernStep = 1.;

void prepareFernWind() {
    if (uWindStrength <= 0.) return;
    fernAnchor = vec3(rachisX(-.81),rachisY(-.81),-.81);
    vec3 flow = any(notEqual(uWindDirection,vec3(0.))) ? normalize(uWindDirection) : normalize(vec3(.44,.82,.26));
    fernFrame = windFrame(vec3(0.,0.,1.),flow);
    vec3 gust = windInstanceSample(uTime,5.,uWindStrength,uWindAnchorWorld,uWindWaveVector,uWindID);
    fernPose = vec2(.31*gust.x,.33*gust.y)*windTransverseLoad(fernFrame,flow);
    pinnaResponse = vec2(.20*flow.y*gust.x,.12*flow.x*gust.z);
    // Per-pinna shear leaves x and z unchanged. Its maximum slope is
    // 1.5 times the amplitude coefficient, independent of pinna length.
    float amplitude = abs(pinnaResponse.x)+abs(pinnaResponse.y);
    float flexPad = .44*amplitude;
    vec2 extent = max(abs(fernMin.xy-fernAnchor.xy),abs(fernMax.xy-fernAnchor.xy));
    float turnPad = (length(extent)+flexPad)*min(2.,abs(fernPose.y));
    fernPadding = abs(fernFrame[1]*fernPose.x)+vec3(flexPad+turnPad,flexPad+turnPad,0.);
    fernStep = windMarchScale(length(extent+fernPadding.xy),fernSpan,fernPose)/(1.+1.5*amplitude);
}

vec3 fernRestPoint(vec3 p) {
    return uWindStrength > 0. ? windRestPoint(p,fernAnchor,fernFrame,fernSpan,fernPose) : p;
}

float pinnaLift(float station, float pinnaLength, float side, float lengthJitter) {
    // The same stable variation that shapes each pinna also varies compliance.
    float compliance = .84 + .15*clamp((lengthJitter-.955)/.09,0.,1.);
    return pinnaLength*compliance*(pinnaResponse.x+side*pinnaResponse.y)
           * smoothstep(0.,1.,station);
}

// Evaluate one side's staggered pinnae using 3 local cell neighbors (O(1) per pixel)
void evalPinnaSide(vec3 p, float sideSign, inout float dPinnae, inout float bestVein, inout float bestThick, inout float bestSideY, inout float bestU) {
    const float Z0 = -0.58;
    const float Z1 =  0.90;
    const float PITCH = 0.098;
    float stagger = (sideSign > 0.0) ? 0.0 : 0.48 * PITCH;

    float sweepEstimate = mix(0.24, 0.62, clamp((p.z - Z0) / (Z1 - Z0), 0.0, 1.0));
    float baseZ = p.z - max(sideSign * (p.x - rachisX(p.z)), 0.0) * tan(sweepEstimate);
    float kCenter = clamp(floor((baseZ - Z0 - stagger) / PITCH + 0.5), 0.0, 15.0);

    for (int dk = -1; dk <= 1; dk++) {
        float k = kCenter + float(dk);
        float zAttach = Z0 + stagger + k * PITCH;
        if (zAttach < Z0 - 0.02 || zAttach > Z1 + 0.02) continue;

        float uFrond = clamp((zAttach - Z0) / (Z1 - Z0), 0.0, 1.0);
        // Pinna length envelope: lance-shaped, widest around u=0.28, tapering to tip
        float lenEnv = sin(pow(uFrond, 0.62) * PI) * mix(0.68, 1.0, smoothstep(0.0, 0.18, uFrond));
        float jLen = 1.0 + (hash11(k * 13.7 + sideSign * 7.1) - 0.5) * 0.09;
        float L = max(0.42 * lenEnv * jLen, 0.032);

        // Pinna sweep angle: more perpendicular at base, sweeping forward toward apex
        float sweep = mix(0.24, 0.62, uFrond) + (hash11(k * 23.1 + sideSign * 3.7) - 0.5) * 0.06;
        float cs = cos(sweep), sn = sin(sweep);

        vec3 origin = vec3(rachisX(zAttach), rachisY(zAttach), zAttach);
        vec3 d = p - origin;
        // Local pinna coordinates: s along pinna outward, w across pinna, h vertical
        float sx = d.x * sideSign;
        float s = sx * cs + d.z * sn;
        float w = d.z * cs - sx * sn;

        // Slight graceful forward sickle curve along each pinna
        w -= 0.038 * (s / max(L, 0.05)) * (s / max(L, 0.05)) * L;

        float sNorm = clamp(s / L, 0.0, 1.0);
        // Tapered pinna half-width with pinnule-like crenulate/serrate lobes
        float baseW = mix(0.034, 0.015, uFrond) * (1.0 - 0.84 * pow(sNorm, 1.15)) * smoothstep(-0.02, 0.08, sNorm);
        // Pinnule lobing along pinna length (number of lobes scales with pinna length)
        float nLobes = max(3.0, floor(L * 24.0));
        float lobePhase = sNorm * nLobes * PI;
        float pinnule = (0.5 + 0.5 * cos(lobePhase * 2.0)) * 0.34 * baseW * smoothstep(0.05, 0.18, sNorm) * smoothstep(-0.98, -0.78, -(sNorm));
        // Subtle auricle on acroscopic (forward) edge near base
        float auricle = (w > 0.0) ? 0.010 * exp(-pow(abs(sNorm - 0.10) / 0.08, 2.0)) * (1.0 - 0.6 * uFrond) : 0.0;
        float halfW = baseW + pinnule + auricle;

        float ds = max(-s - 0.008, s - L);
        float dw = abs(w) - halfW;
        float d2 = max(ds, dw);
        if (ds > 0.0 && dw > 0.0) d2 = length(vec2(ds, dw));
        d2 *= 0.85;

        // Pinna vertical camber: slight upward V lift from rachis + gentle outer droop
        float pinY = 0.028 * sin(sNorm * PI * 0.85) - 0.022 * sNorm * sNorm * (L / 0.42);
        // Costa (pinna midrib) + subtle pinnule veinlets
        float costaW = mix(0.0055, 0.0014, sNorm);
        float costa = exp(-(w * w) / (costaW * costaW)) * smoothstep(-1.0, -0.9, -(sNorm));
        float subV = exp(-pow(abs(sin(lobePhase)), 2.0) * 18.0) * smoothstep(0.003, 0.012, abs(w)) * 0.45;
        float vMask = max(costa, subV);
        float vH = costa * mix(0.0038, 0.0010, sNorm) + subV * 0.0010;

        float halfT = mix(0.0046, 0.0024, sNorm) + vH * 0.6;
        if (uWindStrength > 0.) pinY += pinnaLift(sNorm,L,sideSign,jLen);
        float dy = d.y - pinY;
        float ridge = vH * (dy >= 0.0 ? 0.35 : 1.05);
        float dSlab = abs(dy) - (halfT + ridge);

        vec2 box2 = vec2(d2, dSlab);
        float dPin = (min(max(box2.x, box2.y), 0.0) + length(max(box2, 0.0)) - 0.0012) * 0.82;

        if (dPin < dPinnae) {
            dPinnae = dPin;
            bestVein = vMask;
            bestThick = halfT * 2.0;
            bestSideY = sign(dy + 1e-6);
            bestU = uFrond;
        }
    }
}

void evalFernFrond(vec3 p, out float dTotal, out float part, out vec4 attr) {
    p = fernRestPoint(p);
    // Central rachis (stipe + axis)
    float zc = clamp(p.z, -0.94, 0.95);
    float uR = clamp((zc + 0.94) / 1.89, 0.0, 1.0);
    vec3 cl = vec3(rachisX(zc), rachisY(zc), zc);
    float rad = mix(0.017, 0.0032, pow(uR, 0.78));
    float dRachis = length(p - cl) - rad;

    float dPinnae = 1e5;
    float bestVein = 0.0;
    float bestThick = 0.007;
    float bestSideY = 1.0;
    float bestU = uR;

    // Only evaluate pinnae within lateral reach of frond
    {
        evalPinnaSide(p,  1.0, dPinnae, bestVein, bestThick, bestSideY, bestU);
        evalPinnaSide(p, -1.0, dPinnae, bestVein, bestThick, bestSideY, bestU);
    }

    // Smoothly weld pinnae bases onto the coherent central rachis
    dTotal = smin(dRachis, dPinnae, 0.0085);
    part = (dRachis < dPinnae) ? 1.0 : 0.0;
    attr = vec4(bestVein, bestSideY, bestThick, bestU);
}

vec3 leafNormal(vec3 p, float eps) {
    float d0, d1, d2, d3, pt;
    vec4 a;
    vec2 e = vec2(eps, -eps);
    evalFernFrond(p + e.xyy, d0, pt, a);
    evalFernFrond(p + e.yyx, d1, pt, a);
    evalFernFrond(p + e.yxy, d2, pt, a);
    evalFernFrond(p + e.xxx, d3, pt, a);
    return normalize(e.xyy * d0 + e.yyx * d1 + e.yxy * d2 + e.xxx * d3);
}

float softShadow(vec3 ro, vec3 rd, float mint, float maxt) {
    float res = 1.0;
    float t = mint;
    float h, pt;
    vec4 a;
    for (int i = 0; i < (uWindStrength > 0. ? 96 : 18); i++) {
        evalFernFrond(ro + rd * t, h, pt, a);
        if (h < 0.0005) return 0.0;
        res = min(res, 10.0 * h / t);
        t += uWindStrength > 0. ? min(.07,h*fernStep) : clamp(h, 0.006, 0.07);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.095, 0.120, 0.105);
    bgBot = vec3(0.036, 0.046, 0.040);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.65, -0.74));
        keyCol  = vec3(3.5, 3.25, 2.65);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.42, 0.52, 0.56);
        backDir = keyDir;
        backCol = keyCol * 1.25;
    } else if (uLightPreset == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.7, 2.35);
        fillDir = normalize(vec3(-0.6, 0.55, -0.55));
        fillCol = vec3(0.32, 0.38, 0.44);
        backDir = normalize(vec3(-0.7, -0.25, -0.65));
        backCol = vec3(0.7, 0.65, 0.5);
    } else if (uLightPreset == 3) {
        keyDir  = normalize(vec3(0.45, -0.78, 0.42));
        keyCol  = vec3(2.4, 2.3, 2.05);
        fillDir = normalize(vec3(-0.5, 0.6, -0.4));
        fillCol = vec3(0.55, 0.62, 0.68);
        backDir = normalize(vec3(-0.2, 0.85, -0.45));
        backCol = vec3(1.1, 1.05, 0.85);
    } else if (uLightPreset == 4 && length(uLightDir) > 0.01) {
        keyDir  = normalize(uLightDir);
        keyCol  = vec3(2.5, 2.4, 2.15);
        fillDir = normalize(vec3(-0.5, 0.65, 0.55));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = -keyDir;
        backCol = vec3(0.9, 0.85, 0.7);
    } else {
        keyDir  = normalize(vec3(0.55, 0.78, 0.30));
        keyCol  = vec3(2.55, 2.42, 2.18);
        fillDir = normalize(vec3(-0.72, 0.48, 0.50));
        fillCol = vec3(0.48, 0.56, 0.60);
        backDir = normalize(vec3(-0.22, -0.55, -0.80));
        backCol = vec3(1.55, 1.48, 1.15);
    }
}

vec3 shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale) {
    vec3 p = ro + rd * t;
    float eps = clamp(t * pxScale * 0.72, 0.00045, 0.0025);
    vec3 N = leafNormal(p, eps);
    vec3 V = -rd;
    float side = attr.y;
    vec3 Nf = faceforward(N, rd, N);

    float veinMask = attr.x;
    float thick = attr.z;
    float uFrond = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    vec3 rest = fernRestPoint(p);
    float micro = (vnoise(rest.xz * 95.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.14, 0.75, 0.30) : vec3(0.22, 0.48, 0.85);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 45.0, 0.0, 1.0), uFrond);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Rich woodland fern green: darker mature basal pinnae, brighter fresh green toward apex
    vec3 topCol  = mix(vec3(0.065, 0.20, 0.055), vec3(0.13, 0.30, 0.075), uFrond);
    vec3 botCol  = mix(vec3(0.14, 0.27, 0.11),   vec3(0.20, 0.34, 0.13),  uFrond);
    vec3 veinCol = vec3(0.22, 0.36, 0.12);
    // Rachis transitions from brownish-olive scaly stipe to bright green axis
    float stipeT = smoothstep(-0.94, -0.35, rest.z);
    vec3 rachisCol = mix(vec3(0.18, 0.14, 0.07), vec3(0.22, 0.34, 0.11), stipeT);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * 0.42);
    albedo += micro * 0.022;
    if (part > 0.5) albedo = rachisCol + micro * 0.02;

    float rough = (side > 0.0) ? mix(0.32, 0.45, veinMask) : 0.64;
    if (part > 0.5) rough = 0.56;
    float F0 = (side > 0.0) ? 0.040 : 0.022;

    float sh = softShadow(p + Nf * 0.004, keyDir, 0.008, 1.2);

    float NoL = max(dot(Nf, keyDir), 0.0);
    float NoV = max(dot(Nf, V), 1e-4);
    vec3 H = normalize(keyDir + V);
    float NoH = max(dot(Nf, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    float a2 = rough * rough * rough * rough;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * denom * denom + 1e-5);
    float F = F0 + (1.0 - F0) * pow(1.0 - VoH, 5.0);
    float kG = (rough + 1.0); kG = kG * kG * 0.125;
    float G = (NoV / (NoV * (1.0 - kG) + kG)) * (NoL / (NoL * (1.0 - kG) + kG));
    vec3 spec = vec3(D * F * G / (4.0 * NoV * NoL + 1e-4)) * NoL * keyCol * sh;
    vec3 diff = (albedo / PI) * (1.0 - F) * NoL * keyCol * sh;
    vec3 fill = (albedo / PI) * max(dot(Nf, fillDir), 0.0) * fillCol;

    // Delicate thin fern pinnae glow cleanly under backlight
    vec3 sigma = vec3(20.0, 8.5, 46.0) * (part > 0.5 ? 7.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.78 + 0.22 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.45;
    vec3 sss = albedo * trans * (backCol * backWrap * 0.85 + keyCol * keyBackWrap * 0.35);
    sss *= mix(1.0, 0.52, veinMask);

    vec3 amb = albedo * mix(vec3(0.05, 0.068, 0.05), vec3(0.13, 0.16, 0.14), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + fill + sss;
}

void main() {
    prepareFernWind();
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(1.15, 2.28, -1.64);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.01, -0.10);
    float fov   = (uCamFov > 1.0) ? uCamFov : 36.0;

    vec3 ww = normalize(camTar - camPos);
    vec3 up = abs(ww.y) > 0.98 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
    vec3 uu = normalize(cross(ww, up));
    vec3 vv = cross(uu, ww);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);
    float pxScale = 1.0 / (res.y * fl);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);
    vec3 col = mix(bgBot, bgTop, smoothstep(-0.45, 0.55, uv.y)) * (1.0 - 0.25 * dot(uv, uv));

    vec2 box = boxIntersect(camPos, rd, fernMin-fernPadding, fernMax+fernPadding);
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        float dHit = 1e5, part = 0.0;
        bool found = false;

        for (int i = 0; i < (uWindStrength > 0. ? 768 : 128); i++) {
            evalFernFrond(camPos + rd * t, dHit, part, attr);
            if (dHit < 0.0005) { found = true; break; }
            prevT = t;
            t += uWindStrength > 0. ? min(.022,dHit*fernStep) : max(dHit, 0.0022);
            if (t > tMax) break;
        }
        if (found) {
            if (dHit < 0.0) {
                float lo = prevT, hi = t;
                for (int j = 0; j < 5; j++) {
                    float mid = 0.5 * (lo + hi);
                    float dm, pm; vec4 ma;
                    evalFernFrond(camPos + rd * mid, dm, pm, ma);
                    if (dm < 0.0) hi = mid; else lo = mid;
                }
                t = 0.5 * (lo + hi);
                evalFernFrond(camPos + rd * t, dHit, part, attr);
            }
            col = shadeLeaf(camPos, rd, t, part, attr, pxScale);
        }
    }

    if (uDebugMode == 0) {
        float expMul = (uExposure > 0.001) ? uExposure : 1.0;
        col = pow(aces(col * expMul), vec3(1.0 / 2.2));
    }
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
