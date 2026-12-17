#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-24-tepui-cloud-forest
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// A jointed quartzite tepui sheds a hanging waterfall into a lush montane cloud forest.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform int uView, uLight, uDebug;
uniform float uSlide;    // lateral camera translation in metres
uniform bool uReference; // finer primary traversal for intersection checks
uniform vec3 uEye, uTarget;
out vec4 fragColor;

float sat(float x) { return clamp(x, 0., 1.); }
float sq(float x) { return x * x; }
float band(float a, float b, float x) { return smoothstep(a, b, x); }

float hash(vec2 p) {
  vec3 a = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973));
  a += dot(a, a.yzx + 33.33);
  return fract((a.x + a.y) * a.z);
}
vec2 hash2(vec2 p) {
  vec3 a = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973));
  a += dot(a, a.yzx + 33.33);
  return fract((a.xx + a.yz) * a.zy);
}
float n(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
             mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y);
}
const mat2 R = mat2(.8, .6, -.6, .8);
float fb(vec2 p) {
  return .52 * n(p) + .26 * n(R * p * 2.03 + 17.1) + .14 * n(p * 4.19 - 8.3) +
         .08 * n(R * p * 8.37 + 3.1);
}
float fb3(vec2 p) {
  return .58 * n(p) + .28 * n(R * p * 2.05 + 11.2) + .14 * n(p * 4.13 - 4.7);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

const float UNIT = 9.0, FAR = 1200.0, SLOPE = 9.0, HAZE = 540.0;
const vec3 EYE = vec3(-83.0, 33.0, -180.0);
const vec3 LOOK = vec3(2.0, 27.0, -14.0);
const vec3 CLOSE = vec3(-28.0, 24.5, -92.0);
const vec3 CLOOK = vec3(6.0, 34.0, -14.0);
const vec3 REVERSE = vec3(97.0, 24.0, -82.0);
const vec3 RLOOK = vec3(6.0, 29.0, -12.0);
// Warm golden equatorial cross-light raking the quartzite bastions & waterfall.
const vec3 SUN = vec3(-0.74, 0.45, -0.50);

float edge(vec2 p) {
  vec2 a = abs((p - vec2(6., 40.)) / vec2(118., 56.));
  return (pow(pow(a.x, 4.) + pow(a.y, 4.), .25) - 1.) * 48. + 3.6 * sin(.11 * p.x) +
         2.4 * n(p * .18);
}
float chute(vec2 p) { return abs(p.x - 5. - 1.4 * sin(p.y * .091)); }

float height(vec2 p) {
  float d = edge(p);
  float talus = exp(-sq((d - 12.) / 29.));
  // Vertical quartzite joint chimneys & stepped block bastions
  float joint1 = abs(fract(p.x * .088 + p.y * .025 + .16 * n(p * .13)) - .5);
  float joint2 = abs(fract(p.x * .041 - p.y * .052 + .14 * n(p * .09)) - .5);
  float fault = 3.4 * exp(-joint1 * 12.) + 2.2 * exp(-joint2 * 10.) + 3.2 * fb(p * .26);
  float wall = 1. - band(-3.5, 6.4, d + fault);
  // Stepped horizontal quartzite bedding ledges on the cliff face
  float strata = .55 * sin(wall * 18. + fb3(p * .07) * 2.2) * wall * (1. - wall) * 4.0;
  float fan = talus * (15. + 10. * fb(p * .092));
  // Lush undulating lowland canopy-draped hills in the distance
  float base = 5.5 * fb(p * .042) + fan + 16. * fb(p * .024) * band(14., 56., d);
  // Subtle canopy-mound micro-undulation on the distant forest floor (> 220m from tepui)
  float rockTop = base + wall * (56. + 4.5 * fb(p * .075)) + strata +
                  2.4 * ridge(p * vec2(.30, .20)) * band(.1, .6, wall) -
                  2.1 * exp(-sq(chute(p) / 2.9));
  float course =
      (1. - band(.70, 2.4, chute(p))) * band(-11., -7.5, p.y) * (1. - band(15., 25., p.y));
  return mix(rockTop, min(rockTop, 65.5 + .039 * (p.y + 7.)), course);
}

// Ballistic hanging waterfall leaving the notched sandstone lip with wind-blown mist veil.
bool fallingSheet(vec3 o, vec3 v, float limit, out float t, out float alpha) {
  float lipZ = -6.4;
  float lipX = 5. + 1.4 * sin(lipZ * .091);
  float top = height(vec2(lipX, lipZ)) + .16;
  float dz = o.z - lipZ;
  float A = .22 * v.z * v.z, B = v.y + .44 * dz * v.z, C = o.y - top + .22 * dz * dz;
  float disc = B * B - 4. * A * C;
  t = limit;
  alpha = 0.;
  if (disc < 0. || A < .00001)
    return false;
  for (int k = 0; k < 2; k++) {
    float at = (-B + (k == 0 ? -1. : 1.) * sqrt(disc)) / (2. * A);
    if (at <= .01 || at >= t)
      continue;
    vec3 p = o + v * at;
    float drop = top - p.y;
    if (p.z > lipZ || p.y < 11. || drop < 0.)
      continue;
    float spread = 1.05 + .022 * drop;
    float lateral = abs(p.x - lipX - .015 * drop);
    float strand = .62 * fb(vec2(p.x * 3.1 + .05 * p.y, p.y * .22)) +
                   .38 * n(vec2(p.x * 7.5, p.y * .45));
    float cover = 1. - band(spread * (.42 + .32 * strand), spread * (.92 + .52 * strand), lateral);
    if (cover < .02)
      continue;
    t = at;
    alpha = sat(cover * (.68 + .38 * strand));
  }
  return t < limit;
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float y = p.y;
  float d = edge(q);
  // Roraima pink-ochre Precambrian quartzite with horizontal bedding bands & dark vertical algae stains
  float bed = fb(vec2(y * .48 + q.x * .03, q.y * .10));
  float fineBed = n(vec2(y * 2.2, q.x * .08 + q.y * .08));
  vec3 pinkQuartz = vec3(.34, .215, .155);
  vec3 warmOchre = vec3(.28, .20, .135);
  vec3 darkSlate = vec3(.075, .062, .054);
  vec3 rock = mix(darkSlate, mix(warmOchre, pinkQuartz, fineBed), .25 + .75 * bed);
  // Dark vertical rainwater / cyanobacteria drip streaks down cliff face
  float streak = band(.48, .82, fb(vec2(q.x * .24 + q.y * .24, y * .022)));
  float cliffMask = 1. - band(.35, .78, N.y);
  rock *= mix(1., .36, streak * cliffMask * .82);
  // Lush montane moss & bromeliad carpet on horizontal ledges, summit plateau, and talus apron
  float cover = band(.56, .88, N.y) * band(.14, .56, fb(q * .14));
  vec3 jungleFloor = mix(vec3(.024, .078, .028), vec3(.082, .148, .036), fb(q * .42));
  // Richer velvety moss right on the tepui summit & upper ledges
  vec3 summitMoss = mix(vec3(.048, .112, .032), vec3(.145, .178, .045), fb(q * .35));
  vec3 veg = mix(jungleFloor, summitMoss, band(48., 68., y));
  return mix(rock, veg, cover);
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Deep tropical azure zenith to warm humid turquoise-gold horizon
  vec3 zenith = vec3(.075, .21, .48);
  vec3 horizon = vec3(.66, .78, .82);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.48, .32, .14) * pow(s, 5.5) * (1. - .55 * sat(y));
  // Sculpted equatorial cumulus decks with silver-gold sunlit tops & cool blue-violet undersides
  vec2 q = v.xz / (y + .065);
  q = R * q * vec2(.65, 1.32) + vec2(44., 6.);
  float cBase = .60 * fb(q * .82) + .28 * fb(q * 2.4 + 4.1) + .12 * n(q * 7.8);
  float cLit = .60 * fb((q + sun.xz * .14) * .82) + .28 * fb((q + sun.xz * .14) * 2.4 + 4.1);
  float vapor = band(.40, .68, cBase) * band(.01, .16, y);
  float rimLit = sat(.45 + 1.8 * (cBase - cLit) + .45 * pow(s, 2.));
  vec3 cloudShadow = vec3(.36, .46, .58);
  vec3 cloudSun = vec3(1.24, 1.12, .95);
  c = mix(c, mix(cloudShadow, cloudSun, rimLit), vapor * .90);
  c += vec3(.55, .36, .16) * pow(s, 28.) + vec3(2.8, 2.3, 1.65) * band(.9996, .99995, s);
  return c;
}

// Feathery layered tropical cloud-forest umbrella crown with sunlit emerald tips & deep core.
void part(vec3 o, vec3 v, vec3 center, vec3 radii, vec2 lean, vec3 albedo, float seed,
          inout float t, inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
  vec3 p = o - center, dir = v;
  p.xz -= lean * p.y;
  dir.xz -= lean * dir.y;
  vec3 a = dir / radii, b = p / radii;
  float aa = dot(a, a), bb = dot(a, b);
  float d = bb * bb - aa * (dot(b, b) - 1.);
  if (d <= 0.)
    return;
  float mid = -bb / aa, halfSpan = sqrt(d) / aa;
  float nearT = max(.015, mid - halfSpan), farT = min(t, mid + halfSpan);
  if (farT <= nearT)
    return;

  float at = nearT;
  vec3 radial = b + at * a, pos = o + at * v;
  float leaves = 0.;
  bool found = false;
  float stride = max(.035, (mid + halfSpan - nearT) / 11.);
  for (int j = 0; j < 12; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * .95 + pos.y * vec2(.35, -.52);
    float clump = .58 * n(field * 1.4 + seed * 11.) + .42 * n((pos.xy + pos.z * .42) * 3.8 + seed);
    float micro = (1. - band(55., 165., at)) * (n(field * 9.5) - .5);
    float rH = length(radial.xz);
    float az = atan(radial.z, radial.x);
    float lobe = .5 + .5 * cos(az * 5. + seed * 7. + 1.5 * radial.y);
    float fill = 1. - dot(radial, radial) - .32 * (1. - lobe) * rH;
    if (fill > .24 + (clump - .45) * 1.25 + micro * .42) {
      found = true;
      leaves = clump + .48 * micro;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec2 f = pos.xz + pos.y * vec2(.47, -.73);
  norm = normalize(normalize(g) + vec3(0., .32, 0.) +
                   1.65 * vec3(n(f * 3.8 + 8.) - .5, n(pos.xy * 3.2) - .5, n(f * 3.5 + 19.) - .5));
  float outer = sat(.55 * length(radial) + .45 * (radial.y * .5 + .5));
  vec3 tipCol = albedo * vec3(1.30, 1.38, .84);
  pigment = mix(albedo * .48, tipCol, outer) * (.55 + .85 * sat(leaves));
  occl = sat(.26 + .74 * outer);
  matId = 2;
  t = at;
}

void limb(vec3 o, vec3 v, vec3 foot, vec3 tip, float r0, float r1, vec3 bark, inout float t,
          inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
  vec3 axis = tip - foot;
  float L = length(axis);
  axis /= L;
  vec3 q = o - foot;
  float oy = dot(q, axis), dy = dot(v, axis);
  vec3 ox = q - oy * axis, dx = v - dy * axis;
  float k = (r1 - r0) / L, r = r0 + k * oy;
  float a = dot(dx, dx) - k * k * dy * dy, b = dot(ox, dx) - k * dy * r, c = dot(ox, ox) - r * r;
  float disc = b * b - a * c;
  if (disc <= 0. || abs(a) < .000001)
    return;
  float at = (-b - sqrt(disc)) / a;
  float y = oy + dy * at;
  if (at <= .015 || at >= t || y < 0. || y > L)
    return;
  vec3 az = normalize(ox + dx * at);
  vec3 pos = o + v * at;
  float angle = atan(az.z, az.x);
  vec2 rings = vec2(angle * 14. + 1.2 * n(pos.xz * .6), pos.y * .7);
  float furrow = band(.38, .66, .6 * n(rings) + .4 * n(rings * 2.5));
  vec3 tang = normalize(cross(axis, az));
  norm = normalize(az - k * axis + tang * (n(rings + vec2(.08, 0)) - n(rings - vec2(.08, 0))) * 3.2);
  pigment = bark * (.36 + .75 * furrow);
  occl = .55 + .45 * furrow;
  matId = 1;
  t = at;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 9.5);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 9.5;
  float h = 10. + 15. * seed;
  float prob = band(1.5, 8.5, edge(root)) * (.88 + .12 * n(root * .055));
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = 7.2;
  float d = length(q - root);
  return (1. - band(.12 * reach, reach, d)) * (.78 + .22 * n(q * 1.4));
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 9.5;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 9.5 * .96;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 300.0)
    return;
  float stand = n(root * .032 + 8.);
  float h = 10. + 16. * seed * (.65 + .35 * n(root * .045));
  float prob = band(1.5, 8.5, edge(root)) * (.90 + .10 * n(root * .055));
  if (hash(id + 57.) >= prob)
    return;

  float base = height(root);
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.18 && max(low, high) > base - .55) {
    vec3 origin = vec3(root.x, base, root.y);
    // Broad spreading emergent tropical umbrella crowns for lush canopy closure
    float w = 5.4 * (.55 + .62 * sqrt(seed));
    vec3 bark = mix(vec3(.12, .088, .052), vec3(.18, .145, .095), hash(id + 7.));
    // Rich tropical palette: deep jade, vibrant canopy emerald, warm sunlit chartreuse-olive
    vec3 leafA = vec3(.024, .095, .034);
    vec3 leafB = vec3(.085, .172, .042);
    vec3 leafC = vec3(.145, .185, .048);
    vec3 leaf = mix(mix(leafA, leafB, stand), leafC, band(.55, .95, hash(id + 41.)));

    vec2 bend = (rand - .5) * .12;
    float r = h * .034;
    vec3 baseP = origin - vec3(0., .7, 0.);
    vec3 join = origin + vec3(bend.x * h, h * .34, bend.y * h);
    if (start < 130.) {
      limb(o, v, baseP, join, r * 1.28, r * .62, bark, t, norm, pigment, matId, occl);
    }
    vec3 leader = join + vec3(bend.x * h * .28, h * .42, bend.y * h * .28);
    if (start < 130.) {
      limb(o, v, join, leader, r * .68, r * .14, bark, t, norm, pigment, matId, occl);
    }

    int arms = start < 95. ? 8 : 5;
    for (int j = 0; j < 8; j++) {
      if (j >= arms)
        break;
      float z = float(j), u = (z + .35) / float(arms);
      float az = z * 2.399 + seed * 5.1 + .55 * hash(id + z);
      vec2 side = vec2(cos(az), sin(az)), perp = vec2(-side.y, side.x);
      float f = hash(id - z + 9.);
      float cy = h * (.54 + .38 * u + .10 * f);
      float arm = w * (.62 + .36 * f) * (1. - .32 * u);
      vec3 joint = mix(join, leader, u);
      vec3 elbow =
          joint + vec3(side.x * arm * .58, (cy - joint.y + base) * .45, side.y * arm * .58);
      vec3 tip = origin + vec3(side.x * arm, cy, side.y * arm);
      if (start < 85.) {
        limb(o, v, joint, elbow, r * .44, r * .20, bark * .92, t, norm, pigment, matId, occl);
        limb(o, v, elbow, tip, r * .21, .020, bark, t, norm, pigment, matId, occl);
      }
      int sprays = start < 115. ? 3 : 2;
      for (int k = 0; k < 3; k++) {
        if (k >= sprays)
          break;
        float K = float(k);
        vec3 endP = mix(elbow, tip, .58 + .20 * K);
        endP.xz += perp * (K - 1.0) * arm * .30;
        endP.y += h * .045 * (hash(id - z - K) - .5);
        // Broad, slightly flattened tropical canopy cushions that knit together
        vec3 radii = vec3(w * (.38 + .12 * f), h * .155 * (.75 + .35 * f), w * (.36 + .10 * seed));
        part(o, v, endP, radii, side * .22, leaf * (.68 + .55 * hash(id + z * .7 + K)), seed + K, t,
             norm, pigment, matId, occl);
      }
    }
    // Lower understory palm/shrub mound to fill ground gaps into lush rainforest carpet
    if (start < 155.) {
      vec3 underC = origin + vec3(bend.x * 2.5, h * .24, bend.y * 2.5);
      part(o, v, underC, vec3(w * .72, h * .22, w * .72), vec2(0.), leaf * .76, seed + 4.3, t, norm,
           pigment, matId, occl);
    }
  }
}

bool trees(vec3 o, vec3 v, float limit, out float t, out vec3 norm, out vec3 pigment,
           out int matId, out float occl) {
  t = limit;
  norm = vec3(0, 1, 0);
  pigment = vec3(0);
  matId = 1;
  occl = 1.;
  const float cell = 9.5;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 78; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 300.0))
      break;
    if (next.x < next.y) {
      id.x += sg.x;
      next.x += delta.x;
      for (int k = -1; k <= 1; k++)
        visitStand(o, v, id + vec2(sg.x, float(k)), t, norm, pigment, matId, occl);
    } else {
      id.y += sg.y;
      next.y += delta.y;
      for (int k = -1; k <= 1; k++)
        visitStand(o, v, id + vec2(float(k), sg.y), t, norm, pigment, matId, occl);
    }
  }
  return t < limit;
}

// Volumetric equatorial cloud-belt ribbons wrapping the tepui waist + waterfall mist plume.
vec3 cloudBelt(vec3 eye, vec3 v, float maxT, vec3 sun) {
  float startT = 28.;
  float endT = min(maxT, 340.);
  if (endT <= startT)
    return vec3(0);
  float cosT = dot(v, sun);
  float g = .62;
  float hg = (1. - g * g) / (4. * 3.14159 * pow(max(.06, 1. + g * g - 2. * g * cosT), 1.5));
  vec3 sunWarm = vec3(1.38, 1.06, .72);
  vec3 mistAmb = vec3(.34, .48, .58);

  vec3 accum = vec3(0);
  float trans = 1.;
  const int STEPS = 7;
  float dt = (endT - startT) / float(STEPS);
  for (int i = 0; i < STEPS; i++) {
    float s = startT + (float(i) + .5) * dt;
    vec3 p = eye + v * s;
    float dEdge = edge(p.xz);
    // Mist ribbon clinging around the tepui's mid-cliff waist (y ~ 26-44m)
    float waist = exp(-sq((p.y - 34.) / 9.5)) * exp(-sq((dEdge - 8.) / 32.));
    float wisps = band(.34, .72, fb3(p.xz * .022 + vec2(p.y * .04, -3.)));
    float dens = waist * wisps * .0095;
    // Humid spray plume billowing at the foot of the hanging waterfall
    float plume = exp(-sq((p.x - 5.5) / 14.) - sq((p.z + 18.) / 14.) - sq((p.y - 19.) / 11.));
    dens += plume * (.016 + .018 * wisps);
    // Valley mist low over distant rainforest
    float valley = exp(-sq((p.y - 14.) / 10.)) * band(110., 260., s) * .0024 * wisps;
    dens += valley;

    vec3 scatter = mistAmb + sunWarm * (.32 + 1.15 * hg);
    float ext = exp(-dens * dt);
    accum += trans * scatter * (1. - ext);
    trans *= ext;
  }
  return accum;
}

vec3 aces(vec3 x) {
  const mat3 m1 = mat3(.59719, .07600, .02840, .35458, .90834, .13383, .04823, .01566, .83777);
  const mat3 m2 = mat3(1.60475, -.10208, -.00327, -.53108, 1.10813, -.07276, -.07367, -.00605, 1.07602);
  vec3 v = m1 * x;
  vec3 a = v * (v + .0245786) - .000090537;
  vec3 b = v * (.983729 * v + .4329510) + .238081;
  return clamp(m2 * (a / b), 0., 1.);
}

void main() {
  vec3 eye = EYE, look = LOOK;
  if (uView == 1) {
    eye = CLOSE;
    look = CLOOK;
  }
  if (uView == 2) {
    eye = REVERSE;
    look = RLOOK;
  }
  if (length(uEye - uTarget) > .001) {
    eye = uEye;
    look = uTarget;
  } else {
    eye.y += height(eye.xz);
    look.y += height(look.xz);
  }
  vec3 f = normalize(look - eye),
       right = normalize(cross(abs(f.y) > .999 ? vec3(0, 0, 1) : vec3(0, 1, 0), f)),
       up = cross(f, right);
  eye += uSlide * right;
  vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
  vec3 v = normalize(f + .50 * (uv.x * right + uv.y * up));
  vec3 sun = normalize(uLight == 1 ? vec3(.32, .94, -.34)
                                   : uLight == 2 ? vec3(.82, .18, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 225.0;
  float rise = v.y - grade * v.z;
  float above = eye.y - grade * eye.z - ceiling;
  if (above > 0.)
    t = rise < 0. ? above / -rise : FAR + 1.;
  for (int i = 0; i < 2200; i++) {
    steps = i;
    if (t > FAR)
      break;
    vec3 p = eye + t * v;
    if (p.y - grade * p.z > ceiling + .01 && rise >= 0.) {
      t = FAR + 1.;
      break;
    }
    gap = p.y - height(p.xz);
    if (gap <= 0.) {
      hit = true;
      break;
    }
    lo = t;
    t += max((uReference ? .45 : 1.) *
                 max(UNIT * .0015, t * (i < (uReference ? 920 : 460) ? .0015 : .005)),
             min(gap / (.18 + max(0., -v.y) + (uReference ? SLOPE * 1.85 : SLOPE) * length(v.xz)),
                 FAR * .012));
    if (!uReference && i == 1499)
      break;
  }

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.40) : vec3(2.20, 1.66, 1.12);
  vec3 skyAmb = vec3(.24, .36, .48);
  vec3 bounceCol = vec3(.14, .13, .08);

  vec3 color = sky(v, sun);
  float primaryT = FAR;

  if (hit) {
    for (int i = 0; i < 7; i++) {
      float m = (t + lo) * .5;
      vec3 p = eye + m * v;
      if (p.y > height(p.xz))
        lo = m;
      else
        t = m;
    }
    primaryT = t;
    vec3 p = eye + t * v;
    vec2 q = p.xz;
    float ground = height(q);
    float footprint = max(.0001, t / uResolution.y);
    float e = max(UNIT * .0012, footprint * .72);
    vec2 dx = vec2(e, 0.);
    float hx = height(q + dx) - height(q - dx), hz = height(q + dx.yx) - height(q - dx.yx);
    vec3 normal = normalize(vec3(-hx, 2. * e, -hz));
    vec3 albedo = material(vec3(q.x, ground, q.y), normal, footprint);

    float grain = fb(q / (UNIT * .027));
    float bumpScale = UNIT * .025;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .24 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .86 + .22 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

    float vis = 1.;
    float reach = UNIT * .015;
    for (int i = 0; i < 64; i++) {
      vec3 a = p + sun * reach;
      float g = a.y - height(a.xz);
      vis = min(vis, sat(.5 + g / (UNIT * .003 + reach * .055)));
      if (vis < .001)
        break;
      reach += clamp(g * .57, reach * .095 + UNIT * .004, reach * .25 + UNIT * .032);
    }
    float treeDist, tocc;
    vec3 treeN, treeC;
    int tmat;
    if (vis > .01 && trees(p + normal * max(.08, e * .65), sun, 38., treeDist, treeN, treeC, tmat, tocc))
      vis *= .20;

    float nd = max(dot(normal, sun), 0.);
    float shelter = contact(q, ground);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) * (1. - .62 * shelter) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    float bedWet =
        (1. - band(.46, 2.8, chute(q))) * band(-56., -38., q.y) * (1. - band(1., 7., q.y));
    color = mix(color, vec3(.038, .112, .118) * (.60 + .55 * vis), bedWet * (.38 + .42 * normal.y));

    // Distant tropical aerial perspective (cool turquoise-azure humidity)
    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.38, .54, .64), sky(vec3(v.x, .035, v.z), sun) * .84, .58);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  float waterT, waterAlpha;
  if (fallingSheet(eye, v, hit ? t : FAR, waterT, waterAlpha)) {
    vec3 pos = eye + waterT * v;
    float strand = fb(pos.xy * vec2(2.8, .24));
    vec3 white = mix(vec3(.62, .76, .82), vec3(1.38, 1.32, 1.18), strand);
    if (uDebug == 0)
      color = mix(color, white, waterAlpha);
    if (uDebug == 2)
      color = vec3(0., 1., waterT / FAR);
    t = waterT;
    primaryT = waterT;
    hit = true;
  }

  float treeDist, treeOccl = 1.;
  vec3 treeN, treeC;
  int treeMat = 1;
  if (trees(eye, v, hit ? t : FAR, treeDist, treeN, treeC, treeMat, treeOccl)) {
    primaryT = treeDist;
    vec3 pos = eye + v * treeDist;
    float diffuse = max(0., dot(treeN, sun));
    float wrapDiff = sat((dot(treeN, sun) + .35) / 1.35);
    float shadow = 1.;
    for (int j = 1; j <= 6; j++) {
      float reach = float(j * j) * .95;
      vec3 a = pos + sun * reach;
      if (a.y < height(a.xz)) {
        shadow = .15;
        break;
      }
    }
    float shadeT, socc;
    vec3 shadeN, shadeC;
    int smat;
    if (trees(pos + treeN * .06 + sun * .14, sun, 22., shadeT, shadeN, shadeC, smat, socc))
      shadow *= .36;

    float backLit = pow(sat(dot(v, sun)), 3.0) * (treeMat == 2 ? 1. : 0.);
    vec3 sss = treeC * vec3(1.5, 1.85, .55) * backLit * (.35 + .65 * shadow) * .95;
    vec3 amb = skyAmb * (.52 + .48 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .6;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.08 + .92 * dTerm) * treeOccl) + sss;

    float haze = 1. - exp(-treeDist / HAZE);
    vec3 fogCol = mix(vec3(.38, .54, .64), sky(vec3(v.x, .035, v.z), sun) * .84, .58);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0) {
    color += cloudBelt(eye, v, primaryT, sun);
    color = aces(color * 1.15);
  }
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
