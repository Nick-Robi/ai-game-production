// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-06-scales
// 06 scales — imbricated (roof-tile) reptile / fish scales.
//
// Process. Each scale is a keratin plate rooted in the skin at its anchor and
// growing toward the tail. The row in front (toward the head) lies on top: its
// free rear edge covers the roots of the row behind. Each plate is tilted a
// little, so its free edge stands proud of the plate below by about one plate
// thickness; the edge is rounded and casts a shallow shaded slot. Growth rings
// run parallel to the free edge, faint striae fan out from the growth focus
// near the root, and keeled species carry a central ridge.
//
//   side view along the body (head ->, tail <-):
//
//        free edge         free edge         free edge
//     ____---~~~\     ____---~~~\     ____---~~~\                 each plate rises
//  ---  covered   \---  covered   \---  covered   \---            ~1 thickness per row
//                  ^ slot (shallow groove at the foot of the rounded edge)
//
// Model (v3). One continuous height field: h = max over nearby scales of
//   f_i = tilt * (rowY_i - Y)              plate: 0 at the root row line, rising toward the tip
//       + dome + keel + detail             shape, faded out over the covered root third
//       - drop * k(e_i)                    rounded free edge: k = (1 - e/bevel)^2 inside the
//                                          outline's edge band, continued linearly outside
// with e_i the signed outline distance (lattice units, + inside), tilt = rise / P,
// P the row pitch and drop = rise + dome + keel + margin. Because every row's plate is
// exactly `rise` higher than the row behind at the same point, the front row always
// wins inside its outline and the max switches only on the rounded edge walls: the
// field is continuous, there are no voids and no plate can poke through the one in
// front. A shallow slot (undercut x gap) is carved into the lower plate at the foot
// of each exposed edge. Bare skin (h = 0, the root line level) shows only where the
// outlines do not cover the plane.
//
// Lattice. uv.x runs around / across the rows (1 unit = column pitch), uv.y along the
// body toward the head; tips point to -y. Rows are spaced P = L * (1 - overlap) and
// alternate a half-column offset. Scale length L = aspect * width.
// Closed tubes: set `columns` to the integer number of columns around the tube and
// feed uv.x = columns * angle / TAU (any branch cut): the per-scale jitter is hashed
// modulo `columns`, so the lattice closes exactly with whole scales across the seam.
//
// Size gradient. scales(uv, s): scales stay one per cell while the cell grows as
// size(y) = exp(taper * y); the row coordinate is Y = (1 - e^{-taper y}) / taper. This
// is exactly conformal on a tube of radius rho0 * exp(taper * y) (y in column pitches
// at rho0) with a fixed column count, so the taper never cuts a scale. For any other
// radius profile rho(s) along arclength s use scalesLattice(vec2(uv.x, Y), size, s)
// with size = rho(s) / rho0 and Y(s) = integral ds / (TAU * rho(s) / columns): the
// lattice is then conformal on that tube (example: the logistic tail in
// scenes/06_scales.glsl has a closed-form Y). `.h` and `.edge` are multiplied by size.
//
// v3 changes. v2 took a per-cell max of plates that rose from the skin, so their
// walls were vertical cliffs and free edges overhung slots of bare skin; the field
// jumped at every free edge (lip99 2.0, overshoot and holes on a quarter of the image).
// v3 is the continuous imbricated field above. Height fields are now absolute, in
// column pitches (lattice units), multiplied by the local size:
//   rise   = step of the free edge over the plate behind (plate thickness + clearance)
//   dome, keel, ringDepth, striaDepth, undercut = heights in column pitches
//   bevel  = width of the rounded edge band, lattice units (floored at .02 internally,
//            so 0 means "sharpest supported edge", never a discontinuity)
//   gap    = width of the slot at the foot of the edge (0 = no slot)
// New: `columns` (closed-tube wrap), scalesLattice() (caller-mapped lattice),
// scalesBound() (height bound and slope bound), Scales.anchor (winning scale's root
// centre in lattice coords, for pigment patterns).
//
// Spec (supported extremes; amount fields accept exactly 0 = off)
//   shape       0 rounded cycloid, 1 pointed lanceolate, 2 hexagonal; fractions blend   0 .. 2
//   aspect      scale length / width, > 0                                               .7 .. 2
//   width       scale width / column pitch, > 0 (>= ~1.1 leaves almost no bare skin)    .9 .. 1.5
//   overlap     share of a scale's length under the row in front (clamped to .8)       .2 .. .6
//   rise        free-edge step, column pitches (0 = flat mosaic, no imbrication)        0 .. .12
//   dome        cross curvature, column pitches                                         0 .. .06
//   keel        central keel height, column pitches                                     0 .. .05
//   keelWidth   keel half width, share of the scale half width (0 = no keel)            0 .. .4
//   bevel       rounded edge band, lattice units (0 = sharpest: .02)                    0 .. .25
//   undercut    slot depth, column pitches                                              0 .. .03
//   gap         slot width, lattice units                                               0 .. .15
//   rings       growth rings focus -> edge                                              0 .. 10
//   ringDepth   ring ridge height, column pitches                                       0 .. .006
//   striae      radial striae over the half circle                                      0 .. 40
//   striaDepth  striae depth, column pitches                                            0 .. .003
//   jitterSize  per-scale size variation, +- share                                      0 .. .1
//   jitterAngle per-scale rotation about the root, +- radians                           0 .. .12
//   raised      extra tip lift of the rare lifted scales, x rise                        0 .. 1
//   taper       d ln(size) / d uv.y for scales()                                        -.05 .. .05
//   columns     integer columns around a closed tube (0 = open sheet)
//
// Result
//   h        height, column pitches x size, 0 = bare skin at the root line
//   id       per-scale random 0..1 (seam-safe with `columns`); cell = (column, row)
//   local    (across -1..1, root 0 -> tip 1) of the visible scale
//   edge     distance inside the outline to its edge, lattice units x size
//   ring     growth-ring phase (integer steps = rings, 0 at focus)
//   overlap  0..1 slot mask: 1 at the foot of an overlying free edge (shadow, dirt)
//   keel     keel mask 0..1;   size = local size factor
//   anchor   lattice (X, Y) of the visible scale's root centre
//
// Bound. scalesBound(s) = (hmax, lip): h <= hmax * size and |grad h| <= lip in lattice
// units (column pitch = 1). For relief A * h (A = physical column pitch at size 1) on a
// base distance d, return (d - A * h) / sqrt(1 + (lip * m)^2) with m >= 1 the local
// lattice stretch (curvature) and STEP_SCALE <= .9. Defaults: hmax ~ .17, lip ~ 2.9.
//
// Cost: ~3 rows x 2 columns candidates; per candidate 1 hash32, 1 sin/cos pair,
// 2 lengths; rings/striae (1 atan, 2 cos) only inside an outline. No noise.

struct ScalesSpec {
    float shape, aspect, width, overlap;
    float rise, dome, keel, keelWidth;
    float bevel, undercut, gap;
    float rings, ringDepth, striae, striaDepth;
    float jitterSize, jitterAngle, raised;
    float taper;
    float columns;
};

ScalesSpec scalesSpec() {
    ScalesSpec s;
    s.shape = .75; s.aspect = 1.5; s.width = 1.24; s.overlap = .45;
    s.rise = .05; s.dome = .022; s.keel = .03; s.keelWidth = .13;
    s.bevel = .11; s.undercut = .012; s.gap = .07;
    s.rings = 5.; s.ringDepth = .003; s.striae = 24.; s.striaDepth = .0015;
    s.jitterSize = .05; s.jitterAngle = .05; s.raised = .3;
    s.taper = 0.;
    s.columns = 0.;
    return s;
}

struct Scales {
    float h, id;
    vec2  cell, local;
    float edge, ring, overlap, keel, size;
    vec2  anchor;
};

// Outline in the normalised scale frame (x across -1..1, y root -1 .. tip +1),
// signed distance in normalised units, + inside. All three are proper SDFs of
// unit extent, so blending them keeps the free edge well defined.
float scales_outline(vec2 n, float shape) {
    vec2 a = abs(n);
    float cycloid = 1. - length(n);
    float lanceolate = 1.0417 - length(vec2(a.x + .2917, n.y));   // vesica: tips at y=+-1, half width .75
    float hexagon = .866 - max(a.x, .5 * a.x + .866 * a.y);       // pointy-top, circumradius 1
    return mix(mix(cycloid, lanceolate, sat(shape)), hexagon, sat(shape - 1.));
}

// Shared derived quantities: x = L, y = P, z = bevel width, w = drop.
vec4 scales_dims(ScalesSpec s) {
    float L = max(s.aspect * s.width, 1e-3);
    float P = max(L * (1. - clamp(s.overlap, 0., .8)), 1e-3);
    float bw = max(s.bevel, .02);
    float drop = s.rise * (1.25 + s.raised) + s.dome + s.keel + s.ringDepth + .004;
    return vec4(L, P, bw, drop);
}

vec2 scalesBound(ScalesSpec s) {
    vec4 dm = scales_dims(s);
    float L = dm.x, P = dm.y, bw = dm.z, drop = dm.w;
    float hx = max(.5 * s.width * (1. - s.jitterSize), 1e-3);
    float tilt = s.rise / P;
    float hmax = tilt * L * (1. + s.jitterSize) + s.rise * s.raised + s.dome + s.keel + s.ringDepth + .001;
    float kw = max(s.keelWidth, .02);
    float plate = tilt * (1. + 2. * s.raised) + 2. * s.dome / hx + (s.keelWidth > 0. ? 1.6 * s.keel / (kw * hx) : 0.)
                + 3. * PI * s.ringDepth * s.rings / L + 2. * s.striaDepth * s.striae / hx;
    float diff = s.rise * (1. + s.raised) + s.dome + s.keel + s.ringDepth;
    float edge = 2. * sqrt(diff * drop) / bw;
    float groove = s.gap > 0. ? 4. * s.undercut / s.gap : 0.;
    // the steepest plate slopes and the steepest edge walls are not at the same place: the
    // plain sum over-estimates ~2x (measured on tests/06_scales close views); keep a margin
    return vec2(hmax, max(plate, edge) + .3 * min(plate, edge) + .5 * groove);
}

const int SCALES_MAX_CAND = 18;                  // 6 rows x 3 columns: every candidate the loops can visit

Scales scalesLattice(vec2 X, float size, ScalesSpec s) {
    vec4 dm = scales_dims(s);
    float L = dm.x, P = dm.y, bw = dm.z, drop = dm.w;
    vec2 half_ = .5 * vec2(s.width, L);
    float metric = min(half_.x, half_.y);
    float tilt = s.rise / P;
    float szMax = 1. + s.jitterSize;
    float margin = max(.06, s.gap) + .01;                          // falloff below skin beyond this
    // Rows whose outline (+ margin) can reach Y: root row line in [Y - m, Y + L szMax + m].
    float rLo = floor((X.y - margin - .1) / P) + 1.;
    float rHi = floor((X.y + L * szMax + margin + .1) / P);
    // Columns: centre within R of x (half width, rotation sweep of the tip, margin).
    float R = half_.x * szMax + L * szMax * abs(sin(s.jitterAngle)) + margin;
    vec2 focus = vec2(0., -.7);                                    // growth centre, near the root

    Scales o;
    o.h = 0.; o.id = 0.; o.cell = vec2(0); o.local = vec2(0); o.edge = 0.; o.ring = 0.;
    o.overlap = 0.; o.keel = 0.; o.size = size; o.anchor = vec2(0);
    vec3 cand[SCALES_MAX_CAND];                                    // (e, own plate top, unused)
    int m = 0;
    for (int j = 0; j < 6; j++) {
        float row = rLo + float(j);
        if (row > rHi) break;
        float xo = .5 * mod(row, 2.);
        float cLo = ceil(X.x - xo - R), cHi = floor(X.x - xo + R);
        for (int i = 0; i < 3; i++) {
            float col = cLo + float(i);
            if (col > cHi) break;
            vec2 cell = vec2(col, row);
            vec2 hc = vec2(s.columns > 0. ? mod(col, s.columns) : col, row);
            vec3 rnd = hash32(hc + 17.31);
            float sz = 1. + s.jitterSize * (2. * rnd.x - 1.);
            vec2 anchor = vec2(col + xo, row * P);
            vec2 q = rot2(s.jitterAngle * (2. * rnd.y - 1.)) * (X - anchor) / sz;
            vec2 n = vec2(q.x / half_.x, -q.y / half_.y - 1.);
            float on = scales_outline(n, s.shape);
            float e = on * metric * sz;
            float along = .5 + .5 * n.y;
            float nx = clamp(n.x, -1., 1.);

            // plate: exactly `rise` per row, so the row in front always lies higher
            float pl = tilt * (row * P - X.y);
            float lift = s.raised * pow(rnd.z, 6.) * s.rise * sat(along) * sat(along);
            float aw = smoothstep(.1, .6, along);                  // shape fades over the covered root
            float dome = s.dome * (1. - nx * nx) * aw;
            float keel = 0.;
            if (s.keel > 0. && s.keelWidth > 0.) {
                float kx = sat(abs(nx) / s.keelWidth);
                keel = (1. - kx * kx) * (1. - kx * kx) * smoothstep(.15, .75, along);
            }
            float top = pl + lift + dome + s.keel * keel;
            float detail = 0., ringPh = 0.;
            if (e > 0.) {
                // Growth rings: scaled copies of the outline about the focus (outline ~ SDF,
                // so |n-f| / (|n-f| + outline) is the scale factor that puts n on the edge).
                vec2 nf = n - focus;
                float lam = length(nf) / (length(nf) + on);
                ringPh = lam * s.rings;
                float ridge = s.rings > 0. ? .5 + .5 * cos(TAU * ringPh) : 0.;
                float stria = s.striae > 0. ? (.5 + .5 * cos(atan(nf.x, nf.y + 1e-7) * s.striae)   /* atan(0,0) guard at the focus */) * sat(2. * lam) : 0.;
                detail = (s.ringDepth * ridge * ridge * ridge - s.striaDepth * stria) * smoothstep(0., bw, e) * aw;
            }
            // rounded free edge: convex parabola over the band, linear beyond the outline
            float ke = 1. - e / bw;
            float k = e >= bw ? 0. : (e >= 0. ? ke * ke : 1. - 2. * e / bw);
            float f = top + detail - drop * k;
            if (m < SCALES_MAX_CAND) { cand[m] = vec3(e, top, 0.); m++; }
            if (f > o.h) {
                o.h = f; o.id = hash12(hc + 3.7); o.cell = cell; o.local = vec2(n.x, sat(along));
                o.edge = max(e, 0.) * size; o.ring = ringPh; o.keel = keel; o.anchor = anchor;
            }
        }
    }
    // Slot at the foot of every exposed free edge: carved into whatever lies below that
    // edge, weighted by how far the surface sits under the edge's own plate (0 on the
    // plate itself and next to same-row neighbours, 1 on the row behind).
    if (s.undercut > 0. && s.gap > 0.) {
        float g = 0.;
        for (int i = 0; i < SCALES_MAX_CAND; i++) {
            if (i >= m) break;
            float x = -cand[i].x / s.gap;
            if (x <= 0. || x >= 1.) continue;
            float below = sat((cand[i].y - o.h) / max(.6 * s.rise, 1e-3));
            g = max(g, 4. * x * (1. - x) * below);
        }
        o.h -= s.undercut * g;
        o.overlap = g;
    }
    o.h *= size;
    return o;
}

Scales scales(vec2 uv, ScalesSpec s) {
    float k = s.taper;
    float Y = abs(k) < 1e-5 ? uv.y : (1. - exp(-k * uv.y)) / k;
    return scalesLattice(vec2(uv.x, Y), exp(k * uv.y), s);
}
