// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-05-hammered
// ============================================================================
// 05 hammered — individual hammer strikes on sheet metal (raising, planishing)
// ============================================================================
// Process. A smith raises a vessel over a stake, course after course, each
// blow overlapping the last. A blow is a rigid tool face pressed into the
// sheet: inside the contact patch the metal takes the face's shape. Where
// two blows overlap the deeper face wins, so neighbouring facets meet along
// the line where their two surfaces cross: a clean ridge, never a disc edge
// lying on top of another dent. The little metal a blow displaces collects
// on those ridges (and on the rim of the struck zone), where later blows
// leave it standing as a faint crest.
//
//     f_i = -depth_i * max(0, 1 + tilt_i x - shape(r))      facet of blow i, r in contact radii
//     m1, m2 = lowest and second-lowest of {0 (sheet), f_i}  (order statistics: continuous)
//     h = smin(m1, m2, ridge) + pile * ridgeBump(m2 - m1)
//
//   section through three blows:
//                 ridge (smin + pile)   ridge
//   ----.__      _.^._            _.^._      __.---- unstruck sheet (h = 0)
//          `----'     `----------'     `----'
//        ball peen: shallow bowl   planishing (face=1): flat facet
//
// Each facet goes to exactly 0 at its own contact edge and is 0 beyond it, so
// a blow that is not in the evaluated neighbourhood contributes exactly the
// sheet value: the field has no cell seams.
//
// Strikes live on the unit sphere of directions around the vessel's centre
// (caller passes the normalised direction), laid in latitude courses: course j
// holds N_j = round(2pi cos(lat_j) / spacing) blows, alternate courses offset
// by half a blow like brickwork. `course` = 0 jitters positions by a full
// pitch (random blows); 1 keeps the smith's regular courses. A few sites get
// a second, lighter blow a little off the first (`restrike`). Within `fade`
// radians of latMin/latMax the blows get shallower and sparser, so the
// hammered zone runs out into the unstruck sheet instead of stopping on a
// scalloped line.
//
// Neighbourhood: own course and the two adjacent ones, three sites each (9,
// up to 18 blows with restrikes). A blow lies within J/2 + RESTRIKE pitch of
// its site, so a blow two sites away is at least 1.5 - J/2 - RESTRIKE pitch
// from any point of the own cell. The contact radius is clamped (aMax) so that
// the farthest reach of a facet stays inside that, with a 15% allowance for
// the lon pitch shrinking toward the poles: keep |latMin|, |latMax| below
// ~1.3 rad (vessels close at the top anyway).
//
// v3 changes. The height no longer depends on strike order (v2 applied
// `smin(h, face) + rim` blow by blow: every later blow's pile-up ring was laid
// across the floors of earlier dents, which rendered as concentric arcs and as
// raised lips crossing each other). Facets now combine by min (smoothed between
// the two lowest only), the pile-up sits on the ridges, the planishing face is
// a crowned flat face instead of a flat disc with a steep wall, and `fade`
// (appended) tapers the band edges. `course` now only shapes placement and the
// `order` output. Appended result fields: `edge`, `struck`. Appended function:
// `hammeredSlope(s)`.
//
// Spec (amounts: 0 switches the feature off; scales: > 0 required)
//   spacing     blow pitch on the direction sphere, radians, > 0 required  (.02..0.3)
//   radius      contact radius / pitch before clamping, > 0 required      (.3..1.)
//   radiusVar   per-blow radius variation, fraction                       (0..0.5)
//   depth       facet depth, height units (0 = smooth sheet)              (0..1)
//   depthVar    per-blow depth variation, fraction                        (0..0.8)
//   face        0 ball peen (spherical bowl) .. 1 planishing (crowned flat facet)
//   ellipse     max elongation of the patch from a tilted blow (0 = round) (0..0.4)
//   tilt        floor slope of the most elongated blow along its long axis (0..0.5)
//   pile        crest height on ridges, fraction of depth                 (0..0.1)
//   ridge       rounding of ridges where facets meet, fraction of depth (0 = crisp) (0..0.4)
//   course      0 random blows .. 1 strict courses
//   density     probability that a blow lands at a site                   (0..1)
//   latMin/Max  latitude band the courses cover, radians
//   restrike    probability that a site is struck twice                   (0..0.5)
//   faceMarks   amplitude of hammer-face polish scuffs, fraction of depth  (0..0.01)
//   seed        variation
//   fade        width of the depth taper inside latMin/latMax, radians (0 = abrupt)
//
// Result
//   h       surface offset along the normal: 0 unstruck, < 0 in facets, > 0 on crests
//   id      0..1 random value of the visible (deepest) blow, 0 if none
//   order   blow order of that blow (course index + fraction along the course)
//   rim     0..1, crest standing above the unstruck sheet
//   rho     radial coordinate inside the visible facet: 0 centre .. 1 contact edge,
//           2 where unstruck
//   edge    0..1, 1 on a ridge between two facets (or facet and sheet), 0 a
//           facet-depth/2 below it; stable across blows (depends on m2 - m1 only)
//   struck  0..1 local blow strength (1 inside the band, 0 outside the fade)
//
// Supported extremes: as listed per field; with face 1 and tilt .5 the facet
// slope reaches ~4.6 depth/radius. hammeredSlope(s) returns a bound on |grad h|
// per unit of direction space; for a displacement of amplitude A on a body at
// distance R from the centre use  (d - A h) / sqrt(1 + (A * slope / R)^2)
// and STEP_SCALE .8.
//
// Cost: 9 sites x (2 hash33 + 4 sin/cos) plus one hash33 per restrike, no
// sorting, 1 vnoise for the face scuffs.

struct HammeredSpec {
    float spacing;
    float radius;
    float radiusVar;
    float depth;
    float depthVar;
    float face;
    float ellipse;
    float tilt;
    float pile;
    float ridge;
    float course;
    float density;
    float latMin;
    float latMax;
    float restrike;
    float faceMarks;
    float seed;
    float fade;
};

HammeredSpec hammeredSpec() {
    HammeredSpec s;
    s.spacing = .09;
    s.radius = .9;
    s.radiusVar = .25;
    s.depth = 1.;
    s.depthVar = .4;
    s.face = .5;
    s.ellipse = .15;
    s.tilt = .25;
    s.pile = .04;
    s.ridge = .15;
    s.course = .8;
    s.density = .97;
    s.latMin = -1.2;
    s.latMax = 1.2;
    s.restrike = .2;
    s.faceMarks = .002;
    s.seed = 0.;
    s.fade = .2;
    return s;
}

struct Hammered { float h; float id; float order; float rim; float rho; float edge; float struck; };

const float HAMMERED_RESTRIKE = .15;                              // max restrike offset from its site, pitches
const float HAMMERED_PILE_W = .3;                                 // crest half-width, in (m2 - m1) / depth

// Tool face in contact-radius units: 1 - shape(r) is the indentation. Ball
// peen is a paraboloid (spherical bowl); planishing a crowned face, flat in
// the middle and rolling off toward the edge of contact.
float hammered_shape(float r2, float face) {
    return mix(r2, r2 * (.5 + .5 * r2), face);
}

// Farthest contact radius of a facet: 1 + tilt x - shape(r) = 0 along the tilt
// axis; shape >= r^2 for r >= 1, so the paraboloid root bounds both faces.
float hammered_reach(float tilt) {
    return .5 * (tilt + sqrt(tilt * tilt + 4.));
}

// |d shape / dr| + tilt at the reach: the facet slope per contact radius.
float hammered_faceSlope(HammeredSpec s) {
    float rc = hammered_reach(s.tilt);
    return mix(2. * rc, rc + 2. * rc * rc * rc, sat(s.face)) + s.tilt;
}

// Contact radius clamp (in pitches) that keeps every facet inside the 3x3 neighbourhood.
float hammered_aMax(HammeredSpec s) {
    float jit = mix(1., .3, sat(s.course));
    return .85 * (1.5 - .5 * jit - HAMMERED_RESTRIKE) / (hammered_reach(s.tilt) * (1. + s.ellipse));
}

// Bound on |grad h| per unit of direction space (h in height units).
float hammeredSlope(HammeredSpec s) {
    float aMin = s.spacing * min(s.radius * (1. - s.radiusVar) * .8, hammered_aMax(s));
    float S = hammered_faceSlope(s) / max(aMin, 1e-6);
    // ridge smin keeps the slope of its inputs; the crest bump adds pile * 1.5 / W of 2 S
    return s.depth * S * (1. + 3. * s.pile / HAMMERED_PILE_W) + s.faceMarks * s.depth * 60. / max(aMin, 1e-6);
}

Hammered hammered(vec3 dir, HammeredSpec s) {
    Hammered r = Hammered(0., 0., 0., 0., 2., 0., 0.);
    float lat = asin(clamp(dir.y, -1., 1.)), lon = atan(dir.z, dir.x);
    float sp = max(s.spacing, 1e-4);
    float jit = mix(1., .3, sat(s.course));                                    // position jitter, pitches
    float aMax = hammered_aMax(s);
    float fadeW = max(s.fade, 1e-5);
    r.struck = s.depth > 0. ? linstep(s.latMin, s.latMin + fadeW, lat) * fallstep(s.latMax - fadeW, s.latMax, lat) : 0.;
    if (s.depth <= 0.) return r;

    // two lowest candidates; the sheet (0) is always one of them
    float m1 = 0., m2 = 0.;
    float id1 = 0., ord1 = 0., rho1 = 2.;
    vec2 loc1 = vec2(0);
    float j0 = floor(lat / sp);
    float kr = s.ridge;
    for (int dj = -1; dj <= 1; dj++) {
        float j = j0 + float(dj), latRow = (j + .5) * sp;
        if (latRow < s.latMin - .5 * sp || latRow > s.latMax + .5 * sp) continue;
        float N = max(round(TAU * cos(latRow) / sp), 3.);
        float phase = .5 * mod(j, 2.);                                         // brickwork stagger
        float k0 = floor(lon * N / TAU - phase);
        for (int dk = -1; dk <= 1; dk++) {
            float k = k0 + float(dk), kk = mod(k, N);
            vec3 h1 = hash33(vec3(j, kk, s.seed));
            vec3 h2 = hash33(vec3(kk, j, s.seed + 19.));
            // a site takes one blow, sometimes a second one struck slightly off it
            for (int e = 0; e < 2; e++) {
                vec3 h3 = e == 0 ? vec3(.5) : hash33(h2 * 57.3 + h1);
                if (e == 1 && fract(h3.z * 7.7) >= s.restrike) break;
                float off = HAMMERED_RESTRIKE * float(e);
                float th = (k + .5 + phase + jit * (h1.x - .5) + 2. * off * (h3.x - .5)) * TAU / N;
                float la = (j + .5 + jit * (h1.y - .5) + 2. * off * (h3.y - .5)) * sp;
                // taper toward the band edges: shallower and sparser blows
                float taper = linstep(s.latMin, s.latMin + fadeW, la) * fallstep(s.latMax - fadeW, s.latMax, la);
                if (h1.z >= s.density * mix(.45, 1., taper) || taper <= 0.) break;
                float cl = cos(la), sl = sin(la), ct = cos(th), st = sin(th);
                vec3 d = dir - vec3(cl * ct, sl, cl * st);
                float psi = TAU * fract(h2.z + h3.z);
                vec2 l = rot2(psi) * vec2(dot(d, vec3(-st, 0, ct)), dot(d, vec3(-sl * ct, cl, -sl * st)));
                float tf = fract(h2.x * 13.7 + h3.y);                          // tilt and elongation share one cause
                float a = sp * min(s.radius * (1. + s.radiusVar * (2. * fract(h2.x + h3.x) - 1.)) * (1. - .2 * float(e)), aMax);
                vec2 loc = vec2(l.x / (1. + s.ellipse * tf), l.y) / a;
                float r2 = dot(loc, loc);
                float D = s.depth * (1. - s.depthVar * fract(h2.y + h3.z)) * (1. - .25 * float(e)) * taper;
                float q = max(0., 1. + s.tilt * tf * loc.x - hammered_shape(r2, s.face));
                // contact edge rolled over `ridge` (C1 Huber ramp): the sheet bends into the dent
                float f = -D * (q < kr ? q * q / (2. * kr) : q - .5 * kr);
                if (f >= m2) continue;
                if (f < m1) {
                    m2 = m1; m1 = f;
                    id1 = fract(h2.y * 31.1 + h1.x + h3.y);
                    ord1 = mix(fract(h1.z * 17.3) * 3., j + (k + 1.5 * fract(h1.z * 17.3)) / N, s.course) + .4 * float(e) / N;
                    rho1 = sqrt(r2); loc1 = loc;
                } else m2 = f;
            }
        }
    }

    // Ridge between two facets: smin of the two lowest plus the crest. Both fade
    // out as the second facet reaches the sheet (m2 -> 0), so the sheet itself
    // (m1 = m2 = 0) stays at exactly 0 and nothing switches when a facet's
    // support ends.
    float g = (m2 - m1) / s.depth;                                             // ridge distance, depth units
    float w2 = sat(-m2 / (.25 * s.depth));
    float round_ = kr > 0. ? .25 * kr * pow(max(1. - g / kr, 0.), 2.) : 0.;
    float crest = fallstep(0., HAMMERED_PILE_W, g);
    r.h = m1 + s.depth * w2 * (s.pile * crest - round_);
    r.edge = w2 * fallstep(0., .5, g);
    if (m1 < 0.) { r.id = id1; r.order = ord1; r.rho = rho1; }
    r.rim = s.pile > 0. ? sat(r.h / (s.pile * s.depth)) : 0.;
    // polish scuffs from the hammer face: faint parallel streaks in the
    // visible blow's frame, faded to nothing at its ridges so blows meet cleanly
    if (s.faceMarks > 0. && m1 < 0.)
        r.h += s.faceMarks * s.depth * (vnoise(vec2(1.5, 40.) * loc1 + 40. * id1) - .5) * sat(g / .3);
    return r;
}
