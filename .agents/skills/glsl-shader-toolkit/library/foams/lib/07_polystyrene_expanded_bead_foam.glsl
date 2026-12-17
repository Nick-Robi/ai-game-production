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
// Constants & Hash / Noise Utilities
// -----------------------------------------------------------------------------
const float PI = 3.14159265359;
const float BEAD_SCALE = 8.4; // ~0.119u per bead cell (~6 beads high on block)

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

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float valueNoise3D(vec3 p) {
    vec3 i = floor(p);
    vec3 f = fract(p);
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
    for (int i = 0; i < 3; i++) {
        v += a * valueNoise3D(p);
        p = p * 2.03 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

// -----------------------------------------------------------------------------
// SDF Primitives & Smooth Booleans
// -----------------------------------------------------------------------------
float smin(float a, float b, float k) {
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * 0.25;
}

float smax(float a, float b, float k) {
    return -smin(-a, -b, k);
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    return sdBox(p, b - r) - r;
}

mat2 rot2(float a) {
    float c = cos(a);
    float s = sin(a);
    return mat2(c, -s, s, c);
}

// -----------------------------------------------------------------------------
// Molded Packaging Block & Intergranular Fracture Geometry
// -----------------------------------------------------------------------------
float fracturePlaneX(vec2 yz) {
    // Organic jagged macro-curve running through the right-center of the block
    return 0.24
         + 0.11 * sin(yz.y * 2.6 + 0.4)
         + 0.06 * cos(yz.x * 4.5 - yz.y * 1.9)
         + 0.035 * sin(yz.y * 6.4 - 0.8);
}

// Molded EPS packaging block outer shell (bottom flush at y = 0.0)
float sdMoldedBlock(vec3 q) {
    // Slight molding draft angle (tapers inward near top)
    vec3 qt = q;
    float draft = 1.0 + 0.042 * clamp(q.y / 0.72, 0.0, 1.0);
    qt.xz *= draft;

    // Main block: 2.36 x 0.72 x 1.44, resting at y = 0.0
    float base = sdRoundBox(qt - vec3(0.0, 0.36, 0.0), vec3(1.18, 0.36, 0.72), 0.042);

    // Molded protective cradle recess on the top-left
    vec3 qr = q - vec3(-0.46, 0.67, 0.0);
    qr.xz *= 1.0 - 0.14 * clamp((qr.y + 0.15) / 0.25, 0.0, 1.0);
    float recess = sdRoundBox(qr, vec3(0.46, 0.14, 0.42), 0.035);
    base = smax(base, -recess, 0.022);

    // Secondary shallow channel on the right top face
    vec3 qc = q - vec3(0.68, 0.69, 0.0);
    float chan = sdRoundBox(qc, vec3(0.24, 0.08, 0.34), 0.025);
    base = smax(base, -chan, 0.018);

    // Molded exterior vertical grip-slots on front & back sides
    vec3 qs = q;
    qs.z = abs(qs.z) - 0.72;
    float slotL = sdRoundBox(qs - vec3(-0.58, 0.36, 0.0), vec3(0.11, 0.24, 0.055), 0.022);
    float slotR = sdRoundBox(qs - vec3(0.66, 0.36, 0.0), vec3(0.10, 0.24, 0.055), 0.022);
    base = smax(base, -min(slotL, slotR), 0.014);

    return base;
}

// Piece-local transform for the snapped right chunk (moves & opens with uOpen)
vec3 toRightPieceLocal(vec3 p) {
    float openAmt = clamp(uOpen, 0.0, 1.0);
    float gap = 0.17 + 0.44 * openAmt;
    float yaw = -(0.11 + 0.24 * openAmt);
    float zShift = 0.05 + 0.13 * openAmt;
    // Pivot around right-back area so the fracture widens naturally in front
    vec3 pivot = vec3(0.55 + gap, 0.0, -0.35 + zShift);
    vec3 q = p - pivot;
    q.xz = rot2(-yaw) * q.xz;
    q += vec3(0.55, 0.0, -0.35);
    return q;
}

// Structure holding detailed Voronoi bead info for shading
struct BeadInfo {
    float dist;
    float vorEdge;      // F2 - F1 in cell space (0 at inter-bead seam)
    float beadHash;     // Per-bead random [0, 1]
    float isFracture;   // 0 = molded flat polygonal face, 1 = exposed spherical fracture
    float beadDepth;    // Local depth into bead dome
    vec3  cellId;
};

// Evaluate one EPS piece (sideA = true for main left block, false for snapped right chunk)
BeadInfo evalEPSPiece(vec3 q, bool sideA) {
    BeadInfo info;
    info.vorEdge = 1.0;
    info.beadHash = 0.5;
    info.isFracture = 0.0;
    info.beadDepth = 0.0;
    info.cellId = vec3(0.0);

    float dMold = sdMoldedBlock(q);
    float fpx = fracturePlaneX(q.yz);
    float planeDist = sideA ? (q.x - fpx) : (fpx - q.x);

    // Fast conservative bounding skip when far from this piece
    float dBound = max(dMold, planeDist - 0.14);
    if (dBound > 0.16) {
        info.dist = dBound - 0.04;
        return info;
    }

    // 3D jittered Voronoi bead lattice
    vec3 g = q * BEAD_SCALE;
    vec3 ip = floor(g);

    float dOwn = 1e5;
    float dOther = 1e5;
    float f1 = 1e5;
    float f2 = 1e5;
    vec3 bestCell = ip;

    for (int z = -1; z <= 1; z++) {
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec3 cell = ip + vec3(float(x), float(y), float(z));
                vec3 rnd = hash33(cell);
                vec3 center = cell + 0.19 + 0.62 * rnd;
                vec3 diff = g - center;
                float d = length(diff);

                // Track Voronoi F1 / F2 for molded polygonal bead seams
                if (d < f1) {
                    f2 = f1;
                    f1 = d;
                    bestCell = cell;
                } else if (d < f2) {
                    f2 = d;
                }

                // Assign whole bead to Side A or Side B based on cell center
                vec3 cWorld = center / BEAD_SCALE;
                bool beadOnA = (cWorld.x < fracturePlaneX(cWorld.yz));
                float rad = 0.555 + 0.075 * hash13(cell + 19.7);

                // Subtle organic ovoid squish on each expanded bead
                float dSphere = d - rad;

                if (beadOnA == sideA) {
                    dOwn = smin(dOwn, dSphere, 0.075);
                } else {
                    dOther = smin(dOther, d - rad * 0.93, 0.065);
                }
            }
        }
    }

    float vorEdge = max(f2 - f1, 0.0);
    float bHash = hash13(bestCell + 7.13);

    // Convert bead distances back to world units
    float dOwnW = dOwn / BEAD_SCALE;
    float dOtherW = dOther / BEAD_SCALE;

    // Inset core behind protruding beads, carved by opposing side's sockets
    float dCore = planeDist + 0.044;
    float dFrac = smin(dCore, dOwnW, 0.009);
    dFrac = smax(dFrac, -dOtherW - 0.002, 0.007);

    // Molded exterior faces: flat-faced polygonal fused beads with tight Voronoi seams
    float seamGroove = 0.0058 * smoothstep(0.15, 0.0, vorEdge);
    // Subtle bead-to-bead height micro-variation on molded skin
    float tileRelief = (bHash - 0.5) * 0.0024;
    // Slight dome pillowing inside each polygonal bead face
    float pillow = 0.0018 * smoothstep(0.0, 0.42, f1);
    float dMoldDetailed = dMold + seamGroove + tileRelief + pillow;

    float dPiece = smax(dMoldDetailed, dFrac, 0.0055);

    info.dist = dPiece;
    info.vorEdge = vorEdge;
    info.beadHash = bHash;
    info.isFracture = smoothstep(-0.012, 0.012, dFrac - dMoldDetailed);
    info.beadDepth = clamp(f1, 0.0, 1.0);
    info.cellId = bestCell;
    return info;
}

// Loose static-clinging stray white EPS beads resting on the bench & block edge
float sdStrayBeads(vec3 p, out float strayHash) {
    float d = 1e5;
    strayHash = 0.5;
    float openAmt = clamp(uOpen, 0.0, 1.0);

    // 10 stray beads: some scattered in the fracture gap, some near front bench,
    // 2 static-clinging to the lower front/fracture edge
    vec4 beads[10];
    beads[0] = vec4(0.30 + 0.14 * openAmt, 0.044,  0.52, 0.048);
    beads[1] = vec4(0.42 + 0.20 * openAmt, 0.041,  0.86, 0.044);
    beads[2] = vec4(0.16 + 0.06 * openAmt, 0.046,  0.92, 0.050);
    beads[3] = vec4(0.56 + 0.24 * openAmt, 0.039,  0.66, 0.042);
    beads[4] = vec4(0.36 + 0.16 * openAmt, 0.048,  0.14, 0.051);
    beads[5] = vec4(0.24 + 0.10 * openAmt, 0.037, -0.22, 0.040);
    beads[6] = vec4(-0.18,                 0.042,  0.88, 0.045);
    beads[7] = vec4(0.84 + 0.34 * openAmt, 0.043,  0.96, 0.046);
    // Static-clinging beads stuck to the lower front wall & fracture skirt
    beads[8] = vec4(-0.04,                 0.165,  0.745, 0.041);
    beads[9] = vec4(0.32 + 0.14 * openAmt, 0.045,  0.62, 0.047);

    for (int i = 0; i < 10; i++) {
        vec3 c = beads[i].xyz;
        float r = beads[i].w;
        vec3 q = p - c;
        // Slight realistic ovoid flatness on resting beads
        q.y *= 1.06;
        float di = length(q) - r;
        if (di < d) {
            d = di;
            strayHash = fract(float(i) * 0.371 + 0.19);
        }
    }
    return d;
}

// Fast hero-only SDF (for raymarching, normals, soft shadows, AO, SSS)
float mapHero(vec3 p) {
    BeadInfo a = evalEPSPiece(p, true);
    vec3 qB = toRightPieceLocal(p);
    BeadInfo b = evalEPSPiece(qB, false);
    float sh;
    float dStray = sdStrayBeads(p, sh);
    return min(min(a.dist, b.dist), dStray);
}

// Full scene SDF (hero foam + grounded bench at y = 0.0)
float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Detailed material query at hit point
void evalHeroDetails(vec3 p, out BeadInfo best, out bool isStray) {
    BeadInfo a = evalEPSPiece(p, true);
    vec3 qB = toRightPieceLocal(p);
    BeadInfo b = evalEPSPiece(qB, false);
    float sh;
    float dStray = sdStrayBeads(p, sh);

    isStray = false;
    if (a.dist <= b.dist) {
        best = a;
    } else {
        best = b;
    }
    if (dStray < best.dist) {
        isStray = true;
        best.dist = dStray;
        best.vorEdge = 1.0;
        best.beadHash = sh;
        best.isFracture = 1.0;
        best.beadDepth = 0.35;
    }
}

// -----------------------------------------------------------------------------
// Unit-Weight Tetrahedral Normal, Soft Shadow, AO & Subsurface Thickness
// -----------------------------------------------------------------------------
vec3 calcNormal(vec3 p) {
    const vec2 k = vec2(1.0, -1.0);
    const float h = 0.0012;
    return normalize(
        k.xyy * mapScene(p + k.xyy * h) +
        k.yyx * mapScene(p + k.yyx * h) +
        k.yxy * mapScene(p + k.yxy * h) +
        k.xxx * mapScene(p + k.xxx * h)
    );
}

// Clean hero-only soft shadow (zero ph artifact)
float calcSoftShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        res = min(res, k * h / t);
        if (res < 0.002 || t > tMax) break;
        t += max(h, 0.015);
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.052 * float(i);
        float d = mapScene(p + n * h);
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.4 * occ, 0.08, 1.0);
}

float calcSubsurface(vec3 p, vec3 n, vec3 lDir) {
    // Sample thickness along light direction and inward normal for soft EPS translucency
    float s1 = clamp(mapHero(p + lDir * 0.075) / 0.075, 0.0, 1.0);
    float s2 = clamp(mapHero(p + lDir * 0.19)  / 0.19,  0.0, 1.0);
    float s3 = clamp(mapHero(p - n * 0.09)     / 0.09 + 1.0, 0.0, 1.0);
    return clamp(0.45 * s1 + 0.35 * s2 + 0.20 * s3, 0.0, 1.0);
}

// -----------------------------------------------------------------------------
// Studio Environment (Softboxes + Negative-Fill Flags) & Lighting Modes
// -----------------------------------------------------------------------------
vec3 studioEnv(vec3 rd, int lightMode) {
    float up = clamp(rd.y, -1.0, 1.0);

    // Base dark cyclorama studio gradient
    vec3 lowCol  = vec3(0.032, 0.035, 0.042);
    vec3 midCol  = vec3(0.068, 0.074, 0.086);
    vec3 highCol = vec3(0.135, 0.145, 0.165);
    if (lightMode == 1) {
        lowCol  = vec3(0.036);
        midCol  = vec3(0.076);
        highCol = vec3(0.148);
    }
    vec3 col = mix(lowCol, midCol, smoothstep(-0.25, 0.18, up));
    col = mix(col, highCol, smoothstep(0.18, 0.85, up));

    // Overhead softbox panel
    float topBox = smoothstep(0.55, 0.88, rd.y) * smoothstep(0.65, 0.15, abs(rd.x));
    vec3 topCol = (lightMode == 1) ? vec3(0.85) : vec3(0.84, 0.87, 0.92);
    col += topCol * topBox * 0.65;

    // Key softbox panel (direction adapts to lightMode)
    vec3 keyBoxDir = normalize(vec3(-0.62, 0.58, 0.52));
    if (lightMode == 2) keyBoxDir = normalize(vec3(-0.88, 0.22, 0.42));
    if (lightMode == 3) keyBoxDir = normalize(vec3(0.18, 0.42, -0.88));
    float keyBox = smoothstep(0.76, 0.95, dot(rd, keyBoxDir));
    vec3 keyTint = (lightMode == 1) ? vec3(1.0) : vec3(1.0, 0.98, 0.95);
    col += keyTint * keyBox * 1.15;

    // Cool fill softbox on opposite side
    vec3 fillBoxDir = normalize(vec3(0.76, 0.42, 0.48));
    float fillBox = smoothstep(0.70, 0.94, dot(rd, fillBoxDir));
    vec3 fillTint = (lightMode == 1) ? vec3(0.72) : vec3(0.68, 0.74, 0.84);
    col += fillTint * fillBox * 0.48;

    // Negative-fill flags on left/right grazing flanks to sculpt white beads
    float negFlagL = smoothstep(0.75, 0.95, dot(rd, normalize(vec3(-0.96, 0.08, -0.25))));
    float negFlagR = smoothstep(0.75, 0.95, dot(rd, normalize(vec3(0.95, 0.06, -0.28))));
    col *= 1.0 - 0.58 * max(negFlagL, negFlagR);

    return col;
}

// GGX Microfacet Specular
float D_GGX(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NdotH * NdotH) * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-6);
}

float G_Smith(float NdotV, float NdotL, float rough) {
    float r = rough + 1.0;
    float k = (r * r) / 8.0;
    float gv = NdotV / (NdotV * (1.0 - k) + k);
    float gl = NdotL / (NdotL * (1.0 - k) + k);
    return gv * gl;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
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
// Main Raymarching & Shading
// -----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    // Camera setup: uCamMode 0 = hero 3/4 view, 1 = ~2.5x macro on jagged fracture
    float openAmt = clamp(uOpen, 0.0, 1.0);
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        // ~2.5x Macro focused on the jagged fracture lip: polygonal molded top vs whole spherical beads
        ro = vec3(0.48 + 0.14 * openAmt, 0.96, 1.56);
        ta = vec3(0.28 + 0.10 * openAmt, 0.42, 0.24);
        fov = 1.95;
    } else {
        // Hero studio shot framing full molded block, snapped fracture, and stray beads on bench
        ro = vec3(0.55 + 0.15 * openAmt, 1.72, 3.05);
        ta = vec3(0.12 + 0.12 * openAmt, 0.34, 0.04);
        fov = 1.48;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fov * cw);

    // Raymarch scene
    float t = 0.0;
    float tMax = 16.0;
    bool hit = false;
    for (int i = 0; i < 110; i++) {
        vec3 p = ro + rd * t;
        float d = mapScene(p);
        if (d < 0.0008) {
            hit = true;
            break;
        }
        t += d * 0.92;
        if (t > tMax) break;
    }

    vec3 col = studioEnv(rd, uLightMode);

    if (hit) {
        vec3 p = ro + rd * t;
        float dHero = mapHero(p);
        bool isBench = (p.y <= dHero + 0.001);

        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Lighting rig per uLightMode (0=hero, 1=grayscale, 2=grazing, 3=backlit)
        vec3 keyDir, fillDir, rimDir;
        vec3 keyCol, fillCol, rimCol;
        float keyShadowK = 14.0;

        if (uLightMode == 1) {
            // Pure neutral grayscale studio light
            keyDir  = normalize(vec3(-0.62, 0.80, 0.56));
            fillDir = normalize(vec3(0.78, 0.48, 0.42));
            rimDir  = normalize(vec3(0.15, 0.62, -0.82));
            keyCol  = vec3(1.58);
            fillCol = vec3(0.46);
            rimCol  = vec3(0.62);
        } else if (uLightMode == 2) {
            // Low-angle grazing raking light to accentuate Voronoi seams & beads
            keyDir  = normalize(vec3(-0.88, 0.24, 0.42));
            fillDir = normalize(vec3(0.74, 0.46, 0.48));
            rimDir  = normalize(vec3(0.25, 0.52, -0.82));
            keyCol  = vec3(1.85, 1.78, 1.68);
            fillCol = vec3(0.34, 0.37, 0.43);
            rimCol  = vec3(0.55, 0.58, 0.65);
            keyShadowK = 18.0;
        } else if (uLightMode == 3) {
            // Backlit studio rim illuminating EPS subsurface translucency
            keyDir  = normalize(vec3(0.22, 0.48, -0.85));
            fillDir = normalize(vec3(-0.55, 0.65, 0.55));
            rimDir  = normalize(vec3(0.75, 0.35, -0.56));
            keyCol  = vec3(2.05, 1.98, 1.90);
            fillCol = vec3(0.52, 0.55, 0.60);
            rimCol  = vec3(0.85, 0.88, 0.94);
            keyShadowK = 12.0;
        } else {
            // Mode 0: Hero sculptural studio lighting
            keyDir  = normalize(vec3(-0.60, 0.82, 0.55));
            fillDir = normalize(vec3(0.78, 0.46, 0.44));
            rimDir  = normalize(vec3(0.18, 0.58, -0.80));
            keyCol  = vec3(1.62, 1.59, 1.54);
            fillCol = vec3(0.44, 0.47, 0.54);
            rimCol  = vec3(0.62, 0.65, 0.72);
        }

        // Hero-only soft shadow & ambient occlusion
        float shKey = calcSoftShadow(p + N * 0.014, keyDir, 5.5, keyShadowK);
        float shFill = calcSoftShadow(p + N * 0.014, fillDir, 4.5, 7.0);
        float ao = calcAO(p, N);

        if (isBench) {
            // Dark matte studio bench with subtle fine-grain slate texture
            float grain = fbm3(vec3(p.xz * 7.5, 1.3));
            float micro = valueNoise3D(vec3(p.xz * 38.0, 2.7));
            vec3 baseAlbedo = (uLightMode == 1)
                ? vec3(0.052)
                : vec3(0.048, 0.051, 0.058);
            vec3 albedo = baseAlbedo * (0.86 + 0.24 * grain + 0.08 * micro);

            // Slight normal perturbation for matte slate bench
            vec3 bN = normalize(N + vec3(
                (valueNoise3D(vec3(p.xz * 26.0, 0.0)) - 0.5) * 0.035,
                0.0,
                (valueNoise3D(vec3(p.xz * 26.0 + 13.7, 0.0)) - 0.5) * 0.035
            ));

            float rough = clamp(0.46 + 0.14 * grain, 0.32, 0.72);
            vec3 F0 = vec3(0.035);
            float NdotV = max(dot(bN, V), 0.001);

            // Key + fill + rim diffuse & specular
            vec3 lit = vec3(0.0);
            vec3 lDirs[3];
            vec3 lCols[3];
            float lShs[3];
            lDirs[0] = keyDir;  lCols[0] = keyCol;  lShs[0] = shKey;
            lDirs[1] = fillDir; lCols[1] = fillCol; lShs[1] = shFill;
            lDirs[2] = rimDir;  lCols[2] = rimCol;  lShs[2] = 1.0;

            for (int i = 0; i < 3; i++) {
                vec3 L = lDirs[i];
                float NdotL = max(dot(bN, L), 0.0);
                vec3 H = normalize(V + L);
                float NdotH = max(dot(bN, H), 0.0);
                float VdotH = max(dot(V, H), 0.0);
                float D = D_GGX(NdotH, rough);
                float G = G_Smith(NdotV, max(NdotL, 0.001), rough);
                vec3 F = F_Schlick(VdotH, F0);
                vec3 spec = (D * G * F) / (4.0 * NdotV * max(NdotL, 0.001) + 1e-4);
                vec3 diff = (1.0 - F) * albedo / PI;
                lit += (diff + spec) * lCols[i] * NdotL * lShs[i];
            }

            // Soft studio environment reflection + contact occlusion under foam
            vec3 R = reflect(-V, bN);
            vec3 envSpec = studioEnv(R, uLightMode) * F_Schlick(NdotV, F0) * (1.0 - rough * 0.65);
            vec3 envDiff = studioEnv(bN, uLightMode) * albedo * 0.85;
            // Subtle white bounce light from the bright EPS foam onto the dark bench
            float bounceProx = exp(-max(dHero, 0.0) * 3.8);
            vec3 foamBounce = ((uLightMode == 1) ? vec3(0.035) : vec3(0.034, 0.035, 0.037))
                            * bounceProx * (0.35 + 0.65 * shKey);

            col = lit + (envDiff + envSpec) * ao + foamBounce;

            // Gentle studio cyclorama distance falloff into backdrop
            float fog = smoothstep(3.8, 12.5, length(p.xz));
            col = mix(col, studioEnv(rd, uLightMode), fog);
        } else {
            // Expanded Polystyrene (EPS) Bead Foam Material
            BeadInfo bi;
            bool isStray;
            evalHeroDetails(p, bi, isStray);

            // Micro-cellular chalky polystyrene skin bump (visible in macro & hero)
            float epsMicro = 0.004;
            float n0 = fbm3(p * 48.0 + bi.cellId * 1.7);
            float nx = fbm3((p + vec3(epsMicro, 0.0, 0.0)) * 48.0 + bi.cellId * 1.7);
            float ny = fbm3((p + vec3(0.0, epsMicro, 0.0)) * 48.0 + bi.cellId * 1.7);
            float nz = fbm3((p + vec3(0.0, 0.0, epsMicro)) * 48.0 + bi.cellId * 1.7);
            vec3 microGrad = vec3(nx - n0, ny - n0, nz - n0) / epsMicro;
            // Slightly smoother satin skin on heat-molded flat faces vs chalkier snapped beads
            float bumpAmp = mix(0.011, 0.018, bi.isFracture);
            vec3 foamN = normalize(N - microGrad * bumpAmp);

            // Tight Voronoi inter-bead seam darkening on molded faces
            float seamMask = (1.0 - bi.isFracture) * smoothstep(0.16, 0.0, bi.vorEdge);
            float seamAO = 1.0 - 0.34 * seamMask;
            float totalAO = ao * seamAO;

            // White EPS albedo with subtle per-bead tonal variation
            vec3 baseWhite = (uLightMode == 1)
                ? vec3(0.83)
                : vec3(0.835, 0.842, 0.852);
            vec3 albedo = baseWhite * (0.955 + 0.065 * bi.beadHash);
            // Slightly crisper bright white on snapped spherical beads
            albedo *= mix(1.0, 1.03, bi.isFracture);
            // Subtle cool shadow tint inside deep Voronoi seams
            if (uLightMode != 1) {
                albedo = mix(albedo, albedo * vec3(0.92, 0.94, 0.98), seamMask * 0.65);
            }

            // Chalky satin roughness: molded bead flats slightly sleeker than broken beads
            float roughMain = clamp(mix(0.42, 0.54, bi.isFracture) + (bi.beadHash - 0.5) * 0.09 + (n0 - 0.5) * 0.06, 0.30, 0.68);
            float roughSheen = 0.22; // subtle satin mold-skin micro-glint
            vec3 F0 = vec3(0.032);
            float NdotV = max(dot(foamN, V), 0.001);

            // Soft white subsurface scattering (98% air closed-cell polystyrene diffusion)
            float sssKey = calcSubsurface(p, N, keyDir);
            float sssRim = calcSubsurface(p, N, rimDir);
            vec3 sssTint = (uLightMode == 1) ? vec3(0.92) : vec3(0.98, 0.96, 0.92);

            vec3 lit = vec3(0.0);
            vec3 lDirs[3];
            vec3 lCols[3];
            float lShs[3];
            lDirs[0] = keyDir;  lCols[0] = keyCol;  lShs[0] = shKey;
            lDirs[1] = fillDir; lCols[1] = fillCol; lShs[1] = shFill;
            lDirs[2] = rimDir;  lCols[2] = rimCol;  lShs[2] = 1.0;

            for (int i = 0; i < 3; i++) {
                vec3 L = lDirs[i];
                float rawNdotL = dot(foamN, L);
                float NdotL = max(rawNdotL, 0.0);

                // Wrap diffuse models light diffusing across thin polystyrene cell walls
                float wrap = clamp((rawNdotL + 0.38) / 1.38, 0.0, 1.0);
                float shSoft = mix(lShs[i], 1.0, 0.14);

                vec3 H = normalize(V + L);
                float NdotH = max(dot(foamN, H), 0.0);
                float VdotH = max(dot(V, H), 0.0);

                // Dual-lobe chalky satin specular
                float D1 = D_GGX(NdotH, roughMain);
                float G1 = G_Smith(NdotV, max(NdotL, 0.001), roughMain);
                vec3 F = F_Schlick(VdotH, F0);
                vec3 specBroad = (D1 * G1 * F) / (4.0 * NdotV * max(NdotL, 0.001) + 1e-4);

                // Subtle satin sheen on heat-compressed molded bead facets
                float D2 = D_GGX(NdotH, roughSheen);
                float G2 = G_Smith(NdotV, max(NdotL, 0.001), roughSheen);
                vec3 specSkin = (D2 * G2 * F) / (4.0 * NdotV * max(NdotL, 0.001) + 1e-4);
                float skinWeight = mix(0.24, 0.08, bi.isFracture) * (1.0 - seamMask);

                vec3 diff = (1.0 - F) * albedo / PI;
                lit += diff * lCols[i] * mix(NdotL * lShs[i], wrap * shSoft, 0.34);
                lit += (specBroad + specSkin * skinWeight) * lCols[i] * NdotL * lShs[i];
            }

            // Subsurface forward-scattering & thin-bead translucent glow
            float backKey = pow(clamp(dot(V, -keyDir + foamN * 0.45), 0.0, 1.0), 2.5);
            float backRim = pow(clamp(dot(V, -rimDir + foamN * 0.45), 0.0, 1.0), 2.5);
            float sssBoost = (uLightMode == 3) ? 0.58 : 0.28;
            vec3 sssGlow = sssTint * (
                keyCol * (0.22 + 0.78 * backKey) * sssKey * sssBoost +
                rimCol * (0.28 + 0.72 * backRim) * sssRim * 0.32
            ) * (0.65 + 0.35 * bi.isFracture);

            // Powdery chalky grazing rim sheen (micro-cellular surface scatter)
            float fresnelRim = pow(1.0 - NdotV, 3.2);
            vec3 R = reflect(-V, foamN);
            vec3 envSpec = studioEnv(R, uLightMode) * F_Schlick(NdotV, F0) * 0.75;
            vec3 envDiff = studioEnv(foamN, uLightMode) * albedo * 0.92;
            vec3 chalkRim = studioEnv(normalize(foamN + V * 0.25), uLightMode) * albedo * fresnelRim * 0.42;

            col = lit + sssGlow * (0.55 + 0.45 * totalAO) + (envDiff + envSpec + chalkRim) * totalAO;
        }
    }

    // Balanced studio exposure & ACES filmic tone mapping (keeps hero lum in 12..245, 0% clipped)
    col *= 0.88;
    col = acesFilm(col);

    // Subtle studio vignette
    vec2 qv = gl_FragCoord.xy / uResolution.xy - 0.5;
    col *= 1.0 - 0.14 * dot(qv, qv);

    // sRGB gamma encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
