#version 300 es
// 3D sculpted human lip/vermilion specimen showing the crisp raised vermilion
// border (Cupid's bow white roll) transitioning sharply from fine-pored
// keratinized perioral skin to thin, hemoglobin-rich vermilion tissue with
// deep vertical moisture-sensitive fissures and glossy saliva film.
// uOpen (0..1): transitions from hydrated glossy lip (0) to dry deeply fissured chapped lip (1).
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
        p = rot2(0.58) * p * 2.03 + vec2(11.4, -7.8);
        a *= 0.48;
    }
    return s;
}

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
// Lip Anatomical Contours & C2-Smooth Vermilion Coordinates
// ---------------------------------------------------------------------------
// -z = superior (philtrum / Cupid's bow), +z = inferior (lower lip / chin)
// x in [-0.84, +0.84] = oral commissure span

const float LIP_SPAN = 0.84;

// Smooth C2 span envelope (zero slope at |x| = LIP_SPAN)
float spanProfile(float x) {
    float t = clamp(abs(x) / LIP_SPAN, 0.0, 1.0);
    float s = 1.0 - t * t;
    return s * s; // C1/C2 smooth bell, no infinite derivative at commissures
}

float cleftZ(float x) {
    float nx = clamp(x / LIP_SPAN, -1.2, 1.2);
    return 0.012
         + 0.032 * exp(-sq(x / 0.18))
         - 0.020 * exp(-sq((abs(x) - 0.42) / 0.25))
         - 0.022 * sq(min(abs(nx), 1.0));
}

float upperBorderZ(float x) {
    float env = spanProfile(x);
    float bow = 0.32 * env
              - 0.072 * exp(-sq(x / 0.135)) * env
              + 0.048 * exp(-sq((abs(x) - 0.22) / 0.14)) * env;
    return cleftZ(x) - max(bow, 0.0);
}

float lowerBorderZ(float x) {
    float env = spanProfile(x);
    float arc = 0.40 * env - 0.014 * exp(-sq(x / 0.16)) * env;
    return cleftZ(x) + max(arc, 0.0);
}

struct LipFields {
    float vermilionMask;   // 1 inside vermilion, 0 on perioral skin
    float upperMask;       // 1 on upper vermilion
    float lowerMask;       // 1 on lower vermilion
    float upBell;          // C2 smooth pillow profile on upper lip
    float loBell;          // C2 smooth pillow profile on lower lip
    float whiteRoll;       // crisp raised vermilion border ridge
    float cleftDepth;      // interlabial cleft mask
    float uUpper;          // 0 at upper border, 1 at cleft
    float uLower;          // 0 at cleft, 1 at lower border
    float spanEnv;         // smooth commissure envelope
};

LipFields evalLipFields(vec2 xz) {
    LipFields lf;
    float x = xz.x;
    float z = xz.y;
    float ax = abs(x) / LIP_SPAN;
    lf.spanEnv = spanProfile(x);

    float zc = cleftZ(x);
    float zu = upperBorderZ(x);
    float zl = lowerBorderZ(x);

    float upH = max(zc - zu, 0.04);
    float loH = max(zl - zc, 0.04);

    lf.uUpper = sat((z - zu) / upH);
    lf.uLower = sat((z - zc) / loH);

    // Smooth C2 pillow bells (zero slope at borders, bounded gradient everywhere)
    float tUp = clamp((z - 0.5 * (zu + zc)) / (0.5 * upH), -1.0, 1.0);
    float tLo = clamp((z - 0.5 * (zc + zl)) / (0.5 * loH), -1.0, 1.0);
    lf.upBell = sq(1.0 - tUp * tUp) * smoothstep(1.0, 0.72, ax);
    lf.loBell = sq(1.0 - tLo * tLo) * smoothstep(1.0, 0.70, ax);

    // Sharp optical vermilion transition for shading (does not create SDF cliff!)
    float inSpan = smoothstep(0.99, 0.88, ax);
    float inUpper = smoothstep(zu - 0.016, zu + 0.016, z) * smoothstep(zc + 0.014, zc - 0.014, z) * inSpan;
    float inLower = smoothstep(zc - 0.014, zc + 0.014, z) * smoothstep(zl + 0.022, zl - 0.022, z) * inSpan;
    lf.upperMask = inUpper;
    lf.lowerMask = inLower;
    lf.vermilionMask = sat(inUpper + inLower);

    // Crisp raised white roll hugging the upper Cupid's bow border + subtle lower rim
    float dUp = abs(z - zu);
    float dLo = abs(z - zl);
    float upperRoll = exp(-sq(dUp / 0.032)) * smoothstep(0.92, 0.55, ax);
    float lowerRoll = exp(-sq(dLo / 0.042)) * smoothstep(0.86, 0.42, ax) * 0.36;
    lf.whiteRoll = sat(upperRoll + lowerRoll);

    // Smooth C2 interlabial cleft valley
    float dCleft = abs(z - zc);
    lf.cleftDepth = exp(-sq(dCleft / 0.052)) * smoothstep(1.02, 0.74, ax);

    return lf;
}

// Smooth C1/C2 radial-vertical lip fissures (bounded gradient for clean raymarching)
// Returns vec2(fissureDepth 0..1, liftedShoulder 0..1)
vec2 lipFissures(vec2 xz, LipFields lf, float dry) {
    float zc = cleftZ(xz.x);
    float dz = xz.y - zc;
    // Fan coordinates organically outward toward oral commissures
    float fanX = xz.x * (1.0 + 0.36 * abs(dz)) + 0.036 * sin(xz.y * 4.8 + xz.x * 2.0);
    float warp = (vnoise(vec2(fanX * 5.2, xz.y * 3.8)) - 0.5) * 0.12;
    float p1 = (fanX * 14.0 + warp * 7.5) * 2.0 * PI;
    float p2 = (fanX * 26.0 - warp * 5.5 + 1.4 * vnoise(vec2(fanX * 8.0, xz.y * 6.0))) * 2.0 * PI;

    // Smooth cosine troughs (C-infinity smooth, zero derivative kinks)
    float c1 = 0.5 + 0.5 * cos(p1);
    float c2 = 0.5 + 0.5 * cos(p2);

    float mod1 = 0.55 + 0.45 * vnoise(vec2(fanX * 4.2, 1.7));
    float mod2 = 0.40 + 0.60 * vnoise(vec2(fanX * 7.5, 5.3));

    // Sharpen smoothly as lip dries (uOpen 0 -> 1)
    float exp1 = mix(2.2, 4.6, dry);
    float exp2 = mix(2.4, 5.0, dry);
    float g1 = pow(max(c1, 1e-5), exp1) * mod1;
    float g2 = pow(max(c2, 1e-5), exp2) * mod2 * 0.52;

    // Smoothly enveloped inside the plump lip pillows, fading cleanly at borders & cleft
    float bodyEnv = sat(lf.upBell * 0.80 + lf.loBell) * (1.0 - 0.55 * lf.cleftDepth);
    float depth = max(g1 * (1.0 + 0.35 * dry * mod1), g2) * bodyEnv;

    // Slightly raised curled dry ridge shoulders flanking the deep fissures when chapped
    float shoulder = pow(max(4.0 * c1 * (1.0 - c1), 1e-5), 2.0) * mod1 * dry * bodyEnv;
    return vec2(sat(depth), sat(shoulder));
}

// Perioral skin fine Langer furrows (outside the vermilion border)
float perioralFurrows(vec2 xz, float vermilionMask) {
    vec2 w = xz + 0.022 * vec2(vnoise(xz * 4.2) - 0.5, vnoise(xz * 4.2 + 8.3) - 0.5);
    vec2 p1 = rot2(0.42) * w;
    vec2 p2 = rot2(-0.62) * w;
    float c1 = pow(max(0.5 + 0.5 * cos(p1.y * 56.0 + 1.4 * vnoise(w * 5.5)), 1e-5), 3.5);
    float c2 = pow(max(0.5 + 0.5 * cos(p2.y * 48.0 + 1.2 * vnoise(w * 6.0 + 4.0)), 1e-5), 3.8) * 0.65;
    return max(c1, c2) * (1.0 - smoothstep(0.05, 0.50, vermilionMask));
}

// ---------------------------------------------------------------------------
// Tier 1 & Tier 2: Distance-Only C2-Smooth 3D Sculpted Lip SDF map(p)
// ---------------------------------------------------------------------------
float surfaceHeight(vec2 xz) {
    // 1. Base orbicularis-oris anatomical cushion
    vec2 e = vec2(xz.x / 1.18, xz.y / 0.90);
    float r2 = dot(e, e);
    float arch = max(0.0, 1.0 - r2);
    float baseH = 0.05 + pow(max(arch, 1e-5), 0.78) * 0.35;
    // Soft mentolabial hollow below lower lip (+z)
    float mento = -0.036 * exp(-sq((xz.y - 0.62) / 0.18) - sq(xz.x / 0.58));

    float domeMask = smoothstep(0.98, 0.22, r2);
    float dry = sat(uOpen);
    LipFields lf = evalLipFields(xz);

    // 2. Organic orbicularis-oris outer slope (blends lip volume naturally into perioral skin)
    float zc = cleftZ(xz.x);
    float zu = upperBorderZ(xz.x);
    float zl = lowerBorderZ(xz.x);
    float outerMound = 0.088 * exp(-sq((xz.y - (zc + 0.04)) / 0.44) - sq(xz.x / 0.74));

    // 3. Sculpted Upper Lip Pillow + Central Labial Tubercle (C2 smooth)
    float plump = mix(1.0, 0.86, dry);
    float tubercle = 0.048 * exp(-sq(xz.x / 0.20) - sq((xz.y - (zc - 0.11)) / 0.11)) * lf.spanEnv;
    float upBody = (0.125 * lf.upBell + tubercle) * plump;

    // 4. Sculpted Plump Lower Lip Pillow (bilobed fullness, C2 smooth)
    float bilobe = 1.0 + 0.14 * exp(-sq((abs(xz.x) - 0.22) / 0.24)) - 0.06 * exp(-sq(xz.x / 0.10));
    float loBody = 0.172 * lf.loBell * bilobe * plump;

    // 5. Philtral Columns & Central Philtral Dimple above Cupid's Bow
    float aboveBow = smoothstep(zu + 0.03, zu - 0.11, xz.y) * smoothstep(zu - 0.44, zu - 0.16, xz.y);
    float philCol = 0.028 * exp(-sq((abs(xz.x) - 0.21) / 0.09)) * aboveBow;
    float philDimple = -0.024 * exp(-sq(xz.x / 0.13)) * aboveBow;

    // 6. Crisp Raised Vermilion Border (White Roll along Cupid's Bow)
    float whiteRollH = 0.022 * lf.whiteRoll;

    // 7. Smooth Recessed Interlabial Cleft + Oral Commissure Pockets
    float cleftH = -0.074 * lf.cleftDepth;
    float commPocket = -0.028 * exp(-sq((abs(xz.x) - LIP_SPAN * 0.94) / 0.11) - sq((xz.y - zc) / 0.095));

    // 8. Real 3D Vertical Moisture-Sensitive Vermilion Fissures
    vec2 fiss = lipFissures(xz, lf, dry);
    float fissAmp = mix(0.011, 0.027, dry);
    float fissH = -fissAmp * fiss.x + 0.0065 * fiss.y;

    // 9. Subtle Perioral Skin Furrows
    float skinFur = -0.0036 * perioralFurrows(xz, lf.vermilionMask);

    return baseH + (mento + outerMound + upBody + loBody + philCol + philDimple
         + whiteRollH + cleftH + commPocket + fissH + skinFur) * domeMask;
}

float map(vec3 p) {
    // Generous conservative ellipsoid prune far outside the specimen
    vec3 bc = p - vec3(0.0, 0.30, 0.0);
    float boundR = length(bc * vec3(0.72, 1.25, 0.92)) - 1.18;
    if (boundR > 0.45) return boundR * 0.72;

    vec2 xz = p.xz;
    vec2 ell = vec2(xz.x / 1.14, xz.y / 0.86);
    float ang = atan(ell.y, ell.x + 1e-6);
    float perimWarp = 0.018 * cos(ang * 2.0) + 0.012 * sin(ang * 3.0);
    float wallDist = (length(ell) - (1.0 + perimWarp)) * 0.78;

    // Continuous C2 surface height with zero branch discontinuities
    float topH = surfaceHeight(xz);
    float dTop = (p.y - topH) * 0.38; // tight Lipschitz scale for cleft & deep fissures
    float dMacro = smax(dTop, wallDist, 0.14);
    dMacro = smax(dMacro, -p.y, 0.042);

    return dMacro;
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
    for (int i = 0; i < 190; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00055) return t;
        t += max(0.00045, d * 0.85);
        if (t > maxT) break;
    }
    return -1.0;
}

float calcShadow(vec3 p, vec3 l) {
    float t = 0.014;
    float vis = 1.0;
    for (int i = 0; i < 40; i++) {
        float d = map(p + l * t);
        vis = min(vis, clamp(5.2 * d / max(t, 1e-4), 0.04, 1.0));
        if (vis < 0.05) break;
        t += clamp(d * 0.84, 0.010, 0.15);
        if (t > 2.4) break;
    }
    return vis;
}

float calcAO(vec3 p, vec3 n) {
    float ao = 1.0;
    for (int i = 1; i <= 4; i++) {
        float s = 0.022 * float(i * i);
        float d = map(p + n * s);
        ao -= max(0.0, s - d) / s * (0.22 / float(i));
    }
    return sat(ao);
}

// ---------------------------------------------------------------------------
// Studio Environment: Softboxes + Negative-Fill Flags + Ground Bench
// ---------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough, int lightMode) {
    vec3 base = mix(vec3(0.036, 0.040, 0.050), vec3(0.20, 0.24, 0.29), smoothstep(-0.22, 0.82, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.02 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.15, a.y);
    float blur = 0.055 + rough * 0.86;

    // Crisp studio overhead softbox + side specular strip + dark negative-fill flag
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.45) - 0.56, abs(uv.y + 0.24) - 0.70));
    float sideStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.22) - 0.16, abs(uv.y - 0.18) - 1.40));
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y - 1.48) - 0.30, abs(uv.x) - 1.65));
    float above = smoothstep(0.04, 0.24, a.y);

    float az = atan(a.z, a.x + 1e-6);
    float rimWindow = exp(-sq((az - 2.38) / (0.16 + rough * 0.52)))
                    * smoothstep(-0.18, 0.06, a.y) * (1.0 - smoothstep(0.45, 0.78, a.y));

    if (lightMode == 1) {
        vec3 g = vec3(dot(base, vec3(0.333))) * 0.72;
        g = g * (1.0 - 0.84 * negFlag * above) + above * (1.08 * keyPanel + 0.72 * sideStrip) + 0.52 * rimWindow;
        return g;
    }
    if (lightMode == 2) {
        float rake = exp(-sq((az + 1.88) / (0.14 + rough * 0.44)))
                   * smoothstep(-0.08, 0.08, a.y) * (1.0 - smoothstep(0.24, 0.48, a.y));
        return base * 0.40 + vec3(2.65, 2.40, 2.12) * rake + above * vec3(0.42, 0.48, 0.58) * sideStrip;
    }
    if (lightMode == 3) {
        float backBox = exp(-sq((az + 1.57) / (0.26 + rough * 0.48)))
                      * smoothstep(-0.05, 0.16, a.y) * (1.0 - smoothstep(0.55, 0.88, a.y));
        return base * 0.36 + vec3(2.80, 2.55, 2.25) * backBox + above * vec3(0.36, 0.42, 0.52) * keyPanel;
    }

    vec3 col = base * 0.78 * (1.0 - 0.86 * negFlag * above);
    col += above * (vec3(1.62, 1.54, 1.44) * keyPanel + vec3(1.02, 1.24, 1.56) * sideStrip);
    col += vec3(0.98, 0.86, 0.72) * rimWindow;
    return col;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.01);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.004, pow(clamp(rough, 0.05, 0.98), 4.0));
    float d = a2 / (PI * sq(ndh * ndh * (a2 - 1.0) + 1.0));
    return min(5.5, d * ndl / (4.0 * (ndl + 0.14) * (ndv + 0.14)));
}

float groundShadow(vec3 p, vec3 lightDir) {
    vec2 shift = -lightDir.xz / max(lightDir.y, 0.28) * 0.17;
    vec2 q = p.xz - shift;
    vec2 ell = vec2(q.x / 1.15, q.y / 0.87);
    float d = (length(ell) - 1.0) * 0.78;
    float tight = smoothstep(-0.06, 0.12, d);
    float soft = smoothstep(-0.18, 0.52, d);
    return 0.14 + 0.44 * tight + 0.42 * soft;
}

vec3 benchColor(vec3 p, vec3 lightDir, int lightMode) {
    float grain = hash13(p * 210.0) - 0.5;
    vec3 base = (lightMode == 1) ? vec3(0.165) : vec3(0.15, 0.16, 0.175);
    base *= (1.0 + 0.020 * grain);
    float sh = groundShadow(p, lightDir);
    float pool = 0.46 + 0.54 * exp(-0.15 * dot(p.xz - vec2(-0.32, 0.45), p.xz - vec2(-0.32, 0.45)));
    if (lightMode == 2) pool *= 0.76;
    if (lightMode == 3) pool *= 0.70;
    return base * (0.22 + 0.78 * sh) * pool;
}

// ---------------------------------------------------------------------------
// Tier 3 & Tier 4: Micro-Detail (Pores, Dry Flakes, Saliva Film) & Shading
// ---------------------------------------------------------------------------
vec3 shadeLip(vec3 p, vec3 n, vec3 rd, float fw) {
    int lightMode = uLightMode;
    float dry = sat(uOpen);
    float wet = 1.0 - dry;
    vec2 xz = p.xz;

    LipFields lf = evalLipFields(xz);
    vec2 fiss = lipFissures(xz, lf, dry);
    float topMask = smoothstep(0.07, 0.20, p.y);
    float verm = lf.vermilionMask * topMask;
    float perioral = (1.0 - verm) * topMask;

    // Nyquist-safe fwidth micro-detail visibility
    float microVis1 = 1.0 - smoothstep(0.007, 0.024, fw);
    float microVis2 = 1.0 - smoothstep(0.0035, 0.013, fw);

    // 1. Perioral keratinized skin: fine pores & micro-furrows (stop sharply at white roll!)
    vec3 poreVor = voronoiEdge(xz * 34.0 + 0.14 * vnoise(xz * 10.0));
    float pores = smoothstep(0.24, 0.05, poreVor.x) * smoothstep(0.32, 0.80, poreVor.z) * perioral * microVis2;
    float skinGrid = (1.0 - smoothstep(0.0, 0.15, poreVor.y)) * perioral * microVis1;

    // 2. Dry flaky micro-scales on chapped vermilion (emerge strongly with uOpen -> 1)
    vec3 flakeVor = voronoiEdge(xz * vec2(22.0, 17.0) + 0.25 * fbm2(xz * 8.0));
    float flakeEdge = (1.0 - smoothstep(0.0, 0.16, flakeVor.y)) * smoothstep(0.28, 0.82, flakeVor.z);
    float dryFlakes = flakeEdge * dry * verm * (1.0 - 0.65 * lf.cleftDepth) * microVis1;
    float flakePeel = smoothstep(0.45, 0.90, flakeVor.z) * smoothstep(0.18, 0.02, flakeVor.y) * dry * verm * microVis1;

    // 3. Fine longitudinal vermilion micro-striations & glossy saliva micro-ripple
    float fineStriation = sin(xz.x * 165.0 + 2.5 * vnoise(xz * 14.0)) * 0.5 + 0.5;
    float wetMicro = (vnoise(xz * 26.0 + vec2(0.0, uTime * 0.15)) - 0.5) * wet * verm * microVis2;

    // Tangent-frame micro-normal perturbation
    vec3 upRef = abs(n.y) < 0.95 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 tang = safeNorm(cross(upRef, n));
    vec3 bitang = cross(n, tang);
    float eps = max(0.0020, fw * 0.45);

    float h0 = -0.0032 * pores - 0.0018 * skinGrid + 0.0042 * dryFlakes + 0.0012 * fineStriation * verm * microVis2 + 0.0008 * wetMicro;
    vec2 xzX = xz + tang.xz * eps;
    vec2 xzZ = xz + bitang.xz * eps;

    float hx = -0.0032 * smoothstep(0.24, 0.05, voronoiEdge(xzX * 34.0 + 0.14 * vnoise(xzX * 10.0)).x) * perioral * microVis2
               + 0.0042 * (1.0 - smoothstep(0.0, 0.16, voronoiEdge(xzX * vec2(22.0, 17.0) + 0.25 * fbm2(xzX * 8.0)).y)) * dry * verm * microVis1
               + 0.0012 * (0.5 + 0.5 * sin(xzX.x * 165.0 + 2.5 * vnoise(xzX * 14.0))) * verm * microVis2;
    float hz = -0.0032 * smoothstep(0.24, 0.05, voronoiEdge(xzZ * 34.0 + 0.14 * vnoise(xzZ * 10.0)).x) * perioral * microVis2
               + 0.0042 * (1.0 - smoothstep(0.0, 0.16, voronoiEdge(xzZ * vec2(22.0, 17.0) + 0.25 * fbm2(xzZ * 8.0)).y)) * dry * verm * microVis1
               + 0.0012 * (0.5 + 0.5 * sin(xzZ.x * 165.0 + 2.5 * vnoise(xzZ * 14.0))) * verm * microVis2;

    vec3 nMicro = safeNorm(n - tang * ((hx - h0) / eps) * 0.40 - bitang * ((hz - h0) / eps) * 0.40);
    // Saliva film smooths micro-roughness on hydrated lips, creating liquid clearcoat highlights
    vec3 nCoat = safeNorm(mix(n, nMicro, mix(0.20, 0.88, dry)));

    // -----------------------------------------------------------------------
    // Tissue Optics: Perioral Skin -> White Roll -> Hemoglobin-Rich Vermilion
    // -----------------------------------------------------------------------
    float mottle = fbm2(xz * 5.2);
    float fineMottle = fbm2(xz * 18.0 + 4.1);

    // Richer, natural keratinized perioral skin
    vec3 skinBase = mix(vec3(0.49, 0.30, 0.22), vec3(0.62, 0.41, 0.31), mottle);
    skinBase = mix(skinBase, vec3(0.46, 0.24, 0.20), 0.16 * fineMottle);
    skinBase *= (1.0 - 0.18 * pores - 0.12 * skinGrid);

    // Pale collagenous white-roll rim right at the vermilion border
    vec3 whiteRollCol = mix(skinBase, vec3(0.74, 0.57, 0.48), 0.38);

    // Thin, hemoglobin-rich vermilion tissue (superficial capillary bed)
    vec3 vermFresh = mix(vec3(0.48, 0.11, 0.13), vec3(0.62, 0.19, 0.20), 0.46 + 0.38 * mottle);
    // Deeper venous crimson near the interlabial cleft and inside deep fissures
    vec3 vermDeep = vec3(0.20, 0.032, 0.048);
    vec3 vermCol = mix(vermFresh, vermDeep, sat(0.66 * lf.cleftDepth + 0.60 * fiss.x * mix(0.65, 1.15, dry)));
    // Slightly paler, dehydrated muted rose-mauve when chapped, with lifted keratin flakes
    vec3 vermDryTint = mix(vec3(0.46, 0.18, 0.19), vec3(0.58, 0.27, 0.27), mottle);
    vermCol = mix(vermCol, mix(vermDryTint, vermDeep, sat(0.60 * lf.cleftDepth + 0.74 * fiss.x)), dry * 0.65);
    // Dry lifted whitish-buff dead keratin scales on chapped lip ridges
    vec3 flakeCol = vec3(0.74, 0.56, 0.52);
    vermCol = mix(vermCol, flakeCol, sat((dryFlakes * 0.64 + flakePeel * 0.56 + fiss.y * 0.38) * dry));

    vec3 albedo = mix(skinBase, whiteRollCol, lf.whiteRoll * (1.0 - verm * 0.55));
    albedo = mix(albedo, vermCol, verm);

    // Roughness & Glossy Saliva Film Clearcoat
    float baseRough = mix(0.46, mix(0.24, 0.64, dry), verm);
    baseRough = clamp(baseRough + 0.14 * dryFlakes + 0.08 * pores, 0.14, 0.86);

    // Saliva film concentrates near the wet-line (cleft) and pools inside hydrated fissures
    float wetLine = exp(-sq(lf.uLower / 0.64)) * lf.lowerMask + exp(-sq((1.0 - lf.uUpper) / 0.58)) * lf.upperMask;
    float salivaPool = sat(0.48 + 0.52 * wetLine + 0.35 * fiss.x) * wet * verm;
    float coatWeight = mix(0.14, 0.94 * salivaPool + 0.05 * dry, verm);
    float coatRough = mix(0.24, mix(0.062, 0.44, dry), verm);

    // Rich crimson hemoglobin SSS on vermilion vs warm dermal SSS on perioral skin
    vec3 sssTint = mix(vec3(0.82, 0.26, 0.16), vec3(0.96, 0.13, 0.12), verm);
    float sssStrength = mix(0.30, mix(0.54, 0.34, dry), verm);

    // -----------------------------------------------------------------------
    // Lighting Modes
    // -----------------------------------------------------------------------
    vec3 keyDir, fillDir;
    vec3 keyCol, fillCol;
    if (lightMode == 1) {
        keyDir = safeNorm(vec3(-2.6, 3.2, 2.0) - p * 0.22);
        fillDir = safeNorm(vec3(2.8, 1.6, -0.9) - p * 0.18);
        keyCol = vec3(1.06);
        fillCol = vec3(0.24);
        albedo = vec3(0.43) * (1.0 - 0.20 * lf.cleftDepth - 0.18 * fiss.x - 0.12 * pores);
        baseRough = 0.44;
        coatWeight = 0.06;
        sssStrength = 0.0;
    } else if (lightMode == 2) {
        keyDir = safeNorm(vec3(-3.3, 0.85, 0.85) - p * 0.18);
        fillDir = safeNorm(vec3(2.4, 1.9, -1.2));
        keyCol = vec3(1.94, 1.78, 1.56);
        fillCol = vec3(0.25, 0.31, 0.40);
    } else if (lightMode == 3) {
        keyDir = safeNorm(vec3(0.35, 1.50, -3.2) - p * 0.20);
        fillDir = safeNorm(vec3(-2.0, 2.2, 2.0));
        keyCol = vec3(2.04, 1.86, 1.62);
        fillCol = vec3(0.26, 0.32, 0.40);
    } else {
        float sway = 0.07 * sin(uTime * 0.65);
        keyDir = safeNorm(vec3(-2.5 + sway, 3.5, 2.1) - p * 0.22);
        fillDir = safeNorm(vec3(2.8, 1.65, -0.85) - p * 0.18);
        keyCol = vec3(1.18, 1.12, 1.04);
        fillCol = vec3(0.22, 0.27, 0.35);
    }

    float sh = calcShadow(p + n * 0.004, keyDir);
    float ao = calcAO(p, n);
    // Extra deep cavity occlusion inside interlabial cleft and deep chapped fissures
    ao *= (1.0 - 0.38 * lf.cleftDepth - 0.24 * fiss.x * dry);
    ao = sat(ao);

    vec3 v = -rd;
    float ndl = dot(nMicro, keyDir);
    float ndlDiff = max(ndl, 0.0);
    float ndlFill = max(dot(nMicro, fillDir), 0.0);

    // Layered hemoglobin subsurface scattering
    float wrap = sat((ndl + 0.54) / 1.54);
    float backScatter = pow(max(sat(dot(v, -keyDir + n * 0.46)), 1e-5), 2.5) * (0.45 + 0.55 * smoothstep(0.06, 0.55, p.y));
    float thick = sat(1.0 + map(p - keyDir * 0.13) * 5.0);
    vec3 sss = sssTint * sssStrength * (wrap * (1.0 - ndlDiff) * 0.85 * (0.25 + 0.75 * sh)
             + backScatter * (0.32 + 0.88 * thick) * (lightMode == 3 ? 2.10 : 0.76));

    vec3 amb = (lightMode == 1)
        ? vec3(0.11 + 0.09 * max(nMicro.y, 0.0))
        : mix(vec3(0.052, 0.048, 0.056), vec3(0.14, 0.145, 0.165), 0.5 + 0.5 * nMicro.y);
    vec3 diffuse = albedo * (amb + keyCol * ndlDiff * sh + fillCol * ndlFill * 0.65) + sss * keyCol;

    // Base Specular + Liquid Saliva Clearcoat Reflections
    float cosI = sat(dot(nMicro, v));
    float cosICoat = sat(dot(nCoat, v));
    float fresBase = 0.028 + 0.972 * pow(max(1.0 - cosI, 1e-5), 5.0);
    float fresCoat = 0.024 + 0.976 * pow(max(1.0 - cosICoat, 1e-5), 5.0);

    vec3 reflBase = reflect(rd, nMicro);
    vec3 reflCoat = reflect(rd, nCoat);
    vec3 envBase = studioSky(reflBase, p, baseRough, lightMode);
    vec3 envCoat = studioSky(reflCoat, p, coatRough, lightMode);

    float specBase = ggxSpec(nMicro, v, keyDir, baseRough) * sh;
    float specFill = ggxSpec(nMicro, v, fillDir, baseRough);
    float specCoatKey = ggxSpec(nCoat, v, keyDir, coatRough) * sh;
    float specCoatFill = ggxSpec(nCoat, v, fillDir, coatRough);

    vec3 spec = fresBase * (envBase * (0.30 + 0.70 * sh) + keyCol * specBase * 0.72 + fillCol * specFill * 0.48);
    spec += coatWeight * (0.32 + 0.68 * fresCoat) * (envCoat * (0.42 + 0.58 * sh) * 0.68
          + keyCol * specCoatKey * 1.20 + fillCol * specCoatFill * 0.55);

    // Subtle peach-fuzz velvet rim sheen on perioral skin & white roll
    float fuzz = pow(max(1.0 - cosI, 1e-5), 3.4) * (0.07 * perioral + 0.06 * lf.whiteRoll) * (0.30 + 0.70 * sh);
    vec3 fuzzCol = (lightMode == 1) ? vec3(0.65) : vec3(0.84, 0.70, 0.60);

    vec3 col = max(vec3(0.0), ao * (diffuse + spec + fuzz * fuzzCol));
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
        // ~2.5x macro close-up on Cupid's bow vermilion border, cleft & vertical fissures
        eye = vec3(-0.08 + orbit * 0.35, 1.04, 1.08);
        at = vec3(0.04, 0.44, 0.04);
        focal = 3.05;
    } else {
        // Hero 3/4 sculptural studio framing
        eye = vec3(-0.28 + orbit, 2.26, 2.52);
        at = vec3(0.0, 0.27, 0.02);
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

    vec3 pHit = eye + rd * (t > 0.0 ? t : min(groundT, FAR));
    float pxEst = (t > 0.0 ? t : groundT) * (2.0 / (focal * minRes));
    float fw = clamp(length(fwidth(pHit.xz)), pxEst * 0.65, pxEst * 5.0);

    vec3 keyDir = (uLightMode == 2) ? safeNorm(vec3(-3.3, 0.85, 0.85))
                : (uLightMode == 3) ? safeNorm(vec3(0.35, 1.50, -3.2))
                : safeNorm(vec3(-2.5, 3.5, 2.1));

    if (t < 0.0) {
        if (groundT >= FAR) {
            return benchColor(vec3(0.0, 0.0, -9.0), keyDir, uLightMode) * 0.68;
        }
        return benchColor(pHit, keyDir, uLightMode);
    }

    vec3 n = calcNormal(pHit);
    return shadeLip(pHit, n, rd, fw);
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
