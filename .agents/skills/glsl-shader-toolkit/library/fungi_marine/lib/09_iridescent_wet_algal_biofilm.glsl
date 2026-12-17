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
// Constants & Hash / Noise Utilities
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float TAU = 6.28318530718;

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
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

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.80,  0.60,  0.00,
        -0.60,  0.80,  0.00,
         0.00,  0.00,  1.00
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = rot * p * 2.03 + vec3(13.7, 7.3, 19.1);
        a *= 0.5;
    }
    return v;
}

float fbm3Hi(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 rot = mat3(
         0.80,  0.00,  0.60,
         0.00,  1.00,  0.00,
        -0.60,  0.00,  0.80
    );
    for (int i = 0; i < 5; i++) {
        v += a * noise3(p);
        p = rot * p * 2.11 + vec3(5.2, 11.4, 3.7);
        a *= 0.5;
    }
    return v;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Biofilm Distribution & Hydrogel Field
// -----------------------------------------------------------------------------
float getOpen() {
    return clamp(uOpen, 0.0, 1.0);
}

// Returns biofilm coverage (0..1) and local mucus thickness factor
vec2 evalBiofilmField(vec3 p) {
    float openVal = getOpen();

    // Flow-warped coordinates: mucus slowly drapes downward over stone flanks
    vec3 q = p;
    q.y *= 0.72;
    float drift = fbm3(q * 2.4 + vec3(0.0, 1.2, 0.0));
    vec3 warped = p + vec3(0.16, -0.22, 0.16) * (drift - 0.5);

    // Organic coalescing lobes of algal biofilm covering top and upper/mid flanks
    float lobe1 = fbm3(warped * 3.1 + vec3(2.3, 0.7, 4.1));
    float lobe2 = fbm3(warped * 6.4 + vec3(7.1, 3.3, 1.9));
    float streak = noise3(vec3(warped.x * 5.5, warped.y * 1.9 + lobe1 * 1.4, warped.z * 5.5));

    // Gravity-driven coverage: thickest on crown & upper shoulders, trailing drips down sides
    float heightBias = smoothstep(0.04, 0.55, p.y);
    float rawMask = heightBias * 0.72 + lobe1 * 0.55 + streak * 0.22 - 0.36;
    rawMask += mix(-0.08, 0.16, openVal);

    float coverage = smoothstep(0.06, 0.36, rawMask);

    // Mucilaginous pooling thickness (thicker in saddle/crown lobes, thin at damp margins)
    float pool = smoothstep(0.18, 0.78, rawMask) * (0.55 + 0.45 * lobe2);
    float thickness = mix(0.012, 0.046, openVal) * (0.22 * coverage + 0.78 * pool);

    // Subtle wet mucus meniscus pooling right near the bench contact line
    float baseMeniscus = smoothstep(0.12, 0.0, p.y) * smoothstep(1.15, 0.55, length(p.xz));
    thickness += baseMeniscus * mix(0.008, 0.022, openVal);
    coverage = clamp(coverage + baseMeniscus * 0.55, 0.0, 1.0);

    return vec2(coverage, thickness);
}

// -----------------------------------------------------------------------------
// SDF Geometry: Smooth Dark River Cobble + Mucilaginous Biofilm Coat
// -----------------------------------------------------------------------------
float mapStoneBase(vec3 p) {
    // Organic river-worn cobble: slightly asymmetric egg/kidney ellipsoid
    vec3 q = p - vec3(0.0, 0.39, 0.0);

    // Subtle river-tumbled asymmetry & gentle twist
    q.z += 0.08 * sin(q.x * 1.9 + 0.4);
    q.y += 0.04 * cos(q.x * 2.2 - q.z * 1.5);
    q.x *= 1.0 + 0.09 * q.z;

    vec3 r = vec3(0.96, 0.44, 0.74);
    float k0 = length(q / r);
    float k1 = length(q / (r * r));
    float dEllip = k0 * (k0 - 1.0) / max(k1, 1e-4);

    // Low-frequency natural pebble undulation
    float macroWave = (fbm3(p * 1.75 + vec3(1.4, 0.2, 2.8)) - 0.5) * 0.055;
    // Very fine water-worn sedimentary bedding
    float strata = sin(p.y * 19.0 + p.x * 5.0 + macroWave * 28.0) * 0.0025;

    float d = dEllip + macroWave + strata;

    // Ground smoothly on the studio bench (y = 0) with natural flat resting contact
    d = smax(d, -p.y, 0.085);
    return d;
}

float mapHero(vec3 p) {
    float dStone = mapStoneBase(p);

    // Bounding optimization far from cobble
    if (dStone > 0.22) {
        return dStone;
    }

    vec2 bio = evalBiofilmField(p);
    float cov = bio.x;
    float thick = bio.y;

    // Smooth glossy mucus domes & liquid-tension swells
    float gelWave = (noise3(p * 8.5 + vec3(0.0, uTime * 0.03, 0.0)) - 0.5) * 0.0085;
    float fineRipple = (noise3(p * 19.0 + vec3(2.1, 0.0, 3.7)) - 0.5) * 0.0024;

    // Subtle tiny surface blisters from trapped oxygen micro-bubbles near the hydrogel skin
    float openVal = getOpen();
    float blisterScale = mix(18.0, 24.0, openVal);
    vec3 bp = p * blisterScale;
    vec3 bi = floor(bp);
    vec3 bf = fract(bp);
    vec3 rnd = hash33(bi);
    float bDist = length(bf - (0.25 + 0.5 * rnd));
    float bPresent = step(mix(0.68, 0.34, openVal), rnd.z);
    float blister = bPresent * smoothstep(0.32, 0.05, bDist) * 0.0042 * cov;

    // Basal wet hydrogel meniscus flare where stone meets wet bench
    float baseFlare = smoothstep(0.11, 0.0, p.y) * 0.018 * mix(0.6, 1.35, openVal);

    float dBio = dStone - thick - (gelWave + fineRipple) * cov - blister - baseFlare;

    // Keep grounded strictly at y >= 0
    dBio = smax(dBio, -p.y, 0.012);
    return dBio;
}

float mapScene(vec3 p) {
    float dHero = mapHero(p);
    return min(dHero, p.y);
}

// Zero-bug rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float h = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * h) +
        k.yyx * mapScene(p + k.yyx * h) +
        k.yxy * mapScene(p + k.yxy * h) +
        k.xxx * mapScene(p + k.xxx * h)
    );
}

vec3 calcHeroNormal(vec3 p) {
    const float h = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// -----------------------------------------------------------------------------
// Raymarching, Soft Shadows & Ambient Occlusion
// -----------------------------------------------------------------------------
float raymarchScene(vec3 ro, vec3 rd, float tMax) {
    float t = 0.0;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float h = mapScene(p);
        if (h < 0.00045) return t;
        t += h * 0.85;
        if (t > tMax) break;
    }
    return -1.0;
}

float raymarchHero(vec3 ro, vec3 rd, float tMax) {
    float t = 0.01;
    for (int i = 0; i < 84; i++) {
        vec3 p = ro + rd * t;
        float h = mapHero(p);
        if (h < 0.0006) return t;
        t += h * 0.85;
        if (t > tMax) break;
    }
    return -1.0;
}

// Zero-bug rule (3): Clean hero-only soft shadow (no ph!), bias p+N*0.014, tMin=0.025, step max(h,0.015)
float calcSoftShadow(vec3 p, vec3 N, vec3 L, float tMax, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.025 + 0.085 * float(i);
        float d = mapScene(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.65 * occ, 0.06, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Lighting Rig & Photographic Softbox Environment
// -----------------------------------------------------------------------------
struct StudioRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    vec3 ambTop;
    vec3 ambBot;
};

StudioRig getStudioRig() {
    StudioRig rig;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting
        rig.keyDir  = normalize(vec3(-0.62, 0.74, 0.56));
        rig.keyCol  = vec3(2.45);
        rig.fillDir = normalize(vec3(0.76, 0.42, 0.44));
        rig.fillCol = vec3(0.62);
        rig.rimDir  = normalize(vec3(0.28, 0.56, -0.82));
        rig.rimCol  = vec3(1.50);
        rig.ambTop  = vec3(0.22);
        rig.ambBot  = vec3(0.055);
    } else if (uLightMode == 2) {
        // Grazing raking light to reveal mucus relief, micro-bubbles & iridescence
        rig.keyDir  = normalize(vec3(-0.94, 0.21, 0.26));
        rig.keyCol  = vec3(3.05, 2.95, 2.80);
        rig.fillDir = normalize(vec3(0.82, 0.34, 0.46));
        rig.fillCol = vec3(0.28, 0.33, 0.39);
        rig.rimDir  = normalize(vec3(0.68, 0.28, -0.68));
        rig.rimCol  = vec3(1.70, 1.78, 1.86);
        rig.ambTop  = vec3(0.16, 0.18, 0.20);
        rig.ambBot  = vec3(0.042, 0.046, 0.050);
    } else if (uLightMode == 3) {
        // Backlit: strong rear softbox for translucent biofilm & glowing bubbles
        rig.keyDir  = normalize(vec3(-0.18, 0.48, -0.86));
        rig.keyCol  = vec3(3.30, 3.36, 3.20);
        rig.fillDir = normalize(vec3(-0.52, 0.56, 0.64));
        rig.fillCol = vec3(0.55, 0.60, 0.64);
        rig.rimDir  = normalize(vec3(0.56, 0.36, -0.74));
        rig.rimCol  = vec3(2.20, 2.30, 2.15);
        rig.ambTop  = vec3(0.20, 0.23, 0.22);
        rig.ambBot  = vec3(0.048, 0.054, 0.050);
    } else {
        // Mode 0: Hero museum studio lighting (soft warm key, cool fill, crisp rim)
        rig.keyDir  = normalize(vec3(-0.58, 0.74, 0.52));
        rig.keyCol  = vec3(2.58, 2.48, 2.35);
        rig.fillDir = normalize(vec3(0.78, 0.38, 0.45));
        rig.fillCol = vec3(0.52, 0.62, 0.72);
        rig.rimDir  = normalize(vec3(0.34, 0.52, -0.78));
        rig.rimCol  = vec3(1.62, 1.74, 1.82);
        rig.ambTop  = vec3(0.20, 0.23, 0.25);
        rig.ambBot  = vec3(0.048, 0.052, 0.056);
    }
    return rig;
}

// Softbox area-panel helper on the unit sphere
float softboxPanel(vec3 rd, vec3 centerDir, vec3 upHint, vec2 halfSize, float softness) {
    vec3 w = normalize(centerDir);
    vec3 u = normalize(cross(upHint, w));
    vec3 v = cross(w, u);
    float d = dot(rd, w);
    if (d <= 0.05) return 0.0;
    vec2 proj = vec2(dot(rd, u), dot(rd, v)) / d;
    vec2 q = abs(proj) - halfSize;
    float dist = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    return smoothstep(softness, -softness * 0.5, dist) * smoothstep(0.05, 0.25, d);
}

// Museum photographic studio environment: cyclorama + diffused softboxes + negative-fill flags
vec3 envStudio(vec3 rd, float roughness) {
    StudioRig rig = getStudioRig();

    // Base studio cyclorama gradient (rich mid-dark museum neutral, zero crushed black)
    float elev = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 col = mix(rig.ambBot * 0.85, rig.ambTop * 1.15, smoothstep(0.25, 0.88, elev));

    // Horizon studio bounce band
    float horizon = exp(-abs(rd.y) * 5.5);
    vec3 horizCol = (uLightMode == 1) ? vec3(0.24) : vec3(0.22, 0.24, 0.25);
    col += horizCol * horizon * 0.55;

    float blur = mix(0.05, 0.38, roughness);

    // Overhead diffused studio softbox
    float topBox = softboxPanel(rd, normalize(vec3(-0.12, 0.96, 0.18)), vec3(0.0, 0.0, 1.0), vec2(0.42, 0.26), blur + 0.06);
    vec3 topTint = (uLightMode == 1) ? vec3(1.15) : vec3(1.18, 1.16, 1.12);
    col += topTint * topBox * (uLightMode == 2 ? 0.55 : 1.05);

    // Key softbox panel
    float keyBox = softboxPanel(rd, rig.keyDir, vec3(0.0, 1.0, 0.0), vec2(0.32, 0.24), blur + 0.04);
    col += rig.keyCol * 0.88 * keyBox;

    // Rim / strip softbox
    float rimBox = softboxPanel(rd, rig.rimDir, vec3(0.0, 1.0, 0.0), vec2(0.46, 0.14), blur + 0.04);
    col += rig.rimCol * 0.82 * rimBox;

    // Subtle fill bounce panel
    float fillBox = softboxPanel(rd, rig.fillDir, vec3(0.0, 1.0, 0.0), vec2(0.38, 0.28), blur + 0.09);
    col += rig.fillCol * 0.55 * fillBox;

    // Negative-fill flags (matte dark cards flanking the subject for crisp glossy liquid contrast!)
    float negFlagL = softboxPanel(rd, normalize(vec3(-0.88, 0.18, -0.35)), vec3(0.0, 1.0, 0.0), vec2(0.28, 0.42), blur + 0.06);
    float negFlagR = softboxPanel(rd, normalize(vec3(0.86, 0.20, 0.15)), vec3(0.0, 1.0, 0.0), vec2(0.24, 0.38), blur + 0.06);
    float negMask = clamp(negFlagL + negFlagR, 0.0, 1.0) * (1.0 - roughness * 0.72);
    col *= mix(1.0, 0.22, negMask);

    return col;
}

// -----------------------------------------------------------------------------
// PBR & Thin-Film Interference Utilities
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float ggxV = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float ggxL = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / (ggxV + ggxL + 1e-5);
}

vec3 F_Schlick(float u, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - u, 0.0, 1.0), 5.0);
}

float F_SchlickScalar(float u, float F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - u, 0.0, 1.0), 5.0);
}

// Subtle physical thin-film interference for organic EPS/oil biofilm slick
vec3 evalThinFilmIridescence(float cosTheta, float filmThicknessNm) {
    // n_film ~ 1.38 (hydrated lipid/polysaccharide film)
    float sinT2 = max(0.0, 1.0 - cosTheta * cosTheta) / (1.38 * 1.38);
    float cosT = sqrt(max(0.0, 1.0 - sinT2));
    float opd = 2.0 * 1.38 * filmThicknessNm * cosT;

    // Wavelengths in nm: R=650, G=532, B=455
    vec3 phase = TAU * opd / vec3(650.0, 532.0, 455.0);
    // Airy-like interference reflectance with organic teal-violet-amber oil-slick sheen
    vec3 irid = 0.5 + 0.5 * cos(phase + vec3(0.0, 0.45, 1.05));
    float luma = dot(irid, vec3(0.299, 0.587, 0.114));
    irid = mix(vec3(luma), irid, 0.94);
    return irid;
}

// -----------------------------------------------------------------------------
// Encapsulated Photosynthetic Oxygen Micro-Bubbles & Filamentous Algal Wisps
// -----------------------------------------------------------------------------
struct BubbleHit {
    float alpha;
    vec3 normal;
    float radius;
    float depth;
};

// Multi-scale 3D parallax evaluation of trapped O2 micro-bubbles inside the hydrogel
BubbleHit evalOxygenBubbles(vec3 pSurf, vec3 N, vec3 R_in, float coatThick, float coverage) {
    BubbleHit hit;
    hit.alpha = 0.0;
    hit.normal = N;
    hit.radius = 0.0;
    hit.depth = 0.0;

    if (coverage < 0.08) return hit;

    float openVal = getOpen();
    // 3 parallax strata inside the mucus layer (fine micro-bubbles + medium trapped bubbles)
    for (int layer = 0; layer < 3; layer++) {
        float fl = float(layer);
        float layerFrac = (fl + 0.45) / 3.2;
        float depth = coatThick * (0.28 + 0.72 * layerFrac);
        vec3 pSub = pSurf + R_in * depth * 1.65;

        // Slightly different grid scales per layer for natural polydisperse bubble sizes
        float gridScale = (layer == 0) ? 30.0 : ((layer == 1) ? 46.0 : 66.0);
        // Cluster modulation: bubbles concentrate along sunlit algal ridges
        float cluster = fbm3(pSub * 5.2 + vec3(fl * 3.1, 0.0, fl * 1.7));
        float densityThresh = mix(0.76, 0.28, openVal) - 0.16 * cluster;

        vec3 cellCoord = pSub * gridScale;
        vec3 cellId = floor(cellCoord);
        vec3 cellF = fract(cellCoord);

        // Search 3x3x3? In thin shell, checking current + nearest neighbor offset via 2-tap is fast,
        // or checking 2x2x2 nearest octant cells guarantees zero cell-boundary clipping!
        vec3 dirSign = step(vec3(0.5), cellF) * 2.0 - 1.0;

        for (int ox = 0; ox < 2; ox++) {
            for (int oy = 0; oy < 2; oy++) {
                for (int oz = 0; oz < 2; oz++) {
                    vec3 offset = vec3(float(ox), float(oy), float(oz)) * dirSign;
                    vec3 cid = cellId + offset;
                    vec3 rnd = hash33(cid + vec3(fl * 17.3));

                    if (rnd.z < densityThresh) continue;

                    // Subtle living photosynthetic micro-shimmer
                    vec3 jitter = 0.22 + 0.56 * rnd;
                    jitter.y += 0.03 * sin(uTime * 0.9 + rnd.x * TAU);

                    vec3 rel = (cellF - offset) - jitter;
                    float rad = mix(0.14, 0.34, fract(rnd.x * 7.13)) * mix(0.82, 1.15, openVal);
                    float d2 = dot(rel, rel);

                    if (d2 < rad * rad) {
                        float rNorm = sqrt(d2) / rad;
                        // Analytical sphere normal facing outward along view
                        vec3 bNorm = normalize(rel / max(rad, 1e-4) + N * 0.35);
                        float bAlpha = smoothstep(1.0, 0.72, rNorm) * smoothstep(0.08, 0.30, coverage);
                        if (bAlpha > hit.alpha) {
                            hit.alpha = bAlpha;
                            hit.normal = bNorm;
                            hit.radius = rad / gridScale;
                            hit.depth = depth;
                        }
                    }
                }
            }
        }
    }
    return hit;
}

// Feathery filamentous green algal wisps clinging inside the hydrogel
vec2 evalAlgalFilaments(vec3 pSurf, vec3 N, vec3 R_in, float coatThick, float coverage) {
    if (coverage < 0.04) return vec2(0.0);

    // Flow tangent along stone surface pointing gently downward
    vec3 grav = vec3(0.0, -1.0, 0.0);
    vec3 flowT = grav - N * dot(grav, N);
    float flLen = length(flowT);
    flowT = (flLen > 0.05) ? (flowT / flLen) : normalize(cross(N, vec3(1.0, 0.0, 0.0)));
    vec3 flowB = normalize(cross(N, flowT));

    float strandSum = 0.0;
    float fineHairSum = 0.0;

    // Two parallax depth planes for volumetric feathery depth
    for (int i = 0; i < 2; i++) {
        float fi = float(i);
        vec3 pSub = pSurf + R_in * coatThick * (0.45 + 0.55 * fi);

        // Domain warp to create sinuous, clinging watery filaments
        vec3 w = vec3(
            fbm3(pSub * 4.2 + vec3(1.3, 2.7, 0.9)),
            fbm3(pSub * 4.2 + vec3(5.1, 0.4, 3.8)),
            fbm3(pSub * 4.2 + vec3(2.9, 6.2, 1.5))
        ) - 0.5;
        vec3 pw = pSub + w * 0.14;

        // Project into local flow-aligned anisotropic coordinates
        float u = dot(pw, flowT);
        float v = dot(pw, flowB);
        float nCoord = dot(pw, N);

        // Stretched fibrous filaments along flow direction
        float f1 = fbm3Hi(vec3(u * 4.5, v * 28.0 + sin(u * 9.0) * 1.2, nCoord * 8.0 + fi * 2.3));
        float f2 = noise3(vec3(u * 9.0, v * 58.0 + f1 * 3.5, nCoord * 12.0));

        float wisp = smoothstep(0.46, 0.78, f1) * (0.55 + 0.45 * smoothstep(0.35, 0.78, f2));
        float fineHair = smoothstep(0.58, 0.86, f2) * smoothstep(0.42, 0.70, f1);

        strandSum += wisp * (i == 0 ? 0.65 : 0.45);
        fineHairSum += fineHair * (i == 0 ? 0.60 : 0.40);
    }

    return vec2(clamp(strandSum, 0.0, 1.0), clamp(fineHairSum, 0.0, 1.0)) * coverage;
}

// -----------------------------------------------------------------------------
// Hero Shading: Dark River Cobble + Olive-Emerald Mucus Biofilm + Bubbles + Iridescence
// -----------------------------------------------------------------------------
vec3 shadeHero(vec3 p, vec3 N, vec3 V, StudioRig rig) {
    float openVal = getOpen();
    vec2 bio = evalBiofilmField(p);
    float coverage = bio.x;
    float coatThick = bio.y;

    float NoV = max(dot(N, V), 0.001);
    float ao = calcAO(p, N);

    // Refract view ray into the clear hydrogel mucus layer (IOR ~ 1.35)
    vec3 R_in = refract(-V, N, 1.0 / 1.35);
    if (length(R_in) < 0.01) R_in = -N;

    // 1. Underlying Dark River Cobble (wet basalt/slate)
    vec3 pStone = p + R_in * coatThick * 1.1;
    float stoneGrain = fbm3Hi(pStone * 16.0);
    float stoneMacro = fbm3(pStone * 3.8 + vec3(4.2, 1.1, 2.7));
    float mineralFleck = smoothstep(0.76, 0.92, noise3(pStone * 48.0));

    // Dark river basalt base albedo (rich deep river-stone charcoal, never milky)
    vec3 stoneAlbedo = mix(vec3(0.026, 0.029, 0.033), vec3(0.068, 0.072, 0.074), stoneMacro);
    stoneAlbedo *= (0.74 + 0.48 * stoneGrain);
    stoneAlbedo += vec3(0.036, 0.039, 0.037) * mineralFleck;
    // Wet darkening under biofilm and damp lower flanks
    float wetness = clamp(coverage * 1.15 + smoothstep(0.28, 0.02, p.y) * 0.85, 0.25, 1.0);
    stoneAlbedo *= mix(1.0, 0.58, wetness);

    // 2. Feathery Filamentous Green Algal Wisps
    vec2 algal = evalAlgalFilaments(p, N, R_in, coatThick, coverage);
    float wispMask = algal.x;
    float hairMask = algal.y;

    // Rich biological chlorophyll palette: deep olive-emerald + chartreuse feathery tips
    float tintNoise = fbm3(pStone * 7.5 + vec3(1.7, 3.9, 2.1));
    vec3 deepOlive   = vec3(0.055, 0.125, 0.042);
    vec3 emeraldAlga = vec3(0.095, 0.245, 0.088);
    vec3 chartreuse  = vec3(0.240, 0.390, 0.095);

    vec3 algalCol = mix(deepOlive, emeraldAlga, smoothstep(0.25, 0.78, tintNoise));
    algalCol = mix(algalCol, chartreuse, hairMask * 0.68);

    // Blend stone + base algal mat + feathery wisps
    float matMask = clamp(coverage * 0.62 + wispMask * 0.75, 0.0, 0.96);
    vec3 subAlbedo = mix(stoneAlbedo, algalCol, matMask);

    // Slightly perturbed stone/algal subsurface normal
    vec3 microPerturb = vec3(
        noise3(pStone * 28.0) - 0.5,
        noise3(pStone * 28.0 + 7.1) - 0.5,
        noise3(pStone * 28.0 + 13.7) - 0.5
    );
    vec3 N_sub = normalize(N + microPerturb * mix(0.16, 0.09, coverage));

    // 3. Direct Lighting + Beer-Lambert Hydrogel Absorption + Subsurface Scattering
    vec3 dirs[3];
    vec3 cols[3];
    dirs[0] = rig.keyDir;  cols[0] = rig.keyCol;
    dirs[1] = rig.fillDir; cols[1] = rig.fillCol;
    dirs[2] = rig.rimDir;  cols[2] = rig.rimCol;

    // Beer-Lambert absorption through olive-emerald mucus gel
    vec3 gelSigma = vec3(24.0, 10.5, 29.0);
    float viewPath = coatThick / max(NoV, 0.22);

    vec3 subDiffuse = vec3(0.0);
    vec3 subSpec = vec3(0.0);
    vec3 coatSpec = vec3(0.0);

    // Glossy hydrogel clearcoat roughness (slick wet mucus)
    float coatRough = mix(0.22, 0.042, wetness);
    coatRough = mix(coatRough, 0.032, coverage * (0.5 + 0.5 * openVal));
    float aCoat = max(coatRough * coatRough, 0.0014);

    // Subsurface stone/algal satin roughness
    float subRough = mix(0.42, 0.58, matMask);
    float aSub = subRough * subRough;

    // Thin-film oil/biofilm iridescence along damp edges & grazing angles
    float edgeBand = smoothstep(0.02, 0.26, coverage) * (1.0 - smoothstep(0.42, 0.90, coverage));
    float dampRim = smoothstep(0.28, 0.02, p.y) * 0.72;
    float iridMask = clamp(edgeBand * 1.35 + dampRim + coverage * 0.34, 0.0, 1.0);
    float filmNm = 240.0 + 360.0 * fbm3(p * 5.8 + vec3(0.0, uTime * 0.02, 1.4)) + 165.0 * coverage;
    vec3 iridCol = evalThinFilmIridescence(NoV, filmNm);
    // Keep neutral grayscale mode clean
    if (uLightMode == 1) {
        iridCol = vec3(dot(iridCol, vec3(0.2126, 0.7152, 0.0722)));
    }
    float iridStrength = iridMask * (0.34 + 0.66 * pow(1.0 - NoV, 1.85)) * (uLightMode == 2 ? 1.45 : 1.15);

    for (int i = 0; i < 3; i++) {
        vec3 L = dirs[i];
        vec3 lc = cols[i];
        float NoL_coat = max(dot(N, L), 0.0);
        float NoL_sub = max(dot(N_sub, L), 0.0);

        // Hero-only soft shadow on key & rim
        float sh = 1.0;
        if (i == 0) {
            sh = calcSoftShadow(p, N, L, 3.2, 12.0);
        } else if (i == 2) {
            sh = calcSoftShadow(p, N, L, 3.0, 10.0);
        }

        // Optical attenuation in & out of mucus gel
        float lightPath = coatThick / max(NoL_coat, 0.25);
        vec3 gelTrans = exp(-gelSigma * (viewPath + lightPath) * coverage * 0.85);

        // Wrap diffuse for organic algal chlorophyll feel
        float wrapDiff = max((dot(N_sub, L) + 0.22) / 1.22, 0.0);
        subDiffuse += subAlbedo * (1.0 / PI) * mix(NoL_sub, wrapDiff, matMask * 0.65) * lc * sh * gelTrans;

        // Chlorophyll subsurface forward-scattering (shines in backlit & grazing modes!)
        vec3 H_sss = normalize(L + N * 0.45);
        float sssFwd = pow(clamp(dot(V, -H_sss), 0.0, 1.0), 3.2);
        float sssRim = pow(1.0 - NoV, 2.6) * (0.35 + 0.65 * smoothstep(-0.35, 0.55, dot(V, -L)));
        vec3 sssTint = mix(vec3(0.16, 0.44, 0.12), vec3(0.36, 0.62, 0.14), hairMask);
        float sssBoost = (uLightMode == 3) ? 1.55 : ((uLightMode == 2) ? 1.15 : 0.85);
        subDiffuse += sssTint * (sssFwd * 0.55 + sssRim * 0.30) * lc * coverage * (0.35 + 0.65 * sh) * sssBoost * (0.45 + 0.85 * openVal);

        // Underlying damp stone micro-specular
        vec3 H = normalize(V + L);
        float NoH_sub = max(dot(N_sub, H), 0.0);
        float VoH = max(dot(V, H), 0.0);
        float D_s = D_GGX(NoH_sub, aSub);
        float V_s = V_SmithGGX(max(dot(N_sub, V), 0.001), max(NoL_sub, 0.001), aSub);
        vec3 F_s = F_Schlick(VoH, vec3(0.035));
        subSpec += D_s * V_s * F_s * NoL_sub * lc * sh * gelTrans * 0.55;

        // Outer glossy hydrogel clearcoat specular + subtle thin-film iridescence
        float NoH_c = max(dot(N, H), 0.0);
        float D_c = D_GGX(NoH_c, aCoat);
        float V_c = V_SmithGGX(NoV, max(NoL_coat, 0.001), aCoat);
        float F_c = F_SchlickScalar(VoH, mix(0.025, 0.042, wetness));
        vec3 coatF = mix(vec3(F_c), F_c * (0.65 + 0.95 * iridCol), iridStrength);
        coatSpec += D_c * V_c * coatF * NoL_coat * lc * sh;
    }

    // Ambient studio lighting on subsurface
    vec3 ambCol = mix(rig.ambBot, rig.ambTop, N_sub.y * 0.5 + 0.5);
    vec3 gelAmbTrans = exp(-gelSigma * viewPath * coverage * 0.65);
    subDiffuse += subAlbedo * ambCol * ao * 1.15 * gelAmbTrans;

    // 4. Encapsulated Silvery Photosynthetic Oxygen Micro-Bubbles (TIR optical shading!)
    BubbleHit bub = evalOxygenBubbles(p, N, R_in, coatThick, coverage);
    vec3 baseLayer = subDiffuse + subSpec;

    if (bub.alpha > 0.001) {
        vec3 Nb = bub.normal;
        float bNoV = max(dot(Nb, V), 0.001);
        // Total internal reflection (TIR) at water->O2 gas interface gives bright silvery rim!
        float tirRim = pow(1.0 - bNoV, 1.85);
        vec3 bReflDir = reflect(-V, Nb);
        vec3 bEnv = envStudio(bReflDir, 0.04);

        // Crisp pinpoint specular reflection on each micro-bubble
        vec3 Hk = normalize(V + rig.keyDir);
        float bSpecKey = pow(max(dot(Nb, Hk), 0.0), 110.0) * 1.9;
        vec3 Hr = normalize(V + rig.rimDir);
        float bSpecRim = pow(max(dot(Nb, Hr), 0.0), 90.0) * 1.3;

        // Dark-emerald refracted core + silvery mirror halo
        vec3 bubCore = mix(baseLayer * 0.55, vec3(0.14, 0.28, 0.16) * (0.5 + 0.5 * ao), 0.45);
        vec3 bubSilver = bEnv * vec3(0.92, 0.98, 0.96) + rig.keyCol * bSpecKey * 0.45 + rig.rimCol * bSpecRim * 0.35;
        vec3 bubCol = mix(bubCore, bubSilver, clamp(0.28 + 0.72 * tirRim, 0.0, 1.0));

        // Attenuate slightly by the thin mucus layer above the bubble
        vec3 topTrans = exp(-gelSigma * (bub.depth * 0.45));
        baseLayer = mix(baseLayer, bubCol * topTrans, bub.alpha * 0.92);
    }

    // 5. Outer Hydrogel Clearcoat Environment Reflection + Iridescent Sheen
    vec3 R_env = reflect(-V, N);
    vec3 envRefl = envStudio(R_env, coatRough);
    float F_env = F_SchlickScalar(NoV, mix(0.028, 0.052, wetness));
    vec3 coatEnvF = mix(vec3(F_env), F_env * (0.58 + 1.45 * iridCol), clamp(iridStrength, 0.0, 1.0));
    // Subtle iridescent oil-slick sheen on damp biofilm margins catching overhead studio bounce
    vec3 iridSheen = iridCol * (edgeBand * 0.85 + dampRim * 0.65) * (0.04 + 0.14 * pow(1.0 - NoV, 2.2)) * (0.5 + 0.5 * ao);

    // Subtle olive-emerald meniscus rim glow in backlit mode
    float meniscusGlow = pow(1.0 - NoV, 3.6) * coverage * (uLightMode == 3 ? 0.28 : 0.06);
    vec3 glowCol = vec3(0.22, 0.48, 0.16) * meniscusGlow * (0.6 + 0.6 * openVal);

    // Combine subsurface + bubbles (attenuated by Fresnel transmission) + glossy hydrogel clearcoat
    vec3 total = baseLayer * (1.0 - F_env * 0.85) + envRefl * coatEnvF * (0.45 + 0.55 * ao) + coatSpec + iridSheen + glowCol;

    return total;
}

// -----------------------------------------------------------------------------
// Wet Studio Bench Shading (with traced reflection of cobble & biofilm)
// -----------------------------------------------------------------------------
vec3 shadeBench(vec3 p, vec3 V, StudioRig rig) {
    float openVal = getOpen();
    float r = length(p.xz);

    // Wet puddle/slick around the grounded cobble
    float puddleNoise = fbm3(vec3(p.x * 2.2, 0.3, p.z * 2.2));
    float puddleEdge = 1.28 + 0.26 * (puddleNoise - 0.5) + 0.14 * openVal;
    float wetPuddle = smoothstep(puddleEdge + 0.25, puddleEdge - 0.18, r);

    // Subtle damp bench micro-texture & tiny water ripples near cobble
    float benchGrain = fbm3(vec3(p.x * 14.0, 0.0, p.z * 14.0));
    float ripple = (noise3(vec3(p.x * 18.0, uTime * 0.02, p.z * 18.0)) - 0.5) * 0.012 * wetPuddle;
    vec3 N = normalize(vec3(
        (noise3(vec3(p.x * 16.0 + 0.2, 0.0, p.z * 16.0)) - 0.5) * 0.016 * (1.0 - 0.6 * wetPuddle) + ripple,
        1.0,
        (noise3(vec3(p.x * 16.0, 0.0, p.z * 16.0 + 0.2)) - 0.5) * 0.016 * (1.0 - 0.6 * wetPuddle) + ripple
    ));

    float NoV = max(dot(N, V), 0.001);

    // Dark wet studio slate bench albedo
    vec3 drySlate = (uLightMode == 1) ? vec3(0.064) : vec3(0.056, 0.061, 0.065);
    vec3 wetSlate = (uLightMode == 1) ? vec3(0.032) : vec3(0.026, 0.031, 0.035);
    vec3 albedo = mix(drySlate, wetSlate, wetPuddle) * (0.84 + 0.30 * benchGrain);

    // Subtle olive-emerald biofilm stain right at the wet meniscus perimeter
    float stain = smoothstep(1.12, 0.72, r) * smoothstep(0.35, 0.75, puddleNoise) * (0.4 + 0.6 * openVal);
    if (uLightMode != 1) {
        albedo = mix(albedo, vec3(0.042, 0.072, 0.040), stain * 0.35);
    }

    // Hero-only soft shadow on bench (Zero-bug rule 3)
    float shKey = calcSoftShadow(p, vec3(0.0, 1.0, 0.0), rig.keyDir, 4.0, 9.0);
    float shRim = calcSoftShadow(p, vec3(0.0, 1.0, 0.0), rig.rimDir, 4.0, 7.0);
    float ao = calcAO(p, vec3(0.0, 1.0, 0.0));

    // Direct diffuse + specular on bench
    vec3 diff = vec3(0.0);
    vec3 spec = vec3(0.0);
    float rough = mix(0.28, 0.045, wetPuddle);
    float a = rough * rough;

    vec3 dirs[3];
    vec3 cols[3];
    float shs[3];
    dirs[0] = rig.keyDir;  cols[0] = rig.keyCol;  shs[0] = shKey;
    dirs[1] = rig.fillDir; cols[1] = rig.fillCol; shs[1] = 0.75 + 0.25 * ao;
    dirs[2] = rig.rimDir;  cols[2] = rig.rimCol;  shs[2] = shRim;

    for (int i = 0; i < 3; i++) {
        vec3 L = dirs[i];
        float NoL = max(dot(N, L), 0.0);
        diff += albedo * (1.0 / PI) * NoL * cols[i] * shs[i];

        vec3 H = normalize(V + L);
        float NoH = max(dot(N, H), 0.0);
        float VoH = max(dot(V, H), 0.0);
        float D = D_GGX(NoH, a);
        float Vis = V_SmithGGX(NoV, max(NoL, 0.001), a);
        float F = F_SchlickScalar(VoH, mix(0.032, 0.048, wetPuddle));
        spec += D * Vis * F * NoL * cols[i] * shs[i];
    }

    diff += albedo * mix(rig.ambBot, rig.ambTop, 0.65) * ao * 1.1;

    // Traced reflection of the cobble on the wet studio bench
    vec3 R = reflect(-V, N);
    vec3 reflCol = envStudio(R, rough);

    if (r < 3.6 && R.y > 0.005) {
        float tRefl = raymarchHero(p + vec3(0.0, 0.004, 0.0), R, 3.2);
        if (tRefl > 0.0) {
            vec3 pr = p + vec3(0.0, 0.004, 0.0) + R * tRefl;
            vec3 nr = calcHeroNormal(pr);
            vec3 heroRefl = shadeHero(pr, nr, -R, rig);
            float distFade = exp(-tRefl * 0.45);
            reflCol = mix(reflCol, heroRefl, distFade * mix(0.52, 0.92, wetPuddle));
        }
    }

    float F_env = F_SchlickScalar(NoV, mix(0.030, 0.052, wetPuddle));
    // Subtle iridescent oil sheen on wet puddle margin
    float puddleRing = smoothstep(puddleEdge + 0.14, puddleEdge - 0.02, r) * smoothstep(puddleEdge - 0.35, puddleEdge - 0.05, r);
    vec3 pIrid = evalThinFilmIridescence(NoV, 320.0 + 180.0 * puddleNoise);
    if (uLightMode == 1) pIrid = vec3(dot(pIrid, vec3(0.299, 0.587, 0.114)));
    vec3 benchF = mix(vec3(F_env), F_env * (0.7 + 0.7 * pIrid), puddleRing * 0.45);

    vec3 col = diff * (1.0 - F_env * 0.6) + reflCol * benchF * (0.35 + 0.65 * ao) + spec;

    // Seamless cyclorama studio horizon fade
    float horizFade = smoothstep(2.6, 8.8, r);
    vec3 bgCol = envStudio(normalize(vec3(-V.x, max(-V.y, 0.02), -V.z)), 0.35);
    col = mix(col, bgCol, horizFade);

    return col;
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
// Camera Setup & Main Entry
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera modes: 0 = hero 3/4 view, 1 = ~2.5x macro close-up on biofilm, bubbles & wisps
    vec3 ro, ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro framing the upper-front biofilm lobe, O2 micro-bubbles, algal wisps & damp edge
        float sway = sin(uTime * 0.25) * 0.015;
        ro = vec3(0.56 + sway, 0.74, 0.96);
        ta = vec3(0.08, 0.42, 0.26);
        focal = 2.75;
    } else {
        // Hero museum tabletop framing (pulled back ~22% so full river cobble + wet rim sit cleanly in frame)
        float sway = sin(uTime * 0.20) * 0.03;
        ro = vec3(1.88 + sway, 1.50, 2.82);
        ta = vec3(0.0, 0.32, 0.0);
        focal = 2.22;
    }

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    vec3 rd = normalize(fw * focal + rt * uv.x + up * uv.y);

    StudioRig rig = getStudioRig();
    vec3 col = envStudio(rd, 0.32);

    float t = raymarchScene(ro, rd, 16.0);
    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-bug rule (2): exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        if (isBench) {
            col = shadeBench(p, -rd, rig);
        } else {
            vec3 N = calcNormal(p);
            col = shadeHero(p, N, -rd, rig);
        }
    }

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    // Gentle exposure & ACES filmic tone mapping (keeps hero cleanly within lum 15..245)
    col *= 1.02;
    col = acesToneMap(col);
    // Deep velvet shadow floor (~lum 16 in sRGB) & soft highlight ceiling (~lum 244)
    col = mix(vec3(0.0024), vec3(0.948), col);

    // Subtle museum vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // sRGB gamma encode
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
