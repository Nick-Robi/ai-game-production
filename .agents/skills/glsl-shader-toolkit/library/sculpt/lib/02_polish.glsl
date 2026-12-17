// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-02-polish
// ============================================================================
// 02 polish — abrasive flattening of a height field (ZBrush hPolish / Flatten,
// floor grinding, lapping)
// ============================================================================
// Process. A rigid lap backed by a compliant pad is swept over the stone along
// a fixed plane. Everything above the plane is ground away: the land is the
// plane itself and meets the untouched relief along a true intersection line,
// which the rigid lap rolls over as a small chamfer. The soft pad also reaches
// `knee` below the plane and wears the shoulders of the relief there, flattening
// their slope by up to `shoulder` (strongest at the plane, nothing at the knee),
// so the crease where land meets relief opens up but stays a crease.
//
//          raw peaks (ground away)
//         .' ` .         .`.
//   land ==========._   ===========   <- plane: flat, grit scratches, pinholes
//                    `.  chamfer      <- smooth-min fillet of radius ~chamfer
//                      `-. shoulder   <- slope × (1 − shoulder·ramp) within knee
//                          `-.,/\,.-  <- untouched relief; deeper pits survive
//
// Profile, z = height of the input above the plane (vertical):
//   wear(z) = shoulder · knee/2 · (1 + z/knee)²     −knee < z < 0   (pad ramp)
//           = shoulder · (knee/2 + z)                z >= 0
//   zs = z − wear(z)          (monotone: slope >= 1 − shoulder)
//   h  = plane + smin(zs, 0, chamfer)
//
// By-products on the land: short arc scratches of the current grit (and the
// deepest survivors of the previous, 2.2× coarser one, swept another way),
// fading with the polish stage; closed spherical voids in the material that
// the plane sections open as pinholes, part-filled with grinding slurry. The
// plane may be tilted; call repeatedly (feeding `.h` back as p.y) for multi-pass
// work — each pass sees the previous one's result.
//
// v3 changes (from v2):
//   · The land edge is a true intersection of the relief with the plane, rounded
//     by a smooth-min fillet of size `chamfer`; v2 blended relief and land with a
//     C1 wear ramp, so there was no edge at all and the knee band read as a
//     glowing fringe. `knee`/`shoulder` now flatten the shoulder slope (shoulder
//     in [0, .9]) instead of lowering a band; the land is exactly at the plane
//     (v2: `reach` below it).
//   · Scratches are short arcs (random orbits of loose grit), not ruled lines
//     26 rows long: `grit` = scratch width, new `scratchLength`, `scratchCurve`;
//     depth and density fall with `stage` ((1 − stage)², nearly gone by .8).
//   · Pinholes are frozen spherical voids on a 3D lattice (cell `poreSize`,
//     radius .06–.24 cell, skewed to small); polishPoreSd() gives their exact
//     distance for SDF callers (h is a heightfield approximation).
//   · New result fields `hs` (h without pinholes) and `zs`.
//
// Spec (amounts: 0 switches the feature off; scales: > 0 required)   default   supported
//   normal        abrasion plane normal, y-up frame, any length; n.y >= .2      (0,1,0)
//   offset        plane: dot(p, normalize(normal)) = offset (world)             0
//   knee          soft-pad reach below the land, height units                  .004      0 .. .03
//   chamfer       fillet size of the land edge, height units                   .0012     0 .. .006
//   shoulder      shoulder flattening by the pad at the plane                  .5        0 .. .9
//   grit          scratch width of the current abrasive, world, > 0            .0016     .0005 .. .006
//   stage         0 coarse grind .. 1 mirror polish (1 = no scratches)          .6        0 .. 1
//   scratchAngle  mean sweep direction in the plane, radians                    .4
//   scratchDepth  depth of a fresh coarse scratch, height units                .0003     0 .. .25·grit
//   pores         fraction of void cells that hold a void, 0..1                .12       0 .. .5
//   poreSize      void cell size, world, > 0 when pores > 0                    .025
//   poreFill      fraction of an opened void packed with slurry, 0..1          .4
//   scratchLength arc length scale, world, > 0                                 .06       10·grit ..
//   scratchCurve  arc bend, 0 straight .. 1 (sagitta = .5 length)              .5        0 .. 1
//
// Result
//   h        new height (y), pinholes included (heightfield callers)
//   hs       new height without pinholes (SDF callers: subtract polishPoreSd)
//   land     1 on the ground plane, 0 below the chamfer
//   removed  material removed at this point, height units (>= 0)
//   scratch  scratch groove value 0..1 (already weighted by land and stage)
//   edge     chamfer band 0..1 (peaks on the fillet)
//   pore     pinhole depth below the land, height units (> 0 inside a void)
//   zs       worn height above the plane before the fillet (< 0: relief below the land)
//
// Cost: relief more than `knee` below the plane returns after one dot product.
// On the land: 9 arc tests per scratch generation (while stage < 1), 1 hash for
// the pore. Marching p.y − hs: |grad| <= |grad input| + polishSlope(spec); the
// pinholes are exact through polishPoreSd (max(d, −polishPoreSd(p))).
// ============================================================================

struct PolishSpec {
    vec3  normal;
    float offset;
    float knee;
    float chamfer;
    float shoulder;
    float grit;
    float stage;
    float scratchAngle;
    float scratchDepth;
    float pores;
    float poreSize;
    float poreFill;
    float scratchLength;
    float scratchCurve;
};

PolishSpec polishSpec() {
    PolishSpec s;
    s.normal = vec3(0, 1, 0);
    s.offset = 0.;
    s.knee = .004;
    s.chamfer = .0012;
    s.shoulder = .5;
    s.grit = .0016;
    s.stage = .6;
    s.scratchAngle = .4;
    s.scratchDepth = .0003;
    s.pores = .12;
    s.poreSize = .025;
    s.poreFill = .4;
    s.scratchLength = .06;
    s.scratchCurve = .5;
    return s;
}

struct Polish { float h; float land; float removed; float scratch; float edge; float pore; float hs; float zs; };

float polish_smin(float a, float b, float k) {
    if (k <= 0.) return min(a, b);
    float h = max(k - abs(a - b), 0.) / k;
    return min(a, b) - h * h * k * .25;
}

// Pad wear at height z above the plane (see header); 0 below the knee.
float polish_wear(float z, float knee, float shoulder) {
    if (shoulder <= 0.) return 0.;
    if (knee <= 0.) return shoulder * max(z, 0.);
    float t = sat(1. + z / knee);
    return z > 0. ? shoulder * (.5 * knee + z) : shoulder * .5 * knee * t * t;
}

// One generation of arc scratches. Grit grains caught under the orbiting pad
// plough short curved V grooves: one candidate per cell of size L
// (= scratchLength), midpoint in [.1, .9] of the cell, half-length <= L/2,
// sagitta <= .5·curve·L, so the 3×3 cell block holds every groove reaching q.
// Each groove tapers to zero at both ends; the deepest wins. Returns 0..1.
float polish_arcs(vec2 q, float angle, float L, float curve, float w, float dens, float seed) {
    vec2 c = q / L, id = floor(c);
    float best = 0.;
    for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
        vec2 cid = id + vec2(i, j);
        vec3 g = hash32(cid + seed);
        if (g.z >= dens) continue;
        vec3 g2 = hash32(cid + seed + 17.31);
        vec2 m = (cid + .5 + .8 * (g.xy - .5)) * L;                    // groove midpoint
        float a = angle + .6 * (g2.x - .5);
        vec2 t = vec2(cos(a), sin(a)), nrm = vec2(-t.y, t.x);
        float hl = L * (.2 + .3 * g2.y);                                // half length
        vec2 d = q - m;
        float x = dot(d, t);
        if (abs(x) >= hl) continue;
        float k = curve * (2. * g2.z - 1.) * 4. / L;                    // signed curvature, |k·hl²/2| <= .5 curve L
        float across = dot(d, nrm) - .5 * k * x * x;
        float wv = w * (.5 + .5 * fract(g.z * 13.7 + g2.y));
        float u = x / hl;
        float depth = (.25 + .75 * fract(g2.x * 7.3)) * (1. - u * u);   // per-grain depth, tapered ends
        best = max(best, depth * max(1. - abs(across) / wv, 0.));
    }
    return best;
}

// Extra slope the scratches add to the land (for the caller's march bound):
// groove side slope depth/width·(2 for the narrowest grains)·curvature stretch, prev grit included.
float polishSlope(PolishSpec s) {
    if (s.scratchDepth <= 0. || s.stage >= 1.) return 0.;
    float stretch = sqrt(1. + 4. * s.scratchCurve * s.scratchCurve);
    return 2. * s.scratchDepth / max(s.grit, 1e-6) * stretch * (1. - s.stage) + 4. * s.scratchDepth / max(s.scratchLength, 1e-6);
}

// The void (centre, radius) of the lattice cell holding x, radius 0 if none.
// One candidate per cell, radius .06–.24 cell (mostly small), centre in [.3, .7]:
// it never leaves its cell.
vec4 polish_void(vec3 x, PolishSpec s) {
    vec3 c = x / s.poreSize, id = floor(c);
    vec3 g = hash33(id + 41.);
    if (hash13(id + 7.3) >= s.pores) return vec4(0);
    float R = .06 + .18 * g.x * g.x * g.y;
    return vec4((id + .3 + .4 * g) * s.poreSize, R * s.poreSize);
}

// Signed distance to the opened, part-filled pinhole cavities around world point p
// (positive outside). The plane opens a void it cuts; slurry fills it from the
// bottom up to poreFill of the way to the land. Use max(d, -polishPoreSd(p, s)).
float polishPoreSd(vec3 p, PolishSpec s) {
    if (s.pores <= 0. || s.poreFill >= 1. || s.poreSize <= 0.) return 1e3;
    vec4 v = polish_void(p, s);
    if (v.w <= 0.) return 1e3;
    vec3 n = normalize(s.normal);
    float P = (s.offset - n.x * v.x - n.z * v.z) / max(n.y, .2);           // plane height over the void
    if (abs(P - v.y) >= v.w) return 1e3;                                   // the plane misses this void
    float fillY = mix(v.y - v.w, P, s.poreFill);
    return max(length(p - v.xyz) - v.w, fillY - p.y);
}

Polish polish(vec3 p, PolishSpec s) {
    vec3 n = normalize(s.normal);
    float P = (s.offset - n.x * p.x - n.z * p.z) / max(n.y, .2);         // plane height here
    float z = p.y - P;

    Polish r = Polish(p.y, 0., 0., 0., 0., 0., p.y, z);
    if (z <= -max(s.knee, s.chamfer)) return r;                           // pad never reaches: untouched

    r.zs = z - polish_wear(z, s.knee, s.shoulder);
    r.hs = P + polish_smin(r.zs, 0., s.chamfer);
    r.removed = p.y - r.hs;
    // land mask from the geometry: 1 where the fillet has reached the plane
    r.land = s.chamfer > 0. ? smoothstep(-.5 * s.chamfer, .25 * s.chamfer, r.zs) : step(0., r.zs);
    r.edge = s.chamfer > 0. ? sat(1. - abs(r.zs) / s.chamfer) : 0.;
    r.h = r.hs;
    if (r.land <= 0.) return r;

    // in-plane coordinates for the land textures
    vec3 t1 = normalize(vec3(n.y, -n.x, 0.)), t2 = cross(n, t1);
    vec2 q = vec2(dot(p, t1), dot(p, t2));

    float fresh = 1. - s.stage;
    if (fresh > 0. && s.scratchDepth > 0. && s.grit > 0. && s.scratchLength > 0.) {
        float L = s.scratchLength, cur = s.scratchCurve;
        float dens = .15 + .75 * fresh;
        // current grit, plus the deepest survivors of the previous (2.2x coarser) grit
        float now = polish_arcs(q, s.scratchAngle, L, cur, s.grit, dens, 0.);
        float prev = max(polish_arcs(q, s.scratchAngle + 1.1, 1.6 * L, cur, 2.2 * s.grit, .5 * dens, 17.) - .6, 0.) / .4;
        r.scratch = r.land * fresh * fresh * max(now, prev * fresh);
    }
    r.hs -= s.scratchDepth * r.scratch;
    r.h = r.hs;
    if (s.pores > 0. && s.poreFill < 1. && s.poreSize > 0.) {
        vec4 v = polish_void(vec3(p.x, P, p.z), s);
        if (v.w > 0. && abs(P - v.y) < v.w) {
            float rho2 = dot(p.xz - v.xz, p.xz - v.xz);
            float bottom = v.y - sqrt(max(v.w * v.w - rho2, 0.));
            float fillY = mix(v.y - v.w, P, s.poreFill);
            float open = v.w * v.w - (P - v.y) * (P - v.y);
            r.pore = rho2 < open ? r.land * max(P - max(bottom, fillY), 0.) : 0.;
        }
    }
    r.h -= r.pore;
    return r;
}
