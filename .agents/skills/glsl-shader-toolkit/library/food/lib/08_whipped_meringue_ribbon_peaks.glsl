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
const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_BENCH    = 0;
const int MAT_PLATE    = 1;
const int MAT_MERINGUE = 2;

float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

float safePow(float x, float y) {
    return pow(max(x, 0.0), y);
}

vec3 safeNorm(vec3 v) {
    float l = length(v);
    return (l > 1e-6) ? (v / l) : vec3(0.0, 1.0, 0.0);
}

float safeAtan(float y, float x) {
    return (abs(x) + abs(y) > 1e-6) ? atan(y, x) : 0.0;
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Procedural Noise (Fast Value / Gradient 2D & 3D)
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.03 + vec3(13.1, 7.7, 19.3);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// Geometry SDFs (Distance-Only for Fast Raymarching)
// -----------------------------------------------------------------------------

// Matte stoneware / slate studio plate resting cleanly on y = 0
float sdPlate(vec3 p) {
    float r = length(p.xz);
    float rimT = smoothstep(1.00, 1.46, r);
    float topY = 0.052 + 0.068 * rimT;
    float botY = 0.018 + 0.048 * smoothstep(1.06, 1.50, r);
    // Subtle concave inner well dip
    topY -= 0.006 * (1.0 - smoothstep(0.0, 0.95, r));

    float halfH = 0.5 * (topY - botY);
    float midY  = 0.5 * (topY + botY);
    vec2 q = vec2(max(r - 1.48, 0.0), abs(p.y - midY) - halfH);
    // Conservative Lipschitz factor (0.78) for the sloped rim profile
    return (length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.018) * 0.78;
}

// Analytical curling stiff whipped meringue ribbon peak along a tightening arc
float sdWhippedCurl(
    vec3 p,
    vec3 arcCenter,
    float rStart,
    float rShrink,
    float phiMin,
    float phiMax,
    float radBase,
    float radTip,
    float twistRate,
    float zSway
) {
    vec3 v = p - arcCenter;
    float phi = safeAtan(v.y, -v.x);
    // Move branch cut to -1.25 rad (buried inside dome) so tip curl is 100% continuous
    if (phi < -1.25) phi += TAU;

    float phiC = clamp(phi, phiMin, phiMax);
    float t = clamp((phiC - phiMin) / max(phiMax - phiMin, 1e-4), 0.0, 1.0);

    float rArc = rStart * (1.0 - rShrink * t);
    float dr = length(v.xy) - rArc;
    float dz = v.z - zSway * sin(t * 2.6);

    // Twist the cross-section along the rising curl
    vec2 cs = rot2(t * twistRate) * vec2(dr, dz);
    float ang = safeAtan(cs.y, cs.x);

    // 3-fluted pinched ribbon cross-section (sharp whipped ridges, concave scoops)
    float s3 = sin(1.5 * ang);
    float flute = 1.0 - safeSqrt(s3 * s3 + 0.025);
    // Flatten slightly into a ribbon toward the curling tip
    cs.y *= mix(1.0, 1.38, t * t);

    float rad = mix(radBase, radTip, safePow(t, 0.78));
    rad *= (0.76 + 0.42 * flute);

    float dCross = length(cs) - rad;
    float dEnd = abs(phi - phiC) * rArc;

    // Combine cross-section and arc-end distance smoothly
    return (dEnd > 0.0) ? (safeSqrt(max(dCross, 0.0) * max(dCross, 0.0) + dEnd * dEnd) + min(dCross, 0.0)) : dCross;
}

// Reusable meringue ridge height evaluation (shared by SDF & shading)
float meringueRidgeProfile(vec3 q) {
    float a = safeAtan(q.z, q.x);
    float yPos = max(q.y, 0.0);
    // Swirling spatula-swooped channels (7 primary crisp ridges)
    float swirl = a + 2.35 * safePow(yPos, 0.88);
    float s7 = sin(3.5 * swirl);
    float ridge7 = 1.0 - safeSqrt(s7 * s7 + 0.020);

    // Asymmetric secondary swoop for hand-whipped organic silhouette
    float s3 = sin(1.5 * (a + 1.55 * yPos) + 0.65);
    float ridge3 = 1.0 - safeSqrt(s3 * s3 + 0.060);

    return ridge7 * 0.78 + ridge3 * 0.22;
}

// Piped & swooped stiff egg-white meringue dome with curling whipped ribbon peaks
float sdMeringue(vec3 p) {
    vec3 q = p - vec3(0.0, 0.064, 0.0);

    // Fast bounding sphere cull
    float rBound = length(q - vec3(0.08, 0.56, 0.0));
    if (rBound > 1.55) {
        return rBound - 1.32;
    }

    // 1. Main bulbous piped teardrop dome
    float yDom = q.y - 0.33;
    float taper = mix(1.02, 0.36, smoothstep(-0.28, 0.60, yDom));
    vec3 pd = vec3(q.x / taper, yDom / 0.58, q.z / taper);
    float dDome = (length(pd) - 0.94) * min(taper, 0.58);

    // Crisp concave-scooped spiraling spatula ridges
    float hNorm = clamp(q.y / 0.92, 0.0, 1.0);
    float ridgeVal = meringueRidgeProfile(q);
    float ridgeAmp = 0.125 * smoothstep(0.0, 0.18, hNorm) * (1.0 - 0.25 * hNorm) + 0.025;
    dDome -= ridgeAmp * (ridgeVal - 0.42);

    // Soft organic pillowy tuck at the base where meringue settles on the plate
    float dBaseTuck = -(q.y + 0.004);
    dDome = smax(dDome, dBaseTuck, 0.032);

    // 2. Hero curling stiff whipped peak rising from the crown
    float dPeakMain = sdWhippedCurl(
        q,
        vec3(0.35, 0.74, 0.03), // arc center
        0.38,                   // arc radius start
        0.34,                   // tightening curl
        -0.30,                  // start inside crown
        2.12,                   // curl gracefully past apex into stiff hook
        0.27,                   // base radius
        0.011,                  // razor-thin whipped tip
        2.4,                    // ribbon twist
        0.075                   // gentle Z-sway
    );

    // 3. Secondary curling shoulder ribbon peak (back-left)
    vec3 q2 = q;
    q2.xz = rot2(2.15) * q2.xz;
    float dPeak2 = sdWhippedCurl(
        q2,
        vec3(0.56, 0.54, 0.02),
        0.30,
        0.30,
        -0.25,
        1.78,
        0.21,
        0.014,
        2.1,
        -0.05
    );

    // 4. Tertiary curling shoulder ribbon peak (front-right-low)
    vec3 q3 = q;
    q3.xz = rot2(-2.05) * q3.xz;
    float dPeak3 = sdWhippedCurl(
        q3,
        vec3(0.58, 0.46, -0.02),
        0.27,
        0.28,
        -0.25,
        1.65,
        0.19,
        0.015,
        -1.9,
        0.04
    );

    float d = smin(dDome, dPeakMain, 0.14);
    d = smin(d, dPeak2, 0.13);
    d = smin(d, dPeak3, 0.12);

    // Conservative Lipschitz factor for sharp fluted ridges & curled ribbons
    return d * 0.62;
}

float map(vec3 p) {
    float dBench = p.y;
    float dPlate = sdPlate(p);
    float dMer   = sdMeringue(p);
    return min(dBench, min(dPlate, dMer));
}

// Shadow occluders only (excludes flat bench plane so bench rays never self-band)
float mapShadow(vec3 p) {
    return min(sdPlate(p), sdMeringue(p));
}

int mapMat(vec3 p) {
    float dBench = p.y;
    float dPlate = sdPlate(p);
    float dMer   = sdMeringue(p);
    if (dMer <= dPlate && dMer <= dBench) return MAT_MERINGUE;
    if (dPlate <= dBench) return MAT_PLATE;
    return MAT_BENCH;
}

// Tetrahedron normal with exact unit-sign weights
vec3 calcNormal(vec3 p) {
    const float e = 0.00055;
    const vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Raymarching, Soft Shadows & Ambient Occlusion
// -----------------------------------------------------------------------------
float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.01;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045 * (1.0 + 0.35 * t)) {
            return t;
        }
        t += d;
        if (t > tMax) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k) {
    float res = 1.0;
    float t = tMin;
    float ph = 1e20;
    for (int i = 0; i < 56; i++) {
        float h = mapShadow(ro + rd * t);
        if (h < 0.0005) return 0.0;
        float y = (i == 0) ? 0.0 : (h * h) / max(2.0 * ph, 1e-6);
        float d = safeSqrt(max(0.0, h * h - y * y));
        res = min(res, k * d / max(t - y, 1e-4));
        ph = h;
        t += clamp(h, 0.008, 0.18);
        if (t > tMax) break;
    }
    res = clamp(res, 0.0, 1.0);
    return res * res * (3.0 - 2.0 * res);
}

float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.065 * float(i);
        float d = map(pos + nor * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.05, 1.0);
}

// Fast thickness / subsurface transmission probe for thin meringue peaks & ridges
float calcThickness(vec3 p, vec3 dir) {
    float d1 = map(p + dir * 0.055);
    float d2 = map(p + dir * 0.140);
    float d3 = map(p + dir * 0.260);
    float trans = clamp(d1 / 0.055, 0.0, 1.0) * 0.45
                + clamp(d2 / 0.140, 0.0, 1.0) * 0.35
                + clamp(d3 / 0.260, 0.0, 1.0) * 0.20;
    return clamp(trans, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Procedural Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd, int lightMode) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 skyLow  = vec3(0.11, 0.115, 0.125);
    vec3 skyMid  = vec3(0.24, 0.245, 0.255);
    vec3 skyHigh = vec3(0.34, 0.35, 0.37);

    if (lightMode == 1) {
        skyLow  = vec3(0.13);
        skyMid  = vec3(0.26);
        skyHigh = vec3(0.36);
    } else if (lightMode == 2) {
        skyLow  = vec3(0.06, 0.065, 0.075);
        skyMid  = vec3(0.13, 0.135, 0.15);
        skyHigh = vec3(0.19, 0.20, 0.22);
    } else if (lightMode == 3) {
        skyLow  = vec3(0.05, 0.055, 0.065);
        skyMid  = vec3(0.11, 0.115, 0.13);
        skyHigh = vec3(0.16, 0.17, 0.19);
    }

    vec3 col = mix(skyLow, skyMid, smoothstep(-0.15, 0.25, y));
    col = mix(col, skyHigh, smoothstep(0.25, 0.85, y));

    // Overhead diffused studio softbox
    vec3 ovDir = safeNorm(vec3(-0.15, 0.96, 0.22));
    float ovBox = smoothstep(0.84, 0.96, dot(rd, ovDir));

    // Main hero key softbox (left-front-high)
    vec3 keyBoxDir = safeNorm(vec3(-0.68, 0.56, 0.48));
    if (lightMode == 2) keyBoxDir = safeNorm(vec3(-0.92, 0.22, 0.32));
    if (lightMode == 3) keyBoxDir = safeNorm(vec3(-0.35, 0.42, -0.84));

    vec3 kbU = safeNorm(cross(vec3(0.0, 1.0, 0.0), keyBoxDir));
    vec3 kbV = cross(keyBoxDir, kbU);
    float kbDot = dot(rd, keyBoxDir);
    vec2 kbUV = vec2(dot(rd, kbU), dot(rd, kbV)) / max(kbDot, 0.15);
    float keyRect = (kbDot > 0.0) ? (smoothstep(0.55, 0.36, abs(kbUV.x)) * smoothstep(0.42, 0.26, abs(kbUV.y))) : 0.0;

    // Right cool fill strip softbox
    vec3 fillBoxDir = safeNorm(vec3(0.78, 0.34, 0.52));
    float fillSpot = smoothstep(0.76, 0.94, dot(rd, fillBoxDir));

    // Back-right rim strip softbox (for glossy ribbon edge catchlights)
    vec3 rimBoxDir = safeNorm(vec3(0.48, 0.46, -0.75));
    float rimSpot = smoothstep(0.82, 0.96, dot(rd, rimBoxDir));

    vec3 keyTint  = (lightMode == 1) ? vec3(1.0) : vec3(1.03, 0.98, 0.92);
    vec3 fillTint = (lightMode == 1) ? vec3(0.95) : vec3(0.86, 0.93, 1.04);
    vec3 rimTint  = (lightMode == 1) ? vec3(1.0) : vec3(1.05, 0.96, 0.86);

    if (lightMode == 0) {
        col += keyTint  * keyRect  * 2.20;
        col += vec3(0.98, 0.97, 0.96) * ovBox * 1.15;
        col += fillTint * fillSpot * 0.72;
        col += rimTint  * rimSpot  * 1.45;
    } else if (lightMode == 1) {
        col += vec3(1.0) * keyRect  * 2.00;
        col += vec3(1.0) * ovBox    * 1.10;
        col += vec3(0.9) * fillSpot * 0.75;
        col += vec3(1.0) * rimSpot  * 1.20;
    } else if (lightMode == 2) {
        col += keyTint  * keyRect  * 2.95;
        col += vec3(0.9) * ovBox   * 0.35;
        col += fillTint * fillSpot * 0.22;
        col += rimTint  * rimSpot  * 0.90;
    } else {
        col += rimTint  * keyRect  * 3.10;
        col += rimTint  * rimSpot  * 2.20;
        col += vec3(0.9) * ovBox   * 0.45;
        col += fillTint * fillSpot * 0.25;
    }

    // Negative-fill flags (dark vertical studio bounce cutters for crisp specular form)
    vec3 negDir1 = safeNorm(vec3(0.86, 0.14, -0.48));
    float neg1 = smoothstep(0.68, 0.88, dot(rd, negDir1));
    vec3 negDir2 = safeNorm(vec3(-0.82, 0.08, -0.56));
    float neg2 = smoothstep(0.72, 0.90, dot(rd, negDir2));
    col *= (1.0 - 0.58 * neg1) * (1.0 - 0.45 * neg2);

    // Subtle ground bounce below horizon
    if (y < 0.0) {
        col = mix(col, vec3(0.08, 0.082, 0.088), smoothstep(0.0, -0.35, y));
    }

    return col;
}

// -----------------------------------------------------------------------------
// PBR Microfacet BRDF (GGX + Schlick Fresnel)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxV = NoL * safeSqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxL = NoV * safeSqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(ggxV + ggxL, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * safePow(1.0 - clamp(VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectPBR(vec3 N, vec3 V, vec3 L, vec3 albedo, float rough, vec3 F0, float specScale) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 1e-4);
    vec3 H = safeNorm(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float Vis = V_SmithGGX(NoV, NoL, a);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = D * Vis * F * specScale;
    vec3 diff = (1.0 - F) * albedo / PI;
    return (diff + spec) * NoL;
}

// -----------------------------------------------------------------------------
// Meringue Surface Detail: Spatula Sweep Striations & Wet Micro-Bubbles
// -----------------------------------------------------------------------------
float meringueMicroHeight(vec3 p) {
    vec3 q = p - vec3(0.0, 0.064, 0.0);
    float a = safeAtan(q.z, q.x);
    float yPos = max(q.y, 0.0);

    // Delicate spatula sweep striations following the rising swirl
    float swirlPhase = a + 2.35 * safePow(yPos, 0.88);
    float stria1 = sin(swirlPhase * 42.0 + noise3(q * 7.5) * 2.4);
    float stria2 = sin(swirlPhase * 86.0 - yPos * 18.0 + noise3(q * 15.0) * 1.8);
    float striations = (0.62 * stria1 + 0.38 * stria2) * 0.0022;

    // Silky aerated micro-bubble satin dimples (ultra-fine foam texture)
    float bub1 = noise3(q * 48.0);
    float bub2 = noise3(q * 96.0 + vec3(4.1, 8.2, 2.7));
    float microBubbles = (smoothstep(0.62, 0.92, bub1) * 0.65 + smoothstep(0.65, 0.95, bub2) * 0.35) * 0.0014;

    return striations - microBubbles;
}

vec3 perturbMeringueNormal(vec3 p, vec3 N, float strength) {
    const float e = 0.0025;
    float h0 = meringueMicroHeight(p);
    float hx = meringueMicroHeight(p + vec3(e, 0.0, 0.0));
    float hy = meringueMicroHeight(p + vec3(0.0, e, 0.0));
    float hz = meringueMicroHeight(p + vec3(0.0, 0.0, e));
    vec3 g = vec3(hx - h0, hy - h0, hz - h0) / e;
    // Project gradient onto tangent plane
    g -= N * dot(g, N);
    return safeNorm(N - g * strength);
}

// -----------------------------------------------------------------------------
// Torch-Toasting Mask & Caramelization Palette (driven by uOpen 0..1)
// -----------------------------------------------------------------------------
float computeToastAmount(vec3 p, vec3 N) {
    float openClamped = clamp(uOpen, 0.0, 1.0);
    if (openClamped <= 0.001) return 0.0;

    vec3 q = p - vec3(0.0, 0.064, 0.0);
    float ridgeVal = meringueRidgeProfile(q);

    // Protruding height & curled peak exposure
    float hMask = smoothstep(0.24, 1.08, q.y);
    // Sharp ridge crests toast first
    float crestMask = smoothstep(0.45, 0.95, ridgeVal);
    // Peak tips & upper curls get extra torch heat
    float peakMask = smoothstep(0.68, 1.18, q.y);
    // Organic flame-sweep variation
    float flameNoise = fbm3(q * 4.2 + vec3(1.7, 0.3, 2.9));

    float exposure = hMask * 0.52 + crestMask * 0.38 * smoothstep(0.12, 0.55, q.y)
                   + peakMask * 0.55 + (flameNoise - 0.48) * 0.34;
    // Upward/outward surfaces catch the torch flame more directly
    exposure += max(N.y, 0.0) * 0.16;

    float threshold = mix(1.08, 0.28, openClamped);
    float toast = smoothstep(threshold, threshold + 0.42, exposure);
    return clamp(toast * smoothstep(0.0, 0.12, openClamped), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Shading
// -----------------------------------------------------------------------------
vec3 shade(vec3 p, vec3 N, vec3 V, int matId) {
    // Configure 3-point studio lights per uLightMode
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;

    if (uLightMode == 0) {
        // Hero studio: warm key softbox, cool-neutral fill, crisp warm rim
        keyDir  = safeNorm(vec3(-0.62, 0.62, 0.48));
        fillDir = safeNorm(vec3(0.76, 0.38, 0.52));
        rimDir  = safeNorm(vec3(0.44, 0.48, -0.76));
        keyCol  = vec3(1.04, 0.98, 0.91) * 2.55;
        fillCol = vec3(0.84, 0.91, 1.02) * 0.72;
        rimCol  = vec3(1.05, 0.95, 0.84) * 1.45;
    } else if (uLightMode == 1) {
        // Neutral grayscale studio
        keyDir  = safeNorm(vec3(-0.62, 0.62, 0.48));
        fillDir = safeNorm(vec3(0.76, 0.38, 0.52));
        rimDir  = safeNorm(vec3(0.44, 0.48, -0.76));
        keyCol  = vec3(1.0) * 2.45;
        fillCol = vec3(0.95) * 0.78;
        rimCol  = vec3(1.0) * 1.25;
    } else if (uLightMode == 2) {
        // Grazing raking light to accentuate spatula striations & sharp ridges
        keyDir  = safeNorm(vec3(-0.90, 0.24, 0.36));
        fillDir = safeNorm(vec3(0.72, 0.42, 0.55));
        rimDir  = safeNorm(vec3(0.55, 0.32, -0.77));
        keyCol  = vec3(1.06, 0.97, 0.88) * 3.15;
        fillCol = vec3(0.80, 0.88, 1.00) * 0.36;
        rimCol  = vec3(1.02, 0.94, 0.86) * 0.95;
    } else {
        // Backlit / rim mode for dramatic translucent meringue glow
        keyDir  = safeNorm(vec3(-0.32, 0.44, -0.84));
        fillDir = safeNorm(vec3(-0.55, 0.48, 0.68));
        rimDir  = safeNorm(vec3(0.52, 0.44, -0.73));
        keyCol  = vec3(1.08, 0.96, 0.82) * 3.10;
        fillCol = vec3(0.86, 0.92, 1.02) * 0.48;
        rimCol  = vec3(1.06, 0.94, 0.80) * 2.05;
    }

    float ao = calcAO(p, N);
    float shKey = calcSoftShadow(p + N * 0.006, keyDir, 0.024, 5.5, 8.5);
    float shRim = calcSoftShadow(p + N * 0.006, rimDir, 0.024, 5.0, 8.0);

    vec3 col = vec3(0.0);

    if (matId == MAT_MERINGUE) {
        // Apply fine spatula sweep striations & silky micro-bubble bump
        vec3 Ndet = perturbMeringueNormal(p, N, 0.85);

        // Base creamy egg-white ivory albedo
        vec3 ivoryAlbedo = (uLightMode == 1) ? vec3(0.91) : vec3(0.96, 0.935, 0.885);

        // Optional golden torch-toasting on peak tips & sharp ridges (driven by uOpen)
        float toast = computeToastAmount(p, N);
        vec3 toastGold = (uLightMode == 1) ? vec3(0.64) : vec3(0.84, 0.56, 0.24);
        vec3 toastDeep = (uLightMode == 1) ? vec3(0.28) : vec3(0.36, 0.16, 0.06);
        vec3 toastedCol = mix(toastGold, toastDeep, smoothstep(0.48, 0.96, toast));
        vec3 albedo = mix(ivoryAlbedo, toastedCol, smoothstep(0.05, 0.85, toast));

        // Dual-lobe glossy wet egg-white + silky micro-bubble satin roughness
        float microVar = noise3(p * 32.0);
        float roughWet   = mix(0.12, 0.26, toast) + (microVar - 0.5) * 0.03;
        float roughSatin = mix(0.40, 0.52, toast);
        vec3 F0 = vec3(0.032); // IOR ~1.43 glossy sugar-whipped egg white

        // Direct lighting: primary wet gloss + secondary satin sheen
        col += (evalDirectPBR(Ndet, V, keyDir, albedo, roughWet, F0, 0.95)
              + evalDirectPBR(Ndet, V, keyDir, vec3(0.0), roughSatin, F0, 0.35)) * keyCol * shKey;

        col += (evalDirectPBR(Ndet, V, fillDir, albedo, roughWet, F0, 0.85)
              + evalDirectPBR(Ndet, V, fillDir, vec3(0.0), roughSatin, F0, 0.30)) * fillCol * (0.45 + 0.55 * ao);

        col += (evalDirectPBR(Ndet, V, rimDir, albedo, roughWet, F0, 1.05)
              + evalDirectPBR(Ndet, V, rimDir, vec3(0.0), roughSatin, F0, 0.30)) * rimCol * shRim;

        // Creamy translucent ivory subsurface scattering (SSS) at thin curled ridges & peaks
        float transKey = calcThickness(p - N * 0.012, keyDir);
        float transRim = calcThickness(p - N * 0.012, rimDir);
        float transView = calcThickness(p - N * 0.010, -V);

        float wrapKey = clamp((dot(Ndet, keyDir) + 0.55) / 1.55, 0.0, 1.0);
        float backKey = safePow(clamp(dot(V, -keyDir + Ndet * 0.35), 0.0, 1.0), 2.5);
        float backRim = safePow(clamp(dot(V, -rimDir + Ndet * 0.35), 0.0, 1.0), 2.2);

        vec3 sssTint = (uLightMode == 1)
            ? vec3(0.88)
            : mix(vec3(1.00, 0.86, 0.66), vec3(0.86, 0.44, 0.16), toast * 0.75);

        float sssBoost = (uLightMode == 3) ? 1.55 : 0.95;
        vec3 sss = sssTint * (
            keyCol * (0.20 * wrapKey * (0.4 + 0.6 * transKey) + 0.48 * backKey * transKey) +
            rimCol * (0.22 * transRim + 0.58 * backRim * transRim) +
            fillCol * (0.14 * transView)
        ) * sssBoost * (1.0 - 0.55 * toast);
        col += sss * albedo;

        // Environment specular reflection (sharp wet studio softbox ribbons + soft satin IBL)
        vec3 R = reflect(-V, Ndet);
        float NoV = max(dot(Ndet, V), 0.0);
        vec3 Fenv = F_Schlick(NoV, F0);
        vec3 envSharp = studioEnv(R, uLightMode);
        vec3 envBroad = studioEnv(safeNorm(mix(R, Ndet, 0.55)), uLightMode);
        vec3 envDiff  = studioEnv(Ndet, uLightMode);

        col += envDiff * albedo * 0.24 * ao;
        col += mix(envSharp, envBroad, clamp(roughWet * 2.2, 0.0, 1.0)) * Fenv * mix(1.05, 0.65, toast) * (0.35 + 0.65 * ao);
        // Subtle grazing silky sheen
        float fresnelRim = safePow(1.0 - NoV, 3.8);
        col += envBroad * ivoryAlbedo * fresnelRim * 0.14 * ao;

        // Soft warm bounce from plate/bench underside
        float downMask = clamp(-Ndet.y * 0.5 + 0.5, 0.0, 1.0);
        col += vec3(0.06, 0.062, 0.066) * albedo * downMask * ao;

    } else if (matId == MAT_PLATE) {
        // Matte dark slate / stoneware studio ceramic plate
        float r = length(p.xz);
        float grain = fbm3(p * 16.0);
        float speckle = smoothstep(0.76, 0.94, noise3(p * 65.0));
        // Wheel-thrown subtle concentric micro-grooves
        float rings = sin(r * 135.0 + grain * 2.0) * 0.5 + 0.5;

        vec3 slateBase = (uLightMode == 1) ? vec3(0.105) : vec3(0.088, 0.092, 0.100);
        vec3 slateRim  = (uLightMode == 1) ? vec3(0.135) : vec3(0.118, 0.115, 0.112);
        float rimWear = smoothstep(1.36, 1.50, r);

        vec3 albedo = mix(slateBase, slateRim, rimWear * 0.65);
        albedo *= (0.92 + 0.16 * grain);
        albedo += vec3(0.024, 0.023, 0.021) * speckle;

        // Very subtle tangent bump from stoneware texture (no visible banding)
        vec3 radial = safeNorm(vec3(p.x, 0.0, p.z));
        vec3 Nplate = safeNorm(N + radial * ((rings - 0.5) * 0.005) + vec3(grain - 0.5, 0.0, speckle - 0.5) * 0.010);

        float rough = mix(0.64, 0.52, rimWear) + (grain - 0.5) * 0.07;
        vec3 F0 = vec3(0.038);

        // Smooth contact occlusion under the meringue dome on the plate well
        float domeContact = smoothstep(0.62, 1.12, r);
        float plateAO = ao * mix(0.64, 1.0, domeContact);

        col += evalDirectPBR(Nplate, V, keyDir, albedo, rough, F0, 0.75) * keyCol * shKey;
        col += evalDirectPBR(Nplate, V, fillDir, albedo, rough, F0, 0.65) * fillCol * plateAO;
        col += evalDirectPBR(Nplate, V, rimDir, albedo, rough, F0, 0.80) * rimCol * shRim;

        vec3 R = reflect(-V, Nplate);
        float NoV = max(dot(Nplate, V), 0.0);
        vec3 Fenv = F_Schlick(NoV, F0);
        vec3 envRef = studioEnv(safeNorm(mix(R, Nplate, 0.65)), uLightMode);
        vec3 envDiff = studioEnv(Nplate, uLightMode);

        col += envDiff * albedo * 0.38 * plateAO;
        col += envRef * Fenv * 0.55 * plateAO;

        // Subtle creamy bounce light onto the plate well from the luminous meringue
        float bounceR = exp(-r * r * 1.15) * smoothstep(0.04, 0.075, p.y);
        vec3 merBounce = (uLightMode == 1) ? vec3(0.10) : vec3(0.11, 0.102, 0.092);
        col += merBounce * albedo * bounceR * (0.45 + 0.55 * shKey);

    } else {
        // Studio bench at y = 0 with smooth soft contact shadow & subtle plaster grain
        float r = length(p.xz);
        float grain = fbm3(vec3(p.xz * 2.8, 1.3));
        float fineG = noise3(vec3(p.xz * 26.0, 0.5));

        vec3 benchBase = (uLightMode == 1) ? vec3(0.24) : vec3(0.23, 0.225, 0.220);
        vec3 albedo = benchBase * (0.93 + 0.14 * grain + 0.04 * (fineG - 0.5));
        float rough = 0.78 + 0.08 * (grain - 0.5);
        vec3 F0 = vec3(0.025);

        // Smooth analytical + SDF contact shadow under the plate (zero stepped rings)
        float plateContact = smoothstep(1.18, 1.72, r);
        float benchAO = ao * mix(0.28, 1.0, plateContact);

        col += evalDirectPBR(N, V, keyDir, albedo, rough, F0, 0.40) * keyCol * shKey;
        col += evalDirectPBR(N, V, fillDir, albedo, rough, F0, 0.35) * fillCol * benchAO;
        col += evalDirectPBR(N, V, rimDir, albedo, rough, F0, 0.40) * rimCol * shRim;

        vec3 envDiff = studioEnv(N, uLightMode);
        col += envDiff * albedo * 0.32 * benchAO;

        // Smooth distance fade into studio cyclorama backdrop
        float fog = 1.0 - exp(-0.011 * r * r);
        vec3 bgCol = studioEnv(safeNorm(vec3(-V.x, max(-V.y, 0.02), -V.z)), uLightMode);
        col = mix(col, bgCol, clamp(fog, 0.0, 1.0));
    }

    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera Setup & Main
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);

    // Subtle gentle studio breathing / slow showcase orbit
    float orbit = 0.18 * sin(uTime * 0.25);

    vec3 ro, ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on curling ribbon peaks, pinched ridges & glossy sheen
        float a = 0.35 + 0.14 * sin(uTime * 0.22);
        ro = vec3(1.62 * sin(a), 1.34, 1.62 * cos(a));
        ta = vec3(0.14, 0.90, 0.02);
        focal = 2.35;
    } else {
        // Hero studio 3/4 framing showing full meringue dome, curling peaks & matte slate plate
        float a = 0.42 + orbit;
        ro = vec3(3.65 * sin(a), 1.72, 3.65 * cos(a));
        ta = vec3(0.05, 0.54, 0.0);
        focal = 1.95;
    }

    vec3 ww = safeNorm(ta - ro);
    vec3 uu = safeNorm(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = safeNorm(uv.x * uu + uv.y * vv + focal * ww);

    vec3 col = studioEnv(rd, uLightMode);

    float t = raymarch(ro, rd, 22.0);
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        int matId = mapMat(p);
        col = shade(p, N, -rd, matId);
    }

    // Subtle studio vignette for gallery focus
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.76, 1.0);

    // Pre-ACES soft highlight shoulder to prevent specular clipping (0.0% clipped)
    float exposure = (uLightMode == 3) ? 0.84 : 0.80;
    col *= exposure;
    col = col / (1.0 + col * 0.18);

    // ACES filmic tone mapping with clean gallery dynamic range (lum 15..235)
    col = acesFilm(col);
    col = col * 0.84 + 0.0045;

    // Neutral grayscale enforcement in mode 1
    if (uLightMode == 1) {
        float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(luma);
    }

    // Linear to sRGB gamma
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
