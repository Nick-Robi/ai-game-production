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
// 09_acoustic_wedge_micro_foam.glsl
// Square studio acoustic-panel tile grounded on a lighter neutral studio bench,
// carved into crisp alternating-orientation periodic triangular wedges of
// anechoic charcoal-graphite open-cell micro-foam.
// ============================================================================

const float PI = 3.14159265359;
const float TILE_HALF = 0.92;
const float BASE_H    = 0.12;
const float WEDGE_H   = 0.30;
const float TILE_TOP  = BASE_H + WEDGE_H;
const float PITCH     = TILE_HALF * 0.25; // 4 wedges per quadrant, 8 across tile

// --- Fast deterministic hashes ---
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash33(i + vec3(0.0, 0.0, 0.0)).x;
    float n100 = hash33(i + vec3(1.0, 0.0, 0.0)).x;
    float n010 = hash33(i + vec3(0.0, 1.0, 0.0)).x;
    float n110 = hash33(i + vec3(1.0, 1.0, 0.0)).x;
    float n001 = hash33(i + vec3(0.0, 0.0, 1.0)).x;
    float n101 = hash33(i + vec3(1.0, 0.0, 1.0)).x;
    float n011 = hash33(i + vec3(0.0, 1.0, 1.0)).x;
    float n111 = hash33(i + vec3(1.0, 1.0, 1.0)).x;

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

// 3D Voronoi returning:
// x = F1 (distance to pore center), y = F2 - F1 (cell wall distance), z = cell ID hash
vec3 voronoi3D(vec3 x, out vec3 cellRand) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    float md1 = 8.0;
    float md2 = 8.0;
    vec3 bestRand = vec3(0.5);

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
                    bestRand = o;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    cellRand = bestRand;
    float f1 = sqrt(md1);
    float f2 = sqrt(md2);
    return vec3(f1, f2 - f1, bestRand.x);
}

// Smooth triangular wedge profile in [0, 1] with crisp linear flanks
// Valleys sit at integer multiples of u (value 0.0); peaks at half-integers (value 1.0).
float triWedge(float u) {
    float f = fract(u) - 0.5;
    // Slight hot-wire cut rounding at crest (rPeak) and V-valley (rValley)
    const float rPeak = 0.022;
    const float rValley = 0.016;
    float a = sqrt(f * f + rPeak * rPeak);
    float b = 0.5 - a;
    float v = 0.5 * (b + sqrt(b * b + rValley * rValley));
    return clamp((v - 0.0078) * 2.10, 0.0, 1.0);
}

// Smooth beveled ramp from 0 at d <= r0 to 1 at d >= r1 with bounded slope
float smoothBevel(float d, float r0, float r1) {
    float t = clamp((d - r0) / (r1 - r0), 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t) * 0.35 + t * 0.65;
}

// Smooth signed quadrant blend factor in [0, 1] for 2x2 checkerboard
float checkerboardMask(vec2 xz) {
    float sx = smoothstep(-0.004, 0.004, xz.x);
    float sz = smoothstep(-0.004, 0.004, xz.y);
    // XOR of quadrants: 0 on (-,-) and (+,+); 1 on (+,-) and (-,+)
    return sx * (1.0 - sz) + (1.0 - sx) * sz;
}

// Evaluate wedge height profile [0, 1] at world xz (C1-continuous across quadrant seams)
float wedgeProfile(vec2 xz) {
    float morph = smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0));
    float hx = triWedge(xz.x / PITCH);
    float hz = triWedge(xz.y / PITCH);

    // Bevel perpendicular ridges cleanly down into the x=0 / z=0 quadrant divider
    // so both sides meet at height 0.0 with bounded slope (zero SDF discontinuity)
    float taperX = mix(1.0, smoothBevel(abs(xz.x), 0.006, 0.088), morph);
    float taperZ = mix(1.0, smoothBevel(abs(xz.y), 0.006, 0.088), morph);
    hx *= taperZ;
    hz *= taperX;

    float cb = checkerboardMask(xz);
    float w = mix(hx, hz, cb * morph);

    // Slight perimeter bevel taper so outer edges feel cleanly die-cut
    vec2 edgeD = TILE_HALF - abs(xz);
    float edgeTaper = smoothstep(0.0, 0.022, min(edgeD.x, edgeD.y));
    w = mix(w * 0.90, w, edgeTaper);

    return w;
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

// Hero acoustic foam panel SDF (grounded at y = 0.0)
float mapHero(vec3 p) {
    // Outer square tile envelope with crisp 1.2cm bevel
    float dBox = sdRoundBox(
        p - vec3(0.0, TILE_TOP * 0.5, 0.0),
        vec3(TILE_HALF, TILE_TOP * 0.5, TILE_HALF),
        0.012
    );

    // Quick bound reject when far from tile
    if (dBox > 0.12) return dBox;

    // Wedge surface height
    float wp = wedgeProfile(p.xz);
    float surfY = BASE_H + WEDGE_H * wp;

    // Subtle organic hot-wire micro-grain on the foam surface
    float microDisp = (noise3D(p * 42.0) - 0.5) * 0.0020;
    surfY += microDisp;

    // Slope-corrected heightfield distance (Lipschitz-safe across wedges & bevel seams)
    float dWedge = (p.y - surfY) * 0.28;

    // Smooth intersection of outer tile box with carved wedge top
    float k = 0.007;
    float h = max(k - abs(dBox - dWedge), 0.0) / k;
    return max(dBox, dWedge) + h * h * k * 0.25;
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Zero-bug rule #1: Unit-weight tetrahedral normals
vec3 calcNormalHero(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float e = 0.00055;
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Zero-bug rule #3: Clean res = min(res, k*h/t) hero-only soft shadow (no ph!)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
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

// Multi-scale ambient occlusion for deep acoustic wedge valleys & bench contact
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 6; i++) {
        float h = 0.012 + 0.048 * float(i) * float(i) * 0.36;
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.0, 1.0);
}

// ============================================================================
// Studio Sky with Softboxes + Negative-Fill Flags
// ============================================================================
struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float neutral;
};

LightRig getLightRig(int mode) {
    LightRig rig;
    rig.neutral = (mode == 1) ? 1.0 : 0.0;

    if (mode == 1) {
        // Pure neutral grayscale studio lighting
        rig.keyDir  = normalize(vec3(-0.58, 0.74, 0.44));
        rig.keyCol  = vec3(1.0) * 2.55;
        rig.fillDir = normalize(vec3(0.76, 0.48, 0.44));
        rig.fillCol = vec3(1.0) * 0.68;
        rig.rimDir  = normalize(vec3(0.32, 0.58, -0.75));
        rig.rimCol  = vec3(1.0) * 1.05;
    } else if (mode == 2) {
        // Grazing raking key across wedge crests
        rig.keyDir  = normalize(vec3(-0.92, 0.26, 0.28));
        rig.keyCol  = vec3(1.04, 0.99, 0.93) * 3.10;
        rig.fillDir = normalize(vec3(0.75, 0.55, 0.36));
        rig.fillCol = vec3(0.86, 0.92, 1.02) * 0.55;
        rig.rimDir  = normalize(vec3(0.55, 0.32, -0.77));
        rig.rimCol  = vec3(0.96, 0.98, 1.04) * 1.10;
    } else if (mode == 3) {
        // Backlit studio rim sculpting wedge silhouettes & micro-pore sheen
        rig.keyDir  = normalize(vec3(0.24, 0.46, -0.85));
        rig.keyCol  = vec3(1.02, 1.00, 0.98) * 3.35;
        rig.fillDir = normalize(vec3(-0.52, 0.62, 0.58));
        rig.fillCol = vec3(0.90, 0.94, 1.00) * 0.78;
        rig.rimDir  = normalize(vec3(-0.68, 0.35, -0.64));
        rig.rimCol  = vec3(0.95, 0.97, 1.03) * 1.25;
    } else {
        // Mode 0: Hero studio product photography rig
        rig.keyDir  = normalize(vec3(-0.58, 0.74, 0.44));
        rig.keyCol  = vec3(1.03, 1.00, 0.96) * 2.65;
        rig.fillDir = normalize(vec3(0.76, 0.48, 0.44));
        rig.fillCol = vec3(0.88, 0.93, 1.02) * 0.72;
        rig.rimDir  = normalize(vec3(0.32, 0.58, -0.75));
        rig.rimCol  = vec3(0.94, 0.97, 1.03) * 1.15;
    }
    return rig;
}

vec3 studioEnv(vec3 rd, LightRig rig) {
    // Base neutral studio cyclorama
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 lowCol  = mix(vec3(0.16, 0.165, 0.175), vec3(0.165), rig.neutral);
    vec3 highCol = mix(vec3(0.34, 0.35, 0.37),   vec3(0.35),  rig.neutral);
    vec3 env = mix(lowCol, highCol, smoothstep(0.15, 0.95, up));

    // Overhead main diffused softbox
    float sbKey = smoothstep(0.74, 0.93, dot(rd, rig.keyDir));
    env += rig.keyCol * 0.48 * sbKey;

    // Large overhead scrim bank
    float scrim = smoothstep(0.58, 0.96, rd.y);
    env += mix(vec3(0.24, 0.245, 0.255), vec3(0.245), rig.neutral) * scrim;

    // Secondary side fill softbox
    float sbFill = smoothstep(0.68, 0.91, dot(rd, rig.fillDir));
    env += rig.fillCol * 0.42 * sbFill;

    // Rear strip softbox (rim)
    float sbRim = smoothstep(0.78, 0.95, dot(rd, rig.rimDir));
    env += rig.rimCol * 0.45 * sbRim;

    // Negative-fill studio flags (matte black gobos that carve crisp contrast)
    vec3 flagDir1 = normalize(vec3(0.85, 0.22, -0.45));
    vec3 flagDir2 = normalize(vec3(-0.82, 0.18, -0.54));
    float negFlag1 = smoothstep(0.66, 0.88, dot(rd, flagDir1));
    float negFlag2 = smoothstep(0.72, 0.92, dot(rd, flagDir2));
    env *= (1.0 - 0.58 * negFlag1) * (1.0 - 0.48 * negFlag2);

    return env;
}

// ============================================================================
// BRDF Helpers: Oren-Nayar Matte + Micro-Facet GGX + Velvety Sheen
// ============================================================================
float orenNayarDiffuse(vec3 N, vec3 V, vec3 L, float roughness) {
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.0);
    float sigma2 = roughness * roughness;
    float A = 1.0 - 0.5 * (sigma2 / (sigma2 + 0.33));
    float B = 0.45 * (sigma2 / (sigma2 + 0.09));

    vec3 lProj = L - N * NdotL;
    vec3 vProj = V - N * NdotV;
    float lenL = length(lProj);
    float lenV = length(vProj);
    float cosPhiDiff = (lenL > 1e-4 && lenV > 1e-4)
        ? max(0.0, dot(lProj / lenL, vProj / lenV))
        : 0.0;

    float sinAlpha = sqrt(max(0.0, 1.0 - min(NdotL, NdotV) * min(NdotL, NdotV)));
    float tanBeta  = sqrt(max(0.0, 1.0 - max(NdotL, NdotV) * max(NdotL, NdotV)))
                     / max(max(NdotL, NdotV), 0.001);

    return NdotL * (A + B * cosPhiDiff * sinAlpha * tanBeta);
}

float ggxSpec(vec3 N, vec3 V, vec3 L, float rough, float f0) {
    vec3 H = normalize(L + V);
    float NdotH = max(dot(N, H), 0.0);
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.001);
    float VdotH = max(dot(V, H), 0.0);

    float a = rough * rough;
    float a2 = a * a;
    float denom = NdotH * NdotH * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * denom * denom + 1e-5);

    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gV = NdotV / (NdotV * (1.0 - k) + k);
    float gL = NdotL / (NdotL * (1.0 - k) + k);
    float G = gV * gL;

    float F = f0 + (1.0 - f0) * pow(1.0 - VdotH, 5.0);
    return (D * G * F) / (4.0 * NdotV * NdotL + 1e-4) * NdotL;
}

// ============================================================================
// Open-Cell Micro-Foam Shading (with fwidth-filtered pinpoint glints)
// ============================================================================
vec3 shadeHeroFoam(vec3 p, vec3 Ngeom, vec3 V, LightRig rig, float fw) {
    // Distance / pixel-footprint filter via fwidth(p) to eliminate aliasing
    float poreFilter = smoothstep(0.0085, 0.0012, fw);
    float glintFilter = clamp(1.0 / (1.0 + fw * 145.0), 0.22, 1.0);

    // Two-scale 3D open-cell polyurethane pore network
    vec3 cellR1, cellR2;
    vec3 vPore1 = voronoi3D(p * 78.0, cellR1);  // ~0.45 mm primary open pores
    vec3 vPore2 = voronoi3D(p * 165.0, cellR2); // ~0.20 mm sheared micro-struts

    // Pore wall mask: 1.0 on cut polymer cell walls, 0.0 inside dark hollow pores
    float wall1 = smoothstep(0.18, 0.035, vPore1.y);
    float wall2 = smoothstep(0.22, 0.045, vPore2.y);
    float poreCavity = mix(0.68, 1.0, wall1 * 0.68 + wall2 * 0.32);
    poreCavity = mix(0.86, poreCavity, 0.45 + 0.55 * poreFilter);

    // Subtle micro-normal perturbation from sheared open-cell walls
    vec3 nJitter = (cellR1 - 0.5) * 0.24 + (cellR2 - 0.5) * 0.18;
    vec3 N = normalize(Ngeom + nJitter * (0.28 + 0.52 * poreFilter));

    // Analytical wedge height for deep valley light trapping + raymarched AO
    float wp = wedgeProfile(p.xz);
    float ao = calcAO(p, Ngeom);
    float valleyTrap = mix(0.28, 1.0, smoothstep(0.0, 0.78, wp));
    float totalAO = ao * mix(0.62, 1.0, valleyTrap);

    // Charcoal-graphite open-cell polyurethane albedo
    vec3 baseCharcoal = mix(vec3(0.056, 0.058, 0.063), vec3(0.059), rig.neutral);
    // Subtle lighter graphite dust/micro-fuzz on wedge crests and sheared walls
    float crestLift = smoothstep(0.65, 1.0, wp) * 0.14;
    vec3 albedo = baseCharcoal * poreCavity * (1.0 + crestLift);

    // Shadows (Zero-bug rule #3: bias p + N * 0.014, tMin = 0.025, step max(h, 0.015))
    float shKey  = calcSoftShadow(p + Ngeom * 0.014, rig.keyDir, 3.8, 12.0);
    float shFill = calcSoftShadow(p + Ngeom * 0.014, rig.fillDir, 3.2, 6.0);
    float shRim  = calcSoftShadow(p + Ngeom * 0.014, rig.rimDir, 3.5, 9.0);

    // Velvety light-trapping Oren-Nayar matte diffuse
    float roughMatte = 0.94;
    vec3 diff = vec3(0.0);
    diff += rig.keyCol  * orenNayarDiffuse(N, V, rig.keyDir,  roughMatte) * shKey;
    diff += rig.fillCol * orenNayarDiffuse(N, V, rig.fillDir, roughMatte) * shFill;
    diff += rig.rimCol  * orenNayarDiffuse(N, V, rig.rimDir,  roughMatte) * shRim;

    // Ambient studio dome bounce with realistic light-trapping floor
    // Ensures deep anechoic valleys remain rich charcoal (lum >= 12/255, 0% pure black)
    vec3 envDiff = studioEnv(N, rig);
    vec3 benchBounce = mix(vec3(0.11, 0.11, 0.115), vec3(0.112), rig.neutral)
                       * (0.5 - 0.5 * N.y) * smoothstep(0.35, 0.0, p.y);
    vec3 ambient = (envDiff * 0.58 + benchBounce) * (0.32 + 0.68 * totalAO);

    vec3 col = albedo * (diff + ambient);

    // Velvety grazing sheen from exposed microscopic polyurethane cell struts
    float NdotV = max(dot(N, V), 0.0);
    float fresnelVelvet = pow(1.0 - NdotV, 3.4);
    vec3 sheenTint = mix(vec3(0.18, 0.19, 0.21), vec3(0.19), rig.neutral);
    float sheenMask = (0.45 + 0.55 * wall1) * (0.35 + 0.65 * totalAO);
    float lightRimWrap = 0.25
        + 0.45 * max(dot(Ngeom, rig.keyDir) * 0.5 + 0.5, 0.0) * (0.3 + 0.7 * shKey)
        + 0.35 * max(dot(Ngeom, rig.rimDir) * 0.5 + 0.5, 0.0) * (0.3 + 0.7 * shRim);
    col += sheenTint * fresnelVelvet * sheenMask * lightRimWrap * 0.36;

    // Subtle broad polymer specular lobe on cell walls
    float broadSpec = 0.0;
    broadSpec += ggxSpec(N, V, rig.keyDir,  0.52, 0.035) * shKey;
    broadSpec += ggxSpec(N, V, rig.fillDir, 0.58, 0.035) * shFill * 0.45;
    broadSpec += ggxSpec(N, V, rig.rimDir,  0.48, 0.035) * shRim * 0.65;
    col += vec3(broadSpec) * wall1 * totalAO * 0.32;

    // fwidth-filtered pinpoint specular glints from millions of tiny sheared micro-pore walls
    vec3 glintR;
    vec3 vGlint = voronoi3D(p * 235.0, glintR);
    float glintWall = smoothstep(0.24, 0.05, vGlint.y);
    // Random sheared micro-facet orientation per cell
    vec3 facetDir = normalize(glintR * 2.0 - 1.0);
    vec3 Nglint = normalize(Ngeom + facetDir * 0.72);

    // Filter glint lobe roughness with pixel footprint fw so glints stay crisp and alias-free
    float glintRough = clamp(0.055 + fw * 7.5, 0.055, 0.22);
    float gKey  = ggxSpec(Nglint, V, rig.keyDir,  glintRough, 0.08) * shKey;
    float gRim  = ggxSpec(Nglint, V, rig.rimDir,  glintRough, 0.08) * shRim * 0.85;
    float gFill = ggxSpec(Nglint, V, rig.fillDir, glintRough + 0.04, 0.06) * shFill * 0.35;

    // Sparse pinpoint threshold so only properly aligned sheared walls sparkle
    float glintEnergy = (gKey + gRim + gFill) * glintWall * glintFilter;
    glintEnergy = smoothstep(0.18, 1.85, glintEnergy) * 0.34;
    vec3 glintCol = mix(vec3(0.86, 0.90, 0.96), vec3(0.90), rig.neutral);
    col += glintCol * glintEnergy * (0.35 + 0.65 * totalAO);

    return col;
}

// ============================================================================
// Lighter Neutral Studio Bench Shading
// ============================================================================
vec3 shadeBench(vec3 p, vec3 V, LightRig rig, float fw) {
    vec3 N = vec3(0.0, 1.0, 0.0);

    // Very subtle satin-matte plaster/studio-board micro-grain
    float grain1 = noise3D(vec3(p.xz * 18.0, 1.3));
    float grain2 = noise3D(vec3(p.xz * 65.0, 4.7));
    float grainFilter = smoothstep(0.025, 0.003, fw);
    float fineGrain = ((grain1 - 0.5) * 0.024 + (grain2 - 0.5) * 0.014 * grainFilter);

    // Lighter neutral studio bench albedo
    vec3 benchAlbedo = mix(vec3(0.42, 0.415, 0.405), vec3(0.415), rig.neutral);
    benchAlbedo *= (1.0 + fineGrain);

    // Gentle radial studio pool vignette toward infinity
    float rDist = length(p.xz);
    float vignette = mix(1.0, 0.68, smoothstep(1.35, 5.2, rDist));
    benchAlbedo *= vignette;

    // Grounded contact AO + hero soft shadows
    float ao = calcAO(p, N);
    float shKey  = calcSoftShadow(p + N * 0.014, rig.keyDir,  4.5, 10.0);
    float shFill = calcSoftShadow(p + N * 0.014, rig.fillDir, 4.0, 5.5);
    float shRim  = calcSoftShadow(p + N * 0.014, rig.rimDir,  4.0, 7.5);

    // Crisp contact shadow right under the square acoustic foam perimeter
    vec2 q = abs(p.xz) - vec2(TILE_HALF);
    float edgeDist = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    float contactAO = smoothstep(-0.01, 0.14, edgeDist);
    float totalAO = ao * mix(0.48, 1.0, contactAO);

    vec3 diff = vec3(0.0);
    diff += rig.keyCol  * max(dot(N, rig.keyDir),  0.0) * shKey;
    diff += rig.fillCol * max(dot(N, rig.fillDir), 0.0) * shFill;
    diff += rig.rimCol  * max(dot(N, rig.rimDir),  0.0) * shRim;

    vec3 envDiff = studioEnv(N, rig) * 0.55;
    vec3 col = benchAlbedo * (diff * 0.32 + envDiff) * (0.28 + 0.72 * totalAO);

    // Subtle satin studio sheen reflection on bench
    vec3 R = reflect(-V, N);
    float fresnel = 0.025 + 0.06 * pow(1.0 - max(dot(N, V), 0.0), 4.0);
    vec3 envSpec = studioEnv(R, rig);
    col += envSpec * fresnel * (0.25 + 0.75 * shKey) * totalAO * 0.35;

    return col;
}

// ============================================================================
// ACES Filmic Tone Mapping (Zero-bug rule #4: hero lum 12-245, 0% black/clipped)
// ============================================================================
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / min(uResolution.x, uResolution.y);

    LightRig rig = getLightRig(uLightMode);

    // Subtle living studio camera micro-drift (starts dead-center at uTime = 0)
    float sway = sin(uTime * 0.32) * 0.045;

    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro close-up framing the 2x2 junction, wedge crests & open micro-pores
        ro = vec3(0.64 + sway * 0.35, 0.62, 0.82 - sway * 0.25);
        ta = vec3(0.02, 0.23, 0.02);
        fov = 1.65;
    } else {
        // Hero 3/4 studio product view showing full square panel & bench contact shadow with clean margin
        ro = vec3(2.35 + sway, 2.25, 3.12 - sway * 0.5);
        ta = vec3(0.0, 0.14, 0.04);
        fov = 1.35;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Raymarch scene with conservative step factor for artifact-free wedge & seam grazing
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;
    for (int i = 0; i < 180; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0004) {
            hit = true;
            break;
        }
        t += d * 0.55;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        // Estimate object-space pixel footprint via screen-space derivatives
        float fw = length(fwidth(p));

        // Zero-bug rule #2: exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, -rd, rig, fw);
            // Smooth atmospheric blend into studio cyclorama backdrop
            float fog = 1.0 - exp(-0.018 * t * t);
            col = mix(col, studioEnv(rd, rig) * 0.88, clamp(fog, 0.0, 0.92));
        } else {
            vec3 Ngeom = calcNormalHero(p);
            col = shadeHeroFoam(p, Ngeom, -rd, rig, fw);
        }
    } else {
        col = studioEnv(rd, rig) * 0.88;
    }

    // Calibrated studio exposure + ACES filmic tone mapping
    col *= 1.08;
    col = acesToneMap(col);

    // Keep highlights safely below clipping (245/255) and preserve rich dark detail
    col = col * 0.955 + 0.004;

    // Enforce pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // sRGB gamma encoding
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
