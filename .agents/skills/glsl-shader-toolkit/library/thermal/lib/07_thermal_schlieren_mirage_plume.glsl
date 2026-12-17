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
const float TAU = 6.28318530718;

// -----------------------------------------------------------------------------
// Hash & 3D Value / Gradient Noise for Cast Iron, Bench & Buoyant Plume
// -----------------------------------------------------------------------------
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
        0.00,  0.80,  0.60,
       -0.80,  0.36, -0.48,
       -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = rot * p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF Primitives
// -----------------------------------------------------------------------------
float sdCylinder(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdRoundCylinder(vec3 p, float r, float rad, float h) {
    vec2 d = vec2(length(p.xz) - r + rad, abs(p.y) - h + rad);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)) - rad;
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// -----------------------------------------------------------------------------
// 3D Thermal Plume Temperature & Refractive-Index Field
// Hot air rises buoyantly above the cast-iron plate (y > 0.52), developing
// Kelvin-Helmholtz eddies and multi-scale turbulent convection filaments.
// -----------------------------------------------------------------------------
float thermalTemp(vec3 p) {
    float h = p.y - 0.53;
    if (h < -0.06 || h > 2.20) return 0.0;

    float r = length(p.xz);
    // Plume widens gently with height as ambient air is entrained
    float plumeRad = 0.42 + 0.24 * smoothstep(0.0, 1.65, h);
    float radialEnv = exp(-1.85 * (r * r) / (plumeRad * plumeRad));
    float vertEnv = smoothstep(-0.04, 0.09, h) * exp(-0.48 * max(h, 0.0));

    float env = radialEnv * vertEnv;
    if (env < 0.002) return 0.0;

    // Buoyant upward advection speed increases with uOpen
    float speed = mix(0.65, 1.15, uOpen);
    float t = uTime * speed;

    // Gentle large-scale plume meander
    float swayX = 0.065 * sin(h * 2.6 - t * 1.45) * smoothstep(0.05, 0.9, h);
    float swayZ = 0.055 * cos(h * 2.3 - t * 1.25 + 1.1) * smoothstep(0.05, 0.9, h);
    vec3 q = p - vec3(swayX, 0.0, swayZ);

    // Rising vortical eddy coordinates
    vec3 adv1 = vec3(q.x * 2.35, q.y * 1.65 - t * 1.35, q.z * 2.35);
    float n1 = fbm3(adv1);

    // Secondary finer curl-warped turbulence filaments
    vec3 warp = vec3(
        noise3(adv1 * 1.4 + vec3(3.1, -t * 0.6, 5.7)) - 0.5,
        noise3(adv1 * 1.4 + vec3(9.2, -t * 0.8, 1.3)) - 0.5,
        noise3(adv1 * 1.4 + vec3(4.8, -t * 0.5, 8.4)) - 0.5
    );
    vec3 adv2 = vec3(q.x * 4.4, q.y * 3.1 - t * 2.25, q.z * 4.4) + warp * 1.35;
    float n2 = fbm3(adv2);

    // Buoyant convective wave ripples (gives iconic schlieren striations)
    float wave = 0.5 + 0.5 * sin(q.y * 9.5 - t * 5.2 + n1 * 5.4 + r * 3.2);
    float turb = mix(n1, n2, 0.52) * 0.78 + wave * 0.22;

    // Sharpen convective boundary-layer wisps
    float filament = smoothstep(0.18, 0.88, turb);
    return env * (0.28 + 1.05 * filament);
}

// 3D refractive-index gradient: grad(n) ~ -grad(T)
vec3 thermalGradN(vec3 p) {
    const float e = 0.032;
    const vec2 k = vec2(1.0, -1.0);
    vec3 gT = (
        k.xyy * thermalTemp(p + k.xyy * e) +
        k.yyx * thermalTemp(p + k.yyx * e) +
        k.yxy * thermalTemp(p + k.yxy * e) +
        k.xxx * thermalTemp(p + k.xxx * e)
    ) / (4.0 * e);
    return -gT;
}

// -----------------------------------------------------------------------------
// Scene Geometry (Hero: Laboratory Hot Plate + Optical Reference Board)
// Material IDs:
//   1 = Dark anodized aluminum base / optical rail frame
//   2 = Brushed stainless-steel heat-shield collar & feet
//   3 = Heated dark cast-iron cylinder & grooved top plate
//   4 = Glowing cherry-red Nichrome heating coil inside recessed slot
//   5 = Optical Ronchi / Checkerboard BOS Reference Board face
//   6 = Recessed ceramic insulator wall inside heating slot
// -----------------------------------------------------------------------------
vec2 opU(vec2 a, vec2 b) {
    return (a.x < b.x) ? a : b;
}

vec2 mapHeroMat(vec3 p) {
    vec2 res = vec2(1e5, 0.0);

    // --- 1. Laboratory Hot-Plate Assembly (centered at xz = 0, grounded at y = 0) ---
    // Three leveling feet grounded cleanly on y = 0.0
    {
        float ang = atan(p.z, p.x);
        float sec = floor(ang / (TAU / 3.0) + 0.5) * (TAU / 3.0);
        vec2 fp = mat2(cos(sec), sin(sec), -sin(sec), cos(sec)) * p.xz;
        vec3 qf = vec3(fp.x - 0.44, p.y - 0.022, fp.y);
        float dFoot = sdRoundCylinder(qf, 0.068, 0.008, 0.022);
        res = opU(res, vec2(dFoot, 2.0));
    }

    // Lower anodized plinth housing (y = 0.025 .. 0.175)
    {
        float dBase = sdRoundCylinder(p - vec3(0.0, 0.100, 0.0), 0.54, 0.018, 0.078);
        // Front recessed control dial bezel (subtle lab instrument detail)
        vec3 pd = p - vec3(0.0, 0.10, 0.535);
        float dDial = sdRoundCylinder(pd.xzy, 0.036, 0.006, 0.022);
        dBase = min(dBase, dDial);
        res = opU(res, vec2(dBase, 1.0));
    }

    // Brushed stainless-steel thermal-break collar ring (y = 0.175 .. 0.215)
    {
        float dCollar = sdRoundCylinder(p - vec3(0.0, 0.195, 0.0), 0.495, 0.008, 0.022);
        res = opU(res, vec2(dCollar, 2.0));
    }

    // Heated dark cast-iron cylinder (y = 0.21 .. 0.555, r = 0.455)
    {
        float dIron = sdRoundCylinder(p - vec3(0.0, 0.382, 0.0), 0.455, 0.016, 0.173);

        // Recessed peripheral heating coil slot (y = 0.305 .. 0.375)
        float slotOuter = sdCylinder(p - vec3(0.0, 0.340, 0.0), 0.475, 0.036);
        float slotInner = sdCylinder(p - vec3(0.0, 0.340, 0.0), 0.365, 0.042);
        float slotCut = max(slotOuter, -slotInner);
        // Leave 3 narrow structural cast-iron bridge posts across the slot
        float ang = atan(p.z, p.x);
        float postMask = abs(sin(1.5 * ang - 0.55));
        float bridgeCut = slotCut;
        if (postMask < 0.14) {
            bridgeCut = max(slotCut, 0.030 - postMask * 0.22);
        }
        dIron = max(dIron, -bridgeCut);

        // Concentric thermal expansion grooves on top cast-iron face
        float rTop = length(p.xz);
        if (p.y > 0.52 && rTop < 0.42) {
            float g1 = abs(rTop - 0.16);
            float g2 = abs(rTop - 0.29);
            float groove = min(g1, g2);
            float gDepth = 0.007 * smoothstep(0.014, 0.003, groove) * smoothstep(0.535, 0.555, p.y);
            dIron += gDepth;
        }

        // Subtle cast-iron surface micro-pebble displacement (only near surface)
        if (dIron < 0.03) {
            float pebble = noise3(p * 42.0) * 0.0014;
            dIron -= pebble;
        }

        res = opU(res, vec2(dIron, 3.0));
    }

    // Recessed ceramic insulator core behind the heating coil
    {
        float dCore = sdCylinder(p - vec3(0.0, 0.340, 0.0), 0.368, 0.035);
        res = opU(res, vec2(dCore, 6.0));
    }

    // Glowing cherry-red Nichrome heating coil wrapped inside the slot
    {
        float ang = atan(p.z, p.x);
        float rCoil = 0.408;
        // Double-stacked glowing coil rings with helical winding modulation
        float helixY = 0.006 * sin(ang * 28.0);
        float dCoil1 = sdTorus(p - vec3(0.0, 0.326 + helixY, 0.0), vec2(rCoil, 0.0105));
        float dCoil2 = sdTorus(p - vec3(0.0, 0.354 - helixY, 0.0), vec2(rCoil, 0.0105));
        float dCoil = min(dCoil1, dCoil2);
        res = opU(res, vec2(dCoil, 4.0));
    }

    // --- 2. Optical Ronchi / Checkerboard BOS Reference Board (z = -1.60) ---
    {
        vec3 pb = p - vec3(0.0, 1.12, -1.62);
        // Outer anodized aluminum optical frame
        float dFrameOuter = sdBox(pb, vec3(1.62, 1.00, 0.042)) - 0.008;
        float dFrameInner = sdBox(pb - vec3(0.0, 0.0, 0.025), vec3(1.52, 0.90, 0.040));
        float dFrame = max(dFrameOuter, -dFrameInner);

        // Two optical-rail support posts + grounded feet at x = +-1.48
        vec3 pp = vec3(abs(p.x) - 1.48, p.y, p.z + 1.62);
        float dPost = sdRoundCylinder(pp - vec3(0.0, 0.12, 0.0), 0.032, 0.005, 0.12);
        float dFootRail = sdBox(pp - vec3(0.0, 0.016, 0.0), vec3(0.065, 0.016, 0.14)) - 0.004;
        dFrame = min(dFrame, min(dPost, dFootRail));
        res = opU(res, vec2(dFrame, 1.0));

        // Crisp flat optical target panel inside frame (front face at z = -1.60)
        float dPanel = sdBox(pb - vec3(0.0, 0.0, -0.004), vec3(1.53, 0.91, 0.024));
        res = opU(res, vec2(dPanel, 5.0));
    }

    return res;
}

float mapHero(vec3 p) {
    return mapHeroMat(p).x;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normals (Zero-Bug Rule 1)
vec3 calcNormalHero(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (Zero-Bug Rule 3: no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.001) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.025 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 2.6 * occ, 0.15, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment Sky with Softboxes + Negative-Fill Flags (Zero-Bug Rule 4)
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd) {
    float y = clamp(rd.y, -1.0, 1.0);
    vec3 base = mix(vec3(0.06, 0.065, 0.072), vec3(0.14, 0.15, 0.165), smoothstep(-0.2, 0.85, y));

    if (uLightMode == 2) {
        base *= 0.65;
    } else if (uLightMode == 3) {
        base *= 0.50;
    }

    // Overhead studio softbox
    vec3 topDir = normalize(vec3(0.0, 1.0, 0.12));
    float topBox = smoothstep(0.62, 0.88, dot(rd, topDir));

    // Key softbox (upper left-front in hero, grazing right in mode 2, rear in mode 3)
    vec3 keyDir = normalize(vec3(-0.62, 0.56, 0.55));
    vec3 keyCol = vec3(1.00, 0.97, 0.93) * 1.45;
    if (uLightMode == 1) {
        keyCol = vec3(1.35);
    } else if (uLightMode == 2) {
        keyDir = normalize(vec3(0.92, 0.24, 0.30));
        keyCol = vec3(1.00, 0.94, 0.86) * 1.95;
    } else if (uLightMode == 3) {
        keyDir = normalize(vec3(0.0, 0.42, -0.90));
        keyCol = vec3(0.94, 0.97, 1.00) * 2.15;
    }
    float keyBox = smoothstep(0.76, 0.94, dot(rd, keyDir));

    // Cool fill softbox (right side)
    vec3 fillDir = normalize(vec3(0.78, 0.36, 0.50));
    vec3 fillCol = (uLightMode == 1) ? vec3(0.65) : vec3(0.62, 0.72, 0.86) * 0.78;
    float fillBox = smoothstep(0.72, 0.92, dot(rd, fillDir));
    if (uLightMode == 2) fillBox *= 0.25;

    // Negative-fill studio flags (darken left/right grazing flanks for crisp metallic definition)
    float negFlagL = smoothstep(0.65, 0.92, dot(rd, normalize(vec3(-0.95, 0.08, -0.25))));
    float negFlagR = smoothstep(0.65, 0.92, dot(rd, normalize(vec3(0.95, 0.08, -0.25))));
    float negMask = 1.0 - 0.62 * max(negFlagL, negFlagR);

    vec3 col = base * negMask;
    col += vec3(0.95, 0.97, 1.0) * topBox * (uLightMode == 3 ? 0.95 : 0.72);
    col += keyCol * keyBox;
    col += fillCol * fillBox;

    return col;
}

// -----------------------------------------------------------------------------
// Crisp Analytical Anti-Aliased Optical Ronchi / Checkerboard BOS Pattern
// -----------------------------------------------------------------------------
vec3 evalOpticalBoard(vec2 xy, float dist) {
    // Board active area: x in [-1.50, 1.50], y in [0.22, 2.02]
    vec2 uv = xy - vec2(0.0, 1.12);

    // Subtle calibration border frame with fiducial tick marks
    vec2 bAbs = abs(uv);
    bool inBorder = (bAbs.x > 1.41 || bAbs.y > 0.81);
    if (inBorder) {
        float tickX = smoothstep(0.010, 0.003, abs(fract(uv.x * 5.0 + 0.5) - 0.5) / 5.0);
        float tickY = smoothstep(0.010, 0.003, abs(fract(uv.y * 5.0 + 0.5) - 0.5) / 5.0);
        float ticks = max(tickX * step(0.81, bAbs.y), tickY * step(1.41, bAbs.x));
        return mix(vec3(0.76), vec3(0.06), ticks * 0.85);
    }

    // High-contrast hybrid Optical Ronchi Grating + Precision Checkerboard:
    // Fine crisp horizontal Ronchi ruling inside alternating high-contrast checkerboard cells,
    // so both horizontal and vertical refractive-index gradients bend lines unmistakably!
    float aa = max(0.0035 * dist, 0.0025);

    // Checkerboard macro grid (0.14m cells)
    float cellFreq = 7.5;
    vec2 cf = fract(uv * cellFreq) - 0.5;
    float cx = smoothstep(-aa * cellFreq, aa * cellFreq, cf.x);
    float cy = smoothstep(-aa * cellFreq, aa * cellFreq, cf.y);
    float checker = mix(cx, 1.0 - cx, cy);

    // Fine Ronchi ruling (vertical + diagonal optical bars in upper/center calibration band)
    float ronchiFreq = 22.5;
    float rf = sin(uv.x * ronchiFreq * PI);
    float ronchi = smoothstep(-aa * ronchiFreq * 2.2, aa * ronchiFreq * 2.2, rf);

    // Crisp horizontal ruling lines across the center plume band for dramatic vertical mirage shear
    float horizFreq = 18.0;
    float hf = sin((uv.y + 0.12) * horizFreq * PI);
    float horizRonchi = smoothstep(-aa * horizFreq * 2.2, aa * horizFreq * 2.2, hf);

    // Split optical target cleanly:
    // Center zone (|x| < 0.72) = ultra-crisp horizontal/vertical Ronchi-checkerboard matrix
    // Outer zones = crisp high-contrast Ronchi vertical bars + optical checkerboard
    float centerBlend = smoothstep(0.76, 0.68, abs(uv.x));
    float pattern = mix(mix(checker, ronchi, 0.55), mix(checker, horizRonchi, 0.45), centerBlend);

    // High-contrast laboratory print reflectance (rich matte black 0.038, crisp paper white 0.84)
    return mix(vec3(0.038), vec3(0.84), pattern);
}

// -----------------------------------------------------------------------------
// PBR Shading Helpers (GGX + Schlick Fresnel)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float G_SchlickGGX(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) / 8.0;
    float gv = NoV / (NoV * (1.0 - k) + k + 1e-5);
    float gl = NoL / (NoL * (1.0 - k) + k + 1e-5);
    return gv * gl;
}

vec3 F_Schlick(float cosT, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosT, 0.0, 1.0), 5.0);
}

vec3 shadeDirectLight(
    vec3 N, vec3 V, vec3 L, vec3 lightCol,
    vec3 albedo, float rough, float metal, float shadow
) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0 || shadow <= 0.001) return vec3(0.0);

    vec3 H = normalize(V + L);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float HoV = max(dot(H, V), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metal);
    float a = max(rough * rough, 0.004);
    float D = D_GGX(NoH, a);
    float G = G_SchlickGGX(NoV, NoL, rough);
    vec3 F = F_Schlick(HoV, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 kD = (1.0 - F) * (1.0 - metal);
    vec3 diff = kD * albedo / PI;

    return (diff + spec) * lightCol * NoL * shadow;
}

// -----------------------------------------------------------------------------
// Curved-Ray Eikonal Trace Through 3D Thermal Plume + Solid Raymarch
// -----------------------------------------------------------------------------
struct TraceResult {
    bool hit;
    vec3 pos;
    vec3 rd;
    float dist;
    float schlierenX;
    float schlierenMag;
    float plumeHeat;
};

// Ray-cylinder intersection for the plume volume (centered at x=0, z=0, y in [0.48, 2.55], r=0.98)
vec2 intersectPlumeBounds(vec3 ro, vec3 rd) {
    const float R = 0.98;
    float a = dot(rd.xz, rd.xz);
    float b = 2.0 * dot(ro.xz, rd.xz);
    float c = dot(ro.xz, ro.xz) - R * R;
    float disc = b * b - 4.0 * a * c;
    if (disc < 0.0 || a < 1e-6) return vec2(1.0, -1.0);
    float s = sqrt(disc);
    float t0 = (-b - s) / (2.0 * a);
    float t1 = (-b + s) / (2.0 * a);

    // Clip to vertical slab y in [0.48, 2.55]
    if (abs(rd.y) > 1e-5) {
        float ty0 = (0.48 - ro.y) / rd.y;
        float ty1 = (2.55 - ro.y) / rd.y;
        t0 = max(t0, min(ty0, ty1));
        t1 = min(t1, max(ty0, ty1));
    } else if (ro.y < 0.48 || ro.y > 2.55) {
        return vec2(1.0, -1.0);
    }
    return vec2(max(t0, 0.0), t1);
}

TraceResult traceScene(vec3 ro, vec3 rd) {
    TraceResult tr;
    tr.hit = false;
    tr.pos = ro;
    tr.rd = rd;
    tr.dist = 0.0;
    tr.schlierenX = 0.0;
    tr.schlierenMag = 0.0;
    tr.plumeHeat = 0.0;

    vec2 pSpan = intersectPlumeBounds(ro, rd);
    bool hasPlume = (pSpan.y > pSpan.x);
    bool didPlume = false;

    vec3 p = ro;
    float tTotal = 0.0;
    const float tMax = 14.0;

    // Refraction strength scales smoothly with uOpen (0..1)
    float bendStrength = mix(0.032, 0.145, uOpen);

    for (int i = 0; i < 128; i++) {
        // Enter 3D refractive-index gradient integration when crossing plume bounding volume
        if (hasPlume && !didPlume && tTotal >= pSpan.x - 0.02) {
            didPlume = true;
            float spanLen = min(pSpan.y - max(tTotal, pSpan.x), 2.15);
            const int NSTEPS = 28;
            float ds = spanLen / float(NSTEPS);

            for (int j = 0; j < NSTEPS; j++) {
                float dSolid = mapScene(p);
                if (dSolid < 0.0015) {
                    tr.hit = true;
                    tr.pos = p;
                    tr.rd = rd;
                    tr.dist = tTotal;
                    return tr;
                }

                // Midpoint sample of 3D refractive-index gradient
                vec3 pm = p + rd * (0.5 * ds);
                vec3 gN = thermalGradN(pm);
                // Transverse gradient perpendicular to ray bends the ray cleanly
                vec3 gPerp = gN - rd * dot(gN, rd);

                rd = normalize(rd + gPerp * bendStrength * ds);
                p += rd * ds;
                tTotal += ds;

                // Accumulate optical schlieren knife-edge deflection signals
                tr.schlierenX += gN.x * ds;
                tr.schlierenMag += length(gPerp) * ds;
                tr.plumeHeat += thermalTemp(pm) * ds;
            }
            continue;
        }

        float d = mapScene(p);
        if (d < 0.0012) {
            tr.hit = true;
            tr.pos = p;
            tr.rd = rd;
            tr.dist = tTotal;
            return tr;
        }

        // Clamp step before entering plume bounds so we never skip over it
        float stepLen = d;
        if (hasPlume && !didPlume && tTotal + stepLen > pSpan.x) {
            stepLen = max(pSpan.x - tTotal, 0.005);
        }

        p += rd * stepLen;
        tTotal += stepLen;
        if (tTotal > tMax) break;
    }

    tr.pos = p;
    tr.rd = rd;
    tr.dist = tTotal;
    return tr;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Hero lum 10-248, 0% crushed black / clipped white)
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
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup (uCamMode 0 = Hero, 1 = ~2.5x Macro on glowing slot & rising boundary layer)
    vec3 ro, ta;
    float focal;
    if (uCamMode == 1) {
        ro = vec3(0.46, 0.70, 1.24);
        ta = vec3(-0.02, 0.58, -0.08);
        focal = 1.62;
    } else {
        ro = vec3(0.0, 1.00, 2.65);
        ta = vec3(0.0, 0.90, -0.15);
        focal = 1.18;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd0 = normalize(uv.x * cu + uv.y * cv + focal * cw);

    // Primary curved-ray trace
    TraceResult tr = traceScene(ro, rd0);

    vec3 col = studioEnv(tr.rd);

    // Studio key & fill light rig
    vec3 Lkey = normalize(vec3(-0.62, 0.56, 0.55));
    vec3 Ckey = vec3(1.00, 0.97, 0.93) * 2.35;
    vec3 Lfill = normalize(vec3(0.78, 0.42, 0.48));
    vec3 Cfill = vec3(0.74, 0.82, 0.95) * 0.85;
    float shadowK = 10.0;

    if (uLightMode == 1) {
        Ckey = vec3(2.25);
        Cfill = vec3(0.82);
    } else if (uLightMode == 2) {
        Lkey = normalize(vec3(0.92, 0.24, 0.30));
        Ckey = vec3(1.00, 0.93, 0.84) * 3.10;
        Cfill = vec3(0.55, 0.62, 0.72) * 0.42;
        shadowK = 14.0;
    } else if (uLightMode == 3) {
        Lkey = normalize(vec3(0.0, 0.42, -0.90));
        Ckey = vec3(0.94, 0.97, 1.00) * 2.75;
        Cfill = vec3(0.50, 0.56, 0.66) * 0.48;
        shadowK = 12.0;
    }

    // Incandescent cherry-red coil intensity (scales slightly with uOpen)
    float heatLevel = mix(0.82, 1.32, uOpen);
    vec3 coilCoreCol = vec3(1.00, 0.16, 0.03) * 3.2 * heatLevel;
    vec3 coilHotCol  = vec3(1.00, 0.46, 0.10) * 4.4 * heatLevel;

    if (tr.hit) {
        vec3 p = tr.pos;
        vec3 V = -tr.rd;

        // Zero-Bug Rule 2: exact bench classification
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N;
        vec3 albedo = vec3(0.18);
        float rough = 0.45;
        float metal = 0.0;
        vec3 emissive = vec3(0.0);

        if (isBench) {
            N = vec3(0.0, 1.0, 0.0);
            // Dark brushed laboratory slate/stone benchtop
            float grain = fbm3(vec3(p.x * 10.0, 0.0, p.z * 10.0));
            float micro = noise3(vec3(p.x * 48.0, 0.0, p.z * 48.0));
            albedo = mix(vec3(0.085, 0.090, 0.098), vec3(0.125, 0.130, 0.140), grain);
            rough = mix(0.32, 0.48, micro);
            metal = 0.05;
        } else {
            N = calcNormalHero(p);
            float matId = mapHeroMat(p).y;

            if (matId < 1.5) {
                // Dark anodized aluminum housing / optical board frame
                float brush = noise3(vec3(p.x * 35.0, p.y * 85.0, p.z * 35.0));
                albedo = vec3(0.075, 0.080, 0.088) + 0.015 * brush;
                rough = 0.34 + 0.08 * brush;
                metal = 0.78;
            } else if (matId < 2.5) {
                // Brushed stainless-steel collar & feet
                float brush = noise3(vec3(atan(p.z, p.x) * 24.0, p.y * 90.0, 1.0));
                albedo = vec3(0.66, 0.68, 0.71);
                rough = 0.22 + 0.09 * brush;
                metal = 0.94;
            } else if (matId < 3.5) {
                // Heated dark cast-iron cylinder & top plate
                float pebble = fbm3(p * 34.0);
                float patina = fbm3(p * 8.5 + vec3(2.1));
                albedo = mix(vec3(0.055, 0.057, 0.062), vec3(0.105, 0.102, 0.100), patina);
                // Subtle heat-blued / oxidized sheen near the top heated rim
                float topHeat = smoothstep(0.42, 0.56, p.y);
                albedo = mix(albedo, vec3(0.085, 0.068, 0.064), topHeat * 0.45);
                rough = mix(0.36, 0.58, pebble);
                metal = 0.72;

                // Subtle deep cherry-red thermal glow radiating inside the slot walls & top grooves
                float slotProx = exp(-abs(p.y - 0.340) * 26.0) * smoothstep(0.46, 0.37, length(p.xz));
                emissive += vec3(0.95, 0.10, 0.02) * slotProx * 0.95 * heatLevel;

                // Faint dark-crimson thermal incandescence inside the top expansion grooves
                float rTop = length(p.xz);
                float grooveGlow = smoothstep(0.012, 0.002, min(abs(rTop - 0.16), abs(rTop - 0.29)));
                grooveGlow *= smoothstep(0.535, 0.556, p.y);
                emissive += vec3(0.85, 0.08, 0.015) * grooveGlow * 0.55 * heatLevel;
            } else if (matId < 4.5) {
                // Glowing cherry-red Nichrome heating coil
                albedo = vec3(0.08, 0.03, 0.02);
                rough = 0.35;
                metal = 0.4;
                float viewCore = pow(max(dot(N, V), 0.0), 1.4);
                float pulse = 0.94 + 0.06 * sin(uTime * 2.2 + atan(p.z, p.x) * 6.0);
                emissive = mix(coilCoreCol, coilHotCol, viewCore * 0.72) * pulse;
            } else if (matId < 5.5) {
                // Crisp high-contrast black-and-white optical Ronchi/checkerboard board
                albedo = evalOpticalBoard(p.xy, tr.dist);
                rough = 0.78;
                metal = 0.0;
            } else {
                // Recessed ceramic insulator behind heating coil (bathed in cherry-red glow)
                albedo = vec3(0.24, 0.20, 0.18);
                rough = 0.85;
                metal = 0.0;
                emissive = vec3(0.92, 0.11, 0.02) * 1.15 * heatLevel;
            }
        }

        // Shadows & AO (Zero-Bug Rule 3: bias p + N * 0.014)
        float shKey = calcSoftShadow(p + N * 0.014, Lkey, 6.0, shadowK);
        float ao = calcAO(p, N);

        // Direct studio lighting
        vec3 direct = shadeDirectLight(N, V, Lkey, Ckey, albedo, rough, metal, shKey);
        direct += shadeDirectLight(N, V, Lfill, Cfill, albedo, rough, metal, 1.0);

        // Local warm cherry-red bounce light from the glowing heating coil onto bench & collar
        {
            vec3 coilAnchor = vec3(normalize(p.xz + vec2(1e-4)) * 0.41, 0.0).xzy;
            coilAnchor.y = 0.340;
            vec3 toCoil = coilAnchor - p;
            float dCoil = length(toCoil);
            vec3 Lcoil = toCoil / max(dCoil, 1e-4);
            float atten = 1.0 / (1.0 + 10.5 * dCoil * dCoil);
            float nDotC = max(dot(N, Lcoil), 0.0);
            float slotVis = smoothstep(0.18, 0.35, p.y) * smoothstep(0.55, 0.35, p.y);
            // Allow gentle red glow onto the bench right beneath the hot plate too
            float benchGlow = isBench ? smoothstep(0.95, 0.42, length(p.xz)) * 0.22 : 0.0;
            direct += albedo * vec3(1.0, 0.14, 0.025) * (nDotC * (0.85 * slotVis + benchGlow) * atten) * 1.35 * heatLevel;
        }

        // Studio IBL ambient + specular reflection
        vec3 R = reflect(-V, N);
        vec3 envSpec = studioEnv(R);
        vec3 envDiff = studioEnv(N);
        vec3 F0 = mix(vec3(0.04), albedo, metal);
        vec3 F = F_Schlick(max(dot(N, V), 0.0), F0);
        vec3 kD = (1.0 - F) * (1.0 - metal);

        float specFade = mix(1.0, 0.18, rough * rough);
        vec3 ambient = (kD * albedo * envDiff * 0.52 + F * envSpec * specFade * 0.82) * ao;

        col = ambient + direct + emissive;

        // Subtle distance studio haze toward the far background
        float fog = 1.0 - exp(-0.012 * tr.dist * tr.dist);
        col = mix(col, studioEnv(tr.rd) * 0.85, fog * 0.35);
    }

    // -------------------------------------------------------------------------
    // Optical Schlieren Knife-Edge Contrast & Subtle Mirage Sheen
    // Enhances readability of buoyant convection waves across the Ronchi board
    // -------------------------------------------------------------------------
    if (tr.schlierenMag > 0.001) {
        // Knife-edge horizontal refractive-index gradient contrast (bright/dark schlieren relief)
        float schlierenGain = mix(0.14, 0.48, uOpen);
        float knifeEdge = clamp(tr.schlierenX * 0.38, -0.45, 0.45);
        col *= (1.0 + knifeEdge * schlierenGain);

        // Faint luminous caustic edge along steep thermal shear fronts
        float shearGlint = smoothstep(0.35, 1.85, tr.schlierenMag) * mix(0.025, 0.095, uOpen);
        vec3 glintTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.00, 0.94, 0.88);
        col += glintTint * shearGlint * (uLightMode == 3 ? 1.55 : 0.85);
    }

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // Subtle studio vignette
    float vig = 1.0 - 0.18 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // ACES Filmic Tone Mapping + sRGB Gamma (keeps luminance cleanly in 10..248)
    col = acesToneMap(col * 1.08);
    col = pow(col, vec3(1.0 / 2.2));
    col = mix(vec3(0.045), vec3(0.965), col);

    fragColor = vec4(col, 1.0);
}
