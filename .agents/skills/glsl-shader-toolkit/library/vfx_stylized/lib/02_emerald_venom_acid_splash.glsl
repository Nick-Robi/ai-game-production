#version 300 es
precision highp float;
precision highp int;

// Stylized cel-shaded 3D emerald acid-lime toxic venom splash crown erupting from
// a bubbling puddle on an ink-grouted charcoal arena floor, with levitating
// ink-outlined acid droplets and lime/violet toxic smoke curls.
// uTime: 3-second seamless loop; uOpen: 0..1 erupts taller splash crown & wider droplets.

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Material IDs
const float MAT_FLOOR   = 1.0;
const float MAT_ACID    = 2.0;
const float MAT_DROPLET = 3.0;
const float MAT_SMOKE   = 4.0;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
// -----------------------------------------------------------------------------
float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        v += a * noise2(p);
        p = rot * p * 2.03 + vec2(11.3, 7.1);
        a *= 0.5;
    }
    return v;
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

// -----------------------------------------------------------------------------
// SDF Primitives & Smooth Boolean Ops
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / max(k, 1e-5);
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdSphere(vec3 p, float r) {
    return length(p) - r;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r1, float r2) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h) - mix(r1, r2, h);
}

// -----------------------------------------------------------------------------
// Global Animation Parameters (3.0s seamless loop + uOpen eruption)
// -----------------------------------------------------------------------------
float getPhase() {
    return fract(uTime / 3.0) * TAU;
}

float getOpen() {
    // Default slightly open if uOpen == 0 so first frame is already iconic,
    // and scales dramatically taller as uOpen -> 1.
    return clamp(uOpen, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Scene SDFs
// -----------------------------------------------------------------------------

// 1. Bubbling Acid Puddle + Flaring Hollow Splash Crown + Spikes
float sdAcidCrown(vec3 p, float ph, float openAmt) {
    float d = 1e5;

    // Subtle elastic 3s vertical breathing + twist
    float pulse = sin(ph) * 0.045 + sin(ph * 2.0 + 0.7) * 0.02;
    float crownH = mix(1.22, 1.68, openAmt) + pulse;

    // --- A. Chunky Multi-Lobed Puddle on Floor ---
    if (p.y < 0.65 && length(p.xz) < 1.55) {
        float ang = atan(p.z, p.x);
        float rXZ = length(p.xz);

        // Organic 7-lobe puddle silhouette
        float lobe = 0.80
                   + 0.11 * sin(ang * 5.0 + 0.4)
                   + 0.08 * cos(ang * 3.0 - 1.1)
                   + 0.05 * sin(ang * 8.0 + 2.0)
                   + 0.02 * sin(ang * 4.0 + ph);
        lobe *= mix(0.95, 1.06, openAmt);

        // Thick rounded pancake puddle
        float edgeH = 0.075 + 0.025 * smoothstep(lobe, lobe * 0.35, rXZ);
        vec2 q = vec2(rXZ - lobe, p.y - edgeH * 0.5);
        float dPuddle = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.045;
        // Flatten underside onto y=0
        dPuddle = max(dPuddle, -p.y - 0.01);

        // Raised rim collar around the erupting stem
        float collarR = 0.28 + 0.03 * sin(ang * 6.0 - ph);
        float dCollar = length(vec2(rXZ - collarR, p.y - 0.11)) - 0.11;
        dPuddle = smin(dPuddle, dCollar, 0.10);

        // Chunky bubbling domes around the puddle (3s pulsing cycle)
        for (int i = 0; i < 10; i++) {
            float fi = float(i);
            float bAng = fi * 0.6283185 + 0.35 * sin(fi * 2.1);
            float bDist = mix(0.26, 0.68, fract(fi * 0.37 + 0.15));
            float bWave = 0.5 + 0.5 * sin(ph + fi * 1.37);
            float bRad = mix(0.065, 0.145, fract(fi * 0.61)) * (0.78 + 0.30 * bWave);
            vec3 bPos = vec3(cos(bAng) * bDist, bRad * 0.58 + 0.02, sin(bAng) * bDist);
            float dBub = sdSphere(p - bPos, bRad);
            dPuddle = smin(dPuddle, dBub, 0.055);
        }

        // Small flat satellite puddle drops near base
        vec3 sat1 = vec3(-0.98, 0.018, 0.34);
        vec3 sat2 = vec3(-0.82, 0.016, 0.72);
        vec3 sat3 = vec3( 0.88, 0.016, 0.25);
        float dSat = min(
            length((p - sat1) * vec3(1.0, 3.6, 1.35)) - 0.075,
            min(
                length((p - sat2) * vec3(1.0, 3.8, 1.25)) - 0.068,
                length((p - sat3) * vec3(1.1, 3.8, 1.45)) - 0.065
            )
        );
        dPuddle = min(dPuddle, max(dSat, -p.y));
        d = min(d, dPuddle);
    }

    // --- B. Flaring Hollow Splash Column & Chalice Rim ---
    if (p.y > -0.05 && p.y < crownH + 0.75 && length(p.xz) < 1.55) {
        // Gentle organic sway
        vec3 q = p;
        q.x -= 0.03 * sin(q.y * 2.2 - ph) * smoothstep(0.0, 1.2, q.y);
        q.z -= 0.025 * cos(q.y * 1.9 - ph) * smoothstep(0.0, 1.2, q.y);

        float t = clamp(q.y / max(crownH, 0.1), 0.0, 1.0);
        float ang = atan(q.z, q.x);
        float rXZ = length(q.xz);

        // Trumpet/chalice flare radius: narrow waist near base, dramatic flare at rim
        float flare = 0.145 + 0.08 * t + 0.44 * pow(t, 2.35) * mix(0.88, 1.12, openAmt);
        // Subtle vertical fluted ridges along the liquid stem for comic ink streaks
        float flute = (0.016 * sin(ang * 7.0 + t * 1.4) + 0.010 * cos(ang * 11.0 - t * 2.1))
                    * smoothstep(0.05, 0.55, t);
        float targetR = flare + flute;

        // Scalloped crown top edge height around circumference (8 main peaks)
        float crownWave = 0.14 * pow(0.5 + 0.5 * sin(ang * 8.0 + 0.25), 1.6)
                        + 0.06 * sin(ang * 5.0 - 0.9 + ph * 0.0);
        float localTop = crownH + crownWave * mix(0.85, 1.25, openAmt);

        // Wall thickness: solid core at very bottom, hollow thin shell flaring upward
        float wallThick = mix(0.11, 0.036, smoothstep(0.08, 0.45, t));

        // Hollow shell SDF
        float radialDist = abs(rXZ - targetR) - wallThick;
        // Solidify the lower stem core so there is no hole into the floor
        float coreFill = rXZ - targetR;
        float stemShell = mix(coreFill, radialDist, smoothstep(0.10, 0.36, t));

        // Smooth top cap & bottom cutoff
        float topCut = q.y - localTop;
        float botCut = -q.y - 0.02;
        float dCup = smax(stemShell, topCut, 0.045);
        dCup = max(dCup, botCut);

        // Thickened beaded lip along the scalloped rim
        float rimDist = length(vec2(rXZ - targetR, q.y - localTop)) - (0.042 + 0.012 * sin(ang * 8.0));
        dCup = smin(dCup, rimDist, 0.04);

        // --- C. 9 Flaring Crown Tendril Spikes with Bulbous Bead Tips ---
        float dSpikes = 1e5;
        for (int i = 0; i < 9; i++) {
            float fi = float(i);
            float sAng = fi * (TAU / 9.0) + 0.18 + 0.06 * sin(fi * 3.1);
            float sOpen = mix(0.85, 1.18, openAmt);
            float sBob = 0.035 * sin(ph + fi * 1.65);

            // Base on the crown rim
            float baseR = (0.145 + 0.08 + 0.44 * mix(0.88, 1.12, openAmt)) * 0.98;
            float baseY = crownH + 0.04;
            vec3 pA = vec3(cos(sAng) * baseR, baseY, sin(sAng) * baseR);

            // Alternating tall & medium flaring spikes
            float heightVar = mix(0.28, 0.56, fract(fi * 0.43 + 0.25)) * sOpen + sBob;
            float outVar    = mix(0.24, 0.48, fract(fi * 0.67 + 0.10)) * sOpen;
            vec3 pB = vec3(cos(sAng) * (baseR + outVar), baseY + heightVar, sin(sAng) * (baseR + outVar));

            // Tapered splash tendril
            float dTendril = sdCapsule(q, pA, pB, 0.048, 0.017);
            // Bulbous teardrop bead at tip
            float tipR = mix(0.036, 0.056, fract(fi * 0.53 + 0.1));
            float dTip = sdSphere(q - pB, tipR);
            float dOne = smin(dTendril, dTip, 0.032);

            dSpikes = min(dSpikes, dOne);
        }

        dCup = smin(dCup, dSpikes, 0.055);
        d = smin(d, dCup, 0.09);
    }

    return d;
}

// 2. Levitating Spherical Acid Droplets (ink-outlined with specular dots)
float sdDroplets(vec3 p, float ph, float openAmt) {
    float d = 1e5;
    float spread = mix(0.92, 1.16, openAmt);
    float lift   = mix(-0.08, 0.22, openAmt);

    // 13 curated floating droplets matching the iconic radial composition
    const vec4 drops[13] = vec4[13](
        vec4(-1.02, 1.98,  0.18, 0.105), // upper-left hero orb
        vec4( 0.42, 2.18, -0.25, 0.092), // upper-right hero orb
        vec4( 1.24, 0.86,  0.32, 0.112), // mid-right large foreground orb
        vec4(-0.92, 0.72,  0.42, 0.095), // lower-left mid orb
        vec4( 0.74, 0.62,  0.48, 0.072), // lower-right mid orb
        vec4(-1.08, 1.54, -0.08, 0.068), // left-upper satellite
        vec4( 1.08, 1.58, -0.10, 0.074), // right-upper satellite
        vec4(-0.34, 2.02, -0.35, 0.052), // top-center-left speck
        vec4( 1.22, 1.96, -0.30, 0.042), // far top-right speck
        vec4(-0.56, 0.88,  0.22, 0.038), // inner-left tiny drop
        vec4( 0.82, 1.28,  0.20, 0.036), // inner-right tiny drop
        vec4( 0.05, 1.92,  0.34, 0.045), // front-top small drop
        vec4(-0.48, 0.56,  0.52, 0.034)  // low-left small drop
    );

    for (int i = 0; i < 13; i++) {
        float fi = float(i);
        vec3 pos = drops[i].xyz;
        pos.xz *= spread;
        pos.y  += lift;
        // Seamless 3-second bobbing + slight orbital shimmer
        pos.y += 0.065 * sin(ph + fi * 1.19);
        pos.x += 0.025 * cos(ph + fi * 1.73);
        float r = drops[i].w * (0.94 + 0.08 * sin(ph * 2.0 + fi));
        d = min(d, sdSphere(p - pos, r));
    }
    return d;
}

// 3. Stylized Lime / Violet Toxic Smoke Curls (left & upper-right billows)
float sdSmoke(vec3 p, float ph, float openAmt) {
    float d = 1e5;
    float drift = 0.08 * sin(ph);
    float drift2 = 0.06 * cos(ph);

    // Left billowing smoke cloud + tapered tail curling toward center
    vec3 pL = p - vec3(-1.55 - 0.10 * openAmt + drift, 1.18 + drift2, 0.15);
    if (length(pL) < 1.15) {
        float cL = sdSphere(pL - vec3(-0.22,  0.14, 0.00), 0.38);
        cL = smin(cL, sdSphere(pL - vec3( 0.14, -0.02, 0.04), 0.27), 0.12);
        cL = smin(cL, sdSphere(pL - vec3(-0.48, -0.06, -0.08), 0.30), 0.14);
        // Curled wispy tail pointing right-downward
        float tailL = sdCapsule(pL, vec3(0.24, -0.05, 0.04), vec3(0.64, -0.24 + 0.04 * sin(ph + 1.0), 0.10), 0.14, 0.022);
        cL = smin(cL, tailL, 0.09);
        d = min(d, cL);
    }

    // Upper-right billowing smoke cloud + tapered tail curling inward
    vec3 pR = p - vec3(1.52 + 0.08 * openAmt - drift, 2.26 - drift2, -0.25);
    if (length(pR) < 1.20) {
        float cR = sdSphere(pR - vec3( 0.18,  0.16,  0.00), 0.42);
        cR = smin(cR, sdSphere(pR - vec3(-0.18,  0.02,  0.06), 0.30), 0.14);
        cR = smin(cR, sdSphere(pR - vec3( 0.48, -0.02, -0.05), 0.32), 0.15);
        // Curled wispy tail pointing left-downward
        float tailR = sdCapsule(pR, vec3(-0.26, -0.04, 0.05), vec3(-0.72, -0.34 + 0.04 * cos(ph), 0.08), 0.15, 0.020);
        cR = smin(cR, tailR, 0.09);
        d = min(d, cR);
    }

    return d;
}

// Combined foreground (non-floor) SDF for silhouette ink halo & shadows
vec2 mapForeground(vec3 p, float ph, float openAmt) {
    float dAcid  = sdAcidCrown(p, ph, openAmt);
    float dDrop  = sdDroplets(p, ph, openAmt);
    float dSmoke = sdSmoke(p, ph, openAmt);

    vec2 res = vec2(dAcid, MAT_ACID);
    if (dDrop < res.x)  res = vec2(dDrop, MAT_DROPLET);
    if (dSmoke < res.x) res = vec2(dSmoke, MAT_SMOKE);
    return res;
}

vec2 mapScene(vec3 p, float ph, float openAmt) {
    vec2 res = vec2(p.y, MAT_FLOOR);
    vec2 fg = mapForeground(p, ph, openAmt);
    if (fg.x < res.x) res = fg;
    return res;
}

// Unit-weight central-difference normal (tetrahedral, guaranteed non-NaN)
vec3 calcNormal(vec3 p, float ph, float openAmt, float matId) {
    const float h = 0.0022;
    const vec2 k = vec2(1.0, -1.0);
    vec3 n;
    if (matId == MAT_FLOOR) {
        return vec3(0.0, 1.0, 0.0);
    } else if (matId == MAT_DROPLET) {
        n = k.xyy * sdDroplets(p + k.xyy * h, ph, openAmt) +
            k.yyx * sdDroplets(p + k.yyx * h, ph, openAmt) +
            k.yxy * sdDroplets(p + k.yxy * h, ph, openAmt) +
            k.xxx * sdDroplets(p + k.xxx * h, ph, openAmt);
    } else if (matId == MAT_SMOKE) {
        n = k.xyy * sdSmoke(p + k.xyy * h, ph, openAmt) +
            k.yyx * sdSmoke(p + k.yyx * h, ph, openAmt) +
            k.yxy * sdSmoke(p + k.yxy * h, ph, openAmt) +
            k.xxx * sdSmoke(p + k.xxx * h, ph, openAmt);
    } else {
        n = k.xyy * sdAcidCrown(p + k.xyy * h, ph, openAmt) +
            k.yyx * sdAcidCrown(p + k.yyx * h, ph, openAmt) +
            k.yxy * sdAcidCrown(p + k.yxy * h, ph, openAmt) +
            k.xxx * sdAcidCrown(p + k.xxx * h, ph, openAmt);
    }
    float lenN = length(n);
    return (lenN > 1e-6) ? (n / lenN) : vec3(0.0, 1.0, 0.0);
}

// Crisp stylized hard-edged cel shadow
float calcHardShadow(vec3 ro, vec3 rd, float ph, float openAmt) {
    float t = 0.05;
    float minD = 1.0;
    for (int i = 0; i < 36; i++) {
        float h = mapForeground(ro + rd * t, ph, openAmt).x;
        minD = min(minD, 14.0 * h / max(t, 0.05));
        if (h < 0.002) return 0.0;
        t += clamp(h, 0.025, 0.28);
        if (t > 6.0) break;
    }
    return smoothstep(0.18, 0.32, minD);
}

// Fast cavity / ambient occlusion for bold comic ink creases
float calcAO(vec3 p, vec3 n, float ph, float openAmt) {
    float occ = 0.0;
    float w = 1.0;
    for (int i = 1; i <= 4; i++) {
        float h = 0.035 * float(i);
        float d = mapScene(p + n * h, ph, openAmt).x;
        occ += (h - d) * w;
        w *= 0.55;
    }
    return clamp(1.0 - 3.2 * occ, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Arena Floor Shading (Dark Charcoal Ink-Grouted Tiled Floor + Arena Rim)
// -----------------------------------------------------------------------------
vec3 shadeFloor(vec3 p, vec3 rd, vec3 lightDir, float ph, float openAmt) {
    // Shared style contract base charcoal tile color
    vec3 baseTile = vec3(0.08, 0.09, 0.12);
    vec3 inkCol   = vec3(0.024, 0.022, 0.034);

    // Slight diagonal rotation of floor grid like 02.png
    vec2 gPos = rot2(0.18) * p.xz;
    vec2 tileScale = vec2(1.15, 1.15);
    vec2 cellId = floor(gPos / tileScale);
    vec2 cellUV = fract(gPos / tileScale);

    // Per-tile subtle tonal variation + hand-drawn comic grit
    float hTile = hash12(cellId);
    float grit  = fbm2(gPos * 9.5) * 0.5 + noise2(gPos * 28.0) * 0.5;
    vec3 col = baseTile * (0.86 + 0.28 * hTile);
    col += vec3(0.015, 0.014, 0.022) * (grit - 0.5);

    // Bold black-ink grout lines between tiles
    float distScale = 1.0 + 0.09 * length(p.xz);
    float groutW = 0.028 * distScale;
    float gx = min(cellUV.x, 1.0 - cellUV.x);
    float gy = min(cellUV.y, 1.0 - cellUV.y);
    float grout = smoothstep(groutW * 0.65, groutW * 1.15, min(gx, gy));
    // Subtle bevel highlight right next to grout line
    float bevel = smoothstep(groutW * 1.1, groutW * 2.2, min(gx, gy))
                - smoothstep(groutW * 2.2, groutW * 3.8, min(gx, gy));
    col += vec3(0.022, 0.024, 0.034) * bevel;
    col = mix(inkCol, col, grout);

    // Circular arena rim border in the far background (r ~ 5.2..5.8)
    float rArena = length(p.xz);
    if (rArena > 4.6) {
        float rimBand = smoothstep(4.75, 4.82, rArena) * (1.0 - smoothstep(5.32, 5.40, rArena));
        float rimSeg = step(0.05, fract(atan(p.z, p.x) * 4.0 / PI));
        vec3 crimsonTrim = vec3(0.28, 0.08, 0.14) * (0.75 + 0.25 * rimSeg);
        col = mix(col, crimsonTrim, rimBand * 0.85);
        // Dark ink borders around arena trim
        float rimEdge = smoothstep(0.06, 0.01, abs(rArena - 4.78))
                      + smoothstep(0.06, 0.01, abs(rArena - 5.36));
        col = mix(col, inkCol, clamp(rimEdge, 0.0, 1.0));
        // Fade outer void beyond arena ring into deep dark plum-charcoal
        float outerVoid = smoothstep(5.35, 6.2, rArena);
        col = mix(col, vec3(0.042, 0.038, 0.055), outerVoid);
    }

    // Acid puddle neon-lime floor bounce glow near center (muted in neutral clay/grayscale uLightMode == 1)
    float emissiveScale = (uLightMode == 1) ? 0.0 : 1.0;
    float acidGlow = exp(-max(rArena - 0.72, 0.0) * 1.65);
    col += vec3(0.11, 0.26, 0.06) * acidGlow * (0.85 + 0.15 * sin(ph)) * emissiveScale;

    // Stylized comic violet bounce light in the lower-right foreground (matching 02.png)
    vec2 violetCenter = vec2(1.55, 1.35);
    float violetGlow = exp(-length(p.xz - violetCenter) * 0.72);
    col += vec3(0.22, 0.06, 0.34) * violetGlow * 0.85 * emissiveScale;

    // Crisp cel cast shadow from splash crown, droplets, and smoke
    float sh = calcHardShadow(p + vec3(0.0, 0.015, 0.0), lightDir, ph, openAmt);
    col = mix(inkCol * 1.05, col, mix(0.20, 1.0, sh));

    // Subtle distance atmospheric darkening (keeps <2% pure black)
    float fog = smoothstep(4.5, 13.5, length(p.xz));
    col = mix(col, vec3(0.045, 0.042, 0.060), fog * 0.85);

    return col;
}

// -----------------------------------------------------------------------------
// Quantized 3-Band Cel Shading for Acid, Droplets & Smoke
// -----------------------------------------------------------------------------
vec3 shadeAcid(vec3 p, vec3 n, vec3 v, vec3 lightDir, float ph, float ao) {
    vec3 inkCol = vec3(0.022, 0.020, 0.032);

    float ndl = dot(n, lightDir);
    float ndv = max(dot(n, v), 0.0);

    // 3-band quantized cel shading: deep shadow -> emerald-lime -> bright yellow-chartreuse
    float bandMid  = smoothstep(-0.08, -0.02, ndl);
    float bandHigh = smoothstep( 0.42,  0.48, ndl);

    vec3 colShadow = vec3(0.11, 0.36, 0.14);
    vec3 colMid    = vec3(0.38, 0.84, 0.22);
    vec3 colHigh   = vec3(0.76, 0.96, 0.34);

    vec3 col = mix(colShadow, colMid, bandMid);
    col = mix(col, colHigh, bandHigh);

    // Inner cup subtle darkening for 3D readability
    float innerCup = smoothstep(0.55, 1.35, p.y) * smoothstep(0.0, 0.45, -dot(n.xz, normalize(p.xz + 1e-4)));
    col = mix(col, vec3(0.22, 0.68, 0.24), innerCup * 0.62);

    // Iconic comic violet shadow-rim accent on right/back grazing side (matches 02.png)
    vec3 rimDir = normalize(vec3(0.85, -0.25, -0.35));
    float violetRim = smoothstep(0.32, 0.44, dot(n, rimDir)) * (1.0 - bandHigh) * smoothstep(0.15, 0.45, p.y);
    col = mix(col, vec3(0.46, 0.14, 0.82), violetRim * 0.88);

    // Crisp cartoon white-chartreuse specular streak / highlight
    vec3 hVec = normalize(lightDir + v);
    float spec = pow(max(dot(n, hVec), 0.0), 36.0);
    float specBand = smoothstep(0.48, 0.56, spec);
    col = mix(col, vec3(0.95, 0.99, 0.84), specBand * 0.92);

    // Comic vertical ink crease strokes inside fluted stem cavities & puddle bubble seams
    float crease = smoothstep(0.48, 0.30, ao);
    col = mix(col, inkCol, crease * 0.85);

    // Bold black-ink Fresnel contour outline
    float inkFresnel = 1.0 - smoothstep(0.20, 0.30, ndv);
    col = mix(col, inkCol, inkFresnel);

    return col;
}

vec3 shadeDroplet(vec3 p, vec3 n, vec3 v, vec3 lightDir) {
    vec3 inkCol = vec3(0.022, 0.020, 0.032);

    float ndl = dot(n, lightDir);
    float ndv = max(dot(n, v), 0.0);

    // Crisp 3-band quantized cel shading
    float b1 = smoothstep(-0.18, -0.10, ndl);
    float b2 = smoothstep( 0.28,  0.36, ndl);

    vec3 col = mix(vec3(0.12, 0.34, 0.14), vec3(0.48, 0.89, 0.22), b1);
    col = mix(col, vec3(0.80, 0.97, 0.36), b2);

    // Iconic purple-violet underside crescent rim on each orb
    vec3 bounceDir = normalize(vec3(0.75, -0.65, -0.15));
    float vCrescent = smoothstep(0.42, 0.54, dot(n, bounceDir)) * (1.0 - b2);
    col = mix(col, vec3(0.50, 0.16, 0.86), vCrescent * 0.92);

    // Crisp circular white specular dot on upper-left of every droplet
    vec3 hVec = normalize(lightDir + v);
    float specDot = smoothstep(0.915, 0.935, dot(n, hVec));
    col = mix(col, vec3(0.96, 0.99, 0.90), specDot);

    // Bold black-ink Fresnel ring
    float inkRing = 1.0 - smoothstep(0.26, 0.36, ndv);
    col = mix(col, inkCol, inkRing);

    return col;
}

vec3 shadeSmoke(vec3 p, vec3 n, vec3 v, vec3 lightDir, float ao) {
    vec3 inkCol = vec3(0.022, 0.020, 0.032);

    float ndl = dot(n, lightDir);
    float ndv = max(dot(n, v), 0.0);

    // 2-tone Spider-Verse smoke: pale pastel mint-lime top + vivid electric violet underside!
    float litBand = smoothstep(-0.06, 0.04, ndl * 0.72 + n.y * 0.45);
    vec3 violetShadow = vec3(0.48, 0.16, 0.86);
    vec3 pastelLime   = vec3(0.72, 0.96, 0.62);

    vec3 col = mix(violetShadow, pastelLime, litBand);

    // Subtle secondary lighter lime highlight on top edge
    float topRim = smoothstep(0.52, 0.62, n.y);
    col = mix(col, vec3(0.82, 0.98, 0.72), topRim * 0.45);

    // Internal comic ink billow crease lines
    float crease = smoothstep(0.56, 0.40, ao);
    col = mix(col, inkCol, crease * 0.75);

    // Bold black-ink Fresnel contour
    float inkEdge = 1.0 - smoothstep(0.22, 0.33, ndv);
    col = mix(col, inkCol, inkEdge);

    return col;
}

// -----------------------------------------------------------------------------
// Camera & Lighting Setup
// -----------------------------------------------------------------------------
vec3 getLightDir() {
    if (uLightMode == 1) {
        return normalize(vec3(0.55, 0.72, -0.45));
    } else if (uLightMode == 2) {
        return normalize(vec3(-0.15, 0.96, 0.25));
    }
    // Default hero key light (upper-left-front, matching 02.png)
    return normalize(vec3(-0.62, 0.76, 0.38));
}

void setupCamera(vec2 uv, out vec3 ro, out vec3 rd) {
    vec3 ta = vec3(0.0, 0.92, 0.0);
    float fov = 1.55;

    if (uCamMode == 1) {
        // Dramatic low-angle close-up on the splash crown
        ro = vec3(-0.35, 1.05, 2.85);
        ta = vec3(0.0, 1.08, 0.0);
        fov = 1.45;
    } else if (uCamMode == 2) {
        // Elevated top-down view showcasing bubbling puddle & radial crown
        ro = vec3(0.0, 3.85, 2.15);
        ta = vec3(0.0, 0.45, 0.0);
        fov = 1.50;
    } else {
        // Hero 3/4 arena view matching 02.png
        ro = vec3(0.0, 2.18, 3.62);
        ta = vec3(0.0, 0.95, 0.0);
        fov = 1.62;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    rd = normalize(uv.x * cu + uv.y * cv + fov * cw);
}

// -----------------------------------------------------------------------------
// Main Raymarcher with Silhouette Ink Halo
// -----------------------------------------------------------------------------
void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / min(res.x, res.y);

    float ph = getPhase();
    float openAmt = getOpen();
    vec3 lightDir = getLightDir();

    vec3 ro, rd;
    setupCamera(uv, ro, rd);

    // Raymarch scene while tracking closest foreground approach for razor-sharp
    // comic black-ink exterior silhouettes!
    float t = 0.0;
    float tMax = 16.0;
    float matId = 0.0;
    float minFgDist = 1e5;
    float minFgT = 1e5;

    for (int i = 0; i < 96; i++) {
        vec3 p = ro + rd * t;
        vec2 fg = mapForeground(p, ph, openAmt);
        if (fg.x < minFgDist) {
            minFgDist = fg.x;
            minFgT = t;
        }

        vec2 sc = vec2(p.y, MAT_FLOOR);
        if (fg.x < sc.x) sc = fg;

        if (sc.x < 0.0018) {
            matId = sc.y;
            break;
        }
        t += sc.x * 0.85;
        if (t > tMax) break;
    }

    vec3 inkCol = vec3(0.022, 0.020, 0.032);
    // Dark arena backdrop (above horizon, non-black for <2% black metric)
    vec3 bgCol = mix(vec3(0.048, 0.044, 0.064), vec3(0.032, 0.030, 0.046), clamp(uv.y * 1.4 + 0.3, 0.0, 1.0));
    vec3 col = bgCol;

    if (matId > 0.5) {
        vec3 p = ro + rd * t;
        vec3 n = calcNormal(p, ph, openAmt, matId);
        vec3 v = -rd;

        if (matId == MAT_FLOOR) {
            col = shadeFloor(p, rd, lightDir, ph, openAmt);
        } else if (matId == MAT_ACID) {
            float ao = calcAO(p, n, ph, openAmt);
            col = shadeAcid(p, n, v, lightDir, ph, ao);
        } else if (matId == MAT_DROPLET) {
            col = shadeDroplet(p, n, v, lightDir);
        } else if (matId == MAT_SMOKE) {
            float ao = calcAO(p, n, ph, openAmt);
            col = shadeSmoke(p, n, v, lightDir, ao);
        }
    }

    // Apply crisp uniform-width exterior black-ink silhouette halo when a ray
    // narrowly misses foreground geometry and hits the floor or backdrop.
    if (matId == 0.0 || matId == MAT_FLOOR) {
        float haloWidth = 0.0095 * max(minFgT, 1.0);
        float inkHalo = 1.0 - smoothstep(haloWidth * 0.65, haloWidth * 1.15, minFgDist);
        col = mix(col, inkCol, inkHalo);
    }

    // Subtle graphic comic vignette (non-crushing)
    float vig = 1.0 - 0.16 * dot(uv, uv);
    col *= clamp(vig, 0.72, 1.0);

    // Safe highlight shoulder to keep <1% clipped pixels while staying punchy
    col = col / (1.0 + 0.06 * max(col - 0.85, 0.0));
    col = clamp(col, vec3(0.018), vec3(0.985));

    // Neutral grayscale value-check mode (uLightMode == 1)
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    fragColor = vec4(col, 1.0);
}
