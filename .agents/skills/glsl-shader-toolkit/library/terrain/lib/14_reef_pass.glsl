#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-14-reef-pass
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// A breached Pacific coral atoll surrounding a turquoise lagoon, with a vegetated sand cay.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform int uView, uLight, uDebug;
uniform float uTime;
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

const float UNIT = 29.0, FAR = 2400.0, SLOPE = 1.9, HAZE = 5800.0;
const vec3 EYE = vec3(363.0, 279.0000000, -385.0);
const vec3 LOOK = vec3(0.0, 0.0000000, -3.0);
const vec3 CLOSE = vec3(91.0, 5.2650390, -200.0);
const vec3 CLOOK = vec3(27.0, 0.0000000, -96.0);
const vec3 REVERSE = vec3(-355.0, 178.0000000, 370.0);
const vec3 RLOOK = vec3(30.0, 0.0000000, 0.0);
const vec3 SUN = vec3(-0.46, 0.80, -0.36);

float reefRadius(vec2 p) {
  vec2 a = p * vec2(.79, 1.);
  vec2 d = a / max(.01, length(a));
  return length(a) - 228. - 23. * sin(3.4 * d.x + 2. * d.y) - 21. * n(d * 5.8) - 4. * n(d * 15.);
}
float pass(vec2 p) {
  return min(length((p - vec2(-291, 20)) / vec2(67, 42)),
             length((p - vec2(80, 232)) / vec2(49, 78)));
}
float cay(vec2 p) {
  float r = reefRadius(p);
  float arc = length((p - vec2(118, -218)) / vec2(90, 44));
  return exp(-sq((r + 5.) / 15.)) * exp(-arc * arc);
}

float height(vec2 p) {
  float r = reefRadius(p), passes = 1. - band(.35, 1.17, pass(p));
  float f = fb(p * .022);
  // Lagoon floor with scattered patch-reef bommies
  float bommie = band(.58, .82, fb(p * .055)) * band(-160., -45., r) * (1. - band(-35., 0., r));
  float lagoon = -3.2 - 12.5 * (1. - band(-165., -30., r)) - 5.5 * f + 6.5 * band(.44, .68, f) +
                 3.8 * bommie;
  float shelf = mix(lagoon, -.62, band(-68., -12., r + 18. * (f - .5)));
  // Spur-and-groove outer reef dropoff into deep pelagic blue
  vec2 dir = p / max(1., length(p));
  float spur = .65 * sin(atan(dir.y, dir.x) * 68. + 2. * n(p * .04)) * band(2., 28., r) *
               (1. - band(32., 58., r));
  shelf -= 28. * band(10., 62., r) - spur;

  float coral = band(-80., -13., r) * (1. - band(6., 38., r));
  float head = band(.46, .71, fb(p * .25)) * (.38 + .62 * band(.30, .68, f));
  float scours = exp(-sq((p.y - 20. - .13 * (p.x + 291.) - 8. * sin(.032 * p.x)) / 12.)) *
                 band(-60., -8., -p.x);
  shelf -= coral * 2.8 * band(.44, .68, n(p * .024));
  // Subtle vegetated dune crest on the sand cay
  float cayH = cay(p);
  float cayCrown = 4.2 * cayH + 1.1 * band(.48, .85, cayH) * (.45 + .55 * fb(p * .35));
  return shelf + coral * (.64 * head + .24 * ridge(p * .69)) + cayCrown -
         passes * (8.8 + 2.4 * f) - 3.0 * scours * (1. - band(28., 65., r));
}

vec3 material(vec3 p, vec3 N, float px) {
  float r = reefRadius(p.xz);
  float cayH = cay(p.xz);
  float growth = band(-78., -40., r) * (1. - band(16., 36., r)) * (1. - band(.08, .44, cayH));
  float head = band(.42, .65, fb(p.xz * .26));
  float ripple = sin(p.x * .91 + p.z * 1.7 + 3. * n(p.xz * .15)) * (1. - band(.1, .85, px));
  // Bright calcareous coral sand
  vec3 sand = vec3(.86, .80, .64) * (.88 + .14 * fb(p.xz * .8) + .04 * ripple);
  // Warm olive-ochre & rose-brown living coral reef flat
  vec3 reef = mix(vec3(.14, .16, .085), vec3(.44, .31, .16), fb(p.xz * .65));
  vec3 base = mix(sand, reef,
                  growth * band(.35, 1.1, pass(p.xz)) *
                      mix(.18 + .50 * head, .82 + .18 * head, band(.36, .62, n(p.xz * .026))));
  // Lush tropical coastal scrub & palms crowning the dry center of the cay
  float veg = band(1.45, 2.55, p.y) * band(.34, .66, fb(p.xz * .28 + 3.));
  vec3 foliage = mix(vec3(.042, .145, .034), vec3(.14, .26, .052), fb(p.xz * .9));
  return mix(base, foliage, veg);
}

float water(vec2 p) { return 0.; }

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Bright tropical Pacific trade-wind sky
  vec3 zenith = vec3(.055, .24, .60);
  vec3 horizon = vec3(.68, .82, .88);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.38, .28, .14) * pow(s, 8.) * (1. - .5 * sat(y));
  vec2 q = v.xz / (y + .06);
  q = R * q * vec2(.75, 1.32) + vec2(42., 14.);
  float cloud = .64 * fb(q * .78) + .26 * fb(q * 2.9) + .10 * n(q * 11.);
  float vapor = band(.48, .70, cloud) * band(.01, .18, y);
  vec3 cDark = vec3(.58, .66, .74);
  vec3 cLit = vec3(1.18, 1.14, 1.06);
  c = mix(c, mix(cDark, cLit, band(.48, .68, cloud) * (.55 + .45 * s)), vapor * .92);
  c += vec3(.55, .42, .22) * pow(s, 32.) + vec3(3.0, 2.6, 2.0) * band(.9997, .99996, s);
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
                                   : uLight == 2 ? vec3(.80, .20, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 14.0;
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
    gap = p.y - max(height(p.xz), water(p.xz));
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

  vec3 sunCol = uLight == 1 ? vec3(1.65, 1.60, 1.48) : vec3(2.10, 1.92, 1.58);
  vec3 skyAmb = vec3(.28, .44, .62);

  vec3 color = sky(v, sun);
  if (hit) {
    for (int i = 0; i < 7; i++) {
      float m = (t + lo) * .5;
      vec3 p = eye + m * v;
      if (p.y > max(height(p.xz), water(p.xz)))
        lo = m;
      else
        t = m;
    }
    vec3 p = eye + t * v;
    vec2 q = p.xz;
    float ground = height(q), level = water(q), depth = max(0., level - ground);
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
        fade * .22 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .88 + .18 * grain + .10 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

    float vis = 1.;
    float reach = UNIT * .015;
    for (int i = 0; i < 48; i++) {
      vec3 a = p + sun * reach;
      float g = a.y - height(a.xz);
      vis = min(vis, sat(.5 + g / (UNIT * .003 + reach * .055)));
      if (vis < .001)
        break;
      reach += clamp(g * .57, reach * .095 + UNIT * .004, reach * .25 + UNIT * .032);
    }
    float nd = max(dot(normal, sun), 0.);
    vec3 illum = skyAmb * (.50 + .50 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    if (depth > 0.) {
      float amp = 1. - band(.35, 2.4, footprint);
      float r = reefRadius(q);
      float exposure = band(-32., 22., r) * band(.50, 1.18, pass(q));
      float fetch = band(.18, 4.5, depth);
      vec2 adv = q - vec2(.85, .31) * uTime;
      vec2 w = R * adv;
      float pack = n(w * .094);
      float phase = w.x * .60 + 2.4 * n(w * .12) + .6 * sin(w.y * .29);
      vec2 cap = vec2(n(adv * vec2(.72, .37) + 13.) - n(adv * vec2(.72, .37)),
                      n(w * .66 + 7.) - n(w * .66));
      vec2 tilt = (.014 + .040 * fetch + .046 * exposure) * cap +
                  .048 * exposure * pack * cos(phase) * vec2(.8, .35);
      vec3 wn = normalize(vec3(amp * tilt.x, 1., amp * tilt.y));
      vec3 under = refract(v, wn, 1. / 1.333);
      float path = depth / max(.45, -under.y);
      vec2 bottom = q + under.xz * path;
      float seabed = height(bottom);
      path = max(0., -seabed) / max(.45, -under.y);

      // Authentic tropical Beer-Lambert spectral extinction: turquoise shallows -> deep cobalt ocean
      vec3 tr = exp(-path * vec3(.42, .085, .052));
      vec3 bottomColor = material(vec3(bottom.x, seabed, bottom.y), vec3(0, 1, 0), footprint) *
                         (skyAmb * .85 + sunCol * max(.15, sun.y));
      vec3 volShallow = vec3(.018, .36, .40);
      vec3 volDeep = vec3(.006, .062, .185);
      vec3 vol = mix(volShallow, volDeep, band(2.5, 20., path));
      float lens = sq(ridge(bottom * .76 + uTime * .06));
      bottomColor *= .85 + .32 * lens * exp(-.18 * path);

      float fres = .022 + .92 * pow(1. - sat(dot(-v, wn)), 5.);
      vec3 ref = reflect(v, wn);
      color = mix(bottomColor * tr + vol * (1. - tr), sky(ref, sun), fres);
      color += sunCol * pow(max(0., dot(ref, sun)), 640.) * .9;

      // Crisp white surf breaking along the windward reef crest + frothy lace trails
      float crest = band(-2., 7., r) * (1. - band(10., 26., r)) * (1. - band(.20, 1.8, depth));
      float lace = band(.44, .68, fb(q * .68) + .18 * cos(phase));
      float surfMask = sat(crest * lace * (.16 + .84 * exposure * band(.24, .64, n(q * .05))));
      vec3 foam = vec3(.95, .97, .98) * (skyAmb * .65 + sunCol * .48);
      color = mix(color, foam, surfMask);
    }

    float haze = 1. - exp(-t / HAZE);
    color = mix(color, sky(vec3(v.x, .03, v.z), sun) * .88, haze);
    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), sat(depth), t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (!hit && v.y < 0. && uDebug == 0) {
    float openT = -eye.y / v.y;
    float fres = .022 + .92 * pow(1. - sat(-v.y), 5.);
    vec3 deep = mix(vec3(.006, .062, .185), sky(reflect(v, vec3(0, 1, 0)), sun), fres);
    color = mix(deep, sky(vec3(v.x, .03, v.z), sun) * .88, 1. - exp(-openT / HAZE));
  }

  if (uDebug == 0)
    color = aces(color * 1.12);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
