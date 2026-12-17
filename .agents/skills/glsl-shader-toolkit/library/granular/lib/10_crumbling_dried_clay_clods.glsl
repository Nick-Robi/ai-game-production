#version 300 es
precision highp float;
precision highp int;

uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
uniform int uLightMode;
uniform int uCamMode;

out vec4 fragColor;

const float PI = 3.14159265359;

// -----------------------------------------------------------------------------
// Hash & Procedural Noise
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

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float noise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + vec3(0.0, 0.0, 0.0));
    float n100 = hash13(i + vec3(1.0, 0.0, 0.0));
    float n010 = hash13(i + vec3(0.0, 1.0, 0.0));
    float n110 = hash13(i + vec3(1.0, 1.0, 0.0));
    float n001 = hash13(i + vec3(0.0, 0.0, 1.0));
    float n101 = hash13(i + vec3(1.0, 0.0, 1.0));
    float n011 = hash13(i + vec3(0.0, 1.0, 1.0));
    float n111 = hash13(i + vec3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, f.x);
    float nx10 = mix(n010, n110, f.x);
    float nx01 = mix(n001, n101, f.x);
    float nx11 = mix(n011, n111, f.x);

    float nxy0 = mix(nx00, nx10, f.y);
    float nxy1 = mix(nx01, nx11, f.y);
    return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    mat3 m = mat3(
         0.00,  0.80,  0.60,
        -0.80,  0.36, -0.48,
        -0.60, -0.48,  0.64
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = m * p * 2.03 + vec3(13.1, 7.7, 5.3);
        a *= 0.5;
    }
    return v;
}

// 3D Voronoi returning vec2(minDist, edgeDist) for desiccation cracks & facets
vec2 voronoiCrack3D(vec3 x) {
    vec3 n = floor(x);
    vec3 f = fract(x);

    vec3 mg = vec3(0.0);
    vec3 mr = vec3(0.0);
    float md = 8.0;

    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                float d = dot(r, r);
                if (d < md) {
                    md = d;
                    mr = r;
                    mg = g;
                }
            }
        }
    }

    float edge = 8.0;
    for (int k = -1; k <= 1; k++) {
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                vec3 g = mg + vec3(float(i), float(j), float(k));
                vec3 o = hash33(n + g);
                vec3 r = g + o - f;
                if (dot(mr - r, mr - r) > 0.0001) {
                    edge = min(edge, dot(0.5 * (mr + r), normalize(r - mr)));
                }
            }
        }
    }
    return vec2(sqrt(md), edge);
}

// -----------------------------------------------------------------------------
// SDF Helpers & Rotations
// -----------------------------------------------------------------------------
mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return max(a, b) + h * h * k * 0.25;
}

// Angular faceted polyhedron representing a dried clay clod cleaved along shrinkage planes
float sdClayPoly(vec3 p, vec3 rad, float seed, float roundness) {
    // Base distorted ellipsoid
    vec3 q = p / rad;
    float d = (length(q) - 1.0) * min(min(rad.x, rad.y), rad.z);

    // Intersect 7 angular polygonal cleavage planes
    float s0 = seed * 17.31;
    vec3 n1 = normalize(vec3( 0.82,  0.46,  0.34));
    vec3 n2 = normalize(vec3(-0.78,  0.52,  0.35));
    vec3 n3 = normalize(vec3( 0.18,  0.88, -0.44));
    vec3 n4 = normalize(vec3(-0.32,  0.36, -0.87));
    vec3 n5 = normalize(vec3( 0.42, -0.24,  0.87));
    vec3 n6 = normalize(vec3(-0.66, -0.48, -0.58));
    vec3 n7 = normalize(vec3( 0.12, -0.96,  0.22));

    float scale = length(rad) * 0.56;
    d = smax(d, dot(p, n1) - scale * (0.76 + 0.14 * sin(s0 + 1.1)), roundness);
    d = smax(d, dot(p, n2) - scale * (0.74 + 0.14 * cos(s0 + 2.3)), roundness);
    d = smax(d, dot(p, n3) - scale * (0.68 + 0.12 * sin(s0 + 3.7)), roundness);
    d = smax(d, dot(p, n4) - scale * (0.75 + 0.14 * cos(s0 + 4.9)), roundness);
    d = smax(d, dot(p, n5) - scale * (0.72 + 0.12 * sin(s0 + 5.5)), roundness);
    d = smax(d, dot(p, n6) - scale * (0.78 + 0.12 * cos(s0 + 6.4)), roundness);
    d = smax(d, dot(p, n7) - scale * (0.58 + 0.10 * sin(s0 + 7.2)), roundness);

    return d;
}

// Sub-angular jagged crumb
float sdCrumb(vec3 p, float r, float seed) {
    vec3 q = p;
    q.xz = rot2(seed * 3.1) * q.xz;
    q.xy = rot2(seed * 2.3) * q.xy;
    float d = length(q * vec3(0.95, 1.25, 0.85)) - r;
    // 4 sharp cleavage cuts
    d = smax(d, dot(q, normalize(vec3( 0.7,  0.6,  0.4))) - r * 0.68, r * 0.16);
    d = smax(d, dot(q, normalize(vec3(-0.8,  0.5, -0.3))) - r * 0.64, r * 0.16);
    d = smax(d, dot(q, normalize(vec3( 0.2,  0.7, -0.7))) - r * 0.62, r * 0.16);
    d = smax(d, dot(q, normalize(vec3(-0.3, -0.8,  0.5))) - r * 0.60, r * 0.16);
    return d;
}

// -----------------------------------------------------------------------------
// Scene Geometry: Crumbling Dried Clay Clods + Talus Silt Aprons
// Returns vec4(dist, matId, freshFracture, crackMask)
// matId: 1.0 = primary/secondary clay clod, 2.0 = talus dusty silt apron
// -----------------------------------------------------------------------------
struct HitInfo {
    float d;
    float matId;
    float freshFrac;
    float crack;
    float clodId;
};

HitInfo mapHeroDetail(vec3 p, bool computeCracks) {
    HitInfo res;
    res.d = 1e5;
    res.matId = 1.0;
    res.freshFrac = 0.0;
    res.crack = 0.0;
    res.clodId = 0.0;

    float open = clamp(uOpen, 0.0, 1.0);
    // Smooth easing for fracture separation
    float sep = open * open * (3.0 - 2.0 * open);

    // Quick coarse bounding sphere for distant rays
    float dBound = length(p - vec3(0.0, 0.28, 0.0)) - 1.95;
    if (dBound > 0.28) {
        res.d = dBound;
        return res;
    }

    // Shared surface micro-roughness and gritty earth grain
    float coarseWarp = (fbm3(p * 3.8 + vec3(1.7, 0.4, 2.9)) - 0.5) * 0.052;
    float medGrain   = (noise3(p * 18.0 + vec3(4.2, 1.1, 7.3)) - 0.5) * 0.016;
    float fineSilt   = (noise3(p * 48.0 + vec3(9.1, 3.5, 2.2)) - 0.5) * 0.0055;
    float strata     = sin(p.y * 24.0 + noise3(p * 5.2) * 3.4) * 0.004;

    // -------------------------------------------------------------------------
    // 1. PRIMARY HERO CLOD A (Center-left, tall polygonal dried clod)
    //    Splits cleanly through its thick core as uOpen increases
    // -------------------------------------------------------------------------
    {
        // Left-back main half
        vec3 pa1 = p - vec3(-0.28 - sep * 0.16, 0.29 - sep * 0.02, 0.04 + sep * 0.07);
        pa1.xz = rot2(0.32 + sep * 0.13) * pa1.xz;
        pa1.xy = rot2(0.08 + sep * 0.10) * pa1.xy;
        float da1 = sdClayPoly(pa1, vec3(0.46, 0.36, 0.40), 1.2, 0.020);
        // Clean diagonal fracture plane through center of clod
        vec3 fracN1 = normalize(vec3(0.78, 0.16, -0.60));
        float fracWarp1 = (noise3(pa1 * 9.0 + vec3(2.1)) - 0.5) * 0.020
                        + (noise3(pa1 * 24.0) - 0.5) * 0.006;
        float cutA1 = dot(pa1, fracN1) + 0.01 + fracWarp1;
        float da1Cut = smax(da1, cutA1, 0.012);
        float fresh1 = smoothstep(-0.025, 0.006, cutA1 - da1);

        // Front-right cleaved half of Clod A
        vec3 pa2 = p - vec3(-0.28 + sep * 0.19, 0.29 - sep * 0.048, 0.04 - sep * 0.13);
        pa2.xz = rot2(0.32 - sep * 0.19) * pa2.xz;
        pa2.xy = rot2(0.08 - sep * 0.16) * pa2.xy;
        float da2 = sdClayPoly(pa2, vec3(0.46, 0.36, 0.40), 1.2, 0.020);
        float fracWarp2 = (noise3(pa2 * 9.0 + vec3(2.1)) - 0.5) * 0.020
                        + (noise3(pa2 * 24.0) - 0.5) * 0.006;
        float cutA2 = -(dot(pa2, fracN1) + 0.01 + fracWarp2);
        float da2Cut = smax(da2, cutA2, 0.012);
        float fresh2 = smoothstep(-0.025, 0.006, cutA2 - da2);

        // Flatten undersides cleanly against bench
        da1Cut = smax(da1Cut, -p.y + 0.002, 0.014);
        da2Cut = smax(da2Cut, -p.y + 0.002, 0.014);

        if (da1Cut < res.d) {
            res.d = da1Cut;
            res.matId = 1.0;
            res.freshFrac = fresh1 * smoothstep(0.02, 0.22, open);
            res.clodId = 1.0;
        }
        if (da2Cut < res.d) {
            res.d = da2Cut;
            res.matId = 1.0;
            res.freshFrac = fresh2 * smoothstep(0.02, 0.22, open);
            res.clodId = 2.0;
        }
    }

    // -------------------------------------------------------------------------
    // 2. PRIMARY CLOD B (Right-back, broad tabular desiccated block)
    //    Fractures cleanly through its thick midsection into two solid blocks
    // -------------------------------------------------------------------------
    {
        vec3 pb1 = p - vec3(0.36 + sep * 0.15, 0.23 - sep * 0.012, -0.14 - sep * 0.10);
        pb1.xz = rot2(-0.58 - sep * 0.11) * pb1.xz;
        pb1.yz = rot2(0.10 + sep * 0.07) * pb1.yz;
        float db1 = sdClayPoly(pb1, vec3(0.45, 0.30, 0.40), 3.7, 0.020);
        // Split plane perpendicular to long axis through thick core (no thin fins)
        vec3 fracNB = normalize(vec3(0.72, 0.12, 0.68));
        float fwB1 = (noise3(pb1 * 8.5 + vec3(5.4)) - 0.5) * 0.018;
        float cutB1 = dot(pb1, fracNB) + 0.02 + fwB1;
        float db1Cut = smax(smax(db1, cutB1, 0.012), -p.y + 0.002, 0.014);
        float freshB1 = smoothstep(-0.025, 0.006, cutB1 - db1);

        vec3 pb2 = p - vec3(0.36 + sep * 0.02, 0.23 - sep * 0.036, -0.14 + sep * 0.15);
        pb2.xz = rot2(-0.58 + sep * 0.16) * pb2.xz;
        pb2.yz = rot2(0.10 - sep * 0.12) * pb2.yz;
        float db2 = sdClayPoly(pb2, vec3(0.45, 0.30, 0.40), 3.7, 0.020);
        float fwB2 = (noise3(pb2 * 8.5 + vec3(5.4)) - 0.5) * 0.018;
        float cutB2 = -(dot(pb2, fracNB) + 0.02 + fwB2);
        float db2Cut = smax(smax(db2, cutB2, 0.012), -p.y + 0.002, 0.014);
        float freshB2 = smoothstep(-0.025, 0.006, cutB2 - db2);

        if (db1Cut < res.d) {
            res.d = db1Cut;
            res.matId = 1.0;
            res.freshFrac = freshB1 * smoothstep(0.02, 0.22, open);
            res.clodId = 3.0;
        }
        if (db2Cut < res.d) {
            res.d = db2Cut;
            res.matId = 1.0;
            res.freshFrac = freshB2 * smoothstep(0.02, 0.22, open);
            res.clodId = 4.0;
        }
    }

    // -------------------------------------------------------------------------
    // 3. PRIMARY CLOD C (Front-right angular wedge clod)
    // -------------------------------------------------------------------------
    {
        vec3 pc = p - vec3(0.24 + sep * 0.16, 0.165 - sep * 0.01, 0.34 + sep * 0.14);
        pc.xz = rot2(1.12 + sep * 0.24) * pc.xz;
        pc.xy = rot2(-0.14 - sep * 0.12) * pc.xy;
        float dc = sdClayPoly(pc, vec3(0.32, 0.22, 0.28), 6.4, 0.018);
        dc = smax(dc, -p.y + 0.002, 0.012);
        if (dc < res.d) {
            res.d = dc;
            res.matId = 1.0;
            res.freshFrac = 0.0;
            res.clodId = 5.0;
        }
    }

    // -------------------------------------------------------------------------
    // 4. SECONDARY CLOD D (Left-back leaning chunk)
    // -------------------------------------------------------------------------
    {
        vec3 pd = p - vec3(-0.64 - sep * 0.11, 0.15, -0.30 - sep * 0.08);
        pd.xz = rot2(-1.35 - sep * 0.15) * pd.xz;
        pd.yz = rot2(0.18) * pd.yz;
        float dd = sdClayPoly(pd, vec3(0.29, 0.20, 0.25), 9.1, 0.016);
        dd = smax(dd, -p.y + 0.002, 0.012);
        if (dd < res.d) {
            res.d = dd;
            res.matId = 1.0;
            res.freshFrac = 0.0;
            res.clodId = 6.0;
        }
    }

    // Apply natural dry clay surface relief + modulated organic desiccation cracks
    float clodDist = res.d + coarseWarp * 0.65 + medGrain + fineSilt + strata;

    float crackVal = 0.0;
    if (computeCracks && clodDist < 0.08) {
        // Strongly warped, gritty FBM-modulated desiccation cracks (not uniform Voronoi pillows)
        vec3 warp = vec3(
            fbm3(p * 8.5 + vec3(1.2, 3.4, 5.6)),
            fbm3(p * 8.5 + vec3(4.7, 2.1, 8.3)),
            fbm3(p * 8.5 + vec3(7.9, 6.2, 1.5))
        ) - 0.5;
        vec3 cp = p * 4.6 + vec3(0.0, 0.0, res.clodId * 1.37) + warp * 0.68;
        vec2 vc1 = voronoiCrack3D(cp);
        float c1 = 1.0 - smoothstep(0.0, 0.036, vc1.y);

        // Secondary hairline crazing modulated by gritty clay patches
        vec3 cp2 = p * 11.5 + vec3(res.clodId * 2.13, 3.4, 1.7) + warp * 0.55;
        vec2 vc2 = voronoiCrack3D(cp2);
        float c2 = (1.0 - smoothstep(0.0, 0.032, vc2.y)) * 0.45;

        // Patchy modulation so cracks break organically across dusty earth planes
        float patchMask = smoothstep(0.28, 0.72, fbm3(p * 4.2 + vec3(res.clodId * 3.1, 1.7, 2.3)));
        float crustMask = mix(1.0, 0.28, res.freshFrac);
        crackVal = clamp((c1 * (0.35 + 0.65 * patchMask) + c2 * patchMask) * crustMask, 0.0, 1.0);
        // Subtle, sharp hairline V-groove (halved depth so faces stay flat & angular)
        clodDist += crackVal * 0.0065;
    }
    res.d = clodDist;
    res.crack = crackVal;

    // -------------------------------------------------------------------------
    // 5. SUB-ANGULAR CRUMBLED FRAGMENTS (scattered + freshly shed by uOpen)
    // -------------------------------------------------------------------------
    // 10 deterministic crumbs around the cluster and fracture seams
    vec4 crumbs[10];
    crumbs[0] = vec4(-0.04 + sep * 0.05, 0.068,  0.42 + sep * 0.10, 0.095);
    crumbs[1] = vec4(-0.56 - sep * 0.08, 0.062,  0.34 + sep * 0.09, 0.088);
    crumbs[2] = vec4( 0.64 + sep * 0.09, 0.056,  0.22 + sep * 0.07, 0.082);
    crumbs[3] = vec4( 0.04 - sep * 0.04, 0.052, -0.44 - sep * 0.08, 0.078);
    crumbs[4] = vec4(-0.34 - sep * 0.06, 0.044,  0.54 + sep * 0.08, 0.064);
    crumbs[5] = vec4( 0.48 + sep * 0.07, 0.046,  0.52 + sep * 0.09, 0.068);
    crumbs[6] = vec4(-0.78 - sep * 0.05, 0.042,  0.06 + sep * 0.04, 0.062);
    crumbs[7] = vec4( 0.72 + sep * 0.06, 0.038, -0.26 - sep * 0.05, 0.056);
    // Freshly crumbled fragments emerging from the main split seam as uOpen increases
    crumbs[8] = vec4(-0.14 + sep * 0.03, 0.038 + (1.0 - sep) * 0.03, 0.06 - sep * 0.03, mix(0.042, 0.066, sep));
    crumbs[9] = vec4( 0.28 + sep * 0.04, 0.034 + (1.0 - sep) * 0.02, 0.04 + sep * 0.06, mix(0.038, 0.058, sep));

    for (int i = 0; i < 10; i++) {
        vec4 c = crumbs[i];
        vec3 qc = p - c.xyz;
        float boundC = length(qc) - c.w * 1.45;
        if (boundC < res.d) {
            float dc = sdCrumb(qc, c.w, float(i) * 1.73 + 0.5);
            dc += medGrain * 0.75 + fineSilt * 0.8;
            dc = smax(dc, -p.y + 0.001, 0.006);
            if (dc < res.d) {
                res.d = dc;
                res.matId = 1.0;
                res.freshFrac = (i >= 8) ? smoothstep(0.05, 0.35, open) * 0.85 : 0.15;
                res.crack = 0.0;
                res.clodId = 10.0 + float(i);
            }
        }
    }

    // -------------------------------------------------------------------------
    // 6. TALUS APRONS OF DUSTY SILT POWDER & MICRO-CRUMBS AROUND CLOD BASES
    // -------------------------------------------------------------------------
    if (p.y < 0.24) {
        vec2 xz = p.xz;
        // Multi-lobed apron hugging the clod bases
        float rA = length(xz - vec2(-0.24,  0.04));
        float rB = length(xz - vec2( 0.34, -0.10));
        float rC = length(xz - vec2( 0.20,  0.34));
        float rD = length(xz - vec2(-0.56, -0.24));
        float rSeam = length(xz - vec2(-0.08, 0.06));

        float lobeA = exp(-rA * rA * 2.1) * 0.092;
        float lobeB = exp(-rB * rB * 2.4) * 0.082;
        float lobeC = exp(-rC * rC * 3.6) * 0.064;
        float lobeD = exp(-rD * rD * 4.2) * 0.058;
        // Fresh powder spilled into the fracture gap as uOpen grows
        float lobeS = exp(-rSeam * rSeam * 5.5) * (0.032 + sep * 0.046);

        float apronBase = max(max(lobeA, lobeB), max(lobeC, lobeD));
        apronBase = smin(-apronBase, -lobeS, 0.04); // smooth blend
        apronBase = -apronBase;

        // Irregular feathery perimeter & granular silt clumping
        float edgeNoise = fbm3(vec3(xz * 2.8, 1.4));
        float granular = noise3(vec3(xz * 26.0, 2.3)) * 0.011
                       + noise3(vec3(xz * 64.0, 5.1)) * 0.0045;
        // Micro-pebbles scattered on the talus slope
        vec2 cell = floor(xz * 15.0);
        vec2 cf   = fract(xz * 15.0) - 0.5;
        vec2 jit  = (vec2(hash12(cell), hash12(cell + 17.3)) - 0.5) * 0.55;
        float pebR = 0.14 + 0.16 * hash12(cell + 41.2);
        float peb = max(0.0, pebR - length(cf - jit)) * 0.045;
        float pebMask = smoothstep(0.008, 0.045, apronBase);

        float talusH = apronBase * (0.72 + 0.56 * edgeNoise) - 0.016 + (granular + peb) * pebMask;
        float dTalus = (p.y - talusH) * 0.85;

        if (dTalus < res.d) {
            res.d = dTalus;
            res.matId = 2.0;
            res.freshFrac = smoothstep(0.32, 0.08, rSeam) * sep * 0.5;
            res.crack = 0.0;
            res.clodId = 0.0;
        }
    }

    return res;
}

float mapHero(vec3 p) {
    return mapHeroDetail(p, true).d;
}

float mapHeroFast(vec3 p) {
    return mapHeroDetail(p, false).d;
}

float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normal (Zero-Bug Rule #1)
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const float e = 0.0014;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// -----------------------------------------------------------------------------
// Hero-Only Soft Shadow (Zero-Bug Rule #3: clean res = min(res, k*h/t))
// -----------------------------------------------------------------------------
float calcSoftShadow(vec3 p, vec3 N, vec3 rd, float k) {
    vec3 ro = p + N * 0.014;
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 44; i++) {
        float h = mapHeroFast(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > 4.5) break;
    }
    return clamp(res, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Ambient Occlusion
// -----------------------------------------------------------------------------
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.065 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.2 * occ, 0.22, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment Sky with Softboxes + Negative-Fill Flags (Zero-Bug Rule #4)
// -----------------------------------------------------------------------------
vec3 evalStudioEnv(vec3 rd, int lightMode) {
    float up = clamp(rd.y, 0.0, 1.0);
    // Soft neutral studio dome gradient
    vec3 baseSky = mix(vec3(0.14, 0.135, 0.13), vec3(0.32, 0.33, 0.35), pow(up, 0.65));
    if (lightMode == 1) {
        baseSky = vec3(mix(0.16, 0.34, pow(up, 0.65)));
    } else if (lightMode == 2) {
        baseSky = mix(vec3(0.09, 0.088, 0.085), vec3(0.20, 0.21, 0.23), pow(up, 0.7));
    } else if (lightMode == 3) {
        baseSky = mix(vec3(0.11, 0.11, 0.12), vec3(0.26, 0.27, 0.29), pow(up, 0.65));
    }

    // Overhead key softbox
    vec3 sb1Dir = normalize(vec3(-0.48, 0.74, 0.46));
    float sb1 = smoothstep(0.76, 0.94, dot(rd, sb1Dir));
    vec3 sb1Col = (lightMode == 1) ? vec3(1.10) : vec3(1.18, 1.12, 1.02);

    // Cool fill softbox on opposite side
    vec3 sb2Dir = normalize(vec3(0.68, 0.56, 0.46));
    float sb2 = smoothstep(0.70, 0.92, dot(rd, sb2Dir));
    vec3 sb2Col = (lightMode == 1) ? vec3(0.55) : vec3(0.50, 0.56, 0.64);

    // Backlight strip softbox
    vec3 sb3Dir = normalize(vec3(0.05, 0.42, -0.90));
    float sb3 = smoothstep(0.74, 0.95, dot(rd, sb3Dir));
    float backBoost = (lightMode == 3) ? 1.85 : 0.65;
    vec3 sb3Col = (lightMode == 1) ? vec3(backBoost) : vec3(1.08, 1.02, 0.94) * backBoost;

    vec3 col = baseSky + sb1 * sb1Col + sb2 * sb2Col + sb3 * sb3Col;

    // Negative-fill flags on lower left & right flanks to sculpt dry angular planes
    float negLeft  = smoothstep(0.60, 0.88, dot(rd, normalize(vec3(-0.92, 0.18, -0.34))));
    float negRight = smoothstep(0.62, 0.90, dot(rd, normalize(vec3( 0.92, 0.15, -0.35))));
    col *= (1.0 - 0.52 * negLeft);
    col *= (1.0 - 0.42 * negRight);

    return col;
}

// -----------------------------------------------------------------------------
// Oren-Nayar Ultra-Matte Dry Mineral BRDF
// -----------------------------------------------------------------------------
float orenNayar(vec3 N, vec3 V, vec3 L, float roughness) {
    float ndotl = max(dot(N, L), 0.0);
    float ndotv = max(dot(N, V), 0.0);
    if (ndotl <= 0.0) return 0.0;

    float s2 = roughness * roughness;
    float A = 1.0 - 0.5 * (s2 / (s2 + 0.33));
    float B = 0.45 * (s2 / (s2 + 0.09));

    vec3 vProj = V - N * ndotv;
    vec3 lProj = L - N * ndotl;
    float lenV = length(vProj);
    float lenL = length(lProj);
    float cosPhi = (lenV > 1e-4 && lenL > 1e-4) ? dot(vProj, lProj) / (lenV * lenL) : 0.0;

    float sinAlpha = sqrt(max(0.0, 1.0 - min(ndotl, ndotv) * min(ndotl, ndotv)));
    float tanBeta  = sqrt(max(0.0, 1.0 - max(ndotl, ndotv) * max(ndotl, ndotv))) / max(max(ndotl, ndotv), 0.08);

    return ndotl * (A + B * max(0.0, cosPhi) * sinAlpha * tanBeta);
}

float ggxMicroSpec(vec3 N, vec3 V, vec3 L, float rough) {
    vec3 H = normalize(V + L);
    float ndoth = max(dot(N, H), 0.0);
    float ndotl = max(dot(N, L), 0.0);
    float ndotv = max(dot(N, V), 0.001);
    float a = rough * rough;
    float a2 = a * a;
    float d = ndoth * ndoth * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * d * d + 1e-5);
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gv = ndotv / (ndotv * (1.0 - k) + k);
    float gl = ndotl / (ndotl * (1.0 - k) + k);
    float F = 0.032 + 0.968 * pow(1.0 - max(dot(H, V), 0.0), 5.0);
    return (D * gv * gl * F) / (4.0 * ndotv * ndotl + 0.001) * ndotl;
}

// -----------------------------------------------------------------------------
// ACES Filmic Tone Mapping (Zero-Bug Rule #4)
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
// Main Render
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = Hero 3/4 view, 1 = ~2.5x Macro on fracture & talus
    float orbit = uTime * 0.06;
    vec3 ta, ro;
    float fov;

    if (uCamMode == 1) {
        // ~2.5x macro close-up on primary clod fracture seam, desiccation cracks, & silt talus
        ta = vec3(-0.08, 0.19, 0.06);
        float ang = 0.42 + orbit * 0.5;
        ro = ta + vec3(sin(ang) * 0.92, 0.44, cos(ang) * 0.92);
        fov = 1.65;
    } else {
        // Hero framing of the full clay clod cluster & dusty talus apron
        ta = vec3(0.02, 0.21, 0.02);
        float ang = 0.36 + orbit;
        ro = ta + vec3(sin(ang) * 2.15, 1.02, cos(ang) * 2.15);
        fov = 1.48;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarching (conservative 0.62 step prevents valley overstep notches)
    float t = 0.0;
    float tMax = 14.0;
    bool hit = false;
    for (int i = 0; i < 160; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0006) {
            hit = true;
            break;
        }
        t += d * 0.62;
        if (t > tMax) break;
    }

    vec3 col;

    if (!hit) {
        // Studio cyclorama backdrop
        col = evalStudioEnv(rd, uLightMode) * 0.64;
    } else {
        vec3 p = ro + rd * t;
        vec3 V = -rd;

        // Zero-Bug Rule #2: exact bench vs hero separation
        HitInfo info = mapHeroDetail(p, true);
        float dHero = info.d;
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = isBench ? vec3(0.0, 1.0, 0.0) : calcNormal(p);

        // Multi-scale gritty earth & fine silt micro-normal perturbation
        if (!isBench) {
            float gScale = (info.matId > 1.5) ? 68.0 : 42.0;
            float gAmp   = (info.matId > 1.5) ? 0.14 : 0.11;
            vec3 e = vec3(0.0025, 0.0, 0.0);
            float n0 = fbm3(p * gScale * 0.45) * 0.65 + noise3(p * gScale) * 0.35;
            vec3 gGrad = vec3(
                (fbm3((p + e.xyy) * gScale * 0.45) * 0.65 + noise3((p + e.xyy) * gScale) * 0.35) - n0,
                (fbm3((p + e.yxy) * gScale * 0.45) * 0.65 + noise3((p + e.yxy) * gScale) * 0.35) - n0,
                (fbm3((p + e.yyx) * gScale * 0.45) * 0.65 + noise3((p + e.yyx) * gScale) * 0.35) - n0
            ) / e.x;
            gGrad -= N * dot(gGrad, N);
            N = normalize(N + gGrad * gAmp * 0.016);
        } else {
            // Subtle micro-grain on matte stone studio bench
            float bn = noise3(vec3(p.xz * 18.0, 0.5)) - 0.5;
            float bn2 = noise3(vec3(p.xz * 54.0, 1.3)) - 0.5;
            N = normalize(vec3(bn * 0.012 + bn2 * 0.006, 1.0, (noise3(vec3(p.xz * 18.0 + 7.1, 0.5)) - 0.5) * 0.012));
        }

        // ---------------------------------------------------------------------
        // Material Albedo & Ultra-Matte Mineral Roughness
        // ---------------------------------------------------------------------
        vec3 albedo;
        float rough;
        float specStrength;
        float dustRim = 0.0;

        if (isBench) {
            // Cooler mid-tone matte slate studio bench contrasting against warm ochre clay
            float benchTex = fbm3(vec3(p.xz * 1.8, 0.2));
            vec3 benchBase = mix(vec3(0.17, 0.185, 0.205), vec3(0.215, 0.23, 0.25), benchTex);
            if (uLightMode == 1) {
                benchBase = vec3(mix(0.18, 0.23, benchTex));
            }

            // Dusty buff clay silt fallout halo on the bench around the clods
            float distCluster = length(p.xz - vec2(0.02, 0.04));
            float dustNoise = fbm3(vec3(p.xz * 4.5, 3.1));
            float fineDust = noise3(vec3(p.xz * 36.0, 1.7));
            float fallout = smoothstep(1.35 + uOpen * 0.18, 0.42, distCluster + (dustNoise - 0.5) * 0.45);
            fallout *= (0.45 + 0.55 * fineDust);
            vec3 siltCol = (uLightMode == 1) ? vec3(0.46) : vec3(0.58, 0.46, 0.32);

            albedo = mix(benchBase, siltCol, fallout * 0.44);
            rough = mix(0.76, 0.94, fallout * 0.5);
            specStrength = mix(0.20, 0.04, fallout * 0.6);
        } else if (info.matId > 1.5) {
            // Talus apron: slightly lighter dusty buff silt powder & micro-aggregates
            float nMacro = fbm3(p * 3.4 + vec3(2.1));
            float nGrain = noise3(p * 48.0);
            float nSpeck = smoothstep(0.80, 0.96, noise3(p * 95.0));

            vec3 siltPale = vec3(0.64, 0.51, 0.36);
            vec3 siltWarm = vec3(0.52, 0.38, 0.24);
            vec3 siltDark = vec3(0.39, 0.27, 0.17);

            albedo = mix(siltWarm, siltPale, clamp(nMacro * 0.78 + nGrain * 0.32, 0.0, 1.0));
            albedo = mix(albedo, siltDark, smoothstep(0.58, 0.95, nGrain) * 0.30);
            // Tiny pale quartz/mineral silt grains
            albedo = mix(albedo, vec3(0.72, 0.62, 0.48), nSpeck * 0.18);
            // Freshly crumbled powder near open seam is slightly deeper ochre
            albedo = mix(albedo, vec3(0.44, 0.30, 0.18), info.freshFrac * 0.45);

            rough = 0.95;
            specStrength = 0.035 + nSpeck * 0.05;
            dustRim = 0.20;
        } else {
            // Desiccated sun-baked warm ochre / buff clay clods
            float macroVar  = fbm3(p * 2.8 + vec3(info.clodId * 1.9, 0.4, 1.3));
            float gritPatch = fbm3(p * 11.0 + vec3(info.clodId * 0.7, 2.3, 4.1));
            float strataCol = sin(p.y * 24.0 + noise3(p * 4.5) * 3.0) * 0.5 + 0.5;
            float microPore = noise3(p * 46.0 + vec3(3.1));
            float fineDust  = noise3(p * 90.0);

            // Rich sun-baked ochre/buff palette (never white chalk/plaster)
            vec3 buffCrust  = vec3(0.58, 0.43, 0.28);
            vec3 ochreMid   = vec3(0.47, 0.32, 0.19);
            vec3 paleDust   = vec3(0.64, 0.50, 0.35);
            // Deeper terracotta-ochre inner clay exposed along fresh fracture planes
            vec3 freshInner = vec3(0.37, 0.24, 0.13);
            vec3 crackUmber = vec3(0.17, 0.11, 0.07);

            albedo = mix(ochreMid, buffCrust, clamp(macroVar * 0.78 + strataCol * 0.22, 0.0, 1.0));
            // Earthy gritty tonal mottling
            albedo *= (0.86 + 0.26 * gritPatch);
            // Subtle sun-dried dusty lift on upward ridges
            float topDust = smoothstep(0.42, 0.92, N.y) * (0.35 + 0.65 * microPore);
            albedo = mix(albedo, paleDust, topDust * 0.24);

            // Fresh fracture interior color & coarser mineral grain
            albedo = mix(albedo, freshInner, info.freshFrac * 0.76);
            albedo *= (0.90 + 0.18 * microPore);

            // Organic desiccation crack darkening
            albedo = mix(albedo, crackUmber, info.crack * 0.68);

            // Subtle pale quartz/mica dust specks in dry mineral clay
            float mica = smoothstep(0.85, 0.98, fineDust);
            albedo = mix(albedo, vec3(0.72, 0.62, 0.49), mica * 0.10);

            rough = mix(0.93, 0.87, info.freshFrac);
            specStrength = 0.04 + mica * 0.06;
            dustRim = mix(0.16, 0.08, info.freshFrac);
        }

        // Pure neutral grayscale override for uLightMode == 1
        if (uLightMode == 1) {
            float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
            albedo = vec3(lum);
        }

        // ---------------------------------------------------------------------
        // Studio Lighting Rig (4 Light Modes)
        // ---------------------------------------------------------------------
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float shadowSoft;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio lighting
            keyDir  = normalize(vec3(-0.56, 0.70, 0.44));
            fillDir = normalize(vec3( 0.70, 0.48, 0.52));
            rimDir  = normalize(vec3( 0.15, 0.50, -0.85));
            keyCol  = vec3(1.65);
            fillCol = vec3(0.52);
            rimCol  = vec3(0.60);
            shadowSoft = 10.0;
        } else if (uLightMode == 2) {
            // Grazing raking light to accentuate polygonal planes & desiccation cracks
            keyDir  = normalize(vec3(-0.88, 0.24, 0.41));
            fillDir = normalize(vec3( 0.68, 0.58, 0.44));
            rimDir  = normalize(vec3( 0.30, 0.34, -0.89));
            keyCol  = vec3(2.10, 1.80, 1.44);
            fillCol = vec3(0.36, 0.41, 0.48);
            rimCol  = vec3(0.68, 0.64, 0.58);
            shadowSoft = 14.0;
        } else if (uLightMode == 3) {
            // Backlit studio lighting
            keyDir  = normalize(vec3( 0.12, 0.42, -0.90));
            fillDir = normalize(vec3(-0.52, 0.55,  0.65));
            rimDir  = normalize(vec3( 0.68, 0.46, -0.57));
            keyCol  = vec3(2.15, 1.94, 1.66);
            fillCol = vec3(0.54, 0.58, 0.64);
            rimCol  = vec3(0.84, 0.78, 0.68);
            shadowSoft = 9.0;
        } else {
            // Hero museum studio lighting (warm softbox key, cool skylight fill, crisp rim)
            keyDir  = normalize(vec3(-0.58, 0.68, 0.45));
            fillDir = normalize(vec3( 0.72, 0.46, 0.52));
            rimDir  = normalize(vec3( 0.18, 0.52, -0.83));
            keyCol  = vec3(1.72, 1.60, 1.42);
            fillCol = vec3(0.44, 0.50, 0.58);
            rimCol  = vec3(0.68, 0.65, 0.60);
            shadowSoft = 10.0;
        }

        float ao = calcAO(p, N);
        float shKey = calcSoftShadow(p, N, keyDir, shadowSoft);
        float shRim = calcSoftShadow(p, N, rimDir, 7.0);

        // Oren-Nayar matte diffuse + subtle micro-specular
        float diffKey  = orenNayar(N, V, keyDir, rough);
        float diffFill = orenNayar(N, V, fillDir, rough);
        float diffRim  = orenNayar(N, V, rimDir, rough);

        float specKey = ggxMicroSpec(N, V, keyDir, rough) * specStrength;
        float specRim = ggxMicroSpec(N, V, rimDir, rough) * specStrength * 0.7;

        vec3 direct = vec3(0.0);
        direct += (albedo * diffKey + vec3(specKey)) * keyCol * shKey;
        direct += (albedo * diffFill) * fillCol * (0.48 + 0.52 * ao);
        direct += (albedo * diffRim + vec3(specRim)) * rimCol * (0.28 + 0.72 * shRim);

        // Studio environment diffuse IBL + negative-fill sculpted wrap
        vec3 envN = evalStudioEnv(N, uLightMode);
        vec3 envR = evalStudioEnv(reflect(-V, N), uLightMode);
        vec3 ambient = albedo * envN * 0.64 * ao;
        ambient += envR * specStrength * 0.22 * ao;

        // Subtle warm ground-bounce from bench onto undersides of clay clods
        if (!isBench) {
            float bounceMask = clamp(-N.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.55, 0.0, p.y);
            vec3 bounceCol = (uLightMode == 1) ? vec3(0.18) : vec3(0.22, 0.17, 0.13);
            ambient += albedo * bounceCol * bounceMask * ao * 0.55;

            // Fine dusty silt rim scatter (ultra-matte powdery edge lift)
            float fresnel = pow(1.0 - max(dot(N, V), 0.0), 3.2);
            float rimLight = clamp(dot(N, keyDir) * 0.5 + 0.5, 0.0, 1.0) * (0.35 + 0.65 * shKey);
            direct += albedo * dustRim * fresnel * rimLight * keyCol * 0.18;
        }

        col = direct + ambient;

        // Gentle atmospheric distance blend into studio cyclorama at far bench horizon
        float fog = smoothstep(3.6, 11.5, t);
        vec3 bgCol = evalStudioEnv(rd, uLightMode) * 0.64;
        col = mix(col, bgCol, fog);
    }

    // Balanced studio exposure & ACES Filmic Tone Mapping (hero lum ~15-235, avg ~120-155)
    col *= 0.84;
    col = acesFilm(col);

    // Subtle studio vignette
    vec2 q = gl_FragCoord.xy / uResolution.xy;
    float vig = 0.88 + 0.12 * pow(16.0 * q.x * q.y * (1.0 - q.x) * (1.0 - q.y), 0.18);
    col *= vig;

    // sRGB Gamma
    col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
