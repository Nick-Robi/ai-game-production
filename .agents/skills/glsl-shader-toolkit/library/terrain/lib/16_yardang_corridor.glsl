#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-16-yardang-corridor
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Wind-sculpted yardang corridors in lacustrine claystone with rippled sand lanes.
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
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x),
             f.y);
}
const mat2 R = mat2(.8, .6, -.6, .8);
float fb(vec2 p) {
  return .54 * n(p) + .27 * n(R * p * 2.03 + 17.) + .13 * n(p * 4.19 - 8.) + .06 * n(R * p * 8.37);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

const float UNIT = 14.0, FAR = 1100.0, SLOPE = 4.8, HAZE = 1050.0;
const vec3 EYE = vec3(43.0, 13.4878054, 57.0);
const vec3 LOOK = vec3(-8.0, 1.2001320, 1.0);
const vec3 CLOSE = vec3(19.0, 3.6028333, 27.0);
const vec3 CLOOK = vec3(-4.0, 1.4553230, 5.0);
const vec3 REVERSE = vec3(-26.0, 15.6944380, 30.0);
const vec3 RLOOK = vec3(12.0, 1.6810089, 5.0);
// Warm late-afternoon cross-sun raking across the yardang corridors
const vec3 SUN = vec3(-0.74, 0.34, -0.58);

// In wind coordinates +Y is downwind. Each residual occupies one irregular row segment.
float fin(vec2 p) {
  vec2 a = R * p;
  a.x += 3.9 * sin(.072 * a.x) + 1.7 * sin(a.y * .053) + 2.8 * sin(a.y * .019) +
         2.7 * (n(a * .034) - .5);
  float row = floor(a.x / 14.);
  float period = 39. + 29. * hash(vec2(row, 19));
  float along = a.y + hash(vec2(row, 6)) * 67.;
  vec2 id = vec2(row, floor(along / period));
  float seed = hash(id);
  float t = sat((fract(along / period) - .05 - .11 * seed) / (.64 + .18 * hash(id - 59.)));
  // Blunt steep windward prow + aerodynamic tapering lee tail
  float nose = band(0., .08 + .14 * seed, t);
  float taper = (1. - band(.46 + .34 * seed, 1., t)) * mix(1., 1. - .55 * t, seed);
  float halfW = (2.7 + 2.5 * seed) * (.15 + .85 * taper) * (.84 + .16 * sin(7. * t + seed * 4.));
  float lateral = abs(mod(a.x, 14.) - (5.8 + 2.6 * hash(id + 41.)) - .83 * sin(t * 4.));
  float crosscut = 1. - band(.06, 1., lateral / halfW);
  float eroded = band(.26, .78, hash(id + 14.) * .55 + .45 * n(p * .028));
  return (2.8 + 10.2 * seed) * nose * taper * crosscut * eroded;
}

float height(vec2 p) {
  float h = fin(p);
  vec2 a = R * p;
  float flute = ridge(a * vec2(.95, .095));
  // Subtle horizontal resistant lacustrine strata ledges stepped into yardang flanks
  float ledge = .28 * sin(h * 1.45 + .5 * fb(p * .08)) * band(.8, 4.5, h);
  // Wind-rippled sand drifts banking against corridor floors
  float drift = .22 * n(a * vec2(.18, .055)) * (1. - band(.2, 2.5, h));
  float farR = band(170., 440., length(p)) * 28. * fb(p * .014);
  return h + ledge + band(.4, 3.2, h) * (1.15 * flute + .30 * ridge(a * .83)) + drift + farR +
         1.1 * fb(p * .071);
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 a = R * p.xz;
  float h = fin(p.xz);
  // Horizontal lacustrine claystone & siltstone strata bands
  float strata = p.y * .78 + 1.15 * fb(p.xz * .038);
  float s1 = .5 + .5 * sin(strata * 3.1 + .6 * sin(strata * 7.3));
  float s2 = fb(vec2(strata * 1.4, a.y * .045));
  float grooves = ridge(a * vec2(.95, .095));
  vec3 paleClay = vec3(.68, .54, .37);
  vec3 ochre = vec3(.52, .33, .19);
  vec3 umber = vec3(.22, .14, .095);
  vec3 rock = mix(umber, ochre, .35 + .65 * s2);
  rock = mix(rock, paleClay, band(.45, .82, s1) * (.45 + .55 * grooves));
  // Sun-baked darker cap patina on flat yardang crests
  float capMask = band(3.5, 8.5, h) * band(.72, .94, N.y);
  rock = mix(rock, vec3(.28, .20, .14), capMask * .42);

  // Wind-sorted sand and dark pebble lag in the scoured corridors
  float rip = .5 + .5 * sin(a.y * 2.8 + 1.4 * fb(a * .35));
  float ripFade = 1. - band(.08, .55, px);
  vec3 sand = mix(vec3(.50, .36, .22), vec3(.62, .47, .30), .5 + .35 * (rip - .5) * ripFade);
  vec3 lag = mix(vec3(.19, .15, .12), vec3(.34, .26, .19), fb(a * .85));
  vec3 floorCol = mix(sand, lag, band(.35, .72, fb(a * vec2(.16, .06) + 4.)));
  return mix(floorCol, rock, band(.18, 1.9, h));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.10, .24, .50);
  vec3 horizon = vec3(.84, .74, .60);
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.55, .34, .15) * pow(s, 6.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.70, 1.40) + vec2(48., 16.);
  float cloud = .66 * fb(q * .78) + .24 * fb(q * 3.1) + .10 * n(q * 11.);
  float vapor = band(.50, .72, cloud) * band(.01, .16, y);
  vec3 cCol = mix(vec3(.68, .66, .64), vec3(1.15, 1.02, .84), band(.48, .70, cloud));
  c = mix(c, cCol, vapor * .82);
  return c + vec3(.55, .36, .16) * pow(s, 28.) + vec3(3.2, 2.5, 1.7) * band(.9996, .99995, s);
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
  float grade = 0.0, ceiling = 72.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.38) : vec3(2.25, 1.62, 1.04);
  vec3 skyAmb = vec3(.24, .34, .52);
  vec3 bounceCol = vec3(.38, .25, .14);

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
        fade * .24 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .88 + .20 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
    // Cavity AO inside scoured corridors
    float ao = .68 + .32 * band(0., 5., fin(q));
    vec3 illum = skyAmb * (.45 + .55 * normal.y) * ao +
                 bounceCol * (.55 - .45 * normal.y) * (.55 + .45 * vis) + sunCol * nd * vis;
    color = albedo * illum;

    // Warm desert dust aerial perspective
    float haze = 1. - exp(-t / HAZE);
    vec3 dustCol = mix(vec3(.78, .65, .50), sky(vec3(v.x, .03, v.z), sun) * .92, .45);
    color = mix(color, dustCol, haze);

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
