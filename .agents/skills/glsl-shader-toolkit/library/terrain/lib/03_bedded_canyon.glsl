#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-03-bedded-canyon
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Differential erosion: Colorado-Plateau bedded sandstone canyon with desert varnish & jointing.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform int uView, uLight, uDebug;
uniform float uSlide;    // lateral camera translation in metres
uniform bool uReference; // finer primary traversal for intersection checks
uniform vec3 uEye, uTarget;
out vec4 fragColor;

float sat(float x) { return clamp(x, 0., 1.); }
float band(float a, float b, float x) { return smoothstep(a, b, x); }

float hash(vec2 p) {
  vec3 a = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973));
  a += dot(a, a.yzx + 33.33);
  return fract((a.x + a.y) * a.z);
}
float n(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
             mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y);
}
const mat2 R = mat2(.8, .6, -.6, .8);
float fb(vec2 p) {
  return .54 * n(p) + .27 * n(R * p * 2.03 + 17.) + .13 * n(p * 4.19 - 8.) +
         .06 * n(R * p * 8.37);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

vec3 cells(vec2 p) {
  vec2 b = floor(p);
  float a = 8., c = 9., k = 0.;
  for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
      vec2 id = b + vec2(i, j);
      float h = hash(id);
      vec2 v = id + .12 + .76 * vec2(h, hash(id + 37.)) - p;
      float d = dot(v, v);
      if (d < a) {
        c = a;
        a = d;
        k = h;
      } else
        c = min(c, d);
    }
  return vec3(sqrt(a), sqrt(c) - sqrt(a), k);
}

const float UNIT = 70., FAR = 2800., SLOPE = 5.0, HAZE = 3800.;
const vec3 EYE = vec3(-117, 81.78, -168);
const vec3 LOOK = vec3(32, 33.62, 220);
const vec3 CLOSE = vec3(-42, 40.44, -105);
const vec3 CLOOK = vec3(-85, 112.83, -10);
const vec3 REVERSE = vec3(118, 146.96, 367);
const vec3 RLOOK = vec3(-63, 105.39, 35);
const vec3 SUN = vec3(-.80, .44, -.40);

float trunk(float z) { return 54. * sin(z * .012) + 23. * sin(z * .025 + .8); }
float incision(vec2 p) {
  float mainD = abs(p.x - trunk(p.y));
  float g = abs(p.y - 125. - p.x * .62 - 14. * sin(.075 * p.x));
  float side = g * .94 + 18. + .31 * abs(p.x - trunk(p.y));
  return min(mainD, side);
}
float bed(vec2 p) { return .045 * p.x + 3. * sin(.016 * p.y); }

float spall(vec2 q, float z) {
  float a = dot(q, vec2(.072, .111)) + z * .016;
  float b = dot(q, vec2(-.123, .047)) - z * .022;
  float da = abs(fract(a + .13 * sin(.34 * b)) - .5) * 7.5;
  float db = abs(fract(b + .09 * sin(.58 * a)) - .5) * 6.9;
  float joint = min(da, db);
  float broken = band(.32, .64, n(vec2(a * .35, z * .095)));
  return broken * (1. - band(.04, 1.25, joint));
}

float height(vec2 p) {
  float d = max(0., incision(p) - 13. + 9. * fb(p * .07));
  float h = 120. * (1. - exp(-d / 75.));
  float z = h - bed(p);
  float runnel = n(vec2(.065 * p.y + .034 * p.x, .017 * z));
  float cut = band(.47, .80, runnel);
  float horizon = z - 2.4 * cut;
  float scarps = 6. * band(14., 18., horizon) + 14. * band(29., 36., horizon) +
                 4. * band(48., 50., horizon) + 10. * band(55., 60., horizon) +
                 18. * band(76., 85., horizon) + 9. * band(98., 102., horizon);
  float exposure = band(8., 35., d);
  float surface = bed(p) + .53 * z + scarps + .47 * min(z, 4.);
  float exposed = exposure * band(1., 6., scarps);
  return surface + .013 * p.y + 1.8 * fb(p * .21) + exposure * (2.8 * ridge(p * .12) - 3.4 * cut) -
         .89 * exposed * spall(p, surface - bed(p));
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float z = p.y - bed(q) - .013 * p.z;
  // Multi-layered Colorado Plateau stratigraphy: deep red Wingate, burnt sienna, buff siltstone, pale caprock
  float bedWave = fb(vec2(z * .26, q.x * .018)) + .16 * sin(z * 1.15) + .09 * sin(z * 3.1);
  vec3 redRock = vec3(.28, .078, .036);
  vec3 sienna = vec3(.58, .22, .095);
  vec3 ochre = vec3(.72, .44, .22);
  vec3 face = mix(redRock, sienna, band(.15, .65, bedWave));
  face = mix(face, ochre, band(.58, .92, bedWave));

  // Pale cream-buff Kayenta/Navajo sandstone benches & cross-bedded caprock
  float silt = band(33., 35.5, z) * (1. - band(37.5, 41., z)) +
               band(66., 70., z) * (1. - band(74.5, 76.5, z)) +
               band(96., 104., z) * .85;
  face = mix(face, vec3(.68, .52, .35), sat(.68 * silt));

  // Manganese-iron desert varnish streaks dripping vertically down steep sandstone cliffs
  float steep = 1. - band(.55, .85, N.y);
  float seep = band(.46, .76, n(vec2(.065 * q.y + .034 * q.x, .014 * z)));
  float varnish = band(.40, .68, fb(vec2(q.x * .22 + q.y * .15, z * .022)));
  face = mix(face, vec3(.06, .048, .052), steep * (.16 + .48 * seep) * varnish);

  // Sandy talus & sparse desert sage/juniper scrub on flat canyon benches & floor
  vec3 benchSand = mix(vec3(.52, .33, .19), vec3(.64, .46, .29), fb(q * .16));
  float scrub = band(.56, .78, fb(q * .14 + 3.1)) * band(.76, .95, N.y);
  vec3 sage = mix(vec3(.11, .16, .07), vec3(.19, .22, .10), fb(q * .8));
  vec3 topCol = mix(benchSand, sage, scrub * .68);
  return mix(face, topCol, band(.74, .93, N.y));
}

float clasts(vec2 q, float diameter, float px) {
  vec3 c = cells(q / diameter);
  float support = 1. - band(.16, .43, c.x);
  return (support * (.4 + c.z) * (.48 + .52 * n(q / diameter * 4.)) - .17) *
         (1. - band(.12, .9, px / diameter));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.07, .20, .48);
  vec3 horizon = mix(vec3(.72, .74, .78), vec3(.92, .76, .58), pow(s, 2.5));
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.45, .28, .12) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.68, 1.42) + vec2(12., 9.);
  float cloud = .68 * fb(q * .74) + .22 * fb(q * 2.8) + .10 * n(q * 9.5);
  float vapor = band(.50, .72, cloud) * band(.01, .16, y);
  vec3 cCol = mix(vec3(.68, .66, .68), vec3(1.16, 1.04, .88), band(.50, .70, cloud) * (.55 + .45 * pow(s, 2.)));
  c = mix(c, cCol, vapor * .78);
  c += vec3(.60, .40, .18) * pow(s, 28.) + vec3(3.0, 2.4, 1.6) * band(.99965, .99995, s);
  return c;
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
  }
  vec3 f = normalize(look - eye),
       right = normalize(cross(abs(f.y) > .999 ? vec3(0, 0, 1) : vec3(0, 1, 0), f)),
       up = cross(f, right);
  eye += uSlide * right;
  vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
  vec3 v = normalize(f + .50 * (uv.x * right + uv.y * up));
  vec3 sun = normalize(uLight == 1 ? vec3(.32, .94, -.34)
                                   : uLight == 2 ? vec3(.84, .17, .38) : SUN);
  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = .013, ceiling = 165.;
  float rise = v.y - grade * v.z;
  float above = eye.y - grade * eye.z - ceiling;
  if (above > 0.)
    t = rise < 0. ? above / -rise : FAR + 1.;
  for (int i = 0; i < 3200; i++) {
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

    float bevel = (1. - band(.68, .92, normal.y)) * (1. - band(.35, 1.2, footprint));
    if (bevel > .001) {
      float z = ground - bed(q) - .013 * q.y;
      float cut = spall(q, z), ce = max(.12, footprint);
      vec3 grad = (vec3(spall(q + vec2(ce, 0), z), spall(q, z + ce),
                        spall(q + vec2(0, ce), z)) - cut) / ce;
      normal = normalize(normal + .36 * bevel * (grad - dot(grad, normal) * normal));
      albedo *= 1. - .18 * cut * bevel;
    }
    float grain = fb(q / (UNIT * .027));
    float bumpScale = UNIT * .025;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .24 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .87 + .20 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));
    albedo *= 1. + .65 * band(.78, .98, normal.y) * clasts(q, .24, footprint);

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
    float nd = max(dot(normal, sun), 0.);
    vec3 sunCol = uLight == 1 ? vec3(1.55, 1.48, 1.38) : vec3(2.35, 1.68, 1.06);
    vec3 skyAmb = vec3(.18, .28, .48);
    // Warm sandstone canyon radiosity bounce glowing into shadowed alcoves!
    float canyonDepth = 1. - band(0., 95., ground);
    vec3 bounce = vec3(.42, .16, .065) * (.35 + .65 * canyonDepth) * (.55 - .45 * normal.y);
    vec3 illum = skyAmb * (.38 + .62 * normal.y) + bounce + sunCol * nd * vis;
    color = albedo * illum;

    // Warm dusty canyon haze
    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.66, .58, .54), sky(vec3(v.x, .03, v.z), sun) * .88, .52);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.10);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
