// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-04-jelly
// =============================================================================
// 04 · jelly — an unmoulded gelatin: tiered fluted mould shape, gravity slump,
//              wet contact film, and the optics of a coloured clear gel
// =============================================================================
// Real structure. A jelly is a cast of its mould turned upside down: the mould's
// wide opening becomes the flat base, its fluted wall becomes vertical ribs
// (convex lobes separated by sharp-but-rounded inward creases that run without
// a break from the foot, over the shoulder step, onto the crown, where they
// converge on the centre), and the mould's bottom becomes a smaller upper tier
// with a domed top and often a small central dimple. Gelatin is a soft solid
// (shear modulus ~ 1-5 kPa): it holds the mould shape but sags under its own
// weight, so the crown drops, the lower body barrels out (volume is
// conserved: water does not compress), and the creases near the base, which
// carry the most load, open up and soften. It sits flat on the plate; syneresis
// water and the warm-water release leave a thin wet film ring around the foot,
// and the gel meets that film in a small concave meniscus.
// Optically it is a clear, weakly scattering medium (n ≈ 1.33-1.35) with a dye
// absorbing per unit path (Beer-Lambert): thin crests read light orange-red,
// the thick core deep red, the plate is seen refracted through it, and light
// passing through the body is focused into a coloured pool on the plate instead
// of a black shadow.
//
// Model. Object frame: origin at the centre of the base, y up, base on y = 0.
// UNITS: world units; the hero scene reads 1 unit = 10 cm (absorption below is
// per world unit = per 10 cm).
//
//   1. World -> rest frame (slump, lean, wobble), inverse map:
//        c  = 1 - .5·slump                  vertical compression (crown lowers)
//        β  = (1/c - 1)/1.17                bulge amplitude
//        m(t) = 1 + β·w(t)                  radial scale, w(t) = (1-t)²(1+6t)/1.42:
//                                           .70 at the foot, peak 1 at t = .22 (a
//                                           barrel just above a slightly tucked
//                                           foot), 0 at the crown; mean m² ≈
//                                           1 + 1.17β = 1/c, so volume is conserved
//                                           to first order (≈ 1 % at slump .3)
//        x  -= lean·t² + wobble·sin(πt)     t = height fraction; lean = sideways
//                                           top shift, wobble = frozen first
//                                           jiggle mode (mid-height bow)
//        rest = (x/m, y/c, z/m)
//   2. Flute warp (star-shaped, no seam: integer N, cos(Nθ) is continuous
//      across the atan branch cut):
//        lobe(θ) = (sqrt(cos²(Nθ/2)+e²) - e) / (sqrt(1+e²) - e)   1 crest, 0 crease
//        r'      = r / (1 - a·(1 - lobe))       a = fluteDepth, e = fluteFillet
//      Scaling r (not offsetting it) makes the creases a fixed fraction of the
//      local radius: they run coherently up the wall, step in with the shoulder
//      and converge to the centre on the crown. Slump softens them toward the
//      base: a·(1 - .7σ), e + 1.2σ with σ = min(1.5·slump, 1)·(1-t)².
//   3. Profile: a 2D signed distance in (r', y_rest), revolved:
//
//        y=H  ........╭──╮╭──╮.......  dome: sphere cap through the tier rim,
//                   ╭─╯  ╰╯  ╰─╮        height crown·H, central dimple carved
//        y2   ......│          │....   upper tier: cone R2 -> R3
//                   │          │       (R2 = R1·(1-shoulder))
//        y1   ...╭──╯ fillet   ╰──╮..  shoulder step, convex arris rounded by
//                │                 │    shape.z, concave corner filleted
//                │   lower tier    │   lower tier: cone R -> R1 = R(1-taper)
//        y=0 ___╭╯_________________╰╮___ base: flat, rounded foot + contact fillet
//           ~~~~~~~~ film ~~~~~~~~~~~~~ wet film: liquid layer of thickness
//                                        filmThick·(1 - x²), x = (r'-R)/filmReach,
//                                        thinning to nothing at R + filmReach,
//                                        smooth-unioned with the body (radius
//                                        baseFillet) = the concave meniscus
//      Everything below y = 0 is cut off, so the base is exactly flat; a caller
//      sinks the body a hair (≈ .001) into its support so the contact is closed.
//
// API
//   struct GelatinSpec            shape controls + optical constants (below)
//   GelatinSpec gelatinSpec()     defaults
//   Gelatin gelatinMould(p, shape, flutes, slump)          draft signature, defaults
//   Gelatin gelatinMould(p, shape, flutes, slump, spec)
//     p       object-frame point; shape = (base radius R, height H, edge radius);
//     flutes  number of lobes, rounded to an integer >= 0 (0 = plain);
//     slump   [0, .3] gravity sag amount (0 = mould-fresh, .3 = very soft).
//   Helpers (all take the same shape/flutes/slump/spec, object frame):
//     gelatinNormal(p, ...)                 outward unit normal
//     gelatinFresnel(cosI, n1, n2)          exact unpolarised dielectric Fresnel
//     gelatinBeer(len, spec)                RGB transmittance exp(-len·(absorb+scatter))
//     gelatinPhase(cosT, g)                 Henyey-Greenstein phase, sr⁻¹
//     gelatinTrace(p, dir, ...)             march the interior from p (just inside)
//                                           to the exit, refract out, up to 2 TIR
//                                           bounces -> GelatinPath (true path length)
//     gelatinChord(p, dir, ...)             straight interior length to the surface
//     gelatinHit(ro, rd, tmax, ...)         outside sphere trace, t or -1
//     gelatinLight(P, L, spread, ...)       RGB transmitted-light factor at a point
//                                           P outside / under the gel for light along
//                                           L: 1 unoccluded, < 1 tinted shadow,
//                                           > 1 caustic (method under bounds)
//     gelatinGlow(p, dir, len, L, ...)      sun light scattered toward the eye along
//                                           an interior segment (single HG scatter +
//                                           albedo-weighted isotropic higher orders;
//                                           multiply by the sun radiance)
//
// Spec (GelatinSpec). Amounts accept exactly 0.                     default  range
//   shoulder     upper tier step-in, fraction of R1 (0 = one tier)     .2   [0, .45]
//   tierSplit    shoulder height, fraction of H                        .55  [.2, .9]
//   taper        wall taper per tier, fraction of radius               .08  [0, .4]
//   crown        dome height, fraction of H (0 = flat top)             .16  [0, .3]
//   dimple       central dimple depth, world                           .022 [0, .06]
//   fluteDepth   crease depth a, fraction of the local radius          .10  [0, .2]
//   fluteFillet  crease fillet e (0 = knife crease, 1 = sinusoid)      .22  [0, 1]
//   lean         sideways shift of the top, world (+x)                 0    [-.1, .1]
//   wobble       mid-height bow (first jiggle mode), world (+x)        0    [-.05, .05]
//   baseFillet   meniscus / contact fillet radius, world               .025 [0, .05]
//   filmReach    wet film reach beyond the foot, world                 .04  [0, .1]
//   filmThick    wet film thickness, world (sink the body >= 0 below    .005 [0, .01]
//                the support so 0 vanishes into it)
//   ior          refractive index (gelatin ≈ water + 2-4 % solids)     1.34 [1, 1.6]
//   absorb       absorption σa, per world unit, linear RGB              (.25, 4.5, 7)  >= 0
//                (strawberry red; through 2 cm keeps 95/41/25 %, through
//                8 cm 82/3/0.4 %: orange crests, deep red core)
//   scatter      scattering coefficient σs, per world unit (haze)      1.2  [0, 6]
//   phaseG       HG asymmetry (gel scatter is forward)                 .55  [-.9, .9]
//
// Result (Gelatin)   — draft fields first, same names
//   d          signed distance, world (conservative, see bounds)
//   flute      lobe profile 1 crest .. 0 crease (draft: .5+.5cos, now crisp lobes)
//   depthHint  radial depth sqrt(1 - (r'/R)²), 1 on the axis, 0 at the foot radius
//   strain     compressive slump strain, 2(1-c)(1-t): 0 at the crown, 2(1-c) at the base
//              (draft: height fraction; that is now `height`)
//   rest       rest-frame point (slump/lean removed, before the flute warp)
//   height     rest height fraction t 0..1;  tier  0 lower .. 1 upper (smooth over the arris)
//   crease     narrow crease mask (1-lobe)^4;  film  1 on the wet film ring
//   lip        the Lipschitz bound the distance was divided by
//
// Numerical bounds.
//   The returned distance is d_profile / (Lw · Lf). Lf bounds the rest-frame
//   Jacobian: diag(1/m, 1/c) plus the y-shear b = (R+filmReach)·2.9β/(cH) +
//   (2|lean| + π|wobble|)/(cH) (|w'| ≤ 2.9); σmax of [[1, b], [0, 1/c]] is used.
//   Lw bounds the flute warp: |∂r'/∂r| ≤ g = 1/(1-a),
//   |∂r'/(r∂θ)| ≤ a·g²·(N/2)·(1/sqrt(1+e))/(sqrt(1+e²)-e) (max of
//   c·sqrt(1-c²)/sqrt(c²+e²) ≤ 1/sqrt(1+e), checked numerically on e ∈ [0,1]),
//   plus the y-variation of a, e under slump; σmax of the 2-column Jacobian
//   [∇r', ŷ] is used. Profile pieces are exact cone/sphere distances combined by
//   polynomial smin/smax (Lipschitz ≤ 1); the film is a height field divided by
//   sqrt(1 + (2·filmThick/filmReach)²). Defaults: Lw 1.39, Lf 1.07, L ≈ 1.49
//   (|∇d| ≈ .67); high_all (16 flutes, a .2, e 0, slump .3, lean .1, wobble .05,
//   film ×2) Lw 2.84, Lf 1.69, L ≈ 4.8 (more steps). Recommended STEP_SCALE .85-.9.
//   gelatinMould culls: beyond .05 of a bounding cylinder it returns the
//   cylinder distance (a lower bound, so the switch can only shorten steps, but
//   it jumps there); gelatinDist never culls and is what the clearance-based
//   helpers (penumbra) use, so they see a continuous field.
//   Interior marches: 64 steps (chord 48), min step 1e-3, exit when -d < 4e-4
//   after the first 3e-3 (the caller's hit tolerance can leave the start point
//   just outside); path length error < 1.5e-3 world. Normals: tetrahedron,
//   eps 1.5e-3. Outside hits: 48 steps, hit at d < 5e-4.
//   gelatinLight. The straight ray along L decides lit / shadowed on the real
//   fluted body, with a soft-shadow penumbra (clearance 10·d/t) at the
//   silhouette. In the shadow, the backward ray along L and two neighbours
//   (h = .01 rad) are refracted through the flute-free body without film (the
//   crest envelope: flute-scale lenses make the direction map oscillate; a
//   Newton search for the exact root was tried and diverged). Their exit
//   directions give the deviation and the Jacobian J of the direction map;
//   the beam is treated paraxially:
//     E/E0 = T·exp(-2(1-cos dev)/spread²)/|det J|  +  diffuse
//   with |det J| clamped to [1/6, ∞) (caustic gain ≤ 6), T the Beer-Lambert ×
//   Fresnel transmittance, spread (rad) the deviation the soft light still
//   covers, and diffuse = .3·(1-e^{-σs·len})·e^{-σa·len} the light scattered
//   out of the beam toward the plate (a red glow throughout the shadow).
//
// Changes from the draft. API: draft entry point kept (now = defaults with
// edge radius shape.z); new GelatinSpec + overload, optical helpers, result
// fields appended (`strain` changed meaning, see above). Behaviour: the draft
// was a sheared, tapered cylinder with cosine flutes faded in/out by height
// (mushy, vanishing at the top), a flat cap, distance × .52 by guess, and no
// optics in the lib. Now: two-tier mould profile with dome and dimple, crisp
// filleted flutes coherent from foot to crown centre, volume-conserving sag with
// base bulge (instead of shear), lean/wobble, flat base with meniscus and wet
// film, an analytic distance bound, and refraction / Beer-Lambert / caustic /
// single-scatter helpers so the scene can render the gel as a transparent body.
//
// Known limitations. Slump is a kinematic sag (no elastic solve); volume is
// only conserved to first order. Flutes are a radial scale, so on a strongly
// leaning body the crease planes stay vertical in the rest frame (they shear
// with it). Interior light paths ignore refraction at the light-side entry
// (gelatinGlow) and partial internal reflections (only TIR bounces are
// followed; a ray still trapped after 3 segments is let out unattenuated by
// Fresnel). gelatinLight is a paraxial one-beam estimate on the flute-free
// body: no flute-scale caustic stripes, a single root (multiple overlapping
// images of the light are not summed), and the diffuse term is a fixed
// fraction rather than a transport solution.
// =============================================================================

struct GelatinSpec {
    float shoulder, tierSplit, taper, crown, dimple;
    float fluteDepth, fluteFillet;
    float lean, wobble;
    float baseFillet, filmReach, filmThick;
    float ior;
    vec3  absorb;
    float scatter, phaseG;
};

GelatinSpec gelatinSpec() {
    return GelatinSpec(.2, .55, .08, .16, .022,
                       .1, .22,
                       0., 0.,
                       .025, .04, .005,
                       1.34, vec3(.25, 4.5, 7.), 1.2, .55);
}

struct Gelatin { float d; float flute; float depthHint; float strain; vec3 rest; float height; float tier; float crease; float film; float lip; };

float gelatin_dot2(vec2 v) { return dot(v, v); }

// Exact 2D distance to a capped cone in (r, y): base y0 radius r0, top y1 radius r1.
float gelatin_cone(vec2 q, float y0, float y1, float r0, float r1) {
    float h = .5 * max(y1 - y0, 1e-4);
    q.y -= .5 * (y0 + y1);
    vec2 k1 = vec2(r1, h), k2 = vec2(r1 - r0, 2. * h);
    vec2 ca = vec2(q.x - min(q.x, q.y < 0. ? r0 : r1), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / gelatin_dot2(k2), 0., 1.);
    float s = (cb.x < 0. && ca.y < 0.) ? -1. : 1.;
    return s * sqrt(min(gelatin_dot2(ca), gelatin_dot2(cb)));
}

// Rounded capped cone (edges rounded by rr, rr clamped to fit).
float gelatin_roundCone(vec2 q, float y0, float y1, float r0, float r1, float rr) {
    rr = clamp(rr, 0., .45 * min(y1 - y0, min(r0, r1)));
    return gelatin_cone(q, y0 + rr, y1 - rr, max(r0 - rr, 0.), max(r1 - rr, 0.)) - rr;
}

// Mould profile in (r', y_rest). tier: 0 lower .. 1 upper.
float gelatin_profile(vec2 q, vec3 shape, GelatinSpec s, out float tier) {
    float R = max(shape.x, 1e-3), H = max(shape.y, 1e-3);
    float rr = clamp(shape.z, 0., .25 * min(R, H));
    float taper = clamp(s.taper, 0., .4);
    float y1 = H * clamp(s.tierSplit, .2, .9);
    float y2 = max(H * (1. - clamp(s.crown, 0., .3)), y1 + .05 * H);
    float hc = max(H - y2, .002 * H);
    float R1 = R * (1. - taper);
    float R2 = R1 * (1. - clamp(s.shoulder, 0., .45));
    float R3 = R2 * (1. - taper * (y2 - y1) / y1);
    // lower tier
    float dA = gelatin_roundCone(q, 0., y1, R, R1, rr);
    // upper tier: open cone from inside the lower tier to above the top, cut by the dome sphere
    float yb = y1 - 2. * rr - .01 * H, yt = H + .05 * H;
    float slope = (R2 - R3) / max(y2 - y1, 1e-4);
    float rb = R2 + slope * (y1 - yb), rt = max(R2 - slope * (yt - y1), .02 * R);
    float rho = (R3 * R3 + hc * hc) / (2. * hc);
    float dome = length(q - vec2(0., H - rho)) - rho;
    float dB = smax(gelatin_cone(q, yb, yt, rb, rt), dome, max(rr, 1e-4));
    float d = smin(dA, dB, max(1.3 * rr, 1e-4));
    float dim = clamp(s.dimple, 0., .06);
    if (dim > 0.) {
        float rd = max(.32 * R3, .01);
        d = smax(d, -(length(q - vec2(0., H + rd - dim)) - rd), max(.6 * rr, 1e-4));
    }
    tier = smoothstep(y1 - rr, y1 + rr + 1e-4, q.y);
    return d;
}

// Slump constants: (c, beta). Bulge profile w(t) = (1-t)²(1+6t)/1.42: .70 at the foot, peak 1
// at t = .22 (barrel just above a slightly tucked foot), 0 at the crown; mean of w ≈ .587, so
// mean m² ≈ 1 + 1.17β = 1/c gives β = (1/c - 1)/1.17 (volume conserved to first order).
// |w'| ≤ 2.9 (at the foot).
vec2 gelatin_slump(float slump) {
    float c = 1. - .5 * clamp(slump, 0., .3);
    return vec2(c, (1. / c - 1.) / 1.17);
}
float gelatin_bulge(float t) { return (1. - t) * (1. - t) * (1. + 6. * t) / 1.42; }

float gelatin_lipschitz(vec3 shape, float flutes, float slump, GelatinSpec s) {
    float R = max(shape.x, 1e-3), H = max(shape.y, 1e-3);
    vec2 cb = gelatin_slump(slump);
    float N = max(floor(flutes + .5), 0.);
    float a = clamp(s.fluteDepth, 0., .2), e = max(s.fluteFillet, 0.);
    float g = 1. / (1. - a);
    float gt = a * g * g * .5 * N / (sqrt(1. + e) * (sqrt(1. + e * e) - e));
    float sl = clamp(1.5 * clamp(slump, 0., .3), 0., 1.);
    float gy = (R + max(s.filmReach, 0.)) * g * g * a * sl * 2. * (.7 + 1.2) / H;
    float v2 = g * g + gt * gt + gy * gy;                     // |∇r'|²
    float T = v2 + 1., D = v2 - gy * gy;                      // Gram matrix of [∇r', ŷ]
    float Lw = sqrt(.5 * (T + sqrt(max(T * T - 4. * D, 0.))));
    float b = ((R + max(s.filmReach, 0.)) * 2.9 * cb.y + 2. * abs(s.lean) + PI * abs(s.wobble)) / (cb.x * H);
    float ic = 1. / cb.x;
    float T2 = 1. + b * b + ic * ic;
    float Lf = sqrt(.5 * (T2 + sqrt(max(T2 * T2 - 4. * ic * ic, 0.))));
    return Lw * Lf;
}

// cull: distance to the bounding cylinder beyond which that (lower-bound) distance is returned
// unrefined. Fast for the primary march, but the returned value jumps at the cull surface, so
// clearance-based helpers (penumbra, AO) use gelatinDist, which never culls.
Gelatin gelatin_eval(vec3 p, vec3 shape, float flutes, float slump, GelatinSpec s, float cull) {
    float R = max(shape.x, 1e-3), H = max(shape.y, 1e-3);
    float sl = clamp(slump, 0., .3);
    vec2 cb = gelatin_slump(sl);
    float c = cb.x, beta = cb.y;
    float fr = max(s.filmReach, 0.), ft = max(s.filmThick, 0.);
    float L = gelatin_lipschitz(shape, flutes, sl, s);

    Gelatin g;
    g.flute = 1.; g.depthHint = 0.; g.strain = 0.; g.rest = p; g.height = 0.; g.tier = 0.;
    g.crease = 0.; g.film = 0.; g.lip = L;

    // bounding cylinder (contains body, bulge, film, lean and wobble)
    float Rb = (R + fr) * (1. + beta) + abs(s.lean) + abs(s.wobble) + .02;
    float dBound = sdCylinder(p - vec3(0., .5 * H, 0.), Rb, .5 * H + .02);
    if (dBound > cull) { g.d = dBound; return g; }

    // 1. world -> rest frame
    float tw = clamp(p.y / (c * H), 0., 1.);
    vec3 q = p;
    q.x -= s.lean * tw * tw + s.wobble * sin(PI * tw);
    q.y = p.y / c;
    float tr = clamp(q.y / H, 0., 1.);
    float w = (1. - tr) * (1. - tr);
    q.xz /= 1. + beta * gelatin_bulge(tr);

    // 2. flute warp
    float N = max(floor(flutes + .5), 0.);
    float r = length(q.xz);
    vec2 dir = r > 1e-7 ? q.xz / r : vec2(1., 0.);
    float th = atan(dir.y, dir.x);
    float soft = min(1.5 * sl, 1.) * w;
    float a = clamp(s.fluteDepth, 0., .2) * (1. - .7 * soft);
    float e = max(s.fluteFillet, 0.) + 1.2 * soft;
    float c2 = .5 + .5 * cos(N * th);
    float lobe = (sqrt(c2 + e * e) - e) / (sqrt(1. + e * e) - e);
    float rp = r / (1. - a * (1. - lobe));

    // 3. profile + foot
    vec2 q2 = vec2(rp, q.y);
    float tier;
    float body = gelatin_profile(q2, shape, s, tier);
    // wet film: a thin liquid layer thinning to nothing at r' = R + filmReach (a parabolic
    // meniscus profile, slope <= 2·ft/fr, so the edge leaves no step on the plate)
    float film = max(q.y - ft, rp - R);
    if (fr > 1e-4) {
        float x = clamp((rp - R) / fr, 0., 1.), k = 2. * ft / fr;
        film = max((q.y - ft * (1. - x * x)) / sqrt(1. + k * k), rp - (R + fr));
    }
    float d = smin(body, film, max(s.baseFillet, 1e-4));
    d = max(d, -q.y);

    g.d = d / L;
    g.flute = lobe;
    g.depthHint = sqrt(max(1. - (rp / R) * (rp / R), 0.));
    g.strain = 2. * (1. - c) * (1. - tr);
    g.rest = q;
    g.height = tr;
    g.tier = tier;
    float cr = 1. - lobe;
    g.crease = cr * cr * cr * cr;
    g.film = (1. - smoothstep(ft, ft + .01, q.y)) * smoothstep(R - .03, R + .005, rp);
    return g;
}

Gelatin gelatinMould(vec3 p, vec3 shape, float flutes, float slump, GelatinSpec s) {
    return gelatin_eval(p, shape, flutes, slump, s, .05);
}

Gelatin gelatinMould(vec3 p, vec3 shape, float flutes, float slump) {
    return gelatin_eval(p, shape, flutes, slump, gelatinSpec(), .05);
}

// ------------------------------------------------------------------ optics helpers

// Continuous (never culled) signed distance, object frame.
float gelatinDist(vec3 p, vec3 shape, float flutes, float slump, GelatinSpec s) {
    return gelatin_eval(p, shape, flutes, slump, s, 1e9).d;
}

vec3 gelatinNormal(vec3 p, vec3 shape, float flutes, float slump, GelatinSpec s) {
    vec2 k = vec2(1, -1) * .0015;
    vec3 n = k.xyy * gelatinDist(p + k.xyy, shape, flutes, slump, s) + k.yyx * gelatinDist(p + k.yyx, shape, flutes, slump, s)
           + k.yxy * gelatinDist(p + k.yxy, shape, flutes, slump, s) + k.xxx * gelatinDist(p + k.xxx, shape, flutes, slump, s);
    float l = length(n);
    return l > 1e-12 ? n / l : vec3(0., 1., 0.);
}

// Exact unpolarised Fresnel reflectance from medium n1 into n2; 1 on total internal reflection.
float gelatinFresnel(float cosI, float n1, float n2) {
    cosI = clamp(cosI, 0., 1.);
    float sinT = n1 / max(n2, 1e-3) * sqrt(max(1. - cosI * cosI, 0.));
    if (sinT >= 1.) return 1.;
    float cosT = sqrt(max(1. - sinT * sinT, 0.));
    float rs = (n1 * cosI - n2 * cosT) / max(n1 * cosI + n2 * cosT, 1e-6);
    float rp = (n1 * cosT - n2 * cosI) / max(n1 * cosT + n2 * cosI, 1e-6);
    return clamp(.5 * (rs * rs + rp * rp), 0., 1.);
}

vec3 gelatinBeer(float len, GelatinSpec s) {
    return exp(-max(len, 0.) * (max(s.absorb, vec3(0.)) + max(s.scatter, 0.)));
}

float gelatinPhase(float cosT, float g) {
    g = clamp(g, -.95, .95);
    float k = max(1. + g * g - 2. * g * cosT, 1e-4);
    return (1. - g * g) / (4. * PI * k * sqrt(k));
}

struct GelatinPath { float len; float len1; vec3 exitP; vec3 exitN; vec3 dir; float weight; float bounces; };

// Straight interior distance from p (inside) to the surface along dir (unit).
float gelatinChord(vec3 p, vec3 dir, vec3 shape, float flutes, float slump, GelatinSpec s) {
    float t = 0.;
    for (int i = 0; i < 80; i++) {
        float d = -gelatinDist(p + dir * t, shape, flutes, slump, s);
        if (d < 4e-4 && t > .003) break;          // first 3e-3: entry tolerance of the caller's hit
        t += max(d, 1e-3);
    }
    return t;
}

// p just inside the surface, dir unit interior direction. Marches to the exit, refracts out;
// on total internal reflection reflects and continues (up to 2 bounces). weight = exit
// transmittance (1 - F). A ray still trapped after the 3rd segment (thin film light guide) is
// let out along its last reflected direction from the last wall with weight 1 (its Beer-Lambert
// loss over the accumulated length still applies), rather than going black.
GelatinPath gelatinTrace(vec3 p, vec3 dir, vec3 shape, float flutes, float slump, GelatinSpec s) {
    GelatinPath r;
    r.len = 0.; r.len1 = 0.; r.exitP = p; r.exitN = vec3(0., 1., 0.); r.dir = dir; r.weight = 0.; r.bounces = 0.;
    float eta = max(s.ior, 1.);
    vec3 x = p;
    for (int seg = 0; seg < 3; seg++) {
        float t = 0.;
        for (int i = 0; i < 128; i++) {
            float d = -gelatinDist(x + dir * t, shape, flutes, slump, s);
            if (d < 4e-4 && t > .003) break;
            t += max(d, 1e-3);
        }
        x += dir * t;
        r.len += t;
        if (seg == 0) r.len1 = t;
        vec3 n = gelatinNormal(x, shape, flutes, slump, s);
        float ci = abs(dot(dir, n));
        float F = gelatinFresnel(ci, eta, 1.);
        vec3 o = refract(dir, dot(dir, n) > 0. ? -n : n, eta);
        r.exitP = x; r.exitN = n;
        if (F < 1. && dot(o, o) > .25) {
            r.dir = normalize(o);
            r.weight = 1. - F;
            return r;
        }
        dir = reflect(dir, n);
        x -= n * .002;
        r.bounces += 1.;
    }
    r.dir = dir;
    r.weight = 1.;
    return r;
}

// Outside sphere trace toward the gel; returns t of the hit or -1. pen = soft-shadow style
// clearance min(k·d/t) of a missing ray (0 grazing .. 1 clear), used to soften silhouettes.
float gelatinHit(vec3 ro, vec3 rd, float tmax, vec3 shape, float flutes, float slump, GelatinSpec s, out float pen) {
    float t = 0.;
    pen = 1.;
    for (int i = 0; i < 48; i++) {
        float d = gelatinDist(ro + rd * t, shape, flutes, slump, s);
        if (d < 5e-4) { pen = 0.; return t; }
        pen = min(pen, 10. * d / max(t, .05));
        t += d;
        if (t > tmax) break;
    }
    return -1.;
}

struct GelatinRay { vec3 exitDir; vec3 T; float hit; float len; };

// One backward light ray from P along dir: through the gel if it hits it (refract in, march,
// refract out), else straight. hit = 1 if the gel was crossed.
GelatinRay gelatin_lightRay(vec3 P, vec3 dir, bool inside, float tmax, vec3 shape, float flutes, float slump, GelatinSpec s) {
    GelatinRay r;
    r.exitDir = dir; r.T = vec3(1.); r.hit = 0.; r.len = 0.;
    float eta = max(s.ior, 1.);
    if (inside) {
        GelatinPath gp = gelatinTrace(P, dir, shape, flutes, slump, s);
        r.exitDir = gp.dir; r.T = gelatinBeer(gp.len, s) * gp.weight; r.hit = 1.; r.len = gp.len;
        return r;
    }
    float pen;
    float th = gelatinHit(P, dir, tmax, shape, flutes, slump, s, pen);
    if (th < 0.) { r.T = vec3(smoothstep(0., 1., pen)); return r; }   // grazing misses: penumbra
    vec3 X = P + dir * th;
    vec3 n = gelatinNormal(X, shape, flutes, slump, s);
    float Fin = gelatinFresnel(abs(dot(dir, n)), 1., eta);
    vec3 b = refract(dir, dot(dir, n) < 0. ? n : -n, 1. / eta);
    b = dot(b, b) > .25 ? normalize(b) : dir;
    GelatinPath gp = gelatinTrace(X - n * .002, b, shape, flutes, slump, s);
    r.exitDir = gp.dir; r.T = gelatinBeer(gp.len, s) * (1. - Fin) * gp.weight; r.hit = 1.; r.len = gp.len;
    return r;
}

// Transmitted-light factor at P (outside or under the gel) for light along unit L:
// 1 unoccluded, < 1 tinted shadow, > 1 caustic.
// The straight ray decides lit / shadowed on the real (fluted) body, with a soft penumbra at
// the silhouette. In the shadow the backward ray along L and two neighbours (h = .01 rad) are
// refracted through the flute-free body (the crest envelope; flute-scale lenses would make the
// map oscillate). Their exit directions give the deviation f and the Jacobian J of the
// direction map; the beam that reaches P is treated paraxially:
//   E/E0 = T · exp(-|f|²/spread²) / |det J|          (gain capped at 6)
// |det J| < 1 where the body focuses (caustic pool), > 1 where it spreads light; T is the
// Beer-Lambert × Fresnel transmittance; spread (rad) is the deviation the light (a soft box)
// still covers: paths bent further, e.g. by total internal reflection, leave P dark.
vec3 gelatinLight(vec3 P, vec3 L, float spread, vec3 shape, float flutes, float slump, GelatinSpec s) {
    spread = max(spread, 1e-3);
    vec2 cb = gelatin_slump(slump);
    vec3 C = vec3(0., .5 * shape.y, 0.);
    float Rs = length(vec2((shape.x + max(s.filmReach, 0.)) * (1. + cb.y) + abs(s.lean) + abs(s.wobble), .5 * shape.y)) + .03;
    float tc = dot(C - P, L);
    // quick reject (margin = penumbra width of gelatinHit, d < t/10)
    if (tc < -Rs || length(C - P - L * tc) > Rs + .1 * max(tc + Rs, 0.)) return vec3(1.);
    float tmax = 2. * Rs + max(tc, 0.);
    bool inside = gelatinDist(P, shape, flutes, slump, s) < 0.;
    GelatinRay r0 = gelatin_lightRay(P, L, inside, tmax, shape, flutes, slump, s);
    if (r0.hit < .5) return r0.T;
    GelatinSpec sm = s;
    sm.fluteDepth = 0.;            // smooth lens: crest envelope, without the wet film
    sm.filmReach = 0.;
    sm.filmThick = 0.;
    bool insm = gelatinDist(P, shape, 0., slump, sm) < 0.;
    vec3 tu = normalize(cross(L, abs(L.y) < .9 ? vec3(0., 1., 0.) : vec3(1., 0., 0.))), tv = cross(L, tu);
    const float h = .01;
    GelatinRay rc = gelatin_lightRay(P, L, insm, tmax, shape, 0., slump, sm);
    GelatinRay rx = gelatin_lightRay(P, normalize(L + h * tu), insm, tmax, shape, 0., slump, sm);
    GelatinRay ry = gelatin_lightRay(P, normalize(L + h * tv), insm, tmax, shape, 0., slump, sm);
    vec2 f = vec2(dot(rc.exitDir, tu), dot(rc.exitDir, tv));
    vec2 jx = (vec2(dot(rx.exitDir, tu), dot(rx.exitDir, tv)) - f) / h;
    vec2 jy = (vec2(dot(ry.exitDir, tu), dot(ry.exitDir, tv)) - f) / h;
    float det = jx.x * jy.y - jx.y * jy.x;
    float gain = min(1. / max(abs(det), 1. / 6.), 6.);
    float dev = 1. - clamp(dot(rc.exitDir, L), -1., 1.);         // 1 - cos(deviation)
    // diffuse transmission: light scattered out of the beam along the path (1 - e^{-σs·len}),
    // absorbed on the way (e^{-σa·len}), of which ~30 % leaves toward the plate side
    float len0 = r0.len;
    vec3 diffuse = .3 * (1. - exp(-max(s.scatter, 0.) * len0)) * exp(-max(s.absorb, vec3(0.)) * len0);
    return rc.T * exp(-2. * dev / (spread * spread)) * gain + diffuse;
}

// Single-scattered light toward the eye from the interior segment p + dir·[0, len]
// (dir = refracted view direction, pointing away from the eye). Multiply by the sun radiance.
vec3 gelatinGlow(vec3 p, vec3 dir, float len, vec3 L, vec3 shape, float flutes, float slump, GelatinSpec s) {
    float sc = max(s.scatter, 0.);
    if (sc <= 0. || len <= 0.) return vec3(0.);
    vec3 ext = max(s.absorb, vec3(0.)) + sc;
    float ph = gelatinPhase(dot(L, dir), s.phaseG);
    // higher orders: isotropic, weighted by the series ω + ω² + ... = ω/(1-ω) of the single
    // scattering albedo ω = σs/σt per channel (capped at 4): red light survives many events,
    // green/blue do not, so the multiply scattered glow is redder than the single-scattered.
    vec3 om = sc / max(ext, vec3(1e-4));
    vec3 ms = min(om / max(1. - om, vec3(1e-3)), vec3(4.)) / (4. * PI);
    float ds = len / 5.;
    vec3 acc = vec3(0.);
    for (int i = 0; i < 5; i++) {
        float si = (float(i) + .5) * ds;
        float lc = gelatinChord(p + dir * si, L, shape, flutes, slump, s);
        acc += exp(-ext * (si + lc));
    }
    return acc * sc * (ph + ms) * ds;
}
