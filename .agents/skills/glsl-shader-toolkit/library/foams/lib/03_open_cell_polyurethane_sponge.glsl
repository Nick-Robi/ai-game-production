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
// Hash & Noise Utilities
// -----------------------------------------------------------------------------
vec3 hash33(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yxz + 33.33);
    return fract((p.xxy + p.yxx) * p.zyx);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float noise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash33(i + vec3(0.0, 0.0, 0.0)).x;
    float n100 = hash33(i + vec3(1.0, 0.0, 0.0)).x;
    float n010 = hash33(i + vec3(0.0, 1.0, 0.0)).x;
    float n110 = hash33(i + vec3(1.0, 1.0, 0.0)).x;
    float n001 = hash33(i + vec3(0.0, 0.0, 1.0)).x;
    float n101 = hash33(i + vec3(1.0, 0.0, 1.0)).x;
    float n011 = hash33(i + vec3(0.0, 1.0, 1.0)).x;
    float n111 = hash33(i + vec3(1.0, 1.0, 1.0)).x;
    return mix(
        mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
        mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
        f.z
    );
}

// -----------------------------------------------------------------------------
// Sponge Geometry Parameters
// -----------------------------------------------------------------------------
const vec3 BOX_HALF = vec3(1.12, 0.56, 0.76);
const vec3 BOX_CENTER = vec3(0.0, 0.56, 0.0);

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdSpongeEnvelope(vec3 p) {
    vec3 q = p - BOX_CENTER;
    // Slight organic band-saw cut waviness on the rectangular block faces
    float cutWave = (sin(q.x * 5.2 + q.z * 3.1) * 0.0035 +
                     sin(q.z * 7.8 - q.y * 4.3) * 0.0025);
    // Keep bottom flat so the sponge rests cleanly on the bench (y = 0)
    float bottomMask = smoothstep(0.0, 0.12, p.y);
    q.xz += cutWave * bottomMask;
    return sdRoundBox(q, BOX_HALF, 0.022);
}

// -----------------------------------------------------------------------------
// True 3D Voronoi-Edge Strut Network (Open-Cell Reticulated Foam)
// Returns:
//   x = SDF distance to concave triangular-section polymer ligaments (cell space)
//   y = node proximity (0 at strut midpoint, 1 at tetrahedral junction)
//   z = cell id hash for subtle per-cell tonal variation
// -----------------------------------------------------------------------------
vec3 voronoiStrutField(vec3 x, float rBase) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    // Pass 1: find nearest Voronoi site
    vec3 mr = vec3(0.0);
    float md = 8.0;
    float cellId = 0.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 h = hash33(n + g);
                vec3 o = 0.12 + 0.76 * h;
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md) {
                    md = d;
                    mr = r;
                    cellId = h.x;
                }
            }
        }
    }

    // Pass 2: find the 3 closest Voronoi bisector planes to mr
    // f1 = nearest face, f2 = 2nd nearest face (edge where f1==0 && f2==0),
    // f3 = 3rd nearest face (tetrahedral node where f1==f2==f3==0)
    float f1 = 8.0;
    float f2 = 8.0;
    float f3 = 8.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 h = hash33(n + g);
                vec3 o = 0.12 + 0.76 * h;
                vec3 r = g + o - f;
                vec3 diff = r - mr;
                float dd = dot(diff, diff);
                if (dd > 1e-5) {
                    float dPlane = dot(0.5 * (mr + r), diff) * inversesqrt(dd);
                    if (dPlane < f1) {
                        f3 = f2;
                        f2 = f1;
                        f1 = dPlane;
                    } else if (dPlane < f2) {
                        f3 = f2;
                        f2 = dPlane;
                    } else if (dPlane < f3) {
                        f3 = dPlane;
                    }
                }
            }
        }
    }

    // Distance to the Voronoi triple-junction edge
    float dEdge = length(vec2(f1, f2));

    // Flared tetrahedral node thickening where 4 struts converge (f3 small)
    float nodeFactor = exp(-f3 * 3.8);
    float rLocal = rBase * (1.0 + 0.55 * nodeFactor);

    // Concave triangular Plateau-border cross-section:
    // Flares outward into 3 sharp concave cusps along the face bisectors (f1 small)
    // while pinching inward between the cusps.
    float cusp = exp(-f1 * (9.5 / max(rBase, 0.05))) * smoothstep(rLocal * 2.3, 0.0, f2);
    float dConcave = dEdge - rLocal - rLocal * 0.28 * cusp;

    // Very subtle micro-pinch at strut midpoints (realistic surface-tension draw)
    dConcave += 0.008 * (1.0 - nodeFactor);

    return vec3(dConcave, nodeFactor, cellId);
}

// -----------------------------------------------------------------------------
// Hero SDF & Scene SDF
// -----------------------------------------------------------------------------
vec4 mapHeroDetailed(vec3 p) {
    float dBox = sdSpongeEnvelope(p);
    // Fast AABB early-out outside the sponge envelope
    if (dBox > 0.075) {
        return vec4(dBox, 0.0, 0.0, dBox);
    }

    float openAmt = clamp(uOpen, 0.0, 1.0);
    // Fine dense cushion foam (uOpen=0) -> coarse reticulated filter foam (uOpen=1)
    float cellScale = mix(6.8, 3.0, openAmt);
    float rBase = mix(0.142, 0.088, openAmt);

    // Subtle sheared edge cells near the cut faces (band-saw elastic drag)
    float edgeBand = smoothstep(0.055, 0.0, abs(dBox));
    vec3 q = p;
    q.x += edgeBand * 0.018 * sin(p.z * 9.0 + p.y * 6.0);
    q.z += edgeBand * 0.014 * cos(p.x * 8.0 - p.y * 5.0);

    // Subtle gravitational compression right at the bench contact
    float baseSquish = smoothstep(0.08, 0.0, p.y);
    q.y *= (1.0 + 0.08 * baseSquish);

    vec3 v = voronoiStrutField(q * cellScale + vec3(1.7, 0.4, 2.3), rBase);
    float dStruts = v.x / cellScale;

    // Slight polymer bead/flattening on freshly sheared cut tips
    dStruts -= 0.0022 * edgeBand * smoothstep(0.018, 0.0, abs(dStruts));

    // Cleanly intersect the infinite 3D strut lattice with the rectangular cut block
    float dHero = max(dBox, dStruts);
    return vec4(dHero, v.y, v.z, dBox);
}

float mapHero(vec3 p) {
    return mapHeroDetailed(p).x;
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Rule (1): Unit-weight tetrahedral normals
vec3 calcHeroNormal(vec3 p, float eps) {
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * eps) +
        k.yyx * mapHero(p + k.yyx * eps) +
        k.yxy * mapHero(p + k.yxy * eps) +
        k.xxx * mapHero(p + k.xxx * eps)
    );
}

// Rule (3): Clean hero-only soft shadow (no ph!), bias p+N*0.014, tMin=0.025, step max(h,0.015)
float softShadowHero(vec3 p, vec3 N, vec3 L, float maxDist, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        if (t > maxDist) break;
        float h = mapHero(ro + L * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Short-range SDF ambient occlusion
float calcAO(vec3 p, vec3 N, bool isBench) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float hr = 0.012 + 0.032 * float(i) * float(i) * 0.42;
        vec3 sp = p + N * hr;
        float d = isBench ? mapHero(sp) : mapScene(sp);
        occ += max(0.0, hr - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 3.2 * occ, 0.0, 1.0);
}

// Subsurface / pore transmission probe along light vector
float calcTransmission(vec3 p, vec3 L) {
    float t1 = mapHero(p + L * 0.038);
    float t2 = mapHero(p + L * 0.105);
    float t3 = mapHero(p + L * 0.210);
    // Positive distance means open air pore along light direction
    float openPath = smoothstep(-0.006, 0.028, t1) * 0.45 +
                     smoothstep(-0.008, 0.036, t2) * 0.35 +
                     smoothstep(-0.010, 0.045, t3) * 0.20;
    return clamp(openPath, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky with Softboxes + Negative-Fill Flags
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 dir, int lightMode) {
    vec3 d = normalize(dir);
    bool neutral = (lightMode == 1);

    // Base studio cyclorama gradient
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 lowCol = neutral ? vec3(0.09) : vec3(0.085, 0.082, 0.078);
    vec3 midCol = neutral ? vec3(0.20) : vec3(0.21, 0.205, 0.20);
    vec3 topCol = neutral ? vec3(0.32) : vec3(0.30, 0.31, 0.33);
    vec3 env = mix(lowCol, midCol, smoothstep(0.28, 0.58, up));
    env = mix(env, topCol, smoothstep(0.55, 0.95, up));

    // Overhead studio softbox
    float overhead = smoothstep(0.65, 0.92, d.y) * smoothstep(0.75, 0.25, abs(d.x)) * smoothstep(0.75, 0.25, abs(d.z));
    vec3 ohCol = neutral ? vec3(1.15) : vec3(1.18, 1.16, 1.12);
    env += ohCol * overhead * (lightMode == 3 ? 0.45 : 0.95);

    // Key softbox (varies by lightMode)
    vec3 keyDir;
    float keySize;
    vec3 keyCol;
    if (lightMode == 2) {
        // Grazing raking softbox
        keyDir = normalize(vec3(-0.92, 0.24, 0.30));
        keySize = 0.88;
        keyCol = vec3(1.85, 1.78, 1.66);
    } else if (lightMode == 3) {
        // Strong backlit softbox behind the sponge
        keyDir = normalize(vec3(0.08, 0.32, -0.94));
        keySize = 0.78;
        keyCol = vec3(2.20, 2.05, 1.82);
    } else {
        // Hero or neutral key softbox
        keyDir = normalize(vec3(-0.62, 0.64, 0.46));
        keySize = 0.82;
        keyCol = neutral ? vec3(1.65) : vec3(1.75, 1.68, 1.56);
    }
    float keySoftbox = smoothstep(keySize - 0.14, keySize + 0.08, dot(d, keyDir));
    env += keyCol * keySoftbox;

    // Subtle rim strip softbox (right-back)
    vec3 rimDir = normalize(vec3(0.76, 0.42, -0.49));
    float rimBox = smoothstep(0.78, 0.94, dot(d, rimDir));
    vec3 rimCol = neutral ? vec3(0.95) : vec3(0.92, 0.96, 1.05);
    env += rimCol * rimBox * (lightMode == 3 ? 0.55 : 0.85);

    // Negative-fill flags (dark studio cards on low sides for sculptural contrast)
    float negFlagR = smoothstep(0.55, 0.88, dot(d, normalize(vec3(0.92, 0.06, 0.38)))) * smoothstep(0.45, 0.05, abs(d.y));
    float negFlagL = smoothstep(0.62, 0.92, dot(d, normalize(vec3(-0.85, 0.02, -0.52)))) * smoothstep(0.40, 0.05, abs(d.y));
    env *= (1.0 - 0.58 * negFlagR) * (1.0 - 0.48 * negFlagL);

    return env;
}

// -----------------------------------------------------------------------------
// PBR Microfacet BRDF (GGX)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (3.14159265 * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = rough * rough;
    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3 F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 kD = (1.0 - F);
    vec3 diff = kD * albedo / 3.14159265;
    return (diff + spec) * lightCol * NoL;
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
// Main Raymarch & Shading
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup: uCamMode 0 = Hero 3/4 view, 1 = ~2.5x Macro on sheared corner/pores
    float drift = sin(uTime * 0.25) * 0.08;
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the top-front-left sheared corner and open cell lattice
        ro = vec3(-1.38 + drift * 0.25, 1.42, 1.48);
        ta = vec3(-0.46, 0.78, 0.34);
        fov = 2.65;
    } else {
        // Hero 3/4 studio framing
        ro = vec3(-2.35 + drift * 0.65, 1.85, 2.75);
        ta = vec3(0.0, 0.48, 0.0);
        fov = 1.62;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Raymarching
    float t = 0.0;
    float tMax = 18.0;
    float hitEps = (uCamMode == 1) ? 0.00045 : 0.0008;
    bool hit = false;

    for (int i = 0; i < 168; i++) {
        vec3 p = ro + rd * t;
        float dBox = sdSpongeEnvelope(p);
        float dScene;
        float stepScale;
        if (dBox > 0.075) {
            dScene = min(dBox, p.y);
            stepScale = 0.92;
        } else {
            dScene = mapScene(p);
            // Conservative step inside the fine 3D Voronoi strut lattice
            stepScale = 0.52;
        }

        if (dScene < hitEps) {
            hit = true;
            break;
        }
        t += max(dScene * stepScale, hitEps * 0.65);
        if (t > tMax) break;
    }

    vec3 col;
    bool neutral = (uLightMode == 1);

    if (!hit) {
        // Studio cyclorama background
        col = sampleStudioEnv(rd, uLightMode);
        // Gentle studio backdrop falloff near horizon
        float horiz = exp(-abs(rd.y) * 5.0);
        vec3 bgTint = neutral ? vec3(0.16) : vec3(0.17, 0.165, 0.155);
        col = mix(col, bgTint, 0.35 * horiz);
    } else {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        vec4 heroInfo = mapHeroDetailed(p);
        float dHero = heroInfo.x;
        // Rule (2): Exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        // Lighting rig per uLightMode
        vec3 keyDir, keyCol;
        vec3 fillDir, fillCol;
        vec3 rimDir, rimCol;
        float shadowK = 8.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio rig
            keyDir  = normalize(vec3(-0.62, 0.64, 0.46));
            keyCol  = vec3(2.45);
            fillDir = normalize(vec3(0.72, 0.45, 0.52));
            fillCol = vec3(0.75);
            rimDir  = normalize(vec3(0.45, 0.52, -0.72));
            rimCol  = vec3(1.10);
            shadowK = 7.5;
        } else if (uLightMode == 2) {
            // Grazing raking light
            keyDir  = normalize(vec3(-0.92, 0.24, 0.30));
            keyCol  = vec3(3.10, 2.92, 2.65);
            fillDir = normalize(vec3(0.75, 0.55, 0.35));
            fillCol = vec3(0.42, 0.46, 0.54);
            rimDir  = normalize(vec3(0.55, 0.38, -0.74));
            rimCol  = vec3(0.85, 0.88, 0.96);
            shadowK = 10.5;
        } else if (uLightMode == 3) {
            // Backlit translucent mode
            keyDir  = normalize(vec3(0.08, 0.32, -0.94));
            keyCol  = vec3(3.55, 3.22, 2.72);
            fillDir = normalize(vec3(-0.55, 0.58, 0.60));
            fillCol = vec3(0.62, 0.65, 0.72);
            rimDir  = normalize(vec3(0.72, 0.48, -0.50));
            rimCol  = vec3(1.45, 1.32, 1.10);
            shadowK = 6.5;
        } else {
            // Mode 0: Hero tabletop studio rig
            keyDir  = normalize(vec3(-0.62, 0.64, 0.46));
            keyCol  = vec3(2.65, 2.50, 2.28);
            fillDir = normalize(vec3(0.74, 0.46, 0.48));
            fillCol = vec3(0.68, 0.74, 0.84);
            rimDir  = normalize(vec3(0.48, 0.50, -0.72));
            rimCol  = vec3(1.30, 1.24, 1.15);
            shadowK = 7.5;
        }

        if (isBench) {
            vec3 N = vec3(0.0, 1.0, 0.0);
            // Subtle architectural studio slate/concrete micro-texture
            float grain = noise3(vec3(p.xz * 22.0, 1.0)) * 0.035 +
                          noise3(vec3(p.xz * 65.0, 3.7)) * 0.018;
            vec3 benchBase = neutral ? vec3(0.32) : vec3(0.33, 0.325, 0.315);
            vec3 albedo = benchBase + (grain - 0.026);
            float rough = clamp(0.46 + (grain - 0.026) * 2.2, 0.32, 0.65);
            vec3 F0 = vec3(0.04);

            float shKey = softShadowHero(p, N, keyDir, 5.0, shadowK);
            float shRim = softShadowHero(p, N, rimDir, 4.5, 6.0);
            float ao = calcAO(p, N, true);

            // Warm bounced light from the yellow sponge onto the bench near the block
            float distToBlock = max(sdSpongeEnvelope(p), 0.0);
            float bounceMask = exp(-distToBlock * 3.8) * (0.35 + 0.65 * shKey);
            vec3 spongeBounce = neutral ? vec3(0.08) : vec3(0.24, 0.14, 0.03);

            vec3 direct = evalDirectLight(N, V, keyDir, keyCol, albedo, rough, F0) * shKey
                        + evalDirectLight(N, V, fillDir, fillCol, albedo, rough, F0) * (0.45 + 0.55 * ao)
                        + evalDirectLight(N, V, rimDir, rimCol, albedo, rough, F0) * shRim;

            // Studio environment diffuse + specular reflection on bench
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioEnv(R, uLightMode);
            vec3 envDiff = sampleStudioEnv(N, uLightMode);
            vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);

            vec3 ambient = envDiff * albedo * (1.0 - F) * (0.30 + 0.70 * ao)
                         + envSpec * F * (1.0 - rough * 0.65) * (0.25 + 0.75 * ao)
                         + spongeBounce * albedo * bounceMask;

            col = direct + ambient;

            // Smooth distance blend into studio cyclorama horizon
            float fog = 1.0 - exp(-0.011 * t * t);
            vec3 bgCol = sampleStudioEnv(rd, uLightMode);
            col = mix(col, bgCol, clamp(fog, 0.0, 1.0));
        } else {
            // Polyurethane open-cell sponge strut shading
            float nEps = (uCamMode == 1) ? 0.00075 : 0.00135;
            vec3 N = calcHeroNormal(p, nEps);

            float nodeFactor = heroInfo.y;
            float cellId = heroInfo.z;
            float dBox = heroInfo.w;

            // Depth inside the rectangular cut block (drives deep interior pore AO)
            float depthInBlock = clamp(-dBox, 0.0, 0.55);
            float cutSurfaceMask = smoothstep(0.012, 0.0, abs(dBox));

            // Micro polymer surface variation
            float microTex = noise3(p * 42.0);
            vec3 warmOchre   = vec3(0.84, 0.58, 0.16);
            vec3 paleYellow  = vec3(0.92, 0.73, 0.30);
            vec3 deepAmber   = vec3(0.68, 0.41, 0.09);

            // Nodes are slightly richer amber; stretched mid-struts and cut tips slightly paler
            vec3 spongeAlbedo = mix(paleYellow, warmOchre, 0.55 + 0.30 * nodeFactor);
            spongeAlbedo = mix(spongeAlbedo, deepAmber, 0.22 * (1.0 - cellId));
            spongeAlbedo = mix(spongeAlbedo, paleYellow * 1.04, 0.28 * cutSurfaceMask);
            spongeAlbedo *= (0.94 + 0.12 * microTex);

            if (neutral) {
                float lum = dot(spongeAlbedo, vec3(0.2126, 0.7152, 0.0722));
                spongeAlbedo = vec3(lum * 0.92);
            }

            // Satin-matte polyurethane polymer roughness (slightly crisper on sheared tips)
            float rough = clamp(0.42 - 0.08 * cutSurfaceMask + 0.08 * (microTex - 0.5), 0.26, 0.58);
            vec3 F0 = vec3(0.042);

            // Shadows & multi-scale deep interior ambient occlusion
            float shKey = softShadowHero(p, N, keyDir, 3.2, shadowK);
            float shRim = softShadowHero(p, N, rimDir, 2.8, 6.0);
            float localAO = calcAO(p, N, false);

            // Deep interior cavity attenuation
            float cavityDepthAO = exp(-depthInBlock * 4.8);
            float combinedAO = clamp(localAO * (0.28 + 0.72 * cavityDepthAO), 0.04, 1.0);

            // Multi-bounce warm golden-ochre scattering inside deep pores
            vec3 multiBounceTint = neutral
                ? vec3(combinedAO)
                : mix(vec3(0.42, 0.18, 0.025), vec3(1.0), pow(combinedAO, 0.72));

            vec3 direct = evalDirectLight(N, V, keyDir, keyCol, spongeAlbedo, rough, F0) * shKey
                        + evalDirectLight(N, V, fillDir, fillCol, spongeAlbedo, rough, F0) * (0.25 + 0.75 * combinedAO)
                        + evalDirectLight(N, V, rimDir, rimCol, spongeAlbedo, rough, F0) * shRim;

            // Soft warm translucent subsurface edge glow (through thin struts & block edges)
            float transKey = calcTransmission(p, keyDir);
            float transRim = calcTransmission(p, rimDir);
            float edgeThin = exp(-depthInBlock * 3.4);
            float strutThin = 1.0 - 0.45 * nodeFactor;

            float backScatterKey = pow(clamp(dot(V, -keyDir + N * 0.38), 0.0, 1.0), 2.6);
            float backScatterRim = pow(clamp(dot(V, -rimDir + N * 0.35), 0.0, 1.0), 2.4);
            float wrapKey = clamp((dot(N, keyDir) + 0.55) / 1.55, 0.0, 1.0);

            vec3 sssTint = neutral ? vec3(0.72) : vec3(1.0, 0.50, 0.09);
            float sssBoost = (uLightMode == 3) ? 1.55 : 0.78;
            vec3 sss = sssTint * keyCol * (backScatterKey * transKey * 0.85 + wrapKey * 0.22 * (0.35 + 0.65 * shKey))
                     * (0.35 + 0.65 * edgeThin) * strutThin * sssBoost;
            sss += sssTint * rimCol * (backScatterRim * transRim * 0.65) * (0.4 + 0.6 * edgeThin) * strutThin;

            // Studio environment diffuse & polymer specular glints
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioEnv(R, uLightMode);
            vec3 envDiff = sampleStudioEnv(N, uLightMode);
            vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);

            // Subtle grazing polymer rim sheen on struts
            float fresnelRim = pow(1.0 - max(dot(N, V), 0.0), 3.2);
            vec3 ambient = envDiff * spongeAlbedo * (1.0 - F) * multiBounceTint * 0.78
                         + envSpec * F * (1.0 - rough * 0.55) * (0.22 + 0.78 * combinedAO) * 1.15
                         + envSpec * spongeAlbedo * fresnelRim * 0.16 * combinedAO;

            col = direct + sss + ambient;
        }
    }

    // Exposure calibration + ACES filmic tone mapping (smooth 12-245 sRGB range, 0% black/clipped)
    float exposure = (uLightMode == 3) ? 0.84 : 0.90;
    col = acesToneMap(col * exposure);

    // Subtle photographic studio vignette
    vec2 q = gl_FragCoord.xy / uResolution;
    float vig = 0.88 + 0.12 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // Gentle studio floor & highlight ceiling in linear space (maps cleanly into ~14..244 sRGB)
    col = col * 0.915 + vec3(0.0018);

    // sRGB output encoding
    col = pow(col, vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
