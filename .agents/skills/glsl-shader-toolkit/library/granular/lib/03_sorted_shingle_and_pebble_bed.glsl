#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// 03_sorted_shingle_and_pebble_bed.glsl
// 3D bevel-edged specimen mound of tightly packed, imbricated rounded river
// pebbles and coastal shingle grounded on a studio bench.
// Lithologies: slate gray, ochre chert, white-veined quartz, warm granite,
// terracotta jasper, with fine sand & grit filling interstitial voids.
// uOpen (0..1): wets pebbles & sand to glossy saturated dark sheen.
// ============================================================================

const float PI = 3.14159265359;
const float TAU = 6.28318530718;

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

vec3 hash32(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(
            mix(hash13(i + vec3(0.0, 0.0, 0.0)), hash13(i + vec3(1.0, 0.0, 0.0)), u.x),
            mix(hash13(i + vec3(0.0, 1.0, 0.0)), hash13(i + vec3(1.0, 1.0, 0.0)), u.x),
            u.y
        ),
        mix(
            mix(hash13(i + vec3(0.0, 0.0, 1.0)), hash13(i + vec3(1.0, 0.0, 1.0)), u.x),
            mix(hash13(i + vec3(0.0, 1.0, 1.0)), hash13(i + vec3(1.0, 1.0, 1.0)), u.x),
            u.y
        ),
        u.z
    );
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise3(p);
        p = p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi returning vec2(minDist, cellId)
vec2 voronoi3(vec3 p) {
    vec3 n = floor(p);
    vec3 f = fract(p);
    float md = 8.0;
    float id = 0.0;
    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 g = vec3(float(x), float(y), float(z));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md) {
                    md = d;
                    id = hash13(n + g);
                }
            }
        }
    }
    return vec2(sqrt(md), id);
}

// ----------------------------------------------------------------------------
// SDF Primitives & Transforms
// ----------------------------------------------------------------------------

mat2 rot2(float a) {
    float s = sin(a), c = cos(a);
    return mat2(c, -s, s, c);
}

float sdRoundRect2D(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - (b - vec2(r));
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdBox3(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float smax(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return max(a, b) + h * h * k * 0.25;
}

// Accurate gradient-normalized ellipsoid SDF
float sdEllipsoid(vec3 p, vec3 r) {
    float k0 = length(p / r);
    float k1 = length(p / (r * r));
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

// ----------------------------------------------------------------------------
// Specimen Mound & Shingle Geometry
// ----------------------------------------------------------------------------

// Footprint and top height of the bevel-edged sand/gravel specimen mound
float moundFootprint(vec2 xz) {
    return sdRoundRect2D(xz, vec2(1.36, 0.96), 0.11);
}

float moundTopHeight(vec2 xz, float dFoot) {
    // Gentle domed crown + subtle natural sedimentary undulation
    float crown = 0.062 * smoothstep(0.0, 0.72, -dFoot);
    float undul = 0.016 * sin(xz.x * 2.2 + 0.4) * cos(xz.y * 2.5 - 0.3)
                + 0.008 * sin(xz.x * 5.1 - xz.y * 3.7);
    return 0.125 + crown + undul;
}

// Bevel-edged sand bed SDF (grounded cleanly at y = 0.0)
float mapSandBed(vec3 p) {
    float dFoot = moundFootprint(p.xz);
    float topY = moundTopHeight(p.xz, dFoot);

    // 45-degree beveled perimeter wall:
    // At y = 0.0, base footprint extends to dFoot = +0.105 (approx 1.465 x 1.065)
    // At y = 0.125, top shoulder is at dFoot = -0.020
    float dBevel = (dFoot + p.y - 0.105) * 0.70710678;

    // Fine granular sand surface relief on top and bevel
    float microSand = (vnoise3(vec3(p.xz * 26.0, 1.3)) - 0.5) * 0.0045
                    + (vnoise3(vec3(p.xz * 64.0, 4.7)) - 0.5) * 0.0018;
    float dTop = p.y - (topY + microSand);
    float dSide = dBevel + microSand * 0.5;

    float dMound = smax(dTop, dSide, 0.022);
    // Sharp flat contact on studio bench y = 0.0
    dMound = max(dMound, -p.y);
    return dMound;
}

struct PebbleHit {
    float d;
    float id;
    vec3 localP;
    vec3 radii;
    int layer; // 0 = sand, 1 = primary cobble, 2 = secondary shingle
};

// Evaluate one jittered pebble layer over a 3x3 XZ neighborhood
void evalPebbleLayer(
    vec3 p,
    float cellSize,
    vec2 gridOffset,
    float gridAngle,
    int layerIdx,
    inout PebbleHit best
) {
    mat2 Rgrid = rot2(gridAngle);
    mat2 RgridInv = rot2(-gridAngle);
    vec2 pRot = Rgrid * (p.xz - gridOffset);
    vec2 baseCell = floor(pRot / cellSize);

    for (int dz = -1; dz <= 1; dz++) {
        for (int dx = -1; dx <= 1; dx++) {
            vec2 cell = baseCell + vec2(float(dx), float(dz));
            vec2 seed = cell + vec2(float(layerIdx) * 37.3, float(layerIdx) * 19.7);
            vec3 hA = hash32(seed);
            vec3 hB = hash32(seed + vec2(11.7, 23.1));

            // Jittered center inside cell
            vec2 jitter = (hA.xy - 0.5) * 0.54;
            vec2 cRot = (cell + 0.5 + jitter) * cellSize;
            vec2 cXZ = RgridInv * cRot + gridOffset;

            float dFoot = moundFootprint(cXZ);
            // Keep primary cobbles inside top shoulder; smaller shingle extends onto bevel
            float edgeLimit = (layerIdx == 1) ? -0.045 : 0.055;
            if (dFoot > edgeLimit) continue;

            // Spatial coastal sorting: slightly larger cobbles left-rear, finer front-right
            float sortGrad = clamp(0.5 - 0.22 * cXZ.x - 0.16 * cXZ.y, 0.25, 0.85);
            float edgeScale = smoothstep(edgeLimit, edgeLimit - 0.16, dFoot);
            float sizeMul = mix(0.84, 1.12, sortGrad) * mix(0.68, 1.0, edgeScale);

            // Oblate / prolate river pebble proportions
            vec3 rad;
            if (layerIdx == 1) {
                float rx = cellSize * mix(0.38, 0.54, hA.z) * sizeMul;
                float rz = rx * mix(0.62, 0.92, hB.x);
                float ry = rx * mix(0.36, 0.56, hB.y);
                rad = vec3(rx, ry, rz);
            } else {
                float rx = cellSize * mix(0.36, 0.52, hA.z) * sizeMul;
                float rz = rx * mix(0.64, 0.94, hB.x);
                float ry = rx * mix(0.38, 0.58, hB.y);
                rad = vec3(rx, ry, rz);
            }

            // Vertical resting height on sand mound (or sloped bevel for edge shingle)
            float topY = moundTopHeight(cXZ, dFoot);
            float bevelY = max(0.015, 0.105 - dFoot);
            float bedY = min(topY, bevelY);

            // Embed lower portion into sand bed so cobbles nest tightly with deep pockets
            float embed = (layerIdx == 1)
                ? mix(0.18, 0.44, hB.z) * rad.y
                : mix(-0.08, 0.26, hB.z) * rad.y;
            float cY = max(rad.y * 0.72, bedY + embed);

            vec3 q = p - vec3(cXZ.x, cY, cXZ.y);

            // Quick sphere-bound cull before rotation & ellipsoid evaluation
            float maxR = max(rad.x, max(rad.y, rad.z)) + 0.02;
            if (dot(q, q) > (best.d + maxR) * (best.d + maxR) && best.d > 0.0) {
                continue;
            }

            // Imbrication: coherent river-current tilt (dipping toward -X/+Z) + natural yaw/roll
            float yaw = (hA.x - 0.5) * 1.35 + 0.35;
            float imbPitch = mix(0.22, 0.44, hB.y) * ((layerIdx == 1) ? 1.0 : 0.75);
            float roll = (hB.z - 0.5) * 0.28;

            // Extra outward tilt for small shingle resting on the beveled shoulder
            if (dFoot > -0.04) {
                vec2 outDir = normalize(cXZ + vec2(1e-4));
                q.y -= dot(q.xz, outDir) * 0.12;
            }

            q.xz = rot2(yaw) * q.xz;
            q.xy = rot2(imbPitch) * q.xy;
            q.yz = rot2(roll) * q.yz;

            // Subtle water-worn organic asymmetry (Lipschitz-safe small perturbation)
            float asym = 0.0055 * sin(q.x * 19.0 + hA.z * TAU) * cos(q.z * 17.0 + hB.x * TAU)
                       + 0.0032 * sin(q.y * 23.0 + q.x * 13.0 + hB.y * TAU);
            float d = sdEllipsoid(q, rad) + asym * min(rad.y / 0.06, 1.2);
            // Keep pebbles cleanly grounded on bench
            d = max(d, -p.y);

            if (d < best.d) {
                best.d = d;
                best.id = hash12(seed + vec2(4.1, 7.9));
                best.localP = q;
                best.radii = rad;
                best.layer = layerIdx;
            }
        }
    }
}

PebbleHit mapHeroDetailed(vec3 p) {
    PebbleHit hit;
    hit.d = 1e5;
    hit.id = 0.0;
    hit.localP = vec3(0.0);
    hit.radii = vec3(0.1);
    hit.layer = 0;

    // Fast bounding box early-out for rays far from specimen
    float dBound = sdBox3(p - vec3(0.0, 0.20, 0.0), vec3(1.68, 0.34, 1.28));
    if (dBound > 0.14) {
        hit.d = dBound;
        return hit;
    }

    // 1. Interstitial sand & bevel-edged mound base
    hit.d = mapSandBed(p);

    // 2. Primary tightly packed, imbricated river cobbles
    evalPebbleLayer(p, 0.315, vec2(0.03, -0.02), 0.18, 1, hit);

    // 3. Secondary coastal shingle & gravel nestled in voids and bevel shoulders
    evalPebbleLayer(p, 0.168, vec2(-0.07, 0.05), -0.47, 2, hit);

    return hit;
}

float mapHero(vec3 p) {
    return mapHeroDetailed(p).d;
}

float mapScene(vec3 p) {
    float dBench = p.y;
    float dHero = mapHero(p);
    return min(dBench, dHero);
}

// ----------------------------------------------------------------------------
// Normals, Soft Shadows, and Ambient Occlusion
// ----------------------------------------------------------------------------

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormalHero(vec3 p) {
    const float eps = 0.0011;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

// Rule (3): Clean hero-only soft shadow (res = min(res, k*h/t), no ph formula)
float softShadowHero(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.005 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Multi-scale ambient occlusion carving deep 3D shadow pockets between cobbles
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 6; i++) {
        float h = 0.012 + 0.028 * float(i * i) * 0.25;
        float d = mapScene(p + n * h);
        occ += max(h - d, 0.0) * sca;
        sca *= 0.62;
    }
    return clamp(1.0 - 2.35 * occ, 0.14, 1.0);
}

// ----------------------------------------------------------------------------
// Lithology & Surface Materials
// ----------------------------------------------------------------------------

struct SurfaceMat {
    vec3 albedo;
    float roughness;
    float coat;
    float coatRoughness;
    vec3 bumpN;
};

// Procedural lithology shader in pebble-local space
SurfaceMat evalPebbleMaterial(PebbleHit hit, vec3 worldP, vec3 N, float wetness) {
    SurfaceMat m;
    vec3 q = hit.localP;
    float id = hit.id;
    float id2 = fract(id * 17.371);
    float id3 = fract(id * 53.193);

    // Normalized coordinate within pebble for subtle cortex/weathering
    vec3 qNorm = q / max(hit.radii, vec3(0.01));
    float fLow = fbm3(q * 11.0 + vec3(id * 29.0, id2 * 17.0, id3 * 13.0));
    float fMed = fbm3(q * 28.0 + vec3(id2 * 41.0, id * 23.0, id3 * 31.0));
    float fFine = vnoise3(q * 78.0 + vec3(id * 71.0));

    vec3 dryAlbedo = vec3(0.3);
    float dryRough = 0.55;
    float microBump = (fFine - 0.5) * 0.04;

    if (id < 0.24) {
        // 1. SLATE GRAY — blue-charcoal metamorphic slate with fine cleavage bands
        float lam = sin(q.y * 95.0 + fLow * 5.0 + id2 * TAU) * 0.5 + 0.5;
        vec3 baseA = mix(vec3(0.14, 0.16, 0.19), vec3(0.24, 0.26, 0.29), id2);
        vec3 baseB = baseA * 1.28 + vec3(0.02, 0.02, 0.03);
        dryAlbedo = mix(baseA, baseB, smoothstep(0.3, 0.75, lam) * 0.55 + fMed * 0.25);
        // Occasional hairline calcite vein
        float veinField = abs(q.x * 1.2 + q.z * 0.7 + (fLow - 0.5) * 0.14);
        float vein = (1.0 - smoothstep(0.002, 0.008, veinField)) * step(0.55, id3);
        dryAlbedo = mix(dryAlbedo, vec3(0.68, 0.67, 0.64), vein * 0.72);
        dryRough = mix(0.44, 0.58, fMed);
        microBump = (lam - 0.5) * 0.035 + (fFine - 0.5) * 0.025;
    } else if (id < 0.45) {
        // 2. OCHRE CHERT / FLINT — waxy banded honey-ochre & olive-tan silica
        float band = sin((q.y * 42.0 + q.x * 18.0) + fLow * 6.5) * 0.5 + 0.5;
        vec3 ochreDark = mix(vec3(0.30, 0.20, 0.09), vec3(0.24, 0.21, 0.12), id3);
        vec3 ochreLight = mix(vec3(0.56, 0.40, 0.18), vec3(0.62, 0.48, 0.26), id2);
        dryAlbedo = mix(ochreDark, ochreLight, smoothstep(0.2, 0.85, band * 0.65 + fMed * 0.35));
        // Subtle paler weathered flint cortex along top rim
        float cortex = smoothstep(0.72, 1.05, length(qNorm)) * fLow;
        dryAlbedo = mix(dryAlbedo, vec3(0.64, 0.58, 0.46), cortex * 0.28);
        dryRough = mix(0.34, 0.46, fMed);
        microBump = (fFine - 0.5) * 0.02;
    } else if (id < 0.64) {
        // 3. WHITE-VEINED QUARTZ — split between dark veined cobbles & milky vein quartz
        if (id2 < 0.58) {
            // Dark coastal quartzite/basalt cobble crisscrossed by crisp white quartz veins
            vec3 host = mix(vec3(0.15, 0.17, 0.17), vec3(0.22, 0.24, 0.22), fMed);
            float v1 = abs(q.x * 0.9 - q.z * 0.6 + (fLow - 0.5) * 0.12);
            float v2 = abs(q.z * 1.1 + q.y * 0.8 - 0.02 + (fMed - 0.5) * 0.08);
            float vein1 = 1.0 - smoothstep(0.004, 0.015, v1);
            float vein2 = (1.0 - smoothstep(0.002, 0.008, v2)) * 0.85;
            float vein = clamp(max(vein1, vein2), 0.0, 1.0);
            dryAlbedo = mix(host, vec3(0.76, 0.74, 0.70), vein * 0.92);
            dryRough = mix(0.46, 0.34, vein);
            microBump = (fFine - 0.5) * 0.03 - vein * 0.015;
        } else {
            // Milky white-cream river quartz with subtle iron-ochre mineral seam
            vec3 milky = mix(vec3(0.66, 0.64, 0.60), vec3(0.78, 0.75, 0.70), fLow);
            float seam = 1.0 - smoothstep(0.005, 0.024, abs(q.x * 0.8 + q.y * 0.7 + (fLow - 0.5) * 0.11));
            dryAlbedo = mix(milky, vec3(0.56, 0.38, 0.22), seam * 0.52);
            dryRough = mix(0.32, 0.44, fMed);
            microBump = (fFine - 0.5) * 0.022;
        }
    } else if (id < 0.83) {
        // 4. WARM GRANITE — coarse interlocking feldspar, quartz & black biotite crystals
        vec2 crystal = voronoi3(q * 62.0 + vec3(id * 19.0));
        float cid = crystal.y;
        vec3 colCryst;
        if (cid < 0.36) {
            // Salmon-pink potassium feldspar
            colCryst = mix(vec3(0.56, 0.35, 0.27), vec3(0.66, 0.44, 0.34), fract(cid * 11.0));
        } else if (cid < 0.64) {
            // Cream plagioclase
            colCryst = mix(vec3(0.62, 0.58, 0.52), vec3(0.70, 0.66, 0.60), fract(cid * 13.0));
        } else if (cid < 0.84) {
            // Smoky gray quartz
            colCryst = mix(vec3(0.34, 0.33, 0.32), vec3(0.46, 0.45, 0.43), fract(cid * 17.0));
        } else {
            // Dark biotite mica flecks
            colCryst = vec3(0.07, 0.07, 0.08);
        }
        dryAlbedo = colCryst * mix(0.88, 1.08, fLow);
        dryRough = mix(0.62, 0.76, crystal.x);
        // Mica crystals catch slight specular glints
        if (cid >= 0.84) dryRough = 0.28;
        microBump = (crystal.x - 0.45) * 0.075;
    } else {
        // 5. TERRACOTTA JASPER — rich iron-oxide red-brown with hematite swirls & quartz thread
        float swirl = fbm3(q * 16.0 + vec3(fLow * 2.2, id2 * 9.0, id3 * 7.0));
        vec3 jaspDeep = vec3(0.28, 0.09, 0.07);
        vec3 jaspWarm = mix(vec3(0.48, 0.17, 0.11), vec3(0.58, 0.24, 0.13), id2);
        dryAlbedo = mix(jaspDeep, jaspWarm, smoothstep(0.25, 0.78, swirl));
        float thread = 1.0 - smoothstep(0.002, 0.007, abs(q.z - q.x * 0.4 + (fLow - 0.5) * 0.09));
        dryAlbedo = mix(dryAlbedo, vec3(0.70, 0.66, 0.60), thread * step(0.45, id3) * 0.65);
        dryRough = mix(0.34, 0.46, fMed);
        microBump = (fFine - 0.5) * 0.022;
    }

    // Subtle natural mineral dust / salt-spray lightening on dry exposed tops
    float dryDust = smoothstep(0.35, 0.95, N.y) * fMed * (1.0 - wetness);
    dryAlbedo = mix(dryAlbedo, dryAlbedo * 1.12 + vec3(0.045, 0.042, 0.038), dryDust * 0.35);

    // Physical wetting response (uOpen 0 -> 1):
    // Water fills micro-pores, reducing diffuse scatter -> darker, richer chroma
    vec3 wetAlbedo = pow(max(dryAlbedo, vec3(0.005)), vec3(1.42)) * 0.62;
    // Preserve slight luminance floor for very dark stones so detail stays legible
    wetAlbedo = max(wetAlbedo, vec3(0.022));

    // Slightly stronger capillary wetness in lower crevices & sides
    float localWet = clamp(wetness * mix(1.12, 0.92, smoothstep(0.08, 0.28, worldP.y)), 0.0, 1.0);

    m.albedo = mix(dryAlbedo, wetAlbedo, localWet);
    m.roughness = mix(dryRough, max(0.08, dryRough * 0.26), localWet);
    m.coat = localWet * 0.92;
    m.coatRoughness = mix(0.14, 0.045, localWet);

    // Analytical-style micro-bump perturbation for mineral grain
    vec3 grad = vec3(
        vnoise3(worldP * 95.0 + vec3(0.13, 0.0, 0.0)) - vnoise3(worldP * 95.0 - vec3(0.13, 0.0, 0.0)),
        0.0,
        vnoise3(worldP * 95.0 + vec3(0.0, 0.0, 0.13)) - vnoise3(worldP * 95.0 - vec3(0.0, 0.0, 0.13))
    );
    float bumpStrength = mix(1.0, 0.45, localWet) * (0.35 + abs(microBump) * 5.0);
    m.bumpN = normalize(N + grad * bumpStrength * 0.14);
    return m;
}

// Fine coastal sand & grit filling the interstitial voids and beveled base
SurfaceMat evalSandMaterial(vec3 worldP, vec3 N, float wetness) {
    SurfaceMat m;
    vec2 grain = voronoi3(worldP * 115.0);
    float gid = grain.y;
    float fPatch = fbm3(worldP * 14.0);

    // Mixed mineral sand grains: warm quartz, pale shell, amber feldspar, dark basalt grit
    vec3 col;
    if (gid < 0.45) {
        col = mix(vec3(0.48, 0.41, 0.31), vec3(0.58, 0.50, 0.39), fract(gid * 9.3));
    } else if (gid < 0.72) {
        col = mix(vec3(0.38, 0.32, 0.25), vec3(0.45, 0.37, 0.28), fract(gid * 13.7));
    } else if (gid < 0.88) {
        col = vec3(0.64, 0.59, 0.50); // pale shell / quartz grit
    } else {
        col = vec3(0.14, 0.13, 0.12); // dark basalt / magnetite grain
    }

    vec3 drySand = col * mix(0.86, 1.12, fPatch);
    // Wet sand darkens strongly from capillary water
    vec3 wetSand = pow(max(drySand, vec3(0.005)), vec3(1.55)) * 0.44;
    wetSand = max(wetSand, vec3(0.020));

    float localWet = clamp(wetness * 1.08, 0.0, 1.0);
    m.albedo = mix(drySand, wetSand, localWet);
    m.roughness = mix(0.86, 0.24, localWet);
    // Tiny specular quartz sand glints when wet
    float glint = step(0.82, gid) * localWet;
    m.coat = localWet * 0.65 + glint * 0.25;
    m.coatRoughness = mix(0.22, 0.08, localWet);

    vec3 gN = (hash33(floor(worldP * 115.0)) - 0.5) * 0.38;
    m.bumpN = normalize(N + gN * mix(1.0, 0.55, localWet));
    return m;
}

// ----------------------------------------------------------------------------
// Studio Environment: Softboxes + Negative-Fill Flags
// ----------------------------------------------------------------------------

// Soft rectangular panel helper on directional sphere
float softPanel(vec3 rd, vec3 center, vec3 rightAxis, vec3 upAxis, vec2 halfExt, float softness) {
    float facing = dot(rd, center);
    if (facing <= 0.0) return 0.0;
    vec3 proj = rd / max(facing, 0.15) - center;
    vec2 uv = vec2(dot(proj, rightAxis), dot(proj, upAxis));
    vec2 d = abs(uv) - halfExt;
    float dist = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
    return 1.0 - smoothstep(-softness, softness, dist);
}

vec3 evalStudioSky(vec3 rd, int lightMode, float roughBlur) {
    rd = normalize(rd);
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    float blur = 0.08 + roughBlur * 0.55;

    vec3 sky = vec3(0.0);
    if (lightMode == 0) {
        // Mode 0: Hero studio cyclorama — warm-neutral key, cool fill, negative-fill flags
        sky = mix(vec3(0.11, 0.11, 0.12), vec3(0.24, 0.25, 0.27), smoothstep(0.35, 0.95, up));

        // Main overhead-left softbox
        vec3 kDir = normalize(vec3(-0.55, 0.72, 0.42));
        vec3 kRight = normalize(cross(vec3(0.0, 1.0, 0.0), kDir));
        vec3 kUp = cross(kDir, kRight);
        float keyBox = softPanel(rd, kDir, kRight, kUp, vec2(0.44, 0.30), blur);
        sky += vec3(2.25, 2.15, 1.98) * keyBox;

        // Soft cool fill softbox on right
        vec3 fDir = normalize(vec3(0.75, 0.48, 0.44));
        vec3 fRight = normalize(cross(vec3(0.0, 1.0, 0.0), fDir));
        vec3 fUp = cross(fDir, fRight);
        float fillBox = softPanel(rd, fDir, fRight, fUp, vec2(0.55, 0.40), blur + 0.15);
        sky += vec3(0.72, 0.79, 0.88) * fillBox;

        // Subtle rear strip rim softbox
        vec3 rDir = normalize(vec3(0.12, 0.52, -0.84));
        vec3 rRight = normalize(cross(vec3(0.0, 1.0, 0.0), rDir));
        vec3 rUp = cross(rDir, rRight);
        float rimBox = softPanel(rd, rDir, rRight, rUp, vec2(0.65, 0.14), blur);
        sky += vec3(0.95, 0.96, 1.02) * rimBox;

        // Negative-fill flags (dark matte absorbers for crisp wet-stone contrast)
        vec3 nDir1 = normalize(vec3(-0.88, 0.18, -0.44));
        vec3 nR1 = normalize(cross(vec3(0.0, 1.0, 0.0), nDir1));
        vec3 nU1 = cross(nDir1, nR1);
        float neg1 = softPanel(rd, nDir1, nR1, nU1, vec2(0.45, 0.48), 0.10 + roughBlur * 0.25);

        vec3 nDir2 = normalize(vec3(0.15, 0.16, 0.97));
        vec3 nR2 = normalize(cross(vec3(0.0, 1.0, 0.0), nDir2));
        vec3 nU2 = cross(nDir2, nR2);
        float neg2 = softPanel(rd, nDir2, nR2, nU2, vec2(0.52, 0.34), 0.12 + roughBlur * 0.25);

        sky *= (1.0 - 0.72 * max(neg1, neg2));
    } else if (lightMode == 1) {
        // Mode 1: Pure neutral grayscale studio lighting (zero chromatic tint)
        sky = vec3(mix(0.14, 0.28, smoothstep(0.35, 0.95, up)));

        vec3 kDir = normalize(vec3(-0.50, 0.76, 0.42));
        vec3 kR = normalize(cross(vec3(0.0, 1.0, 0.0), kDir));
        vec3 kU = cross(kDir, kR);
        float keyBox = softPanel(rd, kDir, kR, kU, vec2(0.46, 0.32), blur);
        sky += vec3(2.10) * keyBox;

        vec3 fDir = normalize(vec3(0.72, 0.50, 0.48));
        vec3 fR = normalize(cross(vec3(0.0, 1.0, 0.0), fDir));
        vec3 fU = cross(fDir, fR);
        float fillBox = softPanel(rd, fDir, fR, fU, vec2(0.56, 0.42), blur + 0.14);
        sky += vec3(0.82) * fillBox;

        vec3 nDir = normalize(vec3(-0.85, 0.18, -0.48));
        vec3 nR = normalize(cross(vec3(0.0, 1.0, 0.0), nDir));
        vec3 nU = cross(nDir, nR);
        float neg = softPanel(rd, nDir, nR, nU, vec2(0.48, 0.48), 0.12 + roughBlur * 0.25);
        sky *= (1.0 - 0.68 * neg);
    } else if (lightMode == 2) {
        // Mode 2: Grazing raking light — low elevation strip softbox carving deep crevices
        sky = mix(vec3(0.07, 0.075, 0.085), vec3(0.14, 0.15, 0.17), smoothstep(0.3, 0.95, up));

        vec3 kDir = normalize(vec3(-0.92, 0.25, 0.29));
        vec3 kR = normalize(cross(vec3(0.0, 1.0, 0.0), kDir));
        vec3 kU = cross(kDir, kR);
        float keyBox = softPanel(rd, kDir, kR, kU, vec2(0.38, 0.16), blur);
        sky += vec3(2.65, 2.38, 2.02) * keyBox;

        // Gentle cool overhead bounce so deep shadow pockets stay legible
        vec3 fDir = normalize(vec3(0.58, 0.72, 0.38));
        vec3 fR = normalize(cross(vec3(0.0, 1.0, 0.0), fDir));
        vec3 fU = cross(fDir, fR);
        float fillBox = softPanel(rd, fDir, fR, fU, vec2(0.65, 0.45), blur + 0.20);
        sky += vec3(0.45, 0.50, 0.58) * fillBox;

        // Strong negative-fill on right low flank
        vec3 nDir = normalize(vec3(0.92, 0.15, -0.35));
        vec3 nR = normalize(cross(vec3(0.0, 1.0, 0.0), nDir));
        vec3 nU = cross(nDir, nR);
        float neg = softPanel(rd, nDir, nR, nU, vec2(0.50, 0.45), 0.12 + roughBlur * 0.25);
        sky *= (1.0 - 0.75 * neg);
    } else {
        // Mode 3: Backlit — elevated rear key softbox + soft front bounce fill
        sky = mix(vec3(0.08, 0.085, 0.095), vec3(0.17, 0.18, 0.21), smoothstep(0.3, 0.95, up));

        vec3 bDir = normalize(vec3(-0.18, 0.42, -0.89));
        vec3 bR = normalize(cross(vec3(0.0, 1.0, 0.0), bDir));
        vec3 bU = cross(bDir, bR);
        float backBox = softPanel(rd, bDir, bR, bU, vec2(0.60, 0.24), blur);
        sky += vec3(2.75, 2.60, 2.35) * backBox;

        vec3 fDir = normalize(vec3(0.42, 0.62, 0.66));
        vec3 fR = normalize(cross(vec3(0.0, 1.0, 0.0), fDir));
        vec3 fU = cross(fDir, fR);
        float frontFill = softPanel(rd, fDir, fR, fU, vec2(0.62, 0.45), blur + 0.18);
        sky += vec3(0.58, 0.62, 0.68) * frontFill;

        vec3 nDir = normalize(vec3(-0.90, 0.20, 0.35));
        vec3 nR = normalize(cross(vec3(0.0, 1.0, 0.0), nDir));
        vec3 nU = cross(nDir, nR);
        float neg = softPanel(rd, nDir, nR, nU, vec2(0.48, 0.45), 0.12 + roughBlur * 0.25);
        sky *= (1.0 - 0.72 * neg);
    }
    return sky;
}

// ----------------------------------------------------------------------------
// PBR Microfacet BRDF (GGX + Water Clearcoat)
// ----------------------------------------------------------------------------

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0) * (r + 1.0) * 0.125;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-4);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-4);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float x = clamp(1.0 - cosTheta, 0.0, 1.0);
    float x2 = x * x;
    return F0 + (1.0 - F0) * (x2 * x2 * x);
}

vec3 shadeDirectLight(
    vec3 N, vec3 V, vec3 L,
    vec3 lightCol, float shadow,
    vec3 albedo, float roughness,
    float coat, float coatRoughness
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0 || shadow <= 0.001) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Base dielectric stone layer (F0 = 0.04)
    float a = max(roughness * roughness, 0.008);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 F = F_Schlick(VoH, vec3(0.04));
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 diff = (1.0 - F) * albedo / PI;

    vec3 brdf = diff + spec;

    // Water clearcoat layer when uOpen > 0 (IOR 1.333 -> F0 = 0.02)
    if (coat > 0.001) {
        float ac = max(coatRoughness * coatRoughness, 0.0025);
        float Dc = D_GGX(NoH, ac);
        float Gc = G_Smith(NoV, NoL, coatRoughness);
        float Fc = (0.02 + 0.98 * pow(1.0 - VoH, 5.0)) * coat;
        float specC = (Dc * Gc * Fc) / max(4.0 * NoV * NoL, 0.001);
        brdf = brdf * (1.0 - Fc) + vec3(specC);
    }

    return brdf * lightCol * NoL * shadow;
}

// ----------------------------------------------------------------------------
// Lighting Rig Setup per uLightMode
// ----------------------------------------------------------------------------

void getLightRig(
    int mode,
    out vec3 keyDir, out vec3 keyCol, out float keyK,
    out vec3 fillDir, out vec3 fillCol,
    out vec3 rimDir, out vec3 rimCol
) {
    if (mode == 0) {
        // Hero studio lighting
        keyDir = normalize(vec3(-0.55, 0.72, 0.42));
        keyCol = vec3(2.35, 2.24, 2.06);
        keyK = 10.0;
        fillDir = normalize(vec3(0.75, 0.48, 0.44));
        fillCol = vec3(0.52, 0.58, 0.66);
        rimDir = normalize(vec3(0.12, 0.52, -0.84));
        rimCol = vec3(0.68, 0.70, 0.76);
    } else if (mode == 1) {
        // Pure neutral grayscale studio lighting
        keyDir = normalize(vec3(-0.50, 0.76, 0.42));
        keyCol = vec3(2.25);
        keyK = 10.0;
        fillDir = normalize(vec3(0.72, 0.50, 0.48));
        fillCol = vec3(0.62);
        rimDir = normalize(vec3(0.10, 0.55, -0.82));
        rimCol = vec3(0.55);
    } else if (mode == 2) {
        // Grazing raking light
        keyDir = normalize(vec3(-0.92, 0.25, 0.29));
        keyCol = vec3(2.85, 2.55, 2.15);
        keyK = 14.0;
        fillDir = normalize(vec3(0.58, 0.72, 0.38));
        fillCol = vec3(0.36, 0.40, 0.48);
        rimDir = normalize(vec3(0.30, 0.38, -0.87));
        rimCol = vec3(0.34, 0.36, 0.42);
    } else {
        // Backlit / rim-dominant light
        keyDir = normalize(vec3(-0.18, 0.42, -0.89));
        keyCol = vec3(2.80, 2.64, 2.38);
        keyK = 11.0;
        fillDir = normalize(vec3(0.42, 0.62, 0.66));
        fillCol = vec3(0.64, 0.68, 0.74);
        rimDir = normalize(vec3(0.55, 0.35, -0.75));
        rimCol = vec3(0.75, 0.74, 0.72);
    }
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
// Main Render
// ----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;
    float wetness = clamp(uOpen, 0.0, 1.0);

    // Camera rig: 0 = hero 3/4 establishing view, 1 = ~2.5x macro close-up
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.52, 0.68, 0.88);
        ta = vec3(-0.06, 0.16, 0.02);
        fl = 2.65;
    } else {
        ro = vec3(1.88, 2.02, 3.12);
        ta = vec3(0.0, 0.10, 0.04);
        fl = 2.05;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 bgCol = evalStudioSky(rd, uLightMode, 0.45);
    vec3 col = bgCol;

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        // Rule (2): Exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        float keyK;
        getLightRig(uLightMode, keyDir, keyCol, keyK, fillDir, fillCol, rimDir, rimCol);

        vec3 N;
        SurfaceMat mat;

        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
            // Matte studio bench with subtle mineral plaster texture
            float benchGrain = vnoise3(vec3(p.xz * 18.0, 2.0)) * 0.5
                             + vnoise3(vec3(p.xz * 55.0, 7.0)) * 0.5;
            vec3 benchBase;
            if (uLightMode == 1) {
                benchBase = vec3(0.30);
            } else if (uLightMode == 0) {
                benchBase = vec3(0.28, 0.275, 0.265);
            } else {
                benchBase = vec3(0.18, 0.185, 0.195);
            }
            mat.albedo = benchBase * mix(0.95, 1.05, benchGrain);
            mat.roughness = mix(0.76, 0.84, benchGrain);
            mat.coat = 0.0;
            mat.coatRoughness = 0.2;
            mat.bumpN = N;
        } else {
            N = calcNormalHero(p);
            PebbleHit ph = mapHeroDetailed(p);
            if (ph.layer == 0) {
                mat = evalSandMaterial(p, N, wetness);
            } else {
                mat = evalPebbleMaterial(ph, p, N, wetness);
            }
            if (uLightMode == 1) mat.albedo = vec3(0.42);
        }

        vec3 shadeN = mat.bumpN;

        // Rule (3): Clean hero-only soft shadow with exact bias p + N * 0.014
        float shKey = softShadowHero(p + N * 0.014, keyDir, 4.5, keyK);
        float shRim = softShadowHero(p + N * 0.014, rimDir, 4.0, 8.0);
        float ao = calcAO(p, N);

        // Multi-bounce indirect AO prevents dark crevices from crushing to pure black
        vec3 bounceAO = ao * (1.0 + (1.0 - ao) * mat.albedo * 1.15);

        // Direct lighting (key, fill, rim)
        vec3 direct = vec3(0.0);
        direct += shadeDirectLight(shadeN, V, keyDir, keyCol, shKey, mat.albedo, mat.roughness, mat.coat, mat.coatRoughness);
        direct += shadeDirectLight(shadeN, V, fillDir, fillCol, mix(0.35, 1.0, ao), mat.albedo, mat.roughness, mat.coat, mat.coatRoughness);
        direct += shadeDirectLight(shadeN, V, rimDir, rimCol, shRim, mat.albedo, mat.roughness, mat.coat, mat.coatRoughness);

        // Diffuse IBL from studio dome
        vec3 skyIrrad = evalStudioSky(shadeN, uLightMode, 0.92);
        vec3 diffIBL = (mat.albedo / PI) * skyIrrad * bounceAO * 0.95;

        // Specular IBL from studio softboxes & negative-fill flags
        vec3 R = reflect(-V, shadeN);
        float NoV = max(dot(shadeN, V), 0.001);
        vec3 Fbase = F_Schlick(NoV, vec3(0.04));
        vec3 specEnv = evalStudioSky(R, uLightMode, mat.roughness);
        float specOcc = clamp(ao * 1.15, 0.18, 1.0);
        vec3 specIBL = specEnv * Fbase * (1.0 - mat.roughness * 0.65) * specOcc * 0.55;

        // Wet water clearcoat IBL reflection
        vec3 coatIBL = vec3(0.0);
        if (mat.coat > 0.001) {
            float Fc = (0.02 + 0.98 * pow(1.0 - NoV, 5.0)) * mat.coat;
            vec3 coatEnv = evalStudioSky(R, uLightMode, mat.coatRoughness);
            diffIBL *= (1.0 - Fc);
            specIBL *= (1.0 - Fc);
            coatIBL = coatEnv * Fc * specOcc * 0.85;
        }

        col = direct + diffIBL + specIBL + coatIBL;

        // Seamless studio cyclorama distance fade on far bench
        if (isBench) {
            float fog = 1.0 - exp(-0.018 * t * t);
            col = mix(col, bgCol, clamp(fog, 0.0, 1.0));
        }
    }

    // Calibrated studio exposure + ACES filmic tone mapping
    col *= 0.96;
    col = acesToneMap(col);
    // Calibrated studio dynamic range: deep pockets ~19 sRGB, peak highlights <= 235 sRGB
    col = mix(vec3(0.0035), vec3(0.84), col);

    // Pure neutral grayscale enforcement in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
