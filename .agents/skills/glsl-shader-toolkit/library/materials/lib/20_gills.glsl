// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-20-gills
// =============================================================================
// 20 · mushroomGills — gilled agaric: fleshy cap, lamellae + lamellula tiers, stem, ring
// =============================================================================
// Structure. An agaric cap is a convex dome of context flesh under a thin
// cuticle. Its underside (the hymenophore) carries the lamellae: thin vertical
// radial plates hanging from the flesh, knife-like (0.3–0.6 mm), slightly
// thicker at the root than at the free edge, with a ventricose depth profile
// (deepest at mid-radius, running out at the margin). Because the gap between
// neighbouring primaries grows with radius, shorter lamellulae are intercalated
// in tiers (≈1/2 and ≈1/4 of the span) that start at the margin and taper out
// before the stem, so the spacing stays nearly constant from stem to margin.
// The inner end of the primaries defines the attachment type: free (a gap
// around the stem apex, Agaricus), adnate (attached broadly), decurrent (running
// down the stem as fading ridges, Pleurotus / Clitocybe). Gills can fork
// (chanterelle false gills: `fork`). The stem merges into the cap context with
// an apical flare + fillet, carries an optional membranous ring, and ends in a
// slightly bulbous base.
//
// Half-section in the cap frame (y = cap axis, r = distance from it), R units:
//
//      y   ______ dome (circle through crown h0 and margin)
//      |  /  context flesh   ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾--.__
//    0 +-‾‾‾‾\_ hymenophore y_u(r) = -(arch r² + inroll r⁶) ___      `.  margin
//      | stem |  :  \______________________________________  ‾‾‾--.__ ) rimRound
//      |      | gap  \  primary: depth D·env(x), ventricose ‾‾‾‾--.__  ‾  r = 1
//      |      |  ↑    ‾‾‾‾‾‾‾‾‾--.__   tier 1 (1/2)    tier 2 ‾‾‾‾‾‾‾‾
//      |  ring|\ freeGap (free)       ‾‾‾‾‾---.___________.‾‾ (1/4)
//      |      | \_ skirt
//
// Plan (looking up): N primaries at θ = m·2π/N; tier t lamellulae at odd
// multiples of 2π/(N·2^t); slot = integer index 0..N·2^T−1 (wraps exactly).
//
// Distance model. Every plate is a true thin solid: max(lateral, profile) with a
// rounded free edge, where lateral = |r·sin(φ−θ) − wave(r)| − halfThick (exact
// distance to the plate's mid-plane through the axis, scaled by the bound
// Glat = 1 + |wave'| + |thick'| + |fork·rθ'|) and profile = exact / locally
// normalised 2D distance in the plate plane (r, h = y_u(r) − y) to the
// ventricose edge, the root clip, the margin and the slanted inner end. Per tier
// only the nearest member and its other-side neighbour are evaluated; every
// further member is ≥ one tier spacing away in angle, which gives the lower
// bound `far` = max(lateral bound, radial floor of the tier's innermost end).
// The same bound makes the switch of evaluated members continuous (no seam at
// the atan wrap: angles are compared modulo 2π and counts are integers).
// Cap = smax(dome circle, hymenophore height field / |∇|); stem = radius
// profile around a quadratically bent axis / sqrt(1 + (|r'| + |axis'|)²) plus a
// striation slope term; ring = revolved segment. Union: smin(cap, stem, fillet),
// smin(·, gills, .008 R) (root fillet), smin(·, ring, .02 R).
// Far field: outside the gill zone box (r > 1.03, y outside the hymenophore
// band) the box distance is returned instead of evaluating plates; inside, the
// result is max(box, min(plates, .06 − box)) so the hand-over at box = .03 is
// continuous (every term is a lower bound). Gills end at r = .985 under the rim.
// Recommended STEP_SCALE .8 (lip99 = .8 at hits, i.e. |∇d| ≈ 1); HIT_EPS default.
//
// Coordinates and units. p is in the CAP FRAME (caller rotates/places it): origin
// on the cap axis at the hymenophore level at the stem apex, +y up the axis
// (cap top), stem along −y. cap.x = R (cap radius, caller units), cap.y = crown
// = context thickness above the hymenophore at the centre (caller units).
// All spec lengths are in units of R. Reference: R = 37.5 mm (75 mm cap), so
// 0.01 R = 0.375 mm. The scene uses 1 world unit = 5 cm, R = .75.
//
// Draft arguments: count = number of primaries N (rounded, ≥ 3); lamellae =
// lamellula length multiplier (0 = primaries only, 1 = default tiers 1/2, 1/4).
//
// Spec (MushroomGillsSpec), R units unless noted.               default   range [lo, hi]
//   tiers       lamellula tiers (integer)                          2       [0, 3]
//   shortFrac   tier t length = span·shortFrac^t·lamellae          .5      [.2, .8]
//   depth       max gill depth D (7 mm at R 37.5 mm)               .18     [0, .3]
//   thickRoot   plate thickness at the root (0.6 mm)               .016    [0, .025]
//   thickEdge   plate thickness at the free edge (0.3 mm)          .008    [0, .025]
//   attach      0 free · 1 adnate · 2 decurrent (continuous)       0       [0, 2]
//   freeGap     gap stem apex → free gill ends                     .025    [0, .15]
//   decurrence  run down the stem at attach = 2                    .5      [0, .8]
//   wave        lateral waviness amplitude                         .002    [0, .015]
//   waveLen     waviness wavelength                                .3      [.1, 1]
//   erose       free-edge irregularity amplitude                   .004    [0, .015]
//   jitter      per-gill variation (inner end, depth, angle)       1       [0, 2]
//   fork        lamellula forking into the lower-tier neighbour    0       [0, 1]
//   forkLen     radial length of the fork transition               .2      [.05, .4]
//   arch        hymenophore descent at the margin                  .26     [0, .4]
//   inroll      extra margin downturn (∝ r⁶)                       .07     [0, .15]
//   rimThick    flesh thickness at the margin                      .07     [.02, .15]
//   rimRound    margin rounding (smax radius)                      .05     [0, .1]
//   stemLength  hymenophore → base                                 1.3     [.3, 2.5]
//   stemRadius  stem radius                                        .17     [.06, .3]
//   stemFlare   apical flare (fraction of radius)                  .3      [0, .6]
//   stemTaper   widening toward the base (fraction)                .1      [-.3, .4]
//   bulb        basal bulb (fraction of radius)                    .25     [0, .6]
//   stemBend    lateral axis offset at the base (+x, quadratic)    0       [-.6, .6]
//   striation   longitudinal fibre-groove amount                   1       [0, 2]
//   ring        ring/annulus size (0 = none)                       1       [0, 1.5]
//   ringPos     ring attachment below the hymenophore              .3      [.1, .8]
//   ringWidth   ring skirt flare                                   .12     [0, .25]
//   fillet      stem–cap fillet radius                             .06     [0, .15]
//
// Numerical bounds. Plates: Glat = 1.05 (end thinning: half thickness drops to
// 45 % over the last .1 R, slope ≤ .05) + wave·2π/waveLen + (thickRoot −
// thickEdge)/depth + fork·(π/N)·1.5/forkLen; the edge term is normalised by
// sqrt(1 + (|y_u' − dep'| + erose slope)²) with erose slope = erose·75·env
// (value noise, freq 25/R, |∂vnoise| ≤ 1.5); the inner-end half-plane (slope
// c = 1 free, 0 adnate, 1.2 lamellulae: long fine tapers) by its exact gradient.
// Angular jitter is ≤ .08 slot spacing and enters the far bound. Stem
// striations: amplitude .0009·striation R, angular frequencies ≤ 37 → slope
// term ≤ ~.3. Ring: ragged lobed edge (integer frequencies 5..23), endpoint
// slope ≤ .27·ring per radian over rr ≥ .17 → divided by sqrt(1.44 + (1.6·ring)²).
// Zero safety: every divisor is clamped (depth, waveLen, forkLen, stemLength,
// span); thickness 0 gives zero-thickness sheets (no NaN); depth 0 removes the
// gills; lamellae 0 or tiers 0 = primaries only. Masks use the nearest evaluated
// plate, never the conservative far bound.
// Crowding: neighbouring primaries touch near their (thinned) inner ends when
// .45·thickRoot/2 + wave > rIn·sin(2π/N)/2, i.e. at N = 96 and rIn = .25:
// thickRoot ≳ .03 with wave .002 (they then fuse into a solid collar).
//
// Result (MushroomGills): draft fields d (caller units), gill (hymenium mask),
// radius (r/R), rib (on a plate); appended part, id, slot, tier, gillUV,
// edge, cuticle, context, stem, ring, thickness (caller units), radial and
// tangent (cap-frame unit vectors; tangent = plate normal), stria, stemS, stemP,
// capX, collar (sterile band between stem apex and the inner gill ends), dCap,
// dGill, dStem. Helper mushroomGillsTranslucency(thickness, cosL, mfp, tint) =
// Beer–Lambert diffuse transmission through one plate.
//
// Changes from the draft. The draft displaced a thin tilted disc by
// pow(cos(count·angle), 8) ribs, scaled the whole field by .24 and clipped the
// silhouette with a lobed radius: the gills were a ring of triangular teeth with a
// sawtooth margin, the per-angle profile jumped (lip99 .93, lipMax 1.54), there
// were no lamellula tiers, no attachment and no stem in the lib. Now the lib
// builds the whole fruit body (cap dome, hymenophore, individual plates with
// tiers, stem, ring) from distance-honest pieces. Signature
// mushroomGills(p, cap, count, lamellae) kept (count = primaries, lamellae =
// lamellula length multiplier); overload with MushroomGillsSpec added; the result
// keeps d / gill / radius / rib and appends the fields above. The default call
// now includes the stem (draft scenes that add their own stem show two).
//
// Known limitations. Plates are radial (no S-curved or sinuate gills);
// anastomosing cross-veins are not modelled (fork gives Y-forks only). The margin
// is a decurved height field, not a curled-under roll. The decurrent ridges are
// referenced to the cap axis angle, so on a strongly bent stem they run slightly
// oblique. Lamellula ends are rounded wedges (no truncate/blunt variety). With
// thickness 0 the plates render as zero-thickness sheets. Spore colours, edge
// tint and cuticle zoning are left to the caller's material.

struct MushroomGills {
    float d;          // signed distance, caller units (true distance or a lower bound)
    float gill;       // hymenium mask: 1 on gill faces/edges and on the hymenophore between them
    float radius;     // r / cap radius (cylindrical distance from the cap axis)
    float rib;        // 1 on a gill plate (incl. its root fillet), 0 elsewhere
    // ---- appended
    float part;       // 0 cap, 1 gill plate, 2 stem, 3 ring (nearest piece)
    float id;         // per-gill random 0..1 (hash of the slot)
    float slot;       // integer slot index 0 .. N*2^tiers-1 around the cap (primary = multiple of 2^tiers)
    float tier;       // 0 lamella (primary), 1.. lamellula tiers
    vec2  gillUV;     // u: 0 inner end .. 1 cap margin along the gill; v: 0 root .. 1 free edge
    float edge;       // free-edge mask (0..1)
    float cuticle;    // cap upper surface mask
    float context;    // inside the cap flesh (cut faces of a section)
    float stem;       // stem + ring mask
    float ring;       // ring / annulus mask
    float thickness;  // full plate thickness at the nearest gill, caller units
    vec3  radial;     // cap-frame unit radial direction (along the gill)
    vec3  tangent;    // cap-frame unit azimuthal direction (= gill plate normal)
    float stria;      // seam-free striation phase 0..1 at the gill pitch (margin translucent stripes)
    float stemS;      // stem coordinate 0 apex .. 1 base (below the cap; <0 inside the cap)
    vec3  stemP;      // stem-local position (x, z across the bent axis, y = s down the stem), caller units
    float capX;       // r / R on the cap, 0 centre .. 1 margin
    float collar;     // hymenophore band between the stem apex and the inner gill ends (free/adnate-ish)
    float dCap;       // component distances, caller units
    float dGill;
    float dStem;
};

struct MushroomGillsSpec {
    float tiers;      float shortFrac;  float depth;      float thickRoot;  float thickEdge;
    float attach;     float freeGap;    float decurrence; float wave;       float waveLen;
    float erose;      float jitter;     float fork;       float forkLen;    float arch;
    float inroll;     float rimThick;   float rimRound;   float stemLength; float stemRadius;
    float stemFlare;  float stemTaper;  float bulb;       float stemBend;   float striation;
    float ring;       float ringPos;    float ringWidth;  float fillet;
};

MushroomGillsSpec mushroomGillsSpec() {
    return MushroomGillsSpec(
        2.,   .5,   .18,  .016, .008,
        0.,   .025, .5,   .002, .3,
        .004, 1.,   0.,   .2,   .26,
        .07,  .07,  .05,  1.3,  .17,
        .3,   .1,   .25,  0.,   1.,
        1.,   .3,   .12,  .06);
}

// Hymenophore surface (gill attachment), R units: y_u(x) and dy_u/dx.
vec2 mushroomGills_under(float x, MushroomGillsSpec s) {
    float x4 = x * x * x * x;
    return vec2(-(s.arch * x * x + s.inroll * x4 * x * x), -(2. * s.arch * x + 6. * s.inroll * x4 * x));
}

// Ventricose depth envelope over x = 0 (stem) .. 1 (margin): value (peak 1) and d/dx.
vec2 mushroomGills_env(float x, float a0) {
    const float b = 2.2;
    float xp = clamp((b - a0) / (2. * b), 0., 1.);
    float pk = max((1. - xp) * (a0 + b * xp), 1e-3);
    return vec2((1. - x) * (a0 + b * x), b - a0 - 2. * b * x) / pk;
}

// Stem radius and d/ds at s (R units, s measured down from the hymenophore centre).
vec2 mushroomGills_stemR(float sq, MushroomGillsSpec s) {
    float Ls = max(s.stemLength, .05), Rs = s.stemRadius;
    float sc = max(sq, 0.);
    float tq = min(sc / Ls, 1.2);
    float dtq = (sq > 0. && sc / Ls < 1.2) ? 1. / Ls : 0.;
    float fl = exp(-sc / .12);
    float dfl = sq > 0. ? -fl / .12 : 0.;
    float bz = (sq - (Ls - .12)) / .16, bb = exp(-bz * bz);
    float r = Rs * (1. + s.stemTaper * tq + s.stemFlare * fl + s.bulb * bb);
    float dr = Rs * (s.stemTaper * dtq + s.stemFlare * dfl - s.bulb * bb * 2. * bz / .16);
    return vec2(r, dr);
}

struct MushroomGillsCtx {
    float r, phi, h, yu1, sq, rrS, rsS, rsS1, Glat, apexR, Rg, D, a0, c, Ld, Wr;
};

// One gill plate (R units). theta0 = nominal angle, rIn = nominal inner end, halfSp = angular distance
// to the neighbouring lower-tier gill (fork target). info = (u, v, half thickness, edge distance).
float mushroomGills_plate(MushroomGillsCtx k, MushroomGillsSpec s, float theta0, float slot, float tier,
                          float rIn, float halfSp, float angJ, out vec4 info) {
    float h1 = hash11(slot * 1.618 + .37), h2 = hash11(slot * 7.31 + 1.1), h3 = hash11(slot * 3.77 + 2.9);
    float j = s.jitter;
    rIn += j * (tier > 0. ? .05 : .015) * (h1 - .5);
    float theta = theta0 + angJ * 2. * (h2 - .5);
    if (tier > 0. && s.fork > 0.)
        theta += (h3 < .5 ? -1. : 1.) * halfSp * s.fork * fallstep(rIn, rIn + max(s.forkLen, .01), k.r);
    float dl0 = mod(k.phi - theta + PI, TAU) - PI;
    float w = s.wave * sin(TAU * (k.r / max(s.waveLen, .02) + h3));
    float lat = k.r * sin(clamp(dl0, -.5 * PI, .5 * PI)) - w;
    // half thickness: root -> free edge, and thinning to 45 % over the last .1 R toward the inner end
    float ht = .5 * mix(s.thickRoot, s.thickEdge, clamp(k.h / max(k.D, 1e-3), 0., 1.))
             * mix(.45, 1., smoothstep(rIn, rIn + .1, k.r));
    float dl = (abs(lat) - ht) / k.Glat;

    // depth profile in the plate plane (r, h): ventricose envelope x erose edge
    float span = max(k.Rg - k.apexR, .05);
    float xg = (k.r - k.apexR) / span;
    vec2 ev = mushroomGills_env(clamp(xg, 0., 1.), k.a0);
    float dev = (xg > 0. && xg < 1.) ? ev.y / span : 0.;
    float dsc = k.D * (1. + j * .16 * (h2 - .5));
    float er = s.erose * 2. * (vnoise(vec2(k.r * 25., slot * 3.1)) - .5);
    float dep = ev.x * (dsc + er);
    float dep1 = dev * (dsc + er);
    float erSlope = s.erose * 2. * 1.5 * 25. * ev.x;
    float pEdge = (k.h - dep) / sqrt(1. + (abs(k.yu1 - dep1) + erSlope) * (abs(k.yu1 - dep1) + erSlope));
    float pTop = (-k.h - .02) / sqrt(1. + k.yu1 * k.yu1);
    float pOut = k.r - k.Rg;
    // inner end: long slanted taper (the edge rises to the root over ~cs·depth), finely rounded
    float cs = tier > 0. ? 1.2 : k.c;
    float pIn = (rIn + cs * k.h - k.r) / sqrt((1. - cs * k.yu1) * (1. - cs * k.yu1) + cs * cs);
    float prof = max(smax(pEdge, pIn, .012), max(pTop, pOut));
    if (tier < .5 && k.Ld > 0.) {
        // decurrent run down the stem: the plate narrows to a ridge and fades out at sq = Ld
        float u = clamp(1. - k.sq / k.Ld, 0., 1.);
        float wr = k.Wr * u * u;
        float g = 2. * k.Wr / k.Ld + abs(k.rsS1);
        float rid = max((k.rrS - k.rsS - wr) / sqrt(1. + g * g), max(k.sq - k.Ld, -k.sq - .05));
        rid = max(rid, (k.rsS - .03 - k.rrS) / sqrt(1. + k.rsS1 * k.rsS1));     // shell: never inside the stem core
        prof = smin(prof, rid, .03);
    }
    float rr = .7 * ht;
    vec2 q = vec2(dl, prof);
    float d = length(max(q + rr, 0.)) + min(max(q.x, q.y) + rr, 0.) - rr;
    info = vec4(clamp((k.r - rIn) / max(k.Rg - rIn, 1e-3), 0., 1.), clamp(k.h / max(dep, 1e-3), 0., 1.), ht, -pEdge);
    return d;
}

MushroomGills mushroomGills(vec3 p, vec2 cap, float count, float lamellae, MushroomGillsSpec s) {
    MushroomGills o;
    float R = max(cap.x, 1e-4);
    vec3 q = p / R;
    float N = max(floor(count + .5), 3.);
    float T = lamellae > 0. ? clamp(floor(s.tiers + .5), 0., 3.) : 0.;
    float Nt = N * exp2(T);
    float r = length(q.xz);
    float phi = atan(q.z, r > 1e-7 ? q.x : 1.);

    // ---------------------------------------------------------------- cap (revolved 2D section)
    vec2 yu = mushroomGills_under(r, s);
    float dUnder = (yu.x - q.y) / sqrt(1. + yu.y * yu.y);
    float h0 = max(cap.y / R, s.rimThick + .1);
    float ym = mushroomGills_under(1., s).x + s.rimThick;
    float cc = (h0 * h0 - 1. - ym * ym) / (2. * (h0 - ym));
    float dTop = length(vec2(r, q.y - cc)) - (h0 - cc);
    float dCap = smax(dTop, dUnder, max(s.rimRound, 1e-4));

    // ---------------------------------------------------------------- stem (bent axis, radius profile)
    float Ls = max(s.stemLength, .05);
    float sq = -q.y;
    float sqc = max(sq, 0.);
    float axs = s.stemBend * sqc * sqc / (Ls * Ls);
    float ax1 = 2. * s.stemBend * sqc / (Ls * Ls);
    vec2 sxz = vec2(q.x - axs, q.z);
    float rrS = length(sxz);
    float psi = atan(sxz.y, rrS > 1e-7 ? sxz.x : 1.);
    vec2 rs = mushroomGills_stemR(sq, s);
    float stA = .0009 * s.striation * smoothstep(.0, .25, sq);
    float stri = stA * (sin(23. * psi + 1.3 * sin(3. * psi + 4. * sq)) + .6 * sin(37. * psi + 1.5 * sin(5. * psi - 3. * sq)));
    float stSlope = stA * (23. + 3.9 + .6 * (37. + 7.5)) / max(.8 * s.stemRadius, .02) + stA * (5.2 + 2.7);
    float gs = abs(rs.y) + abs(ax1);
    float dStem = (rrS - rs.x - stri) / (sqrt(1. + gs * gs) + stSlope);
    dStem = max(dStem, max(sq - Ls - .2, -sq - .15));

    // ring / annulus: thin hanging skirt, revolved segment around the bent stem axis
    float dRing = 1e5;
    if (s.ring > 0.) {
        float rsr = mushroomGills_stemR(s.ringPos, s).x;
        // hanging skirt with a ragged, lobed lower edge (integer angular frequencies: seam-free)
        float rag = .1 * sin(5. * psi) + .06 * sin(9. * psi + 1.) + .03 * sin(13. * psi + 2.3) + .02 * sin(23. * psi + .4);
        vec2 A = vec2(-.03, 0.), B = vec2(s.ringWidth * s.ring * (1. + .5 * rag), .13 * s.ring * (1. + rag));
        vec2 pa = vec2(rrS - rsr, sq - s.ringPos) - A, ba = B - A;
        float t = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
        // |dB/dψ| <= .27·ring (|rag'| <= 1.89) over rr >= .17  ->  angular slope <= 1.6·ring
        float rs2 = 1.6 * s.ring;
        dRing = (length(pa - ba * t) - .012 * (1. - .6 * t)) / sqrt(1.44 + rs2 * rs2);
    }

    // ---------------------------------------------------------------- gills
    float t1 = clamp(s.attach, 0., 1.), t2 = clamp(s.attach - 1., 0., 1.);
    float apexR = mushroomGills_stemR(0., s).x;
    MushroomGillsCtx k;
    k.r = r; k.phi = phi; k.h = yu.x - q.y; k.yu1 = yu.y; k.sq = sq; k.rrS = rrS; k.rsS = rs.x; k.rsS1 = rs.y + ax1;
    k.apexR = apexR; k.Rg = .985; k.D = max(s.depth, 0.);
    k.a0 = mix(.55, .8, t1) + .2 * t2;
    k.c = mix(1., 0., t1);
    k.Ld = s.decurrence * t2;
    k.Wr = .22 * t2;
    float rIn0 = mix(apexR + s.freeGap, apexR * .8, t1);
    float D0 = TAU / N, slotSp = TAU / Nt;
    float angJ = s.jitter * .08 * slotSp;
    float forkSl = s.fork * .5 * D0 * 1.5 / max(s.forkLen, .01);
    k.Glat = 1.05 + s.wave * TAU / max(s.waveLen, .02) + abs(s.thickRoot - s.thickEdge) / max(k.D, 1e-3) + forkSl;
    float htMax = .5 * max(s.thickRoot, s.thickEdge) + s.wave;

    float yLow = -(s.arch + s.inroll) - k.D * 1.1 - k.Ld - .05;
    float dBox = max(r - 1.03, max(yLow - q.y, q.y - .03));
    float dGill = k.D > 0. ? dBox : 1e5;          // early-out (dBox >= .03 here) or no gills at depth 0
    vec4 info = vec4(0.), inf;
    float bSlot = 0., bTier = 0., dPlate = 1e5;   // dPlate: nearest evaluated plate (masks only)
    if (dBox < .03 && k.D > 0.) {
        dGill = 1e5;
        // tier 0: primaries at theta = m * D0
        float f = phi / D0, m = floor(f + .5);
        for (int i = 0; i < 2; i++) {
            float mm = i == 0 ? m : m + (f > m ? 1. : -1.);
            float sl = mod(mm, N) * exp2(T);
            float dd = mushroomGills_plate(k, s, mm * D0, sl, 0., rIn0, 0., angJ, inf);
            if (dd < dGill) { dGill = dd; info = inf; bSlot = sl; bTier = 0.; }
        }
        // Members beyond the evaluated pair are >= one tier spacing away in angle (lateral bound) and
        // never exist inside their tier's innermost possible end (radial floor): max of two lower bounds.
        float floor0 = rIn0 - .0075 * s.jitter - .02 * k.c - .002 - r;
        // decurrent runs reach inside rIn0 only as a shell on the stem surface
        if (k.Ld > 0.) floor0 = min(floor0, max((k.rsS - .03 - k.rrS) / sqrt(1. + k.rsS1 * k.rsS1),
                                                max(k.sq - k.Ld, -k.sq - .05)));
        float far = max((r * sin(min(D0 - angJ, .5 * PI)) - htMax) / k.Glat, floor0);
        // lamellula tiers: tier t sits at odd multiples of D0 / 2^t, length span * shortFrac^t * lamellae
        float span = k.Rg - rIn0;
        for (int it = 1; it <= 3; it++) {
            float tt = float(it);
            if (tt > T) break;
            float st = D0 / exp2(tt - 1.);
            float len = span * pow(max(s.shortFrac, 0.), tt) * lamellae;
            float rInT = k.Rg - min(len, span);
            float ft = phi / st - .5, mt = floor(ft + .5);
            for (int i = 0; i < 2; i++) {
                float mm = i == 0 ? mt : mt + (ft > mt ? 1. : -1.);
                float sl = mod((2. * mm + 1.) * exp2(T - tt), Nt);
                float dd = mushroomGills_plate(k, s, (mm + .5) * st, sl, tt, rInT, .5 * st, angJ, inf);
                if (dd < dGill) { dGill = dd; info = inf; bSlot = sl; bTier = tt; }
            }
            far = min(far, max((r * sin(min(st - angJ - s.fork * .5 * st, .5 * PI)) - htMax) / k.Glat,
                               rInT - .025 * s.jitter - .024 - .002 - r));
        }
        dPlate = dGill;
        // continuous hand-over to the box early-out at dBox = .03 (all three terms are lower bounds)
        dGill = max(dBox, min(min(dGill, far), .06 - dBox));
    }

    // ---------------------------------------------------------------- union + masks
    float fil = max(s.fillet, 1e-4);
    float dCS = smin(dCap, dStem, fil);
    float d = smin(dCS, dGill, .008);
    d = smin(d, dRing, .02);

    float e = .002;
    // masks use the evaluated plate distance, not the conservative far bound
    float gW = fallstep(-e, e, max(dGill, dPlate) - min(dCS, dRing));
    float rW = fallstep(-e, e, dRing - min(dCS, dGill)) * step(1e-6, s.ring);
    float sW = fallstep(-e, e, dStem - dCap) * (1. - gW);
    float cW = (1. - gW) * (1. - sW) * (1. - rW);
    float under = smoothstep(-.01, .01, dUnder - dTop) * step(r, 1.02);

    o.d = d * R;
    o.rib = gW;
    o.gill = max(gW, cW * under);
    o.radius = r;
    o.part = gW > .5 ? 1. : (rW > .5 ? 3. : (sW > .5 ? 2. : 0.));
    o.id = hash11(bSlot * 1.618 + .37);
    o.slot = bSlot;
    o.tier = bTier;
    o.gillUV = info.xy;
    o.edge = gW * fallstep(.0, .006, info.w);
    o.cuticle = cW * (1. - under);
    o.context = smoothstep(.004, .02, -dCap) * (1. - gW);
    o.stem = max(sW, rW);
    o.ring = rW;
    o.thickness = 2. * info.z * R;
    float cp = cos(phi), sp = sin(phi);
    o.radial = vec3(cp, 0., sp);
    o.tangent = vec3(-sp, 0., cp);
    o.stria = .5 + .5 * cos(phi * Nt);
    o.stemS = sq / Ls;
    o.stemP = vec3(sxz.x, sq, sxz.y) * R;
    o.capX = r;
    o.collar = cW * under * fallstep(rIn0 - .02, rIn0 + .02, r);
    o.dCap = dCap * R; o.dGill = dGill * R; o.dStem = min(dStem, dRing) * R;
    return o;
}

MushroomGills mushroomGills(vec3 p, vec2 cap, float count, float lamellae) {
    return mushroomGills(p, cap, count, lamellae, mushroomGillsSpec());
}

// Diffuse transmission through a gill plate of the given thickness (caller units) for light arriving at
// cosine cosL on the far face. mfp = mean free path (caller units); tint = spore-tinted tissue colour (linear).
vec3 mushroomGillsTranslucency(float thickness, float cosL, float mfp, vec3 tint) {
    return tint * exp(-max(thickness, 0.) / max(mfp, 1e-6)) * max(cosL, 0.);
}
