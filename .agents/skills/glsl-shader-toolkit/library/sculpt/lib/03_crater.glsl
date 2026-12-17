// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-03-crater
// =============================================================================
// 03 · crater — impact craters with size-dependent morphology, and a crater field
// =============================================================================
// Process. A hypervelocity impact excavates a transient bowl and throws its
// contents out as an ejecta blanket whose thickness falls off ~ r⁻³, with
// bright rays of finely pulverised rock streaking far beyond. Small craters stay
// simple paraboloid bowls (depth ≈ 0.2 D). Above a transition size gravity wins:
// the walls collapse into slump terraces, the floor goes flat and shallow and
// the rebounding centre freezes into a central peak. The rim is never a circle:
// it is scalloped by wall failures and its crest height wanders. Afterwards
// micrometeorite gardening degrades everything: rims soften, floors infill,
// rays darken ("space weathering"), and later impacts *overwrite* the older
// surface inside their rims.
//
//  complex (R ≫ transition)                     simple (R ≪ transition)
//      rim                          rim               rim         rim
//   ejecta ╭╮ terraces       peak  ╭╮ ejecta       ___╭╮         ╭╮___
//   ‾‾‾‾‾‾‾╯ ╲_                ╱╲     ╰‾‾‾‾‾          ╲       ╱
//              ╲__         __╱  ╲__                    ╲_____╱
//                 ╲_______╱  floor
//
// crater(q, R, age, seed, spec)  — one crater, q = offset from its centre.
//   Profile over x = |q| / R(θ), where R(θ) is the scalloped rim radius:
//   interior  D·mix(x² − 1, flat floor + terraced wall, m) + rimH·x⁴ + peak
//   exterior  rimH·x⁻³ · blanket fade      (continuous with the interior at x = 1)
//   crest     smin(interior, exterior, k(age))  — rounded, more so when old
//   infill    smax(·, −D·(1 − infill·age))      — old floors fill up flat
//   m = morphology blend simple → complex by R / transition.
//   Terraces are slump blocks: each bench tilts back toward the wall it slid
//   from and ends in an arcuate scarp whose position wanders around the rim;
//   bench surfaces carry slump hummocks.
//
// craterStamp(hOld, c) = hOld·(1 − c.cover) + c.h — the overwrite rule: inside
//   its rim a crater replaces the older relief instead of adding to it.
//
// craterField(x, spec) — power-law scatter over octaves of halving cells,
//   largest first. Each crater's relief is split into its depression
//   (min(h, 0): bowl, walls) and its raised part (max(h, 0): rim, blanket).
//   A younger crater overwrites the whole relief of its own octave under its
//   cover, and truncates the raised part (rims, blankets) of every larger, older
//   crater under its cover, so its own rim is continuous and the older rim stops
//   at it; larger depressions are kept as the slope the small crater sits on.
//   An older crater under a younger one's cover is hidden (destroyed).
//
// v3 changes.
//   · Overwrite across octaves (above). v2 only stamped within an octave and
//     added smaller craters on top of the larger relief, so an older large rim
//     ran straight through a younger small crater (conflicting rims).
//   · Crest rounding never drops below .45·rimH (v2: .15·rimH when fresh), and
//     simple-crater depth/R is .36 (v2 .42): no knife-edge "paper" rims; the
//     near rim of a fresh crater no longer grazes the march into a dark outline.
//   · Slump terraces with back-tilted benches, wandering arcuate scarps and
//     hummocky bench surfaces instead of smooth concentric steps.
//   · Ejecta hummocks are isotropic (v2 sampled them in polar coordinates,
//     which drew radial ridges that crossed younger craters); rays are albedo
//     only. High-frequency rim scallop reduced (.4 weight, 5 lobes) to bound
//     the angular slope.
//   · New result field `zone`: lower bound of the horizontal distance to the
//     nearest crater disc r < 1.5·R·(1 + scallop) (walls, rim, cover fade);
//     outside those discs only the gentle blanket slope applies, so a caller can use a
//     two-zone march bound (see 03 scene).
//   Supported extremes: depth [0, .5], complexDepth [0, .4], rim [0, .2],
//   floorFrac [0, .9], peak [0, 1], terraces [0, 5], scallop [0, .15],
//   ejecta [1.2, 3], hummock [0, .6], rays [0, 1], infill [0, 1]; field octaves
//   [0, 6], density [0, 1]. Heightfield slope inside the discs ≤ ≈ 1.2 for simple
//   craters, ≤ ≈ 3 on terrace scarps (worst case), ≤ ≈ .2 outside the discs.
//
// CraterSpec — amounts (0 = off): depth, complexDepth, rim, peak, terraces,
// scallop, hummock, rays, infill. Scales marked > 0 / > 1 are required.
//                                                                    default
//   depth        simple-crater depth / R                              .36
//   complexDepth complex-crater depth / R                             .24
//   transition   radius where morphology turns complex, world, > 0    .5
//   rim          rim height / R                                       .085
//   floorFrac    complex flat-floor radius / R              [0, 1)    .42
//   peak         central peak height / depth                          .5
//   terraces     slump terraces on complex walls, 0 = smooth wall     3
//   scallop      rim-radius irregularity, fraction of R     [0, .15]  .06
//   ejecta       blanket and ray reach, radii, > 1 (≥ 1.5 advised)    2.6
//   hummock      ejecta hummock amplitude / rim height                .3
//   rays         ray contrast 0..1                                    .6
//   infill       floor infill fraction at age 1                       .55
//
// Crater (result; also returned by craterField)
//   h          height, world units if R is world units
//   cover      overwrite weight, 1 inside the rim → 0 at 1.45 radii (v3: v2 faded over
//              .92–1.12, which cut an older bowl at the rim into a cliff; the
//              wider fade is the young blanket filling it)
//   interior   0..1 bowl/floor mask;  rim  0..1 crest mask
//   ejecta     0..1 normalised blanket thickness;  rays  0..1 ray mask
//   fresh      1 − age of the crater that owns this surface (0 = old regolith)
//   zone       distance to the nearest steep disc (≤ 0 inside one), world (v3)
//
// CraterFieldSpec — amounts (0 = off): density (no craters), octaves.
//   cell       largest-octave cell size (world units), > 0            2.4
//   octaves    0..6 octaves of halving cells                          5
//   density    crater probability per cell at the largest octave      .4
//   sfd        cumulative size–frequency slope b, N(>R) ∝ R⁻ᵇ         2.2
//   radius     radius range (min, max) as fraction of the cell, > 0   (.12, .34)
//   crater     CraterSpec for every crater
//
// Cost: crater() = 4 vnoise (rim lobes, scarp shift, peak lumps / slump
// hummocks) + 1 inside the blanket (hummocks) + 2 for young craters (rays);
// nothing beyond the blanket. craterField() = octaves × 9 hash32; only cells
// whose blanket reaches x pay for crater(). 3×3 is sufficient: a centre lies in
// the inner half of its cell, so a cell two away is ≥ 1.25 cells off, and
// radius·ejecta·(1 + scallop) ≤ .34·2.6·1.15 < 1 cell.
// =============================================================================

struct CraterSpec {
    float depth, complexDepth, transition, rim, floorFrac, peak, terraces;
    float scallop, ejecta, hummock, rays, infill;
};

CraterSpec craterSpec() {
    return CraterSpec(.36, .24, .5, .085, .42, .5, 3., .06, 2.6, .3, .6, .55);
}

struct Crater { float h, cover, interior, rim, ejecta, rays, fresh, zone; };

const int CRATER_MAX_OCTAVES = 6;

struct CraterFieldSpec {
    float cell;
    int octaves;
    float density, sfd;
    vec2 radius;
    CraterSpec crater;
};

CraterFieldSpec craterFieldSpec() {
    return CraterFieldSpec(2.4, 5, .4, 2.2, vec2(.12, .34), craterSpec());
}

// Seamless angular noise: value noise sampled on a circle of radius `lobes`
// has about `lobes` features around the crater and no seam at θ = ±π.
float crater_ring(vec2 dir, float lobes, float seed) { return vnoise(dir * lobes + seed * vec2(37.1, 91.7)); }

// Terraced complex wall over w ∈ [0, 1]: n slump blocks. Each block is a bench
// tilted back toward the wall (g dips by ≈ 2.5% of a block) ending in a scarp
// (g' ≤ 2.1); g(0) = 0 and g(1) = 1, so (i + g)/n is continuous. The angular `shift`
// (0..1) makes the scarps wander around the rim (arcuate slump scars); its
// 4w(1 − w) envelope pins floor edge and crest, and its amplitude .2·min(n, 3)
// keeps dt/dw ≥ .2·n > 0. n < 1 means no terraces: the plain wall w.
float crater_wall(float w, float terraces, float shift) {
    float n = floor(terraces);
    if (n < 1.) return w;
    float t = n * w + .2 * min(n, 3.) * shift * 4. * w * (1. - w);
    float i = floor(t), f = t - i, f2 = f * f;
    return (i + f2 + .1 * (f2 - f)) / n;
}

Crater crater(vec2 q, float R, float age, float seed, CraterSpec s) {
    Crater c = Crater(0., 0., 0., 0., 0., 0., 0., 0.);
    float r = length(q), sc = clamp(s.scallop, 0., .5);
    c.zone = r - 1.5 * R * (1. + sc);
    float reach = max(s.ejecta, 1.01);
    if (r > R * reach * (1. + sc)) return c;                    // beyond any influence

    vec2 dir = q / max(r, 1e-6);
    float hi = crater_ring(dir, 5., seed + .37);
    float lo = sc > 0. ? crater_ring(dir, 2.5, seed) : 0.;
    float Rt = R * (1. + sc * (1.6 * lo + .4 * hi - 1.));        // scalloped rim radius
    float x = r / Rt;

    float m = s.transition > 0. ? smoothstep(.7, 1.6, R / s.transition) : 1.;   // simple → complex
    float D = R * mix(s.depth, s.complexDepth, m) * (1. - .35 * age);    // gardening shallows old bowls
    float rimH = R * s.rim * (.75 + .5 * hi) * (1. - .6 * age);

    // Interior, in units of D.
    float simple = x * x - 1.;
    float complx = simple, pk = 0., slump = 0.;
    if (m > 0.) {
        float ff = clamp(s.floorFrac, 0., .95);
        float w = sat((x - ff) / (1. - ff));
        bool onWall = s.terraces >= 1. && w > 0. && w < 1.;
        float wt = onWall ? crater_wall(w, s.terraces, .65 * crater_ring(dir, 7., seed + .71) + .35 * crater_ring(dir, 15., seed + .29)) : w;
        complx = wt * wt - 1.;
        bool needPk = s.peak != 0. && r < R * 1.1;
        if (needPk || onWall) {
            float lump = vnoise(q / R * 5. + seed * 7.);
            if (needPk) pk = s.peak * m * exp(-r * r / (R * R * (.035 + .035 * lump))) * (.5 + lump);
            if (onWall) slump = m * (.08 * (lump - .5) + .03 * (vnoise(q / R * 16. + seed * 3.) - .5)) * 4. * w * (1. - w);
        }
    }
    float x2 = x * x;
    float inside = D * (mix(simple, complx, m) + pk + slump) + rimH * x2 * x2;
    // Exterior: r⁻³ blanket fading to zero at the reach, with isotropic hummocks.
    float fade = sat((reach - x) / (reach - 1.));
    float blanket = fade * fade / (x * x * x + 1e-3);
    float hum = 0.;
    // Faded in smoothly (x from 1, blanket from .02) so the blanket has no crease.
    float hw = s.hummock != 0. ? smoothstep(1., 1.2, x) * smoothstep(.02, .06, blanket) : 0.;
    if (hw > 0.) hum = s.hummock * hw * (vnoise(q / R * 3.5 + seed * 13.) - .5) * (1. - age);
    float outside = rimH * blanket * (1. + hum);

    // Crest and infill blends; a zero blend radius (no rim, fresh floor) is a plain min/max.
    float kc = rimH * mix(.45, 1.5, age);
    // ki stays below the floor depth, so the infill blend never reaches the datum
    // outside (v2: a faint crease at the blanket reach of old craters).
    float ki = min(D * .5 * age, .8 * D * (1. - s.infill * age));
    c.h = kc > 0. ? smin(inside, outside, kc) : min(inside, outside);
    float fill = -D * (1. - s.infill * age);
    c.h = ki > 0. ? smax(c.h, fill, ki) : max(c.h, fill);

    c.cover = fallstep(.9, 1.45, x);
    c.interior = fallstep(.82, .98, x);
    float e = (x - 1.) * 7.;
    c.rim = exp(-e * e);
    c.ejecta = x > 1. ? blanket : 0.;
    // Rays (albedo only): angular streaks thresholded harder with distance so they
    // thin out. Space weathering erases them fast and small craters only get a
    // bright halo (c.fresh), so only young, larger craters pay for the ray noise.
    float young = (1. - age) * (1. - age) * (1. - age) * smoothstep(.2, .7, R / max(s.transition, 1e-3));
    if (s.rays != 0. && x > 1.02 && young > .02) {
        float ray = .65 * crater_ring(dir, 22., seed + .71) + .35 * crater_ring(dir, 55., seed + .13);
        c.rays = s.rays * young * linstep(1.02, 1.4, x) * fade * smoothstep(.45 + .05 * x, .7 + .05 * x, ray);
    }
    c.fresh = (1. - age) * max(c.cover, sat(blanket * 1.5));
    return c;
}

float craterStamp(float hOld, Crater c) { return hOld * (1. - c.cover) + c.h; }

Crater craterField(vec2 x, CraterFieldSpec s) {
    Crater f = Crater(0., 0., 0., 0., 0., 0., 0., 1e3);
    float bowls = 0., raised = 0., size = s.cell;
    float ownerAge = 1.01, ownerCover = 0.;                       // youngest crater covering x so far
    float prob = s.density, probGrowth = exp2(s.sfd - 2.);       // 4× cells per octave already gives b = 2
    float sc = clamp(s.crater.scallop, 0., .5), reach = max(s.crater.ejecta, 1.01) * (1. + sc);

    for (int o = 0; o < CRATER_MAX_OCTAVES; o++) {
        if (o >= s.octaves) break;
        float ob = 0., orr = 0.;                                 // this octave's depressions / raised relief
        vec2 cell = floor(x / size);
        for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
            vec2 g = cell + vec2(i, j);
            vec3 h = hash32(g + float(o) * 57.31);
            if (h.z >= prob) continue;
            float u = h.z / prob;                                // reuse the occupancy draw as a fresh uniform
            vec2 centre = (g + .25 + .5 * h.xy) * size;
            float R = size * mix(s.radius.x, s.radius.y, u * u * u);
            float rr = length(x - centre);
            f.zone = min(f.zone, rr - 1.5 * R * (1. + sc));
            if (rr > R * reach) continue;                        // beyond its reach
            float age = fract(h.x * 7.13 + h.y * 3.71);
            Crater c = crater(x - centre, R, age, h.x + float(o), s.crater);

            // Younger than the current owner → overwrite; older → destroyed under its cover.
            float v = smoothstep(0., .06, ownerAge - age);
            float hide = 1. - ownerCover, cv = c.cover * v;
            float cb = min(c.h, 0.), cr = max(c.h, 0.);
            ob = mix(ob + cb * hide, ob * (1. - c.cover) + cb, v);
            orr = mix(orr + cr * hide, orr * (1. - c.cover) + cr, v);
            raised *= 1. - cv;                                   // older, larger rims stop at this crater
            float wv = mix(hide, 1., v);
            f.interior = mix(f.interior, c.interior, c.cover * wv);
            f.rim = max(f.rim * (1. - cv), c.rim * wv);
            f.ejecta = max(f.ejecta * (1. - cv), c.ejecta * wv);
            f.rays = max(f.rays * (1. - cv), c.rays * wv);
            f.fresh = max(f.fresh * (1. - cv), c.fresh * wv);
            ownerAge = mix(ownerAge, age, cv);
            ownerCover = max(ownerCover, cv);
        }
        bowls += ob; raised += orr;
        // Craters outside the 3×3 block: centre ≥ 1.25 cells away, disc ≤ 1.5·(1 + sc)·radius.y cells.
        f.zone = min(f.zone, (1.25 - 1.5 * (1. + sc) * s.radius.y) * size);
        size *= .5;
        prob = min(prob * probGrowth, 1.);
    }
    f.h = bowls + raised;
    f.cover = ownerCover;
    return f;
}
