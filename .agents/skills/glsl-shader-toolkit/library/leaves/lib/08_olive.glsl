#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-08-olive
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 08 · olive — Olea europaea narrow slightly rolled blade with pale underside
// =============================================================================
// Botanical structure:
//   - Narrow lanceolate-elliptic blade with acute mucronate tip, cuneate base,
//     and gently revolute (slightly down-rolled) entire margins.
//   - Twisted/tilted presentation showing BOTH the muted grey-green adaxial
//     surface (restrained satin cuticle gloss) and the unmistakable silvery-
//     pale peltate-scale underside (abaxial surface).
//   - Pale central midrib slightly impressed on top and raised on the pale
//     underside; very subtle obscure secondary venation.
//   - Short slender woody petiole smoothly joining the cuneate base.
//
// Documented entry points:
//   void  evalOliveBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm, out float qx)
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

vec2 boxIntersect(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 inv = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-7))) * 1e-7);
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    return vec2(max(max(tsm.x, tsm.y), tsm.z), min(min(tbg.x, tbg.y), tbg.z));
}

// Narrow lanceolate olive blade along z in [-0.76, 0.90]
void evalOliveBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm, out float qx) {
    float u = clamp((p.y + 0.76) / 1.66, 0.0, 1.0);
    uNorm = u;
    float midX = 0.022 * sin(u * PI * 1.05 - 0.15);
    float x = p.x - midX;

    // Narrow lanceolate profile: max half-width ~0.185 (aspect ratio ~4.5:1), tiny mucronate tip
    float env = sin(pow(u, 0.88) * PI);
    float halfW = 0.185 * pow(max(env, 0.0), 0.82);
    // Subtle natural irregularity
    halfW += 0.003 * sin(u * 15.0 + 0.4) * sin(u * PI);

    float dX = abs(x) - halfW;
    float dZ = max(-0.76 - p.y, p.y - 0.90);
    dPlan = max(dX, dZ);
    if (dX > 0.0 && dZ > 0.0) dPlan = length(vec2(dX, dZ));
    dPlan *= 0.88;

    qx = clamp(abs(x) / max(halfW, 0.018), 0.0, 1.0);

    // Distinct pale midrib, very faint secondary veins (characteristic of Olea europaea)
    float midW = mix(0.015, 0.0032, pow(u, 0.85));
    float midM = exp(-(x * x) / (midW * midW)) * smoothstep(-0.02, 0.04, u) * smoothstep(-1.0, -0.95, -(u));

    float secU = u * 13.0 - 0.85 * qx;
    float secD = abs(fract(secU) - 0.5);
    float secM = exp(-(secD * secD) / 0.0032) * smoothstep(0.08, 0.22, u) * smoothstep(-0.92, -0.76, -(u))
               * smoothstep(0.08, 0.20, qx) * smoothstep(-0.88, -0.65, -(qx)) * 0.22;

    veinMask = clamp(max(midM, secM), 0.0, 1.0);
    vHeight = midM * mix(0.011, 0.0022, u) + secM * 0.0014;
}

float petioleSDF(vec3 p) {
    float zc = clamp(p.z, -0.96, -0.72);
    float s = clamp((-0.72 - zc) / 0.24, 0.0, 1.0);
    vec3 cl = vec3(-0.012 * s, -0.045 * s * s - 0.015 * s, zc);
    float rad = mix(0.016, 0.013, s) + 0.003 * smoothstep(0.75, 1.0, s);
    return length(p - cl) - rad;
}

vec2 leafSDF(vec3 p, out vec4 attr) {
    // Gentle axial twist + slight roll so hero view shows both restrained glossy top and pale rolled underside
    float uApprox = clamp((p.z + 0.76) / 1.66, 0.0, 1.0);
    float twistAng = 0.42 + 0.58 * (uApprox - 0.45);
    float ct = cos(twistAng), st = sin(twistAng);
    vec3 q = p;
    q.xy = mat2(ct, -st, st, ct) * p.xy;

    float dPlan, veinMask, vHeight, uNorm, qx;
    evalOliveBlade(q.xz, dPlan, veinMask, vHeight, uNorm, qx);

    // Gentle longitudinal bow + characteristic slight revolute (down-rolled) margins + subtle midrib V-trough
    float arch = 0.14 * sin(uNorm * PI * 0.90) - 0.05 * uNorm * uNorm;
    float vTrough = 0.016 * qx * (1.0 - 0.3 * uNorm);
    float rollDown = -0.042 * pow(qx, 2.4) * sin(uNorm * PI);
    float ym = arch + vTrough + rollDown;

    // Firm Mediterranean sclerophyllous blade
    float halfT = mix(0.011, 0.0055, uNorm) + vHeight * 0.45;
    float dy = q.y - ym;
    float ridge = (dy >= 0.0) ? (-vHeight * 0.15) : (vHeight * 1.45);
    float dSlab = abs(dy) - max(halfT + ridge, 0.0038);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0024) * 0.76;

    float dPet = petioleSDF(q);
    float d = smin(dBlade, dPet, 0.018);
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
        if (h < 0.0005) return 0.0;
        res = min(res, 10.0 * h / t);
        t += clamp(h, 0.007, 0.07);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.11, 0.12, 0.115);
    bgBot = vec3(0.042, 0.046, 0.044);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.60, -0.78));
        keyCol  = vec3(3.5, 3.3, 2.75);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = keyDir;
        backCol = keyCol * 1.25;
    } else if (uLightPreset == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.75, 2.4);
        fillDir = normalize(vec3(-0.6, 0.55, -0.55));
        fillCol = vec3(0.35, 0.40, 0.45);
        backDir = normalize(vec3(-0.7, -0.25, -0.65));
        backCol = vec3(0.7, 0.65, 0.5);
    } else if (uLightPreset == 3) {
        keyDir  = normalize(vec3(0.45, -0.78, 0.42));
        keyCol  = vec3(2.4, 2.3, 2.05);
        fillDir = normalize(vec3(-0.5, 0.6, -0.4));
        fillCol = vec3(0.55, 0.60, 0.66);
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
        keyDir  = normalize(vec3(0.52, 0.78, 0.34));
        keyCol  = vec3(2.55, 2.45, 2.22);
        fillDir = normalize(vec3(-0.72, 0.45, 0.52));
        fillCol = vec3(0.52, 0.58, 0.62);
        backDir = normalize(vec3(-0.25, -0.55, -0.79));
        backCol = vec3(1.35, 1.30, 1.08);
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
    float uNorm = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    // Fine silvery peltate scale micro-grain on abaxial surface
    float scaleNoise = (vnoise(p.xz * 130.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.82, 0.55, 0.22);
        return side > 0.0 ? vec3(0.18, 0.58, 0.28) : vec3(0.72, 0.78, 0.74);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 35.0, 0.0, 1.0), uNorm);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Classic Mediterranean olive contrast:
    // Top: muted grey-olive green with restrained satin gloss
    // Underside: pale silvery-sage matte surface
    vec3 topCol  = vec3(0.105, 0.165, 0.082);
    vec3 botCol  = vec3(0.42, 0.47, 0.37) + scaleNoise * 0.04;
    vec3 topVein = vec3(0.26, 0.31, 0.17);
    vec3 botVein = vec3(0.35, 0.40, 0.28);
    vec3 petCol  = vec3(0.28, 0.31, 0.20);

    vec3 albedo = (side > 0.0) ? mix(topCol, topVein, veinMask * 0.55)
                               : mix(botCol, botVein, veinMask * 0.35);
    if (part > 0.5) albedo = petCol;

    // Restrained top gloss (rough ~0.32), matte silvery underside (rough ~0.78)
    float rough = (side > 0.0) ? mix(0.32, 0.44, veinMask) : 0.78;
    if (part > 0.5) rough = 0.62;
    float F0 = (side > 0.0) ? 0.036 : 0.020;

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

    // Silvery grazing sheen on pale peltate-scale underside
    vec3 sheen = vec3(0.0);
    if (side < 0.0 && part < 0.5) {
        sheen = vec3(0.55, 0.60, 0.52) * pow(1.0 - NoV, 2.6) * (0.18 + 0.35 * NoL * sh);
    }

    // Restrained olive transmission (firm dry-climate leaf)
    vec3 sigma = vec3(28.0, 16.0, 58.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.70 + 0.18 * pow(max(dot(V, -backDir), 0.0), 3.0);
    vec3 sss = vec3(0.24, 0.30, 0.12) * trans * backCol * backWrap * 0.60 * mix(1.0, 0.40, veinMask);

    vec3 amb = albedo * mix(vec3(0.055, 0.062, 0.055), vec3(0.14, 0.155, 0.145), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + sheen + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(1.26, 1.64, -1.35);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.02, -0.09);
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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.42, -0.32, -1.04), vec3(0.42, 0.34, 0.98));
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        vec2 hit = vec2(1e5, 0.0);
        bool found = false;

        for (int i = 0; i < 72; i++) {
            hit = leafSDF(camPos + rd * t, attr);
            if (hit.x < 0.0005) { found = true; break; }
            prevT = t;
            t += max(hit.x, 0.0022);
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
