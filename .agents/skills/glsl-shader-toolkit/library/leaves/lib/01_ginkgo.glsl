#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-01-ginkgo
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 01 · ginkgo — Ginkgo biloba fan blade with dichotomous venation & cleft
// =============================================================================
// Botanical structure:
//   - Flabellate (fan-shaped) blade with ~136 deg wedge angle, gentle irregular
//     outer margin crenulation, and a slightly off-center deep apical cleft.
//   - Open dichotomous venation: radiating veins bifurcate across 5 radial tiers
//     with per-sector jittered split radii and zero reticulate cross-veins.
//   - Slender curved petiole smoothly joined to the cuneate blade base.
//   - Subtle concave cup camber, outer lobe droop, and fine radial plication.
//
// Performance & numeric notes:
//   - Tight AABB pre-intersection rejects background rays in O(1).
//   - Conservative Lipschitz-scaled sphere tracing (max 128 steps) + 5-step
//     bisection for bracketed hits; near-tangent rays use a distance tolerance.
//   - Pixel footprint controls microtexture contrast and the normal sampling radius.
//
// Documented entry points:
//   vec3  leafVeins(vec2 p, float r, float ang) -> (veinMask, veinHeight, tier)
//   float leafPlanform(vec2 p, out float cleftMask)
//   float leafHeight(vec2 p, float vHeight, out float thick)
//   vec2  leafSDF(vec3 p, out vec4 attr)
//   vec3  leafNormal(vec3 p, float eps)
//   vec3  shadeLeaf(vec3 ro, vec3 rd, float t, vec4 attr)
//   void  main()
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;         // seconds; wind loop repeats every five seconds
uniform float uWindStrength; // normalized broadside gust, 0 (default) to 1
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightPreset; // 0=Hero, 1=Backlit, 2=Grazing, 3=Underside, 4=Custom
uniform vec3  uLightDir;
uniform float uExposure;
uniform int   uDebugMode;   // 0=Beauty, 1=Normal, 2=Side/PartID, 3=Thickness/Vein

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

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
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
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
    float tmin = max(max(tsm.x, tsm.y), tsm.z);
    float tmax = min(min(tbg.x, tbg.y), tbg.z);
    return vec2(tmin, tmax);
}

// Open dichotomous venation: 5-level binary branching in polar coordinates
// Returns vec3(veinMask, veinHeight, ridgeSign)
vec3 leafVeins(vec2 p, float r, float ang) {
    const float FAN_HALF = 1.18;
    float u = (ang / FAN_HALF) * 0.5 + 0.5; // 0..1 across fan
    u = clamp(u, 0.0, 1.0);

    // 4 initial basal veins entering from petiole
    float x = u * 4.0;
    float cell = floor(x);
    float lx = fract(x) - 0.5; // -0.5..0.5
    float span = 2.0 * FAN_HALF / 4.0;

    float minDist = 1e5;
    float bestTier = 0.0;

    // 5 dichotomous tiers
    float rBase = 0.07;
    for (int i = 0; i < 5; i++) {
        float fi = float(i);
        float jitter = (hash11(cell * 17.3 + fi * 31.7 + 1.1) - 0.5) * 0.075;
        float rSplit = rBase + fi * 0.145 + jitter;
        float s = smoothstep(rSplit - 0.035, rSplit + 0.085, r);

        // Track smooth Y-fork before folding into daughter cells
        float offset = 0.25 * s;
        float dBranch = abs(abs(lx) - offset) * span * max(r, 0.045);
        float w = mix(0.0085, 0.0022, fi / 4.5) * mix(1.0, 0.65, smoothstep(0.5, 1.0, r));
        float normD = dBranch / max(w, 1e-4);
        minDist = normD;
        bestTier = fi;

        // A daughter tier does not exist inside its parent fork.
        if (s < 1.0) break;

        // Advance into daughter sector
        float side = step(0.0, lx);
        cell = cell * 2.0 + side;
        lx = (lx - (side - 0.5) * 0.5) * 2.0;
        span *= 0.5;
    }

    // Subtle fine parallel striation between terminal veins
    float fine = sin(ang * 190.0) * 0.5 + 0.5;
    float mask = exp(-minDist * minDist * 1.15);
    float h = mask * mix(0.0018, 0.00048, bestTier / 4.5) + fine * 0.00035 * smoothstep(0.15, 0.6, r);
    return vec3(mask, h, bestTier / 4.5);
}

// 2D planform SDF in blade-local XZ (origin at petiole-blade junction)
float leafPlanform(vec2 p, out float cleftMask) {
    float r = length(p);
    float ang = atan(p.x, p.y); // 0 along +z (blade midline)

    // Asymmetric fan half-angle with subtle natural curve at base
    float fanHalf = 1.16 + 0.04 * sin(r * 4.2 + 0.4) - 0.08 * exp(-r * 7.0);
    float sideDist = (abs(ang) - fanHalf) * max(r, 0.06);

    // Outer scalloped/crenulated margin
    float outerR = 0.88
        + 0.028 * cos(ang * 2.1 - 0.18)
        + 0.018 * sin(ang * 5.0 + 0.6)
        + 0.011 * sin(ang * 11.0 - 0.3)
        + 0.006 * sin(ang * 21.0 + 1.2);
    float outerDist = r - outerR;

    // Combine fan wedge and outer arc smoothly
    float dFan = smax(sideDist, outerDist, 0.055);
    // Slight inward taper at very base so it meets petiole cleanly
    dFan = smax(dFan, -p.y - 0.02, 0.025);

    // Irregular off-center bilobed apical cleft
    float cleftAng = 0.045 + 0.022 * sin(r * 7.0);
    float cleftW = mix(0.010, 0.068, smoothstep(0.50, 0.92, r));
    float dCleftSide = abs(ang - cleftAng) * max(r, 0.1) - cleftW;
    float dCleftTip = 0.52 - r;
    float dCleft = smax(dCleftSide, dCleftTip, 0.028);

    // Secondary shallow notch on right lobe for natural irregularity
    float n2Ang = -0.44;
    float dNotch2 = smax(abs(ang - n2Ang) * max(r, 0.1) - mix(0.004, 0.024, smoothstep(0.76, 0.92, r)), 0.77 - r, 0.02);
    dCleft = min(dCleft, dNotch2);

    cleftMask = smoothstep(-0.035, 0.005, -(dCleft));
    float d = smax(dFan, -dCleft, 0.018);
    return d;
}

// Mid-surface elevation y(p) and blade half-thickness
float leafHeight(vec2 p, float vHeight, out float halfThick) {
    float r = length(p);
    float ang = atan(p.x, p.y);
    float u = clamp(r / 0.90, 0.0, 1.0);

    // Concave upward cup near base, gentle droop near outer margin
    float cup = 0.14 * (1.0 - cos(ang * 1.15)) * smoothstep(0.0, 0.65, u);
    float arch = 0.11 * sin(u * PI * 0.85) - 0.10 * u * u * u;
    // Slight asymmetric wave between left and right lobes across cleft
    float lobeWave = 0.032 * sin(ang * 2.4 + 0.45) * smoothstep(0.35, 0.95, u);
    // Subtle radial plication
    float plicate = 0.006 * sin(ang * 16.0) * smoothstep(0.2, 0.85, u);

    halfThick = mix(0.0125, 0.0042, smoothstep(0.0, 0.85, u)) + vHeight * 0.75;
    return cup + arch + lobeWave + plicate;
}

// Petiole SDF (slender curved stalk attached at blade origin)
float petioleSDF(vec3 p, out float tPet) {
    // Runs from z = 0.04 back to z = -0.72, curving gently downward & slightly right
    float s = clamp(-p.z / 0.72, 0.0, 1.0);
    tPet = s;
    float px = 0.045 * s * s;
    float py = -0.14 * s * s - 0.012 * s;
    // Clamp z to segment [0.04, -0.72]
    float zc = clamp(p.z, -0.72, 0.035);
    float sc = clamp(-zc / 0.72, 0.0, 1.0);
    vec3 closest = vec3(0.045 * sc * sc, -0.14 * sc * sc - 0.012 * sc, zc);
    // Slightly grooved adaxial channel on petiole
    float rad = mix(0.020, 0.013, sc) + 0.004 * smoothstep(0.85, 1.0, sc);
    float d = length(p - closest) - rad;
    return d;
}

// See leaves/GINKGO_WIND.md for the model, source papers and numerical checks.
// x = stalk-tip deflection, y = axial roll in radians, z = residual lobe flex.
vec3 windPose = vec3(0.);
float windStep = 1.;
vec2 windPadding = vec2(0.);

// Inlined from common/wind.glsl for standalone fragment shader hosts.
// Steady periodic response of a damped spring to cos(n*phase).
float windSpringHarmonic(float phase, float n) {
    float ratio = n / 3.35;
    float realPart = 1. - ratio * ratio;
    float loss = 2. * .24 * ratio;
    return (realPart * cos(n * phase) + loss * sin(n * phase))
           / (realPart * realPart + loss * loss);
}

// Returns dimensionless bend, axial roll (radians) and dimensionless edge flex.
vec3 windSample(float seconds, float period, float intensity) {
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
                    .16 * load + .43 * flutter * sin(8.*phase - .55),
                    flutter * sin(8.*phase - 1.18));
}

void prepareGinkgoWind() {
    windPose = vec3(.115, 1., .055) * windSample(uTime, 5., uWindStrength);
    // Rest XY radius about the stalk centre < 1.25 in the original box.
    // Rotation moves a point by at most radius*abs(angle).
    float turn = 1.25 * abs(windPose.y) + abs(windPose.z);
    windPadding = vec2(turn, turn + 3.1 * abs(windPose.x));

    // Bound the inverse map along any ray inside the inflated box. Twisting
    // cross sections have |centre'| < .44 and |angle'| <= 1.5*abs(roll)/.72.
    vec2 extent = vec2(1.07,.50) + windPadding + vec2(0.,3.1*abs(windPose.x));
    float shear = (1.5/.72)*abs(windPose.x)
                + ((1.5/.72)*length(extent) + .44)*abs(windPose.y);
    float stretch = .5 * (sqrt(4. + shear*shear) + shear);
    windStep = 1. / (stretch * (1. + 4.3*abs(windPose.z)));
}

// Explicit inverse: z is unchanged, so the stalk station is known before
// undoing translation, rotation and lobe flex. Every surface lookup shares it.
vec3 ginkgoRestPoint(vec3 p) {
    if (uWindStrength <= 0.) return p;
    float station = (p.z + .90) / .72;
    float u = clamp(station, 0., 1.);
    float bendShape = .5*u*u*(3.-u) + 1.5*max(station-1.,0.);
    p.y -= windPose.x * bendShape;
    float sc = 1.-u;
    vec2 centre = vec2(.045*sc*sc, -.14*sc*sc-.012*sc);
    float angle = windPose.y * u*u*(3.-2.*u);
    float c = cos(angle), s = sin(angle);
    p.xy = centre + mat2(c,-s,s,c)*(p.xy-centre);
    float x = clamp(p.x,-1.,1.);
    float tip = smoothstep(0.,.50,p.z+.18);
    p.y -= windPose.z * x*x*(.7+.3*x)*tip;
    return p;
}

// Returns vec2(signedDistance, partID: 0=blade, 1=petiole)
// attr = vec4(veinMask, sideSign, halfThick, rNorm)
vec2 leafSDF(vec3 p, out vec4 attr) {
    p = ginkgoRestPoint(p);
    vec2 q = p.xz - vec2(0.0, -0.18);
    float r = length(q);
    float ang = atan(q.x, q.y);

    float cleftMask;
    float d2 = leafPlanform(q, cleftMask);
    vec3 v = leafVeins(q, r, ang);

    float halfT;
    float ym = leafHeight(q, v.y, halfT);
    float dy = p.y - ym;
    // Slight ridge emphasis on both faces, stronger underneath
    float ridge = v.y * (dy >= 0.0 ? 0.55 : 0.95);
    float dSlab = abs(dy) - (halfT + ridge);

    // Exact rounded 2D box combination of planform and slab thickness
    vec2 w = vec2(d2, dSlab);
    float dBlade = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0022;
    // Conservative Lipschitz factor for heightfield slope (~1.25 max)
    dBlade *= 0.78;

    float tPet;
    float dPet = petioleSDF(p - vec3(0.0, 0.0, -0.18), tPet);

    float d = smin(dBlade, dPet, 0.022);
    float part = (dPet < dBlade) ? 1.0 : 0.0;

    attr = vec4(v.x, sign(dy + 1e-6), halfT * 2.0, clamp(r / 0.90, 0.0, 1.0));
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
    if (uWindStrength > 0.) {
        vec2 span = boxIntersect(ro,rd,vec3(-1.02,-.32,-.96)-vec3(windPadding,0.),
                                vec3(1.02,.34,.82)+vec3(windPadding,0.));
        mint = max(mint,span.x);
        maxt = min(maxt,span.y);
        if (maxt <= mint) return 1.;
    }
    float t = mint;
    vec4 a;
    for (int i = 0; i < (uWindStrength > 0. ? 96 : 20); i++) {
        float h = leafSDF(ro + rd * t, a).x;
        if (h < 0.0006) return 0.0;
        res = min(res, 10.0 * h / t);
        t += uWindStrength > 0. ? min(h * windStep, .08) : clamp(h, .008, .08);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.11, 0.13, 0.12);
    bgBot = vec3(0.045, 0.052, 0.048);
    if (uLightPreset == 1) { // Backlit
        keyDir  = normalize(vec3(-0.15, -0.65, -0.74));
        keyCol  = vec3(3.4, 3.15, 2.55);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = keyDir;
        backCol = keyCol * 1.25;
        bgTop   = vec3(0.08, 0.095, 0.085);
        bgBot   = vec3(0.03, 0.035, 0.032);
    } else if (uLightPreset == 2) { // Grazing
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.7, 2.35);
        fillDir = normalize(vec3(-0.6, 0.55, -0.55));
        fillCol = vec3(0.32, 0.38, 0.44);
        backDir = normalize(vec3(-0.7, -0.25, -0.65));
        backCol = vec3(0.7, 0.65, 0.5);
    } else if (uLightPreset == 3) { // Underside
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
    } else { // 0 = Hero
        keyDir  = normalize(vec3(0.55, 0.78, 0.30));
        keyCol  = vec3(2.55, 2.42, 2.18);
        fillDir = normalize(vec3(-0.72, 0.48, 0.50));
        fillCol = vec3(0.48, 0.56, 0.62);
        backDir = normalize(vec3(-0.25, -0.55, -0.79));
        backCol = vec3(1.55, 1.48, 1.15);
    }
}

vec3 shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale) {
    vec3 p = ro + rd * t;
    float eps = clamp(t * pxScale * 0.75, 0.0005, 0.003);
    vec3 N = leafNormal(p, eps);
    vec3 V = -rd;
    // Flip geometric normal to face viewer for two-sided surface shading while preserving true adaxial/abaxial tag
    float side = attr.y; // +1 top (adaxial), -1 bottom (abaxial)
    vec3 Nf = faceforward(N, rd, N);

    float veinMask = attr.x;
    float thick = attr.z;
    float rNorm = attr.w;

    // Resolution-aware microdetail damping
    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float micro = (vnoise(ginkgoRestPoint(p).xz * 75.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.18, 0.75, 0.32) : vec3(0.20, 0.45, 0.85);
    }
    if (uDebugMode == 3) {
        return vec3(veinMask, clamp(thick * 30.0, 0.0, 1.0), rNorm);
    }

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Botanical albedo: fresh ginkgo green with subtle golden-chartreuse edge & lighter veins
    vec3 topCol = mix(vec3(0.16, 0.33, 0.085), vec3(0.24, 0.40, 0.095), smoothstep(0.55, 1.0, rNorm));
    vec3 botCol = mix(vec3(0.22, 0.36, 0.14),  vec3(0.29, 0.42, 0.15),  smoothstep(0.55, 1.0, rNorm));
    vec3 veinCol = vec3(0.32, 0.45, 0.14);
    vec3 petCol  = vec3(0.28, 0.36, 0.13);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * 0.45);
    albedo += micro * 0.025;
    if (part > 0.5) albedo = petCol + micro * 0.02;

    float rough = (side > 0.0) ? mix(0.34, 0.44, veinMask) : mix(0.58, 0.66, veinMask);
    if (part > 0.5) rough = 0.52;
    float F0 = (side > 0.0) ? 0.042 : 0.024;

    float sh = softShadow(p + Nf * 0.004, keyDir, 0.01, 1.2);

    // Direct GGX + Lambert key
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

    // Fill light
    float NoF = max(dot(Nf, fillDir), 0.0);
    vec3 fill = (albedo / PI) * NoF * fillCol;

    // Restrained Beer-Lambert subsurface transmission through opposite side
    // Chlorophyll absorbs blue strongly, red moderately, transmits yellow-green
    vec3 sigma = vec3(16.0, 7.5, 42.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.75 + 0.25 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.55;
    vec3 sss = albedo * trans * (backCol * backWrap * 0.85 + keyCol * keyBackWrap * 0.45);
    // Veins are slightly thicker and more opaque under backlight
    sss *= mix(1.0, 0.58, veinMask);

    // Subtle ambient hemisphere
    vec3 amb = albedo * mix(vec3(0.06, 0.075, 0.055), vec3(0.14, 0.16, 0.15), Nf.y * 0.5 + 0.5);

    return amb + diff + spec + fill + sss;
}

// Pinned, axisymmetric cap. Profile and dielectric Fresnel are inlined
// from materials/lib/18_dew.glsl so this shader can still run standalone.
uniform float uDew; // 0 off, 0..1 scales the contact radius
float dewClampTheta(float angle) { return clamp(angle, .05, PI - .05); }

vec4 dewProfile(float a, float angle, float capLength) {
    float th = dewClampTheta(angle), ct = cos(th), st = sin(th);
    a = max(a, 1e-5);
    float rho0 = a / st;
    float h0 = rho0 * (1. - ct), h = h0;
    if (capLength > 0.) {
        float q = h0 / (2. * capLength * sin(.5 * th));
        h = h0 / sqrt(sqrt(1. + q * q * q * q));
    }
    float rho = max(h / (1. - ct), 1e-5);
    return vec4(rho, max(a - rho * st, 0.), h, -rho * ct);
}

float dewFresnel(float cosi, float eta) {
    float c = clamp(cosi, 0., 1.);
    float s2 = (1. - c * c) / (eta * eta);
    if (s2 >= 1.) return 1.;
    float ct = sqrt(1. - s2);
    float rs = (c - eta * ct) / (c + eta * ct);
    float rp = (eta * c - ct) / (eta * c + ct);
    return .5 * (rs * rs + rp * rp);
}


vec4 pinnedProfile;
const vec2 dewAnchor = vec2(.155,.25); // blade-local XZ in the rest pose

float pinnedDew(vec3 world) {
    vec3 p=ginkgoRestPoint(world);
    float radial=length(p.xz-dewAnchor);
    float reach=pinnedProfile.x+pinnedProfile.y;
    if(radial>reach+.004) return .5*(radial-reach);
    vec2 q=p.xz-vec2(0.,-.18);
    vec3 vein=leafVeins(q,length(q),atan(q.x,q.y));
    float thick;
    float surface=leafHeight(q,vein.y,thick)+thick+.55*vein.y+.0022;
    // Use the actual upper face as the contact surface, including vein relief.
    float height=p.y-surface;
    float shell=length(vec2(max(radial-pinnedProfile.y,0.),height-pinnedProfile.w))-pinnedProfile.x;
    return .5*max(shell,-height-.001);
}

vec3 pinnedNormal(vec3 p) {
    vec2 e=vec2(.00025,0.);
    return normalize(vec3(pinnedDew(p+e.xyy)-pinnedDew(p-e.xyy),
                          pinnedDew(p+e.yxy)-pinnedDew(p-e.yxy),
                          pinnedDew(p+e.yyx)-pinnedDew(p-e.yyx)));
}
vec3 shadePinnedDew(vec3 p, vec3 rd, float pxScale) {
    vec3 n=pinnedNormal(p);
    n=faceforward(n,rd,n);
    vec3 ray=refract(rd,n,1./1.333);
    vec3 key,keyCol,fill,fillCol,back,backCol,sky,ground;
    getLighting(key,keyCol,fill,fillCol,back,backCol,sky,ground);
    vec3 reflected=reflect(rd,n);
    // Finite angular extent of the studio key and overhead strip lights.
    float keyPanel=smoothstep(.88,.97,dot(reflected,key));
    float strip=smoothstep(.91,.98,dot(reflected,normalize(vec3(-.35,.86,-.37))));
    vec3 reflection=mix(ground,sky,.5+.5*reflected.y)+keyCol*(4.*keyPanel+2.*strip);
    vec3 transmitted=mix(ground,sky,.5+.5*ray.y);
    vec4 attr;
    bool inWater=true;
    float t=.0015;
    vec3 origin=p;
    for(int i=0;i<192 && t<.40;i++) {
        vec3 samplePoint=origin+t*ray;
        vec2 hit=leafSDF(samplePoint,attr);
        if(hit.x<.00025) {
            transmitted=shadeLeaf(origin,ray,t,hit.y,attr,pxScale);
            break;
        }
        float stepSize=hit.x;
        if(inWater) {
            float cap=pinnedDew(samplePoint);
            if(cap>.00015) {
                vec3 outward=pinnedNormal(samplePoint);
                vec3 exitRay=refract(ray,-outward,1.333);
                if(dot(exitRay,exitRay)<.01) ray=reflect(ray,outward);
                else { ray=exitRay; inWater=false; }
                origin=samplePoint;
                t=.0015;
                transmitted=mix(ground,sky,.5+.5*ray.y);
                continue;
            }
            stepSize=min(stepSize,max(.0004,-cap));
        }
        t+=stepSize*windStep;
    }
    return mix(transmitted,reflection,dewFresnel(max(dot(-rd,n),0.),1.333));
}

void main() {
    prepareGinkgoWind();
    if(uDew>0.) pinnedProfile=dewProfile(.083*clamp(uDew,0.,1.),1.33,.068);
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(0.62, 1.95, -1.62);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, -0.01, -0.22);
    // Allow room for the moving lobes throughout the gust.
    float fov = (uCamFov > 1.0) ? uCamFov : 40.0 + 6.0 * clamp(uWindStrength, 0., 1.);

    vec3 ww = normalize(camTar - camPos);
    vec3 up = abs(ww.y) > 0.98 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
    vec3 uu = normalize(cross(ww, up));
    vec3 vv = cross(uu, ww);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);
    float pxScale = 1.0 / (res.y * fl);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);
    vec3 col = mix(bgBot, bgTop, smoothstep(-0.45, 0.55, uv.y));
    // Subtle studio vignette
    col *= 1.0 - 0.25 * dot(uv, uv);

    // Tight world bounding box around ginkgo blade + petiole
    vec2 box = boxIntersect(camPos, rd, vec3(-1.02, -0.32, -0.96) - vec3(windPadding,0.),
                           vec3(1.02, 0.34, 0.82) + vec3(windPadding,0.));
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        vec2 hit = vec2(1e5, 0.0);
        bool found = false;

        for (int i = 0; i < ((uWindStrength > 0. || uDew > 0.) ? 640 : 128); i++) {
            hit = leafSDF(camPos + rd * t, attr);
            if (uDew>0.) {
                float drop=pinnedDew(camPos+rd*t);
                if(drop<hit.x) hit=vec2(drop,2.);
            }
            if (hit.x < 0.00055) {
                found = true;
                break;
            }
            prevT = t;
            t += (uWindStrength > 0. || uDew > 0.) ? hit.x * windStep : max(hit.x, .0025);
            if (t > tMax) break;
        }

        // Bisection refinement if we stepped inside or near surface
        if (found) {
            if (hit.x < 0.0 && hit.y < 1.5) {
                float lo = prevT, hi = t;
                for (int j = 0; j < 5; j++) {
                    float mid = 0.5 * (lo + hi);
                    vec4 ma;
                    float dm = leafSDF(camPos + rd * mid, ma).x;
                    if (dm < 0.0) hi = mid; else lo = mid;
                }
                t = 0.5 * (lo + hi);
                hit = leafSDF(camPos + rd * t, attr);
            }
            if(hit.y>1.5) col=uDebugMode==0 ? shadePinnedDew(camPos+rd*t,rd,pxScale) : vec3(.20,.86,.95);
            else col = shadeLeaf(camPos, rd, t, hit.y, attr, pxScale);
        }
    }

    if (uDebugMode == 0) {
        float expMul = (uExposure > 0.001) ? uExposure : 1.0;
        col = aces(col * expMul);
        col = pow(col, vec3(1.0 / 2.2));
    }
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
