#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-terrain-lib-27-birch-peat-upland
// Hash functions adapted from David Hoskins, Hash without Sine (MIT).
// ACES fitted transform by Stephen Hill, published in Baking Lab (MIT).
// See THIRD_PARTY_NOTICES.md in the repository for source links and notices.
precision highp float;
precision highp int;

// Blanket peat slumps into dark incised hags with tannin bog pools; golden autumn silver birches
// root along the heather-clad peat shoulders under low northern sun.
// World coordinates in metres; +Y up. See terrain/README.md.
uniform vec2 uResolution;
uniform float uTime, uWindStrength;
uniform vec2 uWindHeading; // world XZ; zero uses the prevailing west-to-east gust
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
float fb3(vec2 p) {
  return .58 * n(p) + .28 * n(R * p * 2.05 + 11.2) + .14 * n(p * 4.13 - 4.7);
}
float ridge(vec2 p) { return 1. - abs(2. * fb(p) - 1.); }

const float UNIT = 6.0, FAR = 880.0, SLOPE = 2.8, HAZE = 640.0;
const vec3 EYE = vec3(34.0, 4.8, 52.0);
const vec3 LOOK = vec3(3.0, 2.2, 8.0);
const vec3 CLOSE = vec3(35.0, 3.2, 53.5);
const vec3 CLOOK = vec3(2.0, 2.8, 25.0);
const vec3 REVERSE = vec3(-24.0, 7.2, -39.0);
const vec3 RLOOK = vec3(3.0, 2.2, 16.0);
// Low golden northern autumn sun raking across the peat hags and backlighting birch crowns.
const vec3 SUN = vec3(-0.72, 0.36, -0.59);

float hagAxis(float z) { return 5.3 * sin(.115 * z) + .24 * z + 2.1 * sin(.28 * z); }
float hag(vec2 p) { return abs(p.x - hagAxis(p.y)); }
float floorBog(vec2 p) { return 3.8 * fb(p * .055) + 8.5 * n(p * .017); }

float bedrock(vec2 p) {
  float d = hag(p);
  float hills = band(85., 245., length(p)) * (48. * sq(fb(p * .010)) + 16. * ridge(p * .014));
  // Steep slumped peat banks with fibrous hummocks on upper blanket bog
  float bank = (1.75 + .85 * n(p * .092)) * band(1.2, 3.3, d + .62 * fb(p * .52));
  float hummock = .52 * fb(p * .62) * band(.8, 2.6, d);
  return hills + floorBog(p) + bank + hummock;
}
// Standing dark tannin bog pools collect along the incised hag floor.
float bogWater(vec2 p) {
  return floorBog(p) + .26 - .08 * band(2.0, 4.5, hag(p));
}
float height(vec2 p) { return max(bedrock(p), bogWater(p)); }

vec3 material(vec3 p, vec3 N, float px) {
  vec2 q = p.xz;
  float d = hag(q);
  float moor = .54 * fb(q * .42) + .46 * ridge(q * vec2(2.1, 1.3));
  float fine = fb(q * 2.2);

  // Dark rich chocolate-black fibrous exposed peat in the incised hag walls
  vec3 wetPeat = mix(vec3(.028, .020, .016), vec3(.078, .052, .034), fine);
  // Autumn highland moorland: heather purple-russet, copper bracken, golden moor-grass, sphagnum moss
  vec3 heather = mix(vec3(.145, .058, .062), vec3(.28, .125, .055), moor);
  vec3 bracken = mix(vec3(.24, .115, .028), vec3(.42, .23, .052), fb(q * .18 + 3.));
  vec3 sphagnum = mix(vec3(.085, .145, .032), vec3(.22, .25, .055), fine);

  vec3 upland = mix(heather, bracken, band(.32, .68, fb(q * .065 + 7.)));
  upland = mix(upland, sphagnum, band(.46, .74, n(q * .095)) * moor * .82);

  // Exposed steep peat scarps stay dark fibrous peat; flat upper shoulders wear heather/bracken
  float shoulder = band(1.6, 4.4, d) * band(.52, .86, N.y);
  vec3 col = mix(wetPeat, upland, shoulder);
  // Damp darkening near bog water level
  float damp = 1. - band(0., .45, p.y - bogWater(q));
  col *= mix(1., .52, damp);
  return col;
}

vec3 sky(vec3 v, vec3 sun) {
  float y = max(.001, v.y);
  float s = max(dot(v, sun), 0.);
  vec3 zenith = vec3(.078, .19, .38);
  vec3 horizon = vec3(.66, .70, .71);
  vec3 c = mix(horizon, zenith, pow(sat(y), .50));
  c += vec3(.52, .32, .12) * pow(s, 5.5) * (1. - .55 * sat(y));
  vec2 q = v.xz / (y + .062);
  q = R * q * vec2(.70, 1.38) + vec2(54., 6.);
  float cloud = .64 * fb(q * 1.05) + .24 * fb(q * 2.8 + 4.) + .12 * n(q * 9.5);
  float cLit = .64 * fb((q + sun.xz * .12) * 1.05) + .24 * fb((q + sun.xz * .12) * 2.8 + 4.);
  float vapor = band(.42, .66, cloud) * band(.01, .16, y);
  float lit = sat(.42 + 1.9 * (cloud - cLit) + .35 * pow(s, 2.));
  vec3 cDark = vec3(.36, .43, .52);
  vec3 cLight = vec3(1.22, 1.04, .82);
  c = mix(c, mix(cDark, cLight, lit), vapor * .90);
  c += vec3(.58, .36, .14) * pow(s, 26.) + vec3(2.8, 2.2, 1.5) * band(.9996, .99995, s);
  return c;
}

// Airy terminal birch twigs with diamond-shaped golden autumn leaves.
bool lamina(vec3 o, vec3 v, vec3 c, vec3 r, vec2 lean, float seed, float lo, float hi, vec3 leaf,
            inout float t, inout vec3 normal, inout vec3 albedo) {
  vec3 q = o - c;
  vec3 leader = normalize(vec3(lean.x * .8 + .13 * cos(seed), 1., lean.y * .8 + .10 * sin(seed)));
  vec3 crossRay = cross(v, leader);
  float rr = dot(crossRay, crossRay);
  bool hit = false;
  if (rr > .0001) {
    float at = dot(cross(leader, q), crossRay) / rr;
    vec3 near = q + v * at;
    float axial = dot(near, leader);
    vec3 delta = near - leader * axial;
    if (at >= lo && at < min(hi, t) && abs(axial) < .86 * r.y && dot(delta, delta) < .012 * .012) {
      t = at;
      normal = normalize(delta + vec3(.0001));
      albedo = vec3(.14, .11, .09);
      hit = true;
    }
  }
  for (int j = 0; j < 18; j++) {
    float J = float(j), k = hash(vec2(seed * 19., J));
    float phi = seed * 13.1 + 2.399 * J + .88 * k;
    vec3 heading = normalize(vec3(cos(phi), (-.24 + 1.15 * k) * r.y / max(.12, r.x), sin(phi)));
    vec3 side = normalize(cross(heading, vec3(.01, 1., 0.)));
    float roll = 1.4 * (hash(vec2(J, seed * 23.)) - .5);
    side = normalize(side + roll * cross(heading, side));
    vec3 plane = cross(side, heading);
    float span = length(r * heading) * (.80 + .40 * k);
    vec3 root = leader * r.y * (-.80 + .092 * J);
    vec3 ro = q - root;
    float den = dot(v, plane);
    if (abs(den) < .02)
      continue;
    float at = -dot(ro, plane) / den;
    if (at < lo || at > hi || at >= t)
      continue;
    vec3 point = ro + at * v;
    float u = dot(point, heading) / span;
    if (u < -.14 || u > 1.)
      continue;
    float lateral = dot(point, side);
    float wood = abs(lateral);
    float fan = clamp(1. - sq(1.44 * u - .51), .04, 1.);
    float blade = .098 * (.52 + .68 * k) * fan;
    float along = (u + .10) * span / (.098 * .78) - abs(lateral) / (blade + .001) * .70 +
                  .48 * step(0., lateral) + .15 * sin(phi + u * 4.1);
    float ellipse = sq((fract(along) - .5) * 2.15) + sq((wood / blade - .49) * 2.08);
    bool stem = wood < .008 * (1. - .77 * max(0., u));
    if (!stem && (ellipse > 1. || u < 0.))
      continue;
    t = at;
    hit = true;
    float tint = hash(vec2(floor(along) + J, seed * 17.));
    normal = normalize(plane + side * (.55 * sign(lateral) + .62 * (tint - .5)));
    if (dot(normal, v) > 0.)
      normal = -normal;
    albedo = stem ? vec3(.14, .11, .09) : leaf * (.62 + .52 * tint + .16 * fan);
  }
  return hit;
}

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
  if (nearT < 18. + 10. * fract(seed * 7.17)) {
    if (lamina(o, v, center, radii, lean, seed, nearT, farT, albedo, t, norm, pigment)) {
      matId = 2;
      occl = .86;
    }
    return;
  }
  float at = nearT;
  vec3 radial = b + at * a, pos = o + at * v;
  float leaves = 0.;
  bool found = false;
  float stride = max(.026, (mid + halfSpan - nearT) / 11.);
  for (int j = 0; j < 12; j++) {
    if (at >= farT)
      break;
    radial = b + at * a;
    pos = o + v * at;
    vec2 field = pos.xz * 1.2 + pos.y * vec2(.45, -.68);
    float clump = .60 * n(field * 1.75 + seed * 13.) + .40 * n((pos.xy + pos.z * .42) * 5.0 + seed);
    float micro = (1. - band(36., 105., at)) * (n(field * 12.2) - .5);
    float fill = 1. - dot(radial, radial);
    if (clump + .28 * micro < (.58 + .13 * (1. - fill)) &&
        fill > .26 + (clump - .43) * 1.58 + micro * .62) {
      found = true;
      leaves = clump + .54 * micro;
      break;
    }
    at += stride;
  }
  if (!found)
    return;

  vec3 g = radial / radii;
  g.y -= dot(lean, g.xz);
  vec2 f = pos.xz + pos.y * vec2(.47, -.73);
  norm = normalize(normalize(g) + vec3(0., .22, 0.) +
                   2.2 * vec3(n(f * 5.1 + 8.) - .5, n(pos.xy * 5.4) - .45, n(f * 4.7 + 19.) - .5));
  float outer = sat(.55 * length(radial) + .45 * (radial.y * .5 + .5));
  pigment = mix(albedo * .52, albedo * vec3(1.22, 1.16, .88), outer) *
            (.58 + .78 * sat(leaves) + .24 * n(pos.xy * 11.5 + pos.z * 2.1));
  occl = sat(.32 + .68 * outer);
  matId = 2;
  t = at;
}

// Silver birch papery white bark with dark horizontal lenticel bands and dark fissured trunk base.
void limb(vec3 o, vec3 v, vec3 foot, vec3 tip, float r0, float r1, vec3 bark, float baseY,
          inout float t, inout vec3 norm, inout vec3 pigment, inout int matId, inout float occl) {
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
  // Characteristic horizontal dark lenticels on white birch bark
  float lenticel = band(.62, .80, n(vec2(angle * 2.2 + n(pos.xz) * .8, pos.y * 16.5)));
  float darkBase = 1. - band(.2, 1.45, pos.y - baseY);
  vec2 rings = vec2(angle * 16., pos.y * .45);
  float furrow = band(.38, .65, .6 * n(rings) + .4 * n(rings * 2.5));
  vec3 tang = normalize(cross(axis, az));
  norm = normalize(az - k * axis + tang * (n(rings + vec2(.08, 0)) - n(rings - vec2(.08, 0))) * 2.8);
  vec3 whiteBark = mix(bark, vec3(.14, .11, .09), lenticel * .78);
  vec3 basalBark = vec3(.075, .062, .052) * (.6 + .6 * furrow);
  pigment = mix(whiteBark, basalBark, darkBase * .88) * (.82 + .22 * furrow);
  occl = .65 + .35 * (1. - darkBase * .5);
  matId = 1;
  t = at;
}

float contact(vec2 q, float y) {
  vec2 id = floor(q / 10.2);
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .18 + .64 * rand) * 10.2;
  float stand = .75 * n(root * .031 + 8.) + .25 * hash(id + 76.);
  float h = 2.8 + 8.4 * seed;
  float glade = band(7., 14., length(root - EYE.xz));
  float prob = (.14 + .82 * band(.34, .64, stand)) * band(1.6, 4.8, hag(root)) * glade;
  if (hash(id + 57.) >= prob)
    return 0.;
  float reach = min(4.2, h * .34);
  float d = length(q - root);
  return (1. - band(.12 * reach, reach, d)) * (.77 + .23 * n(q * 1.5));
}

// Inlined subset of common/wind.glsl for standalone shader hosts.
float windSpringHarmonic(float phase, float n) {
    float ratio = n / 3.35;
    float realPart = 1. - ratio * ratio;
    float loss = 2. * .24 * ratio;
    return (realPart * cos(n * phase) + loss * sin(n * phase))
           / (realPart * realPart + loss * loss);
}

// Returns dimensionless bend, axial roll (radians) and dimensionless edge flex.
vec3 windResponse(float seconds, float period, float intensity, float flutterPhase) {
    float strength = clamp(intensity, 0., 1.);
    if (strength == 0. || period <= 0.) return vec3(0.);
    float phase = 6.28318530718 * (mod(seconds, period) / period);
    float gust = .5 - .5 * cos(phase);
    gust *= gust;
    gust *= gust;
    // sin(phase/2)^8, expanded into four harmonics. Each harmonic gets
    // its own amplitude and phase lag, so the stalk recoils on release.
    float bend = (35. - 56.*windSpringHarmonic(phase,1.) + 28.*windSpringHarmonic(phase,2.)
                  - 8.*windSpringHarmonic(phase,3.) + windSpringHarmonic(phase,4.)) / 128.;
    float load = strength * gust;
    float flutter = smoothstep(.18, .76, load);
    return vec3(strength * bend,
                    .16 * load + .43 * flutter * sin(8.*phase + flutterPhase - .55),
                    flutter * sin(8.*phase + flutterPhase - 1.18));
}

// Deterministic [0,1) variate. Keep the same persistent ID through reordering/LOD.
float windTrait(highp uint id, highp uint stream) {
    highp uint x = id * 747796405u + stream * 2891336453u + 1u;
    x ^= x >> 16u;
    x *= 2246822519u;
    x ^= x >> 13u;
    x *= 3266489917u;
    x ^= x >> 16u;
    return float(x >> 8u) / 16777216.;
}

// waveVector points downwind, in gust cycles per world unit. Its reciprocal
// magnitude is the distance between fronts. Use the same field for all leaves.
// One period contains one main gust. The envelope repeats after three gusts.
vec3 windInstanceSample(float seconds, float period, float intensity,
                        vec3 restAnchorWorld, vec3 waveVector, highp uint persistentID) {
    if (period <= 0. || intensity <= 0.) return vec3(0.);
    float cycles = mod(seconds, 3. * period) / period - dot(restAnchorWorld, waveVector);
    float envelope = .84 + .16*cos(2.09439510239 * cycles);
    float lag = .035 * (windTrait(persistentID, 0u) - .5);
    float flutterPhase = 6.28318530718 * windTrait(persistentID, 1u);
    vec3 response = windResponse((cycles-lag)*period, period,
                                 clamp(intensity, 0., 1.) * envelope, flutterPhase);
    response.x *= mix(.82, 1.18, windTrait(persistentID, 2u));
    response.yz *= mix(.75, 1.25, windTrait(persistentID, 3u));
    return response;
}

vec2 birchCrownBend(vec2 root, vec2 id, float h) {
  if (uWindStrength<=0.) return vec2(0.);
  vec2 heading=any(notEqual(uWindHeading,vec2(0.)))?normalize(uWindHeading):normalize(vec2(1.,.35));
  uint key=uint(int(id.x))*747796405u+uint(int(id.y));
  vec3 gust=windInstanceSample(uTime,5.,uWindStrength,vec3(root.x,0.,root.y),
                              vec3(heading.x,0.,heading.y)/48.,key);
  return .075*h*(heading*gust.x+.28*vec2(-heading.y,heading.x)*gust.y);
}

void visitStandPose(bool moving, vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  vec2 rand = hash2(id + 13.);
  float seed = hash(id + 31.);
  vec2 root = (id + .18 + .64 * rand) * 10.2;
  vec2 rel = root - o.xz;
  float vv = dot(v.xz, v.xz), proj = dot(rel, v.xz) / max(vv, .0000001);
  float boundR = 10.2 * .82;
  float ds = boundR * boundR - dot(rel - proj * v.xz, rel - proj * v.xz);
  if (ds < 0.)
    return;
  float reach = sqrt(ds / max(vv, .0000001));
  float start = max(0., proj - reach), end = min(t, proj + reach);
  if (start > end || start > 215.0)
    return;

  float stand = .75 * n(root * .031 + 8.) + .25 * hash(id + 76.);
  float h = 2.8 + 8.4 * seed;
  float glade = band(7., 14., length(root - EYE.xz));
  float prob = (.14 + .82 * band(.34, .64, stand)) * band(1.6, 4.8, hag(root)) * glade;
  if (hash(id + 57.) >= prob)
    return;

  float base = height(root);
  float low = o.y + v.y * start, high = o.y + v.y * end;
  if (min(low, high) < base + h * 1.15 && max(low, high) > base - .50) {
    vec3 origin = vec3(root.x, base, root.y);
    float w = 10.2 * .26 * (.38 + .68 * sqrt(seed));
    vec3 bark = vec3(.72, .69, .62);
    // Luminous autumn birch gold, amber-copper, and occasional late lime-gold
    vec3 leaf = mix(vec3(.42, .185, .022), vec3(.78, .54, .052), sat(stand + .30 * (seed - .42)));
    if (hash(id + 91.) > .82)
      leaf = vec3(.52, .12, .025); // occasional rowan/copper accent

    vec2 bend = (rand - .5) * .32;
    float r = h * .028;
    vec3 baseP = origin - vec3(0., .55, 0.);
    vec3 join = origin + vec3(bend.x * h, h * .22, bend.y * h);
    limb(o, v, baseP, join, r * 1.24, r * .62, bark, base, t, norm, pigment, matId, occl);
    vec3 leader = join + vec3(bend.x * h * .34, h * .46, bend.y * h * .34);
    limb(o, v, join, leader, r * .68, r * .12, bark, base, t, norm, pigment, matId, occl);
    // Characteristic twin/multi-stem mountain birch fork on ~45% of trees
    if (seed > .52 && start < 110.) {
      vec3 twin = join + vec3(-bend.x * h * .55 + .6, h * .42, -bend.y * h * .55 - .4);
      limb(o, v, join, twin, r * .52, r * .10, bark, base, t, norm, pigment, matId, occl);
    }

    vec2 crownBend=moving ? birchCrownBend(root,id,h) : vec2(0.);
    int arms = start < 85. ? 9 : 6;
    for (int j = 0; j < 9; j++) {
      if (j >= arms)
        break;
      float z = float(j), u = (z + .4) / float(arms);
      float az = z * 2.399 + seed * 5.1 + .65 * hash(id + z);
      vec2 side = vec2(cos(az), sin(az)), perp = vec2(-side.y, side.x);
      float f = hash(id - z + 9.);
      float cy = h * (.50 + .42 * u + .10 * f);
      float arm =
          w * (.78 + .24 * sin(az + seed)) * (.58 + .38 * f) * (1. - .36 * u) * (.68 + .32 * seed);
      vec3 joint = mix(join, leader, u);
      vec3 elbow =
          joint + vec3(side.x * arm * .58, (cy - joint.y + base) * .45, side.y * arm * .58);
      vec3 tip = origin + vec3(side.x * arm, cy, side.y * arm);
      if(moving) {
        tip.xz += crownBend*(.55+.45*u);
        elbow.xz += crownBend*(.12+.12*u);
      }
      if (start < 95.) {
        limb(o, v, joint, elbow, r * .46, r * .20, bark * .92, base - 5., t, norm, pigment, matId,
             occl);
        limb(o, v, elbow, tip, r * .21, .016, bark, base - 5., t, norm, pigment, matId, occl);
      }
      int sprays = start < 75. ? 4 : 2;
      for (int k = 0; k < 4; k++) {
        if (k >= sprays)
          break;
        float K = float(k);
        vec3 endP = mix(elbow, tip, .64 + .12 * K);
        endP.xz += perp * (K - 1.5) * arm * .24;
        endP.y += h * .045 * (hash(id - z - K) - .5);
        if (start < 40.)
          limb(o, v, elbow, endP, r * .14, .012, bark, base - 5., t, norm, pigment, matId, occl);
        vec3 radii = vec3(w * (.29 + .09 * f), h * .11 * (.75 + .40 * f), w * (.26 + .07 * seed));
        part(o, v, endP, radii, side * .26, leaf * (.66 + .62 * hash(id + z * .7 + K)), seed + K, t,
             norm, pigment, matId, occl);
      }
    }
    // Young birch saplings & bog-myrtle shrubs on neighboring hummocks
    if (seed > .38 && start < 105.) {
      vec2 off = (rand - .5) * 10.2 * .56 + vec2(-1.1, .55);
      vec2 q = root + off;
      float y = height(q);
      vec3 foot = vec3(q.x, y - .16, q.y);
      float ht = (1.5 + 3.4 * rand.y) * .88;
      vec3 top = foot + vec3(off.x * .25, ht, off.y * .20);
      limb(o, v, foot, top, .035 + ht * .020, .014, bark, y, t, norm, pigment, matId, occl);
      for (int k = 0; k < 4; k++) {
        float z = float(k);
        vec2 side = vec2(cos(z * 2.4 + seed), sin(z * 2.4 + seed));
        vec3 joint = mix(foot, top, .32 + .12 * z);
        vec3 endP = joint + vec3(side.x * (.48 + .10 * z), ht * .32, side.y * (.46 + .1 * z));
        if(moving) endP.xz += crownBend*(ht/h)*(.4+.12*z);
        part(o, v, endP, vec3(.52 + .12 * rand.x, ht * .21, .50), side * .38,
             leaf * (.62 + .28 * rand.y), seed + z, t, norm, pigment, matId, occl);
      }
    }
  }
}

void visitStand(vec3 o, vec3 v, vec2 id, inout float t, inout vec3 norm, inout vec3 pigment,
                inout int matId, inout float occl) {
  if (uWindStrength>0.) visitStandPose(true,o,v,id,t,norm,pigment,matId,occl);
  else visitStandPose(false,o,v,id,t,norm,pigment,matId,occl);
}

bool trees(vec3 o, vec3 v, float limit, out float t, out vec3 norm, out vec3 pigment,
           out int matId, out float occl) {
  t = limit;
  norm = vec3(0, 1, 0);
  pigment = vec3(0);
  matId = 1;
  occl = 1.;
  const float cell = 10.2;
  vec2 dir = vec2(v.x < 0. ? -1. : 1., v.z < 0. ? -1. : 1.) * max(abs(v.xz), vec2(.00001));
  vec2 id = floor(o.xz / cell), sg = sign(dir),
       next = ((id + step(vec2(0), sg)) * cell - o.xz) / dir, delta = cell / abs(dir);
  for (int j = -1; j <= 1; j++)
    for (int k = -1; k <= 1; k++)
      visitStand(o, v, id + vec2(k, j), t, norm, pigment, matId, occl);
  for (int j = 0; j < 68; j++) {
    float entry = min(next.x, next.y);
    if (entry >= min(t, 215.0))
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

// Golden moor-grass & heather tussocks on the drier peat banks.
void herbs(vec3 eye, vec3 ray, vec3 sun, vec3 sunCol, vec3 skyAmb, vec3 p, vec3 normal, float dist,
           float visibility, inout vec3 color) {
  if (dist > 25. || normal.y < .52 || hag(p.xz) < 1.35)
    return;
  const float pitch = .32;
  float span = min(5.2, .72 / max(.12, -dot(ray, normal)));
  float start = max(.01, dist - span);
  vec3 from = eye + ray * start;
  vec2 grid = R * from.xz, travel = R * ray.xz;
  vec2 id = floor(grid / pitch);
  vec2 dir =
      vec2(travel.x < 0. ? -1. : 1., travel.y < 0. ? -1. : 1.) * max(vec2(.00001), abs(travel));
  vec2 stepT = pitch / abs(dir);
  vec2 next = ((id + step(vec2(0), dir)) * pitch - grid) / dir;
  float first = dist - start;
  vec3 best = color;
  for (int stepIdx = 0; stepIdx < 24; stepIdx++) {
    float seed = hash(id + 23.);
    vec2 cellCenter = transpose(R) * ((id + .25 + .50 * hash2(id)) * pitch);
    if (hag(cellCenter) > 1.45 && seed > .22) {
      float g = height(cellCenter);
      for (int b = 0; b < 3; b++) {
        float B = float(b);
        float ang = seed * 6.28 + B * 2.1 + hash(id + B * 7.);
        vec2 d = vec2(cos(ang), sin(ang)), side = vec2(-d.y, d.x);
        float bh = (.28 + .42 * seed) * (.72 + .38 * hash(id - B));
        float denom = dot(ray.xz, side);
        if (abs(denom) < .04)
          continue;
        vec2 off = cellCenter - from.xz + d * .06 * (B - 1.);
        float at = dot(off, side) / denom;
        if (at <= 0. || at >= first)
          continue;
        vec3 hitP = from + ray * at;
        float u = (hitP.y - g) / bh;
        if (u < 0. || u > 1.)
          continue;
        float along = dot(hitP.xz - (cellCenter + d * .06 * (B - 1.)), d) - .16 * bh * u * u;
        float w = .028 * (1. - .82 * u);
        if (abs(along) > w)
          continue;
        first = at;
        vec3 bn = normalize(vec3(side.x, .35, side.y) * (denom < 0. ? 1. : -1.));
        vec3 bladeCol = mix(vec3(.12, .075, .024), vec3(.48, .33, .065), u * .75 + .25 * seed);
        if (hash(id + 41.) > .68)
          bladeCol = mix(vec3(.18, .055, .068), vec3(.34, .11, .14), u); // purple heather sprig
        float back = pow(sat(dot(ray, sun)), 3.) * .85;
        best = bladeCol * (skyAmb * (.55 + .45 * bn.y) +
                           sunCol * visibility * (max(0., dot(bn, sun)) * .85 + .15 + back));
      }
    }
    if (next.x < next.y) {
      id.x += sign(dir.x);
      next.x += stepT.x;
    } else {
      id.y += sign(dir.y);
      next.y += stepT.y;
    }
  }
  color = best;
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
  float grade = 0.0, ceiling = 96.0;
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

  vec3 sunCol = uLight == 1 ? vec3(1.5, 1.46, 1.38) : vec3(2.25, 1.54, .92);
  vec3 skyAmb = vec3(.24, .34, .46);
  vec3 bounceCol = vec3(.14, .09, .05);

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
        fade * .25 * vec3(n(b + .1) - n(b - .1), 0., n(b + vec2(.1, -.1)) - n(b - vec2(.1, -.1))));
    albedo *= .86 + .22 * grain + .12 * (n(b * 6.) - .5) * (1. - band(.03, .18, footprint / bumpScale));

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
      vis *= .20;

    float nd = max(dot(normal, sun), 0.);
    float shelter = contact(q, ground);
    vec3 illum = skyAmb * (.45 + .55 * normal.y) * (1. - .64 * shelter) +
                 bounceCol * (.5 - .5 * normal.y) + sunCol * nd * vis;
    color = albedo * illum;

    // Dark mirror-like tannin peat bog water inside the incised hag channel
    float depth = max(0., bogWater(q) - bedrock(q));
    if (depth > 0.) {
      float rip = n(q * 3.8);
      vec3 wn = normalize(vec3(.025 * (rip - .5), 1., .025 * (n(q * 4.4 + 3.) - .5)));
      float fres = .028 + .85 * pow(1. - sat(dot(-v, wn)), 5.);
      vec3 refl = sky(reflect(v, wn), sun) * .92;
      float path = depth / max(.55, -refract(v, wn, .75).y);
      // Deep tea-colored peat water absorbs rapidly into rich mahogany-black
      vec3 bogTint = color * exp(-path * vec3(5.5, 9.2, 14.0));
      vec3 waterCol = mix(bogTint, refl, fres);
      color = mix(color, waterCol, band(0., .04, depth));
    } else {
      herbs(eye, v, sun, sunCol, skyAmb, p, normal, t, vis, color);
    }

    float haze = 1. - exp(-t / HAZE);
    float valMist = (1. - exp(-t / 150.)) * exp(-max(0., ground - 6.) * .10) * .28;
    vec3 fogCol = mix(vec3(.38, .44, .50), sky(vec3(v.x, .04, v.z), sun) * .80, .60);
    color = mix(color, fogCol, sat(haze + valMist));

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
    float wrapDiff = sat((dot(treeN, sun) + .36) / 1.36);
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
    if (trees(pos + treeN * .06 + sun * .1, sun, 28., shadeT, shadeN, shadeC, smat, socc))
      shadow *= .32;

    // Glowing golden backlit birch leaf translucency
    float backLit = pow(sat(dot(v, sun)), 2.8) * (treeMat == 2 ? 1. : 0.);
    vec3 sss = treeC * vec3(1.65, 1.35, .50) * backLit * (.35 + .65 * shadow) * 1.1;
    vec3 amb = skyAmb * (.58 + .42 * treeN.y) * treeOccl + bounceCol * (.5 - .5 * treeN.y) * .7;
    float dTerm = treeMat == 2 ? wrapDiff : diffuse;
    color = treeC * (amb + shadow * sunCol * (.10 + .90 * dTerm) * treeOccl) + sss;

    float haze = 1. - exp(-treeDist / HAZE);
    vec3 fogCol = mix(vec3(.38, .44, .50), sky(vec3(v.x, .04, v.z), sun) * .80, .60);
    color = mix(color, fogCol, haze);

    if (uDebug == 1)
      color = treeN * .5 + .5;
    if (uDebug == 2)
      color = vec3(0., .5, treeDist / FAR);
  }

  if (uDebug == 0)
    color = aces(color * 1.15);
  fragColor = vec4(pow(max(color, 0.), vec3(1. / 2.2)), 1.);
}
