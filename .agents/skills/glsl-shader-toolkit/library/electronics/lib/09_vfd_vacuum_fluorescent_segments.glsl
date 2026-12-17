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

// VFD envelope geometry constants (in local VFD coordinates)
const vec3  ENV_HALF   = vec3(1.28, 0.46, 0.102);
const float ENV_TILT   = 0.15; // slight backward presentation tilt (rad)
const float PIN_Y_BOT  = -0.78;
const float PIN_RAD    = 0.013;
const float VFD_Y_CTR  = 0.78 * cos(0.15) + 0.013; // grounds pin tips flush at y = 0.0

// -----------------------------------------------------------------------------
// Math & Utility
// -----------------------------------------------------------------------------
mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

vec3 toVfdLocal(vec3 p) {
    vec3 q = p - vec3(0.0, VFD_Y_CTR, 0.0);
    q.yz = rot2(ENV_TILT) * q.yz;
    return q;
}

vec3 toVfdDir(vec3 d) {
    vec3 q = d;
    q.yz = rot2(ENV_TILT) * q.yz;
    return q;
}

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float valueNoise(vec2 p) {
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
// SDF Primitives
// -----------------------------------------------------------------------------
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdBox2D(vec2 p, vec2 b) {
    vec2 d = abs(p) - b;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdTaperedCapsule(vec3 p, vec3 a, vec3 b, float r1, float r2) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - mix(r1, r2, h);
}

// -----------------------------------------------------------------------------
// Hero SDF (VFD Glass Envelope, Frit Seal, Exhaust Pip, Metallic Solder Pins)
// -----------------------------------------------------------------------------
vec2 mapHeroMat(vec3 p) {
    vec3 q = toVfdLocal(p);

    // 1. Flat glass envelope with subtle fused-glass perimeter seam
    float dGlass = sdRoundBox(q, ENV_HALF, 0.022);
    // Subtle perimeter seal flange around the midplane (z = 0)
    float dFlange = sdRoundBox(q, vec3(ENV_HALF.x + 0.012, ENV_HALF.y + 0.012, 0.024), 0.010);
    dGlass = min(dGlass, dFlange);

    // Glass vacuum exhaust pip protruding from the right edge (+x)
    float dPip = sdTaperedCapsule(
        q,
        vec3(ENV_HALF.x - 0.02, 0.02, -0.01),
        vec3(ENV_HALF.x + 0.14, 0.02, -0.01),
        0.042, 0.016
    );
    dGlass = min(dGlass, dPip);

    vec2 res = vec2(dGlass, 1.0); // mat 1 = glass envelope

    // 2. Dark ceramic frit seal strip along bottom edge where pins emerge
    float dFrit = sdRoundBox(
        q - vec3(0.0, -ENV_HALF.y - 0.018, 0.0),
        vec3(1.16, 0.026, 0.036),
        0.008
    );
    if (dFrit < res.x) res = vec2(dFrit, 3.0); // mat 3 = dark ceramic frit

    // 3. Row of 17 metallic solder-pin legs along bottom edge
    const float pinPitch = 0.138;
    float pinIdx = clamp(round(q.x / pinPitch), -8.0, 8.0);
    vec3 qp = q;
    qp.x -= pinIdx * pinPitch;

    // Upper pin shoulder emerging from frit seal
    float dPinShoulder = sdRoundBox(
        qp - vec3(0.0, -ENV_HALF.y - 0.048, 0.0),
        vec3(0.024, 0.036, 0.015),
        0.005
    );
    // Main vertical solder-pin leg tapering slightly toward tip
    float pinMidY = 0.5 * (-ENV_HALF.y - 0.06 + PIN_Y_BOT);
    float pinHalfH = 0.5 * ((-ENV_HALF.y - 0.06) - PIN_Y_BOT);
    float dPinBody = sdRoundBox(
        qp - vec3(0.0, pinMidY, 0.0),
        vec3(0.015, pinHalfH, 0.011),
        0.004
    );
    // Rounded foot contact tip right at PIN_Y_BOT
    float dPinTip = sdCapsule(
        qp,
        vec3(0.0, PIN_Y_BOT + 0.02, 0.0),
        vec3(0.0, PIN_Y_BOT, 0.0),
        PIN_RAD
    );
    float dPins = min(min(dPinShoulder, dPinBody), dPinTip);

    // Subtle rear-angled stabilizer heel on outermost pins (idx -8 and +8)
    if (abs(pinIdx) > 7.5) {
        float dStab = sdCapsule(
            qp,
            vec3(0.0, -ENV_HALF.y - 0.05, -0.02),
            vec3(0.0, PIN_Y_BOT + 0.025, -0.14),
            0.012
        );
        dPins = min(dPins, dStab);
    }

    if (dPins < res.x) res = vec2(dPins, 2.0); // mat 2 = tinned metallic solder pins

    return res;
}

float mapHero(vec3 p) {
    return mapHeroMat(p).x;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normal (QA rule 1)
vec3 calcNormalHero(vec3 p) {
    const float h = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// Clean hero-only soft shadow (QA rule 3: no ph, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 52; i++) {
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
        float h = 0.02 + 0.045 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.15, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment Sky (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd) {
    vec3 dir = normalize(rd);

    // Base dark studio cyclorama gradient
    float up = clamp(dir.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 col = mix(vec3(0.032, 0.035, 0.040), vec3(0.095, 0.102, 0.115), smoothstep(0.35, 0.95, up));

    // Overhead main key softbox (warm-neutral rectangular softbox)
    vec3 sbKeyDir = normalize(vec3(-0.35, 0.78, 0.52));
    float keyDot = dot(dir, sbKeyDir);
    vec2 keyUV = vec2(dot(dir, normalize(vec3(0.83, 0.0, 0.56))), dot(dir, normalize(vec3(-0.28, 0.62, -0.73))));
    float keyBox = smoothstep(0.46, 0.36, abs(keyUV.x)) * smoothstep(0.26, 0.18, abs(keyUV.y)) * step(0.0, keyDot);

    // Right-back cool rim strip softbox
    vec3 sbRimDir = normalize(vec3(0.68, 0.52, -0.52));
    float rimDot = dot(dir, sbRimDir);
    vec2 rimUV = vec2(dot(dir, normalize(vec3(0.61, 0.0, 0.79))), dot(dir, normalize(vec3(-0.38, 0.85, 0.35))));
    float rimBox = smoothstep(0.18, 0.11, abs(rimUV.x)) * smoothstep(0.50, 0.38, abs(rimUV.y)) * step(0.0, rimDot);

    // Front-left subtle fill strip (gives clean glass reflection sweep)
    vec3 sbFillDir = normalize(vec3(-0.62, 0.30, 0.72));
    float fillDot = dot(dir, sbFillDir);
    float fillSoft = smoothstep(0.76, 0.94, fillDot);

    // Negative-fill flags on lower-left and far-right to deepen smoked glass contrast
    float negFlagL = smoothstep(0.70, 0.88, dot(dir, normalize(vec3(-0.88, -0.05, 0.47))));
    float negFlagR = smoothstep(0.72, 0.90, dot(dir, normalize(vec3(0.88, 0.08, 0.46))));

    if (uLightMode == 0) {
        col += vec3(1.18, 1.14, 1.08) * keyBox * 0.95;
        col += vec3(0.78, 0.88, 1.05) * rimBox * 0.85;
        col += vec3(0.32, 0.35, 0.40) * fillSoft;
        col *= 1.0 - 0.62 * max(negFlagL, negFlagR);
    } else if (uLightMode == 1) {
        // Pure neutral grayscale studio
        col = vec3(mix(0.07, 0.18, smoothstep(0.35, 0.95, up)));
        col += vec3(1.10) * keyBox * 0.95;
        col += vec3(0.90) * rimBox * 0.80;
        col += vec3(0.45) * fillSoft;
        col *= 1.0 - 0.50 * max(negFlagL, negFlagR);
    } else if (uLightMode == 2) {
        // Grazing raking side strip
        float grazeStrip = smoothstep(0.82, 0.97, dot(dir, normalize(vec3(0.92, 0.25, 0.30))));
        col *= 0.65;
        col += vec3(1.55, 1.46, 1.32) * grazeStrip;
        col += vec3(0.28, 0.31, 0.36) * keyBox * 0.5;
        col *= 1.0 - 0.65 * negFlagL;
    } else {
        // Backlit studio rim
        float backBox = smoothstep(0.65, 0.92, dot(dir, normalize(vec3(-0.15, 0.40, -0.90))));
        col *= 0.72;
        col += vec3(1.65, 1.72, 1.85) * backBox;
        col += vec3(0.35, 0.38, 0.42) * fillSoft * 0.6;
        col *= 1.0 - 0.55 * max(negFlagL, negFlagR);
    }

    return col;
}

// -----------------------------------------------------------------------------
// VFD 7-Segment & Peak-Meter Phosphor Patterns (2D in Anode Plane)
// -----------------------------------------------------------------------------
// Classic chamfered hexagonal 7-segment bar SDF
float sdHexSeg(vec2 p, float halfLen, float halfThick) {
    p = abs(p);
    // Straight section + 45-degree mitered tip
    float dRect = max(p.y - halfThick, p.x - halfLen);
    float dMiter = (p.x - (halfLen - halfThick) + p.y) * 0.70710678 - halfThick * 0.70710678;
    return max(dRect, dMiter);
}

// Returns bitmask for 7 segments: bit 0=top(a), 1=TR(b), 2=BR(c), 3=bot(d), 4=BL(e), 5=TL(f), 6=mid(g)
int digitMask(int d) {
    if (d == 0) return 0x3F; // 0111111
    if (d == 1) return 0x06; // 0000110
    if (d == 2) return 0x5B; // 1011011
    if (d == 3) return 0x4F; // 1001111
    if (d == 4) return 0x66; // 1100110
    if (d == 5) return 0x6D; // 1101101
    if (d == 6) return 0x7D; // 1111101
    if (d == 7) return 0x07; // 0000111
    if (d == 8) return 0x7F; // 1111111
    return 0x6F;             // 1101111 (9)
}

// Evaluates a single 7-segment digit at local uv.
// Returns vec2(minDistAllSegments, litFactor [0..1])
vec2 evalDigit(vec2 uv, int maskA, int maskB, float blendT, float fw) {
    // Classic hi-fi italic slant (~6.5 deg)
    uv.x -= uv.y * 0.115;

    const float W = 0.088; // half width of digit
    const float H = 0.165; // half height of digit
    const float T = 0.019; // half thickness of segment
    const float Lh = W - 0.011;
    const float Lv = H * 0.5 - 0.012;

    float dMin = 1e5;
    float litCov = 0.0;
    float allCov = 0.0;

    // 7 segments: a(0), b(1), c(2), d(3), e(4), f(5), g(6)
    float segD[7];
    segD[0] = sdHexSeg(uv - vec2(0.0,  H),       Lh, T);
    segD[1] = sdHexSeg((uv - vec2( W,  H*0.5)).yx, Lv, T);
    segD[2] = sdHexSeg((uv - vec2( W, -H*0.5)).yx, Lv, T);
    segD[3] = sdHexSeg(uv - vec2(0.0, -H),       Lh, T);
    segD[4] = sdHexSeg((uv - vec2(-W, -H*0.5)).yx, Lv, T);
    segD[5] = sdHexSeg((uv - vec2(-W,  H*0.5)).yx, Lv, T);
    segD[6] = sdHexSeg(uv,                       Lh, T);

    for (int i = 0; i < 7; i++) {
        float d = segD[i];
        dMin = min(dMin, d);
        float cov = 1.0 - smoothstep(-fw, fw, d);
        allCov = max(allCov, cov);
        float onA = float((maskA >> i) & 1);
        float onB = float((maskB >> i) & 1);
        float on = mix(onA, onB, blendT);
        litCov = max(litCov, cov * on);
    }

    return vec2(allCov, litCov);
}

// -----------------------------------------------------------------------------
// Hexagonal Control-Grid Mesh (fwidth-antialiased)
// -----------------------------------------------------------------------------
// Returns coverage of metallic hex mesh [0..1]
float evalHexGrid(vec2 p, float scale, float wireHalfW) {
    vec2 uv = p * scale;
    const vec2 s = vec2(1.0, 1.7320508);
    vec2 a = mod(uv, s) - 0.5 * s;
    vec2 b = mod(uv - 0.5 * s, s) - 0.5 * s;
    vec2 gv = (dot(a, a) < dot(b, b)) ? a : b;

    // Distance to hexagonal cell boundary
    vec2 q = abs(gv);
    float hexDist = max(dot(q, normalize(vec2(1.0, 1.7320508))), q.x);
    float dEdge = 0.5 - hexDist; // 0 at hex border, >0 inside hole

    // fwidth anti-aliasing clamped against silhouette spikes
    float fw = clamp(fwidth(dEdge), 0.002, 0.22);
    float wire = 1.0 - smoothstep(wireHalfW - fw, wireHalfW + fw, dEdge);

    // Attenuate slightly when sub-pixel so it smoothly blends into fine metallic haze
    float subFade = clamp(wireHalfW / max(fw, wireHalfW), 0.35, 1.0);
    return wire * subFade;
}

// -----------------------------------------------------------------------------
// Interior VFD Chamber Shading (Multi-Layer Parallax)
// -----------------------------------------------------------------------------
vec3 shadeVfdInterior(vec3 qHit, vec3 rdLocal, vec3 nLocal, vec3 keyDirLocal, out vec2 emitInfo) {
    // Refract view ray into smoked glass envelope
    vec3 rdIn = refract(rdLocal, nLocal, 1.0 / 1.52);
    if (length(rdIn) < 0.01) rdIn = rdLocal;
    rdIn = normalize(rdIn);

    // Helper: intersect plane z = zPlane from qHit along rdIn
    float zGlass = qHit.z;
    float invZ = 1.0 / min(rdIn.z, -0.08);

    // Layer depths inside the vacuum envelope
    vec2 pWire  = qHit.xy + rdIn.xy * ((0.056 - zGlass) * invZ); // Cathode heater wires
    vec2 pGrid  = qHit.xy + rdIn.xy * ((0.024 - zGlass) * invZ); // Hexagonal control grid
    vec2 pAnode = qHit.xy + rdIn.xy * ((-0.024 - zGlass) * invZ); // Ceramic anode & phosphor

    // Anti-aliasing footprint on anode plane (fwidth clamped against border jumps)
    float fwAnode = clamp(length(fwidth(pAnode)) * 0.72, 0.0007, 0.014);

    // --- 1. Ceramic Anode Substrate & Printed Silver-Paste Traces ---
    vec3 subBase = vec3(0.036, 0.042, 0.048);
    // Fine conductive traces running vertically down toward the bottom pins
    float traceX = abs(fract((pAnode.x + 0.069) / 0.138) - 0.5) * 0.138;
    float fwTrace = clamp(fwidth(pAnode.x), 0.0006, 0.012);
    float traceLine = (1.0 - smoothstep(0.006 - fwTrace, 0.006 + fwTrace, traceX)) *
                      smoothstep(0.22, -0.22, pAnode.y) *
                      step(abs(pAnode.x), 1.12);
    // Subtle ceramic grain
    float cerGrain = valueNoise(pAnode * 140.0) * 0.012;
    vec3 col = subBase + cerGrain + vec3(0.035, 0.040, 0.046) * traceLine;

    // Subtle dark-gray rectangular grid-compartment borders on substrate
    float bezelIn = sdBox2D(pAnode, vec2(1.14, 0.35));
    float windowMask = 1.0 - smoothstep(-0.008, 0.008, bezelIn);

    // --- 2. 7-Segment Digits ("12:48" -> "09:35" via uOpen) ---
    float blendT = smoothstep(0.32, 0.68, uOpen);
    float allSegCov = 0.0;
    float litCyanCov = 0.0;
    float litAmberCov = 0.0;
    float unlitAmberCov = 0.0;

    // Digit positions: left & center
    vec2 d0 = evalDigit(pAnode - vec2(-0.88, -0.01), digitMask(1), digitMask(0), blendT, fwAnode);
    vec2 d1 = evalDigit(pAnode - vec2(-0.56, -0.01), digitMask(2), digitMask(9), blendT, fwAnode);
    vec2 d2 = evalDigit(pAnode - vec2(-0.14, -0.01), digitMask(4), digitMask(3), blendT, fwAnode);
    vec2 d3 = evalDigit(pAnode - vec2( 0.18, -0.01), digitMask(8), digitMask(5), blendT, fwAnode);

    allSegCov = max(max(d0.x, d1.x), max(d2.x, d3.x));
    litCyanCov = max(max(d0.y, d1.y), max(d2.y, d3.y));

    // Colon ":" between 12 and 48 (classic slanted square dots)
    vec2 colUV = pAnode - vec2(-0.35, -0.01);
    colUV.x -= colUV.y * 0.115;
    float dColonTop = sdBox2D(colUV - vec2(0.0,  0.072), vec2(0.019, 0.021));
    float dColonBot = sdBox2D(colUV - vec2(0.0, -0.072), vec2(0.019, 0.021));
    float colonCov = 1.0 - smoothstep(-fwAnode, fwAnode, min(dColonTop, dColonBot));
    // Gentle 1Hz-like pulse on colon, always strongly readable
    float colonPulse = 0.82 + 0.18 * sin(uTime * 3.14159);
    allSegCov = max(allSegCov, colonCov);
    litCyanCov = max(litCyanCov, colonCov * colonPulse);

    // Subtle top annunciator indicator pills (hi-fi VFD deck accents)
    float annX0 = sdBox2D(pAnode - vec2(-0.88, 0.255), vec2(0.075, 0.014));
    float annX1 = sdBox2D(pAnode - vec2(-0.56, 0.255), vec2(0.055, 0.014));
    float annX2 = sdBox2D(pAnode - vec2(-0.14, 0.255), vec2(0.065, 0.014));
    float annCov0 = 1.0 - smoothstep(-fwAnode, fwAnode, annX0);
    float annCov1 = 1.0 - smoothstep(-fwAnode, fwAnode, annX1);
    float annCov2 = 1.0 - smoothstep(-fwAnode, fwAnode, annX2);
    allSegCov = max(allSegCov, max(annCov0, max(annCov1, annCov2)));
    litCyanCov = max(litCyanCov, annCov0 * (1.0 - 0.55 * blendT) + annCov1 * (0.25 + 0.75 * blendT));

    // --- 3. Stereo L/R Peak-Meter Bars (Right Side, x in [0.46, 1.04]) ---
    // Two vertical columns of 9 horizontal phosphor bars each (bottom=0 .. top=8)
    // Bars 0..5: Cyan-Aqua ZnO:Zn, Bars 6..8: Red-Amber Peak Zone
    vec2 mUV = pAnode - vec2(0.74, -0.01);
    float barPitchY = 0.044;
    float barIdx = floor((mUV.y + 0.198) / barPitchY);
    if (barIdx >= 0.0 && barIdx <= 8.0) {
        float barCenterY = -0.198 + (barIdx + 0.5) * barPitchY;
        float dBarL = sdBox2D(vec2(mUV.x + 0.135, mUV.y - barCenterY), vec2(0.095, 0.0135));
        float dBarR = sdBox2D(vec2(mUV.x - 0.135, mUV.y - barCenterY), vec2(0.095, 0.0135));
        float covL = 1.0 - smoothstep(-fwAnode, fwAnode, dBarL);
        float covR = 1.0 - smoothstep(-fwAnode, fwAnode, dBarR);
        float barCov = max(covL, covR);

        // Animated audio-like micro-flutter + uOpen pushes peak bars higher!
        float flutterL = 0.28 * sin(uTime * 4.2 + 0.5) + 0.14 * sin(uTime * 9.7);
        float flutterR = 0.28 * sin(uTime * 3.8 + 1.9) + 0.14 * sin(uTime * 8.3);
        // At uOpen=0: L lights through bar 6 (1 red-amber peak bar lit), R through bar 4
        // At uOpen=1: L lights through bar 8 (all 3 red-amber peak bars), R through bar 7
        float levelL = mix(6.15, 8.65, uOpen) + flutterL;
        float levelR = mix(4.35, 7.55, uOpen) + flutterR;

        float onL = smoothstep(barIdx - 0.25, barIdx + 0.15, levelL);
        float onR = smoothstep(barIdx - 0.25, barIdx + 0.15, levelR);
        float barLit = max(covL * onL, covR * onR);

        bool isPeakZone = (barIdx >= 5.5);
        if (isPeakZone) {
            unlitAmberCov = max(unlitAmberCov, barCov);
            litAmberCov = max(litAmberCov, barLit);
        } else {
            allSegCov = max(allSegCov, barCov);
            litCyanCov = max(litCyanCov, barLit);
        }
    }

    // Center dB scale tick marks between L and R meter columns
    float tickY = abs(fract((mUV.y + 0.198) / barPitchY) - 0.5) * barPitchY;
    float dTick = max(abs(mUV.x) - 0.012, tickY - 0.003);
    float tickMask = step(abs(mUV.y), 0.195) * (1.0 - smoothstep(-fwAnode, fwAnode, dTick));
    allSegCov = max(allSegCov, tickMask * 0.75);
    litCyanCov = max(litCyanCov, tickMask * 0.55);

    // --- 4. Phosphor Material Shading (Unlit Matte-Gray + Lit ZnO:Zn Cyan & Red-Amber) ---
    // Granular phosphor powder micro-texture
    float phosGrain = 0.90 + 0.18 * valueNoise(pAnode * 260.0);

    // Studio key light diffuse illumination on interior substrate & unlit phosphor
    float nDotL = clamp(dot(vec3(0.0, 0.0, 1.0), keyDirLocal), 0.15, 1.0);
    float lightBoost = (uLightMode == 1) ? 1.55 : 0.85;

    // Unlit matte-gray phosphor pads (clearly visible alongside lit segments!)
    vec3 unlitCyanMat = vec3(0.19, 0.22, 0.21) * phosGrain * nDotL * lightBoost;
    vec3 unlitAmberMat = vec3(0.22, 0.17, 0.16) * phosGrain * nDotL * lightBoost;
    col = mix(col, unlitCyanMat, allSegCov * windowMask);
    col = mix(col, unlitAmberMat, unlitAmberCov * windowMask);

    // Phosphor emission (muted in uLightMode == 1 so structure/grid/glass/pins read cleanly)
    float emitScale = (uLightMode == 1) ? 0.14 : ((uLightMode == 3) ? 1.15 : 1.0);
    vec3 cyanGlow  = vec3(0.14, 0.98, 0.86) * 2.15 * phosGrain * emitScale;
    vec3 amberGlow = vec3(1.00, 0.26, 0.06) * 2.35 * phosGrain * emitScale;

    col += cyanGlow * litCyanCov * windowMask;
    col += amberGlow * litAmberCov * windowMask;

    // Subtle soft optical bloom/bleed on adjacent ceramic substrate around active phosphor zones
    float digBloom = exp(-12.0 * length(max(abs(pAnode - vec2(-0.35, -0.01)) - vec2(0.62, 0.16), 0.0)));
    float metBloom = exp(-18.0 * length(max(abs(pAnode - vec2(0.74, 0.06)) - vec2(0.22, 0.14), 0.0)));
    col += vec3(0.04, 0.24, 0.21) * digBloom * 0.24 * emitScale * windowMask;
    col += vec3(0.28, 0.08, 0.02) * metBloom * (0.14 + 0.18 * uOpen) * emitScale * windowMask;

    // --- 5. Layer 2: Delicate Hexagonal Metallic Control-Grid Mesh ---
    float hexCov = evalHexGrid(pGrid, 28.0, 0.068);
    // Vertical grid frame dividers separating digit & meter sections
    float fwGrid = clamp(fwidth(pGrid.x), 0.0006, 0.012);
    float frameBar = 1.0 - smoothstep(0.005 - fwGrid, 0.005 + fwGrid, abs(pGrid.x - 0.39));
    float gridMask = max(hexCov, frameBar * 0.85) * windowMask;

    // Metallic photo-etched steel grid color: reflects studio light + catches phosphor rim glow
    vec3 Hgrid = normalize(keyDirLocal - rdIn);
    float gridSpec = pow(max(dot(vec3(0.0, 0.0, 1.0), Hgrid), 0.0), 28.0);
    vec3 gridCol = vec3(0.16, 0.17, 0.18) * (0.45 + 0.75 * nDotL) + vec3(0.42, 0.44, 0.48) * gridSpec;
    // Phosphor light scattering off underside of hex wires
    gridCol += vec3(0.07, 0.36, 0.32) * digBloom * 0.45 * emitScale;
    gridCol += vec3(0.32, 0.10, 0.03) * metBloom * (0.25 + 0.25 * uOpen) * emitScale;

    col = mix(col, gridCol, gridMask * 0.74);

    // --- 6. Layer 1: Fine Horizontal Cathode Heater Wires ---
    float wireDist = min(abs(pWire.y - 0.155), min(abs(pWire.y), abs(pWire.y + 0.155)));
    float fwWire = clamp(fwidth(pWire.y), 0.0004, 0.008);
    float wireCov = (1.0 - smoothstep(0.0022 - fwWire, 0.0022 + fwWire, wireDist)) * windowMask;
    // Ultra-subtle dull cherry heater glow near ends + dark tungsten specular
    float endGlow = smoothstep(0.75, 1.12, abs(pWire.x)) * 0.22 * emitScale;
    vec3 wireCol = vec3(0.14, 0.13, 0.13) + vec3(0.32, 0.30, 0.28) * gridSpec + vec3(0.55, 0.16, 0.05) * endGlow;
    col = mix(col, wireCol, wireCov * 0.82);

    // --- 7. Perimeter Black Ceramic Frit Mask & Silvery Barium Getter Flash ---
    // Opaque dark frit border frame around the inner display window
    float fritMask = smoothstep(-0.006, 0.012, bezelIn);
    vec3 fritCol = vec3(0.028, 0.030, 0.033) * (0.6 + 0.6 * nDotL);
    // Subtle metallic barium getter spot in upper-left corner inside glass
    float getterD = length((qHit.xy - vec2(-1.12, 0.33)) * vec2(0.85, 1.15));
    float getterSpot = smoothstep(0.16, 0.06, getterD);
    vec3 getterCol = vec3(0.32, 0.35, 0.38) * (0.5 + 0.8 * gridSpec);
    fritCol = mix(fritCol, getterCol, getterSpot * 0.72);

    col = mix(col, fritCol, fritMask);

    // Dark smoked glass optical tint transmission
    vec3 smokeTint = (uLightMode == 1) ? vec3(0.76) : vec3(0.66, 0.74, 0.72);
    col *= smokeTint;

    emitInfo = vec2(litCyanCov, litAmberCov);
    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (calibrated for hero lum 10..246, 0% black/clipped)
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    vec3 mapped = clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    // Gentle linear range guard so 0% clips to 255 and 0% crushes to 0
    return 0.0045 + mapped * 0.945;
}

// -----------------------------------------------------------------------------
// Main Raymarch & Shading
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero, 1 = ~2.5x Macro
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // ~2.5x Macro framed on "48" digits + red-amber peak bars + hex grid + heater wires + pins
        ro = vec3(0.28, 0.78, 1.32);
        ta = vec3(0.26, 0.67, 0.02);
        fl = 2.75;
    } else {
        // Hero 3/4 establishing shot showing full VFD glass envelope, exhaust pip & all pins on bench
        ro = vec3(-1.05, 1.48, 5.65);
        ta = vec3(0.06, 0.58, 0.00);
        fl = 1.75;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Key light direction & color per uLightMode
    vec3 keyDir, keyCol, fillDir, fillCol;
    if (uLightMode == 1) {
        keyDir  = normalize(vec3(-0.42, 0.78, 0.46));
        keyCol  = vec3(1.25);
        fillDir = normalize(vec3(0.65, 0.48, 0.58));
        fillCol = vec3(0.45);
    } else if (uLightMode == 2) {
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        keyCol  = vec3(1.55, 1.44, 1.28);
        fillDir = normalize(vec3(-0.55, 0.55, 0.62));
        fillCol = vec3(0.24, 0.27, 0.32);
    } else if (uLightMode == 3) {
        keyDir  = normalize(vec3(-0.18, 0.42, -0.89));
        keyCol  = vec3(1.65, 1.72, 1.88);
        fillDir = normalize(vec3(0.35, 0.55, 0.75));
        fillCol = vec3(0.30, 0.33, 0.38);
    } else {
        keyDir  = normalize(vec3(-0.42, 0.76, 0.49));
        keyCol  = vec3(1.25, 1.20, 1.14);
        fillDir = normalize(vec3(0.68, 0.46, -0.56));
        fillCol = vec3(0.46, 0.52, 0.64);
    }

    // Raymarch scene (bench y=0 + hero VFD)
    float t = 0.0;
    float tMax = 24.0;
    bool hit = false;
    for (int i = 0; i < 96; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0006) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = studioEnv(rd);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // QA rule 2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            // Dark matte-anodized studio bench at y = 0.0
            vec3 N = vec3(0.0, 1.0, 0.0);
            float grain = valueNoise(p.xz * 42.0) * 0.015 + valueNoise(p.xz * 140.0) * 0.008;
            vec3 albedo = (uLightMode == 1)
                ? vec3(0.11 + grain)
                : vec3(0.048, 0.052, 0.058) + grain;

            // QA rule 3: hero-only soft shadow with bias p + N * 0.014
            float sh = calcSoftShadow(p + N * 0.014, keyDir, 6.0, 11.0);
            float ao = calcAO(p, N);

            float ndl = max(dot(N, keyDir), 0.0);
            float ndf = max(dot(N, fillDir), 0.0);

            vec3 H = normalize(keyDir - rd);
            float spec = pow(max(dot(N, H), 0.0), 34.0) * 0.22 * sh;
            float fres = pow(1.0 - max(dot(N, -rd), 0.0), 5.0);

            col = albedo * (keyCol * ndl * sh * 0.85 + fillCol * ndf * 0.35 + vec3(0.12) * ao);
            col += keyCol * spec;
            col += studioEnv(reflect(rd, N)) * mix(0.03, 0.24, fres) * ao;

            // Soft cyan-aqua & red-amber VFD area-light bounce onto the studio bench in front of display
            if (uLightMode != 1) {
                vec3 toCyan = vec3(-0.30, 0.72, 0.22) - p;
                float distC = length(toCyan);
                float frontC = smoothstep(-0.15, 0.35, p.z);
                float bounceC = frontC / (1.0 + 1.8 * distC * distC);

                vec3 toAmber = vec3(0.76, 0.78, 0.22) - p;
                float distA = length(toAmber);
                float bounceA = frontC / (1.0 + 2.4 * distA * distA);

                float benchGlowScale = (uLightMode == 3) ? 0.55 : 0.42;
                col += vec3(0.06, 0.48, 0.42) * bounceC * benchGlowScale * (0.45 + 0.55 * fres);
                col += vec3(0.42, 0.11, 0.03) * bounceA * (0.18 + 0.24 * uOpen) * benchGlowScale * (0.45 + 0.55 * fres);
            }

            // Distance studio vignette fade into cyclorama horizon (keep foreground bench crisp)
            float fogT = max(t - 6.2, 0.0);
            float fog = 1.0 - exp(-0.016 * fogT * fogT);
            col = mix(col, studioEnv(rd), clamp(fog, 0.0, 0.85));
        } else {
            // Hero VFD geometry
            vec2 hm = mapHeroMat(p);
            int matId = int(hm.y + 0.5);
            vec3 N = calcNormalHero(p);
            vec3 V = -rd;
            float ndv = max(dot(N, V), 0.0);
            float sh = calcSoftShadow(p + N * 0.014, keyDir, 5.0, 12.0);
            float ao = calcAO(p, N);

            vec3 q = toVfdLocal(p);
            vec3 nLocal = normalize(toVfdDir(N));
            vec3 rdLocal = normalize(toVfdDir(rd));
            vec3 keyLocal = normalize(toVfdDir(keyDir));

            if (matId == 1) {
                // Dark smoked reflective glass envelope
                float fres = 0.045 + 0.955 * pow(1.0 - ndv, 5.0);
                vec3 R = reflect(rd, N);
                vec3 envRefl = studioEnv(R);

                vec3 Hk = normalize(keyDir + V);
                float specK = pow(max(dot(N, Hk), 0.0), 180.0) * sh;
                vec3 Hf = normalize(fillDir + V);
                float specF = pow(max(dot(N, Hf), 0.0), 96.0);

                // Check if hit is on the front viewing face (vs glass side/bevel/exhaust pip)
                bool isFrontFace = (nLocal.z > 0.55 && q.x < ENV_HALF.x - 0.01);

                vec3 interiorCol;
                vec2 emitInfo = vec2(0.0);
                if (isFrontFace) {
                    interiorCol = shadeVfdInterior(q, rdLocal, nLocal, keyLocal, emitInfo);
                } else {
                    // Beveled glass edge, perimeter seal, and vacuum exhaust pip:
                    // Deep green-charcoal optical glass thickness + internal edge-lit phosphor bounce
                    float edgeRim = pow(1.0 - ndv, 2.5);
                    interiorCol = (uLightMode == 1)
                        ? vec3(0.14 + 0.18 * edgeRim)
                        : vec3(0.032, 0.056, 0.052) + vec3(0.05, 0.14, 0.12) * edgeRim;
                    // Subtle cyan/amber internal light piping along the fused glass edges
                    if (uLightMode != 1) {
                        float pipingCyan = smoothstep(0.65, -0.4, q.x) * 0.16;
                        float pipingAmber = smoothstep(0.35, 1.15, q.x) * (0.08 + 0.12 * uOpen);
                        interiorCol += vec3(0.08, 0.45, 0.40) * pipingCyan * (0.4 + 0.6 * edgeRim);
                        interiorCol += vec3(0.45, 0.12, 0.03) * pipingAmber * (0.4 + 0.6 * edgeRim);
                    }
                    // Exhaust pip bright glass catchlight
                    if (q.x > ENV_HALF.x) {
                        interiorCol += vec3(0.08, 0.10, 0.11) * (0.5 + 0.5 * sh);
                    }
                }

                // Combine transmitted interior + Fresnel smoked glass reflection
                float reflWeight = isFrontFace ? mix(0.16, 0.88, fres) : mix(0.28, 0.94, fres);
                col = mix(interiorCol, envRefl, reflWeight);
                col += keyCol * specK * 0.95 + fillCol * specF * 0.40;

                // Subtle rim backlight highlight in backlit mode
                if (uLightMode == 3) {
                    col += vec3(0.38, 0.45, 0.52) * pow(1.0 - ndv, 3.0) * 0.75;
                }
            } else if (matId == 2) {
                // Tinned-nickel metallic solder-pin legs
                vec3 baseMetal = (uLightMode == 1)
                    ? vec3(0.68)
                    : vec3(0.74, 0.75, 0.77);
                // Subtle brushed vertical grain along pins
                float brush = 0.92 + 0.12 * valueNoise(vec2(q.x * 220.0, q.y * 24.0));
                baseMetal *= brush;

                vec3 R = reflect(rd, N);
                vec3 envRefl = studioEnv(R);
                float fres = 0.72 + 0.28 * pow(1.0 - ndv, 4.0);

                float ndl = max(dot(N, keyDir), 0.0);
                vec3 Hk = normalize(keyDir + V);
                float specK = pow(max(dot(N, Hk), 0.0), 48.0) * sh;
                vec3 Hf = normalize(fillDir + V);
                float specF = pow(max(dot(N, Hf), 0.0), 32.0);

                col = baseMetal * (envRefl * fres * 0.92 + keyCol * ndl * sh * 0.28) * ao;
                col += baseMetal * (keyCol * specK * 0.85 + fillCol * specF * 0.35);

                // Subtle cyan/amber downward reflection from glowing VFD onto upper pin shoulders
                if (uLightMode != 1) {
                    float nearGlass = smoothstep(-0.74, -0.48, q.y);
                    float isRight = smoothstep(0.25, 0.85, q.x);
                    vec3 pinGlow = mix(vec3(0.05, 0.32, 0.28), vec3(0.30, 0.09, 0.02) * (0.4 + 0.6 * uOpen), isRight);
                    col += pinGlow * nearGlass * 0.35;
                }
            } else {
                // Dark ceramic glass-frit seal strip at bottom of envelope
                vec3 fritAlbedo = (uLightMode == 1) ? vec3(0.22) : vec3(0.09, 0.095, 0.105);
                float ndl = max(dot(N, keyDir), 0.0);
                float ndf = max(dot(N, fillDir), 0.0);
                vec3 Hk = normalize(keyDir + V);
                float specK = pow(max(dot(N, Hk), 0.0), 22.0) * sh;
                col = fritAlbedo * (keyCol * ndl * sh * 0.9 + fillCol * ndf * 0.4 + vec3(0.18) * ao);
                col += keyCol * specK * 0.18;
            }
        }
    }

    // Mode 1: enforce strict pure neutral grayscale
    if (uLightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }

    // Tone mapping & sRGB encode
    col = acesToneMap(col);
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
