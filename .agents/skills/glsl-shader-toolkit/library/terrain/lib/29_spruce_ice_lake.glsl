#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-29-spruce-ice-lake
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Winter boreal spruce basin surrounding a fractured black-ice lake under low golden-peach alpenglow.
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
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

const float UNIT = 5.0, FAR = 760.0, SLOPE = 2.7, HAZE = 640.0;
const vec3 EYE = vec3(-33.0, 5.8, -39.0);
const vec3 LOOK = vec3(7.0, 2.2, 18.0);
const vec3 CLOSE = vec3(-29.0, 2.1, -26.0);
const vec3 CLOOK = vec3(4.0, 2.2, 12.0);
const vec3 REVERSE = vec3(35.0, 9.0, 49.0);
const vec3 RLOOK = vec3(-6.0, 3.0, -8.0);
// Low Nordic winter alpenglow sun painting warm peach-gold across snow peaks and spruce tops.
const vec3 SUN = vec3(-0.74, 0.29, -0.60);

float shore(vec2 p) {
  vec2 a = (p - vec2(4., 3.)) * vec2(.76, 1.);
  return length(a) - 29. + 3.4 * sin(p.x * .125) + 2.4 * n(p * .19);
}
float substrate(vec2 p) {
  float s = shore(p);
  float base = -.48 + band(-2.2, 6.2, s) * (1.45 + 2.2 * fb(p * .15)) +
               band(4.5, 64., s) * (11. + 19. * fb(p * .034));
  // Dramatic distant alpine granite ridges framing the boreal basin
  float peaks = band(56., 185., s) * (88. * sq(fb(p * .0075)) + 34. * ridge(p * vec2(.016, .009)));
  return base + peaks;
}
float height(vec2 p) { return max(.16, substrate(p)); }

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float y = p.y;
  float s = shore(q);
  float land = band(.04, .34, y - .16);
  float drift = fb(q * vec2(.24, .095));
  float rim = band(-13., -1., s);

  // Deep translucent dark-teal boreal black ice with frost bubbles and intersecting thermal cracks
  vec3 deepIce = mix(vec3(.028, .078, .115), vec3(.14, .28, .35), rim * .85 + .22 * drift);
  float crack1 = exp(-abs(q.y + .42 * q.x + 2.2 * sin(q.x * .13) - 3.) * 14.);
  float crack2 = exp(-abs(q.x - .55 * q.y + 3. * sin(q.y * .16) - 6.) * 16.) * .75;
  float cracks = sat(crack1 + crack2) * (1. - band(-4., 3., s));
  vec3 ice = mix(deepIce, vec3(.62, .78, .86), cracks * .82);
  float dust = band(.50, .72, drift + .24 * rim);
  ice = mix(ice, vec3(.78, .85, .90), dust * .88);

  // Wind-sculpted alpine snow with exposed dark granite on steep distant mountain faces
  vec3 snow = mix(vec3(.72, .80, .88), vec3(.94, .96, .98), drift);
  float rockFace = (1. - band(.48, .78, N.y)) * band(18., 46., y);
  vec3 granite = mix(vec3(.11, .125, .145), vec3(.24, .25, .265), fb(q * .18));
  vec3 landCol = mix(snow, granite, rockFace * .90);
  return mix(ice, landCol, land);
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  // Crisp sub-arctic cobalt zenith into rose-peach winter alpenglow horizon
  vec3 zenith = vec3(.048, .135, .34);
  vec3 horizon = vec3(.74, .68, .70);
  vec3 c = mix(horizon, zenith, pow(sat(y), .46));
  c += vec3(.72, .38, .18) * pow(s, 4.5) * (1. - .55 * sat(y));

  vec2 q = v.xz / (y + .065);
  q = R * q * vec2(.72, 1.40) + vec2(58., 1.);
  float cloud = .64 * fb(q * .68) + .24 * fb(q * 2.4 + 3.) + .12 * n(q * 8.5);
  float cLit = .64 * fb((q + sun.xz * .12) * .68) + .24 * fb((q + sun.xz * .12) * 2.4 + 3.);
  float vapor = band(.54, .70, cloud) * band(.01, .16, y);
  float lit = sat(.45 + 1.8 * (cloud - cLit) + .45 * pow(s, 2.));
  vec3 cShadow = vec3(.36, .44, .58);
  vec3 cSun = vec3(1.32, .98, .76);
  c = mix(c, mix(cShadow, cSun, lit), vapor * .86);
  c += vec3(.65, .38, .18) * pow(s, 24.) + vec3(2.8, 2.1, 1.45) * band(.9996, .99995, s);
  return c;
}

// Snow-laden boreal spruce bough sprays: deep evergreen underside, heavy snow pillows on upper boughs.
void part(vec3 o, vec3 v, vec3 center, vec3 radii, vec2 lean, vec3 albedo, float seed,
          inout float t, inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
  vec3 p = o - center, dir = v;
  p.xz -= lean * p.y;
  dir.xz -= lean * dir.y;
  vec3 a = dir / radii, b = p / radii;
  float aa = dot(a, a), bb = dot(a, b);
  float d = bb * bb - aa * (dot(b, b) - 1.);
  if (d <= 0.)
    return;
  float mid = -bb / aa, halfSpan = sqrt(d) / aa;
  float nearT = max(.015, mid - halfSpan), farT = min(t, mid + halfSpan);
  if (farT <= nearT)
    return;
  float at = nearT;
  vec3 radial = b + at * a, pos = o + at * v;
  float leaves = 0.;
  bool found = false;
  float stride = max(.025, (mid + halfSpan - nearT) / 11.);
  for (int j = 0; j < 12; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * 1.35 + pos.y * vec2(.45, -.68);
    float clump = .60 * n(field * 1.8 + seed * 13.) + .40 * n((pos.xy + pos.z * .4) * 5.0 + seed);
    float micro = (1. - band(38., 110., at)) * (n(field * 12.2) - .5);
    float rH = length(radial.xz);
    float az = atan(radial.z, radial.x);
    float fan = .5 + .5 * cos(az * 7. + seed * 7. + 1.8 * radial.y);
    float droop = radial.y + .28 * rH * rH - .10;
    float fill = 1. - rH * rH - 1.9 * droop * droop - .44 * (1. - fan) * rH;
    if (fill > .32 + (clump - .44) * 1.45 + micro * .54) {
      found = true;
      leaves = clump + .52 * micro;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec3 gN = normalize(g);
  vec2 f = pos.xz + pos.y * vec2(.47, -.73);
  norm = normalize(gN + 2.1 * vec3(n(f * 5.1 + 8.) - .5, n(pos.xy * 5.2) - .45, n(f * 4.7 + 19.) - .5));
  float outer = sat(.55 * length(radial) + .45 * (radial.y * .5 + .5));
  vec3 needleCol = albedo * (.50 + .82 * sat(leaves) + .24 * n(pos.xy * 11.5 + pos.z * 2.1));
  // Realistic snow mantle resting specifically on upward-facing outer bough pads
  float snowCap = band(.10, .58, .72 * gN.y + .28 * norm.y + .28 * (leaves - .46)) * band(.25, .75, outer);
  vec3 snowCol = vec3(.86, .90, .95) * (.82 + .20 * leaves);
  pigment = mix(needleCol, snowCol, snowCap);
  occl = sat(.26 + .74 * outer);
  matId = snowCap > .5 ? 3 : 2;
  t = at;
}

void limb(vec3 o, vec3 v, vec3 foot, vec3 tip, float r0, float r1, vec3 bark, inout float t,
          inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
  vec3 axis = tip - foot;
  float L = length(axis);
  axis /= L;
  vec3 q = o - foot;
  float oy = dot(q, axis), dy = dot(v, axis);
  vec3 ox = q - oy * axis, dx = v - dy * axis;
  float k = (r1 - r0) / L, r = r0 + k * oy;
  float a = dot(dx, dx) - k * k * dy * dy, b = dot(ox, dx) - k * dy * r, c = dot(ox, ox) - r * r;
  float disc = b * b - a * c;
  if (disc <= 0. || abs(a) < .000001)
    return;
  float at = (-b - sqrt(disc)) / a;
  float y = oy + dy * at;
  if (at <= .015 || at >= t || y < 0. || y > L)
    return;
  vec3 az = normalize(ox + dx * at);
  vec3 pos = o + v * at;
  float angle = atan(az.z, az.x);
  vec2 rings = vec2(angle * 18., pos.y * .45);
  float furrow = band(.38, .65, .62 * n(rings) + .38 * n(rings * 2.8));
  vec3 tang = normalize(cross(axis, az));
  norm = normalize(az - k * axis + tang * (n(rings + vec2(.08, 0)) - n(rings - vec2(.08, 0))) * 4.0);
  pigment = bark * (.34 + .78 * furrow + .22 * n(pos.xy * 4. + pos.z));
  occl = .52 + .48 * furrow;
  matId = 1;
  t = at;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 7.8);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 7.8;
  float stand = n(root * .037 + 8.);
  float h = 3.5 + 12.8 * seed * seed;
  float glade = band(7., 14., length(root - EYE.xz));
  float prob = band(1.4, 5.4, shore(root)) * (.50 + .48 * band(.25, .66, stand)) * glade;
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = min(3.4, h * .30);
  float d = length(q - root);
  return (1. - band(.12 * reach, reach, d)) * (.77 + .23 * n(q * 1.5));
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .16 + .68 * rand) * 7.8;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 7.8 * .82;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 225.0)
    return;

  float stand = n(root * .037 + 8.);
  float h = 3.5 + 12.8 * seed * seed;
  float glade = band(7., 14., length(root - EYE.xz));
  float prob = band(1.4, 5.4, shore(root)) * (.50 + .48 * band(.25, .66, stand)) * glade;
  if (hash(id + 57.) >= prob)
    return;

  float base = height(root);
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.13 && max(low, high) > base - .48) {
    vec3 origin = vec3(root.x, base, root.y);
    float w = 7.8 * .28 * (.65 + .45 * seed);
    vec3 bark = vec3(.10, .068, .048);
    vec3 leaf = mix(vec3(.022, .064, .048), vec3(.048, .105, .068), stand);
    vec3 tip = origin + vec3((seed - .5) * .32, h, (rand.y - .5) * .55);
    limb(o, v, origin - vec3(0, .45, 0), tip, .08 + .17 * seed, .016, bark, t, norm, pigment, matId,
         occl);

    int count = start < 72. ? 24 : 14;
    for (int j = 0; j < 24; j++) {
      if (j >= count)
        break;
      float u = (float(j) + .30) / float(count);
      float ang = float(j) * 2.399 + seed * 6.28;
      vec2 side = vec2(cos(ang), sin(ang));
      vec2 perp = vec2(-side.y, side.x);
      float len = w * (1. - .86 * u) * (.74 + .34 * hash(id + float(j)));
      float by = .10 + .87 * u;
      vec3 joint = mix(origin, tip, by);
      vec3 endP = joint + vec3(side.x * len, -len * (.26 + .20 * seed), side.y * len);
      if (start < 52.)
        limb(o, v, joint, endP, .045 + .038 * (1. - u), .012, bark, t, norm, pigment, matId, occl);
      int sprays = start < 75. ? 3 : 2;
      for (int k = 0; k < 3; k++) {
        if (k >= sprays)
          break;
        float f = .32 + .30 * float(k);
        vec3 spray = mix(joint, endP, f);
        spray.xz += perp * .18 * len * sin(float(k) * 4.2 + ang);
        part(o, v, spray, vec3(.44 * len + .14, .19 * len + .11, .40 * len + .12), side * .22, leaf,
             seed + u + float(k) * .3, t, norm, pigment, matId, occl);
      }
    }
  }
}

bool trees(vec3 o, vec3 v, float limit, out float t, out vec3 norm, out vec3 pigment,
           out int matId, out float occl) {
  t = limit;
  norm = vec3(0, 1, 0);
  pigment = vec3(0);
  matId = 1;
  occl = 1.;
  const float cell = 7.8;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 72; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 225.0))
      break;
    if (next.x < next.y) {
      id.x += sg.x;
      next.x += delta.x;
      for (int k = -1; k <= 1; k++)
        visitStand(o, v, id + vec2(sg.x, float(k)), t, norm, pigment, matId, occl);
    } else {
      id.y += sg.y;
      next.y += delta.y;
      for (int k = -1; k <= 1; k++)
        visitStand(o, v, id + vec2(float(k), sg.y), t, norm, pigment, matId, occl);
    }
  }
  return t < limit;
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
                                   : uLight == 2 ? vec3(.8, .17, .4) : SUN);

  float t = 0., lo = 0., gap = 0.;
  bool hit = false;
  int steps = 0;
  float grade = 0.0, ceiling = 110.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.5, 1.48, 1.44) : vec3(2.25, 1.52, 1.05);
  vec3 skyAmb = vec3(.22, .34, .56);
  vec3 bounceCol = vec3(.14, .18, .26);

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
    float well = contact(q, ground);
    albedo = mix(albedo, vec3(.10, .12, .11), band(.72, .96, well) * .72);

    float grain = fb(q / (UNIT * .026));
    float bumpScale = UNIT * .024;
    vec2 b = q / bumpScale + vec2(p.y / bumpScale * .65, 0.);
    float fade = 1. - band(.12, .8, footprint / bumpScale);
    normal = normalize(
        normal +
        fade * .22 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .88 + .18 * grain;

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
    float treeDist, tocc;
    vec3 treeN, treeC;
    int tmat;
    if (vis > .01 && trees(p + normal * max(.08, e * .65), sun, 44., treeDist, treeN, treeC, tmat, tocc))
      vis *= .18;

    float nd = max(dot(normal, sun), 0.);
    vec3 illum = skyAmb * (.48 + .52 * normal.y) * (1. - .64 * well) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    // Subtle crystalline snow sparkle on sunlit snowbanks
    float snowMask = band(.05, .35, substrate(q) - .16);
    vec3 halfV = normalize(sun - v);
    float glint = pow(max(dot(normal, halfV), 0.), 48.) * band(.84, .98, n(q * 18. + v.xz * 6.)) *
                  vis * snowMask * .65;
    color += sunCol * glint;

    // Glossy dark lake ice with sky + shore spruce reflections
    float ice = 1. - band(.01, .30, substrate(q) - .16);
    if (ice > .001) {
      float dust = band(.50, .72, fb(q * vec2(.24, .095)) + .24 * band(-13., -1., shore(q)));
      vec3 wn = normalize(vec3(.018 * (n(q * .69) - .5), 1., .015 * (n(q * .81 + 4.) - .5)));
      vec3 rv = reflect(v, wn);
      vec3 env = sky(rv, sun);
      float rt, rocc;
      vec3 rn, rc;
      int rmat;
      if (trees(p + vec3(0, .08, 0), rv, 110., rt, rn, rc, rmat, rocc))
        env = rc * (skyAmb * .9 + sunCol * .48 * max(0., dot(rn, sun)));
      float fres = .04 + .76 * pow(1. - abs(dot(v, wn)), 4.);
      color = mix(color, env, (1. - .86 * dust) * ice * fres);
    }

    float haze = 1. - exp(-t / HAZE);
    float lakeMist = (1. - exp(-t / 140.)) * exp(-max(0., ground - .5) * .18) * .22;
    vec3 fogCol = mix(vec3(.50, .56, .68), sky(vec3(v.x, .04, v.z), sun) * .84, .60);
    color = mix(color, fogCol, sat(haze + lakeMist));

    if (uDebug == 1)
      color = normal * .5 + .5;
    if (uDebug == 2)
      color = vec3(float(steps) / (uReference ? 2200. : 1500.), 0., t / FAR);
  } else if (uDebug == 2)
    color = t < FAR ? vec3(1, 0, 1) : vec3(0);

  float treeDist, treeOccl = 1.;
  vec3 treeN, treeC;
  int treeMat = 1;
  if (trees(eye, v, hit ? t : FAR, treeDist, treeN, treeC, treeMat, treeOccl)) {
    vec3 pos = eye + v * treeDist;
    float diffuse = max(0., dot(treeN, sun));
    float wrapDiff = sat((dot(treeN, sun) + .30) / 1.30);
    float shadow = 1.;
    for (int j = 1; j <= 6; j++) {
      float reach = float(j * j) * .88;
      vec3 a = pos + sun * reach;
      if (a.y < height(a.xz)) {
        shadow = .16;
        break;
      }
    }
    float shadeT, socc;
    vec3 shadeN, shadeC;
    int smat;
    if (trees(pos + treeN * .06 + sun * .1, sun, 26., shadeT, shadeN, shadeC, smat, socc))
      shadow *= .34;

    vec3 amb = skyAmb * (.56 + .44 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .7;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.10 + .90 * dTerm) * treeOccl);

    float haze = 1. - exp(-treeDist / HAZE);
    vec3 fogCol = mix(vec3(.50, .56, .68), sky(vec3(v.x, .04, v.z), sun) * .84, .60);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0)
    color = aces(color * 1.12);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
