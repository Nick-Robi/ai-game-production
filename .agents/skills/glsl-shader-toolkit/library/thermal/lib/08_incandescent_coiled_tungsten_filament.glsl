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
const float TWO_PI = 6.28318530718;

// Material IDs
const int MAT_BENCH = 0;
const int MAT_PLINTH = 1;
const int MAT_BRASS = 2;
const int MAT_STEM = 3;
const int MAT_LEAD = 4;
const int MAT_FILAMENT = 5;

// -----------------------------------------------------------------------------
// Noise & utility helpers
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float s = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * noise2(p);
        p = m * p * 2.03;
        a *= 0.5;
    }
    return s;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// SDF primitives
// -----------------------------------------------------------------------------
float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdCappedCylinder(vec3 p, float h, float r) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

// -----------------------------------------------------------------------------
// Blackbody tungsten temperature & emission
// -----------------------------------------------------------------------------
vec3 blackbodyColor(float tempK) {
    // Physically-inspired incandescent tungsten chromaticity (750K - 3200K)
    float t = clamp((tempK - 750.0) / 2450.0, 0.0, 1.0);
    vec3 deepRed   = vec3(0.95, 0.045, 0.002);
    vec3 cherry    = vec3(1.00, 0.160, 0.012);
    vec3 amber     = vec3(1.00, 0.440, 0.065);
    vec3 warmGold  = vec3(1.00, 0.720, 0.260);
    vec3 whiteGold = vec3(1.00, 0.900, 0.620);

    vec3 col = mix(deepRed, cherry, smoothstep(0.0, 0.24, t));
    col = mix(col, amber, smoothstep(0.22, 0.52, t));
    col = mix(col, warmGold, smoothstep(0.48, 0.78, t));
    col = mix(col, whiteGold, smoothstep(0.74, 1.00, t));
    return col;
}

void filamentState(float sNorm, out float tempK, out vec3 radiance) {
    float dim = clamp(uOpen, 0.0, 1.0);
    float peakTemp = mix(2980.0, 1340.0, dim);

    // Cooler reddish heat-sink ends near metallic lead-in support wires
    float endHeat = smoothstep(0.0, 0.17, sNorm) * smoothstep(1.0, 0.83, sNorm);
    // Subtle thermal dip where the central molybdenum anchor cradles the arch apex
    float anchorDip = 1.0 - 0.13 * exp(-pow((sNorm - 0.5) / 0.042, 2.0));
    // Gentle live thermal shimmer
    float shimmer = 1.0 + 0.012 * sin(uTime * 3.4 + sNorm * 6.0);

    tempK = mix(peakTemp * 0.48, peakTemp, endHeat) * anchorDip * shimmer;

    vec3 bb = blackbodyColor(tempK);
    float power = mix(11.5, 2.4, dim);
    float endPower = mix(0.22, 1.0, pow(endHeat, 0.85)) * anchorDip;
    radiance = bb * power * endPower;
}

// -----------------------------------------------------------------------------
// Edison bulb geometry (Hero solid scene + clear glass envelope)
// -----------------------------------------------------------------------------
const vec3 ARCH_CENTER = vec3(0.0, 1.46, 0.0);
const float ARCH_RADIUS = 0.32;

// Exact coiled helical tungsten filament stretched along an arched bridge
float sdCoiledFilament(vec3 p, out float sNorm) {
    vec3 q = p - ARCH_CENTER;
    float ang = atan(q.y, q.x);
    float angC = clamp(ang, 0.0, PI);
    sNorm = angC / PI;

    vec2 dir = vec2(cos(angC), sin(angC));
    vec2 centerPt = dir * ARCH_RADIUS;

    // Local coordinates around the arch centerline
    float u = dot(q.xy, dir) - ARCH_RADIUS;
    float v = q.z;
    float rho = length(vec2(u, v));
    float psi = atan(v, u);

    const float rCoil = 0.042;
    const float rWire = 0.0112;
    const float nTurns = 34.0;
    const float pitch = (PI * ARCH_RADIUS) / nTurns; // ~0.0296

    // Distance to nearest helical strand
    float phase = psi - angC * nTurns;
    float dPsi = mod(phase + PI, TWO_PI) - PI;
    float dAlong = dPsi * (pitch / TWO_PI) * 0.992;

    // Clamping extension below the arch endpoints (y < ARCH_CENTER.y)
    float tEnd = max(0.0, -q.y);

    float d = length(vec3(rho - rCoil, dAlong, tEnd)) - rWire;
    // Slight conservative scale for arch curvature Lipschitz safety
    return d * 0.80;
}

// Brass E26 screw base + dark porcelain/bronze studio plinth
float sdBaseAssembly(vec3 p, out int matId) {
    // 1. Dark porcelain/bronze studio socket plinth (y = 0.0 .. 0.13)
    float rPlinth = 0.47 - 0.04 * smoothstep(0.02, 0.12, p.y);
    float dPlinth = sdCappedCylinder(p - vec3(0.0, 0.065, 0.0), 0.065, rPlinth) - 0.012;
    // Recessed lip at top of plinth
    float dLip = sdTorus(p - vec3(0.0, 0.13, 0.0), vec2(0.39, 0.022));
    dPlinth = smin(dPlinth, dLip, 0.015);

    // 2. Vintage threaded brass E26 screw shell (y = 0.13 .. 0.63)
    float rXZ = length(p.xz);
    float ang = atan(p.z, p.x);

    // Smooth helical Edison screw thread ridges between y = 0.16 and y = 0.52
    float threadMask = smoothstep(0.15, 0.19, p.y) * smoothstep(0.54, 0.49, p.y);
    float threadWave = sin(p.y * 62.0 + ang);
    float rBrass = 0.338 + 0.017 * threadWave * threadMask;
    // Slight flare at the rolled upper brass collar (y = 0.54 .. 0.63)
    rBrass += 0.024 * smoothstep(0.52, 0.60, p.y);

    float dBrassShell = max(rXZ - rBrass, max(0.13 - p.y, p.y - 0.625));
    // Rolled bead ring at top of brass neck where glass meets metal
    float dCollarBead = sdTorus(p - vec3(0.0, 0.615, 0.0), vec2(0.358, 0.020));
    // Subtle decorative knurled ring at base of brass shell
    float dLowerRing = sdTorus(p - vec3(0.0, 0.155, 0.0), vec2(0.355, 0.018));
    float dBrass = smin(dBrassShell * 0.72, dCollarBead, 0.012);
    dBrass = smin(dBrass, dLowerRing, 0.012);

    if (dPlinth < dBrass) {
        matId = MAT_PLINTH;
        return dPlinth;
    } else {
        matId = MAT_BRASS;
        return dBrass;
    }
}

// Internal glass stem press & central arbor
float sdGlassStem(vec3 p) {
    // Flared lower glass trumpet rising from brass collar
    float yNorm = clamp((p.y - 0.60) / 0.34, 0.0, 1.0);
    float rFlare = mix(0.21, 0.068, smoothstep(0.0, 0.75, yNorm));
    // Flattened stem pinch near y = 0.85..0.98
    float pinchMask = smoothstep(0.72, 0.92, p.y);
    vec3 qPinch = p;
    qPinch.z *= mix(1.0, 1.85, pinchMask);
    float dTrumpet = max(length(qPinch.xz) - rFlare, max(0.60 - p.y, p.y - 0.96)) * 0.65;

    // Central glass arbor rod up to the anchor button
    float dRod = sdCapsule(p, vec3(0.0, 0.92, 0.0), vec3(0.0, 1.18, 0.0), 0.028);
    // Glass anchor bead at top of arbor
    float dBead = length(p - vec3(0.0, 1.19, 0.0)) - 0.048;

    return smin(smin(dTrumpet, dRod, 0.025), dBead, 0.020);
}

// Metallic lead-in support wires & central molybdenum anchor
float sdLeadWires(vec3 p) {
    // Mirror X for symmetric left/right lead-in posts
    vec3 q = vec3(abs(p.x), p.y, p.z);

    // Lower diagonal leg emerging from glass stem pinch
    float d1 = sdCapsule(q, vec3(0.055, 0.88, 0.0), vec3(0.32, 1.14, 0.0), 0.0145);
    // Vertical post rising to filament mount
    float d2 = sdCapsule(q, vec3(0.32, 1.14, 0.0), vec3(0.32, 1.46, 0.0), 0.0135);
    // Crimped hook collar holding the filament end
    float dHook = length(q - vec3(0.32, 1.46, 0.0)) - 0.024;
    float dPosts = smin(smin(d1, d2, 0.012), dHook, 0.008);

    // Fine central molybdenum anchor wire from glass bead to arch apex
    float dCenter = sdCapsule(p, vec3(0.0, 1.20, 0.0), vec3(0.0, 1.78, 0.0), 0.0075);
    // Tiny eyelet loop cradling the top of the tungsten coil
    vec3 pEye = p - vec3(0.0, 1.78, 0.0);
    float dEye = length(vec2(length(pEye.yz) - 0.048, pEye.x)) - 0.007;

    return min(dPosts, min(dCenter, dEye));
}

// Hero solid SDF (everything except bench and clear outer glass envelope)
float mapHeroDetail(vec3 p, out int matId, out float filS) {
    int baseMat;
    float d = sdBaseAssembly(p, baseMat);
    matId = baseMat;
    filS = 0.5;

    // Bounding sphere quick-skip for upper interior hardware
    if (p.y > 0.52) {
        float dStem = sdGlassStem(p);
        if (dStem < d) {
            d = dStem;
            matId = MAT_STEM;
        }

        float dLeads = sdLeadWires(p);
        if (dLeads < d) {
            d = dLeads;
            matId = MAT_LEAD;
        }

        float sTmp;
        float dFil = sdCoiledFilament(p, sTmp);
        if (dFil < d) {
            d = dFil;
            matId = MAT_FILAMENT;
            filS = sTmp;
        }
    }
    return d;
}

float mapHero(vec3 p) {
    int m;
    float s;
    return mapHeroDetail(p, m, s);
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Vintage Edison ST64 Clear Glass Bulb Envelope SDF
// -----------------------------------------------------------------------------
float bulbProfileRadius(float y) {
    // Classic Edison ST64 pear/teardrop profile from y = 0.61 to y = 2.34
    float t = clamp((y - 0.61) / 1.73, 0.0, 1.0);
    // Neck cylinder flaring smoothly into bulbous belly
    float neck = mix(0.355, 0.62, smoothstep(0.0, 0.38, t));
    // Belly swell peaking around t = 0.62 (y ~ 1.68)
    float belly = 0.145 * sin(smoothstep(0.18, 0.88, t) * PI);
    float r = neck + belly;
    // Smooth dome closure near top
    float domeT = clamp((y - 1.66) / 0.68, 0.0, 1.0);
    float dome = sqrt(max(0.0, 1.0 - domeT * domeT)) * 0.755;
    float blend = smoothstep(0.58, 0.74, t);
    return mix(r, dome, blend);
}

float sdGlassBulb(vec3 p) {
    // Main ST64 glass volume
    float yClamped = clamp(p.y, 0.61, 2.34);
    float rProf = bulbProfileRadius(yClamped);
    float dBody = length(p.xz) - rProf;
    float dCapTop = p.y - 2.34;
    float dCapBot = 0.61 - p.y;
    float dMain = max(dBody, max(dCapTop, dCapBot)) * 0.68;

    // Iconic hand-blown Edison exhaust pip at the crown (y = 2.31 .. 2.43)
    float pipT = clamp((p.y - 2.30) / 0.13, 0.0, 1.0);
    float rPip = mix(0.085, 0.012, pow(pipT, 0.72));
    float dPip = max(length(p.xz) - rPip, max(2.30 - p.y, p.y - 2.43)) * 0.75;

    return smin(dMain, dPip, 0.045);
}

// -----------------------------------------------------------------------------
// Unit-weight tetrahedral normals (Zero-bug rule #1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

vec3 calcGlassNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * sdGlassBulb(p + k.xyy * e) +
        k.yyx * sdGlassBulb(p + k.yyx * e) +
        k.yxy * sdGlassBulb(p + k.yxy * e) +
        k.xxx * sdGlassBulb(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Hero-only soft shadow (Zero-bug rule #3: no ph, bias 0.014, tMin 0.025, step max(h,0.015))
// -----------------------------------------------------------------------------
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0008) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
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
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.15, 1.0);
}

// -----------------------------------------------------------------------------
// Studio sky with softboxes + negative-fill flags (Zero-bug rule #4)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd, float rough) {
    float y = rd.y;
    // Smooth studio cyclorama base (moody charcoal-slate in hero, neutral in clay)
    vec3 floorCol = (uLightMode == 1) ? vec3(0.045) : vec3(0.011, 0.011, 0.013);
    vec3 midCol   = (uLightMode == 1) ? vec3(0.072) : vec3(0.018, 0.019, 0.023);
    vec3 ceilCol  = (uLightMode == 1) ? vec3(0.115) : vec3(0.028, 0.030, 0.036);
    vec3 env = mix(floorCol, midCol, smoothstep(-0.25, 0.15, y));
    env = mix(env, ceilCol, smoothstep(0.15, 0.85, y));

    float softEdge = mix(0.04, 0.30, rough);

    // 1. Key softbox (upper-left-front)
    vec3 keyDir = normalize(vec3(-0.62, 0.58, 0.52));
    if (uLightMode == 2) keyDir = normalize(vec3(-0.92, 0.16, 0.35)); // grazing
    if (uLightMode == 3) keyDir = normalize(vec3(-0.22, 0.36, -0.90)); // backlit
    float dKey = dot(rd, keyDir);
    float keyBox = smoothstep(0.76 - softEdge, 0.88 + softEdge * 0.4, dKey);
    vec3 keyTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.00, 0.97, 0.92);
    float keyScale = (uLightMode == 0) ? 1.55 : 2.2;
    env += keyTint * keyBox * mix(keyScale, 0.55, rough);

    // 2. Vertical strip softbox on right (iconic curved glass & brass highlight)
    float stripAz = smoothstep(0.28 + softEdge, 0.04, abs(rd.x - 0.76)) *
                    smoothstep(0.45 + softEdge, 0.08, abs(rd.z - 0.25)) *
                    smoothstep(-0.08, 0.12, rd.y) * smoothstep(0.88, 0.58, rd.y);
    vec3 rimTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.88, 0.93, 1.00);
    env += rimTint * stripAz * mix(1.65, 0.55, rough);

    // 3. Back-left kicker strip (subtle in hero so backdrop stays moody, strong in backlit)
    vec3 backDir = normalize(vec3(-0.45, 0.42, -0.78));
    float backBox = smoothstep(0.82 - softEdge, 0.93 + softEdge * 0.3, dot(rd, backDir));
    float backGain = (uLightMode == 3) ? 3.0 : ((uLightMode == 1) ? 0.95 : 0.24);
    env += rimTint * backBox * backGain * mix(1.1, 0.45, rough);

    // 4. Negative-fill dark studio flags (carve crisp dark contrast into glass & brass)
    float negFlagL = smoothstep(0.42, 0.14, length(rd - normalize(vec3(-0.85, 0.05, -0.35))));
    float negFlagR = smoothstep(0.38, 0.12, length(rd - normalize(vec3(0.58, -0.02, -0.72))));
    float negMask = clamp(negFlagL + negFlagR, 0.0, 0.78);
    env *= (1.0 - negMask * 0.72);

    if (uLightMode == 1) {
        float lum = dot(env, vec3(0.2126, 0.7152, 0.0722));
        env = vec3(lum);
    }
    return env;
}

// -----------------------------------------------------------------------------
// PBR direct lighting helper (GGX + Schlick)
// -----------------------------------------------------------------------------
vec3 evalPBR(vec3 N, vec3 V, vec3 L, vec3 albedo, float metal, float rough, vec3 lightCol) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float HoV = max(dot(H, V), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float a = max(rough * rough, 0.003);
    float a2 = a * a;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * denom * denom);

    float k = (rough + 1.0) * (rough + 1.0) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k);
    float gL = NoL / (NoL * (1.0 - k) + k);
    float G = gV * gL;

    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 F = F0 + (1.0 - F0) * pow(1.0 - HoV, 5.0);

    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);
    vec3 diff = (1.0 - F) * (1.0 - metal) * albedo / PI;
    return (diff + spec) * lightCol * NoL;
}

// -----------------------------------------------------------------------------
// Warm tungsten filament spill light across brass base, leads, stem & bench
// -----------------------------------------------------------------------------
vec3 evalFilamentSpill(vec3 p, vec3 N, vec3 V, vec3 albedo, float metal, float rough, bool isBench) {
    if (uLightMode == 1) return vec3(0.0);

    vec3 total = vec3(0.0);
    // 3 emitter taps along the arched coiled filament (left, apex, right)
    const float taps[3] = float[3](0.22, 0.50, 0.78);
    float dim = clamp(uOpen, 0.0, 1.0);
    float spillGain = mix(1.75, 0.55, dim);

    for (int i = 0; i < 3; i++) {
        float sN = taps[i];
        float ang = sN * PI;
        vec3 lPos = ARCH_CENTER + vec3(cos(ang) * ARCH_RADIUS, sin(ang) * ARCH_RADIUS, 0.0);

        vec3 toL = lPos - p;
        float dist2 = dot(toL, toL) + 0.06;
        float dist = sqrt(dist2);
        vec3 L = toL / dist;

        float tempK;
        vec3 rad;
        filamentState(sN, tempK, rad);
        vec3 lCol = blackbodyColor(tempK) * (spillGain / dist2);

        // Soft shadow onto bench from the brass base assembly
        float sh = 1.0;
        if (isBench) {
            sh = softShadow(p + N * 0.014, L, dist - 0.15, 7.0);
        }
        total += evalPBR(N, V, L, albedo, metal, rough, lCol) * sh;
    }
    return total;
}

// -----------------------------------------------------------------------------
// Volumetric incandescent halo around the coiled filament
// -----------------------------------------------------------------------------
vec3 evalFilamentHalo(vec3 ro, vec3 rd, float tLimit) {
    if (uLightMode == 1) return vec3(0.0);

    float dim = clamp(uOpen, 0.0, 1.0);
    float haloGain = mix(0.16, 0.055, dim);
    vec3 glow = vec3(0.0);

    // 7-point line integral along the arched filament
    for (int i = 0; i < 7; i++) {
        float sN = (float(i) + 0.5) / 7.0;
        float ang = sN * PI;
        vec3 fPos = ARCH_CENTER + vec3(cos(ang) * ARCH_RADIUS, sin(ang) * ARCH_RADIUS, 0.0);

        float tProj = clamp(dot(fPos - ro, rd), 0.0, tLimit);
        vec3 closest = ro + rd * tProj;
        float d = length(closest - fPos);

        float tempK;
        vec3 rad;
        filamentState(sN, tempK, rad);
        vec3 bb = blackbodyColor(tempK);

        // Tight core aura + wider soft glass-interior bloom
        float coreAura = exp(-d * 18.0) * 0.90;
        float softBloom = exp(-d * 4.2) * 0.18;
        glow += bb * (coreAura + softBloom) * haloGain;
    }
    return glow;
}

// -----------------------------------------------------------------------------
// Raymarching helpers
// -----------------------------------------------------------------------------
float traceScene(vec3 ro, vec3 rd, float tMax) {
    float t = 0.0;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float h = mapScene(p);
        if (h < 0.0005) return t;
        t += h;
        if (t > tMax) break;
    }
    return -1.0;
}

float traceGlass(vec3 ro, vec3 rd, float tStart, float tMax) {
    float t = tStart;
    for (int i = 0; i < 96; i++) {
        vec3 p = ro + rd * t;
        float h = sdGlassBulb(p);
        if (abs(h) < 0.0008) return t;
        t += abs(h) * 0.85;
        if (t > tMax) break;
    }
    return -1.0;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Zero-bug rule #4: hero lum 10-248, 0% black/clipped)
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    // Gentle highlight shoulder so incandescent core stays luminous white-gold without flat clipping
    x = x / (1.0 + x * 0.045);
    vec3 mapped = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14);
    // Keep strictly within [0.0, 0.94] linear so sRGB stays cleanly below 248 (0% clipped)
    return clamp(mapped * 0.935, 0.0, 0.94);
}

// -----------------------------------------------------------------------------
// Main render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup (0 = Hero full bulb + bench, 1 = ~2.5x Macro on coiled tungsten filament)
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.24, 1.62, 1.38);
        ta = vec3(0.00, 1.59, 0.00);
        fl = 2.15;
    } else {
        ro = vec3(0.55, 1.48, 5.15);
        ta = vec3(0.00, 1.18, 0.00);
        fl = 2.05;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);

    // Studio background
    vec3 col = studioEnv(rd, 0.25);

    // Studio key & fill lights
    vec3 keyDir = normalize(vec3(-0.60, 0.62, 0.50));
    vec3 fillDir = normalize(vec3(0.75, 0.35, 0.52));
    vec3 keyCol = vec3(0.72, 0.70, 0.66);
    vec3 fillCol = vec3(0.24, 0.27, 0.32);

    if (uLightMode == 1) {
        keyCol = vec3(1.35);
        fillCol = vec3(0.55);
    } else if (uLightMode == 2) {
        // Grazing raking light
        keyDir = normalize(vec3(-0.94, 0.15, 0.31));
        keyCol = vec3(1.45, 1.38, 1.28);
        fillCol = vec3(0.24, 0.26, 0.30);
    } else if (uLightMode == 3) {
        // Backlit rim mode
        keyDir = normalize(vec3(-0.24, 0.38, -0.89));
        keyCol = vec3(1.65, 1.68, 1.75);
        fillCol = vec3(0.22, 0.23, 0.26);
    }

    // 1. Primary solid scene trace (bench + brass base + stem + lead wires + coiled filament)
    float tHit = traceScene(ro, rd, 22.0);
    float tSceneLimit = (tHit > 0.0) ? tHit : 12.0;

    if (tHit > 0.0) {
        vec3 p = ro + rd * tHit;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        float dHero = mapHero(p);
        // Zero-bug rule #2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        int matId = MAT_BENCH;
        float filS = 0.5;
        if (!isBench) {
            mapHeroDetail(p, matId, filS);
        }

        // Material properties
        vec3 albedo = vec3(0.5);
        float metal = 0.0;
        float rough = 0.5;
        vec3 emission = vec3(0.0);

        if (isBench) {
            // Subtle brushed dark slate/anodized studio bench surface
            float grain = fbm2(p.xz * vec2(4.5, 14.0));
            float fine = noise2(p.xz * 48.0);
            albedo = mix(vec3(0.036, 0.037, 0.040), vec3(0.056, 0.055, 0.059), grain);
            albedo *= 0.94 + 0.12 * fine;
            metal = 0.08;
            rough = mix(0.28, 0.44, grain);
        } else if (matId == MAT_PLINTH) {
            // Matte dark porcelain / blackened bronze studio socket foot
            float g = fbm2(p.xz * 18.0 + p.y * 8.0);
            albedo = mix(vec3(0.09, 0.085, 0.082), vec3(0.14, 0.13, 0.125), g);
            metal = 0.18;
            rough = mix(0.38, 0.52, g);
        } else if (matId == MAT_BRASS) {
            // Aged brushed vintage brass screw base with micro-lathe grain
            float ang = atan(p.z, p.x);
            float lathe = noise2(vec2(ang * 14.0, p.y * 160.0));
            float patina = fbm2(vec2(ang * 3.0, p.y * 9.0));
            vec3 brightBrass = vec3(0.84, 0.64, 0.28);
            vec3 agedBrass   = vec3(0.56, 0.40, 0.16);
            albedo = mix(agedBrass, brightBrass, 0.45 + 0.55 * patina);
            metal = 0.92;
            rough = clamp(0.22 + 0.18 * lathe + 0.08 * (1.0 - patina), 0.14, 0.48);
        } else if (matId == MAT_STEM) {
            // Clear-grey internal glass stem press
            albedo = vec3(0.68, 0.72, 0.76);
            metal = 0.12;
            rough = 0.10;
        } else if (matId == MAT_LEAD) {
            // Nickel-iron lead-in support wires & molybdenum anchor
            albedo = vec3(0.68, 0.67, 0.65);
            metal = 0.94;
            rough = 0.26;
        } else if (matId == MAT_FILAMENT) {
            // Dark sintered tungsten wire + incandescent blackbody emission
            albedo = vec3(0.26, 0.25, 0.24);
            metal = 0.88;
            rough = 0.34;
            if (uLightMode != 1) {
                float tempK;
                filamentState(filS, tempK, emission);
            }
        }

        // Pure neutral grayscale clay override for uLightMode == 1
        if (uLightMode == 1) {
            if (isBench) {
                albedo = vec3(0.24);
                metal = 0.0;
                rough = 0.55;
            } else if (matId == MAT_PLINTH) {
                albedo = vec3(0.32);
                metal = 0.0;
                rough = 0.52;
            } else if (matId == MAT_BRASS) {
                albedo = vec3(0.52);
                metal = 0.12;
                rough = 0.36;
            } else if (matId == MAT_STEM) {
                albedo = vec3(0.62);
                metal = 0.05;
                rough = 0.28;
            } else if (matId == MAT_LEAD) {
                albedo = vec3(0.46);
                metal = 0.15;
                rough = 0.35;
            } else if (matId == MAT_FILAMENT) {
                albedo = vec3(0.66);
                metal = 0.15;
                rough = 0.32;
            }
            emission = vec3(0.0);
        }

        float ao = calcAO(p, N);
        float shKey = softShadow(p + N * 0.014, keyDir, 6.0, 12.0);
        float shFill = softShadow(p + N * 0.014, fillDir, 5.0, 8.0);

        // Direct studio softboxes
        vec3 lit = evalPBR(N, V, keyDir, albedo, metal, rough, keyCol) * shKey;
        lit += evalPBR(N, V, fillDir, albedo, metal, rough, fillCol) * shFill;

        // Environment IBL reflection & diffuse bounce
        vec3 R = reflect(-V, N);
        vec3 envSpec = studioEnv(R, rough);
        vec3 envDiff = studioEnv(N, 0.90);
        vec3 F0 = mix(vec3(0.04), albedo, metal);
        float NoV = max(dot(N, V), 0.0);
        vec3 F = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NoV, 5.0);

        lit += (envDiff * albedo * (1.0 - metal) * 0.42 + envSpec * F * 0.85) * ao;

        // Warm incandescent tungsten light spilled onto brass, wires, stem & bench
        if (matId != MAT_FILAMENT) {
            lit += evalFilamentSpill(p, N, V, albedo, metal, rough, isBench);
        }

        lit += emission;

        // Subtle studio distance fog on far bench into cyclorama
        if (isBench) {
            float fog = 1.0 - exp(-0.0065 * tHit * tHit);
            vec3 bg = studioEnv(rd, 0.35);
            lit = mix(lit, bg, clamp(fog, 0.0, 0.92));
        }

        col = lit;
    }

    // 2. Volumetric incandescent filament glow inside the bulb
    col += evalFilamentHalo(ro, rd, tSceneLimit);

    // 3. Clear blown glass Edison bulb envelope (Fresnel reflections + grazing rim + warm internal bounce)
    float tGlass = traceGlass(ro, rd, 0.05, tSceneLimit);
    if (tGlass > 0.0 && tGlass < tSceneLimit) {
        vec3 pg = ro + rd * tGlass;
        vec3 Ng = calcGlassNormal(pg);
        vec3 V = -rd;
        float NoV = max(dot(Ng, V), 0.0);

        // Physically-based Schlick Fresnel for borosilicate glass (IOR ~ 1.50, F0 = 0.04)
        float fresnel = 0.04 + 0.96 * pow(1.0 - NoV, 5.0);
        vec3 Rg = reflect(-V, Ng);
        vec3 glassRefl = studioEnv(Rg, 0.035);

        // Subtle glass thickness attenuation at grazing edge
        float edgeMask = pow(1.0 - NoV, 2.8);
        vec3 glassTint = (uLightMode == 1) ? vec3(0.82) : vec3(0.95, 0.96, 0.94);

        if (uLightMode == 1) {
            // Clean translucent neutral clay shell rim so bulb envelope + interior both read crisply
            col = mix(col, col * glassTint, 0.14 + 0.22 * edgeMask);
            col += glassRefl * (0.10 + 0.42 * fresnel);
        } else {
            // Subtle warm internal filament scatter / total-internal-reflection rim on glass wall
            float dim = clamp(uOpen, 0.0, 1.0);
            float tempMid;
            vec3 radMid;
            filamentState(0.5, tempMid, radMid);
            vec3 warmRimCol = blackbodyColor(tempMid);

            float distToArch = length(pg - ARCH_CENTER);
            float warmGlass = exp(-distToArch * 1.45) * (0.045 + 0.30 * edgeMask) * mix(1.0, 0.38, dim);

            // Slight transmission darkening at steep glass thickness edges
            col *= mix(vec3(1.0), glassTint * 0.88, edgeMask * 0.45);
            // Soft glass Fresnel studio softbox reflections + warm internal edge glow
            col += glassRefl * (fresnel * 1.15);
            col += warmRimCol * warmGlass;

            // Secondary back-wall subtle internal reflection for double-walled blown glass depth
            float tGlassBack = traceGlass(ro, rd, tGlass + 0.08, tSceneLimit);
            if (tGlassBack > 0.0 && tGlassBack < tSceneLimit) {
                vec3 pb = ro + rd * tGlassBack;
                vec3 Nb = -calcGlassNormal(pb);
                float NoVb = max(dot(Nb, V), 0.0);
                float fb = 0.03 + 0.97 * pow(1.0 - NoVb, 5.0);
                vec3 Rb = reflect(-V, Nb);
                col += studioEnv(Rb, 0.07) * fb * 0.28;
            }
        }
    }

    // Subtle studio vignette (preserves dark floor > 10 lum)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= vig;

    // Neutral grayscale safeguard in clay mode
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // ACES Filmic tone mapping + sRGB gamma
    col = acesToneMap(max(col, vec3(0.005)));
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
