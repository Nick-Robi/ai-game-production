#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-30-pressure-ice
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Arctic pack-ice pressure ridge beside a dark tidal lead under low polar twilight sun:
// translucent turquoise fractured ice blocks, wind-drifted sastrugi snow, brash-ice margin, and sea smoke.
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

const float UNIT = 3.0, FAR = 850.0, SLOPE = 4.9, HAZE = 960.0;
const vec3 EYE = vec3(17.5, 2.35, -14.5);
const vec3 LOOK = vec3(1.0, 1.0, 12.0);
const vec3 CLOSE = vec3(10.4, 1.3, -5.0);
const vec3 CLOOK = vec3(2.0, 0.8, 7.0);
const vec3 REVERSE = vec3(22.0, 4.0, 37.0);
const vec3 RLOOK = vec3(-2.0, 0.8, -2.0);
// Low golden-peach Arctic sun skimming the pack ice and illuminating translucent turquoise ice facets.
const vec3 SUN = vec3(-0.74, 0.22, -0.63);

float line(float z) { return .23 * z + 3.7 * sin(.14 * z) + 6. * sin(.042 * z); }
float lead(vec2 p) {
  float jagged = .42 * (fb3(p * .34) - .5);
  return abs(p.x - line(p.y) - 10.2 - 1.1 * sin(.38 * p.y)) -
         (1.15 + 1.85 * n(vec2(p.y * .082, 3.))) + jagged;
}

float rubble(vec2 p) {
  vec2 a = R * p / 2.4;
  vec2 id = floor(a);
  float k = hash(id);
  vec2 uv = fract(a), d = uv - (.39 + .22 * vec2(k, hash(id + 7.)));
  float az = k * 6.283;
  vec2 axis = vec2(cos(az), sin(az)), v = vec2(dot(axis, d), dot(vec2(-axis.y, axis.x), d));
  float edge = max(abs(v.x) - (.21 + .15 * k),
                   max(abs(v.y) - (.14 + .10 * hash(id + 5.)), v.x * .63 + v.y - .24));
  float top = .36 + .54 * k + v.x * (k - .26) * 2.5;
  float skirt = 1. - band(-.042, .034, edge);
  return max(0., top) * skirt * band(0., .065, min(min(uv.x, uv.y), 1. - max(uv.x, uv.y)));
}

float snow(vec2 p) { return fb(p * vec2(.24, .062)); }

float height(vec2 p) {
  float dx = p.x - line(p.y);
  float ridgeMask = exp(-sq(dx / (2.4 + 5.2 * n(p * .092))));
  float floe = band(-.26, .18, lead(p));
  ridgeMask *= .44 + .56 * band(.18, .70, n(p * .077));
  // Wind-carved sastrugi drifts piling against the lee of the pressure ridge
  float sastrugi = .36 * snow(p) + .14 * sq(band(.38, .75, n(p * vec2(.38, .12))));
  return floe * (.30 + sastrugi +
                 ridgeMask *
                     (.32 + 1.18 * rubble(p) + .72 * rubble(R * p * 1.73 + 3.) + 1.15 * n(p * .28)));
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float aperture = lead(q);
  float ridgeMask = exp(-sq((q.x - line(q.y)) / 5.5));
  // Exposed fractured blue-turquoise multi-year sea-ice blocks + wet dark-cyan lead lip
  float bare = band(.11, .50, 1. - N.y) * ridgeMask + .52 * (1. - band(.08, 1.15, aperture));
  vec3 deepIce = vec3(.08, .32, .44);
  vec3 paleIce = vec3(.42, .72, .80);
  vec3 block = mix(deepIce, paleIce, fb3(q * 1.1));
  vec3 snowCol = mix(vec3(.82, .88, .94), vec3(.94, .96, .99), snow(q));
  return mix(snowCol, block, sat(bare));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Arctic polar golden-rose horizon rising into cold steel-cobalt zenith
  vec3 zenith = vec3(.08, .16, .30);
  vec3 horizon = mix(vec3(.68, .74, .80), vec3(.96, .74, .58), pow(s, 2.2));
  vec3 c = mix(horizon, zenith, pow(sat(y), .45));
  c += vec3(.58, .30, .14) * pow(s, 7.) * (1. - .55 * sat(y));

  // Layered Arctic stratus lit warm peach on undersides
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.48) + vec2(60., 2.);
  float cloud = .64 * fb(q * .64) + .24 * fb(q * 2.6 + 2.) + .12 * n(q * 9.5);
  float vapor = band(.38, .62, cloud) * band(.008, .16, y);
  vec3 cDark = vec3(.34, .42, .52);
  vec3 cWarm = mix(vec3(.82, .84, .88), vec3(1.22, .88, .64), pow(s, 1.5));
  c = mix(c, mix(cDark, cWarm, band(.42, .64, cloud)), vapor * .88);
  c += vec3(.65, .36, .16) * pow(s, 26.) + vec3(3.0, 2.2, 1.4) * band(.9996, .99995, s);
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
                                   : uLight == 2 ? vec3(.82, .16, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 46.0;
  float rise = v.y - grade * v.z;
  float above = eye.y - grade * eye.z - ceiling;
  if (above > 0.)
    t = rise < 0. ? above / -rise : FAR + 1.;
  for (int i = 0; i < 4400; i++) {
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

  vec3 sunCol = uLight == 1 ? vec3(1.45, 1.44, 1.40) : vec3(1.98, 1.38, .92);
  vec3 skyAmb = vec3(.18, .28, .44);
  vec3 bounceCol = vec3(.14, .22, .30);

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

    float grain = fb(q / (UNIT * .027));
    float bumpScale = UNIT * .025;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .22 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .89 + .18 * grain + .09 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
    vec3 illum = skyAmb * (.44 + .56 * normal.y) + bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    // Translucent turquoise glacial ice internal glow & crisp specular on exposed pressure-ridge blocks
    float iceMask = band(.20, .55, albedo.b - albedo.r);
    float backLit = pow(sat(dot(v, sun) * .6 + .4), 2.2);
    color += vec3(.06, .34, .46) * iceMask * (.25 + .75 * backLit) * (.35 + .65 * vis);
    vec3 halfV = normalize(sun - v);
    float spec = pow(max(dot(normal, halfV), 0.), mix(28., 90., iceMask)) * vis * (.22 + .55 * iceMask);
    color += sunCol * spec;

    // Dark polar lead water with subtle ripples, grease-ice/brash margin, and sky reflection
    float lDist = lead(q);
    float sea = 1. - band(-.28, -.16, lDist);
    if (sea > 0.) {
      vec2 rip = vec2(fb3(q * vec2(1.4, 2.2)) - .5, fb3(q * vec2(2.1, 1.3) + 7.) - .5);
      vec3 wn = normalize(vec3(.028 * rip.x, 1., .028 * rip.y));
      vec3 refl = sky(reflect(v, wn), sun);
      float fres = .04 + .72 * pow(1. - sat(dot(-v, wn)), 4.5);
      float brash = band(-.42, -.18, lDist) * band(.42, .72, fb(q * 2.8));
      vec3 water = mix(vec3(.009, .024, .038), refl, fres);
      water = mix(water, vec3(.48, .58, .66) * (skyAmb + sunCol * .45 * vis), brash * .72);
      color = mix(color, water, sea);
    }

    // Subtle Arctic frost mist / sea-smoke horizon blend
    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.58, .66, .74), sky(vec3(v.x, .025, v.z), sun) * .90, .65);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 4400. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.04);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
