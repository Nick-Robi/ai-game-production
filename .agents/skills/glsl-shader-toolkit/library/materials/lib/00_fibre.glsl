// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-00-fibre
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-00-fibre
// =============================================================================
// 00 · fibre layer — curves, ribbon coverage and an analytic strand light model
// =============================================================================
// Shared by the strand-driven studies (01 feather, 02 brocade; sculpt
// 10 weave, 20 wrinkle). Technique reference: Yuri Artiukh, "Cocoon"
// (codevember 2026, day 20): a supporting surface carries many independent
// curves of several kinds; each is drawn as a ribbon turned to the eye that is
// never thinner than a pixel (a thinner fibre is drawn a pixel wide and that
// much fainter), and light is worked out where the fibre lives (at its control
// points), not per pixel. Everything here is original code for these studies.
//
// What differs from the reference, on purpose:
//   - The reference lights its silk with small networks trained on path-traced
//     views of one asset (neural precomputed radiance transfer). These studies
//     are procedural, so the light model below is analytic: three single-fibre
//     lobes (R, TT, TRT, after Marschner et al. 2003 with the pigment mapping of
//     Chiang et al. 2016), a local multiple-scattering term, and a two-speed
//     shadow (direct light dies quickly inside a fibre mass, forward-scattered
//     light is only tinted by it). It is an approximation, not a simulation.
//   - Fibre curves are functions of (kind, id, s): nothing is baked or
//     downloaded. The same functions serve the ribbon vertex stage of the
//     optional curve pass (harness/fibrepass.js) and any fragment-stage caller.
//
// Curve pass contract (scene side, see harness/render.glsl):
//   Fibre fibreAt(int kind, int id, float s)    s in [0, 1] along the fibre
//   vec3  fibreShade(int kind, int id, float s, Fibre f, vec3 V)
// A scene without the pass (FIBRE_PASS 0) still renders: its supporting SDF and
// tangent-space highlights are the documented fallback.
// =============================================================================

struct Fibre {
    vec3 p;        // world position of the centre line
    vec3 t;        // unit tangent, root -> tip
    float r;       // radius, world (0 = not there: the ribbon fades out)
    vec3 n;        // direction away from the mass it belongs to (for wrap lighting; may be 0)
    float depth;   // 0 on the outside of its mass .. 1 buried (local optical depth, scene defined)
    vec3 tint;     // per-fibre linear colour or pigment multiplier, scene defined
};

// ------------------------------------------------------------------ ids
float fibreRand(int id, float salt) { return hash12(vec2(float(id) * .7548777 + salt, float(id) * .5698403 + salt * 1.618)); }
vec3  fibreRand3(int id, float salt) { return hash32(vec2(float(id) * .7548777 + salt * 3.7, float(id) * .5698403 + salt)); }

// Catmull-Rom through four points (uniform), position and derivative.
vec3 fibreSpline(vec3 a, vec3 b, vec3 c, vec3 d, float t, out vec3 dt) {
    vec3 k1 = .5 * (c - a), k2 = a - 2.5 * b + 2. * c - .5 * d, k3 = .5 * (d - a) + 1.5 * (b - c);
    dt = k1 + t * (2. * k2 + t * 3. * k3);
    return b + t * (k1 + t * (k2 + t * k3));
}

// Smooth 1D value noise in [-1, 1] with derivative-free cost; `seed` separates fibres.
float fibreWave(float x, float seed) {
    float i = floor(x), f = x - i; f = f * f * (3. - 2. * f);
    return mix(hash11(i * 1.31 + seed), hash11((i + 1.) * 1.31 + seed), f) * 2. - 1.;
}
vec3 fibreWave3(float x, float seed) { return vec3(fibreWave(x, seed), fibreWave(x, seed + 17.3), fibreWave(x, seed + 41.9)); }

// Ribbon coverage for a fibre `wide` pixels across at signed pixel distance `across` from its
// centre line: full inside, one pixel of ramp at the edge, and a fibre under a pixel wide keeps a
// pixel of footprint at proportionally less opacity (energy-preserving sub-pixel coverage).
float fibreCoverage(float across, float wide) {
    return clamp(max(wide, 1.) * .5 + .5 - abs(across), 0., 1.) * min(wide, 1.);
}

// ------------------------------------------------------------------ pigment
// Absorption coefficient (per fibre diameter) that gives a fibre mass the multiple-scattered
// linear colour `c` at longitudinal roughness `beta` (Chiang, Bitterli, Tappan, Burley 2016, eq. 9).
vec3 fibrePigment(vec3 c, float beta) {
    float b2 = beta * beta;
    float k = 5.969 - .215 * beta + 2.532 * b2 - 10.73 * b2 * beta + 5.574 * b2 * b2 + .245 * b2 * b2 * beta;
    vec3 l = log(clamp(c, 1e-4, .999)) / k;
    return l * l;
}

// ------------------------------------------------------------------ single-fibre lobes
struct FibreLobes {
    vec3 R;     // surface reflection: uncoloured, shifted toward the root by the cuticle tilt
    vec3 TT;    // transmission through the fibre: forward, tinted by one pass through the pigment
    vec3 TRT;   // internal reflection: coloured by two passes, shifted toward the tip, broader
};
float fibre_gauss(float x, float b) { return exp(-.5 * x * x / (b * b)) / (b * 2.5066283); }

// T root -> tip, L to the light, V to the eye (unit). sigma: absorption per diameter
// (fibrePigment). beta: longitudinal roughness (rad, ~.08 glossy hair .. .4 matt fuzz).
// tilt: cuticle scale angle (rad, hair ~.05, feather keratin and silk ~0). Lobes already hold the
// 1/cos^2 and cos(theta_i) factors: multiply by light radiance.
FibreLobes fibreLobes(vec3 T, vec3 L, vec3 V, vec3 sigma, float beta, float tilt) {
    float sI = clamp(dot(L, T), -1., 1.), sR = clamp(dot(V, T), -1., 1.);
    float tI = asin(sI), tR = asin(sR), th = .5 * (tI + tR), td = .5 * (tI - tR);
    vec3 Lp = L - T * sI, Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-9)), -1., 1.);
    float chalf = sqrt(.5 + .5 * cphi), shalf = sqrt(.5 - .5 * cphi);     // cos, sin of phi / 2
    float cd = max(cos(td), .25), cI = sqrt(max(1. - sI * sI, 0.));
    float norm = cI / (cd * cd);
    // Fresnel at the cuticle (eta 1.55): the incidence angle on the cylinder is acos(cd * chalf)
    float F = .0465 + .9535 * pow(1. - cd * chalf, 5.);
    // pigment path: a chord across the core is ~ (1.2 + .8 cos phi) diameters / cos(theta_t)
    float ct = sqrt(max(1. - (1. - cd * cd) / 2.4, .2));                  // cos of the refracted elevation
    vec3 A1 = exp(-sigma * (.85 + .35 * chalf * chalf) / ct);
    FibreLobes o;
    o.R = vec3(F * .25 * chalf * fibre_gauss(th + 2. * tilt, beta)) * norm;
    // TT: a narrow azimuthal lobe opposite the light (phi = pi), half the longitudinal width
    float nTT = exp(-9. * chalf * chalf) * .5 + pow(shalf, 24.) * 1.2;
    o.TT = (1. - F) * (1. - F) * A1 * sqrt(A1) * .6 * nTT * fibre_gauss(th - tilt, .5 * beta + .03) * norm;
    // TRT: broad around phi = 0 with a pair of caustic glints, two pigment passes, twice as wide
    float g = acos(cphi);
    float nTRT = .32 * (.35 + .65 * chalf) + .22 * exp(-(g - .62) * (g - .62) / .03);
    o.TRT = (1. - F) * (1. - F) * .09 * A1 * A1 * nTRT * fibre_gauss(th - 3. * tilt, 2. * beta) * norm * 4.;
    return o;
}

// ------------------------------------------------------------------ multiple scattering
// Light that has bounced between fibres loses direction but keeps the fibre axis: brightest
// across the fibre, wrapped round the mass (n points out of it), tinted by the mass colour.
// albedo: multiple-scattered colour of the mass (the colour fibrePigment was built from).
vec3 fibreDiffuse(vec3 T, vec3 n, vec3 L, vec3 albedo, float wrap) {
    float sI = dot(L, T), cI = sqrt(max(1. - sI * sI, 0.));
    float nl = dot(n, n) > 1e-6 ? clamp((dot(normalize(n), L) + wrap) / (1. + wrap), 0., 1.) : 1.;
    return albedo * cI * nl * .31831;
}

// Two-speed shadow through a fibre mass. `opacity` is accumulated ribbon coverage toward the
// light (harness fibreOpacity) plus any scene-supplied local depth. x: direct light (dies
// quickly), yzw: forward-scattered light, which each fibre it passes only tints by `through`
// (the colour one fibre transmits, e.g. exp(-sigma)) and spreads.
vec4 fibreVeil(float opacity, vec3 through, float k) {
    return vec4(exp(-k * opacity), pow(clamp(through, 1e-3, 1.), vec3(.8 * k * opacity)) * exp(-.12 * k * opacity));
}
