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
const float FOIL_HALF_THICK = 0.0042;

// -----------------------------------------------------------------------------
// Deterministic Hashes & Value Noise
// -----------------------------------------------------------------------------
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

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

// -----------------------------------------------------------------------------
// Developable Triangulated Crumple Field (Witten Ridges & d-Cone Vertices)
// -----------------------------------------------------------------------------
vec3 sheetVertex(vec2 id, float seed, float sharpness) {
    vec2 rnd = hash22(id + seed);
    vec2 jitter = (rnd - 0.5) * 0.54; // Strictly within [-0.27, +0.27] -> convex quads
    float h = hash12(id * 1.37 + seed * 7.13);
    // Push vertex heights slightly toward bimodal peaks/valleys for crisp d-cone contrast
    float hContrast = mix(h, smoothstep(0.12, 0.88, h), 0.35 + 0.45 * sharpness);
    // Checkerboard alternating modulation enhances saddle/peak d-cone structure
    float alt = mod(id.x + id.y, 2.0);
    hContrast = mix(hContrast, mix(0.12, 0.94, alt), 0.22);
    return vec3(id + jitter, hContrast);
}

struct TriSample {
    float h;
    vec2 grad;
    float ridgeProx; // 0.0 on Witten ridge, 1.0 at facet center
    float dConeProx; // 1.0 at d-cone vertex, 0.0 away
    float facetId;
};

TriSample evalTriLayer(vec2 p, float scale, float seed, float amp, float bowAmt, float sharpness) {
    vec2 gp = p * scale;
    vec2 base = floor(gp - 0.5);

    vec3 V[9];
    for (int j = 0; j < 3; j++) {
        for (int i = 0; i < 3; i++) {
            vec2 id = base + vec2(float(i), float(j));
            V[j * 3 + i] = sheetVertex(id, seed, sharpness);
        }
    }

    float bestMinBary = -1e9;
    vec3 bestBary = vec3(1.0, 0.0, 0.0);
    vec3 bA = V[0], bB = V[1], bC = V[3];
    vec2 bestGrad = vec2(0.0);
    float bestFacetId = 0.0;

    for (int qy = 0; qy < 2; qy++) {
        for (int qx = 0; qx < 2; qx++) {
            vec3 v00 = V[qy * 3 + qx];
            vec3 v10 = V[qy * 3 + qx + 1];
            vec3 v01 = V[(qy + 1) * 3 + qx];
            vec3 v11 = V[(qy + 1) * 3 + qx + 1];

            // Delaunay-like shorter diagonal split for organic facet shapes
            vec2 d0 = v11.xy - v00.xy;
            vec2 d1 = v10.xy - v01.xy;
            bool splitMain = dot(d0, d0) <= dot(d1, d1);

            for (int t = 0; t < 2; t++) {
                vec3 A, B, C;
                if (splitMain) {
                    if (t == 0) { A = v00; B = v10; C = v11; }
                    else        { A = v00; B = v11; C = v01; }
                } else {
                    if (t == 0) { A = v00; B = v10; C = v01; }
                    else        { A = v10; B = v11; C = v01; }
                }

                vec2 e0 = B.xy - A.xy;
                vec2 e1 = C.xy - A.xy;
                vec2 ep = gp - A.xy;
                float det = e0.x * e1.y - e1.x * e0.y;
                float invDet = 1.0 / (det + 1e-7);
                float v = (ep.x * e1.y - e1.x * ep.y) * invDet;
                float w = (e0.x * ep.y - ep.x * e0.y) * invDet;
                float u = 1.0 - v - w;

                float mB = min(u, min(v, w));
                if (mB > bestMinBary) {
                    bestMinBary = mB;
                    bestBary = vec3(u, v, w);
                    bA = A; bB = B; bC = C;
                    float dBA = B.z - A.z;
                    float dCA = C.z - A.z;
                    bestGrad = vec2(
                        (e1.y * dBA - e0.y * dCA) * invDet,
                        (-e1.x * dBA + e0.x * dCA) * invDet
                    );
                    bestFacetId = hash12(floor((A.xy + B.xy + C.xy) * 3.17) + seed);
                }
            }
        }
    }

    vec3 bw = max(bestBary, 0.0);
    bw /= max(bw.x + bw.y + bw.z, 1e-6);

    float hLin = bw.x * bA.z + bw.y * bB.z + bw.z * bC.z;
    // Gentle developable bowing inside facet (vanishes on all 3 edges -> C0 continuous)
    float bowSign = (bestFacetId - 0.5) * 2.0;
    float hBow = bowSign * bowAmt * (bw.x * bw.y * bw.z * 27.0);

    TriSample ts;
    ts.h = (hLin + hBow) * amp;
    ts.grad = bestGrad * (scale * amp);
    ts.ridgeProx = clamp(min(bw.x, min(bw.y, bw.z)) * 3.0, 0.0, 1.0);
    ts.dConeProx = clamp((max(bw.x, max(bw.y, bw.z)) - 0.55) / 0.45, 0.0, 1.0);
    ts.facetId = bestFacetId;
    return ts;
}

// -----------------------------------------------------------------------------
// Sheet Coordinates, Crumple Heightfield, and Foil SDF
// -----------------------------------------------------------------------------
vec2 toSheetCoords(vec2 xz) {
    // Slight diagonal studio placement on the dark bench
    return rot2(0.24) * xz;
}

struct FoilEval {
    float height;
    vec2 grad;
    float ridgeProx;
    float dConeProx;
    float facetId;
    float dEdge;
    vec2 sheetUV;
};

FoilEval evalFoil(vec2 xz) {
    float openVal = clamp(uOpen, 0.0, 1.0);
    vec2 q = toSheetCoords(xz);

    // Subtle inextensible sheet foreshortening as crumple deepens
    float shrink = 1.0 - 0.11 * openVal;
    vec2 qSheet = q / shrink;

    // Primary developable macro facets & d-cone network
    float amp1 = mix(0.115, 0.275, openVal);
    float bow1 = mix(0.055, 0.028, openVal);
    TriSample t1 = evalTriLayer(qSheet + vec2(0.18, -0.11), 2.55, 11.7, amp1, bow1, openVal);

    // Secondary crisp crease network (rotated 38 deg)
    vec2 q2 = rot2(0.66) * qSheet;
    float amp2 = mix(0.028, 0.072, openVal);
    float bow2 = mix(0.04, 0.018, openVal);
    TriSample t2 = evalTriLayer(q2 + vec2(-0.42, 0.31), 5.4, 37.3, amp2, bow2, openVal);

    // Tertiary fine foil crinkle facets (rotated 73 deg)
    vec2 q3 = rot2(1.27) * qSheet;
    float amp3 = mix(0.005, 0.016, openVal);
    TriSample t3 = evalTriLayer(q3 + vec2(0.73, 0.19), 11.8, 83.1, amp3, 0.0, openVal);

    // Dramatic lifted & curled front-right corner so copper underside + thin edge show clearly
    float cornerField = smoothstep(0.18, 0.92, q.x * 0.78 + q.y * 0.65);
    float liftCorner = cornerField * cornerField * mix(0.14, 0.25, openVal);
    vec2 gradLift = (2.0 * cornerField * mix(0.14, 0.25, openVal)) *
                    vec2(0.78, 0.65) * 1.1;

    // Gentle secondary lift on back-left edge for sculptural three-point bench contact
    float backLiftF = smoothstep(0.32, 0.98, -q.x * 0.70 - q.y * 0.72);
    float liftBack = backLiftF * backLiftF * mix(0.06, 0.12, openVal);

    // Anchor lowest points right onto the bench (y = 0) with zero clipping
    float hTotal = 0.0055 + t1.h + t2.h + t3.h + liftCorner + liftBack;
    // Slight sculptural dip in the middle-left so contact points sit firmly on bench
    float anchorDip = 0.022 * exp(-dot(q - vec2(-0.18, 0.12), q - vec2(-0.18, 0.12)) * 3.2);
    hTotal = max(FOIL_HALF_THICK + 0.0012, hTotal - anchorDip);

    // Approximate world-space gradient for Lipschitz-safe raymarching
    vec2 g2 = rot2(-0.66) * t2.grad;
    vec2 g3 = rot2(-1.27) * t3.grad;
    vec2 gradSheet = (t1.grad + g2 + g3) / shrink + gradLift;
    vec2 gradWorld = rot2(-0.24) * gradSheet;

    // Crinkled rectangular foil sheet boundary with subtle torn-roll micro-edge
    vec2 halfSize = vec2(0.76, 0.56) * shrink;
    vec2 crinkleWarp = vec2(
        0.028 * sin(q.y * 5.2 + 0.7) + 0.014 * (t1.h / max(amp1, 0.01) - 0.5),
        0.026 * cos(q.x * 4.7 - 0.4) + 0.012 * (t2.h / max(amp2, 0.01) - 0.5)
    );
    vec2 bq = abs(q + crinkleWarp) - halfSize;
    float dBox = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0) - 0.012;
    // Subtle torn foil edge serration
    float tear = (vnoise(q * 34.0) - 0.5) * 0.0045;
    float dEdge = dBox + tear;

    FoilEval fe;
    fe.height = hTotal;
    fe.grad = gradWorld;
    fe.ridgeProx = min(t1.ridgeProx, mix(1.0, t2.ridgeProx, 0.65));
    fe.dConeProx = max(t1.dConeProx, t2.dConeProx * 0.55);
    fe.facetId = t1.facetId;
    fe.dEdge = dEdge;
    fe.sheetUV = qSheet;
    return fe;
}

float mapHero(vec3 p) {
    // Fast loose bounding box check outside the foil volume
    vec3 bp = abs(p - vec3(0.0, 0.30, 0.0)) - vec3(1.10, 0.36, 0.92);
    float dBound = length(max(bp, 0.0)) + min(max(bp.x, max(bp.y, bp.z)), 0.0);
    if (dBound > 0.12) {
        return dBound;
    }

    FoilEval fe = evalFoil(p.xz);
    float invLip = 1.0 / sqrt(1.0 + dot(fe.grad, fe.grad));
    invLip = clamp(invLip, 0.32, 1.0);

    float dSurf = (abs(p.y - fe.height) * invLip) - FOIL_HALF_THICK;
    vec2 w = vec2(fe.dEdge, dSurf);
    float dFoil = min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.0006;
    return dFoil;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule 1)
// -----------------------------------------------------------------------------
vec3 calcHeroNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.00065;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Rule 3: no ph!)
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 p, vec3 N, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    vec3 ro = p + N * 0.014;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.005 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Ambient occlusion against hero + bench
float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.014 + 0.032 * float(i);
        float d = mapScene(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.14, 1.0);
}

// -----------------------------------------------------------------------------
// High-Contrast Studio Softbox + Negative-Fill Flag Environment
// -----------------------------------------------------------------------------
float softboxPatch(vec3 rd, vec3 centerDir, vec3 rightAxis, vec3 upAxis, vec2 halfExt, float edgeSoft) {
    float denom = dot(rd, centerDir);
    if (denom <= 0.05) return 0.0;
    vec3 proj = rd / denom - centerDir;
    float u = abs(dot(proj, rightAxis));
    float v = abs(dot(proj, upAxis));
    float sx = 1.0 - smoothstep(halfExt.x - edgeSoft, halfExt.x + edgeSoft, u);
    float sy = 1.0 - smoothstep(halfExt.y - edgeSoft, halfExt.y + edgeSoft, v);
    // Subtle softbox diffuser falloff toward corners
    float radial = 1.0 - 0.22 * clamp(length(vec2(u / halfExt.x, v / halfExt.y)), 0.0, 1.0);
    return sx * sy * radial;
}

vec3 sampleStudioEnv(vec3 rd, float rough) {
    rd = normalize(rd);
    float edge = mix(0.035, 0.38, rough * rough);
    float drift = 0.04 * sin(uTime * 0.35);

    // Base dark charcoal studio cyclorama (lifted above zero to guarantee 0% black)
    float upGrad = smoothstep(-0.15, 0.85, rd.y);
    vec3 col = mix(vec3(0.048, 0.050, 0.056), vec3(0.115, 0.122, 0.135), upGrad);

    // Floor bounce when reflection ray points downward
    if (rd.y < 0.0) {
        float fl = smoothstep(0.0, -0.55, rd.y);
        col = mix(col, vec3(0.038, 0.040, 0.045), fl);
    }

    if (uLightMode == 0 || uLightMode == 1) {
        // HERO / NEUTRAL STUDIO: Overhead key softbox + right strip rim + cool fill + crisp negative-fill flags
        vec3 keyDir = normalize(vec3(-0.42 + drift, 0.78, 0.45));
        vec3 keyR = normalize(cross(vec3(0.0, 1.0, 0.0), keyDir));
        vec3 keyU = cross(keyDir, keyR);
        float keyBox = softboxPatch(rd, keyDir, keyR, keyU, vec2(0.56, 0.38), edge);

        vec3 rimDir = normalize(vec3(0.76, 0.46, -0.45));
        vec3 rimR = normalize(cross(vec3(0.0, 1.0, 0.0), rimDir));
        vec3 rimU = cross(rimDir, rimR);
        float rimStrip = softboxPatch(rd, rimDir, rimR, rimU, vec2(0.16, 0.62), edge * 0.85);

        vec3 fillDir = normalize(vec3(-0.82, 0.30, -0.48));
        vec3 fillR = normalize(cross(vec3(0.0, 1.0, 0.0), fillDir));
        vec3 fillU = cross(fillDir, fillR);
        float fillCard = softboxPatch(rd, fillDir, fillR, fillU, vec2(0.45, 0.34), edge * 1.3);

        // High-contrast negative-fill flags between softboxes so adjacent facets snap dramatically
        vec3 flag1Dir = normalize(vec3(0.18, 0.56, 0.78));
        vec3 f1R = normalize(cross(vec3(0.0, 1.0, 0.0), flag1Dir));
        vec3 f1U = cross(flag1Dir, f1R);
        float negFlag1 = softboxPatch(rd, flag1Dir, f1R, f1U, vec2(0.32, 0.46), edge * 0.75);

        vec3 flag2Dir = normalize(vec3(0.38, 0.78, -0.46));
        vec3 f2R = normalize(cross(vec3(0.0, 1.0, 0.0), flag2Dir));
        vec3 f2U = cross(flag2Dir, f2R);
        float negFlag2 = softboxPatch(rd, flag2Dir, f2R, f2U, vec2(0.28, 0.38), edge * 0.75);

        vec3 keyTint  = (uLightMode == 1) ? vec3(1.0) : vec3(1.03, 0.99, 0.95);
        vec3 rimTint  = (uLightMode == 1) ? vec3(1.0) : vec3(0.92, 0.96, 1.04);
        vec3 fillTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.86, 0.91, 1.00);

        col += keyTint  * keyBox   * 2.25;
        col += rimTint  * rimStrip * 2.05;
        col += fillTint * fillCard * 0.52;

        // Carve crisp dark studio negative-fill reflections (floor at ~0.032 linear -> never black)
        float flagMask = clamp(max(negFlag1, negFlag2), 0.0, 1.0);
        col = mix(col, vec3(0.034, 0.036, 0.041), flagMask * (0.88 - 0.35 * rough));
    } else if (uLightMode == 2) {
        // GRAZING: Low raking side strip light + dark overhead negative-fill canopy
        vec3 rakeDir = normalize(vec3(0.92, 0.24, 0.28));
        vec3 rR = normalize(cross(vec3(0.0, 1.0, 0.0), rakeDir));
        vec3 rU = cross(rakeDir, rR);
        float rakeStrip = softboxPatch(rd, rakeDir, rR, rU, vec2(0.70, 0.16), edge * 0.8);

        vec3 oppDir = normalize(vec3(-0.88, 0.28, -0.35));
        vec3 oR = normalize(cross(vec3(0.0, 1.0, 0.0), oppDir));
        vec3 oU = cross(oppDir, oR);
        float oppBounce = softboxPatch(rd, oppDir, oR, oU, vec2(0.52, 0.24), edge * 1.4);

        col *= 0.65;
        col += vec3(1.08, 0.97, 0.88) * rakeStrip * 2.55;
        col += vec3(0.75, 0.85, 1.00) * oppBounce * 0.42;
    } else {
        // BACKLIT: Strong rear cyclorama softbox + soft front bounce card
        vec3 backDir = normalize(vec3(-0.08, 0.38, -0.92));
        vec3 bR = normalize(cross(vec3(0.0, 1.0, 0.0), backDir));
        vec3 bU = cross(backDir, bR);
        float backBox = softboxPatch(rd, backDir, bR, bU, vec2(0.78, 0.42), edge);

        vec3 frontDir = normalize(vec3(0.22, 0.48, 0.85));
        vec3 fR = normalize(cross(vec3(0.0, 1.0, 0.0), frontDir));
        vec3 fU = cross(frontDir, fR);
        float frontCard = softboxPatch(rd, frontDir, fR, fU, vec2(0.45, 0.30), edge * 1.5);

        col *= 0.72;
        col += vec3(1.04, 0.99, 0.94) * backBox   * 2.45;
        col += vec3(0.84, 0.90, 1.00) * frontCard * 0.38;
    }

    if (uLightMode == 1) {
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }
    return col;
}

// -----------------------------------------------------------------------------
// PBR Microfacet GGX Direct Specular + Fresnel
// -----------------------------------------------------------------------------
vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 fresnelSchlickRoughness(float cosTheta, vec3 F0, float rough) {
    return F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

float distributionGGX(vec3 N, vec3 H, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float NdotH = max(dot(N, H), 0.0);
    float denom = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / (PI * denom * denom + 1e-6);
}

float geometrySmith(float NdotV, float NdotL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NdotV / (NdotV * (1.0 - k) + k);
    float gl = NdotL / (NdotL * (1.0 - k) + k);
    return gv * gl;
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 radiance, vec3 albedo, vec3 F0, float metallic, float rough) {
    float NdotL = max(dot(N, L), 0.0);
    if (NdotL <= 0.0) return vec3(0.0);
    float NdotV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);

    float D = distributionGGX(N, H, rough);
    float G = geometrySmith(NdotV, NdotL, rough);
    vec3 F = fresnelSchlick(max(dot(H, V), 0.0), F0);

    vec3 spec = (D * G * F) / (4.0 * NdotV * NdotL + 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metallic);
    return (kD * albedo / PI + spec) * radiance * NdotL;
}

// -----------------------------------------------------------------------------
// Tone Mapping (ACES Filmic)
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
// Camera Setup (Hero & ~2.5x Macro)
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float fov) {
    float sway = 0.035 * sin(uTime * 0.28);
    if (uCamMode == 1) {
        // ~2.5x Macro close-up on Witten ridge junction, d-cone vertex, and lifted copper-backed edge
        ro = vec3(0.62 + sway * 0.4, 0.36, 0.72);
        ta = vec3(0.24, 0.14, 0.16);
        fov = 0.72;
    } else {
        // Hero three-quarter elevated studio shot
        ro = vec3(0.55 + sway, 1.18, 1.88);
        ta = vec3(0.02, 0.11, -0.02);
        fov = 0.68;
    }
}

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    vec3 ro, ta;
    float fov;
    getCamera(ro, ta, fov);

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    vec3 rd = normalize(fw + uv.x * rt * fov + uv.y * up * fov);

    // Primary raymarch (conservative step near thin foil sheet)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.00045) {
            hit = true;
            break;
        }
        // Conservative step near the foil volume to avoid tunneling thin 8mm sheet
        float stepScale = (p.y < 0.55 && length(p.xz) < 1.35) ? 0.72 : 0.95;
        t += d * stepScale;
        if (t > tMax) break;
    }

    // Studio cyclorama background
    vec3 col = sampleStudioEnv(rd, 0.62) * 0.68;

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        // Configure primary & rim lights per uLightMode
        vec3 L1, L2;
        vec3 C1, C2;
        if (uLightMode == 2) {
            L1 = normalize(vec3(0.92, 0.24, 0.28));
            L2 = normalize(vec3(-0.75, 0.35, -0.45));
            C1 = vec3(2.40, 2.18, 1.98);
            C2 = vec3(0.45, 0.52, 0.64);
        } else if (uLightMode == 3) {
            L1 = normalize(vec3(-0.10, 0.42, -0.90));
            L2 = normalize(vec3(0.32, 0.55, 0.77));
            C1 = vec3(2.35, 2.24, 2.12);
            C2 = vec3(0.48, 0.54, 0.62);
        } else {
            L1 = normalize(vec3(-0.42, 0.78, 0.45));
            L2 = normalize(vec3(0.76, 0.46, -0.45));
            C1 = (uLightMode == 1) ? vec3(2.05) : vec3(2.12, 2.04, 1.96);
            C2 = (uLightMode == 1) ? vec3(1.15) : vec3(1.08, 1.15, 1.26);
        }

        vec3 V = -rd;

        if (isBench) {
            // Dark slate/anodized studio bench with subtle micro-grain & contact shadows
            vec3 N = vec3(0.0, 1.0, 0.0);
            float grain = vnoise(p.xz * 42.0) * 0.5 + vnoise(p.xz * 125.0) * 0.5;
            vec3 benchAlbedo = vec3(0.052, 0.055, 0.062) * (0.90 + 0.20 * grain);
            if (uLightMode == 1) {
                benchAlbedo = vec3(0.056) * (0.90 + 0.20 * grain);
            }
            float rough = 0.52 + 0.14 * grain;
            vec3 F0 = vec3(0.04);

            float sh1 = calcSoftShadow(p, N, L1, 3.2, 10.0);
            float sh2 = calcSoftShadow(p, N, L2, 3.2, 8.0);
            float ao = calcAO(p, N);

            vec3 direct = evalDirectLight(N, V, L1, C1, benchAlbedo, F0, 0.0, rough) * sh1
                        + evalDirectLight(N, V, L2, C2, benchAlbedo, F0, 0.0, rough) * sh2;

            // Subtle glossy studio floor reflection + warm copper bounce directly beneath lifted foil
            vec3 R = reflect(-V, N);
            vec3 envSpec = sampleStudioEnv(R, rough) * fresnelSchlickRoughness(max(dot(N, V), 0.0), F0, rough);
            vec3 envDiff = sampleStudioEnv(N, 0.95) * benchAlbedo * 0.45;

            // Subtle warm copper/silver under-foil bounce glow on the bench right underneath the sheet
            FoilEval feBench = evalFoil(p.xz);
            float underMask = smoothstep(0.18, -0.05, feBench.dEdge) * exp(-feBench.height * 4.5);
            vec3 bounceTint = (uLightMode == 1) ? vec3(0.11) : vec3(0.16, 0.085, 0.052);
            vec3 bounce = bounceTint * underMask * (0.45 + 0.55 * sh1);

            col = (direct + envDiff + envSpec * 0.55 + bounce) * ao;

            // Smooth studio cyclorama horizon fade
            float distFade = smoothstep(2.4, 9.5, length(p.xz));
            vec3 bgCol = sampleStudioEnv(rd, 0.62) * 0.68;
            col = mix(col, bgCol, distFade);
        } else {
            // HERO: Crumpled brushed-silver / copper-backed metallic aluminum foil
            vec3 N = calcHeroNormal(p);
            FoilEval fe = evalFoil(p.xz);

            // Identify top face (brushed silver aluminum), underside (brushed copper), or paper-thin rim
            float signedY = p.y - fe.height;
            float isUnderside = smoothstep(0.0005, -0.0018, signedY);
            float isRim = smoothstep(-0.0085, -0.0010, fe.dEdge) * (1.0 - abs(N.y) * 0.65);

            // Anisotropic brushed metal micro-striations in sheet coordinates
            vec2 brushUV = fe.sheetUV * vec2(22.0, 210.0);
            float brush = vnoise(brushUV) - 0.5;
            float microGrain = vnoise(fe.sheetUV * 95.0) - 0.5;

            // Perturb normal slightly along the brushed rolling direction & Witten ridge micro-yield
            vec3 tangent = normalize(cross(N, vec3(0.0, 0.0, 1.0) + vec3(0.001, 0.0, 0.0)));
            vec3 bitangent = normalize(cross(N, tangent));
            float ridgeLine = 1.0 - smoothstep(0.0, 0.09, fe.ridgeProx);
            N = normalize(N + bitangent * (brush * 0.022) + tangent * (microGrain * 0.008));

            // Metallic reflectance F0: bright silver aluminum top vs warm brushed copper underside
            vec3 silverF0 = vec3(0.91, 0.925, 0.945);
            vec3 copperF0 = vec3(0.95, 0.61, 0.46);
            vec3 rimF0    = vec3(0.96, 0.88, 0.80);

            if (uLightMode == 1) {
                silverF0 = vec3(0.92);
                copperF0 = vec3(0.74);
                rimF0    = vec3(0.88);
            }

            vec3 F0 = mix(silverF0, copperF0, isUnderside);
            F0 = mix(F0, rimF0, clamp(isRim * 0.8, 0.0, 1.0));

            // Subtle per-facet & ridge roughness variation (razor Witten ridges have micro-yield sheen)
            float baseRough = mix(0.115, 0.165, isUnderside);
            float rough = clamp(
                baseRough + 0.032 * (fe.facetId - 0.5) + 0.055 * ridgeLine + 0.025 * fe.dConeProx + 0.015 * brush,
                0.075, 0.30
            );

            float sh1 = calcSoftShadow(p, N, L1, 2.4, 14.0);
            float sh2 = calcSoftShadow(p, N, L2, 2.4, 12.0);
            float ao = calcAO(p, N);

            vec3 direct = evalDirectLight(N, V, L1, C1, vec3(0.02), F0, 0.98, rough) * sh1
                        + evalDirectLight(N, V, L2, C2, vec3(0.02), F0, 0.98, rough) * sh2;

            // High-contrast studio softbox & negative-fill reflection snapping across facets
            vec3 R = reflect(-V, N);
            float NdotV = max(dot(N, V), 0.001);
            vec3 Fenv = fresnelSchlickRoughness(NdotV, F0, rough);
            vec3 envRefl = sampleStudioEnv(R, rough);

            // Multi-bounce metallic inter-reflection in deep concave valleys & d-cone creases
            float valleyOcc = smoothstep(0.95, 0.25, ao);
            vec3 multiBounce = F0 * F0 * sampleStudioEnv(normalize(mix(R, N, 0.55)), 0.55) * (0.38 * valleyOcc);

            // Crisp specular catchlight on paper-thin foil edge rim
            float rimGlint = isRim * pow(1.0 - NdotV, 2.2) * (0.45 + 0.55 * sh1);

            col = direct + (envRefl * Fenv + multiBounce) * mix(0.32, 1.0, ao) + F0 * rimGlint * 0.48;
        }
    }

    // Subtle exposure balance and ACES filmic tone mapping (keeps hero lum cleanly in 12..245)
    col *= 0.86;
    col = acesToneMap(col);

    // Subtle studio vignette
    vec2 vigUV = gl_FragCoord.xy / uResolution - 0.5;
    float vig = 1.0 - 0.22 * dot(vigUV, vigUV);
    col *= vig;

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Gamma to sRGB
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
