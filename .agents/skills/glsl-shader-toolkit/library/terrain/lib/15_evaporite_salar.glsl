#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-15-evaporite-salar
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Efflorescent halite polygons surrounding mirror-calm brine pans beneath Andean peaks.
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

// Fast 2x2 Voronoi for halite salt crust polygons.
vec3 cells(vec2 p) {
  vec2 b = floor(p), f = fract(p);
  float a = 8., c = 9., k = 0.;
  for (int j = 0; j <= 1; j++)
    for (int i = 0; i <= 1; i++) {
      vec2 o = vec2(float(i), float(j)) - step(f, vec2(.5));
      vec2 id = b + o;
      float h = hash(id);
      vec2 v = o + .14 + .72 * vec2(h, hash(id + 37.)) - f;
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

const float UNIT = 7.0, FAR = 3700.0, SLOPE = 2.8, HAZE = 4400.0;
const vec3 EYE = vec3(12.0, 2.9248579, 27.0);
const vec3 LOOK = vec3(-8.0, 0.0180000, -17.0);
const vec3 CLOSE = vec3(-6.0, 1.1180000, -8.0);
const vec3 CLOOK = vec3(0.0, 0.0180000, -2.0);
const vec3 REVERSE = vec3(-9.0, 3.2179999, -17.0);
const vec3 RLOOK = vec3(6.0, 0.1485127, 29.0);
// Crisp low Andean golden-hour sun reflecting across the mirror brine.
const vec3 SUN = vec3(-0.74, 0.28, -0.61);

float margin(vec2 p) { return band(260., 740., length(p * vec2(.75, 1.))); }
float seam(vec2 p) {
  vec2 k = R * (p + vec2(2.6 * sin(.15 * p.x), 2.1 * sin(.13 * p.y))) / 2.7 +
           .14 * vec2(n(p * .87), n(p * .72 + 7.));
  return cells(k).y;
}
float pan(vec2 p) { return .21 * n(p * .038) + .12 * fb(p * .106) - .133; }
float mountains(vec2 p) {
  return 14. + 175. * sq(fb(p * .0048)) + 28. * ridge(p * .016) + 9. * ridge(p * .042);
}

float height(vec2 p) {
  float m = margin(p), base = pan(p);
  if (m > .999)
    return base + mountains(p);
  float seamDist = seam(p);
  float saltRidge =
      (.055 + .078 * band(-.01, .085, base)) * exp(-seamDist * 13.5) * (.25 + .85 * n(p * .45));
  return base + saltRidge + .018 * fb(p * 4.2) + m * mountains(p);
}

vec3 mountainColor(vec3 p, vec3 N) {
  float dust = fb(p.xz * .018);
  vec3 rock = mix(vec3(.24, .145, .115), vec3(.46, .31, .21), dust);
  float snow = band(82., 138., p.y + 18. * (fb(p.xz * .015) - .5)) * band(.55, .82, N.y);
  return mix(rock, vec3(.90, .92, .96), snow);
}

vec3 material(vec3 p, vec3 N, float px) {
  float m = margin(p.xz);
  if (m > .55)
    return mountainColor(p, N);
  float join = exp(-seam(p.xz) * 12.);
  float dry = band(.006, .090, p.y);
  float dust = fb(p.xz * .42);
  // Warm pinkish-tan damp evaporite clay grading into crisp bright crystalline halite crust
  vec3 wetCrust = vec3(.44, .35, .28);
  vec3 drySalt = vec3(.88, .86, .80);
  vec3 salt = mix(wetCrust, drySalt, .28 + .68 * dry);
  salt = mix(salt, vec3(.98, .96, .91), join * .78);
  vec3 rim = mountainColor(p, N);
  return mix(salt * (.92 + .12 * dust), rim, band(.03, .42, m));
}

float water(vec2 p) { return .018; }

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // High-altitude Altiplano sapphire zenith + warm peach-gold horizon glow
  vec3 zenith = vec3(.045, .17, .48);
  vec3 horizon = vec3(.78, .74, .70);
  vec3 c = mix(horizon, zenith, pow(sat(y), .44));
  c += vec3(.65, .36, .16) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .06);
  q = R * q * vec2(.72, 1.38) + vec2(45., 15.);
  float cloud = .64 * fb(q * .74) + .26 * fb(q * 2.8) + .10 * n(q * 11.);
  float vapor = band(.46, .70, cloud) * band(.01, .18, y);
  vec3 cDark = mix(vec3(.48, .54, .66), vec3(.84, .62, .48), pow(s, 2.2));
  vec3 cLit = vec3(1.24, 1.04, .84);
  c = mix(c, mix(cDark, cLit, band(.45, .68, cloud) * (.52 + .48 * s)), vapor * .90);
  c += vec3(.72, .44, .20) * pow(s, 28.) + vec3(3.4, 2.6, 1.8) * band(.9997, .99996, s);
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
                                   : uLight == 2 ? vec3(.84, .18, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 210.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.62, 1.56, 1.44) : vec3(2.35, 1.58, .98);
  vec3 skyAmb = vec3(.22, .34, .56);
  vec3 bounceCol = vec3(.32, .27, .21);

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

    float grain = fb(q / (UNIT * .026));
    float bumpScale = UNIT * .024;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .24 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .88 + .18 * grain + .10 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
    vec3 illum = skyAmb * (.46 + .54 * normal.y) + bounceCol * (.45 + .55 * (1. - normal.y)) * .45 +
                 sunCol * nd * vis;
    color = albedo * illum;

    // Subtle crystalline salt sparkle on dry halite crust ridges
    float dryMask = band(.03, .08, ground) * (1. - band(.02, .25, margin(q)));
    vec3 halfV = normalize(sun - v);
    float crystal = pow(max(dot(normal, halfV), 0.), 42.) * vis * dryMask * .25;
    color += sunCol * crystal;

    // Mirror-calm brine sheet reflecting the Andean sky & snow-capped volcanic mountains
    float projected = footprint / max(.055, abs(v.y));
    float cov = band(.25, 3., projected) * (1. - band(.10, .24, ground));
    float meanBed = mix(ground, pan(q) + .018, cov);
    float wet = 1. - band(.018 - .028 * cov, .082 + .032 * cov, meanBed);
    if (wet > 0.) {
      float rough = mix(.09, .005, wet);
      vec3 wn = normalize(mix(normal, vec3(0, 1, 0), max(cov, band(0., .026, depth))) +
                          (1. - cov) * vec3(rough * (n(q * 2.2) - .5), 0,
                                            rough * (n(q * 1.6 + 4.) - .5)));
      vec3 ref = reflect(v, wn);
      vec3 env = sky(ref, sun);
      float rt = 4.;
      for (int i = 0; i < 40; i++) {
        vec3 a = p + ref * rt;
        float mh = margin(a.xz) * mountains(a.xz);
        if (rt > 20. && a.y < mh) {
          float me = 4.5;
          float mhx = margin(a.xz + vec2(me, 0)) * mountains(a.xz + vec2(me, 0)) -
                      margin(a.xz - vec2(me, 0)) * mountains(a.xz - vec2(me, 0));
          float mhz = margin(a.xz + vec2(0, me)) * mountains(a.xz + vec2(0, me)) -
                      margin(a.xz - vec2(0, me)) * mountains(a.xz - vec2(0, me));
          vec3 mN = normalize(vec3(-mhx, 2. * me, -mhz));
          vec3 mAlb = mountainColor(vec3(a.x, mh, a.z), mN);
          vec3 mCol = mAlb * (skyAmb * (.5 + .5 * mN.y) + sunCol * max(dot(mN, sun), 0.));
          env = mix(mCol, sky(vec3(ref.x, .03, ref.z), sun) * .88, 1. - exp(-rt / HAZE));
          break;
        }
        rt = rt * 1.18 + .8;
        if (rt > FAR)
          break;
      }
      float fres = .04 + .90 * pow(1. - sat(dot(-v, wn)), 4.);
      vec3 brineBed = albedo * .52 * (skyAmb * .6 + sunCol * max(.1, sun.y) * .55);
      color = mix(color,
                  mix(brineBed, env, fres) +
                      sunCol * pow(max(0., dot(ref, sun)), mix(80., 760., wet)) * .65,
                  wet);
    }

    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.64, .62, .64), sky(vec3(v.x, .03, v.z), sun) * .88, .72);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), sat(depth), t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.12);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
