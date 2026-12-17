// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-12-facetnoise
// 12 · facetNoise — piecewise-linear ("low-poly") noise with exact facets
//
// Models: crumpled sheet material (foil, paper, sheet metal) and every other
// surface made of flat planes meeting at sharp creases. A crumpled sheet cannot
// stretch, so it buckles into flat facets joined by straight folds; the folds
// come at every size, the small ones nested inside the big ones.
//
// The idea: random values sit on lattice vertices and are interpolated
// *linearly* over the tetrahedra of that lattice. Inside one tetrahedron the
// field is an exact affine function, so `d - k * h` (or `p.y - k * h`) has truly
// planar faces, and the field is continuous, so faces meet at crisp creases.
// Every addition below (octaves, folding) is closed under "continuous and
// piecewise linear": sums, constant scaling and |x| of PL fields are PL.
//
// Lattice: the cubic lattice skewed by F3 = 1/3 (as in simplex noise) is the
// body-centred-cubic Delaunay tessellation. Its six tetrahedra per cell are
// congruent and nearly regular (edges sqrt(3)/2 and 1, ratio 1.15), which
// removes the long sliver triangles of the unskewed Kuhn split (edge ratio
// 1.73). Each octave is rotated by a further irrational rotation, so the overlay
// of octaves has creases in many directions and no visible grid.
//
//   one octave, cross-section:        folded octave (fold = 1):
//        /\        ___                    /\    /\  /\
//   ____/  \__/\__/   \___             __/  \/\/  \/  \___
//   flat facets, creases at tet faces  extra sharp ridge/valley on each v = .5 plane
//
// Exact by-products (free, they fall out of the barycentrics):
//   * gradient — sum of per-tet constant gradients: the facet normal of
//     y = k h(x, z) is normalize(vec3(-k grad.x, 1, -k grad.z)).
//   * crease distance — inside a tetrahedron the distance to face i is
//     lambda_i / |grad lambda_i|, and on the BCC lattice |grad lambda_i| = sqrt(2)
//     for all four faces. A facet of the summed field is the intersection of the
//     octave tets (a convex polytope), so the min over octaves is exact.
//   * crease sharpness — a lattice plane is a crease everywhere, but its kink
//     varies from strong to nil; drawing every lattice plane as a crease would
//     paint the lattice. One extra hash (the far corner of the tet beyond the
//     nearest face) gives the true slope change there, so wear follows real folds.
//
// No bevel knob: rounding a crease needs the neighbouring facet's plane and
// would bend the facets near it. `fold` is the planarity-safe sharpness control:
// it adds V-shaped ridges/valleys along each octave's mid iso-plane. `crease`/`sharp`
// are for subtle wear (roughness), not for drawing lines: a painted line along every
// crease reads as a wire-frame outline, not as a fold.
//
// Spec (FacetNoiseSpec)
//   scale      octave-0 lattice frequency, cells / unit (0.3..30). Facets ~0.6/scale wide.
//   octaves    1..4. Each octave nests smaller facets inside the larger ones.
//   lacunarity frequency ratio per octave (1.7..3); irrational-ish values avoid alignment.
//   gain       amplitude ratio per octave (0.2..0.7). Low gain = big clean planes with
//              faint crinkle, high gain = uniform rubble.
//   fold       0..1 blend toward |2v - 1| folding per octave (see above).
//   slice      unit normal of the surface the field is evaluated on (the sampling plane
//              for heightfields, the base normal for displacements) or vec3(0) for 3D.
//              Crease distances are then measured inside that plane, so crease lines
//              have constant width on the surface regardless of how tets cut it.
//   seed       any float; shifts the lattice.
//   Zero-safety: gain = 0, fold = 0 are safe (single octave / no folds).
//   > 0 required: scale, lacunarity; octaves >= 1.
// Result (FacetNoise)
//   h       0..1 height, normalised by the octave amplitude sum.
//   grad    exact gradient dh/dp (piecewise constant; units 1/length).
//   id      0..1 id of the facet of the *summed* field (changes across every crease).
//   crease  distance (p units) to the nearest crease of any octave, in the slice plane.
//   sharp   slope change of h across that nearest crease (1/length): 0 = invisible
//           lattice plane, large = hard fold. Multiply by the caller's height scale.
// Cost: 5 hash13 per octave — the four tet corners (nothing hashed twice) plus the
// far corner behind the nearest face for `sharp`. No noise calls.
// Marching: |grad h| <= facetNoiseLip(spec) = 2 (1 + fold) sum(a_k f_k) / sum(a_k),
//   f_k the octave frequencies, a_k the amplitudes (exact per-octave maximum on the BCC
//   tets: |sum_{k in S} grad lambda_k| <= 2 lattice units; (1 + fold) bounds the fold slope).
//   A heightfield p.y - k h with base distance d: return (d - k h) / sqrt(1 + (k L)^2).
//
// v3 changes: API and output unchanged (append-only: facetNoiseLip). The bound above is now
//   provided as a function and verified numerically, with the exact-gradient claim, by
//   tests/12_facetnoise__gradcheck.glsl (analytic grad vs central FD, 0 failures off creases).
//   Supported extremes: scale 0.3..30, octaves 1..4, lacunarity 1.7..3, gain 0..0.7,
//   fold 0..1 (0 = off, exact). Recommended STEP_SCALE: 1 with the bound above (.9 margin).

struct FacetNoiseSpec {
    float scale;
    int   octaves;
    float lacunarity;
    float gain;
    float fold;
    vec3  slice;
    float seed;
};

FacetNoiseSpec facetNoiseSpec() { return FacetNoiseSpec(1., 3, 2.31, .45, 0., vec3(0), 0.); }

struct FacetNoise { float h; vec3 grad; float id; float crease; float sharp; };

const int   FACETNOISE_MAX_OCTAVES = 4;

// Global Lipschitz constant of h(p) for the spec (exact upper bound, see "Marching").
float facetNoiseLip(FacetNoiseSpec s) {
    float f = s.scale, a = 1., num = 0., den = 0.;
    for (int k = 0; k < FACETNOISE_MAX_OCTAVES; k++) {
        if (k >= s.octaves) break;
        num += a * f; den += a; f *= s.lacunarity; a *= s.gain;
    }
    return 2. * (1. + clamp(s.fold, 0., 1.)) * num / max(den, 1e-6);
}

const float FACETNOISE_SKEW = 1. / 3.;                                   // F3: cubic -> BCC tetrahedra
const float FACETNOISE_SQRT2 = 1.41421356;
const mat3  FACETNOISE_ROT = mat3(.36, .48, -.8, -.8, .6, 0., .48, .64, .6);   // orthonormal, no rational axis
const vec3  FACETNOISE_SEED = vec3(17.13, 31.71, 5.37);
const vec3  FACETNOISE_OCTAVE_SHIFT = vec3(3.71, 9.13, 6.29);           // decorrelates octave origins

struct FacetNoise_Octave { float v; vec3 grad; float id; float edge; float kink; };

// One octave in its own lattice space x. n = slice normal in x space.
// edge = distance to the nearest tet face, measured in the slice plane, x units;
// kink = slope change of v across that face, 1/x units.
FacetNoise_Octave facetNoise_octave(vec3 x, vec3 n) {
    vec3 s = x + dot(x, vec3(FACETNOISE_SKEW));                          // skewed space: tets are Kuhn tets
    vec3 i = floor(s), f = s - i;
    // Cyclic rank with ONE strict comparison (z > x; the others >=). With three non-strict
    // tests an exact tie f.x == f.y == f.z gives g = (1,1,1), i1 = 0, i2 = 1 and barycentric
    // weights outside [0,1]; the strict test resolves every tie as x >= y >= z.
    vec3 g = vec3(step(f.yz, f.xy), 1. - step(f.z, f.x)), l = 1. - g;
    vec3 i1 = min(g, l.zxy), i2 = max(g, l.zxy);                         // largest axis, two largest axes
    float fa = dot(f, i1), fb = dot(f, i2 - i1), fc = dot(f, 1. - i2);   // f sorted: fa >= fb >= fc
    vec4 lam = vec4(1. - fa, fa - fb, fb - fc, fc);                      // barycentrics
    vec4 hv = vec4(hash13(i), hash13(i + i1), hash13(i + i2), hash13(i + 1.));

    FacetNoise_Octave o;
    o.v = dot(lam, hv);
    vec3 gs = (hv.y - hv.x) * i1 + (hv.z - hv.y) * (i2 - i1) + (hv.w - hv.z) * (1. - i2);
    o.grad = gs + FACETNOISE_SKEW * (gs.x + gs.y + gs.z);               // chain rule through the (symmetric) skew
    o.id = fract(dot(hv, vec4(.7548, .5698, .3141, .8619)) * 13.7);

    // grad(lambda_k) in skew space: -i1, 2i1-i2, 2i2-i1-1, 1-i2 (component sums -1, 0, 0, 1);
    // its x-space length is sqrt(2) for all k, minus whatever points along n.
    vec4 gn = vec4(-dot(i1, n), dot(2. * i1 - i2, n), dot(2. * i2 - i1 - 1., n), dot(1. - i2, n))
            + FACETNOISE_SKEW * (n.x + n.y + n.z) * vec4(-1, 0, 0, 1);
    vec4 e = lam * inversesqrt(max(2. - gn * gn, 1e-4));
    o.edge = min(min(e.x, e.y), min(e.z, e.w));

    // The tet across the nearest face shares three corners; its fourth corner `far`
    // (barycentrics w in this tet) differs from this plane's extrapolation by a value
    // step, and the slope change across the face is that step times |grad lambda| = sqrt(2).
    vec3 far; vec4 w;
    if      (o.edge == e.x) { far = i + 1. + i1;      w = vec4(-1, 1, 0, 1); }
    else if (o.edge == e.y) { far = i + i2 - i1;      w = vec4(1, -1, 1, 0); }
    else if (o.edge == e.z) { far = i + 1. + i1 - i2; w = vec4(0, 1, -1, 1); }
    else                    { far = i + i2 - 1.;      w = vec4(1, 0, 1, -1); }
    o.kink = FACETNOISE_SQRT2 * abs(hash13(far) - dot(w, hv));
    return o;
}

FacetNoise facetNoise(vec3 p, FacetNoiseSpec s) {
    FacetNoise r = FacetNoise(0., vec3(0), 0., 1e9, 0.);
    mat3 B = mat3(1);                                                    // accumulated octave rotation
    float freq = s.scale, amp = 1., norm = 0.;
    for (int k = 0; k < FACETNOISE_MAX_OCTAVES; k++) {
        if (k >= s.octaves) break;
        vec3 n = B * s.slice;
        FacetNoise_Octave o = facetNoise_octave(freq * (B * p) + s.seed * FACETNOISE_SEED + float(k) * FACETNOISE_OCTAVE_SHIFT, n);
        float side = o.v < .5 ? -1. : 1.;
        float v = mix(o.v, 1. - abs(2. * o.v - 1.), s.fold);
        float dvdo = mix(1., -2. * side, s.fold);                        // d(folded)/d(raw)
        float kink = o.kink * abs(dvdo);
        if (s.fold > 0.) {                                               // the fold plane is a crease too
            vec3 gt = o.grad - dot(o.grad, n) * n;
            float gl = sqrt(max(dot(gt, gt), 1e-8)), ef = abs(o.v - .5) / gl;
            if (ef < o.edge) { o.edge = ef; kink = 4. * s.fold * gl; }   // dv'/dv jumps by 4 fold
            o.id = fract(o.id + .5 * max(side, 0.));
        }
        float edge = o.edge / freq;
        r.h += amp * v;
        r.grad += amp * dvdo * freq * (transpose(B) * o.grad);
        r.id = fract(r.id + o.id);
        if (edge < r.crease) { r.crease = edge; r.sharp = kink * amp * freq; }
        norm += amp;
        freq *= s.lacunarity; amp *= s.gain; B = FACETNOISE_ROT * B;
    }
    r.h /= norm; r.grad /= norm; r.sharp /= norm;
    return r;
}
