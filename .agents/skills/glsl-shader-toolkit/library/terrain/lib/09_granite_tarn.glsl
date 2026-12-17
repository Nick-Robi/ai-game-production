#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-09-granite-tarn
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// High Sierra glacially scoured granite tarn: pale exfoliating slabs, snow crevices, mirror reflection.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform int uView, uLight, uDebug;
uniform float uTime;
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

const float UNIT = 24., FAR = 1300., SLOPE = 5.5, HAZE = 2100., WAVE = 0.95, WDEPTH = 0.69;
const vec3 WATERC = vec3(.018, .085, .115);
const vec3 EYE = vec3(-20, 4, -16);
const vec3 LOOK = vec3(2, 2, 47);
const vec3 CLOSE = vec3(-13, 1.7, -9);
const vec3 CLOOK = vec3(-4, 1, 1);
const vec3 REVERSE = vec3(20, 5, 73);
const vec3 RLOOK = vec3(-8, 1, -15);
const vec3 SUN = vec3(-.82, .38, -.42);

vec2 grainAxis(vec2 p) { return R * p; }

float height(vec2 p) {
  vec2 a = grainAxis(p);
  float basin = length((p - vec2(2, 25)) / vec2(19, 36));
  float knoll = fb(a * vec2(.041, .083));
  float relief = 2. + 11. * knoll + 3.8 * sin(.087 * a.x + .045 * a.y);
  float gouge = band(.56, 1.48, basin);
  // Dramatic High Sierra cirque headwall behind the tarn
  float farR = band(68., 175., length(p - vec2(0, 25))) * (22. + 54. * ridge(p * .014));
  float joint = abs(fract(a.x / 9. + .07 * sin(.24 * a.y) + .12 * n(a * .14)) - .5);
  float slab = relief * gouge + farR;
  float lamina = fract(slab / 3.6 + a.y * .012);
  float skin = .43 * band(.10, .43, lamina) * (1. - band(.64, .95, lamina));
  return -1.8 + slab + skin + .36 * fb(p * .44) - .62 * exp(-joint * 32.) * gouge;
}
float water(vec2 p) { return 0.; }

vec3 material(vec3 p, vec3 N, float px) {
  vec2 a = grainAxis(p.xz);
  float seam = abs(fract(a.x / 9. + .07 * sin(.24 * a.y) + .12 * n(a * .14)) - .5);
  float grit = fb(a * 2.6);
  float mica = n(a * 18.);
  float stripe = fb(a * vec2(.52, .093));
  // Pale silver-warm Sierra granodiorite with darker glacial-polish streaks
  vec3 rock = mix(vec3(.20, .20, .21), vec3(.60, .57, .52), stripe + .16 * (grit - .5));
  rock *= 1. + (mica - .5) * .30 * (1. - band(.014, .08, px));
  // Alpine heather/moss in damp joint crevices
  float moss = (1. - band(.012, .097, seam)) * band(.68, .98, N.y) +
               band(.52, .72, fb(a * .22)) * band(.82, .99, N.y) * .6;
  vec3 col = mix(rock, vec3(.12, .14, .062), sat(moss));
  // Sheltered late-summer alpine snow patches on high cirque benches
  float snow = band(22., 48., p.y + 8. * (fb(p.xz * .04) - .5)) * band(.54, .82, N.y);
  col = mix(col, vec3(.86, .91, .97), snow * .92);
  return col * (.56 + .44 * band(.06, 1.15, p.y));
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
  // Crisp high-altitude cobalt Sierra sky
  vec3 zenith = vec3(.05, .17, .46);
  vec3 horizon = mix(vec3(.64, .76, .88), vec3(.95, .82, .66), pow(s, 3.));
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.45, .30, .15) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.40) + vec2(36., 9.);
  float cloud = .66 * fb(q * .74) + .24 * fb(q * 3.1) + .10 * n(q * 11.);
  float vapor = band(.50, .72, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.44, .52, .64), vec3(.72, .70, .68), pow(s, 3.));
  vec3 cLit = vec3(1.26, 1.18, 1.02);
  c = mix(c, mix(cDark, cLit, band(.50, .70, cloud) * (.55 + .45 * pow(s, 2.))), vapor * .88);
  c += vec3(.60, .42, .20) * pow(s, 28.) + vec3(3.0, 2.4, 1.7) * band(.99965, .99995, s);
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
  float grade = 0., ceiling = 102.;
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
    if (!uReference && i == 899)
      break;
  }

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.38) : vec3(2.25, 1.66, 1.12);
  vec3 skyAmb = vec3(.20, .32, .50);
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
        fade * .24 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *=
        .88 + .19 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));
    albedo *= 1. + .85 * (1. - band(.4, 2.2, p.y)) * clasts(q, .19, footprint);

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
    vec3 illum = skyAmb * (.45 + .55 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;
    // Wet shore & glacially polished granite mica sheen
    float wet = 1. - band(.06, 1.1, ground);
    vec3 hv = normalize(sun - v);
    color += sunCol * pow(max(dot(normal, hv), 0.), 42.) * (.08 + .42 * wet) * vis;

    if (depth > 0.) {
      vec2 w = q / WAVE;
      float phase = w.x + 1.7 * w.y + 4. * n(w * .12) - uTime;
      float amp = .07 * (1. - band(.12, .75, footprint / WAVE));
      vec3 wn = normalize(vec3(.028 * cos(phase) + .028 * (n(w * 2.) - .5), 1.,
                               .038 * cos(phase) + .022 * sin(w.y * 3.1 + uTime)) *
                          vec3(amp, 1., amp));
      vec3 refl = reflect(v, wn);
      vec3 reflected = sky(refl, sun);
      float rt = .55;
      for (int ri = 0; ri < 105; ri++) {
        vec3 rp = p + refl * rt;
        float h = height(rp.xz);
        if (rp.y < h) {
          vec2 e2 = vec2(.28, 0.);
          vec3 rn = normalize(vec3(h - height(rp.xz + e2), .28, h - height(rp.xz + e2.yx)));
          reflected = material(vec3(rp.x, h, rp.z), rn, footprint * 2.) *
                      (skyAmb * (.45 + .55 * rn.y) + sunCol * max(0., dot(rn, sun)));
          break;
        }
        rt += clamp((rp.y - h) * .36, .26, 10.);
        if (rt > 360.)
          break;
      }
      float fres = .04 + .92 * pow(1. - sat(dot(-v, wn)), 5.);
      color = mix(mix(color * .52, WATERC * (skyAmb + sunCol * .35), 1. - exp(-depth / WDEPTH)),
                  reflected * (.72 + .28 * vis), fres) +
              sunCol * pow(max(dot(refl, sun), 0.), 900.) * vis * 1.3;
      color = mix(albedo * illum * .70, color, band(0., WDEPTH * .10, depth));
    }
    float haze = 1. - exp(-t / HAZE);
    color = mix(color, sky(vec3(v.x, .035, v.z), sun) * .88, haze);
    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 900.), sat(depth / WDEPTH), t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);
  if (uDebug == 0)
    color = aces(color * 1.04);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
