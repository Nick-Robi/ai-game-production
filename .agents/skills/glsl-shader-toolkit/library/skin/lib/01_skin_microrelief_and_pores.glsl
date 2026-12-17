#version 300 es
// Study 01: Skin Microrelief, Langer-Line Furrows, Sunken Follicle Pores & Vellus Hairs
// Curved anatomical skin swatch on a studio bench with triangulated Langer-line furrow
// network, sunken hair-follicle pores with 3D vellus hairs, dual-lobe sebum specular sheen,
// and two-layer hemoglobin/melanin subsurface scattering.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265;
const float FAR = 18.0;

float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
vec3 sat(vec3 x) { return clamp(x, 0.0, 1.0); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

// Hash without sine (safe, fast, register-only)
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

float hash13(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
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
        s += a * vnoise(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return s;
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

// Smooth capsule distance for 3D vellus hair shafts
float sdTaperedCapsule(vec3 p, vec3 a, vec3 b, float ra, float rb) {
    vec3 pa = p - a;
    vec3 ba = b - a;
    float baba = max(dot(ba, ba), 1e-8);
    float h = clamp(dot(pa, ba) / baba, 0.0, 1.0);
    float r = mix(ra, rb, h);
    return length(pa - ba * h) - r;
}

// Anatomical dome height of the curved skin swatch over the studio bench
float swatchDome(vec2 xz) {
    // Gentle forearm-like curvature: broader in X, tighter transverse arch in Z
    float arch = 0.44 * exp(-0.24 * xz.x * xz.x - 0.52 * xz.y * xz.y);
    // Subtle anatomical undulation (underlying fascia/muscle contour)
    float undul = 0.018 * sin(xz.x * 1.9 + 0.4) * cos(xz.y * 2.3 - 0.3);
    return 0.10 + arch + undul;
}

// Exact analytical gradient of swatchDome for surface normal / tangent frame
vec2 swatchDomeGrad(vec2 xz) {
    float e = exp(-0.24 * xz.x * xz.x - 0.52 * xz.y * xz.y);
    float gx = 0.44 * e * (-0.48 * xz.x) + 0.018 * 1.9 * cos(xz.x * 1.9 + 0.4) * cos(xz.y * 2.3 - 0.3);
    float gz = 0.44 * e * (-1.04 * xz.y) - 0.018 * 2.3 * sin(xz.x * 1.9 + 0.4) * sin(xz.y * 2.3 - 0.3);
    return vec2(gx, gz);
}

// Parametric state: uOpen (0..1) increases pore dilation, subtle pilomotor mounding & sebum
float stateOpen() {
    float breath = (uTime != 0.0) ? 0.025 * sin(uTime * 1.1) : 0.0;
    return sat(uOpen + breath);
}

// Triangulated Langer-line furrow network + sunken follicle pores in surface UV (u, v)
// Returns:
//   x = net SDF surface displacement (positive = raised cristae/rim, negative = furrow/pore)
//   y = furrow depth mask (0 = plateau, 1 = deep primary furrow)
//   z = pore cavity mask (0 = outside, 1 = inside sunken follicle)
//   w = micro-island cell id hash (0..1)
vec4 skinRelief(vec2 uv) {
    float open = stateOpen();

    // Gentle organic flow warp along Langer cleavage orientation (~18 deg)
    vec2 wUV = rot2(0.31) * uv;
    vec2 warp = vec2(
        vnoise(wUV * 2.2 + vec2(3.1, 7.4)) - 0.5,
        vnoise(wUV * 2.2 + vec2(11.7, 2.9)) - 0.5
    ) * 0.14;
    vec2 p = wUV + warp;

    // 1. Primary & secondary intersecting Langer cleavage lines (anisotropic ~60 deg rhomboids)
    // Scale chosen so polygons are anatomically ~0.6-1.1 mm on a ~3.5 cm swatch
    vec2 p1 = rot2(0.06) * p * vec2(5.4, 7.6);
    vec2 p2 = rot2(-1.04) * p * vec2(5.2, 7.2);
    vec2 p3 = rot2(1.06) * p * vec2(4.6, 6.4);

    // Subtle per-line jitter so furrows feel biological, never machine-ruled
    float j1 = 0.24 * (vnoise(p1 * 0.45 + 1.3) - 0.5);
    float j2 = 0.24 * (vnoise(p2 * 0.45 + 5.7) - 0.5);
    float j3 = 0.28 * (vnoise(p3 * 0.42 + 9.2) - 0.5);

    // Sharp-bottomed V-furrow profiles: 0 at furrow bottom, 1 on plateau
    float f1 = abs(fract(p1.y + j1) - 0.5) * 2.0;
    float f2 = abs(fract(p2.y + j2) - 0.5) * 2.0;
    float f3 = abs(fract(p3.y + j3) - 0.5) * 2.0;

    float g1 = smoothstep(0.0, 0.26, f1);
    float g2 = smoothstep(0.0, 0.28, f2);
    float g3 = smoothstep(0.0, 0.32, f3);

    // Combine into triangulated Langer furrow network
    float primaryFurrow = 1.0 - min(g1, g2);
    float secondaryFurrow = (1.0 - g3) * 0.62;
    float furrowLine = max(primaryFurrow, secondaryFurrow);

    // 2. Voronoi polygonal skin islands (cristae cutis) + follicle pores at junctions
    vec2 vp = p * 5.8;
    vec2 nCell = floor(vp);
    vec2 fCell = vp - nCell;

    float md1 = 8.0;
    float md2 = 8.0;
    vec2 mr1 = vec2(0.0);
    vec2 bestCell = vec2(0.0);

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(nCell + g);
            // Keep cells well-spaced to form natural polygonal skin islands
            vec2 r = g + 0.18 + 0.64 * o - fCell;
            float d2 = dot(r, r);
            if (d2 < md1) {
                md2 = md1;
                md1 = d2;
                mr1 = r;
                bestCell = nCell + g;
            } else if (d2 < md2) {
                md2 = d2;
            }
        }
    }

    // Exact Voronoi border distance (secondary polygonal triangulation)
    float edgeDist = sqrt(max(md2, 0.0)) - sqrt(max(md1, 0.0));
    float vorFurrow = 1.0 - smoothstep(0.0, 0.16, edgeDist);
    float totalFurrow = sat(max(furrowLine, vorFurrow * 0.88));

    // Pillowed convex skin micro-islands (cristae cutis) between furrows
    float islandPillow = smoothstep(0.0, 0.42, edgeDist) * (1.0 - 0.35 * totalFurrow);
    float cellHash = hash12(bestCell);

    // 3. Sunken Hair-Follicle Pores (placed on a coarser organic lattice)
    vec2 pp = p * 3.1;
    vec2 pn = floor(pp);
    vec2 pf = pp - pn;
    float poreD = 8.0;
    float poreRnd = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(pn + g + vec2(41.2, 19.7));
            vec2 r = g + 0.16 + 0.68 * o - pf;
            float d = length(r);
            if (d < poreD) {
                poreD = d;
                poreRnd = hash12(pn + g + vec2(7.3, 13.1));
            }
        }
    }

    // ~65% of follicle sites host an active open pore; uOpen dilates pores + raises pilomotor rim
    float hasPore = smoothstep(0.28, 0.38, poreRnd);
    float poreRad = mix(0.095, 0.145, open) * (0.78 + 0.44 * fract(poreRnd * 7.13));
    float poreNorm = poreD / max(poreRad, 1e-4);

    // Funnel-shaped sunken infundibulum
    float poreCup = hasPore * exp(-1.85 * poreNorm * poreNorm);
    // Subtle raised perifollicular rim (enhanced when uOpen > 0 for pilomotor goosebump)
    float rimRing = hasPore * exp(-3.4 * sq(poreNorm - 1.38)) * mix(0.32, 0.95, open);
    // Broad subtle pilomotor mound around each follicle when uOpen > 0
    float gooseMound = hasPore * exp(-1.15 * poreD * poreD) * open * 0.0085;

    // Net 3D SDF height displacement (in world units; swatch width is ~2.1)
    float disp = 0.0;
    disp += 0.0068 * islandPillow * (0.82 + 0.36 * cellHash); // domed cristae plateaus
    disp -= 0.0155 * totalFurrow;                              // deep Langer-line furrows
    disp -= 0.0320 * poreCup * (1.0 + 0.25 * open);            // sunken follicle ostia
    disp += 0.0048 * rimRing + gooseMound;                     // perifollicular collar

    return vec4(disp, totalFurrow, poreCup, cellHash);
}

// 3D Vellus Hair SDF emerging obliquely from sunken follicle pores
// Only evaluated when close to the top skin surface (exact slab bound)
float vellusHairsSDF(vec3 p, float domeY, float open) {
    // Same pore lattice as skinRelief
    vec2 wUV = rot2(0.31) * p.xz;
    vec2 warp = vec2(
        vnoise(wUV * 2.2 + vec2(3.1, 7.4)) - 0.5,
        vnoise(wUV * 2.2 + vec2(11.7, 2.9)) - 0.5
    ) * 0.14;
    vec2 q = (wUV + warp) * 3.1;
    vec2 pn = floor(q);

    // Inverse rotation to map cell pore back into world XZ
    mat2 invRot = rot2(-0.31);
    float dMin = 1e4;

    // 3x3 neighbor scan in follicle lattice (no arrays, pure registers)
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 cell = pn + vec2(float(i), float(j));
            float poreRnd = hash12(cell + vec2(7.3, 13.1));
            if (poreRnd < 0.34) continue; // Only pores with visible vellus hairs

            vec2 o = hash22(cell + vec2(41.2, 19.7));
            vec2 poreQ = (cell + 0.16 + 0.68 * o) / 3.1;
            // Approximate world XZ of this pore
            vec2 poreXZ = invRot * (poreQ - warp);

            // Stay safely inside the beveled swatch top
            if (abs(poreXZ.x) > 0.90 || abs(poreXZ.y) > 0.63) continue;

            // Quick horizontal bounding-sphere prune before computing dome/capsule
            vec2 dXZ = p.xz - poreXZ;
            if (dot(dXZ, dXZ) > 0.065) continue;

            float baseY = swatchDome(poreXZ) - 0.024;
            vec2 g = swatchDomeGrad(poreXZ);
            vec3 nSurf = normalize(vec3(-g.x, 1.0, -g.y));

            // Hair emerges obliquely along Langer flow direction with subtle organic curl
            float ang = -0.31 + 0.45 * (fract(poreRnd * 13.7) - 0.5);
            vec3 flowDir = normalize(vec3(cos(ang), 0.0, sin(ang)));
            // Project flowDir onto local tangent plane
            flowDir = normalize(flowDir - nSurf * dot(flowDir, nSurf));

            float hLen = (0.095 + 0.065 * fract(poreRnd * 29.3)) * (1.0 + 0.12 * open);
            // Pilomotor erection: uOpen raises the hair emergence angle slightly!
            float lift = mix(0.46, 0.72, open) + 0.14 * (fract(poreRnd * 5.9) - 0.5);

            vec3 p0 = vec3(poreXZ.x, baseY, poreXZ.y);
            vec3 pMid = p0 + hLen * 0.52 * normalize(flowDir + nSurf * (lift + 0.18));
            vec3 pTip = p0 + hLen * normalize(flowDir + nSurf * lift);

            // Two-segment curved tapered shaft for organic arch
            float rBase = 0.0044;
            float rMid  = 0.0030;
            float rTip  = 0.0014;
            float dSeg1 = sdTaperedCapsule(p, p0, pMid, rBase, rMid);
            float dSeg2 = sdTaperedCapsule(p, pMid, pTip, rMid, rTip);
            dMin = min(dMin, min(dSeg1, dSeg2));
        }
    }
    return dMin;
}

// Rounded rectangle 2D SDF for the anatomical skin swatch footprint
float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Distance-only scene query: returns vec2(distance, materialID)
// materialID: 1.0 = epidermis top surface, 2.0 = beveled cutaway wall, 3.0 = vellus hair
vec2 mapScene(vec3 p) {
    float domeY = swatchDome(p.xz);
    float dPlan = sdRoundBox2(p.xz, vec2(1.02, 0.74), 0.14);

    // Top surface of the swatch (curved dome) and flat bottom resting on bench (y = 0)
    float dTop = p.y - domeY;
    float dBot = -p.y + 0.004;

    // Beveled edge profile: smooth anatomical bevel between top dome and cutaway side walls
    float bevelR = 0.048;
    float dWalls = dPlan;
    // Slight inward taper toward top for realistic elastic skin retraction
    dWalls += 0.08 * sat(p.y / max(domeY, 0.1));

    // Smooth intersection of top dome, bottom, and side walls
    vec2 wTopWall = max(vec2(dTop + bevelR, dWalls + bevelR), 0.0);
    float dSwatchBase = length(wTopWall) + min(max(dTop + bevelR, dWalls + bevelR), 0.0) - bevelR;
    dSwatchBase = max(dSwatchBase, dBot);

    // Smoothly faded 3D meso-relief (strictly continuous, zero SDF jump for softShadow)
    float topMask = smoothstep(-0.08, -0.005, -dWalls) * smoothstep(0.16, 0.03, abs(dTop));
    float dSwatch = dSwatchBase;
    if (topMask > 0.001) {
        vec4 rel = skinRelief(p.xz);
        dSwatch = dSwatchBase - rel.x * topMask;
    }

    // Material ID: distinguish epidermis top from beveled cutaway side wall
    float matId = (dWalls > dTop + 0.006 && p.y < domeY - 0.032) ? 2.0 : 1.0;
    vec2 res = vec2(dSwatch * 0.68, matId);

    // 3D Vellus Hairs with exact conservative lower-bound pruning (zero shadow discontinuity)
    float hairLB = max(dWalls + 0.04, max(domeY - 0.05 - p.y, p.y - (domeY + 0.17)));
    if (hairLB < res.x) {
        float dHair = vellusHairsSDF(p, domeY, stateOpen()) * 0.85;
        if (dHair < res.x) {
            res = vec2(dHair, 3.0);
        }
    }

    return res;
}

// Fast distance-only wrapper for normals, shadows, AO
float mapDist(vec3 p) {
    return mapScene(p).x;
}

vec3 calcNormal(vec3 p, float t) {
    float eps = max(0.00055, 0.00028 * t);
    vec2 e = vec2(1.0, -1.0) * 0.57735027 * eps;
    return normalize(
        e.xyy * mapDist(p + e.xyy) +
        e.yyx * mapDist(p + e.yyx) +
        e.yxy * mapDist(p + e.yxy) +
        e.xxx * mapDist(p + e.xxx)
    );
}

vec2 trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.01;
    for (int i = 0; i < 160; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapScene(p);
        float hitEps = max(0.00035, 0.00022 * t);
        if (h.x < hitEps) {
            return vec2(t, h.y);
        }
        t += max(0.00035, h.x);
        if (t > maxT) break;
    }
    return vec2(maxT, -1.0);
}

float softShadow(vec3 p, vec3 l, float maxT) {
    float t = 0.012;
    float res = 1.0;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(p + l * t);
        res = min(res, clamp(6.5 * h / max(t, 1e-4), 0.04, 1.0));
        if (res < 0.045) break;
        t += clamp(h * 0.85, 0.008, 0.16);
        if (t > maxT) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.014 * float(i * i);
        float d = mapDist(p + n * h);
        ao -= max(0.0, h - d) / max(h, 1e-4) * (0.24 / float(i));
    }
    return clamp(ao, 0.15, 1.0);
}

// Soft analytical contact shadow on the studio bench (y = 0)
float groundContactShadow(vec3 p, vec3 keyDir) {
    // Shift footprint opposite key light slightly for directional studio grounding
    vec2 shift = -keyDir.xz * 0.11;
    float d0 = sdRoundBox2(p.xz, vec2(1.01, 0.73), 0.14);
    float d1 = sdRoundBox2(p.xz - shift, vec2(1.03, 0.75), 0.15);
    float contact = smoothstep(-0.04, 0.09, d0);
    float castSoft = smoothstep(-0.08, 0.42, d1);
    return (0.22 + 0.78 * contact) * (0.58 + 0.42 * castSoft);
}

// Procedural studio environment with warm key softbox, cool side fill strip & negative-fill flags
vec3 studioSky(vec3 d, vec3 p, float rough) {
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;

    vec3 baseLow = mix(vec3(0.032, 0.036, 0.044), vec3(0.040), neutral);
    vec3 baseHigh = mix(vec3(0.22, 0.25, 0.29), vec3(0.26), neutral);
    vec3 c = mix(baseLow, baseHigh, smoothstep(-0.20, 0.85, d.y));

    vec3 a = normalize(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.16, a.y);
    float blur = 0.08 + rough * 0.85;
    float above = smoothstep(0.04, 0.24, a.y);

    // Overhead key softbox + cool side strip + dark negative-fill flag
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.52) - 0.62, abs(uv.y + 0.28) - 0.78));
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.35) - 0.19, abs(uv.y - 0.25) - 1.45));
    float negFlag  = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.55) - 0.26, abs(uv.x) - 1.65));

    float az = atan(a.z, a.x + 1e-7);
    float sideWindow = exp(-sq((az + 0.92) / (0.11 + rough * 0.52))) *
                       smoothstep(-0.55, -0.10, a.y) * (1.0 - smoothstep(0.42, 0.78, a.y));

    vec3 keyCol = mix(vec3(1.85, 1.74, 1.60), vec3(1.75), neutral);
    vec3 rimCol = mix(vec3(1.25, 1.48, 1.80), vec3(1.45), neutral);
    vec3 winCol = mix(vec3(1.15, 1.24, 1.35), vec3(1.20), neutral);

    if (uLightMode == 2) {
        // Grazing raking light: dim overhead softbox, boost low-elevation side window
        keyPanel *= 0.22;
        sideWindow *= 2.4;
    } else if (uLightMode == 3) {
        // Backlit / rim: strong rear strip, darkened front hemisphere
        keyPanel *= 0.18;
        rimStrip *= 2.1;
        c *= 0.45;
    }

    c += winCol * sideWindow * 0.65;
    return c * (1.0 - 0.78 * negFlag * above) + above * (keyCol * keyPanel + rimCol * rimStrip);
}

// GGX microfacet specular
float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = normalize(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.008, pow(max(rough, 0.05), 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.0, (a2 / max(denom, 1e-5)) * ndl / max(4.0 * (ndl + 0.14) * (ndv + 0.14), 1e-4));
}

// Light rig selector for uLightMode (0=hero, 1=neutral grayscale, 2=grazing, 3=backlit)
void getLightRig(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = normalize(vec3(-2.3, 3.6, 2.0) - p * 0.2);
        keyCol  = vec3(1.25);
        fillDir = normalize(vec3(2.8, 1.8, 0.8));
        fillCol = vec3(0.32);
        rimDir  = normalize(vec3(0.6, 1.9, -2.9));
        rimCol  = vec3(0.45);
    } else if (uLightMode == 2) {
        // Grazing raking light skimming across the microrelief
        keyDir  = normalize(vec3(-3.8, 0.82, 0.55));
        keyCol  = vec3(1.65, 1.50, 1.32);
        fillDir = normalize(vec3(2.4, 1.1, 1.4));
        fillCol = vec3(0.14, 0.17, 0.22);
        rimDir  = normalize(vec3(1.2, 0.9, -2.8));
        rimCol  = vec3(0.30, 0.36, 0.44);
    } else if (uLightMode == 3) {
        // Backlit / rim light emphasizing SSS and vellus hair halo
        keyDir  = normalize(vec3(-1.1, 1.35, -3.4));
        keyCol  = vec3(1.95, 1.62, 1.35);
        fillDir = normalize(vec3(-1.8, 2.2, 2.4));
        fillCol = vec3(0.16, 0.19, 0.24);
        rimDir  = normalize(vec3(2.4, 1.1, -2.5));
        rimCol  = vec3(1.10, 1.25, 1.45);
    } else {
        // 0: Studio hero lighting
        keyDir  = normalize(vec3(-2.3, 3.4, 2.1) - p * 0.2);
        keyCol  = vec3(1.32, 1.22, 1.10);
        fillDir = normalize(vec3(2.8, 1.7, 0.7));
        fillCol = vec3(0.28, 0.35, 0.44);
        rimDir  = normalize(vec3(0.7, 1.8, -3.0));
        rimCol  = vec3(0.55, 0.62, 0.72);
    }
}

vec3 shadeSkin(vec3 p, vec3 n, vec3 rd, float t, float matId) {
    vec3 v = -rd;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + n * 0.0028, keyDir, 2.6);
    float ao = calcAO(p, n);

    // Evaluate surface relief attributes once at the hit point
    vec4 rel = skinRelief(p.xz);
    float furrow = rel.y;
    float pore = rel.z;
    float cellHash = rel.w;
    float open = stateOpen();

    // Tier 3: fwidth-filtered tertiary micro-detail (epidermal micro-striations & corneocyte grain)
    vec2 mUV = rot2(0.31) * p.xz;
    float microPhase1 = mUV.x * 58.0 + 1.8 * vnoise(mUV * 12.0);
    float microPhase2 = (mUV.x * 0.6 + mUV.y * 0.8) * 74.0 + 1.5 * vnoise(mUV * 15.0 + 4.1);
    float fw1 = min(fwidth(microPhase1), 8.0);
    float fw2 = min(fwidth(microPhase2), 8.0);
    float res1 = 1.0 - smoothstep(0.65, 2.4, fw1);
    float res2 = 1.0 - smoothstep(0.65, 2.4, fw2);
    float microStriation = 0.55 * res1 * sin(microPhase1) + 0.45 * res2 * sin(microPhase2);

    // Perturb shading normal with fwidth-filtered micro-detail on epidermis
    if (matId < 1.5) {
        vec3 t1 = normalize(cross(n, vec3(0.0, 0.0, 1.0) + vec3(0.01, 0.0, 0.0)));
        vec3 t2 = cross(n, t1);
        float microAmp = 0.055 * (1.0 - 0.6 * furrow) * (1.0 - 0.7 * pore);
        float dMicroU = res1 * cos(microPhase1);
        float dMicroV = res2 * cos(microPhase2);
        n = normalize(n + microAmp * (dMicroU * t1 + dMicroV * t2));
    }

    // Material albedo, roughness, and SSS profile by anatomical layer
    vec3 albedo;
    float roughSebum;
    float roughBroad;
    float sebumWeight;
    vec3 sssTint;

    if (matId > 2.5) {
        // 3.0: Fine translucent keratin vellus hair
        albedo = vec3(0.32, 0.25, 0.19);
        roughSebum = 0.28;
        roughBroad = 0.55;
        sebumWeight = 0.55;
        sssTint = vec3(0.75, 0.58, 0.42);
    } else if (matId > 1.5) {
        // 2.0: Beveled anatomical cutaway wall (epidermis -> vascular dermis -> lobulated hypodermis)
        float domeY = swatchDome(p.xz);
        float depthBelow = sat((domeY - p.y) / max(domeY, 0.1));
        float lobule = fbm2(p.xz * 14.0 + p.y * 18.0);

        vec3 epiCol  = vec3(0.62, 0.42, 0.32);
        vec3 dermCol = vec3(0.58, 0.28, 0.24) * (0.90 + 0.20 * lobule);
        vec3 fatCol  = vec3(0.72, 0.58, 0.34) * (0.86 + 0.28 * smoothstep(0.3, 0.75, lobule));

        albedo = mix(epiCol, dermCol, smoothstep(0.06, 0.18, depthBelow));
        albedo = mix(albedo, fatCol, smoothstep(0.42, 0.62, depthBelow));
        roughSebum = 0.32;
        roughBroad = 0.62;
        sebumWeight = 0.35;
        sssTint = vec3(0.95, 0.34, 0.20);
    } else {
        // 1.0: Epidermis surface with melanin + hemoglobin vascular mottling
        float mottleMel = fbm2(p.xz * 2.8 + vec2(1.4, 5.2));
        float mottleHem = fbm2(p.xz * 4.5 + vec2(9.1, 2.3));

        // Base natural skin tone (melanin-warm with rosy dermal undertone)
        vec3 skinBase = vec3(0.69, 0.47, 0.36);
        // Melanin freckle / pigment modulation
        skinBase *= mix(vec3(0.92, 0.87, 0.83), vec3(1.06, 1.03, 0.99), mottleMel);
        // Subtle dermal capillary hemoglobin flush
        skinBase = mix(skinBase, vec3(0.72, 0.39, 0.31), 0.18 * smoothstep(0.35, 0.75, mottleHem));
        // Slight micro-island tonal variation & dry corneocyte highlight
        skinBase *= (0.95 + 0.08 * cellHash + 0.025 * microStriation);

        // Deep Langer furrows & sunken pores are slightly darker/warmer (concentrated keratin + cavity)
        albedo = mix(skinBase, skinBase * vec3(0.72, 0.62, 0.56), 0.52 * furrow);
        albedo = mix(albedo, vec3(0.24, 0.14, 0.11), 0.72 * pore);

        // Dual-lobe roughness: subtle sebum sheen on raised cristae, matte inside furrows/pores
        roughSebum = mix(0.20, 0.15, open) + 0.12 * furrow + 0.18 * pore;
        roughBroad = 0.54 + 0.10 * furrow;
        sebumWeight = mix(0.62, 0.88, open) * (1.0 - 0.65 * furrow) * (1.0 - 0.85 * pore);
        sssTint = vec3(1.00, 0.34, 0.18);
    }

    // Neutral-light grayscale override (uLightMode == 1) to inspect pure 3D relief & specular
    if (uLightMode == 1) {
        albedo = vec3(0.46) * (1.0 - 0.18 * furrow) * (1.0 - 0.32 * pore);
        sssTint = vec3(0.35);
    }

    // Two-layer Hemoglobin / Melanin Subsurface Scattering
    float ndl = dot(n, keyDir);
    float ndlClamped = max(ndl, 0.0);

    // Per-channel wrap diffuse: red penetrates deeper into hemoglobin-rich dermis than green/blue
    vec3 wrap = (uLightMode == 1) ? vec3(0.18) : vec3(0.48, 0.24, 0.14);
    vec3 diffKey = max(vec3(0.0), (ndl + wrap) / (1.0 + wrap));
    // Soften shadow terminator in red channel (dermal scatter bleeds across shadow edge)
    vec3 shRGB = mix(vec3(sh), pow(vec3(max(sh, 0.01)), vec3(0.62, 0.88, 1.04)), (uLightMode == 1) ? 0.0 : 0.72);

    // Subsurface transmission / back-scatter through raised skin ridges & edges
    float sssDist1 = mapDist(p + keyDir * 0.045);
    float sssDist2 = mapDist(p + keyDir * 0.110);
    float thinness = sat((sssDist1 / 0.045) * 0.5 + (sssDist2 / 0.110) * 0.5);
    float backLit = pow(max(sat(dot(v, -keyDir + n * 0.45)), 1e-5), 3.0);
    vec3 sssGlow = sssTint * keyCol * (0.14 * (1.0 - ndlClamped) * shRGB + 0.38 * backLit * thinness);
    if (uLightMode == 3) {
        // Boost transmissive hemoglobin glow in backlit mode
        sssGlow *= 2.4;
    }

    // Fill + rim + hemisphere ambient
    float ndFill = max(dot(n, fillDir) * 0.5 + 0.5, 0.0);
    float ndRim  = max(dot(n, rimDir), 0.0);
    vec3 hemiAmb = mix(vec3(0.06, 0.055, 0.06), vec3(0.16, 0.17, 0.185), 0.5 + 0.5 * n.y);
    if (uLightMode == 3) hemiAmb *= 0.45;

    vec3 diffuse = albedo * (
        keyCol * diffKey * shRGB * 0.92 +
        fillCol * ndFill * 0.55 +
        rimCol * ndRim * 0.35 +
        hemiAmb
    ) + albedo * sssGlow;

    // Dual-lobe Dielectric Specular (F0 = 0.028 for human skin) + grazing peach-fuzz sheen
    float cosI = sat(dot(n, v));
    float fresnel = 0.028 + 0.972 * pow(max(1.0 - cosI, 1e-5), 5.0);
    float sheen = pow(max(1.0 - cosI, 1e-5), 3.8) * (0.16 + 0.12 * (1.0 - furrow));

    vec3 refl = reflect(rd, n);
    vec3 envTight = studioSky(refl, p, roughSebum);
    vec3 envBroad = studioSky(refl, p, roughBroad);

    float specKeyTight = ggxSpec(n, v, keyDir, roughSebum) * sh;
    float specKeyBroad = ggxSpec(n, v, keyDir, roughBroad) * sh;
    float specFill     = ggxSpec(n, v, fillDir, roughBroad);
    float specRim      = ggxSpec(n, v, rimDir, roughSebum);

    vec3 specDirect = keyCol * (sebumWeight * specKeyTight * 0.65 + specKeyBroad * 0.35) +
                      fillCol * specFill * 0.45 +
                      rimCol * specRim * (uLightMode == 3 ? 1.45 : 0.55);

    vec3 specEnv = mix(envBroad, envTight, sebumWeight * 0.72) * (0.45 + 0.55 * sh);

    // Vellus hair catches warm rim backlight strongly
    vec3 hairRim = (matId > 2.5)
        ? (keyCol + rimCol) * pow(max(1.0 - cosI, 1e-5), 2.2) * (uLightMode == 3 ? 0.95 : 0.35)
        : vec3(0.0);

    vec3 col = ao * diffuse + fresnel * (specEnv * 0.68 + specDirect) + sheen * (rimCol * 0.28 + keyCol * 0.10 * sh) + hairRim;
    return max(col, vec3(0.0));
}

// Studio bench shading (y = 0)
vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float grain = hash13(p * 220.0) - 0.5;
    vec3 baseCol = (uLightMode == 1)
        ? vec3(0.24) * (1.0 + 0.015 * grain)
        : vec3(0.20, 0.21, 0.23) * (1.0 + 0.018 * grain);

    float contact = groundContactShadow(p, keyDir);
    float raySh = softShadow(p + vec3(0.0, 0.004, 0.0), keyDir, 2.8);
    float sh = min(contact, 0.28 + 0.72 * raySh);

    // Subtle studio pool-of-light vignette on the bench
    float r2 = dot(p.xz - vec2(-0.18, 0.12), p.xz - vec2(-0.18, 0.12));
    float pool = 0.46 + 0.62 * exp(-0.18 * r2);

    vec3 n = vec3(0.0, 1.0, 0.0);
    float spec = ggxSpec(n, -rd, keyDir, 0.58) * sh * 0.12;
    vec3 env = studioSky(reflect(rd, n), p, 0.65) * 0.035 * sh;

    vec3 col = baseCol * (0.28 + 0.72 * sh) * pool * (uLightMode == 3 ? 0.55 : 1.0) + keyCol * spec + env;
    // Soft distance horizon fade
    float fog = smoothstep(5.5, 16.0, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.10) : vec3(0.075, 0.082, 0.095);
    return mix(col, bg, fog);
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return sat((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)));
}

vec3 render(vec2 offset) {
    // Camera setup: uCamMode 0 = Hero 3/4 macro, uCamMode 1 = ~2.5x macro close-up on pores & furrows
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        eye   = vec3(0.28, 1.32, 0.96);
        at    = vec3(0.04, 0.48, -0.02);
        focal = 3.85;
    } else {
        eye   = vec3(0.55, 2.38, 2.48);
        at    = vec3(-0.02, 0.28, 0.02);
        focal = 2.65;
    }

    vec3 fwd = normalize(at - eye);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float scale = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / scale;
    vec3 rd = normalize(focal * fwd + uv.x * right + uv.y * up);

    float groundT = (rd.y < -0.001) ? min(FAR, -eye.y / rd.y) : FAR;
    vec2 hit = trace(eye, rd, groundT);

    if (hit.y < 0.0) {
        if (groundT >= FAR) {
            return (uLightMode == 1) ? vec3(0.10) : vec3(0.075, 0.082, 0.095);
        }
        vec3 gp = eye + rd * groundT;
        return shadeBench(gp, rd);
    }

    vec3 p = eye + rd * hit.x;
    vec3 n = calcNormal(p, hit.x);
    return shadeSkin(p, n, rd, hit.x, hit.y);
}

void main() {
    // 2x rotated-grid supersampling for crisp Langer furrows and vellus hairs
    vec3 c0 = render(vec2(-0.24, 0.18));
    vec3 c1 = render(vec2( 0.24,-0.18));
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));
    float expScale = (uLightMode == 2 || uLightMode == 3) ? 1.04 : 0.90;
    vec3 mapped = acesToneMap(linear * expScale);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(sat(srgb), 1.0);
}
