#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-06-copper-wire-wool
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 06 · copperWireWool — Curled copper wire wool scouring pad
// =============================================================================
// Physical & literature grounding:
//   - Architecture: dense opaque metallic wool pad built from 6 interlaced,
//     pole-free rotated 3D curled copper wire shells (zero smooth solid core,
//     zero bounding-box cut ends) plus 28 smooth analytic outer wire curls
//     whose endpoints tuck back into the pad interior.
//   - Primary references:
//     * Johnson & Christy (1972), "Optical Constants of the Noble Metals",
//       Phys. Rev. B 6(12) — complex refractive index of copper (n, k) yielding
//       high reddish-gold F0 (~0.95, 0.64, 0.54) and grazing white-gold edge.
//     * Gulbrandsen (2014), "Artist Friendly Metallic Fresnel", JCGT 3(4) —
//       conductor Fresnel parameterization with edge-tint transition.
//     * Ward (1992) / Kajiya & Kay (1989) — anisotropic stretched cylindrical
//       specular highlights along drawn metallic wire tangents.
//
// Optical approximations (explicit):
//   - Inter-coil multiple metallic bounce inside deep crevices is approximated
//     with a warm squared-reflectance (F0 * F0) cavity bounce modulated by
//     radial shell depth and an analytic short-range AO march, rather than
//     tracing multi-bounce specular paths.
//   - Interior shells use hard min-union between independent rotated wire
//     families (never smooth-union) so crossing copper strands remain crisp
//     and tubular without melted webbing at intersections.
//
// Documented entry points:
//   vec3  curlWarp(vec3 p, float seed)
//   float shellWireLayer(vec3 p, float shellR, float freq, float phase, float wireR,
//                        out vec3 tanDir, out float layerId)
//   float copperPadSDF(vec3 p, out vec3 wireTan, out float wireId, out float depthAO)
//   vec3  evalStrayCoil(int id, float s, float seed, out vec3 tanDir, out float rad)
//   vec3  shadeCopper(vec3 p, vec3 N, vec3 T, vec3 V, float ao, float idHash, LightRig rig)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit, 4=Custom),
//   uLightDir, uInternalLight (warm rim accent), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Strand ID, 3=Depth AO)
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
const vec3  PAD_RAD = vec3(0.84, 0.50, 0.64);
const int   NUM_STRAY_COILS = 28;

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}
vec3 hash31(float p) {
    vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}

// Smooth divergence-free-like 3D curl warp for organic wire kinks
vec3 curlWarp(vec3 p, float seed) {
    float s = seed * 1.37;
    vec3 w1 = vec3(
        sin(p.y * 3.1 + p.z * 2.3 + s),
        sin(p.z * 3.3 - p.x * 2.5 + s + 1.7),
        sin(p.x * 2.9 + p.y * 2.7 + s + 3.4)
    );
    vec3 w2 = vec3(
        cos(p.z * 6.4 + p.x * 4.8 + s * 1.4),
        cos(p.x * 6.1 - p.y * 5.2 + s * 1.4 + 2.1),
        cos(p.y * 5.8 + p.z * 4.9 + s * 1.4 + 4.3)
    );
    return w1 * 0.68 + w2 * 0.32;
}

// Pole-free closed curled wire rings on a spherical shell of radius `shellR`.
// Uses pure latitude bands (u = theta * freq + smooth 3D crimp) with NO phi-twist
// singularity, so rings never pinch or form triangular webs at the poles.
float shellWireLayer(vec3 p, float shellR, float freq, float phase, float wireR,
                     out vec3 tanDir, out float layerId) {
    float r = max(length(p), 1e-4);
    vec3 n = p / r;

    float theta = acos(clamp(n.y, -1.0, 1.0));
    // Smooth 3D crimp bends each ring organically in latitude & radius
    float crimp = 0.55 * sin(n.x * 7.5 + n.z * 6.2 + phase)
                + 0.32 * cos(n.z * 12.5 - n.x * 10.0 + phase * 1.7);
    float u = theta * freq + crimp + phase;
    float idx = floor(u / TAU + 0.5);
    float du = u - idx * TAU;

    // Meridian arc distance to nearest ring centerline
    float arcD = (du / freq) * shellR;
    // Gentle radial undulation so neighbouring rings weave over/under
    float radWave = 0.024 * sin(n.x * 9.0 - n.z * 8.0 + idx * 2.1 + phase);
    float dr = r - (shellR + radWave);

    // Drawn flat-oval wire wool cross-section
    float dTube = length(vec2(arcD, dr * 1.18)) - wireR;

    // Tangent along the ring (azimuthal + crimp slope)
    vec3 ePhi = normalize(vec3(-n.z, 0.0, n.x) + vec3(1e-5, 0.0, 0.0));
    vec3 eTheta = cross(n, ePhi);
    float slope = 0.25 * cos(n.x * 7.5 + n.z * 6.2 + phase);
    tanDir = normalize(ePhi + eTheta * slope + n * (0.12 * cos(n.x * 9.0 - n.z * 8.0 + idx * 2.1 + phase)));
    layerId = fract(idx * 0.217 + phase * 0.37);
    return dTube;
}

// Fixed orthonormal 3D rotations so 6 nested shells interlace in all directions
vec3 rotA(vec3 p) {
    float c = 0.5736, s = 0.8192;
    p = vec3(p.x, c * p.y - s * p.z, s * p.y + c * p.z);
    float c2 = 0.8480, s2 = 0.5299;
    return vec3(c2 * p.x - s2 * p.y, s2 * p.x + c2 * p.y, p.z);
}
vec3 rotB(vec3 p) {
    float c = 0.4695, s = -0.8829;
    p = vec3(c * p.x - s * p.y, s * p.x + c * p.y, p.z);
    float c2 = 0.6691, s2 = 0.7431;
    return vec3(c2 * p.x + s2 * p.z, p.y, -s2 * p.x + c2 * p.z);
}
vec3 rotC(vec3 p) {
    float c = 0.7660, s = 0.6428;
    p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z);
    float c2 = 0.3420, s2 = -0.9397;
    return vec3(p.x, c2 * p.y - s2 * p.z, s2 * p.y + c2 * p.z);
}

// Dense multi-layer copper wire wool pad SDF (6 interlaced wire shells + deeply occluded micro-grooved core)
float copperPadSDF(vec3 p, out vec3 wireTan, out float wireId, out float depthAO) {
    vec3 u = p / PAD_RAD;
    float rNorm = length(u);

    if (rNorm > 1.24) {
        wireTan = vec3(1.0, 0.0, 0.0);
        wireId = 0.0;
        depthAO = 1.0;
        return (rNorm - 1.12) * 0.46;
    }

    // Smooth organic pad distortion
    vec3 w = u + 0.075 * curlWarp(u * 2.2, uSeed);
    float rW = length(w);

    // Deeply buried inner wire-mass floor (rW = 0.48) with fine wire corrugation so zero light leaks through
    float coreRipple = 0.014 * sin(w.x * 38.0 + w.y * 26.0) * cos(w.z * 34.0 - w.x * 22.0);
    float dBest = (rW - 0.48 + coreRipple) * 0.46;
    wireTan = normalize(cross(w, vec3(0.4, 1.0, 0.25)) + vec3(1e-5));
    wireId = 0.05;

    // 6 concentric rotated wire shells (outer 0.96 down to inner 0.56)
    // Hard min-union preserves crisp individual wire cross-sections with zero melted webbing
    vec3 t0; float id0;
    float d0 = shellWireLayer(w, 0.96, 22.0, 0.7 + uSeed, 0.0115, t0, id0) * 0.46;
    if (d0 < dBest) { dBest = d0; wireTan = t0; wireId = 0.14 + 0.14 * id0; }

    vec3 w1 = rotA(w);
    vec3 t1; float id1;
    float d1 = shellWireLayer(w1, 0.90, 24.0, 2.1 + uSeed * 1.3, 0.0115, t1, id1) * 0.46;
    if (d1 < dBest) { dBest = d1; wireTan = t1; wireId = 0.28 + 0.14 * id1; }

    vec3 w2 = rotB(w);
    vec3 t2; float id2;
    float d2 = shellWireLayer(w2, 0.83, 26.0, 3.8 + uSeed * 1.7, 0.0115, t2, id2) * 0.46;
    if (d2 < dBest) { dBest = d2; wireTan = t2; wireId = 0.42 + 0.14 * id2; }

    vec3 w3 = rotC(w);
    vec3 t3; float id3;
    float d3 = shellWireLayer(w3, 0.75, 28.0, 5.2 + uSeed * 2.1, 0.0120, t3, id3) * 0.46;
    if (d3 < dBest) { dBest = d3; wireTan = t3; wireId = 0.56 + 0.14 * id3; }

    vec3 w4 = rotA(w2);
    vec3 t4; float id4;
    float d4 = shellWireLayer(w4, 0.66, 30.0, 1.4 + uSeed * 0.9, 0.0125, t4, id4) * 0.46;
    if (d4 < dBest) { dBest = d4; wireTan = t4; wireId = 0.70 + 0.14 * id4; }

    vec3 w5 = rotB(w3);
    vec3 t5; float id5;
    float d5 = shellWireLayer(w5, 0.56, 32.0, 4.5 + uSeed * 2.5, 0.0135, t5, id5) * 0.46;
    if (d5 < dBest) { dBest = d5; wireTan = t5; wireId = 0.84 + 0.14 * id5; }

    // Strong depth occlusion: inner layers drop to dark bronze cavities
    depthAO = pow(smoothstep(0.46, 0.98, rW), 1.45);
    return dBest;
}

float copperPadSDFOnly(vec3 p) {
    vec3 t; float id, ao;
    return copperPadSDF(p, t, id, ao);
}

vec3 copperNormal(vec3 p) {
    vec2 e = vec2(0.0012, -0.0012);
    return normalize(
        e.xyy * copperPadSDFOnly(p + e.xyy) +
        e.yyx * copperPadSDFOnly(p + e.yyx) +
        e.yxy * copperPadSDFOnly(p + e.yxy) +
        e.xxx * copperPadSDFOnly(p + e.xxx)
    );
}

// ------------------------------------------------------------------ analytic smooth outer stray curls
// 28 fine smooth copper curls arching out of the pad silhouette and tucking cleanly back in
vec3 evalStrayCoil(int id, float s, float seed, out vec3 tanDir, out float rad) {
    float fid = float(id);
    vec3 r1 = hash31(fid * 1.91 + seed * 13.7 + 1.3);
    vec3 r2 = hash31(fid * 3.47 + seed * 7.9 + 5.1);

    float y = 1.0 - 2.0 * ((fid + 0.5) / float(NUM_STRAY_COILS));
    float rXY = sqrt(max(1.0 - y * y, 0.0));
    float phi = fid * 2.39996323 + (r1.x - 0.5) * 0.28;
    vec3 nDir = normalize(vec3(cos(phi) * rXY, y * 0.84, sin(phi) * rXY));
    vec3 uAx = normalize(abs(nDir.y) < 0.9 ? cross(nDir, vec3(0.0, 1.0, 0.0)) : cross(nDir, vec3(1.0, 0.0, 0.0)));
    vec3 vAx = cross(nDir, uAx);

    float span = 0.62 + 0.42 * r1.y;
    float arch = sin(s * PI);
    float baseR = mix(0.76, 1.06 + 0.12 * r1.z, pow(arch, 0.72));

    // Gentle organic spring curl (0.7..1.25 turns -> completely smooth over 14 segments)
    float turns = (0.72 + 0.55 * r2.x) * TAU;
    float coilPhase = s * turns + r2.y * TAU;
    float coilAmp = (0.036 + 0.028 * r2.z) * arch;

    vec3 baseDir = normalize(nDir * cos((s - 0.5) * span) + uAx * sin((s - 0.5) * span));
    vec3 pos = baseDir * (PAD_RAD * baseR)
             + (uAx * cos(coilPhase) + vAx * sin(coilPhase)) * coilAmp;

    float ds = 0.008;
    float s2 = min(s + ds, 1.0);
    float arch2 = sin(s2 * PI);
    float baseR2 = mix(0.76, 1.06 + 0.12 * r1.z, pow(arch2, 0.72));
    float coilPhase2 = s2 * turns + r2.y * TAU;
    float coilAmp2 = (0.036 + 0.028 * r2.z) * arch2;
    vec3 baseDir2 = normalize(nDir * cos((s2 - 0.5) * span) + uAx * sin((s2 - 0.5) * span));
    vec3 pos2 = baseDir2 * (PAD_RAD * baseR2)
              + (uAx * cos(coilPhase2) + vAx * sin(coilPhase2)) * coilAmp2;

    tanDir = normalize(pos2 - pos + vec3(1e-6));
    rad = 0.0046 * (0.85 + 0.30 * r1.x);
    return pos;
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
    vec3 diff = (ro + rd * t) - (a + ab * u);
    return vec3(length(diff), t, u);
}

// ------------------------------------------------------------------ lighting rig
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
    float rimBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        // Front / Key
        rig.keyDir  = normalize(vec3(0.42, 0.58, 0.70));
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.8 * mKey;
        rig.fillDir = normalize(vec3(-0.68, 0.28, 0.65));
        rig.fillCol = vec3(0.50, 0.64, 0.85) * 0.55 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        // Grazing / Raking: bright stretched copper highlights across side coils, deep dark crevices
        rig.keyDir  = normalize(vec3(0.95, 0.22, 0.20));
        rig.keyCol  = vec3(1.00, 0.90, 0.78) * 4.6 * mKey;
        rig.fillDir = normalize(vec3(-0.65, 0.30, 0.52));
        rig.fillCol = vec3(0.40, 0.52, 0.74) * 0.24 * mFill;
        rig.rimDir  = normalize(vec3(-0.88, 0.16, -0.44));
        rig.rimCol  = vec3(0.95, 0.82, 0.68) * 0.65 * mRim;
    } else if (uLightPreset == 3) {
        // Backlit: dark opaque metallic core silhouette with blazing burnished copper rim curls
        rig.keyDir  = normalize(vec3(-0.20, 0.38, -0.90));
        rig.keyCol  = vec3(1.00, 0.88, 0.72) * (4.4 + 1.5 * rimBoost) * mKey;
        rig.fillDir = normalize(vec3(0.35, 0.30, 0.88));
        rig.fillCol = vec3(0.42, 0.54, 0.76) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(0.48, 0.42, -0.77));
        rig.rimCol  = vec3(1.00, 0.86, 0.70) * (1.8 + 0.9 * rimBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.45, 0.55, 0.70));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.95, 0.88) * 4.0 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.32, 0.55));
        rig.fillCol = vec3(0.48, 0.60, 0.82) * 0.38 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.5, 0.38, -0.86));
        rig.rimCol  = vec3(1.00, 0.86, 0.72) * (1.2 + 0.7 * rimBoost) * mRim;
    } else {
        // Hero: warm crisp side-top key + cool studio fill + burnished copper rim
        rig.keyDir  = normalize(vec3(0.55, 0.58, 0.60));
        rig.keyCol  = vec3(1.00, 0.95, 0.88) * 3.8 * mKey;
        rig.fillDir = normalize(vec3(-0.72, 0.32, 0.58));
        rig.fillCol = vec3(0.48, 0.62, 0.84) * 0.42 * mFill;
        rig.rimDir  = normalize(vec3(-0.35, 0.45, -0.82));
        rig.rimCol  = vec3(1.00, 0.86, 0.70) * (2.4 + 1.0 * rimBoost) * mRim;
    }
    return rig;
}

// Short-range pad AO + shadow march
float copperShadow(vec3 p, vec3 L) {
    float t = 0.018;
    float res = 1.0;
    for (int i = 0; i < 14; i++) {
        float d = copperPadSDFOnly(p + L * t);
        if (d < 0.0008) return 0.04;
        res = min(res, 7.5 * d / t);
        t += clamp(d, 0.012, 0.08);
        if (t > 0.65) break;
    }
    return clamp(res, 0.04, 1.0);
}

// Opaque conductive copper shading (Johnson & Christy F0 + stretched anisotropic Ward/Kajiya specular)
vec3 shadeCopper(vec3 p, vec3 N, vec3 T, vec3 V, float depthAO, float idHash, LightRig rig, bool isOuter) {
    // True copper conductor F0 with subtle oxidation variation across coils
    vec3 cuF0 = mix(vec3(0.95, 0.56, 0.36), vec3(0.86, 0.42, 0.25), idHash * 0.45);
    vec3 edgeTint = vec3(1.00, 0.93, 0.86);

    // Ensure tangent T is orthogonal to N
    vec3 Torth = normalize(T - N * dot(T, N) + vec3(1e-5));
    vec3 Borth = cross(N, Torth);

    float nv = max(dot(N, V), 0.02);
    // Anisotropic roughness: narrow across wire (aT), broader along drawn wire axis (aB)
    float aT = 0.14 + 0.05 * idHash;
    float aB = 0.42 + 0.10 * idHash;

    // Subtle dark studio environment reflection for metallic read
    vec3 Renv = reflect(-V, N);
    float envGrad = smoothstep(-0.3, 0.85, Renv.y);
    vec3 Fenv = mix(cuF0, edgeTint, pow(1.0 - nv, 4.0));
    vec3 col = Fenv * mix(vec3(0.012, 0.008, 0.006), vec3(0.095, 0.075, 0.068), envGrad) * (0.18 + 0.82 * depthAO);

    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sh = (i == 0) ? copperShadow(p + N * 0.004, L) : mix(0.25, 1.0, depthAO);
        if (isOuter) sh = mix(0.35, 1.0, sh);

        float nl = max(dot(N, L), 0.0);
        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.001);
        float hv = max(dot(H, V), 0.0);

        // Conductor Fresnel (Gulbrandsen-style edge transition)
        vec3 F = mix(cuF0, edgeTint, pow(1.0 - hv, 5.0));

        // Anisotropic GGX / Ward stretched cylindrical lobe
        float ht = dot(H, Torth);
        float hb = dot(H, Borth);
        float aniso = (ht * ht) / (aT * aT) + (hb * hb) / (aB * aB);
        float D = exp(-aniso / max(nh * nh, 0.015)) / max(4.0 * PI * aT * aB * sqrt(max(nl * nv, 0.02)), 0.05);

        // Stretched cylindrical tangent-glint boost (Kajiya-Kay metallic wire shimmer)
        float th = dot(Torth, H);
        float cylGlint = pow(sqrt(max(1.0 - th * th, 0.0)), 22.0) * (0.28 + 0.72 * nl);

        vec3 spec = F * (D * nl * 0.55 + cylGlint * 0.24) * sh;

        // Warm inter-coil double-bounce copper reflection (F0^2, stronger in mid-depth cavities)
        float wrap = clamp((dot(N, L) + 0.45) / 1.45, 0.0, 1.0);
        vec3 multiBounce = (cuF0 * cuF0) * 0.14 * wrap * (0.18 + 0.82 * depthAO) * mix(0.35, 1.0, sh);

        col += (spec + multiBounce) * lc;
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
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 35.0);
    float fLen = 0.5 / tan(0.5 * fovRad);
    vec3 rd = normalize(fw * fLen + rt * uv.x + up * uv.y);
    float pxScale = (2.0 * tan(0.5 * fovRad)) / max(uResolution.y, 1.0);

    LightRig rig = getLightRig();

    // Clean dark neutral studio backdrop
    vec3 bg = mix(vec3(0.011, 0.012, 0.015), vec3(0.024, 0.026, 0.032), clamp(uv.y + 0.5, 0.0, 1.0));
    bg *= clamp(1.0 - 0.26 * dot(uv, uv), 0.55, 1.0);

    // 1. Raymarch dense layered copper wire wool pad
    float tPad = 1e5;
    vec3 padCol = bg;
    vec3 padN = vec3(0.0);
    float padId = 0.0;
    float padAO = 0.0;
    bool hitPad = false;
    {
        vec3 oc = ro;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - 1.06 * 1.06;
        if (b * b - c > 0.0) {
            float t = max(0.01, -b - sqrt(b * b - c));
            float tMax = -b + sqrt(b * b - c);
            for (int i = 0; i < 96; i++) {
                vec3 p = ro + rd * t;
                float d = copperPadSDFOnly(p);
                if (d < 0.00055) {
                    tPad = t;
                    hitPad = true;
                    break;
                }
                t += d * 0.72;
                if (t > tMax) break;
            }
        }
    }
    if (hitPad) {
        vec3 pH = ro + rd * tPad;
        vec3 wTan; float wId, dAO;
        copperPadSDF(pH, wTan, wId, dAO);
        padN = copperNormal(pH);
        padId = wId;
        padAO = dAO;
        padCol = shadeCopper(pH, padN, wTan, -rd, dAO, wId, rig, false);
        // The occluder core (wireId 0.05) is a stand-in for wires too deep to resolve.
        // Real wool interiors 3-4 layers deep receive almost no direct or singly-bounced
        // light, so it is rendered as a near-black cavity instead of a glossy blob.
        if (wId < 0.1) padCol *= 0.18;
    }

    // 2. Analytic smooth outer stray copper curls (depth-tested against pad)
    vec3 col = padCol;
    float bestT = tPad;
    vec3 bestN = padN;
    float bestId = padId;
    float bestAO = padAO;

    vec3 ocS = ro;
    float bS = dot(ocS, rd);
    float cS = dot(ocS, ocS) - 1.18 * 1.18;
    if (bS * bS - cS > 0.0) {
        vec3 V = -rd;
        for (int i = 0; i < NUM_STRAY_COILS; i++) {
            vec3 tPrev; float rPrev;
            vec3 pPrev = evalStrayCoil(i, 0.0, uSeed, tPrev, rPrev);

            float bestD = 1e5;
            float bestTSeg = 1e5;
            vec3  bestCenter = pPrev;
            vec3  bestTDir = tPrev;
            float bestRad = rPrev;

            for (int seg = 1; seg <= 14; seg++) {
                float s1 = float(seg) / 14.0;
                vec3 tCur; float rCur;
                vec3 pCur = evalStrayCoil(i, s1, uSeed, tCur, rCur);
                vec3 res = raySegClosest(ro, rd, pPrev, pCur);
                if (res.x < bestD) {
                    bestD = res.x;
                    bestTSeg = res.y;
                    bestCenter = mix(pPrev, pCur, res.z);
                    bestTDir = normalize(mix(tPrev, tCur, res.z));
                    bestRad = mix(rPrev, rCur, res.z);
                }
                pPrev = pCur; tPrev = tCur; rPrev = rCur;
            }

            if (bestTSeg < bestT) {
                float pxW = bestTSeg * pxScale;
                float halfW = max(bestRad, 0.55 * pxW);
                float edge = smoothstep(halfW + 0.65 * pxW, halfW - 0.65 * pxW, bestD);
                if (edge > 0.01) {
                    vec3 pHit = ro + rd * bestTSeg;
                    vec3 off = pHit - bestCenter;
                    vec3 radial = off - bestTDir * dot(off, bestTDir);
                    float rLen = length(radial);
                    float zDepth = sqrt(max(bestRad * bestRad - rLen * rLen, 0.0));
                    vec3 viewPerp = normalize(V - bestTDir * dot(V, bestTDir) + vec3(1e-6));
                    vec3 N = normalize(radial + viewPerp * zDepth + vec3(1e-6));

                    float idH = hash11(float(i) * 4.31 + 2.0);
                    vec3 cCol = shadeCopper(pHit, N, bestTDir, V, 0.92, idH, rig, true);
                    col = mix(col, cCol, edge);
                    if (edge > 0.45) {
                        bestT = bestTSeg;
                        bestN = N;
                        bestId = 0.20 + 0.78 * idH;
                        bestAO = 0.95;
                    }
                }
            }
        }
    }

    if (uDebugMode == 1) {
        vec3 nVis = (bestT < 1e4) ? bestN * 0.5 + 0.5 : vec3(0.05);
        fragColor = vec4(nVis, 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(vec3(bestAO, bestAO * 0.75, 0.15) * (bestT < 1e4 ? 1.0 : 0.05), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
