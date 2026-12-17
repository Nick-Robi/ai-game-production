#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// Locked Unified Arcane Palette
const vec3 COL_FLOOR = vec3(0.03, 0.05, 0.12);
const vec3 COL_COBALT = vec3(0.08, 0.32, 0.98);
const vec3 COL_CYAN = vec3(0.10, 0.85, 1.00);
const vec3 COL_GOLD = vec3(1.00, 0.68, 0.18);
const vec3 COL_CORE = vec3(1.00, 0.96, 0.86);

const float PI = 3.14159265;
const float TAU = 6.28318530;

// -----------------------------------------------------------------------------
// Math & Noise Helpers
// -----------------------------------------------------------------------------

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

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

// Smooth Interleaved Gradient Noise (eliminates harsh stipple)
float ign(vec2 fragCoord) {
    return fract(52.9829189 * fract(dot(fragCoord, vec2(0.06711056, 0.00583715))));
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

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; ++i) {
        v += a * noise2(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; ++i) {
        v += a * noise3(p);
        p = p * 2.04 + vec3(13.7, 29.3, 47.1);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// Arcane Rune SDF (2D) - Concave Diamond Star, Hourglass Sigil, Arcane Circle
// -----------------------------------------------------------------------------

float sdSeg2(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-5), 0.0, 1.0);
    return length(pa - ba * h);
}

float sdRune(vec2 p, float kind) {
    int k = int(mod(floor(kind), 4.0));
    if (k == 0) {
        // 4-point concave arcane star / diamond
        vec2 q = abs(p);
        float d1 = sdSeg2(q, vec2(0.0, 0.38), vec2(0.11, 0.11));
        float d2 = sdSeg2(q, vec2(0.11, 0.11), vec2(0.38, 0.0));
        float d3 = abs(length(p) - 0.08);
        return min(min(d1, d2), d3);
    } else if (k == 1) {
        // Hourglass / Gemini arcane sigil
        vec2 q = abs(p);
        float topBar = sdSeg2(q, vec2(0.0, 0.34 - 0.12 * q.x), vec2(0.28, 0.30));
        float waist = sdSeg2(q, vec2(0.17, 0.31), vec2(0.09, 0.0));
        float crossBar = sdSeg2(q, vec2(0.0, 0.0), vec2(0.12, 0.0));
        return min(min(topBar, waist), crossBar);
    } else if (k == 2) {
        // Runic diamond with inner dot
        vec2 q = abs(p);
        float dDia = abs((q.x + q.y) - 0.34) * 0.7071;
        float dDot = abs(length(p) - 0.07);
        return min(dDia, dDot);
    } else {
        // Arcane ring with cross-ticks
        float dRing = abs(length(p) - 0.25);
        vec2 q = abs(p);
        float dTick = min(
            sdSeg2(q, vec2(0.18, 0.0), vec2(0.36, 0.0)),
            sdSeg2(q, vec2(0.0, 0.18), vec2(0.0, 0.36))
        );
        return min(dRing, dTick);
    }
}

// -----------------------------------------------------------------------------
// Wet Tiled Obsidian Arena Floor SDF & Unit-Weight Normals
// -----------------------------------------------------------------------------

float floorTileHeight(vec2 xz, out float groutMask, out float puddleMask, out float tileId) {
    vec2 p = rot2(0.46) * xz;
    float tileSize = 1.32;
    vec2 g = p / tileSize;
    vec2 id = floor(g);
    vec2 f = fract(g) - 0.5;
    tileId = hash12(id);

    // Distance to tile border
    vec2 edge = 0.5 - abs(f);
    float minEdge = min(edge.x, edge.y);

    // Bevel & recessed grout groove
    float bevel = smoothstep(0.012, 0.045, minEdge);
    groutMask = 1.0 - smoothstep(0.008, 0.022, minEdge);

    // Subtle per-tile tilt and height offset
    float tileOffset = (tileId - 0.5) * 0.008;

    // Puddle mask (smooth wet pools across obsidian)
    float nLarge = fbm2(xz * 0.55 + vec2(3.2, -1.7));
    puddleMask = smoothstep(0.46, 0.65, nLarge);

    // Stone micro-roughness relief (damped inside puddles)
    float stoneGrain = fbm2(p * 4.8 + id * 7.3) - 0.5;
    float microPit = noise2(p * 19.0) - 0.5;
    float stoneH = (stoneGrain * 0.014 + microPit * 0.004) * (1.0 - 0.85 * puddleMask);

    // Subtle concentric portal ripple inside wet puddles
    float r = length(xz);
    float loopPh = uTime * (TAU / 3.0);
    float ripple = sin(r * 18.0 - loopPh * 2.0) * exp(-r * 0.65) * 0.0032 * puddleMask;

    return tileOffset + bevel * 0.022 + stoneH + ripple;
}

float mapFloorSDF(vec3 p) {
    float g, pud, tid;
    float h = floorTileHeight(p.xz, g, pud, tid);
    return p.y - h;
}

vec3 calcFloorNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.0035;
    return normalize(
        k.xyy * mapFloorSDF(p + k.xyy * e) +
        k.yyx * mapFloorSDF(p + k.yyx * e) +
        k.yxy * mapFloorSDF(p + k.yxy * e) +
        k.xxx * mapFloorSDF(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Sweeping 3D Cobalt Warp Ribbon Parametric Curves (Analytic Smooth Rendering)
// -----------------------------------------------------------------------------

vec3 warpCurvePrimary(float s, float ph) {
    float breath = 0.035 * sin(ph);
    float a = mix(0.95, 5.05, s);
    float rad = mix(1.48, 0.36, smoothstep(0.0, 0.85, s)) + 0.35 * sin(s * PI);
    float x = cos(a) * rad - 0.42 * (1.0 - s);
    float z = sin(a) * rad * 0.68 - 0.32 * (1.0 - s);
    float y = 2.65 * pow(max(1.0 - s * 1.06, 0.0), 1.48) + 0.14 + breath * (1.0 - s);
    float tail = smoothstep(0.76, 1.0, s);
    x += tail * 1.12;
    z += tail * 0.28;
    y += tail * tail * 0.26;
    return vec3(x, y, z);
}

vec3 warpCurveSecondary(float s, float ph) {
    float a = mix(-0.4, 3.6, s) + 0.25 * sin(ph);
    float rad = mix(1.35, 0.12, smoothstep(0.0, 1.0, s));
    float x = cos(a) * rad * 0.85 + 0.22 * (1.0 - s);
    float z = sin(a) * rad * 0.75;
    float y = 2.15 * pow(max(1.0 - s, 0.0), 1.35) + 0.12;
    return vec3(x, y, z);
}

// Exact ray-to-3D-segment closest distance, returns vec3(dist, segParam, rayT)
vec3 raySegClosest(vec3 ro, vec3 rd, float maxT, vec3 a, vec3 b) {
    vec3 ba = b - a;
    vec3 w0 = ro - a;
    float d_bb = max(dot(ba, ba), 1e-6);
    float d_rb = dot(rd, ba);
    float d_rw = dot(rd, w0);
    float d_bw = dot(ba, w0);
    float denom = d_bb - d_rb * d_rb;
    float u = (denom > 1e-5) ? clamp((d_bw - d_rb * d_rw) / denom, 0.0, 1.0) : 0.0;
    float t = clamp(d_rb * u - d_rw, 0.0, maxT);
    u = clamp(dot(ro + rd * t - a, ba) / d_bb, 0.0, 1.0);
    float d = length((ro + rd * t) - (a + ba * u));
    return vec3(d, u, t);
}

// Smooth, zero-grain analytic evaluation of the sweeping cobalt warp ribbons & electric spine
vec4 evalAnalyticRibbons(vec3 ro, vec3 rd, float maxT, float loopPh, float openAmt, bool isReflection) {
    vec3 col = vec3(0.0);
    float alpha = 0.0;

    // 1. Primary sweeping cobalt warp ribbon (20 smooth segments)
    int segs = isReflection ? 12 : 20;
    float minD = 1e5;
    float bestS = 0.0;
    float bestT = maxT;
    vec3 bestP = vec3(0.0);

    vec3 prev = warpCurvePrimary(0.0, loopPh);
    for (int i = 1; i <= 20; ++i) {
        if (i > segs) break;
        float s0 = float(i - 1) / float(segs);
        float s1 = float(i) / float(segs);
        vec3 curr = warpCurvePrimary(s1, loopPh);
        vec3 res = raySegClosest(ro, rd, maxT, prev, curr);
        if (res.x < minD && res.z > 0.05) {
            minD = res.x;
            bestS = mix(s0, s1, res.y);
            bestT = res.z;
            bestP = ro + rd * res.z;
        }
        prev = curr;
    }

    float ribWidth = mix(0.068, 0.145, smoothstep(0.0, 0.85, bestS));
    if (minD < ribWidth * 5.2 && bestT < maxT) {
        float s = bestS;
        float coreD = minD / max(ribWidth, 0.01);
        float tipFade = smoothstep(0.0, 0.08, s) * smoothstep(1.0, 0.94, s);

        // Smooth flowing plasma texture along ribbon
        float flow = fbm3(bestP * 2.4 - vec3(0.0, uTime * 1.1, s * 3.0));
        float wispFlow = fbm3(bestP * 4.2 + vec3(s * 5.0 - uTime * 1.8, 0.0, 2.3));

        // Silky deep cobalt plasma body + outer soft aura
        float body = exp(-coreD * coreD * 2.2) * (0.78 + 0.42 * flow);
        float softAura = exp(-coreD * 1.15) * (0.28 + 0.52 * wispFlow);

        // Smooth crackling electric blue-white lightning spine along the arc
        float crackle = (sin(s * 34.0 - loopPh * 2.0) * 0.45 +
                         sin(s * 67.0 + loopPh * 3.0) * 0.30 +
                         (wispFlow - 0.5) * 0.9) * 0.036;
        float bolt = exp(-pow((minD - abs(crackle)) / 0.018, 2.0)) * (0.7 + 0.3 * sin(s * 24.0 - loopPh * 2.0));

        // Cyan-turquoise inner energy peeling off into the portal
        float cyanTrail = exp(-coreD * 1.35) * smoothstep(0.28, 0.88, s) * (0.45 + 0.55 * wispFlow);
        // Incandescent white-gold implosion slash near the portal entry
        float slashFlash = smoothstep(0.68, 0.95, s);

        vec3 ribCol = COL_COBALT * (body * 1.35 + softAura * 0.55);
        ribCol += mix(COL_COBALT, COL_CORE, 0.80) * bolt * 1.75;
        ribCol += COL_CYAN * cyanTrail * 0.85;
        ribCol += mix(COL_CYAN, COL_CORE, 0.80) * body * slashFlash * (1.45 + 0.95 * openAmt);

        col += ribCol * tipFade;
        alpha = max(alpha, clamp((body + bolt * 0.7) * tipFade, 0.0, 1.0));
    }

    // 2. Secondary inward-spiraling cobalt/cyan counter-ribbon
    if (!isReflection) {
        float minD2 = 1e5;
        float bestS2 = 0.0;
        float bestT2 = maxT;
        vec3 prev2 = warpCurveSecondary(0.0, loopPh);
        const int SEGS2 = 14;
        for (int i = 1; i <= SEGS2; ++i) {
            float s0 = float(i - 1) / float(SEGS2);
            float s1 = float(i) / float(SEGS2);
            vec3 curr2 = warpCurveSecondary(s1, loopPh);
            vec3 res2 = raySegClosest(ro, rd, maxT, prev2, curr2);
            if (res2.x < minD2 && res2.z > 0.05) {
                minD2 = res2.x;
                bestS2 = mix(s0, s1, res2.y);
                bestT2 = res2.z;
            }
            prev2 = curr2;
        }
        if (minD2 < 0.28 && bestT2 < maxT) {
            float w2 = mix(0.036, 0.068, bestS2);
            float body2 = exp(-pow(minD2 / w2, 2.0));
            float aura2 = exp(-minD2 / (w2 * 2.4)) * 0.3;
            float fade2 = smoothstep(0.0, 0.14, bestS2) * smoothstep(1.0, 0.86, bestS2);
            vec3 c2 = mix(COL_COBALT, COL_CYAN, bestS2 * 0.85);
            col += c2 * (body2 * 0.95 + aura2) * fade2;
            alpha = max(alpha, body2 * fade2 * 0.5);
        }
    }

    return vec4(col, alpha);
}

// -----------------------------------------------------------------------------
// Etched Golden-White Runic Arrival Rings & Swirling Cyan Floor Portal
// -----------------------------------------------------------------------------

vec3 evalFloorPortal(vec2 xz, float loopT, float loopPh, float openAmt, float emissiveScale) {
    float r = length(xz);
    float ang = atan(xz.y, xz.x);
    vec3 col = vec3(0.0);

    float pulse = 1.0 + 0.03 * sin(loopPh) + 0.05 * openAmt;
    float rs = r / pulse;

    // 1. Concentric glowing golden-white arrival rings
    float ringInner = exp(-pow((rs - 0.86) / 0.028, 2.0));
    float ringMain = exp(-pow((rs - 1.04) / 0.038, 2.0));
    float ringOuter = exp(-pow((rs - 1.21) / 0.014, 2.0));
    float ringHalo = exp(-pow((rs - 0.96) / 0.14, 2.0)) * 0.30;

    // Expanding 3s shockwave ring
    float waveR = 0.35 + loopT * 1.45;
    float waveFade = sin(loopT * PI);
    float ringWave = exp(-pow((r - waveR) / 0.030, 2.0)) * waveFade * (0.38 + 0.45 * openAmt);

    float shimmer = 0.84 + 0.16 * sin(ang * 6.0 - loopPh * 2.0) * sin(ang * 3.0 + loopPh);
    vec3 ringCol = mix(COL_GOLD, COL_CORE, 0.48) * (ringMain * 1.40 + ringInner * 1.05 + ringOuter * 0.48) * shimmer;
    ringCol += COL_GOLD * ringHalo * (0.65 + 0.35 * openAmt);
    ringCol += mix(COL_CYAN, COL_CORE, 0.45) * ringWave * 0.72;
    col += ringCol;

    // 2. Swirling turquoise-cyan spatial vortex inside the rings
    float innerMask = smoothstep(1.00, 0.72, rs);
    if (innerMask > 0.001) {
        float swirlAng = ang + 3.4 * exp(-rs * 1.5) - loopPh;
        float spiral1 = 0.5 + 0.5 * sin(swirlAng * 3.0 + rs * 16.0 - loopPh * 2.0);
        float spiral2 = 0.5 + 0.5 * sin(swirlAng * 5.0 - rs * 22.0 + loopPh);
        float vortexNoise = fbm2(vec2(cos(swirlAng), sin(swirlAng)) * (2.2 + rs * 2.5) + vec2(loopT * 1.5));
        float vortex = pow(spiral1 * 0.65 + spiral2 * 0.35, 1.65) * (0.50 + 0.65 * vortexNoise);

        vec3 portalCol = mix(COL_COBALT, COL_CYAN, smoothstep(0.86, 0.18, rs));
        portalCol = mix(portalCol, COL_CORE, exp(-rs * rs * 10.0) * (0.50 + 0.35 * openAmt));
        col += portalCol * (0.16 + 0.82 * vortex) * innerMask * (0.85 + 0.35 * openAmt);

        // Fine golden stardust motes swirling inside the portal
        vec2 dustUV = rot2(-loopPh * 0.35) * xz * 14.0;
        vec2 did = floor(dustUV);
        vec2 df = fract(dustUV) - 0.5;
        float dh = hash12(did);
        if (dh > 0.78) {
            vec2 off = (vec2(hash12(did + 11.3), hash12(did + 27.9)) - 0.5) * 0.55;
            float sparkle = exp(-dot(df - off, df - off) * 95.0);
            float tw = 0.5 + 0.5 * sin(loopPh * 2.0 + dh * TAU * 3.0);
            col += mix(COL_GOLD, COL_CORE, 0.45) * sparkle * tw * innerMask * 1.15;
        }
    }

    // 3. Etched arcane runes arranged around the ring perimeter & outside tiles
    if (r > 0.65 && r < 2.25) {
        float nRunes = 16.0;
        float aRot = ang + loopPh * 0.125;
        float sector = floor((aRot + PI) / TAU * nRunes);
        float segAng = (sector + 0.5) / nRunes * TAU - PI;
        vec2 rPos = vec2(cos(segAng), sin(segAng)) * (1.13 * pulse);
        vec2 local = rot2(-segAng) * (xz - rPos) * 11.5;
        float dRune = sdRune(local, sector);
        float runeGlow = exp(-dRune * 24.0) * 0.90 + exp(-dRune * 7.5) * 0.20;
        col += mix(COL_GOLD, COL_CORE, 0.42) * runeGlow * 0.88;

        const int OUT_RUNES = 6;
        for (int i = 0; i < OUT_RUNES; ++i) {
            float fi = float(i);
            float oa = fi * 1.08 + 0.45;
            float orad = 1.42 + 0.26 * hash11(fi * 3.7 + 1.2);
            vec2 op = vec2(cos(oa), sin(oa)) * orad;
            vec2 oloc = rot2(-oa + 0.3) * (xz - op) * 6.5;
            if (length(oloc) < 0.7) {
                float dOut = sdRune(oloc, fi + 1.0);
                float gOut = exp(-dOut * 22.0) * 0.80 + exp(-dOut * 6.5) * 0.18;
                col += mix(COL_GOLD, COL_CORE, 0.35) * gOut * 0.72;
            }
        }
    }

    // 4. Controlled spatial implosion focal flash at center
    float coreFlash = exp(-r * r * 16.0) * (0.55 + 1.15 * openAmt);
    col += mix(COL_CYAN, COL_CORE, 0.68) * coreFlash;

    return col * emissiveScale;
}

// -----------------------------------------------------------------------------
// Tight-Bounded 3D Volumetric Rising Cyan Column & Implosion Core
// -----------------------------------------------------------------------------

vec2 intersectSphere(vec3 ro, vec3 rd, vec3 center, float radius) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - radius * radius;
    float h = b * b - c;
    if (h < 0.0) return vec2(1.0, -1.0);
    h = sqrt(h);
    return vec2(-b - h, -b + h);
}

vec4 evalVolumetricColumn(vec3 ro, vec3 rd, float maxT, float loopPh, float openAmt, bool isReflection) {
    // Tight bounding sphere around the rising column & portal core
    vec2 hit = intersectSphere(ro, rd, vec3(0.0, 1.55, 0.0), 2.15);
    if (hit.y < 0.0) return vec4(0.0);

    float tStart = max(0.05, hit.x);
    float tEnd = min(maxT, hit.y);
    if (tEnd <= tStart) return vec4(0.0);

    int steps = isReflection ? 18 : 48;
    float dt = (tEnd - tStart) / float(steps);
    // Smooth IGN dithering (no harsh random grain)
    float jitter = ign(gl_FragCoord.xy) * 0.5;
    float t = tStart + dt * jitter;

    vec3 accum = vec3(0.0);
    float alpha = 0.0;

    for (int i = 0; i < 48; ++i) {
        if (i >= steps) break;
        vec3 p = ro + rd * t;

        if (p.y > 0.0 && p.y < 3.65) {
            float rXZ = length(p.xz);

            // Towering rising column of shimmering turquoise-cyan spatial wisps
            float colRadius = mix(0.62, 0.30, smoothstep(0.0, 3.2, p.y));
            float colRadial = exp(-pow(rXZ / max(colRadius, 0.05), 2.0));
            float colVert = smoothstep(0.0, 0.14, p.y) * smoothstep(3.6, 0.55, p.y);
            if (colRadial * colVert > 0.015) {
                float twist = p.y * 2.1 - loopPh;
                vec3 wp = vec3(rot2(twist * 0.45) * p.xz * 2.5, p.y * 1.7 - uTime * 1.15);
                float n1 = fbm3(wp);
                float n2 = fbm3(wp * 1.9 + vec3(0.0, -uTime * 1.8, 4.2));
                float wisp = smoothstep(0.36, 0.80, n1 * 0.65 + n2 * 0.35);

                float baseBurst = exp(-p.y * 2.6) * exp(-rXZ * rXZ * 4.5);
                float colDens = (wisp * colRadial * colVert * 0.72 + baseBurst * 0.62) * (0.82 + 0.45 * openAmt);

                vec3 wispCol = mix(COL_COBALT, COL_CYAN, smoothstep(0.18, 0.72, n1 + baseBurst * 0.45));
                wispCol = mix(wispCol, COL_CORE, clamp(baseBurst * (0.42 + 0.38 * openAmt), 0.0, 0.78));

                accum += wispCol * colDens * dt * 1.25;
                alpha += colDens * dt * 0.30;
            }

            // Central spatial implosion flash core
            vec3 corePos = vec3(0.0, 0.18, 0.0);
            float dCore = length(p - corePos);
            if (dCore < 0.72) {
                float glow = exp(-dCore * dCore * 13.0) * (0.55 + 1.25 * openAmt);
                vec3 cCore = mix(COL_CYAN, COL_CORE, exp(-dCore * 5.0));
                accum += cCore * glow * dt * 1.45;
                alpha += glow * dt * 0.25;
            }
        }
        t += dt;
    }

    return vec4(accum, clamp(alpha, 0.0, 1.0));
}

// -----------------------------------------------------------------------------
// Analytical Floating Bokeh Light Orbs, Golden Rune Sparks & Floating Runes
// -----------------------------------------------------------------------------

vec3 evalParticlesAndBokeh(vec3 ro, vec3 rd, float maxT, float loopT, float loopPh, float openAmt, bool isReflection) {
    vec3 col = vec3(0.0);

    // 1. Ascending cyan-turquoise & golden bokeh light orbs in the vertical column
    int numOrbs = isReflection ? 10 : 28;
    for (int i = 0; i < 28; ++i) {
        if (i >= numOrbs) break;
        float fi = float(i);
        float h1 = hash11(fi * 1.73 + 0.17);
        float h2 = hash11(fi * 3.19 + 2.41);
        float h3 = hash11(fi * 5.47 + 4.83);

        float life = fract(h1 + loopT);
        float fade = smoothstep(0.0, 0.12, life) * smoothstep(1.0, 0.82, life);

        float y = 0.16 + life * 3.45;
        float ang = h2 * TAU + life * (2.2 + h3 * 1.5) + loopPh * 0.25;
        float rad = (0.08 + 0.42 * h3) * mix(0.75, 1.18, life);
        vec3 pos = vec3(cos(ang) * rad, y, sin(ang) * rad);

        vec3 toP = pos - ro;
        float proj = dot(toP, rd);
        if (proj > 0.1 && proj < maxT) {
            float d = length(toP - rd * proj);
            float orbR = mix(0.022, 0.066, pow(h2, 1.8));
            float disc = smoothstep(orbR * 1.15, orbR * 0.65, d);
            float halo = exp(-d * d / max(orbR * orbR * 7.0, 1e-5)) * 0.45;
            vec3 orbCol = (h3 > 0.30) ? mix(COL_CYAN, COL_CORE, 0.22 * disc) : mix(COL_GOLD, COL_CORE, 0.40 * disc);
            float intensity = (1.10 + 0.45 * openAmt) * fade * (0.75 + 0.25 * sin(loopPh * 2.0 + fi * 2.1));
            col += orbCol * (disc * 1.35 + halo) * intensity;
        }
    }

    if (isReflection) return col;

    // 2. Golden stardust sparks trailing along the sweeping cobalt warp ribbon
    const int NUM_SPARKS = 24;
    for (int i = 0; i < NUM_SPARKS; ++i) {
        float fi = float(i);
        float h1 = hash11(fi * 2.31 + 7.1);
        float h2 = hash11(fi * 4.13 + 1.9);
        float h3 = hash11(fi * 6.71 + 3.3);

        float s = fract(h1 + loopT * 0.5);
        float fade = smoothstep(0.0, 0.1, s) * smoothstep(1.0, 0.88, s);
        vec3 basePos = warpCurvePrimary(s, loopPh);
        vec3 jitterPos = (vec3(h2, h3, hash11(fi * 8.1 + 0.5)) - 0.5) * 0.44;
        vec3 pos = basePos + jitterPos;

        vec3 toP = pos - ro;
        float proj = dot(toP, rd);
        if (proj > 0.1 && proj < maxT) {
            float d = length(toP - rd * proj);
            float sp = exp(-d * d / 0.00050) * 1.35 + exp(-d * d / 0.0040) * 0.30;
            float tw = 0.55 + 0.45 * sin(loopPh * 3.0 + fi * 4.0);
            col += mix(COL_GOLD, COL_CORE, 0.42) * sp * tw * fade;
        }
    }

    // 3. Crisp floating golden arcane rune billboards along the ribbon & rising column
    vec3 camRight = normalize(cross(vec3(0.0, 1.0, 0.0), rd));
    vec3 camUp = cross(rd, camRight);
    const int NUM_RUNES = 10;
    for (int i = 0; i < NUM_RUNES; ++i) {
        float fi = float(i);
        vec3 pos;
        float scale;
        float fade = 1.0;
        if (i < 7) {
            float s = (fi + 0.45) / 7.2;
            vec3 cPos = warpCurvePrimary(s, loopPh);
            float outOff = 0.24 + 0.12 * sin(fi * 2.7 + loopPh);
            pos = cPos + vec3(-outOff, 0.12 * cos(fi * 3.1 + loopPh), 0.1 * sin(fi * 1.9));
            scale = 0.13 + 0.04 * hash11(fi * 3.3);
        } else {
            float life = fract(hash11(fi * 2.9) + loopT);
            fade = smoothstep(0.0, 0.15, life) * smoothstep(1.0, 0.8, life);
            float ang = fi * 2.2 + loopPh * 0.4;
            pos = vec3(cos(ang) * 0.38, 0.8 + life * 2.7, sin(ang) * 0.38);
            scale = 0.15;
        }

        vec3 toP = pos - ro;
        float proj = dot(toP, rd);
        if (proj > 0.2 && proj < maxT) {
            vec3 hitDelta = (ro + rd * proj) - pos;
            vec2 uv = vec2(dot(hitDelta, camRight), dot(hitDelta, camUp)) / scale;
            if (dot(uv, uv) < 0.64) {
                uv = rot2(0.18 * sin(loopPh + fi)) * uv;
                float dR = sdRune(uv, fi);
                float glyph = exp(-dR * 26.0) * 1.25 + exp(-dR * 7.5) * 0.24;
                col += mix(COL_GOLD, COL_CORE, 0.40) * glyph * fade;
            }
        }
    }

    return col;
}

// -----------------------------------------------------------------------------
// Environment Sky / Arena Softbox Reflections (Deep Obsidian Contrast)
// -----------------------------------------------------------------------------

vec3 evalArenaEnv(vec3 rd, int lightMode) {
    float up = clamp(rd.y, 0.0, 1.0);
    // Deep obsidian arena ambient (#0B0E12 range after tone map + gamma)
    vec3 sky = mix(COL_FLOOR * 0.12, vec3(0.008, 0.014, 0.032), pow(up, 0.7));

    // Selective cool studio specular softboxes for crisp wet-tile highlights (without washing out)
    vec3 keyDir = (lightMode == 2) ? normalize(vec3(0.86, 0.14, -0.46)) :
                  (lightMode == 3) ? normalize(vec3(-0.12, 0.24, -0.96)) :
                                     normalize(vec3(0.58, 0.40, -0.70));
    float specPanel = pow(max(dot(rd, keyDir), 0.0), (lightMode == 2) ? 22.0 : 18.0);
    float sidePanel = pow(max(dot(rd, normalize(vec3(-0.74, 0.22, -0.63))), 0.0), 20.0);

    vec3 panelTint = (lightMode == 1) ? vec3(0.55) :
                     (lightMode == 3) ? mix(COL_CYAN, vec3(0.70, 0.85, 1.0), 0.55) :
                                        vec3(0.42, 0.58, 0.85);
    float panelGain = (lightMode == 3) ? 0.38 : 0.26;
    sky += panelTint * (specPanel * panelGain + sidePanel * 0.14);

    if (lightMode == 1) {
        float l = dot(sky, vec3(0.299, 0.587, 0.114));
        return vec3(max(l, 0.045));
    }
    return sky;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------

vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main
// -----------------------------------------------------------------------------

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    float loopT = fract(uTime / 3.0);
    float loopPh = loopT * TAU;
    float openAmt = clamp(uOpen, 0.0, 1.0);
    float emissiveScale = (uLightMode == 1) ? 0.12 : 1.0;

    // Camera setup (Hero 3/4 view vs ~2.5x Macro close-up)
    vec3 ro = (uCamMode == 1) ? vec3(0.24, 1.28, 2.02) : vec3(0.32, 3.05, 4.95);
    vec3 ta = (uCamMode == 1) ? vec3(-0.04, 0.20, 0.05) : vec3(-0.14, 0.86, 0.02);
    float fl = (uCamMode == 1) ? 2.25 : 2.02;

    vec3 fwd = normalize(ta - ro);
    vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up = cross(fwd, right);
    vec3 rd = normalize(fwd * fl + right * uv.x + up * uv.y);

    // Background obsidian arena environment
    vec3 col = evalArenaEnv(rd, uLightMode);
    float hitT = 16.0;

    // Intersect dark wet tiled obsidian arena floor (y = 0)
    if (rd.y < -0.001) {
        float tFloor = -ro.y / rd.y;
        if (tFloor > 0.0 && tFloor < hitT) {
            hitT = tFloor;
            vec3 p = ro + rd * tFloor;

            float groutMask, puddleMask, tileId;
            floorTileHeight(p.xz, groutMask, puddleMask, tileId);
            vec3 N = calcFloorNormal(p);
            vec3 V = -rd;
            float NoV = max(dot(N, V), 0.001);

            // Deep dark wet obsidian tile material
            vec3 baseAlbedo = COL_FLOOR * 0.22 * mix(0.76, 1.24, tileId) * (1.0 - 0.62 * groutMask);
            if (uLightMode == 1) {
                baseAlbedo = vec3(mix(0.11, 0.20, tileId) * (1.0 - 0.55 * groutMask));
            }
            float roughness = mix(0.26, 0.042, puddleMask);
            roughness = mix(roughness, 0.72, groutMask);
            float F0 = mix(0.04, 0.13, puddleMask);
            float fresnel = F0 + (1.0 - F0) * pow(1.0 - NoV, 4.8);

            // Key / Grazing / Backlit directional light
            vec3 lightDir = (uLightMode == 2) ? normalize(vec3(0.88, 0.16, -0.44)) :
                            (uLightMode == 3) ? normalize(vec3(-0.12, 0.24, -0.96)) :
                                                normalize(vec3(0.55, 0.48, -0.68));
            vec3 lightCol = (uLightMode == 1) ? vec3(0.95) :
                            (uLightMode == 2) ? vec3(0.85, 0.98, 1.25) * 1.15 :
                            (uLightMode == 3) ? mix(COL_CYAN, vec3(0.80, 0.92, 1.0), 0.5) * 0.85 :
                                                vec3(0.45, 0.62, 0.95) * 0.55;

            vec3 H = normalize(lightDir + V);
            float NoL = max(dot(N, lightDir), 0.0);
            float NoH = max(dot(N, H), 0.0);
            float a2 = max(roughness * roughness, 0.002);
            float denom = NoH * NoH * (a2 - 1.0) + 1.0;
            float D = a2 / max(PI * denom * denom, 1e-4);
            float spec = D * fresnel * 0.18;

            vec3 floorCol = baseAlbedo * (0.24 + 0.65 * NoL * lightCol) + lightCol * spec * NoL;

            // Environment specular reflection across wet tiles
            vec3 R = reflect(rd, N);
            vec3 envRefl = evalArenaEnv(R, uLightMode);
            floorCol += envRefl * fresnel * mix(0.32, 0.95, puddleMask) * (1.0 - 0.78 * groutMask);

            // Analytical local illumination on wet floor from the arcane burst & rings
            float rCenter = length(p.xz);
            float portalFalloff = 1.0 / (1.0 + rCenter * rCenter * 1.15);
            vec3 localLight = mix(COL_CYAN, COL_GOLD, smoothstep(0.45, 1.15, rCenter)) * portalFalloff * (0.36 + 0.28 * openAmt);
            vec3 toCore = normalize(vec3(0.0, 0.45, 0.0) - p);
            vec3 Hc = normalize(toCore + V);
            float specCore = pow(max(dot(N, Hc), 0.0), mix(24.0, 110.0, puddleMask));
            floorCol += (baseAlbedo * 1.8 + vec3(0.14) * specCore * fresnel) * localLight * emissiveScale;

            // Etched golden-white runic arrival rings & swirling cyan portal on floor
            vec3 portalEmit = evalFloorPortal(p.xz, loopT, loopPh, openAmt, emissiveScale);
            floorCol += portalEmit * (1.0 - 0.35 * groutMask);

            // True wet-tile reflection of the 3D teleport column, smooth cobalt ribbon & bokeh orbs
            if (rCenter < 4.5 && groutMask < 0.85) {
                vec3 reflOri = p + N * 0.015;
                vec4 reflRib = evalAnalyticRibbons(reflOri, R, 7.5, loopPh, openAmt, true);
                vec4 reflCol = evalVolumetricColumn(reflOri, R, 7.5, loopPh, openAmt, true);
                vec3 reflOrbs = evalParticlesAndBokeh(reflOri, R, 7.5, loopT, loopPh, openAmt, true);
                float reflStrength = mix(0.24, 0.88, puddleMask) * (0.32 + 0.68 * fresnel) * (1.0 - groutMask);
                floorCol += (reflRib.rgb * 0.80 + reflCol.rgb * 0.75 + reflOrbs * 0.72) * reflStrength * emissiveScale;
            }

            // Subtle dark horizon blend
            float fog = 1.0 - exp(-tFloor * tFloor * 0.006);
            col = mix(floorCol, evalArenaEnv(vec3(rd.x, 0.02, rd.z), uLightMode), fog);
        }
    }

    // Direct 3D analytic smooth cobalt warp ribbons + volumetric cyan column + bokeh/sparks
    vec4 ribbons = evalAnalyticRibbons(ro, rd, hitT, loopPh, openAmt, false);
    vec4 column = evalVolumetricColumn(ro, rd, hitT, loopPh, openAmt, false);
    vec3 particles = evalParticlesAndBokeh(ro, rd, hitT, loopT, loopPh, openAmt, false);

    if (uLightMode == 1) {
        // Pure neutral grayscale with emission muted
        float vAlpha = clamp(max(ribbons.a * 0.45, column.a * 0.32), 0.0, 0.48);
        float vLuma = dot(ribbons.rgb + column.rgb + particles * 0.3, vec3(0.299, 0.587, 0.114));
        col = mix(col, vec3(0.36), vAlpha) + vec3(vLuma * 0.10);
        float finalLuma = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(finalLuma);
    } else {
        col += (ribbons.rgb + column.rgb + particles) * emissiveScale;
    }

    // Gentle cinematic vignette
    float vig = 1.0 - 0.20 * dot(uv, uv);
    col *= clamp(vig, 0.74, 1.0);

    // ACES filmic tone mapping + gamma correction
    col = acesToneMap(col * 0.92);
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    // Deep obsidian floor lift (~lum 8-12/255, guarantees <2% pure black)
    col = max(col, (uLightMode == 1) ? vec3(0.032) : vec3(0.024, 0.030, 0.044));

    fragColor = vec4(col, 1.0);
}
