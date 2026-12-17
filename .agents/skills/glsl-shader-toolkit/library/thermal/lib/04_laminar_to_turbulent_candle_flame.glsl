#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// Material IDs
const float MAT_BENCH = 0.0;
const float MAT_WAX   = 1.0;
const float MAT_POOL  = 2.0;
const float MAT_WICK  = 3.0;

const float PI = 3.14159265359;

// ---------------------------------------------------------------------------
// Hash & Noise Utilities (pure procedural, zero external assets)
// ---------------------------------------------------------------------------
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

float ign(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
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
    mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = m * p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// ---------------------------------------------------------------------------
// SDF Primitives & Boolean Ops
// ---------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

// ---------------------------------------------------------------------------
// Flame Dynamics Helpers
// ---------------------------------------------------------------------------
float flameFlicker(float t, float turb) {
    float calm = 0.025 * sin(t * 3.1) + 0.015 * sin(t * 7.4 + 1.2);
    float gust = 0.12 * sin(t * 11.3) + 0.08 * sin(t * 17.9 + 0.7) + 0.06 * sin(t * 5.7 - 2.1);
    return 1.0 + calm + turb * gust;
}

vec2 flameCenterline(float h, float t, float turb) {
    float hc = max(h, 0.0);
    // Gentle laminar breathing sway
    vec2 calmSway = vec2(
        0.012 * sin(t * 2.3 - hc * 2.5),
        0.008 * cos(t * 1.9 - hc * 2.1)
    ) * pow(hc, 1.3);

    // Draft lean + travelling buoyancy Kelvin-Helmholtz wave
    float draftGust = 0.65 + 0.35 * sin(t * 3.4) * cos(t * 1.7 + 0.6);
    vec2 lean = vec2(0.24 * draftGust, -0.07 * draftGust) * pow(hc, 1.55);

    float wavePhase = hc * 6.8 - t * 10.5;
    vec2 wave = vec2(
        0.075 * sin(wavePhase) + 0.035 * sin(wavePhase * 1.9 + 1.4),
        0.055 * cos(wavePhase * 0.85 - 0.8) + 0.025 * sin(wavePhase * 2.1)
    ) * pow(hc, 1.25);

    return calmSway + turb * (lean + wave);
}

// ---------------------------------------------------------------------------
// Hero SDF: Sculpted Beeswax Pillar + Concave Melted Pool + Braided Wick
// Returns vec2(distance, materialID)
// ---------------------------------------------------------------------------
float sdWick(vec3 p) {
    // Curved cotton wick rising from center of melted wax pool (y=1.18 to y=1.55)
    vec3 w0 = vec3(0.000, 1.18, 0.000);
    vec3 w1 = vec3(0.008, 1.33, 0.004);
    vec3 w2 = vec3(0.024, 1.46, 0.010);
    vec3 w3 = vec3(0.048, 1.545, 0.014);

    float d = sdCapsule(p, w0, w1, 0.025);
    d = smin(d, sdCapsule(p, w1, w2, 0.022), 0.012);
    d = smin(d, sdCapsule(p, w2, w3, 0.018), 0.012);

    // Bulbous charred carbon mushroom tip
    float dTip = length(p - w3) - 0.0255;
    d = smin(d, dTip, 0.010);

    // Braided 3-strand cotton fiber micro-relief along the shaft
    if (d < 0.05 && p.y > 1.19 && p.y < 1.525) {
        vec2 cAxis = mix(w0.xz, w3.xz, clamp((p.y - 1.18) / 0.365, 0.0, 1.0));
        vec2 rel = p.xz - cAxis;
        float ang = atan(rel.y, rel.x);
        float braid = sin(3.0 * ang + p.y * 110.0) * sin(p.y * 55.0 - ang);
        float mask = smoothstep(1.20, 1.26, p.y) * smoothstep(1.53, 1.48, p.y);
        d -= 0.0022 * braid * mask;
    }
    return d;
}

vec2 mapHero(vec3 p) {
    float r = length(p.xz);
    float ang = atan(p.z, p.x);

    // Sculpted beeswax pillar stub (radius ~0.60, undulating melted rim ~1.34..1.42)
    float rimWave = 0.042 * sin(2.0 * ang + 0.65)
                  + 0.024 * cos(3.0 * ang - 1.15)
                  + 0.012 * sin(5.0 * ang + 2.10);
    float topY = 1.37 + rimWave;

    // Subtle hand-poured taper and organic wax undulations on pillar wall
    float yNorm = clamp(p.y / 1.38, 0.0, 1.0);
    float baseRadius = 0.605 - 0.018 * yNorm + 0.012 * sin(yNorm * PI);
    float wallOrganic = 0.008 * sin(3.0 * ang + p.y * 2.4)
                      + 0.005 * cos(5.0 * ang - p.y * 3.8);

    // Solidified wax drip rivulets running down upper half of the pillar
    float drip1 = exp(-pow(sin(0.5 * (ang - 0.85)), 2.0) * 58.0)
                * smoothstep(0.52, 0.88, p.y) * smoothstep(1.40, 1.22, p.y);
    float drip2 = exp(-pow(sin(0.5 * (ang + 1.75)), 2.0) * 72.0)
                * smoothstep(0.74, 1.05, p.y) * smoothstep(1.38, 1.24, p.y);
    float drip3 = exp(-pow(sin(0.5 * (ang - 2.35)), 2.0) * 85.0)
                * smoothstep(0.62, 0.96, p.y) * smoothstep(1.39, 1.25, p.y);
    float drips = 0.026 * drip1 + 0.022 * drip2 + 0.018 * drip3;

    // Slight beaded wax bulge at the bottom of the main drip
    float bead1 = exp(-pow(sin(0.5 * (ang - 0.85)), 2.0) * 90.0)
                * exp(-pow((p.y - 0.64) * 14.0, 2.0)) * 0.016;
    float bead2 = exp(-pow(sin(0.5 * (ang + 1.75)), 2.0) * 110.0)
                * exp(-pow((p.y - 0.84) * 16.0, 2.0)) * 0.013;

    float waxR = baseRadius + wallOrganic + drips + bead1 + bead2;

    // Rounded cylinder for pillar body
    vec2 dCyl = vec2(r - waxR, abs(p.y - 0.5 * topY) - 0.5 * topY);
    float dPillar = length(max(dCyl, 0.0)) + min(max(dCyl.x, dCyl.y), 0.0);
    // Soften top/bottom bevel slightly
    dPillar -= 0.022;
    // Flatten exact bottom contact on bench y = 0
    dPillar = smax(dPillar, -p.y, 0.014);

    // Carve smooth concave melted bowl out of the top
    vec3 bowlP = p - vec3(0.0, 1.44, 0.0);
    bowlP.xz *= vec2(1.0, 1.03);
    float dBowl = length(bowlP * vec3(1.0, 1.72, 1.0)) - 0.485;
    float dWax = smax(dPillar, -dBowl, 0.055);

    // Subtle wax surface micro-ripples (tiny, Lipschitz-safe)
    if (dWax < 0.08) {
        float waxGrain = (noise3(p * 18.0) - 0.5) * 0.0018;
        dWax += waxGrain;
    }

    // Liquid melted wax pool inside the concave cavity (with gentle wall meniscus)
    float meniscus = 0.024 * smoothstep(0.24, 0.47, r);
    float poolH = 1.235 + meniscus;
    float dPool = max(p.y - poolH, r - 0.495);
    dPool = max(dPool, 1.05 - p.y);

    // Braided cotton wick
    float dWick = sdWick(p);

    // Combine hero parts with clean material IDs
    vec2 res = vec2(dWax, MAT_WAX);
    if (dPool < res.x) {
        res = vec2(dPool, MAT_POOL);
    }
    if (dWick < res.x) {
        res = vec2(dWick, MAT_WICK);
    }
    return res;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p).x);
}

// ---------------------------------------------------------------------------
// Zero-Bug Rule (1): Unit-weight tetrahedral normals
// ---------------------------------------------------------------------------
vec3 calcNormalHero(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e).x +
        k.yyx * mapHero(p + k.yyx * e).x +
        k.yxy * mapHero(p + k.yxy * e).x +
        k.xxx * mapHero(p + k.xxx * e).x
    );
}

// ---------------------------------------------------------------------------
// Zero-Bug Rule (3): Hero-only soft shadow (clean min(res, k*h/t), no ph)
// ---------------------------------------------------------------------------
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 44; i++) {
        float h = mapHero(ro + rd * t).x;
        res = min(res, k * h / t);
        if (res < 0.004 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient occlusion against hero + bench
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.08 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 1.85 * occ, 0.12, 1.0);
}

// ---------------------------------------------------------------------------
// Studio Environment Sky (Softboxes + Negative-Fill Flags)
// ---------------------------------------------------------------------------
vec3 studioSky(vec3 rd, int lightMode) {
    float up = clamp(rd.y, -1.0, 1.0);
    // Smooth dark studio cyclorama gradient (never pure zero black)
    vec3 baseSky = mix(vec3(0.024, 0.025, 0.029), vec3(0.052, 0.056, 0.066), smoothstep(-0.15, 0.75, up));

    if (lightMode == 1) {
        baseSky = vec3(mix(0.06, 0.14, smoothstep(-0.2, 0.8, up)));
    } else if (lightMode == 3) {
        baseSky = mix(vec3(0.022, 0.024, 0.030), vec3(0.048, 0.054, 0.068), smoothstep(-0.15, 0.75, up));
    }

    // Overhead diffused studio softbox
    float topBox = smoothstep(0.62, 0.88, rd.y) * smoothstep(0.65, 0.15, abs(rd.x)) * smoothstep(0.65, 0.15, abs(rd.z));

    // Left key softbox
    vec3 keyDir = normalize(vec3(-0.75, 0.45, 0.48));
    float keyBox = smoothstep(0.84, 0.96, dot(rd, keyDir));

    // Right cool fill strip
    vec3 fillDir = normalize(vec3(0.82, 0.30, 0.48));
    float fillBox = smoothstep(0.82, 0.96, dot(rd, fillDir));

    // Back rim softbox (strong in backlit mode)
    vec3 backDir = normalize(vec3(-0.10, 0.28, -0.95));
    float backBox = smoothstep(0.76, 0.95, dot(rd, backDir));

    // Negative-fill flags on lower sides to carve studio contrast
    float negFlagL = smoothstep(0.78, 0.93, dot(rd, normalize(vec3(-0.92, -0.05, -0.38))));
    float negFlagR = smoothstep(0.78, 0.93, dot(rd, normalize(vec3(0.92, -0.05, -0.38))));
    float negMask = 1.0 - 0.55 * max(negFlagL, negFlagR);

    vec3 col = baseSky * negMask;
    if (lightMode == 0) {
        col += vec3(0.32, 0.34, 0.38) * topBox * 0.45;
        col += vec3(0.40, 0.42, 0.48) * keyBox * 0.38;
        col += vec3(0.24, 0.30, 0.40) * fillBox * 0.35;
        col += vec3(0.28, 0.32, 0.38) * backBox * 0.22;
    } else if (lightMode == 1) {
        col += vec3(0.55) * topBox * 0.55;
        col += vec3(0.70) * keyBox * 0.65;
        col += vec3(0.32) * fillBox * 0.45;
    } else if (lightMode == 2) {
        // Grazing raking softbox from hard side
        vec3 grazeDir = normalize(vec3(-0.94, 0.18, 0.28));
        float grazeBox = smoothstep(0.86, 0.97, dot(rd, grazeDir));
        col += vec3(0.95, 0.92, 0.88) * grazeBox * 0.72;
        col += vec3(0.18, 0.21, 0.26) * topBox * 0.22;
    } else {
        // Backlit mode
        col += vec3(1.15, 1.08, 0.98) * backBox * 0.85;
        col += vec3(0.22, 0.26, 0.34) * topBox * 0.28;
    }
    return col;
}

// ---------------------------------------------------------------------------
// Volumetric Layered Diffusion Flame
//   1. Blue CH-radical outer base cup
//   2. Dark unburnt fuel vapor cone
//   3. Luminous golden-yellow incandescent soot mantle
//   4. Turbulent flickering tip pinch-off (uOpen: 0=laminar -> 1=turbulent)
// ---------------------------------------------------------------------------
vec2 intersectBox(vec3 ro, vec3 rd, vec3 bMin, vec3 bMax) {
    vec3 invD = 1.0 / (rd + vec3(1e-7));
    vec3 t0 = (bMin - ro) * invD;
    vec3 t1 = (bMax - ro) * invD;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    float tNear = max(max(tsm.x, tsm.y), tsm.z);
    float tFar  = min(min(tbg.x, tbg.y), tbg.z);
    return vec2(tNear, tFar);
}

void renderFlameVolume(
    vec3 ro, vec3 rd, float tMax, float t, float turb, int lightMode,
    out vec3 outEmit, out float outTrans
) {
    outEmit = vec3(0.0);
    outTrans = 1.0;

    float y0 = 1.355;
    float H_f = mix(1.08, 1.62, turb);
    float R_f = mix(0.205, 0.235, turb);

    vec3 bMin = vec3(-0.78, 1.24, -0.78);
    vec3 bMax = vec3( 0.92, y0 + H_f * 1.42, 0.78);
    vec2 boxHit = intersectBox(ro, rd, bMin, bMax);

    float tStart = max(boxHit.x, 0.02);
    float tEnd   = min(boxHit.y, tMax);
    float flicker = flameFlicker(t, turb);

    vec3 accum = vec3(0.0);
    float trans = 1.0;

    if (tEnd > tStart) {
    const int STEPS = 48;
    float dt = (tEnd - tStart) / float(STEPS);
    float jitter = ign(gl_FragCoord.xy);

    for (int i = 0; i < STEPS; i++) {
        float s = tStart + (float(i) + jitter) * dt;
        vec3 q = ro + rd * s;

        float h = (q.y - y0) / H_f;
        if (h < -0.06 || h > 1.38) continue;

        vec2 cXZ = flameCenterline(h, t, turb);
        vec2 relXZ = q.xz - cXZ;

        // Rising buoyancy-driven turbulence (negligible at base, grows upward with uOpen)
        float turbAmp = smoothstep(0.16, 0.78, h) * (0.015 + 0.165 * turb);
        vec3 flowP = vec3(relXZ * 4.6, q.y * 3.0 - t * (3.8 + 2.8 * turb));
        float nA = fbm3(flowP) - 0.5;
        float nB = fbm3(flowP * 1.45 + vec3(5.2, -t * 1.8, 8.7)) - 0.5;
        vec2 turbDisp = vec2(nA, nB) * turbAmp;

        vec2 pLocal = relXZ + turbDisp;
        float rad = length(pLocal);

        // Classic teardrop diffusion flame radial profile
        float hClamped = clamp(h, 0.0, 1.0);
        float profile = R_f * pow(max(hClamped + 0.015, 0.0), 0.42) * pow(max(1.0 - hClamped, 0.0), 0.76) * 2.02;
        // Slight breath modulation
        profile *= (1.0 + 0.04 * (flicker - 1.0));

        // 1. Dark unburnt fuel vapor cone (inner core around upper wick)
        float coneH = clamp((h - 0.01) / 0.39, 0.0, 1.0);
        float coneR = profile * 0.58 * (1.0 - coneH);
        float inVaporCone = smoothstep(coneR + 0.028, coneR - 0.015, rad)
                          * smoothstep(-0.02, 0.05, h)
                          * smoothstep(0.42, 0.24, h);

        // 2. Blue CH-radical outer base cup (thin stoichiometric reaction sheet at base)
        float rn = rad / max(profile, 0.008);
        float blueShell = exp(-pow((rn - 0.90) / 0.18, 2.0));
        float blueBottom = exp(-pow(h / 0.045, 2.0)) * smoothstep(1.08, 0.35, rn);
        float blueHeight = smoothstep(-0.04, 0.03, h) * smoothstep(0.36, 0.11, h);
        float blueDensity = (blueShell * blueHeight + blueBottom * 0.65) * (1.0 - 0.75 * inVaporCone);

        // 3. Luminous golden-yellow incandescent soot mantle
        float sootEnv = smoothstep(1.04, 0.68, rn) * smoothstep(0.09, 0.26, h) * smoothstep(1.03, 0.84, h);
        // Annular diffusion shell brightness (brightest in soot reaction sheet, softer core)
        float shellBoost = mix(0.72, 1.28, smoothstep(0.15, 0.72, rn));
        // Carved out by dark vapor cone at lower center
        float sootDensity = sootEnv * shellBoost * (1.0 - 0.92 * inVaporCone);
        // Modulate upper mantle with rising turbulent eddies when uOpen > 0
        float eddyMod = mix(1.0, 0.62 + 0.85 * clamp(nA + 0.55, 0.0, 1.0), smoothstep(0.35, 0.85, h) * turb);
        sootDensity *= eddyMod;

        // 4. Turbulent flickering tip pinch-off wisps (detached pockets above h ~ 0.78)
        float pinchDensity = 0.0;
        if (h > 0.68 && turb > 0.02) {
            float pinchH = (h - 0.70) / 0.62;
            float pinchRad = R_f * 0.42 * (1.0 - 0.72 * clamp(pinchH, 0.0, 1.0));
            // Advected discrete puffing cells
            float puffWave = sin(q.y * 11.5 - t * 14.5 + nA * 3.5);
            float puffMask = smoothstep(0.05, 0.68, puffWave * 0.5 + 0.5);
            float wispNoise = fbm3(vec3(relXZ * 5.8, q.y * 3.8 - t * 6.5));
            float wispShape = smoothstep(pinchRad + 0.05, pinchRad * 0.2, length(relXZ + turbDisp * 1.35));
            pinchDensity = wispShape * smoothstep(0.42, 0.74, wispNoise) * puffMask
                         * smoothstep(0.68, 0.85, h) * smoothstep(1.34, 0.88, h)
                         * smoothstep(0.02, 0.45, turb);
        }

        // Physical blackbody-inspired soot color ramp
        // Hottest pale creamy-yellow near inner-mid mantle -> golden -> deep amber at tip
        float temp = clamp(1.0 - 0.68 * hClamped - 0.22 * rn + 0.16 * (1.0 - rn) * smoothstep(0.2, 0.55, h), 0.0, 1.0);
        vec3 colHot   = vec3(1.00, 0.94, 0.74);
        vec3 colGold  = vec3(1.00, 0.62, 0.15);
        vec3 colAmber = vec3(0.95, 0.27, 0.03);
        vec3 sootCol  = mix(colAmber, mix(colGold, colHot, smoothstep(0.42, 0.92, temp)), smoothstep(0.05, 0.58, temp));

        // CH* / C2* radical blue-cyan emission
        vec3 blueCol = mix(vec3(0.14, 0.36, 1.25), vec3(0.28, 0.62, 1.48), smoothstep(0.0, 0.25, h));

        // Pinch-off tip wisps are cooler incandescent orange-red soot
        vec3 pinchCol = mix(vec3(0.92, 0.24, 0.03), vec3(1.00, 0.52, 0.10), clamp(1.0 - (h - 0.75) * 1.8, 0.0, 1.0));

        vec3 stepEmit = sootCol * sootDensity * 9.5 * flicker
                      + blueCol * blueDensity * 4.8
                      + pinchCol * pinchDensity * 6.2 * flicker;

        // Absorption: dark vapor cone & incandescent soot absorb slightly for volumetric depth
        float sigmaA = sootDensity * 1.35 + inVaporCone * 1.85 + blueDensity * 0.35 + pinchDensity * 0.95;

        if (lightMode == 1) {
            // Mode 1: pure neutral grayscale, flame emission muted to soft silhouette
            float sil = clamp(sootDensity * 0.45 + blueDensity * 0.28 + pinchDensity * 0.35, 0.0, 1.0);
            stepEmit = vec3(sil * 0.55);
            sigmaA = sil * 0.55 + inVaporCone * 0.25;
        }

        float stepTrans = exp(-sigmaA * dt);
        accum += trans * stepEmit * dt;
        trans *= stepTrans;
        if (trans < 0.02) break;
    }
    }

    // Subtle photographic optical bloom halo around flame core (evaluated for all rays, skip in grayscale silhouette mode)
    if (lightMode != 1) {
        vec2 cMid = flameCenterline(0.38, t, turb);
        vec3 glowCenter = vec3(cMid.x, y0 + H_f * 0.38, cMid.y);
        vec3 toG = glowCenter - ro;
        float tProj = clamp(dot(toG, rd), 0.0, tMax);
        float dLine = length((ro + rd * tProj) - glowCenter);
        float halo = exp(-dLine * 3.4) * 0.14 * flicker + exp(-dLine * 1.4) * 0.038 * flicker;
        accum += vec3(1.00, 0.56, 0.18) * halo;
    }

    outEmit = accum;
    outTrans = trans;
}

// ---------------------------------------------------------------------------
// Physically Inspired PBR + Beeswax SSS Shading
// ---------------------------------------------------------------------------
float D_GGX(float NoH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_SchlickGGX(float NoV, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    return NoV / (NoV * (1.0 - k) + k);
}

float G_Smith(float NoV, float NoL, float rough) {
    return G_SchlickGGX(NoV, rough) * G_SchlickGGX(NoL, rough);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectBRDF(vec3 N, vec3 V, vec3 L, vec3 albedo, float rough, vec3 F0) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float D = D_GGX(NoH, rough);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-5);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;
    return (diff + spec) * NoL;
}

// Beer-Lambert optical thickness & subsurface scattering through beeswax
vec3 evalWaxSSS(vec3 p, vec3 N, vec3 V, vec3 flamePos, vec3 flameCol, float turb) {
    vec3 toFlame = flamePos - p;
    float dist = length(toFlame);
    vec3 L = toFlame / max(dist, 0.001);

    // Sample interior thickness along direction toward flame
    float thick = 0.0;
    float d1 = mapHero(p + L * 0.09).x;
    float d2 = mapHero(p + L * 0.22).x;
    float d3 = mapHero(p + L * 0.40).x;
    thick += max(-d1, 0.0) * 1.15;
    thick += max(-d2, 0.0) * 1.65;
    thick += max(-d3, 0.0) * 2.10;

    // Additional depth attenuation down the candle body (upper rim glows brightest)
    float depthFromTop = max(1.34 - p.y, 0.0);
    float optDepth = thick * 3.8 + depthFromTop * 2.15 + dist * 0.45;

    // Beeswax Beer-Lambert spectral absorption (red passes farthest, green mid, blue rapid)
    vec3 sigmaWax = vec3(1.05, 2.55, 5.85);
    vec3 transmittance = exp(-sigmaWax * optDepth);

    // Forward-scattering phase + soft wrap around the rim
    float wrap = clamp(dot(N, L) * 0.5 + 0.5, 0.0, 1.0);
    float backScatter = pow(clamp(dot(V, -L) * 0.5 + 0.5, 0.0, 1.0), 2.0);
    float rimThin = smoothstep(0.92, 1.38, p.y);

    float atten = 1.0 / (0.35 + dist * dist * 1.35);
    vec3 sss = flameCol * transmittance * atten * (0.65 + 0.55 * wrap + 0.45 * backScatter + 0.85 * rimThin);
    return sss * 2.65;
}

// ---------------------------------------------------------------------------
// ACES Filmic Tone Mapping (calibrated for hero lum 10-248, 0% black/clipped)
// ---------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    vec3 mapped = clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    // Soft ceiling compression to guarantee zero clipped pixels (<= 248/255)
    return mapped * 0.945;
}

// ---------------------------------------------------------------------------
// Main Render
// ---------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;
    float t = uTime;
    float turb = clamp(uOpen, 0.0, 1.0);
    float flicker = flameFlicker(t, turb);

    // Camera setup: uCamMode 0 = Hero, 1 = ~2.5x Macro on wax pool, wick & flame base
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(0.30, 1.88, 1.78);
        ta = vec3(0.01, 1.46, 0.00);
        focal = 2.35;
    } else {
        ro = vec3(0.55, 1.55, 5.85);
        ta = vec3(0.02, 1.15, 0.00);
        focal = 1.65;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch solid scene (hero + bench plane y = 0)
    float tHit = 0.0;
    bool hit = false;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * tHit;
        float d = mapScene(p);
        if (d < 0.0006) {
            hit = true;
            break;
        }
        tHit += d * 0.85;
        if (tHit > 18.0) break;
    }

    // Flame light sources
    vec2 fMidXZ = flameCenterline(0.36, t, turb);
    vec3 flamePos = vec3(fMidXZ.x, 1.68 + 0.14 * turb, fMidXZ.y);
    vec3 flameCol = vec3(1.00, 0.62, 0.22) * (1.85 * flicker);
    if (uLightMode == 1) {
        flameCol = vec3(0.0); // Neutral grayscale mode mutes flame lighting
    }

    // Studio key & fill directions per uLightMode
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    if (uLightMode == 0) {
        // Hero mode: subtle cool-neutral studio fill so flame warmth dominates
        keyDir  = normalize(vec3(-0.72, 0.56, 0.42));
        keyCol  = vec3(0.42, 0.46, 0.54);
        fillDir = normalize(vec3(0.78, 0.34, 0.52));
        fillCol = vec3(0.22, 0.27, 0.36);
        rimDir  = normalize(vec3(-0.18, 0.42, -0.89));
        rimCol  = vec3(0.34, 0.38, 0.48);
    } else if (uLightMode == 1) {
        // Pure neutral grayscale studio inspection
        keyDir  = normalize(vec3(-0.68, 0.62, 0.40));
        keyCol  = vec3(1.25);
        fillDir = normalize(vec3(0.75, 0.35, 0.55));
        fillCol = vec3(0.42);
        rimDir  = normalize(vec3(-0.12, 0.45, -0.88));
        rimCol  = vec3(0.48);
    } else if (uLightMode == 2) {
        // Grazing raking key light
        keyDir  = normalize(vec3(-0.95, 0.18, 0.25));
        keyCol  = vec3(1.55, 1.48, 1.38);
        fillDir = normalize(vec3(0.85, 0.22, 0.48));
        fillCol = vec3(0.16, 0.19, 0.24);
        rimDir  = normalize(vec3(0.20, 0.35, -0.91));
        rimCol  = vec3(0.32, 0.36, 0.42);
    } else {
        // Backlit mode
        keyDir  = normalize(vec3(-0.60, 0.45, 0.65));
        keyCol  = vec3(0.24, 0.27, 0.32);
        fillDir = normalize(vec3(0.70, 0.28, 0.65));
        fillCol = vec3(0.18, 0.22, 0.28);
        rimDir  = normalize(vec3(-0.08, 0.26, -0.96));
        rimCol  = vec3(2.15, 2.02, 1.84);
    }

    vec3 col = studioSky(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * tHit;
        vec2 heroHit = mapHero(p);
        float dHero = heroHit.x;

        // Zero-Bug Rule (2): explicit bench vs hero classification
        bool isBench = (p.y <= dHero + 0.001);
        float matID = isBench ? MAT_BENCH : heroHit.y;

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormalHero(p);
        vec3 V = -rd;

        // Material parameters
        vec3 albedo = vec3(0.5);
        float rough = 0.45;
        vec3 F0 = vec3(0.04);
        vec3 emissive = vec3(0.0);

        if (matID < 0.5) {
            // Dark studio slate bench with subtle micro-grain
            float g1 = noise2(p.xz * 7.5);
            float g2 = noise2(p.xz * 28.0);
            float grain = g1 * 0.65 + g2 * 0.35;
            albedo = mix(vec3(0.052, 0.054, 0.060), vec3(0.082, 0.084, 0.092), grain);
            rough = mix(0.46, 0.32, grain);
            F0 = vec3(0.038);
            // Subtle normal micro-perturbation on bench
            N = normalize(N + vec3(g2 - 0.5, 0.0, g1 - 0.5) * 0.018);
        } else if (matID < 1.5) {
            // Sculpted natural beeswax pillar
            float strata = 0.5 + 0.5 * sin(p.y * 16.0 + noise3(p * 6.0) * 2.2);
            float fine = noise3(p * 24.0);
            albedo = mix(vec3(0.84, 0.69, 0.38), vec3(0.92, 0.78, 0.47), strata * 0.6 + fine * 0.4);
            // Slightly deeper golden-amber near melted rim
            albedo = mix(albedo, vec3(0.82, 0.58, 0.24), smoothstep(1.12, 1.38, p.y) * 0.35);
            rough = mix(0.36, 0.20, smoothstep(1.05, 1.36, p.y));
            F0 = vec3(0.036);
        } else if (matID < 2.5) {
            // Liquid melted wax pool (glossy honey-amber meniscus)
            albedo = vec3(0.54, 0.33, 0.11);
            rough = 0.055;
            F0 = vec3(0.042);
        } else {
            // Braided charred-tip cotton wick
            float charT = smoothstep(1.26, 1.44, p.y);
            float fiber = 0.5 + 0.5 * sin(p.y * 130.0 + atan(p.z, p.x) * 4.0);
            vec3 cottonCol = mix(vec3(0.42, 0.35, 0.24), vec3(0.56, 0.48, 0.34), fiber);
            vec3 charCol   = vec3(0.035, 0.032, 0.030);
            albedo = mix(cottonCol, charCol, charT);
            rough = mix(0.86, 0.72, charT);
            F0 = vec3(0.025);

            // Glowing incandescent carbon ember tip
            float tipGlow = smoothstep(1.505, 1.545, p.y);
            if (uLightMode != 1) {
                emissive = vec3(1.00, 0.28, 0.04) * tipGlow * (2.6 * flicker);
            }
        }

        // Pure neutral grayscale override for uLightMode == 1
        if (uLightMode == 1) {
            float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
            if (matID < 0.5) {
                albedo = vec3(mix(0.14, 0.19, lum * 4.0));
            } else if (matID < 1.5) {
                albedo = vec3(0.56);
            } else if (matID < 2.5) {
                albedo = vec3(0.34);
            } else {
                albedo = vec3(mix(0.32, 0.12, smoothstep(1.28, 1.45, p.y)));
            }
        }

        float ao = calcAO(p, N);
        vec3 shOrigin = p + N * 0.014; // Zero-Bug Rule (3) shadow bias

        // Studio direct lights
        float shKey = softShadow(shOrigin, keyDir, 6.0, 12.0);
        vec3 direct = evalDirectBRDF(N, V, keyDir, albedo, rough, F0) * keyCol * shKey;
        direct += evalDirectBRDF(N, V, fillDir, albedo, rough, F0) * fillCol * (0.5 + 0.5 * ao);
        direct += evalDirectBRDF(N, V, rimDir, albedo, rough, F0) * rimCol * softShadow(shOrigin, rimDir, 6.0, 10.0);

        // Flame direct illumination + soft shadow
        if (uLightMode != 1) {
            vec3 toF = flamePos - p;
            float fDist = length(toF);
            vec3 Lf = toF / max(fDist, 0.001);
            float fAtten = 1.0 / (0.28 + fDist * fDist * 1.15);
            float shFlame = softShadow(shOrigin, Lf, fDist - 0.12, 7.0);
            direct += evalDirectBRDF(N, V, Lf, albedo, rough, F0) * flameCol * fAtten * shFlame;

            // Soft warm wax-glow bounce onto the bench around the candle base
            if (isBench) {
                float rBench = length(p.xz);
                float waxBounce = exp(-max(rBench - 0.60, 0.0) * 1.65) * smoothstep(0.45, 0.66, rBench);
                vec3 bounceCol = vec3(1.00, 0.52, 0.16) * 0.24 * flicker;
                direct += (albedo / PI) * bounceCol * waxBounce * ao;
                // Broad warm flame illumination on bench further out
                float broad = exp(-rBench * 0.62) * 0.28 * flicker;
                direct += (albedo / PI) * vec3(1.00, 0.58, 0.22) * broad * (0.35 + 0.65 * shFlame);
            }

            // Beeswax Subsurface Scattering (SSS) from flame
            if (matID > 0.5 && matID < 1.5) {
                direct += evalWaxSSS(p, N, V, flamePos, flameCol, turb) * albedo;
                // Backlit mode extra studio rim translucency
                if (uLightMode == 3) {
                    float backThick = max(-mapHero(p + rimDir * 0.24).x, 0.0) * 3.2;
                    vec3 backTrans = exp(-vec3(1.05, 2.55, 5.85) * (backThick + 0.45));
                    float backPhase = pow(clamp(dot(V, -rimDir) * 0.5 + 0.5, 0.0, 1.0), 2.5);
                    direct += rimCol * backTrans * albedo * (0.55 + 1.25 * backPhase) * 0.85;
                }
            }

            // Melted wax pool internal glow & crisp flame reflection
            if (matID > 1.5 && matID < 2.5) {
                float rPool = length(p.xz);
                float poolGlow = exp(-rPool * 2.4) * 0.55 * flicker;
                direct += vec3(1.00, 0.54, 0.14) * poolGlow;
            }
        }

        // Studio environment ambient & specular reflection
        vec3 R = reflect(-V, N);
        vec3 envSpec = studioSky(R, uLightMode);
        vec3 envDiff = studioSky(N, uLightMode);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);
        vec3 ambient = (1.0 - F) * albedo * envDiff * 0.52 * ao
                     + F * envSpec * mix(0.85, 0.18, rough) * ao;

        col = direct + ambient + emissive;

        // Subtle studio distance fog on far bench so horizon blends seamlessly
        if (isBench) {
            float fogT = smoothstep(3.8, 13.5, tHit);
            col = mix(col, studioSky(rd, uLightMode), fogT);
        }
    }

    // Composite volumetric layered diffusion flame (occluded by solid geometry at tHit)
    float tVolMax = hit ? tHit : 12.0;
    vec3 flameEmit;
    float flameTrans;
    renderFlameVolume(ro, rd, tVolMax, t, turb, uLightMode, flameEmit, flameTrans);
    col = col * flameTrans + flameEmit;

    // Gentle exposure & ACES filmic tone mapping
    float exposure = (uLightMode == 1) ? 1.08 : 1.05;
    col *= exposure;
    col = acesToneMap(col);

    // Subtle studio vignette (never crushes to pure black)
    vec2 vUv = gl_FragCoord.xy / uResolution - 0.5;
    float vig = 1.0 - 0.16 * dot(vUv, vUv);
    col *= vig;

    // Linear to sRGB gamma + subtle lift floor to guarantee 0% pure-black pixels
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    col = max(col, vec3(0.042));

    // Enforce pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(g);
    }

    fragColor = vec4(col, 1.0);
}
