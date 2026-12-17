#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-04-monstera
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 04 · monstera — Mature Monstera deliciosa with fenestrations & split margins
// =============================================================================
// Botanical structure:
//   - Large cordate (heart-shaped) blade with deep basal sinus and acuminate apex.
//   - Real procedural geometry for BOTH intact interior elliptical fenestrations
//     (holes with continuous surrounding lamina bridges) and deep marginal splits
//     reaching between lateral ribs.
//   - Strong pinnate lateral ribs (costae) running cleanly between every split and
//     fenestration, impressed slightly on the glossy top and raised prominently
//     on the paler satin-matte underside.
//   - Sturdy curved petiole with subtle geniculum junction into the cordate base.
//   - Deep emerald-green glossy adaxial sheen with dual-lobe specular response.
//
// Documented entry points:
//   float sdCapsule2D(vec2 p, vec2 a, vec2 b, float r)
//   void  evalMonsteraBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float ribBump)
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

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdSegment(vec2 p, vec2 a, vec2 b, out float tSeg) {
    vec2 pa = p - a, ba = b - a;
    tSeg = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * tSeg);
}

float sdCapsule2D(vec2 p, vec2 a, vec2 b, float r) {
    float t;
    return sdSegment(p, a, b, t) - r;
}

// A conservative rotated ellipse field; unlike a capsule its ends narrow continuously.
float windowField(vec2 p, vec2 a, vec2 b, float radius) {
    vec2 axis = b - a;
    float span = length(axis);
    vec2 dir = axis / span;
    vec2 q = p - (a + b) * 0.5;
    vec2 uv = vec2(dot(q, dir) / (span * 0.5 + radius), dot(q, vec2(-dir.y, dir.x)) / radius);
    return (length(uv) - 1.0) * radius;
}

vec2 boxIntersect(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 inv = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-7))) * 1e-7);
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    return vec2(max(max(tsm.x, tsm.y), tsm.z), min(min(tbg.x, tbg.y), tbg.z));
}

// Cordate Monstera blade with intact interior fenestrations + marginal splits
void evalMonsteraBlade(vec2 p, out float dPlan, out float veinMask, out float vHeight, out float ribBump) {
    // Blade center around z = 0.08, petiole junction at (0, -0.34)
    vec2 q = p - vec2(0.0, 0.05);
    // Broad heart-shaped envelope: pull base inward near x=0 to form cordate sinus
    float cordate = 0.26 * exp(-q.x * q.x * 16.0) * smoothstep(0.15, -0.55, q.y);
    vec2 qc = vec2(q.x, q.y - cordate);

    // Taper smoothly toward acuminate apex at top (y ~ +0.85)
    float u = clamp((qc.y + 0.62) / 1.46, 0.0, 1.0);
    float rx = 0.72 * mix(0.95, 0.42, smoothstep(0.55, 1.0, u));
    float ry = 0.76;
    vec2 pe = vec2(qc.x / max(rx, 0.08), (qc.y - 0.06) / ry);
    float dOuter = (length(pe) - 1.0) * min(rx, ry) * 0.88;
    // Slight pointed drip-tip at apex
    float dTip = sdCapsule2D(q, vec2(0.0, 0.65), vec2(0.0, 0.88), mix(0.08, 0.012, clamp((q.y - 0.65) / 0.23, 0.0, 1.0)));
    dOuter = smin(dOuter, dTip, 0.08);

    // Basal cordate sinus notch (smooth U-cut below petiole junction)
    float dSinus = sdCapsule2D(q, vec2(0.0, -0.90), vec2(0.0, -0.44), 0.085);
    dOuter = smax(dOuter, -dSinus, 0.045);

    // Marginal splits (open to margin) — asymmetric left & right so each pinna is supported by a rib
    vec2 cutUV = q - vec2(0.0, 0.17 * q.x * q.x);
    float dCut = 1e5;
    // Right marginal splits (3 deep slits)
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(0.24,  0.34), vec2(0.76,  0.56), 0.012 + 0.075 * abs(q.x)));
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(0.22,  0.04), vec2(0.84,  0.18), 0.010 + 0.075 * abs(q.x)));
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(0.26, -0.26), vec2(0.82, -0.22), 0.009 + 0.086 * abs(q.x)));

    // Left marginal splits (3 staggered slits)
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(-0.22,  0.42), vec2(-0.72,  0.64), 0.008 + 0.080 * abs(q.x)));
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(-0.20,  0.12), vec2(-0.84,  0.26), 0.010 + 0.075 * abs(q.x)));
    dCut = min(dCut, sdCapsule2D(cutUV, vec2(-0.24, -0.18), vec2(-0.82, -0.14), 0.009 + 0.086 * abs(q.x)));

    // Intact interior fenestrations (elliptical holes with solid continuous margin bridges!)
    // Right fenestrations (inner row + outer intact window)
    dCut = min(dCut, windowField(cutUV, vec2(0.14,  0.20), vec2(0.32,  0.28), 0.032));
    dCut = min(dCut, windowField(cutUV, vec2(0.15, -0.09), vec2(0.36, -0.04), 0.036));
    dCut = min(dCut, windowField(cutUV, vec2(0.45, -0.04), vec2(0.56, -0.01), 0.026));
    dCut = min(dCut, windowField(cutUV, vec2(0.20, -0.40), vec2(0.36, -0.38), 0.030));

    // Left fenestrations
    dCut = min(dCut, windowField(cutUV, vec2(-0.14,  0.27), vec2(-0.33,  0.35), 0.032));
    dCut = min(dCut, windowField(cutUV, vec2(-0.15, -0.02), vec2(-0.37,  0.03), 0.036));
    dCut = min(dCut, windowField(cutUV, vec2(-0.46,  0.04), vec2(-0.56,  0.07), 0.025));
    dCut = min(dCut, windowField(cutUV, vec2(-0.18, -0.34), vec2(-0.42, -0.38), 0.030));

    dPlan = smax(dOuter, -dCut, 0.022);

    // Midrib and lateral ribs (running cleanly through the solid pinnae BETWEEN splits/holes)
    veinMask = 0.0;
    vHeight = 0.0;
    ribBump = 0.0;

    float midW = mix(0.026, 0.005, smoothstep(-0.42, 0.82, q.y));
    float midM = exp(-(q.x * q.x) / (midW * midW)) * smoothstep(-0.44, -0.36, q.y) * smoothstep(0.86, 0.78, q.y);
    veinMask = max(veinMask, midM);
    vHeight = max(vHeight, midM * mix(0.017, 0.003, smoothstep(-0.42, 0.82, q.y)));

    // 4 right ribs + 4 left ribs aligned with the solid pinnae
    const vec4 RIBS[8] = vec4[8](
        // (zStart, xEnd, zEnd, side)
        vec4( 0.44,  0.50,  0.66,  1.0),
        vec4( 0.14,  0.68,  0.34,  1.0),
        vec4(-0.16,  0.72, -0.02,  1.0),
        vec4(-0.34,  0.64, -0.46,  1.0),
        vec4( 0.50, -0.48,  0.70, -1.0),
        vec4( 0.22, -0.68,  0.42, -1.0),
        vec4(-0.08, -0.72,  0.06, -1.0),
        vec4(-0.32, -0.64, -0.42, -1.0)
    );

    for (int i = 0; i < 8; i++) {
        vec2 a = vec2(0.0, RIBS[i].x);
        vec2 b = vec2(RIBS[i].y, RIBS[i].z);
        float ts;
        float dSeg = sdSegment(q, a, b, ts);
        float vw = mix(0.014, 0.004, ts);
        float vm = exp(-(dSeg * dSeg) / (vw * vw)) * smoothstep(-1.02, -0.88, -(ts));
        veinMask = max(veinMask, vm * 0.90);
        vHeight = max(vHeight, vm * mix(0.010, 0.0025, ts));
        // Broad pillowy rib undulation between costae (classic Monstera glossy ribbing)
        ribBump += exp(-(dSeg * dSeg) / 0.016) * (1.0 - 0.5 * ts) * 0.014;
    }
}

float petioleSDF(vec3 p) {
    // Sturdy tropical petiole emerging from cordate base (0, 0, -0.35) back to z = -1.02
    float zc = clamp(p.z, -1.02, -0.30);
    float s = clamp((-0.30 - zc) / 0.72, 0.0, 1.0);
    vec3 cl = vec3(0.03 * s * s, 0.038 - 0.25 * s * s - 0.04 * s, zc);
    // Geniculum swell right near junction
    float genic = 0.006 * exp(-pow(abs(s - 0.08) / 0.08, 2.0));
    float rad = mix(0.030, 0.024, s) + genic;
    return length(p - cl) - rad;
}

vec2 leafSDF(vec3 p, out vec4 attr) {
    float dPlan, veinMask, vHeight, ribBump;
    evalMonsteraBlade(p.xz, dPlan, veinMask, vHeight, ribBump);

    vec2 q = p.xz - vec2(0.0, 0.05);
    float u = clamp((q.y + 0.55) / 1.40, 0.0, 1.0);
    // Arching tropical droop + lateral convex dome + subtle rib corrugation
    float arch = 0.14 * sin(u * PI * 0.82) - 0.16 * u * u * u;
    float dome = -0.095 * (q.x * q.x) * (0.6 + 0.4 * u);
    float ym = arch + dome - ribBump * 0.65;

    // Thick leathery tropical lamina; edges of holes are smoothly rounded
    float halfT = mix(0.013, 0.0075, u) + vHeight * 0.50;
    float dy = p.y - ym;
    // Veins slightly recessed on glossy top, strongly raised on underside
    float ridge = (dy >= 0.0) ? (-vHeight * 0.18) : (vHeight * 1.45);
    float dSlab = abs(dy) - max(halfT + ridge, 0.004);

    vec2 w = vec2(dPlan, dSlab);
    float dBlade = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0032) * 0.76;

    float dPet = petioleSDF(p);
    float d = smin(dBlade, dPet, 0.028);
    float part = (dPet < dBlade) ? 1.0 : 0.0;

    attr = vec4(veinMask, sign(dy + 1e-6), halfT * 2.0, u);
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
    bgTop = vec3(0.105, 0.125, 0.115);
    bgBot = vec3(0.040, 0.048, 0.044);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.65, -0.74));
        keyCol  = vec3(3.6, 3.35, 2.75);
        fillDir = normalize(vec3(0.4, 0.8, 0.45));
        fillCol = vec3(0.45, 0.52, 0.58);
        backDir = keyDir;
        backCol = keyCol * 1.25;
    } else if (uLightPreset == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(2.9, 2.75, 2.4);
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
        keyDir  = normalize(vec3(0.48, 0.82, 0.30));
        keyCol  = vec3(2.6, 2.48, 2.25);
        fillDir = normalize(vec3(-0.72, 0.48, 0.50));
        fillCol = vec3(0.48, 0.56, 0.62);
        backDir = normalize(vec3(-0.22, -0.55, -0.80));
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
    float micro = (vnoise(p.xz * 70.0) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 0.5) return vec3(0.85, 0.55, 0.20);
        return side > 0.0 ? vec3(0.10, 0.72, 0.35) : vec3(0.20, 0.45, 0.85);
    }
    if (uDebugMode == 3) return vec3(veinMask, clamp(thick * 25.0, 0.0, 1.0), uNorm);

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    // Deep glossy tropical Monstera green on top, lighter muted green below
    vec3 topCol  = vec3(0.032, 0.135, 0.042);
    vec3 botCol  = vec3(0.115, 0.235, 0.095);
    vec3 veinCol = vec3(0.145, 0.275, 0.088);
    vec3 petCol  = vec3(0.11, 0.24, 0.075);

    vec3 albedo = mix(botCol, topCol, step(0.0, side));
    albedo = mix(albedo, veinCol, veinMask * (side > 0.0 ? 0.35 : 0.55));
    albedo += micro * 0.015;
    if (part > 0.5) albedo = petCol + micro * 0.012;

    // Glossy waxy cuticle on top, satin-matte underside
    float rough = (side > 0.0) ? mix(0.18, 0.30, veinMask) : mix(0.52, 0.62, veinMask);
    if (part > 0.5) rough = 0.36;
    float F0 = (side > 0.0) ? 0.052 : 0.025;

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
    // Broad secondary sheen lobe on glossy adaxial surface
    if (side > 0.0 && part < 0.5) {
        float a2b = 0.42 * 0.42 * 0.42 * 0.42;
        float db = NoH * NoH * (a2b - 1.0) + 1.0;
        spec += vec3(0.28 * (a2b / (PI * db * db + 1e-5)) * F * NoL) * keyCol * sh;
    }

    vec3 diff = (albedo / PI) * (1.0 - F) * NoL * keyCol * sh;
    vec3 fill = (albedo / PI) * max(dot(Nf, fillDir), 0.0) * fillCol;

    // Restrained deep-green transmission (thick leathery leaf)
    vec3 sigma = vec3(28.0, 12.0, 56.0) * (part > 0.5 ? 6.0 : 1.0);
    float pathLen = thick / max(abs(dot(Nf, backDir)), 0.35);
    vec3 trans = exp(-sigma * pathLen);
    float backWrap = max(dot(-Nf, backDir), 0.0) * 0.72 + 0.18 * pow(max(dot(V, -backDir), 0.0), 3.0);
    float keyBackWrap = max(dot(-Nf, keyDir), 0.0) * 0.40;
    vec3 sss = mix(albedo, vec3(0.14, 0.36, 0.08), 0.35) * trans * (backCol * backWrap * 0.75 + keyCol * keyBackWrap * 0.30);
    sss *= mix(1.0, 0.38, veinMask);

    // Subtle sky Fresnel reflection on glossy top
    vec3 R = reflect(-V, Nf);
    float skyF = F0 + (1.0 - F0) * pow(1.0 - NoV, 5.0);
    vec3 envSpec = mix(vec3(0.05, 0.07, 0.06), vec3(0.24, 0.28, 0.26), smoothstep(-0.1, 0.7, R.y)) * skyF * (1.0 - rough) * 0.65;

    vec3 amb = albedo * mix(vec3(0.05, 0.07, 0.05), vec3(0.13, 0.16, 0.14), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + envSpec + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(0.60, 2.45, -1.68);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(0.0, -0.035, -0.24);
    float fov   = (uCamFov > 1.0) ? uCamFov : 39.0;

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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.88, -0.38, -1.08), vec3(0.88, 0.26, 0.98));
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
