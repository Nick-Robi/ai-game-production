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
// Constants & Scene Parameters
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float CARD_H = 0.016;
const float CARD_RAD = 0.002;
const float CARD_TOP = CARD_H + CARD_RAD;
const vec2  CARD_HALF = vec2(1.34, 0.96);
const float CARD_CORNER = 0.038;

const float PUCK_R = 0.74;
const float PUCK_H = 0.54;
const float PUCK_CH = 0.024;
const float PUCK_RAD = 0.0035;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

// -----------------------------------------------------------------------------
// Puck Motion (uOpen slides faceplate laterally across the target card)
// -----------------------------------------------------------------------------
vec2 getPuckCenter() {
    float s = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));
    return vec2(mix(-0.08, 0.56, s), mix(0.02, -0.06, s));
}

// -----------------------------------------------------------------------------
// 2D SDF Primitives for High-Contrast Optical Target Card
// -----------------------------------------------------------------------------
float sdBox2D(vec2 p, vec2 b) {
    vec2 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
}

float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h);
}

float sdRing2D(vec2 p, float r, float halfW) {
    return abs(length(p) - r) - halfW;
}

// Bold geometric DIN-style glyphs (normalized roughly to [-0.5, 0.5] x [-0.7, 0.7])
float glyphF(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.36, -0.62), vec2(-0.36, 0.62));
    d = min(d, sdSegment2D(p, vec2(-0.36, -0.62), vec2(0.38, -0.62)));
    d = min(d, sdSegment2D(p, vec2(-0.36, -0.02), vec2(0.24, -0.02)));
    return d - 0.125;
}

float glyphO(vec2 p) {
    vec2 q = abs(p) - vec2(0.02, 0.24);
    float d = abs(length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.38);
    return d - 0.125;
}

float glyphP(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.36, -0.62), vec2(-0.36, 0.62));
    d = min(d, sdSegment2D(p, vec2(-0.36, -0.62), vec2(0.10, -0.62)));
    d = min(d, sdSegment2D(p, vec2(-0.36, 0.02), vec2(0.10, 0.02)));
    vec2 q = p - vec2(0.10, -0.30);
    float arc = abs(length(q) - 0.32);
    if (q.x < 0.0) arc = min(length(q - vec2(0.0, -0.32)), length(q - vec2(0.0, 0.32)));
    d = min(d, arc);
    return d - 0.125;
}

float glyph1(vec2 p) {
    float d = sdSegment2D(p, vec2(0.05, -0.62), vec2(0.05, 0.62));
    d = min(d, sdSegment2D(p, vec2(-0.26, -0.34), vec2(0.05, -0.62)));
    d = min(d, sdSegment2D(p, vec2(-0.26, 0.62), vec2(0.32, 0.62)));
    return d - 0.12;
}

float glyph0(vec2 p) {
    vec2 q = abs(p) - vec2(0.0, 0.26);
    float d = abs(length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.36);
    // Subtle precision slash through zero
    float sl = sdSegment2D(p, vec2(-0.20, 0.24), vec2(0.20, -0.24));
    return min(d - 0.12, sl - 0.055);
}

// -----------------------------------------------------------------------------
// Printed Calibration Target Card Texture (Crisp High-Contrast Red & Black)
// -----------------------------------------------------------------------------
vec3 sampleTargetCard(vec2 xz, float fw) {
    float aa = max(fw * 0.75, 0.0006);

    // Archival bright matte-satin cardstock with fine paper fiber grain
    float grain = (noise2D(xz * 140.0) - 0.5) * 0.022 + (noise2D(xz * 420.0) - 0.5) * 0.012;
    vec3 paperCol = vec3(0.905, 0.892, 0.865) + grain;
    vec3 blackInk = vec3(0.048, 0.050, 0.055);
    vec3 redInk   = vec3(0.76, 0.095, 0.075);

    // Outer technical border
    float dBorderOut = abs(sdBox2D(xz, CARD_HALF - vec2(0.075))) - 0.009;
    float dBorderIn  = abs(sdBox2D(xz, CARD_HALF - vec2(0.105))) - 0.0035;

    // Corner L-fiducials
    vec2 qCorner = abs(xz) - (CARD_HALF - vec2(0.165));
    float dFid = min(
        sdBox2D(qCorner - vec2(0.0, 0.03), vec2(0.045, 0.006)),
        sdBox2D(qCorner - vec2(0.03, 0.0), vec2(0.006, 0.045))
    );

    // Primary vermilion-red crosshairs spanning the card
    float dRedH = sdBox2D(xz, vec2(CARD_HALF.x - 0.13, 0.0085));
    float dRedV = sdBox2D(xz, vec2(0.0085, CARD_HALF.y - 0.13));
    float dRedCross = min(dRedH, dRedV);

    // Concentric calibration rings
    float dRing1 = sdRing2D(xz, 0.22, 0.0055);
    float dRing2 = sdRing2D(xz, 0.46, 0.0085); // Red precision ring
    float dRing3 = sdRing2D(xz, 0.74, 0.0065);

    // Millimeter ruler ticks along the X and Z axes
    float tickX = abs(fract(xz.x * 12.5 + 0.5) - 0.5) / 12.5;
    float majorX = step(0.45, fract(xz.x * 2.5 + 0.25));
    float tickH = mix(0.036, 0.022, majorX);
    float dTicksX = max(tickX - 0.0032, abs(xz.y) - tickH);
    dTicksX = max(dTicksX, abs(xz.x) - (CARD_HALF.x - 0.16));
    dTicksX = max(dTicksX, 0.17 - abs(xz.x));

    float tickZ = abs(fract(xz.y * 12.5 + 0.5) - 0.5) / 12.5;
    float majorZ = step(0.45, fract(xz.y * 2.5 + 0.25));
    float tickW = mix(0.036, 0.022, majorZ);
    float dTicksZ = max(tickZ - 0.0032, abs(xz.x) - tickW);
    dTicksZ = max(dTicksZ, abs(xz.y) - (CARD_HALF.y - 0.16));
    dTicksZ = max(dTicksZ, 0.17 - abs(xz.y));

    // Central high-contrast optical quadrant fiducial (Secchi-disk target)
    float rC = length(xz);
    float quadMask = step(0.0, xz.x * xz.y);
    float dQuad = max(rC - 0.135, 0.042 - rC);
    float dCenterRedDot = rC - 0.036;

    // Bold geometric typography: "FOP" centered above crosshair
    float sBig = 0.175;
    float dF = glyphF((xz - vec2(-0.24, -0.33)) / sBig) * sBig;
    float dO = glyphO((xz - vec2( 0.00, -0.33)) / sBig) * sBig;
    float dP = glyphP((xz - vec2( 0.24, -0.33)) / sBig) * sBig;
    float dTextBlack = min(min(dF, dO), dP);

    // Bold red "10" below crosshair
    float sNum = 0.155;
    float d1 = glyph1((xz - vec2(-0.12, 0.32)) / sNum) * sNum;
    float d0 = glyph0((xz - vec2( 0.13, 0.32)) / sNum) * sNum;
    float dTextRed = min(d1, d0);

    // USAF-1951 style 3-bar optical resolution test clusters (right & left flanks)
    float dBars = 1e5;
    // Right cluster A (vertical bars)
    for (int i = 0; i < 3; i++) {
        float fi = float(i) - 1.0;
        dBars = min(dBars, sdBox2D(xz - vec2(0.60 + fi * 0.046, -0.26), vec2(0.0115, 0.085)));
        dBars = min(dBars, sdBox2D(xz - vec2(0.84, -0.26 + fi * 0.046), vec2(0.085, 0.0115)));
    }
    // Right cluster B (finer resolution bars)
    for (int i = 0; i < 3; i++) {
        float fi = float(i) - 1.0;
        dBars = min(dBars, sdBox2D(xz - vec2(0.60 + fi * 0.028, 0.26), vec2(0.007, 0.062)));
        dBars = min(dBars, sdBox2D(xz - vec2(0.80, 0.26 + fi * 0.028), vec2(0.062, 0.007)));
    }
    // Left cluster (bold bars)
    for (int i = 0; i < 3; i++) {
        float fi = float(i) - 1.0;
        dBars = min(dBars, sdBox2D(xz - vec2(-0.76 + fi * 0.052, 0.26), vec2(0.013, 0.095)));
        dBars = min(dBars, sdBox2D(xz - vec2(-0.76, -0.26 + fi * 0.052), vec2(0.095, 0.013)));
    }

    // Bottom alternating step-wedge calibration strip
    float dStripBox = sdBox2D(xz - vec2(0.0, 0.72), vec2(0.88, 0.042));
    float stripCell = step(0.5, fract(xz.x * 4.5 + 0.5));
    float dStripOutline = abs(dStripBox) - 0.004;

    // Combine black elements
    float dBlack = min(dBorderOut, dFid);
    dBlack = min(dBlack, min(dRing1, dRing3));
    dBlack = min(dBlack, min(dTicksX, dTicksZ));
    dBlack = min(dBlack, dTextBlack);
    dBlack = min(dBlack, dBars);
    dBlack = min(dBlack, dStripOutline);

    // Combine red elements
    float dRed = min(dRedCross, dRing2);
    dRed = min(dRed, dBorderIn);
    dRed = min(dRed, dTextRed);
    dRed = min(dRed, dCenterRedDot);

    // Antialiased ink compositing
    vec3 col = paperCol;

    // Quadrant Secchi sectors
    float quadAlpha = (1.0 - smoothstep(-aa, aa, dQuad)) * quadMask;
    col = mix(col, blackInk, quadAlpha);

    // Step-wedge alternating blocks
    float stripAlpha = (1.0 - smoothstep(-aa, aa, dStripBox)) * stripCell;
    col = mix(col, blackInk, stripAlpha);

    // Main black ink layer
    float blackAlpha = 1.0 - smoothstep(-aa, aa, dBlack);
    col = mix(col, blackInk, blackAlpha);

    // Crisp vermilion-red ink layer on top
    float redAlpha = 1.0 - smoothstep(-aa, aa, dRed);
    col = mix(col, redInk, redAlpha);

    return col;
}

// -----------------------------------------------------------------------------
// Exact Hexagonal Lattice for Fused Optical-Fibre Cores
// -----------------------------------------------------------------------------
vec4 hexGrid(vec2 p) {
    const vec2 s = vec2(1.0, 1.73205080757);
    const vec2 hs = s * 0.5;
    vec2 a = mod(p, s) - hs;
    vec2 b = mod(p - hs, s) - hs;
    vec2 gv = (dot(a, a) < dot(b, b)) ? a : b;
    vec2 id = p - gv;
    return vec4(gv, id);
}

float sdHexagon(vec2 p) {
    p = abs(p);
    return max(dot(p, vec2(0.5, 0.86602540378)), p.x);
}

// -----------------------------------------------------------------------------
// 3D Signed Distance Field
// -----------------------------------------------------------------------------
float sdCard(vec3 p) {
    vec2 q = abs(p.xz) - (CARD_HALF - CARD_CORNER);
    float d2 = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - CARD_CORNER;
    vec2 w = vec2(d2, abs(p.y - CARD_H * 0.5) - CARD_H * 0.5);
    return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - CARD_RAD;
}

float sdFaceplate(vec3 p, vec2 center) {
    float x = length(p.xz - center);
    float halfH = PUCK_H * 0.5;
    float y = abs(p.y - (CARD_TOP + halfH));
    float R0 = PUCK_R - PUCK_RAD;
    float H0 = halfH - PUCK_RAD;
    float dx = x - R0;
    float dy = y - H0;
    float dc = (dx + dy + PUCK_CH) * 0.70710678;

    if (dx <= 0.0 && dy <= 0.0 && dc <= 0.0) {
        return max(max(dx, dy), dc) - PUCK_RAD;
    }
    float dTop   = length(vec2(max(x - (R0 - PUCK_CH), 0.0), dy));
    float dSide  = length(vec2(dx, max(y - (H0 - PUCK_CH), 0.0)));
    vec2 pa = vec2(x - (R0 - PUCK_CH), y - H0);
    vec2 ba = vec2(PUCK_CH, -PUCK_CH);
    float t = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    float dChamf = length(pa - ba * t);
    return min(min(dTop, dSide), dChamf) - PUCK_RAD;
}

float mapHero(vec3 p) {
    float dCard = sdCard(p);
    float dPuck = sdFaceplate(p, getPuckCenter());
    return min(dCard, dPuck);
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.00075;
    return normalize(
        k.xyy * map(p + k.xyy * h) +
        k.yyx * map(p + k.yyx * h) +
        k.yxy * map(p + k.yxy * h) +
        k.xxx * map(p + k.xxx * h)
    );
}

// Rule (3): Clean hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.004 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment Sky (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 col;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio
        col = mix(vec3(0.11), vec3(0.24), smoothstep(-0.1, 0.85, y));
    } else if (uLightMode == 2) {
        // Grazing dramatic studio
        col = mix(vec3(0.075, 0.08, 0.09), vec3(0.17, 0.18, 0.20), smoothstep(-0.1, 0.9, y));
    } else if (uLightMode == 3) {
        // Backlit studio
        col = mix(vec3(0.08, 0.09, 0.105), vec3(0.19, 0.21, 0.24), smoothstep(-0.1, 0.85, y));
    } else {
        // Hero architectural studio
        col = mix(vec3(0.10, 0.105, 0.115), vec3(0.24, 0.255, 0.275), smoothstep(-0.1, 0.85, y));
    }

    // Rectangular overhead/angled softbox helper
    vec3 keyDir, fillDir, rimDir;
    vec3 keyTint, fillTint, rimTint;
    float keyPow = 1.0, fillPow = 1.0, rimPow = 1.0;

    if (uLightMode == 1) {
        keyDir   = normalize(vec3(-0.55, 0.72, 0.42));
        fillDir  = normalize(vec3( 0.72, 0.48, 0.50));
        rimDir   = normalize(vec3( 0.15, 0.55, -0.82));
        keyTint  = vec3(1.0);
        fillTint = vec3(1.0);
        rimTint  = vec3(1.0);
        keyPow = 2.4; fillPow = 0.85; rimPow = 1.4;
    } else if (uLightMode == 2) {
        keyDir   = normalize(vec3(-0.92, 0.24, 0.30));
        fillDir  = normalize(vec3( 0.78, 0.38, 0.48));
        rimDir   = normalize(vec3( 0.35, 0.40, -0.85));
        keyTint  = vec3(1.05, 0.97, 0.88);
        fillTint = vec3(0.84, 0.91, 1.02);
        rimTint  = vec3(0.95, 0.98, 1.05);
        keyPow = 2.8; fillPow = 0.55; rimPow = 1.3;
    } else if (uLightMode == 3) {
        keyDir   = normalize(vec3(-0.20, 0.42, -0.88));
        fillDir  = normalize(vec3( 0.65, 0.55, 0.52));
        rimDir   = normalize(vec3( 0.28, 0.48, -0.83));
        keyTint  = vec3(0.96, 0.99, 1.06);
        fillTint = vec3(0.92, 0.94, 0.98);
        rimTint  = vec3(1.05, 1.01, 0.95);
        keyPow = 3.2; fillPow = 0.65; rimPow = 2.4;
    } else {
        keyDir   = normalize(vec3(-0.55, 0.72, 0.42));
        fillDir  = normalize(vec3( 0.74, 0.45, 0.49));
        rimDir   = normalize(vec3( 0.18, 0.52, -0.83));
        keyTint  = vec3(1.03, 0.99, 0.94);
        fillTint = vec3(0.88, 0.94, 1.03);
        rimTint  = vec3(0.96, 0.99, 1.04);
        keyPow = 2.45; fillPow = 0.85; rimPow = 1.5;
    }

    // Softbox shapes (crisp feathered studio diffusers)
    float sbKey  = smoothstep(0.84, 0.95, dot(rd, keyDir));
    float sbFill = smoothstep(0.76, 0.92, dot(rd, fillDir));
    float sbRim  = smoothstep(0.86, 0.965, dot(rd, rimDir));

    // Overhead strip softbox for crisp glass top reflection
    float strip = smoothstep(0.78, 0.93, rd.y) * smoothstep(0.55, 0.15, abs(rd.x + 0.18));

    col += keyTint  * sbKey  * keyPow;
    col += fillTint * sbFill * fillPow;
    col += rimTint  * sbRim  * rimPow;
    col += (uLightMode == 1 ? vec3(1.0) : vec3(0.98, 0.99, 1.02)) * strip * 1.15;

    // Negative-fill studio flags (black velvet absorbers for crisp optical glass contrast)
    float flagL = smoothstep(0.72, 0.90, dot(rd, normalize(vec3(-0.92, 0.22, -0.32))));
    float flagR = smoothstep(0.74, 0.91, dot(rd, normalize(vec3( 0.90, 0.18, -0.38))));
    col *= (1.0 - 0.62 * max(flagL, flagR));

    // Subtle ground bounce below horizon
    col = mix(col, col * 0.55 + vec3(0.055), smoothstep(0.05, -0.25, y));
    return col;
}

// -----------------------------------------------------------------------------
// PBR Microfacet Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float D_GGX_Aniso(float NoH, float ToH, float BoH, float ax, float ay) {
    float d = (ToH * ToH) / (ax * ax) + (BoH * BoH) / (ay * ay) + NoH * NoH;
    return 1.0 / (PI * ax * ay * d * d + 1e-6);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float k = (rough + 1.0);
    k = (k * k) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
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
// Main Lighting Setup
// -----------------------------------------------------------------------------
void getLightRig(
    out vec3 keyDir, out vec3 keyCol,
    out vec3 fillDir, out vec3 fillCol,
    out vec3 rimDir, out vec3 rimCol
) {
    if (uLightMode == 1) {
        // Pure neutral grayscale
        keyDir  = normalize(vec3(-0.55, 0.72, 0.42));
        keyCol  = vec3(1.65);
        fillDir = normalize(vec3( 0.72, 0.48, 0.50));
        fillCol = vec3(0.55);
        rimDir  = normalize(vec3( 0.15, 0.55, -0.82));
        rimCol  = vec3(0.85);
    } else if (uLightMode == 2) {
        // Grazing / raking key
        keyDir  = normalize(vec3(-0.92, 0.24, 0.30));
        keyCol  = vec3(2.15, 1.98, 1.80);
        fillDir = normalize(vec3( 0.78, 0.38, 0.48));
        fillCol = vec3(0.42, 0.46, 0.52);
        rimDir  = normalize(vec3( 0.35, 0.40, -0.85));
        rimCol  = vec3(0.90, 0.94, 1.02);
    } else if (uLightMode == 3) {
        // Backlit
        keyDir  = normalize(vec3(-0.20, 0.42, -0.88));
        keyCol  = vec3(2.05, 2.12, 2.25);
        fillDir = normalize(vec3( 0.65, 0.55, 0.52));
        fillCol = vec3(0.58, 0.60, 0.63);
        rimDir  = normalize(vec3( 0.28, 0.48, -0.83));
        rimCol  = vec3(1.35, 1.30, 1.22);
    } else {
        // Hero studio lighting
        keyDir  = normalize(vec3(-0.55, 0.72, 0.42));
        keyCol  = vec3(1.72, 1.66, 1.58);
        fillDir = normalize(vec3( 0.74, 0.45, 0.49));
        fillCol = vec3(0.50, 0.54, 0.60);
        rimDir  = normalize(vec3( 0.18, 0.52, -0.83));
        rimCol  = vec3(0.92, 0.96, 1.02);
    }
}

// -----------------------------------------------------------------------------
// Main Entry Point
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;
    vec2 puckCenter = getPuckCenter();

    // Camera setup (0 = Hero 3/4, 1 = ~2.5x Macro on hex-fiber top face & bevel)
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x Macro framing the top face, bevel & silky striated wall
        ta = vec3(puckCenter.x + 0.18, CARD_TOP + PUCK_H * 0.76, puckCenter.y + 0.34);
        ro = ta + vec3(0.32, 0.74, 0.96);
        fov = 0.62;
    } else {
        // Hero 3/4 studio framing
        ta = vec3(0.06, 0.24, -0.02);
        ro = vec3(0.38, 1.98, 2.52);
        fov = 0.60;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + (1.0 / fov) * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = studioEnv(rd) * 0.45;

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Rule (2): Exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        // Light rig
        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        getLightRig(keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

        // Rule (3): Clean hero-only soft shadow
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 4.5, 14.0);
        float ao = calcAO(p, N);

        // Screen-space footprint for fwidth antialiasing (safely clamped at silhouettes)
        float fwXZ = clamp(length(fwidth(p.xz)), 0.0005, 0.06);

        if (isBench) {
            // Architectural dark-slate matte studio bench
            float g1 = (noise2D(p.xz * 26.0) - 0.5) * 0.016;
            float g2 = (noise2D(p.xz * 120.0) - 0.5) * 0.010;
            vec3 albedo = (uLightMode == 1)
                ? vec3(0.155 + g1 + g2)
                : vec3(0.138, 0.146, 0.158) + g1 + g2;

            float rough = 0.58;
            vec3 F0 = vec3(0.038);

            float NoL1 = max(dot(N, keyDir), 0.0);
            float NoL2 = max(dot(N, fillDir), 0.0);
            float NoL3 = max(dot(N, rimDir), 0.0);
            float NoV  = max(dot(N, V), 0.001);

            vec3 H1 = normalize(keyDir + V);
            vec3 spec1 = D_GGX(max(dot(N, H1), 0.0), rough * rough)
                       * G_SchlickGGX(NoV, NoL1, rough)
                       * F_Schlick(max(dot(H1, V), 0.0), F0)
                       / (4.0 * NoV * NoL1 + 1e-4);

            vec3 diff = albedo / PI;
            col  = (diff * NoL1 + spec1 * NoL1) * keyCol * shKey;
            col += diff * NoL2 * fillCol * ao;
            col += diff * NoL3 * rimCol * 0.45 * ao;

            // Studio sky ambient & subtle specular reflection
            vec3 R = reflect(-V, N);
            vec3 envSpec = studioEnv(R) * F_Schlick(NoV, F0) * 0.35;
            col += albedo * studioEnv(N) * 0.38 * ao + envSpec * ao;

            // Gentle studio vignette toward far bench horizon
            float fog = smoothstep(3.5, 11.5, t);
            col = mix(col, studioEnv(rd) * 0.42, fog);
        } else {
            // Distinguish Target Card vs Fiber-Optic Faceplate Puck
            float dCard = sdCard(p);
            float dPuck = sdFaceplate(p, puckCenter);
            bool isPuck = (dPuck <= dCard + 0.0008);

            if (!isPuck) {
                // -------------------------------------------------------------
                // Crisp High-Contrast Printed Target Card
                // -------------------------------------------------------------
                vec3 albedo = sampleTargetCard(p.xz, fwXZ);
                // Card edge paper thickness shows warm archival cardstock core
                if (N.y < 0.7) {
                    albedo = vec3(0.84, 0.825, 0.79);
                }

                float rough = 0.46;
                vec3 F0 = vec3(0.032);
                float NoV = max(dot(N, V), 0.001);

                float NoL1 = max(dot(N, keyDir), 0.0);
                float NoL2 = max(dot(N, fillDir), 0.0);
                float NoL3 = max(dot(N, rimDir), 0.0);

                vec3 H1 = normalize(keyDir + V);
                vec3 spec1 = D_GGX(max(dot(N, H1), 0.0), rough * rough)
                           * G_SchlickGGX(NoV, NoL1, rough)
                           * F_Schlick(max(dot(H1, V), 0.0), F0)
                           / (4.0 * NoV * NoL1 + 1e-4);

                vec3 diff = albedo / PI;
                col  = (diff * NoL1 + spec1 * NoL1) * keyCol * shKey;
                col += diff * NoL2 * fillCol * ao;
                col += diff * NoL3 * rimCol * 0.35 * ao;
                col += albedo * studioEnv(N) * 0.36 * ao;
                col += studioEnv(reflect(-V, N)) * F_Schlick(NoV, F0) * 0.18 * ao;
            } else {
                // -------------------------------------------------------------
                // 3D Cylindrical Glass Fiber-Optic Faceplate (Ulexite Conduit)
                // -------------------------------------------------------------
                vec2 localXZ = p.xz - puckCenter;
                float rLocal = length(localXZ);
                float NoV = max(dot(N, V), 0.001);

                // Zone classification: Top polished face, 45-deg optical bevel, Vertical side wall
                float topZone   = smoothstep(0.82, 0.96, N.y);
                float bevelZone = smoothstep(0.25, 0.62, N.y) * (1.0 - topZone);
                float sideZone  = 1.0 - smoothstep(0.18, 0.42, N.y);

                // --- 1. TOP FACE: Zero-Parallax Optical-Fiber Teleportation ---
                const float fiberPitch = 0.0165;
                vec2 fp = localXZ / fiberPitch;
                float fwHex = clamp(length(fwidth(fp)), 0.005, 2.4);

                vec4 hg = hexGrid(fp);
                float dHex = sdHexagon(hg.xy);
                float coreR = 0.42;

                // fwidth-antialiased hexagonal fiber core mask
                float aaHex = clamp(fwHex * 0.72, 0.008, 0.48);
                float rawCore = 1.0 - smoothstep(coreR - aaHex, coreR + aaHex, dHex);
                float hexFade = smoothstep(0.32, 1.15, fwHex);
                float coreMask = mix(rawCore, 0.74, hexFade);

                // Subtle per-fiber transmittance micro-variation (~3%)
                float fiberRand = hash12(floor(hg.zw * 2.0 + 0.5));
                float fiberGain = mix(0.955 + 0.075 * fiberRand, 1.0, hexFade);

                // Secondary hexagonal multifiber bundle EMA seam (authentic fused FOP)
                vec2 bp = localXZ / (fiberPitch * 7.5);
                float fwB = clamp(length(fwidth(bp)), 0.002, 1.5);
                vec4 hb = hexGrid(bp);
                float dB = sdHexagon(hb.xy);
                float aaB = clamp(fwB * 0.75, 0.004, 0.25);
                float bundleSeam = mix(smoothstep(0.465 - aaB, 0.495 + aaB, dB), 0.0, smoothstep(0.28, 0.95, fwB));

                // Sample printed target card directly beneath each fiber (ZERO PARALLAX!)
                vec2 fiberWorldXZ = puckCenter + hg.zw * fiberPitch;
                vec2 sampleXZ = mix(fiberWorldXZ, p.xz, hexFade);

                // Check if fiber lies over the target card or over the bench
                float overCard = 1.0 - smoothstep(-0.004, 0.004, sdBox2D(sampleXZ, CARD_HALF - vec2(0.01)));
                vec3 underlying = mix(
                    vec3(0.145, 0.152, 0.165),
                    sampleTargetCard(sampleXZ, max(fwXZ, fiberPitch * 0.35 * (1.0 - hexFade))),
                    overCard
                );

                // Optical fiber core transmittance + slight borosilicate/lanthanum glass tint
                vec3 glassTint = (uLightMode == 1) ? vec3(0.96) : vec3(0.945, 0.985, 0.968);
                vec3 cladCol   = (uLightMode == 1) ? vec3(0.075) : vec3(0.055, 0.068, 0.072);

                // Subtle fiber-core acceptance profile (brighter center of each core)
                float coreProfile = mix(1.06 - 0.22 * smoothstep(0.0, coreR, dHex), 1.0, hexFade);
                vec3 fopSurface = mix(cladCol, underlying * glassTint * fiberGain * coreProfile, coreMask);
                fopSurface *= (1.0 - 0.11 * bundleSeam);

                // Top face irradiance (card is illuminated through the bundle from above)
                float topNoL1 = max(dot(vec3(0.0, 1.0, 0.0), keyDir), 0.0);
                float topNoL2 = max(dot(vec3(0.0, 1.0, 0.0), fillDir), 0.0);
                float topNoL3 = max(dot(vec3(0.0, 1.0, 0.0), rimDir), 0.0);
                vec3 topIrrad = (keyCol * topNoL1 * 0.92 + fillCol * topNoL2 * 0.85 + rimCol * topNoL3 * 0.35) / PI
                              + studioEnv(vec3(0.0, 1.0, 0.0)) * 0.36;

                // Numerical aperture angular coupling (stays crisp across viewing angles, gentle grazing dip)
                float naCoupling = mix(0.68, 1.0, pow(NoV, 0.35));
                vec3 topTransmitted = fopSurface * topIrrad * naCoupling;

                // --- 2. VERTICAL SIDE WALL: Silky Dark-Cladding Vertical Striation Sheen ---
                vec3 lDirs[3] = vec3[3](keyDir, fillDir, rimDir);
                vec3 lCols[3] = vec3[3](keyCol * shKey, fillCol * ao, rimCol * 0.95);
                vec3 sideCol = vec3(0.0);

                if (sideZone + bevelZone > 0.001) {
                    float theta = atan(localXZ.y, localXZ.x + 1e-6);
                    float circCoord = theta * PUCK_R / fiberPitch;
                    float fwCirc = clamp(abs(fwidth(circCoord)), 0.01, 2.5);

                    // Fine vertical optical fiber striations along circumference
                    float striaPhase = fract(circCoord);
                    float striaWave = 0.5 + 0.5 * cos(striaPhase * 2.0 * PI);
                    float striaHash = hash11(floor(circCoord));
                    float striaFade = smoothstep(0.45, 1.6, fwCirc);
                    float stria = mix(0.68 + 0.32 * striaWave * (0.75 + 0.5 * striaHash), 0.84, striaFade);

                    // Macro vertical multifiber bundle bands on side wall
                    float bCoord = theta * PUCK_R / (fiberPitch * 7.5);
                    float bSeam = mix(
                        smoothstep(0.42, 0.50, abs(fract(bCoord) - 0.5)),
                        0.0,
                        smoothstep(0.35, 1.2, abs(fwidth(bCoord)))
                    );

                    // Guarded anisotropic tangent frame on cylinder wall: T = horizontal tangent, B = vertical fiber axis
                    vec3 upRef = (abs(N.y) > 0.99) ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
                    vec3 T_axis = normalize(cross(upRef, N));
                    vec3 B_axis = normalize(cross(N, T_axis));

                    vec3 sideBase = (uLightMode == 1)
                        ? vec3(0.068)
                        : vec3(0.048, 0.060, 0.066);
                    sideBase *= stria * (1.0 - 0.16 * bSeam);

                    // Subtle bottom optical bleed where the faceplate touches the bright target card
                    float hNorm = clamp((p.y - CARD_TOP) / PUCK_H, 0.0, 1.0);
                    float bottomBleed = exp(-hNorm * 14.0) * 0.22;
                    vec3 cardEdgeCol = sampleTargetCard(p.xz, max(fwXZ, 0.01));
                    sideBase += cardEdgeCol * bottomBleed * 0.35;

                    // Silky anisotropic fiber-cladding sheen (vertical fibers spread reflection horizontally)
                    float ax = 0.42; // Wide horizontal silky sheen across curved wall
                    float ay = 0.11; // Tight vertical sheen perpendicular to fiber axis
                    vec3 sideF0 = (uLightMode == 1) ? vec3(0.11) : vec3(0.095, 0.115, 0.125);

                    for (int i = 0; i < 3; i++) {
                        vec3 L = lDirs[i];
                        float NoL = max(dot(N, L), 0.0);
                        if (NoL > 0.0) {
                            vec3 H = normalize(L + V);
                            float NoH = max(dot(N, H), 0.0);
                            float ToH = dot(T_axis, H);
                            float BoH = dot(B_axis, H);
                            float VoH = max(dot(V, H), 0.0);

                            float D_aniso = D_GGX_Aniso(NoH, ToH, BoH, ax, ay);
                            float G_aniso = G_SchlickGGX(NoV, NoL, 0.26);
                            vec3  F_aniso = F_Schlick(VoH, sideF0);
                            vec3  silkSpec = (D_aniso * G_aniso * F_aniso) / (4.0 * NoV * NoL + 1e-4);

                            // Modulate silky sheen by fine vertical striations
                            silkSpec *= mix(0.72, 1.32, stria);

                            sideCol += (sideBase / PI + silkSpec * 0.55) * NoL * lCols[i];
                        }
                    }
                    // Ambient silky environment wrap on side wall
                    vec3 R_side = reflect(-V, N);
                    vec3 envSide = studioEnv(R_side);
                    sideCol += sideBase * studioEnv(N) * 0.55 * ao;
                    sideCol += envSide * F_Schlick(NoV, sideF0) * mix(0.65, 1.15, stria) * 0.42 * ao;
                }

                // --- 3. POLISHED 45-DEGREE OPTICAL BEVEL ---
                vec3 bevelTint = (uLightMode == 1) ? vec3(0.24) : vec3(0.16, 0.24, 0.22);
                vec3 bevelCol = mix(sideCol, topTransmitted * 0.72 + bevelTint * studioEnv(N) * 0.45, 0.48);

                // Combine interior body response across top, bevel, side
                vec3 bodyCol = topTransmitted * topZone + bevelCol * bevelZone + sideCol * sideZone;

                // --- 4. OPTICALLY POLISHED OUTER GLASS COAT (Fresnel Specular) ---
                float glassRough = mix(0.055, 0.024, topZone);
                vec3 glassF0 = vec3(0.046); // Fused silica / lanthanum optical glass (IOR ~ 1.55)
                vec3 F_view = F_Schlick(NoV, glassF0);

                // Direct specular reflections of studio softboxes on polished glass
                vec3 coatSpec = vec3(0.0);
                for (int i = 0; i < 3; i++) {
                    vec3 L = lDirs[i];
                    float NoL = max(dot(N, L), 0.0);
                    if (NoL > 0.0) {
                        vec3 H = normalize(L + V);
                        float NoH = max(dot(N, H), 0.0);
                        float VoH = max(dot(V, H), 0.0);
                        float D = D_GGX(NoH, glassRough * glassRough);
                        float G = G_SchlickGGX(NoV, NoL, glassRough);
                        vec3  F = F_Schlick(VoH, glassF0);
                        coatSpec += (D * G * F) / (4.0 * NoV * NoL + 1e-4) * NoL * lCols[i];
                    }
                }

                // Crisp studio environment reflection in the polished glass surface
                vec3 envRefl = studioEnv(reflect(-V, N));
                // Subtle glass-rim internal edge glow on top bevel
                float rimCatch = pow(1.0 - NoV, 3.0) * bevelZone * 0.35;

                // Energy-conserving glass coat over fiber-optic body
                col = bodyCol * (1.0 - F_view * 0.85) + envRefl * F_view * mix(0.65, 0.92, topZone) + coatSpec * 0.55 + envRefl * rimCatch;
            }
        }
    }

    // Pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Exposure & ACES Filmic Tone Mapping (hero lum safely in 10..246, 0% black/clipped)
    col *= 0.96;
    col = acesToneMap(col);
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
