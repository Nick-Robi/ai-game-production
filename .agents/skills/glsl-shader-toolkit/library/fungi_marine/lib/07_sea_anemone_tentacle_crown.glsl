#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ---------------------------------------------------------------------------
// Constants & Material IDs
// ---------------------------------------------------------------------------
const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

const int MAT_BENCH    = 0;
const int MAT_ROCK     = 1;
const int MAT_COLUMN   = 2;
const int MAT_ORAL     = 3;
const int MAT_TENTACLE = 4;

// ---------------------------------------------------------------------------
// Hash & Procedural Noise
// ---------------------------------------------------------------------------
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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

float noise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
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
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = p * 2.03 + vec3(13.7, 7.1, 19.3);
        a *= 0.5;
    }
    return v;
}

float gyroid(vec3 p) {
    return dot(sin(p), cos(p.yzx));
}

// ---------------------------------------------------------------------------
// SDF Primitives & Smooth Booleans
// ---------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// Tapered capsule returning vec2(signed distance, normalized axial parameter t in [0,1])
vec2 sdTaperedCapsule(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float baba = dot(ba, ba);
    float h = clamp(dot(pa, ba) / max(baba, 1e-6), 0.0, 1.0);
    float r = mix(ra, rb, h);
    return vec2(length(pa - ba * h) - r, h);
}

// ---------------------------------------------------------------------------
// Anemone Tentacle Crown Geometry (5 Concentric Rings = 84 Tentacles)
// ---------------------------------------------------------------------------
struct TentacleResult {
    float d;
    float u;      // 0 = oral disc base, 1 = nematocyst bulb tip
    float idHash; // per-tentacle variation
};

// Evaluate a single tentacle in its local radial-vertical-tangential frame
// q.x = radial outward from center, q.y = vertical up, q.z = tangential
vec2 evalSingleTentacle(
    vec3 q,
    float baseR,
    float baseY,
    float len,
    float tilt,
    float radBase,
    float radTip,
    float bulbScale,
    float phase,
    float curlOut,
    float retract,
    float globalSwayX,
    float globalSwayZ
) {
    // Retraction (uOpen 0..1): shrinks length, pulls tilt inward, puffs thickness
    float L = len * mix(1.0, 0.42, retract);
    float ang = mix(tilt, tilt * 0.34 - 0.16, retract);
    float r0 = radBase * mix(1.0, 1.18, retract);
    float r1 = radTip  * mix(1.0, 1.15, retract);

    // Subtle organic underwater current sway
    float swayAmp = mix(1.0, 0.38, retract);
    float sw1 = sin(uTime * 1.15 + phase) * 0.075 * swayAmp;
    float sw2 = cos(uTime * 0.93 + phase * 1.37) * 0.068 * swayAmp;
    float swTip1 = sin(uTime * 1.15 + phase - 1.05) * 0.11 * swayAmp;
    float swTip2 = cos(uTime * 0.93 + phase * 1.37 - 0.95) * 0.095 * swayAmp;

    vec3 dir0 = vec3(sin(ang), cos(ang), 0.0);
    // Smooth quadratic Bezier spine for kink-free organic tentacle arch
    vec3 b0 = vec3(baseR, baseY, 0.0);
    vec3 b1 = b0 + dir0 * (L * 0.48)
                 + vec3(curlOut * 0.09 + sw1 * 0.42 + globalSwayX * 0.38,
                        0.04,
                        sw2 * 0.42 + globalSwayZ * 0.38);
    vec3 b2 = b0 + dir0 * (L * 1.00)
                 + vec3(curlOut * 0.23 + swTip1 + globalSwayX,
                        -curlOut * 0.01 + 0.08 * (1.0 - retract * 0.5),
                        swTip2 + globalSwayZ);

    // 4 Bezier-sampled tapered capsule segments joined with smooth smin (zero elbow kinks)
    vec3 q0 = b0;
    vec3 q1 = 0.5625 * b0 + 0.3750 * b1 + 0.0625 * b2; // t = 0.25
    vec3 q2 = 0.2500 * b0 + 0.5000 * b1 + 0.2500 * b2; // t = 0.50
    vec3 q3 = 0.0625 * b0 + 0.3750 * b1 + 0.5625 * b2; // t = 0.75
    vec3 q4 = b2;                                      // t = 1.00

    float rA = r0;
    float rB = mix(r0, r1, 0.28);
    float rC = mix(r0, r1, 0.56);
    float rD = mix(r0, r1, 0.82);
    float rE = r1;

    vec2 c0 = sdTaperedCapsule(q, q0, q1, rA, rB);
    vec2 c1 = sdTaperedCapsule(q, q1, q2, rB, rC);
    vec2 c2 = sdTaperedCapsule(q, q2, q3, rC, rD);
    vec2 c3 = sdTaperedCapsule(q, q3, q4, rD, rE);

    float kSmooth = 0.032;
    float d = c0.x;
    float u = c0.y * 0.25;

    float dPrev = d;
    d = smin(d, c1.x, kSmooth);
    if (c1.x < dPrev) u = 0.25 + c1.y * 0.25;

    dPrev = d;
    d = smin(d, c2.x, kSmooth);
    if (c2.x < dPrev) u = 0.50 + c2.y * 0.25;

    dPrev = d;
    d = smin(d, c3.x, kSmooth);
    if (c3.x < dPrev) u = 0.75 + c3.y * 0.25;

    // Iconic Entacmaea / Actinia nematocyst bulb near the tip (u ~ 0.92..1.0)
    vec3 bulbPos = mix(q3, q4, 0.86);
    float bulbR = rE * (1.36 + 0.34 * bulbScale);
    float dBulb = length(q - bulbPos) - bulbR;

    // Smoothly blend bulb onto tentacle tip
    float dFinal = smin(d, dBulb, rE * 0.95);
    if (dBulb < d + 0.015) {
        u = max(u, 0.86 + 0.14 * clamp(1.0 - (dBulb / max(bulbR * 1.5, 0.001)), 0.0, 1.0));
    }

    return vec2(dFinal, clamp(u, 0.0, 1.0));
}

TentacleResult mapTentacles(vec3 p) {
    TentacleResult res;
    res.d = 1e5;
    res.u = 0.0;
    res.idHash = 0.0;

    // Fast outer bounding sphere around the entire tentacle crown
    float boundD = length(p - vec3(0.0, 1.15, 0.0)) - 1.65;
    if (boundD > 0.25) {
        res.d = boundD + 0.15;
        return res;
    }

    float retract = clamp(uOpen, 0.0, 1.0);
    float rXZ = length(p.xz);
    float angle = atan(p.z, p.x);

    // Gentle shared tide-pool surge
    float gSwayX = sin(uTime * 0.58 + p.z * 0.9) * 0.042 * (1.0 - 0.5 * retract);
    float gSwayZ = cos(uTime * 0.47 + p.x * 0.9) * 0.036 * (1.0 - 0.5 * retract);

    // 5 concentric rings of tentacles (10 + 14 + 18 + 20 + 22 = 84 tentacles)
    for (int ring = 0; ring < 5; ring++) {
        float rf = float(ring);
        float count   = 10.0 + rf * 3.0;
        if (ring == 1) count = 14.0;
        if (ring == 2) count = 18.0;
        if (ring == 3) count = 20.0;
        if (ring == 4) count = 22.0;

        float baseR   = 0.23 + rf * 0.095;
        float baseY   = 0.91 - rf * 0.022 - retract * 0.07;
        float lenBase = (ring == 0) ? 0.56 :
                        (ring == 1) ? 0.72 :
                        (ring == 2) ? 0.84 :
                        (ring == 3) ? 0.82 : 0.72;
        float tiltBase = 0.18 + rf * 0.25;
        float radBase  = mix(0.048, 0.041, rf * 0.25);
        float radTip   = mix(0.024, 0.020, rf * 0.25);
        float curlOut  = 0.16 + rf * 0.22;

        // Quick ring radial-vertical culling
        float rMin = baseR - 0.28;
        float rMax = baseR + lenBase + 0.35;
        if (rXZ < rMin || rXZ > rMax || p.y < baseY - 0.38 || p.y > baseY + lenBase + 0.38) {
            continue;
        }

        float sector = TAU / count;
        float ringPhaseOffset = rf * 0.6180339 * TAU;
        float shiftedAngle = angle - ringPhaseOffset;
        float idCenter = floor(shiftedAngle / sector + 0.5);
        float localAng = shiftedAngle - idCenter * sector;
        float neighborDir = (localAng >= 0.0) ? 1.0 : -1.0;

        // Evaluate nearest sector + closest neighbor sector for exact SDF across boundaries
        for (int n = 0; n < 2; n++) {
            float id = idCenter + float(n) * neighborDir;
            float idWrap = mod(id + count * 4.0, count);
            float h1 = hash12(vec2(idWrap, rf * 7.3 + 1.1));
            float h2 = hash12(vec2(idWrap + 19.7, rf * 11.1 + 3.7));
            float h3 = hash12(vec2(idWrap + 41.3, rf * 5.9 + 9.2));

            float segAng = id * sector + ringPhaseOffset;
            float ca = cos(segAng);
            float sa = sin(segAng);

            // Rotate p into tentacle's local frame (x = radial, y = up, z = tangential)
            vec3 q = vec3(
                p.x * ca + p.z * sa,
                p.y,
                -p.x * sa + p.z * ca
            );

            float lenV   = lenBase * (0.86 + 0.28 * h1);
            float tiltV  = tiltBase + (h2 - 0.5) * 0.18;
            float rBaseV = baseR + (h3 - 0.5) * 0.032;
            float phase  = h1 * TAU + h2 * 3.1 + rf * 0.85;
            float bulbV  = 0.55 + 0.45 * h3;

            // Project global sway into local tentacle frame
            float locSwayX = gSwayX * ca + gSwayZ * sa;
            float locSwayZ = -gSwayX * sa + gSwayZ * ca;

            vec2 tr = evalSingleTentacle(
                q, rBaseV, baseY, lenV, tiltV,
                radBase, radTip, bulbV, phase,
                curlOut * (0.85 + 0.3 * h2),
                retract, locSwayX, locSwayZ
            );

            if (tr.x < res.d) {
                res.d = tr.x;
                res.u = tr.y;
                res.idHash = h1;
            }
        }
    }

    return res;
}

// ---------------------------------------------------------------------------
// Dark Wet Tide-Pool Rock Substrate (Grounded at y = 0.0)
// ---------------------------------------------------------------------------
float mapRock(vec3 p) {
    // Fast bounding sphere
    float b = length(p - vec3(0.0, 0.22, 0.0)) - 1.55;
    if (b > 0.25) return b + 0.1;

    // Asymmetric natural tide-pool basalt mound
    vec3 q = p - vec3(0.04, 0.0, -0.02);
    float ang = atan(q.z, q.x);
    float rShape = 1.18 + 0.14 * sin(ang * 2.0 + 0.6)
                        + 0.08 * cos(ang * 3.0 - 0.9)
                        + 0.05 * sin(ang * 5.0 + 1.4);

    // Flattened dome profile with a slight central tide-pool shelf at y ~ 0.38
    vec3 ell = vec3(q.x / rShape, (q.y - 0.06) / 0.46, q.z / (rShape * 0.92));
    float dBase = (length(ell) - 1.0) * 0.44;

    // Stratified fractured rock ledges + micro-crags
    float strata = sin(p.y * 19.0 + fbm3(p * 2.2) * 3.4) * 0.022;
    float crags  = (fbm3(p * 3.1 + vec3(2.4, 0.0, 5.1)) - 0.5) * 0.13;
    float micro  = (gyroid(p * 11.5) * 0.008);

    // Slight depression on top where the anemone anchors
    float rCenter = length(p.xz);
    float seat = 0.055 * exp(-rCenter * rCenter * 2.6);

    float d = dBase + crags + strata + micro + seat;

    // Cleanly ground rock bottom on studio bench y = 0.0
    d = smax(d, -p.y + 0.002, 0.035);
    return d * 0.85;
}

// ---------------------------------------------------------------------------
// Anemone Fleshy Column & Radially Pleated Oral Disc + Mouth
// ---------------------------------------------------------------------------
float mapColumn(vec3 p) {
    float retract = clamp(uOpen, 0.0, 1.0);
    float y0 = 0.34;
    float yTop = mix(0.92, 0.85, retract);

    // Fast bound
    float b = length(p - vec3(0.0, 0.64, 0.0)) - 0.95;
    if (b > 0.25) return b + 0.1;

    float t = clamp((p.y - y0) / max(yTop - y0, 0.01), 0.0, 1.0);
    float rXZ = length(p.xz);
    float ang = atan(p.z, p.x);

    // Pedal disc flares smoothly at bottom, barrel-shaped fleshy column, slight collar at top
    float pedalFlare = 0.22 * exp(-t * 5.5);
    float barrel     = 0.075 * sin(t * PI) * (1.0 + 0.65 * retract);
    float collar     = 0.065 * smoothstep(0.68, 1.0, t);
    float baseRadius = 0.52 + pedalFlare + barrel + collar;

    // Subtle organic asymmetry
    baseRadius += 0.022 * sin(ang * 3.0 + 0.4) + 0.012 * cos(ang * 5.0 - 0.8);

    // Horizontal contraction folds (accentuated when retracted) + vertical verrucae bumps
    float rings = sin(t * 24.0) * (0.006 + 0.010 * retract);
    float verrucae = sin(ang * 22.0 + sin(t * 9.0) * 0.5) * sin(t * 18.0) * 0.0065 * smoothstep(0.1, 0.85, t);
    float R = baseRadius + rings + verrucae;

    // Cylinder-like fleshy column with rounded top/bottom caps
    float dRad = rXZ - R;
    float dTop = p.y - yTop;
    float dBot = y0 - p.y;
    float d = smax(dRad, max(dTop, dBot), 0.065);
    return d * 0.85;
}

float mapOralDisc(vec3 p) {
    float retract = clamp(uOpen, 0.0, 1.0);
    float yDisc = mix(0.91, 0.84, retract);

    // Fast bound
    float b = length(p - vec3(0.0, yDisc, 0.0)) - 0.85;
    if (b > 0.25) return b + 0.1;

    float rXZ = length(p.xz);
    float ang = atan(p.z, p.x);

    // Gentle fleshy dome with central sunken mouth & raised peristome lip
    float mouthSlit = length(vec2(p.x * 1.0, p.z * 1.95)); // elongated actinopharynx slit
    float mouthPit  = -0.095 * exp(-mouthSlit * mouthSlit * 55.0);
    float mouthLip  =  0.036 * exp(-pow((mouthSlit - 0.13) * 11.5, 2.0));
    float discDome  =  0.045 * exp(-rXZ * rXZ * 3.2) - 0.045 * rXZ * rXZ;

    // Radial mesenterial pleats (28 crisp radial folds converging toward mouth)
    float pleatMask = smoothstep(0.06, 0.18, mouthSlit) * (1.0 - smoothstep(0.48, 0.66, rXZ));
    float pleats = (0.0095 * cos(ang * 28.0) + 0.004 * cos(ang * 56.0 + 0.4)) * pleatMask;
    // Fine lip puckering right around mouth
    float pucker = 0.0045 * cos(ang * 14.0) * exp(-pow((mouthSlit - 0.12) * 14.0, 2.0));

    float surfY = yDisc + discDome + mouthPit + mouthLip + pleats + pucker;

    // Thick fleshy disc cap
    float dVert = abs(p.y - (surfY - 0.055)) - 0.055;
    float dRad  = rXZ - (0.63 - 0.06 * retract);
    float d = smax(dVert, dRad, 0.055);
    return d * 0.82;
}

// ---------------------------------------------------------------------------
// Hero & Scene Distance Functions
// ---------------------------------------------------------------------------
struct HeroHit {
    float d;
    int mat;
    float u;      // tentacle axial parameter [0..1]
    float idHash; // tentacle variation
};

HeroHit mapHeroFull(vec3 p) {
    HeroHit h;
    h.d = 1e5;
    h.mat = MAT_ROCK;
    h.u = 0.0;
    h.idHash = 0.0;

    float dRock = mapRock(p);
    float dCol  = mapColumn(p);
    float dOral = mapOralDisc(p);
    TentacleResult tr = mapTentacles(p);

    // Smoothly blend anemone column and oral disc
    float dBody = smin(dCol, dOral, 0.045);
    // Smoothly join tentacles into oral disc
    float dAnemone = smin(dBody, tr.d, 0.022);
    // Snug organic seat of pedal disc onto rock
    float dAll = smin(dRock, dAnemone, 0.018);

    h.d = dAll;

    // Material classification based on closest constituent SDF
    float dBest = dRock;
    h.mat = MAT_ROCK;

    if (dCol < dBest) {
        dBest = dCol;
        h.mat = MAT_COLUMN;
    }
    if (dOral < dBest + 0.006) {
        dBest = dOral;
        h.mat = MAT_ORAL;
    }
    if (tr.d < dBest + 0.008) {
        dBest = tr.d;
        h.mat = MAT_TENTACLE;
        h.u = tr.u;
        h.idHash = tr.idHash;
    }

    return h;
}

float mapHero(vec3 p) {
    float dRock = mapRock(p);
    float dCol  = mapColumn(p);
    float dOral = mapOralDisc(p);
    float dTent = mapTentacles(p).d;

    float dBody = smin(dCol, dOral, 0.045);
    float dAnemone = smin(dBody, dTent, 0.022);
    return smin(dRock, dAnemone, 0.018);
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// ---------------------------------------------------------------------------
// Normals, Soft Shadows, AO, Subsurface Thickness
// ---------------------------------------------------------------------------
// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1., -1.);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Rule (3): Clean res = min(res, k*h/t) hero-only soft shadow (no ph!), tMin=0.025, step max(h,0.015)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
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
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.095 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 1.9 * occ, 0.08, 1.0);
}

// Subsurface scattering transmittance probe through thin fleshy geometry
float calcSSS(vec3 p, vec3 lDir) {
    float sss = 0.0;
    float d1 = mapHero(p + lDir * 0.06);
    float d2 = mapHero(p + lDir * 0.16);
    float d3 = mapHero(p + lDir * 0.30);
    sss += clamp((d1 + 0.06) / 0.12, 0.0, 1.0) * 0.50;
    sss += clamp((d2 + 0.16) / 0.32, 0.0, 1.0) * 0.33;
    sss += clamp((d3 + 0.30) / 0.60, 0.0, 1.0) * 0.17;
    return clamp(sss, 0.0, 1.0);
}

// ---------------------------------------------------------------------------
// Studio Environment (Softboxes + Negative-Fill Flags)
// ---------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    // Base studio cyclorama gradient
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 col = mix(vec3(0.065, 0.070, 0.080), vec3(0.165, 0.178, 0.198), pow(up, 1.3));

    // Overhead main diffuser softbox
    float topBox = smoothstep(0.70, 0.92, rd.y)
                 * smoothstep(0.65, 0.30, abs(rd.x - 0.10))
                 * smoothstep(0.60, 0.25, abs(rd.z - 0.05));
    // Key-right studio softbox
    vec3 keyBoxDir = normalize(vec3(0.68, 0.58, 0.45));
    float keyBox = smoothstep(0.76, 0.95, dot(rd, keyBoxDir));

    // Cool fill-left softbox strip
    vec3 fillBoxDir = normalize(vec3(-0.78, 0.36, 0.42));
    float fillBox = smoothstep(0.74, 0.94, dot(rd, fillBoxDir));

    // Rear rim strip softbox (for backlit silhouette & gelatinous edge highlight)
    vec3 rimBoxDir = normalize(vec3(-0.18, 0.48, -0.86));
    float rimBox = smoothstep(0.72, 0.94, dot(rd, rimBoxDir));

    // Two dark negative-fill flags on left/right low flanks to carve glossy contours
    float negFlagL = smoothstep(0.55, 0.85, dot(rd, normalize(vec3(-0.92, -0.05, -0.25))));
    float negFlagR = smoothstep(0.55, 0.85, dot(rd, normalize(vec3( 0.90, -0.08, -0.32))));
    float negMask = 1.0 - 0.72 * clamp(negFlagL + negFlagR, 0.0, 1.0);

    vec3 keyTint  = vec3(1.04, 0.98, 0.92);
    vec3 fillTint = vec3(0.82, 0.92, 1.06);
    vec3 rimTint  = vec3(0.95, 0.96, 1.05);

    float keyW  = 1.15;
    float fillW = 0.65;
    float rimW  = 0.75;
    float topW  = 0.95;

    if (lightMode == 2) {
        // Grazing raking mode: stronger low side box, dimmer overhead
        topW = 0.35;
        keyW = 1.45;
        fillW = 0.28;
        rimW = 0.55;
    } else if (lightMode == 3) {
        // Backlit mode: strong rear rim softbox, soft front fill
        topW = 0.45;
        keyW = 0.35;
        fillW = 0.40;
        rimW = 2.25;
        rimTint = vec3(1.06, 0.95, 1.04);
    }

    col += topBox  * topW  * vec3(0.96, 0.98, 1.00);
    col += keyBox  * keyW  * keyTint;
    col += fillBox * fillW * fillTint;
    col += rimBox  * rimW  * rimTint;
    col *= negMask;

    if (lightMode == 1) {
        // Pure neutral grayscale studio environment
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }
    return col;
}

// ---------------------------------------------------------------------------
// GGX Specular Microfacet Helper
// ---------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxV = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxL = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(ggxV + ggxL, 1e-4);
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// ---------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Hero luminance 12..245, 0% black/clipped)
// ---------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ---------------------------------------------------------------------------
// Shading
// ---------------------------------------------------------------------------
vec3 shadePoint(vec3 p, vec3 N, vec3 V, int lightMode) {
    // Rule (2): Exact bench vs hero classification
    float dHero = mapHero(p);
    bool isBench = (p.y <= dHero + 0.001);

    HeroHit hh;
    hh.mat = MAT_BENCH;
    hh.u = 0.0;
    hh.idHash = 0.0;
    if (!isBench) {
        hh = mapHeroFull(p);
    }

    // Lighting rig per uLightMode
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;

    if (lightMode == 2) {
        // Grazing raking light
        keyDir  = normalize(vec3(0.92, 0.24, 0.30));
        fillDir = normalize(vec3(-0.75, 0.42, 0.50));
        rimDir  = normalize(vec3(-0.35, 0.35, -0.87));
        keyCol  = vec3(2.45, 2.25, 2.02);
        fillCol = vec3(0.32, 0.38, 0.48);
        rimCol  = vec3(0.85, 0.88, 0.98);
    } else if (lightMode == 3) {
        // Backlit transillumination
        keyDir  = normalize(vec3(-0.18, 0.42, -0.89));
        fillDir = normalize(vec3(0.65, 0.52, 0.55));
        rimDir  = normalize(vec3(0.55, 0.62, -0.56));
        keyCol  = vec3(2.85, 2.48, 2.62);
        fillCol = vec3(0.45, 0.50, 0.58);
        rimCol  = vec3(1.15, 0.98, 1.12);
    } else {
        // Hero (0) & Neutral Grayscale (1)
        keyDir  = normalize(vec3(0.62, 0.72, 0.48));
        fillDir = normalize(vec3(-0.76, 0.44, 0.48));
        rimDir  = normalize(vec3(-0.24, 0.52, -0.82));
        keyCol  = vec3(2.15, 2.04, 1.92);
        fillCol = vec3(0.52, 0.62, 0.76);
        rimCol  = vec3(1.05, 1.02, 1.12);
    }

    if (lightMode == 1) {
        keyCol  = vec3(dot(keyCol,  vec3(0.299, 0.587, 0.114)));
        fillCol = vec3(dot(fillCol, vec3(0.299, 0.587, 0.114)));
        rimCol  = vec3(dot(rimCol,  vec3(0.299, 0.587, 0.114)));
    }

    // Material parameters
    vec3 albedo = vec3(0.10);
    vec3 sssTint = vec3(0.0);
    float sssStrength = 0.0;
    float wrap = 0.0;
    float roughBase = 0.55;
    float coatWeight = 0.0;
    float coatRough = 0.08;
    vec3 F0 = vec3(0.035);
    vec3 emissiveGlow = vec3(0.0);

    float rXZ = length(p.xz);
    float ang = atan(p.z, p.x);

    if (isBench) {
        // Grounded matte-satin studio bench with subtle damp tide-ring near rock base
        float grain = (noise3(p * 38.0) - 0.5) * 0.012;
        float vig = exp(-rXZ * rXZ * 0.065);
        float dampRing = smoothstep(1.55, 1.05, rXZ);
        albedo = vec3(0.082, 0.086, 0.094) * (0.62 + 0.38 * vig) + grain;
        albedo *= mix(1.0, 0.78, dampRing * 0.6);
        roughBase = mix(0.52, 0.22, dampRing * 0.75);
        coatWeight = dampRing * 0.35;
        coatRough = 0.12;
    } else if (hh.mat == MAT_ROCK) {
        // Dark wet tide-pool basalt rock with subtle olive-mineral & calcareous flecks
        float n1 = fbm3(p * 4.5);
        float n2 = fbm3(p * 14.0);
        float specks = smoothstep(0.73, 0.84, noise3(p * 26.0));
        vec3 basaltDark = vec3(0.048, 0.054, 0.060);
        vec3 basaltMid  = vec3(0.115, 0.122, 0.126);
        vec3 kelpOlive  = vec3(0.085, 0.098, 0.068);
        albedo = mix(basaltDark, basaltMid, smoothstep(0.28, 0.74, n1));
        albedo = mix(albedo, kelpOlive, smoothstep(0.52, 0.78, n2) * 0.42);
        albedo = mix(albedo, vec3(0.26, 0.25, 0.23), specks * 0.28);

        // Wet tide-pool film sheen on rock
        float wetness = smoothstep(0.25, 0.75, n1 + 0.18 * N.y);
        roughBase = mix(0.36, 0.16, wetness);
        coatWeight = 0.72;
        coatRough = 0.09;
        F0 = vec3(0.045);
    } else if (hh.mat == MAT_COLUMN) {
        // Fleshy coral-rose / terracotta anemone column with pale verrucae dots
        float tCol = clamp((p.y - 0.34) / 0.56, 0.0, 1.0);
        float verrucae = smoothstep(0.55, 0.92, sin(ang * 22.0 + sin(tCol * 9.0) * 0.5) * sin(tCol * 18.0));
        float mottle = fbm3(p * 8.5);
        vec3 pedalCol = vec3(0.42, 0.15, 0.15);
        vec3 midCol   = vec3(0.64, 0.24, 0.22);
        vec3 collarCol = vec3(0.72, 0.30, 0.29);
        albedo = mix(pedalCol, midCol, smoothstep(0.0, 0.55, tCol));
        albedo = mix(albedo, collarCol, smoothstep(0.55, 1.0, tCol));
        albedo = mix(albedo, vec3(0.84, 0.46, 0.40), verrucae * 0.35);
        albedo *= 0.88 + 0.24 * mottle;

        sssTint = vec3(0.95, 0.26, 0.18);
        sssStrength = 0.62;
        wrap = 0.38;
        roughBase = 0.34;
        coatWeight = 0.82;
        coatRough = 0.08;
    } else if (hh.mat == MAT_ORAL) {
        // Radially pleated fleshy oral disc & puckered central mouth
        float mouthSlit = length(vec2(p.x * 1.0, p.z * 1.95));
        float pleat = 0.5 + 0.5 * cos(ang * 28.0);
        float finePleat = 0.5 + 0.5 * cos(ang * 56.0 + 0.4);
        float mottle = fbm3(p * 11.0);

        vec3 mouthDeep = vec3(0.30, 0.07, 0.11);
        vec3 lipRose   = vec3(0.68, 0.24, 0.26);
        vec3 discCoral = vec3(0.78, 0.34, 0.32);
        vec3 striaPink = vec3(0.92, 0.56, 0.52);

        albedo = mix(mouthDeep, lipRose, smoothstep(0.03, 0.15, mouthSlit));
        albedo = mix(albedo, discCoral, smoothstep(0.14, 0.42, rXZ));
        albedo = mix(albedo, striaPink, pleat * 0.36 * smoothstep(0.10, 0.24, mouthSlit));
        albedo *= 0.90 + 0.16 * finePleat + 0.10 * (mottle - 0.5);

        sssTint = vec3(0.98, 0.32, 0.26);
        sssStrength = 0.72;
        wrap = 0.42;
        roughBase = 0.30;
        coatWeight = 0.90;
        coatRough = 0.065;
    } else {
        // MAT_TENTACLE: Translucent coral-pink shaft -> pale sub-tip ring -> luminous magenta-violet nematocyst bulb
        float u = hh.u;
        float hVar = hh.idHash;
        float microNoise = noise3(p * 18.0);

        vec3 baseCoral   = vec3(0.84, 0.38, 0.34);
        vec3 midRose     = vec3(0.92, 0.46, 0.52);
        vec3 subTipCream = vec3(0.96, 0.70, 0.74);
        vec3 bulbMagenta = mix(vec3(0.82, 0.16, 0.68), vec3(0.66, 0.18, 0.88), hVar);

        albedo = mix(baseCoral, midRose, smoothstep(0.08, 0.62, u));
        // Subtle creamy-pink band right beneath the nematocyst bulb
        float band = exp(-pow((u - 0.79) * 11.0, 2.0));
        albedo = mix(albedo, subTipCream, band * 0.55);
        // Vivid magenta-violet nematocyst bulb tip
        float tipMask = smoothstep(0.80, 0.94, u);
        albedo = mix(albedo, bulbMagenta, tipMask);
        albedo *= 0.93 + 0.14 * microNoise;

        // Rich fleshy coral SSS transitioning to luminous magenta-violet glow at tips
        sssTint = mix(vec3(1.00, 0.36, 0.34), vec3(0.96, 0.24, 0.86), tipMask);
        sssStrength = mix(0.85, 1.18, tipMask);
        wrap = 0.48;
        roughBase = 0.26;
        coatWeight = 0.96;
        coatRough = 0.055;

        // Subtle luminous bioluminescent/iridescent fluorescence in the nematocyst bulbs
        emissiveGlow = bulbMagenta * tipMask * (0.11 + 0.08 * float(lightMode == 3));
    }

    if (lightMode == 1) {
        // Pure neutral grayscale override
        float gAlb = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(mix(gAlb, 0.52, isBench ? 0.0 : 0.28));
        sssTint = vec3(0.68);
        emissiveGlow = vec3(0.0);
    }

    // Shadows (Rule 3: bias p + N * 0.014, hero-only soft shadow)
    float shKey  = calcSoftShadow(p + N * 0.014, keyDir, 5.0, 12.0);
    float shRim  = calcSoftShadow(p + N * 0.014, rimDir, 4.5, 8.0);
    float ao     = calcAO(p, N);

    float NoV = max(dot(N, V), 0.001);

    // Diffuse + Wrap + Dual-Lobe GGX Specular (Fleshy + Wet Gelatinous Clearcoat)
    vec3 col = vec3(0.0);

    // --- Key Light ---
    {
        float NoL = max(dot(N, keyDir), 0.0);
        float diffWrap = clamp((dot(N, keyDir) + wrap) / (1.0 + wrap), 0.0, 1.0);
        vec3 H = normalize(keyDir + V);
        float NoH = max(dot(N, H), 0.0);
        float VoH = max(dot(V, H), 0.0);

        float a = roughBase * roughBase;
        vec3 specBase = D_GGX(NoH, a) * V_SmithGGX(NoV, NoL, a) * F_Schlick(VoH, F0) * NoL;

        float ac = coatRough * coatRough;
        vec3 specCoat = D_GGX(NoH, ac) * V_SmithGGX(NoV, NoL, ac) * F_Schlick(VoH, vec3(0.032)) * NoL * coatWeight;

        col += (albedo * (diffWrap / PI) + specBase + specCoat * 1.15) * keyCol * shKey;

        // Forward + lateral subsurface scattering from key light
        if (sssStrength > 0.001) {
            float trans = calcSSS(p, keyDir);
            float backScatter = pow(clamp(dot(-V, keyDir), 0.0, 1.0), 3.0);
            float sssTerm = (trans * 0.55 + backScatter * trans * 1.45) * sssStrength;
            col += sssTint * albedo * keyCol * sssTerm * mix(0.45, 1.0, shKey);
        }
    }

    // --- Fill Light ---
    {
        float NoL = max(dot(N, fillDir), 0.0);
        float diffWrap = clamp((dot(N, fillDir) + wrap) / (1.0 + wrap), 0.0, 1.0);
        vec3 H = normalize(fillDir + V);
        float NoH = max(dot(N, H), 0.0);
        float VoH = max(dot(V, H), 0.0);

        float ac = coatRough * coatRough;
        vec3 specCoat = D_GGX(NoH, ac) * V_SmithGGX(NoV, NoL, ac) * F_Schlick(VoH, vec3(0.03)) * NoL * coatWeight;

        col += (albedo * (diffWrap / PI) + specCoat * 0.75) * fillCol * ao;
    }

    // --- Rim / Backlight ---
    {
        float NoL = max(dot(N, rimDir), 0.0);
        float diffWrap = clamp((dot(N, rimDir) + wrap) / (1.0 + wrap), 0.0, 1.0);
        vec3 H = normalize(rimDir + V);
        float NoH = max(dot(N, H), 0.0);
        float VoH = max(dot(V, H), 0.0);

        float ac = coatRough * coatRough;
        vec3 specCoat = D_GGX(NoH, ac) * V_SmithGGX(NoV, NoL, ac) * F_Schlick(VoH, vec3(0.035)) * NoL * coatWeight;

        col += (albedo * (diffWrap / PI) * 0.65 + specCoat * 1.25) * rimCol * shRim;

        if (sssStrength > 0.001) {
            float trans = calcSSS(p, rimDir);
            float backScatter = pow(clamp(dot(-V, rimDir), 0.0, 1.0), 2.6);
            float edgeGlow = pow(1.0 - NoV, 2.2) * 0.45;
            float sssTerm = (trans * 0.45 + backScatter * trans * 1.85 + edgeGlow * trans) * sssStrength;
            col += sssTint * rimCol * sssTerm * (0.40 + 0.60 * shRim);
        }
    }

    // --- Studio Environment Reflections & Ambient Bounce ---
    vec3 R = reflect(-V, N);
    vec3 envDiff = evalStudioEnv(N, lightMode);
    vec3 envSpec = evalStudioEnv(R, lightMode);
    vec3 Fenv = F_Schlick(NoV, mix(F0, vec3(0.042), coatWeight));

    col += albedo * envDiff * 0.34 * ao;
    col += envSpec * Fenv * (0.35 + 0.78 * coatWeight) * mix(0.45, 1.0, ao);

    // Subtle warm bounce from oral disc & coral tentacles onto rock & inner crown
    if (!isBench && lightMode != 1) {
        float bounceMask = smoothstep(1.15, 0.25, rXZ) * smoothstep(0.10, 0.85, p.y);
        col += vec3(0.055, 0.022, 0.032) * albedo * bounceMask * ao;
    }

    col += emissiveGlow;
    return col;
}

// ---------------------------------------------------------------------------
// Raymarching & Camera
// ---------------------------------------------------------------------------
float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.02;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float h = mapScene(p);
        if (h < 0.0008 * (1.0 + t * 0.35)) {
            return t;
        }
        t += h;
        if (t > tMax) break;
    }
    return -1.0;
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera rig: 0 = museum hero 3/4 view, 1 = ~2.5x macro on oral disc & tentacles
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.32, 1.86, 1.38);
        ta = vec3(-0.03, 0.96, 0.05);
        fl = 2.55;
    } else {
        ro = vec3(0.10, 2.88, 4.35);
        ta = vec3(0.00, 0.88, 0.00);
        fl = 1.98;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);

    // Studio cyclorama background
    vec3 col = evalStudioEnv(rd, uLightMode) * 0.52;

    float tMax = 18.0;
    float t = raymarch(ro, rd, tMax);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;
        col = shadePoint(p, N, V, uLightMode);

        // Seamless studio cyclorama horizon blend for distant bench
        float fog = 1.0 - exp(-max(t - 4.2, 0.0) * 0.14);
        vec3 bg = evalStudioEnv(rd, uLightMode) * 0.52;
        col = mix(col, bg, clamp(fog, 0.0, 1.0));
    }

    // Subtle photographic vignette (never crushes blacks)
    vec2 q = gl_FragCoord.xy / uResolution - 0.5;
    col *= 1.0 - 0.18 * dot(q, q);

    // Exposure & ACES filmic tone mapping (safe range: ~12..245 sRGB)
    col *= 1.08;
    col = acesToneMap(col);

    // Gentle floor/ceiling guard before sRGB gamma to guarantee 0% black/clipped pixels (12..245)
    col = clamp(col, vec3(0.0028), vec3(0.915));

    // Linear to sRGB
    col = pow(col, vec3(1.0 / 2.2));

    // Final pure neutral grayscale guarantee in uLightMode == 1
    if (uLightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }

    fragColor = vec4(col, 1.0);
}
