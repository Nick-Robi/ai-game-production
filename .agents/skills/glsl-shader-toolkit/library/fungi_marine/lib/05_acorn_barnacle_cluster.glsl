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
// Constants & Material IDs
// -----------------------------------------------------------------------------
const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const float MAT_BENCH     = 0.0;
const float MAT_BASALT    = 1.0;
const float MAT_SHELL     = 2.0;
const float MAT_OPERCULUM = 3.0;
const float MAT_CIRRI     = 4.0;

// -----------------------------------------------------------------------------
// Math & Procedural Noise Utilities
// -----------------------------------------------------------------------------
float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise3(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);

    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = rot * p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

float fbm2(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 2; i++) {
        v += a * noise3(p);
        p = p * 2.07 + vec3(7.3, 13.1, 5.7);
        a *= 0.5;
    }
    return v;
}

// Ridged multifractal for angular fractured basalt rock
float ridgedBasalt(vec3 p) {
    float v = 0.0;
    float a = 0.55;
    for (int i = 0; i < 3; i++) {
        float n = 1.0 - abs(noise3(p) * 2.0 - 1.0);
        v += a * n * n;
        p = p * 2.15 + vec3(11.4, 5.9, 19.2);
        a *= 0.48;
    }
    return v;
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

mat3 basisFromUp(vec3 up, float yaw) {
    vec3 w = normalize(up);
    vec3 ref = (abs(w.y) < 0.99) ? vec3(0.0, 1.0, 0.0) : vec3(0.0, 0.0, 1.0);
    vec3 u = normalize(cross(ref, w));
    vec3 v = cross(w, u);
    float c = cos(yaw);
    float s = sin(yaw);
    vec3 u2 = u * c + v * s;
    vec3 v2 = -u * s + v * c;
    return mat3(u2, w, v2);
}

vec2 sdSegmentT(vec3 p, vec3 a, vec3 b) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return vec2(length(pa - ba * h), h);
}

// -----------------------------------------------------------------------------
// Coastal Basalt Rock Specimen SDF + Exact Surface Anchor Height/Normal
// -----------------------------------------------------------------------------
const vec3 ROCK_CENTER = vec3(0.0, 0.04, 0.02);
const vec3 ROCK_RAD    = vec3(1.12, 0.56, 0.88);
const float ROCK_ROT   = 0.14;

// Exact analytical top height of the un-displaced basalt dome at world (x, z)
float rockBaseHeight(vec2 xz) {
    vec2 q = rot2(ROCK_ROT) * (xz - ROCK_CENTER.xz);
    vec2 r = q / ROCK_RAD.xz;
    float d2 = dot(r, r);
    if (d2 >= 0.98) return 0.04;
    return ROCK_CENTER.y + ROCK_RAD.y * sqrt(max(1.0 - d2, 0.0));
}

// Exact outward surface normal of the basalt dome at world (x, z)
vec3 rockBaseNormal(vec2 xz) {
    vec2 q = rot2(ROCK_ROT) * (xz - ROCK_CENTER.xz);
    float y = rockBaseHeight(xz) - ROCK_CENTER.y;
    vec3 nLocal = vec3(
        q.x / (ROCK_RAD.x * ROCK_RAD.x),
        max(y, 0.05) / (ROCK_RAD.y * ROCK_RAD.y),
        q.y / (ROCK_RAD.z * ROCK_RAD.z)
    );
    nLocal.xz = rot2(-ROCK_ROT) * nLocal.xz;
    return normalize(nLocal);
}

// Rock fracture displacement (used in both SDF and barnacle anchor placement)
float rockFractureDisp(vec3 p) {
    float ridge = ridgedBasalt(p * 2.4 + vec3(2.3, 0.8, 4.1));
    float ledge = (fbm2(p * 4.8 + vec3(7.1, 3.4, 1.7)) - 0.5);
    float micro = (noise3(p * 12.5 + vec3(1.2, 6.4, 2.8)) - 0.5);
    // Slightly calmer relief on the upper crown, craggier angular fractures on the flanks
    float flankWeight = mix(0.62, 1.15, smoothstep(0.55, 0.15, p.y));
    return ((ridge - 0.52) * 0.055 + ledge * 0.028 + micro * 0.008) * flankWeight;
}

// Exact rock anchor point at world (x, z) so every barnacle sits solidly on the surface
vec3 rockAnchor(vec2 xz) {
    float y0 = rockBaseHeight(xz);
    vec3 p0 = vec3(xz.x, y0, xz.y);
    float disp = rockFractureDisp(p0);
    // Subtract disp (positive disp pushes SDF inward -> lowers surface) and sink 0.018 for tight cement collar
    return vec3(xz.x, max(y0 - disp - 0.018, 0.06), xz.y);
}

float sdBasaltRock(vec3 p) {
    float b = length(p - vec3(0.0, 0.28, 0.02)) - 1.48;
    if (b > 0.35) return b;

    vec3 q = p - ROCK_CENTER;
    q.xz = rot2(ROCK_ROT) * q.xz;

    // Anisotropic ellipsoid base matching rockBaseHeight() exactly
    float k0 = length(q / ROCK_RAD);
    float k1 = length(q / (ROCK_RAD * ROCK_RAD));
    float d = k0 * (k0 - 1.0) / max(k1, 1e-4);

    // Subtle angular coastal basalt flank cleavage planes (only outside the barnacle crown)
    float f1 = dot(q, normalize(vec3( 0.86,  0.34,  0.38))) - 0.96;
    float f2 = dot(q, normalize(vec3(-0.88,  0.32,  0.35))) - 0.96;
    float f3 = dot(q, normalize(vec3( 0.14,  0.36, -0.92))) - 0.78;
    float f4 = dot(q, normalize(vec3(-0.28,  0.34,  0.90))) - 0.82;

    d = smax(d, f1, 0.12);
    d = smax(d, f2, 0.12);
    d = smax(d, f3, 0.12);
    d = smax(d, f4, 0.14);

    // Natural rocky fbm/ridged fracture relief (no pill-shaped pits)
    d += rockFractureDisp(p);

    // Flat grounded base resting solidly on studio bench y = 0
    float baseCut = -p.y + 0.002;
    d = smax(d, baseCut, 0.030);

    return d * 0.82;
}

// -----------------------------------------------------------------------------
// Single Acorn Barnacle (Semibalanus) SDF
// Returns vec3(dist, matId, aux)
// -----------------------------------------------------------------------------
vec3 sdBarnacle(
    vec3 pWorld,
    vec2 xzPos,
    float yaw,
    float R,
    float H,
    float seed,
    bool hasCirri
) {
    vec3 center = rockAnchor(xzPos);
    vec3 upDir  = rockBaseNormal(xzPos);

    float openAmt = clamp(uOpen, 0.0, 1.0);
    float maxReach = max(R * 1.28, H * (1.25 + 0.75 * openAmt));
    float bDist = length(pWorld - (center + upDir * (H * 0.48))) - maxReach;
    if (bDist > 0.10) {
        return vec3(bDist, MAT_SHELL, 0.0);
    }

    mat3 M = basisFromUp(upDir, yaw);
    vec3 q = transpose(M) * (pWorld - center);

    // Slight organic oval footprint
    vec3 qs = vec3(q.x * 1.05, q.y, q.z * 0.95);
    float r = length(qs.xz);
    float ang = atan(qs.z, qs.x);
    float yNorm = clamp(q.y / max(H, 1e-4), -0.35, 1.25);

    // -------------------------------------------------------------------------
    // 1. Calcareous Volcano-Shaped Parietal Shell Wall (6 overlapping plates)
    // -------------------------------------------------------------------------
    float plateAng = ang + 0.07 * sin(ang * 2.0 + seed * 5.0);
    float platePhase = fract(plateAng / (TAU / 6.0) + 0.5);
    float seamDist = min(platePhase, 1.0 - platePhase);
    float sutureGroove = smoothstep(0.09, 0.0, seamDist);
    float plateStep = (platePhase - 0.5) * 0.032;

    // Longitudinal calcareous fluting ribs
    float flute = sin(plateAng * 18.0 + sin(plateAng * 6.0) * 0.65 + seed * 3.1) * 0.5
                + sin(plateAng * 30.0 - seed * 4.7) * 0.25;
    float fluteEnv = mix(1.0, 0.48, clamp(yNorm, 0.0, 1.0));

    // Horizontal calcareous growth rings (striae)
    float striae = sin(yNorm * 28.0 + sin(ang * 6.0) * 1.1 + seed * 9.0) * 0.5 + 0.5;
    float striaeDisp = (striae - 0.5) * 0.013 * R;

    // Volcano outer taper: flared base, convex mid-wall, tapered crater lip
    float baseFlare = exp(-max(yNorm, 0.0) * 4.2) * 0.16 * R;
    float rOuter = mix(R * 1.00, R * 0.49, smoothstep(-0.08, 1.0, yNorm))
                 + sin(clamp(yNorm, 0.0, 1.0) * PI) * 0.05 * R
                 + baseFlare
                 + R * (flute * 0.048 * fluteEnv + plateStep - sutureGroove * 0.052)
                 + striaeDisp;

    // Diamond-oval interior aperture cavity
    float diamondMod = 0.075 * cos(2.0 * ang) - 0.03 * cos(4.0 * ang);
    float rInner = mix(R * 0.26, R * 0.37, smoothstep(0.25, 1.0, yNorm)) * (1.0 + diamondMod);

    float rimHeight = H * (1.0 + 0.055 * cos(2.0 * ang + seed) + 0.028 * sin(6.0 * ang) - 0.035 * sutureGroove);

    float dOuter = r - rOuter;
    float dTop   = q.y - rimHeight;
    float dBot   = -q.y - H * 0.26;

    float dWall = smax(dOuter, dTop, 0.032 * R);
    dWall = max(dWall, dBot);

    float cavityFloor = H * 0.30 - q.y;
    float dCavity = smax(rInner - r, cavityFloor, 0.032 * R);
    float dShell = smax(dWall, dCavity, 0.020 * R);

    float microRough = (noise3(q * (26.0 / max(R, 0.08)) + seed * 13.0) - 0.5) * 0.007 * R;
    dShell += microRough;

    float dBest = dShell;
    float matBest = MAT_SHELL;
    float auxBest = clamp(sutureGroove * 0.65 + (1.0 - striae) * 0.25, 0.0, 1.0);

    // -------------------------------------------------------------------------
    // 2. Recessed Hinged Diamond-Shaped Opercular Valves (Scuta & Terga)
    // -------------------------------------------------------------------------
    if (r < R * 0.62 && q.y > H * 0.25 && q.y < H * 1.45) {
        vec3 qo = q;
        qo.x = abs(qo.x);

        float hingeX = R * 0.32;
        float hingeY = H * 0.72;

        vec3 qh = qo - vec3(hingeX, hingeY, 0.0);
        float openAngle = openAmt * 1.02; // valves part cleanly outward
        qh.xy = rot2(-openAngle) * qh.xy;
        vec3 qv = qh + vec3(hingeX, hingeY, 0.0);

        float valveLenZ  = R * 0.37;
        float valveHalfW = R * 0.33;
        float slitGap    = mix(0.006 * R, 0.016 * R, openAmt);

        float zFrac = abs(qv.z) / max(valveLenZ, 1e-4);
        float maxW  = valveHalfW * max(1.0 - zFrac * 0.94, 0.02);

        float archY = hingeY + 0.065 * H * (1.0 - clamp(qv.x / max(valveHalfW, 1e-4), 0.0, 1.0))
                             * (1.0 - 0.55 * zFrac * zFrac);
        float transSuture = exp(-pow((qv.z + 0.06 * R) / (0.028 * R), 2.0));
        float growthRidge = sin(qv.x * (55.0 / max(R, 0.08)) + abs(qv.z) * (25.0 / max(R, 0.08))) * 0.004 * R;

        float dx = max(slitGap - qv.x, qv.x - maxW);
        float dz = abs(qv.z) - valveLenZ;
        float dy = abs(qv.y - (archY - 0.014 * R * transSuture + growthRidge)) - (0.042 * H);

        float dValve = smax(max(dx, dz), dy, 0.015 * R);
        dValve = max(dValve, r - (rInner + 0.045 * R));

        if (dValve < dBest) {
            dBest = dValve;
            matBest = MAT_OPERCULUM;
            auxBest = clamp(transSuture * 0.7 + (1.0 - clamp((qv.x - slitGap) / (0.07 * R), 0.0, 1.0)) * 0.5, 0.0, 1.0);
        }
    }

    // -------------------------------------------------------------------------
    // 3. Delicate Curved Feathery Cirri Emerging Strictly from Aperture (uOpen)
    // -------------------------------------------------------------------------
    if (hasCirri && openAmt > 0.02 && r < R * 1.25 && q.y > H * 0.52 && q.y < H * (1.10 + 1.05 * openAmt)) {
        float sweepPhase = uTime * 1.8 + seed * 6.283;
        float sweep = sin(sweepPhase) * 0.12 * openAmt;
        float extend = smoothstep(0.02, 1.0, openAmt);

        float dCirri = 1e5;
        float cirriAux = 0.0;

        // 5 gracefully arching biramous cirri sweeping outward in a curved plankton-net basket
        for (int i = 0; i < 5; i++) {
            float fi = float(i) - 2.0; // -2 .. +2
            float fanAng = fi * 0.34;
            float lenScale = (1.0 - 0.06 * abs(fi)) * extend;

            // Graceful outward-arching C-curve: starts inside the parted opercular slit,
            // rises out of the aperture, arcs smoothly outward and curls downward at the feathery tip
            float archH   = H * (0.28 + 0.72 * lenScale);
            float outRad  = R * (0.38 + 0.54 * lenScale + sweep * 0.35);

            // Direction vector of this cirrus in the XZ plane (fanning forward & outward)
            vec2 dirXZ = vec2(sin(fanAng), cos(fanAng));

            // 5 points along a smooth quadratic-like arching curve (4 segments joined via smin)
            vec3 p0 = vec3(fi * R * 0.032, H * 0.62, -R * 0.04);
            vec3 p1 = vec3(dirXZ.x * outRad * 0.24, H * 0.62 + archH * 0.56, dirXZ.y * outRad * 0.22);
            vec3 p2 = vec3(dirXZ.x * outRad * 0.60, H * 0.62 + archH * 0.96, dirXZ.y * outRad * 0.58);
            vec3 p3 = vec3(dirXZ.x * outRad * 0.92, H * 0.62 + archH * 0.90, dirXZ.y * outRad * 0.90);
            vec3 p4 = vec3(dirXZ.x * outRad * 1.12, H * 0.62 + archH * 0.64 - sweep * 0.10 * H, dirXZ.y * outRad * 1.12);

            vec2 s0 = sdSegmentT(q, p0, p1);
            vec2 s1 = sdSegmentT(q, p1, p2);
            vec2 s2 = sdSegmentT(q, p2, p3);
            vec2 s3 = sdSegmentT(q, p3, p4);

            float t0 = s0.y * 0.25;
            float t1 = 0.25 + s1.y * 0.25;
            float t2 = 0.50 + s2.y * 0.25;
            float t3 = 0.75 + s3.y * 0.25;

            // Tapered slender chitinous stem
            float r0 = mix(0.032, 0.024, s0.y) * R;
            float r1 = mix(0.024, 0.018, s1.y) * R;
            float r2 = mix(0.018, 0.012, s2.y) * R;
            float r3 = mix(0.012, 0.005, s3.y) * R;

            float dc0 = s0.x - r0;
            float dc1 = s1.x - r1;
            float dc2 = s2.x - r2;
            float dc3 = s3.x - r3;

            // Smooth-min join between consecutive segments eliminates any kink
            float kJoin = 0.010 * R;
            float dc = smin(smin(dc0, dc1, kJoin), smin(dc2, dc3, kJoin), kJoin);

            // Track parameter t along the closest segment for feathery setae & banding
            float tHit = t0;
            float dMinRaw = dc0;
            if (dc1 < dMinRaw) { dMinRaw = dc1; tHit = t1; }
            if (dc2 < dMinRaw) { dMinRaw = dc2; tHit = t2; }
            if (dc3 < dMinRaw) { dMinRaw = dc3; tHit = t3; }

            // Fine feathery setae comb along the outer 80% of the curved cirrus
            float setaeWave = abs(sin(tHit * 64.0));
            float dFeathered = dc - 0.0065 * R * setaeWave * smoothstep(0.18, 0.85, tHit);

            if (dFeathered < dCirri) {
                dCirri = dFeathered;
                cirriAux = tHit;
            }
        }

        if (dCirri < dBest) {
            dBest = dCirri;
            matBest = MAT_CIRRI;
            auxBest = cirriAux;
        }
    }

    return vec3(dBest * 0.85, matBest, auxBest);
}

// -----------------------------------------------------------------------------
// Full Colony + Basalt Rock Specimen SDF
// Returns vec3(dist, matId, aux)
// -----------------------------------------------------------------------------
vec3 mapHeroFull(vec3 p) {
    float dRock = sdBasaltRock(p);
    vec3 res = vec3(dRock, MAT_BASALT, 0.0);

    // Quick reject for barnacle colony volume
    if (length(p - vec3(0.0, 0.52, 0.06)) > 1.48) {
        return res;
    }

    float dColony = 1e5;
    float matColony = MAT_SHELL;
    float auxColony = 0.0;

    // 18 tightly crowded, abutting Semibalanus acorn barnacles anchored directly
    // onto the rock surface via rockAnchor(xz) — zero buried shells!
    vec3 b;

    // --- Central Summit Cluster (Focal Hero & Macro Center) ---
    // (0) Primary Hero Summit Barnacle
    b = sdBarnacle(p, vec2(-0.04,  0.08),  0.15, 0.245, 0.230, 1.13, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (1) Tightly abutting right-rear neighbor
    b = sdBarnacle(p, vec2( 0.27, -0.02), -0.58, 0.220, 0.210, 2.41, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (2) Tightly abutting left-flank large specimen
    b = sdBarnacle(p, vec2(-0.34,  0.02),  0.76, 0.215, 0.200, 3.77, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (3) Front-right crowded member (visible in macro!)
    b = sdBarnacle(p, vec2( 0.22,  0.30), -0.22, 0.195, 0.185, 4.92, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (4) Front-left crowded member (visible in macro!)
    b = sdBarnacle(p, vec2(-0.24,  0.32),  0.48, 0.185, 0.175, 5.63, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (5) Rear-center crown specimen
    b = sdBarnacle(p, vec2(-0.02, -0.24),  1.35, 0.205, 0.195, 6.29, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (6) Front-center apron specimen
    b = sdBarnacle(p, vec2( 0.00,  0.48), -0.08, 0.175, 0.165, 7.18, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // --- Interstitial Juveniles Crowding the Summit ---
    // (7) Juvenile wedged between (0), (1), and (3)
    b = sdBarnacle(p, vec2( 0.14,  0.16),  0.74, 0.112, 0.108, 12.6, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (8) Juvenile wedged between (0), (2), and (4)
    b = sdBarnacle(p, vec2(-0.20,  0.17), -0.95, 0.108, 0.102, 13.8, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (9) Juvenile tucked at front of Hero (0)
    b = sdBarnacle(p, vec2(-0.02,  0.30),  0.38, 0.115, 0.110, 16.4, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // --- Mid & Outer Flank Colony Expansion ---
    // (10) Right shoulder
    b = sdBarnacle(p, vec2( 0.52,  0.12), -0.95, 0.190, 0.175, 8.44, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (11) Left shoulder
    b = sdBarnacle(p, vec2(-0.56,  0.14),  1.05, 0.185, 0.170, 9.31, true);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (12) Rear-left crown
    b = sdBarnacle(p, vec2(-0.34, -0.26),  1.95, 0.175, 0.165, 10.5, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (13) Rear-right crown
    b = sdBarnacle(p, vec2( 0.32, -0.28), -1.70, 0.170, 0.160, 11.2, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (14) Lower front-right cluster
    b = sdBarnacle(p, vec2( 0.42,  0.36),  0.32, 0.150, 0.140, 14.9, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (15) Lower front-left cluster
    b = sdBarnacle(p, vec2(-0.44,  0.38), -0.42, 0.145, 0.135, 15.7, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (16) Far-right mid recruit
    b = sdBarnacle(p, vec2( 0.68, -0.08), -1.30, 0.145, 0.135, 17.3, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // (17) Far-left mid recruit
    b = sdBarnacle(p, vec2(-0.72, -0.06),  1.45, 0.140, 0.130, 18.9, false);
    if (b.x < dColony) { dColony = b.x; matColony = b.y; auxColony = b.z; }

    // Crisp calcareous cement union with basalt rock
    float dUnion = smin(dRock, dColony, 0.011);
    float creviceProx = clamp(1.0 - abs(dRock - dColony) * 14.0, 0.0, 1.0);

    if (dColony < dRock + 0.002) {
        res = vec3(dUnion, matColony, (matColony == MAT_SHELL) ? mix(auxColony, 1.0, creviceProx * 0.62) : auxColony);
    } else {
        res = vec3(dUnion, MAT_BASALT, creviceProx);
    }

    return res;
}

float mapHero(vec3 p) {
    return mapHeroFull(p).x;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule #1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float h = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Rule #3: no ph!)
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (res < 0.005 || t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Multi-Scale Ambient Occlusion (Hero + Bench)
// -----------------------------------------------------------------------------
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.014 + 0.045 * float(i * i) / 25.0;
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.16, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky Dome with Softboxes + Negative-Fill Flags (Zero-Bug Rule #4)
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    float y = clamp(rd.y, -1.0, 1.0);

    vec3 lowCol  = vec3(0.09, 0.10, 0.115);
    vec3 midCol  = vec3(0.19, 0.21, 0.235);
    vec3 highCol = vec3(0.32, 0.34, 0.37);

    if (lightMode == 1) {
        lowCol  = vec3(0.10);
        midCol  = vec3(0.21);
        highCol = vec3(0.34);
    } else if (lightMode == 2) {
        lowCol  = vec3(0.07, 0.08, 0.095);
        midCol  = vec3(0.14, 0.155, 0.175);
        highCol = vec3(0.22, 0.24, 0.27);
    } else if (lightMode == 3) {
        lowCol  = vec3(0.06, 0.075, 0.09);
        midCol  = vec3(0.14, 0.16, 0.19);
        highCol = vec3(0.24, 0.27, 0.31);
    }

    vec3 env = mix(lowCol, midCol, smoothstep(-0.25, 0.18, y));
    env = mix(env, highCol, smoothstep(0.15, 0.85, y));

    vec3 overheadDir = normalize(vec3(-0.15, 0.94, 0.28));
    float overheadBox = smoothstep(0.76, 0.94, dot(rd, overheadDir));

    vec3 keyDir = (lightMode == 2) ? normalize(vec3(-0.92, 0.24, 0.30))
                : (lightMode == 3) ? normalize(vec3( 0.18, 0.42, -0.88))
                :                    normalize(vec3(-0.58, 0.66,  0.48));
    float keyBox = smoothstep(0.84, 0.97, dot(rd, keyDir));

    vec3 fillDir = normalize(vec3(0.78, 0.42, 0.46));
    float fillBox = smoothstep(0.80, 0.96, dot(rd, fillDir));

    vec3 rimDir = normalize(vec3(-0.35, 0.45, -0.82));
    float rimBox = smoothstep(0.86, 0.97, dot(rd, rimDir));

    vec3 keyTint  = (lightMode == 1) ? vec3(1.0) : vec3(1.04, 0.99, 0.93);
    vec3 fillTint = (lightMode == 1) ? vec3(0.85) : vec3(0.82, 0.92, 1.05);
    vec3 rimTint  = (lightMode == 1) ? vec3(0.95) : vec3(0.95, 0.98, 1.04);

    env += overheadBox * 0.48 * mix(vec3(1.0), vec3(0.98, 0.99, 1.02), float(lightMode != 1));
    env += keyBox  * ((lightMode == 3) ? 1.45 : 1.15) * keyTint;
    env += fillBox * 0.42 * fillTint;
    env += rimBox  * ((lightMode == 3) ? 1.10 : 0.65) * rimTint;

    // Negative-fill flags on side-rear flanks for sculpted contrast
    vec3 negFlagL = normalize(vec3(-0.92, 0.12, -0.36));
    vec3 negFlagR = normalize(vec3( 0.88, 0.08, -0.46));
    float flagMask = smoothstep(0.74, 0.92, dot(rd, negFlagL))
                   + smoothstep(0.76, 0.93, dot(rd, negFlagR));
    env *= (1.0 - 0.58 * clamp(flagMask, 0.0, 1.0));

    return env;
}

// -----------------------------------------------------------------------------
// PBR GGX Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadeDirectLight(
    vec3 N, vec3 V, vec3 L,
    vec3 lightCol,
    vec3 albedo, float rough, vec3 F0,
    float sssAmt, vec3 sssTint,
    float clearcoat, float ccRough
) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 1e-4);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float D = D_GGX(NoH, rough);
    float G = G_SchlickGGX(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 1e-4);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    vec3 outCol = (diff + spec) * NoL * lightCol;

    if (clearcoat > 0.001) {
        float Dc = D_GGX(NoH, ccRough);
        float Gc = G_SchlickGGX(NoV, NoL, ccRough);
        float Fc = 0.04 + 0.96 * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
        float ccSpec = (Dc * Gc * Fc) / max(4.0 * NoV * NoL, 1e-4);
        outCol += vec3(ccSpec) * clearcoat * NoL * lightCol;
    }

    if (sssAmt > 0.001) {
        float wrap = clamp((dot(N, L) + 0.55) / 1.55, 0.0, 1.0);
        float back = pow(clamp(dot(V, -L) * 0.5 + 0.5, 0.0, 1.0), 2.5);
        outCol += sssTint * sssAmt * (wrap * 0.45 + back * 0.75) * lightCol;
    }

    return outCol;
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

    // Camera setup:
    // uCamMode 0 = Hero studio 3/4 view with entire basalt rock grounded on bench + contact shadow
    // uCamMode 1 = ~2.5x Macro centered on summit hero acorn barnacle & abutting neighbors
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(-0.08, 1.24, 1.08);
        ta = vec3(-0.02, 0.72, 0.10);
        focal = 2.55;
    } else {
        ro = vec3(0.32, 1.66, 3.32);
        ta = vec3(0.00, 0.34, 0.02);
        focal = 1.85;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(cu * uv.x + cv * uv.y + cw * focal);

    // Raymarch scene
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;

    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00055 * (1.0 + t * 0.25)) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = evalStudioEnv(rd, uLightMode) * 0.72;

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 heroInfo = mapHeroFull(p);
        float dHero = heroInfo.x;

        // Zero-Bug Rule #2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;
        float matId = isBench ? MAT_BENCH : heroInfo.y;
        float aux   = isBench ? 0.0 : heroInfo.z;

        vec3  albedo    = vec3(0.5);
        float rough     = 0.55;
        vec3  F0        = vec3(0.04);
        float clearcoat = 0.0;
        float ccRough   = 0.12;
        float sssAmt    = 0.0;
        vec3  sssTint   = vec3(0.0);

        if (matId == MAT_BENCH) {
            // Studio specimen bench: clean matte-satin neutral stone with soft vignette
            float grain = fbm2(p * 14.0);
            float radFade = smoothstep(5.0, 0.6, length(p.xz));
            vec3 benchBase = mix(vec3(0.17, 0.18, 0.195), vec3(0.26, 0.27, 0.285), radFade);
            albedo = benchBase * (0.94 + 0.12 * grain);
            rough = 0.60 + 0.08 * grain;
            F0 = vec3(0.032);
        } else if (matId == MAT_BASALT) {
            // Rich dark wet coastal basalt (charcoal-slate) with mineral flecks & dark algal crevices
            float f1 = fbm3(p * 5.2);
            float f2 = noise3(p * 28.0);
            float mineral = smoothstep(0.72, 0.90, f2);

            vec3 basaltDry  = vec3(0.052, 0.058, 0.068);
            vec3 basaltWet  = vec3(0.020, 0.024, 0.030);
            vec3 algaeDark  = vec3(0.030, 0.052, 0.026); // dark wet olive-charcoal biofilm

            float wetness = clamp(0.62 + 0.30 * f1 - 0.25 * p.y + 0.25 * aux, 0.35, 0.98);
            vec3 baseRock = mix(basaltDry, basaltWet, wetness);
            baseRock += vec3(0.035, 0.038, 0.042) * mineral;

            float algaeMask = clamp(aux * 0.85 + smoothstep(0.26, 0.04, p.y) * f1 * 0.42, 0.0, 0.85);
            albedo = mix(baseRock, algaeDark, algaeMask);

            rough = mix(0.48, 0.22, wetness) + 0.06 * (1.0 - f2);
            F0 = vec3(0.048);
            clearcoat = wetness * 0.85;
            ccRough = mix(0.18, 0.07, wetness);
        } else if (matId == MAT_SHELL) {
            // Calcareous acorn barnacle parietal wall plates: chalky ivory-gray
            float grain = fbm3(p * 18.0);
            float micro = noise3(p * 48.0);

            vec3 ivoryChalk = vec3(0.76, 0.74, 0.69);
            vec3 grayChalk  = vec3(0.54, 0.53, 0.50);
            vec3 sutureCol  = vec3(0.26, 0.27, 0.25);
            vec3 baseAlgae  = vec3(0.13, 0.18, 0.10);

            albedo = mix(grayChalk, ivoryChalk, clamp(0.45 + 0.45 * grain + 0.15 * N.y, 0.0, 1.0));
            albedo = mix(albedo, sutureCol, clamp(aux * 0.64, 0.0, 0.72));
            float algaeStain = smoothstep(0.66, 0.98, aux) * (0.45 + 0.55 * grain);
            albedo = mix(albedo, baseAlgae, algaeStain * 0.68);

            rough = 0.76 + 0.14 * micro - 0.08 * clamp(N.y, 0.0, 1.0);
            F0 = vec3(0.035);
            clearcoat = 0.16 * smoothstep(0.35, 0.85, grain);
            ccRough = 0.24;
            sssAmt = 0.08;
            sssTint = vec3(0.78, 0.74, 0.64);
        } else if (matId == MAT_OPERCULUM) {
            // Recessed hinged diamond-shaped opercular valves
            float grain = fbm2(p * 32.0);
            vec3 valveCol = mix(vec3(0.56, 0.53, 0.47), vec3(0.70, 0.67, 0.60), grain);
            vec3 seamCol  = vec3(0.16, 0.15, 0.13);
            albedo = mix(valveCol, seamCol, clamp(aux * 0.75, 0.0, 0.85));
            rough = 0.62 + 0.12 * grain;
            F0 = vec3(0.04);
            clearcoat = 0.28;
            ccRough = 0.18;
            sssAmt = 0.10;
            sssTint = vec3(0.72, 0.66, 0.55);
        } else {
            // MAT_CIRRI: curved feathery cirri — translucent pale amber-ivory chitin with sepia banding
            float segBand = smoothstep(0.25, 0.85, sin(aux * 44.0) * 0.5 + 0.5);
            vec3 chitinLight = vec3(0.84, 0.74, 0.58);
            vec3 chitinSepia = vec3(0.32, 0.22, 0.14);
            albedo = mix(chitinSepia, chitinLight, 0.35 + 0.65 * segBand);
            albedo = mix(albedo, vec3(0.90, 0.84, 0.72), smoothstep(0.65, 1.0, aux) * 0.55);
            rough = 0.42;
            F0 = vec3(0.045);
            clearcoat = 0.38;
            ccRough = 0.14;
            sssAmt = 0.72;
            sssTint = vec3(0.95, 0.78, 0.52);
        }

        // Lighting rig per uLightMode (0=hero, 1=neutral grayscale, 2=grazing, 3=backlit)
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float shadowK = 10.0;

        if (uLightMode == 1) {
            keyDir  = normalize(vec3(-0.56, 0.68,  0.48));
            fillDir = normalize(vec3( 0.76, 0.44,  0.48));
            rimDir  = normalize(vec3(-0.28, 0.50, -0.82));
            keyCol  = vec3(2.45);
            fillCol = vec3(0.88);
            rimCol  = vec3(1.15);
            shadowK = 10.0;
        } else if (uLightMode == 2) {
            keyDir  = normalize(vec3(-0.92, 0.25,  0.30));
            fillDir = normalize(vec3( 0.68, 0.58,  0.45));
            rimDir  = normalize(vec3( 0.30, 0.38, -0.87));
            keyCol  = vec3(2.85, 2.66, 2.38);
            fillCol = vec3(0.62, 0.70, 0.82);
            rimCol  = vec3(0.95, 1.02, 1.12);
            shadowK = 14.0;
        } else if (uLightMode == 3) {
            keyDir  = normalize(vec3( 0.16, 0.44, -0.88));
            fillDir = normalize(vec3(-0.42, 0.58,  0.70));
            rimDir  = normalize(vec3(-0.68, 0.42, -0.60));
            keyCol  = vec3(3.15, 3.05, 2.88);
            fillCol = vec3(0.92, 0.98, 1.08);
            rimCol  = vec3(1.65, 1.72, 1.85);
            shadowK = 11.0;
        } else {
            keyDir  = normalize(vec3(-0.56, 0.68,  0.48));
            fillDir = normalize(vec3( 0.76, 0.44,  0.48));
            rimDir  = normalize(vec3(-0.28, 0.50, -0.82));
            keyCol  = vec3(2.55, 2.45, 2.30);
            fillCol = vec3(0.76, 0.86, 1.00);
            rimCol  = vec3(1.18, 1.24, 1.32);
            shadowK = 10.0;
        }

        // Shadows (Zero-Bug Rule #3: bias p + N * 0.014, tMin=0.025, step max(h,0.015))
        vec3 shOrigin = p + N * 0.014;
        float shKey = calcSoftShadow(shOrigin, keyDir, 5.5, shadowK);
        float shRim = calcSoftShadow(shOrigin, rimDir, 4.5, 8.0);
        float ao    = calcAO(p, N);

        vec3 direct = vec3(0.0);
        direct += shadeDirectLight(N, V, keyDir,  keyCol  * shKey, albedo, rough, F0, sssAmt, sssTint, clearcoat, ccRough);
        direct += shadeDirectLight(N, V, fillDir, fillCol * (0.45 + 0.55 * ao), albedo, rough, F0, sssAmt * 0.5, sssTint, clearcoat, ccRough);
        direct += shadeDirectLight(N, V, rimDir,  rimCol  * (0.25 + 0.75 * shRim), albedo, rough, F0, sssAmt, sssTint, clearcoat, ccRough);

        vec3 R = reflect(-V, N);
        float NoV = max(dot(N, V), 1e-4);
        vec3 Fenv = F_Schlick(NoV, F0);

        vec3 envDiff = evalStudioEnv(N, uLightMode);
        vec3 envSpec = evalStudioEnv(mix(R, N, rough * rough * 0.75), uLightMode);
        vec3 envCC   = evalStudioEnv(mix(R, N, ccRough * ccRough * 0.5), uLightMode);

        vec3 iblDiff = (1.0 - Fenv) * albedo * envDiff * 0.95;
        vec3 iblSpec = Fenv * envSpec * (1.0 - rough * 0.65) * 0.88;
        vec3 iblCC   = vec3(0.04 + 0.96 * pow(1.0 - NoV, 5.0)) * envCC * clearcoat * 0.82;

        vec3 bounceCol = (uLightMode == 1) ? vec3(0.18) : vec3(0.16, 0.17, 0.185);
        float bounceMask = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.85, 0.0, p.y);
        vec3 bounce = albedo * bounceCol * bounceMask * 0.60;

        col = direct + (iblDiff + iblSpec + iblCC + bounce) * ao;

        if (isBench) {
            float fog = smoothstep(3.8, 12.5, t);
            vec3 bgCol = evalStudioEnv(rd, uLightMode) * 0.72;
            col = mix(col, bgCol, fog);
        }
    }

    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    col *= 1.05;
    col = acesToneMap(col);

    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
