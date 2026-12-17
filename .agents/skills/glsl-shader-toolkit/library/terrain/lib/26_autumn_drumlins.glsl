#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-26-autumn-drumlins
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Autumn hardwood stands mantle streamlined glacial till drumlins in golden October light.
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

const float UNIT = 12.0, FAR = 1400.0, SLOPE = 2.1, HAZE = 780.0;
const vec3 EYE = vec3(-68.0, 26.0, -86.0);
const vec3 LOOK = vec3(-4.0, 5.5, 28.0);
const vec3 CLOSE = vec3(-48.0, 21.0, -70.0);
const vec3 CLOOK = vec3(-6.0, 9.0, -14.0);
const vec3 REVERSE = vec3(85.0, 32.0, 101.0);
const vec3 RLOOK = vec3(-12.0, 3.5, 0.0);
// Crisp low golden-hour October sun raking across the drumlin ridges.
const vec3 SUN = vec3(-0.78, 0.36, -0.51);

float drum(vec2 p) {
  vec2 a = R * p + vec2(8. * sin(.011 * p.y) + 6. * n(p * .016), 12. * sin(.015 * p.x));
  float k = floor(a.x / 56.);
  float best = 0.;
  for (int j = -1; j <= 1; j++) {
    float row = k + float(j);
    float along = a.y + hash(vec2(row, 2)) * 134.;
    float l = floor(along / 134.);
    for (int i = -1; i <= 1; i++) {
      vec2 id = vec2(row, l + float(i));
      vec2 d = vec2(a.x - (row + .33 + .28 * hash(id)) * 56., along - (id.y + .5) * 134.);
      d.x -= .084 * d.y;
      vec2 sc = vec2(24. + 7. * hash(id + 28.), 61. + 29. * hash(id + 17.));
      float r = dot(d / sc, d / sc);
      best = max(best, (10. + 18. * hash(id + 4.)) * sq(max(0., 1. - r)));
    }
  }
  return best;
}

float height(vec2 p) {
  return 2. + 12. * fb(p * .014) + band(135., 360., length(p)) * 68. * sq(fb(p * .007)) +
         drum(p) + 6. * fb(p * .023);
}

// Rich autumn woodland carpet: fallen crimson/gold maple leaves, russet bracken, damp meadow swales.
vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float stand = fb(q * .028);
  float patchCol = fb(q * .016 + 4.2);
  float litter = band(.26, .68, n(q * .078)) * (.45 + .55 * stand);
  vec2 leaf = R * q * vec2(8.3, 14.7);
  float flakes = band(.40, .76, n(leaf)) * (1. - band(.04, .20, px));

  vec3 humus = vec3(.075, .045, .022);
  vec3 goldLeaf = vec3(.38, .195, .038);
  vec3 crimsonLeaf = vec3(.28, .052, .024);
  vec3 duff = mix(humus, mix(goldLeaf, crimsonLeaf, band(.38, .72, patchCol)), .35 + .65 * flakes);

  // Golden-olive cured October meadow sedges in low open swales
  vec3 meadowGreen = vec3(.072, .125, .034);
  vec3 meadowGold = vec3(.245, .178, .058);
  vec3 meadow = mix(meadowGreen, meadowGold, fb(q * .68));
  return mix(meadow, duff, litter);
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Crisp autumn cobalt zenith to warm amber-apricot horizon
  vec3 zenith = vec3(.068, .20, .46);
  vec3 horizon = vec3(.72, .74, .76);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.58, .34, .12) * pow(s, 5.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .065);
  q = R * q * vec2(.68, 1.38) + vec2(52., 5.);
  float cloud = .64 * fb(q * .74) + .24 * fb(q * 2.5 + 3.1) + .12 * n(q * 8.2);
  float cLit = .64 * fb((q + sun.xz * .12) * .74) + .24 * fb((q + sun.xz * .12) * 2.5 + 3.1);
  float vapor = band(.50, .70, cloud) * band(.01, .16, y);
  float lit = sat(.45 + 1.9 * (cloud - cLit) + .4 * pow(s, 2.));
  vec3 cShadow = vec3(.40, .48, .60);
  vec3 cSun = vec3(1.26, 1.08, .84);
  c = mix(c, mix(cShadow, cSun, lit), vapor * .90);
  c += vec3(.62, .38, .15) * pow(s, 26.) + vec3(2.8, 2.2, 1.45) * band(.9996, .99995, s);
  return c;
}

// Terminal branchlets with paired autumn leaves for crisp close-up inspection.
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
    if (at >= lo && at < min(hi, t) && abs(axial) < .86 * r.y && dot(delta, delta) < .014 * .014) {
      t = at;
      normal = normalize(delta + vec3(.0001));
      albedo = leaf * .22;
      hit = true;
    }
  }
  for (int j = 0; j < 18; j++) {
    float z = float(j);
    float a = z * 2.399 + seed * 11.;
    vec3 dir = normalize(vec3(cos(a), .35 * sin(z + seed), sin(a)));
    vec3 side = normalize(cross(leader, dir));
    vec3 up = normalize(cross(side, dir));
    vec3 lc = c + dir * (.26 + .62 * hash(vec2(seed, z))) * r + up * (.32 * (hash(vec2(z, seed)) - .5)) * r.y;
    float denom = dot(v, up);
    if (abs(denom) < .01)
      continue;
    float at = dot(lc - o, up) / denom;
    if (at < lo || at >= min(hi, t))
      continue;
    vec3 rel = o + v * at - lc;
    float x = dot(rel, dir) / (.17 + .09 * hash(vec2(z, seed + 3.)));
    float y = dot(rel, side) / (.12 + .06 * hash(vec2(seed + 7., z)));
    if (x * x + y * y < 1.) {
      t = at;
      normal = denom < 0. ? up : -up;
      albedo = leaf * (.78 + .44 * hash(vec2(z, seed + 13.)));
      hit = true;
    }
  }
  return hit;
}

// Irregular porous autumn hardwood foliage spray with sunlit golden/crimson outer canopy & dark interior.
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

  if (nearT < 24. &&
      lamina(o, v, center, radii, lean, seed, nearT, farT, albedo, t, norm, pigment)) {
    matId = 2;
    occl = .85;
    return;
  }

  float at = nearT;
  vec3 radial = b + at * a, pos = o + at * v;
  float leaves = 0.;
  bool found = false;
  float stride = max(.028, (mid + halfSpan - nearT) / 11.);
  for (int j = 0; j < 12; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * 1.15 + pos.y * vec2(.42, -.64);
    float clump = .58 * n(field * 1.6 + seed * 13.) + .42 * n((pos.xy + pos.z * .44) * 4.4 + seed);
    float micro = (1. - band(38., 110., at)) * (n(field * 11.5) - .5);
    float rH = length(radial.xz);
    float az = atan(radial.z, radial.x);
    float lobe = .5 + .5 * cos(az * 5. + seed * 8. + 1.8 * radial.y);
    float fill = 1. - dot(radial, radial) - .34 * (1. - lobe) * rH;
    if (fill > .24 + (clump - .44) * 1.32 + micro * .45) {
      found = true;
      leaves = clump + .50 * micro;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec2 f = pos.xz + pos.y * vec2(.47, -.73);
  norm = normalize(normalize(g) + vec3(0., .24, 0.) +
                   1.75 * vec3(n(f * 4.2 + 8.) - .5, n(pos.xy * 3.6) - .5, n(f * 3.9 + 19.) - .5));
  float outer = sat(.55 * length(radial) + .45 * (radial.y * .5 + .5));
  pigment = mix(albedo * .48, albedo * vec3(1.22, 1.15, .92), outer) * (.56 + .86 * sat(leaves));
  occl = sat(.25 + .75 * outer);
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
  vec2 rings = vec2(angle * 16. + 1.3 * n(pos.xz * .65 + pos.y * .15), pos.y * .65);
  float furrow = band(.38, .66, .6 * n(rings) + .4 * n(rings * 2.6));
  vec3 tang = normalize(cross(axis, az));
  norm = normalize(az - k * axis + tang * (n(rings + vec2(.08, 0)) - n(rings - vec2(.08, 0))) * 3.6);
  pigment = bark * (.34 + .76 * furrow);
  occl = .52 + .48 * furrow;
  matId = 1;
  t = at;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 8.2);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 8.2;
  float h = 8. + 15. * seed;
  float glade = band(15., 26., length(root - vec2(-68., -86.)));
  float prob = (.62 + .38 * band(.22, .72, n(root * .038))) * band(4., 16., height(root)) * glade;
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = min(6.2, h * .44);
  float d = length(q - root);
  return (1. - band(.10 * reach, reach, d)) * (.78 + .22 * n(q * 1.4));
}

// Coupled site + species autumn hardwood palette: crimson sugar maple, glowing gold birch/aspen,
// burnt-sienna oak, and deep spruce-pine accent.
vec3 autumnColor(vec2 root, float seed) {
  float site = fb(root * .018 + vec2(3.1, -1.7));
  float pick = fract(seed * 2.13 + site * .85);
  vec3 crimson = vec3(.48, .055, .025);
  vec3 scarlet = vec3(.58, .135, .022);
  vec3 amber = vec3(.62, .295, .030);
  vec3 gold = vec3(.64, .44, .042);
  vec3 russet = vec3(.36, .135, .035);
  vec3 conifer = vec3(.032, .088, .032);
  if (pick < .20)
    return mix(crimson, scarlet, pick / .20);
  if (pick < .46)
    return mix(scarlet, amber, (pick - .20) / .26);
  if (pick < .74)
    return mix(amber, gold, (pick - .46) / .28);
  if (pick < .88)
    return mix(russet, amber * .82, (pick - .74) / .14);
  return mix(conifer, vec3(.065, .135, .038), (pick - .88) / .12);
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 8.2;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 8.2 * .98;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 290.0)
    return;

  float base = height(root);
  float glade = band(15., 26., length(root - vec2(-68., -86.)));
  float prob = (.66 + .34 * band(.18, .68, n(root * .038))) * band(3.5, 14., base) * glade;
  if (hash(id + 57.) >= prob)
    return;

  float h = 8.5 + 15.5 * seed * (.68 + .32 * n(root * .042));
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.18 && max(low, high) > base - .55) {
    vec3 origin = vec3(root.x, base, root.y);
    float w = 4.6 * (.52 + .64 * sqrt(seed));
    vec3 bark = mix(vec3(.095, .076, .062), vec3(.16, .135, .112), hash(id + 3.));
    vec3 leaf = autumnColor(root, seed);

    vec2 bend = (rand - .5) * .14;
    float r = h * .034;
    vec3 baseP = origin - vec3(0., .65, 0.);
    vec3 join = origin + vec3(bend.x * h, h * .28, bend.y * h);
    vec3 leader = join + vec3(bend.x * h * .30, h * .44, bend.y * h * .30);
    if (start < 125.) {
      limb(o, v, baseP, join, r * 1.28, r * .64, bark, t, norm, pigment, matId, occl);
      limb(o, v, join, leader, r * .70, r * .13, bark, t, norm, pigment, matId, occl);
    }

    int arms = start < 90. ? 8 : 5;
    for (int j = 0; j < 8; j++) {
      if (j >= arms)
        break;
      float z = float(j), u = (z + .38) / float(arms);
      float az = z * 2.399 + seed * 5.1 + .62 * hash(id + z);
      vec2 side = vec2(cos(az), sin(az)), perp = vec2(-side.y, side.x);
      float f = hash(id - z + 9.);
      float cy = h * (.50 + .42 * u + .10 * f);
      float arm = w * (.58 + .38 * f) * (1. - .34 * u) * (.70 + .30 * seed);
      vec3 joint = mix(join, leader, u);
      vec3 elbow =
          joint + vec3(side.x * arm * .58, (cy - joint.y + base) * .44, side.y * arm * .58);
      vec3 tip = origin + vec3(side.x * arm, cy, side.y * arm);
      if (start < 85.) {
        limb(o, v, joint, elbow, r * .46, r * .21, bark * .92, t, norm, pigment, matId, occl);
        limb(o, v, elbow, tip, r * .22, .018, bark, t, norm, pigment, matId, occl);
      }
      int sprays = start < 110. ? 3 : 2;
      for (int k = 0; k < 3; k++) {
        if (k >= sprays)
          break;
        float K = float(k);
        vec3 endP = mix(elbow, tip, .60 + .18 * K);
        endP.xz += perp * (K - 1.0) * arm * .28;
        endP.y += h * .05 * (hash(id - z - K) - .5);
        vec3 radii = vec3(w * (.36 + .12 * f), h * .18 * (.74 + .38 * f), w * (.34 + .10 * seed));
        part(o, v, endP, radii, side * .24, leaf * (.70 + .55 * hash(id + z * .7 + K)), seed + K, t,
             norm, pigment, matId, occl);
      }
    }
    // Understory autumn saplings & regenerating shrubs bridging gaps between mature crowns
    if (seed > .32 && start < 115.) {
      vec2 off = (rand - .5) * 8.2 * .60 + vec2(-1.1, .65);
      vec2 q = root + off;
      float y = height(q);
      vec3 foot = vec3(q.x, y - .18, q.y);
      float ht = 2.0 + 3.8 * rand.y;
      vec3 top = foot + vec3(off.x * .22, ht, off.y * .18);
      limb(o, v, foot, top, .035 + ht * .020, .014, bark, t, norm, pigment, matId, occl);
      vec3 sapCol = autumnColor(q, fract(seed + .37));
      for (int k = 0; k < 4; k++) {
        float z = float(k);
        vec2 side = vec2(cos(z * 2.4 + seed), sin(z * 2.4 + seed));
        vec3 joint = mix(foot, top, .35 + .14 * z);
        vec3 endP = joint + vec3(side.x * (.65 + .14 * z), ht * .32, side.y * (.65 + .14 * z));
        part(o, v, endP, vec3(.75 + .18 * rand.x, ht * .24, .72), side * .35,
             sapCol * (.68 + .35 * rand.y), seed + z, t, norm, pigment, matId, occl);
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
  const float cell = 8.2;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 78; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 290.0))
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

// Foreground golden autumn sedge blades in open swales.
void herbs(vec3 eye, vec3 ray, vec3 sun, vec3 sunCol, vec3 skyAmb, vec3 p, vec3 normal, float dist,
           float visibility, inout vec3 color) {
  if (dist > 26. || normal.y < .55)
    return;
  const float pitch = .36;
  float span = min(5.5, .40 / max(.12, -dot(ray, normal)));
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
  for (int j = 0; j < 22; j++) {
    float seed = hash(id + 13.);
    vec2 root = transpose(R) * ((id + .035 + .93 * vec2(seed, hash(id + 6.))) * pitch);
    float rh = height(root), wet = (.33 + .67 * n(root * .33));
    float tall = .42 * (.22 + .78 * seed) * (.60 + .40 * n(root * 1.4)) * wet;
    vec2 rel = from.xz - root;
    if (tall > .045) {
      float g = from.y - rh;
      for (int k = 0; k < 9; k++) {
        float K = float(k);
        float phi = 6.28 * seed + 2.399 * K + .36 * hash(id - K);
        vec2 d = vec2(cos(phi), sin(phi)), side = vec2(-d.y, d.x);
        float denom = dot(ray.xz, side);
        if (abs(denom) < .002)
          continue;
        float at = -(dot(rel, side) - .016 * sin(phi)) / denom;
        if (at <= .002 || at >= first)
          continue;
        float y = g + ray.y * at;
        if (y < -.015 || y > tall)
          continue;
        float u = sat(y / tall);
        float along = dot(rel + ray.xz * at, d);
        float bend = .22 * tall * u * u;
        if (abs(along - bend) < (.017 + .009 * seed) * (1. - .82 * u)) {
          first = at;
          vec3 baseC = mix(vec3(.08, .10, .028), vec3(.32, .22, .052), .25 + .75 * u);
          float back = pow(sat(dot(ray, sun)), 3.0);
          best = baseC * (skyAmb * (.5 + .5 * u) + sunCol * visibility * (.35 + .65 * u)) +
                 baseC * vec3(1.4, 1.1, .4) * back * visibility * .6;
        }
      }
    }
    if (next.x < next.y) {
      if (next.x >= first)
        break;
      next.x += stepT.x;
      id.x += sign(dir.x);
    } else {
      if (next.y >= first)
        break;
      next.y += stepT.y;
      id.y += sign(dir.y);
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
                                   : uLight == 2 ? vec3(.82, .18, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 165.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.40) : vec3(2.35, 1.58, .92);
  vec3 skyAmb = vec3(.22, .33, .48);
  vec3 bounceCol = vec3(.19, .11, .045);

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

    float drip = contact(q, ground);
    float litter = fb(q * vec2(5., 9.));
    albedo = mix(albedo, mix(vec3(.11, .052, .018), vec3(.46, .20, .042), litter), drip * .84);
    // Distant hills (>240m beyond explicit trees) painted as rich dappled autumn forest tapestry
    float farForest = band(210., 340., t) * band(6., 18., ground);
    vec3 tapCol = mix(vec3(.36, .14, .035), vec3(.48, .28, .048), fb(q * .022));
    tapCol = mix(tapCol, vec3(.34, .055, .028), band(.52, .78, fb(q * .031 + 5.)));
    tapCol = mix(tapCol, vec3(.045, .095, .035), band(.62, .85, n(q * .045)));
    albedo = mix(albedo, tapCol, farForest * .88);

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
    if (vis > .01 && trees(p + normal * max(.08, e * .65), sun, 40., treeDist, treeN, treeC, tmat, tocc))
      vis *= .18;

    float nd = max(dot(normal, sun), 0.);
    float shelter = contact(q, ground);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) * (1. - .64 * shelter) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    if (uDebug == 0)
      herbs(eye, v, sun, sunCol, skyAmb, p, normal, t, vis, color);

    // Crisp cool blue-violet autumn valley haze + warm sun-side scatter
    float haze = 1. - exp(-t / HAZE);
    float s = max(dot(v, sun), 0.);
    vec3 fogCol = mix(vec3(.36, .46, .62), vec3(.86, .68, .48), pow(s, 3.) * .65);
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
    float wrapDiff = sat((dot(treeN, sun) + .38) / 1.38);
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
    if (trees(pos + treeN * .055 + sun * .12, sun, 24., shadeT, shadeN, shadeC, smat, socc))
      shadow *= .36;

    // Luminous stained-glass autumn leaf backlighting (SSS)
    float backLit = pow(sat(dot(v, sun)), 2.8) * (treeMat == 2 ? 1. : 0.);
    vec3 sss = treeC * vec3(1.85, 1.45, .55) * backLit * (.35 + .65 * shadow) * 1.15;
    vec3 amb = skyAmb * (.52 + .48 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .65;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.08 + .92 * dTerm) * treeOccl) + sss;

    float haze = 1. - exp(-treeDist / HAZE);
    float s = max(dot(v, sun), 0.);
    vec3 fogCol = mix(vec3(.36, .46, .62), vec3(.86, .68, .48), pow(s, 3.) * .65);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0)
    color = aces(color * 1.14);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
