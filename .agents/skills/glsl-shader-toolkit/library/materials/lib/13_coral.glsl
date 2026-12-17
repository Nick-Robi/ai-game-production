// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-13-coral
// =============================================================================
// 13 · coralFork — staghorn coral (Acropora cervicornis): branching skeleton,
//      axial + radial corallites, living tissue, encrusting base
// =============================================================================
// Subject. A staghorn colony is a sparse tree of cylindrical branches 1-2 cm
// thick. Growth is apical: every branch ends in ONE larger axial corallite (a
// tube ~3.5 mm across with a ~1.2 mm calice, pale because it has few
// symbionts). New radial corallites bud off just below it, so the sides are
// covered by small tubular radial corallites (tubo-nariform: a tube ~1.8 mm
// across, tilted toward the tip, the proximal wall drawn out into a lip so the
// opening faces up/distally) packed in a rough spiral. They are crowded and
// small near the tip, full size along the branch and lower / worn toward the
// base. A lateral branch starts as a radial corallite that turns axial: it
// leaves its parent at 60-90 degrees and curves upward (phototropism). The
// colony grows from an encrusting base cemented on dead rubble; the base has
// no radial corallites. Real colonies keep their branches apart (they compete
// for light and do not fuse), so siblings and cousins never touch.
//
// Plan (top view, 3 stems; each lateral fans in its own sector, buds go outward):
//
//               bud ->  o
//                       |  lateral (sigma = +sector)
//        lateral  o---. |
//     (sigma = 0)      \|
//             stem 0 -> O ------> outward azimuth A0
//                      / \
//            stem 1   O   \--o lateral (sigma = -sector)
//                      \
//                       O  stem 2       stems at 360/N degrees, sector < 180/N
//
// Side view of one branch (its vertical plane):   tip, axial corallite
//                                                    _|_  calice + 6 septa
//                                  straight l2 ->   | |  taper over axialLength
//                   arc (radius rc, e0 -> e1)  ->  /  |   radial corallites on the
//   parent axis o----- straight l1 (exit) -------'       flanks, tilted to the tip
//
// Units and coordinates. The lib works in CENTIMETRES internally: q = p / scale
// * 10, i.e. `scale` = world units per 10 cm (the draft call coralFork(p, 1.1,
// .93) gives a 14 cm colony, 1.6 world units tall, inside the draft scene's
// own box). q.y is up; the substrate surface is at q.y ~ 0 (stems start 0.8 cm
// below it). Spec lengths are cm, angles degrees. Returned d is world units;
// axial / radius / age are cm, azimuth radians.
//
// Skeleton. Deterministic, hashed per branch id, no recursion:
//   level 0  `stems` stems (1..4) rooted on a circle of `rootRadius`, azimuth
//            360/N apart (+-11 % jitter), leaning `lean` (x .8..1.2) outward,
//            arc toward 86 deg elevation by `upturn`.
//   level 1  `laterals` (0..3) per stem at 30..75 % of its length (+-3 %),
//            azimuth sigma = slot * sMax (slots -1, 0, +1, permuted / mirrored
//            per stem), sMax = (.8 + .2 sector) * min(180/N, 80) deg; angle to
//            the parent tangent = `angle` +- `angleJitter` (clamped 50..95,
//            exact solve for the start elevation e0, outward solution);
//            straight exit of r_parent / sin(angle) + .5 cm, then a circular
//            arc (45 % of the length) turning toward 80 deg by `upturn`.
//   level 2  one bud per lateral at 62 % of it, outward in the lateral's own
//            plane (+-7 deg), same angle rule, length budLength * growth.
//            growth = 0: no buds, "primary forks only" as in the draft.
// Every branch is a planar curve straight - circular arc - straight, tangent
// continuous, in the vertical plane of its azimuth. The closest point is exact
// (2 segments + arc), so the branch frame (s = arc length, psi = azimuth
// around the axis, psi = 0 on the upper / inner side) has no seam along s.
// Radius (pipe model): r(s)^pipe = rTip^pipe (1 + taper (L - s)) + sum of the
// base r^pipe of the children forking above s (each smoothed over +-.8 rTip
// around its fork); pipe = 2 is da Vinci's rule, parent area = sum of child
// areas (default colony: tips .33, laterals .48, stem bases .8 cm radius).
// The last .15 + axialLength cm narrow to the axial corallite (axialRadius),
// whose calice (axialCalice, 3.5 x its radius deep, 6 septal ridges) is
// carved along the fixed tip tangent. Fork webs: smin(parent, child, web *
// rChild). The per-fragment skeleton (<= 28 branches + bounding spheres) is
// cached in globals and rebuilt only when growth / a skeleton field changes.
//
// Corallites. Lattice in branch coordinates: ring coordinate u = F(s), dF/ds =
// (1 + crowd ramp) / spacing (ramp 0 -> 1 over the last `immature` cm; F is
// inverted exactly), spacing = 1/sqrt(density); per ring an integer count n_k
// = round(2 pi r(s_k) / spacing_k), so the psi wrap is seamless; golden-ratio
// phase per ring (spiral rows); jitter per corallite. 3 rings x 3 cells are
// evaluated. Local frame per corallite: x = (u - u_c) spacing (toward the
// tip), y = rho * wrapped (psi - psi_c), z = rho - r(s). Each radial
// corallite is a round tube tilted `tilt` toward the tip, flared foot (+30 %),
// nariform lip cut (`lip`: distal wall lower, opening faces up), capped bore
// (radius .5 r) from .06 cm inside the branch to just past the mouth. Size
// (radius x .6..1, protrusion x size^1.5) grows over `immature` cm below a
// bare .15 + .2 axialLength cm under the tip; protrusion drops by `wear`
// between 4 and 10 cm from the tip. Relief belongs to the nearest branch only
// and fades (weight W) to 0 where the second-nearest branch is within .8 cm
// (the fork webs; the owner switch is continuous) and .3..1.6 cm above the
// substrate (no corallites on the encrusting base). The part of a child
// buried in its parent (s < exit) is pushed out of that ranking, so the
// parent keeps its corallites around a fork and only the crotch fades.
//
// Spec (CoralForkSpec), defaults and supported range:            default  range
//   stems         stems from the base (integer)                     3      1..4
//   laterals      laterals per stem (integer)                       2      0..3
//   angle         branching angle to the parent tangent, deg        70     55..90
//   angleJitter   +- per branch, deg                                8      0..15
//   sector        lateral fan: sMax = (.8 + .2 sector) min(180/N,80) .5     0..1
//   lean          stem lean from vertical at the base, deg          20     0..30
//   upturn        phototropic turn toward vertical                  .65    0..1
//   height        stem length, cm                                   15     8..16
//   lateralLength lateral length (lower ones longer), cm            5.6    2..6
//   budLength     bud length at growth 1, cm                        2.2    0..3
//   tipRadius     branch radius below the tip, cm                   .33    .25...6
//   taper         extra tip area per cm toward the base, 1/cm       .03    0...1
//   pipe          pipe-model exponent                               2      2..3
//   axialRadius   axial corallite outer radius, cm                  .2     .1..min(.3, tipRadius)
//   axialCalice   axial calice radius, cm (<= .5 axialRadius)       .08    0...15
//   axialLength   tip taper length, cm                              .9     .3..1.5
//   septa         septal ridge height, fraction of calice radius    .1     0...15
//   density       radial corallites per cm^2                        12     0..20
//   coralliteRadius radial tube outer radius, cm (<= .38 spacing)   .1     0...12
//   protrude      radial tube protrusion, cm                        .16    0...3
//   tilt          tube tilt toward the tip, deg                     40     0..60
//   lip           nariform lip (distal wall cut)                    .5     0..1
//   immature      tip zone of small crowded corallites, cm          2      .5..4
//   crowd         extra ring density at the tip                     .2     0...6
//   wear          protrusion lost toward the base                   .55    0..1
//   jitter        lattice jitter, fraction of a cell                .25    0...5
//   web           fork web radius, fraction of the child radius     .5     0..1
//   crustRadius   encrusting base radius, cm                        3.4    0..6
//   crustThick    encrusting base thickness, cm                     .3     0...6
//   rootRadius    circle the stems root on, cm                      1.05   .8..2
//   seed          colony seed                                       0      any
//   bleach        material: 0 living tissue .. 1 bleached skeleton  0      0..1
// `growth` (argument) 0..1: bud length / size; 0 = primary forks only.
// Clearance (coralForkClearance, tests/13_coral__clearance.glsl, 4 seeds x
// upturn {0, .5, 1} x angle 55..90 x sector 0..1 x laterals 1..3 x growth 0..1):
// unrelated branches keep a surface gap >= .42 cm for stems <= 3, >= .50 cm
// for 4 stems with <= 2 laterals; 4 stems x 3 laterals drops to .27 cm (no
// contact; the relief fade keeps their corallites apart). Default colony:
// >= 1.27 cm.
//
// Result (CoralFork): d (world), polyp (calice / opening mask: the draft's
// dark polyp dots), tip (pale growing-tip mask, last 1.8 cm) — the draft
// fields — plus branch id (16 i stem, + 1 + j lateral, + 5 + j bud), level
// 0/1/2, axial s (cm from the branch root), azimuth psi (rad), radius r(s)
// (cm), age (cm from the tip), corallite id (0..1, -1 none), rim / pit /
// septa masks (radial and axial corallites), relief weight W, body (0 branch,
// 1 encrusting base, 2 bare substrate; coralForkOn), tangent (growth
// direction of the nearest branch, unit, world).
//
// Entry points
//   CoralFork coralFork(vec3 p, float scale, float growth)          draft call
//   CoralFork coralFork(vec3 p, float scale, float growth, CoralForkSpec s)
//   CoralFork coralForkOn(vec3 p, float scale, float growth, CoralForkSpec s,
//                         float dSubstrate)   colony + encrusting base on a
//                         caller substrate (dSubstrate = its SDF, world units)
//   float coralForkOnDist(p, scale, growth, s, dSubstrate, bool relief)  the
//         same distance only; relief = false: skeleton without corallites, a
//         cheap shadow / AO proxy (>= the full field by <= the relief shell)
//   CoralForkLook coralForkLook(CoralFork c, CoralForkSpec s, vec3 qCm) tissue
//   float coralForkFuzz(vec3 n, vec3 v)   velvet factor of the polyp tissue
//   float coralForkGap(vec3 p, float scale, float growth, CoralForkSpec s)
//         surface gap (cm) from the nearest branch at p to the nearest branch
//         that is neither it, its parent nor its child (clearance diagnostic)
//   float coralForkClearance(float growth, CoralForkSpec s)  min such gap over
//         the colony (24 samples per branch; stem-stem pairs above 1.5 cm)
//
// Numerical bounds.
// - Branch distance rho - r(s): |dr/ds| <= ~.3 (tip taper) -> Lipschitz 1.05;
//   the closest-point frame is exact; the calice is a max() with a capped
//   cylinder whose septal ridges fade to 0 toward its axis (|grad| <= 1.1).
// - Culling never clips: each lateral slot carries a bounding sphere of the
//   lateral + its bud, each stem slot one of its whole subtree (chord
//   midpoint ball + arc sagitta + root radius). A subtree is skipped only if
//   its sphere distance exceeds both (current field + its smin radius) and
//   (nearest + .8 cm), so neither the field, the nearest branch nor the
//   relief fade change. The whole-colony early-out returns its lower bound
//   only beyond 8 cm, so AO / shadow probes never see it.
// - Corallites: the window is >= 1.5 cells from the point; cups outside it are
//   bounded by the local margin Lloc (window distance - jitter - reach, per
//   ring max'ed with its axial offset so it is continuous when the window
//   shifts), clamped to [Lmin, Lskip = 1.2 spacing]. Field = max(min(colony,
//   cups, max(z - shellTop, Lloc)), -bores); above shellTop + Lskip the relief
//   costs nothing. Bores are capped at the mouth (an open bore drilled the
//   tips and gave lipMax 2 in development).
// - Relief fade: cups scale with W(p); d(cup)/dW <= protrude + 1.3 r and |grad
//   W| <= 18 wa(1-wa)/.8 + 6 wb(1-wb)/1.3, so the cup field is divided by 1 +
//   that product (surface unchanged, band stays ~1-Lipschitz).
// Recommended STEP_SCALE .7 (lip99 ~ .8), default HIT_EPS; NORMAL_EPS
// ~ .0004 world at scale 1.
//
// Changes from the draft. API: coralFork(p, scale, growth) kept (fields d /
// polyp / tip, same meaning, revised look); added CoralForkSpec +
// coralForkSpec(), the spec overload, coralForkOn / coralForkOnDist,
// coralForkLook, coralForkFuzz, coralForkGap, coralForkClearance and 13
// result fields. Behaviour: the 7 hand-placed smooth-min capsules (some nearly
// touching, arbitrary radii, a .84 fudge factor) and world-space hashed pores
// are replaced by a hashed 3-level planar-curve skeleton with pipe-model radii,
// separated azimuth fans and phototropic arcs, an axial corallite with calice
// and septa on every tip, radial tube corallites built on the branch surface,
// webs that fade the relief, and an encrusting base on the caller's substrate.
//
// Known limitations. Branches are planar (no twist out of their vertical
// plane) and are not further subdivided beyond level 2; stems fuse inside the
// encrusting base by design; non-intersection holds by construction and is
// verified by a sampled sweep (4 seeds), not proven for every seed; corallite
// x uses the local ring spacing (few % stretch on bends); radial-corallite
// septa and the polyp "fuzz" are material-only; polyps are retracted (no
// tentacles); the coenosteum between corallites is smooth (no spinules).
// =============================================================================

const float CORALFORK_WEBW = .8;   // relief fade width (cm) toward the second-nearest branch

const float CORALFORK_DEG = .01745329252;

struct CoralForkSpec {
    float stems, laterals, angle, angleJitter, sector, lean, upturn;
    float height, lateralLength, budLength;
    float tipRadius, taper, pipe;
    float axialRadius, axialCalice, axialLength, septa;
    float density, coralliteRadius, protrude, tilt, lip, immature, crowd, wear, jitter;
    float web, crustRadius, crustThick, rootRadius, seed, bleach;
};

CoralForkSpec coralForkSpec() {
    return CoralForkSpec(3., 2., 70., 8., .5, 20., .65,
                         15., 5.6, 2.2,
                         .33, .03, 2.,
                         .2, .08, .9, .1,
                         12., .1, .16, 40., .5, 2., .2, .55, .25,
                         .5, 3.4, .3, 1.05, 0., 0.);
}

struct CoralFork {
    float d, polyp, tip;
    float branch, level, axial, azimuth, radius, age;
    float corallite, rim, pit, septa, relief, body;
    vec3 tangent;
};

struct CoralForkLook { vec3 albedo; float rough; float fuzz; };

// One branch: planar curve straight(l1) - arc(rc, e0 -> e1) - straight(l2) in the
// vertical plane through o with horizontal direction h.
struct CoralForkBr {
    vec3 o; vec2 h;
    float e0, e1, l1, rc, l2, L;
    float rt, id, level, k;  // k: smin radius of the web to its parent
    vec3 fs, fa;            // fork positions (s) and child base areas r^pipe; fs = -1e3 none
    vec4 cs;                // cos e0, sin e0, cos e1, sin e1
};

struct CoralForkLoc { float rho, s, ang, psi; vec3 t; };

float coralFork_hash(float id, float k, float seed) { return hash11(id * 7.137 + k * 1.913 + seed * 13.37 + .1234); }

CoralForkBr coralFork_make(vec3 o, vec2 h, float e0, float e1, float L, float l1, float arcFrac, float rt, float id, float level) {
    CoralForkBr b;
    b.o = o; b.h = h; b.L = max(L, 1e-3); b.rt = rt; b.id = id; b.level = level;
    b.l1 = min(l1, b.L);
    float arc = min(arcFrac * b.L, b.L - b.l1), de = e1 - e0;
    b.e0 = e0;
    if (de < .02 || arc < 1e-3) { b.e1 = e0; b.rc = 0.; b.l2 = b.L - b.l1; }
    else { b.e1 = e1; b.rc = arc / de; b.l2 = b.L - b.l1 - arc; }
    b.fs = vec3(-1e3); b.fa = vec3(0.); b.k = 0.;
    b.cs = vec4(cos(b.e0), sin(b.e0), cos(b.e1), sin(b.e1));
    return b;
}

float coralFork_arc(CoralForkBr b) { return b.rc * (b.e1 - b.e0); }
// Arc length where a child leaves its parent's surface (its straight exit minus the clear-out).
float coralFork_exit(CoralForkBr b) { return b.level == 0. ? 0. : max(b.l1 - (b.level == 1. ? .5 : .3), 0.); }

// Centreline point at arc length s and its tangent elevation.
vec3 coralFork_at(CoralForkBr b, float s, out float ang) {
    vec2 d0 = b.cs.xy, A = b.l1 * d0, q;
    float arc = coralFork_arc(b);
    s = clamp(s, 0., b.L);
    if (s <= b.l1) { q = s * d0; ang = b.e0; }
    else {
        vec2 C = A + b.rc * vec2(-d0.y, d0.x);
        if (s <= b.l1 + arc && b.rc > 0.) { ang = b.e0 + (s - b.l1) / b.rc; q = C + b.rc * vec2(sin(ang), -cos(ang)); }
        else {
            vec2 B = b.rc > 0. ? C + b.rc * vec2(b.cs.w, -b.cs.z) : A;
            ang = b.e1; q = B + (s - b.l1 - arc) * b.cs.zw;
        }
    }
    return b.o + vec3(b.h.x * q.x, q.y, b.h.y * q.x);
}

// Exact closest point on the centreline -> distance to axis, arc length, frame.
CoralForkLoc coralFork_locate(CoralForkBr b, vec3 q) {
    vec3 v = q - b.o;
    vec2 q2 = vec2(dot(v.xz, b.h), v.y);
    float w = dot(v.xz, vec2(-b.h.y, b.h.x));
    vec2 d0 = b.cs.xy, d1 = b.cs.zw;
    float arc = coralFork_arc(b);
    float t = clamp(dot(q2, d0), 0., b.l1);
    vec2 bc = t * d0, A = b.l1 * d0, B = A;
    float bd = dot(q2 - bc, q2 - bc), bs = t, ba = b.e0;
    vec2 T2 = d0;
    if (b.rc > 0.) {
        vec2 C = A + b.rc * vec2(-d0.y, d0.x);
        B = C + b.rc * vec2(d1.y, -d1.x);
        vec2 m = q2 - C;
        if (dot(m, d0) > 0. && dot(m, d1) < 0.) {
            float lm = length(m);
            float dr = lm - b.rc;
            float dd = dr * dr;
            if (dd < bd) {
                float ph = atan(m.x, -m.y);
                vec2 mn = m / max(lm, 1e-6);
                bd = dd; bc = C + b.rc * mn; bs = b.l1 + b.rc * (ph - b.e0); ba = ph; T2 = vec2(-mn.y, mn.x);
            }
        }
    }
    t = clamp(dot(q2 - B, d1), 0., b.l2);
    vec2 c = B + t * d1;
    float dd = dot(q2 - c, q2 - c);
    if (dd < bd) { bd = dd; bc = c; bs = b.l1 + arc + t; ba = b.e1; T2 = d1; }
    vec2 o2 = q2 - bc;
    CoralForkLoc l;
    l.rho = sqrt(bd + w * w); l.s = bs; l.ang = ba;
    float nn = dot(o2, vec2(-T2.y, T2.x));
    l.psi = abs(nn) + abs(w) > 1e-7 ? atan(w, nn) : 0.;
    l.t = vec3(b.h.x * T2.x, T2.y, b.h.y * T2.x);
    return l;
}

// Distance-only closest point on the centreline (skips psi atan and tangent until the winning branch).
vec2 coralFork_locateDS(CoralForkBr b, vec3 q) {
    vec3 v = q - b.o;
    vec2 q2 = vec2(dot(v.xz, b.h), v.y);
    float w = dot(v.xz, vec2(-b.h.y, b.h.x));
    vec2 d0 = b.cs.xy, d1 = b.cs.zw;
    float arc = coralFork_arc(b);
    float t = clamp(dot(q2, d0), 0., b.l1);
    vec2 A = b.l1 * d0, B = A;
    vec2 dq = q2 - t * d0;
    float bd = dot(dq, dq), bs = t;
    if (b.rc > 0.) {
        vec2 C = A + b.rc * vec2(-d0.y, d0.x);
        B = C + b.rc * vec2(d1.y, -d1.x);
        vec2 m = q2 - C;
        if (dot(m, d0) > 0. && dot(m, d1) < 0.) {
            float lm = length(m);
            float dr = lm - b.rc;
            float dd = dr * dr;
            if (dd < bd) { bd = dd; bs = b.l1 + b.rc * (atan(m.x, -m.y) - b.e0); }
        }
    }
    t = clamp(dot(q2 - B, d1), 0., b.l2);
    dq = q2 - (B + t * d1);
    float dd = dot(dq, dq);
    if (dd < bd) { bd = dd; bs = b.l1 + arc + t; }
    return vec2(sqrt(bd + w * w), bs);
}

// Pipe-model radius at arc length s (cm), including the tip taper.
float coralFork_radius(CoralForkBr b, float s, CoralForkSpec sp) {
    float s0 = clamp(s, 0., b.L), pe = max(sp.pipe, 1.);
    float a = (pe == 2. ? b.rt * b.rt : pow(b.rt, pe)) * (1. + max(sp.taper, 0.) * (b.L - s0));
    float wd = .8 * b.rt;
    a += b.fa.x * fallstep(b.fs.x - wd, b.fs.x + wd, s0)
       + b.fa.y * fallstep(b.fs.y - wd, b.fs.y + wd, s0)
       + b.fa.z * fallstep(b.fs.z - wd, b.fs.z + wd, s0);
    float r = pe == 2. ? sqrt(a) : pow(a, 1. / pe);
    float ax = min(sp.axialRadius, b.rt);
    float f = sat((b.L - s0 - .15) / max(sp.axialLength, .05));
    return mix(ax, r, f * f * (3. - 2. * f));
}

// Start elevation of a child at azimuth offset sigma making angle theta with a parent
// tangent of elevation ep (lower, i.e. outward, solution).
float coralFork_childElev(float ep, float sigma, float theta) {
    float A = cos(ep) * cos(sigma), B = sin(ep);
    float R = max(sqrt(A * A + B * B), 1e-4);
    return atan(B, A) - acos(clamp(cos(theta) / R, -1., 1.));
}

int coralFork_nStems(CoralForkSpec s) { return int(clamp(floor(s.stems + .5), 1., 4.)); }
int coralFork_nLat(CoralForkSpec s) { return int(clamp(floor(s.laterals + .5), 0., 3.)); }

float coralFork_latFrac(float j, float nL, float id, CoralForkSpec s) {
    return .3 + .45 * (j + .5 + .2 * (coralFork_hash(id, 3., s.seed) - .5)) / max(nL, 1.);
}
float coralFork_latLen(float u, float id, CoralForkSpec s) {
    return s.lateralLength * (1.1 - .35 * (u - .3) / .45) * (.9 + .2 * coralFork_hash(id, 4., s.seed));
}
float coralFork_budLen(float id, float growth, CoralForkSpec s) {
    return max(s.budLength, 0.) * sat(growth) * (.85 + .3 * coralFork_hash(id, 5., s.seed));
}
float coralFork_budTip(float growth, CoralForkSpec s) {
    return mix(min(s.axialRadius, s.tipRadius) * 1.05, s.tipRadius, smoothstep(0., .4, growth));
}
// Base area of a lateral (with its bud) for the pipe model.
float coralFork_latArea(float L1, float L2, float growth, CoralForkSpec s) {
    float pe = max(s.pipe, 1.), tp = max(s.taper, 0.);
    float a = pow(s.tipRadius, pe) * (1. + tp * L1);
    if (L2 > 1e-3) a += pow(coralFork_budTip(growth, s), pe) * (1. + tp * L2);
    return a;
}

float coralFork_stemAz(int i, int n, CoralForkSpec s) {
    float fi = float(i);
    return TAU * (fi + .22 * (coralFork_hash(fi * 16., 1., s.seed) - .5)) / float(n) + TAU * hash11(s.seed * .731 + .29);
}

CoralForkBr coralFork_stem(int i, int n, float growth, CoralForkSpec s) {
    float fi = float(i), id = fi * 16.;
    float A = coralFork_stemAz(i, n, s);
    vec2 h = vec2(cos(A), sin(A));
    float rr = n == 1 ? 0. : s.rootRadius;
    vec3 o = vec3(h.x * rr, -.8, h.y * rr);
    float e0 = .5 * PI - s.lean * CORALFORK_DEG * (.8 + .4 * coralFork_hash(id, 2., s.seed));
    float e1 = mix(e0, 86. * CORALFORK_DEG, sat(s.upturn));
    float L = s.height * (.9 + .2 * coralFork_hash(id, 6., s.seed));
    CoralForkBr b = coralFork_make(o, h, e0, e1, L, .2 * L, .35, s.tipRadius, id, 0.);
    int nL = coralFork_nLat(s);
    float fnL = float(nL);
    for (int j = 0; j < 3; j++) {
        if (j >= nL) break;
        float lid = id + 1. + float(j);
        float u = coralFork_latFrac(float(j), fnL, lid, s);
        float L1 = coralFork_latLen(u, lid, s), L2 = coralFork_budLen(lid + 4., growth, s);
        float a = coralFork_latArea(L1, L2, growth, s);
        if (j == 0) { b.fs.x = u * L; b.fa.x = a; }
        else if (j == 1) { b.fs.y = u * L; b.fa.y = a; }
        else { b.fs.z = u * L; b.fa.z = a; }
    }
    return b;
}

// Azimuth offset of lateral j from its stem's plane: slots {-1, 0, +1} * sectorMax, permuted per stem.
float coralFork_latSigma(CoralForkBr st, int j, int n, CoralForkSpec s) {
    float slot = mod(float(j) + floor(3. * coralFork_hash(st.id, 7., s.seed)), 3.) - 1.;
    if (coralFork_hash(st.id, 8., s.seed) < .5) slot = -slot;
    // fan half-width: .8..1 of the stem's share of the circle (capped at 80 deg); below .8 the
    // clearance sweep finds siblings stacked into each other, so `sector` only spans the safe band
    float smax = (.8 + .2 * sat(s.sector)) * min(PI / float(n), 80. * CORALFORK_DEG);
    return slot * smax + .15 * smax * (coralFork_hash(st.id + 1. + float(j), 9., s.seed) - .5);
}

// Branching angle of child `id` (clamped to the supported 50..95 deg, jitter <= 15 deg).
float coralFork_theta(float id, float k, CoralForkSpec s) {
    return clamp(s.angle + clamp(s.angleJitter, 0., 15.) * (2. * coralFork_hash(id, k, s.seed) - 1.), 50., 95.) * CORALFORK_DEG;
}

// Lateral j rooted at stem point `root` (stem tangent elevation ep), azimuth A.
CoralForkBr coralFork_lateralAt(CoralForkBr st, int j, float u, vec3 root, float ep, float sg, float A, float growth, CoralForkSpec s) {
    float lid = st.id + 1. + float(j);
    float th = coralFork_theta(lid, 10., s);
    float e0 = coralFork_childElev(ep, sg, th);
    float e1 = mix(e0, 80. * CORALFORK_DEG, sat(s.upturn));
    float L1 = coralFork_latLen(u, lid, s);
    float rp = coralFork_radius(st, u * st.L, s);
    CoralForkBr b = coralFork_make(root, vec2(cos(A), sin(A)), e0, e1, L1, rp / max(sin(th), .5) + .5, .45, s.tipRadius, lid, 1.);
    float L2 = coralFork_budLen(lid + 4., growth, s);
    if (L2 > 1e-3) { b.fs.x = .62 * L1; b.fa.x = pow(coralFork_budTip(growth, s), max(s.pipe, 1.)) * (1. + max(s.taper, 0.) * L2); }
    return b;
}

CoralForkBr coralFork_lateral(CoralForkBr st, int j, int n, float growth, CoralForkSpec s) {
    float u = coralFork_latFrac(float(j), float(coralFork_nLat(s)), st.id + 1. + float(j), s), ep;
    vec3 root = coralFork_at(st, u * st.L, ep);
    float sg = coralFork_latSigma(st, j, n, s);
    return coralFork_lateralAt(st, j, u, root, ep, sg, atan(st.h.y, st.h.x) + sg, growth, s);
}

CoralForkBr coralFork_bud(CoralForkBr lat, float growth, CoralForkSpec s) {
    float bid = lat.id + 4.;
    float L2 = coralFork_budLen(bid, growth, s);
    float sf = .62 * lat.L, ep;
    vec3 root = coralFork_at(lat, sf, ep);
    float sg = .25 * (coralFork_hash(bid, 11., s.seed) - .5);
    float A = atan(lat.h.y, lat.h.x) + sg;
    float th = coralFork_theta(bid, 12., s);
    float e0 = coralFork_childElev(ep, sg, th);
    float e1 = mix(e0, 78. * CORALFORK_DEG, sat(s.upturn));
    float rp = coralFork_radius(lat, sf, s);
    return coralFork_make(root, vec2(cos(A), sin(A)), e0, e1, L2, rp / max(sin(th), .5) + .3, .45, coralFork_budTip(growth, s), bid, 2.);
}

// Raw branch surface distance (cm) with the axial calice carved into the tip.
float coralFork_branchDistDS(CoralForkBr b, vec3 q, CoralForkSpec s, out float sOut) {
    vec2 ds = coralFork_locateDS(b, q);
    sOut = ds.y;
    float d = ds.x - coralFork_radius(b, ds.y, s);
    if (ds.y > b.L - 1.5 && s.axialCalice > 0.) {
        // calice bore along the fixed tip tangent (6 primary septa as ridges on its wall)
        float ang;
        vec3 v = q - coralFork_at(b, b.L, ang);
        vec3 tT = vec3(b.h.x * b.cs.z, b.cs.w, b.h.y * b.cs.z), bn = vec3(-b.h.y, 0., b.h.x);
        float al = dot(v, tT);
        vec3 pp = v - tT * al;
        float rr = length(pp);
        float rcal = min(s.axialCalice, .5 * min(s.axialRadius, b.rt));
        float sep = max(s.septa, 0.) * rcal * smoothstep(.4 * rcal, rcal, rr)
                  * (.5 + .5 * cos(6. * atan(dot(pp, cross(tT, bn)), dot(pp, bn))));
        float bore = max(rr - rcal + sep, -al - 3.5 * rcal);
        d = smax(d, -bore, .25 * rcal);
    }
    return d;
}
float coralFork_branchDist(CoralForkBr b, vec3 q, CoralForkSpec s, out CoralForkLoc l) {
    l = coralFork_locate(b, q);
    float d = l.rho - coralFork_radius(b, l.s, s);
    if (l.s > b.L - 1.5 && s.axialCalice > 0.) {
        float ang;
        vec3 v = q - coralFork_at(b, b.L, ang);
        vec3 tT = vec3(b.h.x * b.cs.z, b.cs.w, b.h.y * b.cs.z), bn = vec3(-b.h.y, 0., b.h.x);
        float al = dot(v, tT);
        vec3 pp = v - tT * al;
        float rr = length(pp);
        float rcal = min(s.axialCalice, .5 * min(s.axialRadius, b.rt));
        float sep = max(s.septa, 0.) * rcal * smoothstep(.4 * rcal, rcal, rr)
                  * (.5 + .5 * cos(6. * atan(dot(pp, cross(tT, bn)), dot(pp, bn))));
        float bore = max(rr - rcal + sep, -al - 3.5 * rcal);
        d = smax(d, -bore, .25 * rcal);
    }
    return d;
}

float coralFork_lmax1(CoralForkSpec s) { return s.lateralLength * 1.1 * 1.1; }
float coralFork_rmax(CoralForkSpec s) {
    float pe = max(s.pipe, 1.), fac = (4. + s.taper * 40.) * 1.6;
    return pe == 2. ? s.tipRadius * sqrt(fac) : s.tipRadius * pow(fac, 1. / pe);
}

// --------------------------------------------------------------- corallite lattice
float coralFork_spacing(CoralForkSpec s) { return 1. / sqrt(max(s.density, 1e-3)); }
// ring coordinate u = F(s) and its inverse; dF/ds = (1 + crowd*ramp)/sp, ramp over [L - Z, L]
float coralFork_F(float s, float L, CoralForkSpec sp) {
    float Z = max(sp.immature, .1), z0 = L - Z, c = max(sp.crowd, 0.), sp0 = coralFork_spacing(sp);
    float x = max(s - z0, 0.);
    float e = x <= Z ? x * x / (2. * Z) : Z * .5 + (x - Z);
    return (s + c * e) / sp0;
}
float coralFork_dF(float s, float L, CoralForkSpec sp) {
    float Z = max(sp.immature, .1);
    return (1. + max(sp.crowd, 0.) * sat((s - L + Z) / Z)) / coralFork_spacing(sp);
}
float coralFork_Finv(float f, float L, CoralForkSpec sp) {
    float Z = max(sp.immature, .1), z0 = L - Z, c = max(sp.crowd, 0.), y = f * coralFork_spacing(sp);
    if (y <= z0 || c < 1e-4) return y;
    float k = c / Z;   // k/2 x^2 + x + z0 - y = 0
    float x = (-1. + sqrt(1. + 2. * k * (y - z0))) / k;
    if (x <= Z) return z0 + x;
    return (y + c * (z0 + .5 * Z)) / (1. + c);   // linear continuation beyond L
}

struct CoralForkCup { float d, bore, rim, pit, septa, id, rcRef; };

// One tubo-nariform corallite in its local frame (x toward the tip, z outward from
// the branch surface, footprint centred at the origin).
// a = tube axis (normalised (tana, 0, 1)), nc = lip-cut normal, lipc = lip-cut depth factor.
void coralFork_cup(vec3 lp, float rc, float H, float tana, vec3 a, vec3 nc, float lipc, float id, bool masks, inout CoralForkCup c) {
    if (rc <= 1e-5) return;
    float len = H / a.z;
    vec3 Bs = vec3(-.5 * H * tana, 0., 0.), E = Bs + a * len, B = Bs - a * rc;
    vec3 v = lp - B;
    float va = dot(v, a);
    float t = clamp(va, 0., len + rc);
    float rad = rc * (1. + .3 * fallstep(0., 1.2 * rc, t - rc));     // flared foot
    float d = length(v - a * t) - rad;
    // nariform: the distal wall is cut lower than the proximal lip
    d = smax(d, dot(lp - (E - a * lipc * rc), nc), .35 * rc);
    vec3 w = lp - E;
    float al = va - (len + rc);
    float rr = sqrt(max(dot(w, w) - al * al, 0.)), rb = .5 * rc;
    // bore: from .06 cm below the branch surface to just past the mouth (capped, so it never
    // drills through anything farther along the tube axis)
    c.bore = min(c.bore, max(rr - rb, max(-al - len - .06, al - rc)));
    if (d < c.d) {
        c.d = d; c.id = id;
        if (masks) {
            float top = sat((va - rc) / max(len + rc, 1e-4));
            c.rim = smoothstep(.45, .95, top) * smoothstep(rb * .9, rb * 1.4, rr);
            c.pit = fallstep(rb * .9, rb * 1.25, rr) * smoothstep(-.4 * len - .05, .2 * rc, -al);
            // the strength of the pit tracks the size of the cup (tiny cups in webs: no dark dot)
            c.pit *= smoothstep(.25, .7, rc / max(c.rcRef, 1e-4));
            vec3 perp = w - a * al;
            vec3 ex = vec3(a.z, 0., -a.x);   // in the x-z plane, normal to the axis
            float ang = atan(perp.y, dot(perp, ex));
            c.septa = c.pit * smoothstep(.55, .95, abs(cos(6. * ang))) * smoothstep(.4 * rb, rb, rr);
        }
    }
}

// --------------------------------------------------------------- core (cm)
// Bounding sphere (centre, radius) of a branch: its planar centreline lies in the ball around
// the chord midpoint through o, A, B, tip, widened by the arc sagitta and the root radius.
vec4 coralFork_sphere(CoralForkBr b, CoralForkSpec s) {
    float ang, arc = coralFork_arc(b);
    vec3 A = coralFork_at(b, b.l1, ang), B = coralFork_at(b, b.l1 + arc, ang), T = coralFork_at(b, b.L, ang);
    vec3 c = .5 * (b.o + T);
    float R = max(max(length(b.o - c), length(T - c)), max(length(A - c), length(B - c)));
    return vec4(c, R + b.rc * (1. - cos(.5 * (b.e1 - b.e0))) + coralFork_radius(b, 0., s) + .01);
}
vec4 coralFork_union(vec4 a, vec4 b) {
    float d = length(b.xyz - a.xyz);
    if (d + b.w <= a.w) return a;
    if (d + a.w <= b.w) return b;
    float R = .5 * (d + a.w + b.w);
    return vec4(a.xyz + (b.xyz - a.xyz) * ((R - a.w) / max(d, 1e-6)), R);
}

// Per-fragment skeleton cache: the colony (<= 4 stems x [stem, 3 laterals, 3 buds]) is built on
// the first call and rebuilt only when growth or a skeleton spec field changes. Slot i*7 + k:
// k = 0 stem, 1..3 laterals, 4..6 buds; L < 0 marks an empty slot. Spheres: stem slot = whole
// stem subtree, lateral slot = lateral + its bud, bud slot = bud.
CoralForkBr coralFork_cB[28];
vec4 coralFork_cS[28];
float coralFork_cKey[19];
bool coralFork_cOK = false;

bool coralFork_cacheHit(float growth, CoralForkSpec s) {
    if (coralFork_cOK
        && growth == coralFork_cKey[0] && s.stems == coralFork_cKey[1] && s.laterals == coralFork_cKey[2]
        && s.angle == coralFork_cKey[3] && s.angleJitter == coralFork_cKey[4] && s.sector == coralFork_cKey[5]
        && s.lean == coralFork_cKey[6] && s.upturn == coralFork_cKey[7] && s.height == coralFork_cKey[8]
        && s.lateralLength == coralFork_cKey[9] && s.budLength == coralFork_cKey[10] && s.tipRadius == coralFork_cKey[11]
        && s.taper == coralFork_cKey[12] && s.pipe == coralFork_cKey[13] && s.axialRadius == coralFork_cKey[14]
        && s.axialLength == coralFork_cKey[15] && s.rootRadius == coralFork_cKey[16] && s.seed == coralFork_cKey[17]
        && s.web == coralFork_cKey[18]) return true;
    coralFork_cKey[0] = growth; coralFork_cKey[1] = s.stems; coralFork_cKey[2] = s.laterals;
    coralFork_cKey[3] = s.angle; coralFork_cKey[4] = s.angleJitter; coralFork_cKey[5] = s.sector;
    coralFork_cKey[6] = s.lean; coralFork_cKey[7] = s.upturn; coralFork_cKey[8] = s.height;
    coralFork_cKey[9] = s.lateralLength; coralFork_cKey[10] = s.budLength; coralFork_cKey[11] = s.tipRadius;
    coralFork_cKey[12] = s.taper; coralFork_cKey[13] = s.pipe; coralFork_cKey[14] = s.axialRadius;
    coralFork_cKey[15] = s.axialLength; coralFork_cKey[16] = s.rootRadius; coralFork_cKey[17] = s.seed;
    coralFork_cKey[18] = s.web;
    coralFork_cOK = true;
    return false;
}

void coralFork_build(float growth, CoralForkSpec s) {
    int n = coralFork_nStems(s), nL = coralFork_nLat(s);
    for (int i = 0; i < 28; i++) coralFork_cB[i].L = -1.;
    for (int i = 0; i < 4; i++) {
        if (i >= n) break;
        CoralForkBr st = coralFork_stem(i, n, growth, s);
        vec4 sub = coralFork_sphere(st, s);
        for (int j = 0; j < 3; j++) {
            if (j >= nL) break;
            CoralForkBr lat = coralFork_lateral(st, j, n, growth, s);
            lat.k = max(s.web, 1e-3) * coralFork_radius(lat, 0., s);
            vec4 ls = coralFork_sphere(lat, s);
            if (coralFork_budLen(lat.id + 4., growth, s) > 1e-3) {
                CoralForkBr bd = coralFork_bud(lat, growth, s);
                bd.k = max(s.web, 1e-3) * coralFork_radius(bd, 0., s) * 1.2;
                vec4 bs = coralFork_sphere(bd, s);
                coralFork_cB[i * 7 + 4 + j] = bd; coralFork_cS[i * 7 + 4 + j] = bs;
                ls = coralFork_union(ls, bs);
            }
            coralFork_cB[i * 7 + 1 + j] = lat; coralFork_cS[i * 7 + 1 + j] = ls;
            sub = coralFork_union(sub, ls);
        }
        coralFork_cB[i * 7] = st; coralFork_cS[i * 7] = sub;
    }
}

struct CoralForkHit { float d, d1, d2; int nb; };

// Combined colony distance (cm, before relief), nearest / second-nearest raw branch distance.
// A subtree is skipped only when its sphere bound exceeds both (current field + smin radius)
// and (nearest + webWidth), so culling changes neither the field nor the relief fade.
CoralForkHit coralFork_skeleton(vec3 q, float growth, CoralForkSpec s) {
    CoralForkHit h;
    h.d = 1e9; h.d1 = 1e9; h.d2 = 1e9; h.nb = -1;
    int n = coralFork_nStems(s), nL = coralFork_nLat(s);
    float webW = CORALFORK_WEBW;
    float lm1 = coralFork_lmax1(s), lm2 = max(s.budLength, 0.) * 1.15 * sat(growth), rmx = coralFork_rmax(s);
    // whole colony: a stem (lean <= 30 deg) lies within .62 L of its root + L/2 up; laterals
    // and buds within lm1 + lm2 of the stem. The early-out returns this lower bound only beyond
    // 8 cm: callers' AO / soft-shadow probes nearer than that see exact distances (a bound there
    // printed concentric rings into the ground AO of the draft scene).
    float Lst = s.height * 1.1;
    float lbAll = length(q - vec3(0., .5 * Lst - .8, 0.)) - (.65 * Lst + s.rootRadius + lm1 + lm2 + rmx);
    if (lbAll > 8.) { h.d = lbAll; return h; }
    if (!coralFork_cacheHit(growth, s)) coralFork_build(growth, s);
    float ls;
    for (int i = 0; i < 4; i++) {
        if (i >= n) break;
        int i0 = i * 7;
        vec4 sp0 = coralFork_cS[i0];
        vec3 dv0 = q - sp0.xyz;
        float thr0 = max(h.d, h.d1 + webW) + sp0.w;
        if (thr0 > 0. && dot(dv0, dv0) > thr0 * thr0) continue;
        float dS = coralFork_branchDistDS(coralFork_cB[i0], q, s, ls);
        if (dS < h.d1) { h.d2 = h.d1; h.d1 = dS; h.nb = i0; } else h.d2 = min(h.d2, dS);
        float dT = dS;
        for (int j = 0; j < 3; j++) {
            if (j >= nL) break;
            int il = i0 + 1 + j, ib = i0 + 4 + j;
            float kl = coralFork_cB[il].k;
            vec4 spl = coralFork_cS[il];
            vec3 dvl = q - spl.xyz;
            float thrl = max(dT + kl, h.d1 + webW) + spl.w;
            if (thrl > 0. && dot(dvl, dvl) > thrl * thrl) continue;
            float dL = coralFork_branchDistDS(coralFork_cB[il], q, s, ls);
            // ranking distance: the part of a child buried in its parent (s < exit) is pushed
            // away, so the parent keeps its relief around the fork and only the crotch fades
            float rL = dL + max(coralFork_exit(coralFork_cB[il]) - ls, 0.);
            if (rL < h.d1) { h.d2 = h.d1; h.d1 = rL; h.nb = il; } else h.d2 = min(h.d2, rL);
            if (coralFork_cB[ib].L > 0.) {
                float kb = coralFork_cB[ib].k;
                vec4 spb = coralFork_cS[ib];
                vec3 dvb = q - spb.xyz;
                float thrb = max(dL + kb, h.d1 + webW) + spb.w;
                if (thrb <= 0. || dot(dvb, dvb) < thrb * thrb) {
                    float dB = coralFork_branchDistDS(coralFork_cB[ib], q, s, ls);
                    float rB = dB + max(coralFork_exit(coralFork_cB[ib]) - ls, 0.);
                    if (rB < h.d1) { h.d2 = h.d1; h.d1 = rB; h.nb = ib; } else h.d2 = min(h.d2, rB);
                    dL = smin(dL, dB, kb);
                }
            }
            dT = smin(dT, dL, kl);
        }
        h.d = min(h.d, dT);
    }
    return h;
}

// mode 0: distance only, 1: distance + masks, 2: skeleton only (no corallite relief; a
// cheap proxy for shadow / AO fields, >= the full field by at most the relief shell).
// dcr: encrusting-base distance (cm, 1e9 = none); joined to the skeleton BEFORE the relief so
// the .9 cm fillet only sees true branch distances (the relief shell bound would bulge it).
CoralFork coralFork_core(vec3 q, float growth, CoralForkSpec s, float hSub, int mode, float dcr) {
    CoralForkHit h = coralFork_skeleton(q, growth, s);
    CoralFork r;
    r.d = dcr < 1e8 ? smin(dcr, h.d, .9) : h.d;
    r.polyp = 0.; r.rim = 0.; r.pit = 0.; r.septa = 0.; r.corallite = -1.; r.body = 0.;
    r.branch = -1.; r.level = 0.; r.axial = 0.; r.azimuth = 0.; r.radius = 0.; r.age = 1e3; r.tip = 0.; r.relief = 0.;
    r.tangent = vec3(0., 1., 0.);
    if (dcr < h.d) r.body = 1.;   // encrusting base / substrate side of the fillet (caller refines)
    if (h.d1 > 1e8 || mode == 2) return r;
    CoralForkBr b = coralFork_cB[h.nb];
    CoralForkLoc l = coralFork_locate(b, q);
    r.branch = b.id; r.level = b.level; r.axial = l.s; r.azimuth = l.psi;
    r.radius = coralFork_radius(b, l.s, s); r.age = b.L - l.s; r.tangent = l.t;
    r.tip = fallstep(0., 1.8, r.age);
    float wa = sat((h.d2 - h.d1) / CORALFORK_WEBW), wb = sat((hSub - .3) / 1.3);
    float W = wa * wa * (3. - 2. * wa) * wb * wb * (3. - 2. * wb);
    r.relief = W;
    // axial calice masks (the geometry is carved in coralFork_branchDist)
    if (mode == 1 && r.body < .5 && r.age < 1.2 && s.axialCalice > 0.) {
        float ang;
        vec3 v = q - coralFork_at(b, b.L, ang);
        vec3 tT = vec3(b.h.x * b.cs.z, b.cs.w, b.h.y * b.cs.z), bn = vec3(-b.h.y, 0., b.h.x);
        vec3 pp = v - tT * dot(v, tT);
        float rr = length(pp);
        float rcal = min(s.axialCalice, .5 * min(s.axialRadius, b.rt));
        float ra = min(s.axialRadius, b.rt);
        float pit = fallstep(.9 * rcal, 1.3 * rcal, rr) * fallstep(.5, 1.2, r.age);
        r.pit = pit;
        r.rim = smoothstep(1.1 * rcal, 1.6 * rcal, rr) * fallstep(.85 * ra, 1.1 * ra, rr) * fallstep(.3, .6, r.age);
        float sa = atan(dot(pp, cross(tT, bn)), dot(pp, bn));
        r.septa = pit * smoothstep(.6, .95, .5 + .5 * cos(6. * sa)) * smoothstep(.4 * rcal, rcal, rr);
        r.polyp = pit;
    }
    if (mode == 2 || s.density <= 0. || s.coralliteRadius <= 0.) return r;
    float sp0 = coralFork_spacing(s), spmin = sp0 / (1. + max(s.crowd, 0.));
    float jit = clamp(s.jitter, 0., .5);
    // tube size limited so tubes outside the 3 x 3 window can never reach the point (keeps Lloc
    // > 0 at the top of every range: density 20, jitter .5, crowd .6, tilt 60, protrude .3)
    float win = (1.5 - .5 * jit) * spmin * .85;
    float rcB = min(min(s.coralliteRadius, .38 * sp0), .857 * win / (1.3 * 1.15 * 1.12));
    float rcm = rcB * 1.15 * 1.12;
    float tana = tan(clamp(s.tilt, 0., 60.) * CORALFORK_DEG);
    float prB = min(max(s.protrude, 0.), 2. * max(win - 1.3 * rcm, 0.) / max(tana, 1e-3) / 1.2);
    vec3 ax = normalize(vec3(tana, 0., 1.));
    float lip = sat(s.lip);
    vec3 nc = normalize(ax + vec3(.9 * lip, 0., -.4 * lip));
    float lipc = .25 + .35 * lip;
    float Hm = prB * 1.2;
    // Missed cups (outside the 3 x 3 window) are bounded by the local window margin Lloc
    // (computed below, >= Lmin by construction, clamped to Lskip); above z = sT + Lskip the
    // relief costs nothing and the field stays continuous.
    float reach = rcm * 1.3;
    float Lmin = max(min((1.5 - .5 * jit) * spmin - reach - .5 * Hm * tana, (1.5 - .5 * jit) * .857 * spmin - reach), .02);
    float Lskip = max(1.2 * sp0, Lmin);
    float z = l.rho - r.radius;
    float sT = Hm + rcm;
    if (z - sT >= Lskip) { r.d = min(r.d, z - sT); return r; }
    // 3 rings x 3 cells
    float u = coralFork_F(l.s, b.L, s), k0 = floor(u);
    float xs = 1. / coralFork_dF(l.s, b.L, s);
    float clear = .15 + .2 * max(s.axialLength, .2);   // the bare axial cylinder below the tip
    float Lloc = (min(u - k0 + 1.5, k0 + 2.5 - u) - .5 * jit) * xs - reach - .5 * Hm * tana;
    CoralForkCup c;
    c.d = 1e9; c.bore = 1e9; c.rim = 0.; c.pit = 0.; c.septa = 0.; c.id = -1.;
    c.rcRef = rcB;
    for (int dki = 0; dki < 3; dki++) {
        int dk = dki == 0 ? 0 : (dki == 1 ? -1 : 1);
        float k = k0 + float(dk);
        float sk = coralFork_Finv(k + .5, b.L, s);
        if (sk < -.5 * sp0) continue;
        float rk = coralFork_radius(b, sk, s);
        float spk = 1. / coralFork_dF(sk, b.L, s);
        float nk = max(3., floor(TAU * rk / spk + .5));
        float off = fract(k * .381966 + coralFork_hash(b.id, 13., s.seed));
        float ag = b.L - sk;
        // immature: small buds right below the axial corallite, full size after `immature` cm
        float size = mix(.6, 1., smoothstep(clear, clear + max(s.immature, .1), ag)) * smoothstep(.6 * clear, clear, ag);
        float wearF = 1. - sat(s.wear) * smoothstep(4., 10., ag);
        float cpos = l.psi * nk / TAU - off, j0 = floor(cpos + .5);
        // missed cells of this ring (j0 +- 2) are >= 1.5 cells away around and also >= this ring's
        // axial offset; the max keeps the bound continuous when the ring window shifts
        float xk = (abs(u - k - .5) - .5 * jit) * xs - reach - .5 * Hm * tana;
        if (nk > 3.5) Lloc = min(Lloc, max(xk, (min(cpos - j0 + 2., j0 + 2. - cpos) - .5 * jit) * l.rho * TAU / nk - reach));
        if (size * W <= 1e-5) continue;
        float rcScale = rcB * size * W * mix(1., 1.12, 1. - wearF);
        float rcMax = rcScale * 1.15;
        float hScale = prB * size * sqrt(size) * wearF * W;
        float tauOverNk = TAU / nk;
        for (int dji = 0; dji < 3; dji++) {
            int dj = dji == 0 ? 0 : (dji == 1 ? -1 : 1);
            float jj = j0 + float(dj), jm = mod(jj, nk);
            float hid = b.id * 131. + k * 17.3 + jm;
            float h2 = coralFork_hash(hid, 22., s.seed);
            float pc = (jj + off + jit * (h2 - .5)) * tauOverNk;
            float dp = l.psi - pc; dp -= TAU * floor(dp / TAU + .5);
            float ly = l.rho * dp;
            float ay = abs(ly);
            if (ay - 1.3 * rcMax >= c.d && ay - .5 * rcMax >= c.bore) continue;
            float h1 = coralFork_hash(hid, 21., s.seed);
            float h3 = coralFork_hash(hid, 23., s.seed), h4 = coralFork_hash(hid, 24., s.seed);
            float uc = k + .5 + jit * (h1 - .5);
            vec3 lp = vec3((u - uc) * xs, ly, z);
            float rc = rcScale * (.85 + .3 * h3);
            float H = hScale * (.8 + .4 * h4);   // immature: appressed
            coralFork_cup(lp, rc, H, tana, ax, nc, lipc, mode == 1 ? hash11(hid + s.seed) : 0., mode == 1, c);
        }
    }
    // The cups scale with W(p): d(cup)/dW <= protrude + 1.3 r, |grad W| <= 6 wa(1-wa) * 3 /
    // webW + 6 wb(1-wb) / 1.3; divide the cup field by that excess so the fade band stays
    // 1-Lipschitz (the surface itself is unchanged).
    float gW = (Hm + 1.3 * rcm) * (18. * wa * (1. - wa) / CORALFORK_WEBW + 6. * wb * (1. - wb) / 1.3);
    c.d /= 1. + gW;
    r.d = max(min(min(r.d, c.d), max(z - sT, clamp(Lloc, Lmin, Lskip))), -c.bore);
    if (mode == 0 || r.body > .5) return r;
    float near = fallstep(.01, .05, c.d);
    if (c.d < .05) r.corallite = c.id;
    r.rim = max(r.rim, c.rim * near); r.pit = max(r.pit, c.pit * near); r.septa = max(r.septa, c.septa * near);
    r.polyp = r.pit;
    return r;
}

// Encrusting base: a crust of thickness crustThick over the caller substrate (ds = its SDF, cm)
// within crustRadius of the colony axis (irregular outline), joined to the stems with a .9 cm
// fillet. Returns (crust distance, crust thickness here, outline coordinate rad / R).
vec3 coralFork_crust(vec3 q, float ds, CoralForkSpec s) {
    float R = max(s.crustRadius, 1e-3);
    float rad = length(q.xz) + .6 * (vnoise(q.xz * .9 + s.seed) - .5) * min(R, 1.5);
    float th = max(s.crustThick, 0.) * fallstep(.45 * R, R, rad);
    return vec3(ds - th, th, rad / R);
}

CoralFork coralFork_on(vec3 q, float ds, CoralForkSpec s, float growth, int mode) {
    vec3 cr = coralFork_crust(q, ds, s);
    CoralFork r = coralFork_core(q, growth, s, ds, mode, cr.x);
    if (r.body > .5) {
        bool onCrust = ds > .3 * cr.y && cr.y > .02;
        r.body = onCrust ? 1. : 2.;
        r.relief = 0.; r.tip = 0.;
        r.rim = onCrust ? smoothstep(.82, .97, cr.z) : 0.;   // pale growing margin of the crust
    }
    return r;
}

CoralFork coralFork(vec3 p, float scale, float growth, CoralForkSpec s) {
    float sc = 10. / max(scale, 1e-4);
    vec3 q = p * sc;
    CoralFork r = coralFork_core(q, growth, s, q.y, 1, 1e9);
    r.d /= sc;
    r.tangent = normalize(r.tangent);
    return r;
}

CoralFork coralFork(vec3 p, float scale, float growth) { return coralFork(p, scale, growth, coralForkSpec()); }

// Colony + encrusting base on a caller substrate. dSubstrate: the substrate's SDF at p,
// world units (also drives the corallite fade-out toward the base).
CoralFork coralForkOn(vec3 p, float scale, float growth, CoralForkSpec s, float dSubstrate) {
    float sc = 10. / max(scale, 1e-4);
    vec3 q = p * sc;
    CoralFork r = coralFork_on(q, dSubstrate * sc, s, growth, 1);
    r.d /= sc;
    r.tangent = normalize(r.tangent);
    return r;
}

// Distance only (world units) of coralForkOn: relief = true for the march, false for a
// skeleton-only proxy (shadows / AO; ignores corallite relief).
float coralForkOnDist(vec3 p, float scale, float growth, CoralForkSpec s, float dSubstrate, bool relief) {
    float sc = 10. / max(scale, 1e-4);
    vec3 q = p * sc;
    return coralFork_on(q, dSubstrate * sc, s, growth, relief ? 0 : 2).d / sc;
}

// Tissue colour. Living: golden tan/ochre with pale tips and paler corallite rims, dark
// calices; bleached: white skeleton, faint grey in the calices.
CoralForkLook coralForkLook(CoralFork c, CoralForkSpec s, vec3 q) {
    float n1 = vnoise(q * 2.1), n2 = vnoise(q * 9.), n3 = vnoise(q * 37.);
    // golden-brown zooxanthellate tissue, mottled; a little darker where the relief fades
    // (fork webs, stem bases, encrusting base: continuous across the base fillet)
    vec3 tissue = mix(vec3(.47, .31, .15), vec3(.66, .49, .26), .65 * n1 + .35 * n2);
    tissue *= (.92 + .16 * n3) * mix(.85, 1., c.relief);
    // growing tip: few symbionts -> cream / faint lilac over the last 2-3 cm
    vec3 tipC = mix(vec3(.88, .84, .78), vec3(.86, .80, .84), n2);
    vec3 col = mix(tissue, tipC, c.tip * c.tip * (3. - 2. * c.tip));
    // corallite lips carry less pigment; calices are dark (retracted polyp in the cup)
    col = mix(col, mix(col, vec3(.88, .80, .64), .75), c.rim * (1. - .5 * c.tip));
    col = mix(col, mix(vec3(.30, .19, .10), vec3(.55, .45, .40), c.tip), c.pit);
    col = mix(col, col * .65, c.septa);
    vec3 skel = vec3(.93, .92, .88) * (.93 + .1 * n2);
    skel = mix(skel, vec3(.62, .60, .56), .7 * c.pit);
    col = mix(col, skel, sat(s.bleach));
    CoralForkLook lk;
    lk.albedo = col;
    lk.rough = mix(.62, .8, c.pit) + .1 * sat(s.bleach);
    lk.fuzz = (1. - sat(s.bleach)) * (1. - c.pit);
    return lk;
}

// Polyp-tissue velvet: brightens grazing views (retroreflective fuzz), 0..1.
float coralForkFuzz(vec3 n, vec3 v) { float k = 1. - abs(dot(n, v)); return k * k * k; }

// --------------------------------------------------------------- clearance diagnostics
bool coralFork_related(float a, float b) {
    if (a == b) return true;
    float sa = floor(a / 16.), sb = floor(b / 16.);
    if (sa != sb) return false;
    float ja = a - 16. * sa, jb = b - 16. * sb;   // 0 stem, 1..3 lateral, 5..7 bud
    if (ja == 0. && jb >= 1. && jb <= 3.) return true;
    if (jb == 0. && ja >= 1. && ja <= 3.) return true;
    if (abs(ja - jb) == 4. && min(ja, jb) >= 1.) return true;
    return false;
}

// Surface gap (cm) at p from the branch nearest to p to the nearest branch that is neither it,
// its parent nor its child (stem-stem pairs ignored below q.y = 1.5 cm, where they fuse into
// the encrusting base by design).
float coralForkGap(vec3 p, float scale, float growth, CoralForkSpec s) {
    vec3 q = p * 10. / max(scale, 1e-4);
    CoralForkHit h = coralFork_skeleton(q, growth, s);
    if (h.nb < 0) return 1e3;
    float own = coralFork_cB[h.nb].id, lev = coralFork_cB[h.nb].level, g = 1e9;
    for (int i = 0; i < 28; i++) {
        CoralForkBr b = coralFork_cB[i];
        if (b.L < 0. || coralFork_related(own, b.id)) continue;
        if (b.level == 0. && lev == 0. && q.y < 1.5) continue;
        CoralForkLoc l = coralFork_locate(b, q);
        g = min(g, l.rho - coralFork_radius(b, l.s, s) + max(coralFork_exit(b) - l.s, 0.));
    }
    return g;
}

// Minimum surface gap (cm) over the whole colony between unrelated branches: 24 centre-line
// samples per branch over its exposed part (past the exit from its parent), gap = distance to
// the other branch's surface (its buried root pushed away as in the relief ranking) minus the
// local radius (a lower bound of the true surface gap).
float coralForkClearance(float growth, CoralForkSpec s) {
    if (!coralFork_cacheHit(growth, s)) coralFork_build(growth, s);
    float g = 1e9;
    for (int i = 0; i < 28; i++) {
        CoralForkBr a = coralFork_cB[i];
        if (a.L < 0.) continue;
        float ea = coralFork_exit(a);
        for (int m = 0; m < 24; m++) {
            float sa = mix(ea, a.L, (float(m) + .5) / 24.), ang;
            vec3 pa = coralFork_at(a, sa, ang);
            float ra = coralFork_radius(a, sa, s);
            for (int k = 0; k < 28; k++) {
                CoralForkBr b = coralFork_cB[k];
                if (b.L < 0. || coralFork_related(a.id, b.id)) continue;
                if (a.level == 0. && b.level == 0. && pa.y < 1.5) continue;
                CoralForkLoc l = coralFork_locate(b, pa);
                g = min(g, l.rho - coralFork_radius(b, l.s, s) + max(coralFork_exit(b) - l.s, 0.) - ra);
            }
        }
    }
    return g;
}
