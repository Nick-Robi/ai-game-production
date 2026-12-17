#version 300 es
// Subdermal veins under thin translucent inner-wrist/forearm skin.
// Demonstrates physically based depth-dependent red-channel Beer-Lambert
// absorption (deeper veins shift cyan-blue, shallower veins show warm
// purple-violet), branching 3D venous protrusion, skin micro-relief, and
// a proximal anatomical cutaway exposing the embedded vessel cross-section.
// uOpen (0..1) increases venous engorgement and surface protrusion.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI  = 3.14159265;
const float FAR = 18.0;

// Material IDs
const float MAT_SKIN       = 1.0;
const float MAT_CUT_TISSUE = 2.0;
const float MAT_VEIN_WALL  = 3.0;
const float MAT_VEIN_LUMEN = 4.0;

// ---------- Safe Math & Noise ----------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
float safePow(float x, float e) { return pow(max(x, 0.0), e); }
vec3 safeNorm(vec3 v) { return v * inversesqrt(max(dot(v, v), 1e-12)); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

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

float hash31(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float fbm2(vec2 p) {
    float s = 0.0, a = 0.54;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = m * p * 2.03 + vec2(13.7, -9.2);
        a *= 0.48;
    }
    return s;
}

// Voronoi cellular distance (for Langer skin furrows and subcutaneous adipose lobules)
vec2 voronoi2(vec2 p) {
    vec2 n = floor(p);
    vec2 f = p - n;
    float md = 8.0, md2 = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = vec2(hash21(n + g), hash21(n + g + vec2(37.1, 19.7)));
            vec2 r = g + 0.16 + 0.68 * o - f;
            float d = dot(r, r);
            if (d < md) {
                md2 = md;
                md = d;
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    return vec2(sqrt(max(md, 0.0)), sqrt(max(md2, 0.0)));
}

// ---------- Forearm / Inner-Wrist Anatomical Geometry ----------
// Specimen lies along x in [-1.02, 1.02] (wrist at x < 0, mid-forearm at x > 0),
// width along z, resting cleanly on studio bench y = 0.
float engorgement() {
    float pulse = (uTime > 0.0) ? (0.045 * sin(uTime * 3.8)) : 0.0;
    return sat(uOpen) + pulse * (0.4 + 0.6 * sat(uOpen));
}

// Forearm half-width and volar crown height at longitudinal coordinate x
vec2 forearmProfile(float x) {
    float t = sat((x + 1.0) * 0.5); // 0 = wrist, 1 = mid-forearm
    float halfW = mix(0.42, 0.58, smoothstep(0.0, 0.92, t))
                + 0.018 * exp(-sq((x + 0.72) / 0.16)); // subtle ulnar/radial styloid hint
    float crownH = mix(0.285, 0.365, smoothstep(0.0, 0.88, t));
    return vec2(halfW, crownH);
}

// Volar top surface height y_top(x, z) for embedding veins at exact subdermal depths
float volarTopY(float x, float z) {
    vec2 prof = forearmProfile(x);
    float halfW = prof.x;
    float crownH = prof.y;
    float zn = clamp(z / max(halfW, 0.05), -0.98, 0.98);
    // Broad flattened volar dome (inner forearm is flatter than a cylinder)
    float dome = sqrt(max(1.0 - zn * zn * 0.92, 0.04));
    // Subtle flexor tendons near wrist (palmaris longus + flexor carpi radialis)
    float wristMask = smoothstep(0.20, -0.78, x);
    float tendon1 = 0.014 * exp(-sq((z - 0.035) / 0.058)) * wristMask;
    float tendon2 = 0.010 * exp(-sq((z + 0.125) / 0.052)) * wristMask;
    // Slight longitudinal arch so the wrist heel rests naturally on y=0
    float arch = 0.018 * exp(-sq((x + 0.10) / 0.65));
    return crownH * (0.50 + 0.50 * dome) + tendon1 + tendon2 + arch;
}

// 2D distance to a smooth curved segment with parameter t in [0,1]
vec2 sdSeg2(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = sat(dot(pa, ba) / max(dot(ba, ba), 1e-6));
    return vec2(length(pa - ba * h), h);
}

// Smooth cubic-like polyline evaluation for anatomical venous branches.
// Returns vec4(dist3D_to_vein_surface, lateralDist2D, subdermalDepth, branchRadius)
struct VeinSample {
    float sdTube;     // signed distance to 3D vein tube
    float latDist;    // 2D lateral distance along volar surface
    float depth;      // optical depth beneath skin surface (0 = touching surface)
    float radius;     // local vein radius
    float valve;      // subtle venous valve bulge factor
    float deepLat;    // secondary deeper vein lateral distance (for layered crossovers)
    float deepDepth;  // secondary deeper vein depth
    float deepRad;    // secondary deeper vein radius
};

// Helper: evaluate a single curved vein branch defined by a parametric z(x) path
// x in [x0, x1], zCenter(x), depth(x), radius(x)
void accumVeinCurve(
    vec3 p, float x0, float x1,
    float zA, float zB, float zAmp, float zFreq, float zPhase,
    float d0, float d1, float r0, float r1, float eng,
    inout VeinSample vs
) {
    float xc = clamp(p.x, x0, x1);
    float u = (xc - x0) / max(x1 - x0, 1e-4);
    float zc = mix(zA, zB, u) + zAmp * sin(xc * zFreq + zPhase);
    // Tangent approximation for more accurate perpendicular distance
    float dzdx = (zB - zA) / max(x1 - x0, 1e-4) + zAmp * zFreq * cos(xc * zFreq + zPhase);
    float invSlope = inversesqrt(1.0 + dzdx * dzdx);

    float dx = p.x - xc;
    float dz = p.z - zc;
    // Perpendicular lateral distance in xz plane
    float lat = (abs(dx) > 1e-5) ? length(vec2(dx, dz)) : abs(dz) * invSlope;

    // Gentle physiological venous valve bead along engorged vessels
    float valve = exp(-sq((u - 0.44) / 0.045)) + 0.7 * exp(-sq((u - 0.76) / 0.040));
    float rad = mix(r0, r1, u) * (1.0 + 0.36 * eng + 0.14 * eng * valve);
    float dep = max(0.004, mix(d0, d1, u) * (1.0 - 0.24 * eng));

    float surfY = volarTopY(xc, zc);
    float cy = surfY - dep - rad * 0.55;
    float dy = p.y - cy;
    float dist3 = length(vec2(lat, dy)) - rad;

    // Track primary (closest 3D) vein
    if (dist3 < vs.sdTube) {
        vs.sdTube = dist3;
        vs.latDist = lat;
        vs.depth = dep;
        vs.radius = rad;
        vs.valve = valve;
    }

    // Track secondary deeper vein contribution for realistic layered optical overlap
    float optScore = lat / max(rad + dep * 1.4, 0.01);
    float curDeepScore = vs.deepLat / max(vs.deepRad + vs.deepDepth * 1.4, 0.01);
    if (dep > 0.022 && optScore < curDeepScore) {
        vs.deepLat = lat;
        vs.deepDepth = dep;
        vs.deepRad = rad;
    }
}

VeinSample sampleVenousTree(vec3 p, float eng) {
    VeinSample vs;
    vs.sdTube    = 10.0;
    vs.latDist   = 10.0;
    vs.depth     = 0.15;
    vs.radius    = 0.02;
    vs.valve     = 0.0;
    vs.deepLat   = 10.0;
    vs.deepDepth = 0.15;
    vs.deepRad   = 0.02;

    // 1. Main Median Antebrachial Trunk: shallow near wrist, curving into proximal cutaway!
    //    Passes right through cutaway plane at x ~ 0.38, z ~ 0.14 so its 3D cross-section is exposed.
    accumVeinCurve(
        p, -0.92, 0.88,
        -0.06, 0.20, 0.042, 3.6, 0.4,
        0.011, 0.025, 0.026, 0.036, eng, vs
    );

    // 2. Superficial Radial-Side Y-Branch (very shallow -> warm purple-violet, strong protrusion)
    accumVeinCurve(
        p, -0.34, 0.76,
        -0.01, -0.22, 0.034, 4.9, -0.7,
        0.008, 0.015, 0.022, 0.018, eng, vs
    );

    // 3. Deeper Ulnar Tributary (dives deeper -> strong cyan-blue shift, soft surface relief)
    accumVeinCurve(
        p, -0.78, 0.56,
        0.14, 0.34, 0.038, 4.1, 1.8,
        0.036, 0.062, 0.024, 0.028, eng, vs
    );

    // 4. Anastomotic Cross-Bridge (connects main trunk to radial branch, medium-shallow depth)
    accumVeinCurve(
        p, -0.05, 0.46,
        0.06, -0.14, 0.022, 6.2, 0.9,
        0.017, 0.029, 0.016, 0.015, eng, vs
    );

    // 5. Deep Forearm Reticular Tributary (very deep cyan-teal shadow under skin)
    accumVeinCurve(
        p, -0.58, 0.84,
        -0.19, -0.03, 0.045, 3.2, 2.3,
        0.052, 0.070, 0.026, 0.022, eng, vs
    );

    // 6. Fine Distal Wrist Tributary (shallow purple-violet twig near wrist crease)
    accumVeinCurve(
        p, -0.88, -0.28,
        0.07, -0.02, 0.018, 7.5, -1.2,
        0.010, 0.014, 0.014, 0.017, eng, vs
    );

    return vs;
}

// Cutaway pocket SDF: clean curved anatomical dissection on proximal-front corner (x > 0.30, z > 0.02)
// Returns negative inside the removed wedge, positive in remaining tissue.
float cutawayMask(vec3 p) {
    // Angled clean scalpel plane cutting across the main trunk at x ~ 0.36, z ~ 0.12
    vec2 q = rot2(-0.34) * (p.xz - vec2(0.36, 0.08));
    float dPlaneX = 0.0 - q.x;       // remove q.x > 0
    float dPlaneZ = -0.05 - q.y;     // remove q.y > -0.05
    float dFloor  = 0.135 - p.y;     // floor of the cutaway shelf
    // Smooth union of the half-spaces that define what is KEPT (positive outside cut)
    return smax(max(dPlaneX, dPlaneZ), dFloor, 0.015);
}

// Base smooth forearm specimen SDF (without veins or cutaway)
float forearmBaseSDF(vec3 p) {
    vec2 prof = forearmProfile(p.x);
    float halfW = prof.x;
    float crownH = prof.y;

    // Cross-section centered so bottom sits solidly on y = 0
    float cy = crownH * 0.50;
    float ry = crownH * 0.50;
    vec2 q = vec2(p.z / max(halfW, 0.05), (p.y - cy) / max(ry, 0.05));
    // Superellipse-like volar flattening: slightly flatter bottom (resting on bench) and gently domed top
    float flatBot = (p.y < cy) ? 0.12 : 0.0;
    float rNorm = length(vec2(q.x, q.y * (1.0 + flatBot)));
    float dCross = (rNorm - 1.0) * min(halfW, ry) * 0.92;

    // Flatten the very bottom contact patch cleanly onto y = 0
    dCross = smax(dCross, -p.y, 0.028);

    // Subtle anatomical tendon & arch sculpting on the top surface
    float topMask = smoothstep(0.08, 0.24, p.y);
    float wristMask = smoothstep(0.20, -0.78, p.x);
    float tendon1 = 0.014 * exp(-sq((p.z - 0.035) / 0.058)) * wristMask;
    float tendon2 = 0.010 * exp(-sq((p.z + 0.125) / 0.052)) * wristMask;
    float arch = 0.018 * exp(-sq((p.x + 0.10) / 0.65));
    dCross -= (tendon1 + tendon2 + arch) * topMask;

    // Longitudinal ends (rounded anatomical slab bevels at x = +-0.98)
    float dEnds = abs(p.x) - 0.96;
    return smax(dCross, dEnds, 0.045);
}

// Compute meso-level skin protrusion from underlying veins + wrist creases
float skinVeinDisplacement(vec3 p, VeinSample vs, float eng) {
    float topMask = smoothstep(0.14, 0.26, p.y);
    if (topMask <= 0.001) return 0.0;

    // Shallower veins tent the thin overlying skin strongly; deeper veins barely tent it
    float depthAtten = exp(-vs.depth / 0.032);
    float tentWidth = vs.radius * (1.55 + 1.2 * vs.depth / 0.03);
    float ridge = exp(-sq(vs.latDist / max(tentWidth, 0.012)));
    float engScale = mix(0.42, 1.0, eng);
    float veinBump = (0.0145 + 0.006 * vs.valve) * engScale * depthAtten * ridge;

    // Subtle transverse volar wrist flexion creases near x = -0.68..-0.40
    float creaseEnv = exp(-sq((p.x + 0.58) / 0.13)) * smoothstep(0.38, 0.12, abs(p.z));
    float crease1 = exp(-sq((p.x + 0.61 + 0.018 * sin(p.z * 7.0)) / 0.014));
    float crease2 = 0.65 * exp(-sq((p.x + 0.52 + 0.014 * sin(p.z * 6.0 + 1.0)) / 0.016));
    float creases = -0.0042 * creaseEnv * (crease1 + crease2);

    return (veinBump + creases) * topMask;
}

// Distance-only scene SDF for fast raymarching, normals, shadows, AO
float mapDist(vec3 p) {
    // Conservative bounding box early-out
    vec3 bp = abs(p - vec3(0.0, 0.20, 0.0)) - vec3(1.16, 0.32, 0.76);
    float boxLB = length(max(bp, 0.0)) + min(max(bp.x, max(bp.y, bp.z)), 0.0);
    if (boxLB > 0.45) return boxLB;

    float eng = engorgement();
    float dBase = forearmBaseSDF(p);
    VeinSample vs = sampleVenousTree(p, eng);

    // Outer skin surface with real 3D venous protrusion
    float disp = skinVeinDisplacement(p, vs, eng);
    float dSkin = dBase - disp;

    // Apply proximal anatomical cutaway pocket
    float dCut = cutawayMask(p);
    float dBody = smax(dSkin, -dCut, 0.006);

    // Exposed 3D embedded vein protruding proudly (~0.095) from the cutaway face!
    vec2 qCut = rot2(-0.34) * (p.xz - vec2(0.36, 0.08));
    float dVeinClip = max(qCut.x - 0.095, qCut.y + 0.02);
    float dVeinCap = max(vs.sdTube, max(dVeinClip, dBase - 0.005));
    // Hollow lumen carved inside the exposed vein cross-section
    float lumenRad = max(vs.radius * 0.62, 0.007);
    float dLumen = (vs.sdTube + vs.radius) - lumenRad;
    float dExposedVein = max(dVeinCap, -dLumen);

    float dFinal = min(dBody, dExposedVein);
    return dFinal * 0.72;
}

// Material classification at hit point (called only once per pixel!)
float classifyMat(vec3 p) {
    float eng = engorgement();
    float dBase = forearmBaseSDF(p);
    VeinSample vs = sampleVenousTree(p, eng);
    float disp = skinVeinDisplacement(p, vs, eng);
    float dSkin = dBase - disp;
    float dCut = cutawayMask(p);
    float dBody = smax(dSkin, -dCut, 0.006);

    vec2 qCut = rot2(-0.34) * (p.xz - vec2(0.36, 0.08));
    float dVeinClip = max(qCut.x - 0.095, qCut.y + 0.02);
    float dVeinCap = max(vs.sdTube, max(dVeinClip, dBase - 0.005));
    float lumenRad = max(vs.radius * 0.62, 0.007);
    float dLumen = (vs.sdTube + vs.radius) - lumenRad;
    float dExposedVein = max(dVeinCap, -dLumen);

    if (dExposedVein < dBody + 0.0012) {
        if (-dLumen > dVeinCap - 0.0015) return MAT_VEIN_LUMEN;
        return MAT_VEIN_WALL;
    }
    if (-dCut > dSkin - 0.003) return MAT_CUT_TISSUE;
    return MAT_SKIN;
}

// ---------- Raymarch, Normal, Soft Shadow, AO ----------
vec3 calcNormal(vec3 p) {
    const float e = 0.0014;
    vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * mapDist(p + k.xyy * e) +
        k.yyx * mapDist(p + k.yyx * e) +
        k.yxy * mapDist(p + k.yxy * e) +
        k.xxx * mapDist(p + k.xxx * e)
    );
}

float traceSpecimen(vec3 ro, vec3 rd, float tMax) {
    float t = 0.004;
    for (int i = 0; i < 168; i++) {
        float d = mapDist(ro + rd * t);
        if (d < 0.00055) return t;
        t += max(0.0005, d * 0.88);
        if (t > tMax) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMax) {
    float res = 1.0;
    float t = 0.015;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(ro + rd * t);
        res = min(res, clamp(5.5 * h / max(t, 0.01), 0.05, 1.0));
        if (res < 0.055) break;
        t += clamp(h * 0.85, 0.012, 0.16);
        if (t > tMax) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.018 * float(i * i);
        float d = mapDist(p + n * h);
        occ += max(0.0, h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 2.6 * occ, 0.18, 1.0);
}

// Analytic grounded contact shadow on studio bench y = 0
float benchContactShadow(vec3 p, vec3 lDir) {
    // Project forearm footprint slightly opposite the key light
    vec2 shift = -lDir.xz * (0.14 / max(lDir.y, 0.25));
    vec2 q = p.xz - shift * 0.55;
    vec2 prof = forearmProfile(clamp(q.x, -0.96, 0.96));
    float dx = max(abs(q.x) - 0.94, 0.0);
    float dz = max(abs(q.y) - prof.x * 0.92, 0.0);
    float dFoot = length(vec2(dx, dz));
    float tightContact = smoothstep(-0.02, 0.14, dFoot);
    float softPenumbra = smoothstep(-0.05, 0.42, dFoot);
    // Combine analytic footprint with raymarched shadow for crisp grounding
    float raySh = calcSoftShadow(p + vec3(0.0, 0.008, 0.0), lDir, 2.4);
    return mix(0.24, 1.0, (0.38 * tightContact + 0.62 * softPenumbra) * (0.35 + 0.65 * raySh));
}

// ---------- Procedural Studio Environment (Softboxes + Negative-Fill Flags) ----------
vec3 studioEnv(vec3 d, vec3 p, float rough) {
    vec3 bg = mix(vec3(0.042, 0.046, 0.054), vec3(0.24, 0.27, 0.31), smoothstep(-0.22, 0.78, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.075 + rough * 0.85;

    // Overhead warm-white main softbox
    float keyBox = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.48) - 0.68, abs(uv.y + 0.30) - 0.78));
    // Cool right rim strip softbox
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.28) - 0.19, abs(uv.y - 0.22) - 1.48));
    // Negative-fill black flag (carves sculptural dark reflection contrast on glossy skin)
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.52) - 0.28, abs(uv.x) - 1.65));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = atan(a.z, a.x + 1e-7);
    float sideFill = exp(-sq((az + 1.05) / (0.14 + rough * 0.55)))
                   * smoothstep(-0.45, -0.05, a.y) * (1.0 - smoothstep(0.40, 0.78, a.y));
    float backRim  = exp(-sq((az - 2.35) / (0.22 + rough * 0.58)))
                   * smoothstep(-0.18, 0.08, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));

    if (uLightMode == 1) {
        // Neutral-light grayscale studio
        vec3 col = bg * (1.0 - 0.75 * negFlag * above);
        col += above * (vec3(1.55) * keyBox + vec3(1.10) * rimStrip);
        col += vec3(0.85) * sideFill + vec3(0.70) * backRim;
        return vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    if (uLightMode == 2) {
        // Grazing raking light studio
        vec3 col = bg * 0.62 * (1.0 - 0.82 * negFlag * above);
        col += vec3(2.45, 2.15, 1.80) * sideFill + vec3(0.80, 0.92, 1.10) * backRim;
        col += above * vec3(0.45, 0.48, 0.54) * keyBox;
        return col;
    }
    if (uLightMode == 3) {
        // Backlit / rim light studio
        vec3 col = bg * 0.45 * (1.0 - 0.75 * negFlag * above);
        col += vec3(2.80, 2.35, 1.95) * backRim + vec3(0.65, 0.80, 1.02) * sideFill;
        col += above * (vec3(0.38, 0.42, 0.48) * keyBox + vec3(1.85, 1.65, 1.45) * rimStrip);
        return col;
    }

    vec3 col = bg * (1.0 - 0.78 * negFlag * above);
    col += above * (vec3(1.78, 1.72, 1.64) * keyBox + vec3(1.22, 1.44, 1.76) * rimStrip);
    col += vec3(1.08, 1.12, 1.18) * sideFill + vec3(1.15, 0.98, 0.82) * backRim;
    return col;
}

// GGX Microfacet specular lobe
float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0025, sq(sq(rough)));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.0, (a2 / max(denom, 1e-5)) * ndl / (4.0 * (ndl + 0.14) * (ndv + 0.14)));
}

// ---------- Tier-3 fwidth-Filtered Micro-Relief (Skin Furrows + Pores) ----------
float skinMicroHeight(vec2 uv, float filterScale) {
    // Primary Langer-line triangulated furrow network (slightly elongated transversely on volar wrist)
    vec2 uvL = vec2(uv.x * 26.0, uv.y * 17.0);
    vec2 v1 = voronoi2(uvL + 0.25 * vec2(vnoise2(uv * 8.0), vnoise2(uv * 8.0 + 19.3)));
    float furrow1 = 1.0 - smoothstep(0.0, 0.13, v1.y - v1.x);

    // Secondary finer micro-grid inside skin islands
    vec2 v2 = voronoi2(uv * 46.0 + 7.3);
    float furrow2 = 1.0 - smoothstep(0.0, 0.16, v2.y - v2.x);

    // Subtle pore dimples at furrow intersections
    float pores = smoothstep(0.18, 0.02, v1.x) * 0.45;

    float h1 = (-0.55 * furrow1 - 0.28 * pores) * (1.0 - smoothstep(0.25, 1.10, filterScale * 22.0));
    float h2 = (-0.28 * furrow2) * (1.0 - smoothstep(0.20, 0.95, filterScale * 44.0));
    return h1 + h2;
}

vec3 perturbSkinNormal(vec3 p, vec3 n, float stretch, float rayT, float focal) {
    // Combine fwidth on surface coords with ray-cone footprint for alias-free micro-relief
    vec2 uv = p.xz;
    float fwRaw = min(length(fwidth(uv)), 0.08);
    float fw = max(fwRaw, rayT / max(focal * min(uResolution.x, uResolution.y), 1.0));
    float eps = max(0.0018, fw * 0.75);

    float h0 = skinMicroHeight(uv, fw);
    float hx = skinMicroHeight(uv + vec2(eps, 0.0), fw);
    float hz = skinMicroHeight(uv + vec2(0.0, eps), fw);

    // Stretched skin over engorged veins flattens micro-furrows slightly
    float amp = mix(0.0030, 0.0014, stretch);
    vec3 grad = vec3((hx - h0) / eps, 0.0, (hz - h0) / eps) * amp;
    // Project gradient onto tangent plane
    grad -= n * dot(grad, n);
    return safeNorm(n - grad);
}

// ---------- Physically Based Subdermal Vein Optical Absorption ----------
// Models two-way Beer-Lambert / Kubelka-Munk differential scattering through overlying dermis:
// Red penetrates deeply (low sigma_R) and is strongly absorbed by hemoglobin in the vein;
// Blue/green backscatter above deeper veins (high sigma_B, sigma_G), shifting deeper veins cyan-blue,
// while shallow veins absorb across all bands and show warm purple-violet.
vec3 applySubdermalVeinOptics(vec3 skinAlbedo, float latDist, float depth, float radius) {
    // Lateral optical diffusion broadens the apparent vein silhouette with depth
    float blurW = radius * 0.96 + depth * 1.10;
    float core = exp(-sq(latDist / max(blurW, 0.01)));
    // Soft halo around vessel wall
    float halo = exp(-sq(latDist / max(blurW * 1.85, 0.015))) * 0.34;
    float coverage = sat(core * 0.96 + halo);
    if (coverage < 0.002) return skinAlbedo;

    // Effective optical depth increases slightly toward the edges of the cylindrical vessel
    float effDepth = depth + 0.40 * radius * (1.0 - core);

    // Wavelength-dependent two-way dermal extinction (R << G < B)
    vec3 sigma = vec3(9.5, 34.0, 62.0);
    vec3 T_over = exp(-2.0 * effDepth * sigma);

    // Deoxygenated venous blood intrinsic diffuse reflectance (very dark maroon-violet)
    vec3 bloodReflect = vec3(0.042, 0.010, 0.026);

    // Depth-dependent observed color over the vein:
    // Shallow (0.008..0.016): absorbs R & G -> warm purple-violet / plum
    // Deep (0.032..0.065): absorbs R strongly while B/G backscatter above -> cool cyan-blue / teal
    vec3 veinColor = mix(skinAlbedo, bloodReflect, T_over);

    // Subtle shallow-vein purple-violet hemoglobin chroma boost
    float shallowBoost = smoothstep(0.026, 0.008, effDepth);
    veinColor = mix(veinColor, veinColor * vec3(0.90, 0.62, 1.18), 0.46 * shallowBoost);

    // Subtle deep cyan-teal scatter tint for deeper vessels
    float deepBoost = smoothstep(0.018, 0.048, effDepth);
    veinColor = mix(veinColor, veinColor * vec3(0.74, 1.06, 1.18), 0.42 * deepBoost);

    return mix(skinAlbedo, veinColor, coverage * 0.95);
}

// ---------- Lighting Setup per uLightMode ----------
void getLights(vec3 p, out vec3 lKey, out vec3 keyCol, out vec3 lFill, out vec3 fillCol, out vec3 lRim, out vec3 rimCol) {
    if (uLightMode == 1) {
        lKey    = safeNorm(vec3(-2.0, 4.4, 2.2) - 0.18 * p);
        keyCol  = vec3(0.86);
        lFill   = safeNorm(vec3(2.8, 2.0, 1.2) - 0.15 * p);
        fillCol = vec3(0.24);
        lRim    = safeNorm(vec3(0.4, 1.8, -3.2));
        rimCol  = vec3(0.28);
    } else if (uLightMode == 2) {
        // Grazing raking light skimming low across the volar skin surface
        lKey    = safeNorm(vec3(-3.6, 0.88, 1.15) - 0.12 * p);
        keyCol  = vec3(1.68, 1.50, 1.30);
        lFill   = safeNorm(vec3(2.4, 1.6, 1.8));
        fillCol = vec3(0.20, 0.24, 0.30);
        lRim    = safeNorm(vec3(1.2, 1.1, -2.8));
        rimCol  = vec3(0.38, 0.44, 0.52);
    } else if (uLightMode == 3) {
        // Backlit / rim light for strong subsurface glow
        lKey    = safeNorm(vec3(0.35, 1.55, -3.4) - 0.15 * p);
        keyCol  = vec3(1.88, 1.54, 1.26);
        lFill   = safeNorm(vec3(-2.1, 2.4, 2.6));
        fillCol = vec3(0.30, 0.36, 0.46);
        lRim    = safeNorm(vec3(2.8, 1.4, -1.8));
        rimCol  = vec3(0.70, 0.64, 0.58);
    } else {
        // Hero studio lighting (sculptural contrast, no blown-out skin)
        lKey    = safeNorm(vec3(-2.2, 4.0, 2.0) - 0.20 * p);
        keyCol  = vec3(0.94, 0.88, 0.82);
        lFill   = safeNorm(vec3(2.7, 2.0, 0.9) - 0.15 * p);
        fillCol = vec3(0.24, 0.28, 0.35);
        lRim    = safeNorm(vec3(0.9, 1.7, -3.0));
        rimCol  = vec3(0.40, 0.44, 0.50);
    }
}

// ---------- Shading ----------
vec3 shadeSpecimen(vec3 p, vec3 n, vec3 rd, float matId, float rayT, float focal) {
    float eng = engorgement();
    vec3 v = -rd;
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float shKey = calcSoftShadow(p + n * 0.004, lKey, 2.5);
    float ao = calcAO(p, n);

    vec3 albedo = vec3(0.55);
    float rough1 = 0.42;
    float rough2 = 0.17;
    float f0 = 0.028;
    float sssAmt = 0.48;
    vec3 sssTint = vec3(1.0, 0.34, 0.20);
    vec3 Ns = n;

    if (matId == MAT_SKIN) {
        VeinSample vs = sampleVenousTree(p, eng);
        // Skin stretched over protruding shallow veins is slightly smoother & has subtle sheen
        float stretch = exp(-sq(vs.latDist / max(vs.radius * 1.9, 0.015))) * exp(-vs.depth / 0.030) * (0.4 + 0.6 * eng);
        Ns = perturbSkinNormal(p, n, stretch, rayT, focal);

        // Fair thin volar inner-wrist skin with organic melanin/hemoglobin mottling
        float mottle1 = fbm2(p.xz * 4.2 + vec2(3.1, -1.7));
        float mottle2 = fbm2(p.xz * 14.0 - vec2(5.4, 2.8));
        vec3 baseSkin = mix(vec3(0.42, 0.27, 0.22), vec3(0.55, 0.37, 0.30), mottle1);
        baseSkin *= mix(0.94, 1.05, mottle2);
        // Subtle reddish capillary warmth along the ulnar/radial edges and wrist creases
        float edgeWarm = smoothstep(0.18, 0.48, abs(p.z));
        baseSkin = mix(baseSkin, baseSkin * vec3(1.05, 0.88, 0.85), 0.34 * edgeWarm);

        // Apply physically based Beer-Lambert depth-dependent vein absorption!
        // First apply deeper secondary vein (if present), then primary vein on top
        vec3 skinWithVeins = baseSkin;
        if (vs.deepLat < 0.22) {
            skinWithVeins = applySubdermalVeinOptics(skinWithVeins, vs.deepLat, vs.deepDepth, vs.deepRad);
        }
        skinWithVeins = applySubdermalVeinOptics(skinWithVeins, vs.latDist, vs.depth, vs.radius);

        // Micro-furrow ambient darkening
        vec2 uvF = p.xz;
        float fw = max(min(length(fwidth(uvF)), 0.08), rayT / max(focal * min(uResolution.x, uResolution.y), 1.0));
        float mh = skinMicroHeight(uvF, fw);
        skinWithVeins *= (1.0 + 0.13 * mh);

        albedo = skinWithVeins;
        rough1 = mix(0.46, 0.34, stretch);
        rough2 = mix(0.20, 0.13, stretch);
        f0 = 0.028;
        sssAmt = 0.56;
    } else if (matId == MAT_CUT_TISSUE) {
        // Layered anatomical cross-section: epidermis rim -> pink-ivory dermis -> yellow adipose lobules
        float topY = volarTopY(p.x, p.z);
        float subDepth = max(topY - p.y, 0.0);

        float epiMask  = 1.0 - smoothstep(0.010, 0.022, subDepth);
        float dermMask = smoothstep(0.012, 0.026, subDepth) * (1.0 - smoothstep(0.062, 0.088, subDepth));
        float fatMask  = smoothstep(0.060, 0.088, subDepth);

        // Adipose cellular lobule texture on hypodermis
        vec2 fatVor = voronoi2(p.xy * 34.0 + p.z * 28.0);
        float lobule = smoothstep(0.02, 0.22, fatVor.y - fatVor.x);
        vec3 fatCol = mix(vec3(0.62, 0.36, 0.22), vec3(0.84, 0.66, 0.34), lobule);

        vec3 dermCol = mix(vec3(0.76, 0.50, 0.45), vec3(0.84, 0.62, 0.55), fbm2(p.xy * 18.0 + p.z * 12.0));
        vec3 epiCol  = vec3(0.74, 0.56, 0.48);

        albedo = epiCol * epiMask + dermCol * dermMask + fatCol * fatMask;
        // Subtle moist glistening cross-section
        rough1 = 0.28;
        rough2 = 0.11;
        f0 = 0.036;
        sssAmt = 0.42;
        sssTint = vec3(1.0, 0.28, 0.16);
    } else if (matId == MAT_VEIN_WALL) {
        // Exposed tunica adventitia / media vessel wall (pale bluish-plum fibrous collagen)
        float grain = fbm2(p.xz * 42.0 + p.y * 30.0);
        albedo = mix(vec3(0.32, 0.20, 0.26), vec3(0.46, 0.32, 0.36), grain);
        rough1 = 0.24;
        rough2 = 0.10;
        f0 = 0.04;
        sssAmt = 0.35;
        sssTint = vec3(0.85, 0.18, 0.24);
    } else {
        // MAT_VEIN_LUMEN: dark deoxygenated venous blood inside the exposed vessel bore
        albedo = vec3(0.085, 0.014, 0.024);
        rough1 = 0.16;
        rough2 = 0.07;
        f0 = 0.045;
        sssAmt = 0.15;
        sssTint = vec3(0.75, 0.08, 0.10);
    }

    // Neutral-light grayscale mode override (preserves exact surface relief & form)
    if (uLightMode == 1) {
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(mix(0.30, 0.42, sat(lum * 1.4)));
        sssTint = vec3(0.85);
        sssAmt *= 0.22;
    }

    // Wrapped diffuse + physically inspired subsurface scattering
    float ndlKey = dot(Ns, lKey);
    float ndlFill = max(dot(Ns, lFill), 0.0);
    float ndlRim = max(dot(Ns, lRim), 0.0);

    float diffKey = max(ndlKey, 0.0);
    // Warm red-shifted wrap SSS across terminator
    float wrapKey = sat((ndlKey + 0.48) / 1.48);
    vec3 sssTerm = sssAmt * sssTint * keyCol * (0.20 * sq(wrapKey) * (0.35 + 0.65 * shKey));

    // Backlit thickness approximation (strongest at thin edges and uLightMode==3)
    float backDot = sat(dot(-lKey, v));
    float fresnelRim = safePow(1.0 - sat(dot(Ns, v)), 3.2);
    float backBoost = (uLightMode == 3) ? 1.15 : 0.22;
    float thinness = sat(1.0 - max(mapDist(p - lKey * 0.16), -0.22) * -4.2);
    vec3 backSSS = sssAmt * sssTint * keyCol * backBoost * (0.25 + 0.75 * backDot) * (0.35 + 0.65 * fresnelRim) * (0.45 + 0.55 * thinness);

    vec3 diff = albedo * (
        keyCol * (diffKey * shKey) +
        fillCol * (0.45 + 0.55 * ndlFill) +
        rimCol * (0.42 * ndlRim) +
        vec3(0.08, 0.088, 0.10) * (0.55 + 0.45 * Ns.y)
    );

    // Dual-lobe Fresnel specular (broad epidermal sheen + crisp sebum/wet clearcoat)
    float cosI = sat(dot(Ns, v));
    float F = f0 + (1.0 - f0) * safePow(1.0 - cosI, 5.0);
    vec3 refl = reflect(rd, Ns);
    vec3 envBroad = studioEnv(refl, p, rough1);
    vec3 envSharp = studioEnv(refl, p, rough2);

    float specKey = 0.55 * ggxSpec(Ns, v, lKey, rough1) + 0.45 * ggxSpec(Ns, v, lKey, rough2);
    float specRim = 0.50 * ggxSpec(Ns, v, lRim, rough2);
    vec3 specDirect = (keyCol * specKey * shKey + rimCol * specRim) * (0.25 + 0.75 * F);
    vec3 specEnv = F * (0.55 * envBroad + 0.45 * envSharp) * (0.55 + 0.45 * shKey);

    vec3 col = ao * (diff + sssTerm + backSSS) + specDirect + specEnv * ao;

    if (uLightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }
    return max(col, vec3(0.0));
}

// Studio bench surface at y = 0
vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float grain = hash31(p * 210.0) - 0.5;
    vec3 base = (uLightMode == 1) ? vec3(0.24) : vec3(0.19, 0.20, 0.22);
    base *= (1.0 + 0.025 * grain);

    float sh = benchContactShadow(p, lKey);
    // Soft studio pool of light around the specimen
    float pool = 0.42 + 0.66 * exp(-0.16 * dot(p.xz - vec2(-0.25, 0.15), p.xz - vec2(-0.25, 0.15)));
    float ndl = max(lKey.y, 0.08);
    vec3 diff = base * (keyCol * ndl * (0.28 + 0.72 * sh) + fillCol * 0.35 + vec3(0.12)) * pool;

    // Subtle matte-satin bench reflection
    vec3 refl = reflect(rd, vec3(0.0, 1.0, 0.0));
    float F = 0.022 + 0.978 * safePow(1.0 - sat(-rd.y), 5.0);
    vec3 env = studioEnv(refl, p, 0.68) * F * 0.32 * sh;

    vec3 col = diff + env;
    // Smooth studio sweep horizon fade
    float fog = smoothstep(3.2, 11.5, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.11) : vec3(0.085, 0.092, 0.105);
    col = mix(col, bg, fog);

    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return max(col, vec3(0.0));
}

// ---------- Camera & Render ----------
void getCamera(out vec3 eye, out vec3 target, out float focal) {
    float drift = (uTime > 0.0) ? (0.04 * sin(uTime * 0.45)) : 0.0;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on Y-bifurcation (shallow purple-violet vs deep cyan-blue) & cutaway rim
        eye    = vec3(0.22 + drift * 0.35, 1.08, 0.86);
        target = vec3(0.14, 0.27, 0.03);
        focal  = 4.45;
    } else {
        // Hero 3/4 elevated studio framing of full inner-wrist/forearm specimen
        eye    = vec3(-0.34 + drift, 2.02, 2.18);
        target = vec3(0.02, 0.19, 0.02);
        focal  = 3.05;
    }
}

vec3 renderSample(vec2 offset) {
    vec3 eye, target;
    float focal;
    getCamera(eye, target, focal);

    vec3 fwd = safeNorm(target - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - res) / max(1.0, min(res.y, res.x * 0.75));
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float benchT = (rd.y < -0.001) ? min(FAR, -eye.y / rd.y) : FAR;
    float hitT = traceSpecimen(eye, rd, benchT);

    if (hitT > 0.0) {
        vec3 p = eye + rd * hitT;
        vec3 n = calcNormal(p);
        float matId = classifyMat(p);
        return shadeSpecimen(p, n, rd, matId, hitT, focal);
    }

    if (benchT < FAR) {
        vec3 p = eye + rd * benchT;
        return shadeBench(p, rd);
    }

    vec3 bg = (uLightMode == 1) ? vec3(0.11) : vec3(0.085, 0.092, 0.105);
    return bg;
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp(vec3(
        (x.r * (a * x.r + b)) / max(x.r * (c * x.r + d) + e, 1e-5),
        (x.g * (a * x.g + b)) / max(x.g * (c * x.g + d) + e, 1e-5),
        (x.b * (a * x.b + b)) / max(x.b * (c * x.b + d) + e, 1e-5)
    ), 0.0, 1.0);
}

void main() {
    // 2x rotated-grid supersampling
    vec3 c0 = renderSample(vec2(-0.24,  0.18));
    vec3 c1 = renderSample(vec2( 0.24, -0.18));
    vec3 lin = 0.5 * (c0 + c1);

    // Subtle studio vignette
    vec2 q = gl_FragCoord.xy / max(uResolution, vec2(1.0)) - 0.5;
    lin *= (1.0 - 0.18 * dot(q, q));

    vec3 mapped = acesToneMap(lin * 0.90);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
