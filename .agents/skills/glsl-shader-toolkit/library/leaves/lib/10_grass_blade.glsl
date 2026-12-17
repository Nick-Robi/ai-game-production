#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-10-grass-blade
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 10 · grass_blade — Poaceae arching blade with folded V-midrib, parallel
//                    venation, clasping sheath base & longitudinal tip split
// =============================================================================
// Botanical structure:
//   - Long, linear-tapering monocot blade rising from a clasping tubular leaf
//     sheath / collar at the base and arching gracefully into a drooping tip.
//   - Crisp V-folded cross-section along the central keel (midrib), opening
//     slightly toward the tip and closing into the sheath at the base.
//   - Fine, strictly parallel longitudinal venation (parallelodromous) running
//     the full length of the blade, with resolution-aware damping to stay crisp
//     without aliasing or shimmer.
//   - Subtle real geometric longitudinal split near the curved tip (two narrow
//     diverging ribbons separated by a clean V-cleft).
//   - Two-sided lighting with glossy-ribbed top, matte keeled underside, and
//     luminous translucent chartreuse-green glow under backlight.
//
// Documented entry points:
//   void  evalGrassArch(float s, out vec3 pos, out vec3 tang, out vec3 norm, out vec3 bino)
//   vec2  leafSDF(vec3 p, out vec4 attr)
//   vec3  leafNormal(vec3 p, float eps)
//   vec3  shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale)
//   void  main()
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform float uWindStrength; // 0 = original still study, 1 = full gust
uniform vec3 uWindDirection; // object-space direction; zero selects the showcase wind
uniform vec3 uWindWaveVector; // world-space cycles per unit; zero = simultaneous arrival
uniform vec3 uWindAnchorWorld; // world position of the planted blade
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

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

vec2 boxIntersect(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 inv = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-7))) * 1e-7);
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    return vec2(max(max(tsm.x, tsm.y), tsm.z), min(min(tbg.x, tbg.y), tbg.z));
}

// Arching grass centerline in YZ plane (x = lateral, y = height, z = forward arch)
// Parameter s in [0, 1] from base collar to drooping tip
vec3 grassCenter(float s) {
    float x = 0.04 * sin(s * PI * 1.15);
    float y = -0.78 + 1.62 * s - 0.56 * s * s * s;
    float z = -0.35 + 0.15 * s + 0.92 * s * s;
    return vec3(x, y, z);
}

vec3 grassTangent(float s) {
    float dx = 0.04 * PI * 1.15 * cos(s * PI * 1.15);
    float dy = 1.62 - 1.68 * s * s;
    float dz = 0.15 + 1.84 * s;
    return normalize(vec3(dx, dy, dz));
}

// Fast 3-step Newton projection of 3D point p onto the arching grass centerline
float projectGrassS(vec3 p) {
    // Initial guess from (y, z)
    float s = clamp((p.y + 0.78) * 0.52 + (p.z + 0.35) * 0.38, 0.0, 1.0);
    for (int i = 0; i < 3; i++) {
        vec3 c = grassCenter(s);
        vec3 t = vec3(
            0.04 * PI * 1.15 * cos(s * PI * 1.15),
            1.62 - 1.68 * s * s,
            0.15 + 1.84 * s
        );
        float num = dot(p - c, t);
        float den = max(dot(t, t), 1e-4);
        s = clamp(s + num / den, 0.0, 1.0);
    }
    return s;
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

// Use the root-to-tip chord as the station axis. The complete sheath lies
// behind this plane; spatial queries on the moving blade recover rest space.
const vec3 grassBoxMin = vec3(-.34,-1.06,-.52);
const vec3 grassBoxMax = vec3(.36,.54,.92);
mat3 grassFrame;
vec3 grassAnchor;
float grassSpan;
vec2 grassPose = vec2(0.);
vec3 grassPadding = vec3(0.);
float grassStep = 1.;

void prepareGrassWind() {
    if (uWindStrength <= 0.) return;
    grassAnchor = grassCenter(.085);
    vec3 chord = grassCenter(1.) - grassAnchor;
    grassSpan = length(chord);
    vec3 flow = any(notEqual(uWindDirection,vec3(0.))) ? uWindDirection : vec3(.88,.06,.47);
    grassFrame = windFrame(chord,flow);
    vec3 gust = windInstanceSample(uTime,5.,uWindStrength,uWindAnchorWorld,uWindWaveVector,uWindID);
    grassPose = vec2(.24*grassSpan*gust.x,.64*gust.y)*windTransverseLoad(grassFrame,flow);
    vec3 extent = max(abs(grassBoxMin-grassAnchor),abs(grassBoxMax-grassAnchor));
    float radius = length(extent);
    grassPadding = abs(grassFrame[1]*grassPose.x) + vec3(radius*min(2.,abs(grassPose.y)));
    grassStep = windMarchScale(length(extent+grassPadding),grassSpan,grassPose);
}

// Returns vec2(dist, partID: 0=blade, 1=basal sheath)
// attr = vec4(veinMask, sideSign, thick, sAlong)
vec2 leafSDF(vec3 p, out vec4 attr) {
    if (uWindStrength > 0.) p = windRestPoint(p,grassAnchor,grassFrame,grassSpan,grassPose);
    float s = projectGrassS(p);
    vec3 c = grassCenter(s);
    vec3 T = grassTangent(s);
    // Construct smooth Frenet-like frame (B = across blade, N = adaxial normal)
    vec3 refX = vec3(1.0, 0.0, 0.0);
    vec3 N = normalize(cross(T, refX));
    vec3 B = normalize(cross(N, T));

    // Gentle helical roll along the blade so hero view shows the V-fold and parallel ribs clearly
    float twist = 0.28 * sin(s * PI * 0.9) - 0.18 * s;
    float ct = cos(twist), st = sin(twist);
    vec3 Bw = B * ct + N * st;
    vec3 Nw = -B * st + N * ct;

    vec3 rel = p - c;
    float u = dot(rel, Bw); // across blade
    float v = dot(rel, Nw); // normal to blade
    float wAlong = dot(rel, T); // residual along tangent (non-zero beyond endpoints)

    // Linear taper: nearly uniform lower half, smooth acute taper toward tip
    float halfW = 0.135 * mix(0.23, 1.0, smoothstep(0.0, 0.20, s)) * pow(clamp(1.0 - max(s - 0.12, 0.0) / 0.88, 0.0, 1.0), 0.72);
    halfW = max(halfW, 0.004);
    float qx = clamp(abs(u) / halfW, 0.0, 1.0);

    // Subtle real geometric longitudinal split near the gently curved tip (s in [0.76, 1.0])
    float splitOn = smoothstep(0.74, 0.82, s);
    float splitGap = halfW * 0.36 * pow(clamp((s - 0.74) / 0.26, 0.0, 1.0), 1.35);
    float splitCenter = 0.012 * halfW; // slightly off-center longitudinal split
    // Slight differential curl between the two split tip ribbons
    float splitCurl = splitOn * 0.012 * clamp((s - 0.74) / 0.26, 0.0, 1.0) * sign(u - splitCenter);

    // Crisp folded V-midrib cross-section (sharper V near base, slightly flatter toward tip)
    // Scale the keel with blade width so the terminal ribbons do not turn vertical.
    float foldDepth = min(mix(0.058, 0.018, s), 0.55 * halfW);
    float vFold = foldDepth * sqrt(qx * qx + 0.015) - 0.012 * foldDepth + splitCurl;

    // Fine parallel longitudinal venation (parallelodromous ribs)
    // Midrib at u=0 + 18 fine parallel veins across half-width
    float midW = mix(0.011, 0.0025, s);
    float midM = exp(-(u * u) / (midW * midW));
    float parPhase = qx * 16.0 * PI;
    float parRib = pow(0.5 + 0.5 * cos(parPhase), 2.0) * smoothstep(0.06, 0.14, qx) * smoothstep(-0.98, -0.86, -(qx));
    float veinMask = clamp(max(midM, parRib * 0.58), 0.0, 1.0);
    float vH = midM * mix(0.0085, 0.002, s) + parRib * 0.0018 * (1.0 - 0.4 * s);

    // Planform distance in (u, wAlong) including longitudinal tip split
    float dEdge = abs(u) - halfW;
    float dSplit = splitGap - abs(u - splitCenter);
    float dPlanU = (splitOn > 0.01) ? smax(dEdge, dSplit, 0.004) : dEdge;
    float dPlan = max(dPlanU, abs(wAlong) - 0.015);
    if (dPlanU > 0.0 && abs(wAlong) > 0.015) dPlan = length(vec2(dPlanU, abs(wAlong) - 0.015));

    float halfT = mix(0.0068, 0.0026, s) + vH * 0.45;
    float dv = v - vFold;
    // Keel protrudes strongly on underside (v < vFold), parallel ribs subtly raised on top
    float ridge = (dv >= 0.0) ? (parRib * 0.0015) : (midM * mix(0.011, 0.0025, s));
    float dSlab = abs(dv) - (halfT + ridge);

    vec2 box2 = vec2(dPlan, dSlab);
    float dBlade = (min(max(box2.x, box2.y), 0.0) + length(max(box2, 0.0)) - 0.0014) * mix(0.74, 0.38, splitOn);

    // Clasping tubular basal leaf sheath / culm attachment below s = 0.08
    vec3 c0 = grassCenter(0.0);
    float yc = clamp(p.y, c0.y - 0.22, c0.y + 0.04);
    float dSheath = length(p - vec3(c0.x, yc, c0.z - 0.01)) - mix(0.042, 0.036, (yc - (c0.y - 0.22)) / 0.26);

    float d = smin(dBlade, dSheath, 0.018);
    float part = (dSheath < dBlade) ? 1.0 : 0.0;

    attr = vec4(veinMask, sign(dv + 1e-6), halfT * 2.0, s);
    return vec2(d, part);
}

vec3 leafNormal(vec3 p, float eps) {
    vec4 a;
    vec2 e = vec2(eps, -eps);
    return normalize(
        e.xyy * leafSDF(p + e.xyy, a).x +
        e.yyx * leafSDF(p + e.yyx, a).x +
        e.yxy * leafSDF(p + e.yxy, a).x +
        e.xxx * leafSDF(p + e.xxx, a).x
    );
}

float softShadow(vec3 ro, vec3 rd, float mint, float maxt) {
    float res = 1.0;
    float t = mint;
    vec4 a;
    for (int i = 0; i < (uWindStrength > 0. ? 128 : 18); i++) {
        float h = leafSDF(ro + rd * t, a).x;
        if (h < 0.0005) return 0.0;
        res = min(res, 10.0 * h / t);
        t += uWindStrength > 0. ? min(h*grassStep,.07) : clamp(h, 0.007, 0.07);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.10, 0.125, 0.11);
    bgBot = vec3(0.038, 0.048, 0.042);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.20, -0.35, -0.91));
        keyCol  = vec3(3.6, 3.35, 2.65);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = keyDir;
        backCol = keyCol * 1.25;
    } else if (uLightPreset == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.75, 2.4);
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
        keyDir  = normalize(vec3(0.56, 0.74, 0.37));
        keyCol  = vec3(2.6, 2.48, 2.2);
        fillDir = normalize(vec3(-0.72, 0.45, 0.52));
        fillCol = vec3(0.48, 0.56, 0.60);
        backDir = normalize(vec3(-0.25, -0.35, -0.90));
        backCol = vec3(1.65, 1.55, 1.18);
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
    float sAlong = attr.w;

    // Resolution-aware damping on fine parallel venation contrast
    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float dampVein = mix(0.35, 1.0, detailFade) * veinMask;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.62, 0.25);
        return side > 0.0 ? vec3(0.18, 0.78, 0.28) : vec3(0.22, 0.48, 0.85);
    }
    if (uDebugMode == 3) return vec3(dampVein, clamp(thick * 45.0, 0.0, 1.0), sAlong);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Fresh meadow-grass green, slightly pale-yellowish at collar & very tip
    vec3 topCol  = mix(vec3(0.12, 0.28, 0.065), vec3(0.19, 0.35, 0.08), smoothstep(0.6, 1.0, sAlong));
    vec3 botCol  = mix(vec3(0.17, 0.32, 0.10),  vec3(0.22, 0.37, 0.11), smoothstep(0.6, 1.0, sAlong));
    vec3 veinCol = vec3(0.30, 0.44, 0.13);
    vec3 sheathCol = vec3(0.32, 0.38, 0.16);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, dampVein * 0.48);
    if (part > 0.5) albedo = sheathCol;

    float rough = (side > 0.0) ? mix(0.28, 0.42, dampVein) : mix(0.54, 0.64, dampVein);
    if (part > 0.5) rough = 0.58;
    float F0 = (side > 0.0) ? 0.042 : 0.024;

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

    // Bright chlorophyll transmission through thin grass blade
    vec3 sigma = vec3(15.0, 6.5, 42.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.80 + 0.22 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.45;
    vec3 sss = albedo * trans * (backCol * backWrap * 0.88 + keyCol * keyBackWrap * 0.38);
    sss *= mix(1.0, 0.55, dampVein);

    vec3 amb = albedo * mix(vec3(0.05, 0.07, 0.05), vec3(0.14, 0.16, 0.14), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + fill + sss;
}

void main() {
    prepareGrassWind();
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // 3/4 side-elevated view showcasing the arch, V-fold, parallel venation, sheath base, and split tip
    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(1.77, 0.20, 1.63);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.02, -0.30, 0.08);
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

    vec2 box = boxIntersect(camPos, rd, grassBoxMin-grassPadding, grassBoxMax+grassPadding);
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        vec2 hit = vec2(1e5, 0.0);
        bool found = false;

        for (int i = 0; i < (uWindStrength > 0. ? 1024 : 128); i++) {
            hit = leafSDF(camPos + rd * t, attr);
            if (hit.x < 0.00045) { found = true; break; }
            prevT = t;
            // The curled halves approach edge-on below a pixel at the split.
            // Limit strides locally where the closest ribbon can change sides.
            float stride = (attr.w > .73 && hit.x < .045) ? .00075 : .025;
            t += uWindStrength > 0. ? min(stride,hit.x*grassStep) : max(hit.x, 0.0009);
            if (t > tMax) break;
        }
        if (found) {
            if (hit.x < 0.0) {
                float lo = prevT, hi = t;
                for (int j = 0; j < 5; j++) {
                    float mid = 0.5 * (lo + hi);
                    vec4 ma;
                    if (leafSDF(camPos + rd * mid, ma).x < 0.0) hi = mid; else lo = mid;
                }
                t = 0.5 * (lo + hi);
                hit = leafSDF(camPos + rd * t, attr);
            }
            col = shadeLeaf(camPos, rd, t, hit.y, attr, pxScale);
        }
    }

    if (uDebugMode == 0) {
        float expMul = (uExposure > 0.001) ? uExposure : 1.0;
        col = pow(aces(col * expMul), vec3(1.0 / 2.2));
    }
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
