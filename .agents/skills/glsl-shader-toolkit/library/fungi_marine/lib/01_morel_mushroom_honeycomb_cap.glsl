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
// Morchella esculenta — Common / Yellow Morel Mushroom Botanical Study
// Standing upright on a studio bench with deep 3D Voronoi honeycomb ridges,
// velvety dark umber-brown spore pits, granular-furrowed hollow creamy stipe,
// and uOpen (0..1) clean vertical botanical cutaway revealing the continuous
// hollow interior chamber.
// ============================================================================

const float PI = 3.14159265359;

// --- Hashing & Procedural Noise ---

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

float noise3D(vec3 p) {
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
    for (int i = 0; i < 3; i++) {
        v += a * noise3D(p);
        p = p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

float fbm4(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * noise3D(p);
        p = p * 2.07 + vec3(13.7, 29.3, 19.1);
        a *= 0.5;
    }
    return v;
}

// Single-pass 3D Voronoi returning:
// x = approximate Euclidean distance to nearest cell border (0 on ridge crest)
// y = distance to nearest cell center
// z = cell ID hash in [0, 1]
vec3 voronoi3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    float d1 = 8.0;
    float d2 = 8.0;
    vec3 mr1 = vec3(0.0);
    vec3 mr2 = vec3(0.0);
    float id = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                // Keep jitter rich so honeycomb polygons are organic and irregular
                o = 0.14 + 0.72 * o;
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < d1) {
                    d2 = d1;
                    mr2 = mr1;
                    d1 = d;
                    mr1 = r;
                    id = o.x;
                } else if (d < d2) {
                    d2 = d;
                    mr2 = r;
                }
            }
        }
    }

    vec3 diff = mr2 - mr1;
    float diffLen = length(diff);
    float edge = (diffLen > 1e-5) ? dot(0.5 * (mr1 + mr2), diff / diffLen) : 0.0;
    return vec3(max(edge, 0.0), sqrt(d1), id);
}

// --- SDF Primitives & Smooth Booleans ---

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

// --- Specimen Coordinate Transform ---
// Gentle natural organic sway along the vertical axis
vec3 toSpecimenLocal(vec3 p) {
    float h = clamp(p.y / 2.42, 0.0, 1.0);
    float swayX = 0.042 * sin(h * 3.1 - 0.35) * smoothstep(0.0, 0.85, h);
    float swayZ = 0.024 * sin(h * 2.4 + 0.6) * smoothstep(0.0, 0.9, h);
    return vec3(p.x - swayX, p.y, p.z - swayZ);
}

// Cutaway plane parameters (clean vertical botanical section)
float evalCutPlane(vec3 p) {
    vec2 cutN = normalize(vec2(0.16, 0.987));
    float cutOffset = mix(0.86, -0.015, smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0)));
    return dot(p.xz, cutN) - cutOffset;
}

// Fast domain warp shared by SDF and shading (trig-only, zero noise3D overhead)
vec3 honeycombWarp(vec3 q) {
    return vec3(
        sin(q.y * 3.4 + q.z * 2.8) * 0.13 + cos(q.x * 2.3 - q.y * 2.1) * 0.07,
        cos(q.x * 3.1 - q.z * 2.9) * 0.11 + sin(q.z * 2.4 + q.y * 1.9) * 0.06,
        sin(q.y * 3.1 - q.x * 2.6) * 0.13 + cos(q.z * 2.2 + q.x * 2.5) * 0.07
    );
}

// Fast single-Voronoi honeycomb evaluation for SDF raymarching
// Returns: x = pitMask (0 on ridge crest, 1 deep in pit), y = raw edge
vec2 evalHoneycombSDF(vec3 q) {
    vec3 warp = honeycombWarp(q);
    vec3 vp = (q + warp) * vec3(4.55, 2.65, 4.55);
    vec3 v1 = voronoi3D(vp);
    float primaryPit = smoothstep(0.065, 0.34, v1.x);
    return vec2(primaryPit, v1.x);
}

// Full-detail honeycomb evaluation called ONCE per hit pixel during shading
// Returns: x = pitMask, y = secondary sub-rib, z = cell id
vec3 evalHoneycombShade(vec3 q) {
    vec3 warp = honeycombWarp(q);
    vec3 vp = (q + warp) * vec3(4.55, 2.65, 4.55);
    vec3 v1 = voronoi3D(vp);

    // Subtle secondary cross-ribs inside larger pits
    vec3 vp2 = (q + warp * 0.65) * vec3(8.6, 6.2, 8.6) + vec3(5.2, 1.7, 8.4);
    vec3 v2 = voronoi3D(vp2);

    float primaryPit = smoothstep(0.065, 0.34, v1.x);
    float subRib = (1.0 - smoothstep(0.0, 0.14, v2.x)) * smoothstep(0.18, 0.45, v1.x);

    return vec3(primaryPit, subRib, v1.z);
}

// Base smooth conical-ovate cap SDF (before honeycomb carving)
float mapCapBase(vec3 q) {
    vec3 cp = vec3(q.x, q.y - 1.56, q.z);
    float hy = mix(0.69, 0.86, smoothstep(-0.22, 0.24, cp.y));
    float coneTaper = mix(1.08, 0.60, smoothstep(-0.52, 0.84, cp.y));
    // Gentle botanical lobe asymmetry
    float ang = atan(q.z, q.x);
    float asym = 1.0 + 0.045 * sin(ang * 2.0 + 0.7) + 0.025 * cos(ang * 3.0 - q.y * 2.1);
    float rx = 0.575 * coneTaper * asym;

    vec3 ep = vec3(cp.x / rx, cp.y / hy, cp.z / rx);
    float d = (length(ep) - 1.0) * min(rx, hy);
    return d;
}

// Exterior stipe SDF with bulbous base, longitudinal flutes, and scurfy granules
float mapStipeOuter(vec3 q) {
    float r = length(q.xz);
    float ang = atan(q.z, q.x);

    // Height-dependent radius profile: bulbous base -> slender waist -> collar flare
    float t = clamp(q.y / 0.98, 0.0, 1.0);
    float baseBulb = 0.115 * exp(-pow((q.y - 0.14) / 0.20, 2.0));
    float waist = -0.022 * exp(-pow((q.y - 0.62) / 0.22, 2.0));
    float rad = 0.268 + baseBulb + waist;

    // Natural longitudinal furrows/folds stronger near the base
    float fluteAmp = mix(0.036, 0.012, smoothstep(0.05, 0.85, t));
    float flutes = fluteAmp * (
        0.55 * sin(ang * 6.0 + 0.4 + q.y * 1.1) +
        0.30 * sin(ang * 9.0 - 1.2 - q.y * 1.6) +
        0.15 * cos(ang * 13.0 + 0.8)
    );
    // Slight organic cross-section irregularity
    flutes += 0.015 * sin(ang * 2.0 - 0.5);

    // Fine bran-like scurfy granules on the stipe surface (tightly gated single noise)
    float granules = 0.0;
    if (abs(r - rad) < 0.08 && q.y < 1.10 && q.y > -0.05) {
        granules = (noise3D(q * 21.0) - 0.5) * 0.013;
    }

    float dCyl = r - (rad + flutes + granules);

    // Clamp top and bottom cleanly (base rests squarely on y = 0)
    float dTop = q.y - 1.06;
    float dBot = -q.y;

    // Smooth chamfer at the very bottom where stipe rests on the studio bench
    float dBase = length(max(vec2(dCyl, dBot + 0.025), 0.0)) + min(max(dCyl, dBot + 0.025), 0.0) - 0.025;
    return max(dBase, dTop);
}

// Continuous hollow interior cavity SDF (runs uninterrupted from stipe base to cap apex)
float mapHollowCavity(vec3 q) {
    float r = length(q.xz);
    float ang = atan(q.z, q.x);

    // Stipe interior chamber (starts at y = 0.07 above solid base floor)
    float stipeCavR = 0.145 + 0.045 * exp(-pow((q.y - 0.18) / 0.22, 2.0))
                      + 0.010 * sin(ang * 5.0 + q.y * 1.3);
    float dStipeCav = max(r - stipeCavR, max(0.075 - q.y, q.y - 1.05));

    // Cap interior chamber (inset safely behind the deepest honeycomb pits)
    vec3 cp = vec3(q.x, q.y - 1.54, q.z);
    float hy = mix(0.56, 0.67, smoothstep(-0.20, 0.25, cp.y));
    float coneTaper = mix(1.06, 0.58, smoothstep(-0.48, 0.72, cp.y));
    float rx = 0.365 * coneTaper;
    vec3 ep = vec3(cp.x / rx, cp.y / hy, cp.z / rx);
    float dCapCav = (length(ep) - 1.0) * min(rx, hy);

    float dCav = smin(dStipeCav, dCapCav, 0.14);

    // Subtle mealy/granular inner chamber wall relief (single noise, tightly gated)
    if (abs(dCav) < 0.05) {
        dCav += (noise3D(q * 16.0 + vec3(3.1, 7.4, 2.2)) - 0.5) * 0.012;
    }
    return dCav;
}

// Fast silhouette SDF without 3D Voronoi (used for far shadow steps & SSS thickness)
float mapHeroBase(vec3 p) {
    vec3 bc = p - vec3(0.0, 1.22, 0.0);
    float dBound = length(bc) - 1.44;
    if (dBound > 0.18) {
        return dBound;
    }

    vec3 q = toSpecimenLocal(p);
    float dCap = mapCapBase(q);
    float dStipe = mapStipeOuter(q);
    float dSolid = smin(dCap, dStipe, 0.055);

    if (uOpen > 0.001) {
        float dCav = mapHollowCavity(q);
        dSolid = max(dSolid, -dCav);
        float dCut = evalCutPlane(p);
        dSolid = max(dSolid, dCut);
    }

    return max(dSolid, -p.y);
}

// Complete hero specimen SDF (without studio bench)
float mapHero(vec3 p) {
    // Fast bounding sphere early-out for rays far from the specimen
    vec3 bc = p - vec3(0.0, 1.22, 0.0);
    float dBound = length(bc) - 1.44;
    if (dBound > 0.18) {
        return dBound;
    }

    vec3 q = toSpecimenLocal(p);

    // Cap exterior with tightly-gated single-Voronoi 3D honeycomb carving
    float dCap = mapCapBase(q);
    if (dCap < 0.125) {
        vec2 hc = evalHoneycombSDF(q);
        // Smoothly taper honeycomb depth near the bottom cap-stipe collar
        float collarMask = smoothstep(0.86, 1.02, q.y);
        float pitCarve = pow(hc.x, 0.88) * 0.112 * collarMask;
        float ridgeCrest = (1.0 - smoothstep(0.0, 0.14, hc.x)) * 0.016 * collarMask;

        dCap = (dCap + pitCarve - ridgeCrest) * 0.58;
    }

    float dStipe = mapStipeOuter(q);
    // Smooth botanical junction at the cap sinus / collar
    float dSolid = smin(dCap, dStipe, 0.055);

    // Gate hollow interior cavity & vertical cutaway behind uOpen > 0.001
    if (uOpen > 0.001) {
        float dCav = mapHollowCavity(q);
        dSolid = max(dSolid, -dCav);
        float dCut = evalCutPlane(p);
        dSolid = max(dSolid, dCut);
    }

    // Keep base cleanly resting on the bench plane y = 0
    return max(dSolid, -p.y);
}

// Full scene SDF (hero specimen + studio bench at y = 0)
float map(vec3 p) {
    return min(mapHero(p), p.y);
}

// Unit-weight tetrahedral normal (Zero-Bug Rule #1)
vec3 calcNormal(vec3 p) {
    const float e = 0.0018;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// Hero-only soft shadow (Zero-Bug Rule #3: clean k*h/t, no ph, step max(h, 0.02))
// Uses detailed Voronoi SDF only for very close self-shadowing (t < 0.09), base SDF farther out
float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float k, bool detailNear) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 30; i++) {
        vec3 sp = ro + rd * t;
        float h = (detailNear && t < 0.09) ? mapHero(sp) : mapHeroBase(sp);
        if (h < 0.0008) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.02);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// Multi-scale ambient occlusion (crucial for deep honeycomb spore pits & interior cavity)
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 4; i++) {
        float h = 0.020 + 0.062 * float(i) * float(i) * 0.42;
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.14, 1.0);
}

// Subsurface scattering thickness estimate along light direction (base SDF, zero Voronoi cost)
float calcSSS(vec3 p, vec3 lDir) {
    float d1 = mapHeroBase(p + lDir * 0.075);
    float d2 = mapHeroBase(p + lDir * 0.18);
    return clamp((d1 + d2 * 0.5) * 3.8 + 0.35, 0.0, 1.0);
}

// --- Studio Cyclorama Sky with Softboxes + Negative-Fill Flags ---
vec3 studioEnv(vec3 rd) {
    // Base smooth museum studio dome
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 bgBot = vec3(0.16, 0.155, 0.15);
    vec3 bgMid = vec3(0.27, 0.265, 0.258);
    vec3 bgTop = vec3(0.36, 0.355, 0.35);

    if (uLightMode == 1) {
        bgBot = vec3(0.16);
        bgMid = vec3(0.27);
        bgTop = vec3(0.36);
    } else if (uLightMode == 2) {
        bgBot = vec3(0.11, 0.11, 0.115);
        bgMid = vec3(0.19, 0.19, 0.195);
        bgTop = vec3(0.26, 0.26, 0.27);
    } else if (uLightMode == 3) {
        bgBot = vec3(0.13, 0.125, 0.12);
        bgMid = vec3(0.22, 0.21, 0.20);
        bgTop = vec3(0.30, 0.29, 0.28);
    }

    vec3 col = mix(bgBot, bgMid, smoothstep(0.32, 0.55, up));
    col = mix(col, bgTop, smoothstep(0.55, 0.95, up));

    // Overhead / upper-left key softbox
    vec3 keyBoxDir = normalize(vec3(-0.55, 0.72, 0.42));
    if (uLightMode == 2) keyBoxDir = normalize(vec3(-0.90, 0.26, 0.34));
    if (uLightMode == 3) keyBoxDir = normalize(vec3(0.18, 0.45, -0.87));
    float keyBox = smoothstep(0.74, 0.96, dot(rd, keyBoxDir));

    // Right fill softbox
    vec3 fillBoxDir = normalize(vec3(0.78, 0.38, 0.48));
    float fillBox = smoothstep(0.76, 0.96, dot(rd, fillBoxDir));

    // Overhead strip softbox
    float topStrip = smoothstep(0.84, 0.98, rd.y);

    // Negative-fill studio flags (absorb light from sides/low rear to sculpt 3D contrast)
    float negFlagL = smoothstep(0.72, 0.92, dot(rd, normalize(vec3(-0.92, 0.05, -0.38))));
    float negFlagR = smoothstep(0.74, 0.93, dot(rd, normalize(vec3(0.88, -0.05, -0.46))));

    vec3 keyTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.03, 0.99, 0.94);
    vec3 fillTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.92, 0.96, 1.03);

    col += keyBox * 0.95 * keyTint;
    col += fillBox * 0.34 * fillTint;
    col += topStrip * 0.28 * vec3(1.0);
    col *= (1.0 - 0.55 * negFlagL) * (1.0 - 0.48 * negFlagR);

    return col;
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

// --- Physically-Based Shading Helper ---
float ggxD(float ndh, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float denom = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / (PI * denom * denom + 1e-5);
}

float schlickG(float ndv, float ndl, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gv = ndv / (ndv * (1.0 - k) + k);
    float gl = ndl / (ndl * (1.0 - k) + k);
    return gv * gl;
}

vec3 evalLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, float f0, float shadow) {
    vec3 H = normalize(L + V);
    float ndl = max(dot(N, L), 0.0);
    float ndv = max(dot(N, V), 0.001);
    float ndh = max(dot(N, H), 0.0);
    float vdh = max(dot(V, H), 0.0);

    float D = ggxD(ndh, rough);
    float G = schlickG(ndv, ndl, rough);
    float F = f0 + (1.0 - f0) * pow(1.0 - vdh, 5.0);

    vec3 spec = vec3(D * G * F / (4.0 * ndv * ndl + 0.001));
    vec3 diff = (1.0 - F) * albedo / PI;
    return (diff + spec) * lightCol * ndl * shadow;
}

// --- Main Rendering ---
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup (0 = Hero full specimen, 1 = ~2.5x Macro honeycomb & cutaway detail)
    float orbit = sin(uTime * 0.25) * 0.22;
    vec3 target = vec3(0.0, 1.18, 0.0);
    float camDist = 6.15;
    float camElev = 1.62;
    float focal = 2.05;

    if (uCamMode == 1) {
        // ~2.5x macro focused on upper-mid honeycomb cap, deep spore pits & cutaway edge
        target = vec3(0.03, 1.48, 0.06);
        camDist = 2.48;
        camElev = 1.66;
        focal = 2.15;
    }

    float baseAz = 0.24 + orbit;
    vec3 ro = vec3(
        target.x + sin(baseAz) * camDist,
        camElev,
        target.z + cos(baseAz) * camDist
    );

    vec3 ww = normalize(target - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    // Raymarch scene
    float t = 0.0;
    float tMax = 26.0;
    bool hit = false;
    for (int i = 0; i < 92; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0009) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = studioEnv(rd);

    if (hit) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Zero-Bug Rule #2: exact bench vs hero classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 albedo = vec3(0.55);
        float rough = 0.65;
        float f0 = 0.035;
        float sssStrength = 0.0;
        vec3 sssTint = vec3(0.95, 0.68, 0.42);
        float velvetStrength = 0.0;

        if (isBench) {
            // Subtle matte museum stone / studio tabletop
            float grain = fbm3(vec3(p.xz * 2.8, 1.4));
            float radial = exp(-dot(p.xz, p.xz) * 0.045);
            albedo = mix(vec3(0.36, 0.355, 0.345), vec3(0.54, 0.525, 0.505), radial);
            albedo *= (0.95 + 0.10 * grain);
            rough = 0.76;
            f0 = 0.028;

            if (uLightMode == 1) {
                float g = dot(albedo, vec3(0.299, 0.587, 0.114));
                albedo = vec3(g);
            }
        } else {
            // Hero Morel specimen material classification
            vec3 q = toSpecimenLocal(p);
            float dCapRaw = mapCapBase(q);
            float dStipeRaw = mapStipeOuter(q);
            float dCut = (uOpen > 0.001) ? evalCutPlane(p) : -10.0;
            float dCav = (uOpen > 0.001) ? mapHollowCavity(q) : 10.0;

            bool isCutFace = (uOpen > 0.001) && (abs(dCut) < 0.0055);
            bool isInnerWall = (uOpen > 0.001) && (!isCutFace) && (abs(dCav) < 0.012);

            float fineNoise = fbm4(q * 18.0);
            float medNoise = fbm3(q * 5.5);

            if (isCutFace) {
                // Clean surgical botanical cross-section of fungal flesh
                float capZone = smoothstep(0.84, 1.04, q.y);
                vec3 stipeFlesh = vec3(0.84, 0.79, 0.70);
                vec3 capFlesh = vec3(0.79, 0.72, 0.60);
                albedo = mix(stipeFlesh, capFlesh, capZone);
                // Subtle darker cortex rim right near exterior cap pits
                float outerProximity = smoothstep(-0.045, 0.0, dCapRaw);
                albedo = mix(albedo, vec3(0.56, 0.43, 0.28), outerProximity * capZone * 0.45);
                albedo *= (0.94 + 0.12 * fineNoise);
                rough = 0.46;
                f0 = 0.042;
                sssStrength = 0.38;
            } else if (isInnerWall) {
                // Continuous hollow interior cavity lining (pale granular-flocculose cream)
                float capZone = smoothstep(0.82, 1.10, q.y);
                vec3 innerBase = mix(vec3(0.80, 0.75, 0.65), vec3(0.73, 0.66, 0.54), capZone);
                float granules = smoothstep(0.35, 0.78, fineNoise);
                albedo = innerBase * (0.90 + 0.16 * granules);
                rough = mix(0.62, 0.46, granules);
                f0 = 0.038;
                sssStrength = 0.32;
            } else {
                // Exterior specimen: blend smoothly between cap honeycomb and creamy stipe
                float capBlend = smoothstep(0.85, 1.02, q.y);
                // Also bias toward stipe where stipe SDF dominates under the overhanging collar
                capBlend *= smoothstep(-0.04, 0.04, dStipeRaw - dCapRaw + 0.05);

                // --- Stipe exterior (creamy white, granular-furrowed, ochre-tinted base) ---
                float ang = atan(q.z, q.x);
                float fluteGroove = 0.5 + 0.5 * sin(ang * 6.0 + 0.4 + q.y * 1.1);
                vec3 stipeCream = vec3(0.85, 0.80, 0.70);
                vec3 stipeGroove = vec3(0.71, 0.64, 0.53);
                vec3 stipeCol = mix(stipeGroove, stipeCream, smoothstep(0.15, 0.85, fluteGroove));
                // Subtle warm ochre/earth blush right at the base
                float baseTint = exp(-q.y * 5.5);
                stipeCol = mix(stipeCol, vec3(0.58, 0.46, 0.33), baseTint * 0.45);
                // Bran-like scurfy granules
                float scurf = smoothstep(0.45, 0.82, fbm4(q * 28.0));
                stipeCol = mix(stipeCol, vec3(0.91, 0.86, 0.77), scurf * 0.35);
                float stipeRough = mix(0.74, 0.64, scurf);

                // --- Cap exterior (honeycomb buff-tan ridge crests vs dark umber-brown spore pits) ---
                vec3 capCol = stipeCol;
                float capRough = stipeRough;
                float pitMask = 0.0;
                if (capBlend > 0.01) {
                    vec3 hc = evalHoneycombShade(q);
                    pitMask = hc.x;
                    float subRib = hc.y;
                    float cellVar = hc.z;

                    // Height gradient: slightly richer toasted honey-ochre toward apex
                    float hGrad = clamp((q.y - 0.88) / 1.54, 0.0, 1.0);
                    vec3 crestPale = mix(vec3(0.79, 0.69, 0.52), vec3(0.73, 0.59, 0.40), hGrad);
                    vec3 wallMid = mix(vec3(0.42, 0.28, 0.16), vec3(0.34, 0.21, 0.11), hGrad);
                    vec3 pitDeep = vec3(0.155, 0.095, 0.058) * (0.85 + 0.30 * cellVar);

                    capCol = mix(crestPale, wallMid, smoothstep(0.05, 0.46, pitMask));
                    capCol = mix(capCol, pitDeep, smoothstep(0.40, 0.92, pitMask));
                    // Highlight secondary cross-ribs slightly inside the pits
                    capCol = mix(capCol, wallMid * 1.18, subRib * 0.55);
                    // Organic botanical speckling & subtle ridge edge patina
                    capCol *= (0.88 + 0.24 * medNoise) * (0.94 + 0.12 * fineNoise);

                    capRough = mix(0.66, 0.86, pitMask);
                }

                albedo = mix(stipeCol, capCol, capBlend);
                rough = mix(stipeRough, capRough, capBlend);
                f0 = mix(0.036, 0.028, capBlend);
                sssStrength = mix(0.42, 0.22 * (1.0 - pitMask * 0.7), capBlend);
                velvetStrength = capBlend * (0.18 + 0.55 * pitMask);
            }

            // uLightMode == 1: Pure neutral grayscale clay study (zero saturation)
            if (uLightMode == 1) {
                albedo = vec3(0.50);
                sssStrength = 0.0;
                velvetStrength = 0.0;
                rough = 0.58;
            }
        }

        // --- Lighting Rig per uLightMode ---
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float envGain = 1.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir = normalize(vec3(-0.62, 0.72, 0.56));
            fillDir = normalize(vec3(0.76, 0.36, 0.48));
            rimDir = normalize(vec3(0.42, 0.64, -0.78));
            keyCol = vec3(2.55);
            fillCol = vec3(0.72);
            rimCol = vec3(0.95);
            envGain = 0.82;
        } else if (uLightMode == 2) {
            // Dramatic low-angle grazing / raking light to reveal honeycomb relief & stipe flutes
            keyDir = normalize(vec3(-0.92, 0.24, 0.30));
            fillDir = normalize(vec3(0.80, 0.42, 0.42));
            rimDir = normalize(vec3(0.55, 0.50, -0.68));
            keyCol = vec3(3.10, 2.88, 2.55);
            fillCol = vec3(0.45, 0.50, 0.58);
            rimCol = vec3(0.95, 0.90, 0.82);
            envGain = 0.68;
        } else if (uLightMode == 3) {
            // Backlit translucency & silhouette rim study
            keyDir = normalize(vec3(0.18, 0.46, -0.87));
            fillDir = normalize(vec3(-0.55, 0.52, 0.65));
            rimDir = normalize(vec3(-0.78, 0.45, -0.44));
            keyCol = vec3(3.25, 2.92, 2.40);
            fillCol = vec3(0.88, 0.92, 1.00);
            rimCol = vec3(1.45, 1.28, 1.02);
            envGain = 0.78;
        } else {
            // uLightMode == 0: Museum Hero Lighting
            keyDir = normalize(vec3(-0.60, 0.72, 0.58));
            fillDir = normalize(vec3(0.76, 0.36, 0.46));
            rimDir = normalize(vec3(0.44, 0.62, -0.78));
            keyCol = vec3(2.65, 2.54, 2.38);
            fillCol = vec3(0.68, 0.74, 0.84);
            rimCol = vec3(1.18, 1.12, 1.02);
            envGain = 0.88;
        }

        // Shadows & AO (Zero-Bug Rule #3: bias p + N * 0.014, tMin = 0.025)
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 0.025, 8.0, 14.0, !isBench);
        float shRim = calcSoftShadow(p + N * 0.014, rimDir, 0.025, 7.0, 10.0, false);
        float ao = calcAO(p, N);

        // Direct lighting
        vec3 Lo = vec3(0.0);
        Lo += evalLight(N, V, keyDir, keyCol, albedo, rough, f0, shKey);
        Lo += evalLight(N, V, fillDir, fillCol, albedo, rough, f0, 0.65 + 0.35 * ao);
        Lo += evalLight(N, V, rimDir, rimCol, albedo, rough, f0, shRim);

        // Ambient studio IBL (diffuse hemisphere + soft specular reflection)
        vec3 R = reflect(-V, N);
        vec3 envDiff = studioEnv(N) * 0.62 + studioEnv(normalize(N + vec3(0.0, 0.7, 0.0))) * 0.38;
        vec3 envSpec = studioEnv(R);
        float fres = f0 + (1.0 - f0) * pow(1.0 - max(dot(N, V), 0.0), 5.0);
        float specOcc = mix(ao, 1.0, 0.35);

        Lo += albedo * envDiff * ao * envGain * 0.78;
        Lo += envSpec * fres * (1.0 - rough * 0.78) * specOcc * envGain * 0.55;

        // Subtle warm bounce from the studio bench onto the underside of the cap & lower stipe
        if (!isBench) {
            float downMask = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0);
            float benchProx = exp(-p.y * 1.15);
            vec3 bounceTint = (uLightMode == 1) ? vec3(0.24) : vec3(0.26, 0.24, 0.21);
            Lo += albedo * bounceTint * downMask * (0.35 + 0.65 * benchProx) * ao;
        }

        // Subsurface scattering wrap on thin fungal walls & ridge edges
        if (!isBench && sssStrength > 0.001) {
            float backScatter = pow(clamp(dot(V, -keyDir + N * 0.35), 0.0, 1.0), 3.0);
            float wrap = max(0.0, (dot(N, keyDir) + 0.45) / 1.45);
            float thickness = calcSSS(p, keyDir);
            float sssBoost = (uLightMode == 3) ? 1.85 : 0.72;
            Lo += albedo * sssTint * keyCol * (backScatter * 0.55 + wrap * 0.16) * thickness * sssStrength * sssBoost * 0.38;
        }

        // Soft velvety hymenium sheen inside dark umber spore pits (keeps pits tactile & readable)
        if (!isBench && velvetStrength > 0.001) {
            float grazing = pow(1.0 - max(dot(N, V), 0.0), 2.8);
            vec3 velvetCol = vec3(0.32, 0.22, 0.14);
            Lo += velvetCol * grazing * velvetStrength * ao * 0.42;
        }

        // Gentle distance fade on the far studio bench into the cyclorama backdrop
        if (isBench) {
            float benchFade = smoothstep(5.5, 19.5, length(p.xz));
            Lo = mix(Lo, studioEnv(rd), benchFade);
        }

        col = Lo;
    }

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= vig;

    // ACES filmic tone mapping & sRGB gamma encoding
    col = acesToneMap(col * 1.08);
    col = pow(col, vec3(1.0 / 2.2));

    // Enforce strict pure grayscale in uLightMode == 1
    if (uLightMode == 1) {
        float luma = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(luma);
    }

    fragColor = vec4(col, 1.0);
}
