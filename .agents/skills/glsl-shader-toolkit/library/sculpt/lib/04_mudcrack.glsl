// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-04-mudcrack
// =============================================================================
// 04 · mudCrack — desiccation cracks in a drying mud layer, curled edges, peeling skin
// =============================================================================
// Process. A mud layer of fixed thickness dries on a firm substrate. Shrinkage
// tension is relieved first by a coarse polygonal network of primary cracks that
// run through the whole layer down to the substrate. Each plate keeps drying and
// splits again; every later crack runs until it meets an earlier one, so
// generation 2 terminates on generation 1 (T-junctions) and generation 3 on both,
// each narrower and shallower. All plates keep their top on the same datum (the
// old water-laid surface): plates are never stacked. The top dries faster than
// the base, so each plate dishes slightly, its edges lifting a few mm. The fine
// clay skin on top peels near crack edges into thin curled flakes that stay
// attached on their inner side and lift clear of the plate toward the crack.
// Crack mouths crumble into a small bevel; floors keep a little debris.
//
// Section across one crack (e = distance to the crack centreline):
//
//     curl ↗           flake (thin sheet, attached at e = flakeReach)
//    ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾╭──────╮___
//    plate top (datum 0)‾‾‾‾‾‾╲  ╲  ← bevel (shoulder), slope .35·wallSlope
//                              │     ← steep wall, slope wallSlope
//                              ╰___  ← floor at −D (gen 1: substrate, −thickness)
//
// Geometry is an intersection of half-space-like terms, each a 1-Lipschitz
// signed distance bound (normalised by its own slope): the plate top, and one
// "cut" per generation = union(floor, intersection(steep wall, bevel)). Smooth
// max rounds shoulders (crumble), smooth min rounds floors (floorV); both keep
// the bound. The flake sheet is unioned on. So mudCrackDist() needs no small
// STEP_SCALE: it is a conservative distance (STEP_SCALE .9).
//
// Termination: generation n+1 is a Voronoi pattern re-seeded per generation-n
// cell, so it jumps across a generation-n border; there the older cut is at its
// floor −D_n < −D_{n+1}, so the jump is hidden in the surface, and the field
// term of the younger cut is clamped by the distance to that border (a bound
// that stays valid on both sides).
//
// v3 changes (from v2):
//   · All lengths and heights are in gen-1 cell units (a primary plate is ~1
//     across); h is no longer "height units with D1 = 1". Scale uniformly:
//     world = S · cells. New fields `thickness` (layer = gen-1 crack depth) and
//     `wallSlope` fix the crack proportions instead of the caller's height scale.
//   · Plates no longer stack: v2 added a per-plate dish of up to .8·D1 and depth
//     max'ed shoulder drops, so plates sat in tiers. Now every plate top is the
//     datum + a small edge curl (`curl`, cells).
//   · Crack section = flat/rounded floor + steep wall + small bevel, width and
//     depth by generation (v2: quartic wall, shoulder drop up to 20% of D).
//   · `flake` is now the skin thickness; `flakeCover` the fraction of crack edges
//     whose skin stays down; new `flakeLift`, `flakeReach` shape the curled
//     sheets. Flakes are true overhangs: only mudCrackDist() renders them;
//     mudCrack().h reports the top of the sheet.
//   · `shoulder` = bevel width as a fraction of the mouth half-width; `crumble`
//     = shoulder rounding radius in W; `chip` varies the bevel along the crack.
//   · `pits` are spherical dents (raindrop / gas pits), `pitDepth` their depth.
//   · New entry point mudCrackDist(vec3 p, spec): 3D bound, p.y = height (cells).
//   · New result fields: base (plate-body height, no flake), lift, floor.
//
// Spec (MudCrackSpec) — cells unless noted.                default  supported
//   warp        crack wander, domain warp                  .2       0 .. .3
//   width       gen-1 crack half-width at the mouth         .022     >0 .. .06
//   genScale    cell-size ratio between generations, > 0    2.4      1.8 .. 4
//   falloff     (width, depth) ratio per generation         (.55,.55) 0 (=gen 1 only) .. .8
//   widthVar    along-crack width variation                 .35      0 .. .8
//   floorV      floor-corner rounding, fraction of D        .5       0 .. 1
//   crumble     shoulder rounding radius, in W              .5       0 .. 1.5
//   shoulder    bevel width, fraction of W                  .3       0 .. 1
//   chip        bevel variation along the crack             .5       0 .. 1
//   curl        plate edge lift                             .012     0 .. .03
//   curlVar     curl amplitude variation                    .6       0 .. 1
//   flake       skin (flake) thickness                      .004     0 .. .01
//   flakeCover  fraction of crack edges with skin down      .7       0 .. 1 (1 = no flakes)
//   pits        pit probability per pit cell                .05      0 .. .3
//   pitDepth    pit depth                                   .004     0 .. .012
//   ripple      ripple-mark amplitude                       .0004    0 .. .0015
//   thickness   layer thickness = gen-1 crack depth         .07      0 .. .15
//   wallSlope   steep-wall slope (rise / run), > 0          5        1 .. 8
//   flakeLift   rise of a flake's free end                  .028     0 .. .05
//   flakeReach  flake length from the crack centreline      .09      >0 .. .2
// Every amount accepts 0 (off). thickness 0 leaves a flat (curled) plain.
//
// Result (MudCrack)
//   h      top surface height (cells): plate tops ≈ 0 (+ curl), gen-1 floor −thickness
//   plate  plate id 0..1 (finest plate, bounded by gen 1–2 cracks)
//   gen    generation of the dominant crack here, 1..3
//   edge   distance to the nearest crack centreline (cells)
//   crack  0..1 depth below the datum / thickness
//   lip    0..1 crumbled bevel
//   curl   0..1 plate curl lift;  flake  0..1 peeled skin (sheet lifted / scar)
//   pit    0..1 pit mask;  base  plate-body height (below a flake: the scar)
//   lift   gap between the plate body and the flake sheet bottom
//   floor  0..1 on a crack floor
//
// Cost: 3 voronoi2 + 8 vnoise per call, +1 hash32 for pits. A view of the scene
// at 2400×1800 draws in ~1.1 s (v2 3.3 s).
// Marching: mudCrackDist() is a conservative bound, STEP_SCALE .9. The heightfield
// h has wall slope `wallSlope`·(1 + 3.2·warp); a caller using p.y − h needs to
// divide by sqrt(1 + L²) with that L (mudCrackSlope()).
// =============================================================================

struct MudCrackSpec {
    float warp, width, genScale;
    vec2 falloff;
    float widthVar, floorV, crumble, shoulder, chip;
    float curl, curlVar, flake, flakeCover, pits, pitDepth, ripple;
    float thickness, wallSlope, flakeLift, flakeReach, grain;
};

MudCrackSpec mudCrackSpec() {
    return MudCrackSpec(.2, .022, 2.4, vec2(.55, .55), .35, .5, .35, .18, .5,
                        .012, .6, .004, .7, .05, .004, .0004,
                        .07, 5., .028, .09, .0007);
}

struct MudCrack { float h, plate, gen, edge, crack, lip, curl, flake, pit, base, lift, floor; };

// Bound on |grad e| for the warped Voronoi edge distances (cells per cell).
float mudCrack_Le(MudCrackSpec s) { return 1. + 3.2 * s.warp; }
// Steepest slope of the heightfield h (for callers marching p.y - h).
float mudCrackSlope(MudCrackSpec s) { return s.wallSlope * mudCrack_Le(s); }

float mudCrack_smin(float a, float b, float k) {
    if (k <= 0.) return min(a, b);
    float h = max(k - abs(a - b), 0.) / k;
    return min(a, b) - h * h * k * .25;
}
float mudCrack_smax(float a, float b, float k) { return -mudCrack_smin(-a, -b, k); }

const float MUDCRACK_BEVEL = .35;           // bevel slope / wall slope
const float MUDCRACK_CLIP = .55;            // flake sheets reach to this fraction of W from a crack centreline
const float MUDCRACK_GAP = .0035;           // skin crack between flake chips, cells
const float MUDCRACK_GN = 9.6;              // |grad| bound of the flake-patch noise vnoise(4.5 uv): 1.5 · 4.5 · sqrt 2
const float MUDCRACK_CHIPCURL = .3;         // chip edge-curl reach, fraction of the chip size
const float MUDCRACK_SCAR = .01;            // scar ramp width, cells

// Everything both entry points share.
struct MudCrackCore {
    vec3 e, W, D, k, sh;   // edge distance, mouth half-width, depth, crumble radius, bevel per generation
    vec3 gW, gB;           // gradient bounds of W and of W + sh
    vec3 lim;              // distance bound to the border where each generation's pattern is re-seeded
    float plate, top, curl, fe, w, tk, lift, fclip, nb, kf, debris;
};

MudCrackCore mudCrack_core(vec2 uv, MudCrackSpec s) {
    MudCrackCore c;
    float Le = mudCrack_Le(s);
    // Two warp octaves: the low one bends whole cracks, the faint high one keeps them from looking ruled.
    vec2 w = uv + s.warp * (vec2(vnoise(uv * 1.3), vnoise(uv * 1.3 + 17.)) - .5) * 2.;
    w += .1 * s.warp * (vec2(vnoise(uv * 5.1 + 3.), vnoise(uv * 5.1 + 9.)) - .5);

    vec3 v1 = voronoi2(w, .85), pl = v1;
    c.e = vec3(v1.x, 8., 8.);
    c.lim = vec3(1e3, v1.x / Le, v1.x / Le);
    bool gens = s.falloff.x > 0. && s.falloff.y > 0.;
    if (gens) {
        float g = max(s.genScale, 1e-3);
        vec2 w2 = w * g + v1.z * 31.7;
        pl = voronoi2(w2, .9);
        vec3 v3 = voronoi2(w2 * g + pl.z * 17.3, .9);
        c.e.yz = vec2(pl.x / g, v3.x / (g * g));
        c.lim.z = min(v1.x, c.e.y) / Le;
    }
    c.plate = pl.z;

    float pulse = 1. + s.widthVar * (2. * vnoise(uv * 3.7 + 5.) - 1.);
    vec2 f = s.falloff;
    vec3 fw = vec3(1., f.x, f.x * f.x);
    c.W = s.width * pulse * fw;
    c.D = s.thickness * vec3(1., f.y, f.y * f.y);
    float chunk = vnoise(mat2(31., 22., -22., 31.) * uv * .25);
    c.sh = c.W * s.shoulder * (1. + s.chip * (2. * chunk - 1.));
    // Gen-3 cracks are young and incomplete: where the skin still holds, the mouth
    // closes to a negative width, i.e. the cut stays below the plate top and the
    // crack ends (on an older crack, or in nothing).
    float young = smoothstep(.25, .65, vnoise(uv * 3.1 + 11.));
    float shut = (s.curl + abs(s.ripple)) / (MUDCRACK_BEVEL * max(s.wallSlope, 1e-3)) + .002;
    float w3 = c.W.z, sh3 = c.sh.z;
    c.W.z = mix(-shut, w3, young);
    c.sh.z *= young;
    // Gradient bounds of W and W + sh (the cut terms are normalised with them): pulse noise
    // 1.5·3.7·sqrt2·2 = 15.7, chunk noise 1.5·9.5·sqrt2 = 20, young 1.5/.4·1.5·3.1·sqrt2 = 24.7.
    c.gW = s.width * s.widthVar * 15.7 * fw;
    c.gW.z += (w3 + shut) * 24.7;
    c.gB = c.gW * (1. + s.shoulder * (1. + s.chip)) + max(c.W, 0.) * s.shoulder * s.chip * 40.;
    c.gB.z += sh3 * 24.7;
    c.k = s.crumble * max(c.W, 0.);
    c.kf = s.floorV;
    c.debris = .02 * s.thickness * (vnoise(uv * 30.) - .5);

    // Plate top: datum 0 + dish (edges lift toward the bounding gen-1/2 cracks) + ripple marks.
    c.fe = gens ? min(c.e.x, c.e.y) : c.e.x;
    float amp = 1. - s.curlVar * vnoise(uv * 1.7 + 23.);
    c.curl = amp * exp(-c.fe / .08);
    c.top = s.curl * c.curl;
    if (s.ripple != 0.) c.top += s.ripple * sin(dot(uv, vec2(22., 13.)) + 3. * vnoise(uv * 2.3));

    // Peeling skin. In patches along crack edges (noise n > thr, set by flakeCover; within
    // flakeReach of a gen-1/2 crack) the clay skin (thickness `flake`) has come loose and broken
    // into small polygonal chips (Voronoi of ~1.1·flakeReach, re-seeded per plate) separated by
    // MUDCRACK_GAP. Each chip is a sheet over a scar of depth tk = flake; most curl up, their
    // bottom lifted by `lift`, rising toward the crack (q²) from flakeReach, where they are flush
    // with the intact skin. fclip (<= 0 inside) clips the sheets laterally: patch edge, reach,
    // chip gap, short of each crack's centreline. The scar ramps in over MUDCRACK_SCAR inside
    // the patch edge and the reach (|grad tk| <= flake / MUDCRACK_SCAR), where the sheet covers it.
    c.w = 0.; c.tk = 0.; c.lift = 0.; c.fclip = 1e3; c.nb = 1e3;
    if (s.flake > 0. && s.flakeCover < 1. && s.flakeReach > 0.) {
        float thr = 1. - .85 * (1. - s.flakeCover);
        float n = vnoise(uv * 4.5 + 7.);
        c.fclip = max((thr - n) / MUDCRACK_GN, (c.fe - s.flakeReach) / Le);
        if (c.fclip < .02) {
            // Inside this band the sheet's shape (lift) is extended continuously past the patch edge
            // and the reach, so the clipped sheet term has no false zero set at the clip boundary;
            // the clip terms are capped at .02 so fclip is continuous where the band starts.
            // Lift is continuous across chips (it depends on the chip-border distance e4, which is
            // continuous): each chip dishes up at its own edges, more toward the crack.
            float CS = 1.1 * s.flakeReach, e4 = voronoi2(w / CS + c.plate * 13.1, .9).x * CS;
            float o = (MUDCRACK_GAP - e4) / Le;
            for (int i = 0; i < 3; i++) if (c.e[i] < 7.) {
                float cw = i < 2 ? max(MUDCRACK_CLIP * c.W[i], MUDCRACK_GAP) : MUDCRACK_CLIP * c.W[i];
                o = max(o, min((cw - c.e[i]) / (Le + MUDCRACK_CLIP * c.gW[i]), c.lim[i]));
            }
            c.fclip = max(c.fclip, min(o, .02));
            // The other plate's sheets (re-seeded chips, other lift) lie across a crack.
            c.nb = (c.fe + max(MUDCRACK_CLIP * (c.e.y < 7. ? c.W.y : c.W.x), MUDCRACK_GAP)) / (Le + MUDCRACK_CLIP * c.gW.x);
            float q = sat(1. - c.fe / s.flakeReach);
            float amp = .35 + .65 * vnoise(uv * 9. + 3.);
            c.lift = s.flakeLift * amp * q * q * (.3 + .7 * exp(-e4 / (MUDCRACK_CHIPCURL * CS)));
            if (n > thr && c.fe < s.flakeReach) {
                c.w = 1.;
                c.tk = s.flake * sat(min((n - thr) / MUDCRACK_GN, (s.flakeReach - c.fe) / Le) / MUDCRACK_SCAR);
            }
        }
    }
    return c;
}

// Height-space profile of one generation's cut: floor, steep wall, bevel.
float mudCrack_profile(float e, float W, float D, float sh, float S, float kf) {
    float wall = min(S * (e - W), MUDCRACK_BEVEL * S * (e - W - sh));
    return mudCrack_smax(-D, wall, kf * D);
}

// Distance-bound version: union(floor, wall ∩ bevel), each term normalised by its slope
// (wall slope · (|grad e| + |grad W|)).
float mudCrack_cut(float y, float e, float W, float D, float sh, float S, float Le, float gW, float gB, float kf, float lim) {
    float sb = MUDCRACK_BEVEL * S;
    float steep = (y - S * (e - W)) / sqrt(1. + S * S * (Le + gW) * (Le + gW));
    float bev = (y - sb * (e - W - sh)) / sqrt(1. + sb * sb * (Le + gB) * (Le + gB));
    float d = mudCrack_smin((y + D) / 1.005, max(steep, bev), kf * D);   // 1.005: floor debris slope <= .09
    return min(d, lim);
}

MudCrack mudCrack(vec2 uv, MudCrackSpec s) {
    MudCrackCore c = mudCrack_core(uv, s);
    MudCrack r;
    float S = max(s.wallSlope, 1e-3);
    float base = c.top - c.tk;
    vec3 cp = vec3(8.);
    for (int i = 0; i < 3; i++) {
        if (c.e[i] > 7.) continue;
        cp[i] = mudCrack_profile(c.e[i], c.W[i], c.D[i], c.sh[i], S, c.kf) + (i == 0 ? c.debris : 0.);
        base = mudCrack_smin(base, cp[i], c.k[i]);
    }
    r.base = base;
    r.plate = c.plate;
    r.edge = min(c.e.x, min(c.e.y, c.e.z));
    r.gen = cp.x <= min(cp.y, cp.z) ? 1. : (cp.y <= cp.z ? 2. : 3.);
    r.crack = s.thickness > 0. ? sat(-base / s.thickness) : 0.;
    r.lip = 0.;
    r.floor = 0.;
    for (int i = 0; i < 3; i++) {
        if (c.e[i] > 7. || c.sh[i] <= 0.) continue;
        float dj = .54 * S * c.sh[i];                       // bevel depth (bevel/wall junction)
        float b = sat(1. - abs(-cp[i] - .5 * dj) / (.5 * dj));
        r.lip = max(r.lip, b * fallstep(0., .004, cp[i] - base));
        if (c.D[i] > 0.) r.floor = max(r.floor, smoothstep(.8, .97, -cp[i] / c.D[i]) * fallstep(0., .004, cp[i] - base));
    }
    r.curl = c.curl;
    r.flake = c.w;
    r.lift = c.lift;
    r.h = base;
    if (c.fclip <= 0.) r.h = max(base, c.top + c.lift);                     // top of the flake sheet

    // Pits: one candidate per cell, radius ≤ .3 cell, centre jitter ±.15: the own cell suffices.
    r.pit = 0.;
    if (s.pits > 0. && s.pitDepth > 0.) {
        const float PC = .11;
        vec2 pc = uv / PC, pi = floor(pc);
        vec3 ph = hash32(pi + 3.7);
        if (ph.z < s.pits) {
            float R = PC * (.14 + .14 * hash12(pi + 9.1));
            float dep = min(s.pitDepth, .9 * R) * sat((c.fe - max(s.flakeReach, .05)) / .05);
            float rho = length(pc - pi - .5 - .3 * (ph.xy - .5)) * PC;
            float cap = sqrt(max(R * R - rho * rho, 0.)) - (R - dep);
            r.pit = dep > 0. ? sat(cap / dep) : 0.;
            r.h -= max(cap, 0.);
            r.base -= max(cap, 0.);
        }
    }
    return r;
}

// Conservative signed distance (cells) to the mud for a point p (p.xz = uv, p.y = height).
float mudCrackDist(vec3 p, MudCrackSpec s) {
    float hiTop = s.curl + abs(s.ripple) + s.flakeLift + s.flake + .01;
    if (p.y > hiTop + .1) return p.y - hiTop;
    MudCrackCore c = mudCrack_core(p.xz, s);
    float Le = mudCrack_Le(s), S = max(s.wallSlope, 1e-3);
    // Slope bounds. Top: curl dish (edge distance over .08), its amplitude noise, ripple (|k| = 25.6),
    // scar ramp flake / MUDCRACK_SCAR. Sheet: + lift = flakeLift·amp·q²·chip (see below).
    float Lq = s.flakeReach > 0. ? Le / s.flakeReach : 0.;
    float Ltop = s.curl * (Le / .08 + 3.6 * s.curlVar) + abs(s.ripple) * 30.;
    float Nt = sqrt(1. + Ltop * Ltop);
    float Lb = Ltop + (s.flakeCover < 1. ? s.flake / MUDCRACK_SCAR : 0.);
    float d = (p.y - c.top + c.tk) / sqrt(1. + Lb * Lb);
    for (int i = 0; i < 3; i++) {
        if (c.e[i] > 7.) continue;
        float y = p.y - (i == 0 ? c.debris : 0.);
        d = mudCrack_smax(d, mudCrack_cut(y, c.e[i], c.W[i], c.D[i], c.sh[i], S, Le, c.gW[i], c.gB[i], c.kf, c.lim[i]), c.k[i]);
    }
    // Pits: spheres subtracted from the plate body.
    if (s.pits > 0. && s.pitDepth > 0.) {
        const float PC = .11;
        vec2 pc = p.xz / PC, pi = floor(pc);
        vec3 ph = hash32(pi + 3.7);
        if (ph.z < s.pits) {
            float R = PC * (.14 + .14 * hash12(pi + 9.1));
            float dep = min(s.pitDepth, .9 * R) * sat((c.fe - max(s.flakeReach, .05)) / .05);
            if (dep > 0.) {
                vec2 ctr = (pi + .5 + .3 * (ph.xy - .5)) * PC;
                // centre follows the local top, which is nearly flat away from cracks
                d = max(d, (R - length(vec3(p.x - ctr.x, p.y - c.top - R + dep, p.z - ctr.y))) / Nt);
            }
        }
    }
    // Flake sheet: slab [B, B + flake] above the scar, clipped laterally by fclip. The lateral
    // bounds (fclip, nb) alone would vanish in the air above every clip line and chip gap, so
    // they are combined with the height above the highest any sheet can reach (top + flakeLift;
    // neighbouring tops differ by <= Ltop · lateral distance, hence the normalisation).
    if (c.fclip < 1e2) {
        float V = (p.y - c.top - s.flakeLift - .001) / Nt;
        if (c.fclip >= .02) d = min(d, max(c.fclip, V));
        else {
            float B = c.top - s.flake + c.lift;
            // lift = flakeLift · amp · q² · chip: amp noise |grad| <= 12.4, q² <= 2 Lq, chip edge term .7 Le / (.3 CS)
            float Ls = Ltop + s.flakeLift * (2. * Lq + 12.4 + .7 * Le / (MUDCRACK_CHIPCURL * 1.1 * s.flakeReach));
            float slab = max(B - p.y, p.y - B - s.flake) / sqrt(1. + Ls * Ls);
            d = min(d, min(max(slab, c.fclip), max(c.nb, V)));
        }
    }
    // Crumb relief: a 3D noise on every surface (walls too), ~1/60 cell; |grad| <= grain · 60 · 2.6.
    if (s.grain > 0.) d = (d - s.grain * (vnoise(p * 60.) - .5)) / (1. + s.grain * 156.);
    return d;
}
