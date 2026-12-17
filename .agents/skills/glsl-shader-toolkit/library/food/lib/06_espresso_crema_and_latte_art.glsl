#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// Constants & Safe Math Helpers
// ============================================================================

const float PI = 3.14159265359;
const float CUP_H = 0.90;
const float CUP_WALL = 0.086;
const float LIQ_Y = 0.818;

const int MAT_BENCH = 0;
const int MAT_PORCELAIN = 1;
const int MAT_COFFEE = 2;

float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

vec3 safeNormalize(vec3 v) {
    float l = dot(v, v);
    return l > 1e-12 ? v * inversesqrt(l) : vec3(0.0, 1.0, 0.0);
}

vec2 safeNormalize2(vec2 v) {
    float l = dot(v, v);
    return l > 1e-12 ? v * inversesqrt(l) : vec2(1.0, 0.0);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

// ============================================================================
// Procedural Noise & Cellular Micro-Bubbles
// ============================================================================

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

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm4(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm2(vec2 p) {
    float v = 0.5 * vnoise(p);
    p = mat2(0.80, 0.60, -0.60, 0.80) * p * 2.04 + vec2(11.3, 23.7);
    v += 0.25 * vnoise(p);
    return v * 1.3333;
}

// Returns vec3(distToCenter, edgeDist, cellId)
vec3 voronoiBubbles(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float md = 8.0;
    float md2 = 8.0;
    float id = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.15 + 0.70 * o) - f;
            float d = dot(r, r);
            if (d < md) {
                md2 = md;
                md = d;
                id = o.x;
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    float d1 = safeSqrt(md);
    float d2 = safeSqrt(md2);
    return vec3(d1, d2 - d1, id);
}

// ============================================================================
// Cup Profile Helpers
// ============================================================================

// Outer radius of the thick-walled Italian porcelain cappuccino/latte cup
float cupOuterR(float y) {
    float t = clamp(y / CUP_H, 0.0, 1.0);
    float u = 1.0 - t;
    // Graceful flared bowl: 0.56 at foot -> 1.02 at rim
    float body = 0.56 + 0.46 * (1.0 - u * u * (0.62 + 0.38 * u));
    // Subtle ceramic foot ring collar at base
    float foot = 0.012 * exp(-pow((y - 0.032) / 0.022, 2.0));
    return body + foot;
}

float cupInnerR(float y) {
    return cupOuterR(y) - CUP_WALL;
}

float liqInnerR() {
    return cupInnerR(LIQ_Y);
}

// ============================================================================
// Latte Art & Espresso Crema Pattern
// ============================================================================

// Shared graceful Rosetta + Tulip latte art mask (fills ~68-75% of cup diameter)
// Returns vec2(milkCore, petalRidge)
vec2 evalRosettaShape(vec2 p, float openVal) {
    if (openVal <= 0.001) return vec2(0.0);

    // Subtle fluid draw-through pull along center axis (creates authentic barista cleft & stem)
    float stemActive = smoothstep(0.40, 1.0, openVal);
    float centerPull = exp(-p.x * p.x / 0.016) * smoothstep(-0.72, 0.62, p.y);
    vec2 q = p;
    q.y -= 0.14 * centerPull * stemActive;

    // 1. Broad sweeping tulip base cradle at bottom of the cup
    float baseReveal = smoothstep(0.06, 0.55, openVal);
    vec2 bp = q - vec2(0.0, -0.44);
    // Curve upward smoothly along the cup rim
    bp.y -= 0.52 * bp.x * bp.x;
    float baseWidth = 0.62;
    float bX = abs(bp.x) / baseWidth;
    float bThick = 0.105 * (1.0 - 0.65 * bX * bX) * smoothstep(1.06, 0.72, bX);
    float baseWrap = (1.0 - smoothstep(bThick * 0.45, max(bThick, 0.008), abs(bp.y))) *
                     smoothstep(1.05, 0.85, bX) * baseReveal;

    // 2. Five graceful paired Rosetta fern leaves sweeping outward and curling downward
    float leafReveal = smoothstep(0.14, 0.85, openVal);
    float leaves = 0.0;
    float leafRidge = 0.0;
    for (int i = 0; i < 5; i++) {
        float fi = float(i) / 4.0;
        // Tier vertical position from lower-mid (-0.28) to upper (+0.26)
        float cy = mix(-0.26, 0.25, fi);
        // Wide lush lower petals tapering gracefully toward the crown
        float spanX = mix(0.68, 0.34, fi);
        // Sweeping downward curl (mimics viscous crema wrap during barista wiggle)
        float curl = mix(0.72, 0.48, fi);

        float ax = abs(q.x);
        float xn = ax / spanX;
        if (xn < 1.15) {
            // Curved leaf spine
            float spineY = cy - curl * q.x * q.x + 0.055 * sin(xn * PI);
            float dy = q.y - spineY;

            // Teardrop / lanceolate leaf half-thickness: plump in mid-leaf, tapered at center & tip
            float taper = sin(clamp(xn, 0.0, 1.0) * PI);
            float halfH = mix(0.062, 0.048, fi) * (0.28 + 0.88 * pow(max(taper, 0.0), 0.72));

            // Smooth leaf mask
            float petal = (1.0 - smoothstep(halfH * 0.42, max(halfH, 0.008), abs(dy))) *
                          smoothstep(1.04, 0.82, xn) *
                          smoothstep(0.015, 0.085, ax);

            // Progressive unfurling from bottom tier to top tier with uOpen
            float tierStage = smoothstep(fi * 0.42, fi * 0.42 + 0.42, leafReveal);
            float pVal = petal * tierStage;
            leaves = max(leaves, pVal);
            leafRidge = max(leafRidge, pVal * (1.0 - abs(dy) / max(halfH, 0.01)));
        }
    }

    // 3. Plump Tulip Heart crown at top of the Rosetta
    float heartReveal = smoothstep(0.38, 0.96, openVal);
    vec2 hp = p - vec2(0.0, 0.42);
    // Classic lush heart SDF (wider lobes, gentle top cleft, pointed bottom meeting stem)
    hp.x *= 1.05;
    float heartCleft = 0.26 * safeSqrt(abs(hp.x) + 0.004);
    vec2 hc = vec2(hp.x, hp.y - heartCleft + 0.07);
    float hDist = length(hc * vec2(0.95, 1.12));
    float heartOuter = 1.0 - smoothstep(0.20, 0.265, hDist);
    // Subtle nested crema crescent inside the heart for authentic tulip-pour layering
    float innerCrescent = smoothstep(0.095, 0.125, hDist) * (1.0 - smoothstep(0.135, 0.165, hDist)) *
                          smoothstep(-0.04, 0.10, hp.y);
    float heart = clamp(heartOuter - innerCrescent * 0.36, 0.0, 1.0) * heartReveal;

    // 4. Delicate silky draw-through stem connecting crown heart through Rosetta center
    float stemW = mix(0.028, 0.016, smoothstep(-0.48, 0.36, p.y));
    float stemLine = exp(-pow(p.x / stemW, 2.0)) *
                     smoothstep(-0.56, -0.36, p.y) *
                     (1.0 - smoothstep(0.26, 0.44, p.y)) *
                     stemActive * 0.88;

    float art = max(max(leaves, heart), max(baseWrap, stemLine));
    float ridge = max(leafRidge, max(heart * 0.95, baseWrap * 0.8));

    // Radial reveal from center as uOpen increases from 0 -> 1
    float r = length(p);
    float radialReveal = 1.0 - smoothstep(0.22 + 0.68 * openVal, 0.42 + 0.68 * openVal, r);
    float master = smoothstep(0.0, 0.15, openVal) * radialReveal;

    return vec2(clamp(art * master, 0.0, 1.0), clamp(ridge * master, 0.0, 1.0));
}

// Fast height-only milk foam mask for raymarching relief (used inside map())
float evalFoamReliefFast(vec2 xz, float openVal) {
    float rIn = liqInnerR();
    vec2 uv = xz / rIn;
    if (dot(uv, uv) > 1.02 || openVal <= 0.001) return 0.0;

    // Orient Rosetta gracefully toward the hero 3/4 camera
    vec2 p = rot2(0.24) * uv;
    vec2 ros = evalRosettaShape(p, openVal);
    return ros.x * 0.65 + ros.y * 0.35;
}

struct CoffeeSample {
    vec3 albedo;
    float milkMask;
    float foamRelief;
    float oilGloss;
    float bubbleBump;
    vec2 bubbleGrad;
};

CoffeeSample evalCoffeeSurface(vec2 xz, float openVal, float viewDist) {
    CoffeeSample cs;
    float rIn = liqInnerR();
    vec2 uv = xz / rIn;
    float rad = length(uv);

    // Orient Rosetta gracefully toward the camera
    vec2 p = rot2(0.24) * uv;

    // Gentle live micro-convection drift
    float tDrift = uTime * 0.02;

    // Smooth viscous fluid domain warp (espresso + steamed milk shear)
    vec2 warp1 = vec2(
        fbm4(p * 2.6 + vec2(1.7, 3.2) + tDrift * 0.2),
        fbm4(p * 2.6 + vec2(6.4, 2.1) - tDrift * 0.15)
    ) - 0.5;
    vec2 warp2 = vec2(
        fbm2(p * 5.2 + warp1 * 1.2 + vec2(9.2, 4.7)),
        fbm2(p * 5.2 + warp1 * 1.2 + vec2(2.3, 8.5))
    ) - 0.5;

    // ------------------------------------------------------------------
    // 1. Velvety Tiger-Striped Espresso Crema Base
    // ------------------------------------------------------------------
    float ang = atan(p.y, p.x + 1e-6);
    float swirlAng = ang + 1.25 * (1.0 - rad) + 0.55 * warp1.x;
    vec2 cremaCoord = vec2(cos(swirlAng), sin(swirlAng)) * rad;

    // Smooth, rich tiger-stripe espresso ribbons (no noisy high-freq grain)
    float f1 = fbm4(cremaCoord * 3.4 + warp1 * 1.25);
    float f2 = fbm4(cremaCoord * 6.8 + warp2 * 0.70 + vec2(f1 * 2.1, -f1 * 1.6));
    float tigerBand = sin(f1 * 11.5 + f2 * 6.2 + rad * 4.5);
    float tigerStripe = smoothstep(-0.40, 0.52, tigerBand);
    float softMottle = fbm2(p * 9.0 + warp2 * 0.5);

    // Rich hazelnut-gold & mahogany espresso crema palette (linear space)
    vec3 colDarkEspresso = vec3(0.075, 0.026, 0.009);
    vec3 colMahogany     = vec3(0.25, 0.095, 0.028);
    vec3 colHazelnut     = vec3(0.56, 0.285, 0.095);
    vec3 colGoldCrema    = vec3(0.75, 0.46, 0.185);

    vec3 cremaCol = mix(colMahogany, colHazelnut, tigerStripe);
    cremaCol = mix(cremaCol, colDarkEspresso, smoothstep(0.60, 0.85, f2) * 0.65);
    cremaCol = mix(cremaCol, colGoldCrema, smoothstep(0.52, 0.84, softMottle) * 0.36 * (1.0 - 0.45 * rad));

    // Rich darker crema ring pushed toward the cup wall meniscus
    float rimDark = smoothstep(0.68, 0.99, rad);
    cremaCol = mix(cremaCol, colDarkEspresso * 1.35, rimDark * 0.48);

    // Framing mahogany halo around poured Rosetta latte art
    float pourHalo = smoothstep(0.45, 0.82, rad) * (1.0 - smoothstep(0.88, 0.99, rad));
    cremaCol = mix(cremaCol, colMahogany * 0.78, pourHalo * openVal * 0.42);

    // ------------------------------------------------------------------
    // 2. Silky Micro-Foam Rosetta & Tulip Latte Art
    // ------------------------------------------------------------------
    // Subtle organic fluid distortion so petals look hand-poured, never geometric
    vec2 pf = p + warp1 * 0.048 + warp2 * 0.015;
    vec2 ros = evalRosettaShape(pf, openVal);
    float milkMask = smoothstep(0.06, 0.86, ros.x);

    // Soft creamy cafe-au-lait under-swirl where steamed milk folds under crema
    float underSwirl = smoothstep(0.28, 0.78, fbm4(pf * 3.8 + warp1 * 1.1)) *
                       (1.0 - smoothstep(0.32, 0.82, rad)) *
                       smoothstep(0.02, 0.45, openVal);

    vec3 colMilkPure  = vec3(0.94, 0.90, 0.83);
    vec3 colMilkWarm  = vec3(0.83, 0.70, 0.53);
    vec3 colCafeCreme = vec3(0.66, 0.44, 0.24);

    vec3 col = mix(cremaCol, colCafeCreme, underSwirl * 0.30);
    vec3 milkCol = mix(colMilkWarm, colMilkPure, smoothstep(0.20, 0.82, milkMask));
    col = mix(col, milkCol, milkMask);

    // ------------------------------------------------------------------
    // 3. Distance-Filtered Fine Micro-Bubble Satin Texture (zero salt-and-pepper)
    // ------------------------------------------------------------------
    // Attenuate fine cellular octave with viewing distance to avoid hero-distance aliasing
    float macroDetail = clamp(1.0 - smoothstep(1.35, 3.10, viewDist), 0.18, 1.0);

    vec2 bUV1 = xz * 42.0 + warp1 * 1.2;
    vec2 bUV2 = xz * 84.0 + warp2 * 1.5;
    vec3 vb1 = voronoiBubbles(bUV1);
    vec3 vb2 = voronoiBubbles(bUV2);

    float meniscusZone = smoothstep(0.76, 0.99, rad);
    float boundaryZone = milkMask * (1.0 - milkMask) * 4.0;
    float bubbleVisibility = (mix(0.22, 0.48, 1.0 - milkMask) + 0.32 * meniscusZone + 0.18 * boundaryZone) * macroDetail;

    // Smooth spherical bubble caps (smooth C1 falloff prevents harsh sparkle)
    float dome1 = pow(max(1.0 - vb1.x / 0.46, 0.0), 1.6) * smoothstep(0.45, 0.62, vb1.z);
    float dome2 = pow(max(1.0 - vb2.x / 0.48, 0.0), 1.6) * smoothstep(0.25, 0.45, vb2.z) * macroDetail;

    float bubbleRing1 = smoothstep(0.32, 0.42, vb1.x) * (1.0 - smoothstep(0.42, 0.50, vb1.x)) * smoothstep(0.45, 0.62, vb1.z);
    col *= 1.0 - 0.10 * bubbleRing1 * bubbleVisibility;
    col += vec3(0.032, 0.025, 0.018) * dome1 * bubbleVisibility * (1.0 - 0.5 * milkMask);

    // Smooth finite-difference bubble normal perturbation (wider eps + filtered)
    float eps = 0.0038;
    vec3 vb1x = voronoiBubbles((xz + vec2(eps, 0.0)) * 42.0 + warp1 * 1.2);
    vec3 vb1z = voronoiBubbles((xz + vec2(0.0, eps)) * 42.0 + warp1 * 1.2);
    vec3 vb2x = voronoiBubbles((xz + vec2(eps, 0.0)) * 84.0 + warp2 * 1.5);
    vec3 vb2z = voronoiBubbles((xz + vec2(0.0, eps)) * 84.0 + warp2 * 1.5);

    float h0 = (dome1 * 0.65 + dome2 * 0.35) * bubbleVisibility;
    float hx = (pow(max(1.0 - vb1x.x / 0.46, 0.0), 1.6) * smoothstep(0.45, 0.62, vb1x.z) * 0.65 +
                pow(max(1.0 - vb2x.x / 0.48, 0.0), 1.6) * smoothstep(0.25, 0.45, vb2x.z) * macroDetail * 0.35) * bubbleVisibility;
    float hz = (pow(max(1.0 - vb1z.x / 0.46, 0.0), 1.6) * smoothstep(0.45, 0.62, vb1z.z) * 0.65 +
                pow(max(1.0 - vb2z.x / 0.48, 0.0), 1.6) * smoothstep(0.25, 0.45, vb2z.z) * macroDetail * 0.35) * bubbleVisibility;

    cs.albedo = col;
    cs.milkMask = milkMask;
    cs.foamRelief = ros.x * 0.6 + ros.y * 0.4;
    cs.oilGloss = mix(0.82, 0.24, milkMask) + 0.16 * meniscusZone;
    cs.bubbleBump = h0;
    cs.bubbleGrad = vec2(hx - h0, hz - h0) / eps;
    return cs;
}

// ============================================================================
// Scene SDF (Fast, Distance-Only map(p))
// ============================================================================

// Distance to a 2D capsule segment
float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}

// Porcelain cup body + sculpted ear handle
float sdPorcelainCup(vec3 p) {
    float r = length(p.xz);
    float y = p.y;

    // Bounding sphere quick-out for far rays
    vec3 bc = p - vec3(0.15, 0.45, 0.0);
    float bd = length(bc) - 1.55;
    if (bd > 0.35) return bd;

    float rOut = cupOuterR(y);
    float rIn  = rOut - CUP_WALL;

    // Thick-walled porcelain bowl:
    // Distance to outer revolved surface (scaled by 0.72 to account for wall slope)
    float dOuterWall = (r - rOut) * 0.72;
    float dBottom = -y;
    float dTop = y - CUP_H;

    // Rounded bullnose lip at the top rim (radius = CUP_WALL * 0.5)
    float rimR = CUP_WALL * 0.5;
    float rimCenterR = cupOuterR(CUP_H - rimR) - rimR;
    vec2 qRim = vec2(r - rimCenterR, y - (CUP_H - rimR));
    float dRim = length(qRim) - rimR;

    // Solid outer cup hull with gently rounded bottom edge
    float dSolid = smax(dOuterWall, max(dBottom, dTop), 0.032);

    // Hollow interior cavity (negative inside: r < rIn and y > 0.12)
    float dInnerWall = (r - rIn) * 0.72;
    float dInnerFloor = 0.12 - y;
    float dCavity = smax(dInnerWall, dInnerFloor, 0.06);

    // Subtract cavity from solid cup, then union the smooth rounded rim torus
    float dCup = smax(dSolid, -dCavity, 0.012);
    dCup = smin(dCup, dRim, 0.015);

    // Subtle recessed porcelain foot ring underside
    float dFootRecess = max(r - 0.42, y - 0.018);
    dCup = max(dCup, -dFootRecess);

    // Sculpted ergonomic porcelain ear handle on +X side (slightly angled -12 deg)
    vec3 hp = p;
    hp.xz = rot2(-0.22) * hp.xz;
    // Elliptical C-loop in XY plane
    vec2 hCenter = vec2(1.01, 0.54);
    vec2 hRel = hp.xy - hCenter;
    // Slight graceful taper & ear tilt
    hRel.x -= 0.08 * hRel.y;
    vec2 hRadii = vec2(0.32, 0.25);
    // Approximate distance to ellipse arc
    vec2 eNorm = hRel / hRadii;
    float eLen = length(eNorm);
    float dEllipse = abs(eLen - 1.0) * min(hRadii.x, hRadii.y);

    // Keep only the exterior ear arc (x > -0.10 relative to handle center)
    float dArcClip = -(hRel.x + 0.08);
    float dHandlePath = smax(dEllipse, dArcClip, 0.04);

    // Oval handle cross-section (wider vertically/tangentially, sleeker in Z)
    float handleThick = mix(0.056, 0.046, smoothstep(0.0, 0.32, hRel.x));
    float dHandle = length(vec2(dHandlePath, hp.z * 0.82)) - handleThick;
    // Ensure handle stays strictly outside inner cavity
    dHandle = max(dHandle, rIn + 0.02 - r);

    // Smooth ceramic glaze weld where handle meets cup body
    float d = smin(dCup, dHandle, 0.038);

    return d;
}

// Espresso crema & raised micro-foam liquid volume with cup-wall meniscus creep
float sdCoffeeVolume(vec3 p) {
    float r = length(p.xz);
    float rInTop = liqInnerR();
    // Use height-dependent inner radius so coffee NEVER protrudes through the tapered lower cup wall
    float rInLocal = cupInnerR(clamp(p.y, 0.0, LIQ_Y));

    // Quick bounding reject (liquid only occupies top layer inside cup bowl)
    float dCyl = r - (rInLocal + 0.004);
    float dBot = (LIQ_Y - 0.08) - p.y;
    if (dCyl > 0.25 || p.y > CUP_H + 0.15 || dBot > 0.25) {
        return max(max(dCyl, dBot), p.y - (LIQ_Y + 0.04));
    }

    // Wall proximity for delicate capillary meniscus creep up the porcelain inner wall
    float wallDist = max(0.0, rInTop - r);
    float meniscus = 0.024 * exp(-wallDist * 23.0);

    // Gentle surface-tension dome in the center
    float dome = 0.013 * (1.0 - smoothstep(0.0, 0.92, r / rInTop));

    // Raised micro-foam relief where milk latte art floats above espresso crema
    float foam = evalFoamReliefFast(p.xz, uOpen);
    float relief = 0.009 * foam * (1.0 - smoothstep(0.84, 0.99, r / rInTop));

    float surfY = LIQ_Y + meniscus + dome + relief;

    // Liquid occupies strictly inside the upper inner cup cavity
    float dTop = (p.y - surfY) * 0.85;
    return max(max(dTop, dBot), dCyl);
}

// Distance-only map for fast raymarching & normals
float map(vec3 p) {
    float dBench = p.y;
    float dCup = sdPorcelainCup(p);
    float dCoffee = sdCoffeeVolume(p);
    return min(dBench, min(dCup, dCoffee));
}

// Material ID lookup at hit point
int getMaterial(vec3 p) {
    float dBench = p.y;
    float dCup = sdPorcelainCup(p);
    float dCoffee = sdCoffeeVolume(p);
    if (dCoffee <= dCup && dCoffee <= dBench) return MAT_COFFEE;
    if (dCup <= dBench) return MAT_PORCELAIN;
    return MAT_BENCH;
}

// Tetrahedron normal with strict unit-sign weights
vec3 calcNormal(vec3 p, float e) {
    const vec2 k = vec2(1.0, -1.0);
    return safeNormalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// ============================================================================
// Raymarching, Soft Shadows & Ambient Occlusion
// ============================================================================

float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.0;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00055 * (1.0 + 0.35 * t)) return t;
        t += d;
        if (t > tMax) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 40; i++) {
        float h = map(ro + rd * t);
        if (h < 0.0004) return 0.0;
        res = min(res, k * h / max(t, 1e-4));
        t += clamp(h, 0.015, 0.22);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.018 + 0.065 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.1 * occ, 0.12, 1.0);
}

// ============================================================================
// Procedural Studio Skybox (Softboxes + Negative-Fill Flags)
// ============================================================================

struct StudioRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    vec3 envTint;
    float keyShadowK;
};

StudioRig getStudioRig(int mode) {
    StudioRig r;
    if (mode == 1) {
        // Neutral Grayscale Studio
        r.keyDir = safeNormalize(vec3(-0.62, 0.72, 0.52));
        r.keyCol = vec3(2.45);
        r.fillDir = safeNormalize(vec3(0.75, 0.45, 0.42));
        r.fillCol = vec3(0.88);
        r.rimDir = safeNormalize(vec3(0.18, 0.52, -0.84));
        r.rimCol = vec3(1.15);
        r.envTint = vec3(1.0);
        r.keyShadowK = 6.5;
    } else if (mode == 2) {
        // Grazing Raking Studio Light (sculpts raised foam relief & micro-bubbles)
        r.keyDir = safeNormalize(vec3(-0.92, 0.27, 0.28));
        r.keyCol = vec3(3.20, 2.75, 2.25);
        r.fillDir = safeNormalize(vec3(0.72, 0.58, 0.35));
        r.fillCol = vec3(0.45, 0.50, 0.58);
        r.rimDir = safeNormalize(vec3(0.32, 0.36, -0.88));
        r.rimCol = vec3(1.45, 1.25, 1.02);
        r.envTint = vec3(0.95, 0.92, 0.88);
        r.keyShadowK = 8.0;
    } else if (mode == 3) {
        // Backlit / Rim Studio (luminous porcelain lip & glossy coffee-oil reflection)
        r.keyDir = safeNormalize(vec3(-0.18, 0.46, -0.87));
        r.keyCol = vec3(3.10, 2.72, 2.28);
        r.fillDir = safeNormalize(vec3(0.68, 0.56, 0.58));
        r.fillCol = vec3(0.76, 0.80, 0.86);
        r.rimDir = safeNormalize(vec3(0.55, 0.38, -0.74));
        r.rimCol = vec3(1.85, 1.58, 1.28);
        r.envTint = vec3(0.96, 0.95, 0.93);
        r.keyShadowK = 5.5;
    } else {
        // Hero Warm Studio (mode 0)
        r.keyDir = safeNormalize(vec3(-0.60, 0.74, 0.48));
        r.keyCol = vec3(2.65, 2.42, 2.12);
        r.fillDir = safeNormalize(vec3(0.78, 0.44, 0.38));
        r.fillCol = vec3(0.76, 0.82, 0.92);
        r.rimDir = safeNormalize(vec3(0.24, 0.48, -0.84));
        r.rimCol = vec3(1.55, 1.38, 1.18);
        r.envTint = vec3(1.0, 0.97, 0.93);
        r.keyShadowK = 6.0;
    }
    return r;
}

// Rectangular softbox mask in direction space
float softboxMask(vec3 d, vec3 centerDir, vec3 upRef, vec2 halfSize, float edgeSoft) {
    vec3 w = safeNormalize(centerDir);
    vec3 u = safeNormalize(cross(upRef, w));
    vec3 v = cross(w, u);
    float dz = dot(d, w);
    if (dz <= 0.0) return 0.0;
    vec2 proj = vec2(dot(d, u), dot(d, v)) / max(dz, 0.15);
    vec2 q = abs(proj) - halfSize;
    float dist = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    return 1.0 - smoothstep(-edgeSoft, edgeSoft, dist);
}

vec3 sampleStudioEnv(vec3 d, StudioRig rig, float roughness) {
    float y = clamp(d.y, -1.0, 1.0);
    // Smooth studio cyclorama gradient
    vec3 floorBounce = vec3(0.14, 0.125, 0.115) * rig.envTint;
    vec3 horizonCol  = vec3(0.26, 0.245, 0.235) * rig.envTint;
    vec3 zenithCol   = vec3(0.18, 0.185, 0.20) * rig.envTint;

    vec3 env = y < 0.0
        ? mix(horizonCol, floorBounce, smoothstep(0.0, -0.55, y))
        : mix(horizonCol, zenithCol, smoothstep(0.0, 0.85, y));

    float soft = 0.08 + roughness * 0.65;

    // Overhead key softbox
    float sbKey = softboxMask(d, rig.keyDir, vec3(0.0, 1.0, 0.0), vec2(0.42, 0.28), soft);
    env += rig.keyCol * sbKey * (1.25 / (1.0 + roughness * 2.2));

    // Side fill strip softbox
    float sbFill = softboxMask(d, rig.fillDir, vec3(0.0, 1.0, 0.0), vec2(0.24, 0.45), soft * 1.2);
    env += rig.fillCol * sbFill * (1.05 / (1.0 + roughness * 1.8));

    // Back rim softbox
    float sbRim = softboxMask(d, rig.rimDir, vec3(0.0, 1.0, 0.0), vec2(0.55, 0.20), soft);
    env += rig.rimCol * sbRim * (1.15 / (1.0 + roughness * 2.0));

    // Negative-fill studio flags (creates crisp dark contrast edges on glossy porcelain glaze)
    float negFlag1 = softboxMask(d, safeNormalize(vec3(-0.88, 0.14, -0.44)), vec3(0.0, 1.0, 0.0), vec2(0.22, 0.48), 0.10 + roughness * 0.4);
    float negFlag2 = softboxMask(d, safeNormalize(vec3(0.86, 0.12, -0.48)), vec3(0.0, 1.0, 0.0), vec2(0.18, 0.44), 0.10 + roughness * 0.4);
    env *= 1.0 - 0.68 * max(negFlag1, negFlag2);

    return env;
}

// ============================================================================
// GGX PBR Microfacet Shading
// ============================================================================

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float gv = NoL * safeSqrt(NoV * NoV * (1.0 - a2) + a2);
    float gl = NoV * safeSqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(gv + gl, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    float f = pow(max(1.0 - VoH, 0.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 Lcol, vec3 albedo, float rough, vec3 F0, float sssAmt, vec3 sssCol) {
    vec3 H = safeNormalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.0025);
    float D = D_GGX(NoH, a);
    float Vis = V_SmithGGX(NoV, NoL, a);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = D * Vis * F * NoL;
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo * (NoL / PI);

    // Soft wrap subsurface scattering for micro-foam & porcelain rim
    float wrapL = max((dot(N, L) + 0.45) / 1.45, 0.0);
    float backScatter = pow(max(dot(V, -L + N * 0.45), 0.0), 3.0);
    vec3 sss = sssCol * sssAmt * (0.28 * wrapL + 0.35 * backScatter) / PI;

    return (diff + spec + sss) * Lcol;
}

// ============================================================================
// Material Shading
// ============================================================================

vec3 shadeBench(vec3 p, vec3 N, vec3 V, StudioRig rig) {
    // Honed warm-charcoal studio stone / slate bench
    float g1 = fbm4(p.xz * 2.2);
    float g2 = fbm2(p.xz * 14.0);
    float micro = vnoise(p.xz * 65.0);

    vec3 baseCol = (uLightMode == 1)
        ? vec3(0.24, 0.24, 0.24)
        : vec3(0.22, 0.20, 0.185);

    baseCol *= (0.90 + 0.14 * g1 + 0.05 * g2 - 0.03 * micro);

    // Subtle studio vignette falloff on the tabletop
    float rad = length(p.xz);
    baseCol *= mix(1.04, 0.72, smoothstep(1.2, 5.8, rad));

    float rough = clamp(0.62 + 0.16 * g1 - 0.06 * g2, 0.35, 0.88);
    vec3 F0 = vec3(0.035);

    // Smooth analytical soft contact shadow under the cup foot (zero stepping!)
    float cupFootDist = max(0.0, length(p.xz) - 0.56);
    float contactAO = 1.0 - 0.78 * exp(-cupFootDist * 4.8);
    // Secondary subtle occlusion under the overhanging handle
    vec2 hShadowPos = rot2(-0.22) * p.xz - vec2(1.16, 0.0);
    float handleAO = 1.0 - 0.22 * exp(-dot(hShadowPos, hShadowPos) * 5.5);

    float ao = min(calcAO(p, N), contactAO * handleAO);

    // Soft directional shadows
    float shKey = calcSoftShadow(p + N * 0.004, rig.keyDir, 0.03, 5.5, rig.keyShadowK);
    float shRim = calcSoftShadow(p + N * 0.004, rig.rimDir, 0.03, 5.5, 4.0);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, rig.keyDir, rig.keyCol, baseCol, rough, F0, 0.0, vec3(0.0)) * shKey;
    col += evalDirectLight(N, V, rig.fillDir, rig.fillCol, baseCol, rough, F0, 0.0, vec3(0.0)) * (0.45 + 0.55 * ao);
    col += evalDirectLight(N, V, rig.rimDir, rig.rimCol, baseCol, rough, F0, 0.0, vec3(0.0)) * shRim * 0.55;

    // Ambient + studio reflection
    vec3 R = reflect(-V, N);
    vec3 envDiff = sampleStudioEnv(N, rig, 0.92);
    vec3 envSpec = sampleStudioEnv(R, rig, rough);
    vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);

    col += baseCol * envDiff * 0.42 * ao;
    col += envSpec * F * 0.35 * ao;
    return col;
}

vec3 shadePorcelain(vec3 p, vec3 N, vec3 V, StudioRig rig) {
    // Classic warm Italian glazed porcelain
    vec3 albedo = (uLightMode == 1)
        ? vec3(0.86, 0.86, 0.86)
        : vec3(0.92, 0.895, 0.855);

    // Ultra-subtle ceramic glaze micro-variation
    float glazeVar = fbm2(p.xz * 8.0 + p.y * 6.0);
    albedo *= 0.985 + 0.025 * glazeVar;

    // Delicate coffee-crema meniscus creep stain right along the inner wall above liquid
    float r = length(p.xz);
    float rIn = cupInnerR(p.y);
    float isInner = smoothstep(0.025, -0.008, r - rIn);
    float creepBand = smoothstep(LIQ_Y + 0.045, LIQ_Y + 0.002, p.y) * smoothstep(LIQ_Y - 0.02, LIQ_Y + 0.008, p.y);
    float creepNoise = 0.65 + 0.35 * fbm2(vec2(atan(p.z, p.x + 1e-6) * 5.0, p.y * 28.0));
    float stain = isInner * creepBand * creepNoise * 0.52;
    albedo = mix(albedo, vec3(0.42, 0.21, 0.075), stain);

    // Porcelain glaze: very smooth clearcoat-like dielectric
    float rough = mix(0.075, 0.14, stain);
    vec3 F0 = vec3(0.046);

    // Subtle warm ceramic subsurface translucency near the rim
    float rimThin = smoothstep(0.68, CUP_H, p.y);
    float sssAmt = 0.12 + 0.16 * rimThin;
    vec3 sssCol = (uLightMode == 1) ? vec3(0.85) : vec3(0.96, 0.86, 0.72);

    float ao = calcAO(p, N);
    float shKey = calcSoftShadow(p + N * 0.003, rig.keyDir, 0.02, 4.0, rig.keyShadowK);
    float shRim = calcSoftShadow(p + N * 0.003, rig.rimDir, 0.02, 4.0, 4.5);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, rig.keyDir, rig.keyCol, albedo, rough, F0, sssAmt, sssCol) * (0.20 + 0.80 * shKey);
    col += evalDirectLight(N, V, rig.fillDir, rig.fillCol, albedo, rough, F0, sssAmt * 0.5, sssCol) * (0.55 + 0.45 * ao);
    col += evalDirectLight(N, V, rig.rimDir, rig.rimCol, albedo, rough, F0, sssAmt * 1.2, sssCol) * (0.25 + 0.75 * shRim);

    // Crisp glazed porcelain reflections of studio softboxes + negative-fill flags
    vec3 R = reflect(-V, N);
    vec3 envDiff = sampleStudioEnv(N, rig, 0.90);
    vec3 envSpec = sampleStudioEnv(R, rig, rough);
    vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);

    // Warm coffee bounce lighting onto the inner porcelain lip above the espresso
    float innerBounce = isInner * smoothstep(CUP_H + 0.02, LIQ_Y, p.y) * max(-N.y * 0.5 + 0.5, 0.0);
    vec3 coffeeBounceCol = mix(vec3(0.45, 0.22, 0.07), vec3(0.75, 0.62, 0.48), uOpen * 0.55);

    col += albedo * envDiff * 0.36 * ao;
    col += albedo * coffeeBounceCol * innerBounce * 0.24;
    col += envSpec * F * (0.85 * ao + 0.15);

    return col;
}

vec3 shadeCoffee(vec3 p, vec3 Ngeom, vec3 V, StudioRig rig, float viewDist) {
    CoffeeSample cs = evalCoffeeSurface(p.xz, uOpen, viewDist);

    // Perturb shading normal with distance-filtered micro-bubble satin texture
    float bumpStrength = mix(0.011, 0.008, cs.milkMask);
    vec3 N = safeNormalize(Ngeom - vec3(cs.bubbleGrad.x, 0.0, cs.bubbleGrad.y) * bumpStrength);

    // Smooth glossy coffee-oil clearcoat normal (velvety reflection, zero salt-and-pepper sparkle)
    vec3 Noil = safeNormalize(mix(Ngeom, N, 0.22));

    vec3 albedo = cs.albedo;
    // Base satin micro-foam / crema roughness
    float baseRough = mix(0.34, 0.26, cs.milkMask);
    // Thin glossy coffee-oil sheen layer
    float oilRough = mix(0.105, 0.17, cs.milkMask);

    vec3 F0Base = vec3(0.028);
    vec3 F0Oil  = vec3(0.036);

    // Rich creamy subsurface scattering in micro-foam & golden crema
    float sssAmt = mix(0.28, 0.48, cs.milkMask);
    vec3 sssCol = mix(vec3(0.72, 0.34, 0.10), vec3(0.98, 0.90, 0.78), cs.milkMask);

    float ao = calcAO(p, Ngeom);
    // Soft meniscus cup-wall occlusion right at the edge
    float rNorm = length(p.xz) / liqInnerR();
    float wallAO = 1.0 - 0.24 * smoothstep(0.84, 1.0, rNorm);
    ao *= wallAO;

    float shKey = calcSoftShadow(p + Ngeom * 0.004, rig.keyDir, 0.015, 2.5, rig.keyShadowK);
    float shRim = calcSoftShadow(p + Ngeom * 0.004, rig.rimDir, 0.015, 2.5, 5.0);

    vec3 col = vec3(0.0);
    // Base satin micro-foam + crema diffuse & specular
    col += evalDirectLight(N, V, rig.keyDir, rig.keyCol, albedo, baseRough, F0Base, sssAmt, sssCol) * (0.22 + 0.78 * shKey);
    col += evalDirectLight(N, V, rig.fillDir, rig.fillCol, albedo, baseRough, F0Base, sssAmt * 0.5, sssCol) * (0.55 + 0.45 * ao);
    col += evalDirectLight(N, V, rig.rimDir, rig.rimCol, albedo, baseRough, F0Base, sssAmt * 1.15, sssCol) * (0.25 + 0.75 * shRim);

    // Dual-lobe glossy coffee-oil specular sheen (catches crisp studio highlights on crema & meniscus)
    vec3 Hkey = safeNormalize(V + rig.keyDir);
    vec3 Hrim = safeNormalize(V + rig.rimDir);
    float aOil = max(oilRough * oilRough, 0.002);
    float NoV = max(dot(Noil, V), 0.001);

    float NoLKey = max(dot(Noil, rig.keyDir), 0.0);
    float specOilKey = D_GGX(max(dot(Noil, Hkey), 0.0), aOil) *
                       V_SmithGGX(NoV, NoLKey, aOil) * NoLKey;
    vec3 FoilKey = F_Schlick(max(dot(V, Hkey), 0.0), F0Oil);

    float NoLRim = max(dot(Noil, rig.rimDir), 0.0);
    float specOilRim = D_GGX(max(dot(Noil, Hrim), 0.0), aOil) *
                       V_SmithGGX(NoV, NoLRim, aOil) * NoLRim;
    vec3 FoilRim = F_Schlick(max(dot(V, Hrim), 0.0), F0Oil);

    col += (specOilKey * FoilKey * rig.keyCol * (0.25 + 0.75 * shKey) +
            specOilRim * FoilRim * rig.rimCol * (0.30 + 0.70 * shRim)) * cs.oilGloss * 0.85;

    // Environment diffuse + silky wet-paint & oil reflection
    vec3 R = reflect(-V, Noil);
    vec3 envDiff = sampleStudioEnv(N, rig, 0.92);
    vec3 envSpec = sampleStudioEnv(R, rig, oilRough);
    vec3 Fenv = F_Schlick(NoV, F0Oil);

    col += albedo * envDiff * 0.36 * ao;
    col += envSpec * Fenv * (0.55 + 0.45 * cs.oilGloss) * (0.65 + 0.35 * ao);

    return col;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// ============================================================================
// Camera Setup
// ============================================================================

void getCamera(int camMode, out vec3 ro, out vec3 ta, out float fov) {
    if (camMode == 1) {
        // ~2.5x Macro Close-up on crema micro-bubbles, raised Rosetta foam & meniscus creep
        ro = vec3(-0.36, 1.72, 1.18);
        ta = vec3(0.08, 0.83, 0.04);
        fov = 0.56;
    } else {
        // Hero 3/4 Studio Framing (full thick-walled cup + handle + bench + full Rosetta view)
        ro = vec3(-0.55, 2.28, 2.95);
        ta = vec3(0.08, 0.48, 0.0);
        fov = 0.72;
    }
}

// ============================================================================
// Main Render
// ============================================================================

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);

    vec3 ro, ta;
    float fov;
    getCamera(uCamMode, ro, ta, fov);

    vec3 fw = safeNormalize(ta - ro);
    vec3 rt = safeNormalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    vec3 rd = safeNormalize(fw + (uv.x * rt + uv.y * up) * fov);

    StudioRig rig = getStudioRig(uLightMode);

    float tMax = 14.0;
    float t = raymarch(ro, rd, tMax);

    vec3 col;
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        int mat = getMaterial(p);
        float normEps = (mat == MAT_COFFEE) ? 0.0012 : 0.0018;
        vec3 N = (mat == MAT_BENCH) ? vec3(0.0, 1.0, 0.0) : calcNormal(p, normEps);
        vec3 V = -rd;

        if (mat == MAT_COFFEE) {
            col = shadeCoffee(p, N, V, rig, t);
        } else if (mat == MAT_PORCELAIN) {
            col = shadePorcelain(p, N, V, rig);
        } else {
            col = shadeBench(p, N, V, rig);
        }

        // Gentle studio atmospheric depth blend toward cyclorama horizon on distant bench
        if (mat == MAT_BENCH) {
            float fog = 1.0 - exp(-0.022 * t * t);
            vec3 bgCol = sampleStudioEnv(vec3(rd.x, max(rd.y, 0.02), rd.z), rig, 0.75);
            col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
        }
    } else {
        col = sampleStudioEnv(rd, rig, 0.65);
    }

    // Pure neutral grayscale studio inspection mode (uLightMode == 1)
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Calibrated studio exposure -> ACES filmic -> sRGB
    col *= 1.08;
    col = acesToneMap(col);

    // Subtle photographic vignette
    vec2 q = gl_FragCoord.xy / max(uResolution.xy, vec2(1.0));
    float vig = 0.90 + 0.10 * pow(max(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.0), 0.25);
    col *= vig;

    // Gamma encode to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
