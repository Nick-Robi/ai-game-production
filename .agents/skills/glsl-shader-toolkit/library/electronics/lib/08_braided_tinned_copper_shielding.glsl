#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Material IDs
const int MAT_BENCH = 0;
const int MAT_PVC   = 1;
const int MAT_BRAID = 2;
const int MAT_PTFE  = 3;
const int MAT_CORE  = 4;

// Cable geometry constants
const float R_ARC       = 6.80;   // Gentle curvature radius in XZ plane
const float Y_CENTER    = 0.360;  // Cable centerline height (grounded on y = 0)
const float R_PVC       = 0.360;  // Outer matte black PVC jacket radius
const float R_PVC_BORE  = 0.244;  // Inner bore of PVC jacket
const float R_PTFE      = 0.185;  // White PTFE dielectric radius
const float R_CORE      = 0.068;  // Solid copper center conductor radius
const float S_PVC_START = -2.45;
const float S_PVC_END   = -0.76;
const float S_PTFE_END  =  1.20;
const float S_CORE_END  =  1.88;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = rot * p * 2.04 + vec2(11.3, 7.1);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// Curvilinear Cable Coordinates
// Centerline is a circular arc in y = Y_CENTER around (0, Y_CENTER, -R_ARC)
// -----------------------------------------------------------------------------
struct CableCoord {
    float s;      // Arc length along cable centerline
    float r;      // Radial distance from centerline
    float theta;  // Angle around centerline in [-PI, PI]
    vec3  T;      // Unit tangent along +s
    vec3  Nrad;   // Unit radial outward in XZ plane
    vec3  Bup;    // Unit vertical (0, 1, 0)
};

CableCoord getCableCoord(vec3 p) {
    CableCoord c;
    vec2 q = vec2(p.x, p.z + R_ARC);
    float rho = length(q);
    float phi = atan(q.x, q.y);
    c.s = phi * R_ARC;

    float u = rho - R_ARC;        // Horizontal radial offset
    float v = p.y - Y_CENTER;     // Vertical radial offset
    c.r = length(vec2(u, v));
    c.theta = atan(v, u);

    float sp = sin(phi);
    float cp = cos(phi);
    c.T    = vec3(cp, 0.0, -sp);
    c.Nrad = vec3(sp, 0.0,  cp);
    c.Bup  = vec3(0.0, 1.0, 0.0);
    return c;
}

// -----------------------------------------------------------------------------
// Braid Parameters (Chinese Finger-Trap Kinematics driven by uOpen)
// -----------------------------------------------------------------------------
struct BraidInfo {
    float dist;
    float perp;     // Signed perpendicular distance from closest bundle centerline
    float along;    // Coordinate along the closest bundle
    float family;   // +1.0 for Family A (+alpha), -1.0 for Family B (-alpha)
    float alpha;    // Helix angle from cable axis
    float rNom;     // Nominal braid radius at this s
    float wave;     // Over/under height [-1..1] of winning strand
};

float getBraidEnd() {
    float op = clamp(uOpen, 0.0, 1.0);
    return mix(0.64, 0.38, op);
}

// Evaluate 3D over-under 2-over-2 helical basket-weave sleeve
BraidInfo evalBraid(CableCoord c) {
    BraidInfo b;
    float op = clamp(uOpen, 0.0, 1.0);
    float sStart = S_PVC_END - 0.045;
    float sEnd   = getBraidEnd();

    // Normalized position along exposed braid
    float tExp = clamp((c.s - S_PVC_END) / max(sEnd - S_PVC_END, 0.05), 0.0, 1.0);

    // Finger-trap radial profile:
    // Tightly hugs PTFE at uOpen = 0, bulges radially up to ~0.330 at uOpen = 1
    // (outer wire surface stays <= 0.355 < Y_CENTER = 0.360, never clips bench)
    float bulge = pow(sin(clamp(tExp, 0.0, 1.0) * PI), 0.72);
    float endTaper = smoothstep(0.78, 1.0, tExp) * mix(-0.014, 0.012, op);
    float jacketTuck = smoothstep(S_PVC_END + 0.04, S_PVC_END - 0.03, c.s);
    float rNom = 0.226 + op * 0.102 * bulge + endTaper;
    rNom = mix(rNom, 0.232, jacketTuck);
    b.rNom = rNom;

    // Finger-trap helix angle opens as braid compresses axially
    float alphaBase = mix(0.49, 0.80, op); // ~28 deg -> ~46 deg
    float alpha = mix(0.49, alphaBase, smoothstep(0.0, 0.18, tExp) * (0.35 + 0.65 * bulge));
    b.alpha = alpha;

    // Helical twist rate (rad/unit-s)
    float twistRate = tan(alphaBase) / max(0.226 + op * 0.095, 0.18);

    // Quick bounding shell reject for speed
    float dAxial = max(sStart - c.s, c.s - sEnd);
    float dShell = abs(c.r - rNom) - 0.028;
    float dBound = max(dAxial, dShell);
    if (dBound > 0.085) {
        b.dist = dBound;
        b.perp = 0.0;
        b.along = 0.0;
        b.family = 1.0;
        b.wave = 0.0;
        return b;
    }

    // N = 10 carriers per direction (even -> exact 2-over-2 periodic across theta seam)
    const float N = 10.0;
    float sLocal = c.s - S_PVC_END;
    float nTheta = c.theta * (N / TAU);
    float nS     = sLocal * (N * twistRate / TAU);

    float uA = nTheta + nS;
    float uB = nTheta - nS;

    float kA = floor(uA + 0.5);
    float kB = floor(uB + 0.5);

    // Exact physical metric converting cycle offset to perpendicular world distance
    float gradLen = (N / TAU) * sqrt(twistRate * twistRate + 1.0 / (rNom * rNom));
    float perpA = (uA - kA) / gradLen;
    float perpB = (uB - kB) / gradLen;

    // 2-over-2 basket weave undulation: opposite phase at every crossing (kA, kB)
    float amp = 0.0105;
    float waveA =  sin((kA + uB) * (PI * 0.5) + PI * 0.25);
    float waveB = -sin((uA + kB) * (PI * 0.5) + PI * 0.25);

    // Flat multi-strand ribbon dimensions
    float halfW = 0.0365;
    float halfT = 0.0082;

    // Subtle geometric scalloping for the 6 parallel micro-wires in each bundle
    float wireScallopA = 0.0014 * cos(clamp(perpA / halfW, -1.0, 1.0) * 6.0 * PI);
    float wireScallopB = 0.0014 * cos(clamp(perpB / halfW, -1.0, 1.0) * 6.0 * PI);

    float rA = rNom + amp * waveA;
    float rB = rNom + amp * waveB;

    vec2 qA = vec2(max(abs(perpA) - halfW, 0.0), (c.r - rA) * 1.15);
    vec2 qB = vec2(max(abs(perpB) - halfW, 0.0), (c.r - rB) * 1.15);

    float dA = length(qA) - (halfT + wireScallopA);
    float dB = length(qB) - (halfT + wireScallopB);

    // Smoothly cap the snipped ends of the wire bundles at sStart and sEnd
    float capR = 0.006;
    float dAEnd = length(vec2(max(dA + capR, 0.0), max(dAxial + capR, 0.0))) - capR;
    float dBEnd = length(vec2(max(dB + capR, 0.0), max(dAxial + capR, 0.0))) - capR;
    // Preserve signed interior
    dA = max(dA, dAxial);
    dB = max(dB, dAxial);
    if (dA > -capR && dAxial > -capR) dA = dAEnd;
    if (dB > -capR && dAxial > -capR) dB = dBEnd;

    if (dA < dB) {
        b.dist   = dA * 0.72; // Conservative step factor for undulating weave
        b.perp   = perpA;
        b.along  = uB;
        b.family = 1.0;
        b.wave   = waveA;
    } else {
        b.dist   = dB * 0.72;
        b.perp   = perpB;
        b.along  = uA;
        b.family = -1.0;
        b.wave   = waveB;
    }
    return b;
}

// -----------------------------------------------------------------------------
// Coaxial Layers SDFs
// -----------------------------------------------------------------------------
float sdHollowTube(float r, float s, float rIn, float rOut, float s0, float s1, float bevel) {
    float rMid  = 0.5 * (rIn + rOut);
    float rHalf = 0.5 * (rOut - rIn);
    float sMid  = 0.5 * (s0 + s1);
    float sHalf = 0.5 * (s1 - s0);
    vec2 q = abs(vec2(r - rMid, s - sMid)) - vec2(rHalf - bevel, sHalf - bevel);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bevel;
}

float sdSolidCyl(float r, float s, float rad, float s0, float s1, float bevel) {
    float sMid  = 0.5 * (s0 + s1);
    float sHalf = 0.5 * (s1 - s0);
    vec2 q = vec2(r - (rad - bevel), abs(s - sMid) - (sHalf - bevel));
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bevel;
}

// Full hero scene evaluation returning distance and material ID
float mapHeroMat(vec3 p, out int matId, out CableCoord cc, out BraidInfo bi) {
    cc = getCableCoord(p);

    // 1. Matte black outer PVC jacket (hollow bore exposing braid emergence)
    float dPvc = sdHollowTube(cc.r, cc.s, R_PVC_BORE, R_PVC, S_PVC_START, S_PVC_END, 0.009);

    // 2. 3D Braided tinned-copper shielding
    bi = evalBraid(cc);
    float dBraid = bi.dist;

    // 3. White PTFE dielectric core (hollow around center copper conductor)
    float dPtfe = sdHollowTube(cc.r, cc.s, R_CORE - 0.002, R_PTFE, S_PVC_END - 0.05, S_PTFE_END, 0.006);

    // 4. Solid copper central conductor
    float dCore = sdSolidCyl(cc.r, cc.s, R_CORE, S_PTFE_END - 0.06, S_CORE_END, 0.006);

    float d = dPvc;
    matId = MAT_PVC;
    if (dBraid < d) { d = dBraid; matId = MAT_BRAID; }
    if (dPtfe  < d) { d = dPtfe;  matId = MAT_PTFE;  }
    if (dCore  < d) { d = dCore;  matId = MAT_CORE;  }
    return d;
}

float mapHero(vec3 p) {
    int m;
    CableCoord cc;
    BraidInfo bi;
    return mapHeroMat(p, m, cc, bi);
}

// -----------------------------------------------------------------------------
// Normals, Soft Shadow, Ambient Occlusion
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.00055;
    return normalize(
        k.xyy * mapHero(p + k.xyy * h) +
        k.yyx * mapHero(p + k.yyx * h) +
        k.yxy * mapHero(p + k.yxy * h) +
        k.xxx * mapHero(p + k.xxx * h)
    );
}

// Clean hero-only soft shadow (no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0008) return 0.0;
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
        float d = min(mapHero(p + n * h), p.y + n.y * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.3 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, float rough) {
    vec3 d = normalize(rd);

    // Base studio cyclorama gradient
    float up = clamp(d.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 skyLow  = vec3(0.11, 0.115, 0.125);
    vec3 skyMid  = vec3(0.20, 0.215, 0.235);
    vec3 skyHigh = vec3(0.30, 0.320, 0.355);

    if (uLightMode == 1) {
        skyLow  = vec3(0.12);
        skyMid  = vec3(0.22);
        skyHigh = vec3(0.33);
    } else if (uLightMode == 2) {
        skyLow  = vec3(0.06, 0.065, 0.075);
        skyMid  = vec3(0.11, 0.12, 0.135);
        skyHigh = vec3(0.16, 0.17, 0.19);
    } else if (uLightMode == 3) {
        skyLow  = vec3(0.07, 0.075, 0.085);
        skyMid  = vec3(0.14, 0.145, 0.16);
        skyHigh = vec3(0.22, 0.23, 0.25);
    }

    vec3 col = mix(skyLow, skyMid, smoothstep(0.0, 0.55, up));
    col = mix(col, skyHigh, smoothstep(0.50, 1.0, up));

    // Ground bounce below horizon
    float gnd = smoothstep(0.05, -0.25, d.y);
    col = mix(col, vec3(0.055, 0.058, 0.064), gnd * 0.85);

    float blur = mix(0.03, 0.28, rough * rough);

    // 1. Overhead long strip softbox (creates crisp longitudinal reflection on cable)
    float sbTop = smoothstep(0.76 - blur, 0.90 + blur, d.y) *
                  smoothstep(0.55 + blur, 0.18 - blur, abs(d.z));
    vec3 topTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.98, 0.99, 1.03);
    float topInt = (uLightMode == 2) ? 0.85 : (uLightMode == 3 ? 0.95 : 1.75);
    col += topTint * sbTop * topInt;

    // 2. Key softbox (front-left-high in hero, low-raking in grazing, back in backlit)
    vec3 keyDir = normalize(vec3(-0.55, 0.62, 0.56));
    vec3 keyTint = vec3(1.04, 0.99, 0.93);
    float keyInt = 2.1;
    if (uLightMode == 1) {
        keyTint = vec3(1.0);
        keyInt = 1.9;
    } else if (uLightMode == 2) {
        keyDir = normalize(vec3(-0.88, 0.24, 0.41));
        keyTint = vec3(1.06, 0.98, 0.90);
        keyInt = 2.6;
    } else if (uLightMode == 3) {
        keyDir = normalize(vec3(0.15, 0.42, -0.89));
        keyTint = vec3(1.05, 1.00, 0.94);
        keyInt = 3.0;
    }
    float sbKey = smoothstep(0.84 - blur, 0.95 + blur * 0.5, dot(d, keyDir));
    col += keyTint * sbKey * keyInt;

    // 3. Cool fill / rim strip softbox
    vec3 rimDir = normalize(vec3(0.70, 0.44, -0.56));
    vec3 rimTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.86, 0.93, 1.05);
    float rimInt = (uLightMode == 3) ? 1.85 : 1.15;
    float sbRim = smoothstep(0.80 - blur, 0.93 + blur * 0.5, dot(d, rimDir));
    col += rimTint * sbRim * rimInt;

    // 4. Negative-fill flags (dark matte cards that carve high-contrast metallic sheen)
    float flag1 = smoothstep(0.86 - blur, 0.96, dot(d, normalize(vec3(0.55, 0.16, 0.82))));
    float flag2 = smoothstep(0.85 - blur, 0.96, dot(d, normalize(vec3(-0.78, 0.12, -0.61))));
    col *= (1.0 - 0.72 * flag1) * (1.0 - 0.65 * flag2);

    return col;
}

// -----------------------------------------------------------------------------
// PBR Lighting Helpers (GGX + Anisotropic Wire Specular)
// -----------------------------------------------------------------------------
vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 fresnelSchlickRough(float cosTheta, vec3 F0, float rough) {
    return F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float G_Smith(float NoV, float NoL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) * 0.125;
    float gv = NoV / (NoV * (1.0 - k) + k);
    float gl = NoL / (NoL * (1.0 - k) + k);
    return gv * gl;
}

// Anisotropic GGX NDF (Burley / Walter) for brushed & micro-wire metals
float D_GGX_Aniso(float NoH, float ToH, float BoH, float ax, float ay) {
    float d = (ToH * ToH) / (ax * ax) + (BoH * BoH) / (ay * ay) + NoH * NoH;
    return 1.0 / (PI * ax * ay * d * d + 1e-5);
}

vec3 shadeLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float metallic, float rough,
    bool isAniso, vec3 T_aniso, vec3 B_aniso, float ax, float ay,
    float sssWrap
) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    vec3 F  = fresnelSchlick(VoH, F0);

    float D;
    if (isAniso) {
        float ToH = dot(T_aniso, H);
        float BoH = dot(B_aniso, H);
        D = D_GGX_Aniso(NoH, ToH, BoH, ax, ay);
    } else {
        D = D_GGX(NoH, max(rough * rough, 0.004));
    }
    float G = G_Smith(NoV, max(NoL, 0.001), rough);
    vec3 spec = (D * G * F) / max(4.0 * NoV * max(NoL, 0.001), 0.001);

    vec3 kD = (1.0 - F) * (1.0 - metallic);
    // Optional soft subsurface wrap for white PTFE dielectric
    float wrapDiff = max((dot(N, L) + sssWrap) / (1.0 + sssWrap), 0.0);
    float diffTerm = mix(NoL, wrapDiff, step(0.001, sssWrap));
    vec3 diff = kD * albedo * (diffTerm / PI);

    return (diff + spec * NoL) * lightCol;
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
// Camera Setup
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    if (uCamMode == 1) {
        // ~2.5x Macro close-up on the braided tinned-copper weave & PTFE transition
        ro    = vec3(-0.18, 0.92, 1.48);
        ta    = vec3(-0.08, 0.37, -0.02);
        focal = 3.15;
    } else {
        // Hero 3/4 establishing composition showing all 4 cutaway layers grounded on bench
        ro    = vec3(0.46, 2.10, 5.15);
        ta    = vec3(0.24, 0.34, -0.10);
        focal = 1.50;
    }
}

// -----------------------------------------------------------------------------
// Main Fragment Shader
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Raymarch hero cable + analytical bench plane y = 0
    float t = 0.0;
    float tMax = 14.0;
    float tBench = (rd.y < -1e-4) ? (-ro.y / rd.y) : tMax;
    if (tBench < 0.0) tBench = tMax;

    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        float d = min(dHero, p.y);
        if (d < 0.0005) {
            hit = true;
            break;
        }
        t += d;
        if (t > min(tMax, tBench + 0.05)) break;
    }

    // Background studio cyclorama if ray missed everything
    if (!hit && tBench >= tMax) {
        vec3 bg = evalStudioEnv(rd, 0.55) * 0.65;
        bg = acesToneMap(bg * 0.95);
        bg = pow(bg, vec3(1.0 / 2.2));
        if (uLightMode == 1) bg = vec3(dot(bg, vec3(0.2126, 0.7152, 0.0722)));
        fragColor = vec4(bg, 1.0);
        return;
    }

    if (!hit) t = tBench;
    vec3 p = ro + rd * t;

    int matId = MAT_BENCH;
    CableCoord cc;
    BraidInfo bi;
    float dHero = mapHeroMat(p, matId, cc, bi);

    // Required zero-bug bench classification rule
    bool isBench = (p.y <= dHero + 0.001);
    if (isBench) {
        matId = MAT_BENCH;
    }

    vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
    vec3 V = -rd;

    // Material properties
    vec3  albedo    = vec3(0.5);
    float metallic  = 0.0;
    float rough     = 0.5;
    bool  isAniso   = false;
    vec3  T_aniso   = vec3(1.0, 0.0, 0.0);
    vec3  B_aniso   = vec3(0.0, 0.0, 1.0);
    float ax        = 0.2;
    float ay        = 0.2;
    float sssWrap   = 0.0;
    float microAO   = 1.0;

    if (matId == MAT_BENCH) {
        // Dark neutral architectural studio benchtop
        float g1 = fbm(p.xz * 7.5);
        float g2 = vnoise(p.xz * 48.0);
        albedo   = mix(vec3(0.095, 0.100, 0.108), vec3(0.130, 0.136, 0.146), g1 * 0.7 + g2 * 0.3);
        if (uLightMode == 1) albedo = vec3(dot(albedo, vec3(0.333)));
        metallic = 0.04;
        rough    = 0.44 + 0.10 * g1;
        // Gentle vignette fade into studio cyclorama at far distance
        float distFade = smoothstep(3.0, 10.5, length(p.xz));
        albedo = mix(albedo, vec3(0.11, 0.115, 0.125), distFade);
    }
    else if (matId == MAT_PVC) {
        // Matte black elastomeric PVC outer jacket
        float extrude = vnoise(vec2(cc.s * 3.5, cc.theta * 32.0));
        float pebble  = fbm(vec2(cc.s * 28.0, cc.theta * 24.0));
        albedo   = vec3(0.036, 0.038, 0.042) * (0.88 + 0.24 * pebble);
        metallic = 0.0;
        rough    = 0.42 + 0.10 * pebble - 0.04 * extrude;
        // Cut face at S_PVC_END is slightly smoother (razor-sliced rubber)
        float cutFace = smoothstep(S_PVC_END - 0.015, S_PVC_END - 0.002, cc.s);
        rough = mix(rough, 0.34, cutFace);
        albedo = mix(albedo, vec3(0.048, 0.050, 0.054), cutFace * 0.6);
        // Subtle micro-pebble normal perturbation
        vec3 T_c = cc.T;
        vec3 B_c = normalize(cross(N, T_c));
        float nx = (vnoise(vec2(cc.s * 42.0 + 0.2, cc.theta * 36.0)) - 0.5);
        float ny = (vnoise(vec2(cc.s * 42.0, cc.theta * 36.0 + 0.2)) - 0.5);
        N = normalize(N + (T_c * nx + B_c * ny) * 0.045);
    }
    else if (matId == MAT_BRAID) {
        // 3D Over-Under Helical Basket-Weave of Multi-Strand Tinned-Copper Wires
        // Local circumferential tangent around cable
        vec3 eCirc = normalize(cross(cc.T, normalize(cc.Nrad * cos(cc.theta) + cc.Bup * sin(cc.theta))));
        // Wire bundle tangent along the helix (+alpha for Family A, -alpha for Family B)
        float sgn = bi.family;
        vec3 wireT = normalize(cc.T * cos(bi.alpha) - eCirc * (sgn * sin(bi.alpha)));
        // Project onto surface tangent plane
        T_aniso = normalize(wireT - N * dot(wireT, N));
        B_aniso = normalize(cross(N, T_aniso));

        // fwidth-antialiased 6 parallel micro-wires per ribbon bundle
        float wireCoord = bi.perp * (6.0 / 0.074);
        float fw = max(fwidth(wireCoord), 0.0005);
        float aa = exp(-fw * fw * 3.6); // Smooth Nyquist antialiasing

        float phase = wireCoord * TAU;
        float wireSin = sin(phase);
        float wireCos = cos(phase);

        // Micro-wire cylindrical normal tilt perpendicular to wire tangent (along B_aniso)
        N = normalize(N + B_aniso * (wireSin * 0.38 * aa));
        // Re-orthogonalize anisotropic basis after normal tilt
        T_aniso = normalize(T_aniso - N * dot(T_aniso, N));
        B_aniso = normalize(cross(N, T_aniso));

        // Inter-wire groove darkening + under-weave self-occlusion
        float groove = mix(1.0, 0.72 + 0.28 * (0.5 + 0.5 * wireCos), aa);
        float underAO = 0.68 + 0.32 * clamp(bi.wave * 0.5 + 0.5, 0.0, 1.0);
        microAO = groove * underAO;

        // Tinned-copper metallic tint: bright silvery-tin with subtle warm copper nuance
        float strandVar = hash12(vec2(floor(wireCoord), bi.family * 13.7 + floor(bi.along * 0.5)));
        vec3 tinBright = vec3(0.86, 0.85, 0.83);
        vec3 tinWarm   = vec3(0.84, 0.79, 0.73);
        albedo   = mix(tinBright, tinWarm, 0.22 + 0.25 * strandVar);
        metallic = 0.96;
        rough    = 0.19 + 0.06 * strandVar;
        isAniso  = true;
        // Tight highlight along wire tangent, broader across curved wire cross-section
        ax = 0.085 + 0.03 * strandVar;
        ay = 0.34  + 0.06 * (1.0 - aa);
    }
    else if (matId == MAT_PTFE) {
        // Milky satin-white PTFE fluoropolymer dielectric core
        float grain = fbm(vec2(cc.s * 18.0, cc.theta * 14.0));
        albedo   = vec3(0.84, 0.85, 0.835) * (0.96 + 0.05 * grain);
        metallic = 0.0;
        rough    = 0.27 + 0.06 * grain;
        sssWrap  = 0.38; // Subtle waxy translucent wrap
        // Fine axial extrusion sheen
        float cutFace = smoothstep(S_PTFE_END - 0.012, S_PTFE_END - 0.002, cc.s);
        rough = mix(rough, 0.34, cutFace);
    }
    else if (matId == MAT_CORE) {
        // Central solid electrolytic copper conductor
        float drawLines = vnoise(vec2(cc.s * 4.0, cc.theta * 64.0));
        albedo   = vec3(0.95, 0.61, 0.43) * (0.94 + 0.10 * drawLines);
        metallic = 0.98;
        rough    = 0.17 + 0.06 * drawLines;
        isAniso  = true;
        T_aniso  = normalize(cc.T - N * dot(cc.T, N));
        B_aniso  = normalize(cross(N, T_aniso));
        ax = 0.11;
        ay = 0.26;
    }

    if (uLightMode == 1) {
        albedo = vec3(dot(albedo, vec3(0.2126, 0.7152, 0.0722)));
    }

    // -------------------------------------------------------------------------
    // Studio 3-Point Light Rig per uLightMode
    // -------------------------------------------------------------------------
    vec3 L_key, C_key, L_fill, C_fill, L_rim, C_rim;
    float shK = 14.0;

    if (uLightMode == 1) {
        // Pure neutral grayscale studio
        L_key  = normalize(vec3(-0.55, 0.65, 0.52));
        C_key  = vec3(2.35);
        L_fill = normalize(vec3( 0.65, 0.45, 0.60));
        C_fill = vec3(0.75);
        L_rim  = normalize(vec3( 0.25, 0.55, -0.80));
        C_rim  = vec3(1.15);
    } else if (uLightMode == 2) {
        // Grazing raking light to carve 3D basket-weave & micro-wire relief
        L_key  = normalize(vec3(-0.88, 0.24, 0.41));
        C_key  = vec3(3.10, 2.86, 2.58);
        L_fill = normalize(vec3( 0.55, 0.50, 0.66));
        C_fill = vec3(0.42, 0.46, 0.54);
        L_rim  = normalize(vec3( 0.72, 0.30, -0.62));
        C_rim  = vec3(1.40, 1.48, 1.65);
        shK = 18.0;
    } else if (uLightMode == 3) {
        // Backlit rim light illuminating silhouette, finger-trap gaps & PTFE glow
        L_key  = normalize(vec3( 0.15, 0.44, -0.88));
        C_key  = vec3(3.40, 3.22, 2.98);
        L_fill = normalize(vec3(-0.45, 0.55, 0.70));
        C_fill = vec3(0.62, 0.66, 0.74);
        L_rim  = normalize(vec3(-0.72, 0.36, -0.59));
        C_rim  = vec3(1.55, 1.62, 1.78);
        shK = 12.0;
    } else {
        // 0: Hero museum-grade product lighting
        L_key  = normalize(vec3(-0.55, 0.62, 0.56));
        C_key  = vec3(2.55, 2.42, 2.26);
        L_fill = normalize(vec3( 0.68, 0.42, 0.60));
        C_fill = vec3(0.68, 0.75, 0.86);
        L_rim  = normalize(vec3( 0.32, 0.54, -0.78));
        C_rim  = vec3(1.35, 1.42, 1.56);
    }

    // Soft shadow from hero cable (bias p + N * 0.014)
    float shKey = softShadow(p + N * 0.014, L_key, 6.0, shK);
    float shRim = softShadow(p + N * 0.014, L_rim, 5.0, 10.0);
    float ao    = calcAO(p, N) * microAO;

    // Direct lighting
    vec3 col = vec3(0.0);
    col += shadeLight(N, V, L_key,  C_key  * shKey, albedo, metallic, rough, isAniso, T_aniso, B_aniso, ax, ay, sssWrap);
    col += shadeLight(N, V, L_fill, C_fill,         albedo, metallic, rough, isAniso, T_aniso, B_aniso, ax, ay, sssWrap);
    col += shadeLight(N, V, L_rim,  C_rim  * shRim, albedo, metallic, rough, isAniso, T_aniso, B_aniso, ax, ay, sssWrap);

    // Subtle translucent rim-glow on white PTFE when backlit
    if (matId == MAT_PTFE && uLightMode == 3) {
        float backGlow = pow(clamp(dot(V, -L_key), 0.0, 1.0), 2.5) * (0.35 + 0.65 * (1.0 - max(dot(N, V), 0.0)));
        col += vec3(0.32, 0.31, 0.28) * backGlow * (0.4 + 0.6 * shKey);
    }

    // Studio IBL (diffuse irradiance + anisotropic/isotropic specular reflection)
    float NoV = max(dot(N, V), 0.001);
    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    vec3 F_env = fresnelSchlickRough(NoV, F0, rough);

    // Anisotropic reflection direction bend for braided wires & brushed copper
    vec3 R = reflect(-V, N);
    if (isAniso) {
        vec3 anisoDir = B_aniso;
        vec3 anisoT   = cross(anisoDir, V);
        vec3 anisoN   = normalize(cross(anisoT, anisoDir));
        vec3 bentN    = normalize(mix(N, anisoN, 0.35));
        R = reflect(-V, bentN);
    }

    vec3 envSpec = evalStudioEnv(R, rough);
    vec3 envDiff = evalStudioEnv(N, 0.85);

    // Contact reflection darkening on bench under cable
    if (isBench) {
        float cableReflect = softShadow(p + N * 0.014, R, 2.5, 4.5);
        envSpec *= mix(0.28, 1.0, cableReflect);
    }

    vec3 kD_env = (1.0 - F_env) * (1.0 - metallic);
    col += kD_env * albedo * envDiff * (0.55 * ao);
    col += F_env * envSpec * (0.72 * mix(0.35, 1.0, ao));

    // Gentle distance aerial blending on far bench
    if (isBench) {
        float fog = smoothstep(4.2, 12.5, t);
        vec3 fogCol = evalStudioEnv(rd, 0.60) * 0.62;
        col = mix(col, fogCol, fog);
    }

    // Exposure & ACES Filmic Tone Mapping (keeps hero lum in 10..244, 0% clipped/black)
    float exposure = (uLightMode == 2) ? 0.84 : (uLightMode == 3 ? 0.78 : 0.86);
    col = acesToneMap(col * exposure) * 0.905;

    // Subtle studio vignette
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= clamp(vig, 0.82, 1.0);

    // sRGB encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));

    // Enforce pure neutral grayscale in uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    fragColor = vec4(col, 1.0);
}
