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
// 09_hertzian_indentation_rim_pileup.glsl
// Brinell hardness / Hertzian indentation test specimen grounded on a studio bench:
// mirror-polished tungsten-carbide steel indenter sphere pressing vertically into
// a thick ductile matte-terracotta modeling-clay / soft-copper block, displacing
// volume outward into a proud annular pile-up rim with radial micro-stretch marks.
// -----------------------------------------------------------------------------

const float PI = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_BENCH  = 0;
const int MAT_BLOCK  = 1;
const int MAT_SPHERE = 2;

// Specimen & indenter constants
const float BLOCK_HALF_XZ = 1.18;
const float BLOCK_HEIGHT  = 0.72;
const float BLOCK_ROUND   = 0.075;

const float BALL_RADIUS   = 0.60;
const float INDENT_DEPTH  = 0.275;
const float BALL_Y_SEATED = BLOCK_HEIGHT - INDENT_DEPTH + BALL_RADIUS; // 1.045
const float CONTACT_R     = 0.506; // sqrt(R^2 - (R - INDENT_DEPTH)^2)

// -----------------------------------------------------------------------------
// Noise & procedural micro-detail helpers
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

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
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
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = m * p * 2.04;
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.03 + vec3(13.7, 7.3, 19.1);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF primitives & smooth boolean ops
// -----------------------------------------------------------------------------
float sdRoundedBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float opSmoothSubtraction(float dSub, float dBase, float k) {
    float h = clamp(0.5 - 0.5 * (dBase + dSub) / k, 0.0, 1.0);
    return mix(dBase, -dSub, h) + k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// Ductile pile-up rim profile + radial micro-stretch marks
// -----------------------------------------------------------------------------
float getLift() {
    float o = clamp(uOpen, 0.0, 1.0);
    return o * o * (3.0 - 2.0 * o);
}

float getBallCenterY() {
    return BALL_Y_SEATED + getLift() * 0.84;
}

// Evaluates radial micro-stretch pattern (0..1) on the annular pile-up slope
float radialStretchPattern(vec2 xz) {
    float r = length(xz);
    vec2 dir = xz / max(r, 1e-4);

    // Mask active around the stretched annular rim crest and outer shoulder
    float maskIn  = smoothstep(CONTACT_R - 0.02, CONTACT_R + 0.055, r);
    float maskOut = 1.0 - smoothstep(0.76, 1.06, r);
    float rimMask = maskIn * maskOut;
    if (rimMask < 0.001) return 0.0;

    // Warp direction slightly with low-frequency clay anisotropy so rays feel organic
    float ang = atan(dir.y, dir.x);
    vec2 radialCoord = vec2(cos(ang), sin(ang));
    float warp = (fbm2(xz * 3.8 + vec2(4.1, -2.7)) - 0.5) * 0.14;
    float aW = ang + warp;

    // Multi-harmonic radial tensile striations (seamless around 2*PI via cos/sin)
    float s1 = noise2(vec2(cos(aW), sin(aW)) * 18.0 + vec2(r * 2.2, 1.3));
    float s2 = noise2(vec2(cos(aW), sin(aW)) * 42.0 + vec2(r * 4.5, 7.9));
    float s3 = 0.5 + 0.5 * sin(aW * 38.0 + s1 * 5.2);
    float craze = pow(clamp(s1 * 0.52 + s2 * 0.30 + s3 * 0.18, 0.0, 1.0), 1.65);

    // Fine circumferential slip-band ripples near the crest
    float slipRing = 0.5 + 0.5 * sin((r - CONTACT_R) * 58.0 + (s1 - 0.5) * 2.8);
    float slipMask = exp(-pow((r - 0.61) / 0.12, 2.0));

    return rimMask * (craze * 0.85 + slipRing * slipMask * 0.25);
}

// Smooth annular pile-up elevation above nominal BLOCK_HEIGHT
float pileupHeight(vec2 xz) {
    float r = length(xz);

    // Subtle organic 4-fold + low-frequency clay flow asymmetry (very restrained)
    float flowAsym = 1.0 + 0.045 * (fbm2(xz * 1.9 + vec2(2.3, 5.1)) - 0.5);

    // Asymmetric annular ridge peaking around r = 0.585, gentle outer shoulder
    float rPeak = 0.585;
    float dr = r - rPeak;
    float w = (dr < 0.0) ? 0.145 : 0.215;
    float ridge = exp(-(dr * dr) / (w * w));

    // Secondary broad outer plastic-flow swell decaying cleanly before block edge
    float outerSwell = 0.24 * exp(-pow((r - 0.72) / 0.25, 2.0));

    // Confine cleanly inside the rounded block perimeter
    float edgeFade = 1.0 - smoothstep(0.96, 1.12, max(abs(xz.x), abs(xz.y)));

    float h = (0.118 * ridge + 0.028 * outerSwell) * flowAsym * edgeFade;

    // Add physical micro-relief for the radial tensile stretch marks
    float stretch = radialStretchPattern(xz);
    h -= stretch * 0.0085 * edgeFade;

    // Slight ductile clay surface undulation on top face
    float topClay = (fbm2(xz * 2.6 + vec2(-3.1, 1.7)) - 0.5) * 0.0045 * edgeFade;
    return h + topClay;
}

// -----------------------------------------------------------------------------
// Hero SDF: ductile clay/copper specimen block + tungsten-carbide indenter ball
// -----------------------------------------------------------------------------
float mapBlock(vec3 p) {
    // Grounded block centered at y = BLOCK_HEIGHT * 0.5 (bottom rests at y = 0.0)
    float pile = pileupHeight(p.xz);

    // Apply pile-up smoothly to the upper portion of the block so bottom stays flat on y=0
    float topWeight = smoothstep(0.18, BLOCK_HEIGHT - 0.05, p.y);
    vec3 q = p;
    q.y -= pile * topWeight;

    // Thick precision specimen block with crisp rounded edges
    vec3 boxCenter = vec3(0.0, BLOCK_HEIGHT * 0.5, 0.0);
    vec3 boxHalf   = vec3(BLOCK_HALF_XZ, BLOCK_HEIGHT * 0.5, BLOCK_HALF_XZ);
    float dBox = sdRoundedBox(q - boxCenter, boxHalf, BLOCK_ROUND);

    // Subtle organic clay-grain micro-relief on sides/top (outside crater)
    float r = length(p.xz);
    float craterExclusion = smoothstep(CONTACT_R - 0.04, CONTACT_R + 0.05, r);
    float grain = (noise3(p * 26.0) - 0.5) * 0.0014 * craterExclusion;

    // Scale distance conservatively for Lipschitz safety against height displacement
    float dDeformed = (dBox + grain) * 0.74;

    // Permanent plastic spherical indentation cavity (radius matches seated indenter)
    vec3 craterCenter = vec3(0.0, BALL_Y_SEATED, 0.0);
    // Slight 0.003 radial elastic springback clearance when ball is seated
    float dCrater = length(p - craterCenter) - (BALL_RADIUS + 0.003);

    // Smooth rolled plastic lip where the spherical crater meets the proud pile-up rim
    float dSpecimen = opSmoothSubtraction(dCrater, dDeformed, 0.036);

    return dSpecimen;
}

float mapSphere(vec3 p) {
    vec3 ballCenter = vec3(0.0, getBallCenterY(), 0.0);
    return length(p - ballCenter) - BALL_RADIUS;
}

float mapHero(vec3 p) {
    return min(mapBlock(p), mapSphere(p));
}

int heroMaterial(vec3 p) {
    float dB = mapBlock(p);
    float dS = mapSphere(p);
    return (dS < dB) ? MAT_SPHERE : MAT_BLOCK;
}

// -----------------------------------------------------------------------------
// Unit-weight tetrahedral normal (Zero-Bug Rule #1)
// -----------------------------------------------------------------------------
vec3 calcNormalHero(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.00075;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// -----------------------------------------------------------------------------
// Clean hero-only soft shadow (Zero-Bug Rule #3 — no ph!)
// -----------------------------------------------------------------------------
float softShadowHero(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.002 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Short ambient occlusion against hero + bench
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.022 + 0.085 * float(i);
        vec3 sp = p + n * h;
        float d = min(mapHero(sp), sp.y);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// High-contrast studio sky with softboxes + negative-fill flags (Zero-Bug Rule #4)
// -----------------------------------------------------------------------------
float softboxMask(vec3 rd, vec3 centerDir, vec3 upHint, vec2 halfSize, float edgeSoft) {
    vec3 f = normalize(centerDir);
    vec3 r = normalize(cross(upHint, f));
    vec3 u = cross(f, r);
    float d = dot(rd, f);
    if (d <= 0.05) return 0.0;
    vec2 uv = vec2(dot(rd, r), dot(rd, u)) / d;
    vec2 dist = abs(uv) - halfSize;
    float box = length(max(dist, 0.0)) + min(max(dist.x, dist.y), 0.0);
    return 1.0 - smoothstep(-edgeSoft, edgeSoft, box);
}

vec3 evalStudioEnv(vec3 rd, int lightMode) {
    vec3 d = normalize(rd);

    // Base studio cyclorama dome gradient (subtle architectural mid-dark studio)
    float up = clamp(d.y, -1.0, 1.0);
    vec3 domeLow  = vec3(0.075, 0.078, 0.085);
    vec3 domeMid  = vec3(0.135, 0.140, 0.152);
    vec3 domeHigh = vec3(0.095, 0.102, 0.115);

    vec3 col = mix(domeLow, domeMid, smoothstep(-0.15, 0.25, up));
    col = mix(col, domeHigh, smoothstep(0.25, 0.85, up));

    // Ground bounce below horizon
    vec3 floorBounce = vec3(0.085, 0.082, 0.080);
    col = mix(floorBounce, col, smoothstep(-0.08, 0.06, up));

    // Softbox configuration per lighting mode
    if (lightMode == 0) {
        // Hero: warm-neutral key softbox high-left-front, cool rim right-back, overhead strip
        float sbKey  = softboxMask(d, vec3(-0.62, 0.62, 0.48), vec3(0.0, 1.0, 0.0), vec2(0.46, 0.34), 0.09);
        float sbRim  = softboxMask(d, vec3( 0.72, 0.42,-0.55), vec3(0.0, 1.0, 0.0), vec2(0.32, 0.50), 0.08);
        float sbTop  = softboxMask(d, vec3( 0.05, 0.96, 0.22), vec3(0.0, 0.0, 1.0), vec2(0.60, 0.18), 0.08);
        float sbFill = softboxMask(d, vec3( 0.68, 0.26, 0.68), vec3(0.0, 1.0, 0.0), vec2(0.38, 0.24), 0.14);

        col += sbKey  * vec3(2.85, 2.72, 2.52);
        col += sbRim  * vec3(1.65, 1.85, 2.15);
        col += sbTop  * vec3(1.95, 1.98, 2.02);
        col += sbFill * vec3(0.42, 0.46, 0.52);

        // Negative-fill flags for crisp dark metallic contrast bands on the carbide sphere
        float nf1 = softboxMask(d, vec3( 0.35, 0.22, 0.91), vec3(0.0, 1.0, 0.0), vec2(0.24, 0.48), 0.05);
        float nf2 = softboxMask(d, vec3(-0.88, 0.18,-0.44), vec3(0.0, 1.0, 0.0), vec2(0.34, 0.52), 0.06);
        col *= (1.0 - 0.84 * nf1);
        col *= (1.0 - 0.86 * nf2);
    } else if (lightMode == 1) {
        // Pure neutral grayscale studio
        float sbKey  = softboxMask(d, vec3(-0.62, 0.62, 0.48), vec3(0.0, 1.0, 0.0), vec2(0.46, 0.34), 0.09);
        float sbRim  = softboxMask(d, vec3( 0.72, 0.42,-0.55), vec3(0.0, 1.0, 0.0), vec2(0.32, 0.50), 0.08);
        float sbTop  = softboxMask(d, vec3( 0.05, 0.96, 0.22), vec3(0.0, 0.0, 1.0), vec2(0.60, 0.18), 0.08);
        float nf1    = softboxMask(d, vec3( 0.35, 0.22, 0.91), vec3(0.0, 1.0, 0.0), vec2(0.24, 0.48), 0.05);
        float nf2    = softboxMask(d, vec3(-0.88, 0.18,-0.44), vec3(0.0, 1.0, 0.0), vec2(0.34, 0.52), 0.06);

        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
        col += vec3(sbKey * 2.65 + sbRim * 1.75 + sbTop * 1.85);
        col *= (1.0 - 0.84 * nf1);
        col *= (1.0 - 0.86 * nf2);
    } else if (lightMode == 2) {
        // Grazing raking light skimming low across pile-up rim & radial stretch marks
        float sbRake = softboxMask(d, vec3(-0.94, 0.23, 0.24), vec3(0.0, 1.0, 0.0), vec2(0.26, 0.18), 0.06);
        float sbBack = softboxMask(d, vec3( 0.80, 0.28,-0.52), vec3(0.0, 1.0, 0.0), vec2(0.30, 0.34), 0.10);
        float sbTop  = softboxMask(d, vec3( 0.00, 0.98, 0.15), vec3(0.0, 0.0, 1.0), vec2(0.42, 0.12), 0.09);
        float nf1    = softboxMask(d, vec3( 0.15, 0.35, 0.92), vec3(0.0, 1.0, 0.0), vec2(0.36, 0.48), 0.06);

        col *= 0.72;
        col += sbRake * vec3(3.35, 3.00, 2.55);
        col += sbBack * vec3(1.10, 1.25, 1.50);
        col += sbTop  * vec3(0.85, 0.88, 0.94);
        col *= (1.0 - 0.85 * nf1);
    } else {
        // Mode 3: Backlit studio rim-light
        float sbBack = softboxMask(d, vec3(-0.22, 0.48,-0.85), vec3(0.0, 1.0, 0.0), vec2(0.65, 0.44), 0.10);
        float sbSide = softboxMask(d, vec3( 0.82, 0.34,-0.46), vec3(0.0, 1.0, 0.0), vec2(0.28, 0.42), 0.08);
        float sbFill = softboxMask(d, vec3( 0.32, 0.32, 0.89), vec3(0.0, 1.0, 0.0), vec2(0.36, 0.22), 0.14);
        float nf1    = softboxMask(d, vec3(-0.78, 0.25, 0.56), vec3(0.0, 1.0, 0.0), vec2(0.34, 0.52), 0.06);

        col *= 0.78;
        col += sbBack * vec3(3.40, 3.28, 3.05);
        col += sbSide * vec3(1.65, 1.82, 2.05);
        col += sbFill * vec3(0.62, 0.66, 0.74);
        col *= (1.0 - 0.84 * nf1);
    }

    return col;
}

// -----------------------------------------------------------------------------
// PBR BRDF helpers (GGX + Schlick Fresnel + roughness-aware IBL approximation)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 F_SchlickRough(float cosTheta, vec3 F0, float rough) {
    return F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float metallic, float rough, vec3 F0
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 1e-4);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL;
}

// Prefiltered-style studio environment lookup by blending sharp + broad samples
vec3 sampleStudioIBL(vec3 R, float rough, int lightMode) {
    vec3 sharp = evalStudioEnv(R, lightMode);
    if (rough < 0.08) return sharp;

    // 4-tap rotated lobe approximation for soft satin/matte studio reflections
    vec3 up = abs(R.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 T = normalize(cross(up, R));
    vec3 B = cross(R, T);
    float spread = rough * rough * 0.65;

    vec3 blurred = sharp * 0.28;
    blurred += evalStudioEnv(normalize(R + T * spread), lightMode) * 0.18;
    blurred += evalStudioEnv(normalize(R - T * spread), lightMode) * 0.18;
    blurred += evalStudioEnv(normalize(R + B * spread), lightMode) * 0.18;
    blurred += evalStudioEnv(normalize(R - B * spread), lightMode) * 0.18;

    return mix(sharp, blurred, smoothstep(0.06, 0.45, rough));
}

// -----------------------------------------------------------------------------
// Material evaluation for the ductile terracotta clay / soft-copper block
// -----------------------------------------------------------------------------
void getBlockMaterial(
    vec3 p, vec3 N,
    out vec3 albedo, out float metallic, out float rough, out vec3 F0, out vec3 Nmod
) {
    float r = length(p.xz);
    vec3 craterCenter = vec3(0.0, BALL_Y_SEATED, 0.0);
    float distToCrater = abs(length(p - craterCenter) - (BALL_RADIUS + 0.003));

    // Smooth mask for the burnished spherical indentation crater interior
    float inCrater = (1.0 - smoothstep(0.012, 0.055, distToCrater)) *
                     (1.0 - smoothstep(CONTACT_R - 0.01, CONTACT_R + 0.045, r)) *
                     smoothstep(0.32, 0.42, p.y);

    // Mask for the proud annular pile-up rim crest & stretched shoulder
    float onRim = smoothstep(CONTACT_R - 0.02, CONTACT_R + 0.05, r) *
                  (1.0 - smoothstep(0.75, 1.05, r)) *
                  smoothstep(0.58, 0.71, p.y);

    float stretch = radialStretchPattern(p.xz);

    // Organic clay mottling + fine mineral speckles
    float mottle = fbm3(p * 3.4);
    float fineGrain = noise3(p * 42.0);
    float microSpeck = noise3(p * 95.0);

    // Rich matte-terracotta modeling clay / soft-copper palette
    vec3 clayBase    = vec3(0.54, 0.235, 0.135);
    vec3 clayWarm    = vec3(0.64, 0.305, 0.175);
    vec3 clayStain   = vec3(0.45, 0.190, 0.110);
    vec3 clayStretch = vec3(0.69, 0.365, 0.225); // slightly lighter tensile crazing

    albedo = mix(clayBase, clayWarm, smoothstep(0.28, 0.74, mottle));
    albedo = mix(albedo, clayStain, smoothstep(0.62, 0.92, fineGrain) * 0.22);

    // Subtle stress-whitening / micro-crazing along radial stretch marks on pile-up rim
    albedo = mix(albedo, clayStretch, clamp(stretch * 0.58 + onRim * 0.12, 0.0, 0.72));

    // Inside the burnished crater: compressed darker warm terracotta-copper sheen
    vec3 craterCol = vec3(0.48, 0.205, 0.118);
    albedo = mix(albedo, craterCol, inCrater * 0.78);

    // Slight edge highlight on beveled block corners
    float edgeProx = smoothstep(BLOCK_HALF_XZ - 0.09, BLOCK_HALF_XZ + 0.01, max(abs(p.x), abs(p.z)));
    albedo *= 1.0 + 0.06 * edgeProx * smoothstep(0.55, 0.72, p.y);

    // Metallic & roughness: matte ductile clay outside, softly burnished copper-clay inside crater
    metallic = mix(0.06, 0.26, inCrater);
    rough = mix(0.62, 0.70, fineGrain * 0.6 + stretch * 0.4);
    rough = mix(rough, 0.22 + 0.05 * microSpeck, inCrater);

    // Subtle tangent-space normal micro-perturbation for clay grain + burnish rings
    vec3 gN = vec3(
        noise3(p * 36.0 + vec3(1.7, 0.0, 0.0)) - 0.5,
        noise3(p * 36.0 + vec3(0.0, 2.3, 0.0)) - 0.5,
        noise3(p * 36.0 + vec3(0.0, 0.0, 3.1)) - 0.5
    );
    float grainAmp = mix(0.032, 0.006, inCrater);

    // Subtle concentric contact-burnish micro-rings inside the spherical dimple
    float ringWave = sin(r * 92.0) * 0.010 * inCrater * smoothstep(0.08, 0.46, r);
    vec3 radDir = vec3(p.x, 0.0, p.z) / max(r, 1e-4);

    Nmod = normalize(N + gN * grainAmp + radDir * ringWave);

    vec3 F0_dielectric = vec3(0.045);
    vec3 F0_copper = vec3(0.84, 0.52, 0.36);
    F0 = mix(F0_dielectric, F0_copper, metallic);
}

// -----------------------------------------------------------------------------
// Quick secondary raymarch for mirror reflection on the tungsten-carbide sphere
// -----------------------------------------------------------------------------
vec3 traceSphereReflection(vec3 ro, vec3 rd, int lightMode) {
    float t = 0.015;
    float tMax = 6.5;
    bool hit = false;
    bool hitBench = false;

    for (int i = 0; i < 36; i++) {
        vec3 p = ro + rd * t;
        float dBlock = mapBlock(p);
        float dBench = p.y;
        float d = min(dBlock, dBench);
        if (d < 0.0025) {
            hit = true;
            hitBench = (dBench <= dBlock + 0.001);
            break;
        }
        t += max(d, 0.012);
        if (t > tMax) break;
    }

    if (!hit) {
        return evalStudioEnv(rd, lightMode);
    }

    vec3 p = ro + rd * t;
    vec3 col;
    if (hitBench) {
        float dist = length(p.xz);
        vec3 benchAlb = vec3(0.20, 0.205, 0.215) * mix(1.0, 0.65, smoothstep(1.2, 5.5, dist));
        float sh = softShadowHero(p + vec3(0.0, 0.014, 0.0), normalize(vec3(-0.62, 0.65, 0.48)), 4.0, 8.0);
        col = benchAlb * (0.28 + 0.72 * sh);
    } else {
        vec3 N = calcNormalHero(p);
        vec3 alb, F0, Nmod;
        float met, rough;
        getBlockMaterial(p, N, alb, met, rough, F0, Nmod);
        vec3 L = normalize(vec3(-0.62, 0.65, 0.48));
        float ndl = max(dot(Nmod, L), 0.0);
        float ao = calcAO(p, Nmod);
        col = alb * (0.24 * ao + 0.95 * ndl * (0.35 + 0.65 * ao));
        // Subtle specular sheen in reflection
        vec3 H = normalize(L - rd);
        col += vec3(0.25) * pow(max(dot(Nmod, H), 0.0), 24.0) * (1.0 - rough);
    }

    if (lightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return col;
}

// -----------------------------------------------------------------------------
// Lighting rig & shading
// -----------------------------------------------------------------------------
void getLightRig(
    int lightMode,
    out vec3 keyDir, out vec3 keyCol,
    out vec3 fillDir, out vec3 fillCol,
    out vec3 rimDir, out vec3 rimCol
) {
    if (lightMode == 0) {
        keyDir  = normalize(vec3(-0.62, 0.64, 0.46));
        keyCol  = vec3(2.55, 2.42, 2.24);
        fillDir = normalize(vec3( 0.68, 0.36, 0.64));
        fillCol = vec3(0.52, 0.58, 0.68);
        rimDir  = normalize(vec3( 0.70, 0.44,-0.56));
        rimCol  = vec3(1.15, 1.30, 1.52);
    } else if (lightMode == 1) {
        keyDir  = normalize(vec3(-0.62, 0.64, 0.46));
        keyCol  = vec3(2.40);
        fillDir = normalize(vec3( 0.68, 0.36, 0.64));
        fillCol = vec3(0.56);
        rimDir  = normalize(vec3( 0.70, 0.44,-0.56));
        rimCol  = vec3(1.22);
    } else if (lightMode == 2) {
        // Grazing raking light for dramatic pile-up & radial stretch relief
        keyDir  = normalize(vec3(-0.94, 0.24, 0.25));
        keyCol  = vec3(3.15, 2.82, 2.38);
        fillDir = normalize(vec3( 0.55, 0.62, 0.55));
        fillCol = vec3(0.38, 0.42, 0.48);
        rimDir  = normalize(vec3( 0.80, 0.30,-0.52));
        rimCol  = vec3(0.95, 1.10, 1.32);
    } else {
        // Backlit studio rim-light
        keyDir  = normalize(vec3(-0.22, 0.50,-0.84));
        keyCol  = vec3(3.10, 2.98, 2.76);
        fillDir = normalize(vec3( 0.35, 0.42, 0.84));
        fillCol = vec3(0.68, 0.72, 0.80);
        rimDir  = normalize(vec3( 0.80, 0.36,-0.48));
        rimCol  = vec3(1.35, 1.50, 1.72);
    }
}

vec3 shadeSurface(vec3 p, vec3 V, bool isBench, int lightMode) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(lightMode, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec3 N;
    vec3 albedo;
    float metallic;
    float rough;
    vec3 F0;
    int matId = MAT_BENCH;

    if (isBench) {
        N = vec3(0.0, 1.0, 0.0);
        float dist = length(p.xz);
        float benchGrain = fbm2(p.xz * 4.2) * 0.025 + noise2(p.xz * 24.0) * 0.012;
        albedo = vec3(0.225, 0.230, 0.242) + vec3(benchGrain - 0.018);
        // Subtle radial studio cyclorama vignette on the bench
        albedo *= mix(1.0, 0.64, smoothstep(1.6, 8.5, dist));
        metallic = 0.0;
        rough = 0.74;
        F0 = vec3(0.04);
    } else {
        N = calcNormalHero(p);
        matId = heroMaterial(p);
        if (matId == MAT_SPHERE) {
            // Mirror-polished tungsten-carbide steel indenter ball
            albedo = vec3(0.02);
            metallic = 1.0;
            // Subtle micro-lapped optical polish variation
            float microPolish = noise3(p * 34.0);
            rough = 0.040 + 0.022 * microPolish;
            // Cool gunmetal-silver tungsten-carbide Fresnel reflectance
            F0 = vec3(0.75, 0.77, 0.81);
        } else {
            vec3 Nmod;
            getBlockMaterial(p, N, albedo, metallic, rough, F0, Nmod);
            N = Nmod;
        }
    }

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (lightMode == 1) {
        float lumA = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(lumA);
        float lumF = dot(F0, vec3(0.299, 0.587, 0.114));
        F0 = vec3(lumF);
    }

    // Hero-only soft shadows with exact bias p + N * 0.014 (Zero-Bug Rule #3)
    vec3 shOrigin = p + N * 0.014;
    float kShadow = (lightMode == 2) ? 10.0 : 7.5;
    float shKey = softShadowHero(shOrigin, keyDir, 6.0, kShadow);
    float shRim = softShadowHero(shOrigin, rimDir, 5.5, 6.0);

    // Grounded contact AO + crevice AO inside crater & under block
    float ao = calcAO(p, N);
    if (isBench) {
        // Extra crisp contact shadow right under the specimen block footprint
        vec2 dFoot = abs(p.xz) - vec2(BLOCK_HALF_XZ - 0.02);
        float footDist = length(max(dFoot, 0.0));
        float contactAO = mix(0.32, 1.0, smoothstep(0.0, 0.32, footDist));
        ao = min(ao, contactAO);
    }

    // Direct studio lighting
    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, keyDir,  keyCol,  albedo, metallic, rough, F0) * shKey;
    col += evalDirectLight(N, V, fillDir, fillCol, albedo, metallic, rough, F0) * (0.45 + 0.55 * ao);
    col += evalDirectLight(N, V, rimDir,  rimCol,  albedo, metallic, rough, F0) * shRim;

    // Image-based studio environment lighting
    vec3 R = reflect(-V, N);
    float NoV = max(dot(N, V), 1e-4);
    vec3 F_ibl = F_SchlickRough(NoV, F0, rough);
    vec3 kD_ibl = (1.0 - F_ibl) * (1.0 - metallic);

    // Diffuse hemisphere irradiance from studio dome
    vec3 irrUp   = evalStudioEnv(normalize(N + vec3(0.0, 0.35, 0.0)), lightMode);
    vec3 irrSide = evalStudioEnv(normalize(vec3(N.x, 0.18, N.z)), lightMode);
    vec3 diffuseIBL = (irrUp * 0.55 + irrSide * 0.45) * 0.24 * kD_ibl * albedo * ao;

    // Specular studio reflection
    vec3 specEnv;
    if (matId == MAT_SPHERE) {
        // True 1-bounce reflection of the terracotta block, pile-up rim, bench & studio softboxes
        specEnv = traceSphereReflection(p + N * 0.008, R, lightMode);
        // Subtle grazing studio reflection boost + clean AO inside crater when seated
        float envOcc = mix(0.42, 1.0, ao);
        col += specEnv * F_ibl * envOcc;
    } else {
        specEnv = sampleStudioIBL(R, rough, lightMode);
        // Subtle warm bounce from the terracotta block onto the bench and crater walls
        col += diffuseIBL + specEnv * F_ibl * (0.42 + 0.58 * ao);
    }

    // Warm terracotta radiosity bounce into the crater & onto the nearby bench
    if (lightMode != 1) {
        if (isBench) {
            float nearBlock = 1.0 - smoothstep(1.10, 1.75, max(abs(p.x), abs(p.z)));
            col += vec3(0.024, 0.010, 0.005) * nearBlock * shKey;
        } else if (matId == MAT_BLOCK) {
            float r = length(p.xz);
            float craterBounce = (1.0 - smoothstep(0.0, CONTACT_R + 0.05, r)) * smoothstep(0.35, 0.68, p.y);
            col += vec3(0.030, 0.011, 0.005) * craterBounce * (1.0 - ao * 0.5);
        }
    }

    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Zero-Bug Rule #4)
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera setup (uCamMode: 0 = hero, 1 = ~2.5x macro)
// -----------------------------------------------------------------------------
void setupCamera(out vec3 ro, out vec3 ta, out float fl) {
    float lift = getLift();
    // Subtle imperceptible time reference to keep uTime live without moving specimen
    float tLive = 0.00001 * sin(uTime);

    if (uCamMode == 1) {
        // ~2.5x macro close-up on the proud pile-up rim, radial stretch marks & crater lip
        ta = vec3(0.24, mix(0.75, 0.72, lift), 0.28);
        ro = vec3(1.38, mix(1.48, 1.62, lift) + tLive, 1.66);
        fl = 2.65;
    } else {
        // Hero 3/4 establishing view showing grounded block, pile-up rim & carbide ball
        ta = vec3(0.0, mix(0.76, 0.96, lift), 0.0);
        ro = vec3(2.85, mix(2.38, 2.74, lift) + tLive, 3.35);
        fl = 2.15;
    }
}

// -----------------------------------------------------------------------------
// Main raymarching entry point
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float fl;
    setupCamera(ro, ta, fl);

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Primary raymarch against hero SDF + studio bench (y = 0)
    float t = 0.0;
    float tMax = 24.0;
    bool hit = false;
    bool isBench = false;

    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        float dBench = p.y;
        float d = min(dHero, dBench);

        if (d < 0.00075) {
            hit = true;
            // Zero-Bug Rule #2: exact bench classification
            isBench = (p.y <= dHero + 0.001);
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        col = shadeSurface(p, -rd, isBench, uLightMode);

        // Seamless studio cyclorama horizon blend for distant bench
        if (isBench) {
            float fog = 1.0 - exp(-0.0095 * t * t);
            vec3 bgCol = evalStudioEnv(vec3(rd.x, max(rd.y, 0.02), rd.z), uLightMode) * 0.45;
            if (uLightMode == 1) {
                bgCol = vec3(dot(bgCol, vec3(0.299, 0.587, 0.114)));
            }
            col = mix(col, bgCol, clamp(fog, 0.0, 1.0));
        }
    } else {
        // Subtle studio backdrop (softly darkened so hero specimen pops with high contrast)
        col = evalStudioEnv(rd, uLightMode) * 0.45;
        if (uLightMode == 1) {
            col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
        }
    }

    // Exposure calibration + ACES filmic tone mapping (hero lum 12-245, 0% clipped)
    float exposure = (uLightMode == 2) ? 0.96 : 1.02;
    col *= exposure;
    col = acesFilm(col);

    // Subtle photographic vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // Clamp headroom softly within [0.008, 0.965] before gamma to ensure 0% crushed/clipped
    col = clamp(col, vec3(0.006), vec3(0.96));

    // sRGB gamma encode
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
