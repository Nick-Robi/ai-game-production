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
// Constants & Rig Parameters
// ============================================================================
const float PI        = 3.14159265359;
const float TAU       = 6.28318530718;

const float AXIS_Y    = 0.72;   // Height of torsion bar centerline above bench
const float SPAN_HALF = 1.28;   // Half-length of exposed thin-walled tube
const float TUBE_R0   = 0.34;   // Nominal outer radius of hollow tube
const float TUBE_WALL = 0.032;  // Thin wall thickness

// Material IDs
const int MAT_TUBE    = 1;      // Brushed brass / aluminum thin-walled tube
const int MAT_CHUCK   = 2;      // Machined gunmetal steel chuck & collet
const int MAT_PEDESTAL= 3;      // Dark anodized cast-iron stanchions & rail
const int MAT_STEEL   = 4;      // Bright turned stainless fasteners & vernier ring

// ============================================================================
// Math & Utility Helpers
// ============================================================================
mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float smin(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

float sdBox(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdCylinderX(vec3 p, float r, float h) {
    vec2 d = abs(vec2(length(p.yz), p.x)) - vec2(r, h);
    return min(max(d.x, d.y), 0.0) + length(max(d, 0.0));
}

float sdCappedTorusX(vec3 p, float rMajor, float rMinor) {
    vec2 q = vec2(length(p.yz) - rMajor, p.x);
    return length(q) - rMinor;
}

// ============================================================================
// Torsion State (driven by uOpen 0..1)
// ============================================================================
float getOpen() {
    return clamp(uOpen, 0.0, 1.0);
}

float getTwistAngle() {
    float o = getOpen();
    return mix(0.28, 1.65, o) + 0.025 * sin(uTime * 0.7);
}

float getBuckleAmp() {
    float o = getOpen();
    // Smooth onset past torsional buckling threshold, crisp deep lobes toward 1.0
    float t = smoothstep(0.0, 1.0, o);
    return mix(0.014, 0.072, pow(t, 0.85));
}

// ============================================================================
// Hero Geometry SDFs
// ============================================================================

// Clamped-clamped torsional buckling envelope: zero value and zero slope at +/-SPAN_HALF
float buckleEnvelope(float x) {
    float u = clamp(x / SPAN_HALF, -1.0, 1.0);
    float c = 0.5 + 0.5 * cos(PI * u);
    return c * c;
}

// Thin-walled hollow tube with 45-degree diagonal helical shear wrinkles
float sdBuckledTube(vec3 p) {
    vec3 q = p - vec3(0.0, AXIS_Y, 0.0);
    float r = length(q.yz);
    float ax = abs(q.x);

    // Bounding cylinder quick reject for speed outside tube neighborhood
    float bound = max(r - (TUBE_R0 + 0.16), ax - (SPAN_HALF + 0.22));
    if (bound > 0.18) return bound;

    float theta = atan(q.z, q.y);
    float env = buckleEnvelope(q.x);
    float amp = getBuckleAmp();
    float twist = getTwistAngle();

    // 45-degree helical buckling mode:
    // Circumferential wave number N = 6, axial wave number k_x = N / R0 -> 45-deg helix
    const float N_LOBES = 6.0;
    float kx = N_LOBES / TUBE_R0;

    // Subtle twist progression along the span shifts helical phase smoothly
    float phase = N_LOBES * theta + kx * q.x - 0.55 * twist * (q.x / SPAN_HALF);

    // Thin-shell compression buckling profile: crisp folded crests, broader concave troughs
    float wave = cos(phase) + 0.24 * cos(2.0 * phase) - 0.05 * cos(3.0 * phase);

    // Slight secondary longitudinal modulation near transitions
    float secondary = 0.08 * cos(2.0 * N_LOBES * theta + 2.0 * kx * q.x + 0.6);

    // Mean-radius radial contraction under heavy twist
    float rMean = TUBE_R0 - 0.22 * amp * env;
    float rSurf = rMean + amp * env * (wave + secondary);

    // Thin-walled hollow cylindrical shell
    float dShell = abs(r - rSurf) - 0.5 * TUBE_WALL;

    // Trim tube slightly inside the chucks so clamped ends seat cleanly
    float dCap = ax - (SPAN_HALF + 0.16);
    float d = max(dShell, dCap);

    // Conservative Lipschitz factor for helical slope
    return d * 0.46;
}

// Machined 3-jaw / 6-flute collet chuck (left = fixed, right = rotated by twist)
float sdChuckAssembly(vec3 p, float side) {
    // side = -1.0 (left fixed headstock), +1.0 (right rotating torque head)
    vec3 q = p - vec3(side * (SPAN_HALF + 0.28), AXIS_Y, 0.0);
    q.x *= side; // local +x points outward away from center span

    float rot = (side > 0.0) ? getTwistAngle() : 0.0;
    vec3 qr = q;
    qr.yz = rot2(rot) * qr.yz;

    // 1. Nose collet clamping directly onto circular tube end (x in [-0.30, -0.08])
    float dNose = sdCylinderX(qr - vec3(-0.20, 0.0, 0.0), TUBE_R0 + 0.068, 0.12) - 0.014;
    // Tapered chamfer toward tube
    float rCyl = length(qr.yz);
    float dTaper = (rCyl - (TUBE_R0 + 0.078) - (qr.x + 0.20) * 0.35) * 0.94;
    dNose = max(dNose, dTaper);

    // 2. Main machined chuck drum (x in [-0.10, 0.24])
    float dBody = sdCylinderX(qr - vec3(0.08, 0.0, 0.0), 0.50, 0.18) - 0.016;

    // 6 radial machined grip flutes around chuck perimeter
    float ang = atan(qr.z, qr.y);
    float sector = mod(ang + PI / 6.0, TAU / 6.0) - PI / 6.0;
    vec3 qFlute = vec3(qr.x - 0.08, rCyl * cos(sector), rCyl * sin(sector));
    float dFlute = sdCylinderX(qFlute - vec3(0.0, 0.515, 0.0), 0.055, 0.14);
    dBody = max(dBody, -dFlute);

    // Circumferential relief grooves on chuck drum
    float groove1 = abs(qr.x - 0.02) - 0.012;
    float groove2 = abs(qr.x - 0.14) - 0.012;
    float dGroove = max(min(groove1, groove2), -(rCyl - 0.488));
    dBody = max(dBody, -dGroove);

    // 3. Rear stepped spindle boss (x in [0.22, 0.42])
    float dSpindle = sdCylinderX(qr - vec3(0.32, 0.0, 0.0), 0.36, 0.11) - 0.012;

    // Hollow through-bore on outer end (revealing precision hollow rig construction)
    float dBore = sdCylinderX(qr - vec3(0.36, 0.0, 0.0), 0.21, 0.18);
    dSpindle = max(dSpindle, -dBore);

    // 4. 3 Clamping jaw lugs on nose face
    float jawSec = mod(ang + PI / 3.0, TAU / 3.0) - PI / 3.0;
    vec3 qJaw = vec3(qr.x + 0.16, rCyl * cos(jawSec) - (TUBE_R0 + 0.085), rCyl * sin(jawSec));
    float dJaws = sdRoundBox(qJaw, vec3(0.085, 0.045, 0.062), 0.010);

    float d = min(dNose, dBody);
    d = min(d, dSpindle);
    d = smin(d, dJaws, 0.012);
    return d;
}

// Bright stainless vernier degree collar & clamping bolts on chucks
float sdSteelHardware(vec3 p) {
    float d = 1e5;

    for (int s = 0; s < 2; s++) {
        float side = (s == 0) ? -1.0 : 1.0;
        vec3 q = p - vec3(side * (SPAN_HALF + 0.28), AXIS_Y, 0.0);
        q.x *= side;
        float rot = (side > 0.0) ? getTwistAngle() : 0.0;
        vec3 qr = q;
        qr.yz = rot2(rot) * qr.yz;

        // Precision stainless index/vernier ring between nose and chuck body
        float dRing = sdCappedTorusX(qr - vec3(-0.095, 0.0, 0.0), 0.495, 0.018);
        d = min(d, dRing);

        // 6 socket-head cap bolts on outer face of chuck
        float ang = atan(qr.z, qr.y);
        float rCyl = length(qr.yz);
        float bSec = mod(ang + PI / 6.0, TAU / 6.0) - PI / 6.0;
        vec3 qBolt = vec3(qr.x - 0.265, rCyl * cos(bSec) - 0.425, rCyl * sin(bSec));
        float dBolt = sdCylinderX(qBolt, 0.026, 0.016) - 0.004;
        d = min(d, dBolt);

        // Pedestal anchor bolts on base feet (2 per side, front & back)
        vec3 qp = p - vec3(side * (SPAN_HALF + 0.52), 0.105, 0.0);
        qp.z = abs(qp.z) - 0.47;
        vec2 fb = abs(vec2(length(qp.xz), qp.y)) - vec2(0.032, 0.018);
        float dFootBolt = min(max(fb.x, fb.y), 0.0) + length(max(fb, 0.0)) - 0.004;
        d = min(d, dFootBolt);
    }

    return d;
}

// Heavy cast-iron / anodized pillow-block pedestals and precision base bed rail
float sdPedestalsAndRail(vec3 p) {
    // Symmetric X for left & right bearing stanchions
    vec3 q = vec3(abs(p.x) - (SPAN_HALF + 0.56), p.y, p.z);

    // Lower flanged foot resting cleanly on bench y = 0.0
    float dFoot = sdRoundBox(q - vec3(0.0, 0.055, 0.0), vec3(0.24, 0.045, 0.56), 0.010);

    // Vertical bearing housing pillar supporting the chuck spindle
    float dPillar = sdRoundBox(q - vec3(0.06, 0.40, 0.0), vec3(0.16, 0.34, 0.34), 0.016);

    // Rounded pillow-block bearing cap around axis
    float dCap = sdCylinderX(q - vec3(0.06, AXIS_Y, 0.0), 0.385, 0.165) - 0.014;
    // Inner bore clearance for spindle
    float dClear = sdCylinderX(q - vec3(0.06, AXIS_Y, 0.0), 0.355, 0.22);
    float dHousing = max(smin(dPillar, dCap, 0.025), -dClear);

    float dStanchion = smin(dFoot, dHousing, 0.02);

    // Precision machined optical/test-rig base rail connecting the two stanchions
    float dRail = sdRoundBox(p - vec3(0.0, 0.045, 0.0), vec3(SPAN_HALF + 0.52, 0.035, 0.30), 0.010);
    // Longitudinal T-slot channels in the base rail
    float dSlot = sdBox(vec3(p.x, p.y - 0.082, abs(p.z) - 0.14), vec3(SPAN_HALF + 0.22, 0.018, 0.028));
    dRail = max(dRail, -dSlot);

    return min(dStanchion, dRail);
}

// Combined Hero SDF (distance only, for fast marching & soft shadows)
float mapHero(vec3 p) {
    float d = sdBuckledTube(p);
    d = min(d, sdChuckAssembly(p, -1.0));
    d = min(d, sdChuckAssembly(p,  1.0));
    d = min(d, sdPedestalsAndRail(p));
    d = min(d, sdSteelHardware(p));
    return d;
}

// Full Scene SDF (hero + studio bench plane at y = 0)
float mapScene(vec3 p) {
    return min(mapHero(p), p.y);
}

// Material ID lookup at a hero surface point
int getHeroMaterial(vec3 p) {
    float dTube = sdBuckledTube(p);
    float dChuck = min(sdChuckAssembly(p, -1.0), sdChuckAssembly(p, 1.0));
    float dPed = sdPedestalsAndRail(p);
    float dSteel = sdSteelHardware(p);

    float dMin = dTube;
    int mat = MAT_TUBE;
    if (dChuck < dMin) { dMin = dChuck; mat = MAT_CHUCK; }
    if (dPed   < dMin) { dMin = dPed;   mat = MAT_PEDESTAL; }
    if (dSteel < dMin) { dMin = dSteel; mat = MAT_STEEL; }
    return mat;
}

// ============================================================================
// Normals, Soft Shadow & Ambient Occlusion
// ============================================================================

// Zero-bug rule (1): Unit-weight tetrahedral normals
vec3 calcNormal(vec3 p) {
    const float e = 0.00075;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapScene(p + k.xyy * e) +
        k.yyx * mapScene(p + k.yyx * e) +
        k.yxy * mapScene(p + k.yxy * e) +
        k.xxx * mapScene(p + k.xxx * e)
    );
}

// Zero-bug rule (3): Clean hero-only soft shadow (no ph!), tMin=0.025, step max(h,0.015)
float softShadow(vec3 ro, vec3 rd, float tMax, float k) {
    float res = 1.0;
    float t = 0.025;
    for (int i = 0; i < 48; i++) {
        float h = mapHero(ro + rd * t);
        if (h < 0.0005) return 0.0;
        res = min(res, k * h / t);
        t += max(h, 0.015);
        if (t > tMax) break;
    }
    return clamp(res, 0.0, 1.0);
}

float calcAO(vec3 p, vec3 n) {
    float occ = 0.0;
    float sca = 1.0;
    for (int i = 0; i < 5; i++) {
        float h = 0.018 + 0.075 * float(i);
        float d = mapScene(p + h * n);
        occ += (h - d) * sca;
        sca *= 0.68;
    }
    return clamp(1.0 - 2.4 * occ, 0.12, 1.0);
}

// ============================================================================
// Studio Lighting & Environment (Softboxes + Negative-Fill Flags)
// ============================================================================
vec3 evalStudioEnv(vec3 rd, int mode) {
    // Base studio cyclorama gradient (never pure black, keeps darks cleanly above 0)
    float up = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 baseCol = mix(vec3(0.055, 0.058, 0.064), vec3(0.115, 0.122, 0.135), smoothstep(0.3, 0.9, up));

    // Overhead elongated strip softbox along X — sweeps cleanly across every 45-deg helical ridge
    float topMask = smoothstep(0.42, 0.68, rd.y) * smoothstep(0.62, 0.18, abs(rd.z)) * smoothstep(0.92, 0.35, abs(rd.x));
    // Softbox edge falloff & subtle diffuser warmth
    vec3 topSoftbox = vec3(1.05, 0.98, 0.90) * 3.1 * topMask;

    // Front-left key softbox
    vec3 keyDir = normalize(vec3(-0.55, 0.58, 0.60));
    float keyDot = max(dot(rd, keyDir), 0.0);
    float keyBox = smoothstep(0.76, 0.92, keyDot);
    vec3 keySoftbox = vec3(1.06, 0.97, 0.86) * 2.8 * keyBox;

    // Cool right rim / fill strip
    vec3 fillDir = normalize(vec3(0.78, 0.34, 0.48));
    float fillBox = smoothstep(0.80, 0.94, max(dot(rd, fillDir), 0.0));
    vec3 fillSoftbox = vec3(0.84, 0.92, 1.05) * 1.75 * fillBox;

    // Rear rim strip for specular edge separation
    vec3 rimDir = normalize(vec3(0.15, 0.45, -0.88));
    float rimBox = smoothstep(0.74, 0.91, max(dot(rd, rimDir), 0.0));
    vec3 rimSoftbox = vec3(0.94, 0.97, 1.04) * 2.2 * rimBox;

    vec3 env = baseCol;

    if (mode == 0) {
        // Hero studio lighting
        env += topSoftbox + keySoftbox + fillSoftbox + rimSoftbox * 0.75;
    } else if (mode == 1) {
        // Pure neutral grayscale studio
        float lum = dot(baseCol + topSoftbox + keySoftbox + fillSoftbox + rimSoftbox * 0.75, vec3(0.2126, 0.7152, 0.0722));
        env = vec3(lum);
    } else if (mode == 2) {
        // Grazing raking light along the tube axis to carve helical ridge relief
        vec3 grazeDir = normalize(vec3(-0.92, 0.24, 0.30));
        float gBox = smoothstep(0.80, 0.95, max(dot(rd, grazeDir), 0.0));
        vec3 grazeSoftbox = vec3(1.08, 0.96, 0.82) * 3.6 * gBox;
        env += grazeSoftbox + topSoftbox * 0.45 + fillSoftbox * 0.35 + rimSoftbox * 0.55;
    } else {
        // Backlit studio (mode == 3)
        vec3 backDir = normalize(vec3(0.0, 0.36, -0.93));
        float bBox = smoothstep(0.62, 0.88, max(dot(rd, backDir), 0.0));
        vec3 backSoftbox = vec3(1.04, 0.98, 0.92) * 4.0 * bBox;
        env += backSoftbox + topSoftbox * 0.65 + fillSoftbox * 0.30;
    }

    // Negative-fill flags (matte black studio gobos flanking the softboxes for crisp metallic contrast)
    float negFlag1 = smoothstep(0.86, 0.95, max(dot(rd, normalize(vec3(0.22, 0.16, 0.96))), 0.0));
    float negFlag2 = smoothstep(0.85, 0.95, max(dot(rd, normalize(vec3(-0.78, 0.08, 0.62))), 0.0));
    float negFlag3 = smoothstep(0.88, 0.96, max(dot(rd, normalize(vec3(0.0, 0.82, 0.57))), 0.0));
    float flagAtten = 1.0 - 0.82 * clamp(negFlag1 + negFlag2 + negFlag3, 0.0, 1.0);
    env *= mix(1.0, flagAtten, smoothstep(-0.05, 0.15, rd.y));

    // Subtle bench bounce in lower hemisphere
    if (rd.y < 0.0) {
        float floorFade = smoothstep(0.0, -0.65, rd.y);
        vec3 bounce = (mode == 1) ? vec3(0.07) : vec3(0.075, 0.072, 0.068);
        env = mix(env, bounce, floorFade * 0.85);
    }

    return env;
}

// ============================================================================
// PBR GGX Shading
// ============================================================================
float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * NoH) * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
}

float G_Smith(float NoV, float NoL, float r) {
    float k = (r + 1.0);
    k = (k * k) * 0.125;
    float gV = NoV / (NoV * (1.0 - k) + k);
    float gL = NoL / (NoL * (1.0 - k) + k);
    return gV * gL;
}

vec3 F_Schlick(float cosTheta, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
}

vec3 evalDirectLight(vec3 N, vec3 V, vec3 L, vec3 lightCol, vec3 albedo, float metallic, float rough, float shadow) {
    vec3 H = normalize(V + L);
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0001) return vec3(0.0);

    float NoV = max(dot(N, V), 0.001);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);

    vec3 F0 = mix(vec3(0.04), albedo, metallic);
    float a = max(rough * rough, 0.008);

    float D = D_GGX(NoH, a);
    float G = G_Smith(NoV, NoL, rough);
    vec3  F = F_Schlick(VoH, F0);

    vec3 kD = (1.0 - F) * (1.0 - metallic);
    vec3 diff = kD * albedo / PI;
    vec3 spec = (D * G * F) / max(4.0 * NoV * NoL, 0.001);

    return (diff + spec) * lightCol * NoL * shadow;
}

// ============================================================================
// Material & Surface Detail Evaluation
// ============================================================================
void getMaterial(vec3 p, inout vec3 N, bool isBench, int mode, out vec3 albedo, out float metallic, out float rough) {
    if (isBench) {
        // Precision matte dark-slate / cast studio bench with subtle machined grid grain
        float grain = noise2(p.xz * 26.0) * 0.5 + noise2(p.xz * 95.0) * 0.5;
        float fineLines = sin(p.x * 180.0) * 0.5 + 0.5;
        albedo = vec3(0.115, 0.120, 0.128) * (0.92 + 0.14 * grain);
        // Subtle studio reference rule line near front edge
        float ruleLine = smoothstep(0.006, 0.001, abs(abs(p.z) - 0.72));
        albedo = mix(albedo, vec3(0.22, 0.225, 0.235), ruleLine * 0.35);
        metallic = 0.08;
        rough = clamp(0.54 + 0.14 * grain - 0.04 * fineLines, 0.35, 0.78);
    } else {
        int mat = getHeroMaterial(p);

        if (mat == MAT_TUBE) {
            // Brushed champagne-brass / aluminum hollow tube
            vec3 q = p - vec3(0.0, AXIS_Y, 0.0);
            float theta = atan(q.z, q.y);
            float twist = getTwistAngle();
            // Brushed lathe micro-grooves follow the twisted material coordinates
            float thetaTwisted = theta - twist * (q.x / SPAN_HALF) * 0.5;
            float brush1 = noise2(vec2(q.x * 165.0, thetaTwisted * 14.0));
            float brush2 = noise2(vec2(q.x * 380.0, thetaTwisted * 28.0));
            float brush = brush1 * 0.65 + brush2 * 0.35;

            // Subtle axial stress sheen along buckled ridges
            float env = buckleEnvelope(q.x);
            vec3 brassCol = vec3(0.87, 0.73, 0.48);
            vec3 alumTint = vec3(0.84, 0.85, 0.87);
            albedo = mix(brassCol, alumTint, 0.16 + 0.08 * brush);
            albedo *= (0.94 + 0.10 * brush);

            metallic = 0.94;
            rough = clamp(0.19 + 0.11 * brush - 0.03 * env, 0.13, 0.34);

            // Micro-anisotropic normal perturbation along lathe brush direction
            vec3 tangX = normalize(vec3(1.0, 0.0, 0.0) - N * N.x);
            N = normalize(N + tangX * ((brush - 0.5) * 0.045));
        } else if (mat == MAT_CHUCK) {
            // Machined satin gunmetal steel chuck
            vec3 q = p - vec3(0.0, AXIS_Y, 0.0);
            float lathe = noise2(vec2(q.x * 220.0, atan(q.z, q.y) * 18.0));
            albedo = vec3(0.32, 0.34, 0.37) * (0.90 + 0.18 * lathe);
            metallic = 0.88;
            rough = clamp(0.28 + 0.12 * lathe, 0.20, 0.46);
        } else if (mat == MAT_PEDESTAL) {
            // Dark anodized / powder-coated cast-iron stanchions & base rail
            float micro = noise2(p.xz * 85.0 + p.y * 40.0);
            albedo = vec3(0.16, 0.17, 0.19) * (0.92 + 0.16 * micro);
            metallic = 0.55;
            rough = clamp(0.40 + 0.12 * micro, 0.30, 0.58);
        } else {
            // Bright turned stainless vernier collar & socket bolts
            vec3 q = p - vec3(0.0, AXIS_Y, 0.0);
            float theta = atan(q.z, q.y);
            // Engraved degree tick marks on vernier collar
            float ticks = smoothstep(0.86, 0.97, abs(cos(theta * 18.0)));
            albedo = mix(vec3(0.82, 0.84, 0.87), vec3(0.26, 0.28, 0.30), ticks * 0.55);
            metallic = 0.95;
            rough = mix(0.18, 0.42, ticks * 0.5);
        }
    }

    // Pure neutral grayscale override for uLightMode == 1
    if (mode == 1) {
        float lum = dot(albedo, vec3(0.2126, 0.7152, 0.0722));
        albedo = vec3(lum);
    }
}

// ============================================================================
// Raymarch & Tone Mapping
// ============================================================================
float raymarch(vec3 ro, vec3 rd, out float dHeroAtHit) {
    float t = 0.0;
    dHeroAtHit = 1e5;
    for (int i = 0; i < 128; i++) {
        vec3 p = ro + rd * t;
        float dH = mapHero(p);
        float dS = min(dH, p.y);
        if (dS < 0.0005) {
            dHeroAtHit = dH;
            return t;
        }
        t += dS;
        if (t > 24.0) break;
    }
    return -1.0;
}

vec3 acesToneMap(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// ============================================================================
// Camera Setup
// ============================================================================
void getCamera(out vec3 ro, out vec3 ta, out float focal) {
    if (uCamMode == 1) {
        // ~2.5x macro close-up on central 45-degree helical shear wrinkles
        ro = vec3(0.32, 1.16, 1.48);
        ta = vec3(-0.04, 0.72, 0.0);
        focal = 2.65;
    } else {
        // Hero three-quarter studio view showing full clamped tube & both machined chucks with margin
        ro = vec3(1.58, 2.08, 4.85);
        ta = vec3(0.0, 0.62, 0.0);
        focal = 1.85;
    }
}

// ============================================================================
// Main
// ============================================================================
void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * uResolution.xy) / uResolution.y;

    vec3 ro, ta;
    float focal;
    getCamera(ro, ta, focal);

    vec3 ww = normalize(ta - ro);
    vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
    vec3 vv = cross(uu, ww);
    vec3 rd = normalize(uv.x * uu + uv.y * vv + focal * ww);

    int mode = uLightMode;
    float dHero = 1e5;
    float t = raymarch(ro, rd, dHero);

    vec3 col;

    if (t > 0.0) {
        vec3 p = ro + rd * t;
        vec3 N = calcNormal(p);
        vec3 V = -rd;

        // Zero-bug rule (2): strict bench identification
        bool isBench = (p.y <= dHero + 0.001);

        vec3 albedo;
        float metallic, rough;
        getMaterial(p, N, isBench, mode, albedo, metallic, rough);

        float ao = calcAO(p, N);

        // Configure primary key, fill, and rim light directions by uLightMode
        vec3 L1, C1, L2, C2, L3, C3;
        if (mode == 2) {
            // Grazing raking light
            L1 = normalize(vec3(-0.90, 0.26, 0.34));
            C1 = vec3(1.06, 0.96, 0.84) * 3.1;
            L2 = normalize(vec3(0.65, 0.55, 0.52));
            C2 = vec3(0.80, 0.88, 1.00) * 0.75;
            L3 = normalize(vec3(0.15, 0.52, -0.84));
            C3 = vec3(0.95, 0.98, 1.04) * 1.15;
        } else if (mode == 3) {
            // Backlit dramatic rim
            L1 = normalize(vec3(0.06, 0.42, -0.90));
            C1 = vec3(1.04, 0.98, 0.92) * 3.3;
            L2 = normalize(vec3(-0.62, 0.58, 0.52));
            C2 = vec3(0.86, 0.91, 1.00) * 0.85;
            L3 = normalize(vec3(0.75, 0.36, 0.55));
            C3 = vec3(0.96, 0.90, 0.82) * 0.70;
        } else {
            // Hero (mode == 0) & Pure neutral grayscale (mode == 1)
            L1 = normalize(vec3(-0.48, 0.74, 0.47));
            C1 = vec3(1.04, 0.97, 0.88) * 2.45;
            L2 = normalize(vec3(0.76, 0.42, 0.49));
            C2 = vec3(0.84, 0.92, 1.04) * 1.10;
            L3 = normalize(vec3(0.10, 0.48, -0.87));
            C3 = vec3(0.94, 0.97, 1.02) * 1.25;
        }

        if (mode == 1) {
            C1 = vec3(dot(C1, vec3(0.2126, 0.7152, 0.0722)));
            C2 = vec3(dot(C2, vec3(0.2126, 0.7152, 0.0722)));
            C3 = vec3(dot(C3, vec3(0.2126, 0.7152, 0.0722)));
        }

        // Zero-bug rule (3): hero-only soft shadow with bias p + N * 0.014
        vec3 shadowOrig = p + N * 0.014;
        float sh1 = softShadow(shadowOrig, L1, 8.0, 14.0);
        float sh2 = softShadow(shadowOrig, L2, 8.0, 10.0);

        col  = evalDirectLight(N, V, L1, C1, albedo, metallic, rough, sh1);
        col += evalDirectLight(N, V, L2, C2, albedo, metallic, rough, sh2);
        col += evalDirectLight(N, V, L3, C3, albedo, metallic, rough, 1.0);

        // Image-based studio softbox reflections + negative-fill flags
        vec3 R = reflect(-V, N);
        float NoV = max(dot(N, V), 0.001);
        vec3 F0 = mix(vec3(0.04), albedo, metallic);
        vec3 F_env = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NoV, 5.0);

        // Multi-tap filtered studio reflection approximation for smooth glossy metals
        vec3 envSharp = evalStudioEnv(R, mode);
        vec3 envBroad = evalStudioEnv(normalize(mix(R, N, 0.45)), mode);
        vec3 envSpec  = mix(envSharp, envBroad, clamp(rough * 1.15, 0.0, 1.0));

        vec3 envDiff  = evalStudioEnv(N, mode);
        vec3 kD_env   = (1.0 - F_env) * (1.0 - metallic);

        float specOcc = clamp(pow(NoV + ao, exp2(-16.0 * rough - 1.0)) - 1.0 + ao, 0.0, 1.0);
        col += kD_env * albedo * envDiff * 0.42 * ao;
        col += F_env * envSpec * (0.78 * specOcc);

        // Distance studio atmospheric fade on far bench so horizon blends seamlessly
        if (isBench) {
            float fog = 1.0 - exp(-0.011 * t * t);
            vec3 bgFog = evalStudioEnv(normalize(vec3(rd.x, max(rd.y, 0.02), rd.z)), mode) * 0.55;
            col = mix(col, bgFog, clamp(fog, 0.0, 1.0));
        }
    } else {
        // Studio cyclorama background
        vec3 bg = evalStudioEnv(rd, mode) * 0.52;
        float vig = smoothstep(1.35, 0.20, length(uv));
        col = bg * (0.78 + 0.22 * vig);
    }

    // Exposure & ACES filmic tone mapping (keeps hero lum cleanly in 12..245, 0% clipped/crushed)
    col *= 0.88;
    col = acesToneMap(col);

    // Subtle linear-space clamp/lift so sRGB stays cleanly in ~13..245 (0% black/clipped)
    col = mix(vec3(0.0015), vec3(0.92), col);

    // sRGB gamma encode
    col = pow(max(col, 0.0), vec3(1.0 / 2.2));

    // Subtle ordered dither to prevent 8-bit banding on studio cyclorama
    col += (hash21(gl_FragCoord.xy) - 0.5) / 255.0;

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
