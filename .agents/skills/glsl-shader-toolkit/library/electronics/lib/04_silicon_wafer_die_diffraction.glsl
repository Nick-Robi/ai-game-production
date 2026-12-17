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

// 300mm wafer dimensions (1 unit = 100mm -> radius 1.50 = 300mm diameter)
const float WAFER_R = 1.50;
const float WAFER_H = 0.044;
const float WAFER_BEVEL = 0.011;
const float EDGE_EXCL_R = 1.415;

// ---------- Math & Hashing ----------
mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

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

float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// Smooth boolean ops
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// Wafer azimuth rotation driven by uOpen (0..1)
float getWaferAngle() {
    return 0.24 + uOpen * PI;
}

// ---------- Hero SDF: 300mm Silicon Wafer with Orientation Notch & Beveled Rim ----------
float mapHero(vec3 p) {
    // Rotate into wafer local coordinates
    vec2 q = rot2(-getWaferAngle()) * p.xz;

    // Main circular wafer disc with beveled rim
    float r = length(q);
    float dRad = r - (WAFER_R - WAFER_BEVEL);
    float dY = abs(p.y - WAFER_H * 0.5) - (WAFER_H * 0.5 - WAFER_BEVEL);
    vec2 d2 = vec2(dRad, dY);
    float dDisc = length(max(d2, 0.0)) + min(max(d2.x, d2.y), 0.0) - WAFER_BEVEL;

    // SEMI M1 orientation notch at +Z perimeter (front-facing at hero angle)
    // Rounded V-notch cut into the wafer edge
    vec2 nq = q - vec2(0.0, WAFER_R + 0.014);
    // V-shape opening outward (+Z) with rounded root
    float vLeft = dot(nq, normalize(vec2(0.86, 0.51)));
    float vRight = dot(nq, normalize(vec2(-0.86, 0.51)));
    float dNotch2D = max(max(vLeft, vRight), -nq.y - 0.068) - 0.012;
    // Smooth subtraction of the notch so its walls inherit a subtle micro-bevel
    float dWafer = smax(dDisc, -dNotch2D, 0.008);

    // Subtle wafer-chuck support pad tucked slightly underneath (invisible from above, keeps edge shadow crisp)
    return dWafer;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normal (Rule 1)
vec3 calcHeroNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Hero-only soft shadow (Rule 3: clean k*h/t, no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float softShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0004) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 6.5) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Fast local ambient occlusion against wafer + bench
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.012 + 0.032 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.15, 1.0);
}

// ---------- Spectral Color & Diffraction Physics ----------
// Smooth physically-inspired CIE spectral locus RGB for wavelength in nm [380..700]
vec3 spectralRGB(float nm) {
    // Crisp, vivid multi-lobe approximation of CIE color matching functions
    float r = exp(-0.5 * pow((nm - 606.0) / 42.0, 2.0)) * 1.16
            + exp(-0.5 * pow((nm - 434.0) / 22.0, 2.0)) * 0.30;
    float g = exp(-0.5 * pow((nm - 536.0) / 38.0, 2.0)) * 1.08;
    float b = exp(-0.5 * pow((nm - 452.0) / 30.0, 2.0)) * 1.18;
    // Taper at UV and IR edges
    float edge = smoothstep(375.0, 410.0, nm) * (1.0 - smoothstep(658.0, 705.0, nm));
    return max(vec3(r, g, b) * edge, 0.0);
}

// Evaluate 1D reflection diffraction grating contribution for a given light & view
// pitchNm: effective grating pitch in nanometers
// sinTerm: dot(L + V, gratingAxis)
// bw: spectral bandwidth (wider for slightly less coherent logic blocks)
vec3 evalGrating1D(float sinTerm, float pitchNm, float bw, float fwScale) {
    float u = abs(sinTerm);
    if (u < 0.02) return vec3(0.0);

    // Band-limit high orders if filter width is large to prevent shimmer/aliasing
    float aaAtten = 1.0 / (1.0 + fwScale * 0.45);
    vec3 col = vec3(0.0);

    // Sum diffraction orders m = 1, 2, 3, 4
    for (int m = 1; m <= 4; m++) {
        float fm = float(m);
        float lambda = (pitchNm * u) / fm;
        if (lambda > 350.0 && lambda < 740.0) {
            // Order efficiency envelope (1st & 2nd strongest, higher orders softer)
            float orderWeight = 1.0 / pow(fm, 0.85);
            // Smooth spectral integration over finite light angular width (3-tap Gaussian)
            float dLam = bw * (1.0 + fwScale * 0.35);
            vec3 c0 = spectralRGB(lambda);
            vec3 c1 = spectralRGB(lambda - dLam);
            vec3 c2 = spectralRGB(lambda + dLam);
            vec3 spec = 0.52 * c0 + 0.24 * (c1 + c2);
            col += spec * orderWeight;
        }
    }
    return col * aaAtten;
}

// ---------- Analytic Box-Filtered Stripe & Grid Helpers (fwidth-antialiased) ----------
float filteredStripe(float x, float duty, float fw) {
    // Analytic box filter of periodic pulse train with period 1 and width `duty`
    float w = max(fw, 0.0005);
    float x0 = x - 0.5 * w;
    float x1 = x + 0.5 * w;
    // Integral of pulse [0, duty]
    float i0 = floor(x0) * duty + min(fract(x0), duty);
    float i1 = floor(x1) * duty + min(fract(x1), duty);
    return clamp((i1 - i0) / w, 0.0, 1.0);
}

// ---------- IC Die Micro-Architecture Layout ----------
struct DieSample {
    float activeMask;     // 1 inside wafer active area, 0 in bare edge exclusion ring
    float dieMask;        // 1 inside IC die body, 0 in scribe street
    float padMask;        // 1 on micro-bond pads
    float memMask;        // 1 in dense SRAM/memory bank arrays
    float logicMask;      // 1 in logic / compute sub-blocks
    float fiducialMask;   // 1 on scribe-street alignment marks / test keys
    float height;         // micro-relief height for bump normal
    vec2 pitchNm;         // crossed grating pitches (X, Y) in nm
    vec2 gratingGain;     // diffraction efficiency along (X, Y)
    float thinFilmPhase;  // oxide/nitride thin-film thickness variation
    float lineTex;        // fine visible lithography micro-lines (antialiased)
    float fwDie;          // filter width in die-UV space
};

DieSample evalWaferDie(vec2 q, vec2 dqdx, vec2 dqdy) {
    DieSample ds;
    ds.activeMask = 0.0;
    ds.dieMask = 0.0;
    ds.padMask = 0.0;
    ds.memMask = 0.0;
    ds.logicMask = 0.0;
    ds.fiducialMask = 0.0;
    ds.height = 0.0;
    ds.pitchNm = vec2(1400.0);
    ds.gratingGain = vec2(0.0);
    ds.thinFilmPhase = 0.0;
    ds.lineTex = 0.0;
    ds.fwDie = 0.0;

    float r = length(q);
    float fwR = max(length(dqdx), length(dqdy));

    // Edge exclusion circular boundary (crisp ~8.5mm bare silicon rim)
    float inActive = 1.0 - smoothstep(EDGE_EXCL_R - fwR * 1.2, EDGE_EXCL_R + fwR * 1.2, r);
    ds.activeMask = inActive;
    if (inActive <= 0.001) return ds;

    // Rectangular IC die grid (approx 24mm x 18mm reticles -> 0.24 x 0.18 units)
    vec2 dieSize = vec2(0.24, 0.18);
    vec2 g = q / dieSize + vec2(0.5, 0.5);
    vec2 dieID = floor(g);
    vec2 uv = fract(g); // 0..1 within die cell

    vec2 fwUV = abs(dqdx / dieSize) + abs(dqdy / dieSize);
    float fw = max(fwUV.x, fwUV.y);
    ds.fwDie = fw;

    // Scribe streets along borders of each die cell
    float streetW = 0.042;
    vec2 dEdge = min(uv, 1.0 - uv);
    float inDieX = smoothstep(streetW - fwUV.x * 1.1, streetW + fwUV.x * 1.1, dEdge.x);
    float inDieY = smoothstep(streetW - fwUV.y * 1.1, streetW + fwUV.y * 1.1, dEdge.y);
    float inDie = inDieX * inDieY;
    ds.dieMask = inDie;

    // Scribe street metallic test keys & alignment fiducials
    float streetZone = 1.0 - inDie;
    float keyX = filteredStripe(uv.x * 14.0, 0.28, fwUV.x * 14.0);
    float keyY = filteredStripe(uv.y * 10.0, 0.28, fwUV.y * 10.0);
    float centerStreetX = 1.0 - smoothstep(0.008, 0.016 + fwUV.x, abs(dEdge.x - streetW * 0.5));
    float centerStreetY = 1.0 - smoothstep(0.008, 0.016 + fwUV.y, abs(dEdge.y - streetW * 0.5));
    ds.fiducialMask = streetZone * clamp(centerStreetX * keyY + centerStreetY * keyX, 0.0, 1.0);

    // Normalized interior coordinates inside the die [0..1]
    vec2 iuv = clamp((uv - streetW) / (1.0 - 2.0 * streetW), 0.0, 1.0);
    vec2 fwI = fwUV / (1.0 - 2.0 * streetW);

    // Perimeter micro-bond pads (ring around the edge of each die)
    float padBand = 0.055;
    vec2 pDist = min(iuv, 1.0 - iuv);
    float inPadRing = inDie * (1.0 - smoothstep(padBand - fwI.x, padBand + fwI.x, min(pDist.x, pDist.y)));
    float padInset = smoothstep(0.010, 0.018 + fw, min(pDist.x, pDist.y));
    float padsH = filteredStripe(iuv.x * 22.0, 0.52, fwI.x * 22.0) * (1.0 - smoothstep(padBand - fwI.y, padBand + fwI.y, pDist.y));
    float padsV = filteredStripe(iuv.y * 16.0, 0.52, fwI.y * 16.0) * (1.0 - smoothstep(padBand - fwI.x, padBand + fwI.x, pDist.x));
    float cornerCut = step(0.045, max(pDist.x, pDist.y));
    ds.padMask = inDie * inPadRing * padInset * cornerCut * clamp(padsH + padsV, 0.0, 1.0);

    // Core interior of the die (inside the I/O bond-pad ring)
    float coreMargin = 0.072;
    float inCore = inDie
        * smoothstep(coreMargin - fwI.x, coreMargin + fwI.x, pDist.x)
        * smoothstep(coreMargin - fwI.y, coreMargin + fwI.y, pDist.y);

    vec2 cuv = clamp((iuv - coreMargin) / (1.0 - 2.0 * coreMargin), 0.0, 1.0);
    vec2 fwC = fwI / (1.0 - 2.0 * coreMargin);

    // Partition core into realistic IC floorplan:
    // Left half + upper-right quadrant: dense SRAM / L2/L3 memory banks (4x4 sub-arrays)
    // Lower-right & center-right: logic / ALU / cache control blocks
    float splitX = smoothstep(0.54 - fwC.x, 0.54 + fwC.x, cuv.x);
    float splitY = smoothstep(0.46 - fwC.y, 0.46 + fwC.y, cuv.y);

    // Memory bank regions: left half (cuv.x < 0.54) and upper-right (cuv.x > 0.54 && cuv.y > 0.46)
    float isMemRegion = clamp((1.0 - splitX) + splitX * splitY, 0.0, 1.0);
    float isLogicRegion = 1.0 - isMemRegion;

    // Internal power/bus channels separating memory banks & logic blocks
    vec2 memGrid = cuv * vec2(4.0, 4.0);
    vec2 memFrac = fract(memGrid);
    vec2 memEdge = min(memFrac, 1.0 - memFrac);
    float memSubBank = smoothstep(0.045 - fwC.x * 4.0, 0.045 + fwC.x * 4.0, memEdge.x)
                     * smoothstep(0.055 - fwC.y * 4.0, 0.055 + fwC.y * 4.0, memEdge.y);

    vec2 logGrid = cuv * vec2(6.0, 5.0);
    vec2 logFrac = fract(logGrid);
    vec2 logEdge = min(logFrac, 1.0 - logFrac);
    float logSubBlock = smoothstep(0.06 - fwC.x * 6.0, 0.06 + fwC.x * 6.0, logEdge.x)
                      * smoothstep(0.06 - fwC.y * 5.0, 0.06 + fwC.y * 5.0, logEdge.y);

    ds.memMask = inCore * isMemRegion * memSubBank;
    ds.logicMask = inCore * isLogicRegion * logSubBlock;

    // Fine nanometer-inspired visible lithography tracks (antialiased)
    float memLinesX = filteredStripe(cuv.x * 96.0, 0.48, fwC.x * 96.0);
    float memLinesY = filteredStripe(cuv.y * 72.0, 0.45, fwC.y * 72.0);
    float logLinesX = filteredStripe(cuv.x * 64.0, 0.50, fwC.x * 64.0);
    float logLinesY = filteredStripe(cuv.y * 52.0, 0.50, fwC.y * 52.0);
    ds.lineTex = ds.memMask * (0.65 * memLinesX + 0.35 * memLinesY)
               + ds.logicMask * (0.50 * logLinesX + 0.50 * logLinesY);

    // Slight per-sub-block hash for subtle optical pitch & thin-film variation
    vec2 subID = floor(cuv * vec2(4.0, 4.0));
    float hSub = hash21(subID + vec2(3.7, 9.1));
    float hDie = hash21(dieID * 0.13 + vec2(1.9, 4.3));

    // Crossed diffraction grating pitches (nm) & efficiencies per functional block
    // Memory banks: high-coherence periodic wordline/bitline grating -> intense rainbow fans
    // Logic blocks: slightly coarser/shifted pitch -> complementary secondary rainbow hues
    // Power buses & scribe streets: low diffraction
    vec2 memPitch = vec2(1280.0 + 140.0 * hSub, 1520.0 - 110.0 * hSub);
    vec2 logPitch = vec2(1640.0 + 180.0 * hSub, 1180.0 + 130.0 * hSub);
    vec2 ioPitch  = vec2(1950.0, 1950.0);

    float busMask = inCore * (1.0 - max(ds.memMask, ds.logicMask));
    ds.pitchNm = mix(ioPitch, memPitch, ds.memMask);
    ds.pitchNm = mix(ds.pitchNm, logPitch, ds.logicMask);
    // Subtle die-to-die process variation (<1.5%)
    ds.pitchNm *= (0.992 + 0.016 * hDie);

    ds.gratingGain = ds.memMask * vec2(1.18, 0.88)
                   + ds.logicMask * vec2(0.84, 0.96)
                   + busMask * vec2(0.32, 0.32)
                   + ds.fiducialMask * vec2(0.28, 0.28);

    // Thin-film SiO2/SiN passivation optical phase
    ds.thinFilmPhase = 0.45 * ds.memMask + 0.82 * ds.logicMask + 0.22 * busMask + 0.12 * hSub;

    // Micro-relief height profile (for subtle crisp bump normals)
    ds.height = 0.0
        + inDie * 0.38
        + ds.memMask * (0.28 + 0.10 * memLinesX)
        + ds.logicMask * (0.22 + 0.10 * (logLinesX * 0.5 + logLinesY * 0.5))
        + ds.padMask * 0.55
        + ds.fiducialMask * 0.22;

    return ds;
}

// ---------- Studio Cleanroom Environment (Softboxes + Negative-Fill Flags) ----------
vec3 sampleStudioSky(vec3 rd, bool neutralMode) {
    float y = clamp(rd.y, -1.0, 1.0);
    // Dark cleanroom studio enclosure base
    vec3 baseCool = vec3(0.032, 0.038, 0.050);
    vec3 baseTop  = vec3(0.072, 0.082, 0.102);
    vec3 baseBot  = vec3(0.016, 0.019, 0.024);
    vec3 env = mix(baseBot, mix(baseCool, baseTop, smoothstep(0.0, 0.85, y)), smoothstep(-0.25, 0.08, y));

    // Overhead main strip softbox (creates crisp specular reflection band across mirror silicon)
    vec3 sb1Dir = normalize(vec3(0.42, 0.80, 0.43));
    vec3 sb1T = normalize(cross(vec3(0.0, 0.0, 1.0), sb1Dir));
    vec3 sb1B = cross(sb1Dir, sb1T);
    float d1 = dot(rd, sb1Dir);
    if (d1 > 0.0) {
        vec2 uv1 = vec2(dot(rd, sb1T), dot(rd, sb1B)) / max(d1, 0.15);
        float box1 = smoothstep(0.50, 0.36, abs(uv1.x)) * smoothstep(0.20, 0.11, abs(uv1.y));
        vec3 col1 = neutralMode ? vec3(1.0) : vec3(1.03, 1.00, 0.97);
        env += col1 * box1 * 1.48;
    }

    // Secondary cool fill softbox (slimmed & dialed back to avoid broad glare on left wafer half)
    vec3 sb2Dir = normalize(vec3(-0.72, 0.56, -0.40));
    vec3 sb2T = normalize(cross(vec3(0.0, 1.0, 0.0), sb2Dir));
    vec3 sb2B = cross(sb2Dir, sb2T);
    float d2 = dot(rd, sb2Dir);
    if (d2 > 0.0) {
        vec2 uv2 = vec2(dot(rd, sb2T), dot(rd, sb2B)) / max(d2, 0.15);
        float box2 = smoothstep(0.36, 0.22, abs(uv2.x)) * smoothstep(0.16, 0.08, abs(uv2.y));
        vec3 col2 = neutralMode ? vec3(1.0) : vec3(0.86, 0.94, 1.08);
        env += col2 * box2 * 0.58;
    }

    // Back-rim accent strip softbox (catches wafer beveled rim & notch)
    vec3 sb3Dir = normalize(vec3(-0.10, 0.36, -0.92));
    vec3 sb3T = normalize(cross(vec3(0.0, 1.0, 0.0), sb3Dir));
    vec3 sb3B = cross(sb3Dir, sb3T);
    float d3 = dot(rd, sb3Dir);
    if (d3 > 0.0) {
        vec2 uv3 = vec2(dot(rd, sb3T), dot(rd, sb3B)) / max(d3, 0.15);
        float box3 = smoothstep(0.72, 0.54, abs(uv3.x)) * smoothstep(0.12, 0.06, abs(uv3.y));
        vec3 col3 = neutralMode ? vec3(1.0) : vec3(0.95, 0.98, 1.04);
        float rimBoost = (uLightMode == 3) ? 2.10 : 0.88;
        env += col3 * box3 * rimBoost;
    }

    // Negative-fill flags (dark matte studio baffles for crisp metallic contrast)
    vec3 nf1Dir = normalize(vec3(-0.28, 0.82, 0.50));
    float nf1 = smoothstep(0.84, 0.94, dot(rd, nf1Dir));
    vec3 nf2Dir = normalize(vec3(0.76, 0.48, -0.44));
    float nf2 = smoothstep(0.84, 0.94, dot(rd, nf2Dir));
    env *= (1.0 - 0.78 * max(nf1, nf2));

    if (neutralMode) {
        float l = dot(env, vec3(0.2126, 0.7152, 0.0722));
        env = vec3(l);
    }
    return env;
}

// ---------- GGX PBR Specular ----------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectPBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, vec3 F0, float rough, float metallic) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(L + V);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.002);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * lightCol * NoL;
}

// ---------- ACES Filmic Tone Mapping ----------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ---------- Main Render ----------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4 view, 1 = ~2.5x Macro on die grid & bevel
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro close-up looking across the die grid toward the beveled edge & notch
        ro = vec3(0.72, 0.88, 1.56);
        ta = vec3(0.28, 0.03, 0.58);
        fov = 1.65;
    } else {
        // Hero 3/4 studio angle framing the full 300mm wafer & orientation notch
        ro = vec3(0.38, 2.38, 3.22);
        ta = vec3(0.00, 0.02, 0.05);
        fov = 1.52;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarch scene (bench plane y=0 + hero wafer SDF)
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    bool neutralMode = (uLightMode == 1);

    // Background cleanroom studio backdrop
    vec3 col = sampleStudioSky(rd, neutralMode) * 0.42;

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule 2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        // Configure 3 studio lights based on uLightMode
        vec3 lPos0, lPos1, lPos2;
        vec3 lCol0, lCol1, lCol2;

        if (uLightMode == 2) {
            // Grazing raking light
            lPos0 = vec3(4.2, 0.95, 2.4);
            lCol0 = vec3(2.85, 2.75, 2.62);
            lPos1 = vec3(-3.8, 1.15, -2.0);
            lCol1 = vec3(1.10, 1.20, 1.38);
            lPos2 = vec3(0.2, 2.2, -3.5);
            lCol2 = vec3(0.70, 0.76, 0.85);
        } else if (uLightMode == 3) {
            // Backlit dramatic rim & forward diffraction sweep
            lPos0 = vec3(-0.3, 1.45, -3.6);
            lCol0 = vec3(3.15, 3.10, 3.05);
            lPos1 = vec3(2.8, 2.1, -1.8);
            lCol1 = vec3(1.35, 1.42, 1.55);
            lPos2 = vec3(-2.4, 1.8, 2.2);
            lCol2 = vec3(0.65, 0.72, 0.82);
        } else {
            // Hero (0) and Neutral Grayscale (1) studio lighting
            lPos0 = vec3(2.15, 3.25, 2.35);
            lCol0 = vec3(2.45, 2.38, 2.30);
            lPos1 = vec3(-2.85, 2.55, -1.95);
            lCol1 = vec3(1.25, 1.35, 1.52);
            lPos2 = vec3(-0.45, 1.65, -3.40);
            lCol2 = vec3(1.15, 1.20, 1.28);
        }

        if (neutralMode) {
            lCol0 = vec3(dot(lCol0, vec3(0.2126, 0.7152, 0.0722)));
            lCol1 = vec3(dot(lCol1, vec3(0.2126, 0.7152, 0.0722)));
            lCol2 = vec3(dot(lCol2, vec3(0.2126, 0.7152, 0.0722)));
        }

        vec3 V = -rd;
        vec3 L0 = normalize(lPos0 - p);
        vec3 L1 = normalize(lPos1 - p);
        vec3 L2 = normalize(lPos2 - p);

        if (isBench) {
            // Dark ESD cleanroom bench mat
            vec3 N = vec3(0.0, 1.0, 0.0);
            vec2 bUV = p.xz;
            float fwB = max(length(dFdx(bUV)), length(dFdy(bUV)));

            // Subtle micro-stipple ESD rubber mat texture + faint cleanroom ESD grid lines
            float grain = fbm(bUV * 26.0) * 0.5 + vnoise(bUV * 95.0) * 0.5;
            float gx = filteredStripe(bUV.x * 1.25, 0.014, fwB * 1.25);
            float gz = filteredStripe(bUV.y * 1.25, 0.014, fwB * 1.25);
            float esdGrid = clamp(gx + gz, 0.0, 1.0) * 0.16;

            // Subtle micro-bump on mat
            vec3 nPerturb = vec3(
                vnoise(bUV * 70.0 + vec2(0.1, 0.0)) - vnoise(bUV * 70.0 - vec2(0.1, 0.0)),
                0.0,
                vnoise(bUV * 70.0 + vec2(0.0, 0.1)) - vnoise(bUV * 70.0 - vec2(0.0, 0.1))
            );
            N = normalize(N + nPerturb * 0.04 / (1.0 + fwB * 18.0));

            vec3 benchAlbedo = neutralMode
                ? vec3(0.044) + (grain - 0.5) * 0.010 + esdGrid * 0.018
                : vec3(0.030, 0.036, 0.046) + (grain - 0.5) * 0.009 + esdGrid * vec3(0.016, 0.022, 0.028);
            vec3 benchF0 = vec3(0.032);
            float benchRough = 0.60 + 0.10 * grain;

            float sh0 = softShadow(p + N * 0.014, L0, 10.0);
            float sh1 = softShadow(p + N * 0.014, L1, 8.0);
            float sh2 = softShadow(p + N * 0.014, L2, 8.0);
            float ao = calcAO(p, N);

            vec3 direct = vec3(0.0);
            direct += evalDirectPBR(N, V, L0, lCol0, benchAlbedo, benchF0, benchRough, 0.0) * sh0;
            direct += evalDirectPBR(N, V, L1, lCol1, benchAlbedo, benchF0, benchRough, 0.0) * sh1;
            direct += evalDirectPBR(N, V, L2, lCol2, benchAlbedo, benchF0, benchRough, 0.0) * sh2;

            // Studio ambient + crisp glossy reflection on ESD bench
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioSky(R, neutralMode) * F_Schlick(max(dot(N, V), 0.0), benchF0) * 0.34;
            vec3 envDiff = benchAlbedo * sampleStudioSky(vec3(0.0, 1.0, 0.0), neutralMode) * 0.42;

            // Subtle bounce glow from wafer edge onto bench
            float edgeProx = exp(-max(length(p.xz) - WAFER_R, 0.0) * 5.2);
            vec3 waferBounce = neutralMode ? vec3(0.009) : vec3(0.008, 0.011, 0.016);

            col = direct + (envDiff + envSpec) * ao + waferBounce * edgeProx * ao;

            // Subtle distance vignette on bench so wafer commands the frame
            float distFade = exp(-0.048 * dot(p.xz, p.xz));
            col = mix(sampleStudioSky(rd, neutralMode) * 0.30, col, clamp(distFade * 1.15, 0.14, 1.0));
        } else {
            // ---------- 300mm Monocrystalline Silicon Wafer ----------
            vec3 N = calcHeroNormal(p);
            float topMask = smoothstep(0.82, 0.96, N.y);

            // Transform hit point into wafer local plane + screen-space derivatives for fwidth AA
            float ang = getWaferAngle();
            mat2 invRot = rot2(-ang);
            vec2 q = invRot * p.xz;
            vec2 dqdx = invRot * dFdx(p.xz);
            vec2 dqdy = invRot * dFdy(p.xz);

            DieSample ds = evalWaferDie(q, dqdx, dqdy);

            // Micro-relief bump normal on the top etched surface
            if (topMask > 0.01 && ds.activeMask > 0.01) {
                float eps = max(0.00045, max(length(dqdx), length(dqdy)) * 0.65);
                float hC = ds.height;
                float hX = evalWaferDie(q + vec2(eps, 0.0), dqdx, dqdy).height;
                float hZ = evalWaferDie(q + vec2(0.0, eps), dqdx, dqdy).height;
                vec2 gradLocal = vec2(hX - hC, hZ - hC) / eps;
                // Rotate gradient back to world XZ
                vec2 gradWorld = rot2(ang) * gradLocal;
                float bumpStrength = 0.0042 * topMask * ds.activeMask / (1.0 + ds.fwDie * 3.5);
                N = normalize(N - vec3(gradWorld.x, 0.0, gradWorld.y) * bumpStrength);
            }

            // Base monocrystalline silicon optical properties
            // High Fresnel gunmetal-silver mirror silicon
            vec3 siF0 = neutralMode ? vec3(0.42) : vec3(0.38, 0.41, 0.46);
            vec3 siAlbedo = neutralMode ? vec3(0.24) : vec3(0.16, 0.18, 0.22);
            float rough = 0.055;
            float metallic = 0.86;

            // Modulate material by die architecture on the top face
            if (topMask > 0.01 && ds.activeMask > 0.01) {
                float m = topMask * ds.activeMask;

                // Subtle thin-film passivation tint (SiO2/Si3N4 interference)
                vec3 filmTint = neutralMode
                    ? vec3(1.0)
                    : (0.86 + 0.18 * cos(TAU * (ds.thinFilmPhase + vec3(0.0, 0.33, 0.67))));

                // Scribe streets: slightly brighter etched oxide/metal lanes
                float street = 1.0 - ds.dieMask;
                vec3 dieF0 = siF0 * mix(vec3(1.0), filmTint, 0.35);
                dieF0 = mix(dieF0, neutralMode ? vec3(0.55) : vec3(0.54, 0.56, 0.60), street * 0.45);

                // Memory & logic sub-blocks: slightly deeper gunmetal with lithography contrast
                float lineMod = 0.88 + 0.24 * ds.lineTex;
                dieF0 *= mix(1.0, lineMod, ds.memMask + ds.logicMask);

                // Micro-bond pads: metallic gold-aluminum contact pads
                vec3 padF0 = neutralMode ? vec3(0.76) : vec3(0.88, 0.76, 0.44);
                vec3 padAlb = neutralMode ? vec3(0.58) : vec3(0.76, 0.64, 0.36);

                // Scribe alignment fiducials: bright aluminum
                vec3 fidF0 = neutralMode ? vec3(0.72) : vec3(0.74, 0.77, 0.82);

                vec3 targetF0 = mix(dieF0, fidF0, ds.fiducialMask);
                targetF0 = mix(targetF0, padF0, ds.padMask);

                vec3 targetAlb = siAlbedo * mix(1.0, 0.75 + 0.35 * ds.lineTex, ds.memMask + ds.logicMask);
                targetAlb = mix(targetAlb, padAlb, ds.padMask);

                float targetRough = mix(0.075, 0.165, ds.memMask * 0.85 + ds.logicMask * 0.95);
                targetRough = mix(targetRough, 0.11, ds.padMask);
                targetRough = mix(targetRough, 0.09, street);

                siF0 = mix(siF0, targetF0, m);
                siAlbedo = mix(siAlbedo, targetAlb, m);
                rough = mix(rough, targetRough, m);
            }

            // Beveled rim & orientation notch walls: finely lapped silicon edge
            float edgeMask = 1.0 - topMask;
            rough = mix(rough, 0.125, edgeMask);

            // Shadows & AO (hero-only soft shadow)
            float sh0 = softShadow(p + N * 0.014, L0, 12.0);
            float sh1 = softShadow(p + N * 0.014, L1, 10.0);
            float sh2 = softShadow(p + N * 0.014, L2, 10.0);
            float ao = calcAO(p, N);

            // Direct PBR studio lighting
            vec3 direct = vec3(0.0);
            direct += evalDirectPBR(N, V, L0, lCol0, siAlbedo, siF0, rough, metallic) * sh0;
            direct += evalDirectPBR(N, V, L1, lCol1, siAlbedo, siF0, rough, metallic) * sh1;
            direct += evalDirectPBR(N, V, L2, lCol2, siAlbedo, siF0, rough, metallic) * sh2;

            // Environment reflection (crisp studio softboxes + negative-fill flags)
            // Keep bare silicon rim mirror-bright while dialing back glare over etched dies so diffraction pops
            vec3 R = reflect(-V, N);
            float NoV = max(dot(N, V), 0.001);
            vec3 Fenv = F_Schlick(NoV, siF0);
            vec3 envSharp = sampleStudioSky(R, neutralMode);
            vec3 envSoft  = sampleStudioSky(normalize(mix(R, N, rough * 0.75)), neutralMode);
            float dieEnvAtten = mix(0.86, 0.56, topMask * ds.activeMask * ds.dieMask);
            vec3 envSpec  = mix(envSharp, envSoft, smoothstep(0.05, 0.28, rough)) * Fenv * dieEnvAtten;
            vec3 envDiff  = siAlbedo * (1.0 - metallic) * sampleStudioSky(N, neutralMode) * 0.48;

            // ---------- Crossed Optical Diffraction Grating Spectral Rainbow Fan Sweeps ----------
            vec3 diffSpec = vec3(0.0);
            if (topMask > 0.01 && ds.activeMask > 0.01) {
                // World-space orthogonal grating axes rotating with wafer azimuth uOpen
                vec2 gx2 = rot2(ang) * vec2(1.0, 0.0);
                vec2 gy2 = rot2(ang) * vec2(0.0, 1.0);
                vec3 Gx = vec3(gx2.x, 0.0, gx2.y);
                vec3 Gy = vec3(gy2.x, 0.0, gy2.y);

                // Include finite-distance studio lights so (L + V).G sweeps in curved fans across the 300mm wafer!
                vec3 Ldiff0 = L0;
                vec3 Ldiff1 = L1;
                vec3 Ldiff2 = L2;
                // Broad overhead cleanroom light strip direction for continuous fan coverage
                vec3 Ldiff3 = normalize(vec3(0.35, 2.60, 0.45) - p);

                float fwScale = ds.fwDie * 10.0;
                float bw = mix(15.0, 23.0, ds.logicMask);

                // Light 0 (primary studio key)
                vec3 h0 = Ldiff0 + V;
                vec3 d0 = evalGrating1D(dot(h0, Gx), ds.pitchNm.x, bw, fwScale) * ds.gratingGain.x
                        + evalGrating1D(dot(h0, Gy), ds.pitchNm.y, bw, fwScale) * ds.gratingGain.y;
                diffSpec += d0 * sh0 * 0.76 * max(dot(N, Ldiff0), 0.0);

                // Light 1 (cool fill softbox)
                vec3 h1 = Ldiff1 + V;
                vec3 d1 = evalGrating1D(dot(h1, Gx), ds.pitchNm.x, bw + 5.0, fwScale) * ds.gratingGain.x
                        + evalGrating1D(dot(h1, Gy), ds.pitchNm.y, bw + 5.0, fwScale) * ds.gratingGain.y;
                diffSpec += d1 * sh1 * 0.52 * max(dot(N, Ldiff1), 0.0);

                // Light 2 (back-rim softbox - dramatic in backlit mode)
                vec3 h2 = Ldiff2 + V;
                vec3 d2 = evalGrating1D(dot(h2, Gx), ds.pitchNm.x, bw + 4.0, fwScale) * ds.gratingGain.x
                        + evalGrating1D(dot(h2, Gy), ds.pitchNm.y, bw + 4.0, fwScale) * ds.gratingGain.y;
                float backBoost = (uLightMode == 3) ? 0.94 : 0.42;
                diffSpec += d2 * sh2 * backBoost * max(dot(N, Ldiff2), 0.0);

                // Overhead strip softbox continuous diffraction fan
                vec3 h3 = Ldiff3 + V;
                vec3 d3 = evalGrating1D(dot(h3, Gx), ds.pitchNm.x, bw + 8.0, fwScale) * ds.gratingGain.x
                        + evalGrating1D(dot(h3, Gy), ds.pitchNm.y, bw + 8.0, fwScale) * ds.gratingGain.y;
                diffSpec += d3 * 0.44 * max(dot(N, Ldiff3), 0.0);

                // View-angle Fresnel coupling & top/active mask
                float fresnelBoost = mix(0.75, 1.32, pow(1.0 - NoV, 1.4));
                diffSpec *= topMask * ds.activeMask * fresnelBoost;

                if (neutralMode) {
                    // Pure neutral grayscale in uLightMode == 1 (preserve subtle anisotropic sheen without chroma)
                    float dl = dot(diffSpec, vec3(0.2126, 0.7152, 0.0722));
                    diffSpec = vec3(dl * 0.42);
                }
            }

            col = direct + (envDiff + envSpec) * ao + diffSpec * ao;
        }
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero lum cleanly in 10..246)
    col *= 0.94;
    col = acesToneMap(col);

    // Subtle filmic toe lift (~lum 14 in sRGB) so darkest bench shadows stay crisp and never crush to 0
    col = max(col, vec3(0.0020));
    // Soft highlight headroom (~lum 240 in sRGB) so specular peaks never exceed 246
    col = min(col, vec3(0.875));

    // Final safety guarantee for pure neutral grayscale in uLightMode == 1
    if (neutralMode) {
        float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(l);
    }

    // sRGB gamma encoding
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
