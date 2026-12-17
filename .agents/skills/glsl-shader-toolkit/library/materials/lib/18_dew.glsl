// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-materials-lib-18-dew
// =============================================================================
// 18 · dew — sessile water drops on a leaf: contact angle, gravity, lens optics
// =============================================================================
// Real structure. A dew drop resting on a leaf is a sessile drop: a body of
// water bounded by a liquid–air interface that meets the solid along a closed
// contact line at the contact angle θ (Young: set by the leaf's surface
// chemistry and micro-roughness — ≈ 60–80° on a wettable leaf, ≈ 90–110° on an
// ordinary waxy cuticle, ≈ 150–165° on a superhydrophobic lotus-like leaf).
// Below the capillary length ℓc = √(γ/ρg) ≈ 2.7 mm surface tension wins and the
// interface is a spherical cap; above it gravity flattens the drop into a
// puddle whose height saturates at h∞ = 2·ℓc·sin(θ/2) while the edge keeps θ.
// The contact line is pinned by chemical/topographic defects (veins, wax
// crystals), so it is slightly irregular, and on an inclined leaf the drop sags:
// the downhill (advancing) angle grows and the uphill (receding) one shrinks.
// Optically each drop is a plano-convex lens resting on the leaf: looking in you
// see the leaf under it magnified and displaced (veins bent/compressed toward
// the rim), a Fresnel reflection of the sky/softbox on top, a dark band at the
// rim where refracted rays strike the contact corner (and, for beads, total
// internal reflection at the lower wall), and on the leaf the drop casts a
// shadow that contains a bright focused caustic.
//
// Section through one drop in its attachment frame (z along the leaf normal n):
//
//                 ← c →                       c   flat-top half width (puddle, 0 = cap)
//              .-''''''-.        ── z = h      ρ   radius of the edge/cap circle
//           .'     ·      '.                   h   height = ρ(1 − cos θ) (Bond-limited)
//          /    centre line \    ── z = zc     zc  = −ρ cos θ (centre height; < 0 for θ < 90°)
//   ──────'·──────────────────'──── z = 0      a   contact radius = c + ρ sin θ
//         θ ↑ contact line          z = −sink  water filling grooves under the base
//
// The body is a disc of radius c swept by a sphere of radius ρ (exact SDF of a
// revolved segment), clipped by the attachment plane: c = 0 gives the exact
// spherical cap of the zero-gravity drop, c > 0 a Bond-flattened puddle whose
// rim still meets the plane at exactly θ.
//
// Coordinates & units. World units (the hero scene uses 1 unit = 40 mm). The
// attachment frame is caller supplied: origin o (a point of the leaf's local
// tangent plane, normally the leaf surface under the drop centre), normal n,
// tangent t (sag direction, normally downhill). Cap-local coordinates
// local = (u along t, v along b = n × t, z along n).
//
// Gravity. capLength = ℓc in world units (water 2.7 mm = .068 at 40 mm/unit).
// The contact radius a is kept (pinned line, which is what the scatter places);
// the height becomes h = h0 / (1 + (h0/h∞)^4)^(1/4) (smooth min of the zero-g
// height h0 and the Bond plateau h∞), ρ = h / (1 − cos θ), c = a − ρ sin θ.
//
// Spec (DewSpec)                                               default  range
//   origin      attachment point (on the leaf), world            (0,0,0)
//   normal      attachment plane normal (normalised, 0 → +y)      (0,1,0)
//   tangent     sag / downhill direction (projected into plane)  (1,0,0)
//   capLength   capillary length ℓc, world units; 0 = no gravity  .068    [0, ∞)
//   hysteresis  contact-line pinning wobble, fraction of radius   .04     [0, .3]
//   sag         advancing/receding shear of the cap along t per   0       [0, 1]
//               unit height (≈ tan of the angle shift at the rims)
//   sink        base extension below the plane, world (fills      0       [0, .01]
//               impressed veins under the drop)
//   seed        drop id; also seeds the contact-line wobble       0
//
// Result. `dewCap(p, radius, angle)` keeps the draft signature and returns the
// draft struct DewCap {d, rim, height} unchanged (draft scenes compile
// verbatim). The spec overload returns DewDrop:
//   d        signed distance (Lipschitz-normalised, see below)
//   rim      draft meaning: 1 at the base, 0 above 40 % of the height
//   height   local z / h, 0..1
//   id       spec.seed
//   local    cap-local coordinates (u, v, z), world units
//   contact  contact-line mask: 1 on the contact line, 0 at > .12·a from it
//   n, t, b  attachment frame
//   theta    contact angle used (clamped to [.05, π − .05])
//   contactR a;  rho ρ;  capH h;  flatness c / a (0 = spherical cap, → 1 puddle)
//
// Scatter (dewScatter*). Drops are placed on a staggered grid (rows shifted by
// a per-row hash, so no columns line up) in the caller's 2D surface
// parameterisation (the scene uses world xz of a height-field leaf). Each cell
// holds at most one drop whose world footprint (radius rh incl. bulge, wobble,
// sag and tilt) lies entirely inside the cell with a gap, so drops of one layer
// can never overlap and a map() only evaluates the drop of the cell containing
// p plus a wall bound for all others. Layers of different cell size give the
// size distribution (few large, many small); a smaller-layer drop is rejected
// deterministically when it clashes with an accepted larger-layer drop
// (dewScatterClash). Sizes inside a layer are drawn as the volume-equivalent sphere radius
// r = mix(rMin, rMax, ξ^skew) (dew condenses volume), converted to the contact radius
// a = dewContactRadius(4/3·π·r³, θ): a lotus bead (θ 150°) of the same water has half the
// contact radius of a waxy-leaf lens cap (θ 110°).
// The caller evaluates its own fields at the candidate and passes them in:
//   downhill (−∇height)  → `roll` moves the drop downhill inside its cell slack
//                          (lotus beads gather in valleys);
//   boundary SDF         → drop kept only if boundary < −(rh + margin), i.e.
//                          the whole footprint plus margin is on the leaf;
//   attract 0..1         → existence probability density·mix(1, attract, veinBias)
//                          (veins / depressions / rim attract water).
// DewScatterSpec                                               default  range
//   cell        cell size, world                                  .2      > 0
//   rMin, rMax  volume-equivalent radius range, world             .02,.07 (footprint shrunk to fit cell)
//   sizeSkew    exponent on ξ (higher → more small drops)         2.5     [.2, 6]
//   density     existence probability                             .6      [0, 1]
//   veinBias    weight of `attract` on existence                  .6      [0, 1]
//   theta       mean contact angle, radians                       1.833   (105°)
//   thetaVar    ± contact angle spread, radians                   .15     [0, .5]
//   roll        fraction of the slack moved downhill              0       [0, 1]
//   capLength   ℓc (for the footprint)                            .068
//   hysteresis  (for the footprint)                               .04
//   sag         (for the footprint)                               0
//   gap         clearance between footprint and cell wall          .004    ≥ 0
//   margin      extra clearance to the boundary beyond rh          .01     ≥ 0
//   seed        layer seed                                        0
// A footprint that does not fit the cell is shrunk (a scaled) to fit.
// Scatter calls, in order: dewScatterCell(x) / dewScatterCellId(id) → DewCell
// {id, centre, wall}; dewScatterSeed(cell) → DewSeed {c, jit, a, theta, rh, rnd,
// id, keep, h, foot0} (hash only; a = 0 when rnd ≥ density); dewScatterMaybe
// (cheap existence pre-test); dewScatterPlace(seed, cell, downhill, tiltSin);
// dewScatterAccept(seed, boundary, attract); dewScatterClash(a, b, gap).
// Bounds for marching (hash only, no caller fields): dewScatterTop(spec, tilt)
// (layer max height), dewScatterSeedTop(seed, ...) and dewScatterSeedBox(seed,
// cell, tilt) (world box containing the footprint for any downhill/tilt).
//
// Optics. dewTrace() refracts the view ray into the drop (n = 1.333, exact
// unpolarised Fresnel), then sphere-traces the interior of the same SDF to the
// first event: the attachment plane (→ foot point on the leaf, which the caller
// refines onto its real surface and shades there), or the wall (→ refraction
// out, or total internal reflection and a second/third leg). It returns the
// foot, the leg direction, the transmitted throughput, bounces and the path
// length. dewCaustic() is the analytic irradiance factor of the sun through
// one drop on the attachment plane: the silhouette shadow (union of the cap's
// cross-sections at 4 heights projected along L); inside it, beyond the contact
// disc .1 (light redirected), under the drop the unfocused transmitted share
// .45·T·Rmax²/a² of the flux, plus a Gaussian focused spot on the line through
// the cap centre parallel to L, radius from the paraxial focal length
// f = nρ/(n − 1) ≈ 4ρ (rs = A·|1 − D/f| + c + .08ρ, A = .85·Rmax, D = path from
// the entry point to the plane), peak .55·T·Rmax²/rs² capped at 12. Beads
// (θ > 90°, zc > 0) put the spot on the far side, in their own shadow.
//
// Numerical bounds. The wobble scales the in-plane radius by 1/(1 + w(φ)),
// |w| ≤ hyst, |w'| ≤ 3.8·hyst; sag shears by ≤ sag per unit height. The
// returned distance is divided by lip = (1 + sag)·√((1/(1−hy))² +
// (3.8·hy/(1−hy)²)²) (1.19 at the default .04), so it never over-estimates.
// Clipping by the plane is a max() of two bounds (exact outside the rim
// corner). The wobble uses sin(3φ), sin(5φ) built from (x, y)/r by Chebyshev
// recursion (no atan, no wrap seam; only for r > 1e-7, where it is continuous
// as r·w → 0). θ is clamped to [.05, π − .05] so
// 1 − cos θ ≥ 1.2e-3 and sin θ ≥ .05; all radii are floored at 1e-5.
// Recommended STEP_SCALE .9 (lip99 .90 in the hero; the scene's leaf relief
// sets its own bound).
// dewTrace: entry re-projected with 10 sphere-trace steps along the view ray;
// 3 legs × 20 interior steps (start .01ρ inside, step floor 2e-3·ρ, wall at
// |d| < 2e-4·ρ); dewShapeNormal uses a tetrahedral difference with eps = 1e-3·ρ.
//
// Public signatures:
//   DewCap  dewCap(vec3 p, float radius, float angle)                 (draft)
//   DewDrop dewCap(vec3 p, float radius, float angle, DewSpec s)
//   DewSpec dewSpec();  DewShape dewShape(radius, angle, s);
//   float   dewShapeDist(DewShape, p[, out q, out r]);  vec3 dewShapeNormal(DewShape, p)
//   float   dewSphereRadius(contactR, angle);  float dewContactRadius(volume, angle)
//   vec4    dewProfile(a, angle, capLength) → (ρ, c, h, zc);  float dewFootprint(...)
//   float   dewFresnel(cosi, eta);  DewOptics dewTrace(DewShape, p, n, rd)
//           (foot, exitPos, dir, throughput, onLeaf, bounces, path, entryF)
//   float   dewCaustic(DewShape, x, L);  dewScatter* (above)
//
// Changes from the draft. The draft was a sphere clipped at y = 0 in world
// space, one global angle, no frame, no gravity, `rim` a height ramp, optics in
// the scene as a fake angular "caustic" pattern on a flat colour. Now: an
// arbitrary attachment frame (drops sit on a curved leaf following its normal),
// Bond-number flattening to puddles with the contact angle preserved,
// contact-line pinning wobble, advancing/receding sag, groove-filling base;
// DewDrop result with frame, cap-local coords, contact-line mask and the shape
// parameters; a scatter with layered size distribution, deterministic
// non-overlap and caller-supplied boundary exclusion/attraction/rolling; a
// physical lens trace and an analytic shadow+caustic. `dewCap(p, radius, angle)`
// keeps its signature and struct; `radius` is still the zero-gravity sphere
// radius (contact radius = radius·sin θ) and the default spec applies gravity
// (ℓc = .068) and a .04 pinning wobble.
//
// Known limitations. The puddle profile is a swept circle, not the exact
// Young–Laplace profile (heights and the edge angle are right, the transition
// is approximate). The wobble rescales the whole cross-section, not only the
// contact line. dewCaustic ignores wobble/sag, uses a 4-disc silhouette and a
// Gaussian spot (no caustic ring/cusp structure, no dispersion). dewTrace
// follows only the dominant leg at a partially reflecting wall (transmission)
// and stops after 3 legs. Drops are confined to their cell, so two drops of
// one layer never merge into one large puddle and rolling is limited to the
// cell slack. The leaf beneath is approximated by its tangent plane for the
// trace; the caller refines the foot onto its real surface. Gravity flattens
// along the attachment normal, not true vertical (on a tilted leaf the sag
// shear stands in for the downhill bulge), and flattening keeps the contact
// radius (pinned line) rather than the volume. The scatter's sizes are
// volume-equivalent only before Bond flattening and shrink-to-fit.
// =============================================================================

const float DEW_N_WATER = 1.333;

struct DewSpec {
    vec3 origin, normal, tangent;
    float capLength, hysteresis, sag, sink, seed;
};
DewSpec dewSpec() { return DewSpec(vec3(0), vec3(0, 1, 0), vec3(1, 0, 0), .068, .04, 0., 0., 0.); }

// Draft result, unchanged.
struct DewCap { float d; float rim; float height; };

struct DewDrop {
    float d, rim, height;
    float id;
    vec3 local;
    float contact;
    vec3 n, t, b;
    float theta, contactR, rho, capH, flatness;
};

// Resolved geometry of one drop.
struct DewShape {
    vec3 o, n, t, b;
    float theta, a, rho, c, h, zc, hyst, sag, sink, lip;
    vec4 ph;   // wobble phases (cos a3, sin a3, cos a5, sin a5) from the seed
};

float dewClampTheta(float angle) { return clamp(angle, .05, PI - .05); }

// Zero-gravity sphere radius of a cap with contact radius a and contact angle θ.
float dewSphereRadius(float contactR, float angle) { return max(contactR, 0.) / sin(dewClampTheta(angle)); }

// Contact radius of a zero-gravity cap of volume V: V = πR³(2 − 3cosθ + cos³θ)/3.
float dewContactRadius(float volume, float angle) {
    float th = dewClampTheta(angle), c = cos(th);
    float f = (2. - 3. * c + c * c * c) / 3.;
    return pow(max(volume, 0.) / (PI * f), 1. / 3.) * sin(th);
}

// Bond-limited profile for contact radius a: (rho, c, h, zc).
vec4 dewProfile(float a, float angle, float capLength) {
    float th = dewClampTheta(angle), ct = cos(th), st = sin(th);
    a = max(a, 1e-5);
    float rho0 = a / st;
    float h0 = rho0 * (1. - ct), h = h0;
    if (capLength > 0.) {
        float q = h0 / (2. * capLength * sin(.5 * th));
        h = h0 / sqrt(sqrt(1. + q * q * q * q));
    }
    float rho = max(h / (1. - ct), 1e-5);
    return vec4(rho, max(a - rho * st, 0.), h, -rho * ct);
}

// Horizontal footprint radius (contact disc or bead bulge, + wobble, sag, tilt lean).
float dewFootprint(float a, float angle, float capLength, float hyst, float sag, float tiltSin) {
    vec4 pr = dewProfile(a, angle, capLength);
    float r = dewClampTheta(angle) > .5 * PI ? pr.y + pr.x : max(a, 1e-5);
    float hy = clamp(hyst, 0., .3);
    return r * (1. + hy) + pr.z * (clamp(sag, 0., 1.) + clamp(tiltSin, 0., 1.));
}

DewShape dewShape(float radius, float angle, DewSpec s) {
    float th = dewClampTheta(angle);
    vec4 pr = dewProfile(max(radius, 1e-5) * sin(th), th, s.capLength);
    vec3 n = dot(s.normal, s.normal) > 1e-12 ? normalize(s.normal) : vec3(0, 1, 0);
    vec3 t = s.tangent - n * dot(s.tangent, n);
    if (dot(t, t) < 1e-10) t = abs(n.y) < .9 ? cross(n, vec3(0, 1, 0)) : cross(n, vec3(1, 0, 0));
    t = normalize(t);
    vec3 b = cross(n, t);
    float hy = clamp(s.hysteresis, 0., .3), sg = clamp(s.sag, 0., 1.);
    float im = 1. / (1. - hy);
    float lip = (1. + sg) * sqrt(im * im + pow(3.8 * hy * im * im, 2.));
    float a3 = TAU * hash11(s.seed * 1.37 + .11), a5 = TAU * hash11(s.seed * 2.71 + .53);
    return DewShape(s.origin, n, t, b, th, max(radius, 1e-5) * sin(th), pr.x, pr.y, pr.z, pr.w,
                    hy, sg, clamp(s.sink, 0., .05), lip, vec4(cos(a3), sin(a3), cos(a5), sin(a5)));
}

// Signed distance of the drop body; q = cap-local coords, r = wobble-scaled radius.
float dewShapeDist(DewShape s, vec3 p, out vec3 q, out float r) {
    vec3 d = p - s.o;
    q = vec3(dot(d, s.t), dot(d, s.b), dot(d, s.n));
    vec2 xy = q.xy - vec2(s.sag * max(q.z, 0.), 0.);
    r = length(xy);
    if (s.hyst > 0. && r > 1e-7) {
        // w = .6 sin(3φ + a3) + .4 sin(5φ + a5) via Chebyshev multiples of (cos φ, sin φ): no atan.
        vec2 e1 = xy / r;
        vec2 e2 = vec2(e1.x * e1.x - e1.y * e1.y, 2. * e1.x * e1.y);
        vec2 e3 = vec2(e2.x * e1.x - e2.y * e1.y, e2.y * e1.x + e2.x * e1.y);
        vec2 e5 = vec2(e3.x * e2.x - e3.y * e2.y, e3.y * e2.x + e3.x * e2.y);
        float w = .6 * (e3.y * s.ph.x + e3.x * s.ph.y) + .4 * (e5.y * s.ph.z + e5.x * s.ph.w);
        r /= 1. + s.hyst * w;
    }
    float e = length(vec2(max(r - s.c, 0.), q.z - s.zc)) - s.rho;
    return max(e, -q.z - s.sink) / s.lip;
}
float dewShapeDist(DewShape s, vec3 p) { vec3 q; float r; return dewShapeDist(s, p, q, r); }

vec3 dewShapeNormal(DewShape s, vec3 p) {
    vec2 e = vec2(1, -1) * max(1e-3 * s.rho, 1e-6);
    vec3 g = e.xyy * dewShapeDist(s, p + e.xyy) + e.yyx * dewShapeDist(s, p + e.yyx)
           + e.yxy * dewShapeDist(s, p + e.yxy) + e.xxx * dewShapeDist(s, p + e.xxx);
    return dot(g, g) > 1e-30 ? normalize(g) : s.n;
}

DewDrop dewCap(vec3 p, float radius, float angle, DewSpec s) {
    DewShape sh = dewShape(radius, angle, s);
    vec3 q; float r;
    float d = dewShapeDist(sh, p, q, r);
    float hh = max(sh.h, 1e-6);
    float contact = fallstep(0., max(.12 * sh.a, 1e-6), length(vec2(r - sh.a, q.z)));
    return DewDrop(d, fallstep(0., .4 * hh, q.z), sat(q.z / hh), s.seed, q, contact,
                   sh.n, sh.t, sh.b, sh.theta, sh.a, sh.rho, sh.h, sh.c / max(sh.a, 1e-5));
}

// Draft entry point: sphere radius `radius`, contact angle `angle`, plane y = 0.
DewCap dewCap(vec3 p, float radius, float angle) {
    DewDrop r = dewCap(p, radius, angle, dewSpec());
    return DewCap(r.d, r.rim, r.height);
}

// ------------------------------------------------------------------ optics
// Exact unpolarised Fresnel reflectance; eta = n_transmitted / n_incident.
float dewFresnel(float cosi, float eta) {
    float c = clamp(cosi, 0., 1.);
    float s2 = (1. - c * c) / (eta * eta);
    if (s2 >= 1.) return 1.;
    float ct = sqrt(1. - s2);
    float rs = (c - eta * ct) / (c + eta * ct);
    float rp = (eta * c - ct) / (eta * c + ct);
    return .5 * (rs * rs + rp * rp);
}

struct DewOptics {
    vec3 foot;        // end of the last leg: on the attachment plane when onLeaf > 0
    vec3 exitPos;     // where the last leg leaves the water (onLeaf != 1), else = foot
    vec3 dir;         // direction of the last leg (refracted out of the drop when onLeaf != 1)
    float throughput; // product of Fresnel transmissions / internal reflections
    float onLeaf;     // 1 foot under the drop, 2 leaf plane reached through the wall, 0 environment
    float bounces;    // internal reflections taken
    float path;       // path length inside the water
    float entryF;     // Fresnel reflectance at the entry point
};

// p, n: hit point and outward normal on the drop; rd: view ray. The entry point is first
// re-projected onto the drop along rd (a march hit is only accurate to HIT_EPS·t, which is a
// sizeable fraction of a .2 mm drop) and the normal is re-taken from the drop alone (the scene
// normal near the contact line mixes in the leaf).
DewOptics dewTrace(DewShape s, vec3 p, vec3 n, vec3 rd) {
    vec3 e = p - rd * (.05 * s.rho + 4e-4);
    for (int i = 0; i < 10; i++) e += rd * dewShapeDist(s, e);
    vec3 ne = dewShapeNormal(s, e);
    if (dot(ne, rd) < 0. && abs(dewShapeDist(s, e)) < 1e-3 * s.rho + 1e-5) { p = e; n = ne; }
    float F = dewFresnel(dot(n, -rd), DEW_N_WATER);
    vec3 dir = refract(rd, n, 1. / DEW_N_WATER);
    if (dot(dir, dir) < .5) dir = rd;
    DewOptics o = DewOptics(p, p, dir, 1. - F, 0., 0., 0., F);
    vec3 pos = p - n * (.01 * s.rho);
    float eps = 2e-4 * s.rho + 1e-7;
    for (int k = 0; k < 3; k++) {
        float dz = dot(dir, s.n), zl = dot(pos - s.o, s.n);
        float tPlane = dz < -1e-5 ? max(zl, 0.) / -dz : 1e9;
        float tt = 0.;
        bool wall = false;
        for (int i = 0; i < 20; i++) {
            if (tt >= tPlane) break;
            float d = dewShapeDist(s, pos + dir * tt);
            if (d > -eps) { wall = true; break; }
            tt += max(-d, 2e-3 * s.rho);
        }
        if (!wall || tt >= tPlane) {
            o.foot = pos + dir * tPlane; o.exitPos = o.foot; o.path += tPlane; o.onLeaf = 1.; o.dir = dir;
            return o;
        }
        pos += dir * tt; o.path += tt;
        vec3 wn = dewShapeNormal(s, pos);
        float ci = max(dot(dir, wn), 0.);
        float Fi = dewFresnel(ci, 1. / DEW_N_WATER);
        vec3 out_ = refract(dir, -wn, DEW_N_WATER);
        if (dot(out_, out_) > .5 && (Fi < .5 || k == 2)) {
            o.throughput *= 1. - Fi; o.dir = out_; o.foot = pos; o.exitPos = pos;
            float oz = dot(out_, s.n), pz = dot(pos - s.o, s.n);
            if (oz < -1e-3) { o.foot = pos + out_ * (max(pz, 0.) / -oz); o.onLeaf = 2.; }
            return o;
        }
        o.throughput *= Fi; o.bounces += 1.;
        dir = reflect(dir, wn);
        pos -= wn * eps * 4.;
    }
    o.dir = dir; o.foot = pos; o.exitPos = pos;
    return o;
}

// Sun irradiance factor at world point x (on the leaf near the attachment plane) caused by
// this drop: 1 outside its shadow; in the shadow beyond the contact line .3 (water transmits most
// light; the redirected share leaves the core grey, not black); under the drop the transmitted
// flux not focused into the spot spread over the contact disc (.45·T·Rmax²/a²); the focused
// caustic spot (peak ≤ 12); and the rim caustic crescent: rays entering the far flank are bent
// steeply down and pile up just outside the contact line on the side away from the light
// (width .18a, peak 2.2·T, ∝ cos² of the angle to the shadow axis).
float dewCaustic(DewShape s, vec3 x, vec3 L) {
    vec3 d = x - s.o;
    vec2 X = vec2(dot(d, s.t), dot(d, s.b));
    vec3 Ll = vec3(dot(L, s.t), dot(L, s.b), dot(L, s.n));
    if (Ll.z <= .02) return 1.;
    vec2 k = Ll.xy / Ll.z;
    float zb = clamp(s.zc, 0., s.h);
    float soft = .06 * s.a + 1e-5;
    float mask = 0.;
    for (int i = 0; i < 4; i++) {
        float z = i == 0 ? 0. : (i == 1 ? zb : mix(zb, s.h, i == 2 ? .5 : .85));
        float dz = z - s.zc;
        float R = s.c + sqrt(max(s.rho * s.rho - dz * dz, 0.));
        mask = max(mask, fallstep(-soft, soft, length(X + k * z) - R));
    }
    float Rm = s.theta > .5 * PI ? s.c + s.rho : s.a;
    float A = .85 * Rm;
    float D = clamp(s.zc + s.rho * Ll.z, 0., s.h) / Ll.z;
    float f = DEW_N_WATER / (DEW_N_WATER - 1.) * s.rho;
    float rs = A * abs(1. - D / f) + s.c + .05 * s.rho + 1e-5;
    vec2 S = -k * s.zc;
    float conc = min(.55 * .85 * Rm * Rm / (rs * rs), 12.);
    float spot = conc * exp(-dot(X - S, X - S) / (rs * rs));
    float inFoot = fallstep(-soft, soft, length(X) - s.a);
    float baseIn = min(.45 * .85 * Rm * Rm / max(s.a * s.a, 1e-10), 2.);
    float rX = length(X);
    vec2 kh = length(k) > 1e-4 ? -k / length(k) : vec2(0);
    float side = rX > 1e-6 ? max(dot(X / rX, kh), 0.) : 0.;
    float w = (rX - 1.08 * s.a) / (.18 * s.a + 1e-6);
    float crescent = 2.2 * .85 * side * side * exp(-w * w) * min(length(k) * 2., 1.);
    return mix(1., mix(.3, baseIn, inFoot) + spot + crescent, mask);
}

// ------------------------------------------------------------------ scatter
struct DewScatterSpec {
    float cell, rMin, rMax, sizeSkew, density, veinBias, theta, thetaVar, roll;
    float capLength, hysteresis, sag, gap, margin, seed;
};
DewScatterSpec dewScatterSpec() {
    return DewScatterSpec(.2, .02, .07, 2.5, .6, .6, 1.833, .15, 0., .068, .04, 0., .004, .01, 0.);
}

struct DewCell { vec2 id; vec2 centre; float wall; };

// Staggered grid: rows of height `cell`, each row shifted by a hashed fraction of a cell.
DewCell dewScatterCellId(vec2 id, DewScatterSpec s) {
    float g = max(s.cell, 1e-4);
    float off = hash11(id.y * 7.13 + s.seed * 31.7 + .5) * g;
    return DewCell(id, vec2((id.x + .5) * g + off, (id.y + .5) * g), 0.);
}
DewCell dewScatterCell(vec2 x, DewScatterSpec s) {
    float g = max(s.cell, 1e-4);
    float row = floor(x.y / g);
    float off = hash11(row * 7.13 + s.seed * 31.7 + .5) * g;
    float col = floor((x.x - off) / g);
    vec2 f = x - vec2(col * g + off, row * g);
    float wall = min(min(f.x, g - f.x), min(f.y, g - f.y));
    return DewCell(vec2(col, row), vec2((col + .5) * g + off, (row + .5) * g), wall);
}

// h = Bond-limited height and foot0 = untilted footprint radius of the drawn size (cached so the
// per-step bounds below cost no transcendentals).
struct DewSeed { vec2 c; vec2 jit; float a, theta, rh, rnd, id, keep, h, foot0; };

// Candidate of one cell: size, angle, jitter, existence draw (keep = 0 until accepted). A cell
// that cannot hold a drop (rnd >= density) returns a = 0 without evaluating its size.
DewSeed dewScatterSeed(DewCell cell, DewScatterSpec s) {
    vec2 k = cell.id + s.seed * vec2(17.13, 5.71);
    vec3 h = hash32(k + 11.3);
    vec2 j = hash22(k * 1.7 + 3.1) * 2. - 1.;
    if (h.z >= clamp(s.density, 0., 1.)) return DewSeed(cell.centre, j, 0., s.theta, 0., h.z, 0., 0., 0., 0.);
    float th = dewClampTheta(s.theta + s.thetaVar * (2. * h.y - 1.));
    float r = max(mix(s.rMin, s.rMax, pow(h.x, max(s.sizeSkew, .05))), 0.);
    float a = max(dewContactRadius(4.18879 * r * r * r, th), 0.);
    vec4 pr = dewProfile(a, th, s.capLength);
    float foot0 = (th > .5 * PI ? pr.y + pr.x : max(a, 1e-5)) * (1. + clamp(s.hysteresis, 0., .3))
                + pr.z * clamp(s.sag, 0., 1.);
    return DewSeed(cell.centre, j, a, th, 0., h.z, hash12(k + 41.9), 0., pr.z, foot0);
}

// Footprint, fit into the cell, position (jitter + downhill roll inside the slack).
void dewScatterPlace(inout DewSeed k, DewCell cell, vec2 downhill, float tiltSin, DewScatterSpec s) {
    float maxR = max(.5 * s.cell - s.gap, 0.);
    k.rh = k.foot0 + k.h * clamp(tiltSin, 0., 1.);
    if (k.rh > maxR) {
        float f = maxR / max(k.rh, 1e-6);
        k.a *= f;
        k.rh = min(dewFootprint(k.a, k.theta, s.capLength, s.hysteresis, s.sag, tiltSin), maxR);
    }
    float slack = max(maxR - k.rh, 0.);
    float gl = length(downhill);
    vec2 rollDir = gl > 1e-6 ? downhill / gl * smoothstep(0., .05, gl) : vec2(0);
    vec2 j = clamp(mix(k.jit, rollDir, clamp(s.roll, 0., 1.)), -1., 1.);
    k.c = cell.centre + slack * j;
}

// World box (lo.xy, hi.xy) containing a candidate's footprint for any tilt <= tiltSin and any
// downhill direction, from the hashes alone (lets a caller skip a cell before evaluating its fields).
vec4 dewScatterSeedBox(DewSeed k, DewCell cell, float tiltSin, DewScatterSpec s) {
    float maxR = max(.5 * s.cell - s.gap, 0.);
    float rhi = min(k.foot0 + k.h * clamp(tiltSin, 0., 1.), maxR);
    float ro = clamp(s.roll, 0., 1.);
    vec2 jlo = clamp(k.jit * (1. - ro) - ro, -1., 1.), jhi = clamp(k.jit * (1. - ro) + ro, -1., 1.);
    return vec4(cell.centre + maxR * jlo - rhi * (1. + jlo), cell.centre + maxR * jhi + rhi * (1. - jhi));
}

// boundary: caller's SDF at k.c (negative inside); attract 0..1 at k.c.
void dewScatterAccept(inout DewSeed k, float boundary, float attract, DewScatterSpec s) {
    float p = clamp(s.density, 0., 1.) * mix(1., sat(attract), clamp(s.veinBias, 0., 1.));
    k.keep = (k.rnd < p && k.a > 1e-5 && boundary < -(k.rh + max(s.margin, 0.))) ? 1. : 0.;
}

// Cheap pre-test before the caller evaluates its fields: false = the cell is certainly empty
// (acceptance probability is at most `density`).
bool dewScatterMaybe(DewSeed k, DewScatterSpec s) { return k.rnd < clamp(s.density, 0., 1.) && k.a > 1e-5; }

// True when both drops exist and their footprints (plus gap) overlap.
bool dewScatterClash(DewSeed a, DewSeed b, float gap) {
    return a.keep > 0. && b.keep > 0. && length(a.c - b.c) < a.rh + b.rh + gap;
}

// Upper bound of a layer's drop top above the attachment height (for far-field bounds).
float dewScatterTop(DewScatterSpec s, float tiltSin) {
    float thMax = dewClampTheta(s.theta + abs(s.thetaVar));
    float r = max(max(s.rMin, s.rMax), 1e-5);
    float a = dewContactRadius(4.18879 * r * r * r, thMax);
    vec4 pr = dewProfile(a, thMax, s.capLength);
    return pr.z + .5 * s.cell * clamp(tiltSin, 0., 1.);
}
// Same bound for one candidate (before placement / acceptance): its own height + the tilt lean.
float dewScatterSeedTop(DewSeed k, DewScatterSpec s, float tiltSin) {
    return k.h + .5 * s.cell * clamp(tiltSin, 0., 1.);
}
