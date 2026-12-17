#version 300 es
// Wet sweat beads on skin: 3D curved anatomical skin specimen with refractive,
// surface-tension-flattened sweat droplets of varied sizes coalescing and slowly
// sliding along skin micro-furrows, lowering roughness, darkening wetted epidermis,
// and casting bright caustics onto the skin beneath.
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

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, s, -s, c);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-5), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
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

float fbm2(vec2 p) {
    float s = 0.54 * vnoise2(p);
    s += 0.28 * vnoise2(p * 2.09 + vec2(11.4, 5.2));
    s += 0.18 * vnoise2(p * 4.17 + vec2(3.7, 17.8));
    return s;
}

float sdRoundBox2(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// -----------------------------------------------------------------------------
// Downhill slope basis & curved anatomical skin specimen
// -----------------------------------------------------------------------------
// Downhill direction along the gently tilted skin dome
const vec2 G_DIR  = vec2(0.7071, 0.7071);
const vec2 G_PERP = vec2(-0.7071, 0.7071);

// Macro + subtle meso anatomical dome height of the skin specimen
float skinMacroY(vec2 xz) {
    // Convex forearm/clavicle contour, higher at back-left, gently sloping to front-right
    float rx = xz.x / 0.92;
    float rz = xz.y / 0.72;
    float dome = 0.315 * exp(-0.48 * (rx * rx + rz * rz));
    float tilt = -0.055 * dot(xz, G_DIR);
    float contour = 0.016 * sin(xz.x * 2.4 - xz.y * 1.6);
    return max(0.05, 0.055 + dome + tilt + contour);
}

// Triangulated Langer-line skin furrow relief (continuous 2D height field)
// Returns vec2(furrowHeight, poreMask)
vec2 skinMicroRelief(vec2 xz, float aaFilter) {
    // Organic domain warp so tension lines bend naturally over anatomy
    vec2 warp = vec2(fbm2(xz * 3.8 + 1.3), fbm2(xz * 3.8 + vec2(9.2, 4.1))) - 0.5;
    vec2 q = xz + 0.075 * warp;

    // Three intersecting anatomical Langer tension families (~60 deg apart)
    vec2 p1 = rot2(0.32) * q * 24.0;
    vec2 p2 = rot2(-0.74) * q * 22.0;
    vec2 p3 = rot2(1.38) * q * 28.0;

    float g1 = abs(fract(p1.y + 0.18 * sin(p1.x * 0.9)) - 0.5) * 2.0;
    float g2 = abs(fract(p2.y + 0.16 * sin(p2.x * 0.85)) - 0.5) * 2.0;
    float g3 = abs(fract(p3.y + 0.14 * sin(p3.x * 1.1)) - 0.5) * 2.0;

    // Sharp V-grooves at furrow lines, smooth convex skin polygons between them
    float f1 = smoothstep(0.0, 0.24, g1);
    float f2 = smoothstep(0.0, 0.26, g2);
    float f3 = smoothstep(0.0, 0.30, g3);

    float primary = min(f1, f2);
    float secondary = mix(1.0, f3, 0.45);
    float furrow = primary * secondary;

    // Hair-follicle pores seated at primary furrow intersections
    float inter = (1.0 - f1) * (1.0 - f2);
    vec2 poreCell = floor(p1 * 0.5);
    float poreRnd = hash21(poreCell);
    float pore = inter * smoothstep(0.42, 0.85, poreRnd);

    // Filter high-frequency relief smoothly against pixel footprint
    float h = mix(0.75, furrow, aaFilter) - 0.38 * pore * aaFilter;
    return vec2(h, pore * aaFilter);
}

// Specimen footprint SDF (negative inside skin pad)
float skinFootprint(vec2 xz) {
    vec2 q = rot2(-0.08) * xz;
    return sdRoundBox2(q, vec2(0.84, 0.64), 0.24);
}

// Full 3D skin specimen SDF (grounded on studio bench y = 0.0)
float skinSDF(vec3 p) {
    float fp = skinFootprint(p.xz);
    float topY = skinMacroY(p.xz);
    // Mask meso-scale Langer furrow grooves smoothly off the beveled side walls
    float topMask = 1.0 - smoothstep(-0.14, -0.02, fp);
    vec2 rel = skinMicroRelief(p.xz, 0.55);
    float surfY = topY + (rel.x - 0.85) * 0.0022 * topMask;

    // Smoothly rounded anatomical pad side walls
    float edgeTaper = smoothstep(-0.22, 0.02, fp);
    float dTop = p.y - (surfY - 0.045 * edgeTaper * edgeTaper);
    float dSide = fp;
    float dBot = -p.y + 0.001;

    float dPad = smax(dTop, dSide, 0.055);
    dPad = smax(dPad, dBot, 0.018);
    return dPad;
}

// -----------------------------------------------------------------------------
// Hero Sliding & Coalescing Droplets + Trailing Wet Streaks
// -----------------------------------------------------------------------------
// Returns vec4(centerX, centerZ, radius, trailLength) for hero droplet idx (0..5)
vec4 getHeroDrop(int idx) {
    float openBoost = 1.0 + 0.16 * sat(uOpen);
    float t = uTime;

    // Parameters: (u0, v0, speed, baseRadius, phase)
    float u0, v0, spd, r, ph;
    if (idx == 0) {
        // Primary hero coalescing bead (top-left of coalescing pair at t=0)
        u0 = -0.06; v0 = -0.09; spd = 0.075; r = 0.082; ph = 0.4;
    } else if (idx == 1) {
        // Companion bead actively coalescing with bead 0 via surface-tension bridge
        u0 = 0.02;  v0 = 0.015; spd = 0.045; r = 0.068; ph = 1.7;
    } else if (idx == 2) {
        // Large plump gravity-sagging droplet lower-left
        u0 = -0.34; v0 = 0.12;  spd = 0.088; r = 0.092; ph = 2.6;
    } else if (idx == 3) {
        // Mid-sized gliding bead upper-right
        u0 = 0.30;  v0 = -0.18; spd = 0.065; r = 0.064; ph = 3.9;
    } else if (idx == 4) {
        // Lower-right fast runner with crisp glistening trail
        u0 = 0.24;  v0 = 0.20;  spd = 0.080; r = 0.072; ph = 5.1;
    } else {
        // Upper-center-left secondary bead
        u0 = -0.26; v0 = -0.28; spd = 0.055; r = 0.056; ph = 0.9;
    }

    // Subtle stick-slip motion along skin micro-furrows
    float slide = spd * (t + 0.14 * sin(t * 1.35 + ph));
    float v = v0 + slide;
    // Smooth periodic wrap if uTime runs long, staying on the specimen
    v = mod(v + 0.52, 1.04) - 0.52;
    // Slight furrow-guided lateral meander
    float u = u0 + 0.032 * sin(v * 5.4 + ph) + 0.012 * sin(v * 11.2 - ph * 1.3);

    vec2 c = G_PERP * u + G_DIR * v;
    float trailLen = 0.34 + 0.16 * sat(slide * 2.5 + 0.35 + 0.3 * sat(uOpen));
    return vec4(c.x, c.y, r * openBoost, trailLen);
}

// Evaluate true 3D sessile droplet cap SDF at point p given center c, radius R, and skin height topY
float sessileDropSDF(vec3 p, vec2 c, float R, float topY) {
    vec2 dxy = p.xz - c;
    // Project into downhill/cross-slope frame for gravity-induced teardrop asymmetry
    float vAlong = dot(dxy, G_DIR);
    float uCross = dot(dxy, G_PERP);

    float bigMask = smoothstep(0.025, 0.095, R);
    // Gravity shifts the apex slightly downhill and elongates the footprint
    float sagShift = 0.14 * R * bigMask;
    float vShifted = vAlong - sagShift;
    float elongV = 1.0 + 0.14 * bigMask;
    float elongU = 1.0 - 0.05 * bigMask;

    // Surface-tension flattening: small micro-beads are nearly hemispherical, large beads flatter
    float hScale = mix(0.72, 0.45, bigMask);
    float dropCenterH = -0.14 * R * hScale;

    float h = p.y - topY;
    // Slight tapered rear tail for large sliding droplets (strictly ordered smoothstep)
    float tailTaper = 1.0 - 0.12 * bigMask * (1.0 - smoothstep(-R, 0.0, vAlong));
    vec3 q = vec3(
        uCross / max(R * elongU * tailTaper, 1e-4),
        vShifted / max(R * elongV, 1e-4),
        (h - dropCenterH) / max(R * hScale, 1e-4)
    );
    return (length(q) - 1.0) * (R * hScale * 0.80);
}

// Compute trailing wet streak mask & swept-wake mask from all 6 hero droplets
// Returns vec2(wetTrailMask, wakeClearMask)
vec2 evalWetTrails(vec2 xz) {
    float wet = 0.0;
    float wake = 0.0;
    float vP = dot(xz, G_DIR);
    float uP = dot(xz, G_PERP);

    for (int i = 0; i < 6; i++) {
        vec4 hd = getHeroDrop(i);
        vec2 c = hd.xy;
        float R = hd.z;
        float trailLen = hd.w;

        // Droplet immediate wetted halo
        float distC = length(xz - c);
        wet = max(wet, 1.0 - smoothstep(R * 0.92, R * 1.38, distC));

        // Uphill trailing wet streak along the droplet's meandering path
        float vC = dot(c, G_DIR);
        float uC = dot(c, G_PERP);
        float behind = vC - vP;
        if (behind > -0.02 && behind < trailLen) {
            float age = sat(behind / max(trailLen, 1e-4));
            // Approximate meandering centerline behind the droplet
            float ph = float(i) * 1.3 + 0.4;
            float uPath = uC + 0.032 * (sin(vP * 5.4 + ph) - sin(vC * 5.4 + ph));
            float du = abs(uP - uPath);
            float halfW = R * mix(0.68, 0.24, age);
            float inTrail = (1.0 - smoothstep(halfW * 0.55, halfW * 1.15, du))
                          * smoothstep(-0.015, 0.03, behind)
                          * (1.0 - smoothstep(0.65, 1.0, age));
            wet = max(wet, inTrail * 0.92);
            wake = max(wake, (1.0 - smoothstep(R * 0.7, R * 1.35, du)) * (1.0 - age));
        }
    }
    return vec2(sat(wet), sat(wake));
}

// Medium & fine cellular sessile droplets on the curved skin surface
float gridDropletsSDF(vec3 p, float topY, float wakeClear) {
    float dMin = 1e4;
    float fp = skinFootprint(p.xz);
    if (fp > -0.06) return dMin;

    float edgeKeep = 1.0 - smoothstep(-0.22, -0.08, fp);
    float openScale = 1.0 + 0.22 * sat(uOpen);

    // Tier A: Medium sessile droplets (3x3 jittered cells)
    const float cellA = 0.145;
    vec2 gA = p.xz / cellA;
    vec2 iA = floor(gA);
    for (int oy = -1; oy <= 1; oy++) {
        for (int ox = -1; ox <= 1; ox++) {
            vec2 id = iA + vec2(float(ox), float(oy));
            vec2 rnd = hash22(id + vec2(17.3, 41.9));
            float occ = hash21(id + vec2(93.1, 12.7));
            if (occ < (0.34 - 0.14 * sat(uOpen))) continue;

            vec2 center = (id + 0.20 + 0.60 * rnd) * cellA;
            if (skinFootprint(center) > -0.12) continue;

            float R = mix(0.014, 0.038, safePow(rnd.x, 1.4)) * edgeKeep * openScale;
            // Reduce medium droplets inside hero swept wakes
            R *= (1.0 - 0.72 * wakeClear);
            if (R < 0.006) continue;

            float cY = skinMacroY(center);
            float d = sessileDropSDF(p, center, R, cY);
            dMin = smin(dMin, d, 0.006);
        }
    }

    // Tier B: Fine condensation micro-beads (exact conservative height lower bound)
    float tierBLB = max(abs(p.y - topY) - 0.018, 0.0);
    if (tierBLB < dMin) {
        const float cellB = 0.064;
        vec2 gB = p.xz / cellB;
        vec2 iB = floor(gB);
        for (int oy = -1; oy <= 1; oy++) {
            for (int ox = -1; ox <= 1; ox++) {
                vec2 id = iB + vec2(float(ox), float(oy));
                vec2 rnd = hash22(id + vec2(71.2, 29.4));
                float occ = hash21(id + vec2(5.8, 83.4));
                if (occ < (0.44 - 0.16 * sat(uOpen))) continue;

                vec2 center = (id + 0.22 + 0.56 * rnd) * cellB;
                if (skinFootprint(center) > -0.12) continue;

                float R = mix(0.0065, 0.0145, rnd.y) * edgeKeep * openScale * (1.0 - 0.90 * wakeClear);
                if (R < 0.0045) continue;

                float cY = skinMacroY(center);
                float d = sessileDropSDF(p, center, R, cY);
                dMin = min(dMin, d);
            }
        }
    }
    return dMin;
}

// Combined 3D sweat droplet SDF (hero coalescing beads + medium/micro grid beads)
float dropletsSDF(vec3 p) {
    float topY = skinMacroY(p.xz);
    // Bounding-slab early exit: droplets only exist within 0.12 of the skin surface
    float h = p.y - topY;
    if (h > 0.13 || h < -0.05) return max(abs(h) - 0.11, 0.02);

    float fp = skinFootprint(p.xz);
    if (fp > 0.08) return fp;

    // Hero sliding & coalescing droplets (smooth-min produces realistic meniscus bridges!)
    float dHero = 1e4;
    for (int i = 0; i < 6; i++) {
        vec4 hd = getHeroDrop(i);
        float cY = skinMacroY(hd.xy);
        float d = sessileDropSDF(p, hd.xy, hd.z, cY);
        dHero = smin(dHero, d, 0.022);
    }

    vec2 trails = evalWetTrails(p.xz);
    float dGrid = gridDropletsSDF(p, topY, trails.y);

    // Smooth-min coalescing between hero and nearby medium droplets
    float dAll = smin(dHero, dGrid, 0.008);
    // Conservative Lipschitz factor accounting for curved skin slope
    return dAll * 0.85;
}

// Distance-only map(p) for fast raymarching, normals, and soft shadows
float map(vec3 p) {
    float dSkin = skinSDF(p);
    if (dSkin > 0.14) return dSkin;
    float dDrop = dropletsSDF(p);
    return min(dSkin, dDrop);
}

// -----------------------------------------------------------------------------
// Raymarching & Normals
// -----------------------------------------------------------------------------
float trace(vec3 ro, vec3 rd, float maxT) {
    float t = 0.002;
    for (int i = 0; i < 150; i++) {
        float d = map(ro + rd * t);
        if (d < 0.00038) return t;
        float stepScale = (d < 0.03) ? 0.68 : 0.85;
        t += max(0.0003, d * stepScale);
        if (t > maxT) break;
    }
    return -1.0;
}

vec3 calcNormal(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * map(p + e.xyy) +
        e.yyx * map(p + e.yyx) +
        e.yxy * map(p + e.yxy) +
        e.xxx * map(p + e.xxx)
    );
}

vec3 calcSkinNormal(vec3 p, float eps) {
    vec2 e = vec2(eps, -eps);
    return safeNorm(
        e.xyy * skinSDF(p + e.xyy) +
        e.yyx * skinSDF(p + e.yyx) +
        e.yxy * skinSDF(p + e.yxy) +
        e.xxx * skinSDF(p + e.xxx)
    );
}

float softShadow(vec3 ro, vec3 rd, float maxT, float k) {
    float res = 1.0;
    float t = 0.012;
    for (int i = 0; i < 32; i++) {
        float d = skinSDF(ro + rd * t);
        if (d < 0.0003) return 0.05;
        res = min(res, clamp(k * d / t, 0.05, 1.0));
        t += clamp(d * 0.80, 0.008, 0.16);
        if (t > maxT) break;
    }
    return res;
}

// -----------------------------------------------------------------------------
// Procedural Studio Sky (softboxes + negative-fill flags)
// -----------------------------------------------------------------------------
vec3 studioSky(vec3 d, vec3 p, float rough) {
    vec3 c = mix(vec3(0.04, 0.044, 0.052), vec3(0.24, 0.27, 0.31), smoothstep(-0.22, 0.85, d.y));
    vec3 a = safeNorm(d + vec3(0.06 * p.x, 0.025 * p.y, 0.07 * p.z));
    vec2 uv = a.xz / max(0.14, a.y);
    float blur = 0.055 + rough * 0.85;

    // Overhead warm-white main softbox (gives crisp studio catchlights in every bead!)
    float keyPanel = 1.0 - smoothstep(-blur, blur, max(abs(uv.x + 0.52) - 0.62, abs(uv.y - 0.22) - 0.72));
    // Cool right rim strip
    float fillStrip = 1.0 - smoothstep(-blur, blur, max(abs(uv.x - 1.25) - 0.20, abs(uv.y + 0.15) - 1.35));
    // Negative-fill black flag for high-contrast water reflections
    float negFlag = 1.0 - smoothstep(-blur, blur, max(abs(uv.y + 1.48) - 0.32, abs(uv.x) - 1.65));
    float above = smoothstep(0.04, 0.22, a.y);

    float az = (abs(a.x) + abs(a.z) > 1e-6) ? atan(a.z, a.x) : 0.0;
    float sideWin = exp(-sq((az + 1.15) / (0.12 + rough * 0.48))) *
                    smoothstep(-0.30, 0.0, a.y) * (1.0 - smoothstep(0.45, 0.82, a.y));

    vec3 keyCol  = (uLightMode == 1) ? vec3(2.1) : vec3(2.25, 2.15, 2.02);
    vec3 fillCol = (uLightMode == 1) ? vec3(1.3) : vec3(1.35, 1.58, 1.92);
    vec3 winCol  = (uLightMode == 1) ? vec3(1.2) : vec3(1.42, 1.32, 1.18);

    c += winCol * sideWin;
    c = c * (1.0 - 0.82 * negFlag * above) + above * (keyCol * keyPanel + fillCol * fillStrip);

    if (uLightMode == 3) {
        float backPanel = exp(-sq((az + 1.55) / (0.28 + rough * 0.42))) * smoothstep(-0.15, 0.35, a.y);
        c = c * 0.42 + vec3(3.1, 2.8, 2.4) * backPanel;
    }
    return c;
}

float ggxSpec(vec3 n, vec3 v, vec3 l, float rough) {
    vec3 h = safeNorm(v + l);
    float ndl = max(dot(n, l), 0.0);
    float ndv = max(dot(n, v), 0.02);
    float ndh = max(dot(n, h), 0.0);
    float a2 = max(0.0025, safePow(rough, 4.0));
    float denom = PI * sq(ndh * ndh * (a2 - 1.0) + 1.0);
    return min(8.0, a2 * ndl / max(denom * 4.0 * (ndl + 0.12) * (ndv + 0.12), 1e-5));
}

// -----------------------------------------------------------------------------
// Lighting Rig (supports all 4 uLightMode settings)
// -----------------------------------------------------------------------------
void getLights(vec3 p, out vec3 keyDir, out vec3 keyCol, out vec3 fillDir, out vec3 fillCol, out vec3 rimDir, out vec3 rimCol) {
    if (uLightMode == 1) {
        keyDir  = safeNorm(vec3(-1.8, 3.0, 2.2) - p * 0.22);
        keyCol  = vec3(0.98);
        fillDir = safeNorm(vec3(2.5, 1.8, 0.9) - p * 0.2);
        fillCol = vec3(0.28);
        rimDir  = safeNorm(vec3(0.3, 1.9, -2.8) - p * 0.2);
        rimCol  = vec3(0.32);
    } else if (uLightMode == 2) {
        // Grazing raking light across the skin furrows & droplet domes
        keyDir  = safeNorm(vec3(-3.5, 0.85, 1.15) - p * 0.2);
        keyCol  = vec3(1.42, 1.30, 1.14);
        fillDir = safeNorm(vec3(2.2, 1.6, 1.4) - p * 0.2);
        fillCol = vec3(0.18, 0.22, 0.30);
        rimDir  = safeNorm(vec3(1.1, 1.2, -2.5) - p * 0.2);
        rimCol  = vec3(0.32, 0.36, 0.44);
    } else if (uLightMode == 3) {
        // Backlit / rim light revealing hemoglobin SSS and luminous droplet caustics
        keyDir  = safeNorm(vec3(0.2, 1.35, -3.2) - p * 0.2);
        keyCol  = vec3(1.58, 1.36, 1.08);
        fillDir = safeNorm(vec3(-2.0, 2.2, 2.2) - p * 0.2);
        fillCol = vec3(0.22, 0.26, 0.34);
        rimDir  = safeNorm(vec3(2.3, 1.1, -1.8) - p * 0.2);
        rimCol  = vec3(0.82, 0.68, 0.54);
    } else {
        // Studio hero lighting (balanced for crisp catchlights & caustics over rich skin)
        keyDir  = safeNorm(vec3(-1.8, 3.0, 2.1) - p * 0.22);
        keyCol  = vec3(1.12, 1.03, 0.92);
        fillDir = safeNorm(vec3(2.6, 1.9, 0.8) - p * 0.2);
        fillCol = vec3(0.24, 0.31, 0.42);
        rimDir  = safeNorm(vec3(0.5, 2.0, -2.7) - p * 0.2);
        rimCol  = vec3(0.46, 0.43, 0.40);
    }
}

// -----------------------------------------------------------------------------
// Droplet Cast Shadow Ring & Bright Refractive Caustics on Skin Beneath
// -----------------------------------------------------------------------------
// Returns vec2(shadowFactor, causticBoost)
vec2 evalDropletCaustics(vec2 xz, vec3 keyDir) {
    // Tangent projection of light direction onto skin plane
    vec2 lightXZ = keyDir.xz / max(keyDir.y, 0.28);
    float lightShift = clamp(length(lightXZ), 0.15, 1.35);
    vec2 shiftDir = (length(lightXZ) > 1e-4) ? (-lightXZ / length(lightXZ)) : vec2(0.7, -0.7);

    float sh = 1.0;
    float caustic = 0.0;

    // 1. Hero droplets cast prominent annular shadows & bright focused caustics
    for (int i = 0; i < 6; i++) {
        vec4 hd = getHeroDrop(i);
        vec2 c = hd.xy;
        float R = hd.z;

        // Shadow center shifted away from key light
        vec2 shC = c + shiftDir * (R * 0.36 * lightShift);
        float dSh = length(xz - shC) / max(R, 1e-4);
        // Dark annular rim shadow around droplet perimeter
        float ringSh = 1.0 - 0.54 * exp(-sq((dSh - 0.86) / 0.38)) * (1.0 - smoothstep(0.75, 1.45, dSh));
        float coreSh = 1.0 - 0.32 * (1.0 - smoothstep(0.0, 1.05, dSh));
        sh = min(sh, ringSh * coreSh);

        // Concentrated refractive caustic hot-spot shifted slightly further away from light
        vec2 caustC = c + shiftDir * (R * 0.58 * lightShift);
        float dCaust = length(xz - caustC) / max(R * 0.46, 1e-4);
        caustic += 1.65 * exp(-dCaust * dCaust * 1.35);
    }

    // 2. Medium cellular droplets cast tiny crisp caustics & soft shadows
    const float cellA = 0.145;
    vec2 iA = floor(xz / cellA);
    float openScale = 1.0 + 0.22 * sat(uOpen);
    for (int oy = -1; oy <= 1; oy++) {
        for (int ox = -1; ox <= 1; ox++) {
            vec2 id = iA + vec2(float(ox), float(oy));
            float occ = hash21(id + vec2(93.1, 12.7));
            if (occ < (0.34 - 0.14 * sat(uOpen))) continue;
            vec2 rnd = hash22(id + vec2(17.3, 41.9));
            vec2 c = (id + 0.20 + 0.60 * rnd) * cellA;
            if (skinFootprint(c) > -0.12) continue;

            float R = mix(0.014, 0.038, safePow(rnd.x, 1.4)) * openScale;
            vec2 shC = c + shiftDir * (R * 0.38 * lightShift);
            float dSh = length(xz - shC) / max(R, 1e-4);
            sh = min(sh, 1.0 - 0.40 * exp(-sq(dSh - 0.75) * 3.5) * (1.0 - smoothstep(0.60, 1.35, dSh)));

            vec2 caustC = c + shiftDir * (R * 0.56 * lightShift);
            float dCaust = length(xz - caustC) / max(R * 0.48, 1e-4);
            caustic += 1.05 * exp(-dCaust * dCaust * 1.6);
        }
    }

    return vec2(clamp(sh, 0.22, 1.0), min(caustic, 2.6));
}

// -----------------------------------------------------------------------------
// Skin Shading (Two-layer Hemoglobin/Melanin SSS, Wet Darkening, Langer Micro-Detail)
// -----------------------------------------------------------------------------
vec3 shadeSkin(vec3 p, vec3 nBase, vec3 rd, float pxSize, float fwHint, bool underDroplet) {
    // Anti-aliased micro-detail filter
    float aaScale = clamp(fwHint, pxSize * 0.6, pxSize * 3.5);
    float microAA = 1.0 - smoothstep(0.0014, 0.0085, aaScale);

    // Mask Langer micro-furrow normal perturbation & groove shading cleanly off vertical bevel walls
    float fp = skinFootprint(p.xz);
    float topMask = (1.0 - smoothstep(-0.14, -0.02, fp)) * smoothstep(0.35, 0.78, nBase.y);

    // Langer micro-furrow height & clamped finite-difference micro-normal
    float epsM = max(0.0016, pxSize * 0.85);
    vec2 relC = skinMicroRelief(p.xz, microAA);
    vec2 relX = skinMicroRelief(p.xz + vec2(epsM, 0.0), microAA);
    vec2 relZ = skinMicroRelief(p.xz + vec2(0.0, epsM), microAA);

    float dhdx = clamp((relX.x - relC.x) / epsM, -55.0, 55.0);
    float dhdz = clamp((relZ.x - relC.x) / epsM, -55.0, 55.0);

    // Wetness from trailing streaks, droplet contact halos, and uOpen baseline moisture
    vec2 trails = evalWetTrails(p.xz);
    float wetness = max(trails.x, 0.14 * sat(uOpen)) * topMask;
    if (underDroplet) wetness = 1.0;

    // Water partially levels out micro-furrows inside wet trails (lower micro-normal amplitude)
    float bumpAmp = mix(0.0030, 0.0012, wetness) * topMask;
    vec3 n = safeNorm(nBase + vec3(-dhdx, 0.0, -dhdz) * bumpAmp);

    // Physically grounded linear epidermis albedo: natural melanin/hemoglobin mottling
    float mottle = fbm2(p.xz * 4.5 + vec2(2.1, 6.4));
    float fineVar = vnoise2(p.xz * 26.0);
    vec3 skinLight = vec3(0.46, 0.29, 0.21);
    vec3 skinWarm  = vec3(0.35, 0.20, 0.14);
    vec3 baseAlbedo = mix(skinWarm, skinLight, 0.35 + 0.50 * mottle);
    // Subtle capillary pinkness in micro-mottle and slight darkening inside Langer furrows & pores
    baseAlbedo = mix(baseAlbedo, vec3(0.44, 0.21, 0.16), 0.16 * fineVar);
    baseAlbedo *= mix(1.0, 0.87 + 0.15 * relC.x, topMask);
    baseAlbedo *= 1.0 - 0.18 * relC.y * topMask;

    // Physical wet epidermis darkening: water fills air gaps in stratum corneum -> deeper absorption
    baseAlbedo *= mix(1.0, 0.70, wetness);

    if (uLightMode == 1) {
        float lum = dot(baseAlbedo, vec3(0.299, 0.587, 0.114));
        baseAlbedo = vec3(mix(0.14, 0.44, sat(lum * 1.45)));
    }

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(p + nBase * 0.003, keyDir, 2.0, 5.5);
    vec2 caust = evalDropletCaustics(p.xz, keyDir);
    float dropSh = underDroplet ? 0.80 : mix(1.0, caust.x, topMask);
    float causticAmt = caust.y * sh * topMask;

    vec3 v = -rd;
    float ndl = max(dot(n, keyDir), 0.0);
    float ndf = max(dot(n, fillDir), 0.0);
    float ndr = max(dot(n, rimDir), 0.0);

    // Two-layer Hemoglobin / Melanin Subsurface Scattering
    vec3 sssTint = (uLightMode == 1) ? vec3(0.32) : vec3(0.72, 0.22, 0.12);
    float wrapKey = sat((dot(nBase, keyDir) + 0.46) / 1.46);
    float sssTerm = safePow(wrapKey, 1.4) * (1.0 - 0.55 * ndl);
    float rimSSS = safePow(1.0 - sat(dot(nBase, v)), 2.8) * (0.35 + 0.65 * sat(dot(v, -keyDir) * 0.5 + 0.5));
    vec3 sss = sssTint * (
        0.20 * sssTerm * keyCol * (0.4 + 0.6 * sh) +
        0.28 * rimSSS * (keyCol * ((uLightMode == 3) ? 1.6 : 0.45) + rimCol * 0.65)
    );

    // Ambient hemisphere (kept rich & controlled so caustics and wet specular pop)
    vec3 hemiAmb = (uLightMode == 1)
        ? mix(vec3(0.09), vec3(0.18), 0.5 + 0.5 * n.y)
        : mix(vec3(0.09, 0.065, 0.055), vec3(0.16, 0.18, 0.21), 0.5 + 0.5 * n.y);

    // Focused caustic light adds warm bright pinpoint glow on the wetted skin
    vec3 causticLight = keyCol * causticAmt * (underDroplet ? 0.62 : 0.85) * (0.45 + 0.55 * ndl);

    vec3 diff = baseAlbedo * (
        hemiAmb +
        keyCol * ndl * sh * dropSh +
        causticLight +
        fillCol * ndf * 0.80 +
        rimCol * ndr * 0.72
    );

    // Dual-lobe specular: dry sebum sheen + crisp low-roughness water-film lobe in wet trails
    float ndv = sat(dot(n, v));
    float F_sebum = 0.026 + 0.974 * safePow(1.0 - ndv, 5.0);
    float F_water = 0.020 + 0.980 * safePow(1.0 - ndv, 5.0);

    float dryRough = 0.44 + 0.06 * (1.0 - relC.x * topMask);
    float wetRough = 0.072;

    vec3 refl = reflect(rd, n);
    vec3 envDry = studioSky(refl, p, dryRough);
    vec3 envWet = studioSky(refl, p, wetRough);

    vec3 specDry = keyCol * ggxSpec(n, v, keyDir, dryRough) * sh * dropSh
                 + fillCol * ggxSpec(n, v, fillDir, dryRough) * 0.65
                 + rimCol * ggxSpec(n, v, rimDir, dryRough) * 0.75;

    vec3 specWet = keyCol * ggxSpec(n, v, keyDir, wetRough) * sh * dropSh
                 + fillCol * ggxSpec(n, v, fillDir, wetRough) * 0.85
                 + rimCol * ggxSpec(n, v, rimDir, wetRough) * 0.95;

    vec3 specTotal = mix(
        F_sebum * (envDry * 0.30 + specDry * 0.55),
        F_water * (envWet * 0.88 + specWet * 1.25),
        wetness
    );

    // Slight darkening of skin side-cut perimeter so top surface is the hero
    float sideMask = smoothstep(-0.08, 0.02, fp);
    vec3 col = diff + sss + specTotal;
    col *= mix(1.0, 0.80, sideMask);
    return max(vec3(0.0), col);
}

// -----------------------------------------------------------------------------
// Refractive Water Droplet Shading (IOR 1.333, Fresnel, Optical Lensing, Internal Glow)
// -----------------------------------------------------------------------------
vec3 shadeDroplet(vec3 p, vec3 n, vec3 rd, float pxSize, float fwHint) {
    vec3 v = -rd;
    float ndv = sat(dot(n, v));

    // Water IOR = 1.333 -> F0 = ((1.333 - 1)/(1.333 + 1))^2 = 0.0204
    float F = 0.0204 + 0.9796 * safePow(1.0 - ndv, 5.0);

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(p, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    // 1. Crisp mirror-like studio softbox reflection on droplet dome
    vec3 refl = reflect(rd, n);
    vec3 envRefl = studioSky(refl, p, 0.022);
    vec3 spec = keyCol  * ggxSpec(n, v, keyDir,  0.028) * 1.35
              + fillCol * ggxSpec(n, v, fillDir, 0.036) * 0.90
              + rimCol  * ggxSpec(n, v, rimDir,  0.032) * 1.10;
    vec3 reflectedCol = envRefl * 0.92 + spec;

    // 2. True Snell refraction through the droplet dome onto the wetted skin beneath
    vec3 refrDir = refract(rd, n, 1.0 / 1.333);
    if (dot(refrDir, refrDir) < 1e-6) refrDir = rd;
    refrDir = safeNorm(refrDir);

    // Intersect refracted ray with the underlying skin surface (4 fast Newton-like steps)
    float tIn = 0.002;
    for (int i = 0; i < 5; i++) {
        float ds = skinSDF(p + refrDir * tIn);
        if (ds < 0.0004) break;
        tIn += max(0.001, ds * 0.9);
        if (tIn > 0.14) break;
    }
    vec3 pSkin = p + refrDir * tIn;
    vec3 nSkin = calcSkinNormal(pSkin, 0.0015);
    if (dot(nSkin, -refrDir) < 0.08) nSkin = vec3(0.0, 1.0, 0.0);

    // Shade the optically magnified & refracted wetted skin beneath the droplet
    vec3 refractedSkin = shadeSkin(pSkin, nSkin, refrDir, pxSize * 0.85, fwHint, true);

    // 3. Internal refraction bright crescent on the opposite side from the key light
    // (Light enters top of droplet, refracts down and illuminates the far internal rim!)
    float oppLight = sat(dot(-n, keyDir) * 0.65 + 0.35);
    float domeEdge = smoothstep(0.15, 0.85, 1.0 - ndv);
    float internalCrescent = safePow(oppLight, 2.2) * domeEdge;
    vec3 internalGlow = keyCol * (0.48 + 0.55 * ((uLightMode == 3) ? 1.4 : 0.6)) * internalCrescent;

    // Subtle Beer-Lambert water clarity (pure sweat is nearly crystal clear)
    vec3 transTint = exp(-vec3(0.45, 0.25, 0.18) * tIn * 1.2);
    vec3 transmitted = refractedSkin * transTint + internalGlow * mix(vec3(0.88, 0.72, 0.60), vec3(0.95), (uLightMode == 1) ? 1.0 : 0.45);

    return max(vec3(0.0), mix(transmitted, reflectedCol, clamp(F * 1.15, 0.02, 0.96)) + spec * 0.35);
}

// -----------------------------------------------------------------------------
// Studio Bench & ACES Tone Mapping
// -----------------------------------------------------------------------------
vec3 benchColor(vec3 p) {
    float grain = vnoise2(p.xz * 90.0) * 0.55 + vnoise2(p.xz * 220.0) * 0.45;
    vec3 base = (uLightMode == 1) ? vec3(0.23) : vec3(0.165, 0.172, 0.186);
    return base * (0.94 + 0.10 * grain);
}

vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / max(x * (c * x + d) + e, vec3(1e-5)), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Camera & Render
// -----------------------------------------------------------------------------
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    float sway = 0.04 * sin(uTime * 0.6);
    if (uCamMode == 1) {
        // ~2.5x macro close-up directly on the coalescing hero sweat beads, trails & Langer furrows
        ro = vec3(-0.08 + sway * 0.3, 0.96, 0.88);
        ta = vec3(-0.02, 0.31, -0.02);
        focal = 4.65;
    } else {
        // Hero 3/4 studio framing of curved skin specimen on bench
        ro = vec3(-0.18 + sway, 1.72, 2.08);
        ta = vec3(0.0, 0.23, 0.02);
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
    float t = trace(ro, rd, floorT);

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        float pxSize = t / (focal * 0.5 * minRes);
        float dSkin = skinSDF(p);
        float dDrop = dropletsSDF(p);

        if (dDrop < dSkin + 0.0006) {
            vec3 n = calcNormal(p, clamp(pxSize * 0.65, 0.00035, 0.0015));
            return shadeDroplet(p, n, rd, pxSize, fwHint);
        } else {
            vec3 n = calcSkinNormal(p, clamp(pxSize * 0.85, 0.0005, 0.0020));
            return shadeSkin(p, n, rd, pxSize, fwHint, false);
        }
    }

    if (floorT >= FAR) {
        return studioSky(rd, vec3(0.0), 0.75) * 0.22;
    }

    vec3 fp = ro + rd * floorT;
    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
    getLights(fp, keyDir, keyCol, fillDir, fillCol, rimDir, rimCol);

    float sh = softShadow(fp + vec3(0.0, 0.004, 0.0), keyDir, 2.4, 5.2);
    float contactAO = mix(0.28, 1.0, smoothstep(-0.01, 0.20, skinFootprint(fp.xz)));

    float vig = 0.42 + 0.64 * exp(-0.15 * dot(fp.xz, fp.xz));
    vec3 bCol = benchColor(fp);
    vec3 nFloor = vec3(0.0, 1.0, 0.0);

    vec3 floorLit = bCol * vig * (
        0.25 * contactAO +
        0.75 * max(keyDir.y, 0.0) * keyCol * sh * (0.45 + 0.55 * contactAO) +
        0.22 * max(fillDir.y, 0.0) * fillCol * contactAO
    );

    float ndv = sat(-rd.y);
    float F = 0.02 + 0.16 * safePow(1.0 - ndv, 4.0);
    floorLit += F * studioSky(reflect(rd, nFloor), fp, 0.68) * 0.18 * sh * contactAO * vig;

    float fog = smoothstep(3.6, 13.0, floorT);
    vec3 bgCol = (uLightMode == 1) ? vec3(0.11) : vec3(0.082, 0.088, 0.100);
    return mix(max(vec3(0.0), floorLit), bgCol, fog);
}

void main() {
    // Compute fwidth in uniform control flow for clean silhouette AA
    vec2 screenUV = gl_FragCoord.xy / max(uResolution, vec2(1.0));
    float fwHint = length(fwidth(screenUV)) * 1.4;

    // 2-tap rotated grid supersampling for crisp droplet catchlights & skin furrows
    vec3 c0 = renderSample(vec2(-0.24,  0.18), fwHint);
    vec3 c1 = renderSample(vec2( 0.24, -0.18), fwHint);
    vec3 linear = max(vec3(0.0), 0.5 * (c0 + c1));

    vec3 mapped = acesFilm(linear * 0.94);
    vec3 srgb = pow(max(mapped, vec3(0.0)), vec3(1.0 / 2.2));
    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);
}
