#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-fur-lib-02-rex-rabbit-flank
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// Filmic curve by Krzysztof Narkowicz (CC0 or MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;

// =============================================================================
// 02 · rexRabbitFlank — Rex rabbit (Oryctolagus cuniculus) velvet-plush flank
// =============================================================================
// Anatomical grounding:
//   - Species / region: Domestic Rex rabbit (Oryctolagus cuniculus, Castor Rex),
//     mid-flank / haunch.
//   - Primary sources:
//     * Diribarne et al. (2011), "A Deletion in Exon 9 of the LIPH Gene Is
//       Responsible for the Rex Hair Coat Phenotype in Rabbits", PLoS ONE
//       https://doi.org/10.1371/journal.pone.0019281
//       (LIPH mutation shortens guard hairs to match underfur length ~13-16 mm).
//     * Diribarne et al. (2012), "LIPH Expression in Skin and Hair Follicles of
//       Normal Coat and Rex Rabbits", PLoS ONE
//       https://doi.org/10.1371/journal.pone.0030073
//       (upright follicle implantation angle ~78-88 deg, dense fine fibres,
//       uniform plush pile height).
//   - Rendering references:
//     * Kajiya & Kay (1989), SIGGRAPH https://doi.org/10.1145/74333.74361
//     * Marschner et al. (2003), ACM TOG https://doi.org/10.1145/882262.882345
//     * Chiang et al. (2016), CGF https://doi.org/10.1111/cgf.12830
//
// Artistic approximations (flagged explicitly):
//   - Base form is a plump curved flank/haunch cushion rather than a full lagomorph.
//   - Individual plush fibres (~15-22 um in vivo) are represented as a dense
//     multi-scale 3D upright-pile volume with irregular micro-tuft Voronoi
//     partings ("velvet break") and a softly truncated outer boundary.
//
// Geometry & coverage method:
//   - Continuous 3D ray-stepped volumetric pile over an exact haunch SDF.
//   - Unlike Study 1 (slick flat-lying coat), fibres stand nearly perpendicular
//     to the skin with a tight, uniform length distribution (blunt-sheared look),
//     micro-clustered into irregular soft velvet tufts that slightly part over
//     convex curvature, producing softly broken powdery highlights.
//
// Explicit entry points:
//   FurSpec furSpecDefault()
//   float   furBaseSDF(vec3 p, FurSpec s)
//   float   furOuterBound(vec3 p, FurSpec s)
//   vec3    furFlowDir(vec3 p, vec3 n, FurSpec s)
//   vec4    furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
//                     out vec3 tangent, out vec3 albedo, out float rough, out int compId)
//   vec3    furShadeFibre(vec3 T, vec3 N, vec3 L, vec3 V, vec3 albedo,
//                         float rough, float shadow, float scatter, int compId)
//   vec3    furRender(vec3 ro, vec3 rd, FurSpec s)
//
// Supported uniform controls:
//   uResolution, uTime, uCamPos, uCamTarget, uCamFov
//   uLightMode (0=Hero, 1=Neutral, 2=Grazing, 3=Backlight)
//   uColorMode (0=Castor Rex agouti, 1=Neutral grayscale, 2=Uniform velvet test)
//   uDensity [0.35, 2.0], uLength [0.35, 2.0], uModeParam [0, 1] (pile break),
//   uSeed, uDebugMode (0=Beauty, 1=Tangent, 2=Tuft ID, 3=Steps), uBgColor
// =============================================================================

uniform vec2  uResolution;
uniform float uTime;
uniform vec3  uCamPos;
uniform vec3  uCamTarget;
uniform float uCamFov;
uniform int   uLightMode;
uniform int   uColorMode;
uniform float uDensity;
uniform float uLength;
uniform float uModeParam;
uniform float uSeed;
uniform int   uDebugMode;
uniform vec3  uBgColor;

out vec4 fragColor;

const float PI = 3.14159265359;

struct FurSpec {
    float furHeight;
    float pileBreak;
    float density;
    float beta;
    float seed;
    int   colorMode;
    int   lightMode;
};

FurSpec furSpecDefault() {
    FurSpec s;
    float lenMul = clamp(uLength > 0.0 ? uLength : 1.0, 0.35, 2.0);
    float denMul = clamp(uDensity > 0.0 ? uDensity : 1.0, 0.35, 2.0);
    s.furHeight  = 0.072 * lenMul;     // thicker upright plush pile than zebra
    s.pileBreak  = 0.35 + 0.55 * clamp(uModeParam, 0.0, 1.0);
    s.density    = denMul;
    s.beta       = 0.34;               // soft, broad powdery velvet roughness
    s.seed       = uSeed;
    s.colorMode  = uColorMode;
    s.lightMode  = uLightMode;
    return s;
}

// ------------------------------------------------------------------ 3D hashing & Voronoi
float hash12(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float hash13(vec3 q) {
    q = fract(q * 0.1031);
    q += dot(q, q.zyx + 31.32);
    return fract((q.x + q.y) * q.z);
}
vec3 hash33(vec3 q) {
    q = fract(q * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yxz + 33.33);
    return fract((q.xxy + q.yxx) * q.zyx);
}
float vnoise3(vec3 p) {
    vec3 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(mix(hash13(i), hash13(i + vec3(1,0,0)), f.x),
            mix(hash13(i + vec3(0,1,0)), hash13(i + vec3(1,1,0)), f.x), f.y),
        mix(mix(hash13(i + vec3(0,0,1)), hash13(i + vec3(1,0,1)), f.x),
            mix(hash13(i + vec3(0,1,1)), hash13(i + vec3(1,1,1)), f.x), f.y),
        f.z);
}
float fbm3(vec3 p) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 4; i++) {
        s += a * vnoise3(p);
        p = p * 2.04 + vec3(1.7, 3.1, 2.3);
        a *= 0.5;
    }
    return s;
}

// 3D Voronoi returning (borderDist, F1, cellHash) — seamless in 3D, zero UV poles
vec3 voronoi3Fast(vec3 x, float jitter, out vec3 cellCenter) {
    vec3 n = floor(x), f = x - n;
    float md = 8.0, md2 = 8.0;
    vec3 mr = vec3(0.0), mg = vec3(0.0);
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + 0.5 + jitter * (o - 0.5) - f;
                float d = dot(r, r);
                if (d < md) {
                    md2 = md;
                    md = d;
                    mr = r;
                    mg = g;
                } else if (d < md2) {
                    md2 = d;
                }
            }
        }
    }
    cellCenter = n + mg;
    float d1 = sqrt(md);
    float d2 = sqrt(md2);
    return vec3(d2 - d1, d1, hash13(cellCenter));
}

// ------------------------------------------------------------------ anatomical base form
// Plump Rex rabbit flank/haunch: slightly pear-shaped cushion with a gentle
// dorsal-lateral swell so the upright velvet pile breaks softly across the crown.
float furBaseSDF(vec3 p, FurSpec s) {
    vec3 q = p;
    q.y += 0.04 * q.x * q.x - 0.03;
    vec3 r = vec3(0.76, 0.58, 0.64);
    // Subtle haunch fullness toward -X
    r.y *= 1.0 + 0.08 * smoothstep(0.3, -0.5, q.x);
    vec3 qn = q / r;
    float k0 = length(qn);
    float k1 = length(qn / r);
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}

float furOuterBound(vec3 p, FurSpec s) {
    return furBaseSDF(p, s) - s.furHeight * 1.10;
}

vec3 baseNormal(vec3 p, FurSpec s) {
    vec2 e = vec2(1.5e-3, -1.5e-3);
    return normalize(
        e.xyy * furBaseSDF(p + e.xyy, s) +
        e.yyx * furBaseSDF(p + e.yyx, s) +
        e.yxy * furBaseSDF(p + e.yxy, s) +
        e.xxx * furBaseSDF(p + e.xxx, s)
    );
}

// ------------------------------------------------------------------ regional flow
// Rex coat stands nearly upright (~82 deg) with only a faint caudal-ventral drift
vec3 furFlowDir(vec3 p, vec3 n, FurSpec s) {
    vec3 drift = vec3(0.65, -0.35, 0.0);
    vec3 t = drift - n * dot(drift, n);
    float l = length(t);
    t = (l > 1e-4) ? (t / l) : vec3(1.0, 0.0, 0.0);
    // Upright dominant: ~85% normal, ~15% gentle drift
    return normalize(n * 0.94 + t * 0.18);
}

// ------------------------------------------------------------------ procedural velvet sample
vec4 furSample(vec3 p, vec3 n, float h, float hNorm, FurSpec s,
               out vec3 tangent, out vec3 albedo, out float rough, out int compId) {
    vec3 upFlow = furFlowDir(p, n, s);
    // Back-trace upright hair shaft to skin follicle root
    vec3 pRoot = p - upFlow * (h * 0.96);

    // 1. Organic softly-warped velvet nap domains (no polygonal Voronoi cracks!)
    // Real Rex plush shows soft, irregular micro-partings and gentle nap direction shifts.
    vec3 warp = vec3(
        vnoise3(pRoot * 7.5 + vec3(s.seed, 1.3, 4.1)) - 0.5,
        vnoise3(pRoot * 7.5 + vec3(5.2, s.seed + 2.7, 1.9)) - 0.5,
        vnoise3(pRoot * 7.5 + vec3(2.8, 6.1, s.seed + 8.3)) - 0.5
    );
    vec3 pNap = pRoot + warp * 0.085;

    // Smooth multi-scale nap direction perturbation (creates softly broken velvet highlights)
    vec3 napTilt = vec3(
        vnoise3(pNap * 14.0 + vec3(1.1, 3.4, 7.2)) - 0.5,
        vnoise3(pNap * 14.0 + vec3(6.3, 1.8, 2.9)) - 0.5,
        vnoise3(pNap * 14.0 + vec3(3.7, 8.2, 5.1)) - 0.5
    );
    napTilt -= n * dot(napTilt, n);

    // Soft multi-scale plush pile undulation (gentle dimples & tuft breaks, no contour rings)
    float partField = 0.55 * vnoise3(pNap * 16.0 + vec3(s.seed * 2.1, 0.7, 3.3))
                    + 0.45 * vnoise3(pNap * 32.0 + vec3(4.3, s.seed + 1.9, 7.1));
    float partDip = smoothstep(0.24, 0.66, partField);
    float partDepth = mix(1.0, 0.86 + 0.14 * partDip, s.pileBreak * smoothstep(0.35, 0.95, hNorm));
    // 2. Ultra-fine dense upright fibres (Rex has ~15-22 um fine hairs at extreme density)
    float fScale = 148.0 * sqrt(s.density);
    vec3 pFibre = pRoot * fScale + napTilt * (hNorm * 2.2);
    vec3 c1;
    vec3 v1 = voronoi3Fast(pFibre, 0.92, c1);
    float fineGrain = vnoise3(pRoot * fScale * 1.9 + vec3(4.1, 2.7, 8.3));
    float mesoGrain = vnoise3(pNap * 38.0 + vec3(9.1, 2.2, 5.4));

    // Blunt-sheared uniform plush height [0.85, 0.99] modulated softly by nap folds
    float tipHeight = (0.86 + 0.11 * v1.z + 0.03 * mesoGrain) * partDepth;

    // Blunt shaft profile: stays full almost to tip, then softly rounds off (not spiky!)
    float relH = clamp(hNorm / max(tipHeight, 0.1), 0.0, 1.0);
    float rad = mix(0.58, 0.30, pow(relH, 2.2));
    float strandCov = smoothstep(rad + 0.16, rad - 0.08, v1.y);
    float tipCut = smoothstep(tipHeight + 0.025, tipHeight - 0.055, hNorm);

    // Dense velvety under-packing: upright shafts pack tightly near skin and mid-pile
    float plushFill = mix(0.92, 0.42, pow(relH, 1.4)) * (0.76 + 0.24 * fineGrain) * mix(0.55, 1.0, partDip);
    float density = clamp(max(strandCov * 0.92, plushFill) * tipCut, 0.0, 1.0);
    // Clean zero at outer bound hNorm == 1.0 (eliminates any outer shell halo!)
    density *= smoothstep(1.0, 0.88, hNorm);
    density *= clamp(s.density, 0.35, 2.0);

    // Per-fibre tangent: nearly perpendicular to skin with organic nap tilt
    vec3 microJitter = (hash33(c1 + 19.1) - 0.5) * 0.26;
    tangent = normalize(upFlow + napTilt * (0.48 + 0.25 * hNorm) + microJitter);

    // Castor Rex agouti colour banding along the upright shaft:
    //   0.00 - 0.32: slate blue-grey under-colour
    //   0.32 - 0.68: warm rufous-fawn intermediate band
    //   0.68 - 1.00: rich mahogany-chestnut plush tips with subtle dark ticking
    float tone = 0.55 * v1.z + 0.25 * fineGrain + 0.20 * mesoGrain;
    if (s.colorMode == 1) {
        float g = mix(0.28, 0.52, smoothstep(0.05, 0.90, hNorm)) * (0.86 + 0.14 * tone);
        g *= mix(0.84, 1.0, partDip);
        albedo = vec3(g);
        rough = s.beta;
        compId = 0;
    } else if (s.colorMode == 2) {
        // Uniform cool-taupe plush test (isolates softly broken velvet highlight)
        vec3 baseC = vec3(0.42, 0.38, 0.35) * (0.88 + 0.14 * tone);
        albedo = baseC * mix(0.68, 1.02, smoothstep(0.0, 0.88, hNorm));
        rough = s.beta * 0.92;
        compId = 0;
    } else {
        vec3 slateBase = vec3(0.11, 0.12, 0.14);
        vec3 fawnMid   = vec3(0.42, 0.25, 0.13);
        vec3 mahogTip  = mix(vec3(0.26, 0.145, 0.082), vec3(0.15, 0.088, 0.052), smoothstep(0.50, 0.95, tone));
        vec3 col = mix(slateBase, fawnMid, smoothstep(0.16, 0.48, hNorm));
        col = mix(col, mahogTip, smoothstep(0.54, 0.85, hNorm));
        float ventral = smoothstep(0.18, -0.46, pRoot.y);
        col = mix(col, col * vec3(1.20, 1.14, 1.04) + vec3(0.05, 0.035, 0.02), ventral * 0.42);
        albedo = col;
        rough = s.beta;
        compId = partDip < 0.35 ? 1 : 0;
    }

    return vec4(albedo, density);
}

// ------------------------------------------------------------------ Velvet-pile fibre shading
float gaussLobe(float x, float b) {
    return exp(-0.5 * x * x / (b * b)) / (b * 2.5066283);
}

vec3 furShadeFibre(vec3 T, vec3 N, vec3 L, vec3 V, vec3 albedo,
                   float rough, float shadow, float scatter, int compId) {
    float sI = clamp(dot(L, T), -1.0, 1.0);
    float sR = clamp(dot(V, T), -1.0, 1.0);
    float tI = asin(sI), tR = asin(sR);
    float th = 0.5 * (tI + tR);

    float cI = sqrt(max(1.0 - sI * sI, 0.0));
    float cR = sqrt(max(1.0 - sR * sR, 0.0));

    // Softly broken velvet sheen: upright fibres catch light across their flanks at
    // grazing view angles, softly broken by per-domain nap tilt without a hard rim ring
    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float wrapNL = clamp((dot(N, L) + 0.46) / 1.46, 0.0, 1.0);
    float velvetGrazing = pow(1.0 - ndv, 2.8) * smoothstep(0.0, 0.28, ndv) * (0.30 + 0.70 * wrapNL);

    // Broad longitudinal fibre reflection (blunt tips + high roughness scatter broadly)
    float rLobe = gaussLobe(th + 0.02, rough) * cI * cR * 0.22;
    vec3 spec = (vec3(0.40) + 0.60 * albedo) * clamp(rLobe, 0.0, 0.45);

    // Powdery velvet sheen (softly broken by local upright nap tilt)
    float tuftBreak = 0.55 + 0.45 * clamp(dot(T, N), 0.0, 1.0);
    vec3 sheen = mix(albedo * 1.30 + vec3(0.04), vec3(0.82, 0.78, 0.72), 0.26) * velvetGrazing * 0.42 * tuftBreak;

    // Soft multi-scattered plush diffuse
    vec3 diff = albedo * (0.70 * wrapNL + 0.30 * cI * wrapNL) * 0.92;

    // Gentle backlit velvet rim (controlled, never white-glowing)
    float backRim = pow(clamp(dot(-L, V), 0.0, 1.0), 3.2) * pow(1.0 - ndv, 2.2);
    vec3 trans = (albedo * 0.85 + vec3(0.06)) * backRim * scatter * 0.38;

    return (diff + spec + sheen) * shadow + trans;
}

// ------------------------------------------------------------------ lighting & backdrop
void getLights(int mode, out vec3 L1, out vec3 C1, out vec3 L2, out vec3 C2, out vec3 amb) {
    if (mode == 1) {
        L1 = normalize(vec3(0.58, 0.72, 0.62));
        C1 = vec3(1.55);
        L2 = normalize(vec3(-0.70, 0.35, -0.45));
        C2 = vec3(0.55);
        amb = vec3(0.22);
    } else if (mode == 2) {
        L1 = normalize(vec3(0.92, 0.18, -0.32));
        C1 = vec3(2.15, 2.06, 1.94);
        L2 = normalize(vec3(-0.65, 0.45, 0.55));
        C2 = vec3(0.22, 0.24, 0.28);
        amb = vec3(0.10);
    } else if (mode == 3) {
        L1 = normalize(vec3(-0.22, 0.48, -0.88));
        C1 = vec3(2.35, 2.25, 2.10);
        L2 = normalize(vec3(0.55, 0.35, 0.75));
        C2 = vec3(0.32, 0.34, 0.38);
        amb = vec3(0.11);
    } else {
        L1 = normalize(vec3(0.62, 0.74, 0.58));
        C1 = vec3(1.68, 1.60, 1.48);
        L2 = normalize(vec3(-0.72, 0.38, -0.58));
        C2 = vec3(0.58, 0.64, 0.74);
        amb = vec3(0.21, 0.21, 0.22);
    }
}

vec3 studioBackdrop(vec3 ro, vec3 rd, FurSpec s) {
    if (uBgColor.x >= 0.0) return uBgColor;
    float g = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.21, 0.21, 0.22), vec3(0.33, 0.34, 0.36), smoothstep(0.25, 0.9, g));
    if (rd.y < -0.001) {
        float tf = (-0.70 - ro.y) / rd.y;
        if (tf > 0.0 && tf < 18.0) {
            vec3 fp = ro + rd * tf;
            float r2 = dot(fp.xz, fp.xz);
            float sh = 1.0 - 0.50 * exp(-r2 * 1.35);
            vec3 flr = vec3(0.245, 0.24, 0.23) * sh;
            return mix(sky, flr, exp(-tf * 0.14));
        }
    }
    return sky;
}

// ------------------------------------------------------------------ main volumetric renderer
vec3 furRender(vec3 ro, vec3 rd, FurSpec s) {
    vec3 bg = studioBackdrop(ro, rd, s);

    float bRad = 1.08 + s.furHeight;
    float b = dot(ro, rd);
    float c = dot(ro, ro) - bRad * bRad;
    float disc = b * b - c;
    if (disc < 0.0) return bg;
    float tNear = max(0.0, -b - sqrt(disc));
    float tFar  = -b + sqrt(disc);
    if (tFar <= 0.0) return bg;

    float t = tNear;
    bool hitEnv = false;
    for (int i = 0; i < 48; i++) {
        float d = furOuterBound(ro + rd * t, s);
        if (d < 0.0015) { hitEnv = true; break; }
        t += max(d * 0.85, 0.004);
        if (t > tFar) break;
    }
    if (!hitEnv) return bg;

    vec3 L1, C1, L2, C2, amb;
    getLights(s.lightMode, L1, C1, L2, C2, amb);

    float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 19.0);
    float stepBase = clamp(s.furHeight / 26.0, 0.0022, 0.0068);
    t += jitter * stepBase;

    vec3 accum = vec3(0.0);
    float trans = 1.0;
    int volSteps = 0;
    bool hitSkin = false;
    vec3 skinPos = vec3(0.0);

    for (int i = 0; i < 72; i++) {
        volSteps = i;
        if (trans < 0.012 || t > tFar) break;
        vec3 p = ro + rd * t;
        float dBase = furBaseSDF(p, s);

        if (dBase <= 0.0) {
            hitSkin = true;
            skinPos = p - rd * (dBase * 0.5);
            break;
        }
        if (dBase >= s.furHeight) {
            t += max((dBase - s.furHeight) * 0.75, stepBase * 1.5);
            continue;
        }

        float hNorm = clamp(dBase / max(s.furHeight, 1e-4), 0.0, 1.0);
        vec3 n = baseNormal(p, s);

        vec3 T, alb;
        float rough;
        int compId;
        vec4 samp = furSample(p, n, dBase, hNorm, s, T, alb, rough, compId);

        if (samp.a > 0.005) {
            // Deep velvet self-shadowing: crevices stay rich and dark
            float selfDepth = (1.0 - hNorm) * (1.15 * s.density);
            float nDotL1 = dot(n, L1);
            float bodyVis1 = smoothstep(-0.24, 0.28, nDotL1);
            float sh1 = exp(-2.15 * selfDepth / max(0.32, nDotL1 + 0.38)) * bodyVis1;
            float sh2 = exp(-1.55 * selfDepth) * smoothstep(-0.30, 0.35, dot(n, L2));
            float rimScatter = smoothstep(0.45, 0.98, hNorm) * (1.0 - 0.55 * selfDepth);

            vec3 lit = furShadeFibre(T, n, L1, -rd, alb, rough, sh1, rimScatter, compId) * C1
                     + furShadeFibre(T, n, L2, -rd, alb, rough, sh2, rimScatter * 0.45, compId) * C2
                     + alb * amb * mix(0.28, 1.0, hNorm);

            if (uDebugMode == 1) lit = T * 0.5 + 0.5;
            else if (uDebugMode == 2) lit = compId == 1 ? vec3(0.18, 0.32, 0.65) : vec3(0.75, 0.52, 0.32);
            else if (uDebugMode == 3) lit = vec3(float(volSteps) / 72.0, hNorm, 0.25);

            // High optical density of plush pile
            float sigmaT = samp.a * 42.0 * (0.072 / max(s.furHeight, 0.02));
            float alpha = 1.0 - exp(-sigmaT * stepBase);
            accum += trans * alpha * lit;
            trans *= (1.0 - alpha);
        }

        t += stepBase;
    }

    if (hitSkin && trans > 0.008) {
        vec3 n = baseNormal(skinPos, s);
        vec3 skinCol = (s.colorMode == 1) ? vec3(0.16)
                     : (s.colorMode == 2) ? vec3(0.16, 0.14, 0.13)
                     : vec3(0.08, 0.085, 0.095); // dark slate-blue undercoat base
        float nl1 = max(dot(n, L1), 0.0);
        float nl2 = max(dot(n, L2), 0.0);
        vec3 skinLit = skinCol * (C1 * nl1 * 0.28 + C2 * nl2 * 0.25 + amb * 0.35);
        accum += trans * skinLit;
        trans = 0.0;
    }

    return accum + trans * bg;
}

vec3 acesToneMap(vec3 x) {
    return (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14);
}

void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    vec3 ro = (length(uCamPos) > 1e-4) ? uCamPos : vec3(0.42, 0.48, 2.55);
    vec3 ta = uCamTarget;
    float fov = (uCamFov > 1.0) ? uCamFov : 34.0;

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    float fl = 0.5 / tan(radians(fov) * 0.5);
    vec3 rd = normalize(cu * uv.x + cv * uv.y + cw * fl);

    FurSpec s = furSpecDefault();
    vec3 col = furRender(ro, rd, s);
    if (uDebugMode == 0) {
        col = acesToneMap(max(col, vec3(0.0)));
        col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    }
    fragColor = vec4(col, 1.0);
}
