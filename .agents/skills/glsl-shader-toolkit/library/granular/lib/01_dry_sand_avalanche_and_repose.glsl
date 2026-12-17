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
const float TAN_34 = 0.6745085; // tan(34 deg) critical angle of repose for dry quartz sand

// -----------------------------------------------------------------------------
// Deterministic Hashes & Value Noise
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

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float vnoise2(vec2 p) {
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
        v += a * vnoise2(p);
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

// -----------------------------------------------------------------------------
// Sand Pile Heightfield & Avalanche Mechanics
// -----------------------------------------------------------------------------
struct SandFieldInfo {
    float height;
    float slipActivity;   // 0..1 active grain-slip tongue intensity
    float slumpFresh;     // 0..1 freshly exposed / slumped sand from uOpen
    float lobeLevee;      // raised rim along avalanche lobe flanks
    float flowPhase;      // downslope advection offset for grains
};

// Evaluates the conical pile height and physical avalanche features at xz
SandFieldInfo evalSandPile(vec2 xz) {
    SandFieldInfo info;
    info.slipActivity = 0.0;
    info.slumpFresh = 0.0;
    info.lobeLevee = 0.0;
    info.flowPhase = 0.0;

    float openVal = clamp(uOpen, 0.0, 1.0);
    float openEase = openVal * openVal * (3.0 - 2.0 * openVal);

    // Subtle organic asymmetry in base footprint and apex ridge
    vec2 ridgeA = vec2(-0.11, -0.03);
    vec2 ridgeB = vec2(0.11, 0.04);
    vec2 pa = xz - ridgeA;
    vec2 ba = ridgeB - ridgeA;
    float hSeg = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
    float dRidge = length(pa - ba * hSeg);

    // Polar coordinates around center
    float r = length(xz);
    float ang = atan(xz.x, xz.y); // 0 = front (+Z facing camera)

    // Base radius ~1.36 with gentle multi-lobe natural footprint modulation
    float baseR = 1.35
        + 0.045 * cos(ang * 2.0 - 0.6)
        + 0.030 * cos(ang * 3.0 + 1.1)
        + 0.022 * cos(ang * 5.0 - 0.4);

    // Sharp conical repose profile at 34 degrees, smoothly rounded only at tiny grain-scale crest
    // Peak height H = baseR * tan(34 deg) ~ 0.91
    float rEff = sqrt(dRidge * dRidge + 0.00055) - 0.02345;
    float coneH = (baseR - rEff) * TAN_34;

    // Subtle concave apron flare near the bench toe where rolling grains settle
    float toeFactor = smoothstep(0.68, 1.08, r / baseR);
    float apronFlare = 0.055 * pow(max(0.0, 1.0 - abs(r / baseR - 0.96) * 2.8), 2.0);
    coneH += apronFlare * toeFactor;

    // -------------------------------------------------------------------------
    // Static / Historic Gravity Slip-Face Avalanche Lobes (6 radial chutes)
    // -------------------------------------------------------------------------
    float rn = r / max(baseR, 0.001);
    float lobeRelief = 0.0;
    float leveeAccum = 0.0;

    for (int i = 0; i < 6; i++) {
        float fi = float(i);
        float cAng = -2.6 + fi * 1.0472 + 0.18 * sin(fi * 2.7);
        float dAng = atan(sin(ang - cAng), cos(ang - cAng));
        float width = 0.16 + 0.05 * hash11(fi + 3.1) + 0.09 * smoothstep(0.2, 0.95, rn);
        float crossProfile = exp(-(dAng * dAng) / (2.0 * width * width));

        // Upper slope: shallow concave evacuation chute; lower slope: convex depositional lobe
        float chuteCut = -0.022 * crossProfile * smoothstep(0.08, 0.25, rn) * (1.0 - smoothstep(0.45, 0.72, rn));
        float snoutEnd = 0.78 + 0.16 * hash11(fi + 11.4);
        float lobeBody = 0.034 * crossProfile * smoothstep(0.32, 0.62, rn) * (1.0 - smoothstep(snoutEnd - 0.08, snoutEnd + 0.05, rn));

        // Crisp raised levees along lobe flanks
        float flank = exp(-pow((abs(dAng) - width * 0.92) / (width * 0.34), 2.0));
        float levee = 0.011 * flank * smoothstep(0.22, 0.55, rn) * (1.0 - smoothstep(snoutEnd - 0.05, snoutEnd + 0.04, rn));

        lobeRelief += chuteCut + lobeBody + levee;
        leveeAccum += levee * 30.0;
    }

    // -------------------------------------------------------------------------
    // Animated Subtle Grain-Slip Tongues (uTime)
    // -------------------------------------------------------------------------
    float slipRelief = 0.0;
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        float sAng = -0.58 + fi * 0.62;
        float dAng = atan(sin(ang - sAng), cos(ang - sAng));
        float cycle = fract(uTime * (0.11 + 0.025 * fi) + fi * 0.37);
        float headR = mix(0.16, 0.96, cycle);
        float tailR = max(0.08, headR - 0.36);

        float w = 0.075 + 0.04 * smoothstep(0.15, 0.9, rn);
        float angMask = exp(-(dAng * dAng) / (2.0 * w * w));
        float radMask = smoothstep(tailR, tailR + 0.12, rn) * (1.0 - smoothstep(headR - 0.05, headR + 0.03, rn));
        float snoutBump = exp(-pow((rn - (headR - 0.03)) / 0.045, 2.0));

        float tongue = angMask * (radMask * 0.011 + snoutBump * 0.008) * sin(cycle * PI);
        // Fine downslope flow striations inside the slipping tongue
        float stria = sin(dAng * 55.0 + fbm2(xz * 8.0) * 2.5) * 0.0022 * angMask * radMask;

        slipRelief += tongue + stria;
        info.slipActivity = max(info.slipActivity, angMask * radMask * sin(cycle * PI));
        info.flowPhase += angMask * radMask * cycle * 0.55;
    }

    // -------------------------------------------------------------------------
    // Dramatic Fresh Avalanche Slump on Front Slope (uOpen 0..1)
    // -------------------------------------------------------------------------
    float slumpRelief = 0.0;
    if (openVal > 0.001) {
        float slumpAng = 0.10; // front-facing slope, slightly right of center
        float dAng = atan(sin(ang - slumpAng), cos(ang - slumpAng));
        float slumpW = mix(0.18, 0.34, smoothstep(0.10, 1.05, rn));

        // Crescentic headscarp fracture just below crest
        float scarpR = 0.15 + 0.12 * (dAng / slumpW) * (dAng / slumpW);
        float inChute = exp(-pow(dAng / slumpW, 4.0));
        float scarpMask = smoothstep(scarpR - 0.03, scarpR + 0.06, rn) * (1.0 - smoothstep(0.48, 0.78, rn));

        // Deep concave evacuation scar on upper-mid front face
        float scarDepth = -0.145 * openEase * inChute * scarpMask;

        // Displaced avalanche mass surges downslope and extends apron onto bench
        float surgeFront = mix(0.45, 1.18, openEase);
        float surgeTail = mix(0.28, 0.54, openEase);
        float lobeLong = smoothstep(surgeTail, surgeTail + 0.16, rn) * (1.0 - smoothstep(surgeFront - 0.11, surgeFront + 0.04, rn));
        float lobeWidth = mix(0.22, 0.42, smoothstep(0.45, 1.15, rn));
        float lobeLat = exp(-pow(dAng / lobeWidth, 4.0));

        // Thick rounded avalanche snout + transverse compression wrinkles
        float snoutArch = 0.115 * openEase * lobeLat * lobeLong;
        float wrinkles = 0.011 * openEase * lobeLat * lobeLong * sin((rn - surgeFront) * 48.0 + dAng * 4.0);

        // Dramatic lateral shear levees framing the avalanche channel
        float shearSide = exp(-pow((abs(dAng) - slumpW * 0.96) / 0.075, 2.0));
        float shearLevee = 0.032 * openEase * shearSide * smoothstep(0.18, 0.35, rn) * (1.0 - smoothstep(surgeFront - 0.05, surgeFront + 0.05, rn));

        // Slight crest notch where the headscarp bites into the apex
        float crestBite = -0.028 * openEase * exp(-pow(dAng / 0.24, 2.0)) * (1.0 - smoothstep(0.0, 0.24, rn));

        slumpRelief = scarDepth + snoutArch + wrinkles + shearLevee + crestBite;

        // Fresh sand mask & flow advection
        float freshMask = max(inChute * scarpMask, lobeLat * lobeLong);
        info.slumpFresh = clamp(freshMask * openEase * 1.35, 0.0, 1.0);
        info.flowPhase += freshMask * openEase * 1.25;
        leveeAccum += shearLevee * 28.0;
    }

    // Fine wind/gravity micro-ripples & natural granular relief
    float microRipple = (fbm2(vec2(ang * 5.5, r * 11.0)) - 0.5) * 0.014 * smoothstep(0.05, 0.35, rn);
    float fineGrainBump = (vnoise2(xz * 68.0) - 0.5) * 0.0038;

    float h = coneH + lobeRelief + slipRelief + slumpRelief + microRipple + fineGrainBump;

    // Smoothly clamp height near bench with a tiny natural contact meniscus
    info.height = h;
    info.lobeLevee = clamp(leveeAccum, 0.0, 1.0);
    return info;
}

// -----------------------------------------------------------------------------
// Scattered Stray Grains Around the Apron (Exact 3x3 Voronoi Ellipsoids)
// -----------------------------------------------------------------------------
float mapStrayGrains(vec3 p) {
    float r = length(p.xz);
    // Bounding shell: stray grains live around the apron (r in 1.05..2.35) and close to bench
    if (p.y > 0.08 || r < 1.02 || r > 2.38) {
        return max(p.y - 0.05, max(1.02 - r, r - 2.38)) + 0.025;
    }

    float openVal = clamp(uOpen, 0.0, 1.0);
    float ang = atan(p.x, p.z);
    float frontBoost = smoothstep(0.55, 0.0, abs(ang - 0.10)) * openVal * 0.35;

    // Density falls off smoothly with distance from apron edge
    float density = smoothstep(2.25, 1.22, r - frontBoost);

    float cellScale = 14.5;
    vec2 g = p.xz * cellScale;
    vec2 id = floor(g);
    vec2 f = fract(g);

    float dMin = 1e5;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 nb = vec2(float(x), float(y));
            vec2 cid = id + nb;
            vec2 rnd = hash22(cid);
            float hExist = hash12(cid + 41.7);

            // Probabilistic occupancy based on distance from apron
            if (hExist < density * 0.72) {
                vec2 center = nb + 0.18 + 0.64 * rnd;
                vec2 diffXZ = (f - center) / cellScale;

                // Grain radius: 0.0045 to 0.0135 (slightly larger pebbles mixed with fine grains)
                float sizeRnd = hash12(cid + 93.2);
                float rad = mix(0.0048, 0.0135, sizeRnd * sizeRnd);
                float flatY = mix(0.68, 0.92, hash12(cid + 17.9));

                vec3 q = vec3(diffXZ.x, (p.y - rad * flatY * 0.88) / flatY, diffXZ.y);
                float dGrain = (length(q) - rad) * flatY;
                dMin = min(dMin, dGrain);
            }
        }
    }
    return dMin;
}

// -----------------------------------------------------------------------------
// Hero & Scene SDFs
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    // Fast outer bounding sphere for empty-space skipping
    float dBound = length(p - vec3(0.0, 0.35, 0.0)) - 2.55;
    if (dBound > 0.25) return dBound;

    SandFieldInfo s = evalSandPile(p.xz);
    // Conservative Lipschitz factor for 34 deg cone + avalanche scar relief
    float dPile = (p.y - s.height) * 0.56;

    // Combine with discrete stray grains resting on the bench around the apron
    float dStray = mapStrayGrains(p);
    return min(dPile, dStray);
}

float map(vec3 p) {
    return min(mapHero(p), p.y);
}

// Rule (1): Tetrahedral normal with unit weights
vec3 calcNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * eps) +
        k.yyx * map(p + k.yyx * eps) +
        k.yxy * map(p + k.yxy * eps) +
        k.xxx * map(p + k.xxx * eps)
    );
}

// Rule (3): Clean soft shadow over hero-only SDF (no ph formula)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.055 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.6 * occ, 0.12, 1.0);
}

// -----------------------------------------------------------------------------
// 3D Voronoi Granular Microstructure (Quartz Grains + Mica Micro-Facets)
// -----------------------------------------------------------------------------
struct GrainSample {
    float distCenter;   // distance to nearest grain center
    float edgeDist;     // distance to inter-grain crevice
    vec3 grainDir;      // vector from grain center to sample point (for domed normal)
    vec3 cellId;        // deterministic ID of this sand grain
};

GrainSample evalVoronoi3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);

    float md = 8.0;
    float md2 = 8.0;
    vec3 mr = vec3(0.0);
    vec3 mid = vec3(0.0);

    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 g = vec3(float(x), float(y), float(z));
                vec3 o = hash33(i + g);
                vec3 r = g + (0.15 + 0.70 * o) - f;
                float d = dot(r, r);
                if (d < md) {
                    md2 = md;
                    md = d;
                    mr = r;
                    mid = i + g;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }

    GrainSample gs;
    gs.distCenter = sqrt(md);
    gs.edgeDist = sqrt(md2) - sqrt(md);
    gs.grainDir = normalize(-mr + vec3(1e-5));
    gs.cellId = mid;
    return gs;
}

// -----------------------------------------------------------------------------
// Studio Sky: Softboxes + Negative-Fill Flags + Cyclorama
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int mode) {
    float y = clamp(rd.y, -1.0, 1.0);
    // Clean neutral-warm studio cyclorama dome
    vec3 zenith = vec3(0.24, 0.25, 0.27);
    vec3 horizon = vec3(0.42, 0.41, 0.39);
    vec3 floorBounce = vec3(0.14, 0.13, 0.12);

    if (mode == 1) {
        zenith = vec3(0.25);
        horizon = vec3(0.42);
        floorBounce = vec3(0.14);
    } else if (mode == 2) {
        zenith = vec3(0.13, 0.14, 0.16);
        horizon = vec3(0.26, 0.25, 0.24);
        floorBounce = vec3(0.08, 0.08, 0.08);
    } else if (mode == 3) {
        zenith = vec3(0.16, 0.17, 0.20);
        horizon = vec3(0.32, 0.31, 0.30);
        floorBounce = vec3(0.10, 0.10, 0.10);
    }

    vec3 col = y >= 0.0
        ? mix(horizon, zenith, pow(y, 0.55))
        : mix(horizon, floorBounce, pow(-y, 0.65));

    // Rectangular softbox helper
    // Key softbox
    vec3 keyDir = normalize(vec3(-0.72, 0.78, 0.56));
    vec3 keyCol = vec3(1.55, 1.44, 1.28);
    vec3 fillDir = normalize(vec3(0.82, 0.48, 0.42));
    vec3 fillCol = vec3(0.68, 0.74, 0.84);
    vec3 rimDir = normalize(vec3(0.28, 0.52, -0.82));
    vec3 rimCol = vec3(0.85, 0.88, 0.94);

    if (mode == 1) {
        keyCol = vec3(1.45);
        fillCol = vec3(0.72);
        rimCol = vec3(0.80);
    } else if (mode == 2) {
        // Grazing raking softbox
        keyDir = normalize(vec3(-0.94, 0.25, 0.24));
        keyCol = vec3(1.90, 1.72, 1.45);
        fillDir = normalize(vec3(0.75, 0.42, 0.52));
        fillCol = vec3(0.36, 0.40, 0.48);
        rimCol = vec3(0.45, 0.48, 0.52);
    } else if (mode == 3) {
        // Backlit studio rig
        keyDir = normalize(vec3(0.12, 0.54, -0.83));
        keyCol = vec3(2.15, 2.02, 1.82);
        fillDir = normalize(vec3(-0.55, 0.55, 0.72));
        fillCol = vec3(0.54, 0.56, 0.60);
        rimDir = normalize(vec3(-0.65, 0.38, -0.68));
        rimCol = vec3(1.10, 1.05, 0.98);
    }

    float keyBox = smoothstep(0.80, 0.96, dot(rd, keyDir));
    float fillBox = smoothstep(0.72, 0.94, dot(rd, fillDir));
    float rimBox = smoothstep(0.82, 0.97, dot(rd, rimDir));
    float topStrip = smoothstep(0.88, 0.98, rd.y);

    col += keyCol * keyBox * 1.15;
    col += fillCol * fillBox * 0.70;
    col += rimCol * rimBox * 0.85;
    col += vec3(0.42) * topStrip;

    // Negative-fill flags (matte black studio absorption cards for crisp form contrast)
    vec3 negDir1 = normalize(vec3(0.88, 0.14, -0.45));
    vec3 negDir2 = normalize(vec3(-0.82, 0.12, -0.56));
    float negFlag1 = smoothstep(0.76, 0.92, dot(rd, negDir1));
    float negFlag2 = smoothstep(0.80, 0.94, dot(rd, negDir2));
    col *= (1.0 - 0.62 * negFlag1) * (1.0 - 0.48 * negFlag2);

    return col;
}

// -----------------------------------------------------------------------------
// Shading Utilities (Oren-Nayar Granular Diffuse + GGX Micro-Facet Glints)
// -----------------------------------------------------------------------------
float orenNayarDiffuse(vec3 N, vec3 V, vec3 L, float roughness) {
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.0);
    float s2 = roughness * roughness;
    float A = 1.0 - 0.5 * (s2 / (s2 + 0.33));
    float B = 0.45 * (s2 / (s2 + 0.09));
    vec3 Lperp = L - N * NdotL;
    vec3 Vperp = V - N * NdotV;
    float cosPhi = dot(Lperp, Vperp) / max(length(Lperp) * length(Vperp), 1e-4);
    float sinAlpha = sqrt(max(0.0, 1.0 - min(NdotL, NdotV) * min(NdotL, NdotV)));
    float tanBeta = sqrt(max(0.0, 1.0 - max(NdotL, NdotV) * max(NdotL, NdotV))) / max(max(NdotL, NdotV), 0.05);
    return NdotL * (A + B * max(0.0, cosPhi) * sinAlpha * tanBeta);
}

float ggxD(float NdotH, float alpha) {
    float a2 = alpha * alpha;
    float d = (NdotH * NdotH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float fresnelSchlick(float cosTheta, float F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 acesToneMap(vec3 x) {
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
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera rig: 0 = hero full pile, 1 = ~2.5x macro on crest & slip-face lobe
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.30, 0.88, 1.32);
        ta = vec3(0.04, 0.44, 0.24);
        fl = 2.65;
    } else {
        ro = vec3(0.35, 1.95, 4.45);
        ta = vec3(0.0, 0.28, 0.0);
        fl = 1.95;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045 * (1.0 + t * 0.45)) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col = evalStudioEnv(rd, uLightMode);
    // Subtle studio backdrop vignette / cyclorama sweep
    float bgGrad = smoothstep(-0.35, 0.55, rd.y);
    col = mix(col * 0.78, col, bgGrad);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule (2): Bench test
        bool isBench = (p.y <= dHero + 0.001);

        float normEps = mix(0.0012, 0.0028, clamp(t / 5.0, 0.0, 1.0));
        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p, normEps);
        vec3 V = -rd;

        // Lighting directions & colors per uLightMode
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float shadowSoftK = 14.0;

        if (uLightMode == 1) {
            keyDir = normalize(vec3(-0.72, 0.78, 0.56));
            fillDir = normalize(vec3(0.82, 0.48, 0.42));
            rimDir = normalize(vec3(0.28, 0.52, -0.82));
            keyCol = vec3(2.25);
            fillCol = vec3(0.58);
            rimCol = vec3(0.45);
        } else if (uLightMode == 2) {
            // Grazing raking light
            keyDir = normalize(vec3(-0.94, 0.25, 0.24));
            fillDir = normalize(vec3(0.75, 0.42, 0.52));
            rimDir = normalize(vec3(0.22, 0.45, -0.86));
            keyCol = vec3(3.10, 2.72, 2.25);
            fillCol = vec3(0.32, 0.36, 0.44);
            rimCol = vec3(0.42, 0.44, 0.48);
            shadowSoftK = 20.0;
        } else if (uLightMode == 3) {
            // Backlit rim light
            keyDir = normalize(vec3(0.12, 0.54, -0.83));
            fillDir = normalize(vec3(-0.55, 0.55, 0.72));
            rimDir = normalize(vec3(-0.65, 0.38, -0.68));
            keyCol = vec3(3.15, 2.90, 2.55);
            fillCol = vec3(0.62, 0.64, 0.68);
            rimCol = vec3(0.95, 0.90, 0.82);
            shadowSoftK = 12.0;
        } else {
            // Mode 0: Hero museum lighting
            keyDir = normalize(vec3(-0.72, 0.78, 0.56));
            fillDir = normalize(vec3(0.82, 0.48, 0.42));
            rimDir = normalize(vec3(0.28, 0.52, -0.82));
            keyCol = vec3(2.45, 2.24, 1.96);
            fillCol = vec3(0.56, 0.62, 0.72);
            rimCol = vec3(0.62, 0.65, 0.70);
        }

        // Rule (3): Soft shadow with bias p + N * 0.014, tMin = 0.025, step max(h, 0.015)
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 5.0, shadowSoftK);
        float ao = calcAO(p, N);

        // Pixel world-space footprint for fwidth-filtered glints & detail
        float pixFoot = max(length(fwidth(p)), 0.0006);

        if (isBench) {
            // Studio dark-slate limestone bench with subtle sand-dust veil near apron
            float r = length(p.xz);
            float stoneTex = fbm2(p.xz * 6.5) * 0.5 + fbm2(p.xz * 24.0) * 0.5;
            float microPore = vnoise2(p.xz * 95.0);

            vec3 benchAlbedo = mix(vec3(0.16, 0.155, 0.15), vec3(0.22, 0.215, 0.205), stoneTex);
            benchAlbedo *= 0.94 + 0.12 * microPore;

            // Fine quartz dust apron settling onto bench around the sand pile
            float openVal = clamp(uOpen, 0.0, 1.0);
            float ang = atan(p.x, p.z);
            float frontSurge = smoothstep(0.60, 0.0, abs(ang - 0.10)) * openVal * 0.38;
            float dustMask = smoothstep(1.98 + frontSurge, 1.24, r);
            dustMask *= smoothstep(0.28, 0.78, fbm2(p.xz * 5.2 + vec2(3.1, 7.4)));
            vec3 dustCol = vec3(0.58, 0.48, 0.36);

            if (uLightMode == 1) {
                benchAlbedo = vec3(mix(0.18, 0.23, stoneTex));
                dustCol = vec3(0.50);
            }

            vec3 albedo = mix(benchAlbedo, dustCol, dustMask * 0.52);

            // Subtle bench normal perturbation
            vec3 bN = normalize(vec3(
                (vnoise2(p.xz * 42.0 + vec2(0.1, 0.0)) - vnoise2(p.xz * 42.0 - vec2(0.1, 0.0))) * 0.06,
                1.0,
                (vnoise2(p.xz * 42.0 + vec2(0.0, 0.1)) - vnoise2(p.xz * 42.0 - vec2(0.0, 0.1))) * 0.06
            ));

            float diffKey = max(dot(bN, keyDir), 0.0) * shKey;
            float diffFill = max(dot(bN, fillDir), 0.0);
            float diffRim = max(dot(bN, rimDir), 0.0);

            vec3 Hkey = normalize(keyDir + V);
            float benchRough = mix(0.58, 0.85, dustMask);
            float specKey = ggxD(max(dot(bN, Hkey), 0.0), benchRough) * fresnelSchlick(max(dot(Hkey, V), 0.0), 0.04) * 0.22 * shKey;

            vec3 envDiff = evalStudioEnv(bN, uLightMode) * 0.42 * ao;
            vec3 envSpec = evalStudioEnv(reflect(-V, bN), uLightMode) * fresnelSchlick(max(dot(bN, V), 0.0), 0.035) * (1.0 - benchRough) * 0.35 * ao;

            col = albedo * (keyCol * diffKey / PI + fillCol * diffFill / PI * 0.55 + rimCol * diffRim / PI * 0.4 + envDiff);
            col += keyCol * specKey + envSpec;

            // Gentle studio cyclorama distance fade on bench
            float fade = smoothstep(3.6, 8.8, r);
            vec3 bgCol = evalStudioEnv(vec3(rd.x, max(rd.y, 0.02), rd.z), uLightMode) * 0.65;
            col = mix(col, bgCol, fade);
        } else {
            // -----------------------------------------------------------------
            // Dry Quartz / Desert Sand Material
            // -----------------------------------------------------------------
            SandFieldInfo sInfo = evalSandPile(p.xz);

            // Downslope advection for slipping grains
            vec2 radialDir = normalize(p.xz + vec2(1e-5));
            vec3 advP = p;
            advP.xz -= radialDir * sInfo.flowPhase * 0.28;
            advP.y += sInfo.flowPhase * 0.18;

            // Primary quartz grains (~13mm visual scale at hero, crisp in 2.5x macro)
            float grainFreq = 86.0;
            GrainSample g1 = evalVoronoi3D(advP * grainFreq);
            vec3 h1 = hash33(g1.cellId);

            // Secondary finer interstitial quartz silt
            GrainSample g2 = evalVoronoi3D(advP * 195.0 + vec3(13.7));

            // Fade micro-normal strength smoothly with pixel footprint to prevent aliasing
            float detailFade = 1.0 - smoothstep(0.004, 0.026, pixFoot);

            // Perturbed grain normal (domed grain caps + fine silt)
            vec3 gN = normalize(N + g1.grainDir * (0.48 * detailFade) + g2.grainDir * (0.18 * detailFade));

            // Mineral grain color distribution (realistic dry quartz/desert sand)
            vec3 sandCol;
            float mineral = h1.x;
            if (mineral < 0.045) {
                // Dark basalt / magnetite accessory speck
                sandCol = mix(vec3(0.14, 0.11, 0.09), vec3(0.24, 0.20, 0.17), h1.y);
            } else if (mineral < 0.14) {
                // Iron-oxide coated warm amber/ochre quartz
                sandCol = mix(vec3(0.56, 0.34, 0.19), vec3(0.68, 0.45, 0.26), h1.y);
            } else if (mineral < 0.28) {
                // Milky / pale frosted silica quartz
                sandCol = mix(vec3(0.76, 0.68, 0.56), vec3(0.86, 0.79, 0.68), h1.y);
            } else {
                // Primary warm honey-buff quartz sand
                sandCol = mix(vec3(0.62, 0.48, 0.33), vec3(0.76, 0.61, 0.43), h1.y);
            }

            // Macro tone variation: subtle sorting along avalanche chutes & levees
            float macroVar = fbm2(p.xz * 3.8 + vec2(2.4, -1.7));
            sandCol *= mix(0.90, 1.08, macroVar);

            // Freshly slumped sand (uOpen) exposes slightly cleaner, warmer underlying grains
            sandCol = mix(sandCol, sandCol * vec3(1.06, 1.01, 0.94), sInfo.slumpFresh * 0.55);
            // Active grain-slip tongues catch slightly brighter wind-sorted sheen
            sandCol *= 1.0 + 0.06 * sInfo.slipActivity;

            // Inter-grain crevice ambient occlusion
            float grainCrevice = smoothstep(0.0, 0.22, g1.edgeDist);
            float grainAO = mix(1.0, mix(0.52, 1.04, grainCrevice), detailFade);

            if (uLightMode == 1) {
                // Neutral clay/grayscale form study albedo
                sandCol = vec3(mix(0.46, 0.62, h1.y));
            }

            // Oren-Nayar rough granular diffuse
            float diffKey = orenNayarDiffuse(gN, V, keyDir, 0.78) * shKey;
            float diffFill = orenNayarDiffuse(gN, V, fillDir, 0.78);
            float diffRim = orenNayarDiffuse(gN, V, rimDir, 0.78);

            // Warm inter-grain multiple-scattering bounce (fills shadow crevices softly)
            float wrapKey = max(0.0, (dot(N, keyDir) + 0.45) / 1.45);
            vec3 multiBounceTint = (uLightMode == 1) ? vec3(0.52) : vec3(0.74, 0.48, 0.26);
            vec3 multiScatter = multiBounceTint * sandCol * (0.24 * wrapKey * (0.35 + 0.65 * shKey) + 0.14 * ao);

            // Broad frosted-quartz sheen specular
            vec3 Hkey = normalize(keyDir + V);
            float broadSpec = ggxD(max(dot(gN, Hkey), 0.0), 0.48) * fresnelSchlick(max(dot(Hkey, V), 0.0), 0.045) * 0.28 * shKey;

            // -----------------------------------------------------------------
            // Discrete Sparkling Quartz & Mica Micro-Facet Glints (fwidth-filtered)
            // -----------------------------------------------------------------
            vec3 glintAccum = vec3(0.0);
            // Random crystal cleavage facet orientation per grain cell
            vec3 randTilt = normalize(h1 * 2.0 - 1.0);
            vec3 facetN = normalize(N + randTilt * 0.62);

            // Probability of a strong flat mica/quartz cleavage face on this grain
            float isMica = smoothstep(0.62, 0.97, h1.z);
            float glintRough = mix(0.085, 0.032, isMica);
            // fwidth anti-aliasing filter: widen roughness slightly as pixel footprint exceeds grain size
            float grainWorldSize = 1.0 / grainFreq;
            float aaRatio = clamp(pixFoot / grainWorldSize, 0.0, 2.5);
            float effRough = sqrt(glintRough * glintRough + aaRatio * aaRatio * 0.018);
            float aaEnergy = 1.0 / (1.0 + aaRatio * 0.85);

            // Key-light crystal glint
            float fNdotH_k = max(dot(facetN, Hkey), 0.0);
            float glintK = ggxD(fNdotH_k, effRough) * 0.018 * (0.35 + 2.4 * isMica) * aaEnergy * shKey;
            // Secondary glint from rim/back light (especially dramatic in backlit & grazing modes)
            vec3 Hrim = normalize(rimDir + V);
            float fNdotH_r = max(dot(facetN, Hrim), 0.0);
            float glintR = ggxD(fNdotH_r, effRough) * 0.012 * (0.35 + 2.2 * isMica) * aaEnergy;

            // Subtle chromatic quartz dispersion hint on brightest glints (disabled in mode 1)
            vec3 glintTint = (uLightMode == 1)
                ? vec3(1.0)
                : mix(vec3(1.0, 0.95, 0.86), vec3(0.95, 0.98, 1.05), h1.y);

            glintAccum = glintTint * (keyCol * min(glintK, 1.55) + rimCol * min(glintR, 1.15));

            // Backlit translucent quartz edge glow (crest ridge & stray grains)
            vec3 backGlow = vec3(0.0);
            if (uLightMode == 3) {
                float rimFres = pow(1.0 - max(dot(N, V), 0.0), 3.0);
                float backAlign = pow(max(dot(-V, keyDir), 0.0), 2.5);
                backGlow = vec3(1.0, 0.82, 0.58) * sandCol * (rimFres * 0.85 + backAlign * 0.45) * (0.35 + 0.65 * shKey);
            }

            // Studio environment diffuse & subtle grazing Fresnel reflection
            vec3 envDiff = evalStudioEnv(N, uLightMode) * 0.36 * ao * grainAO;
            float rimSpec = fresnelSchlick(max(dot(N, V), 0.0), 0.04) * 0.16;
            vec3 envSpec = evalStudioEnv(reflect(-V, gN), uLightMode) * rimSpec * ao;

            col = sandCol * grainAO * (
                keyCol * diffKey / PI +
                fillCol * diffFill / PI * 0.58 +
                rimCol * diffRim / PI * 0.42 +
                envDiff
            );
            col += multiScatter + keyCol * broadSpec + glintAccum + envSpec + backGlow;
        }
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero luminance 15..235)
    col *= 0.96;
    col = acesToneMap(col);

    // Subtle photographic vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // Linear to sRGB
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    // Mode 1: pure neutral grayscale output
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    fragColor = vec4(col, 1.0);
}
