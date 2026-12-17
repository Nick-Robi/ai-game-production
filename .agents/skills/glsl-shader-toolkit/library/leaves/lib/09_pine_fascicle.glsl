#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-leaves-lib-09-pine-fascicle
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 09 · pine_fascicle — Pinus 5-needle fascicle bound in a papery basal sheath
// =============================================================================
// Botanical structure:
//   - Five slender, gracefully curved, tapered pine needles of distinct length
//     and individual bend/splay, emerging tightly bundled from a common papery
//     brown-tan fascicle sheath (bract scales) at the base.
//   - Piecewise approximation of five curved needle axes
//     (four tapered capsule segments per needle, with
//     non-intersecting splayed trajectories).
//   - Subtle triangular-rounded cross-section (flat adaxial facet with pale
//     stomatal lines vs darker rounded abaxial pine-green back) and sharp
//     tapered apical points.
//   - Layered papery bract rings on the basal sheath + woody dwarf-shoot stub.
//
// Documented entry points:
//   vec3  evalNeedlePos(int id, float s)
//   float sdCapsule3D(vec3 p, vec3 a, vec3 b, float ra, float rb, out float tSeg)
//   void  evalFascicle(vec3 p, out float dTotal, out float part, out vec4 attr)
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

// Quadratic Bezier evaluation for each of the 5 pine needles (originating inside sheath at y = -0.78)
vec3 evalNeedlePos(int id, float s) {
    // Base tight bundle ring (radius 0.016 inside sheath), mid control, splayed tip with distinct length & bend
    vec3 p0, p1, p2;
    if (id == 0) {
        p0 = vec3( 0.000, -0.78,  0.010);
        p1 = vec3(-0.04,  -0.02,  0.08);
        p2 = vec3(-0.14,   0.82,  0.22);
    } else if (id == 1) {
        p0 = vec3( 0.015, -0.78,  0.005);
        p1 = vec3( 0.14,  -0.06,  0.06);
        p2 = vec3( 0.42,   0.64,  0.14);
    } else if (id == 2) {
        p0 = vec3(-0.015, -0.78,  0.004);
        p1 = vec3(-0.18,  -0.05,  0.02);
        p2 = vec3(-0.48,   0.58, -0.04);
    } else if (id == 3) {
        p0 = vec3( 0.010, -0.78, -0.014);
        p1 = vec3( 0.09,  -0.08, -0.14);
        p2 = vec3( 0.28,   0.48, -0.34);
    } else {
        p0 = vec3(-0.010, -0.78, -0.014);
        p1 = vec3(-0.11,  -0.04, -0.11);
        p2 = vec3(-0.30,   0.70, -0.26);
    }
    float u = 1.0 - s;
    vec3 curve = u * u * p0 + 2.0 * u * s * p1 + s * s * p2;
    // Keep the bundle inside the sheath until its open lip.
    curve.xz = mix(p0.xz, curve.xz, smoothstep(0.15, 0.62, s));
    return curve;
}

float sdCapsule3D(vec3 p, vec3 a, vec3 b, float ra, float rb, out float tSeg) {
    vec3 pa = p - a, ba = b - a;
    tSeg = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * tSeg) - mix(ra, rb, tSeg);
}

// Returns total distance, partID (0..4 = needle index, 5 = papery sheath, 6 = woody stub)
// attr = vec4(sAlongNeedle, stomatalMask, radius, needleIdNorm)
void evalFascicle(vec3 p, out float dTotal, out float part, out vec4 attr) {
    float dNeedles = 1e5;
    float bestS = 0.0;
    float bestRad = 0.018;
    float bestId = 0.0;
    float bestStomata = 0.0;

    // 5 tapered needles, each evaluated as 4 analytic capsule segments along its quadratic Bezier
    for (int id = 0; id < 5; id++) {
        float baseR = 0.0175;
        vec3 prev = evalNeedlePos(id, 0.0);
        for (int seg = 1; seg <= 4; seg++) {
            float s0 = float(seg - 1) * 0.25;
            float s1 = float(seg) * 0.25;
            vec3 cur = evalNeedlePos(id, s1);
            // Smooth taper to sharp needle tip
            float r0 = baseR * mix(1.0, 0.14, pow(s0, 1.65));
            float r1 = baseR * mix(1.0, 0.14, pow(s1, 1.65));
            if (seg == 4) r1 = 0.0022;
            float ts;
            float dSeg = sdCapsule3D(p, prev, cur, r0, r1, ts);
            if (dSeg < dNeedles) {
                dNeedles = dSeg;
                bestS = mix(s0, s1, ts);
                bestRad = mix(r0, r1, ts);
                bestId = float(id);
                // Adaxial (inner-facing toward bundle axis) stomatal bands
                vec3 posOn = mix(prev, cur, ts);
                vec2 toAxis = normalize(-posOn.xz + vec2(1e-5));
                vec2 toP = normalize(p.xz - posOn.xz + vec2(1e-5));
                float innerFace = smoothstep(0.15, 0.65, dot(toAxis, toP));
                float lines = 0.5 + 0.5 * sin(dot(toP, vec2(-toAxis.y, toAxis.x)) * 28.0);
                bestStomata = innerFace * (0.45 + 0.55 * lines);
            }
            prev = cur;
        }
    }

    // Basal papery fascicle sheath wrapping the needle bases (y in [-0.82, -0.52])
    float yc = clamp(p.y, -0.82, -0.52);
    float sy = clamp((yc + 0.82) / 0.30, 0.0, 1.0);
    // Layered papery bract scale ridges along sheath
    float scales = 0.0035 * fract(sy * 5.5) * smoothstep(0.0, 0.15, sy) * smoothstep(-1.0, -0.85, -(sy));
    float sheathR = mix(0.044, 0.031, sy) + scales;
    // Slight conical flare at very top rim of sheath where needles exit
    sheathR += 0.004 * smoothstep(0.82, 1.0, sy);
    float dSheath = length(vec2(length(p.xz) - 0.0, p.y - yc)) - sheathR;
    // Carve slight lip at top so needles emerge cleanly from inside sheath
    dSheath = max(dSheath, p.y - (-0.515));

    // Short woody dwarf-shoot stub at bottom of sheath (y in [-0.94, -0.79])
    float yw = clamp(p.y, -0.94, -0.79);
    float dWood = length(p - vec3(0.0, yw, 0.0)) - mix(0.036, 0.045, (yw + 0.94) / 0.15);

    dTotal = smin(dNeedles, dSheath, 0.006);
    dTotal = smin(dTotal, dWood, 0.008);

    part = bestId;
    if (dSheath < dNeedles && dSheath <= dWood) part = 5.0;
    else if (dWood < dNeedles && dWood < dSheath) part = 6.0;

    attr = vec4(bestS, bestStomata, bestRad * 2.0, bestId / 4.0);
}

vec3 leafNormal(vec3 p, float eps) {
    float d0, d1, d2, d3, pt;
    vec4 a;
    vec2 e = vec2(eps, -eps);
    evalFascicle(p + e.xyy, d0, pt, a);
    evalFascicle(p + e.yyx, d1, pt, a);
    evalFascicle(p + e.yxy, d2, pt, a);
    evalFascicle(p + e.xxx, d3, pt, a);
    return normalize(e.xyy * d0 + e.yyx * d1 + e.yxy * d2 + e.xxx * d3);
}

float softShadow(vec3 ro, vec3 rd, float mint, float maxt) {
    float res = 1.0;
    float t = mint;
    float h, pt;
    vec4 a;
    for (int i = 0; i < 18; i++) {
        evalFascicle(ro + rd * t, h, pt, a);
        if (h < 0.0005) return 0.0;
        res = min(res, 12.0 * h / t);
        t += clamp(h, 0.006, 0.07);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

vec3 aces(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void getLighting(out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 backDir, out vec3 backCol, out vec3 bgTop, out vec3 bgBot) {
    bgTop = vec3(0.10, 0.115, 0.11);
    bgBot = vec3(0.038, 0.044, 0.042);
    if (uLightPreset == 1) {
        keyDir  = normalize(vec3(-0.15, -0.35, -0.92));
        keyCol  = vec3(3.6, 3.3, 2.7);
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
        keyDir  = normalize(vec3(0.58, 0.68, 0.45));
        keyCol  = vec3(2.6, 2.48, 2.24);
        fillDir = normalize(vec3(-0.74, 0.42, 0.52));
        fillCol = vec3(0.50, 0.58, 0.64);
        backDir = normalize(vec3(-0.22, -0.25, -0.94));
        backCol = vec3(1.55, 1.48, 1.18);
    }
}

vec3 shadeLeaf(vec3 ro, vec3 rd, float t, float part, vec4 attr, float pxScale) {
    vec3 p = ro + rd * t;
    float eps = clamp(t * pxScale * 0.70, 0.0004, 0.0022);
    vec3 N = leafNormal(p, eps);
    vec3 V = -rd;
    vec3 Nf = faceforward(N, rd, N);

    float sAlong = attr.x;
    float stomata = attr.y;
    float thick = attr.z;
    float idNorm = attr.w;

    float detailFade = clamp(1.0 - pxScale * t * 180.0, 0.0, 1.0);
    float micro = (vnoise(vec2(p.x * 60.0, p.y * 85.0)) - 0.5) * detailFade;

    if (uDebugMode == 1) return Nf * 0.5 + 0.5;
    if (uDebugMode == 2) {
        if (part > 5.5) return vec3(0.45, 0.28, 0.16);
        if (part > 4.5) return vec3(0.85, 0.64, 0.34);
        // Distinct color per individual needle (0..4)
        return 0.5 + 0.42 * cos(vec3(0.0, 2.1, 4.2) + part * 1.25);
    }
    if (uDebugMode == 3) return vec3(stomata, sAlong, clamp(thick * 25.0, 0.0, 1.0));

    vec3 keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot;
    getLighting(keyDir, keyCol, fillDir, fillCol, backDir, backCol, bgTop, bgBot);

    vec3 albedo;
    float rough;
    float F0 = 0.036;
    if (part > 5.5) {
        // Woody dwarf-shoot stub
        albedo = vec3(0.18, 0.12, 0.075) + micro * 0.03;
        rough = 0.82;
        F0 = 0.02;
    } else if (part > 4.5) {
        // Papery dry tan-cinnamon fascicle sheath with darker band rings
        float band = fract((p.y + 0.82) / 0.30 * 5.5);
        albedo = mix(vec3(0.32, 0.22, 0.12), vec3(0.48, 0.36, 0.21), smoothstep(0.1, 0.7, band)) + micro * 0.03;
        rough = 0.72;
        F0 = 0.024;
    } else {
        // Deep conifer pine-needle green, slight per-needle hue shift, pale waxy stomatal lines on inner face, slightly paler tip
        vec3 baseGreen = mix(vec3(0.045, 0.155, 0.055), vec3(0.062, 0.185, 0.068), idNorm);
        vec3 tipCol    = vec3(0.14, 0.24, 0.08);
        vec3 stomCol   = vec3(0.28, 0.38, 0.30);
        albedo = mix(baseGreen, tipCol, smoothstep(0.86, 1.0, sAlong));
        albedo = mix(albedo, stomCol, stomata * 0.42);
        albedo += micro * 0.015;
        rough = mix(0.26, 0.44, stomata);
    }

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

    // Subtle rim/needle-edge transmission under backlight
    vec3 sss = vec3(0.0);
    if (part < 4.5) {
        vec3 sigma = vec3(28.0, 12.0, 52.0);
        vec3 trans = exp(-sigma * thick);
        float rim = pow(1.0 - NoV, 2.2) * 0.65 + max(dot(-Nf, backDir), 0.0) * 0.45;
        sss = vec3(0.16, 0.34, 0.09) * trans * backCol * rim * 0.55;
    }

    vec3 amb = albedo * mix(vec3(0.05, 0.065, 0.055), vec3(0.14, 0.16, 0.15), Nf.y * 0.5 + 0.5);
    return amb + diff + spec + fill + sss;
}

void main() {
    vec2 res = (uResolution.x > 1.0 && uResolution.y > 1.0) ? uResolution : vec2(960.0, 720.0);
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 camPos = (length(uCamPos) > 0.001) ? uCamPos : vec3(0.12, 0.08, 3.14);
    vec3 camTar = (length(uCamPos) > 0.001) ? uCamTarget : vec3(-0.02, -0.08, 0.0);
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

    vec2 box = boxIntersect(camPos, rd, vec3(-0.56, -0.98, -0.42), vec3(0.50, 0.90, 0.30));
    if (box.y > max(box.x, 0.0)) {
        float t = max(box.x, 0.001);
        float tMax = box.y;
        float prevT = t;
        vec4 attr = vec4(0.0);
        float dHit = 1e5, part = 0.0;
        bool found = false;

        for (int i = 0; i < 84; i++) {
            evalFascicle(camPos + rd * t, dHit, part, attr);
            if (dHit < 0.00045) { found = true; break; }
            prevT = t;
            t += max(dHit, 0.002);
            if (t > tMax) break;
        }
        if (found) {
            if (dHit < 0.0) {
                float lo = prevT, hi = t;
                for (int j = 0; j < 5; j++) {
                    float mid = 0.5 * (lo + hi);
                    float dm, pm; vec4 ma;
                    evalFascicle(camPos + rd * mid, dm, pm, ma);
                    if (dm < 0.0) hi = mid; else lo = mid;
                }
                t = 0.5 * (lo + hi);
                evalFascicle(camPos + rd * t, dHit, part, attr);
            }
            col = shadeLeaf(camPos, rd, t, part, attr, pxScale);
        }
    }

    if (uDebugMode == 0) {
        float expMul = (uExposure > 0.001) ? uExposure : 1.0;
        col = pow(aces(col * expMul), vec3(1.0 / 2.2));
    }
    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
