#version 300 es
// Fingernail plate, lunula, eponychium cuticle, and fingertip skin specimen.
// WebGL2 / GLSL ES 3.00 standalone procedural study.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265;
const float FAR = 18.0;

const float MAT_SKIN = 1.0;
const float MAT_NAIL = 2.0;
const float MAT_CUTICLE = 3.0;

// --- Math & Hash Utilities (NaN-proof) ---

float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
float safePow(float x, float y) { return pow(max(x, 1e-6), y); }

vec3 safeNorm(vec3 v) {
    return v * inversesqrt(max(dot(v, v), 1e-12));
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.52;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = rot * p * 2.04 + vec2(11.3, 7.1);
        a *= 0.48;
    }
    return v;
}

float phaseNoise(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0 - 0.5;
}

float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// --- Anatomical Geometry Helpers ---

// Subtle flexion driven by uOpen (0..1)
vec3 applyFlex(vec3 p) {
    float flex = sat(uOpen) * 0.14;
    if (flex < 1e-4) return p;
    float s = max(p.z + 0.45, 0.0);
    float bend = flex * s * s * 0.25;
    p.y += bend;
    return p;
}

// Nail plate half-width as a function of z (proximal -0.34 to distal +0.84)
float nailHalfWidth(float z) {
    float t = sat((z + 0.36) / 1.22);
    return 0.305 + 0.032 * sin(t * PI * 0.85) - 0.018 * t * t;
}

// Proximal cuticle arc z0(x): natural U-curve at the base of the nail
float cuticleArcZ(float x) {
    float xn = clamp(x / 0.33, -1.3, 1.3);
    return -0.33 + 0.135 * xn * xn + 0.028 * xn * xn * xn * xn;
}

// Distal free-edge contour z1(x): rounded natural fingertip nail shape
float freeEdgeArcZ(float x) {
    float xn = clamp(x / 0.335, -1.3, 1.3);
    return 0.835 - 0.145 * xn * xn - 0.065 * pow(max(abs(xn), 1e-4), 3.6);
}

// Onychodermal detachment line (where nail bed ends and free edge begins)
float detachArcZ(float x) {
    float xn = clamp(x / 0.33, -1.3, 1.3);
    return 0.625 - 0.120 * xn * xn - 0.030 * xn * xn * xn * xn;
}

// Dorsal nail plate surface height y(x, z): transverse C-arch + natural distal slope
float nailTopY(float x, float z) {
    float xn = x / max(nailHalfWidth(z), 0.15);
    float cArch = -0.112 * xn * xn - 0.016 * xn * xn * xn * xn;
    float zn = clamp((z + 0.33) / 1.16, 0.0, 1.0);
    float spineY = mix(0.576, 0.506, zn) + 0.020 * sin(zn * PI);
    return spineY + cArch;
}

// 2D signed distance to the nail plate planform in (x, z)
float nailPlanformSD(vec2 xz) {
    float hw = nailHalfWidth(xz.y);
    float dx = abs(xz.x) - hw;
    float dProx = cuticleArcZ(xz.x) - xz.y;
    float dDist = xz.y - freeEdgeArcZ(xz.x);
    // Smooth corners at proximal and distal lateral junctions
    float dEnds = smax(dProx, dDist, 0.03);
    return smax(dx, dEnds, 0.055);
}

// True 3D keratin nail plate SDF (curved shell with finite thickness, micro-ridges & free-edge bevel)
float sdNailPlate(vec3 p, float dBest) {
    // Exact conservative AABB lower-bound prune (strictly <= true SDF, zero shadow discontinuities)
    vec3 boxQ = abs(p - vec3(0.0, 0.45, 0.25)) - vec3(0.42, 0.24, 0.68);
    float lb = length(max(boxQ, 0.0)) + min(max(boxQ.x, max(boxQ.y, boxQ.z)), 0.0);
    if (lb >= dBest) return dBest;

    float planSD = nailPlanformSD(p.xz);
    float topY = nailTopY(p.x, p.z);

    // Subtle 3D longitudinal keratin ridges on the dorsal surface
    float ridgeMask = smoothstep(0.02, -0.06, planSD) * smoothstep(-0.32, -0.12, p.z);
    float ridge = (0.0014 * sin(p.x * 165.0 + 0.6 * sin(p.z * 7.0))
                 + 0.0008 * sin(p.x * 290.0 - 0.4 * p.z)) * ridgeMask;

    // Nail thickness: slightly thinner at cuticle root, robust at free edge
    float tZ = sat((p.z + 0.34) / 1.15);
    float thick = mix(0.020, 0.031, tZ);
    float midY = topY + ridge - 0.5 * thick;
    float halfT = 0.5 * thick;

    // Vertical shell distance corrected gently for transverse C-arch slope
    float slopeX = -0.30 * p.x / max(sq(nailHalfWidth(p.z)), 0.05);
    float gradScale = inversesqrt(1.0 + slopeX * slopeX);
    float dy = (abs(p.y - midY) - halfT) * gradScale;

    // Beveled free edge & lateral edges
    float edgeR = mix(0.006, 0.011, smoothstep(0.50, 0.78, p.z));
    vec2 w = vec2(planSD + edgeR, dy + edgeR * 0.45);
    float d = length(max(w, 0.0)) + min(max(w.x, w.y), 0.0) - edgeR;
    return d;
}

// Overlapping eponychium cuticle lip & proximal collar ridge
float sdCuticleLip(vec3 p, float dBest) {
    // Exact conservative AABB prune with smin blend margin (0.016)
    vec3 boxQ = abs(p - vec3(0.0, 0.49, -0.25)) - vec3(0.42, 0.20, 0.26);
    float lb = length(max(boxQ, 0.0)) + min(max(boxQ.x, max(boxQ.y, boxQ.z)), 0.0);
    if (lb >= dBest + 0.020) return dBest + 0.020;

    float hw = nailHalfWidth(p.z) + 0.025;
    float zArc = cuticleArcZ(p.x) + 0.016;
    // Slight organic micro-irregularity along the cuticle rim
    float irreg = 0.006 * sin(p.x * 34.0) + 0.004 * cos(p.x * 71.0 + 1.2);
    float dz = p.z - (zArc + irreg);

    // Lip hugs the nail top surface and overlaps it by ~0.035 distally
    float baseY = nailTopY(p.x, p.z) + 0.005;
    // Thin tapered crescent ribbon sitting right on the nail root
    float widthMask = abs(p.x) - hw;
    float lipLen = abs(dz + 0.022) - 0.038;
    float lipH = abs(p.y - (baseY + 0.008 * smoothstep(0.02, -0.04, dz))) - 0.013;

    // Taper thickness smoothly to a delicate edge distally
    float dTube = max(lipLen * 0.85, lipH);
    dTube = smax(dTube, widthMask, 0.025);
    // Round the cuticle collar softly
    return dTube - 0.005;
}

// Distal fingertip phalanx SDF with recessed nail bed, lateral folds, and flattened ventral pad
float sdFingerBody(vec3 p) {
    // Distal phalanx spine from proximal specimen cut (z = -1.10) to fingertip pad (z = +0.70)
    float z = p.z;
    float zClamped = clamp(z, -1.08, 0.68);

    // Taper width & height gently toward the rounded fingertip
    float tTip = sat((zClamped + 1.08) / 1.76);
    float rx = mix(0.470, 0.380, smoothstep(0.30, 1.0, tTip));
    float ry = mix(0.305, 0.252, smoothstep(0.40, 1.0, tTip));

    // Gentle dorsal-ventral profile: aligned with the nail plate spine
    float centerY = 0.295 - 0.038 * smoothstep(0.30, 1.0, tTip)
                  + 0.014 * exp(-sq((z + 0.44) / 0.24));

    vec3 q = p - vec3(0.0, centerY, zClamped);

    // Asymmetric cross-section: fuller palmar pad below, gently domed dorsum above
    float padFull = p.y < centerY ? 1.06 : 0.96;
    vec3 r = vec3(rx, ry * padFull, 0.300);
    float dFinger = (length(q / r) - 1.0) * min(r.x, min(r.y, r.z));

    // Cleanly rounded proximal specimen termination at z = -1.12
    float dCut = -1.12 - p.z;
    dFinger = smax(dFinger, dCut, 0.085);

    // Soft tissue contact flattening where the ventral finger pad rests on the bench (y = 0)
    float dBenchFlat = -p.y;
    dFinger = smax(dFinger, dBenchFlat, 0.036);

    // --- Real 3D Meso-Features on Finger Skin ---
    // 1. Proximal nail fold mound just behind the cuticle
    float zArc = cuticleArcZ(p.x);
    float proxMound = 0.018 * exp(-sq((p.z - (zArc - 0.08)) / 0.11))
                    * smoothstep(0.42, 0.20, abs(p.x))
                    * smoothstep(0.28, 0.46, p.y);
    dFinger -= proxMound;

    // 2. Lateral nail folds (paronychium): raised skin walls hugging left & right nail margins
    float hw = nailHalfWidth(p.z);
    float latDist = abs(abs(p.x) - (hw + 0.034));
    float latZMask = smoothstep(-0.42, -0.20, p.z) * smoothstep(0.64, 0.42, p.z);
    float latFold = 0.022 * exp(-sq(latDist / 0.052)) * latZMask * smoothstep(0.24, 0.42, p.y);
    dFinger -= latFold;

    // 3. Recessed nail bed trough & subungual hyponychium clearance under the free edge
    // Smoothly blended in both planSD and p.y so there is zero SDF discontinuity for softShadow
    float planSD = nailPlanformSD(p.xz);
    float bedMask = smoothstep(0.028, -0.024, planSD) * smoothstep(0.18, 0.30, p.y);
    if (bedMask > 0.0001) {
        float nailBottom = nailTopY(p.x, p.z) - 0.024;
        // Under the distal free edge (past detachArcZ), drop the fingertip pad away to form
        // a genuine 3D subungual air gap & hyponychium overhang!
        float freeMask = smoothstep(detachArcZ(p.x) - 0.04, detachArcZ(p.x) + 0.10, p.z);
        float recessY = nailBottom - 0.006 - 0.068 * freeMask;
        float dCarved = smax(dFinger, p.y - recessY, 0.020);
        dFinger = mix(dFinger, dCarved, bedMask);
    }

    // 4. Subtle dorsal skin creases proximally (distal interphalangeal joint folds)
    if (p.z < -0.52 && p.y > 0.34) {
        float crease1 = exp(-sq((p.z + 0.72 - 0.05 * sq(p.x / 0.4)) / 0.028));
        float crease2 = exp(-sq((p.z + 0.85 - 0.04 * sq(p.x / 0.4)) / 0.024));
        float dorsalMask = smoothstep(0.42, 0.14, abs(p.x)) * smoothstep(0.36, 0.52, p.y);
        dFinger += (0.007 * crease1 + 0.005 * crease2) * dorsalMask;
    }

    return dFinger;
}

// Distance-only SDF for fast raymarching, shadows, and AO
float mapDist(vec3 pWorld) {
    vec3 p = applyFlex(pWorld);
    float dFinger = sdFingerBody(p);
    float dCuticle = sdCuticleLip(p, dFinger);
    // Smoothly blend the cuticle lip onto the proximal nail fold
    float dSkinAll = smin(dFinger, dCuticle, 0.016);
    float dNail = sdNailPlate(p, dSkinAll);
    return min(dSkinAll, dNail);
}

// Material classification evaluated once at the hit point
float mapMat(vec3 pWorld) {
    vec3 p = applyFlex(pWorld);
    float dFinger = sdFingerBody(p);
    float dCuticle = sdCuticleLip(p, 1e3);
    float dNail = sdNailPlate(p, 1e3);
    float dSkinAll = smin(dFinger, dCuticle, 0.016);
    if (dNail <= dSkinAll + 0.0012) return MAT_NAIL;
    if (dCuticle < dFinger + 0.012 && p.z > cuticleArcZ(p.x) - 0.075 && p.z < cuticleArcZ(p.x) + 0.055) {
        return MAT_CUTICLE;
    }
    return MAT_SKIN;
}

// --- Raymarching, Normals, Shadows, AO ---

vec3 calcNormal(vec3 p) {
    const vec2 e = vec2(0.0009, -0.0009);
    return safeNorm(
        e.xyy * mapDist(p + e.xyy) +
        e.yyx * mapDist(p + e.yyx) +
        e.yxy * mapDist(p + e.yxy) +
        e.xxx * mapDist(p + e.xxx)
    );
}

float traceSpecimen(vec3 ro, vec3 rd, float tMax) {
    // Bounding sphere quick-reject around specimen centered at (0, 0.35, -0.10), radius 1.45
    vec3 oc = ro - vec3(0.0, 0.35, -0.10);
    float b = dot(oc, rd);
    float c = dot(oc, oc) - 1.45 * 1.45;
    float disc = b * b - c;
    if (disc < 0.0) return -1.0;
    float sqD = sqrt(max(disc, 0.0));
    float t = max(0.002, -b - sqD);
    float tEnd = min(tMax, -b + sqD);
    if (t > tEnd) return -1.0;

    for (int i = 0; i < 160; i++) {
        float d = mapDist(ro + rd * t);
        if (d < 0.00045) return t;
        t += max(0.00035, d * 0.78);
        if (t > tEnd) break;
    }
    return -1.0;
}

float softShadow(vec3 p, vec3 l, float kSoft) {
    float res = 1.0;
    float t = 0.012;
    for (int i = 0; i < 40; i++) {
        float d = mapDist(p + l * t);
        res = min(res, clamp(kSoft * d / max(t, 0.005), 0.03, 1.0));
        if (res < 0.04) break;
        t += clamp(d * 0.80, 0.008, 0.16);
        if (t > 2.2) break;
    }
    return sat(res);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float weight = 0.55;
    for (int i = 1; i <= 4; i++) {
        float h = 0.014 * float(i * i);
        float d = mapDist(p + n * h);
        occ += max(0.0, h - d) * weight / max(h, 1e-4);
        weight *= 0.58;
    }
    return clamp(1.0 - 0.72 * occ, 0.12, 1.0);
}

// --- Studio Lighting & Environment ---

struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float envScale;
    float ambScale;
    float shadowK;
    float sssBoost;
};

LightRig getLightRig(vec3 p) {
    LightRig r;
    if (uLightMode == 1) {
        // Neutral-light grayscale
        r.keyDir = safeNorm(vec3(-2.4, 4.2, 2.0) - p * 0.20);
        r.keyCol = vec3(0.92);
        r.fillDir = safeNorm(vec3(2.8, 2.2, 0.8) - p * 0.15);
        r.fillCol = vec3(0.28);
        r.rimDir = safeNorm(vec3(0.4, 1.8, -3.2) - p * 0.15);
        r.rimCol = vec3(0.26);
        r.envScale = 0.65;
        r.ambScale = 0.19;
        r.shadowK = 6.5;
        r.sssBoost = 0.0;
    } else if (uLightMode == 2) {
        // Grazing raking light across longitudinal ridges and cuticle lip
        r.keyDir = safeNorm(vec3(-4.2, 0.72, 0.65) - p * 0.10);
        r.keyCol = vec3(1.92, 1.78, 1.60);
        r.fillDir = safeNorm(vec3(2.6, 1.4, 1.8) - p * 0.10);
        r.fillCol = vec3(0.18, 0.24, 0.32);
        r.rimDir = safeNorm(vec3(1.6, 0.55, -2.8) - p * 0.10);
        r.rimCol = vec3(0.36, 0.40, 0.48);
        r.envScale = 0.50;
        r.ambScale = 0.15;
        r.shadowK = 10.0;
        r.sssBoost = 0.72;
    } else if (uLightMode == 3) {
        // Backlit / rim light showing keratin translucency & fingertip SSS
        r.keyDir = safeNorm(vec3(-0.6, 1.35, -3.6) - p * 0.12);
        r.keyCol = vec3(2.10, 1.80, 1.50);
        r.fillDir = safeNorm(vec3(-2.2, 2.4, 2.2) - p * 0.12);
        r.fillCol = vec3(0.26, 0.30, 0.36);
        r.rimDir = safeNorm(vec3(1.4, 0.95, -2.9) - p * 0.12);
        r.rimCol = vec3(1.30, 1.18, 1.05);
        r.envScale = 0.60;
        r.ambScale = 0.17;
        r.shadowK = 7.5;
        r.sssBoost = 2.25;
    } else {
        // Mode 0: Studio hero lighting (rich contrast, controlled highlights)
        r.keyDir = safeNorm(vec3(-2.3, 4.1, 2.1) - p * 0.22);
        r.keyCol = vec3(0.98, 0.93, 0.87);
        r.fillDir = safeNorm(vec3(2.8, 2.0, 0.4) - p * 0.18);
        r.fillCol = vec3(0.24, 0.31, 0.40);
        r.rimDir = safeNorm(vec3(0.5, 1.7, -3.2) - p * 0.15);
        r.rimCol = vec3(0.46, 0.43, 0.40);
        r.envScale = 0.78;
        r.ambScale = 0.16;
        r.shadowK = 6.0;
        r.sssBoost = 1.0;
    }
    return r;
}

// Procedural studio environment with overhead softbox, cool fill strip, and negative-fill flag
vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 baseSky = mix(vec3(0.038, 0.042, 0.052), vec3(0.24, 0.28, 0.33), smoothstep(-0.22, 0.78, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.16, a.y);
    float blur = 0.075 + rough * 0.85;

    // Warm main overhead softbox
    float keyBox = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.58) - 0.58, abs(uv.y + 0.32) - 0.78));
    // Cool narrow side strip softbox (gives crisp linear highlight along curved nail)
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.22) - 0.16, abs(uv.y - 0.22) - 1.48));
    // Dark negative-fill flag for photographic edge definition
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.55) - 0.24, abs(uv.x) - 1.65));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float vertBank = exp(-sq((az + 0.92) / (0.09 + rough * 0.50)))
                   * smoothstep(-0.55, -0.12, a.y) * (1.0 - smoothstep(0.42, 0.82, a.y));
    float rimBank = exp(-sq((az - 2.35) / (0.18 + rough * 0.55)))
                  * smoothstep(-0.20, 0.02, a.y) * (1.0 - smoothstep(0.48, 0.84, a.y));

    vec3 col = baseSky + vec3(1.45, 1.52, 1.62) * vertBank + vec3(1.08, 0.92, 0.78) * rimBank;
    col = col * (1.0 - 0.88 * negFlag * above)
        + above * (vec3(1.65, 1.56, 1.46) * keyBox + vec3(1.16, 1.38, 1.70) * sideStrip);

    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(lum);
    } else if (uLightMode == 2) {
        col *= 0.45;
    } else if (uLightMode == 3) {
        col = col * 0.42 + vec3(1.4, 1.15, 0.92) * exp(-sq((az + 1.57) / (0.28 + rough * 0.6))) * smoothstep(-0.1, 0.35, a.y);
    }
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.015);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.004, pow(max(rough, 0.04), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    float vis = ndl / (4.0 * (ndl + 0.14) * (ndv + 0.14));
    return min(4.5, d * vis);
}

// --- Tier 3: fwidth-Filtered Micro-Detail Normals ---

vec3 perturbNailNormal(vec3 p, vec3 n) {
    // Longitudinal keratin striations along x, gently undulating with z
    float phase1 = p.x * 230.0 + 0.9 * sin(p.z * 8.0) + 1.4 * noise2(vec2(p.x * 28.0, p.z * 3.5));
    float phase2 = p.x * 460.0 - 0.7 * p.z;
    float fw1 = fwidth(phase1);
    float fw2 = fwidth(phase2);
    float atten1 = 1.0 - smoothstep(0.65, 2.5, fw1);
    float atten2 = 1.0 - smoothstep(0.65, 2.5, fw2);

    float dRdx = (cos(phase1) * 0.026 * atten1 + cos(phase2) * 0.012 * atten2);
    // Subtle micro-beading near the cuticle
    float proxFade = smoothstep(cuticleArcZ(p.x) - 0.01, cuticleArcZ(p.x) + 0.09, p.z);
    vec3 tX = safeNorm(cross(vec3(0.0, 0.0, 1.0), n));
    return safeNorm(n - tX * (dRdx * proxFade));
}

vec3 perturbSkinNormal(vec3 p, vec3 n, out float furrowMask) {
    // Analytic gradient + fwidth anti-aliasing (zero silhouette dFdx spikes)
    float distFactor = smoothstep(-0.10, 0.55, p.z);

    // 1. Distal papillary fingerprint ridges (curved arches around fingertip)
    vec2 rVec = vec2(p.x * 1.15, (p.z - 0.42) * 0.85);
    float rDist = sqrt(dot(rVec, rVec) + 1e-5);
    float ridgePhase = rDist * 140.0 + 2.0 * noise2(p.xz * 7.5);
    float attenR = 1.0 - smoothstep(0.65, 2.5, fwidth(ridgePhase));
    vec2 dRidgeXZ = (rVec / rDist) * vec2(1.15, 0.85) * cos(ridgePhase) * 0.055 * attenR * distFactor;

    // 2. Proximal dorsal epidermal micro-furrows (diamond cross-hatch)
    float u1 = (p.x * 0.82 + p.z * 0.57) * 52.0;
    float u2 = (p.x * 0.82 - p.z * 0.57) * 44.0;
    float attenF = 1.0 - smoothstep(0.30, 1.2, max(fwidth(u1), fwidth(u2)));
    float ph1 = (u1 + 0.22 * sin(p.z * 18.0)) * 2.0 * PI;
    float ph2 = (u2 + 0.22 * cos(p.x * 18.0)) * 2.0 * PI;
    float c1 = 0.5 + 0.5 * cos(ph1);
    float c2 = 0.5 + 0.5 * cos(ph2);
    float groove1 = pow(max(c1, 1e-4), 4.0);
    float groove2 = pow(max(c2, 1e-4), 4.0);
    furrowMask = sat(max(groove1, groove2) * attenF * (1.0 - 0.45 * distFactor));

    float dG1 = -sin(ph1) * pow(max(c1, 1e-4), 3.0);
    float dG2 = -sin(ph2) * pow(max(c2, 1e-4), 3.0);
    vec2 dFurrowXZ = (vec2(0.82, 0.57) * dG1 + vec2(0.82, -0.57) * dG2) * 0.065 * attenF * (1.0 - 0.50 * distFactor);

    vec2 gXZ = dRidgeXZ + dFurrowXZ;
    vec3 tX = safeNorm(cross(vec3(0.0, 0.0, 1.0), n));
    vec3 tZ = safeNorm(cross(n, tX));
    return safeNorm(n - tX * gXZ.x - tZ * gXZ.y);
}

// --- Material & Physically Based Shading ---

vec3 shadeSpecimen(vec3 pWorld, vec3 nGeom, vec3 rd, float matId) {
    vec3 p = applyFlex(pWorld);
    vec3 v = -rd;
    LightRig rig = getLightRig(pWorld);

    float shKey = softShadow(pWorld + nGeom * 0.0025, rig.keyDir, rig.shadowK);
    float ao = calcAO(pWorld, nGeom);

    vec3 n = nGeom;
    float furrowMask = 0.0;
    if (matId == MAT_NAIL) {
        n = perturbNailNormal(p, nGeom);
    } else {
        n = perturbSkinNormal(p, nGeom, furrowMask);
    }

    float ndlKey = dot(n, rig.keyDir);
    float ndlFill = max(dot(n, rig.fillDir), 0.0);
    float ndlRim = max(dot(n, rig.rimDir), 0.0);
    float cosI = sat(dot(n, v));

    vec3 col = vec3(0.0);

    if (matId == MAT_NAIL) {
        // Anatomical zones along the nail plate
        float zCut = cuticleArcZ(p.x);
        float zDet = detachArcZ(p.x);
        float hw = nailHalfWidth(p.z);
        float xRel = abs(p.x) / max(hw, 0.15);

        // Lunula: pale ivory crescent emerging from proximal cuticle
        float lunulaArc = zCut + 0.215 * sqrt(max(1.0 - sq(clamp(p.x / (hw * 0.88), -1.0, 1.0)), 0.0));
        float lunulaMask = smoothstep(lunulaArc + 0.045, lunulaArc - 0.035, p.z)
                         * smoothstep(zCut - 0.02, zCut + 0.03, p.z);

        // Free edge: distal overhanging keratin detached from vascular bed
        float freeMask = smoothstep(zDet - 0.032, zDet + 0.045, p.z);
        // Subtle rosy onychodermal band right before detachment
        float onychoBand = exp(-sq((p.z - (zDet - 0.022)) / 0.042)) * (1.0 - freeMask * 0.6);

        // Subtle longitudinal vascular capillary streaks visible through translucent nail bed
        float capStreak = noise2(vec2(p.x * 58.0, p.z * 6.5));
        float fineMottle = fbm2(p.xz * 12.0 + vec2(3.1, 1.7));

        // Base color layers (rich rose-pink vascular bed contrasting against milky lunula & free edge)
        vec3 vascularBed = mix(vec3(0.55, 0.25, 0.23), vec3(0.66, 0.34, 0.30), 0.5 + 0.35 * capStreak);
        // Subtle blanching under flexion (uOpen)
        vascularBed = mix(vascularBed, vec3(0.68, 0.46, 0.41), sat(uOpen) * 0.28 * smoothstep(-0.1, 0.5, p.z));
        // Darker warm rose at onychodermal band
        vascularBed = mix(vascularBed, vec3(0.49, 0.19, 0.18), 0.38 * onychoBand);
        // Lateral nail margins slightly paler/more translucent
        vascularBed = mix(vascularBed, vec3(0.64, 0.47, 0.40), 0.28 * smoothstep(0.72, 1.0, xRel));

        vec3 lunulaCol = mix(vec3(0.74, 0.67, 0.61), vec3(0.82, 0.76, 0.70), fineMottle);
        vec3 freeEdgeCol = mix(vec3(0.74, 0.69, 0.59), vec3(0.83, 0.78, 0.69), 0.4 + 0.4 * fineMottle);

        vec3 albedo = mix(vascularBed, lunulaCol, lunulaMask * 0.82);
        albedo = mix(albedo, freeEdgeCol, freeMask * 0.92);

        // Slight keratin translucency depth darkening near lateral fold & cuticle shadow
        float edgeAO = 1.0 - 0.16 * smoothstep(0.82, 1.02, xRel) * (1.0 - freeMask);
        albedo *= edgeAO;

        if (uLightMode == 1) {
            float l = dot(albedo, vec3(0.299, 0.587, 0.114));
            albedo = vec3(mix(0.42, 0.82, sat(l)));
        }

        // Translucent keratin + vascular nail-bed SSS (RGB wrap diffusion)
        vec3 wrapKey = vec3(
            sat((ndlKey + 0.48) / 1.48),
            sat((ndlKey + 0.26) / 1.26),
            sat((ndlKey + 0.14) / 1.14)
        );
        vec3 sssTint = mix(vec3(0.92, 0.34, 0.26), vec3(0.96, 0.80, 0.58), freeMask);
        if (uLightMode == 1) sssTint = vec3(0.5);

        // Backlit transmission through the thin overhanging free edge & translucent plate
        float backLight = safePow(sat(dot(v, -rig.keyDir + n * 0.35)), 2.6) * (0.28 + 0.85 * freeMask)
                        + safePow(sat(dot(v, -rig.rimDir + n * 0.35)), 2.2) * (0.32 + 0.75 * freeMask);
        vec3 trans = sssTint * backLight * (0.38 * rig.sssBoost) * (rig.keyCol * 0.65 + rig.rimCol * 0.85);

        vec3 diff = albedo * (
            rig.keyCol * wrapKey * mix(0.26, 1.0, shKey) +
            rig.fillCol * (0.25 + 0.75 * ndlFill) +
            rig.rimCol * (0.30 * ndlRim) +
            vec3(rig.ambScale * (0.72 + 0.28 * max(n.y, 0.0)))
        );

        // Dual-lobe glossy keratin clearcoat (IOR ~ 1.52 -> F0 ~ 0.043)
        float ridgeRough = 0.095 + 0.055 * freeMask + 0.025 * lunulaMask + 0.020 * fineMottle;
        float broadRough = 0.28 + 0.06 * freeMask;
        float F = 0.043 + 0.957 * safePow(1.0 - cosI, 5.0);

        vec3 refl = reflect(rd, n);
        vec3 envSharp = studioSky(refl, pWorld, ridgeRough) * rig.envScale;
        vec3 envBroad = studioSky(refl, pWorld, broadRough) * rig.envScale;

        vec3 specDirect = rig.keyCol * (0.85 * ggxSpec(n, v, rig.keyDir, ridgeRough)
                                      + 0.28 * ggxSpec(n, v, rig.keyDir, broadRough)) * shKey
                        + rig.fillCol * 0.55 * ggxSpec(n, v, rig.fillDir, ridgeRough)
                        + rig.rimCol * 0.65 * ggxSpec(n, v, rig.rimDir, ridgeRough);

        col = ao * (diff + trans) + F * (mix(envBroad, envSharp, 0.78) * (0.55 + 0.45 * shKey) + specDirect) * (0.70 + 0.30 * ao);

    } else {
        // Fingertip skin (MAT_SKIN) or overlapping eponychium cuticle lip (MAT_CUTICLE)
        float isCuticle = (matId == MAT_CUTICLE) ? 1.0 : 0.0;

        float mottle1 = fbm2(p.xz * 4.5 + vec2(1.4, -2.3));
        float mottle2 = fbm2(p.xz * 14.0 + vec2(-3.7, 5.2));

        // Natural warm-rosy fingertip skin palette: slightly pinker near nail folds & distal pad
        float pinkZone = smoothstep(-0.55, 0.45, p.z) * smoothstep(0.05, 0.45, p.y);
        vec3 skinBase = mix(vec3(0.54, 0.35, 0.27), vec3(0.64, 0.42, 0.33), mottle1);
        skinBase = mix(skinBase, vec3(0.58, 0.33, 0.28), 0.30 * pinkZone);
        // Subtle melanin / micro-mottle & furrow darkening
        skinBase *= (0.94 + 0.11 * mottle2) * (1.0 - 0.16 * furrowMask);
        // Proximal specimen cross-section slightly cooler/desaturated if visible
        float cutZone = smoothstep(-1.02, -1.11, p.z);
        skinBase = mix(skinBase, vec3(0.48, 0.35, 0.30), 0.35 * cutZone);

        // Eponychium cuticle: slightly drier, paler translucent stratum corneum collar
        vec3 cuticleCol = mix(vec3(0.68, 0.56, 0.48), vec3(0.76, 0.66, 0.59), mottle2);
        vec3 albedo = mix(skinBase, cuticleCol, isCuticle * 0.85);

        if (uLightMode == 1) {
            float l = dot(albedo, vec3(0.299, 0.587, 0.114));
            albedo = vec3(mix(0.32, 0.72, sat(l)));
        }

        // Skin RGB subsurface scattering (red scatters deepest, warm terminator)
        vec3 wrapKey = vec3(
            sat((ndlKey + 0.55) / 1.55),
            sat((ndlKey + 0.28) / 1.28),
            sat((ndlKey + 0.14) / 1.14)
        );
        // Subsurface terminator scatter band
        float termBand = exp(-sq((ndlKey - 0.05) / 0.38)) * shKey;
        vec3 sssCol = vec3(0.75, 0.24, 0.16) * termBand * 0.22 * rig.sssBoost * (1.0 - 0.5 * isCuticle);

        // Backlit fingertip / lateral fold transmission
        float backRim = safePow(1.0 - cosI, 2.6) * (0.35 + 0.65 * safePow(sat(dot(v, -rig.keyDir + n * 0.4)), 2.0));
        vec3 backTrans = vec3(0.82, 0.26, 0.16) * backRim * 0.26 * rig.sssBoost * (rig.keyCol * 0.5 + rig.rimCol * 0.8);
        if (uLightMode == 1) {
            sssCol = vec3(0.0);
            backTrans = vec3(0.0);
        }

        vec3 diff = albedo * (
            rig.keyCol * wrapKey * mix(0.24, 1.0, shKey) +
            rig.fillCol * (0.28 + 0.72 * ndlFill) +
            rig.rimCol * (0.35 * ndlRim) +
            vec3(rig.ambScale * (0.68 + 0.32 * max(n.y, 0.0)))
        ) + sssCol + backTrans;

        // Skin oil/sebum specular (drier on cuticle)
        float rough = mix(0.36 + 0.09 * furrowMask + 0.05 * mottle2, 0.54, isCuticle);
        float F = 0.028 + 0.972 * safePow(1.0 - cosI, 5.0);
        vec3 refl = reflect(rd, n);
        vec3 env = studioSky(refl, pWorld, rough) * rig.envScale;
        vec3 specDirect = rig.keyCol * 0.52 * ggxSpec(n, v, rig.keyDir, rough) * shKey
                        + rig.fillCol * 0.35 * ggxSpec(n, v, rig.fillDir, rough)
                        + rig.rimCol * 0.50 * ggxSpec(n, v, rig.rimDir, rough);

        col = ao * diff + F * (env * (0.50 + 0.50 * shKey) + specDirect) * ao;
    }

    return max(col, vec3(0.0));
}

// --- Grounded Studio Bench ---

vec3 shadeBench(vec3 p, vec3 rd) {
    LightRig rig = getLightRig(p);
    vec3 baseCol = vec3(0.24, 0.25, 0.26) * (0.985 + 0.025 * phaseNoise(p * 220.0));
    if (uLightMode == 1) baseCol = vec3(0.26);
    if (uLightMode == 2) baseCol *= 0.78;
    if (uLightMode == 3) baseCol *= 0.65;

    // Raymarched soft shadow + analytic contact occlusion right under the finger pad
    float shRay = softShadow(p + vec3(0.0, 0.004, 0.0), rig.keyDir, rig.shadowK * 0.85);
    float dFingerNear = mapDist(vec3(p.x, 0.02, p.z));
    float contactAO = smoothstep(-0.02, 0.24, dFingerNear);
    float sh = mix(0.18, 1.0, shRay * (0.48 + 0.52 * contactAO));

    // Radial studio bench vignette illumination
    float r2 = dot(p.xz - vec2(-0.15, 0.05), p.xz - vec2(-0.15, 0.05));
    float pool = 0.42 + 0.68 * exp(-0.14 * r2);

    // Subtle grazing bench reflection of studio softboxes
    float cosI = sat(-rd.y);
    float F = 0.025 + 0.25 * safePow(1.0 - cosI, 4.0);
    vec3 refl = studioSky(reflect(rd, vec3(0.0, 1.0, 0.0)), p, 0.65) * rig.envScale * 0.16;

    vec3 col = baseCol * sh * pool + F * refl * sh;
    return max(col, vec3(0.0));
}

// --- Camera & Frame Render ---

vec3 renderSample(vec2 offset) {
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on lunula, cuticle lip, keratin micro-ridges & lateral nail fold
        eye = vec3(0.68, 1.08, 0.72);
        at = vec3(0.02, 0.44, -0.05);
        focal = 4.65;
    } else {
        // Hero 3/4 oblique studio view of the full distal fingertip specimen
        eye = vec3(1.52, 2.02, 1.92);
        at = vec3(-0.02, 0.26, -0.02);
        focal = 3.10;
    }

    vec3 fwd = safeNorm(at - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - res) / min(res.y, res.x * 0.75);
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float tBench = (rd.y < -0.0015) ? min(FAR, -eye.y / rd.y) : FAR;
    float tHit = traceSpecimen(eye, rd, tBench);

    if (tHit > 0.0) {
        vec3 p = eye + rd * tHit;
        vec3 n = calcNormal(p);
        float matId = mapMat(p);
        return shadeSpecimen(p, n, rd, matId);
    }

    if (tBench < FAR) {
        vec3 pBench = eye + rd * tBench;
        // Blend smoothly into dark studio backdrop at far distance
        vec3 bench = shadeBench(pBench, rd);
        float fog = smoothstep(3.5, 13.5, tBench);
        vec3 bg = vec3(0.09, 0.10, 0.115) * (uLightMode == 3 ? 0.55 : 1.0);
        return mix(bench, bg, fog);
    }

    vec3 bg = mix(vec3(0.08, 0.09, 0.105), vec3(0.14, 0.155, 0.175), sat(rd.y * 1.5 + 0.2));
    return bg * (uLightMode == 3 ? 0.55 : 1.0);
}

// ACES filmic tone mapping
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

void main() {
    vec3 c0 = renderSample(vec2(-0.24, 0.18));
    vec3 c1 = renderSample(vec2(0.24, -0.18));
    vec3 linear = max(0.5 * (c0 + c1), vec3(0.0));
    vec3 mapped = acesToneMap(linear * 0.90);
    vec3 srgb = pow(max(mapped, vec3(1e-6)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
