// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-14-trimfacet
// 14 · trimFacet — ZBrush Trim Dynamic: flat planar cuts sliced into any SDF
//
// Models a sculptor (or a mason with a bolster, or weather on jointed rock)
// planing a rounded form into facets. Each stroke is a flat plane laid on the
// form and sunk into it; it shaves a cap off, leaving a crisp rim where it meets
// the untouched surface and a crisp ridge where it meets the next stroke. Worked
// over, the form becomes a polyhedron of intersecting planes, the original skin
// surviving only in hollows. Never adds material.
//
//          uncut     cut A      cut B (2-dab stroke)    uncut
//        .-~~~~~-.________/\_____________.______.-~~~~~~~-.
//                 rim    ridge (bevel)   soft crease  rim
//
// The cut solid is an exact intersection of half-spaces:
//     d' = max(d, P_1, ..., P_N),   P_i(p) = dot(p, m_i) - H(m_i) + delta_i,
// so every facet is a true plane, every ridge is the straight intersection of two
// planes, and a later cut removes an earlier cut's lip completely (the max cannot
// leave steps, notches or double ridges). H is the support function of a convex
// stand-in for the base: the convex hull of two ellipsoids (center0/radii0,
// center1/radii1), H(m) = max over both of dot(center, m) + |radii * m|. Each plane
// is laid tangent to the stand-in, then sunk by delta_i = Rg(m_i) (1 - cos alpha_i),
// with Rg = abc / |radii * m|^2 the Gaussian radius of curvature of the active
// ellipsoid in direction m: every cap is then about alpha_i wide in angle. Nothing in
// P depends on the base d, so facets are exactly flat whatever d is. Where the base
// is lower than the stand-in (a waist between two lobes, a hollow) no plane reaches
// it and the original skin survives, meeting the facets in a clean rim.
//
// The cut directions are a global set, independent of p (v2 picked them per point
// from the base normal, which could not guarantee that neighbouring points saw the
// same planes): a Fibonacci sphere of N = 4 pi / (1.3 angle)^2 directions (capped at
// TRIMFACET_MAX_DIRS), randomly rotated by the seed and jittered by <= .15 of their
// spacing; each direction is cut with probability `coverage`, with alpha in
// [.8, 1] x angle. Neighbouring normals are therefore >= .7 x 1.3 = .91 angle apart and
// the caps differ in depth by a bounded ratio, which keeps every facet a fat polygon: on
// a sphere stand-in the facet half-width toward a neighbour is (small-angle estimate)
// (sigma^2 - (alpha_j^2 - alpha_i^2)) / (2 sigma) >= (.83 - .36) / 1.82 = .26 angle (times
// the radius); no sliver facets. Lumps of the base below the stand-in only shrink
// facets into skin (rim), they cannot create cut-to-cut slivers.
// `stretch`: that share of the cuts are 2-dab strokes, two planes whose normals differ
// by 2 x .3 alpha along a random direction (a soft crease across the stroke).
//
//   burr    — v3: the bevel on the ridges. The two highest planes are joined by the
//             polynomial smooth max of width `burr` (rolled ridge, removes material,
//             gradient norm <= 1); the rim against the skin by half that. burr = 0:
//             exact knife ridges. (v2's burr raised a lip beside the ridge, which read
//             as a double ridge.)
//   rasp    — on 60% of the cuts, faint full-width V grooves with per-cut pitch and a
//             slow wobble across the face, faded to 0 at every ridge and rim (so the
//             field stays continuous where the winning cut changes).
//
// Spec (TrimFacetSpec)
//   center0, radii0, center1, radii1  convex stand-in (hull of two ellipsoids, axis
//              ratio <= 1.5 each), units
//   tilt       unused since v3 (cut directions no longer depend on the base normal)
//   angle      largest cut half width, rad of normal turn (cut width ~ radius x angle)
//   coverage   0..1 share of directions that get a cut (the rest keeps the original skin)
//   stretch    0..1 share of cuts that are 2-dab strokes
//   rasp       rasp groove depth (units)     raspPitch   groove spacing (units)
//   burr       ridge bevel width (units), see above
//   seed
//   Zero-safety (0 = feature off): angle, coverage, stretch, tilt, rasp, burr.
//   > 0 required: radii0, radii1 (all components), raspPitch.
//   Supported extremes: angle .2..1.2 (below .2 the direction count is capped at
//   TRIMFACET_MAX_DIRS and caps stop overlapping), coverage 0..1, stretch 0..1,
//   burr <= .1 x angle x radius, rasp <= .2 raspPitch.
// Result (TrimFacet)
//   d       distance          cut     0..1 surface belongs to a cut (vs original)
//   id      0..1 per cut (per dab)
//   crease  distance to the nearest rim or ridge (units, along the surface)
//   depth   how far the surface lies below the original (units)
//   rasp    0..1 rasp groove phase on cut faces (0/1 land, .5 floor)
// Inputs: d, p and n = unit normal of the base at p; since v3 n is only used for the
//   `crease` distance to the rim, so an approximate (e.g. analytic, noise-free) normal
//   is enough.
// Cost: N directions (25 at angle .55) x (1 hash33 + 1 hash13 + support function) per
//   call, no noise.
// Marching: planes are exact distances, the smooth max keeps |grad| <= 1 and d' >= d,
//   so the result is as good a bound as d (+ rasp slope 4 rasp / pitch).
//
// v3 changes: global plane set (exact convex polyhedron, no lips/notches/slivers);
//   `burr` is now the ridge bevel; `tilt` unused; rasp faded at creases; secondary
//   clipped cuts removed (they produced the stepped lips).

struct TrimFacetSpec {
    vec3 center0; vec3 radii0; vec3 center1; vec3 radii1; float tilt;
    float angle; float coverage; float stretch;
    float rasp; float raspPitch; float burr; float seed;
};
TrimFacetSpec trimFacetSpec() {
    return TrimFacetSpec(vec3(0), vec3(1), vec3(0), vec3(1), .1, .5, .9, .3, .0005, .02, .01, 0.);
}

struct TrimFacet { float d; float cut; float id; float crease; float depth; float rasp; };

const int   TRIMFACET_MAX_DIRS = 64;
const float TRIMFACET_SPACING = 1.3;    // direction spacing / angle
const float TRIMFACET_JITTER = .15;     // direction jitter, x spacing
const float TRIMFACET_DAB = .3;         // dab normal offset along the stroke, x alpha
const float TRIMFACET_GOLDEN = 2.39996323;

// Support function of the stand-in (hull of the two ellipsoids) and the Gaussian
// radius of curvature of whichever ellipsoid is active in direction m.
float trimFacet_support_v(vec3 m, TrimFacetSpec s, float vol0, float vol1, out float Rg) {
    vec3 r0m = s.radii0 * m, r1m = s.radii1 * m;
    float e0_2 = dot(r0m, r0m), e1_2 = dot(r1m, r1m);
    float H0 = dot(s.center0, m) + sqrt(e0_2), H1 = dot(s.center1, m) + sqrt(e1_2);
    Rg = H0 >= H1 ? vol0 / e0_2 : vol1 / e1_2;
    return max(H0, H1);
}
float trimFacet_support(vec3 m, TrimFacetSpec s, out float Rg) {
    return trimFacet_support_v(m, s, s.radii0.x * s.radii0.y * s.radii0.z, s.radii1.x * s.radii1.y * s.radii1.z, Rg);
}

// Polynomial smooth max of width k (k = 0: max). Removes material; |grad| <= 1.
float trimFacet_smax(float a, float b, float k) {
    if (k <= 0.) return max(a, b);
    float h = max(k - abs(a - b), 0.) / k;
    return max(a, b) + h * h * k * .25;
}

TrimFacet trimFacet(float d, vec3 p, vec3 n, TrimFacetSpec s) {
    TrimFacet r = TrimFacet(d, 0., 0., 1e9, max(0., -d), 0.);
    if (s.angle <= 0. || s.coverage <= 0.) return r;                    // no cuts
    float sigma = TRIMFACET_SPACING * s.angle;
    int N = int(clamp(4. * PI / (sigma * sigma), 2., float(TRIMFACET_MAX_DIRS)));
    float invN = 2. / float(N), invCov = 1. / s.coverage;
    float vol0 = s.radii0.x * s.radii0.y * s.radii0.z, vol1 = s.radii1.x * s.radii1.y * s.radii1.z;
    // Seeded global rotation of the direction set (orthonormal frame from two hashes).
    vec3 ra = normalize(hash33(vec3(s.seed, 1.3, 7.7)) - .5 + vec3(0, 0, 1e-3));
    vec3 rb = normalize(cross(ra, normalize(hash33(vec3(s.seed, 4.1, 2.9)) - .5 + vec3(1e-3, 0, 0))));
    mat3 R = mat3(rb, cross(ra, rb), ra);

    float P1 = -1e9, P2 = -1e9, id1 = 0.;
    vec3 m1 = n, m2 = n;
    vec3 winM = n, winDir = vec3(1, 0, 0), winH = vec3(0);
    float winHz = 0.;
    bool winHasDir = false;
    for (int i = 0; i < TRIMFACET_MAX_DIRS; i++) {
        if (i >= N) break;
        float fi = float(i);
        vec3 h = hash33(vec3(fi, s.seed, 3.3));
        if (h.x >= s.coverage) continue;
        // Fibonacci direction i, jittered in its tangent plane.
        float z = 1. - (fi + .5) * invN, rr = sqrt(max(0., 1. - z * z)), ph = TRIMFACET_GOLDEN * fi;
        vec3 m = R * vec3(rr * cos(ph), rr * sin(ph), z);
        vec3 t1 = normalize(cross(m, abs(m.y) < .9 ? vec3(0, 1, 0) : vec3(1, 0, 0))), t2 = cross(m, t1);
        float ja = TAU * h.y, jr = TRIMFACET_JITTER * sigma * sqrt(h.z);
        m = normalize(m + jr * (cos(ja) * t1 + sin(ja) * t2));
        float alpha = s.angle * (.8 + .2 * h.x * invCov);
        float omca = 1. - cos(alpha);
        float hz = hash13(vec3(fi, s.seed, 7.1));
        bool stroke = fract(hz * 13.7) < s.stretch;
        if (!stroke) {
            float Rg, Hj = trimFacet_support_v(m, s, vol0, vol1, Rg);
            float P = dot(p, m) - Hj + Rg * omca;
            if (P > P1) {
                P2 = P1; m2 = m1; P1 = P; m1 = m;
                id1 = fract(h.y * 7.3); winM = m; winH = h; winHz = hz; winHasDir = false;
            } else if (P > P2) { P2 = P; m2 = m; }
        } else {
            t1 = normalize(cross(m, abs(m.y) < .9 ? vec3(0, 1, 0) : vec3(1, 0, 0))); t2 = cross(m, t1);
            float th = TAU * hz;
            vec3 dir = cos(th) * t1 + sin(th) * t2;
            vec3 stepD = (TRIMFACET_DAB * alpha) * dir;
            for (int j = 0; j < 2; j++) {
                vec3 mj = normalize(j == 0 ? m - stepD : m + stepD);
                float Rg, Hj = trimFacet_support_v(mj, s, vol0, vol1, Rg);
                float P = dot(p, mj) - Hj + Rg * omca;
                if (P > P1) {
                    P2 = P1; m2 = m1; P1 = P; m1 = mj;
                    id1 = fract(h.y * 7.3 + float(j) * .37); winM = m; winDir = dir; winH = h; winHasDir = true;
                } else if (P > P2) { P2 = P; m2 = mj; }
            }
        }
    }
    if (P1 < -1e8) return r;

    // Rasp phase: computed once for the winning facet only.
    float ph1 = 0., gr1 = 0.;
    if (s.rasp > 0. && winH.z < .6) {
        if (!winHasDir) {
            vec3 t1 = normalize(cross(winM, abs(winM.y) < .9 ? vec3(0, 1, 0) : vec3(1, 0, 0))), t2 = cross(winM, t1);
            float th = TAU * winHz;
            winDir = cos(th) * t1 + sin(th) * t2;
        }
        float pitch = s.raspPitch * (.75 + .5 * winH.z);
        ph1 = fract((dot(p, cross(winM, winDir)) + .35 * pitch * sin(TAU * dot(p, winDir) / (9. * pitch))) / pitch + winH.y * 9.);
        gr1 = 1. - abs(2. * ph1 - 1.);
    }

    // Ridge bevel between the two highest cuts, then the rim against the original.
    float cutv = P2 > -1e8 ? trimFacet_smax(P1, P2, s.burr) : P1;
    // Rasp only well inside a facet: faded to 0 at the ridge (P1 = P2) and the rim (P1 = d).
    float inside = min(P1 - P2, P1 - d);
    cutv += gr1 * clamp(inside / 4., 0., s.rasp);
    r.d = trimFacet_smax(d, cutv, .5 * s.burr);
    r.cut = smoothstep(0., max(.25 * s.burr, 1e-4), cutv - d);
    r.id = id1;
    r.rasp = r.cut * ph1;
    // Distance to the rim (cut meets original) and to the ridge (cut meets cut): value
    // difference over the difference of the two gradients.
    float rim = abs(P1 - d) / max(length(m1 - n), 1e-3);
    float ridge = P2 > d ? abs(P1 - P2) / max(length(m1 - m2), 1e-3) : 1e9;   // only where both cut
    r.crease = min(rim, ridge);
    return r;
}
