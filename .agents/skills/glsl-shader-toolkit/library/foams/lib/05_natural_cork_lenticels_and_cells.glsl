#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise (Zero External Assets)
// -----------------------------------------------------------------------------

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);

    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3D(p);
        p = p * 2.04 + vec3(13.7, 7.3, 19.1);
        a *= 0.5;
    }
    return v;
}

// 3D Worley / Voronoi: returns vec2(F1, F2 - F1) for closed-cell suberin matrix
vec2 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float d1 = 8.0;
    float d2 = 8.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }
    return vec2(sqrt(d1), sqrt(d2) - sqrt(d1));
}

// -----------------------------------------------------------------------------
// Cork Microstructure & Lenticel Field
// -----------------------------------------------------------------------------

const float CORK_R = 0.46;
const float CORK_HALF_H = 0.76;
const float CORK_CHAMFER = 0.055;

// Evaluates horizontal lenticel breathing channels + fine pore fissures
// Returns vec3(primaryCarve, secondaryFissure, lenticelMask)
vec3 evalLenticels(vec3 p) {
    // Organic domain warp so channels snake naturally across the bark
    vec3 warp = vec3(
        noise3D(p * 3.2 + vec3(4.1, 1.7, 8.3)) - 0.5,
        noise3D(p * 3.8 + vec3(11.2, 6.4, 2.9)) - 0.5,
        noise3D(p * 3.2 + vec3(7.5, 13.1, 5.2)) - 0.5
    );
    vec3 q = p + warp * vec3(0.08, 0.045, 0.08);

    // Anisotropic stretching: lenticels run horizontally across the wine cork
    // (elongated in X/Z, compressed in Y)
    vec3 qPrimary = q * vec3(2.35, 11.5, 2.35);
    float n1 = noise3D(qPrimary + vec3(2.4, 0.8, 5.1));
    float n2 = noise3D(qPrimary * 2.15 + vec3(9.2, 3.7, 1.4));
    float nBand = noise3D(vec3(q.x * 1.4, q.y * 5.2, q.z * 1.4) + vec3(0.3, 4.9, 2.1));

    // Irregular channel core
    float chanRaw = n1 * 0.68 + n2 * 0.32;
    chanRaw += (nBand - 0.5) * 0.24;

    // Carve discrete, irregular horizontal lenticel cavities
    float primary = smoothstep(0.60, 0.83, chanRaw);
    // Sharpen pore walls slightly while keeping organic irregularity
    float primaryDepth = pow(primary, 1.35);

    // Secondary smaller horizontal micro-lenticels and bark fissures
    vec3 qSec = q * vec3(4.8, 22.0, 4.8) + vec3(17.3, 5.9, 11.4);
    float s1 = noise3D(qSec);
    float s2 = noise3D(qSec * 2.2 + vec3(3.1, 8.4, 6.2));
    float secondary = smoothstep(0.63, 0.86, s1 * 0.65 + s2 * 0.35);

    // Reduce deep lateral carving slightly on the flat top/bottom cut faces
    // where lenticels appear as smaller cross-sectional pits
    float endCapFade = smoothstep(CORK_HALF_H - 0.05, CORK_HALF_H, abs(p.y - CORK_HALF_H));
    float endCapPits = smoothstep(0.66, 0.86, noise3D(p * vec3(11.0, 4.0, 11.0) + warp * 1.5));

    float carved = mix(primaryDepth, endCapPits * 0.45, endCapFade * 0.72);
    float secCarved = mix(secondary, endCapPits * 0.65, endCapFade * 0.6);
    float mask = clamp(max(carved * 1.25, secCarved * 0.75), 0.0, 1.0);

    return vec3(carved, secCarved, mask);
}

// Growth-ring tonal bands (vertical bark rings visible as curved bands in XZ)
float evalGrowthRings(vec3 p) {
    float warp = fbm3(p * 2.4 + vec3(1.5, 0.7, 3.2)) * 0.22;
    // Slightly curved concentric bark rings offset from cylinder center
    float rBark = length(p.xz - vec2(1.65, -0.85)) + warp;
    float rings = sin(rBark * 34.0) * 0.5 + 0.5;
    float fineRings = sin(rBark * 82.0 + warp * 6.0) * 0.5 + 0.5;
    return clamp(rings * 0.72 + fineRings * 0.28, 0.0, 1.0);
}

// Wine capillary absorption field (uOpen 0..1)
// Returns vec2(stainMask, dampWetness)
vec2 evalWineStain(vec3 p, float lenticelMask) {
    float open = clamp(uOpen, 0.0, 1.0);
    if (open <= 0.001) return vec2(0.0);

    // Capillary height climbs higher along lenticels and porous growth rings
    float ringPorosity = evalGrowthRings(p);
    float capillaryNoise = fbm3(p * vec3(5.5, 3.2, 5.5) + vec3(3.1, 0.4, 7.8));
    float fineWick = noise3D(p * vec3(18.0, 12.0, 18.0));

    float baseHeight = open * 0.82;
    float wickBoost = lenticelMask * 0.14 * open
                    + (capillaryNoise - 0.45) * 0.18 * open
                    + (ringPorosity - 0.5) * 0.06 * open
                    + (fineWick - 0.5) * 0.035 * open;

    float meniscus = baseHeight + wickBoost;
    float feather = 0.045 + 0.055 * open;
    float stain = 1.0 - smoothstep(meniscus - feather, meniscus + feather * 0.45, p.y);

    // Damp sheen is stronger lower down where wine saturates the cork
    float wetness = (1.0 - smoothstep(meniscus * 0.45, meniscus + 0.02, p.y)) * smoothstep(0.0, 0.15, open);
    return vec2(clamp(stain, 0.0, 1.0), clamp(wetness, 0.0, 1.0));
}

// -----------------------------------------------------------------------------
// Signed Distance Field (Hero Cork + Studio Bench)
// -----------------------------------------------------------------------------

float sdChamferCylinder(vec3 p, float r, float halfH, float ch) {
    vec2 d = vec2(length(p.xz) - r, abs(p.y) - halfH);
    float dBox = min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
    float dChamfer = (d.x + d.y + ch) * 0.70710678;
    float k = 0.018;
    float h = clamp(0.5 + 0.5 * (dChamfer - dBox) / k, 0.0, 1.0);
    return mix(dBox, dChamfer, h) + k * h * (1.0 - h);
}

// Hero-only SDF (cylindrical chamfered wine cork grounded at y = 0.0)
float mapHero(vec3 p) {
    vec3 q = p - vec3(0.0, CORK_HALF_H, 0.0);

    // Subtle organic punch irregularity (keeps bottom flat on bench)
    float bottomLock = smoothstep(0.0, 0.08, p.y);
    float macroWarp = (noise3D(p * 2.6 + vec3(0.7, 1.3, 2.1)) - 0.5) * 0.012 * bottomLock;

    float d = sdChamferCylinder(q, CORK_R + macroWarp, CORK_HALF_H, CORK_CHAMFER);

    // Bounding shell optimization: only evaluate 3D lenticels & cellular relief near surface
    if (d < 0.12) {
        vec3 lent = evalLenticels(p);

        // True 3D carved horizontal lenticel channels
        float carve = (lent.x * 0.048 + lent.y * 0.016) * bottomLock;

        // Fine closed-cell suberin micro-relief
        float microGrain = (noise3D(p * 38.0) - 0.5) * 0.0042 * bottomLock;

        d += carve + microGrain;
    }

    return d;
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Unit-weight tetrahedral normals (Rule 1)
vec3 calcHeroNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Hero-Only Soft Shadows & Ambient Occlusion (Rule 3)
// -----------------------------------------------------------------------------

float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.001 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.042 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.3 * occ, 0.26, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky Environment (Softboxes + Negative-Fill Flags) (Rule 4)
// -----------------------------------------------------------------------------

float softboxPanel(vec3 rd, vec3 dir, vec3 right, vec3 up, vec2 halfSize, float softness) {
    float d = dot(rd, dir);
    if (d <= 0.0) return 0.0;
    vec3 proj = rd / d - dir;
    vec2 uv = vec2(dot(proj, right), dot(proj, up));
    vec2 box = smoothstep(halfSize + softness, halfSize - softness, abs(uv));
    return box.x * box.y * smoothstep(0.0, 0.25, d);
}

vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    // Neutral studio cyclorama base gradient
    float upFade = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 baseLow = (lightMode == 1) ? vec3(0.11) : vec3(0.11, 0.105, 0.10);
    vec3 baseHigh = (lightMode == 1) ? vec3(0.24) : vec3(0.22, 0.23, 0.25);
    vec3 col = mix(baseLow, baseHigh, smoothstep(0.15, 0.85, upFade));

    // Overhead studio scrim softbox
    vec3 topDir = vec3(0.0, 1.0, 0.0);
    float topBox = softboxPanel(rd, topDir, vec3(1.0, 0.0, 0.0), vec3(0.0, 0.0, 1.0), vec2(0.85, 0.65), 0.35);

    // Key softbox direction per light mode
    vec3 keyDir;
    vec3 keyTint;
    float keyStrength;
    if (lightMode == 1) {
        keyDir = normalize(vec3(-0.68, 0.58, 0.45));
        keyTint = vec3(1.0);
        keyStrength = 1.65;
    } else if (lightMode == 2) {
        keyDir = normalize(vec3(-0.92, 0.22, 0.32));
        keyTint = vec3(1.05, 0.96, 0.86);
        keyStrength = 2.1;
    } else if (lightMode == 3) {
        keyDir = normalize(vec3(0.12, 0.42, -0.90));
        keyTint = vec3(1.04, 0.98, 0.92);
        keyStrength = 2.4;
    } else {
        keyDir = normalize(vec3(-0.68, 0.58, 0.45));
        keyTint = vec3(1.05, 0.98, 0.90);
        keyStrength = 1.75;
    }

    vec3 keyR = normalize(cross(vec3(0.0, 1.0, 0.0), keyDir));
    vec3 keyU = cross(keyDir, keyR);
    float keyBox = softboxPanel(rd, keyDir, keyR, keyU, vec2(0.42, 0.34), 0.16);

    // Subtle rim strip softbox
    vec3 rimDir = normalize(vec3(0.72, 0.44, -0.53));
    vec3 rimR = normalize(cross(vec3(0.0, 1.0, 0.0), rimDir));
    vec3 rimU = cross(rimDir, rimR);
    float rimBox = softboxPanel(rd, rimDir, rimR, rimU, vec2(0.24, 0.52), 0.14);
    vec3 rimTint = (lightMode == 1) ? vec3(0.95) : vec3(0.90, 0.95, 1.04);

    // Negative-fill flags on lower sides to deepen tonal contrast & sculpt form
    vec3 flagDirL = normalize(vec3(-0.88, 0.08, -0.46));
    vec3 flagDirR = normalize(vec3(0.86, 0.12, 0.49));
    float negFlagL = softboxPanel(rd, flagDirL, vec3(0.0, 1.0, 0.0), normalize(cross(flagDirL, vec3(0.0, 1.0, 0.0))), vec2(0.45, 0.45), 0.18);
    float negFlagR = softboxPanel(rd, flagDirR, vec3(0.0, 1.0, 0.0), normalize(cross(flagDirR, vec3(0.0, 1.0, 0.0))), vec2(0.45, 0.45), 0.18);

    col += topBox * ((lightMode == 1) ? vec3(0.55) : vec3(0.52, 0.53, 0.56));
    col += keyBox * keyTint * keyStrength;
    col += rimBox * rimTint * ((lightMode == 3) ? 1.15 : 0.72);

    // Apply negative-fill flags
    col *= (1.0 - 0.50 * negFlagL);
    col *= (1.0 - 0.46 * negFlagR);

    return max(col, vec3(0.085));
}

// -----------------------------------------------------------------------------
// Shading: Oren-Nayar Matte Diffuse + Velvety Sheen + Wet Specular
// -----------------------------------------------------------------------------

float orenNayarDiffuse(vec3 N, vec3 V, vec3 L, float roughness) {
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.0);
    float sigma2 = roughness * roughness;
    float A = 1.0 - 0.5 * (sigma2 / (sigma2 + 0.33));
    float B = 0.45 * (sigma2 / (sigma2 + 0.09));

    vec3 Lperp = L - N * NdotL;
    vec3 Vperp = V - N * NdotV;
    float lenL = length(Lperp);
    float lenV = length(Vperp);
    float cosPhi = (lenL > 1e-4 && lenV > 1e-4) ? max(0.0, dot(Lperp, Vperp) / (lenL * lenV)) : 0.0;

    float sinAlpha = sqrt(max(0.0, 1.0 - min(NdotL, NdotV) * min(NdotL, NdotV)));
    float tanBeta = sqrt(max(0.0, 1.0 - max(NdotL, NdotV) * max(NdotL, NdotV))) / max(max(NdotL, NdotV), 0.05);

    return NdotL * (A + B * cosPhi * sinAlpha * tanBeta);
}

float ggxSpecular(vec3 N, vec3 V, vec3 L, float roughness, float f0) {
    vec3 H = normalize(V + L);
    float NdotH = max(dot(N, H), 0.0);
    float NdotV = max(dot(N, V), 0.001);
    float NdotL = max(dot(N, L), 0.001);
    float VdotH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.04);
    float a2 = a * a;
    float denom = NdotH * NdotH * (a2 - 1.0) + 1.0;
    float D = a2 / (3.14159265 * denom * denom);

    float k = (roughness + 1.0);
    k = (k * k) / 8.0;
    float Gv = NdotV / (NdotV * (1.0 - k) + k);
    float Gl = NdotL / (NdotL * (1.0 - k) + k);

    float F = f0 + (1.0 - f0) * pow(1.0 - VdotH, 5.0);
    return (D * Gv * Gl * F) / (4.0 * NdotV * NdotL + 0.001);
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Lighting Rig
// -----------------------------------------------------------------------------

void getLightRig(int lightMode, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (lightMode == 1) {
        // Pure neutral grayscale
        keyDir = normalize(vec3(-0.68, 0.58, 0.45));
        keyCol = vec3(2.25);
        fillDir = normalize(vec3(0.75, 0.38, 0.54));
        fillCol = vec3(0.55);
        rimDir = normalize(vec3(0.60, 0.52, -0.61));
        rimCol = vec3(0.85);
    } else if (lightMode == 2) {
        // Grazing raking light to sculpt 3D lenticel cavities & cell micro-relief
        keyDir = normalize(vec3(-0.93, 0.21, 0.29));
        keyCol = vec3(2.85, 2.60, 2.30);
        fillDir = normalize(vec3(0.72, 0.46, 0.52));
        fillCol = vec3(0.32, 0.35, 0.40);
        rimDir = normalize(vec3(0.68, 0.36, -0.64));
        rimCol = vec3(0.95, 0.90, 0.85);
    } else if (lightMode == 3) {
        // Backlit rim light
        keyDir = normalize(vec3(0.14, 0.46, -0.88));
        keyCol = vec3(3.10, 2.90, 2.65);
        fillDir = normalize(vec3(-0.52, 0.48, 0.70));
        fillCol = vec3(0.62, 0.60, 0.58);
        rimDir = normalize(vec3(-0.74, 0.38, -0.55));
        rimCol = vec3(1.15, 1.18, 1.25);
    } else {
        // Hero museum studio key
        keyDir = normalize(vec3(-0.68, 0.58, 0.45));
        keyCol = vec3(2.35, 2.22, 2.04);
        fillDir = normalize(vec3(0.76, 0.40, 0.51));
        fillCol = vec3(0.46, 0.50, 0.56);
        rimDir = normalize(vec3(0.62, 0.50, -0.60));
        rimCol = vec3(0.92, 0.96, 1.04);
    }
}

// -----------------------------------------------------------------------------
// Main Raymarch & Material Evaluation
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera modes: 0 = Hero 3/4 view, 1 = ~2.5x Macro on lenticels & cellular matrix
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on front-right cork wall, lenticel cluster, and wine stain line
        ro = vec3(0.50, 0.68, 1.32);
        ta = vec3(0.02, 0.60, 0.04);
        fov = 2.45;
    } else {
        // Hero 3/4 museum framing showing full chamfered cork grounded on studio bench with clean margin
        ro = vec3(1.50, 1.72, 3.55);
        ta = vec3(0.0, 0.72, 0.0);
        fov = 1.75;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Raymarch scene (conservative step factor for 3D carved lenticel fidelity)
    float t = 0.0;
    float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0007) {
            hit = true;
            break;
        }
        // Conservative step near the carved cork surface
        float stepScale = (d < 0.14) ? 0.65 : 0.90;
        t += d * stepScale;
        if (t > tMax) break;
    }

    vec3 col = sampleStudioEnv(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule 2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        getLightRig(uLightMode, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

        vec3 V = -rd;
        vec3 N;
        vec3 albedo;
        float roughness;
        float specF0;
        float velvetSheen = 0.0;

        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
            // Subtle architectural studio plaster bench with fine mineral micro-grain
            float benchGrain = fbm3(vec3(p.xz * 7.5, 0.4));
            float fineSpeck = noise3D(vec3(p.xz * 42.0, 1.2));
            float radialVig = smoothstep(4.8, 0.6, length(p.xz));

            vec3 benchWarm = vec3(0.56, 0.54, 0.51);
            vec3 benchNeutral = vec3(0.54);
            albedo = (uLightMode == 1) ? benchNeutral : benchWarm;
            albedo *= mix(0.84, 1.03, radialVig);
            albedo *= (0.95 + 0.07 * benchGrain + 0.03 * (fineSpeck - 0.5));

            roughness = 0.88;
            specF0 = 0.028;
        } else {
            N = calcHeroNormal(p);

            // Evaluate closed-cell suberin matrix (2-scale 3D Voronoi)
            vec2 cellCoarse = voronoi3D(p * 34.0);
            vec2 cellFine = voronoi3D(p * 86.0);
            float cellWall = smoothstep(0.03, 0.16, cellCoarse.y) * 0.55 + smoothstep(0.03, 0.18, cellFine.y) * 0.45;
            float cellCore = smoothstep(0.0, 0.65, cellCoarse.x);

            // Fine normal micro-perturbation from suberin cell walls
            vec3 cellGrad = vec3(
                noise3D(p * 64.0 + vec3(0.02, 0.0, 0.0)) - noise3D(p * 64.0 - vec3(0.02, 0.0, 0.0)),
                noise3D(p * 64.0 + vec3(0.0, 0.02, 0.0)) - noise3D(p * 64.0 - vec3(0.0, 0.02, 0.0)),
                noise3D(p * 64.0 + vec3(0.0, 0.0, 0.02)) - noise3D(p * 64.0 - vec3(0.0, 0.0, 0.02))
            );
            N = normalize(N + cellGrad * 0.14);

            // Lenticels & growth-ring tonal bands
            vec3 lent = evalLenticels(p);
            float rings = evalGrowthRings(p);
            float macroPatch = fbm3(p * 2.8 + vec3(5.2, 1.9, 8.4));

            // Warm tan-honey closed-cell suberin palette
            vec3 corkLight = vec3(0.68, 0.50, 0.31);
            vec3 corkMid   = vec3(0.55, 0.38, 0.22);
            vec3 corkBand  = vec3(0.45, 0.30, 0.17);

            vec3 baseCork = mix(corkMid, corkLight, clamp(0.45 + 0.40 * macroPatch + 0.20 * cellWall, 0.0, 1.0));
            // Subtle growth-ring tonal bands
            baseCork = mix(baseCork, corkBand, (1.0 - rings) * 0.32);
            // Tiny closed-cell interior darkening
            baseCork *= mix(0.84, 1.06, cellWall * 0.7 + cellCore * 0.3);

            // Deep, dark, dusty reddish-brown lenticel tissue
            float lentDust = noise3D(p * 52.0 + vec3(3.7, 9.1, 2.4));
            vec3 lenticelRim  = vec3(0.26, 0.115, 0.060);
            vec3 lenticelDeep = vec3(0.14, 0.060, 0.036);
            vec3 lentCol = mix(lenticelRim, lenticelDeep, clamp(lent.x * 1.45, 0.0, 1.0));
            lentCol *= (0.85 + 0.30 * lentDust);

            float lentBlend = smoothstep(0.06, 0.72, lent.z);
            albedo = mix(baseCork, lentCol, lentBlend);

            // Ultra-matte dry velvety roughness
            roughness = mix(0.90, 0.97, lentBlend);
            roughness += (1.0 - cellWall) * 0.04;
            specF0 = mix(0.022, 0.012, lentBlend);
            velvetSheen = mix(0.16, 0.04, lentBlend);

            // Wine capillary absorption (uOpen 0..1)
            vec2 wine = evalWineStain(p, lent.z);
            float wineStain = wine.x;
            float wineWet = wine.y;

            if (wineStain > 0.001) {
                // Deep burgundy wine palette: plum-garnet at capillary feather, deep Cabernet lower down
                vec3 wineFeather = vec3(0.28, 0.048, 0.078);
                vec3 wineDeep    = vec3(0.145, 0.022, 0.042);
                vec3 wineInPore  = vec3(0.095, 0.018, 0.032);

                vec3 wineTint = mix(wineFeather, wineDeep, smoothstep(0.15, 0.85, wineWet));
                wineTint = mix(wineTint, wineInPore, lentBlend * 0.75);

                // Multiply + pigment absorption blend so cork grain & growth rings still read through
                vec3 stainedCork = mix(albedo * vec3(0.55, 0.16, 0.22), wineTint, 0.78);
                albedo = mix(albedo, stainedCork, wineStain);

                // Damp lower wine-stained region gains a subtle satin sheen
                roughness = mix(roughness, mix(0.46, 0.66, lentBlend), wineWet * 0.82);
                specF0 = mix(specF0, 0.042, wineWet * 0.80);
                velvetSheen *= (1.0 - 0.75 * wineWet);
            }

            // Pure neutral grayscale lighting mode still preserves true material color under neutral light
            // (do not desaturate material albedo; only lighting/env is pure neutral grayscale)
        }

        // Shadow & AO (Rule 3: bias p + N * 0.014, tMin = 0.025, step max(h, 0.015))
        float shKey = softShadow(p + N * 0.014, keyDir, 6.0, 12.0);
        float shRim = softShadow(p + N * 0.014, rimDir, 6.0, 10.0);
        float ao = calcAO(p, N);

        // Extra cavity darkening inside deeply carved lenticels (bounded to preserve shadow detail)
        if (!isBench) {
            vec3 lentAO = evalLenticels(p);
            ao *= (1.0 - 0.42 * lentAO.x);
        }

        // Direct lighting: Oren-Nayar diffuse + GGX specular
        float diffKey = orenNayarDiffuse(N, V, keyDir, roughness);
        float diffFill = orenNayarDiffuse(N, V, fillDir, roughness);
        float diffRim = orenNayarDiffuse(N, V, rimDir, roughness);

        float specKey = ggxSpecular(N, V, keyDir, roughness, specF0) * max(dot(N, keyDir), 0.0);
        float specRim = ggxSpecular(N, V, rimDir, roughness, specF0) * max(dot(N, rimDir), 0.0);

        vec3 direct = vec3(0.0);
        direct += (albedo * diffKey + vec3(specKey)) * keyCol * shKey;
        direct += (albedo * diffFill) * fillCol * mix(0.55, 1.0, ao);
        direct += (albedo * diffRim + vec3(specRim)) * rimCol * shRim;

        // Studio IBL diffuse + subtle environment reflection
        vec3 envDiff = sampleStudioEnv(N, uLightMode);
        vec3 R = reflect(-V, N);
        vec3 envSpec = sampleStudioEnv(R, uLightMode);
        float fresnel = specF0 + (1.0 - specF0) * pow(1.0 - max(dot(N, V), 0.0), 5.0);

        vec3 ambient = albedo * envDiff * 0.64 * ao;
        ambient += envSpec * fresnel * (1.0 - roughness * 0.85) * ao;

        // Subtle studio room-bounce floor so deepest lenticel crevices stay richly legible (lumMin >= 12)
        if (!isBench) {
            ambient += albedo * 0.055 + vec3(0.0055, 0.0042, 0.0034);
        }

        // Dry cork velvety micro-fiber grazing sheen
        if (!isBench && velvetSheen > 0.001) {
            float grazing = pow(1.0 - max(dot(N, V), 0.0), 3.2);
            vec3 sheenCol = mix(albedo * 1.45, vec3(0.95, 0.86, 0.72), 0.35);
            if (uLightMode == 1) sheenCol = mix(albedo * 1.45, vec3(0.92), 0.35);
            ambient += sheenCol * grazing * velvetSheen * (0.35 + 0.65 * shKey) * ao;
        }

        // Subtle warm bounce from the bench onto the lower cork
        if (!isBench) {
            float benchBounce = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.65, 0.0, p.y);
            vec3 bounceCol = (uLightMode == 1) ? vec3(0.18) : vec3(0.20, 0.19, 0.17);
            ambient += albedo * bounceCol * benchBounce * 0.45 * ao;
        }

        col = direct + ambient;

        // Soft studio horizon blend for far bench
        if (isBench) {
            float fog = smoothstep(3.2, 12.5, t);
            col = mix(col, sampleStudioEnv(rd, uLightMode), fog);
        }
    }

    // Subtle exposure calibration & ACES Filmic tone mapping (Rule 4)
    col *= 0.92;
    col = acesToneMap(col);

    // Gentle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
