// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-17-weldbead
// Fillet weld laid along the seam where two parts meet (arc / MIG process).
//
// Process: the arc melts filler and both parents into a pool that travels
// along the seam. The pool's trailing edge freezes as a curved front, so the
// bead face records a train of overlapping crescent ripples ("stack of dimes")
// whose middle lags behind the toes: the arcs point back along the weld. The
// molten metal wets both parents, so each toe runs out tangentially into the
// plate. Cold metal at the start leaves a taller bulge; the arc stopping
// leaves a shallow dished crater; each restart overlaps the previous crater
// with a tie-in hump. Over-hot toes melt a small groove into the parent
// (undercut), molten droplets land on the plates nearby (spatter), and the
// parent metal shows oxide temper colours by the peak temperature it reached
// (heat-affected zone, HAZ).
//
// Cross-section in (a, b) = distances to the two parent surfaces:
//
//   b |\                    legA along a, legB along b
//     | )  <- face: circular arc through both toes, sagitta = convexity * throat
//  legB  \     (convex > 0, flat 0, dished < 0); ripples ride on the face
//     |___\___________ a
//    ^     ^ toe on part B: smooth-union radius toeRadius wets it into the plate,
//    toe on part A          the undercut groove sits just outside it
//
// Inputs: a, b = SDFs of the two parts (their zero sets must meet only at the
// seam within reach of the legs); t = arc length along the seam, increasing in
// travel direction. The bead is rounded off at s.start and s.end. The section
// is exact for perpendicular parts (tee, corner, lap with a and b orthogonal);
// for other angles (a, b) are oblique coordinates and the field is a bound up
// to 1 / sin(angle).
//
// Spec (world units unless noted; "0 = off": zero switches the feature off;
// "> 0 required": a scale)
//   legA, legB        fillet leg lengths measured along part A and part B, > 0 required
//   convexity         face sagitta as a fraction of the throat: -0.3 dished .. 0.3 crowned
//   toeRadius         smooth-union radius where the face wets into the parent, 0 = sharp toe
//   ripplePitch       mean travel per ripple (0.2 .. 0.45 of the face width), > 0 required
//   rippleRelief      ripple height (1 .. 4 % of the face width), 0 = off
//   rippleShape       crest fullness: 1 = sinusoid .. 3 = broad crowns with narrow valleys (>= 1)
//   rippleLag         how far the ripple middle lags behind the toes (0.3 .. 0.8 face width:
//                     crescents pointing back along the weld), 0 = straight fronts
//   rippleJitter      0..0.3 slow variation of spacing and relief, 0 = off
//   start, end        seam coordinates where the bead begins and stops, end > start required
//   startBulge        extra leg size at a cold start, fraction, 0 = off
//   startLength       decay length of the start bulge (0 also turns it off)
//   craterDepth       depth of the end crater, 0 = off
//   craterLength      length of the crater oval (~ face width); 0 = no crater or pinhole
//   pinholeRadius     shrinkage pinhole in the crater centre, 0 = off
//   restartInterval   seam length per run between tie-ins, 0 = one run
//   restartHump       swell where a run overlaps the previous one, fraction of leg, 0 = off
//   undercutDepth     toe groove melted into the parent, 0 = off
//   undercutWidth     radius of that groove (0 also turns it off)
//   spatterCell       spatter lattice cell on each parent surface, > 0 required
//   spatterChance     droplet probability next to the toe, 0 = off
//   spatterSize       largest droplet radius (< spatterCell / 2), 0 = off
//   spatterReach      e-folding distance of spatter density away from the toe, 0 = off
//   hazWidth          e-folding width of the heat-affected zone from the weld, 0 = haz output 0
//   hazVariation      0..0.5 slow change of that width along the seam, 0 = off
//
// Result
//   d        distance: parts ∪ bead − undercut ∪ spatter
//   bead     1 on weld metal (soft over the wetted toe)
//   ripple   position within the current ripple, 0 .. 1 (0 and 1 = valley)
//   toe      distance from the weld footprint across the parent surface (0 on the bead)
//   haz      peak-temperature proxy 0..1 (1 at the toe), decaying with distance
//            from the weld footprint (rounded around the bead ends)
//   spatter  1 on spatter droplets
//   run      index of the run (restart segment) — per-run tint/slag variation
//
// v3 changes
//   * Face: v2 bent the implicit x + y - 1 by a crown term of u = x / (x + y), an
//     unbounded-gradient warp that made the bead read as a bulbous tube. The
//     face is now an exact circular arc through both toes (sagitta =
//     convexity * throat), so the toes meet the plates at a real contact angle
//     and toeRadius wets them in tangentially.
//   * Ripples: v2 used a sawtooth with a 15 %-of-pitch rising edge (thin
//     wire-like rims), fronts that LED at mid-face, and per-ripple hashes (steps
//     between ripples). Now a smooth periodic profile of a continuous phase
//     (jitter is value noise), crescents lagging at mid-face, relief fading to
//     the toes; the bead field is divided by its slope bound weldBeadSlope().
//     rippleShape now means crest fullness (1 = sinusoid); rippleLag is the lag
//     of the middle behind the toes.
//   * Crater: a cos^2 dish inside the bead instead of a squared paraboloid
//     reaching the bead edge (read as a clipped sphere); the end of the bead is
//     rounded with a longer, lower cap than the start.
//   * HAZ: measured from the rounded weld footprint (v2: max of two toe lines
//     and an along-seam term = a rectangle with mitred corners).
// Supported extremes: as listed above. weldBeadSlope(s) is the gradient bound
// of the ripple / crater relief; the field returned is already divided by it,
// so STEP_SCALE 0.8 is safe. Skip the call when min(a, b) is beyond
// 1.3 max(legA, legB) + spatterSize — then d = min(a, b).
//
// Cost: 2 value noises (ripple jitter, HAZ width), 2 hashes for spatter, one
// sqrt per arc. No loops.

struct WeldBeadSpec {
    float legA, legB, convexity, toeRadius;
    float ripplePitch, rippleRelief, rippleShape, rippleLag, rippleJitter;
    float start, end, startBulge, startLength, craterDepth, craterLength, pinholeRadius;
    float restartInterval, restartHump;
    float undercutDepth, undercutWidth;
    float spatterCell, spatterChance, spatterSize, spatterReach;
    float hazWidth, hazVariation;
};

WeldBeadSpec weldBeadSpec() {
    WeldBeadSpec s;
    s.legA = .08;  s.legB = .08;  s.convexity = .1;  s.toeRadius = .008;
    s.ripplePitch = .021;  s.rippleRelief = .0007;  s.rippleShape = 1.;  s.rippleLag = .04;  s.rippleJitter = .3;
    s.start = -1.;  s.end = 1.;  s.startBulge = .12;  s.startLength = .05;
    s.craterDepth = .006;  s.craterLength = .09;  s.pinholeRadius = .0025;
    s.restartInterval = .45;  s.restartHump = .03;
    s.undercutDepth = .0004;  s.undercutWidth = .003;
    s.spatterCell = .03;  s.spatterChance = .35;  s.spatterSize = .004;  s.spatterReach = .05;
    s.hazWidth = .06;  s.hazVariation = .25;
    return s;
}

struct WeldBead { float d, bead, ripple, toe, haz, spatter, run; };

// Spatter on one parent surface: u = along seam, v = distance from the seam
// across the surface, w = height above it. One droplet per cell at most and
// its centre is kept a radius inside the cell, so the own cell is provably the
// only one that can be within reach.
float weldBead_spatter(float u, float v, float w, float toeV, float seed, WeldBeadSpec s) {
    vec2 cell = floor(vec2(u, v) / s.spatterCell);
    vec3 h = hash32(cell + seed);
    float vc = (cell.y + .5) * s.spatterCell;
    if (vc < toeV || h.z > s.spatterChance * exp(-(vc - toeV) / s.spatterReach)) return 1e3;
    float r = s.spatterSize * (.25 + .75 * h.x * h.x * h.x);               // many fine, few large
    vec2 c = (cell + .5) * s.spatterCell + (h.xy - .5) * (s.spatterCell - 2. * r);
    const float FLAT = .6;                                                 // landed droplets slump a little
    return (length(vec3(u - c.x, v - c.y, w / FLAT + .35 * r)) - r) * FLAT;   // centre sunk: fused, not perched
}

// Ripple profile of phase f (one ripple per unit), 0 in the valley, 1 on the
// crown. Skewed cosine: steeper toward the next ripple (its puddle overlaps
// this one), long gentle back; shape > 1 broadens the crown.
float weldBead_ripple(float f, float shape) {
    const float SKEW = .45;
    float g = fract(f), x = g + SKEW / TAU * sin(TAU * g);
    float c = .5 - .5 * cos(TAU * x);
    return 1. - pow(1. - c, max(shape, 1.));
}

// Gradient bound of the bead relief (ripples + crater), world units / world units.
float weldBeadSlope(WeldBeadSpec s) {
    float P = s.ripplePitch;
    float A = min(s.legA, s.legB);
    // |grad phase| <= (1 + 0.8 J) / P along the seam plus lag * |grad across| / P across the
    // face, with across = 1 - s^2, s = x - y (x, y = a/A, b/B): |grad across| <= 2.83 s / A.
    // The relief carries the toe fade across (2 - across) = 1 - s^4, so the lag term is at
    // most max(s (1 - s^4)) 2.83 / A = 1.52 / A, and the fade itself adds 4 * 1.41 / A.
    float ga = 5.66 / A;
    float gp = (1. + .8 * s.rippleJitter) / P + s.rippleLag * 1.52 / (A * P);
    float prof = PI * (1. + .45) * max(s.rippleShape, 1.) + 1.7 * s.rippleJitter;   // + relief jitter
    float rip = s.rippleRelief * (1. + s.rippleJitter) * (prof * gp + ga);
    float cr = s.craterLength > 0. ? s.craterDepth * 1.6 * length(vec2(2. / s.craterLength, 2.1 / A)) : 0.;
    // Leg changes along the seam move the face: cold-start bulb and tie-in hump.
    float leg = max(s.legA, s.legB);
    float lk = (s.startLength > 0. ? s.startBulge * leg / s.startLength : 0.) + s.restartHump * leg / P;
    return rip + cr + lk;
}

WeldBead weldBead(float a, float b, float t, WeldBeadSpec s) {
    WeldBead r;
    float parts = min(a, b);
    float tl = t - s.start, P = s.ripplePitch;

    // Run structure. A new run starts on top of the previous one's end: the
    // overlap swell rises just before the boundary and decays over ~1.5 ripples
    // after it, so leg size stays continuous.
    float runLen = s.restartInterval > 0. ? s.restartInterval : 1e6;
    r.run = floor(tl / runLen);
    float nb = floor(tl / runLen + .5), tb = tl - nb * runLen;
    float tie = nb > 0. ? smoothstep(-1.5 * P, 0., tb) * exp(-max(tb, 0.) / (2. * P)) : 0.;

    // Leg size: cold-start bulb, tie-in overlap.
    float bulb = s.startBulge > 0. && s.startLength > 0. ? s.startBulge * exp(-max(tl, 0.) / s.startLength) : 0.;
    float k = 1. + bulb + s.restartHump * tie;
    float A = s.legA * k, B = s.legB * k;

    // Section: circular arc through the toes (0, B) and (A, 0).
    vec2 q = vec2(a, b);
    float c = length(vec2(A, B));
    vec2 nrm = vec2(B, A) / c;                                            // outward chord normal
    float throat = A * B / c;
    float chord = dot(q, nrm) - throat;
    float sag = s.convexity * throat, face = chord;
    if (abs(sag) > 1e-6) {
        float R = (.25 * c * c + sag * sag) / (2. * abs(sag));
        vec2 M = .5 * vec2(A, B);
        if (sag > 0.) face = length(q - (M - nrm * (R - sag))) - R;      // disk containing the corner
        else face = max(chord, R - length(q - (M + nrm * (R + sag))));    // corner triangle minus a disk
    }

    // Position across the face: 0 / 1 at the toes, across = 1 mid-face.
    float x = a / A, y = b / B;
    float u = sat(.5 + .5 * (x - y));
    float across = sat(1. - (x - y) * (x - y));

    // Ripples: continuous phase, middle lagging behind the toes, slow jitter of
    // spacing (phase warp, monotonic for J <= 0.3) and of relief.
    float ts = t - s.start;
    float J = s.rippleJitter;
    float ph = (ts + s.rippleLag * across) / P + J * (vnoise(vec2(ts / (2.5 * P), 4.7)) - .5);
    r.ripple = fract(ph);
    float relief = s.rippleRelief * (1. + J * (2. * vnoise(vec2(ph * .55, 1.3)) - 1.));
    // Relief fades toward the toes and in the start / crater zones.
    float fade = across * (2. - across) * smoothstep(.3 * throat, .6 * throat + 1.5 * P, ts)
               * smoothstep(.6 * s.craterLength, 1.2 * s.craterLength + P, s.end - t);
    float h = relief * fade * weldBead_ripple(ph, s.rippleShape);

    // End crater: cos^2 dish inside the bead footprint, centred just before the stop.
    float tc = s.end - .6 * s.craterLength;
    if (s.craterLength > 0. && s.craterDepth > 0.) {
        float ce = (t - tc) / (.5 * s.craterLength), cv = (u - .5) / .34;
        float cq = sqrt(ce * ce + cv * cv);
        h -= s.craterDepth * (cq < 1. ? .5 + .5 * cos(PI * cq) : 0.);
    }
    float L = weldBeadSlope(s);
    float hmax = s.rippleRelief * (1. + J);
    float bead = max(face - hmax, (face - h) / sqrt(1. + L * L));         // both are lower bounds; max is continuous
    // Shrinkage pinhole: a small spherical pit at the bottom of the crater (exact in (a, b, t)).
    if (s.craterLength > 0. && s.pinholeRadius > 0.) {
        vec2 pq = .5 * vec2(A, B) + nrm * (sag - s.craterDepth);
        bead = max(bead, -(length(vec3(q - pq, t - tc)) - s.pinholeRadius));
    }

    // Ends: the bead is cut by spheres about the root line (exact in (a, b, t)),
    // so it ends as a dome that narrows and drops together, as the pool
    // freezes, instead of a prism end; the cut is softened by a smooth max.
    float Re = 1.25 * max(A, B);
    float cap = length(vec3(q, max(max(s.start + Re - t, t - s.end + Re), 0.))) - Re;
    bead = smax(bead, cap, .3 * throat);
    float rS = Re, rE = Re;                                               // extent of the end domes (undercut taper)

    r.d = s.toeRadius > 0. ? smin(parts, bead, s.toeRadius) : min(parts, bead);
    // Weld metal: the bead outside the parents (soft over the wetted toe) plus a
    // shallow fusion zone melted into them (only visible on a section).
    float kb = max(.5 * s.toeRadius, .0015), pen = .12 * throat;
    r.bead = smoothstep(-.5 * kb, .5 * kb, parts - bead) * smoothstep(-pen - .002, -pen + .002, parts);

    // Undercut: a shallow trough melted into each parent along the wetted toe
    // (the smooth union spreads the toe ~toeRadius / 2 past the leg), modelled
    // as a smooth depression of the field (no rims). Intermittent along the
    // seam, and tapering out before the domed ends. Slope <= 1.4 ud / ur; the
    // uncarved field is also a bound outside the trough, and max() of the two
    // bounds keeps the far field unscaled.
    float inRun = max(s.start - t, t - s.end);                            // > 0 beyond the bead ends
    if (s.undercutDepth > 0. && s.undercutWidth > 0.) {
        float taper = sat(min(t - s.start - rS, s.end - rE - t) / (3. * P));
        float ud = s.undercutDepth * taper * smoothstep(.3, .7, vnoise(vec2(t / (4. * P), 8.1)));
        float ur = s.undercutWidth;
        float toeA = B + .4 * s.toeRadius, toeB = A + .4 * s.toeRadius;
        float xA = (b - toeA) / ur, xB = (a - toeB) / ur;
        float g = exp(-xA * xA) * fallstep(2. * ur, 5. * ur, abs(a)) + exp(-xB * xB) * fallstep(2. * ur, 5. * ur, abs(b));
        r.d = max(r.d, (r.d + ud * g) / (1. + 1.4 * s.undercutDepth / ur));
    }

    // Spatter on both parents.
    r.spatter = 0.;
    if (s.spatterChance > 0. && s.spatterSize > 0. && s.spatterReach > 0. && parts < s.spatterSize && inRun < s.spatterReach) {
        float sp = min(weldBead_spatter(t, b, a, B, 0., s), weldBead_spatter(t, a, b, A, 57.3, s));
        r.d = smin(r.d, sp, .0012);
        r.spatter = fallstep(0., .0012, sp);
    }

    // Heat-affected zone: distance across the parent surface from the weld
    // footprint, rounded around both ends. Its width drifts slowly with travel
    // speed; the part soaks up heat as the weld progresses, so later toes run hotter.
    float across0 = max(max(b - B, a - A), 0.);
    float along0 = max(inRun, 0.);
    r.toe = length(vec2(across0, along0)) * (1. - r.bead);
    r.haz = 0.;
    if (s.hazWidth > 0.) {
        float hw = s.hazWidth * (1. + s.hazVariation * (2. * vnoise(vec2(t / (3. * s.hazWidth), 5.3)) - 1.));
        float soak = mix(.85, 1., sat(tl / max(s.end - s.start, 1e-4)));
        r.haz = exp(-r.toe / hw) * soak;
    }
    return r;
}
