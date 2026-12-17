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
// 10_expansion_joint_elastomeric_sealant.glsl
// 3D cutaway architectural joint assembly: two chamfered broomed-concrete
// sidewalk slabs grounded on a studio bench, bridged by a smooth concave
// dark-gray polyurethane elastomeric sealant bead seated over a visible
// closed-cell polyethylene foam backer rod in the front cutaway cross-section.
// uOpen (0..1) pulls the slabs apart to demonstrate elastic tensile necking
// and concave deepening of the rubberized sealant bead.
// ============================================================================

const float PI = 3.14159265359;

// Material IDs
const float MAT_CONCRETE_TOP  = 1.0;
const float MAT_CONCRETE_CUT  = 2.0;
const float MAT_SEALANT       = 3.0;
const float MAT_BACKER_ROD    = 4.0;

// Assembly constants
const float SLAB_W    = 0.92;
const float SLAB_H    = 0.72;
const float SLAB_Z    = 0.88;
const float CHAMFER   = 0.034;

// ----------------------------------------------------------------------------
// Procedural hashes, noise & Voronoi
// ----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash12(i + vec2(0.0, 0.0)), hash12(i + vec2(1.0, 0.0)), u.x),
        mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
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
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + 11.7;
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * vnoise3(p);
        p = p * 2.04 + vec3(7.3, 13.1, 5.7);
        a *= 0.5;
    }
    return v;
}

// Voronoi returning (minDist, secondMinDist, cellID)
vec3 voronoi2(vec2 x) {
    vec2 n = floor(x);
    vec2 f = fract(x);
    float md1 = 8.0;
    float md2 = 8.0;
    float id = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md1) {
                md2 = md1;
                md1 = d;
                id = hash12(n + g + 19.3);
            } else if (d < md2) {
                md2 = d;
            }
        }
    }
    return vec3(sqrt(md1), sqrt(md2), id);
}

// ----------------------------------------------------------------------------
// SDF primitives & smooth boolean helpers
// ----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

// ----------------------------------------------------------------------------
// Joint kinematics driven by uOpen (0..1)
// ----------------------------------------------------------------------------
struct JointParams {
    float open;
    float halfGap;
    float rodY;
    float rodRx;
    float rodRy;
    float yEdge;
    float topSag;
    float botNeck;
};

JointParams getJointParams() {
    JointParams jp;
    jp.open    = clamp(uOpen, 0.0, 1.0);
    jp.halfGap = mix(0.115, 0.215, jp.open);
    jp.rodY    = mix(0.405, 0.392, jp.open);
    jp.rodRx   = jp.halfGap + mix(0.006, 0.003, jp.open);
    jp.rodRy   = mix(0.145, 0.116, jp.open);
    jp.yEdge   = SLAB_H - 0.042;
    jp.topSag  = mix(0.032, 0.106, jp.open);
    jp.botNeck = 0.026 * jp.open;
    return jp;
}

// ----------------------------------------------------------------------------
// Concrete slab SDF (symmetric left & right slabs)
// ----------------------------------------------------------------------------
float sdConcreteSlabs(vec3 p, JointParams jp) {
    // Mirror across X to evaluate both slabs simultaneously
    float ax = abs(p.x);
    float slabCenterX = jp.halfGap + SLAB_W * 0.5;
    vec3 q = vec3(ax - slabCenterX, p.y - SLAB_H * 0.5, p.z);

    // Base rounded concrete block grounded cleanly at y = 0
    float dBox = sdRoundBox(q, vec3(SLAB_W * 0.5, SLAB_H * 0.5, SLAB_Z), 0.007);

    // Architectural 45-degree chamfer along top inner joint edge
    // Inner face is at ax = jp.halfGap, top face is at p.y = SLAB_H
    float lx = ax - jp.halfGap;
    float ly = SLAB_H - p.y;
    float dChamfer = (CHAMFER - (lx + ly)) * 0.70710678;
    float d = smax(dBox, dChamfer, 0.006);

    // Subtle broom-finish micro-relief on top surface (outside the smooth tooled margin)
    if (d < 0.03 && p.y > SLAB_H - 0.025) {
        float broomMask = smoothstep(0.085, 0.145, lx) * smoothstep(SLAB_Z, SLAB_Z - 0.025, abs(p.z));
        if (broomMask > 0.001) {
            // Transverse broom bristles run perpendicular to the joint (ridges along X, varying with Z)
            float stria1 = sin(p.z * 165.0 + vnoise2(vec2(p.x * 3.0, p.z * 12.0)) * 2.2);
            float stria2 = sin(p.z * 310.0 + hash12(floor(vec2(p.z * 48.0, 1.0))) * 6.28);
            float broom = (stria1 * 0.65 + stria2 * 0.35) * 0.0013 * broomMask;
            d -= broom;
        }
    }

    return d;
}

// ----------------------------------------------------------------------------
// Closed-cell polyethylene foam backer rod SDF
// ----------------------------------------------------------------------------
float sdBackerRod(vec3 p, JointParams jp) {
    vec2 q = vec2(p.x / jp.rodRx, (p.y - jp.rodY) / jp.rodRy);
    float lenQ = length(q);
    // Accurate ellipse distance approximation
    float dEll = (lenQ - 1.0) * min(jp.rodRx, jp.rodRy);
    // Cutaway end slightly proud (+0.005) at front face for crisp reading
    float dZ = abs(p.z) - (SLAB_Z + 0.004);
    float d = smax(dEll, dZ, 0.004);
    return d;
}

// ----------------------------------------------------------------------------
// Concave polyurethane elastomeric sealant bead SDF
// ----------------------------------------------------------------------------
float sdSealantBead(vec3 p, JointParams jp) {
    float hg = jp.halfGap;
    float xClamped = clamp(abs(p.x), 0.0, hg);
    float t = xClamped / hg;

    // Subtle longitudinal hand-tooling ripple along Z
    float toolWave = 0.0012 * sin(p.z * 11.5) * (1.0 - t * t);

    // Top concave meniscus profile: smooth parabolic/quartic U-channel
    // Meets concrete wall cleanly at yEdge with tiny meniscus upturn
    float topProfile = (1.0 - t * t) * (1.0 - 0.12 * t * t);
    float yTop = jp.yEdge - jp.topSag * topProfile + toolWave;

    // Exact slope dyTop/dx for Lipschitz-safe Euclidean distance
    float dProfileDt = -2.0 * t * (1.0 - 0.12 * t * t) - (1.0 - t * t) * (0.24 * t);
    float slopeTop = (-jp.topSag * dProfileDt) / hg;
    float dTop = (p.y - yTop) / sqrt(1.0 + slopeTop * slopeTop);

    // Bottom profile: hugs top arc of backer rod and necks upward under tension
    float rx = jp.rodRx;
    float u = min(abs(p.x) / rx, 0.96);
    float arch = sqrt(max(0.001, 1.0 - u * u));
    float yBot = jp.rodY + jp.rodRy * arch + jp.botNeck * (1.0 - t * t) - 0.008;

    float dArchDx = -(u / (rx * arch));
    float slopeBot = jp.rodRy * dArchDx - (2.0 * jp.botNeck * t) / hg;
    float dBot = (yBot - p.y) / sqrt(1.0 + slopeBot * slopeBot);

    // Side bond walls embedded slightly into concrete joint walls for zero-gap seal
    float dSide = abs(p.x) - (hg + 0.005);

    // Combine cross-section with crisp-yet-smooth elastomer corners
    float d2D = smax(dTop, dBot, 0.006);
    d2D = smax(d2D, dSide, 0.004);

    // Extrude along Z with razor-sliced front cutaway bevel
    float dZ = abs(p.z) - (SLAB_Z + 0.0015);
    float d = smax(d2D, dZ, 0.0045);

    return d;
}

// ----------------------------------------------------------------------------
// Hero scene SDF: returns vec2(distance, materialID)
// ----------------------------------------------------------------------------
vec2 mapHero(vec3 p) {
    JointParams jp = getJointParams();

    float dConcrete = sdConcreteSlabs(p, jp);
    float matConcrete = (p.z > SLAB_Z - 0.012) ? MAT_CONCRETE_CUT : MAT_CONCRETE_TOP;
    vec2 res = vec2(dConcrete, matConcrete);

    // Bounding cull for joint interior
    if (abs(p.x) < jp.halfGap + 0.08 && abs(p.z) < SLAB_Z + 0.08) {
        float dSeal = sdSealantBead(p, jp);
        if (dSeal < res.x) {
            res = vec2(dSeal, MAT_SEALANT);
        }

        float dRod = sdBackerRod(p, jp);
        if (dRod < res.x) {
            res = vec2(dRod, MAT_BACKER_ROD);
        }
    }

    return res;
}

// ----------------------------------------------------------------------------
// Unit-weight tetrahedral normal (Rule 1)
// ----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.00075;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e).x +
        k.yyx * mapHero(p + k.yyx * e).x +
        k.yxy * mapHero(p + k.yxy * e).x +
        k.xxx * mapHero(p + k.xxx * e).x
    );
}

// ----------------------------------------------------------------------------
// Clean hero-only soft shadow (Rule 3: no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
// ----------------------------------------------------------------------------
float softShadow(vec3 ro, vec3 rd, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t).x;
        if (h < 0.0007) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 5.5) break;
    }
    return clamp(res, 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Ambient Occlusion (hero + bench)
// ----------------------------------------------------------------------------
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.015 + 0.055 * float(i);
        vec3 sp = p + n * h;
        float d = min(mapHero(sp).x, sp.y);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.14, 1.0);
}

// ----------------------------------------------------------------------------
// Studio Environment Sky with Softboxes + Negative-Fill Flags (Rule 4)
// ----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    vec3 d = normalize(rd);

    // Base neutral architectural studio cyclorama gradient
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 skyBot = vec3(0.11, 0.115, 0.125);
    vec3 skyMid = vec3(0.24, 0.25, 0.27);
    vec3 skyTop = vec3(0.32, 0.34, 0.37);

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        skyBot = vec3(0.12);
        skyMid = vec3(0.26);
        skyTop = vec3(0.35);
    } else if (lightMode == 2) {
        // Grazing: moody studio ambience to accentuate raking light
        skyBot = vec3(0.08, 0.085, 0.095);
        skyMid = vec3(0.17, 0.18, 0.20);
        skyTop = vec3(0.24, 0.25, 0.28);
    } else if (lightMode == 3) {
        // Backlit: cool dark front, luminous rear horizon
        skyBot = vec3(0.08, 0.09, 0.105);
        skyMid = vec3(0.18, 0.19, 0.22);
        skyTop = vec3(0.26, 0.28, 0.32);
    }

    vec3 col = mix(skyBot, skyMid, smoothstep(0.35, 0.58, up));
    col = mix(col, skyTop, smoothstep(0.58, 0.95, up));

    // Overhead studio ceiling softbox (rectangular diffuser)
    if (d.y > 0.22) {
        vec2 uv = d.xz / (d.y + 0.001);
        vec2 box = smoothstep(vec2(1.15, 0.72), vec2(0.78, 0.42), abs(uv - vec2(-0.15, 0.10)));
        float softTop = box.x * box.y;
        vec3 topTint = (lightMode == 1) ? vec3(1.0) : vec3(1.02, 1.00, 0.97);
        float topGain = (lightMode == 2) ? 0.55 : 1.05;
        col += topTint * softTop * topGain;
    }

    // Primary Key Softbox (positioned to paint a crisp specular ribbon on the concave sealant)
    vec3 keyBoxDir = normalize(vec3(-0.62, 0.66, 0.42));
    vec3 keyTint   = vec3(1.06, 1.01, 0.95);
    float keyGain  = 2.15;
    if (lightMode == 1) {
        keyTint = vec3(1.0);
        keyGain = 2.05;
    } else if (lightMode == 2) {
        keyBoxDir = normalize(vec3(-0.90, 0.26, 0.34));
        keyTint   = vec3(1.08, 0.99, 0.89);
        keyGain   = 2.65;
    } else if (lightMode == 3) {
        keyBoxDir = normalize(vec3(-0.22, 0.52, -0.82));
        keyTint   = vec3(1.05, 1.02, 0.98);
        keyGain   = 3.10;
    }
    float keyDot = dot(d, keyBoxDir);
    float keyPanel = smoothstep(0.84, 0.96, keyDot);
    col += keyTint * keyPanel * keyGain;

    // Secondary Fill Softbox (broad cool architectural fill)
    vec3 fillDir = normalize(vec3(0.78, 0.42, 0.46));
    vec3 fillTint = (lightMode == 1) ? vec3(0.85) : vec3(0.78, 0.86, 0.98);
    float fillPanel = smoothstep(0.76, 0.93, dot(d, fillDir));
    col += fillTint * fillPanel * 0.92;

    // Rear Rim Strip Softbox (for glossy elastomer contour separation)
    vec3 rimDir = normalize(vec3(0.18, 0.48, -0.86));
    vec3 rimTint = (lightMode == 1) ? vec3(0.95) : vec3(0.92, 0.96, 1.04);
    float rimPanel = smoothstep(0.86, 0.97, dot(d, rimDir));
    col += rimTint * rimPanel * ((lightMode == 3) ? 1.80 : 1.05);

    // Negative-fill flags (dark matte studio gobos carving contrast on rubber & concrete)
    float negFlagL = smoothstep(0.78, 0.93, dot(d, normalize(vec3(-0.92, 0.14, -0.35))));
    float negFlagR = smoothstep(0.80, 0.94, dot(d, normalize(vec3(0.94, 0.08, -0.32))));
    col *= (1.0 - 0.58 * negFlagL);
    col *= (1.0 - 0.48 * negFlagR);

    return col;
}

// ----------------------------------------------------------------------------
// GGX Microfacet PBR helpers
// ----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_SchlickGGX(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 shadePBR(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float roughness, vec3 F0, float clearcoat, float clearcoatRough
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    float a = max(roughness * roughness, 0.004);
    float D = D_GGX(NoH, a);
    float G = G_SchlickGGX(NoV, NoL, roughness);
    vec3  F = F_Schlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 0.001);
    vec3 kD   = (vec3(1.0) - F);
    vec3 diff = kD * albedo / PI;

    vec3 outCol = (diff + spec) * lightCol * NoL;

    // Optional elastomeric clearcoat sheen layer
    if (clearcoat > 0.001) {
        float ca = max(clearcoatRough * clearcoatRough, 0.003);
        float cD = D_GGX(NoH, ca);
        float cG = G_SchlickGGX(NoV, NoL, clearcoatRough);
        float cF = 0.04 + 0.96 * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
        float cSpec = (cD * cG * cF) / (4.0 * NoV * NoL + 0.001);
        outCol += vec3(cSpec * clearcoat) * lightCol * NoL;
    }

    return outCol;
}

// ----------------------------------------------------------------------------
// Material evaluation with procedural micro-normal perturbation
// ----------------------------------------------------------------------------
struct SurfaceMat {
    vec3 albedo;
    float roughness;
    vec3 F0;
    float clearcoat;
    float clearcoatRough;
    vec3 N;
};

SurfaceMat evalMaterial(vec3 p, vec3 N, float matID, bool isBench, JointParams jp) {
    SurfaceMat m;
    m.albedo         = vec3(0.5);
    m.roughness      = 0.7;
    m.F0             = vec3(0.04);
    m.clearcoat      = 0.0;
    m.clearcoatRough = 0.2;
    m.N              = N;

    if (isBench) {
        // Studio architectural bench: smooth matte warm-neutral slate/plaster surface
        float g1 = fbm2(p.xz * 2.2);
        float g2 = vnoise2(p.xz * 24.0);
        float rad = length(p.xz);
        float vig = smoothstep(4.6, 0.6, rad);
        vec3 baseBench = (uLightMode == 1)
            ? vec3(0.24)
            : vec3(0.245, 0.242, 0.238);
        m.albedo = baseBench * (0.86 + 0.16 * g1 + 0.03 * g2) * mix(0.68, 1.0, vig);
        m.roughness = 0.66 + 0.12 * g1;
        m.F0 = vec3(0.035);
        return m;
    }

    if (matID == MAT_CONCRETE_TOP) {
        // Gritty matte broomed sidewalk concrete with smooth tooled edger strip along the joint
        float lx = max(abs(p.x) - jp.halfGap, 0.0);
        float topMask = smoothstep(0.65, 0.92, N.y);
        // Smooth troweled "picture-frame" edger margin near the joint chamfer (0..0.11)
        float edgerMask = (1.0 - smoothstep(0.085, 0.125, lx)) * topMask;
        float broomMask = smoothstep(0.095, 0.140, lx) * topMask;

        // Multi-scale concrete mortar & sand-grain variation
        float macroMot = fbm3(p * 3.8);
        float medGrit  = fbm3(p * 18.0);
        float fineSand = vnoise3(p * 68.0);
        float microSpeck = hash13(floor(p * 180.0));

        // Broom striations running perpendicular to joint (grooves parallel to X)
        float bWarp = fbm2(vec2(p.x * 2.5, p.z * 9.0)) * 2.4;
        float b1 = sin(p.z * 165.0 + bWarp);
        float b2 = sin(p.z * 320.0 + vnoise2(vec2(p.x * 8.0, p.z * 32.0)) * 3.1);
        float broomGroove = (b1 * 0.62 + b2 * 0.38) * broomMask;

        // Tiny pinholes / entrapped air pores
        float pore = smoothstep(0.84, 0.93, vnoise3(p * 52.0));

        // Base limestone-gray sidewalk concrete color
        vec3 baseCol = (uLightMode == 1)
            ? vec3(0.48)
            : vec3(0.505, 0.492, 0.468);
        // Slightly denser, slightly cooler-gray troweled edger margin
        vec3 edgerCol = baseCol * 0.93;
        vec3 col = mix(baseCol, edgerCol, edgerMask);
        col *= (0.88 + 0.18 * macroMot + 0.08 * medGrit + 0.05 * fineSand);
        col += (microSpeck - 0.5) * 0.045;
        col *= (1.0 - 0.065 * broomGroove * 0.5);
        col *= (1.0 - 0.22 * pore);

        // Slight darkening near the joint wall (primer / subtle weathering)
        float jointEdge = smoothstep(0.06, 0.0, lx) * smoothstep(SLAB_H - 0.25, SLAB_H - 0.04, p.y);
        col *= (1.0 - 0.09 * jointEdge);

        // Normal perturbation for gritty concrete & broom bristles
        vec3 bump = vec3(
            vnoise3(p * 54.0 + vec3(1.7, 0.0, 0.0)) - vnoise3(p * 54.0 - vec3(1.7, 0.0, 0.0)),
            vnoise3(p * 54.0 + vec3(0.0, 1.7, 0.0)) - vnoise3(p * 54.0 - vec3(0.0, 1.7, 0.0)),
            vnoise3(p * 54.0 + vec3(0.0, 0.0, 1.7)) - vnoise3(p * 54.0 - vec3(0.0, 0.0, 1.7))
        ) * 0.16;

        // Strong directional Z-gradient for broom ridges on top
        float bGradZ = (cos(p.z * 165.0 + bWarp) * 0.62 + cos(p.z * 320.0 + 1.0) * 0.38) * broomMask;
        bump.z += bGradZ * 0.22;
        bump -= N * dot(bump, N);

        m.N = normalize(N + bump);
        m.albedo = clamp(col, 0.12, 0.78);
        m.roughness = clamp(mix(0.86, 0.74, edgerMask) + 0.08 * (1.0 - fineSand), 0.68, 0.95);
        m.F0 = vec3(0.035);
        return m;
    }

    if (matID == MAT_CONCRETE_CUT) {
        // Front saw-cut concrete cutaway cross-section: exposed coarse & fine aggregate pebbles!
        vec2 uv = p.xy;
        vec3 vCoarse = voronoi2(uv * 13.5 + vec2(3.1, 1.7));
        vec3 vFine   = voronoi2(uv * 32.0 + vec2(7.4, 2.9));

        float edgeCoarse = vCoarse.y - vCoarse.x;
        float edgeFine   = vFine.y - vFine.x;

        // Only a realistic fraction (~46%) of Voronoi cells are exposed cut stones
        float isCoarseStone = step(0.52, vCoarse.z) * smoothstep(0.04, 0.14, edgeCoarse);
        float isFineStone   = step(0.45, vFine.z)   * smoothstep(0.05, 0.16, edgeFine) * (1.0 - isCoarseStone);

        float mortarNoise = fbm2(uv * 16.0);
        float fineGrain   = vnoise2(uv * 85.0);
        vec3 mortarCol = (uLightMode == 1)
            ? vec3(0.40) * (0.90 + 0.18 * mortarNoise)
            : vec3(0.425, 0.415, 0.398) * (0.90 + 0.18 * mortarNoise);

        // Varied natural river/crushed gravel aggregate colors (slate, basalt, warm chert, quartz)
        float stoneSeed = fract(vCoarse.z * 17.31);
        vec3 stoneCol;
        if (uLightMode == 1) {
            stoneCol = vec3(mix(0.16, 0.62, stoneSeed));
        } else if (stoneSeed < 0.32) {
            stoneCol = vec3(0.24, 0.25, 0.27); // dark basalt/slate
        } else if (stoneSeed < 0.65) {
            stoneCol = vec3(0.52, 0.48, 0.42); // warm limestone/chert
        } else if (stoneSeed < 0.86) {
            stoneCol = vec3(0.36, 0.34, 0.33); // medium granite
        } else {
            stoneCol = vec3(0.64, 0.61, 0.56); // light quartz pebble
        }
        stoneCol *= (0.88 + 0.22 * vnoise2(uv * 42.0 + vCoarse.z * 11.0));

        vec3 fineStoneCol = (uLightMode == 1)
            ? vec3(mix(0.22, 0.56, fract(vFine.z * 11.7)))
            : mix(vec3(0.30, 0.29, 0.28), vec3(0.55, 0.51, 0.45), fract(vFine.z * 11.7));

        vec3 col = mortarCol;
        col = mix(col, fineStoneCol, isFineStone * 0.82);
        col = mix(col, stoneCol, isCoarseStone * 0.94);

        // Occasional entrapped air bugholes in the cut cement paste
        float bughole = smoothstep(0.86, 0.94, vnoise2(uv * 28.0 + 4.3)) * (1.0 - isCoarseStone);
        col *= (1.0 - 0.52 * bughole);

        // Subtle diamond-saw kerf micro-striations
        float sawKerf = sin((uv.x * 0.7 + uv.y * 0.7) * 240.0) * 0.015;
        col += sawKerf;

        // Micro-bump: stones are slightly smoother & flatter than porous mortar
        float mortarRoughMask = 1.0 - 0.72 * isCoarseStone - 0.35 * isFineStone;
        vec2 gB = vec2(
            vnoise2(uv * 72.0 + vec2(0.05, 0.0)) - vnoise2(uv * 72.0 - vec2(0.05, 0.0)),
            vnoise2(uv * 72.0 + vec2(0.0, 0.05)) - vnoise2(uv * 72.0 - vec2(0.0, 0.05))
        ) * 0.14 * mortarRoughMask;

        m.N = normalize(N + vec3(gB.x, gB.y, 0.0));
        m.albedo = clamp(col, 0.10, 0.74);
        m.roughness = clamp(mix(0.56, 0.86, mortarRoughMask) + 0.04 * fineGrain, 0.48, 0.92);
        m.F0 = vec3(0.04);
        return m;
    }

    if (matID == MAT_SEALANT) {
        // Smooth dark-gray polyurethane elastomeric sealant bead
        // Hero material contrast: glossy-satin smooth rubbery caulk sheen vs gritty matte concrete!
        float t = clamp(abs(p.x) / jp.halfGap, 0.0, 1.0);
        float centerNeck = (1.0 - t * t);
        float stretch = jp.open * centerNeck;

        // Subtle longitudinal tooling lines along Z on the concave top surface
        float topMask = smoothstep(0.35, 0.85, N.y);
        float cutMask = smoothstep(0.65, 0.95, N.z);
        float toolStreak = sin(p.x * 260.0 + vnoise2(vec2(p.x * 18.0, p.z * 4.0)) * 1.4) * 0.5 + 0.5;
        float microRubber = vnoise3(p * 110.0);

        // Dark charcoal-slate polyurethane albedo (subtle tensile stress-lightening when stretched)
        vec3 baseSeal = (uLightMode == 1)
            ? vec3(0.095)
            : vec3(0.092, 0.097, 0.106);
        // Very slight lightening & satin shift in the stretched tensile neck
        baseSeal = mix(baseSeal, baseSeal * 1.24 + vec3(0.012), stretch * 0.65);
        // Slightly deeper, denser matte-satin interior on the razor-sliced cutaway face
        baseSeal = mix(baseSeal, baseSeal * 0.86, cutMask * 0.5);

        // Ultra-smooth rubbery normal with barely-perceptible tooling & tension micro-ripples
        vec3 bump = vec3(0.0);
        bump.x = (toolStreak - 0.5) * 0.022 * topMask;
        // Faint transverse tensile strain ripples along Z when stretched
        bump.z = sin(p.z * 42.0 + p.x * 8.0) * 0.014 * stretch * topMask;
        bump += (vec3(microRubber) - 0.5) * 0.012;
        bump -= N * dot(bump, N);

        m.N = normalize(N + bump);
        m.albedo = baseSeal;
        // Glossy-satin elastomeric finish on tooled top, slightly more satin on cut cross-section
        m.roughness = mix(0.24, 0.34, cutMask) + 0.03 * (1.0 - toolStreak) - 0.03 * stretch;
        m.F0 = vec3(0.048); // Polyurethane elastomer IOR ~1.52
        // Clearcoat rubbery caulk sheen (strongest on smooth concave top meniscus)
        m.clearcoat = mix(0.62, 0.25, cutMask);
        m.clearcoatRough = mix(0.14, 0.24, cutMask);
        return m;
    }

    // MAT_BACKER_ROD: Closed-cell polyethylene foam backer rod
    {
        float cutMask = smoothstep(0.65, 0.95, N.z);
        // Fine closed-cell foam bubbles visible on the cut front cross-section
        vec2 foamUV = (p.xy - vec2(0.0, jp.rodY)) * vec2(1.0, 1.0);
        vec3 vCell1 = voronoi2(foamUV * 58.0);
        vec3 vCell2 = voronoi2(foamUV * 125.0 + 5.2);

        float cellWall1 = smoothstep(0.04, 0.16, vCell1.y - vCell1.x);
        float cellWall2 = smoothstep(0.05, 0.18, vCell2.y - vCell2.x);
        float cellDimple = mix(1.0, 0.72 + 0.28 * cellWall1 * (0.85 + 0.15 * cellWall2), cutMask);

        // Light-medium cool ash-gray polyethylene foam (reads clearly against dark sealant & shadow)
        vec3 foamCol = (uLightMode == 1)
            ? vec3(0.36)
            : vec3(0.35, 0.365, 0.385);
        foamCol *= (0.90 + 0.16 * vCell1.z) * cellDimple;

        // Subtle cellular dimple normal perturbation on the cut face
        vec2 cGrad = vec2(
            voronoi2((foamUV + vec2(0.002, 0.0)) * 58.0).x - vCell1.x,
            voronoi2((foamUV + vec2(0.0, 0.002)) * 58.0).x - vCell1.x
        ) * 14.0 * cutMask;

        m.N = normalize(N + vec3(cGrad.x, cGrad.y, 0.0));
        m.albedo = clamp(foamCol, 0.14, 0.58);
        m.roughness = mix(0.62, 0.78, cutMask);
        m.F0 = vec3(0.036);
        m.clearcoat = 0.08 * (1.0 - cutMask);
        m.clearcoatRough = 0.35;
        return m;
    }
}

// ----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// ----------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Lighting rig per uLightMode
// ----------------------------------------------------------------------------
void getLights(
    int mode,
    out vec3 keyDir, out vec3 keyCol,
    out vec3 fillDir, out vec3 fillCol,
    out vec3 rimDir, out vec3 rimCol
) {
    if (mode == 1) {
        // Pure neutral grayscale studio (D65 achromatic)
        keyDir  = normalize(vec3(-0.60, 0.72, 0.44));
        keyCol  = vec3(2.35);
        fillDir = normalize(vec3(0.76, 0.44, 0.48));
        fillCol = vec3(0.72);
        rimDir  = normalize(vec3(0.18, 0.50, -0.84));
        rimCol  = vec3(0.95);
    } else if (mode == 2) {
        // Grazing raking light across broomed concrete ridges & concave sealant channel
        keyDir  = normalize(vec3(-0.91, 0.27, 0.31));
        keyCol  = vec3(2.95, 2.74, 2.46);
        fillDir = normalize(vec3(0.80, 0.48, 0.36));
        fillCol = vec3(0.46, 0.52, 0.62);
        rimDir  = normalize(vec3(0.24, 0.40, -0.88));
        rimCol  = vec3(1.10, 1.14, 1.20);
    } else if (mode == 3) {
        // Backlit rim sweeping along the glossy concave elastomeric channel
        keyDir  = normalize(vec3(-0.24, 0.50, -0.83));
        keyCol  = vec3(3.15, 3.06, 2.94);
        fillDir = normalize(vec3(0.55, 0.46, 0.69));
        fillCol = vec3(0.68, 0.74, 0.84);
        rimDir  = normalize(vec3(-0.75, 0.42, 0.50));
        rimCol  = vec3(0.72, 0.70, 0.68);
    } else {
        // Mode 0: Hero architectural studio lighting
        keyDir  = normalize(vec3(-0.58, 0.70, 0.42));
        keyCol  = vec3(2.48, 2.38, 2.24);
        fillDir = normalize(vec3(0.76, 0.44, 0.48));
        fillCol = vec3(0.64, 0.72, 0.84);
        rimDir  = normalize(vec3(0.20, 0.48, -0.85));
        rimCol  = vec3(1.05, 1.10, 1.18);
    }
}

// ----------------------------------------------------------------------------
// Main rendering & raymarching
// ----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup (uCamMode 0 = hero 3/4 cutaway, 1 = ~2.5x macro cross-section)
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro    = vec3(0.40, 0.70, 1.54);
        ta    = vec3(0.00, 0.50, 0.70);
        focal = 2.65;
    } else {
        ro    = vec3(1.14, 1.20, 2.34);
        ta    = vec3(0.00, 0.37, 0.08);
        focal = 1.95;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch combined hero + infinite bench plane (y = 0)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    vec2 heroHit = vec2(1e5, 0.0);

    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        heroHit = mapHero(p);
        float d = min(heroHit.x, p.y);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col = evalStudioEnv(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        vec2 hFinal = mapHero(p);
        float dHero = hFinal.x;
        // Rule 2: exact bench classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 Ngeom = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;

        JointParams jp = getJointParams();
        SurfaceMat mat = evalMaterial(p, Ngeom, hFinal.y, isBench, jp);
        vec3 N = mat.N;

        // Lighting
        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        getLights(uLightMode, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

        // Rule 3: Hero-only soft shadow with bias p + N * 0.014
        vec3 shadOrigin = p + Ngeom * 0.014;
        float shKey  = softShadow(shadOrigin, keyDir, 14.0);
        float shRim  = softShadow(shadOrigin, rimDir, 10.0);
        float ao     = calcAO(p, Ngeom);

        // Direct PBR lighting
        vec3 Lo = vec3(0.0);
        Lo += shadePBR(N, V, keyDir,  keyCol,  mat.albedo, mat.roughness, mat.F0, mat.clearcoat, mat.clearcoatRough) * shKey;
        Lo += shadePBR(N, V, fillDir, fillCol, mat.albedo, mat.roughness, mat.F0, mat.clearcoat, mat.clearcoatRough) * (0.45 + 0.55 * ao);
        Lo += shadePBR(N, V, rimDir,  rimCol,  mat.albedo, mat.roughness, mat.F0, mat.clearcoat, mat.clearcoatRough) * shRim;

        // Studio IBL diffuse + glossy environment reflection (critical for elastomeric sealant sheen!)
        vec3 envDiff = evalStudioEnv(N, uLightMode) * 0.42 + evalStudioEnv(vec3(0.0, 1.0, 0.0), uLightMode) * 0.16;
        vec3 R = reflect(-V, N);
        float NoV = max(dot(N, V), 0.001);
        vec3 Fenv = F_Schlick(NoV, mat.F0);

        // Roughness-attenuated studio environment reflection
        vec3 envSpecSharp = evalStudioEnv(R, uLightMode);
        vec3 envSpecSoft  = evalStudioEnv(normalize(mix(R, N, mat.roughness * 0.72)), uLightMode);
        vec3 envSpec = mix(envSpecSharp, envSpecSoft, mat.roughness);

        float specOcc = mix(ao, 1.0, 0.35);
        vec3 ambient = (vec3(1.0) - Fenv) * mat.albedo * envDiff * ao;
        ambient += Fenv * envSpec * (1.0 - 0.55 * mat.roughness) * specOcc * 0.95;

        // Clearcoat IBL reflection for smooth glossy-satin rubberized caulk
        if (mat.clearcoat > 0.001) {
            float cF = 0.04 + 0.96 * pow(clamp(1.0 - NoV, 0.0, 1.0), 5.0);
            vec3 cEnv = evalStudioEnv(R, uLightMode);
            ambient += vec3(cF * mat.clearcoat) * cEnv * (1.0 - 0.35 * mat.clearcoatRough) * specOcc * 0.85;
        }

        // Subtle warm ground-bounce from studio bench onto undersides / joint cavity
        float bounceMask = clamp(0.5 - 0.5 * N.y, 0.0, 1.0);
        ambient += mat.albedo * vec3(0.11, 0.11, 0.115) * bounceMask * ao;

        col = Lo + ambient;

        // Gentle studio distance blend on the infinite bench horizon
        if (isBench) {
            float fog = smoothstep(3.2, 11.5, t);
            col = mix(col, evalStudioEnv(rd, uLightMode), fog);
        }
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero lum 12..245, 0% clipped/crushed)
    float exposure = (uLightMode == 2) ? 0.96 : 0.92;
    col *= exposure;
    col = acesToneMap(col);

    // Subtle studio vignette
    float vig = 1.0 - 0.12 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // Pure grayscale enforcement in lightMode 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // sRGB gamma encode
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
