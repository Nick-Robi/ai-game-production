#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-02-japanese-maple
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 02 · japanese_maple — Acer palmatum 7-lobed palmate leaf with serrated edges
// =============================================================================
// Botanical structure:
//   - Seven narrow, deeply incised palmate lobes radiating from a basal sinus:
//     central lobe longest, flanking pairs progressively shorter and angled back.
//   - Deep sinuses (~78% incision) with smooth filleted notches.
//   - Double-serrated margins along each lobe flank, fading near sinus and tip.
//   - Palmate primary midribs radiating into every lobe + pinnate secondary veins
//     arching obliquely toward the marginal teeth.
//   - Delicate thin blade with V-fold camber along each lobe and slender petiole.
//   - Deep crimson-burgundy body transitioning to luminous lighter coral-scarlet
//     tips and glowing translucent ruby backlight.
//
// Documented entry points:
//   void  evalMapleLobes(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float tipMask, out float camber)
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

// Evaluate all 7 palmate lobes in 2D blade space (origin at petiole hub)
void evalMapleLobes(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float tipMask, out float camber) {
    // 7 lobes: (angle rad from +z, length, max half-width, gentle curve)
    const float ANG[7] = float[7](0.02,  0.60, -0.62,  1.22, -1.25,  1.88, -1.92);
    const float LEN[7] = float[7](0.96,  0.86,  0.84,  0.68,  0.65,  0.42,  0.40);
    const float WID[7] = float[7](0.127, 0.110, 0.108, 0.091, 0.093, 0.064, 0.060);
    const float CRV[7] = float[7](0.025, 0.045,-0.040, 0.055,-0.050, 0.040,-0.035);

    dPlan = 1e5;
    veinMask = 0.0;
    vHeight = 0.0;
    tipMask = 0.0;
    camber = 0.0;
    float wSum = 1e-5;

    for (int i = 0; i < 7; i++) {
        float ca = cos(ANG[i]), sa = sin(ANG[i]);
        // Local coords: u along lobe axis, v across lobe
        float u = p.y * ca + p.x * sa;
        float v = p.x * ca - p.y * sa;
        float L = LEN[i];
        float s = clamp(u / L, 0.0, 1.0);
        // Subtle natural bend of each lobe
        v -= CRV[i] * s * s;

        // Narrow lanceolate-acuminate lobe width profile: pinched at sinus, widest at 0.36, long sharp acuminate tip
        float wBase = sin(pow(s, 0.72) * PI);
        float acuminate = mix(1.0, 0.42, smoothstep(0.55, 0.96, s));
        float halfW = WID[i] * wBase * acuminate + 0.012 * (1.0 - smoothstep(0.0, 0.22, s));

        // Double serration along flanks (fades at sinus and very tip)
        float serrFade = smoothstep(0.14, 0.30, s) * smoothstep(-0.96, -0.78, -(s));
        float phase = s * 11.5 * PI;
        // Asymmetric forward-pointing sawtooth teeth
        float tooth1 = pow(0.5 + 0.5 * sin(phase - 0.55 * sin(phase)), 1.6);
        float tooth2 = 0.42 * pow(0.5 + 0.5 * sin(phase * 2.0 + 0.4), 1.4);
        float serr = (tooth1 + tooth2) * 0.026 * (WID[i] / 0.155) * serrFade;
        halfW += serr;

        float du = max(-u, u - L);
        float dv = abs(v) - halfW;
        float dLobe = max(du, dv);
        if (du > 0.0 && dv > 0.0) dLobe = length(vec2(du, dv));

        // Smooth union at palmate hub so sinuses stay deep and crisp
        dPlan = smin(dPlan, dLobe, 0.026);

        // Soft ownership weight for continuous height & tip coloring
        float w = exp(-max(dLobe, 0.0) * 18.0) * smoothstep(-0.04, 0.06, u);
        tipMask += w * smoothstep(0.52, 0.95, s);

        // V-fold + gentle graceful arch per lobe
        float vFold = 0.022 * abs(v) / max(WID[i], 0.05) * smoothstep(0.0, 0.3, s) * (1.0 - 0.5 * s);
        float lArch = 0.085 * sin(s * PI * 0.85) - 0.11 * s * s * s * (L / 0.96);
        camber += w * (vFold + lArch);
        wSum += w;

        // Primary palmate midvein along each lobe
        if (u > -0.02 && u < L * 0.98 && abs(v) < halfW) {
            float mw = mix(0.011, 0.0020, s);
            float mMask = exp(-(v * v) / (mw * mw));
            veinMask = max(veinMask, mMask);
            vHeight = max(vHeight, mMask * mix(0.0065, 0.0012, s));

            // Pinnate secondary veins arching outward from lobe midvein toward serrations
            float secCoord = u * 16.5 - abs(v) * 14.0 - 1.5 * abs(v) * abs(v);
            float secWave = abs(fract(secCoord) - 0.5);
            float secW = mix(0.065, 0.035, s);
            float secMask = exp(-(secWave * secWave) / (secW * secW))
                * smoothstep(0.06, 0.22, s) * smoothstep(-0.94, -0.72, -(s))
                * smoothstep(0.005, 0.022, abs(v)) * (1.0 - smoothstep(halfW * 0.75, halfW + 0.01, abs(v)));
            // Stop lateral veins at the watershed between palmate lobes.
            secMask *= 1.0 - smoothstep(0.19, 0.30, abs(v) / max(u, 0.02));
            veinMask = max(veinMask, secMask * 0.62);
            vHeight = max(vHeight, secMask * 0.0013);
        }
    }

    // Small basal hub disc connecting all 7 lobes cleanly to petiole
    float dHub = length(p - vec2(0.0, 0.02)) - 0.065;
    dPlan = smin(dPlan, dHub, 0.025);

    tipMask /= wSum;
    camber /= wSum;
}

float petioleSDF(vec3 p) {
    float zc = clamp(p.z, -0.78, 0.03);
    float s = clamp(-zc / 0.78, 0.0, 1.0);
    vec3 cl = vec3(-0.04 * s * s, -0.15 * s * s - 0.015 * s, zc);
    float rad = mix(0.017, 0.010, s) + 0.004 * smoothstep(0.85, 1.0, s);
    return length(p - cl) - rad;
}

// Returns vec2(dist, partID)
// attr = vec4(veinMask, sideSign, thick, tipMask)
vec2 leafSDF(vec3 p, out vec4 attr) {
    vec3 po = p - vec3(0.0, 0.0, -0.12);
    float dPlan, veinMask, vHeight, tipMask, camber;
    evalMapleLobes(po.xz, dPlan, veinMask, vHeight, tipMask, camber);

    float halfT = mix(0.0075, 0.0032, tipMask) + vHeight * 0.75;
    float dy = po.y - camber;
    float ridge = vHeight * (dy >= 0.0 ? 0.45 : 1.0);
    float dSlab = abs(dy) - (halfT + ridge);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0018) * 0.76;

    float dPet = petioleSDF(po);
    float d = smin(dBlade, dPet, 0.018);
    float part = (dPet < dBlade) ? 1.0 : 0.0;

    attr = vec4(veinMask, sign(dy + 1e-6), halfT * 2.0, tipMask);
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
    bgTop = vec3(0.11, 0.11, 0.12);
    bgBot = vec3(0.042, 0.040, 0.045);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.65, -0.74));
        keyCol  = vec3(3.6, 3.2, 2.6);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.50, 0.56);
        backDir = keyDir;
        backCol = keyCol * 1.3;
    } else if (uLightPreset == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.7, 2.35);
        fillDir = normalize(vec3(-0.6, 0.55, -0.55));
        fillCol = vec3(0.32, 0.38, 0.44);
        backDir = normalize(vec3(-0.7, -0.25, -0.65));
        backCol = vec3(0.75, 0.65, 0.5);
    } else if (uLightPreset == 3) {
        keyDir  = normalize(vec3(0.45, -0.78, 0.42));
        keyCol  = vec3(2.4, 2.3, 2.05);
        fillDir = normalize(vec3(-0.5, 0.6, -0.4));
        fillCol = vec3(0.55, 0.60, 0.66);
        backDir = normalize(vec3(-0.2, 0.85, -0.45));
        backCol = vec3(1.15, 1.0, 0.85);
    } else if (uLightPreset == 4 && length(uLightDir) > 0.01) {
        keyDir  = normalize(uLightDir);
        keyCol  = vec3(2.5, 2.4, 2.15);
        fillDir = normalize(vec3(-0.5, 0.65, 0.55));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = -keyDir;
        backCol = vec3(0.95, 0.85, 0.7);
    } else {
        keyDir  = normalize(vec3(0.52, 0.80, 0.28));
        keyCol  = vec3(2.6, 2.45, 2.2);
        fillDir = normalize(vec3(-0.72, 0.48, 0.50));
        fillCol = vec3(0.48, 0.54, 0.60);
        backDir = normalize(vec3(-0.22, -0.55, -0.80));
        backCol = vec3(1.65, 1.45, 1.15);
    }
}

vec3 shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale) {
    vec3 p = ro + rd * t;
    float eps = clamp(t * pxScale * 0.72, 0.00045, 0.0028);
    vec3 N = leafNormal(p, eps);
    vec3 V = -rd;
    float side = attr.y;
    vec3 Nf = faceforward(N, rd, N);

    float veinMask = attr.x;
    float thick = attr.z;
    float tipMask = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float micro = (vnoise(p.xz * 90.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.82, 0.22, 0.25) : vec3(0.25, 0.45, 0.85);
    }
    if (uDebugMode == 3) return vec3(veinMask, tipMask, clamp(thick * 45.0, 0.0, 1.0));

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Japanese maple: deep crimson-burgundy body with lighter scarlet-coral tips
    vec3 topBody = vec3(0.28, 0.045, 0.038);
    vec3 topTip  = vec3(0.62, 0.145, 0.055);
    vec3 botBody = vec3(0.32, 0.085, 0.075);
    vec3 botTip  = vec3(0.58, 0.185, 0.095);
    vec3 veinCol = vec3(0.45, 0.11, 0.06);
    vec3 petCol  = vec3(0.36, 0.09, 0.06);

    vec3 albedo = mix(mix(botBody, botTip, tipMask), mix(topBody, topTip, tipMask), step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * 0.42);
    albedo += micro * 0.022;
    if (part > 0.5) albedo = petCol + micro * 0.015;

    float rough = (side > 0.0) ? mix(0.45, 0.51, veinMask) : mix(0.60, 0.68, veinMask);
    if (part > 0.5) rough = 0.48;
    float F0 = (side > 0.0) ? 0.040 : 0.022;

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

    // Anthocyanin-rich ruby-amber transmission
    vec3 sigma = vec3(8.0, 38.0, 52.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.80 + 0.22 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.50;
    vec3 sss = mix(albedo, vec3(0.85, 0.20, 0.06), 0.45) * trans * (backCol * backWrap * 0.90 + keyCol * keyBackWrap * 0.40);
    sss *= mix(1.0, 0.55, veinMask);

    vec3 amb = albedo * mix(vec3(0.055, 0.05, 0.055), vec3(0.14, 0.13, 0.14), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(0.30, 2.52, -1.42);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, 0.0, -0.12);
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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.92, -0.32, -0.96), vec3(0.92, 0.26, 0.92));
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        vec2 hit = vec2(1e5, 0.0);
        bool found = false;

        for (int i = 0; i < 128; i++) {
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
