#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fibres-lib-09-hemp-rope-end
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 09 · hempRopeEnd — Frayed 3-strand hawser-laid hemp rope end
// =============================================================================
// Physical & literature grounding:
//   - Hierarchical bast-fibre construction (3-level rope mechanics):
//     * Level 1 (Rope -> Strands): 3 Z-laid primary strands helically wound
//       around the rope axis (R_lay = 0.094, outer strand envelope 0.078;
//       centre separation 0.1628 > 2 * 0.078 = 0.156, guaranteeing non-
//       interpenetrating contact in the intact body).
//     * Level 2 (Strand -> Yarns): 3 S-twisted yarns per strand (9 yarns total)
//       counter-wound around each strand axis (R_yarn = 0.042, r_yarn = 0.035;
//       centre separation 0.0727 > 2 * 0.035 = 0.070). Past the unravel zone,
//       strands separate cleanly along 120-deg angular sectors and each yarn
//       frays into an irregular tapering tail with staggered cut lengths.
//     * Level 3 (Yarn -> Loose bast fibres): 48 explicit analytic curve
//       whiskers rooted on the yarn surfaces and frayed tips, rendered with
//       energy-preserving sub-pixel coverage so fine fuzz never shimmers.
//   - Primary references:
//     * Costello (1997), "Theory of Wire Rope" (Springer) — helical strand/yarn
//       lay geometry and non-interpenetration packing conditions.
//     * Hearle, Grosberg & Backer (1969), "Structural Mechanics of Fibers,
//       Yarns, and Fabrics" — counter-twist (Z-lay / S-yarn) torque balance.
//     * Marschner et al. (2003) & Sadeghi et al. (2013), "An Anisotropic
//       Appearance Model for Woven Fabrics", ACM TOG — rough bast cellulose
//       anisotropic tangent shading.
//
// Optical approximations (explicit):
//   - Micro-fibril surface twist along each yarn is modeled with helical SDF
//     relief and tangent perturbation rather than resolving hundreds of
//     sub-millimetre bast cells per yarn.
//   - Self-shadowing between strands and frayed yarns uses raymarched soft
//     shadows against the exact 9-yarn SDF plus multi-tap crevice AO; loose
//     whisker shadows reuse the yarn SDF shadow query.
//   - Forward translucency on the thin frayed bast whiskers uses an analytic
//     rough-cellulose TT lobe so backlighting illuminates the loose halo while
//     keeping the dense core opaque.
//
// Documented entry points:
//   vec3  yarnPos(int sIdx, int yIdx, float x, float seed, out vec3 tanDir, out float rad)
//   float ropeSDF(vec3 p, out int matId, out vec3 fibreTan, out float alongYarn)
//   vec3  ropeNormal(vec3 p)
//   vec3  shadeBast(vec3 p, vec3 N, vec3 T, vec3 V, int matId, float alongU, LightRig rig, float ao)
//   vec3  shadeWhisker(vec3 p, vec3 T, vec3 V, LightRig rig, float sh)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov,
//   uLightPreset (0=Hero, 1=Front/Key, 2=Grazing, 3=Backlit, 4=Custom),
//   uLightDir, uInternalLight (backlit rim boost), uExposure, uLightMask,
//   uSeed, uDebugMode (0=Beauty, 1=Tangent/Normal, 2=Hierarchy ID, 3=AO/Depth)
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform float uWindStrength;
uniform vec3 uWindDirection; // rope-local; zero selects broadside flow
uniform vec3 uWindAnchorWorld, uWindWaveVector;
uniform highp uint uWindID;
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightPreset;
uniform vec3  uLightDir;
uniform float uInternalLight;
uniform float uExposure;
uniform int   uLightMask;
uniform float uSeed;
uniform int   uDebugMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;
const float X_MIN = -1.18;
const float X_UNRAVEL = -0.02;
const int   NUM_WHISKERS = 48;

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}
vec3 hash31(float p) {
    vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}
float vnoise3(vec3 p) {
    vec3 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float n = i.x + i.y * 57.0 + i.z * 113.0;
    return mix(
        mix(mix(hash11(n + 0.0),   hash11(n + 1.0),   f.x),
            mix(hash11(n + 57.0),  hash11(n + 58.0),  f.x), f.y),
        mix(mix(hash11(n + 113.0), hash11(n + 114.0), f.x),
            mix(hash11(n + 170.0), hash11(n + 171.0), f.x), f.y), f.z);
}

// ------------------------------------------------------------------ 3-level rope geometry
// Gentle global rope centreline curve (slight organic droop)
vec2 ropeAxisYZ(float x) {
    float u = clamp((x - X_MIN) / 2.2, 0.0, 1.0);
    return vec2(-0.045 * u * u + 0.02 * sin(x * 1.4), 0.025 * sin(x * 1.2 + 0.4));
}

// Irregular cut length for each of the 9 yarns (sIdx in 0..2, yIdx in 0..2)
float yarnEndX(int sIdx, int yIdx, float seed) {
    float id = float(sIdx * 3 + yIdx);
    float r = hash11(id * 5.37 + seed * 11.7 + 2.1);
    return 0.62 + 0.34 * r;
}

// Integral of smoothstep(a, a + w, x) dx from a to x (closed form, C2 continuous).
// Used so the helix twist RATE relaxes smoothly once strands/yarns are free.
float unlayIntegral(float x, float a, float w) {
    float t = (x - a) / w;
    if (t <= 0.0) return 0.0;
    if (t >= 1.0) return w * (0.5 + (t - 1.0));
    return w * (t * t * t - 0.5 * t * t * t * t);
}

// Inlined subset of common/wind.glsl for standalone shader hosts.
float windSpringHarmonic(float phase, float n) {
    float ratio = n / 3.35;
    float realPart = 1. - ratio * ratio;
    float loss = 2. * .24 * ratio;
    return (realPart * cos(n * phase) + loss * sin(n * phase))
           / (realPart * realPart + loss * loss);
}

// Returns dimensionless bend, axial roll (radians) and dimensionless edge flex.
vec3 windResponse(float seconds, float period, float intensity, float flutterPhase) {
    float strength = clamp(intensity, 0., 1.);
    if (strength == 0. || period <= 0.) return vec3(0.);
    float phase = 6.28318530718 * (mod(seconds, period) / period);
    float gust = .5 - .5 * cos(phase);
    gust *= gust;
    gust *= gust;
    // sin(phase/2)^8, expanded into four harmonics. Each harmonic gets
    // its own amplitude and phase lag, so the stalk recoils on release.
    float bend = (35. - 56.*windSpringHarmonic(phase,1.) + 28.*windSpringHarmonic(phase,2.)
                  - 8.*windSpringHarmonic(phase,3.) + windSpringHarmonic(phase,4.)) / 128.;
    float load = strength * gust;
    float flutter = smoothstep(.18, .76, load);
    return vec3(strength * bend,
                    .16 * load + .43 * flutter * sin(8.*phase + flutterPhase - .55),
                    flutter * sin(8.*phase + flutterPhase - 1.18));
}

// Deterministic [0,1) variate. Keep the same persistent ID through reordering/LOD.
float windTrait(highp uint id, highp uint stream) {
    highp uint x = id * 747796405u + stream * 2891336453u + 1u;
    x ^= x >> 16u;
    x *= 2246822519u;
    x ^= x >> 13u;
    x *= 3266489917u;
    x ^= x >> 16u;
    return float(x >> 8u) / 16777216.;
}

// waveVector points downwind, in gust cycles per world unit. Its reciprocal
// magnitude is the distance between fronts. Use the same field for all leaves.
// One period contains one main gust. The envelope repeats after three gusts.
vec3 windInstanceSample(float seconds, float period, float intensity,
                        vec3 restAnchorWorld, vec3 waveVector, highp uint persistentID) {
    if (period <= 0. || intensity <= 0.) return vec3(0.);
    float cycles = mod(seconds, 3. * period) / period - dot(restAnchorWorld, waveVector);
    float envelope = .84 + .16*cos(2.09439510239 * cycles);
    float lag = .035 * (windTrait(persistentID, 0u) - .5);
    float flutterPhase = 6.28318530718 * windTrait(persistentID, 1u);
    vec3 response = windResponse((cycles-lag)*period, period,
                                 clamp(intensity, 0., 1.) * envelope, flutterPhase);
    response.x *= mix(.82, 1.18, windTrait(persistentID, 2u));
    response.yz *= mix(.75, 1.25, windTrait(persistentID, 3u));
    return response;
}

vec2 ropeBend = vec2(0.);
vec2 looseBend = vec2(0.);
void prepareRopeWind() {
    if (uWindStrength<=0.) return;
    vec3 flow=any(notEqual(uWindDirection,vec3(0.)))?normalize(uWindDirection):normalize(vec3(.1,.70,.54));
    vec3 gust=windInstanceSample(uTime,5.,uWindStrength,uWindAnchorWorld,uWindWaveVector,uWindID);
    ropeBend=flow.yz*.18*gust.x;
    looseBend=flow.yz*(.13*gust.x+.055*gust.z);
}

vec2 yarnWindOffset(float x, float unravel, float compliance) {
    return ropeBend*smoothstep(-.80,.94,x)+looseBend*unravel*(.65+.35*compliance);
}

// Position of yarn (sIdx, yIdx) at axial parameter x
vec3 yarnCenterRaw(int sIdx, int yIdx, float x, float seed, out float rad) {
    float id = float(sIdx * 3 + yIdx);
    vec3 rndS = hash31(float(sIdx) * 3.71 + seed * 7.3 + 1.1);
    vec3 rndY = hash31(id * 6.13 + seed * 13.1 + 4.7);

    vec2 baseYZ = ropeAxisYZ(x);

    // Unravel progression past X_UNRAVEL
    float uFray = clamp((x - X_UNRAVEL) / 0.85, 0.0, 1.0);
    float uStrand = uFray * uFray;
    float uYarnStart = clamp((x - (X_UNRAVEL + 0.14 + 0.10 * rndY.x)) / 0.72, 0.0, 1.0);
    float uYarn = uYarnStart * uYarnStart;

    // Level 1: 3 Z-laid strands around rope axis
    // Twist rate slows down as strands unravel
    float layRate = 4.65;
    // Twist relaxes (unlays) once the strand is free: rate = layRate * (1 - 0.85 * smoothstep),
    // phase is its exact integral, so the helix stays C2 with no crease at the unravel point.
    float xEffLay = x - 0.85 * unlayIntegral(x, X_UNRAVEL, 0.55);
    float phiS = float(sIdx) * (TAU / 3.0) + xEffLay * layRate + 0.35;
    // Strands keep strict 120-deg sector separation as they splay outward (no cross-over!)
    float rLay = 0.094 + 0.24 * uStrand * (0.85 + 0.30 * rndS.x);
    vec2 strandOff = vec2(cos(phiS), sin(phiS)) * rLay;
    // Slight gravity droop on splayed strands
    strandOff.y -= 0.075 * uStrand * (0.7 + 0.6 * rndS.y);

    // Level 2: 3 S-twisted yarns counter-wound around each strand centreline
    float yarnRate = -9.2;
    float xEffYarn = x - 0.95 * unlayIntegral(x, X_UNRAVEL + 0.14, 0.45);
    float phiY = float(yIdx) * (TAU / 3.0) + xEffYarn * yarnRate + float(sIdx) * 0.9;
    float rYarnOrbit = 0.042 + 0.135 * uYarn * (0.78 + 0.44 * rndY.y);
    vec2 yarnOff = vec2(cos(phiY), sin(phiY)) * rYarnOrbit;

    // Subtle organic kinking in the loose yarn tail (preserves sector separation)
    float kink = sin(x * 7.0 + id * 2.3) * 0.010 * uYarn;
    yarnOff += vec2(-sin(phiY), cos(phiY)) * kink;
    yarnOff.y -= 0.055 * uYarn * rndY.z;

    // Yarn radius: intact 0.035, tapering cleanly toward the irregular cut/frayed end
    float xEnd = yarnEndX(sIdx, yIdx, seed);
    float tipFade = 1. - smoothstep(xEnd - .24, xEnd, x);
    rad = 0.035 * mix(0.28, 1.0, tipFade) * (0.94 + 0.12 * rndY.x);

    if (uWindStrength>0.) {
        baseYZ += yarnWindOffset(x,uYarn,rndY.x);
    }
    return vec3(x, baseYZ.x + strandOff.y + yarnOff.y, baseYZ.y + strandOff.x + yarnOff.x);
}

// Yarn position + analytic finite-difference tangent
vec3 yarnPos(int sIdx, int yIdx, float x, float seed, out vec3 tanDir, out float rad) {
    float r0, r1;
    vec3 p0 = yarnCenterRaw(sIdx, yIdx, x, seed, r0);
    vec3 p1 = yarnCenterRaw(sIdx, yIdx, x + 0.008, seed, r1);
    tanDir = normalize(p1 - p0 + vec3(1e-6));
    rad = r0;
    return p0;
}

// ------------------------------------------------------------------ Rope SDF
float ropeSDF(vec3 p, out int matId, out vec3 fibreTan, out float alongYarn) {
    matId = 0;
    fibreTan = vec3(1.0, 0.0, 0.0);
    alongYarn = 0.0;

    // Bounding cylinder/box check for fast exterior stepping
    if (p.x < X_MIN - 0.12 || p.x > 1.15) {
        vec3 q = max(abs(p - vec3(-0.02, -0.02, 0.0)) - vec3(1.18, vec2(.56)+abs(ropeBend)+abs(looseBend)), 0.0);
        return length(q) + 0.05;
    }

    float dBest = 1e5;
    float xClamped = clamp(p.x, X_MIN, 1.02);

    // Evaluate all 9 yarns (3 strands x 3 yarns)
    for (int s = 0; s < 3; s++) {
        for (int y = 0; y < 3; y++) {
            float xEnd = yarnEndX(s, y, uSeed);
            float xQ = clamp(p.x, X_MIN, xEnd);
            vec3 tanD;
            float rY;
            vec3 c = yarnPos(s, y, xQ, uSeed, tanD, rY);
            // One closest-point refinement along the curve: steep frayed tails are
            // no longer sliced at constant x (which flattened them into kinked ribbons).
            float axial0 = dot(p - c, tanD);
            float xR = clamp(xQ + axial0 * tanD.x, X_MIN, xEnd);
            c = yarnPos(s, y, xR, uSeed, tanD, rY);
            xQ = xR;

            vec3 dp = p - c;
            vec3 perp = dp - tanD * dot(dp, tanD);
            // Tube distance with rounded (tapered) cut end; flat cap only at the left bound
            float dTube = length(dp) - rY;
            float dY = max(dTube, X_MIN - p.x);

            // Micro-fibril twisted bast ridge relief on each yarn (Lipschitz-safe)
            if (dY < 0.028) {
                vec3 uB = normalize(abs(tanD.y) < 0.9 ? cross(tanD, vec3(0.0, 1.0, 0.0)) : cross(tanD, vec3(0.0, 0.0, 1.0)));
                vec3 vB = cross(tanD, uB);
                float ang = atan(dot(perp, vB), dot(perp, uB));
                float microTwist = ang * 7.0 + xQ * 38.0 + float(s * 3 + y) * 1.7;
                float fibril = sin(microTwist) * 0.0024 + sin(microTwist * 2.0 + 1.1) * 0.0009;
                // Slightly rougher near the frayed zone
                float frayBoost = mix(1.0, 1.35, smoothstep(X_UNRAVEL, 0.65, xQ));
                dY += fibril * frayBoost;
            }

            if (dY < dBest) {
                dBest = dY;
                matId = 1 + s * 3 + y;
                fibreTan = tanD;
                alongYarn = clamp((xQ - X_MIN) / max(xEnd - X_MIN, 0.1), 0.0, 1.0);
            }
        }
    }

    // Small dark twine whipping collar near the left bound end (x in [-0.94, -0.82])
    // Gives a clear visual anchor showing where the intact Z-lay begins
    float xWrap = p.x + 0.88;
    if (abs(xWrap) < 0.12) {
        vec2 cYZ = ropeAxisYZ(-0.88);
        float rCyl = length(p.yz - cYZ);
        float turnRib = sin(xWrap * 220.0) * 0.0022;
        float dWrap = max(abs(xWrap) - 0.055, rCyl - (0.178 + turnRib));
        if (dWrap < dBest) {
            dBest = dWrap;
            matId = 10; // whipping twine
            vec2 radial = normalize(p.yz - cYZ + vec2(1e-5));
            fibreTan = normalize(vec3(0.08, -radial.y, radial.x));
            alongYarn = 0.0;
        }
    }

    return dBest;
}

float ropeSDFOnly(vec3 p) {
    int mid; vec3 t; float u;
    return ropeSDF(p, mid, t, u);
}

vec3 ropeNormal(vec3 p) {
    vec2 e = vec2(0.0014, -0.0014);
    return normalize(
        e.xyy * ropeSDFOnly(p + e.xyy) +
        e.yyx * ropeSDFOnly(p + e.yyx) +
        e.yxy * ropeSDFOnly(p + e.yxy) +
        e.xxx * ropeSDFOnly(p + e.xxx)
    );
}

// ------------------------------------------------------------------ Level 3: loose bast whiskers
// Analytic quadratic Bezier whiskers rooted on the 9 yarn surfaces & frayed tips
void evalWhisker(int id, float seed, out vec3 p0, out vec3 p1, out vec3 p2, out float rRoot) {
    float fid = float(id);
    vec3 rA = hash31(fid * 2.17 + seed * 17.3 + 0.9);
    vec3 rB = hash31(fid * 4.91 + seed * 9.1 + 5.3);

    int sIdx = id % 3;
    int yIdx = (id / 3) % 3;
    float xEnd = yarnEndX(sIdx, yIdx, seed);

    // 70% of whiskers erupt from the frayed tips/unravel zone, 30% are short stray fuzz along the rope
    bool isFrayTip = (id < 34);
    float xRoot = isFrayTip
        ? mix(X_UNRAVEL + 0.16, xEnd - 0.03, pow(rA.x, 0.72))
        : mix(-0.76, X_UNRAVEL + 0.14, rA.x);

    vec3 yTan; float yRad;
    vec3 yCen = yarnPos(sIdx, yIdx, xRoot, seed, yTan, yRad);

    // Place root directly on the yarn perimeter (no floating whiskers!)
    vec3 uB = normalize(abs(yTan.y) < 0.9 ? cross(yTan, vec3(0.0, 1.0, 0.0)) : cross(yTan, vec3(0.0, 0.0, 1.0)));
    vec3 vB = cross(yTan, uB);
    float theta = rA.y * TAU;
    vec3 outDir = normalize(cos(theta) * uB + sin(theta) * vB);

    p0 = yCen + outDir * (yRad * 0.88);
    float len = isFrayTip ? mix(0.14, 0.34, rA.z) : mix(0.045, 0.11, rA.z);
    vec3 launch = normalize(yTan * (isFrayTip ? 0.82 : 0.45) + outDir * (isFrayTip ? 0.58 : 0.90));

    p1 = p0 + launch * (len * 0.52) + vec3(0.0, (rB.x - 0.5) * 0.05, (rB.y - 0.5) * 0.05);
    p2 = p0 + launch * len + vec3(0.02, -0.05 * len + (rB.z - 0.5) * 0.09, (rB.x - 0.5) * 0.10);
    p1.yz += looseBend*len*.22;
    p2.yz += looseBend*len*(1.+rB.x);
    rRoot = isFrayTip ? mix(0.0022, 0.0042, rB.y) : mix(0.0014, 0.0024, rB.y);
}

vec3 raySegClosest(vec3 ro, vec3 rd, vec3 a, vec3 b) {
    vec3 ab = b - a;
    vec3 ao = ro - a;
    float ab2 = dot(ab, ab);
    float rdab = dot(rd, ab);
    float rdao = dot(rd, ao);
    float abao = dot(ab, ao);
    float denom = max(ab2 - rdab * rdab, 1e-8);
    float u = clamp((abao - rdab * rdao) / denom, 0.0, 1.0);
    float t = max(u * rdab - rdao, 0.0);
    u = clamp((abao + t * rdab) / max(ab2, 1e-8), 0.0, 1.0);
    vec3 diff = (ro + rd * t) - (a + ab * u);
    return vec3(length(diff), t, u);
}

float fibreCoverage(float dist, float rad, float pxWorld) {
    float halfW = max(rad, 0.55 * pxWorld);
    float edge = (1. - smoothstep(halfW - .65*pxWorld, halfW + .65*pxWorld, dist));
    float thin = clamp((2.0 * rad) / max(pxWorld, 1e-5), 0.0, 1.0);
    return edge * pow(thin, 0.78);
}

// ------------------------------------------------------------------ lighting & shading
struct LightRig {
    vec3 keyDir;  vec3 keyCol;
    vec3 fillDir; vec3 fillCol;
    vec3 rimDir;  vec3 rimCol;
};

LightRig getLightRig() {
    LightRig rig;
    float mKey  = ((uLightMask & 1) != 0) ? 1.0 : 0.0;
    float mFill = ((uLightMask & 2) != 0) ? 1.0 : 0.0;
    float mRim  = ((uLightMask & 4) != 0) ? 1.0 : 0.0;
    float rimBoost = clamp(uInternalLight, 0.0, 2.0);

    if (uLightPreset == 1) {
        // Front / Key
        rig.keyDir  = normalize(vec3(0.38, 0.58, 0.72));
        rig.keyCol  = vec3(1.00, 0.96, 0.90) * 3.1 * mKey;
        rig.fillDir = normalize(vec3(-0.70, 0.30, 0.55));
        rig.fillCol = vec3(0.50, 0.62, 0.80) * 0.50 * mFill;
        rig.rimDir  = normalize(vec3(0.0, 0.2, -1.0));
        rig.rimCol  = vec3(0.0);
    } else if (uLightPreset == 2) {
        // Grazing / Raking (carves deep helical twist valleys & shadows)
        rig.keyDir  = normalize(vec3(0.92, 0.26, 0.28));
        rig.keyCol  = vec3(1.00, 0.90, 0.76) * 3.6 * mKey;
        rig.fillDir = normalize(vec3(-0.65, 0.30, 0.50));
        rig.fillCol = vec3(0.40, 0.52, 0.74) * 0.28 * mFill;
        rig.rimDir  = normalize(vec3(-0.88, 0.22, -0.40));
        rig.rimCol  = vec3(0.85, 0.90, 1.00) * 0.35 * mRim;
    } else if (uLightPreset == 3) {
        // Backlit (dense rope core goes dark silhouette; frayed whiskers ignite golden)
        rig.keyDir  = normalize(vec3(0.15, 0.32, -0.93));
        rig.keyCol  = vec3(1.00, 0.92, 0.78) * (3.4 + 1.5 * rimBoost) * mKey;
        rig.fillDir = normalize(vec3(-0.35, 0.35, 0.85));
        rig.fillCol = vec3(0.45, 0.56, 0.76) * 0.24 * mFill;
        rig.rimDir  = normalize(vec3(-0.45, 0.28, -0.85));
        rig.rimCol  = vec3(0.98, 0.92, 0.82) * (1.4 + 0.8 * rimBoost) * mRim;
    } else if (uLightPreset == 4) {
        vec3 ld = length(uLightDir) > 0.01 ? normalize(uLightDir) : normalize(vec3(0.4, 0.55, 0.7));
        rig.keyDir  = ld;
        rig.keyCol  = vec3(1.00, 0.95, 0.88) * 3.2 * mKey;
        rig.fillDir = normalize(vec3(-ld.x, 0.35, 0.55));
        rig.fillCol = vec3(0.46, 0.58, 0.78) * 0.38 * mFill;
        rig.rimDir  = normalize(vec3(-ld.x * 0.5, 0.30, -0.88));
        rig.rimCol  = vec3(0.95, 0.92, 0.86) * (1.1 * rimBoost) * mRim;
    } else {
        // Hero: warm side-top key + cool fill + golden rim catching frayed broom
        rig.keyDir  = normalize(vec3(0.48, 0.62, 0.62));
        rig.keyCol  = vec3(1.00, 0.94, 0.85) * 3.0 * mKey;
        rig.fillDir = normalize(vec3(-0.72, 0.26, 0.56));
        rig.fillCol = vec3(0.44, 0.58, 0.80) * 0.44 * mFill;
        rig.rimDir  = normalize(vec3(0.28, 0.36, -0.89));
        rig.rimCol  = vec3(1.00, 0.92, 0.78) * (2.2 + 1.1 * rimBoost) * mRim;
    }
    return rig;
}

float ropeShadow(vec3 p, vec3 L) {
    float t = 0.012;
    float res = 1.0;
    for (int i = 0; i < 20; i++) {
        float d = ropeSDFOnly(p + L * t);
        if (d < 0.0008) return 0.04;
        res = min(res, 10.0 * d / t);
        t += clamp(d, 0.010, 0.12);
        if (t > 1.0) break;
    }
    return clamp(res, 0.04, 1.0);
}

float ropeAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.012 * float(i) * float(i);
        float d = ropeSDFOnly(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.6 * occ, 0.08, 1.0);
}

float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 shadeBast(vec3 p, vec3 N, vec3 T, vec3 V, int matId, float alongU, LightRig rig, float ao) {
    vec3 materialPoint=p;
    if(uWindStrength>0. && matId>=1 && matId<=9) {
        int yarn=matId-1;
        float x=mix(X_MIN,yarnEndX(yarn/3,yarn%3,uSeed),alongU);
        vec3 rnd=hash31(float(yarn)*6.13+uSeed*13.1+4.7);
        float unfold=clamp((x-(X_UNRAVEL+.14+.10*rnd.x))/.72,0.,1.);
        materialPoint.yz-=yarnWindOffset(x,unfold*unfold,rnd.x);
    }
    float nFine = vnoise3(materialPoint*38.+vec3(materialPoint.x*16.,0.,0.));
    float yVar = hash11(float(matId) * 3.17 + 0.5);

    // Raw natural hemp bast cellulose albedo (pure diffuse colour, no baked specular)
    vec3 hempA = vec3(0.36, 0.27, 0.16);
    vec3 hempB = vec3(0.49, 0.39, 0.24);
    vec3 albedo = mix(hempA, hempB, clamp(0.45 * yVar + 0.55 * nFine, 0.0, 1.0));
    // Slightly bleached/lighter dry tips at the frayed broom end
    albedo = mix(albedo, vec3(0.55, 0.45, 0.29), smoothstep(0.65, 1.0, alongU) * 0.35);

    if (matId == 10) {
        // Dark tarred whipping twine collar
        albedo = mix(vec3(0.065, 0.052, 0.042), vec3(0.11, 0.085, 0.065), nFine);
    }

    vec3 col = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        vec3 L = (i == 0) ? rig.keyDir : (i == 1 ? rig.fillDir : rig.rimDir);
        vec3 lc = (i == 0) ? rig.keyCol : (i == 1 ? rig.fillCol : rig.rimCol);
        if (dot(lc, lc) < 1e-6) continue;

        float sh = (i == 1) ? (0.45 + 0.55 * ao) : ropeShadow(p + N * 0.004, L);
        float nl = max(dot(N, L), 0.0);
        // Wrapped diffuse models rough fibrous micro-scatter across bast bundles
        float wrap = clamp((dot(N, L) + 0.22) / 1.22, 0.0, 1.0);

        // Anisotropic rough-fibre Kajiya-Kay / Marschner-style tangent sheen
        vec3 H = normalize(L + V);
        float th = dot(T, H);
        float sinTH = sqrt(max(1.0 - th * th, 0.0));
        float roughSpec = pow(sinTH, matId == 10 ? 22.0 : 12.0) * 0.14 * nl;

        // Grazing fuzzy rim sheen on frayed bast surface
        float nv = max(dot(N, V), 0.0);
        float fuzzRim = pow(1.0 - nv, 3.2) * (0.22 + 0.45 * smoothstep(0.55, 1.0, alongU)) * max(dot(N, L) + 0.35, 0.0);

        // Thin-tip backlit warmth
        float tipTrans = smoothstep(0.62, 1.0, alongU) * pow(max(dot(-V, L), 0.0), 3.0) * 0.45 * (matId == 10 ? 0.0 : 1.0);

        col += (albedo * (mix(nl, wrap, 0.35) / PI) * mix(0.25, 1.0, ao)
             + vec3(roughSpec) * vec3(1.0, 0.93, 0.82)
             + albedo * (fuzzRim * 0.55 + tipTrans)) * lc * sh;
    }
    return col;
}

vec3 shadeWhiskerLight(vec3 T, vec3 V, vec3 L, vec3 lCol, float sh) {
    if (dot(lCol, lCol) < 1e-6) return vec3(0.0);
    float sI = clamp(dot(L, T), -1.0, 1.0);
    float sR = clamp(dot(V, T), -1.0, 1.0);
    float th = 0.5 * (asin(sI) + asin(sR));
    float td = 0.5 * (asin(sI) - asin(sR));
    vec3 Lp = L - T * sI;
    vec3 Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-8)), -1.0, 1.0);
    float chalf = sqrt(0.5 + 0.5 * cphi);
    float shalf = sqrt(0.5 - 0.5 * cphi);
    float cd = max(cos(td), 0.28);
    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float norm = cI / (cd * cd);

    float F = 0.042 + 0.958 * pow(1.0 - cd * chalf, 5.0);
    float beta = 0.24; // rough bast cellulose
    vec3 tint = vec3(0.74, 0.58, 0.36);

    vec3 R  = vec3(F * 0.24 * chalf * gaussLobe(th, beta)) * norm;
    vec3 TT = (1.0 - F) * (1.0 - F) * tint * 0.72 * (exp(-4.5 * chalf * chalf) * 0.55 + pow(shalf, 8.0) * 1.3) * gaussLobe(th, 0.85 * beta) * norm;
    vec3 diff = tint * 0.26 * cI;
    return ((R + diff) * sh + TT * mix(0.28, 1.0, sh)) * lCol;
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    prepareRopeWind();
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / max(uResolution.y, 1.0);
    vec3 ro = uCamPos;
    vec3 fw = normalize(uCamTarget - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    float fovRad = radians(uCamFov > 1.0 ? uCamFov : 35.0);
    float fLen = 0.5 / tan(0.5 * fovRad);
    vec3 rd = normalize(fw * fLen + rt * uv.x + up * uv.y);
    float pxScale = (2.0 * tan(0.5 * fovRad)) / max(uResolution.y, 1.0);

    LightRig rig = getLightRig();

    // Neutral dark warm-charcoal studio backdrop
    vec3 bg = mix(vec3(0.018, 0.018, 0.021), vec3(0.036, 0.037, 0.043), clamp(uv.y + 0.5, 0.0, 1.0));
    bg *= clamp(1.0 - 0.22 * dot(uv, uv), 0.6, 1.0);

    // 1. Raymarch 9-yarn hierarchical rope SDF
    float tHit = 1e5;
    int matId = 0;
    vec3 hitTan = vec3(1.0, 0.0, 0.0);
    float alongU = 0.0;
    bool hit = false;

    // Bounding sphere around rope
    vec3 oc = ro - vec3(0.0, -0.02, 0.0);
    float b = dot(oc, rd);
    float c = dot(oc, oc) - pow(1.48+length(ropeBend)+1.7*length(looseBend),2.);
    if (b * b - c > 0.0) {
        float t = max(0.01, -b - sqrt(b * b - c));
        float tMax = -b + sqrt(b * b - c);
        for (int i = 0; i < 96; i++) {
            vec3 p = ro + rd * t;
            int mid; vec3 ft; float au;
            float d = ropeSDF(p, mid, ft, au);
            if (d < 0.0007) {
                tHit = t;
                matId = mid;
                hitTan = ft;
                alongU = au;
                hit = true;
                break;
            }
            t += d * 0.78;
            if (t > tMax) break;
        }
    }

    vec3 baseCol = bg;
    vec3 bestNorm = vec3(0.0);
    float bestAO = 1.0;
    float bestId = 0.0;
    if (hit) {
        vec3 pHit = ro + rd * tHit;
        bestNorm = ropeNormal(pHit);
        bestAO = ropeAO(pHit, bestNorm);
        baseCol = shadeBast(pHit, bestNorm, hitTan, -rd, matId, alongU, rig, bestAO);
        bestId = float(matId) / 11.0;
    }

    // 2. Analytic Level-3 loose bast-cellulose whiskers (with energy-preserving coverage)
    vec3 accumW = vec3(0.0);
    float alphaW = 0.0;
    float bestTW = tHit;
    if (b * b - c > 0.0) {
        vec3 V = -rd;
        for (int i = 0; i < NUM_WHISKERS; i++) {
            vec3 p0, p1, p2;
            float rRoot;
            evalWhisker(i, uSeed, p0, p1, p2, rRoot);

            // Evaluate 3 segments along the quadratic Bezier whisker
            float bestD = 1e5, bestTS = 1e5, bestS = 0.0;
            vec3 bestTDir = vec3(1.0, 0.0, 0.0);
            vec3 qPrev = p0;
            for (int seg = 1; seg <= 3; seg++) {
                float s1 = float(seg) / 3.0;
                float om = 1.0 - s1;
                vec3 qCur = om * om * p0 + 2.0 * om * s1 * p1 + s1 * s1 * p2;
                vec3 res = raySegClosest(ro, rd, qPrev, qCur);
                if (res.x < bestD) {
                    bestD = res.x;
                    bestTS = res.y;
                    bestS = mix(float(seg - 1) / 3.0, s1, res.z);
                    bestTDir = normalize(qCur - qPrev + vec3(1e-6));
                }
                qPrev = qCur;
            }

            if (bestTS < tHit) {
                float rad = rRoot * mix(1.0, 0.20, bestS);
                float cov = fibreCoverage(bestD, rad, bestTS * pxScale);
                if (cov > 0.005) {
                    vec3 pW = ro + rd * bestTS;
                    float shK = ropeShadow(pW, rig.keyDir);
                    float shR = ropeShadow(pW, rig.rimDir);
                    vec3 wCol = shadeWhiskerLight(bestTDir, V, rig.keyDir,  rig.keyCol,  shK)
                              + shadeWhiskerLight(bestTDir, V, rig.fillDir, rig.fillCol, 0.85)
                              + shadeWhiskerLight(bestTDir, V, rig.rimDir,  rig.rimCol,  shR);
                    float w = cov * (1.0 - alphaW * 0.72);
                    accumW += wCol * w;
                    alphaW = clamp(alphaW + cov * (1.0 - alphaW), 0.0, 1.0);
                    if (bestTS < bestTW && cov > 0.25) {
                        bestTW = bestTS;
                        bestNorm = bestTDir;
                        bestId = 0.92;
                    }
                }
            }
        }
    }

    vec3 col = baseCol * (1.0 - alphaW) + accumW;

    if (uDebugMode == 1) {
        vec3 nVis = (hit || alphaW > 0.1) ? bestNorm * 0.5 + 0.5 : vec3(0.05);
        fragColor = vec4(nVis, 1.0);
        return;
    } else if (uDebugMode == 2) {
        vec3 idCol = bestId > 0.0 ? 0.5 + 0.45 * cos(TAU * (bestId + vec3(0.0, 0.33, 0.67))) : vec3(0.04);
        fragColor = vec4(idCol, 1.0);
        return;
    } else if (uDebugMode == 3) {
        fragColor = vec4(vec3(hit ? bestAO : 0.04, alphaW, hit ? alongU : 0.0), 1.0);
        return;
    }

    float expScale = uExposure > 0.05 ? uExposure : 1.0;
    col = acesToneMap(max(col * expScale, 0.0));
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
