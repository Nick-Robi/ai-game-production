#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265359;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
// -----------------------------------------------------------------------------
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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float vnoise3(vec3 p) {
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

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise3(p);
        p = p * 2.04 + vec3(13.7, 29.3, 41.1);
        a *= 0.5;
    }
    return v;
}

// Voronoi returning vec4(minDist, edgeDist, cellId, angleInCell)
vec4 voronoi2(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    vec2 mg = vec2(0.0);
    vec2 mr = vec2(0.0);
    float md = 8.0;
    float id = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                id = hash12(n + g + vec2(7.3, 19.1));
            }
        }
    }
    float edge = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            if (dot(mr - r, mr - r) > 0.0001) {
                edge = min(edge, dot(0.5 * (mr + r), normalize(r - mr)));
            }
        }
    }
    float ang = atan(mr.y, mr.x);
    return vec4(sqrt(md), edge, id, ang);
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// -----------------------------------------------------------------------------
// Bumper Local Space & Blister/Delamination Field
// -----------------------------------------------------------------------------
// Vintage curved automotive bumper bar grounded at y = 0.0
// Sweeps backward in Z along X: z_center(x) = -0.17 * x^2
vec3 toBumperLocal(vec3 p) {
    float curveZ = -0.17 * p.x * p.x;
    return vec3(p.x, p.y - 0.34, p.z - curveZ);
}

// Base smooth bumper SDF (without blisters/peeling)
float sdBumperBase(vec3 p, out vec3 lp, out float boltMask) {
    lp = toBumperLocal(p);
    float x = lp.x;
    float y = lp.y;
    float z = lp.z;

    // Slight graceful taper in height toward the wrap-around ends
    float endTaper = 1.0 - 0.08 * smoothstep(0.65, 1.55, abs(x));
    float halfH = 0.34 * endTaper;
    float halfL = 1.52;

    // Classic convex C-channel cross-section with a central speed-ridge crown
    // Front face bulges forward (+z), back is slightly hollowed/tucked
    float yn = clamp(y / max(halfH, 0.001), -1.0, 1.0);
    float crown = 0.145 * cos(yn * 1.48);
    // Crisp vintage horizontal character ridge slightly above midline
    float ridge = 0.026 * exp(-pow((y - 0.035) / 0.055, 2.0));
    // Subtle lower drip-lip bevel
    float lowerLip = 0.012 * exp(-pow((y + 0.25) / 0.045, 2.0));
    float zFront = 0.16 + crown + ridge + lowerLip;

    // Cross-section rounded shell
    vec3 q = vec3(abs(x) - (halfL - 0.16), abs(y) - (halfH - 0.075), z - 0.02);
    // Wrap-around end curvature
    float endRound = length(max(vec2(q.x, q.y), 0.0)) + min(max(q.x, q.y), 0.0) - 0.075;

    // Combine front convex profile with flat-tucked rear wall
    float dFront = z - zFront;
    float dBack = -(z + 0.14 - 0.04 * (1.0 - yn * yn));
    float dProfile = smax(endRound, smax(dFront, dBack, 0.045), 0.038);

    // Subtle recessed horizontal styling groove near upper shoulder
    float groove = 0.0075 * exp(-pow((y - 0.175) / 0.016, 2.0)) * smoothstep(1.38, 1.15, abs(x));
    dProfile += groove * smoothstep(0.05, 0.18, z);

    // Two classic domed carriage bumper bolts at x = +/- 0.72, y = 0.035
    vec3 bL = vec3(abs(x) - 0.72, y - 0.035, z - 0.315);
    // Flattened spherical dome
    float dBolt = length(vec3(bL.xy, bL.z * 1.65)) - 0.068;
    dBolt = max(dBolt, -bL.z - 0.02);
    // Subtle washer collar seam
    float dCollar = length(bL.xy) - 0.078;
    float dWasher = max(dCollar, abs(bL.z + 0.004) - 0.012);
    float dBoltAll = min(dBolt, dWasher);

    boltMask = smoothstep(0.02, -0.005, dBoltAll - dProfile);
    float d = smin(dProfile, dBoltAll, 0.006);

    // Two small rubber/steel bottom resting pads so the bumper sits solidly at y=0
    vec3 padP = vec3(abs(x) - 0.85, p.y - 0.03, lp.z - 0.04);
    float dPad = sdBox(padP, vec3(0.11, 0.03, 0.11)) - 0.008;
    d = min(d, dPad);

    // Ensure bumper never dips below the bench plane y = 0
    d = max(d, -p.y);

    // Lipschitz compensation for the parabolic Z sweep
    return d * 0.86;
}

struct BlisterInfo {
    float blisterHeight;  // 3D swollen dome height of intact chrome
    float peelSigned;     // < 0: chrome peeled away (exposed substrate), > 0: intact chrome
    float flakeLift;      // 3D outward curl of razor-thin peeling chrome flake
    float flakeMask;      // 1 where a curling chrome flake overhangs
    float pitDepth;       // Pitted zinc/nickel alloy depth
    float whiteRust;      // Powdery white-rust corrosion accumulation (0..1)
    float stressCrack;    // Hairline stress crack along swollen blisters (0..1)
    float corrosionZone;  // Overall corrosion activity mask (0..1)
};

BlisterInfo evalBlisters(vec3 lp) {
    BlisterInfo info;
    info.blisterHeight = 0.0;
    info.peelSigned = 1.0;
    info.flakeLift = 0.0;
    info.flakeMask = 0.0;
    info.pitDepth = 0.0;
    info.whiteRust = 0.0;
    info.stressCrack = 0.0;
    info.corrosionZone = 0.0;

    float openVal = clamp(uOpen, 0.0, 1.0);

    // Only apply blistering/peeling on the front/top/bottom visible chrome skin
    float frontFace = smoothstep(-0.02, 0.14, lp.z);
    if (frontFace <= 0.001) return info;

    // Surface UV coordinates along the curved bumper
    vec2 uv = vec2(lp.x, lp.y);

    // Organic domain warp so blister clusters feel naturally corroded by road salt
    vec2 warp = vec2(
        fbm2(uv * 3.4 + vec2(2.3, 5.1)) - 0.5,
        fbm2(uv * 3.4 + vec2(9.7, 1.4)) - 0.5
    ) * 0.09;
    vec2 wuv = uv + warp;

    // Focal corrosion clusters:
    // 1. Primary hero cluster right-of-center near crown & right carriage bolt (macro target!)
    float c1 = exp(-dot((wuv - vec2(0.32, 0.01)) * vec2(1.45, 2.3), (wuv - vec2(0.32, 0.01)) * vec2(1.45, 2.3)));
    // 2. Secondary cluster creeping around the right bolt collar
    float cBoltR = exp(-dot((uv - vec2(0.72, 0.035)) * vec2(4.2, 4.2), (uv - vec2(0.72, 0.035)) * vec2(4.2, 4.2)));
    // 3. Left-lower salt-splash corrosion zone
    float c2 = exp(-dot((wuv - vec2(-0.52, -0.10)) * vec2(1.6, 2.5), (wuv - vec2(-0.52, -0.10)) * vec2(1.6, 2.5)));
    // 4. Small upper-left blister satellite
    float c3 = exp(-dot((wuv - vec2(-0.14, 0.13)) * vec2(3.0, 3.8), (wuv - vec2(-0.14, 0.13)) * vec2(3.0, 3.8)));
    // 5. Lower edge moisture creep
    float cEdge = smoothstep(-0.10, -0.31, wuv.y) * smoothstep(1.35, 0.55, abs(uv.x)) * 0.65;

    float zone = clamp(c1 * 1.15 + cBoltR * 0.90 + c2 * 0.95 + c3 * 0.68 + cEdge, 0.0, 1.25);
    float zoneNoise = fbm2(uv * 5.2 + vec2(4.1, 8.2));
    zone = clamp(zone * (0.65 + 0.65 * zoneNoise), 0.0, 1.0) * frontFace;
    info.corrosionZone = zone;

    // Multi-scale cellular blisters
    vec4 vLarge = voronoi2(wuv * 6.5 + vec2(1.2, 3.7));
    vec4 vMed   = voronoi2(wuv * 13.5 + vec2(6.4, 2.1));
    vec4 vFine  = voronoi2(uv * 28.0 + vec2(11.3, 4.9));

    // Individual swollen dome profiles (smooth rounded chrome bubbles)
    float rLarge = clamp(1.0 - vLarge.x / (0.34 + 0.16 * vLarge.z), 0.0, 1.0);
    float domeLarge = rLarge * rLarge * (3.0 - 2.0 * rLarge);
    domeLarge *= smoothstep(0.18, 0.48, zone + 0.15 * vLarge.z);

    float rMed = clamp(1.0 - vMed.x / (0.36 + 0.14 * vMed.z), 0.0, 1.0);
    float domeMed = rMed * rMed * (3.0 - 2.0 * rMed);
    domeMed *= smoothstep(0.24, 0.56, zone + 0.12 * vMed.z);

    float rFine = clamp(1.0 - vFine.x / 0.34, 0.0, 1.0);
    float domeFine = rFine * rFine;
    domeFine *= smoothstep(0.32, 0.70, zone);

    // Blister swelling grows slightly as uOpen increases before bursting
    float swellScale = 0.016 + 0.008 * smoothstep(0.0, 0.45, openVal);
    float blisterH = (domeLarge * 1.0 + domeMed * 0.52 + domeFine * 0.22) * swellScale;
    info.blisterHeight = blisterH;

    // Hairline stress cracks across the crowns of swollen blisters
    float crackLine = smoothstep(0.055, 0.008, vMed.y) * smoothstep(0.25, 0.72, domeLarge + domeMed * 0.6);
    float crackFine = smoothstep(0.04, 0.005, vFine.y) * smoothstep(0.42, 0.85, domeLarge);
    info.stressCrack = clamp(crackLine + crackFine * 0.7, 0.0, 1.0) * smoothstep(0.2, 0.5, zone);

    // Delamination / Peeling field controlled by uOpen (0..1)
    // At uOpen = 0.0: almost entirely intact blisters with just tiny burst pinholes at peak stress
    // At uOpen = 1.0: large ruptured blisters and wide jagged peeling chrome delamination
    float peelField = zone * 0.85 + domeLarge * 0.42 + domeMed * 0.22 + 0.16 * (fbm2(uv * 9.0) - 0.5);
    float peelThresh = mix(1.08, 0.38, pow(openVal, 0.85));
    // Signed distance-like peel coordinate: >0 intact chrome, <0 exposed substrate
    float peelSigned = (peelThresh - peelField) * 0.24;
    // Smooth Lipschitz-safe jagged fracture edge along Voronoi cell seams
    float jag = (vMed.y - 0.16) * 0.014 + (vnoise2(uv * 18.0) - 0.5) * 0.007;
    peelSigned += jag * smoothstep(0.08, 0.0, abs(peelSigned));
    info.peelSigned = peelSigned;

    // 3D Curling Razor-Thin Chrome Flakes along the rupture perimeter (C1-continuous & Lipschitz-safe)
    // Flakes hinge at peelSigned == 0 and curl outward into the peeled region (peelSigned < 0)
    float flakeWidth = mix(0.012, 0.048, smoothstep(0.05, 0.85, openVal));
    float petalSplit = smoothstep(0.03, 0.095, vMed.y);
    float petalLenMod = 0.65 + 0.45 * vnoise2(wuv * 9.5 + vec2(3.1, 7.7));
    float localFlakeW = flakeWidth * petalLenMod * (0.55 + 0.45 * petalSplit);

    float flakeT = clamp(-peelSigned / max(localFlakeW, 0.001), 0.0, 1.0);
    // Smooth hinge into upward curl at the tip (bounded Lipschitz gradient)
    float curlProfile = pow(flakeT, 1.55) * (0.022 + 0.024 * openVal) * (0.75 + 0.35 * vnoise2(wuv * 7.0));
    info.flakeLift = blisterH * (1.0 - 0.35 * flakeT) + curlProfile;

    // Smooth flake domain mask: >0 inside flake, <=0 outside (used for SDF clipping)
    float inBand = smoothstep(0.004, -0.004, peelSigned) * smoothstep(-localFlakeW - 0.005, -localFlakeW + 0.008, peelSigned);
    info.flakeMask = inBand * petalSplit * smoothstep(0.02, 0.14, openVal);

    // Exposed substrate pitting (smooth macro-pitting in SDF; micro-pitting in shading normal)
    float pitNoise = fbm2(uv * 24.0 + vec2(3.7, 9.1));
    float microPits = smoothstep(0.28, 0.06, vFine.x);
    info.pitDepth = (0.0065 + 0.0045 * pitNoise + 0.0045 * microPits) * frontFace;

    // Powdery white-rust corrosion (zinc oxide/carbonate crust)
    // Accumulates heavily inside ruptured craters, right under peeling flake edges, and in blister cracks
    float rimCrust = exp(-pow((peelSigned + 0.014) / 0.026, 2.0)) * smoothstep(0.02, 0.25, openVal);
    float craterCrust = smoothstep(0.005, -0.028, peelSigned) * smoothstep(0.32, 0.72, fbm2(uv * 22.0 + vec2(5.2, 1.8)));
    float crackCrust = info.stressCrack * (0.45 + 0.55 * fbm2(uv * 34.0));
    float boltCrust = cBoltR * smoothstep(0.45, 0.78, fbm2(uv * 24.0)) * (0.35 + 0.65 * openVal);
    info.whiteRust = clamp(rimCrust * 0.95 + craterCrust * 0.88 + crackCrust * 0.65 + boltCrust * 0.75, 0.0, 1.0);

    return info;
}

// -----------------------------------------------------------------------------
// Scene Hero SDF (Zero-bug contract: hero-only SDF + material ID)
// -----------------------------------------------------------------------------
// Returns vec2(dist, matType):
// matType: 0.0 = chrome skin / curling flake, 1.0 = exposed pitted zinc/nickel/white-rust substrate
vec2 mapHeroMat(vec3 p) {
    // Fast bounding box reject for rays far from the bumper
    vec3 bp = p - vec3(0.0, 0.36, -0.14);
    float dBound = sdBox(bp, vec3(1.75, 0.48, 0.62));
    if (dBound > 0.16) {
        return vec2(dBound, 0.0);
    }

    vec3 lp;
    float boltMask;
    float dBase = sdBumperBase(p, lp, boltMask);

    // Only evaluate detailed blisters/flakes near the bumper surface
    if (dBase > 0.11) {
        return vec2(dBase, 0.0);
    }

    BlisterInfo bi = evalBlisters(lp);

    // 1. Recessed corroded substrate (exposed where chrome has peeled away)
    // Add slight powdery white-rust buildup mounds on the substrate
    float rustMound = bi.whiteRust * 0.0028 * (0.5 + 0.5 * vnoise2(lp.xy * 36.0));
    float dSubstrate = (dBase + bi.pitDepth - rustMound) * 0.72;

    // 2. Intact electroplated chrome skin (swollen over blisters)
    float dChromeIntact = dBase - bi.blisterHeight;
    // Cut out the peeled hole smoothly so Lipschitz gradient stays bounded
    float holeCut = -bi.peelSigned * 0.65;
    float dIntactShell = smax(dChromeIntact, holeCut, 0.0035) * 0.68;

    // 3. Razor-thin 3D curling chrome flakes overhanging the exposed substrate
    // Smooth Lipschitz-bounded flake SDF (no hard branch discontinuities)
    float shellThickness = 0.0036;
    float dShell = abs(dBase - bi.flakeLift) - shellThickness;
    float dFlakeBound = (0.35 - bi.flakeMask) * 0.032;
    float dFlake = smax(dShell, dFlakeBound, 0.0025) * 0.58;

    float dChrome = min(dIntactShell, dFlake);

    // Combine substrate and chrome skin (preserving real 3D overhang cavity)
    if (dChrome < dSubstrate) {
        return vec2(dChrome, 0.0);
    } else {
        return vec2(dSubstrate, 1.0);
    }
}

float mapHero(vec3 p) {
    return mapHeroMat(p).x;
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Contract)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.00075;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Contract: no ph, bias 0.014, tMin 0.025)
// -----------------------------------------------------------------------------
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.002 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient occlusion (hero + studio bench)
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.036 * float(i);
        float d = min(mapHero(p + n * h), p.y + n.y * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// High-Contrast Automotive Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, float roughness) {
    vec3 dir = normalize(rd);
    float y = dir.y;
    float az = atan(dir.z, dir.x);

    // Subtle slow studio drift from uTime so reflections feel alive without shifting framing
    float drift = 0.012 * sin(uTime * 0.35);

    // Studio color temperature per light mode (mode 1 is strictly neutral grayscale)
    vec3 warmTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.04, 1.00, 0.94);
    vec3 coolTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.92, 0.97, 1.05);
    vec3 baseSky  = (uLightMode == 1) ? vec3(0.18) : vec3(0.16, 0.175, 0.20);
    vec3 floorCol = (uLightMode == 1) ? vec3(0.11) : vec3(0.105, 0.11, 0.12);

    // Smooth vertical studio cyclorama gradient
    vec3 col = mix(floorCol, baseSky, smoothstep(-0.18, 0.22, y));
    // Crisp dark horizon band (classic automotive studio negative-fill aesthetic)
    float horizonBand = exp(-pow((y - 0.03) / (0.09 + roughness * 0.18), 2.0));
    col = mix(col, vec3(0.035), horizonBand * 0.72);

    // Softness blur factor based on surface roughness
    float blur = 0.025 + roughness * 0.38;

    // 1. Overhead curved main studio softbox strip
    float ovZ = smoothstep(0.45 + blur, 0.15 - blur, abs(dir.z - 0.18 - drift));
    float ovX = smoothstep(0.88 + blur, 0.65 - blur, abs(dir.x));
    float ovY = smoothstep(0.48 - blur, 0.62 + blur, y);
    float overheadBox = ovZ * ovX * ovY;

    // 2. Front-left key softbox panel
    vec3 keyDir = normalize(vec3(-0.62, 0.42, 0.66));
    if (uLightMode == 2) keyDir = normalize(vec3(-0.92, 0.16, 0.35)); // grazing side key
    if (uLightMode == 3) keyDir = normalize(vec3(-0.25, 0.55, -0.79)); // backlit rim key
    float keyDot = dot(dir, keyDir);
    float keyBox = smoothstep(0.80 - blur * 0.6, 0.91 + blur * 0.15, keyDot);

    // 3. Secondary right fill strip softbox
    vec3 fillDir = normalize(vec3(0.76, 0.32, 0.56));
    if (uLightMode == 3) fillDir = normalize(vec3(0.55, 0.42, -0.72));
    float fillBox = smoothstep(0.84 - blur * 0.5, 0.94 + blur * 0.1, dot(dir, fillDir));

    // 4. Crisp rear rim strip light (creates razor specular edge on curved chrome)
    float rimStrip = smoothstep(0.18 + blur, 0.05 - blur, abs(y - 0.34))
                   * smoothstep(0.60 + blur, 0.15 - blur, abs(dir.x + 0.1))
                   * smoothstep(-0.3, -0.75, dir.z);

    // 5. Dark Negative-Fill Flags (gobos) — essential for mirror-chrome readability!
    float flagRight = smoothstep(0.28 + blur, 0.12 - blur, abs(az - 0.45))
                    * smoothstep(0.32 + blur, 0.10 - blur, abs(y - 0.22));
    float flagLeft  = smoothstep(0.24 + blur, 0.10 - blur, abs(az - 2.35))
                    * smoothstep(0.28 + blur, 0.08 - blur, abs(y - 0.18));
    float negFlag = clamp(flagRight + flagLeft, 0.0, 1.0);

    // Mode-dependent softbox intensities
    float ovInt   = (uLightMode == 2) ? 1.35 : ((uLightMode == 3) ? 1.65 : 2.35);
    float keyInt  = (uLightMode == 2) ? 2.65 : ((uLightMode == 3) ? 2.85 : 2.40);
    float fillInt = (uLightMode == 2) ? 0.55 : ((uLightMode == 3) ? 1.85 : 1.15);
    float rimInt  = (uLightMode == 3) ? 3.20 : 1.45;

    col += overheadBox * ovInt * mix(vec3(1.0), warmTint, 0.4);
    col += keyBox * keyInt * warmTint;
    col += fillBox * fillInt * coolTint;
    col += rimStrip * rimInt * coolTint;

    // Apply negative-fill flags (dark studio velvet flags, never pure 0 black)
    col = mix(col, vec3(0.028), negFlag * (0.86 - roughness * 0.35));

    // Subtle studio floor bounce grid/gradient below horizon
    float floorBounce = smoothstep(0.0, -0.55, y);
    col = mix(col, floorCol * 0.85, floorBounce * 0.55);

    return col;
}

// -----------------------------------------------------------------------------
// PBR GGX Shading
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0) * (r + 1.0) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 F_SchlickRoughness(float NoV, vec3 F0, float r) {
    return F0 + (max(vec3(1.0 - r), F0) - F0) * pow(clamp(1.0 - NoV, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float roughness, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.0016);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 F  = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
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
// Camera Setup
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    if (uCamMode == 1) {
        // ~2.5x Macro close-up on primary hero blister + curling chrome flakes + right bolt
        ro = vec3(0.46, 0.44, 1.24);
        ta = vec3(0.36, 0.34, 0.25);
        fov = 0.85;
    } else {
        // Hero 3/4 view of curved vintage bumper resting on studio bench
        ro = vec3(0.58, 0.92, 2.72);
        ta = vec3(0.02, 0.33, 0.05);
        fov = 1.15;
    }
}

// -----------------------------------------------------------------------------
// Main Raymarch & Shading
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Analytic intersection with studio bench plane y = 0
    float tBench = (rd.y < -0.0005) ? (-ro.y / rd.y) : 1e5;
    if (tBench < 0.0) tBench = 1e5;

    // Raymarch hero bumper
    float t = 0.02;
    float tMax = min(tBench, 12.0);
    bool hitHero = false;
    float hitMat = 0.0;

    for (int i = 0; i < 180; i++) {
        vec3 p = ro + rd * t;
        vec2 hm = mapHeroMat(p);
        float d = hm.x;
        if (d < 0.0005) {
            hitHero = true;
            hitMat = hm.y;
            break;
        }
        // Conservative step near thin peeling chrome flakes for zero overstepping at uOpen=1
        float stepScale = (d < 0.09) ? 0.42 : 0.78;
        t += max(d * stepScale, 0.0006);
        if (t > tMax) break;
    }

    vec3 col = vec3(0.0);

    // Studio key/fill/rim light directions & colors per uLightMode
    vec3 L1, L2, L3;
    vec3 C1, C2, C3;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio
        L1 = normalize(vec3(-0.55, 0.72, 0.42));
        L2 = normalize(vec3(0.75, 0.42, 0.50));
        L3 = normalize(vec3(0.05, 0.52, -0.85));
        C1 = vec3(2.40);
        C2 = vec3(0.95);
        C3 = vec3(1.15);
    } else if (uLightMode == 2) {
        // Grazing raking light to carve out 3D blisters, pitting & flake edges
        L1 = normalize(vec3(-0.92, 0.24, 0.30));
        L2 = normalize(vec3(0.82, 0.36, 0.44));
        L3 = normalize(vec3(-0.10, 0.55, -0.83));
        C1 = vec3(2.95, 2.82, 2.65);
        C2 = vec3(0.65, 0.72, 0.82);
        C3 = vec3(1.15, 1.22, 1.32);
    } else if (uLightMode == 3) {
        // Backlit / rim silhouette mode
        L1 = normalize(vec3(-0.25, 0.58, -0.77));
        L2 = normalize(vec3(0.62, 0.44, -0.65));
        L3 = normalize(vec3(-0.45, 0.48, 0.75));
        C1 = vec3(3.10, 3.05, 2.95);
        C2 = vec3(1.85, 1.98, 2.20);
        C3 = vec3(0.85, 0.88, 0.94);
    } else {
        // Hero studio lighting
        L1 = normalize(vec3(-0.55, 0.74, 0.39));
        L2 = normalize(vec3(0.76, 0.42, 0.49));
        L3 = normalize(vec3(0.08, 0.54, -0.84));
        C1 = vec3(2.55, 2.48, 2.38);
        C2 = vec3(0.92, 0.98, 1.08);
        C3 = vec3(1.22, 1.28, 1.38);
    }

    if (hitHero || tBench < 11.5) {
        float tHit = hitHero ? t : tBench;
        vec3 p = ro + rd * tHit;
        float dHero = mapHero(p);

        // Zero-bug contract bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 V = -rd;
        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);

        // Clean hero-only soft shadows with bias p + N * 0.014
        float sh1 = softShadow(p + N * 0.014, L1, 4.5, 14.0);
        float sh2 = softShadow(p + N * 0.014, L2, 4.5, 10.0);
        float ao  = calcAO(p, N);

        if (isBench) {
            // Grounded matte-satin architectural studio bench
            float grain = fbm2(p.xz * 18.0);
            float fine  = vnoise2(p.xz * 95.0);
            vec3 benchBase = (uLightMode == 1)
                ? vec3(0.145)
                : vec3(0.138, 0.144, 0.154);
            vec3 albedo = benchBase * (0.90 + 0.16 * grain + 0.05 * fine);

            // Subtle micro-normal perturbation on bench
            vec3 nBench = normalize(vec3(
                (vnoise2(p.xz * 42.0 + vec2(0.1, 0.0)) - vnoise2(p.xz * 42.0 - vec2(0.1, 0.0))) * 0.06,
                1.0,
                (vnoise2(p.xz * 42.0 + vec2(0.0, 0.1)) - vnoise2(p.xz * 42.0 - vec2(0.0, 0.1))) * 0.06
            ));
            float rough = 0.58 + 0.16 * grain;
            vec3 F0 = vec3(0.04);

            vec3 lit = vec3(0.0);
            lit += evalDirectLight(nBench, V, L1, C1, albedo, 0.0, rough, F0) * sh1;
            lit += evalDirectLight(nBench, V, L2, C2, albedo, 0.0, rough, F0) * sh2;
            lit += evalDirectLight(nBench, V, L3, C3, albedo, 0.0, rough, F0) * (0.4 + 0.6 * sh1);

            // Soft studio IBL & grounded bumper bounce reflection
            vec3 R = reflect(-V, nBench);
            vec3 envSpec = sampleStudioEnv(R, rough);
            vec3 envDiff = sampleStudioEnv(nBench, 0.92);
            vec3 Fenv = F_SchlickRoughness(max(dot(nBench, V), 0.0), F0, rough);
            lit += (albedo * envDiff * 0.42 + envSpec * Fenv * 0.65) * ao;

            // Gentle distance fog into studio cyclorama backdrop
            float distFade = smoothstep(3.2, 10.5, length(p.xz));
            vec3 bgCol = sampleStudioEnv(rd, 0.45) * 0.55;
            col = mix(lit, bgCol, distFade);
        } else {
            // Hero curved vintage chrome bumper
            vec3 lp = toBumperLocal(p);
            BlisterInfo bi = evalBlisters(lp);

            // Determine if we are on intact/peeling chrome or exposed pitted substrate
            bool isChrome = (hitMat < 0.5);

            // Micro-detail normal perturbation
            float microScale = isChrome ? 0.012 : 0.14;
            vec3 mOff = vec3(0.0025, 0.0, 0.0);
            float n0 = fbm3(lp * (isChrome ? 45.0 : 95.0));
            float nx = fbm3((lp + mOff.xyy) * (isChrome ? 45.0 : 95.0));
            float ny = fbm3((lp + mOff.yxy) * (isChrome ? 45.0 : 95.0));
            float nz = fbm3((lp + mOff.yyx) * (isChrome ? 45.0 : 95.0));
            vec3 grad = vec3(nx - n0, ny - n0, nz - n0) / 0.0025;
            vec3 Np = normalize(N - grad * microScale * 0.015);

            vec3 albedo;
            float metallic;
            float roughness;
            vec3 F0;

            if (isChrome) {
                // Electroplated Chromium Skin
                // Slight cool chromium reflectance (strictly neutral in uLightMode == 1)
                vec3 chromeF0 = (uLightMode == 1) ? vec3(0.72) : vec3(0.69, 0.72, 0.76);
                // Check if viewing the underside/backing of a curled chrome flake (copper/nickel flash)
                bool isFlakeUnder = (bi.flakeMask > 0.15) && (dot(N, normalize(vec3(0.0, lp.y, lp.z + 0.3))) < 0.0);

                // Subtle fine horizontal buffing polish micro-scratches
                float buff = (vnoise2(vec2(lp.x * 18.0, lp.y * 165.0)) - 0.5) * 0.025;
                // Stretched blister domes & stress cracks have slightly hazier chrome
                float blisterHaze = smoothstep(0.003, 0.016, bi.blisterHeight) * 0.065;

                if (isFlakeUnder) {
                    // Dull nickel-copper electroplate backing on underside of curled flake
                    albedo = (uLightMode == 1) ? vec3(0.55) : vec3(0.60, 0.55, 0.48);
                    metallic = 0.88;
                    roughness = 0.28 + 0.10 * n0;
                    F0 = albedo;
                } else {
                    albedo = chromeF0;
                    metallic = 0.99;
                    roughness = clamp(0.042 + buff + blisterHaze + bi.stressCrack * 0.22, 0.032, 0.42);
                    F0 = chromeF0;

                    // Powdery white-rust oozing out of hairline stress cracks on intact blisters
                    float crackDust = bi.stressCrack * bi.whiteRust * 0.78;
                    if (crackDust > 0.01) {
                        vec3 dustCol = (uLightMode == 1) ? vec3(0.78) : vec3(0.80, 0.81, 0.78);
                        albedo = mix(albedo, dustCol, crackDust);
                        metallic = mix(metallic, 0.0, crackDust);
                        roughness = mix(roughness, 0.92, crackDust);
                        F0 = mix(F0, vec3(0.04), crackDust);
                    }
                }
            } else {
                // Exposed Pitted Gray Zinc / Nickel Alloy + Powdery White-Rust Corrosion
                float pitTex = fbm2(lp.xy * 52.0);
                float fineGrain = vnoise2(lp.xy * 140.0);

                // Dull oxidized gray zinc/nickel pot metal
                vec3 zincCol = (uLightMode == 1)
                    ? vec3(0.38 + 0.12 * pitTex)
                    : vec3(0.36, 0.375, 0.395) * (0.85 + 0.32 * pitTex);

                // Thin champagne-nickel underplate rim right near the peel hinge
                float nickelRim = exp(-pow(bi.peelSigned / 0.012, 2.0));
                vec3 nickelCol = (uLightMode == 1) ? vec3(0.56) : vec3(0.58, 0.56, 0.51);
                vec3 metalBase = mix(zincCol, nickelCol, nickelRim * 0.65);

                // Dark pit crevice grime for strong micro-contrast
                float pitDark = smoothstep(0.011, 0.018, bi.pitDepth);
                metalBase *= (1.0 - 0.38 * pitDark);

                // Powdery white-rust (zinc oxide / carbonate crust)
                float rustAmount = clamp(bi.whiteRust * (0.72 + 0.45 * fineGrain), 0.0, 1.0);
                vec3 rustCol = (uLightMode == 1)
                    ? vec3(0.76 + 0.09 * fineGrain)
                    : vec3(0.81, 0.82, 0.79) * (0.90 + 0.14 * fineGrain);

                albedo = mix(metalBase, rustCol, rustAmount);
                metallic = mix(0.52 + 0.28 * nickelRim - 0.20 * pitDark, 0.0, rustAmount);
                roughness = mix(0.62 + 0.18 * pitDark - 0.15 * nickelRim, 0.93, rustAmount);
                F0 = mix(vec3(0.04), albedo, metallic);

                // Extra granular normal roughness for powdery white-rust & pitted zinc
                vec3 pitGrad = vec3(
                    vnoise2((lp.xy + vec2(0.002, 0.0)) * 130.0) - vnoise2((lp.xy - vec2(0.002, 0.0)) * 130.0),
                    vnoise2((lp.xy + vec2(0.0, 0.002)) * 130.0) - vnoise2((lp.xy - vec2(0.0, 0.002)) * 130.0),
                    0.0
                );
                Np = normalize(Np + pitGrad * (0.35 + 0.30 * rustAmount));
            }

            // Direct studio lights
            vec3 lit = vec3(0.0);
            lit += evalDirectLight(Np, V, L1, C1, albedo, metallic, roughness, F0) * sh1;
            lit += evalDirectLight(Np, V, L2, C2, albedo, metallic, roughness, F0) * sh2;
            lit += evalDirectLight(Np, V, L3, C3, albedo, metallic, roughness, F0) * (0.35 + 0.65 * sh1);

            // High-contrast studio environment reflection (crucial for mirror chrome!)
            vec3 R = reflect(-V, Np);
            float NoV = max(dot(Np, V), 0.001);
            vec3 envSpec = sampleStudioEnv(R, roughness);
            vec3 envDiff = sampleStudioEnv(Np, 0.92);
            vec3 Fenv = F_SchlickRoughness(NoV, F0, roughness);

            // Crisp grazing highlight on curling razor-thin chrome flake edges
            float flakeEdgeBoost = (isChrome && bi.flakeMask > 0.12)
                ? (0.28 * pow(1.0 - NoV, 2.5))
                : 0.0;

            vec3 kD_env = (1.0 - Fenv) * (1.0 - metallic);
            // Attenuate specular reflection in deep occluded crevices & beneath curled flakes
            float specAO = mix(ao * ao, ao, 0.45);
            lit += kD_env * albedo * envDiff * 0.48 * ao;
            lit += envSpec * Fenv * (0.88 + flakeEdgeBoost) * specAO;

            // Subtle bench bounce illumination on underside of bumper
            float underBounce = smoothstep(0.15, -0.65, Np.y) * smoothstep(0.45, 0.0, p.y);
            vec3 bounceCol = (uLightMode == 1) ? vec3(0.14) : vec3(0.13, 0.14, 0.15);
            lit += bounceCol * albedo * underBounce * 0.35;

            col = lit;
        }
    } else {
        // Studio cyclorama backdrop
        col = sampleStudioEnv(rd, 0.42) * 0.48;
    }

    // Exposure & ACES filmic tone mapping (calibrated to keep hero lum cleanly in 12..245, 0% clipped)
    col *= 0.78;
    col = acesToneMap(col);

    // Subtle lift & soft roll-off to guarantee 0% crushed black and lumMax <= 243 (0% clipped)
    col = mix(vec3(0.016), vec3(0.892), col);

    // Gentle studio vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.86 + 0.14 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.22);
    col *= vig;

    // Linear to sRGB
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
