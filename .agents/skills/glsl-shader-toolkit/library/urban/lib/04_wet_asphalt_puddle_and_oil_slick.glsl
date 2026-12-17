#version 300 es
precision highp float;
precision highp int;

out vec4 fragColor;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

// ============================================================================
// 04_wet_asphalt_puddle_and_oil_slick.glsl
// 3D bevel-cut rough asphalt pavement block grounded on a studio bench with a
// shallow rain puddle pooling in a depressed central basin: mirror-flat
// reflective water filling micro-voids between protruding dark wet aggregate
// peaks, topped by a swirling hydrocarbon motor-oil sheen producing physically
// based Airy thin-film iridescent rainbow eddies (magenta/cyan/gold/violet)
// contrasting with damp darkened rim tarmac and dry pale outer edges.
// ============================================================================

const float PI = 3.14159265359;
const float TAU = 6.28318530718;

// Block dimensions: grounded at y = 0.0, nominal top at y = 0.34
const vec3 BLOCK_HALF = vec3(0.74, 0.17, 0.58);
const float BLOCK_TOP = 0.34;
const float BLOCK_BEVEL = 0.032;

// ----------------------------------------------------------------------------
// Deterministic Hashes & Procedural Noise
// ----------------------------------------------------------------------------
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

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = rot * p * 2.04 + vec2(13.7, 7.1);
        a *= 0.5;
    }
    return v;
}

// Angular crushed-aggregate Voronoi: returns (F1, edgeDist = F2 - F1, cellId)
vec3 voronoiAggregate(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    vec2 bestCell = vec2(0.0);

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.12 + 0.76 * o) - f;
            float d = dot(r, r);
            if (d < md1) {
                md2 = md1;
                md1 = d;
                bestCell = n + g;
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    float f1 = sqrt(md1);
    float f2 = sqrt(md2);
    return vec3(f1, f2 - f1, hash12(bestCell));
}

// 3D Voronoi for cut-side aggregate pebbles
vec2 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + (0.15 + 0.70 * o) - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                    id = o.x;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    return vec2(sqrt(md2) - sqrt(md1), id);
}

// ----------------------------------------------------------------------------
// Basin & Asphalt Micro-Topography
// ----------------------------------------------------------------------------
float getWaterLevel() {
    float open = clamp(uOpen, 0.0, 1.0);
    // At uOpen = 0.0: distinct central puddle; at uOpen = 1.0: expansive puddle
    return mix(0.312, 0.3345, open);
}

// Shallow depressed central basin (returns depression depth >= 0)
float basinDepression(vec2 xz) {
    vec2 q = (xz - vec2(0.02, -0.015)) / vec2(0.56, 0.43);
    // Organic irregular basin contour
    float warp1 = fbm2(xz * 2.8 + vec2(3.1, 1.7)) - 0.5;
    float warp2 = fbm2(xz * 5.6 + vec2(-2.4, 4.9)) - 0.5;
    float r = length(q + vec2(warp1, warp2) * 0.22);
    float bowl = 1.0 - smoothstep(0.08, 1.06, r);
    // Secondary subtle rut depression
    float rut = exp(-pow((xz.y + 0.06 * sin(xz.x * 3.5)) * 3.2, 2.0)) *
                (1.0 - smoothstep(0.25, 0.62, abs(xz.x)));
    return (0.044 * pow(bowl, 1.25) + 0.010 * rut);
}

// Aggregate heightfield on the asphalt top surface (returns height offset around 0)
struct AsphaltMicro {
    float height;      // surface height offset in world units
    float stoneMask;   // 0 = bitumen void, 1 = protruding aggregate stone
    float stoneId;     // per-stone mineral hue/value seed
    float fineGrit;    // fine sand / micro-pore grain
};

AsphaltMicro evalAsphaltMicro(vec2 xz) {
    AsphaltMicro m;
    // Coarse angular crushed aggregate
    vec3 vCoarse = voronoiAggregate(xz * 15.5 + vec2(1.3, 4.7));
    float coarseStone = smoothstep(0.04, 0.22, vCoarse.y);
    float coarseH = coarseStone * (0.45 + 0.55 * vCoarse.z) * 0.0125;

    // Medium gravel chips
    vec3 vMed = voronoiAggregate(xz * 31.0 + vec2(9.2, -3.4));
    float medStone = smoothstep(0.05, 0.24, vMed.y);
    float medH = medStone * (0.40 + 0.60 * vMed.z) * 0.0068;

    // Fine mineral grit & micro-void pits
    float grit = vnoise2(xz * 78.0) * 0.55 + vnoise2(xz * 155.0) * 0.45;
    float macroUndul = (fbm2(xz * 4.2 + vec2(7.3, -1.9)) - 0.5) * 0.009;

    // Combine: protruding stones rise above recessed bitumen micro-voids
    float stonePeak = max(coarseH, medH * 1.12);
    float voidPit = (1.0 - max(coarseStone, medStone * 0.85)) * -0.0055;

    m.height = macroUndul + stonePeak + voidPit + (grit - 0.5) * 0.0022;
    m.stoneMask = clamp(max(coarseStone * 0.95, medStone * 0.78), 0.0, 1.0);
    m.stoneId = (coarseH >= medH * 1.12) ? vCoarse.z : vMed.z;
    m.fineGrit = grit;
    return m;
}

float asphaltTopY(vec2 xz) {
    AsphaltMicro m = evalAsphaltMicro(xz);
    return BLOCK_TOP - basinDepression(xz) + m.height;
}

// ----------------------------------------------------------------------------
// SDF Primitives & Scene Map
// ----------------------------------------------------------------------------
float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Bevel-cut asphalt block envelope (clean architectural chamfer along top & vertical edges)
float sdBeveledBlock(vec3 p, vec3 halfSize, float bevel) {
    vec3 c = p - vec3(0.0, halfSize.y, 0.0);
    // Base box
    float dBox = sdBox(c, halfSize - vec3(0.008)) - 0.008;
    // 45-degree chamfer on top edges
    float topPlane = c.y - halfSize.y;
    float sideX = abs(c.x) - halfSize.x;
    float sideZ = abs(c.z) - halfSize.z;
    float topChamferX = (topPlane + sideX + bevel) * 0.70710678;
    float topChamferZ = (topPlane + sideZ + bevel) * 0.70710678;
    // Subtle vertical corner bevel
    float cornerChamfer = (sideX + sideZ + bevel * 0.85) * 0.70710678;
    return max(dBox, max(max(topChamferX, topChamferZ), cornerChamfer));
}

// Asphalt solid block SDF (without water)
float mapAsphalt(vec3 p) {
    float dEnv = sdBeveledBlock(p, BLOCK_HALF, BLOCK_BEVEL);

    // Quick bounding cull far from block
    if (dEnv > 0.08) return dEnv;

    // Top surface depression + aggregate relief (faded out near outer chamfer)
    vec2 edgeDist = BLOCK_HALF.xz - abs(p.xz);
    float insideTop = smoothstep(0.015, 0.095, min(edgeDist.x, edgeDist.y));
    float nearTop = smoothstep(0.18, 0.28, p.y);

    float dep = basinDepression(p.xz) * insideTop;
    AsphaltMicro m = evalAsphaltMicro(p.xz);

    // Rough top displacement: depressed basin + protruding aggregate stones
    float topDisp = (-dep + m.height * (0.35 + 0.65 * insideTop)) * nearTop;

    // Subtle saw-cut roughness on vertical sides
    float sideMask = (1.0 - smoothstep(0.29, 0.33, p.y)) * smoothstep(0.01, 0.04, p.y);
    float sideChip = (vnoise2(vec2(p.x + p.z, p.y) * 42.0) - 0.5) * 0.0028 * sideMask;

    // Exact top surface plane for the asphalt slab
    float dTop = (p.y - (BLOCK_TOP + topDisp));

    // Combine beveled outer silhouette with the detailed top heightfield
    float dBlock = max(dEnv + sideChip, dTop);

    // Keep bottom perfectly grounded on y = 0.0
    dBlock = max(dBlock, -p.y);
    return dBlock * 0.82;
}

// Mirror-flat rain puddle surface SDF (contained strictly inside block top rim)
float mapWater(vec3 p) {
    float wl = getWaterLevel();
    // Subtle capillary surface ripple (almost mirror flat)
    float ripple = sin(p.x * 26.0 + uTime * 0.65) * cos(p.z * 23.0 - uTime * 0.52) * 0.00018;
    // Confined horizontally inside the beveled block rim
    vec3 rimHalf = vec3(BLOCK_HALF.x - 0.055, BLOCK_HALF.y, BLOCK_HALF.z - 0.055);
    float dConfine = sdBox(p - vec3(0.0, BLOCK_HALF.y, 0.0), rimHalf);
    float dPlane = p.y - (wl + ripple);
    return max(dConfine, dPlane);
}

// Hero SDF: union of rough asphalt block and mirror-flat puddle water
float mapHero(vec3 p) {
    return min(mapAsphalt(p), mapWater(p));
}

// Full scene SDF: studio bench at y = 0.0 + hero block
float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normals (zero-bug rule #1)
vec3 calcNormalHero(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.0016;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

vec3 calcNormalAsphalt(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.0018;
    return normalize(
        k.xyy * mapAsphalt(p + k.xyy * h) +
        k.yyx * mapAsphalt(p + k.yyx * h) +
        k.yxy * mapAsphalt(p + k.yxy * h) +
        k.xxx * mapAsphalt(p + k.xxx * h)
    );
}

// Hero-only clean soft shadow (zero-bug rule #3: no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.001 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient Occlusion (hero + bench)
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.015 + 0.045 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.15, 1.0);
}

// ----------------------------------------------------------------------------
// Swirling Hydrocarbon Motor-Oil Film Thickness & Airy Thin-Film Optics
// ----------------------------------------------------------------------------
vec2 oilSwirlField(vec2 p, float t) {
    // Slow organic vortex curl-like advection
    vec2 q = p * 3.1;
    float a1 = fbm2(q + vec2(t * 0.055, -t * 0.042)) * TAU;
    vec2 w1 = vec2(cos(a1), sin(a1));
    float a2 = fbm2(q * 1.85 + w1 * 1.15 + vec2(-t * 0.038, t * 0.050)) * TAU;
    vec2 w2 = vec2(cos(a2), sin(a2));
    return p + w1 * 0.14 + w2 * 0.075;
}

// Returns vec2(oilCoverage 0..1, thicknessNm 0..950)
vec2 evalOilSlick(vec2 xz, float waterDepth) {
    float open = clamp(uOpen, 0.0, 1.0);
    float t = uTime;

    vec2 sw = oilSwirlField(xz, t);

    // Oil slick lobes centered in the puddle, expanding with uOpen
    vec2 c1 = sw - vec2(-0.04, 0.03);
    vec2 c2 = sw - vec2(0.16, -0.07);
    float radiusScale = mix(0.28, 0.56, open);

    float lobe1 = 1.0 - smoothstep(0.08, radiusScale, length(c1 * vec2(0.95, 1.25)));
    float lobe2 = 1.0 - smoothstep(0.06, radiusScale * 0.88, length(c2 * vec2(1.15, 0.90)));

    // Swirling tendril filaments
    float swirlBands = fbm2(sw * 5.8 + vec2(t * 0.03, -t * 0.02));
    float fineEddy = fbm2(sw * 13.5 - vec2(swirlBands * 1.8));

    float rawPatch = max(lobe1, lobe2 * 0.92) * (0.55 + 0.78 * swirlBands);
    float threshold = mix(0.32, 0.16, open);
    float coverage = smoothstep(threshold, threshold + 0.19, rawPatch);

    // Oil retreats slightly at ultra-shallow meniscus around protruding stones
    float depthMask = smoothstep(0.0005, 0.0045, waterDepth);
    coverage *= depthMask;

    // Physical film thickness in nanometers (140 nm .. 840 nm produces vivid 1st-3rd order Airy bands:
    // violet -> royal blue -> cyan -> gold -> magenta -> violet -> emerald)
    float eddyContour = swirlBands * 0.62 + fineEddy * 0.38;
    float radialGrad = clamp(rawPatch * 1.15, 0.0, 1.0);
    float thicknessNm = mix(155.0, 820.0, clamp(radialGrad * 0.58 + eddyContour * 0.52, 0.0, 1.0));

    return vec2(coverage, thicknessNm);
}

// Exact unpolarized Fresnel amplitude reflection r(cosI, n1, n2)
vec2 fresnelRS_RP(float cosI, float n1, float n2) {
    float sinT2 = (n1 / n2) * (n1 / n2) * max(0.0, 1.0 - cosI * cosI);
    if (sinT2 >= 1.0) return vec2(1.0);
    float cosT = sqrt(max(0.0, 1.0 - sinT2));
    float rs = (n1 * cosI - n2 * cosT) / max(n1 * cosI + n2 * cosT, 1e-5);
    float rp = (n2 * cosI - n1 * cosT) / max(n2 * cosI + n1 * cosT, 1e-5);
    return vec2(rs, rp);
}

// Physically based Airy thin-film reflectance for Air (1.0) -> Motor Oil (1.48) -> Water (1.333)
// Evaluates 6 spectral bands mapped to linear sRGB for authentic rainbow interference.
vec3 airyThinFilmReflectance(float cosThetaI, float thicknessNm) {
    float n0 = 1.0;
    float n1 = 1.485; // hydrocarbon motor oil refractive index
    float n2 = 1.333; // water substrate

    float sinT1Sq = (n0 / n1) * (n0 / n1) * max(0.0, 1.0 - cosThetaI * cosThetaI);
    float cosThetaT = sqrt(max(0.0001, 1.0 - sinT1Sq));

    // Fresnel amplitudes at Air->Oil and Oil->Water interfaces
    vec2 r01 = fresnelRS_RP(cosThetaI, n0, n1);
    vec2 r12 = fresnelRS_RP(cosThetaT, n1, n2);

    // Note: Air->Oil (n0 < n1) has pi phase shift (encoded by negative sign in rs/rp);
    // Oil->Water (n1 > n2) has 0 phase shift. Standard Airy summation with signed r01, r12:
    // R = (r01^2 + r12^2 + 2*r01*r12*cos(delta)) / (1 + r01^2*r12^2 + 2*r01*r12*cos(delta))
    // where delta = 4*pi*n1*d*cosThetaT / lambda.
    float opd = 4.0 * PI * n1 * thicknessNm * cosThetaT;

    // 6-wavelength spectral basis (nm) and balanced linear sRGB sensitivity weights
    const float lambdas[6] = float[6](645.0, 595.0, 550.0, 505.0, 468.0, 435.0);
    const vec3 weights[6] = vec3[6](
        vec3(0.56, 0.04, 0.00),
        vec3(0.42, 0.24, 0.00),
        vec3(0.06, 0.50, 0.02),
        vec3(0.00, 0.24, 0.28),
        vec3(0.00, 0.04, 0.50),
        vec3(0.06, 0.00, 0.30)
    );

    vec3 rgb = vec3(0.0);
    vec3 wSum = vec3(0.0);
    for (int i = 0; i < 6; i++) {
        float phase = opd / lambdas[i];
        float c = cos(phase);

        // s-polarization Airy reflectance
        float rs01 = r01.x;
        float rs12 = r12.x;
        float Rs = (rs01 * rs01 + rs12 * rs12 + 2.0 * rs01 * rs12 * c) /
                   max(1.0 + rs01 * rs01 * rs12 * rs12 + 2.0 * rs01 * rs12 * c, 1e-5);

        // p-polarization Airy reflectance
        float rp01 = r01.y;
        float rp12 = r12.y;
        float Rp = (rp01 * rp01 + rp12 * rp12 + 2.0 * rp01 * rp12 * c) /
                   max(1.0 + rp01 * rp01 * rp12 * rp12 + 2.0 * rp01 * rp12 * c, 1e-5);

        float R = 0.5 * (Rs + Rp);
        rgb += weights[i] * R;
        wSum += weights[i];
    }

    vec3 specR = rgb / max(wSum, vec3(1e-4));
    // Boost chromatic purity slightly while preserving physical energy bounds
    float luma = dot(specR, vec3(0.2126, 0.7152, 0.0722));
    specR = mix(vec3(luma), specR, 1.38);
    return clamp(specR, 0.0, 0.98);
}

// ----------------------------------------------------------------------------
// Studio Lighting & Environment (Softboxes + Negative-Fill Flags)
// ----------------------------------------------------------------------------
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float envGain;
    bool neutral;
};

LightRig getLightRig(int mode) {
    LightRig L;
    L.neutral = (mode == 1);
    if (mode == 1) {
        // Pure neutral grayscale studio lighting
        L.keyDir  = normalize(vec3(0.58, 0.72, 0.38));
        L.keyCol  = vec3(2.45);
        L.fillDir = normalize(vec3(-0.75, 0.48, 0.44));
        L.fillCol = vec3(0.72);
        L.rimDir  = normalize(vec3(-0.22, 0.42, -0.88));
        L.rimCol  = vec3(1.15);
        L.envGain = 1.0;
    } else if (mode == 2) {
        // Grazing raking light to accentuate aggregate relief & Fresnel mirror
        L.keyDir  = normalize(vec3(0.88, 0.25, 0.40));
        L.keyCol  = vec3(3.10, 2.86, 2.55);
        L.fillDir = normalize(vec3(-0.70, 0.42, 0.56));
        L.fillCol = vec3(0.38, 0.46, 0.58);
        L.rimDir  = normalize(vec3(-0.38, 0.22, -0.90));
        L.rimCol  = vec3(1.45, 1.55, 1.72);
        L.envGain = 0.78;
    } else if (mode == 3) {
        // Backlit studio softbox skimming the puddle toward camera
        L.keyDir  = normalize(vec3(-0.18, 0.36, -0.91));
        L.keyCol  = vec3(3.25, 3.18, 3.10);
        L.fillDir = normalize(vec3(0.68, 0.55, 0.48));
        L.fillCol = vec3(0.50, 0.54, 0.62);
        L.rimDir  = normalize(vec3(0.52, 0.40, -0.75));
        L.rimCol  = vec3(1.60, 1.48, 1.32);
        L.envGain = 1.15;
    } else {
        // Mode 0: Hero studio lighting
        L.keyDir  = normalize(vec3(0.52, 0.68, -0.52));
        L.keyCol  = vec3(2.65, 2.55, 2.40);
        L.fillDir = normalize(vec3(-0.76, 0.52, 0.39));
        L.fillCol = vec3(0.68, 0.78, 0.94);
        L.rimDir  = normalize(vec3(-0.28, 0.38, -0.88));
        L.rimCol  = vec3(1.35, 1.42, 1.58);
        L.envGain = 1.05;
    }
    return L;
}

// Studio dome with overhead & side softboxes + dark negative-fill flags
// so mirror water & oil slick reflect high-contrast architectural studio light!
vec3 sampleStudioEnv(vec3 rd, int mode, float roughness) {
    vec3 d = normalize(rd);
    LightRig L = getLightRig(mode);

    // Base studio cyclorama gradient
    float up = clamp(d.y, -1.0, 1.0);
    vec3 skyLow  = L.neutral ? vec3(0.14) : vec3(0.13, 0.14, 0.16);
    vec3 skyHigh = L.neutral ? vec3(0.28) : vec3(0.24, 0.27, 0.33);
    vec3 env = mix(skyLow, skyHigh, smoothstep(-0.08, 0.65, up));

    // Softbox edge softness grows with roughness
    float blur = mix(0.03, 0.35, roughness * roughness);

    // 1. Main overhead-back softbox (positioned to reflect crisply in the puddle)
    vec3 sb1Dir = (mode == 3) ? normalize(vec3(-0.08, 0.42, -0.90))
                              : normalize(vec3(0.18, 0.66, -0.73));
    float sb1 = smoothstep(0.86 - blur, 0.94 + blur * 0.25, dot(d, sb1Dir));
    vec3 sb1Col = L.neutral ? vec3(2.6) : vec3(2.8, 2.75, 2.65);
    env += sb1 * sb1Col * (mode == 3 ? 1.35 : 0.95);

    // 2. Cool left strip softbox
    vec3 sb2Dir = normalize(vec3(-0.78, 0.48, -0.38));
    float sb2 = smoothstep(0.82 - blur, 0.93 + blur * 0.25, dot(d, sb2Dir));
    vec3 sb2Col = L.neutral ? vec3(1.4) : vec3(1.20, 1.38, 1.65);
    env += sb2 * sb2Col * 0.85;

    // 3. Warm right rim strip
    vec3 sb3Dir = normalize(vec3(0.82, 0.34, 0.46));
    float sb3 = smoothstep(0.84 - blur, 0.94 + blur * 0.25, dot(d, sb3Dir));
    vec3 sb3Col = L.neutral ? vec3(1.1) : vec3(1.35, 1.18, 0.96);
    env += sb3 * sb3Col * (mode == 2 ? 1.25 : 0.65);

    // 4. Negative-fill black flags (critical for crisp wet specular & oil contrast)
    float negFlag1 = smoothstep(0.76, 0.90, dot(d, normalize(vec3(-0.32, 0.82, 0.48))));
    float negFlag2 = smoothstep(0.78, 0.92, dot(d, normalize(vec3(0.55, 0.72, 0.42))));
    float negMask = clamp(max(negFlag1, negFlag2) * (1.0 - roughness * 0.65), 0.0, 0.82);
    env *= (1.0 - negMask * 0.72);

    // Studio bench bounce for downward rays
    if (d.y < 0.0) {
        vec3 bounce = L.neutral ? vec3(0.11) : vec3(0.11, 0.115, 0.125);
        env = mix(env, bounce, smoothstep(0.0, -0.35, d.y));
    }

    return env * L.envGain;
}

// ----------------------------------------------------------------------------
// PBR Helpers (GGX + Schlick Fresnel)
// ----------------------------------------------------------------------------
float D_GGX(float NdotH, float alpha) {
    float a2 = alpha * alpha;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NdotV, float NdotL, float alpha) {
    float k = (alpha + 1.0);
    k = (k * k) * 0.125;
    float gv = NdotV / max(NdotV * (1.0 - k) + k, 1e-5);
    float gl = NdotL / max(NdotL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadePBR(
    vec3 p, vec3 N, vec3 V,
    vec3 albedo, float roughness, vec3 F0,
    float ao, LightRig L, int lightMode, float shadowKey
) {
    float alpha = max(roughness * roughness, 0.002);
    float NdotV = max(dot(N, V), 0.001);

    vec3 col = vec3(0.0);

    // Key light (with soft shadow)
    {
        vec3 Ld = L.keyDir;
        float NdotL = max(dot(N, Ld), 0.0);
        vec3 H = normalize(V + Ld);
        float NdotH = max(dot(N, H), 0.0);
        float VdotH = max(dot(V, H), 0.0);

        vec3 F = F_Schlick(VdotH, F0);
        float D = D_GGX(NdotH, alpha);
        float G = G_Smith(NdotV, NdotL, alpha);
        vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 0.001);
        vec3 kd = (1.0 - F);
        col += (kd * albedo / PI + spec) * L.keyCol * NdotL * shadowKey;
    }

    // Fill light
    {
        vec3 Ld = L.fillDir;
        float NdotL = max(dot(N, Ld), 0.0);
        vec3 H = normalize(V + Ld);
        float NdotH = max(dot(N, H), 0.0);
        float VdotH = max(dot(V, H), 0.0);

        vec3 F = F_Schlick(VdotH, F0);
        float D = D_GGX(NdotH, alpha);
        float G = G_Smith(NdotV, NdotL, alpha);
        vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 0.001);
        col += ((1.0 - F) * albedo / PI + spec) * L.fillCol * NdotL * (0.45 + 0.55 * ao);
    }

    // Rim light
    {
        vec3 Ld = L.rimDir;
        float NdotL = max(dot(N, Ld), 0.0);
        vec3 H = normalize(V + Ld);
        float NdotH = max(dot(N, H), 0.0);
        float VdotH = max(dot(V, H), 0.0);

        vec3 F = F_Schlick(VdotH, F0);
        float D = D_GGX(NdotH, alpha);
        float G = G_Smith(NdotV, NdotL, alpha);
        vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 0.001);
        col += ((1.0 - F) * albedo / PI + spec) * L.rimCol * NdotL * (0.5 + 0.5 * ao);
    }

    // IBL diffuse + specular
    vec3 R = reflect(-V, N);
    vec3 envDiff = sampleStudioEnv(N, lightMode, 0.92);
    vec3 envSpec = sampleStudioEnv(R, lightMode, roughness);
    vec3 Fenv = F_Schlick(NdotV, F0);
    vec3 kdEnv = (1.0 - Fenv);

    col += kdEnv * albedo * envDiff * 0.42 * ao;
    col += Fenv * envSpec * (1.0 - roughness * 0.52) * (0.35 + 0.65 * ao);

    return col;
}

// ----------------------------------------------------------------------------
// Asphalt Material Evaluation (Dry Pale Rim -> Damp Collar -> Wet Protruding Stones -> Cut Sides)
// ----------------------------------------------------------------------------
void evalAsphaltMaterial(
    vec3 p, vec3 N, float waterLevel, bool neutral,
    out vec3 albedo, out float roughness, out vec3 F0, out vec3 perturbedN
) {
    AsphaltMicro m = evalAsphaltMicro(p.xz);
    float topMask = smoothstep(0.55, 0.85, N.y);

    // Fine mineral bump perturbation on top surface
    float eps = 0.0025;
    float g0 = vnoise2(p.xz * 95.0) * 0.5 + vnoise2(p.xz * 190.0) * 0.5;
    float gx = vnoise2((p.xz + vec2(eps, 0.0)) * 95.0) * 0.5 + vnoise2((p.xz + vec2(eps, 0.0)) * 190.0) * 0.5;
    float gz = vnoise2((p.xz + vec2(0.0, eps)) * 95.0) * 0.5 + vnoise2((p.xz + vec2(0.0, eps)) * 190.0) * 0.5;
    vec3 microBump = vec3((g0 - gx) / eps, 0.0, (g0 - gz) / eps) * 0.011 * topMask;
    perturbedN = normalize(N + microBump);

    // Dry weathered outer asphalt palette (authentic charcoal tarmac + crushed basalt/granite aggregate)
    vec3 dryBitumen = neutral ? vec3(0.095) : vec3(0.090, 0.094, 0.102);
    vec3 stoneA     = neutral ? vec3(0.175) : vec3(0.168, 0.172, 0.180); // weathered grey granite
    vec3 stoneB     = neutral ? vec3(0.062) : vec3(0.058, 0.062, 0.070); // dark crushed basalt
    vec3 stoneC     = neutral ? vec3(0.245) : vec3(0.235, 0.215, 0.190); // sparse pale quartz/feldspar
    vec3 stoneCol   = mix(stoneB, stoneA, smoothstep(0.15, 0.72, m.stoneId));
    stoneCol        = mix(stoneCol, stoneC, smoothstep(0.78, 0.96, m.stoneId));

    // Fine dusty mineral flecks on dry outer tarmac
    float dustMask = smoothstep(0.60, 0.88, m.fineGrit);
    vec3 dryCol = mix(dryBitumen, stoneCol, m.stoneMask * 0.82);
    dryCol = mix(dryCol, neutral ? vec3(0.21) : vec3(0.20, 0.20, 0.195), dustMask * 0.18);

    // Capillary wetness calculation based on height above waterLevel + porous wicking noise
    float hAboveWater = p.y - waterLevel;
    float wickNoise = (fbm2(p.xz * 9.5 + vec2(4.2, -2.8)) - 0.5) * 0.011 +
                      (m.stoneMask - 0.5) * 0.005;
    // Capillary damp rim extends cleanly beyond the shoreline, leaving dry pale outer edges
    float edgeFade = smoothstep(0.04, 0.24, min(BLOCK_HALF.x - abs(p.x), BLOCK_HALF.z - abs(p.z)));
    float dampZone = 1.0 - smoothstep(-0.002, 0.022, hAboveWater + wickNoise);
    float wetZone  = 1.0 - smoothstep(-0.002, 0.0085, hAboveWater + wickNoise * 0.45);

    // Only wet the top surface (not the vertical cut sides, except tiny seepage near top bevel)
    float wetness = clamp(dampZone * topMask * edgeFade, 0.0, 1.0);
    float fullWet = clamp(wetZone * topMask * edgeFade, 0.0, 1.0);

    // Physical darkening of porous rock/tarmac when saturated with water (TIR light trapping)
    vec3 dampCol = pow(dryCol, vec3(1.45)) * 0.44;
    vec3 wetCol  = pow(dryCol, vec3(1.65)) * 0.26;
    // Keep wet tarmac rich deep charcoal, never pure black
    wetCol = max(wetCol, vec3(0.012));

    vec3 topAlbedo = mix(dryCol, dampCol, wetness);
    topAlbedo = mix(topAlbedo, wetCol, fullWet);

    float topRough = mix(0.84, 0.30, wetness);
    topRough = mix(topRough, 0.10 + 0.05 * (1.0 - m.stoneMask), fullWet);

    vec3 topF0 = mix(vec3(0.032), vec3(0.048), fullWet);

    // Saw-cut vertical sides & bevel cross-section (sliced aggregate pebbles in dark binder)
    vec2 cutV = voronoi3D(p * 18.0 + vec3(2.1, 0.7, -1.4));
    float cutPebble = smoothstep(0.05, 0.18, cutV.x);
    vec3 cutBinder = neutral ? vec3(0.068) : vec3(0.064, 0.068, 0.074);
    vec3 cutRock1  = neutral ? vec3(0.185) : vec3(0.175, 0.180, 0.188);
    vec3 cutRock2  = neutral ? vec3(0.265) : vec3(0.250, 0.228, 0.205);
    vec3 cutRock   = mix(cutRock1, cutRock2, smoothstep(0.55, 0.92, cutV.y));
    vec3 sideAlbedo = mix(cutBinder, cutRock, cutPebble * 0.78);
    // Subtle chamfer dust brightening along the bevel cut
    float bevelBand = smoothstep(0.28, 0.335, p.y) * (1.0 - topMask);
    sideAlbedo = mix(sideAlbedo, sideAlbedo * 1.25, bevelBand * 0.55);

    albedo    = mix(sideAlbedo, topAlbedo, topMask);
    roughness = mix(0.76, topRough, topMask);
    F0        = mix(vec3(0.035), topF0, topMask);
}

// ----------------------------------------------------------------------------
// Water Puddle + Swirling Airy Thin-Film Motor-Oil Shading
// ----------------------------------------------------------------------------
vec3 shadeWaterAndOil(
    vec3 p, vec3 V, float waterLevel, LightRig L, int lightMode, float shadowKey
) {
    // Exact water depth above the underlying depressed rough asphalt
    float bedY = asphaltTopY(p.xz);
    float waterDepth = max(waterLevel - bedY, 0.0);

    // Subtle meniscus tilt right where water meets protruding aggregate stones
    float eps = 0.004;
    float dX = max(waterLevel - asphaltTopY(p.xz + vec2(eps, 0.0)), 0.0) -
               max(waterLevel - asphaltTopY(p.xz - vec2(eps, 0.0)), 0.0);
    float dZ = max(waterLevel - asphaltTopY(p.xz + vec2(0.0, eps)), 0.0) -
               max(waterLevel - asphaltTopY(p.xz - vec2(0.0, eps)), 0.0);
    float meniscus = exp(-waterDepth * 260.0);

    // Very gentle capillary breeze micro-ripple
    float ripX = cos(p.x * 26.0 + uTime * 0.65) * cos(p.z * 23.0 - uTime * 0.52) * 0.0035;
    float ripZ = -sin(p.x * 26.0 + uTime * 0.65) * sin(p.z * 23.0 - uTime * 0.52) * 0.0035;

    vec3 Nw = normalize(vec3(
        -dX * 0.65 * meniscus + ripX,
        1.0,
        -dZ * 0.65 * meniscus + ripZ
    ));

    float NdotV = max(dot(Nw, V), 0.001);

    // 1. Refracted submerged asphalt bed visible through shallow rain water
    vec3 refrDir = refract(-V, Nw, 1.0 / 1.333);
    vec2 bedXZ = p.xz + refrDir.xz * (waterDepth / max(-refrDir.y, 0.25));
    vec3 bedPos = vec3(bedXZ.x, bedY, bedXZ.y);
    vec3 bedN = calcNormalAsphalt(bedPos);

    vec3 bedAlbedo;
    float bedRough;
    vec3 bedF0;
    vec3 bedPertN;
    evalAsphaltMaterial(bedPos, bedN, waterLevel, L.neutral, bedAlbedo, bedRough, bedF0, bedPertN);
    // Submerged asphalt is fully saturated dark wet stone
    bedAlbedo = max(bedAlbedo * 0.68, vec3(0.018));

    float bedAO = calcAO(bedPos, bedPertN);
    vec3 submergedCol = shadePBR(
        bedPos, bedPertN, V, bedAlbedo, 0.35, vec3(0.015),
        bedAO, L, lightMode, shadowKey
    );

    // Beer-Lambert shallow turbid rain-water absorption
    vec3 absorbSigma = L.neutral ? vec3(14.0) : vec3(16.0, 13.5, 11.5);
    vec3 transmittance = exp(-waterDepth * absorbSigma);
    vec3 deepWaterTint = L.neutral ? vec3(0.025) : vec3(0.020, 0.026, 0.032);
    vec3 refractedCol = mix(deepWaterTint, submergedCol, transmittance);

    // 2. Evaluate swirling motor-oil thin-film slick
    vec2 oil = evalOilSlick(p.xz, waterDepth);
    float oilCov = oil.x;
    float oilThickNm = oil.y;

    // Fresnel for clean water (F0 = 0.020) vs Airy thin-film reflectance for oil-on-water
    vec3 F_water = F_Schlick(NdotV, vec3(0.020));
    vec3 F_airy  = airyThinFilmReflectance(NdotV, oilThickNm);
    if (L.neutral) {
        F_airy = vec3(dot(F_airy, vec3(0.2126, 0.7152, 0.0722)));
    }
    vec3 F_surf  = mix(F_water, F_airy, oilCov);

    // 3. Mirror-flat environment reflection
    vec3 R = reflect(-V, Nw);
    float surfRough = mix(0.014, 0.024, oilCov);
    vec3 envRefl = sampleStudioEnv(R, lightMode, surfRough);

    // Enhance studio reflection readability of the iridescent oil sheen
    // (real oil films also catch broad ambient skylight across the full hemisphere)
    vec3 broadSky = sampleStudioEnv(R, lightMode, 0.38);
    vec3 oilEnv = mix(envRefl, max(envRefl, broadSky * 1.24), oilCov * 0.68);

    // 4. Direct crisp specular highlights from studio lights (modulated by Airy spectrum!)
    vec3 specDirect = vec3(0.0);
    float alpha = surfRough * surfRough;

    // Key specular
    {
        vec3 H = normalize(V + L.keyDir);
        float NdotH = max(dot(Nw, H), 0.0);
        float NdotL = max(dot(Nw, L.keyDir), 0.0);
        float VdotH = max(dot(V, H), 0.001);
        vec3 FkAiry = airyThinFilmReflectance(VdotH, oilThickNm);
        if (L.neutral) FkAiry = vec3(dot(FkAiry, vec3(0.2126, 0.7152, 0.0722)));
        vec3 Fk = mix(F_Schlick(VdotH, vec3(0.020)), FkAiry, oilCov);
        float D = D_GGX(NdotH, max(alpha, 0.0018));
        float G = G_Smith(NdotV, NdotL, max(alpha, 0.0018));
        specDirect += (D * G * Fk / max(4.0 * NdotV * NdotL, 0.001)) * L.keyCol * NdotL * shadowKey * 0.38;
    }
    // Rim specular
    {
        vec3 H = normalize(V + L.rimDir);
        float NdotH = max(dot(Nw, H), 0.0);
        float NdotL = max(dot(Nw, L.rimDir), 0.0);
        float VdotH = max(dot(V, H), 0.001);
        vec3 FrAiry = airyThinFilmReflectance(VdotH, oilThickNm);
        if (L.neutral) FrAiry = vec3(dot(FrAiry, vec3(0.2126, 0.7152, 0.0722)));
        vec3 Fr = mix(F_Schlick(VdotH, vec3(0.020)), FrAiry, oilCov);
        float D = D_GGX(NdotH, max(alpha, 0.0025));
        float G = G_Smith(NdotV, NdotL, max(alpha, 0.0025));
        specDirect += (D * G * Fr / max(4.0 * NdotV * NdotL, 0.001)) * L.rimCol * NdotL * 0.32;
    }

    // Subtle iridescent sheen visibility across the slick at mid-oblique studio angles
    // (physically grounded in Airy film reflectance of diffuse studio dome)
    vec3 oilSheenLift = F_airy * broadSky * oilCov * (0.58 + 0.40 * (1.0 - NdotV));

    // Combine transmitted submerged asphalt + mirror/Airy reflection
    vec3 reflected = oilEnv * F_surf + specDirect + oilSheenLift;
    vec3 col = refractedCol * (1.0 - clamp(F_surf, 0.0, 0.92)) + reflected;

    return col;
}

// ----------------------------------------------------------------------------
// Studio Bench Shading (y = 0.0)
// ----------------------------------------------------------------------------
vec3 shadeBench(vec3 p, vec3 V, LightRig L, int lightMode) {
    vec3 N = vec3(0.0, 1.0, 0.0);
    float dist = length(p.xz);

    // Subtle matte studio architectural slate/plaster table grain
    float grain = vnoise2(p.xz * 18.0) * 0.5 + vnoise2(p.xz * 52.0) * 0.5;
    vec3 baseCol = L.neutral ? vec3(0.24) : vec3(0.23, 0.235, 0.245);
    baseCol *= (0.96 + 0.08 * grain);

    // Soft studio radial falloff
    float vignette = smoothstep(5.5, 0.9, dist);
    baseCol *= mix(0.42, 1.0, vignette);

    // Hero-only soft shadow on bench (bias p + N*0.014, tMin=0.025, step max(h,0.015))
    float shadowKey = calcSoftShadow(p + N * 0.014, L.keyDir, 4.5, 10.0);
    float ao = calcAO(p, N);

    // Contact darkening tightly beneath block footprint
    float dFoot = sdBox(p - vec3(0.0, 0.0, 0.0), vec3(BLOCK_HALF.x, 0.05, BLOCK_HALF.z));
    float contactAO = smoothstep(-0.02, 0.14, dFoot);
    ao *= mix(0.28, 1.0, contactAO);

    return shadePBR(p, N, V, baseCol, 0.62, vec3(0.028), ao, L, lightMode, shadowKey);
}

// ----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// ----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Camera Setup (uCamMode: 0 = Hero, 1 = ~2.5x Macro)
// ----------------------------------------------------------------------------
void setupCamera(vec2 uv, out vec3 ro, out vec3 rd) {
    vec3 ta;
    float fov;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on the shoreline, protruding wet aggregate peaks & swirling Airy oil eddies
        ro = vec3(0.46, 0.62, 0.68);
        ta = vec3(-0.02, 0.30, 0.02);
        fov = 2.65;
    } else {
        // Hero 3/4 studio angle framing the entire bevel-cut asphalt block + puddle + oil slick
        ro = vec3(1.28, 1.32, 1.68);
        ta = vec3(0.0, 0.19, 0.02);
        fov = 1.92;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    rd = normalize(uv.x * cu + uv.y * cv + fov * cw);
}

// ----------------------------------------------------------------------------
// Main Raymarch & Shading
// ----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, rd;
    setupCamera(uv, ro, rd);

    LightRig L = getLightRig(uLightMode);
    float waterLevel = getWaterLevel();

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00055) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (!hit) {
        // Studio cyclorama backdrop
        col = sampleStudioEnv(rd, uLightMode, 0.55) * 0.52;
    } else {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        // Zero-bug rule #2: bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, V, L, uLightMode);
        } else {
            // Distinguish water puddle surface from rough asphalt block
            float dAsph = mapAsphalt(p);
            float dWat  = mapWater(p);
            bool isWater = (dWat <= dAsph + 0.00035) && (p.y >= waterLevel - 0.004);

            if (isWater) {
                vec3 Nw = vec3(0.0, 1.0, 0.0);
                float shadowKey = calcSoftShadow(p + Nw * 0.014, L.keyDir, 3.0, 14.0);
                col = shadeWaterAndOil(p, V, waterLevel, L, uLightMode, shadowKey);
            } else {
                vec3 N = calcNormalHero(p);
                vec3 albedo, F0, pertN;
                float roughness;
                evalAsphaltMaterial(p, N, waterLevel, L.neutral, albedo, roughness, F0, pertN);

                float shadowKey = calcSoftShadow(p + N * 0.014, L.keyDir, 3.0, 12.0);
                float ao = calcAO(p, pertN);
                col = shadePBR(p, pertN, V, albedo, roughness, F0, ao, L, uLightMode, shadowKey);
            }
        }

        // Gentle atmospheric studio depth blend on distant bench
        float fog = 1.0 - exp(-0.012 * t * t);
        vec3 bgCol = sampleStudioEnv(rd, uLightMode, 0.55) * 0.52;
        col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
    }

    // Exposure & ACES filmic tone mapping (calibrated so hero lum stays ~18-235, 0% clipped/crushed)
    col *= 0.80;
    col = acesToneMap(col);

    // Subtle studio floor lift + highlight ceiling guard to guarantee zero pure-black / pure-white clipping
    col = mix(vec3(0.0032), vec3(0.84), col);

    // Force pure neutral monochrome output in light mode 1 (zero chroma)
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Linear to sRGB gamma encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
