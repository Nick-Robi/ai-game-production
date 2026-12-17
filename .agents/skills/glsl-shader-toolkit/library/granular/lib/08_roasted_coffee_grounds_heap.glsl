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
// 08_roasted_coffee_grounds_heap.glsl
// 3D conical heap of freshly ground dark-roast coffee grounds on a clean
// ceramic studio bench: angular faceted fragmented bean boulders, velvety
// powdery fines, pale papery silver-skin chaff flecks, subtle roasted
// coffee-oil micro-glints, and scattered stray grounds around the base.
// uOpen (0..1) coarsens grind size from fine espresso to chunky French press.
// ============================================================================

const float PI = 3.14159265359;
const float TAU = 6.28318530718;

// --- Hashing & Noise Primitives ---

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise3(p);
        p = p * 2.04 + vec3(13.7, 29.3, 47.1);
        a *= 0.5;
    }
    return v;
}

// --- Angular Faceted 3D Voronoi Grain Field ---
// Returns vec4(facetedDist, edgeSharpness, cellId, fracturePlane)
vec4 facetedVoronoi3D(vec3 p) {
    vec3 n = floor(p);
    vec3 f = fract(p);

    float md1 = 8.0;
    float md2 = 8.0;
    vec3 bestR = vec3(0.0);
    vec3 bestCell = vec3(0.0);

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 cell = n + g;
                vec3 o = hash33(cell);
                vec3 r = g + (0.14 + 0.72 * o) - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                    bestR = r;
                    bestCell = cell;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }

    float f1 = sqrt(md1);
    float f2 = sqrt(md2);
    float edge = f2 - f1;
    float id = hash13(bestCell + 19.37);

    // Per-cell random cleavage planes to carve angular fractured bean facets
    vec3 rndA = normalize(hash33(bestCell + 7.13) - 0.5 + vec3(1e-4));
    vec3 rndB = normalize(hash33(bestCell + 53.91) - 0.5 + vec3(1e-4));
    vec3 rndC = normalize(cross(rndA, rndB) + vec3(1e-4));
    float poly = max(
        max(abs(dot(bestR, rndA)), abs(dot(bestR, rndB))),
        abs(dot(bestR, rndC)) * 0.92
    );
    // Blend Euclidean F1 with polyhedral cleavage metric for sharp crushed chunks
    float angular = mix(f1, poly * 1.38, 0.58);

    // Which fracture plane dominates (for material variation between outer roast & broken core)
    float planeTag = step(abs(dot(bestR, rndA)), abs(dot(bestR, rndB)));
    return vec4(angular, edge, id, planeTag);
}

// Fast 2D angular Voronoi for scattered stray grounds on the ceramic bench
vec4 strayVoronoi2D(vec2 p) {
    vec2 n = floor(p);
    vec2 f = fract(p);

    float md = 8.0;
    vec2 bestR = vec2(0.0);
    vec2 bestCell = vec2(0.0);

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 cell = n + g;
            vec2 o = hash22(cell);
            vec2 r = g + (0.16 + 0.68 * o) - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                bestR = r;
                bestCell = cell;
            }
        }
    }

    float id = hash12(bestCell + 41.7);
    float ang = id * TAU;
    float ca = cos(ang), sa = sin(ang);
    vec2 q = mat2(ca, -sa, sa, ca) * bestR;
    // Asymmetric angular shard footprint (elongated broken coffee fragment)
    float aspect = mix(1.15, 1.95, hash12(bestCell + 9.2));
    vec2 qs = vec2(q.x * aspect, q.y);
    float facetD = max(abs(qs.x) * 0.866 + abs(qs.y) * 0.5, abs(qs.y));
    facetD = mix(length(qs), facetD, 0.65);

    return vec4(facetD, id, q.x, q.y);
}

// --- Heap Macro Profile ---

float heapBaseHeight(vec2 xz, float g) {
    float r = length(xz);
    float ang = atan(xz.y, xz.x);

    // Subtle organic pour asymmetry & natural avalanche flutes
    float lobe = 0.055 * sin(ang * 2.0 + 0.6)
               + 0.038 * cos(ang * 3.0 - 1.1)
               + 0.022 * sin(ang * 5.0 + 2.3);
    float slump = (fbm2(xz * 1.45 + vec2(3.2, -1.7)) - 0.5) * 0.14;
    float rEff = r / (1.0 + lobe + slump * 0.35);

    // Natural angle of repose (~35 deg): slightly taller/steeper when fine espresso,
    // slightly slumped & broader when coarse French press
    float baseRad = mix(1.32, 1.42, g);
    float peakH = mix(0.95, 0.84, g);

    // Smooth-apex conical profile transitioning to gentle talus apron
    float apexRound = mix(0.11, 0.16, g);
    float cone = peakH - (peakH / baseRad) * sqrt(rEff * rEff + apexRound * apexRound)
               + (peakH / baseRad) * apexRound * 0.45;

    // Gentle concave foot flare where fines settle against the bench
    float apron = 0.085 * exp(-pow((rEff - baseRad * 0.92) / 0.28, 2.0));
    float radialMask = smoothstep(baseRad * 1.16, baseRad * 0.72, rEff);

    // Fine avalanche rills running down the slope
    float rills = (vnoise2(vec2(ang * 3.2, r * 2.4)) - 0.5) * 0.042
                * smoothstep(0.12, 0.45, rEff) * radialMask;

    return max(0.0, cone + apron * radialMask + rills);
}

// --- Hero SDF: Conical Coffee Grounds Heap + Scattered Stray Grounds ---

float mapHero(vec3 p) {
    // Fast conservative bounding sphere reject
    float bDist = length(p - vec3(0.0, 0.32, 0.0)) - 2.48;
    if (bDist > 0.25) return bDist;

    float g = clamp(uOpen, 0.0, 1.0);
    float r = length(p.xz);

    // 1. Main Conical Heap SDF
    float hBase = heapBaseHeight(p.xz, g);
    float dCone = (p.y - hBase) * 0.70;

    // Only evaluate 3D granular Voronoi near the heap surface
    if (abs(dCone) < 0.24 && r < 1.65) {
        // Primary angular boulders / espresso micro-clumps
        float freq1 = mix(24.0, 10.2, g);
        vec4 v1 = facetedVoronoi3D(p * freq1 + vec3(2.3, 0.7, -1.9));
        // Secondary medium broken shards
        float freq2 = mix(46.0, 22.0, g);
        vec4 v2 = facetedVoronoi3D(p * freq2 + vec3(-5.1, 3.4, 4.2));

        // Sharp angular ridges: high at grain centers, recessed at crevices
        float grain1 = clamp(1.0 - v1.x * 1.38, -0.35, 1.0);
        float grain2 = clamp(1.0 - v2.x * 1.32, -0.30, 1.0);
        float crevice = smoothstep(0.0, 0.22, v1.y);

        // Espresso (g=0) has soft micro-clumping; French press (g=1) has chunky angular boulders
        float amp1 = mix(0.017, 0.056, g);
        float amp2 = mix(0.008, 0.020, g);
        float skirtFade = smoothstep(0.0, 0.055, hBase);

        float disp = (grain1 * amp1 + grain2 * amp2) * (0.45 + 0.55 * crevice) * skirtFade;
        // Subtract displacement so boulders protrude outward cleanly
        dCone -= disp * 0.68;
    }

    // 2. Scattered Stray Coffee Grounds Around the Base
    float dStray = 1e5;
    if (p.y < 0.14 && r > 1.12 && r < 2.35) {
        // Coarse stray fragments
        float sFreq1 = mix(17.0, 9.2, g);
        vec4 s1 = strayVoronoi2D(p.xz * sFreq1 + vec2(7.3, -4.1));
        float density1 = smoothstep(2.22, 1.25, r) * (0.55 + 0.45 * vnoise2(p.xz * 2.2 + 1.5));
        float prob1 = mix(0.24, 0.34, g) * density1;

        if (s1.y < prob1) {
            float grainRad = mix(0.16, 0.30, hash11(s1.y * 193.7));
            float grainH = (grainRad / sFreq1) * mix(0.75, 1.15, hash11(s1.y * 71.3));
            float dRad = (s1.x - grainRad) / sFreq1;
            float dTop = p.y - grainH * clamp(1.0 - (s1.x / grainRad) * 0.55, 0.25, 1.0);
            float dGrain = max(dRad, dTop);
            dStray = min(dStray, dGrain * 0.85);
        }

        // Fine stray crumbs & dust specks closer to the apron
        float sFreq2 = mix(34.0, 21.0, g);
        vec4 s2 = strayVoronoi2D(p.xz * sFreq2 + vec2(-11.4, 8.9));
        float density2 = smoothstep(2.05, 1.18, r);
        float prob2 = mix(0.42, 0.28, g) * density2;

        if (s2.y < prob2) {
            float grainRad = mix(0.14, 0.26, hash11(s2.y * 311.1));
            float grainH = (grainRad / sFreq2) * 0.65;
            float dRad = (s2.x - grainRad) / sFreq2;
            float dTop = p.y - grainH;
            dStray = min(dStray, max(dRad, dTop) * 0.85);
        }
    }

    return min(dCone, dStray);
}

// Combined scene distance (hero + ceramic studio bench at y = 0)
float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// --- Zero-Bug Rule #1: Unit-Weight Tetrahedral Normals ---

vec3 calcNormalHero(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

// --- Zero-Bug Rule #3: Clean Hero-Only Soft Shadow ---

float calcSoftShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 5.0) break;
    }
    return clamp(res, 0.0, 1.0);
}

// --- Multi-Tap Ambient Occlusion (Hero-Only) ---

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.016 + 0.068 * float(i) * float(i) / 16.0;
        float d = mapHero(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.0, 1.0);
}

// --- Studio Sky Environment with Softboxes & Negative-Fill Flags ---

vec3 sampleStudioSky(vec3 rd, int lightMode) {
    vec3 dir = normalize(rd);
    float up = clamp(dir.y, 0.0, 1.0);

    // Base seamless studio cyclorama gradient
    vec3 skyBot, skyTop, keyBoxCol, fillBoxCol, rimBoxCol;
    if (lightMode == 1) {
        // Pure neutral grayscale studio
        skyBot = vec3(0.18);
        skyTop = vec3(0.32);
        keyBoxCol = vec3(1.85);
        fillBoxCol = vec3(0.95);
        rimBoxCol = vec3(1.10);
    } else if (lightMode == 2) {
        // Grazing raking studio
        skyBot = vec3(0.11, 0.11, 0.12);
        skyTop = vec3(0.22, 0.22, 0.24);
        keyBoxCol = vec3(2.35, 2.22, 2.02);
        fillBoxCol = vec3(0.48, 0.52, 0.58);
        rimBoxCol = vec3(0.85, 0.80, 0.72);
    } else if (lightMode == 3) {
        // Backlit silhouette studio
        skyBot = vec3(0.14, 0.14, 0.15);
        skyTop = vec3(0.28, 0.28, 0.30);
        keyBoxCol = vec3(0.70, 0.72, 0.76);
        fillBoxCol = vec3(0.82, 0.80, 0.78);
        rimBoxCol = vec3(2.60, 2.48, 2.28);
    } else {
        // Mode 0: Hero warm-neutral studio
        skyBot = vec3(0.17, 0.17, 0.18);
        skyTop = vec3(0.32, 0.33, 0.36);
        keyBoxCol = vec3(2.05, 1.98, 1.88);
        fillBoxCol = vec3(0.82, 0.88, 0.96);
        rimBoxCol = vec3(1.25, 1.18, 1.08);
    }

    vec3 col = mix(skyBot, skyTop, smoothstep(-0.08, 0.65, dir.y));

    // Overhead diffused scrim
    float overhead = smoothstep(0.68, 0.94, dir.y) * smoothstep(0.65, 0.15, abs(dir.x));
    col += mix(vec3(0.42), vec3(0.42, 0.43, 0.45), float(lightMode != 1)) * overhead;

    // Rectangular key softbox (left-front-high or low grazing in mode 2)
    vec3 keyDir = (lightMode == 2)
        ? normalize(vec3(-0.92, 0.26, 0.28))
        : normalize(vec3(-0.62, 0.66, 0.42));
    float keySpot = smoothstep(0.76, 0.93, dot(dir, keyDir));
    col += keyBoxCol * keySpot;

    // Rectangular cool/neutral fill softbox (right-front)
    vec3 fillDir = normalize(vec3(0.78, 0.44, 0.44));
    float fillSpot = smoothstep(0.72, 0.91, dot(dir, fillDir));
    col += fillBoxCol * fillSpot;

    // Back rim strip softbox
    vec3 rimDir = (lightMode == 3)
        ? normalize(vec3(-0.18, 0.46, -0.87))
        : normalize(vec3(0.38, 0.52, -0.76));
    float rimSpot = smoothstep(0.78, 0.95, dot(dir, rimDir));
    col += rimBoxCol * rimSpot;

    // Negative-fill studio flags (black velvet bounce cutters on flanks for crisp micro-contrast)
    float negFlagL = smoothstep(0.72, 0.90, dot(dir, normalize(vec3(-0.88, 0.14, -0.45))));
    float negFlagR = smoothstep(0.74, 0.92, dot(dir, normalize(vec3(0.92, 0.10, -0.35))));
    float negMask = clamp(negFlagL * 0.68 + negFlagR * 0.62, 0.0, 0.78);
    col *= (1.0 - negMask);

    // Subtle ground horizon bounce below y = 0
    col = mix(col * 0.55, col, smoothstep(-0.22, 0.04, dir.y));
    return col;
}

// --- PBR GGX Microfacet Helpers ---

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_SchlickGGX(float NoV, float k) {
    return NoV / (NoV * (1.0 - k) + k + 1e-6);
}

float G_Smith(float NoV, float NoL, float roughness) {
    float r = roughness + 1.0;
    float k = (r * r) / 8.0;
    return G_SchlickGGX(NoV, k) * G_SchlickGGX(NoL, k);
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectPBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float roughness, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.008);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * lightCol * NoL;
}

// --- Coffee Grounds Material Evaluation ---

struct CoffeeMat {
    vec3 albedo;
    float roughness;
    vec3 F0;
    vec3 microN;
    float oilGlintMask;
    float chaffMask;
    float creviceAO;
};

CoffeeMat evalCoffeeMaterial(vec3 p, vec3 N, float g, int lightMode) {
    CoffeeMat m;

    // Multi-scale cellular grain properties
    float freq1 = mix(24.0, 10.2, g);
    float freq2 = mix(46.0, 22.0, g);
    vec4 v1 = facetedVoronoi3D(p * freq1 + vec3(2.3, 0.7, -1.9));
    vec4 v2 = facetedVoronoi3D(p * freq2 + vec3(-5.1, 3.4, 4.2));

    // Fine powdery fines & cellular bean-pore micro-texture
    float fineDust = fbm3(p * mix(115.0, 68.0, g));
    float porePit = vnoise3(p * mix(190.0, 120.0, g));
    float grainVar = hash11(v1.z * 271.3);
    float subVar = hash11(v2.z * 149.7);

    // Crevice factor: 0 in deep inter-grain valleys, 1 on exposed boulder peaks
    float crevice = smoothstep(0.02, 0.24, v1.y) * smoothstep(0.88, 0.25, v1.x);
    m.creviceAO = mix(0.44, 1.0, crevice);

    // Fine powder clings in valleys and dominates at fine espresso settings (g -> 0)
    float powderWeight = clamp((1.0 - crevice) * 0.65 + (1.0 - g) * 0.42 + (fineDust - 0.5) * 0.25, 0.0, 1.0);

    // Rich dark-roast espresso color palette (linear space, deep roast while staying >= 15 lum)
    vec3 darkRoastOuter = vec3(0.032, 0.015, 0.007);
    vec3 deepEspresso   = vec3(0.050, 0.024, 0.011);
    vec3 fracturedCore  = vec3(0.088, 0.044, 0.019);
    vec3 finePowderCol  = vec3(0.058, 0.030, 0.014);

    // Outer roasted skin vs lighter broken interior facet
    vec3 boulderCol = mix(darkRoastOuter, deepEspresso, grainVar);
    float brokenFace = v1.w * smoothstep(0.25, 0.75, subVar);
    boulderCol = mix(boulderCol, fracturedCore, brokenFace * 0.58);
    // Subtle cellular pore darkening on fractured faces
    boulderCol *= mix(0.84, 1.12, porePit);

    // Blend powdery fines into valleys
    vec3 col = mix(boulderCol, finePowderCol * mix(0.88, 1.12, fineDust), powderWeight * 0.62);

    // Pale papery silver-skin chaff flecks (~5% of micro-cells, thin crisp flakes)
    vec4 vChaff = facetedVoronoi3D(p * mix(38.0, 20.0, g) + vec3(19.2, -11.7, 6.4));
    float chaffSeed = hash11(vChaff.z * 523.9);
    float chaffMask = smoothstep(0.938, 0.962, chaffSeed)
                    * smoothstep(0.58, 0.28, vChaff.x)
                    * smoothstep(0.04, 0.14, vChaff.y);
    // Also allow occasional chaff flecks on stray grounds
    vec3 chaffCol = mix(vec3(0.56, 0.44, 0.28), vec3(0.70, 0.58, 0.40), hash11(vChaff.z * 97.1));
    col = mix(col, chaffCol, chaffMask * 0.88);
    m.chaffMask = chaffMask;

    // Roughness: powdery fines are velvety matte, outer roasted faces have subtle oil sheen
    float rough = mix(0.56, 0.74, brokenFace);
    rough = mix(rough, 0.88, powderWeight * 0.72);
    rough = mix(rough, 0.72, chaffMask);
    m.roughness = rough;

    // F0 dielectric reflectance (slightly elevated on dark-roast oily bean skin)
    float oilyBean = smoothstep(0.45, 0.85, grainVar) * (1.0 - powderWeight * 0.75) * (1.0 - chaffMask);
    m.F0 = vec3(mix(0.032, 0.056, oilyBean));
    m.oilGlintMask = oilyBean * crevice;

    // High-frequency micro-normal perturbation (powdery grit + cellular bean pores)
    float eps = 0.004;
    vec3 q = p * mix(105.0, 62.0, g);
    float f0 = fbm3(q);
    vec3 grad = vec3(
        fbm3(q + vec3(eps, 0.0, 0.0)) - f0,
        fbm3(q + vec3(0.0, eps, 0.0)) - f0,
        fbm3(q + vec3(0.0, 0.0, eps)) - f0
    ) / eps;
    float bumpStrength = mix(0.24, 0.16, g) * (1.0 - chaffMask * 0.6);
    m.microN = normalize(N - grad * bumpStrength);

    // Pure neutral grayscale lighting mode keeps strict achromaticity
    if (lightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    m.albedo = col;
    return m;
}

// Stochastic roasted coffee-oil micro-glint specular pinpricks
vec3 evalOilGlints(vec3 p, vec3 N, vec3 V, vec3 L, vec3 lightCol, float mask, float g) {
    if (mask <= 0.01) return vec3(0.0);
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    vec3 H = normalize(V + L);
    // Sparse high-frequency micro-facets on oily roasted fragments
    float cellScale = mix(135.0, 82.0, g);
    vec3 cell = floor(p * cellScale);
    vec3 rnd = hash33(cell + 113.7);
    // Only ~22% of micro-cells carry an oily specular facet
    float activeFacet = smoothstep(0.76, 0.86, rnd.x);
    vec3 jitter = normalize(rnd - 0.5);
    vec3 facetN = normalize(N + jitter * 0.52);

    float NoH = max(dot(facetN, H), 0.0);
    float glint = pow(NoH, 140.0) * activeFacet * mask;
    return lightCol * glint * 1.05 * NoL;
}

// --- ACES Filmic Tone Mapping ---

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// --- Camera Setup ---

void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    // Subtle slow studio turntable drift with uTime (0 at t=0 for deterministic stills)
    float orbit = sin(uTime * 0.18) * 0.16;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the textured mid-lower slope, chaff flecks & stray edge
        float ca = cos(orbit * 0.5), sa = sin(orbit * 0.5);
        vec3 basePos = vec3(1.12, 0.68, 1.38);
        ro = vec3(basePos.x * ca - basePos.z * sa, basePos.y, basePos.x * sa + basePos.z * ca);
        ta = vec3(0.42, 0.24, 0.52);
        fov = 0.42; // tight macro lens
    } else {
        // Hero 3/4 product-photography framing of full conical heap + shadow + stray grounds
        float ca = cos(orbit), sa = sin(orbit);
        vec3 basePos = vec3(2.55, 2.25, 4.15);
        ro = vec3(basePos.x * ca - basePos.z * sa, basePos.y, basePos.x * sa + basePos.z * ca);
        ta = vec3(0.0, 0.26, 0.0);
        fov = 0.68;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);
    float g = clamp(uOpen, 0.0, 1.0);

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    vec3 rd = normalize(fw + (uv.x * rt + uv.y * up) * fov);

    // Raymarch combined scene (hero coffee grounds + ceramic studio bench)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        float prec = 0.00045 * (1.0 + t * 0.35);
        if (d < prec) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = vec3(0.0);

    // Studio Light Rig Setup
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;
    float shadowSoftness;

    if (uLightMode == 1) {
        // Pure neutral grayscale lighting
        keyDir = normalize(vec3(-0.62, 0.68, 0.39));
        fillDir = normalize(vec3(0.74, 0.46, 0.49));
        rimDir = normalize(vec3(0.32, 0.55, -0.77));
        keyCol = vec3(2.35);
        fillCol = vec3(0.88);
        rimCol = vec3(1.05);
        shadowSoftness = 10.0;
    } else if (uLightMode == 2) {
        // Grazing raking light
        keyDir = normalize(vec3(-0.92, 0.25, 0.30));
        fillDir = normalize(vec3(0.70, 0.52, 0.49));
        rimDir = normalize(vec3(0.45, 0.38, -0.81));
        keyCol = vec3(3.15, 2.95, 2.68);
        fillCol = vec3(0.56, 0.62, 0.70);
        rimCol = vec3(0.95, 0.88, 0.78);
        shadowSoftness = 14.0;
    } else if (uLightMode == 3) {
        // Backlit silhouette & rim light
        keyDir = normalize(vec3(-0.22, 0.44, -0.87));
        fillDir = normalize(vec3(0.45, 0.58, 0.68));
        rimDir = normalize(vec3(0.62, 0.36, -0.70));
        keyCol = vec3(3.20, 3.02, 2.75);
        fillCol = vec3(0.95, 0.96, 1.00);
        rimCol = vec3(1.55, 1.44, 1.30);
        shadowSoftness = 11.0;
    } else {
        // Hero warm-neutral studio lighting
        keyDir = normalize(vec3(-0.60, 0.68, 0.42));
        fillDir = normalize(vec3(0.76, 0.45, 0.47));
        rimDir = normalize(vec3(0.36, 0.54, -0.76));
        keyCol = vec3(2.55, 2.44, 2.30);
        fillCol = vec3(0.76, 0.83, 0.92);
        rimCol = vec3(1.18, 1.10, 0.98);
        shadowSoftness = 10.5;
    }

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        // Zero-Bug Rule #2: exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            vec3 N = vec3(0.0, 1.0, 0.0);
            float r = length(p.xz);

            // Clean ceramic studio bench: subtle satin porcelain micro-grain
            float microSpeck = vnoise2(p.xz * 48.0) * 0.012 + vnoise2(p.xz * 12.0) * 0.008;
            vec3 ceramicBase = (uLightMode == 1)
                ? vec3(0.57 - microSpeck)
                : vec3(0.59, 0.575, 0.548) - vec3(microSpeck);

            // Delicate faint espresso dust halo hugging the heap perimeter
            float dustRing = exp(-pow((r - 1.36) / 0.24, 2.0))
                           * (0.45 + 0.55 * fbm2(p.xz * 5.2 + 2.1));
            float dustAmt = dustRing * mix(0.22, 0.11, g);
            vec3 dustCol = (uLightMode == 1) ? vec3(0.18) : vec3(0.16, 0.10, 0.055);
            vec3 albedo = mix(ceramicBase, dustCol, dustAmt);

            float roughness = mix(0.32, 0.68, dustAmt);
            vec3 F0 = vec3(0.042);

            // Hero-only soft shadow & ambient occlusion
            float shKey = calcSoftShadow(p + N * 0.014, keyDir, shadowSoftness);
            float shRim = calcSoftShadow(p + N * 0.014, rimDir, 7.0);
            float ao = calcAO(p, N);
            // Contact darkening right under the heap skirt
            float contactAO = mix(0.38, 1.0, ao);

            vec3 direct = evalDirectPBR(N, V, keyDir, keyCol, albedo, roughness, F0) * shKey
                        + evalDirectPBR(N, V, fillDir, fillCol, albedo, roughness, F0) * (0.45 + 0.55 * ao)
                        + evalDirectPBR(N, V, rimDir, rimCol, albedo, roughness, F0) * shRim;

            // Studio environment diffuse + satin glaze specular reflection
            vec3 envDiff = sampleStudioSky(N, uLightMode) * albedo * 0.55 * contactAO;
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioSky(R, uLightMode)
                         * F_Schlick(max(dot(N, V), 0.0), F0)
                         * (1.0 - roughness * 0.65)
                         * mix(0.35, 1.0, shKey * 0.5 + ao * 0.5);

            // Subtle warm bounce from the coffee heap onto nearby ceramic
            float bounceProx = smoothstep(2.1, 1.2, r) * (1.0 - dustAmt);
            vec3 coffeeBounce = (uLightMode == 1)
                ? vec3(0.012)
                : vec3(0.022, 0.011, 0.005);

            col = direct + envDiff + envSpec + coffeeBounce * bounceProx;

            // Seamless horizon fade into studio backdrop
            float fog = smoothstep(4.2, 12.5, t);
            vec3 bgCol = sampleStudioSky(rd, uLightMode) * 1.15;
            col = mix(col, bgCol, fog);
        } else {
            // Hero Coffee Grounds Shading
            float normEps = (uCamMode == 1) ? 0.0012 : 0.0018;
            vec3 N = calcNormalHero(p, normEps);

            CoffeeMat mat = evalCoffeeMaterial(p, N, g, uLightMode);
            vec3 shadeN = mat.microN;

            // Zero-Bug Rule #3: clean hero-only soft shadow with exact bias
            float shKey = calcSoftShadow(p + N * 0.014, keyDir, shadowSoftness);
            float shRim = calcSoftShadow(p + N * 0.014, rimDir, 7.5);
            float ao = calcAO(p, N);
            float totalAO = mix(0.32, 1.0, ao * mat.creviceAO);

            // Direct PBR lights
            vec3 direct = evalDirectPBR(shadeN, V, keyDir, keyCol, mat.albedo, mat.roughness, mat.F0) * shKey
                        + evalDirectPBR(shadeN, V, fillDir, fillCol, mat.albedo, mat.roughness, mat.F0) * mix(0.45, 1.0, ao)
                        + evalDirectPBR(shadeN, V, rimDir, rimCol, mat.albedo, mat.roughness, mat.F0) * shRim;

            // Subtle roasted coffee-oil micro-glints
            vec3 glints = evalOilGlints(p, shadeN, V, keyDir, keyCol, mat.oilGlintMask, g) * shKey
                        + evalOilGlints(p, shadeN, V, rimDir, rimCol, mat.oilGlintMask, g) * shRim * 0.85;

            // Studio environment IBL (diffuse + soft specular sheen)
            vec3 envIrr = sampleStudioSky(shadeN, uLightMode);
            vec3 envDiff = envIrr * mat.albedo * 0.72 * totalAO;

            vec3 R = reflect(-V, shadeN);
            vec3 envSpec = sampleStudioSky(R, uLightMode)
                         * F_Schlick(max(dot(shadeN, V), 0.0), mat.F0)
                         * (1.0 - mat.roughness * 0.72)
                         * totalAO;

            // Multi-bounce warm inter-grain scattering (keeps dark espresso crevices rich & >15 lum)
            vec3 multiBounceCol = (uLightMode == 1)
                ? vec3(0.028)
                : vec3(0.040, 0.020, 0.009);
            vec3 multiBounce = multiBounceCol * (0.45 + 0.55 * totalAO)
                             * (0.55 + 0.45 * max(dot(N, keyDir), 0.0));

            // Soft ceramic bench up-bounce on downward-facing coffee facets
            float benchUp = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.45, 0.0, p.y);
            vec3 benchBounce = ((uLightMode == 1) ? vec3(0.24) : vec3(0.25, 0.24, 0.22))
                             * mat.albedo * benchUp * 0.85;

            // Backlit grazing rim translucency on thin chaff flecks & fine powder edges
            float fresnelRim = pow(1.0 - max(dot(shadeN, V), 0.0), 3.2);
            vec3 chaffRim = ((uLightMode == 1) ? vec3(0.45) : vec3(0.55, 0.38, 0.22))
                          * fresnelRim * (0.18 + 0.82 * mat.chaffMask)
                          * (uLightMode == 3 ? 1.15 : 0.35) * totalAO;

            col = direct + glints + envDiff + envSpec + multiBounce + benchBounce + chaffRim;
        }
    } else {
        // Studio cyclorama background
        col = sampleStudioSky(rd, uLightMode) * 1.15;
    }

    // Exposure + ACES filmic tone mapping (keeps hero lum in 15-235, 0% black/clipped)
    float exposure = (uLightMode == 2) ? 0.92 : (uLightMode == 3 ? 0.88 : 0.94);
    col = acesToneMap(col * exposure);

    // Subtle studio lens vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.78, 1.0);

    // Encode to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
