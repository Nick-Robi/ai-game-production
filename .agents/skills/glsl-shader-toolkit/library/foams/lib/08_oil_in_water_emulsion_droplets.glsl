#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

// ============================================================================
// 08_oil_in_water_emulsion_droplets.glsl
// Clear borosilicate laboratory beaker on a studio bench containing clear
// water suspending polydisperse 3D golden-amber olive-oil emulsion droplets
// (IOR 1.47 in water 1.33) rising via creaming buoyancy, with a meniscus,
// coalescing creamed golden top layer (uOpen), and warm bench caustics.
// ============================================================================

const float PI = 3.14159265359;
const float TAU = 6.28318530718;

// Beaker dimensions
const float R_OUT = 0.62;
const float WALL_T = 0.042;
const float R_IN = R_OUT - WALL_T;
const float BASE_H = 0.088;
const float H_BEAKER = 1.66;
const float Y_LIQ_TOP = 1.38;

// Optical indices
const float IOR_GLASS = 1.474; // Borosilicate glass
const float IOR_WATER = 1.333;
const float IOR_OIL = 1.470;   // Extra-virgin olive oil

// ============================================================================
// Utilities & Noise
// ============================================================================

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

vec3 hash31(float p) {
    vec3 p3 = fract(vec3(p) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xxy + p3.yzz) * p3.zyx);
}

float hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i + vec2(0.0, 0.0)), hash21(i + vec2(1.0, 0.0)), u.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float fresnelSchlick(float cosTheta, float f0) {
    float m = clamp(1.0 - cosTheta, 0.0, 1.0);
    float m2 = m * m;
    return f0 + (1.0 - f0) * (m2 * m2 * m);
}

// ============================================================================
// Lighting Rig Configuration
// ============================================================================

vec3 getKeyDir() {
    if (uLightMode == 2) return normalize(vec3(-0.91, 0.21, 0.36)); // Grazing
    if (uLightMode == 3) return normalize(vec3(-0.22, 0.42, -0.88)); // Backlit
    if (uLightMode == 1) return normalize(vec3(-0.68, 0.62, 0.39)); // Pure neutral
    return normalize(vec3(-0.72, 0.56, 0.41));                      // Hero
}

vec3 getKeyColor() {
    if (uLightMode == 1) return vec3(1.00, 1.00, 1.00);
    if (uLightMode == 2) return vec3(1.06, 0.98, 0.89);
    if (uLightMode == 3) return vec3(1.04, 1.01, 0.96);
    return vec3(1.04, 0.99, 0.93);
}

vec3 getStudioEnv(vec3 rd) {
    float y = rd.y;
    vec3 col;

    // Base studio cyclorama gradient (rich dark-to-mid studio sweep so clear glass & gold droplets pop)
    if (uLightMode == 1) {
        col = mix(vec3(0.10), vec3(0.56), smoothstep(-0.15, 0.85, y));
    } else if (uLightMode == 2) {
        col = mix(vec3(0.05, 0.055, 0.065), vec3(0.30, 0.32, 0.36), smoothstep(-0.2, 0.85, y));
    } else if (uLightMode == 3) {
        col = mix(vec3(0.06, 0.065, 0.075), vec3(0.34, 0.37, 0.41), smoothstep(-0.2, 0.85, y));
    } else {
        col = mix(vec3(0.08, 0.085, 0.095), vec3(0.50, 0.53, 0.58), smoothstep(-0.18, 0.85, y));
    }

    // Overhead softbox scrim
    float topScrim = smoothstep(0.62, 0.92, y) * smoothstep(0.88, 0.25, length(rd.xz));
    vec3 scrimTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.97, 0.98, 1.02);
    col += scrimTint * topScrim * (uLightMode == 2 ? 0.55 : 0.95);

    // Primary key softbox (left)
    vec3 keyDir = getKeyDir();
    float keyBox = smoothstep(0.76, 0.96, dot(rd, keyDir));
    float keyStrength = (uLightMode == 2) ? 2.8 : (uLightMode == 3 ? 1.4 : 2.1);
    col += getKeyColor() * keyBox * keyStrength;

    // Tall laboratory strip-box on right (gives crisp vertical highlight on glass)
    float rightStrip = smoothstep(0.86, 0.97, dot(normalize(vec3(rd.x, 0.0, rd.z)), normalize(vec3(0.92, 0.0, -0.39))))
                     * smoothstep(-0.08, 0.18, y) * smoothstep(0.82, 0.52, y);
    vec3 rimTint = (uLightMode == 1) ? vec3(1.0) : vec3(0.94, 0.97, 1.03);
    col += rimTint * rightStrip * (uLightMode == 2 ? 1.55 : 1.95);

    // Tall left fill strip-box for symmetry in hero & neutral modes
    float leftStrip = smoothstep(0.88, 0.98, dot(normalize(vec3(rd.x, 0.0, rd.z)), normalize(vec3(-0.88, 0.0, 0.47))))
                    * smoothstep(-0.05, 0.22, y) * smoothstep(0.78, 0.45, y);
    col += getKeyColor() * leftStrip * (uLightMode == 2 ? 2.2 : 1.15);

    // Backlit transillumination lightbox
    if (uLightMode == 3) {
        float backPanel = smoothstep(0.58, 0.92, dot(rd, normalize(vec3(0.0, 0.16, -1.0))));
        float backCore = smoothstep(0.82, 0.98, dot(rd, normalize(vec3(0.0, 0.14, -1.0))));
        col += vec3(1.05, 1.02, 0.96) * (backPanel * 1.85 + backCore * 1.15);
    }

    // Negative-fill flags (dark studio cards flanking the beaker so clear glass edges pop)
    float negFlagL = smoothstep(0.88, 0.96, dot(normalize(vec3(rd.x, 0.0, rd.z)), normalize(vec3(-0.98, 0.0, -0.18))))
                   * smoothstep(-0.25, 0.05, y) * smoothstep(0.68, 0.38, y);
    float negFlagR = smoothstep(0.88, 0.96, dot(normalize(vec3(rd.x, 0.0, rd.z)), normalize(vec3(0.97, 0.0, 0.24))))
                   * smoothstep(-0.25, 0.05, y) * smoothstep(0.68, 0.38, y);
    float negMask = clamp(negFlagL + negFlagR, 0.0, 1.0);
    col = mix(col, col * 0.05 + vec3(0.008), negMask * 0.92);

    // Lower studio bench bounce reflection
    if (y < 0.0) {
        vec3 floorCol = (uLightMode == 1) ? vec3(0.10) : vec3(0.09, 0.095, 0.105);
        col = mix(col, floorCol, smoothstep(0.0, -0.25, y));
    }

    return col;
}

// ============================================================================
// Hero SDF: Clear Glass Laboratory Beaker (Outer Vessel + Rolled Rim)
// ============================================================================

float sdCappedCylinder(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float mapHero(vec3 p) {
    // Main outer borosilicate cylinder, grounded cleanly at y = 0.0
    float halfH = H_BEAKER * 0.5;
    float bevel = 0.022;
    vec3 q = p - vec3(0.0, halfH, 0.0);
    float dOuter = sdCappedCylinder(q, R_OUT - bevel, halfH - bevel) - bevel;

    // Subtle flared / rolled laboratory pouring rim at top (y = H_BEAKER)
    float rXZ = length(p.xz);
    vec2 rimP = vec2(rXZ - (R_OUT + 0.012), p.y - (H_BEAKER - 0.014));
    float dRim = length(rimP) - 0.026;

    // Inner hollow cavity above the liquid/glass base (open top of beaker)
    float dBody = smin(dOuter, dRim, 0.018);

    // Carve the open top cavity down to the liquid surface so the beaker has a real hollow rim
    float cavityTopY = Y_LIQ_TOP;
    float cavityHalfH = (H_BEAKER - cavityTopY + 0.18) * 0.5;
    vec3 cq = p - vec3(0.0, cavityTopY + cavityHalfH, 0.0);
    float dCavity = sdCappedCylinder(cq, R_IN, cavityHalfH);

    // Keep the liquid meniscus body solid below Y_LIQ_TOP, hollow above
    float meniscusLift = 0.024 * pow(clamp(rXZ / R_IN, 0.0, 1.0), 4.0);
    float dOpenTop = max(dCavity, -(p.y - (Y_LIQ_TOP + meniscusLift)));

    return max(dBody, -dOpenTop);
}

// Unit-weight tetrahedral normals (QA rule #1)
vec3 calcNormal(vec3 p) {
    const float e = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (QA rule #3: no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 ro, vec3 rd) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, 10.0 * h / t);
        t += max(h, 0.015);
        if (res < 0.002 || t > 4.6) break;
    }
    return clamp(res, 0.0, 1.0);
}

// ============================================================================
// Polydisperse 3D Oil-in-Water Emulsion Droplets & Creamed Top Layer
// ============================================================================

float getOilLayerThickness() {
    // uOpen 0..1 coalesces fine droplets into a thicker creamed golden top layer
    return mix(0.036, 0.255, smoothstep(0.0, 1.0, clamp(uOpen, 0.0, 1.0)));
}

float getMeniscusHeight(float r) {
    float rn = clamp(r / R_IN, 0.0, 1.0);
    return Y_LIQ_TOP + 0.024 * rn * rn * rn * rn;
}

float getOilInterfaceY(vec2 xz) {
    float oilThick = getOilLayerThickness();
    float baseInt = Y_LIQ_TOP - oilThick;
    // Gentle coalescing undulations along the underside of the creamed oil phase
    float r = length(xz);
    float ripple = (sin(xz.x * 9.5 + uTime * 0.7) * cos(xz.y * 9.0 - uTime * 0.6) * 0.007
                  + sin(r * 16.0 - uTime * 0.9) * 0.004) * mix(0.6, 1.35, clamp(uOpen, 0.0, 1.0));
    float edgeCurve = 0.012 * pow(clamp(r / R_IN, 0.0, 1.0), 3.0);
    return baseInt + ripple + edgeCurve;
}

// Deterministic droplet generator (44 polydisperse spheres inside the water column)
const int NUM_DROPLETS = 44;

vec4 getDroplet(int idx) {
    float fi = float(idx);
    vec3 h = hash31(fi * 17.31 + 3.7);
    vec3 h2 = hash31(fi * 43.17 + 11.9);

    // Polydisperse radius distribution: many fine droplets, several medium, a few large buoyant globes
    float rPow = pow(h.x, 1.85);
    float rad = mix(0.022, 0.094, rPow);

    float openVal = clamp(uOpen, 0.0, 1.0);
    float oilThick = getOilLayerThickness();
    float yMin = BASE_H + rad + 0.025;
    float yInt = Y_LIQ_TOP - oilThick;

    // Stokes-law creaming rise velocity proportional to r^2
    float speed = 0.022 + 2.8 * rad * rad;
    float phase = fract(h.y + uTime * speed * 0.35);

    // As uOpen increases, droplets rise & crowd toward the creamed top layer
    float creamedPhase = mix(phase, 1.0 - pow(1.0 - phase, 2.5), openVal * 0.85);
    float y = mix(yMin, yInt + rad * 0.45, creamedPhase);

    // Radial distribution using golden angle to prevent clumping while staying natural
    float maxR = max(0.04, R_IN - rad - 0.028);
    float radialFrac = sqrt(clamp(0.06 + 0.90 * h.z, 0.0, 0.98));
    float angle = fi * 2.3999632 + h2.x * 0.85 + sin(uTime * 0.32 + fi) * 0.04;
    float driftX = sin(uTime * (0.45 + h2.y * 0.4) + fi * 1.7) * 0.014;
    float driftZ = cos(uTime * (0.38 + h2.z * 0.4) + fi * 2.3) * 0.014;

    vec2 posXZ = vec2(cos(angle), sin(angle)) * (radialFrac * maxR) + vec2(driftX, driftZ);
    float rNow = length(posXZ);
    if (rNow > maxR) posXZ *= maxR / rNow;

    // Coalescence: fine droplets shrink/merge into the creamed golden layer as uOpen rises,
    // and droplets entering the oil cap smoothly dissolve into it; bottom fade-in prevents wrap pops.
    float bottomFade = smoothstep(yMin - 0.01, yMin + 0.09, y);
    float topMerge = 1.0 - smoothstep(yInt - rad * 0.45, yInt + rad * 0.42, y);
    float fineCoalesce = mix(1.0, smoothstep(0.028, 0.068, rad), openVal * 0.78);
    // Slight Ostwald ripening / growth of surviving droplets as they coalesce
    float grow = 1.0 + openVal * 0.18 * smoothstep(0.045, 0.085, rad);

    float finalRad = rad * grow * bottomFade * topMerge * fineCoalesce;
    return vec4(posXZ.x, y, posXZ.y, finalRad);
}

// Analytic ray-sphere intersection (returns near t, or -1.0 if miss)
float intersectSphere(vec3 ro, vec3 rd, vec3 center, float radius) {
    vec3 oc = ro - center;
    float b = dot(oc, rd);
    float c = dot(oc, oc) - radius * radius;
    float disc = b * b - c;
    if (disc < 0.0) return -1.0;
    float s = sqrt(disc);
    float t0 = -b - s;
    if (t0 > 0.001) return t0;
    return -1.0;
}

// Analytic ray-cylinder exit distance for inner water cylinder (r = R_IN, y in [BASE_H, Y_LIQ_TOP + 0.03])
float intersectInnerCylinderExit(vec3 ro, vec3 rd) {
    float tExit = 10.0;

    // Side wall x^2 + z^2 = R_IN^2
    float a = dot(rd.xz, rd.xz);
    if (a > 1e-6) {
        float b = dot(ro.xz, rd.xz);
        float c = dot(ro.xz, ro.xz) - R_IN * R_IN;
        float disc = b * b - a * c;
        if (disc > 0.0) {
            float tSide = (-b + sqrt(disc)) / a;
            if (tSide > 0.001) tExit = min(tExit, tSide);
        }
    }

    // Bottom plane y = BASE_H
    if (rd.y < -1e-5) {
        float tBot = (BASE_H - ro.y) / rd.y;
        if (tBot > 0.001) tExit = min(tExit, tBot);
    }

    // Top plane y = Y_LIQ_TOP + 0.026
    if (rd.y > 1e-5) {
        float tTop = (Y_LIQ_TOP + 0.026 - ro.y) / rd.y;
        if (tTop > 0.001) tExit = min(tExit, tTop);
    }

    return max(tExit, 0.001);
}

// Evaluate golden-amber olive oil absorption (Beer-Lambert)
vec3 oilTransmittance(float dist) {
    // Rich extra-virgin olive oil spectral absorption (transmits warm gold/amber, absorbs blue)
    vec3 sigma = (uLightMode == 1)
        ? vec3(1.45, 3.10, 9.80)
        : vec3(1.15, 3.35, 13.20);
    return exp(-sigma * dist);
}

// Evaluate clear laboratory water absorption
vec3 waterTransmittance(float dist) {
    vec3 sigma = (uLightMode == 1)
        ? vec3(0.05, 0.05, 0.05)
        : vec3(0.11, 0.045, 0.032);
    return exp(-sigma * dist);
}

// ============================================================================
// Internal Emulsion Volume Ray Tracer (Water + Oil Droplets + Creamed Cap)
// ============================================================================

vec3 traceEmulsionVolume(vec3 ro, vec3 rd) {
    vec3 accum = vec3(0.0);
    vec3 throughput = vec3(1.0);
    vec3 keyDir = getKeyDir();
    vec3 keyCol = getKeyColor();

    vec3 curRo = ro;
    vec3 curRd = rd;

    // Trace up to 3 refractive droplet interactions front-to-back
    for (int bounce = 0; bounce < 3; bounce++) {
        float tExit = intersectInnerCylinderExit(curRo, curRd);

        // Find nearest oil droplet along curRo + curRd * t
        float tBest = tExit;
        int hitIdx = -1;
        vec4 hitDrop = vec4(0.0);

        for (int i = 0; i < NUM_DROPLETS; i++) {
            vec4 d = getDroplet(i);
            if (d.w < 0.006) continue;
            float tHit = intersectSphere(curRo, curRd, d.xyz, d.w);
            if (tHit > 0.001 && tHit < tBest) {
                tBest = tHit;
                hitIdx = i;
                hitDrop = d;
            }
        }

        // Accumulate water & creamed oil cap absorption along segment [0, tBest]
        vec3 segStart = curRo;
        vec3 segEnd = curRo + curRd * tBest;
        float segLen = tBest;

        // Estimate fraction of segment inside the creamed golden top layer
        float yIntMid = getOilInterfaceY(0.5 * (segStart.xz + segEnd.xz));
        float yTopMid = getMeniscusHeight(length(0.5 * (segStart.xz + segEnd.xz)));
        float yLo = min(segStart.y, segEnd.y);
        float yHi = max(segStart.y, segEnd.y);
        float oilFrac = 0.0;
        if (yHi > yIntMid && yLo < yTopMid) {
            float overlap = min(yHi, yTopMid) - max(yLo, yIntMid);
            oilFrac = clamp(overlap / max(yHi - yLo, 0.001), 0.0, 1.0);
            if (abs(yHi - yLo) < 0.002 && segStart.y > yIntMid && segStart.y < yTopMid) {
                oilFrac = 1.0;
            }
        }

        float oilDist = segLen * oilFrac;
        float waterDist = segLen * (1.0 - oilFrac);

        // Subtle golden internal glow in the creamed oil cap when lit
        if (oilDist > 0.002) {
            vec3 oilTrans = oilTransmittance(oilDist * 2.2);
            vec3 oilScatter = (uLightMode == 1 ? vec3(0.85, 0.68, 0.25) : vec3(1.05, 0.72, 0.14))
                            * (1.0 - oilTrans) * (0.18 + 0.22 * max(0.0, dot(curRd, -keyDir)));
            accum += throughput * oilScatter;
            throughput *= oilTrans;

            // Crisp golden-white glint at the water-oil interface boundary
            if ((segStart.y - yIntMid) * (segEnd.y - yIntMid) < 0.0) {
                float tInt = clamp((yIntMid - segStart.y) / (segEnd.y - segStart.y), 0.0, 1.0);
                vec3 pInt = mix(segStart, segEnd, tInt);
                vec3 nInt = normalize(vec3(
                    -cos(pInt.x * 9.5 + uTime * 0.7) * 0.06,
                    sign(segStart.y - yIntMid),
                    sin(pInt.z * 9.0 - uTime * 0.6) * 0.06
                ));
                float fInt = fresnelSchlick(abs(dot(curRd, nInt)), 0.015);
                vec3 rInt = reflect(curRd, nInt);
                accum += throughput * getStudioEnv(rInt) * fInt * vec3(1.05, 0.92, 0.62) * 0.85;
            }
        }

        throughput *= waterTransmittance(waterDist);

        if (hitIdx < 0) {
            // Exited inner water cylinder -> refract out through back glass wall into studio
            vec3 pOut = segEnd;
            vec3 nOut;
            if (pOut.y >= Y_LIQ_TOP + 0.022) {
                nOut = vec3(0.0, 1.0, 0.0);
            } else if (pOut.y <= BASE_H + 0.004) {
                nOut = vec3(0.0, -1.0, 0.0);
            } else {
                nOut = normalize(vec3(pOut.x, 0.0, pOut.z));
            }

            // Meniscus bright silver-gold ring near inner wall at liquid top
            float menDist = abs(pOut.y - getMeniscusHeight(length(pOut.xz)));
            float menRing = exp(-menDist * 55.0) * smoothstep(R_IN * 0.72, R_IN, length(pOut.xz));
            vec3 menCol = mix(vec3(0.95, 0.97, 1.0), vec3(1.12, 0.86, 0.36), 0.72);
            accum += throughput * menCol * menRing * 0.55;

            // Internal back-wall Fresnel reflection + exit refraction (water -> air via thin glass)
            vec3 rdExit = refract(curRd, -nOut, IOR_WATER / 1.0);
            float fBack = fresnelSchlick(abs(dot(curRd, nOut)), 0.035);
            if (length(rdExit) < 0.001) {
                // Total internal reflection off back cylinder wall
                vec3 rTIR = reflect(curRd, -nOut);
                accum += throughput * getStudioEnv(rTIR) * 0.85;
            } else {
                vec3 envBack = getStudioEnv(rdExit);
                // If exiting through the glass base into the bench, pick up warm bench bounce
                if (rdExit.y < -0.05) {
                    vec3 benchBounce = (uLightMode == 1) ? vec3(0.42) : vec3(0.44, 0.39, 0.31);
                    envBack = mix(envBack, benchBounce, smoothstep(-0.05, -0.45, rdExit.y));
                }
                vec3 rBack = reflect(curRd, -nOut);
                accum += throughput * mix(envBack, getStudioEnv(rBack), fBack * 0.55);
            }
            break;
        }

        // ====================================================================
        // Hit a 3D spherical olive-oil droplet (IOR 1.47 in water IOR 1.33)
        // ====================================================================
        vec3 pHit = curRo + curRd * tBest;
        vec3 center = hitDrop.xyz;
        float rad = hitDrop.w;
        vec3 nFront = normalize(pHit - center);

        float cosIn = clamp(dot(-curRd, nFront), 0.0, 1.0);
        // External Fresnel at water-oil interface + optical grazing rim enhancement
        float fExt = fresnelSchlick(cosIn, 0.012);
        float rimRing = pow(1.0 - cosIn, 3.4);

        // Specular highlight from key softbox & studio environment on droplet front
        vec3 rExt = reflect(curRd, nFront);
        vec3 envRefl = getStudioEnv(rExt);
        vec3 hKey = normalize(keyDir - curRd);
        float specKey = pow(max(dot(nFront, hKey), 0.0), 110.0) * 1.65;
        vec3 rimDir = normalize(vec3(0.85, 0.35, -0.35));
        vec3 hRim = normalize(rimDir - curRd);
        float specRim = pow(max(dot(nFront, hRim), 0.0), 85.0) * 1.1;

        // Crisp bright Fresnel rim ring characteristic of oil-in-water droplets
        vec3 rimGold = (uLightMode == 1) ? vec3(1.00, 0.92, 0.72) : vec3(1.15, 0.95, 0.56);
        accum += throughput * (envRefl * (fExt * 0.95 + rimRing * 0.42) + keyCol * specKey + rimGold * specRim * 0.65);

        // Refract into the oil sphere (water 1.333 -> oil 1.470)
        vec3 rdIn = refract(curRd, nFront, IOR_WATER / IOR_OIL);
        if (length(rdIn) < 0.001) rdIn = curRd;
        rdIn = normalize(rdIn);

        // Exact analytic chord through the sphere
        float chord = 2.0 * rad * max(0.0, dot(-rdIn, nFront));
        vec3 pBack = pHit + rdIn * chord;
        vec3 nBack = normalize(pBack - center);

        // Golden-amber Beer-Lambert transmission through the oil sphere
        // Scale optical depth slightly so even fine droplets read as rich amber gold
        vec3 dropTrans = oilTransmittance(chord * 4.6 + 0.035);

        // Internal grazing reflection / caustics inside the droplet
        float cosBack = clamp(dot(rdIn, nBack), 0.0, 1.0);
        float fBackInt = fresnelSchlick(cosBack, 0.018);
        vec3 rdInternalTIR = reflect(rdIn, -nBack);
        vec3 internalGlow = getStudioEnv(rdInternalTIR) * dropTrans * (0.28 + 0.95 * rimRing) * (0.35 + fBackInt);

        // Warm backlit golden transmission boost (makes droplets glow like amber lenses)
        float backLitBoost = (uLightMode == 3) ? 1.45 : 1.0;
        vec3 goldenCaustic = vec3(1.12, 0.76, 0.16) * dropTrans * (0.22 + 0.55 * pow(1.0 - cosIn, 2.0)) * backLitBoost;
        accum += throughput * (internalGlow * 0.65 + goldenCaustic * 0.35);

        // Exit refraction (oil 1.470 -> water 1.333)
        vec3 rdOut = refract(rdIn, -nBack, IOR_OIL / IOR_WATER);
        if (length(rdOut) < 0.001) {
            // Grazing total internal reflection inside droplet -> bright golden rim ring
            accum += throughput * getStudioEnv(rdInternalTIR) * dropTrans * 1.15;
            break;
        }

        throughput *= dropTrans * (1.0 - fExt * 0.65) * 0.96;
        curRo = pBack + normalize(rdOut) * 0.002;
        curRd = normalize(rdOut);

        if (max(throughput.r, max(throughput.g, throughput.b)) < 0.02) break;
    }

    return accum;
}

// ============================================================================
// Studio Bench & Warm Refracted Caustics
// ============================================================================

vec3 evalBenchCaustics(vec3 p, vec3 keyDir) {
    // Project point p onto the beaker's caustic focus along keyDir
    float hMid = 0.62;
    vec2 focusCenter = -keyDir.xz * (hMid / max(keyDir.y, 0.18));
    vec2 d = p.xz - focusCenter;
    float dist = length(d);

    // Cylindrical glass lens focusing caustic arc + warm core
    float outerArc = exp(-pow((dist - R_OUT * 0.88) / 0.17, 2.0));
    float innerCore = exp(-pow(dist / (R_OUT * 0.68), 2.0));

    // Directional caustic crescent oriented along light vector
    vec2 l2 = normalize(-keyDir.xz + vec2(1e-5));
    float along = dot(d, l2);
    float across = length(d - l2 * along);
    float crescent = exp(-pow((along - 0.12) / 0.52, 2.0)) * exp(-pow(across / 0.44, 2.0));

    // Animated micro-caustic shimmer from floating oil droplets
    float caustPattern = 0.55
        + 0.45 * sin(d.x * 13.0 + sin(d.y * 9.0 + uTime * 0.8)) * cos(d.y * 12.0 - uTime * 0.65);
    float ripple = 0.72 + 0.28 * vnoise(d * 6.5 - vec2(0.0, uTime * 0.45));

    // Stronger golden tint as oil coalesces (uOpen) or in hero/grazing/backlit modes
    float openVal = clamp(uOpen, 0.0, 1.0);
    vec3 goldTint = (uLightMode == 1)
        ? vec3(0.95, 0.90, 0.76)
        : mix(vec3(1.12, 0.86, 0.40), vec3(1.18, 0.78, 0.24), openVal * 0.65);

    float intensity = (outerArc * 0.58 + innerCore * 0.68 + crescent * 0.52) * caustPattern * ripple;
    // Fade caustic inside the beaker footprint (under the glass base it glows warmly)
    float underBase = smoothstep(R_OUT + 0.05, R_OUT - 0.15, length(p.xz));
    float modeBoost = (uLightMode == 2) ? 1.35 : (uLightMode == 3 ? 1.25 : 1.0);

    return goldTint * (intensity * 0.72 + underBase * 0.28 * ripple) * modeBoost;
}

vec3 shadeBench(vec3 p, vec3 rd) {
    vec3 N = vec3(0.0, 1.0, 0.0);
    vec3 keyDir = getKeyDir();
    vec3 keyCol = getKeyColor();

    // Dark satin laboratory slate bench surface (makes clear glass rim & golden caustics pop)
    float grain = (vnoise(p.xz * 22.0) - 0.5) * 0.014 + (vnoise(p.xz * 65.0) - 0.5) * 0.006;
    vec3 albedo;
    if (uLightMode == 1) {
        albedo = vec3(0.18 + grain);
    } else if (uLightMode == 2) {
        albedo = vec3(0.12, 0.125, 0.135) + grain;
    } else if (uLightMode == 3) {
        albedo = vec3(0.13, 0.135, 0.145) + grain;
    } else {
        albedo = vec3(0.16, 0.165, 0.175) + grain;
    }

    // Soft hero-only shadow (QA rule #3)
    float shadow = calcSoftShadow(p + N * 0.014, keyDir);

    // Since the beaker is clear glass + water, its shadow is translucent rather than opaque black
    float glassShadow = mix(0.24, 1.0, shadow);

    // Crisp contact ambient occlusion ring right around the glass base
    float rBase = length(p.xz);
    float baseContact = smoothstep(0.0, 0.16, abs(rBase - R_OUT));
    float ao = mix(0.26, 1.0, baseContact) * mix(0.55, 1.0, smoothstep(0.0, 0.38, rBase - R_OUT));

    float ndl = max(dot(N, keyDir), 0.0);
    vec3 direct = keyCol * ndl * glassShadow * 0.95;
    vec3 ambient = getStudioEnv(vec3(0.0, 0.8, 0.2)) * 0.34 * ao;

    // Warm refracted bench caustics
    vec3 caustics = evalBenchCaustics(p, keyDir) * (0.42 + 0.58 * (1.0 - shadow * 0.65));

    // Soft studio reflection on satin bench
    vec3 rBench = reflect(rd, N);
    float fBench = fresnelSchlick(max(dot(-rd, N), 0.0), 0.035);
    vec3 benchSpec = getStudioEnv(rBench) * fBench * 0.32 * ao;

    vec3 col = albedo * (direct + ambient) + caustics * 0.58 + benchSpec;

    // Seamless cyclorama studio horizon fade
    float distFog = smoothstep(3.2, 11.5, length(p.xz));
    vec3 horizon = getStudioEnv(normalize(vec3(rd.x, max(rd.y, 0.04), rd.z)));
    return mix(col, horizon, distFog);
}

// ============================================================================
// Outer Glass Beaker Shading + Internal Emulsion Refraction
// ============================================================================

vec3 shadeBeaker(vec3 p, vec3 rd, vec3 N) {
    vec3 keyDir = getKeyDir();
    vec3 keyCol = getKeyColor();

    float cosV = clamp(dot(-rd, N), 0.0, 1.0);
    float fresnel = fresnelSchlick(cosV, 0.042);

    // Crisp outer glass specular reflection
    vec3 rOut = reflect(rd, N);
    vec3 envRefl = getStudioEnv(rOut);

    // Sharp key & rim specular glints on borosilicate glass
    vec3 hKey = normalize(keyDir - rd);
    float specKey = pow(max(dot(N, hKey), 0.0), 220.0) * 2.2;
    vec3 rimDir = normalize(vec3(0.88, 0.32, -0.35));
    vec3 hRim = normalize(rimDir - rd);
    float specRim = pow(max(dot(N, hRim), 0.0), 160.0) * 1.4;

    // Subtle etched laboratory graduation markings on the front outer glass wall
    float rXZ = length(p.xz);
    float ang = atan(p.x, p.z); // 0 = front facing +Z
    float etched = 0.0;
    if (rXZ > R_OUT - 0.015 && p.y > BASE_H + 0.14 && p.y < H_BEAKER - 0.16 && abs(ang) < 0.34) {
        float tickSpacing = 0.15;
        float tickPhase = abs(fract((p.y - BASE_H) / tickSpacing + 0.5) - 0.5) * tickSpacing;
        float isMajor = step(0.5, fract((p.y - BASE_H) / (tickSpacing * 2.0) + 0.25));
        float tickWidth = mix(0.08, 0.17, isMajor);
        float hLine = smoothstep(0.0055, 0.0015, tickPhase) * smoothstep(tickWidth + 0.01, tickWidth - 0.01, abs(ang - 0.04));
        // Vertical scale spine
        float vLine = smoothstep(0.007, 0.002, abs(ang + 0.14)) * smoothstep(BASE_H + 0.15, BASE_H + 0.18, p.y)
                    * smoothstep(H_BEAKER - 0.18, H_BEAKER - 0.22, p.y);
        etched = clamp(hLine + vLine * 0.65, 0.0, 1.0) * 0.42;
    }

    // Determine whether we hit the thick glass wall/base/rim or the liquid-filled region
    vec3 rdRefr = refract(rd, N, 1.0 / IOR_GLASS);
    if (length(rdRefr) < 0.001) rdRefr = rd;
    rdRefr = normalize(rdRefr);

    vec3 transmitted = vec3(0.0);

    // Check if the refracted ray enters the inner water/emulsion cylinder
    vec3 pEnter = p + rdRefr * WALL_T * 1.05;
    float rEnter = length(pEnter.xz);

    bool inLiquidBand = (p.y > BASE_H - 0.02 && p.y < Y_LIQ_TOP + 0.05 && rEnter < R_IN + 0.03);
    if (inLiquidBand) {
        // Clamp entry point cleanly inside the inner water cylinder
        vec3 pIn = pEnter;
        float rr = length(pIn.xz);
        if (rr > R_IN - 0.003) pIn.xz *= (R_IN - 0.003) / rr;
        pIn.y = clamp(pIn.y, BASE_H + 0.003, Y_LIQ_TOP + 0.022);

        // Refract from glass (1.474) into water (1.333)
        vec3 rdWater = refract(rdRefr, N, IOR_GLASS / IOR_WATER);
        if (length(rdWater) < 0.001) rdWater = rdRefr;
        rdWater = normalize(rdWater);

        transmitted = traceEmulsionVolume(pIn, rdWater);

        // Subtle borosilicate glass edge tint (faint cyan-green at thick grazing glass walls)
        float wallPath = WALL_T / max(cosV, 0.22);
        vec3 glassTint = (uLightMode == 1)
            ? exp(-vec3(0.08) * wallPath)
            : exp(-vec3(0.14, 0.05, 0.07) * wallPath);
        transmitted *= glassTint;
    } else if (p.y <= BASE_H + 0.02) {
        // Thick borosilicate glass base: strong internal reflections & warm caustic glow
        vec3 envBase = getStudioEnv(rdRefr);
        vec3 baseGlow = evalBenchCaustics(vec3(p.x, 0.0, p.z), keyDir) * 0.62;
        vec3 baseTint = (uLightMode == 1) ? vec3(0.84) : vec3(0.80, 0.88, 0.86);
        transmitted = mix(envBase, baseGlow + vec3(0.18, 0.16, 0.13), 0.55) * baseTint;
    } else {
        // Upper empty glass cylinder wall & rolled rim above liquid level
        vec3 envUpper = getStudioEnv(rdRefr);
        float wallPath = WALL_T / max(cosV, 0.20);
        vec3 glassTint = (uLightMode == 1)
            ? exp(-vec3(0.09) * wallPath)
            : exp(-vec3(0.15, 0.06, 0.08) * wallPath);
        transmitted = envUpper * glassTint * 0.96;
    }

    // Combine reflection & transmission via physical Fresnel
    vec3 col = mix(transmitted, envRefl, clamp(fresnel * 0.92 + 0.04, 0.0, 0.94));
    col += keyCol * specKey + vec3(0.96, 0.98, 1.02) * specRim * 0.55;

    // Frosted white etched graduation markings
    vec3 etchCol = (uLightMode == 1) ? vec3(0.88) : vec3(0.92, 0.93, 0.95);
    col = mix(col, etchCol * (0.65 + 0.45 * max(dot(N, keyDir), 0.0)), etched);

    return col;
}

// ============================================================================
// ACES Filmic Tone Mapping
// ============================================================================

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Main Render
// ============================================================================

void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Camera setup (0 = hero 3/4 view, 1 = ~2.5x macro into emulsion & meniscus)
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        ro = vec3(0.08, 1.06, 1.46);
        ta = vec3(0.00, 0.98, 0.00);
        fov = 2.65;
    } else {
        ro = vec3(0.28, 1.56, 4.45);
        ta = vec3(0.00, 0.76, 0.00);
        fov = 2.05;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + fov * ww);

    // Raymarch scene (hero beaker SDF + studio bench plane y = 0)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    vec3 p = ro;
    float dHero = 1e5;

    for (int i = 0; i < 110; i++) {
        p = ro + rd * t;
        dHero = mapHero(p);
        float dBench = p.y;
        float d = min(dHero, dBench);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col;
    if (hit) {
        // QA rule #2: exact bench vs hero discriminator
        bool isBench = (p.y <= dHero + 0.001);
        if (isBench) {
            col = shadeBench(p, rd);
        } else {
            vec3 N = calcNormal(p);
            col = shadeBeaker(p, rd, N);
        }
    } else {
        col = getStudioEnv(rd);
    }

    // Exposure calibration + ACES filmic tone mapping
    float exposure = (uLightMode == 3) ? 0.92 : (uLightMode == 2 ? 1.08 : 1.02);
    col = acesToneMap(col * exposure);

    // Subtle studio lens vignette (keeps corners refined without crushing to black)
    float vig = 1.0 - 0.14 * dot(uv, uv);
    col *= vig;

    // sRGB gamma encode, calibrated to keep studio luminance cleanly in [12..245]/255
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
    col = clamp(col, vec3(0.052), vec3(0.955));

    // Pure neutral grayscale output for uLightMode == 1
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.2126, 0.7152, 0.0722)));
    }

    fragColor = vec4(col, 1.0);
}
