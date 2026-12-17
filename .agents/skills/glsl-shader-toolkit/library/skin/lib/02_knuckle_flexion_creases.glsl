#version 300 es
// Study 02: Knuckle Flexion Creases & Concentric Elliptical Skin Folds
// 3D arched finger knuckle specimen on a studio bench showing concentric elliptical
// dorsal skin folds over an articulated bending joint. uOpen (0..1) flexes the joint,
// compressing and deepening the concentric folds with pale tension over the bone condyle.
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

float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
vec3 sat(vec3 x) { return clamp(x, 0.0, 1.0); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float hash13(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float fbm2(vec2 p) {
    float s = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise(p);
        p = m * p * 2.04 + vec2(13.7, 29.3);
        a *= 0.5;
    }
    return s;
}

// Flexion state (0..1): uOpen drives joint arch, fold compression, and condyle tension
float getFlex() {
    float idle = (uTime != 0.0) ? 0.025 * sin(uTime * 0.9) : 0.0;
    return sat(uOpen + idle);
}

// Half-bend angle of the arched knuckle joint
float jointAlpha(float flex) {
    return mix(0.27, 0.50, flex);
}

// Articulated finger spine local frame:
// Returns vec3(s, uLat, uDors) where:
//   s     = signed arc-length along finger (0 = knuckle joint apex, <0 proximal, >0 distal)
//   uLat  = lateral coordinate across finger width
//   uDors = signed dorsal (+)/palmar (-) radial offset from spine centerline
vec3 fingerFrame(vec3 p, float flex) {
    // Slight sculptural yaw on the studio bench
    vec2 rXZ = rot2(-0.20) * p.xz;
    float px = rXZ.x;
    float pz = rXZ.y;
    float py = p.y;

    float alpha = jointAlpha(flex);
    float R = 0.56;
    float L_end = 1.24;
    float rEnd = 0.285;

    float ca = cos(alpha);
    float sa = sin(alpha);

    // Solve vertical center yC so both phalanx ends rest cleanly on bench y = 0
    float yC = 0.006 + rEnd * ca + (L_end - R * alpha) * sa - R * ca;

    float sx = (px >= 0.0) ? 1.0 : -1.0;
    float ax = abs(px);

    // Join point where the circular knuckle arc meets the straight phalanx tangent
    vec2 C = vec2(0.0, yC);
    vec2 J = C + R * vec2(sa, ca);
    vec2 T = vec2(ca, -sa);
    vec2 Ntan = vec2(sa, ca);

    vec2 P = vec2(ax, py);
    vec2 v = P - C;
    float phi = clamp(atan(v.x, v.y + (abs(v.y) < 1e-6 ? 1e-6 : 0.0)), 0.0, alpha);
    vec2 Narc = vec2(sin(phi), cos(phi));
    vec2 Parc = C + R * Narc;
    vec2 dArc = P - Parc;

    float along = max(dot(P - J, T), 0.0);
    vec2 Ptan = J + along * T;
    vec2 dTan = P - Ptan;

    float sAbs, uDors;
    if (dot(dTan, dTan) < dot(dArc, dArc)) {
        sAbs = R * alpha + along;
        uDors = dot(dTan, Ntan);
    } else {
        sAbs = phi * R;
        uDors = dot(dArc, Narc);
    }

    return vec3(sx * sAbs, pz, uDors);
}

// Knuckle surface relief evaluation (concentric elliptical dorsal folds + condyle + skin furrows)
// Returns vec4(sdfDisplacement, creaseDepthMask, condyleTensionMask, furrowMask)
vec4 knuckleRelief(vec3 q, float flex) {
    float s = q.x;
    float uLat = q.y;
    float uDors = q.z;

    // Dorsal mask: 1 on top of knuckle, smoothly tapering around lateral flanks
    float dorsalMask = smoothstep(-0.06, 0.24, uDors);
    // Transverse dorsal arc coordinate wrapping around the upper half of the finger
    float arcLat = atan(uLat, max(uDors, 0.04) + 0.09) * 0.36;

    // 1. Underlying bicondylar bone prominence (twin-lobed head of proximal phalanx)
    float condyleLong = exp(-sq(s / 0.24));
    float condyleTwin = exp(-sq((abs(uLat) - 0.115) / 0.11)) * 0.72 + 0.45 * exp(-sq(uLat / 0.16));
    float condyleBump = dorsalMask * condyleLong * condyleTwin;
    // Pale vascular tension over the stretched condyle increases strongly with flexion
    float condyleTension = sat(condyleBump * mix(0.45, 1.15, flex));

    // 2. Concentric Elliptical Dorsal Skin Folds
    // Major axis is transverse (across finger), minor axis is longitudinal (compresses with flex)
    float rxE = mix(0.39, 0.30, flex);
    float ryE = 0.46;

    // Organic biological warp so ellipses wobble and pinch like real living skin
    vec2 wCoord = vec2(s, arcLat);
    vec2 eWarp = vec2(
        vnoise(wCoord * 4.2 + vec2(2.4, 7.1)) - 0.5,
        vnoise(wCoord * 4.2 + vec2(11.3, 4.6)) - 0.5
    ) * 0.085;

    vec2 ePos = vec2(s / rxE, arcLat / ryE) + eWarp;
    float rE = length(ePos);
    float angE = atan(ePos.y, ePos.x + 1e-6);

    // Subtle anatomical oval asymmetry (proximal vs distal fold spacing)
    float asym = 1.0 + 0.07 * sin(angE) + 0.05 * cos(2.0 * angE);
    float rMod = rE * asym;

    // 5-6 crisp nested concentric elliptical rings surrounding a central condyle oval island
    float ringFreq = mix(4.35, 5.45, flex);
    // Subtle organic phase modulation so rings breathe and pinch naturally
    float phaseMod = 0.14 * (vnoise(vec2(angE * 1.6, rMod * 3.8) + 3.1) - 0.5);
    float ringPos = rMod * ringFreq + phaseMod;

    // Sharp V-trough crease profile (0 at tucked crease bottom, 1 at convex pillow crest)
    float triRaw = abs(fract(ringPos) - 0.5) * 2.0;
    float tri = sqrt(triRaw * triRaw + 0.004) - sqrt(0.004);

    // Tightly pinched crease valleys + plump flat-topped convex skin pillows
    float creaseWidth = mix(0.23, 0.18, flex);
    float creaseVal = exp(-sq(tri / creaseWidth));
    float pillowVal = smoothstep(0.06, 0.76, tri);

    // Secondary finer nested sub-crease between major outer rings
    float subTri = abs(fract(ringPos * 2.0 + 0.5) - 0.5) * 2.0;
    float subCrease = exp(-sq(subTri / 0.18)) * 0.30 * smoothstep(0.40, 1.05, rMod);

    // Radial envelope: taut central island over the bone condyle, peak folds across rMod 0.18..1.32
    float centerIsland = smoothstep(0.11, 0.24, rMod);
    float outerFade = 1.0 - smoothstep(1.08, 1.56, rMod);
    // Stronger on dorsum, tapering smoothly around lateral flanks
    float foldEnv = dorsalMask * centerIsland * outerFade;

    float creaseMask = sat((creaseVal + subCrease) * foldEnv);

    // Transverse lateral/distal secondary flexion lines flanking the main ellipse
    float latZone = smoothstep(0.50, 1.10, abs(s)) * (1.0 - smoothstep(1.06, 1.32, abs(s))) * dorsalMask;
    float transTri = abs(fract(s * mix(4.2, 5.2, flex) + 0.18 * vnoise(vec2(s * 5.0, arcLat * 6.0))) - 0.5) * 2.0;
    float transCrease = exp(-sq(transTri / 0.22)) * latZone * 0.52;

    // Palmar underside joint flexion crease (at s ≈ 0, uDors < 0)
    float palmarMask = smoothstep(0.04, -0.18, uDors);
    float palmarCrease = palmarMask * exp(-sq(s / 0.055)) * (0.72 + 0.28 * flex);

    // 3. Surrounding fine triangulated Langer skin furrows across the phalanges
    vec2 skinUV = vec2(s * 6.8, arcLat * 8.2);
    vec2 skWarp = vec2(vnoise(skinUV * 0.65 + 1.2), vnoise(skinUV * 0.65 + 6.8)) * 0.22;
    vec2 sp = skinUV + skWarp;
    float lf1 = abs(fract((sp.x * 0.86 + sp.y * 0.50) * 1.15) - 0.5) * 2.0;
    float lf2 = abs(fract((sp.x * 0.86 - sp.y * 0.50) * 1.15) - 0.5) * 2.0;
    float langer = (1.0 - min(smoothstep(0.0, 0.24, lf1), smoothstep(0.0, 0.24, lf2)));
    // Attenuate micro-furrows inside deepest fold troughs and over taut stretched condyle
    langer *= (1.0 - 0.60 * creaseMask) * (1.0 - 0.35 * condyleTension);

    // Combine net 3D SDF displacement (Lipschitz-safe with 0.48 step factor)
    float creaseDepth = mix(0.022, 0.032, flex);
    float pillowLift  = mix(0.0085, 0.0135, flex);
    float disp = 0.0;
    disp += 0.022 * flex * condyleBump;            // bone condyle pushing under skin
    disp += pillowLift * pillowVal * foldEnv;       // compressed convex skin pillows
    disp -= creaseDepth * creaseMask;               // crisp deep concentric elliptical creases
    disp -= 0.011 * transCrease;                    // flanking transverse lines
    disp -= 0.022 * palmarCrease;                   // palmar joint crease
    disp -= 0.0048 * langer;                        // phalangeal Langer micro-furrows

    // Also blend subtle crest tension on compressed fold pillows
    float totalTension = sat(condyleTension + 0.30 * pillowVal * foldEnv * flex);

    return vec4(disp, sat(creaseMask + transCrease * 0.72 + palmarCrease * 0.82), totalTension, langer);
}

// Distance-only scene query: vec2(distance, matID)
// matID: 1.0 = dorsal/palmar finger skin, 2.0 = beveled anatomical cut ends
vec2 mapScene(vec3 p) {
    float flex = getFlex();
    vec3 q = fingerFrame(p, flex);
    float s = q.x;
    float uLat = q.y;
    float uDors = q.z;

    // Anatomical finger cross-section radii along the phalanx
    float proxTaper = mix(1.05, 0.93, sat(s * 0.42 + 0.5));
    // Subtle joint capsule widening at s ≈ 0
    float jointSwell = 1.0 + 0.095 * exp(-sq(s / 0.34));
    float rxLat  = 0.335 * proxTaper * jointSwell;
    float ryDors = 0.285 * proxTaper * (1.0 + 0.045 * exp(-sq(s / 0.32)));

    // Subtle palmar pad flattening on the underside
    float palmarFlat = (uDors < 0.0) ? 0.94 : 1.0;
    vec2 rad = vec2(rxLat, ryDors * palmarFlat);

    // Base smooth finger cylinder SDF
    vec2 normCS = vec2(uLat, uDors) / max(rad, vec2(1e-4));
    float dTube = (length(normCS) - 1.0) * min(rad.x, rad.y);

    // Beveled anatomical endcaps at |s| = L_end
    float L_end = 1.24;
    float dCaps = abs(s) - L_end;
    float bevelR = 0.042;
    vec2 wCap = max(vec2(dTube + bevelR, dCaps + bevelR), 0.0);
    float dBase = length(wCap) + min(max(dTube + bevelR, dCaps + bevelR), 0.0) - bevelR;

    // Keep bottom strictly above bench y = 0
    dBase = max(dBase, -p.y + 0.002);

    // Smoothly faded 3D meso-folds (strictly C1 continuous, zero SDF jump for softShadow)
    float skinMask = smoothstep(-0.08, -0.01, dCaps);
    float reliefFade = skinMask * smoothstep(0.18, 0.03, abs(dBase));
    float dFinal = dBase;
    if (reliefFade > 0.001) {
        vec4 rel = knuckleRelief(q, flex);
        dFinal = dBase - rel.x * reliefFade;
    }

    float matId = (dCaps > dTube + 0.005) ? 2.0 : 1.0;
    return vec2(dFinal * 0.48, matId);
}

float mapDist(vec3 p) {
    return mapScene(p).x;
}

vec3 calcNormal(vec3 p, float t) {
    float eps = max(0.00055, 0.00028 * t);
    vec2 e = vec2(1.0, -1.0) * 0.57735027 * eps;
    return normalize(
        e.xyy * mapDist(p + e.xyy) +
        e.yyx * mapDist(p + e.yyx) +
        e.yxy * mapDist(p + e.yxy) +
        e.xxx * mapDist(p + e.xxx)
    );
}

vec2 trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.01;
    for (int i = 0; i < 210; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapScene(p);
        float hitEps = max(0.00035, 0.00022 * t);
        if (h.x < hitEps) {
            return vec2(t, h.y);
        }
        t += max(0.00035, h.x);
        if (t > maxT) break;
    }
    return vec2(maxT, -1.0);
}

float softShadow(vec3 p, vec3 l, float maxT) {
    float t = 0.014;
    float res = 1.0;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(p + l * t);
        res = min(res, clamp(6.0 * h / max(t, 1e-4), 0.04, 1.0));
        if (res < 0.045) break;
        t += clamp(h * 0.82, 0.009, 0.16);
        if (t > maxT) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.016 * float(i * i);
        float d = mapDist(p + n * h);
        ao -= max(0.0, h - d) / max(h, 1e-4) * (0.24 / float(i));
    }
    return clamp(ao, 0.16, 1.0);
}

// Analytical studio bench contact shadow under the arched knuckle
float groundContactShadow(vec3 p, vec3 keyDir, float flex) {
    vec2 rXZ = rot2(-0.20) * p.xz;
    // Project along key light slightly; arch center is higher so penumbra widens in the middle
    float alpha = jointAlpha(flex);
    float endX = 1.18 * cos(alpha);
    float archLift = smoothstep(endX, 0.0, abs(rXZ.x)) * (0.26 + 0.24 * flex);

    vec2 shift = -keyDir.xz * (0.08 + 0.45 * archLift);
    vec2 sXZ = rot2(-0.20) * (p.xz - shift);

    float dX = abs(sXZ.x) - (endX + 0.06);
    float dZ = abs(sXZ.y) - 0.30;
    float dFoot = max(dX, dZ);
    float penumbra = 0.075 + 0.48 * archLift;
    float archShadow = 0.24 + 0.76 * smoothstep(-penumbra, penumbra, dFoot);

    // Extra tight grounding contact right where the two ends rest on the bench
    float dEndL = length((rXZ - vec2(-endX + 0.08, 0.0)) / vec2(0.24, 0.31)) - 1.0;
    float dEndR = length((rXZ - vec2( endX - 0.08, 0.0)) / vec2(0.24, 0.31)) - 1.0;
    float endContact = smoothstep(-0.12, 0.25, min(dEndL, dEndR));

    return archShadow * (0.42 + 0.58 * endContact);
}

// Procedural studio sky with overhead key softbox, cool side fill strip & negative-fill flags
vec3 studioSky(vec3 d, vec3 p, float rough) {
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;

    vec3 baseLow = mix(vec3(0.032, 0.036, 0.044), vec3(0.040), neutral);
    vec3 baseHigh = mix(vec3(0.22, 0.25, 0.29), vec3(0.26), neutral);
    vec3 c = mix(baseLow, baseHigh, smoothstep(-0.20, 0.85, d.y));

    vec3 a = normalize(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.16, a.y);
    float blur = 0.08 + rough * 0.85;
    float above = smoothstep(0.04, 0.24, a.y);

    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.48) - 0.62, abs(uv.y + 0.30) - 0.78));
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.32) - 0.19, abs(uv.y - 0.24) - 1.48));
    float negFlag  = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.55) - 0.26, abs(uv.x) - 1.65));

    float az = atan(a.z, a.x + 1e-7);
    float sideWindow = exp(-sq((az + 0.90) / (0.11 + rough * 0.52))) *
                       smoothstep(-0.55, -0.10, a.y) * (1.0 - smoothstep(0.42, 0.78, a.y));

    vec3 keyCol = mix(vec3(1.85, 1.74, 1.60), vec3(1.75), neutral);
    vec3 rimCol = mix(vec3(1.25, 1.48, 1.80), vec3(1.45), neutral);
    vec3 winCol = mix(vec3(1.15, 1.24, 1.35), vec3(1.20), neutral);

    if (uLightMode == 2) {
        keyPanel *= 0.20;
        sideWindow *= 2.4;
    } else if (uLightMode == 3) {
        keyPanel *= 0.18;
        rimStrip *= 2.2;
        c *= 0.45;
    }

    c += winCol * sideWindow * 0.65;
    return c * (1.0 - 0.78 * negFlag * above) + above * (keyCol * keyPanel + rimCol * rimStrip);
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = normalize(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.008, pow(max(rough, 0.05), 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.0, (a2 / max(denom, 1e-5)) * ndl / max(4.0 * (ndl + 0.14) * (ndv + 0.14), 1e-4));
}

void getLightRig(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = normalize(vec3(-2.1, 3.6, 2.2) - p * 0.2);
        keyCol  = vec3(1.25);
        fillDir = normalize(vec3(2.8, 1.8, 0.8));
        fillCol = vec3(0.32);
        rimDir  = normalize(vec3(0.6, 1.9, -2.9));
        rimCol  = vec3(0.45);
    } else if (uLightMode == 2) {
        // Grazing raking light skimming along the finger axis to sculpt concentric folds
        keyDir  = normalize(vec3(-3.6, 0.88, 0.65));
        keyCol  = vec3(1.68, 1.52, 1.34);
        fillDir = normalize(vec3(2.4, 1.1, 1.4));
        fillCol = vec3(0.14, 0.17, 0.22);
        rimDir  = normalize(vec3(1.1, 0.9, -2.8));
        rimCol  = vec3(0.32, 0.38, 0.46);
    } else if (uLightMode == 3) {
        // Backlit / rim light showing thin skin-fold transmission and arched silhouette
        keyDir  = normalize(vec3(-0.9, 1.45, -3.4));
        keyCol  = vec3(1.95, 1.62, 1.35);
        fillDir = normalize(vec3(-1.8, 2.1, 2.4));
        fillCol = vec3(0.16, 0.19, 0.24);
        rimDir  = normalize(vec3(2.4, 1.1, -2.5));
        rimCol  = vec3(1.15, 1.30, 1.48);
    } else {
        // 0: Studio hero lighting
        keyDir  = normalize(vec3(-2.1, 3.5, 2.2) - p * 0.2);
        keyCol  = vec3(1.32, 1.22, 1.10);
        fillDir = normalize(vec3(2.8, 1.7, 0.7));
        fillCol = vec3(0.28, 0.35, 0.44);
        rimDir  = normalize(vec3(0.6, 1.8, -3.0));
        rimCol  = vec3(0.55, 0.62, 0.72);
    }
}

vec3 shadeKnuckle(vec3 p, vec3 n, vec3 rd, float t, float matId) {
    vec3 v = -rd;
    float flex = getFlex();
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + n * 0.003, keyDir, 2.8);
    float ao = calcAO(p, n);

    vec3 q = fingerFrame(p, flex);
    vec4 rel = knuckleRelief(q, flex);
    float creaseMask = rel.y;
    float condyleTension = rel.z;
    float langer = rel.w;

    // Tier 3: fwidth-filtered tertiary dermal micro-lines & dry knuckle scale grain
    float arcLat = atan(q.y, max(q.z, 0.04) + 0.09) * 0.36;
    float ph1 = (q.x * 52.0 + arcLat * 24.0) + 1.4 * vnoise(vec2(q.x, arcLat) * 14.0);
    float ph2 = (q.x * 26.0 - arcLat * 58.0) + 1.4 * vnoise(vec2(q.x, arcLat) * 16.0 + 5.2);
    float fw1 = min(fwidth(ph1), 8.0);
    float fw2 = min(fwidth(ph2), 8.0);
    float res1 = 1.0 - smoothstep(0.65, 2.4, fw1);
    float res2 = 1.0 - smoothstep(0.65, 2.4, fw2);
    float microGrain = 0.55 * res1 * sin(ph1) + 0.45 * res2 * sin(ph2);

    if (matId < 1.5) {
        vec3 t1 = normalize(cross(n, vec3(0.0, 0.0, 1.0) + vec3(0.01, 0.0, 0.0)));
        vec3 t2 = cross(n, t1);
        float microAmp = 0.048 * (1.0 - 0.55 * creaseMask) * (1.0 - 0.30 * condyleTension);
        n = normalize(n + microAmp * (res1 * cos(ph1) * t1 + res2 * cos(ph2) * t2));
    }

    vec3 albedo;
    float roughTight;
    float roughBroad;
    float sheenW;
    vec3 sssTint;

    if (matId > 1.5) {
        // 2.0: Beveled anatomical phalanx cut end (epidermis rim -> dermis -> subdermal fascia -> bone core)
        float rNorm = length(vec2(q.y / 0.32, q.z / 0.27));
        float tissueNoise = fbm2(vec2(q.y, q.z) * 18.0 + sign(q.x) * 3.0);
        vec3 boneCol   = vec3(0.76, 0.71, 0.62) * (0.92 + 0.14 * tissueNoise);
        vec3 fasciaCol = vec3(0.62, 0.34, 0.28) * (0.88 + 0.24 * tissueNoise);
        vec3 epiCol    = vec3(0.65, 0.44, 0.34);

        albedo = mix(boneCol, fasciaCol, smoothstep(0.32, 0.44, rNorm));
        albedo = mix(albedo, epiCol, smoothstep(0.84, 0.96, rNorm));
        roughTight = 0.34;
        roughBroad = 0.64;
        sheenW = 0.30;
        sssTint = vec3(0.95, 0.34, 0.20);
    } else {
        // 1.0: Living knuckle skin with hyperpigmented creases + pale vascular tension over condyle
        float mottle = fbm2(vec2(q.x, arcLat) * 3.5 + vec2(2.1, 6.4));
        float hemMottle = fbm2(vec2(q.x, arcLat) * 5.2 + vec2(8.7, 1.9));

        vec3 skinBase = vec3(0.68, 0.46, 0.35);
        skinBase *= mix(vec3(0.93, 0.88, 0.84), vec3(1.06, 1.03, 0.99), mottle);
        // Subtle rosy capillary warmth over the knuckle joint perimeter
        float jointFlush = exp(-sq(q.x / 0.55)) * smoothstep(-0.05, 0.22, q.z);
        skinBase = mix(skinBase, vec3(0.73, 0.39, 0.31), 0.20 * jointFlush * (0.5 + 0.5 * hemMottle));

        // Darker, slightly rosier-brown keratin pigmentation inside deep flexion creases
        vec3 creaseCol = skinBase * vec3(0.60, 0.46, 0.40);
        albedo = mix(skinBase, creaseCol, 0.72 * creaseMask);
        albedo = mix(albedo, skinBase * vec3(0.80, 0.71, 0.65), 0.35 * langer);

        // Pale vascular blanching (capillary compression) over stretched bone condyle & taut crests
        vec3 paleBlanch = vec3(0.80, 0.68, 0.58);
        albedo = mix(albedo, paleBlanch, 0.46 * condyleTension * (1.0 - 0.85 * creaseMask));
        albedo *= (1.0 + 0.022 * microGrain);

        // Stretched skin over the condyle is slightly smoother/glossier; deep creases are matte
        roughTight = mix(0.24, 0.17, condyleTension) + 0.18 * creaseMask;
        roughBroad = 0.54 + 0.12 * creaseMask;
        sheenW = mix(0.55, 0.82, condyleTension) * (1.0 - 0.75 * creaseMask);
        sssTint = vec3(1.00, 0.34, 0.18);
    }

    // Stronger cavity occlusion inside pinched concentric knuckle creases
    float creaseAO = 1.0 - 0.58 * creaseMask;
    ao *= creaseAO;

    if (uLightMode == 1) {
        // Neutral-light grayscale for pure 3D form/crease/specular verification
        albedo = vec3(0.45) * (1.0 - 0.34 * creaseMask) * (1.0 + 0.12 * condyleTension);
        sssTint = vec3(0.32);
    }

    // Two-layer Hemoglobin / Melanin Subsurface Scattering
    float ndl = dot(n, keyDir);
    float ndlClamped = max(ndl, 0.0);

    vec3 wrap = (uLightMode == 1) ? vec3(0.18) : vec3(0.48, 0.24, 0.14);
    vec3 diffKey = max(vec3(0.0), (ndl + wrap) / (1.0 + wrap));
    vec3 shRGB = mix(vec3(sh), pow(vec3(max(sh, 0.01)), vec3(0.62, 0.88, 1.04)), (uLightMode == 1) ? 0.0 : 0.72);

    // Subsurface transmission through folded skin ridges
    float sss1 = mapDist(p + keyDir * 0.05);
    float sss2 = mapDist(p + keyDir * 0.13);
    float thinness = sat((sss1 / 0.05) * 0.5 + (sss2 / 0.13) * 0.5);
    float backLit = pow(max(sat(dot(v, -keyDir + n * 0.45)), 1e-5), 3.0);
    vec3 sssGlow = sssTint * keyCol * (0.14 * (1.0 - ndlClamped) * shRGB + 0.40 * backLit * thinness);
    if (uLightMode == 3) {
        sssGlow *= 2.5;
    }

    float ndFill = max(dot(n, fillDir) * 0.5 + 0.5, 0.0);
    float ndRim  = max(dot(n, rimDir), 0.0);
    vec3 hemiAmb = mix(vec3(0.055, 0.050, 0.055), vec3(0.155, 0.162, 0.175), 0.5 + 0.5 * n.y);
    if (uLightMode == 3) hemiAmb *= 0.45;

    vec3 diffuse = albedo * (
        keyCol * diffKey * shRGB * 0.92 +
        fillCol * ndFill * 0.55 +
        rimCol * ndRim * 0.35 +
        hemiAmb
    ) + albedo * sssGlow;

    // Dual-lobe Dielectric Specular (F0 = 0.028)
    float cosI = sat(dot(n, v));
    float fresnel = 0.028 + 0.972 * pow(max(1.0 - cosI, 1e-5), 5.0);
    float sheen = pow(max(1.0 - cosI, 1e-5), 3.8) * (0.15 + 0.12 * (1.0 - creaseMask));

    vec3 refl = reflect(rd, n);
    vec3 envTight = studioSky(refl, p, roughTight);
    vec3 envBroad = studioSky(refl, p, roughBroad);

    float specKeyTight = ggxSpec(n, v, keyDir, roughTight) * sh;
    float specKeyBroad = ggxSpec(n, v, keyDir, roughBroad) * sh;
    float specFill     = ggxSpec(n, v, fillDir, roughBroad);
    float specRim      = ggxSpec(n, v, rimDir, roughTight);

    vec3 specDirect = keyCol * (sheenW * specKeyTight * 0.65 + specKeyBroad * 0.35) +
                      fillCol * specFill * 0.45 +
                      rimCol * specRim * (uLightMode == 3 ? 1.45 : 0.55);
    vec3 specEnv = mix(envBroad, envTight, sheenW * 0.72) * (0.45 + 0.55 * sh);

    vec3 col = ao * diffuse + fresnel * (specEnv * 0.68 + specDirect) + sheen * (rimCol * 0.28 + keyCol * 0.10 * sh);
    return max(col, vec3(0.0));
}

vec3 shadeBench(vec3 p, vec3 rd) {
    float flex = getFlex();
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float grain = hash13(p * 220.0) - 0.5;
    vec3 baseCol = (uLightMode == 1)
        ? vec3(0.24) * (1.0 + 0.015 * grain)
        : vec3(0.20, 0.21, 0.23) * (1.0 + 0.018 * grain);

    float contact = groundContactShadow(p, keyDir, flex);
    float raySh = softShadow(p + vec3(0.0, 0.005, 0.0), keyDir, 3.2);
    float sh = min(contact, 0.26 + 0.74 * raySh);

    float r2 = dot(p.xz - vec2(-0.15, 0.12), p.xz - vec2(-0.15, 0.12));
    float pool = 0.46 + 0.62 * exp(-0.17 * r2);

    vec3 n = vec3(0.0, 1.0, 0.0);
    float spec = ggxSpec(n, -rd, keyDir, 0.58) * sh * 0.12;
    vec3 env = studioSky(reflect(rd, n), p, 0.65) * 0.035 * sh;

    vec3 col = baseCol * (0.28 + 0.72 * sh) * pool * (uLightMode == 3 ? 0.55 : 1.0) + keyCol * spec + env;
    float fog = smoothstep(5.5, 16.0, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.10) : vec3(0.075, 0.082, 0.095);
    return mix(col, bg, fog);
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return sat((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)));
}

vec3 render(vec2 offset) {
    float flex = getFlex();
    // Slight camera target lift as the knuckle flexes upward
    float apexLift = 0.18 * flex;

    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up directly onto the concentric dorsal knuckle folds & condyle
        eye   = vec3(0.32, 1.62 + apexLift, 1.08);
        at    = vec3(0.00, 0.78 + apexLift, 0.00);
        focal = 3.65;
    } else {
        // Hero 3/4 elevated macro framing showing full arched finger knuckle + grounded ends
        eye   = vec3(0.62, 2.25 + 0.10 * flex, 2.75);
        at    = vec3(0.00, 0.46 + 0.08 * flex, 0.00);
        focal = 2.55;
    }

    vec3 fwd = normalize(at - eye);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float scale = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / scale;
    vec3 rd = normalize(focal * fwd + uv.x * right + uv.y * up);

    float groundT = (rd.y < -0.001) ? min(FAR, -eye.y / rd.y) : FAR;
    vec2 hit = trace(eye, rd, groundT);

    if (hit.y < 0.0) {
        if (groundT >= FAR) {
            return (uLightMode == 1) ? vec3(0.10) : vec3(0.075, 0.082, 0.095);
        }
        vec3 gp = eye + rd * groundT;
        return shadeBench(gp, rd);
    }

    vec3 p = eye + rd * hit.x;
    vec3 n = calcNormal(p, hit.x);
    return shadeKnuckle(p, n, rd, hit.x, hit.y);
}

void main() {
    vec3 c0 = render(vec2(-0.24, 0.18));
    vec3 c1 = render(vec2( 0.24,-0.18));
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));
    float expScale = (uLightMode == 2 || uLightMode == 3) ? 1.04 : 0.86;
    vec3 mapped = acesToneMap(linear * expScale);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(sat(srgb), 1.0);
}
