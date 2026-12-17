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
// Constants & Helpers
// ============================================================================
const float PI = 3.14159265359;
const float TAU = 6.28318530718;

// Material IDs
const int MAT_BENCH       = 0;
const int MAT_PLATE_LOW   = 1;
const int MAT_PLATE_UP    = 2;
const int MAT_WELD_BEAD   = 3;
const int MAT_PUDDLE      = 4;
const int MAT_CORE_ROD    = 5;
const int MAT_FLUX        = 6;
const int MAT_HOLDER_JAW  = 7;
const int MAT_HOLDER_GRIP = 8;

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
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2D(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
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

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdCappedCone(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    float rba = rb - ra;
    float baba = dot(b - a, b - a);
    float papa = dot(p - a, p - a);
    float paba = dot(p - a, b - a) / baba;
    float x = sqrt(max(0.0, papa - paba * paba * baba));
    float cax = max(0.0, x - ((paba < 0.5) ? ra : rb));
    float cay = abs(paba - 0.5) - 0.5;
    float k = rba * rba + baba;
    float f = clamp((rba * (x - ra) + paba * baba) / k, 0.0, 1.0);
    float cbx = x - ra - f * rba;
    float cby = paba - f;
    float s = (cbx < 0.0 && cay < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(cax * cax + cay * cay * baba,
                        cbx * cbx + cby * cby * baba));
}

// ============================================================================
// Dynamic Weld Parameters
// ============================================================================
float getWeldX() {
    return mix(-0.48, 0.58, clamp(uOpen, 0.0, 1.0));
}

const float X_WELD_START = -1.02;

vec3 getPuddleCenter(float weldX) {
    return vec3(weldX + 0.03, 0.162, 0.055);
}

vec3 getElectrodeDir() {
    // Angled back along -x (drag angle) and tilted slightly toward +z
    return normalize(vec3(-0.34, 0.87, 0.36));
}

vec3 getArcBot(float weldX) {
    float jx = (noise2D(vec2(uTime * 29.0, 1.3)) - 0.5) * 0.014;
    float jz = (noise2D(vec2(uTime * 33.0, 7.1)) - 0.5) * 0.014;
    return vec3(weldX + 0.045 + jx, 0.168, 0.052 + jz);
}

vec3 getElectrodeTip(float weldX) {
    return vec3(weldX + 0.045, 0.168, 0.052) + getElectrodeDir() * 0.088;
}

// ============================================================================
// Scene SDF
// ============================================================================
float sdBeveledUpperPlate(vec3 p) {
    // Upper overlapping plate: x in [-1.22, 1.22], y in [0.14, 0.28], z in [-0.82, 0.0]
    vec3 c = vec3(0.0, 0.21, -0.41);
    vec3 b = vec3(1.22, 0.07, 0.41);
    float d = sdRoundBox(p - c, b, 0.012);
    // Crisp 45-degree chamfer bevel along the front lap-joint edge (z = 0, y = 0.28)
    float bevelPlane = (p.y - 0.28) * 0.7071 + (p.z - 0.0) * 0.7071 + 0.022;
    d = smax(d, bevelPlane, 0.006);
    return d;
}

float sdLowerPlate(vec3 p) {
    // Grounded cleanly on y = 0.0: x in [-1.36, 1.36], y in [0.0, 0.14], z in [-0.84, 0.84]
    vec3 c = vec3(0.0, 0.07, 0.0);
    vec3 b = vec3(1.36, 0.07, 0.84);
    return sdRoundBox(p - c, b, 0.013);
}

float sdWeldBeadAndPuddle(vec3 p, float weldX, out float outPuddleMask) {
    // Fillet weld bead running along lap-joint seam from X_WELD_START to weldX
    float xClamped = clamp(p.x, X_WELD_START, weldX);
    float edgeTaper = smoothstep(X_WELD_START - 0.03, X_WELD_START + 0.08, p.x);

    // Local coordinates rotated ~34 deg to match the lap-joint fillet face
    vec3 q = p - vec3(xClamped, 0.158, 0.046);
    float ang = 0.58;
    float ca = cos(ang), sa = sin(ang);
    vec2 uv = mat2(ca, -sa, sa, ca) * q.zy; // uv.x = across fillet, uv.y = outward normal

    // Elliptical fillet bead profile
    float wScale = mix(0.078, 0.095, edgeTaper);
    float hScale = mix(0.048, 0.056, edgeTaper);
    // Subtle organic wander in bead width
    float wander = (noise2D(vec2(p.x * 4.5, 2.3)) - 0.5) * 0.008;
    vec3 ePos = vec3((p.x - xClamped) / wScale, uv.y / hScale, (uv.x + wander) / wScale);
    float dBead = (length(ePos) - 1.0) * min(wScale, hScale);

    // Stacked-dime crescent ripples curving forward (+x)
    float uNorm = clamp(uv.x / (wScale + 0.01), -1.4, 1.4);
    float dimeSpacing = 0.068;
    float phase = (p.x - weldX) / dimeSpacing + 0.42 * uNorm * uNorm;
    float dimeWave = 0.5 + 0.5 * sin(phase * TAU);
    // Sharpen overlapping dime ridges
    float dimeRidge = pow(dimeWave, 1.55);
    float inBeadSpan = smoothstep(X_WELD_START - 0.02, X_WELD_START + 0.04, p.x)
                     * smoothstep(weldX + 0.04, weldX - 0.06, p.x);
    float rippleAmp = 0.0115 * inBeadSpan * exp(-uNorm * uNorm * 1.1);
    dBead -= rippleAmp * (dimeRidge - 0.35);

    // Subtle solidified slag micro-roughness on bead
    float slagBump = (noise2D(p.xz * 26.0) - 0.5) * 0.0022 * inBeadSpan;
    dBead -= slagBump;

    // Churning molten weld puddle at the leading end of the bead
    vec3 pc = getPuddleCenter(weldX);
    vec3 pq = p - pc;
    // Slightly elongated oval pool aligned with the lap joint
    vec3 pScaled = vec3(pq.x / 0.115, pq.y / 0.052, (pq.z - 0.006) / 0.095);
    float dPuddle = (length(pScaled) - 1.0) * 0.052;

    // Animated churning convection & capillary ripples inside the molten puddle
    float rPud = length(pq.xz);
    float churn = sin(rPud * 65.0 - uTime * 11.5) * 0.0024
                + (noise2D(pq.xz * 24.0 + vec2(-uTime * 2.4, uTime * 1.7)) - 0.5) * 0.0042;
    // Slight arc-pressure crater depression directly under the arc, with raised meniscus rim
    float crater = exp(-rPud * rPud / 0.0028) * 0.0085 - exp(-pow(rPud - 0.065, 2.0) / 0.0012) * 0.0045;
    dPuddle += (crater - churn) * smoothstep(0.14, 0.02, rPud);

    outPuddleMask = smoothstep(0.035, -0.025, dPuddle - dBead);
    return smin(dBead, dPuddle, 0.024);
}

float sdElectrodeAssembly(vec3 p, float weldX, out int matOut) {
    vec3 tip = getElectrodeTip(weldX);
    vec3 dir = getElectrodeDir();
    vec3 rel = p - tip;
    float t = dot(rel, dir);
    vec3 perp = rel - dir * t;
    float r = length(perp);

    // 1. Bare core steel/tungsten rod tip (t in [0.0, 0.085])
    float dCore = sdCappedCone(p, tip, tip + dir * 0.085, 0.017, 0.023);

    // 2. Flux-coated electrode sleeve (t in [0.068, 0.86])
    float fluxBump = (noise2D(vec2(t * 28.0, atan(perp.z, perp.x) * 3.0)) - 0.5) * 0.0028;
    float burnTaper = smoothstep(0.068, 0.115, t);
    float dFlux = sdCapsule(p, tip + dir * 0.082, tip + dir * 0.86, mix(0.033, 0.043, burnTaper)) + fluxBump;

    // 3. Brass/copper electrode stinger jaw collar (t in [0.85, 1.04])
    float dJaw = sdCappedCone(p, tip + dir * 0.84, tip + dir * 1.03, 0.056, 0.072);
    // Subtle clamping groove on jaw
    float jawGroove = sin(t * 95.0) * 0.002 * step(0.86, t) * step(t, 1.02);
    dJaw += jawGroove;

    // 4. Insulated ribbed torch handle (t in [1.02, 1.85])
    float rib = sin(t * 85.0) * 0.0045 * smoothstep(1.04, 1.08, t);
    float dGrip = sdCapsule(p, tip + dir * 1.05, tip + dir * 1.85, 0.086) + rib;

    float d = dCore;
    matOut = MAT_CORE_ROD;
    if (dFlux < d) { d = dFlux; matOut = MAT_FLUX; }
    if (dJaw  < d) { d = dJaw;  matOut = MAT_HOLDER_JAW; }
    if (dGrip < d) { d = dGrip; matOut = MAT_HOLDER_GRIP; }
    return d;
}

// Fast scalar SDF for hero geometry ONLY (used by normals, AO, shadows)
float mapHero(vec3 p) {
    float weldX = getWeldX();
    float dLow = sdLowerPlate(p);
    float dUp  = sdBeveledUpperPlate(p);
    float dPlates = min(dLow, dUp);

    float puddleMask;
    float dWeld = sdWeldBeadAndPuddle(p, weldX, puddleMask);

    // Smoothly fuse weld bead & puddle into the steel plates
    float dMetal = smin(dPlates, dWeld, 0.011);

    int eMat;
    float dElec = sdElectrodeAssembly(p, weldX, eMat);

    // A few tiny solidified weld spatter beads fused on the lower plate
    float dSpatter = 1e5;
    for (int i = 0; i < 4; i++) {
        float fi = float(i);
        float sx = X_WELD_START + 0.22 + fi * 0.34;
        if (sx < weldX - 0.05) {
            float sz = 0.24 + hash11(fi * 13.7 + 1.2) * 0.28;
            float sr = 0.009 + hash11(fi * 7.3 + 4.1) * 0.006;
            dSpatter = min(dSpatter, length(p - vec3(sx, 0.141, sz)) - sr);
        }
    }
    dMetal = smin(dMetal, dSpatter, 0.004);

    return min(dMetal, dElec);
}

// Full hero evaluation returning material ID
float mapHeroMat(vec3 p, out int matId, out float puddleMask) {
    float weldX = getWeldX();
    float dLow = sdLowerPlate(p);
    float dUp  = sdBeveledUpperPlate(p);
    float dPlates = min(dLow, dUp);

    float dWeld = sdWeldBeadAndPuddle(p, weldX, puddleMask);
    float dMetal = smin(dPlates, dWeld, 0.011);

    int eMat;
    float dElec = sdElectrodeAssembly(p, weldX, eMat);

    // Determine material cleanly
    if (dElec < dMetal) {
        matId = eMat;
        return dElec;
    }

    if (dWeld < dPlates + 0.007) {
        matId = (puddleMask > 0.45) ? MAT_PUDDLE : MAT_WELD_BEAD;
    } else {
        matId = (dUp < dLow) ? MAT_PLATE_UP : MAT_PLATE_LOW;
    }
    return dMetal;
}

// ============================================================================
// Normals (Unit-weight tetrahedral), Soft Shadow, Ambient Occlusion
// ============================================================================
vec3 calcNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (no ph), bias p+N*0.014, tMin=0.025, step max(h,0.015)
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.005 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.048 * float(i);
        float d = min(mapHero(p + n * h), p.y + n.y * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.08, 1.0);
}

// ============================================================================
// Studio Sky Environment (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    float y = rd.y;

    // Base dark industrial studio cyclorama
    vec3 baseCol = mix(vec3(0.026, 0.029, 0.035), vec3(0.068, 0.076, 0.092), smoothstep(-0.1, 0.65, y));
    if (lightMode == 1) {
        baseCol = mix(vec3(0.055), vec3(0.14), smoothstep(-0.1, 0.65, y));
    } else if (lightMode == 2) {
        baseCol = mix(vec3(0.016, 0.018, 0.023), vec3(0.042, 0.048, 0.060), smoothstep(-0.1, 0.65, y));
    } else if (lightMode == 3) {
        baseCol = mix(vec3(0.018, 0.022, 0.030), vec3(0.052, 0.062, 0.080), smoothstep(-0.1, 0.65, y));
    }

    // Overhead main softbox
    vec3 sb1Dir = normalize(vec3(-0.35, 0.88, 0.32));
    float sb1 = smoothstep(0.68, 0.94, dot(rd, sb1Dir));

    // Right warm-neutral key softbox
    vec3 sb2Dir = normalize(vec3(0.76, 0.48, 0.44));
    float sb2 = smoothstep(0.76, 0.96, dot(rd, sb2Dir));

    // Left cool rim strip softbox
    vec3 sb3Dir = normalize(vec3(-0.82, 0.34, -0.46));
    float sb3 = smoothstep(0.74, 0.95, dot(rd, sb3Dir));

    // Backlight strip (especially strong in backlit mode 3)
    vec3 sbBackDir = normalize(vec3(0.05, 0.32, -0.94));
    float sbBack = smoothstep(0.72, 0.96, dot(rd, sbBackDir));

    // Negative-fill flags (dark matte absorption panels for crisp metal specular contrast)
    vec3 nf1Dir = normalize(vec3(0.55, 0.18, -0.81));
    float nf1 = smoothstep(0.65, 0.90, dot(rd, nf1Dir));
    vec3 nf2Dir = normalize(vec3(-0.42, 0.15, 0.89));
    float nf2 = smoothstep(0.62, 0.88, dot(rd, nf2Dir));

    vec3 env = baseCol;
    if (lightMode == 1) {
        // Pure neutral grayscale studio
        env += vec3(0.88) * sb1 + vec3(0.52) * sb2 + vec3(0.40) * sb3;
        env *= (1.0 - 0.45 * nf1) * (1.0 - 0.35 * nf2);
    } else if (lightMode == 2) {
        // Grazing raking softboxes
        env += vec3(0.24, 0.26, 0.30) * sb1;
        env += vec3(0.95, 0.84, 0.72) * sb2 * 0.75;
        env += vec3(0.45, 0.62, 0.88) * sb3 * 0.95;
        env *= (1.0 - 0.60 * nf1) * (1.0 - 0.55 * nf2);
    } else if (lightMode == 3) {
        // Strong dramatic backlit rim
        env += vec3(0.20, 0.23, 0.28) * sb1;
        env += vec3(0.32, 0.36, 0.42) * sb2;
        env += vec3(1.15, 1.25, 1.45) * sbBack;
        env *= (1.0 - 0.50 * nf2);
    } else {
        // Hero balanced studio lighting
        env += vec3(0.58, 0.62, 0.68) * sb1;
        env += vec3(0.52, 0.49, 0.46) * sb2;
        env += vec3(0.32, 0.42, 0.56) * sb3;
        env += vec3(0.26, 0.30, 0.38) * sbBack;
        env *= (1.0 - 0.55 * nf1) * (1.0 - 0.45 * nf2);
    }

    // Subtle ground bounce when looking downward
    if (y < 0.0) {
        env = mix(env, vec3(0.025, 0.027, 0.032), smoothstep(0.0, -0.35, y));
    }
    return env;
}

// ============================================================================
// Thermal Physics: Blackbody Emission & Heat-Affected Rainbow Oxide (HAZ)
// ============================================================================
vec3 blackbodyColor(float t) {
    // t in [0..1.2]: dark red -> cherry -> bright orange -> molten yellow -> white-hot
    t = clamp(t, 0.0, 1.2);
    vec3 c0 = vec3(0.0);
    vec3 c1 = vec3(0.36, 0.02, 0.004);
    vec3 c2 = vec3(0.95, 0.17, 0.015);
    vec3 c3 = vec3(1.00, 0.56, 0.075);
    vec3 c4 = vec3(1.00, 0.92, 0.58);
    vec3 c5 = vec3(1.00, 0.99, 0.92);

    vec3 col = mix(c0, c1, smoothstep(0.05, 0.22, t));
    col = mix(col, c2, smoothstep(0.22, 0.44, t));
    col = mix(col, c3, smoothstep(0.44, 0.68, t));
    col = mix(col, c4, smoothstep(0.68, 0.92, t));
    col = mix(col, c5, smoothstep(0.92, 1.15, t));
    return col;
}

// Thin-film iron-oxide temper colors flanking the weld seam
vec3 evalHAZColor(float distFromSeam, vec3 baseSteel) {
    // Straw yellow -> Bronze -> Violet -> Cobalt Blue -> Dark Heat-Blued Oxide
    vec3 darkOxide  = vec3(0.055, 0.062, 0.080);
    vec3 cyanBlue   = vec3(0.14, 0.34, 0.64);
    vec3 violet     = vec3(0.42, 0.16, 0.52);
    vec3 bronze     = vec3(0.68, 0.36, 0.16);
    vec3 straw      = vec3(0.74, 0.62, 0.34);

    vec3 col = darkOxide;
    col = mix(col, cyanBlue, smoothstep(0.03, 0.085, distFromSeam));
    col = mix(col, violet,   smoothstep(0.085, 0.14, distFromSeam));
    col = mix(col, bronze,   smoothstep(0.14, 0.20, distFromSeam));
    col = mix(col, straw,    smoothstep(0.20, 0.27, distFromSeam));
    col = mix(col, baseSteel, smoothstep(0.27, 0.37, distFromSeam));
    return col;
}

// ============================================================================
// Microfacet GGX PBR Helper
// ============================================================================
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadeDirectLight(vec3 N, vec3 V, vec3 L, vec3 radiance, vec3 albedo, float metallic, float rough, vec3 F0) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float D = D_GGX(NoH, rough);
    float G = G_SchlickGGX(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    return (kD * albedo / PI + spec) * radiance * NoL;
}

// ============================================================================
// Analytic Ray-Segment Distance (for Electric Arc & Spatter Spark Streaks)
// ============================================================================
// Returns vec2(minDist, rayT) between ray (ro, rd) and segment (a, b)
vec2 raySegmentDist(vec3 ro, vec3 rd, vec3 a, vec3 b) {
    vec3 u = rd;
    vec3 v = b - a;
    vec3 w = ro - a;
    float aDot = dot(u, u); // 1.0
    float bDot = dot(u, v);
    float cDot = dot(v, v);
    float dDot = dot(u, w);
    float eDot = dot(v, w);
    float denom = aDot * cDot - bDot * bDot;

    float sc, tc;
    if (denom < 1e-6) {
        sc = 0.0;
        tc = (bDot > cDot ? dDot / bDot : eDot / (cDot + 1e-6));
    } else {
        sc = (bDot * eDot - cDot * dDot) / denom;
        tc = (aDot * eDot - bDot * dDot) / denom;
    }
    tc = clamp(tc, 0.0, 1.0);
    sc = max(0.0, dot(a + v * tc - ro, u));
    vec3 pRay = ro + u * sc;
    vec3 pSeg = a + v * tc;
    return vec2(length(pRay - pSeg), sc);
}

// ============================================================================
// Electric Arc & Ballistic Spatter Sparks Volumetric Overlay
// ============================================================================
vec3 renderArcAndSparks(vec3 ro, vec3 rd, float tMax, float weldX, float arcFlicker) {
    vec3 glow = vec3(0.0);

    // 1. Electric Welding Arc Column + Plasma Halo
    vec3 arcTop = getElectrodeTip(weldX);
    vec3 arcBot = getArcBot(weldX);
    vec3 arcMid = 0.5 * (arcTop + arcBot);

    // Slightly curved plasma bow with rapid flicker
    vec3 bowOffset = vec3(
        (noise2D(vec2(uTime * 41.0, 2.1)) - 0.5) * 0.022,
        0.0,
        (noise2D(vec2(uTime * 37.0, 5.7)) - 0.5) * 0.022
    );
    vec3 midPt = arcMid + bowOffset;

    vec2 seg1 = raySegmentDist(ro, rd, arcTop, midPt);
    vec2 seg2 = raySegmentDist(ro, rd, midPt, arcBot);
    vec2 arcSeg = (seg1.x < seg2.x) ? seg1 : seg2;

    if (arcSeg.y > 0.01 && arcSeg.y < tMax + 0.02) {
        float d = arcSeg.x;
        // Core white-cyan plasma arc
        float core = exp(-d * d / 0.00018);
        float innerHalo = exp(-d * d / 0.0014);
        float outerHalo = exp(-d / 0.095) * 0.32;

        // Soft volumetric bloom around arc center
        float tCenter = max(0.0, dot(arcMid - ro, rd));
        float dCenter = length(ro + rd * tCenter - arcMid);
        float bloom = exp(-dCenter / 0.24) * 0.14 * step(tCenter, tMax + 0.12);

        vec3 coreCol  = vec3(0.95, 0.99, 1.00);
        vec3 innerCol = vec3(0.32, 0.80, 1.00);
        vec3 outerCol = vec3(0.14, 0.44, 0.96);

        glow += (coreCol * core * 3.8 + innerCol * innerHalo * 1.45 + outerCol * (outerHalo + bloom)) * arcFlicker;
    }

    // 2. Flying Glowing Spatter Sparks (ballistic parabolic arcs with plate/bench bounce)
    const int NUM_SPARKS = 18;
    for (int i = 0; i < NUM_SPARKS; i++) {
        float fi = float(i);
        float lifeDur = 0.55 + hash11(fi * 19.3 + 3.1) * 0.55;
        float phase = fract(uTime / lifeDur + hash11(fi * 7.1 + 11.4));
        float age = phase * lifeDur;
        float cycleId = floor(uTime / lifeDur + hash11(fi * 7.1 + 11.4));

        // Deterministic launch direction mostly forward/upward/outward from the arc
        float r1 = hash12(vec2(fi, cycleId * 1.37));
        float r2 = hash12(vec2(fi + 17.3, cycleId * 2.91));
        float r3 = hash12(vec2(fi + 41.7, cycleId * 4.13));

        float azim = -0.35 + (r1 - 0.5) * 3.8; // biased toward +z / +/-x
        float elev = 0.35 + r2 * 0.95;
        float spd  = 1.15 + r3 * 1.85;

        vec3 vel = vec3(cos(azim) * cos(elev), sin(elev), sin(azim) * cos(elev)) * spd;
        vec3 p0 = arcBot + vec3(0.0, 0.015, 0.0);

        // Current & trailing position for motion-blur streak
        float dtTrail = 0.022;
        float agePrev = max(0.0, age - dtTrail);

        vec3 posNow = p0 + vel * age + vec3(0.0, -2.1 * age * age, 0.0);
        vec3 posPre = p0 + vel * agePrev + vec3(0.0, -2.1 * agePrev * agePrev, 0.0);

        // Simple bounce off steel plate / bench surface
        float floorY = (abs(posNow.x) < 1.36 && abs(posNow.z) < 0.84) ? 0.145 : 0.006;
        if (posNow.y < floorY) {
            posNow.y = floorY + abs(floorY - posNow.y) * 0.45;
        }
        if (posPre.y < floorY) {
            posPre.y = floorY + abs(floorY - posPre.y) * 0.45;
        }

        vec2 spSeg = raySegmentDist(ro, rd, posPre, posNow);
        if (spSeg.y > 0.02 && spSeg.y < tMax) {
            float cool = 1.0 - phase;
            float size = mix(0.0022, 0.0052, cool);
            float streak = exp(-spSeg.x * spSeg.x / (size * size));
            float halo   = exp(-spSeg.x / (size * 5.0)) * 0.22;
            vec3 spCol = blackbodyColor(0.28 + 0.85 * cool);
            glow += spCol * (streak * 2.6 + halo * 0.65) * smoothstep(0.0, 0.08, cool);
        }
    }

    return glow;
}

// ============================================================================
// ACES Filmic Tone Mapping (Safe Range: 0% black, 0% clipped)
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
// Main Shader Entry
// ============================================================================
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    float weldX = getWeldX();
    float arcFlicker = 0.86 + 0.14 * sin(uTime * 53.0) * cos(uTime * 31.0)
                     + 0.10 * (noise2D(vec2(uTime * 67.0, 4.2)) - 0.5);
    bool isClayMode = (uLightMode == 1);

    // Camera setup: uCamMode 0 = hero studio, 1 = ~2.5x macro close-up
    vec3 ro, ta;
    float focalLen;
    if (uCamMode == 1) {
        ta = vec3(weldX - 0.06, 0.20, 0.05);
        ro = vec3(weldX + 0.34, 0.52, 0.94);
        focalLen = 2.35;
    } else {
        float trackX = weldX * 0.25;
        ta = vec3(trackX - 0.04, 0.24, 0.02);
        ro = vec3(trackX + 1.12, 1.14, 2.12);
        focalLen = 2.0;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focalLen * ww);

    // Raymarch hero + studio bench (y = 0)
    float t = 0.01;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        float d = min(dHero, p.y);
        if (d < 0.0007) {
            hit = true;
            break;
        }
        t += d * 0.85;
        if (t > tMax) break;
    }

    vec3 col = evalStudioEnv(rd, uLightMode);
    float hitT = hit ? t : tMax;

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-bug rule #2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        int matId = MAT_BENCH;
        float puddleMask = 0.0;
        vec3 N;

        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
        } else {
            mapHeroMat(p, matId, puddleMask);
            N = calcNormal(p);
        }

        vec3 V = -rd;
        float ao = calcAO(p, N);

        // Material parameters
        vec3 albedo = vec3(0.5);
        float metallic = 0.0;
        float rough = 0.5;
        vec3 emission = vec3(0.0);

        if (isBench) {
            // Matte dark slate-steel studio bench with subtle machined brush lines
            float brush = noise2D(vec2(p.x * 8.0, p.z * 64.0));
            float gridLine = smoothstep(0.985, 0.998, max(abs(sin(p.x * 4.0)), abs(sin(p.z * 4.0))));
            albedo = mix(vec3(0.072, 0.078, 0.088), vec3(0.095, 0.102, 0.115), brush);
            albedo *= (1.0 - 0.18 * gridLine);
            // Subtle warm heat-scorch darkening near the plates
            float plateProx = smoothstep(1.8, 0.7, length(p.xz));
            albedo *= mix(1.0, 0.85, plateProx);
            metallic = 0.18;
            rough = mix(0.46, 0.58, brush);
        } else if (matId == MAT_PLATE_LOW || matId == MAT_PLATE_UP) {
            // Brushed structural steel plate with subtle mill scale
            float brush = noise2D(vec2(p.x * 9.0, p.z * 110.0 + p.y * 40.0));
            float millScale = fbm2(p.xz * 7.5 + vec2(3.1, 1.7));
            vec3 steelBase = mix(vec3(0.28, 0.30, 0.33), vec3(0.42, 0.45, 0.49), brush);
            steelBase = mix(steelBase, vec3(0.16, 0.17, 0.19), smoothstep(0.58, 0.82, millScale) * 0.45);

            // Distance from welded seam segment [X_WELD_START, weldX + 0.08]
            float sx = clamp(p.x, X_WELD_START, weldX + 0.08);
            float dSeam = length(vec2(p.x - sx, p.z - 0.045));
            // Organic thermal contour waviness
            float hazNoise = (fbm2(p.xz * 12.0) - 0.5) * 0.048;
            float hazDist = max(0.0, dSeam - 0.085 + hazNoise);

            // HAZ only appears alongside already-welded portion (and slightly ahead of puddle)
            float hazActive = smoothstep(weldX + 0.22, weldX - 0.02, p.x)
                            * smoothstep(X_WELD_START - 0.18, X_WELD_START + 0.02, p.x);

            vec3 hazCol = evalHAZColor(hazDist, steelBase);
            albedo = mix(steelBase, hazCol, hazActive * 0.92);
            metallic = mix(0.86, 0.74, hazActive * smoothstep(0.18, 0.02, hazDist));
            rough = mix(0.24, 0.38, millScale * 0.6 + (1.0 - brush) * 0.4);

            // Faint red-hot thermal conduction glow right at the puddle toe
            float dPud = length(p - getPuddleCenter(weldX));
            float toeHeat = exp(-dPud * dPud / 0.016) * smoothstep(0.24, 0.07, dPud);
            emission = blackbodyColor(toeHeat * 0.72) * toeHeat * 1.1;
        } else if (matId == MAT_WELD_BEAD) {
            // Cooling rippled stacked-dime weld bead
            float behind = max(0.0, weldX - p.x);
            float coolTemp = exp(-behind * 2.85);
            // Dime valleys cool slightly faster than crests
            float grain = fbm2(p.xz * 32.0);
            float slagSheen = smoothstep(0.45, 0.75, grain);

            // Solidified weld metal + iridescent dark bluish-bronze slag
            vec3 weldMetal = mix(vec3(0.22, 0.24, 0.28), vec3(0.11, 0.12, 0.16), slagSheen);
            // Subtle oxide tint on cooled bead
            weldMetal = mix(weldMetal, vec3(0.20, 0.25, 0.36), smoothstep(0.4, 0.05, coolTemp) * 0.35);
            albedo = weldMetal;
            metallic = mix(0.82, 0.38, slagSheen);
            rough = mix(0.28, 0.15, slagSheen);

            float beadTemp = clamp(coolTemp * (0.86 + 0.14 * grain), 0.0, 1.0);
            emission = blackbodyColor(beadTemp) * pow(beadTemp, 1.5) * 2.8;
        } else if (matId == MAT_PUDDLE) {
            // Churning incandescent molten weld puddle
            vec3 pc = getPuddleCenter(weldX);
            float rPud = length(p.xz - pc.xz);
            float swirl = fbm2((p.xz - pc.xz) * 28.0 + vec2(-uTime * 1.8, uTime * 1.2));
            float temp = clamp(1.18 - rPud * 4.2 + (swirl - 0.5) * 0.26, 0.42, 1.2);

            albedo = vec3(0.18, 0.12, 0.08);
            metallic = 0.65;
            rough = 0.12; // glossy liquid metal surface
            emission = blackbodyColor(temp) * (1.8 + 2.4 * smoothstep(0.5, 1.15, temp));
        } else if (matId == MAT_CORE_ROD) {
            // Glowing bare electrode core wire
            vec3 tip = getElectrodeTip(weldX);
            float tRod = clamp(dot(p - tip, getElectrodeDir()) / 0.085, 0.0, 1.0);
            albedo = vec3(0.48, 0.50, 0.54);
            metallic = 0.90;
            rough = 0.26;
            float tipHeat = pow(1.0 - tRod, 1.4);
            emission = blackbodyColor(tipHeat * 1.15) * tipHeat * 3.4;
        } else if (matId == MAT_FLUX) {
            // Rough mineral flux coating with charred burning collar
            vec3 tip = getElectrodeTip(weldX);
            float tFlux = dot(p - tip, getElectrodeDir());
            float gran = fbm2(vec2(tFlux * 36.0, atan(p.z - tip.z, p.x - tip.x) * 6.0));
            vec3 fluxGrey = mix(vec3(0.24, 0.25, 0.27), vec3(0.36, 0.37, 0.39), gran);
            float charZone = smoothstep(0.20, 0.08, tFlux);
            albedo = mix(fluxGrey, vec3(0.055, 0.050, 0.048), charZone);
            metallic = 0.04;
            rough = 0.82;
            // Thin glowing ember rim where flux burns off
            float ember = exp(-pow((tFlux - 0.082) / 0.018, 2.0));
            emission = blackbodyColor(0.65 * ember) * ember * 1.4;
        } else if (matId == MAT_HOLDER_JAW) {
            // Machined brass/copper electrode holder jaw
            albedo = vec3(0.76, 0.50, 0.26);
            metallic = 0.92;
            rough = 0.28;
        } else if (matId == MAT_HOLDER_GRIP) {
            // Ribbed dark industrial phenolic grip
            albedo = vec3(0.08, 0.085, 0.095);
            metallic = 0.05;
            rough = 0.62;
        }

        // Mode 1: Pure neutral grayscale clay/satin with emission muted so geometry reads cleanly
        if (isClayMode) {
            float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
            if (isBench) {
                albedo = vec3(0.14);
                metallic = 0.0;
                rough = 0.68;
            } else if (matId == MAT_WELD_BEAD || matId == MAT_PUDDLE) {
                albedo = vec3(0.56);
                metallic = 0.12;
                rough = 0.34;
            } else if (matId == MAT_FLUX || matId == MAT_HOLDER_GRIP) {
                albedo = vec3(0.36);
                metallic = 0.0;
                rough = 0.72;
            } else {
                albedo = vec3(mix(0.42, 0.62, lum));
                metallic = 0.15;
                rough = 0.42;
            }
            emission = vec3(0.0);
        }

        vec3 F0 = mix(vec3(0.04), albedo, metallic);

        // Studio Lights (configured per uLightMode)
        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        if (uLightMode == 1) {
            keyDir  = normalize(vec3(0.55, 0.78, 0.42));
            keyCol  = vec3(1.55);
            fillDir = normalize(vec3(-0.68, 0.48, 0.55));
            fillCol = vec3(0.55);
            rimDir  = normalize(vec3(-0.20, 0.52, -0.84));
            rimCol  = vec3(0.62);
        } else if (uLightMode == 2) {
            // Grazing raking light
            keyDir  = normalize(vec3(0.92, 0.22, 0.32));
            keyCol  = vec3(1.85, 1.58, 1.32);
            fillDir = normalize(vec3(-0.88, 0.18, 0.44));
            fillCol = vec3(0.32, 0.44, 0.66);
            rimDir  = normalize(vec3(-0.15, 0.26, -0.95));
            rimCol  = vec3(0.55, 0.64, 0.80);
        } else if (uLightMode == 3) {
            // Backlit silhouette & rim highlights
            keyDir  = normalize(vec3(0.12, 0.36, -0.92));
            keyCol  = vec3(2.10, 2.25, 2.55);
            fillDir = normalize(vec3(-0.72, 0.52, 0.45));
            fillCol = vec3(0.34, 0.38, 0.46);
            rimDir  = normalize(vec3(0.76, 0.38, -0.52));
            rimCol  = vec3(0.85, 0.78, 0.72);
        } else {
            // Hero balanced studio lighting
            keyDir  = normalize(vec3(0.58, 0.76, 0.42));
            keyCol  = vec3(1.22, 1.18, 1.14);
            fillDir = normalize(vec3(-0.74, 0.44, 0.50));
            fillCol = vec3(0.38, 0.45, 0.58);
            rimDir  = normalize(vec3(-0.18, 0.48, -0.86));
            rimCol  = vec3(0.62, 0.70, 0.86);
        }

        // Shadowed studio key light
        float shKey = softShadow(p + N * 0.014, keyDir, 5.5, 14.0);
        vec3 Lo = vec3(0.0);
        Lo += shadeDirectLight(N, V, keyDir, keyCol * shKey, albedo, metallic, rough, F0);
        Lo += shadeDirectLight(N, V, fillDir, fillCol, albedo, metallic, rough, F0);
        Lo += shadeDirectLight(N, V, rimDir, rimCol, albedo, metallic, rough, F0);

        // Dynamic Electric Arc & Molten Puddle Point Lights (muted in clay mode)
        if (!isClayMode) {
            // 1. Cyan-white electric arc light
            vec3 arcPos = 0.5 * (getElectrodeTip(weldX) + getArcBot(weldX));
            vec3 toArc = arcPos - p;
            float distArc = length(toArc);
            vec3 Larc = toArc / (distArc + 1e-4);
            float attenArc = 1.0 / (0.045 + distArc * distArc * 1.65);
            float shArc = softShadow(p + N * 0.014, Larc, max(0.03, distArc - 0.03), 12.0);
            vec3 arcRad = vec3(0.52, 0.84, 1.00) * 2.55 * arcFlicker * attenArc * shArc;
            Lo += shadeDirectLight(N, V, Larc, arcRad, albedo, metallic, rough, F0);

            // 2. Warm incandescent molten puddle bounce light
            vec3 pudPos = getPuddleCenter(weldX) + vec3(0.0, 0.045, 0.0);
            vec3 toPud = pudPos - p;
            float distPud = length(toPud);
            vec3 Lpud = toPud / (distPud + 1e-4);
            float attenPud = 1.0 / (0.06 + distPud * distPud * 2.4);
            vec3 pudRad = vec3(1.00, 0.44, 0.08) * 1.15 * attenPud;
            Lo += shadeDirectLight(N, V, Lpud, pudRad, albedo, metallic, rough, F0);
        }

        // Studio IBL Ambient & Specular Reflections
        vec3 R = reflect(-V, N);
        vec3 envSpec = evalStudioEnv(mix(R, N, rough * rough), uLightMode);
        vec3 envDiff = evalStudioEnv(N, uLightMode);
        vec3 Fenv = F_Schlick(max(dot(N, V), 0.0), F0);
        vec3 kDenv = (1.0 - Fenv) * (1.0 - metallic);

        vec3 ambient = (kDenv * albedo * envDiff * 0.75 + Fenv * envSpec * (1.0 - rough * 0.65)) * ao;
        col = ambient + Lo + emission;

        // Subtle atmospheric distance blending into studio background near far bench edges
        if (isBench) {
            float fog = smoothstep(3.2, 11.5, t);
            col = mix(col, evalStudioEnv(rd, uLightMode), fog);
        }
    }

    // Additive Electric Arc & Flying Glowing Spatter Sparks (muted in clay mode)
    if (!isClayMode) {
        col += renderArcAndSparks(ro, rd, hitT, weldX, arcFlicker);
    }

    // Subtle studio vignette
    float vig = 1.0 - 0.18 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // ACES Filmic Tone Mapping + Safe Luminance Floor/Ceiling (10..248, 0% black/clipped)
    col = acesToneMap(col * 1.05);
    col = clamp(col, 0.004, 0.915);

    // Enforce pure neutral grayscale in uLightMode == 1
    if (isClayMode) {
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }

    // sRGB Gamma
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
