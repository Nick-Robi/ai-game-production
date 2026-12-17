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
// Math & Noise Helpers
// -----------------------------------------------------------------------------

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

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

float noise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);
    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// -----------------------------------------------------------------------------
// Medusa Kinematics & Local Frame
// -----------------------------------------------------------------------------

// Asymmetric medusa pulse: crisp contraction stroke, graceful elastic recovery
float pulseStroke(float phase) {
    return 0.5 + 0.5 * sin(phase - 0.38 * sin(phase));
}

float bellContract(float h) {
    float p = uTime * 1.48 - h * 0.85;
    float s = pulseStroke(p);
    return clamp(0.12 + 0.28 * s + 0.48 * clamp(uOpen, 0.0, 1.0), 0.0, 1.0);
}

// Transform world point to jellyfish local space (+Y = apex, Y=0 = margin)
vec3 toJelly(vec3 p) {
    float bob = 0.055 * sin(uTime * 1.48 - 0.55);
    float sway = 0.035 * sin(uTime * 0.62);
    vec3 q = p - vec3(sway, 0.24 + bob, 0.0);
    // Graceful diagonal studio pose so dome, 4 horseshoe gonads, and oral arms all read
    q.xy = rot2(0.22 + 0.035 * sin(uTime * 0.45)) * q.xy;
    q.yz = rot2(-0.46 + 0.025 * cos(uTime * 0.52)) * q.yz;
    q.xz = rot2(0.18 + 0.05 * sin(uTime * 0.28)) * q.xz;
    return q;
}

// -----------------------------------------------------------------------------
// Anatomical SDFs: Aurelia aurita (Moon Jellyfish)
// -----------------------------------------------------------------------------

// 1. Pulsing scalloped translucent mesoglea bell shell
float sdBellShell(vec3 q) {
    float cApex = bellContract(0.0);
    float cMarg = bellContract(1.0);
    float yApex = mix(0.55, 0.67, cApex);
    float yMargin = mix(-0.07, -0.14, cMarg);
    float h = clamp((yApex - q.y) / max(yApex - yMargin, 0.2), 0.0, 1.0);
    float cH = bellContract(h);

    float r = length(q.xz);
    float ang = atan(q.z, q.x);

    // 8 primary rhopalia scallops + 16 gentle secondary lappets
    float margMask = smoothstep(0.32, 1.0, h);
    float scallopR = (0.024 * cos(ang * 8.0) + 0.009 * cos(ang * 16.0)) * margMask;
    float scallopY = (0.020 * cos(ang * 8.0) + 0.007 * cos(ang * 16.0));
    float marginY = yMargin + scallopY;

    // Subtle 16-fold radial canal micro-ribbing along the umbrella
    float rib = 0.0032 * cos(ang * 16.0) * smoothstep(0.14, 0.78, h) * smoothstep(1.0, 0.82, h);

    // Slight inward velarium curl at bell margin during contraction
    float curl = smoothstep(0.20, 0.0, q.y - marginY) * (0.035 + 0.115 * cMarg);
    vec2 p2 = vec2(r + curl, q.y - marginY);

    float rx = mix(1.02, 0.78, cH) + scallopR + rib;
    float ry = max(yApex - marginY, 0.35);

    // Accurate oblate ellipsoid SDF (IQ)
    vec2 invR = 1.0 / vec2(max(rx, 0.2), max(ry, 0.2));
    float k0 = length(p2 * invR);
    float k1 = length(p2 * invR * invR);
    float dEllip = k0 * (k0 - 1.0) / max(k1, 1e-4);

    // Hollow gelatinous dome wall (thicker at apex, gossamer-thin at rim)
    float wallTh = mix(0.036, 0.014, smoothstep(0.0, 1.0, h));
    float dShell = abs(dEllip) - wallTh;

    // Smooth rounded marginal lip at y = marginY
    float dBell = smax(dShell, -p2.y, 0.024);
    return dBell;
}

// 2. Four horseshoe-shaped radial gonads inside the translucent bell
float sdGonads(vec3 q) {
    float cMid = bellContract(0.35);
    float yApex = mix(0.55, 0.67, bellContract(0.0));
    float yG = yApex - mix(0.24, 0.28, cMid);
    float rG = mix(0.31, 0.255, cMid);

    // Interradial 4-fold symmetry (45, 135, 225, 315 deg)
    vec2 p = abs(q.xz);
    vec2 gp = vec2(p.x + p.y, p.y - p.x) * 0.70710678;

    vec3 g = vec3(gp.x - rG, q.y - yG, gp.y);
    // Tilt each horseshoe slightly to hug the curved inner subumbrella
    g.xy = rot2(0.30) * g.xy;

    // Capped torus (horseshoe opening inward toward -X, the central stomach)
    float rRing = mix(0.145, 0.125, cMid);
    vec2 hp = vec2(abs(g.z), g.x);
    // Arc half-angle ~2.35 rad (~270 deg full horseshoe)
    const vec2 sc = vec2(0.71147, -0.70271);
    float k = (sc.y * hp.x > sc.x * hp.y) ? dot(hp, sc) : length(hp);
    float dArc = sqrt(max(dot(hp, hp) + rRing * rRing - 2.0 * rRing * k, 0.0));

    float ga = atan(g.z, g.x);
    // Delicate biological beading & organic folds along the horseshoe gonad
    float bead = 0.0055 * sin(ga * 13.0) + 0.0028 * sin(ga * 27.0 + g.y * 38.0);
    float tubeR = 0.032 + 0.006 * cos(ga * 2.0) + bead;

    float d = length(vec2(dArc, g.y * 1.18)) - tubeR;
    return d;
}

// 3. Four ruffled trailing oral arms + central manubrium
float sdOralArms(vec3 q) {
    float cMarg = bellContract(1.0);
    float yMargin = mix(-0.07, -0.14, cMarg);
    float yTop = yMargin + 0.22;
    float armLen = 1.48;
    float s = clamp((yTop - q.y) / armLen, 0.0, 1.0);

    // Smooth global current drift (C-infinity continuous across all 4 arms)
    float driftPhase = uTime * 1.48 - s * 3.8;
    vec3 w = q;
    w.x -= (0.08 * sin(driftPhase) + 0.04 * sin(uTime * 0.75 - s * 2.1)) * s * s;
    w.z -= (0.06 * cos(driftPhase * 0.85) + 0.03 * cos(uTime * 0.62 - s * 1.9)) * s * s;

    // Central manubrium / stomach pillar under the bell apex
    float manY = clamp(w.y - (yMargin + 0.05), -0.18, 0.22);
    float manR = mix(0.055, 0.13, smoothstep(-0.14, 0.16, manY)) * mix(1.0, 0.85, cMarg);
    float dMan = length(vec2(length(w.xz) - manR * 0.22, w.y - (yMargin + 0.12))) - manR;

    // Perradial 4-fold symmetry (0, 90, 180, 270 deg — interleaved with gonads)
    vec2 pxz = w.xz;
    if (abs(pxz.y) > abs(pxz.x)) {
        pxz = pxz.yx;
    }
    pxz.x = abs(pxz.x);

    // Graceful S-curve spine of each oral arm
    float pulseSway = 0.045 * sin(uTime * 1.48 - s * 5.2) * smoothstep(0.0, 0.35, s);
    float spineR = 0.045 + 0.19 * sin(pow(s, 0.78) * 2.55) * (1.0 - 0.38 * s) + pulseSway;
    spineR *= mix(1.0, 0.86, cMarg * (1.0 - s * 0.6));

    // Tapering ribbon width
    float ribbonW = (0.032 + 0.135 * sin(pow(s, 0.62) * PI)) * (1.0 - 0.18 * s);
    float u = clamp((pxz.x - spineR) / max(ribbonW, 0.015), -1.0, 1.0);
    float edgeMask = 0.22 + 0.78 * u * u;

    // Lacy double-frequency ruffled margins
    float ruf1 = 0.044 * sin(s * 30.0 - uTime * 1.85 + pxz.x * 7.0);
    float ruf2 = 0.018 * sin(s * 62.0 - uTime * 2.35 - pxz.x * 13.0);
    float ruffle = (ruf1 + ruf2) * edgeMask * smoothstep(0.0, 0.12, s) * smoothstep(1.0, 0.88, s);

    float dx = max(abs(pxz.x - spineR) - ribbonW, 0.0);
    float dz = abs(pxz.y - ruffle);
    float thick = mix(0.014, 0.0055, abs(u)) * (1.0 - 0.45 * s);
    float dArm = length(vec2(dx, dz)) - thick;

    // Cap vertically
    float dCap = max(w.y - yTop, (yTop - armLen) - w.y);
    dArm = max(dArm, dCap);

    return smin(dArm, dMan, 0.06);
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule 1)
// -----------------------------------------------------------------------------

vec3 calcBellNormal(vec3 p) {
    const float h = 0.0016;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * sdBellShell(toJelly(p + k.xyy * h)) +
        k.yyx * sdBellShell(toJelly(p + k.yyx * h)) +
        k.yxy * sdBellShell(toJelly(p + k.yxy * h)) +
        k.xxx * sdBellShell(toJelly(p + k.xxx * h))
    );
}

vec3 calcGonadNormal(vec3 p) {
    const float h = 0.0014;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * sdGonads(toJelly(p + k.xyy * h)) +
        k.yyx * sdGonads(toJelly(p + k.yyx * h)) +
        k.yxy * sdGonads(toJelly(p + k.yxy * h)) +
        k.xxx * sdGonads(toJelly(p + k.xxx * h))
    );
}

vec3 calcArmNormal(vec3 p) {
    const float h = 0.0018;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * sdOralArms(toJelly(p + k.xyy * h)) +
        k.yyx * sdOralArms(toJelly(p + k.yyx * h)) +
        k.yxy * sdOralArms(toJelly(p + k.yxy * h)) +
        k.xxx * sdOralArms(toJelly(p + k.xxx * h))
    );
}

// -----------------------------------------------------------------------------
// Procedural Radial Canals & Fine Details
// -----------------------------------------------------------------------------

float radialCanalPattern(vec3 q) {
    float cApex = bellContract(0.0);
    float cMarg = bellContract(1.0);
    float yApex = mix(0.55, 0.67, cApex);
    float yMargin = mix(-0.07, -0.14, cMarg);
    float h = clamp((yApex - q.y) / max(yApex - yMargin, 0.2), 0.0, 1.0);

    float r = length(q.xz);
    float ang = atan(q.z, q.x);

    // 16 primary radial canals
    float c1 = pow(abs(cos(ang * 8.0)), 26.0) * smoothstep(0.12, 0.28, r);
    // Secondary branching forks in mid-umbrella
    float c2 = pow(abs(cos(ang * 16.0 + 0.22 * sin(r * 13.0))), 32.0) * smoothstep(0.36, 0.56, r);
    // Fine tertiary branching near bell rim
    float c3 = pow(abs(cos(ang * 32.0 + 0.14 * sin(r * 21.0))), 38.0) * smoothstep(0.60, 0.80, r);
    // Marginal ring canal
    float ring = exp(-pow((h - 0.93) / 0.036, 2.0));
    // Subtle concentric bell growth striae
    float striae = 0.16 * pow(0.5 + 0.5 * sin(h * 46.0), 4.0) * smoothstep(0.2, 0.9, h);

    return clamp(c1 * 0.72 + c2 * 0.52 + c3 * 0.38 + ring * 0.82 + striae, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Sphere Bounding & Raymarching
// -----------------------------------------------------------------------------

vec2 intersectSphere(vec3 ro, vec3 rd, vec3 center, float rad) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - rad * rad;
    float disc = b * b - c;
    if (disc < 0.0) return vec2(-1.0);
    float s = sqrt(disc);
    return vec2(-b - s, -b + s);
}

float marchBellFront(vec3 ro, vec3 rd, float tMin, float tMax) {
    float t = tMin;
    for (int i = 0; i < 68; i++) {
        float d = sdBellShell(toJelly(ro + rd * t));
        if (d < 0.0012) return t;
        t += d * 0.82;
        if (t > tMax) break;
    }
    return -1.0;
}

// March backwards from tMax along -rd to cleanly capture the translucent back bell wall
float marchBellBack(vec3 ro, vec3 rd, float tMin, float tMax) {
    float t = tMax;
    for (int i = 0; i < 64; i++) {
        float d = sdBellShell(toJelly(ro + rd * t));
        if (d < 0.0014) return t;
        t -= d * 0.82;
        if (t < tMin) break;
    }
    return -1.0;
}

float marchGonads(vec3 ro, vec3 rd, float tMin, float tMax) {
    float t = tMin;
    for (int i = 0; i < 58; i++) {
        float d = sdGonads(toJelly(ro + rd * t));
        if (d < 0.0012) return t;
        t += d * 0.85;
        if (t > tMax) break;
    }
    return -1.0;
}

float marchOralArms(vec3 ro, vec3 rd, float tMin, float tMax) {
    float t = tMin;
    for (int i = 0; i < 76; i++) {
        float d = sdOralArms(toJelly(ro + rd * t));
        if (d < 0.0015) return t;
        t += d * 0.56;
        if (t > tMax) break;
    }
    return -1.0;
}

// -----------------------------------------------------------------------------
// Studio Lighting Rig (Modes 0..3)
// -----------------------------------------------------------------------------

struct LightRig {
    vec3 keyDir;
    vec3 keyCol;
    vec3 fillDir;
    vec3 fillCol;
    vec3 rimDir;
    vec3 rimCol;
    float bioScale;
    float monoMode;
};

LightRig getLightRig() {
    LightRig L;
    L.monoMode = 0.0;
    L.bioScale = 1.0;

    if (uLightMode == 1) {
        // Pure neutral grayscale studio lighting, bioluminescence muted
        L.keyDir = normalize(vec3(0.45, 0.78, 0.44));
        L.keyCol = vec3(1.18);
        L.fillDir = normalize(vec3(-0.68, 0.25, 0.68));
        L.fillCol = vec3(0.46);
        L.rimDir = normalize(vec3(-0.22, 0.52, -0.82));
        L.rimCol = vec3(0.74);
        L.bioScale = 0.0;
        L.monoMode = 1.0;
    } else if (uLightMode == 2) {
        // Grazing side-key to highlight scallops, radial ribs, and oral-arm ruffles
        L.keyDir = normalize(vec3(0.94, 0.18, 0.28));
        L.keyCol = vec3(1.38, 1.48, 1.62);
        L.fillDir = normalize(vec3(-0.75, -0.15, 0.64));
        L.fillCol = vec3(0.16, 0.26, 0.42);
        L.rimDir = normalize(vec3(-0.55, 0.48, -0.68));
        L.rimCol = vec3(0.55, 0.85, 1.15);
        L.bioScale = 0.85;
    } else if (uLightMode == 3) {
        // Backlit translucent transmission mode
        L.keyDir = normalize(vec3(-0.18, 0.48, -0.86));
        L.keyCol = vec3(1.55, 1.88, 2.15);
        L.fillDir = normalize(vec3(0.35, 0.65, 0.67));
        L.fillCol = vec3(0.24, 0.36, 0.52);
        L.rimDir = normalize(vec3(0.12, 0.32, -0.94));
        L.rimCol = vec3(0.95, 1.35, 1.65);
        L.bioScale = 1.15;
    } else {
        // Mode 0: Hero deep-ocean studio water tank lighting
        L.keyDir = normalize(vec3(0.36, 0.82, 0.44));
        L.keyCol = vec3(0.88, 1.16, 1.38);
        L.fillDir = normalize(vec3(-0.68, 0.18, 0.71));
        L.fillCol = vec3(0.26, 0.42, 0.64);
        L.rimDir = normalize(vec3(-0.28, 0.55, -0.79));
        L.rimCol = vec3(0.62, 0.94, 1.24);
        L.bioScale = 1.0;
    }
    return L;
}

vec3 toMono(vec3 c) {
    return vec3(dot(c, vec3(0.2126, 0.7152, 0.0722)));
}

// -----------------------------------------------------------------------------
// Surface Shaders (Returns vec4(rgb, alpha))
// -----------------------------------------------------------------------------

vec4 shadeBell(vec3 p, vec3 rd, vec3 n, bool isBack, LightRig L) {
    vec3 q = toJelly(p);
    vec3 V = -rd;
    vec3 N = dot(n, V) < 0.0 ? -n : n;

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.75);
    float fresSharp = pow(1.0 - ndv, 5.2);

    float cApex = bellContract(0.0);
    float cMarg = bellContract(1.0);
    float yApex = mix(0.55, 0.67, cApex);
    float yMargin = mix(-0.07, -0.14, cMarg);
    float h = clamp((yApex - q.y) / max(yApex - yMargin, 0.2), 0.0, 1.0);

    float canals = radialCanalPattern(q);
    float marginBand = smoothstep(0.76, 0.98, h);

    // Lighting terms
    float diffKey = max(dot(N, L.keyDir), 0.0);
    float wrapKey = max(dot(N, L.keyDir) * 0.55 + 0.45, 0.0);
    float diffFill = max(dot(N, L.fillDir) * 0.5 + 0.5, 0.0);
    float backTrans = pow(clamp(dot(-L.keyDir, V), 0.0, 1.0), 3.0) * (0.35 + 0.65 * fres);

    vec3 H = normalize(L.keyDir + V);
    float spec = pow(max(dot(N, H), 0.0), isBack ? 28.0 : 64.0);
    vec3 H2 = normalize(L.rimDir + V);
    float specRim = pow(max(dot(N, H2), 0.0), 36.0);

    // Base translucent mesoglea palette: gossamer ice-cyan + delicate lavender rim
    vec3 bodyCol = mix(vec3(0.34, 0.62, 0.86), vec3(0.64, 0.56, 0.92), marginBand * 0.68);
    vec3 canalCol = vec3(0.66, 0.86, 1.0);
    vec3 rimGlowCol = mix(vec3(0.42, 0.82, 1.0), vec3(0.76, 0.58, 0.98), 0.42);

    // Bioluminescent cyan rim boosted by uOpen (muted in lightMode 1)
    float openBoost = clamp(uOpen, 0.0, 1.0);
    float bioMask = (fres * 0.72 + marginBand * 0.55 + canals * 0.32) * L.bioScale;
    vec3 bioCol = vec3(0.16, 0.88, 1.0) * (0.28 + 0.95 * openBoost) * bioMask;

    // Assemble shaded mesoglea radiance
    vec3 col = bodyCol * (L.keyCol * wrapKey * 0.34 + L.fillCol * diffFill * 0.28);
    col += canalCol * canals * (0.18 + 0.34 * diffKey + 0.22 * openBoost * L.bioScale);
    col += rimGlowCol * fres * (L.rimCol * 0.55 + 0.34);
    col += L.keyCol * spec * (isBack ? 0.22 : 0.78);
    col += L.rimCol * specRim * 0.36;
    col += vec3(0.55, 0.84, 1.0) * backTrans * (uLightMode == 3 ? 0.85 : 0.16);
    col += bioCol;

    // Fresnel-driven optical transparency (clear center, luminous gossamer edges)
    float alpha = mix(0.11, 0.86, fres) + canals * 0.14 + marginBand * 0.12 + fresSharp * 0.18;
    if (isBack) {
        alpha *= 0.68;
        col *= 0.78;
    }

    if (L.monoMode > 0.5) {
        // Clean neutral grayscale studio readability
        float gBase = 0.22 + 0.52 * wrapKey + 0.22 * diffFill;
        float gLum = gBase * (0.36 + 0.42 * fres) + canals * (0.24 + 0.25 * diffKey) + spec * (isBack ? 0.18 : 0.65) + fres * 0.35;
        col = vec3(gLum);
        alpha = clamp(mix(0.24, 0.88, fres) + canals * 0.18 + marginBand * 0.12, 0.0, 0.92);
        if (isBack) {
            alpha *= 0.62;
            col *= 0.75;
        }
    }

    return vec4(col, clamp(alpha, 0.0, 0.94));
}

vec4 shadeGonads(vec3 p, vec3 rd, vec3 n, LightRig L) {
    vec3 V = -rd;
    vec3 N = dot(n, V) < 0.0 ? -n : n;

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.2);
    float diffKey = max(dot(N, L.keyDir), 0.0);
    float wrap = max(dot(N, L.keyDir) * 0.5 + 0.5, 0.0);
    float diffFill = max(dot(N, L.fillDir) * 0.5 + 0.5, 0.0);
    vec3 H = normalize(L.keyDir + V);
    float spec = pow(max(dot(N, H), 0.0), 34.0);

    // Iconic glowing rose-violet horseshoe gonads
    vec3 coreRose = vec3(0.98, 0.34, 0.58);
    vec3 outerViolet = vec3(0.72, 0.34, 0.92);
    vec3 albedo = mix(coreRose, outerViolet, fres * 0.72);

    float openGlow = 0.62 + 0.32 * clamp(uOpen, 0.0, 1.0);
    vec3 col = albedo * (L.keyCol * wrap * 0.55 + L.fillCol * diffFill * 0.35);
    col += mix(coreRose, vec3(1.0, 0.58, 0.84), 0.35) * openGlow * L.bioScale * (0.45 + 0.55 * (1.0 - fres * 0.35));
    col += vec3(0.95, 0.76, 1.0) * spec * 0.36;
    if (uLightMode == 3) {
        col += vec3(1.0, 0.48, 0.74) * (0.45 + 0.45 * fres);
    }

    float alpha = clamp(mix(0.78, 0.96, fres), 0.0, 0.96);

    if (L.monoMode > 0.5) {
        float gLum = 0.24 + 0.66 * diffKey + 0.26 * diffFill + 0.24 * fres + 0.32 * spec;
        col = vec3(gLum);
        alpha = 0.92;
    }

    return vec4(col, alpha);
}

vec4 shadeOralArms(vec3 p, vec3 rd, vec3 n, LightRig L) {
    vec3 q = toJelly(p);
    vec3 V = -rd;
    vec3 N = dot(n, V) < 0.0 ? -n : n;

    float cMarg = bellContract(1.0);
    float yTop = mix(-0.07, -0.14, cMarg) + 0.22;
    float s = clamp((yTop - q.y) / 1.48, 0.0, 1.0);

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.4);
    float diffKey = max(dot(N, L.keyDir), 0.0);
    float wrap = max(dot(N, L.keyDir) * 0.55 + 0.45, 0.0);
    float diffFill = max(dot(N, L.fillDir) * 0.5 + 0.5, 0.0);
    vec3 H = normalize(L.keyDir + V);
    float spec = pow(max(dot(N, H), 0.0), 40.0);

    // Delicate ruffled pearl-lavender-rose oral arms with cyan-lavender gossamer edges
    vec3 spineCol = mix(vec3(0.86, 0.56, 0.78), vec3(0.62, 0.72, 0.94), s * 0.72);
    vec3 edgeCol = mix(vec3(0.64, 0.84, 1.0), vec3(0.45, 0.92, 1.0), clamp(uOpen, 0.0, 1.0) * 0.65);

    vec3 col = spineCol * (L.keyCol * wrap * 0.48 + L.fillCol * diffFill * 0.36);
    col += edgeCol * fres * (0.42 + 0.42 * L.bioScale * (0.35 + 0.65 * clamp(uOpen, 0.0, 1.0)));
    col += L.keyCol * spec * 0.34;
    if (uLightMode == 3) {
        col += mix(spineCol, edgeCol, 0.5) * (0.48 + 0.52 * fres);
    }

    float tipFade = smoothstep(1.0, 0.78, s);
    float alpha = clamp((mix(0.28, 0.84, fres) + 0.14 * (1.0 - s)) * tipFade, 0.0, 0.90);

    if (L.monoMode > 0.5) {
        float gLum = 0.22 + 0.58 * diffKey + 0.24 * diffFill + 0.30 * fres + 0.28 * spec;
        col = vec3(gLum);
        alpha = clamp(mix(0.42, 0.88, fres) * tipFade, 0.0, 0.90);
    }

    return vec4(col, alpha);
}

// -----------------------------------------------------------------------------
// Volumetric Gossamer Marginal Tentacles & Internal Mesoglea Glow
// -----------------------------------------------------------------------------

vec4 traceVolumetricGossamer(vec3 ro, vec3 rd, float tMin, float tMax, float dither, LightRig L) {
    const int STEPS = 36;
    float dt = (tMax - tMin) / float(STEPS);
    vec3 accum = vec3(0.0);
    float alphaAcc = 0.0;

    float cApex = bellContract(0.0);
    float cMarg = bellContract(1.0);
    float yApex = mix(0.55, 0.67, cApex);
    float yMargin = mix(-0.07, -0.14, cMarg);
    float margRBase = mix(1.02, 0.78, cMarg) - (0.035 + 0.115 * cMarg);
    float yG = yApex - mix(0.24, 0.28, bellContract(0.35));
    float rG = mix(0.31, 0.255, bellContract(0.35));
    float openBoost = clamp(uOpen, 0.0, 1.0);

    for (int i = 0; i < STEPS; i++) {
        float t = tMin + (float(i) + dither) * dt;
        vec3 p = ro + rd * t;
        vec3 q = toJelly(p);

        float r = length(q.xz);
        float ang = atan(q.z, q.x);

        // 1. Fine marginal fringe tentacles hanging from the scalloped rim
        float scallopY = 0.020 * cos(ang * 8.0) + 0.007 * cos(ang * 16.0);
        float scallopR = 0.024 * cos(ang * 8.0) + 0.009 * cos(ang * 16.0);
        float localMargY = yMargin + scallopY;
        float depth = localMargY - q.y;

        if (depth > -0.02 && depth < 0.44) {
            float tentLen = 0.26 + 0.14 * (0.5 + 0.5 * sin(ang * 19.0 + sin(ang * 7.0) * 2.0));
            float lenFade = smoothstep(-0.015, 0.035, depth) * smoothstep(tentLen, tentLen * 0.22, depth);
            // Gentle outward-inward trailing wave along the fine tentacles
            float tentR = margRBase + scallopR - 0.05 * depth + 0.038 * sin(uTime * 1.48 - depth * 7.5 - 0.9) * depth;
            float shellEnv = exp(-pow((r - tentR) / 0.026, 2.0));

            // Hundreds of gossamer hair-like marginal filaments
            float f1 = pow(0.5 + 0.5 * sin(ang * 56.0 + depth * 7.0 + sin(ang * 11.0) * 1.6), 4.5);
            float f2 = pow(0.5 + 0.5 * sin(ang * 88.0 - depth * 10.5 + 1.4), 5.5);
            float fil = (f1 * 0.65 + f2 * 0.55) * shellEnv * lenFade;

            vec3 tentCol = mix(vec3(0.58, 0.80, 1.0), vec3(0.76, 0.62, 0.98), 0.35);
            tentCol += vec3(0.18, 0.88, 1.0) * openBoost * 0.45 * L.bioScale;
            if (L.monoMode > 0.5) {
                tentCol = vec3(0.72);
            } else if (uLightMode == 3) {
                tentCol *= 1.35;
            }
            float dA = fil * dt * 2.45;
            accum += tentCol * dA * (1.0 - alphaAcc);
            alphaAcc = min(alphaAcc + dA * 0.62, 0.92);
        }

        // 2. Soft internal rose-violet subsurface aura around the 4 horseshoe gonads
        if (L.monoMode < 0.5 && q.y > yMargin - 0.05 && q.y < yApex && r < 0.72) {
            vec2 fp = abs(q.xz);
            vec2 gp = vec2(fp.x + fp.y, fp.y - fp.x) * 0.70710678;
            float dg = length(vec3(gp.x - rG, (q.y - yG) * 1.35, gp.y));
            float halo = exp(-dg * dg * 26.0) * 0.42 * L.bioScale;
            vec3 haloCol = mix(vec3(0.95, 0.32, 0.60), vec3(0.64, 0.34, 0.92), clamp(dg * 2.5, 0.0, 1.0));
            accum += haloCol * halo * dt * (0.75 + 0.35 * openBoost) * (1.0 - alphaAcc);
        }

        // 3. Faint internal mesoglea bioluminescent haze inside dome
        if (q.y > yMargin && q.y < yApex && r < margRBase * 1.05) {
            float domeH = (q.y - yMargin) / max(yApex - yMargin, 0.2);
            float inDome = smoothstep(1.05, 0.65, r / max(margRBase, 0.2)) * sin(clamp(domeH, 0.0, 1.0) * PI);
            vec3 hazeCol = (L.monoMode > 0.5)
                ? vec3(0.28)
                : mix(vec3(0.12, 0.34, 0.56), vec3(0.22, 0.78, 0.96), openBoost * 0.55 * L.bioScale);
            float hazeDens = inDome * (L.monoMode > 0.5 ? 0.08 : (0.12 + 0.14 * openBoost * L.bioScale));
            accum += hazeCol * hazeDens * dt * (1.0 - alphaAcc);
        }
    }

    return vec4(accum, alphaAcc);
}

// -----------------------------------------------------------------------------
// Deep-Ocean Studio Tank Backdrop & Marine Snow
// -----------------------------------------------------------------------------

vec3 studioWaterBackdrop(vec2 uv, vec3 rd, LightRig L) {
    float v = clamp(uv.y * 0.5 + 0.5, 0.0, 1.0);
    float rad = length(uv);

    if (L.monoMode > 0.5) {
        // Neutral studio dark-charcoal gradient (cleanly above black floor)
        vec3 bg = mix(vec3(0.036), vec3(0.095), smoothstep(0.0, 1.0, v));
        bg *= 1.0 - 0.14 * rad * rad;
        return bg;
    }

    // Rich deep-ocean studio water gradient (abyssal indigo -> pelagic teal, lum ~20-30 at base)
    vec3 deepBot = vec3(0.0048, 0.0118, 0.0255);
    vec3 midOcean = vec3(0.0078, 0.0250, 0.0490);
    vec3 topWater = vec3(0.0140, 0.0480, 0.0850);
    vec3 bg = mix(deepBot, midOcean, smoothstep(0.0, 0.58, v));
    bg = mix(bg, topWater, smoothstep(0.45, 1.0, v));

    // Soft overhead studio caustic light shafts
    float shaftCoord = uv.x * 2.6 - uv.y * 0.75;
    float shaft1 = pow(0.5 + 0.5 * sin(shaftCoord * 2.4 + uTime * 0.18), 3.0);
    float shaft2 = pow(0.5 + 0.5 * sin(shaftCoord * 4.1 - uTime * 0.12 + 1.5), 4.0);
    float shafts = (shaft1 * 0.6 + shaft2 * 0.4) * smoothstep(0.15, 1.0, v) * exp(-abs(uv.x) * 0.85);
    bg += vec3(0.016, 0.056, 0.086) * shafts * (uLightMode == 3 ? 1.45 : 0.78);

    // Backlit studio halo behind jellyfish
    if (uLightMode == 3) {
        float backHalo = exp(-rad * rad * 1.45);
        bg += vec3(0.055, 0.165, 0.245) * backHalo;
    } else if (uLightMode == 2) {
        bg *= 0.82;
        bg += vec3(0.020, 0.042, 0.068) * smoothstep(-0.3, 1.2, uv.x);
    }

    // Delicate out-of-focus suspended marine snow / micro-plankton bokeh
    for (int layer = 0; layer < 2; layer++) {
        float scale = (layer == 0) ? 7.5 : 13.0;
        vec2 p = uv * scale + vec2(float(layer) * 19.3, -uTime * (0.045 + 0.02 * float(layer)));
        vec2 id = floor(p);
        vec2 f = fract(p) - 0.5;
        float h = hash12(id + float(layer) * 71.0);
        if (h > 0.76) {
            vec2 off = (vec2(hash12(id + 13.1), hash12(id + 29.7)) - 0.5) * 0.62;
            float d = length(f - off);
            float sz = mix(0.035, 0.09, fract(h * 17.3));
            float mote = smoothstep(sz, 0.0, d) * (0.25 + 0.75 * smoothstep(0.76, 1.0, h));
            float twinkle = 0.75 + 0.25 * sin(uTime * 1.4 + h * 40.0);
            bg += vec3(0.18, 0.34, 0.48) * mote * twinkle * (layer == 0 ? 0.22 : 0.14);
        }
    }

    // Subtle soft studio vignette (never crushes to black)
    bg *= mix(1.0, 0.78, smoothstep(0.45, 1.45, rad));
    return bg;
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
// Main Entrypoint
// -----------------------------------------------------------------------------

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero, 1 = ~2.5x Macro on dome/gonads/canals
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.10, 0.52, 1.56);
        ta = vec3(0.0, 0.24, 0.0);
        fl = 1.92;
    } else {
        ro = vec3(0.0, 0.14, 4.62);
        ta = vec3(0.0, -0.02, 0.0);
        fl = 1.88;
    }

    vec3 fw = normalize(ta - ro);
    vec3 rt = normalize(cross(fw, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(rt, fw);
    vec3 rd = normalize(uv.x * rt + uv.y * up + fl * fw);

    LightRig L = getLightRig();
    vec3 col = studioWaterBackdrop(uv, rd, L);

    // Bounding sphere around the full jellyfish + trailing oral arms
    vec2 bounds = intersectSphere(ro, rd, vec3(0.0, -0.15, 0.0), 2.15);
    if (bounds.y > 0.0) {
        float tMin = max(bounds.x, 0.05);
        float tMax = bounds.y;

        // Trace 4 translucent depth layers independently
        float tBellF = marchBellFront(ro, rd, tMin, tMax);
        float tBellB = -1.0;
        if (tBellF > 0.0) {
            tBellB = marchBellBack(ro, rd, tBellF + 0.05, tMax);
        }
        float tGonad = marchGonads(ro, rd, tMin, tMax);
        float tArm = marchOralArms(ro, rd, tMin, tMax);

        // Shade each hit layer
        vec4 sBellF = vec4(0.0);
        vec4 sBellB = vec4(0.0);
        vec4 sGonad = vec4(0.0);
        vec4 sArm   = vec4(0.0);

        if (tBellF > 0.0) {
            vec3 p = ro + rd * tBellF;
            sBellF = shadeBell(p, rd, calcBellNormal(p), false, L);
        }
        if (tBellB > 0.0) {
            vec3 p = ro + rd * tBellB;
            sBellB = shadeBell(p, rd, calcBellNormal(p), true, L);
        }
        if (tGonad > 0.0) {
            vec3 p = ro + rd * tGonad;
            sGonad = shadeGonads(p, rd, calcGonadNormal(p), L);
        }
        if (tArm > 0.0) {
            vec3 p = ro + rd * tArm;
            sArm = shadeOralArms(p, rd, calcArmNormal(p), L);
        }

        // Volumetric pass: fine marginal tentacles + internal gonad halo + mesoglea haze
        float dither = hash12(gl_FragCoord.xy + fract(uTime) * 37.0);
        vec4 vol = traceVolumetricGossamer(ro, rd, tMin, tMax, dither, L);

        // Sort the 4 surface layers back-to-front by depth (painter's order)
        float depths[4];
        vec4 layers[4];
        depths[0] = (tBellF > 0.0) ? tBellF : -1.0; layers[0] = sBellF;
        depths[1] = (tBellB > 0.0) ? tBellB : -1.0; layers[1] = sBellB;
        depths[2] = (tGonad > 0.0) ? tGonad : -1.0; layers[2] = sGonad;
        depths[3] = (tArm   > 0.0) ? tArm   : -1.0; layers[3] = sArm;

        // Simple 4-element descending sort (farthest first)
        for (int i = 0; i < 3; i++) {
            for (int j = i + 1; j < 4; j++) {
                if (depths[j] > depths[i]) {
                    float td = depths[i]; depths[i] = depths[j]; depths[j] = td;
                    vec4 tl = layers[i]; layers[i] = layers[j]; layers[j] = tl;
                }
            }
        }

        // Composite translucent layers over deep-ocean studio water
        for (int i = 0; i < 4; i++) {
            if (depths[i] > 0.0) {
                vec4 lay = layers[i];
                col = col * (1.0 - lay.a * 0.72) + lay.rgb * lay.a;
            }
        }

        // Blend volumetric gossamer tentacles & subsurface glow
        col = col * (1.0 - vol.a * 0.45) + vol.rgb;
    }

    if (L.monoMode > 0.5) {
        col = toMono(col);
    }

    // Exposure & ACES filmic tone mapping (keeps hero luminance softly within 10..246)
    col *= 1.06;
    col = acesToneMap(col);

    // Linear to sRGB
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    // Gentle floor & ceiling guard against 0/255 clipping
    col = clamp(col, vec3(0.042), vec3(0.962));

    fragColor = vec4(col, 1.0);
}
