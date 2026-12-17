// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-10-opal
// =============================================================================
// 10 · opal — precious opal play-of-colour: Bragg-diffracting domains in a host
// =============================================================================
// Real structure. Precious opal is a packing of equal silica spheres (diameter
// 150–350 nm) with water/silica gel in the voids. Where the spheres crystallised
// into an ordered close packing, a *domain* (≈0.1–10 mm) acts as a stack of
// lattice planes with spacing d (the (111) spacing, 0.816 × sphere diameter).
// It reflects one narrow spectral band, the first Bragg order
//       λ = 2 · n · d · cos θ        (n ≈ 1.45, θ = angle of incidence on the planes)
// and only in the mirror direction of those planes: the domain lights up when the
// in-stone half vector of light and view lies within a few degrees of its plane
// normal, and is dim otherwise. Each domain has its own plane orientation, so at
// one view/light most domains are dark and a few flash; tilting the stone switches
// domains on and off and shifts their hue to the blue (cos θ falls). Small spheres
// can only reach blue/green, large ones red through blue. An fcc domain has four
// {111} plane families (one near the bedding, three at 70.5° to it), so a grain
// can flash from more than one direction — oblique families light near the
// girdle. Domains are 3-D grains inside the colour bar; through the polished dome
// (refracting at n = 1.45) the eye sees several of them at different depths with
// parallax; inside a domain twin / stacking-fault lamellae appear as parallel
// striations, the orientation wanders slightly (mosaic spread) and the sphere
// size drifts, so brightness and colour roll across a patch. Between
// domains there are thin disordered seams (potch, no colour). The *host* is
// independent of the fire: black or white potch below the bar, a clear (crystal)
// or hazy (jelly) silica body with Rayleigh-like opalescence (blue scatter,
// orange transmission), or brown ironstone matrix (boulder opal).
//
// Section through the cabochon (the caller supplies the surface hit; units = world):
//
//          view   light          refracted view vi and light li (Snell, n = ior)
//            ╲     ╱
//     ────────╲───╱──────── polished dome (Fresnel in/out, roughness from polish)
//     colour   ●───●  z0     K sample layers along vi at depths z_k = (k+½)·depth/K:
//      bar     ●   ●  z1     3-D power-diagram domain lookup (warped, anisotropic),
//     (depth)  ●───●  z2     two nearest cells cross-faded (slab average), potch seam,
//     ─────────────────      per-cell plane normal g and spacing d → Bragg response;
//     host: potch backing (1 − clarity) or clear body to the exit (`path`),
//           absorption `tint` + opalescent scatter along the whole view path.
//
// Coordinates and units. p, normal, view, light in the caller's world frame; +y
// is "up" (used for the sky term only). Domains are fixed to p, so pass an
// object-space point if the stone moves. Lengths (size, depth, path) are world
// units (the demo uses 1 unit = 1 cm). Spacing in nm, angles in radians. All
// returned radiances are linear and emit-ready: they already include the caller's
// `sun` and `sky` radiance and the Fresnel transmission of the dome.
//
// API
//   OpalDomain opalDomains(vec3 p, vec3 normal, vec3 view, float size);       // draft call
//   OpalDomain opalDomains(vec3 p, vec3 normal, vec3 view, float size,
//                          vec3 light, OpalSpec s);
//   OpalSpec   opalSpec();                               defaults (black opal, cellular)
//   OpalSpec   opalSpecHost(OpalSpec s, int host);       OPAL_HOST_BLACK/WHITE/CRYSTAL/BOULDER/JELLY
//   OpalSpec   opalSpecPattern(OpalSpec s, int pattern); OPAL_PAT_CELLULAR/HARLEQUIN/RIBBON/PINFIRE/BROAD
//   vec3  opalRefractView(vec3 n, vec3 view, float ior)  in-stone view ray (for the caller's exit trace)
//   vec3  opalBandRGB(float lambda, float rel)           linear sRGB of a unit-peak band, FWHM rel·λ
//   float opalFresnel(float cosi, float ior)             unpolarised dielectric reflectance
//   size: mean domain diameter, world units, > 0 (clamped to 1e-4).
//   view: unit direction from p toward the eye; normal: outward surface normal;
//   light: direction from p toward the key light.
//
// Spec (OpalSpec)                                               default     range
//  fire ─────────────────────────────────────────────────────────────────────────
//   fire       play-of-colour intensity (0 = host only)          1.          [0, 3]
//   scale      multiplier on `size` (patterns set it)            1.          (0, 4]
//   stretch    domain anisotropy, object axes                    (1,1,1)     each [.2, 5]
//   jitter     Voronoi jitter of domain centres                  1.          [0, 1]
//   sizeVar    unequal domain sizes (power-diagram weights)      .6          [0, 1]
//   warp       low-frequency bend of the (straight) facets, dom.u. .12         [0, 1]
//   spacing    lattice-plane spacing d min/max, nm               (150, 215)  [120, 320]
//              (λ at normal incidence = 2·ior·d: 435–624 nm; with hueBias −.25 and the
//               usual cos θ ≈ .9 most domains are blue–green, red is rare;
//               (138,170) → blue/violet only, (200,245) → orange/red dominated)
//   hueBias    skew of d within spacing (−1 blue … +1 red)       −.25        [−1, 1]
//   gradient   sphere-size drift across a domain (colour roll)   .06         [0, .2]
//   width      angular half-width of a Bragg flash, radians      .13         [0, .5] (0 → 1e-3)
//              (domain mosaicity + the finite key light; ≈ 7°)
//   spread     random tilt of plane normals about `axis` (tan)   .42         [0, 1.5]
//   drift      slowly varying tilt shared by neighbours (tan)    .22         [0, 1]
//   mosaic     slow orientation bend inside a domain (tan)       .1          [0, .3]
//              (×2.5 in broad-flash domains: their lit part rolls across)
//   lamellae   contrast of straight twin/stacking-fault lines    .3          [0, 1]
//   lamFreq    striations per domain diameter (±30 % per domain) 9.          [0, 12]
//   coverage   fraction of domains that are ordered (diffract)   .85         [0, 1]
//   seam       potch seam half-width at domain borders, dom.u.   .035        [0, .3]
//   soft       border fade of the TOP sample, dom.u. (deeper     .015        [.002, .3]
//              samples add their slab sweep: blur grows with depth only)
//   depth      colour-bar thickness below the surface, world     .1          [0, 1]
//   layers     depth samples in the bar                          5           [1, 8]
//   axis       preferred plane normal (bedding), object space    (0,1,0)     non-zero
//   band       relative reflection bandwidth Δλ/λ                .07         [0, .2]
//   peak       peak Bragg reflectance of a whole domain          .75         [0, .95]
//   families   weight of the three oblique {111} families        1.          [0, 1]
//              (0 = only the planes near `axis` diffract)
//   shimmer    off-Bragg diffuse scatter of a domain's band      .3          [0, 1]
//              (low-level colour everywhere, so the body is never dead black)
//   broad      fraction of space owned by broad-flash domains    .22         [0, 1]
//   broadScale size of broad-flash domains / size                2.8         [1, 6]
//   seed       pattern seed                                      0.
//  host ─────────────────────────────────────────────────────────────────────────
//   body       potch / backing colour, sRGB                      (.035,.035,.04)
//   clarity    0 = opaque potch at the bar bottom, 1 = clear     0.          [0, 1]
//              body to the exit (`path`)
//   tint       sRGB transmittance of the silica per world unit   (.93,.93,.94) each (0, 1]
//   scatter    opalescent scatter coefficient at 550 nm, 1/world .04         [0, 30]
//              (spectral ∝ λ⁻⁴: bluish haze in reflection, orange in transmission)
//   polish     surface polish → roughness mix(.42, .045, polish) .95         [0, 1]
//   matrix     ironstone (boulder) coverage of the surface       0.          [0, 1]
//   matrixCol  ironstone colour, sRGB                            (.34,.2,.11)
//   ior        refractive index of the stone (also the Bragg n)  1.45        [1.01, 1.8]
//  Host presets (opalSpecHost): BLACK (default above), WHITE (body .6, scatter 1.6),
//  CRYSTAL (clarity 1, scatter .04), BOULDER (dark brown backing, matrix .35),
//  JELLY (clarity 1, scatter .35, grey tint). Pattern presets (opalSpecPattern):
//  CELLULAR (default above), HARLEQUIN (equal, angular, crisp), RIBBON (grains
//  3.2× along x, strong lamellae), PINFIRE (0.3× size, sparse), BROAD (2.6× size,
//  curved sheets: mosaic .2, drift .5).
//  caller lighting / geometry ───────────────────────────────────────────────────
//   sun        key-light radiance (multiply your shadow in)      (1.9,1.75,1.55) ≥ 0
//   sky        overhead radiance mirrored by the domains + host  (.2,.22,.26) ≥ 0
//              ambient (weight eo.y³ of the exterior mirror direction)
//   path       in-stone path length along the refracted view to  1e3         ≥ 0
//              the exit surface (thin edges stop the layers)
//
// Result (OpalDomain) — draft fields first.
//   fire      emit-ready play-of-colour radiance (after Fresnel), linear
//   potch     1 − fire ability of the top layer (disordered domain or seam), 0..1
//   seam      distance to the nearest domain border of the top layer, domain units
//   body      emit-ready host radiance (opalescent scatter + lit potch backing)
//   transmit  transmittance to whatever lies behind the exit point (× background)
//   color     fire + body, emit-ready (add transmit·background yourself)
//   id        domain id 0..1 of the brightest layer (top layer if none is lit)
//   plane     lattice-plane normal g of that domain (unit, object frame)
//   lambda    its Bragg wavelength, nm (sun or sky mirror, whichever dominates)
//   bragg     max over layers of the sun proximity-to-Bragg mask exp(−(∠(h,g)/width)²)
//             (max over the four families, cross-faded like the colour)
//   depth     depth of the brightest layer below the surface, world units
//   rough     surface roughness for Mat (polish, matrix)
//   matrix    ironstone mask 0..1 (albedo = matrixCol · matrix in the caller's Mat)
//   refr      refracted in-stone view direction
//
// Numerical bounds. This is a material function: it adds nothing to the distance
// field (recommended STEP_SCALE: whatever the caller's geometry needs; the demo's
// ellipsoid cabochon runs at .8, lip99 .8). Domains: power diagram on a jittered
// lattice, 3×3×3 search (valid for jitter ≤ 1 with weights ≤ .45); the border
// distance is the exact distance to the radical plane of the two nearest centres
// (continuous, ≥ 0); both cells are always evaluated and cross-faded, so ids never
// flicker. Each depth sample k stands for a slab Δz: its border fade is
// soft + sweep·(.5 + 6·k/K) where sweep is the lateral travel of the refracted ray
// through the slab — the top sample is crisp, deeper ones are blurred by depth only,
// and oblique borders never stack into stair-steps; deeper samples are also weighted
// (1 − .75·k/K), renormalised. Broad flashes: a second, 2.8× coarser lattice with its
// own seed; a coarse cell owns its space when its id < broad, the ownership is
// cross-faded across coarse borders like the colour (continuous). The lattice frame
// of a domain is built from its mean normal (the basis
// switch at |g.y| = .9 can never fall inside one domain). Denominators: |v·n| ≥ .02
// (silhouettes are nudged), in-stone cosines ≥ .05, (1−e^{−σL})/σ uses its limit L
// for σ < 1e-4, width ≥ 1e-3, size ≥ 1e-4, stretch ≥ .05; every smoothstep with a
// control edge is guarded (seam = 0, coverage = 0 give exact 1/0). Per-layer
// reflectance r = 1 − (1 − peak)^(Δz / (.6·size)) so the total does not grow with
// `layers`. Cost: layers × 2 lattices × (27 cells + 2 domains × (≤ 4 families × 2
// bands)) + noises; the 1200×900 hero (2× SS) draws in ≈ .25 s.
//
// Changes from the draft. Draft: a 3×3×3 smooth-weighted blend of random plane
// normals tilted around the *surface* normal, colour from a 3-Gaussian "Bragg-
// inspired" ramp, evaluated once on the surface → flat saturated Voronoi decals on
// an opaque milky body, every patch lit, no depth, no light dependence. Now: the
// physics above (refracted view and light, mirror condition with angular width on
// four {111} families, first-order Bragg λ from d and the incidence angle, CIE band
// → sRGB), domains in 3-D sampled at several depths along the refracted ray,
// lamellae, mosaic, colour roll, seams, drift, disordered domains, a host model
// independent of the fire. API: the 4-arg call keeps working (default light =
// normalize(−.55,.8,.4), default spec), the result keeps fire/potch/seam (fire is
// now emit-ready radiance; seam is the border distance, the draft returned F1;
// potch is the top layer's no-fire mask, the draft returned value noise) and
// appends the fields listed above.
//
// Known limitations. The light is refracted at the view hit point (not at its
// own entry point on the dome); no internal reflections or caustics; the band
// removed by a lit domain only dims the deeper layers and the transmitted light as
// grey (no complementary colour in transmission); only the first Bragg order; only
// the key light + an analytic overhead sky (the caller's env map is not mirrored by
// the domains); planar-slab light paths inside the dome; deeper samples copy the
// same 3-D grain with a lateral offset, which can read as a faint "side face" of a
// bright domain.

const int OPAL_LAYER_MAX = 8;
const int OPAL_HOST_BLACK = 0, OPAL_HOST_WHITE = 1, OPAL_HOST_CRYSTAL = 2, OPAL_HOST_BOULDER = 3, OPAL_HOST_JELLY = 4;
const int OPAL_PAT_CELLULAR = 0, OPAL_PAT_HARLEQUIN = 1, OPAL_PAT_RIBBON = 2, OPAL_PAT_PINFIRE = 3, OPAL_PAT_BROAD = 4;
const vec3 OPAL_SCATTER_RGB = vec3(.661, 1., 1.956);     // (550/λ)^4 at 610 / 550 / 465 nm

struct OpalDomain {
    vec3 fire; float potch; float seam;
    vec3 body; vec3 transmit; vec3 color;
    float id; vec3 plane; float lambda; float bragg; float depth;
    float rough; float matrix; vec3 refr;
};

struct OpalSpec {
    float fire, scale; vec3 stretch; float jitter, sizeVar, warp; vec2 spacing; float hueBias;
    float width, spread, drift, mosaic, lamellae, lamFreq, coverage, seam, soft, depth;
    int layers; vec3 axis; float band, peak, families, gradient, shimmer, broad, broadScale, seed;
    vec3 body; float clarity; vec3 tint; float scatter, polish, matrix; vec3 matrixCol; float ior;
    vec3 sun, sky; float path;
};

OpalSpec opalSpec() {
    OpalSpec s;
    s.fire = 1.; s.scale = 1.; s.stretch = vec3(1); s.jitter = 1.; s.sizeVar = .6; s.warp = .12;
    s.spacing = vec2(150., 215.); s.hueBias = -.25;
    s.width = .13; s.spread = .42; s.drift = .22; s.mosaic = .1;
    s.lamellae = .3; s.lamFreq = 9.; s.coverage = .85; s.seam = .035; s.soft = .015; s.depth = .1;
    s.layers = 5; s.axis = vec3(0, 1, 0); s.band = .07; s.peak = .75; s.families = 1.; s.gradient = .06;
    s.shimmer = .3; s.broad = .22; s.broadScale = 2.8; s.seed = 0.;
    s.body = vec3(.035, .035, .04); s.clarity = 0.; s.tint = vec3(.93, .93, .94); s.scatter = .04;
    s.polish = .95; s.matrix = 0.; s.matrixCol = vec3(.34, .2, .11); s.ior = 1.45;
    s.sun = vec3(1.9, 1.75, 1.55); s.sky = vec3(.2, .22, .26); s.path = 1e3;
    return s;
}

// Host presets: only host fields change, fire fields are untouched.
OpalSpec opalSpecHost(OpalSpec s, int host) {
    if (host == OPAL_HOST_WHITE) {          // milky white potch, opalescent haze over the bar
        s.body = vec3(.6, .6, .59); s.clarity = 0.; s.tint = vec3(.92, .91, .89); s.scatter = 1.6; s.matrix = 0.;
    } else if (host == OPAL_HOST_CRYSTAL) { // clear silica, faint blue haze
        s.body = vec3(.5); s.clarity = 1.; s.tint = vec3(.96, .96, .965); s.scatter = .04; s.matrix = 0.;
    } else if (host == OPAL_HOST_BOULDER) { // thin bar on brown ironstone, matrix showing through
        s.body = vec3(.16, .095, .055); s.clarity = 0.; s.tint = vec3(.9, .87, .82); s.scatter = .05; s.matrix = .35;
    } else if (host == OPAL_HOST_JELLY) {   // translucent, hazy, bluish-grey
        s.body = vec3(.5); s.clarity = 1.; s.tint = vec3(.84, .86, .88); s.scatter = .35; s.matrix = 0.;
    } else {                                // black: dark potch right below the bar
        s.body = vec3(.035, .035, .04); s.clarity = 0.; s.tint = vec3(.93, .93, .94); s.scatter = .04; s.matrix = 0.;
    }
    return s;
}

// Pattern presets: only domain-geometry / orientation fields change.
OpalSpec opalSpecPattern(OpalSpec s, int pattern) {
    if (pattern == OPAL_PAT_HARLEQUIN) {    // angular, equal mosaic, crisp borders
        s.scale = 1.1; s.stretch = vec3(1); s.jitter = .45; s.sizeVar = .1; s.warp = .04; s.spread = .5; s.drift = .1;
        s.mosaic = .02; s.lamellae = .25; s.seam = .035; s.soft = .015; s.coverage = .92; s.broad = 0.;
    } else if (pattern == OPAL_PAT_RIBBON) { // columnar / straw: grains elongated along x
        s.scale = .8; s.stretch = vec3(3.2, .7, .55); s.jitter = .9; s.sizeVar = .5; s.warp = .25; s.spread = .22; s.drift = .4;
        s.mosaic = .12; s.lamellae = .6; s.seam = .04; s.soft = .03; s.coverage = .9; s.broad = 0.;
    } else if (pattern == OPAL_PAT_PINFIRE) { // tiny sparse points
        s.scale = .3; s.stretch = vec3(1); s.jitter = 1.; s.sizeVar = .3; s.warp = .2; s.spread = .8; s.drift = .05;
        s.mosaic = .03; s.lamellae = 0.; s.seam = .12; s.soft = .04; s.coverage = .4; s.broad = 0.;
    } else if (pattern == OPAL_PAT_BROAD) {  // broad flash: large curved sheets, the lit part rolls across
        s.scale = 2.6; s.stretch = vec3(1.3, .6, 1.3); s.jitter = .9; s.sizeVar = .8; s.warp = .45; s.spread = .3; s.drift = .5;
        s.mosaic = .2; s.lamellae = .45; s.seam = .03; s.soft = .03; s.coverage = .95; s.broad = 0.;
    } else {                                 // cellular / floral (default)
        s.scale = 1.; s.stretch = vec3(1); s.jitter = 1.; s.sizeVar = .6; s.warp = .12; s.spread = .42; s.drift = .22;
        s.mosaic = .1; s.lamellae = .3; s.seam = .035; s.soft = .015; s.coverage = .85; s.broad = .22; s.broadScale = 2.8;
    }
    return s;
}

// ------------------------------------------------------------------ optics helpers
float opalFresnel(float cosi, float ior) {
    float c = clamp(cosi, 0., 1.), eta = max(ior, 1.);
    float s2 = (1. - c * c) / (eta * eta);
    float ct = sqrt(max(1. - s2, 0.));
    float rs = (c - eta * ct) / max(c + eta * ct, 1e-6);
    float rp = (eta * c - ct) / max(eta * c + ct, 1e-6);
    return .5 * (rs * rs + rp * rp);
}

vec3 opalRefractView(vec3 n, vec3 view, float ior) {
    float dv = dot(n, view);
    if (dv < .02) n = normalize(n + view * (.02 - dv));
    return refract(-view, n, 1. / max(ior, 1.0001));
}

float opalLobe(float x, float mu, float s1, float s2) { float t = (x - mu) / (x < mu ? s1 : s2); return exp(-.5 * t * t); }

// CIE 1931 2° multi-lobe fit from Wyman, Sloan and Shirley (2013), Eq. 4 and Table 1.
// opalLobe takes widths in nm, so the reciprocal slopes are rounded to 0.1 nm.
vec3 opalCMF(float l) {
    return vec3(1.056 * opalLobe(l, 599.8, 37.9, 31.) + .362 * opalLobe(l, 442., 16., 26.7) - .065 * opalLobe(l, 501.1, 20.4, 26.2),
                .821 * opalLobe(l, 568.8, 46.9, 40.5) + .286 * opalLobe(l, 530.9, 16.3, 31.1),
                1.217 * opalLobe(l, 437., 11.8, 36.) + .681 * opalLobe(l, 459., 26., 13.8));
}

// Linear sRGB of a reflection band of unit peak and FWHM rel·λ under an equal-energy
// source, normalised so that a flat unit reflectance integrates to Y = 1. Out-of-gamut
// spectral colours are desaturated toward their luminance (keeps Y, no negatives).
vec3 opalBandRGB(float lambda, float rel) {
    float w = max(rel, 0.) * lambda;
    vec3 xyz = (opalCMF(lambda - .3 * w) + opalCMF(lambda) + opalCMF(lambda + .3 * w)) * (w / (3. * 106.86));
    vec3 rgb = vec3(dot(vec3(3.2406, -1.5372, -.4986), xyz),
                    dot(vec3(-.9689, 1.8758, .0415), xyz),
                    dot(vec3(.0557, -.204, 1.057), xyz));
    float Y = max(xyz.y, 0.), m = min(rgb.r, min(rgb.g, rgb.b));
    if (m < 0.) rgb = Y + (rgb - Y) * (Y / max(Y - m, 1e-6));
    return max(rgb, 0.);
}

vec3 opalExpInt(vec3 sig, float L) {     // ∫0^L e^{-σt} dt, per channel, σ → 0 safe
    vec3 r;
    r.x = sig.x > 1e-4 ? (1. - exp(-sig.x * L)) / sig.x : L;
    r.y = sig.y > 1e-4 ? (1. - exp(-sig.y * L)) / sig.y : L;
    r.z = sig.z > 1e-4 ? (1. - exp(-sig.z * L)) / sig.z : L;
    return r;
}

// ------------------------------------------------------------------ domains
// Two nearest centres of a jittered 3-D cell lattice under the power distance
// |q − x|² − w (w = per-cell weight ≤ .45·sizeVar: unequal domain sizes, planar
// borders). b = exact distance to the radical plane of the two (≥ 0, continuous).
// 3×3×3 search: valid for jitter ≤ 1 with these small weights.
void opalNearest2(vec3 x, float jitter, float sizeVar, float seed, out vec3 c1, out vec3 c2, out vec3 q1, out vec3 q2, out float b) {
    vec3 f = floor(x);
    float d1 = 1e9, d2 = 1e9;
    c1 = f; c2 = f; q1 = f; q2 = f;
    for (int k = -1; k <= 1; k++) for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
        vec3 c = f + vec3(i, j, k);
        vec4 h = vec4(hash33(c + seed * 7.13), hash13(c * 1.91 + 5.3 + seed));
        vec3 q = c + .5 + jitter * (h.xyz - .5);
        vec3 r = q - x;
        float d = dot(r, r) - .45 * sizeVar * h.w;
        if (d < d1) { d2 = d1; c2 = c1; q2 = q1; d1 = d; c1 = c; q1 = q; }
        else if (d < d2) { d2 = d; c2 = c; q2 = q; }
    }
    b = max(d2 - d1, 0.) / max(2. * length(q2 - q1), 1e-5);
}

// Per-domain constants: plane normal g, spacing d (nm), order 0..1, id 0..1.
void opalCellParams(vec3 c, OpalSpec s, vec3 ax, vec3 ta, vec3 tb, out vec3 g, out float dnm, out float order, out float id) {
    vec3 h = hash33(c + s.seed * 17.31 + 3.7);
    vec3 h2 = hash33(c * 1.37 + 11.1 + s.seed * 5.9);
    float tilt = max(s.spread, 0.) * sqrt(h.x), az = TAU * h.y;
    vec2 dv = vec2(vnoise(c * .31 + 5. + s.seed), vnoise(c * .31 + 19.7 + s.seed)) - .5;
    vec2 tv = tilt * vec2(cos(az), sin(az)) + max(s.drift, 0.) * 2. * dv;
    g = normalize(ax + tv.x * ta + tv.y * tb);
    float u = pow(h.z, exp2(-1.5 * clamp(s.hueBias, -1., 1.)));
    dnm = mix(s.spacing.x, s.spacing.y, u);
    order = sat((s.coverage * 1.1 - h2.x) * 12.);
    id = h2.y;
}

// Bragg response of one domain at local domain coordinate xl (sun + sky mirror).
// An fcc domain has four {111} plane families: g (the one near the bedding axis)
// and three at 70.53° to it (cos = 1/3), 120° apart around g with a random roll.
// Returns linear rgb radiance per unit peak reflectance.
vec3 opalResponse(vec3 g, float dnm, vec3 xl, vec3 cid, vec3 n, vec3 l, vec3 v, vec3 sunIn, OpalSpec s,
                  out float lam, out float mask) {
    float ior = max(s.ior, 1.0001);
    // lattice frame from the domain's mean normal (constant per domain, so the basis switch never lands inside one)
    vec3 fu = normalize(abs(g.y) < .9 ? cross(g, vec3(0, 1, 0)) : cross(g, vec3(1, 0, 0)));
    if (s.mosaic > 0.) {                                         // slow orientation bend across the domain
        vec3 w = vec3(vnoise(xl * 1.3 + cid), vnoise(xl * 1.3 + cid + 13.1), vnoise(xl * 1.3 + cid + 27.3)) - .5;
        g = normalize(g + 2. * s.mosaic * w);
        fu = normalize(fu - g * dot(fu, g));
    }
    vec3 fw = cross(g, fu);
    float roll = TAU * hash13(cid + 41.7 + s.seed);
    float lm = 1.;
    if (s.lamellae > 0. && s.lamFreq > 0.) {
        // twin / stacking-fault lamellae on one steep {111} plane: straight, parallel, one direction
        // per domain (no noise in the phase)
        vec3 gl = g * (1. / 3.) + .942809 * (cos(roll) * fu + sin(roll) * fw);
        float sp = hash13(cid + 77.1);                              // fault density varies per domain
        float u = dot(xl, gl) * s.lamFreq * (.7 + .6 * sp) + sp * 7.;
        float st = .5 + .5 * sin(TAU * u);
        lm = mix(1., .5 + .5 * smoothstep(.05, .75, st), clamp(s.lamellae, 0., 1.));
        dnm *= 1. + .012 * s.lamellae * sin(PI * u + 1.3);       // slight hue banding across faults
    }
    if (s.gradient > 0.) {                                       // sphere-size gradient across the domain: colour roll
        dnm *= 1. + 2. * s.gradient * (vnoise(xl * .9 + cid * 1.7 + 71.) - .5);
    }
    vec3 hv = l + v;
    float hl = length(hv);
    vec3 h = hl > 1e-4 ? hv / hl : n;
    float iw = 1. / max(s.width, 1e-3), bw = clamp(s.band, 0., .3), fam = clamp(s.families, 0., 1.);
    vec3 col = vec3(0);
    mask = 0.; lam = 0.;
    float bestW = -1.;
    for (int i = 0; i < 4; i++) {
        float wf = i == 0 ? 1. : fam;
        if (wf <= 0.) break;
        float ph = roll + float(i) * 2.0944;
        vec3 gi = i == 0 ? g : g * (1. / 3.) + .942809 * (cos(ph) * fu + sin(ph) * fw);
        // sun: mirror condition (half vector on the plane normal), Bragg λ from the incidence angle
        float ang = acos(clamp(abs(dot(h, gi)), 0., 1.)) * iw;
        float mk = hl > 1e-4 ? exp(-ang * ang) * wf : 0.;
        float lamS = 2. * ior * dnm * .5 * (abs(dot(l, gi)) + abs(dot(v, gi)));
        // sky: the planes mirror the in-stone direction e → exterior eo (TIR: none)
        vec3 gv = dot(gi, v) < 0. ? -gi : gi;
        float cv = dot(gv, v);
        vec3 eo = refract(2. * cv * gv - v, -n, ior);
        float skyW = dot(eo, eo) > .5 ? pow(max(eo.y, 0.), 3.) * wf : 0.;
        float lamK = 2. * ior * dnm * cv;
        if (mk > 1e-3) col += sunIn * mk * opalBandRGB(lamS, bw);
        if (skyW > 1e-3) col += s.sky * skyW * opalBandRGB(lamK, bw);
        // off-Bragg shimmer: disorder scatters a little of the domain's band in every direction
        if (i == 0 && s.shimmer > 0.) col += s.shimmer * (s.sky + .2 * sunIn) * opalBandRGB(lamK, 2. * bw);
        float wsun = mk * max(sunIn.g, 0.), wsky = skyW * s.sky.g;
        if (max(wsun, wsky) > bestW) { bestW = max(wsun, wsky); lam = wsun >= wsky ? lamS : lamK; }
        mask = max(mask, mk);
    }
    return lm * col;
}

// One domain lattice evaluated at lattice point xq: two nearest cells cross-faded over
// `fade` (domain units) and potch seams widened by the same slab sweep.
struct OpalHit { vec3 resp; float b, wA, seamM, o1, m1, lam1, id1, id2, mix2; vec3 g1; };
OpalHit opalLattice(vec3 xq, float fade, float seedOff, OpalSpec s, vec3 ax, vec3 ta, vec3 tb,
                    vec3 n, vec3 lin, vec3 vin, vec3 sunIn) {
    OpalHit h;
    OpalSpec t = s;
    t.seed = s.seed + seedOff;
    vec3 c1, c2, q1, q2;
    opalNearest2(xq, clamp(s.jitter, 0., 1.), clamp(s.sizeVar, 0., 1.), t.seed, c1, c2, q1, q2, h.b);
    vec3 g2; float d1, d2, o2, i2, lam2, m2;
    opalCellParams(c1, t, ax, ta, tb, h.g1, d1, h.o1, h.id1);
    opalCellParams(c2, t, ax, ta, tb, g2, d2, o2, i2);
    vec3 R1 = vec3(0), R2 = vec3(0);
    h.lam1 = 0.; h.m1 = 0.; m2 = 0.; h.id2 = i2;
    if (h.o1 > 0.) R1 = h.o1 * opalResponse(h.g1, d1, xq - q1, c1, n, lin, vin, sunIn, t, h.lam1, h.m1);
    h.wA = .5 + .5 * smoothstep(0., max(fade, .002), h.b);
    if (o2 > 0. && h.wA < 1.) R2 = o2 * opalResponse(g2, d2, xq - q2, c2, n, lin, vin, sunIn, t, lam2, m2);
    h.seamM = 1.;
    float sw = max(fade - max(s.soft, .002), 0.);
    if (s.seam > 0.) h.seamM = 1. - fallstep(0., s.seam + sw, h.b) * s.seam / (s.seam + sw);
    h.resp = mix(R2, R1, h.wA) * h.seamM;
    h.mix2 = mix(o2 * m2, h.o1 * h.m1, h.wA) * h.seamM;
    return h;
}

// ------------------------------------------------------------------ main entry
OpalDomain opalDomains(vec3 p, vec3 normal, vec3 view, float size, vec3 light, OpalSpec s) {
    OpalDomain r;
    r.fire = vec3(0); r.potch = 1.; r.seam = 0.; r.body = vec3(0); r.transmit = vec3(0); r.color = vec3(0);
    r.id = 0.; r.plane = vec3(0, 1, 0); r.lambda = 0.; r.bragg = 0.; r.depth = 0.; r.matrix = 0.;
    float ior = clamp(s.ior, 1.0001, 3.);
    vec3 v = normalize(view), n = normalize(normal);
    float dv = dot(n, v);
    if (dv < .02) { n = normalize(n + v * (.02 - dv)); dv = dot(n, v); }
    vec3 vi = refract(-v, n, 1. / ior);
    r.refr = vi;
    vec3 vin = -vi;
    float cosV = max(dot(vin, n), .05);
    vec3 L = normalize(light);
    float cl = dot(n, L);
    float sunOn = smoothstep(0., .05, cl);
    vec3 lin = cl > 0. ? -refract(-L, n, 1. / ior) : n;
    float cosL = max(dot(lin, n), .05);
    float Tv0 = 1. - opalFresnel(dv, ior);
    vec3 sunIn = max(s.sun, 0.) * (1. - opalFresnel(cl, ior)) * sunOn;
    float path = max(s.path, 0.);

    // host extinction (per world unit)
    vec3 sigA = -log(clamp(pow(max(s.tint, 0.), vec3(2.2)), 1e-3, 1.));
    vec3 sigS = max(s.scatter, 0.) * OPAL_SCATTER_RGB;
    vec3 sigT = sigA + sigS;

    // fire layers
    vec3 ax = normalize(length(s.axis) > 1e-6 ? s.axis : vec3(0, 1, 0));
    vec3 ta = normalize(abs(ax.y) < .9 ? cross(ax, vec3(0, 1, 0)) : cross(ax, vec3(1, 0, 0)));
    vec3 tb = cross(ax, ta);
    float sc = max(size, 1e-4) * max(s.scale, 1e-3);
    vec3 dsc = sc * max(s.stretch, vec3(.05));
    int K = clamp(s.layers, 1, OPAL_LAYER_MAX);
    float zbar = max(s.depth, 0.);
    float dz = zbar / float(K);
    float rLayer = 1. - pow(1. - clamp(s.peak, 0., .95), dz / (.6 * sc));
    float soft = max(s.soft, .002);
    // lateral travel of the refracted ray per unit depth, in domain units: how far a sample's slab
    // sweeps across a (roughly vertical) domain border
    float sweepZ = length(vi - n * dot(vi, n)) / cosV / sc;
    float bfrac = clamp(s.broad, 0., 1.), bscale = max(s.broadScale, 1.);
    OpalSpec sb = s;
    sb.mosaic = s.mosaic * 2.5;                             // broad sheets bend more: the lit part rolls across
    vec3 fire = vec3(0);
    float Tacc = 1., best = -1.;
    for (int k = 0; k < OPAL_LAYER_MAX; k++) {
        if (k >= K || s.fire <= 0. || zbar <= 0.) break;
        float z = (float(k) + .5) * dz, t = z / cosV;
        if (t > path) break;
        vec3 x = p + vi * t;
        vec3 xq = x / dsc;
        if (s.warp > 0.)                                    // gentle, low-frequency bend of the facets only
            xq += 2. * s.warp * (vec3(vnoise(xq * .35 + s.seed), vnoise(xq * .35 + 31.4 + s.seed), vnoise(xq * .35 + 57.2 + s.seed)) - .5);
        // top sample is crisp (border fade = soft); deeper samples are blurred by the depth they stand
        // for (slab sweep grows with depth) — parallax blur only by depth, no stair-steps between layers
        float fdep = float(k) / float(K);
        float fade = soft + sweepZ * dz * (.5 + 6. * fdep);
        OpalHit h = opalLattice(xq, fade, 0., s, ax, ta, tb, n, lin, vin, sunIn);
        float wc = 0.;
        OpalHit hb;
        if (bfrac > 0.) {                                   // broad flashes: a coarse lattice owns a fraction of space
            hb = opalLattice(xq / bscale, fade / bscale, 19.7, sb, ax, ta, tb, n, lin, vin, sunIn);
            wc = mix(step(hb.id2, bfrac), step(hb.id1, bfrac), hb.wA);
        }
        vec3 resp = h.resp;
        float o1 = h.o1, m1 = h.m1, seamM = h.seamM, mk = h.mix2, lam1 = h.lam1, id1 = h.id1, b = h.b;
        vec3 g1 = h.g1;
        if (wc > 0.) {
            resp = mix(resp, hb.resp, wc);
            mk = mix(mk, hb.mix2, wc);
            if (wc > .5) { o1 = hb.o1; m1 = hb.m1; seamM = hb.seamM; lam1 = hb.lam1; id1 = hb.id1; g1 = hb.g1; b = hb.b * bscale; }
        }
        vec3 att = exp(-sigT * (t + z / cosL));
        resp *= rLayer * att * Tacc * (1. - .75 * fdep) / (1. - .375 * float(K - 1) / float(K));
        fire += resp;
        float score = dot(resp, vec3(.2126, .7152, .0722));
        if (k == 0) { r.seam = b; r.potch = 1. - o1 * seamM; r.id = id1; r.plane = g1; r.lambda = lam1; }
        if (score > best && score > 1e-5) { best = score; r.id = id1; r.plane = g1; r.lambda = lam1; r.depth = z; }
        r.bragg = max(r.bragg, mk);
        Tacc *= 1. - .36 * rLayer * mk;                     // a lit domain removes its band (Y ≈ .36 of white)
    }
    fire *= max(s.fire, 0.);

    // host: opalescent single scatter over the visible body + lit potch backing
    float clar = clamp(s.clarity, 0., 1.);
    float tbar = min(zbar / cosV, path);       // potch starts at the bar bottom (or wherever the ray would exit)
    float Lv = mix(tbar, path, clar);
    float kl = cosV / cosL;
    vec3 body = sigS * opalExpInt(sigT * (1. + kl), Lv) * (sunIn * cosL + s.sky);
    if (clar < 1.) {
        vec3 bc = pow(max(s.body, 0.), vec3(2.2));
        body += (1. - clar) * Tacc * bc * exp(-sigT * tbar * (1. + kl)) * (sunIn * cosL + s.sky);
    }
    float Tout = 1. - opalFresnel(1., ior);
    vec3 trans = exp(-sigT * path) * clar * Tacc * Tout;

    // boulder matrix: ironstone exposed at the surface (opaque, shaded by the caller as albedo)
    float m = 0.;
    if (s.matrix > 0.) {
        float f = fbm(p / sc * .3 + s.seed * 3.3);
        float thr = mix(.78, .3, clamp(s.matrix, 0., 1.));
        m = smoothstep(thr - .03, thr + .03, f);
    }
    r.matrix = m;
    r.fire = Tv0 * fire * (1. - m);
    r.body = Tv0 * body * (1. - m);
    r.transmit = Tv0 * trans * (1. - m);
    r.color = r.fire + r.body;
    r.rough = mix(mix(.42, .045, clamp(s.polish, 0., 1.)), .09, m);  // ironstone takes a slightly duller polish
    return r;
}

// Draft entry point: default spec, the draft scene's light direction.
OpalDomain opalDomains(vec3 p, vec3 normal, vec3 view, float size) {
    return opalDomains(p, normal, view, size, normalize(vec3(-.55, .8, .4)), opalSpec());
}
