#version 300 es
// Anatomically sculpted human maxillary central incisor crown specimen on a
// dark studio stand. Demonstrates horizontal enamel growth ridges (perikymata),
// glossy wet enamel clearcoat, translucent bluish-amber incisal edge halo over
// subtle dentin mamelons, and warm yellow subsurface dentin core.
// uOpen (0..1) reveals a clean sagittal cutaway of enamel, dentin, and pulp.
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
const float MAT_ENAMEL     = 1.0;
const float MAT_ROOT       = 2.0;
const float MAT_CUT_ENAMEL = 3.0;
const float MAT_CUT_DENTIN = 4.0;
const float MAT_PULP       = 5.0;
const float MAT_STAND_BASE = 6.0;
const float MAT_STAND_RING = 7.0;

// ---------- Safe Math & Noise ----------
float sq(float x) { return x * x; }
float sat(float x) { return clamp(x, 0.0, 1.0); }
float safePow(float x, float e) { return pow(max(x, 0.0), e); }
vec3 safeNorm(vec3 v) { return v * inversesqrt(max(dot(v, v), 1e-12)); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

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
    float s = 0.0, a = 0.54;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        s += a * vnoise2(p);
        p = m * p * 2.04 + vec2(11.3, -7.8);
        a *= 0.48;
    }
    return s;
}

// ---------- Tooth Local Space ----------
// Specimen stands upright on a sleek studio pedestal; tooth local y in [-0.24, 0.96]
// centered around world y = 0.60 (CEJ at local y ~ 0.0, incisal edge at local y ~ 0.92).
vec3 toToothSpace(vec3 p) {
    vec3 q = p - vec3(0.0, 0.62, 0.0);
    // Subtle anatomical labial inclination and photographic 3/4 poise
    q.yz = rot2(0.06) * q.yz;
    q.xz = rot2(-0.14) * q.xz;
    return q;
}

// Scalloped Cementoenamel Junction (CEJ) height in tooth local space:
// curves cervically (lower) on labial/lingual (+-z), incisally (higher) on mesial/distal (+-x)
float cejHeight(vec3 q) {
    float ang = atan(q.z, q.x + 1e-7);
    return 0.015 + 0.068 * cos(2.0 * ang) + 0.010 * sin(ang);
}

// Anatomical Maxillary Central Incisor Outer Shell SDF (crown + root neck)
// Local space: x = mesial(-)/distal(+), y = cervical(0) to incisal(+0.92), z = lingual(-)/labial(+)
float toothOuterSDF(vec3 q) {
    // Vertical normalized coordinate along crown: 0 at CEJ, 1 at incisal edge
    float t = sat((q.y + 0.04) / 0.96);

    // Mesiodistal half-width: tapers gently at root neck, broadens to proximal contact points
    float wRoot = mix(0.165, 0.245, smoothstep(-0.28, 0.02, q.y));
    float wCrown = mix(0.245, 0.365, smoothstep(0.0, 0.62, t))
                 * (1.0 - 0.06 * smoothstep(0.72, 1.0, t));
    float halfW = (q.y < 0.0) ? wRoot : wCrown;

    // Slight anatomical mesial/distal asymmetry (distoincisal corner is slightly more rounded)
    float xBias = 0.014 * smoothstep(0.35, 1.0, t);
    float qx = q.x + xBias;

    // Labiolingual thickness: full rounded cingulum cervically, tapering to chisel incisal edge
    float dRoot = mix(0.155, 0.235, smoothstep(-0.28, 0.02, q.y));
    float dCrown = mix(0.245, 0.056, safePow(t, 1.28))
                 + 0.036 * exp(-sq((t - 0.16) / 0.17)); // cervical bulge / cingulum fullness
    float halfD = (q.y < 0.0) ? dRoot : dCrown;

    // Slight labial arch curve (labial face convex forward, incisal edge slightly lingual of bulge)
    float zCenter = 0.032 * sin(t * PI) - 0.022 * t * t;
    float qz = q.z - zCenter;

    // Superellipse cross-section: gently squared-oval labial face, narrower lingual taper
    float lingualTaper = mix(1.0, 0.84, smoothstep(0.0, -halfD, qz) * smoothstep(-0.02, 0.55, t));
    vec2 uv = vec2(qx / max(halfW * lingualTaper, 0.04), qz / max(halfD, 0.035));

    // Rounded rectangularity increases toward incisal edge
    float sqPow = mix(2.05, 2.75, smoothstep(0.15, 0.85, t));
    float rNorm = safePow(safePow(abs(uv.x), sqPow) + safePow(abs(uv.y), sqPow), 1.0 / sqPow);
    float dRad = (rNorm - 1.0) * min(halfW * lingualTaper, halfD) * 0.86;

    // Lingual fossa scoop (concave back face framed by mesial/distal marginal ridges + cingulum)
    float fossaMask = smoothstep(0.0, -0.04, qz)
                    * smoothstep(0.24, 0.42, t) * (1.0 - smoothstep(0.84, 0.96, t))
                    * exp(-sq(qx / max(halfW * 0.58, 0.05)));
    dRad += 0.042 * fossaMask;

    // Subtle labial developmental lobes (3 vertical convexities separated by 2 faint grooves)
    float labialMask = smoothstep(0.02, 0.09, qz) * smoothstep(0.08, 0.28, t) * (1.0 - smoothstep(0.90, 1.0, t));
    float lobes = 0.0068 * cos(qx * 16.5) * exp(-sq(qx / 0.30));
    dRad -= lobes * labialMask;

    // Subtle CEJ cervical collar step (enamel slightly overhangs cementum root by ~0.008)
    float cejY = cejHeight(q);
    float enamelStep = 0.0075 * smoothstep(cejY - 0.025, cejY + 0.028, q.y);
    dRad -= enamelStep;

    // Incisal edge cap (gently arched, distoincisal corner slightly lower/more rounded)
    float incisalArc = 0.915 - 0.032 * sq(qx / 0.34) - 0.018 * smoothstep(0.05, 0.34, qx);
    float dTop = q.y - incisalArc;
    // Root base cap hidden inside stand collar
    float dBot = -0.26 - q.y;

    float dShell = smax(dRad, max(dTop, dBot), 0.042);

    // Delicate 3D Meso Perikymata horizontal enamel growth bands on labial & proximal enamel
    // Gently arched horizontally (avoiding steep U-dips) with subtle glass-smooth enamel amplitude
    float aboveCEJ = q.y - cejY;
    float periMask = smoothstep(0.025, 0.11, aboveCEJ)
                   * (1.0 - smoothstep(0.68, 0.86, aboveCEJ))
                   * smoothstep(-0.02, 0.08, qz);
    if (periMask > 0.001) {
        float periY = max(q.y - 0.020 * sq(q.x / 0.34), 0.0);
        float phase = periY * 72.0 + 7.5 * safePow(periY, 0.65);
        float ridge = sin(phase);
        float modW = 0.80 + 0.20 * sin(periY * 17.0 + 1.1);
        dShell -= 0.00038 * ridge * modW * periMask;
    }

    return dShell;
}

// Inner Dentin Core SDF (with scalloped dentin mamelons beneath the incisal enamel)
float dentinCoreSDF(vec3 q) {
    float cejY = cejHeight(q);
    float aboveCEJ = max(q.y - cejY, 0.0);
    // Enamel thickness: 0 at CEJ, ~0.068 mid-crown, thickest ~0.115 at incisal edge
    float t = sat(aboveCEJ / 0.90);
    float enamelThick = mix(0.004, 0.064, smoothstep(0.0, 0.35, t))
                      + 0.042 * smoothstep(0.55, 1.0, t);

    // Three subtle scalloped dentin mamelons along the incisal border of the dentin core
    float mamWave = 0.022 * (0.5 + 0.5 * cos(q.x * 23.0)) * exp(-sq(q.x / 0.28));
    float dOuter = toothOuterSDF(q);
    float dIncisalCut = q.y - (0.785 - 0.028 * sq(q.x / 0.32) + mamWave);

    // Below CEJ, dentin fills the entire root interior (thin cementum layer only)
    float inset = (q.y < cejY) ? 0.008 : enamelThick;
    return smax(dOuter + inset, dIncisalCut, 0.030);
}

// Recessed Central Pulp Chamber + Pulp Horns + Root Canal SDF
float pulpChamberSDF(vec3 q) {
    // Two slender mesial & distal pulp horns rising toward y ~ 0.48
    float hornSep = 0.095;
    float hornBoost = 0.055 * exp(-sq((abs(q.x) - hornSep) / 0.048));
    float topY = 0.42 + hornBoost;

    // Taper from root canal (radius ~ 0.032) up to wider pulp chamber (x ~ 0.135, z ~ 0.078)
    float u = sat((q.y + 0.22) / 0.68);
    float rx = mix(0.030, 0.132, smoothstep(0.18, 0.78, u)) * (1.0 - 0.18 * smoothstep(0.82, 1.0, u));
    float rz = mix(0.030, 0.072, smoothstep(0.18, 0.72, u)) * (1.0 - 0.35 * smoothstep(0.75, 1.0, u));

    float zOff = 0.012 * sin(u * PI);
    vec2 r = vec2(q.x / max(rx, 0.02), (q.z - zOff) / max(rz, 0.02));
    float dRad = (length(r) - 1.0) * min(rx, rz);
    float dCap = max(q.y - topY, -0.24 - q.y);
    return smax(dRad, dCap, 0.022);
}

// Sagittal cutaway plane position controlled by uOpen (0 = intact, 1 = clean midline sagittal cut)
float cutawayPlaneX() {
    float op = sat(uOpen);
    return mix(0.55, -0.012, smoothstep(0.0, 1.0, op));
}

// Studio Specimen Stand SDF (grounded solidly on y = 0)
vec2 standSDF(vec3 p) {
    float r = length(p.xz);
    // Broad matte dark-slate circular base disc (y in [0, 0.072])
    float dBase = max(r - 0.50, max(p.y - 0.072, -p.y));
    // Chamfer top rim of base
    dBase = smax(dBase, (r + p.y * 1.4) - 0.585, 0.008);

    // Tapered gunmetal pedestal stem (y in [0.06, 0.345])
    float stemR = mix(0.205, 0.148, sat((p.y - 0.07) / 0.27));
    float dStem = max(r - stemR, max(p.y - 0.345, 0.055 - p.y));
    float dBody = smin(dBase, dStem, 0.016);

    // Sleek metallic specimen mounting collar cradling the root neck (y in [0.34, 0.41])
    float dCollar = max(r - 0.172, max(p.y - 0.410, 0.338 - p.y));
    // Subtle chamfer on collar
    dCollar = smax(dCollar, abs(p.y - 0.374) + (r - 0.164) * 0.65 - 0.044, 0.005);

    if (dCollar < dBody) return vec2(dCollar, MAT_STAND_RING);
    return vec2(dBody, MAT_STAND_BASE);
}

// Distance-only Scene SDF
float mapDist(vec3 p) {
    // Cheap bounding box early-out
    vec3 bp = abs(p - vec3(0.0, 0.80, 0.0)) - vec3(0.66, 0.86, 0.66);
    float boxLB = length(max(bp, 0.0)) + min(max(bp.x, max(bp.y, bp.z)), 0.0);
    if (boxLB > 0.25) return boxLB;

    vec2 st = standSDF(p);

    vec3 q = toToothSpace(p);
    float dTooth = toothOuterSDF(q);

    // Apply sagittal cutaway when uOpen > 0.01
    if (uOpen > 0.01) {
        float cutX = cutawayPlaneX();
        float dCutPlane = q.x - cutX;
        dTooth = smax(dTooth, dCutPlane, 0.004);
        // Carve recessed 3D pulp chamber cavity on the exposed sagittal plane
        float dPulp = pulpChamberSDF(q);
        dTooth = smax(dTooth, -dPulp, 0.006);
    }

    return min(st.x, dTooth * 0.82);
}

// Material classification at hit point (called once per pixel)
float classifyMat(vec3 p) {
    vec2 st = standSDF(p);
    vec3 q = toToothSpace(p);
    float dOuter = toothOuterSDF(q);
    float dTooth = dOuter;
    float dCutPlane = -10.0;
    float dPulp = 10.0;

    if (uOpen > 0.01) {
        float cutX = cutawayPlaneX();
        dCutPlane = q.x - cutX;
        dTooth = smax(dOuter, dCutPlane, 0.004);
        dPulp = pulpChamberSDF(q);
        dTooth = smax(dTooth, -dPulp, 0.006);
    }

    if (st.x < dTooth * 0.82 + 0.001) return st.y;

    if (uOpen > 0.01) {
        // Inside recessed pulp chamber wall?
        if (-dPulp > max(dOuter, dCutPlane) - 0.004) return MAT_PULP;
        // On sagittal cut face?
        if (dCutPlane > dOuter - 0.004) {
            float dDent = dentinCoreSDF(q);
            float cejY = cejHeight(q);
            return (dDent > 0.0 && q.y > cejY) ? MAT_CUT_ENAMEL : MAT_CUT_DENTIN;
        }
    }

    float cejY = cejHeight(q);
    return (q.y >= cejY) ? MAT_ENAMEL : MAT_ROOT;
}

// ---------- Raymarch, Normal, Soft Shadow, AO ----------
vec3 calcNormal(vec3 p) {
    const float e = 0.0011;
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
    for (int i = 0; i < 168; i++) {
        float d = mapDist(ro + rd * t);
        if (d < 0.00048) return t;
        t += max(0.00045, d * 0.88);
        if (t > tMax) break;
    }
    return -1.0;
}

float calcSoftShadow(vec3 ro, vec3 rd, float tMax) {
    float res = 1.0;
    float t = 0.014;
    for (int i = 0; i < 36; i++) {
        float h = mapDist(ro + rd * t);
        res = min(res, clamp(6.0 * h / max(t, 0.01), 0.04, 1.0));
        if (res < 0.045) break;
        t += clamp(h * 0.85, 0.010, 0.16);
        if (t > tMax) break;
    }
    return res;
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.016 * float(i * i);
        float d = mapDist(p + n * h);
        occ += max(0.0, h - d) * sca;
        sca *= 0.65;
    }
    return clamp(1.0 - 2.7 * occ, 0.16, 1.0);
}

// Grounded contact shadow on studio bench y = 0
float benchContactShadow(vec3 p, vec3 lDir) {
    float r = length(p.xz);
    float baseContact = smoothstep(0.46, 0.64, r);
    float raySh = calcSoftShadow(p + vec3(0.0, 0.008, 0.0), lDir, 3.2);
    return mix(0.20, 1.0, (0.35 * baseContact + 0.65) * (0.28 + 0.72 * raySh));
}

// ---------- Procedural Studio Environment (Softboxes + Negative-Fill Flags) ----------
vec3 studioEnv(vec3 d, vec3 p, float rough) {
    vec3 bg = mix(vec3(0.036, 0.040, 0.048), vec3(0.20, 0.23, 0.27), smoothstep(-0.22, 0.78, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.03 * p.y, 0.06 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.055 + rough * 0.82;

    // Large crisp left-overhead softbox (gives iconic wet enamel catchlight)
    float keyBox = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.56) - 0.52, abs(uv.y + 0.22) - 0.72));
    // Tall cool right rim strip light
    float rimStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.18) - 0.16, abs(uv.y - 0.12) - 1.42));
    // Negative-fill black flag carving dark sculptural contrast into glossy enamel
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.38) - 0.30, abs(uv.x - 0.15) - 1.55));
    float above = smoothstep(0.04, 0.22, a.y);

    float az = atan(a.z, a.x + 1e-7);
    // Vertical studio strip softboxes on flanks for crisp curved tooth reflections
    float leftStrip = exp(-sq((az + 1.15) / (0.11 + rough * 0.48)))
                    * smoothstep(-0.35, 0.02, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));
    float rightStrip = exp(-sq((az - 0.65) / (0.14 + rough * 0.52)))
                     * smoothstep(-0.28, 0.06, a.y) * (1.0 - smoothstep(0.48, 0.84, a.y));
    float backPanel = exp(-sq((az - 2.65) / (0.26 + rough * 0.56)))
                    * smoothstep(-0.18, 0.12, a.y) * (1.0 - smoothstep(0.55, 0.86, a.y));

    if (uLightMode == 1) {
        vec3 col = bg * (1.0 - 0.82 * negFlag * above);
        col += above * (vec3(1.22) * keyBox + vec3(0.88) * rimStrip);
        col += vec3(0.85) * leftStrip + vec3(0.58) * rightStrip;
        return vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    if (uLightMode == 2) {
        vec3 col = bg * 0.55 * (1.0 - 0.84 * negFlag * above);
        col += vec3(2.65, 2.38, 2.05) * leftStrip + vec3(0.65, 0.78, 0.96) * rightStrip;
        col += above * vec3(0.42, 0.45, 0.50) * keyBox;
        return col;
    }
    if (uLightMode == 3) {
        vec3 col = bg * 0.42 * (1.0 - 0.76 * negFlag * above);
        col += vec3(3.10, 2.65, 2.15) * backPanel + vec3(0.70, 0.84, 1.06) * rightStrip;
        col += above * (vec3(0.35, 0.40, 0.46) * keyBox + vec3(1.90, 1.72, 1.50) * rimStrip);
        return col;
    }

    vec3 col = bg * (1.0 - 0.86 * negFlag * above);
    col += above * (vec3(1.42, 1.38, 1.32) * keyBox + vec3(0.98, 1.15, 1.42) * rimStrip);
    col += vec3(1.12, 1.09, 1.04) * leftStrip + vec3(0.72, 0.82, 0.96) * rightStrip;
    col += vec3(0.82, 0.75, 0.66) * backPanel;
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

// ---------- Tier-3 fwidth-Filtered Micro-Detail (Fine Perikymata & Enamel Prism Texture) ----------
float enamelMicroHeight(vec3 q, float fw) {
    float cejY = cejHeight(q);
    float aboveCEJ = max(q.y - cejY, 0.0);
    float mask = smoothstep(0.01, 0.07, aboveCEJ) * (1.0 - smoothstep(0.76, 0.90, aboveCEJ));
    if (mask <= 0.001) return 0.0;

    // Fine secondary horizontal perikymata striations (gentle horizontal arch, high frequency)
    float periY = max(q.y - 0.020 * sq(q.x / 0.34), 0.0);
    float ph1 = periY * 148.0 + 14.0 * safePow(periY, 0.62) + 0.40 * vnoise2(vec2(q.x * 10.0, periY * 14.0));
    float f1 = 1.0 - smoothstep(0.18, 0.95, fw * 140.0);
    float h = sin(ph1) * 0.55 * f1;

    // Ultra-fine vertical enamel prism / craze micro-grain (only visible in close-up)
    float f2 = 1.0 - smoothstep(0.12, 0.75, fw * 240.0);
    h += (vnoise2(vec2(q.x * 95.0, periY * 24.0)) - 0.5) * 0.25 * f2;
    return h * mask;
}

vec3 perturbEnamelNormal(vec3 p, vec3 q, vec3 n, float rayT, float focal) {
    float fwRaw = min(length(fwidth(q.xy)), 0.06);
    float fw = max(fwRaw, rayT / max(focal * min(uResolution.x, uResolution.y), 1.0));
    float eps = max(0.0012, fw * 0.65);

    float h0 = enamelMicroHeight(q, fw);
    float hx = enamelMicroHeight(q + vec3(eps, 0.0, 0.0), fw);
    float hy = enamelMicroHeight(q + vec3(0.0, eps, 0.0), fw);

    vec3 grad = vec3((hx - h0) / eps, (hy - h0) / eps, 0.0) * 0.00032;
    grad -= n * dot(grad, n);
    return safeNorm(n - grad);
}

// ---------- Lighting Setup per uLightMode ----------
void getLights(vec3 p, out vec3 lKey, out vec3 keyCol, out vec3 lFill, out vec3 fillCol, out vec3 lRim, out vec3 rimCol) {
    if (uLightMode == 1) {
        lKey    = safeNorm(vec3(-2.1, 3.8, 2.4) - 0.16 * p);
        keyCol  = vec3(0.86);
        lFill   = safeNorm(vec3(2.8, 1.8, 1.4));
        fillCol = vec3(0.24);
        lRim    = safeNorm(vec3(0.6, 2.0, -3.2));
        rimCol  = vec3(0.28);
    } else if (uLightMode == 2) {
        // Grazing raking light across labial perikymata ridges
        lKey    = safeNorm(vec3(-3.8, 1.15, 0.95) - 0.12 * p);
        keyCol  = vec3(1.72, 1.56, 1.38);
        lFill   = safeNorm(vec3(2.5, 1.5, 1.9));
        fillCol = vec3(0.22, 0.26, 0.32);
        lRim    = safeNorm(vec3(1.3, 1.2, -2.6));
        rimCol  = vec3(0.42, 0.48, 0.58);
    } else if (uLightMode == 3) {
        // Strong backlight illuminating incisal translucency & dentin core
        lKey    = safeNorm(vec3(0.15, 1.45, -3.6) - 0.14 * p);
        keyCol  = vec3(1.98, 1.70, 1.38);
        lFill   = safeNorm(vec3(-2.0, 2.2, 2.7));
        fillCol = vec3(0.30, 0.37, 0.48);
        lRim    = safeNorm(vec3(2.4, 1.6, -1.9));
        rimCol  = vec3(0.78, 0.72, 0.64);
    } else {
        // Hero studio lighting (balanced exposure so wet enamel clearcoat pops without clipping)
        lKey    = safeNorm(vec3(-2.3, 3.5, 2.4) - 0.18 * p);
        keyCol  = vec3(0.95, 0.91, 0.86);
        lFill   = safeNorm(vec3(2.7, 1.9, 1.1) - 0.14 * p);
        fillCol = vec3(0.24, 0.29, 0.36);
        lRim    = safeNorm(vec3(0.75, 1.85, -3.1));
        rimCol  = vec3(0.42, 0.46, 0.54);
    }
}

// ---------- Shading ----------
vec3 shadeObject(vec3 p, vec3 n, vec3 rd, float matId, float rayT, float focal) {
    vec3 q = toToothSpace(p);
    vec3 v = -rd;
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float shKey = calcSoftShadow(p + n * 0.004, lKey, 2.8);
    float ao = calcAO(p, n);

    vec3 albedo = vec3(0.55);
    float roughBase = 0.24;
    float roughCoat = 0.055;
    float coatWeight = 0.0;
    float metal = 0.0;
    float f0 = 0.04;
    float sssAmt = 0.0;
    vec3 sssTint = vec3(1.0, 0.76, 0.42);
    vec3 Ns = n;

    if (matId == MAT_ENAMEL) {
        Ns = perturbEnamelNormal(p, q, n, rayT, focal);

        float cejY = cejHeight(q);
        float aboveCEJ = max(q.y - cejY, 0.0);
        float tCrown = sat(aboveCEJ / 0.88);

        // Local optical thickness of translucent enamel over the warm yellow dentin core
        float dDent = max(dentinCoreSDF(q), 0.0);
        // Incisal edge region where enamel extends beyond dentin mamelons (thin, opalescent!)
        float incisalZone = smoothstep(0.64, 0.88, tCrown) * smoothstep(0.025, 0.092, dDent);
        // Very tip incisal halo (internal reflection of warm wavelengths along the chisel edge)
        float incisalHalo = exp(-sq((tCrown - 0.962) / 0.045)) * smoothstep(0.025, 0.085, dDent);

        // Beer-Lambert enamel transmission toward the warm yellow dentin core beneath:
        // Thin cervical enamel lets saturated warm golden-ochre dentin shine through;
        // thicker mid-crown enamel scatters cooler pearlescent ivory-white.
        vec3 dentinCoreCol = mix(vec3(0.65, 0.45, 0.20), vec3(0.74, 0.60, 0.36), smoothstep(0.0, 0.55, tCrown));
        vec3 enamelScatter = vec3(0.68, 0.67, 0.64);
        // Higher extinction in blue/green than red -> warm dentin peeks strongly through cervical enamel
        vec3 T_enamel = exp(-dDent * vec3(8.5, 12.5, 18.0));
        vec3 crownCol = mix(enamelScatter, dentinCoreCol, T_enamel * 0.94);

        // Distinct opalescent bluish-slate translucency in the dentin-free incisal third
        // (Rayleigh scattering of blue light by hydroxyapatite crystallites against dark oral backdrop)
        vec3 opalBlue = vec3(0.32, 0.43, 0.56);
        crownCol = mix(crownCol, opalBlue, 0.72 * incisalZone);

        // Warm amber-gold incisal edge halo right along the very tip bevel
        vec3 amberHalo = vec3(0.88, 0.56, 0.22);
        crownCol = mix(crownCol, amberHalo, 0.62 * incisalHalo);

        // Subtle organic enamel mineralization mottling
        float minVar = fbm2(vec2(q.x * 9.0, q.y * 7.5));
        crownCol *= mix(0.95, 1.04, minVar);

        albedo = crownCol;
        roughBase = 0.20;
        roughCoat = 0.044; // glossy wet enamel clearcoat
        coatWeight = 0.82;
        f0 = 0.056; // hydroxyapatite IOR ~ 1.62
        sssAmt = mix(0.42, 0.76, incisalZone);
        sssTint = mix(vec3(1.0, 0.74, 0.36), vec3(0.96, 0.64, 0.28), incisalZone);
    } else if (matId == MAT_ROOT) {
        // Matte yellowish-ivory cementum root neck
        float grain = fbm2(vec2(atan(q.z, q.x + 1e-7) * 5.0, q.y * 22.0));
        albedo = mix(vec3(0.68, 0.55, 0.36), vec3(0.77, 0.65, 0.45), grain);
        roughBase = 0.52;
        roughCoat = 0.24;
        coatWeight = 0.12;
        f0 = 0.032;
        sssAmt = 0.30;
        sssTint = vec3(0.96, 0.68, 0.34);
    } else if (matId == MAT_CUT_ENAMEL) {
        // Exposed sagittal enamel layer with delicate Striae of Retzius incremental growth arcs
        float cejY = cejHeight(q);
        float dDent = max(dentinCoreSDF(q), 0.0);
        float retzius = 0.5 + 0.5 * sin((q.y - cejY) * 52.0 - dDent * 95.0);
        albedo = mix(vec3(0.74, 0.79, 0.84), vec3(0.89, 0.89, 0.87), 0.55 + 0.45 * retzius);
        // Crisp bright DEJ boundary highlight
        float dejLine = exp(-sq(dDent / 0.008));
        albedo = mix(albedo, vec3(0.95, 0.88, 0.72), 0.35 * dejLine);
        roughBase = 0.16;
        roughCoat = 0.05;
        coatWeight = 0.65;
        f0 = 0.055;
        sssAmt = 0.55;
        sssTint = vec3(0.86, 0.88, 0.94);
    } else if (matId == MAT_CUT_DENTIN) {
        // Exposed sagittal warm yellow dentin core with fine radial dentinal tubule striations
        float ang = atan(q.y - 0.18, q.z + 1e-7);
        float tubules = 0.5 + 0.5 * sin(ang * 44.0 + 3.0 * vnoise2(q.yz * 18.0));
        float distPulp = max(pulpChamberSDF(q), 0.0);
        // Slightly warmer, more translucent circumpulpal dentin near the pulp chamber
        vec3 innerDent = vec3(0.78, 0.54, 0.24);
        vec3 outerDent = vec3(0.89, 0.73, 0.42);
        albedo = mix(innerDent, outerDent, smoothstep(0.0, 0.14, distPulp));
        albedo *= mix(0.92, 1.05, tubules);
        roughBase = 0.34;
        roughCoat = 0.14;
        coatWeight = 0.28;
        f0 = 0.04;
        sssAmt = 0.48;
        sssTint = vec3(1.0, 0.68, 0.26);
    } else if (matId == MAT_PULP) {
        // Recessed vascular pinkish-crimson pulp chamber & root canal tissue
        float vasc = fbm2(q.yz * 28.0 + vec2(4.2, -2.1));
        albedo = mix(vec3(0.38, 0.075, 0.085), vec3(0.64, 0.18, 0.19), vasc);
        roughBase = 0.22;
        roughCoat = 0.07;
        coatWeight = 0.55;
        f0 = 0.042;
        sssAmt = 0.36;
        sssTint = vec3(0.95, 0.18, 0.16);
    } else if (matId == MAT_STAND_RING) {
        // Brushed warm-gunmetal / satin titanium mounting collar
        float brush = hash31(vec3(p.x * 40.0, p.y * 360.0, p.z * 40.0)) - 0.5;
        albedo = vec3(0.56, 0.54, 0.51) * (1.0 + 0.04 * brush);
        roughBase = 0.26;
        metal = 0.85;
        f0 = 0.55;
    } else {
        // MAT_STAND_BASE: matte anodized dark-slate studio specimen pedestal
        float grain = hash31(p * 260.0) - 0.5;
        albedo = vec3(0.11, 0.12, 0.135) * (1.0 + 0.04 * grain);
        roughBase = 0.42;
        metal = 0.28;
        f0 = 0.05;
    }

    // Neutral-light grayscale mode override
    if (uLightMode == 1) {
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        if (matId >= MAT_STAND_BASE) {
            albedo = vec3(mix(0.16, 0.34, sat(lum)));
        } else {
            albedo = vec3(mix(0.32, 0.48, sat(lum * 1.25)));
        }
        sssTint = vec3(0.88);
        sssAmt *= 0.20;
        metal *= 0.35;
    }

    // Direct + wrapped SSS lighting
    float ndlKey = dot(Ns, lKey);
    float ndlFill = max(dot(Ns, lFill), 0.0);
    float ndlRim = max(dot(Ns, lRim), 0.0);
    float diffKey = max(ndlKey, 0.0);

    float wrapKey = sat((ndlKey + 0.45) / 1.45);
    vec3 sssTerm = sssAmt * sssTint * keyCol * (0.20 * sq(wrapKey) * (0.35 + 0.65 * shKey));

    // Backlit transmission through thin incisal enamel & dentin core (dramatic in uLightMode == 3)
    float backDot = sat(dot(-lKey, v));
    float fresnelRim = safePow(1.0 - sat(dot(Ns, v)), 2.8);
    float backBoost = (uLightMode == 3) ? 1.65 : 0.28;
    // Measure actual 3D thickness along light direction via mapDist!
    float probeD = mapDist(p - lKey * 0.18);
    float thinness = sat(1.0 + probeD * 5.2);
    vec3 backSSS = sssAmt * sssTint * keyCol * backBoost
                 * (0.28 + 0.72 * backDot) * (0.35 + 0.65 * fresnelRim) * (0.35 + 0.65 * thinness);

    vec3 diff = albedo * (1.0 - 0.85 * metal) * (
        keyCol * (diffKey * shKey) +
        fillCol * (0.45 + 0.55 * ndlFill) +
        rimCol * (0.42 * ndlRim) +
        vec3(0.08, 0.088, 0.10) * (0.55 + 0.45 * Ns.y)
    );

    // Dual-lobe Fresnel specular + crisp wet enamel clearcoat
    float cosI = sat(dot(Ns, v));
    vec3 F0vec = mix(vec3(f0), albedo, metal);
    vec3 F = F0vec + (vec3(1.0) - F0vec) * safePow(1.0 - cosI, 5.0);
    float Fcoat = 0.048 + 0.952 * safePow(1.0 - cosI, 5.0);

    vec3 refl = reflect(rd, Ns);
    vec3 envBase = studioEnv(refl, p, roughBase);
    vec3 envCoat = studioEnv(refl, p, roughCoat);

    float specBaseKey = ggxSpec(Ns, v, lKey, roughBase);
    float specCoatKey = ggxSpec(Ns, v, lKey, roughCoat);
    float specCoatRim = ggxSpec(Ns, v, lRim, roughCoat);

    vec3 specDirect = F * keyCol * specBaseKey * shKey
                    + coatWeight * (0.28 + 0.72 * Fcoat) * (keyCol * specCoatKey * shKey + rimCol * specCoatRim * 0.75);
    vec3 specEnv = (F * envBase + coatWeight * Fcoat * envCoat * 0.85) * (0.58 + 0.42 * shKey);

    vec3 col = ao * (diff + sssTerm + backSSS) + specDirect + specEnv * ao;

    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
    }
    return max(col, vec3(0.0));
}

// Studio bench surface at y = 0
vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 lKey, keyCol, lFill, fillCol, lRim, rimCol;
    getLights(p, lKey, keyCol, lFill, fillCol, lRim, rimCol);

    float grain = hash31(p * 220.0) - 0.5;
    vec3 base = (uLightMode == 1) ? vec3(0.23) : vec3(0.17, 0.185, 0.205);
    base *= (1.0 + 0.024 * grain);

    float sh = benchContactShadow(p, lKey);
    float pool = 0.40 + 0.68 * exp(-0.18 * dot(p.xz - vec2(-0.20, 0.15), p.xz - vec2(-0.20, 0.15)));
    float ndl = max(lKey.y, 0.08);
    vec3 diff = base * (keyCol * ndl * (0.26 + 0.74 * sh) + fillCol * 0.34 + vec3(0.11)) * pool;

    vec3 refl = reflect(rd, vec3(0.0, 1.0, 0.0));
    float F = 0.024 + 0.976 * safePow(1.0 - sat(-rd.y), 5.0);
    vec3 env = studioEnv(refl, p, 0.64) * F * 0.34 * sh;

    vec3 col = diff + env;
    float fog = smoothstep(3.0, 11.0, length(p.xz));
    vec3 bg = (uLightMode == 1) ? vec3(0.105) : vec3(0.072, 0.080, 0.094);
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
        // ~2.5x macro close-up on labial enamel perikymata, wet clearcoat & incisal bluish-amber halo
        eye    = vec3(0.26 + drift * 0.35, 1.24, 1.28);
        target = vec3(0.01, 1.15, 0.06);
        focal  = 4.65;
    } else {
        // Hero 3/4 studio portrait of full sculpted incisor crown on its specimen stand
        eye    = vec3(0.72 + drift, 1.44, 2.52);
        target = vec3(0.0, 0.80, 0.0);
        focal  = 3.15;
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

    // Subtle dark studio backdrop sweep gradient above horizon
    vec3 bgLow  = (uLightMode == 1) ? vec3(0.105) : vec3(0.072, 0.080, 0.094);
    vec3 bgHigh = (uLightMode == 1) ? vec3(0.055) : vec3(0.036, 0.042, 0.052);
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

    vec3 mapped = acesToneMap(lin * 0.88);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
