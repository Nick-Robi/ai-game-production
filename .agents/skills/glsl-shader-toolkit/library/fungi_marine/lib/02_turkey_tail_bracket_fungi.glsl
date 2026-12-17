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
// Constants & Math Helpers
// -----------------------------------------------------------------------------
const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_BENCH = 0;
const int MAT_BARK  = 1;
const int MAT_WOOD  = 2;
const int MAT_MOSS  = 3;
const int MAT_FUNGI = 4;

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float noise3(vec3 p) {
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
    return mix(
        mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y),
        mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y),
        u.z
    );
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.03 + 13.7;
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.04 + vec3(7.1, 13.3, 5.7);
        a *= 0.5;
    }
    return v;
}

// Fine cellular Voronoi for polypore hymenium pores
vec2 voronoiPores(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float d1 = 8.0;
    float d2 = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            o = 0.18 + 0.64 * o;
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < d1) {
                d2 = d1;
                d1 = d;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    return vec2(sqrt(d1), sqrt(d2) - sqrt(d1));
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Geometry Primitives: Hardwood Bark-Log Block, Moss, & Turkey-Tail Brackets
// -----------------------------------------------------------------------------

// Transform point into log-local space
vec3 toLogSpace(vec3 p) {
    vec3 q = p - vec3(-0.08, 0.34, -0.18);
    q.xz = rot2(-0.24) * q.xz;
    q.xy = rot2(0.07) * q.xy;
    return q;
}

// Weathered hardwood bark-log block resting solidly on y = 0
float sdBarkLog(vec3 p, out float woodEndMask) {
    vec3 q = toLogSpace(p);

    // Organic cylindrical-hewn half-log / split-bark chunk along X axis
    // Radial cross-section in YZ, length along X
    float lenX = 0.58;
    float radYZ = 0.36;

    // Slight natural taper and gnarly swell along log axis
    float swell = 1.0 + 0.08 * sin(q.x * 3.8 + 0.5) + 0.05 * cos(q.x * 7.2);
    vec2 yz = q.yz / vec2(0.95, 1.08);
    float ang = atan(yz.y, yz.x);

    // Longitudinal bark ridges & deep fissures
    float furrow = sin(ang * 14.0 + 1.8 * noise2(vec2(q.x * 3.2, ang * 2.0))) * 0.5 + 0.5;
    float barkNoise = fbm2(vec2(q.x * 4.5, ang * 3.5));
    float barkDisp = (furrow * 0.018 + (barkNoise - 0.5) * 0.026);

    float dCyl = length(yz) - radYZ * swell + barkDisp;

    // Split/cut flat-ish ends along X (right end is clean sawn/split heartwood)
    float endLeft  = -q.x - lenX - 0.04 * sin(q.y * 5.0 + q.z * 4.0);
    float endRight =  q.x - lenX + 0.03 * cos(q.y * 6.0 - q.z * 3.5);
    float dEnds = max(endLeft, endRight);

    // Slightly flatten the back so it reads as a museum bark-block specimen
    float dBack = -q.z - 0.28 + 0.02 * sin(q.x * 5.0);

    // Ground flat resting face at world y = 0 (with gentle chamfer)
    float dBottom = -p.y + 0.002;

    float dLog = smax(dCyl, dEnds, 0.035);
    dLog = smax(dLog, dBack, 0.04);
    dLog = smax(dLog, dBottom, 0.028);

    // Detect if we are on the exposed cut heartwood ends
    woodEndMask = smoothstep(-0.028, 0.008, dEnds - dCyl);
    return dLog * 0.85;
}

// Velvety cushion moss pads nestled on the upper bark ridges and left shoulder
float sdMoss(vec3 p) {
    vec3 q = toLogSpace(p);

    // Cluster of 4 organic cushion-moss mounds on the upper log crown & shoulder
    float m1 = length((q - vec3(-0.34, 0.30, 0.14)) / vec3(1.25, 0.58, 1.05)) - 0.155;
    float m2 = length((q - vec3(-0.14, 0.34, 0.04)) / vec3(1.35, 0.52, 0.95)) - 0.135;
    float m3 = length((q - vec3( 0.28, 0.31, 0.08)) / vec3(1.15, 0.55, 0.90)) - 0.125;
    float m4 = length((q - vec3(-0.42, 0.14, 0.26)) / vec3(0.95, 0.72, 0.85)) - 0.115;

    float d = smin(m1, m2, 0.08);
    d = smin(d, m3, 0.07);
    d = smin(d, m4, 0.06);

    // Tufted botanical moss surface bump
    float tuft = fbm3(p * 18.0) * 0.022 + noise3(p * 42.0) * 0.008;
    d -= tuft;

    // Keep moss above the bench
    d = smax(d, -p.y + 0.015, 0.02);
    return d * 0.78;
}

// Single ruffled semicircular Trametes versicolor bracket shelf
// Local frame: attachment hinge at (0,0,0), fanning out toward +Z and +-X
// Returns SDF; outputs uvInfo = vec3(radial01, angle, signedLocalY)
float sdTurkeyShelf(
    vec3 p,
    float rad,
    float thick,
    float ruffleAmp,
    float ruffleFreq,
    float phase,
    float cup,
    out vec3 uvInfo
) {
    vec2 q2 = p.xz;
    float r = length(q2);
    float ang = atan(q2.x, max(q2.y, 0.0001));

    // Normalized radial progress from attachment (0) to white growing margin (1)
    float lobeMod = 1.0 + 0.055 * sin(ang * 5.0 + phase) + 0.028 * cos(ang * 9.0 - phase * 1.3);
    float effRad = rad * lobeMod;
    float rn = clamp(r / max(effRad, 0.001), 0.0, 1.35);

    // 2D semicircular fan silhouette pinched at the stem attachment (0,0)
    float dOuter = length(q2 - vec2(0.0, 0.20 * rad)) - rad * (0.80 * lobeMod);
    float dBack  = (-q2.y + 0.34 * abs(q2.x) - 0.055 * rad) * 0.946;
    float d2D    = smax(dOuter, dBack, 0.055 * rad);

    // Undulating radial ruffles growing toward the margin + gentle upward arch
    float rn2 = min(rn, 1.15);
    float ruffle = ruffleAmp * (rn2 * rn2) * (
        sin(ang * ruffleFreq + phase) +
        0.46 * sin(ang * (ruffleFreq * 1.72) - phase * 1.35)
    );
    float arch = cup * rn2 * (1.0 - 0.38 * rn2);

    // Subtle concentric growth terrace ridges on the upper surface
    float growthStep = 0.0038 * sin(rn2 * 32.0 + phase * 0.5) * smoothstep(0.18, 0.88, rn2);

    float yMid = p.y - ruffle - arch;
    float halfThick = mix(thick * 1.55, thick * 0.42, smoothstep(0.0, 0.94, rn2));

    // Apply micro growth ridge mainly to the top surface
    float topRidge = growthStep * smoothstep(-0.004, 0.008, yMid);
    float yRel = yMid - topRidge * 0.5;

    vec2 w = vec2(d2D, abs(yRel) - halfThick);
    float d3D = (min(max(w.x, w.y), 0.0) + length(max(w, 0.0))) - 0.0045;

    uvInfo = vec3(clamp(rn, 0.0, 1.0), ang, yMid);
    return d3D * 0.68;
}

// Helper to accumulate a shelf into the rosette SDF with smooth base fusion
void addShelf(
    inout float dAll,
    inout vec3 bestUV,
    inout float bestId,
    vec3 p,
    vec3 pos,
    float yaw,
    float pitch,
    float roll,
    float rad,
    float thick,
    float ruffleAmp,
    float ruffleFreq,
    float phase,
    float cup,
    float id
) {
    vec3 q = p - pos;
    q.xz = rot2(yaw) * q.xz;
    q.yz = rot2(pitch) * q.yz;
    q.xy = rot2(roll) * q.xy;

    vec3 uv;
    float d = sdTurkeyShelf(q, rad, thick, ruffleAmp, ruffleFreq, phase, cup, uv);

    if (d < dAll) {
        bestUV = uv;
        bestId = id;
    }
    dAll = smin(dAll, d, 0.012);
}

// Full cascading rosette of Trametes versicolor brackets
float sdFungiRosette(vec3 p, out vec3 fungiUV, out float shelfId) {
    float d = 1e5;
    fungiUV = vec3(0.0);
    shelfId = 0.0;

    // Smooth articulation curve for uOpen (0..1)
    float openEase = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));
    openEase = openEase * openEase * (3.0 - 2.0 * openEase);
    // Hero upper shelf tilts upward by ~80 degrees to showcase its creamy polypore underside
    float heroTilt = -openEase * 1.38;

    // 1. HERO UPPER CROWN SHELF (articulated by uOpen)
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.02, 0.56, 0.04),
        0.04, 0.08 + heroTilt, -0.04,
        0.34, 0.015, 0.030, 5.2, 0.4, 0.045, 1.0);

    // 2. Upper-left companion shelf (slight secondary sympathy lift)
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.22, 0.52, 0.07),
        0.46, 0.14 - openEase * 0.22, 0.10,
        0.27, 0.014, 0.026, 5.8, 1.9, 0.038, 2.0);

    // 3. Upper-right flanking shelf
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.24, 0.50, 0.01),
        -0.44, 0.12, -0.08,
        0.26, 0.014, 0.025, 5.4, 3.2, 0.036, 3.0);

    // 4. Mid-center broad lush shelf (directly beneath hero shelf)
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.06, 0.43, 0.11),
        -0.12, 0.15, 0.05,
        0.33, 0.015, 0.032, 6.0, 4.7, 0.040, 4.0);

    // 5. Mid-left cascading shelf
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.18, 0.39, 0.14),
        0.32, 0.18, 0.08,
        0.29, 0.014, 0.028, 5.5, 0.9, 0.032, 5.0);

    // 6. Far-left smaller ruffled ear
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.37, 0.34, 0.16),
        0.72, 0.20, 0.12,
        0.21, 0.012, 0.022, 6.4, 2.5, 0.028, 6.0);

    // 7. Mid-right overlapping shelf
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.29, 0.36, 0.05),
        -0.58, 0.17, -0.10,
        0.25, 0.013, 0.024, 5.9, 5.4, 0.030, 7.0);

    // 8. Lower-center prominent bracket
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.04, 0.28, 0.16),
        0.10, 0.21, -0.04,
        0.31, 0.014, 0.030, 6.2, 1.5, 0.028, 8.0);

    // 9. Lower-right shelf
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.20, 0.24, 0.11),
        -0.38, 0.22, -0.06,
        0.26, 0.013, 0.025, 5.6, 3.8, 0.025, 9.0);

    // 10. Lower-left shelf near bench
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.24, 0.21, 0.18),
        0.48, 0.24, 0.09,
        0.23, 0.012, 0.022, 6.5, 6.0, 0.022, 10.0);

    // 11. Bottom-center accent juvenile fan
    addShelf(d, fungiUV, shelfId, p,
        vec3(0.05, 0.14, 0.17),
        -0.08, 0.24, 0.02,
        0.20, 0.012, 0.019, 5.0, 2.2, 0.018, 11.0);

    // 12. Upper-back crest mini rosette
    addShelf(d, fungiUV, shelfId, p,
        vec3(-0.06, 0.65, -0.03),
        0.22, 0.06, 0.06,
        0.19, 0.012, 0.018, 5.3, 4.1, 0.035, 12.0);

    return d;
}

// -----------------------------------------------------------------------------
// Scene SDFs (Hero vs Full Scene)
// -----------------------------------------------------------------------------
struct HitInfo {
    float d;
    int mat;
    vec3 uv;
    float id;
    float aux;
};

HitInfo mapHeroDetail(vec3 p) {
    HitInfo h;
    float woodEnd = 0.0;
    float dLog = sdBarkLog(p, woodEnd);
    float dMoss = sdMoss(p);
    vec3 fUV;
    float fId;
    float dFungi = sdFungiRosette(p, fUV, fId);

    // Combine bark + moss
    float dBase = smin(dLog, dMoss, 0.018);
    int baseMat = (dMoss < dLog + 0.004) ? MAT_MOSS : (woodEnd > 0.5 ? MAT_WOOD : MAT_BARK);

    // Combine with fungi rosette
    float dHero = smin(dBase, dFungi, 0.009);
    if (dFungi < dBase + 0.003) {
        h.mat = MAT_FUNGI;
        h.uv  = fUV;
        h.id  = fId;
        h.aux = woodEnd;
    } else {
        h.mat = baseMat;
        h.uv  = toLogSpace(p);
        h.id  = 0.0;
        h.aux = woodEnd;
    }
    h.d = dHero;
    return h;
}

float mapHero(vec3 p) {
    float woodEnd = 0.0;
    float dLog = sdBarkLog(p, woodEnd);
    float dMoss = sdMoss(p);
    vec3 fUV;
    float fId;
    float dFungi = sdFungiRosette(p, fUV, fId);
    float dBase = smin(dLog, dMoss, 0.018);
    return smin(dBase, dFungi, 0.009);
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.0012;
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0008) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Multi-scale ambient occlusion
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.3 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment: Softboxes + Negative-Fill Flags
// -----------------------------------------------------------------------------
vec3 studioSky(vec3 rd, int mode) {
    float y = clamp(rd.y, -0.3, 1.0);

    // Base studio cyclorama backdrop
    vec3 col;
    if (mode == 1) {
        // Pure neutral grayscale studio
        col = mix(vec3(0.30), vec3(0.46), smoothstep(-0.15, 0.75, y));
    } else if (mode == 2) {
        // Grazing moody gallery
        col = mix(vec3(0.09, 0.095, 0.105), vec3(0.20, 0.21, 0.23), smoothstep(-0.1, 0.8, y));
    } else if (mode == 3) {
        // Backlit luminous cyclorama scrim
        col = mix(vec3(0.18, 0.19, 0.21), vec3(0.44, 0.42, 0.39), smoothstep(-0.1, 0.85, y));
    } else {
        // Hero warm-neutral natural history museum studio
        col = mix(vec3(0.24, 0.235, 0.225), vec3(0.44, 0.435, 0.42), smoothstep(-0.15, 0.78, y));
    }

    // Overhead diffused studio softbox
    vec3 topDir = normalize(vec3(0.0, 1.0, 0.15));
    float topBox = smoothstep(0.62, 0.86, dot(rd, topDir));
    col += (mode == 1 ? vec3(0.55) : vec3(0.58, 0.56, 0.52)) * topBox * (mode == 2 ? 0.35 : 0.75);

    // Main key softbox (left-front-high)
    vec3 keyBoxDir = normalize(vec3(-0.62, 0.65, 0.55));
    float keyBox = smoothstep(0.76, 0.93, dot(rd, keyBoxDir));
    vec3 keyTint = (mode == 1) ? vec3(0.70) : vec3(0.76, 0.72, 0.65);
    col += keyTint * keyBox * (mode == 3 ? 0.30 : 0.75);

    // Rim strip softbox (right-back)
    vec3 rimDir = normalize(vec3(0.65, 0.45, -0.62));
    float rimBox = smoothstep(0.78, 0.95, dot(rd, rimDir));
    vec3 rimTint = (mode == 1) ? vec3(0.50) : vec3(0.52, 0.56, 0.62);
    col += rimTint * rimBox * (mode == 3 ? 1.10 : 0.55);

    // Backlit scrim glow for uLightMode == 3
    if (mode == 3) {
        vec3 backDir = normalize(vec3(0.15, 0.32, -0.94));
        float scrim = smoothstep(0.50, 0.92, dot(rd, backDir));
        col += vec3(1.15, 1.04, 0.86) * scrim;
    }

    // Negative-fill black flags on the shadow side for sculptural contrast
    vec3 negFlag1 = normalize(vec3(0.86, 0.14, 0.48));
    float flag1 = smoothstep(0.64, 0.84, dot(rd, negFlag1));
    col *= mix(1.0, 0.34, flag1);

    vec3 negFlag2 = normalize(vec3(-0.88, 0.08, -0.45));
    float flag2 = smoothstep(0.68, 0.86, dot(rd, negFlag2));
    col *= mix(1.0, 0.42, flag2);

    return col;
}

// -----------------------------------------------------------------------------
// Botanical Material Shading
// -----------------------------------------------------------------------------

// Iconic concentric Trametes versicolor coloration & velvety micro-structure
void shadeTurkeyTail(
    vec3 p,
    vec3 N,
    vec3 V,
    vec3 uv,
    float shelfId,
    out vec3 albedo,
    out float rough,
    out float sheenAmt,
    out vec3 sheenTint,
    out float sssAmt,
    out vec3 bumpN
) {
    float rn  = uv.x;
    float ang = uv.y;
    float yLocal = uv.z;

    // Determine whether this point is on the velvety upper cap or creamy porous underside
    // Smooth blend right around the rounded margin
    float isUnderside = smoothstep(0.004, -0.006, yLocal) * smoothstep(0.995, 0.92, rn);

    // Organic warp of concentric bands so rings waver naturally
    float warp = (fbm2(vec2(ang * 2.6 + shelfId * 1.7, rn * 4.5)) - 0.5) * 0.075
               + (noise2(vec2(ang * 8.0, rn * 10.0 + shelfId)) - 0.5) * 0.025;
    float rBand = clamp(rn + warp, 0.0, 1.0);

    // Fine radially-combed velvety peach-fuzz fibers
    float silkFibers = fbm2(vec2(ang * 42.0 + shelfId * 3.1, rn * 6.5));
    float microHair  = noise2(vec2(ang * 135.0, rn * 18.0));

    // Concentric Trametes versicolor palette:
    // Base dark umber -> chestnut -> slate-indigo -> warm ochre -> espresso ring -> buff -> crisp white margin
    vec3 cUmber    = vec3(0.12, 0.075, 0.048);
    vec3 cChestnut = vec3(0.36, 0.145, 0.068);
    vec3 cIndigo   = vec3(0.14, 0.195, 0.255);
    vec3 cOchre    = vec3(0.58, 0.345, 0.125);
    vec3 cEspresso = vec3(0.11, 0.062, 0.038);
    vec3 cBuff     = vec3(0.68, 0.54, 0.36);
    vec3 cWhite    = vec3(0.87, 0.84, 0.77);

    // Slight per-shelf organic shift so each bracket feels uniquely grown
    float shift = (fract(shelfId * 0.37) - 0.5) * 0.045;
    float rb = clamp(rBand + shift, 0.0, 1.0);

    vec3 capCol = cUmber;
    capCol = mix(capCol, cChestnut, smoothstep(0.10, 0.22, rb));
    capCol = mix(capCol, cIndigo,   smoothstep(0.31, 0.40, rb));
    capCol = mix(capCol, cOchre,    smoothstep(0.49, 0.58, rb));
    capCol = mix(capCol, cEspresso, smoothstep(0.66, 0.72, rb));
    capCol = mix(capCol, cBuff,     smoothstep(0.75, 0.83, rb));
    capCol = mix(capCol, cWhite,    smoothstep(0.85, 0.93, rb));

    // Subtle olive-mossy patina right at the wood attachment root
    float rootMoss = smoothstep(0.16, 0.02, rn) * (0.45 + 0.55 * silkFibers);
    capCol = mix(capCol, vec3(0.16, 0.21, 0.09), rootMoss * 0.55);

    // Fine radial fiber tonal variation
    capCol *= (0.86 + 0.24 * silkFibers);

    // Alternating velvety vs slightly satin concentric bands
    float velvetZone = smoothstep(0.28, 0.38, rb) * (1.0 - smoothstep(0.52, 0.62, rb))
                     + smoothstep(0.82, 0.92, rb);
    float capRough = mix(0.68, 0.88, clamp(velvetZone * 0.7 + microHair * 0.3, 0.0, 1.0));
    float capSheen = mix(0.38, 0.78, clamp(velvetZone * 0.65 + 0.35 * silkFibers, 0.0, 1.0));
    vec3  capSheenTint = mix(vec3(0.82, 0.76, 0.68), vec3(0.92, 0.89, 0.84), smoothstep(0.55, 0.92, rb));

    // ---- Underside: Fine Creamy Porous Hymenium (Polypore tubes) ----
    // Map pores cleanly in 2D local radial/angular coordinates (no stretching)
    vec2 poreCoord = vec2(cos(ang), sin(ang)) * (rn * 22.0) + vec2(shelfId * 5.3, shelfId * 2.1);
    vec2 vor = voronoiPores(poreCoord * 2.6);
    // Pore cavity vs creamy dissepiment wall
    float poreHole = smoothstep(0.16, 0.42, vor.x);
    float poreWall = smoothstep(0.02, 0.14, vor.y);
    float poreFactor = mix(0.35, 1.0, poreHole * 0.65 + poreWall * 0.35);

    // Sterile smooth crisp-white margin band right at the outer rim of underside
    float sterileEdge = smoothstep(0.88, 0.96, rn);
    poreFactor = mix(poreFactor, 1.0, sterileEdge);

    vec3 poreWallCol = mix(vec3(0.76, 0.69, 0.56), vec3(0.89, 0.86, 0.79), smoothstep(0.08, 0.85, rn));
    vec3 porePitCol  = mix(vec3(0.42, 0.34, 0.23), vec3(0.58, 0.51, 0.40), smoothstep(0.10, 0.88, rn));
    vec3 underCol    = mix(porePitCol, poreWallCol, poreFactor);

    // Blend upper cap and porous underside
    albedo    = mix(capCol, underCol, isUnderside);
    rough     = mix(capRough, 0.76, isUnderside);
    sheenAmt  = mix(capSheen, 0.22, isUnderside);
    sheenTint = mix(capSheenTint, vec3(0.94, 0.90, 0.82), isUnderside);
    sssAmt    = mix(0.24, 0.58, smoothstep(0.58, 0.98, rn)) * mix(1.0, 1.15, isUnderside);

    // Micro-bump normal: radial silky fibers on top, cellular polypore pits on underside
    vec3 t1 = normalize(abs(N.y) < 0.95 ? cross(N, vec3(0.0, 1.0, 0.0)) : cross(N, vec3(1.0, 0.0, 0.0)));
    vec3 t2 = cross(N, t1);

    float bCap1 = (noise2(vec2(ang * 90.0 + 0.1, rn * 16.0)) - noise2(vec2(ang * 90.0 - 0.1, rn * 16.0)));
    float bCap2 = (sin((rn + 0.005) * 45.0) - sin((rn - 0.005) * 45.0)) * 0.25;

    vec2 eps = vec2(0.08, 0.0);
    float pC = voronoiPores(poreCoord * 2.6).x;
    float pX = voronoiPores(poreCoord * 2.6 + eps.xy).x;
    float pY = voronoiPores(poreCoord * 2.6 + eps.yx).x;
    float bPor1 = (pX - pC) * (1.0 - sterileEdge) * 2.2;
    float bPor2 = (pY - pC) * (1.0 - sterileEdge) * 2.2;

    float bx = mix(bCap1 * 0.35, bPor1 * 0.55, isUnderside);
    float by = mix(bCap2 * 0.28, bPor2 * 0.55, isUnderside);
    bumpN = normalize(N + t1 * bx + t2 * by);
}

// -----------------------------------------------------------------------------
// PBR + Velvety Sheen + Subsurface Shading
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float r) {
    float a = r * r;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k);
    float gL = NoL / (NoL * (1.0 - k) + k);
    return gV * gL;
}

vec3 evalLight(
    vec3 N,
    vec3 V,
    vec3 L,
    vec3 lightCol,
    vec3 albedo,
    float rough,
    float sheenAmt,
    vec3 sheenTint,
    float sssAmt,
    float shadow
) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Diffuse + GGX dielectric specular
    vec3 F0 = vec3(0.035);
    vec3 F  = F0 + (1.0 - F0) * pow(1.0 - VoH, 5.0);
    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);

    vec3 diff = (1.0 - F) * albedo / PI;

    // Soft velvety peach-fuzz sheen (grazing forward/rim scatter)
    float fresnelVelvet = pow(1.0 - NoV, 3.0);
    float wrapLight = max(dot(N, L) * 0.65 + 0.35, 0.0);
    vec3 sheen = sheenTint * sheenAmt * fresnelVelvet * wrapLight * 0.42;

    // Warm botanical subsurface scattering through thin polypore shelves
    vec3 sss = vec3(0.0);
    if (sssAmt > 0.001) {
        float backScatter = pow(clamp(dot(V, -L + N * 0.45), 0.0, 1.0), 2.5);
        float wrapSSS = max(0.0, (dot(N, L) + 0.55) / 1.55);
        vec3 sssTint = mix(vec3(0.95, 0.56, 0.22), vec3(0.98, 0.85, 0.58), 0.55);
        sss = albedo * sssTint * sssAmt * (backScatter * 0.95 + wrapSSS * 0.28) * (0.35 + 0.65 * shadow);
    }

    return (diff + spec) * lightCol * NoL * shadow + sheen * lightCol * (0.35 + 0.65 * shadow) + sss * lightCol;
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
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Subtle studio breathing sway (zero at uTime = 0)
    float sway = sin(uTime * 0.22) * 0.055;

    // Camera setup: uCamMode == 0 (Hero), uCamMode == 1 (~2.5x Macro)
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // ~2.5x Macro focused on the hero upper shelf, concentric bands & flipped porous underside
        ta = vec3(0.02, 0.55 + clamp(uOpen, 0.0, 1.0) * 0.06, 0.16);
        ro = vec3(0.14 + sway * 0.35, 0.72, 1.02);
        fl = 2.55;
    } else {
        // Balanced museum specimen hero framing
        ta = vec3(-0.01, 0.39, 0.02);
        ro = vec3(0.24 + sway * 0.85, 0.84, 2.18);
        fl = 2.15;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0007) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = studioSky(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 albedo = vec3(0.5);
        float rough = 0.75;
        float sheenAmt = 0.0;
        vec3 sheenTint = vec3(0.85);
        float sssAmt = 0.0;
        vec3 shadeN = N;

        if (isBench) {
            // Warm museum limestone / matte studio bench
            float grain = fbm2(p.xz * 6.0) * 0.07 + noise2(p.xz * 28.0) * 0.025;
            float distFade = smoothstep(0.6, 5.2, length(p.xz));
            vec3 benchBase = (uLightMode == 1)
                ? vec3(0.46)
                : mix(vec3(0.48, 0.465, 0.435), vec3(0.36, 0.35, 0.335), distFade);
            albedo = benchBase + (grain - 0.045);
            rough = 0.82;
        } else {
            HitInfo info = mapHeroDetail(p);

            if (info.mat == MAT_FUNGI) {
                shadeTurkeyTail(p, N, V, info.uv, info.id, albedo, rough, sheenAmt, sheenTint, sssAmt, shadeN);
            } else if (info.mat == MAT_MOSS) {
                // Lush botanical velvet cushion moss
                float m1 = fbm3(p * 14.0);
                float m2 = noise3(p * 48.0);
                vec3 deepMoss = vec3(0.08, 0.14, 0.04);
                vec3 midMoss  = vec3(0.17, 0.28, 0.07);
                vec3 tipMoss  = vec3(0.34, 0.44, 0.12);
                albedo = mix(deepMoss, midMoss, smoothstep(0.25, 0.65, m1));
                albedo = mix(albedo, tipMoss, smoothstep(0.55, 0.88, m2) * max(N.y, 0.0));
                rough = 0.92;
                sheenAmt = 0.48;
                sheenTint = vec3(0.48, 0.56, 0.24);
                sssAmt = 0.14;
                // Micro granular moss bump
                vec3 gN = vec3(
                    noise3(p * 46.0 + vec3(0.04, 0.0, 0.0)) - noise3(p * 46.0 - vec3(0.04, 0.0, 0.0)),
                    noise3(p * 46.0 + vec3(0.0, 0.04, 0.0)) - noise3(p * 46.0 - vec3(0.0, 0.04, 0.0)),
                    noise3(p * 46.0 + vec3(0.0, 0.0, 0.04)) - noise3(p * 46.0 - vec3(0.0, 0.0, 0.04))
                );
                shadeN = normalize(N + gN * 0.35);
            } else if (info.mat == MAT_WOOD) {
                // Exposed weathered sawn/split heartwood end-grain with growth rings
                vec3 q = info.uv;
                float rRing = length(q.yz + vec2(0.02, -0.03));
                float rings = sin(rRing * 78.0 + fbm2(q.yz * 10.0) * 3.2) * 0.5 + 0.5;
                float checkCrack = smoothstep(0.92, 0.99, abs(sin(atan(q.z, q.y) * 7.0 + 0.4)));
                vec3 woodLight = vec3(0.36, 0.27, 0.18);
                vec3 woodDark  = vec3(0.20, 0.14, 0.09);
                albedo = mix(woodDark, woodLight, rings * 0.72 + 0.18);
                albedo *= (1.0 - 0.45 * checkCrack);
                rough = 0.84;
            } else {
                // Weathered deeply-furrowed hardwood bark + pale crustose lichen flecks
                vec3 q = info.uv;
                float ang = atan(q.z, q.y);
                float barkF = fbm2(vec2(q.x * 5.5, ang * 5.0));
                float fineB = noise2(vec2(q.x * 24.0, ang * 18.0));
                vec3 barkDark  = vec3(0.095, 0.078, 0.064);
                vec3 barkMid   = vec3(0.19, 0.155, 0.125);
                vec3 barkRidge = vec3(0.29, 0.255, 0.215);
                albedo = mix(barkDark, barkMid, smoothstep(0.25, 0.65, barkF));
                albedo = mix(albedo, barkRidge, smoothstep(0.62, 0.88, barkF * 0.7 + fineB * 0.3));

                // Pale sage crustose lichen spots on weathered bark
                float lichen = smoothstep(0.73, 0.83, fbm2(vec2(q.x * 9.0 + 3.2, ang * 7.0)));
                albedo = mix(albedo, vec3(0.42, 0.46, 0.38), lichen * 0.55);
                rough = 0.88;
                sheenAmt = 0.08;
                sheenTint = vec3(0.55, 0.52, 0.48);

                vec3 bN = vec3(
                    noise3(p * 32.0 + vec3(0.03, 0.0, 0.0)) - noise3(p * 32.0 - vec3(0.03, 0.0, 0.0)),
                    noise3(p * 32.0 + vec3(0.0, 0.03, 0.0)) - noise3(p * 32.0 - vec3(0.0, 0.03, 0.0)),
                    noise3(p * 32.0 + vec3(0.0, 0.0, 0.03)) - noise3(p * 32.0 - vec3(0.0, 0.0, 0.03))
                );
                shadeN = normalize(N + bN * 0.28);
            }
        }

        // Lighting rig per uLightMode
        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        float shadowK = 9.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir  = normalize(vec3(-0.58, 0.74, 0.58));
            keyCol  = vec3(2.35);
            fillDir = normalize(vec3(0.72, 0.42, 0.55));
            fillCol = vec3(0.68);
            rimDir  = normalize(vec3(0.32, 0.55, -0.77));
            rimCol  = vec3(0.85);
            shadowK = 8.5;
        } else if (uLightMode == 2) {
            // Dramatic low-angle grazing raking light
            keyDir  = normalize(vec3(-0.92, 0.24, 0.31));
            keyCol  = vec3(2.85, 2.55, 2.15);
            fillDir = normalize(vec3(0.78, 0.35, 0.52));
            fillCol = vec3(0.34, 0.38, 0.46);
            rimDir  = normalize(vec3(0.45, 0.48, -0.75));
            rimCol  = vec3(0.75, 0.80, 0.90);
            shadowK = 14.0;
        } else if (uLightMode == 3) {
            // Luminous backlit studio mode showcasing translucency & rim velvet
            keyDir  = normalize(vec3(0.22, 0.40, -0.89));
            keyCol  = vec3(3.20, 2.82, 2.25);
            fillDir = normalize(vec3(-0.52, 0.58, 0.63));
            fillCol = vec3(0.88, 0.92, 0.98);
            rimDir  = normalize(vec3(0.68, 0.38, 0.62));
            rimCol  = vec3(0.45, 0.44, 0.42);
            shadowK = 10.0;
        } else {
            // Hero museum studio lighting
            keyDir  = normalize(vec3(-0.58, 0.74, 0.58));
            keyCol  = vec3(2.45, 2.34, 2.16);
            fillDir = normalize(vec3(0.74, 0.42, 0.52));
            fillCol = vec3(0.58, 0.63, 0.72);
            rimDir  = normalize(vec3(0.36, 0.52, -0.78));
            rimCol  = vec3(0.95, 0.90, 0.82);
            shadowK = 9.0;
        }

        // Hero-only soft shadow with required bias p + N * 0.014
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 4.5, shadowK);
        float ao    = calcAO(p, N);

        vec3 Lo = vec3(0.0);
        Lo += evalLight(shadeN, V, keyDir,  keyCol,  albedo, rough, sheenAmt, sheenTint, sssAmt, shKey);
        Lo += evalLight(shadeN, V, fillDir, fillCol, albedo, rough, sheenAmt, sheenTint, sssAmt, 1.0);
        Lo += evalLight(shadeN, V, rimDir,  rimCol,  albedo, rough, sheenAmt, sheenTint, sssAmt, 1.0);

        // Studio sky & bench bounce IBL
        vec3 reflDir = reflect(-V, shadeN);
        vec3 envSpec = studioSky(reflDir, uLightMode);
        vec3 envDiff = studioSky(shadeN, uLightMode);
        float NoV = max(dot(shadeN, V), 0.001);
        float fres = 0.035 + 0.965 * pow(1.0 - NoV, 5.0);

        float iblScale = (uLightMode == 2) ? 0.42 : 0.62;
        vec3 ambient = albedo * envDiff * iblScale * ao;
        // Warm upward bounce from the studio bench onto shelf undersides & lower bark
        float bounceMask = clamp(-shadeN.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.95, 0.0, p.y);
        vec3 benchBounce = (uLightMode == 1 ? vec3(0.28) : vec3(0.30, 0.28, 0.25)) * albedo * bounceMask * ao * 0.65;
        vec3 specIBL = envSpec * fres * (1.0 - rough * 0.82) * ao * 0.45;

        col = Lo + ambient + benchBounce + specIBL;

        // Gentle atmospheric blend of the distant bench into the studio cyclorama
        if (isBench) {
            float fog = smoothstep(2.4, 9.5, t);
            col = mix(col, studioSky(rd, uLightMode), fog);
        }
    }

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Exposure & ACES Filmic Tone Mapping (keeps hero lum safely inside 12-245)
    col = acesToneMap(col * 0.94);

    // Subtle studio vignette
    vec2 vigUV = gl_FragCoord.xy / uResolution.xy - 0.5;
    col *= 1.0 - 0.14 * dot(vigUV, vigUV);

    // Gamma encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
