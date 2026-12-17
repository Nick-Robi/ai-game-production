#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// -----------------------------------------------------------------------------
// Math & Procedural Noise Utilities
// -----------------------------------------------------------------------------
float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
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

float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float noise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
    vec3 u = f * f * (3.0 - 2.0 * f);
    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));
    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noise2D(p);
        p = m * p * 2.03 + vec2(17.1, 31.7);
        a *= 0.5;
    }
    return v;
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * noise3D(p);
        p = p * 2.07 + vec3(13.7, 29.3, 7.1);
        a *= 0.5;
    }
    return v;
}

mat2 rot2(float a) {
    float s = sin(a), c = cos(a);
    return mat2(c, -s, s, c);
}

vec3 rotEuler(vec3 p, vec3 r) {
    p.xz = rot2(r.y) * p.xz;
    p.yz = rot2(r.x) * p.yz;
    p.xy = rot2(r.z) * p.xy;
    return p;
}

// -----------------------------------------------------------------------------
// Maldon Hollow Stepped Pyramidal Hopper Crystal SDF
// Exact thin-walled open-bottom 4-step cubic pyramid with crisp 90-deg edges
// -----------------------------------------------------------------------------
float sdOpenStep(float r, float y, float ro, float topY) {
    vec2 d = vec2(r - ro, y - topY);
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float sdHopperCrystal(vec3 p, float w, float h, float wall, float aspect) {
    // Slightly rectangular natural halite aspect while preserving crisp 90-deg corners
    float r = max(abs(p.x), abs(p.z) * aspect);

    // 4 concentric cubic stepped terraces (open at bottom y=0)
    float d0 = sdOpenStep(r, p.y, w * 1.00, h * 0.27);
    float d1 = sdOpenStep(r, p.y, w * 0.76, h * 0.52);
    float d2 = sdOpenStep(r, p.y, w * 0.52, h * 0.77);
    float d3 = sdOpenStep(r, p.y, w * 0.27, h * 1.00);
    float dSteps = min(min(d0, d1), min(d2, d3));

    // Thin hollow shell around the stepped pyramid, clipped cleanly at y = 0
    float bev = 0.0028 * w;
    float dShell = abs(dSteps) - (wall - bev);
    vec2 q = vec2(dShell, -p.y + bev);
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bev;
    return d;
}

// Smaller secondary cubic/stepped flake for dense mound texture
float sdMiniHopper(vec3 p, float w, float h, float wall) {
    float r = max(abs(p.x), abs(p.z));
    float d0 = sdOpenStep(r, p.y, w * 1.00, h * 0.36);
    float d1 = sdOpenStep(r, p.y, w * 0.64, h * 0.70);
    float d2 = sdOpenStep(r, p.y, w * 0.32, h * 1.00);
    float dSteps = min(d0, min(d1, d2));
    float bev = 0.003 * w;
    vec2 q = vec2(abs(dSteps) - (wall - bev), -p.y + bev);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - bev;
}

// -----------------------------------------------------------------------------
// Scene Layout: Mound Core + Hero Hopper Flakes + Scattered Rim Flakes
// -----------------------------------------------------------------------------
float evalFlake(vec3 p, vec3 pos, vec3 ang, float w, float h, float wall, float aspect, float curD) {
    float boundR = length(vec2(w * 1.45, h)) + wall + 0.02;
    vec3 q = p - pos;
    float lb = length(q) - boundR;
    if (lb >= curD) return curD;
    q = rotEuler(q, ang);
    q.y += h * 0.38;
    return min(curD, sdHopperCrystal(q, w, h, wall, aspect));
}

float evalMiniFlake(vec3 p, vec3 pos, vec3 ang, float w, float h, float wall, float curD) {
    float boundR = length(vec2(w * 1.45, h)) + wall + 0.015;
    vec3 q = p - pos;
    float lb = length(q) - boundR;
    if (lb >= curD) return curD;
    q = rotEuler(q, ang);
    q.y += h * 0.38;
    return min(curD, sdMiniHopper(q, w, h, wall));
}

// Faceted crystalline inner mound core so gaps between flakes reveal dense halite crystals
float sdMoundCore(vec3 p, float openT) {
    float rad = mix(0.86, 0.74, openT);
    float hgt = mix(0.46, 0.28, openT);

    float r = length(p.xz);
    float lb = length(p - vec3(0.0, hgt * 0.35, 0.0)) - (rad + 0.18);
    if (lb > 0.25) return lb;

    // Conical mound profile with subtle natural slump
    float profile = hgt * exp(-1.65 * (r * r) / (rad * rad)) - 0.04;

    // Crystalline stepped cubic facets carved into the core
    vec3 fp = p * 7.5;
    vec3 fp1 = rotEuler(fp, vec3(0.35, 0.65, 0.22));
    vec3 fp2 = rotEuler(fp * 1.45 + vec3(2.3, 1.1, 4.7), vec3(-0.42, 1.15, -0.30));
    float c1 = max(abs(fract(fp1.x) - 0.5), max(abs(fract(fp1.y) - 0.5), abs(fract(fp1.z) - 0.5)));
    float c2 = max(abs(fract(fp2.x) - 0.5), max(abs(fract(fp2.y) - 0.5), abs(fract(fp2.z) - 0.5)));
    float facet = (0.5 - min(c1, c2 * 0.92)) * 0.085;

    float dCone = (p.y - (profile + facet)) * 0.72;
    float dClip = max(dCone, r - (rad + 0.06));
    return max(dClip, -p.y);
}

float mapHero(vec3 p) {
    float openT = clamp(uOpen, 0.0, 1.0);
    float easeOpen = openT * openT * (3.0 - 2.0 * openT);

    // Global bounding sphere for entire salt mound + scattered rim flakes
    float globalBound = length(p - vec3(0.0, 0.32, 0.0)) - 2.45;
    if (globalBound > 0.35) return globalBound;

    float d = 1e5;

    // 1. Crystalline mound core
    d = min(d, sdMoundCore(p, easeOpen));

    // 2. Hero Crown & Upper-Slope Hollow Hopper Crystals (8 prominent crystals)
    // These enlarge and fan outward dramatically with uOpen to display hollow stepped interiors
    float heroScale = mix(1.0, 1.42, easeOpen);
    float fanOut = mix(1.0, 1.85, easeOpen);
    float crownDrop = mix(0.0, -0.10, easeOpen);

    // Central-front hero crystal (inverted / tilted cup-up toward camera to showcase hollow stepped interior)
    d = evalFlake(p,
        vec3(0.04, 0.45 + crownDrop, 0.24) * vec3(fanOut, 1.0, fanOut),
        vec3(mix(2.35, 2.18, easeOpen), 0.38, 0.14),
        0.185 * heroScale, 0.135 * heroScale, 0.015 * heroScale, 0.96, d);

    // Apex hero crystal (apex-up stepped Mayan pyramid silhouette at mound summit)
    d = evalFlake(p,
        vec3(-0.08, 0.52 + crownDrop * 0.8, -0.04) * vec3(fanOut * 0.75, 1.0, fanOut * 0.75),
        vec3(0.24, 0.82, -0.18),
        0.195 * heroScale, 0.150 * heroScale, 0.015 * heroScale, 1.04, d);

    // Upper-left hero hopper (tilted open face catching key softbox)
    d = evalFlake(p,
        vec3(-0.34, 0.36 + crownDrop * 0.6, 0.16) * vec3(fanOut, 1.0, fanOut),
        vec3(2.45, -0.75, 0.42),
        0.175 * heroScale, 0.128 * heroScale, 0.014 * heroScale, 0.94, d);

    // Upper-right hero hopper (crisp exterior steps catching rim light)
    d = evalFlake(p,
        vec3(0.36, 0.34 + crownDrop * 0.6, 0.12) * vec3(fanOut, 1.0, fanOut),
        vec3(0.55, 0.48, -0.52),
        0.180 * heroScale, 0.132 * heroScale, 0.014 * heroScale, 1.05, d);

    // Front-left lower-crown crystal (hollow side facing front-right)
    d = evalFlake(p,
        vec3(-0.26, 0.25 + crownDrop * 0.3, 0.44) * vec3(fanOut * 0.92, 1.0, fanOut * 0.92),
        vec3(2.10, 0.52, -0.35),
        0.170 * heroScale, 0.122 * heroScale, 0.014 * heroScale, 0.98, d);

    // Front-right lower-crown crystal (apex tilted forward-right)
    d = evalFlake(p,
        vec3(0.28, 0.24 + crownDrop * 0.3, 0.42) * vec3(fanOut * 0.92, 1.0, fanOut * 0.92),
        vec3(0.68, -0.45, 0.32),
        0.168 * heroScale, 0.124 * heroScale, 0.014 * heroScale, 1.03, d);

    // Back-left crown hopper (backlit translucent showcase)
    d = evalFlake(p,
        vec3(-0.28, 0.35 + crownDrop * 0.5, -0.30) * vec3(fanOut * 0.95, 1.0, fanOut * 0.95),
        vec3(-0.52, 1.15, 0.38),
        0.182 * heroScale, 0.138 * heroScale, 0.014 * heroScale, 0.97, d);

    // Back-right crown hopper (inverted hollow cup catching backlight)
    d = evalFlake(p,
        vec3(0.30, 0.32 + crownDrop * 0.5, -0.28) * vec3(fanOut * 0.95, 1.0, fanOut * 0.95),
        vec3(2.58, -1.05, -0.28),
        0.176 * heroScale, 0.130 * heroScale, 0.014 * heroScale, 1.02, d);

    // 3. Mid-Slope & Apron Packed Flakes (12 deterministic golden-angle flakes)
    if (length(p - vec3(0.0, 0.18, 0.0)) - 1.55 < d) {
        for (int i = 0; i < 12; i++) {
            float fi = float(i);
            float angY = fi * 2.399963 + 0.42;
            float ringR = mix(0.48, 0.84, fract(fi * 0.37 + 0.15));
            ringR *= mix(1.0, 1.32, easeOpen);

            float hPos = mix(0.22, 0.075, clamp((ringR - 0.42) / 0.55, 0.0, 1.0));
            hPos = max(hPos, 0.065);
            vec3 cPos = vec3(cos(angY) * ringR, hPos, sin(angY) * ringR);

            float sz = mix(0.115, 0.155, hash11(fi * 11.7 + 3.1)) * mix(1.0, 1.16, easeOpen);
            float sh = sz * mix(0.68, 0.80, hash11(fi * 7.3 + 1.9));
            float invertFlip = (mod(fi, 2.0) < 0.5) ? 0.0 : 3.14159;
            vec3 cAng = vec3(
                invertFlip + (hash11(fi * 5.1) - 0.5) * 1.15,
                angY + hash11(fi * 9.3) * 3.14,
                (hash11(fi * 13.7) - 0.5) * 0.95
            );
            d = evalMiniFlake(p, cPos, cAng, sz, sh, sz * 0.095, d);
        }
    }

    // 4. Scattered Individual Pyramidal Flakes Around the Rim on the Dark Slate Bench (10 flakes)
    if (p.y < 0.42) {
        // 3 Hero scattered foreground rim flakes (enlarge slightly with uOpen)
        float rimScale = mix(1.0, 1.28, easeOpen);

        // Foreground-left crisp inverted hollow pyramid resting on bench
        d = evalFlake(p,
            vec3(-0.88, 0.072 * rimScale, 0.82),
            vec3(3.14159 - 0.06, 0.62, 0.04),
            0.145 * rimScale, 0.105 * rimScale, 0.012 * rimScale, 0.98, d);

        // Foreground-right upright stepped pyramid standing on its square rim
        d = evalFlake(p,
            vec3(0.76, 0.044 * rimScale, 0.88),
            vec3(0.03, -0.45, -0.02),
            0.135 * rimScale, 0.102 * rimScale, 0.011 * rimScale, 1.04, d);

        // Front-center-right tilted flake showing stepped side wall & hollow interior
        d = evalFlake(p,
            vec3(0.22, 0.056 * rimScale, 1.06),
            vec3(2.22, 0.35, 0.25),
            0.128 * rimScale, 0.095 * rimScale, 0.011 * rimScale, 0.95, d);

        // 7 additional scattered rim flakes encircling the mound
        for (int i = 0; i < 7; i++) {
            float fi = float(i);
            float a = fi * 0.92 + 0.18;
            float rr = mix(1.06, 1.56, hash11(fi * 17.3 + 2.1));
            rr += easeOpen * 0.16;
            float sz = mix(0.068, 0.115, hash11(fi * 23.1 + 5.7)) * mix(1.0, 1.15, easeOpen);
            float sh = sz * 0.74;
            bool flipped = hash11(fi * 31.7) > 0.45;
            float yRest = flipped ? sh * 0.62 : sh * 0.38;
            vec3 pos = vec3(cos(a) * rr, yRest, sin(a) * rr);
            vec3 ang = vec3(
                flipped ? 3.14159 - 0.08 : 0.05,
                a * 1.7 + 0.5,
                (hash11(fi * 41.3) - 0.5) * 0.18
            );
            d = evalMiniFlake(p, pos, ang, sz, sh, sz * 0.10, d);
        }
    }

    return d;
}

float map(vec3 p) {
    return min(p.y, mapHero(p));
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normals (Zero-Bug Rule #1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0012;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * map(p + k.xyy * e) +
        k.yyx * map(p + k.yyx * e) +
        k.yxy * map(p + k.yxy * e) +
        k.xxx * map(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Clean Hero-Only Soft Shadow (Zero-Bug Rule #3)
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 p, vec3 N, vec3 L, float tMax, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + L * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Ambient Occlusion & Subsurface Thickness
// -----------------------------------------------------------------------------
float calcAO(vec3 p, vec3 N) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.042 * float(i);
        float d = map(p + N * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.35 * occ, 0.08, 1.0);
}

// Thin-wall halite subsurface transmittance along light direction
float calcThicknessSSS(vec3 p, vec3 L) {
    float s1 = clamp(mapHero(p + L * 0.030) / 0.030, -1.0, 1.0);
    float s2 = clamp(mapHero(p + L * 0.085) / 0.085, -1.0, 1.0);
    float s3 = clamp(mapHero(p + L * 0.180) / 0.180, -1.0, 1.0);
    // Higher value when ray exits thin crystal wall quickly
    float trans = (s1 * 0.45 + s2 * 0.35 + s3 * 0.20) * 0.5 + 0.5;
    return clamp(trans, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Sky with Softboxes + Negative-Fill Flags (Zero-Bug Rule #4)
// -----------------------------------------------------------------------------
vec3 sampleStudioEnv(vec3 rd, int lightMode) {
    float y = clamp(rd.y, -1.0, 1.0);

    // Base studio cyclorama gradient (charcoal floor to soft dark-neutral dome)
    vec3 baseCol = mix(vec3(0.032, 0.034, 0.038), vec3(0.11, 0.118, 0.132), smoothstep(-0.1, 0.75, y));
    if (lightMode == 1) {
        baseCol = vec3(dot(baseCol, vec3(0.299, 0.587, 0.114)));
    }

    // Softbox 1: Main overhead diffused scrim
    float sbTop = smoothstep(0.55, 0.88, rd.y) * smoothstep(0.65, 0.15, abs(rd.x)) * smoothstep(0.65, 0.15, abs(rd.z));
    // Softbox 2: Left key softbox
    vec3 keyBoxDir = (lightMode == 2) ? normalize(vec3(-0.88, 0.24, 0.41)) :
                     (lightMode == 3) ? normalize(vec3(0.18, 0.44, -0.88)) :
                                        normalize(vec3(-0.62, 0.68, 0.39));
    float sbKey = smoothstep(0.78, 0.96, dot(rd, keyBoxDir));

    // Softbox 3: Rim strip-box on opposite side for crisp edge highlights
    vec3 rimBoxDir = (lightMode == 3) ? normalize(vec3(-0.35, 0.55, -0.76)) :
                                        normalize(vec3(0.72, 0.42, -0.55));
    float sbRim = smoothstep(0.82, 0.97, dot(rd, rimBoxDir));

    // Negative-fill flags (black studio gobos on right-front & low-left to carve crystal contrast)
    float negFlagR = smoothstep(0.60, 0.85, dot(rd, normalize(vec3(0.88, 0.12, 0.46))));
    float negFlagL = smoothstep(0.68, 0.90, dot(rd, normalize(vec3(-0.82, 0.06, -0.56))));
    float negMask = 1.0 - 0.78 * max(negFlagR, negFlagL);

    vec3 keyTint = vec3(1.04, 1.00, 0.95);
    vec3 rimTint = vec3(0.92, 0.97, 1.06);
    vec3 topTint = vec3(0.98, 0.99, 1.02);

    if (lightMode == 1) {
        keyTint = vec3(1.0);
        rimTint = vec3(1.0);
        topTint = vec3(1.0);
    } else if (lightMode == 2) {
        keyTint = vec3(1.08, 0.98, 0.86);
        rimTint = vec3(0.85, 0.92, 1.05);
    } else if (lightMode == 3) {
        keyTint = vec3(1.10, 1.03, 0.94);
        rimTint = vec3(0.96, 1.00, 1.06);
    }

    vec3 col = baseCol * negMask;
    col += topTint * sbTop * ((lightMode == 2) ? 0.42 : 0.85);
    col += keyTint * sbKey * ((lightMode == 3) ? 2.40 : 1.95);
    col += rimTint * sbRim * 1.35;
    return col;
}

// -----------------------------------------------------------------------------
// GGX Microfacet PBR Helpers
// -----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 / (3.14159265 * d * d + 1e-6);
}

float G_Smith(float NoV, float NoL, float a) {
    float k = (a + 1.0);
    k = (k * k) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k + 1e-6);
    float gL = NoL / (NoL * (1.0 - k) + k + 1e-6);
    return gV * gL;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// -----------------------------------------------------------------------------
// Dark Slate Studio Bench Shading
// -----------------------------------------------------------------------------
vec3 shadeSlateBench(vec3 p, vec3 V, vec3 Lkey, vec3 keyCol, vec3 Lrim, vec3 rimCol, int lightMode) {
    // Cleaved dark slate layered strata & fine mineral grain
    vec2 uv = p.xz;
    float strata = fbm2(uv * vec2(2.6, 5.2) + vec2(0.0, fbm2(uv * 1.4) * 1.1));
    float cleave = smoothstep(0.35, 0.72, strata);
    float grain = noise2D(uv * 42.0) * 0.5 + noise2D(uv * 115.0) * 0.5;

    // Subtle procedural slate normal perturbation
    float eps = 0.004;
    float h0 = strata * 0.65 + grain * 0.18;
    float hx = fbm2((uv + vec2(eps, 0.0)) * vec2(2.6, 5.2) + vec2(0.0, fbm2((uv + vec2(eps, 0.0)) * 1.4) * 1.1)) * 0.65
             + (noise2D((uv + vec2(eps, 0.0)) * 42.0) * 0.5 + noise2D((uv + vec2(eps, 0.0)) * 115.0) * 0.5) * 0.18;
    float hz = fbm2((uv + vec2(0.0, eps)) * vec2(2.6, 5.2) + vec2(0.0, fbm2((uv + vec2(0.0, eps)) * 1.4) * 1.1)) * 0.65
             + (noise2D((uv + vec2(0.0, eps)) * 42.0) * 0.5 + noise2D((uv + vec2(0.0, eps)) * 115.0) * 0.5) * 0.18;
    vec3 N = normalize(vec3((h0 - hx) * 1.85, 1.0, (h0 - hz) * 1.85));

    // Dark blue-charcoal slate albedo (strictly neutral in mode 1)
    vec3 slateDark = (lightMode == 1) ? vec3(0.042) : vec3(0.036, 0.040, 0.048);
    vec3 slateMid  = (lightMode == 1) ? vec3(0.072) : vec3(0.064, 0.070, 0.082);
    vec3 albedo = mix(slateDark, slateMid, cleave * 0.75 + grain * 0.25);

    // Subtle fine salt dust micro-speckles around the mound base
    float rBase = length(p.xz);
    float dustZone = smoothstep(1.75, 0.65, rBase);
    float dustSpeck = smoothstep(0.84, 0.96, noise2D(uv * 58.0)) * dustZone * 0.35;
    albedo = mix(albedo, vec3(0.42), dustSpeck);

    float rough = mix(0.56, 0.34, cleave) + (grain - 0.5) * 0.08;
    rough = clamp(rough, 0.28, 0.72);
    vec3 F0 = vec3(0.038);

    // Hero-only soft shadow & AO
    float shKey = calcSoftShadow(p, vec3(0.0, 1.0, 0.0), Lkey, 4.0, (lightMode == 2) ? 14.0 : 10.0);
    float ao = calcAO(p, vec3(0.0, 1.0, 0.0));

    float NoV = max(dot(N, V), 0.001);

    // Key light
    float NoL = max(dot(N, Lkey), 0.0);
    vec3 H = normalize(V + Lkey);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    vec3 F = F_Schlick(VoH, F0);
    float D = D_GGX(NoH, rough * rough);
    float G = G_Smith(NoV, NoL, rough * rough);
    vec3 specKey = (D * G * F) / (4.0 * NoV * NoL + 1e-4);
    vec3 diffKey = (1.0 - F) * albedo / 3.14159265;
    vec3 col = (diffKey + specKey) * keyCol * NoL * shKey;

    // Rim light
    float NoLr = max(dot(N, Lrim), 0.0);
    vec3 Hr = normalize(V + Lrim);
    vec3 Fr = F_Schlick(max(dot(V, Hr), 0.0), F0);
    float Dr = D_GGX(max(dot(N, Hr), 0.0), rough * rough);
    float Gr = G_Smith(NoV, NoLr, rough * rough);
    vec3 specRim = (Dr * Gr * Fr) / (4.0 * NoV * NoLr + 1e-4);
    col += ((1.0 - Fr) * albedo / 3.14159265 + specRim) * rimCol * NoLr * mix(0.35, 1.0, ao);

    // Studio environment ambient + specular reflection
    vec3 R = reflect(-V, N);
    vec3 envSpec = sampleStudioEnv(R, lightMode);
    vec3 envDiff = sampleStudioEnv(N, lightMode);
    vec3 Fenv = F_Schlick(NoV, F0);
    col += albedo * envDiff * 0.48 * ao;
    col += envSpec * Fenv * (1.0 - rough * 0.65) * ao * 0.85;

    // Gentle tabletop studio vignette falloff
    float vig = smoothstep(4.8, 1.2, rBase);
    col *= mix(0.45, 1.0, vig);

    return col;
}

// -----------------------------------------------------------------------------
// Frosted-White Halite Hopper Crystal Shading (SSS + Crisp 90-deg Edge Specular)
// -----------------------------------------------------------------------------
vec3 shadeSaltCrystal(vec3 p, vec3 Ngeom, vec3 V, vec3 Lkey, vec3 keyCol, vec3 Lrim, vec3 rimCol, int lightMode) {
    // Subtle halite cleavage micro-striations & frosted brine micro-texture
    float micro1 = fbm3(p * 34.0);
    float micro2 = noise3D(p * 120.0);
    vec3 gN = vec3(
        fbm3(p * 34.0 + vec3(0.08, 0.0, 0.0)) - micro1,
        fbm3(p * 34.0 + vec3(0.0, 0.08, 0.0)) - micro1,
        fbm3(p * 34.0 + vec3(0.0, 0.0, 0.08)) - micro1
    );
    vec3 N = normalize(Ngeom + gN * 0.14);

    // Edge / ridge detection for bright crisp 90-degree cubic step highlights
    float dCenter = mapHero(p);
    float dLap = (
        mapHero(p + vec3(0.008, 0.0, 0.0)) + mapHero(p - vec3(0.008, 0.0, 0.0)) +
        mapHero(p + vec3(0.0, 0.008, 0.0)) + mapHero(p - vec3(0.0, 0.008, 0.0)) +
        mapHero(p + vec3(0.0, 0.0, 0.008)) + mapHero(p - vec3(0.0, 0.0, 0.008))
    ) / 6.0 - dCenter;
    float edgeHighlight = clamp(dLap * 48.0, 0.0, 1.0);

    // Frosted-white halite base albedo (pure mineral white with subtle micro-frost variation)
    vec3 baseWhite = (lightMode == 1) ? vec3(0.84) : vec3(0.86, 0.87, 0.89);
    vec3 frostTint = (lightMode == 1) ? vec3(0.76) : vec3(0.78, 0.81, 0.84);
    vec3 albedo = mix(frostTint, baseWhite, 0.55 + 0.35 * micro1 + 0.10 * micro2);
    albedo = mix(albedo, vec3(0.95), edgeHighlight * 0.28);

    // Halite NaCl IOR = 1.544 -> F0 = 0.046
    vec3 F0 = vec3(0.046);
    float roughSharp = mix(0.16, 0.09, edgeHighlight); // Crisp specular edge glints
    float roughFrost = mix(0.46, 0.34, micro1);        // Satin frosted crystal face

    float ao = calcAO(p, Ngeom);
    float shKey = calcSoftShadow(p, Ngeom, Lkey, 2.8, 12.0);
    float sssKey = calcThicknessSSS(p, Lkey);
    float sssRim = calcThicknessSSS(p, Lrim);

    float NoV = max(dot(N, V), 0.001);
    float NoL = max(dot(N, Lkey), 0.0);

    // Wrapped translucent diffuse for frosted halite
    float wrapDiff = clamp((dot(N, Lkey) + 0.42) / 1.42, 0.0, 1.0);
    vec3 sssTint = (lightMode == 1) ? vec3(0.92) : vec3(0.98, 0.96, 0.92);

    // Forward-scattering backlit halite translucency (strongest when backlit or on thin edges)
    vec3 Hback = normalize(Lkey + N * 0.35);
    float backScatter = pow(clamp(dot(V, -Hback), 0.0, 1.0), 3.0);
    float sssBoost = (lightMode == 3) ? 1.55 : 0.72;
    vec3 sssTerm = sssTint * keyCol * (backScatter * 0.65 + sssKey * 0.45) * sssBoost * mix(0.45, 1.0, shKey * 0.5 + 0.5);

    // Rim / secondary translucency
    vec3 HbackRim = normalize(Lrim + N * 0.35);
    float backRim = pow(clamp(dot(V, -HbackRim), 0.0, 1.0), 2.5);
    sssTerm += sssTint * rimCol * (backRim * 0.45 + sssRim * 0.30) * 0.48;

    // Dual-lobe GGX specular (key light)
    vec3 H = normalize(V + Lkey);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    vec3 F = F_Schlick(VoH, F0);
    float specSharp = (D_GGX(NoH, roughSharp * roughSharp) * G_Smith(NoV, NoL, roughSharp * roughSharp)) / (4.0 * NoV * NoL + 1e-4);
    float specBroad = (D_GGX(NoH, roughFrost * roughFrost) * G_Smith(NoV, NoL, roughFrost * roughFrost)) / (4.0 * NoV * NoL + 1e-4);
    vec3 specKey = F * (specSharp * (0.62 + 0.55 * edgeHighlight) + specBroad * 0.38);

    // Rim light specular + diffuse
    float NoLr = max(dot(N, Lrim), 0.0);
    vec3 Hr = normalize(V + Lrim);
    float NoHr = max(dot(N, Hr), 0.0);
    vec3 Fr = F_Schlick(max(dot(V, Hr), 0.0), F0);
    float specRimSharp = (D_GGX(NoHr, roughSharp * roughSharp) * G_Smith(NoV, NoLr, roughSharp * roughSharp)) / (4.0 * NoV * NoLr + 1e-4);
    vec3 specRim = Fr * specRimSharp * (0.55 + 0.45 * edgeHighlight);

    // Combine direct lighting
    vec3 col = vec3(0.0);
    col += (albedo / 3.14159265) * keyCol * wrapDiff * mix(0.28, 1.0, shKey) * 0.92;
    col += specKey * keyCol * NoL * mix(0.18, 1.0, shKey);
    col += (albedo / 3.14159265) * rimCol * max(dot(N, Lrim) * 0.7 + 0.3, 0.0) * 0.36 * ao;
    col += specRim * rimCol * NoLr;
    col += sssTerm * albedo * 0.46;

    // Studio environment reflection & softbox glints
    vec3 R = reflect(-V, N);
    vec3 envSpec = sampleStudioEnv(R, lightMode);
    vec3 envDiff = sampleStudioEnv(N, lightMode);
    vec3 Fenv = F_Schlick(NoV, F0);

    // Deep hollow terraces get richer AO contrast; outer rims gleam with studio softboxes
    col += albedo * envDiff * 0.42 * ao;
    col += envSpec * Fenv * (0.75 + 0.65 * edgeHighlight) * mix(0.45, 1.0, ao);

    // Subtle internal crystal sparkle on sharp edges facing studio softboxes
    float glint = pow(max(dot(R, Lkey), 0.0), 48.0) * edgeHighlight * shKey;
    col += keyCol * glint * 0.24;

    return col;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping
// -----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Raymarcher
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4 view, 1 = ~2.5x Macro close-up
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(0.26, 0.78, 1.12);
        ta = vec3(0.03, 0.28, 0.16);
        fl = 3.05;
    } else {
        ro = vec3(0.0, 2.18, 3.88);
        ta = vec3(0.0, 0.16, 0.04);
        fl = 1.95;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // Lighting rig by uLightMode (0=hero, 1=neutral grayscale, 2=grazing, 3=backlit)
    vec3 Lkey, keyCol, Lrim, rimCol;
    if (uLightMode == 1) {
        // Pure neutral grayscale studio rig
        Lkey   = normalize(vec3(-0.62, 0.68, 0.39));
        keyCol = vec3(1.55);
        Lrim   = normalize(vec3(0.70, 0.45, -0.55));
        rimCol = vec3(0.72);
    } else if (uLightMode == 2) {
        // Grazing raking light across slate bench & stepped crystal facets
        Lkey   = normalize(vec3(-0.88, 0.24, 0.41));
        keyCol = vec3(1.95, 1.82, 1.66);
        Lrim   = normalize(vec3(0.76, 0.36, -0.53));
        rimCol = vec3(0.58, 0.65, 0.76);
    } else if (uLightMode == 3) {
        // Strong backlit translucent halite showcase
        Lkey   = normalize(vec3(0.18, 0.44, -0.88));
        keyCol = vec3(2.05, 1.96, 1.84);
        Lrim   = normalize(vec3(-0.62, 0.56, 0.55));
        rimCol = vec3(0.62, 0.66, 0.72);
    } else {
        // Mode 0: Hero museum studio softbox rig
        Lkey   = normalize(vec3(-0.62, 0.68, 0.39));
        keyCol = vec3(1.62, 1.58, 1.52);
        Lrim   = normalize(vec3(0.70, 0.45, -0.55));
        rimCol = vec3(0.68, 0.74, 0.84);
    }

    // Sphere-trace primary ray
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float d = map(p);
        if (d < 0.00045 * (1.0 + t * 0.25)) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        // Zero-Bug Rule #2: exact bench vs hero classification
        bool isBench = (p.y <= dHero + 0.001);
        vec3 V = -rd;

        if (isBench) {
            col = shadeSlateBench(p, V, Lkey, keyCol, Lrim, rimCol, uLightMode);
        } else {
            vec3 N = calcNormal(p);
            col = shadeSaltCrystal(p, N, V, Lkey, keyCol, Lrim, rimCol, uLightMode);
        }

        // Subtle atmospheric studio depth blend near horizon
        vec3 bg = sampleStudioEnv(rd, uLightMode) * 0.42;
        float fog = 1.0 - exp(-0.012 * t * t);
        col = mix(col, bg, clamp(fog, 0.0, 0.85));
    } else {
        // Dark studio backdrop with gentle studio softbox falloff
        col = sampleStudioEnv(rd, uLightMode) * 0.42;
    }

    // Exposure & ACES filmic tone mapping (calibrated for hero lum 15-235, 0% black/clipped)
    col *= 0.80;
    col = acesFilm(col);

    // Pure neutral grayscale enforcement for uLightMode == 1
    if (uLightMode == 1) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col = vec3(lum);
    }

    // sRGB gamma encode + subtle lift to prevent 0% crushed black and keep peak <= 235
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    col = clamp(col * 0.90 + 0.02, 0.0, 0.92);

    fragColor = vec4(col, 1.0);
}
