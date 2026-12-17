#version 300 es
// Wood-fired stoneware jar shoulder with thick gravity-pooled vitreous
// olive-amber wood-ash glaze running down from the rim in 3D bulbous teardrops
// and rivulets over raw, dry, toasted iron-speckled clay with kiln-blush orange
// flashing and glassy meniscus halos around each bead.
// uOpen (0..1): extends glaze flow and teardrop reach further down the raw clay wall.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265;
const float TAU = 6.28318530;
const float FAR = 20.0;

const float JAR_H = 1.32;
const float WALL_THICK = 0.088;

float sat(float x) { return clamp(x, 0.0, 1.0); }
float sq(float x) { return x * x; }

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}
float smax(float a, float b, float k) { return -smin(-a, -b, k); }

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

vec3 safeNorm(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

// Wrap angle difference cleanly to [-PI, PI]
float angleDiff(float a, float b) {
    float d = a - b;
    return d - TAU * floor((d + PI) / TAU);
}

// Hash without sine (David Hoskins)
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

float hash13(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float s = 0.0;
    float a = 0.54;
    for (int i = 0; i < 4; i++) {
        s += a * vnoise(p);
        p = rot2(0.57) * p * 2.03 + vec2(11.3, -7.8);
        a *= 0.48;
    }
    return s;
}

// Fast 3x3 Voronoi returning (F1 distance, edge distance F2-F1, cell ID)
vec3 voronoiEdge(vec2 x) {
    vec2 n = floor(x);
    vec2 f = x - n;
    vec2 mg = vec2(0.0), mr = vec2(0.0);
    float md = 8.0;
    vec2 bestCell = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = 0.14 + 0.72 * hash22(n + g);
            vec2 r = g + o - f;
            float d = dot(r, r);
            if (d < md) {
                md = d;
                mr = r;
                mg = g;
                bestCell = n + g;
            }
        }
    }
    float me = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = mg + vec2(float(i), float(j));
            vec2 o = 0.14 + 0.72 * hash22(n + g);
            vec2 r = g + o - f;
            vec2 dr = r - mr;
            float dr2 = dot(dr, dr);
            if (dr2 > 1e-5) {
                float e = 0.5 * (dot(r, r) - md) * inversesqrt(dr2);
                me = min(me, e);
            }
        }
    }
    return vec3(sqrt(max(md, 0.0)), me, hash12(bestCell));
}

// ---------------------------------------------------------------------------
// Tier 1: Wheel-Thrown Stoneware Jar Profile & Clay Body SDF
// ---------------------------------------------------------------------------
float jarOuterRadius(float y, float theta) {
    float h = clamp(y / JAR_H, 0.0, 1.0);
    // Classic wood-fired stoneware tsubo/jar shoulder curve:
    // Trimmed foot at y=0 -> broad swelling belly -> inward-curving shoulder -> rolled lip
    float belly = sin(pow(clamp(h, 0.001, 0.999), 0.78) * PI);
    float r = 0.54 + 0.30 * belly;
    // Slight inward taper near neck and rolled stoneware lip at top
    float neckPinch = -0.055 * smoothstep(0.76, 0.94, h);
    float lipRoll = 0.032 * exp(-sq((h - 0.975) / 0.038));
    // Trimmed foot ring undercut near base (y = 0..0.08)
    float footStep = -0.036 * (1.0 - smoothstep(0.055, 0.095, y));
    // Subtle hand-thrown organic asymmetry
    float asym = 0.011 * cos(2.0 * theta + 0.55) + 0.006 * sin(3.0 * theta - 1.1);
    return r + neckPinch + lipRoll + footStep + asym;
}

// Wheel-throwing horizontal potter's ribs on the stoneware clay wall
float throwingRibs(float y, float theta) {
    float wobble = 0.014 * sin(theta * 2.0 + y * 4.2) + 0.007 * cos(theta * 3.0 - y * 6.0);
    float r1 = sin((y + wobble) * 52.0);
    float r2 = sin((y + wobble * 0.6) * 118.0 + 1.3) * 0.35;
    float ribMask = smoothstep(0.08, 0.18, y) * smoothstep(1.29, 1.14, y);
    return (r1 * 0.0046 + r2 * 0.0018) * ribMask;
}

float mapClay(vec3 p) {
    float r = length(p.xz);
    float theta = atan(p.z, p.x + 1e-6);
    float yClamped = clamp(p.y, 0.0, JAR_H);
    float rOut = jarOuterRadius(yClamped, theta);
    float rIn = rOut - WALL_THICK;

    // Outer convex wall + hollow upper interior (thick ceramic floor at y = 0.12)
    float dOuter = r - rOut;
    float dInner = rIn - r;
    float dCavity = max(dInner, 0.14 - p.y);
    float dWall = max(dOuter, -dCavity);

    // Rolled rounded lip at top (y = JAR_H) and clean grounded base at y = 0
    float dTop = p.y - JAR_H;
    float dBot = -p.y;
    float d = smax(dWall, dTop, 0.038);
    d = smax(d, dBot, 0.014);

    // Add wheel-throwing ribs near the outer clay surface
    if (abs(d) < 0.06 && r > rOut - 0.045) {
        d -= throwingRibs(p.y, theta);
    }
    return d;
}

// ---------------------------------------------------------------------------
// Tier 2: 3D Gravity-Pooled Wood-Ash Glaze Blanket, Rivulets & Bulbous Teardrops
// ---------------------------------------------------------------------------
// Upper glaze blanket frontier height around the jar circumference
float glazeFrontierY(float theta) {
    float flow = sat(uOpen);
    float wave = 0.048 * sin(theta * 3.0 - 0.6)
               + 0.032 * cos(theta * 5.0 + 1.1)
               + 0.016 * sin(theta * 8.0 + 0.3);
    return 0.96 + wave - 0.15 * flow;
}

// Parameters for each of the 10 gravity-driven glaze drips:
// returns vec4(theta0, tipY, beadRadius, streamWidth)
vec4 dripParams(int idx) {
    float flow = sat(uOpen);
    // Carefully composed front-facing hero drips (theta near PI/2 = 1.57)
    // hanging over the exposed raw stoneware belly, plus full 360-degree drips.
    float theta0, baseTip, beadR, streamW;
    if (idx == 0) {
        // Hero centerpiece long rivulet & plump bulbous teardrop
        theta0 = 1.46; baseTip = 0.48; beadR = 0.068; streamW = 0.034;
    } else if (idx == 1) {
        // Secondary left-front medium-long drip
        theta0 = 1.90; baseTip = 0.60; beadR = 0.058; streamW = 0.030;
    } else if (idx == 2) {
        // Right-front graceful mid drip
        theta0 = 1.08; baseTip = 0.64; beadR = 0.054; streamW = 0.029;
    } else if (idx == 3) {
        // Short plump bead between hero and left-front
        theta0 = 1.68; baseTip = 0.76; beadR = 0.046; streamW = 0.026;
    } else if (idx == 4) {
        // Left shoulder heavy drip
        theta0 = 2.28; baseTip = 0.54; beadR = 0.060; streamW = 0.032;
    } else if (idx == 5) {
        // Right shoulder drip
        theta0 = 0.68; baseTip = 0.58; beadR = 0.054; streamW = 0.030;
    } else if (idx == 6) {
        // Far-left silhouette drip
        theta0 = 2.74; baseTip = 0.66; beadR = 0.052; streamW = 0.028;
    } else if (idx == 7) {
        // Far-right silhouette drip
        theta0 = 0.18; baseTip = 0.68; beadR = 0.050; streamW = 0.028;
    } else if (idx == 8) {
        // Back-left drip
        theta0 = -2.20; baseTip = 0.58; beadR = 0.056; streamW = 0.030;
    } else {
        // Back-right drip
        theta0 = -0.95; baseTip = 0.60; beadR = 0.054; streamW = 0.030;
    }
    // uOpen extends glaze flow smoothly further down onto the raw clay wall
    float tipY = max(0.18, baseTip - flow * (0.28 + 0.08 * hash12(vec2(float(idx), 4.7))));
    return vec4(theta0, tipY, beadR, streamW);
}

// Signed distance to the 3D proud vitreous glaze layer (blanket + rivulets + bulbous teardrops)
float mapGlaze(vec3 p) {
    float r = length(p.xz);
    float theta = atan(p.z, p.x + 1e-6);
    float yClamped = clamp(p.y, 0.0, JAR_H);
    float rOut = jarOuterRadius(yClamped, theta);

    // 1. Thick pooled rim & upper shoulder glaze blanket (strictly above fY on exterior)
    float fY = glazeFrontierY(theta);
    float rimPool = 0.016 * exp(-sq((p.y - 1.24) / 0.10));
    float edgeBead = 0.012 * exp(-sq((p.y - (fY + 0.024)) / 0.036));
    float blanketThick = 0.014 + rimPool + edgeBead;

    // Outer glaze shell bounded below by the undulating frontier fY and above by the rolled lip
    float dShellOuter = r - (rOut + blanketThick);
    float dOuterBlanket = smax(max(dShellOuter, p.y - (JAR_H + 0.014)), fY - p.y, 0.022);
    dOuterBlanket = max(dOuterBlanket, (rOut - 0.032) - r);

    // Rim cap spilling over the top rolled lip and strictly 0.24 units down the inner wall
    float dRimRing = max(r - (rOut + blanketThick), (rOut - WALL_THICK - 0.010) - r);
    float dRimSpill = smax(max(dRimRing, p.y - (JAR_H + 0.014)), 1.08 - p.y, 0.036);

    float dBlanket = min(dOuterBlanket, dRimSpill);
    float dGlaze = dBlanket;

    // 2. 10 real 3D gravity-pulled rivulets & proud bulbous teardrop beads
    // Fast radial bounding check before iterating drips
    if (abs(r - rOut) < 0.24 && p.y > 0.06 && p.y < 1.15) {
        for (int i = 0; i < 10; i++) {
            vec4 dp = dripParams(i);
            float th0 = dp.x;
            float tipY = dp.y;
            float beadR = dp.z;
            float streamW = dp.w;

            // Quick angular & height pruning
            float dThRough = angleDiff(theta, th0);
            if (abs(dThRough) > 0.36 || p.y < tipY - 0.16) continue;

            // Subtle organic meandering path down the curved shoulder
            float fi = float(i);
            float meander = 0.024 * sin(p.y * 6.8 + fi * 2.1) * smoothstep(fY + 0.05, tipY, p.y);
            float thCenter = th0 + meander;
            float dArc = angleDiff(theta, thCenter) * rOut;

            // A. Bulbous 3D gravity-swollen teardrop bead at the tip of the rivulet
            float beadY = tipY + beadR * 0.78;
            float rAtBead = jarOuterRadius(beadY, thCenter);
            // Center slightly embedded into the clay surface so the bead bulges proudly outward
            vec3 beadCenter = vec3(cos(thCenter) * (rAtBead - 0.008), beadY, sin(thCenter) * (rAtBead - 0.008));
            // Local tangent-normal frame at the bead for exact 3D teardrop ellipsoid
            vec3 nRad = vec3(cos(thCenter), 0.0, sin(thCenter));
            vec3 tTan = vec3(-sin(thCenter), 0.0, cos(thCenter));
            vec3 rel = p - beadCenter;
            float locR = dot(rel, nRad);
            float locT = dot(rel, tTan);
            float locY = rel.y;

            // Gravity-heavy teardrop: wider & fuller at bottom (locY < 0), tapering upward
            float dropTaper = mix(1.12, 0.72, smoothstep(-beadR, beadR * 1.35, locY));
            vec3 eScale = vec3(beadR * 0.74 * dropTaper, beadR * 1.18, beadR * 0.88 * dropTaper);
            vec3 qDrop = vec3(locR, locY, locT) / eScale;
            float dBead = (length(qDrop) - 1.0) * min(eScale.x, min(eScale.y, eScale.z));

            // B. Raised convex rivulet channel connecting the upper blanket to the teardrop
            float startY = fY + 0.06;
            float ySeg = clamp(p.y, beadY, startY);
            float tAlong = sat((startY - ySeg) / max(startY - beadY, 0.05));
            // Slight surface-tension neck pinch just above the heavy teardrop
            float neckPinch = 1.0 - 0.24 * exp(-sq((tAlong - 0.78) / 0.18));
            float wCur = streamW * neckPinch * mix(1.22, 0.86, tAlong);
            float thickCur = 0.021 * neckPinch * mix(1.05, 0.82, tAlong);

            float radialDist = r - (rOut - 0.006);
            vec3 qRiv = vec3(radialDist / thickCur, (p.y - ySeg) / 0.032, dArc / wCur);
            float dRiv = (length(qRiv) - 1.0) * min(thickCur, wCur);

            // Smooth-union the teardrop bead with its feeding rivulet
            float dDrip = smin(dBead, dRiv, 0.022);
            dGlaze = smin(dGlaze, dDrip, 0.024);
        }
    }

    return dGlaze;
}

// Distance-only combined scene map for fast raymarching & shadows
float map(vec3 p) {
    // Fast bounding cylinder/sphere early-out
    vec3 bc = p - vec3(0.0, 0.66, 0.0);
    float bSph = length(bc) - 1.24;
    if (bSph > 0.25) return bSph;

    float dClay = mapClay(p);
    float dGlaze = mapGlaze(p);
    // Tiny meniscus fillet where vitreous glaze fuses onto the raw clay
    return smin(dClay, dGlaze, 0.0045) * 0.74;
}

vec3 calcNormal(vec3 p) {
    const vec2 e = vec2(0.0012, 0.0);
    return safeNorm(vec3(
        map(p + e.xyy) - map(p - e.xyy),
        map(p + e.yxy) - map(p - e.yxy),
        map(p + e.yyx) - map(p - e.yyx)
    ));
}

float trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.004;
    for (int i = 0; i < 165; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00065) return t;
        t += max(0.00055, d * 0.88);
        if (t > maxT) break;
    }
    return -1.0;
}

float calcShadow(vec3 p, vec3 l) {
    float t = 0.015;
    float vis = 1.0;
    for (int i = 0; i < 38; i++) {
        float d = map(p + l * t);
        vis = min(vis, clamp(5.0 * d / max(t, 1e-4), 0.04, 1.0));
        if (vis < 0.05) break;
        t += clamp(d * 0.85, 0.012, 0.20);
        if (t > 2.6) break;
    }
    return vis;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float s = 0.025 * float(i * i);
        float d = map(p + n * s);
        ao -= max(0.0, s - d) / s * (0.20 / float(i));
    }
    return sat(ao);
}

// ---------------------------------------------------------------------------
// Studio Environment: Softboxes, Negative-Fill Flags & Ground Bench
// ---------------------------------------------------------------------------
vec3 getKeyDir(int lightMode, vec3 p) {
    if (lightMode == 2) return safeNorm(vec3(-3.6, 0.85, 0.95) - p * 0.16);
    if (lightMode == 3) return safeNorm(vec3(0.35, 1.50, -3.3) - p * 0.18);
    float sway = 0.08 * sin(uTime * 0.6);
    return safeNorm(vec3(-2.5 + sway, 3.45, 2.2) - p * 0.20);
}

vec3 studioSky(vec3 d, vec3 p, float rough, int lightMode) {
    vec3 base = mix(vec3(0.038, 0.044, 0.054), vec3(0.23, 0.27, 0.32), smoothstep(-0.22, 0.82, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.15, a.y);
    float blur = 0.052 + rough * 0.86;

    // Overhead key softbox, tall cool side strip & negative-fill black flag
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.54) - 0.62, abs(uv.y + 0.26) - 0.80));
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.30) - 0.16, abs(uv.y - 0.20) - 1.52));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.52) - 0.28, abs(uv.x) - 1.72));
    float above = smoothstep(0.04, 0.23, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float rimWindow = exp(-sq((az - 2.38) / (0.16 + rough * 0.52)))
                    * smoothstep(-0.18, 0.06, a.y) * (1.0 - smoothstep(0.48, 0.82, a.y));

    if (lightMode == 1) {
        vec3 g = vec3(dot(base, vec3(0.333))) * 0.72;
        g = g * (1.0 - 0.86 * negFlag * above) + above * (1.22 * keyPanel + 0.80 * sideStrip) + 0.62 * rimWindow;
        return g;
    }
    if (lightMode == 2) {
        float rake = exp(-sq((az + 1.92) / (0.13 + rough * 0.42)))
                   * smoothstep(-0.08, 0.08, a.y) * (1.0 - smoothstep(0.24, 0.48, a.y));
        return base * 0.40 + vec3(2.85, 2.58, 2.24) * rake + above * vec3(0.45, 0.54, 0.65) * sideStrip;
    }
    if (lightMode == 3) {
        float backBox = exp(-sq((az + 1.57) / (0.30 + rough * 0.50)))
                      * smoothstep(-0.05, 0.16, a.y) * (1.0 - smoothstep(0.58, 0.90, a.y));
        return base * 0.36 + vec3(3.05, 2.78, 2.40) * backBox + above * vec3(0.42, 0.48, 0.58) * keyPanel;
    }

    vec3 col = base * 0.78 * (1.0 - 0.88 * negFlag * above);
    col += above * (vec3(1.75, 1.66, 1.52) * keyPanel + vec3(1.06, 1.30, 1.60) * sideStrip);
    col += vec3(1.08, 0.95, 0.80) * rimWindow;
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0012, pow(clamp(rough, 0.04, 0.98), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    return min(7.0, d * ndl / (4.0 * (ndl + 0.14) * (ndv + 0.14)));
}

// Grounded contact shadow on the y = 0 studio bench
float groundShadow(vec3 p, vec3 lightDir) {
    vec2 shift = -lightDir.xz / max(lightDir.y, 0.28);
    // Tight contact under the trimmed stoneware foot ring (r ~ 0.53)
    float dFoot = length(p.xz) - 0.53;
    float tight = smoothstep(-0.04, 0.11, dFoot);
    // Projected shadow of the wider swelling belly (r ~ 0.82 at y ~ 0.65)
    float dBelly = length(p.xz - shift * 0.52) - 0.80;
    float soft = smoothstep(-0.20, 0.48, dBelly);
    return 0.14 + 0.44 * tight + 0.42 * soft;
}

vec3 benchColor(vec3 p, vec3 lightDir, int lightMode) {
    float grain = hash13(p * 215.0) - 0.5;
    vec3 base = (lightMode == 1) ? vec3(0.165) : vec3(0.155, 0.162, 0.172);
    base *= (1.0 + 0.020 * grain);
    float sh = groundShadow(p, lightDir);
    float pool = 0.44 + 0.56 * exp(-0.14 * dot(p.xz - vec2(-0.30, 0.45), p.xz - vec2(-0.30, 0.45)));
    if (lightMode == 2) pool *= 0.76;
    if (lightMode == 3) pool *= 0.70;
    vec3 col = base * (0.22 + 0.78 * sh) * pool;
    if (lightMode == 1) col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    return col;
}

// ---------------------------------------------------------------------------
// Tier 3 & Tier 4: Vitreous Wood-Ash Glaze & Raw Iron-Speckled Stoneware Shading
// ---------------------------------------------------------------------------
vec3 shadeSpecimen(vec3 p, vec3 n, vec3 rd, float fw) {
    int lightMode = uLightMode;
    float theta = atan(p.z, p.x + 1e-6);
    vec2 cylUV = vec2(theta * 0.78, p.y);

    // Separate clay vs glaze SDFs at the hit point
    float dClay = mapClay(p);
    float dGlaze = mapGlaze(p);

    // Smooth glaze coverage mask (0 = raw stoneware clay, 1 = vitreous ash glaze)
    float edgeW = clamp(fw * 0.8, 0.0012, 0.0055);
    float glazeMask = smoothstep(-edgeW, edgeW, dClay - dGlaze);

    // Physical radial thickness of pooled glaze above the underlying clay wall
    // (drives Beer-Lambert olive-amber optical depth!)
    float glazeDepth = max(0.0, dClay - dGlaze);
    // Boost perceived optical path depth inside bulbous teardrop bellies & rim trough
    float optDepth = glazeDepth + 0.006 * glazeMask;

    // Glassy meniscus halo: narrow flux-reaction band on the raw clay hugging every bead
    float distFromGlaze = max(0.0, dGlaze);
    float meniscusHalo = (1.0 - glazeMask) * exp(-sq(distFromGlaze / 0.026));
    float tightMeniscus = (1.0 - glazeMask) * exp(-sq(distFromGlaze / 0.009));

    // fwidth-filtered micro-detail visibility weights (Nyquist safe)
    float microVis1 = 1.0 - smoothstep(0.006, 0.022, fw);
    float microVis2 = 1.0 - smoothstep(0.003, 0.012, fw);

    // 1. Raw stoneware micro-texture: coarse grog sand, turning striations & iron speckles
    float clayMask = 1.0 - glazeMask;
    float grogCoarse = (fbm2(cylUV * 34.0 + vec2(3.1, 1.7)) - 0.5) * microVis1;
    float grogFine = (vnoise(cylUV * 125.0) - 0.5) * microVis2;
    float turnLines = sin(p.y * 235.0 + 3.0 * fbm2(cylUV * 8.0)) * 0.5 * microVis2;

    // Melted iron-oxide speckles (two scales: primary dark nodules + fine iron dust)
    vec3 ironVor1 = voronoiEdge(cylUV * 19.5 + 0.18 * vnoise(cylUV * 6.0));
    float ironDot1 = smoothstep(0.24, 0.05, ironVor1.x) * smoothstep(0.52, 0.88, ironVor1.z);
    float ironBleed1 = smoothstep(0.46, 0.14, ironVor1.x) * smoothstep(0.55, 0.90, ironVor1.z);

    vec3 ironVor2 = voronoiEdge(cylUV * 44.0 + 0.15 * vnoise(cylUV * 12.0));
    float ironDot2 = smoothstep(0.22, 0.05, ironVor2.x) * smoothstep(0.58, 0.92, ironVor2.z) * microVis2;

    float ironSpeck = sat(ironDot1 + ironDot2 * 0.85);
    float ironHalo = sat(ironBleed1 * 0.65);

    // 2. Vitreous wood-ash glaze micro-texture: fine crazing/crackle + flow streaks + micro-bubbles
    vec3 crazeVor = voronoiEdge(cylUV * 14.5 + 0.25 * fbm2(cylUV * 5.0));
    float crazeLine = (1.0 - smoothstep(0.0, 0.055, crazeVor.y)) * smoothstep(0.010, 0.032, optDepth) * glazeMask * microVis1;
    float ashFlow = fbm2(vec2(cylUV.x * 18.0 + 0.4 * sin(cylUV.y * 7.0), cylUV.y * 4.2));
    vec3 bubVor = voronoiEdge(cylUV * 56.0);
    float pinhole = smoothstep(0.16, 0.04, bubVor.x) * smoothstep(0.84, 0.98, bubVor.z) * glazeMask * microVis2;

    // -----------------------------------------------------------------------
    // Analytic Tangent-Frame Micro-Normal Perturbation
    // -----------------------------------------------------------------------
    vec3 upRef = abs(n.y) < 0.95 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 tang = safeNorm(cross(upRef, n));
    vec3 bitang = cross(n, tang);

    float eps = max(0.0020, fw * 0.45);
    vec2 uvT = cylUV + vec2(0.0032, 0.0);
    vec2 uvB = cylUV + vec2(0.0, 0.0032);

    float h0 = clayMask * (0.0042 * grogCoarse + 0.0022 * grogFine + 0.0012 * turnLines - 0.0020 * ironDot1)
             + glazeMask * (-0.0016 * crazeLine - 0.0024 * pinhole + 0.0008 * ashFlow * microVis1);
    float ht = clayMask * (0.0042 * (fbm2(uvT * 34.0 + vec2(3.1, 1.7)) - 0.5) * microVis1
                         + 0.0022 * (vnoise(uvT * 125.0) - 0.5) * microVis2)
             + glazeMask * (-0.0016 * (1.0 - smoothstep(0.0, 0.055, voronoiEdge(uvT * 14.5 + 0.25 * fbm2(uvT * 5.0)).y)) * smoothstep(0.010, 0.032, optDepth) * microVis1);
    float hb = clayMask * (0.0042 * (fbm2(uvB * 34.0 + vec2(3.1, 1.7)) - 0.5) * microVis1
                         + 0.0022 * (vnoise(uvB * 125.0) - 0.5) * microVis2
                         + 0.0012 * sin((p.y + 0.0032) * 235.0 + 3.0 * fbm2(uvB * 8.0)) * 0.5 * microVis2)
             + glazeMask * (-0.0016 * (1.0 - smoothstep(0.0, 0.055, voronoiEdge(uvB * 14.5 + 0.25 * fbm2(uvB * 5.0)).y)) * smoothstep(0.010, 0.032, optDepth) * microVis1);

    float bumpGain = mix(0.55, 0.26, glazeMask);
    vec3 nMicro = safeNorm(n - tang * ((ht - h0) / 0.0032) * bumpGain - bitang * ((hb - h0) / 0.0032) * bumpGain);

    // -----------------------------------------------------------------------
    // Ceramic Albedo: Raw Toasted Stoneware + Kiln-Blush vs Beer-Lambert Ash Glaze
    // -----------------------------------------------------------------------
    float clayVar = fbm2(cylUV * 3.8 + vec2(1.2, -2.4));
    // Raw toasted stoneware base (warm buff-oatmeal to toasted sienna)
    vec3 rawClay = mix(vec3(0.45, 0.33, 0.24), vec3(0.57, 0.43, 0.31), clayVar);
    rawClay *= (1.0 + 0.08 * grogCoarse + 0.06 * grogFine);

    // Kiln-blush orange flashing (wood-fired flame path across the front-left shoulder
    // and softly warming the raw clay around the glaze drip margins)
    float flameAngle = 0.5 + 0.5 * cos(theta - 1.78);
    float flameNoise = fbm2(cylUV * 2.6 + vec2(-1.4, 2.2));
    float kilnBlush = smoothstep(0.32, 0.85, flameAngle * 0.72 + flameNoise * 0.48)
                    * smoothstep(0.12, 0.92, p.y);
    // Extra warm flashing halo around glaze edges
    kilnBlush = sat(kilnBlush + 0.38 * exp(-sq(distFromGlaze / 0.085)) * clayMask);
    vec3 blushCol = vec3(0.73, 0.34, 0.15);
    rawClay = mix(rawClay, blushCol, kilnBlush * 0.58);

    // Wood-ash reduction toasting on the leeward/lower side
    float toastedDark = smoothstep(0.55, 0.95, (1.0 - flameAngle) * 0.65 + (1.0 - smoothstep(0.0, 0.42, p.y)) * 0.45);
    rawClay = mix(rawClay, vec3(0.26, 0.19, 0.14), toastedDark * 0.42);

    // Iron-oxide speckles with warm rusty bleed haloes
    rawClay = mix(rawClay, vec3(0.38, 0.19, 0.10), ironHalo * 0.45);
    rawClay = mix(rawClay, vec3(0.075, 0.055, 0.045), ironSpeck * 0.90);

    // Glassy meniscus flux-reaction halo hugging every glaze edge & teardrop
    vec3 meniscusCol = mix(rawClay * 0.52, vec3(0.36, 0.21, 0.09), 0.55);
    rawClay = mix(rawClay, meniscusCol, meniscusHalo * 0.78);

    // Vitreous Olive-Amber Wood-Ash Glaze via Beer-Lambert Optical Depth:
    // Thin glaze edges transmit warm golden-amber over the toasted clay;
    // Thick pooled glaze in the rim and bulbous teardrop bellies deepens to rich olive-moss!
    vec3 clayUnderGlaze = mix(rawClay, vec3(0.54, 0.34, 0.16), 0.45);
    vec3 beerSigma = vec3(44.0, 22.0, 68.0);
    vec3 beerTrans = exp(-beerSigma * optDepth * 1.35);
    // Internal scattered olive-amber mineral body color (increases with pool thickness)
    vec3 ashMineral = mix(vec3(0.32, 0.27, 0.11), vec3(0.14, 0.19, 0.085), smoothstep(0.010, 0.042, optDepth));
    // Subtle pale silica-ash flow streaks (natural pine-ash shizen-yu veining)
    float milkyStreak = smoothstep(0.52, 0.84, ashFlow) * smoothstep(0.008, 0.034, optDepth);
    ashMineral = mix(ashMineral, vec3(0.46, 0.47, 0.32), milkyStreak * 0.38);

    vec3 glazeCol = clayUnderGlaze * beerTrans + ashMineral * (1.0 - beerTrans * 0.75);
    // Subtle dark tea-stained hairline crazing inside thick pools
    glazeCol = mix(glazeCol, glazeCol * 0.52, crazeLine * 0.65);

    // Darken deep hollow interior shadow of the jar
    float rCur = length(p.xz);
    float rOutCur = jarOuterRadius(clamp(p.y, 0.0, JAR_H), theta);
    float insideMask = smoothstep(rOutCur - WALL_THICK * 0.75, rOutCur - WALL_THICK * 1.05, rCur) * smoothstep(1.30, 1.02, p.y);
    vec3 albedo = mix(rawClay, glazeCol, glazeMask);
    albedo *= mix(1.0, 0.34, insideMask);

    // -----------------------------------------------------------------------
    // Roughness, Clearcoat & Translucent Subsurface Parameters
    // -----------------------------------------------------------------------
    // Raw clay is dry & matte (0.86), iron specks slightly smoother (0.42),
    // glassy meniscus halo is semi-glossy (0.20), vitreous ash glaze is glass-smooth (0.065)
    float clayRough = mix(0.87, 0.44, ironSpeck * 0.75);
    clayRough = mix(clayRough, 0.20, tightMeniscus * 0.85);
    float glazeRough = clamp(0.062 + 0.035 * milkyStreak + 0.08 * crazeLine, 0.045, 0.22);
    float rough = mix(clayRough, glazeRough, glazeMask);

    float coatWeight = mix(0.02 + 0.42 * tightMeniscus, 0.95, glazeMask);
    float coatRough = mix(0.24, 0.055, glazeMask);

    // -----------------------------------------------------------------------
    // Lighting Modes
    // -----------------------------------------------------------------------
    vec3 keyDir = getKeyDir(lightMode, p);
    vec3 fillDir = safeNorm(vec3(2.8, 1.75, -0.75) - p * 0.16);
    vec3 keyCol, fillCol;

    if (lightMode == 1) {
        keyCol = vec3(1.08);
        fillCol = vec3(0.26);
        albedo = vec3(mix(0.44, 0.28, glazeMask)) * (1.0 - 0.24 * ironSpeck * clayMask - 0.18 * crazeLine);
        rough = mix(0.76, 0.10, glazeMask);
        coatWeight = mix(0.02, 0.78, glazeMask);
    } else if (lightMode == 2) {
        keyCol = vec3(2.05, 1.86, 1.60);
        fillCol = vec3(0.26, 0.32, 0.42);
    } else if (lightMode == 3) {
        fillDir = safeNorm(vec3(-2.1, 1.85, 2.2) - p * 0.16);
        keyCol = vec3(2.05, 1.84, 1.56);
        fillCol = vec3(0.24, 0.28, 0.36);
    } else {
        keyCol = vec3(1.26, 1.19, 1.09);
        fillCol = vec3(0.24, 0.30, 0.39);
    }

    float sh = calcShadow(p + n * 0.0045, keyDir);
    float ao = calcAO(p, n);
    vec3 v = -rd;

    float ndl = dot(nMicro, keyDir);
    float ndlDiff = max(ndl, 0.0);
    float ndlFill = max(dot(nMicro, fillDir), 0.0);

    // Diffuse + subtle hemisphere bounce
    vec3 amb = (lightMode == 1)
        ? vec3(0.10 + 0.08 * max(nMicro.y, 0.0))
        : mix(vec3(0.052, 0.048, 0.054), vec3(0.14, 0.15, 0.17), 0.5 + 0.5 * nMicro.y);
    vec3 diffuse = albedo * (amb + keyCol * ndlDiff * sh + fillCol * ndlFill * 0.62);

    // Warm internal amber-olive light transmission strictly at grazing/thin vitreous glaze edges
    float cosI = sat(dot(nMicro, v));
    vec3 glazeGlow = vec3(0.0);
    if (glazeMask > 0.01 && lightMode != 1) {
        float rimGraze = pow(max(1.0 - cosI, 1e-5), 2.8);
        float beadEdge = smoothstep(0.008, 0.036, optDepth);
        vec3 amberGlowCol = mix(vec3(0.76, 0.44, 0.12), vec3(0.38, 0.46, 0.14), beadEdge);
        if (lightMode == 3) {
            // Backlit mode: opaque stoneware body stays in dramatic shadow;
            // only grazing silhouette rims & protruding glassy drip edges catch warm amber glow
            float rimLight = rimGraze * smoothstep(-0.25, 0.55, dot(n, keyDir) + 0.35);
            glazeGlow = amberGlowCol * glazeMask * (0.42 * rimLight * (0.45 + 0.55 * beadEdge)) * keyCol;
        } else {
            float wrap = sat((ndl + 0.38) / 1.38);
            glazeGlow = amberGlowCol * glazeMask * (0.11 * wrap * (0.25 + 0.75 * sh) + 0.18 * rimGraze * beadEdge * sh) * keyCol;
        }
    }

    // Specular + Dual-Lobe Vitreous Clearcoat Studio Reflections
    float fresnel = mix(0.025, 0.048, glazeMask) + (1.0 - mix(0.025, 0.048, glazeMask)) * pow(max(1.0 - cosI, 1e-5), 5.0);
    vec3 reflDir = reflect(rd, nMicro);
    vec3 envBase = studioSky(reflDir, p, rough, lightMode);
    vec3 envCoat = studioSky(reflDir, p, coatRough, lightMode);

    float specBase = ggxSpec(nMicro, v, keyDir, rough) * sh;
    float specFill = ggxSpec(nMicro, v, fillDir, rough);
    float specCoat = ggxSpec(nMicro, v, keyDir, coatRough) * sh;
    float specCoatFill = ggxSpec(nMicro, v, fillDir, coatRough);

    // Base dielectric specular (very restrained on dry clay, rich on glaze)
    float baseSpecScale = mix(0.18, 0.68, glazeMask);
    vec3 spec = fresnel * baseSpecScale * (envBase * (0.28 + 0.72 * sh) + keyCol * specBase * 0.72 + fillCol * specFill * 0.42);

    // Crisp vitreous glaze & glassy meniscus clearcoat reflection of studio softboxes
    float coatFres = 0.045 + 0.955 * pow(max(1.0 - cosI, 1e-5), 5.0);
    spec += coatWeight * coatFres * (envCoat * (0.38 + 0.62 * sh) * 0.92 + keyCol * specCoat * 1.15 + fillCol * specCoatFill * 0.55);

    vec3 col = max(vec3(0.0), ao * (diffuse + glazeGlow) + mix(ao, 1.0, 0.45 * glazeMask) * spec);
    if (lightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return col;
}

// ---------------------------------------------------------------------------
// Camera & ACES Filmic Tone Mapping
// ---------------------------------------------------------------------------
vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

vec3 renderSample(vec2 offset) {
    float orbit = 0.04 * sin(uTime * 0.5);
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the hero bulbous olive-amber teardrop bead,
        // glassy meniscus halo, kiln-blush flashing & iron-speckled raw stoneware
        eye = vec3(0.28 + orbit * 0.35, 0.68, 1.82);
        at = vec3(0.06, 0.58, 0.78);
        focal = 3.25;
    } else {
        // Hero 3/4 stoneware studio framing showing rim pooling, cascading
        // teardrops, curved shoulder & grounded trimmed foot on bench
        eye = vec3(0.32 + orbit, 1.42, 2.74);
        at = vec3(0.0, 0.66, 0.04);
        focal = 2.65;
    }

    vec3 fwd = safeNorm(at - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float groundT = rd.y < -0.002 ? min(FAR, -eye.y / rd.y) : FAR;
    float t = trace(eye, rd, groundT);

    float hitT = (t > 0.0) ? t : min(groundT, FAR);
    vec3 pHit = eye + rd * hitT;
    float pxEst = hitT * (2.0 / (focal * minRes));
    float fw = clamp(length(fwidth(pHit)), pxEst * 0.65, pxEst * 4.5);

    vec3 keyDir = getKeyDir(uLightMode, vec3(0.0, 0.6, 0.0));

    if (t < 0.0) {
        if (groundT >= FAR) {
            vec3 sky = studioSky(rd, eye, 0.50, uLightMode) * 0.34;
            vec3 bg = benchColor(vec3(0.0, 0.0, -9.0), keyDir, uLightMode) * 0.66;
            return mix(bg, sky, smoothstep(-0.02, 0.38, rd.y));
        }
        return benchColor(pHit, keyDir, uLightMode);
    }

    vec3 n = calcNormal(pHit);
    return shadeSpecimen(pHit, n, rd, fw);
}

void main() {
    // 2x rotated-grid supersampling
    vec3 c0 = renderSample(vec2(-0.24, 0.18));
    vec3 c1 = renderSample(vec2(0.24, -0.18));
    vec3 lin = 0.5 * (c0 + c1);
    vec3 mapped = acesToneMap(lin * 0.96);
    vec3 srgb = pow(max(mapped, vec3(1e-6)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
