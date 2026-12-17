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
// Noise & Hash Utilities
// -----------------------------------------------------------------------------

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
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
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm2Fast(vec2 p) {
    float v = 0.50 * vnoise2(p);
    p = mat2(0.80, -0.60, 0.60, 0.80) * p * 2.04 + vec2(13.7, 29.3);
    v += 0.25 * vnoise2(p);
    p = mat2(0.80, -0.60, 0.60, 0.80) * p * 2.04 + vec2(7.3, 19.1);
    v += 0.125 * vnoise2(p);
    return v;
}

// Voronoi returning (edge distance, cell id hash)
vec2 voronoiEdge(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    vec2 mg, mr;
    float md = 8.0;
    float id = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                id = hash12(n + g + vec2(41.3, 17.9));
            }
        }
    }
    md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            if (dot(mr - r, mr - r) > 0.0001) {
                md = min(md, dot(0.5 * (mr + r), normalize(r - mr)));
            }
        }
    }
    return vec2(md, id);
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylinderZ(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xy), p.z)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// Wall Decay Masks & Stratification Parameters
// -----------------------------------------------------------------------------

// Specimen dimensions: x in [-1.02, 1.02], y in [0.0, 2.04]
// Z layers (back to front):
//   Back wall / cavity:  z in [-0.36, -0.14]
//   Vertical studs:      z in [-0.26, -0.09]
//   Wooden lath strips:  z in [-0.09, -0.03]
//   Mortar keys:         z in [-0.12, -0.025]
//   Scratch coat:        z in [-0.03, +0.085]
//   Lime finish coat:    z in [+0.085, +0.118] + curled flakes up to +0.23

// Returns signed distance to the spalled decay window center:
// Negative = inside the spalled hole, Positive = outside (intact plaster)
float spallField(vec2 xy) {
    // Organic dual-lobe decay center around (0.04, 1.02)
    vec2 c1 = (xy - vec2(0.02, 1.04)) * vec2(0.88, 1.02);
    vec2 c2 = (xy - vec2(-0.22, 0.78)) * vec2(1.15, 0.92);
    vec2 c3 = (xy - vec2(0.28, 1.24)) * vec2(1.08, 1.10);

    float d1 = length(c1);
    float d2 = length(c2) + 0.12;
    float d3 = length(c3) + 0.14;
    float base = smin(d1, smin(d2, d3, 0.24), 0.26);

    // Organic fracture irregularity
    float nLow = fbm2Fast(xy * 2.1 + vec2(3.4, 7.1)) - 0.5;
    float nMid = fbm2Fast(xy * 5.6 + vec2(11.2, 2.7)) - 0.5;
    return base + nLow * 0.26 + nMid * 0.075;
}

// Signed distance to the LATH-EXPOSING hole (scratch coat broken away).
// Negative = scratch coat is gone (lath exposed), Positive = scratch coat present.
float maskScratchHole(vec2 xy) {
    float open = clamp(uOpen, 0.0, 1.0);
    float rLath = mix(0.36, 0.72, open);
    float jag = (vnoise2(xy * 11.5 + vec2(4.2, 9.1)) - 0.5) * 0.045;
    return spallField(xy) - rLath + jag;
}

// Signed distance to the FINISH-COAT hole (lime wash peeled/spalled away).
// Negative = lime finish coat is gone, Positive = lime finish coat present.
float maskFinishHole(vec2 xy) {
    float open = clamp(uOpen, 0.0, 1.0);
    float rFinish = mix(0.62, 0.92, open);
    // Slightly different fracture wobble so the scratch-coat terrace width varies organically
    float wobble = (fbm2Fast(xy * 3.4 + vec2(19.3, 5.8)) - 0.5) * 0.13;
    return spallField(xy) - rFinish + wobble;
}

// Flake cellular structure near the peeling rim
// Returns: x = flake curl height (0..1), y = crack distance, z = petal id
vec3 evalFlakePetal(vec2 xy, float dFinish) {
    vec2 vor = voronoiEdge(xy * 5.2 + vec2(1.7, 3.1));
    float cellId = vor.y;
    float edgeDist = vor.x;

    // Band width where lime coat delaminates and curls outward
    float bandW = mix(0.14, 0.28, cellId);
    // dFinish == 0 is the torn edge; dFinish > 0 goes into intact coat
    float u = clamp(1.0 - dFinish / bandW, 0.0, 1.0);
    // Smooth peel lift curve with per-petal intensity
    float peelAmp = mix(0.025, 0.115, smoothstep(0.15, 0.92, cellId));
    // Some petals broke off right at the lip
    float broken = step(0.14, cellId);
    float curl = peelAmp * broken * u * u * (0.65 + 0.35 * u);
    return vec3(curl, edgeDist, cellId);
}

// -----------------------------------------------------------------------------
// Component SDFs
// -----------------------------------------------------------------------------

// 1. Back wall backing & vertical timber studs
float sdBackAndStuds(vec3 p) {
    // Dark recessed plaster/masonry backing board
    float dBack = sdBox(p - vec3(0.0, 1.02, -0.26), vec3(1.00, 1.02, 0.10));

    // Three vertical timber studs behind the lath at x = -0.62, 0.0, +0.62
    float sx = abs(abs(p.x) - 0.62);
    float studX = min(sx, abs(p.x));
    vec3 ps = vec3(studX, p.y - 1.02, p.z + 0.145);
    float dStud = sdBox(ps, vec3(0.055, 1.01, 0.055));

    // Slight rough-sawn timber wobble
    dStud += (vnoise2(p.xy * vec2(8.0, 2.5)) - 0.5) * 0.004;
    return min(dBack, dStud);
}

// 2. Parallel horizontal split-wood lath strips + cut-iron nails
// Returns vec2(dLath, dNail)
vec2 sdLathAndNails(vec3 p) {
    // Wall horizontal bounds
    float pitch = 0.132;
    float yRel = p.y - 0.04;
    float rowId = floor(yRel / pitch);
    float yLocal = mod(yRel, pitch) - 0.5 * pitch;

    // Per-strip organic riven-wood variation
    float hRow = hash11(rowId * 13.7 + 1.9);
    float hRow2 = hash11(rowId * 29.3 + 5.1);

    // Slight undulating split-wood edge and warp along X
    float edgeWarp = (vnoise2(vec2(p.x * 3.8 + hRow * 10.0, rowId * 2.1)) - 0.5) * 0.007;
    float zWarp = (hRow2 - 0.5) * 0.008 + sin(p.x * 2.4 + hRow * 6.28) * 0.003;

    // Strip height ~0.096 leaving ~0.036 dark gap between laths
    float halfH = 0.048 + (hRow - 0.5) * 0.005;
    float halfT = 0.024;

    // Clip lath vertically to wall height [0.02, 2.02]
    vec3 pl = vec3(p.x, yLocal + edgeWarp, p.z + 0.062 + zWarp);
    float dStrip = sdRoundBox(pl, vec3(1.01, halfH, halfT), 0.004);

    // Subtle longitudinal wood grain grooves
    float grain = (vnoise2(vec2(p.x * 5.0, p.y * 55.0 + hRow * 7.0)) - 0.5) * 0.0022;
    dStrip += grain;

    // Bound vertically to specimen
    float dVertBound = max(0.02 - p.y, p.y - 2.02);
    dStrip = max(dStrip, dVertBound);

    // Cut-iron lath nails along the three vertical studs (x = -0.62, 0.0, +0.62)
    float nailX = p.x;
    if (abs(p.x - 0.62) < abs(nailX)) nailX = p.x - 0.62;
    if (abs(p.x + 0.62) < abs(nailX)) nailX = p.x + 0.62;
    float nailOffY = (hRow - 0.5) * 0.018;
    float nailOffX = (hRow2 - 0.5) * 0.016;
    vec3 pn = vec3(nailX - nailOffX, yLocal - nailOffY, p.z + 0.036 + zWarp);
    float dNail = sdCylinderZ(pn, 0.0115, 0.007);
    dNail = max(dNail, dVertBound);

    return vec2(dStrip, dNail);
}

// 3. Dusty mortar keys squeezed between horizontal lath strips
float sdMortarKeys(vec3 p) {
    float pitch = 0.132;
    float yRel = p.y - 0.04 + 0.5 * pitch; // centered in the GAP between laths
    float gapId = floor(yRel / pitch);
    float yGap = mod(yRel, pitch) - 0.5 * pitch;

    // Mortar keys break off unevenly inside the open window, thicker near scratch coat edge
    float dHole = maskScratchHole(p.xy);
    float keyNoise = fbm2Fast(vec2(p.x * 5.5 + gapId * 3.1, gapId * 7.3));

    // Keys exist where keyNoise is above threshold (higher survival near scratch coat rim)
    float survival = smoothstep(-0.35, 0.08, dHole) * 0.42 + 0.30;
    float presence = keyNoise - (1.0 - survival);

    // Squeezed tongue profile: narrow in Y, protruding backward into cavity (-0.11 to -0.025)
    float tongueHalfH = 0.015 + 0.007 * keyNoise;
    vec3 pk = vec3(p.x, yGap, p.z + 0.068);
    float dKey = sdBox(pk, vec3(0.99, tongueHalfH, 0.042));

    // Lumpy dried mortar texture
    float lump = (vnoise3(p * 26.0) - 0.5) * 0.010;
    dKey += lump;

    // Carve gaps where mortar keys fell away
    float dCarve = -presence * 0.14;
    dKey = max(dKey, dCarve);

    // Bound to specimen
    float dVertBound = max(0.04 - p.y, p.y - 2.00);
    return max(dKey, dVertBound);
}

// 4. Rough sandy brown horsehair scratch coat
float sdScratchCoat(vec3 p) {
    // Base slab covering the specimen front from z = -0.035 to +0.082
    float roughDisp = (fbm2Fast(p.xy * 6.5 + vec2(2.3, 8.1)) - 0.5) * 0.014
                    + (vnoise2(p.xy * 24.0) - 0.5) * 0.004;

    // Diagonal plasterer's keying scratches across the scratch coat surface
    float diag = sin((p.x * 0.85 + p.y * 0.52) * 72.0 + vnoise2(p.xy * 6.0) * 2.5);
    float scratchGroove = smoothstep(0.65, 1.0, diag) * 0.0038;

    float zFront = 0.082 + roughDisp - scratchGroove;
    float dSlab = sdBox(p - vec3(0.0, 1.02, 0.024), vec3(1.015, 1.02, 0.058));
    // Replace front face with displaced surface
    dSlab = max(dSlab, p.z - zFront);

    // Spalled hole exposing lath (with chunky stepped fracture edge)
    float dHole = maskScratchHole(p.xy);
    // Slight bevel/undercut along the broken edge
    float edgeBevel = (p.z - 0.03) * 0.35;
    float dCut = -(dHole + edgeBevel);

    // Chunky crumbles at the fracture rim
    float rimRough = (vnoise3(p * 18.0) - 0.5) * 0.014;
    return max(dSlab, dCut + rimRough);
}

// 5. Pale ochre-cream lime-wash finish coat + 3D curling delaminated flakes
float sdLimeFinishCoat(vec3 p) {
    float dFinish = maskFinishHole(p.xy);
    vec3 flake = evalFlakePetal(p.xy, dFinish);
    float curlZ = flake.x;
    float crackEdge = flake.y;
    float cellId = flake.z;

    // Subtle hand-troweled lime-wash undulation on intact surface
    float plasterWave = (fbm2Fast(p.xy * 2.4 + vec2(5.2, 1.9)) - 0.5) * 0.011;

    // Thin sheet center Z: sits on top of scratch coat (+0.098), lifting outward in curling flakes
    float zSheet = 0.098 + plasterWave + curlZ;
    float halfThick = 0.0125;

    // Conservative Lipschitz scaling for curved flake shell
    float slopeFactor = 1.0 + curlZ * 4.5;
    float dShell = (abs(p.z - zSheet) - halfThick) / sqrt(slopeFactor);

    // Radial fracture splits between adjacent curling petals near the rim
    float inPeelBand = smoothstep(0.24, 0.02, dFinish);
    float splitGap = (0.014 * inPeelBand) - crackEdge;

    // Outer torn edge with per-petal ragged offset
    float ragged = (vnoise2(p.xy * 18.0 + cellId * 5.0) - 0.5) * 0.018;
    float dEdge = -(dFinish + ragged);

    // Combine shell with torn rim and radial petal splits
    float dCoat = max(dShell, dEdge);
    dCoat = max(dCoat, splitGap * 0.55);

    // Clip to wall specimen XY bounds (slightly inset/chipped at top & sides)
    vec2 bXY = abs(p.xy - vec2(0.0, 1.02)) - vec2(1.018, 1.018);
    float dBoundXY = max(bXY.x, bXY.y);
    return max(dCoat, dBoundXY);
}

// 6. Fallen plaster flakes & mortar crumbs resting on the studio bench (y = 0)
float sdFallenDebris(vec3 p) {
    if (p.y > 0.12 || p.z < 0.08 || p.z > 0.65 || abs(p.x) > 1.05) {
        return 0.25;
    }
    float d = 1e5;

    // Curled fallen lime-wash flake #1 (left-center)
    vec3 q1 = p - vec3(-0.34, 0.014, 0.30);
    float a1 = 0.45;
    q1.xz = mat2(cos(a1), -sin(a1), sin(a1), cos(a1)) * q1.xz;
    float curl1 = 0.012 * clamp(q1.x * 5.0 + 0.5, 0.0, 1.0);
    float f1 = sdRoundBox(q1 - vec3(0.0, curl1, 0.0), vec3(0.075, 0.008, 0.052), 0.004);
    d = min(d, f1);

    // Fallen lime-wash flake #2 (right-center)
    vec3 q2 = p - vec3(0.26, 0.012, 0.36);
    float a2 = -0.65;
    q2.xz = mat2(cos(a2), -sin(a2), sin(a2), cos(a2)) * q2.xz;
    float f2 = sdRoundBox(q2, vec3(0.062, 0.007, 0.044), 0.004);
    d = min(d, f2);

    // Chunky sandy scratch-coat crumb #3
    vec3 q3 = p - vec3(-0.08, 0.022, 0.26);
    float f3 = sdRoundBox(q3, vec3(0.042, 0.020, 0.036), 0.010)
             + (vnoise3(q3 * 45.0) - 0.5) * 0.008;
    d = min(d, f3);

    // Small mortar rubble #4
    vec3 q4 = p - vec3(0.48, 0.016, 0.24);
    float f4 = sdRoundBox(q4, vec3(0.032, 0.015, 0.028), 0.008)
             + (vnoise3(q4 * 50.0) - 0.5) * 0.006;
    d = min(d, f4);

    // Small flake #5
    vec3 q5 = p - vec3(-0.56, 0.010, 0.22);
    float f5 = sdRoundBox(q5, vec3(0.045, 0.006, 0.032), 0.003);
    d = min(d, f5);

    // Small crumb #6
    vec3 q6 = p - vec3(0.08, 0.014, 0.42);
    float f6 = sdRoundBox(q6, vec3(0.026, 0.012, 0.022), 0.006)
             + (vnoise3(q6 * 55.0) - 0.5) * 0.005;
    d = min(d, f6);

    return max(d, -p.y);
}

// -----------------------------------------------------------------------------
// Master Hero & Scene SDFs
// -----------------------------------------------------------------------------

float mapHero(vec3 p) {
    // Fast bounding box early-out
    float dBound = sdBox(p - vec3(0.0, 1.02, 0.06), vec3(1.16, 1.06, 0.62));
    if (dBound > 0.08) return dBound;

    float dBack = sdBackAndStuds(p);
    vec2 lathNail = sdLathAndNails(p);
    float dKeys = sdMortarKeys(p);
    float dScratch = sdScratchCoat(p);
    float dLime = sdLimeFinishCoat(p);
    float dDebris = sdFallenDebris(p);

    float d = min(dBack, min(lathNail.x, lathNail.y));
    d = min(d, dKeys);
    d = min(d, dScratch);
    d = min(d, dLime);
    d = min(d, dDebris);
    return d;
}

float map(vec3 p) {
    float dBench = p.y;
    float dHero = mapHero(p);
    return min(dBench, dHero);
}

// Material ID lookup (called once at hit point)
// 1 = lime finish coat, 2 = horsehair scratch coat, 3 = split-wood lath,
// 4 = dusty mortar keys, 5 = rusted lath nails, 6 = back cavity/studs
int evalHeroMat(vec3 p) {
    float dBack = sdBackAndStuds(p);
    vec2 lathNail = sdLathAndNails(p);
    float dKeys = sdMortarKeys(p);
    float dScratch = sdScratchCoat(p);
    float dLime = sdLimeFinishCoat(p);
    float dDebris = sdFallenDebris(p);

    int matId = 6;
    float dMin = dBack;

    if (lathNail.x < dMin) { dMin = lathNail.x; matId = 3; }
    if (lathNail.y < dMin) { dMin = lathNail.y; matId = 5; }
    if (dKeys < dMin)      { dMin = dKeys;      matId = 4; }
    if (dScratch < dMin)   { dMin = dScratch;   matId = 2; }
    if (dLime < dMin)      { dMin = dLime;      matId = 1; }
    if (dDebris < dMin) {
        // Flakes #1, #2, #5 are lime-wash; crumbs #3, #4, #6 are scratch mortar
        matId = (p.y < 0.016 && (p.x < -0.18 || (p.x > 0.16 && p.x < 0.38))) ? 1 : 2;
    }
    return matId;
}

// -----------------------------------------------------------------------------
// Normals, AO, Soft Shadows (QA-Compliant)
// -----------------------------------------------------------------------------

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Rule (3): Clean hero-only soft shadow (no ph!), bias p+N*0.014, tMin=0.025, step max(h,0.015)
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.004 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.018 * float(i) * float(i) * 0.45 + 0.012;
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.35 * occ, 0.18, 1.0);
}

// -----------------------------------------------------------------------------
// Procedural Micro-Surface Details (Horsehair, Sand Grit, Craquelure, Wood)
// -----------------------------------------------------------------------------

// Procedural short curved horsehair strands embedded in scratch coat
float horsehairMask(vec2 uv) {
    float best = 0.0;
    for (int layer = 0; layer < 2; layer++) {
        float scale = (layer == 0) ? 26.0 : 42.0;
        vec2 p = uv * scale + vec2(float(layer) * 19.3, float(layer) * 7.1);
        vec2 i = floor(p);
        vec2 f = fract(p) - 0.5;
        float h = hash12(i + vec2(3.1, 9.7));
        if (h > 0.42) {
            float ang = h * 6.28318;
            vec2 cs = vec2(cos(ang), sin(ang));
            vec2 q = vec2(cs.x * f.x + cs.y * f.y, -cs.y * f.x + cs.x * f.y);
            // Gentle hair arc
            float curve = (hash12(i + vec2(17.4, 2.3)) - 0.5) * 0.55;
            q.y += curve * q.x * q.x * 2.8;
            float halfLen = 0.22 + 0.20 * hash12(i + vec2(5.5, 11.2));
            float dSeg = length(vec2(max(abs(q.x) - halfLen, 0.0), q.y));
            float strand = smoothstep(0.032, 0.008, dSeg);
            best = max(best, strand);
        }
    }
    return best;
}

// Micro-bump height function for crisp post-hit normal perturbation
float microHeight(vec3 p, int matId, bool isBench) {
    if (isBench) {
        return fbm2(p.xz * 7.5) * 0.003 + vnoise2(p.xz * 38.0) * 0.0012;
    }
    if (matId == 1) {
        // Lime-wash finish: chalky brush texture + fine craquelure hairline cracks
        float chalk = fbm2(p.xy * 18.0) * 0.0022 + vnoise2(p.xy * 75.0) * 0.0009;
        vec2 vor = voronoiEdge(p.xy * 11.0 + vec2(4.1, 2.7));
        float crack = smoothstep(0.035, 0.0, vor.x) * 0.0045;
        return chalk - crack;
    }
    if (matId == 2) {
        // Sandy horsehair scratch coat: coarse sand grains + keying scratches + hair fibers
        float sand = vnoise2(p.xy * 85.0) * 0.0042 + vnoise2(p.xy * 180.0) * 0.0022;
        float grit = fbm2(p.xy * 26.0) * 0.0048;
        float hair = horsehairMask(p.xy) * 0.0024;
        return sand + grit + hair;
    }
    if (matId == 3) {
        // Split-wood lath: anisotropic fibrous wood grain along X
        float grain = fbm2(vec2(p.x * 8.0, p.y * 85.0)) * 0.0055;
        float splinters = vnoise2(vec2(p.x * 22.0, p.y * 190.0)) * 0.0022;
        return grain + splinters;
    }
    if (matId == 4) {
        // Dusty mortar keys: crusty chalky lumps
        return fbm2(p.xy * 36.0) * 0.005 + vnoise2(p.xy * 95.0) * 0.0025;
    }
    if (matId == 5) {
        // Rusted iron nail head: pitted oxide crust
        return vnoise2(p.xy * 110.0) * 0.0025;
    }
    // Back cavity & timber studs
    return fbm2(vec2(p.x * 45.0, p.y * 9.0)) * 0.004;
}

vec3 perturbNormal(vec3 p, vec3 N, int matId, bool isBench) {
    float e = 0.0022;
    float h0 = microHeight(p, matId, isBench);
    vec3 t = normalize(abs(N.y) < 0.9 ? cross(N, vec3(0.0, 1.0, 0.0)) : cross(N, vec3(1.0, 0.0, 0.0)));
    vec3 b = cross(N, t);
    float ht = microHeight(p + t * e, matId, isBench);
    float hb = microHeight(p + b * e, matId, isBench);
    vec3 g = ((ht - h0) / e) * t + ((hb - h0) / e) * b;
    return normalize(N - g * 0.42);
}

// -----------------------------------------------------------------------------
// Studio Sky (Softboxes + Negative-Fill Flags) & Lighting Rig
// -----------------------------------------------------------------------------

vec3 studioSky(vec3 rd) {
    // Neutral-warm gallery studio gradient
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 baseSky = mix(vec3(0.11, 0.11, 0.12), vec3(0.24, 0.25, 0.27), pow(up, 0.8));

    if (uLightMode == 1) {
        baseSky = vec3(dot(baseSky, vec3(0.299, 0.587, 0.114)));
    }

    // Overhead diffused studio softbox
    float topBox = smoothstep(0.62, 0.92, rd.y) * smoothstep(0.55, 0.15, abs(rd.x));
    vec3 topCol = (uLightMode == 1) ? vec3(0.95) : vec3(0.98, 0.96, 0.93);

    // Key softbox (upper-left-front in hero, grazing left in mode 2, rear-right in mode 3)
    vec3 keyDir = normalize(vec3(-0.62, 0.56, 0.55));
    if (uLightMode == 2) keyDir = normalize(vec3(-0.92, 0.24, 0.30));
    if (uLightMode == 3) keyDir = normalize(vec3(0.55, 0.48, -0.68));
    float keyBox = smoothstep(0.76, 0.95, dot(rd, keyDir));
    vec3 keyCol = (uLightMode == 1) ? vec3(1.15) : vec3(1.22, 1.13, 1.00);

    // Cool-neutral fill softbox on opposite side
    vec3 fillDir = normalize(vec3(0.74, 0.34, 0.58));
    float fillBox = smoothstep(0.65, 0.90, dot(rd, fillDir));
    vec3 fillCol = (uLightMode == 1) ? vec3(0.55) : vec3(0.50, 0.56, 0.65);

    // Negative-fill studio flags (absorptive matte black panels for sculptural contrast)
    float negFlagR = smoothstep(0.72, 0.92, dot(rd, normalize(vec3(0.88, -0.08, -0.46))));
    float negFlagL = smoothstep(0.76, 0.94, dot(rd, normalize(vec3(-0.82, -0.15, -0.55))));
    float negMask = 1.0 - 0.65 * max(negFlagR, negFlagL);

    vec3 col = baseSky * negMask;
    col += topBox * topCol * 0.45;
    col += keyBox * keyCol * 0.85;
    col += fillBox * fillCol * 0.40;
    return col;
}

// PBR GGX Specular
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(3.14159265 * d * d, 0.0001);
}

float G_Smith(float NoV, float NoL, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 shadePBR(vec3 p, vec3 N, vec3 V, vec3 albedo, float rough, float metallic, float ao) {
    vec3 F0 = mix(vec3(0.035), albedo, metallic);
    float NoV = max(dot(N, V), 0.001);

    // Configure 3-point museum lighting per uLightMode
    vec3 L1, L2, L3;
    vec3 C1, C2, C3;

    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting
        L1 = normalize(vec3(-0.58, 0.56, 0.59));
        L2 = normalize(vec3(0.72, 0.36, 0.59));
        L3 = normalize(vec3(0.32, 0.62, -0.71));
        C1 = vec3(2.45);
        C2 = vec3(0.72);
        C3 = vec3(0.68);
    } else if (uLightMode == 2) {
        // Grazing raking light skimming across plaster relief & curled flakes
        L1 = normalize(vec3(-0.92, 0.24, 0.30));
        L2 = normalize(vec3(0.68, 0.42, 0.60));
        L3 = normalize(vec3(0.25, 0.68, -0.69));
        C1 = vec3(3.15, 2.88, 2.52);
        C2 = vec3(0.46, 0.52, 0.62);
        C3 = vec3(0.55, 0.58, 0.64);
    } else if (uLightMode == 3) {
        // Backlit / dramatic rim highlighting flake edges + soft museum front fill
        L1 = normalize(vec3(0.52, 0.46, -0.72));
        L2 = normalize(vec3(-0.56, 0.48, 0.67));
        L3 = normalize(vec3(0.48, 0.32, 0.82));
        C1 = vec3(2.85, 2.65, 2.38);
        C2 = vec3(0.95, 0.98, 1.05);
        C3 = vec3(0.68, 0.64, 0.58);
    } else {
        // Mode 0: Hero museum softbox studio
        L1 = normalize(vec3(-0.58, 0.56, 0.59));
        L2 = normalize(vec3(0.74, 0.36, 0.57));
        L3 = normalize(vec3(0.35, 0.58, -0.73));
        C1 = vec3(2.65, 2.48, 2.24);
        C2 = vec3(0.66, 0.74, 0.86);
        C3 = vec3(0.74, 0.70, 0.64);
    }

    vec3 Lo = vec3(0.0);

    // Key light with hero-only soft shadow (Rule 3: bias p + N * 0.014)
    {
        float NoL = max(dot(N, L1), 0.0);
        if (NoL > 0.0) {
            float sh = softShadow(p + N * 0.014, L1, 4.5, (uLightMode == 2) ? 14.0 : 10.0);
            vec3 H = normalize(V + L1);
            float NoH = max(dot(N, H), 0.0);
            float VoH = max(dot(V, H), 0.0);
            vec3 F = F_Schlick(VoH, F0);
            float D = D_GGX(NoH, rough);
            float G = G_Smith(NoV, NoL, rough);
            vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
            vec3 kD = (1.0 - F) * (1.0 - metallic);
            Lo += (kD * albedo / 3.14159265 + spec) * C1 * NoL * sh;
        }
    }

    // Fill light with gentle shadow
    {
        float NoL = max(dot(N, L2), 0.0);
        if (NoL > 0.0) {
            float sh = softShadow(p + N * 0.014, L2, 3.2, 6.0);
            vec3 H = normalize(V + L2);
            float NoH = max(dot(N, H), 0.0);
            float VoH = max(dot(V, H), 0.0);
            vec3 F = F_Schlick(VoH, F0);
            float D = D_GGX(NoH, rough);
            float G = G_Smith(NoV, NoL, rough);
            vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
            vec3 kD = (1.0 - F) * (1.0 - metallic);
            Lo += (kD * albedo / 3.14159265 + spec) * C2 * NoL * mix(0.35, 1.0, sh);
        }
    }

    // Rim light
    {
        float NoL = max(dot(N, L3), 0.0);
        if (NoL > 0.0) {
            vec3 H = normalize(V + L3);
            float NoH = max(dot(N, H), 0.0);
            float VoH = max(dot(V, H), 0.0);
            vec3 F = F_Schlick(VoH, F0);
            float D = D_GGX(NoH, rough);
            float G = G_Smith(NoV, NoL, rough);
            vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
            vec3 kD = (1.0 - F) * (1.0 - metallic);
            Lo += (kD * albedo / 3.14159265 + spec) * C3 * NoL * (0.45 + 0.55 * ao);
        }
    }

    // Studio IBL ambient diffuse + specular
    vec3 R = reflect(-V, N);
    vec3 envDiff = studioSky(N) * 0.55 + studioSky(vec3(0.0, 1.0, 0.0)) * 0.25;
    vec3 envSpec = studioSky(R);
    vec3 Fenv = F_Schlick(NoV, F0);
    vec3 kDenv = (1.0 - Fenv) * (1.0 - metallic);

    vec3 ambient = (kDenv * albedo * envDiff * 1.15 + Fenv * envSpec * (1.0 - rough * 0.75) * 0.55) * ao;

    // Gentle museum bounce floor so deep lath gaps retain detail (never crush to 0)
    ambient += albedo * (uLightMode == 1 ? vec3(0.045) : vec3(0.048, 0.045, 0.041)) * (0.4 + 0.6 * ao);

    return Lo + ambient;
}

// -----------------------------------------------------------------------------
// Material Evaluation
// -----------------------------------------------------------------------------

void getMaterial(vec3 p, vec3 N, int matId, bool isBench, out vec3 albedo, out float rough, out float metallic) {
    metallic = 0.0;

    if (isBench) {
        // Matte architectural dark-warm limestone studio bench
        float n1 = fbm2(p.xz * 2.4 + vec2(3.1, 7.4));
        float n2 = fbm2(p.xz * 12.0);
        albedo = mix(vec3(0.145, 0.140, 0.134), vec3(0.195, 0.188, 0.178), n1 * 0.7 + n2 * 0.3);

        // Fine fallen lime-plaster dust halo resting on the bench in front of the wall
        float dustDist = length(vec2(p.x * 0.72, (p.z - 0.14) * 1.65));
        float dustMask = smoothstep(0.88, 0.16, dustDist) * (0.45 + 0.55 * fbm2(p.xz * 6.5));
        albedo = mix(albedo, vec3(0.42, 0.39, 0.34), dustMask * 0.42);
        rough = mix(0.76, 0.92, dustMask);
        return;
    }

    if (matId == 1) {
        // Pale ochre-cream lime-wash finish coat & curling flakes
        float mottle = fbm2(p.xy * 3.2 + vec2(1.4, 6.2));
        float fine = fbm2(p.xy * 15.0);
        float streak = fbm2(vec2(p.x * 6.5, p.y * 1.3 + 4.0));

        // Base pale ochre-cream palette
        vec3 cream = vec3(0.76, 0.70, 0.57);
        vec3 ochre = vec3(0.66, 0.56, 0.40);
        vec3 chalk = vec3(0.83, 0.79, 0.70);

        albedo = mix(ochre, cream, smoothstep(0.22, 0.78, mottle));
        // Subtle vertical damp ochre water-stains near top and bottom
        float damp = smoothstep(0.45, 0.85, streak) * (smoothstep(1.3, 2.0, p.y) * 0.45 + smoothstep(0.55, 0.0, p.y) * 0.55);
        albedo = mix(albedo, vec3(0.52, 0.43, 0.30), damp * 0.42);
        // Chalky lime efflorescence patches
        albedo = mix(albedo, chalk, smoothstep(0.60, 0.88, fine) * 0.32);

        // Hairline craquelure darkening
        vec2 vor = voronoiEdge(p.xy * 11.0 + vec2(4.1, 2.7));
        float crack = smoothstep(0.028, 0.002, vor.x);
        albedo = mix(albedo, vec3(0.32, 0.27, 0.20), crack * 0.55);

        // Exposed broken cross-section / underside of curled flakes is paler raw lime putty
        float backFace = smoothstep(0.25, -0.35, N.z);
        albedo = mix(albedo, vec3(0.68, 0.64, 0.56), backFace * 0.55);

        // Subtle darkening right at the torn lip
        float dFin = maskFinishHole(p.xy);
        float lipShade = smoothstep(0.06, 0.0, dFin);
        albedo *= mix(1.0, 0.86, lipShade);

        rough = mix(0.80, 0.93, fine * 0.5 + backFace * 0.5);
        return;
    }

    if (matId == 2) {
        // Rough sandy brown horsehair scratch coat
        float macro = fbm2(p.xy * 4.8 + vec2(7.2, 2.1));
        float sand = vnoise2(p.xy * 88.0);
        float pebble = smoothstep(0.76, 0.95, vnoise2(p.xy * 120.0 + vec2(12.3, 4.7)));

        vec3 darkMortar = vec3(0.30, 0.23, 0.16);
        vec3 sandyBrown = vec3(0.45, 0.35, 0.24);
        vec3 paleGrit   = vec3(0.62, 0.54, 0.42);

        albedo = mix(darkMortar, sandyBrown, smoothstep(0.2, 0.8, macro));
        albedo = mix(albedo, paleGrit, pebble * 0.45 + sand * 0.14);

        // Plasterer's diagonal scratch-keying shadow lines
        float diag = sin((p.x * 0.85 + p.y * 0.52) * 72.0 + vnoise2(p.xy * 6.0) * 2.5);
        float groove = smoothstep(0.62, 1.0, diag);
        albedo *= mix(1.0, 0.78, groove);

        // Embedded short curved horsehair strands (dark espresso & warm amber-brown fibers)
        float hair = horsehairMask(p.xy);
        vec3 hairCol = mix(vec3(0.11, 0.08, 0.06), vec3(0.24, 0.16, 0.10), hash12(floor(p.xy * 30.0)));
        albedo = mix(albedo, hairCol, hair * 0.82);

        // Dusty lime residue near the peeling finish-coat rim
        float dFin = maskFinishHole(p.xy);
        float limeDust = smoothstep(-0.18, 0.02, dFin) * (0.4 + 0.6 * macro);
        albedo = mix(albedo, vec3(0.58, 0.53, 0.44), limeDust * 0.28);

        rough = 0.92;
        return;
    }

    if (matId == 3) {
        // Parallel horizontal split-wood lath strips
        float pitch = 0.132;
        float rowId = floor((p.y - 0.04) / pitch);
        float yLocal = mod(p.y - 0.04, pitch) - 0.5 * pitch;
        float hRow = hash11(rowId * 17.3 + 2.1);

        // Longitudinal split-wood grain along X
        float grain = fbm2(vec2(p.x * 6.5 + hRow * 9.0, p.y * 65.0));
        float rings = sin(p.y * 140.0 + fbm2(vec2(p.x * 4.0, p.y * 18.0)) * 7.0) * 0.5 + 0.5;

        vec3 woodDark = vec3(0.19, 0.13, 0.08);
        vec3 woodMid  = vec3(0.31, 0.22, 0.14);
        vec3 woodWarm = vec3(0.38, 0.28, 0.18);

        albedo = mix(woodDark, mix(woodMid, woodWarm, hRow), grain * 0.65 + rings * 0.35);

        // Century-old dusty lime-plaster staining & ghosts across the lath face
        float limeGhost = smoothstep(0.38, 0.78, fbm2(p.xy * 9.5 + vec2(3.3, 8.2)));
        float edgeDust = smoothstep(0.025, 0.046, abs(yLocal));
        albedo = mix(albedo, vec3(0.52, 0.47, 0.39), clamp(limeGhost * 0.42 + edgeDust * 0.28, 0.0, 0.55));

        rough = mix(0.82, 0.94, limeGhost);
        return;
    }

    if (matId == 4) {
        // Dusty mortar keys squeezed between lath strips
        float n = fbm2(p.xy * 22.0 + vec2(5.1, 1.8));
        albedo = mix(vec3(0.42, 0.38, 0.32), vec3(0.58, 0.53, 0.45), n);
        rough = 0.94;
        return;
    }

    if (matId == 5) {
        // Rusted cut-iron lath nails
        float rust = fbm2(p.xy * 75.0);
        albedo = mix(vec3(0.12, 0.10, 0.09), vec3(0.30, 0.15, 0.08), rust);
        rough = mix(0.52, 0.78, rust);
        metallic = mix(0.55, 0.15, rust);
        return;
    }

    // Material 6: Recessed back wall cavity & rough vertical timber studs
    float studGrain = fbm2(vec2(p.x * 42.0, p.y * 5.0));
    float isStud = step(p.z, -0.085) * step(-0.205, p.z);
    vec3 cavCol = mix(vec3(0.11, 0.095, 0.082), vec3(0.16, 0.135, 0.115), studGrain);
    vec3 studCol = mix(vec3(0.16, 0.12, 0.085), vec3(0.24, 0.18, 0.13), studGrain);
    albedo = mix(cavCol, studCol, isStud);
    rough = 0.92;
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
// Camera & Main Raymarch
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera framing: uCamMode 0 = museum 3/4 hero, 1 = ~2.5x macro on peeling triple-junction
    vec3 ro, ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on the dramatic triple-junction:
        // curling lime-wash flakes -> sandy horsehair scratch coat -> split-wood lath + nail + mortar keys
        float open = clamp(uOpen, 0.0, 1.0);
        ta = vec3(-0.34 - open * 0.18, 1.08 + open * 0.06, 0.05);
        ro = ta + vec3(0.44, 0.16, 1.48);
        focal = 2.35;
    } else {
        // Hero 3/4 museum studio view, wall grounded squarely on bench
        ta = vec3(0.02, 1.00, 0.02);
        ro = vec3(1.12, 1.18, 3.65);
        focal = 1.62;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d * 0.85;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        // Rule (2): Bench identification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);
        int matId = isBench ? 0 : evalHeroMat(p);

        vec3 N = calcNormal(p);
        vec3 Nmicro = perturbNormal(p, N, matId, isBench);
        vec3 V = -rd;

        vec3 albedo;
        float rough, metallic;
        getMaterial(p, N, matId, isBench, albedo, rough, metallic);

        if (uLightMode == 1) {
            float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
            albedo = vec3(lum);
        }

        float ao = calcAO(p, N);
        col = shadePBR(p, Nmicro, V, albedo, rough, metallic, ao);

        // Subtle studio cyclorama distance fade on the far bench
        if (isBench) {
            float fog = smoothstep(5.5, 13.5, t);
            col = mix(col, studioSky(rd) * 0.65, fog);
        }
    } else {
        // Soft studio backdrop cyclorama
        vec3 sky = studioSky(rd);
        float vig = smoothstep(1.15, 0.15, length(uv));
        col = sky * mix(0.55, 0.82, vig);
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero lum 12-245, 0% black/clipped)
    col *= 1.05;
    col = acesToneMap(col);

    // Subtle studio vignette
    col *= mix(1.0, 0.90, smoothstep(0.45, 1.35, length(uv)));

    // sRGB gamma
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
