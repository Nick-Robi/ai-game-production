#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-05-basalt-headland
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Marine undercutting of a columnar basalt headland, sea stack & reef in North Atlantic swell.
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

// Semi-regular polygonal basalt cooling columns (5-6 sided Voronoi lattice with subtle jitter).
vec3 basaltCols(vec2 p) {
  // Skew slightly toward hexagonal packing so columns look genuinely volcanic
  vec2 b = floor(p);
  float a = 8., c = 9., k = 0.;
  for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
      vec2 id = b + vec2(i, j);
      float h = hash(id);
      vec2 hexOff = vec2(mod(id.y, 2.) * .45 - .22, 0.);
      vec2 v = id + .30 + .40 * vec2(h, hash(id + 37.)) + hexOff - p;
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

const float UNIT = 9., FAR = 540., SLOPE = 5.0, HAZE = 760., WAVE = 0.85, WDEPTH = 1.05;
const vec3 WATERC = vec3(.014, .068, .082);
const vec3 EYE = vec3(-22, 6, -22);
const vec3 LOOK = vec3(4, 2.2, 25);
const vec3 CLOSE = vec3(-5, 2, -5);
const vec3 CLOOK = vec3(4, 3, 14);
const vec3 REVERSE = vec3(14, 5, 71);
const vec3 RLOOK = vec3(-4, 1, -6);
const vec3 SUN = vec3(-.82, .38, -.42);

float coast(vec2 p) {
  float head = p.x + 9. * sin(p.y * .026 + .73) + 6. * sin(.15 * p.y) + 8. * sin(.058 * p.y + .8) +
               7.5 * fb(p * .12) - 3.;
  float stack = 4.2 - length((p - vec2(-12, 13)) * vec2(.85, 1.15));
  float reef = 1.6 - length((p - vec2(-16, 20)) * vec2(.65, 1.2));
  return max(head, max(stack, reef));
}

float height(vec2 p) {
  float d = coast(p);
  vec3 col = basaltCols(p / 1.18);
  // Quantized stepped basalt column tiers rising from wave-cut bench to cliff crown
  float rawH = -2.3 + band(-7., -2., d) * 1.8 + band(-2., 1.8, d) * 2.2 + band(2., 8., d) * 6.6 +
               band(10., 21., d) * 3.6;
  // Each column snaps slightly toward discrete cross-joint heights for crisp Causeway steps
  float stepH = floor(rawH * 1.35 + col.z * 1.6) / 1.35;
  float colH = mix(rawH, stepH, band(-1.5, 10., d) * .48);
  float joints = band(.0, .09, col.y);
  // Chunky flat-topped basalt talus slabs at the wave-cut foot (no sharp cones)
  vec3 tc = cells(p / 1.45);
  float talusMask = band(-3.5, -.8, d) * (1. - band(.8, 3.8, d));
  float talus = talusMask * .42 * band(.04, .22, tc.y) * (.45 + .55 * tc.z);
  float turf = 2.2 * band(5.5, 16., d) * fb(p * .12);
  return colH + col.z * .65 - .28 * (1. - joints) + talus + .22 * ridge(p * 1.4) + turf;
}

float water(vec2 p) {
  float swell = .055 * sin(.78 * p.x + .36 * p.y - uTime * 1.2) +
                .028 * sin(1.45 * p.x - .62 * p.y - uTime * 1.8);
  return swell;
}

vec3 material(vec3 p, vec3 N, float px) {
  float damp = band(.15, 2.8, p.y + .65 * fb(p.xz));
  float fleck = fb(p.xz * 3.2 + p.y * .9);
  // Rich dark charcoal-slate volcanic basalt with iron-brown weathering on exposed joints
  vec3 basalt = mix(vec3(.028, .034, .042), vec3(.14, .135, .128), fleck);
  float seam = basaltCols(p.xz / 1.18).y;
  basalt *= .68 + .32 * band(.01, .11, seam + px * .25);
  // Rust-orange mineral lichen in spray zone + lush Atlantic emerald turf on headland cap
  float lichen = band(2.8, 6.5, p.y) * (1. - band(8.5, 11.5, p.y)) * band(.52, .80, fb(p.xz * .75));
  basalt = mix(basalt, vec3(.24, .19, .08), lichen * .42 * band(.45, .85, N.y));
  vec3 turf = mix(vec3(.055, .115, .032), vec3(.145, .195, .052), fleck);
  basalt = mix(basalt, turf, band(7.5, 10.8, p.y) * band(.76, .95, N.y));
  return basalt * mix(.42, 1., damp);
}

vec3 shore(vec3 c, vec2 q, float d, float phase, float vis) {
  float wash = (1. - band(.08, 2.4, d)) * (.55 + .45 * sin(phase + 3.2 * fb(q * .8)));
  float lace = band(.38, .66, fb(q * 2.4) + wash * .28);
  vec3 foam = vec3(.84, .89, .92) * (.45 + .55 * vis);
  return mix(c, foam, sat(wash * lace * 1.15));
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
  // Dramatic North Atlantic coastal sky with silver-lined marine clouds
  vec3 zenith = vec3(.08, .20, .42);
  vec3 horizon = mix(vec3(.64, .74, .80), vec3(.86, .80, .72), pow(s, 3.));
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.42, .30, .16) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.70, 1.40) + vec2(20., 9.);
  float cloud = .66 * fb(q * .78) + .24 * fb(q * 2.9) + .10 * n(q * 10.);
  float vapor = band(.42, .68, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.38, .46, .54), vec3(.62, .62, .64), pow(s, 3.));
  vec3 cLit = vec3(1.18, 1.10, .96);
  c = mix(c, mix(cDark, cLit, band(.45, .68, cloud) * (.55 + .45 * pow(s, 2.))), vapor * .90);
  c += vec3(.58, .42, .20) * pow(s, 28.) + vec3(2.8, 2.3, 1.7) * band(.99965, .99995, s);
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
    eye.y += max(height(eye.xz), water(eye.xz));
    look.y += max(height(look.xz), water(look.xz));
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
  float grade = 0., ceiling = 22.;
  float rise = v.y - grade * v.z;
  float above = eye.y - grade * eye.z - ceiling;
  if (above > 0.)
    t = rise < 0. ? above / -rise : FAR + 1.;
  for (int i = 0; i < 2400; i++) {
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
                 max(UNIT * .0015, t * (i < (uReference ? 920 : 460) ? .0015 : .0075)),
             min(gap / (.18 + max(0., -v.y) + (uReference ? SLOPE * 1.85 : SLOPE) * length(v.xz)),
                 FAR * .012));
    if (!uReference && i == 1799)
      break;
  }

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
    albedo *= .87 + .20 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));
    albedo *= 1. + .75 * (1. - band(1., 3.7, p.y)) * clasts(q, .28, footprint);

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
    vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.42) : vec3(2.25, 1.72, 1.18);
    vec3 skyAmb = vec3(.22, .34, .48);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    // Wet specular sheen on sea-sprayed lower basalt columns
    float wetBand = 1. - band(.1, 2.9, ground + .6 * fb(q));
    vec3 halfV = normalize(sun - v);
    color += sunCol * pow(max(dot(normal, halfV), 0.), 42.) * wetBand * vis * .55;

    if (depth > 0.) {
      vec2 w = q / WAVE;
      float phase = 1.7 * w.x + .47 * w.y + 2.7 * n(w * .16) + .42 * sin(w.y * .35) - uTime;
      float amp = 1. - band(.10, .75, footprint / WAVE);
      vec3 wn = normalize(vec3((.045 * cos(phase) + .042 * (fb(w * 1.9) - .5)) * amp, 1.,
                               (.036 * cos(phase) + .035 * (fb(w * 2.4 + 5.) - .5)) * amp));
      vec3 refl = reflect(v, wn);
      vec3 reflected = sky(refl, sun);
      float fres = .03 + .92 * pow(1. - sat(dot(-v, wn)), 5.);
      // Subsurface turquoise-emerald wave scatter + Beer-Lambert depth absorption
      vec3 sssWater = vec3(.04, .22, .20) * pow(sat(dot(v, sun)), 3.) * (.4 + .6 * vis);
      vec3 body = mix(albedo * illum * .45, WATERC + sssWater, 1. - exp(-depth / WDEPTH));
      color = mix(body, reflected * (.65 + .35 * vis), fres) +
              sunCol * pow(max(dot(refl, sun), 0.), 320.) * vis * 1.4;
      color = shore(color, q, depth, phase, vis);
      color = mix(albedo * illum * .68, color, band(0., WDEPTH * .10, depth));
    }

    // Coastal sea-spray mist & marine haze
    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.56, .66, .74), sky(vec3(v.x, .035, v.z), sun) * .88, .55);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 900.), sat(depth / WDEPTH), t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.14);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
