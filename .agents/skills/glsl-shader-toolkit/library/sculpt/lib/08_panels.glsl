// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-08-panels
// Hard-surface hull plating: recursive panel breakup with real seams,
// per-panel construction types and fastener rows.
//
// Process: a skin is laid out as a grid of frames, each frame subdivided into
// plates by k-d cuts snapped to a construction grid (so seams line up across
// neighbours like real stringer/frame spacing). Plates are sheet metal of one
// thickness standing on the substructure; between two plates is a sealed gap
// of constant width whose floor (the sealant) lies gapDepth below the skin.
// Every plate edge gets the same small edge break (rounded or chamfered).
// Each plate is one of six constructions and is fastened along its border by
// rivets or countersunk screws at a constant distance from its edge; the pitch
// is adapted per side so every row ends on a corner fastener.
//
//          gap   edge break   fastener (inset from plate edge)
//          |<->|<>|             _
//   _______     __.------------(_)------------.__ RAISED doubler (+raiseHeight)
//          \___/                                 \
//   sealant at -gapDepth                          ...
//
// Types: FLUSH  plain plate (large ones get a shallow secondary inset step)
//        RAISED doubler plate standing proud by raiseHeight (also stepped when large)
//        TRAY   recessed floor inside a border, 45-degree walls
//        HATCH  access door: groove of seam width at the border inset, pull recess
//        VENT   louvred grille: a framed opening with angled slats; whole slats
//               only, centred, with `ventClear` of clearance to the end walls
//        RIBBED stiffener plate: pressed beads with rounded ends along the long axis
// All interior features stay inside the border band, which is at least the
// fastener inset plus two head radii wide, so fasteners never touch a feature
// and never come near a seam.
//
// Distance: panelsDist() is a true 3D distance bound of the plating solid. Each
// plate is an extruded rounded rectangle with its edge break as an exact 2D
// profile; recesses, grooves, louvre openings and screw recesses are subtracted
// as solids, rivet domes and slats are added as solids, so steep and vertical
// walls cost nothing. Only the gentle interior heights (tray / inset floors,
// stiffener beads) are a height term, divided by its slope bound. Plates of
// other cells are bounded by the distance to the own cell's walls; near a wall
// the plate across it is evaluated too (no overestimate at seams, T and X
// junctions).
//
// v3 changes. v2 was a height field: every plate edge was a soft ramp of
// edgeWidth (8 mm) blended toward the gap floor, fasteners were 13 mm heads
// placed on that slope, louvres were a sawtooth height that ran into the frame,
// ribs ended in triangular notches. v3: edgeWidth is now the edge-break radius
// (fillet 1) / chamfer width (fillet 0) of a plate with real vertical edges;
// fasteners sit at a constant edge distance clamped to >= edge break + 2 head
// radii (`fastenerInset`), never in a seam; the feature border is clamped to
// clear the fastener row; louvres are solid slats in a grille window of at
// most ventMax (`ventClear`, `ventAngle`, `ventMax` appended); beads have
// stadium ends; the hatch groove is a real slot. New: panelsDist() (use it
// for marching; `h` stays a height for masks), panelsMaxHeight(), result
// fields `edge`, `gap`, `border`, `hatchBand`. Defaults are at a real
// fabricated-hull scale (1 unit = 1 m): 3 mm seams, 4 mm deep, 1.2 mm edge
// break, 6.4 mm fastener heads at 35 mm pitch, 12 mm edge distance.
//
// Spec (lengths are world units, uv in world units)
//   ("0 = off": zero switches the feature off; "> 0 required": a scale)
//   cellSize       root frame size; seams always follow the frame grid, > 0 required
//   maxDepth       k-d recursion levels, 0..8
//   minSize        no plate gets narrower than this, > 0 required
//   maxAspect      plates longer than this ratio are always cut across, > 1
//   stopChance     chance per level (after the first) a plate stops splitting, 0..1
//   splitJitter    cut position spread around the middle, 0..0.4
//   snap           construction grid for cuts, 0 = free
//   seed           layout seed
//   gapWidth       seam gap width, 0 = butt joint (also drops the hatch door groove)   (0..0.02)
//   gapDepth       seam floor below the skin (plate thickness + sealant set-back), 0 = off (0..0.02)
//   edgeWidth      edge break of every plate edge: radius (fillet 1) or chamfer (fillet 0), 0 = sharp
//                  (0..min(gapDepth, 0.01))
//   fillet         0 = chamfered break, 1 = rounded break
//   cornerRadius   plate corner radius, 0 = square (clamped to the fastener inset)
//   typeWeight[6]  relative frequency of FLUSH, RAISED, TRAY, HATCH, VENT, RIBBED
//                  (>= 0, not all 0; 0 removes that type)
//   raiseHeight    RAISED plate height, 0 = off                         (0..0.01)
//   recessBorder   border inset of tray/hatch/vent/rib features (clamped >= fastener row + 2 radii)
//   trayDepth      TRAY floor depth (and hatch pull-recess depth), 0 = off (0..0.02)
//   hatchRadius    HATCH door corner radius, 0 = square
//   ventPitch      louvre slat pitch, > 0 required                      (0.008..0.05)
//   ventDepth      louvre opening depth, 0 = off                        (0..0.03)
//   ribPitch       stiffener bead pitch, > 0 required
//   ribHeight      stiffener bead height, 0 = off                       (0..0.4 ribPitch)
//   fastenerPitch  target fastener spacing (actual spacing divides the side), > 0 required
//   fastenerInset  fastener centre distance from the plate edge (clamped >= edgeWidth + 2 radius)
//   fastenerRadius head radius, 0 = no fasteners                        (0..0.008)
//   rivetChance    chance a plate uses domed rivets instead of countersunk screws, 0..1
//   insetMinSize, insetWidth   secondary step on large FLUSH/RAISED plates
//   insetDepth     depth of that step, 0 = off                          (0..0.005)
//   ventClear      clearance between the end slats and the opening's end walls (appended)
//   ventAngle      louvre slat angle from the skin, radians (appended; .2..1.2)
//   ventMax        largest grille window (each side), centred on the plate; > 0 required (appended)
//
// Result
//   h         surface height (world units; 0 = skin, -gapDepth = seam floor);
//             slats are omitted (h is the opening floor there)
//   seam      distance from the plate edge, world units (> 0 on the plate, < 0 in the gap)
//   id        per-plate hash 0..1
//   type      PANEL_* constant
//   local     plate uv 0..1
//   size      plate size (world units)
//   fastener  1 on fastener heads
//   rivet     1 if this plate is fastened with domed rivets, 0 for countersunk screws
//   cavity    1 deep inside the plate's recessed feature (vent opening, tray floor, hatch groove, pull)
//   wear      convex edge mask 0..1 (plate edges, feature lips, rivet crowns)
//   edge      0..1 across the plate's edge break (1 on the rounded lip)          (appended)
//   gap       1 on the seam floor (no plate above)                              (appended)
//   border    distance from the plate edge to where interior features start  (appended)
//   hatchBand 0..1 band of a HATCH plate between the edge break and the door groove (appended)
//
// Supported extremes: as listed per field; gapDepth >= edgeWidth keeps the
// break above the sealant. Marching: panelsDist is a bound with |grad| <= 1
// except the interior height term (divided by its slope); STEP_SCALE .9.
// Cost: 1 hash per split level per evaluated plate (1 or 2 plates), no noise.

const int PANEL_FLUSH = 0;
const int PANEL_RAISED = 1;
const int PANEL_TRAY = 2;
const int PANEL_HATCH = 3;
const int PANEL_VENT = 4;
const int PANEL_RIBBED = 5;

struct PanelsSpec {
    float cellSize; int maxDepth; float minSize, maxAspect, stopChance, splitJitter, snap, seed;
    float gapWidth, gapDepth, edgeWidth, fillet, cornerRadius;
    float typeWeight[6];
    float raiseHeight, recessBorder, trayDepth, hatchRadius, ventPitch, ventDepth, ribPitch, ribHeight;
    float fastenerPitch, fastenerInset, fastenerRadius, rivetChance;
    float insetMinSize, insetWidth, insetDepth;
    float ventClear, ventAngle, ventMax;
};

PanelsSpec panelsSpec() {
    PanelsSpec s;
    s.cellSize = 1.6;  s.maxDepth = 5;  s.minSize = .16;  s.maxAspect = 3.;
    s.stopChance = .25;  s.splitJitter = .25;  s.snap = .05;  s.seed = 0.;
    s.gapWidth = .003;  s.gapDepth = .004;  s.edgeWidth = .0012;  s.fillet = 1.;  s.cornerRadius = .008;
    s.typeWeight = float[6](3., 2., 1., 1., 1., 1.);
    s.raiseHeight = .0025;  s.recessBorder = .04;  s.trayDepth = .006;  s.hatchRadius = .02;
    s.ventPitch = .016;  s.ventDepth = .014;  s.ribPitch = .045;  s.ribHeight = .0035;
    s.fastenerPitch = .035;  s.fastenerInset = .012;  s.fastenerRadius = .0032;  s.rivetChance = .5;
    s.insetMinSize = .45;  s.insetWidth = .05;  s.insetDepth = .0012;
    s.ventClear = .006;  s.ventAngle = .7;  s.ventMax = .3;
    return s;
}

struct Panels {
    float h, seam, id; int type; vec2 local, size; float fastener, rivet, cavity, wear;
    float edge, gap, border, hatchBand;
};

// Signed distance to a rounded rectangle centred at the origin (negative inside).
float panels_rrect(vec2 c, vec2 halfSize, float r) {
    r = min(r, min(halfSize.x, halfSize.y));
    vec2 q = abs(c) - halfSize + r;
    return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}

// k-d breakup of one frame: returns the plate rectangle [lo, hi] in frame
// units and the plate id. Cuts never leave a side below minSize, and a plate
// past maxAspect is always cut across its long side before it may stop.
float panels_split(vec2 f, float frameId, PanelsSpec s, out vec2 lo, out vec2 hi) {
    float minF = s.minSize / s.cellSize, snapF = s.snap / s.cellSize, id = frameId;
    lo = vec2(0); hi = vec2(1);
    for (int i = 0; i < 8; i++) {
        if (i >= s.maxDepth) break;
        vec2 sz = hi - lo;
        if (max(sz.x, sz.y) < 2. * minF) break;
        vec3 rnd = hash32(vec2(id * 263.17 + s.seed, float(i)));
        float aspect = max(sz.x, sz.y) / min(sz.x, sz.y);
        if (i > 0 && rnd.x < s.stopChance && aspect <= s.maxAspect) break;
        // Elongated plates are cut across; otherwise the longer side is likelier to be cut.
        bool cutX = aspect > s.maxAspect ? sz.x > sz.y : rnd.y * (sz.x + sz.y) < sz.x;
        if ((cutX ? sz.x : sz.y) < 2. * minF) cutX = !cutX;
        vec2 m = cutX ? vec2(1, 0) : vec2(0, 1);
        float a = dot(lo, m), len = dot(sz, m);
        float sp = len * (.5 + s.splitJitter * (2. * rnd.z - 1.));
        if (snapF > 0.) sp = floor(sp / snapF + .5) * snapF;
        sp = a + clamp(sp, minF, len - minF);
        bool first = dot(f, m) < sp;
        if (first) hi = mix(hi, vec2(sp), m); else lo = mix(lo, vec2(sp), m);
        id = hash12(vec2(id * 97.13, first ? 1.7 : 4.3));
    }
    return id;
}

int panels_type(float r, PanelsSpec s) {
    float total = 0.;
    for (int i = 0; i < 6; i++) total += s.typeWeight[i];
    r *= total;
    for (int i = 0; i < 5; i++) { r -= s.typeWeight[i]; if (r < 0.) return i; }
    return 5;
}

// Cell (plate + half the gap around it) containing uv: world-space rectangle and id.
void panels_cell(vec2 uv, PanelsSpec s, out vec2 lo, out vec2 hi, out float id) {
    vec2 x = uv / s.cellSize, cell = floor(x), flo, fhi;
    id = panels_split(x - cell, hash12(cell + s.seed * 7.31), s, flo, fhi);
    lo = (cell + flo) * s.cellSize;
    hi = (cell + fhi) * s.cellSize;
}

// Effective layout lengths shared by geometry and masks.
float panels_inset(PanelsSpec s) { return max(s.fastenerInset, s.edgeWidth + 2. * s.fastenerRadius); }
float panels_border(PanelsSpec s) {
    return s.fastenerRadius > 0. ? max(s.recessBorder, panels_inset(s) + 2. * s.fastenerRadius) : s.recessBorder;
}

// Nearest fastener on the ring inset from the plate edge. Each side is
// divided into whole intervals close to fastenerPitch, so corners always hold
// a fastener and rows end symmetrically; the nearest one lies on the nearest
// horizontal or vertical side row, so two snapped candidates are enough.
// Returns offset to the fastener centre.
vec2 panels_fastener(vec2 c, vec2 hs, PanelsSpec s) {
    vec2 L = max(hs - panels_inset(s), vec2(1e-5));
    vec2 stp = 2. * L / max(vec2(1), floor(2. * L / max(s.fastenerPitch, 1e-4) + .5));
    vec2 a = vec2(clamp(-L.x + stp.x * floor((c.x + L.x) / stp.x + .5), -L.x, L.x), c.y < 0. ? -L.y : L.y);
    vec2 b = vec2(c.x < 0. ? -L.x : L.x, clamp(-L.y + stp.y * floor((c.y + L.y) / stp.y + .5), -L.y, L.y));
    vec2 da = c - a, db = c - b;
    return dot(da, da) < dot(db, db) ? da : db;
}

// Plate edge cross-section: w.x = outward distance from the plate outline,
// w.y = height above the plate top; break `r`, blend chamfer -> round.
float panels_edge2(vec2 w, float r, float fillet) {
    float round_ = length(max(w + r, 0.)) + min(max(w.x, w.y) + r, 0.) - r;
    float chamf = max(max(w.x, w.y), (w.x + w.y + r) * .70710678);
    return mix(chamf, round_, sat(fillet));
}

// Max height of anything on the skin (for far-field bounds).
float panelsMaxHeight(PanelsSpec s) {
    float rivet = s.fastenerRadius > 0. ? .45 * s.fastenerRadius : 0.;
    // RAISED plates carry rivets; beads are only pressed into plates at skin level
    return max(max(s.raiseHeight, 0.) + rivet, max(s.ribHeight, 0.)) + 1e-4;
}

// One plate: distance bound at (uv, y) and, when `masks`, the result fields.
// lo/hi: the plate's cell in world units.
float panels_plate(vec2 uv, float y, vec2 lo, vec2 hi, float pid, PanelsSpec s, bool masks, inout Panels r) {
    vec3 rnd = hash32(vec2(pid * 517.3, s.seed));
    int type = panels_type(rnd.x, s);
    vec2 hsCell = .5 * (hi - lo), c = uv - .5 * (lo + hi);
    vec2 hs = max(hsCell - .5 * s.gapWidth, vec2(1e-4));
    bool alongX = hs.x > hs.y;
    float along = alongX ? c.x : c.y, across = alongX ? c.y : c.x;
    float hsAlong = max(hs.x, hs.y), hsAcross = min(hs.x, hs.y);
    float inset = panels_inset(s), border = panels_border(s);
    float rc = min(s.cornerRadius, inset);
    float e = -panels_rrect(c, hs, rc);                                       // > 0 on the plate
    float rb = max(s.edgeWidth, 0.);
    float top = type == PANEL_RAISED ? max(s.raiseHeight, 0.) : 0.;

    // interior height term (gentle slopes only): tray floor, inset step, beads
    float hf = 0., hfSlope = 0., cavity = 0., wear = 0.;
    float ei = -panels_rrect(c, hs - border, type == PANEL_HATCH ? s.hatchRadius : 2. * rc);
    bool roomy = hsAcross > border + .01;                                     // room for an interior feature
    if (type == PANEL_TRAY && s.trayDepth > 0. && roomy) {
        hf = -clamp(ei, 0., s.trayDepth);                                     // 45-degree walls
        hfSlope = 1.;
        cavity = linstep(0., s.trayDepth, ei);
        wear = fallstep(0., .0025, abs(ei));
    } else if (type == PANEL_RIBBED && s.ribHeight > 0. && roomy) {
        // pressed beads: n whole beads centred across the plate, stadium ends
        float span = 2. * (hsAcross - border);
        float n = max(floor(span / max(s.ribPitch, 1e-4)), 1.);
        float k = clamp(floor(across / s.ribPitch + .5 * n), 0., n - 1.);     // nearest bead index
        float w = .3 * s.ribPitch;                                            // bead half-width
        float ax = across - (k - .5 * (n - 1.)) * s.ribPitch;
        float len = max(hsAlong - border - w, 0.);
        float dc = length(vec2(max(abs(along) - len, 0.), ax)) / w;           // capsule distance, bead widths
        float b = sat(1. - dc * dc);
        hf = s.ribHeight * b * b;
        hfSlope = 1.6 * s.ribHeight / w;                                      // max |d/dx h (1 - x^2)^2| = 1.54 h / w
        wear = .45 * b * b * b * b;                                            // bead crest
    } else if (type <= PANEL_RAISED && s.insetDepth > 0. && 2. * hsAcross > s.insetMinSize) {
        float es = -panels_rrect(c, hs - max(s.insetWidth, border), 2. * rc);
        hf = -clamp(es, 0., s.insetDepth);
        hfSlope = 1.;
        wear = .5 * fallstep(0., .002, abs(es));
    }
    float kHF = sqrt(1. + hfSlope * hfSlope);

    // plate solid: extruded rounded outline, edge break, interior heights
    float d = panels_edge2(vec2(-e, y - top - hf), rb, s.fillet) / kHF;

    float hSurf = top + hf;                                                    // for the mask height
    float hatchBand = 0.;
    // subtracted solids
    if (type == PANEL_HATCH) {
        if (s.gapWidth > 0. && s.gapDepth > 0.) {
            float g = abs(ei) - .5 * s.gapWidth;                              // door groove: a seam in miniature
            float slot = max(g, top - s.gapDepth - y);
            d = max(d, -slot);
            if (g < 0.) { hSurf = top - s.gapDepth; cavity = 1.; }
            wear = max(wear, .6 * fallstep(0., .0015, abs(g)));
        }
        hatchBand = sat(e / .0006 - rb / .0006) * sat((-ei - .5 * s.gapWidth - .002) / .0006);
        // Pull recess: a stadium (half-length 25 mm, radius 9 mm) a little in from one end of the door,
        // only on doors big enough to hold it.
        if (hsAcross > border + .05 && hsAlong > border + .08 && s.trayDepth > 0.) {
            float pd = length(vec2(max(abs(across) - .025, 0.), along - (hsAlong - border - .04))) - .009;
            float dp = .75 * s.trayDepth;
            d = max(d, -max(pd, top - dp - y));
            if (pd < 0.) { hSurf = top - dp; cavity = max(cavity, .7); }
            wear = max(wear, .6 * fallstep(0., .0015, abs(pd)));
        }
    } else if (type == PANEL_VENT && s.ventDepth > 0. && roomy) {
        // grille window: inside the border, at most ventMax across, centred on the plate
        float hA = min(hsAlong - border, .5 * s.ventMax), hC = min(hsAcross - border, .5 * s.ventMax);
        float eiV = -panels_rrect(c, alongX ? vec2(hA, hC) : vec2(hC, hA), 2. * rc);
        float floorY = top - s.ventDepth;
        float open_ = max(-eiV, floorY - y);                                   // opening solid (removed)
        d = max(d, -open_);
        // slats: whole slats only, centred along the opening with clearance to the end walls
        float lenA = 2. * hA - 2. * max(s.ventClear, 0.);
        float pitch = max(s.ventPitch, 1e-4);
        float n = floor(lenA / pitch);
        float ang = clamp(s.ventAngle, .1, 1.4), ca = cos(ang), sa = sin(ang);
        float hw = min(.55 * pitch, .42 * s.ventDepth / sa);                   // slat half-width
        float th = min(.0006, .2 * hw);                                        // slat half-thickness
        float yMid = top - .5 * s.ventDepth;
        if (n >= 1.) {
            float k0 = floor(along / pitch + .5 * n);
            float acrossLim = hC;                                              // slats span to the side walls
            for (int i = -1; i <= 1; i++) {
                float k = clamp(k0 + float(i), 0., n - 1.);
                vec2 q = vec2(along - (k + .5 - .5 * n) * pitch, y - yMid);
                q = mat2(ca, -sa, sa, ca) * q;                                 // into the slat frame
                vec2 bq = abs(q) - vec2(hw, th);
                float slat2 = length(max(bq, 0.)) + min(max(bq.x, bq.y), 0.);
                float slat = max(slat2, abs(across) - acrossLim);
                d = min(d, slat);
            }
        }
        if (eiV > 0.) { hSurf = floorY; cavity = sat(eiV / .002); }
        wear = max(wear, fallstep(0., .002, abs(eiV)));
    }

    // fasteners in the border band
    float fast = 0.;
    float rivet = step(rnd.y, s.rivetChance);
    float rf = s.fastenerRadius;
    if (rf > 0. && hsAcross > inset + 2. * rf) {
        vec2 o = panels_fastener(c, hs, s);
        float dist = length(o);
        if (rivet > 0.) {
            // universal (domed) head: spherical cap, height .45 rf
            float hd = .45 * rf, Rs = (rf * rf + hd * hd) / (2. * hd);
            float dome = max(length(vec3(o, y - (top + hd - Rs))) - Rs, top - .0004 - y);
            d = min(d, dome);
            if (dist < rf) hSurf = top + sqrt(max(Rs * Rs - dist * dist, 0.)) - (Rs - hd);
            wear = max(wear, sat(1. - 2.5 * dist * dist / (rf * rf)));
        } else {
            // countersunk screw: flush head, hairline countersink ring, cross recess
            float ring = max(abs(dist - rf) - .00025, top - .0004 - y);
            float ang = TAU * hash12(floor((c - o) * 2000. + .5) + pid * 131.7);   // per screw, from its centre
            vec2 u = abs(rot2(ang) * o);
            vec2 b1 = u - vec2(.5 * rf, .1 * rf), b2 = u - vec2(.1 * rf, .5 * rf);
            float cr = min(length(max(b1, 0.)) + min(max(b1.x, b1.y), 0.), length(max(b2, 0.)) + min(max(b2.x, b2.y), 0.));
            float recess = max(cr, top - .0009 - y);
            d = max(d, -min(ring, recess));
            if (cr < 0.) hSurf = top - .0009; else if (abs(dist - rf) < .00025) hSurf = top - .0004;
            wear = max(wear, .6 * fallstep(0., .0008, abs(dist - rf)));
        }
        fast = fallstep(.9 * rf, rf, dist);
    }

    // seam floor (sealant)
    d = min(d, y + s.gapDepth);

    if (masks) {
        r.id = pid; r.type = type;
        r.size = 2. * hs;
        r.local = (c + hs) / (2. * hs);
        r.seam = e;
        r.fastener = fast;
        r.rivet = rivet;
        r.cavity = cavity;
        r.border = border;
        r.hatchBand = hatchBand;
        r.gap = fallstep(-.0002, .0002, e);
        // edge break: 0 inside, 1 on the break; the rounded lip is the convex edge that chips
        r.edge = e < 0. ? 0. : fallstep(0., rb + .0006, e);
        r.wear = max(wear, r.edge * (1. - r.gap));
        // height of the surface for masks (edge break profile, then features)
        float he = rb > 0. ? (e < rb ? top - rb + sqrt(max(rb * rb - (rb - e) * (rb - e), 0.)) : hSurf) : hSurf;
        r.h = e < 0. ? -s.gapDepth : max(he, -s.gapDepth);
    }
    return d;
}

// Height field + masks at uv (no march use: see panelsDist).
Panels panels(vec2 uv, PanelsSpec s) {
    Panels r = Panels(0., 0., 0., 0, vec2(0), vec2(0), 0., 0., 0., 0., 0., 0., 0., 0.);
    vec2 lo, hi; float id;
    panels_cell(uv, s, lo, hi, id);
    panels_plate(uv, 1., lo, hi, id, s, true, r);
    return r;
}

// Distance bound to the plating solid; uv on the skin, y = height above the skin.
float panelsDist(vec2 uv, float y, PanelsSpec s) {
    float hTop = panelsMaxHeight(s);
    if (y > hTop + .02) return y - hTop;
    Panels dummy;
    vec2 lo, hi; float id;
    panels_cell(uv, s, lo, hi, id);
    float d = panels_plate(uv, y, lo, hi, id, s, false, dummy);
    // walls of the own cell: everything not in this cell is at least that far
    vec2 dl = uv - lo, dh = hi - uv;
    float ex = min(dl.x, dh.x), ez = min(dl.y, dh.y);
    bool wx = ex < ez;                                                        // nearest wall is an x wall
    float e1 = min(ex, ez), wA = wx ? hi.x - lo.x : hi.y - lo.y;
    float e2 = min(max(ex, ez), wA - e1);                                     // the other three walls
    float other = max(e1 + .5 * s.gapWidth, y - hTop);
    if (other >= d) return d;
    // the plate across the nearest wall
    vec2 n = wx ? vec2(dl.x < dh.x ? -1. : 1., 0.) : vec2(0., dl.y < dh.y ? -1. : 1.);
    vec2 blo, bhi; float bid;
    panels_cell(uv + n * (e1 + 2e-4 * s.cellSize), s, blo, bhi, bid);
    d = min(d, panels_plate(uv, y, blo, bhi, bid, s, false, dummy));
    // anything else: beyond A's other walls, past the ends of the shared wall, or beyond B
    vec2 t = wx ? vec2(0, 1) : vec2(1, 0);
    float a0 = max(dot(lo, t), dot(blo, t)), a1 = min(dot(hi, t), dot(bhi, t)), ut = dot(uv, t);
    float ends2 = min(length(vec2(e1, ut - a0)), length(vec2(e1, ut - a1)));
    float wB = abs(dot(bhi - blo, n));
    float rest = min(min(e2, ends2), e1 + wB);
    return min(d, max(rest + .5 * s.gapWidth, y - hTop));
}
