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
const float TAU = 6.28318530718;

const int MAT_BENCH   = 0;
const int MAT_CERAMIC = 1;
const int MAT_CHEESE  = 2;
const int MAT_OIL     = 3;

// -----------------------------------------------------------------------------
// Safe Math & Hash / Noise Utilities
// -----------------------------------------------------------------------------
float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

float safePow(float x, float y) {
    return pow(max(x, 1e-6), y);
}

vec3 safePow3(vec3 v, vec3 p) {
    return pow(max(v, vec3(1e-6)), p);
}

vec3 safeNorm(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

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
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float s = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise(p);
        p = m * p * 2.04 + vec2(13.7, 7.3);
        a *= 0.5;
    }
    return s;
}

float fbm2Fast(vec2 p) {
    float s = 0.0;
    float a = 0.55;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 3; i++) {
        s += a * vnoise(p);
        p = m * p * 2.07 + vec2(5.2, 9.1);
        a *= 0.48;
    }
    return s;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Bubbling Cheese Blister Field
// Returns vec4(cheeseHeight, domeMask, oilLevel, peakMask)
// -----------------------------------------------------------------------------
vec4 evalCheeseField(vec2 xz) {
    float r = length(xz);
    float broil = clamp(uOpen, 0.0, 1.0);
    float blisterScale = mix(0.84, 1.32, broil);

    // Organic domain warp for stretchy melted mozzarella/gruyere flow
    vec2 warp = vec2(
        fbm2Fast(xz * 1.45 + vec2(1.7, 3.1)) - 0.5,
        fbm2Fast(xz * 1.45 + vec2(8.3, 2.4)) - 0.5
    ) * 0.17;
    vec2 p = xz + warp;

    // Layer 1: Primary broiled cheese blisters (smooth inflated domes)
    float dome1 = 0.0;
    float peak1 = 0.0;
    {
        vec2 g = p * 2.20;
        vec2 gi = floor(g);
        vec2 gf = fract(g);
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec2 nb = vec2(float(i), float(j));
                vec2 cell = gi + nb;
                vec2 rnd = hash22(cell);
                vec2 pt = nb + 0.18 + 0.64 * rnd;
                vec2 d = gf - pt;
                float dist2 = dot(d, d);

                float rad = mix(0.30, 0.54, rnd.x);
                float hCell = mix(0.55, 1.05, rnd.y);
                float phase = rnd.x * TAU + rnd.y * 4.7;
                float pulse = 1.0 + 0.11 * sin(uTime * 1.45 + phase)
                                  + 0.04 * sin(uTime * 2.90 - phase * 1.3);

                float t = clamp(1.0 - dist2 / (rad * rad), 0.0, 1.0);
                // Smooth C2 quintic-like dome profile (no sharp base crease)
                float dome = t * t * t * (2.5 - 1.5 * t) * hCell * pulse;
                dome1 = smax(dome1, dome, 0.08);
                peak1 = max(peak1, t * t * t * hCell * pulse);
            }
        }
    }

    // Layer 2: Secondary medium blisters nestled around primary domes
    float dome2 = 0.0;
    {
        vec2 g = p * 4.15 + vec2(4.2, 1.9);
        vec2 gi = floor(g);
        vec2 gf = fract(g);
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec2 nb = vec2(float(i), float(j));
                vec2 cell = gi + nb;
                vec2 rnd = hash22(cell + vec2(17.3, 9.1));
                vec2 pt = nb + 0.22 + 0.56 * rnd;
                vec2 d = gf - pt;
                float dist2 = dot(d, d);
                float rad = mix(0.26, 0.46, rnd.y);
                float phase = rnd.y * TAU + rnd.x * 5.3;
                float pulse = 1.0 + 0.13 * sin(uTime * 1.95 + phase);
                float t = clamp(1.0 - dist2 / (rad * rad), 0.0, 1.0);
                float dome = t * t * t * (2.2 - 1.2 * t) * mix(0.45, 0.95, rnd.x) * pulse;
                dome2 = smax(dome2, dome, 0.06);
            }
        }
    }

    // Stretchy melted curd ridges & gentle dish-wide undulation
    float curdFold = fbm2Fast(p * 3.3 + vec2(0.0, 2.5));
    float slowWave = fbm2Fast(xz * 1.20 - vec2(1.2, 0.8));

    // Rim cling: melted cheese pulls slightly upward and crisps near the inner ceramic wall
    float rimMask = smoothstep(0.84, 1.13, r);
    float rimCling = 0.036 * rimMask * (0.75 + 0.5 * curdFold);

    // Center gentle crown
    float centerCrown = 0.020 * smoothstep(1.12, 0.0, r);

    // Combine domes smoothly
    float combinedDomes = (dome1 * 0.105 + dome2 * 0.038) * blisterScale;
    float wallTaper = smoothstep(1.16, 0.96, r);
    combinedDomes *= mix(0.42, 1.0, wallTaper);

    // Base cheese height
    float baseH = 0.432 + centerCrown + (slowWave - 0.5) * 0.032 + (curdFold - 0.5) * 0.022 + rimCling;
    float cheeseH = baseH + combinedDomes;

    // Subtle collapsed-bubble micro-dimples on a few tall dome crests
    float dimpleNoise = vnoise(p * 11.0);
    float crestMask = smoothstep(0.70, 0.96, peak1);
    cheeseH -= crestMask * smoothstep(0.64, 0.86, dimpleNoise) * 0.008 * blisterScale;

    // Pooled golden butterfat level in the valleys
    float oilLevel = 0.460 + 0.009 * smoothstep(1.08, 0.0, r)
                   + 0.004 * (slowWave - 0.5)
                   + 0.0010 * sin(uTime * 1.1 + xz.x * 5.0 + xz.y * 4.0);

    // Blister exposure metric (0 in valleys, 1+ on tall broiled blister crowns)
    float domeMask = clamp((dome1 * 0.88 + dome2 * 0.40) * mix(0.92, 1.32, broil) + rimMask * 0.42, 0.0, 1.45);

    return vec4(cheeseH, domeMask, oilLevel, peak1);
}

// -----------------------------------------------------------------------------
// Ceramic Gratin Dish SDF (Distance Only)
// -----------------------------------------------------------------------------
float sdCeramicDish(vec3 p) {
    float r = length(p.xz);
    float ang = (r > 1e-4) ? atan(p.z, p.x) : 0.0;

    // Tapered outer bowl profile: foot at y=0, flares from r=1.06 to r=1.30 at y=0.53
    float tY = clamp((p.y - 0.04) / 0.49, 0.0, 1.0);
    float outerR = mix(1.06, 1.30, smoothstep(0.0, 1.0, tY));

    // Classic French fluted ceramic exterior ribs on the curved side wall
    float fluteMask = smoothstep(0.08, 0.19, p.y) * smoothstep(0.49, 0.39, p.y);
    float flute = 0.011 * cos(ang * 32.0) * fluteMask;

    // Outer solid dish body
    vec2 qOut = vec2(r - (outerR + flute), abs(p.y - 0.275) - 0.245);
    float dOuter = length(max(qOut, 0.0)) + min(max(qOut.x, qOut.y), 0.0) - 0.030;

    // Unglazed stoneware foot ring resting cleanly at y = 0.0
    vec2 qFoot = vec2(r - 0.99, p.y - 0.025);
    float dFoot = length(max(abs(qFoot) - vec2(0.05, 0.025), 0.0)) - 0.008;
    dOuter = smin(dOuter, dFoot, 0.02);

    // Rolled glazed ceramic lip rim at top (y = 0.535, r = 1.295)
    vec2 qRim = vec2(r - 1.295, p.y - 0.535);
    float dRim = length(qRim) - 0.056;
    dOuter = smin(dOuter, dRim, 0.035);

    // Sculpted side ear handles at x = +-1.39, y = 0.46, z = 0
    vec3 ph = vec3(abs(p.x) - 1.39, p.y - 0.455, p.z);
    ph.y -= max(ph.x, 0.0) * 0.16;
    vec3 eh = abs(ph) - vec3(0.11, 0.022, 0.24);
    float dHandle = length(max(eh, 0.0)) + min(max(eh.x, max(eh.y, eh.z)), 0.0) - 0.026;
    dOuter = smin(dOuter, dHandle, 0.045);

    // Inner cavity strictly inside the fluted outer wall (generous wall thickness >= 0.095)
    float innerR = mix(0.94, 1.185, smoothstep(0.0, 1.0, clamp((p.y - 0.09) / 0.46, 0.0, 1.0)));
    vec2 qInCorner = max(vec2(r - (innerR - 0.07), -(p.y - 0.17)), 0.0);
    float dInner = length(qInCorner) + min(max(r - (innerR - 0.07), -(p.y - 0.17)), 0.0) - 0.07;

    float dDish = smax(dOuter, -dInner, 0.022);
    return dDish * 0.85;
}

// -----------------------------------------------------------------------------
// Melted Cheese & Pooled Butterfat SDF (Distance Only, Strictly Inside Dish)
// -----------------------------------------------------------------------------
float sdCheeseAndOil(vec3 p) {
    float r = length(p.xz);
    // Fast bounding shell rejection when far from the dish interior
    if (r > 1.30 || p.y > 0.88 || p.y < 0.20) {
        vec2 qb = vec2(max(r - 1.16, 0.0), max(abs(p.y - 0.48) - 0.18, 0.0));
        return length(qb) + 0.02;
    }

    vec4 cf = evalCheeseField(p.xz);
    float cheeseH = cf.x;
    float oilLevel = cf.z;

    // Smooth capillary meniscus between cheese slope and liquid butterfat pool
    float meniscus = smax(cheeseH, oilLevel, 0.014);

    // Tight Lipschitz step scale (0.42) prevents stepping rings on steep blister flanks
    float dHeight = (p.y - meniscus) * 0.42;

    // Strictly confined inside the ceramic dish inner wall (never bleeds through flutes)
    float innerClipR = mix(0.92, 1.155, clamp((p.y - 0.10) / 0.44, 0.0, 1.0));
    float dClip = r - innerClipR;
    float dBottom = 0.22 - p.y;

    return smax(max(dHeight, dBottom), dClip, 0.015);
}

// -----------------------------------------------------------------------------
// Master Scene SDF (Fast, Distance Only)
// -----------------------------------------------------------------------------
float map(vec3 p) {
    float dBench = p.y;
    float dDish = sdCeramicDish(p);
    float dFood = sdCheeseAndOil(p);
    return min(dBench, min(dDish, dFood));
}

// -----------------------------------------------------------------------------
// Material Classification at Hit Point
// -----------------------------------------------------------------------------
int evalMaterial(vec3 p, out vec4 cheeseData) {
    cheeseData = vec4(0.0);
    float dBench = p.y;
    float dDish = sdCeramicDish(p);
    float dFood = sdCheeseAndOil(p);

    if (dBench <= dDish && dBench <= dFood) {
        return MAT_BENCH;
    }
    if (dDish <= dFood) {
        return MAT_CERAMIC;
    }

    cheeseData = evalCheeseField(p.xz);
    float cheeseH = cheeseData.x;
    float oilLevel = cheeseData.z;
    float r = length(p.xz);

    // In the valleys where oilLevel > cheeseH, it is pooled glossy butterfat
    if (r < 1.14 && (oilLevel - cheeseH) > 0.0022 && abs(p.y - oilLevel) < 0.020) {
        return MAT_OIL;
    }
    return MAT_CHEESE;
}

// -----------------------------------------------------------------------------
// Normal Calculation (Tetrahedral Unit-Sign Weights)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0010;
    const vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Raymarching, Soft Shadows & Smooth AO
// -----------------------------------------------------------------------------
float raymarch(vec3 ro, vec3 rd, float maxDist) {
    float t = 0.0;
    for (int i = 0; i < 160; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045 * (1.0 + 0.25 * t)) {
            return t;
        }
        t += d;
        if (t > maxDist) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k, bool dishOnly) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 40; i++) {
        vec3 sp = ro + rd * t;
        float h = dishOnly ? sdCeramicDish(sp) : map(sp);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / max(t, 1e-4));
        t += clamp(h, 0.014, 0.22);
        if (t > tMax || res < 0.005) break;
    }
    return smoothstep(0.0, 1.0, clamp(res, 0.0, 1.0));
}

float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.016 + 0.042 * float(i);
        float d = map(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.3 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// Soft Rectangular Studio Softbox Helper (avoids flat circular white dots)
// -----------------------------------------------------------------------------
float softboxPanel(vec3 d, vec3 centerDir, vec2 halfSize, float softness) {
    vec3 w = safeNorm(centerDir);
    vec3 upRef = abs(w.y) > 0.92 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
    vec3 u = safeNorm(cross(upRef, w));
    vec3 v = cross(w, u);
    float fwd = dot(d, w);
    if (fwd <= 0.05) return 0.0;
    vec2 proj = vec2(dot(d, u), dot(d, v)) / fwd;
    vec2 q = abs(proj) - halfSize;
    float dist = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    return smoothstep(softness, -softness * 0.5, dist) * smoothstep(0.05, 0.35, fwd);
}

// -----------------------------------------------------------------------------
// Studio Sky & Softbox Environment (with Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd) {
    vec3 d = safeNorm(rd);
    float y = d.y;

    vec3 skyLow, skyMid, skyTop;
    if (uLightMode == 1) {
        skyLow = vec3(0.11, 0.11, 0.11);
        skyMid = vec3(0.19, 0.19, 0.19);
        skyTop = vec3(0.25, 0.25, 0.25);
    } else if (uLightMode == 2) {
        skyLow = vec3(0.055, 0.053, 0.052);
        skyMid = vec3(0.095, 0.092, 0.088);
        skyTop = vec3(0.135, 0.135, 0.142);
    } else if (uLightMode == 3) {
        skyLow = vec3(0.065, 0.062, 0.058);
        skyMid = vec3(0.115, 0.112, 0.108);
        skyTop = vec3(0.165, 0.168, 0.175);
    } else {
        skyLow = vec3(0.095, 0.090, 0.085);
        skyMid = vec3(0.165, 0.160, 0.155);
        skyTop = vec3(0.225, 0.230, 0.238);
    }

    vec3 col = mix(skyLow, skyMid, smoothstep(-0.15, 0.28, y));
    col = mix(col, skyTop, smoothstep(0.25, 0.85, y));

    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;

    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-0.55, 0.72, 0.42));
        fillDir = safeNorm(vec3(0.70, 0.45, 0.55));
        rimDir  = safeNorm(vec3(0.25, 0.52, -0.82));
        keyCol  = vec3(1.55);
        fillCol = vec3(0.72);
        rimCol  = vec3(0.95);
    } else if (uLightMode == 2) {
        keyDir  = safeNorm(vec3(-0.92, 0.24, 0.30));
        fillDir = safeNorm(vec3(0.80, 0.32, 0.50));
        rimDir  = safeNorm(vec3(0.55, 0.35, -0.76));
        keyCol  = vec3(1.95, 1.72, 1.45);
        fillCol = vec3(0.32, 0.35, 0.40);
        rimCol  = vec3(1.05, 0.90, 0.72);
    } else if (uLightMode == 3) {
        keyDir  = safeNorm(vec3(-0.35, 0.46, -0.82));
        fillDir = safeNorm(vec3(0.45, 0.55, 0.70));
        rimDir  = safeNorm(vec3(0.25, 0.38, -0.89));
        keyCol  = vec3(2.10, 1.80, 1.48);
        fillCol = vec3(0.38, 0.41, 0.46);
        rimCol  = vec3(1.65, 1.38, 1.08);
    } else {
        keyDir  = safeNorm(vec3(-0.58, 0.70, 0.42));
        fillDir = safeNorm(vec3(0.75, 0.46, 0.47));
        rimDir  = safeNorm(vec3(0.32, 0.48, -0.82));
        keyCol  = vec3(1.75, 1.62, 1.44);
        fillCol = vec3(0.62, 0.67, 0.75);
        rimCol  = vec3(1.30, 1.14, 0.92);
    }

    // Broad rectangular feathered studio softboxes
    float sbKey  = softboxPanel(d, keyDir,  vec2(0.46, 0.30), 0.32);
    float sbFill = softboxPanel(d, fillDir, vec2(0.52, 0.36), 0.38);
    float sbRim  = softboxPanel(d, rimDir,  vec2(0.58, 0.24), 0.28);

    col += keyCol * sbKey + fillCol * sbFill + rimCol * sbRim;

    // Overhead diffused studio scrim
    float scrim = smoothstep(0.62, 0.95, y);
    col += vec3(0.20, 0.195, 0.19) * scrim;

    // Negative-fill flags on left & right flanks for crisp culinary specular modeling
    float negFlag1 = smoothstep(0.70, 0.90, dot(d, safeNorm(vec3(-0.92, 0.12, -0.36))));
    float negFlag2 = smoothstep(0.74, 0.92, dot(d, safeNorm(vec3(0.88, 0.08, -0.45))));
    col *= (1.0 - 0.62 * negFlag1) * (1.0 - 0.55 * negFlag2);

    // Subtle ground bounce below horizon
    float groundMask = smoothstep(0.05, -0.25, y);
    col = mix(col, vec3(0.07, 0.068, 0.065), groundMask);

    return max(col, vec3(0.015));
}

// -----------------------------------------------------------------------------
// PBR GGX Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-6);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) / 8.0;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * safePow(1.0 - clamp(cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 Lcol, float shadow,
    vec3 albedo, float roughness, vec3 F0, float clearcoat, float ccRough,
    vec3 sssTint, float sssStrength
) {
    vec3 H = safeNorm(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.003);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    vec3 outCol = (diff + spec) * Lcol * NoL * shadow;

    // Clearcoat layer (ceramic glaze & glossy butterfat sheen)
    if (clearcoat > 0.01) {
        float acc = max(ccRough * ccRough, 0.004);
        float Dcc = D_GGX(NoH, acc);
        float Gcc = G_Smith(NoV, NoL, ccRough);
        float Fcc = 0.04 + 0.96 * safePow(1.0 - VoH, 5.0);
        float specCC = (Dcc * Gcc * Fcc) / max(4.0 * NoV * NoL, 0.001);
        outCol += vec3(specCC * clearcoat) * Lcol * NoL * shadow;
    }

    // Warm creamy subsurface scattering (wrap + forward transmission)
    if (sssStrength > 0.001) {
        float wrap = clamp((dot(N, L) + 0.50) / 1.50, 0.0, 1.0);
        float backScatter = safePow(clamp(dot(V, -L + N * 0.45), 0.0, 1.0), 2.6);
        float sssShadow = mix(0.30, 1.0, shadow);
        outCol += sssTint * Lcol * (wrap * 0.36 + backScatter * 0.58) * sssStrength * sssShadow;
    }

    return outCol;
}

// -----------------------------------------------------------------------------
// Studio Bench Smooth Contact Shadow (Zero Stepped Rings)
// -----------------------------------------------------------------------------
float benchContactShadow(vec3 p) {
    float r = length(p.xz);
    float footOcc = smoothstep(0.95, 1.52, r);
    vec2 eh = vec2(abs(p.x) - 1.35, p.z);
    float handleDist = length(max(abs(eh) - vec2(0.14, 0.24), 0.0));
    float handleOcc = smoothstep(0.0, 0.44, handleDist);
    return mix(0.18, 1.0, footOcc) * mix(0.60, 1.0, handleOcc);
}

// -----------------------------------------------------------------------------
// Shading
// -----------------------------------------------------------------------------
vec3 shade(vec3 p, vec3 N, vec3 V, int matID, vec4 cheeseData) {
    vec3 albedo = vec3(0.5);
    float roughness = 0.5;
    vec3 F0 = vec3(0.04);
    float clearcoat = 0.0;
    float ccRough = 0.12;
    vec3 sssTint = vec3(0.0);
    float sssStrength = 0.0;
    vec3 Nmod = N;

    float broil = clamp(uOpen, 0.0, 1.0);

    if (matID == MAT_BENCH) {
        // Honed warm charcoal-slate culinary studio bench
        float n1 = fbm2(p.xz * 1.6);
        float n2 = fbm2(p.xz * 7.5 + vec2(3.1, 6.4));
        float vein = smoothstep(0.46, 0.56, fbm2(p.xz * 0.85 + vec2(n1 * 1.4)));
        vec3 stoneDark = vec3(0.095, 0.092, 0.088);
        vec3 stoneMid  = vec3(0.145, 0.138, 0.132);
        albedo = mix(stoneDark, stoneMid, n1 * 0.75 + n2 * 0.25);
        albedo = mix(albedo, vec3(0.185, 0.178, 0.170), vein * 0.22);
        roughness = mix(0.44, 0.60, n2);
        F0 = vec3(0.036);

        float eps = 0.01;
        float bx = fbm2((p.xz + vec2(eps, 0.0)) * 7.5) - n2;
        float bz = fbm2((p.xz + vec2(0.0, eps)) * 7.5) - n2;
        Nmod = safeNorm(N + vec3(-bx, 0.0, -bz) * 0.22);
    } else if (matID == MAT_CERAMIC) {
        // Classic French warm cream-ivory glazed ceramic gratin dish
        float r = length(p.xz);
        float speck = vnoise(p.xz * 26.0 + p.y * 18.0);
        float glazeRipple = fbm2Fast(vec2(atan(p.z, p.x + 1e-5) * 4.0, p.y * 10.0));

        float footMask = 1.0 - smoothstep(0.035, 0.075, p.y);
        vec3 glazeCol = mix(vec3(0.72, 0.69, 0.64), vec3(0.78, 0.75, 0.70), glazeRipple);
        // Subtle toasted kiln rim & baked cheese-oil patina near inner rim
        float rimPatina = smoothstep(0.47, 0.56, p.y) * smoothstep(1.30, 1.18, r);
        float bakeSpot = smoothstep(0.55, 0.82, fbm2Fast(p.xz * 5.2 + vec2(2.0, 1.3)));
        glazeCol = mix(glazeCol, vec3(0.48, 0.26, 0.10), rimPatina * bakeSpot * mix(0.26, 0.52, broil));
        glazeCol *= mix(1.0, 0.80, smoothstep(0.86, 0.95, speck) * 0.45);

        vec3 footCol = vec3(0.46, 0.40, 0.33);
        albedo = mix(glazeCol, footCol, footMask);
        roughness = mix(0.18, 0.72, footMask);
        F0 = vec3(0.044);
        clearcoat = mix(0.72, 0.0, footMask);
        ccRough = 0.095;
    } else if (matID == MAT_OIL) {
        // Pooled glossy golden-amber clarified butterfat in the valleys
        float oilDepth = max(cheeseData.z - cheeseData.x, 0.0);
        float depthT = clamp(oilDepth * 24.0, 0.0, 1.0);
        vec3 shallowGold = vec3(0.58, 0.34, 0.065);
        vec3 deepAmber   = vec3(0.32, 0.135, 0.018);
        albedo = mix(shallowGold, deepAmber, depthT);

        // Organic convective micro-ripple breaks up specular reflections naturally
        float shimmer = fbm2(p.xz * 10.5 + vec2(uTime * 0.07, -uTime * 0.05));
        roughness = 0.075 + 0.025 * shimmer;
        F0 = vec3(0.038);
        clearcoat = 0.82;
        ccRough = 0.068 + 0.018 * shimmer;

        sssTint = vec3(0.85, 0.48, 0.09);
        sssStrength = 0.24;

        float eps = 0.008;
        float rx = fbm2((p.xz + vec2(eps, 0.0)) * 10.5 + vec2(uTime * 0.07, -uTime * 0.05)) - shimmer;
        float rz = fbm2((p.xz + vec2(0.0, eps)) * 10.5 + vec2(uTime * 0.07, -uTime * 0.05)) - shimmer;
        Nmod = safeNorm(N + vec3(-rx, 0.0, -rz) * 0.16);
    } else {
        // MAT_CHEESE: Rich melted mozzarella/gruyere with golden-amber & charred-mahogany domes
        float domeMask = cheeseData.y;
        float peakMask = cheeseData.w;
        float r = length(p.xz);

        float mottle = fbm2(p.xz * 4.8 + vec2(1.3, 5.7));
        float fineCrinkle = fbm2(p.xz * 18.0 + vec2(7.1, 2.9));
        float stretchGrain = fbm2Fast(p.xz * 9.5 + vec2(mottle * 1.6));

        // Stronger Maillard browning already visible at uOpen=0, deepening to dark char at uOpen=1
        float upExposure = clamp(N.y * 0.72 + 0.28, 0.0, 1.0);
        float maillard = domeMask * upExposure * mix(0.75, 1.28, mottle)
                       + peakMask * mix(0.32, 0.68, broil)
                       + smoothstep(1.00, 1.15, r) * mix(0.32, 0.58, broil);
        maillard = clamp(maillard, 0.0, 1.45);

        vec3 colCreamy   = vec3(0.76, 0.56, 0.23); // Rich warm golden-cream mozzarella/gruyere
        vec3 colGolden   = vec3(0.62, 0.32, 0.075);// Toasted honey-amber
        vec3 colAmber    = vec3(0.36, 0.115, 0.022);// Deep caramelized amber
        vec3 colMahogany = vec3(0.135, 0.036, 0.011);// Blistered mahogany
        vec3 colChar     = vec3(0.038, 0.014, 0.008);// Charred espresso peak (never pure black)

        vec3 c = mix(colCreamy, colGolden, smoothstep(0.12, 0.42, maillard));
        c = mix(c, colAmber, smoothstep(0.38, 0.66, maillard));
        c = mix(c, colMahogany, smoothstep(0.62, 0.88, maillard));
        float charAmount = smoothstep(mix(0.92, 0.74, broil), mix(1.18, 0.98, broil), maillard + (fineCrinkle - 0.5) * 0.18);
        c = mix(c, colChar, charAmount);

        c = mix(c, colCreamy * 1.06, (1.0 - smoothstep(0.18, 0.50, maillard)) * smoothstep(0.52, 0.78, stretchGrain) * 0.22);

        albedo = c;

        // Roughness: slick oily melted mozzarella in valleys, papery-crisp matte-satin on charred blisters
        float dryCrust = smoothstep(0.48, 0.98, maillard);
        roughness = mix(0.20, 0.54, dryCrust) + (fineCrinkle - 0.5) * 0.09;
        roughness = clamp(roughness, 0.14, 0.68);
        F0 = vec3(0.038);

        // Soft oily clearcoat sheen (broken up by fine micro-normal)
        clearcoat = (1.0 - dryCrust * 0.80) * 0.48;
        ccRough = mix(0.15, 0.30, dryCrust);

        // Warm creamy subsurface scattering
        sssTint = mix(vec3(0.90, 0.56, 0.18), vec3(0.65, 0.20, 0.035), smoothstep(0.26, 0.78, maillard));
        sssStrength = mix(0.32, 0.04, dryCrust);

        // Micro-normal perturbation: stretched curd texture + blistered papery crinkles
        float eps = 0.0045;
        float h0 = fineCrinkle;
        float hx = fbm2((p.xz + vec2(eps, 0.0)) * 18.0 + vec2(7.1, 2.9));
        float hz = fbm2((p.xz + vec2(0.0, eps)) * 18.0 + vec2(7.1, 2.9));
        float bumpAmt = mix(0.16, 0.38, dryCrust);
        Nmod = safeNorm(N + vec3(-(hx - h0), 0.0, -(hz - h0)) * bumpAmt * 6.5);
    }

    // Neutral Grayscale mode (uLightMode == 1): desaturate material albedo & SSS tint
    if (uLightMode == 1) {
        const vec3 lumaW = vec3(0.299, 0.587, 0.114);
        albedo = vec3(dot(albedo, lumaW));
        sssTint = vec3(dot(sssTint, lumaW));
    }

    // Studio Light Rig matching evalStudioEnv()
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;
    float keyShadowK = 8.5;

    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-0.55, 0.72, 0.42));
        fillDir = safeNorm(vec3(0.70, 0.45, 0.55));
        rimDir  = safeNorm(vec3(0.25, 0.52, -0.82));
        keyCol  = vec3(1.65);
        fillCol = vec3(0.62);
        rimCol  = vec3(0.90);
    } else if (uLightMode == 2) {
        keyDir  = safeNorm(vec3(-0.92, 0.24, 0.30));
        fillDir = safeNorm(vec3(0.80, 0.32, 0.50));
        rimDir  = safeNorm(vec3(0.55, 0.35, -0.76));
        keyCol  = vec3(2.20, 1.90, 1.55);
        fillCol = vec3(0.32, 0.36, 0.42);
        rimCol  = vec3(1.08, 0.92, 0.72);
        keyShadowK = 7.0;
    } else if (uLightMode == 3) {
        keyDir  = safeNorm(vec3(-0.35, 0.46, -0.82));
        fillDir = safeNorm(vec3(0.45, 0.55, 0.70));
        rimDir  = safeNorm(vec3(0.25, 0.38, -0.89));
        keyCol  = vec3(2.35, 1.98, 1.58);
        fillCol = vec3(0.40, 0.43, 0.50);
        rimCol  = vec3(1.70, 1.40, 1.05);
        keyShadowK = 8.0;
    } else {
        keyDir  = safeNorm(vec3(-0.58, 0.70, 0.42));
        fillDir = safeNorm(vec3(0.75, 0.46, 0.47));
        rimDir  = safeNorm(vec3(0.32, 0.48, -0.82));
        keyCol  = vec3(1.85, 1.68, 1.46);
        fillCol = vec3(0.55, 0.60, 0.68);
        rimCol  = vec3(1.30, 1.12, 0.88);
    }

    // Shadows & AO
    float ao = calcAO(p, N);
    if (matID == MAT_BENCH) {
        ao *= benchContactShadow(p);
    }

    bool dishOnlyShadow = (matID == MAT_CHEESE || matID == MAT_OIL);
    float shKey = calcSoftShadow(p + N * 0.016, keyDir, 0.028, 5.0, keyShadowK, dishOnlyShadow);
    float shRim = calcSoftShadow(p + N * 0.016, rimDir, 0.028, 4.5, 6.0, dishOnlyShadow);
    if (matID == MAT_BENCH) {
        shKey = mix(0.22, 1.0, shKey);
        shRim = mix(0.42, 1.0, shRim);
    }

    // Thickness estimate for cheese SSS
    float sssMod = 1.0;
    if (matID == MAT_CHEESE) {
        float thick1 = clamp(map(p + keyDir * 0.045) * 14.0 + 0.5, 0.15, 1.0);
        float thick2 = clamp(map(p + rimDir * 0.045) * 14.0 + 0.5, 0.15, 1.0);
        sssMod = mix(thick1, thick2, 0.45);
    }

    vec3 col = vec3(0.0);
    col += evalDirectLight(Nmod, V, keyDir, keyCol, shKey, albedo, roughness, F0, clearcoat, ccRough, sssTint, sssStrength * sssMod);
    col += evalDirectLight(Nmod, V, fillDir, fillCol, mix(0.55, 1.0, ao), albedo, roughness, F0, clearcoat, ccRough, sssTint, sssStrength * 0.40);
    col += evalDirectLight(Nmod, V, rimDir, rimCol, shRim, albedo, roughness, F0, clearcoat, ccRough, sssTint, sssStrength * 1.10 * sssMod);

    // Image-Based Studio Reflection & Ambient Diffuse
    vec3 R = reflect(-V, Nmod);
    float NoV = max(dot(Nmod, V), 0.001);
    vec3 Fenv = F_Schlick(NoV, F0);

    vec3 envDiff = evalStudioEnv(Nmod) * 0.48 + evalStudioEnv(vec3(0.0, 1.0, 0.0)) * 0.18;
    col += (1.0 - Fenv) * albedo * envDiff * ao * 0.58;

    vec3 envSpecSharp = evalStudioEnv(R);
    vec3 envSpecSoft  = evalStudioEnv(safeNorm(mix(R, Nmod, roughness * 0.88)));
    vec3 envSpec = mix(envSpecSharp, envSpecSoft, clamp(roughness * 1.15, 0.0, 1.0));
    float specOcc = mix(ao, 1.0, 0.32);
    col += Fenv * envSpec * (1.0 - roughness * 0.68) * specOcc * 0.72;

    if (clearcoat > 0.01) {
        float Fcc = 0.04 + 0.96 * safePow(1.0 - NoV, 5.0);
        vec3 envCC = mix(evalStudioEnv(R), envSpecSoft, clamp(ccRough * 1.8, 0.0, 1.0));
        col += vec3(Fcc * clearcoat) * envCC * specOcc * 0.78;
    }

    // Subtle warm bounce from the golden cheese onto the inner ceramic wall
    if (matID == MAT_CERAMIC && uLightMode != 1) {
        float r = length(p.xz);
        float innerBounce = smoothstep(1.26, 1.14, r) * smoothstep(0.38, 0.56, p.y);
        col += vec3(0.18, 0.095, 0.02) * innerBounce * 0.28 * ao;
    }

    return col;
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
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);

    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on charred cheese blisters & pooled butterfat valleys
        ro = vec3(0.18, 1.16, 1.26);
        ta = vec3(-0.04, 0.46, 0.06);
        fov = 1.95;
    } else {
        // Hero studio 3/4 framing of full ceramic gratin dish grounded on studio bench
        ro = vec3(0.28, 2.15, 3.28);
        ta = vec3(0.0, 0.34, 0.02);
        fov = 1.58;
    }

    vec3 cw = safeNorm(ta - ro);
    vec3 cu = safeNorm(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = safeNorm(uv.x * cu + uv.y * cv + fov * cw);

    // Studio cyclorama background
    vec3 col = evalStudioEnv(rd) * 0.46;

    float maxDist = 18.0;
    float t = raymarch(ro, rd, maxDist);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;
        vec4 cheeseData;
        int matID = evalMaterial(p, cheeseData);
        col = shade(p, N, V, matID, cheeseData);

        // Smooth studio horizon mist on distant bench
        if (matID == MAT_BENCH) {
            float fog = 1.0 - exp(-0.016 * t * t);
            vec3 bgCol = evalStudioEnv(vec3(rd.x, max(rd.y, 0.02), rd.z)) * 0.46;
            col = mix(col, bgCol, clamp(fog, 0.0, 0.92));
        }
    }

    // Calibrated studio exposure & ACES filmic tone mapping
    float exposure = (uLightMode == 2) ? 0.72 : ((uLightMode == 3) ? 0.68 : 0.66);
    if (uCamMode == 1) exposure *= 0.92;
    col *= exposure;
    col = acesToneMap(col);

    // Guarantee pure neutral grayscale output in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.80, 1.0);

    // sRGB encode
    col = safePow3(col, vec3(1.0 / 2.2));

    // Gentle safety clamp keeping hero lum cleanly in ~15-233 (0% black/clipped)
    col = clamp(col, vec3(0.045), vec3(0.915));

    fragColor = vec4(col, 1.0);
}
