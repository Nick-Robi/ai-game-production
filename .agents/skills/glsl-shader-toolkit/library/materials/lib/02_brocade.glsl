// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-02-brocade
// =============================================================================
// 02 · silkBrocade — satin-ground silk brocade with tied supplementary weft floats
// =============================================================================
// Real structure. A brocade is a ground cloth with an extra (supplementary)
// weft that is woven only where the design needs it. Here the ground is a
// warp-faced SATIN: every warp floats over n-1 ground picks and dives under one,
// and the binding points of neighbouring warps are scattered (satin step), so
// the face is almost pure warp and shines along the warp. Every `brocadePicks`
// ground picks one brocading pick is laid: a gold filé thread (silk core wound
// with a gilt strip, laid doubled) or untwisted silk floss. Inside the motif it
// floats on the face across many warps, tied down every `tieEvery` warps by a
// binding warp that passes over it (the tie order shifts by `tieStep` warps per
// row, so the ties form the diagonal dimple lines of a twill); outside the
// motif it turns round the last warp and goes to the back. Floats therefore can
// never be longer than tieEvery-1 warps, the motif outline is stepped by whole
// brocade rows, and the floats run across the warp: the ground shines along
// the warp, the motif along the weft, at different light/view azimuths.
//
// Section along the warp (v →), through a motif edge:
//
//   tie (binding warp over the float)      turn-in  ground satin
//        ↓                                    ↓
//    ╭──╮╭─────╮╭──╮╭─────╮╭──╮           ╭──╮ ┐
//   ╭┴──┴┴─────┴┴──┴┴─────┴┴──┴─ ... ─────┴──┴─╯  ‾‾‾‾\_/‾‾‾‾‾‾‾‾\_/‾‾‾  warp floats,
//   one brocade row = 2 ground picks, each row = two filé threads         dip at binding
//                                                                          (weft on top)
// Plan of the brocade (u = weft direction →, v = warp direction ↑):
//
//   ═══╪═════╪═════╪═══   ← float row r: ties where mod(i - tieStep*r, tieEvery) = 0
//   ═╪═════╪═════╪═════
//   ════╪═════╪═════╪══      (diagonal tie lines; │ outside the motif: satin ground)
//
// Motif: an ogival (ogee) lattice of gold stems x_k = k ± A·sin(2πy/P) whose
// neighbouring stems cross, giving pointed compartments in a half-drop repeat
// (alternate columns are shifted by P/2 automatically). Each compartment holds a
// pomegranate: scalloped gold fruit ring round a ground window lined with floss
// and dotted with gold seeds, three-lobed gold crown, gold stem, a crescent of
// scalloped silk-floss leaves with ground midribs, floss sprigs; each lattice
// crossing carries a gold boss with four floss
// petals. Gold and floss areas are kept apart by a narrow ground gap, so each
// weft turns back at its own outline.
//
// Units and conventions. uv is the cloth's surface coordinate in WORLD units:
// uv.x along the weft (u), uv.y along the warp (v). `repeat` = width of one ogival
// compartment (world), the lattice column spacing is repeat/2, the vertical repeat
// latticePeriod·repeat/2. Warp pitch wp = repeat / warps, ground pick pitch
// pp = wp·pickRatio, brocade row pitch rp = pp·brocadePicks. `loft` = thickness of
// the float layer above the ground crowns (world). h is the height above the
// cloth's top mid-surface, 0 ≤ h ≤ hmax.
//
// Spec (SilkBrocadeSpec)                                             default  range
//   warps         warp ends per repeat                                240   [48, 800]
//   pickRatio     ground pick pitch / warp pitch                      1.25  [.6, 2.5]
//   satinEnds     satin repeat n (warp floats n-1 picks)              8     [4, 12]
//   satinStep     satin move (coprime with n for a satin)             3     [1, n-1]
//   groundRelief  warp crown height / wp (0 = flat ground)            .13   [0, .3]
//   bindDepth     warp dip at its binding pick (0..1)                 .7    [0, 1]
//   brocadePicks  ground picks per brocade row                        2     [1, 4]
//   tieEvery      binding interval, warps (float ≤ tieEvery-1 warps)  6     [2, 16]
//   tieStep       tie shift per row, warps (0 = vertical ties)        2     [0, tieEvery-1]
//   tieDepth      float pinch at a tie (fraction of float height)     .3    [0, 1]
//   doubled       groove between the two filé threads of a row        .25   [0, .6]
//   helixAngle    gilt strip angle on the filé, radians               .55   [0, 1.1]
//   helixRelief   strip-edge ridge depth (fraction of float height)   .05   [0, .15]
//   turnIn        length of the rounded turn-in, warps                1.6   [.5, 4]
//   pucker        ground lift around the motif (fraction of float h)  .15   [0, .6]
//   latticeAmp    stem sway A (> .5: neighbouring stems cross)        .55   [0, .8]
//   latticePeriod vertical repeat P in column spacings                3.    [1.5, 6]
//   wander        thread path waviness, thread pitches                .25   [0, 1]
//   footprint     world size of a pixel at the point (0 = full detail) 0    ≥ 0
//   motifOn       1 = brocade motif, 0 = plain satin ground           1     [0, 1]
//   groundColor / weftColor / goldColor / flossColor   sRGB albedos (crimson warp,
//                 darker weft, gilt filé, celadon floss)
//   sheen         strength of the fibre highlight (silkBrocadeSheen)  1     [0, 3]
// `loft` (argument) is clamped to [0, .8·rp].
//
// Result (Brocade; first five fields are the draft's)
//   h        height above the top mid-surface, world units (≤ hmax)
//   motif    float coverage on the face 0..1 (gold + floss; the draft's motif mask)
//   tie      coverage of binding warps lying over a float 0..1
//   thread   crown factor of the top thread 0..1 (0 = groove), for shading
//   tangent  uv direction of the dominant top thread: (0,1) warp, (1,0) weft
//   gold, floss, weft  coverages of gold floats, floss floats and satin binding wefts
//            (grooves between float rows count as the float: their flank is visible)
//   ids      (warp index, ground pick index);  row  brocade row index
//   sdf      motif signed distance (world, < 0 inside gold or floss)
//   region   0 ground, 1 gold area, 2 floss area (from the design, not the weave)
//   fade     row-scale resolve: 1 = float rows resolved, 0 = collapsed to the mean
//   fadeWarp warp-scale resolve (ground satin)
//   lip      bound on |grad h| over uv (world/world);  hmax  bound of h
//   helix    gilt strip phase 0..1 on gold floats;  across  position across the row, -1..1
//   filament lustre of the filament group under uv, -1..1 (irregular per group + its
//            round), already band-limited: 0 once a group (warp/6, pick/5, floss row/14)
//            is under ~.6 footprint, and 0 on gold
//   top      top thread system: 0 satin warp, 1 binding weft, 2 gold filé, 3 floss, 4 tie
//   filamentX position across the filament group -1..1, times the same band limit
//            (facet tilt of the group's own cylinder; 0 when unresolved)
//
// Helpers
//   silkBrocadeBounds(repeat, loft, s) → (lip, hmax) without evaluating the motif
//     (same values as the result fields; for early-outs and step scaling).
//   silkBrocadeFibre(T, n, L, V, width, crownCos)  cylinder-fibre highlight: the
//     reflection of a fibre lies on the cone dot(T,V) = -dot(T,L); `width` is the
//     cone's angular spread, `crownCos` limits it to facets of the visible crown.
//   silkBrocadeSheen(b, s, Tu, Tv, n, L, V)  rgb factor for a light of direction L:
//     warp layers use Tv, floss and binding wefts Tu, gold filé Tu turned by
//     helixAngle about n. Resolved threads take narrow crowns because the geometric
//     normal already carries the crown; unresolved ones (fade / fadeWarp → 0) use
//     the full crown spread, so the sheen collapses to the cloth-scale anisotropic
//     highlight instead of aliasing.
//   silkBrocadeConeDir(T, n, V)  mirror direction on the fibre cone nearest to n
//     (for sampling an environment with silkBrocadeSheen / silkBrocadeLobes).
//   silkBrocadeAlbedo(b, s)  sRGB diffuse colour (per-thread tint, crown shading,
//     filament groups, gilt-strip edges).
//   silkBrocadeLobes(b, s, Tu, Tv, n, L, V)  thread-tangent highlights built on the
//     shared fibre lobes (lib 00_fibre fibreLobes): linear rgb per unit radiance of a
//     light L. Tu/Tv are the weft/warp directions of the cloth AS DRAPED (the caller's
//     surface-mapping derivatives), re-projected on n, so each highlight follows its own
//     thread over relief and folds. Satin warps and binding wefts: silk R + TRT coloured by
//     fibrePigment of their dye (tilt 0, beta .05 resolved .. .085 at cloth scale; flattened
//     floats: narrow crown window, so folds move the sheen); floss: broader, TRT-dominated;
//     gold filé: metallic R only (silkBrocade_metalLobe, Schlick metal Fresnel, beta .08 ..
//     .14) about the wrap direction, wide (round) crown, brighter on the
//     crown of each strip turn, dark in the gaps; no transmission. Resolved filament groups
//     (filament, filamentX) split the silk highlights into filament lines. Supersedes
//     silkBrocadeSheen in the scene (kept, unchanged, for existing callers).
//   silkBrocadeWrapT(s, tu, n)  world direction of the gilt strip (tu turned by helixAngle).
//
// Numerical bounds. Thread profiles are parabolas 1-t² (|d/dt| ≤ 2) and C1
// bumps (1-t²)² (|d/dt| ≤ 1.54) whose support ends exactly at the thread/row/
// column boundary, so every per-thread discrete choice (warp i, pick j, row r,
// tie flag, per-thread variation) is multiplied by a factor that is 0 at that
// boundary; terms that must not vanish there (the packed-warp floor .3·gA, the
// floss ribbon floor) use only continuous inputs. h is therefore continuous and
// is the max of continuous terms; the tie ridge is added on top of the float it
// crosses. The float term is H·T·P·D·X (taper, row profile, tie dip, helix), all
// factors in [0,1], so |∇| ≤ H(|∇T| + sqrt(|P'|² + |D'|²) + |∇X|) (P depends on v,
// D on u only). The motif SDF is built from Lipschitz-≤1.3 pieces (ellipse bound
// (|p/r|-1)·min r, exact vesicas, first-order sinusoid distance divided by its
// slope, arc leaves and the scalloped fruit divided by 1.3), so |∇T| ≤ 2·1.3/(turnIn·wp).
// `lip` = max(ground, floats + tie ridge) + pucker; a caller offsetting a surface by h
// divides by sqrt(1 + lip²) (times its own stretch). Repeat .4, 300 warps, loft
// .45 mm: lip 3.1 at full resolution, 2.85 at a 1.1 mm footprint, .83 at 1 cm;
// .69 with motifOn 0. Footprint fades: warp-scale relief for footprint/wp in
// [.3,.9], row relief for footprint/rp in [.3,.9], helix ridges earlier; masks and
// colours collapse to their area means over the same ranges so they do not alias.
// Recommended STEP_SCALE .8 on max((d - h)/sqrt(1 + lip²), (d - hmax)/stretch).
// Cost: two motif evaluations (row-centre + continuous), each two compartments
// + 4 lattice stems + 1 junction ≈ 35 primitives; 2 vnoise for thread wander.
//
// Changes from the draft. The draft drew star-in-ring decals and squiggles on a
// fract() tile (atan seam, cell-switching), filled them with diagonal hatching,
// and had no ground weave, ties or thread direction. Now: thread-resolved 8-end
// satin ground, row-quantised supplementary weft floats with tie-downs in twill
// order, rounded turn-ins, doubled gilt filé with helix ridges vs ribbon-like
// floss, an ogival pomegranate half-drop design, footprint LOD, and a fibre-cone
// sheen helper. API: `silkBrocade(uv, repeat, loft)` keeps its signature and
// returns the revised default look (footprint 0 = full detail); new overload with
// SilkBrocadeSpec; Brocade keeps h/motif/tie/thread/tangent (tie is now the
// binding-warp coverage, thread a crown factor, tangent the dominant thread
// direction instead of a motif blend) and appends the fields above. `repeat` is
// now the compartment width; loft is clamped to [0, .8·rp] (a float cannot be
// thicker than its row is wide).
//
// Known limitations. Height field: threads have no undercut; the binding warp
// is drawn as a ridge over the float, not as a thread passing under the next
// one. The ground under a float is only pressed down, not rewoven. Float ends
// follow the motif outline continuously in u (they are not snapped to a warp).
// Lattice stem distance is first-order (exact only near the stem). The pucker
// is a smooth lift, not real buckling. Back side of the cloth is not modelled.
// The thread scale is stylised (≈ .75 warps/mm instead of 60-120/cm) so that
// single floats and ties are legible at hand-held close-up distances.
//
// Fibre revision (technique reference: Y. Artiukh, "Cocoon", codevember 2026; original code).
// What transfers to a brocade: highlights along the actual thread curves, per thread system
// (silkBrocadeLobes), filament groups inside each silk thread (filament fields, shading only,
// band-limited), and very little loose fibre. Silk is reeled filament, so a scene that runs
// the shared curve pass (scenes/02_brocade.glsl, FIBRE_PASS 1) adds only sparse broken
// filaments lying along silk floats, frayed weft ends and a few stray filaments at the cut
// edges, anchored through the scene's own drape mapping and this function's h; none on gold.
// Fallback: without the curve pass (FIBRE_PASS 0, gallery, sculpt.glsl bundle) the cloth,
// relief, filament-group shading and thread lobes are unchanged; only the loose fibres are
// absent. Approximations: filament groups are a shading-normal tilt, not geometry (silhouettes
// stay thread-smooth); the gilt strip is a lobe about the wrap direction plus the existing
// helix ridge, not a modelled lamella; the lobes' cloth gains (R .35, TRT 2.4) are fitted by eye.
// =============================================================================

struct SilkBrocadeSpec {
    float warps, pickRatio, satinEnds, satinStep, groundRelief, bindDepth;
    float brocadePicks, tieEvery, tieStep, tieDepth, doubled, helixAngle, helixRelief, turnIn, pucker;
    float latticeAmp, latticePeriod, wander, footprint, motifOn;
    vec3 groundColor, weftColor, goldColor, flossColor;
    float sheen;
};

SilkBrocadeSpec silkBrocadeSpec() {
    return SilkBrocadeSpec(240., 1.25, 8., 3., .13, .7,
                           2., 6., 2., .3, .25, .55, .05, 1.6, .15,
                           .55, 3., .25, 0., 1.,
                           vec3(.30, .018, .035), vec3(.22, .02, .03), vec3(.78, .56, .26), vec3(.52, .62, .47),
                           1.);
}

struct Brocade {
    float h; float motif; float tie; float thread; vec2 tangent;
    float gold; float floss; float weft;
    vec2 ids; float row; float sdf; float region; float fade; float lip; float hmax; float helix; float across; float fadeWarp;
    float filament; float top; float filamentX;
};

// ------------------------------------------------------------------ profiles
float silkBrocade_cr(float t) { t = clamp(t, -1., 1.); return 1. - t * t; }                 // |d/dt| ≤ 2
float silkBrocade_bump(float t) { t = clamp(t, -1., 1.); t = 1. - t * t; return t * t; }    // |d/dt| ≤ 1.54
float silkBrocade_taper(float x) { x = clamp(x, 0., 1.); return x * (2. - x); }              // rounded turn, |d/dx| ≤ 2

// ------------------------------------------------------------------ motif (q = column-spacing units)
float silkBrocade_ell(vec2 p, vec2 r) { return (length(p / r) - 1.) * min(r.x, r.y); }
vec2 silkBrocade_rot(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x + s * p.y, -s * p.x + c * p.y); }
// Pointed leaf (vesica) along +x from the origin, length len, half-width wid (exact).
float silkBrocade_leaf(vec2 p, float len, float wid) {
    p = vec2(abs(p.y), abs(p.x - .5 * len));
    float hl = .5 * len, r = (hl * hl + wid * wid) / (2. * wid), d = r - wid;
    return (p.y - hl) * d > p.x * hl ? length(p - vec2(0., hl)) : length(p - vec2(-d, 0.)) - r;
}

// One ogival compartment centred at c = 0: x = gold, y = floss signed distance.
vec2 silkBrocade_compartment(vec2 c) {
    vec2 a = vec2(abs(c.x), c.y);
    // pomegranate: scalloped gold ring round a ground window lined with floss, gold seeds inside
    vec2 fp = c - vec2(0., .02);
    float fruit = (silkBrocade_ell(fp, vec2(.33, .40)) + .015 * (.5 + .5 * cos(14. * atan(fp.x, fp.y)))) / 1.32;
    float win = silkBrocade_ell(c - vec2(0., -.01), vec2(.205, .265));
    float gold = max(fruit, -win);
    vec2 sp = c - vec2(0., -.01), g = vec2(.1, .095);
    float seed = length(sp - g * floor(sp / g + .5)) - .028;
    gold = min(gold, max(seed, win + .07));
    float lining = abs(win + .03) - .014;
    // three-lobed crown and two side sepals
    float crown = min(length(c - vec2(0., .47)) - .075, length(a - vec2(.12, .43)) - .058);
    crown = min(crown, silkBrocade_leaf(silkBrocade_rot(a - vec2(.16, .38), .45), .2, .035));
    gold = min(gold, crown);
    // gently swaying stem down to the lower crossing
    float sx = (c.x - .03 * sin(c.y * 5.)) / 1.012;
    gold = min(gold, max(abs(sx) - .034, abs(c.y + .86) - .5));
    // crescent of scalloped floss leaves around the fruit, ground midrib
    vec2 lp = a - vec2(0., -.02);
    float R = .565, rl = length(lp);
    float ang = atan(lp.y, max(lp.x, 1e-5));
    float tt = (ang + 1.42) / 2.05;
    float wt = 4. * clamp(tt, 0., 1.) * (1. - clamp(tt, 0., 1.));
    float leaf = (abs(rl - R) - .125 * wt * (1. + .09 * cos(TAU * 6. * tt))) / 1.3;
    leaf = max(leaf, (abs(tt - .5) - .5) * R * 2.05);
    float floss = min(max(leaf, -(abs(rl - R) - .011)), lining);
    // sprigs flanking the crown, small leaves on the stem
    floss = min(floss, silkBrocade_leaf(silkBrocade_rot(a - vec2(.2, .56), .75), .32, .065));
    floss = min(floss, silkBrocade_leaf(silkBrocade_rot(a - vec2(.04, -.8), -.55), .27, .06));
    floss = min(floss, silkBrocade_leaf(silkBrocade_rot(a - vec2(.04, -1.08), -.35), .22, .05));
    return vec2(gold, floss);
}

// Lattice crossing (junction) centred at 0: gold boss, four floss petals.
vec2 silkBrocade_junction(vec2 c) {
    vec2 a = abs(c);
    float gold = length(c) - .085;
    float petal = min(silkBrocade_leaf(vec2(a.y, a.x) - vec2(.1, 0.), .2, .055), silkBrocade_leaf(a - vec2(.11, 0.), .17, .045));
    return vec2(gold, petal);
}

// Design field at q (column-spacing units): x = gold SDF, y = floss SDF.
vec2 silkBrocade_motif(vec2 q, float A, float P) {
    float th = TAU * q.y / P, sn = sin(th), cs = cos(th), k0 = floor(q.x);
    float band = 1e5;
    for (int n = -1; n <= 2; n++) {
        float k = k0 + float(n), sg = mod(k, 2.) < .5 ? 1. : -1.;
        float dx = sg * A * TAU / P * cs;
        band = min(band, abs(q.x - k - sg * A * sn) / sqrt(1. + dx * dx));
    }
    float gold = band - .045, floss = 1e5;
    float j0 = floor(q.x), j1 = q.x - j0 < .5 ? j0 - 1. : j0 + 1.;
    for (int n = 0; n < 2; n++) {
        float j = n == 0 ? j0 : j1;
        float yc = (mod(j, 2.) < .5 ? .75 : .25) * P;
        vec2 c = vec2(q.x - j - .5, mod(q.y - yc + .5 * P, P) - .5 * P);
        vec2 m = silkBrocade_compartment(c);
        vec2 jn = silkBrocade_junction(vec2(c.x, mod(c.y, P) - .5 * P));
        gold = min(gold, min(m.x, jn.x));
        floss = min(floss, min(m.y, jn.y));
    }
    floss = max(floss, .014 - gold);        // ground gap: each weft turns at its own outline
    return vec2(gold, floss);
}

// Bounds that depend only on the arguments (not on uv): x = Lipschitz bound of h over uv
// (world/world, see header), y = upper bound of h. Cheap: callers use them for far-field
// early-outs and step scaling without evaluating the motif.
vec2 silkBrocadeBounds(float repeat, float loft, SilkBrocadeSpec s) {
    float wp = max(repeat, 1e-4) / clamp(s.warps, 8., 4000.);
    float pp = wp * clamp(s.pickRatio, .3, 4.);
    float rp = pp * clamp(floor(s.brocadePicks + .5), 1., 8.);
    float gA = clamp(s.groundRelief, 0., .5) * wp, H = gA + clamp(loft, 0., .8 * rp);
    float Lt = max(s.turnIn, .2) * wp, psi = clamp(s.helixAngle, 0., 1.4);
    float tDepth = clamp(s.tieDepth, 0., 1.), dbl = clamp(s.doubled, 0., .9), hRel = clamp(s.helixRelief, 0., .3);
    float bd = clamp(s.bindDepth, 0., 1.), on = clamp(s.motifOn, 0., 1.);
    float pk = clamp(s.pucker, 0., 1.) * H * on;
    float fp = max(s.footprint, 0.), hp = .25 * rp / max(cos(psi), .3);
    float fw = fallstep(.3, .9, fp / wp), fr = fallstep(.3, .9, fp / rp), fh = fallstep(.3, .9, fp / hp);
    float lG = fw * gA * 1.15 * max(4. / wp + .64 / wp, 4. / pp + 1.72 * bd / pp);
    float lT = 2.6 / Lt;
    float lP = 4. / rp + dbl * 1.54 / .45 * 2. / rp;
    float lD = tDepth * 4. / wp;
    float lX = hRel * fh * (PI / hp * (1. + tan(psi)) + 1.54 / .45 * 2. / rp);
    float lF = 1.06 * H * (lT + fr * (sqrt(lP * lP + lD * lD) + lX));
    float lR = fr * .6 * gA * (4. / (.7 * wp) + 6. / rp + lT);           // tie ridge rides on the float
    float lK = pk * 1.54 / (3. * Lt);
    return vec2(max(lG, on * (lF + lR)) + lK, max(1.105 * gA, on * (1.06 * H + .6 * gA)) + pk);
}
// ------------------------------------------------------------------ main
Brocade silkBrocade(vec2 uv, float repeat, float loft, SilkBrocadeSpec s) {
    float rep = max(repeat, 1e-4);
    float wp = rep / clamp(s.warps, 8., 4000.);
    float pp = wp * clamp(s.pickRatio, .3, 4.);
    float nb = clamp(floor(s.brocadePicks + .5), 1., 8.);
    float rp = pp * nb;
    float gA = clamp(s.groundRelief, 0., .5) * wp;
    float lo = clamp(loft, 0., .8 * rp);
    float H = gA + lo;
    float Lt = max(s.turnIn, .2) * wp;
    float tDepth = clamp(s.tieDepth, 0., 1.), dbl = clamp(s.doubled, 0., .9);
    float hRel = clamp(s.helixRelief, 0., .3), psi = clamp(s.helixAngle, 0., 1.4);
    float pk = clamp(s.pucker, 0., 1.) * H * clamp(s.motifOn, 0., 1.);
    float on = clamp(s.motifOn, 0., 1.);

    // footprint fades (1 = resolved)
    float fp = max(s.footprint, 0.);
    float fw = fallstep(.3, .9, fp / wp);
    float fr = fallstep(.3, .9, fp / rp);
    float hp = .25 * rp / max(cos(psi), .3);                     // gilt strip pitch along the thread
    float fh = fallstep(.3, .9, fp / hp);

    // thread coordinates (warp units, pick units) with gentle path wander
    vec2 w = uv / vec2(wp, pp);
    float wa = max(s.wander, 0.);
    w.x += 2. * wa * (vnoise(vec2(w.y * .021, 3.1)) - .5);
    float offV = 2. * wa * (vnoise(vec2(w.x * .017, 7.7)) - .5);
    w.y += offV;
    float i = floor(w.x), fx = fract(w.x) - .5;
    float j = floor(w.y), fy = fract(w.y) - .5;

    // --- satin ground: warp i binds under picks b + n·m
    float n = clamp(floor(s.satinEnds + .5), 2., 16.), k = floor(s.satinStep + .5);
    float b = mod(k * i, n);
    float dv = mod(w.y - b - .5 + .5 * n, n) - .5 * n;
    float wv = 1. + .3 * (hash11(i * .6181 + 1.37) - .5);
    float bd = clamp(s.bindDepth, 0., 1.);
    // warps packed edge to edge: a common floor (.3, not per-warp, so columns join continuously)
    // plus the crown of this warp, dipping at its binding pick
    float hw = gA * (.3 + .7 * wv * silkBrocade_cr(2. * fx) * (1. - bd * silkBrocade_bump(dv / .9)));
    float hb = 0.;
    for (int a = -1; a <= 1; a++) {
        float ia = i + float(a), r = mod(k * ia - j, n);
        if (r < .5 || r > n - .5) hb = max(hb, silkBrocade_bump((w.x - ia - .5) / 1.5));
    }
    float wj = 1. + .2 * (hash11(j * .7713 + 4.1) - .5);
    float hweft = gA * wj * (.15 + .72 * hb) * silkBrocade_cr(2. * fy);
    float isWeft = hweft > hw ? 1. : 0.;

    // --- design: continuous (for LOD, pucker, ground press) and at the row centre
    float qs = 2. / rep, A = clamp(s.latticeAmp, 0., .9), P = max(s.latticePeriod, .5);
    vec2 mc = on > 0. ? silkBrocade_motif(uv * qs, A, P) / qs : vec2(1e3);
    float rr = floor(w.y / nb), ft = 2. * fract(w.y / nb) - 1.;
    float vRow = ((rr + .5) * nb - offV) * pp;
    vec2 mr = on > 0. ? silkBrocade_motif(vec2(uv.x, vRow) * qs, A, P) / qs : vec2(1e3);
    float tgc = on * silkBrocade_taper(-mc.x / Lt), tfc = on * silkBrocade_taper(-mc.y / Lt);
    float tgr = on * silkBrocade_taper(-mr.x / Lt), tfr = on * silkBrocade_taper(-mr.y / Lt);

    // --- brocade rows: doubled filé / floss, ties in twill order
    float N = clamp(floor(s.tieEvery + .5), 2., 32.);
    float tr = mod(i - floor(s.tieStep + .5) * rr, N);
    float isTie = (tr < .5 || tr > N - .5) ? 1. : 0.;
    float crx = silkBrocade_cr(2. * fx);
    float dip = 1. - tDepth * isTie * crx;
    float rv = 1. - .12 * hash11(rr * .4123 + 9.7);
    float profG = silkBrocade_cr(ft) * (1. - dbl * silkBrocade_bump(ft / .45));
    float profF = silkBrocade_cr(ft);
    float side = ft < 0. ? -1. : 1.;                                  // which of the two filé threads
    float hph = (uv.x - (ft - .5 * side) * .5 * rp * tan(psi)) / hp + .37 * side;
    float helix = fract(hph);
    float hel = 1. - hRel * fh * (.5 + .5 * cos(TAU * hph)) * (1. - silkBrocade_bump(ft / .45));
    float hG = H * (fr * tgr * profG * rv * dip * hel + (1. - fr) * tgc);
    // floss spreads: neighbouring floss picks merge into a ribbon (floor from the continuous mask,
    // dipped only inside the row so it stays continuous across row edges)
    float dipF = 1. - tDepth * isTie * crx * silkBrocade_cr(ft);
    float hF = H * 1.06 * (fr * max(tfr * profF * rv * dip, .62 * tfc * dipF) + (1. - fr) * tfc);
    // tie: the binding warp crosses the (dipped) float as a narrow ridge on top of it, so
    // its slope adds to the float's instead of rising from the ground
    float crow = clamp(1.5 * silkBrocade_cr(ft), 0., 1.);
    float crxT = silkBrocade_cr(2. * fx / .7);
    float tieW = isTie * max(tgr, tfr) * crxT * crow;
    float ridge = fr * tieW * .6 * gA;

    // --- ground: pressed under floats, lifted around the motif
    float cov = max(tgc, tfc);
    float mAll = min(mc.x, mc.y);
    float hg = fw * max(hw, hweft) * (1. - .85 * cov) + pk * silkBrocade_bump(mAll / (3. * Lt));

    float hT = max(hG, hF) + ridge;
    float h = max(hg, hT);

    // --- layers and coverages (collapse to area means when unresolved)
    float topT = (hT >= hg && tieW > .3) ? 1. : 0.;
    float topG = (topT < .5 && hG >= hF && hG >= hg && hG > 0.) ? 1. : 0.;
    float topF = (topT + topG < .5 && hF >= hg && hF > 0.) ? 1. : 0.;
    // grooves between float rows: the visible flank belongs to the neighbouring float
    float gTop = 1. - topG - topF - topT;
    float flG = gTop * smoothstep(.75, .98, tgr), flF = gTop * (1. - flG) * smoothstep(.75, .98, tfr);
    float gold = mix(tgc * (1. - .5 / N), topG + flG, fr);
    float floss = mix(tfc * (1. - .5 / N), topF + flF, fr);
    float tie = mix(cov * .5 / N, topT, fr);
    float ground = max(1. - gold - floss - tie, 0.);
    float weft = ground * mix(.06, isWeft * gTop, fw);

    float thr = topG + topF > .5 ? (topG > .5 ? profG * dip * hel : profF * dip)
              : (topT > .5 ? crxT * crow : (isWeft > .5 ? silkBrocade_cr(2. * fy) : crx));
    thr = flG + flF > .5 ? .3 * fr + .8 * (1. - fr) : mix(.8, thr, topG + topF + topT > .5 ? fr : fw);

    // --- filaments. Reeled silk and floss are bundles of untwisted filaments: across the top thread
    // each filament group gets its own lustre (irregular, plus the round of each group). Band-limited:
    // the variation is gone before a group is a third of the footprint. Gold filé shows its metal
    // strip instead (helix), so it has none.
    float topK = topT > .5 ? 4. : (topG + flG > .5 ? 2. : (topF + flF > .5 ? 3. : (isWeft > .5 ? 1. : 0.)));
    float fph = (fx + .5) * 6., fpitch = wp / 6., fid = i + 307., fres = fw;            // warp, tie warp
    if (topK == 3.) { fph = (ft + 1.) * 7.; fpitch = rp / 14.; fid = rr + 911.; fres = fr; }
    else if (topK == 1.) { fph = (fy + .5) * 5.; fpitch = pp / 5.; fid = j + 101.; }
    float fk = floor(fph);
    float fil = .6 * (2. * hash12(vec2(fk * 1.37 + .5, fid * .113)) - 1.) + .4 * cos(TAU * fph);
    float famp = fallstep(.35, .8, fp / fpitch) * fres * (topK == 2. ? 0. : 1.);
    fil *= famp;

    Brocade o;
    o.h = h;
    o.motif = gold + floss;
    o.tie = tie;
    o.thread = thr;
    o.tangent = gold + floss > ground + tie ? vec2(1, 0) : vec2(0, 1);
    o.gold = gold; o.floss = floss; o.weft = weft;
    o.ids = vec2(i, j); o.row = rr;
    o.sdf = min(mc.x, mc.y);
    o.region = mc.x < 0. ? 1. : (mc.y < 0. ? 2. : 0.);
    o.fade = fr;
    o.fadeWarp = fw;
    vec2 bnd = silkBrocadeBounds(repeat, loft, s);
    o.lip = bnd.x;
    o.hmax = bnd.y;
    o.helix = helix;
    o.across = ft;
    o.filament = fil;
    o.top = topK;
    o.filamentX = (2. * (fph - fk) - 1.) * famp;
    return o;
}

Brocade silkBrocade(vec2 uv, float repeat, float loft) { return silkBrocade(uv, repeat, loft, silkBrocadeSpec()); }

// ------------------------------------------------------------------ shading
// Highlight of a cylindrical fibre with tangent T: the mirror reflections lie on the cone
// dot(T,V) = -dot(T,L); `width` = angular spread of that cone (radians, ≥ .02); the facet
// that reflects (L+V projected normal to T) must lie within the visible crown,
// dot(facet, n) > crownCos (soft by ±.2). Returns a radiance factor (≈ 1 at a peak of width .1).
float silkBrocadeFibre(vec3 T, vec3 n, vec3 L, vec3 V, float width, float crownCos) {
    float tl = dot(T, L), tv = dot(T, V), c = tl + tv, wd = max(width, .02);
    float cone = exp(-.5 * c * c / (wd * wd));
    vec3 Hh = L + V, Hp = Hh - T * dot(Hh, T);
    float hl = length(Hp);
    float az = hl > 1e-4 ? smoothstep(crownCos - .2, crownCos + .2, dot(Hp / hl, n)) : 0.;
    float vis = smoothstep(0., .25, dot(n, L)) * smoothstep(0., .1, dot(n, V));
    return cone * az * vis * sqrt(max(1. - tl * tl, 0.)) * .1 / wd;
}

vec3 silkBrocadeConeDir(vec3 T, vec3 n, vec3 V) {
    vec3 np = n - T * dot(n, T);
    float l = length(np);
    np = l > 1e-4 ? np / l : n;
    return reflect(-V, np);
}

// Linear-light rgb factor of the fibre highlights for one light; Tu = weft (u) direction,
// Tv = warp (v) direction on the surface, n = shading normal, L/V unit vectors.
vec3 silkBrocadeSheen(Brocade b, SilkBrocadeSpec s, vec3 Tu, vec3 Tv, vec3 n, vec3 L, vec3 V) {
    vec3 gC = pow(max(s.groundColor, 0.), vec3(2.2)), wC = pow(max(s.weftColor, 0.), vec3(2.2));
    vec3 auC = pow(max(s.goldColor, 0.), vec3(2.2)), flC = pow(max(s.flossColor, 0.), vec3(2.2));
    float f = b.fade, fW = b.fadeWarp;                                 // row-scale / warp-scale resolve
    float warpCov = max(1. - b.gold - b.floss - b.weft, 0.);         // ground warps + binding warps
    vec3 Tg = normalize(cos(s.helixAngle) * Tu + sin(s.helixAngle) * cross(n, Tu));
    vec3 col = warpCov * mix(vec3(.08), gC * 5., .85) * silkBrocadeFibre(Tv, n, L, V, .09, mix(.45, .9, fW))
             + b.weft * mix(vec3(.08), wC * 5., .85) * silkBrocadeFibre(Tu, n, L, V, .09, mix(.45, .9, fW))
             + b.floss * mix(vec3(.2), flC * 2., .75) * silkBrocadeFibre(Tu, n, L, V, .16, mix(.35, .85, f))
             + b.gold * auC * 3. * silkBrocadeFibre(Tg, n, L, V, .09, mix(.15, .88, f));
    return col * max(s.sheen, 0.);
}

vec3 silkBrocadeAlbedo(Brocade b, SilkBrocadeSpec s) {
    float vw = .86 + .28 * hash11(b.ids.x * .6181 + 1.37) * b.fadeWarp;  // warp-to-warp dye/lustre streaks
    float vp = .9 + .2 * hash11(b.ids.y * .7713 + 4.1) * b.fadeWarp;
    float vr = .88 + .24 * hash11(b.row * .4123 + 9.7) * b.fade;
    float sh = .55 + .45 * b.thread;
    float warpCov = max(1. - b.gold - b.floss - b.weft - b.tie, 0.);
    vec3 c = (warpCov * s.groundColor * vw + b.tie * s.groundColor * vw * .9 + b.weft * s.weftColor * vp) * (1. + .08 * b.filament)
           + b.gold * s.goldColor * mix(vec3(1), vec3(.8, .62, .4), .35 * smoothstep(.55, .95, b.helix) * b.fade) * vr
           + b.floss * s.flossColor * vr * (1. + .1 * b.filament);                 // floss filament groups
    return c * sh;
}

// Metallic reflection off a thin strip wound round a core, as a fibre lobe about the strip's
// direction T: longitudinal Gaussian (beta) on the cone dot(T,V) = -dot(T,L), azimuthal cos(phi/2),
// Schlick-Fresnel of the metal (F0 linear). No transmission, no internal path: a metal is opaque.
vec3 silkBrocade_metalLobe(vec3 T, vec3 L, vec3 V, vec3 F0, float beta) {
    float sI = clamp(dot(L, T), -1., 1.), sR = clamp(dot(V, T), -1., 1.);
    float tI = asin(sI), tR = asin(sR);
    vec3 Lp = L - T * sI, Vp = V - T * sR;
    float cphi = clamp(dot(Lp, Vp) * inversesqrt(max(dot(Lp, Lp) * dot(Vp, Vp), 1e-9)), -1., 1.);
    float chalf = sqrt(.5 + .5 * cphi), cd = max(cos(.5 * (tI - tR)), .25), cI = sqrt(max(1. - sI * sI, 0.));
    vec3 F = F0 + (1. - F0) * pow(1. - cd * chalf, 5.);
    return F * .25 * chalf * fibre_gauss(.5 * (tI + tR), beta) * cI / (cd * cd);
}
// Share of a thread's crown that can show the reflection: the facet that mirrors L into V (L+V
// projected normal to T) must face out of the cloth within the crown: cos(facet, n) above
// `crownCos`, soft by ±`soft`. A round thread (gold filé) shows a wide crown; satin floats and
// floss are flattened ribbons whose facets stay close to the cloth normal, so their window is
// narrow and a fold that turns the cloth about the thread moves the sheen across it.
float silkBrocade_crown(vec3 T, vec3 n, vec3 L, vec3 V, float crownCos, float soft) {
    vec3 Hh = L + V, Hp = Hh - T * dot(Hh, T);
    float hl = length(Hp);
    return hl > 1e-4 ? smoothstep(crownCos - soft, crownCos + soft, dot(Hp / hl, n)) : 0.;
}
float silkBrocade_crown(vec3 T, vec3 n, vec3 L, vec3 V, float crownCos) { return silkBrocade_crown(T, n, L, V, crownCos, .25); }
// World tangent of the gilt strip: the thread axis tu turned about n by the wrap angle.
vec3 silkBrocadeWrapT(SilkBrocadeSpec s, vec3 tu, vec3 n) {
    float psi = clamp(s.helixAngle, 0., 1.4);
    return normalize(cos(psi) * tu + sin(psi) * cross(n, tu));
}

// Thread-tangent highlights (fibreLobes per thread system), linear rgb per unit light radiance.
// Tu, Tv: world directions of the weft and warp on the DRAPED cloth (the caller's surface mapping
// derivatives); both are re-projected on the shading normal n, so every thread takes its tangent
// from its own relief (crowns, binding dips, turn-ins) and from the drape, not from a global axis.
//   satin warp floats   reeled silk, beta .05 resolved .. .085 at cloth scale, R + TRT coloured
//                       by the warp pigment (fibrePigment), tilt 0 (silk has no cuticle scales);
//                       flattened floats: narrow crown window (cos .8-.88)
//   binding wefts       the same silk across the warp, slightly rougher
//   floss floats        untwisted floss spread into a ribbon: broader lobe, coloured TRT
//   gold filé           metal lamella wound on a silk core: metallic R only, along the wrap
//                       direction (helixAngle), beta .08 .. .14, round (wide) crown; brighter at
//                       the crown of each turn, dark in the gaps between turns; no transmission.
// Filament groups (b.filament) break the silk lobes into lines when resolved; unresolved threads
// (fade, fadeWarp -> 0) widen beta and the crown window instead of aliasing.
vec3 silkBrocadeLobes(Brocade b, SilkBrocadeSpec s, vec3 Tu, vec3 Tv, vec3 n, vec3 L, vec3 V) {
    float vis = smoothstep(0., .2, dot(n, L)) * smoothstep(0., .06, dot(n, V));
    if (vis <= 0.) return vec3(0.);
    vec3 tu = normalize(Tu - n * dot(n, Tu)), tv = normalize(Tv - n * dot(n, Tv));
    vec3 gC = pow(max(s.groundColor, 0.), vec3(2.2)), wC = pow(max(s.weftColor, 0.), vec3(2.2));
    vec3 auC = pow(max(s.goldColor, 0.), vec3(2.2)), flC = pow(max(s.flossColor, 0.), vec3(2.2));
    float f = b.fade, fW = b.fadeWarp, fl = b.filament;
    // gains: the single-fibre lobes describe one filament; in a cloth only the top filaments
    // reflect at the surface (kR) while light scattered inside the dyed float leaves coloured from
    // many filaments (kT): silk satin's highlight is the colour of the dye, whitened at its peak
    const float kR = .35, kT = 2.4;
    float warpCov = max(1. - b.gold - b.floss - b.weft, 0.);           // ground warps + binding warps
    // each resolved filament group is its own small cylinder: its facet normal turns across it
    // (filamentX, -1..1 across the group, 0 when unresolved), so the crown window breaks the
    // highlight into filament lines. Warps are crossed along u, wefts and floss along v.
    vec3 nW = normalize(n + .55 * b.filamentX * tu), nU = normalize(n + .55 * b.filamentX * tv);
    float bw = mix(.085, .05, fW);           // reeled, degummed silk: the TRT band (2 beta) is a satin's sheen band
    FibreLobes w = fibreLobes(tv, L, V, fibrePigment(gC, bw), bw, 0.);
    vec3 col = warpCov * silkBrocade_crown(tv, nW, L, V, mix(.8, .88, fW), mix(.16, .1, fW)) * ((1. + .9 * fl) * kR * w.R + (1. + .35 * fl) * kT * w.TRT);
    float bp = mix(.1, .07, fW);
    FibreLobes p = fibreLobes(tu, L, V, fibrePigment(wC, bp), bp, 0.);
    col += b.weft * silkBrocade_crown(tu, nU, L, V, mix(.8, .88, fW), mix(.16, .1, fW)) * ((1. + .9 * fl) * kR * p.R + kT * p.TRT);
    float bf = mix(.15, .1, f);
    FibreLobes q = fibreLobes(tu, L, V, fibrePigment(flC, bf), bf, 0.);
    col += b.floss * silkBrocade_crown(tu, nU, L, V, mix(.72, .8, f), .16) * ((1. + .9 * fl) * .7 * kR * q.R + .6 * (1. + .35 * fl) * q.TRT);
    vec3 tg = silkBrocadeWrapT(s, tu, n);
    float turn = mix(1., 1.35 - 1.1 * smoothstep(.5, .95, b.helix), f);
    // the strip is not a perfect helix (crimp, strip edges, a laid doubled pair), so its lobe is
    // wider than a drawn wire's: beta .08 resolved .. .14 averaged
    col += 2.5 * b.gold * turn * silkBrocade_crown(tg, n, L, V, mix(.1, .6, f)) * silkBrocade_metalLobe(tg, L, V, min(auC * 1.25, vec3(1.)), mix(.14, .08, f));
    return col * vis * max(s.sheen, 0.);
}
