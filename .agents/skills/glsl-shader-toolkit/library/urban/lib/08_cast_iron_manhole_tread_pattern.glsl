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
// Hash & Procedural Noise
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

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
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

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        vec3 i3 = floor(p);
        vec3 f3 = fract(p);
        vec3 u = f3 * f3 * (3.0 - 2.0 * f3);
        float n000 = hash13(i3 + vec3(0,0,0));
        float n100 = hash13(i3 + vec3(1,0,0));
        float n010 = hash13(i3 + vec3(0,1,0));
        float n110 = hash13(i3 + vec3(1,1,0));
        float n001 = hash13(i3 + vec3(0,0,1));
        float n101 = hash13(i3 + vec3(1,0,1));
        float n011 = hash13(i3 + vec3(0,1,1));
        float n111 = hash13(i3 + vec3(1,1,1));
        float nx00 = mix(n000, n100, u.x);
        float nx10 = mix(n010, n110, u.x);
        float nx01 = mix(n001, n101, u.x);
        float nx11 = mix(n011, n111, u.x);
        float nxy0 = mix(nx00, nx10, u.y);
        float nxy1 = mix(nx01, nx11, u.y);
        v += a * mix(nxy0, nxy1, u.z);
        p = p * 2.05 + vec3(13.7, 29.3, 7.1);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF Primitives & Operators
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdBox2D(vec2 p, vec2 b) {
    vec2 d = abs(p) - b;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float sdRoundBox2D(vec2 p, vec2 b, float r) {
    return sdBox2D(p, b - vec2(r)) - r;
}

// -----------------------------------------------------------------------------
// Manhole Cover Tread & Relief Pattern
// -----------------------------------------------------------------------------
// Returns vec2(reliefHeight, featureId)
// reliefHeight in [0.0, 0.022], featureId: 0=valley, 1=lug, 2=rib/rim, 3=collar
float evalLugRing(float r, float ang, float r0, float r1, float sectors, float rows, float lugSize) {
    if (r < r0 - 0.02 || r > r1 + 0.02) return 0.0;
    float dr = (r1 - r0) / rows;
    float rowF = (r - r0) / dr;
    float rowIdx = floor(rowF);
    if (rowIdx < 0.0 || rowIdx >= rows) return 0.0;

    float vr = (fract(rowF) - 0.5) * dr;
    float rMid = r0 + (rowIdx + 0.5) * dr;

    float secAng = TAU / sectors;
    float stagger = mod(rowIdx, 2.0) * 0.5 * secAng;
    float aMod = mod(ang + PI + stagger, secAng) - 0.5 * secAng;
    float va = aMod * rMid;

    // Crisp truncated diamond / waffle anti-slip lug with 45-deg cast draft
    float dDia = abs(va) * 0.88 + abs(vr) * 1.02;
    // Slight chamfer on diamond tips
    float dBox = max(abs(va), abs(vr)) * 1.18;
    float dShape = max(dDia, dBox);

    float h = smoothstep(lugSize + 0.011, lugSize - 0.006, dShape);
    // Crisp flat plateau on top of lug
    h = smoothstep(0.0, 0.88, h);
    // Clean fade at ring boundaries
    float edgeMask = smoothstep(0.0, 0.008, r - r0) * smoothstep(0.0, 0.008, r1 - r);
    return h * edgeMask;
}

// Distance to twin pry-bar pick holes (elongated slots at x = +/- 0.77, z = 0)
float sdPickHole2D(vec2 xz) {
    vec2 q = vec2(abs(xz.x) - 0.77, xz.y);
    // Elongated slot oriented tangentially (along Z)
    return sdRoundBox2D(q, vec2(0.036, 0.095), 0.024);
}

// Full top-surface relief evaluation
// Returns vec3(height, crestMask, ribMask)
vec3 evalManholeRelief(vec2 xz) {
    float r = length(xz);
    float ang = atan(xz.y, xz.x);

    float h = 0.0;
    float ribMask = 0.0;

    // 1. Concentric radial tread rings of diamond/waffle anti-slip lugs
    float lugOuter = evalLugRing(r, ang, 0.645, 0.925, 36.0, 3.0, 0.038);
    float lugMid   = evalLugRing(r, ang, 0.385, 0.595, 24.0, 2.0, 0.040);
    float lugInner = evalLugRing(r, ang, 0.195, 0.340, 14.0, 1.0, 0.042);

    float lugs = max(lugOuter, max(lugMid, lugInner));

    // 2. Center foundry hub medallion (r < 0.175): crisp geometric 4-diamond waffle boss
    float hubBoss = 0.0;
    if (r < 0.185) {
        vec2 cRot = mat2(0.7071, -0.7071, 0.7071, 0.7071) * xz;
        float dCenterDia = abs(cRot.x) + abs(cRot.y);
        float innerCross = smoothstep(0.092, 0.076, dCenterDia);
        float centerHole = smoothstep(0.022, 0.034, r);
        hubBoss = innerCross * centerHole;
        // Small raised center button
        hubBoss = max(hubBoss, smoothstep(0.026, 0.015, r) * 0.92);
    }

    // 3. Concentric structural divider ribs & outer rim collar
    float outerRim = smoothstep(0.934, 0.948, r) * smoothstep(1.062, 1.045, r);
    // Subtle decorative recessed groove near outer edge
    float outerGroove = smoothstep(0.012, 0.004, abs(r - 1.012));
    outerRim *= (1.0 - 0.35 * outerGroove);

    float rib1 = smoothstep(0.022, 0.010, abs(r - 0.620));
    float rib2 = smoothstep(0.020, 0.009, abs(r - 0.362));
    float rib3 = smoothstep(0.019, 0.009, abs(r - 0.176));

    // 4. Radial structural spokes at 45, 135, 225, 315 deg (clear of pick holes at 0, 180)
    vec2 sp = abs(xz);
    float dDiag = abs(sp.x - sp.y) * 0.7071;
    float spokeMask = smoothstep(0.022, 0.010, dDiag) * smoothstep(0.165, 0.190, r) * smoothstep(0.960, 0.935, r);

    float ribs = max(max(outerRim, rib1), max(max(rib2, rib3), spokeMask));

    // 5. Raised protective cast collars around the twin pry-bar pick holes
    float dHole = sdPickHole2D(xz);
    float collarOuter = smoothstep(0.056, 0.042, dHole);
    float collarCut = smoothstep(-0.006, 0.008, dHole);
    float collar = collarOuter * collarCut;

    // Suppress lugs cleanly inside the pick-hole collar zone
    float holeClear = smoothstep(0.044, 0.068, dHole);
    lugs *= holeClear;

    // Combine heights (ribs slightly proud of valleys, lugs & collars same nominal plane)
    h = max(lugs * 0.96, max(hubBoss * 0.92, max(ribs * 0.98, collar * 1.00)));
    ribMask = max(ribs, collar);

    // Subtle foundry sand-cast unevenness on valleys, smoother on worn crests
    float castGrain = (fbm2(xz * 26.0) - 0.5) * 0.08;
    float crestMask = smoothstep(0.62, 0.92, h);
    float finalH = max(0.0, h * 0.021 + castGrain * 0.014 * (1.0 - 0.75 * crestMask));

    return vec3(finalH, crestMask, ribMask);
}

// -----------------------------------------------------------------------------
// Scene SDF: Hero Manhole Cover + Grounded Studio Bench
// -----------------------------------------------------------------------------
float mapHero(vec3 p) {
    float r = length(p.xz);

    // Quick bounding sphere shortcut when far away
    float dBound = length(p - vec3(0.0, 0.075, 0.0)) - 1.25;
    if (dBound > 0.35) {
        return dBound;
    }

    // Revolved heavy cast-iron disc profile grounded at y = 0.0
    // Lower seating foot: r = 1.015, y in [0.0, 0.036]
    vec2 qFoot = vec2(r, p.y - 0.018);
    float dFoot = sdRoundBox2D(qFoot, vec2(1.015, 0.018), 0.006);

    // Upper heavy cast flange: r = 1.072, y in [0.022, 0.140]
    vec2 qFlange = vec2(r, p.y - 0.081);
    float dFlange = sdRoundBox2D(qFlange, vec2(1.072, 0.059), 0.014);

    float dBody = smin(dFoot, dFlange, 0.010);

    // Subtle foundry parting line / side casting rib around outer edge
    float sideCast = (fbm2(vec2(atan(p.z, p.x) * 8.0, p.y * 28.0)) - 0.5) * 0.0018;
    dBody += sideCast * smoothstep(0.95, 1.04, r);

    // Top-surface tread relief (applied strictly on upper face)
    float topMask = smoothstep(0.095, 0.128, p.y) * smoothstep(1.08, 1.02, r);
    if (topMask > 0.001) {
        vec3 rel = evalManholeRelief(p.xz);
        // Lipschitz-safe displacement
        dBody -= rel.x * topMask;
    }

    // Subtract twin pry-bar pick holes with deep cavity & chamfered lip
    float dHole2D = sdPickHole2D(p.xz);
    // Cavity goes from top down to y = 0.048
    float dHoleVert = abs(p.y - 0.118) - 0.070;
    float dPickHole = max(dHole2D, dHoleVert);
    // Slight top chamfer flare on pick-hole opening
    float chamfer = max(dHole2D - max(0.0, (p.y - 0.146) * 0.65), p.y - 0.175);
    dPickHole = min(dPickHole, chamfer);

    dBody = smax(dBody, -dPickHole, 0.0035);

    // Scale slightly inside hero bounding volume for rock-solid Lipschitz convergence on steep lug walls
    return dBody * 0.72;
}

float mapScene(vec3 p) {
    float dHero = mapHero(p);
    float dBench = p.y;
    return min(dHero, dBench);
}

// Rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.0011;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Rule (3): Clean hero-only soft shadow (no ph!)
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        if (t > tMax) break;
        float h = mapHero(ro + rd * t);
        if (h < 0.0008) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

// Multi-scale ambient occlusion
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.036 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.08, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = rd.y;
    vec3 col;

    // Base studio cyclorama dome
    vec3 floorBounce = vec3(0.11, 0.11, 0.115);
    vec3 horizonCol  = vec3(0.24, 0.245, 0.255);
    vec3 zenithCol   = vec3(0.18, 0.19, 0.21);

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        floorBounce = vec3(0.11);
        horizonCol  = vec3(0.24);
        zenithCol   = vec3(0.19);
    } else if (lightMode == 2) {
        // Grazing: moodier overhead so raking light dominates
        floorBounce = vec3(0.08, 0.082, 0.086);
        horizonCol  = vec3(0.17, 0.175, 0.185);
        zenithCol   = vec3(0.12, 0.125, 0.135);
    } else if (lightMode == 3) {
        // Backlit: cooler dark front, brighter rear cyclorama
        floorBounce = vec3(0.09, 0.095, 0.105);
        horizonCol  = vec3(0.20, 0.21, 0.225);
        zenithCol   = vec3(0.13, 0.14, 0.155);
    }

    col = mix(horizonCol, zenithCol, smoothstep(0.0, 0.85, max(y, 0.0)));
    col = mix(col, floorBounce, smoothstep(0.0, -0.35, min(y, 0.0)));

    // Overhead main softbox (rectangular projection on ceiling)
    if (y > 0.05) {
        vec2 ceilUV = rd.xz / max(y, 0.12);
        // Primary key softbox (front-left)
        float sb1 = smoothstep(0.95, 0.55, max(abs(ceilUV.x + 0.55) * 0.9, abs(ceilUV.y - 0.35) * 1.15));
        vec3 sb1Col = (lightMode == 1) ? vec3(1.85) : vec3(1.95, 1.90, 1.82);
        if (lightMode == 2) sb1Col *= 0.45;
        if (lightMode == 3) sb1Col *= 0.50;
        col += sb1Col * sb1 * smoothstep(0.05, 0.28, y);

        // Secondary fill strip softbox (right-back)
        float sb2 = smoothstep(0.85, 0.45, max(abs(ceilUV.x - 1.15) * 1.35, abs(ceilUV.y + 0.65) * 0.75));
        vec3 sb2Col = (lightMode == 1) ? vec3(1.25) : vec3(1.18, 1.26, 1.38);
        if (lightMode == 3) sb2Col *= 1.45;
        col += sb2Col * sb2 * smoothstep(0.08, 0.30, y);
    }

    // Grazing low side softbox for mode 2
    if (lightMode == 2) {
        vec3 grazDir = normalize(vec3(-0.90, 0.24, 0.36));
        float gBox = smoothstep(0.86, 0.96, dot(rd, grazDir));
        col += vec3(2.4, 2.25, 2.05) * gBox;
    }

    // Backlit rim strip softbox for mode 3
    if (lightMode == 3) {
        vec3 backDir = normalize(vec3(0.18, 0.36, -0.91));
        float bBox = smoothstep(0.80, 0.95, dot(rd, backDir));
        col += vec3(2.5, 2.45, 2.38) * bBox;
    }

    // Negative-fill flags (dark studio cards on left-rear and right-front for crisp metallic contrast)
    float flag1 = smoothstep(0.74, 0.88, dot(rd, normalize(vec3(0.88, 0.14, 0.45))));
    float flag2 = smoothstep(0.78, 0.92, dot(rd, normalize(vec3(-0.78, 0.12, -0.61))));
    col *= (1.0 - 0.68 * max(flag1, flag2));

    if (lightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }
    return col;
}

// -----------------------------------------------------------------------------
// PBR Lighting Helpers (GGX Specular + Diffuse)
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float V_SmithGGX(float NoV, float NoL, float a) {
    float a2 = a * a;
    float gv = NoL * sqrt(NoV * NoV * (1.0 - a2) + a2);
    float gl = NoV * sqrt(NoL * NoL * (1.0 - a2) + a2);
    return 0.5 / max(gv + gl, 1e-5);
}

vec3 F_Schlick(float VoH, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - VoH, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float roughness, float clearcoat, float clearRough) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 1e-4);
    vec3 H = normalize(V + L);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    float a = max(roughness * roughness, 0.008);

    float D = D_GGX(NoH, a);
    float Vis = V_SmithGGX(NoV, NoL, a);
    vec3 F = F_Schlick(VoH, F0);

    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;
    vec3 spec = D * Vis * F;

    // Rainwater clearcoat specular lobe (when damp/wet)
    if (clearcoat > 0.01) {
        float ac = max(clearRough * clearRough, 0.004);
        float Dc = D_GGX(NoH, ac);
        float Vc = V_SmithGGX(NoV, NoL, ac);
        vec3 Fc = F_Schlick(VoH, vec3(0.025)) * clearcoat;
        spec = mix(spec, spec * (1.0 - Fc) + Dc * Vc * Fc, clearcoat);
    }

    return (diff + spec) * lightCol * NoL;
}

// ACES Filmic Tone Mapping (Narkowicz)
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Material Evaluation & Shading
// -----------------------------------------------------------------------------
vec3 shadeHero(vec3 p, vec3 N, vec3 V, float ao, int lightMode) {
    float openVal = clamp(uOpen, 0.0, 1.0);
    float r = length(p.xz);

    // Evaluate relief & structural masks
    vec3 rel = evalManholeRelief(p.xz);
    float reliefH = rel.x;
    float crestMask = rel.y;
    float ribMask = rel.z;

    // Side & cavity masks
    float isTop = smoothstep(0.095, 0.135, p.y) * smoothstep(0.35, 0.80, N.y);
    float dHole = sdPickHole2D(p.xz);
    float inCavity = smoothstep(0.015, -0.015, dHole) * smoothstep(0.145, 0.110, p.y);
    float valleyMask = (1.0 - crestMask) * isTop;

    // Multi-frequency procedural textures
    float macroNoise = fbm2(p.xz * 2.8 + vec2(3.1, -1.7));
    float midNoise   = fbm2(p.xz * 11.5 + vec2(-5.4, 8.2));
    float fineGrit   = fbm2(p.xz * 48.0);
    float castPebble = fbm3(p * 55.0);

    // Subtle directional shoe/tire polish streaks on lug crests
    float streakNoise = fbm2(vec2(p.x * 32.0 + p.z * 9.0, p.z * 6.5));
    float wearMask = crestMask * isTop * smoothstep(0.18, 0.78, 0.58 + 0.35 * macroNoise - 0.18 * openVal);
    // Outer rim and structural ribs also pick up bright foot/tire wear
    wearMask = clamp(wearMask + ribMask * crestMask * isTop * 0.25, 0.0, 1.0);
    wearMask *= (1.0 - inCavity);

    // 1. Base dark matte sand-cast iron
    vec3 castIronAlbedo = mix(vec3(0.072, 0.075, 0.080), vec3(0.105, 0.108, 0.114), castPebble);
    float metallic = 0.52;
    float roughness = mix(0.58, 0.74, castPebble);
    vec3 albedo = castIronAlbedo;

    // 2. Shoe-and-tire-polished metallic silver lug crests
    vec3 polishedSteel = mix(vec3(0.46, 0.48, 0.51), vec3(0.66, 0.68, 0.71), streakNoise);
    albedo = mix(albedo, polishedSteel, wearMask);
    metallic = mix(metallic, 0.90, wearMask);
    roughness = mix(roughness, mix(0.20, 0.34, streakNoise), wearMask);

    // 3. Packed street grit & mineral dust in the deepest recessed valleys
    float gritMask = valleyMask * smoothstep(0.014, 0.002, reliefH) * smoothstep(0.28, 0.75, midNoise + 0.25 * fineGrit);
    // Also pack slight grit along the bottom contact rim & pick-hole interior
    gritMask = clamp(gritMask + inCavity * 0.55, 0.0, 1.0);
    vec3 gritCol = mix(vec3(0.135, 0.125, 0.112), vec3(0.21, 0.195, 0.172), fineGrit);
    albedo = mix(albedo, gritCol, gritMask * 0.82);
    metallic = mix(metallic, 0.02, gritMask * 0.85);
    roughness = mix(roughness, 0.92, gritMask * 0.85);

    // 4. Warm rust-oxide patina (concentrated in valleys & flanks; expands with uOpen)
    float rustBias = mix(0.32, 0.78, openVal);
    float rustBase = smoothstep(0.68 - rustBias * 0.52, 0.95 - rustBias * 0.45, midNoise * 0.65 + macroNoise * 0.45);
    // Rust thrives in valleys, lug flanks, pick-hole walls, and side rim; resists worn crests
    float rustZone = clamp(valleyMask * 1.15 + (1.0 - isTop) * 0.55 + inCavity * 0.85, 0.0, 1.0);
    // With higher uOpen, rust creeps slightly onto worn edges too
    float rustMask = clamp(rustBase * mix(rustZone, 1.0, openVal * 0.28) * (1.0 - wearMask * (0.92 - 0.25 * openVal)), 0.0, 1.0);

    vec3 deepOxide   = vec3(0.24, 0.088, 0.036);
    vec3 warmFerric  = vec3(0.45, 0.185, 0.062);
    vec3 ochreRust   = vec3(0.54, 0.270, 0.095);
    vec3 rustCol = mix(deepOxide, warmFerric, smoothstep(0.25, 0.72, midNoise));
    rustCol = mix(rustCol, ochreRust, smoothstep(0.62, 0.92, fineGrit) * (0.4 + 0.6 * openVal));

    albedo = mix(albedo, rustCol, rustMask);
    metallic = mix(metallic, 0.04, rustMask);
    roughness = mix(roughness, mix(0.80, 0.93, fineGrit), rustMask);

    // 5. Damp rainwater sheen & puddled recesses driven by uOpen (0..1)
    float waterPool = valleyMask * smoothstep(0.011, 0.001, reliefH) * smoothstep(0.10, 0.72, openVal + (macroNoise - 0.5) * 0.22);
    float dampFilm  = smoothstep(0.05, 0.85, openVal) * clamp(valleyMask * 0.95 + (1.0 - wearMask) * 0.45 + 0.22, 0.0, 1.0);
    dampFilm *= smoothstep(0.22, 0.78, macroNoise + openVal * 0.45);

    // Wet porous darkening on non-metallic rust/grit & cast iron
    float wetDarken = mix(1.0, 0.46, clamp(dampFilm * 0.7 + waterPool * 0.6, 0.0, 1.0) * (1.0 - metallic * 0.75));
    albedo *= wetDarken;

    // Tighter roughness on damp surfaces, glossy rainwater meniscus in pooled valleys
    roughness = mix(roughness, 0.24, dampFilm * 0.58);
    roughness = mix(roughness, 0.06, waterPool * 0.88);
    float clearcoat = clamp(dampFilm * 0.45 + waterPool * 0.92, 0.0, 1.0);
    float clearRough = mix(0.16, 0.035, waterPool);

    // Micro-normal perturbation (cast pebble + grit grain, flattened by still rainwater pools)
    float e = 0.0025;
    float g0 = fbm2(p.xz * 42.0);
    float gx = fbm2((p.xz + vec2(e, 0.0)) * 42.0);
    float gz = fbm2((p.xz + vec2(0.0, e)) * 42.0);
    vec3 microN = vec3(g0 - gx, 0.0, g0 - gz) * 4.5;
    float bumpAmp = mix(0.085, 0.018, wearMask) * (1.0 - waterPool * 0.92);
    vec3 shadingN = normalize(N + microN * bumpAmp);
    // Flatten puddle normal gently toward horizontal water meniscus
    shadingN = normalize(mix(shadingN, vec3(0.0, 1.0, 0.0), waterPool * 0.72));

    // Setup 3-point studio light rig according to uLightMode
    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;

    if (lightMode == 1) {
        // Pure neutral grayscale studio
        keyDir  = normalize(vec3(-0.62, 0.74, 0.54));
        fillDir = normalize(vec3(0.75, 0.52, 0.40));
        rimDir  = normalize(vec3(0.28, 0.50, -0.82));
        keyCol  = vec3(2.45);
        fillCol = vec3(0.72);
        rimCol  = vec3(1.15);
    } else if (lightMode == 2) {
        // Grazing raking light
        keyDir  = normalize(vec3(-0.88, 0.25, 0.40));
        fillDir = normalize(vec3(0.72, 0.58, 0.38));
        rimDir  = normalize(vec3(0.35, 0.35, -0.86));
        keyCol  = vec3(3.10, 2.92, 2.68);
        fillCol = vec3(0.45, 0.48, 0.54);
        rimCol  = vec3(0.85, 0.90, 0.98);
    } else if (lightMode == 3) {
        // Backlit studio rim
        keyDir  = normalize(vec3(0.22, 0.40, -0.89));
        fillDir = normalize(vec3(-0.48, 0.62, 0.62));
        rimDir  = normalize(vec3(-0.78, 0.45, -0.43));
        keyCol  = vec3(3.25, 3.15, 3.00);
        fillCol = vec3(0.68, 0.72, 0.78);
        rimCol  = vec3(1.30, 1.35, 1.45);
    } else {
        // Mode 0: Hero studio lighting
        keyDir  = normalize(vec3(-0.60, 0.75, 0.52));
        fillDir = normalize(vec3(0.76, 0.48, 0.44));
        rimDir  = normalize(vec3(0.28, 0.46, -0.84));
        keyCol  = vec3(2.65, 2.58, 2.46);
        fillCol = vec3(0.68, 0.73, 0.80);
        rimCol  = vec3(1.20, 1.24, 1.32);
    }

    // Hero-only soft shadow (Rule 3: bias p + N * 0.014)
    float shKey = softShadow(p + N * 0.014, keyDir, 3.2, 10.0);
    float shRim = softShadow(p + N * 0.014, rimDir, 2.6, 8.0);

    vec3 Lo = vec3(0.0);
    Lo += evalDirectLight(shadingN, V, keyDir, keyCol, albedo, metallic, roughness, clearcoat, clearRough) * shKey;
    Lo += evalDirectLight(shadingN, V, fillDir, fillCol, albedo, metallic, roughness, clearcoat, clearRough) * (0.45 + 0.55 * ao);
    Lo += evalDirectLight(shadingN, V, rimDir, rimCol, albedo, metallic, roughness, clearcoat, clearRough) * shRim;

    // Image-Based Studio Reflection & Ambient Diffuse
    vec3 R = reflect(-V, shadingN);
    float NoV = max(dot(shadingN, V), 0.001);
    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    vec3 F_env = F0 + (max(vec3(1.0 - roughness), F0) - F0) * pow(1.0 - NoV, 5.0);

    // Blurred vs crisp env lookup approximation
    vec3 envSharp = sampleStudioEnv(R, lightMode);
    vec3 envBlur  = sampleStudioEnv(normalize(mix(R, shadingN, 0.65)), lightMode);
    vec3 envSpec  = mix(envSharp, envBlur, smoothstep(0.05, 0.75, roughness));
    vec3 envDiff  = sampleStudioEnv(shadingN, lightMode);

    // Specular occlusion to keep valleys & pick-hole interior grounded
    float specAO = clamp(pow(NoV + ao, exp2(-16.0 * roughness - 1.0)) - 1.0 + ao, 0.05, 1.0);
    vec3 iblDiff = (1.0 - F_env) * (1.0 - metallic) * albedo * envDiff * 0.85 * ao;
    vec3 iblSpec = F_env * envSpec * (1.0 - 0.55 * roughness) * specAO;

    // Rainwater clearcoat reflection from studio softboxes
    if (clearcoat > 0.01) {
        float Fc_env = 0.025 + 0.975 * pow(1.0 - NoV, 5.0);
        vec3 waterRefl = mix(envSharp, envBlur, clearRough * 2.0);
        iblSpec += waterRefl * Fc_env * clearcoat * 1.15 * specAO;
    }

    vec3 col = Lo + iblDiff + iblSpec;

    // Deepen pick-hole interior shadow naturally
    col *= mix(1.0, 0.28, inCavity * smoothstep(0.125, 0.070, p.y));

    if (lightMode == 1) {
        float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(l);
    }

    return col;
}

vec3 shadeBench(vec3 p, vec3 N, vec3 V, float ao, int lightMode) {
    // Matte architectural studio tabletop (fine mineral stone-resin finish)
    float n1 = fbm2(p.xz * 2.2);
    float n2 = fbm2(p.xz * 18.0);
    vec3 benchBase = (lightMode == 1) ? vec3(0.32) : vec3(0.33, 0.325, 0.315);
    vec3 albedo = benchBase * (0.93 + 0.11 * n1 + 0.04 * (n2 - 0.5));
    float roughness = mix(0.74, 0.86, n2);

    vec3 keyDir, fillDir, rimDir;
    vec3 keyCol, fillCol, rimCol;
    if (lightMode == 1) {
        keyDir  = normalize(vec3(-0.62, 0.74, 0.54));
        fillDir = normalize(vec3(0.75, 0.52, 0.40));
        rimDir  = normalize(vec3(0.28, 0.50, -0.82));
        keyCol  = vec3(2.20);
        fillCol = vec3(0.65);
        rimCol  = vec3(0.95);
    } else if (lightMode == 2) {
        keyDir  = normalize(vec3(-0.88, 0.25, 0.40));
        fillDir = normalize(vec3(0.72, 0.58, 0.38));
        rimDir  = normalize(vec3(0.35, 0.35, -0.86));
        keyCol  = vec3(2.75, 2.60, 2.40);
        fillCol = vec3(0.42, 0.45, 0.50);
        rimCol  = vec3(0.75, 0.80, 0.88);
    } else if (lightMode == 3) {
        keyDir  = normalize(vec3(0.22, 0.40, -0.89));
        fillDir = normalize(vec3(-0.48, 0.62, 0.62));
        rimDir  = normalize(vec3(-0.78, 0.45, -0.43));
        keyCol  = vec3(2.80, 2.72, 2.62);
        fillCol = vec3(0.60, 0.64, 0.70);
        rimCol  = vec3(1.10, 1.15, 1.22);
    } else {
        keyDir  = normalize(vec3(-0.60, 0.75, 0.52));
        fillDir = normalize(vec3(0.76, 0.48, 0.44));
        rimDir  = normalize(vec3(0.28, 0.46, -0.84));
        keyCol  = vec3(2.35, 2.28, 2.18);
        fillCol = vec3(0.62, 0.66, 0.72);
        rimCol  = vec3(1.00, 1.04, 1.10);
    }

    // Cast soft shadow from hero onto bench (Rule 3: bias p + N * 0.014)
    float shKey = softShadow(p + N * 0.014, keyDir, 4.5, 10.0);
    float shRim = softShadow(p + N * 0.014, rimDir, 4.5, 8.0);

    vec3 Lo = vec3(0.0);
    Lo += evalDirectLight(N, V, keyDir, keyCol, albedo, 0.0, roughness, 0.0, 0.5) * shKey;
    Lo += evalDirectLight(N, V, fillDir, fillCol, albedo, 0.0, roughness, 0.0, 0.5) * (0.45 + 0.55 * ao);
    Lo += evalDirectLight(N, V, rimDir, rimCol, albedo, 0.0, roughness, 0.0, 0.5) * shRim;

    // Subtle bench contact shadow under outer flange undercut
    float r = length(p.xz);
    float contactDark = smoothstep(0.98, 1.20, r);
    float groundedAO = mix(0.26, 1.0, contactDark) * ao;

    vec3 envDiff = sampleStudioEnv(N, lightMode);
    vec3 R = reflect(-V, N);
    float NoV = max(dot(N, V), 0.001);
    float fres = 0.03 + 0.14 * pow(1.0 - NoV, 5.0);
    vec3 envSpec = sampleStudioEnv(normalize(mix(R, N, 0.55)), lightMode) * fres * 0.45;

    vec3 col = Lo + albedo * envDiff * 0.75 * groundedAO + envSpec * groundedAO;

    // Gentle radial studio vignette / cyclorama fade at far bench distance
    float distFade = smoothstep(2.6, 8.5, length(p.xz));
    vec3 bgCol = sampleStudioEnv(normalize(vec3(p.x, 0.18, p.z)), lightMode) * 0.92;
    col = mix(col, bgCol, distFade);

    if (lightMode == 1) {
        float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(l);
    }

    return col;
}

// -----------------------------------------------------------------------------
// Camera & Main Raymarcher
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    // Subtle slow turntable drift if uTime advances, steady at uTime=0
    float orbit = uTime * 0.12;
    mat2 rotY = mat2(cos(orbit), -sin(orbit), sin(orbit), cos(orbit));

    vec3 ro, ta;
    float focal;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on diamond lugs, twin pick hole, polished crests & damp rust valleys
        ro = vec3(0.64, 0.76, 0.94);
        ta = vec3(0.56, 0.11, 0.04);
        focal = 2.35;
    } else {
        // Hero 3/4 elevated product framing
        ro = vec3(-0.18, 1.72, 2.28);
        ta = vec3(0.0, 0.05, 0.02);
        focal = 1.95;
    }

    ro.xz = rotY * ro.xz;
    ta.xz = rotY * ta.xz;

    vec3 fw = normalize(ta - ro);
    vec3 ri = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(ri, fw);
    vec3 rd = normalize(uv.x * ri + uv.y * up + focal * fw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;

    for (int i = 0; i < 140; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0006) {
            hit = true;
            break;
        }
        t += d;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Rule (2): Bench vs hero classification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);
        vec3 V = -rd;
        float ao = calcAO(p, N);

        if (isBench) {
            col = shadeBench(p, N, V, ao, uLightMode);
        } else {
            col = shadeHero(p, N, V, ao, uLightMode);
        }
    } else {
        col = sampleStudioEnv(rd, uLightMode) * 0.92;
    }

    // Subtle exposure calibration & ACES tone mapping
    col *= 1.05;
    col = acesToneMap(col);

    // Subtle studio vignette
    float vig = 1.0 - 0.10 * dot(uv, uv);
    col *= vig;

    // sRGB gamma
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
