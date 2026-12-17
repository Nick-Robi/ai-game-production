// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-20-wrinkle
// 20 wrinkle — compression folds in thin cloth (satin, silk, sheeting).
//
// Process. Cloth resists stretch but not bending, so compression buckles it into
// folds. A fold is a long ridge; neighbouring folds never cross (the sheet would have
// to pass through itself), they run side by side and, where the fold spacing changes,
// two folds merge into one in a Y-junction. Fold height is bounded by fold spacing:
// a sheet lying on a table cannot be steeper than its folds are wide.
//
// Model. All folds are the level sets of ONE smooth phase field psi (crests on
// integer psi, in the no-split case), so they cannot cross:
//   * a uniform family across the compression direction `dir`:  dot(p, dir) / wavelength
//   * each gather point adds a source  Q * angle / TAU  (Q = folds leaving it, an
//     integer, so psi wraps continuously around the point); within `reach` of the
//     point the uniform family fades out, so its folds radiate in every direction;
//   * meander / zigzag are a smooth domain warp with |grad| < 1 (one-to-one), so they
//     bend folds but cannot create loops or new fold ends.
// The coarse spacing is Lambda = 1 / |grad psi|. Inside each coarse cell the profile
// holds one crest (a = 0) or two twin crests at +-a (a = 1/4: evenly spaced, the
// spacing halves). a varies smoothly in space, so a crest splits / merges in a
// Y-junction with no phase jump. Around a gather the twins sit where the fan is tight
// (Lambda < ~.35..1.1 wavelengths, jittered per place): many fine folds near the
// point merge pairwise outward, so the fold count halves. Profile per cell,
// v = |u| (u = phase offset -.5...5):
//
//      p   1 |     __            __              outer side: .5 + .5 cos(pi (v-a)/(.5-a))
//          |    /    \  ____  /    \            inner side: 1 - D (1 - cos(pi (a-v)/a)) / 2
//        0 |___/      \/    \/      \___        D = a^2 / (.5-a)^2: full-depth valley at a = 1/4,
//            -.5     -a  0   a      .5          no valley at a = 0, curvature equal on both sides
//
// p has zero slope on every crest and valley and at the cell edges, so the field is C1
// (C2 at crests) everywhere, whatever a does from one cell to the next. Valleys sit at
// height 0 and crests at A, so the amplitude A may also vary freely:
//   A = ridge * Le * fade(Le) * envelope * strength noise,  Le = Lambda (1 - 2a)
// proportional to the actual fold spacing Le (twins are half as tall as the fold they
// merge into), so the slope is bounded (a height field cannot fold through itself, and
// a fold gets wider rather than steeper); it is zero at a gather point (Lambda ~ r,
// envelope rising from 0) where the cloth is held compact, peaks a little way out and
// decays with `reach`. Where the spacing grows very wide (> 2 wavelengths) the folds
// fade instead of rising into broad lumps.
//
// Topology note. A gather in a uniform field must leave a saddle of psi somewhere
// (Poincare-Hopf), on the side the uniform folds come from: there the spacing is
// unbounded, the folds fade and the area reads as a smooth lens with folds wrapping
// around it. Keep compression 0 near a dominant gather (as the demo does) or keep that
// side out of frame.
//
// v3 changes. v2 built one phase field per family (with floor(log2 r) levels for the
// radiating ones), blended the families' heights and pinched valleys into V creases:
// ridges of different families crossed and doubled ("ghost edges"), levels switched
// into terraces, the gather collapsed into a pit of folded-in ridges. Now one phase
// field, a C1 profile and spacing-proportional amplitude. Field meanings changed:
//   ridge    fold height / actual fold spacing (was ridge half width / wavelength)
//   sharp    valley tightness: 0 sinusoidal, 1 valley twice as curved as the crest
//            (never a zero-radius crease; crests get correspondingly broader)
//   meander  domain-warp wander, wavelengths (was a phase offset)
//   branch   noise-placed twinning (Y-junction pairs) of the parallel family
//   gather   .w is rounded to an integer fold count (needed for a continuous wrap)
//   reach    also the radius over which a gather replaces the uniform family
//   zigzag   short-scale domain-warp wander, wavelengths (was interference buckling
//            between families, which no longer exist separately)
//   crease   shallow puckers across the folds, fraction of the local fold height;
//            smooth troughs, no knife edges (they do not read at the demo's scale)
// Appended: spec `knot` (height of the compact bunch at each gather point, in
// wavelengths); function wrinkleSlope(spec) (bound on |grad h|).
//
// Spec (uv units; supported extremes):
//   dir          compression direction of the parallel family (normalised; zero vector ok)
//   compression  strength of the parallel family (0 = off)                   0..1
//   wavelength   parallel fold spacing (uv, > 0 required)                    .5..2
//   ridge        fold height / fold spacing, 0 = flat                        0...6
//   sharp        valley tightness                                            0..1
//   meander      lateral wander, wavelengths (0 = straight)                  0...4
//   branch       Y-junction twinning of the parallel family (0 = none)       0..1
//   gather[3]    xy = gather point, z = strength (0 = off), w = folds leaving it
//                (rounded; >= 1 when z > 0; below ~8 the pairwise merges sit
//                close to the point and look like hooks)                     8..16
//   reach        decay radius of gather compression (uv, > 0 required)       .5..6
//   zigzag       short-scale wander, wavelengths (0 = off)                   0...1
//                (keep 1.1 meander + 2.3 zigzag < 1: the warp must stay one-to-one)
//   crease       puckers across the folds, fraction of fold height (0 = off) 0...5
//   creaseScale  pucker spacing / wavelength (> 0 required when crease > 0)  .2..2
//   knot         bunch height at a gather point, wavelengths (0 = none)      0...4
//   weave        satin thread relief (a pillow per float), wavelengths (0 = off;
//                adds 4.5 weave * wavelength * threads to the slope bound)  0...002
//   threads      threads per uv (0 = no thread pattern; masks then constant) 50..400
//
// Result:
//   h            height in uv units, >= 0 (valleys on the base plane)
//   grad         d h / d uv of the fold layer (amplitude and split variation ignored)
//   crease       0..1 valley mask: 1 at the bottom of a valley, weighted by the local
//                fold height (a stable function of the geometry: no ids)
//   compression  0..1 local compression (fold envelope)
//   foldDir      unit direction along the folds (perpendicular to grad psi)
//   thread       0..1 satin thread profile; warp 1 where a warp float faces up
//
// Marching: |grad h| <= wrinkleSlope(spec); for a world height h(p.xz * UV) / UV return
// (y - h) / sqrt(1 + slope^2) at STEP_SCALE .8. Demo spec: slope 3.8 (true max ~2).
// Cost: 6 noised (warp), 3 vnoise (envelope, twins, strength), 1 atan + 1 log + 1 exp
// per active gather, crease 2 vnoise. No loops beyond the 3 gather slots.
//
// Fibre revision (lib 00_fibre). Appended function, nothing existing changed:
//   satinFloat(t, repeat, step)   float structure of a satin face for shading (which
//                                 thread faces up, position along its float, across it)
// The satin scene (scenes/20_wrinkle.glsl) lights the face with fibre lobes (STUDY_OPTICS)
// around the warp direction the sheet carries through the wrinkles (the height field's
// own d/dz): narrow R (beta .075, x1.5 for the packed float layer), TRT coloured by the
// dye, a body (multiple-scattering) term, and on flanks facing away from the light the
// light transmitted through the thin shell and the hollow of the fold (TT). Where floats
// resolve (>= ~2-5 px) each float bows, filament bundles lie slightly off axis and the
// interlacing points dimple; where they do not, those tilts widen the lobe instead (beta
// .075 -> .085): the structure is band-limited, never aliased streaks.
// Fibre kinds: 0 very sparse broken filaments lying along the floats (~140 per 10 cm
// square, 12 um), 1 a few filaments escaping the hem bead; both fade out where they are
// under ~.1 px wide, so they only show in close / macro views (by design: filament satin
// hardly sheds). Approximations: analytic lobes, the transmission walk counts sheet layers
// by path length (no scattering inside the hollow). Fallback (FIBRE_PASS 0): identical
// shading, no filaments.

struct WrinkleSpec {
    vec2  dir;
    float compression, wavelength, ridge, sharp, meander, branch;
    vec4  gather[3];
    float reach, zigzag, crease, creaseScale, weave, threads;
    float knot;
    float secondary, swirl;
};

WrinkleSpec wrinkleSpec() {
    WrinkleSpec s;
    s.dir = vec2(1, 0); s.compression = .6; s.wavelength = 1.; s.ridge = .35; s.sharp = .5;
    s.meander = .3; s.branch = .3;
    s.gather[0] = vec4(0); s.gather[1] = vec4(0); s.gather[2] = vec4(0);
    s.reach = 3.; s.zigzag = .05; s.crease = 0.; s.creaseScale = .6; s.weave = 0.; s.threads = 160.;
    s.knot = .2;
    s.secondary = 0.; s.swirl = 0.;
    return s;
}

struct Wrinkle { float h; vec2 grad; float crease, compression; vec2 foldDir; float thread, warp; };

// Cell profile. u = phase offset from the cell centre (-.5...5), a = twin offset 0..1/4.
// Returns (p 0..1, dp/du).
vec2 wrinkle_profile(float u, float a) {
    float v = abs(u), sg = u < 0. ? -1. : 1.;
    if (v >= a) {
        float k = PI / (.5 - a), x = (v - a) * k;
        return vec2(.5 + .5 * cos(x), -.5 * k * sin(x) * sg);
    }
    float D = a * a / ((.5 - a) * (.5 - a)), k = PI / max(a, 1e-6), x = (a - v) * k;
    return vec2(1. - .5 * D * (1. - cos(x)), .5 * D * k * sin(x) * sg);
}

// Bound on |grad h| (uv units). Amplitude = ridge * actual fold spacing (<= 1.45 x with
// the strength noise) and the profile slope is <= pi per actual fold, the sharpening
// multiplies its peak by <= (1 + .3 sharp). The rest covers amplitude and split
// variation: the spacing around a gather grows as TAU r / Q, a mixed field (parallel
// family + gather) has saddles where the spacing changes fast; the knot is a gaussian
// of height `knot`. Measured with tests/20_wrinkle__slope.glsl, true max / bound:
// scene spec 2.0 / 3.8, 3 folds 4.3 / 4.7, + compression .6 4.3 / 5.5, parallel family
// only (branch 1) 1.9 / 3.1, everything high (ridge .6, sharp 1, crease .5, knot .4,
// gather 3, compression .6) 6.8 / 10.5.
float wrinkleSlope(WrinkleSpec s) {
    float qmin = 1e3, gat = 0.;
    for (int k = 0; k < 3; k++) if (s.gather[k].z > 0.) {
        qmin = min(qmin, max(floor(s.gather[k].w + .5), 1.));
        gat = 1.;
    }
    float mixed = s.compression > 0. ? 5.5 * gat : 0.;
    // The secondary buckles sit in the main valleys and the knot where the main folds are
    // flat, so their slopes do not add in full (weights checked with the probe).
    return s.ridge * (1.45 * PI * (1. + .5 * s.sharp) + 2. + 1.45 * TAU / qmin + mixed + 1.5 * s.secondary)
         * (1. + .5 * s.crease) + 1.2 * s.knot + 1.42 * PI * s.weave * s.wavelength * s.threads;
}

Wrinkle wrinkle(vec2 p, WrinkleSpec s) {
    float lambda = s.wavelength;
    vec2 dir = dot(s.dir, s.dir) > 0. ? normalize(s.dir) : vec2(1, 0);

    // ---- meander / zigzag: a smooth domain warp x = p + o(p). With |grad o| < 1 the
    // warp is one-to-one, so it bends folds without creating new fold ends or loops
    // (adding noise to psi instead makes closed rings wherever it beats grad psi).
    float invL = 1. / lambda;
    vec2 ow = vec2(0), jx = vec2(0), jy = vec2(0);
    if (s.meander != 0.) {
        vec2 p1 = p * (.3 * invL);
        vec3 m1 = noised(p1), m1b = noised(p1 + 17.3);
        ow += lambda * s.meander * (2. * vec2(m1.x, m1b.x) - 1.);
        jx += (2. * .3) * s.meander * m1.yz;
        jy += (2. * .3) * s.meander * m1b.yz;
    }
    if (s.zigzag != 0.) {
        vec2 p2 = p * (.6 * invL);
        vec3 m2 = noised(p2 + 5.7), m2b = noised(p2 + 31.1);
        ow += lambda * s.zigzag * (2. * vec2(m2.x, m2b.x) - 1.);
        jx += (2. * .6) * s.zigzag * m2.yz;
        jy += (2. * .6) * s.zigzag * m2b.yz;
    }
    // The warp fades to 0 at each gather point (radius ~1.2 wavelengths) so the gather
    // (and anything a scene pins there) stays exactly at gather.xy.
    float inv144 = 1. / (1.44 * lambda * lambda);
    float wf = 1.; vec2 gwf = vec2(0);
    for (int k = 0; k < 3; k++) {
        vec4 G = s.gather[k];
        if (G.z <= 0.) continue;
        vec2 r = p - G.xy;
        float e = sat(G.z) * exp(-dot(r, r) * inv144);
        wf -= e; gwf += (e * 2. * inv144) * r;
    }
    if (wf < 0.) { wf = 0.; gwf = vec2(0); }
    jx = wf * jx + ow.x * gwf; jy = wf * jy + ow.y * gwf;
    vec2 x = p + wf * ow;

    // ---- one phase field: uniform family + sources. Around a gather point the uniform
    // family fades (weight f, gaussian of radius `reach`) so its folds radiate in every
    // direction; the uniform term is taken about the gather point so the fade stays a
    // bounded, smooth change of psi.
    float on = s.compression > 0. ? 1. : 0.;
    vec2 perp = vec2(dir.y, -dir.x);
    float psi = on * dot(x, dir) * invL;
    float phi = on * dot(x, perp) * invL;               // conjugate: runs along the folds
    vec2 g = (on * invL) * dir;
    float env = s.compression > 0. ? s.compression * (.6 + .8 * vnoise(p * (.11 * invL) + 2.1)) : 0.;
    float invReach = 1. / s.reach, invReach2 = invReach * invReach;
    float inv18 = 1. / (.18 * lambda * lambda), inv12 = 1. / (1.2 * lambda);
    float knot = 0., secW = 0.;
    for (int k = 0; k < 3; k++) {
        vec4 G = s.gather[k];
        if (G.z <= 0.) continue;
        vec2 r = x - G.xy;
        float r2 = max(dot(r, r), 1e-8), rl = sqrt(r2), invRl = 1. / rl;
        float Q = max(floor(G.w + .5), 1.), qTau = Q * (1. / TAU);
        float gz = sat(G.z);
        psi += qTau * atan(r.y, r.x);
        phi += qTau * log(rl);
        g += (qTau / r2) * vec2(-r.y, r.x);
        // swirl: psi += swirl ln(r / (r + wavelength)) turns the folds into spirals that
        // leave the knot tangentially and straighten to radial a wavelength out
        float sw = s.swirl * gz;
        if (sw != 0.) {
            psi += sw * log(rl / (rl + lambda));
            g += (sw * (invRl - 1. / (rl + lambda)) * invRl) * r;
        }
        if (on > 0.) {
            float f = gz * exp(-r2 * invReach2);
            float ux = dot(r, dir) * invL;
            psi -= f * ux;
            phi -= f * dot(r, perp) * invL;
            g -= f * (dir * invL - (2. * ux * invReach2) * r);
        }
        // compression around the point: held compact at the point, peaks, decays with reach
        float rise = smoothstep(0., .8 * lambda, rl);
        env += G.z * rise * exp(-rl * invReach);
        knot += gz * exp(-r2 * inv18);
        if (s.secondary > 0.) secW += gz * exp(-rl * inv12) * smoothstep(.2 * lambda, .7 * lambda, rl);
    }
    g += g.x * jx + g.y * jy;                              // chain rule through the warp
    float gl = length(g);
    float Lam = 1. / max(gl, 1e-4);                        // coarse fold spacing
    env = sat(env);
    // ---- twins: fine folds where the coarse spacing is small: around a gather they
    // merge outward, each pair at its own radius (jit varies slowly, so a Y-junction is
    // long). Noise-placed twins (`branch`) for the parallel family: a patch of twins is
    // a split followed by a merge (an elongated eye), so keep branch low near gathers.
    // (Splitting again where a fan grows wide was tried: merge-then-split within one
    // wavelength of radius makes hooked loops, so wide fans fade out instead.)
    float jit = .5 + vnoise(x * (.3 * invL) + 4.4);
    float near = 1. - smoothstep(.35 * lambda, 1.1 * lambda, Lam * jit);
    float br = (s.branch > 0. && near < 1.) ? s.branch * smoothstep(.45, .75, vnoise(x * (.22 * invL) + 9.1)) : 0.;
    float a = .25 * sat(near + br);
    // ---- profile and amplitude
    float u = fract(psi + .5) - .5;
    vec2 pr = wrinkle_profile(u, a);
    // sharpen: q = p + k p (1 - p)^2, k = 2 sharp: q'(0) = 1 + k (valley curvature x(1 + k),
    // tight but finite), q'(1) = 1 (crest unchanged, still round), monotone, C1
    float kq = 2. * s.sharp, om = 1. - pr.x;
    float q = pr.x + kq * pr.x * om * om;
    float dq = (1. + kq * om * (1. - 3. * pr.x)) * pr.y;
    // Amplitude ~ the actual fold spacing Lam (1 - 2a) (twins are half as tall as the fold
    // they merge into: self-similar folds, bounded slope). It fades where the spacing
    // grows very wide (stagnation zones between families) instead of rising into a
    // broad lump. Fold-to-fold strength varies (noise at about the fold spacing).
    float Le = Lam * (1. - 2. * a);
    float A = s.ridge * Le * fallstep(2. * lambda, 4. * lambda, Le) * env
            * (.55 + .9 * vnoise(x * .5 / lambda + 7.7));

    Wrinkle o;
    o.h = A * q;
    o.grad = A * dq * g;
    // valley mask, weighted by how deep the local folds actually are (0 on a flat sheet)
    o.crease = (1. - smoothstep(0., .35, q)) * sat(A / (.08 * lambda));
    o.compression = env;
    vec2 n = g / max(gl, 1e-6);
    o.foldDir = gl > 1e-6 ? vec2(-n.y, n.x) : vec2(-dir.y, dir.x);

    // ---- bunch at each gather point: a low round knot of gathered cloth
    o.h += s.knot * lambda * knot;

    // ---- secondary buckles: a small fold lying in each main valley near a gather,
    // dying out within ~a wavelength (a C1 bump of half width .2 cell)
    if (s.secondary > 0. && secW > 0.) {
        float v2 = abs(fract(psi) - .5) * 5.;
        if (v2 < 1.) {
            float t2 = 1. - v2 * v2;
            float A2 = s.secondary * .35 * s.ridge * min(Lam, 2. * lambda) * sat(secW)
                     * (.4 + 1.2 * vnoise(x * (.9 * invL) + 2.9));
            o.h += A2 * t2 * t2;
        }
    }

    // ---- puckers across the folds: shallow smooth troughs, sparse, in the fold height
    if (s.crease > 0. && A > 0. && q > 0. && q < 1.) {
        float cs = s.creaseScale * lambda, invCs = 1. / cs;
        float dash = smoothstep(.55, .85, vnoise(p * (.35 * invCs) + 3.1));
        if (dash > 0.) {
            float along = phi * lambda;
            float tr = .5 + .5 * cos(TAU * (along * invCs + .6 * vnoise(p * (.5 * invCs))));
            o.h -= s.crease * A * q * (1. - q) * 2. * tr * tr * dash;
        }
    }

    // ---- satin weave on the cloth's own axes (warp along uv.y): 4/1 satin, step 2.
    // Masks (`warp`, `thread`) switch per thread cell, as weave does; the relief is a
    // pillow per float, zero on every cell edge, so the height stays continuous.
    vec2 tq = p * s.threads;
    vec2 ti = floor(tq), tf = fract(tq);
    o.warp = mod(ti.y - 2. * ti.x, 5.) < .5 ? 0. : 1.;
    float across = o.warp > .5 ? tf.x : tf.y;
    o.thread = sqrt(max(1. - (2. * across - 1.) * (2. * across - 1.), 0.));
    if (s.weave > 0.) o.h += s.weave * lambda * sin(PI * tf.x) * sin(PI * tf.y);
    return o;
}

// Satin float structure for shading (no relief): warp threads one per unit of t.x, weft
// one per unit of t.y; warp i passes under weft j where mod(j - step i, repeat) == 0 and
// floats over the other repeat - 1 wefts (5-end satin: repeat 5, step 2; the interlacing
// points scatter so no twill line forms). Returns
//   x  1 where a warp float faces up, 0 on the weft interlacing point
//   y  position along the float 0..1 (interlacing to interlacing; on the interlacing cell,
//      position across that short weft float)
//   z  across the visible thread -1..1
//   w  thread id 0..1 (per warp, or per weft on an interlacing cell)
// Each warp float bows up a little between its interlacings, so its filaments tilt by
// ~ +-bow along it (scene side: T += n * bow * cos(PI y)).
vec4 satinFloat(vec2 t, float repeat, float step_) {
    vec2 c = floor(t), f = t - c;
    float k = mod(c.y - step_ * c.x, repeat);
    if (k < .5) return vec4(0., f.x, 2. * f.y - 1., hash12(vec2(13.7, c.y)));
    return vec4(1., (k - 1. + f.y) / (repeat - 1.), 2. * f.x - 1., hash12(vec2(c.x, 7.13)));
}
