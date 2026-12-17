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

// -----------------------------------------------------------------------------
// Hash & Noise Utilities
// -----------------------------------------------------------------------------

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

vec3 hash32(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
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

float noise3(vec3 p) {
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

const mat2 ROT2 = mat2(0.80, -0.60, 0.60, 0.80);

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = ROT2 * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm2Fine(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; i++) {
        v += a * noise2(p);
        p = ROT2 * p * 2.07 + vec2(11.3, 23.9);
        a *= 0.5;
    }
    return v;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// Crater & Sifted Flour Bed Procedural Field
// -----------------------------------------------------------------------------

struct CraterField {
    float height;
    float uRad;        // normalized crater radius
    float rayStrength; // radial ejecta intensity
    float slumpMask;   // terraced slump wall indicator
    float compactMask; // compressed impact floor indicator
    float bedMask;     // 0 on bench, 1 on flour bed
};

// Periodic angular noise on the unit circle for seamless radial ejecta rays
float radialRayPattern(vec2 dir, float r, float openAmt) {
    // Slight curved warp along radius so rays feel ballistic yet softly dispersed
    vec2 wDir = normalize(dir + 0.08 * vec2(
        noise2(dir * 3.2 + r * 0.9) - 0.5,
        noise2(dir * 3.2 - r * 0.9 + 9.4) - 0.5
    ));

    // Primary feathery ejecta spokes (7..11 main rays)
    float p1 = noise2(wDir * 4.5 + vec2(2.3, 5.1));
    float p2 = noise2(wDir * 9.5 + vec2(11.7, 3.8));
    float primary = pow(clamp((p1 * 0.65 + p2 * 0.35 - 0.36) * 2.35, 0.0, 1.0), 1.85);

    // Secondary fine radial striations
    float s1 = noise2(wDir * 19.0 + vec2(4.1, 14.2) + r * 0.35);
    float s2 = noise2(wDir * 34.0 + vec2(8.6, 21.5));
    float fine = pow(clamp((s1 * 0.6 + s2 * 0.4 - 0.42) * 2.4, 0.0, 1.0), 1.6);

    // Subtle radial break-up / ballistic clumps along ray length
    float streakBreak = 0.65 + 0.35 * noise2(wDir * 7.0 + vec2(r * 3.8, -r * 2.4));

    return (primary * 0.78 + fine * 0.38) * streakBreak * mix(0.75, 1.25, openAmt);
}

CraterField evalCraterField(vec2 xz) {
    CraterField cf;
    float openAmt = clamp(uOpen, 0.0, 1.0);

    // Crater parameters driven by uOpen
    float craterR = mix(0.42, 0.56, openAmt);
    float craterDepth = mix(0.24, 0.42, openAmt);
    float rimGain = mix(0.115, 0.215, openAmt);
    float rayReach = mix(1.05, 1.72, openAmt);

    float r = length(xz);
    vec2 dir = (r > 1e-4) ? (xz / r) : vec2(1.0, 0.0);

    // Organic sifted mound boundary (soft irregular pillowy flour bed)
    float angWarp = fbm2(dir * 2.1 + vec2(3.4, 7.2));
    float bedR = 1.44 + 0.16 * (angWarp - 0.5) + 0.06 * openAmt;

    // Smooth sifted flour pillow profile
    float bedNorm = r / bedR;
    float pillow = pow(clamp(1.0 - bedNorm * bedNorm, 0.0, 1.0), 0.72);
    float baseUndulation = (fbm2(xz * 1.65 + vec2(1.7, 4.3)) - 0.5) * 0.045;
    float baseBed = 0.31 * pillow + baseUndulation * smoothstep(1.05, 0.25, bedNorm);

    // Slight organic non-circularity for the impact crater rim
    float rimPerturb = 1.0
        + 0.045 * (noise2(dir * 2.4 + vec2(6.1, 1.9)) - 0.5)
        + 0.032 * (noise2(dir * 5.8 + vec2(14.3, 8.7)) - 0.5);
    float u = r / (craterR * rimPerturb);
    cf.uRad = u;

    // 1. Crisp spherical impact bowl
    float bowlMask = smoothstep(1.04, 0.94, u);
    float uClamped = min(u, 1.0);
    float sphereBowl = -craterDepth * pow(max(0.0, 1.0 - uClamped * uClamped), 0.82);

    // Subtle compacted floor dimple & micro-compression ring at very bottom
    float floorRipple = 0.008 * exp(-u * u * 16.0) * cos(u * 18.0);
    float bowl = (sphereBowl + floorRipple) * bowlMask;
    cf.compactMask = smoothstep(0.62, 0.15, u);

    // 2. Raised overturned rim collar
    float rimCenter = 1.03;
    float rimDelta = u - rimCenter;
    float rimWidth = (rimDelta < 0.0) ? 0.22 : mix(0.36, 0.48, openAmt);
    float rimCrest = rimGain * exp(-pow(rimDelta / rimWidth, 1.75));
    // Natural rim height undulation around circumference
    float rimVar = 0.82 + 0.36 * fbm2(dir * 3.5 + vec2(9.2, 2.8));
    rimCrest *= rimVar;

    // 3. Terraced rim slumps (crescentic stepped collapse ledges on inner crater wall)
    float slumpZone = smoothstep(0.52, 0.72, u) * smoothstep(1.12, 0.92, u);
    float slumpLobe = smoothstep(0.28, 0.78, fbm2(dir * 3.4 + vec2(5.7, 11.4)));
    float stepPhase = (u - 0.60) * mix(16.0, 21.0, openAmt)
                    + (fbm2(xz * 4.2 + vec2(2.1, 6.8)) - 0.5) * 2.4;
    // Sawtooth-like cohesive terrace shelf: steep scarp + flatter slump tread
    float terraceWave = sin(stepPhase) + 0.35 * sin(2.0 * stepPhase - 0.6);
    float slumpHeight = 0.017 * (0.65 + 0.55 * openAmt) * slumpZone * (0.45 + 0.75 * slumpLobe) * terraceWave;
    cf.slumpMask = slumpZone * (0.4 + 0.6 * slumpLobe);

    // 4. Radial ejecta rays (3D ridges streaming outward from rim crest)
    float rayPat = radialRayPattern(dir, r, openAmt);
    float rayStart = smoothstep(0.88, 1.10, u);
    float rayDecay = exp(-max(0.0, r - craterR * 1.02) / (rayReach * 0.55));
    float rayMask = rayStart * rayDecay * smoothstep(rayReach + 0.35, rayReach * 0.45, r);
    float rayRidge = rayPat * rayMask * mix(0.032, 0.072, openAmt);
    cf.rayStrength = rayPat * rayMask;

    // Combine macroscopic bed height
    float h = baseBed + bowl + rimCrest + slumpHeight + rayRidge;

    // 5. Fine cohesive sifted powder relief (soft pillowy clumping + powdery micro-texture)
    float activeMask = smoothstep(bedR + 0.25, bedR - 0.18, r);
    float microClump = (fbm2(xz * 8.5 + vec2(4.2, 9.1)) - 0.5) * 0.014;
    float fineGrain = (noise2(xz * 26.0 + vec2(1.5, 7.3)) - 0.5) * 0.0038;
    // Slightly smoother where compacted by impactor, rougher on rim slumps & ejecta
    float roughScale = mix(1.0, 0.45, cf.compactMask) + 0.45 * cf.slumpMask + 0.35 * cf.rayStrength;
    h += (microClump + fineGrain) * roughScale * activeMask;

    // Taper cleanly to bench outside the bed + ejecta skirt
    float skirtEdge = smoothstep(bedR + 0.12 + 0.32 * cf.rayStrength, bedR - 0.16, r);
    cf.bedMask = skirtEdge;

    // Ensure the powder bed drops smoothly below y=0 outside its organic boundary
    float edgeDrop = (1.0 - skirtEdge) * (-0.06);
    h = max(h, 0.012 * cf.rayStrength) * skirtEdge + edgeDrop;

    // Keep crater floor from punching below the slate bench unless deeply opened
    h = max(h, -0.055 + 0.06 * skirtEdge);
    if (skirtEdge > 0.5) {
        h = max(h, 0.014);
    }

    cf.height = h;
    return cf;
}

// Fast height-only evaluation for raymarching
float evalBedHeight(vec2 xz) {
    return evalCraterField(xz).height;
}

// -----------------------------------------------------------------------------
// Soft Cohesive Micro-Clumps & Powder Crumbles (3D Voronoi Scatter)
// -----------------------------------------------------------------------------

float evalCrumblesLayer(vec3 p, float bedH, float cellScale, float maxRad, float seedOffset, float openAmt) {
    vec2 g = p.xz * cellScale;
    vec2 id = floor(g);
    vec2 gv = fract(g);

    float dMin = 1e5;
    float craterR = mix(0.42, 0.56, openAmt);

    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 offs = vec2(float(x), float(y));
            vec2 cid = id + offs;
            vec3 rnd = hash32(cid + seedOffset);

            // World-space center of candidate crumble
            vec2 cXZ = (cid + 0.18 + 0.64 * rnd.xy) / cellScale;
            float rCenter = length(cXZ);
            float u = rCenter / craterR;

            // Density peaks around the overturned rim, slump ledges, and outer ejecta apron
            float rimProb = exp(-pow((u - 1.18) / 0.55, 2.0));
            float innerSlumpProb = 0.45 * exp(-pow((u - 0.78) / 0.18, 2.0));
            float apronProb = 0.55 * smoothstep(2.05, 0.95, rCenter) * smoothstep(0.70, 1.15, u);
            float prob = clamp(rimProb * 0.78 + innerSlumpProb + apronProb * (0.55 + 0.35 * openAmt), 0.0, 0.95);

            if (rnd.z > prob) continue;

            // Compute true ground elevation at clump center (prevents slope-shearing on steep crater walls)
            float localH = max(0.0, evalBedHeight(cXZ));
            float rad = maxRad * (0.42 + 0.58 * fract(rnd.z * 17.3));
            // Slightly oblate, soft cohesive flour crumble resting in the powder
            vec3 cPos = vec3(cXZ.x, localH + rad * 0.42, cXZ.y);
            vec3 q = p - cPos;
            q.y *= 1.32; // gently flattened by gravity

            // Organic lumpy pebble distortion
            float lump = 1.0 + 0.22 * sin(q.x * 55.0 + rnd.x * TAU) * cos(q.z * 55.0 + rnd.y * TAU);
            float dSphere = (length(q) - rad * lump) * 0.65;
            dMin = min(dMin, dSphere);
        }
    }
    return dMin;
}

// Hero-only SDF (flour bed + cohesive micro-clumps & crumbles)
float mapHero(vec3 p) {
    float rXZ = length(p.xz);
    // Cheap bounding volume for distant rays
    if (rXZ > 2.35 || p.y > 1.15) {
        return max(rXZ - 2.25, p.y - 0.95);
    }

    float h = evalBedHeight(p.xz);
    // Conservative Lipschitz factor for steep terraced crater walls (especially uOpen=1)
    float dBed = (p.y - h) * 0.38;

    // Evaluate cohesive powder crumbles only inside a tight shell around the bed/bench
    float d = dBed;
    if (p.y < h + 0.11 && p.y > -0.04 && rXZ < 1.98) {
        float openAmt = clamp(uOpen, 0.0, 1.0);
        // Medium cohesive flour clumps along rim & ejecta
        float dMed = evalCrumblesLayer(p, h, 5.2, 0.036, 11.7, openAmt);
        // Fine scattered powder crumbles
        float dFine = evalCrumblesLayer(p, h, 10.5, 0.017, 43.1, openAmt);
        float dCrumbles = min(dMed, dFine);

        // Soft cohesive blend where sitting on flour, crisper contact on bare slate bench
        float blendK = (h > 0.005) ? 0.016 : 0.004;
        d = smin(dBed, dCrumbles, blendK);
    }

    return d;
}

// Full scene SDF (Hero + dark slate studio bench at y = 0.0)
float mapScene(vec3 p) {
    float dHero = mapHero(p);
    float dBench = p.y;
    return min(dHero, dBench);
}

// -----------------------------------------------------------------------------
// Normals, Raymarching, Soft Shadows & Ambient Occlusion
// -----------------------------------------------------------------------------

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormalHero(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

float raymarch(vec3 ro, vec3 rd, float tMax) {
    float t = 0.0;
    for (int i = 0; i < 180; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00055 * (1.0 + t * 0.25)) return t;
        t += d;
        if (t > tMax) break;
    }
    return -1.0;
}

// Rule (3): Clean hero-only soft shadow (res = min(res, k*h/t), no ph formula)
float softShadowHero(vec3 p, vec3 N, vec3 L, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 3.2) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.018 + 0.036 * float(i) * float(i) * 0.25;
        float d = mapScene(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.35 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment Sky (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------

vec3 studioEnv(vec3 rd, int lightMode) {
    float y = rd.y;
    vec3 baseCol = mix(vec3(0.055, 0.058, 0.065), vec3(0.115, 0.122, 0.135), smoothstep(-0.1, 0.65, y));

    // Overhead diffused studio softbox
    float overhead = smoothstep(0.62, 0.92, y) * smoothstep(0.85, 0.15, abs(rd.x));
    // Key softbox (left-front-high)
    vec3 keyDir = normalize(vec3(-0.72, 0.54, 0.44));
    float keyBox = smoothstep(0.76, 0.93, dot(rd, keyDir));
    // Fill softbox (right-high)
    vec3 fillDir = normalize(vec3(0.78, 0.48, 0.36));
    float fillBox = smoothstep(0.70, 0.90, dot(rd, fillDir));
    // Back rim softbox
    vec3 rimDir = normalize(vec3(0.08, 0.42, -0.90));
    float rimBox = smoothstep(0.72, 0.92, dot(rd, rimDir));

    // Negative-fill studio flags (side dark absorption panels for sculpted form)
    float negFlagL = smoothstep(0.65, 0.92, dot(rd, normalize(vec3(-0.92, 0.08, -0.35))));
    float negFlagR = smoothstep(0.68, 0.93, dot(rd, normalize(vec3(0.95, 0.05, -0.25))));
    float negMask = 1.0 - 0.58 * max(negFlagL, negFlagR);

    vec3 col = baseCol;
    if (lightMode == 0) {
        // Hero warm-key / cool-fill studio
        col += vec3(0.98, 0.94, 0.88) * keyBox * 0.82;
        col += vec3(0.80, 0.86, 0.95) * fillBox * 0.36;
        col += vec3(0.90, 0.92, 0.96) * overhead * 0.34;
        col += vec3(0.96, 0.93, 0.88) * rimBox * 0.28;
    } else if (lightMode == 1) {
        // Pure neutral grayscale studio
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
        col += vec3(0.92) * keyBox * 0.78;
        col += vec3(0.85) * fillBox * 0.36;
        col += vec3(0.88) * overhead * 0.34;
        col += vec3(0.88) * rimBox * 0.26;
    } else if (lightMode == 2) {
        // Grazing raking light studio
        vec3 grazeDir = normalize(vec3(-0.93, 0.21, 0.28));
        float grazeBox = smoothstep(0.78, 0.95, dot(rd, grazeDir));
        col *= 0.78;
        col += vec3(1.00, 0.95, 0.87) * grazeBox * 0.92;
        col += vec3(0.75, 0.82, 0.92) * fillBox * 0.22;
        col += vec3(0.85, 0.87, 0.90) * overhead * 0.18;
    } else {
        // Backlit studio
        col *= 0.82;
        col += vec3(1.00, 0.96, 0.90) * rimBox * 1.05;
        col += vec3(0.84, 0.88, 0.94) * overhead * 0.30;
        col += vec3(0.86, 0.85, 0.83) * smoothstep(0.55, 0.90, dot(rd, normalize(vec3(0.0, 0.32, 0.94)))) * 0.28;
    }

    return col * negMask;
}

// -----------------------------------------------------------------------------
// Ultra-Matte Oren-Nayar Powdery BRDF & Slate GGX BRDF
// -----------------------------------------------------------------------------

float orenNayar(vec3 N, vec3 V, vec3 L, float roughness) {
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.0);
    if (NoL <= 0.0) return 0.0;

    float sigma2 = roughness * roughness;
    float A = 1.0 - 0.5 * (sigma2 / (sigma2 + 0.33));
    float B = 0.45 * (sigma2 / (sigma2 + 0.09));

    vec3 lProj = L - N * NoL;
    vec3 vProj = V - N * NoV;
    float lenL = length(lProj);
    float lenV = length(vProj);
    float cosPhiDiff = (lenL > 1e-4 && lenV > 1e-4) ? max(0.0, dot(lProj / lenL, vProj / lenV)) : 0.0;

    float sinAlpha = sqrt(max(0.0, 1.0 - min(NoL, NoV) * min(NoL, NoV)));
    float tanBeta = sqrt(max(0.0, 1.0 - max(NoL, NoV) * max(NoL, NoV))) / max(max(NoL, NoV), 0.001);

    return NoL * (A + B * cosPhiDiff * sinAlpha * tanBeta);
}

float ggxSpec(vec3 N, vec3 V, vec3 L, float rough, float f0) {
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoL = max(dot(N, L), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = rough * rough;
    float a2 = a * a;
    float denom = NoH * NoH * (a2 - 1.0) + 1.0;
    float D = a2 / max(PI * denom * denom, 1e-5);

    float k = (rough + 1.0) * (rough + 1.0) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k);
    float gL = NoL / (NoL * (1.0 - k) + k);
    float G = gV * gL;

    float F = f0 + (1.0 - f0) * pow(1.0 - VoH, 5.0);
    return (D * G * F) / max(4.0 * NoV * NoL, 1e-4) * NoL;
}

// Fine analytical micro-grain normal perturbation for powdery flour
vec3 perturbPowderNormal(vec3 p, vec3 N, float compactMask) {
    float e = 0.0045;
    // Multi-scale cohesive chalk/flour particulate grain
    float n0 = noise3(p * 68.0) * 0.60 + noise3(p * 145.0) * 0.40;
    float nx = noise3((p + vec3(e, 0.0, 0.0)) * 68.0) * 0.60 + noise3((p + vec3(e, 0.0, 0.0)) * 145.0) * 0.40;
    float ny = noise3((p + vec3(0.0, e, 0.0)) * 68.0) * 0.60 + noise3((p + vec3(0.0, e, 0.0)) * 145.0) * 0.40;
    float nz = noise3((p + vec3(0.0, 0.0, e)) * 68.0) * 0.60 + noise3((p + vec3(0.0, 0.0, e)) * 145.0) * 0.40;
    vec3 grad = vec3(nx - n0, ny - n0, nz - n0) / e;
    grad -= N * dot(grad, N);
    float strength = mix(0.022, 0.011, compactMask);
    return normalize(N - grad * strength);
}

// Fine cleft slate normal perturbation for the dark studio bench
vec3 perturbSlateNormal(vec3 p, vec3 N) {
    float e = 0.008;
    vec2 uv = p.xz * vec2(1.8, 2.6);
    float s0 = fbm2Fine(uv * 2.2) * 0.65 + noise2(p.xz * 28.0) * 0.35;
    float sx = fbm2Fine((uv + vec2(e, 0.0)) * 2.2) * 0.65 + noise2((p.xz + vec2(e, 0.0)) * 28.0) * 0.35;
    float sz = fbm2Fine((uv + vec2(0.0, e)) * 2.2) * 0.65 + noise2((p.xz + vec2(0.0, e)) * 28.0) * 0.35;
    vec3 grad = vec3((sx - s0) / e, 0.0, (sz - s0) / e);
    return normalize(N - grad * 0.014);
}

// -----------------------------------------------------------------------------
// Studio Light Rig Setup
// -----------------------------------------------------------------------------

void getLightRig(
    int lightMode,
    out vec3 keyDir, out vec3 keyCol, out float keyK,
    out vec3 fillDir, out vec3 fillCol,
    out vec3 rimDir, out vec3 rimCol
) {
    if (lightMode == 0) {
        // Hero: warm raking softbox key, cool soft fill, gentle back rim
        keyDir  = normalize(vec3(-0.70, 0.56, 0.44));
        keyCol  = vec3(1.00, 0.96, 0.90) * 0.88;
        keyK    = 7.5;
        fillDir = normalize(vec3(0.76, 0.52, 0.38));
        fillCol = vec3(0.84, 0.90, 0.98) * 0.26;
        rimDir  = normalize(vec3(0.10, 0.42, -0.90));
        rimCol  = vec3(0.98, 0.95, 0.91) * 0.24;
    } else if (lightMode == 1) {
        // Pure neutral grayscale studio
        keyDir  = normalize(vec3(-0.70, 0.56, 0.44));
        keyCol  = vec3(0.86);
        keyK    = 7.5;
        fillDir = normalize(vec3(0.76, 0.52, 0.38));
        fillCol = vec3(0.26);
        rimDir  = normalize(vec3(0.10, 0.42, -0.90));
        rimCol  = vec3(0.22);
    } else if (lightMode == 2) {
        // Grazing raking light to carve out terraces, rays, and crumbles
        keyDir  = normalize(vec3(-0.92, 0.23, 0.31));
        keyCol  = vec3(1.00, 0.95, 0.87) * 1.10;
        keyK    = 10.0;
        fillDir = normalize(vec3(0.72, 0.58, 0.38));
        fillCol = vec3(0.80, 0.86, 0.95) * 0.22;
        rimDir  = normalize(vec3(0.24, 0.36, -0.90));
        rimCol  = vec3(0.95, 0.93, 0.89) * 0.20;
    } else {
        // Backlit rim-sculpted studio with soft front bounce
        keyDir  = normalize(vec3(0.08, 0.34, -0.94));
        keyCol  = vec3(1.00, 0.96, 0.90) * 1.05;
        keyK    = 8.5;
        fillDir = normalize(vec3(-0.32, 0.52, 0.79));
        fillCol = vec3(0.88, 0.90, 0.94) * 0.36;
        rimDir  = normalize(vec3(0.75, 0.44, -0.49));
        rimCol  = vec3(0.98, 0.95, 0.90) * 0.26;
    }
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
// Shading
// -----------------------------------------------------------------------------

vec3 shade(vec3 p, vec3 V, float t) {
    float dHero = mapHero(p);
    // Rule (2): Bench vs Hero material classification
    bool isBench = (p.y <= dHero + 0.001);

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    float keyK;
    getLightRig(uLightMode, keyDir, keyCol, keyK, fillDir, fillCol, rimDir, rimCol);

    CraterField cf = evalCraterField(p.xz);
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;

    if (isBench) {
        vec3 N = vec3(0.0, 1.0, 0.0);
        vec3 Nslate = perturbSlateNormal(p, N);

        float ao = calcAO(p, N);
        float shKey = softShadowHero(p, N, keyDir, keyK);
        float shFill = softShadowHero(p, N, fillDir, 4.5);

        // Dark slate bench base material
        float slateVar = fbm2Fine(p.xz * vec2(1.5, 2.2) + vec2(3.1, 8.4));
        float slateMicro = noise2(p.xz * 22.0);
        vec3 slateAlbedo = mix(vec3(0.042, 0.046, 0.054), vec3(0.068, 0.072, 0.082), slateVar * 0.75 + slateMicro * 0.25);
        if (neutral > 0.5) {
            slateAlbedo = vec3(dot(slateAlbedo, vec3(0.299, 0.587, 0.114)));
        }

        // Delicate sifted flour dusting / radial ejecta fallout on the dark slate bench
        float r = length(p.xz);
        float openAmt = clamp(uOpen, 0.0, 1.0);
        float apronHalo = smoothstep(2.15 + 0.25 * openAmt, 1.15, r);
        float dustNoise = fbm2Fine(p.xz * 4.8 + vec2(7.3, 2.9));
        float fineDust = noise2(p.xz * 32.0);
        float dustMask = clamp(
            cf.rayStrength * 0.85 * apronHalo +
            apronHalo * smoothstep(0.46, 0.85, dustNoise) * 0.42 * (0.65 + 0.35 * fineDust),
            0.0, 0.78
        );

        vec3 flourDustAlbedo = mix(vec3(0.84, 0.81, 0.75), vec3(0.80), neutral);
        vec3 albedo = mix(slateAlbedo, flourDustAlbedo, dustMask * 0.82);
        float rough = mix(0.46 + 0.14 * slateVar, 0.92, dustMask);

        // Diffuse lighting
        float diffKey = mix(max(dot(Nslate, keyDir), 0.0), orenNayar(Nslate, V, keyDir, 0.90), dustMask);
        float diffFill = max(dot(Nslate, fillDir), 0.0);
        float diffRim = max(dot(Nslate, rimDir), 0.0);

        vec3 col = vec3(0.0);
        col += albedo * keyCol * diffKey * shKey;
        col += albedo * fillCol * diffFill * shFill;
        col += albedo * rimCol * diffRim * (0.4 + 0.6 * ao);

        // Studio softbox specular on exposed slate (damped where dusted with flour)
        float specMask = (1.0 - dustMask) * (1.0 - dustMask);
        float spKey = ggxSpec(Nslate, V, keyDir, rough, 0.045) * shKey;
        float spFill = ggxSpec(Nslate, V, fillDir, rough * 1.1, 0.045) * shFill;
        float spRim = ggxSpec(Nslate, V, rimDir, rough, 0.045) * ao;
        col += (keyCol * spKey + fillCol * spFill + rimCol * spRim) * 0.65 * specMask;

        // Ambient studio environment reflection & skylight
        vec3 R = reflect(-V, Nslate);
        vec3 envRefl = studioEnv(R, uLightMode);
        float fres = 0.035 + 0.18 * pow(1.0 - max(dot(Nslate, V), 0.0), 4.0);
        col += envRefl * fres * specMask * ao;
        col += albedo * studioEnv(Nslate, uLightMode) * (0.55 + 0.45 * ao);

        // Subtle studio tabletop distance vignette so horizon blends seamlessly
        float benchFade = smoothstep(5.5, 14.0, t);
        col = mix(col, studioEnv(vec3(-V.x, max(0.02, -V.y), -V.z), uLightMode), benchFade);
        return col;
    }

    // -------------------------------------------------------------------------
    // Hero Material: Sifted Cohesive White-Ivory Flour / Chalk Powder
    // -------------------------------------------------------------------------
    float normalEps = mix(0.0018, 0.0010, float(uCamMode));
    vec3 Ngeom = calcNormalHero(p, normalEps);
    vec3 N = perturbPowderNormal(p, Ngeom, cf.compactMask);

    float ao = calcAO(p, Ngeom);
    float shKey = softShadowHero(p, Ngeom, keyDir, keyK);
    float shFill = softShadowHero(p, Ngeom, fillDir, 4.5);
    float shRim = softShadowHero(p, Ngeom, rimDir, 5.5);

    // Subtle natural sifted flour / chalk ivory tone variation
    float microTint = fbm2Fine(p.xz * 7.5 + vec2(3.2, 6.4));
    vec3 ivoryBase = vec3(0.86, 0.835, 0.785);
    vec3 ivoryWarm = vec3(0.81, 0.775, 0.715);
    vec3 ivoryBright = vec3(0.89, 0.87, 0.83);

    vec3 albedo = mix(ivoryWarm, ivoryBase, 0.55 + 0.45 * microTint);
    // Slightly brighter freshly overturned ejecta & rim crest, slightly warmer compacted bowl
    albedo = mix(albedo, ivoryBright, clamp(cf.rayStrength * 0.45 + cf.slumpMask * 0.25, 0.0, 0.65));
    albedo = mix(albedo, ivoryWarm * 0.96, cf.compactMask * 0.35);

    if (neutral > 0.5) {
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(lum);
    }

    // Ultra-matte powdery roughness (slightly smoother where compacted by impactor)
    float powderRough = mix(0.94, 0.78, cf.compactMask);

    // Oren-Nayar powdery direct scattering
    float onKey = orenNayar(N, V, keyDir, powderRough);
    float onFill = orenNayar(N, V, fillDir, powderRough);
    float onRim = orenNayar(N, V, rimDir, powderRough);

    // Soft multiple-scattering inter-reflection inside white powder (lifts shadowed crater walls warmly)
    float wrapKey = clamp((dot(Ngeom, keyDir) + 0.55) / 1.55, 0.0, 1.0);
    float wrapFill = clamp((dot(Ngeom, fillDir) + 0.55) / 1.55, 0.0, 1.0);
    vec3 bounceTint = mix(vec3(0.96, 0.91, 0.83), vec3(0.92), neutral);
    vec3 multiBounce = albedo * bounceTint * (
        keyCol * wrapKey * (0.14 + 0.10 * shKey) +
        fillCol * wrapFill * 0.16
    ) * (0.42 + 0.58 * ao);

    // Soft powdery velvet grazing scatter (subtle dusty limb lift on clumps & terraced lips)
    float NoV = max(dot(N, V), 0.0);
    float powderVelvet = pow(1.0 - NoV, 3.0);
    vec3 velvetGlow = albedo * (
        keyCol * (0.35 + 0.65 * shKey) * (0.25 + 0.75 * max(dot(Ngeom, keyDir), 0.0)) +
        rimCol * (0.35 + 0.65 * shRim) * (0.35 + 0.65 * max(dot(Ngeom, rimDir), 0.0))
    ) * powderVelvet * 0.14;

    // Backlit powdery forward-scatter halo on thin rim crest & ejecta crests
    float backScatter = pow(max(dot(-V, keyDir), 0.0), 3.0) * (0.35 + 0.65 * shKey) * (0.4 + 0.6 * powderVelvet);
    vec3 sssHalo = albedo * bounceTint * keyCol * backScatter * ((uLightMode == 3) ? 0.34 : 0.08);

    // Ambient hemispherical studio skylight with subtle warm-bounce floor & cool-overhead sky
    vec3 skyAmb = studioEnv(Ngeom, uLightMode) * 0.72 + studioEnv(vec3(0.0, 1.0, 0.0), uLightMode) * 0.28;
    // Deep slump crevices get realistic micro-occlusion without crushing to black
    float cavityAO = mix(0.26, 1.0, ao);

    vec3 col = vec3(0.0);
    col += albedo * keyCol * onKey * shKey;
    col += albedo * fillCol * onFill * shFill;
    col += albedo * rimCol * onRim * shRim;
    col += multiBounce;
    col += velvetGlow;
    col += sssHalo;
    col += albedo * skyAmb * cavityAO * 0.48;

    return col;
}

// -----------------------------------------------------------------------------
// Camera & Main Entry
// -----------------------------------------------------------------------------

mat3 setCamera(vec3 ro, vec3 ta, float roll) {
    vec3 cw = normalize(ta - ro);
    vec3 cp = vec3(sin(roll), cos(roll), 0.0);
    vec3 cu = normalize(cross(cw, cp));
    vec3 cv = cross(cu, cw);
    return mat3(cu, cv, cw);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Subtle deterministic breathing keeps hero composition locked
    float sway = 0.015 * sin(uTime * 0.22);

    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on terraced crater rim slumps, ejecta roots & micro-crumbles
        ro = vec3(0.46 + sway * 0.4, 0.72, 0.94);
        ta = vec3(-0.16, 0.16, 0.08);
        focal = 2.05;
    } else {
        // Hero 3/4 tabletop studio view of entire sifted flour mound, impact crater & radial rays
        ro = vec3(0.28 + sway, 1.88, 2.52);
        ta = vec3(0.0, 0.12, 0.02);
        focal = 1.95;
    }

    mat3 ca = setCamera(ro, ta, 0.0);
    vec3 rd = ca * normalize(vec3(uv, focal));

    float t = raymarch(ro, rd, 18.0);
    vec3 col;
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        col = shade(p, -rd, t);
    } else {
        col = studioEnv(rd, uLightMode);
    }

    // Exposure tuned for ACES so white-ivory flour sits richly in sRGB 15..235 (0% clipped, 0% crushed)
    float exposure = (uLightMode == 2) ? 0.86 : ((uLightMode == 3) ? 0.88 : 0.84);
    col *= exposure;
    col = acesToneMap(col);

    // Gentle studio optical vignette (keeps edges well above black)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // sRGB gamma encode
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
