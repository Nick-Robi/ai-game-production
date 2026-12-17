#version 300 es
// Unglazed terracotta with grog: 3D wheel-thrown unglazed terracotta vessel
// rim/cylinder cutaway grounded on a studio bench; matte porous iron-oxide red
// clay body with concentric potter's finger-throwing ribs, exposed angular pale
// quartz/chamotte grog grains protruding subtly from the clay matrix, fine
// kiln-blush color variation, and a clean cutaway wall; uOpen (0..1) wets the
// lower half with dark capillary water absorption.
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

// -----------------------------------------------------------------------------
// Math & NaN-safe helpers
// -----------------------------------------------------------------------------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }

vec3 safeNorm(vec3 v) {
    float l2 = dot(v, v);
    return l2 > 1e-12 ? v * inversesqrt(l2) : vec3(0.0, 1.0, 0.0);
}

float safePow(float x, float e) {
    return pow(max(x, 1e-6), e);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float hash31(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

vec3 hash33(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.xxy + p.yxx) * p.zyx);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);
    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float s = 0.54 * vnoise3(p);
    s += 0.28 * vnoise3(p * 2.07 + vec3(13.1, 7.4, 5.2));
    s += 0.18 * vnoise3(p * 4.19 + vec3(3.7, 19.3, 11.8));
    return s;
}

// -----------------------------------------------------------------------------
// Wheel-Thrown Terracotta Vessel Profile & Cutaway Geometry
// -----------------------------------------------------------------------------
const float VESSEL_H = 0.94;
const float FLOOR_H  = 0.088;

// Cutaway wedge: removes front-right sector (angles ~0.42..1.72 rad)
// Two inward-pointing normal vectors for the two radial cut planes
const vec2 CUT_N1 = vec2(-0.40776,  0.91309); // normal for plane at theta = 0.42 rad
const vec2 CUT_N2 = vec2( 0.98877, -0.14944); // normal for plane at theta = 1.72 rad

float safeAtan(float z, float x) {
    return (abs(x) + abs(z) > 1e-6) ? atan(z, x) : 0.0;
}

// Outer wheel-thrown profile radius as a function of height y (0..VESSEL_H)
float vesselOuterR(float y) {
    float t = sat(y / VESSEL_H);
    // Slightly inset trimmed foot ring at base, gentle swelling belly, subtle neck, rolled lip
    float baseR = 0.415;
    float belly = 0.088 * sin(t * PI * 0.92);
    float shoulder = -0.022 * smoothstep(0.58, 0.88, t);
    float lipRoll = 0.024 * exp(-sq((t - 0.955) / 0.055));
    // Trimmed foot undercut near y = 0.035..0.075
    float footTrim = -0.015 * (1.0 - smoothstep(0.02, 0.09, t));
    // Crisp potter's turning groove just above the foot
    float footGroove = -0.0055 * exp(-sq((t - 0.095) / 0.012));
    return baseR + belly + shoulder + lipRoll + footTrim + footGroove;
}

// Wall thickness tapers smoothly from heavy base to mid-wall, thickening slightly at rolled lip
float vesselWallThick(float y) {
    float t = sat(y / VESSEL_H);
    float baseThick = mix(0.074, 0.054, smoothstep(0.0, 0.42, t));
    float lipThick = 0.011 * exp(-sq((t - 0.95) / 0.065));
    return baseThick + lipThick;
}

// Concentric wheel-thrown potter's finger-throwing ribs (spiral pitch + organic hand wobble)
float throwingRibs(float y, float theta, bool isInner) {
    float t = sat(y / VESSEL_H);
    // Subtle helical pitch of continuous upward hand pull on the potter's wheel
    float spiralY = y + 0.0065 * (theta / (2.0 * PI));
    // Slight organic spacing wobble so ribs feel hand-thrown, not machined
    float wobble = 0.004 * sin(y * 11.5 + 0.7) + 0.002 * sin(theta * 2.0 + y * 5.0);
    float s = spiralY + wobble;

    // Primary finger-pad ribs (~55-68 rad/m -> ~10-12 ribs up the vessel)
    float freq = isInner ? 62.0 : 54.0;
    float ph = s * freq;
    // Asymmetric finger-pad wave: broader concave finger troughs, slightly sharper ridges
    float rib = sin(ph) + 0.24 * sin(ph * 2.0 - 0.55) + 0.10 * sin(ph * 3.0 + 0.2);
    // Secondary fine rib-tool chatter
    float subRib = 0.28 * sin(s * 145.0 + 1.1);

    // Mask ribs smoothly off the trimmed foot and the rolled top lip
    float mask = smoothstep(0.075, 0.16, t) * (1.0 - smoothstep(0.87, 0.96, t));
    float amp = isInner ? 0.0068 : 0.0052;
    return (rib * 0.72 + subRib * 0.28) * amp * mask;
}

// Distance to the cutaway wedge (negative inside the removed front-right sector)
float cutawayWedgeSDF(vec2 xz) {
    // Region removed: dot(xz, CUT_N1) > 0 AND dot(xz, CUT_N2) > 0
    // Inside removed wedge => min(d1, d2) > 0; so negated gives SDF of the solid remainder
    float d1 = dot(xz, CUT_N1);
    float d2 = dot(xz, CUT_N2);
    // Offset slightly from origin so the two cut planes meet cleanly at the axis
    return -min(d1 + 0.004, d2 + 0.004);
}

// Base macro + throwing-rib vessel SDF (without grog grains)
// Also used as fast conservative bound before evaluating 3D grog lattice
float vesselBodySDF(vec3 p) {
    float r = length(p.xz);
    float theta = safeAtan(p.z, p.x);

    // Subtle hand-thrown out-of-roundness (~0.004)
    float handEcc = 0.0042 * sin(theta * 2.0 + p.y * 2.2) + 0.0022 * cos(theta * 3.0 - p.y * 3.5);

    float yClamped = clamp(p.y, 0.0, VESSEL_H);
    float rOut = vesselOuterR(yClamped) + handEcc + throwingRibs(yClamped, theta, false);
    float rIn  = rOut - vesselWallThick(yClamped) + throwingRibs(yClamped, theta, true) * 0.85;

    // Outer solid cylinder with rounded rolled top rim and grounded base
    float dOuterWall = r - rOut;
    float dTop = p.y - VESSEL_H;
    float dBot = -p.y;

    // Rounded fire-smoothed lip at the top rim
    float dOuter = smax(dOuterWall, dTop, 0.024);
    dOuter = smax(dOuter, dBot, 0.008);

    // Interior hollow cavity (starts above FLOOR_H with gentle interior floor curve)
    float floorCurve = FLOOR_H + 0.012 * sq(r / max(rIn, 0.1));
    // Spiral potter's throwing swirl on the interior bottom floor
    float floorSpiral = 0.0022 * sin(r * 78.0 - theta * 1.0) * (1.0 - smoothstep(0.18, 0.34, r));
    float dCavitySide = r - rIn;
    float dCavityBot = (floorCurve + floorSpiral) - p.y;
    float dCavity = smax(dCavitySide, dCavityBot, 0.036);

    // Hollow vessel: outer minus cavity
    float dShell = smax(dOuter, -dCavity, 0.016);

    // Subtle foot-ring recess on the underside (keeps grounded perimeter ring at y = 0)
    float footRecess = max(r - 0.32, p.y - 0.014);
    dShell = max(dShell, -footRecess);

    // Clean radial cutaway wall (smooth chamfer 0.0035 for realistic fired ceramic edge)
    float dCut = cutawayWedgeSDF(p.xz);
    float dVessel = smax(dShell, -dCut, 0.0035);

    return dVessel * 0.88;
}

// -----------------------------------------------------------------------------
// 3D Angular Quartz / Chamotte Grog Grains & Pitted Pores
// -----------------------------------------------------------------------------
// Evaluates protruding angular grog grains and pitted clay pores near p.
// Returns vec3(grogDistDelta, grogMask, grogType)
// grogDistDelta < 0 means a grog grain protrudes outward; > 0 means a tiny pore pit.
vec3 evalGrogAndPores(vec3 p, float dBody) {
    // Exact conservative shell prune: grog only protrudes within ~0.007 of clay surface
    if (abs(dBody) > 0.022) return vec3(0.0, 0.0, 0.0);

    float bestProtrude = 0.0;
    float grogMask = 0.0;
    float grogType = 0.0;
    float pitDepth = 0.0;

    // Tier A: Coarse angular quartz & chamotte grog grains (cell = 0.044)
    const float cellA = 0.044;
    vec3 gA = p / cellA;
    vec3 iA = floor(gA);
    vec3 fA = gA - iA;

    for (int oz = -1; oz <= 1; oz++) {
        for (int oy = -1; oy <= 1; oy++) {
            for (int ox = -1; ox <= 1; ox++) {
                vec3 off = vec3(float(ox), float(oy), float(oz));
                vec3 id = iA + off;
                float occ = hash31(id + vec3(19.7, 53.1, 7.3));
                if (occ < 0.56) continue;

                vec3 rnd = hash33(id + vec3(41.2, 11.8, 87.4));
                vec3 dCell = (off + 0.18 + 0.64 * rnd) - fA;
                float d2 = dot(dCell, dCell);
                if (d2 > 0.42) continue;

                // Angular faceted polyhedron (rotated anisotropic L-inf / octahedral blend)
                vec3 q = dCell * cellA;
                float a1 = rnd.x * 6.2831;
                float a2 = rnd.y * 6.2831;
                q.xz = rot2(a1) * q.xz;
                q.xy = rot2(a2) * q.xy;

                float grainR = mix(0.0036, 0.0082, safePow(rnd.z, 1.35));
                vec3 aq = abs(q) / vec3(1.18, 0.85, 0.96);
                // Faceted angular quartz/chamotte shape (mix of cube + octahedron)
                float dOct = (aq.x + aq.y + aq.z) * 0.62;
                float dBox = max(aq.x, max(aq.y, aq.z));
                float dPoly = mix(dBox, dOct, 0.45) - grainR;

                if (dPoly < 0.0018) {
                    // Protrusion amount: grain sticks subtly out of clay surface
                    float protrude = max(0.0, -dPoly) * 0.62;
                    if (protrude > bestProtrude) {
                        bestProtrude = protrude;
                        grogType = hash31(id + vec3(91.3, 3.7, 29.1));
                    }
                    grogMask = max(grogMask, 1.0 - smoothstep(-0.0012, 0.0014, dPoly));
                }
            }
        }
    }

    // Tier B: Fine sandy grog & burnout pinholes (single nearest-cell fast check, cell = 0.019)
    const float cellB = 0.019;
    vec3 gB = p / cellB;
    vec3 iB = floor(gB);
    vec3 fB = gB - iB;
    vec3 rndB = hash33(iB + vec3(7.1, 63.4, 21.9));
    float occB = hash31(iB + vec3(33.2, 81.5, 14.2));
    vec3 qB = (0.20 + 0.60 * rndB - fB) * cellB;
    float distB = length(qB);

    if (occB > 0.72) {
        // Tiny pale quartz/sand fleck
        float rB = mix(0.0016, 0.0032, rndB.x);
        float prB = max(0.0, rB - distB) * 0.55;
        if (prB > bestProtrude) {
            bestProtrude = prB;
            grogType = rndB.z;
        }
        grogMask = max(grogMask, 1.0 - smoothstep(rB * 0.65, rB * 1.15, distB));
    } else if (occB < 0.16) {
        // Small burnout air-pore pit in porous clay matrix
        float rPit = mix(0.0020, 0.0042, rndB.y);
        pitDepth = max(0.0, rPit - distB) * 0.50;
    }

    float delta = -bestProtrude + pitDepth;
    return vec3(delta, sat(grogMask), grogType);
}

// Distance-only map(p) for fast raymarching, normals, and soft shadows
float map(vec3 p) {
    float dBody = vesselBodySDF(p);
    if (abs(dBody) > 0.022) return dBody;
    vec3 gp = evalGrogAndPores(p, dBody);
    return (dBody + gp.x) * 0.85;
}

// -----------------------------------------------------------------------------
// Capillary Water Absorption Field (uOpen 0..1)
// -----------------------------------------------------------------------------
// Returns vec2(wetnessMask, capillaryEdgeBand)
vec2 evalCapillaryWetness(vec3 p) {
    float open = sat(uOpen);
    if (open <= 0.001) return vec2(0.0, 0.0);

    // Water wicks from y = 0 up to ~58% of vessel height as uOpen goes 0 -> 1
    float baseLevel = mix(-0.03, VESSEL_H * 0.59, open);
    // Organic porous wicking front: low + medium 3D noise + slight wicking along throwing ribs
    float theta = safeAtan(p.z, p.x);
    float nLow = fbm3(vec3(p.xz * 3.8, p.y * 2.2) + vec3(4.1, 1.7, 8.3)) - 0.5;
    float nMid = vnoise3(p * 18.0 + vec3(2.3, 9.1, 5.4)) - 0.5;
    float ribWick = 0.008 * sin(p.y * 54.0 + theta * 0.5);
    float localLevel = baseLevel + (0.075 * nLow + 0.022 * nMid + ribWick) * smoothstep(0.0, 0.18, open);

    float distToLine = p.y - localLevel;
    // Soft capillary transition zone (~0.042 tall)
    float wet = 1.0 - smoothstep(-0.026, 0.028, distToLine);
    // Narrow damp fringe right at the advancing wicking tide-line
    float edgeBand = exp(-sq(distToLine / 0.024)) * smoothstep(0.02, 0.15, open);
    return vec2(sat(wet), sat(edgeBand));
}

// -----------------------------------------------------------------------------
// Raymarching, Normals & Soft Shadows
// -----------------------------------------------------------------------------
float trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 160; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00035) return t;
        float stepScale = (d < 0.028) ? 0.65 : 0.85;
        t += max(0.00028, d * stepScale);
        if (t > maxT) break;
    }
    return -1.0;
}

vec3 calcNormal(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * map(p + e.xyy) +
        e.yyx * map(p + e.yyx) +
        e.yxy * map(p + e.yxy) +
        e.xxx * map(p + e.xxx)
    );
}

float softShadow(vec3 ro, vec3 rd, float maxT, float k) {
    float res = 1.0;
    float t = 0.012;
    for (int i = 0; i < 36; i++) {
        float d = vesselBodySDF(ro + rd * t);
        if (d < 0.0004) return 0.04;
        res = min(res, clamp(k * d / t, 0.04, 1.0));
        t += clamp(d * 0.82, 0.009, 0.18);
        if (t > maxT) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.018 * float(i * i);
        float d = vesselBodySDF(p + n * h);
        occ += max(0.0, h - d) * sca;
        sca *= 0.62;
    }
    return clamp(1.0 - 1.35 * occ, 0.20, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky (Softboxes + Negative-Fill Flags) & Lighting Rig
// -----------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 c = mix(vec3(0.045, 0.048, 0.055), vec3(0.26, 0.28, 0.31), smoothstep(-0.20, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.05 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.15, a.y);
    float blur = 0.075 + rough * 0.85;

    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.58) - 0.64, abs(uv.y - 0.25) - 0.72));
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.28) - 0.22, abs(uv.y + 0.10) - 1.35));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y + 1.50) - 0.30, abs(uv.x) - 1.70));
    float above = smoothstep(0.05, 0.24, a.y);

    float az = safeAtan(a.z, a.x);
    float sideWin = exp(-sq((az + 1.15) / (0.14 + rough * 0.52))) *
                    smoothstep(-0.30, 0.0, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(1.9) : vec3(2.05, 1.94, 1.80);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.1) : vec3(1.18, 1.38, 1.68);
    vec3 winCol  = (uLightMode == 1) ? vec3(1.0) : vec3(1.25, 1.12, 0.98);

    c += winCol * sideWin;
    c = c * (1.0 - 0.80 * negFlag * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        float backPanel = exp(-sq((az + 1.55) / (0.28 + rough * 0.44))) * smoothstep(-0.15, 0.35, a.y);
        c = c * 0.40 + vec3(2.8, 2.5, 2.15) * backPanel;
    }
    return c;
}

void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-2.1, 2.8, 2.0) - p * 0.20);
        keyCol  = vec3(1.12);
        fillDir = safeNorm(vec3(2.6, 1.7, 1.1) - p * 0.20);
        fillCol = vec3(0.32);
        rimDir  = safeNorm(vec3(0.2, 2.1, -2.8) - p * 0.20);
        rimCol  = vec3(0.38);
    } else if (uLightMode == 2) {
        // Grazing raking light across the concentric throwing ribs & protruding grog grains
        keyDir  = safeNorm(vec3(-3.6, 0.92, 0.85) - p * 0.18);
        keyCol  = vec3(1.58, 1.42, 1.24);
        fillDir = safeNorm(vec3(2.4, 1.4, 1.5) - p * 0.18);
        fillCol = vec3(0.20, 0.25, 0.34);
        rimDir  = safeNorm(vec3(1.2, 1.4, -2.5) - p * 0.18);
        rimCol  = vec3(0.36, 0.40, 0.48);
    } else if (uLightMode == 3) {
        // Backlit / rim light carving the vessel silhouette, rolled lip & cutaway wall
        keyDir  = safeNorm(vec3(-0.3, 1.65, -3.2) - p * 0.18);
        keyCol  = vec3(1.68, 1.48, 1.22);
        fillDir = safeNorm(vec3(-2.1, 2.0, 2.2) - p * 0.18);
        fillCol = vec3(0.26, 0.30, 0.38);
        rimDir  = safeNorm(vec3(2.4, 1.3, -1.6) - p * 0.18);
        rimCol  = vec3(0.92, 0.78, 0.62);
    } else {
        // Studio hero lighting (warm softbox key, cool slate fill, crisp rim)
        keyDir  = safeNorm(vec3(-2.1, 2.75, 2.05) - p * 0.20);
        keyCol  = vec3(1.28, 1.16, 1.02);
        fillDir = safeNorm(vec3(2.6, 1.75, 1.05) - p * 0.20);
        fillCol = vec3(0.28, 0.35, 0.46);
        rimDir  = safeNorm(vec3(0.4, 2.15, -2.7) - p * 0.20);
        rimCol  = vec3(0.54, 0.49, 0.44);
    }
}

// -----------------------------------------------------------------------------
// Physically Based Oren-Nayar Matte Diffuse & GGX Microfacet Specular
// -----------------------------------------------------------------------------
float orenNayar(vec3 n, vec3 v, vec3 l, float rough) {
    float ndl = max(dot(n, l), 0.0);
    if (ndl <= 0.0) return 0.0;
    float ndv = max(dot(n, v), 0.001);
    float s2 = rough * rough;
    float A = 1.0 - 0.5 * (s2 / (s2 + 0.33));
    float B = 0.45 * (s2 / (s2 + 0.09));

    float cosPhiDiff = dot(safeNorm(l - n * ndl), safeNorm(v - n * ndv));
    float sinAlpha = sqrt(max(0.0, 1.0 - min(ndl, ndv) * min(ndl, ndv)));
    float tanBeta = sqrt(max(0.0, 1.0 - max(ndl, ndv) * max(ndl, ndv))) / max(max(ndl, ndv), 0.02);
    return ndl * (A + B * max(0.0, cosPhiDiff) * sinAlpha * tanBeta);
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.02);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.004, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(6.0, a2 * ndl / max(denom * 4.0 * (ndl + 0.14) * (ndv + 0.14), 1e-5));
}

// -----------------------------------------------------------------------------
// fwidth-Filtered Terracotta Micro-Relief (Sandy Matrix & Throwing Striations)
// -----------------------------------------------------------------------------
float terracottaMicroHeight(vec3 p, float theta, float isCutFace, float microAA) {
    // Fine horizontal wet-sponge throwing striations wrapping around the wheel axis
    float stria = sin(p.y * 340.0 + theta * 2.0 + 3.0 * vnoise3(p * 16.0));
    stria = 0.5 + 0.5 * stria;
    // Fine sandy clay matrix grain
    float grain = vnoise3(p * 115.0) * 0.62 + vnoise3(p * 245.0) * 0.38;
    // On the cutaway wall, fracture grain dominates over horizontal wheel striations
    float h = mix(mix(grain, stria, 0.34), grain * 1.15, isCutFace);
    return mix(0.5, h, microAA);
}

// -----------------------------------------------------------------------------
// Terracotta Vessel Shading
// -----------------------------------------------------------------------------
vec3 shadeTerracotta(vec3 p, vec3 nBase, vec3 rd, float pxSize, float fwHint) {
    float aaScale = clamp(fwHint, pxSize * 0.6, pxSize * 3.5);
    float microAA = 1.0 - smoothstep(0.0012, 0.0075, aaScale);

    float theta = safeAtan(p.z, p.x);
    float dBody = vesselBodySDF(p);
    vec3 gp = evalGrogAndPores(p, dBody);
    float grogMask = gp.y;
    float grogType = gp.z;
    float isPit = smoothstep(0.0002, 0.0016, gp.x);

    // Detect clean cutaway cross-section wall faces
    float dCut1 = abs(dot(p.xz, CUT_N1) + 0.004);
    float dCut2 = abs(dot(p.xz, CUT_N2) + 0.004);
    float isCutFace = 1.0 - smoothstep(0.002, 0.011, min(dCut1, dCut2));

    // Clamped finite-difference micro-normal for sandy porous clay & throwing striations
    float epsM = max(0.0014, pxSize * 0.80);
    float hC = terracottaMicroHeight(p, theta, isCutFace, microAA);
    float hX = terracottaMicroHeight(p + vec3(epsM, 0.0, 0.0), theta, isCutFace, microAA);
    float hY = terracottaMicroHeight(p + vec3(0.0, epsM, 0.0), theta, isCutFace, microAA);
    float hZ = terracottaMicroHeight(p + vec3(0.0, 0.0, epsM), theta, isCutFace, microAA);

    vec3 gradM = clamp(vec3(hX - hC, hY - hC, hZ - hC) / epsM, vec3(-45.0), vec3(45.0));
    // Project micro-gradient into tangent plane of nBase
    gradM -= nBase * dot(gradM, nBase);

    // Capillary wetness from uOpen (0..1)
    vec2 cap = evalCapillaryWetness(p);
    float wetness = cap.x;
    float wetEdge = cap.y;

    // Wet water film slightly softens micro-grain roughness; grog grains keep crisp facets
    float microAmp = mix(0.0038, 0.0022, wetness) * (1.0 - 0.65 * grogMask);
    vec3 n = safeNorm(nBase - gradM * microAmp);

    // ---- Iron-Oxide Red Clay Albedo + Kiln Blush + Exposed Grog Grains ----
    float blushLow  = fbm3(p * 2.1 + vec3(1.4, 0.3, 3.2));
    float blushFine = fbm3(p * 7.8 + vec3(6.2, 2.5, 1.9));
    float tH = sat(p.y / VESSEL_H);

    // Rich authentic unglazed terracotta iron-oxide palette (linear RGB)
    vec3 clayCore   = vec3(0.41, 0.148, 0.076);
    vec3 clayBlush  = vec3(0.56, 0.265, 0.132); // warm pale kiln-draft apricot blush
    vec3 clayToast  = vec3(0.26, 0.095, 0.052); // deeper reduction/toasted sienna

    // Directional kiln-blush clouding across the shoulder and upper belly
    float blushMask = smoothstep(0.32, 0.78, blushLow + 0.18 * sin(theta + 0.8) + 0.12 * tH);
    float toastMask = smoothstep(0.58, 0.92, (1.0 - blushLow) * 0.7 + 0.35 * smoothstep(0.62, 0.98, tH));

    vec3 clayAlbedo = mix(clayCore, clayBlush, blushMask * 0.62);
    clayAlbedo = mix(clayAlbedo, clayToast, toastMask * 0.42);
    clayAlbedo *= 0.91 + 0.18 * blushFine;

    // Subtle darkening in recessed throwing-rib troughs & micro-pores
    float ribShade = 0.5 + 0.5 * sin(p.y * 54.0 + 0.4);
    clayAlbedo *= mix(0.93, 1.04, ribShade * (1.0 - isCutFace));
    clayAlbedo *= 1.0 - 0.34 * isPit;

    // Clean cutaway cross-section reveals slightly rawer, denser inner clay body
    vec3 cutTint = mix(vec3(0.36, 0.132, 0.068), vec3(0.46, 0.185, 0.096), blushFine);
    clayAlbedo = mix(clayAlbedo, cutTint, isCutFace * 0.48);

    // Exposed angular grog grains: pale quartz, warm cream chamotte, and rare dark iron speckle
    vec3 quartzCol   = vec3(0.76, 0.71, 0.62);
    vec3 chamotteCol = vec3(0.64, 0.47, 0.31);
    vec3 ironSpeck   = vec3(0.11, 0.075, 0.060);
    vec3 grogCol = (grogType > 0.42)
        ? mix(chamotteCol, quartzCol, smoothstep(0.42, 0.88, grogType))
        : ((grogType < 0.14) ? ironSpeck : chamotteCol);

    // Extra fine grog flecks visible in the cutaway cross-section
    float cutFleck = smoothstep(0.76, 0.88, vnoise3(p * 95.0)) * isCutFace * microAA;
    vec3 baseAlbedo = mix(clayAlbedo, grogCol, sat(grogMask + cutFleck * 0.55));

    // ---- Capillary Water Absorption (Darkening + Damp Sheen) ----
    // Porous unglazed terracotta darkens dramatically when water fills internal air pores
    vec3 wetAlbedo = safePow(baseAlbedo.r, 1.15) * vec3(1.0, 0.0, 0.0)
                   + safePow(baseAlbedo.g, 1.18) * vec3(0.0, 1.0, 0.0)
                   + safePow(baseAlbedo.b, 1.22) * vec3(0.0, 0.0, 1.0);
    wetAlbedo *= mix(0.42, 0.54, grogMask); // pale quartz grains darken less than porous clay
    baseAlbedo = mix(baseAlbedo, wetAlbedo, wetness);
    // Slight mineral darkening right at the capillary evaporation fringe
    baseAlbedo *= 1.0 - 0.10 * wetEdge;

    if (uLightMode == 1) {
        float lum = dot(baseAlbedo, vec3(0.299, 0.587, 0.114));
        baseAlbedo = vec3(mix(0.08, 0.62, sat(lum * 1.45)));
    }

    // ---- Roughness ----
    // Dry unglazed terracotta is genuinely matte (0.82 - 0.90); quartz grog slightly crisper (0.48)
    float dryRough = mix(0.86, 0.46, grogMask * smoothstep(0.42, 0.85, grogType));
    // Lower saturated zone becomes damp-sheen (0.28 - 0.38); capillary fringe stays semi-matte
    float lowerSat = wetness * (1.0 - smoothstep(0.02, 0.32, p.y / max(VESSEL_H * 0.6 * sat(uOpen), 0.05)));
    float wetRough = mix(0.56, 0.28, sat(0.45 + 0.55 * lowerSat));
    float rough = mix(dryRough, wetRough, wetness);

    // ---- Lighting, Soft Shadows, AO & Oren-Nayar Matte Shading ----
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + nBase * 0.0035, keyDir, 2.4, 5.8);
    float ao = calcAO(p, nBase);

    vec3 v = -rd;
    float onKey  = orenNayar(n, v, keyDir,  rough);
    float onFill = orenNayar(n, v, fillDir, rough);
    float onRim  = orenNayar(n, v, rimDir,  rough);

    // Subtle warm bounce from the studio bench on downward-facing surfaces
    vec3 hemiAmb = (uLightMode == 1)
        ? mix(vec3(0.08), vec3(0.18), 0.5 + 0.5 * n.y)
        : mix(vec3(0.085, 0.072, 0.065), vec3(0.16, 0.175, 0.195), 0.5 + 0.5 * n.y);

    vec3 diff = baseAlbedo * (
        hemiAmb * ao +
        keyCol * onKey * sh +
        fillCol * onFill * (0.45 + 0.55 * ao) +
        rimCol * onRim * (0.40 + 0.60 * ao)
    );

    // Dielectric Fresnel + microfacet specular (very restrained on dry matte clay, clearer on wet clay & quartz grains)
    float ndv = sat(dot(n, v));
    float F0 = mix(0.032, 0.044, max(grogMask, wetness));
    float F = F0 + (1.0 - F0) * safePow(1.0 - ndv, 5.0);

    vec3 refl = reflect(rd, n);
    vec3 env = studioSky(refl, p, rough);
    vec3 spec = keyCol  * ggxSpec(n, v, keyDir,  rough) * sh
              + fillCol * ggxSpec(n, v, fillDir, rough) * 0.55
              + rimCol  * ggxSpec(n, v, rimDir,  rough) * 0.70;

    float specScale = mix(0.28, 0.92, max(wetness * 0.85, grogMask * 0.45));
    vec3 specTotal = F * (env * 0.35 * ao + spec * 0.85) * specScale;

    return max(vec3(0.0), diff + specTotal);
}

// -----------------------------------------------------------------------------
// Studio Bench & ACES Tone Mapping
// -----------------------------------------------------------------------------
vec3 benchColor(vec3 p) {
    float grain = vnoise2(p.xz * 85.0) * 0.55 + vnoise2(p.xz * 210.0) * 0.45;
    vec3 base = (uLightMode == 1) ? vec3(0.24) : vec3(0.185, 0.182, 0.178);
    return base * (0.94 + 0.10 * grain);
}

vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera & Render
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.045 * sin(uTime * 0.55);
    if (uCamMode == 1) {
        // ~2.5x macro close-up on cutaway wall, throwing ribs, protruding grog & capillary wet line
        ro = vec3(0.22 + sway * 0.25, 0.56, 1.18);
        ta = vec3(-0.16, 0.44, 0.24);
        focal = 4.45;
    } else {
        // Hero 3/4 studio view of wheel-thrown terracotta vessel cutaway grounded on bench
        ro = vec3(0.68 + sway, 1.24, 2.22);
        ta = vec3(-0.02, 0.43, 0.0);
        focal = 2.65;
    }
}

vec3 renderSample(vec2 offset, float fwHint) {
    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 fwd = safeNorm(ta - ro);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float floorT = (rd.y < -0.001) ? min(FAR, -ro.y / rd.y) : FAR;
    float t = trace(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        vec3 n = calcNormal(p, clamp(pxSize * 0.75, 0.00045, 0.0018));
        return shadeTerracotta(p, n, rd, pxSize, fwHint);
    }

    if (floorT >= FAR) {
        return studioSky(rd, vec3(0.0), 0.78) * 0.24;
    }

    vec3 fp = ro + rd * floorT;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(fp + vec3(0.0, 0.004, 0.0), keyDir, 2.8, 5.0);
    // Grounded contact AO from exact vessel footprint
    float dBase = vesselBodySDF(vec3(fp.x, 0.02, fp.z));
    float contactAO = mix(0.24, 1.0, smoothstep(-0.01, 0.22, dBase));

    // Subtle damp moisture ring on the studio bench around the vessel base when uOpen > 0
    float wetRing = sat(uOpen) * (1.0 - smoothstep(0.0, 0.14 * sat(uOpen) + 0.02, max(dBase, 0.0)));
    float vig = 0.44 + 0.62 * exp(-0.14 * dot(fp.xz, fp.xz));
    vec3 bCol = benchColor(fp) * mix(1.0, 0.56, wetRing * 0.85);
    vec3 nFloor = vec3(0.0, 1.0, 0.0);

    vec3 floorLit = bCol * vig * (
        0.26 * contactAO +
        0.74 * max(keyDir.y, 0.0) * keyCol * sh * (0.45 + 0.55 * contactAO) +
        0.22 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    float ndv = sat(-rd.y);
    float floorRough = mix(0.68, 0.16, wetRing);
    float F = mix(0.02, 0.04, wetRing) + 0.16 * safePow(1.0 - ndv, 4.0);
    floorLit += F * studioSky(reflect(rd, nFloor), fp, floorRough) * mix(0.16, 0.55, wetRing) * sh * contactAO * vig;

    float fog = smoothstep(3.8, 13.5, floorT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.115) : vec3(0.088, 0.088, 0.092);
    return mix(max(vec3(0.0), floorLit), bgCol, fog);
}

void main() {
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    // 2-tap rotated grid supersampling for crisp throwing ribs & grog grains
    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 0.96);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
