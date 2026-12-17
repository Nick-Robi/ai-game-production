#version 300 es
// Healed collagen scar ridge with transverse suture cross-hatch marks
// interrupting normal skin furrows and pores, transitioning into thickened
// yellowish-matte keratin callus on a 3D curved palm/forearm skin specimen.
// uOpen (0..1): shifts scar maturity from fresh pinkish-vascular (0) to pale mature collagen (1).
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265;
const float FAR = 18.0;

float sat(float x) { return clamp(x, 0.0, 1.0); }
float sq(float x) { return x * x; }
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-6);
    return min(a, b) - h * h * k * 0.25;
}
float smax(float a, float b, float k) { return -smin(-a, -b, k); }
mat2 rot2(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

vec3 safeNorm(vec3 v) {
    float l = length(v);
    return l > 1e-6 ? v / l : vec3(0.0, 1.0, 0.0);
}

// Hash without sine (adapted from David Hoskins)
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
        p = rot2(0.57) * p * 2.04 + vec2(13.7, -9.2);
        a *= 0.48;
    }
    return s;
}

// Fast 3x3 Voronoi returning (F1, edge distance F2-F1, cell ID)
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
// Anatomical Coordinate System & Shared Tissue Masks
// ---------------------------------------------------------------------------
// Curved palm/hypothenar-to-forearm dermal specimen resting on y = 0.
// Scar runs obliquely across the curved dome; thickened callus occupies the
// +x/+z friction-bearing palm-pad shoulder.

float scarCurveZ(float u) {
    return 0.24 * u + 0.085 * sin(u * 2.55 - 0.35) - 0.03;
}

float scarCurveSlope(float u) {
    return 0.24 + 0.085 * 2.55 * cos(u * 2.55 - 0.35);
}

// Returns vec4(signedDistToScar, alongT 0..1, endTaper, scarCoreMask)
vec4 scarCoords(vec2 uv) {
    // 2-step closest-point refinement along the smooth scar centerline
    float u = clamp(uv.x, -0.82, 0.54);
    for (int i = 0; i < 2; i++) {
        float zc = scarCurveZ(u);
        float dz = scarCurveSlope(u);
        float num = (uv.x - u) + (uv.y - zc) * dz;
        float den = 1.0 + dz * dz;
        u = clamp(u + num / den, -0.82, 0.54);
    }
    float zc = scarCurveZ(u);
    float dz = scarCurveSlope(u);
    vec2 tang = normalize(vec2(1.0, dz));
    vec2 norm = vec2(-tang.y, tang.x);
    vec2 diff = uv - vec2(u, zc);
    float signedD = dot(diff, norm);
    float endDist = length(diff);
    float sDist = (u <= -0.819 || u >= 0.539) ? endDist * (signedD >= 0.0 ? 1.0 : -1.0) : signedD;

    float alongT = sat((u + 0.80) / 1.32);
    float taper = smoothstep(0.0, 0.16, alongT) * smoothstep(1.0, 0.82, alongT);
    // Slight organic width modulation along the healed incision
    float halfW = (0.068 + 0.014 * sin(alongT * 14.0 + 0.7) + 0.008 * cos(alongT * 27.0)) * (0.45 + 0.55 * taper);
    float core = exp(-sq(sDist / max(halfW, 0.015))) * taper;
    return vec4(sDist, alongT, taper, core);
}

// Returns vec2(sutureGroove, sutureDimple)
vec2 sutureMarks(float sDist, float alongT, float taper) {
    // 8 transverse suture tracks spaced organically along the scar
    float freq = 8.2;
    float phase = alongT * freq + 0.18 * sin(alongT * 11.3);
    float idx = floor(phase + 0.5);
    float local = phase - idx;
    float jitter = (hash12(vec2(idx, 3.7)) - 0.5) * 0.14;
    float dt = local - jitter;

    // Only inside active central span of the scar
    float span = smoothstep(0.08, 0.18, alongT) * smoothstep(0.92, 0.80, alongT) * taper;
    // Transverse cross-hatch groove across the scar ridge
    float across = exp(-sq(sDist / 0.115));
    float groove = exp(-sq(dt / 0.115)) * across * span;

    // Paired punctate suture entry/exit dimples flanking the ridge
    float sideOffset = 0.095 + 0.012 * (hash12(vec2(idx, 9.1)) - 0.5);
    float dSide = abs(sDist) - sideOffset;
    float dimple = exp(-(sq(dSide / 0.022) + sq(dt / 0.16))) * span;
    return vec2(groove, dimple);
}

// Thickened yellowish-matte keratin callus mask on the +x/+z palm-pad shoulder
float callusField(vec2 uv) {
    vec2 q = rot2(-0.28) * (uv - vec2(0.56, 0.24));
    float warp = (fbm2(uv * 3.4 + vec2(2.1, -1.3)) - 0.5) * 0.28;
    float r = length(q * vec2(1.05, 1.38)) + warp;
    return 1.0 - smoothstep(0.28, 0.68, r);
}

// Langer-line triangulated skin furrow network (distance-field height, 0..1 where 1 = furrow groove)
float skinFurrows(vec2 uv, float scarSuppress, float callusSuppress) {
    // Slight tension pull perpendicular to the scar
    vec2 w = uv + 0.035 * vec2(vnoise(uv * 3.2) - 0.5, vnoise(uv * 3.2 + 7.4) - 0.5);

    // Primary palmar/forearm Langer crease lines (3 intersecting directional sets)
    vec2 p1 = rot2(0.32) * w;
    vec2 p2 = rot2(-0.74) * w;
    float f1 = abs(sin(p1.y * 34.0 + 1.8 * vnoise(w * 4.5)));
    float f2 = abs(sin(p2.y * 28.0 + 1.5 * vnoise(w * 5.2 + 3.1)));
    float crease1 = pow(max(sat(1.0 - f1), 1e-5), 5.5);
    float crease2 = pow(max(sat(1.0 - f2), 1e-5), 6.0) * 0.72;

    // Secondary Voronoi dermal micro-polygon islands (triangulated skin tiles)
    vec3 vor = voronoiEdge(w * 11.5 + 0.22 * vec2(vnoise(w * 6.0), vnoise(w * 6.0 + 11.0)));
    float polyGroove = 1.0 - smoothstep(0.0, 0.13, vor.y);

    float raw = max(max(crease1, crease2), polyGroove * 0.78);
    // Interrupt completely across the scar and mute inside thick callus
    float mask = (1.0 - smoothstep(0.15, 0.72, scarSuppress)) * (1.0 - 0.86 * smoothstep(0.25, 0.85, callusSuppress));
    return raw * mask;
}

// ---------------------------------------------------------------------------
// Tier 1 & Tier 2: Distance-Only Specimen SDF map(p)
// ---------------------------------------------------------------------------
// Base curved anatomical palm/forearm cushion SDF
float baseSpecimenHeight(vec2 xz) {
    // Elliptical footprint with natural organic palm-pad asymmetry
    vec2 q = xz;
    float palmBulge = 0.08 * exp(-sq((xz.x - 0.42) / 0.52) - sq((xz.y - 0.16) / 0.48));
    float wristTaper = 1.0 - 0.16 * smoothstep(-0.2, -1.05, xz.x);
    vec2 e = vec2(q.x / 1.16, q.y / (0.82 * wristTaper));
    float r2 = dot(e, e);
    float arch = 0.44 * max(0.0, 1.0 - r2);
    // Smooth dome curvature + palm pad mound
    float h = 0.06 + pow(max(arch, 1e-5), 0.72) * 0.56 + palmBulge * smoothstep(1.05, 0.25, r2);
    return h;
}

float map(vec3 p) {
    // Fast bounding sphere/ellipsoid early-out for distant rays
    vec3 bc = p - vec3(0.0, 0.24, 0.0);
    float boundR = length(bc * vec3(0.76, 1.45, 1.02)) - 1.08;
    if (boundR > 0.35) return boundR * 0.72;

    // 1. Macro 3D anatomical specimen cushion grounded at y = 0
    vec2 xz = p.xz;
    float wristTaper = 1.0 - 0.15 * smoothstep(-0.15, -1.05, xz.x);
    vec2 ell = vec2(xz.x / 1.12, xz.y / (0.78 * wristTaper));
    // Subtle organic perimeter undulation
    float perimWarp = 0.025 * sin(atan(ell.y, ell.x + 1e-6) * 3.0 + 0.5)
                    + 0.015 * cos(atan(ell.y, ell.x + 1e-6) * 5.0 - 0.8);
    float rEll = length(ell) - (1.0 + perimWarp);
    float wallDist = rEll * 0.76;

    float topH = baseSpecimenHeight(xz);
    // Smooth tucked base bevel where specimen meets the studio bench (y = 0)
    float dBottom = -p.y;
    float dTop = p.y - topH;

    // Combine top dome, side wall, and flat grounded bottom with smooth anatomical tuck
    float dMacro = smax(dTop, wallDist, 0.18);
    dMacro = smax(dMacro, dBottom, 0.045);

    // Only compute Tier-2 meso displacement near the upper surface
    if (dMacro < 0.14 && p.y > 0.08) {
        float topMask = smoothstep(0.10, 0.26, p.y) * smoothstep(0.02, -0.14, wallDist);
        float maturity = sat(uOpen);

        // Scar ridge + peri-scar retraction trough
        vec4 sc = scarCoords(xz);
        float sDist = sc.x;
        float alongT = sc.y;
        float taper = sc.z;
        float scarCore = sc.w;

        // Fresh scar (uOpen=0) is slightly more raised/hypertrophic; mature (uOpen=1) settles flatter
        float ridgeAmp = mix(0.046, 0.032, maturity);
        float scarRidge = ridgeAmp * scarCore;
        // Subtle depressed peri-scar retraction valley hugging both flanks
        float flankTrough = -0.0085 * exp(-sq((abs(sDist) - 0.095) / 0.038)) * taper;
        // Organic axial irregularity along the scar crest
        float axialBump = 0.004 * (vnoise(vec2(alongT * 18.0, 2.3)) - 0.5) * scarCore;

        // Transverse suture cross-hatch notches & flanking entry dimples
        vec2 sut = sutureMarks(sDist, alongT, taper);
        float sutureDisp = -0.010 * sut.x * mix(1.0, 0.72, maturity)
                           - 0.009 * sut.y * mix(1.0, 0.75, maturity);

        // Thickened hyperkeratotic callus plaque + nodular pressure ridges
        float cal = callusField(xz);
        float calPlaque = 0.026 * smoothstep(0.08, 0.85, cal);
        float calNodules = 0.008 * (fbm2(xz * 6.5 + 1.4) - 0.45) * smoothstep(0.15, 0.85, cal);
        // Shallow dry keratin fissures in the thickest callus core
        vec3 calVor = voronoiEdge(xz * 7.2 + 0.3 * fbm2(xz * 4.0));
        float calCrack = -0.0075 * (1.0 - smoothstep(0.0, 0.09, calVor.y)) * smoothstep(0.45, 0.92, cal);

        // Normal skin primary Langer furrows (interrupted by scar & callus)
        float fur = skinFurrows(xz, scarCore, cal);
        float furDisp = -0.0095 * fur;

        // Subtle major palmar crease arcing near the callus transition
        float palmLineD = abs((xz.x - 0.14) * 0.85 + (xz.y + 0.08) * 0.52 - 0.06 * sin(xz.y * 4.0));
        float palmCrease = -0.012 * exp(-sq(palmLineD / 0.024))
                         * (1.0 - smoothstep(0.15, 0.65, scarCore))
                         * smoothstep(-0.65, 0.45, xz.y);

        float meso = (scarRidge + flankTrough + axialBump + sutureDisp + calPlaque + calNodules + calCrack + furDisp + palmCrease) * topMask;
        dMacro -= meso;
    }

    // Conservative Lipschitz factor for displaced SDF
    return dMacro * 0.62;
}

vec3 calcNormal(vec3 p) {
    const vec2 e = vec2(0.0014, 0.0);
    return safeNorm(vec3(
        map(p + e.xyy) - map(p - e.xyy),
        map(p + e.yxy) - map(p - e.yxy),
        map(p + e.yyx) - map(p - e.yyx)
    ));
}

float trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.004;
    for (int i = 0; i < 160; i++) {
        float d = map(ro + rd * t);
        if (d < 0.0007) return t;
        t += max(0.0006, d * 0.88);
        if (t > maxT) break;
    }
    return -1.0;
}

float calcShadow(vec3 p, vec3 l) {
    float t = 0.014;
    float vis = 1.0;
    for (int i = 0; i < 36; i++) {
        float d = map(p + l * t);
        vis = min(vis, clamp(5.2 * d / max(t, 1e-4), 0.04, 1.0));
        if (vis < 0.05) break;
        t += clamp(d * 0.85, 0.012, 0.18);
        if (t > 2.4) break;
    }
    return vis;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float s = 0.024 * float(i * i);
        float d = map(p + n * s);
        ao -= max(0.0, s - d) / s * (0.20 / float(i));
    }
    return sat(ao);
}

// ---------------------------------------------------------------------------
// Studio Environment: Softboxes + Negative-Fill Flags + Ground Bench
// ---------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough, int lightMode) {
    vec3 base = mix(vec3(0.042, 0.048, 0.058), vec3(0.24, 0.28, 0.33), smoothstep(-0.22, 0.82, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.16, a.y);
    float blur = 0.075 + rough * 0.86;

    // Overhead key softbox + cool side strip + negative-fill black flag
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.52) - 0.62, abs(uv.y + 0.28) - 0.78));
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.28) - 0.18, abs(uv.y - 0.22) - 1.45));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.55) - 0.28, abs(uv.x) - 1.70));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float rimWindow = exp(-sq((az - 2.35) / (0.18 + rough * 0.55)))
                    * smoothstep(-0.20, 0.05, a.y) * (1.0 - smoothstep(0.45, 0.80, a.y));

    if (lightMode == 1) {
        vec3 g = vec3(dot(base, vec3(0.333))) * 0.72;
        g = g * (1.0 - 0.84 * negFlag * above) + above * (1.05 * keyPanel + 0.72 * sideStrip) + 0.55 * rimWindow;
        return g;
    }
    if (lightMode == 2) {
        // Grazing raking setup: muted overhead, strong low side key
        float rake = exp(-sq((az + 1.85) / (0.14 + rough * 0.45)))
                   * smoothstep(-0.08, 0.08, a.y) * (1.0 - smoothstep(0.24, 0.48, a.y));
        return base * 0.42 + vec3(2.65, 2.42, 2.12) * rake + above * vec3(0.45, 0.52, 0.62) * sideStrip;
    }
    if (lightMode == 3) {
        // Backlit / rim light setup: dark front negative fill, bright rear softbox
        float backBox = exp(-sq((az + 1.57) / (0.28 + rough * 0.50)))
                      * smoothstep(-0.05, 0.16, a.y) * (1.0 - smoothstep(0.55, 0.88, a.y));
        return base * 0.38 + vec3(2.75, 2.52, 2.22) * backBox + above * vec3(0.40, 0.46, 0.56) * keyPanel;
    }

    vec3 col = base * 0.78 * (1.0 - 0.86 * negFlag * above);
    col += above * (vec3(1.52, 1.44, 1.34) * keyPanel + vec3(0.96, 1.18, 1.48) * sideStrip);
    col += vec3(0.95, 0.84, 0.72) * rimWindow;
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.008, pow(clamp(rough, 0.06, 0.98), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    return min(4.0, d * ndl / (4.0 * (ndl + 0.15) * (ndv + 0.15)));
}

// Grounded contact shadow on the y = 0 studio bench
float groundShadow(vec3 p, vec3 lightDir) {
    vec2 shift = -lightDir.xz / max(lightDir.y, 0.28) * 0.16;
    vec2 q = p.xz - shift;
    float wristTaper = 1.0 - 0.15 * smoothstep(-0.15, -1.05, q.x);
    vec2 ell = vec2(q.x / 1.13, q.y / (0.79 * wristTaper));
    float d = (length(ell) - 1.0) * 0.76;
    float tight = smoothstep(-0.06, 0.12, d);
    float soft = smoothstep(-0.18, 0.52, d);
    return 0.16 + 0.44 * tight + 0.40 * soft;
}

vec3 benchColor(vec3 p, vec3 lightDir, int lightMode) {
    float grain = hash13(p * 210.0) - 0.5;
    vec3 base = (lightMode == 1) ? vec3(0.165) : vec3(0.15, 0.16, 0.175);
    base *= (1.0 + 0.020 * grain);
    float sh = groundShadow(p, lightDir);
    float pool = 0.46 + 0.54 * exp(-0.15 * dot(p.xz - vec2(-0.35, 0.45), p.xz - vec2(-0.35, 0.45)));
    if (lightMode == 2) pool *= 0.78;
    if (lightMode == 3) pool *= 0.72;
    return base * (0.22 + 0.78 * sh) * pool;
}

// ---------------------------------------------------------------------------
// Tier 3 & Tier 4: Micro-Detail Normal Perturbation & Layered Tissue Shading
// ---------------------------------------------------------------------------
vec3 shadeSpecimen(vec3 p, vec3 n, vec3 rd, float t, float fw) {
    int lightMode = uLightMode;
    float maturity = sat(uOpen);
    vec2 uv = p.xz;

    vec4 sc = scarCoords(uv);
    float sDist = sc.x;
    float alongT = sc.y;
    float taper = sc.z;
    float scarCore = sc.w;
    vec2 sut = sutureMarks(sDist, alongT, taper);
    float cal = callusField(uv);
    float topMask = smoothstep(0.08, 0.22, p.y);

    // fwidth-filtered micro-detail weights (Nyquist safe)
    float microVis1 = 1.0 - smoothstep(0.008, 0.026, fw);
    float microVis2 = 1.0 - smoothstep(0.004, 0.014, fw);

    // 1. Normal skin fine pores + tertiary micro-furrows (suppressed on scar & thick callus)
    float normalSkinMask = (1.0 - smoothstep(0.14, 0.68, scarCore)) * (1.0 - smoothstep(0.28, 0.82, cal)) * topMask;
    vec3 poreVor = voronoiEdge(uv * 28.0 + 0.15 * vnoise(uv * 9.0));
    float porePit = smoothstep(0.26, 0.06, poreVor.x) * smoothstep(0.35, 0.78, poreVor.z) * normalSkinMask * microVis2;
    float microGrid = (1.0 - smoothstep(0.0, 0.16, poreVor.y)) * normalSkinMask * microVis1;

    // 2. Scar parallel collagen tension striations (pore-free!)
    float scarLines = sin(sDist * 210.0 + 2.2 * vnoise(vec2(alongT * 24.0, sDist * 18.0)));
    float scarMicro = (0.5 + 0.5 * scarLines) * scarCore * microVis2;

    // 3. Callus dry matted keratin micro-scales & flaky crack edges
    vec3 calPlate = voronoiEdge(uv * 16.5 + 0.25 * fbm2(uv * 7.5));
    float calEdge = (1.0 - smoothstep(0.0, 0.14, calPlate.y)) * smoothstep(0.25, 0.85, cal) * topMask * microVis1;
    float calGrain = (fbm2(uv * 42.0) - 0.5) * smoothstep(0.20, 0.80, cal) * topMask * microVis2;

    // Analytic tangent-frame micro-normal perturbation
    vec3 upRef = abs(n.y) < 0.95 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 tang = safeNorm(cross(upRef, n));
    vec3 bitang = cross(n, tang);

    float eps = max(0.0022, fw * 0.45);
    float h0 = -0.0038 * porePit - 0.0022 * microGrid + 0.0014 * scarMicro - 0.0034 * calEdge + 0.0028 * calGrain;
    vec2 uvX = uv + tang.xz * eps;
    vec2 uvZ = uv + bitang.xz * eps;

    // Fast finite-difference micro-bump using dominant local features
    float hx = -0.0038 * smoothstep(0.26, 0.06, voronoiEdge(uvX * 28.0 + 0.15 * vnoise(uvX * 9.0)).x) * normalSkinMask * microVis2
               - 0.0034 * (1.0 - smoothstep(0.0, 0.14, voronoiEdge(uvX * 16.5 + 0.25 * fbm2(uvX * 7.5)).y)) * smoothstep(0.25, 0.85, cal) * topMask * microVis1
               + 0.0028 * (fbm2(uvX * 42.0) - 0.5) * smoothstep(0.20, 0.80, cal) * topMask * microVis2;
    float hz = -0.0038 * smoothstep(0.26, 0.06, voronoiEdge(uvZ * 28.0 + 0.15 * vnoise(uvZ * 9.0)).x) * normalSkinMask * microVis2
               - 0.0034 * (1.0 - smoothstep(0.0, 0.14, voronoiEdge(uvZ * 16.5 + 0.25 * fbm2(uvZ * 7.5)).y)) * smoothstep(0.25, 0.85, cal) * topMask * microVis1
               + 0.0028 * (fbm2(uvZ * 42.0) - 0.5) * smoothstep(0.20, 0.80, cal) * topMask * microVis2;

    vec3 nMicro = safeNorm(n - tang * ((hx - h0) / eps) * 0.42 - bitang * ((hz - h0) / eps) * 0.42);

    // -----------------------------------------------------------------------
    // Tissue Albedo, Roughness, Sheen & Subsurface Scattering Parameters
    // -----------------------------------------------------------------------
    float fur = skinFurrows(uv, scarCore, cal);
    float mottle = fbm2(uv * 4.8);
    float fineMottle = fbm2(uv * 16.0 + 5.2);

    // Normal skin: melanin + dermal hemoglobin mottle
    vec3 skinBase = mix(vec3(0.56, 0.35, 0.26), vec3(0.68, 0.46, 0.35), mottle);
    skinBase = mix(skinBase, vec3(0.52, 0.27, 0.22), 0.18 * smoothstep(0.35, 0.85, fineMottle));
    // Furrows and pores slightly deeper/warmer due to trapped bounce light
    skinBase *= (1.0 - 0.18 * fur - 0.22 * porePit);

    // Thickened keratin callus: yellowish-ochre hyperkeratotic horn with dry pale crack rims
    vec3 callusBase = mix(vec3(0.70, 0.57, 0.34), vec3(0.81, 0.71, 0.48), fbm2(uv * 6.0 + 3.1));
    callusBase = mix(callusBase, vec3(0.86, 0.81, 0.68), 0.42 * calEdge); // dry flaky lift
    float calMix = smoothstep(0.14, 0.78, cal) * topMask;

    // Healed scar tissue: uOpen=0 fresh pinkish-vascular -> uOpen=1 pale avascular mature collagen
    vec3 scarFresh = mix(vec3(0.66, 0.29, 0.28), vec3(0.76, 0.41, 0.38), 0.55 * scarCore + 0.25 * fineMottle);
    vec3 scarMature = mix(vec3(0.75, 0.67, 0.60), vec3(0.84, 0.78, 0.71), 0.60 * scarCore + 0.20 * scarMicro);
    vec3 scarBase = mix(scarFresh, scarMature, maturity);

    // Faint vascular halo along the perimeter of a fresh scar, fading to pale rim when mature
    float periHalo = exp(-sq((abs(sDist) - 0.088) / 0.045)) * taper * topMask;
    vec3 haloCol = mix(vec3(0.62, 0.28, 0.26), vec3(0.69, 0.56, 0.49), maturity);

    // Suture cross-hatch & entry dots: darker pink when fresh, pale silvery-ivory when mature
    vec3 sutureCol = mix(vec3(0.54, 0.23, 0.23), vec3(0.82, 0.76, 0.70), maturity);

    vec3 albedo = mix(skinBase, callusBase, calMix);
    albedo = mix(albedo, haloCol, periHalo * mix(0.45, 0.16, maturity));
    float scarBlend = smoothstep(0.12, 0.72, scarCore) * topMask;
    albedo = mix(albedo, scarBase, scarBlend);
    albedo = mix(albedo, sutureCol, sat((sut.x * 0.52 + sut.y * 0.68) * topMask));

    // Roughness & specular coat per tissue
    float rough = mix(0.44, 0.76, calMix);                 // matte callus vs satin normal skin
    rough = mix(rough, mix(0.21, 0.29, maturity), scarBlend); // taut smooth collagen scar
    rough = clamp(rough + 0.10 * fur + 0.12 * calEdge - 0.05 * scarMicro, 0.14, 0.88);

    float coatWeight = mix(0.28, 0.04, calMix);            // sebum sheen on skin, absent on callus
    coatWeight = mix(coatWeight, mix(0.58, 0.36, maturity), scarBlend); // taut glossy scar epidermis
    float coatRough = mix(0.18, 0.26, maturity);

    // Subsurface scattering tint & strength
    vec3 sssTint = mix(vec3(0.86, 0.28, 0.16), vec3(0.52, 0.36, 0.14), calMix);
    sssTint = mix(sssTint, mix(vec3(0.95, 0.24, 0.18), vec3(0.76, 0.52, 0.40), maturity), scarBlend);
    float sssStrength = mix(0.36, 0.14, calMix);
    sssStrength = mix(sssStrength, mix(0.48, 0.22, maturity), scarBlend);

    // -----------------------------------------------------------------------
    // Lighting Modes
    // -----------------------------------------------------------------------
    vec3 keyDir, fillDir;
    vec3 keyCol, fillCol;
    if (lightMode == 1) {
        // Neutral-light grayscale clay with rich sculptural contrast
        keyDir = safeNorm(vec3(-2.6, 3.3, 2.0) - p * 0.22);
        fillDir = safeNorm(vec3(2.8, 1.6, -0.9) - p * 0.18);
        keyCol = vec3(1.06);
        fillCol = vec3(0.24);
        albedo = vec3(0.43) * (1.0 - 0.18 * fur - 0.14 * porePit - 0.12 * calEdge);
        rough = 0.46;
        coatWeight = 0.06;
        sssStrength = 0.0;
    } else if (lightMode == 2) {
        // Grazing raking light
        keyDir = safeNorm(vec3(-3.4, 0.82, 0.75) - p * 0.18);
        fillDir = safeNorm(vec3(2.5, 1.9, -1.2));
        keyCol = vec3(1.92, 1.76, 1.54);
        fillCol = vec3(0.26, 0.32, 0.40);
    } else if (lightMode == 3) {
        // Backlit / rim light
        keyDir = safeNorm(vec3(0.4, 1.55, -3.2) - p * 0.20);
        fillDir = safeNorm(vec3(-2.1, 2.2, 2.0));
        keyCol = vec3(2.02, 1.84, 1.60);
        fillCol = vec3(0.28, 0.32, 0.40);
    } else {
        // Studio hero lighting (sculptural contrast with negative-fill depth)
        float sway = 0.08 * sin(uTime * 0.65);
        keyDir = safeNorm(vec3(-2.6 + sway, 3.5, 2.0) - p * 0.22);
        fillDir = safeNorm(vec3(2.8, 1.65, -0.85) - p * 0.18);
        keyCol = vec3(1.16, 1.10, 1.02);
        fillCol = vec3(0.22, 0.27, 0.35);
    }

    float sh = calcShadow(p + n * 0.004, keyDir);
    float ao = calcAO(p, n);
    vec3 v = -rd;

    float ndl = dot(nMicro, keyDir);
    float ndlDiff = max(ndl, 0.0);
    float ndlFill = max(dot(nMicro, fillDir), 0.0);

    // Dual-layer hemoglobin/melanin subsurface wrap + thin-ridge transmission
    float wrap = sat((ndl + 0.52) / 1.52);
    float backScatter = pow(max(sat(dot(v, -keyDir + n * 0.48)), 1e-5), 2.6) * (0.45 + 0.55 * smoothstep(0.05, 0.52, p.y));
    // Sample thickness approximation along light direction
    float thick = sat(1.0 + map(p - keyDir * 0.14) * 5.2);
    vec3 sss = sssTint * sssStrength * (wrap * (1.0 - ndlDiff) * 0.80 * (0.25 + 0.75 * sh)
             + backScatter * (0.30 + 0.85 * thick) * (lightMode == 3 ? 1.95 : 0.72));

    // Diffuse + sculpted studio hemisphere bounce
    vec3 amb = (lightMode == 1)
        ? vec3(0.11 + 0.09 * max(nMicro.y, 0.0))
        : mix(vec3(0.055, 0.050, 0.058), vec3(0.14, 0.15, 0.17), 0.5 + 0.5 * nMicro.y);
    vec3 diffuse = albedo * (amb + keyCol * ndlDiff * sh + fillCol * ndlFill * 0.65) + sss * keyCol;

    // Specular + Studio Softbox Reflections
    float cosI = sat(dot(nMicro, v));
    float fresnel = 0.028 + 0.972 * pow(max(1.0 - cosI, 1e-5), 5.0);
    vec3 reflDir = reflect(rd, nMicro);
    vec3 env = studioSky(reflDir, p, rough, lightMode);
    vec3 envCoat = studioSky(reflDir, p, coatRough, lightMode);

    float specBase = ggxSpec(nMicro, v, keyDir, rough) * sh;
    float specFill = ggxSpec(nMicro, v, fillDir, rough);
    float specCoat = ggxSpec(nMicro, v, keyDir, coatRough) * sh;

    vec3 spec = fresnel * (env * (0.30 + 0.70 * sh) + keyCol * specBase * 0.78 + fillCol * specFill * 0.50);
    spec += coatWeight * fresnel * (envCoat * (0.28 + 0.72 * sh) * 0.42 + keyCol * specCoat * 0.85);

    // Subtle grazing micro-sheen (velvety stratum corneum rim on normal skin & callus)
    float sheen = pow(max(1.0 - cosI, 1e-5), 3.2) * (0.06 + 0.05 * calMix) * (0.35 + 0.65 * sh);
    vec3 sheenCol = (lightMode == 1) ? vec3(0.65) : mix(vec3(0.82, 0.68, 0.58), vec3(0.88, 0.82, 0.65), calMix);

    vec3 col = max(vec3(0.0), ao * (diffuse + spec + sheen * sheenCol));
    if (lightMode == 1) {
        float l = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(l);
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
        // ~2.5x macro close-up on the scar ridge, suture cross-hatch & callus boundary
        eye = vec3(-0.08 + orbit * 0.4, 1.06, 1.04);
        at = vec3(0.10, 0.43, 0.06);
        focal = 3.05;
    } else {
        // Hero 3/4 anatomical studio framing
        eye = vec3(-0.34 + orbit, 2.28, 2.52);
        at = vec3(0.02, 0.25, 0.02);
        focal = 2.68;
    }

    vec3 fwd = safeNorm(at - eye);
    vec3 right = safeNorm(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    float minRes = max(1.0, min(uResolution.y, uResolution.x * 0.75));
    vec2 uv = (2.0 * (gl_FragCoord.xy + offset) - uResolution) / minRes;
    vec3 rd = safeNorm(focal * fwd + uv.x * right + uv.y * up);

    float groundT = rd.y < -0.002 ? min(FAR, -eye.y / rd.y) : FAR;
    float t = trace(eye, rd, groundT);

    // Continuous hit position for derivative-safe fwidth footprint
    vec3 pHit = eye + rd * (t > 0.0 ? t : min(groundT, FAR));
    float pxEst = (t > 0.0 ? t : groundT) * (2.0 / (focal * minRes));
    float fw = clamp(length(fwidth(pHit.xz)), pxEst * 0.65, pxEst * 5.0);

    vec3 keyDir = (uLightMode == 2) ? safeNorm(vec3(-3.4, 0.82, 0.75))
                : (uLightMode == 3) ? safeNorm(vec3(0.4, 1.55, -3.2))
                : safeNorm(vec3(-2.4, 4.1, 2.2));

    if (t < 0.0) {
        if (groundT >= FAR) {
            vec3 bg = benchColor(vec3(0.0, 0.0, -9.0), keyDir, uLightMode) * 0.68;
            return bg;
        }
        return benchColor(pHit, keyDir, uLightMode);
    }

    vec3 n = calcNormal(pHit);
    return shadeSpecimen(pHit, n, rd, t, fw);
}

void main() {
    // 2x rotated-grid supersampling
    vec3 c0 = renderSample(vec2(-0.24, 0.18));
    vec3 c1 = renderSample(vec2(0.24, -0.18));
    vec3 lin = 0.5 * (c0 + c1);
    vec3 mapped = acesToneMap(lin * 0.94);
    vec3 srgb = pow(max(mapped, vec3(1e-6)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
