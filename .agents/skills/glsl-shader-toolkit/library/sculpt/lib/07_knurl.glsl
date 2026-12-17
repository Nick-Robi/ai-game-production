// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-07-knurl
// Formed (rolled) knurl on a turned part.
//
// Process: a hardened wheel carrying V-teeth is pressed into a turning blank
// and fed along it. Metal is not cut but displaced: the roots sink below the
// blank diameter, the teeth rise above it, and the band end piles up into a
// slight bulge. Where the wheel was not pressed to full depth the tooth tips
// stay flat (truncated land); the metal that flowed up the flanks rolls over at
// the land edge into a low rim (burr), so the land is very slightly cupped. The
// wheel enters and leaves the band with a shallow taper, so teeth fade out
// into an undercut relief groove; a wheel that loses register on its second
// revolution "double tracks", splitting each tooth with a shallower ghost
// groove. Outside the band the part keeps its turning feed marks.
//
// One groove family, section normal to the grooves (h = 0 is the blank):
//
//          burr rim (on the land only)          pitch
//         _/‾‾‾‾‾‾‾‾\_                     |<---------->|
//        /            \     flank = half tooth angle off vertical
//       /              \         ___
//  ----/----------------\-------/----- blank (h = 0, ~pitch diameter)
//                        \     /
//                         \___/  root radius
//
// Diamond male    = min of two crossing families -> raised truncated pyramids.
// Diamond female  = max of two crossing families -> pockets between ridges.
// Straight/helix  = one family (straight: helix forced to 0).
//
// Coordinates: uv = (circumferential arc length, axial position), in world
// units, so h is a world-unit radial displacement (the tooth geometry is fully
// determined by pitch and tooth angle; there is no separate depth knob). For a
// seamless wrap the circumferential period pitch / cos(helix) must divide the
// circumference: pitch = TAU * R * cos(helix) / N.
//
// Spec ("0 = off": zero switches the feature off; "> 0 required": a scale)
//   kind         KNURL_DIAMOND_MALE | _FEMALE | KNURL_STRAIGHT | KNURL_HELIX
//   pitch        normal distance between grooves of one family, > 0 required
//   helix        groove angle from the axis, rad (0..0.8; 30 deg is standard)
//   toothAngle   included tooth angle, rad (60..100 deg; 90 deg is DIN 82), > 0 required
//   truncation   fraction of full tooth height left unformed as flat land, 0 (sharp) .. 0.6
//   rootRadius   root fillet radius, world units, 0 (sharp V) .. 0.15 pitch
//   burr         rolled rim on the land edge, fraction of tooth height, 0 = off .. 0.1
//   bandStart/End  axial extent of the knurled band (uv.y)
//   runIn        axial length of the depth taper at each band end; 0 = abrupt band (v3: the
//                shortest taper is 0.1 pitch so the field stays continuous; knurlSlope grows)
//   bulge        displaced-metal swell in the taper zone, fraction of height, 0 = off .. 0.3
//   reliefWidth  half-width of the undercut groove centred on each band end, 0 = off
//   reliefDepth  depth of that groove below the blank, 0 = off
//   doubleTrack  depth of the mis-registered second pass, 0 = off .. 1 (full)
//   trackShift   register error of the second pass, fraction of pitch
//   feed         turning feed per revolution on the plain lands, 0 = no turning marks
//   noseRadius   turning tool nose radius (>= feed / 2 for full scallops; 0 = flat)
//   edgeRadius   (v3, appended) rounding of the land edge, world units, 0 = sharp crease .. 0.06 pitch
//   circumference (v3, appended) uv.x period of a closed part (TAU * R), 0 = open; makes
//                the tooth ids wrap so the atan seam does not split a tooth's id
//
// Result
//   h            radial displacement relative to the blank, world units
//   crest, flank, root   tooth zone masks (sum = band; root also covers the relief groove)
//   id           per-tooth hash 0..1 (per groove for single-family kinds)
//   local        tooth-local coordinates, -0.5..0.5 in pitch units of each family
//   band         knurl engagement 0 (plain turned land) .. 1 (full depth)
//
// knurlBound(s) is the max |h|, for `if (d > bound) return d - bound;`.
// knurlSlope(s) is a bound on |grad h| (uv units), for `(d - h) / sqrt(1 + L * L)`.
// knurlTurning() is the feed-scallop helper also used for faces and lands.
//
// v3 changes
//   * The burr was a Gaussian bump centred on the land edge: half of it sat on
//     the flank and drew a second ridge parallel to the land outline (the
//     "inset facet" / double-edged pyramids). It is now a rim on the land side
//     only, decaying inward over a fifth of the land, and the flank meets the
//     land through a C1 round of `edgeRadius` (new, appended field), so each
//     tooth is a clean truncated pyramid with one crisp, slightly rolled edge.
//   * Turning-mark chatter varied per revolution as a step at each cusp (a
//     field discontinuity); it now varies continuously along the axis.
//   * Relief groove walls keep the floor's slope 2 depth / width; that slope
//     enters knurlSlope() (v2 scene used 1.8, the green ring in its check).
//   * knurlSlope() added; knurlBound() also covers the relief floor and burr.
//   * circumference (appended) wraps the tooth ids on a closed part.
//   * runIn = 0 no longer makes a height step at the band ends (a field
//     discontinuity, lipMax 2.0): the shortest taper is 0.1 pitch. That steep
//     taper raises knurlSlope() to ~3, so it costs march speed.
//   * Defaults: truncation .16 (was .22), burr .04, bulge .12, runIn .1,
//     relief groove .035 x .014 (wall slope .8).
// Supported extremes: as listed above. Slope bound L = knurlSlope(s) (about
// 1.4 at 90 deg teeth with the default taper); use STEP_SCALE <= 0.9 / sqrt(1 + L * L)
// on the raw `d - h`, or divide by sqrt(1 + L * L) and use STEP_SCALE 0.9.
//
// Cost: 2 profile evaluations (4 with double tracking), 2 hashes for the
// turning chatter, 1 hash for the tooth id. No noise.

const int KNURL_DIAMOND_MALE = 0;
const int KNURL_DIAMOND_FEMALE = 1;
const int KNURL_STRAIGHT = 2;
const int KNURL_HELIX = 3;

struct KnurlSpec {
    int   kind;
    float pitch, helix, toothAngle, truncation, rootRadius, burr;
    float bandStart, bandEnd, runIn, bulge, reliefWidth, reliefDepth;
    float doubleTrack, trackShift;
    float feed, noseRadius;
    float edgeRadius, circumference;
};

KnurlSpec knurlSpec() {
    KnurlSpec s;
    s.kind = KNURL_DIAMOND_MALE;
    s.pitch = .08;          s.helix = radians(30.);  s.toothAngle = radians(90.);
    s.truncation = .16;     s.rootRadius = .006;     s.burr = .04;
    s.bandStart = 0.;       s.bandEnd = 1.;          s.runIn = .1;
    s.bulge = .12;          s.reliefWidth = .035;    s.reliefDepth = .014;
    s.doubleTrack = 0.;     s.trackShift = .3;
    s.feed = .006;          s.noseRadius = .02;
    s.edgeRadius = .0025;   s.circumference = 0.;
    return s;
}

struct Knurl { float h, crest, flank, root, id; vec2 local; float band; };

// Feed scallops of a turning tool: 0 at the bottom of the nose-radius arc,
// rising to the cusp f^2 / 8r. The depth of cut chatters slowly along the axis
// (continuous, so the cusps between passes stay continuous).
float knurlTurning(float axial, float feed, float noseRadius) {
    if (feed <= 0.) return 0.;
    float k = axial / feed, x = (fract(k) - .5) * feed;
    float c = floor(k * .37), j = mix(hash11(c), hash11(c + 1.), smoothstep(0., 1., fract(k * .37)));
    // max(): a nose narrower than half the feed leaves flat-topped cusps, not NaN.
    return (noseRadius - sqrt(max(noseRadius * noseRadius - x * x, 0.))) * (.75 + .5 * j);
}

// Tooth geometry shared by both families, hoisted out of the per-family work.
struct KnurlTooth { float sinA, cosA, cotA, rho, top, land, apex, rim, rimW, er; };

KnurlTooth knurl_tooth(KnurlSpec s) {
    KnurlTooth t;
    float a = .5 * s.toothAngle;
    t.sinA = sin(a); t.cosA = cos(a); t.cotA = t.cosA / max(t.sinA, 1e-4);
    t.rho  = min(s.rootRadius, .2 * s.pitch);
    t.apex = .5 * s.pitch * t.cotA - t.rho * (1. / t.sinA - 1.);   // sharp-tip height above root bottom
    t.top  = t.apex * (1. - s.truncation);                           // land height above root bottom
    t.land = (t.top + t.rho * (1. / t.sinA - 1.)) / max(t.cotA, 1e-4);   // g where the flank reaches the land
    float lh = .5 * s.pitch - t.land;                                // land half-width
    t.rim  = s.burr * t.apex * sat(lh / (.15 * s.pitch));            // rim height (shrinks with a vanishing land)
    t.rimW = max(.35 * lh, 1e-5);                                    // rim decay into the land
    t.er   = s.edgeRadius;
    return t;
}

// Height above the root bottom at distance g (0 .. pitch/2) from the root
// centre: circular root fillet tangent to straight flanks (C1 at g = rho cos a),
// then the land (with its rim) joined to the flank by a C1 round.
float knurl_profile(float g, KnurlTooth t) {
    float gt = t.rho * t.cosA;
    float flank = g > gt ? g * t.cotA - t.rho * (1. / t.sinA - 1.) : t.rho - sqrt(max(t.rho * t.rho - g * g, 0.));
    float e = max(g - t.land, 0.) / t.rimW;
    float land = t.top + t.rim * exp(-e * e);                        // rim fades ~2 rimW inside the edge
    // Polynomial smin; the blend width is the edge radius measured on the slope.
    float k = t.er * 2.;
    return k > 0. ? smin(flank, land, k) : min(flank, land);
}

// One groove family at family coordinate w (crest at integer w), with the
// ghost groove of a second, mis-registered pass.
float knurl_family(float w, KnurlSpec s, KnurlTooth t) {
    float g = (.5 - abs(fract(w + .5) - .5)) * s.pitch;
    float h = knurl_profile(g, t);
    if (s.doubleTrack > 0.) {
        float h2 = knurl_profile((.5 - abs(fract(w + .5 + s.trackShift) - .5)) * s.pitch, t);
        h = min(h, t.top - s.doubleTrack * (t.top - h2));
    }
    return h;
}

float knurlBound(KnurlSpec s) {
    KnurlTooth t = knurl_tooth(s);
    float blank = .5 * t.top;
    float turn = s.feed > 0. && s.noseRadius > 0. ? 1.25 * min(s.noseRadius, .125 * s.feed * s.feed / s.noseRadius) : 0.;
    return max(t.top * (1. + s.bulge) + t.rim - blank, blank + s.reliefDepth) + turn;
}

// Bound on |grad h| in uv units: the flank (cot of the half angle) plus the
// band taper (relative height and bulge over runIn), the rim, and the relief wall.
float knurlSlope(KnurlSpec s) {
    KnurlTooth t = knurl_tooth(s);
    float taper = 1.5 / max(s.runIn, .1 * s.pitch) * (.5 * t.top + s.bulge * t.top * PI);
    float rimS = t.rim * .86 / t.rimW;
    float wall = s.reliefWidth > 0. ? 2. * s.reliefDepth / s.reliefWidth : 0.;
    return max(max(t.cotA, rimS), wall) + taper;
}

Knurl knurl(vec2 uv, KnurlSpec s) {
    KnurlTooth t = knurl_tooth(s);
    // Formed knurl conserves volume: the blank sits about half way up the tooth.
    float blank = .5 * t.top;

    Knurl r;
    float runIn = max(s.runIn, .1 * s.pitch);                             // abrupt band = steepest taper, never a step
    r.band = smoothstep(s.bandStart, s.bandStart + runIn, uv.y) * fallstep(s.bandEnd - runIn, s.bandEnd, uv.y);

    float beta = s.kind == KNURL_STRAIGHT ? 0. : s.helix;
    vec2 nA = vec2(cos(beta), -sin(beta)) / s.pitch, nB = vec2(nA.x, -nA.y);
    vec2 w = vec2(dot(uv, nA), dot(uv, nB));

    float hA = knurl_family(w.x, s, t), hT = hA, gov = w.x;
    if (s.kind == KNURL_DIAMOND_MALE || s.kind == KNURL_DIAMOND_FEMALE) {
        float hB = knurl_family(w.y, s, t);
        bool male = s.kind == KNURL_DIAMOND_MALE;
        bool pickB = male ? hB < hA : hB > hA;
        hT = pickB ? hB : hA;
        gov = pickB ? w.y : w.x;
        // Male teeth are centred on integer lattice points, female pockets between them.
        vec2 c = male ? floor(w + .5) : floor(w) + .5;
        r.local = w - c;
        // Ids repeat around a closed part: one turn shifts c by (N, N).
        if (s.circumference > 0.) {
            float N = max(floor(s.circumference * cos(beta) / s.pitch + .5), 1.);
            c = vec2(mod(c.x + c.y, 2. * N), c.x - c.y);
        }
        r.id = hash12(c);
    } else {
        float c = floor(w.x + .5);
        r.local = vec2(w.x - c, dot(uv, vec2(sin(beta), cos(beta))) / s.pitch);
        if (s.circumference > 0.) c = mod(c, max(floor(s.circumference * cos(beta) / s.pitch + .5), 1.));
        r.id = hash11(c * 1.618 + 3.1);
    }

    // Zones of the governing family, from the distance to its root centre.
    float g = (.5 - abs(fract(gov + .5) - .5)) * s.pitch;
    float zoneW = max(.04 * s.pitch, t.er);                          // antialias width of zone edges
    float crest = smoothstep(t.land - zoneW, t.land + .5 * zoneW, g);
    float root  = fallstep(.5 * t.rho * t.cosA, t.rho * t.cosA + zoneW, g);

    float rel = hT - blank;
    r.h = rel * r.band
        + s.bulge * t.top * sin(PI * r.band)                       // displaced metal piles up in the taper
        + (1. - r.band) * knurlTurning(uv.y, s.feed, s.noseRadius);

    // Undercut relief groove on each band end: parabolic floor continued by
    // straight walls of the same slope (C1, bounded slope), so it cuts teeth
    // and bulge alike without a height step.
    float relief = 0.;
    if (s.reliefWidth > 0. && s.reliefDepth > 0.) {
        float e = min(abs(uv.y - s.bandStart), abs(uv.y - s.bandEnd)) / s.reliefWidth;
        relief = sat(1. - e * e);
        r.h = min(r.h, s.reliefDepth * (e < 1. ? e * e - 1. : 2. * (e - 1.)));
    }

    r.crest = crest * r.band;
    r.root  = max(root * r.band, smoothstep(0., .3, relief));
    r.flank = max(r.band - r.crest - root * r.band, 0.) * (1. - r.root);
    return r;
}
