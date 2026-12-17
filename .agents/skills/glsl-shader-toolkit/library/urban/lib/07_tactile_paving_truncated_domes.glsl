#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// 07_tactile_paving_truncated_domes.glsl
// Museum-grade 3D ADA/transit safety-yellow tactile warning paving tile
// with 5x5 truncated-cone blister domes, concentric anti-slip micro-rings,
// dirt-darkened annular collar crevices, matte-polymer grit, and uOpen aging.
// ============================================================================

const float PI = 3.14159265359;
const float TILE_HALF = 0.54;
const float TILE_H = 0.055;
const float DOME_PITCH = 0.19;
const float DOME_H = 0.036;

// --- Deterministic Hashes & Procedural Noise ---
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

float noise2D(vec2 p) {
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
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 5; i++) {
        v += a * noise2D(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

// Fine polymer grit (multi-scale micro-speckle)
float gritNoise(vec2 p) {
    float n1 = noise2D(p * 110.0);
    float n2 = noise2D(p * 260.0 + vec2(13.7, 9.2));
    float n3 = noise2D(p * 520.0 + vec2(41.3, 27.1));
    return n1 * 0.45 + n2 * 0.35 + n3 * 0.20;
}

// Directional shoe-scuff / abrasion micro-streaks
float scuffNoise(vec2 p) {
    mat2 r1 = mat2(0.866, 0.5, -0.5, 0.866);
    mat2 r2 = mat2(0.643, -0.766, 0.766, 0.643);
    vec2 p1 = r1 * p;
    vec2 p2 = r2 * p;
    float s1 = noise2D(vec2(p1.x * 16.0, p1.y * 120.0));
    float s2 = noise2D(vec2(p2.x * 22.0, p2.y * 150.0));
    return max(s1, s2 * 0.85);
}

// --- SDF Primitives & Smooth Ops ---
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

float sdRoundBox(vec3 p, vec3 b, float r) {
    return sdBox(p, b) - r;
}

// Exact capped cone centered at y = 0, height 2*h, bottom radius r1, top radius r2
float sdCappedCone(vec3 p, float h, float r1, float r2) {
    vec2 q = vec2(length(p.xz), p.y);
    vec2 k1 = vec2(r2, h);
    vec2 k2 = vec2(r2 - r1, 2.0 * h);
    vec2 ca = vec2(q.x - min(q.x, (q.y < 0.0) ? r1 : r2), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / dot(k2, k2), 0.0, 1.0);
    float s = (cb.x < 0.0 && ca.y < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(dot(ca, ca), dot(cb, cb)));
}

// --- Hero SDF: ADA Truncated-Dome Tactile Warning Tile ---
float mapHero(vec3 p) {
    // Fast conservative bounding box early-out
    float dBound = sdBox(p - vec3(0.0, 0.055, 0.0), vec3(0.58, 0.080, 0.58));
    if (dBound > 0.05) return dBound;

    float age = clamp(uOpen, 0.0, 1.0);

    // 1. Base tile slab resting on y = 0.0, top deck at y = TILE_H (0.055)
    // Rounded slab with subtle beveled ADA anti-trip perimeter ramp
    float dSlab = sdRoundBox(p - vec3(0.0, 0.0275, 0.0), vec3(TILE_HALF - 0.005, 0.0235, TILE_HALF - 0.005), 0.004);

    // Chamfered outer perimeter bevel (slopes inward near top edge)
    float edgeDist = max(abs(p.x), abs(p.z));
    float dBevel = (edgeDist - (TILE_HALF - 0.002) + (p.y - 0.020) * 0.42) * 0.91;
    dSlab = smax(dSlab, dBevel, 0.0045);

    // Subtle molded perimeter border channel around the 5x5 dome field
    float borderGrooveR = abs(edgeDist - 0.478);
    float borderGroove = 0.0032 * exp(-borderGrooveR * borderGrooveR / (0.0055 * 0.0055));
    float deckMask = smoothstep(0.032, TILE_H, p.y);
    dSlab += borderGroove * deckMask;

    // 4 subtle recessed corner anchor bosses
    vec2 cPos = abs(p.xz) - vec2(0.500);
    float cRad = length(cPos);
    float anchorRecess = 0.0028 * smoothstep(0.015, 0.007, cRad) * deckMask;
    dSlab += anchorRecess;

    // 2. 5x5 Regular Grid of 3D Truncated-Cone Warning Blister Domes
    vec2 domeId = clamp(round(p.xz / DOME_PITCH), -2.0, 2.0);
    vec2 qxz = p.xz - domeId * DOME_PITCH;
    float r = length(qxz);

    // Subtle per-dome micro-variation in crest wear when aged
    float domeRand = hash12(domeId + vec2(7.3, 19.1));
    float crestWear = age * (0.35 + 0.65 * domeRand);

    // Slightly worn/flattened top height on heavily trafficked domes
    float domeHalfH = (DOME_H * 0.5) - crestWear * 0.0014;
    float domeCenterY = TILE_H + domeHalfH - 0.0025;
    float rBase = 0.0565;
    float rTop = 0.0335;
    float coneRound = 0.0042 + crestWear * 0.0012;

    float dDome = sdCappedCone(vec3(qxz.x, p.y - domeCenterY, qxz.y), domeHalfH, rBase, rTop) - coneRound;

    // Subtle concentric anti-slip micro-rings molded on the dome top face
    float topMask = smoothstep(TILE_H + DOME_H - 0.010, TILE_H + DOME_H - 0.001, p.y)
                  * smoothstep(0.0365, 0.030, r)
                  * smoothstep(0.004, 0.009, r);
    // 3 crisp concentric rings; slightly softened on worn tops with uOpen
    float ringWave = sin(r * 620.0 - 1.2);
    float ringAmp = 0.00085 * mix(1.0, 0.42, crestWear);
    dDome -= ringWave * ringAmp * topMask;

    // Subtle molded concentric collar groove around each dome base on the deck
    float collarDist = r - 0.0625;
    float collarGroove = 0.0036 * exp(-(collarDist * collarDist) / (0.0046 * 0.0046));
    // Slight raised outer micro-lip around the collar
    float lipDist = r - 0.0695;
    float collarLip = 0.0007 * exp(-(lipDist * lipDist) / (0.0038 * 0.0038));
    dSlab += (collarGroove - collarLip) * deckMask;

    // Combine slab and domes with a tight molded polymer root fillet
    float dTile = smin(dSlab, dDome, 0.0032);

    // Subtle micro-molded anti-slip stipple on the flat field (kept small for exact marching)
    float fieldMask = smoothstep(0.066, 0.078, r) * smoothstep(0.470, 0.455, edgeDist) * deckMask;
    if (fieldMask > 0.01) {
        vec2 stip = abs(fract(p.xz * 48.0) - 0.5);
        float diamond = smoothstep(0.32, 0.08, stip.x + stip.y);
        dTile -= diamond * 0.00045 * fieldMask;
    }

    return dTile;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// --- Rule (1): Unit-weight Tetrahedral Normals ---
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.00075;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// --- Rule (3): Clean Hero-Only Soft Shadow (no ph!) ---
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.002 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// --- Ambient Occlusion ---
float calcAO(vec3 pos, vec3 nor) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 6; i++) {
        float h = 0.008 + 0.024 * float(i);
        float d = mapScene(pos + h * nor);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 3.3 * occ, 0.06, 1.0);
}

// --- Studio Environment: Softboxes + Negative-Fill Flags ---
vec3 evalStudioEnv(vec3 rd, float rough) {
    float y = rd.y;
    vec3 baseSky;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio environment
        baseSky = mix(vec3(0.045), vec3(0.13), smoothstep(-0.2, 0.75, y));
    } else if (uLightMode == 2) {
        // Grazing mode: deeper studio surround so raking key carves relief
        baseSky = mix(vec3(0.030, 0.033, 0.040), vec3(0.09, 0.095, 0.11), smoothstep(-0.2, 0.8, y));
    } else if (uLightMode == 3) {
        // Backlit mode: moody front studio with bright rear cyclorama
        baseSky = mix(vec3(0.035, 0.038, 0.045), vec3(0.11, 0.115, 0.13), smoothstep(-0.2, 0.8, y));
    } else {
        // Hero mode: high-contrast architectural studio
        baseSky = mix(vec3(0.035, 0.038, 0.045), vec3(0.115, 0.122, 0.135), smoothstep(-0.2, 0.75, y));
    }

    float blur = mix(0.04, 0.35, rough);

    // Overhead main studio softbox
    float topBox = smoothstep(0.58 - blur, 0.84 + blur * 0.2, dot(rd, normalize(vec3(0.18, 0.94, 0.28))));
    // Key side softbox
    vec3 keyBoxDir = (uLightMode == 2) ? normalize(vec3(0.92, 0.24, 0.30))
                   : (uLightMode == 3) ? normalize(vec3(-0.30, 0.45, -0.84))
                   : normalize(vec3(0.68, 0.58, 0.44));
    float keyBox = smoothstep(0.70 - blur, 0.91 + blur * 0.15, dot(rd, keyBoxDir));

    // Cool/neutral fill strip softbox
    vec3 fillBoxDir = normalize(vec3(-0.78, 0.42, 0.46));
    float fillBox = smoothstep(0.65 - blur, 0.90 + blur * 0.15, dot(rd, fillBoxDir));

    // Rim strip softbox
    vec3 rimBoxDir = normalize(vec3(-0.25, 0.42, -0.87));
    float rimBox = smoothstep(0.72 - blur, 0.93 + blur * 0.12, dot(rd, rimBoxDir));

    // Negative-fill flags (dark studio absorption panels for crisp sculptural modeling)
    float negFlag1 = smoothstep(0.66, 0.90, dot(rd, normalize(vec3(-0.82, 0.12, -0.52))));
    float negFlag2 = smoothstep(0.70, 0.92, dot(rd, normalize(vec3(0.45, 0.08, -0.88))));

    vec3 topCol  = (uLightMode == 1) ? vec3(0.55) : vec3(0.58, 0.57, 0.55);
    vec3 keyCol  = (uLightMode == 1) ? vec3(1.15) : vec3(1.22, 1.14, 1.02);
    vec3 fillCol = (uLightMode == 1) ? vec3(0.24) : vec3(0.22, 0.26, 0.34);
    vec3 rimCol  = (uLightMode == 1) ? vec3(0.85) : vec3(0.90, 0.93, 1.00);

    vec3 env = baseSky;
    env += topBox * topCol * (uLightMode == 2 ? 0.22 : 0.42);
    env += keyBox * keyCol * (uLightMode == 3 ? 1.45 : 1.05);
    env += fillBox * fillCol * (uLightMode == 2 ? 0.18 : 0.35);
    env += rimBox * rimCol * (uLightMode == 3 ? 1.35 : 0.48);

    // Apply strong negative-fill flags for sculptural contrast
    env *= (1.0 - 0.80 * negFlag1) * (1.0 - 0.65 * negFlag2);

    // Soft studio bench bounce below horizon
    float groundMask = smoothstep(0.05, -0.25, y);
    vec3 groundCol = (uLightMode == 1) ? vec3(0.055) : vec3(0.06, 0.058, 0.054);
    env = mix(env, groundCol, groundMask * 0.82);

    return env;
}

// --- PBR GGX Microfacet BRDF ---
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-5);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL;
}

// --- High-Frequency Polymer Grit & Scuff Normal Perturbation ---
vec3 perturbTileNormal(vec3 p, vec3 N, float wearMask, float grimeMask, float domeCrestMask) {
    float eps = 0.0018;
    // Fine matte-polymer grit (reduced slightly on burnished worn crests)
    float gritAmp = mix(0.055, 0.022, wearMask * domeCrestMask);
    gritAmp = mix(gritAmp, 0.075, grimeMask);

    float g0 = gritNoise(p.xz);
    float gx = gritNoise(p.xz + vec2(eps, 0.0));
    float gz = gritNoise(p.xz + vec2(0.0, eps));

    // Directional micro-scratches on worn dome crests
    float s0 = scuffNoise(p.xz);
    float sx = scuffNoise(p.xz + vec2(eps * 1.4, 0.0));
    float sz = scuffNoise(p.xz + vec2(0.0, eps * 1.4));
    float scratchAmp = 0.045 * wearMask * (0.35 + 0.65 * domeCrestMask);

    vec3 dGrit = vec3((g0 - gx) / eps, 0.0, (g0 - gz) / eps) * gritAmp * 0.014;
    vec3 dScuff = vec3((s0 - sx) / eps, 0.0, (s0 - sz) / eps) * scratchAmp * 0.012;

    return normalize(N + dGrit + dScuff);
}

// --- ACES Filmic Tone Mapping ---
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// --- Studio Lighting Setup per uLightMode ---
void getLightRig(out vec3 lKeyDir, out vec3 lKeyCol,
                 out vec3 lFillDir, out vec3 lFillCol,
                 out vec3 lRimDir, out vec3 lRimCol) {
    if (uLightMode == 1) {
        // Pure neutral grayscale studio rig
        lKeyDir  = normalize(vec3(0.64, 0.68, 0.40));
        lKeyCol  = vec3(2.65);
        lFillDir = normalize(vec3(-0.74, 0.45, 0.48));
        lFillCol = vec3(0.28);
        lRimDir  = normalize(vec3(-0.30, 0.52, -0.80));
        lRimCol  = vec3(0.85);
    } else if (uLightMode == 2) {
        // Grazing raking side light to showcase 3D truncated domes & micro-rings
        lKeyDir  = normalize(vec3(0.92, 0.24, 0.30));
        lKeyCol  = vec3(3.45, 3.20, 2.88);
        lFillDir = normalize(vec3(-0.75, 0.48, 0.42));
        lFillCol = vec3(0.22, 0.25, 0.32);
        lRimDir  = normalize(vec3(-0.40, 0.35, -0.85));
        lRimCol  = vec3(0.78, 0.84, 0.94);
    } else if (uLightMode == 3) {
        // Backlit rim showcase with soft studio bounce fill
        lKeyDir  = normalize(vec3(-0.32, 0.46, -0.83));
        lKeyCol  = vec3(3.35, 3.22, 3.04);
        lFillDir = normalize(vec3(0.55, 0.50, 0.66));
        lFillCol = vec3(0.36, 0.40, 0.48);
        lRimDir  = normalize(vec3(0.68, 0.38, -0.62));
        lRimCol  = vec3(1.18, 1.12, 1.02);
    } else {
        // Hero mode: punchy key + restrained cool fill + crisp rim for deep sculptural relief
        lKeyDir  = normalize(vec3(0.66, 0.66, 0.40));
        lKeyCol  = vec3(2.88, 2.68, 2.40);
        lFillDir = normalize(vec3(-0.74, 0.46, 0.46));
        lFillCol = vec3(0.24, 0.29, 0.38);
        lRimDir  = normalize(vec3(-0.28, 0.52, -0.80));
        lRimCol  = vec3(0.92, 0.96, 1.04);
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4 (all 4 corners framed), uCamMode 1 = ~2.5x Macro
    float slowDrift = sin(uTime * 0.18) * 0.035;
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on a cluster of truncated domes
        ro = vec3(0.44 + slowDrift * 0.4, 0.33, 0.52);
        ta = vec3(0.08, 0.068, 0.08);
        fl = 2.45;
    } else {
        // Hero 3/4 elevated studio product framing (pulled back so all 4 corners fit cleanly)
        ro = vec3(1.38 + slowDrift, 1.10, 1.54);
        ta = vec3(0.0, 0.042, 0.0);
        fl = 2.18;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Raymarching
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col = evalStudioEnv(rd, 0.35);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule (2): Exact bench vs hero classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;
        float ao = calcAO(p, N);

        vec3 lKeyDir, lKeyCol, lFillDir, lFillCol, lRimDir, lRimCol;
        getLightRig(lKeyDir, lKeyCol, lFillDir, lFillCol, lRimDir, lRimCol);

        // Rule (3): Hero-only soft shadow with bias p + N * 0.014
        float shKey = softShadow(p + N * 0.014, lKeyDir, 3.5, 10.0);
        float shRim = softShadow(p + N * 0.014, lRimDir, 3.5, 8.0);

        vec3 albedo;
        float rough;
        vec3 F0 = vec3(0.04);

        if (isBench) {
            // Studio architectural concrete/slate bench surface
            float benchGrain = fbm2(p.xz * 4.5);
            float fineGrain = gritNoise(p.xz * 0.6);
            vec3 benchBase = (uLightMode == 1)
                ? vec3(0.175)
                : vec3(0.175, 0.178, 0.184);
            albedo = benchBase * (0.88 + 0.22 * benchGrain + 0.06 * fineGrain);
            rough = clamp(0.68 + 0.14 * benchGrain - 0.08 * fineGrain, 0.45, 0.90);

            // Subtle micro-bump on studio bench
            float epsB = 0.004;
            float b0 = gritNoise(p.xz * 0.7);
            float bx = gritNoise((p.xz + vec2(epsB, 0.0)) * 0.7);
            float bz = gritNoise((p.xz + vec2(0.0, epsB)) * 0.7);
            N = normalize(N + vec3(b0 - bx, 0.0, b0 - bz) * 0.18);

            // Direct + IBL shading on bench
            vec3 direct = evalDirectLight(N, V, lKeyDir, lKeyCol, albedo, rough, F0) * shKey
                        + evalDirectLight(N, V, lFillDir, lFillCol, albedo, rough, F0) * (0.65 + 0.35 * ao)
                        + evalDirectLight(N, V, lRimDir, lRimCol, albedo, rough, F0) * shRim;

            vec3 R = reflect(-V, N);
            vec3 envDiff = evalStudioEnv(N, 0.90);
            vec3 envSpec = evalStudioEnv(R, rough);
            float NoV = max(dot(N, V), 0.001);
            vec3 F = F_Schlick(NoV, F0);
            vec3 ibl = (envDiff * albedo * (1.0 - F) + envSpec * F * (1.0 - rough * 0.65)) * ao;

            // Subtle warm safety-yellow color bleed from the tile onto the nearby bench
            float tileDist = max(abs(p.x) - TILE_HALF, abs(p.z) - TILE_HALF);
            float bounceMask = exp(-max(tileDist, 0.0) * 5.2) * (1.0 - smoothstep(0.0, 0.35, max(tileDist, 0.0)));
            vec3 yellowBounce = (uLightMode == 1) ? vec3(0.18) : vec3(0.45, 0.31, 0.03);
            ibl += yellowBounce * bounceMask * 0.11 * ao;

            col = direct + ibl;

            // Seamless studio cyclorama distance fade
            float distFade = smoothstep(2.4, 9.5, length(p.xz));
            vec3 bgCol = evalStudioEnv(rd, 0.40);
            col = mix(col, bgCol, distFade);
        } else {
            // --- Hero Material: ADA Safety-Yellow Tactile Polymer Tile ---
            float age = clamp(uOpen, 0.0, 1.0);

            vec2 domeId = clamp(round(p.xz / DOME_PITCH), -2.0, 2.0);
            vec2 qxz = p.xz - domeId * DOME_PITCH;
            float r = length(qxz);
            float domeRand = hash12(domeId + vec2(3.1, 11.7));

            // Geometric masks for realistic weathering & wear placement
            float edgeDist = max(abs(p.x), abs(p.z));
            float domeCrestMask = smoothstep(TILE_H + DOME_H * 0.55, TILE_H + DOME_H - 0.002, p.y)
                                * smoothstep(0.048, 0.022, r);
            float domeShoulderMask = smoothstep(TILE_H + 0.006, TILE_H + DOME_H * 0.85, p.y)
                                   * smoothstep(0.062, 0.032, r);

            // Annular collar crevice around each dome base
            float collarRing = exp(-pow((r - 0.062) / 0.011, 2.0)) * smoothstep(TILE_H + 0.014, TILE_H - 0.002, p.y);
            // Perimeter border groove crevice
            float borderCrevice = exp(-pow((edgeDist - 0.478) / 0.010, 2.0)) * smoothstep(TILE_H + 0.006, TILE_H - 0.004, p.y);

            // Multi-scale organic grime & wear noise
            float macroGrime = fbm2(p.xz * 3.8 + vec2(2.4, 5.1));
            float microGrit = gritNoise(p.xz);
            float scuff = scuffNoise(p.xz + domeId * 0.37);

            // Crevice dirt accumulation (present subtly at uOpen=0, heavy street grime at uOpen=1)
            float baseCrevice = (collarRing * 0.92 + borderCrevice * 0.72);
            float aoCrevice = smoothstep(0.88, 0.38, ao);
            float grimeLevel = mix(0.22, 1.0, age);
            float grimeMask = clamp(
                (baseCrevice * (0.65 + 0.65 * macroGrime) + aoCrevice * 0.42 * macroGrime) * grimeLevel
                + age * 0.24 * smoothstep(0.45, 0.85, macroGrime) * (1.0 - domeShoulderMask),
                0.0, 1.0
            );

            // Worn pale scuffed dome crests (foot traffic abrasion)
            float footPath = 0.55 + 0.45 * sin(p.x * 2.2 - p.z * 1.7 + 0.8);
            float wearBase = mix(0.16, 0.95, age) * (0.65 + 0.35 * domeRand) * footPath;
            float crestWear = clamp(
                domeCrestMask * wearBase * (0.58 + 0.55 * scuff)
                + domeShoulderMask * age * 0.25 * smoothstep(0.55, 0.92, scuff),
                0.0, 1.0
            );

            // Subtle dark rubber shoe-heel scuff streaks on aged tiles
            float rubberStreak = smoothstep(0.76, 0.94, scuffNoise(p.xz * 0.55 + vec2(4.2, -1.8)))
                               * age * 0.42 * (0.35 + 0.65 * domeShoulderMask);

            // Perturb normal with fine matte-polymer grit & abrasion scratches
            N = perturbTileNormal(p, N, crestWear, grimeMask, domeCrestMask);

            // Calibrated linear safety-yellow polymer colors
            vec3 safetyYellow = vec3(0.76, 0.43, 0.015);
            // Subtle warm-ochre molding variation + micro-grit tonal speckle
            vec3 freshPolymer = safetyYellow * (0.93 + 0.13 * microGrit);
            // Slightly deeper ochre in concentric ring troughs
            float ringTrough = smoothstep(TILE_H + DOME_H - 0.008, TILE_H + DOME_H - 0.001, p.y)
                             * smoothstep(0.036, 0.028, r)
                             * clamp(-sin(r * 620.0 - 1.2) * 0.5 + 0.5, 0.0, 1.0);
            freshPolymer *= (1.0 - ringTrough * mix(0.10, 0.28, age));

            // Pale abraded/chalky scuffed polymer on worn dome crests
            vec3 wornCrestCol = vec3(0.80, 0.70, 0.40) * (0.92 + 0.14 * scuff);

            // Street grime (asphalt/brake-dust/soot warm charcoal-brown)
            vec3 grimeCol = mix(vec3(0.042, 0.038, 0.032), vec3(0.088, 0.078, 0.062), microGrit);
            vec3 rubberCol = vec3(0.040, 0.038, 0.036);

            albedo = mix(freshPolymer, wornCrestCol, crestWear * 0.78);
            albedo = mix(albedo, grimeCol, grimeMask * 0.90);
            albedo = mix(albedo, rubberCol, rubberStreak * 0.55);

            // Subtle bevel edge highlight wear on tile perimeter
            float rimEdge = smoothstep(TILE_HALF - 0.035, TILE_HALF - 0.006, edgeDist) * smoothstep(0.030, TILE_H, p.y);
            albedo = mix(albedo, wornCrestCol, rimEdge * age * 0.35 * scuff);

            // Force pure neutral clay-gray albedo in uLightMode == 1
            if (uLightMode == 1) {
                albedo = vec3(0.45);
            }

            // Roughness: matte grit polymer (0.50-0.64), slightly burnished on worn dome rims (0.32-0.44),
            // dusty & matte in grime crevices (0.78-0.90)
            rough = mix(0.54, 0.62, microGrit);
            rough = mix(rough, 0.34 + 0.10 * scuff, crestWear * 0.75);
            rough = mix(rough, 0.84, grimeMask);
            rough = clamp(rough, 0.24, 0.92);

            // Dielectric polymer F0 (slightly lower in dusty grime)
            F0 = vec3(mix(0.042, 0.025, grimeMask));

            // Direct lighting
            vec3 direct = evalDirectLight(N, V, lKeyDir, lKeyCol, albedo, rough, F0) * shKey
                        + evalDirectLight(N, V, lFillDir, lFillCol, albedo, rough, F0) * (0.25 + 0.75 * ao)
                        + evalDirectLight(N, V, lRimDir, lRimCol, albedo, rough, F0) * shRim;

            // Studio IBL reflections + restrained diffuse irradiance for crisp shadow depth
            vec3 R = reflect(-V, N);
            vec3 envDiff = evalStudioEnv(N, 0.92);
            vec3 envSpec = evalStudioEnv(R, rough);
            float NoV = max(dot(N, V), 0.001);
            vec3 F = F_Schlick(NoV, F0);
            float specOcc = mix(ao, 1.0, 0.28);
            vec3 ibl = envDiff * 0.52 * albedo * (1.0 - F) * ao
                     + envSpec * F * (1.0 - rough * 0.50) * specOcc;

            // Subtle warm subsurface/inter-reflection lift inside yellow dome field (neutral in mode 1)
            vec3 bounceTint = (uLightMode == 1) ? vec3(0.08) : vec3(0.22, 0.16, 0.04);
            vec3 domeBounce = albedo * bounceTint * (1.0 - ao) * (1.0 - grimeMask) * 0.24;

            col = direct + ibl + domeBounce;
        }
    }

    // Gentle studio vignette (subtle, never crushes shadows)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.78, 1.0);

    // Exposure & ACES filmic tone mapping
    col *= 0.90;
    col = acesToneMap(col);

    // Enforce pure neutral monochrome output in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
