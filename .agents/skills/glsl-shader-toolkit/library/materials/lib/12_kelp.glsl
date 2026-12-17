// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-12-kelp
// =============================================================================
// 12 · kelp — bladderwrack (Fucus vesiculosus) frond: forked strap blade with a
//             thick midrib, thin translucent margins, paired air bladders,
//             warty receptacles, oblique tears, grazing holes, frayed tips
// =============================================================================
// Subject. Of the two candidates (Fucus bladderwrack, Macrocystis giant kelp) a
// Fucus frond gives the stronger hero at table-top scale: the whole organism
// fits in frame (Macrocystis is a 10 m stipe with corrugated 40 cm blades, one
// blade alone reads as "a leaf"), and its unmistakable signs — dichotomous
// forks, a raised midrib, ovoid air bladders in PAIRS either side of the
// midrib, swollen warty receptacles at the tips — are all planform/thickness
// structure the shader can model and the backlight can reveal.
//
// Real structure. The thallus is one leathery sheet: a midrib (≈1–1.5 mm thick,
// ≈2 mm wide, raised on both faces) runs up every branch; the lamina either
// side thins to ≈0.4 mm and to ≈0.2 mm at the margin. Growth is apical and
// the apex splits in two at intervals (dichotomy), so the frond is a binary
// tree of strap internodes 3–8 cm long, 10–20 mm wide, the daughters diverging
// at 30–50° and turning back to run nearly parallel. Old basal parts lose the
// lamina (wave abrasion) and leave the bare midrib as a stipe. Air bladders
// are gas-filled swellings of the lamina — both faces bulge, the tissue runs
// smoothly over them, the wall stays as thin as the lamina so they glow when
// backlit. Fertile tips swell into mucilage-filled receptacles covered in
// conceptacle pores (warts). Damage: tears start at the margin and run
// obliquely inward toward the midrib (the fibres run along the growth axis),
// periwinkles graze round holes, old tips fray. The surface is wet mucilage
// (sharp specular), finely wrinkled along the growth axis, with hair-tufted
// pores (cryptostomata) as pale dots. Pigments (fucoxanthin + chlorophyll)
// absorb blue strongly, so transmitted light is golden-olive through the thin
// margin and dark brown through the midrib.
//
// Plan (lib frame, units: 1 unit = 1/mmPerUnit mm, default 100 mm = 10 cm):
//
//          tip  receptacle (warty, swollen)       z ↑ growth (base at z = -span.y)
//            ╲  ◖◗  ╱ ragged tip                  x → across
//             ╲ ┃┃ ╱                ┃ midrib (thick, raised)
//      tear ▷ ╲┃ ┃╱   ← dichotomy, filleted crotch
//               ┃  (◯┃◯) ← paired bladders, v = ±(midrib + bladder.y)
//               ┃
//               │ ← stipe: lamina worn away, bare midrib
//
// Section across one blade (the thickness field `thick`, rest = 1 → flat underside):
//
//    margin      lamina          midrib        bladder (hollow, wall = lamina)
//     ▁▁▁▁▂▂▂▂▂▂▂▂▂▂▂▂▂▂▄▆██▆▄▂▂▂▂▂╭────╮▂▂▂▂▂▂▂▂▂ ruffle lifts the margin ≥ 0
//    ─────────────────────────────╯────╰─────────  y = -laminaMM/2  (rest plane)
//
// Model. A fixed binary tree of ≤ 15 circular-arc internodes (heap order,
// node i → daughters 2i+1, 2i+2), each an exact arc closest-point query giving
// (dist, s, v). The planform is the smooth union (fillet `.12·span.x`) of
// bands |v| < w(s) cut by tears, holes and tip fray (all exact 2D SDFs:
// uneven capsules, circles, self-normalised noise lines). Continuous scalars
// that every branch shares: dc = distance to the midrib network (min over
// arcs), q = dc / w (0 midrib … 1 margin), and soft-min-weighted s, v, w and
// tangent (weights exp(-(dist_i - dmin)/(.25·span.x))), so nothing switches at
// owner boundaries. The sheet is a slab of half thickness t(q, dc) around a
// mid-surface ym (rest flattening, ruffle ∝ smoothstep(.35,1,q)² so the
// margin is longer than the midline, cup, tear curl) combined with the
// planform as an exact box corner in (e, |y-ym|-t). Bladders (iq ellipsoid,
// lower half shortened by bladderSink and cut flat by `rest`) and receptacles
// (ellipsoid + warts) join with smin fillets: tissue runs up and over them;
// radial wrinkles (cos 8θ via complex powers — no atan seam) ring each bladder
// base. Each bladder is hollow: its gas cavity (bladder offset inward by one
// lamina thickness) is carved from the fused sheet, so the walls are lamina.
// Lift: up to two supports (lift0/1) raise each branch by the support height
// at its own nearest midline point (cross-section stays level), so a branch
// lies on a stone and bridges to the ground with air beneath, while branches
// that do not pass over the stone stay down.
//
// Spec (KelpSpec). Planform sizes are fractions of the blade half-width
// span.x so that the draft call (span = (.255, .89)) stays proportionate;
// thicknesses are in mm (converted with mmPerUnit).        default  [range]
//   mmPerUnit      mm per world unit                         100     [10, 1000]
//   forks          dichotomy levels (tree depth)              3      [0, 3]  (auto-limited, see bounds)
//   forkAngle      angle between daughters, rad (level 1 ×1.4) .8    [0, 1.2]
//   bendBack       fraction of the half-angle turned back     .8     [0, 1.2]
//                  (× .5, .625, .875 at levels 1, 2, 3: the fan keeps opening)
//   sweep          frond-wide curvature, 1/unit               .1     [-1, 1]
//   jitter         internode length/angle irregularity        .3     [0, 1]
//   stipe          bare-midrib fraction of internode 0        .45    [0, .9]
//   midribWidth    midrib Gaussian half-width × span.x        .16    [.05, .4]
//   midribMM       midrib total thickness, mm                 1.3    [laminaMM, 3]
//   laminaMM       lamina total thickness, mm                 .45    [marginMM, 1.5]
//   marginMM       margin total thickness, mm                 .22    [.05, laminaMM]
//   ruffleMM       margin ruffle amplitude at ruffle = 1, mm  1.1    [0, 3]
//   ruffleWave     ruffle wavelength × span.x                 2.6    [.8, 6]
//   cup            margin up-curl × span.x                    .05    [0, .2]
//   rest           1 = underside flat (lying on a surface)    1.     [0, 1]
//   wrinkleMM      longitudinal wrinkle amplitude, mm         .015   [0, .1]
//   bladders       fraction of internodes with a pair         .85    [0, 1]
//   bladderSize    semi-axes (along, across, up) × span.x     (.6,.33,.36) [≥ 0, across ≤ .4]
//   bladderSink    lower/upper semi-axis (seen when rest < 1) 1.     [0, 1]
//   receptacles    fraction of tips that are fertile          .5     [0, 1]
//   receptacleSize semi-axes × span.x                         (1.25,.62,.3)
//   warts          conceptacle relief, mm                     .12    [0, .3]
//   tearDepth      max tear depth, fraction of lamina width   .85    [0, 1]
//   holes          grazing holes per internode at tear = 1    1.     [0, 2]
//   fray           ragged-tip length × span.x at tear = 1     .7     [0, 1.5]
//   curlMM         torn-edge curl height, mm                  .35    [0, 1]
//   lift0, lift1   supports (x, z, height, radius), lib frame (0)    height ≤ .5·radius
//   seed           layout seed                                 0.
// Draft arguments: span = (blade half-width, frond half-length) (> 0);
// ruffle ∈ [0, 1] scales ruffleMM; tear ∈ [0, 1] scales tear count/opening,
// hole count, fray and curl (tear = 0 is an intact frond: no cut is
// evaluated). Every amount accepts exactly 0.
//
// Result (KelpRibbon) — draft fields keep their meaning:
//   d        signed distance (conservative, see bounds)
//   vein     midrib mask 0..1 (Gaussian of dc)       edge   q, 0 midrib … 1 margin
//   bladder  bladder mask 0..1 (smooth, from the smin fillet)
//   thick    tissue thickness along the normal, units (sheet 2t; bladder: two
//            walls 2·lamina; receptacle: half its swollen height, mucilage)
//   body     geometric thickness of the solid at this point, units (for
//            offsetting a ray through the frond)
//   uv       (s from the base along the frond, v signed across), units
//   midrib, margin, receptacle, tear (torn/grazed/frayed edge proximity), pore
//   bladderRim  normalised radius of the nearest bladder footprint (0 centre)
//   tangent  growth direction incl. the lift slope (lib frame)
//   side     +1 upper / -1 lower face        level  dichotomy level (blended)
// Helpers: kelpSpec(), kelpTransmittance(k, n, rd, s) (Beer–Lambert through the
// tissue path thick/|cos|, σ = (1.2, 1.6, 4.0) mm⁻¹ for R,G,B: fucoxanthin and
// chlorophyll absorb blue most, so .25 mm margins pass golden-olive light and
// a 1.3 mm midrib passes dark red-brown), kelpTissueAlbedo(k, s) (front-lit
// colour from the same thickness), kelpLiftAt(c, lift), kelpArc, kelpTaper,
// kelpEllipsoid.
//
// Bounds. Arc queries are exact; |κ| < .05 uses a straight segment (R ≤ 20
// keeps float32 cancellation below 1e-5) and |κ|·L ≤ 2.8 keeps every arc under
// a half turn (the clamp is measured from the arc midpoint, so the atan seam
// lies opposite the arc where both end caps are equidistant: no jump). The
// planform e has |∇e| ≤ 1.1 (w changes slowly; ragged lines and roughened
// tear/hole edges are divided by their own Lipschitz factor). The sheet's
// vertical term |y-ym|-t has slope
//   Lv = max((1+rest)·Lmidrib, Lruffle + 2·cup + Lcurl) + (1+rest)·Lwrinkle + Llift,
// Lmidrib = Δt·.858/midribW (max slope of a Gaussian), Lruffle = A·|(3.04/span.x,
// π/λ)| (ruffle and cup are scaled by (w/span.x)², w/span.x so narrow parts stay
// inside this bound), Lcurl = 3·curl/(.5·span.x), Llift = 1.15·1.54·h/R; the
// sheet is divided by K = 1.1·sqrt(1+Lv²) (default scene ≈ 2.1). Ellipsoids use
// iq's k0(k0-1)/k1 bound, divided by 1.25 (bladders: wrinkle relief and the
// ≤ 13 % arc-coordinate stretch at |v| = span.x) and 1.5 (receptacles: warts).
// Detail (tears, bladders, receptacles) is evaluated only within .1 + .5·span.x
// of a band: beyond that the detail SDF exceeds the sheet by more than its
// fillet radius, so skipping it changes nothing. Culling: node i is skipped when
// its arc's bounding disc (midpoint, radius L/2) lies 2·span.x beyond an upper
// bound of the midrib distance (its blend weight < e^-8, its band and details
// cannot touch the union). Far field: outside the slab [yBot, yTop] or the union
// of grown bounding discs (radius L/2 + 1.6·span.x) by more than .05 the
// slab/disc distance is returned (a lower bound). The tree (≤ 15 arcs) is
// cached in kelpT* globals, rebuilt when span or the layout fields change.
// Recommended STEP_SCALE .9–1 on the raw result; a caller that shears the
// frond onto a height field must also divide by sqrt(1+|∇height|²).
//
// Changes from the draft. The draft was one lobed oak-leaf outline with a
// painted midline, four loose ellipsoid blobs smin'd on top, rectangular
// notches from a thresholded noise (the lipMax = 2 jump) and a constant
// thickness. Now: Fucus frond tree with arc internodes and filleted forks;
// thickness field (midrib/lamina/margin in mm) that drives geometry, albedo
// and transmission; hollow paired bladders that are part of the lamina;
// receptacles; oblique tapered tears with roughened, thinned, paler, curled
// edges, holes, frayed tips; ruffle growing toward the margin; longitudinal
// wrinkles; pores; midline lift over supports. API: KelpSpec + overload
// kelpRibbon(p, span, ruffle, tear, spec); the 4-argument draft call keeps
// compiling and keeps the draft's placement (rest plane .051 above the origin,
// as the draft blade sat), forks auto-limited by the span aspect (1 fork for
// the draft's wide .255 × .89 span). The result keeps d/vein/edge/bladder and
// appends the fields above.
//
// Known limitations. Lift keeps each cross-section level: a blade over a stone
// does not drape sideways around it, and its normal thickness shrinks by
// cos(lift slope) (≤ 30 %). A branch that passes near a support (within its
// radius) but not over it is lifted a little by the smooth support function.
// Branch layout is fixed per seed; at extreme forkAngle/span combinations bands
// of cousins can overlap (would interpenetrate) — the auto-limit only guards
// the aspect. Holes or tears placed in the first ~span.x after a fork can be
// filled by the sibling band. With very wide spans (draft call) the tears are
// scaled with the width and shred the blade into slivers. Receptacles are
// single, not the paired forked kind.
// =============================================================================

struct KelpSpec {
    float mmPerUnit;
    int   forks;
    float forkAngle, bendBack, sweep, jitter, stipe;
    float midribWidth, midribMM, laminaMM, marginMM;
    float ruffleMM, ruffleWave, cup, rest, wrinkleMM;
    float bladders; vec3 bladderSize; float bladderSink;
    float receptacles; vec3 receptacleSize; float warts;
    float tearDepth, holes, fray, curlMM;
    vec4  lift0, lift1;
    float seed;
};

KelpSpec kelpSpec() {
    return KelpSpec(100., 3, .8, .8, .1, .3, .45,
                    .16, 1.3, .45, .22,
                    1.1, 2.6, .05, 1., .015,
                    .85, vec3(.6, .33, .36), 1.,
                    .5, vec3(1.25, .62, .3), .12,
                    .85, 1., .7, .35,
                    vec4(0), vec4(0),
                    0.);
}

struct KelpRibbon {
    float d; float vein; float edge; float bladder;
    float thick, body;
    vec2  uv;
    float midrib, margin, receptacle, tear, pore, bladderRim;
    vec3  tangent;
    float side, level;
};

float kelpHash(float i, float k, float seed) { return hash11(i * 17.13 + k * 3.71 + seed * 101.7 + 4.3); }

// Midline lift over a support L = (x, z, height, radius), lib frame: h·(1 - r²/R²)² inside R
// (C¹ at the foot, max slope 1.54·h/R). Returns (height, d/dx, d/dz).
vec3 kelpLiftAt(vec2 c, vec4 L) {
    if (L.z <= 0. || L.w <= 0.) return vec3(0);
    vec2 d = c - L.xy;
    float u = 1. - dot(d, d) / (L.w * L.w);
    if (u <= 0.) return vec3(0);
    return vec3(L.z * u * u, -4. * L.z * u * d / (L.w * L.w));
}

// Exact closest point on a circular arc (start P0, heading h0 measured from +z toward +x,
// signed curvature k, length L). Returns (distance, s, v signed toward the turning side, heading at s);
// s is extended past the ends along the end tangent (s < 0 before the start, s > L beyond the end).
vec4 kelpArc(vec2 p, vec2 P0, float h0, float k, float L) {
    if (abs(k) < .05) {
        vec2 T = vec2(sin(h0), cos(h0)), N = vec2(cos(h0), -sin(h0));
        vec2 r = p - P0;
        float s = clamp(dot(r, T), 0., L);
        vec2 d = r - T * s;
        return vec4(length(d), s + dot(d, T), dot(d, N), h0);
    }
    float sg = sign(k), ak = abs(k);
    vec2 C = P0 + vec2(cos(h0), -sin(h0)) / k;
    float hm = h0 + k * L * .5;
    vec2 Tm = vec2(sin(hm), cos(hm)), Um = -sg * vec2(cos(hm), -sin(hm));
    vec2 rel = p - C;
    float a = atan(dot(rel, Tm), dot(rel, Um) + 1e-9);
    float hf = .5 * ak * L;
    float s = .5 * L + clamp(a, -hf, hf) / ak;
    float h = h0 + k * s;
    vec2 N = vec2(cos(h), -sin(h));
    vec2 d = p - (C - N / k);
    return vec4(length(d), s + dot(d, vec2(sin(h), cos(h))), dot(d, N), h);
}

// Express the swept discs in axial coordinates along the cut.
float kelpTaper(vec2 p, vec2 pa, vec2 pb, float ra, float rb) {
    vec2 segment = pb - pa;
    float span = length(segment);
    if (span == 0.) return length(p - pa) - max(ra, rb);
    vec2 direction = segment / span;
    vec2 offset = p - pa;
    vec2 local = vec2(dot(offset, vec2(-direction.y, direction.x)), dot(offset, direction));
    return taperedDiscDistance(local, span, ra, rb);
}

// Ellipsoid bound (iq): accurate near the surface, conservative elsewhere.
float kelpEllipsoid(vec3 p, vec3 r) {
    r = max(r, vec3(1e-5));
    float k0 = length(p / r), k1 = length(p / (r * r));
    return k0 * (k0 - 1.) / max(k1, 1e-6);
}

// Blade half-width along the frond (s from the base): bare midrib stipe, widening, gentle taper.
float kelpWidth(float s, float hw, float Lt, float stipeLen, float stipeW, float tear) {
    float g = smoothstep(stipeLen, stipeLen + .22 * Lt, s);
    float w = mix(stipeW, hw, g) * (1. - .14 * s / Lt);
    // worn basal lamina: abraded, uneven (continuous in s)
    w *= 1. - .25 * tear * (1. - g) * vnoise(vec2(s * 8. / hw * .065, 3.1));
    return w;
}

// Branch tree (heap order, node i → daughters 2i+1, 2i+2): start P, heading H (from +z toward +x),
// curvature K, length L, start arc length S0, level Lv, arc midpoint M (bounding disc radius L/2).
// It depends only on span and the layout fields, so it is built once and cached in these globals.
vec2  kelpTP[15], kelpTM[15];
float kelpTH[15], kelpTK[15], kelpTL[15], kelpTS0[15];
int   kelpTN = 0, kelpTForks = 0;
vec4  kelpTKey0 = vec4(-1.), kelpTKey1 = vec4(-1.);

void kelpBuildTree(vec2 span, KelpSpec s) {
    float hw = max(span.x, 1e-3), Lt = 2. * max(span.y, 1e-3);
    // forks limited by the aspect so that sibling bands cannot overlap
    int forks = min(clamp(s.forks, 0, 3), int(floor(log2(max(span.y / hw / 1.6, 1.)))));
    int nNodes = (1 << (forks + 1)) - 1;
    float fr[4] = float[4](.30, .25, .235, .215);       // internode length fractions per level
    float frSum = fr[0] + (forks > 0 ? fr[1] : 0.) + (forks > 1 ? fr[2] : 0.) + (forks > 2 ? fr[3] : 0.);
    for (int i = 0; i < 15; i++) {
        if (i >= nNodes) break;
        int lv = i == 0 ? 0 : (i < 3 ? 1 : (i < 7 ? 2 : 3));
        float jl = 1. + s.jitter * .35 * (kelpHash(float(i), 1., s.seed) - .5);
        float L = Lt * fr[lv] / frSum * jl;
        if (lv == forks) L *= 1.12;                       // tips grow a little longer
        float K;
        if (i == 0) {
            kelpTP[0] = vec2(0., -span.y); kelpTH[0] = 0.; kelpTS0[0] = 0.;
            K = s.sweep;
        } else {
            int par = (i - 1) / 2;
            float side = (i % 2 == 1) ? -1. : 1.;
            float k = kelpTK[par], h0 = kelpTH[par], Lp = kelpTL[par];
            float he = h0 + k * Lp;
            vec2 pe = abs(k) < .05 ? kelpTP[par] + vec2(sin(h0), cos(h0)) * Lp
                                   : kelpTP[par] + (vec2(cos(h0), -sin(h0)) - vec2(cos(he), -sin(he))) / k;
            // first fork opens widest and keeps diverging; deeper forks turn back toward parallel
            float fa = lv == 1 ? 1.4 : 1.;
            float bb = lv == 1 ? .5 : (lv == 2 ? .625 : .875);
            float half_ = .5 * s.forkAngle * fa * (1. + s.jitter * .5 * (kelpHash(float(i), 2., s.seed) - .5));
            kelpTP[i] = pe; kelpTH[i] = he + side * half_; kelpTS0[i] = kelpTS0[par] + Lp;
            K = s.sweep - side * half_ * s.bendBack * bb / L;
        }
        K = clamp(K, -2.8 / L, 2.8 / L);
        kelpTK[i] = K; kelpTL[i] = L;
        float h0 = kelpTH[i], hmid = h0 + K * .5 * L;
        kelpTM[i] = abs(K) < .05 ? kelpTP[i] + vec2(sin(h0), cos(h0)) * .5 * L
                                 : kelpTP[i] + (vec2(cos(h0), -sin(h0)) - vec2(cos(hmid), -sin(hmid))) / K;
    }
    kelpTN = nNodes; kelpTForks = forks;
}

KelpRibbon kelpRibbon(vec3 p, vec2 span, float ruffle, float tear, KelpSpec s) {
    KelpRibbon R;
    float hw = max(span.x, 1e-3), Lt = 2. * max(span.y, 1e-3);
    ruffle = max(ruffle, 0.); tear = clamp(tear, 0., 1.);
    float mm = 1. / max(s.mmPerUnit, 1e-3);
    float tl = .5 * max(s.laminaMM, 0.) * mm;
    float tm = max(.5 * s.midribMM * mm, tl);
    float tmar = min(.5 * max(s.marginMM, 0.) * mm, tl);
    float rest = sat(s.rest);
    float mw = max(s.midribWidth, .02) * hw;
    float rufA = ruffle * max(s.ruffleMM, 0.) * mm;
    float rufL = max(s.ruffleWave, .2) * hw;
    float cupA = max(s.cup, 0.) * hw;
    float curlA = tear * max(s.curlMM, 0.) * mm;
    float wrA = max(s.wrinkleMM, 0.) * mm, wrL = .012 * hw / .065;
    vec3 bS = max(s.bladderSize, vec3(0)) * hw;
    vec3 rS = max(s.receptacleSize, vec3(0)) * hw;
    float wartA = max(s.warts, 0.) * mm;
    float kf = .12 * hw;                         // planform crotch fillet
    float kb = .25 * hw;                         // soft-min blend radius for s, v, w, tangent
    float kfb = .18 * hw, kfr = .2 * hw;         // bladder / receptacle fillets

    // ---- Lipschitz bound of the sheet's vertical term (see header)
    float Lmid = (tm - tl) * .858 / mw;
    float Lruf = rufA * length(vec2(3.04 / hw, PI / rufL));
    float Lcurl = curlA * 3. / (.5 * hw);                 // d(c²)/dcut ≤ 2·1.5/width, width .5·span.x
    float Lwr = wrA * TAU / wrL;
    // lift slope only counts near a support: full within 2·span.x of its disc, fading to 0 at 6·span.x
    // (continuous, so K varies smoothly; a sheet point's foot lies within span.x of it)
    float Ls0 = s.lift0.z / max(s.lift0.w, 1e-3) * sat(1. - (length(p.xz - s.lift0.xy) - s.lift0.w - 2. * hw) / (4. * hw));
    float Ls1 = s.lift1.z / max(s.lift1.w, 1e-3) * sat(1. - (length(p.xz - s.lift1.xy) - s.lift1.w - 2. * hw) / (4. * hw));
    float Lsup = 1.15 * 1.54 * max(Ls0, Ls1);
    float Lv = max((1. + rest) * Lmid, Lruf + 2. * max(s.cup, 0.) + Lcurl) + (1. + rest) * Lwr + Lsup + .05;
    float K = 1.1 * sqrt(1. + Lv * Lv);

    // ---- far field: vertical slab and plan radius (lower bounds)
    float yLift = max(s.lift0.z, 0.) + max(s.lift1.z, 0.);
    float yTop = max(rufA + cupA + curlA + 2. * tm + 2. * wrA, max(bS.z, rS.z + wartA) * 1.05) + yLift + .002;
    float yBot = max(tl, max(bS.z, rS.z + wartA) * 1.05) + .002;
    float slab = max(p.y - yTop, -yBot - p.y);
    float planR = length(p.xz - vec2(0., -span.y)) - (Lt * 1.25 + 2. * hw);
    float far = max(slab, planR);

    // ---- tree layout (cached per span/spec in globals, see kelpBuildTree)
    vec4 key0 = vec4(span, s.forkAngle, s.bendBack), key1 = vec4(s.sweep, s.jitter, s.seed, float(s.forks));
    if (far <= .05 && (key0 != kelpTKey0 || key1 != kelpTKey1)) {
        kelpBuildTree(span, s);
        kelpTKey0 = key0; kelpTKey1 = key1;
    }
    int forks = kelpTForks, nNodes = kelpTN;
    // tighter plan bound: everything of node i (band ≤ span.x, tear mouths, fray splits, receptacle
    // tip) lies within its arc's bounding disc (radius L/2) grown by 1.6·span.x. The same pass gives
    // an upper bound ub on the midrib distance (the arc midpoint lies on the arc) for culling below.
    float ub = 1e5;
    if (far <= .05) {
        float pb = 1e5;
        for (int i = 0; i < 15; i++) {
            if (i >= nNodes) break;
            float dm = length(p.xz - kelpTM[i]);
            pb = min(pb, dm - .5 * kelpTL[i]);
            ub = min(ub, dm);
        }
        far = max(far, pb - 1.6 * hw);
    }
    if (far > .05) {
        R.d = far; R.vein = 0.; R.edge = 1.; R.bladder = 0.; R.thick = 0.; R.body = 0.;
        R.uv = vec2(0); R.midrib = 0.; R.margin = 0.; R.receptacle = 0.; R.tear = 0.; R.pore = 0.;
        R.bladderRim = 1.; R.tangent = vec3(0, 0, 1); R.side = 1.; R.level = 0.;
        return R;
    }
    float stipeLen = sat(s.stipe) * .3 * Lt;
    float stipeW = max(1.25 * mw, .25 * hw);
    // ---- planform union, blended frame, tears, bladders, receptacles
    float dmin = 1e5, wsum = 0., sAcc = 0., vAcc = 0., wAcc = 0., lAcc = 0., yAcc = 0., gAcc = 0.;
    vec2 tAcc = vec2(0);
    float e = 1e5, cut = 1e5;
    float blad = 1e5, rec = 1e5, bRim = 1.;
    for (int i = 0; i < 15; i++) {
        if (i >= nNodes) break;
        float L = kelpTL[i];
        // cull: a branch whose bounding disc lies 8 blend radii beyond an upper bound of the midrib
        // distance has weight < e^-8 and cannot touch the union (its band, cuts, bladders lie inside
        // the disc + 1.6·span.x, and 8·kb = 2·span.x)
        if (length(p.xz - kelpTM[i]) - .5 * L > min(ub, dmin) + 8. * kb) continue;
        vec4 a = kelpArc(p.xz, kelpTP[i], kelpTH[i], kelpTK[i], L);
        float sg = kelpTS0[i] + a.y;
        float wi = kelpWidth(sg, hw, Lt, stipeLen, stipeW, tear);
        float dist = a.x;
        // lift of this branch: support height at its closest midline point (cross-section stays level)
        vec2 Tn = vec2(sin(a.w), cos(a.w)), Nn = vec2(cos(a.w), -sin(a.w));
        vec2 foot = p.xz - a.z * Nn - (a.y - clamp(a.y, 0., L)) * Tn;
        vec3 l0 = kelpLiftAt(foot, s.lift0), l1 = kelpLiftAt(foot, s.lift1);
        float Yi = l0.x + l1.x, Gi = dot(l0.yz + l1.yz, Tn);
        if (dist < dmin) {
            float sc = exp((dist - dmin) / kb);
            wsum *= sc; sAcc *= sc; vAcc *= sc; wAcc *= sc; lAcc *= sc; tAcc *= sc; yAcc *= sc; gAcc *= sc;
            dmin = dist;
        }
        float wt = exp(-(dist - dmin) / kb);
        int lv = i == 0 ? 0 : (i < 3 ? 1 : (i < 7 ? 2 : 3));
        wsum += wt; sAcc += wt * sg; vAcc += wt * a.z; wAcc += wt * wi; lAcc += wt * float(lv);
        tAcc += wt * Tn; yAcc += wt * Yi; gAcc += wt * Gi;

        float ei = dist - wi;
        bool leaf = lv == forks;
        float fi = float(i);
        bool fertile = leaf && kelpHash(fi, 13., s.seed) < s.receptacles;
        if (ei < .1 + .5 * hw) {
            vec2 sv = vec2(a.y, a.z);
            // tears: from the margin obliquely inward toward the midrib, opening toward the base;
            // edges roughened by one noise per branch (amplitude .05·span.x, slope ≤ .32, in the /1.5)
            if (tear > 0.) {
                float rag = .05 * hw * (vnoise(sv * (50. / hw * .065) + fi * 5.1) - .5);
                for (int j = 0; j < 4; j++) {
                    float fj = float(j);
                    float side = j < 2 ? 1. : -1.;
                    if (kelpHash(fi, 20. + fj, s.seed) > tear * .62) continue;
                    // two slots per side ([.12,.42]·L and [.52,.82]·L) so tears on one side never merge
                    float st = L * (.12 + .4 * float(j % 2) + .3 * kelpHash(fi, 30. + fj, s.seed));
                    float wt0 = kelpWidth(kelpTS0[i] + st, hw, Lt, stipeLen, stipeW, tear);
                    float room = max(wt0 - 1.6 * mw, 0.);
                    float dep = room * s.tearDepth * (.5 + .5 * kelpHash(fi, 40. + fj, s.seed));
                    float open = tear * hw * (.22 + .3 * kelpHash(fi, 50. + fj, s.seed));
                    vec2 T = vec2(st + 1.3 * dep, side * (wt0 - dep));
                    vec2 O = vec2(st - .15 * open, side * (wt0 + .15 * hw));
                    open = min(open, .9 * length(O - T));
                    float nd = (kelpTaper(sv, T, O, .0006, open) + rag) / 1.5;
                    ei = max(ei, -nd); cut = min(cut, nd);
                }
                // grazing holes (periwinkle): irregular round, in the lamina
                for (int j = 0; j < 2; j++) {
                    float fj = float(j);
                    if (kelpHash(fi, 60. + fj, s.seed) > .5 * tear * s.holes) continue;
                    float sh = L * (.15 + .7 * kelpHash(fi, 70. + fj, s.seed));
                    float wh = kelpWidth(kelpTS0[i] + sh, hw, Lt, stipeLen, stipeW, tear);
                    float vh = (kelpHash(fi, 80. + fj, s.seed) < .5 ? -1. : 1.) * wh * (.4 + .35 * kelpHash(fi, 90. + fj, s.seed));
                    float rh = hw * (.1 + .16 * kelpHash(fi, 100. + fj, s.seed));
                    float hd = (length(sv - vec2(sh, vh)) - rh + rag) / 1.5;
                    ei = max(ei, -hd); cut = min(cut, hd);
                }
                // frayed old tip: ragged truncation plus two longitudinal splits
                if (leaf && !fertile && s.fray > 0.) {
                    float fl = tear * s.fray * hw;
                    float amp = .55 * fl, fq = 4.2 / hw;
                    float nz = vnoise(vec2(a.z * fq, fi * 7.3 + s.seed));
                    float cutS = L - .35 * fl - amp * nz;
                    float slope = amp * fq * 1.9;
                    float fd = (cutS - a.y) / sqrt(1. + slope * slope);
                    ei = max(ei, -fd); cut = min(cut, fd);
                    for (int j = 0; j < 2; j++) {
                        float fj = float(j);
                        float vk = (fj - .5) * hw * (.7 + .5 * kelpHash(fi, 110. + fj, s.seed));
                        float dl = fl * (1.2 + 1.4 * kelpHash(fi, 120. + fj, s.seed));
                        float sd = kelpTaper(sv, vec2(L - .35 * fl - dl, vk), vec2(L + .3 * hw, vk * 1.4), .0005, .12 * fl + .0005) / 1.15;
                        ei = max(ei, -sd); cut = min(cut, sd);
                    }
                }
            }
            // paired air bladders in the lamina either side of the midrib
            if (s.bladders > 0. && !fertile) {
                if (kelpHash(fi, 5., s.seed) < s.bladders && bS.x > 0. && bS.y > 0. && bS.z > 0.) {
                    float sb = L * (.5 + .25 * (kelpHash(fi, 6., s.seed) - .5));
                    float wb0 = kelpWidth(kelpTS0[i] + sb, hw, Lt, stipeLen, stipeW, 0.);
                    if (wb0 > .7 * hw) {
                        float vb = min(mw * 1.15 + bS.y, wb0 - bS.y - .08 * hw);
                        float lo = bS.z * max(sat(s.bladderSink), .05);
                        float cutY = mix(lo, tl * 1.2, rest);     // resting: flattened contact patch
                        for (int j = 0; j < 2; j++) {
                            float side = j == 0 ? 1. : -1.;
                            vec3 lp = vec3(a.y - sb - side * .04 * bS.x, p.y - Yi, a.z - side * vb);
                            vec3 r = vec3(bS.x, lp.y > 0. ? bS.z : lo, bS.y);
                            float db = max(kelpEllipsoid(lp, r), -lp.y - cutY);
                            if (db < blad * 1.25 + .001 * hw / .065) {
                                vec2 u = lp.xz / vec2(bS.x, bS.y);
                                float ru = length(u);
                                float base = smoothstep(.55, 1., ru) * fallstep(.0, .55, lp.y / bS.z) * smoothstep(.2, .6, ru);
                                if (base > 0.) {
                                    vec2 c = u / max(ru, 1e-4);
                                    c = vec2(c.x * c.x - c.y * c.y, 2. * c.x * c.y);
                                    c = vec2(c.x * c.x - c.y * c.y, 2. * c.x * c.y);
                                    c = vec2(c.x * c.x - c.y * c.y, 2. * c.x * c.y);
                                    db += .0009 * hw / .065 * base * (.5 + .5 * c.x);
                                }
                                db /= 1.25;
                                if (db < blad) { blad = db; bRim = ru; }
                            }
                        }
                    }
                }
            }
            // receptacle: swollen, warty fertile tip
            if (fertile && rS.x > 0. && rS.y > 0. && rS.z > 0.) {
                vec3 lp = vec3(a.y - (L - .55 * rS.x), p.y - Yi, a.z);
                float cutY = mix(rS.z, tl * 1.2, rest);
                float dr = max(kelpEllipsoid(lp, rS.xzy), -lp.y - cutY);
                if (dr - wartA < rec * 1.5) {
                    dr -= wartA * (vnoise(lp * (100. * .065 / hw) + fi * 3.7) - .2);
                    rec = min(rec, dr / 1.5);
                }
            }
        }
        e = smin(e, ei, kf);
    }

    float sB = sAcc / wsum, vB = vAcc / wsum, wB = max(wAcc / wsum, 1e-4);
    float Yb = yAcc / wsum, py = p.y - Yb;
    vec2 tg = tAcc / max(length(tAcc), 1e-6);
    float dYds = gAcc / wsum;
    float dc = dmin;
    float q = sat(dc / wB);

    // ---- thickness and mid-surface
    float tearM = fallstep(0., .3 * hw, cut);                            // torn / grazed edge proximity
    float t = mix(tl, tmar, smoothstep(.55, 1., q));
    t += (tm - tl) * exp(-(dc / mw) * (dc / mw));
    if (wrA > 0. && q > .12) {
        float wr = wrA * sin(TAU * dc / wrL + 2.5 * vnoise(vec2(sB * 9. / hw * .065, 1.7)))
                 * smoothstep(.12, .4, q) * (.25 + .75 * vnoise(vec2(sB * 30. / hw * .065, dc * 90. / hw * .065)));
        t += wr;
    }
    t *= 1. - .35 * tearM;
    float rq = smoothstep(.35, 1., q);
    float curlM = fallstep(0., .5 * hw, cut);
    float wf = sat(wB / hw);
    float rufTerm = 0.;
    if (rufA > 0. && rq > 0. && wf > 0.) {
        float sideS = clamp(vB / (.3 * wB), -1., 1.);
        float ph = TAU * sB / rufL + 1.7 * sideS + 1.3 * vnoise(vec2(sB * 3. / hw * .065, 5.));
        rufTerm = rufA * wf * wf * rq * rq * (.5 + .5 * sin(ph));
    }
    float ym = rest * (t - tl) + rufTerm + cupA * wf * q * q + curlA * curlM * curlM;
    float h = abs(py - ym) - t;
    float rr = .7 * tmar;
    vec2 cc = vec2(e + rr, h + rr);
    float sheet = (length(max(cc, 0.)) + min(max(cc.x, cc.y), 0.) - rr) / K;

    float d = smin(sheet, blad, kfb);
    // hollow bladders: the gas cavity is the bladder offset inward by a wall as thick as the lamina;
    // it is carved from the fused sheet + bladder, so the blade does not cross the cavity
    d = max(d, -(blad + 2. * tl));
    float bm = smoothstep(-.5 * kfb, .5 * kfb, sheet - blad);
    d = smin(d, rec, kfr);
    float rm = smoothstep(-.5 * kfr, .5 * kfr, min(sheet, blad) - rec);

    // cryptostomata: pale pore dots on a jittered grid of the lib plane (radius < half cell: continuous)
    float pore = 0.;
    float poreMask = smoothstep(.2, .35, q) * (1. - bm) * (1. - rm);
    if (poreMask > 0.) {
        vec2 pg = p.xz * (.065 / hw) / .0016;
        vec2 cid = floor(pg), cf = fract(pg) - .5 - .5 * (hash22(cid + s.seed) - .5);
        pore = fallstep(.08, .16, length(cf)) * step(.55, hash12(cid + 7.)) * poreMask;
    }

    R.d = d;
    R.vein = exp(-(dc / mw) * (dc / mw)) * (1. - bm);
    R.edge = q;
    R.bladder = bm * (1. - rm);
    R.midrib = R.vein;
    R.margin = smoothstep(.75, 1., q) * (1. - bm);
    R.receptacle = rm;
    R.tear = tearM * (1. - rm);
    R.pore = pore;
    R.bladderRim = bRim;
    R.uv = vec2(sB, vB);
    R.tangent = normalize(vec3(tg.x, dYds, tg.y));
    R.side = py >= ym ? 1. : -1.;
    R.level = lAcc / wsum;
    float tb = 2. * t;
    R.thick = mix(mix(tb, 2. * tl, bm), .5 * (2. * rS.z), rm);
    float bodyB = (1. + mix(max(sat(s.bladderSink), .05), 0., rest)) * bS.z * sqrt(max(1. - bRim * bRim, 0.));
    R.body = mix(mix(tb, max(bodyB, tb), bm), (2. - rest) * rS.z, rm);
    return R;
}

// Draft entry point. The draft blade's underside sat .051 above its origin (callers subtract .051 to
// rest it on the ground), so the default frond keeps that placement: rest plane at y = .051.
KelpRibbon kelpRibbon(vec3 p, vec2 span, float ruffle, float tear) {
    KelpSpec s = kelpSpec();
    return kelpRibbon(p - vec3(0., .051 + .5 * s.laminaMM / s.mmPerUnit, 0.), span, ruffle, tear, s);
}

// Beer–Lambert transmittance of the tissue along a view ray crossing it with surface normal n.
// thick is the tissue thickness along the normal; the path grows as 1/|cos|.
vec3 kelpTransmittance(KelpRibbon k, vec3 n, vec3 rd, KelpSpec s) {
    float c = max(abs(dot(n, rd)), .22);
    float pathMM = k.thick * s.mmPerUnit / c * mix(1., .35, k.receptacle);
    return exp(-vec3(1.2, 1.6, 4.0) * pathMM);
}

// Front-lit tissue colour (sRGB): thin tissue lets the substrate-lit back scatter through and reads
// golden-olive, thick tissue (midrib, receptacle) dark olive-brown.
vec3 kelpTissueAlbedo(KelpRibbon k, KelpSpec s) {
    float mmT = k.thick * s.mmPerUnit;
    // wet bladderwrack is mid-tone olive-brown (lamina ≈ sRGB .32,.28,.12), greener where thin
    vec3 c = mix(vec3(.22, .165, .07), vec3(.39, .35, .15), exp(-1.4 * mmT));
    c = mix(c, vec3(.36, .32, .14), .55 * k.bladder);                      // bladder walls: thin, olive
    c = mix(c, vec3(.42, .34, .12), .7 * k.receptacle);                    // receptacles: ochre-olive
    c = mix(c, vec3(.58, .52, .36), .55 * k.tear);                         // torn edges: bleached
    c = mix(c, c * 1.12 + .03, .5 * k.pore);
    return c;
}
