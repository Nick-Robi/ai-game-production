#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-25-lateritic-savanna
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Late-afternoon East African savanna: red lateritic seasonal washes, fluted termite mounds,
// golden-ochre tallgrass, and flat-topped umbrella acacias under towering equatorial cumulus.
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

const float UNIT = 6.0, FAR = 760.0, SLOPE = 2.1, HAZE = 780.0;
const vec3 EYE = vec3(28.0, 5.2, 56.0);
const vec3 LOOK = vec3(-4.0, 2.2, 0.0);
const vec3 CLOSE = vec3(32.0, 2.1, 44.0);
const vec3 CLOOK = vec3(14.0, 3.0, 18.0);
const vec3 REVERSE = vec3(-20.0, 5.5, -35.0);
const vec3 RLOOK = vec3(12.0, 2.2, 26.0);
// Golden late-afternoon savanna sun casting dramatic warm light across acacia crowns and grass.
const vec3 SUN = vec3(-0.78, 0.34, -0.52);

float wash(vec2 p) {
  float w1 = abs(p.x - 7. * sin(p.y * .059) - p.y * .125);
  float w2 = abs(p.x + .60 * p.y + 6. * sin(p.y * .044)) + max(0., -p.y) * .32;
  return min(w1, w2);
}
float mound(vec2 p) {
  vec2 id = floor(p / 14.5);
  float k = hash(id + 9.);
  vec2 a = fract(p / 14.5) - .29 - .40 * hash2(id);
  float u = length(a * vec2(5.8, 8.1));
  float foot = sq(max(0., 1. - u));
  float chimney = sq(max(0., 1. - length((a - vec2(.024, -.014)) * vec2(12.5, 11.5))));
  float rib = abs(sin(atan(a.y, a.x + .0001) * 4. + k * 6.));
  return (foot * (.48 + .65 * ridge(p * 1.9)) + .50 * chimney * mix(.55, 1., rib)) *
         (.65 + 1.15 * k) * band(.60, .78, hash(id + 17.));
}
float height(vec2 p) {
  // Broad undulating savanna plain + distant blue-haze kopje ridges on horizon
  float kopje = band(95., 260., length(p)) * (36. * sq(fb(p * .0085)) + 14. * ridge(p * .013));
  return kopje + 11.5 * fb(p * .016) + .92 * band(.45, 3.2, wash(p)) + mound(p) + .32 * n(p * .33);
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float w = wash(q);
  float m = mound(q);
  float grass = band(.62, 3.3, w) * (1. - band(.05, .36, m)) * band(.14, .54, fb(q * .082));

  // Iron-rich terracotta red-ochre lateritic soil & dry wash sand
  vec3 laterite = mix(vec3(.24, .068, .024), vec3(.48, .175, .052), fb(q * .62));
  vec3 washSand = mix(vec3(.36, .165, .062), vec3(.54, .29, .125), fb(q * 1.4));
  vec3 dirt = mix(washSand, laterite, band(.2, 1.8, w));

  // Sun-cured golden Serengeti grassland with subtle green seasonal flush
  float tuft = fb(q * vec2(2.4, 1.05));
  vec3 dryGold = vec3(.44, .31, .085);
  vec3 greenFlush = vec3(.145, .195, .042);
  vec3 stalk = mix(greenFlush, dryGold, sat(.48 + .42 * tuft + .28 * (n(q * .09) - .4)));
  return mix(dirt, stalk * (.76 + .38 * tuft), grass);
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Deep equatorial azure zenith warming into golden dust-haze horizon
  vec3 zenith = vec3(.062, .195, .44);
  vec3 horizon = vec3(.80, .74, .58);
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.65, .38, .13) * pow(s, 5.) * (1. - .55 * sat(y));

  // Towering sunlit East African cumulus anvil clouds
  vec2 q = v.xz / (y + .065);
  q = R * q * vec2(.65, 1.32) + vec2(48., 4.);
  float cloud = .64 * fb(q * .55) + .24 * fb(q * 1.9 + 2.) + .12 * n(q * 7.5);
  float cLit = .64 * fb((q + sun.xz * .14) * .55) + .24 * fb((q + sun.xz * .14) * 1.9 + 2.);
  float vapor = band(.48, .68, cloud) * band(.01, .16, y);
  float lit = sat(.42 + 2.1 * (cloud - cLit) + .45 * pow(s, 2.));
  vec3 cShadow = vec3(.44, .48, .58);
  vec3 cSun = vec3(1.30, 1.12, .86);
  c = mix(c, mix(cShadow, cSun, lit), vapor * .92);
  c += vec3(.65, .40, .15) * pow(s, 26.) + vec3(3.0, 2.3, 1.5) * band(.9996, .99995, s);
  return c;
}

bool lamina(vec3 o, vec3 v, vec3 c, vec3 r, vec2 lean, float seed, float lo, float hi, vec3 leaf,
            inout float t, inout vec3 normal, inout vec3 albedo) {
  vec3 q = o - c;
  vec3 leader = normalize(vec3(lean.x * .8 + .13 * cos(seed), 1., lean.y * .8 + .10 * sin(seed)));
  vec3 crossRay = cross(v, leader);
  float rr = dot(crossRay, crossRay);
  bool hit = false;
  if (rr > .0001) {
    float at = dot(cross(leader, q), crossRay) / rr;
    vec3 near = q + v * at;
    float axial = dot(near, leader);
    vec3 delta = near - leader * axial;
    if (at >= lo && at < min(hi, t) && abs(axial) < .86 * r.y && dot(delta, delta) < .012 * .012) {
      t = at;
      normal = normalize(delta + vec3(.0001));
      albedo = leaf * .22;
      hit = true;
    }
  }
  for (int j = 0; j < 18; j++) {
    float J = float(j), k = hash(vec2(seed * 19., J));
    float phi = seed * 13.1 + 2.399 * J + .88 * k;
    vec3 heading = normalize(vec3(cos(phi), (-.10 + .55 * k) * r.y / max(.12, r.x), sin(phi)));
    vec3 side = normalize(cross(heading, vec3(.01, 1., 0.)));
    float roll = 1.2 * (hash(vec2(J, seed * 23.)) - .5);
    side = normalize(side + roll * cross(heading, side));
    vec3 plane = cross(side, heading);
    float span = length(r * heading) * (.82 + .38 * k);
    vec3 root = leader * r.y * (-.75 + .088 * J);
    vec3 ro = q - root;
    float den = dot(v, plane);
    if (abs(den) < .02)
      continue;
    float at = -dot(ro, plane) / den;
    if (at < lo || at > hi || at >= t)
      continue;
    vec3 point = ro + at * v;
    float u = dot(point, heading) / span;
    if (u < -.14 || u > 1.)
      continue;
    float lateral = dot(point, side);
    float wood = abs(lateral);
    float fan = clamp(1. - sq(1.44 * u - .51), .04, 1.);
    float blade = .10 * (.50 + .70 * k) * fan;
    float along = (u + .10) * span / (.10 * .76) - abs(lateral) / (blade + .001) * .72 +
                  .48 * step(0., lateral) + .15 * sin(phi + u * 4.1);
    float ellipse = sq((fract(along) - .5) * 2.12) + sq((wood / blade - .49) * 2.04);
    bool stem = wood < .009 * (1. - .77 * max(0., u));
    if (!stem && (ellipse > 1. || u < 0.))
      continue;
    t = at;
    hit = true;
    float tint = hash(vec2(floor(along) + J, seed * 17.));
    normal = normalize(plane + side * (.55 * sign(lateral) + .60 * (tint - .5)));
    if (dot(normal, v) > 0.)
      normal = -normal;
    albedo = stem ? leaf * .26 : leaf * (.58 + .52 * tint + .16 * fan);
  }
  return hit;
}

// Flat-topped airy umbrella acacia canopy sprays.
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
  if (nearT < 18. + 10. * fract(seed * 7.17)) {
    if (lamina(o, v, center, radii, lean, seed, nearT, farT, albedo, t, norm, pigment)) {
      matId = 2;
      occl = .85;
    }
    return;
  }
  float at = nearT;
  vec3 radial = b + at * a, pos = o + at * v;
  float leaves = 0.;
  bool found = false;
  float stride = max(.025, (mid + halfSpan - nearT) / 11.);
  for (int j = 0; j < 12; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * 1.35 + pos.y * vec2(.45, -.65);
    float clump = .60 * n(field * 1.8 + seed * 13.) + .40 * n((pos.xy + pos.z * .4) * 5.2 + seed);
    float micro = (1. - band(38., 115., at)) * (n(field * 13.0) - .5);
    float fill = 1. - dot(radial, radial);
    if (clump + .28 * micro < (.60 + .14 * (1. - fill)) &&
        fill > .24 + (clump - .43) * 1.55 + micro * .60) {
      found = true;
      leaves = clump + .54 * micro;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec2 f = pos.xz + pos.y * vec2(.47, -.73);
  norm = normalize(normalize(g) + vec3(0., .28, 0.) +
                   2.2 * vec3(n(f * 5.1 + 8.) - .5, n(pos.xy * 5.4) - .45, n(f * 4.7 + 19.) - .5));
  float outer = sat(.45 * length(radial) + .55 * (radial.y * .5 + .5));
  pigment = mix(albedo * .48, albedo * vec3(1.25, 1.28, .85), outer) *
            (.56 + .78 * sat(leaves) + .24 * n(pos.xy * 11.8 + pos.z * 2.1));
  occl = sat(.28 + .72 * outer);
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
  vec2 rings = vec2(angle * 18., pos.y * .45);
  float furrow = band(.38, .65, .62 * n(rings) + .38 * n(rings * 2.8));
  vec3 tang = normalize(cross(axis, az));
  norm = normalize(az - k * axis + tang * (n(rings + vec2(.08, 0)) - n(rings - vec2(.08, 0))) * 4.0);
  pigment = bark * (.34 + .78 * furrow + .22 * n(pos.xy * 4. + pos.z));
  occl = .52 + .48 * furrow;
  matId = 1;
  t = at;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 21.0);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .18 + .64 * rand) * 21.0;
  float stand = .75 * n(root * .031 + 8.) + .25 * hash(id + 76.);
  float h = 3.8 + 6.8 * seed;
  float prob = (.20 + .48 * band(.30, .65, stand)) * band(1.6, 5., wash(root));
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = min(8.2, h * .55);
  float d = length(q - root);
  return (1. - band(.12 * reach, reach, d)) * (.77 + .23 * n(q * 1.5));
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .18 + .64 * rand) * 21.0;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 21.0 * .82;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 295.0)
    return;

  float stand = .75 * n(root * .031 + 8.) + .25 * hash(id + 76.);
  float h = 3.8 + 6.8 * seed;
  float prob = (.20 + .48 * band(.30, .65, stand)) * band(1.6, 5., wash(root));
  if (hash(id + 57.) >= prob)
    return;

  float base = height(root);
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.15 && max(low, high) > base - .50) {
    vec3 origin = vec3(root.x, base, root.y);
    // Iconic wide, flat-topped umbrella acacia spread
    float w = 21.0 * .32 * (.42 + .65 * sqrt(seed));
    vec3 bark = vec3(.105, .072, .042);
    vec3 leaf = mix(vec3(.078, .148, .028), vec3(.195, .245, .052), stand);

    vec2 bend = (rand - .5) * .16;
    float r = h * .038;
    vec3 baseP = origin - vec3(0., .55, 0.);
    vec3 join = origin + vec3(bend.x * h, h * .28, bend.y * h);
    limb(o, v, baseP, join, r * 1.28, r * .66, bark, t, norm, pigment, matId, occl);
    vec3 leader = join + vec3(bend.x * h * .30, h * .34, bend.y * h * .30);
    limb(o, v, join, leader, r * .70, r * .14, bark, t, norm, pigment, matId, occl);

    int arms = start < 90. ? 10 : 7;
    for (int j = 0; j < 10; j++) {
      if (j >= arms)
        break;
      float z = float(j), u = (z + .4) / float(arms);
      float az = z * 2.399 + seed * 5.1 + .65 * hash(id + z);
      vec2 side = vec2(cos(az), sin(az)), perp = vec2(-side.y, side.x);
      float f = hash(id - z + 9.);
      // Flat umbrella crown table around 0.78–0.92 of tree height
      float cy = h * (.76 + .12 * u + .07 * f);
      float arm = w * (.62 + .36 * f) * (1. - .32 * u) * (.70 + .30 * seed);
      vec3 joint = mix(join, leader, u);
      vec3 elbow =
          joint + vec3(side.x * arm * .58, (cy - joint.y + base) * .48, side.y * arm * .58);
      vec3 tip = origin + vec3(side.x * arm, cy, side.y * arm);
      if (start < 105.) {
        limb(o, v, joint, elbow, r * .48, r * .22, bark * .91, t, norm, pigment, matId, occl);
        limb(o, v, elbow, tip, r * .23, .018, bark, t, norm, pigment, matId, occl);
      }
      int sprays = start < 80. ? 4 : 2;
      for (int k = 0; k < 4; k++) {
        if (k >= sprays)
          break;
        float K = float(k);
        vec3 endP = mix(elbow, tip, .62 + .13 * K);
        endP.xz += perp * (K - 1.5) * arm * .24;
        endP.y += h * .035 * (hash(id - z - K) - .5);
        if (start < 42.)
          limb(o, v, elbow, endP, r * .14, .012, bark, t, norm, pigment, matId, occl);
        // Flat horizontal pancake sprays for unmistakable Vachellia tortilis silhouette
        vec3 radii = vec3(w * (.30 + .10 * f), h * .068 * (.75 + .38 * f), w * (.28 + .08 * seed));
        part(o, v, endP, radii, side * .22, leaf * (.66 + .60 * hash(id + z * .7 + K)), seed + K, t,
             norm, pigment, matId, occl);
      }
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
  const float cell = 21.0;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 68; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 295.0))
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

// Golden sun-cured savanna grass tussocks swaying in the warm breeze.
void herbs(vec3 eye, vec3 ray, vec3 sun, vec3 sunCol, vec3 skyAmb, vec3 p, vec3 normal, float dist,
           float visibility, inout vec3 color) {
  if (dist > 26. || normal.y < .52 || wash(p.xz) < 1.05 || mound(p.xz) > .14)
    return;
  const float pitch = .34;
  float span = min(5.8, .90 / max(.12, -dot(ray, normal)));
  float start = max(.01, dist - span);
  vec3 from = eye + ray * start;
  vec2 grid = R * from.xz, travel = R * ray.xz;
  vec2 id = floor(grid / pitch);
  vec2 dir =
      vec2(travel.x < 0. ? -1. : 1., travel.y < 0. ? -1. : 1.) * max(vec2(.00001), abs(travel));
  vec2 stepT = pitch / abs(dir);
  vec2 next = ((id + step(vec2(0), dir)) * pitch - grid) / dir;
  float first = dist - start;
  vec3 best = color;
  for (int stepIdx = 0; stepIdx < 24; stepIdx++) {
    float seed = hash(id + 23.);
    vec2 cellCenter = transpose(R) * ((id + .25 + .50 * hash2(id)) * pitch);
    if (wash(cellCenter) > 1.15 && mound(cellCenter) < .12 && seed > .16) {
      float g = height(cellCenter);
      for (int b = 0; b < 3; b++) {
        float B = float(b);
        float ang = seed * 6.28 + B * 2.1 + hash(id + B * 7.);
        vec2 d = vec2(cos(ang), sin(ang)), side = vec2(-d.y, d.x);
        float bh = (.38 + .52 * seed) * (.70 + .40 * hash(id - B));
        float denom = dot(ray.xz, side);
        if (abs(denom) < .04)
          continue;
        vec2 off = cellCenter - from.xz + d * .06 * (B - 1.);
        float at = dot(off, side) / denom;
        if (at <= 0. || at >= first)
          continue;
        vec3 hitP = from + ray * at;
        float u = (hitP.y - g) / bh;
        if (u < 0. || u > 1.)
          continue;
        float along = dot(hitP.xz - (cellCenter + d * .06 * (B - 1.)), d) - .22 * bh * u * u;
        float w = .028 * (1. - .82 * u);
        if (abs(along) > w)
          continue;
        first = at;
        vec3 bn = normalize(vec3(side.x, .32, side.y) * (denom < 0. ? 1. : -1.));
        vec3 bladeCol = mix(vec3(.18, .155, .042), vec3(.58, .42, .11), u * .75 + .25 * seed);
        float back = pow(sat(dot(ray, sun)), 3.) * .9;
        best = bladeCol * (skyAmb * (.50 + .50 * bn.y) +
                           sunCol * visibility * (max(0., dot(bn, sun)) * .85 + .15 + back));
      }
    }
    if (next.x < next.y) {
      id.x += sign(dir.x);
      next.x += stepT.x;
    } else {
      id.y += sign(dir.y);
      next.y += stepT.y;
    }
  }
  color = best;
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
                                   : uLight == 2 ? vec3(.8, .17, .4) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 84.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.5, 1.46, 1.38) : vec3(2.35, 1.62, .96);
  vec3 skyAmb = vec3(.24, .34, .46);
  vec3 bounceCol = vec3(.22, .12, .05);

  vec3 color = sky(v, sun);
  if (hit) {
    for (int i = 0; i < 7; i++) {
      float m = (t + lo) * .5;
      vec3 p = eye + m * v;
      if (p.y > height(p.xz))
        lo = m;
      else
        t = m;
    }
    vec3 p = eye + t * v;
    vec2 q = p.xz;
    float ground = height(q);
    float footprint = max(.0001, t / uResolution.y);
    float e = max(UNIT * .0012, footprint * .72);
    vec2 dx = vec2(e, 0.);
    float hx = height(q + dx) - height(q - dx), hz = height(q + dx.yx) - height(q - dx.yx);
    vec3 normal = normalize(vec3(-hx, 2. * e, -hz));
    vec3 albedo = material(vec3(q.x, ground, q.y), normal, footprint);

    float grain = fb(q / (UNIT * .026));
    float bumpScale = UNIT * .024;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .25 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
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
    if (vis > .01 && trees(p + normal * max(.08, e * .65), sun, 55., treeDist, treeN, treeC, tmat, tocc))
      vis *= .20;

    float nd = max(dot(normal, sun), 0.);
    float shelter = contact(q, ground);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) * (1. - .64 * shelter) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;
    herbs(eye, v, sun, sunCol, skyAmb, p, normal, t, vis, color);

    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.58, .50, .42), sky(vec3(v.x, .04, v.z), sun) * .84, .58);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  float treeDist, treeOccl = 1.;
  vec3 treeN, treeC;
  int treeMat = 1;
  if (trees(eye, v, hit ? t : FAR, treeDist, treeN, treeC, treeMat, treeOccl)) {
    vec3 pos = eye + v * treeDist;
    float diffuse = max(0., dot(treeN, sun));
    float wrapDiff = sat((dot(treeN, sun) + .36) / 1.36);
    float shadow = 1.;
    for (int j = 1; j <= 6; j++) {
      float reach = float(j * j) * .88;
      vec3 a = pos + sun * reach;
      if (a.y < height(a.xz)) {
        shadow = .16;
        break;
      }
    }
    float shadeT, socc;
    vec3 shadeN, shadeC;
    int smat;
    if (trees(pos + treeN * .06 + sun * .1, sun, 30., shadeT, shadeN, shadeC, smat, socc))
      shadow *= .32;

    float backLit = pow(sat(dot(v, sun)), 3.0) * (treeMat == 2 ? 1. : 0.);
    vec3 sss = treeC * vec3(1.55, 1.50, .55) * backLit * (.35 + .65 * shadow) * 1.05;
    vec3 amb = skyAmb * (.55 + .45 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .8;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.10 + .90 * dTerm) * treeOccl) + sss;

    float haze = 1. - exp(-treeDist / HAZE);
    vec3 fogCol = mix(vec3(.58, .50, .42), sky(vec3(v.x, .04, v.z), sun) * .84, .58);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0)
    color = aces(color * 1.12);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
