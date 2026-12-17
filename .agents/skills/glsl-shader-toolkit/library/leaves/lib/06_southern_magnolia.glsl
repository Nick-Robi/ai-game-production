#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-06-southern-magnolia
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 06 · southern_magnolia — Magnolia grandiflora stiff curved blade
// =============================================================================
// Botanical structure:
//   - Large, stiff, coriaceous (leathery) elliptic-obovate blade with entire
//     slightly revolute (down-rolled) margins and an obtuse-acuminate apex.
//   - Strong longitudinal S-curve / arched stiff profile tilted to reveal BOTH
//     the smooth mirror-glossy dark-emerald adaxial face and the velvety,
//     rusty-cinnamon tomentose (pubescent) matte underside in a single view.
//   - Thick central midrib grooved slightly on the glossy top and boldly
//     protruding on the rusty-brown underside; pinnate looping camptodromous
//     secondary veins arching smoothly near the margin.
//   - Stout woody-pubescent petiole smoothly joined to the cuneate base.
//
// Documented entry points:
//   void  evalMagnoliaBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm, out float marginMask)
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

// Elliptic-obovate Magnolia blade along z in [-0.78, 0.90]
void evalMagnoliaBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float uNorm, out float marginMask) {
    float u = clamp((p.y + 0.78) / 1.68, 0.0, 1.0);
    uNorm = u;
    float midX = 0.025 * sin(u * PI * 1.1 - 0.2);
    float x = p.x - midX;

    // Smooth elliptic-obovate width: cuneate base, widest at u ~ 0.56, blunt-pointed apex
    float wShape = sin(pow(u, 0.84) * PI);
    float halfW = 0.365 * pow(max(wShape, 0.0), 0.86) * mix(0.86, 1.06, smoothstep(0.15, 0.65, u));
    // Subtle natural wave on entire margin
    halfW += 0.008 * sin(u * 13.0 + 0.6) * sin(u * PI);

    float dX = abs(x) - halfW;
    float dZ = max(-0.78 - p.y, p.y - 0.90);
    dPlan = max(dX, dZ);
    if (dX > 0.0 && dZ > 0.0) dPlan = length(vec2(dX, dZ));
    dPlan *= 0.85;

    float qx = clamp(abs(x) / max(halfW, 0.03), 0.0, 1.0);
    marginMask = smoothstep(0.76, 0.98, qx);

    // Thick tapering central midrib
    float midW = mix(0.024, 0.0045, pow(u, 0.88));
    float midM = exp(-(x * x) / (midW * midW)) * smoothstep(-0.02, 0.04, u) * smoothstep(-1.0, -0.94, -(u));

    // Pinnate camptodromous secondary veins (11 pairs curving upward toward margin)
    float archU = u * 11.5 - 1.35 * pow(qx, 1.25) - 0.18 * sign(x);
    float secDist = abs(fract(archU) - 0.5);
    float secW = mix(0.048, 0.028, qx);
    float secM = exp(-(secDist * secDist) / (secW * secW))
        * smoothstep(0.05, 0.16, u) * smoothstep(-0.95, -0.8, -(u))
        * smoothstep(0.02, 0.10, qx) * smoothstep(-0.96, -0.78, -(qx));

    veinMask = clamp(max(midM, secM * 0.52), 0.0, 1.0);
    vHeight = max(midM * mix(0.018, 0.003, u), secM * 0.0032);
}

float petioleSDF(vec3 p) {
    float zc = clamp(p.z, -1.04, -0.72);
    float s = clamp((-0.72 - zc) / 0.32, 0.0, 1.0);
    vec3 cl = vec3(-0.015 * s, -0.075 * s * s - 0.025 * s, zc);
    float rad = mix(0.028, 0.024, s) + 0.006 * smoothstep(0.75, 1.0, s);
    return length(p - cl) - rad;
}

vec2 leafSDF(vec3 p, out vec4 attr) {
    // Gentle roll around Z so hero 3/4 view reveals both glossy top and velvety rusty underside
    vec3 q = p;
    float ca = cos(0.32), sa = sin(0.32);
    q.xy = mat2(ca, -sa, sa, ca) * q.xy;

    float dPlan, veinMask, vHeight, uNorm, marginMask;
    evalMagnoliaBlade(q.xz, dPlan, veinMask, vHeight, uNorm, marginMask);

    // Stiff, sculpted magnolia arch: strong upward bow + slight helical twist + revolute down-rolled rim
    float arch = 0.24 * sin(uNorm * PI * 0.88) - 0.14 * uNorm * uNorm * uNorm;
    float cup  = 0.085 * pow(abs(q.x) / 0.38, 1.6) * sin(uNorm * PI);
    float revolute = -0.032 * marginMask * sin(uNorm * PI);
    float twist = 0.18 * q.x * (uNorm - 0.45);
    float ym = arch + cup + revolute + twist;

    // Thick coriaceous blade
    float halfT = mix(0.016, 0.009, uNorm) + vHeight * 0.45;
    float dy = q.y - ym;
    // Midrib slightly grooved on glossy top, bold rounded keel on rusty underside
    float ridge = (dy >= 0.0) ? (-vHeight * 0.22) : (vHeight * 1.55);
    float dSlab = abs(dy) - max(halfT + ridge, 0.005);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0038) * 0.74;

    float dPet = petioleSDF(q);
    float d = smin(dBlade, dPet, 0.028);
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
    for (int i = 0; i < 20; i++) {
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
    bgTop = vec3(0.105, 0.115, 0.110);
    bgBot = vec3(0.038, 0.042, 0.040);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.60, -0.78));
        keyCol  = vec3(3.6, 3.3, 2.7);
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
        keyCol  = vec3(2.5, 2.35, 2.1);
        fillDir = normalize(vec3(-0.5, 0.6, -0.4));
        fillCol = vec3(0.55, 0.60, 0.65);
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
        keyDir  = normalize(vec3(0.46, 0.82, 0.34));
        keyCol  = vec3(2.65, 2.52, 2.28);
        fillDir = normalize(vec3(-0.75, 0.42, 0.50));
        fillCol = vec3(0.52, 0.58, 0.64);
        backDir = normalize(vec3(-0.25, -0.55, -0.79));
        backCol = vec3(1.40, 1.32, 1.05);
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
    // Fine velvety tomentum noise on underside, ultra-smooth cuticle on top
    float felt = (vnoise(p.xz * 120.0) * 0.6 + vnoise(p.xz * 240.0) * 0.4 - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.75, 0.45, 0.20);
        return side > 0.0 ? vec3(0.06, 0.55, 0.25) : vec3(0.76, 0.40, 0.16);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 22.0, 0.0, 1.0), uNorm);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Distinct two-sided Southern Magnolia palette:
    // Top: deep dark glossy emerald-forest green with paler chartreuse-green midrib
    // Bottom: velvety matte rusty-cinnamon brown tomentum (ferruginous underside)
    vec3 topCol  = mix(vec3(0.022, 0.105, 0.036), vec3(0.032, 0.125, 0.042), uNorm);
    vec3 botCol  = mix(vec3(0.28, 0.145, 0.062),  vec3(0.32, 0.17, 0.075),   uNorm) + felt * 0.045;
    vec3 topVein = vec3(0.14, 0.24, 0.075);
    vec3 botVein = vec3(0.24, 0.125, 0.055);
    vec3 petCol  = vec3(0.25, 0.14, 0.065) + felt * 0.03;

    vec3 albedo = (side > 0.0) ? mix(topCol, topVein, veinMask * 0.55)
                               : mix(botCol, botVein, veinMask * 0.40);
    if (part > 0.5) albedo = petCol;

    // Dramatic roughness contrast: mirror-glossy top (0.12), velvety matte underside (0.88)
    float rough = (side > 0.0) ? mix(0.13, 0.24, veinMask) : 0.88;
    if (part > 0.5) rough = 0.78;
    float F0 = (side > 0.0) ? 0.058 : 0.015;

    float sh = softShadow(p + Nf * 0.005, keyDir, 0.01, 1.3);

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

    // Sharp glossy studio reflection on adaxial face; soft velvety grazing fuzz on abaxial face
    vec3 R = reflect(-V, Nf);
    float skyF = F0 + (1.0 - F0) * pow(1.0 - NoV, 5.0);
    vec3 envSpec = vec3(0.0);
    if (side > 0.0 && part < 0.5) {
        vec3 skyEnv = mix(vec3(0.05, 0.07, 0.06), vec3(0.36, 0.40, 0.38), smoothstep(0.0, 0.65, R.y));
        envSpec = skyEnv * skyF * 0.95;
    } else {
        // Soft velvety grazing fuzz on matte cinnamon underside
        float fuzz = pow(1.0 - NoV, 2.8) * 0.18;
        envSpec = vec3(0.45, 0.28, 0.15) * fuzz * (0.25 + 0.5 * NoL * sh);
    }

    // Thick coriaceous leaf: very restrained warm olive-amber transmission under strong backlight
    vec3 sigma = vec3(34.0, 22.0, 72.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.68 + 0.18 * pow(max(dot(V, -backDir), 0.0), 3.0);
    vec3 sss = vec3(0.22, 0.28, 0.06) * trans * backCol * backWrap * 0.55 * mix(1.0, 0.30, veinMask);

    vec3 amb = albedo * mix(vec3(0.05, 0.06, 0.05), vec3(0.14, 0.15, 0.14), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + envSpec + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // 3/4 elevated side view that highlights the stiff curve, glossy top, AND peeks at the matte underside
    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(1.36, 1.85, -1.24);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.02, -0.10);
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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.62, -0.40, -1.12), vec3(0.62, 0.45, 0.98));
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
