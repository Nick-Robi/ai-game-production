#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-17-sinter-steps
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Geothermal travertine sinter terraces with turquoise pools, mineral runoff mats, and steam.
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
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x),
             f.y);
}
const mat2 R = mat2(.8, .6, -.6, .8);
float fb(vec2 p) {
  return .54 * n(p) + .27 * n(R * p * 2.03 + 17.) + .13 * n(p * 4.19 - 8.) + .06 * n(R * p * 8.37);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

const float UNIT = 4.0, FAR = 185.0, SLOPE = 3.8, HAZE = 320.0;
const vec3 EYE = vec3(-7.0, 2.9720001, -12.0);
const vec3 LOOK = vec3(1.0, 0.8620000, 3.0);
const vec3 CLOSE = vec3(-2.6, 0.1220000, -3.4);
const vec3 CLOOK = vec3(1.0, 0.7620000, 2.4);
const vec3 REVERSE = vec3(8.0, 5.6219997, 18.0);
const vec3 RLOOK = vec3(0.0, -1.3484486, -10.0);
// Crisp high-altitude mountain morning sun raking across the fluted travertine dams
const vec3 SUN = vec3(-0.70, 0.48, -0.53);

float station(vec2 p) {
  return p.y / 5.2 + .29 * sin(p.y * .25) + .13 * sin(.41 * p.y) +
         .49 * sin(.33 * p.x + .19 * p.y) + .26 * sin(.71 * p.x - .15 * p.y) +
         .44 * (fb(p * .24) - .5);
}
float corridor(vec2 p) { return abs(p.x - 2.8 * sin(.13 * p.y)) - (7.9 + 2.7 * sin(.17 * p.y)); }
float spill(vec2 p, float id) {
  float outlet = 2.8 * sin(.13 * p.y) + 4.8 * sin(1.78 * id + .8);
  return exp(-sq((p.x - outlet) / 1.15));
}
float stage(float k) { return .53 * k + .19 * sin(1.91 * k) + .085 * sin(.72 * k); }

float height(vec2 p) {
  float s = station(p), k = floor(s), f = fract(s);
  float foot = stage(k) - .24 + (stage(k + 1.) - stage(k)) * band(.74, .995, f);
  float notch = spill(p, floor(s + .5));
  float lip = (.31 + .12 * n(p * .57) - .18 * notch) *
              exp(-sq(min(f, 1. - f) / (.074 + .044 * n(p * .37))));
  // Fine vertical stalactitic travertine fluting on rim faces
  float scallop = .052 * ridge(p * vec2(3.4, 1.25));
  float bank = band(-1., 3.9, corridor(p));
  float pool = foot + lip + scallop + .042 * fb(p * 1.1);
  float nativeHill =
      p.y * .102 + 2.4 + 2. * fb(p * .23) + band(14., 57., corridor(p)) * 5. * fb(p * .081);
  float outside = max(bank, band(47., 68., abs(p.y)));
  return mix(pool, nativeHill, outside);
}
float water(vec2 p) {
  float s = station(p), k = floor(s), f = fract(s);
  float gate = spill(p, k + 1.), u = band(.76, 1., f);
  return mix(stage(k), stage(k + 1.), u) + .032 - .26 * (1. - gate) * sin(3.14159 * u);
}

vec3 material(vec3 p, vec3 N, float px) {
  float s = station(p.xz), edge = abs(fract(s + .5) - .5);
  float wet = band(.12, .34, edge);
  float runoff = spill(p.xz, floor(s + .5));
  float fluting = ridge(p.xz * vec2(3.4, 1.25));
  // Chalky ivory-cream travertine sinter on dry lips
  vec3 ivory = mix(vec3(.64, .58, .48), vec3(.90, .87, .79), fluting);
  // Warm golden-ochre to rust-orange thermophilic cyanobacteria mats on wet runoff faces
  float matMask = wet * band(.28, .66, fb(p.xz * .78)) + runoff * (.28 + .52 * fluting);
  vec3 thermoRust = mix(vec3(.42, .16, .042), vec3(.72, .38, .10), fluting);
  vec3 thermoGold = mix(vec3(.58, .40, .14), vec3(.78, .62, .24), fb(p.xz * 2.1));
  vec3 bioMat = mix(thermoGold, thermoRust, band(.35, .75, runoff + .35 * fb(p.xz * 1.4)));
  vec3 mineral = mix(ivory, bioMat, sat(matMask * .92));
  // Volcanic rhyolite & dry sage hillside flanking the terrace corridor
  vec3 hillRock = vec3(.20, .16, .12) * (.65 + .65 * fb(p.xz * .65));
  vec3 hillScrub = vec3(.16, .18, .09) * (.75 + .5 * fb(p.xz * 1.4));
  vec3 hill = mix(hillRock, hillScrub, band(.38, .72, fb(p.xz * .45 + 3.)) * band(.55, .90, N.y));
  return mix(mineral * .90, hill, band(.4, 3.8, corridor(p.xz)));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.09, .26, .56);
  vec3 horizon = vec3(.74, .82, .88);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.40, .28, .14) * pow(s, 7.) * (1. - .5 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.70, 1.38) + vec2(51., 17.);
  float cloud = .68 * fb(q * .78) + .22 * fb(q * 3.1) + .10 * n(q * 11.);
  float vapor = band(.46, .70, cloud) * band(.01, .16, y);
  vec3 cCol = mix(vec3(.64, .70, .78), vec3(1.12, 1.06, .96), band(.46, .68, cloud));
  c = mix(c, cCol, vapor * .86);
  return c + vec3(.48, .34, .16) * pow(s, 26.) + vec3(2.8, 2.3, 1.65) * band(.9996, .99995, s);
}

// Rising geothermal vapor wisps over active terraced springs.
vec3 geothermalSteam(vec3 eye, vec3 v, float maxT, vec3 sun) {
  float endT = min(maxT, 48.);
  if (endT < 2.5)
    return vec3(0);
  float hg = .35 + 1.25 * pow(max(dot(v, sun), 0.), 4.);
  vec3 steamCol = vec3(.78, .84, .88) * .35 + vec3(1.15, 1.02, .85) * .32 * hg;
  vec3 acc = vec3(0);
  float trans = 1.;
  const int N = 7;
  float dt = (endT - 2.0) / float(N);
  for (int i = 0; i < N; i++) {
    float s = 2.0 + (float(i) + .5) * dt;
    vec3 p = eye + v * s;
    float inCorr = 1. - band(-1., 4., corridor(p.xz));
    if (inCorr > .01) {
      float gApprox = p.z * .102;
      float above = p.y - gApprox;
      if (above > -.6 && above < 5.5) {
        float wisp = fb(p.xz * .36 + vec2(.15 * uTime, -p.y * .45));
        float dens = inCorr * band(.48, .80, wisp) * exp(-max(0., above) * .65) *
                     band(3., 12., s) * .042;
        float ext = exp(-dens * dt);
        acc += trans * steamCol * (1. - ext);
        trans *= ext;
      }
    }
  }
  return acc;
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
  vec3 sun = normalize(uLight == 1 ? vec3(.32, .94, -.34) : uLight == 2 ? vec3(.82, .18, .42) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.10192307692307692, ceiling = 32.0;
  float rise = v.y - grade * v.z;
  float above = eye.y - grade * eye.z - ceiling;
  if (above > 0.)
    t = rise < 0. ? above / -rise : FAR + 1.;
  for (int i = 0; i < 3800; i++) {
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

  vec3 sunCol = uLight == 1 ? vec3(1.50, 1.46, 1.38) : vec3(2.10, 1.72, 1.24);
  vec3 skyAmb = vec3(.26, .38, .54);
  vec3 bounceCol = vec3(.36, .30, .20);

  vec3 color = sky(v, sun);
  float hitT = FAR;
  if (hit) {
    for (int i = 0; i < 7; i++) {
      float m = (t + lo) * .5;
      vec3 p = eye + m * v;
      if (p.y > max(height(p.xz), water(p.xz)))
        lo = m;
      else
        t = m;
    }
    hitT = t;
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
    albedo *= .88 + .19 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
    vec3 illum = skyAmb * (.48 + .52 * normal.y) + bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    // Wet mineral film sheen on active travertine spill faces
    float s = station(q);
    float run = spill(q, floor(s + .5));
    float wetRim = band(-.06, .02, level - ground) * (1. - band(.4, 3.5, corridor(q)));
    vec3 halfV = normalize(sun - v);
    color += sunCol * pow(max(dot(normal, halfV), 0.), 48.) * sat(wetRim + run * .6) * vis * .42;

    if (depth > 0.) {
      float detail = 1. - band(.05, .4, footprint);
      vec3 wn = normalize(
          vec3(.012 * sin(q.x * 4.2 + q.y * 3.1 - uTime), 1., .018 * run * sin(q.y * 6.5 - uTime)) *
          vec3(detail, 1, detail));
      float path = depth / max(.65, -refract(v, wn, 1. / 1.333).y);
      // Silica-rich milky-turquoise geothermal absorption & scatter
      vec3 trans = exp(-path * vec3(1.85, .62, .48));
      vec3 milkyScatter = vec3(.075, .44, .46) * (skyAmb * 1.1 + sunCol * (.32 + .68 * vis) * .45);
      // Subtle sun-caustic shimmer on shallow sinter floor
      float caust = (.75 + .45 * ridge(q * 3.2 + vec2(.15 * uTime, -.1 * uTime))) * vis;
      vec3 pool = albedo * illum * mix(1., caust, .32 * detail) * trans + milkyScatter * (1. - trans);
      vec3 reflDir = reflect(v, wn);
      float fres = .028 + .88 * pow(1. - sat(dot(-v, wn)), 5.);
      float glint = pow(max(dot(reflDir, sun), 0.), 180.) * vis * 1.8;
      color = mix(pool, sky(reflDir, sun), fres) + sunCol * glint * .32;
      color = mix(albedo * illum * .80, color, band(0., .045, depth));
    }

    float haze = 1. - exp(-t / HAZE);
    color = mix(color, sky(vec3(v.x, .03, v.z), sun) * .88, haze);
    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 3800. : 1500.), sat(depth), t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0) {
    color += geothermalSteam(eye, v, hitT, sun);
    color = aces(color * 1.04);
  }
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
