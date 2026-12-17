#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-13-scoria-breach
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// A breached volcanic cinder cone feeding overlapping tongues of blocky basaltic lava.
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

// Fast 2x2 jittered Voronoi for blocky aa basalt plates.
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

const float UNIT = 30.0, FAR = 2300.0, SLOPE = 4.1, HAZE = 3200.0;
const vec3 EYE = vec3(-155.0, 79.0399933, -275.0);
const vec3 LOOK = vec3(9.0, 32.1023941, -26.0);
const vec3 CLOSE = vec3(36.0, 14.1584702, -131.0);
const vec3 CLOOK = vec3(13.0, 64.0889893, -7.0);
const vec3 REVERSE = vec3(190.0, 117.2795105, 148.0);
const vec3 RLOOK = vec3(30.0, 20.8087711, -110.0);
const vec3 SUN = vec3(-0.80, 0.34, -0.49);

vec2 cone(vec2 p) {
  vec2 a = p * vec2(.95, 1.);
  float r = length(a);
  vec2 dir = a / max(r, .01);
  float breach = band(.56, .98, dot(dir, normalize(vec2(.26, -1.))));
  return vec2(r + 5. * sin(dir.x * 5.) + 6. * dir.x + 7. * (n(dir * 6.5 + 3.) - .5), breach);
}
float tongue(vec2 p, vec2 c, vec2 radii) {
  vec2 d = (p - c) / radii;
  return 1. - band(.84, 1.02, length(d));
}
float lava(vec2 p) {
  p.x -= .21 * (-p.y) + 12. * sin(.037 * p.y) + 3. * sin(.12 * p.y);
  p += 11. * (vec2(n(p * .078), n(p * .068 + 23.)) - .5);
  float feeder = tongue(p, vec2(0, -107), vec2(18, 102));
  float mid = tongue(p, vec2(15, -159), vec2(26, 78));
  float toes = max(tongue(p, vec2(-14, -179), vec2(21, 52)),
                   tongue(p, vec2(36, -217), vec2(29, 57)));
  return max(feeder, max(mid, toes));
}

float height(vec2 p) {
  vec2 c = cone(p);
  float r = c.x;
  vec2 dir = p / max(length(p), .1);
  float chute = band(.42, .74, n(dir * 26. + .14 * sin(r * .062)));
  float apron = (10. + 18. * n(dir * 8.)) * exp(-abs(r - 164.) / 34.);
  float flank = max(0., (176. + 12. * n(dir * 7.) - r) * .56) + .34 * apron -
                1.75 * chute * band(44., 106., r) * (1. - band(152., 190., r));
  float crater = 34. + .86 * max(0., r - 9.);
  float pile = min(flank, crater) * (1. - .66 * c.y);

  float cover = lava(p), crust = 0.;
  if (cover > .001) {
    vec3 block = cells(R * p * vec2(.52, .38));
    float plate = min(1., block.y * 5.2);
    // Arcuate flow pressure ridges + raised jagged clinker plates
    float pressureRidge = .85 * sin(p.y * .22 + 3.5 * fb(p * .045)) * cover;
    crust = 1.35 * plate + .85 * plate * (n(p * .85) - .5) + 2.4 * fb(p * .081) +
            .52 * abs(sin(p.x * .81 + p.y * .43)) * plate + pressureRidge;
  }
  float mantle = band(3., 42., pile);
  float gutter = n(p / max(.1, length(p)) * 16.);
  // Raised lateral flow levees along lava edges
  float levee = cover * (1. - cover) * 3.8;
  return pile + cover * (2.6 + crust) + levee + 2.4 * fb(p * .062) +
         mantle * (4.0 * gutter + 1.8 * ridge(p * .095)) + .017 * p.y +
         band(300., 680., length(p)) * 68. * fb(p * .0075);
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 c = cone(p.xz);
  // Oxidized iron-rich red scoria around the warm summit vent grading into charcoal-black cinders
  float oxide = band(80., 145., 165. - c.x + 22. * fb(p.xz * .065));
  float fine = fb(p.xz * .22);
  vec3 charcoal = vec3(.052, .048, .046);
  vec3 rustScoria = vec3(.38, .115, .052);
  vec3 ochreDust = vec3(.34, .21, .11);
  vec3 scoria = mix(charcoal, rustScoria, oxide * (.45 + .55 * fine));
  // Windblown pale desert tephra/dust settling in lower flatter aprons
  float dustMask = (1. - band(6., 38., p.y)) * band(.80, .96, N.y) * band(.32, .72, fb(p.xz * .04));
  scoria = mix(scoria, ochreDust, dustMask * .55);

  // Dark glassy charcoal-black basaltic aa lava with subtle oxidized crevices & sparse pale lichen
  float crust = fb(p.xz * .85);
  vec3 basalt = mix(vec3(.024, .025, .027), vec3(.115, .102, .088), crust);
  float l = lava(p.xz);
  return mix(scoria, basalt, l) * (.82 + .34 * n(p.xz * 3.2));
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.065, .20, .48);
  vec3 horizon = vec3(.66, .71, .74);
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.50, .29, .13) * pow(s, 7.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.72, 1.42) + vec2(39., 13.);
  float cloud = .64 * fb(q * .78) + .26 * fb(q * 3.0) + .10 * n(q * 11.);
  float vapor = band(.48, .72, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.48, .54, .64), vec3(.72, .60, .48), pow(s, 2.5));
  vec3 cLit = vec3(1.16, 1.04, .88);
  c = mix(c, mix(cDark, cLit, band(.46, .68, cloud) * (.55 + .45 * s)), vapor * .88);
  c += vec3(.62, .38, .18) * pow(s, 28.) + vec3(3.0, 2.4, 1.6) * band(.9997, .99996, s);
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
  float grade = 0.017, ceiling = 190.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.62, 1.56, 1.44) : vec3(2.35, 1.62, 1.02);
  vec3 skyAmb = vec3(.22, .34, .52);
  vec3 bounceCol = vec3(.24, .12, .07);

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
        fade * .28 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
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
    vec3 illum = skyAmb * (.45 + .55 * normal.y) + bounceCol * (.45 + .55 * (1. - normal.y)) * .6 +
                 sunCol * nd * vis;
    color = albedo * illum;

    // Subtle glassy specular sheen on fresh fractured basalt lava crusts
    float isLava = lava(q);
    vec3 halfV = normalize(sun - v);
    float spec = pow(max(dot(normal, halfV), 0.), 28.) * vis * isLava * .28;
    color += sunCol * spec;

    float haze = 1. - exp(-t / HAZE);
    vec3 fogCol = mix(vec3(.50, .54, .60), sky(vec3(v.x, .03, v.z), sun) * .85, .65);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  if (uDebug == 0)
    color = aces(color * 1.18);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
