#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-03-english-oak
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 03 · english_oak — Quercus robur lobed blade with strong midrib & laterals
// =============================================================================
// Botanical structure:
//   - Obovate overall outline (narrow auriculate base, widest at ~65% length,
//     broad rounded apex) with 5 asymmetric pairs of rounded lobes & sinuses.
//   - Strong, slightly sinuous midrib tapering smoothly from a short sturdy
//     petiole to the apex, prominently raised on the underside.
//   - Craspedodromous lateral veins branching obliquely from the midrib and
//     curving directly into the center of each corresponding lobe, plus subtle
//     tertiary vein network at macro scale.
//   - Leathery undulating blade with matte-satin deep oak green top and paler
//     glaucous-matte underside.
//
// Documented entry points:
//   void  evalOakBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm)
//   vec2  leafSDF(vec3 p, out vec4 attr)
//   vec3  leafNormal(vec3 p, float eps)
//   vec3  shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale)
//   void  main()
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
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

float sdSegment(vec2 p, vec2 a, vec2 b, out float tSeg) {
    vec2 pa = p - a, ba = b - a;
    tSeg = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * tSeg);
}

vec2 boxIntersect(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 inv = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-7))) * 1e-7);
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    return vec2(max(max(tsm.x, tsm.y), tsm.z), min(min(tbg.x, tbg.y), tbg.z));
}

// Oak blade runs along z in [-0.75, 0.85] (length 1.60)
void evalOakBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm) {
    // Gentle organic midrib curve
    float u = clamp((p.y + 0.72) / 1.56, 0.0, 1.0);
    uNorm = u;
    float midX = 0.032 * sin(u * PI * 1.15 - 0.25);
    float x = p.x - midX;
    float side = x >= 0.0 ? 1.0 : -1.0;

    // Obovate core envelope (narrower at base, widest at u ~ 0.65)
    float envW = 0.34 * sin(pow(u, 0.78) * PI) * mix(0.65, 1.18, smoothstep(0.1, 0.7, u));
    // Auriculate little ear-lobes at the very base
    float auricle = 0.055 * exp(-pow(abs(u - 0.06) / 0.055, 2.0));

    // 5 asymmetric lobe pairs + terminal rounded apex lobe
    // Lobe positions along u (staggered between left and right sides)
    const float LU_R[5] = float[5](0.22, 0.40, 0.58, 0.75, 0.89);
    const float LW_R[5] = float[5](0.12, 0.20, 0.24, 0.22, 0.14);
    const float LS_R[5] = float[5](0.065, 0.078, 0.082, 0.074, 0.058);

    const float LU_L[5] = float[5](0.19, 0.36, 0.54, 0.72, 0.87);
    const float LW_L[5] = float[5](0.11, 0.18, 0.25, 0.20, 0.13);
    const float LS_L[5] = float[5](0.062, 0.075, 0.084, 0.072, 0.056);

    float lobeBump = 0.0;
    veinMask = 0.0;
    vHeight = 0.0;

    // Strong midrib
    float midW = mix(0.022, 0.0045, pow(u, 0.85));
    float midM = exp(-(x * x) / (midW * midW)) * smoothstep(-0.04, 0.02, u) * smoothstep(-1.01, -0.94, -(u));
    veinMask = max(veinMask, midM);
    vHeight = max(vHeight, midM * mix(0.015, 0.0025, u));

    // Evaluate lobes and matching craspedodromous lateral veins
    for (int i = 0; i < 5; i++) {
        // Right side
        float dr = (u - LU_R[i]) / LS_R[i];
        float gr = exp(-dr * dr * 0.95);
        // Left side
        float dl = (u - LU_L[i]) / LS_L[i];
        float gl = exp(-dl * dl * 0.95);

        if (side > 0.0) lobeBump += LW_R[i] * gr;
        else            lobeBump += LW_L[i] * gl;

        // Branching lateral vein to right lobe
        {
            float z0 = -0.72 + (LU_R[i] - 0.11) * 1.56;
            float z1 = -0.72 + LU_R[i] * 1.56;
            float x1 = (envW * 0.48 + LW_R[i] * 0.92);
            vec2 a = vec2(0.0, z0);
            vec2 b = vec2(x1, z1);
            float ts;
            // Subtle upward arch along lateral vein
            vec2 pq = vec2(x, p.y);
            float dSeg = sdSegment(pq, a, b, ts);
            dSeg = abs(dSeg - 0.014 * sin(ts * PI));
            float vw = mix(0.010, 0.0025, ts) * mix(1.0, 0.7, float(i) / 4.5);
            float vm = exp(-(dSeg * dSeg) / (vw * vw)) * smoothstep(-1.02, -0.9, -(ts));
            veinMask = max(veinMask, vm * 0.88);
            vHeight = max(vHeight, vm * mix(0.0075, 0.0018, ts));
        }
        // Branching lateral vein to left lobe
        {
            float z0 = -0.72 + (LU_L[i] - 0.11) * 1.56;
            float z1 = -0.72 + LU_L[i] * 1.56;
            float x1 = -(envW * 0.48 + LW_L[i] * 0.92);
            vec2 a = vec2(0.0, z0);
            vec2 b = vec2(x1, z1);
            float ts;
            vec2 pq = vec2(x, p.y);
            float dSeg = sdSegment(pq, a, b, ts);
            dSeg = abs(dSeg - 0.014 * sin(ts * PI));
            float vw = mix(0.010, 0.0025, ts) * mix(1.0, 0.7, float(i) / 4.5);
            float vm = exp(-(dSeg * dSeg) / (vw * vw)) * smoothstep(-1.02, -0.9, -(ts));
            veinMask = max(veinMask, vm * 0.88);
            vHeight = max(vHeight, vm * mix(0.0075, 0.0018, ts));
        }
    }

    // Sinus indentation between lobes: oak leaves have deep rounded bays
    float baseW = envW * 0.46 + auricle + lobeBump;
    // Broad rounded terminal lobe at apex
    float apexBulb = 0.11 * exp(-pow(abs(u - 0.95) / 0.065, 2.0));
    float halfW = baseW + apexBulb;

    float dX = abs(x) - halfW;
    float dZ = max(-0.72 - p.y, p.y - 0.84);
    // Round the apex and base
    dPlan = max(dX, dZ);
    if (dX > 0.0 && dZ > 0.0) dPlan = length(vec2(dX, dZ));
    // Smoothly round the tip
    float dApex = length(vec2(x * 1.15, p.y - 0.74)) - 0.125;
    dPlan = smin(dPlan, dApex, 0.03);
    // Keep conservative 2D SDF under steep lobe slopes
    dPlan *= 0.65;

    // Fine reticulate tertiary venation inside lamina
    float ret1 = abs(sin(x * 38.0 + p.y * 22.0 + vnoise(p * 12.0) * 1.4));
    float ret2 = abs(sin(x * 26.0 - p.y * 34.0 + vnoise(p * 14.0 + 3.1) * 1.4));
    float tert = (smoothstep(-0.16, -0.0, -(ret1)) + smoothstep(-0.16, -0.0, -(ret2))) * 0.25;
    veinMask = max(veinMask, tert * smoothstep(0.02, 0.12, -dPlan));
    vHeight += tert * 0.0008;
}

float petioleSDF(vec3 p) {
    // Short, sturdy English oak petiole at base (z from -0.70 to -0.96)
    float zc = clamp(p.z, -0.96, -0.66);
    float s = clamp((-0.66 - zc) / 0.30, 0.0, 1.0);
    vec3 cl = vec3(-0.015 * s, -0.055 * s * s - 0.012 * s, zc);
    float rad = mix(0.024, 0.020, s) + 0.006 * smoothstep(0.8, 1.0, s);
    return length(p - cl) - rad;
}

vec2 leafSDF(vec3 p, out vec4 attr) {
    float dPlan, veinMask, vHeight, uNorm;
    evalOakBlade(p.xz, dPlan, veinMask, vHeight, uNorm);

    // Leathery oak camber: arched along length, slight trough at midrib, undulating lobes
    float arch = 0.095 * sin(uNorm * PI * 0.92) - 0.05 * uNorm * uNorm;
    float cup  = 0.055 * abs(p.x) * (1.0 - 0.35 * uNorm);
    float wave = 0.028 * sin(p.z * 7.5 + p.x * 2.2) * smoothstep(0.05, 0.28, abs(p.x));
    float ym = arch + cup + wave;

    float halfT = mix(0.0105, 0.0062, uNorm) + vHeight * 0.55;
    float dy = p.y - ym;
    // Midrib and primary veins protrude strongly on the abaxial (lower) side, slightly impressed on top
    float ridge = (dy >= 0.0) ? (vHeight * 0.25) : (vHeight * 1.35);
    float dSlab = abs(dy) - (halfT + ridge);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0024) * 0.78;

    float dPet = petioleSDF(p);
    float d = smin(dBlade, dPet, 0.024);
    float part = (dPet < dBlade) ? 1.0 : 0.0;

    attr = vec4(veinMask, sign(dy + 1e-6), halfT * 2.0, uNorm);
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
    for (int i = 0; i < 18; i++) {
        float h = leafSDF(ro + rd * t, a).x;
        if (h < 0.0006) return 0.0;
        res = min(res, 10.0 * h / t);
        t += clamp(h, 0.008, 0.08);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.11, 0.125, 0.115);
    bgBot = vec3(0.044, 0.050, 0.046);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.65, -0.74));
        keyCol  = vec3(3.5, 3.25, 2.65);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.42, 0.50, 0.55);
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
        keyDir  = normalize(vec3(0.58, 0.76, 0.28));
        keyCol  = vec3(2.55, 2.42, 2.18);
        fillDir = normalize(vec3(-0.70, 0.50, 0.50));
        fillCol = vec3(0.48, 0.55, 0.60);
        backDir = normalize(vec3(-0.25, -0.55, -0.79));
        backCol = vec3(1.45, 1.38, 1.05);
    }
}

vec3 shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale) {
    vec3 p = ro + rd * t;
    float eps = clamp(t * pxScale * 0.75, 0.0005, 0.003);
    vec3 N = leafNormal(p, eps);
    vec3 V = -rd;
    float side = attr.y;
    vec3 Nf = faceforward(N, rd, N);

    float veinMask = attr.x;
    float thick = attr.z;
    float uNorm = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float micro = (vnoise(p.xz * 65.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.16, 0.68, 0.28) : vec3(0.22, 0.46, 0.82);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 30.0, 0.0, 1.0), uNorm);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    vec3 topCol  = mix(vec3(0.095, 0.22, 0.065), vec3(0.13, 0.26, 0.075), uNorm);
    vec3 botCol  = mix(vec3(0.19, 0.30, 0.14),   vec3(0.23, 0.33, 0.16),  uNorm);
    vec3 veinCol = vec3(0.36, 0.44, 0.16);
    vec3 petCol  = vec3(0.32, 0.34, 0.14);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * 0.55);
    albedo += micro * 0.022;
    if (part > 0.5) albedo = petCol + micro * 0.018;

    float rough = (side > 0.0) ? mix(0.36, 0.48, veinMask) : mix(0.66, 0.74, veinMask);
    if (part > 0.5) rough = 0.56;
    float F0 = (side > 0.0) ? 0.038 : 0.020;

    float sh = softShadow(p + Nf * 0.004, keyDir, 0.01, 1.2);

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

    vec3 sigma = vec3(22.0, 10.5, 48.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.72 + 0.20 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.45;
    vec3 sss = albedo * trans * (backCol * backWrap * 0.78 + keyCol * keyBackWrap * 0.35);
    sss *= mix(1.0, 0.42, veinMask);

    vec3 amb = albedo * mix(vec3(0.05, 0.065, 0.045), vec3(0.13, 0.15, 0.13), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(1.12, 2.03, -1.46);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.02, -0.12);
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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.68, -0.26, -1.04), vec3(0.68, 0.30, 0.96));
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        vec2 hit = vec2(1e5, 0.0);
        bool found = false;

        for (int i = 0; i < 128; i++) {
            hit = leafSDF(camPos + rd * t, attr);
            if (hit.x < 0.00055) { found = true; break; }
            prevT = t;
            t += max(hit.x, 0.0025);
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
