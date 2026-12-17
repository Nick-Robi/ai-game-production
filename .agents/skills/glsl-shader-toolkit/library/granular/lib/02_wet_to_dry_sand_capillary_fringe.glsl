#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265359;
const vec3 BLOCK_HALF = vec3(1.32, 0.58, 0.88);

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
// -----------------------------------------------------------------------------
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

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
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
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.04 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi for packed quartz/feldspar/shell sand grains
// Returns: x = cell dist, y = edge dist (f2 - f1), z = cell id hash
vec3 sandVoronoi(vec3 p) {
    vec3 n = floor(p);
    vec3 f = fract(p);
    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g) * 0.78 + 0.11;
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                    id = hash13(n + g);
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    return vec3(sqrt(md1), sqrt(md2) - sqrt(md1), id);
}

// -----------------------------------------------------------------------------
// Physical Water Table & Beach Slope Geometry
// -----------------------------------------------------------------------------
float getWaterTableY() {
    float openVal = clamp(uOpen, 0.0, 1.0);
    return mix(0.24, 0.78, openVal);
}

// Capillary rise variation caused by local pore-radius / grain-size heterogeneity
float capillaryOffset(vec2 xz) {
    float n1 = fbm2(xz * 2.2 + vec2(3.4, -1.7)) - 0.5;
    float n2 = vnoise2(xz * 6.5 + vec2(-2.1, 4.3)) - 0.5;
    return n1 * 0.055 + n2 * 0.018;
}

// Macroscopic sculpted beach slope heightfield
float sandSlopeMacro(vec2 xz) {
    // Normalized shoreline-to-crest coordinate u in [0, 1]
    float u = clamp((xz.x + BLOCK_HALF.x) / (2.0 * BLOCK_HALF.x), 0.0, 1.0);
    // Gentle swash concavity at toe, rising to a sculpted coastal berm crest
    float baseSlope = 0.15 + 0.80 * mix(u, smoothstep(0.0, 1.0, u), 0.35);
    // Slight natural berm shoulder + cross-shore undulation
    float berm = 0.055 * exp(-pow((u - 0.76) * 3.6, 2.0));
    float swashArc = 0.032 * sin(xz.y * 1.85 + 0.45) * (1.0 - 0.4 * u);
    float macroUndul = (fbm2(xz * 1.15 + vec2(1.2, 2.7)) - 0.5) * 0.055;
    return baseSlope + berm + swashArc + macroUndul;
}

// Aeolian wind ripples on upper dry/damp crest, smoothed out in saturated swash
float sandRipples(vec2 xz, float macroY) {
    float wt = getWaterTableY();
    float dryFactor = smoothstep(wt + 0.02, wt + 0.22, macroY);
    // Gently sinuous wind ripples angled slightly across the beach slope
    float warp = fbm2(xz * 1.8 + vec2(5.2, -3.1)) * 0.38;
    float phase = (xz.x * 0.92 + xz.y * 0.38) * 14.5 + warp * 5.2;
    // Asymmetric ripple crest (sharper crest, broader trough)
    float r = sin(phase) + 0.24 * sin(2.0 * phase - 0.65);
    // Secondary finer ripple modulation
    float r2 = sin((xz.x * 0.85 - xz.y * 0.52) * 29.0 + warp * 3.0) * 0.15;
    return (r * 0.0135 + r2 * 0.004) * dryFactor;
}

float sandSurfaceHeight(vec2 xz) {
    float macroY = sandSlopeMacro(xz);
    float ripples = sandRipples(xz, macroY);
    // Subtle micro-clump relief in SDF (Lipschitz-safe)
    float micro = (vnoise2(xz * 18.0) - 0.5) * 0.0045;
    return macroY + ripples + micro;
}

float sdRoundBox2D(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// Hero SDF: sculpted beach-sand geological cutaway block grounded on y = 0
float sdHero(vec3 p) {
    // Bounding prism with subtle chamfered cutaway corners
    float dPlan = sdRoundBox2D(p.xz, BLOCK_HALF.xz, 0.022);
    // Flat grounded base at y = 0.0
    float dBase = -p.y;
    // Top sculpted beach surface (scaled for safe Lipschitz constant)
    float hTop = sandSurfaceHeight(p.xz);
    // Pooled shallow water meniscus at the lowest shoreline toe when water table exceeds sand height
    float wt = getWaterTableY();
    float wave = 0.0012 * sin(p.x * 16.0 - uTime * 1.4) * cos(p.z * 11.0 + uTime * 0.9);
    float hWater = wt - 0.012 + wave;
    // Smooth capillary meniscus where water meets the rising sand grains
    float hCombined = smax(hTop, hWater, 0.018);
    float dTop = (p.y - hCombined) * 0.65;

    // Intersect plan prism, grounded base, and sculpted top surface
    float dBlock = smax(dPlan, dBase, 0.008);
    dBlock = smax(dBlock, dTop, 0.012);
    return dBlock;
}

float map(vec3 p) {
    return min(sdHero(p), p.y);
}

// Unit-weight tetrahedral normal (Rule 1)
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.0012;
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (Rule 3: res = min(res, k*h/t), no ph formula)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = sdHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient occlusion combining hero and bench
float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.11 * float(i) / 4.0;
        float d = map(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.1 * occ, 0.08, 1.0);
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
    float exposure;
};

LightRig getLightRig() {
    LightRig rig;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio
        rig.keyDir  = normalize(vec3(0.58, 0.72, 0.38));
        rig.keyCol  = vec3(2.55);
        rig.fillDir = normalize(vec3(-0.68, 0.55, 0.48));
        rig.fillCol = vec3(0.75);
        rig.rimDir  = normalize(vec3(-0.25, 0.52, -0.82));
        rig.rimCol  = vec3(0.95);
        rig.exposure = 1.05;
    } else if (uLightMode == 2) {
        // Grazing raking light to accentuate wind ripples & grain micro-relief
        rig.keyDir  = normalize(vec3(0.88, 0.24, 0.41));
        rig.keyCol  = vec3(3.15, 2.95, 2.68);
        rig.fillDir = normalize(vec3(-0.62, 0.68, 0.39));
        rig.fillCol = vec3(0.52, 0.58, 0.68);
        rig.rimDir  = normalize(vec3(-0.35, 0.38, -0.85));
        rig.rimCol  = vec3(0.78, 0.84, 0.94);
        rig.exposure = 1.08;
    } else if (uLightMode == 3) {
        // Backlit studio: dramatic specular ribbon on wet shoreline + rim glow
        rig.keyDir  = normalize(vec3(-0.32, 0.48, -0.82));
        rig.keyCol  = vec3(3.35, 3.22, 3.05);
        rig.fillDir = normalize(vec3(0.45, 0.62, 0.64));
        rig.fillCol = vec3(0.78, 0.82, 0.88);
        rig.rimDir  = normalize(vec3(0.72, 0.44, -0.53));
        rig.rimCol  = vec3(1.10, 1.04, 0.96);
        rig.exposure = 1.02;
    } else {
        // Mode 0: Hero museum studio
        rig.keyDir  = normalize(vec3(0.56, 0.68, 0.47));
        rig.keyCol  = vec3(2.75, 2.68, 2.55);
        rig.fillDir = normalize(vec3(-0.68, 0.54, 0.50));
        rig.fillCol = vec3(0.68, 0.74, 0.84);
        rig.rimDir  = normalize(vec3(-0.30, 0.50, -0.81));
        rig.rimCol  = vec3(1.05, 1.08, 1.15);
        rig.exposure = 1.00;
    }
    return rig;
}

// Studio cyclorama + softboxes + negative-fill flags
vec3 sampleStudioSky(vec3 rd, LightRig rig) {
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;
    vec3 zenCol = mix(vec3(0.24, 0.26, 0.29), vec3(0.26), neutral);
    vec3 horCol = mix(vec3(0.44, 0.45, 0.47), vec3(0.45), neutral);
    vec3 gndCol = mix(vec3(0.14, 0.14, 0.15), vec3(0.14), neutral);

    float h = clamp(rd.y, -1.0, 1.0);
    vec3 col = mix(horCol, zenCol, smoothstep(0.0, 0.75, max(h, 0.0)));
    col = mix(col, gndCol, smoothstep(0.0, -0.35, min(h, 0.0)));

    // Overhead diffused studio scrim softbox
    vec3 topDir = normalize(vec3(0.08, 0.96, -0.25));
    float topBox = smoothstep(0.74, 0.90, dot(rd, topDir));
    col += mix(vec3(0.95, 0.97, 1.0), vec3(0.97), neutral) * topBox * 0.85;

    // Key softbox panel (rectangular falloff aligned with keyDir)
    vec3 kUp = normalize(cross(rig.keyDir, vec3(0.0, 1.0, 0.0)));
    vec3 kSide = cross(kUp, rig.keyDir);
    float kd = dot(rd, rig.keyDir);
    if (kd > 0.0) {
        vec2 kUV = vec2(dot(rd, kUp), dot(rd, kSide)) / max(kd, 0.15);
        float boxDist = max(abs(kUV.x) - 0.34, abs(kUV.y) - 0.24);
        float keyBox = smoothstep(0.08, -0.04, boxDist);
        col += rig.keyCol * keyBox * 0.85;
    }

    // Back-left specular strip softbox (catches wet water-saturated sand sheen)
    vec3 stripDir = normalize(vec3(-0.35, 0.44, -0.82));
    vec3 sRight = normalize(cross(vec3(0.0, 1.0, 0.0), stripDir));
    vec3 sUp = cross(stripDir, sRight);
    float sd = dot(rd, stripDir);
    if (sd > 0.0) {
        vec2 sUV = vec2(dot(rd, sRight), dot(rd, sUp)) / max(sd, 0.15);
        float stripDist = max(abs(sUV.x) - 0.65, abs(sUV.y) - 0.16);
        float stripBox = smoothstep(0.09, -0.03, stripDist);
        float stripBoost = (uLightMode == 3) ? 1.55 : 0.75;
        col += mix(vec3(1.05, 1.07, 1.12), vec3(1.08), neutral) * stripBox * stripBoost;
    }

    // Negative-fill flags on side flanks for crisp specular shaping & contrast
    float negFlagL = smoothstep(0.55, 0.82, dot(rd, normalize(vec3(-0.92, 0.16, 0.34))));
    float negFlagR = smoothstep(0.62, 0.86, dot(rd, normalize(vec3(0.94, 0.12, -0.30))));
    col *= (1.0 - 0.58 * negFlagL) * (1.0 - 0.42 * negFlagR);

    return col;
}

// -----------------------------------------------------------------------------
// PBR & Granular Optical BRDF Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// Oren-Nayar diffuse reflectance for powdery matte dry & damp sand
float orenNayar(vec3 N, vec3 V, vec3 L, float rough) {
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.0);
    if (NoL <= 0.0) return 0.0;
    float s2 = rough * rough;
    float A = 1.0 - 0.5 * (s2 / (s2 + 0.33));
    float B = 0.45 * (s2 / (s2 + 0.09));
    vec3 Vp = V - N * NoV;
    vec3 Lp = L - N * NoL;
    float cosPhi = 0.0;
    float lenVL = length(Vp) * length(Lp);
    if (lenVL > 1e-4) cosPhi = max(0.0, dot(Vp, Lp) / lenVL);
    float sinAlpha = sqrt(max(0.0, 1.0 - min(NoL, NoV) * min(NoL, NoV)));
    float tanBeta = sqrt(max(0.0, 1.0 - max(NoL, NoV) * max(NoL, NoV))) / max(max(NoL, NoV), 0.05);
    return NoL * (A + B * cosPhi * sinAlpha * tanBeta);
}

vec3 evalDirectLight(
    vec3 N_base, vec3 N_film, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float roughBase, float filmWeight, float filmRough,
    float sparkleMask, vec3 N_sparkle, float shadow
) {
    float NoL = max(dot(N_base, L), 0.0);
    float NoV = max(dot(N_base, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N_base, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Diffuse: Oren-Nayar for granular sand
    float diffTerm = orenNayar(N_base, V, L, roughBase);
    vec3 F_base = F_Schlick(VoH, vec3(0.035));
    vec3 kd = (1.0 - F_base);

    // Base granular specular
    float a = max(roughBase * roughBase, 0.002);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, max(NoL, 0.001), roughBase);
    vec3 specBase = (D * G * F_base) / max(4.0 * NoV * NoL, 0.001);

    // Attenuate diffuse & base spec under thin continuous water film via Fresnel transmission
    float NoL_f = max(dot(N_film, L), 0.0);
    float NoV_f = max(dot(N_film, V), 0.001);
    float NoH_f = max(dot(N_film, H), 0.0);
    vec3 F_water = F_Schlick(VoH, vec3(0.02));

    float af = max(filmRough * filmRough, 0.0015);
    float Df = D_GGX(NoH_f, af);
    float Gf = G_Smith(NoV_f, max(NoL_f, 0.001), filmRough);
    vec3 specFilm = (Df * Gf * F_water) / max(4.0 * NoV_f * NoL_f, 0.001);

    // Dry quartz crystal micro-glints
    float NoH_s = max(dot(N_sparkle, H), 0.0);
    float glint = pow(NoH_s, 180.0) * sparkleMask * 1.65 * NoL;

    vec3 underLayer = (kd * albedo / PI) * diffTerm + specBase * NoL + vec3(glint);
    vec3 waterTrans = mix(vec3(1.0), 1.0 - F_water, filmWeight);
    vec3 total = underLayer * waterTrans + specFilm * NoL_f * filmWeight;

    return total * lightCol * shadow;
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
// Sand Material & Capillary Fringe Physics
// -----------------------------------------------------------------------------
void evalSandMaterial(
    vec3 p, vec3 N_geom,
    out vec3 outAlbedo, out vec3 outNBase, out vec3 outNFilm,
    out float outRoughBase, out float outFilmWeight, out float outFilmRough,
    out float outSparkle, out vec3 outNSparkle
) {
    float wt = getWaterTableY();
    float capVar = capillaryOffset(p.xz);

    // Detect whether we are on the sculpted top surface or cutaway vertical walls
    float topMask = smoothstep(0.35, 0.72, N_geom.y);
    float sideMask = 1.0 - topMask;

    // Sedimentary beach laminations visible on cutaway cross-section walls
    float strataWarp = fbm2(p.xz * 1.4 + vec2(0.8, -1.3)) * 0.045;
    float strataCoord = (p.y - 0.18 * (p.x / BLOCK_HALF.x) + strataWarp) * 28.0;
    float strataBand = sin(strataCoord) * 0.5 + 0.5;
    float heavyMineralBand = smoothstep(0.78, 0.96, sin(strataCoord * 0.62 + 1.4) * 0.5 + 0.5);
    // Fine-grained laminae wick capillary water slightly higher (Jurin's law)
    float strataWick = heavyMineralBand * 0.022 * sideMask;

    // Height above phreatic water table (with organic capillary-front variation)
    float hAboveWT = p.y - (wt + capVar + strataWick);

    // Physical moisture regimes:
    // 1) Pooled/saturated water-film zone: pores 100% water-filled, mirror-gloss film
    float filmWeight = 1.0 - smoothstep(-0.008, 0.052, hAboveWT);
    // On vertical cutaway walls, water doesn't pool as a mirror sheet, only a damp sheen at the base
    filmWeight *= mix(0.28, 1.0, topMask);

    // 2) Capillary fringe moisture saturation (darkens albedo well above the glossy film!)
    //    Glossy zone: hAboveWT < 0.05  -> moisture ~ 1.0, filmWeight ~ 1.0
    //    Damp matte fringe: 0.05..0.19 -> moisture ~ 0.95..0.35, filmWeight ~ 0.0
    //    Dry quartz crest: hAboveWT > 0.21 -> moisture ~ 0.0, filmWeight = 0.0
    float moisture = 1.0 - smoothstep(0.075, 0.215, hAboveWT);
    // Subtle capillary edge feathering from grain clusters
    float microWick = (vnoise3(p * 34.0) - 0.5) * 0.032;
    moisture = clamp(1.0 - smoothstep(0.065, 0.210, hAboveWT + microWick), 0.0, 1.0);

    // 3D Multi-scale packed sand grains (crisp at both hero and 2.5x macro)
    float grainScale = 64.0;
    vec3 vor1 = sandVoronoi(p * grainScale);
    vec3 vor2 = sandVoronoi(p * (grainScale * 1.85) + vec3(11.3, 4.7, -8.2));
    float grainId = vor1.z;
    float grainEdge = smoothstep(0.0, 0.26, vor1.y);
    float grainDome = clamp(1.0 - vor1.x * 1.18, 0.0, 1.0);

    // Mineral composition of coastal beach sand
    vec3 quartzPale  = vec3(0.76, 0.69, 0.56);
    vec3 quartzClear = vec3(0.83, 0.78, 0.67);
    vec3 feldspar    = vec3(0.68, 0.57, 0.44);
    vec3 shellIvory  = vec3(0.86, 0.82, 0.74);
    vec3 darkMafic   = vec3(0.24, 0.21, 0.19);

    vec3 dryGrainCol = mix(quartzPale, quartzClear, smoothstep(0.15, 0.72, grainId));
    dryGrainCol = mix(dryGrainCol, feldspar, smoothstep(0.62, 0.78, grainId) * 0.8);
    dryGrainCol = mix(dryGrainCol, shellIvory, smoothstep(0.82, 0.91, grainId) * 0.85);
    dryGrainCol = mix(dryGrainCol, darkMafic, smoothstep(0.935, 0.975, grainId));

    // Macro beach color variation + cutaway sedimentary bands
    float macroVar = fbm2(p.xz * 2.6 + vec2(-1.4, 2.3));
    dryGrainCol *= mix(0.93, 1.06, macroVar);
    // Subtle inter-grain pore darkening
    dryGrainCol *= mix(0.84, 1.03, grainEdge);
    // Cutaway sedimentary stratification
    vec3 strataTint = mix(vec3(1.0), vec3(0.76, 0.71, 0.64), heavyMineralBand * 0.55);
    strataTint *= mix(0.95, 1.04, strataBand);
    dryGrainCol *= mix(vec3(1.0), strataTint, sideMask * 0.85);

    // Physical optical darkening by water (total internal reflection in pore water films)
    // Saturated/damp sand drops significantly in diffuse reflectance & increases chroma
    vec3 wetGrainCol = pow(max(dryGrainCol, vec3(0.01)), vec3(1.52)) * 0.36;
    // Slight extra darkening in fully flooded pores right at the shoreline
    vec3 satGrainCol = wetGrainCol * 0.82;
    vec3 albedo = mix(dryGrainCol, wetGrainCol, moisture);
    albedo = mix(albedo, satGrainCol, filmWeight * 0.75);

    // Pure neutral grayscale override for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(albedo, vec3(0.2126, 0.7152, 0.0722));
        albedo = vec3(lum);
    }

    // Build tangent basis around N_geom for crisp grain normal perturbation
    vec3 upRef = abs(N_geom.y) < 0.95 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 T = normalize(cross(upRef, N_geom));
    vec3 B = cross(N_geom, T);

    // Analytic-style finite-difference grain normal
    vec3 gRand = hash33(floor(p * grainScale) + vec3(grainId * 13.7)) * 2.0 - 1.0;
    vec3 gRand2 = hash33(floor(p * (grainScale * 1.85)) + vec3(vor2.z * 7.1)) * 2.0 - 1.0;
    // Damp capillary fringe is slightly clumpier; dry sand is fine crisp grains; saturated is leveled by water
    float bumpAmp = mix(0.26, 0.34, moisture * (1.0 - filmWeight));
    bumpAmp *= mix(1.0, 0.32, filmWeight);
    bumpAmp *= mix(0.75, 1.0, topMask);

    vec3 grainPerturb = (T * (gRand.x * 0.75 + gRand2.x * 0.35) +
                         B * (gRand.y * 0.75 + gRand2.y * 0.35)) * bumpAmp * (0.45 + 0.55 * grainDome);
    vec3 N_base = normalize(N_geom + grainPerturb);

    // Smooth water-film normal: bridges across grain pores, keeping only gentle macro slope + capillary meniscus
    float pooledMask = 1.0 - smoothstep(-0.018, 0.012, p.y - (wt - 0.012));
    vec3 N_waterUp = vec3(0.0, 1.0, 0.0);
    // Subtle capillary micro-ripple on water film
    vec2 wRip = vec2(
        cos(p.x * 22.0 + p.z * 7.0 - uTime * 1.2),
        sin(p.z * 19.0 - p.x * 9.0 + uTime * 0.8)
    ) * 0.008;
    vec3 N_filmTarget = normalize(mix(N_geom, N_waterUp, pooledMask * 0.75 * topMask) + vec3(wRip.x, 0.0, wRip.y) * pooledMask);
    // Thin water film still telegraphs faintest grain dimpling at the transition boundary
    vec3 N_film = normalize(mix(N_base, N_filmTarget, clamp(filmWeight * 0.92 + 0.08, 0.0, 1.0)));

    // Roughness profile:
    // - Dry quartz sand: matte powdery 0.88
    // - Damp capillary fringe: velvety matte dark 0.76 (NO mirror sheen!)
    // - Saturated water film: mirror gloss 0.035..0.11
    float roughBase = mix(0.89, 0.74, moisture);
    roughBase = mix(roughBase, 0.42, filmWeight);
    float filmRough = mix(0.16, 0.032, smoothstep(0.15, 0.92, filmWeight));
    filmRough = mix(filmRough, 0.022, pooledMask * topMask);

    // Dry quartz crystal facet glints (only on dry sand, suppressed by moisture)
    float dryMask = (1.0 - moisture) * topMask;
    float facetSel = smoothstep(0.68, 0.92, hash13(floor(p * grainScale) + vec3(4.1, 9.2, 2.7)));
    vec3 N_sparkle = normalize(N_geom + (T * gRand.x + B * gRand.y) * 0.65);

    outAlbedo     = albedo;
    outNBase      = N_base;
    outNFilm      = N_film;
    outRoughBase  = roughBase;
    outFilmWeight = filmWeight;
    outFilmRough  = filmRough;
    outSparkle    = dryMask * facetSel * 0.55;
    outNSparkle   = N_sparkle;
}

// -----------------------------------------------------------------------------
// Studio Bench Shading (Grounded specimen pedestal/surface at y = 0)
// -----------------------------------------------------------------------------
vec3 shadeBench(vec3 p, vec3 V, LightRig rig) {
    vec3 N = vec3(0.0, 1.0, 0.0);
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;

    // Subtle matte architectural stone/linen bench micro-texture
    float grain = (fbm2(p.xz * 4.5) - 0.5) * 0.035 + (vnoise2(p.xz * 38.0) - 0.5) * 0.015;
    vec3 benchCol = mix(vec3(0.46, 0.45, 0.43), vec3(0.45), neutral) + grain;

    // Subtle damp capillary halo on the bench right beside the wet left edge of the specimen
    float dPlan = sdRoundBox2D(p.xz, BLOCK_HALF.xz, 0.022);
    float wetSide = smoothstep(0.35, -0.85, p.x);
    float benchDamp = (1.0 - smoothstep(0.0, 0.16 + 0.12 * clamp(uOpen, 0.0, 1.0), dPlan)) * wetSide;
    benchCol *= mix(1.0, 0.72, benchDamp * 0.65);

    // Soft radial vignette on infinite bench so it blends into studio cyclorama
    float distFade = smoothstep(2.2, 11.0, length(p.xz));

    float ao = calcAO(p, N);
    float shKey  = calcSoftShadow(p + N * 0.014, rig.keyDir, 6.0, 9.0);
    float shFill = calcSoftShadow(p + N * 0.014, rig.fillDir, 5.0, 5.0);

    float rough = mix(0.78, 0.34, benchDamp * 0.6);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N, N, V, rig.keyDir,  rig.keyCol,  benchCol, rough, 0.0, 0.1, 0.0, N, shKey);
    col += evalDirectLight(N, N, V, rig.fillDir, rig.fillCol, benchCol, rough, 0.0, 0.1, 0.0, N, mix(0.35, 1.0, shFill));
    col += evalDirectLight(N, N, V, rig.rimDir,  rig.rimCol,  benchCol, rough, 0.0, 0.1, 0.0, N, 1.0) * 0.45;

    // Ambient studio dome bounce
    vec3 envDiff = sampleStudioSky(N, rig);
    vec3 R = reflect(-V, N);
    vec3 envSpec = sampleStudioSky(R, rig);
    float NoV = max(dot(N, V), 0.001);
    vec3 F = F_Schlick(NoV, vec3(0.03));

    col += (benchCol / PI) * envDiff * ao * 0.85;
    col += envSpec * F * (1.0 - rough * 0.75) * ao * 0.35;

    // Blend distant bench cleanly into studio horizon
    vec3 bgCol = sampleStudioSky(normalize(vec3(p.x, 0.08, p.z)), rig);
    col = mix(col, bgCol, distFade * 0.85);
    return col;
}

// -----------------------------------------------------------------------------
// Hero Sand Block Shading
// -----------------------------------------------------------------------------
vec3 shadeHero(vec3 p, vec3 N_geom, vec3 V, LightRig rig) {
    vec3 albedo, N_base, N_film, N_sparkle;
    float roughBase, filmWeight, filmRough, sparkle;
    evalSandMaterial(
        p, N_geom,
        albedo, N_base, N_film,
        roughBase, filmWeight, filmRough,
        sparkle, N_sparkle
    );

    float ao = calcAO(p, N_geom);
    // Rule 3: bias p + N * 0.014, hero-only soft shadow
    float shKey  = calcSoftShadow(p + N_geom * 0.014, rig.keyDir,  5.5, 12.0);
    float shFill = calcSoftShadow(p + N_geom * 0.014, rig.fillDir, 4.5, 6.0);
    float shRim  = calcSoftShadow(p + N_geom * 0.014, rig.rimDir,  5.0, 8.0);

    vec3 col = vec3(0.0);
    col += evalDirectLight(N_base, N_film, V, rig.keyDir,  rig.keyCol,  albedo, roughBase, filmWeight, filmRough, sparkle, N_sparkle, shKey);
    col += evalDirectLight(N_base, N_film, V, rig.fillDir, rig.fillCol, albedo, roughBase, filmWeight, filmRough, sparkle, N_sparkle, mix(0.4, 1.0, shFill));
    col += evalDirectLight(N_base, N_film, V, rig.rimDir,  rig.rimCol,  albedo, roughBase, filmWeight, filmRough, sparkle, N_sparkle, shRim);

    // Diffuse IBL from studio sky + warm bench bounce on lower cutaway sides
    vec3 envDiff = sampleStudioSky(N_base, rig);
    vec3 benchBounce = mix(vec3(0.26, 0.25, 0.23), vec3(0.25), (uLightMode == 1) ? 1.0 : 0.0);
    float bounceMask = clamp(0.5 - 0.5 * N_geom.y, 0.0, 1.0) * smoothstep(0.85, 0.0, p.y);
    vec3 irr = mix(envDiff, benchBounce, bounceMask * 0.45);

    // Specular IBL: crisp studio softbox reflection on wet water film, soft sheen on damp/dry
    vec3 R_film = reflect(-V, N_film);
    vec3 envSpecSharp = sampleStudioSky(R_film, rig);
    vec3 envSpecSoft  = sampleStudioSky(normalize(mix(R_film, N_base, roughBase * 0.85)), rig);

    float NoV_b = max(dot(N_base, V), 0.001);
    float NoV_f = max(dot(N_film, V), 0.001);
    vec3 F_b = F_Schlick(NoV_b, vec3(0.035));
    vec3 F_f = F_Schlick(NoV_f, vec3(0.02));

    vec3 waterTrans = mix(vec3(1.0), 1.0 - F_f, filmWeight);
    vec3 ambDiff = (albedo / PI) * irr * ao * 0.92 * waterTrans;
    vec3 ambSpecBase = envSpecSoft * F_b * (1.0 - roughBase * 0.78) * ao * 0.35 * waterTrans;
    // Glossy water-film reflection of overhead & strip softboxes
    vec3 ambSpecFilm = envSpecSharp * F_f * filmWeight * (1.0 - filmRough * 1.4) * mix(0.55, 1.0, ao) * 1.35;

    col += ambDiff + ambSpecBase + ambSpecFilm;
    return col;
}

// -----------------------------------------------------------------------------
// Raymarching & Camera
// -----------------------------------------------------------------------------
void setupCamera(out vec3 ro, out vec3 ta, out float fl) {
    float wt = getWaterTableY();
    if (uCamMode == 1) {
        // ~2.5x macro focused directly on the capillary transition zone
        float openVal = clamp(uOpen, 0.0, 1.0);
        float focusX = mix(-0.62, 0.58, openVal);
        float focusY = clamp(wt + 0.07, 0.25, 0.86);
        ta = vec3(focusX, focusY, 0.14);
        ro = ta + vec3(-0.18, 0.62, 1.24);
        fl = 2.65;
    } else {
        // Hero 3/4 museum specimen framing
        ta = vec3(0.0, 0.34, 0.0);
        ro = vec3(-0.65, 2.35, 4.95);
        fl = 2.05;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float fl;
    setupCamera(ro, ta, fl);

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    LightRig rig = getLightRig();

    // Raymarch scene
    float t = 0.0;
    float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0006) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = sdHero(p);
        // Rule 2: explicit bench classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, -rd, rig);
        } else {
            vec3 N = calcNormal(p);
            col = shadeHero(p, N, -rd, rig);
        }
    } else {
        col = sampleStudioSky(rd, rig);
    }

    // Subtle studio vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.08);
    col *= mix(0.90, 1.0, vig);

    // Exposure, ACES Filmic tone mapping, sRGB gamma
    col *= rig.exposure;
    col = acesToneMap(col);
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
