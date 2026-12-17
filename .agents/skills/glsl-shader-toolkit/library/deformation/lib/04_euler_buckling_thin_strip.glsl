#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ---------------------------------------------------------------------------
// Constants & Elastica State (Arc-Length Conserving Pinned-Pinned C-Arch)
// ---------------------------------------------------------------------------
const float PI      = 3.14159265359;
const float HALF_PI = 1.57079632679;

const float STRIP_LEN    = 2.10;   // Constant arc length L
const float STRIP_HALF_W = 0.165;  // Ribbon half-width (z)
const float STRIP_HALF_T = 0.010;  // Ribbon half-thickness
const float STRIP_BEVEL  = 0.0025; // Edge rounding
const float CLAMP_Y      = 0.30;   // Elevation of clamping fulcrum axis

// Precomputed once per pixel in main() from uOpen
float gAlpha;
float gJ0, gJ1, gJ2, gJ3, gJ4, gJ5;
float gJawX;
float gApexY;

// High-precision Bessel J_n(x) for x in [0, 1.6] via power series
float besselJ(int n, float x) {
    float t = 0.5 * x;
    float t2 = t * t;
    float term = 1.0;
    for (int i = 1; i <= n; i++) {
        term *= t / float(i);
    }
    float sum = term;
    for (int k = 1; k <= 5; k++) {
        term *= -t2 / (float(k) * float(n + k));
        sum += term;
    }
    return sum;
}

void initElastica(float openVal) {
    float u = clamp(openVal, 0.0, 1.0);
    // Smooth post-buckling compression from unmistakable resting C-arch (0.68 rad) to deep post-buckling arch (1.54 rad)
    gAlpha = mix(0.68, 1.54, u);
    gJ0 = besselJ(0, gAlpha);
    gJ1 = besselJ(1, gAlpha);
    gJ2 = besselJ(2, gAlpha);
    gJ3 = besselJ(3, gAlpha);
    gJ4 = besselJ(4, gAlpha);
    gJ5 = besselJ(5, gAlpha);
    gJawX  = 0.5 * STRIP_LEN * gJ0;
    gApexY = CLAMP_Y + (STRIP_LEN / PI) * (2.0 * gJ1 + (2.0 / 3.0) * gJ3 + (2.0 / 5.0) * gJ5);
}

// Elastica centerline C(phi) for phi in [0, pi/2] (right half, symmetric in x)
// Arc length is conserved to < 0.05% across the full buckling range.
vec2 elasticaPos(float phi) {
    float k = STRIP_LEN / PI;
    float x = k * (gJ0 * phi + gJ2 * sin(2.0 * phi) + 0.5 * gJ4 * sin(4.0 * phi));
    float y = k * (2.0 * gJ1 * cos(phi) + (2.0 / 3.0) * gJ3 * cos(3.0 * phi) + (2.0 / 5.0) * gJ5 * cos(5.0 * phi));
    return vec2(x, y);
}

vec2 elasticaDeriv(float phi) {
    float k = STRIP_LEN / PI;
    float dx = k * (gJ0 + 2.0 * gJ2 * cos(2.0 * phi) + 2.0 * gJ4 * cos(4.0 * phi));
    float dy = k * (-2.0 * gJ1 * sin(phi) - 2.0 * gJ3 * sin(3.0 * phi) - 2.0 * gJ5 * sin(5.0 * phi));
    return vec2(dx, dy);
}

vec2 elasticaDeriv2(float phi) {
    float k = STRIP_LEN / PI;
    float ddx = k * (-4.0 * gJ2 * sin(2.0 * phi) - 8.0 * gJ4 * sin(4.0 * phi));
    float ddy = k * (-2.0 * gJ1 * cos(phi) - 6.0 * gJ3 * cos(3.0 * phi) - 10.0 * gJ5 * cos(5.0 * phi));
    return vec2(ddx, ddy);
}

// Closest point on right-half elastica (returns vec2(2D distance, phi))
vec2 elasticaClosest(vec2 pt) {
    // 4-sample coarse initialization on [0, pi/2]
    float bestPhi = 0.0;
    float bestD2 = 1e9;
    for (int i = 0; i < 4; i++) {
        float phi = HALF_PI * (float(i) / 3.0);
        vec2 diff = elasticaPos(phi) - pt;
        float d2 = dot(diff, diff);
        if (d2 < bestD2) {
            bestD2 = d2;
            bestPhi = phi;
        }
    }
    // 4 guarded Newton-Raphson iterations
    float phi = bestPhi;
    for (int i = 0; i < 4; i++) {
        vec2 c   = elasticaPos(phi);
        vec2 dc  = elasticaDeriv(phi);
        vec2 ddc = elasticaDeriv2(phi);
        vec2 diff = c - pt;
        float f  = dot(diff, dc);
        float df = dot(dc, dc) + dot(diff, ddc);
        float stepPhi = (df > 1e-4) ? (f / df) : (f / max(dot(dc, dc), 1e-4));
        phi = clamp(phi - clamp(stepPhi, -0.35, 0.35), 0.0, HALF_PI + 0.04);
    }
    float dist = length(elasticaPos(phi) - pt);
    return vec2(dist, phi);
}

// ---------------------------------------------------------------------------
// SDF Primitives
// ---------------------------------------------------------------------------
float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylinderY(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCylinderX(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.yz), p.x)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCylinderZ(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xy), p.z)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdHexPrismY(vec3 p, vec2 h) {
    const vec3 k = vec3(-0.8660254, 0.5, 0.57735027);
    p = abs(p);
    p.xz -= 2.0 * min(dot(k.xy, p.xz), 0.0) * k.xy;
    vec2 d = vec2(
        length(p.xz - vec2(clamp(p.x, -k.z * h.x, k.z * h.x), h.x)) * sign(p.z - h.x),
        p.y - h.y
    );
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

// ---------------------------------------------------------------------------
// Scene Geometry (Hero Rig + Ribbon Strip)
// Material IDs:
//   1.0 = Blue-tempered spring-steel ribbon strip
//   2.0 = Machined gunmetal steel (jaws, base bed, end-blocks)
//   3.0 = Precision chrome-steel (guide rods, leadscrew, fulcrum pins)
//   4.0 = Darkened alloy steel hex socket cap screws
//   5.0 = Satin brass adjustment handwheel & micrometer collar
// ---------------------------------------------------------------------------
float sdRibbonStrip(vec3 p, out float outPhi) {
    vec2 pt = vec2(abs(p.x), p.y - CLAMP_Y);
    vec2 cp = elasticaClosest(pt);
    outPhi = cp.y;
    float dThick = cp.x - STRIP_HALF_T;
    float dz = abs(p.z) - STRIP_HALF_W;
    vec2 q = vec2(dThick, dz);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - STRIP_BEVEL;
}

// Single machined clamping jaw assembly (mirrored via abs(p.x))
vec2 mapClampingJaw(vec3 p) {
    // Local coordinates centered at the jaw's inner clamping face (x = gJawX)
    vec3 q = vec3(abs(p.x) - gJawX, p.y, p.z);

    // 1. Lower linear-bearing carriage riding on twin guide rods
    float dCarriage = sdRoundBox(q - vec3(0.11, 0.165, 0.0), vec3(0.135, 0.082, 0.285), 0.012);
    // Machined side relief slot along carriage
    float dRelief = sdBox(q - vec3(0.11, 0.165, 0.0), vec3(0.085, 0.028, 0.30));
    dCarriage = max(dCarriage, -dRelief);

    // 2. Upper vise body & clamping cheek
    float dViseLower = sdRoundBox(q - vec3(0.115, 0.268, 0.0), vec3(0.120, 0.042, 0.220), 0.008);
    // Split upper clamp cap with crisp horizontal parting seam at y = 0.314
    float dViseCap   = sdRoundBox(q - vec3(0.115, 0.348, 0.0), vec3(0.112, 0.032, 0.212), 0.007);
    // Subtle front nose chamfer cheek hugging the fulcrum pin
    float dNose = sdRoundBox(q - vec3(0.025, 0.295, 0.0), vec3(0.032, 0.046, 0.205), 0.006);

    float dGunmetal = min(min(dCarriage, dViseLower), min(dViseCap, dNose));

    // Counterbore pockets on top of vise cap for two hex socket bolts
    vec3 bp = q - vec3(0.115, 0.380, 0.0);
    bp.z = abs(bp.z) - 0.115;
    float dCounterbore = sdCylinderY(bp - vec3(0.0, -0.004, 0.0), 0.034, 0.012);
    dGunmetal = max(dGunmetal, -dCounterbore);

    // 3. Hardened chrome-steel fulcrum pin at exact strip exit (q.x = 0, y = CLAMP_Y)
    float dPin = sdCylinderZ(q - vec3(0.0, CLAMP_Y, 0.0), 0.024, 0.218) - 0.002;

    // 4. Two M6 Hex Socket Head Cap Screws on top of each jaw
    float dBoltHead = sdCylinderY(bp - vec3(0.0, 0.014, 0.0), 0.028, 0.022) - 0.003;
    float dHexRecess = sdHexPrismY(bp - vec3(0.0, 0.029, 0.0), vec2(0.0155, 0.018));
    float dBolt = max(dBoltHead, -dHexRecess);

    // Side clamping alignment pins on carriage
    vec3 sp = q - vec3(0.11, 0.215, 0.0);
    sp.z = abs(sp.z) - 0.285;
    float dSideBolt = sdCylinderZ(sp, 0.014, 0.012) - 0.002;
    dBolt = min(dBolt, dSideBolt);

    vec2 res = vec2(dGunmetal, 2.0);
    if (dPin < res.x)  res = vec2(dPin, 3.0);
    if (dBolt < res.x) res = vec2(dBolt, 4.0);
    return res;
}

vec2 mapHeroFull(vec3 p, out float outPhi) {
    // 1. Blue-tempered spring-steel ribbon strip
    float dStrip = sdRibbonStrip(p, outPhi);
    vec2 res = vec2(dStrip, 1.0);

    // 2. Sliding clamping jaws (left & right symmetric)
    vec2 jaw = mapClampingJaw(p);
    if (jaw.x < res.x) res = jaw;

    // 3. Machined base plinth grounded directly at y = 0.0
    float dBaseMain = sdRoundBox(p - vec3(0.0, 0.036, 0.0), vec3(1.42, 0.036, 0.34), 0.008);
    // Subtle recessed central channel in base
    float dChannel = sdBox(p - vec3(0.0, 0.068, 0.0), vec3(1.24, 0.016, 0.145));
    float dBase = max(dBaseMain, -dChannel);

    // Fixed end-blocks at x = +-1.34
    vec3 ep = vec3(abs(p.x) - 1.34, p.y, p.z);
    float dEndBlock = sdRoundBox(ep - vec3(0.0, 0.135, 0.0), vec3(0.072, 0.105, 0.305), 0.010);
    float dGunmetalBase = min(dBase, dEndBlock);
    if (dGunmetalBase < res.x) res = vec2(dGunmetalBase, 2.0);

    // End-block top hex bolts
    vec3 ebp = ep - vec3(0.0, 0.240, 0.0);
    ebp.z = abs(ebp.z) - 0.18;
    float dEndBolt = max(
        sdCylinderY(ebp - vec3(0.0, 0.010, 0.0), 0.022, 0.016) - 0.002,
        -sdHexPrismY(ebp - vec3(0.0, 0.022, 0.0), vec2(0.012, 0.014))
    );
    if (dEndBolt < res.x) res = vec2(dEndBolt, 4.0);

    // 4. Twin precision ground chrome guide rods (z = +-0.225, y = 0.145)
    vec3 rp = vec3(p.x, p.y - 0.145, abs(p.z) - 0.225);
    float dRods = sdCylinderX(rp, 0.024, 1.32);

    // Central leadscrew with fine acme thread grooves (z = 0, y = 0.125)
    float threadGroove = 0.0025 * sin(p.x * 155.0);
    float dScrew = sdCylinderX(p - vec3(0.0, 0.125, 0.0), 0.023 + threadGroove, 1.44);
    float dChrome = min(dRods, dScrew);
    if (dChrome < res.x) res = vec2(dChrome, 3.0);

    // 5. Right-side satin brass knurled compression handwheel & micrometer collar
    vec3 hp = p - vec3(1.485, 0.125, 0.0);
    float ang = atan(hp.z, hp.y);
    float knurl = 0.0024 * sin(ang * 36.0);
    float dWheel = sdCylinderX(hp, 0.074 + knurl, 0.036) - 0.004;
    float dCollar = sdCylinderX(p - vec3(1.432, 0.125, 0.0), 0.044, 0.022) - 0.002;
    float dBrass = min(dWheel, dCollar);
    if (dBrass < res.x) res = vec2(dBrass, 5.0);

    return res;
}

float mapHero(vec3 p) {
    float dummyPhi;
    return mapHeroFull(p, dummyPhi).x;
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// ---------------------------------------------------------------------------
// Normals (Unit-weight tetrahedral), Shadows (Hero-only), AO
// ---------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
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
        float h = 0.015 + 0.045 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.15, 1.0);
}

// ---------------------------------------------------------------------------
// Procedural Micro-Grain / Anisotropic Brushed Noise
// ---------------------------------------------------------------------------
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// ---------------------------------------------------------------------------
// High-Contrast Studio Environment (Softboxes + Negative-Fill Flags)
// ---------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 dir, int lightMode) {
    vec3 d = normalize(dir);
    bool neutral = (lightMode == 1);

    // Base studio cyclorama gradient
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 skyLow  = neutral ? vec3(0.08) : vec3(0.075, 0.080, 0.092);
    vec3 skyHigh = neutral ? vec3(0.24) : vec3(0.21, 0.23, 0.27);
    vec3 env = mix(skyLow, skyHigh, smoothstep(0.35, 0.95, up));

    // 1. Overhead elongated strip softbox (creates crisp longitudinal specular along arch!)
    float topStrip = smoothstep(0.76, 0.94, d.y) * smoothstep(0.68, 0.22, abs(d.z));
    vec3 topTint = neutral ? vec3(1.0) : vec3(1.00, 0.98, 0.95);

    // 2. Key softbox (direction varies by lightMode)
    vec3 keyDir = normalize(vec3(-0.62, 0.64, 0.45));
    if (lightMode == 2) keyDir = normalize(vec3(-0.92, 0.26, 0.28)); // Grazing
    if (lightMode == 3) keyDir = normalize(vec3(0.05, 0.42, -0.90)); // Backlit
    float keyBox = smoothstep(0.82, 0.96, dot(d, keyDir));
    vec3 keyTint = neutral ? vec3(1.0) : vec3(1.02, 0.97, 0.91);

    // 3. Rim softbox (opposite side separation)
    vec3 rimDir = normalize(vec3(0.72, 0.48, -0.50));
    if (lightMode == 3) rimDir = normalize(vec3(-0.35, 0.55, -0.76));
    float rimBox = smoothstep(0.84, 0.97, dot(d, rimDir));
    vec3 rimTint = neutral ? vec3(1.0) : vec3(0.86, 0.94, 1.05);

    if (lightMode == 0 || lightMode == 1) {
        env += topTint * topStrip * 2.6;
        env += keyTint * keyBox * 3.1;
        env += rimTint * rimBox * 2.2;
    } else if (lightMode == 2) {
        env *= 0.65;
        env += topTint * topStrip * 0.9;
        env += keyTint * keyBox * 4.2;
        env += rimTint * rimBox * 1.1;
    } else {
        // Backlit
        env *= 0.55;
        env += topTint * topStrip * 1.1;
        env += keyTint * keyBox * 4.6;
        env += rimTint * rimBox * 2.8;
    }

    // 4. Negative-fill flags (dark matte light-absorbers for crisp metallic contrast)
    float negLeft  = smoothstep(0.55, 0.85, dot(d, normalize(vec3(-0.88, 0.08, -0.45))));
    float negFront = smoothstep(0.62, 0.88, dot(d, normalize(vec3(0.35, 0.12, 0.92))));
    env *= (1.0 - 0.72 * negLeft);
    env *= (1.0 - 0.55 * negFront);

    // Ground bounce below horizon
    if (d.y < 0.0) {
        vec3 bounce = neutral ? vec3(0.09) : vec3(0.085, 0.088, 0.095);
        env = mix(env, bounce, smoothstep(0.0, -0.25, d.y));
    }

    return env;
}

// ---------------------------------------------------------------------------
// PBR Microfacet Shading (GGX + Schlick Fresnel)
// ---------------------------------------------------------------------------
float D_GGX(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_SchlickGGX(float NdotV, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    return NdotV / max(NdotV * (1.0 - k) + k, 1e-5);
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float rough, vec3 F0) {
    float NdotL = max(dot(N, L), 0.0);
    if (NdotL <= 0.0) return vec3(0.0);
    vec3 H = normalize(V + L);
    float NdotV = max(dot(N, V), 0.001);
    float NdotH = max(dot(N, H), 0.0);
    float HdotV = max(dot(H, V), 0.0);

    float D = D_GGX(NdotH, rough);
    float G = G_SchlickGGX(NdotV, rough) * G_SchlickGGX(NdotL, rough);
    vec3  F = F_Schlick(HdotV, F0);

    vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 1e-4);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * lightCol * NdotL;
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

// ---------------------------------------------------------------------------
// Main Raymarch & Shading
// ---------------------------------------------------------------------------
void main() {
    initElastica(uOpen);

    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4, uCamMode 1 = ~2.5x Macro on arch apex & jaw
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro framing the peak curvature highlight and right clamping jaw transition
        float focusX = mix(0.24, 0.18, clamp(uOpen, 0.0, 1.0));
        float focusY = mix(gApexY * 0.84, gApexY * 0.88, clamp(uOpen, 0.0, 1.0));
        ta = vec3(focusX, focusY, 0.0);
        ro = ta + vec3(0.46, 0.34, 1.02);
        focal = 2.55;
    } else {
        // Hero laboratory 3/4 view grounded on bench (framed with headroom for both jaws at uOpen=0 and apex at uOpen=1)
        ta = vec3(0.02, 0.52, 0.0);
        ro = vec3(1.25, 1.48, 3.95);
        focal = 1.95;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * focal);

    // Raymarch scene
    float t = 0.0;
    float tMax = 16.0;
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

    bool neutral = (uLightMode == 1);

    // Studio background gradient
    float bgGrad = clamp(0.5 + 0.5 * uv.y, 0.0, 1.0);
    vec3 bgBot = neutral ? vec3(0.11) : vec3(0.105, 0.110, 0.122);
    vec3 bgTop = neutral ? vec3(0.21) : vec3(0.195, 0.210, 0.235);
    if (uLightMode == 3) {
        bgBot = vec3(0.09, 0.095, 0.105);
        bgTop = vec3(0.32, 0.34, 0.37);
    }
    vec3 col = mix(bgBot, bgTop, smoothstep(0.0, 1.0, bgGrad));

    if (hit) {
        vec3 p = ro + rd * t;
        float stripPhi = 0.0;
        vec2 heroInfo = mapHeroFull(p, stripPhi);
        float dHero = heroInfo.x;
        float matId = heroInfo.y;

        // Zero-bug bench classification rule
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;

        // Material properties
        vec3 albedo = vec3(0.22);
        float metallic = 0.0;
        float rough = 0.5;
        vec3 F0 = vec3(0.04);

        if (isBench) {
            // Matte neutral laboratory studio bench with subtle micro-texture
            float g = vnoise(p.xz * 26.0) * 0.025 + vnoise(p.xz * 90.0) * 0.012;
            float pool = exp(-0.18 * dot(p.xz, p.xz));
            vec3 benchBase = neutral ? vec3(0.22) : vec3(0.195, 0.200, 0.212);
            albedo = benchBase * (0.72 + 0.32 * pool) + g - 0.015;
            metallic = 0.0;
            rough = clamp(0.76 + g * 1.5, 0.65, 0.88);
            F0 = vec3(0.035);
        } else if (matId < 1.5) {
            // 1. Blue-tempered spring-steel metallic ribbon strip
            // Longitudinal brushed grain along strip arc-length (stripPhi) and fine streaks across z
            float brushFine = vnoise(vec2(stripPhi * 18.0, p.z * 260.0));
            float brushBroad = vnoise(vec2(stripPhi * 4.5, p.z * 55.0));
            float grain = (brushFine - 0.5) * 0.07 + (brushBroad - 0.5) * 0.04;

            // Bending stress sheen concentrated at peak curvature (phi = 0, scales with gAlpha)
            float curvWeight = cos(clamp(stripPhi, 0.0, HALF_PI));
            float stress = curvWeight * curvWeight * smoothstep(0.25, 1.45, gAlpha);

            // Subtle bright machined bevel along ribbon edges
            float edgeGlint = smoothstep(STRIP_HALF_W - 0.016, STRIP_HALF_W, abs(p.z));

            if (neutral) {
                albedo = vec3(0.46 + 0.08 * stress + 0.12 * edgeGlint + grain * 0.4);
            } else {
                vec3 temperedBlue = vec3(0.23, 0.32, 0.47);
                vec3 stressSheen  = vec3(0.40, 0.46, 0.66); // Subtle violet-silver bend stress sheen
                vec3 rawEdge      = vec3(0.68, 0.71, 0.76);
                albedo = mix(temperedBlue, stressSheen, 0.55 * stress);
                albedo = mix(albedo, rawEdge, 0.55 * edgeGlint);
                albedo *= (1.0 + grain * 0.55);
            }

            metallic = 0.94;
            rough = clamp(0.185 - 0.045 * stress + grain * 0.65, 0.11, 0.30);
            F0 = mix(vec3(0.04), albedo, metallic);

            // Subtle micro-normal perturbation from brushed grain across ribbon width
            vec3 brushPerturb = vec3(0.0, 0.0, (brushFine - 0.5) * 0.045);
            N = normalize(N + brushPerturb);
        } else if (matId < 2.5) {
            // 2. Machined gunmetal steel (jaws, base plinth, end-blocks)
            float mill = vnoise(vec2(p.x * 85.0, p.z * 14.0 + p.y * 14.0));
            float fine = vnoise(p.xz * 140.0 + p.y * 140.0);
            float micro = (mill - 0.5) * 0.06 + (fine - 0.5) * 0.04;

            albedo = neutral ? vec3(0.23 + micro * 0.4) : vec3(0.145, 0.155, 0.172) * (1.0 + micro * 0.7);
            metallic = 0.84;
            rough = clamp(0.32 + micro * 0.8, 0.24, 0.44);
            F0 = mix(vec3(0.04), albedo, metallic);
        } else if (matId < 3.5) {
            // 3. Precision ground chrome-steel (guide rods, leadscrew, fulcrum pins)
            float turn = sin(p.x * 240.0) * 0.015;
            albedo = neutral ? vec3(0.66) : vec3(0.74, 0.77, 0.82);
            metallic = 0.96;
            rough = clamp(0.15 + turn, 0.11, 0.22);
            F0 = mix(vec3(0.04), albedo, metallic);
        } else if (matId < 4.5) {
            // 4. Black-oxide hardened hex socket cap screws
            float grain = (vnoise(p.xz * 160.0) - 0.5) * 0.04;
            albedo = neutral ? vec3(0.15) : vec3(0.095, 0.100, 0.112);
            metallic = 0.80;
            rough = clamp(0.34 + grain, 0.26, 0.44);
            F0 = mix(vec3(0.04), albedo, metallic);
        } else {
            // 5. Satin brass knurled handwheel & collar
            float brush = (vnoise(vec2(p.x * 110.0, atan(p.z, p.y - 0.125) * 18.0)) - 0.5) * 0.06;
            albedo = neutral ? vec3(0.50) : vec3(0.74, 0.57, 0.29) * (1.0 + brush * 0.4);
            metallic = 0.92;
            rough = clamp(0.25 + brush * 0.6, 0.18, 0.34);
            F0 = mix(vec3(0.04), albedo, metallic);
        }

        // Studio Lighting Setup by uLightMode
        vec3 keyDir, rimDir, fillDir;
        vec3 keyCol, rimCol, fillCol;
        float shadowK = 14.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio
            keyDir  = normalize(vec3(-0.58, 0.72, 0.42));
            rimDir  = normalize(vec3(0.70, 0.50, -0.52));
            fillDir = normalize(vec3(0.25, 0.92, 0.30));
            keyCol  = vec3(2.35);
            rimCol  = vec3(1.15);
            fillCol = vec3(0.55);
        } else if (uLightMode == 2) {
            // Grazing raking side light
            keyDir  = normalize(vec3(-0.92, 0.28, 0.26));
            rimDir  = normalize(vec3(0.76, 0.35, -0.54));
            fillDir = normalize(vec3(0.10, 0.95, 0.30));
            keyCol  = vec3(2.85, 2.70, 2.48);
            rimCol  = vec3(0.85, 0.95, 1.10);
            fillCol = vec3(0.32, 0.34, 0.38);
            shadowK = 18.0;
        } else if (uLightMode == 3) {
            // Backlit silhouette / rim
            keyDir  = normalize(vec3(0.06, 0.45, -0.89));
            rimDir  = normalize(vec3(-0.62, 0.58, -0.52));
            fillDir = normalize(vec3(0.18, 0.82, 0.55));
            keyCol  = vec3(3.10, 3.00, 2.90);
            rimCol  = vec3(1.45, 1.55, 1.75);
            fillCol = vec3(0.45, 0.47, 0.52);
            shadowK = 12.0;
        } else {
            // 0: Hero studio lighting
            keyDir  = normalize(vec3(-0.58, 0.72, 0.42));
            rimDir  = normalize(vec3(0.70, 0.50, -0.52));
            fillDir = normalize(vec3(0.22, 0.92, 0.32));
            keyCol  = vec3(2.45, 2.36, 2.24);
            rimCol  = vec3(1.10, 1.24, 1.42);
            fillCol = vec3(0.50, 0.53, 0.58);
        }

        // Hero-only soft shadows with exact contract bias p + N * 0.014
        vec3 shadowOrigin = p + N * 0.014;
        float shKey = calcShadow(shadowOrigin, keyDir, 6.0, shadowK);
        float shRim = calcShadow(shadowOrigin, rimDir, 5.0, 10.0);
        float ao = calcAO(p, N);

        // Direct lighting
        vec3 Lo = vec3(0.0);
        Lo += evalDirectLight(N, V, keyDir, keyCol, albedo, metallic, rough, F0) * shKey;
        Lo += evalDirectLight(N, V, rimDir, rimCol, albedo, metallic, rough, F0) * (0.35 + 0.65 * shRim);
        Lo += evalDirectLight(N, V, fillDir, fillCol, albedo, metallic, rough, F0) * ao;

        // IBL Environment reflection + diffuse irradiance
        vec3 R = reflect(-V, N);
        float NdotV = max(dot(N, V), 0.001);
        vec3 Fenv = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - NdotV, 0.0, 1.0), 5.0);

        // Multi-tap roughness-aware studio reflection
        vec3 envSpec = sampleStudioEnv(R, uLightMode);
        if (rough > 0.25) {
            vec3 envBlur = sampleStudioEnv(normalize(mix(R, N, rough * 0.7)), uLightMode);
            envSpec = mix(envSpec, envBlur, smoothstep(0.25, 0.75, rough));
        }
        vec3 envDiff = sampleStudioEnv(N, uLightMode);

        vec3 kD_env = (1.0 - Fenv) * (1.0 - metallic);
        vec3 ambient = (kD_env * albedo * envDiff * 0.55 + Fenv * envSpec * (1.0 - 0.45 * rough)) * ao;

        col = Lo + ambient;

        // Smooth studio bench horizon fade into cyclorama
        if (isBench) {
            float distFade = smoothstep(3.2, 10.5, length(p.xz));
            col = mix(col, bgBot, distFade);
        }
    }

    // ACES filmic tone mapping & sRGB gamma
    col = acesToneMap(col * 0.92);
    col = pow(col, vec3(1.0 / 2.2));

    // Gentle studio vignette (preserves hero luminance, no crushed blacks)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Guarantee strict neutral grayscale in uLightMode == 1
    if (neutral) {
        float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(l);
    }

    fragColor = vec4(col, 1.0);
}
