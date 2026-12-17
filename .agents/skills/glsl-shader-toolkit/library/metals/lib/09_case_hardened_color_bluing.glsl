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
const float INV_PI = 0.31830988618;

// -----------------------------------------------------------------------------
// Hash & 3D Value / Gradient Noise
// -----------------------------------------------------------------------------
float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3D(vec3 p) {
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

float fbm3D(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    const mat3 m = mat3(
        0.00,  0.80,  0.60,
       -0.80,  0.36, -0.48,
       -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 5; i++) {
        v += a * noise3D(p);
        p = m * p * 2.03 + vec3(13.7, 29.1, 7.3);
        a *= 0.5;
    }
    return v;
}

float fbm3DLow(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    const mat3 m = mat3(
        0.00,  0.80,  0.60,
       -0.80,  0.36, -0.48,
       -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 3; i++) {
        v += a * noise3D(p);
        p = m * p * 2.05 + vec3(5.2, 11.4, 3.8);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF Primitives & Smooth Operations
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Precision-machined chamfered block with crisp 45-degree bevels and micro-fillet
float sdChamferBlock(vec3 p, vec3 b, float topCh, float sideCh, float botCh, float rFillet) {
    vec3 q = abs(p) - b;
    float dBox = length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);

    // Top 45-degree chamfers (p.y > 0)
    float qTop = p.y - b.y;
    float cTopX = (q.x + qTop + topCh) * 0.70710678;
    float cTopZ = (q.z + qTop + topCh) * 0.70710678;

    // Bottom subtle contact chamfer (p.y < 0) so base sits solidly at y=0
    float qBot = -p.y - b.y;
    float cBotX = (q.x + qBot + botCh) * 0.70710678;
    float cBotZ = (q.z + qBot + botCh) * 0.70710678;

    // Vertical corner chamfers
    float cSideXZ = (q.x + q.z + sideCh) * 0.70710678;

    // Corner tri-bevel at top corners
    float cCorner = (q.x + q.z + qTop + (topCh + sideCh) * 0.68) * 0.57735027;

    float d = dBox;
    d = smax(d, cTopX, rFillet);
    d = smax(d, cTopZ, rFillet);
    d = smax(d, cBotX, rFillet * 0.7);
    d = smax(d, cBotZ, rFillet * 0.7);
    d = smax(d, cSideXZ, rFillet);
    d = smax(d, cCorner, rFillet);
    return d;
}

// Vertical countersunk screw hole entering from top surface yTop downwards
float sdCountersunkHoleY(vec3 p, vec2 xz, float yTop, float rBore, float rSink, float depth) {
    float r = length(p.xz - xz);
    float dy = yTop - p.y; // 0 at top surface, positive going down
    // Cylindrical through/blind bore
    float dCyl = r - rBore;
    // 45-degree countersink cone flare near yTop
    float dCone = (r - (rSink - dy)) * 0.70710678;
    float dHole = min(dCyl, dCone);
    // Cap at bottom of blind bore
    float dBottom = (yTop - depth) - p.y;
    return max(dHole, dBottom);
}

// Horizontal countersunk cross-pin bore entering along +Z face
float sdCountersunkHoleZ(vec3 p, vec2 xy, float zFace, float rBore, float rSink, float depth) {
    float r = length(p.xy - xy);
    float dz = zFace - p.z;
    float dCyl = r - rBore;
    float dCone = (r - (rSink - dz)) * 0.70710678;
    float dHole = min(dCyl, dCone);
    float dBack = (zFace - depth) - p.z;
    return max(dHole, dBack);
}

// -----------------------------------------------------------------------------
// Hero Geometry: Precision-Machined Steel Lockplate / Receiver Block
// Grounded solidly on studio bench at y = 0.0
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    // 1. Main receiver block: width 1.76, height 0.44, depth 0.96, bottom at y = 0.0
    vec3 pMain = p - vec3(0.0, 0.22, 0.0);
    float dMain = sdChamferBlock(pMain, vec3(0.88, 0.22, 0.48), 0.048, 0.068, 0.014, 0.008);

    // 2. Raised breech bolster / receiver shoulder on the left (-X)
    //    Bottom flush at y = 0.0, top at y = 0.56
    vec3 pBolster = p - vec3(-0.56, 0.28, 0.0);
    float dBolster = sdChamferBlock(pBolster, vec3(0.32, 0.28, 0.46), 0.046, 0.062, 0.014, 0.008);

    // Smoothly join bolster and main receiver body with crisp machined fillet
    float d = smin(dMain, dBolster, 0.022);

    // 3. Precision-milled lockplate perimeter relief groove on the main top deck (y = 0.44)
    vec3 pGroove = p - vec3(0.28, 0.44, 0.0);
    float dOuterFrame = sdBox(pGroove, vec3(0.47, 0.016, 0.34));
    float dInnerFrame = sdBox(pGroove, vec3(0.445, 0.026, 0.315));
    float dBorderChannel = max(dOuterFrame, -dInnerFrame);
    d = smax(d, -dBorderChannel, 0.003);

    // 4. Subtle sculpted side scallop / thumb relief milled into front & back flanks
    vec3 pScallop = vec3(p.x - 0.14, p.y - 0.22, abs(p.z) - 0.535);
    float dScallop = sdBox(pScallop, vec3(0.38, 0.11, 0.075)) - 0.022;
    d = smax(d, -dScallop, 0.012);

    // 5. Countersunk screw holes on top deck (y = 0.44)
    //    Four corner lockplate screw holes + central pivot bore
    float h1 = sdCountersunkHoleY(p, vec2(-0.08,  0.22), 0.44, 0.046, 0.092, 0.36);
    float h2 = sdCountersunkHoleY(p, vec2(-0.08, -0.22), 0.44, 0.046, 0.092, 0.36);
    float h3 = sdCountersunkHoleY(p, vec2( 0.64,  0.22), 0.44, 0.046, 0.092, 0.36);
    float h4 = sdCountersunkHoleY(p, vec2( 0.64, -0.22), 0.44, 0.046, 0.092, 0.36);
    float h5 = sdCountersunkHoleY(p, vec2( 0.28,  0.00), 0.44, 0.072, 0.125, 0.38);

    //    Two countersunk mounting holes on the raised breech bolster (y = 0.56)
    float h6 = sdCountersunkHoleY(p, vec2(-0.56,  0.21), 0.56, 0.048, 0.096, 0.44);
    float h7 = sdCountersunkHoleY(p, vec2(-0.56, -0.21), 0.56, 0.048, 0.096, 0.44);

    float dTopHoles = min(min(min(h1, h2), min(h3, h4)), min(h5, min(h6, h7)));
    d = smax(d, -dTopHoles, 0.0035);

    // 6. Front vertical face countersunk cross-pin bores (+Z face at z = 0.48)
    float hz1 = sdCountersunkHoleZ(p, vec2(-0.56, 0.26), 0.46, 0.042, 0.082, 0.36);
    float hz2 = sdCountersunkHoleZ(p, vec2( 0.28, 0.22), 0.48, 0.038, 0.074, 0.34);
    float dSideHoles = min(hz1, hz2);
    d = smax(d, -dSideHoles, 0.0035);

    // Enforce exact ground contact at y = 0.0 (no stray negative droop)
    d = max(d, -p.y);

    return d;
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1., -1.);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Rule (3): Clean hero-only soft shadow (no ph!)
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

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.042 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Bone-Charcoal Color Case-Hardening Oxide Field & Thin-Film Palette
// -----------------------------------------------------------------------------
struct OxideSample {
    vec3 f0;
    vec3 diffuseTint;
    float roughness;
    float oxideThickness;
    vec3 microN;
};

// Physically inspired bone-charcoal quench thin-film oxide reflectance curve
// t in [0, 1] maps oxide film phase:
// charcoal-silver -> burnt amber-straw -> copper-bronze -> peacock violet -> deep cobalt blue -> cyan-steel -> silver
vec3 thinFilmCasePalette(float phase, float vividness) {
    // Wrap smoothly for higher-order interference fringes
    float t = fract(phase);

    vec3 cCharcoal = vec3(0.14, 0.15, 0.17);
    vec3 cSilver   = vec3(0.56, 0.58, 0.62);
    vec3 cStraw    = vec3(0.76, 0.56, 0.25);
    vec3 cAmber    = vec3(0.68, 0.36, 0.14);
    vec3 cViolet   = vec3(0.36, 0.14, 0.54);
    vec3 cCobalt   = vec3(0.08, 0.24, 0.68);
    vec3 cPeacock  = vec3(0.10, 0.44, 0.58);

    vec3 col;
    if (t < 0.16) {
        col = mix(cCharcoal, cSilver, smoothstep(0.0, 0.16, t));
    } else if (t < 0.32) {
        col = mix(cSilver, cStraw, smoothstep(0.16, 0.32, t));
    } else if (t < 0.46) {
        col = mix(cStraw, cAmber, smoothstep(0.32, 0.46, t));
    } else if (t < 0.62) {
        col = mix(cAmber, cViolet, smoothstep(0.46, 0.62, t));
    } else if (t < 0.78) {
        col = mix(cViolet, cCobalt, smoothstep(0.62, 0.78, t));
    } else if (t < 0.90) {
        col = mix(cCobalt, cPeacock, smoothstep(0.78, 0.90, t));
    } else {
        col = mix(cPeacock, cCharcoal, smoothstep(0.90, 1.0, t));
    }

    // Subtle spectral modulation from Airy-like phase shift
    float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
    col = mix(vec3(luma), col, mix(0.62, 1.32, vividness));
    return clamp(col, 0.04, 0.92);
}

OxideSample sampleCaseHardenedSteel(vec3 p, vec3 N, vec3 V) {
    OxideSample s;

    float openVal = clamp(uOpen, 0.0, 1.0);
    float contrast = mix(0.72, 1.42, openVal);
    float iridStrength = mix(0.08, 0.24, openVal);

    // 3D domain-warped quench flow field (seamless across all machined faces & chamfers)
    vec3 qPos = p * 2.15 + vec3(0.35, -0.18, 0.62);

    vec3 warp1 = vec3(
        fbm3DLow(qPos + vec3(1.7, 9.2, 4.1)),
        fbm3DLow(qPos + vec3(8.3, 2.8, 6.7)),
        fbm3DLow(qPos + vec3(4.9, 6.1, 1.3))
    ) - 0.5;

    vec3 warp2 = vec3(
        fbm3DLow(qPos * 1.8 + warp1 * 2.4 + vec3(3.1, 5.4, 2.2)),
        fbm3DLow(qPos * 1.8 + warp1 * 2.4 + vec3(7.6, 1.9, 8.5)),
        fbm3DLow(qPos * 1.8 + warp1 * 2.4 + vec3(2.4, 8.3, 4.9))
    ) - 0.5;

    // Swirl-marbled bone-charcoal quench density
    vec3 flowP = qPos + warp1 * 1.55 + warp2 * 0.95;
    float baseMarble = fbm3D(flowP * 1.15);

    // Sharp organic quench-front bands (typical of aerated water quench bubbles)
    float ridgeBand = 1.0 - abs(baseMarble * 2.0 - 1.0);
    ridgeBand = pow(clamp(ridgeBand, 0.0, 1.0), 1.6);

    // Secondary swirling cloud mottling
    float secondaryCloud = fbm3D(flowP * 2.35 + vec3(12.4, 3.7, 8.1));

    // Fine bone-charcoal stipple / carbon grain along quench transitions
    float charcoalGrain = noise3D(p * 26.0 + warp1 * 2.2);
    float fineSpeckle = noise3D(p * 64.0);

    // Combine into effective oxide thickness parameter
    float oxideField = baseMarble * 0.68 + secondaryCloud * 0.26 + ridgeBand * 0.16;
    oxideField = (oxideField - 0.5) * contrast + 0.5;

    // Charcoal-dark carbon pockets where bone ash adhered during quench
    float charcoalMask = smoothstep(0.24, 0.42, baseMarble * 0.7 + charcoalGrain * 0.3);

    // View-angle thin-film interference shift (Snell's law inside FeO/Fe3O4 film, n ≈ 2.25)
    float NdotV = max(dot(N, V), 0.0);
    float sin2Theta = max(0.0, 1.0 - NdotV * NdotV);
    float cosFilm = sqrt(max(0.05, 1.0 - sin2Theta / (2.25 * 2.25)));
    float angleShift = (1.0 - cosFilm) * iridStrength * 2.8;

    // Compute thin-film oxide phase (spans ~1.35 interference cycles across the block)
    float phase = oxideField * 1.32 + angleShift + (charcoalGrain - 0.5) * 0.07;
    vec3 oxideColor = thinFilmCasePalette(phase, openVal);

    // Blend with dark charcoal-silver mottling pockets and bright gunmetal steel veins
    vec3 bareSteel = vec3(0.58, 0.60, 0.64);
    vec3 deepCharcoal = vec3(0.11, 0.12, 0.14);

    // Bright steel veins appear where quench water flashed away steam rapidly
    float silverVein = smoothstep(0.70, 0.86, ridgeBand * 0.65 + secondaryCloud * 0.45);
    vec3 metalF0 = mix(deepCharcoal, oxideColor, mix(0.32, 1.0, charcoalMask));
    metalF0 = mix(metalF0, bareSteel, silverVein * mix(0.45, 0.28, openVal));

    // Subtle micro-speckling from bone-charcoal pack contact
    metalF0 *= mix(0.86, 1.08, fineSpeckle);

    // Slightly cleaner bare-steel sheen inside deep countersunk bores (machined / chased)
    float insideBore = smoothstep(0.36, 0.26, p.y) * smoothstep(0.42, 0.35, abs(p.z));
    // Detect concave bore walls by checking proximity to hole centers
    float rH = min(
        min(length(p.xz - vec2(-0.08,  0.22)), length(p.xz - vec2(-0.08, -0.22))),
        min(length(p.xz - vec2( 0.64,  0.22)), length(p.xz - vec2( 0.64, -0.22)))
    );
    rH = min(rH, length(p.xz - vec2(0.28, 0.00)));
    rH = min(rH, min(length(p.xz - vec2(-0.56, 0.21)), length(p.xz - vec2(-0.56, -0.21))));
    float inHoleRim = 1.0 - smoothstep(0.055, 0.105, rH);
    metalF0 = mix(metalF0, mix(metalF0, bareSteel * 0.82, 0.35), inHoleRim * (1.0 - abs(N.y)) * 0.7);
    metalF0 = mix(metalF0, bareSteel * 0.72, insideBore * 0.12);

    // Fine directional surface-grinding / oil-stoned lapping micro-grain
    float lapGrain = noise3D(vec3(p.x * 24.0, p.y * 140.0, p.z * 140.0)) - 0.5;
    float lapCross = noise3D(vec3(p.x * 110.0, p.y * 110.0, p.z * 28.0)) - 0.5;
    float grainVal = mix(lapGrain, lapCross, abs(N.x));

    // Perturb normal slightly for satin-lapped steel micro-relief & subtle quench orange-peel
    vec3 quenchBump = (hash33(floor(p * 95.0)) - 0.5) * 0.012;
    vec3 tangentX = normalize(cross(N, abs(N.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0)));
    vec3 tangentZ = cross(N, tangentX);
    s.microN = normalize(N + tangentX * (grainVal * 0.022) + tangentZ * ((charcoalGrain - 0.5) * 0.018) + quenchBump * 0.4);

    // Smooth satin-gloss metallic GGX roughness
    // Polished cobalt/amber flats are sleeker (~0.16), charcoal pockets slightly more satin (~0.27)
    float baseRough = mix(0.26, 0.165, charcoalMask);
    baseRough += (fineSpeckle - 0.5) * 0.035;
    baseRough = mix(baseRough, 0.24, inHoleRim * 0.45);
    s.roughness = clamp(baseRough, 0.14, 0.34);

    s.f0 = clamp(metalF0, 0.05, 0.90);
    // Tiny dielectric diffuse scatter from iron-oxide micro-layer (keeps dark quench pockets readable)
    s.diffuseTint = s.f0 * 0.09;
    s.oxideThickness = oxideField;

    return s;
}

// -----------------------------------------------------------------------------
// Studio Lighting Environment: Softboxes + Dark Negative-Fill Flags
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 R, float rough, int mode) {
    float y = R.y;
    float blur = rough * rough;

    // Base studio cyclorama: dark moody floor to subtle studio ceiling
    vec3 skyBase = mix(vec3(0.028, 0.030, 0.035), vec3(0.095, 0.102, 0.115), smoothstep(-0.15, 0.75, y));
    vec3 horizonGlow = vec3(0.11, 0.115, 0.125) * exp(-abs(y) * 5.5);
    vec3 env = skyBase + horizonGlow;

    // Overhead main diffused softbox (wide studio bank)
    vec3 sb1Dir = normalize(vec3(-0.28, 0.88, 0.36));
    float sb1Align = dot(R, sb1Dir);
    float sb1Width = mix(0.82, 0.52, blur);
    float sb1 = smoothstep(sb1Width, min(0.995, sb1Width + mix(0.08, 0.32, blur)), sb1Align);

    // Crisp rectangular side strip softbox (traces machined chamfers & countersinks)
    vec3 sb2Dir = normalize(vec3(0.84, 0.42, 0.32));
    float sb2Align = dot(R, sb2Dir);
    float sb2Width = mix(0.88, 0.58, blur);
    float sb2 = smoothstep(sb2Width, min(0.995, sb2Width + mix(0.06, 0.28, blur)), sb2Align);

    // Rim / back overhead strip light
    vec3 sb3Dir = normalize(vec3(-0.15, 0.52, -0.84));
    float sb3Align = dot(R, sb3Dir);
    float sb3Width = mix(0.86, 0.55, blur);
    float sb3 = smoothstep(sb3Width, min(0.995, sb3Width + mix(0.07, 0.30, blur)), sb3Align);

    // Grazing low-angle raking strip softbox
    vec3 sbGrazDir = normalize(vec3(0.92, 0.20, -0.32));
    float sbGrazAlign = dot(R, sbGrazDir);
    float sbGrazW = mix(0.87, 0.56, blur);
    float sbGraz = smoothstep(sbGrazW, min(0.995, sbGrazW + mix(0.07, 0.28, blur)), sbGrazAlign);

    // Dark negative-fill flags (essential for high-contrast metallic sculpting!)
    vec3 flag1Dir = normalize(vec3(-0.82, 0.28, 0.48));
    float flag1 = smoothstep(0.62, 0.88, dot(R, flag1Dir));
    vec3 flag2Dir = normalize(vec3(0.32, 0.22, 0.92));
    float flag2 = smoothstep(0.68, 0.92, dot(R, flag2Dir));
    float negFill = max(flag1, flag2);

    // Mode-specific lighting palettes & intensities
    vec3 keyTint = vec3(1.03, 0.99, 0.95);
    vec3 fillTint = vec3(0.92, 0.97, 1.05);
    vec3 rimTint = vec3(0.96, 0.99, 1.04);

    if (mode == 1) {
        // Pure neutral grayscale studio lighting
        env = vec3(dot(env, vec3(0.2126, 0.7152, 0.0722)));
        keyTint = vec3(1.0);
        fillTint = vec3(1.0);
        rimTint = vec3(1.0);
        env += keyTint * sb1 * 2.15;
        env += fillTint * sb2 * 1.45;
        env += rimTint * sb3 * 0.95;
    } else if (mode == 2) {
        // Grazing raking light
        env *= 0.65;
        env += vec3(1.05, 0.98, 0.90) * sbGraz * 2.85;
        env += vec3(0.88, 0.94, 1.04) * sb1 * 0.75;
        env += vec3(0.95, 0.97, 1.02) * sb3 * 0.85;
    } else if (mode == 3) {
        // Backlit rim studio
        env *= 0.58;
        env += vec3(1.02, 1.04, 1.08) * sb3 * 3.10;
        env += vec3(0.98, 0.95, 0.92) * sb1 * 0.72;
        env += vec3(0.90, 0.95, 1.02) * sb2 * 0.68;
    } else {
        // Hero studio (mode 0)
        env += keyTint * sb1 * 2.25;
        env += fillTint * sb2 * 1.50;
        env += rimTint * sb3 * 1.15;
    }

    // Apply dark negative-fill flags to carve metallic contrast
    env = mix(env, vec3(0.018), negFill * mix(0.78, 0.35, blur));

    return env;
}

// -----------------------------------------------------------------------------
// Physically Based GGX Microfacet BRDF
// -----------------------------------------------------------------------------
float D_GGX(float NdotH, float alpha) {
    float a2 = alpha * alpha;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_SmithGGX(float NdotV, float NdotL, float roughness) {
    float r = roughness + 1.0;
    float k = (r * r) * 0.125;
    float gv = NdotV / max(NdotV * (1.0 - k) + k, 1e-5);
    float gl = NdotL / max(NdotL * (1.0 - k) + k, 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    float f = pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
    return F0 + (1.0 - F0) * f;
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 diffuseCol, vec3 F0, float roughness, float metallic) {
    float NdotL = max(dot(N, L), 0.0);
    if (NdotL <= 0.0) return vec3(0.0);

    float NdotV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NdotH = max(dot(N, H), 0.0);
    float HdotV = max(dot(H, V), 0.0);

    float alpha = max(roughness * roughness, 0.012);
    float D = D_GGX(NdotH, alpha);
    float G = G_SmithGGX(NdotV, NdotL, roughness);
    vec3 F = F_Schlick(HdotV, F0);

    vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 1e-4);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * diffuseCol * INV_PI;

    return (diff + spec) * lightCol * NdotL;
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
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Subtle slow studio camera breathing
    float drift = sin(uTime * 0.25) * 0.06;

    vec3 ro;
    vec3 ta;
    float fov;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on bolster transition, countersunk holes & quench bands
        ro = vec3(0.56 + drift * 0.35, 0.96, 0.88 - drift * 0.2);
        ta = vec3(-0.08, 0.38, 0.04);
        fov = 2.65;
    } else {
        // Hero 3/4 establishing view (pulled back for clean margin on all corners)
        ro = vec3(1.74 + drift, 1.80, 2.38 - drift * 0.4);
        ta = vec3(0.0, 0.22, 0.0);
        fov = 1.85;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fov);

    // Raymarch scene
    float t = 0.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > 18.0) break;
    }

    // Background studio cyclorama gradient
    vec3 bgCol = sampleStudioEnv(rd, 0.72, uLightMode) * 0.55;
    // Soft vignette on studio backdrop
    float vig = 1.0 - 0.28 * dot(uv, uv);
    vec3 col = bgCol * clamp(vig, 0.55, 1.0);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Rule (2): Exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        // Configure primary studio lights per uLightMode
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir  = normalize(vec3(-0.35, 0.84, 0.42));
            fillDir = normalize(vec3( 0.80, 0.46, 0.38));
            rimDir  = normalize(vec3(-0.18, 0.55, -0.82));
            keyCol  = vec3(2.55);
            fillCol = vec3(1.05);
            rimCol  = vec3(1.15);
        } else if (uLightMode == 2) {
            // Grazing raking light
            keyDir  = normalize(vec3( 0.90, 0.24, -0.36));
            fillDir = normalize(vec3(-0.55, 0.72,  0.42));
            rimDir  = normalize(vec3(-0.20, 0.48, -0.85));
            keyCol  = vec3(3.15, 2.94, 2.68);
            fillCol = vec3(0.68, 0.74, 0.84);
            rimCol  = vec3(1.10, 1.14, 1.22);
        } else if (uLightMode == 3) {
            // Backlit rim light
            keyDir  = normalize(vec3(-0.18, 0.48, -0.86));
            fillDir = normalize(vec3( 0.72, 0.58,  0.38));
            rimDir  = normalize(vec3(-0.78, 0.42,  0.46));
            keyCol  = vec3(3.20, 3.26, 3.38);
            fillCol = vec3(0.82, 0.80, 0.78);
            rimCol  = vec3(0.95, 1.00, 1.08);
        } else {
            // Hero studio (mode 0)
            keyDir  = normalize(vec3(-0.34, 0.84, 0.43));
            fillDir = normalize(vec3( 0.82, 0.45, 0.36));
            rimDir  = normalize(vec3(-0.18, 0.54, -0.82));
            keyCol  = vec3(2.68, 2.58, 2.46);
            fillCol = vec3(0.96, 1.04, 1.16);
            rimCol  = vec3(1.22, 1.26, 1.34);
        }

        // Rule (3): Hero-only soft shadows with bias p + N * 0.014
        vec3 shadowOrig = p + N * 0.014;
        float shKey = softShadowHero(shadowOrig, keyDir, 5.0, 9.0);
        float shFill = softShadowHero(shadowOrig, fillDir, 5.0, 6.5);
        float ao = calcAO(p, N);

        if (isBench) {
            // Honed dark basalt / machinist's granite studio bench
            float g1 = fbm3DLow(p * 4.5 + vec3(2.1, 0.0, 5.4));
            float g2 = noise3D(p * 38.0);
            float radial = smoothstep(3.8, 0.4, length(p.xz));

            vec3 benchAlbedo = vec3(0.052, 0.054, 0.058) * mix(0.82, 1.18, g1) * mix(0.92, 1.08, g2);
            if (uLightMode == 1) {
                benchAlbedo = vec3(dot(benchAlbedo, vec3(0.2126, 0.7152, 0.0722)));
            }
            float benchRough = clamp(0.44 + (g1 - 0.5) * 0.12 + (g2 - 0.5) * 0.05, 0.32, 0.58);
            vec3 benchF0 = vec3(0.04);

            vec3 lit = vec3(0.0);
            lit += evalDirectLight(N, V, keyDir,  keyCol  * shKey,  benchAlbedo, benchF0, benchRough, 0.0);
            lit += evalDirectLight(N, V, fillDir, fillCol * shFill, benchAlbedo, benchF0, benchRough, 0.0);
            lit += evalDirectLight(N, V, rimDir,  rimCol  * (0.35 + 0.65 * shKey), benchAlbedo, benchF0, benchRough, 0.0);

            // Studio ambient + soft specular reflection on bench
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioEnv(R, benchRough, uLightMode);
            vec3 envDiff = sampleStudioEnv(N, 0.92, uLightMode);
            vec3 F = F_Schlick(max(dot(N, V), 0.0), benchF0);

            // Subtle dark contact reflection under hero block
            float blockProx = smoothstep(0.0, 0.55, dHero);
            lit += benchAlbedo * envDiff * ao * 0.65;
            lit += envSpec * F * ao * mix(0.22, 0.55, blockProx);

            // Smooth distance fade into studio cyclorama backdrop
            float fog = 1.0 - exp(-0.022 * t * t);
            col = mix(lit * mix(0.68, 1.0, radial), bgCol, clamp(fog, 0.0, 1.0));
        } else {
            // Bone-charcoal color case-hardened steel receiver block
            OxideSample mat = sampleCaseHardenedSteel(p, N, V);
            vec3 mN = mat.microN;

            vec3 lit = vec3(0.0);
            // Direct studio lights
            lit += evalDirectLight(mN, V, keyDir,  keyCol  * shKey,  mat.diffuseTint, mat.f0, mat.roughness, 0.92);
            lit += evalDirectLight(mN, V, fillDir, fillCol * shFill, mat.diffuseTint, mat.f0, mat.roughness, 0.92);
            lit += evalDirectLight(mN, V, rimDir,  rimCol,           mat.diffuseTint, mat.f0, mat.roughness, 0.92);

            // High-contrast studio environment specular reflection (dominant term for metallic sheen)
            vec3 R = reflect(-V, mN);
            float NdotV = max(dot(mN, V), 0.0);
            vec3 F_env = F_Schlick(NdotV, mat.f0);

            // Multi-tap / split-roughness studio reflection for smooth satin-gloss GGX sheen
            vec3 envSharp = sampleStudioEnv(R, mat.roughness, uLightMode);
            vec3 envBroad = sampleStudioEnv(R, min(0.85, mat.roughness * 2.1 + 0.14), uLightMode);
            vec3 envSpec = mix(envSharp, envBroad, 0.32);

            // Subtle bounce from dark bench onto downward-facing chamfers & recesses
            float benchBounceMask = smoothstep(0.15, -0.45, R.y);
            vec3 benchBounce = vec3(0.045, 0.048, 0.054) * (1.0 + 0.35 * shKey);
            if (uLightMode == 1) {
                benchBounce = vec3(dot(benchBounce, vec3(0.2126, 0.7152, 0.0722)));
            }
            envSpec = mix(envSpec, benchBounce, benchBounceMask * 0.55);

            // Specular occlusion preserves crisp reflections while grounding deep bores
            float specAO = clamp(pow(ao, 0.85), 0.14, 1.0);
            lit += envSpec * F_env * specAO * 1.18;

            // Subtle oxide diffuse ambient lift (prevents any crushed black in deep quench pits)
            vec3 envDiff = sampleStudioEnv(mN, 0.95, uLightMode);
            lit += mat.diffuseTint * envDiff * ao * 0.55;

            col = lit;
        }
    }

    // Enforce pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Calibrated studio exposure + ACES filmic tone mapping (lumMax <= 241, 0% clipped)
    col *= 0.96;
    col = acesToneMap(col) * 0.88;
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
