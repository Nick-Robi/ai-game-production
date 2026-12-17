#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-12-folded-hogbacks
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Differential stripping of tilted sandstone ribs along a plunging anticline fold.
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

const float UNIT = 22.0, FAR = 1900.0, SLOPE = 3.8, HAZE = 2400.0;
const vec3 EYE = vec3(-112.0, 84.1651230, -155.0);
const vec3 LOOK = vec3(6.0, 24.1359348, 27.0);
const vec3 CLOSE = vec3(-53.0, 19.6286488, -65.0);
const vec3 CLOOK = vec3(-21.0, 24.2156773, 6.0);
const vec3 REVERSE = vec3(86.0, 79.9917450, 124.0);
const vec3 RLOOK = vec3(-38.0, 18.4922180, 0.0);
// Raking late-afternoon sun sculpting the sandstone scarp faces and casting dramatic ridge shadows.
const vec3 SUN = vec3(-0.74, 0.34, -0.58);

float strike(vec2 p) {
  return p.x - .29 * p.y + 26. * sin(.011 * p.y + .5) + .0016 * sq(clamp(p.y, -145., 145.)) +
         5. * sin(.024 * p.y);
}

// Long dip slope on one side of each marker bed; crisp stepped sandstone scarp on the other.
float rib(float s, float crest, float w, float h) {
  float d = s - crest;
  return h * (d < 0. ? pow(sat(1. + d / w), 1.18) : 1. - band(0., w * .24, d));
}
float relief(vec2 p) {
  float s = strike(p);
  float r = max(max(rib(s, -107., 45., 28.), rib(s, -57., 38., 23.)),
                max(rib(s, -11., 41., 35.), rib(s, 49., 52., 43.)));
  return max(r, max(rib(s, 112., 49., 29.), rib(s, 154., 30., 16.)));
}

float height(vec2 p) {
  float r = relief(p);
  float s = strike(p);
  float notch = abs(p.y - 54. - .54 * p.x - 7. * sin(.052 * p.x));
  float cut = abs(p.y - .31 * p.x - 17. * sin(.031 * p.x) + 39.);
  float strength = (.66 + .34 * band(2., 12., cut)) * (.64 + .62 * n(p * .012)) *
                   (.40 + .60 * band(2., 19., notch));
  float joint = abs(fract((p.y + .28 * p.x) / 7.8 + .26 * n(p * .14)) - .5);
  // Subtle dip-slope rills running perpendicular to strike
  float rill = ridge(vec2(s * .04, p.y * .16 + 1.5 * n(p * .04))) * band(2., 16., r);
  // Sedimentary bedding ledges on resistant ribs
  float ledge = .85 * sin((r * strength - .38 * s) * .55) * band(6., 22., r);

  float farR = band(200., 475., length(p)) * (112. * sq(fb(p * .005)) + 16. * ridge(p * .022));
  vec2 tile = vec2(s * .62 + .14 * p.y, p.y * .48) + .23 * sin(p.yx * .27);
  vec2 id = floor(tile);
  float chip = hash(id);
  vec2 uv = abs(fract(tile) - (.46 + .08 * vec2(chip, hash(id + 8.))));
  float plate = max(0., min(.65 + .3 * uv.x, 1. - max(uv.x * 2.6, uv.y * 2.25)));
  float talus = band(.4, 5., r) * (1. - band(12., 24., r)) * band(.34, .72, n(p * .088));

  return .85 * talus * plate * band(.42, .83, chip) + r * strength + 3.8 * fb(p * .046) + ledge +
         band(2., 18., r) * (2.2 * ridge(p * .17) + 1.1 * rill - 1.55 * exp(-joint * 14.)) + farR;
}

vec3 material(vec3 p, vec3 N, float px) {
  float s = strike(p.xz);
  float bedding = (p.y - .54 * s) * .42 + 1.4 * fb(p.xz * .04);
  float cap = band(8., 22., relief(p.xz));
  float joint = fb(vec2(s * .16, p.z * .085));
  float bedVar = n(vec2(bedding, 1.3));
  float bedFine = n(vec2(bedding * 3.4, p.z * .02));

  // Navajo/Wingate-inspired dipping sandstone: warm terracotta, ochre, buff cream, desert varnish
  vec3 redSand = vec3(.36, .155, .088);
  vec3 buffSand = vec3(.55, .41, .24);
  vec3 creamBed = vec3(.64, .54, .38);
  vec3 stone = mix(redSand, buffSand, band(.25, .75, bedVar));
  stone = mix(stone, creamBed, band(.68, .88, bedFine) * .55);
  stone *= .78 + .38 * joint;

  // High-desert sagebrush & pinyon-juniper scrub in the strike valleys and sheltered dip slopes
  float vegNoise = fb(p.xz * .38);
  float juniper = band(.56, .78, fb(p.xz * .65 + 7.)) * band(.76, .94, N.y);
  vec3 sage = mix(vec3(.13, .145, .078), vec3(.28, .25, .135), vegNoise);
  vec3 pine = vec3(.048, .082, .036);
  vec3 scrub = mix(sage, pine, juniper * .72);

  // Talus apron dusty ochre transition
  float steep = band(.06, .30, 1. - N.y);
  return mix(scrub, stone, sat(cap * .78 + steep));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.07, .22, .50);
  vec3 horizon = vec3(.70, .74, .76);
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.48, .28, .12) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.42) + vec2(36., 12.);
  float cloud = .65 * fb(q * .78) + .25 * fb(q * 3.0) + .10 * n(q * 11.);
  float vapor = band(.46, .70, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.52, .58, .68), vec3(.76, .64, .52), pow(s, 2.5));
  vec3 cLit = vec3(1.18, 1.06, .88);
  c = mix(c, mix(cDark, cLit, band(.46, .68, cloud) * (.55 + .45 * s)), vapor * .90);
  c += vec3(.62, .40, .18) * pow(s, 28.) + vec3(3.0, 2.4, 1.6) * band(.9997, .99996, s);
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
                                   : uLight == 2 ? vec3(.82, .18, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 178.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.62, 1.56, 1.44) : vec3(2.30, 1.58, .98);
  vec3 skyAmb = vec3(.22, .35, .54);
  vec3 bounceCol = vec3(.28, .17, .09);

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
        fade * .26 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .86 + .24 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
    vec3 illum = skyAmb * (.44 + .56 * normal.y) + bounceCol * (.45 + .55 * (1. - normal.y)) * .65 +
                 sunCol * nd * vis;
    color = albedo * illum;

    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.56, .60, .66), sky(vec3(v.x, .03, v.z), sun) * .86, .65);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.16);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
