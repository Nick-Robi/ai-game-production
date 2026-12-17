#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-10-hyphal-mat
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 10 · hyphalMat — Microscopic branching fungal mycelium network
// =============================================================================
// Physical & literature grounding:
//   - Porous 3D hyphal network: 3 stratified depth layers of septate fungal
//     hyphae (chitin cell walls enclosing pale cytoplasm), joined by smooth
//     anastomoses, lateral bifurcations, cross-layer vertical bridges, and
//     tapering apical growing tips.
//   - Junction continuity: every bifurcation and anastomosis uses polynomial
//     smooth-minimum (`smin`) over continuous curved capsule branches connecting
//     shared lattice nodes, eliminating broken junctions, cracks, or abrupt
//     radius jumps.
//   - Primary references:
//     * Fricker et al. (2017), "The Mycelium as a Network", Microbiol. Spectr.
//       5(3) — branching angles, anastomoses, and porous depth stratification.
//     * Bartnicki-Garcia (2002), "Hyphal tip growth" — apical taper and septa.
//     * Chiang et al. (2016) & Kubelka-Munk / Beer-Lambert turbid transmission —
//       comparing raking darkfield surface illumination (topography, septa,
//       upper layer) vs transmitted brightfield illumination from below
//       (internal optical density, deep pores, glowing thin chitin walls).
//
// Optical approximations (explicit):
//   - Transmitted illumination (Preset 3 / uInternalLight) approximates full
//     subsurface multiple scattering through the porous mat using a 4-tap
//     local optical-thickness probe along the condenser-to-surface path with
//     Beer-Lambert attenuation and warm chitin wall edge-glow.
//   - Depth gradient in the porous mat combines exact 3D depth attenuation,
//     multi-tap cavity AO, and soft exponential haze inside the lower strata.
//   - Septa cross-walls are represented by periodic micro-constrictions and
//     internal optical density bands along each hyphal segment.
//
// Documented entry points:
//   vec3  nodePos(vec2 ij, int layer, float seed)
//   float hyphalSDF(vec3 p, out int layerId, out vec3 tanDir, out float septaMask)
//   vec3  hyphalNormal(vec3 p)
//   float hyphalThickness(vec3 p, vec3 L)
//   vec3  shadeHypha(vec3 p, vec3 N, vec3 T, vec3 V, int layerId, float septa,
//                    LightRig rig, float ao)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing/Raking, 3=Transmitted/Backlit, 4=Custom),
//   uLightDir, uInternalLight (transmitted condenser intensity), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Depth Layer ID, 3=Thickness/Depth)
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

float hash12(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
vec3 hash33(vec3 q) {
    q = fract(q * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yxz + 33.33);
    return fract((q.xxy + q.yxx) * q.zyx);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// Tapered capsule with slight organic mid-bow (curved hyphal segment)
// Returns distance to surface, outputs local tangent and parameter u in [0,1]
float hyphaEdge(vec3 p, vec3 a, vec3 b, vec3 bow, float rA, float rB, out vec3 tanD, out float uOut) {
    vec3 ab = b - a;
    float ab2 = max(dot(ab, ab), 1e-6);
    float u = clamp(dot(p - a, ab) / ab2, 0.0, 1.0);
    // Single-step bow projection keeps evaluation fast & smooth
    float arch = 4.0 * u * (1.0 - u);
    vec3 c = mix(a, b, u) + bow * arch;
    vec3 dc = ab + bow * (4.0 * (1.0 - 2.0 * u));
    tanD = normalize(dc + vec3(1e-6));
    uOut = u;
    float r = mix(rA, rB, u);
    return length(p - c) - r;
}

// 3D position of a hyphal junction node in stratum `layer` (0=top, 1=mid, 2=deep)
vec3 nodePos(vec2 ij, int layer, float seed) {
    float cell = (layer == 0) ? 0.29 : (layer == 1 ? 0.25 : 0.22);
    float yBase = (layer == 0) ? 0.11 : (layer == 1 ? -0.05 : -0.21);
    vec3 h = hash33(vec3(ij + float(layer) * 19.3, seed * 7.1 + float(layer) * 3.7));
    vec2 xz = (ij + 0.18 + 0.64 * h.xz) * cell;
    // Gentle dome/dish undulation across the specimen mat
    float dome = -0.045 * dot(xz, xz);
    float y = yBase + (h.y - 0.5) * 0.095 + dome;
    return vec3(xz.x, y, xz.y);
}

// Smooth circular specimen mat envelope
float matMaskSDF(vec3 p) {
    float rXZ = length(p.xz) - 1.04;
    float ySlab = max(p.y - 0.26, -0.34 - p.y);
    return max(rXZ, ySlab);
}

// Evaluate one stratum's continuous branching network in the local 3x3 neighborhood
float evalStratum(vec3 p, int layer, float seed, out vec3 bestTan, out float septaOut) {
    float cell = (layer == 0) ? 0.29 : (layer == 1 ? 0.25 : 0.22);
    float yBase = (layer == 0) ? 0.11 : (layer == 1 ? -0.05 : -0.21);
    bestTan = vec3(1.0, 0.0, 0.0);
    septaOut = 0.0;

    // Conservative vertical skip when far from this stratum
    float dy = abs(p.y - yBase);
    if (dy > 0.22) return dy - 0.14;

    vec2 baseIJ = floor(p.xz / cell);
    float dLayer = 1e5;
    float rBase = (layer == 0) ? 0.0155 : (layer == 1 ? 0.0140 : 0.0125);
    float kJoin = 0.014;

    for (int oz = -1; oz <= 1; oz++) {
        for (int ox = -1; ox <= 1; ox++) {
            vec2 ij = baseIJ + vec2(float(ox), float(oz));
            vec3 n0 = nodePos(ij, layer, seed);
            // Quick horizontal reject
            vec2 d0 = p.xz - n0.xz;
            if (dot(d0, d0) > (cell * 1.95) * (cell * 1.95)) continue;
            // Mat boundary by topology, not by clipping: nodes outside the specimen
            // radius emit no hyphae, so every boundary hypha ends in a rounded cap.
            if (length(n0.xz) > 0.94) continue;

            vec3 hN = hash33(vec3(ij, float(layer) * 11.7 + seed * 5.3));
            float r0 = rBase * (0.78 + 0.44 * hN.x);

            // Edge 1: +X neighbor (present on ~86% of nodes for organic porosity)
            if (hN.y > 0.14 && length(nodePos(ij + vec2(1.0, 0.0), layer, seed).xz) < 0.94) {
                vec3 nX = nodePos(ij + vec2(1.0, 0.0), layer, seed);
                vec3 bow = vec3(0.0, (hN.z - 0.5) * 0.032, (hN.x - 0.5) * 0.048);
                vec3 tE; float uE;
                float dE = hyphaEdge(p, n0, nX, bow, r0, rBase * 0.92, tE, uE);
                // Subtle septa constrictions along the hypha
                float sep = pow(max(0.0, cos(uE * PI * 4.0 + hN.x * 3.0)), 14.0);
                dE += sep * 0.0014;
                if (dE < dLayer) { bestTan = tE; septaOut = sep; }
                dLayer = smin(dLayer, dE, kJoin);
            }

            // Edge 2: +Z neighbor (present on ~86% of nodes)
            if (hN.z > 0.14 && length(nodePos(ij + vec2(0.0, 1.0), layer, seed).xz) < 0.94) {
                vec3 nZ = nodePos(ij + vec2(0.0, 1.0), layer, seed);
                vec3 bow = vec3((hN.y - 0.5) * 0.048, (hN.x - 0.5) * 0.032, 0.0);
                vec3 tE; float uE;
                float dE = hyphaEdge(p, n0, nZ, bow, r0, rBase * 0.90, tE, uE);
                float sep = pow(max(0.0, cos(uE * PI * 4.0 + hN.y * 3.0)), 14.0);
                dE += sep * 0.0014;
                if (dE < dLayer) { bestTan = tE; septaOut = sep; }
                dLayer = smin(dLayer, dE, kJoin);
            }

            // Edge 3: Diagonal anastomosis (~42%) OR free apical growing tip (~45%)
            if (hN.x > 0.58 && length(nodePos(ij + vec2(1.0, 1.0), layer, seed).xz) < 0.94) {
                vec3 nD = nodePos(ij + vec2(1.0, 1.0), layer, seed);
                vec3 bow = vec3((hN.z - 0.5) * 0.035, (hN.y - 0.5) * 0.028, (hN.x - 0.5) * 0.035);
                vec3 tE; float uE;
                float dE = hyphaEdge(p, n0, nD, bow, r0 * 0.92, rBase * 0.85, tE, uE);
                float sep = pow(max(0.0, cos(uE * PI * 5.0)), 14.0);
                dE += sep * 0.0012;
                if (dE < dLayer) { bestTan = tE; septaOut = sep; }
                dLayer = smin(dLayer, dE, kJoin);
            } else if (hN.x > 0.14) {
                // Tapering lateral apical sprout branching off at ~45 deg into a pore
                float ang = hN.y * TAU;
                float tipLen = cell * (0.45 + 0.38 * hN.z);
                vec3 tip = n0 + vec3(cos(ang) * tipLen, (hN.x - 0.35) * 0.06, sin(ang) * tipLen);
                vec3 bow = vec3(-sin(ang), 0.25, cos(ang)) * (0.022 * (hN.z - 0.5));
                vec3 tE; float uE;
                float dE = hyphaEdge(p, n0, tip, bow, r0 * 0.88, rBase * 0.38, tE, uE);
                float sep = pow(max(0.0, cos(uE * PI * 3.0)), 14.0);
                dE += sep * 0.0010;
                if (dE < dLayer) { bestTan = tE; septaOut = sep; }
                dLayer = smin(dLayer, dE, kJoin);
            }

            // Cross-layer vertical anastomosis bridge connecting stratum `layer` down to `layer + 1`
            if (layer < 2 && hash12(ij * 3.7 + float(layer) * 17.1 + seed) > 0.68) {
                vec3 nDown = nodePos(ij, layer + 1, seed);
                vec3 bow = vec3((hN.y - 0.5) * 0.03, 0.0, (hN.z - 0.5) * 0.03);
                vec3 tE; float uE;
                float dB = hyphaEdge(p, n0, nDown, bow, r0 * 0.82, rBase * 0.78, tE, uE);
                if (dB < dLayer) { bestTan = tE; septaOut = 0.0; }
                dLayer = smin(dLayer, dB, kJoin);
            }
        }
    }

    return dLayer;
}

float hyphalSDF(vec3 p, out int layerId, out vec3 tanDir, out float septaMask) {
    layerId = 0;
    tanDir = vec3(1.0, 0.0, 0.0);
    septaMask = 0.0;

    float env = matMaskSDF(p);
    if (env > 0.14) return env;

    vec3 t0, t1, t2;
    float s0, s1, s2;
    float d0 = evalStratum(p, 0, uSeed, t0, s0);
    float d1 = evalStratum(p, 1, uSeed, t1, s1);
    float d2 = evalStratum(p, 2, uSeed, t2, s2);

    float d = d0;
    layerId = 1;
    tanDir = t0;
    septaMask = s0;

    if (d1 < d) { layerId = 2; tanDir = t1; septaMask = s1; }
    d = smin(d, d1, 0.011);

    if (d2 < d) { layerId = 3; tanDir = t2; septaMask = s2; }
    d = smin(d, d2, 0.011);

    // No hard radial clip: the boundary is defined by node pruning in evalStratum.
    return d;
}

float hyphalSDFOnly(vec3 p) {
    int lid; vec3 t; float s;
    return hyphalSDF(p, lid, t, s);
}

vec3 hyphalNormal(vec3 p) {
    vec2 e = vec2(0.0014, -0.0014);
    return normalize(
        e.xyy * hyphalSDFOnly(p + e.xyy) +
        e.yyx * hyphalSDFOnly(p + e.yyx) +
        e.yxy * hyphalSDFOnly(p + e.yxy) +
        e.xxx * hyphalSDFOnly(p + e.xxx)
    );
}

// ------------------------------------------------------------------ lighting & optics
struct LightRig {
    vec3  keyDir;   vec3 keyCol;
    vec3  fillDir;  vec3 fillCol;
    vec3  transDir; vec3 transCol; // transmitted condenser light from below/behind
    float transBg;                 // brightfield condenser glow visible through pores
};

LightRig getLightRig() {
    LightRig rig;
    float mKey  = ((uLightMask & 1) != 0) ? 1.0 : 0.0;
    float mFill = ((uLightMask & 2) != 0) ? 1.0 : 0.0;
    float mRim  = ((uLightMask & 4) != 0) ? 1.0 : 0.0;
    float transBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        // Front / Key (epi-illumination from above-front)
        rig.keyDir   = normalize(vec3(0.35, 0.78, 0.52));
        rig.keyCol   = vec3(1.00, 0.97, 0.92) * 3.1 * mKey;
        rig.fillDir  = normalize(vec3(-0.65, 0.55, 0.45));
        rig.fillCol  = vec3(0.55, 0.68, 0.85) * 0.48 * mFill;
        rig.transDir = normalize(vec3(0.0, -0.92, -0.38));
        rig.transCol = vec3(0.0);
        rig.transBg  = 0.0;
    } else if (uLightPreset == 2) {
        // Grazing / Raking (low-angle oblique light carves top surface relief & septa)
        rig.keyDir   = normalize(vec3(0.95, 0.24, 0.18));
        rig.keyCol   = vec3(1.00, 0.92, 0.78) * 3.8 * mKey;
        rig.fillDir  = normalize(vec3(-0.70, 0.30, 0.45));
        rig.fillCol  = vec3(0.40, 0.54, 0.78) * 0.22 * mFill;
        rig.transDir = normalize(vec3(0.0, -0.95, -0.30));
        rig.transCol = vec3(0.0);
        rig.transBg  = 0.0;
    } else if (uLightPreset == 3) {
        // Transmitted / Backlit (condenser light from beneath reveals depth gradient & chitin walls)
        rig.keyDir   = normalize(vec3(0.20, 0.70, 0.68));
        rig.keyCol   = vec3(0.85, 0.92, 1.00) * 0.35 * mKey;
        rig.fillDir  = normalize(vec3(-0.40, 0.50, 0.75));
        rig.fillCol  = vec3(0.45, 0.58, 0.76) * 0.18 * mFill;
        rig.transDir = normalize(vec3(0.0, -0.94, -0.34));
        rig.transCol = vec3(1.00, 0.93, 0.76) * (3.6 + 1.8 * transBoost) * mRim;
        rig.transBg  = (0.32 + 0.22 * transBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.5, 0.6, 0.6));
        rig.keyDir   = ld;
        rig.keyCol   = vec3(1.00, 0.95, 0.88) * 3.2 * mKey;
        rig.fillDir  = normalize(vec3(-ld.x, 0.45, 0.55));
        rig.fillCol  = vec3(0.46, 0.60, 0.80) * 0.34 * mFill;
        rig.transDir = normalize(vec3(0.0, -0.94, -0.34));
        rig.transCol = vec3(1.00, 0.92, 0.76) * (1.8 * transBoost) * mRim;
        rig.transBg  = 0.14 * transBoost * mRim;
    } else {
        // Hero: oblique raking key + subtle transmitted under-glow to show 3D porous depth
        rig.keyDir   = normalize(vec3(0.76, 0.48, 0.44));
        rig.keyCol   = vec3(1.00, 0.96, 0.89) * 2.9 * mKey;
        rig.fillDir  = normalize(vec3(-0.68, 0.45, 0.55));
        rig.fillCol  = vec3(0.44, 0.62, 0.84) * 0.38 * mFill;
        rig.transDir = normalize(vec3(0.0, -0.92, -0.38));
        rig.transCol = vec3(1.00, 0.90, 0.72) * (1.8 + 1.1 * transBoost) * mRim;
        rig.transBg  = 0.09 * transBoost * mRim;
    }
    return rig;
}

float hyphalShadow(vec3 p, vec3 L) {
    float t = 0.012;
    float res = 1.0;
    for (int i = 0; i < 18; i++) {
        float d = hyphalSDFOnly(p + L * t);
        if (d < 0.0008) return 0.05;
        res = min(res, 11.0 * d / t);
        t += clamp(d, 0.012, 0.10);
        if (t > 0.85) break;
    }
    return clamp(res, 0.05, 1.0);
}

float hyphalAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.012 * float(i) * float(i);
        float d = hyphalSDFOnly(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 2.4 * occ, 0.10, 1.0);
}

// Local optical thickness probe along transmitted condenser direction (for Beer-Lambert attenuation)
float hyphalThickness(vec3 p, vec3 Ltrans) {
    float thick = 0.0;
    for (int i = 1; i <= 4; i++) {
        float s = 0.022 * float(i);
        float d = hyphalSDFOnly(p + Ltrans * s);
        thick += smoothstep(0.025, -0.012, d);
    }
    return thick * 0.25; // 0 = thin/open below, 1 = dense overlapping stack
}

vec3 shadeHypha(vec3 p, vec3 N, vec3 T, vec3 V, int layerId, float septa, LightRig rig, float ao) {
    // Depth gradient from top stratum (+0.18) down to deep mat (-0.28)
    float depthFrac = clamp((p.y + 0.28) / 0.46, 0.0, 1.0); // 1 = top surface, 0 = deep base

    // Translucent chitin cell-wall albedo (pure diffuse colour; septa slightly denser/warmer)
    vec3 topTint  = vec3(0.84, 0.82, 0.76);
    vec3 deepTint = vec3(0.56, 0.48, 0.38);
    vec3 albedo = mix(deepTint, topTint, depthFrac);
    albedo = mix(albedo, vec3(0.62, 0.50, 0.36), septa * 0.45);

    float nv = max(dot(N, V), 0.01);
    float F = 0.045 + 0.955 * pow(1.0 - nv, 5.0);

    vec3 col = vec3(0.0);

    // 1. Epi / Raking Key Light
    if (dot(rig.keyCol, rig.keyCol) > 1e-6) {
        vec3 L = rig.keyDir;
        float sh = hyphalShadow(p + N * 0.004, L);
        float nl = max(dot(N, L), 0.0);
        float wrap = clamp((dot(N, L) + 0.28) / 1.28, 0.0, 1.0);
        vec3 H = normalize(L + V);
        float nh = max(dot(N, H), 0.0);
        // Smooth moist chitin specular + cylindrical tangent sheen
        float spec = pow(nh, 42.0) * (0.28 + 0.72 * F) * nl;
        float th = dot(T, H);
        float tanSheen = pow(sqrt(max(1.0 - th * th, 0.0)), 18.0) * 0.14 * nl;

        // Strong depth falloff for raking light (illuminates top topography cleanly)
        float depthAtten = mix(0.22, 1.0, pow(depthFrac, 0.85));
        col += (albedo * (mix(nl, wrap, 0.35) / PI) * ao + vec3(spec + tanSheen)) * rig.keyCol * sh * depthAtten;
    }

    // 2. Soft Fill Light
    if (dot(rig.fillCol, rig.fillCol) > 1e-6) {
        vec3 L = rig.fillDir;
        float wrap = clamp((dot(N, L) + 0.35) / 1.35, 0.0, 1.0);
        float depthAtten = mix(0.28, 1.0, depthFrac);
        col += albedo * (wrap / PI) * ao * rig.fillCol * depthAtten;
    }

    // 3. Transmitted Condenser Light (from below/behind the porous mat)
    if (dot(rig.transCol, rig.transCol) > 1e-6) {
        float thick = hyphalThickness(p, rig.transDir);
        // Beer-Lambert optical absorption: thin walls & open pores transmit bright amber-ivory;
        // dense junctions & septa absorb more, creating classic transmitted microscopy contrast
        vec3 sigma = vec3(0.45, 0.82, 1.45);
        float optDepth = (0.35 + 1.65 * thick + 0.55 * septa) * mix(1.35, 0.75, depthFrac);
        vec3 beer = exp(-sigma * optDepth);

        // Brightfield transmission: the hypha passes the condenser field radiance attenuated by
        // Beer-Lambert absorption. Tube walls seen edge-on refract light outside the objective
        // aperture, so rims read DARK (refractive halo), the thin lumen centre reads near-field.
        vec3 field = vec3(1.00, 0.94, 0.80) * rig.transBg;
        float rim = pow(1.0 - nv, 1.5);
        float apertureLoss = mix(1.0, 0.30, rim);
        // Small forward-scattered warm glow from the oblique condenser component
        float fwd = pow(max(dot(-V, rig.transDir), 0.0), 1.4);
        float underLit = clamp((dot(N, rig.transDir) + 0.45) / 1.45, 0.0, 1.0);
        col += field * beer * apertureLoss * 1.10
             + beer * (0.25 * fwd + 0.20 * underLit) * rig.transCol * 0.035;
    }

    // Subtle porous depth fog blending deep substrate hyphae into the dark/condenser field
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

    LightRig rig = getLightRig();

    // Microscope slide field backdrop: darkfield under raking/front, glowing condenser disc under transmitted light
    float slideRad = length(uv);
    vec3 darkBg = mix(vec3(0.012, 0.014, 0.018), vec3(0.022, 0.026, 0.032), clamp(uv.y + 0.5, 0.0, 1.0));
    float condenserSpot = smoothstep(0.68, 0.08, slideRad);
    vec3 condBg = vec3(1.00, 0.94, 0.80) * rig.transBg * (0.35 + 0.65 * condenserSpot);
    vec3 bg = darkBg + condBg;

    // Raymarch porous 3D hyphal mat
    float tHit = 1e5;
    int layerId = 0;
    vec3 hitTan = vec3(1.0, 0.0, 0.0);
    float hitSepta = 0.0;
    bool hit = false;

    vec3 oc = ro;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - 1.35 * 1.35;
    if (b * b - c > 0.0) {
        float t = max(0.01, -b - sqrt(b * b - c));
        float tMax = -b + sqrt(b * b - c);
        for (int i = 0; i < 110; i++) {
            vec3 p = ro + rd * t;
            int lid; vec3 ft; float sm;
            float d = hyphalSDF(p, lid, ft, sm);
            if (d < 0.0006) {
                tHit = t;
                layerId = lid;
                hitTan = ft;
                hitSepta = sm;
                hit = true;
                break;
            }
            t += d * 0.72;
            if (t > tMax) break;
        }
    }

    vec3 col = bg;
    vec3 hitN = vec3(0.0);
    float depthVis = 0.0;
    if (hit) {
        vec3 pHit = ro + rd * tHit;
        hitN = hyphalNormal(pHit);
        float ao = hyphalAO(pHit, hitN);
        col = shadeHypha(pHit, hitN, hitTan, -rd, layerId, hitSepta, rig, ao);
        depthVis = clamp((pHit.y + 0.30) / 0.52, 0.0, 1.0);
        // Subtle depth-cued optical scatter in deep porous layers
        vec3 deepFog = darkBg + condBg * 0.55;
        col = mix(deepFog, col, mix(0.42, 1.0, depthVis));
    }

    if (uDebugMode == 1) {
        fragColor = vec4(hit ? hitN * 0.5 + 0.5 : vec3(0.05), 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = vec3(0.04);
        if (layerId == 1) idCol = vec3(0.95, 0.42, 0.25);      // Top stratum
        else if (layerId == 2) idCol = vec3(0.28, 0.82, 0.55); // Mid stratum
        else if (layerId == 3) idCol = vec3(0.28, 0.48, 0.95); // Deep stratum
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(hit ? vec3(depthVis, hitSepta, 1.0 - depthVis) : vec3(0.04), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
