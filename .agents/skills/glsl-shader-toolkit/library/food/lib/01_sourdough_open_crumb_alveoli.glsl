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
// 01_sourdough_open_crumb_alveoli.glsl
// Artisan Sourdough Boule Half-Loaf: Maillard Blistered Crust, Flour-Dusted
// Scoring Ear (Grigne), and Gelatinized Open-Crumb 3D Voronoi Alveoli Network
// ============================================================================

const float PI = 3.14159265359;
const float MAX_DIST = 14.0;
const float SURF_EPS = 0.00055;

// ----------------------------------------------------------------------------
// Hash & Procedural Noise
// ----------------------------------------------------------------------------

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

float vnoise(vec3 p) {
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
    const mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 3; i++) {
        v += a * vnoise(p);
        p = m * p * 2.03 + vec3(13.1, 7.7, 5.3);
        a *= 0.5;
    }
    return v;
}

float fbm4(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    const mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = m * p * 2.02 + vec3(9.2, 5.4, 11.7);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi returning vec3(F1, F2, cellId)
vec3 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 cell = n + g;
                vec3 o = hash33(cell);
                // Keep jitter nicely centered for natural organic bubbles
                o = 0.12 + 0.76 * o;
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                    id = hash13(cell + 17.3);
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    return vec3(sqrt(max(md1, 0.0)), sqrt(max(md2, 0.0)), id);
}

// Fast 3D Voronoi F1 only (for crust blisters)
float voronoiBlister(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float md = 8.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = 0.15 + 0.70 * hash33(n + g);
                vec3 r = g + o - f;
                md = min(md, dot(r, r));
            }
        }
    }
    return sqrt(max(md, 0.0));
}

// Smooth boolean operators
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// ----------------------------------------------------------------------------
// Loaf Macro Geometry & Alveoli SDF (Distance-Only for Fast Raymarching)
// ----------------------------------------------------------------------------

// Curved scoring slash coordinate on upper dome
float slashCoord(vec3 p) {
    float curve = 0.10 * sin(p.z * 2.6 + 0.3) - 0.06 * p.z;
    return (p.x - 0.08) + curve;
}

// Outer boule shell before vertical slice and alveoli carving
float loafOuterShell(vec3 p, out float earMask, out float grigneMask) {
    // Organic fermentation asymmetry warp
    vec3 q = p - vec3(0.0, 0.05, -0.22);
    float w1 = sin(q.x * 2.9 + q.z * 1.7) * 0.018;
    float w2 = cos(q.z * 3.1 - q.x * 2.1) * 0.014;
    q.x += w2;
    q.z += w1;

    // Slight hearth-belly profile: wider near base-mid, domed on top
    float yNorm = clamp(p.y / 0.56, 0.0, 1.0);
    float belly = 1.0 + 0.07 * sin(yNorm * PI) - 0.05 * yNorm * yNorm;
    vec3 rad = vec3(0.86 * belly, 0.53, 0.76 * belly);

    // Ellipsoid approximate SDF
    vec3 rp = q / rad;
    float k0 = length(rp);
    float k1 = length(rp / rad);
    float dDome = (k0 * (k0 - 1.0)) / max(k1, 1e-5);

    // Flat hearth-baked bottom at y = 0.0 with natural rounded lower tuck
    float dBottom = -p.y;
    float dBase = smax(dDome, dBottom, 0.045);

    // Artisan scoring ear (grigne) along top dome
    float sc = slashCoord(p);
    float topMask = smoothstep(0.24, 0.44, p.y) * smoothstep(0.75, 0.25, abs(p.z + 0.12));

    // Raised curled ear lip on the positive side of the slash
    float earRidge = exp(-pow((sc - 0.055) / 0.075, 2.0)) * smoothstep(-0.02, 0.04, sc);
    // Recessed expanded grigne valley on the negative side
    float grigneValley = exp(-pow((sc + 0.085) / 0.11, 2.0)) * smoothstep(0.03, -0.04, sc);

    earMask = earRidge * topMask;
    grigneMask = grigneValley * topMask;

    // Sculpt ear lift + slight overhang curl and grigne recess
    float earLift = 0.068 * earMask - 0.026 * grigneMask;
    float d = dBase - earLift;

    // Subtle oven-spring crust undulation (only when near surface)
    if (d < 0.09) {
        float macroCrust = (fbm3(p * 4.2 + vec3(1.3, 0.0, 2.7)) - 0.5) * 0.018;
        d += macroCrust * smoothstep(0.02, 0.14, p.y);
    }

    return d;
}

// Cut face plane (slightly undulating bread-knife slice facing +Z)
float cutPlaneSDF(vec3 p) {
    float knifeWave = 0.0045 * sin(p.x * 13.0 + p.y * 4.5)
                    + 0.0022 * sin(p.y * 28.0 - p.x * 7.0);
    return (p.z - 0.175) + knifeWave;
}

// Multi-scale 3D Voronoi open-crumb alveoli carving SDF
// Returns positive inside air cavities, negative inside solid gluten walls
float evalAlveoliCavity(vec3 p, float openAmt, out float macroWall, out float microCell) {
    // Organic oven-spring stretch: alveoli elongate slightly upward & outward
    vec3 ap = p;
    vec3 warp = vec3(
        fbm3(p * 3.8 + vec3(1.7, 3.1, 0.5)) - 0.5,
        fbm3(p * 3.8 + vec3(6.3, 1.2, 4.9)) - 0.5,
        fbm3(p * 3.8 + vec3(2.9, 5.7, 8.1)) - 0.5
    );
    ap += warp * mix(0.045, 0.078, openAmt);

    // Slight radial-vertical rise deformation typical of fermented boules
    vec3 p1 = vec3(ap.x * 0.92, ap.y * 0.78, ap.z * 1.05);
    float freq1 = mix(11.8, 5.8, openAmt);
    vec3 v1 = voronoi3D(p1 * freq1 + vec3(2.4, 1.1, 3.7));
    float edge1 = v1.y - v1.x; // Distance to Voronoi cell wall (gluten septum)

    // Per-cell open probability & wall thickness
    // Higher uOpen -> thinner elastic walls & more wild open caverns
    float cellProb = v1.z;
    float isBigPocket = smoothstep(mix(0.68, 0.12, openAmt), mix(0.92, 0.36, openAmt), cellProb);
    float wall1 = mix(0.32, 0.078, openAmt) - 0.045 * isBigPocket * openAmt;
    wall1 = max(wall1, 0.055);

    // Round the polygonal corners slightly using F1 (Plateau border meniscus)
    float roundedEdge1 = edge1 - 0.10 * (v1.x * v1.x);
    // Air cavity distance: > 0 inside bubble air, < 0 inside gluten wall
    float cav1 = (roundedEdge1 - wall1) / freq1;
    // Suppress non-open cells gently when uOpen is low
    cav1 -= (1.0 - isBigPocket) * mix(0.024, 0.004, openAmt);

    // Secondary medium alveoli nested in thicker gluten bridges
    vec3 p2 = vec3(ap.x * 1.05, ap.y * 0.90, ap.z * 1.08);
    float freq2 = mix(22.0, 15.5, openAmt);
    vec3 v2 = voronoi3D(p2 * freq2 + vec3(9.1, 4.3, 6.2));
    float edge2 = v2.y - v2.x;
    float wall2 = mix(0.24, 0.13, openAmt);
    float cav2 = (edge2 - wall2) / freq2;

    // Combine primary & secondary air cavities smoothly (union of air = smax of cavity SDF)
    float cav = smax(cav1, cav2, 0.007);

    // Fine spongy micro-vesicles on the gluten walls (gyroid + high-freq noise)
    vec3 gp = p * 52.0;
    float gyr = dot(sin(gp), cos(gp.yzx));
    float microPore = (gyr - 0.55) * 0.0022;
    cav = smax(cav, microPore, 0.003);

    macroWall = edge1;
    microCell = edge2;
    return cav;
}

// Loaf-only SDF (used by both map() and shadow marching so bench never self-shadows)
float mapLoaf(vec3 p) {
    // Safe bounding sphere strictly enclosing the loaf (max half-extent ~0.95)
    vec3 bCenter = vec3(0.0, 0.25, -0.22);
    float dBound = length(p - bCenter) - 1.06;
    if (dBound > 0.15) {
        return dBound;
    }

    float earMask, grigneMask;
    float dOuter = loafOuterShell(p, earMask, grigneMask);

    // Outer crust fermentation blisters (only near outer crust surface)
    if (abs(dOuter) < 0.045 && p.z < 0.19) {
        float blisterMask = smoothstep(0.03, 0.14, p.y) * (1.0 - 0.75 * grigneMask);
        float vb = voronoiBlister(p * 26.0 + vec3(3.1, 1.7, 5.4));
        // Small domed blisters
        float blister = smoothstep(0.42, 0.08, vb) * 0.0042 * blisterMask;
        dOuter -= blister;
    }

    float dCut = cutPlaneSDF(p);
    // Crisp sliced loaf silhouette
    float dLoaf = smax(dOuter, dCut, 0.006);

    // Carve 3D open-crumb alveoli only inside the interior near/behind the cut face
    // Crust thickness collar stays solid around the outer shell
    float crustThickness = mix(0.034, 0.024, smoothstep(0.05, 0.35, p.y));
    float crustRim = -dOuter - crustThickness;

    if (dLoaf < 0.045 && crustRim > -0.015 && p.z > -0.18) {
        float openAmt = clamp(uOpen, 0.0, 1.0);
        float macroWall, microCell;
        float dCav = evalAlveoliCavity(p, openAmt, macroWall, microCell);

        // Smoothly taper alveoli carving to zero inside the solid outer crust collar
        float crumbMask = smoothstep(-0.004, 0.022, crustRim);
        // Limit cavity carving depth slightly so loaf back remains structurally solid
        float depthFade = smoothstep(-0.16, 0.04, p.z);
        float maskedCav = mix(-0.04, dCav, crumbMask * depthFade);

        // Intersect solid loaf with solid gluten walls (smax carves cavities)
        dLoaf = smax(dLoaf, maskedCav, 0.0055);
    }

    return dLoaf;
}

// Complete scene distance function (fast, distance-only)
float map(vec3 p) {
    return min(p.y, mapLoaf(p));
}

// ----------------------------------------------------------------------------
// Normals, Soft Shadows & Multi-Scale Ambient Occlusion
// ----------------------------------------------------------------------------

// Unit-sign tetrahedral normal (exact scale, never multiplies by e twice)
vec3 calcNormal(vec3 p, float e) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Smooth triangulated soft shadow against loaf only (zero bench self-shadowing or rings)
float calcSoftShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float res = 1.0;
    float t = mint;
    float ph = 1e10;
    for (int i = 0; i < 48; i++) {
        float h = mapLoaf(ro + rd * t);
        if (h < 0.0004) return 0.0;
        float y = h * h / max(2.0 * ph, 1e-6);
        float d = sqrt(max(h * h - y * y, 0.0));
        res = min(res, k * d / max(0.0001, t - y));
        ph = h;
        t += clamp(h * 0.85, 0.012, 0.18);
        if (t > maxt) break;
    }
    res = clamp(res, 0.0, 1.0);
    return res * res * (3.0 - 2.0 * res);
}

// Smooth analytical contact occlusion for the loaf resting on the studio bench
float benchContactShadow(vec3 p) {
    // Approximate loaf footprint on y = 0
    vec2 q = p.xz - vec2(0.0, -0.22);
    // Elliptical footprint cut at z = 0.175
    float dEll = (length(q / vec2(0.84, 0.74)) - 1.0) * 0.78;
    float dCut = p.z - 0.175;
    float dFoot = smax(dEll, dCut, 0.05);
    // Smooth wide ambient contact + tight crevice contact
    float tight = 1.0 - 0.62 * exp(-max(dFoot, 0.0) * 18.0);
    float broad = 1.0 - 0.28 * exp(-max(dFoot, 0.0) * 3.8);
    return clamp(tight * broad, 0.18, 1.0);
}

// Multi-scale SDF Ambient Occlusion (essential for deep alveoli pockets)
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 6; i++) {
        float h = 0.007 + 0.026 * float(i * i) * 0.35;
        float d = map(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.06, 1.0);
}

// Subsurface thickness / translucency along light direction
float calcSSS(vec3 p, vec3 n, vec3 l) {
    float sss = 0.0;
    float t1 = map(p + l * 0.028 + n * 0.008);
    float t2 = map(p + l * 0.072 + n * 0.012);
    float t3 = map(p + l * 0.140 + n * 0.016);
    sss += clamp(0.028 - max(-t1, 0.0), 0.0, 0.028) / 0.028 * 0.45;
    sss += clamp(0.072 - max(-t2, 0.0), 0.0, 0.072) / 0.072 * 0.35;
    sss += clamp(0.140 - max(-t3, 0.0), 0.0, 0.140) / 0.140 * 0.20;
    return clamp(sss, 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Studio Environment, Softboxes & Negative-Fill Flags
// ----------------------------------------------------------------------------

// Procedural studio cyclorama + finite-distance softboxes & dark negative-fill flags
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    // Base studio room gradient (warm neutral mid-dark slate cyclorama)
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 floorBounce = vec3(0.07, 0.065, 0.062);
    vec3 horizon = vec3(0.16, 0.152, 0.145);
    vec3 ceiling = vec3(0.10, 0.105, 0.115);

    vec3 col = mix(floorBounce, horizon, smoothstep(0.18, 0.52, up));
    col = mix(col, ceiling, smoothstep(0.52, 0.92, up));

    if (lightMode == 1) {
        // Neutral grayscale studio
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }

    // Overhead rectangular softbox (finite distance projection on y = 2.4)
    if (rd.y > 0.05) {
        vec2 sbPos = rd.xz / max(rd.y, 0.05) * 2.4;
        vec2 sbBox = abs(sbPos - vec2(-0.35, 0.35)) - vec2(1.15, 0.85);
        float sbMask = 1.0 - smoothstep(0.0, 0.22, max(sbBox.x, sbBox.y));
        vec3 sbCol = (lightMode == 1) ? vec3(1.15) : vec3(1.20, 1.15, 1.08);
        float sbStrength = (lightMode == 2) ? 0.28 : ((lightMode == 3) ? 0.35 : 0.85);
        col += sbCol * sbMask * sbStrength;
    }

    // Key side softbox (left-front-upper)
    vec3 keyDir = (lightMode == 2) ? normalize(vec3(-0.92, 0.24, 0.30))
                : (lightMode == 3) ? normalize(vec3(-0.22, 0.52, -0.82))
                : normalize(vec3(-0.68, 0.58, 0.44));
    float keyAng = dot(rd, keyDir);
    float keyBox = smoothstep(0.86, 0.96, keyAng);
    vec3 keyCol = (lightMode == 1) ? vec3(1.4)
                : (lightMode == 3) ? vec3(1.9, 1.35, 0.85)
                : vec3(1.55, 1.42, 1.24);
    col += keyCol * keyBox * 1.15;

    // Rim strip light (back-right-upper)
    vec3 rimDir = normalize(vec3(0.62, 0.52, -0.58));
    float rimStrip = smoothstep(0.90, 0.975, dot(rd, rimDir));
    vec3 rimCol = (lightMode == 1) ? vec3(0.95) : vec3(1.10, 0.92, 0.72);
    col += rimCol * rimStrip * ((lightMode == 3) ? 1.1 : 0.55);

    // Dark negative-fill flag on right-front to carve crisp specular edges
    vec3 flagDir = normalize(vec3(0.84, 0.12, 0.52));
    float negFlag = smoothstep(0.72, 0.90, dot(rd, flagDir));
    col *= (1.0 - 0.68 * negFlag);

    return col;
}

// ----------------------------------------------------------------------------
// PBR / Microfacet Helpers
// ----------------------------------------------------------------------------

float D_GGX(float NoH, float roughness) {
    float a = roughness * roughness;
    float a2 = a * a;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * denom * denom, 1e-6);
}

float G_Smith(float NoV, float NoL, float roughness) {
    float k = (roughness + 1.0);
    k = (k * k) / 8.0;
    float g1 = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float g2 = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return g1 * g2;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    float f = pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

vec3 evalDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float roughness, vec3 F0,
    float coatWeight, float coatRough,
    vec3 sssCol, float sssAmount
) {
    float NoL_raw = dot(N, L);
    float NoL = max(NoL_raw, 0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L + 1e-6);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Diffuse
    vec3 F = F_Schlick(VoH, F0);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    // Base specular
    float D = D_GGX(NoH, roughness);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);

    // Secondary gelatinized clearcoat sheen (for moist open-crumb alveoli walls)
    vec3 coat = vec3(0.0);
    if (coatWeight > 0.001) {
        float Dc = D_GGX(NoH, coatRough);
        float Gc = G_Smith(NoV, NoL, coatRough);
        vec3 Fc = F_Schlick(VoH, vec3(0.045));
        coat = coatWeight * (Dc * Gc * Fc) / max(4.0 * NoV * NoL, 1e-4);
    }

    // Wrap + forward subsurface scattering for thin gluten membranes
    float wrapDiff = max(0.0, (NoL_raw + 0.55) / 1.55);
    float backScatter = pow(clamp(dot(V, -L + N * 0.45), 0.0, 1.0), 2.5);
    vec3 sss = sssCol * sssAmount * (0.45 * wrapDiff + 0.85 * backScatter);

    return (diff + spec + coat) * lightCol * NoL + sss * lightCol;
}

// ACES Filmic Tone Mapping
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, 1e-5), 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Surface Material Evaluation (Called Once at Hit Point)
// ----------------------------------------------------------------------------

struct SurfaceMat {
    vec3 albedo;
    float roughness;
    vec3 F0;
    float coatWeight;
    float coatRough;
    vec3 sssCol;
    float sssAmount;
    vec3 bumpN;
};

SurfaceMat evalMaterial(vec3 p, vec3 N, bool isBench) {
    SurfaceMat m;
    m.F0 = vec3(0.035);
    m.coatWeight = 0.0;
    m.coatRough = 0.22;
    m.sssCol = vec3(0.0);
    m.sssAmount = 0.0;
    m.bumpN = N;

    if (isBench) {
        // Dark honed slate / matte studio butcher-stone bench
        // Fade high-frequency surface detail smoothly with distance to prevent horizon aliasing
        float radialDist = length(p.xz);
        float detailFade = 1.0 - smoothstep(1.4, 3.8, radialDist);
        float grain = mix(0.45, fbm4(vec3(p.xz * 7.5, 1.2)), detailFade);
        float fine = mix(0.5, vnoise(vec3(p.xz * 48.0, 3.7)), detailFade * detailFade);
        vec3 slateA = vec3(0.135, 0.130, 0.126);
        vec3 slateB = vec3(0.185, 0.178, 0.172);
        vec3 col = mix(slateA, slateB, grain * 0.75 + fine * 0.25);

        // Subtle dusted artisan flour scatter strictly localized near the loaf base
        vec2 fp = p.xz - vec2(0.04, 0.06);
        float nearLoaf = exp(-dot(fp, fp) * 2.1) * detailFade;
        float flourPatch = smoothstep(0.56, 0.82, fbm4(vec3(p.xz * 5.2 + 2.1, 0.4)));
        float flourSpeck = smoothstep(0.74, 0.90, vnoise(vec3(p.xz * 42.0, 5.1)));
        float flour = clamp((flourPatch * 0.45 + flourSpeck * 0.55) * nearLoaf * 0.50, 0.0, 0.52);

        col = mix(col, vec3(0.76, 0.72, 0.66), flour);
        m.albedo = col;
        m.roughness = mix(0.62 + 0.14 * grain, 0.92, flour);
        m.F0 = vec3(0.032);
        return m;
    }

    // Evaluate loaf anatomical fields
    float earMask, grigneMask;
    float dOuter = loafOuterShell(p, earMask, grigneMask);
    float dCut = cutPlaneSDF(p);

    // Identify cut face + interior alveoli vs outer crust
    float crustThickness = mix(0.034, 0.024, smoothstep(0.05, 0.35, p.y));
    float crustRim = -dOuter; // 0 at outer crust surface, positive moving inward
    float isCutRegion = smoothstep(-0.012, 0.004, p.z - 0.165) * smoothstep(0.002, 0.014, crustRim);
    // Also any deeply carved alveoli behind the cut plane belongs to crumb!
    float isInteriorAlveoli = smoothstep(0.018, 0.036, crustRim) * smoothstep(-0.18, 0.12, p.z);
    float crumbFactor = clamp(max(isCutRegion, isInteriorAlveoli), 0.0, 1.0);

    // --- 1. OUTER MAILLARD CRUST ---
    float crustNoise = fbm4(p * 6.5 + vec3(2.1, 0.7, 4.3));
    float fineCrust = vnoise(p * 34.0);
    float vb = voronoiBlister(p * 26.0 + vec3(3.1, 1.7, 5.4));
    float blisterPeak = smoothstep(0.36, 0.06, vb);

    // Rich Maillard browning gradient: golden-chestnut base -> deep mahogany dome -> dark roasted ear
    vec3 hearthBrown = vec3(0.28, 0.14, 0.065);
    vec3 maillardMid = vec3(0.38, 0.165, 0.062);
    vec3 maillardDark = vec3(0.16, 0.058, 0.022);
    vec3 earChar = vec3(0.055, 0.024, 0.012);
    vec3 grigneGold = vec3(0.68, 0.44, 0.20);

    float heightFactor = smoothstep(0.02, 0.48, p.y);
    vec3 crustCol = mix(hearthBrown, maillardMid, smoothstep(0.0, 0.45, heightFactor));
    crustCol = mix(crustCol, maillardDark, smoothstep(0.35, 0.92, heightFactor + 0.25 * crustNoise));
    // Darker roasted blister crests
    crustCol = mix(crustCol, maillardDark * 0.72, blisterPeak * 0.55);
    // Golden-tan expanded grigne valley
    crustCol = mix(crustCol, grigneGold, smoothstep(0.18, 0.72, grigneMask) * (0.75 + 0.25 * crustNoise));
    // Crisp dark caramelized scoring ear edge
    crustCol = mix(crustCol, earChar, smoothstep(0.32, 0.85, earMask));

    // Artisan flour dusting on upper dome shoulders & tucked in crust cracks
    float topUp = smoothstep(0.20, 0.78, N.y);
    float flourNoise = fbm4(p * 5.8 + vec3(7.4, 2.2, 1.9));
    float flourCrack = smoothstep(0.45, 0.78, vnoise(p * 24.0 + 4.0));
    float flourMask = topUp * smoothstep(0.28, 0.68, flourNoise) * (1.0 - 0.88 * grigneMask);
    // Slightly less flour on the very tip of the scorched ear and blister crests
    flourMask *= (1.0 - 0.55 * smoothstep(0.45, 0.90, earMask));
    flourMask *= (1.0 - 0.35 * blisterPeak);
    flourMask = clamp(flourMask * (0.65 + 0.35 * flourCrack), 0.0, 0.88);

    vec3 flourCol = vec3(0.85, 0.81, 0.74);
    crustCol = mix(crustCol, flourCol, flourMask);

    float crustRough = mix(0.44 + 0.16 * fineCrust - 0.10 * blisterPeak, 0.92, flourMask);
    crustRough = mix(crustRough, 0.68, grigneMask * 0.7);

    // --- 2. GELATINIZED OPEN-CRUMB ALVEOLI ---
    float openAmt = clamp(uOpen, 0.0, 1.0);
    float macroWall, microCell;
    float dCav = evalAlveoliCavity(p, openAmt, macroWall, microCell);

    // Depth inside carved alveoli pockets behind the flat cut plane
    float pocketDepth = clamp((0.170 - p.z) * 5.2, 0.0, 1.0);
    // Distinguish flat knife-sliced bridges vs curved interior bubble walls
    float isBubbleWall = smoothstep(0.015, 0.14, pocketDepth);

    // Warm creamy wheat-ivory crumb transitioning to honey-amber inside deep chambers
    float crumbTex = fbm4(p * 22.0 + vec3(3.2, 5.1, 1.4));
    float fineGluten = vnoise(p * 78.0);
    vec3 crumbIvory = vec3(0.84, 0.76, 0.62);
    vec3 crumbCustard = vec3(0.74, 0.62, 0.44);
    vec3 crumbDeep = vec3(0.56, 0.41, 0.25);

    vec3 crumbCol = mix(crumbIvory, crumbCustard, 0.35 * crumbTex + 0.45 * isBubbleWall);
    crumbCol = mix(crumbCol, crumbDeep, pocketDepth * 0.58);
    // Subtle whole-grain bran flecks
    float bran = smoothstep(0.84, 0.94, vnoise(p * 95.0 + vec3(11.0, 4.0, 7.0)));
    crumbCol = mix(crumbCol, vec3(0.36, 0.24, 0.14), bran * 0.45);

    // Crisp toasted sub-crust collar right inside the dark outer skin
    float subCrust = 1.0 - smoothstep(0.008, 0.036, crustRim);
    vec3 collarCol = mix(vec3(0.24, 0.11, 0.045), vec3(0.62, 0.42, 0.22), smoothstep(0.006, 0.024, crustRim));
    crumbCol = mix(crumbCol, collarCol, subCrust * 0.85);

    // Glossy gelatinized starch sheen specifically on interior alveoli bubble walls
    float crumbRough = mix(0.60, 0.34, isBubbleWall) + 0.08 * fineGluten;
    float crumbCoat = mix(0.14, 0.72, isBubbleWall) * (1.0 - subCrust * 0.7);
    float crumbCoatRough = mix(0.28, 0.16, isBubbleWall);

    // Thin-wall subsurface scattering boost on thin gluten septa
    float thinWall = 1.0 - smoothstep(0.04, 0.28, macroWall);
    float crumbSSS = (0.35 + 0.55 * thinWall) * (1.0 - subCrust * 0.8);

    // Blend crust & crumb cleanly across the sliced rim
    m.albedo = mix(crustCol, crumbCol, crumbFactor);
    m.roughness = clamp(mix(crustRough, crumbRough, crumbFactor), 0.14, 0.96);
    m.F0 = mix(vec3(0.036), vec3(0.044), crumbFactor);
    m.coatWeight = crumbCoat * crumbFactor;
    m.coatRough = crumbCoatRough;
    m.sssCol = vec3(0.95, 0.54, 0.20);
    m.sssAmount = crumbSSS * crumbFactor;

    // Subtle micro-bump on crumb gluten fibers & crust micro-crackle
    float bScale = mix(0.025, 0.035, crumbFactor);
    float bFreq = mix(42.0, 68.0, crumbFactor);
    vec3 eps = vec3(0.002, 0.0, 0.0);
    float n0 = vnoise(p * bFreq);
    vec3 grad = vec3(
        vnoise((p + eps.xyy) * bFreq) - n0,
        vnoise((p + eps.yxy) * bFreq) - n0,
        vnoise((p + eps.yyx) * bFreq) - n0
    ) / eps.x;
    m.bumpN = normalize(N - grad * bScale * 0.004);

    return m;
}

// ----------------------------------------------------------------------------
// Raymarching & Camera
// ----------------------------------------------------------------------------

float raymarch(vec3 ro, vec3 rd, out bool hitBench) {
    float t = 0.0;
    hitBench = false;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < SURF_EPS * (1.0 + 0.35 * t)) {
            hitBench = (p.y <= mapLoaf(p) + 0.001);
            return t;
        }
        // Conservative step factor inside detailed alveoli zone
        float stepScale = (t > 0.2 && p.z > -0.3 && p.z < 0.35 && p.y < 0.65) ? 0.72 : 0.92;
        t += d * stepScale;
        if (t > MAX_DIST) break;
    }
    return -1.0;
}

void setupCamera(int camMode, out vec3 ro, out vec3 ta, out float focal) {
    float gentle = sin(uTime * 0.22) * 0.055;
    if (camMode == 1) {
        // ~2.5x macro close-up on the finest open-crumb alveoli & ear-crust collar
        ro = vec3(0.12 + gentle * 0.35, 0.30, 1.15);
        ta = vec3(-0.02, 0.25, 0.15);
        focal = 1.40;
    } else {
        // Hero 3/4 studio framing grounded on bench (fits 1:1 through 16:9 cleanly)
        ro = vec3(0.55 + gentle, 0.74, 2.55);
        ta = vec3(0.0, 0.23, -0.08);
        focal = 1.32;
    }
}

// ----------------------------------------------------------------------------
// Main Render
// ----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);

    vec3 ro, ta;
    float focal;
    setupCamera(uCamMode, ro, ta, focal);

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    bool hitBench = false;
    float t = raymarch(ro, rd, hitBench);

    vec3 col;

    if (t < 0.0) {
        // Clean studio cyclorama backdrop
        col = sampleStudioEnv(rd, uLightMode);
        // Subtle studio vignette on background only
        float vig = 1.0 - 0.16 * dot(uv, uv);
        col *= max(vig, 0.65);
    } else {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        float normEps = (uCamMode == 1) ? 0.00045 : 0.00075;
        vec3 N = hitBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p, normEps);

        SurfaceMat mat = evalMaterial(p, N, hitBench);
        N = mat.bumpN;

        // Mode 1: Neutral grayscale desaturation
        if (uLightMode == 1) {
            float lum = dot(mat.albedo, vec3(0.2126, 0.7152, 0.0722));
            mat.albedo = vec3(lum);
            mat.sssCol = vec3(0.75);
        }

        // Lighting rig per uLightMode
        vec3 keyDir, keyCol;
        vec3 fillDir, fillCol;
        vec3 rimDir, rimCol;
        float shadowK = 10.0;

        if (uLightMode == 1) {
            // Neutral grayscale studio
            keyDir  = normalize(vec3(-0.62, 0.64, 0.45));
            keyCol  = vec3(2.35);
            fillDir = normalize(vec3(0.68, 0.42, 0.58));
            fillCol = vec3(0.65);
            rimDir  = normalize(vec3(0.50, 0.55, -0.66));
            rimCol  = vec3(0.85);
        } else if (uLightMode == 2) {
            // Grazing raking light across the sliced alveoli & crust blisters
            keyDir  = normalize(vec3(-0.92, 0.24, 0.30));
            keyCol  = vec3(2.85, 2.45, 2.02);
            fillDir = normalize(vec3(0.55, 0.65, 0.52));
            fillCol = vec3(0.42, 0.44, 0.48);
            rimDir  = normalize(vec3(0.62, 0.42, -0.66));
            rimCol  = vec3(0.75, 0.64, 0.52);
            shadowK = 14.0;
        } else if (uLightMode == 3) {
            // Backlit / rim lighting driving golden subsurface glow through thin gluten walls
            keyDir  = normalize(vec3(-0.22, 0.52, -0.82));
            keyCol  = vec3(3.40, 2.40, 1.45);
            fillDir = normalize(vec3(-0.35, 0.48, 0.80));
            fillCol = vec3(0.72, 0.74, 0.80);
            rimDir  = normalize(vec3(0.68, 0.48, -0.55));
            rimCol  = vec3(1.55, 1.18, 0.82);
            shadowK = 8.0;
        } else {
            // Mode 0: Hero studio (warm-neutral key softbox, cool fill, warm rim)
            keyDir  = normalize(vec3(-0.64, 0.60, 0.48));
            keyCol  = vec3(2.55, 2.34, 2.06);
            fillDir = normalize(vec3(0.70, 0.44, 0.56));
            fillCol = vec3(0.52, 0.56, 0.64);
            rimDir  = normalize(vec3(0.56, 0.54, -0.62));
            rimCol  = vec3(1.15, 0.92, 0.68);
        }

        // Smooth soft shadows + analytical bench contact shadow
        float shKey = calcSoftShadow(p + N * 0.003, keyDir, 0.02, 4.5, shadowK);
        float ao = hitBench ? benchContactShadow(p) : calcAO(p, N);

        if (hitBench) {
            // Blend analytical contact occlusion smoothly with key shadow on bench
            shKey = mix(shKey, shKey * ao, 0.55);
        }

        // Subsurface translucency for crumb walls
        float sssKey = (!hitBench && mat.sssAmount > 0.01)
                     ? mat.sssAmount * calcSSS(p, N, keyDir)
                     : 0.0;
        float sssRim = (!hitBench && mat.sssAmount > 0.01)
                     ? mat.sssAmount * calcSSS(p, N, rimDir)
                     : 0.0;

        // Direct lighting accumulation
        col = vec3(0.0);
        col += evalDirectLight(N, V, keyDir, keyCol * mix(0.18, 1.0, shKey),
                               mat.albedo, mat.roughness, mat.F0,
                               mat.coatWeight, mat.coatRough,
                               mat.sssCol, sssKey);
        col += evalDirectLight(N, V, fillDir, fillCol * ao,
                               mat.albedo, mat.roughness, mat.F0,
                               mat.coatWeight * 0.5, mat.coatRough,
                               mat.sssCol, mat.sssAmount * 0.15);
        col += evalDirectLight(N, V, rimDir, rimCol * mix(0.35, 1.0, ao),
                               mat.albedo, mat.roughness, mat.F0,
                               mat.coatWeight * 0.75, mat.coatRough,
                               mat.sssCol, sssRim);

        // Indirect IBL: studio softboxes + warm internal alveoli multi-bounce
        vec3 R = reflect(-V, N);
        vec3 envSpec = sampleStudioEnv(R, uLightMode);
        vec3 envDiff = sampleStudioEnv(N, uLightMode);

        float NoV = max(dot(N, V), 0.001);
        // Roughness-attenuated IBL Fresnel prevents bright grazing horizon band on matte bench
        vec3 Fenv = mat.F0 + (max(vec3(1.0 - mat.roughness), mat.F0) - mat.F0)
                  * pow(clamp(1.0 - NoV, 0.0, 1.0), 5.0);

        // Warm radiosity bounce inside deep alveoli pockets prevents crushed black cavities
        vec3 multiBounceAO = mix(mat.albedo * vec3(0.95, 0.72, 0.45) * 0.32, vec3(1.0), ao);
        if (uLightMode == 1) {
            multiBounceAO = vec3(mix(0.22, 1.0, ao));
        }

        vec3 iblDiff = envDiff * mat.albedo * multiBounceAO * 0.52;
        float specOcc = clamp(ao * 0.85 + 0.15, 0.0, 1.0);
        vec3 iblSpec = envSpec * Fenv * (1.0 - mat.roughness * 0.72) * specOcc * 0.65;
        vec3 iblCoat = envSpec * F_Schlick(NoV, vec3(0.045)) * mat.coatWeight * (1.0 - mat.coatRough) * specOcc * 0.45;

        col += iblDiff + iblSpec + iblCoat;

        // Smooth studio cyclorama blend on bench well before the horizon (zero aliasing/seam)
        if (hitBench) {
            float radialDist = length(p.xz);
            float fog = smoothstep(2.0, 5.8, radialDist);
            vec3 bg = sampleStudioEnv(rd, uLightMode);
            col = mix(col, bg, fog);
        }
    }

    // Gentle exposure calibration + ACES filmic tone mapping
    col *= 1.05;
    col = acesFilm(col);

    // Subtle lift & highlight roll-off so sRGB stays cleanly in ~19-235 (0% black/clipped)
    col = mix(vec3(0.0035), vec3(0.84), col);

    // sRGB gamma encode
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
