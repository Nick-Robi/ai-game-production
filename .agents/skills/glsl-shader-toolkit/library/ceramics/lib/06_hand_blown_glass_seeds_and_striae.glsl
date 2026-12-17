#version 300 es
// Hand-blown glass seeds and striae: 3D thick hand-blown soda-lime glass
// paperweight/block with gently slumped fire-polished edges grounded on a
// studio bench; clear pale-greenish-aqua refractive glass (IOR 1.52) enclosing
// elongated stretched micro-bubbles (seeds) with internal total-internal-
// reflection silver rims, swirling refractive-index cords (striae) along the
// gather twist, and bright refracted caustics on the bench below; uOpen (0..1)
// rotates/twists the internal gather striae.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;
out vec4 fragColor;

const float PI  = 3.14159265;
const float FAR = 18.0;
const float IOR = 1.52;

// -----------------------------------------------------------------------------
// Math & NaN-safe helpers
// -----------------------------------------------------------------------------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }

vec3 safeNorm(vec3 v) {
    float l2 = dot(v, v);
    return l2 > 1e-12 ? v * inversesqrt(l2) : vec3(0.0, 1.0, 0.0);
}

float safePow(float x, float e) {
    return pow(max(x, 1e-6), e);
}

float safeAtan(float z, float x) {
    return (abs(x) + abs(z) > 1e-6) ? atan(z, x) : 0.0;
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float hash31(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

vec3 hash33(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.xxy + p.yxx) * p.zyx);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float vnoise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);
    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// -----------------------------------------------------------------------------
// 3D Hand-Blown Slumped Fire-Polished Glass Paperweight SDF
// -----------------------------------------------------------------------------
const vec3 GLASS_CENTER = vec3(0.0, 0.31, 0.0);

// 2D grounded footprint for fast bench shadow/caustic bounds
float glassFootprint(vec2 xz) {
    vec2 q = rot2(-0.14) * xz;
    return sdRoundBox2(q, vec2(0.59, 0.48), 0.16);
}

// Distance-only outer glass paperweight SDF (grounded on studio bench y = 0.0)
float glassSDF(vec3 p) {
    // Rotate specimen gently so studio softbox catches both top crown and side bevel
    vec3 q = p - GLASS_CENTER;
    q.xz = rot2(-0.14) * q.xz;

    // Hot-shop gravity slump: base settles ~7% wider than upper crown
    float hNorm = clamp((p.y) / 0.62, 0.0, 1.0);
    float slump = mix(1.065, 0.945, smoothstep(0.0, 1.0, hNorm));
    vec3 qs = vec3(q.x / slump, q.y, q.z / slump);

    // Gently domed fire-polished crown
    float r2 = dot(qs.xz, qs.xz);
    float crownDome = 0.045 * exp(-2.2 * r2);
    // Subtle hand-gathered molten surface undulation
    float gatherWave = 0.0085 * sin(qs.x * 4.2 + 0.4) * cos(qs.z * 4.6 - 0.3)
                     + 0.0045 * sin(qs.x * 7.5 - qs.z * 6.2 + p.y * 5.0);

    vec3 boxHalf = vec3(0.55, 0.31, 0.445);
    float dBox = sdRoundBox(qs - vec3(0.0, crownDome * 0.5, 0.0), boxHalf, 0.145);
    dBox -= (crownDome * 0.45 + gatherWave);

    // Crisp ground-and-polished flat base resting on studio bench y = 0.0
    float dBot = -p.y;
    float dGlass = smax(dBox, dBot, 0.022);

    // Subtle concave ground pontil recess in the underside center (catches internal TIR)
    float pontilR = length(q.xz);
    float pontilRecess = max(pontilR - 0.24, p.y - 0.016 * (1.0 - smoothstep(0.0, 0.24, pontilR)));
    dGlass = smax(dGlass, -pontilRecess, 0.014);

    return dGlass * 0.86;
}

// Primary raymarch map(p) — distance-only outer glass body
float map(vec3 p) {
    return glassSDF(p);
}

// -----------------------------------------------------------------------------
// Gather-Twist Coordinate Space, Swirling Striae Cords & Stretched Seed Bubbles
// -----------------------------------------------------------------------------
float gatherTwistPhase() {
    // uOpen (0..1) rotates and winds the internal gather striae & stretched seeds
    return sat(uOpen) * PI + 0.10 * sin(uTime * 0.45);
}

// Maps world point p inside the glass into helical gather-twisted coordinates
vec3 gatherCoords(vec3 p) {
    vec3 q = p - GLASS_CENTER;
    q.xz = rot2(-0.14) * q.xz;

    float r = length(q.xz);
    float openTwist = gatherTwistPhase();
    // Helical twist winds with height and radial distance like a molten punty gather
    float ang = openTwist + q.y * (3.8 + 2.4 * sat(uOpen)) + 1.45 * exp(-2.8 * r * r);
    q.xz = rot2(ang) * q.xz;
    // Gentle convective S-fold inside the molten gather
    q.y += 0.055 * sin(q.x * 4.8 + openTwist * 0.5) * cos(q.z * 4.4);
    return q;
}

// Swirling refractive-index cords (striae): smooth ribbon-like 3D scalar field
float striaeField(vec3 p) {
    vec3 q = gatherCoords(p);
    // Layered thin swirling glass cords stretched along the gather spiral
    float r = length(q.xz);
    float phi = safeAtan(q.z, q.x);
    float s1 = sin(r * 19.0 - phi * 2.0 + q.y * 14.0 + 1.8 * vnoise3(q * 4.5));
    float s2 = sin(r * 31.0 + phi * 3.0 - q.y * 22.0 + 1.5 * vnoise3(q * 8.2 + 3.1));
    // Sharpen into delicate silky cords separated by clear glass
    float cord1 = exp(-sq(s1 * 2.6));
    float cord2 = exp(-sq(s2 * 3.2)) * 0.58;
    // Fade cords smoothly near outer fire-polished walls so exterior stays glassy clean
    float env = 1.0 - smoothstep(0.28, 0.54, length(q * vec3(1.0, 1.55, 1.15)));
    return (cord1 + cord2) * env;
}

// Approximate gradient of striae field for continuous internal ray bending & schlieren sheen
vec3 striaeGrad(vec3 p) {
    const float e = 0.008;
    float c = striaeField(p);
    return vec3(
        striaeField(p + vec3(e, 0.0, 0.0)) - c,
        striaeField(p + vec3(0.0, e, 0.0)) - c,
        striaeField(p + vec3(0.0, 0.0, e)) - c
    ) / e;
}

// Stretched ellipsoidal seed bubble SDF along a tangent vector
float stretchedSeedSDF(vec3 q, vec3 c, vec3 axis, float rad, float stretch) {
    vec3 d = q - c;
    float along = dot(d, axis);
    vec3 perp = d - axis * along;
    // Subtle teardrop taper along the gather stretch direction
    float taper = 1.0 - 0.18 * clamp(along / max(rad * stretch, 1e-4), -1.0, 1.0);
    vec3 e = vec3(length(perp) / max(rad * taper, 1e-4), along / max(rad * stretch, 1e-4), 0.0);
    return (length(e.xy) - 1.0) * rad * 0.85;
}

// True 3D internal stretched micro-bubbles (seeds) SDF in gather-twisted space
float seedsSDF(vec3 p) {
    // Keep all seeds strictly inside the glass interior
    vec3 q = gatherCoords(p);
    float envDist = length(q * vec3(1.0, 1.65, 1.18)) - 0.42;
    if (envDist > 0.08) return envDist + 0.02;

    float dMin = 1e4;

    // 1. Hero elongated stretched seeds swirling along the central gather vortex
    for (int i = 0; i < 8; i++) {
        float fi = float(i);
        float a = fi * 0.82 + 0.35;
        float radOrbit = 0.075 + 0.24 * fract(fi * 0.618 + 0.17);
        float yOff = -0.14 + 0.28 * (fi / 7.0) + 0.03 * sin(fi * 2.3);
        vec3 c = vec3(cos(a) * radOrbit, yOff, sin(a) * radOrbit * 0.85);
        // Local helical tangent direction along which the bubble was stretched in the gather
        vec3 axis = safeNorm(vec3(-sin(a), 0.42 + 0.22 * sin(fi * 1.9), cos(a) * 0.85));
        float r = mix(0.013, 0.026, fract(fi * 0.731 + 0.29));
        float stretch = mix(2.1, 3.6, fract(fi * 0.419 + 0.51));
        dMin = min(dMin, stretchedSeedSDF(q, c, axis, r, stretch));
    }

    // 2. Swarm of fine stretched micro-seeds in a jittered 3D lattice (cell = 0.135)
    const float cell = 0.135;
    vec3 g = q / cell;
    vec3 ic = floor(g);
    vec3 fc = g - ic;

    for (int oz = -1; oz <= 1; oz++) {
        for (int oy = -1; oy <= 1; oy++) {
            for (int ox = -1; ox <= 1; ox++) {
                vec3 off = vec3(float(ox), float(oy), float(oz));
                vec3 id = ic + off;
                float occ = hash31(id + vec3(13.7, 47.2, 29.5));
                if (occ < 0.58) continue;

                vec3 rnd = hash33(id + vec3(61.4, 19.8, 83.1));
                vec3 center = (id + 0.22 + 0.56 * rnd) * cell;
                // Keep micro-seeds safely inside the paperweight volume
                if (length(center * vec3(1.0, 1.65, 1.18)) > 0.39) continue;

                vec3 dCell = (off + 0.22 + 0.56 * rnd) - fc;
                if (dot(dCell, dCell) > 0.45) continue;

                // Stretch micro-seeds along local helical gather tangent
                vec3 axis = safeNorm(vec3(-center.z, 0.36 * length(center.xz) + 0.08, center.x));
                float r = mix(0.0042, 0.0115, safePow(rnd.x, 1.6));
                float stretch = mix(1.5, 2.9, rnd.y);
                dMin = min(dMin, stretchedSeedSDF(q, center, axis, r, stretch));
            }
        }
    }

    // Conservative Lipschitz factor for twisted coordinates
    return max(dMin, envDist) * 0.72;
}

// -----------------------------------------------------------------------------
// Raymarching & Normals
// -----------------------------------------------------------------------------
float traceGlass(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 140; i++) {
        float d = glassSDF(ro + rd * t);
        if (d < 0.00032) return t;
        t += max(0.00028, d * 0.85);
        if (t > maxT) break;
    }
    return -1.0;
}

vec3 calcGlassNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * glassSDF(p + k.xyy * eps) +
        k.yyx * glassSDF(p + k.yyx * eps) +
        k.yxy * glassSDF(p + k.yxy * eps) +
        k.xxx * glassSDF(p + k.xxx * eps)
    );
}

vec3 calcSeedNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * seedsSDF(p + k.xyy * eps) +
        k.yyx * seedsSDF(p + k.yyx * eps) +
        k.yxy * seedsSDF(p + k.yxy * eps) +
        k.xxx * seedsSDF(p + k.xxx * eps)
    );
}

// -----------------------------------------------------------------------------
// Studio Sky (Softboxes + Negative-Fill Flags) & Lighting Rig
// -----------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 c = mix(vec3(0.032, 0.038, 0.046), vec3(0.22, 0.25, 0.29), smoothstep(-0.22, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.025 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.045 + rough * 0.85;

    // Large overhead main softbox for crisp architectural glass highlights
    float keyPanel  = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.56) - 0.64, abs(uv.y - 0.18) - 0.78));
    // Tall right-side rim strip softbox (creates luminous vertical glass edge catchlight)
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.32) - 0.20, abs(uv.y + 0.10) - 1.48));
    // High-contrast black negative-fill flag (gives glass its crisp dark studio edge definition!)
    float negFlag   = 1.0 - smoothstep(-blur, blur, max(abs(uv.y + 1.42) - 0.36, abs(uv.x) - 1.75));
    float negSide   = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 1.75) - 0.28, abs(uv.y) - 1.60));
    float above     = smoothstep(0.03, 0.20, a.y);

    float az = safeAtan(a.z, a.x);
    float sideWin = exp(-sq((az + 1.05) / (0.11 + rough * 0.45))) *
                    smoothstep(-0.25, 0.02, a.y) * (1.0 - smoothstep(0.42, 0.80, a.y));
    float leftWin = exp(-sq((az - 2.35) / (0.15 + rough * 0.50))) *
                    smoothstep(-0.22, 0.05, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(2.3) : vec3(2.45, 2.38, 2.28);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.5) : vec3(1.45, 1.72, 2.05);
    vec3 winCol  = (uLightMode == 1) ? vec3(1.4) : vec3(1.65, 1.56, 1.45);

    c += winCol * (sideWin + 0.72 * leftWin);
    float flagMask = max(negFlag, negSide * 0.85);
    c = c * (1.0 - 0.88 * flagMask * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        // Strong studio backlit diffusion panel behind the glass block
        float backPanel = exp(-sq((az + 1.55) / (0.34 + rough * 0.40))) * smoothstep(-0.18, 0.35, a.y);
        c = c * 0.35 + vec3(2.45, 2.30, 2.08) * backPanel;
    }
    return c;
}

void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-2.0, 3.1, 1.9) - p * 0.20);
        keyCol  = vec3(1.10);
        fillDir = safeNorm(vec3(2.6, 1.8, 0.9) - p * 0.20);
        fillCol = vec3(0.32);
        rimDir  = safeNorm(vec3(0.3, 2.0, -2.8) - p * 0.20);
        rimCol  = vec3(0.45);
    } else if (uLightMode == 2) {
        // Grazing raking light: long dramatic bench caustics & fire-polished crown wave highlights
        keyDir  = safeNorm(vec3(-3.6, 1.05, 1.0) - p * 0.18);
        keyCol  = vec3(1.55, 1.46, 1.32);
        fillDir = safeNorm(vec3(2.3, 1.5, 1.4) - p * 0.18);
        fillCol = vec3(0.20, 0.26, 0.35);
        rimDir  = safeNorm(vec3(1.0, 1.4, -2.5) - p * 0.18);
        rimCol  = vec3(0.42, 0.46, 0.52);
    } else if (uLightMode == 3) {
        // Backlit / rim light: luminous soda-lime aqua transmission, glowing striae & silver seeds
        keyDir  = safeNorm(vec3(-0.2, 1.45, -3.2) - p * 0.18);
        keyCol  = vec3(1.52, 1.42, 1.24);
        fillDir = safeNorm(vec3(-2.1, 2.0, 2.2) - p * 0.18);
        fillCol = vec3(0.22, 0.28, 0.36);
        rimDir  = safeNorm(vec3(2.3, 1.2, -1.7) - p * 0.18);
        rimCol  = vec3(0.82, 0.78, 0.72);
    } else {
        // Studio hero lighting
        keyDir  = safeNorm(vec3(-2.0, 3.05, 1.95) - p * 0.20);
        keyCol  = vec3(1.26, 1.20, 1.12);
        fillDir = safeNorm(vec3(2.6, 1.85, 0.95) - p * 0.20);
        fillCol = vec3(0.28, 0.36, 0.48);
        rimDir  = safeNorm(vec3(0.4, 2.05, -2.7) - p * 0.20);
        rimCol  = vec3(0.56, 0.54, 0.50);
    }
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.02);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0012, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(6.5, a2 * ndl / max(denom * 4.0 * (ndl + 0.10) * (ndv + 0.10), 1e-5));
}

// -----------------------------------------------------------------------------
// Studio Bench & Bright Refracted Soda-Lime Caustics
// -----------------------------------------------------------------------------
vec3 benchColor(vec3 p) {
    float grain = vnoise2(p.xz * 85.0) * 0.55 + vnoise2(p.xz * 210.0) * 0.45;
    vec3 base = (uLightMode == 1) ? vec3(0.24) : vec3(0.195, 0.202, 0.210);
    return base * (0.94 + 0.10 * grain);
}

// Evaluates both the glass refractive shadow envelope and bright refracted caustics on y = 0
// Returns vec4(shadowFactor, causticR, causticG, causticB)
vec4 evalGlassBenchCaustics(vec2 xz, vec3 keyDir) {
    vec2 lightXZ = keyDir.xz / max(keyDir.y, 0.30);
    float shiftAmt = clamp(length(lightXZ), 0.18, 1.35);
    vec2 shiftDir = (length(lightXZ) > 1e-4) ? (-lightXZ / length(lightXZ)) : vec2(0.7, -0.7);

    // Shadow footprint shifted away from key light
    vec2 pSh = xz - shiftDir * (0.28 * shiftAmt);
    float fpSh = glassFootprint(pSh);
    // Transparent glass casts a soft dark perimeter rim shadow with a luminous refracted interior
    float rimShadow = 1.0 - 0.58 * exp(-sq((fpSh + 0.04) / 0.13)) * (1.0 - smoothstep(0.04, 0.26, fpSh));
    float bodyShadow = 1.0 - 0.34 * (1.0 - smoothstep(-0.08, 0.16, fpSh));
    float sh = clamp(rimShadow * bodyShadow, 0.28, 1.0);

    // Refracted caustic focal projection shifted further along light projection
    vec2 pC = xz - shiftDir * (0.36 * shiftAmt);
    float fpC = glassFootprint(pC);
    float inCaustic = 1.0 - smoothstep(-0.02, 0.22, fpC);

    // Compute subtle chromatic dispersion offsets (R refracts slightly less than B)
    vec2 pR = pC - shiftDir * 0.014;
    vec2 pG = pC;
    vec2 pB = pC + shiftDir * 0.014;

    float twist = gatherTwistPhase();

    // Bright curved fire-polished rim lens caustic arc + swirling striae caustic ripples
    float arcR = exp(-sq((glassFootprint(pR) + 0.11) / 0.085));
    float arcG = exp(-sq((glassFootprint(pG) + 0.11) / 0.085));
    float arcB = exp(-sq((glassFootprint(pB) + 0.11) / 0.085));

    // Swirling striae cords project delicate bright caustic filaments onto the bench
    vec2 qR = rot2(twist * 0.85) * pR;
    vec2 qG = rot2(twist * 0.85) * pG;
    vec2 qB = rot2(twist * 0.85) * pB;

    float swR = 0.5 + 0.5 * sin(length(qR) * 20.0 - safeAtan(qR.y, qR.x) * 2.0 + 1.8 * vnoise2(qR * 4.2));
    float swG = 0.5 + 0.5 * sin(length(qG) * 20.0 - safeAtan(qG.y, qG.x) * 2.0 + 1.8 * vnoise2(qG * 4.2));
    float swB = 0.5 + 0.5 * sin(length(qB) * 20.0 - safeAtan(qB.y, qB.x) * 2.0 + 1.8 * vnoise2(qB * 4.2));

    float filR = safePow(swR, 3.2);
    float filG = safePow(swG, 3.2);
    float filB = safePow(swB, 3.2);

    // Soft central lens focus glow
    float core = exp(-2.8 * dot(pC, pC)) * 0.55;

    // Soda-lime aqua transmission tint on the focused caustic light
    vec3 sodaTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.76, 1.06, 0.98);
    float cR = (1.35 * arcR + 0.95 * filR * inCaustic + core) * sodaTint.r * inCaustic;
    float cG = (1.35 * arcG + 0.95 * filG * inCaustic + core) * sodaTint.g * inCaustic;
    float cB = (1.35 * arcB + 0.95 * filB * inCaustic + core) * sodaTint.b * inCaustic;

    // Boost caustics subtly when strongly backlit or raking
    float modeBoost = (uLightMode == 3) ? 1.35 : ((uLightMode == 2) ? 1.18 : 1.0);
    return vec4(sh, cR * modeBoost, cG * modeBoost, cB * modeBoost);
}

vec3 shadeBenchPoint(vec3 fp, vec3 rd, float distT) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec4 sc = evalGlassBenchCaustics(fp.xz, keyDir);
    float sh = sc.x;
    vec3 caust = sc.yzw;

    // Grounded contact AO immediately under the slumped glass perimeter
    float fpDist = glassFootprint(fp.xz);
    float contactAO = mix(0.42, 1.0, smoothstep(-0.02, 0.16, abs(fpDist)));
    // Slightly brighter interior directly beneath the clear glass block
    float underGlass = 1.0 - smoothstep(-0.04, 0.04, fpDist);
    contactAO = mix(contactAO, 0.82, underGlass * 0.55);

    float vig = 0.44 + 0.62 * exp(-0.14 * dot(fp.xz, fp.xz));
    vec3 bCol = benchColor(fp);
    vec3 nFloor = vec3(0.0, 1.0, 0.0);

    vec3 floorLit = bCol * vig * (
        0.26 * contactAO +
        0.74 * max(keyDir.y, 0.0) * keyCol * sh * (0.48 + 0.52 * contactAO) +
        0.24 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    // Add bright refracted caustics on the bench
    floorLit += bCol * keyCol * caust * 1.45 * vig;

    float ndv = sat(-rd.y);
    float F = 0.022 + 0.16 * safePow(1.0 - ndv, 4.0);
    floorLit += F * studioSky(reflect(rd, nFloor), fp, 0.65) * 0.18 * sh * contactAO * vig;

    float fog = smoothstep(3.8, 13.5, distT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.115) : vec3(0.082, 0.088, 0.095);
    return mix(max(vec3(0.0), floorLit), bgCol, fog);
}

// Trace an exiting ray from glass back wall into the bench or studio sky
vec3 traceExternalExit(vec3 ro, vec3 rd) {
    if (rd.y < -0.002) {
        float tFloor = -ro.y / rd.y;
        if (tFloor > 0.0 && tFloor < FAR) {
            vec3 fp = ro + rd * tFloor;
            return shadeBenchPoint(fp, rd, tFloor + 1.8);
        }
    }
    return studioSky(rd, ro, 0.04);
}

// -----------------------------------------------------------------------------
// Multi-Bounce Snell Glass Refraction, Internal Striae & TIR Seed Bubbles
// -----------------------------------------------------------------------------
vec3 beerLambert(float pathLen) {
    // Authentic soda-lime iron-II pale greenish-aqua glass absorption
    vec3 sigma = (uLightMode == 1) ? vec3(0.22) : vec3(0.46, 0.105, 0.145);
    return exp(-sigma * max(pathLen, 0.0));
}

// Exact unpolarized Fresnel reflectance for n1 -> n2 (returns 1.0 on Total Internal Reflection)
float fresnelDielectric(float cosI, float eta) {
    float sin2I = max(0.0, 1.0 - cosI * cosI);
    float sin2T = eta * eta * sin2I;
    if (sin2T >= 1.0) return 1.0; // Total Internal Reflection!
    float cosT = sqrt(max(0.0, 1.0 - sin2T));
    float rs = (eta * cosI - cosT) / max(eta * cosI + cosT, 1e-5);
    float rp = (cosI - eta * cosT) / max(cosI + eta * cosT, 1e-5);
    return clamp(0.5 * (rs * rs + rp * rp), 0.0, 1.0);
}

// Trace a ray INSIDE the glass volume (handles striae bending, seed bubble TIR, and 2nd internal bounce)
vec3 traceGlassInterior(vec3 pStart, vec3 rdStart, vec3 keyDir, vec3 keyCol, vec3 rimDir, vec3 rimCol) {
    vec3 p = pStart;
    vec3 rd = rdStart;
    float pathLen = 0.0;
    vec3 accumGlow = vec3(0.0);
    vec3 throughput = vec3(1.0);

    // Up to 2 internal segments (initial refraction + 1 internal TIR bounce off back/bottom walls)
    for (int bounce = 0; bounce < 2; bounce++) {
        bool hitSeed = false;
        bool hitExit = false;
        vec3 prevP = p;

        for (int i = 0; i < 96; i++) {
            float dGlass = glassSDF(p);
            // Positive dGlass means we reached/crossed the outer boundary from inside
            if (dGlass > -0.00025 && i > 1) {
                hitExit = true;
                break;
            }

            float dSeed = seedsSDF(p);
            if (dSeed < 0.00025) {
                hitSeed = true;
                break;
            }

            // Conservative step toward nearest wall or seed bubble, capped so striae bending stays silky smooth
            float stepD = min(abs(dGlass), dSeed);
            stepD = clamp(stepD * 0.68, 0.0004, 0.026);

            // Swirling refractive-index cords (striae): continuously bend internal ray & add silky schlieren sheen
            vec3 gradS = striaeGrad(p);
            float gMag = length(gradS);
            if (gMag > 0.05) {
                // Continuous Snell ray bending along refractive-index gradient
                rd = safeNorm(rd + gradS * (0.0022 * stepD));
                // Grazing schlieren luminescence where ray skims a swirling glass cord
                vec3 gDir = gradS / gMag;
                float graze = 1.0 - abs(dot(rd, gDir));
                float sheen = safePow(graze, 4.0) * min(gMag * 0.06, 1.0);
                vec3 cordTint = (uLightMode == 1) ? vec3(0.85) : vec3(0.76, 0.96, 0.94);
                float lightBoost = 0.45 + 0.55 * sat(dot(rd, -keyDir) * 0.5 + 0.5) + ((uLightMode == 3) ? 0.60 : 0.0);
                accumGlow += throughput * beerLambert(pathLen) * cordTint * sheen * lightBoost * stepD * 2.1;
            }

            prevP = p;
            p += rd * stepD;
            pathLen += stepD;
            if (pathLen > 2.6) break;
        }

        if (hitSeed) {
            // 4-step bisection refinement only when ray stepped inside the bubble (valid sign bracket)
            if (seedsSDF(p) < 0.0) {
                vec3 lo = prevP;
                vec3 hi = p;
                for (int b = 0; b < 4; b++) {
                    vec3 mid = 0.5 * (lo + hi);
                    if (seedsSDF(mid) < 0.0) hi = mid;
                    else lo = mid;
                }
                p = 0.5 * (lo + hi);
            }

            // Hit a trapped air micro-bubble (seed) inside the soda-lime glass!
            // Glass (1.52) -> Air (1.0): critical angle = 41.1 deg -> blazing TIR silver rim!
            vec3 nSeed = calcSeedNormal(p, 0.0006);
            // Ensure normal faces the incoming internal ray
            if (dot(nSeed, rd) > 0.0) nSeed = -nSeed;
            float cosI = sat(dot(-rd, nSeed));
            float F_tir = fresnelDielectric(cosI, IOR);

            vec3 reflDir = reflect(rd, nSeed);
            vec3 envSeed = studioSky(reflDir, p, 0.022);
            // Crisp metallic-silver studio catchlight on the bubble's curved TIR rim
            float specSeed = ggxSpec(nSeed, -rd, keyDir, 0.028) * 1.45
                           + ggxSpec(nSeed, -rd, rimDir, 0.034) * 1.15;
            // Curved silver rim boost right across the TIR zone (cosI < 0.76)
            float tirRim = smoothstep(0.84, 0.55, cosI);
            vec3 silverTint = mix(vec3(0.92, 1.0, 0.98), vec3(1.0), (uLightMode == 1) ? 1.0 : 0.30);
            vec3 silverRim = (envSeed * (1.10 + 0.45 * tirRim) + keyCol * specSeed + rimCol * 0.35 * tirRim) * silverTint;

            // Diverging-lens Snell refraction through the air pocket (glass 1.52 -> air 1.0)
            vec3 refrAir = refract(rd, nSeed, IOR);
            vec3 refrDir = (dot(refrAir, refrAir) > 1e-6) ? safeNorm(refrAir) : reflDir;
            // Real glass seeds show a dark refractive meniscus ring just inside the silver TIR rim
            float coreWindow = smoothstep(0.74, 0.96, cosI);
            vec3 transCol = traceExternalExit(p + refrDir * 0.04, refrDir) * (0.18 + 0.52 * coreWindow);
            // Pinpoint convex internal catchlight on the bubble face
            transCol += keyCol * ggxSpec(nSeed, -rd, keyDir, 0.045) * 0.55;

            vec3 bubbleCol = mix(transCol, silverRim, clamp(F_tir * 0.95 + 0.18 * tirRim, 0.08, 1.0));
            return accumGlow + throughput * beerLambert(pathLen) * bubbleCol;
        }

        if (hitExit) {
            // 4-step bisection refinement only when ray crossed outside the glass wall
            if (glassSDF(p) > 0.0) {
                vec3 lo = prevP;
                vec3 hi = p;
                for (int b = 0; b < 4; b++) {
                    vec3 mid = 0.5 * (lo + hi);
                    if (glassSDF(mid) > 0.0) hi = mid;
                    else lo = mid;
                }
                p = 0.5 * (lo + hi);
            }

            // Reached the back, side, or bottom wall of the glass block
            vec3 nOut = calcGlassNormal(p, 0.0008);
            // Normal pointing inward toward the glass interior for refract(rd, nIn, IOR)
            vec3 nIn = -nOut;
            if (dot(nIn, rd) > 0.0) nIn = -nIn;

            float cosI = sat(dot(-rd, nIn));
            float F_exit = fresnelDielectric(cosI, IOR);

            if (F_exit >= 0.995 || (bounce == 0 && F_exit > 0.65)) {
                // Total Internal Reflection off the slumped wall or ground base!
                vec3 reflIn = reflect(rd, nIn);
                // If partial reflection, blend a touch of exit transmission
                if (F_exit < 0.995) {
                    vec3 refrOut = refract(rd, nIn, IOR);
                    if (dot(refrOut, refrOut) > 1e-6) {
                        vec3 exitCol = traceExternalExit(p + nOut * 0.004, safeNorm(refrOut));
                        accumGlow += throughput * beerLambert(pathLen) * exitCol * (1.0 - F_exit);
                    }
                }
                throughput *= F_exit;
                rd = safeNorm(reflIn);
                p += nIn * 0.0035;
                continue;
            } else {
                // Clean exit refraction from glass -> air with subtle RGB chromatic dispersion
                vec3 refrR = refract(rd, nIn, IOR - 0.012);
                vec3 refrG = refract(rd, nIn, IOR);
                vec3 refrB = refract(rd, nIn, IOR + 0.012);
                if (dot(refrG, refrG) < 1e-6) {
                    vec3 tirSky = studioSky(reflect(rd, nIn), p, 0.03);
                    return accumGlow + throughput * beerLambert(pathLen) * tirSky;
                }
                vec3 dR = (dot(refrR, refrR) > 1e-6) ? safeNorm(refrR) : safeNorm(refrG);
                vec3 dG = safeNorm(refrG);
                vec3 dB = (dot(refrB, refrB) > 1e-6) ? safeNorm(refrB) : safeNorm(refrG);

                vec3 colG = traceExternalExit(p + nOut * 0.004, dG);
                vec3 exitCol = colG;
                if (uLightMode != 1) {
                    float cR = traceExternalExit(p + nOut * 0.004, dR).r;
                    float cB = traceExternalExit(p + nOut * 0.004, dB).b;
                    exitCol = vec3(cR, colG.g, cB);
                }

                // Subtle internal Fresnel reflection off the exit face
                vec3 intRefl = studioSky(reflect(rd, nIn), p, 0.04) * 0.55;
                vec3 finalCol = mix(exitCol, intRefl, F_exit);
                return accumGlow + throughput * beerLambert(pathLen) * finalCol;
            }
        }
        break;
    }

    // Fallback after 2nd internal bounce
    return accumGlow + throughput * beerLambert(pathLen) * traceExternalExit(p, rd);
}

// -----------------------------------------------------------------------------
// Outer Glass Surface Shading (Fire-Polished Reflection + Interior Refraction)
// -----------------------------------------------------------------------------
vec3 shadeGlass(vec3 p, vec3 nBase, vec3 rd, float pxSize, float fwHint) {
    float aaScale = clamp(fwHint, pxSize * 0.6, pxSize * 3.5);
    float microAA = 1.0 - smoothstep(0.0012, 0.0075, aaScale);

    // Subtle fwidth-filtered fire-polished molten micro-wave on the outer glass surface
    float epsM = max(0.0022, pxSize * 1.1);
    float wC = vnoise3(p * 11.0);
    float wX = vnoise3(p * 11.0 + vec3(epsM * 11.0, 0.0, 0.0));
    float wY = vnoise3(p * 11.0 + vec3(0.0, epsM * 11.0, 0.0));
    float wZ = vnoise3(p * 11.0 + vec3(0.0, 0.0, epsM * 11.0));
    vec3 gradW = vec3(wX - wC, wY - wC, wZ - wC) / max(epsM, 1e-4);
    gradW -= nBase * dot(gradW, nBase);
    vec3 n = safeNorm(nBase - gradW * (0.0016 * microAA));

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec3 v = -rd;
    float cosI = sat(dot(n, v));
    // Air (1.0) -> Soda-Lime Glass (1.52) Fresnel
    float F = fresnelDielectric(cosI, 1.0 / IOR);

    // 1. Crisp fire-polished studio reflection (softboxes + negative-fill flags)
    vec3 refl = reflect(rd, n);
    vec3 envRefl = studioSky(refl, p, 0.018);
    vec3 spec = keyCol  * ggxSpec(n, v, keyDir,  0.022) * 1.30
              + fillCol * ggxSpec(n, v, fillDir, 0.030) * 0.85
              + rimCol  * ggxSpec(n, v, rimDir,  0.026) * 1.15;
    vec3 reflectedCol = envRefl * 0.94 + spec;

    // 2. Snell refraction into the glass interior (striae + stretched seeds + Beer-Lambert + 2nd bounce)
    vec3 refrDir = refract(rd, n, 1.0 / IOR);
    if (dot(refrDir, refrDir) < 1e-6) refrDir = rd;
    refrDir = safeNorm(refrDir);

    vec3 refractedCol = traceGlassInterior(p - nBase * 0.005, refrDir, keyDir, keyCol, rimDir, rimCol);

    // Combine reflected & refracted energy cleanly
    return max(vec3(0.0), mix(refractedCol, reflectedCol, clamp(F, 0.04, 0.98)) + spec * 0.22);
}

// -----------------------------------------------------------------------------
// ACES Tone Mapping, Camera & Render
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    // Soft highlight rolloff + normalized ACES curve (asymptote < 0.995 -> zero hard clip)
    vec3 y = x / (1.0 + 0.035 * x);
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp(((y * (a * y + b)) / max(y * (c * y + d) + e, vec3(1e-5))) * 0.96, 0.0, 0.995);
}

void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.04 * sin(uTime * 0.5);
    if (uCamMode == 1) {
        // ~2.5x macro close-up peering directly into the stretched TIR silver-rimmed seeds & swirling striae
        ro = vec3(0.24 + sway * 0.25, 0.64, 0.96);
        ta = vec3(-0.02, 0.30, 0.0);
        focal = 4.45;
    } else {
        // Hero 3/4 view of slumped fire-polished glass paperweight & refracted bench caustics
        ro = vec3(0.62 + sway, 1.16, 2.04);
        ta = vec3(0.03, 0.26, 0.02);
        focal = 2.58;
    }
}

vec3 renderSample(vec2 offset, float fwHint) {
    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 fwd = safeNorm(ta - ro);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float floorT = (rd.y < -0.001) ? min(FAR, -ro.y / rd.y) : FAR;
    float t = traceGlass(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        vec3 n = calcGlassNormal(p, clamp(pxSize * 0.70, 0.00038, 0.0016));
        return shadeGlass(p, n, rd, pxSize, fwHint);
    }

    if (floorT >= FAR) {
        return studioSky(rd, vec3(0.0), 0.76) * 0.24;
    }

    vec3 fp = ro + rd * floorT;
    return shadeBenchPoint(fp, rd, floorT);
}

void main() {
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    // 2-tap rotated grid supersampling for razor-sharp glass catchlights & silver seed rims
    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 0.94);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
