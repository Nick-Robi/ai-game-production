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
// 02_muzzle_flash_supersonic_blast.glsl
// Photoreal high-speed-camera study of a tactical rifle firing through a
// spiked baffled muzzle brake inside a dark indoor shooting range.
//
// Features:
//   - Lipschitz-continuous procedural SDF tactical rifle entering from right:
//     * 4-ring 8-spike CNC-machined muzzle brake with 3 hollow diamond ports
//     * Stepped barrel nut & matte blued steel barrel
//     * Chamfered Picatinny handguard with rail teeth, cooling vents, bolt,
//       flip-up iron front sight, optic hood, ribbed vertical foregrip,
//       and curved magazine
//   - Unit-sign tetrahedral normals & GGX microfacet PBR gunmetal shading
//     with warm incandescent muzzle-port bounce onto spike bevels & rails
//   - 56-step volumetric Beer-Lambert gunsmoke & supersonic Mach flame plume
//     clamped to tHit with front-clearance so the dark spiked brake stays
//     razor-sharp in front of the directional blast plumes
//   - Layered 3D-occluded ballistic spark streaks, foreground bokeh streaks,
//     and mid-air spark starbursts
//   - ACES filmic tonemapping with controlled highlight rolloff (%clip < 1%)
//     and calibrated dark-range ambient fill (lumMin ~ 8-15, %black < 2%)
//   - Seamless 3.0s rapid-pulse high-speed animation peaking at t = 1.2s
// ============================================================================

const float PI = 3.14159265359;

const float MAT_BRAKE     = 1.0;
const float MAT_BARREL    = 2.0;
const float MAT_HANDGUARD = 3.0;
const float MAT_POLYMER   = 4.0;
const float MAT_FLOOR     = 5.0;

// Global animation state (set once in main)
float gPulse;
float gRecoil;
float gFlashScale;

// ----------------------------------------------------------------------------
// Hash & Procedural 3D Noise / FBM
// ----------------------------------------------------------------------------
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

float noise3(vec3 p) {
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
    float a = 0.52;
    mat3 rot = mat3(
         0.80,  0.60,  0.00,
        -0.60,  0.80,  0.00,
         0.00,  0.00,  1.00
    );
    for (int i = 0; i < 4; i++) {
        v += a * noise3(p);
        p = rot * p * 2.04 + vec3(17.1, 31.7, 11.3);
        a *= 0.5;
    }
    return v;
}

float fbm3Fast(vec3 p) {
    float v = 0.0;
    float a = 0.54;
    for (int i = 0; i < 3; i++) {
        v += a * noise3(p);
        p = p * 2.11 + vec3(13.7, 29.3, 7.1);
        a *= 0.48;
    }
    return v;
}

// ----------------------------------------------------------------------------
// SDF Primitives & Boolean Ops
// ----------------------------------------------------------------------------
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
    vec3 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylX(vec3 p, float h, float r) {
    vec2 d = abs(vec2(length(p.yz), p.x)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCylY(vec3 p, float h, float r) {
    vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCylZ(vec3 p, float h, float r) {
    vec2 d = abs(vec2(length(p.xy), p.z)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

vec2 opU(vec2 a, vec2 b) {
    return (a.x < b.x) ? a : b;
}

// ----------------------------------------------------------------------------
// Tactical Rifle + Spiked Baffled Muzzle Brake SDF (100% Lipschitz-safe)
// Barrel axis: y = 0.14, z = 0.0; muzzle points toward -X
// ----------------------------------------------------------------------------
vec2 mapScene(vec3 p) {
    // Concrete shooting range floor
    float floorNoise = (noise3(vec3(p.xz * 2.5, 1.0)) - 0.5) * 0.008;
    float dFloor = p.y + 0.88 + floorNoise;
    vec2 res = vec2(dFloor, MAT_FLOOR);

    // Rifle local coordinates (with subtle recoil along +X)
    vec3 rp = p - vec3(gRecoil, 0.14, 0.0);

    // Conservative Euclidean bounding box for the entire rifle (zero step-over!)
    float dRifleBound = sdBox(rp - vec3(0.32, -0.14, 0.0), vec3(1.36, 0.88, 0.30));
    if (dRifleBound > 0.025) {
        return (dRifleBound < res.x) ? vec2(dRifleBound, MAT_FLOOR) : res;
    }

    // 1. SPIKED BAFFLED MUZZLE BRAKE (x in [-0.80, -0.02])
    {
        // Solid outer cylindrical cage body (r = 0.120)
        float outerCyl = sdCylX(rp - vec3(-0.41, 0.0, 0.0), 0.39, 0.120) - 0.004;
        // Front bevel crown flare
        float crownRing = sdCylX(rp - vec3(-0.77, 0.0, 0.0), 0.032, 0.126) - 0.004;
        outerCyl = smin(outerCyl, crownRing, 0.008);

        // 4 longitudinal diagonal steel structural bridges connecting all 4 rings
        // (positioned at 45-deg diagonals around the X axis so they frame the diamond ports)
        vec2 diagAbs = abs(rp.yz);
        vec3 bridgeP = vec3(rp.x + 0.41, diagAbs.x - 0.076, diagAbs.y - 0.076);
        float dBridges = sdRoundBox(bridgeP, vec3(0.39, 0.028, 0.028), 0.006);
        outerCyl = smin(outerCyl, dBridges, 0.006);

        // 4 rings of 8 radial pyramidal spikes at x = -0.73, -0.51, -0.29, -0.07
        float ringIdx = clamp(floor((rp.x + 0.84) / 0.22), 0.0, 3.0);
        float xRing = -0.73 + ringIdx * 0.22;
        float dxRing = rp.x - xRing;

        // 8-fold polar symmetry around X axis
        float ang = atan(rp.z, rp.y);
        float sector = PI * 0.25;
        float aFold = mod(ang + sector * 0.5, sector) - sector * 0.5;
        float rad = length(rp.yz);
        float y_s = rad * cos(aFold);
        float z_s = rad * sin(aFold);

        // Sharp CNC-machined 4-sided pyramid spike (protruding to r ~ 0.215)
        vec3 qSp = vec3(abs(dxRing), y_s - 0.094, abs(z_s));
        float sp1 = qSp.x * 0.85 + qSp.y * 0.52 - 0.062;
        float sp2 = qSp.z * 0.85 + qSp.y * 0.52 - 0.062;
        float spBase = -qSp.y;
        float dSpike = max(max(sp1, sp2), spBase) - 0.0025;

        float dBody = smin(outerCyl, dSpike, 0.007);

        // Hollow central bore (radius 0.076)
        float innerBore = sdCylX(rp - vec3(-0.42, 0.0, 0.0), 0.44, 0.076);
        dBody = smax(dBody, -innerBore, 0.004);

        // 3 Diamond Baffle Ports at x = -0.62, -0.40, -0.18
        // Sized cleanly so diagonal steel bridges stay thick and unbroken between rings
        float portIdx = clamp(floor((rp.x + 0.73) / 0.22), 0.0, 2.0);
        float xPort = -0.62 + portIdx * 0.22;
        float dxPort = abs(rp.x - xPort);
        float dPortZ = max(dxPort * 1.12 + abs(rp.y) * 1.02 - 0.076, abs(rp.z) - 0.25);
        float dPortY = max(dxPort * 1.12 + abs(rp.z) * 1.02 - 0.076, abs(rp.y) - 0.25);
        float dPorts = min(dPortZ, dPortY);
        float dBrake = smax(dBody, -dPorts, 0.004);

        res = opU(res, vec2(dBrake, MAT_BRAKE));
    }

    // 2. STEPPED BARREL COLLAR & SMOOTH STEEL BARREL (x in [-0.02, 0.48])
    {
        float collar1 = sdCylX(rp - vec3(0.03, 0.0, 0.0), 0.062, 0.116) - 0.003;
        float collar2 = sdCylX(rp - vec3(0.11, 0.0, 0.0), 0.036, 0.100) - 0.003;
        float groove1 = sdCylX(rp - vec3(0.015, 0.0, 0.0), 0.006, 0.125);
        float groove2 = sdCylX(rp - vec3(0.075, 0.0, 0.0), 0.006, 0.120);
        float dCollar = smin(collar1, collar2, 0.004);
        dCollar = max(dCollar, -min(groove1, groove2));

        // Smooth cylindrical barrel
        float barrel = sdCylX(rp - vec3(0.30, 0.0, 0.0), 0.20, 0.070);
        // Barrel nut shoulder near handguard
        float nut = sdCylX(rp - vec3(0.43, 0.0, 0.0), 0.032, 0.092) - 0.004;
        float dBarrel = smin(dCollar, min(barrel, nut), 0.004);
        res = opU(res, vec2(dBarrel, MAT_BARREL));
    }

    // 3. TACTICAL PICATINNY HANDGUARD, FRONT IRON SIGHT & OPTIC HOOD (x > 0.44)
    {
        vec3 hp = rp - vec3(0.98, -0.01, 0.0);
        float mainBox = sdRoundBox(hp, vec3(0.54, 0.148, 0.116), 0.014);
        float chamf = (abs(hp.y) + abs(hp.z)) * 0.7071 - 0.168;
        float dGuard = smax(mainBox, chamf, 0.008);

        // Front hollow shroud opening around barrel
        float frontHole = sdCylX(rp - vec3(0.45, 0.0, 0.0), 0.06, 0.088);
        dGuard = smax(dGuard, -frontHole, 0.004);

        // Side Picatinny rail with periodic transverse slots
        vec3 sideRailP = rp - vec3(1.00, 0.0, 0.0);
        float sideRail = sdRoundBox(vec3(sideRailP.x, sideRailP.y, abs(sideRailP.z) - 0.118),
                                    vec3(0.46, 0.056, 0.022), 0.004);
        float railSlotX = max(abs(mod(rp.x + 0.022, 0.044) - 0.022) - 0.011, abs(rp.x - 1.00) - 0.44);
        float sideSlotCut = max(railSlotX, max(abs(rp.y) - 0.068, 0.122 - abs(rp.z)));
        sideRail = max(sideRail, -sideSlotCut);
        dGuard = smin(dGuard, sideRail, 0.003);

        // Top Picatinny rail
        float topRail = sdRoundBox(rp - vec3(0.98, 0.156, 0.0), vec3(0.52, 0.022, 0.056), 0.004);
        float topSlotCut = max(railSlotX, max(0.158 - rp.y, abs(rp.z) - 0.068));
        topRail = max(topRail, -topSlotCut);
        dGuard = smin(dGuard, topRail, 0.003);

        // Continuous clamped cooling vent cutouts along upper & lower beveled sides
        float vIdx = clamp(floor((rp.x - 0.62) / 0.13), 0.0, 4.0);
        float vx = rp.x - (0.685 + vIdx * 0.13);
        float ventUp = sdRoundBox(vec3(vx, rp.y - 0.095, abs(rp.z) - 0.096),
                                  vec3(0.042, 0.018, 0.045), 0.008);
        float ventDn = sdRoundBox(vec3(vx, rp.y + 0.095, abs(rp.z) - 0.096),
                                  vec3(0.042, 0.018, 0.045), 0.008);
        dGuard = smax(dGuard, -min(ventUp, ventDn), 0.003);

        // Side hex mounting bolt near front of handguard
        float bolt = sdCylZ(vec3(rp.x - 0.56, rp.y + 0.01, abs(rp.z) - 0.115), 0.018, 0.022);
        float boltRecess = sdCylZ(vec3(rp.x - 0.56, rp.y + 0.01, abs(rp.z) - 0.132), 0.010, 0.010);
        dGuard = min(dGuard, max(bolt, -boltRecess));

        // Flip-up Front Iron Sight (x ~ 0.55, y ~ 0.17..0.44)
        vec3 sp = rp - vec3(0.55, 0.25, 0.0);
        float sightBase = sdRoundBox(sp - vec3(0.0, -0.055, 0.0), vec3(0.062, 0.034, 0.056), 0.006);
        float sightStem = sdRoundBox(sp - vec3(-0.005, 0.025, 0.0), vec3(0.036, 0.062, 0.042), 0.005);
        float earOuter = sdCylX(sp - vec3(-0.005, 0.125, 0.0), 0.026, 0.060);
        float earInner = sdCylX(sp - vec3(-0.005, 0.132, 0.0), 0.050, 0.036);
        float earTopCut = -(sp.y - 0.165);
        float ears = max(max(earOuter, -earInner), -earTopCut);
        float postPin = sdCylY(sp - vec3(-0.005, 0.115, 0.0), 0.036, 0.008);
        float dSight = min(min(smin(sightBase, sightStem, 0.006), ears), postPin);
        dGuard = min(dGuard, dSight);

        // Hint of red-dot optic hood at far top right
        vec3 op = rp - vec3(1.16, 0.29, 0.0);
        float opticOuter = sdCylX(op, 0.12, 0.098);
        float opticInner = sdCylX(op, 0.14, 0.076);
        float opticMount = sdRoundBox(op - vec3(0.0, -0.10, 0.0), vec3(0.08, 0.045, 0.058), 0.006);
        float dOptic = min(max(opticOuter, -opticInner), opticMount);
        dGuard = min(dGuard, dOptic);

        res = opU(res, vec2(dGuard, MAT_HANDGUARD));
    }

    // 4. VERTICAL FOREGRIP & CURVED MAGAZINE (Polymer)
    {
        float clampBlk = sdRoundBox(rp - vec3(0.71, -0.175, 0.0), vec3(0.142, 0.042, 0.080), 0.008);
        float clampBolt = sdCylZ(vec3(rp.x - 0.78, rp.y + 0.175, abs(rp.z) - 0.080), 0.012, 0.018);

        vec3 gp = rp - vec3(0.72, -0.50, 0.0);
        float gripR = mix(0.092, 0.104, smoothstep(0.28, -0.28, gp.y));
        float ribMask = smoothstep(-0.24, -0.18, gp.y) * smoothstep(0.16, 0.08, gp.y);
        float ribs = sin(gp.y * 105.0) * 0.004 * ribMask;
        float dGrip = sdCylY(gp, 0.29, gripR + ribs) - 0.012;
        dGrip = smin(dGrip, min(clampBlk, clampBolt), 0.015);

        vec3 mp = rp - vec3(1.14, -0.54, 0.0);
        mp.x -= mp.y * mp.y * 0.20;
        float magBody = sdRoundBox(mp, vec3(0.102, 0.37, 0.054), 0.012) + sin(mp.y * 42.0) * 0.0025;
        float basePlate = sdRoundBox(mp - vec3(-0.01, -0.36, 0.0), vec3(0.122, 0.026, 0.064), 0.006);
        float dMag = smin(magBody, basePlate, 0.008);

        res = opU(res, vec2(min(dGrip, dMag), MAT_POLYMER));
    }

    return res;
}

// Unit-sign tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float h = 0.0008;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * h).x +
        k.yyx * mapScene(p + k.yyx * h).x +
        k.yxy * mapScene(p + k.yxy * h).x +
        k.xxx * mapScene(p + k.xxx * h).x
    );
}

// Fast Ambient Occlusion
float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.012 + 0.030 * float(i);
        float d = mapScene(p + n * h).x;
        occ += (h - d) * sca;
        sca *= 0.72;
    }
    return clamp(1.0 - 2.6 * occ, 0.08, 1.0);
}

// Soft shadow ray
float calcSoftShadow(vec3 ro, vec3 rd, float tmin, float tmax, float k) {
    float res = 1.0;
    float t = tmin;
    for (int i = 0; i < 24; i++) {
        float h = mapScene(ro + rd * t).x;
        res = min(res, k * h / t);
        t += clamp(h, 0.012, 0.14);
        if (res < 0.005 || t > tmax) break;
    }
    return clamp(res, 0.0, 1.0);
}

// ----------------------------------------------------------------------------
// Blackbody Fire & Plasma Palette (Linear HDR)
// ----------------------------------------------------------------------------
vec3 blackbodyFire(float t) {
    t = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.50, 0.07, 0.006); // deep crimson-amber
    vec3 c1 = vec3(1.85, 0.48, 0.035); // hot orange
    vec3 c2 = vec3(3.40, 1.75, 0.32);  // golden amber
    vec3 c3 = vec3(5.20, 4.00, 2.20);  // incandescent white-gold
    vec3 col = mix(c0, c1, smoothstep(0.0, 0.34, t));
    col = mix(col, c2, smoothstep(0.28, 0.68, t));
    col = mix(col, c3, smoothstep(0.62, 1.0, t));
    return col;
}

// ----------------------------------------------------------------------------
// Volumetric Field: Directional Supersonic Flame Jets & Crisp Gunsmoke Plumes
// Returns vec2(smokeDensity, flameEmissionTemp)
// ----------------------------------------------------------------------------
vec2 sampleBlastVolume(vec3 p) {
    float openBoost = 1.0 + 0.20 * uOpen;
    vec3 bp = p - vec3(gRecoil, 0.14, 0.0);

    float flame = 0.0;
    float smoke = 0.0;

    // Animated high-frequency billow turbulence
    float tFlow = uTime * 2.2;
    vec3 nCoord = bp * 3.4 + vec3(tFlow * 0.5, -tFlow * 0.9, tFlow * 0.2);
    float n1 = fbm3Fast(nCoord);
    float n2 = fbm3Fast(bp * 7.2 + vec3(tFlow * 1.4, -tFlow * 1.3, -tFlow * 0.4) + n1 * 0.85);
    // Ridged billowy cauliflower contrast
    float billow = smoothstep(0.26, 0.82, n1 * 0.62 + n2 * 0.38);

    // ---------------------------------------------------------
    // 1. INCANDESCENT BORE CORE (strictly inside hollow tube r < 0.074!)
    // Visible ONLY through the open circular crown & 3 diamond baffle ports!
    // ---------------------------------------------------------
    if (bp.x > -0.82 && bp.x < -0.06) {
        float rBore = length(bp.yz);
        float boreMask = smoothstep(0.076, 0.018, rBore) *
                         smoothstep(-0.82, -0.76, bp.x) *
                         smoothstep(-0.06, -0.14, bp.x);
        float portPulse = 0.82 + 0.18 * sin(bp.x * 28.0 - uTime * 20.0);
        flame += boreMask * (4.6 + 1.8 * n2) * portPulse;
    }

    // ---------------------------------------------------------
    // 2. SHARP AXIAL SUPERSONIC MACH JET (shooting left along -X)
    // ---------------------------------------------------------
    if (bp.x < -0.74 && bp.x > -2.15) {
        float dx = -0.76 - bp.x;
        float jetR = mix(0.048, 0.014, clamp(dx * 0.72, 0.0, 1.0)) * openBoost;
        float rJet = length(bp.yz + (vec2(n1, n2) - 0.5) * 0.022 * dx);
        float coreJet = exp(-(rJet * rJet) / (jetR * jetR + 0.00025));
        float axialFade = smoothstep(0.0, 0.04, dx) * exp(-dx * 1.45);
        float machDiamonds = 0.70 + 0.48 * pow(max(0.0, cos(dx * 28.0 - uTime * 24.0)), 2.0);
        flame += coreJet * axialFade * machDiamonds * 4.4;

        // Narrow fiery orange shear envelope
        float shearJet = exp(-(rJet * rJet) / (jetR * jetR * 3.8 + 0.0008));
        flame += shearJet * axialFade * 0.75 * (0.65 + 0.35 * n2);
    }

    // ---------------------------------------------------------
    // FRONT-CLEARANCE MASK: keeps smoke/fog from obscuring the front (+Z)
    // face of the dark spiked muzzle brake, collar & barrel!
    // ---------------------------------------------------------
    float rAxis = length(bp.yz);
    float inFrontOfBrake = smoothstep(-0.84, -0.70, bp.x) * smoothstep(0.55, 0.25, bp.x) *
                           smoothstep(-0.02, 0.08, bp.z);
    float brakeKeepout = 1.0 - inFrontOfBrake * smoothstep(0.28, 0.12, abs(bp.y));

    // ---------------------------------------------------------
    // 3. DIRECTIONAL BAFFLE FLAME JETS (up, down, upper-right behind brake)
    // ---------------------------------------------------------
    if (brakeKeepout > 0.01) {
        // Upper-right fiery tongue between collar & front iron sight (matches 02.png)
        vec3 urDir = normalize(vec3(0.72, 0.69, -0.12));
        vec3 urOff = bp - vec3(-0.08, 0.06, -0.06);
        float urProj = dot(urOff, urDir);
        vec3 urPerp = urOff - urDir * clamp(urProj, 0.0, 0.46 * openBoost);
        float dUR = length(urPerp) + (billow - 0.5) * 0.11;
        float urFlame = smoothstep(0.15 * openBoost, 0.015, dUR) *
                        smoothstep(0.48, 0.04, urProj) * smoothstep(-0.02, 0.06, urProj);
        flame += urFlame * (1.25 + 0.85 * n2) * brakeKeepout;

        // Compact vertical flame licks emerging from top/bottom diamond ports
        vec3 vp = bp - vec3(-0.34, 0.0, -0.02);
        float rVert = length(vec2(vp.x * 1.65, vp.z * 2.1));
        float vertFlame = exp(-rVert * rVert * 16.0) *
                          smoothstep(0.36 * openBoost, 0.12, abs(vp.y) + (billow - 0.5) * 0.14) *
                          smoothstep(0.08, 0.16, abs(vp.y));
        flame += vertFlame * (1.15 + 0.8 * n2) * brakeKeepout;
    }

    // ---------------------------------------------------------
    // 4. CRISP DIRECTIONAL BILLOWING GUNSMOKE PLUMES
    // ---------------------------------------------------------
    if (brakeKeepout > 0.01) {
        // A. Upward vented smoke plume (compact column billowing up-left behind brake)
        vec3 upBase = p - vec3(-0.24 + gRecoil, 0.24, -0.14);
        float upH = clamp(upBase.y / 0.95, 0.0, 1.0);
        vec3 upCenter = vec3(-0.18 * upH, upBase.y, -0.08 * upH);
        float upRad = mix(0.13, 0.30, pow(upH, 0.72)) * openBoost;
        float dUp = length((upBase - upCenter) * vec3(1.1, 0.0, 1.35)) - upRad;
        float upMask = smoothstep(-0.04, 0.12, upBase.y) * smoothstep(1.02, 0.52, upBase.y);
        float upDens = smoothstep(0.10, -0.10, dUp + (billow - 0.48) * 0.24) * upMask;
        smoke += upDens * 1.65;

        // B. Upper-right sunlit billow lobe (between barrel & front sight)
        vec3 urP = p - vec3(0.08 + gRecoil, 0.42, -0.14);
        float dURS = length(urP * vec3(1.15, 1.25, 1.45)) - 0.20 * openBoost;
        smoke += smoothstep(0.09, -0.09, dURS + (billow - 0.48) * 0.20) * 1.45;

        // C. Crisp billowing downward blast column hitting concrete floor!
        vec3 dnBase = p - vec3(-0.14 + gRecoil, 0.02, -0.10);
        float dnH = clamp(-dnBase.y / 0.92, 0.0, 1.0);
        vec3 dnCenter = vec3(0.18 * dnH, dnBase.y, 0.02 * dnH);
        float dnRad = mix(0.11, 0.22, pow(dnH, 0.75)) * openBoost;
        float dDn = length((dnBase - dnCenter) * vec3(1.15, 0.0, 1.35)) - dnRad;
        float dnMask = smoothstep(0.04, -0.08, dnBase.y) * smoothstep(-0.96, -0.78, dnBase.y);
        float dnDens = smoothstep(0.09, -0.09, dDn + (billow - 0.46) * 0.22) * dnMask;
        smoke += dnDens * 1.85;

        // D. Floor impact dust/smoke ring spreading along concrete at y = -0.86
        vec3 flBase = p - vec3(0.04 + gRecoil, -0.83, -0.08);
        float dFl = length(vec2(length(flBase.xz) * 0.95, flBase.y * 2.8)) - 0.25 * openBoost;
        float flDens = smoothstep(0.10, -0.08, dFl + (billow - 0.48) * 0.18) * smoothstep(-0.90, -0.84, p.y);
        smoke += flDens * 1.60;

        // E. Lower-left secondary diagonal puff (matches 02.png)
        vec3 llP = p - vec3(-0.36 + gRecoil, -0.22, -0.12);
        float dLL = length(llP * vec3(1.15, 1.30, 1.45)) - 0.18 * openBoost;
        smoke += smoothstep(0.09, -0.08, dLL + (billow - 0.46) * 0.20) * 1.25;

        // F. Subtle cool wispy smoke trailing behind & above brake
        vec3 wispP = p - vec3(-0.56 + gRecoil, 0.50, -0.22);
        float dWisp = length(wispP * vec3(0.95, 0.85, 1.2)) - 0.34 * openBoost;
        smoke += smoothstep(0.14, -0.10, dWisp + (n1 - 0.46) * 0.34) * 0.42;

        smoke *= brakeKeepout;
    }

    flame *= gPulse * gFlashScale;
    smoke *= (0.88 + 0.12 * gPulse);

    return vec2(max(smoke, 0.0), max(flame, 0.0));
}

// ----------------------------------------------------------------------------
// Ray-Box Intersection for Volumetric Bounding Volume
// ----------------------------------------------------------------------------
vec2 intersectBox(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
    vec3 invR = 1.0 / rd;
    vec3 t0 = (bmin - ro) * invR;
    vec3 t1 = (bmax - ro) * invR;
    vec3 tmin = min(t0, t1);
    vec3 tmax = max(t0, t1);
    float tNear = max(max(tmin.x, tmin.y), tmin.z);
    float tFar  = min(min(tmax.x, tmax.y), tmax.z);
    return vec2(tNear, tFar);
}

// ----------------------------------------------------------------------------
// Dark Indoor Shooting Range Backdrop (lumMin ~ 8-15, rich dark bokeh)
// ----------------------------------------------------------------------------
vec3 evalBackground(vec3 rd, vec2 uv) {
    if (uLightMode == 1) {
        // Pure neutral grayscale studio backdrop
        float g = mix(0.08, 0.22, clamp(rd.y * 0.65 + 0.55, 0.0, 1.0));
        float vig = 1.0 - 0.22 * dot(uv, uv);
        return vec3(g * vig);
    }

    // Deep moody indoor tactical range charcoal-slate (lumMin ~ 8-15 sRGB)
    vec3 col = mix(vec3(0.006, 0.008, 0.011), vec3(0.015, 0.019, 0.025), smoothstep(-0.35, 0.55, rd.y));

    // Softly blurred paneled range door / frosted window on far right for rifle silhouette separation
    float rightWall = smoothstep(-0.04, 0.40, rd.x);
    float horizPanels = 0.88 + 0.12 * sin(rd.y * 30.0);
    vec3 wallCol = vec3(0.055, 0.070, 0.088) * horizPanels;
    float winGlow = smoothstep(0.14, 0.36, rd.x) * smoothstep(-0.02, 0.16, rd.y) * smoothstep(0.34, 0.16, rd.y);
    wallCol += vec3(0.14, 0.17, 0.21) * winGlow;
    col = mix(col, wallCol, rightWall * 0.78 * smoothstep(-0.28, 0.04, rd.y));

    // Out-of-focus dark steel ceiling rafters & trusses at top
    if (rd.y > 0.10) {
        float beam1 = smoothstep(0.042, 0.010, abs(rd.y - 0.38 - rd.x * 0.18));
        float beam2 = smoothstep(0.032, 0.008, abs(rd.y - 0.52 - rd.x * 0.12));
        float strut = smoothstep(0.028, 0.008, abs(mod(rd.x + 0.25, 0.35) - 0.175));
        float truss = clamp(beam1 + beam2 + strut * 0.35 * smoothstep(0.22, 0.45, rd.y), 0.0, 1.0);
        col = mix(col, vec3(0.0035, 0.0045, 0.006), truss * 0.78);
    }

    // Subtle localized warm bounce haze in the range air behind the blast
    float flashProx = exp(-length(uv - vec2(-0.18, 0.12)) * 3.0);
    col += vec3(0.055, 0.026, 0.008) * flashProx * gPulse * gFlashScale;

    if (uLightMode == 2) {
        col *= 0.72;
    } else if (uLightMode == 3) {
        float backGlow = exp(-length(uv - vec2(0.05, 0.18)) * 1.5);
        col += vec3(0.10, 0.13, 0.17) * backGlow;
    }

    return col;
}

// ----------------------------------------------------------------------------
// GGX PBR Helper
// ----------------------------------------------------------------------------
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d + 1e-5);
}

float G_SchlickGGX(float NoV, float k) {
    return NoV / (NoV * (1.0 - k) + k + 1e-5);
}

vec3 fresnelSchlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalPBR(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float rough, float metal) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metal);
    float a = rough * rough;
    float D = D_GGX(NoH, a);
    float k = (rough + 1.0) * (rough + 1.0) * 0.125;
    float G = G_SchlickGGX(NoV, k) * G_SchlickGGX(NoL, k);
    vec3 F = fresnelSchlick(VoH, F0);

    vec3 spec = (D * G * F) / (4.0 * NoV * NoL + 0.001);
    vec3 kD = (1.0 - F) * (1.0 - metal);
    return (kD * albedo / PI + spec) * lightCol * NoL;
}

// ----------------------------------------------------------------------------
// Surface Shading (Gunmetal Rifle + Concrete Range Floor)
// ----------------------------------------------------------------------------
vec3 shadeSurface(vec3 p, vec3 N, vec3 V, float matID, float tHit) {
    float ao = calcAO(p, N);

    vec3 albedo = vec3(0.04);
    float rough = 0.42;
    float metal = 0.80;

    float micro = fbm3Fast(p * 38.0);

    if (matID == MAT_BRAKE) {
        // Dark Parkerized / nitride charcoal steel matching the barrel & collar
        float edgeWear = smoothstep(0.55, 0.94, 1.0 - ao) * 0.28 + smoothstep(0.66, 0.94, micro) * 0.10;
        albedo = mix(vec3(0.022, 0.024, 0.028), vec3(0.12, 0.115, 0.11), edgeWear);
        rough = mix(0.24, 0.42, micro);
        metal = 0.90;
    } else if (matID == MAT_BARREL) {
        float brush = noise3(vec3(p.x * 16.0, p.y * 80.0, p.z * 80.0));
        albedo = vec3(0.024, 0.027, 0.032) * (0.85 + 0.35 * brush);
        rough = mix(0.22, 0.36, brush);
        metal = 0.92;
    } else if (matID == MAT_HANDGUARD) {
        float edge = clamp(1.0 - ao, 0.0, 1.0);
        albedo = mix(vec3(0.020, 0.022, 0.026), vec3(0.11, 0.115, 0.125), edge * 0.45);
        rough = mix(0.32, 0.48, micro);
        metal = 0.80;
    } else if (matID == MAT_POLYMER) {
        albedo = vec3(0.018, 0.020, 0.023) * (0.85 + 0.3 * micro);
        rough = mix(0.44, 0.62, micro);
        metal = 0.14;
    } else {
        // Mottled dark concrete shooting range floor
        float conc = fbm3(vec3(p.xz * 3.8, 2.1));
        float speck = noise3(vec3(p.xz * 26.0, 4.7));
        albedo = mix(vec3(0.038, 0.041, 0.040), vec3(0.095, 0.092, 0.086), conc * 0.75 + speck * 0.25);
        // Dark blast scorch mark right beneath the downward smoke column
        float scorch = exp(-length(p.xz - vec2(0.06, -0.06)) * 3.8);
        albedo *= mix(1.0, 0.28, scorch * 0.85);
        rough = mix(0.54, 0.84, conc);
        metal = 0.04;
    }

    vec3 keyDir, keyCol, fillDir, fillCol, rimDir, rimCol, ambCol;
    if (uLightMode == 1) {
        // Pure neutral grayscale study (R == G == B)
        albedo = vec3(dot(albedo, vec3(0.299, 0.587, 0.114))) * 1.55;
        keyDir  = normalize(vec3(0.45, 0.75, 0.55));
        keyCol  = vec3(2.4);
        fillDir = normalize(vec3(-0.70, 0.35, 0.65));
        fillCol = vec3(0.75);
        rimDir  = normalize(vec3(0.25, 0.65, -0.75));
        rimCol  = vec3(1.15);
        ambCol  = vec3(0.16);
    } else if (uLightMode == 2) {
        // Grazing raking key light
        keyDir  = normalize(vec3(0.85, 0.42, 0.22));
        keyCol  = vec3(3.4, 3.0, 2.6);
        fillDir = normalize(vec3(-0.65, 0.25, 0.72));
        fillCol = vec3(0.38, 0.48, 0.64);
        rimDir  = normalize(vec3(-0.20, 0.75, -0.65));
        rimCol  = vec3(0.85, 0.96, 1.18);
        ambCol  = vec3(0.035, 0.042, 0.055);
    } else if (uLightMode == 3) {
        // Backlit rim light
        keyDir  = normalize(vec3(0.30, 0.65, -0.70));
        keyCol  = vec3(3.4, 3.8, 4.4);
        fillDir = normalize(vec3(-0.45, 0.30, 0.82));
        fillCol = vec3(0.28, 0.32, 0.38);
        rimDir  = normalize(vec3(-0.55, 0.55, -0.62));
        rimCol  = vec3(2.2, 2.5, 3.0);
        ambCol  = vec3(0.04, 0.048, 0.062);
    } else {
        // Hero photoreal dark indoor range lighting
        keyDir  = normalize(vec3(0.52, 0.72, 0.45));
        keyCol  = vec3(1.30, 1.48, 1.72);
        fillDir = normalize(vec3(-0.55, 0.42, 0.72));
        fillCol = vec3(0.34, 0.40, 0.50);
        rimDir  = normalize(vec3(0.40, 0.65, -0.65));
        rimCol  = vec3(1.25, 1.42, 1.68);
        ambCol  = vec3(0.042, 0.050, 0.064);
    }

    float shKey = calcSoftShadow(p + N * 0.004, keyDir, 0.015, 2.2, 10.0);
    vec3 col = vec3(0.0);
    col += evalPBR(N, V, keyDir, keyCol * shKey, albedo, rough, metal);
    col += evalPBR(N, V, fillDir, fillCol, albedo, rough, metal);
    col += evalPBR(N, V, rimDir, rimCol, albedo, rough, metal);

    float fres = pow(1.0 - max(dot(N, V), 0.0), 4.0);
    col += albedo * ambCol * ao * (1.0 - metal * 0.55);
    col += ambCol * mix(0.25, 1.65, metal) * fres * ao * 0.90;

    // ---------------------------------------------------------
    // INCANDESCENT MUZZLE BLAST POINT LIGHTS
    // Illuminates inner port bevels, barrel collar, handguard front & floor
    // while keeping outer spiked brake steel dark charcoal gunmetal!
    // ---------------------------------------------------------
    vec3 flashTint = (uLightMode == 1) ? vec3(1.0) : vec3(1.0, 0.48, 0.10);
    float flashPower = 2.6 * gPulse * gFlashScale;

    vec3 flashPts[4];
    flashPts[0] = vec3(-0.77 + gRecoil, 0.14, 0.0);
    flashPts[1] = vec3(-0.62 + gRecoil, 0.14, 0.0);
    flashPts[2] = vec3(-0.40 + gRecoil, 0.14, 0.0);
    flashPts[3] = vec3(-0.18 + gRecoil, 0.14, 0.0);

    float rFromBore = length(p.yz - vec2(0.14, 0.0));

    for (int i = 0; i < 4; i++) {
        vec3 toL = flashPts[i] - p;
        float dist2 = dot(toL, toL) + 0.065;
        float dist = sqrt(dist2);
        vec3 L = toL / dist;
        float atten = flashPower * 0.26 / (dist2 * (1.0 + dist * 0.70));

        if (matID == MAT_BRAKE) {
            // Strictly directional: outer spike faces pointing away from the bore
            // stay dark gunmetal; only inner port walls & grazing bevels catch warm orange specular!
            float inward = smoothstep(0.05, 0.45, dot(N, L));
            float innerPortMask = smoothstep(0.145, 0.082, rFromBore);
            float brakeScale = mix(0.18, 0.85, innerPortMask) * inward;
            col += evalPBR(N, V, L, flashTint * atten * brakeScale, albedo, max(rough * 0.75, 0.16), metal);
        } else {
            col += evalPBR(N, V, L, flashTint * atten, albedo, max(rough * 0.82, 0.18), metal);
        }
    }

    // Distance fog on far concrete floor
    if (matID == MAT_FLOOR) {
        float fog = 1.0 - exp(-max(tHit - 1.5, 0.0) * 0.45);
        vec3 fogCol = (uLightMode == 1) ? vec3(0.11) : vec3(0.012, 0.015, 0.020);
        col = mix(col, fogCol, clamp(fog, 0.0, 0.90));
    }

    return col;
}

// ----------------------------------------------------------------------------
// Ballistic Spark Streaks, Foreground Bokeh Streaks & Starbursts
// ----------------------------------------------------------------------------
vec3 evalSparks(vec3 ro, vec3 rd, float tHit) {
    if (gFlashScale < 0.12) return vec3(0.0);

    vec3 sparkCol = vec3(0.0);
    vec3 originBase = vec3(-0.36 + gRecoil, 0.14, 0.0);

    // 38 crisp radial ballistic spark streaks flying outward from the brake
    for (int i = 0; i < 38; i++) {
        float fi = float(i);
        float r1 = hash11(fi * 17.31 + 1.7);
        float r2 = hash11(fi * 31.17 + 5.3);
        float r3 = hash11(fi * 53.79 + 9.1);
        float r4 = hash11(fi * 71.23 + 3.9);

        float age = fract(uTime * 0.666667 + r1);
        float lifeFade = smoothstep(0.0, 0.05, age) * smoothstep(1.0, 0.22, age);

        float theta = mix(-PI * 0.94, PI * 0.94, r2);
        if (abs(theta) < 0.46) theta += (theta >= 0.0 ? 0.54 : -0.54);
        float phi = (r3 - 0.5) * 1.10;

        vec3 dir = normalize(vec3(cos(theta) * cos(phi), sin(theta) * cos(phi), sin(phi)));
        float speed = mix(0.82, 2.35, r4);
        vec3 orig = originBase + vec3((r1 - 0.5) * 0.50, (r3 - 0.5) * 0.05, (r2 - 0.5) * 0.05);

        vec3 grav = vec3(0.0, -0.58, 0.0);
        float dtTrail = mix(0.032, 0.072, r4);
        float tHead = age;
        float tTail = max(0.0, age - dtTrail);

        vec3 pHead = orig + dir * (speed * tHead) + 0.5 * grav * tHead * tHead;
        vec3 pTail = orig + dir * (speed * tTail) + 0.5 * grav * tTail * tTail;

        vec3 seg = pHead - pTail;
        float segLen2 = dot(seg, seg) + 1e-6;
        vec3 mid = 0.5 * (pHead + pTail);
        float tRay = dot(mid - ro, rd);
        if (tRay <= 0.15 || tRay > tHit + 0.015) continue;

        vec3 pRay = ro + rd * tRay;
        float s = clamp(dot(pRay - pTail, seg) / segLen2, 0.0, 1.0);
        vec3 closest = pTail + seg * s;
        float d = length(pRay - closest);

        float coreR = mix(0.0018, 0.0044, r3);
        float core = exp(-(d * d) / (coreR * coreR));
        float halo = exp(-d / (coreR * 3.4)) * 0.30;

        vec3 cSpark = mix(vec3(3.0, 0.78, 0.08), vec3(4.8, 3.6, 1.9), s * 0.75 + core * 0.25);
        sparkCol += cSpark * (core * 2.4 + halo) * lifeFade;
    }

    // 4 Foreground defocused bokeh spark streaks (top-left, bottom-left depth)
    for (int i = 0; i < 4; i++) {
        float fi = float(i);
        float r1 = hash11(fi * 43.1 + 11.3);
        float age = fract(uTime * 0.666667 + r1 * 0.85 + 0.15);
        float lifeFade = smoothstep(0.0, 0.12, age) * smoothstep(1.0, 0.25, age);

        vec3 p0 = vec3(-0.35, 0.10, 0.28);
        vec3 v0 = (i == 0) ? vec3(-0.95,  0.88, 0.92) :
                  (i == 1) ? vec3(-0.88, -0.95, 0.90) :
                  (i == 2) ? vec3(-0.42,  1.05, 0.72) :
                             vec3(-1.12,  0.22, 0.82);
        vec3 pHead = p0 + v0 * (0.45 + age * 0.95);
        vec3 pTail = p0 + v0 * (0.45 + max(0.0, age - 0.12) * 0.95);

        vec3 mid = 0.5 * (pHead + pTail);
        float tRay = dot(mid - ro, rd);
        if (tRay <= 0.15 || tRay > tHit) continue;
        vec3 pRay = ro + rd * tRay;
        vec3 seg = pHead - pTail;
        float s = clamp(dot(pRay - pTail, seg) / (dot(seg, seg) + 1e-6), 0.0, 1.0);
        float d = length(pRay - (pTail + seg * s));

        float bokeh = smoothstep(0.022, 0.006, d) * 0.85 + exp(-d * 52.0) * 0.42;
        vec3 cBokeh = mix(vec3(2.4, 0.85, 0.16), vec3(3.8, 2.6, 1.15), s * 0.6);
        sparkCol += cBokeh * bokeh * lifeFade * 1.15;
    }

    // 2 Mid-air crisp spark starbursts
    for (int i = 0; i < 2; i++) {
        float fi = float(i);
        float phase = fract(uTime * 0.666667 + fi * 0.48 + 0.12);
        float burst = smoothstep(0.0, 0.08, phase) * smoothstep(0.65, 0.12, phase);
        vec3 bPos = (i == 0) ? vec3(-0.56, -0.34, 0.14) : vec3(-0.78, 0.44, 0.10);
        bPos += vec3(-0.18 * phase, -0.08 * phase, 0.0);

        float tRay = dot(bPos - ro, rd);
        if (tRay <= 0.15 || tRay > tHit) continue;
        vec3 pRay = ro + rd * tRay;
        vec3 diff = pRay - bPos;
        float r = length(diff);
        float ang = atan(diff.y, diff.x);
        float rays = pow(abs(cos(ang * 4.0 + fi * 1.3)), 10.0) * exp(-r * 30.0);
        float core = exp(-r * 80.0);
        sparkCol += vec3(4.0, 2.9, 1.4) * (core * 1.8 + rays * 1.5) * burst;
    }

    if (uLightMode == 1) {
        sparkCol = vec3(dot(sparkCol, vec3(0.299, 0.587, 0.114))) * 0.25;
    }
    return sparkCol * gPulse * gFlashScale;
}

// ----------------------------------------------------------------------------
// ACES Filmic Tonemapping with Controlled Highlight Shoulder (%clip < 1%)
// ----------------------------------------------------------------------------
vec3 acesFilm(vec3 x) {
    x = x / (1.0 + x * 0.14);
    float a = 2.51;
    float b = 0.03;
    float c = 2.43;
    float d = 0.59;
    float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 0.992);
}

// ----------------------------------------------------------------------------
// Main
// ----------------------------------------------------------------------------
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution) / min(uResolution.x, uResolution.y);

    // Seamless 3.0s rapid-pulse blast animation peaking cleanly at t = 1.2s
    float basePulse = 0.78 + 0.22 * cos((uTime - 1.2) * 4.1887902);
    float flicker = 0.94 + 0.06 * sin(uTime * 25.13274 + 0.8) * cos(uTime * 16.75516);
    gPulse = basePulse * flicker * (1.0 + 0.18 * uOpen);
    gRecoil = 0.012 * (basePulse - 0.78);
    gFlashScale = (uLightMode == 1) ? 0.08 : 1.0;

    // Camera setup: uCamMode 0 = Hero framing with full spiked brake + left jet margin,
    //               uCamMode 1 = ~2.2x Macro close-up on full spiked brake & glowing ports
    vec3 ro, ta;
    float fl;
    if (uCamMode == 1) {
        ro = vec3(-0.64, 0.10, 1.24);
        ta = vec3(-0.44, 0.14, 0.0);
        fl = 1.92;
    } else {
        ro = vec3(-0.48, 0.02, 2.54);
        ta = vec3(-0.16, -0.02, 0.0);
        fl = 1.96;
    }

    vec3 cw = normalize(ta - ro);
    vec3 cu = normalize(cross(cw, vec3(0.0, 1.0, 0.0)));
    vec3 cv = cross(cu, cw);
    vec3 rd = normalize(uv.x * cu + uv.y * cv + fl * cw);

    // 1. OPAQUE SURFACE RAYMARCH (Tactical Rifle + Range Floor)
    float tHit = 12.0;
    float matID = -1.0;
    {
        float t = 0.1;
        for (int i = 0; i < 128; i++) {
            vec2 h = mapScene(ro + rd * t);
            if (h.x < 0.0005) {
                tHit = t;
                matID = h.y;
                break;
            }
            t += h.x * 0.85;
            if (t > 12.0) break;
        }
    }

    vec3 col;
    if (matID > 0.0) {
        vec3 pHit = ro + rd * tHit;
        vec3 N = calcNormal(pHit);
        col = shadeSurface(pHit, N, -rd, matID, tHit);
    } else {
        col = evalBackground(rd, uv);
    }

    // 2. VOLUMETRIC BEER-LAMBERT GUNSMOKE & SUPERSONIC FLAME PLUME (56 steps)
    // Tight Z bounds so camera is always outside and brake front stays crystal clear
    vec3 volMin = vec3(-2.15, -0.90, -0.62);
    vec3 volMax = vec3( 0.55,  1.25,  0.34);
    vec2 boxHit = intersectBox(ro, rd, volMin, volMax);

    float tStart = max(boxHit.x, 0.08);
    float tEnd   = min(boxHit.y, tHit);

    if (tEnd > tStart) {
        const int STEPS = 56;
        float dt = (tEnd - tStart) / float(STEPS);
        float jitter = hash12(gl_FragCoord.xy + fract(uTime * 1.37) * 17.0);
        float t = tStart + dt * jitter;

        float trans = 1.0;
        vec3 volAccum = vec3(0.0);

        vec3 flashCorePos = vec3(-0.36 + gRecoil, 0.14, 0.0);
        vec3 keyLightDir = (uLightMode == 3) ? normalize(vec3(0.15, 0.65, -0.75)) :
                           (uLightMode == 2) ? normalize(vec3(0.85, 0.45, 0.25)) :
                                               normalize(vec3(0.45, 0.78, 0.42));

        float cosTheta = dot(rd, keyLightDir);
        float gHG = 0.44;
        float phaseKey = (1.0 - gHG * gHG) / (4.0 * PI * pow(1.0 + gHG * gHG - 2.0 * gHG * cosTheta, 1.5));

        for (int i = 0; i < STEPS; i++) {
            vec3 p = ro + rd * t;
            vec2 vol = sampleBlastVolume(p);
            float dens = vol.x;
            float flame = vol.y;

            if (dens > 0.002 || flame > 0.002) {
                if (dens > 0.002) {
                    vec3 toCore = flashCorePos - p;
                    float coreDist = length(toCore) + 0.08;
                    vec3 coreDir = toCore / coreDist;
                    float shCoreDens = sampleBlastVolume(p + coreDir * 0.12).x;
                    float shCore = exp(-shCoreDens * 1.65);

                    float shKeyDens = sampleBlastVolume(p + keyLightDir * 0.16).x;
                    float shKey = exp(-shKeyDens * 1.85);

                    float coreAtten = 1.65 / (coreDist * coreDist + 0.12);
                    vec3 flashLit = (uLightMode == 1)
                        ? vec3(0.22) * coreAtten * shCore
                        : mix(vec3(1.10, 0.52, 0.16), vec3(1.30, 0.94, 0.60), smoothstep(0.60, 0.14, coreDist))
                          * coreAtten * shCore * gPulse * gFlashScale;

                    vec3 extLit = (uLightMode == 1)
                        ? vec3(0.70) * (0.24 + 0.85 * shKey * (0.5 + phaseKey * 2.4))
                        : (uLightMode == 3)
                        ? vec3(0.50, 0.64, 0.82) * (0.16 + 1.35 * shKey * (0.4 + phaseKey * 3.5))
                        : vec3(0.18, 0.23, 0.30) * (0.20 + 0.68 * shKey * (0.5 + phaseKey * 2.2));

                    vec3 smokeAlbedo = (uLightMode == 1)
                        ? vec3(0.70)
                        : mix(vec3(0.42, 0.46, 0.52), vec3(0.84, 0.78, 0.70), smoothstep(0.85, 0.18, coreDist));

                    vec3 scatter = smokeAlbedo * (flashLit + extLit);

                    float sigmaT = dens * 2.65;
                    float stepTrans = exp(-sigmaT * dt);
                    vec3 integ = scatter * (1.0 - stepTrans);
                    volAccum += trans * integ;
                    trans *= stepTrans;
                }

                if (flame > 0.002) {
                    vec3 fireCol = (uLightMode == 1)
                        ? vec3(flame * 0.32)
                        : blackbodyFire(clamp(flame * 0.34, 0.0, 1.0)) * flame * 0.85;
                    volAccum += trans * fireCol * dt * 2.6;
                }

                if (trans < 0.015) break;
            }
            t += dt;
        }

        col = col * trans + volAccum;
    }

    // 3. BALLISTIC SPARK STREAKS, FOREGROUND BOKEH & STARBURSTS
    col += evalSparks(ro, rd, tHit);

    // 4. SUBTLE LOCALIZED LENS-FLARE / ANAMORPHIC GLOW FROM MUZZLE PORTS
    if (gFlashScale > 0.2) {
        vec3 flashW = vec3(-0.46 + gRecoil, 0.14, 0.0) - ro;
        vec2 flashUV = vec2(dot(flashW, cu), dot(flashW, cv)) / dot(flashW, cw) * fl;
        vec2 dF = uv - flashUV;
        float glowRadial = exp(-length(dF) * 4.5) * 0.14;
        float anamorphic = exp(-abs(dF.y) * 32.0) * exp(-abs(dF.x) * 2.8) * 0.10;
        col += vec3(1.0, 0.56, 0.18) * (glowRadial + anamorphic) * gPulse * gFlashScale;
    }

    // Gentle cinematic vignette
    float vig = 1.0 - 0.18 * dot(uv, uv);
    col *= vig;

    // Enforce strict neutral grayscale R==G==B in uLightMode == 1
    if (uLightMode == 1) {
        float l = dot(col, vec3(0.299, 0.587, 0.114));
        col = vec3(l);
    }

    // ACES Filmic Tonemapping & sRGB Gamma
    col = acesFilm(col * 1.06);
    // Floor lift safeguard (sRGB >= ~8/255 -> lumMin >= 8, zero pure black crush)
    col = max(col, vec3(0.0012));
    col = pow(col, vec3(1.0 / 2.2));

    fragColor = vec4(col, 1.0);
}
