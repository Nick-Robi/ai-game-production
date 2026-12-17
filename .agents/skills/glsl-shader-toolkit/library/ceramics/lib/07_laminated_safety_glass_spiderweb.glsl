#version 300 es
// Laminated safety glass spiderweb: 3D thick architectural glass-PVB-glass
// sandwich pane with exposed green-tinted beveled edges resting angled on a
// studio bench; an impact crater spawns 3D depth-extruded radial and concentric
// fracture planes with razor-sharp total-internal-reflection silver flashes
// while the PVB interlayer holds the shards intact.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;
out vec4 fragColor;

const float PI  = 3.14159265;
const float TAU = 6.28318530;
const float FAR = 18.0;

// Glass pane dimensions in local coordinates
const vec2  PANE_HALF = vec2(0.68, 0.50);
const float PANE_HZ   = 0.048;   // total half-thickness (glass-PVB-glass)
const float PVB_HZ    = 0.0065;  // central PVB interlayer half-thickness
const float PANE_BEV  = 0.0095;  // 45-deg edge bevel width
const vec2  IMPACT_XY = vec2(-0.10, 0.05);

// Pane studio pose (resting angled on y = 0 studio bench)
const float PANE_TILT = 0.60;    // ~34.4 deg from horizontal
const float PANE_YAW  = -0.15;   // subtle 3/4 turn to reveal exposed green edge

// -----------------------------------------------------------------------------
// Math & NaN-safe helpers
// -----------------------------------------------------------------------------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }

vec3 safeNorm(vec3 v) {
    float l2 = dot(v, v);
    return l2 > 1e-12 ? v * inversesqrt(l2) : vec3(0.0, 1.0, 0.0);
}

float safePow(float x, float e) {
    return pow(max(x, 1e-6), e);
}

float safeAtan(float y, float x) {
    return (abs(x) + abs(y) > 1e-6) ? atan(y, x) : 0.0;
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

vec2 hash22(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.xx + q.yz) * q.zy);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdBox3(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// -----------------------------------------------------------------------------
// World <-> Local Glass Pane Coordinate Transform
// -----------------------------------------------------------------------------
vec3 paneOrigin() {
    float cy = PANE_HALF.y * sin(PANE_TILT) + PANE_HZ * cos(PANE_TILT) + 0.002;
    return vec3(0.0, cy, 0.04);
}

vec3 worldToPane(vec3 p) {
    vec3 d = p - paneOrigin();
    d.xz = rot2(-PANE_YAW) * d.xz;
    float ct = cos(PANE_TILT), st = sin(PANE_TILT);
    return vec3(d.x, d.y * st - d.z * ct, d.y * ct + d.z * st);
}

vec3 dirWorldToPane(vec3 d) {
    d.xz = rot2(-PANE_YAW) * d.xz;
    float ct = cos(PANE_TILT), st = sin(PANE_TILT);
    return vec3(d.x, d.y * st - d.z * ct, d.y * ct + d.z * st);
}

vec3 dirPaneToWorld(vec3 v) {
    float ct = cos(PANE_TILT), st = sin(PANE_TILT);
    vec3 w = vec3(v.x, v.y * st + v.z * ct, -v.y * ct + v.z * st);
    w.xz = rot2(PANE_YAW) * w.xz;
    return w;
}

// -----------------------------------------------------------------------------
// 3D Fracture Field (Radial + Concentric Spiderweb + Crushed Core Voronoi)
// -----------------------------------------------------------------------------
float fractureSeverity() {
    return sat(uOpen);
}

float fractureMaxRadius(float sev) {
    return mix(0.45, 0.96, sev);
}

float voronoiEdge2(vec2 x) {
    vec2 n = floor(x);
    vec2 f = x - n;
    vec2 mr = vec2(0.0);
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
            }
        }
    }
    float me = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + o - f;
            vec2 dr = r - mr;
            float dr2 = dot(dr, dr);
            if (dr2 > 1e-5) {
                float e = 0.5 * (dot(r, r) - md) * inversesqrt(dr2);
                me = min(me, e);
            }
        }
    }
    return me;
}

// Returns vec4(distToCrack, shardID, crackTiltSign, radialWeight)
vec4 evalCrackField(vec3 q) {
    float sev = fractureSeverity();
    float maxR = fractureMaxRadius(sev);
    bool isBackPly = (q.z < -PVB_HZ);
    bool inPVB = (abs(q.z) <= PVB_HZ);

    if (inPVB) {
        return vec4(1.0, 0.0, 0.0, 0.0);
    }

    float plyZ = isBackPly ? (-PVB_HZ - q.z) : (PANE_HZ - q.z);
    vec2 dp = q.xy - IMPACT_XY;
    float r0 = length(dp);
    float ang0 = safeAtan(dp.y, dp.x);

    float wander = 0.085 * sin(r0 * 11.0 + ang0 * 3.0) + 0.045 * cos(r0 * 21.0 - ang0 * 5.0);
    float angW = ang0 + wander * smoothstep(0.03, 0.25, r0);

    // 1. Primary radial cracks
    float nRad1 = isBackPly ? 9.0 : 15.0;
    float s1 = (angW + PI) / TAU * nRad1;
    float id1 = floor(s1);
    float jitter1 = (hash11(id1 * 17.3 + (isBackPly ? 41.0 : 3.0)) - 0.5) * 0.42;
    float tilt1 = (hash11(id1 * 29.1 + 7.4) - 0.5) * 0.34;
    float f1 = fract(s1 + 0.5 + jitter1) - 0.5;
    float dRad1 = abs(f1 * (TAU / nRad1) * max(r0, 0.015) + plyZ * tilt1);

    float reach1 = maxR * (0.72 + 0.36 * hash11(id1 * 13.7 + 1.9));
    if (isBackPly) reach1 *= 0.68;
    float rad1Mask = smoothstep(reach1 + 0.03, reach1 - 0.04, r0);
    dRad1 = mix(1.0, dRad1, rad1Mask);

    // 2. Secondary branching radial cracks (front ply)
    float dRad2 = 1.0;
    float tilt2 = 0.0;
    if (!isBackPly) {
        float nRad2 = 30.0;
        float s2 = (angW + PI + 0.13) / TAU * nRad2;
        float id2 = floor(s2);
        float jitter2 = (hash11(id2 * 23.7 + 19.1) - 0.5) * 0.38;
        tilt2 = (hash11(id2 * 37.3 + 5.2) - 0.5) * 0.40;
        float f2 = fract(s2 + 0.5 + jitter2) - 0.5;
        float raw2 = abs(f2 * (TAU / nRad2) * max(r0, 0.02) + plyZ * tilt2);
        float reach2 = maxR * (0.55 + 0.40 * hash11(id2 * 11.3 + 9.7)) * mix(0.82, 1.05, sev);
        float m2 = smoothstep(0.065, 0.11, r0) * smoothstep(reach2 + 0.02, reach2 - 0.03, r0);
        dRad2 = mix(1.0, raw2, m2);
    }

    float dRad = min(dRad1, dRad2);
    float tiltSel = (dRad1 < dRad2) ? tilt1 : tilt2;

    // 3. Concentric spiderweb rings (log-spaced, stepped per radial wedge)
    float wedgeID = floor((angW + PI) / TAU * nRad1);
    float wedgePhase = hash11(wedgeID * 31.7 + (isBackPly ? 73.0 : 11.0)) * 0.78;
    float ringFreq = isBackPly ? 2.4 : mix(3.4, 4.7, sev);
    float logR = log(max(r0, 0.012) + 0.042) * ringFreq + wedgePhase;
    float ringID = floor(logR);
    float ringF = fract(logR) - 0.5;
    float drPerLog = (r0 + 0.042) / ringFreq;
    float ringTilt = (hash11(ringID * 19.3 + wedgeID * 7.1) - 0.5) * 0.44;
    float dRing = abs(ringF * drPerLog + plyZ * ringTilt);

    float ringReach = maxR * (isBackPly ? 0.54 : mix(0.80, 0.96, sev));
    float ringExist = step(0.18, hash11(ringID * 13.1 + wedgeID * 23.9));
    float ringMask = smoothstep(0.032, 0.058, r0) * smoothstep(ringReach + 0.02, ringReach - 0.04, r0) * ringExist;
    dRing = mix(1.0, dRing, ringMask);

    // 4. Crushed Voronoi mosaic around the impact crater (front ply)
    float dVor = 1.0;
    float coreR = mix(0.095, 0.145, sev);
    if (!isBackPly && r0 < coreR + 0.03) {
        float vorScale = 24.0;
        vec2 vPos = (dp + vec2(plyZ * 0.18, -plyZ * 0.14)) * vorScale;
        float ve = voronoiEdge2(vPos) / vorScale;
        float coreMask = smoothstep(coreR + 0.015, coreR * 0.55, r0);
        dVor = mix(1.0, ve, coreMask);
    }

    float dMin = min(min(dRad, dRing), dVor);
    float isRadial = (dRad <= dRing && dRad <= dVor) ? 1.0 : 0.0;
    float shardID = hash21(vec2(wedgeID, ringID));
    float chosenTilt = (dRad < dRing) ? tiltSel : ringTilt;

    return vec4(dMin, shardID, chosenTilt, isRadial);
}

// -----------------------------------------------------------------------------
// 3D Geometry SDF (Glass Pane + Studio Easel Cleats)
// -----------------------------------------------------------------------------
float sdGlassPane(vec3 p) {
    vec3 q = worldToPane(p);

    float dXY = sdRoundBox2(q.xy, PANE_HALF, 0.024);
    float dZ  = abs(q.z) - PANE_HZ;
    float dBev = (dXY + dZ + PANE_BEV) * 0.70710678;
    float dSlab = max(max(dXY, dZ), dBev);

    // Subtle micro-seam recess along the exposed perimeter edge for the PVB interlayer
    if (dXY > -0.025) {
        float pvbGroove = exp(-sq(q.z / PVB_HZ) * 2.2) * smoothstep(-0.012, 0.002, dXY);
        dSlab += 0.0014 * pvbGroove;
    }

    // Impact crater & subtle shard displacement on the front glass face
    if (q.z > 0.0 && dXY < 0.02) {
        vec2 dp = q.xy - IMPACT_XY;
        float r = length(dp);
        float sev = fractureSeverity();
        float craterR = mix(0.048, 0.068, sev);
        if (r < craterR * 2.5) {
            float cone = exp(-sq(r / craterR) * 2.4);
            float chip = 0.0016 * sin(safeAtan(dp.y, dp.x) * 11.0 + r * 95.0) * smoothstep(craterR * 1.6, 0.0, r);
            float craterDepth = mix(0.0085, 0.0135, sev) * cone + chip;
            dSlab += craterDepth * smoothstep(0.01, PANE_HZ - 0.005, q.z);
        }

        if (r < fractureMaxRadius(sev) + 0.04 && q.z > PANE_HZ - 0.018) {
            vec4 cf = evalCrackField(vec3(q.xy, PANE_HZ - 0.002));
            float groove = (1.0 - smoothstep(0.0, 0.0026, cf.x)) * 0.0013;
            float shardLift = (cf.y - 0.5) * 0.0010 * smoothstep(fractureMaxRadius(sev), 0.05, r);
            dSlab += (groove + shardLift) * smoothstep(PANE_HZ - 0.016, PANE_HZ, q.z);
        }
    }

    return dSlab;
}

float sdEaselCleats(vec3 p) {
    vec3 pc = p;
    pc.xz -= vec2(0.0, 0.04);
    pc.xz = rot2(-PANE_YAW) * pc.xz;

    vec3 q = pc;
    q.x = abs(q.x) - 0.38;
    float dFoot = sdBox3(q - vec3(0.0, 0.085, -0.22), vec3(0.042, 0.085, 0.075)) - 0.006;
    float dLip  = sdBox3(q - vec3(0.0, 0.016, 0.43),  vec3(0.045, 0.016, 0.022)) - 0.004;
    return min(dFoot, dLip);
}

// Distance-only map(p)
float map(vec3 p) {
    return min(sdGlassPane(p), sdEaselCleats(p));
}

// -----------------------------------------------------------------------------
// Raymarching & Normals
// -----------------------------------------------------------------------------
float traceScene(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 165; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00035) return t;
        t += max(0.00030, d * 0.72);
        if (t > maxT) break;
    }
    return -1.0;
}

vec3 calcNormalGlass(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * sdGlassPane(p + e.xyy) +
        e.yyx * sdGlassPane(p + e.yyx) +
        e.yxy * sdGlassPane(p + e.yxy) +
        e.xxx * sdGlassPane(p + e.xxx)
    );
}

vec3 calcNormalCleat(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * sdEaselCleats(p + e.xyy) +
        e.yyx * sdEaselCleats(p + e.yyx) +
        e.yxy * sdEaselCleats(p + e.yxy) +
        e.xxx * sdEaselCleats(p + e.xxx)
    );
}

// -----------------------------------------------------------------------------
// Studio Lighting & Procedural Softbox Sky (dark negative-fill + crisp strips)
// -----------------------------------------------------------------------------
void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-1.8, 3.2, 2.2) - p * 0.20);
        keyCol  = vec3(1.02);
        fillDir = safeNorm(vec3(2.6, 1.9, 0.9) - p * 0.18);
        fillCol = vec3(0.34);
        rimDir  = safeNorm(vec3(0.5, 1.9, -2.8) - p * 0.18);
        rimCol  = vec3(0.42);
    } else if (uLightMode == 2) {
        keyDir  = safeNorm(vec3(-3.6, 0.85, 1.15) - p * 0.18);
        keyCol  = vec3(1.38, 1.30, 1.18);
        fillDir = safeNorm(vec3(2.4, 1.5, 1.4) - p * 0.18);
        fillCol = vec3(0.18, 0.23, 0.30);
        rimDir  = safeNorm(vec3(1.4, 1.2, -2.5) - p * 0.18);
        rimCol  = vec3(0.38, 0.42, 0.48);
    } else if (uLightMode == 3) {
        keyDir  = safeNorm(vec3(0.2, 1.35, -3.2) - p * 0.18);
        keyCol  = vec3(1.42, 1.32, 1.18);
        fillDir = safeNorm(vec3(-2.1, 2.2, 2.0) - p * 0.18);
        fillCol = vec3(0.20, 0.25, 0.32);
        rimDir  = safeNorm(vec3(2.5, 1.2, -1.6) - p * 0.18);
        rimCol  = vec3(0.75, 0.72, 0.66);
    } else {
        keyDir  = safeNorm(vec3(-1.7, 3.1, 2.1) - p * 0.20);
        keyCol  = vec3(1.16, 1.12, 1.04);
        fillDir = safeNorm(vec3(2.8, 1.8, 0.7) - p * 0.18);
        fillCol = vec3(0.28, 0.35, 0.46);
        rimDir  = safeNorm(vec3(0.4, 2.0, -2.9) - p * 0.18);
        rimCol  = vec3(0.52, 0.55, 0.60);
    }
}

vec3 studioSky(vec3 d, vec3 p, float rough) {
    // Rich dark-field studio cyclorama so silver TIR crack flashes pop sharply
    vec3 c = mix(vec3(0.018, 0.022, 0.028), vec3(0.11, 0.13, 0.16), smoothstep(-0.20, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.05 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.040 + rough * 0.72;

    // Offset overhead key softbox (catches bevels & oblique TIR walls without washing out flat face)
    float keyPanel  = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.92) - 0.52, abs(uv.y - 0.42) - 0.62));
    // Cool right rim/fill strip softbox
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.38) - 0.18, abs(uv.y + 0.10) - 1.30));
    // Broad negative-fill black flag positioned right in the pane's primary reflection zone
    float negFlag   = 1.0 - smoothstep(-blur, blur, max(abs(uv.y + 0.55) - 0.85, abs(uv.x - 0.05) - 1.35));
    float above = smoothstep(0.03, 0.22, a.y);

    float az = safeAtan(a.z, a.x);
    float sideStrip = exp(-sq((az + 1.05) / (0.10 + rough * 0.45))) *
                      smoothstep(-0.35, 0.05, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));
    float rimStrip  = exp(-sq((az - 2.35) / (0.15 + rough * 0.48))) *
                      smoothstep(-0.25, 0.08, a.y) * (1.0 - smoothstep(0.50, 0.84, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(1.55) : vec3(1.65, 1.60, 1.50);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.10) : vec3(1.12, 1.32, 1.60);
    vec3 sideCol = (uLightMode == 1) ? vec3(1.25) : vec3(1.38, 1.42, 1.48);
    vec3 rimCol  = (uLightMode == 1) ? vec3(0.95) : vec3(1.08, 1.00, 0.88);

    c += sideCol * sideStrip + rimCol * rimStrip;
    c = c * (1.0 - 0.88 * negFlag * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        float backBox = exp(-sq((az + 1.57) / (0.34 + rough * 0.42))) * smoothstep(-0.18, 0.32, a.y);
        c = c * 0.38 + vec3(2.25, 2.15, 1.98) * backBox;
    }
    return c;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.015);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0025, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(4.5, a2 * ndl / max(denom * 4.0 * (ndl + 0.12) * (ndv + 0.12), 1e-5));
}

// -----------------------------------------------------------------------------
// Studio Bench Shading (Translucent Green Glass Shadow & Spiderweb Caustic)
// -----------------------------------------------------------------------------
vec3 benchBaseColor(vec3 p) {
    float g1 = vnoise2(p.xz * 75.0);
    float g2 = vnoise2(p.xz * 195.0 + vec2(4.2, 1.7));
    float grain = 0.55 * g1 + 0.45 * g2;
    vec3 base = (uLightMode == 1) ? vec3(0.18) : vec3(0.125, 0.132, 0.142);
    return base * (0.94 + 0.10 * grain);
}

vec3 shadeCleat(vec3 p, vec3 n, vec3 rd) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);
    vec3 v = -rd;
    vec3 base = (uLightMode == 1) ? vec3(0.06) : vec3(0.036, 0.040, 0.046);
    float ndl = max(dot(n, keyDir), 0.0);
    float ndf = max(dot(n, fillDir), 0.0);
    float ndv = sat(dot(n, v));
    float F = 0.04 + 0.96 * safePow(1.0 - ndv, 5.0);
    vec3 diff = base * (0.24 + keyCol * ndl + 0.45 * fillCol * ndf);
    vec3 spec = F * (studioSky(reflect(rd, n), p, 0.36) * 0.42 + keyCol * ggxSpec(n, v, keyDir, 0.32));
    return max(vec3(0.0), diff + spec);
}

vec3 benchGlassTransmission(vec3 fp, vec3 lightDir) {
    vec3 q0 = worldToPane(fp);
    vec3 qd = dirWorldToPane(lightDir);
    if (abs(qd.z) < 1e-4) return vec3(1.0);

    float tMid = -q0.z / qd.z;
    if (tMid < 0.0) return vec3(1.0);

    vec3 qHit = q0 + qd * tMid;
    float dXY = sdRoundBox2(qHit.xy, PANE_HALF, 0.024);

    float pen = 0.025 + 0.055 * tMid;
    float inPane = 1.0 - smoothstep(-pen, pen, dXY);
    if (inPane <= 0.001) return vec3(1.0);

    float edgeCaustic = exp(-sq((dXY + 0.008) / (0.014 + 0.018 * tMid))) * 0.85;

    vec4 cf = evalCrackField(vec3(qHit.xy, PANE_HZ * 0.5));
    float crackLine = 1.0 - smoothstep(0.001, 0.010 + 0.008 * tMid, cf.x);
    float rImp = length(qHit.xy - IMPACT_XY);
    float craterShadow = exp(-sq(rImp / mix(0.055, 0.085, fractureSeverity())));

    vec3 glassTint = (uLightMode == 1) ? vec3(0.82) : vec3(0.70, 0.90, 0.80);
    vec3 trans = glassTint * (1.0 - 0.55 * craterShadow - 0.38 * crackLine);
    float sideCaustic = smoothstep(0.016, 0.004, cf.x) * (1.0 - crackLine) * 0.36;
    trans += ((uLightMode == 1) ? vec3(1.0) : vec3(0.72, 1.08, 0.88)) * (edgeCaustic + sideCaustic);

    return mix(vec3(1.0), clamp(trans, 0.12, 1.55), inPane);
}

vec3 shadeBench(vec3 fp, vec3 rd, float floorT) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec3 glassTrans = benchGlassTransmission(fp, keyDir);

    float dPane = sdGlassPane(fp + vec3(0.0, 0.012, 0.0));
    float dCleat = sdEaselCleats(fp + vec3(0.0, 0.012, 0.0));
    float contactAO = smoothstep(-0.01, 0.18, min(dPane, dCleat));
    contactAO = mix(0.24, 1.0, contactAO);

    float cleatSh = 1.0;
    float tC = 0.01;
    for (int i = 0; i < 18; i++) {
        float dc = sdEaselCleats(fp + vec3(0.0, 0.004, 0.0) + keyDir * tC);
        if (dc < 0.001) { cleatSh = 0.12; break; }
        cleatSh = min(cleatSh, clamp(8.0 * dc / tC, 0.12, 1.0));
        tC += clamp(dc * 0.85, 0.015, 0.18);
        if (tC > 1.5) break;
    }

    float vig = 0.42 + 0.64 * exp(-0.16 * dot(fp.xz - vec2(-0.04, 0.06), fp.xz - vec2(-0.04, 0.06)));
    vec3 bCol = benchBaseColor(fp);

    vec3 lit = bCol * vig * (
        0.22 * contactAO +
        0.84 * max(keyDir.y, 0.0) * keyCol * glassTrans * cleatSh * (0.45 + 0.55 * contactAO) +
        0.24 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    float ndv = sat(-rd.y);
    float F = 0.02 + 0.14 * safePow(1.0 - ndv, 4.0);
    lit += F * studioSky(reflect(rd, vec3(0.0, 1.0, 0.0)), fp, 0.65) * 0.16 * cleatSh * contactAO * vig;

    float fog = smoothstep(3.8, 13.5, floorT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.09) : vec3(0.055, 0.062, 0.072);
    return mix(max(vec3(0.0), lit), bgCol, fog);
}

vec3 evalBackground(vec3 ro, vec3 rd) {
    float floorT = (rd.y < -0.001) ? min(FAR, -ro.y / rd.y) : FAR;
    float tC = 0.005;
    for (int i = 0; i < 36; i++) {
        float d = sdEaselCleats(ro + rd * tC);
        if (d < 0.0008) {
            vec3 pc = ro + rd * tC;
            return shadeCleat(pc, calcNormalCleat(pc, 0.0012), rd);
        }
        tC += max(0.002, d * 0.85);
        if (tC > min(floorT, 2.5)) break;
    }
    if (floorT < FAR) {
        return shadeBench(ro + rd * floorT, rd, floorT);
    }
    return studioSky(rd, ro, 0.25) * 0.30;
}

// -----------------------------------------------------------------------------
// 3D Crack Wall Normal & Newton's-Ring Iridescence
// -----------------------------------------------------------------------------
vec3 calcCrackNormalLocal(vec3 q) {
    const vec2 e = vec2(0.0008, 0.0);
    float gx = evalCrackField(q + e.xyy).x - evalCrackField(q - e.xyy).x;
    float gy = evalCrackField(q + e.yxy).x - evalCrackField(q - e.yxy).x;
    float gz = evalCrackField(q + e.yyx).x - evalCrackField(q - e.yyx).x;
    return safeNorm(vec3(gx, gy, gz));
}

vec3 crackGapIridescence(float gapNm, float cosT) {
    if (uLightMode == 1) return vec3(1.0);
    float opd = 2.0 * gapNm * cosT;
    vec3 ph = TAU * opd / vec3(635.0, 535.0, 455.0);
    return 0.78 + 0.22 * cos(ph);
}

// -----------------------------------------------------------------------------
// Physically Based Laminated Glass Shading with Adaptive-Stepped & Refined
// 3D Internal TIR Crack Walls (zero stair-step slicing artifacts)
// -----------------------------------------------------------------------------
vec3 shadeGlass(vec3 pHit, vec3 nHit, vec3 rd, float pxSize, float fwHint) {
    vec3 v = -rd;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(pHit, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    vec3 qHit = worldToPane(pHit);
    float dXY = sdRoundBox2(qHit.xy, PANE_HALF, 0.024);
    bool onEdge = (dXY > -PANE_BEV * 1.15) && (abs(qHit.z) < PANE_HZ - PANE_BEV * 0.65);
    bool onPVBEdge = onEdge && (abs(qHit.z) < PVB_HZ * 1.25);

    float aaScale = clamp(fwHint, pxSize * 0.5, pxSize * 3.5);
    float microFade = 1.0 - smoothstep(0.0010, 0.0070, aaScale);

    float edgeRough = onPVBEdge ? 0.28 : (onEdge ? 0.085 : 0.024);
    if (onEdge && !onPVBEdge) {
        float grind = sin(qHit.z * 920.0 + vnoise2(qHit.xy * 60.0) * 3.0) * 0.5 + 0.5;
        nHit = safeNorm(nHit + dirPaneToWorld(vec3(0.0, 0.0, (grind - 0.5) * 0.035 * microFade)));
    }

    float rImp = length(qHit.xy - IMPACT_XY);
    float sev = fractureSeverity();
    float craterCore = exp(-sq(rImp / mix(0.036, 0.052, sev))) * smoothstep(0.0, PANE_HZ - 0.01, qHit.z);
    float surfRough = mix(edgeRough, 0.34, craterCore * 0.85);

    float ndv = sat(dot(nHit, v));
    float F0 = onPVBEdge ? 0.038 : 0.043;
    float F = F0 + (1.0 - F0) * safePow(1.0 - ndv, 5.0);

    vec3 reflDir = reflect(rd, nHit);
    vec3 reflEnv = studioSky(reflDir, pHit, surfRough);
    vec3 surfSpec = (
        keyCol  * ggxSpec(nHit, v, keyDir,  surfRough) +
        fillCol * ggxSpec(nHit, v, fillDir, surfRough) * 0.70 +
        rimCol  * ggxSpec(nHit, v, rimDir,  surfRough) * 0.85
    );
    vec3 reflCol = reflEnv + surfSpec;

    if (onPVBEdge) {
        vec3 pvbBase = (uLightMode == 1) ? vec3(0.45) : vec3(0.56, 0.62, 0.59);
        float ndl = max(dot(nHit, keyDir), 0.0);
        vec3 pvbDiff = pvbBase * (0.26 + 0.70 * ndl * keyCol + 0.32 * max(dot(nHit, fillDir), 0.0) * fillCol);
        return max(vec3(0.0), mix(pvbDiff, reflCol, clamp(F * 1.35, 0.0, 0.82)));
    }

    // --- Snell Refraction into the 3D Laminated Glass Slab ---
    const float IOR = 1.52;
    vec3 rdIn = refract(rd, nHit, 1.0 / IOR);
    if (dot(rdIn, rdIn) < 1e-6) rdIn = reflDir;

    // Rich soda-lime architectural glass Beer-Lambert emerald-green absorption
    vec3 sigmaGlass = (uLightMode == 1) ? vec3(1.35) : vec3(4.10, 0.82, 1.85);
    vec3 sigmaPVB   = (uLightMode == 1) ? vec3(2.40) : vec3(2.10, 1.55, 1.68);

    // Sphere-trace / adaptive march through the 3D glass thickness with exact
    // golden-section crack refinement & bisection exit refinement
    vec3 pos = pHit + rdIn * 0.0018;
    vec3 posPrev = pos;
    vec3 throughput = vec3(1.0);
    vec3 accumInternal = vec3(0.0);
    float glassDist = 0.0;
    float pvbDist = 0.0;
    bool hitFrontCrack = false;
    bool hitBackCrack = false;
    bool exited = false;

    const int INT_STEPS = 84;
    float stepLen = 0.0022;

    for (int i = 0; i < INT_STEPS; i++) {
        float dSlab = sdGlassPane(pos);
        if (dSlab > 0.0003 && i > 0) {
            // 4-step bisection to land exactly on the smooth glass exit boundary
            vec3 a = posPrev;
            vec3 b = pos;
            for (int k = 0; k < 4; k++) {
                vec3 mid = 0.5 * (a + b);
                if (sdGlassPane(mid) > 0.0) b = mid;
                else a = mid;
            }
            pos = 0.5 * (a + b);
            exited = true;
            break;
        }

        vec3 q = worldToPane(pos);
        bool inPVB = (abs(q.z) <= PVB_HZ);
        bool isBackPly = (q.z < -PVB_HZ);
        float nextStep = 0.0065;

        if (inPVB) {
            pvbDist += stepLen;
            float rP = length(q.xy - IMPACT_XY);
            float delam = exp(-sq(rP / mix(0.052, 0.084, sev))) * 0.24;
            vec3 hazeCol = (uLightMode == 1) ? vec3(0.68) : vec3(0.76, 0.82, 0.79);
            accumInternal += throughput * hazeCol * delam * (stepLen / (2.0 * PVB_HZ));
            throughput *= (1.0 - delam * (stepLen / (2.0 * PVB_HZ)) * 0.85);
            nextStep = 0.0032;
        } else {
            glassDist += stepLen;
            bool canHitCrack = isBackPly ? (!hitBackCrack) : (!hitFrontCrack);

            if (canHitCrack) {
                vec4 cf = evalCrackField(q);
                float crackThick = mix(0.0010, 0.0019, exp(-length(q.xy - IMPACT_XY) * 6.5));
                if (cf.x < crackThick) {
                    // 4-step local minimum refinement along [posPrev, pos + rdIn*stepLen]
                    // eliminates all stair-step slicing bands along 3D crack walls!
                    vec3 segA = posPrev;
                    vec3 segB = pos + rdIn * min(stepLen, 0.0025);
                    for (int k = 0; k < 4; k++) {
                        vec3 m1 = mix(segA, segB, 0.35);
                        vec3 m2 = mix(segA, segB, 0.65);
                        float d1 = evalCrackField(worldToPane(m1)).x;
                        float d2 = evalCrackField(worldToPane(m2)).x;
                        if (d1 < d2) segB = m2;
                        else segA = m1;
                    }
                    vec3 pCrack = 0.5 * (segA + segB);
                    vec3 qCrack = worldToPane(pCrack);

                    if (isBackPly) hitBackCrack = true;
                    else hitFrontCrack = true;

                    vec3 nCrackLocal = calcCrackNormalLocal(qCrack);
                    vec3 nCrackWorld = safeNorm(dirPaneToWorld(nCrackLocal));
                    if (dot(nCrackWorld, rdIn) > 0.0) nCrackWorld = -nCrackWorld;

                    float cosInc = clamp(-dot(rdIn, nCrackWorld), 0.0, 1.0);
                    // Glass (1.52) -> air (1.0) Total Internal Reflection: cos(theta_c) = 0.753
                    float tirFactor = smoothstep(0.80, 0.66, cosInc);
                    float fresCrack = 0.043 + 0.957 * safePow(1.0 - cosInc, 5.0);
                    float crackReflW = mix(fresCrack, 0.96, tirFactor);

                    vec3 tirDir = reflect(rdIn, nCrackWorld);
                    vec3 tirEnv = studioSky(tirDir, pCrack, 0.038);

                    // Crisp razor-sharp studio key & rim silver flash off the 3D crack wall
                    vec3 crackSpec = (
                        keyCol * ggxSpec(nCrackWorld, -rdIn, keyDir, 0.042) * 1.85 +
                        rimCol * ggxSpec(nCrackWorld, -rdIn, rimDir, 0.050) * 1.55
                    );

                    vec3 irid = crackGapIridescence(290.0 + 195.0 * cf.y, max(cosInc, 0.15));
                    vec3 atten = exp(-(sigmaGlass * glassDist + sigmaPVB * pvbDist));

                    float backBoost = (uLightMode == 3) ? 1.40 : 1.0;
                    // High-contrast silver TIR wall brightness
                    vec3 silverFlash = (tirEnv * 1.85 + crackSpec + vec3(0.18) * tirFactor) * irid * backBoost;

                    accumInternal += throughput * atten * crackReflW * silverFlash;
                    throughput *= (1.0 - crackReflW * 0.86);
                    nextStep = 0.0045;
                } else {
                    // Conservative adaptive step toward nearest crack plane so we never skip over a wall
                    float rCur = length(q.xy - IMPACT_XY);
                    float maxS = (rCur < fractureMaxRadius(sev) + 0.06) ? 0.0042 : 0.012;
                    nextStep = clamp(cf.x * 0.58, 0.00075, maxS);
                }
            } else {
                nextStep = 0.0075;
            }
        }

        // Also clamp step by distance to slab boundary to avoid large exit overshoots
        stepLen = min(nextStep, max(0.0009, abs(dSlab) * 0.65));
        posPrev = pos;
        pos += rdIn * stepLen;
    }

    vec3 attenTotal = exp(-(sigmaGlass * glassDist + sigmaPVB * pvbDist));
    vec3 exitCol = vec3(0.0);

    if (exited) {
        vec3 nExit = calcNormalGlass(pos, 0.0010);
        if (dot(nExit, rdIn) < 0.0) nExit = -nExit;

        vec3 rdOut = refract(rdIn, -nExit, IOR);
        if (dot(rdOut, rdOut) < 1e-6) {
            vec3 tirBounce = reflect(rdIn, -nExit);
            vec3 edgeAtten = exp(-sigmaGlass * 0.24);
            exitCol = studioSky(tirBounce, pos, 0.07) * edgeAtten * 1.25;
        } else {
            float cosOut = sat(dot(-rdIn, nExit));
            float Fout = 0.043 + 0.957 * safePow(1.0 - cosOut, 5.0);
            vec3 bg = evalBackground(pos + rdOut * 0.003, rdOut);
            vec3 intRefl = studioSky(reflect(rdIn, -nExit), pos, 0.06) * exp(-sigmaGlass * 0.14);
            exitCol = mix(bg, intRefl, Fout);
        }
    } else {
        exitCol = studioSky(rdIn, pos, 0.09) * exp(-sigmaGlass * 0.34);
    }

    // Crushed white frosted glass powder at the Hertzian impact crater
    vec3 crushedCol = (uLightMode == 1) ? vec3(0.76) : vec3(0.80, 0.87, 0.84);
    float ndl = max(dot(nHit, keyDir), 0.0);
    vec3 craterScatter = crushedCol * (0.30 + 0.88 * ndl * keyCol + 0.35 * max(dot(nHit, rimDir), 0.0) * rimCol);

    vec3 refractedTotal = accumInternal + throughput * attenTotal * exitCol;
    refractedTotal = mix(refractedTotal, craterScatter, craterCore * 0.72);

    // Single energy-balanced Fresnel blend (no double-counted specular!)
    vec3 finalCol = mix(refractedTotal, reflCol, F);

    if (uLightMode == 1) {
        float lum = dot(finalCol, vec3(0.299, 0.587, 0.114));
        finalCol = vec3(lum);
    }
    return max(vec3(0.0), finalCol);
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping with Soft Highlight Rolloff
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    // Soft highlight knee prevents hard 1.0 specular clipping in backlit mode
    x = x / (1.0 + x * 0.06);
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera & Per-Sample Render
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.05 * sin(uTime * 0.65);
    if (uCamMode == 1) {
        ro = vec3(-0.04 + sway * 0.4, 0.86, 0.88);
        ta = vec3(-0.08, 0.34, 0.02);
        focal = 4.15;
    } else {
        ro = vec3(0.46 + sway, 1.48, 2.02);
        ta = vec3(-0.02, 0.27, 0.02);
        focal = 2.55;
    }
}

vec3 renderSample(vec2 offset, float fwHint) {
    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 fwd = safeNorm(ta - ro);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float floorT = (rd.y < -0.001) ? min(FAR, -ro.y / rd.y) : FAR;
    float t = traceScene(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        float eps = clamp(pxSize * 0.70, 0.00045, 0.0018);
        if (sdGlassPane(p) <= sdEaselCleats(p) + 0.001) {
            vec3 n = calcNormalGlass(p, eps);
            return shadeGlass(p, n, rd, pxSize, fwHint);
        } else {
            vec3 n = calcNormalCleat(p, eps);
            return shadeCleat(p, n, rd);
        }
    }

    if (floorT >= FAR) {
        return studioSky(rd, vec3(0.0), 0.72) * 0.22;
    }

    return shadeBench(ro + rd * floorT, rd, floorT);
}

void main() {
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 1.02);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
