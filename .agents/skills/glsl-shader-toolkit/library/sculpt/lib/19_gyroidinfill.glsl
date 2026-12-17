// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-19-gyroidinfill
// FDM (fused-filament) slicing of a solid: perimeters, top/bottom skins and
// sparse infill, all built from real extrusion beads stacked in layers.
//
// Process: the slicer cuts the solid into layers of height h. In every layer
// the nozzle lays `perimeters` concentric loops just inside the outline, fills
// the last `skinLayers` layers under any up/down-facing surface solid with
// lines alternating +-45 degrees, and fills the rest sparsely with an infill
// pattern of given density. Each extruded line is a bead squashed by the
// nozzle into an obround (flat top and bottom where it was pressed onto the
// layer below, rounded sides) of height h and width lineWidth, squeezed a
// little into its neighbours (fuse). Beads of adjacent layers fuse over the
// flat part of their width (the neck); where four beads meet, their rounded
// corners leave a tiny void. The first layer is squashed outward (elephant
// foot) and every perimeter loop starts and stops at the same angle, leaving
// a Z-seam scar down one side.
//
//   section through a wall, 3 perimeters, h = layer height, w = line width
//
//   outside |(‾‾)(‾‾)(‾‾)  infill wall  (‾‾)   <- bead = obround w x h, flat neck
//           |(__)(__)(__)               (__)      to the layers above and below,
//           |(‾‾)(‾‾)(‾‾)               (‾‾)      tiny voids where four beads meet
//            <-- 3 w -->
//
// Entry points
//   gyroidInfillSliced(dh, topD, botD, p, s)   exact slicer model:
//       dh   signed horizontal (in-layer) distance to the part outline at p.y,
//            negative inside (for a prismatic part: its 2D SDF);
//       topD vertical distance from p up to the part's upper surface (>= 0 inside);
//       botD vertical distance from p down to its lower surface (>= 0 inside).
//   gyroidInfill(d, p, n, s)   v2 entry: estimates dh = d / |n.xz| and topD or
//       botD = -d / |n.y| from the solid's SDF d and unit gradient n. Good for
//       smooth solids; at sharp top edges the horizontal depth is unknown and
//       the perimeters stop short of the top (use the sliced entry there).
// Build axis +y, bed at y = 0 (nothing prints below it).
//
// Spec (world units; "0 = off": zero switches the feature off; "> 0 required": a scale)
//   layerHeight      h, > 0 required; lineWidth must be >= h
//   lineWidth        extrusion width (~1.1 .. 1.25 x nozzle), > 0 required
//   perimeters       wall loop count, 0 = no walls .. 6
//   skinLayers       solid layers under top and above bottom surfaces, 0 = no skins .. 8
//   infill           INFILL_GYROID | INFILL_GRID | INFILL_HONEYCOMB | INFILL_LINES
//   density          sparse infill fill fraction, 0 = hollow .. 0.6
//   fuse             bead squeeze-out into neighbours, fraction of h/2 (0 .. 0.4);
//                    smaller = bigger voids, more visible beads in section
//   elephantFoot     outward spread of the first layer, 0 = off
//   seamCenter, seamAngle   the Z-seam lies on the vertical half-plane from
//                    seamCenter (xz) at this angle
//   seamWidth        horizontal width of the seam scar, 0 = no seam
//   seamBlob         outward blob height at the seam (varies per layer), 0 = off
//   relief           (v3, appended) layer-line relief: bead corner radius as a fraction
//                    of h/2; 1 = fully rounded bead sides (deep layer lines), 0 = square
//                    beads (flat walls, no voids)
//
// Result
//   d       distance to the printed part
//   part    PRINT_PERIMETER | PRINT_SKIN | PRINT_INFILL
//   layer   layer index (0 = first layer on the bed)
//   phase   position within the layer, 0 bottom .. 1 top (0.5 = bead equator)
//   wall    perimeter index, 0 = outermost (perimeters only)
//   seam    Z-seam mask 0..1 (v3: on the outer perimeter only)
//   joint   (v3, appended) distance between the nearest and the second-nearest
//           bead (0 on a bead-to-bead boundary): draws the bead outlines on a cut face
//   id      (v3, appended) hash of the nearest bead (per layer, loop or line) 0..1
//
// v3 changes
//   * Beads are squashed obrounds (2D rounded boxes of w x h, corner radius
//     relief * h/2, grown by fuse) instead of stadiums of height h: adjacent
//     layers fuse over a neck of width ~w - h instead of touching at a point,
//     so walls no longer read as strings of pearls.
//   * Gyroid infill: v2 printed the gyroid's contour at each layer's mid-height
//     and measured |g| / |grad_xz g| (clamped at 0.1): shallow walls stepped by
//     more than a bead per layer (separate beads, free tips) and the field had
//     no Lipschitz bound (lip99 1.75). Now the wall is the gyroid sheet itself,
//     |g| / max(|grad g|, 1.6) (|grad g| is 1.41 .. 1.73 on the surface, so the
//     wall is within 13 % of the line width), quantised into layer beads; the
//     family's field is divided by its measured Lipschitz bound 1.17.
//   * Layer existence is quantised: a layer exists only where its mid-plane is
//     inside the part (topD / botD), skins are the last skinLayers layers below
//     the top layer / above the bottom layer, so shell, skin and infill share
//     one z quantisation and the top is a real top layer.
//   * Infill and skins are clipped half a line inside the innermost perimeter so
//     they always fuse into it; with 0 perimeters they stop at the outline.
//   * New sliced entry point (exact horizontal depth); new result fields joint, id.
//     The v2 entry now estimates each evaluated layer's outline at that layer's
//     mid-plane (d - zl n.y), so layers stair-step on slopes and skins/infill are
//     clipped to the layer outline (v2 let them run past it near the poles).
//   * Z-seam: per-layer blob or dent (some loops fall short), mask restricted to
//     the outer loop (v2's angle mask also tinted skins and infill).
//   * Defaults: layerHeight .0125, lineWidth .026 (ratio 2.1, a 0.2 mm layer from
//     a 0.4 mm nozzle), fuse .12, elephantFoot .006, seam .018 / .006, relief .9.
// Supported extremes: as listed; fuse <= 0.4, relief 0..1, density 0..0.6.
// Field: exact distance for perimeters, skins, grid/lines/honeycomb; gyroid
// <= 1.17 Lipschitz corrected. STEP_SCALE 0.8 with the sliced entry; the v2
// entry inherits the d / |n.xz| estimate and wants 0.5.
//
// Cost: two layers (own + nearer neighbour) x (two perimeter loops, two skin
// lines, infill); gyroid 6 sin/cos once per call, 3 hashes. Callers should
// skip the call where dh and the top/bottom distance are beyond 2 lineWidth.

const int INFILL_GYROID = 0;
const int INFILL_GRID = 1;
const int INFILL_HONEYCOMB = 2;
const int INFILL_LINES = 3;

const int PRINT_PERIMETER = 0;
const int PRINT_SKIN = 1;
const int PRINT_INFILL = 2;

struct GyroidInfillSpec {
    float layerHeight, lineWidth; int perimeters, skinLayers;
    int infill; float density, fuse, elephantFoot;
    vec2 seamCenter; float seamAngle, seamWidth, seamBlob;
    float relief;
};

GyroidInfillSpec gyroidInfillSpec() {
    GyroidInfillSpec s;
    s.layerHeight = .0125;  s.lineWidth = .026;  s.perimeters = 3;  s.skinLayers = 4;
    s.infill = INFILL_GYROID;  s.density = .15;  s.fuse = .12;  s.elephantFoot = .006;
    s.seamCenter = vec2(0);  s.seamAngle = 2.4;  s.seamWidth = .018;  s.seamBlob = .006;
    s.relief = .9;
    return s;
}

struct GyroidInfill { float d; int part; float layer, phase, wall, seam, joint, id; };

// Squashed bead: exact 2D distance to a rounded box of half extents
// (w/2, h/2) grown by fuse * h/2, corner radius relief * h/2.
// dh = horizontal distance from the bead centreline, zl = height from the layer mid-plane.
float gyroidInfill_bead(float dh, float zl, GyroidInfillSpec s) {
    float g = .5 * s.layerHeight * s.fuse;
    float rr = .5 * s.layerHeight * clamp(s.relief, 0., 1.);
    vec2 q = abs(vec2(dh, zl)) - vec2(.5 * s.lineWidth + g - rr, .5 * s.layerHeight + g - rr);
    return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - rr;
}

// Distance to the nearest of parallel lines `spacing` apart, at +45 degrees on
// even layers and -45 on odd ones (the slicer's alternating raster); .y = the
// index of that line.
vec2 gyroidInfill_raster(vec2 xz, float layer, float spacing) {
    vec2 dir = vec2(.7071, mod(layer, 2.) < .5 ? .7071 : -.7071);
    float u = dot(xz, dir) / spacing;
    return vec2(abs(fract(u) - .5) * spacing, floor(u));
}

// Horizontal (gyroid: 3D) distance to the nearest infill wall centre. Cell
// sizes follow from density = lineWidth * (wall area per volume). Returns
// (distance, Lipschitz bound of that distance).
vec2 gyroidInfill_sparse(vec3 p, float layer, GyroidInfillSpec s) {
    float w = s.lineWidth;
    if (s.infill == INFILL_GYROID) {
        float a = 3.09 * w / s.density, k = TAU / a;            // gyroid: area/volume = 3.09 / period
        vec3 q = p * k + vec3(.7, 1.9, 2.3), sq = sin(q), cq = cos(q);
        float g = dot(sq, cq.yzx);
        vec3 gr = vec3(cq.x * cq.y - sq.z * sq.x, cq.y * cq.z - sq.x * sq.y, cq.z * cq.x - sq.y * sq.z);
        return vec2(abs(g) / max(length(gr), 1.6) / k, 1.17);
    }
    if (s.infill == INFILL_GRID) {
        float a = 2. * w / s.density;                       // two crossing families every layer
        return vec2(min(gyroidInfill_raster(p.xz, 0., a).x, gyroidInfill_raster(p.xz, 1., a).x), 1.);
    }
    if (s.infill == INFILL_HONEYCOMB) {
        float a = 2. * w / s.density;                       // hex, flat-to-flat a: wall length/area = 2/a
        const vec2 K = vec2(1., 1.7320508);
        vec2 x = p.xz / a, h = .5 * K;
        vec2 ca = mod(x, K) - h, cb = mod(x - h, K) - h;    // nearest centre of two offset lattices
        vec2 c = abs(dot(ca, ca) < dot(cb, cb) ? ca : cb);
        return vec2((.5 - max(dot(c, vec2(.5, .8660254)), c.x)) * a, 1.);
    }
    return vec2(gyroidInfill_raster(p.xz, layer, w / s.density).x, 1.);
}

// Running nearest / second-nearest bead (distance, family, wall, id).
struct GyroidInfill_Best { float d1, d2; int part; float wall, id; };

void gyroidInfill_take(inout GyroidInfill_Best b, float d, int part, float wall, float id) {
    if (d < b.d1) { b.d2 = b.d1; b.d1 = d; b.part = part; b.wall = wall; b.id = id; }
    else b.d2 = min(b.d2, d);
}

// All beads of one layer. u = horizontal depth inside this layer's outline;
// clip = extra outline clip (distance outside the layer's region, or -1e3);
// skin = this layer is a top/bottom skin layer here.
void gyroidInfill_layer(inout GyroidInfill_Best b, vec3 p, float layer, float zl, float u, float clip, bool skin,
                        float seam, GyroidInfillSpec s) {
    float w = s.lineWidth, nP = float(s.perimeters);
    float clipIn = max(nP - .5, 0.) * w;                                      // inner fill reaches half into the last loop
    // Perimeters: loops centred (k + 0.5) w inside the outline, nearest and next.
    // The first layer spreads outward.
    if (s.perimeters > 0) {
        // Seam: most layers leave a blob where the loop's end overlaps its start,
        // some a small dent where it fell short.
        float zit = hash11(layer * 1.37);
        float uu = u + (layer < .5 ? s.elephantFoot : 0.) + seam * s.seamBlob * (zit < .2 ? -.5 : .3 + .7 * zit);
        float k = clamp(floor(uu / w), 0., nP - 1.);
        float o = uu - (k + .5) * w, cp = clip - s.seamBlob - s.elephantFoot;  // loops may bulge past the outline
        gyroidInfill_take(b, max(gyroidInfill_bead(o, zl, s), cp), PRINT_PERIMETER, k, hash12(vec2(layer, k)));
        float k2 = clamp(k + (o > 0. ? 1. : -1.), 0., nP - 1.);
        if (k2 != k) gyroidInfill_take(b, max(gyroidInfill_bead(uu - (k2 + .5) * w, zl, s), cp), PRINT_PERIMETER, k2, hash12(vec2(layer, k2)));
    }
    float c = max(clipIn - u, clip);
    if (skin) {
        // Solid raster: lines one line width apart, the nearest and the next one.
        vec2 rr = gyroidInfill_raster(p.xz, layer, w);
        gyroidInfill_take(b, max(gyroidInfill_bead(rr.x, zl, s), c), PRINT_SKIN, 0., hash12(vec2(layer, rr.y)));
        gyroidInfill_take(b, max(gyroidInfill_bead(w - rr.x, zl, s), c), PRINT_SKIN, 0., hash12(vec2(layer, rr.y + 1.)));
    } else if (s.density > 0.) {
        vec2 sp = gyroidInfill_sparse(p, layer, s);
        float di = gyroidInfill_bead(sp.x, zl, s) / sp.y;
        gyroidInfill_take(b, max(di, c), PRINT_INFILL, 0., hash12(vec2(layer, 7.7)));
    }
}

// Shared driver. sliced: dh / topD / botD given exactly (constant per layer);
// otherwise each layer's outline is estimated at its mid-plane from the solid's
// distance d and unit gradient n.
GyroidInfill gyroidInfill_core(bool sliced, float dh, float topD, float botD, float d, vec3 n, vec3 p, GyroidInfillSpec s) {
    GyroidInfill r;
    float h = s.layerHeight, S = float(s.skinLayers);
    r.layer = floor(p.y / h);
    r.phase = p.y / h - r.layer;
    float zl = (r.phase - .5) * h, side = zl < 0. ? -1. : 1.;
    // Top / bottom layer of this column: the last layer whose mid-plane is inside.
    float tl = floor((p.y + topD) / h - .5), bl = max(ceil((p.y - botD) / h - .5), 0.);

    // Z-seam mask (skipped on the seam axis itself, where the angle is undefined).
    vec2 sp = p.xz - s.seamCenter;
    r.seam = 0.;
    if (s.seamWidth > 0. && dot(sp, sp) > 0.) {
        float da = mod(atan(sp.y, sp.x) - s.seamAngle + PI, TAU) - PI;
        float sa = da * length(sp) / s.seamWidth;
        r.seam = exp(-sa * sa);
    }

    GyroidInfill_Best b;
    b.d1 = 1e3; b.d2 = 1e3; b.part = PRINT_INFILL; b.wall = 0.; b.id = 0.;
    for (int i = 0; i < 2; i++) {
        float L = r.layer + (i == 0 ? 0. : side), z = zl - (i == 0 ? 0. : side * h);
        if (L < 0.) continue;
        if (sliced) {
            if (L < bl || L > tl) continue;                                   // layer not printed here
            gyroidInfill_layer(b, p, L, z, -dh, -1e3, S > 0. && (tl - L < S || L - bl < S), r.seam, s);
        } else {
            // This layer's slice at its mid-plane, to first order: the outline is
            // where dL = 0, walls measured horizontally, skins vertically.
            float dL = d - z * n.y;
            if (dL > s.lineWidth) continue;
            float depthV = -dL / max(abs(n.y), 1e-3);
            bool skin = S > 0. && abs(n.y) > 1e-3 && depthV < S * h;
            gyroidInfill_layer(b, p, L, z, -dL / max(length(n.xz), 1e-3), dL - .5 * h * s.fuse, skin, r.seam, s);
        }
    }
    // Beads of the unevaluated layers (beyond the nearer neighbour) are at least
    // h + |zl| - (h/2)(1 + fuse) away. Where layers differ (raster direction,
    // skins, layer existence near the top / bottom, elephant foot, LINES infill,
    // any estimated outline) the field is capped by that; elsewhere every layer
    // repeats the evaluated ones (up to the per-layer seam blob), so no cap is
    // needed and rays cross the infill cells in long steps.
    float far = h + abs(zl) - .5 * h * (1. + s.fuse);
    float edge = S + 2.;
    bool varies = !sliced || s.infill == INFILL_LINES || tl - r.layer <= edge || r.layer - bl <= edge || r.layer < 3.;
    float dd = varies ? min(b.d1, far) : min(b.d1, max(far, b.d1 - 1.5 * s.seamBlob * r.seam));
    r.d = max(dd, -p.y);                                                    // nothing prints below the bed
    r.part = b.part;
    r.wall = b.wall;
    r.seam *= b.part == PRINT_PERIMETER && b.wall < .5 ? 1. : 0.;           // the scar is on the outer loop only
    r.id = b.id;
    r.joint = b.d2 - b.d1;
    return r;
}

GyroidInfill gyroidInfillSliced(float dh, float topD, float botD, vec3 p, GyroidInfillSpec s) {
    return gyroidInfill_core(true, dh, topD, botD, 0., vec3(0, 1, 0), p, s);
}

GyroidInfill gyroidInfill(float d, vec3 p, vec3 n, GyroidInfillSpec s) {
    return gyroidInfill_core(false, 0., 1e3, 1e3, d, n, p, s);
}
