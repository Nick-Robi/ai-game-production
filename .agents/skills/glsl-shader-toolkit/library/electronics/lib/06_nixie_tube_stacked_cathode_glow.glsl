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
const float TAU = 6.28318530718;

// Material IDs
const float MAT_BENCH    = 1.0;
const float MAT_BAKELITE = 2.0;
const float MAT_PIN      = 3.0;
const float MAT_CERAMIC  = 4.0;
const float MAT_ANODE    = 5.0;
const float MAT_CATH_7   = 6.0;
const float MAT_CATH_3   = 7.0;
const float MAT_CATH_8   = 8.0;
const float MAT_SUPPORT  = 9.0;

// -----------------------------------------------------------------------------
// Math & SDF Primitives
// -----------------------------------------------------------------------------

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h);
}

float sdArc2D(vec2 p, vec2 center, float radius, float aStart, float aEnd) {
    vec2 q = p - center;
    float a = atan(q.y, q.x);
    float mid = 0.5 * (aStart + aEnd);
    float halfSpan = 0.5 * (aEnd - aStart);
    float da = mod(a - mid + PI, TAU) - PI;
    if (abs(da) <= halfSpan) {
        return abs(length(q) - radius);
    }
    vec2 p1 = center + radius * vec2(cos(aStart), sin(aStart));
    vec2 p2 = center + radius * vec2(cos(aEnd), sin(aEnd));
    return min(length(p - p1), length(p - p2));
}

float sdCappedCylinder(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// -----------------------------------------------------------------------------
// Nixie Numeral 2D Centerline SDFs (centered at (0, 1.04))
// -----------------------------------------------------------------------------

// Numeral "7" (front cathode, z = +0.105)
float sdDigit7_2D(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.175, 0.33), vec2(0.185, 0.33));
    // Subtle left serif drop typical of IN-14/IN-18 tubes
    d = min(d, sdSegment2D(p, vec2(-0.175, 0.33), vec2(-0.175, 0.255)));
    // Slight curved stem down-left
    d = min(d, sdSegment2D(p, vec2(0.185, 0.33), vec2(0.02, 0.02)));
    d = min(d, sdSegment2D(p, vec2(0.02, 0.02), vec2(-0.075, -0.34)));
    return d;
}

// Numeral "3" (middle cathode, z = 0.000) - iconic flat-top Nixie "3"
float sdDigit3_2D(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.155, 0.33), vec2(0.165, 0.33));
    d = min(d, sdSegment2D(p, vec2(0.165, 0.33), vec2(0.005, 0.065)));
    // Lower circular bowl sweeping clockwise from top-center around right to lower-left
    float arc = sdArc2D(p, vec2(0.0, -0.135), 0.20, -2.55, 1.52);
    d = min(d, arc);
    return d;
}

// Numeral "8" (rear cathode, z = -0.105)
float sdDigit8_2D(vec2 p) {
    vec2 qTop = (p - vec2(0.0, 0.175)) * vec2(1.05, 1.0);
    float dTop = abs(length(qTop) - 0.152) / 1.05;
    vec2 qBot = (p - vec2(0.0, -0.155)) * vec2(1.02, 1.0);
    float dBot = abs(length(qBot) - 0.182) / 1.02;
    return min(dTop, dBot);
}

// Extrude a 2D centerline curve into a thin stamped metallic cathode wire
float sdCathodeWire(float d2d, float dz, float wireR) {
    vec2 q = vec2(d2d, max(abs(dz) - 0.004, 0.0));
    return length(q) - wireR;
}

float sdCathode7(vec3 p) {
    vec2 q = p.xy - vec2(0.0, 1.04);
    float d = sdCathodeWire(sdDigit7_2D(q), p.z - 0.105, 0.0175);
    // Tiny mounting tabs at bottom connecting to lead posts
    float stem = sdCapsule(p, vec3(-0.075, 0.70, 0.105), vec3(-0.075, 0.38, 0.105), 0.0085);
    return min(d, stem);
}

float sdCathode3(vec3 p) {
    vec2 q = p.xy - vec2(0.0, 1.04);
    float d = sdCathodeWire(sdDigit3_2D(q), p.z - 0.0, 0.0175);
    float stem = sdCapsule(p, vec3(0.0, 0.705, 0.0), vec3(0.0, 0.38, 0.0), 0.0085);
    return min(d, stem);
}

float sdCathode8(vec3 p) {
    vec2 q = p.xy - vec2(0.0, 1.04);
    float d = sdCathodeWire(sdDigit8_2D(q), p.z + 0.105, 0.0175);
    float stem = sdCapsule(p, vec3(0.09, 0.71, -0.105), vec3(0.09, 0.38, -0.105), 0.0085);
    return min(d, stem);
}

// Active cathode glow distance (returns blended distance to the active numeral wire)
float getActiveMix() {
    return smoothstep(0.12, 0.88, clamp(uOpen, 0.0, 1.0));
}

float sdActiveGlowWire(vec3 p, out float w7, out float w3) {
    float m = getActiveMix();
    w7 = 1.0 - m;
    w3 = m;
    vec2 q = p.xy - vec2(0.0, 1.04);
    float d7 = sdCathodeWire(sdDigit7_2D(q), p.z - 0.105, 0.0175);
    float d3 = sdCathodeWire(sdDigit3_2D(q), p.z - 0.0,   0.0175);
    return (w3 > 0.5) ? d3 : d7;
}

// -----------------------------------------------------------------------------
// Fine Hexagonal Anode Wire Cage
// -----------------------------------------------------------------------------

float hexEdgeDist(vec2 uv, float sx) {
    vec2 r = vec2(sx, sx * 1.7320508);
    vec2 h = r * 0.5;
    vec2 a = mod(uv, r) - h;
    vec2 b = mod(uv - h, r) - h;
    vec2 gv = (dot(a, a) < dot(b, b)) ? a : b;
    vec2 q = abs(gv);
    float dCenter = max(dot(q, vec2(0.5, 0.8660254)), q.x);
    return max(0.0, h.x - dCenter);
}

float sdAnodeCage(vec3 p) {
    const float R = 0.375;
    float r = length(p.xz);
    // Bounding shortcut outside cage shell
    float dShell = max(abs(r - R) - 0.016, abs(p.y - 1.04) - 0.56);
    if (dShell > 0.08) return dShell;

    // 18 exact periodic hexagons around circumference
    const float sx = (TAU * R) / 18.0;
    float theta = atan(p.z, p.x);
    vec2 uv = vec2(theta * R, p.y - 1.04);
    float edge = hexEdgeDist(uv, sx);

    float dy = max(abs(p.y - 1.04) - 0.52, 0.0);
    float dHex = length(vec2(length(vec2(r - R, edge)), dy)) - 0.0052;

    // Top and bottom structural anode rings
    float dRingBot = sdTorus(p - vec3(0.0, 0.52, 0.0), vec2(R, 0.0105));
    float dRingTop = sdTorus(p - vec3(0.0, 1.56, 0.0), vec2(R, 0.0105));

    // Two thin vertical anode bus struts at x = ±R
    float dStrutL = sdCapsule(p, vec3(-R, 0.38, 0.0), vec3(-R, 1.56, 0.0), 0.009);
    float dStrutR = sdCapsule(p, vec3( R, 0.38, 0.0), vec3( R, 1.56, 0.0), 0.009);

    return min(min(dHex, min(dRingBot, dRingTop)), min(dStrutL, dStrutR));
}

// -----------------------------------------------------------------------------
// Bakelite Pin Socket, Pins, Ceramic Wafer & Internal Support Hardware
// -----------------------------------------------------------------------------

float sdBakeliteSocket(vec3 p) {
    // Lower flanged base resting solidly on y = 0
    float dBase = sdCappedCylinder(p - vec3(0.0, 0.06, 0.0), 0.585, 0.06) - 0.015;
    // Main socket barrel with subtle grip flutes
    float ang = atan(p.z, p.x);
    float flute = 0.0045 * cos(ang * 24.0) * smoothstep(0.08, 0.14, p.y) * smoothstep(0.35, 0.29, p.y);
    float dBody = sdCappedCylinder(p - vec3(0.0, 0.21, 0.0), 0.535 + flute, 0.145) - 0.014;
    // Upper collar lip clasping the glass envelope
    float dCollar = sdCappedCylinder(p - vec3(0.0, 0.355, 0.0), 0.505, 0.032) - 0.012;
    float d = smin(dBase, dBody, 0.018);
    d = smin(d, dCollar, 0.016);

    // Subtle recessed pin-socket groove around lower rim
    float dGroove = sdTorus(p - vec3(0.0, 0.065, 0.0), vec2(0.585, 0.020));
    d = max(d, -dGroove);
    return d;
}

float sdSocketPins(vec3 p) {
    // 11 brass/nickel pin collars visible in the lower socket skirt
    float r = length(p.xz);
    if (abs(r - 0.565) > 0.12 || p.y > 0.16) return 1e4;
    float ang = atan(p.z, p.x);
    float sector = TAU / 11.0;
    float a = mod(ang + 0.5 * sector, sector) - 0.5 * sector;
    vec3 q = vec3(r * cos(a) - 0.565, p.y - 0.055, r * sin(a));
    return sdCappedCylinder(q, 0.018, 0.048) - 0.004;
}

float sdCeramicAndSupports(vec3 p, out float isCeramic) {
    // Lower white alumina ceramic insulator disc inside the glass base
    float dWafer = sdCappedCylinder(p - vec3(0.0, 0.40, 0.0), 0.415, 0.022) - 0.006;
    // Two ceramic spacer beads on side rods
    vec3 ps = vec3(abs(p.x) - 0.285, p.y - 1.04, p.z);
    float dBeadBot = sdCappedCylinder(ps - vec3(0.0, -0.42, 0.0), 0.026, 0.022) - 0.004;
    float dBeadTop = sdCappedCylinder(ps - vec3(0.0,  0.42, 0.0), 0.026, 0.022) - 0.004;
    float dCer = min(dWafer, min(dBeadBot, dBeadTop));

    // Metallic side support rods + top mica/metal getter ring
    float dRod = sdCapsule(vec3(abs(p.x), p.y, p.z), vec3(0.285, 0.40, 0.0), vec3(0.285, 1.54, 0.0), 0.011);
    float dTopRing = sdTorus(p - vec3(0.0, 1.62, 0.0), vec2(0.24, 0.012));
    // Rear dark metallic shield plate behind "8"
    float dShield = length(max(abs(p - vec3(0.0, 1.04, -0.215)) - vec3(0.22, 0.40, 0.006), 0.0)) - 0.006;
    float dSup = min(min(dRod, dTopRing), dShield);

    isCeramic = (dCer < dSup) ? 1.0 : 0.0;
    return min(dCer, dSup);
}

// -----------------------------------------------------------------------------
// Borosilicate Clear Glass Envelope (with Dome & Exhaust Pip)
// -----------------------------------------------------------------------------

float sdGlassOuter(vec3 p) {
    // Main cylindrical wall r = 0.485 from y = 0.34 to y = 1.58
    float dCyl = sdCappedCylinder(p - vec3(0.0, 0.96, 0.0), 0.485, 0.62);
    // Smooth dome shoulder centered at y = 1.56
    vec3 qDome = (p - vec3(0.0, 1.55, 0.0)) * vec3(1.0, 1.28, 1.0);
    float dDome = (length(qDome) - 0.485) / 1.28;
    float dBody = smin(dCyl, dDome, 0.085);

    // Exhaust pip on top (y = 1.90 to y = 2.13)
    float tPip = clamp((p.y - 1.90) / 0.22, 0.0, 1.0);
    float rPip = mix(0.082, 0.026, smoothstep(0.0, 1.0, tPip));
    float dPip = sdCapsule(p, vec3(0.0, 1.88, 0.0), vec3(0.0, 2.11, 0.0), rPip);

    float d = smin(dBody, dPip, 0.055);
    // Clip cleanly into the bakelite collar
    d = max(d, 0.33 - p.y);
    return d;
}

vec3 calcGlassNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.0014;
    return normalize(
        k.xyy * sdGlassOuter(p + k.xyy * h) +
        k.yyx * sdGlassOuter(p + k.yyx * h) +
        k.yxy * sdGlassOuter(p + k.yxy * h) +
        k.xxx * sdGlassOuter(p + k.xxx * h)
    );
}

// -----------------------------------------------------------------------------
// Unified Opaque Hero Map (used for normals, shadows, and bench test)
// -----------------------------------------------------------------------------

vec2 mapHeroMat(vec3 p) {
    vec2 res = vec2(sdBakeliteSocket(p), MAT_BAKELITE);

    float dPin = sdSocketPins(p);
    if (dPin < res.x) res = vec2(dPin, MAT_PIN);

    // Interior assembly bounding check
    if (length(p.xz) < 0.56 && p.y > 0.30 && p.y < 1.80) {
        float isCer = 0.0;
        float dCS = sdCeramicAndSupports(p, isCer);
        if (dCS < res.x) res = vec2(dCS, (isCer > 0.5) ? MAT_CERAMIC : MAT_SUPPORT);

        float dAn = sdAnodeCage(p);
        if (dAn < res.x) res = vec2(dAn, MAT_ANODE);

        float d7 = sdCathode7(p);
        if (d7 < res.x) res = vec2(d7, MAT_CATH_7);

        float d3 = sdCathode3(p);
        if (d3 < res.x) res = vec2(d3, MAT_CATH_3);

        float d8 = sdCathode8(p);
        if (d8 < res.x) res = vec2(d8, MAT_CATH_8);
    }
    return res;
}

float mapHero(vec3 p) {
    return mapHeroMat(p).x;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Rule 1: Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.0012;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// Rule 3: Clean hero-only soft shadow (no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 6.0) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.055 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.15, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Lighting Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------

vec3 evalStudioEnv(vec3 rd, int mode) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base dark cyclorama studio gradient (never crushed to pure black)
    vec3 baseCol = mix(vec3(0.055, 0.058, 0.064), vec3(0.11, 0.118, 0.132), smoothstep(-0.2, 0.75, y));
    if (mode == 1) {
        // Pure neutral grayscale studio sweep
        baseCol = mix(vec3(0.11), vec3(0.24), smoothstep(-0.2, 0.75, y));
    } else if (mode == 2) {
        baseCol = mix(vec3(0.045, 0.047, 0.052), vec3(0.09, 0.095, 0.105), smoothstep(-0.2, 0.7, y));
    } else if (mode == 3) {
        baseCol = mix(vec3(0.06, 0.065, 0.075), vec3(0.14, 0.15, 0.17), smoothstep(-0.2, 0.7, y));
    }

    // Vertical cylindrical strip softboxes for crisp borosilicate reflections
    float az = atan(rd.z, rd.x);

    // Left key strip softbox
    float keyStrip = smoothstep(0.32, 0.06, abs(az - 2.25)) * smoothstep(-0.15, 0.12, y) * smoothstep(0.88, 0.55, y);
    // Right cool rim strip softbox
    float rimStrip = smoothstep(0.26, 0.05, abs(az + 0.65)) * smoothstep(-0.10, 0.18, y) * smoothstep(0.86, 0.50, y);
    // Overhead softbox
    float topBox = smoothstep(0.62, 0.88, y);
    // Backlight panel (mode 3)
    float backPanel = smoothstep(0.42, 0.08, abs(mod(az + PI + PI, TAU) - PI - (-1.57))) * smoothstep(-0.1, 0.2, y) * smoothstep(0.85, 0.45, y);

    // Negative-fill flags flanking the front edges for crisp glass edge contrast
    float negFlagL = smoothstep(0.22, 0.04, abs(az - 1.15)) * smoothstep(-0.2, 0.1, y) * smoothstep(0.75, 0.45, y);
    float negFlagR = smoothstep(0.22, 0.04, abs(az - 2.95)) * smoothstep(-0.2, 0.1, y) * smoothstep(0.75, 0.45, y);
    baseCol *= (1.0 - 0.62 * max(negFlagL, negFlagR));

    vec3 keyCol = (mode == 1) ? vec3(1.15) : vec3(1.15, 1.08, 0.98);
    vec3 rimCol = (mode == 1) ? vec3(0.95) : vec3(0.78, 0.88, 1.05);
    vec3 topCol = (mode == 1) ? vec3(0.80) : vec3(0.72, 0.76, 0.84);

    if (mode == 0) {
        baseCol += keyStrip * keyCol * 1.35 + rimStrip * rimCol * 1.10 + topBox * topCol * 0.65;
    } else if (mode == 1) {
        baseCol += keyStrip * keyCol * 1.45 + rimStrip * rimCol * 1.15 + topBox * topCol * 0.85;
    } else if (mode == 2) {
        // Grazing raking softbox
        float grazeStrip = smoothstep(0.24, 0.04, abs(az - 0.08)) * smoothstep(-0.08, 0.12, y) * smoothstep(0.55, 0.25, y);
        baseCol += grazeStrip * vec3(1.45, 1.32, 1.18) + rimStrip * rimCol * 0.45 + topBox * topCol * 0.25;
    } else {
        // Backlit mode
        baseCol += backPanel * vec3(1.55, 1.62, 1.75) + keyStrip * keyCol * 0.45 + rimStrip * rimCol * 1.35 + topBox * topCol * 0.55;
    }
    return baseCol;
}

void getLights(int mode, out vec3 l1Dir, out vec3 l1Col, out vec3 l2Dir, out vec3 l2Col) {
    if (mode == 0) {
        l1Dir = normalize(vec3(-0.72, 0.78, 0.58));
        l1Col = vec3(1.45, 1.38, 1.28);
        l2Dir = normalize(vec3(0.82, 0.45, -0.55));
        l2Col = vec3(0.70, 0.82, 1.02);
    } else if (mode == 1) {
        // Pure neutral grayscale studio rig
        l1Dir = normalize(vec3(-0.68, 0.82, 0.62));
        l1Col = vec3(1.65);
        l2Dir = normalize(vec3(0.78, 0.52, -0.45));
        l2Col = vec3(0.95);
    } else if (mode == 2) {
        // Grazing raking key
        l1Dir = normalize(vec3(0.95, 0.22, 0.20));
        l1Col = vec3(1.85, 1.68, 1.48);
        l2Dir = normalize(vec3(-0.75, 0.35, -0.55));
        l2Col = vec3(0.45, 0.52, 0.65);
    } else {
        // Backlit silhouette + rim
        l1Dir = normalize(vec3(0.18, 0.42, -0.92));
        l1Col = vec3(1.95, 2.02, 2.15);
        l2Dir = normalize(vec3(-0.78, 0.58, 0.35));
        l2Col = vec3(0.65, 0.70, 0.78);
    }
}

// -----------------------------------------------------------------------------
// PBR Shading + Neon Cathode Area Illumination
// -----------------------------------------------------------------------------

vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

float distGGX(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NdotH * NdotH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float geomSmith(float NdotV, float NdotL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float g1 = NdotV / (NdotV * (1.0 - k) + k);
    float g2 = NdotL / (NdotL * (1.0 - k) + k);
    return g1 * g2;
}

vec3 pbrLight(vec3 N, vec3 V, vec3 L, vec3 lCol, vec3 albedo, float rough, float metal) {
    float NdotL = max(dot(N, L), 0.0);
    if (NdotL <= 0.0) return vec3(0.0);
    float NdotV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NdotH = max(dot(N, H), 0.0);
    float VdotH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 F = fresnelSchlick(VdotH, F0);
    float D = distGGX(NdotH, rough);
    float G = geomSmith(NdotV, NdotL, rough);

    vec3 spec = (D * G * F) / (4.0 * NdotV * NdotL + 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metal);
    return (kD * albedo / PI + spec) * lCol * NdotL;
}

// Neon orange illumination cast from the active numeral onto surrounding parts & bench
vec3 evalNeonIllumination(vec3 p, vec3 N, vec3 V, vec3 albedo, float rough, float metal, float neonGain) {
    if (neonGain <= 0.001) return vec3(0.0);

    float m = getActiveMix();
    float w7 = 1.0 - m;
    float w3 = m;

    // Representative glowing cathode center(s)
    vec3 c7 = vec3(0.0, 1.04, 0.105);
    vec3 c3 = vec3(0.0, 1.04, 0.000);
    vec3 neonCenter = mix(c7, c3, m);

    // Distance to actual active numeral SDF for tight local interior bounce
    vec2 q = p.xy - vec2(0.0, 1.04);
    float d7 = sdCathodeWire(sdDigit7_2D(q), p.z - 0.105, 0.0175);
    float d3 = sdCathodeWire(sdDigit3_2D(q), p.z - 0.0,   0.0175);
    float dAct = mix(d7, d3, m);

    // Direction toward the active numeral
    vec3 toCenter = neonCenter - p;
    float distC = length(toCenter);
    vec3 L = toCenter / max(distC, 0.001);

    // Tight local glow falloff for interior cathodes & anode cage + wider spill for bench
    float attenLocal = 1.0 / (1.0 + 18.0 * max(dAct, 0.0) * max(dAct, 0.0) + 4.5 * max(dAct, 0.0));
    float attenWide  = 1.0 / (1.0 + 1.45 * distC * distC);

    // Subtle neon discharge pulse
    float pulse = 0.97 + 0.03 * sin(uTime * 11.0 + p.y * 4.0);
    vec3 neonCol = vec3(1.0, 0.30, 0.035) * neonGain * pulse;

    // Wrap diffuse so close volumetric plasma softly wraps around adjacent metallic wires
    float wrapDiff = clamp((dot(N, L) + 0.45) / 1.45, 0.0, 1.0);
    vec3 specContrib = pbrLight(N, V, L, neonCol * (1.8 * attenLocal + 0.85 * attenWide), albedo, max(rough, 0.18), metal);
    vec3 diffContrib = (albedo * (1.0 - metal * 0.55) / PI) * neonCol * wrapDiff * (1.35 * attenLocal + 0.65 * attenWide);

    return diffContrib + specContrib;
}

vec3 shadeSolid(vec3 p, vec3 N, vec3 V, float matID, bool isBench, int mode, float neonGain) {
    vec3 albedo = vec3(0.2);
    float rough = 0.4;
    float metal = 0.0;
    vec3 emissive = vec3(0.0);

    float mOpen = getActiveMix();
    float w7 = 1.0 - mOpen;
    float w3 = mOpen;

    if (isBench) {
        // Dark anodized/slate studio bench with subtle micro-grain
        float g1 = noise2D(p.xz * 18.0);
        float g2 = noise2D(p.xz * 75.0);
        float grain = 0.88 + 0.12 * (0.65 * g1 + 0.35 * g2);
        albedo = ((mode == 1) ? vec3(0.14) : vec3(0.085, 0.090, 0.100)) * grain;
        rough = mix(0.32, 0.44, g1);
        metal = 0.08;
    } else if (matID < 2.5) {
        // Glossy-satin molded black bakelite socket
        float micro = noise2D(p.xz * 40.0 + p.y * 25.0);
        albedo = (mode == 1) ? vec3(0.14 + 0.02 * micro) : vec3(0.055, 0.050, 0.048) * (0.9 + 0.2 * micro);
        rough = mix(0.20, 0.28, micro);
        metal = 0.02;
    } else if (matID < 3.5) {
        // Brass / nickel socket pins
        albedo = (mode == 1) ? vec3(0.68) : vec3(0.76, 0.64, 0.42);
        rough = 0.22;
        metal = 0.92;
    } else if (matID < 4.5) {
        // Matte white alumina ceramic insulator wafer & spacer beads
        albedo = (mode == 1) ? vec3(0.74) : vec3(0.78, 0.75, 0.70);
        rough = 0.62;
        metal = 0.0;
    } else if (matID < 5.5) {
        // Fine stainless-steel hexagonal anode wire cage
        albedo = (mode == 1) ? vec3(0.64) : vec3(0.56, 0.58, 0.62);
        rough = 0.26;
        metal = 0.88;
    } else if (matID < 8.5) {
        // Stacked thin metallic numeral cathodes ("7", "3", "8")
        // Dark gunmetal / nickel-iron stamped cathodes
        albedo = (mode == 1) ? vec3(0.52) : vec3(0.34, 0.35, 0.38);
        rough = 0.28;
        metal = 0.85;

        // Active cathode self-luminous sheath core on metal surface
        float act = 0.0;
        if (abs(matID - MAT_CATH_7) < 0.4) act = w7;
        if (abs(matID - MAT_CATH_3) < 0.4) act = w3;
        if (act > 0.001 && neonGain > 0.001) {
            // Only the numeral body (above the bottom stem) glows brightly
            float bodyMask = smoothstep(0.67, 0.73, p.y);
            float pulse = 0.96 + 0.04 * sin(uTime * 13.0 + p.y * 8.0);
            float rimBoost = 0.75 + 0.45 * (1.0 - max(dot(N, V), 0.0));
            emissive = vec3(1.0, 0.44, 0.09) * (2.6 * act * bodyMask * neonGain * pulse * rimBoost);
        }
    } else {
        // Internal support rods & dark metallic rear shield
        albedo = (mode == 1) ? vec3(0.42) : vec3(0.24, 0.25, 0.28);
        rough = 0.34;
        metal = 0.82;
    }

    vec3 l1Dir, l1Col, l2Dir, l2Col;
    getLights(mode, l1Dir, l1Col, l2Dir, l2Col);

    // Rule 3: Clean hero-only soft shadow with bias p + N * 0.014
    float sh1 = calcSoftShadow(p + N * 0.014, l1Dir, 10.0);
    float sh2 = calcSoftShadow(p + N * 0.014, l2Dir, 8.0);
    float ao  = calcAO(p, N);

    vec3 col = vec3(0.0);
    col += pbrLight(N, V, l1Dir, l1Col, albedo, rough, metal) * sh1;
    col += pbrLight(N, V, l2Dir, l2Col, albedo, rough, metal) * sh2;

    // Studio IBL diffuse + specular reflection
    vec3 R = reflect(-V, N);
    vec3 envSpec = evalStudioEnv(R, mode);
    vec3 envDiff = evalStudioEnv(N, mode);
    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 F  = fresnelSchlick(max(dot(N, V), 0.0), F0);
    float specAtten = mix(1.0, 0.25, rough);
    col += ((1.0 - F) * (1.0 - metal) * albedo * envDiff * 0.55 + F * envSpec * specAtten * 0.75) * ao;

    // Warm neon-orange illumination from active cathode
    vec3 neonLight = evalNeonIllumination(p, N, V, albedo, rough, metal, neonGain);
    if (isBench) {
        // Soft radial orange glow pool cast onto the dark studio bench around the socket
        float rBench = length(p.xz);
        float benchShadow = smoothstep(0.45, 0.78, rBench);
        float benchSpill = exp(-0.85 * rBench * rBench) * (0.35 + 0.65 * benchShadow);
        neonLight *= 0.85;
        neonLight += vec3(1.0, 0.28, 0.03) * (0.28 * neonGain * benchSpill) * (0.4 + 0.6 * albedo * 4.0);
    }
    col += neonLight;
    col += emissive;

    return col;
}

// -----------------------------------------------------------------------------
// Volumetric Townsend-Discharge Neon Plasma Sheath
// -----------------------------------------------------------------------------

vec3 integrateNeonPlasma(vec3 ro, vec3 rd, float tStart, float tEnd, float neonGain) {
    if (neonGain <= 0.001 || tEnd <= tStart) return vec3(0.0);

    float m = getActiveMix();
    float w7 = 1.0 - m;
    float w3 = m;

    const int STEPS = 28;
    float dt = (tEnd - tStart) / float(STEPS);
    vec3 accum = vec3(0.0);

    for (int i = 0; i < STEPS; i++) {
        float t = tStart + (float(i) + 0.5) * dt;
        vec3 p = ro + rd * t;

        // Confine plasma sheath to interior of glass envelope
        if (length(p.xz) > 0.44 || p.y < 0.62 || p.y > 1.48) continue;

        vec2 q = p.xy - vec2(0.0, 1.04);
        float dens = 0.0;

        if (w7 > 0.01) {
            float d7 = sdCathodeWire(sdDigit7_2D(q), p.z - 0.105, 0.0175);
            float core7 = exp(-max(d7, 0.0) * 52.0);
            float halo7 = exp(-max(d7, 0.0) * 14.5);
            dens += w7 * (1.35 * core7 + 0.42 * halo7);
        }
        if (w3 > 0.01) {
            float d3 = sdCathodeWire(sdDigit3_2D(q), p.z - 0.0, 0.0175);
            float core3 = exp(-max(d3, 0.0) * 52.0);
            float halo3 = exp(-max(d3, 0.0) * 14.5);
            dens += w3 * (1.35 * core3 + 0.42 * halo3);
        }

        if (dens > 0.001) {
            // Subtle Townsend negative-glow shimmer
            float shimmer = 0.94 + 0.06 * sin(uTime * 9.5 + p.y * 14.0 + p.x * 9.0);
            // Color shifts from hot golden-orange core to deep neon-orange outer sheath
            vec3 plasmaCol = mix(vec3(0.95, 0.14, 0.01), vec3(1.0, 0.50, 0.11), clamp(dens * 0.65, 0.0, 1.0));
            accum += plasmaCol * (dens * shimmer * dt * 3.1);
        }
    }
    return accum * neonGain;
}

// -----------------------------------------------------------------------------
// Raymarching Helpers
// -----------------------------------------------------------------------------

bool marchGlass(vec3 ro, vec3 rd, float tMax, out float tHit) {
    float t = 0.02;
    for (int i = 0; i < 64; i++) {
        vec3 p = ro + rd * t;
        float d = sdGlassOuter(p);
        if (d < 0.0008) {
            tHit = t;
            return true;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }
    tHit = tMax;
    return false;
}

bool marchSolid(vec3 ro, vec3 rd, float tMin, float tMax, out float tHit, out float matID, out bool isBench) {
    float t = tMin;
    isBench = false;
    matID = 0.0;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        vec2 hm = mapHeroMat(p);
        float dHero = hm.x;
        float d = min(p.y, dHero);
        if (d < 0.0007) {
            tHit = t;
            // Rule 2: Exact bench classification
            isBench = (p.y <= dHero + 0.001);
            matID = isBench ? MAT_BENCH : hm.y;
            return true;
        }
        // Conservative step near thin anode wires inside the tube
        float stepScale = (length(p.xz) < 0.46 && p.y > 0.42 && p.y < 1.65) ? 0.72 : 0.92;
        t += d * stepScale;
        if (t > tMax) break;
    }
    tHit = tMax;
    return false;
}

// Analytical intersection with outer cylinder exit for volumetric plasma end-bound
float estimateGlassExit(vec3 ro, vec3 rd) {
    float t = 0.08;
    for (int i = 0; i < 32; i++) {
        vec3 p = ro + rd * t;
        float d = -sdGlassOuter(p);
        if (d < 0.002) return t;
        t += max(d * 0.9, 0.02);
        if (t > 1.8) break;
    }
    return 1.2;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (calibrated to keep lum cleanly in 10..246)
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
// Main Image
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup: 0 = hero three-quarter view, 1 = ~2.5x macro on stacked cathodes & anode cage
    float sway = sin(uTime * 0.35) * 0.08;
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up highlighting Z-depth of "7", "3", "8" and hex anode cage
        ro = vec3(0.46 + sway * 0.35, 1.08, 1.48);
        ta = vec3(0.0, 1.04, 0.0);
        focal = 2.45;
    } else {
        // Hero view showing full tube from bakelite socket & bench to exhaust pip
        ro = vec3(0.62 + sway, 1.24, 3.15);
        ta = vec3(0.0, 1.02, 0.0);
        focal = 1.65;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    int mode = uLightMode;
    // Mute neon glow completely in mode 1 (pure neutral grayscale studio mode)
    float neonGain = (mode == 1) ? 0.0 : 1.0;

    // Background studio cyclorama
    vec3 col = evalStudioEnv(rd, mode);

    // March both solid scene and borosilicate glass outer shell
    float tGlass;
    bool hitGlass = marchGlass(ro, rd, 12.0, tGlass);

    float tSolid;
    float matID;
    bool isBench;
    bool hitSolid = marchSolid(ro, rd, 0.02, 12.0, tSolid, matID, isBench);

    if (hitGlass && (!hitSolid || tGlass < tSolid)) {
        // Ray hits the clear borosilicate glass front wall first!
        vec3 pG = ro + rd * tGlass;
        vec3 nG = calcGlassNormal(pG);
        vec3 Vg = -rd;
        float NdotV = max(dot(nG, Vg), 0.0);

        // Subtle borosilicate refraction (gentle blend preserves razor-sharp cathode legibility)
        vec3 rdRefr = refract(rd, nG, 1.0 / 1.47);
        vec3 rdIn = normalize(mix(rd, rdRefr, 0.28));
        vec3 pInStart = pG + rdIn * 0.018;

        // March interior opaque geometry along refracted ray
        float tInSolid;
        float inMatID;
        bool inIsBench;
        bool hitIn = marchSolid(pInStart, rdIn, 0.005, 8.0, tInSolid, inMatID, inIsBench);

        float tGlassExit = estimateGlassExit(pInStart, rdIn);
        float tPlasmaEnd = hitIn ? min(tInSolid, tGlassExit) : tGlassExit;

        vec3 interiorCol;
        if (hitIn) {
            vec3 pIn = pInStart + rdIn * tInSolid;
            vec3 nIn = inIsBench ? vec3(0.0, 1.0, 0.0) : calcNormal(pIn);
            interiorCol = shadeSolid(pIn, nIn, -rdIn, inMatID, inIsBench, mode, neonGain);
        } else {
            interiorCol = evalStudioEnv(rdIn, mode);
        }

        // Accumulate true 3D volumetric Townsend-discharge neon plasma sheath inside the tube
        vec3 plasma = integrateNeonPlasma(pInStart, rdIn, 0.01, tPlasmaEnd, neonGain);
        interiorCol += plasma;

        // Subtle back-wall internal reflection & neon rim piping along glass edge thickness
        float edgeRim = pow(1.0 - NdotV, 3.0);
        float pipGlow = smoothstep(1.65, 2.08, pG.y);

        // Borosilicate subtle green-cyan edge tint (neutral in mode 1)
        vec3 glassTint = (mode == 1)
            ? mix(vec3(0.96), vec3(0.76), edgeRim)
            : mix(vec3(0.95, 0.97, 0.96), vec3(0.68, 0.78, 0.76), edgeRim);

        // Fresnel outer reflection of studio softboxes & negative-fill flags
        float F = 0.045 + 0.955 * pow(1.0 - NdotV, 4.6);
        vec3 R = reflect(rd, nG);
        vec3 reflCol = evalStudioEnv(R, mode);

        // Sharp studio key specular ribbon on cylindrical glass wall
        vec3 l1Dir, l1Col, l2Dir, l2Col;
        getLights(mode, l1Dir, l1Col, l2Dir, l2Col);
        vec3 H1 = normalize(Vg + l1Dir);
        vec3 H2 = normalize(Vg + l2Dir);
        float spec1 = pow(max(dot(nG, H1), 0.0), 180.0);
        float spec2 = pow(max(dot(nG, H2), 0.0), 140.0);
        reflCol += l1Col * spec1 * 1.45 + l2Col * spec2 * 1.05;

        // Internal neon-orange total-internal-reflection piping on glass rim & exhaust pip
        float verticalBand = smoothstep(0.32, 0.65, pG.y) * smoothstep(2.14, 1.55, pG.y);
        vec3 neonGlassRim = vec3(1.0, 0.32, 0.04) * neonGain * (0.48 * edgeRim * verticalBand + 0.22 * edgeRim * pipGlow);

        col = interiorCol * glassTint * (1.0 - F * 0.82) + reflCol * F + neonGlassRim;
    } else if (hitSolid) {
        vec3 p = ro + rd * tSolid;
        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        col = shadeSolid(p, N, -rd, matID, isBench, mode, neonGain);

        // Subtle bench distance fade into studio cyclorama
        if (isBench) {
            float fog = 1.0 - exp(-0.022 * tSolid * tSolid);
            vec3 bg = evalStudioEnv(rd, mode);
            col = mix(col, bg, clamp(fog, 0.0, 0.88));
        }
    }

    // Pure neutral grayscale enforcement in uLightMode == 1
    if (mode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Gentle exposure & ACES filmic tone map
    col *= (mode == 1) ? 0.98 : 0.92;
    col = acesToneMap(col);

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // Gamma encode + keep within studio luminance headroom (no crushed 0 black or 255 clip)
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    col = mix(vec3(0.045), vec3(0.955), col);

    fragColor = vec4(col, 1.0);
}
