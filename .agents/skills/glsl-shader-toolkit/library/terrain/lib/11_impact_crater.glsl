#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-11-impact-crater
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Impact uplift, inward-slumped stratified walls, breccia floor, and radial ejecta on desert pavement.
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

// Fast 2x2 jittered Voronoi for angular ejecta blocks.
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

const float UNIT = 52.0, FAR = 4200.0, SLOPE = 3.6, HAZE = 4800.0;
const vec3 EYE = vec3(-323.0, 213.3399353, -325.0);
const vec3 LOOK = vec3(7.0, -66.1420975, 32.0);
const vec3 CLOSE = vec3(-126.0, -26.3698769, -102.0);
const vec3 CLOOK = vec3(30.0, -22.8316059, 136.0);
const vec3 REVERSE = vec3(315.0, 117.6431732, 260.0);
const vec3 RLOOK = vec3(-80.0, -69.0541000, -30.0);
const vec3 SUN = vec3(-0.88, 0.34, -0.32);

vec2 rim(vec2 p) {
  vec2 a = p * vec2(1., 1.14);
  vec2 dir = a / max(length(a), .01);
  float r = length(a) / (255. + 21. * (n(dir * 3.6 + 6.) - .5) + 12. * dir.y +
                         7. * (n(dir * 9.2 - 3.) - .5));
  return vec2(r, dir.x);
}
float rays(vec2 p) {
  vec2 dir = p / max(.1, length(p));
  return .12 + .88 * sq(n(dir * 10.4 + 4.));
}

float height(vec2 p) {
  vec2 k = rim(p);
  float r = k.x;
  vec2 dir = p / max(.01, length(p));
  float blocks = n(p * .023);
  float edge = 40. + 13. * k.y + 11. * blocks;
  float slump = (.11 * n(dir * 4.9) + .04 * n(dir * 16.) - .066);
  float collapse = band(-.35, .55, dir.x - .64 * dir.y);
  float u = r + slump + collapse * .075 * sin(5. * dir.y + 9. * r);
  // Flat playa/breccia floor transitioning through stepped slump terraces to crisp uplifted rim
  float bowl = -72. + 11. * band(.34, .56, u) + 31. * band(.54, .74, u) +
               22. * band(.76, .89, u) + edge * band(.86, .99, r);
  // Exposed horizontal rock benches on upper inner wall
  float innerWall = band(.62, .86, r) * (1. - band(.97, 1.04, r));
  bowl += innerWall * (2.6 * sin(bowl * .32 + 1.4 * n(p * .03)) + 3.2 * ridge(p * .065));

  float ray = rays(p), outside = max(r - 1., 0.);
  float fall = exp(-outside * (3.5 - 1.05 * k.y));
  float apron = (edge - 8.) * fall + (20. + 11. * k.y) * ray * outside * exp(-1.65 * outside);
  float wall = band(.44, .88, r) * (1. - band(.99, 1.46, r));
  float h = mix(bowl, apron, band(.968, 1.037, r));

  // Angular overturned rim & ejecta megablocks
  float rubble = 0.;
  if (r > .72 && r < 2.6) {
    vec3 c = cells(p / 6.2);
    float facet = band(.04, .34, c.y) * (1. - band(.08, .44, c.x));
    rubble = facet * (.6 + 2.8 * c.z) * ray * fall * band(.72, .99, r);
  }
  // Oblique desert wash scour outside rim
  float drain = abs(p.y - .22 * p.x - 39. * sin(p.x * .005) - 54.);
  float scour = exp(-sq(drain / (4.5 + 2.2 * outside))) * band(1., 1.34, r) * exp(-outside * .75);

  // Distant terraced desert mesas on the far horizon
  float farMesa = band(2.6, 5.2, r) * (82. * sq(fb(p * .0038)) + 16. * ridge(p * .014));
  float stepMesa = floor(farMesa / 18.) * 18. + smoothstep(0., 18., mod(farMesa, 18.)) * 18.;
  farMesa = mix(farMesa, stepMesa, .35);

  return h + 5.5 * ray * fall * band(1., 1.21, r) - 5.2 * scour + rubble +
         11. * fb(p * .005) * band(1.4, 2.4, r) + wall * (4.6 * ridge(p * .085) + 3.6 * blocks) +
         1.4 * fb(p * .34) + farMesa;
}

vec3 material(vec3 p, vec3 N, float px) {
  float r = rim(p.xz).x;
  float sand = fb(p.xz * .065);
  float strataY = p.y * .24 + 2.2 * fb(p.xz * .012);
  float band1 = n(vec2(strataY, p.z * .008));
  float band2 = n(vec2(strataY * 2.8 + 4., p.x * .012));

  // Colorado Plateau desert pavement: warm red-ochre Moenkopi siltstone & pale buff Coconino dust
  vec3 pavement = mix(vec3(.26, .135, .078), vec3(.52, .31, .165), sand);
  // Central playa fine pale tan silt inside the crater floor
  float playa = (1. - band(.24, .44, r)) * band(.86, .97, N.y);
  vec3 playaCol = mix(vec3(.44, .34, .23), vec3(.56, .45, .31), fb(p.xz * .08));

  // Pale buff/cream overturned Kaibab limestone ejecta rays
  float eject = band(.90, 1.08, r) * exp(-max(0., r - 1.) * 1.45) * rays(p.xz);
  vec3 ejectCol = mix(vec3(.46, .39, .29), vec3(.66, .58, .44), band2);

  // Stratified inner crater scarp (layered buff limestone over red sandstone & dark desert varnish)
  float scarp = band(.48, .76, r) * (1. - band(1.02, 1.28, r)) * band(.05, .32, 1. - N.y);
  vec3 redBed = vec3(.34, .145, .082);
  vec3 buffBed = vec3(.56, .44, .29);
  vec3 darkVarnish = vec3(.14, .095, .072);
  vec3 bed = mix(redBed, buffBed, band(.32, .68, band1));
  bed = mix(bed, darkVarnish, band(.62, .85, band2) * .45);

  // Subtle sparse desert creosote/scrub speckles in the outer wash & plains
  float wash = band(1.15, 2.2, r) * band(.88, .98, N.y) * band(.58, .82, fb(p.xz * .18));
  vec3 base = mix(pavement, playaCol, playa);
  base = mix(base, ejectCol, sat(eject * .92));
  base = mix(base, bed, scarp);
  base = mix(base, vec3(.15, .16, .09), wash * .32);
  return base * (.85 + .30 * n(p.xz * .75));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Deep crisp high-desert cobalt zenith grading to warm dusty horizon
  vec3 zenith = vec3(.065, .21, .52);
  vec3 horizon = vec3(.72, .75, .74);
  vec3 c = mix(horizon, zenith, pow(sat(y), .46));
  c += vec3(.52, .30, .14) * pow(s, 7.) * (1. - .6 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.45) + vec2(33., 11.);
  float cloud = .66 * fb(q * .74) + .24 * fb(q * 2.9) + .10 * n(q * 10.);
  float vapor = band(.50, .72, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.56, .62, .70), vec3(.78, .66, .54), pow(s, 2.5));
  vec3 cLit = vec3(1.18, 1.05, .88);
  c = mix(c, mix(cDark, cLit, band(.48, .70, cloud) * (.55 + .45 * s)), vapor * .86);
  c += vec3(.65, .42, .20) * pow(s, 32.) + vec3(3.2, 2.5, 1.7) * band(.9997, .99996, s);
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
  float grade = 0.0, ceiling = 175.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.65, 1.58, 1.45) : vec3(2.35, 1.62, 1.02);
  vec3 skyAmb = vec3(.22, .34, .54);
  vec3 bounceCol = vec3(.30, .18, .10);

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
    // Warm sunlit wall bounce inside the crater shadow
    float cavity = 1. - band(.65, 1.05, rim(q).x);
    vec3 illum = skyAmb * (.42 + .58 * normal.y) * (1. - .22 * cavity) +
                 bounceCol * (.45 + .55 * (1. - normal.y)) * (.55 + .45 * cavity) +
                 sunCol * nd * vis;
    color = albedo * illum;

    // Subtle dry-air desert haze
    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.64, .56, .48), sky(vec3(v.x, .03, v.z), sun) * .85, .65);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.15);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
