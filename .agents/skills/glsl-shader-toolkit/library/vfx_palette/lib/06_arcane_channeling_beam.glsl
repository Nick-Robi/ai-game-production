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
// UNIFIED ARCANE PALETTE (LOCKED)
// ============================================================================
const vec3 COL_OBSIDIAN  = vec3(0.03, 0.05, 0.12);
const vec3 COL_COBALT    = vec3(0.08, 0.32, 0.98);
const vec3 COL_CYAN      = vec3(0.10, 0.85, 1.00);
const vec3 COL_GOLD      = vec3(1.00, 0.68, 0.18);
const vec3 COL_WHITEGOLD = vec3(1.00, 0.96, 0.86);

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

// Scene layout constants
const float BEAM_Y    = 0.62;
const float EMITTER_X = -1.85;
const float RING1_X   = -0.15;
const float RING2_X   = 1.25;
const float RING1_R   = 0.54;
const float RING2_R   = 0.46;

// Material IDs
const float MAT_FLOOR   = 1.0;
const float MAT_GOLD    = 2.0;
const float MAT_OBSID_M = 3.0;
const float MAT_CORE_G  = 4.0;

// ============================================================================
// UTILITY & NOISE
// ============================================================================
mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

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

vec3 hash33(vec3 p3) {
    p3 = fract(p3 * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yxz + 33.33);
    return fract((p3.xxy + p3.yxx) * p3.zyx);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 m = mat2(0.8, 0.6, -0.6, 0.8);
    for (int i = 0; i < 4; i++) {
        v += a * vnoise2(p);
        p = m * p * 2.03 + vec2(13.7, 7.1);
        a *= 0.5;
    }
    return v;
}

float sdTorusX(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.yz) - t.x, p.x);
    return length(q) - t.y;
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdCapsuleX(vec3 p, float x0, float x1, float r) {
    p.x -= clamp(p.x, x0, x1);
    return length(p) - r;
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// ============================================================================
// FLOOR TILE FIELD
// ============================================================================
struct TileInfo {
    float groove;     // 0 in deep groove, 1 on flat tile
    float height;     // micro-height for bump/SDF
    float wetness;    // 0..1 puddle wetness
    float tileId;     // random per tile
    vec2  localUV;    // -0.5..0.5 inside tile
};

TileInfo evalFloorTile(vec2 xz) {
    TileInfo ti;
    vec2 p = rot2(0.32) * xz * 0.78;
    vec2 id = floor(p);
    vec2 f  = fract(p) - 0.5;
    ti.localUV = f;
    ti.tileId = hash12(id);

    // Beveled mortar groove
    vec2 dEdge = 0.5 - abs(f);
    float edgeDist = min(dEdge.x, dEdge.y);
    ti.groove = smoothstep(0.012, 0.042, edgeDist);

    // Subtle stone micro-variation + per-tile slight tilt
    float n1 = fbm2(p * 3.8 + ti.tileId * 11.3);
    float n2 = vnoise2(p * 18.0 + ti.tileId * 5.7);
    float tilt = dot(f, vec2(ti.tileId - 0.5, fract(ti.tileId * 7.3) - 0.5)) * 0.015;
    ti.height = ti.groove * (0.018 + 0.008 * n1 + 0.0025 * n2 + tilt);

    // Wet puddles pooled across obsidian tiles
    float puddleNoise = fbm2(xz * 0.52 + vec2(2.3, -1.7));
    float fineWet = vnoise2(xz * 2.8);
    ti.wetness = clamp(smoothstep(0.34, 0.66, puddleNoise * 0.85 + fineWet * 0.25), 0.18, 0.96);
    ti.wetness *= mix(0.35, 1.0, ti.groove);
    return ti;
}

// ============================================================================
// PROCEDURAL ARCANE RUNES (RING + FLOOR CORRIDOR)
// ============================================================================
float sdSegment2D(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-5), 0.0, 1.0);
    return length(pa - ba * h);
}

// Crisp geometric arcane glyph inside [-1, 1]^2 cell
float arcaneGlyph(vec2 uv, float seed) {
    float g = 1e5;
    int idx = int(floor(fract(seed) * 6.0));
    if (idx == 0) {
        // 4-point arcane star
        vec2 a = abs(uv);
        g = min(sdSegment2D(a, vec2(0.0, 0.58), vec2(0.18, 0.18)),
                sdSegment2D(a, vec2(0.58, 0.0), vec2(0.18, 0.18)));
    } else if (idx == 1) {
        // Diamond + vertical axis
        vec2 a = abs(uv);
        g = sdSegment2D(a, vec2(0.0, 0.55), vec2(0.42, 0.0));
        g = min(g, sdSegment2D(uv, vec2(0.0, -0.62), vec2(0.0, 0.62)));
    } else if (idx == 2) {
        // Double chevron sigil
        vec2 a = vec2(abs(uv.x), uv.y);
        g = sdSegment2D(a, vec2(0.0, 0.52), vec2(0.45, -0.05));
        g = min(g, sdSegment2D(a, vec2(0.0, 0.05), vec2(0.42, -0.52)));
    } else if (idx == 3) {
        // Arcane H-rune / gate
        vec2 a = vec2(abs(uv.x), uv.y);
        g = sdSegment2D(a, vec2(0.32, -0.52), vec2(0.32, 0.52));
        g = min(g, sdSegment2D(uv, vec2(-0.34, 0.08), vec2(0.34, -0.08)));
        g = min(g, sdSegment2D(uv, vec2(-0.38, 0.50), vec2(0.38, 0.50)));
    } else if (idx == 4) {
        // Circle + cross
        g = abs(length(uv) - 0.36);
        g = min(g, sdSegment2D(uv, vec2(-0.48, 0.0), vec2(0.48, 0.0)));
        g = min(g, sdSegment2D(uv, vec2(0.0, -0.52), vec2(0.0, 0.52)));
    } else {
        // Crescent + inner dot
        g = abs(length(uv - vec2(-0.08, 0.0)) - 0.38);
        g = max(g, -(length(uv - vec2(0.16, 0.0)) - 0.32));
        g = min(g, length(uv - vec2(0.20, 0.0)) - 0.08);
    }
    return g;
}

// ============================================================================
// 3D SCENE SDF (EMITTER, CONTAINMENT RINGS, FLOOR)
// ============================================================================
vec2 opU(vec2 a, vec2 b) {
    return (a.x < b.x) ? a : b;
}

float sdEmitterHousing(vec3 p, float openAmt) {
    vec3 q = p - vec3(EMITTER_X, BEAM_Y, 0.0);
    // Main sculpted focus collar
    float collar = sdTorusX(q - vec3(0.14, 0.0, 0.0), vec2(0.18 + 0.04 * openAmt, 0.036));
    float backRing = sdTorusX(q - vec3(-0.04, 0.0, 0.0), vec2(0.13, 0.032));
    float d = smin(collar, backRing, 0.04);

    // Ornate curved focus prongs (top & bottom crescent guard inspired by ref)
    vec3 qp = q;
    qp.y = abs(qp.y);
    vec3 prongP = qp - vec3(0.08, 0.25 + 0.04 * openAmt, 0.0);
    prongP.xy = rot2(-0.45) * prongP.xy;
    float prong = sdBox(prongP, vec3(0.09, 0.022, 0.028)) - 0.012;
    d = smin(d, prong, 0.03);

    // Swept rear focus tail arc on the left
    vec3 tailP = q - vec3(-0.36, 0.08, 0.0);
    float tailArc = abs(length(tailP.xy - vec2(0.0, 0.36)) - 0.42) - 0.035;
    tailArc = max(tailArc, abs(tailP.z) - 0.022);
    tailArc = max(tailArc, tailP.x - 0.26);
    tailArc = max(tailArc, -tailP.x - 0.44);
    tailArc = max(tailArc, tailP.y - 0.24);
    d = min(d, tailArc);

    return d;
}

float sdContainmentRingFrame(vec3 p, float ringX, float ringR, float rotAngle) {
    vec3 q = p - vec3(ringX, BEAM_Y, 0.0);
    q.yz = rot2(rotAngle) * q.yz;

    // Outer & inner chamfered metallic gold rims
    float outerRim = sdTorusX(q, vec2(ringR, 0.016));
    float innerRim = sdTorusX(q, vec2(ringR * 0.78, 0.010));
    float d = min(outerRim, innerRim);

    // 4 ornate cardinal node mounts around the outer rim
    float ang = atan(q.z, q.y);
    float sector = TAU / 4.0;
    float aMod = mod(ang + sector * 0.5, sector) - sector * 0.5;
    float rad = length(q.yz);
    vec3 qNode = vec3(q.x, rad - ringR * 0.89, aMod * ringR * 0.89);
    float node = sdBox(qNode, vec3(0.018, 0.055, 0.016)) - 0.006;
    d = min(d, node);

    return d;
}

vec2 mapScene(vec3 p, float loopAngle, float openAmt) {
    // Floor plane with tile relief
    TileInfo ti = evalFloorTile(p.xz);
    float dFloor = p.y - ti.height;
    vec2 res = vec2(dFloor, MAT_FLOOR);

    // Emitter ornate gold housing
    float dEmit = sdEmitterHousing(p, openAmt);
    res = opU(res, vec2(dEmit, MAT_GOLD));

    // Emitter dark obsidian inner mount
    vec3 qe = p - vec3(EMITTER_X + 0.02, BEAM_Y, 0.0);
    float dMount = sdTorusX(qe, vec2(0.11, 0.024));
    res = opU(res, vec2(dMount, MAT_OBSID_M));

    // Two rotating containment rings
    float rScale = 1.0 + 0.14 * openAmt;
    float dRing1 = sdContainmentRingFrame(p, RING1_X, RING1_R * rScale, loopAngle);
    float dRing2 = sdContainmentRingFrame(p, RING2_X, RING2_R * rScale, -loopAngle);
    res = opU(res, vec2(min(dRing1, dRing2), MAT_GOLD));

    // In neutral clay inspection mode (uLightMode == 1), give the beam core a subtle physical form
    if (uLightMode == 1) {
        float beamR = 0.055 + 0.045 * openAmt;
        float dBeam = sdCapsuleX(p - vec3(0.0, BEAM_Y, 0.0), EMITTER_X + 0.05, 4.5, beamR);
        res = opU(res, vec2(dBeam, MAT_CORE_G));
    }

    return res;
}

// Unit-weight tetrahedron normal
vec3 calcNormal(vec3 p, float loopAngle, float openAmt) {
    const float h = 0.0018;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * h, loopAngle, openAmt).x +
        k.yyx * mapScene(p + k.yyx * h, loopAngle, openAmt).x +
        k.yxy * mapScene(p + k.yxy * h, loopAngle, openAmt).x +
        k.xxx * mapScene(p + k.xxx * h, loopAngle, openAmt).x
    );
}

// Fast soft shadow for floor & ring grounding
float calcSoftShadow(vec3 ro, vec3 rd, float tMin, float tMax, float loopAngle, float openAmt) {
    float res = 1.0;
    float t = tMin;
    for (int i = 0; i < 20; i++) {
        float h = mapScene(ro + rd * t, loopAngle, openAmt).x;
        res = min(res, 10.0 * h / max(t, 1e-4));
        t += clamp(h, 0.03, 0.25);
        if (res < 0.01 || t > tMax) break;
    }
    return clamp(res, 0.15, 1.0);
}

// ============================================================================
// ANALYTICAL CONTAINMENT RING HOLOGRAMS
// ============================================================================
vec3 evalRuneRingPlane(vec3 ro, vec3 rd, float tMax, float ringX, float ringR, float rotAngle, float openAmt) {
    if (abs(rd.x) < 1e-4) return vec3(0.0);
    float t = (ringX - ro.x) / rd.x;
    if (t <= 0.02 || t >= tMax) return vec3(0.0);

    vec3 p = ro + rd * t;
    vec2 q = p.yz - vec2(BEAM_Y, 0.0);
    float r = length(q);
    if (r > ringR * 1.45) return vec3(0.0);

    // Rotate coordinates
    vec2 qr = rot2(rotAngle) * q;
    float ang = atan(qr.y, qr.x);

    // Outer double golden rim glow (rich saturated amber-gold)
    float rimOuter = exp(-abs(r - ringR) * 58.0);
    float rimInner = exp(-abs(r - ringR * 0.76) * 68.0);
    float goldHalo = exp(-abs(r - ringR * 0.88) * 14.0);
    vec3 col = COL_GOLD * (rimOuter * 2.8 + rimInner * 1.9 + goldHalo * 0.55);
    col += COL_WHITEGOLD * (exp(-abs(r - ringR) * 170.0) * 1.15);

    // Arcane runes in the band between 0.76*R and 1.0*R
    float bandMid = ringR * 0.88;
    float bandHalf = ringR * 0.105;
    if (abs(r - bandMid) < bandHalf * 1.2) {
        const float N_RUNES = 16.0;
        float seg = (ang + PI) / TAU * N_RUNES;
        float idx = floor(seg);
        float fx = fract(seg) - 0.5;
        float fy = (r - bandMid) / max(bandHalf, 1e-4);
        vec2 glyphUV = vec2(fx * 1.65, fy * 1.12);
        float gd = arcaneGlyph(glyphUV, idx * 0.371 + ringX * 0.5);
        float glyphGlow = smoothstep(0.13, 0.03, gd);
        float glyphHalo = exp(-max(gd, 0.0) * 14.0) * 0.55;
        float pulse = 0.85 + 0.15 * sin(rotAngle * 2.0 + idx * 1.3);
        col += mix(COL_GOLD, COL_WHITEGOLD, glyphGlow * 0.55) * (glyphGlow * 3.1 + glyphHalo * 1.4) * pulse;
    }

    // Concentric inner cyan & white-gold energy containment halos (counter-rotating)
    vec2 qc = rot2(-rotAngle * 2.0) * q;
    float angC = atan(qc.y, qc.x);
    float arcMod1 = 0.75 + 0.25 * sin(angC * 3.0);
    float arcMod2 = 0.72 + 0.28 * sin(angC * 5.0 + 1.2);

    float cRing1 = exp(-abs(r - ringR * 0.60) * 82.0) * arcMod1;
    float cRing2 = exp(-abs(r - ringR * 0.44) * 92.0) * arcMod2;
    float cRing3 = exp(-abs(r - ringR * 0.29) * 105.0);

    col += COL_CYAN * (cRing1 * 2.1 + cRing2 * 1.9);
    col += COL_COBALT * exp(-abs(r - ringR * 0.52) * 16.0) * (0.48 + 0.32 * openAmt);
    col += COL_WHITEGOLD * (cRing3 * 1.55 + cRing1 * 0.40);

    // Subtle volumetric disc sheen inside the ring
    float disc = exp(-r * r / max(ringR * ringR * 0.48, 1e-4));
    col += mix(COL_COBALT, COL_CYAN, 0.55) * disc * (0.14 + 0.10 * openAmt);

    // Keep ring legible across oblique angles
    float facing = mix(0.75, 1.0, abs(rd.x));
    return col * facing;
}

// ============================================================================
// CRISP ANALYTICAL GOLDEN SPARKS (ZERO DUSTY ALIASING, 3S SEAMLESS LOOP)
// ============================================================================
vec3 evalGoldenSparks(vec3 ro, vec3 rd, float tMax, float loopPhase, float openAmt) {
    vec3 acc = vec3(0.0);
    float loopAngle = loopPhase * TAU;

    const int N_SPARKS = 26;
    for (int i = 0; i < N_SPARKS; i++) {
        float fi = float(i);
        float h1 = hash11(fi * 17.31 + 1.7);
        float h2 = hash11(fi * 31.17 + 4.3);
        float h3 = hash11(fi * 53.89 + 9.1);

        // Seamless 3s-looping spark position
        float life = fract(loopPhase + h1);
        vec3 sp;
        if (i < 9) {
            // Bursting golden embers around the left white-gold emitter
            float ang = h2 * TAU + loopAngle * (0.5 + floor(h3 * 2.0));
            float rad = 0.08 + life * (0.42 + 0.16 * openAmt);
            sp = vec3(EMITTER_X + 0.04 + (h3 - 0.35) * 0.45 * life,
                      BEAM_Y + sin(ang) * rad * 0.85 - life * life * 0.12,
                      cos(ang) * rad * 0.85);
        } else if (i < 18) {
            // Streaming golden sparks drifting along the beam & cascading off Ring 1
            float xStart = EMITTER_X + 0.25 + h2 * 1.8;
            float xPos = xStart + life * 1.85;
            float swirlAng = h3 * TAU + life * TAU * 1.5;
            float swirlR = 0.16 + 0.28 * h1 + 0.12 * openAmt;
            sp = vec3(xPos,
                      max(0.06, BEAM_Y + sin(swirlAng) * swirlR - life * 0.18),
                      cos(swirlAng) * swirlR);
        } else {
            // Cascading golden embers around Ring 1 & Ring 2 dropping toward wet floor
            float rx = (i < 22) ? RING1_X : RING2_X;
            float ang = h2 * TAU + loopAngle;
            float rad = (0.34 + 0.24 * h3) * (1.0 - 0.25 * life);
            sp = vec3(rx + (h1 - 0.5) * 0.32 + life * 0.22,
                      max(0.05, BEAM_Y + sin(ang) * rad - life * 0.38),
                      cos(ang) * rad);
        }

        // Fade smoothly at birth & death for seamless 3s loop
        float env = sin(life * PI);
        float twinkle = 0.65 + 0.35 * sin(loopAngle * 3.0 + fi * 2.7);
        float intensity = env * twinkle * (1.0 + 0.45 * openAmt);

        // Exact ray-to-point distance
        float tPt = dot(sp - ro, rd);
        if (tPt > 0.05 && tPt < tMax) {
            vec3 closest = ro + rd * tPt;
            float d = length(closest - sp);
            float sz = mix(0.0085, 0.015, h3);
            float core = exp(-d * d / (sz * sz));
            float halo = exp(-d / (sz * 4.5));
            acc += (COL_WHITEGOLD * core * 3.8 + COL_GOLD * (core * 2.2 + halo * 1.35)) * intensity;
        }
    }
    return acc;
}

// ============================================================================
// VOLUMETRIC BEAM, HELICAL FILAMENTS, EMITTER FLARE & SPARKS
// ============================================================================
vec3 evalVolumetrics(vec3 ro, vec3 rd, float tMax, float loopPhase, float openAmt) {
    vec3 acc = vec3(0.0);
    float loopAngle = loopPhase * TAU;
    float rScale = 1.0 + 0.14 * openAmt;

    // ------------------------------------------------------------------------
    // 1. ANALYTICAL HORIZONTAL PLASMA BEAM CORE (Closest approach to X-axis)
    // ------------------------------------------------------------------------
    vec3 b0 = vec3(EMITTER_X + 0.02, BEAM_Y, 0.0);
    vec3 bDir = vec3(1.0, 0.0, 0.0);
    vec3 w0 = ro - b0;
    float bDot = dot(rd, bDir);
    float denom = max(1.0 - bDot * bDot, 1e-4);
    float tRay = (bDot * dot(bDir, w0) - dot(rd, w0)) / denom;
    tRay = clamp(tRay, 0.02, tMax);
    vec3 pRay = ro + rd * tRay;
    float xBeam = clamp(pRay.x, EMITTER_X + 0.02, 5.5);
    vec3 pBeam = vec3(xBeam, BEAM_Y, 0.0);

    // Refine closest ray parameter to clamped beam point
    float tClose = clamp(dot(pBeam - ro, rd), 0.02, tMax);
    vec3 pClose = ro + rd * tClose;
    float dAxis = length(pClose - pBeam);

    // Beam thickness widens with uOpen and has subtle focus pinch at rings
    float pinch1 = 1.0 - 0.16 * exp(-pow((xBeam - RING1_X) * 2.8, 2.0));
    float pinch2 = 1.0 - 0.14 * exp(-pow((xBeam - RING2_X) * 2.8, 2.0));
    float beamW = (1.0 + 0.85 * openAmt) * pinch1 * pinch2;

    // Seamless 3s-looping plasma energy flow along X
    float flow1 = sin(xBeam * 5.0 - loopAngle * 4.0) * 0.5 + 0.5;
    float flow2 = sin(xBeam * 11.0 - loopAngle * 8.0 + 1.4) * 0.5 + 0.5;
    float flowMod = 0.86 + 0.14 * (flow1 * 0.65 + flow2 * 0.35);

    // Smooth entry fade at emitter and subtle distance boost
    float startMask = smoothstep(EMITTER_X - 0.08, EMITTER_X + 0.12, xBeam);
    float core   = exp(-dAxis * dAxis / max(0.0014 * beamW * beamW, 1e-5));
    float inner  = exp(-dAxis * dAxis / max(0.0095 * beamW * beamW, 1e-5));
    float sheath = exp(-dAxis / max(0.11 * beamW, 1e-4));
    float aura   = exp(-dAxis / max(0.38 * beamW, 1e-4));

    // Color progression along beam: white-gold ignition -> brilliant cyan -> electric cobalt
    float emitterProx = exp(-max(xBeam - EMITTER_X, 0.0) * 2.2);
    float downMix = smoothstep(0.4, 2.8, xBeam);
    vec3 beamMidCol = mix(COL_CYAN, COL_COBALT, downMix * 0.55);
    beamMidCol = mix(beamMidCol, COL_GOLD, emitterProx * 0.72);

    vec3 beamCol = COL_WHITEGOLD * (core * 3.1 + inner * 0.65)
                 + beamMidCol    * (inner * 1.9 + sheath * 0.95)
                 + COL_COBALT    * (aura * (0.28 + 0.18 * openAmt));
    acc += beamCol * startMask * flowMod;

    // ------------------------------------------------------------------------
    // 2. WHITE-GOLD EMITTER FLARE ON THE LEFT (BOOSTED WARM AMBER-GOLD)
    // ------------------------------------------------------------------------
    vec3 emitPos = vec3(EMITTER_X + 0.04, BEAM_Y, 0.0);
    float tEmit = clamp(dot(emitPos - ro, rd), 0.02, tMax);
    vec3 pEmit = ro + rd * tEmit;
    vec3 dEmitV = pEmit - emitPos;
    float dEmit = length(dEmitV);

    float flareCore = exp(-dEmit * dEmit / (0.015 * (1.0 + 0.5 * openAmt)));
    float flareHalo = exp(-dEmit / (0.28 * (1.0 + 0.35 * openAmt)));
    // Starburst rays around emitter
    float starAng = atan(dEmitV.y, dEmitV.x + dEmitV.z * 0.5);
    float rays = pow(abs(cos(starAng * 4.0 + loopAngle)), 6.0) * 0.60
               + pow(abs(cos(starAng * 7.0 - loopAngle * 2.0)), 10.0) * 0.45;
    float flareStar = exp(-dEmit * 3.8) * rays;

    acc += COL_WHITEGOLD * (flareCore * 3.6 + flareStar * 1.15);
    acc += COL_GOLD      * (flareHalo * 2.35 + flareStar * 1.55);

    // ------------------------------------------------------------------------
    // 3. TWO ROTATING GOLDEN-RUNE CONTAINMENT RINGS
    // ------------------------------------------------------------------------
    acc += evalRuneRingPlane(ro, rd, tMax, RING1_X, RING1_R * rScale,  loopAngle, openAmt);
    acc += evalRuneRingPlane(ro, rd, tMax, RING2_X, RING2_R * rScale, -loopAngle, openAmt);

    // ------------------------------------------------------------------------
    // 4. CRISP WARM GOLDEN SPARKS (ANALYTICAL, ZERO DUSTY NOISE)
    // ------------------------------------------------------------------------
    acc += evalGoldenSparks(ro, rd, tMax, loopPhase, openAmt);

    // ------------------------------------------------------------------------
    // 5. COMPACT VOLUMETRIC MARCH: HELICAL COBALT & CYAN ENERGY FILAMENTS
    // ------------------------------------------------------------------------
    vec3 boxMin = vec3(-2.45, 0.04, -0.85);
    vec3 boxMax = vec3( 3.80, 1.35,  0.85);
    vec3 invRd = 1.0 / (rd + vec3(lessThan(abs(rd), vec3(1e-5))) * 1e-5);
    vec3 t0v = (boxMin - ro) * invRd;
    vec3 t1v = (boxMax - ro) * invRd;
    vec3 tNearV = min(t0v, t1v);
    vec3 tFarV  = max(t0v, t1v);
    float tStart = max(max(tNearV.x, max(tNearV.y, tNearV.z)), 0.05);
    float tEnd   = min(min(tFarV.x,  min(tFarV.y,  tFarV.z)),  tMax);

    if (tEnd > tStart) {
        const int STEPS = 28;
        float dt = (tEnd - tStart) / float(STEPS);
        float jitter = hash12(gl_FragCoord.xy + fract(uTime) * 13.0);
        float t = tStart + dt * jitter;

        for (int i = 0; i < STEPS; i++) {
            vec3 p = ro + rd * t;
            vec2 relYZ = p.yz - vec2(BEAM_Y, 0.0);
            float rad = length(relYZ);

            if (p.x > EMITTER_X + 0.04 && rad < 0.62) {
                float theta = atan(relYZ.y, relYZ.x);
                float helixR = (0.14 + 0.11 * openAmt)
                             * (1.0 + 0.22 * sin(p.x * 2.5 - loopAngle * 2.0));
                helixR *= 1.0 - 0.25 * exp(-pow((p.x - RING1_X) * 2.2, 2.0));
                helixR *= 1.0 - 0.22 * exp(-pow((p.x - RING2_X) * 2.2, 2.0));

                float phase1 = theta - p.x * 3.4 + loopAngle * 3.0;
                float phase2 = theta + p.x * 2.2 - loopAngle * 2.0 + 1.8;
                float h1 = abs(sin(phase1 * 1.0));
                float h2 = abs(sin(phase2 * 1.5));

                float dr1 = abs(rad - helixR);
                float dr2 = abs(rad - helixR * 1.32);

                float strand1 = exp(-dr1 * dr1 / 0.0018) * exp(-h1 * h1 * 14.0);
                float strand2 = exp(-dr2 * dr2 / 0.0024) * exp(-h2 * h2 * 11.0);

                float xFade = smoothstep(EMITTER_X + 0.02, EMITTER_X + 0.25, p.x);
                vec3 filCol = COL_CYAN * strand1 * 1.65 + COL_COBALT * strand2 * 2.1;
                filCol += COL_WHITEGOLD * strand1 * strand1 * 0.45;
                acc += filCol * xFade * dt * 3.2;
            }
            t += dt;
        }
    }

    return acc;
}

// ============================================================================
// FLOOR SHADING (PBR GGX + CORRIDOR LIGHTS + ETCHED RUNES + REFLECTION)
// ============================================================================
float ggxD(float NdotH, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = (NdotH * NdotH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

// Evaluate etched arcane floor runes along the wet corridor (inspired by 06.png)
vec3 evalFloorRunes(vec2 xz, float loopAngle, float openAmt) {
    // Arcing trail of glowing golden runes on the wet floor below the beam & ring 1
    vec2 p = xz;
    vec3 glow = vec3(0.0);
    for (int i = 0; i < 4; i++) {
        float fi = float(i);
        vec2 center = vec2(-0.55 + fi * 0.52, 0.72 - fi * 0.24);
        vec2 local = (p - center) * (4.4 + fi * 0.5);
        if (length(local) < 1.15) {
            local = rot2(0.35 - fi * 0.2) * local;
            float gd = arcaneGlyph(local, 0.18 + fi * 0.27);
            float gCore = smoothstep(0.11, 0.025, gd);
            float gHalo = exp(-max(gd, 0.0) * 9.0) * 0.35;
            float pulse = 0.78 + 0.22 * sin(loopAngle + fi * 1.4);
            glow += mix(COL_GOLD, COL_WHITEGOLD, gCore) * (gCore * 1.65 + gHalo) * pulse * (0.85 + 0.35 * openAmt);
        }
    }
    return glow;
}

vec3 shadeLightContrib(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, vec3 F0, float metallic) {
    vec3 H = normalize(V + L);
    float NdotL = max(dot(N, L), 0.0);
    float NdotV = max(dot(N, V), 0.001);
    float NdotH = max(dot(N, H), 0.0);
    float HdotV = max(dot(H, V), 0.0);

    float D = ggxD(NdotH, rough);
    vec3 F = fresnelSchlick(HdotV, F0);
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float G = (NdotL / max(NdotL * (1.0 - k) + k, 1e-4)) * (NdotV / max(NdotV * (1.0 - k) + k, 1e-4));

    vec3 spec = (D * F * G) / max(4.0 * NdotL * NdotV, 1e-4);
    vec3 diff = (1.0 - F) * (1.0 - metallic) * albedo / PI;
    return (diff + spec) * lightCol * NdotL;
}

vec3 evalEnvironment(vec3 rd, int lightMode) {
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    if (lightMode == 1) {
        return vec3(mix(0.16, 0.42, up));
    }
    vec3 horizon = COL_OBSIDIAN * 0.28 + COL_COBALT * 0.008;
    vec3 zenith  = COL_OBSIDIAN * 0.09 + vec3(0.001, 0.002, 0.005);
    vec3 bg = mix(horizon, zenith, pow(up, 0.65));

    // Subtle moody arena light pool in upper background
    float pool = exp(-length(rd.xz - vec2(-0.15, -0.6)) * 2.4) * smoothstep(-0.05, 0.35, rd.y);
    bg += mix(COL_COBALT, COL_CYAN, 0.35) * pool * 0.035;

    if (lightMode == 3) {
        // Backlit atmospheric rim glow
        vec3 backDir = normalize(vec3(0.1, 0.22, -0.97));
        float sun = pow(max(dot(rd, backDir), 0.0), 10.0);
        bg += mix(COL_CYAN, COL_WHITEGOLD, 0.55) * sun * 0.55;
    }
    return bg;
}

vec3 shadeSurface(vec3 p, vec3 N, vec3 V, float matId, float loopPhase, float openAmt, int lightMode) {
    float loopAngle = loopPhase * TAU;
    float emissiveScale = (lightMode == 1) ? 0.0 : 1.0;

    vec3 albedo = COL_OBSIDIAN;
    float rough = 0.28;
    float metallic = 0.0;
    vec3 F0 = vec3(0.04);
    float wetness = 0.0;

    if (matId == MAT_FLOOR) {
        TileInfo ti = evalFloorTile(p.xz);
        wetness = ti.wetness;
        float stoneVar = 0.72 + 0.48 * ti.tileId;
        albedo = COL_OBSIDIAN * (0.42 * stoneVar) * mix(0.32, 1.0, ti.groove);
        rough = mix(0.40, 0.075, wetness);
        F0 = vec3(mix(0.04, 0.085, wetness));
    } else if (matId == MAT_GOLD) {
        albedo = COL_GOLD * 0.92;
        rough = 0.20;
        metallic = 0.92;
        F0 = mix(vec3(0.04), albedo, metallic);
    } else if (matId == MAT_OBSID_M) {
        albedo = COL_OBSIDIAN * 0.9;
        rough = 0.24;
        metallic = 0.45;
        F0 = mix(vec3(0.04), albedo, metallic);
    } else if (matId == MAT_CORE_G) {
        albedo = vec3(0.75);
        rough = 0.32;
        metallic = 0.0;
        F0 = vec3(0.04);
    }

    // Mode 1: pure neutral clay/grayscale inspection
    if (lightMode == 1) {
        float lum = dot(albedo, vec3(0.299, 0.587, 0.114));
        albedo = vec3(mix(0.26, 0.62, clamp(lum * 8.0, 0.0, 1.0)));
        if (matId == MAT_GOLD) albedo = vec3(0.68);
        if (matId == MAT_CORE_G) albedo = vec3(0.82);
        metallic = 0.0;
        F0 = vec3(0.04);
        rough = clamp(rough, 0.24, 0.48);
    }

    vec3 col = vec3(0.0);

    // 1. Arena directional key / fill / rim light based on uLightMode
    vec3 keyDir, keyCol, fillCol;
    if (lightMode == 1) {
        keyDir  = normalize(vec3(-0.45, 0.78, 0.42));
        keyCol  = vec3(1.55);
        fillCol = vec3(0.24);
    } else if (lightMode == 2) {
        // Grazing raking light across wet tiles & metallic bevels
        keyDir  = normalize(vec3(-0.88, 0.16, 0.44));
        keyCol  = mix(COL_GOLD, COL_WHITEGOLD, 0.5) * 1.45;
        fillCol = COL_OBSIDIAN * 0.35 + COL_COBALT * 0.015;
    } else if (lightMode == 3) {
        // Backlit dramatic rim light
        keyDir  = normalize(vec3(0.15, 0.28, -0.95));
        keyCol  = mix(COL_CYAN, COL_WHITEGOLD, 0.45) * 1.65;
        fillCol = COL_OBSIDIAN * 0.30 + COL_COBALT * 0.012;
    } else {
        // Hero mode: deep dark arena fill so the arcane beam & rings pop with Pixar contrast
        keyDir  = normalize(vec3(-0.35, 0.65, -0.68));
        keyCol  = mix(COL_COBALT, COL_CYAN, 0.35) * 0.24;
        fillCol = COL_OBSIDIAN * 0.36 + COL_COBALT * 0.012;
    }

    float sh = calcSoftShadow(p + N * 0.012, keyDir, 0.04, 4.0, loopAngle, openAmt);
    col += shadeLightContrib(N, V, keyDir, keyCol * sh, albedo, rough, F0, metallic);

    // Ambient hemisphere fill (subtle, preserves deep wet obsidian contrast)
    float hemi = N.y * 0.5 + 0.5;
    col += albedo * fillCol * mix(0.38, 1.05, hemi);

    // 2. Arcane Dynamic Lights (Beam Corridor + Emitter + Two Rings)
    if (emissiveScale > 0.0) {
        // A) Horizontal Beam Line Light (closest point on beam segment)
        float bx = clamp(p.x, EMITTER_X + 0.05, 4.5);
        vec3 beamPt = vec3(bx, BEAM_Y, 0.0);
        vec3 toBeam = beamPt - p;
        float distB = max(length(toBeam), 0.08);
        vec3 lBeam = toBeam / distB;
        float attenB = 1.0 / (1.0 + 1.45 * distB * distB);

        float emitProx = exp(-max(bx - EMITTER_X, 0.0) * 1.6);
        float downMix  = smoothstep(0.3, 2.4, bx);
        vec3 beamLightCol = mix(COL_CYAN, COL_COBALT, downMix * 0.6);
        beamLightCol = mix(beamLightCol, COL_GOLD, emitProx * 0.72);
        beamLightCol *= (3.8 + 2.2 * openAmt) * attenB;
        col += shadeLightContrib(N, V, lBeam, beamLightCol, albedo, rough, F0, metallic);

        // B) Emitter White-Gold Flare Light
        vec3 emitPt = vec3(EMITTER_X + 0.04, BEAM_Y, 0.0);
        vec3 toEmit = emitPt - p;
        float distE = max(length(toEmit), 0.12);
        vec3 lEmit = toEmit / distE;
        float attenE = 1.0 / (1.0 + 1.55 * distE * distE);
        vec3 emitLightCol = mix(COL_GOLD, COL_WHITEGOLD, 0.32) * (6.2 + 2.2 * openAmt) * attenE;
        col += shadeLightContrib(N, V, lEmit, emitLightCol, albedo, rough, F0, metallic);

        // C) Two Containment Ring Lights (warm golden-cyan pools on wet tiles)
        vec3 r1Pt = vec3(RING1_X, BEAM_Y, 0.0);
        vec3 toR1 = r1Pt - p;
        float distR1 = max(length(toR1), 0.14);
        vec3 r1Light = mix(COL_GOLD, COL_CYAN, 0.28) * (4.2 + 1.4 * openAmt) / (1.0 + 1.85 * distR1 * distR1);
        col += shadeLightContrib(N, V, toR1 / distR1, r1Light, albedo, rough, F0, metallic);

        vec3 r2Pt = vec3(RING2_X, BEAM_Y, 0.0);
        vec3 toR2 = r2Pt - p;
        float distR2 = max(length(toR2), 0.14);
        vec3 r2Light = mix(COL_GOLD, COL_COBALT, 0.34) * (3.2 + 1.2 * openAmt) / (1.0 + 1.85 * distR2 * distR2);
        col += shadeLightContrib(N, V, toR2 / distR2, r2Light, albedo, rough, F0, metallic);

        // D) Wet Obsidian Floor Mirror Reflection of Volumetrics & Environment
        if (matId == MAT_FLOOR) {
            vec3 R = reflect(-V, N);
            R.y = max(R.y, 0.015);
            R = normalize(R);
            vec3 F = fresnelSchlick(max(dot(N, V), 0.0), F0);
            float reflStrength = mix(0.24, 0.94, wetness) * (1.0 - rough * 0.65);

            vec3 envRefl = evalEnvironment(R, lightMode);
            vec3 volRefl = evalVolumetrics(p + N * 0.015, R, 7.5, loopPhase, openAmt);
            col += (envRefl * 0.35 + volRefl * 0.92) * (F * 3.0 + vec3(0.06)) * reflStrength;

            // Glowing etched arcane floor runes along the wet corridor
            col += evalFloorRunes(p.xz, loopAngle, openAmt) * 0.85;
        }
    }

    if (lightMode == 1) {
        float g = dot(col, vec3(0.299, 0.587, 0.114));
        return vec3(g);
    }
    return col;
}

// ============================================================================
// ACES FILMIC TONE MAPPING
// ============================================================================
vec3 acesFilm(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// MAIN
// ============================================================================
void main() {
    vec2 res = max(uResolution, vec2(1.0));
    vec2 uv = (gl_FragCoord.xy - 0.5 * res) / res.y;

    float loopPhase = fract(uTime / 3.0);
    float loopAngle = loopPhase * TAU;
    float openAmt   = clamp(uOpen, 0.0, 1.0);

    // Camera setup: 0 = Hero wide-corridor view (open oblique angle on golden rune rings),
    //               1 = ~2.5x Macro on primary golden-rune ring & helical beam core
    vec3 ro, ta;
    float fov;
    if (uCamMode == 1) {
        ro  = vec3( 0.62, 0.94, 1.38);
        ta  = vec3(-0.14, 0.56, 0.00);
        fov = 1.95;
    } else {
        ro  = vec3( 0.92, 1.56, 3.35);
        ta  = vec3(-0.22, 0.45, 0.00);
        fov = 1.42;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(cu * uv.x + cv * uv.y + cw * fov);

    // Raymarch 3D scene
    float t = 0.05;
    float tMax = 18.0;
    float hitMat = -1.0;
    for (int i = 0; i < 84; i++) {
        vec3 p = ro + rd * t;
        vec2 h = mapScene(p, loopAngle, openAmt);
        if (h.x < 0.0018) {
            hitMat = h.y;
            break;
        }
        t += clamp(h.x, 0.012, 0.45);
        if (t > tMax) break;
    }

    vec3 col = evalEnvironment(rd, uLightMode);
    float sceneDist = tMax;

    if (hitMat > 0.0) {
        sceneDist = t;
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p, loopAngle, openAmt);
        vec3 V = -rd;

        col = shadeSurface(p, N, V, hitMat, loopPhase, openAmt, uLightMode);

        // Subtle atmospheric distance fog blending into arena background
        float fog = 1.0 - exp(-0.018 * t * t);
        vec3 fogCol = evalEnvironment(rd, uLightMode);
        col = mix(col, fogCol, clamp(fog, 0.0, 0.88));
    }

    // Add volumetric channeling beam, emitter flare, containment rings & sparks
    if (uLightMode != 1) {
        vec3 vol = evalVolumetrics(ro, rd, sceneDist, loopPhase, openAmt);
        // Slightly boost rim contrast in grazing/backlit modes
        float volGain = (uLightMode == 2) ? 0.92 : (uLightMode == 3 ? 1.05 : 1.0);
        col += vol * volGain;
    }

    // Subtle deep-obsidian lift to avoid pure crushed black (<2% black QA rule, lumMin ~12-16)
    col = max(col, vec3(0.0));
    if (uLightMode == 1) {
        col = vec3(dot(col, vec3(0.299, 0.587, 0.114)));
        col = acesFilm(col * 0.95);
    } else {
        col += COL_OBSIDIAN * 0.032;
        // Soft radial vignette
        float vig = 1.0 - 0.24 * dot(uv, uv);
        col *= clamp(vig, 0.65, 1.0);
        col = acesFilm(col * 0.86);
    }

    // Gamma encode
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    fragColor = vec4(col, 1.0);
}
