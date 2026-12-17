#version 300 es
// Study 02: Tenmoku Oil-Spot Glaze (Yuteki Tenmoku / Jian Chawan)
// 3D curved tea-bowl (chawan) wall specimen with dark iron-rich unglazed stoneware
// foot grounded on a studio bench. Thick glossy iron-black tenmoku glaze pools into
// heavy tear-drop drips above the foot and bursts with iridescent silver-rust-blue
// crystalline hematite oil spots (3D recessed dimples with raised glassy rims and
// view-dependent thin-film metallic sheen).
// uOpen (0..1) shifts firing atmosphere from subtle brown hare's-fur to dense
// metallic silver oil spots.
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI  = 3.14159265;
const float FAR = 18.0;

float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
vec3 sat(vec3 x) { return clamp(x, 0.0, 1.0); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

// Register-only hashes (no sine, no local arrays)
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
    float a = 0.5;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise(p);
        p = m * p * 2.03 + vec2(15.3, 27.9);
        a *= 0.5;
    }
    return s;
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

// Firing atmosphere parameter: uOpen (0..1)
// 0 = hero tenmoku oil spots + subtle warm hare's-fur streaks
// 1 = dense, larger, intensely metallic silver-iridescent oil spots
float stateOpen() {
    float drift = (uTime != 0.0) ? 0.015 * sin(uTime * 0.85) : 0.0;
    return sat(uOpen + drift);
}

// Chawan wall coordinate helper: bowl center sits at (0.0, 0.44) in XZ
// Returns vec2(radius, angleFromBack) where angle = 0 is directly at -Z facing camera
vec2 chawanPolar(vec3 p) {
    vec2 q = p.xz - vec2(0.0, 0.44);
    float r = length(q);
    float ang = atan(q.x, -q.y + 1e-7);
    return vec2(r, ang);
}

// Classic Jian chawan profile radius R_mid(y) for y in [0.0, 0.82]
float chawanMidR(float y) {
    float t = sat(y / 0.82);
    // Narrow heavy foot flaring gracefully up to an open conical tea-bowl rim
    float r = 0.60 + 0.44 * pow(max(t, 1e-4), 0.68);
    // Signature Jian "finger groove" subtle constriction just below the rim lip
    r -= 0.018 * exp(-sq((y - 0.725) / 0.048));
    return r;
}

// Lower glaze drip-line height along the chawan wall (freezes above the unglazed iron foot)
float tenmokuGlazeLine(float ang) {
    float w1 = 0.016 * sin(ang * 6.0 + 0.5);
    float w2 = 0.010 * cos(ang * 13.0 - 1.1);
    // Heavy rounded molten tear-drop drips hanging toward the foot
    float drip1 = -0.042 * pow(sat(0.5 + 0.5 * sin(ang * 4.5 + 0.4)), 7.0);
    float drip2 = -0.030 * pow(sat(0.5 + 0.5 * sin(ang * 8.5 - 1.6)), 9.0);
    float drip3 = -0.022 * pow(sat(0.5 + 0.5 * sin(ang * 14.0 + 2.2)), 10.0);
    return 0.185 + w1 + w2 + drip1 + drip2 + drip3;
}

// Multi-scale crystalline hematite oil-spot field on the curved chawan wall
// uv = (ang * 0.88, y)
// Returns:
//   x = SDF displacement (negative = recessed oil-spot dimple, positive = raised glassy rim)
//   y = normalized spot core mask (0 = outside, 1 = silver crystalline center)
//   z = spot radial profile (0 = center, 1 = outer rust rim, >1 = outside)
//   w = per-spot seed hash (0..1) for iridescence & size variation
vec4 oilSpotField(vec2 uv, float open) {
    // Gentle vertical gravity-flow elongation as iron bubbles burst & stretch downward
    vec2 flowWarp = vec2(
        (vnoise(uv * 3.5 + vec2(2.1, 6.4)) - 0.5) * 0.035,
        (vnoise(uv * 3.5 + vec2(8.7, 1.9)) - 0.5) * 0.055
    );
    vec2 p = uv + flowWarp;

    // Spot density and radius scale up smoothly with uOpen (firing atmosphere)
    // Even at uOpen = 0 (default hero), oil spots are rich, distinct, and unmistakable
    float prob1 = mix(0.56, 0.90, open);
    float prob2 = mix(0.38, 0.82, open);
    float radScale = mix(0.86, 1.16, open);

    // Slight vertical gravity stretch (spots are slightly oval along Y on the steep wall)
    vec2 stretch = vec2(1.0, 0.84);

    // --- Layer 1: Primary oil spots ---
    vec2 q1 = p * stretch * 10.2;
    vec2 n1 = floor(q1);
    vec2 f1 = q1 - n1;

    float bestNorm1 = 4.0;
    float bestHash1 = 0.5;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 cell = n1 + g;
            float h = hash12(cell + vec2(11.3, 23.7));
            if (h > prob1) continue;

            vec2 o = hash22(cell + vec2(3.7, 9.1));
            vec2 r = g + 0.16 + 0.68 * o - f1;
            // Subtle organic ellipticity per spot
            float angCell = h * 6.2831;
            vec2 rr = rot2(angCell * 0.25) * r;
            float d = length(rr * vec2(1.06, 0.94));
            float spotR = (0.24 + 0.18 * fract(h * 13.7)) * radScale;
            float dNorm = d / max(spotR, 1e-4);
            if (dNorm < bestNorm1) {
                bestNorm1 = dNorm;
                bestHash1 = h;
            }
        }
    }

    // --- Layer 2: Secondary interstitial smaller oil spots ---
    vec2 q2 = (p + vec2(0.17, 0.29)) * stretch * 18.5;
    vec2 n2 = floor(q2);
    vec2 f2 = q2 - n2;

    float bestNorm2 = 4.0;
    float bestHash2 = 0.5;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 cell = n2 + g;
            float h = hash12(cell + vec2(47.1, 13.9));
            if (h > prob2) continue;

            vec2 o = hash22(cell + vec2(19.2, 5.4));
            vec2 r = g + 0.18 + 0.64 * o - f2;
            float d = length(r);
            float spotR = (0.22 + 0.15 * fract(h * 19.3)) * radScale;
            float dNorm = d / max(spotR, 1e-4);
            if (dNorm < bestNorm2) {
                bestNorm2 = dNorm;
                bestHash2 = h;
            }
        }
    }

    // Pick closest active oil spot (primary takes visual precedence when overlapping)
    float useSec = (bestNorm2 < bestNorm1 * 0.92 && bestNorm1 > 0.85) ? 1.0 : 0.0;
    float dNorm = mix(bestNorm1, bestNorm2, useSec);
    float seedH = mix(bestHash1, bestHash2, useSec);
    float sizeFactor = mix(1.0, 0.62, useSec);

    // Real 3D oil-spot micro-crater profile:
    //   - Slightly recessed dimple inside dNorm < 0.85
    //   - Subtle raised glassy meniscus rim around dNorm ~ 1.05..1.35
    float dimple = exp(-2.3 * dNorm * dNorm);
    float rim    = exp(-5.8 * sq(dNorm - 1.08));
    float disp   = (-0.0046 * dimple + 0.0020 * rim) * sizeFactor;

    // Spot core mask (bright silver crystalline center)
    float core = 1.0 - smoothstep(0.45, 0.96, dNorm);

    return vec4(disp, core, dNorm, seedH);
}

// Distance-only 3D curved chawan wall + dark iron stoneware foot SDF
// Returns vec2(dist, matId)
// matId:
//   1.0 = thick glossy tenmoku glazed wall (interior, rim, glazed exterior)
//   2.0 = dark iron-rich unglazed stoneware foot
//   3.0 = beveled cutaway side edges exposing stoneware clay wall + glaze lip
vec2 mapScene(vec3 p) {
    vec2 pol = chawanPolar(p);
    float r = pol.x;
    float ang = pol.y;

    float yClamped = clamp(p.y, 0.0, 0.82);
    float rMid = chawanMidR(yClamped);

    // Wall half-thickness: thicker toward the base, gently tapering toward the rim
    float halfThick = mix(0.056, 0.036, sat(yClamped / 0.82));

    // Wheel-throwing ribs along the curved wall
    float rib = 0.0028 * sin(p.y * 54.0 + 0.5 * sin(ang * 3.0)) * smoothstep(0.14, 0.24, p.y) * smoothstep(0.80, 0.70, p.y);

    // Thick pooling tenmoku glaze layer & heavy rounded tear-drop welt above the unglazed foot
    float gLine = tenmokuGlazeLine(ang);
    float glazeMask = smoothstep(gLine - 0.010, gLine + 0.016, p.y);
    float weltBead  = 0.0165 * exp(-sq((p.y - (gLine + 0.024)) / 0.026));
    float glazeThick = 0.0085 * glazeMask + weltBead;

    // Curved wall shell (radially centered on rMid, half-thickness expanded by glaze above gLine)
    float dRad = abs(r - (rMid + rib)) - (halfThick + glazeThick);
    // Vertical bounds: foot sits at y = 0.0, rounded rim sits at y = 0.82
    float dTop = p.y - 0.82;
    float dBot = -p.y + 0.002;

    // Angular span of the curved chawan wall specimen (~146 deg arc)
    float arcHalf = 1.27;
    float dArc = (abs(ang) - arcHalf) * max(r, 0.45);

    // Rounded rim & beveled side cutaway edges
    float dWall = smax(dRad, dTop, 0.026);
    dWall = smax(dWall, dBot, 0.010);
    float dWallCut = smax(dWall, dArc, 0.012);

    // Sturdy unglazed dark iron-rich stoneware foot-ring projecting slightly at the base (y = 0..0.145)
    float footR = chawanMidR(0.05) + 0.006;
    float dFootRad = abs(r - footR) - 0.072;
    float dFootY   = max(-p.y + 0.002, p.y - 0.145);
    float dFootArc = (abs(ang) - (arcHalf - 0.02)) * max(r, 0.45);
    float dFoot    = smax(smax(dFootRad, dFootY, 0.012), dFootArc, 0.012);

    float dFinal = smin(dWallCut, dFoot, 0.014);

    // Real 3D oil-spot micro-craters (recessed dimples + raised glassy rims) on glazed wall
    // Strictly continuous fade near rim, glaze line, and cutaway edges for clean soft shadows
    float open = stateOpen();
    float spotZone = smoothstep(gLine + 0.012, gLine + 0.055, p.y) *
                     smoothstep(0.81, 0.74, p.y) *
                     smoothstep(arcHalf - 0.015, arcHalf - 0.07, abs(ang));
    float nearSurf = smoothstep(0.06, 0.01, abs(dFinal));
    if (nearSurf > 0.001 && spotZone > 0.001) {
        vec2 wallUV = vec2(ang * 0.88, p.y);
        vec4 spot = oilSpotField(wallUV, open);
        // Apply dimple inward & raised rim outward relative to the surface
        dFinal -= spot.x * spotZone * nearSurf;
    }

    // Material ID classification
    float matId = 1.0;
    if (dArc > dWall - 0.011 && p.y > 0.02) {
        matId = 3.0; // Beveled cutaway side wall
    } else if (p.y < gLine) {
        matId = 2.0; // Dark iron-rich unglazed stoneware foot
    }

    return vec2(dFinal * 0.70, matId);
}

float mapDist(vec3 p) {
    return mapScene(p).x;
}

vec3 calcNormal(vec3 p, float t) {
    float eps = max(0.00058, 0.00028 * t);
    vec2 e = vec2(1.0, -1.0) * 0.57735027 * eps;
    return normalize(
        e.xyy * mapDist(p + e.xyy) +
        e.yyx * mapDist(p + e.yyx) +
        e.yxy * mapDist(p + e.yxy) +
        e.xxx * mapDist(p + e.xxx)
    );
}

vec2 trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.01;
    for (int i = 0; i < 160; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapScene(p);
        float hitEps = max(0.00038, 0.00024 * t);
        if (h.x < hitEps) {
            return vec2(t, h.y);
        }
        t += max(0.00038, h.x);
        if (t > maxT) break;
    }
    return vec2(maxT, -1.0);
}

float softShadow(vec3 p, vec3 l, float maxT) {
    float t = 0.014;
    float res = 1.0;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(p + l * t);
        res = min(res, clamp(6.0 * h / max(t, 1e-4), 0.04, 1.0));
        if (res < 0.045) break;
        t += clamp(h * 0.85, 0.009, 0.18);
        if (t > maxT) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.018 * float(i * i);
        float d = mapDist(p + n * h);
        ao -= max(0.0, h - d) / max(h, 1e-4) * (0.24 / float(i));
    }
    return clamp(ao, 0.14, 1.0);
}

// Analytical studio contact shadow under the curved chawan foot-ring
float groundContactShadow(vec3 p, vec3 keyDir) {
    vec2 pol = chawanPolar(p);
    float dFootRad = abs(pol.x - 0.635) - 0.085;
    float dFootArc = (abs(pol.y) - 1.26) * max(pol.x, 0.45);
    float dFoot = max(dFootRad, dFootArc);
    float contact = smoothstep(-0.03, 0.09, dFoot);

    // Broad soft directional shadow from the towering curved chawan wall
    vec2 shift = -keyDir.xz * 0.30;
    vec3 ps = vec3(p.x - shift.x, 0.0, p.z - shift.y);
    vec2 polS = chawanPolar(ps);
    float dCanopy = max(abs(polS.x - 0.80) - 0.24, (abs(polS.y) - 1.28) * max(polS.x, 0.45));
    float canopy = smoothstep(-0.14, 0.45, dCanopy);

    return (0.16 + 0.84 * contact) * (0.50 + 0.50 * canopy);
}

// Procedural studio sky with overhead softbox, cool rim strip & dark negative-fill flags
vec3 studioSky(vec3 d, vec3 p, float rough) {
    float neutral = (uLightMode == 1) ? 1.0 : 0.0;

    vec3 baseLow  = mix(vec3(0.025, 0.028, 0.035), vec3(0.036), neutral);
    vec3 baseHigh = mix(vec3(0.20, 0.23, 0.27), vec3(0.24), neutral);
    vec3 c = mix(baseLow, baseHigh, smoothstep(-0.20, 0.85, d.y));

    vec3 a = normalize(d + vec3(0.06 * p.x, 0.02 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.15, a.y);
    float blur = 0.04 + rough * 0.86;
    float above = smoothstep(0.03, 0.22, a.y);

    // High-contrast studio softboxes + black negative-fill flags for crisp dark-glaze modeling
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.45) - 0.55, abs(uv.y + 0.20) - 0.72));
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.25) - 0.16, abs(uv.y - 0.18) - 1.50));
    float negFlag1 = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.45) - 0.26, abs(uv.x) - 1.75));
    float negFlag2 = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 0.48) - 0.18, abs(uv.y + 0.15) - 1.10));

    float az = atan(a.z, a.x + 1e-7);
    float sideWin = exp(-sq((az + 0.94) / (0.09 + rough * 0.48))) *
                    smoothstep(-0.55, -0.10, a.y) * (1.0 - smoothstep(0.45, 0.80, a.y));
    float frontBounce = exp(-sq((az - 1.48) / (0.22 + rough * 0.60))) *
                        smoothstep(-0.20, 0.12, a.y) * (1.0 - smoothstep(0.45, 0.85, a.y));

    vec3 keyCol = mix(vec3(2.25, 2.12, 1.94), vec3(2.00), neutral);
    vec3 rimCol = mix(vec3(1.40, 1.65, 2.05), vec3(1.55), neutral);
    vec3 winCol = mix(vec3(1.30, 1.38, 1.48), vec3(1.25), neutral);
    vec3 bncCol = mix(vec3(0.85, 0.80, 0.74), vec3(0.80), neutral);

    if (uLightMode == 2) {
        keyPanel *= 0.20;
        sideWin *= 2.6;
    } else if (uLightMode == 3) {
        keyPanel *= 0.15;
        rimStrip *= 2.3;
        c *= 0.42;
    }

    c += winCol * sideWin * 0.78 + bncCol * frontBounce * 0.48;
    float flagAtten = (1.0 - 0.84 * negFlag1 * above) * (1.0 - 0.68 * negFlag2 * above);
    return c * flagAtten + above * (keyCol * keyPanel + rimCol * rimStrip);
}

// GGX microfacet specular
float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = normalize(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.002, pow(max(rough, 0.032), 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(7.0, (a2 / max(denom, 1e-5)) * ndl / max(4.0 * (ndl + 0.11) * (ndv + 0.11), 1e-4));
}

void getLightRig(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = normalize(vec3(-2.3, 3.4, 2.2) - p * 0.2);
        keyCol  = vec3(1.30);
        fillDir = normalize(vec3(2.8, 1.6, 1.0));
        fillCol = vec3(0.34);
        rimDir  = normalize(vec3(0.6, 1.9, -2.9));
        rimCol  = vec3(0.48);
    } else if (uLightMode == 2) {
        keyDir  = normalize(vec3(-3.8, 0.82, 0.70));
        keyCol  = vec3(1.70, 1.56, 1.38);
        fillDir = normalize(vec3(2.4, 1.1, 1.5));
        fillCol = vec3(0.16, 0.19, 0.24);
        rimDir  = normalize(vec3(1.2, 0.9, -2.8));
        rimCol  = vec3(0.35, 0.42, 0.50);
    } else if (uLightMode == 3) {
        keyDir  = normalize(vec3(-1.0, 1.35, -3.4));
        keyCol  = vec3(1.95, 1.74, 1.50);
        fillDir = normalize(vec3(-1.8, 2.2, 2.5));
        fillCol = vec3(0.18, 0.21, 0.26);
        rimDir  = normalize(vec3(2.4, 1.2, -2.5));
        rimCol  = vec3(1.20, 1.36, 1.56);
    } else {
        keyDir  = normalize(vec3(-2.2, 3.3, 2.3) - p * 0.2);
        keyCol  = vec3(1.38, 1.30, 1.18);
        fillDir = normalize(vec3(2.7, 1.7, 1.1));
        fillCol = vec3(0.30, 0.38, 0.48);
        rimDir  = normalize(vec3(0.7, 1.8, -3.0));
        rimCol  = vec3(0.60, 0.70, 0.82);
    }
}

// Thin-film crystalline hematite iridescence (view-dependent silver-blue-violet-rust sheen)
vec3 thinFilmIridescence(float cosI, float filmThick) {
    // Refractive index of crystalline epsilon-Fe2O3 / iron-oxide film ~ 2.1
    float sinT2 = (1.0 - cosI * cosI) / (2.1 * 2.1);
    float cosT  = sqrt(max(1.0 - sinT2, 0.05));
    float opd   = 2.0 * 2.1 * filmThick * cosT;
    // Spectral phase interference at R=0.65um, G=0.53um, B=0.44um
    vec3 phase  = 2.0 * PI * opd / vec3(0.65, 0.53, 0.44);
    return 0.5 + 0.5 * cos(phase);
}

// Shade dark iron-rich unglazed Jian stoneware foot & cutaway clay core ("tetsudai")
vec3 shadeIronStoneware(vec3 p, vec3 n, vec3 v, vec3 keyDir, vec3 keyCol, vec3 fillDir, vec3 fillCol, vec3 rimDir, vec3 rimCol, float sh, float ao, float gLine) {
    vec2 pol = chawanPolar(p);
    vec2 grogUV = vec2(pol.y * 9.0, p.y * 16.0) + p.xz * 10.0;
    float fw = min(fwidth(grogUV.x) + fwidth(grogUV.y), 4.0);
    float filt = 1.0 - smoothstep(0.35, 1.6, fw);

    float clayVar = fbm2(p.xz * 16.0 + p.y * 20.0);
    float quartz  = smoothstep(0.76, 0.90, hash12(floor(grogUV * 15.0))) * filt;
    float ironNod = smoothstep(0.78, 0.93, hash12(floor(grogUV * 10.5 + 21.7))) * filt;

    // Dark iron-rich Jian stoneware clay (charcoal-umber with warm kiln-toasted rust near glaze)
    vec3 clay = mix(vec3(0.11, 0.095, 0.088), vec3(0.17, 0.145, 0.128), clayVar);
    float flash = exp(-sq((p.y - (gLine - 0.015)) / 0.032));
    clay = mix(clay, vec3(0.32, 0.16, 0.09), 0.58 * flash);
    clay = mix(clay, vec3(0.42, 0.37, 0.32), 0.32 * quartz);
    clay = mix(clay, vec3(0.05, 0.04, 0.038), 0.55 * ironNod);

    // Coarse stoneware micro-normal perturbation
    vec3 t1 = normalize(cross(n, vec3(0.0, 1.0, 0.01)));
    vec3 t2 = cross(n, t1);
    float gn1 = (vnoise(grogUV * 12.0) - 0.5) * filt;
    float gn2 = (vnoise(grogUV * 12.0 + 7.1) - 0.5) * filt;
    n = normalize(n + 0.12 * (gn1 * t1 + gn2 * t2));

    if (uLightMode == 1) {
        clay = vec3(0.34) * (0.90 + 0.16 * clayVar);
    }

    float ndl = max(dot(n, keyDir), 0.0);
    float ndf = max(dot(n, fillDir) * 0.5 + 0.5, 0.0);
    float ndr = max(dot(n, rimDir), 0.0);
    vec3 hemi = mix(vec3(0.04, 0.038, 0.038), vec3(0.13, 0.135, 0.145), 0.5 + 0.5 * n.y);
    if (uLightMode == 3) hemi *= 0.45;

    vec3 diff = clay * (keyCol * ndl * sh + fillCol * ndf * 0.50 + rimCol * ndr * 0.30 + hemi);
    float cosI = sat(dot(n, v));
    float F = 0.032 + 0.968 * pow(max(1.0 - cosI, 1e-5), 5.0);
    float spec = ggxSpec(n, v, keyDir, 0.72) * sh;
    vec3 env = studioSky(reflect(-v, n), p, 0.75) * 0.22;
    return max(vec3(0.0), ao * diff + F * (env + keyCol * spec * 0.35));
}

// Shade thick glossy iron-black tenmoku glaze + iridescent crystalline hematite oil spots
vec3 shadeTenmoku(vec3 p, vec3 n, vec3 rd, float t, float matId) {
    vec3 v = -rd;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + n * 0.003, keyDir, 3.0);
    float ao = calcAO(p, n);
    float open = stateOpen();
    vec2 pol = chawanPolar(p);
    float gLine = tenmokuGlazeLine(pol.y);

    // 2.0: Dark iron-rich unglazed stoneware foot
    if (matId > 1.5 && matId < 2.5) {
        return shadeIronStoneware(p, n, v, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol, sh, ao, gLine);
    }

    // 3.0: Beveled cutaway side wall exposing dark iron clay body + outer glossy black glaze skin
    if (matId > 2.5) {
        float rMid = chawanMidR(clamp(p.y, 0.0, 0.82));
        float halfThick = mix(0.056, 0.036, sat(p.y / 0.82));
        float dFromCore = abs(pol.x - rMid);
        bool inGlaze = (p.y > gLine) && (dFromCore > halfThick - 0.004 || p.y > 0.795);
        if (!inGlaze) {
            return shadeIronStoneware(p, n, v, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol, sh, ao, gLine);
        }
        // Glossy iron-black glaze cross-section
        vec3 blk = (uLightMode == 1) ? vec3(0.44) : vec3(0.045, 0.032, 0.024);
        float ndl = max(dot(n, keyDir), 0.0);
        float cosI = sat(dot(n, v));
        float F = 0.046 + 0.954 * pow(max(1.0 - cosI, 1e-5), 5.0);
        vec3 env = studioSky(reflect(rd, n), p, 0.12);
        float spec = ggxSpec(n, v, keyDir, 0.12) * sh;
        vec3 diff = blk * (keyCol * ndl * sh + fillCol * 0.45 + vec3(0.08));
        return max(vec3(0.0), ao * diff + F * (env * 0.82 + keyCol * spec));
    }

    // --- 1.0: Thick Glossy Iron-Black Tenmoku Glaze with Hematite Oil Spots ---
    vec2 wallUV = vec2(pol.y * 0.88, p.y);
    vec4 spot = oilSpotField(wallUV, open);
    float spotCore = spot.y;
    float dNorm    = spot.z;
    float seedH    = spot.w;

    // Fade spots cleanly at the thin iron-rust rim and right below the drip welt
    float spotZone = smoothstep(gLine + 0.015, gLine + 0.065, p.y) * smoothstep(0.805, 0.725, p.y);
    spotCore *= spotZone;
    float spotOuterHalo = (1.0 - smoothstep(0.70, 1.32, dNorm)) * spotZone;
    float spotRimRing   = exp(-6.0 * sq(dNorm - 0.88)) * spotZone;

    // Subtle vertical "hare's-fur" (nogime) iron-rust streaks:
    // Visible at uOpen = 0 (subtle warm fur streaks between oil spots), receding as uOpen -> 1
    vec2 furUV = vec2(wallUV.x * 26.0, wallUV.y * 2.8);
    float furFW = min(fwidth(furUV.x) + fwidth(furUV.y), 4.0);
    float furFilter = 1.0 - smoothstep(0.45, 2.0, furFW);
    float furRaw = fbm2(furUV + vec2(0.0, 2.2 * vnoise(wallUV * 4.5)));
    float furStreak = smoothstep(0.50, 0.78, furRaw) * furFilter * mix(0.62, 0.10, open) * spotZone;

    // Beer-Lambert iron-oxide thickness absorption in tenmoku glass:
    // Thin at the rim lip & throwing-rib crests -> warm persimmon/kaki iron-rust brown!
    // Thick in the belly & pooled lower drip welt -> deep glossy obsidian iron-black!
    float rimThin  = smoothstep(0.68, 0.815, p.y);
    float weltPool = exp(-sq((p.y - (gLine + 0.025)) / 0.045));
    float ribThin  = 0.5 + 0.5 * sin(p.y * 54.0 + 0.5 * sin(pol.y * 3.0));
    float glazePath = clamp(mix(1.35, 0.18, rimThin) + 0.65 * weltPool - 0.16 * ribThin, 0.12, 2.2);

    // High-iron silicate Beer-Lambert absorption (passes warm rust-amber when thin, black when thick)
    vec3 sigmaIron = vec3(2.1, 3.8, 6.2);
    vec3 ironTrans = exp(-sigmaIron * glazePath);
    vec3 kakiUnder = vec3(0.48, 0.24, 0.10);
    vec3 baseTenmoku = mix(vec3(0.012, 0.010, 0.011), kakiUnder, ironTrans);

    // Add warm chestnut-rust hare's-fur streaks into the iron-black glass
    vec3 furCol = vec3(0.38, 0.21, 0.10);
    baseTenmoku = mix(baseTenmoku, furCol, furStreak * (1.0 - 0.85 * spotCore));

    // Tier 3: fwidth-filtered hematite micro-crystalline grain inside oil spots
    vec2 crysUV = wallUV * 78.0;
    float fwCrys = min(length(fwidth(crysUV)), 4.0);
    float crysFilter = 1.0 - smoothstep(0.40, 1.8, fwCrys);
    float crysSpark = hash12(floor(crysUV)) * crysFilter;
    float crysNoiseX = (vnoise(crysUV * 0.65) - 0.5) * crysFilter;
    float crysNoiseY = (vnoise(crysUV * 0.65 + 9.3) - 0.5) * crysFilter;

    // Perturb shading normal inside crystalline oil-spot dimples for micro-faceted metallic sparkle
    vec3 nSpot = n;
    if (spotOuterHalo > 0.01) {
        vec3 t1 = normalize(cross(n, vec3(0.0, 1.0, 0.01)));
        vec3 t2 = cross(n, t1);
        float jitAmp = 0.065 * spotCore * mix(0.85, 1.15, open);
        nSpot = normalize(n + jitAmp * (crysNoiseX * t1 + crysNoiseY * t2));
    }

    // Iridescent crystalline hematite color & metallic Fresnel inside each oil spot
    float cosI = sat(dot(nSpot, v));
    // Film thickness varies radially from center to edge of each spot + per-spot seed
    float filmThick = (0.36 + 0.24 * seedH + 0.18 * sat(dNorm)) * mix(0.95, 1.08, open);
    vec3 irid = thinFilmIridescence(cosI, filmThick);
    // Bias interference toward authentic tenmoku peacock-blue, silver-steel, violet & copper-rust
    vec3 iridTint = mix(vec3(0.28, 0.44, 0.72), vec3(0.76, 0.46, 0.26), irid.r);
    iridTint = mix(iridTint, vec3(0.78, 0.83, 0.90), 0.42 + 0.28 * irid.b);

    // Silver-pewter metallic hematite core + iridescent blue-violet transition + warm iron-rust outer ring
    vec3 silverCore = mix(vec3(0.54, 0.58, 0.64), vec3(0.76, 0.80, 0.86), open);
    silverCore = mix(silverCore, iridTint, 0.48);
    silverCore *= (0.86 + 0.28 * crysSpark);

    vec3 rustHaloCol = mix(vec3(0.36, 0.17, 0.08), vec3(0.24, 0.30, 0.46), 0.38 * irid.b * open);

    // Metallicity of hematite crystal precipitate (0 in pure black glass, high in silver spot core)
    float spotMetal = spotCore * mix(0.68, 0.92, open);

    // Compose diffuse albedo
    vec3 albedo = mix(baseTenmoku, rustHaloCol, spotRimRing * 0.72);
    albedo = mix(albedo, silverCore * 0.42, spotCore);

    // Neutral-light grayscale override (uLightMode == 1) to verify 3D dimples, rims, drips & specular
    if (uLightMode == 1) {
        albedo = mix(vec3(0.34), vec3(0.56), spotCore);
        silverCore = vec3(0.62);
        iridTint = vec3(0.55);
    }

    // Diffuse lighting
    float ndl = max(dot(n, keyDir), 0.0);
    float ndf = max(dot(n, fillDir) * 0.5 + 0.5, 0.0);
    float ndr = max(dot(n, rimDir), 0.0);
    vec3 hemi = mix(vec3(0.035, 0.036, 0.042), vec3(0.14, 0.15, 0.165), 0.5 + 0.5 * n.y);
    if (uLightMode == 1) hemi = mix(vec3(0.05), vec3(0.16), 0.5 + 0.5 * n.y);
    if (uLightMode == 3) hemi *= 0.40;

    vec3 diffuse = albedo * (1.0 - 0.75 * spotMetal) * (
        keyCol * ndl * sh * 0.95 +
        fillCol * ndf * 0.52 +
        rimCol * ndr * 0.38 +
        hemi
    );

    // Dual-layer Specular:
    //   1. Outer vitreous dielectric clearcoat (F0 = 0.046, mirror-glossy rough = 0.048)
    //   2. Crystalline hematite metallic sheen inside oil spots (F0 = silverCore, rough = 0.16..0.24)
    float cosIGlass = sat(dot(n, v));
    float fresnelGlass = 0.046 + 0.954 * pow(max(1.0 - cosIGlass, 1e-5), 5.0);
    vec3  fresnelMetal = mix(silverCore, vec3(0.96), pow(max(1.0 - cosI, 1e-5), 5.0));

    float roughGlass = 0.048 + 0.04 * rimThin;
    float roughCrys  = mix(0.22, 0.15, open) + 0.06 * (1.0 - crysSpark);

    vec3 reflGlass = reflect(rd, n);
    vec3 reflCrys  = reflect(rd, nSpot);

    vec3 envGlass = studioSky(reflGlass, p, roughGlass) * (0.48 + 0.52 * sh);
    vec3 envCrys  = studioSky(reflCrys, p, roughCrys) * (0.50 + 0.50 * sh);

    float specKeyG  = ggxSpec(n, v, keyDir, roughGlass) * sh;
    float specFillG = ggxSpec(n, v, fillDir, 0.14);
    float specRimG  = ggxSpec(n, v, rimDir, roughGlass);

    float specKeyC  = ggxSpec(nSpot, v, keyDir, roughCrys) * sh;
    float specFillC = ggxSpec(nSpot, v, fillDir, roughCrys + 0.08);
    float specRimC  = ggxSpec(nSpot, v, rimDir, roughCrys);

    vec3 glassSpec = fresnelGlass * (
        envGlass * 0.95 +
        keyCol * specKeyG * 0.90 +
        fillCol * specFillG * 0.45 +
        rimCol * specRimG * (uLightMode == 3 ? 1.65 : 0.65)
    );

    vec3 metalSpec = spotMetal * fresnelMetal * (
        envCrys * 0.88 +
        keyCol * specKeyC * 0.95 +
        fillCol * specFillC * 0.50 +
        rimCol * specRimC * (uLightMode == 3 ? 1.50 : 0.60)
    );

    // Subtle grazing iridescent halo around oil-spot rims
    float rimIrid = spotRimRing * pow(max(1.0 - cosI, 1e-5), 2.2) * (0.28 + 0.35 * open);
    vec3 haloGlow = iridTint * (keyCol * sh * 0.45 + rimCol * 0.55) * rimIrid;

    vec3 col = ao * diffuse + glassSpec + metalSpec * (0.65 + 0.35 * ao) + haloGlow;
    return max(col, vec3(0.0));
}

// Studio bench shading (y = 0)
vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLightRig(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float grain = hash13(p * 220.0) - 0.5;
    vec3 baseCol = (uLightMode == 1)
        ? vec3(0.24) * (1.0 + 0.015 * grain)
        : vec3(0.18, 0.19, 0.21) * (1.0 + 0.018 * grain);

    float contact = groundContactShadow(p, keyDir);
    float raySh = softShadow(p + vec3(0.0, 0.004, 0.0), keyDir, 3.2);
    float sh = min(contact, 0.24 + 0.76 * raySh);

    float r2 = dot(p.xz - vec2(-0.12, 0.05), p.xz - vec2(-0.12, 0.05));
    float pool = 0.44 + 0.64 * exp(-0.18 * r2);

    vec3 n = vec3(0.0, 1.0, 0.0);
    float spec = ggxSpec(n, -rd, keyDir, 0.54) * sh * 0.13;
    vec3 env = studioSky(reflect(rd, n), p, 0.62) * 0.04 * sh;

    vec3 col = baseCol * (0.28 + 0.72 * sh) * pool * (uLightMode == 3 ? 0.55 : 1.0) + keyCol * spec + env;
    float fog = smoothstep(5.5, 16.0, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.10) : vec3(0.068, 0.074, 0.086);
    return mix(col, bg, fog);
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return sat((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)));
}

vec3 render(vec2 offset) {
    // uCamMode 0 = Hero 3/4 view showing sweeping concave oil-spot chawan wall, rim & dark iron foot
    // uCamMode 1 = ~2.5x macro close-up on the iridescent oil-spot dimples, raised rims & hematite sparkle
    vec3 eye, at;
    float focal;
    if (uCamMode == 1) {
        eye   = vec3(0.24, 0.68, 0.96);
        at    = vec3(-0.04, 0.44, -0.42);
        focal = 3.85;
    } else {
        eye   = vec3(0.72, 1.48, 2.38);
        at    = vec3(-0.02, 0.36, -0.14);
        focal = 2.55;
    }

    vec3 fwd = normalize(at - eye);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    float scale = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / scale;
    vec3 rd = normalize(focal * fwd + uv.x * right + uv.y * up);

    float groundT = (rd.y < -0.001) ? min(FAR, -eye.y / rd.y) : FAR;
    vec2 hit = trace(eye, rd, groundT);

    if (hit.y < 0.0) {
        if (groundT >= FAR) {
            return (uLightMode == 1) ? vec3(0.10) : vec3(0.068, 0.074, 0.086);
        }
        vec3 gp = eye + rd * groundT;
        return shadeBench(gp, rd);
    }

    vec3 p = eye + rd * hit.x;
    vec3 n = calcNormal(p, hit.x);
    return shadeTenmoku(p, n, rd, hit.x, hit.y);
}

void main() {
    // 2x rotated-grid supersampling for crisp oil-spot rims & crystalline highlights
    vec3 c0 = render(vec2(-0.24, 0.18));
    vec3 c1 = render(vec2( 0.24,-0.18));
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));
    float expScale = (uLightMode == 2 || uLightMode == 3) ? 1.05 : 0.96;
    vec3 mapped = acesToneMap(linear * expScale);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(sat(srgb), 1.0);
}
