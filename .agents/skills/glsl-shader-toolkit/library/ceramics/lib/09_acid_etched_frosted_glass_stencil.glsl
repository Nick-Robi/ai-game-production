#version 300 es
// Acid-etched frosted glass stencil: 3D thick float-glass plate with green-tinted
// polished 45-degree bevels standing on a studio bench in front of a crisp
// high-contrast geometric reference card. A recessed stenciled boundary separates
// crystal-clear specular glass (sharp refracted background) from acid-etched
// micro-pitted frosted glass (distance-dependent milky blur and satin specular).
// uOpen (0..1): slides the rear reference card farther behind the glass to
// demonstrate depth-dependent frost blur.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265;
const float FAR = 22.0;

// Glass plate geometry constants (local space)
const float GLASS_HX = 0.80;
const float GLASS_HY = 0.60;
const float GLASS_HZ = 0.068;
const float GLASS_BEVEL = 0.036;
const float GLASS_YAW = -0.21;
const float GLASS_TILT = 0.055;
const vec3 GLASS_PIVOT = vec3(0.0, 0.0, 0.14);

// Rear reference card geometry constants
const float CARD_HX = 1.32;
const float CARD_H = 1.56;
const float CARD_HZ = 0.022;

float sat(float x) { return clamp(x, 0.0, 1.0); }
float sq(float x) { return x * x; }

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}
float smax(float a, float b, float k) { return -smin(-a, -b, k); }

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

vec3 safeNorm(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

// Hash without sine (David Hoskins)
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

float hash13(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Fast 3x3 Voronoi returning (F1 distance, cell ID) for HF acid-etch micro-pits
vec2 voronoiPit(vec2 x) {
    vec2 n = floor(x);
    vec2 f = x - n;
    float md = 8.0;
    vec2 bestCell = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = 0.12 + 0.76 * hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                bestCell = n + g;
            }
        }
    }
    return vec2(sqrt(max(md, 0.0)), hash12(bestCell));
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdBox2(vec2 p, vec2 b) {
    vec2 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
}

// ---------------------------------------------------------------------------
// Glass & Card Coordinate Transforms + Stencil Pattern
// ---------------------------------------------------------------------------
float getCardZ() {
    return mix(-0.44, -1.66, sat(uOpen));
}

vec3 toGlassLocal(vec3 p) {
    vec3 q = p - GLASS_PIVOT;
    q.xz = rot2(-GLASS_YAW) * q.xz;
    q.yz = rot2(-GLASS_TILT) * q.yz;
    return q;
}

vec3 glassDirToWorld(vec3 d) {
    vec3 q = d;
    q.yz = rot2(GLASS_TILT) * q.yz;
    q.xz = rot2(GLASS_YAW) * q.xz;
    return q;
}

// Signed distance to the acid-etched frosted stencil region on the front face:
// < 0 = acid-etched frosted glass, > 0 = crystal-clear polished glass.
float stencilSDF(vec2 uv) {
    // Clean taped-off unetched border margin just inside the 45-deg bevel
    float innerFrame = sdBox2(uv, vec2(GLASS_HX - GLASS_BEVEL - 0.055, GLASS_HY - GLASS_BEVEL - 0.055));

    // Primary diagonal architectural split: upper-left frosted, lower-right clear
    float dDiag = (uv.x * 0.80 + uv.y * 0.60) - 0.02;

    // Crisp clear circular oculus punched into the frosted left half
    float dOculus = length(uv - vec2(-0.27, 0.07)) - 0.225;
    // Thin frosted concentric inner ring inside the clear oculus
    float dInnerRing = abs(length(uv - vec2(-0.27, 0.07)) - 0.115) - 0.022;

    // Combine diagonal frost with clear oculus cutout and frosted inner ring
    float frost = max(dDiag, -dOculus);
    frost = min(frost, dInnerRing);

    // Three crisp horizontal frosted louver bars extending into the clear right side
    float bar1 = sdBox2(uv - vec2(0.32, 0.25), vec2(0.24, 0.042));
    float bar2 = sdBox2(uv - vec2(0.35, 0.09), vec2(0.21, 0.042));
    float bar3 = sdBox2(uv - vec2(0.38, -0.07), vec2(0.18, 0.042));
    // Crisp frosted square calibration fiducial in lower-right clear zone
    float fiducial = sdBox2(uv - vec2(0.42, -0.30), vec2(0.11, 0.11));
    float fidHole = sdBox2(uv - vec2(0.42, -0.30), vec2(0.052, 0.052));
    float fidRing = max(fiducial, -fidHole);

    frost = min(frost, min(min(bar1, bar2), min(bar3, fidRing)));

    // Confine acid-etch cleanly inside the inner frame
    return max(frost, innerFrame);
}

// Smooth frosted mask (0 = clear, 1 = acid-etched) with optional AA width
float frostMask(vec3 g, float edgeW) {
    // Only the flat front face inside the bevel is acid-etched
    float onFront = smoothstep(GLASS_HZ - GLASS_BEVEL * 0.65, GLASS_HZ - 0.012, g.z);
    if (onFront <= 0.001) return 0.0;
    vec2 uv = vec2(g.x, g.y - GLASS_HY);
    float s = stencilSDF(uv);
    return onFront * (1.0 - smoothstep(-edgeW, edgeW, s));
}

// ---------------------------------------------------------------------------
// Tier 1 & Tier 2: Distance-Only Specimen SDFs
// ---------------------------------------------------------------------------
float mapGlass(vec3 p) {
    // Fast bounding sphere early-out
    vec3 bc = p - vec3(0.0, 0.62, 0.14);
    float bSph = length(bc) - 1.18;
    if (bSph > 0.25) return bSph;

    vec3 g = toGlassLocal(p);
    vec3 q = abs(vec3(g.x, g.y - GLASS_HY, g.z));

    // Base thick float-glass slab
    float dBox = sdBox(q, vec3(GLASS_HX, GLASS_HY, GLASS_HZ));

    // Polished 45-degree perimeter bevels on all 4 front and 4 back edges
    float dBevelXZ = ((q.x - GLASS_HX) + (q.z - GLASS_HZ) + GLASS_BEVEL) * 0.70710678;
    float dBevelYZ = ((q.y - GLASS_HY) + (q.z - GLASS_HZ) + GLASS_BEVEL) * 0.70710678;
    float dBevelXY = ((q.x - GLASS_HX) + (q.y - GLASS_HY) + 0.018) * 0.70710678;

    float d = smax(dBox, max(dBevelXZ, dBevelYZ), 0.0045);
    d = smax(d, dBevelXY, 0.004);

    // Flush grounding with the y = 0 studio bench
    d = smax(d, -p.y, 0.003);

    // Tier-2 meso-geometry: physical recessed acid-etched stencil step on front face
    if (d < 0.04 && g.z > GLASS_HZ - 0.025) {
        vec2 uv = vec2(g.x, g.y - GLASS_HY);
        float s = stencilSDF(uv);
        float stepMask = 1.0 - smoothstep(-0.0032, 0.0032, s);
        float frontWeight = smoothstep(GLASS_HZ - 0.025, GLASS_HZ - 0.004, g.z);
        // Acid etching removes ~4.5mm-scale micro-recess into the front surface
        d += 0.0048 * stepMask * frontWeight;
    }

    return d * 0.85;
}

float mapCard(vec3 p) {
    float cz = getCardZ();
    vec3 q = p - vec3(0.0, CARD_H * 0.5, cz - CARD_HZ);
    float d = sdBox(q, vec3(CARD_HX, CARD_H * 0.5, CARD_HZ));
    return smax(d, -p.y, 0.002);
}

// Distance-only combined scene map
float map(vec3 p) {
    return min(mapGlass(p), mapCard(p));
}

// Returns vec2(dist, matId): 1.0 = glass, 2.0 = rear reference card
vec2 mapSceneMat(vec3 p) {
    float dg = mapGlass(p);
    float dc = mapCard(p);
    return (dg < dc) ? vec2(dg, 1.0) : vec2(dc, 2.0);
}

vec3 calcGlassNormal(vec3 p) {
    const vec2 e = vec2(0.0009, 0.0);
    return safeNorm(vec3(
        mapGlass(p + e.xyy) - mapGlass(p - e.xyy),
        mapGlass(p + e.yxy) - mapGlass(p - e.yxy),
        mapGlass(p + e.yyx) - mapGlass(p - e.yyx)
    ));
}

vec3 calcCardNormal(vec3 p) {
    const vec2 e = vec2(0.0012, 0.0);
    return safeNorm(vec3(
        mapCard(p + e.xyy) - mapCard(p - e.xyy),
        mapCard(p + e.yxy) - mapCard(p - e.yxy),
        mapCard(p + e.yyx) - mapCard(p - e.yyx)
    ));
}

vec2 tracePrimary(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 150; i++) {
        vec2 m = mapSceneMat(ro + rd * t);
        if (m.x < 0.00055) return vec2(t, m.y);
        t += max(0.0005, m.x * 0.90);
        if (t > maxT) break;
    }
    return vec2(-1.0, 0.0);
}

// Internal march through the glass slab to find the exact exit surface
float traceGlassExit(vec3 ro, vec3 rd) {
    float t = 0.008;
    for (int i = 0; i < 72; i++) {
        float d = mapGlass(ro + rd * t);
        if (d > -0.0004) return t;
        t += max(0.0018, -d * 0.85);
        if (t > 2.2) break;
    }
    return t;
}

// ---------------------------------------------------------------------------
// Studio Environment: Softboxes, Negative-Fill Flags & Ground Bench
// ---------------------------------------------------------------------------
vec3 getKeyDir(int lightMode) {
    if (lightMode == 2) return safeNorm(vec3(-3.6, 0.92, 1.05));
    if (lightMode == 3) return safeNorm(vec3(0.25, 1.55, -3.4));
    float sway = 0.07 * sin(uTime * 0.6);
    return safeNorm(vec3(-2.3 + sway, 3.6, 2.3));
}

vec3 studioSky(vec3 d, vec3 p, float rough, int lightMode) {
    vec3 base = mix(vec3(0.036, 0.042, 0.052), vec3(0.21, 0.25, 0.30), smoothstep(-0.22, 0.82, d.y));
    vec3 a = safeNorm(d + vec3(0.05 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.15, a.y);
    float blur = 0.055 + rough * 0.85;

    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.56) - 0.62, abs(uv.y + 0.25) - 0.78));
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.32) - 0.16, abs(uv.y - 0.18) - 1.50));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.48) - 0.30, abs(uv.x) - 1.75));
    float above = smoothstep(0.04, 0.22, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float sideWindow = exp(-sq((az - 2.38) / (0.16 + rough * 0.52)))
                     * smoothstep(-0.18, 0.06, a.y) * (1.0 - smoothstep(0.48, 0.82, a.y));

    if (lightMode == 1) {
        vec3 g = vec3(dot(base, vec3(0.333))) * 0.72;
        g = g * (1.0 - 0.86 * negFlag * above) + above * (1.18 * keyPanel + 0.78 * sideStrip) + 0.62 * sideWindow;
        return g;
    }
    if (lightMode == 2) {
        float rake = exp(-sq((az + 2.05) / (0.13 + rough * 0.42)))
                   * smoothstep(-0.08, 0.08, a.y) * (1.0 - smoothstep(0.24, 0.48, a.y));
        return base * 0.42 + vec3(2.85, 2.62, 2.32) * rake + above * vec3(0.45, 0.54, 0.66) * sideStrip;
    }
    if (lightMode == 3) {
        float backBox = exp(-sq((az + 1.57) / (0.34 + rough * 0.52)))
                      * smoothstep(-0.06, 0.16, a.y) * (1.0 - smoothstep(0.58, 0.90, a.y));
        return base * 0.34 + vec3(3.15, 2.98, 2.75) * backBox + above * vec3(0.42, 0.48, 0.58) * keyPanel;
    }

    vec3 col = base * 0.76 * (1.0 - 0.88 * negFlag * above);
    col += above * (vec3(1.68, 1.62, 1.54) * keyPanel + vec3(1.08, 1.32, 1.62) * sideStrip);
    col += vec3(1.05, 0.96, 0.86) * sideWindow;
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0008, pow(clamp(rough, 0.025, 0.98), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    return min(8.0, d * ndl / (4.0 * (ndl + 0.12) * (ndv + 0.12)));
}

// ---------------------------------------------------------------------------
// Analytically Pre-Filtered High-Contrast Geometric Reference Card
// ---------------------------------------------------------------------------
// Evaluates the calibration card at local (x, y) with physical Gaussian blur
// radius blurR (in world units). High-frequency features smoothly attenuate
// as blurR grows, eliminating aliasing and stippling behind frosted glass.
vec3 evalCardPattern(vec2 pXY, float blurR, int lightMode) {
    float bw = max(0.0022, blurR);

    // Warm archival matte paper base
    vec3 paper = vec3(0.91, 0.90, 0.865);
    vec3 ink = vec3(0.048, 0.052, 0.060);
    vec3 redAccent = vec3(0.76, 0.15, 0.11);
    vec3 blueAccent = vec3(0.12, 0.31, 0.58);

    // Subtle paper grain (fades cleanly under frost blur)
    float grainVis = exp(-sq(bw * 45.0));
    float paperGrain = (vnoise(pXY * 95.0) - 0.5) * 0.022 * grainVis;
    vec3 col = paper + paperGrain;

    // 1. Precision architectural grid (major 0.32 spacing, minor 0.16 spacing)
    float majorStep = 0.32;
    vec2 gMaj = abs(fract(pXY / majorStep + 0.5) - 0.5) * majorStep;
    float dMaj = min(gMaj.x, gMaj.y);
    // Analytic 1D box-filter coverage for line of half-width 0.0075
    float majHW = 0.0075;
    float majCov = (1.0 - smoothstep(max(0.0, majHW - bw), majHW + bw * 1.35, dMaj))
                 * (majHW / max(majHW, bw * 0.65));

    float minorStep = 0.16;
    vec2 gMin = abs(fract(pXY / minorStep + 0.5) - 0.5) * minorStep;
    float dMin = min(gMin.x, gMin.y);
    float minHW = 0.0032;
    float minCov = (1.0 - smoothstep(max(0.0, minHW - bw), minHW + bw * 1.35, dMin))
                 * (minHW / max(minHW, bw * 0.85)) * exp(-sq(bw * 16.0));

    col = mix(col, ink, sat(max(majCov * 0.88, minCov * 0.55)));

    // 2. Bold high-contrast vertical resolution bars on upper-left/left
    // Clearly demonstrates clear vs frosted optical transfer across the stencil
    vec2 barUV = pXY - vec2(-0.56, 0.86);
    float inBarBox = 1.0 - smoothstep(-bw, bw, sdBox2(barUV, vec2(0.46, 0.34)));
    float barPeriod = 0.11;
    float barPhase = sin(barUV.x * (2.0 * PI / barPeriod));
    // Fundamental harmonic attenuation under Gaussian blur: exp(-0.5 * (k * sigma)^2)
    float barAtten = exp(-0.5 * sq((2.0 * PI / barPeriod) * bw * 0.55));
    float barVal = 0.5 + 0.5 * clamp(barPhase / max(0.06, bw * 10.0), -1.0, 1.0) * barAtten;
    col = mix(col, mix(ink, paper, barVal), inBarBox * 0.94);

    // 3. Bold horizontal high-contrast stripe chart on right side (behind clear + louver bars)
    vec2 hBarUV = pXY - vec2(0.54, 0.80);
    float inHBox = 1.0 - smoothstep(-bw, bw, sdBox2(hBarUV, vec2(0.46, 0.36)));
    float hPeriod = 0.125;
    float hPhase = sin(hBarUV.y * (2.0 * PI / hPeriod));
    float hAtten = exp(-0.5 * sq((2.0 * PI / hPeriod) * bw * 0.55));
    float hVal = 0.5 + 0.5 * clamp(hPhase / max(0.06, bw * 10.0), -1.0, 1.0) * hAtten;
    col = mix(col, mix(ink, paper, hVal), inHBox * 0.94);

    // 4. Crisp vermilion-red registration bullseye + crosshair near center-left
    vec2 bullPos = vec2(-0.24, 0.66);
    float rBull = length(pXY - bullPos);
    float redDisk = 1.0 - smoothstep(0.115 - bw, 0.115 + bw, rBull);
    float whiteRing = 1.0 - smoothstep(0.068 - bw, 0.068 + bw, rBull);
    float centerDot = 1.0 - smoothstep(0.030 - bw, 0.030 + bw, rBull);
    float redRing = sat(redDisk - whiteRing + centerDot);
    col = mix(col, redAccent, redRing * 0.96);

    // 5. Bold cobalt-blue calibration bar & dark geometric stepped block along lower span
    float blueBar = 1.0 - smoothstep(-bw, bw, sdBox2(pXY - vec2(0.12, 0.32), vec2(0.72, 0.055)));
    col = mix(col, blueAccent, blueBar * 0.92);

    float blackBlock = 1.0 - smoothstep(-bw, bw, sdBox2(pXY - vec2(-0.42, 0.24), vec2(0.24, 0.13)));
    col = mix(col, ink, blackBlock * 0.94);

    // Bold black outer registration frame on the card
    float frameD = abs(sdBox2(pXY - vec2(0.0, CARD_H * 0.5), vec2(CARD_HX - 0.08, CARD_H * 0.5 - 0.08))) - 0.016;
    float frameCov = 1.0 - smoothstep(-bw, bw, frameD);
    col = mix(col, ink, frameCov * 0.90);

    if (lightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return col;
}

// Shade the matte rear reference card at hit point p with optional frost blur radius
vec3 shadeCard(vec3 p, vec3 n, float blurR, int lightMode) {
    float cz = getCardZ();
    bool isFront = (p.z > cz - 0.008) && (n.z > 0.5);
    vec3 albedo;
    if (isFront) {
        albedo = evalCardPattern(p.xy, blurR, lightMode);
    } else {
        // Dark matte foam-core / anodized edge backing
        albedo = (lightMode == 1) ? vec3(0.12) : vec3(0.09, 0.095, 0.105);
    }

    vec3 keyDir = getKeyDir(lightMode);
    float ndl = max(dot(n, keyDir), 0.0);
    // Subtle soft shadow cast by the glass slab onto the card (tinted slightly green)
    vec3 shadowTint = vec3(1.0);
    if (isFront && lightMode != 3) {
        float tHit = (GLASS_PIVOT.z - p.z) / max(keyDir.z, 0.15);
        if (tHit > 0.0 && tHit < 3.5) {
            vec3 pProj = p + keyDir * tHit;
            vec3 gProj = toGlassLocal(pProj);
            float dG = sdBox2(vec2(gProj.x, gProj.y - GLASS_HY), vec2(GLASS_HX, GLASS_HY));
            float shBlur = 0.06 + 0.10 * tHit;
            float inGlass = 1.0 - smoothstep(-shBlur, shBlur, dG);
            float fM = frostMask(vec3(gProj.x, gProj.y, GLASS_HZ), 0.04 + 0.06 * tHit);
            vec3 transTint = mix(vec3(0.84, 0.92, 0.88), vec3(0.66, 0.70, 0.72), fM);
            shadowTint = mix(vec3(1.0), transTint, inGlass * 0.85);
        }
    }

    vec3 keyCol = (lightMode == 1) ? vec3(0.95)
                : (lightMode == 2) ? vec3(1.35, 1.24, 1.12)
                : (lightMode == 3) ? vec3(0.65, 0.68, 0.74)
                : vec3(1.05, 1.02, 0.98);
    vec3 amb = (lightMode == 1) ? vec3(0.28)
             : (lightMode == 3) ? vec3(0.42, 0.44, 0.48)
             : vec3(0.24, 0.26, 0.29);

    // Gentle vertical studio light gradient on the card
    float grad = 0.84 + 0.24 * smoothstep(0.0, CARD_H, p.y);
    // Ground contact AO where card meets bench
    float baseAO = 0.62 + 0.38 * smoothstep(0.0, 0.14, p.y);
    return albedo * (amb + keyCol * ndl * shadowTint * 0.78) * grad * baseAO;
}

// ---------------------------------------------------------------------------
// Studio Bench with Grounded Contact Shadows & Transmissive Glass Caustic
// ---------------------------------------------------------------------------
vec3 benchColor(vec3 p, int lightMode) {
    float grain = hash13(p * 220.0) - 0.5;
    vec3 base = (lightMode == 1) ? vec3(0.185) : vec3(0.175, 0.185, 0.198);
    base *= (1.0 + 0.018 * grain);

    vec3 keyDir = getKeyDir(lightMode);
    vec2 shift = -keyDir.xz / max(keyDir.y, 0.25);

    // 1. Glass plate contact + projected transmissive shadow
    vec3 gBase = toGlassLocal(p);
    float dContactG = sdBox2(gBase.xz, vec2(GLASS_HX, GLASS_HZ));
    float tightAO = smoothstep(-0.02, 0.08, dContactG);

    vec3 gProj = toGlassLocal(vec3(p.x - shift.x * 0.34, 0.0, p.z - shift.y * 0.34));
    float dCastG = sdBox2(gProj.xz, vec2(GLASS_HX * 1.02, GLASS_HZ + 0.16));
    float castMask = 1.0 - smoothstep(-0.08, 0.28, dCastG);
    // Clear glass casts a subtle emerald-tinted caustic, frosted casts softer neutral shadow
    float fProj = 1.0 - smoothstep(-0.15, 0.15, gProj.x);
    vec3 glassShadowTint = mix(vec3(0.76, 0.88, 0.82), vec3(0.54, 0.57, 0.60), fProj);
    vec3 shGlass = mix(vec3(1.0), glassShadowTint, castMask * 0.75) * (0.28 + 0.72 * tightAO);

    // 2. Rear reference card contact + cast shadow
    float cz = getCardZ();
    float dContactC = sdBox2(p.xz - vec2(0.0, cz - CARD_HZ), vec2(CARD_HX, CARD_HZ));
    float cardAO = 0.26 + 0.74 * smoothstep(-0.02, 0.12, dContactC);
    float dCastC = sdBox2(p.xz - vec2(0.0, cz - CARD_HZ) - shift * 0.42, vec2(CARD_HX, 0.26));
    float cardCast = 0.58 + 0.42 * smoothstep(-0.12, 0.38, dCastC);

    float pool = 0.44 + 0.56 * exp(-0.12 * dot(p.xz - vec2(-0.2, 0.35), p.xz - vec2(-0.2, 0.35)));
    if (lightMode == 2) pool *= 0.76;
    if (lightMode == 3) pool *= 0.68;

    vec3 col = base * shGlass * cardAO * cardCast * pool;
    if (lightMode == 1) col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    return col;
}

// ---------------------------------------------------------------------------
// Analytic Background Trace Behind the Glass (for Clear & Frosted Cone Taps)
// ---------------------------------------------------------------------------
// Returns vec4(color.rgb, hitDistance)
vec4 evalBackgroundRay(vec3 ro, vec3 rd, float blurR, int lightMode) {
    float cz = getCardZ();
    float tBest = FAR;
    int hitType = 0; // 0 = sky, 1 = bench, 2 = card

    // Bench intersection (y = 0)
    if (rd.y < -0.001) {
        float tB = -ro.y / rd.y;
        if (tB > 0.0 && tB < tBest) {
            tBest = tB;
            hitType = 1;
        }
    }

    // Rear reference card front plane intersection (z = cz)
    if (rd.z < -0.001) {
        float tC = (cz - ro.z) / rd.z;
        if (tC > 0.0 && tC < tBest) {
            vec3 pC = ro + rd * tC;
            if (abs(pC.x) <= CARD_HX && pC.y >= 0.0 && pC.y <= CARD_H) {
                tBest = tC;
                hitType = 2;
            }
        }
    }

    if (hitType == 2) {
        vec3 pC = ro + rd * tBest;
        return vec4(shadeCard(pC, vec3(0.0, 0.0, 1.0), blurR, lightMode), tBest);
    }
    if (hitType == 1) {
        vec3 pB = ro + rd * tBest;
        return vec4(benchColor(pB, lightMode), tBest);
    }
    vec3 skyCol = studioSky(rd, ro, clamp(0.08 + blurR * 1.4, 0.08, 0.92), lightMode);
    // Subtle dark studio backdrop horizon
    vec3 bg = mix(benchColor(vec3(0.0, 0.0, -9.0), lightMode) * 0.72, skyCol * 0.48, smoothstep(-0.08, 0.35, rd.y));
    return vec4(bg, 2.2);
}

// ---------------------------------------------------------------------------
// Tier 3 & Tier 4: Float Glass & Acid-Etched Frost Shading
// ---------------------------------------------------------------------------
vec3 shadeGlass(vec3 p, vec3 n, vec3 rd, float fw) {
    int lightMode = uLightMode;
    vec3 g = toGlassLocal(p);
    vec3 nLocal = safeNorm(vec3(
        dot(n, glassDirToWorld(vec3(1.0, 0.0, 0.0))),
        dot(n, glassDirToWorld(vec3(0.0, 1.0, 0.0))),
        dot(n, glassDirToWorld(vec3(0.0, 0.0, 1.0)))
    ));

    // Sharp stencil mask (anti-aliased to screen footprint fw)
    float edgeAA = clamp(fw * 0.75, 0.0008, 0.0045);
    float isFrontFace = smoothstep(0.75, 0.92, nLocal.z);
    float frosted = frostMask(g, edgeAA) * isFrontFace;

    // Detect the crisp recessed etched stencil step edge for raking/macro highlight
    vec2 uv = vec2(g.x, g.y - GLASS_HY);
    float sDist = stencilSDF(uv);
    float stepEdge = exp(-sq(sDist / max(0.0038, fw * 1.1))) * smoothstep(GLASS_HZ - 0.025, GLASS_HZ - 0.005, g.z);

    // Tier-3 fwidth-filtered acid-etch micro-pitted frost normal perturbation
    vec3 nShade = n;
    float microSparkle = 0.0;
    if (frosted > 0.005) {
        float microVis = 1.0 - smoothstep(0.004, 0.022, fw);
        float fineVis = 1.0 - smoothstep(0.002, 0.010, fw);

        vec3 tX = glassDirToWorld(vec3(1.0, 0.0, 0.0));
        vec3 tY = glassDirToWorld(vec3(0.0, 1.0, 0.0));
        float eps = max(0.0014, fw * 0.45);

        // Micro-crystalline HF acid-etch pits (Voronoi micro-facets + high-freq silica grain)
        vec2 vp0 = voronoiPit(uv * 115.0);
        vec2 vpx = voronoiPit((uv + vec2(eps, 0.0)) * 115.0);
        vec2 vpy = voronoiPit((uv + vec2(0.0, eps)) * 115.0);

        float g0 = vp0.x * 0.65 + vnoise(uv * 240.0) * 0.35;
        float gx = vpx.x * 0.65 + vnoise((uv + vec2(eps, 0.0)) * 240.0) * 0.35;
        float gy = vpy.x * 0.65 + vnoise((uv + vec2(0.0, eps)) * 240.0) * 0.35;

        float bumpAmp = (0.0011 * microVis + 0.0005 * fineVis) * frosted;
        nShade = safeNorm(n - tX * ((gx - g0) / eps) * bumpAmp - tY * ((gy - g0) / eps) * bumpAmp);
        microSparkle = smoothstep(0.76, 0.99, vp0.y) * fineVis * frosted;
    }

    // -----------------------------------------------------------------------
    // 1. Internal Snell Refraction + Beer-Lambert Float-Glass Absorption
    // -----------------------------------------------------------------------
    const float IOR = 1.52;
    vec3 rdIn = refract(rd, n, 1.0 / IOR);
    if (dot(rdIn, rdIn) < 0.01) rdIn = reflect(rd, n);
    rdIn = safeNorm(rdIn);

    float pathLen = traceGlassExit(p - n * 0.0035, rdIn);
    vec3 pOut = p - n * 0.0035 + rdIn * pathLen;
    vec3 nOut = calcGlassNormal(pOut);

    vec3 rdOut = refract(rdIn, -nOut, IOR);
    // Handle Total Internal Reflection (TIR) on the polished 45-deg bevels
    if (dot(rdOut, rdOut) < 0.01) {
        vec3 rdTir = safeNorm(reflect(rdIn, -nOut));
        float path2 = traceGlassExit(pOut - nOut * 0.0035, rdTir);
        pathLen += path2;
        pOut = pOut - nOut * 0.0035 + rdTir * path2;
        nOut = calcGlassNormal(pOut);
        rdOut = refract(rdTir, -nOut, IOR);
        if (dot(rdOut, rdOut) < 0.01) {
            rdOut = safeNorm(reflect(rdTir, -nOut));
        } else {
            rdOut = safeNorm(rdOut);
        }
    } else {
        rdOut = safeNorm(rdOut);
    }

    // Soda-lime float glass iron-oxide Beer-Lambert absorption:
    // Thin front pass (~0.14) stays crystal-clear with subtle green tint;
    // Long paths through polished bevels & edges glow rich emerald-green.
    vec3 sigma = (lightMode == 1) ? vec3(0.55) : vec3(1.52, 0.25, 0.44);
    vec3 beerTint = exp(-sigma * pathLen);

    // -----------------------------------------------------------------------
    // 2. Clear vs Distance-Dependent Frosted Transmission
    // -----------------------------------------------------------------------
    vec4 centerHit = evalBackgroundRay(pOut, rdOut, 0.0, lightMode);
    vec3 clearTrans = centerHit.rgb;

    vec3 transCol = clearTrans;
    if (frosted > 0.005) {
        // Optical distance from the etched glass back face to the background target
        float opticalDist = clamp(centerHit.w, 0.18, 2.4);
        // Physical cone blur radius scales linearly with distance to target
        float blurR = 0.010 + opticalDist * 0.148;
        float coneAngle = 0.118;

        // Orthonormal basis around refracted ray for stratified 9-tap frost cone
        vec3 upRef = abs(rdOut.y) < 0.92 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
        vec3 bU = safeNorm(cross(upRef, rdOut));
        vec3 bV = cross(rdOut, bU);

        // Start with center tap analytically pre-filtered at blurR
        vec3 acc = evalBackgroundRay(pOut, rdOut, blurR, lightMode).rgb * 0.20;
        float wSum = 0.20;

        // 8-tap golden-angle cone sampling around rdOut
        for (int i = 0; i < 8; i++) {
            float fi = float(i);
            float ang = fi * 2.3999632 + 0.35;
            float rad = sqrt((fi + 0.5) / 8.0) * coneAngle;
            vec3 dirTap = safeNorm(rdOut + (bU * cos(ang) + bV * sin(ang)) * rad);
            float w = mix(1.0, 0.65, rad / coneAngle);
            acc += evalBackgroundRay(pOut, dirTap, blurR, lightMode).rgb * w;
            wSum += w;
        }
        vec3 frostTrans = acc / wSum;

        // Milky silica micro-scatter inside the acid-etched surface layer
        vec3 keyDir = getKeyDir(lightMode);
        float backGlow = pow(max(sat(dot(-rd, -keyDir)), 1e-5), 2.2);
        float milkBoost = (lightMode == 3) ? (0.34 + 0.42 * backGlow)
                        : (lightMode == 2) ? 0.18
                        : 0.14;
        vec3 milkTint = (lightMode == 1) ? vec3(0.84) : vec3(0.84, 0.88, 0.87);
        frostTrans = mix(frostTrans, milkTint, 0.16) + milkTint * milkBoost;

        transCol = mix(clearTrans, frostTrans, frosted);
    }

    // Apply Beer-Lambert glass absorption to transmitted light
    transCol *= beerTint;

    // -----------------------------------------------------------------------
    // 3. Front-Surface Fresnel Reflection & Studio Softbox Specular
    // -----------------------------------------------------------------------
    vec3 v = -rd;
    float cosI = sat(dot(nShade, v));
    float fresnel = 0.042 + 0.958 * pow(max(1.0 - cosI, 1e-5), 5.0);

    float rough = mix(0.028, 0.38, frosted);
    vec3 reflDir = reflect(rd, nShade);
    vec3 env = studioSky(reflDir, p, rough, lightMode);

    vec3 keyDir = getKeyDir(lightMode);
    vec3 fillDir = safeNorm(vec3(2.8, 1.8, 0.6));
    vec3 keyCol = (lightMode == 1) ? vec3(1.15)
                : (lightMode == 2) ? vec3(2.15, 1.96, 1.72)
                : (lightMode == 3) ? vec3(2.25, 2.08, 1.88)
                : vec3(1.38, 1.32, 1.24);
    vec3 fillCol = (lightMode == 1) ? vec3(0.32) : vec3(0.32, 0.38, 0.48);

    float specK = ggxSpec(nShade, v, keyDir, rough);
    float specF = ggxSpec(nShade, v, fillDir, rough);

    // Subtle matte-satin frost diffuse scatter on the acid-etched surface
    float ndl = max(dot(nShade, keyDir), 0.0);
    vec3 frostSurface = vec3(0.76, 0.80, 0.79) * (0.045 + 0.095 * ndl) * frosted;
    if (lightMode == 1) frostSurface = vec3(dot(frostSurface, vec3(0.333)));

    // Crisp micro-facet highlight along the recessed etched stencil boundary
    float stepHighlight = stepEdge * (0.14 + 0.32 * max(dot(n, keyDir), 0.0)) * (lightMode == 2 ? 2.1 : 1.0);
    vec3 stepCol = (lightMode == 1) ? vec3(0.88) : vec3(0.86, 0.92, 0.90);

    // Micro-crystalline sparkle on frosted surface in macro / raking light
    float sparkle = microSparkle * (0.10 + 0.25 * specK) * (lightMode == 2 ? 1.8 : 1.0);

    // Energy-conserving Fresnel blend of transmitted & reflected light
    float reflWeight = mix(fresnel, mix(0.08, 0.58, fresnel), frosted);
    vec3 specTotal = env * reflWeight + fresnel * (keyCol * specK * 0.72 + fillCol * specF * 0.42);
    vec3 col = transCol * (1.0 - reflWeight * 0.82) + specTotal + frostSurface + stepCol * (stepHighlight + sparkle);

    // Subtle green internal edge glow on polished 45-degree bevels
    float isBevel = (1.0 - isFrontFace) * smoothstep(0.15, 0.85, abs(nLocal.z));
    vec3 bevelGlow = (lightMode == 1) ? vec3(0.08) : vec3(0.02, 0.11, 0.075);
    col += bevelGlow * isBevel * (lightMode == 3 ? 1.85 : 0.75);

    if (lightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return max(vec3(0.0), col);
}

// ---------------------------------------------------------------------------
// Camera & ACES Filmic Tone Mapping
// ---------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

vec3 renderSample(vec2 offset) {
    float orbit = 0.035 * sin(uTime * 0.5);
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the recessed etched stencil boundary,
        // clear oculus edge, frosted louver bars & refracted reference card
        eye = vec3(0.10 + orbit * 0.35, 0.74, 1.48);
        at = vec3(-0.04, 0.66, 0.12);
        focal = 3.15;
    } else {
        // Hero 3/4 studio framing showcasing thick emerald bevels, clear/frosted
        // stencil contrast, and the rear high-contrast reference card
        eye = vec3(0.72 + orbit, 1.06, 2.82);
        at = vec3(-0.02, 0.60, 0.04);
        focal = 2.58;
    }

    vec3 fwd = safeNorm(at - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float groundT = rd.y < -0.002 ? min(FAR, -eye.y / rd.y) : FAR;
    vec2 h = tracePrimary(eye, rd, groundT);

    float hitT = (h.x > 0.0) ? h.x : min(groundT, FAR);
    vec3 pHit = eye + rd * hitT;
    float pxEst = hitT * (2.0 / (focal * minRes));
    float fw = clamp(length(fwidth(pHit)), pxEst * 0.65, pxEst * 4.5);

    if (h.x < 0.0) {
        if (groundT >= FAR) {
            vec3 sky = studioSky(rd, eye, 0.45, uLightMode) * 0.36;
            vec3 bg = benchColor(vec3(0.0, 0.0, -9.0), uLightMode) * 0.68;
            return mix(bg, sky, smoothstep(-0.02, 0.35, rd.y));
        }
        return benchColor(pHit, uLightMode);
    }

    if (h.y < 1.5) {
        vec3 n = calcGlassNormal(pHit);
        return shadeGlass(pHit, n, rd, fw);
    } else {
        vec3 n = calcCardNormal(pHit);
        return shadeCard(pHit, n, 0.0, uLightMode);
    }
}

void main() {
    // 2x rotated-grid supersampling
    vec3 c0 = renderSample(vec2(-0.24, 0.18));
    vec3 c1 = renderSample(vec2(0.24, -0.18));
    vec3 lin = 0.5 * (c0 + c1);
    vec3 mapped = acesToneMap(lin * 0.96);
    vec3 srgb = pow(max(mapped, vec3(1e-6)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
