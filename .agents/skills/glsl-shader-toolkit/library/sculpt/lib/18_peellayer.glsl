// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-18-peellayer
// 18 · peelLayer — a two-coat paint system failing over corroding steel
// Needs: 12_facetnoise (craquelure cells).
//
// Models paint on steel left outdoors. Water gets under the film at damage and
// at edges; rust creeps under the paint from there. Rust occupies more volume
// than the steel it eats, so it pushes the film up from beneath: near a failed
// edge the paint rides up on a wedge of underfilm rust, rising smoothly from the
// hinge line to the broken edge. The film then lets go in flakes. Each coat fails
// at its own front, so a band of primer (varying in width, sometimes none) shows
// between topcoat and bare metal. Ahead of the front the topcoat crazes into a
// fine polygonal crack network that cuts through to the primer; elsewhere moisture
// under the film raises low blisters, some of which have burst, showing rust.
//
//   section through a failure front (lift exaggerated):
//          topcoat ______________           blister            burst blister
//   _______________|  primer ____\ curl       __                 _    _
//   ______primer___|_________|____\         _/  \_            __/ \__/ \__
//   ////// steel //////////// rust  \_  bare rust: pits, scale ///  rust mound ///
//                                wedge
// Failure field F = 4 octaves of smooth value noise (rotated octaves: irregular,
// rounded, ragged-at-small-scale outlines; no straight facet edges) + exposure.
// Topcoat fails where F > tT, primer where F > tT + band. Signed front distances
// e = (t - F) / |grad F| (first-order exact at the front; |grad F| floored so e
// stays a bound away from it).
//
// Geometry (all heights over the caller's base distance d; one solid, no gaps):
//   rust       bare metal: crusty scale and pits, the pits deeper away from the front,
//              a slight bloom at the front.
//   coats      primer solid up to L + primer, topcoat up to L + primer + topcoat, each
//              cut off by a vertical wall at its own front (two visible steps).
//   curl       L: lift of the film within curlWidth of the primer front, 0 with zero
//              slope at the hinge, rising quadratically to `curl` at the broken edge.
//              The space under the lifted film is filled by the rust wedge (a true
//              undercut would leave flakes smaller than curlWidth floating and could
//              not be bounded); the wedge shows as rust at the base of the edge wall.
//   craquelure through the topcoat in a zone `crack` wide ahead of the topcoat front:
//              slots along the .5 iso-surface of a 1-octave facetNoise (closed polygonal
//              cells), width growing toward the front, vertical walls (exact distance).
//   blisters   smooth low domes of film (zero slope at the rim); `burst` of them lost
//              their cap: a ragged hole through both coats over a rust mound.
//   creep      rust staining under the film near fronts and blisters (material only).
//   stains     peelLayerStain(): run-off below bare areas (material only).
//
// v3 changes
//   * failure field: smooth 3-octave value noise (v2: facetNoise = shard-like polygon
//     flakes); band width varies along the front (v2: constant-width orange outline).
//   * curl: the lifted film sits on a solid rust wedge (v2: shell with a gap under it,
//     abrupt wedge, floating small flakes); lift has zero slope at the hinge.
//   * coats are two separate solids with vertical walls (two steps at the broken edge).
//   * craquelure: CSG slots with vertical walls through the topcoat, width tapering with
//     the zone (v2: constant-width grooves cut by height = scratched look); crazing grows
//     in with amount (none at amount 0).
//   * blisters: smooth domes (v2: paraboloid with a kink = button); burst ones are ragged
//     holes over a rust mound (v2: round hole).
//   * rust: scale crust + pits + bloom (v2: pits only); amount maps 0 = intact everywhere
//     .. 1 = fully stripped everywhere.
//   * Result appends `rust` (0..1, bare or underfilm rust at the surface) and `pit`
//     (0..1 pit depth, for darkening).
//
// Spec (PeelLayerSpec), units = scene length
//   primer, topcoat  coat thicknesses (0..~.01 at scene scale 1)
//   scale       failure field frequency (flakes ~ .5/scale wide)
//   amount      0 intact .. 1 fully stripped (monotonic, not an area fraction)
//   band        mean primer band width in F units (0..1); varies 0..2x along fronts
//   exposure    weight of the caller's exposure mask on F (0 = ignore it; 0..1). Pass the
//               mask's gradient to the 5-argument peelLayer() when it is steeper than ~scale.
//   curl        lift of the film at the broken edge (0..2 x (primer+topcoat))
//   curlWidth   width of the lifting rim (> 0; keep curl/curlWidth <= .3)
//   crack       width of the crazed zone ahead of the topcoat front (0 = none)
//   crackScale  craquelure cell size (> 0)
//   blister     0..1 blister density      blisterSize  blister radius (> 0; also sets pit size)
//   burst       0..1 share of burst blisters
//   pit         rust relief depth on bare metal (0 = smooth rust)
//   creep       rust creep reach under the film (material only)
//   seed
//   Zero-safety (0 = feature off): primer, topcoat (both 0 = no film), amount, band,
//   exposure, curl, crack, blister, burst, pit, creep.
//   > 0 required: scale, curlWidth, crackScale, blisterSize; peelLayerStain's len.
// Result (PeelLayer)
//   d        distance (a bound: |grad| <= 1 with the internal slope scaling; STEP_SCALE <= .9)
//   coat     0 bare / rust, 1 primer, 2 topcoat (float; a geometric choice: which solid
//            is nearest, so it switches only at real edges)
//   edge     distance to the nearest coat front      crack   0..1 in a craquelure slot
//   blister  0..1 on a blister dome                   creep   0..1 rust creep under film
//   lift     film lift (curl + dome)                  rust    0..1 bare/underfilm rust
//   pit      0..1 pit depth on bare rust
// Inputs: d (base SDF of the bare object), p, exposure 0..1 (where failure starts:
//   edges, seams, where water sits; 0 if unused).
// Cost: 4 noised + 6 vnoise + 1 hash33; +facetNoise 1 octave (5 hash13) in the crazed zone.
//   Stain helper: 3 more field evaluations (material only).
// Far from the surface callers may return d - (primer + topcoat + curl + .15 blisterSize + pit).

struct PeelLayerSpec {
    float primer; float topcoat;
    float scale; float amount; float band; float exposure;
    float curl; float curlWidth;
    float crack; float crackScale;
    float blister; float blisterSize; float burst;
    float pit; float creep; float seed;
};
PeelLayerSpec peelLayerSpec() {
    return PeelLayerSpec(.004, .003, 2., .4, .08, .4, .006, .05, .04, .02, .3, .03, .4, .003, .06, 0.);
}

struct PeelLayer { float d; float coat; float edge; float crack; float blister; float creep; float lift;
                   float rust; float pit; };

const float PEEL_BLISTER_CELL = 3.;     // blister cell = 3 radii; with +-.15 cell jitter a blister stays in its cell
const float PEEL_BLISTER_RISE = .14;    // dome height / radius
const float PEEL_CRACK_WIDTH = .05;     // crack half width at the front / crack cell
// Front distances e = (t - F)/|grad F| have |grad e| = 1 at the front but more where |grad F|
// itself changes fast (a steep exposure mask); every use of e is scaled by this factor.
const float PEEL_E_SAFE = .5;
const mat3  PEEL_ROT = mat3(.36, .48, -.8, -.8, .6, 0., .48, .64, .6);

// Failure field: returns (F, |grad F| floored). gradE = the caller's exposure gradient
// (vec3(0) when unknown: then the mask must vary slowly against the noise, ~ scale).
vec2 peelLayer_fieldG(vec3 p, float exposure, vec3 gradE, PeelLayerSpec s) {
    vec3 x = p * s.scale + s.seed * vec3(1.7, 9.2, 3.1);
    mat3 M = mat3(s.scale);
    float v = 0., a = 1., norm = 0.;
    vec3 g = vec3(0);
    for (int k = 0; k < 4; k++) {
        vec4 n = noised(x);
        v += a * n.x; g += a * (transpose(M) * n.yzw); norm += a;
        x = PEEL_ROT * x * 2.13 + 5.3; M = PEEL_ROT * M * 2.13; a *= .5;
    }
    // + slope of the varying primer band (15.6 band scale bounds it), so both fronts' e stay bounds
    float gl = length(g / norm + s.exposure * gradE) + 15.6 * s.band * s.scale;
    return vec2(v / norm + s.exposure * exposure, max(gl, .35 * s.scale));
}
vec2 peelLayer_field(vec3 p, float exposure, PeelLayerSpec s) { return peelLayer_fieldG(p, exposure, vec3(0), s); }
float peelLayer_tT(PeelLayerSpec s) { return mix(1.02 + s.exposure, -.02 - s.band * 1.75, sat(s.amount)); }

// exposureGrad: gradient of the exposure mask (world^-1); the 4-argument form assumes 0.
PeelLayer peelLayer(float d, vec3 p, float exposure, vec3 exposureGrad, PeelLayerSpec s) {
    PeelLayer r = PeelLayer(d, 0., 0., 0., 0., 0., 0., 0., 0.);
    vec2 F = peelLayer_fieldG(p, exposure, exposureGrad, s);
    float tT = peelLayer_tT(s);
    // primer band varies along the front, from none (both coats lost together) to 2x
    float band = 2. * s.band * smoothstep(.35, .85, vnoise(p * s.scale * 1.3 + 7.));
    float eT = (tT - F.x) / F.y, eP = (tT + band - F.x) / F.y;           // signed distances to the fronts (+ = coated)
    if (s.primer <= 0.) eP = eT;                                         // no primer: no primer band either
    r.edge = min(abs(eT), abs(eP));

    // Bare metal: rust crust and pits (deeper away from the front), a bloom at the front.
    float age = sat(-eP / s.curlWidth);
    float fP = 1. / s.blisterSize;
    float pits = smoothstep(.45, .95, vnoise(p * fP + 3.1));
    float crust = vnoise(p * fP * .55 + 11.);
    float grain = vnoise(p * fP * 2.7 + 5.);                             // crumbly scale texture
    float R = s.pit * ((.3 + .45 * crust + .5 * grain) * (1. - .4 * age) - 1.1 * pits * age);
    // slope bound: crust .45 * 2 * .55 fP, grain .5 * 2 * 2.7 fP, pits 1.1 * 3 * 2 fP, age 1.6 / (curlWidth E)
    float LR = s.pit * (9.8 * fP + 1.6 / (s.curlWidth * PEEL_E_SAFE));
    r.pit = pits * age;

    // Blisters: one per cell at most, radius <= 1/3 cell, centre jittered +-.15 cell.
    float dome = 0., cutB = -1e9, mound = 0.;
    if (s.blister > 0.) {
        float cs = PEEL_BLISTER_CELL * s.blisterSize;
        vec3 cell = floor(p / cs), h = hash33(cell + s.seed + 2.);
        if (h.x < s.blister) {
            float rb = s.blisterSize * (.5 + .5 * h.y);
            vec3 c = cs * (cell + .5 + .3 * (h - .5));
            float db = length(p - c);
            float u = sat(1. - db * db / (rb * rb));
            float sound = sat(eT / s.curlWidth);                               // blisters only in sound film
            dome = PEEL_BLISTER_RISE * rb * u * u * sound;
            r.blister = u * sound;
            if (h.z < s.burst) {                                             // burst: ragged hole, rust mound
                float rc = .55 * rb * sound * (1. + .2 * (vnoise(p * 3. / rb) - .5));
                cutB = (rc - db) / 2.3;                                      // |grad| <= 1 + .66 rag + .57 sound
                mound = .6 * dome;
            }
        }
    }
    R += mound;
    LR += .6 * 1.54 * PEEL_BLISTER_RISE;
    float metal = (d - R) / sqrt(1. + LR * LR);

    // No film at all (both coats 0 would leave a zero-thickness sheet).
    if (s.primer + s.topcoat <= 0.) { r.d = metal; r.rust = 1.; r.creep = 1.; return r; }

    // Curl: lift rising from the hinge (eP = curlWidth) to the broken edge, solid underneath.
    float k = sat(1. - eP / s.curlWidth);
    float vary = smoothstep(.25, .75, vnoise(p * s.scale * 1.7 + 4.));
    float lift = s.curl * vary * k * k;
    r.lift = lift + dome;
    float Hp = lift + s.primer + dome, Ht = Hp + s.topcoat;
    float LF = s.curl * (2. / (s.curlWidth * PEEL_E_SAFE) + 10.2 * s.scale) + 1.54 * PEEL_BLISTER_RISE;
    float kF = sqrt(1. + LF * LF);
    float primerL = max(max((d - Hp) / kF, -eP * PEEL_E_SAFE), cutB);
    float topL = s.topcoat > 0. ? max(max((d - Ht) / kF, -eT * PEEL_E_SAFE), cutB) : 1e9;

    // Craquelure ahead of the topcoat front: slots through the topcoat, closed polygonal cells.
    float zone = s.crack > 0. && s.topcoat > 0. ? sat(1. - eT / s.crack) * sat(8. * s.amount) : 0.;
    if (zone > 0.) {
        FacetNoiseSpec c = facetNoiseSpec();
        c.scale = 1. / s.crackScale; c.octaves = 1; c.seed = s.seed + 9.;
        FacetNoise cf = facetNoise(p, c);
        float dist = abs(cf.h - .5) / max(length(cf.grad), 1e-3);
        float hw = PEEL_CRACK_WIDTH * s.crackScale * zone * zone;
        topL = max(topL, hw - dist);
        r.crack = zone * sat(1. - dist / (hw + .3 * PEEL_CRACK_WIDTH * s.crackScale)) * step(0., eT);
    }

    float film = min(primerL, topL);
    r.d = min(metal, film);
    r.coat = topL <= min(primerL, metal) ? 2. : (primerL <= metal ? 1. : 0.);
    // the face of the wall below the lifted film is the rust wedge
    if (r.coat == 1. && d < .85 * lift) r.coat = 0.;
    r.rust = r.coat < .5 ? 1. : 0.;
    r.creep = r.coat < .5 ? 1. : max(s.creep > 0. ? sat(1. - eP / s.creep) : 0., cutB > -1e8 ? r.blister : 0.);
    return r;
}
PeelLayer peelLayer(float d, vec3 p, float exposure, PeelLayerSpec s) { return peelLayer(d, p, exposure, vec3(0), s); }

// Rust run-off streaks below failures: 0..1, fading over `len` below the bare edge.
// Samples the primer front at 1/3, 2/3 and all of `len` above p (ex = the caller's
// exposure at those points): sample height + signed front distance there estimates
// how far above p the bare metal starts; continuous, so streak heads and tails are soft.
float peelLayerStain(vec3 p, vec3 up, float len, vec3 ex, PeelLayerSpec s) {
    float tP = peelLayer_tT(s) + s.band, rise = 1e9;
    for (int i = 1; i <= 3; i++) {
        float y = len * float(i) / 3.;
        vec2 F = peelLayer_field(p + up * y, ex[i - 1], s);
        rise = min(rise, y + max((tP - F.x) / F.y, -.5 * y));
    }
    float st = sat(1. - rise / len);
    return st * st;
}
