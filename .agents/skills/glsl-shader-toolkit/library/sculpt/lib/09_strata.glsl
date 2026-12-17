// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-09-strata
// =============================================================================
// 09 · strata — weathered sedimentary bedding: beds, laminae, cross-sets, joints
// =============================================================================
// Process. Sand settles in beds of uneven thickness, each built from laminae;
// beds laid by migrating dunes carry inclined foresets (cross-bedding) cut off
// flat by the bed above. Burial tilts (dips) and gently folds the stack. On
// exposure each bed weathers by its hardness: well-cemented beds stand out as
// ledges with a rounded top arris and an undercut underside; weak beds retreat
// into smooth concave scours. Vertical joints open into narrow cracks that
// notch the ledges, arrises lose chips, and contacts between hard beds open
// into thin bedding-plane partings.
//
// Section through the weathered face (outward → right, u = 0 is the core):
//
//            u=0     u=P
//   ────╮    │ ╭─────╮       hard bed: slab to u = P, top arris radius `chamfer`,
//       │    │ │     │  ← parting between two hard beds (thin slot, depth `parting`)
//   ────╯    │ ├─────┤
//            │ │      ╲      underside rounded by `undercut`·half-thickness
//            │ ╰─╮   ╱
//            │   ( ╮         soft bed: concave circular scour of depth S, meeting the
//            │   ( ╯         core exactly at the bed edges, so the column is continuous
//            │ ╭─╯
//
// Bedding coordinate z = dot(p, N) + fold(p) (world units); beds are the bands
// between jittered edges of z / thickness, so beds never reorder.
//
// v3 changes. v2 built the solid as one displacement `push` whose value jumped
// between joint blocks (blockVar, spall) and whose noise was re-seeded per bed,
// so the field was discontinuous (lip99 pinned at 2): beds read as separate,
// shifted discs, blocks detached and floated. v3 adds `strataSurface()`, a
// signed distance built from exact 2D pieces in (u, z): per hard bed a rounded
// slab (true distance), per soft bed a circular scour carved from the core, a
// capsule slot per open parting and per joint. Every piece is a continuous
// function of p, so there are no steps anywhere; joints and chips are carved
// only from the part of a ledge outside the core (u > 0), so no block can
// detach. Noise that shapes a bed is evaluated inside that bed's own piece, so
// its per-bed seed never creates a seam. blockVar and spall became smooth
// along-face variations (face retreat, arris chips) instead of per-block steps.
// `strata()` keeps its signature; `push` is now the continuous 1D profile of
// the same model (for materials or displacement use), `ledge` the prominence
// of the current bed. New spec fields `relief` and `undercut`, new result
// fields `z`, `thick`, `index`.
//
// Spec (StrataSpec) — amounts (0 = off). Supported extremes in brackets.
//                                                                     default
//   normal        bedding-plane normal (dip), non-zero                 (.06, 1, .03)
//   thickness     mean bed thickness, world units, > 0                 .14
//   thicknessVar  edge jitter, fraction of a bed             [0, .9]   .6
//   fold          fold amplitude, world units                [0, .2]   .04
//   foldLength    fold wavelength, world units, > 0                    3.5
//   laminae       max laminae per plane bed (min 3)          [3, 20]   9
//   crossBed      fraction of beds that are cross-bedded     [0, 1]    .3
//   crossSets     foresets in a cross-bedded bed, < 1 = none [0, 8]    4
//   crossDip      foreset slope relative to the bed (tan)    [0, 1]    .5
//   hardFrac      fraction of beds that are hard (ledges)    [0, 1]    .4
//   overhang      max ledge prominence / ledge thickness     [0, 1]    .45
//   crumble       face irregularity, fraction of prominence  [0, .6]   .3
//   chamfer       top arris radius, world units             [0, .05]   .012
//   recess        soft-bed scour depth, push units           [0, 1.5]  .55  (≤ .8·half-thickness)
//   fissile       lamina groove depth on soft beds, push u.  [0, .3]   .1   (≤ lamina/4)
//   parting       hard–hard contact parting depth, push u.   [0, 1]    .3
//   partingWidth  parting half-width, world units            [0, .02]  .006
//   jointSpacing  mean spacing of joint planes, world, > 0             .3
//   jointKeep     probability an optional joint plane exists [0, 1]    .35
//   jointedBeds   fraction of hard beds that are jointed     [0, 1]    .8
//   jointWidth    joint crack half-width, world units        [0, .02]  .007
//   jointDepth    crack depth, fraction of the prominence    [0, 1]    .7
//   spall         arris chip amount                          [0, 1]    .35
//   blockVar      slow along-face retreat, fraction of prom. [0, .6]   .3
//   relief        world units per push unit (ledge scale), ≥ 0         .07
//   undercut      underside rounding, fraction of half-thick [0, 1]    .6
//
// Result (Strata)
//   push     continuous outward displacement profile, push units: ≈ ledge on a
//            hard bed's face, −S/relief at a scour's deepest point
//   ledge    prominence of the current bed, push units (0 on soft beds)
//   bed      bed id 0..1;  hard  0..1 hardness (0 or .75..1);  y  bed-local height 0..1
//   lamina   lamina phase 0..1 (inclined inside cross-beds);  cross  1 in cross-bedded beds
//   joint    0..1 joint mask (hard jointed beds);  parting  0..1 bed-contact mask
//   block    block id 0..1 (bed × joint cell, material only);  spalled  0..1 chip mask
//   z        bedding coordinate, world;  thick  this bed's thickness;  index  bed index
//
// strataSurface(p, u, spec, out r) — signed distance of a weathered face whose
// unweathered core is the level set u = 0 (u = signed distance to the core,
// outward positive, |∇u| ≤ 1, world units). Hard beds stand up to
// min(hard·relief, overhang·thickness) proud of the core; soft beds scour
// inward. Only beds i−1, i, i+1 are evaluated; ledges farther away are bounded
// by the distance to the region they can occupy, so the field never
// over-estimates.
// Marching: Lipschitz ≈ (1 + |∇fold|)·(1 + G), G ≈ relief·(6·crumble + 3·blockVar
// + 2·recess) ≲ .3 with the defaults → STEP_SCALE ≈ .7 with an exact u.
// Cost: strata() 1 vnoise (fold) + ≤ 14 hash11; strataSurface() adds per
// window bed ≤ 3 vnoise and the joint search (2 × 8 hash11, once).
// =============================================================================

struct StrataSpec {
    vec3 normal;
    float thickness, thicknessVar, fold, foldLength;
    float laminae, crossBed, crossSets, crossDip;
    float hardFrac, overhang, crumble, chamfer, recess, fissile, parting, partingWidth;
    float jointSpacing, jointKeep, jointedBeds, jointWidth, jointDepth, spall, blockVar;
    float relief, undercut;
};

StrataSpec strataSpec() {
    return StrataSpec(vec3(.06, 1., .03),
                      .14, .6, .04, 3.5,
                      9., .3, 4., .5,
                      .4, .45, .3, .012, .55, .1, .3, .006,
                      .3, .35, .8, .007, .7, .35, .3,
                      .07, .6);
}

struct Strata { float push, ledge, bed, hard, y, lamina, cross, joint, parting, block, spalled, z, thick, index; };

float strata_edge(float i, float jitter) { return i + jitter * (hash11(i * .7071 + 3.3) - .5); }

// Hardness of bed k: 0 (soft) or .75..1 (hard), fixed per bed.
float strata_hardness(float k, float frac) {
    return hash11(k * 2.71 + 9.) < frac ? .75 + .25 * hash11(k * 3.37 + 1.) : 0.;
}

// Soft runs: consecutive soft beds weather as one scour. An edge breaks a run when a
// hard bed touches it, and at least every 6th edge, so any run is found within 5
// steps and every bed of a run reports the same run (no seam between soft beds).
bool strata_break(float e, float frac) {
    return mod(e, 6.) == 0. || strata_hardness(e - 1., frac) > 0. || strata_hardness(e, frac) > 0.;
}
vec2 strata_run(float j, float frac) {
    float a = j, b = j + 1.;
    for (int n = 0; n < 5; n++) { if (strata_break(a, frac)) break; a -= 1.; }
    for (int n = 0; n < 5; n++) { if (strata_break(b, frac)) break; b += 1.; }
    return vec2(a, b);
}

float strata_z(vec3 p, StrataSpec s) {
    vec3 N = normalize(s.normal);
    float fl = max(s.foldLength, 1e-3);
    return dot(p, N) + s.fold * (sin(TAU * dot(p.xz, vec2(.92, .38)) / fl) + .6 * vnoise(p.xz * .8) - .3);
}

// One joint set along coordinate u (in mean spacings). Planes sit at c + ±.45;
// one plane per group of three is always present, the others with probability
// `keep`. Returns (distance to the nearest present plane, index of the nearest
// present plane below u).
vec2 strata_joints(float u, float keep, float seed) {
    float n = floor(u), dist = 8., below = n - 6.;
    for (int k = -5; k <= 2; k++) {
        float c = n + float(k);
        float h = hash11(c * .917 + seed), g = floor(c / 3.);
        bool master = c == g * 3. + floor(hash11(g * 1.31 + seed) * 3.);
        if (!master && fract(h * 13.7) >= keep) continue;
        float pos = c + .9 * (h - .5);
        dist = min(dist, abs(u - pos));
        if (pos <= u) below = max(below, c);
    }
    return vec2(dist, below);
}

Strata strata_impl(vec3 p, StrataSpec s, out float jDistRaw, out bool hasJDist, out vec2 runOut, out float a0Out, out float a1Out, out float scourNOut) {
    jDistRaw = 8.; hasJDist = false;
    runOut = vec2(1e9); a0Out = 0.; a1Out = 0.; scourNOut = 0.;
    Strata r;
    float th = max(s.thickness, 1e-4), jit = clamp(s.thicknessVar, 0., .9);
    float z = strata_z(p, s);
    float t = z / th, i = floor(t), lo = strata_edge(i, jit), hi;
    if (t < lo) { hi = lo; i -= 1.; lo = strata_edge(i, jit); }
    else { hi = strata_edge(i + 1., jit); if (t >= hi) { i += 1.; lo = hi; hi = strata_edge(i + 1., jit); } }
    float thick = (hi - lo) * th, y = (t - lo) / (hi - lo);
    r.z = z; r.thick = thick; r.index = i; r.y = y;
    r.bed = hash11(i * 1.37 + 5.);
    r.hard = strata_hardness(i, s.hardFrac);

    // Laminae: plane beds get uneven laminae from a monotonic warp of the phase;
    // cross beds get a few inclined foresets along a per-bed current direction,
    // truncated by the bed edges.
    float hl = hash11(i * 4.13 + 2.);
    r.cross = hash11(i * 6.07 + 1.) < s.crossBed && s.crossSets >= 1. ? 1. : 0.;
    float nl = r.cross > .5 ? floor(s.crossSets) : floor(mix(3., max(s.laminae, 3.) + .99, hl));
    float phase;
    if (r.cross > .5) {
        float a = TAU * hl, along = dot(p.xz, vec2(cos(a), sin(a)));
        phase = nl * y + s.crossDip * along / thick;
    } else {
        phase = nl * y + .35 * sin(TAU * (.37 * nl * y + hl));
    }
    r.lamina = fract(phase);

    // Contact mask: thin band at every bed edge.
    float pw = max(s.partingWidth, 1e-4);
    r.parting = s.parting > 0. && s.partingWidth > 0. ? fallstep(0., 1.5 * pw, min(y, 1. - y) * thick) : 0.;

    // 1D profile of the same model as strataSurface (face value at this height).
    float P = min(r.hard * s.relief, s.overhang * thick);
    float S = 0., yr = y;                                           // scour of this bed's soft run
    if (r.hard == 0.) {
        vec2 run = strata_run(i, s.hardFrac);
        float a0 = strata_edge(run.x, jit) * th, a1 = strata_edge(run.y, jit) * th;
        yr = (z - a0) / (a1 - a0);
        scourNOut = vnoise(p.xz * 1.7 + run.x * 3.1);
        runOut = run; a0Out = a0; a1Out = a1;
        S = min(s.recess * s.relief * (.6 + .8 * scourNOut) * min(sqrt((a1 - a0) / th), 1.6), .4 * (a1 - a0));
    }
    float rb = clamp(s.undercut, 0., 1.) * .5 * thick, rt = min(s.chamfer, .45 * thick);
    float dz = y * thick, uz = (1. - y) * thick;
    float ret = 0.;                                                 // corner retreat of the rounded slab
    if (dz < rb) ret = rb - sqrt(max(rb * rb - (rb - dz) * (rb - dz), 0.));
    if (uz < rt) ret = max(ret, rt - sqrt(max(rt * rt - (rt - uz) * (rt - uz), 0.)));
    float rel = max(s.relief, 1e-4);
    r.ledge = P / rel;
    r.push = (max(P - ret, 0.) - S * sin(PI * yr)) / rel;

    // Joints: two vertical sets through the whole column, slightly wandering.
    r.joint = 0.; r.block = hash11(i * 5.3); r.spalled = 0.;
    float jointed = r.hard > 0. && hash11(i * 8.3 + 4.) < s.jointedBeds ? 1. : 0.;
    if (jointed > 0. && s.jointWidth > 0.) {
        float js = max(s.jointSpacing, 1e-3);
        float wob = .25 * (vnoise(p.xz * 3.) - .5);
        vec2 ju = vec2(dot(p.xz, vec2(.94, .34)), dot(p.xz, vec2(-.4, .92))) / js + wob;
        vec2 j1 = strata_joints(ju.x, s.jointKeep, 1.7), j2 = strata_joints(ju.y, s.jointKeep, 52.9);
        jDistRaw = min(j1.x, j2.x);
        hasJDist = true;
        float d = jDistRaw * js;
        r.joint = fallstep(0., 2.5 * s.jointWidth, d);
        r.block = hash13(vec3(j1.y, j2.y, i));
    }
    return r;
}

Strata strata(vec3 p, StrataSpec s) {
    float jd, a0, a1, sn; bool hj; vec2 ro;
    return strata_impl(p, s, jd, hj, ro, a0, a1, sn);
}

// Signed distance of a 2D rounded slab: x ≤ P, |y| ≤ hh; corner radius rt on
// top (y > 0), rb below. Exact; the two halves agree at y = 0.
float strata_slab(vec2 q, float P, float hh, float rt, float rb) {
    float rr = q.y > 0. ? rt : rb;
    vec2 d = vec2(q.x - P + rr, abs(q.y) - hh + rr);
    return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - rr;
}

// Half-infinite strip |x| < w, y > y0 with a round end: exact distance.
float strata_slot(float x, float y, float y0, float w) {
    return y < y0 + w ? length(vec2(x, y - y0 - w)) - w : abs(x) - w;
}

float strataSurface(vec3 p, float u, StrataSpec s, out Strata r) {
    float jDistRaw, a0I, a1I, scourNI; bool hasJDist; vec2 runI;
    r = strata_impl(p, s, jDistRaw, hasJDist, runI, a0I, a1I, scourNI);
    float th = max(s.thickness, 1e-4), jit = clamp(s.thicknessVar, 0., .9), z = r.z, i = r.index;

    // Fissile lamina grooves in soft beds, faded out at the bed edges.
    float core = u;
    if (r.hard < 1. && s.fissile > 0. && s.relief > 0.) {
        float lamT = r.thick / max(r.cross > .5 ? floor(s.crossSets) : max(s.laminae, 3.), 1.);
        float fis = min(s.fissile * s.relief, .25 * lamT) * (1. - r.hard) * sin(PI * r.y);
        float g = .5 + .5 * cos(TAU * r.lamina);
        core = u + fis * g * g;
    }

    // Joint distance (two vertical sets), lazily computed only if a hard bed in the window is jointed.
    float jd = 8.;
    bool jdReady = false;
    float js = max(s.jointSpacing, 1e-3);
    if (hasJDist) {
        jd = jDistRaw * js / (1. + 1.6 * js);
        jdReady = true;
    }
    bool canJoint = s.jointWidth > 0. && s.hardFrac > 0.;

    float ledges = 1e3, pMax = 0., chip = 0.;
    float eM1 = strata_edge(i - 1., jit) * th, e0 = strata_edge(i, jit) * th;
    float eP1 = strata_edge(i + 1., jit) * th, eP2 = strata_edge(i + 2., jit) * th;
    float zlo = eM1, zhi = eP2;
    float hM2 = strata_hardness(i - 2., s.hardFrac), hM1 = strata_hardness(i - 1., s.hardFrac);
    float h0 = r.hard, hP1 = strata_hardness(i + 1., s.hardFrac), hP2 = strata_hardness(i + 2., s.hardFrac);
    // The scour arc reaches `ext` past its run into the beds above and below, so the
    // contact under a ledge is already recessed (an undercut roof, no knife-edge rim).
    float ext = .3 * th * clamp(s.undercut, 0., 1.);
    for (int k = -1; k <= 1; k++) {
        float j = i + float(k);
        float z0 = k == -1 ? eM1 : (k == 0 ? e0 : eP1);
        float z1 = k == -1 ? e0  : (k == 0 ? eP1 : eP2);
        float hh = .5 * (z1 - z0), zc = .5 * (z0 + z1);
        float hard = k == -1 ? hM1 : (k == 0 ? h0 : hP1);
        vec2 q = vec2(u, z - zc);

        // Scour: a soft run (consecutive soft beds between two hard ones) weathers as one
        // smooth concave slope: a circular arc through (0, z_lo − ext) and (0, z_hi + ext)
        // of depth S. Each run is carved once: bed i's own run and any other run in the window.
        if (hard == 0. && s.recess > 0. && s.relief > 0.) {
            vec2 run = k == 0 ? runI : strata_run(j, s.hardFrac);
            if (k == 0 || run != runI) {
                float a0 = k == 0 ? a0I : strata_edge(run.x, jit) * th;
                float a1 = k == 0 ? a1I : strata_edge(run.y, jit) * th;
                float rh = .5 * (a1 - a0);
                float sn = k == 0 ? scourNI : vnoise(p.xz * 1.7 + run.x * 3.1);
                float S = max(min(s.recess * s.relief * (.6 + .8 * sn) * min(sqrt(2. * rh / th), 1.6), .8 * rh), 1e-4);
                float rc = rh + ext, rho = (rc * rc + S * S) / (2. * S);
                core = max(core, rho - length(vec2(u - rho + S, z - .5 * (a0 + a1))));
            }
        }

        // Hard bed: rounded slab, face wandering slowly (blockVar) and crumbled (crumble).
        if (hard > 0. && s.relief > 0.) {
            vec2 h2 = p.xz + j * vec2(3.7, 1.3);
            float vary = 1. - s.blockVar * smoothstep(.25, .75, vnoise(h2 * 1.8)) - s.crumble * vnoise(h2 * 6.5 + p.y);
            float P = min(hard * s.relief, s.overhang * 2. * hh) * max(vary, 0.);
            pMax = max(pMax, P);
            // Arris radii: a contact with another hard bed is only a fine bedding line (half the
            // chamfer); over a soft bed the underside is undercut by `undercut`·half-thickness.
            float hb = k == -1 ? hM2 : (k == 0 ? hM1 : h0);
            float ha = k == -1 ? h0  : (k == 0 ? hP1 : hP2);
            float rt = min(s.chamfer * (ha > 0. ? .5 : 1.), .9 * hh);
            float rb = hb > 0. ? min(.5 * s.chamfer, .9 * hh) : min(max(clamp(s.undercut, 0., 1.) * hh, rt), .95 * hh);
            float led = strata_slab(q, P, hh, rt, rb);
            // Some hard–hard contacts open into a parting: a thin slot cut into the core.
            if (s.parting > 0. && s.partingWidth > 0. && hb > 0. && hash11(j * 3.91 + 2.2) < .5)
                led = max(led, -strata_slot(z - z0, u, -s.parting * s.relief * min(hard, hb), s.partingWidth));
            // Joint crack: notches the ledge from its face to (1 − jointDepth)·P, never into the core.
            if (canJoint && hash11(j * 8.3 + 4.) < s.jointedBeds) {
                if (!jdReady) {
                    float wob = .25 * (vnoise(p.xz * 3.) - .5);
                    vec2 ju = vec2(dot(p.xz, vec2(.94, .34)), dot(p.xz, vec2(-.4, .92))) / js + wob;
                    jd = min(strata_joints(ju.x, s.jointKeep, 1.7).x, strata_joints(ju.y, s.jointKeep, 52.9).x) * js / (1. + 1.6 * js);
                    jdReady = true;
                }
                if (jd < 7.) led = max(led, -strata_slot(jd, u, P * (1. - clamp(s.jointDepth, 0., 1.)), s.jointWidth));
            }
            // Arris chips: noise blobs limited to a tube around the top and bottom arrises.
            if (s.spall > 0.) {
                float rc = (.35 + .5 * s.spall) * min(hh, P + rt);
                float tube = min(length(vec2(u - P, z - z1)), length(vec2(u - P, z - z0))) - rc;
                float needTube = max(.25 * rc - led, k == 0 ? .15 * rc : -1e9);
                if (tube < needTube) {
                    float fq = 4. / max(s.relief, .01);
                    float n = vnoise(p * fq + j * 5.1);
                    float blob = (1. - .45 * s.spall - n) / (2.6 * fq);
                    float c = smax(tube, blob, .3 * rc);
                    led = smax(led, -c, .25 * rc);
                    if (k == 0) chip = sat(-c / max(.3 * rc, 1e-4) + .5);
                }
            }
            ledges = min(ledges, led);
        }
    }
    // Ledges of beds outside the window lie in u < relief, z ∉ [zlo, zhi].
    float pOut = max(s.relief, 0.);
    float outside = length(max(vec2(u - pOut, min(z - zlo, zhi - z)), 0.));
    float k = .12 * min(r.thick, .5 * th);
    float d = ledges < 1e2 ? smin(core, ledges, k) : core;
    r.spalled = chip;
    return min(d, outside);
}
