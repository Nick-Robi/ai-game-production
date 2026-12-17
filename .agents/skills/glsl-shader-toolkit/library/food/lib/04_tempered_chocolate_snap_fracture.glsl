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
// Constants & Safe Math Helpers
// ============================================================================
const float PI = 3.14159265359;
const float MAX_DIST = 18.0;
const int MAX_STEPS = 128;
const float SURF_EPS = 0.0005;

const int MAT_BENCH = 0;
const int MAT_CHOC_MOLDED = 1;
const int MAT_CHOC_FRACTURE = 2;

float safeSqrt(float x) {
    return sqrt(max(x, 0.0));
}

float safePow(float x, float y) {
    return pow(max(x, 1e-6), y);
}

vec3 safeNormalize(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// ============================================================================
// Procedural Value & FBM Noise (Deterministic, Hash-Based)
// ============================================================================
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
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + vec2(13.7, 7.3);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise3(p);
        p = p * 2.02 + vec3(11.3, 5.7, 17.1);
        a *= 0.5;
    }
    return v;
}

// ============================================================================
// Geometry: Molded Dark Chocolate Bar + Conchoidal Snap Fracture
// ============================================================================
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

// Conchoidal fracture plane X(y, z) shared identically by left and right halves
// so both snapped faces visually interlock like a real tempered snap.
float fracturePlaneX(vec2 yz) {
    float y = yz.x;
    float z = yz.y;
    // Broad sweeping diagonal snap across the middle column of pips
    float base = 0.055 * z + 0.032 * sin(z * 2.8 + 0.5);
    // Conchoidal shell-like dish curve along height y
    float dish = -0.048 * sin((y - 0.16) * 8.5) * (0.65 + 0.35 * cos(z * 3.4));
    // Crisp stepped cleavage facet typical of Form-V cocoa butter crystal snap
    float stepWave = 0.022 * tanh(sin(z * 4.6 + y * 5.2 - 0.4) * 3.2);
    // Secondary conchoidal Wallner rib
    float rib = 0.010 * sin(length(vec2(z - 0.25, y - 0.32)) * 22.0);
    return base + dish + stepWave + rib;
}

// Single molded beveled chocolate pip (truncated pyramid with debossed plaque)
float sdMoldedPip(vec3 p) {
    // Pip spans y in [0.08, 0.355]
    float yLocal = p.y - 0.22;
    float h = 0.135;
    // Taper inward with height to create classic 45-degree molded bevels
    float taper = clamp((p.y - 0.085) / 0.27, 0.0, 1.0);
    vec2 halfSize = mix(vec2(0.325, 0.350), vec2(0.215, 0.235), taper);
    vec2 q = abs(p.xz) - halfSize;
    float dXZ = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    float dY = abs(yLocal) - h;
    float d = max(dXZ * 0.78, dY);

    // Subtle crisp rounding on molded edges
    d -= 0.012;

    // Fine debossed inner plaque frame on the top surface of each pip
    vec2 frameQ = abs(abs(p.xz) - vec2(0.165, 0.180));
    float groove = min(
        max(frameQ.x, abs(p.z) - 0.185),
        max(frameQ.y, abs(p.x) - 0.170)
    );
    float topMask = smoothstep(0.31, 0.355, p.y);
    float grooveCut = smoothstep(0.018, 0.004, groove) * topMask * 0.011;
    d += grooveCut;

    return d;
}

// Full intact 3x2 molded dark chocolate bar grounded cleanly on y = 0
float sdChocolateBar(vec3 p) {
    // Grounded base flange: bottom face at y = 0.0, top at y = 0.115
    float baseFlange = sdRoundBox(p - vec3(0.0, 0.058, 0.0), vec3(1.16, 0.048, 0.77), 0.010);

    // Subtle tapered skirt along outer bar perimeter
    float skirtTaper = clamp(p.y / 0.14, 0.0, 1.0);
    vec2 skirtHalf = mix(vec2(1.17, 0.78), vec2(1.13, 0.74), skirtTaper);
    vec2 sq = abs(p.xz) - skirtHalf;
    float dSkirt = max(length(max(sq, 0.0)) + min(max(sq.x, sq.y), 0.0), abs(p.y - 0.07) - 0.062) - 0.008;
    float bar = min(baseFlange, dSkirt);

    // 3 columns (x = -0.76, 0.0, +0.76) x 2 rows (z = -0.385, +0.385)
    // Repeating domain clamped to 3x2 grid
    vec3 q = p;
    q.x -= clamp(round(q.x / 0.76), -1.0, 1.0) * 0.76;
    q.z -= (q.z >= 0.0 ? 0.385 : -0.385);

    float pips = sdMoldedPip(q);
    bar = smin(bar, pips, 0.022);
    return bar;
}

// Transform world point into right snapped-piece local coordinates
vec3 toRightLocal(vec3 p) {
    float open = clamp(uOpen, 0.0, 1.0);
    float gap = mix(0.19, 0.44, open);
    float yaw = mix(0.24, 0.38, open);
    // Hinge slightly behind the back edge so the front opens dramatically toward camera
    vec3 pivot = vec3(gap, 0.0, -0.72);
    vec3 q = p - pivot;
    q.xz = rot2(yaw) * q.xz;
    q += vec3(0.0, 0.0, -0.72);
    return q;
}

// Transform world point into left snapped-piece local coordinates
vec3 toLeftLocal(vec3 p) {
    float open = clamp(uOpen, 0.0, 1.0);
    float shift = mix(-0.07, -0.14, open);
    vec3 q = p - vec3(shift, 0.0, 0.0);
    q.xz = rot2(-0.05) * q.xz;
    return q;
}

// Small crisp snapped chocolate shards resting on the studio bench near the gap
float sdShard(vec3 p, vec3 center, vec3 size, float yaw, float pitch) {
    vec3 q = p - center;
    q.xz = rot2(yaw) * q.xz;
    q.xy = rot2(pitch) * q.xy;
    // Faceted wedge cut for angular broken shard feel
    float b = sdRoundBox(q, size, 0.004);
    float cut = dot(q, safeNormalize(vec3(0.65, 0.72, -0.25))) - size.y * 0.55;
    return smax(b, cut, 0.003);
}

float sdLeftPiece(vec3 p) {
    vec3 q = toLeftLocal(p);
    // Quick bounding box cull
    float bound = sdRoundBox(q - vec3(-0.55, 0.19, 0.0), vec3(0.75, 0.25, 0.90), 0.05);
    if (bound > 0.25) return bound;
    float bar = sdChocolateBar(q);
    float cut = (q.x - fracturePlaneX(q.yz)) * 0.72;
    return smax(bar, cut, 0.0035);
}

float sdRightPiece(vec3 p) {
    vec3 q = toRightLocal(p);
    float bound = sdRoundBox(q - vec3(0.55, 0.19, 0.0), vec3(0.75, 0.25, 0.90), 0.05);
    if (bound > 0.25) return bound;
    float bar = sdChocolateBar(q);
    float cut = (fracturePlaneX(q.yz) - q.x) * 0.72;
    return smax(bar, cut, 0.0035);
}

float sdShards(vec3 p) {
    float open = clamp(uOpen, 0.0, 1.0);
    float s1 = sdShard(p, vec3(0.08 + open * 0.06, 0.022, 0.62), vec3(0.048, 0.020, 0.032), 0.55, 0.12);
    float s2 = sdShard(p, vec3(0.19 + open * 0.10, 0.014, 0.42), vec3(0.026, 0.012, 0.022), -0.85, -0.08);
    float s3 = sdShard(p, vec3(0.02 + open * 0.04, 0.011, 0.84), vec3(0.020, 0.010, 0.016), 1.25, 0.05);
    return min(s1, min(s2, s3));
}

// Fast distance-only scene SDF
float map(vec3 p) {
    float dBench = p.y;
    float dL = sdLeftPiece(p);
    float dR = sdRightPiece(p);
    float dS = sdShards(p);
    return min(dBench, min(min(dL, dR), dS));
}

// Unit-sign tetrahedron normal (normal-bug guarded)
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.00075;
    return safeNormalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Classify hit material & return piece-local coordinates + fracture proximity
void classifyHit(vec3 p, out int matId, out vec3 localP, out float fracEdge) {
    float dBench = p.y;
    float dL = sdLeftPiece(p);
    float dR = sdRightPiece(p);
    float dS = sdShards(p);

    float dChoc = min(min(dL, dR), dS);
    fracEdge = 0.0;

    if (dBench < dChoc + 0.0004) {
        matId = MAT_BENCH;
        localP = p;
        return;
    }

    if (dS < min(dL, dR)) {
        matId = MAT_CHOC_FRACTURE;
        localP = p * 2.5;
        fracEdge = 0.5;
        return;
    }

    bool isLeft = dL <= dR;
    localP = isLeft ? toLeftLocal(p) : toRightLocal(p);
    float fx = fracturePlaneX(localP.yz);
    float distToFrac = abs(localP.x - fx);

    if (distToFrac < 0.011) {
        matId = MAT_CHOC_FRACTURE;
        // Measure proximity to the razor-sharp outer molded perimeter
        float barD = abs(sdChocolateBar(localP));
        fracEdge = smoothstep(0.030, 0.002, barD);
    } else {
        matId = MAT_CHOC_MOLDED;
        fracEdge = smoothstep(0.045, 0.008, distToFrac);
    }
}

// ============================================================================
// Raymarching, Soft Shadows & Analytical AO
// ============================================================================
float raymarch(vec3 ro, vec3 rd) {
    float t = 0.0;
    for (int i = 0; i < MAX_STEPS; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < SURF_EPS * (1.0 + t * 0.25)) {
            return t;
        }
        t += d;
        if (t > MAX_DIST) break;
    }
    return -1.0;
}

// Smooth soft shadow (no stepped rings)
float calcSoftShadow(vec3 ro, vec3 rd, float mint, float maxt, float k) {
    float res = 1.0;
    float t = mint;
    float ph = 1e10;
    for (int i = 0; i < 40; i++) {
        float h = map(ro + rd * t);
        if (h < 0.0005) return 0.0;
        float y = h * h / (2.0 * ph);
        float d = safeSqrt(h * h - y * y);
        res = min(res, k * d / max(0.001, t - y));
        ph = h;
        t += clamp(h, 0.015, 0.25);
        if (t > maxt) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.05, 1.0);
}

// ============================================================================
// Micro-Surface Detail: Conchoidal Fracture Relief & Fat-Bloom Crystalline Field
// ============================================================================
// Micro-crystalline conchoidal fracture height field
float fractureMicroHeight(vec3 lp) {
    vec2 yz = lp.yz;
    // Radial Wallner shockwave arcs emanating from top-front initiation edge
    vec2 origin = vec2(0.36, 0.55);
    float r = length(yz - origin);
    float wallner = sin(r * 74.0 + fbm2(yz * 9.0) * 2.2) * 0.45;

    // Fine radiating hackle striations
    float ang = atan(yz.y - origin.y, yz.x - origin.x + 1e-5);
    float hackle = (vnoise2(vec2(ang * 28.0, r * 15.0)) - 0.5) * 0.55;

    // High-frequency cocoa-butter micro-crystalline facets
    float micro = (fbm2(yz * 56.0) - 0.5) * 0.60;
    float grain = (vnoise2(yz * 150.0) - 0.5) * 0.35;

    return wallner * 0.34 + hackle * 0.38 + micro * 0.48 + grain * 0.28;
}

// Perturb normal for the matte micro-crystalline fracture face
vec3 bumpFractureNormal(vec3 n, vec3 lp) {
    float e = 0.0035;
    float h0 = fractureMicroHeight(lp);
    float hy = fractureMicroHeight(lp + vec3(0.0, e, 0.0));
    float hz = fractureMicroHeight(lp + vec3(0.0, 0.0, e));
    vec3 grad = vec3(0.0, (hy - h0) / e, (hz - h0) / e);
    return safeNormalize(n - grad * 0.024);
}

// Subtle mold-polish micro-undulation on tempered chocolate bevels
vec3 bumpMoldedNormal(vec3 n, vec3 lp, float bloomMask) {
    float e = 0.008;
    vec2 p = lp.xz * 8.0 + lp.y * 3.0;
    float h0 = vnoise2(p);
    float hx = vnoise2(p + vec2(e * 8.0, 0.0));
    float hz = vnoise2(p + vec2(0.0, e * 8.0));
    // Fine chalky bloom grain when bloomMask > 0
    float b0 = vnoise2(lp.xz * 75.0 + lp.y * 40.0);
    float bx = vnoise2((lp.xz + vec2(0.005, 0.0)) * 75.0 + lp.y * 40.0);
    float bz = vnoise2((lp.xz + vec2(0.0, 0.005)) * 75.0 + lp.y * 40.0);

    vec3 gMold = vec3(hx - h0, 0.0, hz - h0) * 0.012;
    vec3 gBloom = vec3(bx - b0, 0.0, bz - b0) * 0.095 * bloomMask;
    return safeNormalize(n - gMold - gBloom);
}

// Realistic cocoa-butter fat-bloom pattern driven by uOpen (0..1)
// Produces dusty whitish-gray crystalline streaks, convection marbling & bevel frost
float evalFatBloom(vec3 lp, vec3 n, bool isFracture) {
    float open = clamp(uOpen, 0.0, 1.0);
    if (open < 0.001) return 0.0;

    // Anisotropic mold-cooling convection streaks across the bar
    vec2 flowCoord = vec2(lp.x * 2.6 + lp.z * 0.85, lp.z * 7.8 - lp.x * 1.4);
    float warp = fbm2(lp.xz * 3.2 + vec2(1.7, 4.1));
    float streaks = fbm2(flowCoord + vec2(warp * 2.1, -warp * 1.3));

    // Feathery crystalline rosette clusters
    float clusters = fbm3(lp * 7.5 + vec3(warp * 1.2));
    // Fine powdery crystal speckle
    float crystals = vnoise3(lp * 42.0);

    // Bloom preferentially nucleates along beveled ridges & molded grooves
    float bevelBias = smoothstep(0.40, 0.94, abs(n.x) + abs(n.z)) * 0.14;
    float ridgeBias = smoothstep(0.30, 0.355, lp.y) * 0.08;

    float field = streaks * 0.54 + clusters * 0.34 + crystals * 0.12 + bevelBias + ridgeBias;
    // Progressive patchy/streaky reveal as uOpen goes 0 -> 1 (~30-45% coverage at uOpen=1)
    float thresh = mix(0.95, 0.56, safePow(open, 0.85));
    float bloom = smoothstep(thresh, thresh + 0.22, field);

    // Subtle dendritic fine streaks etched inside bloom patches
    float fineStreak = smoothstep(0.36, 0.80, vnoise2(flowCoord * 3.8 + vec2(0.0, warp * 4.2)));
    bloom *= mix(0.45, 1.0, fineStreak);

    // On fracture face, bloom is lighter dusty rim frost rather than heavy mold streaks
    if (isFracture) {
        bloom *= 0.35;
    }

    return clamp(bloom * smoothstep(0.0, 0.12, open), 0.0, 0.85);
}

// ============================================================================
// Procedural Studio Environment (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 studioEnv(vec3 dir, int lightMode) {
    vec3 d = safeNormalize(dir);
    float y = d.y;

    // Base studio cyclorama gradient
    vec3 skyTop = vec3(0.26, 0.27, 0.29);
    vec3 skyHoriz = vec3(0.16, 0.155, 0.15);
    vec3 floorBounce = vec3(0.06, 0.058, 0.055);

    if (lightMode == 0) {
        skyTop = vec3(0.27, 0.26, 0.25);
        skyHoriz = vec3(0.18, 0.17, 0.16);
    } else if (lightMode == 1) {
        skyTop = vec3(0.28, 0.28, 0.28);
        skyHoriz = vec3(0.18, 0.18, 0.18);
    } else if (lightMode == 2) {
        skyTop = vec3(0.16, 0.17, 0.19);
        skyHoriz = vec3(0.13, 0.125, 0.12);
    } else {
        skyTop = vec3(0.15, 0.16, 0.18);
        skyHoriz = vec3(0.11, 0.115, 0.125);
    }

    vec3 col = y > 0.0
        ? mix(skyHoriz, skyTop, smoothstep(0.0, 0.75, y))
        : mix(skyHoriz, floorBounce, smoothstep(0.0, -0.55, y));

    // Overhead main studio softbox (rectangular feathered diffuser)
    vec3 sbDir1 = safeNormalize(vec3(-0.35, 0.85, 0.35));
    float sb1 = smoothstep(0.74, 0.93, dot(d, sbDir1));

    // Key side softbox (sculpts the tempered bevels & fracture face)
    vec3 sbDir2 = (lightMode == 2)
        ? safeNormalize(vec3(-0.92, 0.22, 0.30))
        : safeNormalize(vec3(-0.62, 0.56, 0.54));
    float sb2 = smoothstep(0.80, 0.95, dot(d, sbDir2));

    // Crisp rim strip light behind the bar
    vec3 rimDir = safeNormalize(vec3(0.28, 0.38, -0.88));
    float rimStrip = smoothstep(0.84, 0.965, dot(d, rimDir));

    // Subtle right fill card
    vec3 fillDir = safeNormalize(vec3(0.82, 0.36, 0.44));
    float fillCard = smoothstep(0.68, 0.90, dot(d, fillDir));

    // Dark negative-fill flags (crucial for glossy chocolate bevel contrast!)
    vec3 negDir1 = safeNormalize(vec3(0.45, 0.18, 0.87));
    float negFlag1 = smoothstep(0.72, 0.90, dot(d, negDir1));
    vec3 negDir2 = safeNormalize(vec3(-0.85, 0.12, -0.50));
    float negFlag2 = smoothstep(0.75, 0.92, dot(d, negDir2));

    vec3 warmKey = (lightMode == 1) ? vec3(1.0) : vec3(1.04, 0.98, 0.91);
    vec3 coolFill = (lightMode == 1) ? vec3(1.0) : vec3(0.90, 0.95, 1.04);
    vec3 rimTint = (lightMode == 1) ? vec3(1.0) : vec3(1.05, 1.01, 0.96);

    if (lightMode == 0) {
        col += sb1 * warmKey * 1.45;
        col += sb2 * warmKey * 1.95;
        col += rimStrip * rimTint * 1.85;
        col += fillCard * coolFill * 0.55;
    } else if (lightMode == 1) {
        col += sb1 * 1.55 + sb2 * 1.75 + rimStrip * 1.45 + fillCard * 0.60;
    } else if (lightMode == 2) {
        col += sb1 * warmKey * 0.45;
        col += sb2 * warmKey * 2.85;
        col += rimStrip * coolFill * 0.90;
        col += fillCard * coolFill * 0.25;
    } else {
        col += sb1 * coolFill * 0.45;
        col += sb2 * warmKey * 0.55;
        col += rimStrip * rimTint * 3.40;
        col += fillCard * coolFill * 0.42;
    }

    // Apply negative-fill absorption
    col *= (1.0 - 0.62 * negFlag1) * (1.0 - 0.50 * negFlag2);
    return max(col, vec3(0.02));
}

// ============================================================================
// Physically-Based BRDF (GGX Specular + Dual-Lobe Tempered Clearcoat)
// ============================================================================
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / max(NoV * (1.0 - k) + k, 1e-5);
    float gl = NoL / max(NoL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float m = clamp(1.0 - cosTheta, 0.0, 1.0);
    float m2 = m * m;
    return F0 + (1.0 - F0) * (m2 * m2 * m);
}

vec3 evalDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float rough, float F0,
    float coatWeight, float coatRough, float sheenWeight, vec3 sheenCol
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    vec3 H = safeNormalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    // Base diffuse + specular lobe
    vec3 F = F_Schlick(VoH, vec3(F0));
    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);

    vec3 kD = vec3(1.0) - F;
    vec3 diff = kD * albedo / PI;

    // Tempered cocoa-butter clearcoat lobe (crisp satin-mirror highlight)
    vec3 coatSpec = vec3(0.0);
    if (coatWeight > 0.001) {
        vec3 Fc = F_Schlick(VoH, vec3(0.045));
        float Dc = D_GGX(NoH, coatRough);
        float Gc = G_Smith(NoV, NoL, coatRough);
        coatSpec = coatWeight * (Dc * Gc * Fc) / max(4.0 * NoV * NoL, 1e-4);
    }

    // Velvety powdery bloom / micro-crystal grazing sheen
    float sheenTerm = safePow(1.0 - NoH, 3.0) * sheenWeight;
    vec3 sheen = sheenCol * sheenTerm * 0.22;

    return (diff + spec + coatSpec + sheen) * lightCol * NoL;
}

// ============================================================================
// Lighting Setup for uLightMode 0..3
// ============================================================================
void getLightRig(int mode, out vec3 l1Dir, out vec3 l1Col, out vec3 l2Dir, out vec3 l2Col, out vec3 l3Dir, out vec3 l3Col) {
    if (mode == 0) {
        // Hero Studio: warm-neutral key + cool fill + crisp rim
        l1Dir = safeNormalize(vec3(-0.56, 0.72, 0.42));
        l1Col = vec3(2.85, 2.68, 2.48);
        l2Dir = safeNormalize(vec3(0.75, 0.48, 0.46));
        l2Col = vec3(0.95, 1.02, 1.12);
        l3Dir = safeNormalize(vec3(0.24, 0.44, -0.86));
        l3Col = vec3(1.85, 1.76, 1.65);
    } else if (mode == 1) {
        // Neutral Grayscale Inspection
        l1Dir = safeNormalize(vec3(-0.52, 0.75, 0.40));
        l1Col = vec3(2.75);
        l2Dir = safeNormalize(vec3(0.74, 0.46, 0.48));
        l2Col = vec3(1.05);
        l3Dir = safeNormalize(vec3(0.22, 0.45, -0.86));
        l3Col = vec3(1.65);
    } else if (mode == 2) {
        // Grazing Raking: low side key revealing conchoidal ripples & bloom relief
        l1Dir = safeNormalize(vec3(-0.92, 0.24, 0.30));
        l1Col = vec3(3.60, 3.30, 2.95);
        l2Dir = safeNormalize(vec3(0.65, 0.58, 0.48));
        l2Col = vec3(0.55, 0.60, 0.68);
        l3Dir = safeNormalize(vec3(0.32, 0.26, -0.91));
        l3Col = vec3(1.45, 1.38, 1.32);
    } else {
        // Backlit / Rim: strong rear strip light illuminating snapped gap & bevel edges
        l1Dir = safeNormalize(vec3(0.20, 0.40, -0.89));
        l1Col = vec3(3.85, 3.65, 3.40);
        l2Dir = safeNormalize(vec3(-0.68, 0.52, 0.52));
        l2Col = vec3(1.15, 1.10, 1.06);
        l3Dir = safeNormalize(vec3(0.72, 0.36, 0.58));
        l3Col = vec3(0.85, 0.90, 0.98);
    }
}

// ============================================================================
// Material Shading
// ============================================================================
vec3 shadeSurface(vec3 p, vec3 V) {
    vec3 N = calcNormal(p);
    int matId;
    vec3 lp;
    float fracEdge;
    classifyHit(p, matId, lp, fracEdge);

    float ao = calcAO(p, N);

    vec3 l1Dir, l1Col, l2Dir, l2Col, l3Dir, l3Col;
    getLightRig(uLightMode, l1Dir, l1Col, l2Dir, l2Col, l3Dir, l3Col);

    // Smooth soft shadows for primary key and rim lights
    float sh1 = calcSoftShadow(p + N * 0.0025, l1Dir, 0.012, 5.5, 10.0);
    float sh3 = calcSoftShadow(p + N * 0.0025, l3Dir, 0.012, 5.5, 12.0);
    // Gentle bounce shadow for fill
    float sh2 = mix(0.35, 1.0, calcSoftShadow(p + N * 0.0025, l2Dir, 0.015, 4.5, 7.0));

    vec3 albedo = vec3(0.18);
    float rough = 0.5;
    float F0 = 0.04;
    float coatWeight = 0.0;
    float coatRough = 0.12;
    float sheenWeight = 0.0;
    vec3 sheenCol = vec3(0.8);

    if (matId == MAT_BENCH) {
        // Matte architectural studio slate/plaster bench at y = 0
        float microGrain = fbm2(p.xz * 14.0) * 0.08 + vnoise2(p.xz * 85.0) * 0.03;
        float radialFalloff = smoothstep(4.5, 0.4, length(p.xz));
        vec3 baseBench = (uLightMode == 1)
            ? vec3(0.20, 0.20, 0.20)
            : vec3(0.195, 0.182, 0.170);
        albedo = baseBench * (0.90 + 0.16 * radialFalloff) + vec3(microGrain - 0.055) * 0.18;
        rough = clamp(0.66 - 0.08 * microGrain, 0.52, 0.78);
        F0 = 0.032;

        // Subtle cocoa dust crumbs right around the snap gap on the bench
        float dustMask = smoothstep(0.65, 0.10, length(p.xz - vec2(0.08, 0.35)));
        float dustSpecks = smoothstep(0.76, 0.90, vnoise2(p.xz * 78.0)) * dustMask;
        albedo = mix(albedo, vec3(0.05, 0.025, 0.016), dustSpecks * 0.65);
    } else if (matId == MAT_CHOC_MOLDED) {
        // Tempered 72% dark chocolate: rich deep cacao with mirror-satin bevels
        float bloom = evalFatBloom(lp, N, false);
        N = bumpMoldedNormal(N, lp, bloom);

        vec3 cacaoBase = (uLightMode == 1)
            ? vec3(0.032, 0.032, 0.032)
            : vec3(0.044, 0.018, 0.010);
        // Subtle warm cocoa-butter depth variation
        float cacaoVar = fbm2(lp.xz * 4.5);
        cacaoBase *= mix(0.88, 1.14, cacaoVar);

        // Dusty whitish-gray crystalline fat bloom haze (keeps dark chocolate readable)
        vec3 bloomCol = (uLightMode == 1)
            ? vec3(0.34, 0.34, 0.34)
            : vec3(0.36, 0.34, 0.315);

        // Crisp micro-powdered edge right along the snap lip
        vec3 lipCol = (uLightMode == 1) ? vec3(0.11) : vec3(0.095, 0.055, 0.038);

        albedo = mix(cacaoBase, bloomCol, bloom * 0.56);
        albedo = mix(albedo, lipCol, fracEdge * 0.28);

        // Mirror-satin tempered finish transitions to dusty matte where bloomed
        rough = mix(0.24, 0.72, bloom);
        F0 = mix(0.042, 0.028, bloom);
        coatWeight = (1.0 - bloom * 0.85) * 0.88;
        coatRough = mix(0.105, 0.22, cacaoVar * 0.35);
        sheenWeight = bloom * 0.55;
        sheenCol = bloomCol;
    } else {
        // MAT_CHOC_FRACTURE: Razor-sharp matte micro-crystalline conchoidal fracture face
        float bloom = evalFatBloom(lp, N, true);
        N = bumpFractureNormal(N, lp);

        float microFacet = vnoise2(lp.yz * 110.0);
        float wallnerShade = fractureMicroHeight(lp);

        // Slightly lighter, velvety warm-cocoa matte interior crystal color
        vec3 fracBase = (uLightMode == 1)
            ? vec3(0.056, 0.056, 0.056)
            : vec3(0.070, 0.033, 0.020);
        fracBase *= (0.86 + 0.28 * microFacet + 0.16 * wallnerShade);

        // Subtle powdery rim lightening at the razor-sharp snap edge
        vec3 rimDust = (uLightMode == 1) ? vec3(0.15) : vec3(0.14, 0.088, 0.066);
        fracBase = mix(fracBase, rimDust, fracEdge * 0.42);

        vec3 bloomCol = (uLightMode == 1)
            ? vec3(0.32, 0.32, 0.32)
            : vec3(0.34, 0.32, 0.295);

        albedo = mix(fracBase, bloomCol, bloom * 0.48);
        // Distinctly matte micro-crystalline roughness contrasting with mirror-satin bevels
        rough = clamp(0.72 + 0.14 * microFacet + 0.08 * bloom, 0.62, 0.92);
        F0 = 0.032;
        coatWeight = 0.0;
        // Subtle crystalline micro-sparkle sheen
        sheenWeight = 0.32 + 0.35 * bloom + 0.20 * smoothstep(0.65, 0.95, microFacet);
        sheenCol = mix(vec3(0.22, 0.15, 0.11), bloomCol, bloom);
        if (uLightMode == 1) sheenCol = vec3(0.24);
    }

    // Direct studio lights
    vec3 col = vec3(0.0);
    col += evalDirectLight(N, V, l1Dir, l1Col * sh1, albedo, rough, F0, coatWeight, coatRough, sheenWeight, sheenCol);
    col += evalDirectLight(N, V, l2Dir, l2Col * sh2, albedo, rough, F0, coatWeight, coatRough, sheenWeight, sheenCol);
    col += evalDirectLight(N, V, l3Dir, l3Col * sh3, albedo, rough, F0, coatWeight, coatRough, sheenWeight, sheenCol);

    // Studio IBL (diffuse hemisphere + glossy softbox reflection)
    float NoV = max(dot(N, V), 0.001);
    vec3 R = reflect(-V, N);
    vec3 envDiff = studioEnv(N, uLightMode);
    vec3 envSpec = studioEnv(R, uLightMode);
    // Roughness-attenuated environment reflection
    vec3 envSpecRough = mix(envSpec, envDiff, clamp(rough * rough, 0.0, 1.0));

    vec3 Fenv = F_Schlick(NoV, vec3(F0));
    vec3 iblDiff = (1.0 - Fenv) * albedo * envDiff * 0.50;
    vec3 iblSpec = Fenv * envSpecRough * (1.0 - rough * 0.55) * 0.88;

    // Clearcoat IBL reflection (gives the tempered bevels crisp softbox bands!)
    vec3 iblCoat = vec3(0.0);
    if (coatWeight > 0.001) {
        vec3 Fc = F_Schlick(NoV, vec3(0.042));
        vec3 envCoat = mix(envSpec, envDiff, coatRough * coatRough * 1.4);
        iblCoat = coatWeight * Fc * envCoat * 1.02;
    }

    // Subtle bench contact reflection darkening under the chocolate bar
    float specAO = clamp(mix(ao, 1.0, 0.25), 0.12, 1.0);
    col += iblDiff * ao + (iblSpec + iblCoat) * specAO;

    // Warm subtle subsurface-like cocoa scatter on thin fracture lip / bevel edges
    if (matId != MAT_BENCH && uLightMode != 1) {
        float rimWrap = safePow(1.0 - NoV, 3.2) * (0.3 + 0.7 * sh3);
        col += vec3(0.045, 0.015, 0.006) * rimWrap * (1.0 - 0.5 * clamp(uOpen, 0.0, 1.0));
    }

    return col;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Camera Framing (Hero Studio vs ~2.5x Macro Close-up on Snap Fracture Face)
// ============================================================================
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = sin(uTime * 0.35) * 0.045;
    float open = clamp(uOpen, 0.0, 1.0);

    if (uCamMode == 1) {
        // ~2.5x Macro close-up looking down the open snap V-gap squarely onto the
        // conchoidal matte micro-crystalline fracture face + adjacent mirror-satin bevel
        float xLeftFace = mix(-0.07, -0.14, open);
        ta = vec3(xLeftFace, 0.185, 0.22);
        ro = vec3(0.42 + open * 0.24 + sway * 0.35, 0.48, 1.48);
        focal = 2.60;
    } else {
        // Hero 3/4 studio framing: whole snapped 3x2 bar, fracture gap, shards,
        // and grounded studio bench contact shadow cleanly framed with margin
        ta = vec3(0.14 + open * 0.10, 0.12, 0.04);
        ro = vec3(1.75 + sway * 1.10, 2.38, 4.55);
        focal = 1.90;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / max(uResolution.y, 1.0);

    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 ww = safeNormalize(ta - ro);
    vec3 uu = safeNormalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = safeNormalize(uv.x * uu + uv.y * vv + focal * ww);

    // Studio cyclorama background
    vec3 col = studioEnv(rd, uLightMode) * 0.72;

    float t = raymarch(ro, rd);
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 V = -rd;
        vec3 surfCol = shadeSurface(p, V);

        // Smooth studio depth mist blending far bench seamlessly into cyclorama
        float fog = 1.0 - exp(-0.012 * t * t);
        col = mix(surfCol, col, clamp(fog, 0.0, 0.90));
    }

    // Subtle photographic studio vignette
    float vig = 1.0 - 0.18 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // Exposure & ACES filmic tone mapping (keeps hero cleanly in lum 15-235)
    col *= 0.98;
    col = acesFilm(col);
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    // Gentle floor/ceiling roll-off (0% crushed black, 0% clipped white)
    col = mix(vec3(0.032), vec3(0.895), col);

    fragColor = vec4(col, 1.0);
}
