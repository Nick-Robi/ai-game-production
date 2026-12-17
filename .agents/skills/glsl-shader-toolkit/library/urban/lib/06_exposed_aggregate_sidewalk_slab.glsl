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
// Constants & Hash Utilities
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const vec3 SLAB_HALF = vec3(0.68, 0.10, 0.68);
const float SLAB_TOP = 0.20;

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

float valueNoise2D(vec2 p) {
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
        v += a * valueNoise2D(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float valueNoise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n00 = hash12(i.xy + i.z * 37.0);
    float n10 = hash12(i.xy + vec2(1.0, 0.0) + i.z * 37.0);
    float n01 = hash12(i.xy + vec2(0.0, 1.0) + i.z * 37.0);
    float n11 = hash12(i.xy + vec2(1.0, 1.0) + i.z * 37.0);
    float nz0 = mix(mix(n00, n10, u.x), mix(n01, n11, u.x), u.y);

    float m00 = hash12(i.xy + (i.z + 1.0) * 37.0);
    float m10 = hash12(i.xy + vec2(1.0, 0.0) + (i.z + 1.0) * 37.0);
    float m01 = hash12(i.xy + vec2(0.0, 1.0) + (i.z + 1.0) * 37.0);
    float m11 = hash12(i.xy + vec2(1.0, 1.0) + (i.z + 1.0) * 37.0);
    float nz1 = mix(mix(m00, m10, u.x), mix(m01, m11, u.x), u.y);
    return mix(nz0, nz1, u.z);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

// -----------------------------------------------------------------------------
// Geometry Primitives & Precast Slab Features
// -----------------------------------------------------------------------------
float sdRoundedBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdBox2D(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Recessed rounded V-groove control/expansion joint profile
float grooveDepth(float ax, float halfW, float depth) {
    float u = ax / halfW;
    if (u >= 1.0) return 0.0;
    float v = (sqrt(u * u + 0.045) - 0.212132) / (sqrt(1.045) - 0.212132);
    float shoulder = smoothstep(1.0, 0.62, u);
    return depth * (1.0 - v) * shoulder;
}

// Signed distance to the two symmetric exposed-aggregate rectangular panels
// (negative inside exposed-aggregate panels, positive on smooth troweled border/joint margins)
float panelSDF(vec2 xz) {
    vec2 q = vec2(abs(xz.x) - 0.318, xz.y);
    return sdBox2D(q, vec2(0.248, 0.562), 0.014);
}

// Evaluate a single cellular river-gravel pebble layer
// Returns: x = dome height [0..1], y = cell hash (species/color), z = radial normalized dist [0..1], w = local angle/seed
vec4 evalPebbleLayer(vec2 xz, float scale, vec2 offset, float radMin, float radMax) {
    vec2 uv = xz * scale + offset;
    vec2 baseCell = floor(uv);

    float bestH = 0.0;
    float bestId = 0.0;
    float bestR = 1.0;
    float bestSeed = 0.0;

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 cell = baseCell + vec2(float(i), float(j));
            vec3 rnd = hash32(cell + offset * 0.37);
            vec2 rnd2 = hash22(cell * 1.31 + vec2(7.3, 19.1));

            // Jittered center within cell
            vec2 center = cell + 0.18 + 0.64 * rnd.xy;
            vec2 d = uv - center;

            // Random orientation and river-pebble elongation
            float ang = rnd.z * PI;
            vec2 q = rot2(ang) * d;

            float rx = mix(radMin, radMax, rnd2.x);
            float rz = rx * mix(0.62, 0.94, rnd2.y);

            // Slight organic asymmetry so stones aren't mathematically perfect ellipses
            vec2 e = q / vec2(rx, rz);
            float asym = 1.0 + 0.08 * sin(atan(e.y, e.x) * 3.0 + rnd.z * 6.283);
            float r2 = dot(e, e) * asym;

            if (r2 < 1.0) {
                // Smooth rounded river-pebble crown with finite edge slope
                float dome = (sqrt(1.0 - r2 + 0.05) - 0.2236068) / (sqrt(1.05) - 0.2236068);
                dome = pow(clamp(dome, 0.0, 1.0), 0.72);
                // Per-pebble height variation
                float h = dome * mix(0.74, 1.08, fract(rnd.x * 13.7 + rnd2.y * 5.3));
                if (h > bestH) {
                    bestH = h;
                    bestId = fract(rnd.z * 7.13 + rnd2.x * 3.71);
                    bestR = sqrt(r2);
                    bestSeed = rnd2.y;
                }
            }
        }
    }
    return vec4(bestH, bestId, bestR, bestSeed);
}

struct SurfaceInfo {
    float heightDelta; // top surface vertical displacement relative to SLAB_TOP
    float aggMask;     // 1 in exposed-aggregate panel, 0 on troweled border
    float pebbleMask;  // 1 on exposed pebble top, 0 on brushed mortar paste
    float pebbleId;    // 0..1 stone species selector
    float pebbleR;     // 0 at crown, 1 at mortar embed rim
    float pebbleSeed;  // secondary per-stone variation
    float grooveMask;  // 1 inside V-groove control joint
};

SurfaceInfo evalTopSurface(vec2 xz) {
    SurfaceInfo info;
    info.heightDelta = 0.0;
    info.aggMask = 0.0;
    info.pebbleMask = 0.0;
    info.pebbleId = 0.0;
    info.pebbleR = 1.0;
    info.pebbleSeed = 0.0;
    info.grooveMask = 0.0;

    // 1. Central recessed rounded V-groove control/expansion joint along x = 0
    float gDepth = grooveDepth(abs(xz.x), 0.0175, 0.0165);
    info.grooveMask = clamp(gDepth / 0.0165, 0.0, 1.0);
    info.heightDelta -= gDepth;

    // 2. Exposed-aggregate panels vs smooth steel-troweled border
    float dP = panelSDF(xz);
    float aggMask = smoothstep(0.005, -0.006, dP);
    info.aggMask = aggMask;

    // Subtle steel-trowel micro-undulation on the smooth border frame
    float trowel = (fbm2(xz * 6.5 + vec2(2.3, 5.1)) - 0.5) * 0.0009;
    info.heightDelta += trowel * (1.0 - aggMask);

    if (aggMask > 0.001) {
        // Brushed-back pale cement paste recessed below the troweled border
        float mortarMicro = (fbm2(xz * 58.0) - 0.5) * 0.0011;
        float bedRecess = -0.0096 + mortarMicro;

        // Layer 1: Primary rounded river-gravel stones (~18-28 mm)
        vec4 p1 = evalPebbleLayer(xz, 18.5, vec2(3.7, 8.2), 0.34, 0.47);
        // Layer 2: Secondary medium-small river pebbles filling gaps
        vec4 p2 = evalPebbleLayer(xz, 31.0, vec2(19.4, 4.9), 0.30, 0.44);

        float h1 = p1.x * 0.0132;
        float h2 = p2.x * 0.0086;

        // Smooth blend between overlapping pebble layers, keeping dominant stone ID
        float pebbleH = max(h1, h2);
        bool useP1 = (h1 >= h2);
        info.pebbleId = useP1 ? p1.y : p2.y;
        info.pebbleR = useP1 ? p1.z : p2.z;
        info.pebbleSeed = useP1 ? p1.w : p2.w;

        // Clip pebbles smoothly near the border frame so troweled edge stays crisp
        float edgeKeep = smoothstep(0.002, -0.014, dP);
        pebbleH *= edgeKeep;

        // Pebble mask: where pebble rises cleanly above the brushed mortar bed
        info.pebbleMask = smoothstep(0.0006, 0.0024, pebbleH) * aggMask;

        float aggDelta = bedRecess + pebbleH;
        info.heightDelta += aggDelta * aggMask;
    }

    return info;
}

// -----------------------------------------------------------------------------
// SDF Scene
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    // Base precast concrete paver centered at y = 0.10 (bottom on bench y = 0.0)
    vec3 q = p - vec3(0.0, SLAB_HALF.y, 0.0);

    // Subtle precast draft taper on vertical sides (wider at base by ~2mm)
    float taper = (p.y - SLAB_HALF.y) * 0.012;
    vec3 b = SLAB_HALF - vec3(taper, 0.0, taper);

    float dBox = sdRoundedBox(q, b, 0.011);

    // Early conservative bound when far from slab
    if (dBox > 0.05) {
        return dBox - 0.012;
    }

    // Subtle precast formwork concrete texture on vertical side walls
    float sideMask = smoothstep(0.185, 0.145, p.y) * smoothstep(0.008, 0.025, p.y);
    float sideTex = (valueNoise3D(p * 32.0) - 0.5) * 0.0009;
    dBox += sideTex * sideMask;

    // Slight control-joint notch wrapping down the front/back top bevel
    float topWeight = smoothstep(0.145, 0.190, p.y);
    if (topWeight > 0.001) {
        SurfaceInfo surf = evalTopSurface(p.xz);
        // Apply vertical height displacement smoothly to the top surface
        dBox -= surf.heightDelta * topWeight;
    }

    return dBox;
}

float mapScene(vec3 p) {
    float dHero = mapHero(p);
    float dBench = p.y;
    return min(dHero, dBench);
}

// Zero-bug rule #1: Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0010;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Zero-bug rule #3: Clean hero-only soft shadow (no ph!), bias p+N*0.014, tMin=0.025, step max(h,0.015)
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

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.008 + 0.026 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 3.2 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base studio cyclorama gradient
    vec3 baseLow = (lightMode == 1) ? vec3(0.07) : vec3(0.065, 0.070, 0.078);
    vec3 baseMid = (lightMode == 1) ? vec3(0.16) : vec3(0.15, 0.16, 0.175);
    vec3 baseHigh = (lightMode == 1) ? vec3(0.26) : vec3(0.24, 0.25, 0.27);

    vec3 col = mix(baseLow, baseMid, smoothstep(-0.15, 0.18, y));
    col = mix(col, baseHigh, smoothstep(0.18, 0.85, y));

    // Softbox 1: Main overhead-key softbox
    vec3 sb1Dir = normalize(vec3(0.45, 0.78, 0.42));
    if (lightMode == 2) sb1Dir = normalize(vec3(0.86, 0.30, 0.38));
    if (lightMode == 3) sb1Dir = normalize(vec3(-0.30, 0.48, -0.82));

    float sb1 = smoothstep(0.76, 0.94, dot(rd, sb1Dir));
    vec3 sb1Col = (lightMode == 1) ? vec3(2.8) :
                  (lightMode == 2) ? vec3(3.0, 2.82, 2.58) :
                  (lightMode == 3) ? vec3(3.1, 3.02, 2.90) :
                                     vec3(2.95, 2.82, 2.65);
    col += sb1Col * sb1;

    // Softbox 2: Secondary cool fill strip softbox
    vec3 sb2Dir = normalize(vec3(-0.74, 0.52, 0.42));
    float sb2 = smoothstep(0.78, 0.95, dot(rd, sb2Dir));
    vec3 sb2Col = (lightMode == 1) ? vec3(0.95) : vec3(0.82, 0.92, 1.06);
    col += sb2Col * sb2;

    // Softbox 3: Subtle rear edge kicker
    vec3 sb3Dir = normalize(vec3(-0.20, 0.56, -0.80));
    float sb3 = smoothstep(0.82, 0.96, dot(rd, sb3Dir));
    vec3 sb3Col = (lightMode == 1) ? vec3(1.15) : vec3(1.10, 1.14, 1.20);
    col += sb3Col * sb3 * ((lightMode == 3) ? 1.55 : 0.70);

    // Negative-fill flags (dark studio absorption panels for crisp specular contrast)
    float negFlag1 = smoothstep(0.60, 0.85, dot(rd, normalize(vec3(-0.88, 0.14, -0.45))));
    float negFlag2 = smoothstep(0.66, 0.89, dot(rd, normalize(vec3(0.84, 0.10, -0.52))));
    col *= (1.0 - 0.78 * negFlag1);
    col *= (1.0 - 0.70 * negFlag2);

    return max(col, vec3(0.02));
}

// -----------------------------------------------------------------------------
// PBR Shading (GGX + Optional Acrylic Wet-Look Sealer Clearcoat)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_SchlickGGX(float NoV, float k) {
    return NoV / (NoV * (1.0 - k) + k + 1e-6);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) * 0.125;
    return G_SchlickGGX(NoV, k) * G_SchlickGGX(NoL, k);
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float roughness, vec3 F0,
    float clearcoat, float clearcoatRough
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.002);
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, roughness);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / PI;

    vec3 outCol = (diff + spec) * lightCol * NoL;

    // Acrylic sealer wet-look clearcoat layer
    if (clearcoat > 0.001) {
        float ca = max(clearcoatRough * clearcoatRough, 0.0015);
        float cD = D_GGX(NoH, ca);
        float cG = G_Smith(NoV, NoL, clearcoatRough);
        vec3 cF = F_Schlick(VoH, vec3(0.065));
        vec3 cSpec = (cD * cG * cF) / (4.0 * NoV * NoL + 1e-4);
        outCol = outCol * (1.0 - clearcoat * cF.x * 0.55) + clearcoat * cSpec * lightCol * NoL * 1.40;
    }

    return outCol;
}

// -----------------------------------------------------------------------------
// Material Evaluation: River-Gravel Pebbles, Brushed Paste, Steel-Troweled Border
// -----------------------------------------------------------------------------
vec3 pebbleBaseColor(float id, float seed, vec2 xz) {
    // Internal geological mineral veining & fine crystalline speckle
    float vein = fbm2(xz * 42.0 + vec2(id * 29.0, seed * 17.0));
    float speck = valueNoise2D(xz * 145.0 + vec2(seed * 41.0, id * 13.0));

    vec3 col;
    if (id < 0.22) {
        // Warm amber / honey quartzite
        vec3 cA = vec3(0.28, 0.135, 0.045);
        vec3 cB = vec3(0.48, 0.27, 0.095);
        col = mix(cA, cB, smoothstep(0.28, 0.72, vein));
        col *= mix(0.84, 1.12, seed);
    } else if (id < 0.44) {
        // Cool blue-slate / river basalt
        vec3 cA = vec3(0.045, 0.055, 0.072);
        vec3 cB = vec3(0.115, 0.135, 0.165);
        col = mix(cA, cB, smoothstep(0.25, 0.75, vein));
        col += vec3(0.04, 0.045, 0.05) * smoothstep(0.68, 0.92, speck);
    } else if (id < 0.63) {
        // Rose-quartz / muted pink feldspar
        vec3 cA = vec3(0.32, 0.145, 0.135);
        vec3 cB = vec3(0.50, 0.29, 0.26);
        col = mix(cA, cB, smoothstep(0.30, 0.72, vein));
        col = mix(col, vec3(0.62, 0.55, 0.52), smoothstep(0.72, 0.92, speck) * 0.32);
    } else if (id < 0.80) {
        // Cream / ivory river chert
        vec3 cA = vec3(0.40, 0.34, 0.24);
        vec3 cB = vec3(0.58, 0.52, 0.40);
        col = mix(cA, cB, smoothstep(0.25, 0.75, vein));
        col *= mix(0.88, 1.06, seed);
    } else if (id < 0.90) {
        // Earthy rust-jasper accent
        vec3 cA = vec3(0.22, 0.068, 0.038);
        vec3 cB = vec3(0.37, 0.13, 0.072);
        col = mix(cA, cB, vein);
    } else {
        // Speckled dove-gray / olive granite
        vec3 cA = vec3(0.14, 0.15, 0.13);
        vec3 cB = vec3(0.27, 0.265, 0.235);
        col = mix(cA, cB, vein);
        col = mix(col, vec3(0.05, 0.055, 0.06), smoothstep(0.62, 0.88, speck) * 0.50);
    }

    // Subtle crystalline mineral micro-variation
    col *= mix(0.92, 1.08, speck);
    return col;
}

vec3 adjustSaturation(vec3 c, float sat) {
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    return mix(vec3(l), c, sat);
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);
    float sealer = clamp(uOpen, 0.0, 1.0);

    // Camera setup: uCamMode 0 = hero 3/4 architectural elevation, 1 = ~2.5x macro junction
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro framing the steel-troweled border, recessed V-groove joint, and 3D pebbles
        ro = vec3(0.56, 0.66, 1.02);
        ta = vec3(0.07, 0.19, 0.42);
        focal = 2.35;
    } else {
        // Hero framing of the full precast sidewalk slab on the studio bench (all 4 corners cleanly framed)
        ro = vec3(1.56, 1.32, 1.74);
        ta = vec3(0.0, 0.08, 0.0);
        focal = 2.12;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch scene (hero paver + studio bench)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 120; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00045) {
            hit = true;
            break;
        }
        // Conservative step near the top pebble relief to prevent any slicing
        float stepScale = (p.y > 0.14 && p.y < 0.25 && abs(p.x) < 0.72 && abs(p.z) < 0.72) ? 0.55 : 0.85;
        t += max(d * stepScale, 0.0005);
        if (t > tMax) break;
    }

    vec3 bgCol = sampleStudioEnv(rd, uLightMode) * 0.55;
    vec3 col = bgCol;

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-bug rule #2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;

        // Lighting rig per uLightMode (0=hero, 1=neutral grayscale, 2=grazing, 3=backlit)
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float shadowK = 14.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir = normalize(vec3(0.54, 0.74, 0.40));
            fillDir = normalize(vec3(-0.72, 0.50, 0.48));
            rimDir = normalize(vec3(-0.28, 0.52, -0.80));
            keyCol = vec3(2.35);
            fillCol = vec3(0.38);
            rimCol = vec3(0.68);
            shadowK = 14.0;
        } else if (uLightMode == 2) {
            // Grazing raking light to accentuate 3D pebble relief & V-groove shadow
            keyDir = normalize(vec3(0.91, 0.25, 0.33));
            fillDir = normalize(vec3(-0.65, 0.62, 0.44));
            rimDir = normalize(vec3(-0.35, 0.45, -0.82));
            keyCol = vec3(3.25, 3.02, 2.74);
            fillCol = vec3(0.34, 0.38, 0.45);
            rimCol = vec3(0.62, 0.66, 0.72);
            shadowK = 18.0;
        } else if (uLightMode == 3) {
            // Backlit rim light catching rounded pebble crowns & beveled edges
            keyDir = normalize(vec3(-0.32, 0.44, -0.84));
            fillDir = normalize(vec3(0.55, 0.62, 0.56));
            rimDir = normalize(vec3(0.78, 0.36, -0.51));
            keyCol = vec3(3.20, 3.10, 2.95);
            fillCol = vec3(0.55, 0.58, 0.64);
            rimCol = vec3(0.95, 0.92, 0.88);
            shadowK = 16.0;
        } else {
            // Hero architectural studio lighting (strong key/fill contrast)
            keyDir = normalize(vec3(0.54, 0.74, 0.40));
            fillDir = normalize(vec3(-0.72, 0.50, 0.48));
            rimDir = normalize(vec3(-0.28, 0.52, -0.80));
            keyCol = vec3(2.70, 2.55, 2.36);
            fillCol = vec3(0.36, 0.41, 0.49);
            rimCol = vec3(0.72, 0.75, 0.82);
            shadowK = 14.0;
        }

        // Material properties
        vec3 albedo = vec3(0.45);
        float roughness = 0.6;
        vec3 F0 = vec3(0.04);
        float clearcoat = 0.0;
        float clearcoatRough = 0.12;

        if (isBench) {
            // Matte architectural studio bench surface
            float benchGrain = fbm2(p.xz * 7.5);
            float fineGrain = valueNoise2D(p.xz * 65.0);
            vec3 benchBase = (uLightMode == 1) ? vec3(0.14) : vec3(0.115, 0.120, 0.128);
            albedo = benchBase * mix(0.93, 1.07, benchGrain) * mix(0.97, 1.03, fineGrain);
            roughness = mix(0.78, 0.90, benchGrain);
            F0 = vec3(0.030);
        } else {
            // Precast exposed-aggregate concrete sidewalk slab
            float topFace = smoothstep(0.45, 0.85, N.y) * smoothstep(0.155, 0.182, p.y);
            SurfaceInfo surf = evalTopSurface(p.xz);

            // Base pale Portland cement paste (realistic linear albedo)
            float pasteMacro = fbm2(p.xz * 5.2 + vec2(4.1, 1.7));
            float pasteMicro = fbm2(p.xz * 48.0);
            float fineSand = valueNoise2D(p.xz * 190.0);

            // Smooth steel-troweled concrete border & joint margins
            vec3 borderCol = vec3(0.34, 0.328, 0.308);
            borderCol *= mix(0.90, 1.08, pasteMacro);
            borderCol *= mix(0.95, 1.05, pasteMicro);

            // Subtle curved trowel sweep sheen on border
            float trowelSweep = fbm2(vec2(p.x * 16.0, p.z * 3.5));
            float borderRough = mix(0.46, 0.60, trowelSweep);

            // Recessed V-groove interior: noticeably darker & rougher tooled concrete
            borderCol = mix(borderCol, borderCol * 0.62, surf.grooveMask * 0.85);
            borderRough = mix(borderRough, 0.82, surf.grooveMask);

            // Brushed-back pale cement mortar bed between exposed pebbles
            vec3 mortarCol = vec3(0.27, 0.26, 0.242) * mix(0.85, 1.12, pasteMicro) * mix(0.92, 1.08, fineSand);
            float mortarRough = mix(0.82, 0.92, fineSand);

            // Exposed rounded river-gravel pebbles
            vec3 pebCol = pebbleBaseColor(surf.pebbleId, surf.pebbleSeed, p.xz);
            // Subtle cement dust halo right where the pebble emerges from the brushed mortar
            float dustHalo = smoothstep(0.78, 1.0, surf.pebbleR) * (1.0 - 0.70 * sealer);
            pebCol = mix(pebCol, mortarCol * 1.04, dustHalo * 0.32);

            float pebRough = mix(0.32, 0.46, hash12(vec2(surf.pebbleId * 37.0, surf.pebbleSeed * 19.0)));

            // Combine brushed mortar and pebbles inside exposed-aggregate panel
            vec3 aggCol = mix(mortarCol, pebCol, surf.pebbleMask);
            float aggRough = mix(mortarRough, pebRough, surf.pebbleMask);

            // Combine exposed-aggregate panel and smooth steel-troweled border on top face
            vec3 topCol = mix(borderCol, aggCol, surf.aggMask);
            float topRough = mix(borderRough, aggRough, surf.aggMask);

            // Vertical precast concrete side faces (cast-formwork matte concrete with tiny bugholes)
            float sideNoise = fbm2(vec2((p.x + p.z) * 14.0, p.y * 28.0));
            float bughole = smoothstep(0.84, 0.93, valueNoise3D(p * 64.0));
            vec3 sideCol = vec3(0.28, 0.27, 0.255) * mix(0.88, 1.10, sideNoise);
            sideCol *= (1.0 - 0.32 * bughole);
            float sideRough = mix(0.74, 0.88, sideNoise);

            albedo = mix(sideCol, topCol, topFace);
            roughness = mix(sideRough, topRough, topFace);

            // uOpen (0..1): Acrylic wet-look stone sealer (unmistakable wet darkening + glossy clearcoat)
            float sealerMask = sealer * topFace;
            if (sealerMask > 0.001) {
                float onPebble = surf.pebbleMask * surf.aggMask;
                float onMortar = (1.0 - surf.pebbleMask) * surf.aggMask;
                float onBorder = 1.0 - surf.aggMask;

                // Deep wet-stone optical darkening & rich chroma boost
                vec3 wetPebble = adjustSaturation(albedo, 1.0 + 0.55 * sealerMask) * (1.0 - 0.52 * sealerMask);
                vec3 wetMortar = albedo * (1.0 - 0.46 * sealerMask);
                vec3 wetBorder = albedo * (1.0 - 0.32 * sealerMask);

                albedo = wetPebble * onPebble + wetMortar * onMortar + wetBorder * onBorder;

                // High-gloss acrylic wet-look clearcoat
                float targetRough = mix(0.16, 0.07, onPebble) * (1.0 - onMortar) + 0.22 * onMortar;
                roughness = mix(roughness, targetRough, sealerMask);
                clearcoat = sealerMask * mix(0.58, 1.0, onPebble) * (1.0 - 0.35 * onMortar);
                clearcoatRough = mix(0.10, 0.038, onPebble);
                F0 = mix(vec3(0.04), vec3(0.068), sealerMask * onPebble);
            }

            // Force pure neutral gray albedo when uLightMode == 1 (clay/neutral grayscale inspection)
            if (uLightMode == 1) {
                albedo = vec3(0.45);
            }

            // Subtle micro-normal perturbation on mortar & border for tactile crispness
            if (topFace > 0.5) {
                float eps = 0.002;
                float h0 = valueNoise2D(p.xz * 150.0);
                float hx = valueNoise2D((p.xz + vec2(eps, 0.0)) * 150.0);
                float hz = valueNoise2D((p.xz + vec2(0.0, eps)) * 150.0);
                float microAmp = mix(0.012, 0.052, surf.aggMask * (1.0 - surf.pebbleMask));
                microAmp *= (1.0 - 0.65 * sealerMask);
                N = normalize(N + vec3((h0 - hx), 0.0, (h0 - hz)) * microAmp / eps * 0.004);
            }
        }

        // Zero-bug rule #3: hero-only soft shadow with bias p + N * 0.014
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 4.5, shadowK);
        float ao = calcAO(p, N);

        // Extra cavity darkening inside V-groove and deep pebble mortar crevices
        if (!isBench) {
            SurfaceInfo sCav = evalTopSurface(p.xz);
            float topMask = smoothstep(0.45, 0.85, N.y) * smoothstep(0.155, 0.182, p.y);
            float pebbleCrevice = sCav.aggMask * (1.0 - sCav.pebbleMask) * 0.34;
            ao *= (1.0 - topMask * (pebbleCrevice + sCav.grooveMask * 0.38));
        }

        // Direct PBR lighting
        vec3 Lo = vec3(0.0);
        Lo += evalDirectLight(N, V, keyDir, keyCol, albedo, roughness, F0, clearcoat, clearcoatRough) * shKey;
        Lo += evalDirectLight(N, V, fillDir, fillCol, albedo, roughness, F0, clearcoat, clearcoatRough) * mix(0.35, 1.0, ao);
        Lo += evalDirectLight(N, V, rimDir, rimCol, albedo, roughness, F0, clearcoat, clearcoatRough) * mix(0.28, 1.0, ao);

        // Indirect Studio IBL (diffuse irradiance + softbox/negative-fill specular reflection)
        vec3 R = reflect(-V, N);
        float NoV = max(dot(N, V), 0.001);
        vec3 Fenv = F_Schlick(NoV, F0);
        vec3 envDiff = sampleStudioEnv(N, uLightMode);
        vec3 envSpec = sampleStudioEnv(R, uLightMode);

        // Approximate roughness-blurred studio reflection
        vec3 specPref = mix(envSpec, envDiff, clamp(roughness * roughness * 0.85, 0.0, 0.92));
        vec3 kD = (1.0 - Fenv);
        vec3 indirect = (kD * albedo * envDiff * 0.22 + Fenv * specPref * (1.0 - roughness * 0.55) * 0.82) * ao;

        // Clearcoat IBL reflection for wet-look acrylic sealer
        if (clearcoat > 0.001) {
            vec3 cF = F_Schlick(NoV, vec3(0.065));
            vec3 cSpec = mix(envSpec, envDiff, clearcoatRough * 0.45);
            indirect = indirect * (1.0 - clearcoat * cF.x * 0.45) + clearcoat * cF * cSpec * 1.65 * ao;
        }

        col = Lo + indirect;

        // Smooth distance fade of the studio bench into the cyclorama backdrop
        if (isBench) {
            float distFade = smoothstep(2.4, 7.5, length(p.xz));
            col = mix(col, bgCol, distFade);
        }
    }

    // Exposure & ACES Filmic Tone Mapping
    float exposure = (uLightMode == 2) ? 1.04 : (uLightMode == 1 ? 0.86 : 0.98);
    col *= exposure;
    col = acesFilm(col);

    // Subtle studio vignette (gentle so edges never crush)
    vec2 vigUV = gl_FragCoord.xy / uResolution - 0.5;
    col *= 1.0 - 0.10 * dot(vigUV, vigUV);

    // Pure monochrome output when uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Linear to sRGB
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
