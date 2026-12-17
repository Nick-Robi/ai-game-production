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
// Hash & Procedural Noise Utilities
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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3D(vec3 x) {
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
        v += a * noise3D(p);
        p = p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

float fbm2(vec2 p) {
    return fbm3(vec3(p.x, 0.37, p.y));
}

// 3D Voronoi returning vec3(F1, F2 - F1, cellId)
vec3 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md1) {
                    md2 = md1;
                    md1 = d;
                    id = o.x;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    float f1 = sqrt(md1);
    float f2 = sqrt(md2);
    return vec3(f1, f2 - f1, id);
}

// Fast 2x2x2 Voronoi for fine crumbs
vec2 voronoiFast(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);
    float md = 8.0;
    float id = 0.0;
    for (int k = 0; k <= 1; k++) {
        for (int j = 0; j <= 1; j++) {
            for (int i = 0; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = 0.15 + 0.70 * hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md) {
                    md = d;
                    id = o.y;
                }
            }
        }
    }
    return vec2(sqrt(md), id);
}

// -----------------------------------------------------------------------------
// SDF Primitives & Helpers
// -----------------------------------------------------------------------------

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h) - mix(ra, rb, h);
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

// -----------------------------------------------------------------------------
// Soil Horizon Boundary Functions
// -----------------------------------------------------------------------------

// Returns vec4(yC, yB, yE, yTop) at horizontal coordinates xz
vec4 getHorizonHeights(vec2 xz) {
    float n1 = fbm2(xz * 1.8 + vec2(1.3, 4.7)) - 0.5;
    float n2 = fbm2(xz * 3.1 + vec2(8.2, 2.1)) - 0.5;
    float n3 = fbm2(xz * 2.4 + vec2(3.9, 9.4)) - 0.5;
    float n4 = fbm2(xz * 4.2 + vec2(5.1, 6.3)) - 0.5;

    // Gentle geological dip from left to right
    float tilt = -0.055 * xz.x + 0.025 * xz.y;

    float yC = 0.36 + tilt * 1.15 + 0.065 * n1 + 0.025 * n2;
    float yB = 0.96 + tilt * 0.85 + 0.055 * n3 + 0.030 * n2;
    float yE = 1.19 + tilt * 0.65 + 0.045 * n2 + 0.022 * n4;
    float yTop = 1.54 + tilt * 0.35 + 0.055 * n3 + 0.030 * n4;

    return vec4(yC, yB, yE, yTop);
}

// -----------------------------------------------------------------------------
// Angular Embedded Pebbles in B-Horizon
// -----------------------------------------------------------------------------

// Returns vec2(dist, pebbleId)
vec2 mapPebbles(vec3 p, vec4 h) {
    // Only evaluate near B-horizon band (with margin for SDF continuity)
    float bandDist = max(h.x - 0.04 - p.y, p.y - (h.y + 0.05));
    if (bandDist > 0.22) {
        return vec2(bandDist + 0.08, 0.0);
    }

    float scale = 5.4;
    vec3 q = p * scale;
    vec3 cell = floor(q);
    vec3 f = fract(q);

    float minD = 1e5;
    float bestId = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 cid = cell + g;
                vec3 rnd = hash33(cid + vec3(19.7, 7.3, 41.1));

                // Sparse distribution (~38% of cells contain a pebble)
                if (rnd.z > 0.40) continue;

                vec3 center = g + 0.22 + 0.56 * rnd;
                vec3 r = f - center;

                // Rotate locally for angular clast orientation
                float a1 = rnd.x * 6.28318;
                float a2 = rnd.y * 6.28318;
                r.xz = rot2(a1) * r.xz;
                r.xy = rot2(a2) * r.xy;

                // Anisotropic stone proportions
                vec3 aspect = vec3(1.0, 1.25 + 0.45 * rnd.x, 0.85 + 0.40 * rnd.y);
                vec3 ra = r * aspect;

                // Angular faceted clast: blend L2 sphere with octahedral / cubic facets
                float rad = 0.16 + 0.14 * hash13(cid + vec3(3.1, 13.7, 29.3));
                float dSphere = length(ra);
                float dOct = (abs(ra.x) + abs(ra.y) + abs(ra.z)) * 0.62;
                float dBoxFac = max(abs(ra.x), max(abs(ra.y), abs(ra.z))) * 1.12;
                float dClast = mix(dSphere, max(dOct, dBoxFac), 0.48) - rad;

                // Scale back to world space
                float dWorld = dClast / (scale * 1.35);
                if (dWorld < minD) {
                    minD = dWorld;
                    bestId = hash13(cid + vec3(53.1, 11.9, 5.7));
                }
            }
        }
    }

    // Clamp to B-horizon vertical band smoothly
    minD = max(minD, bandDist);
    return vec2(minD, bestId);
}

// -----------------------------------------------------------------------------
// Protruding Pale Rootlets from O/A-Horizon
// -----------------------------------------------------------------------------

float mapRootlets(vec3 p, float openAmt) {
    // Quick bounding box cull around upper monolith front/cutaway
    float bCull = sdBox(p - vec3(0.02, 1.25, 0.18), vec3(0.82, 0.42, 0.52));
    if (bCull > 0.18) return bCull + 0.05;

    float d = 1e5;
    float cutX = mix(0.38, -0.14, openAmt);
    float cutZ = mix(0.24, -0.16, openAmt);

    // 9 protruding organic rootlet strands emerging from the O/A-horizon cutaway
    for (int i = 0; i < 9; i++) {
        float fi = float(i);
        float s1 = hash11(fi * 13.7 + 1.1);
        float s2 = hash11(fi * 29.3 + 4.7);
        float s3 = hash11(fi * 47.9 + 9.2);

        // Anchor positions along the front face (z ~ 0.54) and stepped cutaway lip
        vec3 a;
        vec3 dir;
        if (i < 6) {
            // Front face protruding rootlets
            float rx = mix(-0.56, min(cutX - 0.04, 0.30), float(i) / 5.0) + (s1 - 0.5) * 0.06;
            float ry = 1.46 - 0.16 * s2;
            a = vec3(rx, ry, 0.51);
            dir = normalize(vec3((s3 - 0.5) * 0.38, -0.92, 0.32 + 0.25 * s1));
        } else {
            // Stepped cutaway inner face rootlets (revealed more as uOpen increases)
            float tIdx = float(i - 6) / 2.0;
            float rx = mix(cutX + 0.06, 0.56, tIdx);
            float ry = 1.44 - 0.14 * s2;
            a = vec3(rx, ry, cutZ - 0.02);
            dir = normalize(vec3((s3 - 0.5) * 0.35, -0.90, 0.36 + 0.22 * s1));
        }

        float len = 0.15 + 0.19 * s3;
        vec3 mid = a + dir * (len * 0.52) + vec3(sin(fi * 2.1) * 0.028, 0.0, 0.026);
        vec3 tip = a + dir * len + vec3(cos(fi * 3.7) * 0.036, -0.02, 0.018);

        // Subtle organic micro-wiggle along the strand
        vec3 pw = p;
        pw.x += 0.006 * sin(p.y * 42.0 + fi * 3.1);
        pw.z += 0.005 * cos(p.y * 37.0 + fi * 1.9);

        float r0 = 0.0085 + 0.0035 * s1;
        float r1 = 0.0045 + 0.0020 * s2;
        float r2 = 0.0018;

        float dSeg1 = sdCapsule(pw, a, mid, r0, r1);
        float dSeg2 = sdCapsule(pw, mid, tip, r1, r2);
        d = min(d, min(dSeg1, dSeg2));

        // Fine secondary lateral fork on alternate roots
        if (i == 1 || i == 3 || i == 5 || i == 7) {
            vec3 forkTip = mid + normalize(vec3((s1 - 0.5) * 1.1, -0.75, 0.45)) * (len * 0.42);
            d = min(d, sdCapsule(pw, mid, forkTip, r1 * 0.8, 0.0016));
        }
    }

    return d;
}

// -----------------------------------------------------------------------------
// Stepped Cross-Section Cutaway Carve (driven by uOpen)
// -----------------------------------------------------------------------------

float evalCutawayCarve(vec3 p, vec4 h, float openAmt) {
    // Base stepped cutaway on the front-right quadrant; uOpen steps it much deeper
    // Each horizon steps slightly further back as we go upward, creating a
    // geological museum terrace profile that exposes horizontal strata shelves.
    float cutX = mix(0.36, -0.14, openAmt);
    float cutZ = mix(0.24, -0.18, openAmt);

    // Horizon-dependent terrace step offsets
    float stepC = 0.14 + 0.08 * openAmt; // C-horizon bedrock juts furthest forward
    float stepB = 0.06 + 0.04 * openAmt; // B-horizon clay steps back
    float stepE = 0.00;                  // E-horizon silt steps back further
    float stepA = -0.05 - 0.04 * openAmt;// O/A humus steps back deepest

    // Smoothly select step offset by vertical horizon
    float wB = smoothstep(h.x - 0.015, h.x + 0.015, p.y);
    float wE = smoothstep(h.y - 0.015, h.y + 0.015, p.y);
    float wA = smoothstep(h.z - 0.015, h.z + 0.015, p.y);

    float zStep = mix(stepC, stepB, wB);
    zStep = mix(zStep, stepE, wE);
    zStep = mix(zStep, stepA, wA);

    float xStep = zStep * 0.85;

    // Carve volume is the region where x > cutX + xStep AND z > cutZ + zStep
    // Represented as an SDF of the volume to SUBTRACT from the monolith
    vec3 carveMin = vec3(cutX + xStep, -0.5, cutZ + zStep);
    vec3 carveMax = vec3(2.0, 2.5, 2.0);
    vec3 center = 0.5 * (carveMin + carveMax);
    vec3 halfExt = 0.5 * (carveMax - carveMin);

    return sdRoundBox(p - center, halfExt, 0.014);
}

// -----------------------------------------------------------------------------
// Hero Monolith SDF (returns distance only for fast raymarching & normals)
// -----------------------------------------------------------------------------

struct HitDetail {
    float d;
    int matId;     // 0=soil/rock, 1=pebble, 2=rootlet
    float extraId; // pebble hash or crack factor
};

HitDetail mapHeroDetail(vec3 p) {
    HitDetail res;
    res.matId = 0;
    res.extraId = 0.0;

    float openAmt = clamp(uOpen, 0.0, 1.0);
    vec4 h = getHorizonHeights(p.xz);

    // Base monolith block resting squarely on y = 0.0
    vec3 boxHalf = vec3(0.68, 0.84, 0.54);
    vec3 boxCenter = vec3(0.0, 0.84, 0.0);
    float dBox = sdRoundBox(p - boxCenter, boxHalf, 0.018);

    // Quick bounding cull far from monolith
    if (dBox > 0.35) {
        res.d = dBox;
        return res;
    }

    // Organic uneven O-horizon top surface
    float topCrumb = 0.0;
    if (p.y > h.z - 0.08) {
        vec2 vf1 = voronoiFast(p * 11.5);
        vec2 vf2 = voronoiFast(p * 23.0 + vec3(4.1, 1.7, 8.3));
        topCrumb = (0.48 - vf1.x) * 0.034 + (0.45 - vf2.x) * 0.014;
    }
    float dTop = p.y - (h.w + topCrumb);
    float dMono = smax(dBox, dTop, 0.025);

    // Carve stepped cross-section slice driven by uOpen
    float dCarve = evalCutawayCarve(p, h, openAmt);
    dMono = smax(dMono, -dCarve, 0.012);

    // Horizon-specific surface micro-displacement (strictly bounded for Lipschitz safety)
    float wB = smoothstep(h.x - 0.03, h.x + 0.03, p.y);
    float wE = smoothstep(h.y - 0.03, h.y + 0.03, p.y);
    float wA = smoothstep(h.z - 0.03, h.z + 0.03, p.y);

    float disp = 0.0;

    // 1) C-horizon fractured weathered bedrock (y < yC)
    if (wB < 0.99) {
        vec3 vp = p * vec3(5.2, 6.4, 5.2) + vec3(0.0, 0.35 * p.x, 0.0);
        vec3 vor = voronoi3D(vp);
        float fracture = smoothstep(0.09, 0.0, vor.y);
        float blockStep = (vor.z - 0.5) * 0.018;
        float bedding = (fbm3(p * vec3(4.5, 16.0, 4.5)) - 0.5) * 0.012;
        float dBedrock = -fracture * 0.020 + blockStep + bedding;
        disp += (1.0 - wB) * dBedrock;
    }

    // 2) B-horizon clay with prismatic vertical peds (yC < y < yB)
    float bWeight = wB * (1.0 - wE);
    if (bWeight > 0.01) {
        vec3 vorPed = voronoi3D(vec3(p.x * 6.5, p.y * 2.2, p.z * 6.5));
        float fissure = smoothstep(0.065, 0.0, vorPed.y);
        float clayRough = (fbm3(p * 11.0) - 0.5) * 0.010;
        disp += bWeight * (-fissure * 0.011 + clayRough);
    }

    // 3) E-horizon leached platy silt (yB < y < yE)
    float eWeight = wE * (1.0 - wA);
    if (eWeight > 0.01) {
        float platy = (fbm3(p * vec3(8.0, 26.0, 8.0)) - 0.5) * 0.010;
        // Slightly recessed softer silt band
        disp += eWeight * (-0.008 + platy);
    }

    // 4) O/A-horizon crumbly dark humus (y > yE)
    if (wA > 0.01) {
        vec2 c1 = voronoiFast(p * 14.0);
        vec2 c2 = voronoiFast(p * 28.0 + vec3(7.2, 3.1, 5.4));
        float crumbs = (0.45 - c1.x) * 0.020 + (0.45 - c2.x) * 0.009;
        disp += wA * crumbs;
    }

    // Apply bounded displacement while keeping bottom firmly grounded at y = 0.0
    float bottomMask = smoothstep(0.0, 0.035, p.y);
    dMono -= disp * bottomMask;

    // Ground clamp: never protrude below y = 0.0
    dMono = max(dMono, -p.y);

    res.d = dMono;

    // Embedded angular pebbles protruding from B-horizon faces and ledges
    vec2 peb = mapPebbles(p, h);
    // Keep pebbles bound to the monolith volume + slight protrusion (0.022)
    float pebClip = max(peb.x, dMono - 0.024);
    if (pebClip < res.d) {
        res.d = pebClip;
        res.matId = 1;
        res.extraId = peb.y;
    }

    // Protruding pale rootlets emerging from O/A-horizon
    float dRoots = mapRootlets(p, openAmt);
    if (dRoots < res.d) {
        res.d = dRoots;
        res.matId = 2;
        res.extraId = 0.0;
    }

    return res;
}

float mapHero(vec3 p) {
    return mapHeroDetail(p).d;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Normals, Soft Shadow & Ambient Occlusion (Zero-Bug Contract)
// -----------------------------------------------------------------------------

vec3 calcNormalHero(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow: res = min(res, k*h/t), bias p + N*0.014, tMin=0.025, step max(h, 0.015)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        if (t >= tMax) break;
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.045 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.3 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky with Softboxes + Negative-Fill Flags
// -----------------------------------------------------------------------------

vec3 evalStudioEnv(vec3 rd, int lightMode) {
    // Base neutral studio cyclorama gradient
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 baseLow = vec3(0.11, 0.11, 0.115);
    vec3 baseMid = vec3(0.22, 0.225, 0.235);
    vec3 baseTop = vec3(0.30, 0.31, 0.33);

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        baseLow = vec3(0.12);
        baseMid = vec3(0.23);
        baseTop = vec3(0.32);
    } else if (lightMode == 2) {
        // Grazing raking mode: darker ambient to emphasize relief
        baseLow = vec3(0.08, 0.08, 0.085);
        baseMid = vec3(0.15, 0.155, 0.165);
        baseTop = vec3(0.22, 0.225, 0.24);
    } else if (lightMode == 3) {
        // Backlit museum drama
        baseLow = vec3(0.09, 0.095, 0.105);
        baseMid = vec3(0.16, 0.17, 0.19);
        baseTop = vec3(0.24, 0.25, 0.28);
    }

    vec3 col = mix(baseLow, baseMid, smoothstep(0.35, 0.55, up));
    col = mix(col, baseTop, smoothstep(0.55, 0.95, up));

    // Overhead diffused studio softbox
    float overhead = smoothstep(0.62, 0.88, rd.y) * smoothstep(0.68, 0.25, abs(rd.x));
    vec3 ohCol = (lightMode == 1) ? vec3(0.72) : vec3(0.76, 0.75, 0.72);
    col += ohCol * overhead * 0.65;

    // Key softbox (front-left-high)
    vec3 keyBoxDir = normalize(vec3(-0.62, 0.56, 0.54));
    float keyBox = smoothstep(0.76, 0.94, dot(rd, keyBoxDir));
    vec3 keyCol = (lightMode == 1) ? vec3(1.15) : vec3(1.22, 1.15, 1.04);
    if (lightMode == 2) keyBox *= 0.25;
    if (lightMode == 3) keyBox *= 0.30;
    col += keyCol * keyBox;

    // Rim / back softbox
    vec3 rimBoxDir = normalize(vec3(0.42, 0.48, -0.76));
    float rimBox = smoothstep(0.74, 0.93, dot(rd, rimBoxDir));
    vec3 rimCol = (lightMode == 1) ? vec3(0.90) : vec3(0.86, 0.93, 1.06);
    float rimBoost = (lightMode == 3) ? 2.1 : 0.85;
    col += rimCol * rimBox * rimBoost;

    // Grazing side strip softbox for lightMode 2
    if (lightMode == 2) {
        vec3 grazeDir = normalize(vec3(-0.92, 0.20, 0.28));
        float grazeBox = smoothstep(0.80, 0.96, dot(rd, grazeDir));
        col += vec3(1.35, 1.24, 1.08) * grazeBox;
    }

    // Negative-fill studio flags (matte black absorbers on right-front & low-left for sculpting)
    vec3 negFlag1 = normalize(vec3(0.84, 0.14, 0.52));
    float flag1 = smoothstep(0.68, 0.90, dot(rd, negFlag1));
    col *= mix(1.0, 0.34, flag1);

    vec3 negFlag2 = normalize(vec3(-0.78, -0.10, -0.60));
    float flag2 = smoothstep(0.72, 0.92, dot(rd, negFlag2));
    col *= mix(1.0, 0.45, flag2);

    return col;
}

// -----------------------------------------------------------------------------
// Material Evaluation
// -----------------------------------------------------------------------------

struct SurfaceMat {
    vec3 albedo;
    float roughness;
    float f0;
    float sss;
};

SurfaceMat evalHeroMaterial(vec3 p, vec3 n, HitDetail hit) {
    SurfaceMat m;
    m.f0 = 0.035;
    m.sss = 0.0;

    // Rootlets
    if (hit.matId == 2) {
        float fib = fbm3(p * vec3(20.0, 55.0, 20.0));
        m.albedo = mix(vec3(0.46, 0.39, 0.27), vec3(0.66, 0.58, 0.42), fib);
        m.roughness = 0.76;
        m.f0 = 0.03;
        m.sss = 0.35;
        return m;
    }

    // Angular embedded pebbles
    if (hit.matId == 1) {
        float pid = hit.extraId;
        float grain = fbm3(p * 42.0 + vec3(pid * 19.0));
        float speck = hash13(floor(p * 95.0));

        vec3 pebCol;
        if (pid < 0.28) {
            // Milky quartz clast
            pebCol = mix(vec3(0.54, 0.51, 0.46), vec3(0.72, 0.69, 0.63), grain);
            m.roughness = 0.44;
        } else if (pid < 0.56) {
            // Warm speckled granite
            pebCol = mix(vec3(0.36, 0.30, 0.25), vec3(0.54, 0.46, 0.38), grain);
            pebCol = mix(pebCol, vec3(0.16, 0.14, 0.13), smoothstep(0.74, 0.92, speck) * 0.55);
            m.roughness = 0.52;
        } else if (pid < 0.80) {
            // Cool greywacke / basalt
            pebCol = mix(vec3(0.16, 0.17, 0.18), vec3(0.28, 0.29, 0.30), grain);
            m.roughness = 0.48;
        } else {
            // Iron-stained ochre chert
            pebCol = mix(vec3(0.44, 0.27, 0.14), vec3(0.58, 0.39, 0.22), grain);
            m.roughness = 0.38;
        }
        m.albedo = pebCol;
        m.f0 = 0.045;
        return m;
    }

    // Stratified soil & bedrock horizons
    vec4 h = getHorizonHeights(p.xz);

    // Horizon transition weights with organic micro-jitter
    float jit = (fbm3(p * 14.0) - 0.5) * 0.032;
    float py = p.y + jit;

    float wB = smoothstep(h.x - 0.028, h.x + 0.028, py);
    float wE = smoothstep(h.y - 0.024, h.y + 0.024, py);
    float wA = smoothstep(h.z - 0.026, h.z + 0.026, py);

    float micro = fbm3(p * 26.0);
    float fine = fbm3(p * 64.0);

    // --- 1. C-horizon: fractured weathered bedrock ---
    vec3 vorC = voronoi3D(p * vec3(5.2, 6.4, 5.2) + vec3(0.0, 0.35 * p.x, 0.0));
    float crackC = smoothstep(0.10, 0.0, vorC.y);
    float beddingC = sin(p.y * 46.0 + p.x * 8.0 + micro * 5.0) * 0.5 + 0.5;
    vec3 cCol = mix(vec3(0.20, 0.195, 0.185), vec3(0.34, 0.315, 0.28), 0.55 * beddingC + 0.45 * micro);
    cCol *= 0.88 + 0.24 * vorC.z;
    // Iron-oxide weathering stains along bedrock fractures
    vec3 rustStain = vec3(0.36, 0.20, 0.10);
    cCol = mix(cCol, rustStain, smoothstep(0.20, 0.04, vorC.y) * 0.45);
    cCol = mix(cCol, vec3(0.065, 0.055, 0.048), crackC * 0.72);
    float cRough = mix(0.62, 0.86, crackC);

    // --- 2. B-horizon: warm ochre-terracotta iron-rich clay ---
    vec3 vorB = voronoi3D(vec3(p.x * 6.5, p.y * 2.2, p.z * 6.5));
    float fissureB = smoothstep(0.08, 0.0, vorB.y);
    float mottle = fbm3(p * 8.5 + vec3(3.2, 1.1, 7.4));
    vec3 bCol = mix(vec3(0.35, 0.155, 0.078), vec3(0.50, 0.245, 0.115), micro);
    // Ochre-limonite illuvial mottles
    bCol = mix(bCol, vec3(0.54, 0.32, 0.12), smoothstep(0.54, 0.78, mottle) * 0.55);
    // Darker clay-skin linings in vertical prismatic fissures
    bCol = mix(bCol, vec3(0.16, 0.075, 0.042), fissureB * 0.62);
    // Subtle leached silt tongues bleeding down from E-horizon
    float tongue = smoothstep(h.y - 0.14, h.y, py) * smoothstep(0.45, 0.72, fbm3(p * vec3(12.0, 4.0, 12.0)));
    bCol = mix(bCol, vec3(0.48, 0.42, 0.34), tongue * 0.38);
    float bRough = mix(0.70, 0.88, fissureB);

    // --- 3. E-horizon: pale mineral-leached silt ---
    float platyE = fbm3(p * vec3(10.0, 34.0, 10.0));
    vec3 eCol = mix(vec3(0.45, 0.41, 0.34), vec3(0.61, 0.57, 0.49), 0.6 * platyE + 0.4 * fine);
    // Subtle ash-grey leached bands
    eCol = mix(eCol, vec3(0.52, 0.50, 0.46), smoothstep(0.55, 0.85, micro) * 0.35);
    float eRough = 0.86;

    // --- 4. O/A-horizon: crumbly dark organic humus ---
    vec2 crumbA = voronoiFast(p * 16.0);
    // Kept well above pure black in linear space so ACES never crushes below lum 15
    vec3 aCol = mix(vec3(0.058, 0.040, 0.029), vec3(0.125, 0.088, 0.060), 0.55 * micro + 0.45 * crumbA.y);
    // Fine pale quartz sand & organic litter flecks in topsoil
    float fleck = smoothstep(0.84, 0.96, hash13(floor(p * 110.0)));
    aCol = mix(aCol, vec3(0.32, 0.27, 0.20), fleck * 0.35);
    // Thin embedded pale root hair veins along the A-horizon cut face
    float rootVein = smoothstep(0.045, 0.012, abs(fbm3(p * vec3(14.0, 9.0, 14.0)) - 0.52)) *
                     smoothstep(0.45, 0.75, fbm3(p * 6.0 + vec3(2.0)));
    aCol = mix(aCol, vec3(0.44, 0.37, 0.25), rootVein * 0.42);
    // Darken deeper crumb crevices gently
    aCol *= mix(0.78, 1.08, smoothstep(0.15, 0.65, crumbA.x));
    float aRough = 0.90;

    // Blend horizons smoothly
    vec3 col = mix(cCol, bCol, wB);
    col = mix(col, eCol, wE);
    col = mix(col, aCol, wA);

    float rough = mix(cRough, bRough, wB);
    rough = mix(rough, eRough, wE);
    rough = mix(rough, aRough, wA);

    // Subtle upward-facing dust/silt settle on stepped horizontal terraces
    float terraceDust = smoothstep(0.65, 0.95, n.y) * (1.0 - wA) * 0.22;
    col = mix(col, vec3(0.42, 0.37, 0.30), terraceDust);

    m.albedo = col;
    m.roughness = rough;
    return m;
}

// -----------------------------------------------------------------------------
// PBR Lighting & ACES Tone Mapping
// -----------------------------------------------------------------------------

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (3.14159265 * d * d + 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxv = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxl = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(ggxv + ggxl, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 f0) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 radiance, SurfaceMat mat) {
    float NoL = max(dot(N, L), 0.0);
    vec3 diffuse = vec3(0.0);
    if (NoL > 0.0) {
        vec3 H = normalize(V + L);
        float NoV = max(dot(N, V), 0.001);
        float NoH = max(dot(N, H), 0.0);
        float VoH = max(dot(V, H), 0.0);

        float a = mat.roughness * mat.roughness;
        float D = D_GGX(NoH, a);
        float Vis = V_SmithGGX(NoV, NoL, a);
        vec3 F = F_Schlick(VoH, vec3(mat.f0));

        vec3 spec = D * Vis * F;
        vec3 kD = (1.0 - F);
        diffuse = (kD * mat.albedo / 3.14159265 + spec) * radiance * NoL;
    }

    // Soft wrap / subsurface scatter for fibrous rootlets
    if (mat.sss > 0.0) {
        float wrap = clamp((dot(N, L) + 0.45) / 1.45, 0.0, 1.0);
        float back = pow(clamp(dot(V, -L), 0.0, 1.0), 3.0) * 0.35;
        diffuse += mat.albedo * radiance * mat.sss * (wrap * 0.28 + back);
    }
    return diffuse;
}

vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Raymarching & Shading
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    // Camera configuration: uCamMode 0 = museum hero, 1 = ~2.5x macro
    vec3 ro, ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x Macro focused on the A/E/B stratigraphic transition, pebbles & rootlets
        float yaw = 0.30 + 0.04 * sin(uTime * 0.22);
        float pitch = 0.16;
        float dist = 1.44;
        ta = vec3(0.06, 0.98, 0.24);
        ro = ta + dist * vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch));
        focal = 2.45;
    } else {
        // Hero 3/4 museum specimen view
        float yaw = 0.42 + 0.05 * sin(uTime * 0.18);
        float pitch = 0.26;
        float dist = 4.65;
        ta = vec3(0.02, 0.72, 0.0);
        ro = ta + dist * vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch));
        focal = 2.10;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0006 * max(1.0, t)) {
            hit = true;
            break;
        }
        t += d * 0.72;
        if (t > tMax) break;
    }

    // Studio light rig per uLightMode (0=hero, 1=neutral grayscale, 2=grazing, 3=backlit)
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;

    if (uLightMode == 1) {
        // Pure neutral grayscale studio illumination
        keyDir = normalize(vec3(-0.62, 0.68, 0.56));
        fillDir = normalize(vec3(0.70, 0.44, 0.52));
        rimDir = normalize(vec3(0.32, 0.58, -0.78));
        keyCol = vec3(2.35);
        fillCol = vec3(0.78);
        rimCol = vec3(1.15);
    } else if (uLightMode == 2) {
        // Grazing raking side light to reveal soil crumbs, fissures & clast relief
        keyDir = normalize(vec3(-0.92, 0.24, 0.28));
        fillDir = normalize(vec3(0.65, 0.50, 0.58));
        rimDir = normalize(vec3(0.45, 0.45, -0.75));
        keyCol = vec3(2.95, 2.70, 2.38);
        fillCol = vec3(0.55, 0.60, 0.68);
        rimCol = vec3(0.95, 1.00, 1.08);
    } else if (uLightMode == 3) {
        // Backlit museum rim lighting highlighting protruding rootlets & silhouette
        keyDir = normalize(vec3(0.28, 0.54, -0.80));
        fillDir = normalize(vec3(-0.55, 0.48, 0.68));
        rimDir = normalize(vec3(-0.68, 0.60, -0.42));
        keyCol = vec3(3.15, 3.05, 2.95);
        fillCol = vec3(0.92, 0.94, 0.98);
        rimCol = vec3(1.55, 1.48, 1.38);
    } else {
        // Hero museum gallery lighting (warm key, cool sky fill, crisp rim)
        keyDir = normalize(vec3(-0.60, 0.70, 0.56));
        fillDir = normalize(vec3(0.72, 0.42, 0.52));
        rimDir = normalize(vec3(0.35, 0.56, -0.76));
        keyCol = vec3(2.45, 2.32, 2.12);
        fillCol = vec3(0.72, 0.79, 0.88);
        rimCol = vec3(1.12, 1.18, 1.28);
    }

    vec3 col = evalStudioEnv(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N;
        SurfaceMat mat;

        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
            float grain = fbm2(p.xz * 7.5);
            float fineG = fbm2(p.xz * 32.0);
            vec3 benchCol = mix(vec3(0.30, 0.295, 0.285), vec3(0.36, 0.355, 0.34), 0.6 * grain + 0.4 * fineG);
            if (uLightMode == 1) {
                benchCol = vec3(dot(benchCol, vec3(0.299, 0.587, 0.114)));
            }

            // Subtle fallen silt & humus crumbs resting on the bench near the monolith base
            float baseDist = max(abs(p.x) - 0.69, abs(p.z) - 0.55);
            float dustMask = smoothstep(0.28, 0.0, baseDist) * smoothstep(0.40, 0.78, fbm2(p.xz * 18.0));
            vec3 dustCol = (uLightMode == 1) ? vec3(0.18) : vec3(0.22, 0.17, 0.13);
            benchCol = mix(benchCol, dustCol, dustMask * 0.45);

            mat.albedo = benchCol;
            mat.roughness = mix(0.56, 0.86, dustMask);
            mat.f0 = 0.035;
            mat.sss = 0.0;
        } else {
            N = calcNormalHero(p);
            HitDetail hd = mapHeroDetail(p);
            mat = evalHeroMaterial(p, N, hd);
            if (uLightMode == 1) {
                float g = dot(mat.albedo, vec3(0.299, 0.587, 0.114));
                mat.albedo = vec3(g);
            }
        }

        vec3 V = -rd;
        float ao = calcAO(p, N);

        // Hero-only soft shadows with exact contract bias p + N * 0.014
        vec3 shOrig = p + N * 0.014;
        float shKey = calcSoftShadow(shOrig, keyDir, 5.5, 10.0);
        float shRim = calcSoftShadow(shOrig, rimDir, 5.5, 8.0);

        // Direct lighting
        vec3 lo = vec3(0.0);
        lo += evalDirectLight(N, V, keyDir, keyCol * shKey, mat);
        lo += evalDirectLight(N, V, fillDir, fillCol * (0.45 + 0.55 * ao), mat);
        lo += evalDirectLight(N, V, rimDir, rimCol * shRim, mat);

        // Studio IBL diffuse + specular reflection from softboxes & negative-fill flags
        vec3 envDiff = evalStudioEnv(N, uLightMode);
        vec3 R = reflect(-V, N);
        vec3 envSpec = evalStudioEnv(R, uLightMode);

        float NoV = max(dot(N, V), 0.001);
        vec3 F = F_Schlick(NoV, vec3(mat.f0));
        vec3 kD = (1.0 - F);

        // Roughness-attenuated environment specular
        float specScale = mix(0.55, 0.08, mat.roughness);
        vec3 ambient = (kD * mat.albedo * envDiff * 0.78 + F * envSpec * specScale) * ao;

        // Subtle upward bounce from the studio bench onto the lower monolith
        if (!isBench) {
            float benchBounce = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * exp(-p.y * 1.4);
            vec3 bounceCol = (uLightMode == 1) ? vec3(0.22) : vec3(0.24, 0.23, 0.21);
            ambient += mat.albedo * bounceCol * benchBounce * 0.42 * ao;
        }

        col = lo + ambient;

        // Smooth museum cyclorama horizon fade on the distant bench
        if (isBench) {
            float distFade = smoothstep(3.2, 11.5, length(p.xz));
            col = mix(col, evalStudioEnv(rd, uLightMode), distFade);
        }
    }

    // Calibrated museum exposure + ACES filmic tone mapping (hero lum 15-235, 0% black/clipped)
    col *= 1.05;
    col = acesFilm(col);

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
