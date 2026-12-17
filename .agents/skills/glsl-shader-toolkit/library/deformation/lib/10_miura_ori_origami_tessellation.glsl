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
// Miura-ori Rigid-Foldable Origami Tessellation (1-DOF Exact Kinematics)
// Archival cotton card stock: warm ivory top face, muted slate-blue underside,
// fibrous cut edges, and crisp scored mountain/valley creases on a studio bench.
// -----------------------------------------------------------------------------

const float PI = 3.14159265359;
const int NX = 6;
const int NZ = 6;
const float FACET_A = 0.46;          // Zigzag edge length (along z-strips)
const float FACET_B = 0.46;          // Sawtooth edge length (along x-strips)
const float GAMMA   = 1.18682389;    // 68 degrees acute parallelogram angle
const float HALF_THICK = 0.0115;     // Heavy archival cotton card stock (~23mm scaled)
const float SHEET_Y_BASE = HALF_THICK + 0.0005;

struct MiuraParams {
    float Lx;     // X advance per i-step
    float H;      // Vertical ridge height
    float V;      // X zigzag offset per j-step
    float Lz;     // Z advance per j-step
    float cDot;   // a * b * cos(gamma)
    float invDet; // 1 / (a^2 * b^2 * sin^2(gamma))
    float halfWx; // Half total X span for centering
    float halfWz; // Half total Z span for centering
};

MiuraParams gM;

void initMiura(float openParam) {
    float u = clamp(openParam, 0.0, 1.0);
    // theta: dihedral fold parameter (u=0 -> tightly accordion-folded, u=1 -> semi-flat)
    float theta = mix(1.345, 0.365, u); // 77.1 deg down to 20.9 deg
    float sg = sin(GAMMA);
    float cg = cos(GAMMA);
    float st = sin(theta);
    float ct = cos(theta);

    float sinEta = st * sg;
    float cosEta = sqrt(max(1.0 - sinEta * sinEta, 1e-6));

    gM.Lx = FACET_B * cosEta;
    gM.H  = FACET_B * sinEta;
    gM.V  = FACET_A * cg / cosEta;
    gM.Lz = FACET_A * ct * sg / cosEta;

    gM.cDot = FACET_A * FACET_B * cg;
    float det = (FACET_A * FACET_B * sg);
    gM.invDet = 1.0 / (det * det);

    gM.halfWx = 0.5 * (float(NX) * gM.Lx + gM.V);
    gM.halfWz = 0.5 * (float(NZ) * gM.Lz);
}

// Squared distance from point q to line segment (0 -> e)
float distSqSegment(vec3 q, vec3 e, float invLenSq) {
    float t = clamp(dot(q, e) * invLenSq, 0.0, 1.0);
    vec3 d = q - e * t;
    return dot(d, d);
}

struct FacetHit {
    float dist;
    float side;       // Signed distance to facet midplane (+ = ivory top, - = slate-blue underside)
    vec2 uv;          // Facet-local (alpha, beta) in [0, 1]^2
    vec2 sheetUV;     // Continuous unfolded sheet coordinates
    vec3 nFacet;      // Unit upward facet normal (+y > 0)
    vec3 uDir;        // Unit tangent along b-edge
    vec3 vDir;        // Unit tangent along a-edge
    int fi;
    int fj;
    float outerEdge;  // Proximity to outer cut perimeter
};

// Exact Euclidean distance from point p to parallelogram facet (fi, fj)
float evalFacetDistSq(vec3 p, int fi, int fj,
                      out float outSide, out vec2 outUV, out vec3 outN) {
    float fFi = float(fi);
    float fFj = float(fj);
    float iMod = float(fi & 1);
    float jMod = float(fj & 1);
    float si = (iMod < 0.5) ? 1.0 : -1.0;
    float sj = (jMod < 0.5) ? 1.0 : -1.0;

    // Origin vertex P00 in centered world space
    vec3 O = vec3(
        fFi * gM.Lx + jMod * gM.V - gM.halfWx,
        SHEET_Y_BASE + iMod * gM.H,
        fFj * gM.Lz - gM.halfWz
    );

    vec3 u = vec3(gM.Lx, si * gM.H, 0.0);
    vec3 v = vec3(sj * gM.V, 0.0, gM.Lz);

    // Upward normal: v x u always has y = +Lx * Lz > 0
    vec3 nRaw = vec3(-si * gM.H * gM.Lz, gM.Lx * gM.Lz, si * sj * gM.H * gM.V);
    outN = normalize(nRaw);

    vec3 q = p - O;
    outSide = dot(q, outN);

    float qu = dot(q, u);
    float qv = dot(q, v);
    float c  = sj * gM.cDot;
    float a2 = FACET_A * FACET_A;
    float b2 = FACET_B * FACET_B;

    // Exact orthogonal projection onto the parallelogram plane
    float alpha = (a2 * qu - c * qv) * gM.invDet;
    float beta  = (b2 * qv - c * qu) * gM.invDet;

    outUV = clamp(vec2(alpha, beta), 0.0, 1.0);

    if (alpha >= 0.0 && alpha <= 1.0 && beta >= 0.0 && beta <= 1.0) {
        return outSide * outSide;
    }

    // Outside parallelogram: exact closest point lies on at most 2 violated edges
    float d2 = 1e9;
    float invB2 = 1.0 / b2;
    float invA2 = 1.0 / a2;

    if (alpha < 0.0) {
        d2 = min(d2, distSqSegment(q, v, invA2));
    } else if (alpha > 1.0) {
        d2 = min(d2, distSqSegment(q - u, v, invA2));
    }
    if (beta < 0.0) {
        d2 = min(d2, distSqSegment(q, u, invB2));
    } else if (beta > 1.0) {
        d2 = min(d2, distSqSegment(q - v, u, invB2));
    }
    return d2;
}

// Conservative AABB distance to the entire Miura-ori sheet (padded for clean grazing silhouettes)
float sdSheetBox(vec3 p) {
    const float pad = 0.06;
    vec3 bMin = vec3(-gM.halfWx - HALF_THICK - pad, -0.02, -gM.halfWz - HALF_THICK - pad);
    vec3 bMax = vec3( gM.halfWx + HALF_THICK + pad, SHEET_Y_BASE + gM.H + HALF_THICK + pad, gM.halfWz + HALF_THICK + pad);
    vec3 c = 0.5 * (bMin + bMax);
    vec3 e = 0.5 * (bMax - bMin);
    vec3 d = abs(p - c) - e;
    return length(max(d, 0.0)) + min(max(d.x, max(d.y, d.z)), 0.0);
}

// Fast exact SDF of the Miura-ori sheet via O(1) cell lookup + 3x3 neighborhood
float mapHero(vec3 p) {
    float dBox = sdSheetBox(p);
    if (dBox > 0.24) return dBox;

    float zLocal = p.z + gM.halfWz;
    int j0 = clamp(int(floor(zLocal / gM.Lz)), 0, NZ - 1);

    float tz = clamp((zLocal - float(j0) * gM.Lz) / gM.Lz, 0.0, 1.0);
    float xShift = ((j0 & 1) == 0) ? (tz * gM.V) : ((1.0 - tz) * gM.V);
    float xLocal = p.x + gM.halfWx - xShift;
    int i0 = clamp(int(floor(xLocal / gM.Lx)), 0, NX - 1);

    int iMin = max(0, i0 - 1);
    int iMax = min(NX - 1, i0 + 1);
    int jMin = max(0, j0 - 1);
    int jMax = min(NZ - 1, j0 + 1);

    float minD2 = 1e9;
    float tmpSide;
    vec2 tmpUV;
    vec3 tmpN;

    for (int fj = jMin; fj <= jMax; fj++) {
        for (int fi = iMin; fi <= iMax; fi++) {
            float d2 = evalFacetDistSq(p, fi, fj, tmpSide, tmpUV, tmpN);
            minD2 = min(minD2, d2);
        }
    }

    return sqrt(minD2) - HALF_THICK;
}

// Detailed surface query at hit point for shading, creases, and two-sided paper
FacetHit queryHeroSurface(vec3 p) {
    FacetHit hit;
    hit.dist = 1e9;
    hit.side = 0.0;
    hit.uv = vec2(0.5);
    hit.sheetUV = vec2(0.0);
    hit.nFacet = vec3(0.0, 1.0, 0.0);
    hit.uDir = vec3(1.0, 0.0, 0.0);
    hit.vDir = vec3(0.0, 0.0, 1.0);
    hit.fi = 0;
    hit.fj = 0;
    hit.outerEdge = 1.0;

    float zLocal = p.z + gM.halfWz;
    int j0 = clamp(int(floor(zLocal / gM.Lz)), 0, NZ - 1);
    float tz = clamp((zLocal - float(j0) * gM.Lz) / gM.Lz, 0.0, 1.0);
    float xShift = ((j0 & 1) == 0) ? (tz * gM.V) : ((1.0 - tz) * gM.V);
    float xLocal = p.x + gM.halfWx - xShift;
    int i0 = clamp(int(floor(xLocal / gM.Lx)), 0, NX - 1);

    int iMin = max(0, i0 - 1);
    int iMax = min(NX - 1, i0 + 1);
    int jMin = max(0, j0 - 1);
    int jMax = min(NZ - 1, j0 + 1);

    float minD2 = 1e9;
    for (int fj = jMin; fj <= jMax; fj++) {
        for (int fi = iMin; fi <= iMax; fi++) {
            float side;
            vec2 uv;
            vec3 nF;
            float d2 = evalFacetDistSq(p, fi, fj, side, uv, nF);
            if (d2 < minD2) {
                minD2 = d2;
                hit.side = side;
                hit.uv = uv;
                hit.nFacet = nF;
                hit.fi = fi;
                hit.fj = fj;
            }
        }
    }

    hit.dist = sqrt(minD2) - HALF_THICK;
    hit.sheetUV = vec2(float(hit.fi) + hit.uv.x, float(hit.fj) + hit.uv.y);

    float si = ((hit.fi & 1) == 0) ? 1.0 : -1.0;
    float sj = ((hit.fj & 1) == 0) ? 1.0 : -1.0;
    hit.uDir = normalize(vec3(gM.Lx, si * gM.H, 0.0));
    hit.vDir = normalize(vec3(sj * gM.V, 0.0, gM.Lz));

    float dOutX = min(hit.sheetUV.x, float(NX) - hit.sheetUV.x);
    float dOutZ = min(hit.sheetUV.y, float(NZ) - hit.sheetUV.y);
    hit.outerEdge = min(dOutX, dOutZ);

    return hit;
}

float mapScene(vec3 p) {
    return min(p.y, mapHero(p));
}

// Unit-weight tetrahedral normal (exact zero-bug contract)
vec3 calcNormalHero(vec3 p) {
    const float e = 0.00075;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapHero(p + k.xyy * e) +
        k.yyx * mapHero(p + k.yyx * e) +
        k.yxy * mapHero(p + k.yxy * e) +
        k.xxx * mapHero(p + k.xxx * e)
    );
}

// Clean hero-only soft shadow (no ph, bias p+N*0.014, tMin=0.025, step max(h,0.015))
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 64; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.005 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 1; i <= 5; i++) {
        float h = 0.015 + 0.052 * float(i * i) / 25.0;
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.74;
    }
    return clamp(1.0 - 3.3 * occ, 0.06, 1.0);
}

// -----------------------------------------------------------------------------
// Procedural Cotton Paper & Bench Micro-Texture
// -----------------------------------------------------------------------------
float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbmPaper(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise(p);
        p = rot * p * 2.07 + vec2(13.7, 29.1);
        a *= 0.5;
    }
    return v;
}

// Archival cotton paper fiber height field
float paperHeight(vec2 uv) {
    float fine = fbmPaper(uv * 28.0);
    float laid = sin(uv.x * 190.0 + fine * 2.8) * 0.15 + sin(uv.y * 55.0 + fine * 1.5) * 0.10;
    float tooth = vnoise(uv * 95.0) * 0.35;
    return fine * 0.65 + tooth + laid * 0.20;
}

// -----------------------------------------------------------------------------
// High-Contrast Studio Environment (Softboxes + Negative-Fill Flags)
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int mode) {
    float y = clamp(rd.y, -1.0, 1.0);
    // Base studio cyclorama gradient
    vec3 skyLow  = (mode == 1) ? vec3(0.09) : vec3(0.075, 0.082, 0.095);
    vec3 skyHigh = (mode == 1) ? vec3(0.22) : vec3(0.18, 0.20, 0.23);
    vec3 col = mix(skyLow, skyHigh, smoothstep(-0.15, 0.65, y));

    // Overhead studio softbox
    float overhead = smoothstep(0.62, 0.92, rd.y) * smoothstep(0.75, 0.25, abs(rd.x));
    vec3 overCol = (mode == 1) ? vec3(1.15) : vec3(1.12, 1.10, 1.06);
    col += overCol * overhead * 0.72;

    // Key-side large diffuser softbox
    vec3 keyBoxDir = normalize(vec3(0.68, 0.58, 0.44));
    if (mode == 2) keyBoxDir = normalize(vec3(0.92, 0.24, 0.30));
    if (mode == 3) keyBoxDir = normalize(vec3(-0.55, 0.42, -0.72));
    float keyBox = smoothstep(0.76, 0.95, dot(rd, keyBoxDir));
    vec3 keyBoxCol = (mode == 1) ? vec3(1.45) :
                     (mode == 2) ? vec3(1.55, 1.38, 1.16) :
                     (mode == 3) ? vec3(1.65, 1.48, 1.28) :
                                   vec3(1.48, 1.40, 1.28);
    col += keyBoxCol * keyBox * 0.95;

    // Cool subtle fill strip on opposite side
    vec3 fillBoxDir = normalize(vec3(-0.78, 0.35, 0.52));
    float fillBox = smoothstep(0.78, 0.94, dot(rd, fillBoxDir));
    vec3 fillCol = (mode == 1) ? vec3(0.55) : vec3(0.48, 0.56, 0.68);
    col += fillCol * fillBox * 0.45;

    // Negative-fill black flags for crisp contrast & sculptural edge separation
    vec3 negFlag1 = normalize(vec3(-0.62, 0.12, -0.78));
    vec3 negFlag2 = normalize(vec3( 0.82, 0.08, -0.56));
    float flagMask = max(
        smoothstep(0.72, 0.88, dot(rd, negFlag1)),
        smoothstep(0.76, 0.90, dot(rd, negFlag2))
    );
    col *= mix(1.0, 0.18, flagMask);

    return col;
}

// ACES Filmic Tone Mapping
vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Main Render
// -----------------------------------------------------------------------------
void main() {
    initMiura(uOpen);

    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / uResolution.y;

    // Camera setup: 0 = hero 3/4 sculptural view, 1 = ~2.5x macro on vertex + arch + cut edge
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        // Macro view framed on a front-right 4-way Miura-ori vertex and open tunnel arch
        float vx = gM.Lx * 0.85;
        float vz = gM.Lz * 1.15;
        ta = vec3(vx, SHEET_Y_BASE + gM.H * 0.44, vz);
        ro = ta + vec3(0.92, 0.66, 1.08);
        fl = 2.35;
    } else {
        ta = vec3(0.0, SHEET_Y_BASE + gM.H * 0.36, 0.0);
        ro = vec3(2.35, 1.78, 2.68);
        fl = 2.15;
    }

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uu * uv.x + vv * uv.y + ww * fl);

    // Raymarch scene (hero + studio bench y = 0)
    float t = 0.0;
    const float tMax = 18.0;
    bool hit = false;
    for (int i = 0; i < 144; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0004) {
            hit = true;
            break;
        }
        t += d * 0.75;
        if (t > tMax) break;
    }

    vec3 col;
    if (!hit) {
        // Studio cyclorama backdrop
        col = evalStudioEnv(rd, uLightMode);
        // Subtle vignette on studio backdrop
        col *= mix(1.0, 0.72, smoothstep(0.25, 1.25, length(uv)));
    } else {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        // Lighting rig per uLightMode (0=hero, 1=grayscale, 2=grazing, 3=backlit)
        vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol;
        float shadowK = 14.0;
        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir  = normalize(vec3(0.68, 0.54, 0.49));
            keyCol  = vec3(1.95);
            fillDir = normalize(vec3(-0.72, 0.42, 0.55));
            fillCol = vec3(0.28);
            rimDir  = normalize(vec3(-0.35, 0.52, -0.78));
            rimCol  = vec3(0.45);
            shadowK = 15.0;
        } else if (uLightMode == 2) {
            // Low-angle grazing raking light
            keyDir  = normalize(vec3(0.92, 0.24, 0.31));
            keyCol  = vec3(3.05, 2.70, 2.26);
            fillDir = normalize(vec3(-0.68, 0.55, 0.48));
            fillCol = vec3(0.32, 0.38, 0.48);
            rimDir  = normalize(vec3(-0.45, 0.32, -0.83));
            rimCol  = vec3(0.55, 0.60, 0.68);
            shadowK = 18.0;
        } else if (uLightMode == 3) {
            // Backlit with warm rim & paper translucency
            keyDir  = normalize(vec3(-0.52, 0.46, -0.72));
            keyCol  = vec3(2.95, 2.58, 2.15);
            fillDir = normalize(vec3(0.60, 0.52, 0.61));
            fillCol = vec3(0.44, 0.50, 0.58);
            rimDir  = normalize(vec3(0.20, 0.85, -0.48));
            rimCol  = vec3(0.75, 0.72, 0.66);
            shadowK = 16.0;
        } else {
            // Hero museum studio lighting (sculptural 3/4 raking key, restrained fill)
            keyDir  = normalize(vec3(0.72, 0.50, 0.48));
            keyCol  = vec3(2.05, 1.92, 1.74);
            fillDir = normalize(vec3(-0.74, 0.44, 0.51));
            fillCol = vec3(0.26, 0.32, 0.42);
            rimDir  = normalize(vec3(-0.32, 0.54, -0.78));
            rimCol  = vec3(0.52, 0.56, 0.62);
            shadowK = 15.0;
        }

        if (isBench) {
            // Honed matte architectural slate studio bench
            vec3 N = vec3(0.0, 1.0, 0.0);
            float grain = fbmPaper(p.xz * 2.6) * 0.5 + vnoise(p.xz * 18.0) * 0.5;
            vec3 benchAlbedo = (uLightMode == 1)
                ? vec3(0.145 + 0.018 * (grain - 0.5))
                : vec3(0.135, 0.140, 0.148) + vec3(0.016, 0.015, 0.014) * (grain - 0.5);

            float sh = calcSoftShadow(p + N * 0.014, keyDir, 6.0, shadowK);
            float ao = calcAO(p, N);

            float ndlKey  = max(dot(N, keyDir), 0.0);
            float ndlFill = max(dot(N, fillDir), 0.0);
            float ndlRim  = max(dot(N, rimDir), 0.0);

            vec3 diff = benchAlbedo * (
                keyCol * ndlKey * sh +
                fillCol * ndlFill * (0.45 + 0.55 * ao) +
                rimCol * ndlRim * 0.35 * ao
            );

            // Subtle matte sheen from studio softboxes
            vec3 R = reflect(rd, N);
            float fres = pow(1.0 - max(dot(N, -rd), 0.0), 5.0);
            vec3 envSpec = evalStudioEnv(R, uLightMode) * mix(0.03, 0.18, fres) * (0.35 + 0.65 * sh) * ao;

            // Subtle warm ivory bounce under the sheet
            float sheetProx = exp(-sdSheetBox(p) * 3.8);
            vec3 bounceCol = (uLightMode == 1) ? vec3(0.06) : vec3(0.075, 0.070, 0.062);

            col = diff + envSpec + benchAlbedo * bounceCol * sheetProx * (1.0 - ao * 0.5);

            // Smooth distance falloff into studio cyclorama
            float distFade = smoothstep(5.5, 14.5, length(p.xz));
            col = mix(col, evalStudioEnv(rd, uLightMode), distFade);
        } else {
            // Thick archival cotton card stock Miura-ori sheet
            vec3 Ngeom = calcNormalHero(p);
            FacetHit fh = queryHeroSurface(p);

            // Identify face (top ivory vs underside slate-blue) vs cut fibrous outer edge
            float alignFacet = abs(dot(Ngeom, fh.nFacet));
            bool isCutEdge = (fh.outerEdge < 0.038) && (alignFacet < 0.62);
            bool isTopFace = (fh.side >= 0.0);

            // Continuous cotton paper fiber texture locked to unfolded sheet coordinates
            vec2 pUV = fh.sheetUV;
            float h0 = paperHeight(pUV);
            float epsUV = 0.0022;
            float hx = paperHeight(pUV + vec2(epsUV, 0.0)) - h0;
            float hy = paperHeight(pUV + vec2(0.0, epsUV)) - h0;

            // Crisp debossed score crease lines along every interior mountain/valley fold
            float dU0 = fh.uv.x;
            float dU1 = 1.0 - fh.uv.x;
            float dV0 = fh.uv.y;
            float dV1 = 1.0 - fh.uv.y;

            // Mask out outer perimeter edges so only interior folds get score creases
            float distCreaseU = 1.0;
            if (fh.fi > 0)      distCreaseU = min(distCreaseU, dU0);
            if (fh.fi < NX - 1) distCreaseU = min(distCreaseU, dU1);

            float distCreaseV = 1.0;
            if (fh.fj > 0)      distCreaseV = min(distCreaseV, dV0);
            if (fh.fj < NZ - 1) distCreaseV = min(distCreaseV, dV1);

            float dCrease = min(distCreaseU, distCreaseV);
            float scoreLine = exp(-dCrease * 72.0);
            float scoreBevel = exp(-dCrease * 24.0);

            // Perturb shading normal with tactile cotton tooth + crisp score groove
            vec3 N = Ngeom;
            if (!isCutEdge) {
                float bumpAmt = 0.22;
                vec3 fiberGrad = fh.uDir * (hx * bumpAmt) + fh.vDir * (hy * bumpAmt);

                // Crisp score crease normal kick along u or v fold
                float signU = (dU0 < dU1) ? -1.0 : 1.0;
                float signV = (dV0 < dV1) ? -1.0 : 1.0;
                float creaseGradU = exp(-distCreaseU * 62.0) * smoothstep(0.0, 0.012, distCreaseU) * signU;
                float creaseGradV = exp(-distCreaseV * 62.0) * smoothstep(0.0, 0.012, distCreaseV) * signV;
                vec3 scoreGrad = (fh.uDir * creaseGradU + fh.vDir * creaseGradV) * 0.24;

                N = normalize(Ngeom - fiberGrad - scoreGrad);
            } else {
                // Fibrous deckle/cut paper edge micro-normal
                float edgeFib = vnoise(vec2(pUV.x + pUV.y, fh.side * 90.0) * 24.0) - 0.5;
                N = normalize(Ngeom + fh.nFacet * edgeFib * 0.26);
            }

            // Archival card stock albedos with crisp cotton rag grain
            float mottling = fbmPaper(pUV * 3.8) - 0.5;
            float fleck = smoothstep(0.82, 0.95, vnoise(pUV * 74.0));

            vec3 ivoryCol = vec3(0.84, 0.79, 0.70)
                          + vec3(0.048, 0.042, 0.034) * mottling
                          + vec3(0.044, 0.038, 0.030) * (h0 - 0.5)
                          - vec3(0.085, 0.078, 0.065) * fleck * 0.55;

            vec3 slateCol = vec3(0.22, 0.31, 0.42)
                          + vec3(0.030, 0.034, 0.040) * mottling
                          + vec3(0.028, 0.032, 0.038) * (h0 - 0.5)
                          + vec3(0.045, 0.050, 0.056) * fleck * 0.40;

            // Cut edge shows duplex cream/cotton core with subtle layer transition
            float coreMix = smoothstep(-HALF_THICK * 0.65, HALF_THICK * 0.65, fh.side);
            float coreFiber = vnoise(vec2((pUV.x + pUV.y) * 55.0, fh.side * 140.0));
            vec3 edgeCol = mix(
                vec3(0.32, 0.39, 0.46),
                vec3(0.79, 0.74, 0.66),
                coreMix
            );
            // Bright fibrous cotton core band in the center of the card thickness
            float centerCore = exp(-pow(fh.side / (HALF_THICK * 0.55), 2.0));
            edgeCol = mix(edgeCol, vec3(0.85, 0.81, 0.74) * (0.86 + 0.24 * coreFiber), centerCore * 0.68);

            vec3 albedo = isCutEdge ? edgeCol : (isTopFace ? ivoryCol : slateCol);

            // Crisp score crease contrast & valley pocket darkening
            if (!isCutEdge) {
                vec3 creaseTint = isTopFace ? vec3(0.90, 0.86, 0.78) : vec3(0.30, 0.39, 0.49);
                albedo = mix(albedo, creaseTint, scoreLine * 0.20);
                albedo *= (1.0 - scoreBevel * 0.11);
            }

            // Pure neutral grayscale override for uLightMode == 1
            if (uLightMode == 1) {
                float lum = isCutEdge ? mix(0.42, 0.70, coreMix) : (isTopFace ? 0.72 : 0.34);
                lum += 0.042 * mottling + 0.036 * (h0 - 0.5) - scoreBevel * 0.09;
                albedo = vec3(clamp(lum, 0.16, 0.84));
            }

            // Shadows & Ambient Occlusion (deepened in valley creases)
            float sh = calcSoftShadow(p + Ngeom * 0.014, keyDir, 5.5, shadowK);
            float ao = calcAO(p, Ngeom);
            float creaseAO = ao * (1.0 - scoreBevel * 0.24);

            // Diffuse lighting (Oren-Nayar-like soft paper wrap on rough cotton stock)
            vec3 V = -rd;
            float ndlKey  = max(dot(N, keyDir), 0.0);
            float ndlFill = max(dot(N, fillDir), 0.0);
            float ndlRim  = max(dot(N, rimDir), 0.0);

            // Soft velvet-paper diffuse lift at grazing angles
            float ndv = max(dot(N, V), 0.0);
            float paperSheen = pow(1.0 - ndv, 3.0) * 0.16;

            vec3 direct = keyCol * ndlKey * sh;
            vec3 fill   = fillCol * (ndlFill * 0.85 + 0.15) * (0.18 + 0.82 * creaseAO);
            vec3 rim    = rimCol * ndlRim * (0.20 + 0.80 * paperSheen) * creaseAO;

            // Restrained studio environment hemisphere diffuse + crisp matte specular
            vec3 envDiff = evalStudioEnv(N, uLightMode) * (0.08 + 0.18 * creaseAO * creaseAO);
            vec3 Hkey = normalize(keyDir + V);
            float spec = pow(max(dot(N, Hkey), 0.0), 26.0) * 0.065 * sh;

            // Subtle warm cotton card-stock translucency (strongest in backlit mode)
            float backLight = pow(clamp(dot(V, -keyDir), 0.0, 1.0), 3.0);
            float sssAmt = (uLightMode == 3) ? 0.28 : 0.04;
            vec3 sssTint = (uLightMode == 1) ? vec3(0.55) : vec3(0.95, 0.80, 0.58);
            vec3 sss = sssTint * keyCol * (backLight * 0.65 + max(dot(-N, keyDir), 0.0) * 0.35) * sssAmt * (0.25 + 0.75 * creaseAO);

            // Subtle bounce from studio bench onto downward-facing facets
            float downMask = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0);
            vec3 benchBounce = ((uLightMode == 1) ? vec3(0.08) : vec3(0.08, 0.085, 0.095)) * downMask * creaseAO;

            // Restrained valley inter-reflection (keeps shadowed pockets deep & sculptural)
            vec3 valleyBounce = ((uLightMode == 1) ? vec3(0.045) : vec3(0.065, 0.056, 0.046)) * (1.0 - sh) * (0.22 + 0.78 * creaseAO);

            col = albedo * (direct + fill + rim + envDiff + benchBounce + valleyBounce)
                + keyCol * spec
                + sss * albedo;
        }
    }

    // Exposure & ACES Filmic Tone Mapping -> sRGB
    col *= 0.76;
    col = acesToneMap(col);
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
