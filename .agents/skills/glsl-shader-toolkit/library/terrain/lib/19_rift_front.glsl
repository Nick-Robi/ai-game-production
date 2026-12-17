#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-19-rift-front
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Normal-fault footwall triangular facets incised by canyons above coalescing alluvial fans.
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

const float UNIT = 42.0, FAR = 2600.0, SLOPE = 4.8, HAZE = 2400.0;
const vec3 EYE = vec3(-119.0, 58.6800575, -106.0);
const vec3 LOOK = vec3(14.0, 17.7045784, 36.0);
const vec3 CLOSE = vec3(-34.0, 8.8246708, -21.0);
const vec3 CLOOK = vec3(19.0, 23.5076942, 10.0);
const vec3 REVERSE = vec3(-115.0, 72.0, 148.0);
const vec3 RLOOK = vec3(18.0, 22.0, -24.0);
// Raking late-afternoon Basin & Range sun sculpting the triangular fault facets
const vec3 SUN = vec3(-0.78, 0.36, -0.51);

float front(float z) {
  return 11. * sin(z * .013) + .045 * z + 8. * band(11., 48., z) - 6. * band(122., 151., z);
}
// Pick adjacent canyon outlets and join their convex alluvial fans by maximum elevation.
vec3 blocks(vec2 p) {
  float x = p.x - front(p.y), k = floor(p.y / 79.);
  float gully = 2000., fan = 0., sed = 0.;
  for (int i = -2; i <= 2; i++) {
    float id = k + float(i), seed = hash(vec2(id, 8));
    float mouth = (id + .13 + .69 * seed) * 79.;
    float dx = max(0., -x), axis = mouth + dx * (seed - .5) * .54;
    float dy = p.y - axis, transverse = abs(dy);
    float radius = length(vec2(dx, dy * 1.13)), limit = 91. + 62. * seed;
    float lobes = 1. - band(2. + .32 * dx, 17. + .89 * dx, transverse);
    float fill = sq(max(0., 1. - radius / limit)) * lobes;
    float thread = exp(-sq((dy + .17 * dx * sin(seed * 12. + dx * .051)) / (1.4 + .027 * dx)));
    float split = abs(abs(dy + .14 * dx * sin(seed * 6. + dx * .046)) - (.10 + .16 * seed) * dx);
    float wash = exp(-sq(split / (1.1 + .032 * dx))) * band(3., 24., dx);
    fan = max(fan, (7. + 9. * seed) * fill * (1. - .26 * thread - .26 * wash));
    sed = max(sed, lobes * (1. - band(.67, 1., radius / limit)));
    float crease = abs(p.y - mouth - (.27 * sin(seed * 5. + x * .019) + .11) * max(0., x));
    gully = min(gully, crease);
  }
  float ramp = band(-7., 118., x) * (116. + 50. * fb(p * .014));
  float facet = min(ramp, (.70 + .32 * sin(.038 * p.y)) * max(0., x) + 1.32 * gully);
  float notch = exp(-sq(gully / (4. + .20 * max(0., x)))) * band(-3., 75., x) * 48.;
  return vec3(max(0., facet - notch) + fan * (1. - band(0., 18., x)),
              sed * (1. - band(-1., 16., x)), gully);
}
float height(vec2 p) {
  vec3 b = blocks(p);
  float x = p.x - front(p.y);
  float joint = abs(fract(.089 * p.y + .034 * p.x + .012 * b.x + .15 * n(p * .061)) - .5);
  float outcrop = band(3., 46., x);
  float offset = 7. * band(31., 47., p.y) - 5. * band(123., 145., p.y);
  float scree = band(0., 11., x) * (1. - band(23., 53., x)) * band(2., 16., b.z);
  return b.x + scree * (3.1 * n(p * .41) + 1.1) + 1.4 * fb(p * .23) +
         outcrop * (offset + 7.5 * ridge(p * .062) - 2.6 * exp(-13. * joint)) +
         band(220., 540., abs(x)) * 52. * fb(p * .008);
}
vec3 material(vec3 p, vec3 N, float px) {
  vec3 b = blocks(p.xz);
  float runoff = fb(p.xz * vec2(.045, .29));
  // Braided ochre-tan alluvial fan gravels with paler dry sandy washes
  vec3 fanGravel = mix(vec3(.26, .18, .11), vec3(.52, .37, .22), runoff);
  vec3 washSand = vec3(.62, .48, .33);
  vec3 fan = mix(fanGravel, washSand, band(.58, .85, runoff) * .55);

  // Fault-scarp footwall bedrock: stratified metamorphic/sedimentary gneiss with desert varnish
  float strata = fb(vec2(p.y * .11 + p.x * .038, p.z * .035));
  vec3 rockLight = vec3(.44, .34, .24);
  vec3 rockDark = vec3(.14, .115, .098);
  vec3 bed = mix(rockDark, rockLight, strata);
  // Warm reddish-ochre oxidation bands on steep fault facets
  bed = mix(bed, vec3(.42, .22, .12), band(.42, .72, fb(vec2(p.y * .06, p.z * .018))) * .42);

  // High-desert sagebrush & juniper scrub mottling on basin steppe & older fan surfaces
  float scrub = band(.42, .74, fb(p.xz * .38));
  vec3 steppeSoil = mix(vec3(.28, .22, .14), vec3(.38, .31, .21), fb(p.xz * .18));
  vec3 sage = mix(vec3(.075, .105, .058), vec3(.14, .165, .085), fb(p.xz * .95));
  vec3 steppe = mix(steppeSoil, sage, scrub * band(.68, .94, N.y));

  vec3 mountain = mix(steppe, bed, band(.06, .34, 1. - N.y));
  return mix(mountain, fan, b.y * (.72 + .24 * runoff));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.09, .24, .52);
  vec3 horizon = vec3(.78, .78, .74);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.48, .31, .14) * pow(s, 6.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.40) + vec2(57., 19.);
  float cloud = .68 * fb(q * .76) + .22 * fb(q * 3.1) + .10 * n(q * 11.);
  float vapor = band(.48, .72, cloud) * band(.01, .16, y);
  vec3 cCol = mix(vec3(.66, .70, .76), vec3(1.14, 1.05, .90), band(.46, .68, cloud));
  c = mix(c, cCol, vapor * .84);
  return c + vec3(.52, .35, .16) * pow(s, 28.) + vec3(3.0, 2.4, 1.7) * band(.9996, .99995, s);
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
  float grade = 0.0, ceiling = 265.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.52, 1.48, 1.38) : vec3(2.20, 1.66, 1.12);
  vec3 skyAmb = vec3(.24, .35, .54);
  vec3 bounceCol = vec3(.34, .24, .14);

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
    vec3 illum = skyAmb * (.45 + .55 * normal.y) +
                 bounceCol * (.55 - .45 * normal.y) * (.55 + .45 * vis) + sunCol * nd * vis;
    color = albedo * illum;

    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.68, .72, .76), sky(vec3(v.x, .03, v.z), sun) * .90, .55);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.12);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
