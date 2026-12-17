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

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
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

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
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

float vnoise3(vec3 p) {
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
    return mix(
        mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y),
        mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y),
        u.z
    );
}

float fbm2(vec2 p) {
    float s = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return s;
}

float fbm3(vec3 p) {
    float s = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        s += a * vnoise3(p);
        p = p * 2.04 + vec3(13.7, 29.3, 41.1);
        a *= 0.5;
    }
    return s;
}

// Voronoi edge distance for jagged tectonic tension cracks
vec2 voronoiEdge(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    vec2 mg, mr;
    float md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
            }
        }
    }
    md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            if (dot(mr - r, mr - r) > 0.0001) {
                md = min(md, dot(0.5 * (mr + r), normalize(r - mr)));
            }
        }
    }
    return vec2(md, hash12(n + mg));
}

// -----------------------------------------------------------------------------
// SDF Helpers
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * h * k * (1.0 / 6.0);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdEllipsoid(vec3 p, vec3 r) {
    float k0 = length(p / r);
    float k1 = length(p / (r * r));
    return k0 * (k0 - 1.0) / max(k1, 0.0001);
}

// -----------------------------------------------------------------------------
// Pahoehoe Flow Coordinates, Ropy Fold Field & Tension Tear Field
// -----------------------------------------------------------------------------
vec2 flowCoords(vec3 p) {
    // Rotate slightly so flow sweeps organically across camera view
    float c = 0.94;
    float s = 0.34;
    vec2 xz = mat2(c, -s, s, c) * p.xz;
    return xz;
}

// Returns vec4(tearMask, tearFloorDepth, lipMask, glowProximity)
vec4 evalTears(vec3 p) {
    float openAmt = clamp(uOpen, 0.0, 1.0);
    vec2 uv = flowCoords(p);
    float creep = uTime * 0.14;

    // Domain warp for fractured obsidian basalt edges
    vec2 warp1 = vec2(
        fbm2(uv * 2.6 + vec2(0.0, -creep * 0.45)),
        fbm2(uv * 2.6 + vec2(5.2, 1.3 - creep * 0.45))
    ) - 0.5;
    vec2 warp2 = vec2(
        fbm2(uv * 6.8 + warp1 * 1.4),
        fbm2(uv * 6.8 + warp1 * 1.4 + vec2(9.1, 4.7))
    ) - 0.5;

    vec2 wuv = uv + warp1 * 0.28 + warp2 * 0.065;

    // Primary arcuate inflation tear sweeping across the crown
    float arc1 = abs((wuv.y - 0.16) + 0.50 * wuv.x * wuv.x - 0.16 * sin(wuv.x * 2.3));
    // Secondary diverging diagonal tension tear on the front-left flank
    float arc2 = abs((wuv.y + 0.28) + 0.34 * wuv.x * wuv.x - 0.38 * wuv.x);
    // Longitudinal inflation split running toward the front toe
    float arc3 = abs(wuv.x - 0.11 * sin(wuv.y * 2.5) + 0.08) + max(0.0, -wuv.y - 0.12) * 0.45;

    // Voronoi secondary crustal cracks (kept finer than primary tears)
    vec2 vor = voronoiEdge(uv * 2.15 + warp1 * 0.42 + vec2(0.0, -creep * 0.35));

    // Combine fissure distances
    float dMain = min(arc1, min(arc2 * 1.18, arc3 * 1.28));
    float dCrack = min(dMain, vor.x * 0.92 + 0.028);

    // Mask tears away from the very bottom grounded rim so lava stays sealed on bench
    float rimFade = smoothstep(0.06, 0.25, p.y) * smoothstep(1.28, 0.68, length(uv * vec2(1.05, 0.88)));

    // Disciplined widening with uOpen (0..1) so dark ropy crust plates stay clearly legible at uOpen=1
    float baseWidth = mix(0.017, 0.048, openAmt) * rimFade;
    float edgeSoft = mix(0.012, 0.018, openAmt);

    float tearMask = (1.0 - smoothstep(baseWidth * 0.45, baseWidth + edgeSoft, dCrack)) * rimFade;

    // Smooth U-shaped carved depth profile (bounded derivative for clean raymarching)
    float tearFloor = (1.0 - smoothstep(0.0, baseWidth * 1.45 + edgeSoft * 1.35, dCrack)) * rimFade;
    tearFloor = tearFloor * tearFloor * (3.0 - 2.0 * tearFloor);

    // Subtle curled fractured basalt lip right outside the tear edge
    float lip = smoothstep(baseWidth * 0.75, baseWidth * 1.45, dCrack)
              * (1.0 - smoothstep(baseWidth * 1.45, baseWidth * 2.55 + 0.032, dCrack))
              * rimFade;

    // Tight proximity field so warm orange bounce hugs only adjacent ridge faces (never browns whole lobe)
    float glowProx = exp(-dCrack * mix(18.0, 11.5, openAmt)) * smoothstep(0.03, 0.18, p.y);

    return vec4(tearMask, tearFloor, lip, glowProx);
}

// -----------------------------------------------------------------------------
// Hero Lava Lobe SDF
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    vec2 uv = flowCoords(p);
    float creep = uTime * 0.22;

    // Base viscous pahoehoe tongue built from 3 overlapping sub-lobes
    vec3 q1 = vec3(uv.x, p.y - 0.16, uv.y + 0.05);
    float lobe1 = sdEllipsoid(q1, vec3(1.02, 0.44, 1.22));

    // Bulging forward snout lobe
    vec3 q2 = vec3(uv.x - 0.24, p.y - 0.12, uv.y - 0.68);
    float lobe2 = sdEllipsoid(q2, vec3(0.62, 0.34, 0.66));

    // Lateral secondary toe on the left flank
    vec3 q3 = vec3(uv.x + 0.56, p.y - 0.11, uv.y - 0.18);
    float lobe3 = sdEllipsoid(q3, vec3(0.56, 0.30, 0.74));

    // Rear feeding ridge
    vec3 q4 = vec3(uv.x + 0.12, p.y - 0.22, uv.y + 0.68);
    float lobe4 = sdEllipsoid(q4, vec3(0.74, 0.44, 0.64));

    float baseLobe = smin(lobe1, lobe2, 0.26);
    baseLobe = smin(baseLobe, lobe3, 0.24);
    baseLobe = smin(baseLobe, lobe4, 0.28);

    // Flatten the underside cleanly onto the y = 0 studio bench with a viscous rounded meniscus
    float bottomCut = -p.y + 0.002;
    baseLobe = smax(baseLobe, bottomCut, 0.085);

    // Broad organic viscous undulation
    float macroNoise = fbm2(uv * 1.45 + vec2(2.3, -1.7)) - 0.5;
    baseLobe -= macroNoise * 0.058 * smoothstep(0.02, 0.22, p.y);

    // Finer concentric ropy pahoehoe skin folds (parabolic arcs advected by flow)
    float flowWarp = (fbm2(uv * 2.1 + vec2(3.1, -creep * 0.35)) - 0.5) * 0.22;
    float arcPhase = (uv.y + 0.56 * uv.x * uv.x + flowWarp) * 15.5 - creep * 2.8;

    // Skewed compressed viscous buckling wave + nested secondary cords
    float rope1 = sin(arcPhase + 0.42 * sin(arcPhase));
    float rope2 = sin(arcPhase * 2.0 + 0.30 * sin(arcPhase * 2.0) + 1.1);
    float rope3 = sin(arcPhase * 4.0 + flowWarp * 6.0);

    // Secondary finer ropes along lateral lobes
    float sidePhase = (uv.y - 0.45 * uv.x + 0.42 * uv.x * uv.x) * 18.5 - creep * 2.4;
    float sideRope = sin(sidePhase + 0.32 * sin(sidePhase));

    float topMask = smoothstep(0.05, 0.26, p.y);
    float ropeDisp = (rope1 * 0.028 + rope2 * 0.010 + rope3 * 0.0032 + sideRope * 0.007) * topMask;

    // Fine glassy micro-wrinkles & stretched flow striations
    float micro = (fbm3(vec3(uv * 11.5, p.y * 6.5 - creep * 0.3)) - 0.5) * 0.008 * topMask;

    // Tension tears carved cleanly into the crust (Lipschitz-safe depth)
    vec4 tears = evalTears(p);
    float openAmt = clamp(uOpen, 0.0, 1.0);
    float tearDepth = mix(0.048, 0.082, openAmt) * tears.y;
    float lipLift = 0.014 * tears.z;

    // Molten interior gentle billowing inside wide tears
    float magmaBillow = (vnoise2(uv * 12.0 + vec2(0.0, -uTime * 0.35)) - 0.5) * 0.009 * tears.x;

    // Attenuate ropy folds inside open molten tears so magma looks fluid
    float crustWeight = 1.0 - tears.x * 0.88;
    float d = baseLobe - (ropeDisp + micro) * crustWeight - lipLift + tearDepth - magmaBillow;

    // Strict Lipschitz factor to eliminate stair-stepping/banding on steep crevices & close-ups
    return d * 0.38;
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule 1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0014;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Rule 3)
// -----------------------------------------------------------------------------
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.005 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Ambient Occlusion
// -----------------------------------------------------------------------------
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.02 + 0.075 * float(i);
        float d = map(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Physically-Inspired Planck Blackbody Magma Color (900K -> 1950K)
// -----------------------------------------------------------------------------
vec3 planckMagma(float tempK) {
    // Normalize 900K..1950K -> 0..1
    float t = clamp((tempK - 900.0) / 1050.0, 0.0, 1.0);
    vec3 c0 = vec3(0.28, 0.012, 0.002); // dark cherry red
    vec3 c1 = vec3(0.95, 0.14,  0.012); // glowing crimson-orange
    vec3 c2 = vec3(1.00, 0.48,  0.055); // bright molten orange
    vec3 c3 = vec3(1.00, 0.84,  0.34);  // incandescent yellow-gold
    vec3 c4 = vec3(1.00, 0.97,  0.84);  // white-yellow core

    vec3 col = mix(c0, c1, smoothstep(0.00, 0.28, t));
    col = mix(col, c2, smoothstep(0.25, 0.56, t));
    col = mix(col, c3, smoothstep(0.54, 0.82, t));
    col = mix(col, c4, smoothstep(0.80, 1.00, t));
    return col;
}

// -----------------------------------------------------------------------------
// Studio Sky with Softboxes + Negative-Fill Flags (Zero-Bug Rule 4)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd, int lightMode) {
    // Base dark gallery cyclorama gradient
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 sky = mix(vec3(0.045, 0.048, 0.055), vec3(0.11, 0.115, 0.128), smoothstep(0.45, 0.95, up));

    // Softbox directions by lighting mode
    vec3 box1Dir = normalize(vec3(-0.62, 0.66, 0.42));
    vec3 box2Dir = normalize(vec3(0.72, 0.42, -0.55));
    vec3 box3Dir = normalize(vec3(0.05, 0.94, 0.20));

    vec3 box1Col = vec3(1.35, 1.28, 1.20);
    vec3 box2Col = vec3(0.82, 0.94, 1.15);
    vec3 box3Col = vec3(0.42, 0.44, 0.48);

    if (lightMode == 1) {
        // Pure neutral studio softboxes
        box1Col = vec3(1.25);
        box2Col = vec3(0.75);
        box3Col = vec3(0.48);
        sky = vec3(mix(0.08, 0.16, smoothstep(0.42, 0.95, up)));
    } else if (lightMode == 2) {
        // Grazing raking softbox
        box1Dir = normalize(vec3(-0.92, 0.24, 0.30));
        box2Dir = normalize(vec3(0.86, 0.22, -0.45));
        box1Col = vec3(1.55, 1.44, 1.32);
        box2Col = vec3(0.55, 0.65, 0.80);
        box3Col = vec3(0.22, 0.24, 0.28);
    } else if (lightMode == 3) {
        // Dramatic backlit studio rim
        box1Dir = normalize(vec3(-0.25, 0.44, -0.86));
        box2Dir = normalize(vec3(0.55, 0.36, -0.75));
        box1Col = vec3(1.75, 1.65, 1.55);
        box2Col = vec3(0.95, 1.05, 1.22);
        box3Col = vec3(0.24, 0.25, 0.28);
    }

    // Rectangular-ish softbox falloffs
    float sb1 = smoothstep(0.74, 0.94, dot(rd, box1Dir));
    float sb2 = smoothstep(0.78, 0.95, dot(rd, box2Dir));
    float sb3 = smoothstep(0.68, 0.92, dot(rd, box3Dir));

    // Negative-fill flags on left & right mid-horizon to carve specular contrast
    float negFlagL = smoothstep(0.62, 0.88, dot(rd, normalize(vec3(-0.96, 0.14, -0.22))));
    float negFlagR = smoothstep(0.62, 0.88, dot(rd, normalize(vec3(0.95, 0.18, 0.25))));
    float negMask = 1.0 - 0.68 * max(negFlagL, negFlagR);

    vec3 env = sky * negMask + sb1 * box1Col + sb2 * box2Col + sb3 * box3Col;
    return env;
}

// -----------------------------------------------------------------------------
// GGX Microfacet Specular Helper
// -----------------------------------------------------------------------------
vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

float distGGX(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = NdotH * NdotH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 0.0001);
}

float geomSmith(float NdotV, float NdotL, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float g1 = NdotV / (NdotV * (1.0 - k) + k);
    float g2 = NdotL / (NdotL * (1.0 - k) + k);
    return g1 * g2;
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0) {
    float NdotL = max(dot(N, L), 0.0);
    if (NdotL <= 0.0) return vec3(0.0);
    float NdotV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NdotH = max(dot(N, H), 0.0);
    float HdotV = max(dot(H, V), 0.0);

    vec3 F = fresnelSchlick(HdotV, F0);
    float D = distGGX(NdotH, rough);
    float G = geomSmith(NdotV, NdotL, rough);

    vec3 spec = (D * G * F) / max(4.0 * NdotV * NdotL, 0.001);
    vec3 kD = (vec3(1.0) - F);
    return (kD * albedo / PI + spec) * lightCol * NdotL;
}

// Thin-film chilled obsidian glass iridescence (peacock blue / bronze / violet)
vec3 obsidianIridescence(float NdotV, vec3 p) {
    float film = 1.65 + 0.75 * fbm2(flowCoords(p) * 3.8 + vec2(p.y * 2.5));
    float opd = film * (1.0 - 0.65 * NdotV);
    vec3 phase = 6.28318 * (opd + vec3(0.02, 0.28, 0.58));
    vec3 irid = 0.5 + 0.5 * cos(phase);
    // Tint subtly toward natural volcanic basaltic glass hues (cobalt, bronze, violet)
    irid = mix(vec3(0.42, 0.45, 0.52), irid, 0.72);
    float graz = pow(clamp(1.0 - NdotV, 0.0, 1.0), 2.2);
    return irid * graz;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Calibrated: 0% Black, 0% Clipped -> 10..248 sRGB)
// -----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    vec3 mapped = clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    // Gentle top ceiling at 0.90 linear (~243/255 sRGB) so bright magma cores never clip
    return mapped * 0.90;
}

// -----------------------------------------------------------------------------
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: 0 = sculptural hero view, 1 = ~2.5x macro on ropy folds + glowing tear
    vec3 ro = vec3(0.42, 1.72, 2.58);
    vec3 ta = vec3(0.02, 0.24, 0.06);
    float fov = 2.05;

    if (uCamMode == 1) {
        ro = vec3(0.18, 0.86, 1.12);
        ta = vec3(0.00, 0.30, 0.10);
        fov = 2.65;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarch scene (high-precision steps for zero stair-stepping in close-up & crevices)
    float t = 0.0;
    float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 200; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    // Studio cyclorama background
    vec3 bg = studioEnv(rd, uLightMode);
    float bgGrad = smoothstep(-0.15, 0.55, rd.y);
    vec3 col = mix(vec3(0.042, 0.044, 0.050), bg * 0.55, bgGrad);
    if (uLightMode == 1) {
        col = vec3(mix(0.09, 0.16, bgGrad));
    }

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-Bug Rule 2
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = calcNormal(p);
        vec3 V = -rd;
        float NdotV = max(dot(N, V), 0.001);
        float ao = calcAO(p, N);

        // Lighting rig by mode
        vec3 L1 = normalize(vec3(-0.62, 0.68, 0.40));
        vec3 C1 = vec3(2.25, 2.15, 2.02);
        vec3 L2 = normalize(vec3(0.74, 0.40, -0.54));
        vec3 C2 = vec3(1.18, 1.32, 1.58);
        vec3 L3 = normalize(vec3(0.08, 0.92, 0.25));
        vec3 C3 = vec3(0.42, 0.44, 0.48);

        if (uLightMode == 1) {
            C1 = vec3(2.15);
            C2 = vec3(1.05);
            C3 = vec3(0.55);
        } else if (uLightMode == 2) {
            L1 = normalize(vec3(-0.92, 0.24, 0.30));
            C1 = vec3(2.85, 2.68, 2.48);
            L2 = normalize(vec3(0.86, 0.22, -0.45));
            C2 = vec3(0.82, 0.94, 1.12);
            C3 = vec3(0.24, 0.26, 0.30);
        } else if (uLightMode == 3) {
            L1 = normalize(vec3(-0.22, 0.42, -0.88));
            C1 = vec3(3.10, 2.95, 2.80);
            L2 = normalize(vec3(0.55, 0.36, -0.75));
            C2 = vec3(1.35, 1.48, 1.68);
            C3 = vec3(0.28, 0.30, 0.34);
        }

        // Zero-Bug Rule 3: Hero-only soft shadows with bias p + N * 0.014
        float sh1 = softShadow(p + N * 0.014, L1, 6.0, 10.0);
        float sh2 = softShadow(p + N * 0.014, L2, 6.0, 8.0);

        float openAmt = clamp(uOpen, 0.0, 1.0);

        if (isBench) {
            // Honed dark basalt studio bench
            float grain = fbm2(p.xz * 7.5);
            float pores = vnoise2(p.xz * 28.0);
            vec3 benchAlbedo = mix(vec3(0.042, 0.043, 0.048), vec3(0.068, 0.066, 0.064), grain);
            benchAlbedo *= (0.86 + 0.14 * pores);
            float benchRough = mix(0.36, 0.56, grain);
            vec3 benchF0 = vec3(0.045);

            if (uLightMode == 1) {
                benchAlbedo = vec3(0.18 + 0.03 * grain);
                benchRough = 0.52;
            }

            vec3 direct = evalDirectLight(N, V, L1, C1, benchAlbedo, benchRough, benchF0) * sh1
                        + evalDirectLight(N, V, L2, C2, benchAlbedo, benchRough, benchF0) * sh2
                        + evalDirectLight(N, V, L3, C3, benchAlbedo, benchRough, benchF0) * ao;

            vec3 R = reflect(-V, N);
            vec3 envSpec = studioEnv(R, uLightMode) * fresnelSchlick(NdotV, benchF0) * (1.0 - benchRough * 0.65);
            vec3 envDiff = studioEnv(N, uLightMode) * benchAlbedo * 0.65;

            vec3 surf = direct + (envDiff + envSpec) * ao;

            // Warm orange magma bounce light spilled onto the basalt bench around the lava lobe
            if (uLightMode != 1) {
                float lobeDist = max(dHero, 0.0);
                float benchGlow = exp(-lobeDist * 2.35) * mix(0.45, 1.05, openAmt);
                // Stronger near front/side tears
                float tearBias = 0.65 + 0.35 * fbm2(p.xz * 1.8);
                vec3 magmaBounceCol = vec3(1.0, 0.28, 0.035);
                surf += magmaBounceCol * benchGlow * tearBias * (benchAlbedo * 3.8 + vec3(0.06) * fresnelSchlick(NdotV, benchF0));
            }

            // Smooth fade into studio cyclorama horizon
            float fog = smoothstep(3.8, 12.5, length(p.xz));
            col = mix(surf, col, fog);
        } else {
            // Hero Pahoehoe Lava Lobe
            vec4 tears = evalTears(p);
            float tearMask = tears.x;
            float tearFloor = tears.y;
            float lipMask = tears.z;
            float glowProx = tears.w;

            vec2 fuv = flowCoords(p);
            float microTex = fbm3(vec3(fuv * 11.0, p.y * 8.0));
            float striae = vnoise2(vec2(fuv.x * 24.0, fuv.y * 5.0));

            // Cooled charcoal-obsidian basalt crust material (cool dark volcanic glass, never brown)
            vec3 crustAlbedo = mix(vec3(0.014, 0.015, 0.018), vec3(0.036, 0.038, 0.042), microTex);
            // Slightly dusty matte basalt in deep fold troughs, razor-glossy obsidian on stretched rope crests
            float crestFactor = smoothstep(0.10, 0.52, N.y) * (1.0 - lipMask * 0.40);
            float roughSharp = mix(0.17, 0.075, crestFactor * (0.65 + 0.35 * striae));
            float roughBroad = mix(0.62, 0.40, microTex);
            vec3 crustF0 = vec3(0.075);

            // Chilled glassy-obsidian thin-film iridescence on smooth crust crests
            vec3 iridTint = vec3(0.0);
            if (uLightMode != 1) {
                iridTint = obsidianIridescence(NdotV, p) * crestFactor * (1.0 - tearMask);
                crustF0 = mix(crustF0, vec3(0.125) + iridTint * 0.30, 0.78);
            } else {
                // Pure neutral grayscale clay mode: zero emission, neutral albedo
                crustAlbedo = vec3(0.36 + 0.06 * microTex);
                roughSharp = 0.44;
                roughBroad = 0.62;
                crustF0 = vec3(0.04);
            }

            // Dual-lobe specular + diffuse studio lighting (strong sharp glassy obsidian highlights)
            vec3 dSharp = evalDirectLight(N, V, L1, C1, crustAlbedo, roughSharp, crustF0) * sh1
                        + evalDirectLight(N, V, L2, C2, crustAlbedo, roughSharp, crustF0) * sh2;
            vec3 dBroad = evalDirectLight(N, V, L1, C1, crustAlbedo, roughBroad, vec3(0.035)) * sh1
                        + evalDirectLight(N, V, L2, C2, crustAlbedo, roughBroad, vec3(0.035)) * sh2
                        + evalDirectLight(N, V, L3, C3, crustAlbedo, roughBroad, vec3(0.035)) * ao;
            vec3 direct = mix(dBroad, dSharp, 0.68);

            // Studio softbox IBL reflection (gives glassy obsidian its crisp museum highlights)
            vec3 R = reflect(-V, N);
            vec3 envR = studioEnv(R, uLightMode);
            vec3 envN = studioEnv(N, uLightMode);
            vec3 F_ibl = fresnelSchlick(NdotV, crustF0);
            vec3 envSpec = envR * F_ibl * mix(0.65, 1.38, crestFactor);
            vec3 envDiff = envN * crustAlbedo * 0.72;

            vec3 crustCol = direct + (envDiff + envSpec) * ao;

            if (uLightMode != 1) {
                // Iridescent obsidian grazing sheen
                crustCol += iridTint * (envR * 0.65 + vec3(0.06)) * ao;

                // Tight warm orange bounce light from glowing tears onto immediately adjacent crust ridges
                float eps = 0.022;
                vec2 tearGrad = vec2(
                    evalTears(p + vec3(eps, 0.0, 0.0)).w - evalTears(p - vec3(eps, 0.0, 0.0)).w,
                    evalTears(p + vec3(0.0, 0.0, eps)).w - evalTears(p - vec3(0.0, 0.0, eps)).w
                );
                vec3 bounceDir = normalize(vec3(tearGrad.x, 0.22, tearGrad.y) + vec3(0.0001));
                float bounceWrap = clamp(dot(N, bounceDir) * 0.75 + 0.25, 0.0, 1.0);
                float bounceSpec = pow(max(dot(reflect(-V, N), bounceDir), 0.0), 16.0) * crestFactor;

                float bounceStrength = glowProx * (1.0 - tearMask * 0.75) * mix(0.55, 1.05, openAmt);
                vec3 bounceColor = mix(vec3(1.0, 0.22, 0.02), vec3(1.0, 0.38, 0.05), openAmt);
                crustCol += bounceColor * bounceStrength * (bounceWrap * (crustAlbedo * 3.2 + vec3(0.045)) + bounceSpec * 0.55);

                // Incandescent Planck blackbody magma inside tension tears
                float convect = fbm2(fuv * 7.5 + vec2(uTime * 0.12, -uTime * 0.26));
                float convect2 = vnoise2(fuv * 16.0 - vec2(0.0, uTime * 0.32));
                // Darker viscous cooling crust filaments floating inside the magma channel
                float crustSkim = smoothstep(0.54, 0.78, convect * 0.68 + convect2 * 0.32) * (1.0 - tearFloor * 0.45);

                // Temperature rises deep in the tear and with uOpen (keeps rich orange/red rim around white-yellow core)
                float pulse = 0.5 + 0.5 * sin(uTime * 1.4 + fuv.y * 3.5);
                float tempK = 940.0
                            + pow(tearFloor, 1.15) * mix(540.0, 860.0, openAmt)
                            + convect * 140.0
                            + pulse * 48.0
                            - crustSkim * 380.0;

                vec3 magmaCol = planckMagma(tempK);
                // Controlled HDR emission so ACES renders vivid incandescent glow without washing out
                float emitGain = mix(1.30, 3.10, pow(tearFloor, 1.35)) * mix(0.85, 1.18, openAmt);
                vec3 emission = magmaCol * emitGain * smoothstep(0.08, 0.58, tearMask);

                // Blend cooled fractured crust into molten incandescent magma
                float moltenMix = smoothstep(0.22, 0.76, tearMask) * (1.0 - crustSkim * 0.48);
                col = mix(crustCol, crustCol * 0.15 + emission, moltenMix);
                // Inner-wall cherry-orange thermal glow right along the fractured basalt lip
                col += planckMagma(1020.0 + openAmt * 210.0) * lipMask * 0.22 * mix(0.55, 1.05, openAmt);
            } else {
                // Pure neutral grayscale output for LightMode 1
                float luma = dot(crustCol, vec3(0.2126, 0.7152, 0.0722));
                col = vec3(luma);
            }
        }
    }

    // Subtle studio floor lift to guarantee 0% crushed black while preserving deep volcanic contrast
    col = max(col, vec3(0.006));

    // Calibrated ACES filmic tone map + sRGB gamma
    col = acesToneMap(col);
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    // Subtle photographic vignette (never crushes corners to black)
    float vig = 1.0 - 0.16 * dot(uv, uv);
    col *= clamp(vig, 0.80, 1.0);

    if (uLightMode == 1) {
        float g = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(g);
    }

    fragColor = vec4(col, 1.0);
}
