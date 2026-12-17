#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-06-tower-karst
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Guilin-style subtropical tower karst rising from humid valley mist and lowland groves.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform int uView, uLight, uDebug;
uniform float uSlide;    // lateral camera translation in metres
uniform bool uReference; // finer primary traversal for intersection checks
uniform vec3 uEye, uTarget;
out vec4 fragColor;

float sat(float x) { return clamp(x, 0., 1.); }
float sq(float a) { return a * a; }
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

const float UNIT = 60., FAR = 2600., SLOPE = 10.0, HAZE = 1550.;
// Absolute survey anchors: foliage changes must not lift the camera.
const vec3 EYE = vec3(-57, 96.26, 252), LOOK = vec3(32, 24.55, 5);
const vec3 CLOSE = vec3(-48, 8.71, 169), CLOOK = vec3(-11, 13.62, 88);
const vec3 REVERSE = vec3(32, 61.04, -130), RLOOK = vec3(-24, 11.52, 70);
const vec3 SUN = vec3(-.76, .34, -.55);

float height(vec2 p) {
  vec2 a = p / 143.;
  vec2 warp =
      .105 * vec2(sin(p.y * .033) + .42 * sin(p.x * .071), sin(p.x * .039) + .4 * sin(p.y * .087));
  vec2 siteSpace = a + warp;
  vec2 tile = floor(siteSpace);
  float tower = 0.;
  for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
      vec2 k = tile + vec2(i, j);
      float seed = hash(k);
      vec2 d = siteSpace - (k + .11 + .78 * vec2(seed, hash(k + 37.)));
      d = R * d;
      float r = length(d * vec2(.86 + .70 * hash(k + 8.), .83 + .44 * seed)) / (.23 + .17 * seed);
      float shape = (1. - band(.41, 1.17, r)) * .61 + .39 * exp(-sq(r * 1.41));
      tower = max(tower, (40. + 92. * seed) * shape);
    }
  float crest = band(7., 52., tower);
  float ribs = crest > 0. ? ridge(p * vec2(.11, .064)) : 0.;
  float litter =
      tower < 5. ? (1. - band(3., 5., tower)) * .32 * ridge(p * .91) * band(.29, .64, n(p * .032))
                 : 0.;
  return tower + crest * (8.4 * ribs + 4.4 * fb(p * .059)) + litter + 2.3 * fb(p * .041) -
         2.1 * band(.47, .67, n(p * .019));
}

void twig(vec3 ro, vec3 rd, vec3 a, vec3 b, float radius, inout float best, inout vec3 norm) {
  vec3 e = b - a, o = ro - a;
  float c = dot(rd, e), ee = dot(e, e);
  float u = clamp((dot(e, o) - c * dot(rd, o)) / max(.00001, ee - c * c), 0., 1.);
  vec3 d = o - u * e;
  float t = -dot(rd, d), disc = radius * radius - dot(d + t * rd, d + t * rd);
  if (disc > 0.) {
    t -= sqrt(disc);
    if (t > .001 && t < best) {
      best = t;
      norm = normalize(d + t * rd);
    }
  }
}

void spray(vec3 ro, vec3 rd, vec3 c, vec3 radii, float seed, inout float best, inout vec3 norm) {
  vec3 o = (ro - c) / radii, r = rd / radii;
  float a = dot(r, r), b = dot(o, r), disc = b * b - a * (dot(o, o) - 1.);
  if (disc <= 0.)
    return;
  float nearT = max(.005, (-b - sqrt(disc)) / a);
  float farT = min(best, (-b + sqrt(disc)) / a);
  if (farT <= nearT)
    return;
  float stride = max(.04, (farT - nearT) / 6.);
  float at = nearT;
  for (int i = 0; i < 7; i++) {
    if (at >= farT)
      break;
    vec3 p = ro + at * rd;
    vec3 rel = (p - c) / radii;
    float leaves = fb(p.xz * 4.2 + p.y * vec2(1.9, -2.4) + seed * 7.);
    float fill = 1. - dot(rel, rel);
    if (fill > .34 + (leaves - .46) * 1.25) {
      best = at;
      norm = normalize(rel / radii + .9 * vec3(n(p.xz * 6.) - .5, .3, n(p.xy * 6.) - .5));
      return;
    }
    at += stride;
  }
}

bool trees(vec3 ro, vec3 rd, inout float best, out vec3 norm, out float wood) {
  norm = vec3(0, 1, 0);
  wood = 0.;
  float start = 0., stop = min(best, 520.);
  if (abs(rd.y) > .00001) {
    vec2 slab = (vec2(-3., 10.) - ro.y) / rd.y;
    start = max(start, min(slab.x, slab.y));
    stop = min(stop, max(slab.x, slab.y));
  } else if (ro.y < -3. || ro.y > 10.)
    return false;
  if (start >= stop)
    return false;
  vec2 cell = floor((ro.xz + (start + .0001) * rd.xz) / 8.);
  vec2 signRay = sign(rd.xz), delta = 8. / max(abs(rd.xz), vec2(.000001));
  vec2 edge = (cell + step(vec2(0.), rd.xz)) * 8.;
  vec2 crossing = vec2(abs(rd.x) > .000001 ? (edge.x - ro.x) / rd.x : 1e9,
                       abs(rd.z) > .000001 ? (edge.y - ro.z) / rd.z : 1e9);
  for (int j = 0; j < 96; j++) {
    float seed = hash(cell), grove = n(cell * .24);
    if (seed < .12 + .88 * band(.18, .72, grove)) {
      vec2 root = (cell + .34 + .32 * vec2(hash(cell + 21.), hash(cell - 7.))) * 8.;
      vec2 ray = ro.xz + rd.xz * clamp(dot(root - ro.xz, rd.xz) / max(.000001, dot(rd.xz, rd.xz)),
                                       start, stop);
      if (dot(ray - root, ray - root) < 7.84) {
        float y = height(root);
        if (y < 4.2) {
          float size = .55 + .62 * hash(cell + 4.);
          vec3 base = vec3(root.x, y - .17, root.y);
          vec3 local = (ro - base) / size,
               fork = vec3(.27 * cos(seed * 17.), 1.4 + 1.2 * seed, .21 * sin(seed * 11.));
          float limit = best / size, h = limit, bark;
          wood = 1.;
          twig(local, rd, vec3(0), fork, .10, h, norm);
          for (int k = 0; k < 5; k++) {
            float a = 6.28318 * seed + 2.39996 * float(k), lift = .31 * float(k);
            vec3 end =
                fork + vec3(cos(a) * (1.42 - .10 * lift), .58 + lift, sin(a) * (1.42 - .10 * lift));
            vec3 joint = fork * (.57 + .083 * float(k)),
                 side = mix(joint, end, .65) + vec3(.13, .39, -.12);
            bark = h;
            twig(local, rd, joint, end, .055, h, norm);
            twig(local, rd, mix(joint, end, .46), side, .032, h, norm);
            if (h < bark)
              wood = 1.;
            bark = h;
            spray(local, rd, end, vec3(.86, .34, .74), seed + float(k), h, norm);
            spray(local, rd, side, vec3(.72, .34, .66), seed + float(k) + .5, h, norm);
            if (h < bark)
              wood = 0.;
          }
          if (h < limit) {
            best = h * size;
            return true;
          }
        }
      }
    }
    if (min(crossing.x, crossing.y) > stop)
      break;
    if (crossing.x < crossing.y) {
      cell.x += signRay.x;
      crossing.x += delta.x;
    } else {
      cell.y += signRay.y;
      crossing.y += delta.y;
    }
  }
  return false;
}

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float cl = fb(q * .58 + p.y * .18);
  float drip = fb(vec2((q.x + q.y) * .28, p.y * .042));
  float strata = .5 + .5 * sin(p.y * .42 + 2.1 * fb(q * .06));
  float cover = band(.18, .66, N.y + .42 * (cl - .5) + .18 * N.z);
  float grove = band(.28, .68, n(q * .028));
  float plainFloor = 1. - band(4., 12., p.y);
  // Lush subtropical bamboo-and-broadleaf emerald canopy over dark humid limestone
  vec3 foliage = mix(vec3(.018, .058, .020), vec3(.135, .215, .062), cl * cl + .22 * fb(q * .07));
  foliage = mix(foliage, vec3(.155, .205, .072), plainFloor * (.68 - .58 * grove));
  // Pale weathered Guilin limestone streaked with dark rainwater dissolution stains
  vec3 paleLime = vec3(.52, .49, .42);
  vec3 darkDrip = vec3(.12, .135, .13);
  vec3 stone = mix(darkDrip, paleLime, band(.22, .78, drip) * (.78 + .22 * strata));
  return mix(stone, foliage, max(cover, plainFloor));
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
  // Humid subtropical golden-morning Guangxi sky
  vec3 zenith = vec3(.12, .28, .50);
  vec3 horizon = mix(vec3(.74, .82, .84), vec3(.98, .85, .66), pow(s, 2.5));
  vec3 c = mix(horizon, zenith, pow(sat(y), .48));
  c += vec3(.50, .34, .16) * pow(s, 6.) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .055);
  q = R * q * vec2(.70, 1.40) + vec2(24., 9.);
  float cloud = .68 * fb(q * .74) + .22 * fb(q * 3.1) + .10 * n(q * 11.);
  float vapor = band(.46, .70, cloud) * band(.01, .16, y);
  vec3 cDark = mix(vec3(.50, .58, .66), vec3(.78, .72, .64), pow(s, 2.5));
  vec3 cLit = vec3(1.25, 1.14, .95);
  c = mix(c, mix(cDark, cLit, band(.46, .68, cloud) * (.55 + .45 * pow(s, 2.))), vapor * .90);
  c += vec3(.62, .44, .22) * pow(s, 26.) + vec3(3.0, 2.4, 1.7) * band(.99965, .99995, s);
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
                                   : uLight == 2 ? vec3(.8, .17, .4) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0., ceiling = 158.;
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

  vec3 sunCol = uLight == 1 ? vec3(1.55, 1.50, 1.38) : vec3(2.25, 1.68, 1.12);
  vec3 skyAmb = vec3(.24, .34, .48);
  vec3 bounceCol = vec3(.14, .16, .09);
  vec3 hazeBase = mix(vec3(.56, .66, .74), sky(vec3(v.x, .04, v.z), sun) * .88, .55);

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
    albedo *=
        .88 + .20 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));
    albedo *= 1. + .38 * band(.42, .89, normal.y) * clasts(q, .34, footprint);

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
    if (p.y < 9.) {
      float distanceToSun = 32., bark;
      vec3 leafNormal;
      if (trees(p + .06 * sun, sun, distanceToSun, leafNormal, bark))
        vis *= mix(.36, 1., band(390., 510., t));
    }
    float nd = max(dot(normal, sun), 0.);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) + bounceCol * (.5 - .5 * normal.y) +
                 sunCol * nd * vis;
    color = albedo * illum;

    // Signature Guilin humid valley mist pooling around midground/far tower bases (clear foreground)
    float valleyMist = band(130., 460., t) * (1. - exp(-max(0., t - 110.) * .0022)) *
                       exp(-max(0., ground - 6.) * .032) * .62;
    float distHaze = 1. - exp(-max(0., t - 90.) / HAZE);
    vec3 mistCol = mix(vec3(.68, .74, .78), vec3(.92, .84, .70), pow(max(dot(v, sun), 0.), 3.));
    color = mix(color, mistCol, sat(valleyMist));
    color = mix(color, hazeBase, distHaze);

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  vec3 leafNormal;
  float wood, treeT = hit ? t : FAR;
  if (trees(eye, v, treeT, leafNormal, wood)) {
    vec3 leaf = eye + treeT * v;
    float fleck = fb(leaf.xz * 3.7 + leaf.y * .91);
    vec3 pigment = mix(vec3(.025, .072, .022), vec3(.165, .235, .062), fleck);
    pigment = mix(pigment, vec3(.105, .075, .045), wood);
    float wrap = sat((dot(leafNormal, sun) + .35) / 1.35);
    float light = max(0., dot(leafNormal, sun));
    float shelter = 1.;
    for (int i = 0; i < 8; i++) {
      float reach = 1.2 * exp2(float(i));
      vec3 a = leaf + reach * sun;
      shelter = min(shelter, band(-.5, .5, a.y - height(a.xz)));
    }
    float sss = pow(sat(dot(v, sun)), 3.) * (1. - wood) * (.3 + .7 * shelter);
    vec3 lit = pigment * (skyAmb * (.55 + .45 * leafNormal.y) +
                          shelter * sunCol * (.14 + .86 * mix(wrap, light, wood))) +
               pigment * vec3(1.4, 1.8, .55) * sss * .85;
    float valleyMist = band(130., 460., treeT) * (1. - exp(-max(0., treeT - 110.) * .0022)) *
                       exp(-max(0., leaf.y - 6.) * .032) * .62;
    vec3 mistCol = mix(vec3(.68, .74, .78), vec3(.92, .84, .70), pow(max(dot(v, sun), 0.), 3.));
    lit = mix(lit, mistCol, sat(valleyMist));
    lit = mix(lit, hazeBase, 1. - exp(-max(0., treeT - 90.) / HAZE));
    float reveal = 1. - band(390., 510., treeT);
    if (uDebug == 0)
      color = mix(color, lit, reveal);
    if (uDebug == 1)
      color = leafNormal * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .85, treeT / FAR);
  }
  if (uDebug == 0)
    color = aces(color * 1.05);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
