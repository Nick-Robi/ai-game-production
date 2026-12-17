// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-16-damgroove
// ============================================================================
// 16 damgroove — incised strokes (ZBrush Dam Standard, a stylus or loop tool
// drawn through leather-hard clay)
// ============================================================================
// Process. A pointed tool is dragged along a path. Hand pressure varies: it
// builds as the tool bites in, sags now and then, and eases off at lift, so
// width AND depth run to zero at both ends (a pointed, tapered tip, not a
// blunt step). Width and depth follow the pressure together (constant wall
// angle). Clay is not removed but shoved aside: it rolls up as a lip along
// both edges, bigger on the side the tool leans away from, with a crumbly
// burr on its crest. The tool's edge leaves fine drag marks running along
// the stroke on the walls and floor, and drags the nearby surface slightly
// toward the cut (pinch).
//
//   section (tool tilted to the right):     lip  burr
//                    .-.                   .-~-.
//   ________________/   \.                /     \_______  pinch: surface
//                        \  V (0) .. U (1)/                sags toward cut
//                         `-.________.-'   rounded bottom, drag marks along
//
// Strokes. Stroke helpers return the distance to the path, the arc-length
// coordinate along it, which side of it the point is on, and the arc length
// at the stroke's end: segments, arcs and Archimedean spirals; damJoin
// chains pieces into one continuous path (pass each piece the arc length
// where it starts). Several strokes are applied in drawing order by folding
// damGroove over a DamGroove that starts from damSurface(d). Each stroke:
//   h = min(h_before, tool) (+) lip - sag
// The tool is a solid (its walls continue above the surface at the rim
// slope), so inside a later stroke's channel every earlier lip and burr is
// sheared away; the later lip is then laid on whatever is there: it slumps
// into earlier grooves (added) and merges with earlier lips it runs onto
// ((+): cubic norm, ~max, so crossing lips do not stack into horns).
//
// v3 changes
//  * Distance field: d is now a bound by itself, (d_base - h) / sqrt(1 + L^2),
//    L = max over strokes so far of the cut slope + max of the lip slope, each
//    computed from the spec (taper and dips included). L is the same at every
//    point (a bound that switched on near a stroke made the field jump), so
//    callers should blend back to d_base outside the incised area (see scene).
//    Recommended STEP_SCALE .95.
//  * `chatter` / `chatterLen` are now drag marks: band-limited striations
//    running ALONG the stroke (spacing chatterLen across it, ~8x longer along
//    it). v2's sine ripple across the floor was a periodic comb of notches.
//  * Section: rounded bottom (V with a rounded tip at cusp 0 .. flat U at 1),
//    profile exponent 1..3 (v2 1..4); the walls continue above the surface
//    as the solid tool, only inside the stroke's reach.
//  * Pressure: width ∝ pressure (v2 width ∝ sqrt(pressure) with a 1/4-power
//    lift: a blunt square end); ends taper linearly to a point.
//  * damJoin: exact polyline distance min(a, b) (v2 smin raised a blob and a
//    crease at every vertex); `fillet` is now only the width of the band over
//    which arc length and side are handed over (no seam at the bisector).
//  * side is +1 LEFT of travel for every helper (v2 arcs/spirals: +1 outside)
//    and is a smooth function beyond the ends of every helper.
//  * damSpiral: perpendicular distance (radial x cos of the pitch angle) and
//    the nearest of three arm candidates (v2 could jump near the centre).
//  * Lip: rolls over the rim from .85 half-widths, steep inner face, crest at
//    .7 lipWidth; burr lumps ~.4 groove widths. Lips of crossing strokes merge.
//  * Result appends base, slope, lipSlope (bookkeeping for the bound).
//  Supported extremes (tested): wall 0..1.5, width x1.5, lip 0..0.6, burr 0..1,
//  chatter 0..0.15, cusp 0..1, tilt -1..1, tapers/dips/pinch 0. Slope L ~3..9.
//
// Spec (amounts: 0 switches the feature off; scales: > 0 required)
//   width      half-width of the cut at full pressure, world units, > 0 required
//   wall       wall slope: depth = wall * half-width (1 = 45 deg; 0 = no cut) (0..1.5)
//   cusp       floor shape: 0 V with a rounded tip .. 1 flat U with steep walls (0..1)
//   tilt       tool lean: shifts lip volume to one side (+ = right of travel) (-1..1)
//   lip        lip height, fraction of local depth (0 = no lips)    (0..0.6)
//   lipWidth   lip width, in half-widths, > 0 required when lip > 0  (.3..1.5)
//   burr       tearing of the lip crest 0..1 (lumps ~.4 groove widths, +-30% height)
//   chatter    drag-mark amplitude, fraction of depth (0 = none)     (0..0.15)
//   chatterLen drag-mark spacing across the stroke, world units, > 0 when chatter > 0
//              (keep >= width / 12; drag-mark slope ~ 3 chatter wall width / chatterLen)
//   pinch      0..1 narrows the floor and sags the surface toward the cut
//   taperIn    arc length over which pressure builds, world units (0 = full at once)
//   taperOut   arc length over which pressure releases, world units (0 = abrupt lift)
//              (keep tapers >= 2 widths)
//   dips       depth of random pressure sags 0..1 (0 = steady hand)
//   dipLen     typical length of a pressure sag, world units, > 0 required when dips > 0
//   seed       variation
// Stroke helpers: segment a != b, arc r > 0 and span > 0, spiral pitch > 0 required
// (and pitch > 2 * reach * width so neighbouring arms' profiles never meet, reach ~2.5);
// damJoin fillet 0 = hard hand-over.
//
// Result (accumulated over the fold)
//   d       distance after cutting: a conservative bound (use with STEP_SCALE <= 1)
//   h       surface offset from the original: < 0 in cuts, > 0 on lips (world)
//   groove  0..1 smooth: how deep below the original surface (1 at >= .6 of the
//           local cut depth); continuous, safe as a material mask
//   lip     0..1 smooth: height of surviving raised clay relative to its stroke's lip
//   along   arc length (world) on the stroke that dominates the point
//   depth   depth of the surface below the original, world units (>= 0)
//   base, slope, lipSlope: bound bookkeeping (base distance, max cut slope, max
//           lip slope of the strokes folded so far)
//
// Cost: stroke helpers are a few ALU ops (spiral one atan + 3 sincos);
// damGroove exits after one compare beyond the reach (~2.4 half-widths),
// otherwise 2 hash11 (pressure), 1 vnoise (drag marks) and, inside the lip
// band only, 1 vnoise for the burr.

// side: +1 left of travel, -1 right; beyond an end it is the sine of the
// angle between the end tangent and the offset, so it turns smoothly through 0.
struct DamStroke { float dist; float along; float side; float len; };

float damGroove_side(vec2 t, vec2 off, float dist) { return (t.x * off.y - t.y * off.x) / max(dist, 1e-6); }

// Straight stroke a -> b whose arc length starts at `along0`.
DamStroke damSegment(vec2 x, vec2 a, vec2 b, float along0) {
    vec2 pa = x - a, ba = b - a;
    float l = length(ba), h = clamp(dot(pa, ba) / (l * l), 0., 1.);
    vec2 off = pa - ba * h;
    float dist = length(off);
    return DamStroke(dist, along0 + h * l, damGroove_side(ba / l, off, dist), along0 + l);
}

// Arc of radius r around c, counter-clockwise from angle a0 through `span`
// radians (TAU: full circle, start and end meeting). Left of travel = inside.
DamStroke damArc(vec2 x, vec2 c, float r, float a0, float span) {
    vec2 q = x - c;
    float t = mod(atan(q.y, q.x) - a0, TAU);
    if (t > span) t = t - span < TAU - t ? span : 0.;               // beyond an end: nearer end point
    float a = a0 + t;
    vec2 e = c + r * vec2(cos(a), sin(a)), off = x - e;
    float dist = length(off);
    return DamStroke(dist, r * t, damGroove_side(vec2(-sin(a), cos(a)), off, dist), r * span);
}

// Archimedean spiral r = r0 + pitch * theta / TAU around c for `turns` turns,
// travelled outward counter-clockwise (left of travel = inward).
DamStroke damSpiral(vec2 x, vec2 c, float r0, float pitch, float turns) {
    vec2 q = x - c;
    float rq = length(q), f = mod(atan(q.y, q.x), TAU) / TAU, k = pitch / TAU;
    float n0 = round((rq - r0) / pitch - f);
    DamStroke best = DamStroke(1e9, 0., 0., r0 * TAU * turns + pitch * TAU * turns * turns / 2.);
    for (int j = -1; j <= 1; j++) {
        float u = n0 + float(j) + f, uc = clamp(u, 0., turns), th = TAU * uc;
        float rs = r0 + k * th;
        vec2 dir = vec2(cos(th), sin(th)), e = c + rs * dir, off = x - e;
        float dist = length(off);
        // on the arm x lies radially from e: the normal distance is that times cos(pitch angle)
        if (u == uc) dist *= rs / sqrt(rs * rs + k * k);
        if (dist < best.dist) {
            vec2 tng = normalize(k * dir + rs * vec2(-dir.y, dir.x));
            best.dist = dist;
            best.along = r0 * th + k * th * th * .5;
            best.side = damGroove_side(tng, off, length(off));
        }
    }
    return best;
}

// Path chaining: exact distance to the union; arc length and side are handed
// over across a band `fillet` wide around the line where both are equally
// near (on the inside of a corner the two disagree on arc length by ~2 dist
// cot(angle/2); beyond their ends on side), so nothing that depends on them
// seams along the bisector. Where a closed path meets its own start the arc
// lengths differ by ~len: there the nearer piece keeps its own (tapered ends).
DamStroke damJoin(DamStroke a, DamStroke b, float fillet) {
    DamStroke r = b;
    if (a.dist < b.dist) r = a;
    float t = fillet > 0. ? smoothstep(-1., 1., (b.dist - a.dist) / fillet) : step(a.dist, b.dist);   // 1: a, 0: b
    if (abs(a.along - b.along) < .5 * max(a.len, b.len)) r.along = mix(b.along, a.along, t);
    r.side = mix(b.side, a.side, t);
    r.dist = min(a.dist, b.dist);
    r.len = max(a.len, b.len);
    return r;
}

struct DamGrooveSpec {
    float width;
    float wall;
    float cusp;
    float tilt;
    float lip;
    float lipWidth;
    float burr;
    float chatter;
    float chatterLen;
    float pinch;
    float taperIn;
    float taperOut;
    float dips;
    float dipLen;
    float seed;
};

DamGrooveSpec damGrooveSpec() {
    DamGrooveSpec s;
    s.width = .03;
    s.wall = .8;
    s.cusp = .3;
    s.tilt = .25;
    s.lip = .18;
    s.lipWidth = .5;
    s.burr = .5;
    s.chatter = .06;
    s.chatterLen = .003;
    s.pinch = .25;
    s.taperIn = .1;
    s.taperOut = .22;
    s.dips = .3;
    s.dipLen = .25;
    s.seed = 0.;
    return s;
}

struct DamGroove { float d; float h; float groove; float lip; float along; float depth;
                   float base; float slope; float lipSlope; };

DamGroove damSurface(float d) { return DamGroove(d, 0., 0., 0., 0., 0., d, 0., 0.); }

const float DAM_SAG_R = 2.4;                    // pinch sag radius, half-widths
const float DAM_LEAN = .35;                     // wall-width change per unit tilt
const float DAM_LIP0 = .85;                     // lip starts rolling over the rim here (half-widths)
const float DAM_BURR_FREQ = 1.2;                // burr lumps per half-width: band limit
const float DAM_LIP_PEAK = .35;                 // crest position in the lip band (0..1): steep inner face
const float DAM_BURR_AMP = .6;                  // crest height swing at burr = 1 (x tear in +-.5)
const float DAM_DRAG_STRETCH = 8.;              // drag marks: length / spacing

// Hand pressure 0..1 at arc length s: bite in, sags, release; linear at the tips.
float damGroove_pressure(float s, float len, DamGrooveSpec g) {
    float tin = g.taperIn > 0. ? sat(s / g.taperIn) : 1.;
    float tout = g.taperOut > 0. ? sat((len - s) / g.taperOut) : 1.;
    float p = tin * (2. - tin) * tout * (2. - tout);
    if (g.dips <= 0.) return p;
    float u = s / g.dipLen + g.seed * 7.3, i = floor(u), f = fract(u);
    float sag = mix(hash11(i), hash11(i + 1.), f * f * (3. - 2. * f));
    return p * max(1. - g.dips * sag * sag, 0.);
}

// Compact quartic bump on [0, 2], peak 1 at 1, zero slope at both ends.
float damGroove_bump(float u) {
    float b = max(u * (2. - u), 0.);
    return b * b;
}

// Farthest reach of lip, sag or rising tool wall, in half-widths at full pressure.
float damGroove_reach(DamGrooveSpec s) {
    return (1. + DAM_LEAN * abs(s.tilt)) * max(s.lip > 0. ? DAM_LIP0 + 2. * s.lipWidth : 1.4, s.pinch > 0. ? DAM_SAG_R : 1.4);
}

DamGroove damGroove(DamGroove g, DamStroke k, DamGrooveSpec s) {
    // Slope bound, from the spec alone so it is the same everywhere (a bound that
    // switched on near a stroke would make the field jump at the switch):
    // L = steepest cut of any stroke + steepest lip of any stroke laid over it.
    float lean0 = 1. - DAM_LEAN * abs(s.tilt);
    float n = mix(1., 3., s.cusp), bR = mix(.35, .08, s.cusp);
    float rim = 1. / (sqrt(1. + bR * bR) * (sqrt(1. + bR * bR) - bR));          // d(rounded x)/dx at the rim
    float dwds = 2. / max(min(s.taperIn > 0. ? s.taperIn : 1e9, s.taperOut > 0. ? s.taperOut : 1e9), 1e-6);
    if (s.dips > 0.) dwds = max(dwds, 3. * s.dips / s.dipLen);
    dwds *= s.width;
    float lipMax = s.lip * s.wall * s.width * (1. + abs(s.tilt)) * (1. + .5 * DAM_BURR_AMP * s.burr);
    float Ltool = n * rim * s.wall * (1. + .2 * s.pinch) / lean0 * sqrt(1. + dwds * dwds);
    float Ldrag = s.chatter > 0. ? 3. * s.chatter * s.wall * s.width / s.chatterLen : 0.;
    float Lsag = .25 * s.pinch * s.wall * 1.54 / (DAM_SAG_R * lean0);
    float Llip = s.lip > 0. ? 1.54 * lipMax / (2. * DAM_LIP_PEAK * s.lipWidth * s.width * lean0) * (1. + dwds) : 0.;
    DamGroove r = g;
    r.slope = max(g.slope, Ltool + Ldrag + Lsag);
    r.lipSlope = max(g.lipSlope, Llip);
    float L = r.slope + r.lipSlope;
    r.d = (g.base - g.h) / sqrt(1. + L * L);

    float reach = damGroove_reach(s) * s.width;
    if (k.dist > reach || s.wall <= 0.) return r;                 // beyond every profile: seamless exit
    float w = s.width * damGroove_pressure(k.along, k.len, s);
    float depth = s.wall * w;
    if (depth <= 0.) return r;                                    // tip of the stroke: nothing cut here

    // tool: the leaning side cuts a wider, shallower wall; pinch narrows the floor
    float lean = 1. - DAM_LEAN * s.tilt * k.side;
    float x = k.dist / (w * lean);
    float xe = x * (1. + s.pinch * exp(-x * x));
    float xr = (sqrt(xe * xe + bR * bR) - bR) / (sqrt(1. + bR * bR) - bR); // rounded bottom, 1 at the rim
    float prof = xr < 1. ? pow(xr, n) - 1. : n * (xr - 1.);           // walls go on up as the solid tool
    if (s.chatter > 0.) {
        // drag marks: striations along the stroke, strongest on the floor and lower walls
        vec2 dm = vec2(k.dist * k.side / s.chatterLen, k.along / (DAM_DRAG_STRETCH * s.chatterLen) + s.seed * 5.1);
        prof -= 2. * s.chatter * (1. - .6 * xr * xr) * sat(1.4 - xr) * (vnoise(dm) - .5);
    }
    float tool = depth * prof;
    // the tool shears through whatever is there, earlier lips included; toward the reach
    // its body is lifted clear of everything (so the cut ends inside the reach)
    float q = smoothstep(.5, 1., k.dist / reach);
    tool += q * max(g.h - tool, 0.);
    float h = min(g.h, tool);
    float cut = sat((g.h - tool) / max(.3 * depth, 1e-6));

    // displaced clay rolled over the rim; its crest torn into lumps no smaller
    // than about one groove width (band-limited for the marcher and the normal)
    float lipH = 0.;
    if (s.lip > 0.) {
        float v = (x - DAM_LIP0) / (2. * s.lipWidth);                 // 0..1 across the lip band
        float crest = damGroove_bump(v < DAM_LIP_PEAK ? v / DAM_LIP_PEAK : 1. + (v - DAM_LIP_PEAK) / (1. - DAM_LIP_PEAK));
        lipH = s.lip * depth * (1. + s.tilt * k.side) * crest;
        if (lipH > 0. && s.burr > 0.) {
            float tear = vnoise(vec2(k.along, k.dist * k.side) * DAM_BURR_FREQ / s.width + s.seed * 13.) - .5;
            lipH *= 1. + DAM_BURR_AMP * s.burr * tear * crest;
        }
    }
    float sag = s.pinch * .25 * depth * damGroove_bump(1. + x / DAM_SAG_R);
    // the new lip rides on the cut surface: it slumps into earlier grooves (adds), and
    // where it runs onto an earlier lip the two ridges merge (cubic norm: ~max, not a
    // stacked horn); |grad| stays <= sum of the two slopes
    float up = max(h, 0.);
    lipH = max(lipH, 0.);
    float merged = up > 0. ? pow(up * up * up + lipH * lipH * lipH, 1. / 3.) : lipH;
    h = min(h, 0.) + merged - sag;

    r.h = h;
    r.d = (g.base - h) / sqrt(1. + L * L);
    r.depth = max(-h, 0.);
    float own = sat(-tool / max(.6 * depth, 1e-6));                 // this cut's floor/walls
    r.groove = max(g.groove * (1. - cut), cut * own);
    r.lip = max(g.lip * (1. - cut), s.lip > 0. ? sat(lipH / (s.lip * depth)) : 0.);
    r.along = cut > .5 ? k.along : g.along;
    return r;
}
