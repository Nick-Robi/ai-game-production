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
// Hash & Procedural Noise Utilities
// -----------------------------------------------------------------------------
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

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2D(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2D(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float noise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash33(i + vec3(0.0, 0.0, 0.0)).x;
    float n100 = hash33(i + vec3(1.0, 0.0, 0.0)).x;
    float n010 = hash33(i + vec3(0.0, 1.0, 0.0)).x;
    float n110 = hash33(i + vec3(1.0, 1.0, 0.0)).x;
    float n001 = hash33(i + vec3(0.0, 0.0, 1.0)).x;
    float n101 = hash33(i + vec3(1.0, 0.0, 1.0)).x;
    float n011 = hash33(i + vec3(0.0, 1.0, 1.0)).x;
    float n111 = hash33(i + vec3(1.0, 1.0, 1.0)).x;
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

// Exact 2D Voronoi returning vec3(f1, edgeDist, cellId)
vec3 voronoi2D(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);

    vec2 mg = vec2(0.0);
    vec2 mr = vec2(0.0);
    float md = 8.0;
    float cellId = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            o = 0.14 + 0.72 * o;
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                cellId = o.x * 0.63 + o.y * 0.37;
            }
        }
    }

    float edgeDist = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            o = 0.14 + 0.72 * o;
            vec2 r = g + o - f;
            vec2 diff = r - mr;
            if (dot(diff, diff) > 0.00001) {
                edgeDist = min(edgeDist, dot(0.5 * (mr + r), normalize(diff)));
            }
        }
    }

    return vec3(sqrt(md), edgeDist, cellId);
}

// 3D Voronoi for seam-free cylindrical glass-wall bubble strata
// Returns vec4(f1, edgeDist, cellId, packedNormalHint)
vec3 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    vec3 mr = vec3(0.0);
    float d1 = 8.0;
    float d2 = 8.0;
    float cellId = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = 0.15 + 0.70 * hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < d1) {
                    d2 = d1;
                    d1 = d;
                    mr = r;
                    cellId = fract(o.x * 1.7 + o.y * 2.3 + o.z * 3.1);
                } else if (d < d2) {
                    d2 = d;
                }
            }
        }
    }

    float f1 = sqrt(d1);
    float f2 = sqrt(d2);
    float edgeDist = (f2 - f1) * 0.85;
    return vec3(f1, edgeDist, cellId);
}

// -----------------------------------------------------------------------------
// Double-Walled Café Glass & Microfoam Dome Geometry
// -----------------------------------------------------------------------------
const float CUP_HEIGHT = 1.18;
const float INNER_BASE_Y = 0.145;
const float RIM_LIP_Y = 1.167;
const float RIM_LIP_R = 0.764;
const float RIM_TUBE_R = 0.013;

float cupOuterR(float y) {
    float h = clamp(y / CUP_HEIGHT, 0.0, 1.0);
    float s = smoothstep(0.0, 1.0, h);
    return 0.485 + 0.292 * (0.42 * h + 0.58 * s) + 0.026 * sin(h * 3.14159265);
}

float cupInnerR(float y) {
    float h = clamp((y - INNER_BASE_Y) / (CUP_HEIGHT - INNER_BASE_Y), 0.0, 1.0);
    float wallGap = mix(0.074, 0.026, smoothstep(0.10, 0.96, h));
    return max(0.05, cupOuterR(y) - wallGap);
}

// Drainage/coarsening factor on the dome top:
// uOpen = 0 -> fresh silky center, subtle small bubbles only right at rim
// uOpen = 1 -> aged drained polygonal dry bubbles across the dome
float foamDrainageFactor(vec2 xz) {
    float open = clamp(uOpen, 0.0, 1.0);
    float rNorm = clamp(length(xz) / 0.750, 0.0, 1.0);
    float radialBias = pow(rNorm, 2.15) * (0.46 + 0.44 * open);
    float baseDrain = open * 0.88 - 0.14 * (1.0 - open);
    float swirlNoise = (fbm2D(xz * 2.8 + vec2(1.4, -0.9)) - 0.5) * 0.14;
    return clamp(baseDrain + radialBias + swirlNoise, 0.0, 1.0);
}

// Evaluates multi-scale polygonal foam bubble field on the dome surface
// Returns: x = height displacement, y = Plateau border mask (0=seam, 1=dome), z = bubble dryness
vec3 evalDomeBubbles(vec2 xz) {
    float open = clamp(uOpen, 0.0, 1.0);
    float drain = foamDrainageFactor(xz);
    float rNorm = clamp(length(xz) / 0.750, 0.0, 1.0);

    // Subtle radial stretch near the glass meniscus
    vec2 p = xz;

    // Coarse drained polygonal dry bubbles (dominate at high uOpen & rim)
    vec3 vCoarse = voronoi2D(p * mix(9.2, 6.2, open) + vec2(2.3, -1.7));
    // Medium cappuccino rim bubbles
    vec3 vMed = voronoi2D(p * mix(18.5, 13.5, open) + vec2(-4.1, 3.2));
    // Fine microfoam cells
    vec3 vFine = voronoi2D(p * 34.0 + vec2(5.7, 1.9));

    // Sharper Plateau borders as foam dries
    float borderWCoarse = mix(0.11, 0.042, drain);
    float borderWMed    = mix(0.12, 0.055, drain);

    float bCoarse = smoothstep(0.0, borderWCoarse, vCoarse.y);
    float bMed    = smoothstep(0.0, borderWMed, vMed.y);
    float bFine   = smoothstep(0.0, 0.09, vFine.y);

    // Spherical-cap bubble profile per cell
    float domeCoarse = bCoarse * (0.35 + 0.65 * sqrt(max(0.0, 1.0 - min(0.95, vCoarse.x * vCoarse.x * 1.45))));
    float domeMed    = bMed    * (0.38 + 0.62 * sqrt(max(0.0, 1.0 - min(0.95, vMed.x * vMed.x * 1.40))));
    float domeFine   = bFine   * (0.45 + 0.55 * (1.0 - min(1.0, vFine.x * 0.9)));

    // Occasional collapsed/popped shallow dimple in aged dry foam
    float popped = smoothstep(0.84, 0.90, vCoarse.z) * smoothstep(0.55, 0.95, drain);
    domeCoarse = mix(domeCoarse, -0.35 * bCoarse, popped * 0.75);

    // Layer weights driven by drainage state
    float wCoarse = smoothstep(0.28, 0.85, drain);
    float wMed    = smoothstep(0.05, 0.58, drain) * (1.0 - 0.50 * wCoarse);
    float wFine   = (1.0 - 0.55 * wCoarse) * (0.42 + 0.58 * smoothstep(0.0, 0.45, drain));

    float hCoarse = (domeCoarse - 0.45) * 0.028 * wCoarse;
    float hMed    = (domeMed    - 0.45) * 0.016 * wMed;
    float hFine   = (domeFine   - 0.45) * 0.0055 * wFine;

    // Taper displacement cleanly right at the glass contact lip
    float rimFade = smoothstep(1.0, 0.90, rNorm);
    float disp = (hCoarse + hMed + hFine) * rimFade;

    float borderMask = mix(1.0, bFine, 0.42 * wFine);
    borderMask = mix(borderMask, bMed, 0.82 * wMed);
    borderMask = mix(borderMask, bCoarse, 0.95 * wCoarse);

    return vec3(disp, clamp(borderMask, 0.0, 1.0), drain);
}

float foamDomeHeight(vec2 xz) {
    float open = clamp(uOpen, 0.0, 1.0);
    float rNorm = clamp(length(xz) / 0.750, 0.0, 1.0);
    float q = max(0.0, 1.0 - rNorm * rNorm);
    // Plump tension-held dome that settles slightly as foam drains
    float peak = mix(0.205, 0.148, open);
    float baseRimY = 1.152;
    float dome = q * (0.62 + 0.38 * q) * peak;

    // Gentle barista pour asymmetry
    float pourWave = (sin(xz.x * 3.1 + 0.6) * cos(xz.y * 2.7 - 0.4) * 0.009
                   + (fbm2D(xz * 2.2 + vec2(0.5)) - 0.5) * 0.012) * q;

    // Subtle concave meniscus tucked against the inner glass rim
    float meniscus = -0.010 * smoothstep(0.84, 1.0, rNorm);

    vec3 bubbles = evalDomeBubbles(xz);
    return baseRimY + dome + pourWave + meniscus + bubbles.x;
}

float sdGlassOuter(vec3 p) {
    float r = length(p.xz);
    float rWall = cupOuterR(p.y);
    vec2 q = vec2(r - rWall, abs(p.y - 0.5835) - 0.5835);
    float bevel = mix(0.046, 0.013, smoothstep(0.25, 0.92, p.y));
    vec2 qb = q + bevel;
    float d = length(max(qb, 0.0)) + min(max(qb.x, qb.y), 0.0) - bevel;
    return d * 0.85;
}

float sdGlassCup(vec3 p) {
    float dOuter = sdGlassOuter(p);
    float r = length(p.xz);
    float rIn = cupInnerR(p.y);
    // Hollow upper mouth above y = 1.08 so the glass forms a real rim cradling the foam
    float dMouth = max(r - rIn, 1.08 - p.y);
    float dVessel = max(dOuter, -dMouth);
    // Smooth rounded borosilicate rim lip
    float dRim = length(vec2(r - RIM_LIP_R, p.y - RIM_LIP_Y)) - RIM_TUBE_R;
    return min(dVessel, dRim);
}

float sdFoamDome(vec3 p) {
    float r = length(p.xz);
    float hDome = foamDomeHeight(p.xz);
    float dy = p.y - hDome;
    float dr = r - 0.750;
    float dBase = 1.04 - p.y;
    float d = max(max(dy, dr), dBase);
    return d * 0.58;
}

float sdInnerChamber(vec3 p) {
    float r = length(p.xz);
    float rIn = cupInnerR(p.y);
    float hMid = 0.5 * (INNER_BASE_Y + 1.155);
    float hHalf = 0.5 * (1.155 - INNER_BASE_Y);
    vec2 q = vec2(r - rIn, abs(p.y - hMid) - hHalf);
    float bevel = mix(0.085, 0.012, smoothstep(INNER_BASE_Y, 0.55, p.y));
    vec2 qb = q + bevel;
    float d = length(max(qb, 0.0)) + min(max(qb.x, qb.y), 0.0) - bevel;
    return d * 0.85;
}

float mapHero(vec3 p) {
    return min(sdGlassCup(p), sdFoamDome(p));
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Zero-bug rule (1): Unit-weight tetrahedral normals
vec3 calcHeroNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

vec3 calcInnerNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    float eps = 0.0025;
    return normalize(
        k.xyy * sdInnerChamber(p + k.xyy * eps) +
        k.yyx * sdInnerChamber(p + k.yyx * eps) +
        k.yxy * sdInnerChamber(p + k.yxy * eps) +
        k.xxx * sdInnerChamber(p + k.xxx * eps)
    );
}

// Zero-bug rule (3): Clean hero-only soft shadow (no ph!), bias p+N*0.014, tMin=0.025, step max(h,0.015)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.001) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.18, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Lighting & Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    vec3 ambCol;
};

LightRig getLightRig() {
    LightRig rig;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting
        rig.keyDir  = normalize(vec3(-0.68, 0.72, 0.52));
        rig.keyCol  = vec3(1.38);
        rig.fillDir = normalize(vec3(0.82, 0.44, 0.34));
        rig.fillCol = vec3(0.36);
        rig.rimDir  = normalize(vec3(0.42, 0.58, -0.80));
        rig.rimCol  = vec3(0.68);
        rig.ambCol  = vec3(0.16);
    } else if (uLightMode == 2) {
        // Low-angle grazing raking light to reveal bubble relief & Plateau borders
        rig.keyDir  = normalize(vec3(-0.92, 0.24, 0.28));
        rig.keyCol  = vec3(1.95, 1.82, 1.64);
        rig.fillDir = normalize(vec3(0.75, 0.35, 0.50));
        rig.fillCol = vec3(0.20, 0.22, 0.26);
        rig.rimDir  = normalize(vec3(0.55, 0.40, -0.74));
        rig.rimCol  = vec3(0.78, 0.72, 0.64);
        rig.ambCol  = vec3(0.13, 0.13, 0.15);
    } else if (uLightMode == 3) {
        // Strong backlit studio setup highlighting glass double-wall & translucent crema/foam
        rig.keyDir  = normalize(vec3(0.08, 0.42, -0.90));
        rig.keyCol  = vec3(2.05, 1.88, 1.66);
        rig.fillDir = normalize(vec3(-0.68, 0.58, 0.44));
        rig.fillCol = vec3(0.38, 0.40, 0.44);
        rig.rimDir  = normalize(vec3(0.70, 0.55, -0.45));
        rig.rimCol  = vec3(0.95, 0.88, 0.76);
        rig.ambCol  = vec3(0.16, 0.15, 0.16);
    } else {
        // Hero café studio lighting (sculpted key + deep studio contrast)
        rig.keyDir  = normalize(vec3(-0.68, 0.72, 0.52));
        rig.keyCol  = vec3(1.45, 1.38, 1.28);
        rig.fillDir = normalize(vec3(0.84, 0.42, 0.36));
        rig.fillCol = vec3(0.34, 0.37, 0.42);
        rig.rimDir  = normalize(vec3(0.42, 0.58, -0.82));
        rig.rimCol  = vec3(0.82, 0.75, 0.66);
        rig.ambCol  = vec3(0.16, 0.155, 0.16);
    }
    return rig;
}

// Studio cyclorama + overhead/side softboxes + crisp dark negative-fill flags
vec3 sampleStudioEnv(vec3 rd) {
    float y = rd.y;
    vec3 baseBg;
    if (uLightMode == 1) {
        baseBg = mix(vec3(0.032), vec3(0.105), smoothstep(-0.2, 0.75, y));
    } else if (uLightMode == 2) {
        baseBg = mix(vec3(0.022, 0.022, 0.025), vec3(0.075, 0.075, 0.082), smoothstep(-0.2, 0.75, y));
    } else if (uLightMode == 3) {
        baseBg = mix(vec3(0.035, 0.032, 0.030), vec3(0.115, 0.108, 0.102), smoothstep(-0.2, 0.75, y));
    } else {
        baseBg = mix(vec3(0.030, 0.028, 0.028), vec3(0.102, 0.098, 0.096), smoothstep(-0.2, 0.75, y));
    }

    // Softbox 1: Main vertical strip softbox on left (iconic glass highlight)
    float sb1 = smoothstep(0.70, 0.91, dot(rd, normalize(vec3(-0.78, 0.42, 0.45))))
              * smoothstep(0.05, 0.22, y) * smoothstep(0.92, 0.68, y);
    // Softbox 2: Overhead boom diffuser
    float sbTop = smoothstep(0.78, 0.96, y);
    // Softbox 3: Right fill strip softbox
    float sb2 = smoothstep(0.74, 0.93, dot(rd, normalize(vec3(0.84, 0.32, 0.44))))
              * smoothstep(0.02, 0.18, y) * smoothstep(0.82, 0.58, y);
    // Softbox 4: Backlight panel (dominant in backlit mode)
    float sbBack = smoothstep(0.62, 0.92, dot(rd, normalize(vec3(0.0, 0.35, -0.94))));

    // Negative-fill dark flags (sharp black studio cards giving glass dark edge contrast!)
    float negFlagL = smoothstep(0.80, 0.92, dot(rd, normalize(vec3(-0.96, 0.12, -0.22))));
    float negFlagR = smoothstep(0.80, 0.92, dot(rd, normalize(vec3(0.96, 0.10, -0.24))));
    float negMask = 1.0 - 0.85 * clamp(negFlagL + negFlagR, 0.0, 1.0);

    vec3 col = baseBg * negMask;
    if (uLightMode == 1) {
        col += vec3(1.65) * sb1 + vec3(0.85) * sbTop + vec3(0.75) * sb2 + vec3(0.28) * sbBack;
    } else if (uLightMode == 2) {
        col += vec3(2.20, 2.05, 1.84) * sb1 * 1.15 + vec3(0.35) * sbTop + vec3(0.32, 0.35, 0.40) * sb2;
    } else if (uLightMode == 3) {
        col += vec3(0.60) * sb1 + vec3(0.50) * sbTop + vec3(0.42) * sb2 + vec3(2.45, 2.24, 1.98) * sbBack;
    } else {
        col += vec3(1.75, 1.68, 1.58) * sb1 + vec3(0.88, 0.86, 0.84) * sbTop
             + vec3(0.68, 0.72, 0.80) * sb2 + vec3(0.36, 0.32, 0.28) * sbBack;
    }

    return col;
}

// -----------------------------------------------------------------------------
// Shading: Studio Bench
// -----------------------------------------------------------------------------
vec3 shadeBench(vec3 p, vec3 rd, LightRig rig) {
    vec3 N = vec3(0.0, 1.0, 0.0);
    float r = length(p.xz);

    // Rich dark matte café charcoal-slate studio bench with fine mineral grain
    float grain = fbm2D(p.xz * 4.5) * 0.022 + noise2D(p.xz * 26.0) * 0.008;
    vec3 albedo;
    if (uLightMode == 1) {
        albedo = vec3(0.095 + grain * 0.65);
    } else if (uLightMode == 2) {
        albedo = vec3(0.068, 0.068, 0.072) + grain * 0.55;
    } else {
        albedo = vec3(0.092, 0.088, 0.086) + vec3(grain * 0.75, grain * 0.70, grain * 0.66);
    }

    // Soft studio radial falloff
    float vignette = exp(-0.11 * r * r);
    albedo *= mix(0.45, 1.12, vignette);

    // Hero-only soft shadow (rule 3)
    float shKey = calcSoftShadow(p + N * 0.014, rig.keyDir, 6.0, 10.0);
    float ao = calcAO(p, N);

    // Subtle warm caustic pool transmitted through the clear double-walled glass foot
    vec2 causticCenter = -rig.keyDir.xz / max(0.25, rig.keyDir.y) * 0.26;
    float dCaustic = length(p.xz - causticCenter);
    float causticRing = exp(-pow((dCaustic - 0.32) * 5.2, 2.0)) * 0.14
                      + exp(-dCaustic * dCaustic * 4.5) * 0.10;
    vec3 causticTint = (uLightMode == 1) ? vec3(0.95) : vec3(1.05, 0.92, 0.76);

    float diffKey  = max(dot(N, rig.keyDir), 0.0);
    float diffFill = max(dot(N, rig.fillDir), 0.0);
    float diffRim  = max(dot(N, rig.rimDir), 0.0);

    vec3 col = albedo * (
        rig.keyCol * diffKey * (0.10 + 0.90 * shKey) +
        rig.fillCol * diffFill * ao +
        rig.rimCol * diffRim * 0.30 * ao +
        rig.ambCol * ao
    );

    col += causticTint * rig.keyCol * causticRing * (0.30 + 0.70 * (1.0 - shKey));

    // Gentle bench specular reflection of the studio & cup silhouette
    vec3 R = reflect(rd, N);
    float fres = pow(1.0 - max(dot(N, -rd), 0.0), 4.0);
    col += sampleStudioEnv(R) * fres * 0.14 * ao;

    // Smooth blend into studio backdrop at far distance
    float horizonFade = smoothstep(3.0, 10.5, r);
    col = mix(col, sampleStudioEnv(vec3(rd.x, max(rd.y, 0.02), rd.z)), horizonFade);
    return col;
}

// -----------------------------------------------------------------------------
// Shading: Domed Cappuccino Microfoam Cap
// -----------------------------------------------------------------------------
vec3 shadeFoamDome(vec3 p, vec3 N, vec3 V, LightRig rig) {
    float open = clamp(uOpen, 0.0, 1.0);
    float rNorm = clamp(length(p.xz) / 0.750, 0.0, 1.0);
    vec3 bInfo = evalDomeBubbles(p.xz);
    float borderMask = bInfo.y;
    float drain = bInfo.z;

    // Fine microfoam velvety normal micro-perturbation
    vec2 mCoord = p.xz * 72.0;
    float mx = noise2D(mCoord + vec2(0.15, 0.0)) - noise2D(mCoord - vec2(0.15, 0.0));
    float mz = noise2D(mCoord + vec2(0.0, 0.15)) - noise2D(mCoord - vec2(0.0, 0.15));
    float microAmp = mix(0.085, 0.135, drain);
    N = normalize(N + vec3(mx, 0.0, mz) * microAmp);

    // Organic espresso-crema halo & barista swirl coloration
    float angle = atan(p.z, p.x);
    float swirl = fbm2D(p.xz * 3.2 + vec2(cos(angle * 2.0), sin(angle * 2.0)) * 0.25);
    float cremaRing = smoothstep(0.36, 0.88, rNorm + (swirl - 0.5) * 0.30);
    // Subtle crema wisp curling into the ivory milk center
    float wisp = smoothstep(0.50, 0.76, fbm2D(vec2(angle * 1.6 + rNorm * 3.2, rNorm * 2.4)));
    float cremaMix = clamp(cremaRing * 0.88 + wisp * 0.28 * smoothstep(0.08, 0.62, rNorm), 0.0, 1.0);

    vec3 milkCol  = vec3(0.88, 0.83, 0.75);
    vec3 cremaCol = vec3(0.44, 0.24, 0.10);
    vec3 borderCrema = vec3(0.52, 0.34, 0.18);

    vec3 albedo = mix(milkCol, cremaCol, cremaMix * 0.78);

    // Plateau borders hold slightly richer drained milk/crema liquid & deeper cavity shade
    float borderShade = 1.0 - borderMask;
    albedo = mix(albedo, mix(albedo * 0.56, borderCrema * 0.78, 0.48), borderShade * (0.38 + 0.58 * drain));

    // Subtle micro-speckling of roasted crema dust
    float speck = smoothstep(0.78, 0.90, noise2D(p.xz * 65.0)) * cremaMix;
    albedo = mix(albedo, vec3(0.24, 0.12, 0.05), speck * 0.42);

    float shKey = calcSoftShadow(p + N * 0.014, rig.keyDir, 4.0, 12.0);
    float ao = calcAO(p, N) * mix(0.42, 1.0, borderMask);

    // Sculpted multiple-scattering wrapped diffuse for steamed milk microfoam
    float wrapKey  = clamp((dot(N, rig.keyDir) + 0.26) / 1.26, 0.0, 1.0);
    float wrapFill = clamp((dot(N, rig.fillDir) + 0.32) / 1.32, 0.0, 1.0);
    float wrapRim  = clamp((dot(N, rig.rimDir) + 0.28) / 1.28, 0.0, 1.0);

    // Creamy warm subsurface scattering (especially vivid at dome rim & backlit mode)
    float fres = pow(1.0 - max(dot(N, V), 0.0), 4.0);
    float sssKey = pow(clamp(dot(V, -rig.keyDir + N * 0.48), 0.0, 1.0), 2.8) * (0.26 + 0.74 * fres);
    float sssRim = pow(clamp(dot(V, -rig.rimDir + N * 0.42), 0.0, 1.0), 2.6) * (0.22 + 0.78 * fres);
    vec3 sssTint = (uLightMode == 1) ? vec3(0.92) : vec3(1.00, 0.82, 0.60);

    vec3 diff = albedo * (
        rig.keyCol  * wrapKey  * (0.18 + 0.82 * shKey) +
        rig.fillCol * wrapFill * ao +
        rig.rimCol  * wrapRim  * 0.50 * ao +
        rig.ambCol  * ao * 1.05
    );
    diff += albedo * sssTint * (rig.keyCol * sssKey * 0.34 + rig.rimCol * sssRim * 0.28);

    // Dual-lobe specular:
    // 1) Broad velvety microfoam sheen (strongest on fresh silky dome)
    // 2) Crisp wet-film bubble-dome glints (strongest on drained polygonal bubbles & Plateau fillets)
    vec3 HKey = normalize(rig.keyDir + V);
    vec3 HFill = normalize(rig.fillDir + V);
    vec3 HRim = normalize(rig.rimDir + V);

    float specVelvet = pow(max(dot(N, HKey), 0.0), mix(20.0, 32.0, 1.0 - drain)) * mix(0.20, 0.08, drain);
    float specBubble = pow(max(dot(N, HKey), 0.0), mix(95.0, 165.0, drain)) * mix(0.28, 0.62, drain) * borderMask;
    float specFill   = pow(max(dot(N, HFill), 0.0), 44.0) * 0.12;
    float specRim    = pow(max(dot(N, HRim), 0.0), 68.0) * 0.22 * (0.4 + 0.6 * fres);

    vec3 spec = rig.keyCol * (specVelvet + specBubble) * (0.22 + 0.78 * shKey)
              + rig.fillCol * specFill
              + rig.rimCol * specRim;

    // Subtle studio sky reflection on wet milk film
    vec3 envR = sampleStudioEnv(reflect(-V, N));
    float filmReflect = mix(0.05, 0.11, 1.0 - open * 0.35) * (0.25 + 0.75 * fres) * mix(0.55, 1.0, borderMask);
    spec += envR * filmReflect;

    return diff + spec;
}

// -----------------------------------------------------------------------------
// Shading: Interior Contents Seen Through Clear Glass Wall
// (Layered Espresso + Crema Transition + Wet Bubble-Packing Strata)
// -----------------------------------------------------------------------------
vec3 shadeInteriorContents(vec3 pIn, vec3 NIn, vec3 V, LightRig rig) {
    float open = clamp(uOpen, 0.0, 1.0);
    float angle = atan(pIn.z, pIn.x);

    // Liquid-to-foam drainage interface rises slightly as foam drains (uOpen 0 -> 1)
    float yWave = 0.014 * sin(angle * 3.0 + 0.6) + 0.008 * cos(angle * 5.0 - 1.1);
    float yInterface = mix(0.56, 0.66, open) + yWave;

    // Vertical normalized position inside the foam strata (0 at espresso interface, 1 at rim)
    float strataT = clamp((pIn.y - yInterface) / (1.14 - yInterface), 0.0, 1.0);
    float foamMask = smoothstep(yInterface - 0.032, yInterface + 0.032, pIn.y);

    // --- 1) Layered Espresso & Swirling Milk-Crema Emulsion ---
    float espT = clamp((pIn.y - INNER_BASE_Y) / max(0.05, yInterface - INNER_BASE_Y), 0.0, 1.0);
    float swirlTime = uTime * 0.04;
    float swirl1 = noise3D(pIn * 5.5 + vec3(0.0, swirlTime, 0.0));
    float swirl2 = noise3D(pIn * 11.0 + vec3(swirl1 * 1.4, -swirlTime * 0.7, swirl1));
    float cremaBand = smoothstep(0.62, 1.0, espT + (swirl2 - 0.5) * 0.22);

    vec3 deepEspresso = vec3(0.055, 0.024, 0.012);
    vec3 midMocha     = vec3(0.24, 0.11, 0.048);
    vec3 warmCrema    = vec3(0.58, 0.33, 0.15);

    vec3 liquidCol = mix(deepEspresso, midMocha, smoothstep(0.08, 0.72, espT + (swirl1 - 0.5) * 0.25));
    liquidCol = mix(liquidCol, warmCrema, cremaBand * 0.82);

    // Warm backlit amber translucency through the espresso edges
    float backTrans = pow(clamp(dot(V, -rig.keyDir), 0.0, 1.0), 2.5) * (0.4 + 0.6 * espT);
    vec3 amberGlow = (uLightMode == 1) ? vec3(0.28) : vec3(0.42, 0.16, 0.04);

    // --- 2) Wet Bubble-Packing Strata Pressed Against Inner Glass Wall ---
    // Seam-free 3D Voronoi scales vertically from wet fine spheres at bottom to coarse dry polygons at top
    float coarseScale = mix(14.5, 9.5, open);
    float fineScale   = mix(29.0, 21.0, open);

    vec3 vWallCoarse = voronoi3D(pIn * coarseScale + vec3(1.3, 0.7, -2.1));
    vec3 vWallFine   = voronoi3D(pIn * fineScale   + vec3(-2.4, 1.8, 0.9));

    // Blend fine wet bubbles near liquid interface -> coarse polygonal bubbles near rim
    float strataDry = clamp(strataT * 0.82 + open * 0.35, 0.0, 1.0);
    float borderWCoarse = mix(0.14, 0.055, strataDry);
    float borderWFine   = mix(0.16, 0.075, strataDry);

    float bCoarse = smoothstep(0.0, borderWCoarse, vWallCoarse.y);
    float bFine   = smoothstep(0.0, borderWFine, vWallFine.y);

    float wallBubbleMask = mix(bFine, bCoarse, smoothstep(0.18, 0.85, strataDry));
    float wallF1         = mix(vWallFine.x, vWallCoarse.x, smoothstep(0.18, 0.85, strataDry));
    float wallCellId     = mix(vWallFine.z, vWallCoarse.z, smoothstep(0.18, 0.85, strataDry));

    // Flattened glass-contact bubble interior vs liquid-filled Plateau border
    vec3 strataMilk  = vec3(0.92, 0.87, 0.79);
    vec3 strataCrema = vec3(0.62, 0.39, 0.20);
    // Crema wicks upward into the wet lower strata Plateau borders
    float cremaWick = exp(-strataT * 2.6) * (0.75 + 0.25 * (1.0 - wallBubbleMask));
    vec3 foamBase = mix(strataMilk, strataCrema, cremaWick * 0.72);

    // Individual bubble depth shading (air pocket pressed against glass looks slightly pearlescent/cool-shaded at center)
    float cellDepth = smoothstep(0.0, 0.55, wallF1);
    vec3 bubbleInterior = foamBase * mix(0.84, 1.03, cellDepth) * (0.94 + 0.12 * wallCellId);
    vec3 plateauBorder  = mix(foamBase * 0.72, strataCrema * 0.85, 0.35 + 0.35 * cremaWick);

    vec3 strataCol = mix(plateauBorder, bubbleInterior, wallBubbleMask);

    // Subtle specular glint along the wet Plateau meniscus against the glass
    float meniscusGlint = smoothstep(0.02, 0.12, wallBubbleMask) * (1.0 - smoothstep(0.12, 0.34, wallBubbleMask));

    // Combine liquid and foam strata
    vec3 matAlbedo = mix(liquidCol, strataCol, foamMask);

    // Perturb inner wall normal slightly by bubble packing so studio light catches individual strata bubbles
    vec3 epsX = vec3(0.008, 0.0, 0.0);
    vec3 epsY = vec3(0.0, 0.008, 0.0);
    float gX = voronoi3D((pIn + epsX) * coarseScale + vec3(1.3, 0.7, -2.1)).y - vWallCoarse.y;
    float gY = voronoi3D((pIn + epsY) * coarseScale + vec3(1.3, 0.7, -2.1)).y - vWallCoarse.y;
    vec3 NShaded = normalize(NIn + vec3(gX, gY, 0.0) * (1.8 * foamMask * (0.35 + 0.65 * strataDry)));

    float diffKey  = clamp((dot(NShaded, rig.keyDir) + 0.38) / 1.38, 0.0, 1.0);
    float diffFill = clamp((dot(NShaded, rig.fillDir) + 0.42) / 1.42, 0.0, 1.0);
    float diffRim  = clamp((dot(NShaded, rig.rimDir) + 0.32) / 1.32, 0.0, 1.0);

    vec3 col = matAlbedo * (
        rig.keyCol  * diffKey  * 0.88 +
        rig.fillCol * diffFill * 0.85 +
        rig.rimCol  * diffRim  * 0.55 +
        rig.ambCol  * 1.05
    );

    // Espresso backlit amber glow
    col += amberGlow * rig.keyCol * backTrans * (1.0 - foamMask) * (uLightMode == 3 ? 1.35 : 0.45);
    // Foam strata backlit subsurface glow
    col += matAlbedo * rig.keyCol * backTrans * foamMask * (uLightMode == 3 ? 0.55 : 0.18);

    // Wet bubble meniscus micro-glints behind the glass
    vec3 HKey = normalize(rig.keyDir + V);
    float glint = pow(max(dot(NShaded, HKey), 0.0), 48.0) * meniscusGlint * foamMask;
    col += rig.keyCol * glint * 0.42;

    return col;
}

// -----------------------------------------------------------------------------
// Shading: Clear Double-Walled Borosilicate Glass Cup
// -----------------------------------------------------------------------------
vec3 shadeGlassCup(vec3 p, vec3 N, vec3 rd, LightRig rig) {
    vec3 V = -rd;
    float ndotv = clamp(dot(N, V), 0.0, 1.0);

    // Borosilicate glass Fresnel (IOR ~ 1.50 -> F0 = 0.04)
    float fresOut = 0.04 + 0.96 * pow(1.0 - ndotv, 5.0);

    // Outer glass specular reflection of studio softboxes & negative-fill flags
    vec3 R = reflect(rd, N);
    vec3 reflCol = sampleStudioEnv(R);

    // Sharp key & rim highlight catchlights on outer glass curve
    vec3 HKey = normalize(rig.keyDir + V);
    vec3 HRim = normalize(rig.rimDir + V);
    float specKey = pow(max(dot(N, HKey), 0.0), 220.0) * 1.45;
    float specRim = pow(max(dot(N, HRim), 0.0), 140.0) * 0.95;
    reflCol += rig.keyCol * specKey + rig.rimCol * specRim;

    // Refract into outer glass wall & double-wall air gap
    vec3 rdRefr = refract(rd, N, 1.0 / 1.50);
    if (dot(rdRefr, rdRefr) < 0.001) rdRefr = rd;
    // Thin outer borosilicate wall bends ray slightly before entering air gap
    vec3 rdAir = normalize(mix(rd, rdRefr, 0.42));
    vec3 pStart = p + rdRefr * 0.022;

    // Trace across the double-wall air gap to test if we hit the suspended inner chamber
    bool hitInner = false;
    vec3 pIn = pStart;
    float tIn = 0.0;
    for (int i = 0; i < 32; i++) {
        pIn = pStart + rdAir * tIn;
        float dIn = sdInnerChamber(pIn);
        if (dIn < 0.0025) {
            hitInner = true;
            break;
        }
        tIn += max(dIn * 0.85, 0.008);
        if (tIn > 1.65) break;
    }

    vec3 transCol;
    // Ultra-subtle borosilicate optical glass edge tint
    vec3 glassTint = (uLightMode == 1)
        ? mix(vec3(0.97), vec3(0.86), pow(1.0 - ndotv, 2.5))
        : mix(vec3(0.985, 0.995, 0.990), vec3(0.84, 0.91, 0.89), pow(1.0 - ndotv, 2.5));

    if (hitInner && pIn.y < 1.152) {
        vec3 NIn = calcInnerNormal(pIn);
        float ndotvIn = clamp(dot(NIn, -rdAir), 0.0, 1.0);
        // Signature double-walled inner glass reflection!
        float fresIn = 0.04 + 0.96 * pow(1.0 - ndotvIn, 4.5);
        vec3 innerRefl = sampleStudioEnv(reflect(rdAir, NIn));

        vec3 contentsCol = shadeInteriorContents(pIn, NIn, -rdAir, rig);
        transCol = mix(contentsCol, innerRefl, fresIn * 0.48) * glassTint;
    } else {
        // Ray passed through the clear double-wall air gap (sides or suspended bottom air pocket!)
        vec3 rdExit = normalize(mix(rd, rdRefr, 0.25));
        if (rdExit.y < -0.002) {
            float tBench = -pStart.y / rdExit.y;
            vec3 pBench = pStart + rdExit * clamp(tBench, 0.0, 12.0);
            transCol = shadeBench(pBench, rdExit, rig);
        } else {
            transCol = sampleStudioEnv(rdExit);
        }
        // Subtle optical bright edge-band in the thick curved borosilicate foot & lip
        float footBand = smoothstep(0.22, 0.0, p.y) * 0.22 + smoothstep(1.12, 1.18, p.y) * 0.26;
        transCol = transCol * glassTint + sampleStudioEnv(reflect(rdAir, -N)) * (0.14 + footBand) * 0.55;
    }

    // Double-walled rim lip catches crisp bright ring light
    float rimGlow = smoothstep(1.135, 1.175, p.y) * (0.18 + 0.35 * fresOut);
    vec3 col = mix(transCol, reflCol, clamp(fresOut * 0.92 + rimGlow * 0.25, 0.0, 0.95));

    // Subtle dark contact AO right where glass base meets the bench
    float baseContact = smoothstep(0.0, 0.045, p.y);
    col *= mix(0.68, 1.0, baseContact);

    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Entry Point
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: 0 = hero 3/4 view grounded on bench, 1 = ~2.5x macro on rim bubble transition
    vec3 ro;
    vec3 ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro shot focused on domed microfoam -> polygonal rim bubbles & clear glass lip
        ro = vec3(0.46, 1.44, 1.24);
        ta = vec3(0.22, 1.11, 0.22);
        focal = 1.98;
    } else {
        // Hero studio shot: full double-walled cup grounded on bench + domed cappuccino cap
        ro = vec3(0.0, 1.52, 2.82);
        ta = vec3(0.0, 0.64, 0.0);
        focal = 1.72;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    LightRig rig = getLightRig();

    // Primary Raymarch
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-bug rule (2): exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, rd, rig);
        } else {
            float dGlass = sdGlassCup(p);
            float dFoam  = sdFoamDome(p);
            bool isFoam  = (dFoam < dGlass);
            vec3 N = calcHeroNormal(p, isFoam ? 0.0012 : 0.0018);

            if (isFoam) {
                col = shadeFoamDome(p, N, -rd, rig);
            } else {
                col = shadeGlassCup(p, N, rd, rig);
            }
        }
    } else {
        col = sampleStudioEnv(rd);
    }

    // Exposure & ACES filmic tone mapping (keeps hero lum cleanly in 12..245, 0% black/clipped)
    float exposure = (uLightMode == 2) ? 0.86 : (uLightMode == 3 ? 0.74 : 0.78);
    col = acesToneMap(col * exposure);

    // Subtle lift/ceiling guard (0.0028 linear -> ~18/255 sRGB min, 0.91 linear -> ~244/255 max)
    col = mix(vec3(0.0028), vec3(0.915), col);

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Gamma encode (sRGB approximation)
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
