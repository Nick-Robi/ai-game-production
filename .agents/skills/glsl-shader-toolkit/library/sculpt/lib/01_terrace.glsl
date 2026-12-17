// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-01-terrace
// =============================================================================
// 01 · terrace — Houdini HeightField Terrace, grown into irrigated paddy benches
// =============================================================================
// Process. Hill farmers cut a slope into level benches. Each bench (tread) is
// dug slightly back into the hill so water collects against the next wall, and
// its outer edge carries a compacted earth bund that holds the paddy water. The
// wall (riser) is battered back for stability, its crest rounds off under foot
// traffic and rain, and soil slumping off it piles up as a talus fillet at the
// foot. Levels are never evenly spaced — each bench follows what the ground
// allowed — and rills that cross the terraces breach bunds and notch risers.
//
// Section through one step, uphill to the right (phase f runs 0 → 1):
//
//                                        crest ╭── next tread
//                                             ╱
//             bund                     face  ╱   ← batter: face spans `batter` of f
//   ─╮        ╭─╮  water  ~~~~~~~~~~~~~~~~~ ╱
//    ╰────────╯ ╰─._  tread (back-slope)   ╱
//    ↑ crest of     ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾╯ ← talus fillet at the foot
//    riser below   f=0 ─────────────────────────────── f=1
//
// The terraced height is h = (lo + P(f)·(hi − lo) + bund + rows) / steps, where
// [lo, hi) is the jittered phase band of the level and P is a closed-form
// profile: max(tread line, face line) with the foot corner rounded by smax
// (talus) and the crest rounded by smin. P(0) = 0 and P(1) = 1 exactly, and the
// bund/row terms vanish at both ends, so h is continuous and, apart from the
// bund bump and back-slope (both a few % of a step), monotonic in x.
//
// Spec (TerraceSpec)                                           default
// Amounts (0 = that feature off): jitter, crest, talus, backSlope, bund, water,
// breakup, gully, gullyCut, rows, rowDepth. Scales marked > 0 are required.
//   steps        levels per unit of input height, > 0            8
//   jitter       riser shift per level, fraction of a step       .4      [0, .45]  (≤ .45 keeps levels ordered)
//   batter       face width as fraction of the step phase, > 0   .22     [.05, .6] smaller = steeper wall
//   crest        crest rounding, step-height units               .12     [0, .4]   0 = sharp crest
//   talus        foot fillet, step-height units                  .16     [0, .5]   0 = sharp foot
//   backSlope    tread fall from bund to foot, step units        .08     [0, .2]
//   bund         bund height above the tread edge, step units    .1      [0, .3]
//   bundWidth    bund half-width, fraction of step phase, > 0    .035    [.01, .1] (also where the tread starts)
//   water        paddy water line above tread edge, step units   .055    [< bund]
//   breakup      contour perturbation, steps                     .45     [0, 1]    terraces stop being iso-lines of x
//   breakupScale breakup noise frequency, per unit of p, > 0     .9
//   gully        gully half-width in noise units, 0 = none       .035    [0, .1]
//   gullyScale   gully noise frequency, per unit of p, > 0       .55
//   gullyCut     riser retreat inside a gully, steps             .35     [0, .5]
//   rows         crop rows per step along the contour, 0 = none  18
//   rowDepth     row relief, step units                          .025
//
// Result (Terrace)
//   h      terraced height, input units (paddy water NOT included)
//   water  paddy water-surface height, input units; below h wherever the paddy
//          cannot hold water, so `max(h, water)` is the flooded, continuous surface
//   level  integer level index (as float);  id  hash of level, 0..1
//   f      position within the step, 0 at the bund side → 1 at the next crest
//   span   this step's phase width hi − lo (in steps; v3)
//   tread, riser, bund, foot   0..1 masks (foot = talus apron where seepage wets)
//   rows   0..1 row-ridge phase on the tread (1 = ridge top), 0 off the tread
//   gully  0..1 gully/spillway mask
//
// Cost: 3 vnoise (breakup, gully) + ≤ 3 hash11 (level search). No loops.
//
// v3 changes. v2 left the march bound to the scene (`STEP_SCALE ≈ .15`), which
// was not conservative at riser crests where the hill is steep (overshoot on
// 4 k pixels, lip > 1 on 11 %) and needlessly slow on the flat paddies. v3 adds
// `terraceDistance()`: a two-zone Lipschitz bound. The tread interior has slope
// ≤ Lf (back-slope, rows), the faces and bunds ≤ Ls; a ball smaller than the
// distance to the nearest face/bund zone only sees Lf, so
//     d = max(min(dZone, (y − H)/√(1 + Lf²)), (y − H)/√(1 + Ls²))
// is conservative everywhere and only slows the march next to the walls. The
// caller gives an upper bound of |∇x| near p (`gradX`). Rows are meant as a
// contour mask at plausible plant spacing; keep rowDepth tiny (≤ .01) or 0.
// Supported extremes: jitter [0, .45], batter [.05, .6], crest [0, .4], talus
// [0, .5], backSlope [0, .2], bund [0, .3], bundWidth [.01, .1], water < bund,
// breakup [0, 1], gully [0, .1], gullyCut [0, .5], rows [0, 40], rowDepth [0, .03].
// Marching: STEP_SCALE ≈ .9 with terraceDistance(); the bound already holds.
// =============================================================================

struct TerraceSpec {
    float steps, jitter, batter, crest, talus, backSlope;
    float bund, bundWidth, water;
    float breakup, breakupScale, gully, gullyScale, gullyCut;
    float rows, rowDepth;
};

TerraceSpec terraceSpec() {
    return TerraceSpec(8., .4, .22, .12, .16, .08,
                       .1, .035, .055,
                       .45, .9, .035, .55, .35,
                       18., .025);
}

struct Terrace {
    float h, water, level, id, f, span;
    float tread, riser, bund, foot, rows, gully;
};

// Phase of the lower riser of level i. Shifts stay within ±jitter/2, so with
// jitter ≤ .45 consecutive edges stay ≥ .55 apart and the level search below
// needs at most one correction.
float terrace_edge(float i, float jitter) { return i + jitter * (hash11(i * .618 + 11.3) - .5); }

// Unit step profile P(f): tread line, battered face line, smax foot fillet,
// smin crest. P(0) = 0 and P(1) = 1 exactly because the face line reaches
// 1 + crest at f = 1 (outside the smin blend) and is far below the tread at f = 0.
// smin/smax with a zero blend radius are plain min/max (sharp crest or foot).
float terrace_profile(float f, TerraceSpec s) {
    float face = 1. + (f - 1.) / s.batter + s.crest;
    float foot = s.talus > 0. ? smax(-s.backSlope * f, face, s.talus) : max(-s.backSlope * f, face);
    return s.crest > 0. ? smin(foot, 1., s.crest) : min(foot, 1.);
}

Terrace terrace(float x, vec2 p, TerraceSpec s) {
    Terrace r;

    // Gully: a meandering iso-band of low-frequency noise. Inside it the riser
    // retreats uphill (phase pulled back) — a notch in plan — and the bund is breached.
    r.gully = s.gully > 0. ? fallstep(0., s.gully, abs(vnoise(p * s.gullyScale + 7.3) - .5)) : 0.;
    float t = x * s.steps - s.gullyCut * r.gully;
    if (s.breakup != 0.)
        t += s.breakup * (vnoise(p * s.breakupScale) + .5 * vnoise(p * s.breakupScale * 2.3 + 3.1) - .75);

    float i = floor(t), lo = terrace_edge(i, s.jitter), hi;
    if (t < lo) { hi = lo; i -= 1.; lo = terrace_edge(i, s.jitter); }
    else { hi = terrace_edge(i + 1., s.jitter); if (t >= hi) { i += 1.; lo = hi; hi = terrace_edge(i + 1., s.jitter); } }
    float f = (t - lo) / (hi - lo);

    float P = terrace_profile(f, s);

    // Bund: compact (1-u²)² bump on the outer edge, zero with zero slope at f = 0
    // so it sits on the crest of the riser below without a seam.
    float u = (f - s.bundWidth) / s.bundWidth;
    float bump = abs(u) < 1. ? (1. - u * u) * (1. - u * u) : 0.;
    float bund = s.bund * bump * (1. - r.gully);

    // Tread zone: inside the bund, before the foot fillet starts.
    float faceFoot = 1. - (1. + s.crest + s.backSlope) * s.batter;   // where the face line meets the tread
    r.tread = linstep(2. * s.bundWidth, 3. * s.bundWidth, f) * fallstep(faceFoot - .6 * s.batter, faceFoot, f);

    // Crop rows follow the contour because they are iso-lines of the phase f.
    float ridge = .5 + .5 * cos(TAU * f * s.rows);
    r.rows = ridge * r.tread * step(.5, s.rows);
    float rows = s.rowDepth * (r.rows - .5 * r.tread);

    float stepH = hi - lo;
    r.h = (lo + P * stepH + bund + rows) / s.steps;

    // Water is held only inside the bund crest (f > bundWidth); elsewhere the
    // returned line sits a full step below, so max(h, water) has no seam: at the
    // crest the bund top is above the line. Breached paddies drain.
    float line = lo + mix(s.water, -.05, r.gully);
    r.water = (f > s.bundWidth ? line : lo - 1.) / s.steps;

    r.level = i;
    r.id = hash11(i * 3.17 + 1.9);
    r.f = f;
    r.span = stepH;
    r.riser = smoothstep(.03, .2, P) * fallstep(.94, 1., P);
    r.bund = s.bund > 0. ? bump * (1. - r.gully) : 0.;
    r.foot = s.talus > 0. ? fallstep(0., 2. * s.talus, abs(1. + (f - 1.) / s.batter + s.crest + s.backSlope * f)) : 0.;
    return r;
}

// Conservative signed distance to the terraced surface y = surf, where `surf` is
// r.h, max(r.h, r.water) or any surface whose slope does not exceed the terraced
// one's (e.g. flat water). gradX: upper bound of |∇x| (input height) around p.
float terraceDistance(float y, float surf, Terrace r, float gradX, TerraceSpec s) {
    float j1 = 1. - clamp(s.jitter, 0., .45);                       // smallest step in phase units
    float bw = max(s.bundWidth, 1e-3), bat = max(s.batter, 1e-3);
    // |∇t|: input slope plus the breakup and gully noise gradients (vnoise ≤ 1.5·√2 per unit).
    float gt = s.steps * gradX + abs(s.breakup) * s.breakupScale * 2.12 * 2.15;
    if (s.gully > 0.) gt += s.gullyCut * s.gullyScale * 2.12 * 1.5 / s.gully;
    float G = gt / max(s.steps, 1e-3);                                // |∇h| = |dH/dt|·G
    // dH/dt bounds: tread (back-slope, rows, tread-mask edge) and walls (face, bund).
    float rowsL = s.rows >= .5 ? s.rowDepth * (PI * s.rows + 2. / bw) / j1 : 0.;
    // The gully also lowers the bund directly in p (bund·(1 − gully)), in world height units.
    float gb = s.gully > 0. ? s.bund * 1.5 * 2.12 * s.gullyScale / (s.gully * max(s.steps, 1e-3)) : 0.;
    float Lf = (s.backSlope + rowsL) * G + gb;
    float Ls = (max(1. / bat + s.backSlope, s.bund * 1.54 / (bw * j1)) + rowsL) * G + gb;
    // Phase distance from p to the wall zone [fs, 1] ∪ [0, 2·bundWidth].
    float fs = 1. - bat * (1. + s.crest + s.backSlope + s.talus);
    float dt = max(min(r.f - 2. * bw, fs - r.f), 0.) * r.span;
    float dZone = dt / max(gt, 1e-4);
    float e = y - surf, kf = sqrt(1. + Lf * Lf), ks = sqrt(1. + Ls * Ls);
    float bound = max(min(dZone, e / kf), e / ks);
    // Near the surface return e / k with k a smooth function of dZone alone, so the
    // gradient there is ∇e / k and the zone boundary never bends the normal; the
    // min keeps it under the bound everywhere.
    float k = mix(ks, kf, smoothstep(0., .1, dZone));
    return min(e / k, bound);
}
