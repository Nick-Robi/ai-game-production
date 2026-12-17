// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-15-fracture
// 15 fracture — Houdini-style Voronoi fracture with real rigid shard motion.
//
// Process. A brittle solid hit at `impact` breaks into Voronoi pieces, small near the
// impact and large far away. The pieces are then thrown outward from `origin` - further
// and with more spin the closer they started to the impact. Fresh fracture faces are
// planar with a slight conchoidal curvature and arc ripples per face, their rims on the
// skin lose small flat flakes, and angular splinters hang in the cracks near the impact.
//
// Two phases, so the caller's base SDF moves with each piece:
//   FractureShard sh = fractureShard(p, s);        // which moved piece is at / nearest to p
//   vec3 q = fractureLocal(p, sh);                 // p in that piece's rest frame
//   Fracture f = fractureCut(base(q), q, sh, s);   // cut the piece out of base, chip and roughen it
//   float d = min(f.d, fractureDebris(p, s).x);    // optional debris
// Better (v3): also give the base in the runner-up piece's frame, which makes the bound to the
// neighbours tight (faster march, correct soft shadows / AO beside cracks):
//   Fracture f = fractureCut(base(q), base(fractureLocalNext(sh)), q, sh, s);
//
// Pieces (rest state). Level 0 is a jittered-grid Voronoi diagram of cell size `size`.
// Level l >= 1 has cell size size * refine^l; a level-l site is ACTIVE when it lies
// within refineRadius * refine^(l-1) of the impact (graded by +-15 % per site). A rest
// point belongs to the finest active site that is nearest at its own level, so an
// active fine cell is a whole convex Voronoi cell and a coarser piece is its own cell
// minus the active finer cells bitten out of it. Every wall is a bisector plane; the
// pieces tile space exactly (gap = 0 closes every crack).
//   cone = 1: the diagram is evaluated on the sphere |x - origin| = coneRadius and
//   extended radially, so every piece is a radial prism through a shell (walls are the
//   bisector planes' traces on that sphere - circles - swept from `origin`,
//   i.e. flat-looking through a thin shell and slightly curved along the crack). cone = 0: plain 3D cells.
//
// Ownership under motion (v3). v2 looked up the rest cell at the world point and then
// undid that cell's motion, so a moved piece was clipped by its own rest walls, could be
// replaced mid-air by a neighbour, and the field jumped across rest walls. v3 asks the
// question the other way round: for the up-to-three pieces per level whose MOVED site is
// nearest to p, p is taken back into each piece's rest frame and measured against that
// piece's complete cell there. The owner is the piece whose moved cell contains p (or is
// nearest); the second-nearest moved cell gives `clear`, a lower bound on the distance to
// every other piece, and fractureCut returns min(own distance, clear). Result: a piece is
// never cut by an invisible boundary, the field is continuous across piece changes, and
// the march cannot step into a neighbour.
//
// Non-penetration.
//   - Relief (conchoidal, rough, chip) only removes material, so at rest neighbours keep
//     at least `gap` clearance everywhere.
//   - cone = 1: the throw is along the piece's own radial axis, which only narrows the
//     angle it subtends from `origin`; pieces separate for any explode >= 0 and any
//     per-piece variation. (Exact for walls that are radial planes; a wall whose bisector
//     plane is nearly tangent to the lookup sphere is a small-circle cone and can close by
//     a fraction of the throw difference.)
//   - cone = 0: tangential neighbours (equal distance from origin) always diverge. Radially
//     stacked neighbours close by up to the difference of their throws, which is
//     explode * (.4 random spread + size / falloff); they stay clear while that is < gap.
//     Beyond it pieces may touch or overlap; the field stays valid (it is a union).
//   - spin: the rotation is about the piece's site and is clamped per piece to
//     (gap / 2 + the opening its own throw creates) / (.7 * piece size), so rotated corners
//     stay inside the piece's clearance. With gap = 0 and explode = 0 nothing can rotate.
//
// Supported extremes (tested, see tests/15_fracture.json):
//   explode   0 .. ~coneRadius/2 with cone = 1; with cone = 0 keep explode <= ~2 * the
//             finest cell size (the piece search is one cell wide around the mean throw)
//   spin      0 .. 1.5 rad requested (clamped as above)
//   gap       0 .. ~size / 4            levels 1 .. 3 (clamped)
//   refine    .2 .. 1 (clamped)         jitter 0 .. 1 (above ~.9 a 27-cell search can miss a wall)
//   conchoidal 0 .. .15                 rough, chip 0 .. ~gap-sized;  debris 0 .. 1
// Marching: the wall distances are exact (planes for cone = 0, circular cones for cone = 1);
// relief adds slope <= 2.5 * conchoidal. STEP_SCALE .7 is safe at the defaults. Closed
// cracks (gap = 0) are crossed with steps of .004 * size, so they cost a few extra steps.
//
// Spec:
//   size, jitter      coarse shard size (world, > 0) and site jitter (0 = cubic grid .. 1)
//   levels, refine    fracture levels 1..3; size ratio per level
//   refineRadius      reach of level 1 around the impact (0 = never refine); level 2 uses refine * that
//   impact, origin    impact point; explosion origin (centre of the solid)
//   cone, coneRadius  > .5: radial prism cells looked up on the sphere of this radius; else plain 3D cells
//   explode           outward travel of a piece at the impact (world, 0 = pieces stay put)
//   falloff           distance from the impact over which travel and spin decay (world, > 0)
//   spin              rotation of a piece at the impact (radians, 0 = off)
//   gap               crack width at rest (world, 0 = closed cracks)
//   conchoidal        curvature + arc ripples of fracture faces, fraction of the piece size (0 = flat planes)
//   rough             fine grain height on fracture faces (world, 0 = off)
//   chip              largest rim flake on the skin (world, 0 = off)
//   debris            splinter density near the impact 0..1 (0 = off);  debrisSize  splinter length (world)
//
// Result (Fracture): d, id (0..1 per piece), wall (distance to the piece's nearest wall,
//   world), impact (distance of the piece's rest site to the impact), interior (1 on fresh
//   fracture / chip faces, 0 on the original skin), level (0..levels-1, as float),
//   own (distance to the owning piece alone), clear (lower bound to every other piece);
//   d = min(own, clear). With the four-argument fractureCut `clear` only knows the other
//   pieces' cells, not the base they are cut from, so in open air beside a cell boundary d is
//   much smaller than the true distance (slow marching, over-dark soft shadows / AO); the
//   five-argument form fixes that for the runner-up. A caller that also knows a lower bound L
//   on the distance to all moved material may march min(own, max(clear, L)).
// fractureDebris returns (distance, id).
//
// v3 changes. FractureShard no longer exposes site0/site1/site2/depth (it carries the
// owner's site, pivot, motion, cell distance and clearance). Levels are a union diagram
// (v2 intersected coarse and fine cells, which produced slivers). `cone` is a switch at .5,
// not a blend. Faces only lose material to relief. Spin is clamped. Rim chips are flat
// chamfer flakes, debris is splinters; both were rounded blobs / cubes in v2.
//
// Cost per point: 1 hash33 per gathered site (27 per level in reach) + up to 3 candidates
// per level * (26 planes + 53 per finer level in reach). Far from the impact that is 54
// hashes + 104 planes; deep inside the refined zone the coarser levels are skipped; the
// transition ring between levels is the expensive part (~160 hashes + ~700 planes).

struct FractureSpec {
    float size, jitter;
    int   levels;
    float refine, refineRadius;
    vec3  impact, origin;
    float cone, coneRadius;
    float explode, falloff, spin;
    float gap, conchoidal, rough, chip;
    float debris, debrisSize;
};

FractureSpec fractureSpec() {
    FractureSpec s;
    s.size = .5; s.jitter = .85; s.levels = 3; s.refine = .45; s.refineRadius = .9;
    s.impact = vec3(0, 0, 1); s.origin = vec3(0);
    s.cone = 1.; s.coneRadius = 1.;
    s.explode = .12; s.falloff = .7; s.spin = .22;
    s.gap = .018; s.conchoidal = .06; s.rough = .004; s.chip = .03;
    s.debris = .6; s.debrisSize = .022;
    return s;
}

struct FractureShard {
    vec3  site, pivot;              // owner's rest site; rotation centre (the site, or its trace on the lookup sphere)
    float id, impact, level, size;  // per piece: id 0..1, site-to-impact distance, fracture level, cell size
    vec3  move;
    mat3  rot;                      // rest -> moved rotation about `pivot`
    float cell;                     // signed distance of the local point to the piece's cell, relief included (< 0 inside)
    float clear;                    // lower bound on the distance from p to every other piece (from their cells alone)
    vec3  next;                     // p in the rest frame of the runner-up piece (the nearest other moved cell)
    float second, third;            // signed distance of p to the runner-up's cell and to the third-nearest cell
};

struct Fracture { float d, id, wall, impact, interior, level, own, clear; };

// Site of a grid cell; h is the cell's random triple (also drives its motion and activity).
vec3 fracture_siteAt(vec3 cell, float size, float jitter, int l, out vec3 h) {
    h = hash33(cell + 17.3 * float(l));
    return (cell + .5 + clamp(jitter, 0., 1.) * (h - .5)) * size;
}

// Lookup space: cone cells live on the reference sphere so walls are radial.
vec3 fracture_lookup(vec3 p, FractureSpec s) {
    if (s.cone <= .5) return p;
    vec3 r = p - s.origin;
    return s.origin + r * (max(s.coneRadius, 1e-4) * inversesqrt(max(dot(r, r), 1e-10)));
}

// Rigid throw of the piece with this pivot; rnd is the piece's random triple.
vec3 fracture_move(vec3 pivot, vec3 rnd, FractureSpec s, out float fall) {
    fall = exp(-distance(pivot, s.impact) / max(s.falloff, 1e-4));
    vec3 dir = pivot - s.origin;
    return dir * (inversesqrt(max(dot(dir, dir), 1e-10)) * max(s.explode, 0.) * fall * (.8 + .4 * rnd.x));
}

mat3 fracture_axisAngle(vec3 a, float t) {
    float c = cos(t), s = sin(t), k = 1. - c;
    return mat3(c + a.x * a.x * k,       a.y * a.x * k + a.z * s, a.z * a.x * k - a.y * s,
                a.x * a.y * k - a.z * s, c + a.y * a.y * k,       a.z * a.y * k + a.x * s,
                a.x * a.z * k + a.y * s, a.y * a.z * k - a.x * s, c + a.z * a.z * k);
}

// Signed distance from the wall between sites a | b, positive on b's side.
// Plain cells: the bisector plane. Cone cells: y is on the lookup sphere (centre o, radius R) and
// the wall is the cone from o through the plane's trace on that sphere (a circle about the axis
// a -> b), so the distance at radius rl is rl * sin(angle to that cone): exact, gradient 1.
float fracture_plane_u(vec3 y, vec3 uy, vec3 a, vec3 b, vec3 o, float invR, float rl, bool cone) {
    vec3 e = b - a;
    e *= inversesqrt(max(dot(e, e), 1e-12));
    if (!cone) return dot(y - .5 * (a + b), e);
    float c0 = clamp(dot(.5 * (a + b) - o, e) * invR, -1., 1.), c1 = clamp(dot(uy, e), -1., 1.);
    return rl * (c1 * sqrt(1. - c0 * c0) - c0 * sqrt(1. - c1 * c1));       // rl * sin(angle0 - angle)
}
float fracture_plane(vec3 y, vec3 a, vec3 b, vec3 o, float R, float rl, bool cone) {
    float invR = 1. / R;
    return fracture_plane_u(y, (y - o) * invR, a, b, o, invR, rl, cone);
}

FractureShard fractureShard(vec3 p, FractureSpec s) {
    bool cone = s.cone > .5;
    float size0 = max(s.size, 1e-4), refine = clamp(s.refine, .2, 1.), R = max(s.coneRadius, 1e-4), invR = 1. / R;
    int levels = clamp(s.levels, 1, 3);
    float invFo = 1. / max(s.falloff, 1e-4);

    // Where the pieces now near p came from: on the sphere for cone cells, else p minus the mean throw.
    vec3 x = fracture_lookup(p, s);
    if (!cone && s.explode > 0.) {
        for (int i = 0; i < 2; i++) {
            vec3 dir = x - s.origin;
            x = p - dir * (inversesqrt(max(dot(dir, dir), 1e-10)) * s.explode * exp(-distance(x, s.impact) * invFo));
        }
    }

    // Gather the 3 candidates per level around x (finest first) without storing all 81 sites in local arrays.
    vec3  bS[9], bH[9], nL[3];
    float sz[3], rad[3], bk[9];
    int   bi[9];
    bool  present[3];
    present[0] = false; present[1] = false; present[2] = false;
    sz[0] = size0; sz[1] = size0; sz[2] = size0;
    rad[0] = 1e9; rad[1] = 1e9; rad[2] = 1e9;
    nL[0] = vec3(0); nL[1] = vec3(0); nL[2] = vec3(0);
    for (int i = 0; i < 9; i++) { bk[i] = 1e9; bi[i] = -1; bS[i] = vec3(0); bH[i] = vec3(0); }
    int lo = 0;
    vec3 rnd; float fall;
    float dxi = distance(x, s.impact);
    float throwX = max(s.explode, 0.) * exp(-dxi * invFo);
    for (int l = levels - 1; l >= 0; l--) {
        float size = size0 * pow(refine, float(l));
        float radius = l == 0 ? 1e9 : max(s.refineRadius, 0.) * pow(refine, float(l - 1));
        sz[l] = size; rad[l] = radius;
        if (l > 0 && dxi > 1.15 * radius + 2. * size) continue;    // no active site can own or bound anything here
        present[l] = true;
        vec3 n = floor(x / size);
        nL[l] = n;
        int m = 0, b = l * 3;
        bool all = true, any = false;
        for (int k = -1; k <= 1; k++) for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
            vec3 cid = n + vec3(i, j, k);
            vec3 site = fracture_siteAt(cid, size, s.jitter, l, rnd);
            rnd = fract(rnd.zxy * 37.7 + rnd.yzx * 11.3 + .417);                  // decorrelate from the jitter
            vec3 pivot = fracture_lookup(site, s);
            bool act = l == 0 || distance(pivot, s.impact) < radius * (.85 + .3 * rnd.z);
            if (act) {
                any = true;
                // Selection only: the throw with the falloff taken at x (the candidates get their exact motion below).
                vec3 dir = pivot - s.origin;
                vec3 y = fracture_lookup(p - dir * (inversesqrt(max(dot(dir, dir), 1e-10)) * throwX * (.8 + .4 * rnd.x)), s) - site;
                float key = dot(y, y);
                if (key < bk[b + 2]) {
                    if (key < bk[b]) {
                        bk[b + 2] = bk[b + 1]; bi[b + 2] = bi[b + 1]; bS[b + 2] = bS[b + 1]; bH[b + 2] = bH[b + 1];
                        bk[b + 1] = bk[b];     bi[b + 1] = bi[b];     bS[b + 1] = bS[b];     bH[b + 1] = bH[b];
                        bk[b] = key;           bi[b] = m;             bS[b] = site;          bH[b] = rnd;
                    } else if (key < bk[b + 1]) {
                        bk[b + 2] = bk[b + 1]; bi[b + 2] = bi[b + 1]; bS[b + 2] = bS[b + 1]; bH[b + 2] = bH[b + 1];
                        bk[b + 1] = key;       bi[b + 1] = m;         bS[b + 1] = site;      bH[b + 1] = rnd;
                    } else {
                        bk[b + 2] = key;       bi[b + 2] = m;         bS[b + 2] = site;      bH[b + 2] = rnd;
                    }
                }
            } else all = false;
            m++;
        }
        if (!any) present[l] = false;              // nothing refined in reach: the level does not exist here
        if (l > 0 && all) { lo = l; break; }       // wholly refined here: coarser pieces are at least a cell away
    }

    // Measure p against each candidate's complete cell in that candidate's rest frame.
    FractureShard sh;
    sh.cell = 1e9; sh.site = vec3(0); sh.pivot = vec3(0); sh.move = vec3(0); sh.rot = mat3(1.);
    sh.level = 0.; sh.size = size0;
    float second = 1e9, third = 1e9, bite = -1e9;
    vec3 qBest = p;
    sh.next = p;
    int owner = -1;
    for (int l = lo; l < levels; l++) {
        if (!present[l]) continue;
        float size = sz[l];
        vec3 nl = nL[l];
        for (int r = 0; r < 3; r++) {
            int ci = bi[l * 3 + r];
            if (ci < 0) continue;
            vec3 site = bS[l * 3 + r], pivot = fracture_lookup(site, s);
            rnd = bH[l * 3 + r];
            vec3 move = fracture_move(pivot, rnd, s, fall);
            float amax = (.5 * max(s.gap, 0.) + .5 * length(move) * size / max(distance(pivot, s.origin), size)) / (.7 * size);
            mat3 rot = fracture_axisAngle(normalize(fract(rnd.yzx * 5.3 + rnd * 9.1) - .5 + 1e-4), clamp(s.spin * fall * (2. * rnd.y - 1.), -amax, amax));
            vec3 q = pivot + (p - move - pivot) * rot;                     // v * M = transpose(M) * v
            vec3 y = fracture_lookup(q, s), rv = q - s.origin;
            vec3 uy = (y - s.origin) * invR;
            float rl = length(rv);
            float w = -1e9, wb = -1e9;
            if (r > 0) {
                w = fracture_plane_u(y, uy, site, bS[l * 3], s.origin, invR, rl, cone);
                if (r > 1) w = max(w, fracture_plane_u(y, uy, site, bS[l * 3 + 1], s.origin, invR, rl, cone));
                if (w > max(sh.cell, 0.)) {
                    if (w < second) { third = second; second = w; sh.next = q; } else third = min(third, w);
                    continue;
                }
            }
            float cutBound = max(max(sh.cell, 0.), third);
            int m = 0;
            bool pruned = false;
            for (int kk = -1; kk <= 1 && !pruned; kk++) for (int jj = -1; jj <= 1 && !pruned; jj++) for (int ii = -1; ii <= 1; ii++) {
                if (m != ci) {
                    vec3 tmp;
                    vec3 sj = fracture_siteAt(nl + vec3(ii, jj, kk), size, s.jitter, l, tmp);
                    w = max(w, fracture_plane_u(y, uy, site, sj, s.origin, invR, rl, cone));
                    if (w >= cutBound) { pruned = true; break; }
                }
                m++;
            }
            if (pruned) continue;
            // Active finer cells are bitten out of this piece.
            for (int l2 = l + 1; l2 < levels; l2++) {
                if (!present[l2]) continue;
                float sz2 = sz[l2], rad2 = rad[l2];
                vec3 n2 = nL[l2];
                vec3 fSite = vec3(0), fRnd = vec3(0); float fd = 1e9; int fIdx = 0;
                int m2 = 0;
                for (int kk = -1; kk <= 1; kk++) for (int jj = -1; jj <= 1; jj++) for (int ii = -1; ii <= 1; ii++) {
                    vec3 r2;
                    vec3 sj = fracture_siteAt(n2 + vec3(ii, jj, kk), sz2, s.jitter, l2, r2);
                    vec3 e = y - sj; float dd = dot(e, e);
                    if (dd < fd) { fd = dd; fSite = sj; fRnd = r2; fIdx = m2; }
                    m2++;
                }
                fRnd = fract(fRnd.zxy * 37.7 + fRnd.yzx * 11.3 + .417);
                bool fAct = distance(fracture_lookup(fSite, s), s.impact) < rad2 * (.85 + .3 * fRnd.z);
                if (fAct) {                                                // inside a bite: distance out of it
                    float out_ = sz2;
                    int m3 = 0;
                    for (int kk = -1; kk <= 1; kk++) for (int jj = -1; jj <= 1; jj++) for (int ii = -1; ii <= 1; ii++) {
                        if (m3 != fIdx) {
                            vec3 r2;
                            vec3 sj = fracture_siteAt(n2 + vec3(ii, jj, kk), sz2, s.jitter, l2, r2);
                            r2 = fract(r2.zxy * 37.7 + r2.yzx * 11.3 + .417);
                            if (!(distance(fracture_lookup(sj, s), s.impact) < rad2 * (.85 + .3 * r2.z)))
                                out_ = min(out_, -fracture_plane_u(y, uy, fSite, sj, s.origin, invR, rl, cone));
                        }
                        m3++;
                    }
                    wb = max(wb, out_);
                } else {                                                   // beside a bite: distance to it
                    for (int kk = -1; kk <= 1; kk++) for (int jj = -1; jj <= 1; jj++) for (int ii = -1; ii <= 1; ii++) {
                        vec3 r2;
                        vec3 sj = fracture_siteAt(n2 + vec3(ii, jj, kk), sz2, s.jitter, l2, r2);
                        r2 = fract(r2.zxy * 37.7 + r2.yzx * 11.3 + .417);
                        if (distance(fracture_lookup(sj, s), s.impact) < rad2 * (.85 + .3 * r2.z))
                            wb = max(wb, fracture_plane_u(y, uy, fSite, sj, s.origin, invR, rl, cone));
                    }
                }
            }
            float c = max(w, wb);
            if (c < sh.cell) {
                third = second; second = sh.cell; sh.next = qBest;
                sh.cell = c; bite = wb; owner = ci; qBest = q;
                sh.site = site; sh.pivot = pivot; sh.move = move; sh.rot = rot;
                sh.level = float(l); sh.size = size;
            } else if (c < second) { third = second; second = c; sh.next = q; }
            else third = min(third, c);
        }
    }

    // Owner's faces: conchoidal relief per face (a shallow dome about an initiation point with
    // arc ripples). It only removes material, so clearances and the bound to neighbours hold.
    float reliefMax = .7 * clamp(s.conchoidal, 0., .15) * sh.size;
    if (s.conchoidal > 0. && owner >= 0 && abs(sh.cell) < 2. * reliefMax + .5 * s.gap) {   // near its walls only
        int l = int(sh.level);
        vec3 nl = nL[l];
        vec3 q = sh.pivot + (p - sh.move - sh.pivot) * sh.rot;
        vec3 y = fracture_lookup(q, s), rv = q - s.origin;
        vec3 uy = (y - s.origin) * invR;
        float rl = length(rv);
        float w = -1e9, amp = clamp(s.conchoidal, 0., .15) * sh.size, maxAdd = .7 * amp;
        int m = 0;
        for (int kk = -1; kk <= 1; kk++) for (int jj = -1; jj <= 1; jj++) for (int ii = -1; ii <= 1; ii++) {
            if (m != owner) {
                vec3 tmp;
                vec3 sj = fracture_siteAt(nl + vec3(ii, jj, kk), sh.size, s.jitter, l, tmp);
                float pl = fracture_plane_u(y, uy, sh.site, sj, s.origin, invR, rl, cone);
                if (pl + maxAdd > w) {
                    vec3 e = normalize(sj - sh.site);
                    vec3 o = fracture_lookup(.5 * (sj + sh.site), s) + .3 * sh.size * cross(e, vec3(.36, .48, .8));
                    float rho = min(distance(q, o) / sh.size, 1.);
                    w = max(w, pl + amp * (.6 * rho * rho + .05 * rho * (1. - cos(22. * rho))));
                }
            }
            m++;
        }
        sh.cell = max(w, bite);
    }

    sh.id = hash13(sh.site * 31.7 + 7.1 * sh.level);
    sh.impact = distance(sh.pivot, s.impact);
    // Coarser pieces that were skipped are at least a cell away.
    if (lo > 0) { second = min(second, .75 * sz[lo]); third = min(third, .75 * sz[lo]); }
    sh.second = second; sh.third = third;
    sh.clear = max(second, 0.) + max(.5 * s.gap, .004 * size0);
    return sh;
}

// p in the rest frame of its piece: undo the throw, then the spin about the pivot.
vec3 fractureLocal(vec3 p, FractureShard sh) {
    return sh.pivot + (p - sh.move - sh.pivot) * sh.rot;
}

// The runner-up's rest-frame point, for the five-argument fractureCut.
vec3 fractureLocalNext(FractureShard sh) { return sh.next; }

Fracture fractureCut(float dBase, vec3 q, FractureShard sh, FractureSpec s) {
    float wall = -sh.cell;
    float cut = .5 * max(s.gap, 0.) - wall;
    // Grain (0..rough, wavelength ~8x its height) only matters within a few heights of the face.
    if (s.rough > 0.) cut += abs(cut) < 4. * s.rough ? s.rough * vnoise(q / (8. * s.rough) + 9.1) : .5 * s.rough;

    // Rim flakes: a flat 45-degree chamfer between a wall and the skin, present on stretches
    // of the arris only. Depth below the skin is -dBase.
    float chip = -1e3;                                                  // chip = 0: none
    if (s.chip > 0.) {
        // Flake length ~4x its depth: the size field's slope stays below 1, so the field stays marchable.
        // Away from the arris (further than the largest flake, or out in the open) the size is not needed.
        float reach = s.chip - max(wall - .5 * s.gap, 0.) - max(-dBase, 0.);
        float chipSize = reach > -.25 * s.chip && max(dBase, cut) < s.chip
            ? s.chip * smoothstep(.5, .78, vnoise(q * .3 / s.chip + 3.7)) * (.6 + .4 * vnoise(q * .6 / s.chip)) : 0.;
        chip = (reach - s.chip + chipSize) * .7071;
    }

    Fracture f;
    float fresh = max(cut, chip);
    f.own = max(dBase, fresh); f.clear = sh.clear;
    f.d = min(f.own, f.clear);
    f.interior = smoothstep(-.0015, .0015, fresh - dBase);
    f.id = sh.id; f.wall = wall; f.impact = sh.impact; f.level = sh.level;
    return f;
}

// Same cut with a tight bound to the neighbours: dBaseNext = base(fractureLocalNext(sh)) is the
// caller's base in the runner-up's frame, so the runner-up is bounded by its cell AND its base
// (its solid is inside both); only the third-nearest piece is bounded by its cell alone.
Fracture fractureCut(float dBase, float dBaseNext, vec3 q, FractureShard sh, FractureSpec s) {
    Fracture f = fractureCut(dBase, q, sh, s);
    float g = .5 * max(s.gap, 0.);
    f.clear = min(max(sh.second + g, dBaseNext), max(sh.third, 0.) + max(g, .004 * max(s.size, 1e-4)));
    f.d = min(f.own, f.clear);
    return f;
}

// Splinters hanging near the impact, kept within `explode` of the skin sphere
// |p - origin| = coneRadius. Returns (distance, id); debris = 0 returns a far distance so the
// caller's min() ignores it. Each splinter is a thin angular flake (a slab cut by two oblique
// planes) that stays inside its own grid cell, so the field is exact up to the cell border.
vec2 fractureDebris(vec3 p, FractureSpec s) {
    if (s.debris <= 0. || s.debrisSize <= 0.) return vec2(1e3, 0.);
    float cell = s.debrisSize * 6.5, fo = max(s.falloff, 1e-4);
    // Debris exists only within 1.5 * falloff of the impact; outside, skip to that sphere.
    float far = distance(p, s.impact) - 1.5 * fo - cell;
    if (far > cell) return vec2(far, 0.);
    // ... and only in the layer between the skin sphere and `explode` above it.
    float rp = distance(p, s.origin) - s.coneRadius;
    far = max(rp - max(s.explode, 0.), -rp) - 1.3 * s.debrisSize;
    if (far > .25 * cell) return vec2(far, 0.);
    vec3 c = floor(p / cell), f = p / cell - c;
    vec3 h = hash33(c + 71.3);
    // Centre in [.4, .6] of the cell and splinter reach <= 1.25 * debrisSize = .19 cell:
    // every splinter stays inside [.2, .8] of its own cell.
    vec3 centre = (c + .4 + .2 * h) * cell;
    float r = distance(centre, s.origin) - s.coneRadius;
    float dImpact = distance(centre, s.impact);
    float keep = dImpact < 1.5 * fo ? s.debris * exp(-dImpact / (.6 * fo)) : 0.;
    vec3 g = min(f, 1. - f) * cell;
    float border = min(g.x, min(g.y, g.z)) + .2 * cell;         // other cells' splinters lie beyond this
    if (hash13(c + 9.7) > keep || r < 0. || r > max(s.explode, 0.)) return vec2(border, 0.);
    vec3 k = hash33(c + 3.3);
    vec3 a = fracture_axisAngle(normalize(h.yzx - .5 + 1e-4), h.x * 6.) * (p - centre);
    vec3 e = s.debrisSize * (.3 + .7 * k.x) * vec3(1., .3 + .35 * k.y, .07 + .1 * k.z);
    float d = sdBox(a, e);
    d = max(d, dot(a.xy, normalize(vec2(.55 + .3 * k.z, 1.))) - .55 * e.y);      // oblique break across one end
    d = max(d, dot(a.xy, normalize(vec2(-.8, .35 + .5 * k.y))) - .6 * e.x);      // and a point at the other
    return vec2(min(d, border), hash13(c));
}
