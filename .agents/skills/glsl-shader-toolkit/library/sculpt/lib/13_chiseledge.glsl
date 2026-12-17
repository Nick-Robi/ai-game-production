// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-13-chiseledge
// 13 · chiselEdge — hard-surface spalling of a stone arris, plus face dressing
// Needs: 12_facetnoise.
//
// Models a dressed ashlar block after handling and weather. Stone breaks
// conchoidally: a blow near an arris (the sharp edge between two dressed faces)
// detaches a flake that bites deep into one face and less into the other, its
// scar a few nearly flat facets. Knocks come in clusters (where the block was
// levered, dropped, rubbed) with clean arris between; their sizes are roughly
// log-distributed — a few big shells, many medium chips, runs of fine crumble.
// A corner, struck from three sides, loses one bigger shell. Every scar is planar,
// so the block stays hard-surface however much it is damaged.
//
//   cross-section through the arris            along the arris (face A view)
//        b = 0 (face B)                        ___________________________
//   ─────────────────╮  <- arris (radius)     |  __     .  ,_      ____   |  polygon flake scars,
//   ─────────────┐   │                        | /  \___/ \/  \/\__/    |  |  chamfer chips, crumble,
//   flake scar ──└\  │  <- crumble            |/  big     chips   medium\_|  clean arris in the gaps
//                  \ │
//                   \│  a = 0 (face A)
//
// Layers, coarse to fine (all only remove stone; all scars are planes):
//   flakes  — strike slots every `flakeLen` along the edge; a slot fires with
//             probability flakeCover x a clustering field along the edge, so strikes
//             bunch up with gaps. Depth D = flake * 2^(-3u): log-distributed over 3
//             octaves. The removed piece is a faceted Hertzian cone: the intersection of
//             7 half-spaces tangent to a cone whose axis leans .55-.79 rad from one
//             face (that face takes the long bite, up to ~5 D, the other ~1-2 D) and
//             which runs out ~4-6 D along the edge: a shallow scalloped dish whose
//             outline on each face is an irregular polygonal arc, never a notch.
//             `ripple`: faint conchoidal rings, only on flakes deeper than flake/2 and
//             only ~1% of D in relief — shading, not shape.
//   chips   — a 45-degree chamfer pushed out by 2-octave facetNoise, stretched along
//             the edge: organic polygonal outline, exactly planar.
//   crumble — the same at 4x the crumble depth in size, half coverage, 1 octave.
//   corner  — chiselBox only: one cone scar per corner, struck along the corner's
//             diagonal (a 7-facet shell, depth .6..1.4 corner), while the edge layers
//             retract linearly within 4 corner of the corner so they do not pile into it.
//
// Removals are combined as ONE union, with a planar fin guard: of all removal fields
// (every flake, chip layer and corner shell reaching p) the two outermost c1 >= c2
// give  cut = max(c1, (c1 + c2) / 2 + fin w).  The extra term is a plane wherever c1
// and c2 are planes, so scars stay planar; w = 1 only where the two removals face each
// other (outward normals > ~100 degrees apart, i.e. the stone between them is a wedge
// sharper than ~80 degrees). There it is positive wherever that stone is thinner than
// ~2 fin, so no knife ridge, inverted wedge or sliver thinner than 2 fin survives
// between intersecting cuts (it becomes a narrow planar bevel). Removals on the same
// side (chips nested in crumble, neighbouring flakes) are never affected. With the
// cone scars and the corner zone such wedges do not arise in normal use; the guard
// is a backstop for large or dense settings.
//
// Face dressing (chiselFace): a drafted margin — a smooth band `draft` wide along
// every arris, sunk `recess` below the field with a 45-degree inner step and faint
// batter lines square to the arris — round a tooled field. The field is either
// claw-tooled or point-dressed, optionally cut by bedding seams. Claw tooling is two
// overlapping layers of strokes: each stroke is a cell `stroke` long and .45 stroke
// wide (the chisel's width) on a staggered, per-row-jittered grid, carrying parallel V
// furrows (one per tooth, pitch `pitch`) along its own direction near `angle`, and
// tapering in at its start, out at its end and at its sides. Overlap = the deeper
// furrow wins (max), so later strokes overcut earlier ones and no cell outline shows.
// The tooling fades out over one stroke width toward the drafted margin.
//
// ChiselEdgeSpec (units = scene length)
//   flake       largest flake depth at the arris (0..~.1 x block size)
//   flakeLen    strike slot spacing along the edge (flake depths are capped at flakeLen / 5)
//   flakeCover  0..1 mean share of slots that fire
//   ripple      0..1 conchoidal ring strength on large flake scars
//   chip        medium chip depth      chipSize  medium chip size   chipCover 0..1
//   crumble     fine arris crumble depth; crumble size is 4x this
//   corner      chiselBox only: corner shell depth (scar runs out ~2-8 corner along each arris)
//   seed
//   arris       (v3) radius of the un-chipped arris, chiselBox only (0 = knife sharp)
//   fin         (v3) minimum stone thickness / 2 that may survive between two cuts
//   bed         (v3) chiselBox only: 0..1 depth scale of the spalling on the four bottom
//               (bed) arrises; 1 = like every other arris, 0 = intact. A block set on a
//               bed joint keeps its bottom arrises nearly whole.
// ChiselFaceSpec
//   draft, recess  margin band width and how far it is sunk below the field
//   pitch, tooth   claw tooth spacing and furrow depth
//   stroke         stroke length (strokes are .45 x as wide)
//   angle          dominant stroke direction (rad, face uv)
//   claw           0..1 blend point-dressing -> claw tooling; chiselBox instead makes each
//                  face fully one or the other, claw-tooled with this probability
//   pock           point-chisel pock depth
//   flaw           0..1 probability that a bed carries an open seam; beds 6 strokes apart
//   seed
//   Zero-safety (0 = feature off): flake, flakeCover, ripple, chip, chipCover, crumble,
//   corner, arris, fin, bed, draft, recess, tooth, claw, pock, flaw.
//   > 0 required: flakeLen, chipSize, pitch, stroke.
//   Supported extremes (block half size B): flake <= .15 B, chip <= .08 B, crumble <=
//   .02 B, corner <= .2 B, arris <= .02 B, fin <= .01 B; tooth <= .3 pitch, recess <=
//   .5 draft.
// Result (Chisel)
//   d       distance        chip    0..1 surface is a break, not a dressed face
//   depth   how far the surface lies below the dressed face (= removal depth on a scar)
//   fresh   0..1 per scar: 1 = recent break (pale), 0 = old (weathered)
//   id      0..1 per scar / per stroke
//   tool    0..1 tool-mark phase (claw: across the furrow, .5 = floor; pocks: radius)
//   cavity  0..1 how deep in a furrow / pock / seam (dust collects here)
//   margin  1 on the drafted margin, 0 in the tooled field (continuous across the step)
//   flaw    0..1 inside a bedding seam
// Cost: chiselEdge = 5 slots x (1 hash33 + 1 vnoise) + 7 hash33 per firing slot +
//   facetNoise 2 oct + 1 oct (15 hash13), all skipped beyond the layers' reach.
//   chiselBox evaluates only the 3 edges, 3 faces and 1 corner of the point's octant.
//   chiselFace = 2 x (1 hash32 + 1 hash12) for strokes and/or 2 hash32 (pocks).
// Marching: every plane is divided by its own gradient norm (chips by 1 + k|grad h|,
//   constant per facet, so the chip surface is unchanged); the corner-zone ramp adds
//   <= .5 to every edge-layer gradient and those values are scaled by 1 / 1.5; the fin
//   term averages two such fields (norm <= 1). Tooling: furrow flank slope = 4 tooth /
//   (.9 pitch); use STEP_SCALE <= 1 / sqrt(1 + (4.4 tooth / pitch)^2) (.8 for tooth =
//   .13 pitch).
//
// v3 changes
//   * Flakes are faceted Hertzian cones (shallow scalloped dishes); v2's 2 closers + fan
//     planes cut triangular notches and pyramids.
//   * Removals are fused (see above): the v2 max of independent cuts left fins, knife
//     ridges and inverted wedges where cuts met, worst at corners.
//   * Corners: v2 deepened all three edge layers toward a corner (+ a knock plane), so
//     three spall systems intersected there; now the edge layers retract within
//     4 corner of the corner and a single cone shell removes the corner.
//     `extra` in chiselEdge may now be negative (retract); it must stay linear in p.
//   * chiselBox has a rounded arris (`arris`) where it is not chipped and a `bed` scale
//     for its bottom arrises.
//   * Claw tooling rewritten: two overlapping layers of tapered strokes in bands of
//     varying direction instead of cells filled edge to edge (which tiled as a square
//     stamp); fades at the margin; the margin mask is continuous; batter lines fainter.
//     The tooling field is continuous (v2 had steps).
//   * ChiselEdgeSpec gains `arris`, `fin` and `bed` (appended; defaults .002, .002, 1).

struct ChiselEdgeSpec {
    float flake; float flakeLen; float flakeCover; float ripple;
    float chip; float chipSize; float chipCover;
    float crumble; float corner; float seed;
    float arris; float fin; float bed;
};
ChiselEdgeSpec chiselEdgeSpec() { return ChiselEdgeSpec(.06, .25, .5, .3, .03, .15, .5, .006, .05, 0., .002, .002, 1.); }

struct ChiselFaceSpec {
    float draft; float recess; float pitch; float tooth; float stroke; float angle;
    float claw; float pock; float flaw; float seed;
};
ChiselFaceSpec chiselFaceSpec() { return ChiselFaceSpec(.06, .002, .006, .0009, .06, .7, .8, .002, 0., 0.); }

struct Chisel { float d; float chip; float depth; float fresh; float id; float tool; float cavity; float margin; float flaw; };
struct ChiselFace { float h; float tool; float cavity; float margin; float flaw; float id; };

const float CHISEL_STRETCH = 1.8;      // chips are elongated along the arris
const float CHISEL_BITE_MAX = 6.;      // farthest reach of a flake or corner scar, in its depths
const float CHISEL_CLUSTER = 5.;       // clustering wavelength along the edge, slots
const float CHISEL_FLAW_DEPTH = 4.;    // seam depth in tooth depths
const float CHISEL_FLAW_WIDTH = .4;    // seam half width in tooth pitches
const float CHISEL_BATTER = .5;        // margin batter-line spacing in tooth pitches
const float CHISEL_BATTER_DEPTH = .06; // margin batter-line depth in tooth depths
const float CHISEL_CORNER_ZONE = 4.;   // edge layers retract within this many `corner` of a corner
const float CHISEL_CORNER_RAMP = .5;   // retraction per unit length toward the corner
const int   CHISEL_CONE_PLANES = 7;
const float CHISEL_STROKE_W = .45;     // stroke width / stroke length

// Accumulator of removal fields: the two outermost values, their outward gradients (in
// the caller's frame; only their mutual angle is used) and the owner of the first.
struct ChiselEdge_Cuts { float c1; float c2; vec3 g1; vec3 g2; float id; float fresh; };

void chiselEdge_add(inout ChiselEdge_Cuts k, float v, vec3 g, float id, float fresh) {
    if (v > k.c1) { k.c2 = k.c1; k.g2 = k.g1; k.c1 = v; k.g1 = g; k.id = id; k.fresh = fresh; }
    else if (v > k.c2) { k.c2 = v; k.g2 = g; }
}

// Union of all removals with the planar fin cut (see header). The fin term only acts
// between removals that face each other (outward normals more than ~100 degrees apart:
// the stone between them is a wedge of < 80 degrees, i.e. a fin or knife ridge), so
// nested removals on the same side of an arris (chips inside crumble) never notch it.
// fin = 0: plain union.
float chiselEdge_fuse(ChiselEdge_Cuts k, float fin) {
    if (k.c2 < -1e8 || fin <= 0.) return k.c1;
    float w = smoothstep(.15, .5, -dot(k.g1, k.g2));
    return max(k.c1, .5 * (k.c1 + k.c2) + fin * w);
}

// Hertzian cone scar. A blow drives a cone-shaped crack into the stone; the piece it
// frees is approximated by the intersection of CHISEL_CONE_PLANES half-spaces tangent to
// that cone: plane i leans by beta_i from the cone axis' normal plane toward direction
// theta_i round the axis. x: position in an orthonormal frame with the strike at the
// origin; ax: unit axis pointing out of the stone; t1: unit, normal to ax (the direction
// in which the scar runs out longest, with lean bAlong; across it the lean is bAcross).
// D: depth of the scar below the strike along the axis. Every plane has a unit normal,
// so the min is an exact-or-under-estimating distance.
// Returns (cut, unit normal of the binding plane).
vec4 chiselEdge_cone(vec3 x, vec3 ax, vec3 t1, float D, float bAlong, float bAcross, vec3 seed) {
    vec3 t2 = cross(ax, t1);
    vec4 cut = vec4(1e9, ax);
    for (int i = 0; i < CHISEL_CONE_PLANES; i++) {
        vec3 g = hash33(seed + float(i) * 7.31);
        float th = TAU * (float(i) + .7 * (g.x - .5)) / float(CHISEL_CONE_PLANES);
        float c = cos(th), sn = sin(th);
        float beta = mix(bAlong, bAcross, sn * sn) * (.85 + .3 * g.y);
        vec3 u = cos(beta) * ax + sin(beta) * (c * t1 + sn * t2);
        float P = dot(u, x) + D * (.9 + .2 * g.z);
        if (P < cut.x) cut = vec4(P, u);
    }
    return cut;
}

// Large flakes along the edge: one Hertzian cone scar per firing strike slot.
// x = coordinate along the edge. The scar runs out at most 1.1 D / sin(.85 * .21) = 6.1 D
// along the edge and 1.1 D / sin(.2) = 5.5 D into a face; D <= flakeLen / 5, so a scar
// stays within 1.3 slots of its strike, which sits within .15 slot of its slot centre:
// the five slots round x cover every scar that can reach x.
void chiselEdge_flakes(float a, float b, float x, float extra, float norm, mat3 F, ChiselEdgeSpec s, inout ChiselEdge_Cuts acc) {
    float k0 = floor(x / s.flakeLen);
    for (int j = -2; j <= 2; j++) {
        float k = k0 + float(j);
        vec3 h = hash33(vec3(k, s.seed, 3.7));
        float cluster = smoothstep(.35, .65, vnoise(vec2(k / CHISEL_CLUSTER, s.seed)));
        if (h.x >= s.flakeCover * 2. * cluster) continue;               // strikes bunch, with gaps
        float u = fract(h.x * 17.31);
        float D = min(s.flake * exp2(-3. * u), .2 * s.flakeLen);         // log-distributed depth
        float dx = x - s.flakeLen * (k + .5 + .3 * (h.z - .5));
        // Axis tilted .55-.79 rad from one face's normal: that face takes the long bite.
        float phi = mix(.55, .785, fract(h.y * 2.));
        vec2 ab = h.y < .5 ? vec2(cos(phi), sin(phi)) : vec2(sin(phi), cos(phi));
        vec4 cn = chiselEdge_cone(vec3(a, b, dx), vec3(ab, 0.), vec3(0., 0., 1.), D, .21, .3, vec3(k, s.seed, 9.2));
        float cut = cn.x;
        // Conchoidal rings, large flakes only, ~1% of D: shading, not shape.
        float big = smoothstep(.5, .8, D / s.flake);
        if (big > 0. && s.ripple > 0.) {
            float r = length(vec3(a, b, dx));
            cut += s.ripple * big * .012 * D * sin(TAU * r / (.5 * D) + 6. * h.z) * fallstep(0., 3. * D, r);
        }
        chiselEdge_add(acc, (cut + extra) * norm, F * cn.yzw, h.y, step(.5, fract(h.x * 31.7)));
    }
}

// Planar chips: a 45-degree chamfer pushed out by piecewise-linear noise. Each chip
// plane is divided by its own gradient bound (1 + k |grad h|, constant per facet):
// the zero set — the chip surface — is unchanged and the field stays a distance bound.
// Returns (cut, id).
vec2 chiselEdge_chips(float a, float b, vec3 q, float extra, float depth, float size, float cover, int octaves, float seed) {
    FacetNoiseSpec n = facetNoiseSpec();
    n.scale = 1. / size; n.octaves = octaves; n.gain = .45; n.seed = seed;
    FacetNoise f = facetNoise(q, n);
    float k = depth / cover;
    return vec2(((a + b) * .70710678 + extra + k * (f.h - 1. + cover)) / (1. + k * length(f.grad)), f.id);
}

// All removal layers of one edge, added to the accumulator. norm scales every value
// (pass 1 / (1 + |grad extra|) so a ramped `extra` keeps the field a distance bound);
// F maps the edge frame (a, b, along t) to the accumulator's frame.
void chiselEdge_cuts(float a, float b, vec3 p, vec3 t, float extra, float norm, mat3 F, ChiselEdgeSpec s, inout ChiselEdge_Cuts acc) {
    float reach = max(CHISEL_BITE_MAX * s.flake, 1.5 * max(s.chip, s.crumble)) + 2. * max(extra, 0.);
    if (min(a, b) < -reach) return;                                      // no layer reaches this far from the arris
    float x = dot(p, t);
    vec3 q = p - (1. - 1. / CHISEL_STRETCH) * x * t;                     // chips stretched along the edge
    vec3 gc = F * vec3(.70710678, .70710678, 0.);                        // chamfer normal (chips, crumble)
    // A layer whose depth or coverage is 0 is switched off: skip it rather than build
    // a D/D flake slope, a 1/size noise scale or a depth/cover slope from zero.
    if (s.flake > 0. && s.flakeCover > 0. && s.flakeLen > 0.) chiselEdge_flakes(a, b, x, extra, norm, F, s, acc);
    if (s.chip > 0. && s.chipSize > 0. && s.chipCover > 0.) {
        vec2 ch = chiselEdge_chips(a, b, q, extra, s.chip, s.chipSize, s.chipCover, 2, s.seed);
        chiselEdge_add(acc, ch.x * norm, gc, ch.y, 1.);                  // chips: recent knocks
    }
    if (s.crumble > 0.) {
        vec2 cr = chiselEdge_chips(a, b, q, extra, s.crumble, 4. * s.crumble, .5, 1, s.seed + 7.);
        chiselEdge_add(acc, cr.x * norm, gc, cr.y, 1.);
    }
}

// a, b: distances to the two faces meeting at the edge (perpendicular planes give exact
// planar scars); p: position; t: unit edge direction; extra: spall depth added here
// (> 0 deepens, < 0 retracts; must be piecewise linear in p, e.g. a ramp, to keep
// scars planar).
Chisel chiselEdge(float a, float b, vec3 p, vec3 t, float extra, ChiselEdgeSpec s) {
    Chisel r = Chisel(max(a, b), 0., 0., 0., 0., 0., 0., 0., 0.);
    ChiselEdge_Cuts k = ChiselEdge_Cuts(-1e9, -1e9, vec3(0), vec3(0), 0., 0.);
    chiselEdge_cuts(a, b, p, t, extra, 1., mat3(1), s, k);
    float cut = chiselEdge_fuse(k, s.fin);
    if (cut > r.d) { r.d = cut; r.id = k.id; r.fresh = k.fresh; }
    r.depth = max(0., -max(a, b));
    r.chip = smoothstep(0., max(.5 * s.crumble, 1e-6), r.depth);
    return r;
}

// One layer of claw strokes. Returns (depth, tool phase, id); depth is continuous.
// Rows of strokes are bands across the face: each band has its own stroke length
// (.75..1.25 stroke), stagger and direction (+-.17 rad), each stroke a further +-.06 rad,
// its own start / run-out and depth, and 12% of the strokes were never struck.
vec3 chiselFace_strokes(vec2 uv, float layer, ChiselFaceSpec s) {
    float ang = s.angle + (layer > .5 ? .3 : 0.);                        // the second pass crosses the first
    vec2 w = rot2(-ang) * uv / (s.stroke * vec2(1., CHISEL_STROKE_W)) + layer * vec2(.5, .5);
    float row = floor(w.y);
    vec3 rh = hash32(vec2(row, s.seed + 3. + 11. * layer));
    w.x = w.x / (.75 + .5 * rh.y) + rh.x;                                // band: stroke length and stagger
    vec2 cell = vec2(floor(w.x), row), c = w - cell;                    // c: 0..1 along / across the stroke
    vec3 h = hash32(cell + s.seed + 29. * layer);
    if (h.z < .12) return vec3(0., .5, h.x);                             // a few gaps: not every stroke struck
    float dir = ang + (rh.z - .5) * .35 + (h.x - .5) * .12;              // band + stroke travel direction
    float pitch = s.pitch * (.9 + .2 * rh.z);
    float ph = fract(dot(uv, vec2(-sin(dir), cos(dir))) / pitch + h.y * 7.);
    float groove = max(0., 1. - 4. * abs(ph - .5));                      // V furrow, flat land between
    // Tapered stroke: bites in, runs out at a random point, soft sides.
    float c0 = .2 * fract(h.y * 5.3), c1 = .55 + .45 * fract(h.x * 3.7);
    float env = smoothstep(c0, c0 + .15, c.x) * fallstep(c1 - .3, c1, c.x) * smoothstep(0., .25, c.y) * fallstep(.75, 1., c.y);
    return vec3(s.tooth * (.55 + .45 * h.z) * env * groove, ph, h.x);
}

// Drafted margin, tooled field and seams for one flat face; f.h <= 0 is the cut depth.
// uv: face coordinates, uv.y across the bedding (pass flaw = 0 for faces parallel to
// the beds). rim: distance to the face's boundary along u and along v (>= 0 inside).
ChiselFace chiselFace(vec2 uv, vec2 rim, ChiselFaceSpec s) {
    float r = min(rim.x, rim.y);
    float field = s.recess > 0. ? linstep(s.draft, s.draft + 2. * s.recess, r) : step(s.draft, r);   // 1:2 draft step
    ChiselFace f = ChiselFace(0., 0., 0., 1. - field, 0., 0.);
    // Margin: sunk, smooth, faint batter lines square to the nearest arris.
    f.tool = fract((rim.y < rim.x ? uv.x : uv.y) / (CHISEL_BATTER * s.pitch));
    float batter = max(0., 1. - 4. * abs(f.tool - .5)) * (1. - field);
    if (field <= 0.) {
        f.h = -s.recess - CHISEL_BATTER_DEPTH * s.tooth * batter;
        f.cavity = .3 * batter;
        return f;
    }
    // Tooling fades in over one stroke width inside the margin.
    float fade = smoothstep(s.draft + 2. * s.recess, s.draft + 2. * s.recess + CHISEL_STROKE_W * s.stroke, r);
    float depth = 0.;
    if (s.claw > 0. && fade > 0.) {
        vec3 k0 = chiselFace_strokes(uv, 0., s), k1 = chiselFace_strokes(uv, 1., s);
        vec3 k = k0.x >= k1.x ? k0 : k1;                                 // the deeper furrow wins
        depth = s.claw * fade * k.x; f.tool = k.y; f.id = k.z;
    }
    if (s.claw < 1. && fade > 0.) {
        // Point dressing: two offset lattices of pock cells (so no grid shows); a conical
        // pock in 75% of cells, radius <= .25 cell, centred within .25...75 of the cell,
        // so it stays inside its own cell.
        for (int l = 0; l < 2; l++) {
            vec2 pc = uv / ((.35 - .1 * float(l)) * s.stroke) + float(l) * vec2(.37, .71), pi = floor(pc);
            vec3 ph = hash32(pi + s.seed + 17. + 9. * float(l));
            float pr = length(pc - pi - .25 - .5 * ph.xy) / (.12 + .13 * ph.z);
            float pock = ph.z < .75 ? fade * (1. - s.claw) * s.pock * (.4 + .6 * ph.x) * max(0., 1. - pr) : 0.;
            if (pock > depth) { depth = pock; f.tool = sat(pr); f.id = ph.y; }
        }
    }

    // Bedding seams: a thin open joint along a bed, in long irregular segments.
    float bed = 6. * s.stroke, j = floor(uv.y / bed);
    float jh = hash12(vec2(j, s.seed + 5.));
    float yd = abs(uv.y - bed * (j + .5 + .6 * (fract(jh * 13.) - .5)));
    float wseam = CHISEL_FLAW_WIDTH * s.pitch;
    if (jh < s.flaw && yd < wseam) {
        f.flaw = (1. - yd / wseam) * smoothstep(.5, .62, vnoise(vec2(uv.x / bed * 1.5, j)));
        depth = max(depth, CHISEL_FLAW_DEPTH * s.tooth * f.flaw);
    }
    f.h = -(s.recess + CHISEL_BATTER_DEPTH * s.tooth * batter) * (1. - field) - depth * field;
    f.cavity = depth > 0. ? sat(depth / max(s.tooth, 1e-6)) * field : .3 * batter;
    return f;
}

// One face of chiselBox: claw-tooled or point-dressed, by face.
ChiselFace chiselBox_face(vec2 uv, vec2 rim, float faceId, ChiselFaceSpec fs) {
    fs.claw = step(hash12(vec2(faceId, fs.seed + 31.)), fs.claw);
    fs.seed += faceId * 7.;
    return chiselFace(uv, rim, fs);
}

// Box with all twelve arrises spalled, corners knocked, and all six faces dressed.
Chisel chiselBox(vec3 p, vec3 b, ChiselEdgeSpec e, ChiselFaceSpec fs) {
    vec3 o = step(0., p) * 2. - 1.;                                      // octant: only its 3 edges/faces/1 corner matter
    vec3 q = abs(p) - b;
    float reachF = fs.recess + fs.tooth + fs.pock + CHISEL_FLAW_DEPTH * fs.tooth;
    ChiselFaceSpec flat_ = fs; flat_.flaw = 0.;                          // top/bottom lie on the bed: no seams
    ChiselFace fx = ChiselFace(0., 0., 0., 0., 0., 0.), fy = fx, fz = fx;
    if (q.x > -reachF) fx = chiselBox_face(vec2(p.z * o.x, p.y), vec2(b.z - abs(p.z), b.y - abs(p.y)), 1. + o.x, fs);
    if (q.y > -reachF) fy = chiselBox_face(p.xz, vec2(b.x - abs(p.x), b.z - abs(p.z)), 4. + o.y, flat_);
    if (q.z > -reachF) fz = chiselBox_face(vec2(-p.x * o.z, p.y), vec2(b.x - abs(p.x), b.y - abs(p.y)), 7. + o.z, fs);
    // Dressed block with a rounded arris of radius R.
    float R = clamp(e.arris, 0., .5 * min(b.x, min(b.y, b.z)));
    vec3 qd = q - vec3(fx.h, fy.h, fz.h) + R;
    float dressed = length(max(qd, 0.)) + min(max(qd.x, max(qd.y, qd.z)), 0.) - R;

    // Edge layers retract within CHISEL_CORNER_ZONE * corner of a corner, by
    // CHISEL_CORNER_RAMP per unit length (-q.i is the distance to the corner along the
    // edge parallel to axis i), so the corner itself is left to the one corner shell.
    // The ramp adds <= CHISEL_CORNER_RAMP to every gradient: scale by 1 / (1 + ramp).
    vec3 ramp = -CHISEL_CORNER_RAMP * max(vec3(0), CHISEL_CORNER_ZONE * e.corner + q);
    float norm = 1. / (1. + CHISEL_CORNER_RAMP);
    // Seed each arris from the signs of its two faces only, so it is continuous along its length.
    ChiselEdgeSpec ez = e; ez.seed = e.seed + dot(o.xy, vec2(1.3, 2.9));
    ChiselEdgeSpec ex = e; ex.seed = e.seed + dot(o.yz, vec2(3.7, 5.1)) + 11.;
    float bs = o.y < 0. ? clamp(e.bed, 0., 1.) : 1.;
    ez.flake *= bs; ez.chip *= bs; ez.crumble *= bs;                     // bottom (bed) arrises
    ex.flake *= bs; ex.chip *= bs; ex.crumble *= bs;
    ChiselEdgeSpec ey = e; ey.seed = e.seed + dot(o.zx, vec2(4.3, 1.9)) + 23.;
    // Removal normals are compared in q space (edge frame (a, b, along) -> q axes; the
    // along-edge axis is p's, mirrored into q by the octant sign).
    ChiselEdge_Cuts k = ChiselEdge_Cuts(-1e9, -1e9, vec3(0), vec3(0), 0., 0.);
    chiselEdge_cuts(q.x, q.y, p, vec3(0, 0, 1), ramp.z, norm, mat3(1, 0, 0, 0, 1, 0, 0, 0, o.z), ez, k);
    chiselEdge_cuts(q.y, q.z, p, vec3(1, 0, 0), ramp.x, norm, mat3(0, 1, 0, 0, 0, 1, o.x, 0, 0), ex, k);
    chiselEdge_cuts(q.z, q.x, p, vec3(0, 1, 0), ramp.y, norm, mat3(0, 0, 1, 1, 0, 0, 0, o.y, 0), ey, k);

    // Corner shell: one Hertzian cone scar struck along the corner's diagonal (axis
    // within +-.1 of (1,1,1) before normalising, leans <= .3 x 1.15): every plane normal
    // has all components >= .5 cos(.345) - sin(.345) = .13, so the scar reaches
    // <= 1.1 D / .13 = 8.5 D <= 11.9 corner from the corner in any direction.
    if (e.corner * bs > 0. && min(q.x, min(q.y, q.z)) > -12. * e.corner) {
        vec3 ch = hash33(o + e.seed + 41.);
        vec3 ax = normalize(1. + .2 * (ch - .5));
        vec3 t1 = normalize(cross(ax, vec3(ch.z - .5, 1., ch.y - .5)));
        float D = e.corner * bs * (.6 + .8 * ch.x);
        vec4 cut = chiselEdge_cone(q, ax, t1, D, .3, .3, o + e.seed + 43.);
        chiselEdge_add(k, cut.x, cut.yzw, ch.y, step(.4, ch.z));
    }

    Chisel r = Chisel(dressed, 0., 0., 0., 0., 0., 0., 0., 0.);
    float cut = chiselEdge_fuse(k, e.fin);
    if (cut > r.d) { r.d = cut; r.id = k.id; r.fresh = k.fresh; }
    r.depth = max(0., -dressed);
    r.chip = smoothstep(0., max(.5 * e.crumble, 1e-6), r.depth);
    // Tooling of the face nearest to p.
    ChiselFace f = fz;
    if (q.x > q.y && q.x > q.z) f = fx; else if (q.y > q.z) f = fy;
    r.tool = f.tool; r.cavity = f.cavity * (1. - r.chip); r.margin = f.margin; r.flaw = f.flaw;
    if (r.chip < .5) r.id = f.id;
    return r;
}
