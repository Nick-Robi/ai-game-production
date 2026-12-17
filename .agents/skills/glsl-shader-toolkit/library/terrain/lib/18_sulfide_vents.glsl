#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-18-sulfide-vents
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Deep-sea hydrothermal black-smoker chimneys on pillow basalt under ROV floodlamps.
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

const float UNIT = 2.0, FAR = 66.0, SLOPE = 7.0, HAZE = 24.0;
const vec3 EYE = vec3(-4.8, 4.8659048, -6.4);
const vec3 LOOK = vec3(0.2, 3.2017798, 1.2);
const vec3 CLOSE = vec3(-2.9, 3.5605185, -4.1);
const vec3 CLOOK = vec3(0.0, 2.7545671, 0.0);
const vec3 REVERSE = vec3(6.0, 5.4255805, 9.6);
const vec3 RLOOK = vec3(-0.2, 5.8901906, 0.6);
const vec3 SUN = vec3(-0.62, 0.62, -0.49);

float basement(vec2 p) {
  float pillow = ridge(R * p * vec2(.58, .84));
  return .90 * pillow + .76 * fb(p * .16) + .24 * fb(p * 2.1);
}
float pipe(vec2 p, vec2 center, float radius, float h) {
  vec2 d = (p - center) / radius;
  float r = length(d), az = atan(d.y, d.x + .00001);
  float outline = 1. + .10 * sin(3. * az) + .065 * cos(5. * az + radius);
  r /= outline;
  float apron = .22 * h * exp(-sq(r * .72));
  float shell = (1. - band(.45, .97, r)) * .46 + .54 * exp(-sq(r * 1.54));
  float bore = .40 * exp(-sq(r / .225));
  return apron + h * (shell - bore);
}
float sulfide(vec2 p) {
  vec2 a = p - vec2(.18 * sin(.9 * p.y), 0);
  float main = pipe(a, vec2(0), 1.14, 3.65);
  main = max(main, pipe(a, vec2(-1.13, .41), .48, 2.46));
  main = max(main, pipe(a, vec2(.89, .72), .47, 2.03));
  main = max(main, pipe(a, vec2(-.62, -.77), .38, 1.48));
  float other = pipe(p, vec2(3.7, 6.4), 1.15, 3.05);
  other = max(other, pipe(p, vec2(4.7, 6.7), .62, 1.8));
  float back = pipe(p, vec2(-3.4, 11.1), 1.15, 2.86);
  return max(main, max(other, back));
}
float height(vec2 p) {
  float sulf = sulfide(p);
  float crust = 0.;
  if (sulf > .06) {
    float mask = band(.06, .65, sulf);
    float collar = fract(sulf * 1.8 + .79 * n(p * 2.9));
    float ledge = band(.09, .33, collar) * (1. - band(.40, .96, collar));
    float broken = n(p * 5.8);
    crust = mask * (.14 + .17 * ledge * band(.23, .61, broken) + .22 * broken);
  }
  return basement(p) + sulf + crust;
}
vec3 material(vec3 p, vec3 N, float px) {
  float mineral = band(.13, .8, sulfide(p.xz));
  float bands = fb(vec2(p.y * 4.5 + p.x * .54, p.z * .83));
  vec2 wall = vec2(p.x + 1.45 * p.z, p.y);
  float pores = n(wall * 12. + n(wall * 3.));
  float broken = band(.28, .60, pores);
  // Dark abyssal pillow basalt with pale cream pelagic sediment settling in flat hollows
  vec3 basaltDark = vec3(.042, .052, .056);
  vec3 sediment = vec3(.22, .20, .155);
  float sedMask = band(.68, .92, N.y) * band(.34, .68, fb(p.xz * 1.3));
  vec3 basalt = mix(basaltDark, sediment, sedMask * .72);

  // Polymetallic sulfide spires: dark iron-sulfide, brassy chalcopyrite, rust ochre, white anhydrite
  vec3 pyrite = vec3(.036, .038, .040);
  vec3 ochreRust = vec3(.42, .22, .08);
  vec3 chalco = vec3(.46, .37, .17);
  vec3 chimney = mix(pyrite, mix(ochreRust, chalco, band(.40, .72, pores)), (.18 + .72 * bands) * (.38 + .62 * broken));
  float sulfate = band(.46, .68, bands) * broken * band(.48, .86, N.y);
  chimney = mix(chimney, vec3(.68, .64, .52), sulfate * .85);
  return mix(basalt, chimney, mineral);
}

// Billowing turbulent black-smoker mineral plume rising from main & secondary throats.
float plumeAt(vec3 p, vec2 src, float baseH, float scale) {
  float y = p.y - baseH;
  if (y < -.1 || y > 11.5 * scale)
    return 0.;
  vec2 axis = src + vec2(.14 * y + .030 * y * y, .18 * y);
  float width = (.20 + .15 * y) * scale;
  float puff = .58 * fb(p.xz * 1.65 + p.y * vec2(.88, -.64)) +
               .42 * ridge(p.xz * 2.8 - p.y * vec2(.45, .72));
  return exp(-dot(p.xz - axis, p.xz - axis) / sq(width)) * (.38 + .85 * puff) * band(-.05, .42, y) *
         (1. - band(5.5 * scale, 11.2 * scale, y));
}

float plume(vec3 p, float h0, float h1) {
  return plumeAt(p, vec2(0.), h0, 1.0) + .65 * plumeAt(p, vec2(3.7, 6.4), h1, .85);
}

vec3 sky(vec3 v, vec3 sun) {
  // Deep abyssal pelagic blue-teal water column
  return mix(vec3(.003, .016, .026), vec3(.008, .034, .048), sat(v.y * .5 + .5));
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
  vec3 sun = normalize(uLight == 1 ? vec3(.32, .94, -.34) : uLight == 2 ? vec3(.8, .17, .4) : SUN);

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

  vec3 lamp = eye + 3.2 * sun + vec3(0, .55, 0);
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
        fade * .26 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .86 + .22 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

    vec3 toLamp = lamp - p;
    float ldist = length(toLamp);
    vec3 lightDir = toLamp / max(ldist, .001);
    float vis = 1.;
    float reach = UNIT * .015;
    for (int i = 0; i < 64; i++) {
      if (reach >= ldist)
        break;
      vec3 a = p + normal * max(.008, .45 * e) + lightDir * reach;
      float g = a.y - height(a.xz);
      vis = min(vis, sat(.5 + g / (UNIT * .003 + reach * .055)));
      if (vis < .001)
        break;
      reach += clamp(g * .57, reach * .095 + UNIT * .004, reach * .25 + UNIT * .032);
    }

    float lit = max(0., dot(normal, lightDir));
    float beam = band(.56, .95, dot(normalize(p - lamp), f));
    float atten = 1. / (1. + .005 * ldist * ldist);
    vec3 lampCol = vec3(1.85, 1.65, 1.28) * exp(-ldist * vec3(.065, .028, .022));
    vec3 irradiance = vec3(.042, .085, .105) * (.55 + .45 * normal.y) +
                      lampCol * lit * (.30 + 1.05 * beam) * vis * atten;
    // Wet mineral specular glints on chalcopyrite & glassy pillow basalt
    vec3 halfV = normalize(lightDir - v);
    float spec = pow(max(dot(normal, halfV), 0.), 42.) * (.22 + .55 * band(.2, .9, sulfide(q))) *
                 vis * (.3 + .9 * beam) * atten;
    vec3 surf = albedo * irradiance + lampCol * spec * .45;
    // Deep-sea wavelength-dependent water attenuation (reds drop off fastest)
    vec3 waterAbs = exp(-t * vec3(.095, .042, .034));
    color = mix(sky(v, sun), surf, waterAbs);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0) {
    float stop = min(hit ? t : FAR, 24.);
    float h0 = height(vec2(0.)), h1 = height(vec2(3.7, 6.4));
    vec3 volAccum = vec3(0);
    float trans = 1.;
    float dt = stop / 28.;
    for (int k = 0; k < 28; k++) {
      float s = (float(k) + .5) * dt;
      vec3 a = eye + v * s;
      float dSmoke = plume(a, h0, h1);
      // ROV floodlamp cone illumination on turbid water & mineral plume edges
      vec3 toL = lamp - a;
      float ld = length(toL);
      float cone = band(.62, .96, dot(normalize(a - lamp), f)) / (1. + .012 * ld * ld);
      vec3 lCol = vec3(.85, .92, .88) * exp(-ld * vec3(.08, .035, .028));
      // Ambient turbid water scatter inside the ROV beam + dark smoky sulfide plume
      float dens = .008 + 1.55 * dSmoke;
      vec3 scCol = mix(vec3(.028, .085, .105) * (.18 + 1.2 * cone),
                       vec3(.016, .022, .024) + lCol * .055 * cone,
                       band(.02, .25, dSmoke));
      float ext = exp(-dens * dt);
      volAccum += trans * scCol * (1. - ext);
      trans *= ext;
    }
    color = color * trans + volAccum;

    // Subtle ROV-lit marine snow particles
    float vz = abs(v.z) > abs(v.x) ? v.z : v.x;
    float origin = abs(v.z) > abs(v.x) ? eye.z : eye.x;
    for (int i = 0; i < 16; i++) {
      float plane = floor(origin / .65) + (vz > 0. ? float(i + 1) : -float(i));
      float pt = (plane * .65 - origin) / (abs(vz) > .01 ? vz : .01);
      if (pt < .4 || pt > stop)
        break;
      vec3 a = eye + v * pt;
      vec2 puv = vec2(abs(v.z) > abs(v.x) ? a.x : a.z, a.y) * 2.6;
      vec2 cell = floor(puv) + plane;
      float seed = hash(cell);
      if (seed < .84)
        continue;
      vec2 center = .15 + .7 * vec2(seed, hash(cell + 52.));
      float d = length(fract(puv) - center);
      float rad = .007 + .012 * seed;
      float aa = max(.006, 2.6 * pt / uResolution.y);
      float cone = .25 + .75 * band(.55, .95, dot(normalize(a - lamp), f));
      color += vec3(.26, .34, .32) * cone * max(0., 1. - d / (rad + aa)) * rad / (rad + aa) *
               exp(-pt * .20);
    }
    color = aces(color * 1.25);
  }
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
