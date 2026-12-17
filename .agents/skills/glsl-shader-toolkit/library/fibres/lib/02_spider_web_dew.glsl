#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-02-spider-web-dew
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 02 · spiderWebDew — Dew droplets on a tensioned orb-weaver spider web
// =============================================================================
// Physical & literature grounding:
//   - Architecture: 14 tensioned radial dragline spokes + 9 sagging catenary
//     viscid capture spiral turns on a gently wind-bowed orb plane, carrying
//     prolate dew beads attached directly to evaluated strand positions with
//     Plateau-Rayleigh spacing and size variation.
//   - Primary references:
//     * Zheng et al. (2010), "Directional water collection on wetted spider
//       silk", Nature 463 — spindle-knots & prolate droplet attachment.
//     * Vollrath & Porter (2006), "Spider silk as archetypal protein elastomer",
//       Soft Matter 2 — radial dragline vs compliant capture spiral mechanics.
//     * Marschner et al. (2003), ACM TOG — anisotropic cylindrical silk R/TT.
//     * Hecht (2017), "Optics" — Snell refraction (water n = 1.333) & Fresnel.
//
// Optical approximations (explicit):
//   - Silk strands are evaluated analytically on the gently bowed orb surface
//     (6-segment catenary spans) with energy-preserving sub-pixel coverage so
//     tensioned spokes and sagging spirals remain smooth and shimmer-free.
//   - Dew droplets use exact ray-ellipsoid intersection with Snell refraction
//     of the procedural dark bokeh backdrop, razor-sharp Fresnel specular, and
//     a focused opposite-rim internal lens caustic crescent.
//
// Documented entry points:
//   float webSurfaceZ(vec2 xy)
//   vec3  spokePoint(int i, float r, float seed)
//   vec3  catenaryPoint(int sec, int ring, float u, float seed, out vec3 tanDir)
//   bool  intersectDroplet(vec3 ro, vec3 rd, vec3 c, vec3 axis, float rEq, float rAx,
//                          out float tHit, out vec3 nHit)
//   vec3  shadeDroplet(vec3 p, vec3 N, vec3 V, LightRig rig)
//   vec3  shadeSilk(vec3 T, vec3 V, LightRig rig, bool isRadial)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit, 4=Custom),
//   uLightDir, uInternalLight (point-lamp accent), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Component ID, 3=Coverage/Optical)
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightPreset;
uniform vec3  uLightDir;
uniform float uInternalLight;
uniform float uExposure;
uniform int   uLightMask;
uniform float uSeed;
uniform int   uDebugMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;
const int   NUM_SPOKES = 14;
const int   NUM_RINGS  = 9;
const vec2  HUB_XY     = vec2(-0.04, 0.04);

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float webSurfaceZ(vec2 xy) {
    vec2 d = xy - HUB_XY;
    float r2 = dot(d, d);
    return -0.09 * r2 + 0.035 * d.x * d.y;
}

float spokeAngle(int idx, float seed) {
    int i = ((idx % NUM_SPOKES) + NUM_SPOKES) % NUM_SPOKES;
    float base = (float(i) / float(NUM_SPOKES)) * TAU;
    float jitter = (hash11(float(i) * 5.71 + seed * 13.3 + 2.1) - 0.5) * 0.11;
    return base + jitter;
}

float ringRadius(int k, float seed) {
    float fk = float(k) / float(NUM_RINGS - 1);
    float r = mix(0.14, 1.02, pow(fk, 1.18));
    return r + (hash11(float(k) * 7.13 + seed * 9.7) - 0.5) * 0.015;
}

vec3 spokePoint(int idx, float r, float seed) {
    float a = spokeAngle(idx, seed);
    vec2 xy = HUB_XY + vec2(cos(a), sin(a)) * r;
    return vec3(xy, webSurfaceZ(xy));
}

vec3 catenaryPoint(int sec, int k, float u, float seed, out vec3 tanDir) {
    float r0 = ringRadius(k, seed);
    float r1 = mix(r0, ringRadius(min(k + 1, NUM_RINGS - 1), seed), 0.14);
    vec3 a = spokePoint(sec, r0, seed);
    vec3 b = spokePoint(sec + 1, r1, seed);
    vec3 p = mix(a, b, u);
    vec3 dp = b - a;

    float span = length(b - a);
    float sagAmt = span * (0.15 + 0.05 * hash11(float(sec * 17 + k) + seed * 5.1));
    float sag = 4.0 * u * (1.0 - u) * sagAmt;
    float dsag = 4.0 * (1.0 - 2.0 * u) * sagAmt;

    p.y -= sag;
    dp.y -= dsag;
    tanDir = normalize(dp + vec3(1e-6));
    return p;
}

vec3 raySegClosest(vec3 ro, vec3 rd, vec3 a, vec3 b) {
    vec3 ab = b - a;
    vec3 ao = ro - a;
    float ab2 = dot(ab, ab);
    float rdab = dot(rd, ab);
    float rdao = dot(rd, ao);
    float abao = dot(ab, ao);
    float denom = max(ab2 - rdab * rdab, 1e-8);
    float u = clamp((abao - rdab * rdao) / denom, 0.0, 1.0);
    float t = max(u * rdab - rdao, 0.0);
    u = clamp((abao + t * rdab) / max(ab2, 1e-8), 0.0, 1.0);
    return vec3(length((ro + rd * t) - (a + ab * u)), t, u);
}

float silkCoverage(float dist, float rad, float pxWorld) {
    float halfW = max(rad, 0.55 * pxWorld);
    float edge = smoothstep(halfW + 0.65 * pxWorld, halfW - 0.65 * pxWorld, dist);
    float thin = clamp((2.0 * rad) / max(pxWorld, 1e-5), 0.0, 1.0);
    return edge * pow(thin, 0.75);
}

bool intersectDroplet(vec3 ro, vec3 rd, vec3 c, vec3 axis, float rEq, float rAx,
                      out float tHit, out vec3 nHit) {
    vec3 oc = ro - c;
    vec3 u = axis;
    vec3 v = normalize(abs(u.y) < 0.9 ? cross(u, vec3(0.0, 1.0, 0.0)) : cross(u, vec3(1.0, 0.0, 0.0)));
    vec3 w = cross(u, v);

    vec3 oL = vec3(dot(oc, u) / rAx, dot(oc, v) / rEq, dot(oc, w) / rEq);
    vec3 dL = vec3(dot(rd, u) / rAx, dot(rd, v) / rEq, dot(rd, w) / rEq);

    float A = dot(dL, dL);
    float B = dot(oL, dL);
    float C = dot(oL, oL) - 1.0;
    float disc = B * B - A * C;
    if (disc < 0.0) return false;
    float t = (-B - sqrt(disc)) / A;
    if (t < 0.01) return false;

    tHit = t;
    vec3 pL = oL + dL * t;
    vec3 nL = vec3(pL.x / rAx, pL.y / rEq, pL.z / rEq);
    nHit = normalize(u * nL.x + v * nL.y + w * nL.z);
    return true;
}

vec3 sampleBackdrop(vec3 rd) {
    vec2 p = rd.xy / max(abs(rd.z) + 0.35, 0.35);
    vec3 base = mix(vec3(0.010, 0.017, 0.019), vec3(0.026, 0.040, 0.036), clamp(rd.y * 0.8 + 0.5, 0.0, 1.0));
    for (int i = 0; i < 9; i++) {
        float fi = float(i);
        vec2 c = vec2(hash11(fi * 3.7 + 1.2) * 2.2 - 1.1, hash11(fi * 7.3 + 4.5) * 1.4 - 0.65);
        float r = 0.14 + 0.22 * hash11(fi * 11.1);
        float d = length(p - c);
        float bokeh = smoothstep(r, r * 0.25, d) * (0.045 + 0.04 * hash11(fi * 2.3));
        vec3 bCol = mix(vec3(0.22, 0.38, 0.30), vec3(0.45, 0.38, 0.20), hash11(fi * 5.9));
        base += bCol * bokeh;
    }
    return base;
}

struct LightRig {
    vec3 keyDir;  vec3 keyCol;
    vec3 fillDir; vec3 fillCol;
    vec3 rimDir;  vec3 rimCol;
};

LightRig getLightRig() {
    LightRig rig;
    float mKey  = ((uLightMask & 1) != 0) ? 1.0 : 0.0;
    float mFill = ((uLightMask & 2) != 0) ? 1.0 : 0.0;
    float mRim  = ((uLightMask & 4) != 0) ? 1.0 : 0.0;
    float accent = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        rig.keyDir  = normalize(vec3(0.40, 0.55, 0.73));
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.4 * mKey;
        rig.fillDir = normalize(vec3(-0.65, 0.30, 0.60));
        rig.fillCol = vec3(0.45, 0.62, 0.85) * 0.45 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        rig.keyDir  = normalize(vec3(0.95, 0.22, 0.20));
        rig.keyCol  = vec3(1.00, 0.90, 0.75) * 3.8 * mKey;
        rig.fillDir = normalize(vec3(-0.55, 0.35, 0.55));
        rig.fillCol = vec3(0.38, 0.55, 0.78) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(-0.85, 0.15, -0.45));
        rig.rimCol  = vec3(0.82, 0.92, 1.00) * 0.45 * mRim;
    } else if (uLightPreset == 3) {
        rig.keyDir  = normalize(vec3(-0.22, 0.32, -0.92));
        rig.keyCol  = vec3(1.00, 0.94, 0.82) * (3.4 + 1.2 * accent) * mKey;
        rig.fillDir = normalize(vec3(0.30, 0.40, 0.85));
        rig.fillCol = vec3(0.45, 0.60, 0.82) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(0.38, 0.28, -0.88));
        rig.rimCol  = vec3(0.90, 0.96, 1.00) * (1.4 + 0.7 * accent) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.45, 0.5, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.95, 0.88) * 3.6 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.35, 0.55));
        rig.fillCol = vec3(0.44, 0.60, 0.84) * 0.38 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.6, 0.30, -0.85));
        rig.rimCol  = vec3(0.95, 0.97, 1.00) * (1.2 * accent) * mRim;
    } else {
        rig.keyDir  = normalize(vec3(0.55, 0.48, 0.68));
        rig.keyCol  = vec3(1.00, 0.93, 0.82) * 3.4 * mKey;
        rig.fillDir = normalize(vec3(-0.68, 0.32, 0.58));
        rig.fillCol = vec3(0.42, 0.62, 0.86) * 0.40 * mFill;
        rig.rimDir  = normalize(vec3(-0.35, 0.38, -0.85));
        rig.rimCol  = vec3(0.94, 0.97, 1.00) * (2.4 + 1.0 * accent) * mRim;
    }
    return rig;
}

float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 shadeSilkLight(vec3 T, vec3 V, vec3 L, vec3 lCol, bool isRadial) {
    if (dot(lCol, lCol) < 1e-6) return vec3(0.0);
    float sI = clamp(dot(L, T), -1.0, 1.0);
    float sR = clamp(dot(V, T), -1.0, 1.0);
    float th = 0.5 * (asin(sI) + asin(sR));
    float td = 0.5 * (asin(sI) - asin(sR));
    vec3 Lp = L - T * sI;
    vec3 Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
    float chalf = sqrt(0.5 + 0.5 * cphi);
    float shalf = sqrt(0.5 - 0.5 * cphi);
    float cd = max(cos(td), 0.25);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = cI / (cd * cd);

    float F = 0.048 + 0.952 * pow(1.0 - cd * chalf, 5.0);
    float beta = isRadial ? 0.085 : 0.115;
    vec3 silkTint = isRadial ? vec3(0.95, 0.97, 1.00) : vec3(0.96, 0.95, 0.91);

    vec3 R  = vec3(F * 0.38 * chalf * gaussLobe(th, beta)) * norm;
    vec3 TT = (1.0 - F) * (1.0 - F) * silkTint * 0.48 * (exp(-6.0 * chalf * chalf) + pow(shalf, 12.0)) * gaussLobe(th, 0.7 * beta + 0.025) * norm;
    vec3 diff = silkTint * 0.06 * cI;
    return (R + TT + diff) * lCol;
}

vec3 shadeSilk(vec3 T, vec3 V, LightRig rig, bool isRadial) {
    return shadeSilkLight(T, V, rig.keyDir,  rig.keyCol,  isRadial)
         + shadeSilkLight(T, V, rig.fillDir, rig.fillCol, isRadial)
         + shadeSilkLight(T, V, rig.rimDir,  rig.rimCol,  isRadial);
}

// Crystal-clear water droplet optics (IOR = 1.333)
vec3 shadeDroplet(vec3 p, vec3 N, vec3 V, LightRig rig) {
    float nv = max(dot(N, V), 0.001);
    float F = 0.02 + 0.98 * pow(1.0 - nv, 5.0);

    vec3 rIn = refract(-V, N, 1.0 / 1.333);
    vec3 rOut = normalize(mix(-V, -N, 0.85) + rIn * 0.35);
    vec3 refrBg = sampleBackdrop(rOut) * vec3(0.84, 0.96, 1.00) * 1.10;
    float limbDark = smoothstep(0.02, 0.45, nv);
    refrBg *= mix(0.25, 1.0, limbDark);
    vec3 reflBg = sampleBackdrop(reflect(-V, N)) * 1.35;

    vec3 col = mix(refrBg, reflBg, F);

    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.0);
        float spec = pow(nh, 420.0) * 5.2 + pow(nh, 55.0) * 0.07;

        float backFace = max(dot(N, -L), 0.0);
        float rimMask = pow(1.0 - nv, 2.2);
        float fwd = pow(max(dot(-V, L), 0.0), 1.8) * 0.85 + 0.15;
        float caustic = pow(backFace, 6.8) * (0.22 + 1.65 * rimMask) * fwd;

        vec3 causticCol = vec3(1.06, 1.00, 0.90) * caustic * 0.88;
        col += (vec3(spec) * (0.35 + 0.65 * F) + causticCol * (1.0 - F)) * lc;
    }
    return col;
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);
    vec3 ro = uCamPos;
    vec3 fw = normalize(uCamTarget - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 36.0);
    float fLen = 0.5 / tan(0.5 * fovRad);
    vec3 rd = normalize(fw * fLen + rt * uv.x + up * uv.y);
    float pxScale = (2.0 * tan(0.5 * fovRad)) / max(uResolution.y, 1.0);

    LightRig rig = getLightRig();
    vec3 bg = sampleBackdrop(rd);

    float tPlane = (0.0 - ro.z) / (abs(rd.z) > 1e-4 ? rd.z : 1e-4);
    vec3 pApprox = ro + rd * clamp(tPlane, 0.1, 8.0);
    for (int it = 0; it < 2; it++) {
        float fz = pApprox.z - webSurfaceZ(pApprox.xy);
        tPlane -= fz / (abs(rd.z) > 1e-3 ? rd.z : 1e-3);
        pApprox = ro + rd * clamp(tPlane, 0.1, 8.0);
    }

    vec2 rel = pApprox.xy - HUB_XY;
    float rApprox = length(rel);
    float angApprox = mod(atan(rel.y, rel.x) + TAU, TAU);

    int secEst = int(floor(angApprox / TAU * float(NUM_SPOKES)));
    float kEstF = pow(clamp((rApprox - 0.14) / 0.88, 0.0, 1.0), 1.0 / 1.18) * float(NUM_RINGS - 1);
    int kEst = int(floor(kEstF + 0.5));

    vec3 V = -rd;
    vec3 silkAccum = vec3(0.0);
    float silkAlpha = 0.0;
    float bestT = 1e5;
    vec3 bestTan = vec3(0.0);
    float bestId = 0.0;

    if (tPlane > 0.05 && rApprox < 1.35) {
        // 1. Tensioned radial spokes
        for (int ds = -1; ds <= 1; ds++) {
            int sIdx = ((secEst + ds) % NUM_SPOKES + NUM_SPOKES) % NUM_SPOKES;
            vec3 p0 = spokePoint(sIdx, 0.0, uSeed);
            vec3 p1 = spokePoint(sIdx, 0.58, uSeed);
            vec3 p2 = spokePoint(sIdx, 1.18, uSeed);

            vec3 rA = raySegClosest(ro, rd, p0, p1);
            vec3 rB = raySegClosest(ro, rd, p1, p2);
            vec3 rBest = (rA.x < rB.x) ? rA : rB;
            vec3 tDir  = (rA.x < rB.x) ? normalize(p1 - p0) : normalize(p2 - p1);

            float rad = 0.0014;
            float cov = silkCoverage(rBest.x, rad, rBest.y * pxScale);
            if (cov > 0.004) {
                vec3 sc = shadeSilk(tDir, V, rig, true);
                silkAccum += sc * cov * (1.0 - silkAlpha);
                silkAlpha = clamp(silkAlpha + cov * (1.0 - silkAlpha), 0.0, 1.0);
                if (rBest.y < bestT && cov > 0.15) {
                    bestT = rBest.y;
                    bestTan = tDir;
                    bestId = 0.18;
                }
            }
        }

        // 2. Smooth 6-segment sagging catenary capture spirals + attached dew beads
        float bestDropT = 1e5;
        vec3  bestDropN = vec3(0.0);
        vec3  bestDropP = vec3(0.0);
        bool  hitDrop = false;

        for (int dk = -1; dk <= 1; dk++) {
            int k = kEst + dk;
            if (k < 0 || k >= NUM_RINGS) continue;
            for (int ds = -1; ds <= 1; ds++) {
                int sec = ((secEst + ds) % NUM_SPOKES + NUM_SPOKES) % NUM_SPOKES;

                vec3 sBest = vec3(1e5, 1e5, 0.0);
                vec3 sTan = vec3(1.0, 0.0, 0.0);
                vec3 tPrev;
                vec3 cPrev = catenaryPoint(sec, k, 0.0, uSeed, tPrev);
                for (int sg = 1; sg <= 6; sg++) {
                    float u1 = float(sg) / 6.0;
                    vec3 tCur;
                    vec3 cCur = catenaryPoint(sec, k, u1, uSeed, tCur);
                    vec3 res = raySegClosest(ro, rd, cPrev, cCur);
                    if (res.x < sBest.x) {
                        sBest = res;
                        sTan = normalize(mix(tPrev, tCur, res.z));
                    }
                    cPrev = cCur; tPrev = tCur;
                }

                float rad = 0.00095;
                float cov = silkCoverage(sBest.x, rad, sBest.y * pxScale);
                if (cov > 0.004) {
                    vec3 sc = shadeSilk(sTan, V, rig, false);
                    silkAccum += sc * cov * (1.0 - silkAlpha);
                    silkAlpha = clamp(silkAlpha + cov * (1.0 - silkAlpha), 0.0, 1.0);
                    if (sBest.y < bestT && cov > 0.15) {
                        bestT = sBest.y;
                        bestTan = sTan;
                        bestId = 0.45;
                    }
                }

                for (int b = 0; b < 3; b++) {
                    float hKey = float(sec * 31 + k * 7 + b * 3) + uSeed * 11.7;
                    if (hash11(hKey + 0.5) > 0.62) continue;
                    float uDrop = clamp((float(b) + 0.5) / 3.0 + (hash11(hKey + 3.1) - 0.5) * 0.24, 0.08, 0.92);
                    vec3 dTan;
                    vec3 dPos = catenaryPoint(sec, k, uDrop, uSeed, dTan);
                    float sizeRnd = hash11(hKey + 9.3);
                    float rEq = mix(0.007, 0.025, pow(sizeRnd, 2.2)) * mix(0.65, 1.15, float(k) / float(NUM_RINGS));
                    dPos.y -= rEq * 0.20;
                    float rAx = rEq * 1.18;

                    float tD; vec3 nD;
                    if (intersectDroplet(ro, rd, dPos, dTan, rEq, rAx, tD, nD)) {
                        if (tD < bestDropT) {
                            bestDropT = tD;
                            bestDropN = nD;
                            bestDropP = ro + rd * tD;
                            hitDrop = true;
                        }
                    }
                }
            }
        }

        if (rApprox < 0.16) {
            vec3 hubCenter = vec3(HUB_XY, webSurfaceZ(HUB_XY));
            float tH; vec3 nH;
            if (intersectDroplet(ro, rd, hubCenter, vec3(0.0, 1.0, 0.0), 0.015, 0.015, tH, nH)) {
                if (tH < bestDropT) {
                    bestDropT = tH; bestDropN = nH; bestDropP = ro + rd * tH; hitDrop = true;
                }
            }
        }

        vec3 col = bg * (1.0 - silkAlpha) + silkAccum;
        if (hitDrop) {
            vec3 dropCol = shadeDroplet(bestDropP, bestDropN, V, rig);
            float rimAA = smoothstep(0.0, 0.14, abs(dot(bestDropN, V)));
            col = mix(col, dropCol, mix(0.65, 1.0, rimAA));
            bestT = min(bestT, bestDropT);
            bestTan = bestDropN;
            bestId = 0.82;
        }

        if (uDebugMode == 1) {
            fragColor = vec4(bestT < 1e4 ? bestTan * 0.5 + 0.5 : vec3(0.04), 1.0);
            return;
        } else if (uDebugMode == 2) {
            vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
            fragColor = vec4(idCol, 1.0);
            return;
        } else if (uDebugMode == 3) {
            fragColor = vec4(vec3(silkAlpha, hitDrop ? 0.85 : 0.0, hitDrop ? 0.95 : silkAlpha * 0.4), 1.0);
            return;
        }

        float expScale = uExposure > 0.05 ? uExposure : 1.0;
        col = acesToneMap(max(col * expScale, 0.0));
        col = pow(col, vec3(1.0 / 2.2));
        fragColor = vec4(col, 1.0);
        return;
    }

    if (uDebugMode > 0) {
        fragColor = vec4(0.04, 0.04, 0.05, 1.0);
        return;
    }
    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    vec3 finalBg = pow(acesToneMap(max(bg * expScale, 0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(finalBg, 1.0);
}
