#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-23-redwood-ravine
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Summer coastal redwoods flanking a mossy bedrock cascade in humid Pacific light.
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
  return .52 * n(p) + .26 * n(R * p * 2.03 + 17.1) + .14 * n(p * 4.17 - 8.3) +
         .08 * n(R * p * 8.41 + 3.7);
}
float fb3(vec2 p) {
  return .58 * n(p) + .28 * n(R * p * 2.07 + 11.4) + .14 * n(p * 4.21 - 5.2);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

// Fast angular fractured boulder relief (2x2 jittered Voronoi, only evaluated on near banks).
float boulder(vec2 p, float scale) {
  vec2 g = R * p / scale;
  vec2 id = floor(g), f = fract(g);
  float d1 = 8., d2 = 8., h = 0.;
  for (int j = 0; j <= 1; j++) {
    for (int i = 0; i <= 1; i++) {
      vec2 o = vec2(float(i), float(j)) - step(f, vec2(.5));
      vec2 r = o + .18 + .64 * hash2(id + o) - f;
      float d = dot(r, r);
      if (d < d1) {
        d2 = d1;
        d1 = d;
        h = hash(id + o + 7.3);
      } else if (d < d2) {
        d2 = d;
      }
    }
  }
  float edge = sqrt(d2) - sqrt(d1);
  float dome = max(0., 1. - d1 * 2.2);
  float crag = .74 + .26 * ridge(p * (2.4 / scale) + h * 9.);
  return band(.03, .40, edge) * pow(dome, .62) * crag * (.45 + .55 * h);
}

const float UNIT = 4.0, FAR = 320.0, SLOPE = 3.5, HAZE = 155.0;
const vec3 EYE = vec3(-3.8, 2.35, -17.2);
const vec3 LOOK = vec3(1.4, 5.2, 22.0);
const vec3 CLOSE = vec3(-3.9, 1.15, -11.5);
const vec3 CLOOK = vec3(0.6, 2.0, 12.0);
const vec3 REVERSE = vec3(8.5, 8.8, 36.0);
const vec3 RLOOK = vec3(-1.2, 2.4, -9.0);
// Cross-backlit coastal sun slicing diagonally across the waterfall, mossy log, and trunks.
const vec3 SUN = vec3(-0.62, 0.52, 0.58);

float axis(vec2 p) { return 2.6 * sin(.135 * p.y) + 1.6 * sin(.068 * p.y + .55); }
float channel(vec2 p) { return abs(p.x - axis(p)); }
float thalweg(vec2 p) {
  // Clamped: the sun-shadow march samples kilometres away, where tanh overflows on some backends.
  return 1.75 * tanh(clamp(p.y * .055, -10., 10.)) + 2.65 * band(4.2, 6.8, p.y) +
         1.15 * band(-11.8, -9.0, p.y);
}

float bedrock(vec2 p) {
  float d = channel(p);
  float side = band(.75, 19., d);
  float shelf = .38 * sin(thalweg(p) * 2.2 + fb3(p * .14) * 3.5) * band(1.8, 9., d);
  float bankMask = band(.45, 3.6, d) * (1. - band(7.5, 16., d));
  float rockLarge = 0., rockMed = 0.;
  if (d < 15.5 && p.y > -26. && p.y < 52.) {
    rockLarge = boulder(p, 2.35) * (.18 + .74 * bankMask * band(.20, .68, n(p * .15)));
    rockMed = boulder(p + vec2(3.1, -1.7), .85) * (.10 + .22 * bankMask);
  }
  float ridgeBack = 24. * band(48., 112., p.y) * (.55 + .45 * fb(p * .022));
  return thalweg(p) - .34 + side * (6.2 + 7.8 * fb(p * .10)) + 7.2 * band(18., 54., d) +
         shelf + .32 * fb(p * .58) + rockLarge + rockMed + ridgeBack;
}
float stage(vec2 p) {
  float drop1 = band(4.0, 7.0, p.y);
  float drop2 = band(-12.0, -8.8, p.y);
  float ripple = .032 * sin(p.y * 2.1 + .6 * sin(p.x * 3.4));
  return thalweg(p) - .03 + ripple * (1. - .6 * (drop1 * (1. - drop1) + drop2 * (1. - drop2)));
}
float height(vec2 p) { return max(bedrock(p), stage(p)); }

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float d = channel(q);
  float rockH = (d < 15.5 && q.y > -26. && q.y < 52.) ? boulder(q, 2.35) : 0.;
  float fine = fb(q * 2.4);
  float micro = n(R * q * 9.5);
  vec3 wetStone = mix(vec3(.042, .048, .050), vec3(.125, .122, .108), fine);
  vec3 dryStone = mix(vec3(.095, .092, .084), vec3(.195, .178, .148), fine);
  float aboveWater = p.y - stage(q);
  float damp = 1. - band(0., .75, aboveWater);
  vec3 stone = mix(dryStone, wetStone * .68, damp);

  // Rich redwood forest duff: deep cinnamon-umber needles, dark humus, subtle twigs
  vec3 humus = vec3(.048, .030, .017);
  vec3 needleLit = vec3(.145, .072, .031);
  vec3 duffCol = mix(humus, needleLit, .35 + .55 * fb(R * q * vec2(4.2, 2.3)) + .18 * (micro - .5));

  // Velvety Pacific Northwest emerald moss on upward-facing boulders & damp banks
  float mossMask = band(.26, .64, fb(q * .78 + 3.1)) * band(.52, .86, N.y) *
                   (band(.12, .55, aboveWater) * .75 + .25);
  vec3 mossCol = mix(vec3(.045, .095, .022), vec3(.115, .195, .038), fb(q * 3.2));

  float duffMask = band(1.15, 4.2, d) * (1. - band(.22, .52, rockH)) * band(.42, .78, N.y);
  vec3 base = mix(stone, duffCol, duffMask);
  base = mix(base, mossCol, sat(mossMask * (.55 + .45 * band(.15, .45, rockH))));
  base *= mix(1., .52, damp * band(.0, 2.2, d));
  return base;
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.10, .24, .44);
  vec3 horizon = vec3(.66, .76, .80);
  vec3 c = mix(horizon, zenith, pow(sat(y), .52));
  c += vec3(.42, .30, .16) * pow(s, 6.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .065);
  q = R * q * vec2(.68, 1.35) + vec2(42., 7.);
  float cloud = .64 * fb(q * 1.15) + .24 * fb(q * 2.9 + 5.) + .12 * n(q * 9.5);
  float vapor = band(.38, .68, cloud) * band(.01, .18, y);
  vec3 cloudDark = mix(vec3(.48, .56, .64), vec3(.72, .70, .66), pow(s, 3.));
  vec3 cloudLit = vec3(1.18, 1.08, .92);
  vec3 cloudCol = mix(cloudDark, cloudLit, band(.42, .68, cloud) * (.55 + .45 * pow(s, 2.)));
  c = mix(c, cloudCol, vapor * .88);
  c += vec3(.55, .38, .18) * pow(s, 28.) + vec3(2.8, 2.3, 1.65) * band(.99965, .99995, s);
  return c;
}

// Feathery, porous coastal redwood bough sprays inside a flattened sheared ellipsoid.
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
  float stride = max(.022, (mid + halfSpan - nearT) / 13.);
  for (int j = 0; j < 14; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * 1.45 + pos.y * vec2(.35, -.42);
    float clump = .56 * n(field * 1.9 + seed * 13.7) + .44 * n((pos.xy + pos.z * .55) * 5.6 + seed * 5.);
    float needle = (1. - band(32., 115., at)) * (n(field * 14.5 + pos.y * 4.2) - .5);
    float rHoriz = length(radial.xz);
    float az = atan(radial.z, radial.x);
    float fan = .5 + .5 * cos(az * 7. + seed * 9.3 + 2.4 * radial.y + 1.8 * rHoriz);
    float droop = radial.y + .30 * rHoriz * rHoriz - .12;
    float fill = 1. - rHoriz * rHoriz - 2.35 * droop * droop;
    fill -= .52 * (1. - fan) * rHoriz;
    float thresh = .40 + (clump - .46) * 1.38 + needle * .58;
    if (fill > thresh) {
      found = true;
      leaves = clump + .55 * needle;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec2 f = pos.xz + pos.y * vec2(.41, -.63);
  norm = normalize(normalize(g) + vec3(0., .25, 0.) +
                   1.95 * vec3(n(f * 5.2 + 8.) - .5, n(pos.xy * 4.5) - .5, n(f * 4.8 + 19.) - .5));
  float outer = sat(length(radial) * .85 + .15 * radial.y);
  vec3 tipCol = albedo * vec3(1.22, 1.35, .88);
  pigment = mix(albedo * .58, tipCol, outer) * (.55 + .85 * sat(leaves));
  occl = sat(.25 + .75 * outer);
  matId = 2;
  t = at;
}

// Deeply fluted fibrous coastal redwood bark on tapered trunk/bough segments.
void limb(vec3 o, vec3 v, vec3 foot, vec3 tip, float r0, float r1, vec3 bark, float baseY,
          inout float t, inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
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
  // World-Y continuous bark furrows eliminate segment seam on tall trunks
  vec2 rings = vec2(angle * 22. + 1.8 * n(pos.xz * .55 + pos.y * .14), pos.y * .55);
  float split = .58 * n(rings) + .42 * n(rings * vec2(2.6, 1.9) + .55 * sin(pos.y * .68));
  float ridgeVal = band(.34, .66, split);
  vec3 tang = normalize(cross(axis, az));
  float dSplit = n(rings + vec2(.07, 0)) - n(rings - vec2(.07, 0));
  norm = normalize(az - k * axis + tang * dSplit * 5.2);

  vec3 fissure = bark * .26;
  vec3 fibrous = bark * vec3(1.18, .98, .86);
  pigment = mix(fissure, fibrous, ridgeVal) * (.84 + .28 * n(pos.xy * 4.5 + pos.z));
  float aboveBase = pos.y - baseY;
  float baseMoss = (1. - band(.2, 2.2, aboveBase)) * band(.36, .70, n(pos.xz * 1.9 + pos.y * .8));
  pigment = mix(pigment, vec3(.052, .105, .026), baseMoss * .65);
  occl = .45 + .55 * ridgeVal;
  matId = 1;
  t = at;
}

// Sword ferns (Polystichum munitum): gracefully arched fronds with tapered pinnae & backlit tips.
bool ferns(vec3 o, vec3 v, float limit, out float t, out vec3 norm, out vec3 pigment) {
  t = min(limit, 36.);
  float cap = t;
  vec2 sg = sign(v.xz + vec2(1e-9)), inv = sg / max(abs(v.xz), vec2(.00001));
  const float cell = 1.15;
  vec2 id = floor(o.xz / cell), next = ((id + step(vec2(0), sg)) * cell - o.xz) * inv;
  float entry = 0.;
  for (int i = 0; i < 48; i++) {
    if (entry >= t)
      break;
    float seed = hash(id + 19.);
    vec2 root = (id + .34 + .32 * vec2(seed, hash(id + 14.))) * cell;
    float g = height(root), end = min(t, min(next.x, next.y));
    float lo = o.y + v.y * entry, hi = o.y + v.y * end;
    if (seed > .14 + .28 * n(root * .21) && channel(root) > 1.15 && min(lo, hi) < g + 1.35 &&
        max(lo, hi) > g - .35) {
      vec3 p = o - vec3(root.x, g - .06, root.y);
      for (int j = 0; j < 9; j++) {
        float z = float(j);
        float angle = z * 2.399 + 6.28 * seed + .48 * hash(id + z + 4.);
        vec2 d = vec2(cos(angle), sin(angle)), side = vec2(-d.y, d.x);
        float len = .55 + .34 * hash(id + z);
        float h = (.48 + .56 * seed) * (.72 + .46 * hash(id - z));
        float r = dot(p.xz, d) / len, dr = dot(v.xz, d) / len;
        float A = 1.38 * h * dr * dr, B = v.y - h * dr * (1.98 - 2.76 * r),
              C = p.y - h * r * (1.98 - 1.38 * r);
        float ds = B * B - 4. * A * C;
        if (ds < 0.)
          continue;
        for (int k = 0; k < 2; k++) {
          float at = A < .000001 ? -C / (abs(B) > .00001 ? B : .00001)
                                 : (-B + (k == 0 ? -1. : 1.) * sqrt(ds)) / (2. * A);
          float u = r + dr * at;
          if (at <= .012 || at >= t || u < 0. || u > 1.)
            continue;
          float lateral = dot(p.xz + v.xz * at, side);
          float pinna = abs(fract(u * 18. - abs(lateral) * 7.5 + .5) - .5);
          float width = .15 * pow(sin(3.14159 * u), .82) * (.88 + .24 * seed);
          if (abs(lateral) > max(.005, width * (1. - band(.15, .45, pinna))))
            continue;
          t = at;
          norm = normalize(
              vec3(-d.x * h * (1.98 - 2.76 * u) / len, 1., -d.y * h * (1.98 - 2.76 * u) / len) +
              vec3(side.x, .0, side.y) * sign(lateral) * .42);
          pigment = mix(vec3(.018, .062, .016), vec3(.14, .28, .042), .22 + .62 * u + .16 * seed);
        }
      }
    }
    if (next.x < next.y) {
      entry = next.x;
      next.x += cell * abs(inv.x);
      id.x += sg.x;
    } else {
      entry = next.y;
      next.y += cell * abs(inv.y);
      id.y += sg.y;
    }
  }
  return t < cap;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 11.5);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 11.5;
  float h = 12. + 40. * seed * seed;
  float prob = band(1.9, 5.2, channel(root)) * (.48 + .52 * band(.18, .66, n(root * .065)));
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = min(5.2, h * .34);
  float d = length(q - root);
  return (1. - band(.10 * reach, reach, d)) * (.78 + .22 * n(q * 1.4));
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 11.5;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 11.5 * .88;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 185.0)
    return;
  float stand = n(root * .035 + 8.);
  float h = 12. + 40. * seed * seed;
  float prob = band(1.9, 5.2, channel(root)) * (.48 + .52 * band(.18, .66, n(root * .065)));
  if (hash(id + 57.) >= prob)
    return;

  float base = height(root);
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.12 && max(low, high) > base - .55) {
    vec3 origin = vec3(root.x, base, root.y);
    float age = seed * seed;
    vec2 lean = (rand - .5) * .055;
    vec3 trunk = vec3(lean.x, 1., lean.y);
    float radius = h * (.017 + .015 * age);
    vec3 bark = mix(vec3(.135, .062, .032), vec3(.265, .112, .048), hash(id + 3.));
    vec3 leaf = mix(vec3(.022, .072, .026), vec3(.062, .135, .042), stand);

    limb(o, v, origin - trunk * (1.2 + radius), origin + trunk * h * .15, radius * 1.46,
         radius * .88, bark, base, t, norm, pigment, matId, occl);
    limb(o, v, origin + trunk * h * .148, origin + trunk * h, radius * .88, .055, bark, base, t,
         norm, pigment, matId, occl);

    if (start < 48.) {
      for (int j = 0; j < 5; j++) {
        float a = seed * 9. + float(j) * 1.256 + .25 * hash(id + float(j));
        vec2 shift = vec2(cos(a), sin(a)) * radius * 1.55;
        vec2 endRoot = root + shift;
        limb(o, v, vec3(endRoot.x, height(endRoot) - .35, endRoot.y),
             origin + trunk * (2.6 * radius), radius * .44, .09, bark * .78, base, t, norm, pigment,
             matId, occl);
      }
    }
    if (start < 52.) {
      for (int j = 0; j < 3; j++) {
        float f = float(j);
        float a = f * 2.35 + seed * 17.;
        vec3 joint = origin + trunk * h * (.14 + .10 * f + .06 * seed);
        vec3 kicked = joint + vec3(cos(a) * 1.35, .15 - .25 * f, sin(a) * 1.35);
        limb(o, v, joint, kicked, .13, .038, bark * .70, base - 9., t, norm, pigment, matId, occl);
      }
    }

    float lower = .18 + .32 * age;
    int count = start < 72. ? 16 : 9;
    for (int j = 0; j < 16; j++) {
      if (j >= count)
        break;
      float u = (float(j) + .25) / float(count);
      float a = seed * 6.28 + 2.399 * float(j);
      vec2 side = vec2(cos(a), sin(a));
      float whorl = h * (lower + (.995 - lower) * u);
      float len = (2.6 + 3.4 * age) * (1. - .72 * u) * (.68 + .38 * hash(id + float(j)));
      vec3 joint = origin + trunk * whorl;
      float droopY = mix(-.18, .28, u);
      vec3 elbow = joint + vec3(side.x * len * .54, len * droopY * .55, side.y * len * .54);
      vec3 endP = joint + vec3(side.x * len, len * (droopY + .18 * u), side.y * len);
      if (start < 78.) {
        limb(o, v, joint, elbow, .075 + .14 * (1. - u), .07, bark, base - 9., t, norm, pigment,
             matId, occl);
        limb(o, v, elbow, endP, .075, .018, bark, base - 9., t, norm, pigment, matId, occl);
      }
      vec2 perp = vec2(-side.y, side.x);
      int sprays = start < 68. ? 4 : 2;
      for (int k = 0; k < 4; k++) {
        if (k >= sprays)
          break;
        float f = (float(k) + .45) / float(sprays);
        vec3 sprig = mix(elbow, endP, f);
        vec2 off = perp * len * (.34 * sin(4.7 * float(k) + seed * 3.));
        sprig.xz += off;
        sprig.y += .18 * (float(k % 2) - .4);
        vec3 rr = vec3(len * .56 + .38, len * .17 + .20, len * .56 + .38);
        part(o, v, sprig, rr, perp * .18, leaf, seed + f * 1.7 + u, t, norm, pigment, matId, occl);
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
  const float cell = 11.5;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 72; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 185.0))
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

// Fast canopy gap transmittance for volumetric sunbeams through the cathedral ravine.
float canopySun(vec3 p, vec3 sun) {
  float dCh = channel(p.xz);
  float hApprox = thalweg(p.xz) + band(.75, 19., dCh) * 10.5;
  float hCanopy = max(2., hApprox + 22. - p.y);
  vec2 cp = p.xz + sun.xz * (hCanopy / max(.22, sun.y));
  float shafts = band(.34, .68, fb3(cp * .085 + vec2(1.7, -2.3)));
  return mix(.14, 1., shafts);
}

// Volumetric humid Pacific ravine mist & golden-hour sunbeams (kept clear in foreground!).
vec3 ravineMist(vec3 eye, vec3 v, float maxT, vec3 sun) {
  float startT = 10.0;
  float endT = min(maxT, 145.);
  if (endT <= startT)
    return vec3(0);
  float cosT = dot(v, sun);
  float g = .66;
  float hg = (1. - g * g) / (4. * 3.14159 * pow(max(.05, 1. + g * g - 2. * g * cosT), 1.5));
  vec3 sunWarm = vec3(1.28, .90, .50);
  vec3 mistAmb = vec3(.16, .27, .34);

  vec3 accum = vec3(0);
  float trans = 1.;
  const int STEPS = 6;
  float dt = (endT - startT) / float(STEPS);
  for (int i = 0; i < STEPS; i++) {
    float s = startT + (float(i) + .5) * dt;
    vec3 p = eye + v * s;
    float dCh = channel(p.xz);
    float gndApprox = thalweg(p.xz) + band(.75, 19., dCh) * 9.5;
    float above = max(0., p.y - gndApprox);
    float distRamp = band(10., 38., s);
    float dens = distRamp * (.0018 + .0038 * exp(-dCh * .12)) * exp(-above * .048);
    dens += .009 * exp(-sq((p.z - 5.2) / 3.8) - sq(dCh / 4.2)) * exp(-above * .22);
    float lit = canopySun(p, sun);
    vec3 scatter = mistAmb + sunWarm * lit * (.28 + 1.35 * hg);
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
                                   : uLight == 2 ? vec3(.82, .19, .45) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 122.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.38) : vec3(2.25, 1.64, 1.05);
  vec3 skyAmb = vec3(.22, .34, .44);
  vec3 bounceCol = vec3(.14, .11, .06);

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

    float grain = fb(q / (UNIT * .025));
    float bumpScale = UNIT * .024;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .26 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .86 + .22 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

    float vis = 1.;
    float reach = UNIT * .015;
    vec2 pa = vec2(-4.1, 1.6), pb = vec2(6.4, 4.3);
    vec3 aLog = vec3(pa.x, height(pa) - .10, pa.y), bLog = vec3(pb.x, height(pb) - .12, pb.y);
    float shadeLog = 18.;
    vec3 ln, lc;
    int lm = 1;
    float locc = 1.;
    limb(p + normal * .055, sun, aLog, bLog, .36, .24, vec3(.1), -99., shadeLog, ln, lc, lm, locc);
    if (shadeLog < 18.)
      vis = .20;
    for (int i = 0; i < 64; i++) {
      vec3 a = p + sun * reach;
      float g = a.y - height(a.xz);
      vis = min(vis, sat(.5 + g / (UNIT * .003 + reach * .055)));
      if (vis < .001)
        break;
      reach += clamp(g * .57, reach * .095 + UNIT * .004, reach * .25 + UNIT * .032);
    }
    float treeDist, ft, tocc;
    vec3 treeN, treeC, fnorm, fc;
    int tmat;
    if (ferns(p + normal * .026, sun, 2.6, ft, fnorm, fc))
      vis *= .42;
    if (vis > .01 && trees(p + normal * max(.08, e * .65), sun, 48., treeDist, treeN, treeC, tmat, tocc))
      vis *= .16;

    float nd = max(dot(normal, sun), 0.);
    float shelter = contact(q, ground);
    vec3 illum = skyAmb * (.42 + .58 * normal.y) * (1. - .68 * shelter) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    float damp = 1. - band(0., .85, ground - stage(q));
    vec3 halfV = normalize(sun - v);
    float spec = pow(max(dot(normal, halfV), 0.), 36.) * damp * vis * .45;
    color += sunCol * spec;

    float depth = max(0., stage(q) - bedrock(q));
    if (depth > 0.) {
      float riffle = fb3(q * vec2(2.6, 5.4));
      float riffle2 = n(q * vec2(5.2, 8.8));
      vec3 wn = normalize(normal + vec3(.085 * (riffle - .5), 0., .06 * (riffle2 - .5)));
      float fres = .03 + .85 * pow(1. - sat(dot(-v, wn)), 5.);
      vec3 reflDir = reflect(v, wn);
      vec3 reflEnv = mix(vec3(.028, .055, .035), sky(reflDir, sun) * .85, band(.18, .75, reflDir.y));
      float glint = pow(max(dot(reflDir, sun), 0.), 160.) * vis * 2.2;
      float path = depth / max(.62, -refract(v, wn, .75).y);
      vec3 water = mix(color * exp(-path * vec3(2.4, 1.45, 1.35)), reflEnv, fres) + sunCol * glint * .35;
      float slopeFroth = band(.07, .28, 1. - normal.y) * band(.22, .64, fb(q * vec2(6.5, 1.6)));
      float plunge1 = exp(-sq((q.y - 3.9) / 1.4)) * band(.50, .82, riffle);
      float plunge2 = exp(-sq((q.y + 12.1) / 1.4)) * band(.50, .82, riffle);
      float froth = sat(slopeFroth * 1.15 + plunge1 + plunge2);
      vec3 foamCol = vec3(.78, .84, .86) * (skyAmb * 1.3 + sunCol * (.28 + .72 * vis) * .55);
      color = mix(color, mix(water, foamCol, froth), band(0., .055, depth));
    }

    float haze = 1. - exp(-max(0., t - 12.) / HAZE);
    vec3 fogCol = mix(vec3(.30, .40, .44), sky(vec3(v.x, .04, v.z), sun) * .78, .62);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  float treeDist, fernT, treeOccl = 1.;
  vec3 treeN, treeC, fernN, fernC;
  int treeMat = 1;
  float limit = hit ? t : FAR;
  bool woody = trees(eye, v, limit, treeDist, treeN, treeC, treeMat, treeOccl);

  vec2 pa = vec2(-4.1, 1.6), pb = vec2(6.4, 4.3);
  vec3 A = vec3(pa.x, height(pa) - .10, pa.y), B = vec3(pb.x, height(pb) - .12, pb.y);
  float old = treeDist;
  limb(eye, v, A, B, .36, .24, vec3(.145, .072, .036), -99., treeDist, treeN, treeC, treeMat, treeOccl);
  if (treeDist < old) {
    woody = true;
    vec3 logPos = eye + treeDist * v;
    float mossCap = band(.26, .76, treeN.y) * band(.22, .62, fb(logPos.xz * 2.4));
    treeC = mix(treeC, vec3(.068, .148, .028), mossCap * .92);
    treeMat = mossCap > .5 ? 2 : 1;
  }

  bool fern = ferns(eye, v, woody ? treeDist : limit, fernT, fernN, fernC);
  if (fern || woody) {
    if (fern) {
      treeDist = fernT;
      treeN = fernN;
      treeC = fernC;
      treeMat = 2;
      treeOccl = .85;
    }
    primaryT = treeDist;
    vec3 pos = eye + v * treeDist;
    float diffuse = max(0., dot(treeN, sun));
    float wrapDiff = sat((dot(treeN, sun) + .35) / 1.35);
    float shadow = 1.;
    for (int j = 1; j <= 6; j++) {
      float reach = float(j * j) * .88;
      vec3 a = pos + sun * reach;
      if (a.y < height(a.xz)) {
        shadow = .14;
        break;
      }
    }
    float shadowT, socc;
    vec3 sn, sc;
    int smat;
    if (trees(pos + sun * .12 + treeN * .05, sun, 44., shadowT, sn, sc, smat, socc))
      shadow *= .26;

    float backLit = pow(sat(dot(v, sun)), 3.2) * (treeMat == 2 ? 1. : 0.);
    vec3 sss = treeC * vec3(1.55, 1.95, .65) * backLit * (.35 + .65 * shadow) * 1.15;
    float rim = pow(1. - sat(dot(-v, treeN)), 3.5) * pow(sat(dot(v, sun)), 2.0) * (treeMat == 1 ? .45 : .25);
    vec3 amb = skyAmb * (.55 + .45 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .7;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.08 + .92 * dTerm) * treeOccl) + sss +
            sunCol * rim * shadow * .35;

    float haze = 1. - exp(-max(0., treeDist - 12.) / HAZE);
    vec3 fogCol = mix(vec3(.30, .40, .44), sky(vec3(v.x, .04, v.z), sun) * .78, .62);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0) {
    color += ravineMist(eye, v, primaryT, sun);
    color = aces(color * 1.22);
  }
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
