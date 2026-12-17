#version 300 es
// Thin-walled fluted bone-china cup/vessel specimen with 3D carved botanical
// and geometric lithophane relief grounded on a studio bench.
// Thickness-modulated Beer-Lambert warm ivory-amber subsurface transmission
// glows vividly where the porcelain wall is carved thinnest.
// uOpen (0..1) increases internal and rear backlight intensity to highlight
// the carved porcelain thickness map.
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

// Material IDs
const float MAT_PORCELAIN_OUT = 1.0;
const float MAT_PORCELAIN_IN  = 2.0;
const float MAT_BISQUE_FOOT   = 3.0;

// ---------- Safe Math & Noise ----------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
float safePow(float x, float e) { return pow(max(x, 0.0), e); }
vec3 safeNorm(vec3 v) { return v * inversesqrt(max(dot(v, v), 1e-12)); }

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}
float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float hash21(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float hash31(vec3 p) {
    uvec3 k = uvec3(ivec3(floor(p)));
    uint v = (k.x * 2246822519u) ^ (k.y * 3266489917u) ^ (k.z * 668265263u);
    v = (v ^ (v >> 13u)) * 2246822519u;
    return float(v >> 8u) / 16777216.0;
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float fbm2(vec2 p) {
    float s = 0.0, a = 0.52;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = m * p * 2.02 + vec2(11.4, -8.3);
        a *= 0.48;
    }
    return s;
}

// ---------- Vessel Macro Profile ----------
// Graceful fluted bone-china tea cup / votive vessel (y in [0.0, 0.92])
const float VESSEL_H = 0.92;

float vesselOuterRadius(float y) {
    float t = sat(y / VESSEL_H);
    // Narrow delicate foot swelling to a warm tulip belly with subtle outward lip flare
    float r = 0.305 + 0.185 * sin(t * 2.18) + 0.028 * smoothstep(0.66, 1.0, t);
    // Slight inward waist pinch right above the foot ring
    r -= 0.016 * exp(-sq((t - 0.065) / 0.045));
    return r;
}

// Base smooth wall thickness before flutes & lithophane carving
float vesselBaseThickness(float y) {
    float t = sat(y / VESSEL_H);
    // Solid thicker base near bottom, delicate thin bone-china wall tapering to lip
    return mix(0.048, 0.024, smoothstep(0.08, 0.96, t));
}

// ---------- Tier-2 3D Meso-Geometry: Flutes + Carved Botanical/Geometric Lithophane ----------
// Returns signed surface relief offset in world units:
//   negative = carved thinner into porcelain wall (glows vividly when backlit!)
//   positive = raised rib / botanical vein / geometric arch molding (warmer silhouette)
float reliefOffset(vec3 p) {
    // Azimuth with ang = 0 facing front camera (+z)
    float ang = atan(p.x, p.z + 1e-7);
    float tY = sat(p.y / VESSEL_H);

    // 1. 24-fold vertical scalloped bone-china flutes (prominent on lower body & upper shoulder)
    float lowerFluteMask = smoothstep(0.055, 0.13, tY) * (1.0 - smoothstep(0.24, 0.35, tY));
    float upperFluteMask = smoothstep(0.79, 0.85, tY) * (1.0 - smoothstep(0.93, 0.98, tY));
    float fluteWave = cos(ang * 24.0);
    // Scalloped concave flutes with crisp raised arrises
    float scallop = (safePow(0.5 + 0.5 * fluteWave, 1.6) - 0.45);
    float dFlute = 0.0085 * scallop * (lowerFluteMask + 0.65 * upperFluteMask);

    // 2. Central 4-panel carved botanical & geometric lithophane band (tY in [0.22, 0.82])
    float bandMask = smoothstep(0.20, 0.25, tY) * (1.0 - smoothstep(0.79, 0.84, tY));
    if (bandMask <= 0.001) return dFlute;

    // Fold azimuth into 4 repeating architectural-botanical panels (panel 0 dead-center at +z)
    float panelSpan = 0.5 * PI;
    float localAng = mod(ang + 0.25 * PI, panelSpan) - 0.25 * PI;
    // Normalized panel coordinates: u in [-1, 1], v in [-1, 1]
    float u = localAng / (0.25 * PI);
    float v = (tY - 0.52) / 0.30;
    float au = abs(u);

    // Horizontal raised framing bead moldings at top & bottom of lithophane band
    float topMold = exp(-sq((v - 0.90) / 0.065));
    float botMold = exp(-sq((v + 0.90) / 0.065));
    float moldings = 0.0062 * (topMold + botMold);

    // Pointed geometric ogee arch framing each botanical medallion
    float archW = 0.84 * (1.0 - 0.32 * sq(max(v + 0.10, 0.0)));
    float archDist = au - archW;
    float inArch = smoothstep(0.08, -0.06, archDist) * smoothstep(-0.88, -0.78, v) * (1.0 - smoothstep(0.78, 0.88, v));
    float archRib = exp(-sq(archDist / 0.055)) * smoothstep(-0.90, -0.82, v) * (1.0 - smoothstep(0.82, 0.90, v));

    // Geometric corner quatrefoil / diamond windows in the spandrels outside the arch
    vec2 spUV = vec2(au - 0.80, v - 0.58);
    float diamondD = abs(spUV.x) * 1.4 + abs(spUV.y) * 1.1;
    float spandrelCarve = smoothstep(0.24, 0.06, diamondD) * smoothstep(-0.02, 0.08, archDist);
    float spandrelRim = exp(-sq((diamondD - 0.22) / 0.045)) * smoothstep(-0.02, 0.08, archDist);

    // Subtle recessed background field inside the arch so the whole botanical window glows
    float fieldCarve = -0.0042 * inArch;

    // --- Carved Botanical Lotus Blossom + Radiating Petals + Sweeping Leaves ---
    // Central vertical lotus petal (v in [-0.18, 0.62])
    vec2 pC = vec2(u / 0.22, (v - 0.24) / 0.38);
    // Pointed teardrop petal shape
    float cShape = length(vec2(pC.x / max(0.35, 1.0 - 0.42 * max(pC.y, 0.0)), pC.y));
    float cPetalCarve = smoothstep(1.02, 0.72, cShape);
    float cPetalVein  = exp(-sq(u / 0.026)) * smoothstep(-0.14, 0.02, v) * (1.0 - smoothstep(0.42, 0.58, v));
    float cPetalRim   = exp(-sq((cShape - 0.96) / 0.095));

    // Pair of angled side lotus petals (symmetric left/right)
    vec2 qS = vec2(au - 0.26, v - 0.14);
    float cs = cos(0.46), sn = sin(0.46);
    vec2 pS = vec2(cs * qS.x - sn * qS.y, sn * qS.x + cs * qS.y);
    pS /= vec2(0.19, 0.34);
    float sShape = length(vec2(pS.x / max(0.38, 1.0 - 0.38 * max(pS.y, 0.0)), pS.y));
    float sPetalCarve = smoothstep(1.02, 0.70, sShape);
    float sPetalVein  = exp(-sq(pS.x / 0.14)) * smoothstep(-0.85, -0.5, pS.y) * (1.0 - smoothstep(0.60, 0.90, pS.y));
    float sPetalRim   = exp(-sq((sShape - 0.96) / 0.10));

    // Lower pair of graceful curved botanical leaves sweeping outward from stem
    vec2 qL = vec2(au - 0.34, v + 0.42);
    float cl = cos(0.95), sl = sin(0.95);
    vec2 pL = vec2(cl * qL.x - sl * qL.y, sl * qL.x + cl * qL.y);
    // Gentle arch bend along leaf length
    pL.x -= 0.06 * sq(pL.y / 0.28);
    pL /= vec2(0.14, 0.32);
    float lShape = length(pL);
    float leafCarve = smoothstep(1.00, 0.66, lShape);
    float leafVein  = exp(-sq(pL.x / 0.15)) * smoothstep(-0.90, -0.55, pL.y) * (1.0 - smoothstep(0.60, 0.92, pL.y));
    // Delicate herringbone lateral leaf veins
    float latVein = (0.5 + 0.5 * cos((pL.y * 5.5 - abs(pL.x) * 3.8) * PI)) * leafCarve * smoothstep(0.10, 0.28, abs(pL.x));

    // Central raised botanical stem rising from base molding to blossom calyx
    float stem = exp(-sq(u / 0.032)) * smoothstep(-0.84, -0.74, v) * (1.0 - smoothstep(-0.14, -0.04, v));
    // Blossom calyx bud node
    float calyx = exp(-sq(length(vec2(u / 0.09, (v + 0.16) / 0.07))));

    // Combine carved thin recesses (negative) and raised veins/ribs (positive)
    float deepCarve = max(max(cPetalCarve, sPetalCarve * 0.92), max(leafCarve * 0.88, spandrelCarve * 0.90));
    float raisedBot = max(max(cPetalVein, sPetalVein * 0.85), max(leafVein * 0.85, max(stem, calyx)));
    float raisedRim = max(max(cPetalRim, sPetalRim * 0.85), max(archRib, spandrelRim * 0.80));

    float litho = fieldCarve
                - 0.0115 * deepCarve * inArch
                - 0.0095 * spandrelCarve
                + 0.0068 * raisedBot * inArch
                + 0.0052 * raisedRim
                + 0.0020 * latVein * inArch
                + moldings;

    return dFlute + litho * bandMask;
}

// Local physical porcelain wall thickness at point p (for Beer-Lambert transmission)
float localWallThickness(vec3 p) {
    float baseT = vesselBaseThickness(p.y);
    float rel = reliefOffset(p);
    // Guarantee solid porcelain wall (never pierces to zero thickness)
    float minWall = 0.012;
    float effRel = max(rel, minWall - baseT);
    // Solid floor thickening near the base (y < 0.13)
    float floorThick = 0.055 * (1.0 - smoothstep(0.04, 0.13, p.y));
    return clamp(baseT + effRel + floorThick, minWall, 0.11);
}

// ---------- Distance-Only Scene SDF ----------
float mapDist(vec3 p) {
    // Cheap bounding cylinder/box early-out
    vec3 bp = abs(p - vec3(0.0, 0.46, 0.0)) - vec3(0.62, 0.52, 0.62);
    float boxLB = length(max(bp, 0.0)) + min(max(bp.x, max(bp.y, bp.z)), 0.0);
    if (boxLB > 0.22) return boxLB;

    float r = length(p.xz);
    float rOut = vesselOuterRadius(p.y);
    float baseT = vesselBaseThickness(p.y);
    float rel = reliefOffset(p);
    // Clamp carving depth so outer wall never pinches into inner cavity
    float effRel = max(rel, 0.012 - baseT);

    // Outer sculpted surface of the bone-china vessel
    float dOuter = r - (rOut + effRel);
    // Smooth inner cavity surface (starts at floor height y = 0.068)
    float rIn = rOut - baseT;
    float dInnerRad = r - rIn;
    float dInnerFloor = 0.068 - p.y;
    // Smoothly filleted interior cavity: intersection of (r < rIn) and (y > 0.068)
    float dCav = smax(dInnerRad, dInnerFloor, 0.032);

    // Cap vessel top (delicate rounded thin porcelain lip) & grounded base y = 0
    float dTop = p.y - VESSEL_H;
    float dBot = -p.y;
    float dSolid = smax(dOuter, max(dTop, dBot), 0.008);

    // Subtract interior cavity cleanly with tight bevel so thin carved petals stay solid
    float dCup = smax(dSolid, -dCav, 0.0038);

    // Subtle recessed unglazed bisque foot ring underside (y in [0, 0.038])
    float dFootRecess = max(r - 0.235, p.y - 0.022);
    dCup = smax(dCup, -dFootRecess, 0.006);

    return dCup * 0.74;
}

// Material classification at hit point (called once per pixel)
float classifyMat(vec3 p) {
    float r = length(p.xz);
    if (p.y < 0.034 && r > 0.22) return MAT_BISQUE_FOOT;

    float rOut = vesselOuterRadius(p.y);
    float baseT = vesselBaseThickness(p.y);
    float effRel = max(reliefOffset(p), 0.012 - baseT);
    float dOutAbs = abs(r - (rOut + effRel));
    float dInAbs = min(abs(r - (rOut - baseT)), abs(p.y - 0.068));
    if (p.y > 0.055 && dInAbs < dOutAbs) return MAT_PORCELAIN_IN;
    return MAT_PORCELAIN_OUT;
}

// ---------- Raymarch, Normal, Soft Shadow, AO ----------
vec3 calcNormal(vec3 p) {
    const float e = 0.0010;
    vec2 k = vec2(1.0, -1.0);
    return safeNorm(
        k.xyy * mapDist(p + k.xyy * e) +
        k.yyx * mapDist(p + k.yyx * e) +
        k.yxy * mapDist(p + k.yxy * e) +
        k.xxx * mapDist(p + k.xxx * e)
    );
}

float traceScene(vec3 ro, vec3 rd, float tMax) {
    float t = 0.004;
    for (int i = 0; i < 185; i++) {
        float d = mapDist(ro + rd * t);
        if (d < 0.00042) return t;
        t += max(0.00040, d * 0.86);
        if (t > tMax) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMax) {
    float res = 1.0;
    float t = 0.012;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(ro + rd * t);
        res = min(res, clamp(6.0 * h / max(t, 0.01), 0.06, 1.0));
        if (res < 0.065) break;
        t += clamp(h * 0.85, 0.009, 0.16);
        if (t > tMax) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.015 * float(i * i);
        float d = mapDist(p + n * h);
        occ += max(0.0, h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 2.6 * occ, 0.18, 1.0);
}

// Grounded contact shadow on studio bench y = 0
float benchContactShadow(vec3 p, vec3 lDir) {
    float r = length(p.xz);
    float baseContact = smoothstep(0.28, 0.44, r);
    float raySh = calcSoftShadow(p + vec3(0.0, 0.008, 0.0), lDir, 3.2);
    return mix(0.18, 1.0, (0.38 * baseContact + 0.62) * (0.28 + 0.72 * raySh));
}

// ---------- Studio Environment (Softboxes + Negative-Fill Flags) ----------
vec3 studioEnv(vec3 d, vec3 p, float rough) {
    vec3 bg = mix(vec3(0.026, 0.028, 0.034), vec3(0.16, 0.18, 0.21), smoothstep(-0.22, 0.78, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.03 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.055 + rough * 0.84;

    float keyBox = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.56) - 0.52, abs(uv.y + 0.22) - 0.74));
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.22) - 0.16, abs(uv.y - 0.14) - 1.44));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.35) - 0.32, abs(uv.x - 0.12) - 1.60));
    float above = smoothstep(0.04, 0.22, a.y);

    float az = atan(a.z, a.x + 1e-7);
    float leftStrip = exp(-sq((az + 1.16) / (0.11 + rough * 0.48)))
                    * smoothstep(-0.32, 0.04, a.y) * (1.0 - smoothstep(0.46, 0.82, a.y));
    float rightStrip = exp(-sq((az - 0.64) / (0.14 + rough * 0.52)))
                     * smoothstep(-0.26, 0.08, a.y) * (1.0 - smoothstep(0.48, 0.84, a.y));
    float backPanel = exp(-sq((az - 2.62) / (0.28 + rough * 0.56)))
                    * smoothstep(-0.18, 0.10, a.y) * (1.0 - smoothstep(0.55, 0.86, a.y));

    if (uLightMode == 1) {
        vec3 col = bg * (1.0 - 0.82 * negFlag * above);
        col += above * (vec3(1.20) * keyBox + vec3(0.86) * rimStrip);
        col += vec3(0.84) * leftStrip + vec3(0.58) * rightStrip;
        return vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    if (uLightMode == 2) {
        vec3 col = bg * 0.48 * (1.0 - 0.86 * negFlag * above);
        col += vec3(2.70, 2.40, 2.02) * leftStrip + vec3(0.62, 0.76, 0.94) * rightStrip;
        col += above * vec3(0.36, 0.40, 0.46) * keyBox;
        return col;
    }
    if (uLightMode == 3) {
        vec3 col = bg * 0.34 * (1.0 - 0.78 * negFlag * above);
        col += vec3(3.20, 2.60, 1.92) * backPanel + vec3(0.68, 0.80, 1.00) * rightStrip;
        col += above * (vec3(0.28, 0.32, 0.38) * keyBox + vec3(1.85, 1.62, 1.32) * rimStrip);
        return col;
    }

    vec3 col = bg * (1.0 - 0.86 * negFlag * above);
    col += above * (vec3(1.32, 1.28, 1.24) * keyBox + vec3(0.92, 1.08, 1.34) * rimStrip);
    col += vec3(1.06, 1.02, 0.98) * leftStrip + vec3(0.68, 0.78, 0.92) * rightStrip;
    col += vec3(0.88, 0.74, 0.56) * backPanel;
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0012, sq(sq(rough)));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(6.0, (a2 / max(denom, 1e-5)) * ndl / (4.0 * (ndl + 0.12) * (ndv + 0.12)));
}

// ---------- Tier-3 fwidth-Filtered Micro-Detail (Fine Porcelain Glaze Ripples) ----------
float glazeMicroHeight(vec3 p, float fw) {
    float ang = atan(p.x, p.z + 1e-7);
    // Subtle potter's wheel horizontal micro-turning ripples
    float f1 = 1.0 - smoothstep(0.16, 0.90, fw * 140.0);
    float wheel = sin(p.y * 195.0 + 1.4 * sin(ang * 3.0)) * 0.45 * f1;
    // Ultra-fine vitrified porcelain glaze orange-peel micro-undulation
    float f2 = 1.0 - smoothstep(0.12, 0.72, fw * 240.0);
    float peel = (vnoise2(vec2(ang * 42.0, p.y * 78.0)) - 0.5) * 0.42 * f2;
    return wheel + peel;
}

vec3 perturbPorcelainNormal(vec3 p, vec3 n, float rayT, float focal) {
    float fwRaw = min(length(fwidth(p.xy)), 0.06);
    float fw = max(fwRaw, rayT / max(focal * min(uResolution.x, uResolution.y), 1.0));
    float eps = max(0.0011, fw * 0.65);

    float h0 = glazeMicroHeight(p, fw);
    float hx = glazeMicroHeight(p + vec3(eps, 0.0, 0.0), fw);
    float hy = glazeMicroHeight(p + vec3(0.0, eps, 0.0), fw);
    float hz = glazeMicroHeight(p + vec3(0.0, 0.0, eps), fw);

    vec3 grad = vec3((hx - h0) / eps, (hy - h0) / eps, (hz - h0) / eps) * 0.00028;
    grad -= n * dot(grad, n);
    return safeNorm(n - grad);
}

// ---------- Lighting Setup per uLightMode ----------
void getLights(vec3 p, out vec3 lKey, out vec3 keyCol, out vec3 lFill, out vec3 fillCol, out vec3 lRim, out vec3 rimCol) {
    if (uLightMode == 1) {
        lKey    = safeNorm(vec3(-2.1, 3.6, 2.4) - 0.16 * p);
        keyCol  = vec3(0.86);
        lFill   = safeNorm(vec3(2.8, 1.8, 1.4));
        fillCol = vec3(0.24);
        lRim    = safeNorm(vec3(0.5, 2.0, -3.2));
        rimCol  = vec3(0.28);
    } else if (uLightMode == 2) {
        // Grazing raking light revealing 3D fluted ribs & carved botanical relief
        lKey    = safeNorm(vec3(-3.8, 1.05, 0.85) - 0.12 * p);
        keyCol  = vec3(1.68, 1.54, 1.38);
        lFill   = safeNorm(vec3(2.6, 1.5, 1.9));
        fillCol = vec3(0.18, 0.22, 0.28);
        lRim    = safeNorm(vec3(1.2, 1.3, -2.6));
        rimCol  = vec3(0.42, 0.48, 0.58);
    } else if (uLightMode == 3) {
        // Strong warm rear backlight maximizing porcelain translucency & rim glow
        lKey    = safeNorm(vec3(0.12, 1.30, -3.6) - 0.14 * p);
        keyCol  = vec3(2.10, 1.66, 1.18);
        lFill   = safeNorm(vec3(-2.0, 2.2, 2.7));
        fillCol = vec3(0.22, 0.28, 0.36);
        lRim    = safeNorm(vec3(2.2, 1.6, -1.9));
        rimCol  = vec3(0.86, 0.74, 0.58);
    } else {
        // Moody studio hero lighting that lets backlit bone-china glow sing
        lKey    = safeNorm(vec3(-2.2, 3.2, 2.2) - 0.16 * p);
        keyCol  = vec3(0.76, 0.74, 0.72);
        lFill   = safeNorm(vec3(2.7, 1.8, 1.2) - 0.14 * p);
        fillCol = vec3(0.18, 0.22, 0.29);
        lRim    = safeNorm(vec3(0.45, 1.85, -3.2));
        rimCol  = vec3(0.48, 0.50, 0.56);
    }
}

// ---------- Object Shading ----------
vec3 shadeObject(vec3 p, vec3 n, vec3 rd, float matId, float rayT, float focal) {
    vec3 v = -rd;
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float shKey = calcSoftShadow(p + n * 0.004, lKey, 2.8);
    float ao = calcAO(p, n);

    vec3 Ns = n;
    vec3 albedo = vec3(0.88, 0.85, 0.80);
    float roughBase = 0.20;
    float roughCoat = 0.052;
    float coatWeight = 0.78;
    float f0 = 0.046; // porcelain glaze IOR ~ 1.54

    if (matId == MAT_BISQUE_FOOT) {
        // Matte unglazed fine white bisque porcelain foot ring
        float grain = hash31(p * 320.0) - 0.5;
        albedo = vec3(0.64, 0.61, 0.56) * (1.0 + 0.03 * grain);
        roughBase = 0.66;
        coatWeight = 0.04;
        f0 = 0.032;
    } else {
        Ns = perturbPorcelainNormal(p, n, rayT, focal);
        // Subtle warm creamy bone-china glaze variation (balanced exposure for ACES)
        float glazeVar = fbm2(vec2(atan(p.x, p.z + 1e-7) * 4.0, p.y * 8.0));
        albedo = mix(vec3(0.66, 0.63, 0.58), vec3(0.75, 0.72, 0.67), glazeVar);
        if (matId == MAT_PORCELAIN_IN) {
            roughCoat = 0.046;
            coatWeight = 0.85;
        }
    }

    // Neutral-light grayscale mode override
    if (uLightMode == 1) {
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(mix(0.36, 0.50, sat(lum)));
    }

    // Direct studio diffuse lighting
    float ndlKey  = max(dot(Ns, lKey), 0.0);
    float ndlFill = max(dot(Ns, lFill), 0.0);
    float ndlRim  = max(dot(Ns, lRim), 0.0);

    vec3 diff = albedo * (
        keyCol * (ndlKey * shKey) +
        fillCol * (0.42 + 0.58 * ndlFill) +
        rimCol * (0.42 * ndlRim) +
        vec3(0.06, 0.065, 0.075) * (0.55 + 0.45 * Ns.y)
    );

    // ---------- Physical Thickness-Modulated Beer-Lambert Subsurface Transmission ----------
    // Internal warm tungsten/candlelight core inside vessel cavity + rear studio backlight
    float op = smoothstep(0.0, 1.0, sat(uOpen));
    float modeBackScale = 1.0;
    if (uLightMode == 1) modeBackScale = 0.14;       // subtle neutral transmission in grayscale mode
    else if (uLightMode == 2) modeBackScale = 0.28;  // keep raking light dominant while preserving glow
    else if (uLightMode == 3) modeBackScale = 1.65;  // dramatic backlit/rim studio showcase

    // uOpen (0..1) intensifies internal & rear backlight to highlight carved thickness map
    // Baseline at uOpen=0 keeps thick porcelain shaded & glossy ivory while thin petals glow warm amber.
    float backIntensity = mix(0.62, 2.05, op) * modeBackScale;

    // Exact local carved wall thickness (thinnest ~0.012 in carved petals, ~0.052 in raised ribs)
    float thick = localWallThickness(p);

    // Steep bone-china Beer-Lambert optical extinction:
    // Thick porcelain absorbs most transmission so studio shading & softboxes define 3D form;
    // thin carved lithophane petals & lip transmit luminous warm ivory-amber!
    vec3 sigmaT = (uLightMode == 1) ? vec3(52.0) : vec3(44.0, 78.0, 132.0);
    vec3 beerLambert = exp(-thick * sigmaT);

    // Distance falloff from internal warm light source suspended inside the cup cavity
    vec3 innerLightPos = vec3(0.0, 0.48, -0.02);
    vec3 toInner = innerLightPos - p;
    float innerDist2 = dot(toInner, toInner);
    vec3 innerDir = toInner * inversesqrt(max(innerDist2, 1e-6));
    float innerAtten = 1.0 / (0.68 + 1.85 * innerDist2);

    // Warm tungsten-amber internal light color
    vec3 warmBulb = (uLightMode == 1) ? vec3(0.85) : vec3(1.22, 0.80, 0.42);

    vec3 sssGlow = vec3(0.0);
    if (matId == MAT_PORCELAIN_OUT) {
        // Outward transmission through the thin fluted & lithophane-carved porcelain wall
        float throughWall = 0.42 + 0.58 * sat(dot(-Ns, innerDir));
        vec3 rearDir = safeNorm(vec3(0.0, 0.35, -1.0));
        float rearWrap = 0.32 + 0.68 * sat(dot(-rearDir, v));
        float rimThin = smoothstep(0.76, 0.92, p.y); // ultra-thin luminous porcelain lip

        sssGlow = warmBulb * beerLambert * backIntensity * (
            1.15 * innerAtten * throughWall +
            0.34 * rearWrap * (0.40 + 0.60 * rimThin)
        );

        // Focused warm ivory-gold bloom inside the deepest carved botanical petals
        vec3 innerScatter = (uLightMode == 1) ? vec3(0.30) : vec3(1.10, 0.82, 0.44);
        sssGlow += innerScatter * beerLambert * beerLambert * backIntensity * 0.55 * innerAtten;
    } else if (matId == MAT_PORCELAIN_IN) {
        // Interior cavity directly illuminated by the warm internal light source
        float ndlInner = max(dot(Ns, innerDir), 0.0);
        float floorGlow = 0.45 + 0.55 * smoothstep(0.88, 0.15, p.y);
        vec3 cavityLight = warmBulb * backIntensity * innerAtten * (0.32 + 0.72 * ndlInner) * floorGlow;
        sssGlow = albedo * cavityLight * 0.52 + warmBulb * beerLambert * backIntensity * 0.25;
    } else {
        // Subtle warm light bleed into the base foot ring
        sssGlow = warmBulb * beerLambert * backIntensity * 0.12;
    }

    // Specular & studio softbox glossy porcelain clearcoat
    float cosI = sat(dot(Ns, v));
    float Fbase = f0 + (1.0 - f0) * safePow(1.0 - cosI, 5.0);
    float Fcoat = 0.048 + 0.952 * safePow(1.0 - cosI, 5.0);

    vec3 refl = reflect(rd, Ns);
    vec3 envBase = studioEnv(refl, p, roughBase);
    vec3 envCoat = studioEnv(refl, p, roughCoat);

    float specBaseKey = ggxSpec(Ns, v, lKey, roughBase);
    float specCoatKey = ggxSpec(Ns, v, lKey, roughCoat);
    float specCoatRim = ggxSpec(Ns, v, lRim, roughCoat);

    vec3 specDirect = Fbase * keyCol * specBaseKey * shKey
                    + coatWeight * (0.26 + 0.74 * Fcoat) * (keyCol * specCoatKey * shKey + rimCol * specCoatRim * 0.75);
    vec3 specEnv = (Fbase * envBase + coatWeight * Fcoat * envCoat * 0.86) * (0.55 + 0.45 * shKey);

    vec3 col = ao * diff + sssGlow + specDirect + specEnv * ao;

    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return max(col, vec3(0.0));
}

// ---------- Grounded Studio Bench at y = 0 ----------
vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float grain = hash31(p * 225.0) - 0.5;
    vec3 base = (uLightMode == 1) ? vec3(0.22) : vec3(0.145, 0.155, 0.172);
    base *= (1.0 + 0.025 * grain);

    float sh = benchContactShadow(p, lKey);
    float pool = 0.36 + 0.68 * exp(-0.18 * dot(p.xz - vec2(-0.16, 0.14), p.xz - vec2(-0.16, 0.14)));
    float ndl = max(lKey.y, 0.08);
    vec3 diff = base * (keyCol * ndl * (0.24 + 0.76 * sh) + fillCol * 0.30 + vec3(0.09)) * pool;

    // Subtle warm amber light spill transmitted from the glowing porcelain cup onto the studio bench
    float op = smoothstep(0.0, 1.0, sat(uOpen));
    float spillMode = (uLightMode == 1) ? 0.05 : ((uLightMode == 3) ? 1.55 : 1.0);
    float r = length(p.xz);
    float glowRing = exp(-sq((r - 0.42) / 0.36)) * smoothstep(0.26, 0.38, r);
    vec3 spillCol = (uLightMode == 1) ? vec3(0.20) : vec3(0.42, 0.21, 0.065);
    diff += base * spillCol * glowRing * mix(0.65, 2.15, op) * spillMode;

    vec3 refl = reflect(rd, vec3(0.0, 1.0, 0.0));
    float F = 0.024 + 0.976 * safePow(1.0 - sat(-rd.y), 5.0);
    vec3 env = studioEnv(refl, p, 0.60) * F * 0.34 * sh;

    vec3 col = diff + env;
    float fog = smoothstep(3.0, 11.0, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.10) : vec3(0.052, 0.058, 0.070);
    col = mix(col, bg, fog);

    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return max(col, vec3(0.0));
}

// ---------- Camera & Render ----------
void getCamera(out vec3 eye, out vec3 target, out float focal) {
    float drift = (uTime > 0.0) ? (0.045 * sin(uTime * 0.45)) : 0.0;
    if (uCamMode == 1) {
        // ~2.5x macro close-up on the carved botanical lithophane medallion,
        // fluted porcelain ribs, and fine glaze micro-ripples
        eye    = vec3(0.16 + drift * 0.35, 0.55, 1.08);
        target = vec3(0.00, 0.49, 0.34);
        focal  = 4.65;
    } else {
        // Hero 3/4 studio portrait showing the fluted backlit bone-china cup
        // grounded on the bench with its glowing interior rim & botanical relief
        eye    = vec3(0.46 + drift, 0.94, 1.98);
        target = vec3(0.00, 0.43, 0.00);
        focal  = 3.05;
    }
}

vec3 renderSample(vec2 offset) {
    vec3 eye, target;
    float focal;
    getCamera(eye, target, focal);

    vec3 fwd = safeNorm(target - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);

    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - res) / max(1.0, min(res.y, res.x * 0.75));
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float benchT = (rd.y < -0.001) ? min(FAR, -eye.y / rd.y) : FAR;
    float hitT = traceScene(eye, rd, benchT);

    if (hitT > 0.0) {
        vec3 p = eye + rd * hitT;
        vec3 n = calcNormal(p);
        float matId = classifyMat(p);
        return shadeObject(p, n, rd, matId, hitT, focal);
    }

    if (benchT < FAR) {
        vec3 p = eye + rd * benchT;
        return shadeBench(p, rd);
    }

    vec3 bgLow  = (uLightMode == 1) ? vec3(0.10) : vec3(0.052, 0.058, 0.070);
    vec3 bgHigh = (uLightMode == 1) ? vec3(0.05) : vec3(0.024, 0.028, 0.036);
    return mix(bgLow, bgHigh, smoothstep(0.0, 0.45, rd.y));
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    x = max(x, vec3(0.0));
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp(vec3(
        (x.r * (a * x.r + b)) / max(x.r * (c * x.r + d) + e, 1e-5),
        (x.g * (a * x.g + b)) / max(x.g * (c * x.g + d) + e, 1e-5),
        (x.b * (a * x.b + b)) / max(x.b * (c * x.b + d) + e, 1e-5)
    ), 0.0, 1.0);
}

void main() {
    // 2x rotated-grid supersampling
    vec3 c0 = renderSample(vec2(-0.24,  0.18));
    vec3 c1 = renderSample(vec2( 0.24, -0.18));
    vec3 lin = 0.5 * (c0 + c1);

    // Subtle studio vignette
    vec2 q = gl_FragCoord.xy / max(uResolution, vec2(1.0)) - 0.5;
    lin *= (1.0 - 0.16 * dot(q, q));

    vec3 mapped = acesToneMap(lin * 0.90);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
