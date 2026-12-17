#version 300 es
precision highp float;
precision highp int;

out vec4 fragColor;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

// ============================================================================
// Constants & E-Reader Industrial Dimensions
// ============================================================================
const float PI = 3.14159265359;
const float TILT_ANGLE = 0.21;          // Gentle ergonomic studio tilt (~12 deg)
const vec3 BODY_HALF = vec3(0.44, 0.017, 0.57); // Slim 88x114x3.4 scale ratio
const float CORNER_R = 0.042;
const float EDGE_BEVEL = 0.0045;

// Screen active area in local XZ (asymmetric right-hand ergonomic grip bezel)
const vec2 SCR_MIN = vec2(-0.385, -0.505);
const vec2 SCR_MAX = vec2( 0.315,  0.475);

// ============================================================================
// Hash & Procedural Noise Utilities
// ============================================================================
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

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = m * p * 2.03 + vec2(13.7, 9.2);
        a *= 0.5;
    }
    return v;
}

// ============================================================================
// 2D / 3D SDF Primitives
// ============================================================================
mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float sdRoundedBox2D(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}

float sdBox3D(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Transform world point into tilted e-reader local coordinates
vec3 toLocal(vec3 p) {
    float c = cos(TILT_ANGLE);
    float s = sin(TILT_ANGLE);
    // Exact grounding offset so lowest chamfered bottom edge touches y = 0.0
    float yOff = BODY_HALF.y * c + BODY_HALF.z * s + EDGE_BEVEL * 0.85;
    vec3 q = p - vec3(0.0, yOff, 0.0);
    // Rotate local -z upward into +y
    vec2 yz = vec2(q.y * c + q.z * s, -q.y * s + q.z * c);
    return vec3(q.x, yz.x, yz.y);
}

// ============================================================================
// Hero 3D Geometry SDF (E-Reader Chassis + Recessed Screen + Tactile Buttons + Rear Foot)
// ============================================================================
float mapHero(vec3 p) {
    vec3 q = toLocal(p);

    // 1. Main slim unibody chassis (rounded rectangle in XZ, chamfered in Y)
    float dPlan = sdRoundedBox2D(q.xz, BODY_HALF.xz - EDGE_BEVEL, CORNER_R);
    vec2 w = vec2(dPlan, abs(q.y) - (BODY_HALF.y - EDGE_BEVEL));
    float dBody = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - EDGE_BEVEL;

    // Subtle micro-step recess for the flush-bonded anti-glare display window
    vec2 scrCenter = 0.5 * (SCR_MIN + SCR_MAX);
    vec2 scrHalf = 0.5 * (SCR_MAX - SCR_MIN);
    float dScrPlan = sdRoundedBox2D(q.xz - scrCenter, scrHalf, 0.008);
    // Very shallow 0.4mm optical glass step at top face
    float scrRecess = smoothstep(0.004, -0.004, dScrPlan) * smoothstep(0.004, 0.014, q.y);
    dBody += 0.00055 * scrRecess;

    // Subtle perimeter seam groove between magnesium mid-frame and matte front bezel
    float bezelSeam = exp(-abs(dPlan + 0.006) * 260.0) * smoothstep(0.008, 0.015, q.y);
    dBody += 0.0004 * bezelSeam;

    // 2. Two machined tactile page-turn buttons on the ergonomic right grip bezel
    vec2 btn1Pos = vec2(0.378, -0.095);
    vec2 btn2Pos = vec2(0.378,  0.055);
    float dBtn1XZ = sdRoundedBox2D(q.xz - btn1Pos, vec2(0.014, 0.058), 0.012);
    float dBtn2XZ = sdRoundedBox2D(q.xz - btn2Pos, vec2(0.014, 0.058), 0.012);
    float dBtnXZ = min(dBtn1XZ, dBtn2XZ);
    vec2 wBtn = vec2(dBtnXZ, abs(q.y - (BODY_HALF.y + 0.0012)) - 0.0022);
    float dButtons = min(max(wBtn.x, wBtn.y), 0.0) + length(max(wBtn, 0.0)) - 0.0014;

    // 3. Minimalist anodized aluminum rear easel foot grounding the tilted back to y = 0
    // Positioned cleanly under the upper-middle back of the tablet
    float backYAtZ = BODY_HALF.y * cos(TILT_ANGLE) + BODY_HALF.z * sin(TILT_ANGLE)
                   - (-0.28) * sin(TILT_ANGLE) - BODY_HALF.y * cos(TILT_ANGLE);
    float footH = max(backYAtZ * 0.5, 0.02);
    vec3 pFoot = p - vec3(0.0, footH, -0.27);
    float dFoot = sdBox3D(pFoot, vec3(0.28, footH - 0.004, 0.045)) - 0.004;
    // Clip foot cleanly against the bottom plane of the tablet so it never pokes through
    dFoot = max(dFoot, q.y + BODY_HALF.y * 0.5);

    // 4. Tiny power button on top-right aluminum edge
    vec3 pPwr = q - vec3(0.31, 0.0, -BODY_HALF.z - 0.001);
    float dPwr = sdBox3D(pPwr, vec3(0.028, 0.0032, 0.0025)) - 0.0015;

    float d = min(dBody, dButtons);
    d = min(d, dFoot);
    d = min(d, dPwr);
    return d;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// ============================================================================
// Normals, Soft Shadow & Ambient Occlusion (Zero-Bug QA Contract)
// ============================================================================
vec3 calcNormalHero(vec3 p) {
    const float h = 0.0011;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// Hero-only soft shadow: clean res = min(res, k*h/t), no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015)
float calcSoftShadow(vec3 p, vec3 N, vec3 rd, float tMax, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.002 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.014 + 0.042 * float(i);
        float d = mapScene(p + h * N);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.2 * occ, 0.15, 1.0);
}

// ============================================================================
// Vector Editorial Typography & Bauhaus Geometric Page Artwork
// Returns ink density in [0..1] (0 = paper white, 1 = carbon black ink)
// ============================================================================
float sdLetterE(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.32, -0.45), vec2(-0.32, 0.45));
    d = min(d, sdSegment2D(p, vec2(-0.32,  0.45), vec2( 0.30, 0.45)));
    d = min(d, sdSegment2D(p, vec2(-0.32,  0.02), vec2( 0.20, 0.02)));
    d = min(d, sdSegment2D(p, vec2(-0.32, -0.45), vec2( 0.32,-0.45)));
    return d - 0.095;
}

float sdLetterI(vec2 p) {
    float d = sdSegment2D(p, vec2(0.0, -0.45), vec2(0.0, 0.45));
    d = min(d, sdSegment2D(p, vec2(-0.20,  0.45), vec2(0.20,  0.45)));
    d = min(d, sdSegment2D(p, vec2(-0.20, -0.45), vec2(0.20, -0.45)));
    return d - 0.090;
}

float sdLetterN(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.32, -0.45), vec2(-0.32, 0.45));
    d = min(d, sdSegment2D(p, vec2(-0.32,  0.45), vec2( 0.32,-0.45)));
    d = min(d, sdSegment2D(p, vec2( 0.32, -0.45), vec2( 0.32, 0.45)));
    return d - 0.090;
}

float sdLetterK(vec2 p) {
    float d = sdSegment2D(p, vec2(-0.32, -0.45), vec2(-0.32, 0.45));
    d = min(d, sdSegment2D(p, vec2(-0.30, -0.02), vec2( 0.30, 0.45)));
    d = min(d, sdSegment2D(p, vec2(-0.10,  0.14), vec2( 0.32,-0.45)));
    return d - 0.090;
}

float sdDigit0(vec2 p) {
    vec2 q = vec2(p.x * 1.25, p.y);
    return abs(sdRoundedBox2D(q, vec2(0.34, 0.45), 0.24)) - 0.085;
}

float sdDigit5(vec2 p) {
    float d = sdSegment2D(p, vec2(0.28, 0.45), vec2(-0.26, 0.45));
    d = min(d, sdSegment2D(p, vec2(-0.26, 0.45), vec2(-0.26, 0.04)));
    d = min(d, sdSegment2D(p, vec2(-0.26, 0.04), vec2(0.14, 0.04)));
    float arc = abs(length(p - vec2(0.06, -0.20)) - 0.24);
    if (p.x < 0.06 && p.y > -0.18) arc = 1.0;
    d = min(d, arc);
    d = min(d, sdSegment2D(p, vec2(-0.26, -0.44), vec2(0.08, -0.44)));
    return d - 0.085;
}

// Clean editorial page ink coverage [0..1], with aaWidth for crisp rendering
float sampleEditorialPage(vec2 uv, float aa) {
    // uv: x in [0,1] left->right, y in [0,1] bottom->top
    float ink = 0.0;

    // 1. Margin border & fine Swiss header/footer rules
    float topRule = abs(uv.y - 0.905) - 0.0022;
    float midRule = abs(uv.y - 0.430) - 0.0018;
    float botRule = abs(uv.y - 0.085) - 0.0018;
    float inMargins = step(0.08, uv.x) * step(uv.x, 0.92);
    ink = max(ink, inMargins * smoothstep(aa, -aa, min(topRule, min(midRule, botRule))));

    // Header folio "05" on right
    vec2 pFolio = (uv - vec2(0.84, 0.935)) * vec2(1.0, 1.40) / 0.036;
    float dF0 = sdDigit0(pFolio + vec2(0.55, 0.0));
    float dF5 = sdDigit5(pFolio - vec2(0.55, 0.0));
    ink = max(ink, smoothstep(aa * 28.0, -aa * 28.0, min(dF0, dF5)));

    // Header small title bar lines on left
    if (uv.y > 0.922 && uv.y < 0.948 && uv.x > 0.08 && uv.x < 0.46) {
        float wIdx = floor(uv.x * 24.0);
        float wHash = hash12(vec2(wIdx, 7.0));
        if (wHash > 0.25) {
            float bar = abs(uv.y - 0.935) - 0.0045;
            ink = max(ink, smoothstep(aa, -aa, bar) * 0.88);
        }
    }

    // 2. Hero Geometric / Bauhaus Optical Diagram (upper-left to center)
    vec2 aspect = vec2(1.0, 1.40);
    vec2 cDia = vec2(0.36, 0.67);
    vec2 pDia = (uv - cDia) * aspect;
    float rDia = length(pDia);

    // Outer precision ring + inner bold solid disk + nested hairline rings
    float ring1 = abs(rDia - 0.245) - 0.0055;
    float ring2 = abs(rDia - 0.195) - 0.0022;
    float ring3 = abs(rDia - 0.145) - 0.0022;
    float dRings = min(ring1, min(ring2, ring3));
    ink = max(ink, smoothstep(aa * 1.4, -aa * 1.4, dRings));

    // Half-moon crescent & geometric intersection (high-contrast macro hero subject)
    float solidCircle = length(pDia - vec2(-0.045, 0.035)) - 0.115;
    float cutCircle   = length(pDia - vec2( 0.025, 0.065)) - 0.095;
    float crescent    = max(solidCircle, -cutCircle);
    ink = max(ink, smoothstep(aa * 1.4, -aa * 1.4, crescent));

    // Mid-tone 50% gray circle overlapping (showcases half-black/half-white microcapsules!)
    float grayDisk = length(pDia - vec2(0.085, -0.055)) - 0.105;
    float grayMask = smoothstep(aa * 1.4, -aa * 1.4, grayDisk);
    ink = mix(ink, max(ink, 0.48), grayMask);

    // Precision crosshairs & diagonal tangent line
    float crossH = max(abs(pDia.y) - 0.0016, abs(pDia.x) - 0.28);
    float crossV = max(abs(pDia.x) - 0.0016, abs(pDia.y) - 0.28);
    float diagL  = sdSegment2D(pDia, vec2(-0.22, -0.20), vec2(0.24, 0.22)) - 0.0018;
    ink = max(ink, smoothstep(aa * 1.4, -aa * 1.4, min(diagL, min(crossH, crossV))) * 0.85);

    // 3. Bold Display Typography "INK" on right-middle (prime macro target!)
    vec2 pWord = (uv - vec2(0.755, 0.72)) * aspect / 0.095;
    float dI = sdLetterI(pWord - vec2(-0.92, 0.0));
    float dN = sdLetterN(pWord - vec2(-0.14, 0.0));
    float dK = sdLetterK(pWord - vec2( 0.72, 0.0));
    float dWord = min(dI, min(dN, dK));
    ink = max(ink, smoothstep(aa * 12.0, -aa * 12.0, dWord));

    // Subtitle bold "E·05" underneath
    vec2 pSub = (uv - vec2(0.755, 0.575)) * aspect / 0.062;
    float dE  = sdLetterE(pSub - vec2(-0.95, 0.0));
    float dDot = length(pSub - vec2(-0.34, 0.0)) - 0.11;
    float d0  = sdDigit0(pSub - vec2( 0.24, 0.0));
    float d5  = sdDigit5(pSub - vec2( 0.98, 0.0));
    float dSub = min(min(dE, dDot), min(d0, d5));
    ink = max(ink, smoothstep(aa * 18.0, -aa * 18.0, dSub));

    // 4. 5-Step Electrophoretic Grayscale Calibration Strip (uv.y in [0.455, 0.495])
    // Directly showcases 0%, 25%, 50%, 75%, 100% microcapsule pigment ratios!
    if (uv.x > 0.56 && uv.x < 0.92 && uv.y > 0.455 && uv.y < 0.498) {
        float tStep = (uv.x - 0.56) / 0.36;
        float stepIdx = floor(tStep * 5.0);
        float tone = stepIdx / 4.0;
        vec2 cellUV = vec2(fract(tStep * 5.0), (uv.y - 0.455) / 0.043);
        float border = max(abs(cellUV.x - 0.5) - 0.45, abs(cellUV.y - 0.5) - 0.44);
        float boxFill = smoothstep(0.02, -0.02, border);
        float outline = smoothstep(0.03, 0.0, abs(border) - 0.015);
        ink = max(ink, mix(0.0, tone, boxFill));
        ink = max(ink, outline * 0.75);
    }

    // 5. Two-column Editorial Body Typography (uv.y in [0.11, 0.405])
    if (uv.x > 0.08 && uv.x < 0.92 && uv.y > 0.115 && uv.y < 0.402) {
        float colGap = abs(uv.x - 0.50);
        if (colGap > 0.028) {
            float colId = uv.x > 0.50 ? 1.0 : 0.0;
            float rowF = (0.402 - uv.y) / 0.024;
            float rowIdx = floor(rowF);
            float rowLocal = fract(rowF);
            // Paragraph break at row 5
            if (abs(rowIdx - 5.0) > 0.1) {
                float colX = colId > 0.5 ? (uv.x - 0.528) / 0.392 : (uv.x - 0.08) / 0.392;
                float lineLen = (rowIdx == 4.0 || rowIdx == 11.0) ? 0.62 : 0.98;
                if (colX > 0.0 && colX < lineLen) {
                    // Word cadence + simulated glyph strokes
                    float wordCoord = colX * 8.5 + hash12(vec2(rowIdx, colId * 17.0)) * 3.0;
                    float wordCell = fract(wordCoord);
                    float wordId = floor(wordCoord);
                    float isSpace = step(0.84, wordCell);
                    if (isSpace < 0.5) {
                        float charCoord = colX * 48.0;
                        float charId = floor(charCoord);
                        float charF = fract(charCoord);
                        float hGlyph = hash12(vec2(charId + rowIdx * 31.0, colId * 11.0 + wordId));
                        float yTop = 0.28 - 0.14 * step(0.75, hGlyph);
                        float yBot = 0.74 + 0.12 * step(0.85, fract(hGlyph * 7.3));
                        float inGlyphY = smoothstep(yTop - 0.08, yTop + 0.04, rowLocal)
                                       * smoothstep(yBot + 0.08, yBot - 0.04, rowLocal);
                        float strokeX = smoothstep(0.10, 0.25, charF) * smoothstep(0.92, 0.76, charF);
                        // Internal counter cutout for realistic serif/sans texture
                        float counter = 1.0 - 0.45 * smoothstep(0.32, 0.45, charF)
                                            * smoothstep(0.68, 0.55, charF)
                                            * smoothstep(0.42, 0.50, rowLocal)
                                            * smoothstep(0.64, 0.56, rowLocal)
                                            * step(0.35, hGlyph);
                        ink = max(ink, inGlyphY * strokeX * counter * 0.94);
                    }
                }
            }
        }
    }

    // Footer caption micro-line
    if (uv.y > 0.046 && uv.y < 0.062 && uv.x > 0.08 && uv.x < 0.42) {
        float bar = abs(uv.y - 0.054) - 0.0028;
        float gap = step(0.18, fract(uv.x * 16.0));
        ink = max(ink, smoothstep(aa, -aa, bar) * gap * 0.65);
    }

    return clamp(ink, 0.0, 1.0);
}

// Previous-page faint ghosting pattern (shifted editorial grid + large chapter numeral)
float sampleGhostPage(vec2 uv) {
    float g = 0.0;
    vec2 p = (uv - vec2(0.44, 0.62)) * vec2(1.0, 1.40);
    float ring = abs(length(p) - 0.29) - 0.014;
    g = max(g, smoothstep(0.008, -0.008, ring));
    float rule = abs(uv.y - 0.52) - 0.005;
    g = max(g, smoothstep(0.005, -0.005, rule) * step(0.12, uv.x) * step(uv.x, 0.88));
    // Faint ghosted horizontal text bands
    if (uv.x > 0.14 && uv.x < 0.84 && uv.y > 0.20 && uv.y < 0.46) {
        float band = smoothstep(0.35, 0.55, sin(uv.y * 190.0));
        g = max(g, band * 0.6);
    }
    return g;
}

// ============================================================================
// Electrophoretic E-Ink Microcapsule Stipple Evaluator (Voronoi + fwidth AA)
// ============================================================================
struct EInkSample {
    vec3 albedo;
    float microBump;    // Subtle spherical microcapsule top relief
    float wallMask;     // Interstitial binder between capsules
    float refreshGlow;  // Subtle optical scatter at active refresh front
};

EInkSample evalEInkSurface(vec2 uv, float openVal, float lightModeF) {
    EInkSample outS;

    // Physical capsule density (~155 capsules across screen width)
    // Hero view: ~2.4px per capsule (fwidth smoothly blends to crisp paper stipple)
    // 2.5x Macro: ~8-9px per capsule (individual Voronoi circular capsules & half-black/half-white pigments!)
    vec2 capScale = vec2(155.0, 155.0 * 1.40);
    vec2 pCap = uv * capScale;

    // Screen-space derivative for alias-free fwidth mip-blending
    float fwCap = max(length(fwidth(pCap)), 0.001);
    float fwUV  = max(length(fwidth(uv)), 0.0004);
    // macroVis = 1.0 when capsules are resolved (>~3px wide), fades smoothly toward 0 at distance
    float macroVis = 1.0 - smoothstep(0.32, 1.35, fwCap);

    // 1. Voronoi nearest circular microcapsule search (3x3 neighborhood)
    vec2 iCell = floor(pCap);
    vec2 fCell = fract(pCap);

    float minDist = 8.0;
    float secondDist = 8.0;
    vec2 bestOffset = vec2(0.0);
    vec2 bestCellId = vec2(0.0);

    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 nb = vec2(float(x), float(y));
            vec2 id = iCell + nb;
            vec2 rnd = hash22(id);
            // Tightly packed hexagonal-like jittered centers
            vec2 center = nb + 0.18 + 0.64 * rnd;
            vec2 diff = center - fCell;
            float d = length(diff);
            if (d < minDist) {
                secondDist = minDist;
                minDist = d;
                bestOffset = diff;
                bestCellId = id;
            } else if (d < secondDist) {
                secondDist = d;
            }
        }
    }

    vec2 capCenterUV = (iCell + fCell + bestOffset) / capScale;
    float capRand = hash12(bestCellId + vec2(41.3, 19.7));
    float capRand2 = hash12(bestCellId * 1.7 + vec2(7.1, 83.2));

    // Circular microcapsule geometry inside Voronoi cell
    float capRadius = 0.43 + 0.045 * capRand;
    float edgeDist = secondDist - minDist; // Voronoi wall distance
    float wallAA = max(fwCap * 0.85, 0.02);
    float insideCircle = smoothstep(capRadius + wallAA, capRadius - wallAA, minDist);
    float insideCell   = smoothstep(0.0, wallAA * 1.5, edgeDist - 0.055);
    float capsuleMask  = insideCircle * insideCell;

    // 2. Electrophoretic Partial Refresh Sweep driven by uOpen (0..1)
    // Sweeps cleanly from top-left to bottom-right with a realistic waveform flash band
    float sweepCoord = (1.0 - uv.y) * 0.82 + uv.x * 0.18;
    float sweepFront = mix(-0.18, 1.18, clamp(openVal, 0.0, 1.0));
    float distToFront = sweepCoord - sweepFront;

    // Polarity: 0 = daylight (black ink on white paper), 1 = dark mode (white ink on black paper)
    float flippedMask = smoothstep(0.015, -0.015, distToFront);
    // Active electrophoretic switching wave right at the refresh front
    float frontBand = exp(-pow(distToFront / 0.042, 2.0)) * smoothstep(0.0, 0.04, openVal) * smoothstep(1.0, 0.96, openVal);
    float flashPulse = sin(distToFront * 95.0) * frontBand;

    // 3. Sample target editorial graphic at pixel UV (for hero crispness) & capsule center + gradient (for macro)
    float pageAA = max(fwUV * 0.75, 0.00055);
    float inkPixel  = sampleEditorialPage(uv, pageAA);
    float inkCenter = sampleEditorialPage(capCenterUV, 0.0012);

    // Local spatial gradient across the microcapsule for authentic half-black / half-white boundary capsules!
    vec2 gradStep = vec2(1.0) / capScale;
    float gx = sampleEditorialPage(capCenterUV + vec2(gradStep.x * 0.6, 0.0), 0.0012)
             - sampleEditorialPage(capCenterUV - vec2(gradStep.x * 0.6, 0.0), 0.0012);
    float gy = sampleEditorialPage(capCenterUV + vec2(0.0, gradStep.y * 0.6), 0.0012)
             - sampleEditorialPage(capCenterUV - vec2(0.0, gradStep.y * 0.6), 0.0012);
    vec2 inkGrad = vec2(gx, gy);

    // Subtle electrophoretic ghosting from previous page state (~3.8% residual)
    float ghost = sampleGhostPage(capCenterUV) * (0.032 + 0.025 * flippedMask);

    // Apply polarity flip & active refresh wave
    float inkPolPixel  = mix(inkPixel,  1.0 - inkPixel,  flippedMask);
    float inkPolCenter = mix(inkCenter, 1.0 - inkCenter, flippedMask);
    inkPolCenter = clamp(inkPolCenter + ghost * (1.0 - 2.0 * inkPolCenter) + flashPulse * 0.55, 0.0, 1.0);
    inkPolPixel  = clamp(inkPolPixel  + ghost * (1.0 - 2.0 * inkPolPixel)  + flashPulse * 0.55, 0.0, 1.0);

    // 4. Inside-capsule migrating black carbon & white titania pigment particles
    // Local coordinates inside the capsule [-1..1]
    vec2 localCap = -bestOffset / max(capRadius, 0.01);
    // Align internal pigment split with the edge gradient when near a letter edge,
    // or a random organic Brownian domain orientation in uniform mid-gray patches!
    float gradLen = length(inkGrad);
    vec2 splitDir = gradLen > 0.04
        ? normalize(inkGrad) * (flippedMask > 0.5 ? -1.0 : 1.0)
        : vec2(cos(capRand * 6.2831), sin(capRand * 6.2831));

    // Organic clumped pigment domain boundary inside the capsule
    float domainNoise = (vnoise(localCap * 3.8 + bestCellId * 2.3) - 0.5) * 0.62
                      + (vnoise(localCap * 9.5 + bestCellId * 5.7) - 0.5) * 0.28;
    float signedCoord = dot(localCap, splitDir) * 0.52 + domainNoise;
    // Map ink density [0..1] to pigment fill threshold inside the circular capsule
    float thresh = (inkPolCenter - 0.5) * 1.45;
    float pigmentAA = max(fwCap * 0.9, 0.06);
    float blackPigment = smoothstep(signedCoord - pigmentAA, signedCoord + pigmentAA, thresh);

    // Subtle Brownian sub-capsule carbon/titania micro-granules (visible at 2.5x macro)
    float granules = (vnoise(pCap * 4.5 + vec2(3.1, 7.4)) - 0.5) * 0.14;
    // Active refresh wave stirs particles into chaotic stipple
    blackPigment = mix(blackPigment, fract(capRand2 + granules * 4.0 + openVal * 5.0), frontBand * 0.65);

    // Blend macro resolved microcapsule pigment vs hero crisp anti-aliased paper stipple
    float heroStipple = clamp(inkPolPixel + (capRand - 0.5) * 0.035 + granules * 0.25, 0.0, 1.0);
    float finalBlack  = mix(heroStipple, clamp(blackPigment + granules * 0.5, 0.0, 1.0), macroVis);

    // 5. Realistic Reflective E-Ink Pigment Colors (Linear Space)
    // Pure neutral grayscale if uLightMode == 1, else authentic warm-ivory TiO2 paper + charcoal carbon black
    vec3 whiteTiO2   = mix(vec3(0.755, 0.742, 0.706), vec3(0.740, 0.740, 0.740), lightModeF);
    vec3 blackCarbon = mix(vec3(0.048, 0.050, 0.055), vec3(0.050, 0.050, 0.050), lightModeF);
    vec3 binderTint  = mix(vec3(0.460, 0.454, 0.436), vec3(0.455, 0.455, 0.455), lightModeF);

    // Subtle per-capsule reflectance variance & dome shading
    float capVar = 1.0 + (capRand - 0.5) * 0.06 * macroVis;
    float domeShade = 1.0 - 0.11 * smoothstep(0.18, 0.46, minDist) * macroVis;

    vec3 capColor = mix(whiteTiO2, blackCarbon, finalBlack) * capVar * domeShade;

    // Interstitial binder wall between circular microcapsules (subtle dark-gray optical gap in macro)
    float wallBlend = mix(1.0, capsuleMask, macroVis * 0.82);
    vec3 surfaceCol = mix(binderTint * mix(0.92, 0.42, inkPolCenter), capColor, wallBlend);

    // Subtle paper-tooth macro variation across the whole sheet
    float sheetGrain = (fbm2(uv * 28.0) - 0.5) * 0.018;
    surfaceCol *= (1.0 + sheetGrain);

    outS.albedo = max(surfaceCol, vec3(0.025));
    outS.microBump = (1.0 - smoothstep(0.0, capRadius, minDist)) * macroVis * 0.35;
    outS.wallMask = 1.0 - wallBlend;
    outS.refreshGlow = frontBand;
    return outS;
}

// ============================================================================
// Studio Environment Sky (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    bool isNeutral = (lightMode == 1);
    float up = clamp(rd.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 floorCol = isNeutral ? vec3(0.16) : vec3(0.15, 0.155, 0.165);
    vec3 ceilCol  = isNeutral ? vec3(0.30) : vec3(0.28, 0.295, 0.32);
    vec3 env = mix(floorCol, ceilCol, smoothstep(-0.25, 0.65, up));

    // Overhead main diffused softbox
    vec3 keyBoxDir = normalize(vec3(0.32, 0.85, 0.42));
    float keyBox = smoothstep(0.76, 0.94, dot(rd, keyBoxDir));
    vec3 keyCol = isNeutral ? vec3(1.85) : vec3(1.92, 1.86, 1.76);

    // Secondary cool fill softbox (left-front)
    vec3 fillBoxDir = normalize(vec3(-0.75, 0.52, 0.40));
    float fillBox = smoothstep(0.72, 0.92, dot(rd, fillBoxDir));
    vec3 fillCol = isNeutral ? vec3(0.85) : vec3(0.76, 0.84, 0.96);

    // Crisp rim strip light (rear-top)
    vec3 rimBoxDir = normalize(vec3(-0.20, 0.48, -0.85));
    float rimBox = smoothstep(0.84, 0.97, dot(rd, rimBoxDir));
    vec3 rimCol = isNeutral ? vec3(1.30) : vec3(1.22, 1.28, 1.38);

    // Negative-fill black studio flags on far left & right for sculptural bezel contrast
    float negFlagL = smoothstep(0.68, 0.90, dot(rd, normalize(vec3(-0.96, 0.12, -0.22))));
    float negFlagR = smoothstep(0.72, 0.92, dot(rd, normalize(vec3( 0.96, 0.10, -0.18))));
    env *= (1.0 - 0.58 * negFlagL) * (1.0 - 0.52 * negFlagR);

    if (lightMode == 2) {
        // Grazing mode: dim overhead, strong raking side strip softbox
        env *= 0.55;
        vec3 grazeDir = normalize(vec3(0.92, 0.24, 0.30));
        float grazeBox = smoothstep(0.82, 0.97, dot(rd, grazeDir));
        env += grazeBox * vec3(2.35, 2.24, 2.08);
        env += fillBox * fillCol * 0.35;
    } else if (lightMode == 3) {
        // Backlit mode: moody front, intense rear rim softbox
        env *= 0.48;
        env += rimBox * vec3(2.80, 2.86, 2.95);
        env += keyBox * keyCol * 0.25;
    } else {
        // Hero & Neutral modes
        env += keyBox * keyCol + fillBox * fillCol + rimBox * rimCol * 0.55;
    }

    return env;
}

// ============================================================================
// Cook-Torrance GGX Microfacet Shading Helper
// ============================================================================
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float a) {
    float k = (a + 1.0) * (a + 1.0) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 shadePBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, float metallic) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * lightCol * NoL;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Main Raymarching & Material Shading
// ============================================================================
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup: uCamMode 0 = Hero, 1 = ~2.5x Macro on typography + microcapsules + bezel
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // 2.5x Macro: framed on bold "INK" / "E·05", grayscale wedge, geometric ring & right matte bezel
        ro = vec3(0.24, 0.64, 0.54);
        ta = vec3(0.11, 0.185, -0.02);
        fl = 2.50;
    } else {
        // Hero: full grounded 3D e-reader tablet on studio bench
        ro = vec3(0.36, 1.54, 1.48);
        ta = vec3(0.0, 0.14, 0.02);
        fl = 2.18;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);

    // Raymarch scene (bench y=0 + hero e-reader)
    float t = 0.0;
    bool hit = false;
    for (int i = 0; i < 112; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00045) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > 16.0) break;
    }

    bool isNeutral = (uLightMode == 1);
    float lightModeF = isNeutral ? 1.0 : 0.0;

    // Background studio sweep
    vec3 col = evalStudioEnv(rd, uLightMode) * 0.72;

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormalHero(p);
        vec3 V = -rd;

        // Lighting rig per uLightMode
        vec3 L1, L1Col, L2, L2Col;
        float shadowSoft = 14.0;
        if (uLightMode == 1) {
            // Pure neutral grayscale
            L1 = normalize(vec3(0.45, 0.82, 0.36));
            L1Col = vec3(2.45);
            L2 = normalize(vec3(-0.72, 0.54, 0.44));
            L2Col = vec3(0.75);
        } else if (uLightMode == 2) {
            // Grazing raking light
            L1 = normalize(vec3(0.92, 0.24, 0.30));
            L1Col = vec3(2.95, 2.82, 2.64);
            L2 = normalize(vec3(-0.65, 0.55, 0.52));
            L2Col = vec3(0.42, 0.47, 0.56);
            shadowSoft = 18.0;
        } else if (uLightMode == 3) {
            // Backlit dramatic rim + subtle warm e-reader front-light
            L1 = normalize(vec3(-0.28, 0.44, -0.85));
            L1Col = vec3(3.15, 3.22, 3.35);
            L2 = normalize(vec3(0.48, 0.72, 0.50));
            L2Col = vec3(0.68, 0.70, 0.74);
            shadowSoft = 16.0;
        } else {
            // Hero museum studio lighting
            L1 = normalize(vec3(0.46, 0.82, 0.35));
            L1Col = vec3(2.55, 2.48, 2.36);
            L2 = normalize(vec3(-0.72, 0.52, 0.46));
            L2Col = vec3(0.68, 0.76, 0.88);
        }

        float sh1 = calcSoftShadow(p, N, L1, 5.0, shadowSoft);
        float sh2 = calcSoftShadow(p, N, L2, 5.0, 8.0);
        float ao  = calcAO(p, N);

        vec3 albedo = vec3(0.30);
        float rough = 0.55;
        float metallic = 0.0;
        vec3 emissive = vec3(0.0);

        if (isBench) {
            // Matte archival studio bench with subtle fine stone/laminate grain & vignette
            float grain = (fbm2(p.xz * 7.5) - 0.5) * 0.025 + (vnoise(p.xz * 65.0) - 0.5) * 0.012;
            vec3 benchBase = isNeutral ? vec3(0.28) : vec3(0.275, 0.278, 0.286);
            float distFade = exp(-dot(p.xz, p.xz) * 0.065);
            albedo = clamp(benchBase * (0.76 + 0.24 * distFade) + grain, 0.08, 0.45);
            rough = 0.68 + 0.06 * vnoise(p.xz * 18.0);
            metallic = 0.0;
        } else {
            // Hero E-Reader Material Classification in local coordinates
            vec3 q = toLocal(p);
            vec2 scrUV = (q.xz - SCR_MIN) / (SCR_MAX - SCR_MIN);
            // Flip V so uv.y = 1 at top (-z), 0 at bottom (+z)
            vec2 pageUV = vec2(scrUV.x, 1.0 - scrUV.y);

            vec2 scrCenter = 0.5 * (SCR_MIN + SCR_MAX);
            vec2 scrHalf = 0.5 * (SCR_MAX - SCR_MIN);
            float dScr = sdRoundedBox2D(q.xz - scrCenter, scrHalf, 0.008);
            bool isTopFace = (q.y > BODY_HALF.y - 0.0045);

            // Tactile page-turn buttons on right grip bezel
            float dBtn1 = sdRoundedBox2D(q.xz - vec2(0.378, -0.095), vec2(0.015, 0.059), 0.012);
            float dBtn2 = sdRoundedBox2D(q.xz - vec2(0.378,  0.055), vec2(0.015, 0.059), 0.012);
            bool isButton = (min(dBtn1, dBtn2) < 0.002 && q.y > BODY_HALF.y - 0.001);

            // Rear easel foot
            bool isRearFoot = (q.y < -BODY_HALF.y - 0.002);

            if (isTopFace && dScr < -0.001) {
                // === E-INK MICROCAPSULE DISPLAY + ULTRA-MATTE ANTI-GLARE TOP FILM ===
                EInkSample eink = evalEInkSurface(pageUV, uOpen, lightModeF);
                albedo = eink.albedo;

                // Ultra-matte chemically etched anti-glare diffused top film
                // Subtle micro-etched glass normal perturbation (visible especially in grazing & macro)
                vec2 etchP = q.xz * 320.0;
                float etchX = vnoise(etchP + vec2(0.5, 0.0)) - vnoise(etchP - vec2(0.5, 0.0));
                float etchZ = vnoise(etchP + vec2(0.0, 0.5)) - vnoise(etchP - vec2(0.0, 0.5));
                float fwEtch = length(fwidth(etchP));
                float etchFade = 1.0 - smoothstep(0.6, 2.2, fwEtch);
                vec3 microN = normalize(vec3(etchX * 0.075 * etchFade, 1.0, etchZ * 0.075 * etchFade));

                // Rotate local normal perturbation into world space
                float cT = cos(TILT_ANGLE), sT = sin(TILT_ANGLE);
                vec3 worldMicroN = vec3(microN.x, microN.y * cT - microN.z * sT, microN.y * sT + microN.z * cT);
                N = normalize(mix(N, worldMicroN, 0.42 + eink.microBump * 0.25));

                // Broad silky anti-glare roughness (no harsh mirror glare!)
                rough = 0.44 + 0.08 * eink.wallMask;
                metallic = 0.0;

                // Subtle edge-lit warm front-light diffuser glow in Backlit mode (uLightMode == 3)
                if (uLightMode == 3) {
                    float edgeProx = smoothstep(0.45, 0.0, min(min(pageUV.x, 1.0 - pageUV.x), min(pageUV.y, 1.0 - pageUV.y)));
                    vec3 frontLight = vec3(0.18, 0.165, 0.14) * (0.72 + 0.38 * edgeProx);
                    emissive += albedo * frontLight;
                }
                // Subtle optical scatter highlight right along the moving electrophoretic refresh wave
                emissive += vec3(0.035) * eink.refreshGlow;

            } else if (isButton) {
                // Machined bead-blasted dark-graphite tactile page-turn buttons
                albedo = isNeutral ? vec3(0.13) : vec3(0.125, 0.128, 0.134);
                rough = 0.34;
                metallic = 0.35;
            } else if (isTopFace) {
                // Ultra-matte dark-slate front bezel surrounding the display
                float bezelGrain = (vnoise(q.xz * 260.0) - 0.5) * 0.008;
                albedo = (isNeutral ? vec3(0.078) : vec3(0.075, 0.078, 0.084)) + bezelGrain;
                rough = 0.48;
                metallic = 0.04;

                // Subtle silk-screened minimalist geometric dot mark on bottom chin
                float dMark = length(q.xz - vec2(-0.035, 0.522)) - 0.0065;
                float markMask = smoothstep(0.0012, -0.0012, abs(dMark) - 0.0012);
                albedo = mix(albedo, vec3(0.24), markMask * 0.55);

                // Recessed inner bevel shadow darkening right around display edge
                float recessAO = smoothstep(0.0, 0.006, abs(dScr));
                albedo *= (0.72 + 0.28 * recessAO);
            } else if (isRearFoot) {
                // Dark anodized rear easel spine
                albedo = isNeutral ? vec3(0.11) : vec3(0.105, 0.108, 0.115);
                rough = 0.42;
                metallic = 0.65;
            } else {
                // Bead-blasted anodized magnesium / aluminum unibody side chamfer
                float brush = (vnoise(vec2(q.x * 90.0 + q.z * 90.0, q.y * 420.0)) - 0.5) * 0.025;
                albedo = (isNeutral ? vec3(0.56) : vec3(0.57, 0.575, 0.585)) + brush;
                rough = 0.30;
                metallic = 0.84;
            }
        }

        // Direct studio lights
        vec3 direct = shadePBR(N, V, L1, L1Col, albedo, rough, metallic) * sh1
                    + shadePBR(N, V, L2, L2Col, albedo, rough, metallic) * sh2;

        // Ambient IBL from studio softboxes + negative-fill flags
        vec3 R = reflect(-V, N);
        vec3 envDiff = evalStudioEnv(N, uLightMode);
        vec3 envSpec = evalStudioEnv(mix(R, N, rough * rough * 0.72), uLightMode);

        vec3 F0 = mix(vec3(0.04), albedo, metallic);
        vec3 Fenv = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - max(dot(N, V), 0.0), 0.0, 1.0), 5.0);
        vec3 kD = (1.0 - Fenv) * (1.0 - metallic);

        // Energy-conserving soft studio ambient
        vec3 ambient = (kD * albedo * envDiff * 0.58 + Fenv * envSpec * (0.48 - 0.24 * rough)) * ao;

        col = direct + ambient + emissive;

        // Gentle studio distance horizon blend on the bench so edges fade cleanly
        if (isBench) {
            float fog = 1.0 - exp(-t * t * 0.012);
            vec3 bgCol = evalStudioEnv(rd, uLightMode) * 0.72;
            col = mix(col, bgCol, clamp(fog, 0.0, 0.85));
        }
    }

    // Subtle exposure balance + ACES filmic tone mapping (safe 10..246 luminance range)
    col *= 1.05;
    col = acesToneMap(col);

    // sRGB gamma encoding
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    // Gentle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    fragColor = vec4(col, 1.0);
}
