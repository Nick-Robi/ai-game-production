#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-05-lotus
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 05 · lotus — Nelumbo nucifera peltate shield leaf with off-axis central petiole
// =============================================================================
// Botanical structure:
//   - Orbicular peltate shield blade with gently ruffled/undulating margin and
//     funnel-cup concavity descending to a central pale umbilical hub.
//   - Off-axis tilted presentation revealing the sturdy central petiole
//     attaching cleanly to the underside umbilicus (no droplets by default).
//   - 21 radiating primary veins emerging from the central hub, bifurcating
//     smoothly near the outer quarter into marginal forks.
//   - Subtle glaucous waxy micro-papillae bloom (velvety blue-green Fresnel
//     sheen) on the adaxial face and paler ribbed matte underside.
//
// Documented entry points:
//   void  evalLotusBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float rNorm, out float hubMask)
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

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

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

// Rotate point into leaf-local frame (tilted off-axis so central petiole shows clearly)
vec3 toLeafLocal(vec3 p) {
    // Tilt +26 deg around X and -12 deg around Z, lifted slightly so petiole hangs below
    vec3 q = p - vec3(0.0, 0.16, 0.0);
    float cx = cos(0.46), sx = sin(0.46);
    q.yz = mat2(cx, -sx, sx, cx) * q.yz;
    float cz = cos(-0.20), sz = sin(-0.20);
    q.xy = mat2(cz, -sz, sz, cz) * q.xy;
    return q;
}

void evalLotusBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float rNorm, out float hubMask) {
    // Slightly eccentric peltate shield (umbilicus slightly off geometric center)
    vec2 pEcc = p - vec2(0.02, -0.04);
    float r = length(p);
    float ang = atan(p.y, p.x);

    // Subtle orbicular margin modulation (gentle organic waves)
    float outerR = 0.78
        + 0.024 * cos(ang * 2.0 + 0.4)
        + 0.016 * sin(ang * 5.0 - 0.8)
        + 0.010 * cos(ang * 9.0 + 1.1)
        + 0.005 * sin(ang * 21.0);
    dPlan = (length(pEcc) - outerR) * 0.90;
    rNorm = clamp(r / 0.80, 0.0, 1.0);

    // Central umbilical disc
    hubMask = smoothstep(-0.085, -0.032, -(r));

    // 21 radiating primary veins with dichotomous fork at r ~ 0.62
    const float N_VEINS = 21.0;
    float sector = TAU / N_VEINS;
    // Slight angular wobble per sector
    float cellAng = ang + 0.015 * sin(r * 5.5 + ang * 3.0);
    float aMod = mod(cellAng + 0.5 * sector, sector) - 0.5 * sector;
    float dPrimary = abs(aMod) * max(r, 0.035);

    // Outer bifurcation starting around r = 0.54
    float forkS = smoothstep(0.48, 0.74, r);
    float forkOff = 0.25 * sector * forkS;
    float dFork = abs(abs(aMod) - forkOff) * max(r, 0.04);

    float wPrim = mix(0.012, 0.0032, rNorm);
    float wFork = mix(0.006, 0.0022, smoothstep(0.48, 1.0, r));

    float mPrim = exp(-(dPrimary * dPrimary) / (wPrim * wPrim)) * smoothstep(0.025, 0.06, r) * (1.0 - 0.85 * forkS);
    float mFork = exp(-(dFork * dFork) / (wFork * wFork)) * smoothstep(0.44, 0.54, r);

    // Subtle concentric cross-veinlets between ribs
    float conc = abs(fract(r * 13.0 + 0.15 * sin(ang * N_VEINS)) - 0.5);
    float mConc = exp(-(conc * conc) / 0.0045) * smoothstep(0.15, 0.4, r) * 0.22;

    veinMask = clamp(max(max(mPrim, mFork), max(hubMask * 0.9, mConc)), 0.0, 1.0);
    vHeight = max(mPrim * mix(0.009, 0.0025, rNorm), mFork * 0.0035) + hubMask * 0.006;
}

float petioleSDF(vec3 q) {
    // Central petiole descends straight from umbilicus (0,0,0) in -y, curving gracefully
    float yc = clamp(q.y, -0.92, -0.036);
    float s = clamp(-yc / 0.92, 0.0, 1.0);
    vec3 cl = vec3(-0.08 * s * s, yc, -0.14 * s * s);
    float rad = mix(0.032, 0.024, s) + 0.010 * exp(-s * 16.0);
    return length(q - cl) - rad;
}

vec2 leafSDF(vec3 p, out vec4 attr) {
    vec3 q = toLeafLocal(p);
    float dPlan, veinMask, vHeight, rNorm, hubMask;
    evalLotusBlade(q.xz, dPlan, veinMask, vHeight, rNorm, hubMask);

    float ang = atan(q.z, q.x);
    // Classic lotus funnel/cup shape + gentle ruffled margin undulation
    float funnel = 0.24 * pow(rNorm, 1.45) - 0.065 * pow(rNorm, 3.2);
    float ruffle = (0.042 * sin(ang * 5.0 + 0.5) + 0.024 * cos(ang * 9.0 - 0.7)) * smoothstep(0.30, 0.98, rNorm);
    // Subtle inter-vein pillowing
    float pillow = 0.0045 * cos(ang * 21.0) * smoothstep(0.18, 0.85, rNorm);
    float ym = funnel + ruffle + pillow;

    float halfT = mix(0.010, 0.0048, rNorm) + vHeight * 0.50;
    float dy = q.y - ym;
    // Veins slightly recessed on waxy upper cup, strongly raised on underside
    float ridge = (dy >= 0.0) ? (-vHeight * 0.15) : (vHeight * 1.45);
    float dSlab = abs(dy) - max(halfT + ridge, 0.0032);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0024) * 0.78;

    float dPet = petioleSDF(q);
    float d = smin(dBlade, dPet, 0.032);
    float part = (dPet < dBlade) ? 1.0 : 0.0;

    attr = vec4(veinMask, sign(dy + 1e-6), halfT * 2.0, hubMask);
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
    bgTop = vec3(0.10, 0.125, 0.125);
    bgBot = vec3(0.038, 0.048, 0.050);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.55, -0.82));
        keyCol  = vec3(3.5, 3.25, 2.7);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.54, 0.58);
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
        keyDir  = normalize(vec3(0.56, 0.76, 0.33));
        keyCol  = vec3(2.55, 2.42, 2.2);
        fillDir = normalize(vec3(-0.72, 0.46, 0.52));
        fillCol = vec3(0.48, 0.58, 0.64);
        backDir = normalize(vec3(-0.20, -0.45, -0.87));
        backCol = vec3(1.50, 1.42, 1.12);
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
    float hubMask = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float micro = (vnoise(p.xz * 85.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.15, 0.72, 0.55) : vec3(0.22, 0.46, 0.85);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 30.0, 0.0, 1.0), hubMask);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Glaucous blue-green lotus top with pale chartreuse umbilicus & veins
    vec3 topCol  = vec3(0.11, 0.255, 0.175);
    vec3 botCol  = vec3(0.21, 0.315, 0.215);
    vec3 veinCol = vec3(0.34, 0.43, 0.21);
    vec3 hubCol  = vec3(0.46, 0.48, 0.24);
    vec3 petCol  = vec3(0.22, 0.29, 0.14);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * 0.50);
    albedo = mix(albedo, hubCol, hubMask * 0.72);
    albedo += micro * 0.02;
    if (part > 0.5) albedo = petCol + micro * 0.02;

    // Lotus epicuticular wax papillae: velvety matte-satin top with pale glaucous grazing bloom
    float rough = (side > 0.0) ? mix(0.56, 0.64, veinMask) : mix(0.68, 0.74, veinMask);
    if (part > 0.5) rough = 0.54;
    float F0 = 0.028;

    float sh = softShadow(p + Nf * 0.004, keyDir, 0.01, 1.3);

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

    // Subtle waxy epicuticular sheen at grazing angles on adaxial surface
    float waxSheen = pow(1.0 - NoV, 3.2) * (side > 0.0 && part < 0.5 ? 1.0 : 0.0);
    vec3 bloom = vec3(0.32, 0.44, 0.40) * waxSheen * (0.20 + 0.35 * NoL * sh);

    vec3 sigma = vec3(19.0, 9.5, 38.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.72 + 0.20 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.42;
    vec3 sss = albedo * trans * (backCol * backWrap * 0.80 + keyCol * keyBackWrap * 0.35);
    sss *= mix(1.0, 0.45, veinMask);

    vec3 amb = albedo * mix(vec3(0.05, 0.07, 0.065), vec3(0.13, 0.16, 0.16), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + bloom + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    // Off-axis camera showing both the cupped shield top AND the descending central petiole underneath
    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(2.25, 1.3, -0.65);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.04, 0.0);
    float fov   = (uCamFov > 1.0) ? uCamFov : 38.0;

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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.96, -0.82, -0.96), vec3(0.96, 0.72, 0.96));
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
