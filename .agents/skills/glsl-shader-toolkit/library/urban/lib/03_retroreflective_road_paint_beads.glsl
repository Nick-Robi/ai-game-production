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
// Constants & Hashing
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float COUPON_H = 0.24;
const vec2 COUPON_HALF = vec2(0.92, 0.62);
const float STRIPE_ANGLE = 0.24; // ~13.8 deg diagonal across coupon
const float STRIPE_HALF_W = 0.175;
const float STRIPE_THICK = 0.024;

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

float valueNoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        v += a * valueNoise(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// Voronoi returning (F1 dist, F2 - F1 edge dist, cell ID hash)
vec3 voronoi(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md1) {
                md2 = md1;
                md1 = d;
                id = hash12(n + g + vec2(13.7, 7.3));
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    return vec3(sqrt(md1), sqrt(md2) - sqrt(md1), id);
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Coordinate Helpers: Stripe Frame & Asphalt Surface Height
// -----------------------------------------------------------------------------
vec2 toStripeUV(vec2 xz) {
    return rot2(STRIPE_ANGLE) * xz;
}

// Organic molten edge distance to thermoplastic stripe (< 0 inside stripe)
float stripeEdgeDist(vec2 uv) {
    float wobble = (valueNoise(vec2(uv.y * 9.5, 2.3)) - 0.5) * 0.014
                 + (valueNoise(vec2(uv.y * 28.0, 9.1)) - 0.5) * 0.004;
    return abs(uv.x) - (STRIPE_HALF_W + wobble);
}

// Asphalt aggregate micro-height (evaluated cheaply for SDF & shading)
vec3 evalAsphaltTop(vec2 xz) {
    vec3 vCoarse = voronoi(xz * 15.0);
    vec3 vFine = voronoi(xz * 36.0 + vec2(4.2, 8.7));
    float grit = valueNoise(xz * 85.0);

    // Crushed stone tops are plateaued, crevices between stones dip down
    float stoneMask = smoothstep(0.03, 0.16, vCoarse.y);
    float fineMask = smoothstep(0.03, 0.18, vFine.y);
    float h = stoneMask * (0.55 + 0.35 * vCoarse.z)
            + fineMask * 0.22 * (0.4 + 0.6 * vFine.z)
            + grit * 0.10;
    // Returns (height in [0..1], stoneMask, stoneID)
    return vec3(clamp(h, 0.0, 1.0), stoneMask, vCoarse.z);
}

// Raised thermoplastic surface height at stripe UV
float evalStripeHeight(vec2 uv, float edgeDist, float asphaltH) {
    // Smooth molten meniscus profile: thick rounded lip + slight pillow crown
    float inside = smoothstep(0.012, -0.018, edgeDist);
    float edgeBead = exp(-pow((edgeDist + 0.016) / 0.016, 2.0)) * 0.0035;
    float screedWave = (valueNoise(vec2(uv.x * 48.0, uv.y * 5.0)) - 0.5) * 0.0018;
    float macroUndul = (valueNoise(uv * 8.0) - 0.5) * 0.0022;
    // Paint bridges over asphalt pockets, conforming slightly (~30%) to coarse bumps
    float baseH = COUPON_H + (asphaltH - 0.5) * 0.004;
    return baseH + inside * (STRIPE_THICK + edgeBead + screedWave + macroUndul);
}

// -----------------------------------------------------------------------------
// Spherical Glass Retroreflective Bead Field (2 SDF Layers)
// -----------------------------------------------------------------------------
struct BeadHit {
    float dist;
    vec3 center;
    float radius;
    float id;
    float embed; // fraction embedded (0.52..0.68)
};

// Evaluates nearest spherical glass bead in a jittered grid layer
BeadHit evalBeadLayer(vec3 p, vec2 uv, float cellSize, float rMin, float rMax, float density, float seedOffset, float baseTopY) {
    BeadHit bh;
    bh.dist = 1e5;
    bh.center = vec3(0.0);
    bh.radius = rMin;
    bh.id = 0.0;
    bh.embed = 0.58;

    vec2 g = uv / cellSize;
    vec2 cell = floor(g);
    vec2 f = fract(g);

    // Check 3x3 neighborhood so adjacent spheres never clip at cell boundaries
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 off = vec2(float(i), float(j));
            vec2 cid = cell + off;
            vec3 rnd = hash32(cid + vec2(seedOffset, seedOffset * 1.73));

            // Jitter kept well inside cell so spheres don't overlap excessively
            vec2 beadUV = (cid + 0.18 + 0.64 * rnd.xy) * cellSize;
            float eDist = stripeEdgeDist(beadUV);

            // Most beads sit on the yellow stripe; a small fraction spill onto adjacent asphalt
            bool onStripe = (eDist < -0.006);
            bool stray = (eDist >= -0.006 && eDist < 0.055 && rnd.z < 0.10);
            if (!onStripe && !stray) continue;
            if (onStripe && rnd.z > density) continue;

            // Keep beads inside coupon top bevel perimeter
            vec2 beadXZ = rot2(-STRIPE_ANGLE) * beadUV;
            if (abs(beadXZ.x) > COUPON_HALF.x - 0.048 || abs(beadXZ.y) > COUPON_HALF.y - 0.048) {
                continue;
            }

            float rad = mix(rMin, rMax, hash12(cid + vec2(seedOffset * 3.1, 19.4)));
            float embed = mix(0.50, 0.66, hash12(cid + vec2(7.7, seedOffset * 2.3)));

            float surfaceY;
            if (onStripe) {
                surfaceY = baseTopY;
            } else {
                // Stray bead resting on asphalt
                surfaceY = COUPON_H - 0.001;
                embed = 0.38;
            }

            // Center Y placed so (1 - embed) of diameter protrudes above paint
            // If embed = 0.58, center is at surfaceY - (0.58 - 0.5)*2*rad = surfaceY - 0.16*rad
            float cy = surfaceY - (embed - 0.5) * 2.0 * rad;
            vec3 bc = vec3(beadXZ.x, cy, beadXZ.y);
            float d = length(p - bc) - rad;
            if (d < bh.dist) {
                bh.dist = d;
                bh.center = bc;
                bh.radius = rad;
                bh.id = hash12(cid + vec2(seedOffset + 41.2, 11.9));
                bh.embed = embed;
            }
        }
    }
    return bh;
}

// -----------------------------------------------------------------------------
// Hero SDF: Bevel-Cut Asphalt Coupon + Raised Thermoplastic Stripe + Glass Beads
// -----------------------------------------------------------------------------
float sdCouponBase(vec3 p) {
    // Centered at y = COUPON_H * 0.5, resting cleanly on y = 0.0
    vec3 q = p - vec3(0.0, COUPON_H * 0.5, 0.0);
    vec3 b = vec3(COUPON_HALF.x, COUPON_H * 0.5, COUPON_HALF.y);
    float r = 0.006;
    vec3 d = abs(q) - (b - r);
    float dBox = length(max(d, 0.0)) + min(max(d.x, max(d.y, d.z)), 0.0) - r;

    // 45-degree museum saw-cut bevel around top perimeter (bevel width ~0.036)
    float bevelW = 0.036;
    float edgeX = abs(p.x) - (COUPON_HALF.x - bevelW);
    float edgeZ = abs(p.z) - (COUPON_HALF.y - bevelW);
    float dBevel = (p.y - COUPON_H + max(edgeX, edgeZ)) * 0.70710678;

    // Slight crisp chamfer on bottom contact edge so it grounds naturally without sharp aliasing
    float dBotBevel = (-p.y + max(abs(p.x) - (COUPON_HALF.x - 0.008), abs(p.z) - (COUPON_HALF.y - 0.008))) * 0.70710678;

    float dCut = smax(dBox, dBevel, 0.005);
    dCut = smax(dCut, dBotBevel, 0.003);
    return dCut;
}

float mapHero(vec3 p) {
    // Bounding box early-out for speed
    vec3 qB = abs(p - vec3(0.0, COUPON_H * 0.55, 0.0)) - vec3(COUPON_HALF.x + 0.08, COUPON_H * 0.65 + 0.08, COUPON_HALF.y + 0.08);
    float dBound = length(max(qB, 0.0)) + min(max(qB.x, max(qB.y, qB.z)), 0.0);
    if (dBound > 0.08) return dBound + 0.02;

    float dCoupon = sdCouponBase(p);

    // Asphalt relief: strongest on top face, lighter sliced-aggregate micro-relief on sawn sides
    float topMask = smoothstep(COUPON_H - 0.045, COUPON_H - 0.005, p.y);
    vec3 asp = evalAsphaltTop(p.xz);
    float sidePits = voronoi(vec2(p.x + p.z, p.y) * 22.0).y;
    float sideDisp = (smoothstep(0.04, 0.18, sidePits) - 0.75) * 0.0035;
    float topDisp = (asp.x - 0.55) * 0.011;
    dCoupon -= mix(sideDisp, topDisp, topMask);

    // Raised molten thermoplastic road stripe on top of coupon
    vec2 uv = toStripeUV(p.xz);
    float eDist = stripeEdgeDist(uv);
    float dHero = dCoupon;

    if (p.y > COUPON_H - 0.05 && eDist < 0.09) {
        float stripeY = evalStripeHeight(uv, eDist, asp.x);

        // Extruded molten stripe slab clipped neatly to coupon top perimeter
        float clipX = abs(p.x) - (COUPON_HALF.x - 0.032);
        float clipZ = abs(p.z) - (COUPON_HALF.y - 0.032);
        float dClip = max(clipX, clipZ);

        float dStripeXZ = smax(eDist, dClip, 0.008);
        float dStripeY = p.y - stripeY;
        float dStripeBot = (COUPON_H - 0.012) - p.y;

        vec2 w = vec2(dStripeXZ, max(dStripeY, dStripeBot));
        float dStripe = length(max(w, 0.0)) + min(max(w.x, w.y), 0.0) - 0.004;

        dHero = smin(dCoupon, dStripe, 0.005);

        // Physically embedded spherical glass beads near the top surface
        if (p.y > COUPON_H - 0.02 && p.y < COUPON_H + STRIPE_THICK + 0.035) {
            float approxTop = COUPON_H + STRIPE_THICK + 0.001;
            BeadHit b1 = evalBeadLayer(p, uv, 0.034, 0.0072, 0.0108, 0.86, 1.0, approxTop);
            BeadHit b2 = evalBeadLayer(p, uv, 0.022, 0.0044, 0.0068, 0.78, 17.5, approxTop);
            float dBeads = min(b1.dist, b2.dist);
            // Crisp join so each glass sphere retains its true spherical meniscus
            dHero = smin(dHero, dBeads, 0.0012);
        }
    }

    return dHero * 0.75;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Normals, Soft Shadow & AO (Zero-Bug Rules Enforced)
// -----------------------------------------------------------------------------
// Unit-weight tetrahedral normals
vec3 calcHeroNormal(vec3 p) {
    const float e = 0.00045;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow: res = min(res, k*h/t), no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0006) return 0.0;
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
        float h = 0.012 + 0.032 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.15, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky with Softboxes + Negative-Fill Flags
// -----------------------------------------------------------------------------
vec3 sampleStudioSky(vec3 dir, int mode) {
    vec3 d = normalize(dir);
    float up = clamp(d.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 baseCol;
    if (mode == 1) {
        // Pure neutral grayscale studio
        baseCol = mix(vec3(0.085), vec3(0.24), smoothstep(-0.1, 0.85, up));
    } else if (mode == 2) {
        // Grazing: darker overhead so raking light dominates
        baseCol = mix(vec3(0.045, 0.048, 0.056), vec3(0.14, 0.15, 0.17), smoothstep(-0.1, 0.85, up));
    } else if (mode == 3) {
        // Backlit: moody front, luminous rear horizon
        baseCol = mix(vec3(0.040, 0.044, 0.052), vec3(0.13, 0.14, 0.165), smoothstep(-0.1, 0.85, up));
    } else {
        // Hero: cool-neutral photographic studio sweep
        baseCol = mix(vec3(0.068, 0.072, 0.082), vec3(0.20, 0.215, 0.24), smoothstep(-0.1, 0.85, up));
    }

    // Overhead main studio softbox
    vec3 sbDir1 = normalize(vec3(-0.35, 0.88, 0.32));
    float sb1 = smoothstep(0.76, 0.93, dot(d, sbDir1));
    // Side fill softbox (rectangular feel via axis-aligned window)
    float sb2 = smoothstep(0.55, 0.78, d.x) * smoothstep(0.10, 0.35, d.y) * smoothstep(0.82, 0.55, d.y) * smoothstep(0.72, 0.45, abs(d.z));
    // Rear rim strip softbox
    float sb3 = smoothstep(0.52, 0.82, -d.z) * smoothstep(0.18, 0.42, d.y) * smoothstep(0.78, 0.52, d.y);

    // Negative-fill black flags (carve crisp contrast bands into glass beads & paint sheen)
    float negFlagL = smoothstep(0.42, 0.70, -d.x) * smoothstep(-0.05, 0.15, d.y) * smoothstep(0.62, 0.35, d.y) * smoothstep(0.65, 0.35, abs(d.z));
    float negFlagF = smoothstep(0.55, 0.82, d.z) * smoothstep(0.0, 0.18, d.y) * smoothstep(0.48, 0.25, d.y);

    vec3 cKey = (mode == 1) ? vec3(1.0) : vec3(1.04, 0.99, 0.93);
    vec3 cFill = (mode == 1) ? vec3(0.85) : vec3(0.80, 0.88, 1.02);
    vec3 cRim = (mode == 1) ? vec3(0.95) : vec3(1.02, 0.97, 0.90);

    float kMult = (mode == 2) ? 0.55 : (mode == 3 ? 0.45 : 1.0);
    float rMult = (mode == 3) ? 2.4 : 0.75;

    vec3 col = baseCol;
    col += cKey * sb1 * 1.45 * kMult;
    col += cFill * sb2 * 0.85 * kMult;
    col += cRim * sb3 * 0.95 * rMult;

    // Apply negative-fill flags
    col *= (1.0 - 0.72 * negFlagL);
    col *= (1.0 - 0.55 * negFlagF);

    return max(col, vec3(0.012));
}

// -----------------------------------------------------------------------------
// PBR Helpers (GGX Specular + Schlick Fresnel)
// -----------------------------------------------------------------------------
float D_GGX(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NdotV, float NdotL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NdotV / (NdotV * (1.0 - k) + k);
    float gl = NdotL / (NdotL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectPBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0) {
    vec3 H = normalize(V + L);
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.001);
    float NdotH = max(dot(N, H), 0.0);
    float HdotV = max(dot(H, V), 0.0);

    float D = D_GGX(NdotH, rough);
    float G = G_Smith(NdotV, NdotL, rough);
    vec3 F = F_Schlick(HdotV, F0);

    vec3 spec = (D * G * F) / (4.0 * NdotV * NdotL + 1e-4);
    vec3 kD = (1.0 - F);
    return (kD * albedo / PI + spec) * lightCol * NdotL;
}

// -----------------------------------------------------------------------------
// ACES Tone Mapping (Safe Hero Lum 12-245, 0% Clipped/Black)
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    vec3 m = (x * (a * x + b)) / (x * (c * x + d) + e);
    // Smooth highlight rolloff asymptoting below ~0.91 linear (~244/255 sRGB)
    m = m / (1.0 + max(m - 0.72, 0.0) * 0.95);
    return clamp(m, 0.0, 0.915);
}

// -----------------------------------------------------------------------------
// Lighting Rig Setup
// -----------------------------------------------------------------------------
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float keyShadowK;
};

LightRig getLightRig(int mode) {
    LightRig lr;
    if (mode == 1) {
        // Pure neutral grayscale
        lr.keyDir = normalize(vec3(-0.62, 0.72, 0.52));
        lr.keyCol = vec3(2.45);
        lr.fillDir = normalize(vec3(0.75, 0.42, 0.35));
        lr.fillCol = vec3(0.72);
        lr.rimDir = normalize(vec3(0.18, 0.48, -0.86));
        lr.rimCol = vec3(1.15);
        lr.keyShadowK = 8.0;
    } else if (mode == 2) {
        // Grazing raking side light
        lr.keyDir = normalize(vec3(-0.94, 0.24, 0.24));
        lr.keyCol = vec3(3.15, 2.88, 2.55);
        lr.fillDir = normalize(vec3(0.72, 0.55, 0.42));
        lr.fillCol = vec3(0.45, 0.52, 0.64);
        lr.rimDir = normalize(vec3(0.45, 0.28, -0.84));
        lr.rimCol = vec3(0.95, 0.92, 0.88);
        lr.keyShadowK = 12.0;
    } else if (mode == 3) {
        // Backlit rim showcase
        lr.keyDir = normalize(vec3(-0.22, 0.46, -0.86));
        lr.keyCol = vec3(3.30, 3.05, 2.72);
        lr.fillDir = normalize(vec3(0.65, 0.55, 0.52));
        lr.fillCol = vec3(0.48, 0.54, 0.66);
        lr.rimDir = normalize(vec3(0.58, 0.38, -0.72));
        lr.rimCol = vec3(1.55, 1.48, 1.38);
        lr.keyShadowK = 9.0;
    } else {
        // Hero studio lighting
        lr.keyDir = normalize(vec3(-0.58, 0.74, 0.52));
        lr.keyCol = vec3(2.60, 2.46, 2.28);
        lr.fillDir = normalize(vec3(0.78, 0.44, 0.38));
        lr.fillCol = vec3(0.62, 0.72, 0.88);
        lr.rimDir = normalize(vec3(0.24, 0.48, -0.84));
        lr.rimCol = vec3(1.22, 1.18, 1.12);
        lr.keyShadowK = 8.5;
    }
    return lr;
}

// -----------------------------------------------------------------------------
// Main Raymarch & Physically-Based Retroreflective Shading
// -----------------------------------------------------------------------------
void main() {
    vec2 uvFrag = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera framing: uCamMode 0 = Hero, 1 = ~2.5x Macro
    vec3 ro, ta;
    float camLens;
    float sway = sin(uTime * 0.22) * 0.035;

    if (uCamMode == 1) {
        // ~2.5x Macro: focused right on the raised yellow stripe edge + glass bead cluster
        ro = vec3(0.32 + sway * 0.4, 0.42, 0.48);
        ta = vec3(0.08, 0.252, 0.03);
        camLens = 2.65;
    } else {
        // Hero 3/4 studio framing
        ro = vec3(1.38 + sway, 1.16, 1.66);
        ta = vec3(0.0, 0.13, 0.0);
        camLens = 2.10;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uvFrag.x * cu + uvFrag.y * cv + camLens * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    // Compute screen-space stripe UV derivative unconditionally for clean fwidth AA
    vec3 pHit = ro + rd * (hit ? t : 5.0);
    vec2 stripeUV = toStripeUV(pHit.xz);
    vec2 fwStripe = fwidth(stripeUV);
    float pixelFootprint = max(length(fwStripe), 0.0002);

    LightRig lr = getLightRig(uLightMode);
    float beamOn = clamp(uOpen, 0.0, 1.0);
    vec3 col;

    if (!hit) {
        col = sampleStudioSky(rd, uLightMode);
    } else {
        vec3 p = pHit;
        vec3 V = -rd;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        // Coaxial / near-camera headlight vector (slight realistic driver-eye offset)
        vec3 headOrigin = ro + cu * 0.045 - cv * 0.025;
        vec3 L_head = normalize(headOrigin - p);
        float headBeamSpot = smoothstep(0.84, 0.985, dot(-L_head, cw));
        vec3 headLightCol = (uLightMode == 1)
            ? vec3(1.25)
            : vec3(1.35, 1.28, 1.14);

        if (isBench) {
            // Grounded studio bench surface
            vec3 N = vec3(0.0, 1.0, 0.0);
            float benchGrain = fbm2(p.xz * 12.0) * 0.018 + (valueNoise(p.xz * 64.0) - 0.5) * 0.006;
            vec3 benchAlbedo = (uLightMode == 1)
                ? vec3(0.145 + benchGrain)
                : vec3(0.135, 0.140, 0.150) + benchGrain;
            float benchRough = 0.56;
            vec3 benchF0 = vec3(0.035);

            // Fade bench smoothly into distant studio sweep
            float radialDist = length(p.xz);
            float sweepFade = smoothstep(2.6, 8.5, radialDist);

            float shKey = calcSoftShadow(p + N * 0.014, lr.keyDir, 4.5, lr.keyShadowK);
            float shRim = calcSoftShadow(p + N * 0.014, lr.rimDir, 4.5, 6.0);
            float ao = calcAO(p, N);

            vec3 direct = evalDirectPBR(N, V, lr.keyDir, lr.keyCol, benchAlbedo, benchRough, benchF0) * shKey;
            direct += evalDirectPBR(N, V, lr.fillDir, lr.fillCol, benchAlbedo, benchRough, benchF0);
            direct += evalDirectPBR(N, V, lr.rimDir, lr.rimCol, benchAlbedo, benchRough, benchF0) * (0.35 + 0.65 * shRim);

            // Subtle headlight spill on bench when uOpen > 0
            if (beamOn > 0.001) {
                float shHead = calcSoftShadow(p + N * 0.014, L_head, 4.0, 7.0);
                direct += evalDirectPBR(N, V, L_head, headLightCol * 0.42 * beamOn * headBeamSpot, benchAlbedo, benchRough, benchF0) * shHead;
            }

            vec3 R = reflect(-V, N);
            vec3 envDiff = sampleStudioSky(N, uLightMode);
            vec3 envSpec = sampleStudioSky(R, uLightMode);
            vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), benchF0);

            vec3 ambient = (1.0 - Fenv) * benchAlbedo * envDiff * 0.62 * ao
                         + Fenv * envSpec * 0.35 * ao;

            // Subtle warm bounce from the coupon edge
            col = direct + ambient;
            vec3 farSky = sampleStudioSky(rd, uLightMode);
            col = mix(col, farSky, sweepFade);
        } else {
            // Hero Asphalt Coupon + Raised Yellow Thermoplastic Stripe + Glass Beads
            vec3 N = calcHeroNormal(p);
            float topFace = smoothstep(0.45, 0.85, N.y) * smoothstep(COUPON_H - 0.05, COUPON_H - 0.01, p.y);
            float isBevel = smoothstep(0.15, 0.55, N.y) * smoothstep(0.88, 0.48, N.y) * smoothstep(COUPON_H - 0.06, COUPON_H - 0.01, p.y);

            // Evaluate stripe mask
            float eDist = stripeEdgeDist(stripeUV);
            float clipX = abs(p.x) - (COUPON_HALF.x - 0.032);
            float clipZ = abs(p.z) - (COUPON_HALF.y - 0.032);
            float dClip = max(clipX, clipZ);
            float stripeMask = smoothstep(0.006, -0.008, max(eDist, dClip))
                             * smoothstep(COUPON_H - 0.006, COUPON_H + 0.008, p.y);

            // Evaluate embedded glass beads at hit point
            float approxTop = COUPON_H + STRIPE_THICK + 0.001;
            BeadHit b1 = evalBeadLayer(p, stripeUV, 0.034, 0.0072, 0.0108, 0.86, 1.0, approxTop);
            BeadHit b2 = evalBeadLayer(p, stripeUV, 0.022, 0.0044, 0.0068, 0.78, 17.5, approxTop);
            BeadHit bBest;
            if (b1.dist < b2.dist) {
                bBest = b1;
            } else {
                bBest = b2;
            }

            // Determine if surface point belongs to a physically-modeled glass bead
            float beadMask = smoothstep(0.0022, 0.0002, bBest.dist);

            // Shadows & AO (using clean hero-only soft shadow with exact required bias)
            float shKey = calcSoftShadow(p + N * 0.014, lr.keyDir, 3.5, lr.keyShadowK);
            float shRim = calcSoftShadow(p + N * 0.014, lr.rimDir, 3.5, 7.0);
            float ao = calcAO(p, N);

            // -----------------------------------------------------------------
            // 1. Dark Asphalt & Crushed Stone Aggregate Material
            // -----------------------------------------------------------------
            vec2 aggCoord = mix(vec2(p.x + p.z, p.y) * 1.15, p.xz, topFace);
            vec3 vStone = voronoi(aggCoord * 15.0);
            vec3 vFine = voronoi(aggCoord * 38.0 + vec2(3.1, 7.9));
            float stoneBody = smoothstep(0.035, 0.14, vStone.y);
            float fineBody = smoothstep(0.04, 0.16, vFine.y);
            float microGrain = fbm2(aggCoord * 42.0);

            // Geological aggregate palette (dark basalt, weathered granite, rare quartz fleck)
            vec3 bitumenCol = vec3(0.024, 0.025, 0.028);
            vec3 stoneDark = vec3(0.044, 0.046, 0.052);
            vec3 stoneMid  = vec3(0.082, 0.085, 0.092);
            vec3 stoneWarm = vec3(0.118, 0.108, 0.098);
            vec3 stoneCol = mix(stoneDark, stoneMid, smoothstep(0.15, 0.82, vStone.z));
            stoneCol = mix(stoneCol, stoneWarm, smoothstep(0.84, 0.96, vStone.z));
            // Saw-cut faces expose slightly brighter fresh-fractured stone interiors
            float sawnBoost = (1.0 - topFace) * 0.38 + isBevel * 0.25;
            stoneCol *= (1.0 + sawnBoost);

            vec3 asphaltAlbedo = mix(bitumenCol, stoneCol, stoneBody * 0.78);
            asphaltAlbedo = mix(asphaltAlbedo, stoneMid * 0.85, fineBody * (1.0 - stoneBody) * 0.45);
            asphaltAlbedo *= (0.86 + 0.28 * microGrain);
            // Subtle bitumen tack-coat darkening right around the molten stripe border
            float tackHalo = exp(-pow(max(eDist, 0.0) / 0.035, 2.0)) * topFace;
            asphaltAlbedo *= (1.0 - 0.22 * tackHalo);

            float asphaltRough = mix(0.68, 0.56, stoneBody);
            asphaltRough = mix(asphaltRough, 0.44, (1.0 - topFace) * stoneBody * 0.6); // sawn stone facet slightly smoother
            vec3 asphaltF0 = vec3(0.038);

            // -----------------------------------------------------------------
            // 2. Molten Highway-Yellow Thermoplastic Paint Material
            // -----------------------------------------------------------------
            float paintNoise = fbm2(stripeUV * 26.0);
            float scuff = smoothstep(0.65, 0.88, fbm2(vec2(stripeUV.x * 14.0, stripeUV.y * 55.0)));
            vec3 yellowBase = vec3(0.82, 0.54, 0.032);
            vec3 yellowRich = vec3(0.88, 0.60, 0.048);
            vec3 yellowScuff = vec3(0.56, 0.39, 0.055);
            vec3 paintAlbedo = mix(yellowBase, yellowRich, paintNoise);
            paintAlbedo = mix(paintAlbedo, yellowScuff, scuff * 0.22);
            // Slight molten edge darkening
            float edgeDark = smoothstep(-0.022, 0.004, eDist);
            paintAlbedo *= (1.0 - 0.16 * edgeDark);

            float paintRough = mix(0.32, 0.44, scuff * 0.5 + paintNoise * 0.3);
            vec3 paintF0 = vec3(0.048);

            // Blend base substrate (asphalt vs thermoplastic paint)
            vec3 baseAlbedo = mix(asphaltAlbedo, paintAlbedo, stripeMask);
            float baseRough = mix(asphaltRough, paintRough, stripeMask);
            vec3 baseF0 = mix(asphaltF0, paintF0, stripeMask);

            // Base PBR shading for asphalt + thermoplastic substrate
            vec3 baseCol = evalDirectPBR(N, V, lr.keyDir, lr.keyCol, baseAlbedo, baseRough, baseF0) * shKey;
            baseCol += evalDirectPBR(N, V, lr.fillDir, lr.fillCol, baseAlbedo, baseRough, baseF0);
            baseCol += evalDirectPBR(N, V, lr.rimDir, lr.rimCol, baseAlbedo, baseRough, baseF0) * (0.25 + 0.75 * shRim);

            // Headlight beam illumination on asphalt & paint (asphalt stays matte dark)
            if (beamOn > 0.001) {
                float shHead = calcSoftShadow(p + N * 0.014, L_head, 3.0, 8.0);
                float matteAtten = mix(0.26, 0.58, stripeMask);
                baseCol += evalDirectPBR(N, V, L_head, headLightCol * matteAtten * beamOn * headBeamSpot, baseAlbedo, baseRough, baseF0) * shHead;
            }

            // Subtle warm translucency in yellow thermoplastic when backlit
            if (uLightMode == 3 && stripeMask > 0.05) {
                float backLit = pow(max(dot(-V, lr.keyDir), 0.0), 3.0) * (1.0 - max(dot(N, V), 0.0));
                baseCol += vec3(0.75, 0.46, 0.04) * backLit * stripeMask * 0.35;
            }

            // Environment IBL for substrate
            vec3 R = reflect(-V, N);
            vec3 envDiff = sampleStudioSky(N, uLightMode);
            vec3 envSpec = sampleStudioSky(R, uLightMode);
            vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), baseF0);
            baseCol += (1.0 - Fenv) * baseAlbedo * envDiff * 0.55 * ao;
            baseCol += Fenv * envSpec * mix(0.18, 0.45, stripeMask) * (1.0 - baseRough * 0.6) * ao;

            // -----------------------------------------------------------------
            // 3. Individual Half-Embedded Glass Retroreflective Spheres (Macro & Hero)
            // -----------------------------------------------------------------
            if (beadMask > 0.001) {
                // Analytical sphere normal for crisp optical perfection at 2.5x macro
                vec3 N_sph = normalize(p - bBest.center);
                vec3 N_bead = normalize(mix(N, N_sph, 0.88));
                float NdotV_b = max(dot(N_bead, V), 0.001);

                // High-index highway retroreflective glass (n ≈ 1.65 -> F0 ≈ 0.06)
                vec3 glassF0 = vec3(0.068);
                vec3 F_glass = F_Schlick(NdotV_b, glassF0);
                float glassRough = 0.045;

                // Internal refracted yellow thermoplastic backing seen through the clear glass sphere
                // Cat's-eye magnification focuses light at center; dark TIR ring near embedment rim
                float centerFocus = pow(NdotV_b, 1.45);
                float tirRing = smoothstep(0.12, 0.46, NdotV_b);
                vec3 innerTint = mix(vec3(0.22, 0.14, 0.02), vec3(0.95, 0.66, 0.06), centerFocus);
                // Stray beads on dark asphalt show dark mineral backing instead of yellow
                innerTint = mix(vec3(0.07, 0.075, 0.085), innerTint, stripeMask);

                // Studio light refraction + crisp glass specular on the bead dome
                vec3 beadCol = vec3(0.0);
                // Internal diffuse + caustic glow from studio lights
                float keyThru = max(dot(N_bead, lr.keyDir), 0.0) * 0.7 + 0.3;
                beadCol += innerTint * (lr.keyCol * keyThru * shKey * 0.42 + lr.fillCol * 0.22 + envDiff * 0.45) * tirRing;

                // Sharp glass specular from key, fill, rim
                beadCol += evalDirectPBR(N_bead, V, lr.keyDir, lr.keyCol * 1.15, vec3(0.0), glassRough, glassF0) * shKey;
                beadCol += evalDirectPBR(N_bead, V, lr.fillDir, lr.fillCol, vec3(0.0), glassRough, glassF0);
                beadCol += evalDirectPBR(N_bead, V, lr.rimDir, lr.rimCol * 1.25, vec3(0.0), glassRough, glassF0) * (0.3 + 0.7 * shRim);

                // Translucent backlit glass dome glow (especially vivid in uLightMode == 3)
                float backGlow = pow(max(dot(-V, lr.keyDir), 0.0), 4.0) * (0.4 + 0.6 * (1.0 - NdotV_b));
                beadCol += mix(vec3(0.55, 0.58, 0.65), vec3(1.0, 0.74, 0.18), stripeMask) * backGlow * (uLightMode == 3 ? 1.45 : 0.25);

                // Crisp studio softbox reflection on glass sphere
                vec3 R_b = reflect(-V, N_bead);
                beadCol += F_glass * sampleStudioSky(R_b, uLightMode) * 1.15;

                // --- Retroreflective Cat's-Eye Lobe: dot(V, L) ---
                // Per-bead efficiency variation (embedment depth & refractive index scatter)
                float beadEff = 0.55 + 0.75 * fract(bBest.id * 17.31);
                // Slight chromatic sparkle from glass dispersion
                vec3 dispTint = vec3(
                    0.96 + 0.08 * sin(bBest.id * 41.0),
                    0.98 + 0.04 * sin(bBest.id * 41.0 + 2.1),
                    0.92 + 0.10 * sin(bBest.id * 41.0 + 4.2)
                );

                // 1) Mild ambient/key retroreflection even when uOpen == 0
                float retroKey = pow(max(dot(V, lr.keyDir), 0.0), 18.0) * shKey;
                // 2) Vivid camera-aligned headlight retroreflection controlled by uOpen (0..1)
                float cosObs = max(dot(V, L_head), 0.0);
                float retroHead = pow(cosObs, 36.0) * beamOn * headBeamSpot;
                // Retroreflection concentrates tightly inside the spherical glass aperture (cat's-eye core)
                float aperture = pow(NdotV_b, 1.85);

                vec3 retroColor = mix(
                    vec3(0.88, 0.90, 0.96), // stray bead on asphalt: cool silver-white glint
                    mix(vec3(1.05, 0.74, 0.12), vec3(1.22, 1.06, 0.72), pow(NdotV_b, 2.5)), // yellow paint backing: golden-white flare
                    stripeMask
                ) * dispTint;

                if (uLightMode == 1) {
                    // Pure neutral grayscale mode keeps retroreflection achromatic
                    float luma = dot(retroColor, vec3(0.299, 0.587, 0.114));
                    retroColor = vec3(luma);
                }

                float retroIntensity = (retroKey * 0.55 + retroHead * 5.8) * aperture * beadEff;
                beadCol += retroColor * retroIntensity;

                // Blend glass sphere seamlessly onto substrate
                baseCol = mix(baseCol, beadCol, beadMask);
            }

            // -----------------------------------------------------------------
            // 4. fwidth-Antialiased Micro-Bead Sparkle Layer (Hero & Sub-Pixel Beads)
            // -----------------------------------------------------------------
            // Covers hundreds of fine microscopic glass beads across the yellow stripe
            // smoothly filtered by screen-space pixelFootprint (fwidth) so hero view sparkles cleanly
            // without aliasing, and naturally yields to the 3D SDF beads in 2.5x macro.
            if (stripeMask > 0.02) {
                float microCell = 0.0115;
                vec2 mGrid = stripeUV / microCell;
                vec2 mId = floor(mGrid);
                vec2 mLocal = fract(mGrid) - 0.5;
                vec3 mRnd = hash32(mId + vec2(91.3, 47.7));

                vec2 mOff = (mRnd.xy - 0.5) * 0.58;
                float mDist = length(mLocal - mOff);
                float mRad = mix(0.18, 0.34, mRnd.z);

                // fwidth-based anti-aliasing filter width in cell units
                float aa = clamp(pixelFootprint / microCell, 0.06, 0.55);
                float microDot = 1.0 - smoothstep(mRad - aa, mRad + aa, mDist);

                // Energy-conserving sparkle attenuation as beads shrink sub-pixel
                float subPixelFade = clamp(microCell / (pixelFootprint * 1.15 + microCell), 0.18, 1.0);
                // Fade micro-sparkle overlay slightly on top of already-resolved 3D beads
                float overlayMask = stripeMask * (1.0 - beadMask * 0.75);

                // Studio glint + camera-aligned headlight retroreflective flare
                float cosObs = max(dot(V, L_head), 0.0);
                float headRetro = pow(cosObs, 32.0) * beamOn * headBeamSpot;
                float keyGlint = pow(max(dot(reflect(-lr.keyDir, N), V), 0.0), 42.0) * shKey;

                // Per-microbead angular sparkle variance
                float sparklePeak = smoothstep(0.28, 0.96, fract(mRnd.z * 23.7 + dot(V.xz, mRnd.xy) * 1.8));
                float microFlare = (keyGlint * 0.95 + headRetro * (1.65 + 3.85 * sparklePeak)) * microDot * subPixelFade;

                vec3 microCol = (uLightMode == 1)
                    ? vec3(1.0)
                    : mix(vec3(1.05, 0.78, 0.18), vec3(1.18, 1.06, 0.78), sparklePeak);

                // Also add subtle diffuse-averaged retroreflective sheen across the entire bead-loaded stripe
                // when headlight is ON (represents unresolved micro-beads at hero distance)
                float unresolvedFactor = smoothstep(0.0018, 0.0075, pixelFootprint);
                float bulkRetro = headRetro * (0.85 + 0.45 * paintNoise) * unresolvedFactor * (1.0 - beadMask * 0.5);
                vec3 bulkCol = (uLightMode == 1) ? vec3(0.95) : vec3(1.02, 0.76, 0.16);

                baseCol += (microCol * microFlare + bulkCol * bulkRetro) * overlayMask * max(dot(N, V), 0.15);
            }

            // Convert pure neutral grayscale mode cleanly on hero materials if needed
            if (uLightMode == 1) {
                float lum = dot(baseCol, vec3(0.299, 0.587, 0.114));
                baseCol = vec3(lum);
            }

            col = baseCol;
        }
    }

    // Subtle studio exposure & ACES tone mapping
    col *= 1.05;
    col = acesToneMap(col);

    // Gentle studio floor lift so darkest asphalt crevices stay above lum ~14/255 (0% crushed black)
    col = max(col, vec3(0.0032));

    // Linear to sRGB gamma encoding
    col = pow(col, vec3(1.0 / 2.2));

    // Subtle photographic vignette (very gentle so corners never crush)
    float vig = 1.0 - 0.12 * dot(uvFrag, uvFrag);
    col *= clamp(vig, 0.85, 1.0);

    fragColor = vec4(col, 1.0);
}
